#!/usr/bin/env python3
"""PC-side MetaDrive 3D Hardware-In-the-Loop (HIL) Client — Plan A + Plan B!
- Fast 482x302 dual comma 3X cameras (40° narrow + 120° wide) with OpenCV JPEG encoding (~14-18 Hz closed-loop!)
- Hides ego vehicle mesh from sensor cameras via Panda3D BitMask32 + front-windshield mount (zero hood occlusion!)
- 3-lane realistic highway loop (R=240m smooth curves, 3.8m lanes, 2.3 km/lap)
- Interactive 3D keyboard controls:
    Q / Left  : Left blinker -> AI automatic lane change left!
    E / Right : Right blinker -> AI automatic lane change right!
    W / Up    : Cruise speed +5 km/h (30..120 km/h)
    S / Down  : Cruise speed -5 km/h
    R         : Reset car cleanly to highway
"""
import argparse
import math
import random
import socket
import struct
import subprocess
import time
import cv2
import numpy as np

from panda3d.core import BitMask32, GraphicsOutput, KeyboardButton, Texture, Vec3, loadPrcFileData

# Enable crisp 4x MSAA + 16x Anisotropic texture filtering BEFORE MetaDrive creates graphics buffers!
loadPrcFileData("", "framebuffer-multisample 1")
loadPrcFileData("", "multisamples 4")
loadPrcFileData("", "texture-anisotropic-degree 16")

from metadrive.component.map.pg_map import MapGenerateMethod
from metadrive.component.sensors.rgb_camera import RGBCamera
from metadrive.engine.core.engine_core import EngineCore
from metadrive.engine.core.image_buffer import ImageBuffer
from metadrive.envs.metadrive_env import MetaDriveEnv
from metadrive.obs.image_obs import ImageObservation
from metadrive.policy.idm_policy import IDMPolicy

# Raise MetaDrive IDM traffic cruise speed from 30 km/h (below openpilot 32.2 km/h lane-change min!) to 55 km/h!
IDMPolicy.NORMAL_SPEED = 55.0

CAM_W, CAM_H = 964, 604   # Crisp HD 1/2 of comma 3X 1928x1208 (4x pixels of 482x302, native 964x604 NV12 UV!)
C3_POS = Vec3(0.0, 0.75, 1.25)  # Real front windshield mount (ahead of hood/roof)
C3_HPR = Vec3(0.0, 0.0, 0.0)
SENSOR_CAM_MASK = BitMask32.bit(5)
PLAN_SRC_NAMES = {0: "cruise", 1: "lead0", 2: "lead1", 3: "lead2", 4: "e2e"}
LC_STATE_NAMES = {0: "", 1: "PRE-LC", 2: "LANE-CHG!", 3: "LC-DONE"}


class CopyRamBGRCamera(RGBCamera):
  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.cpu_texture = Texture()
    self.buffer.addRenderTexture(self.cpu_texture, GraphicsOutput.RTMCopyRam)

  def get_rgb_array_cpu(self):
    origin_img = self.cpu_texture
    # Read BGR directly for zero-copy cv2.imencode!
    img = np.frombuffer(origin_img.getRamImageAs("BGR").getData(), dtype=np.uint8)
    img = img.reshape((origin_img.getYSize(), origin_img.getXSize(), 3))
    return img[::-1]


class RGBCameraRoad(CopyRamBGRCamera):
  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    lens = self.get_lens()
    lens.setFov(40)
    lens.setNear(0.1)


class RGBCameraWide(CopyRamBGRCamera):
  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    lens = self.get_lens()
    lens.setFov(120)
    lens.setNear(0.1)


def create_random_highway_map(seed: int):
  """Generate a fresh random non-overlapping 3-lane highway test course (~1.7 - 2.3 km) for every launch!
  Randomly mixes straights, left/right smooth curves (R=220..300m, 45..90 deg), and highway on/off ramps.
  """
  rng = random.Random(seed)
  seq = [None]
  # Always start with a clean straight launch zone
  seq.append({"id": "S", "pre_block_socket_index": 0, "length": rng.randint(180, 240)})
  cur_angle = 0
  block_summary = ["S"]
  num_mid = rng.randint(6, 8)
  for _ in range(num_mid):
    choice = rng.choices(["S", "C", "r", "R"], weights=[0.22, 0.58, 0.10, 0.10])[0]
    if choice == "S":
      seq.append({"id": "S", "pre_block_socket_index": 0, "length": rng.randint(150, 230)})
      block_summary.append("S")
    elif choice == "C":
      # Keep cumulative heading bounded within [-90, +90] so the highway never self-intersects!
      if cur_angle <= -45:
        d = 0
      elif cur_angle >= 45:
        d = 1
      else:
        d = rng.choice([0, 1])
      ang = rng.choice([45, 60, 75, 90])
      rad = rng.randint(220, 300)
      cur_angle += ang if d == 0 else -ang
      seq.append({"id": "C", "pre_block_socket_index": 0, "length": rad, "radius": rad, "angle": ang, "dir": d})
      block_summary.append(f"C{'L' if d == 0 else 'R'}{ang}")
    else:
      seq.append({"id": choice, "pre_block_socket_index": 0, "length": rng.randint(140, 200)})
      block_summary.append(choice)
  seq.append({"id": "S", "pre_block_socket_index": 0, "length": 220})
  block_summary.append("S")
  return {
    "type": MapGenerateMethod.PG_MAP_FILE,
    "lane_num": 3,
    "lane_width": 3.8,
    "config": seq,
  }, "-".join(block_summary)


def patch_metadrive():
  def add_image_sensor_patched(self, name, cls, args):
    sensor = cls(*args, self, cuda=False)
    assert isinstance(sensor, ImageBuffer)
    self.sensors[name] = sensor

  EngineCore.add_image_sensor = add_image_sensor_patched
  ImageObservation.observe = lambda self, *a, **kw: self.state


def encode_jpeg_bgr(bgr_np: np.ndarray, quality: int = 78) -> bytes:
  ok, buf = cv2.imencode(".jpg", bgr_np, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
  if not ok:
    raise RuntimeError("cv2.imencode failed")
  return buf.tobytes()


def recv_exact(sock: socket.socket, n: int) -> bytes:
  chunks = []
  got = 0
  while got < n:
    b = sock.recv(n - got)
    if not b:
      raise ConnectionError("MIX 2S disconnected")
    chunks.append(b)
    got += len(b)
  return b"".join(chunks)


def resolve_ipv4(host: str, port: int) -> str:
  """Prefer IPv4 address so Windows mDNS IPv6 link-local doesn't fail against IPv4-only listener."""
  try:
    infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
    if infos:
      return infos[0][4][0]
  except OSError:
    pass
  return host


def connect_with_autostart(host: str, port: int) -> socket.socket:
  """Connect to MIX 2S HIL server; if MIX 2S rebooted into camera mode, auto-launch run_metadrive_hil.sh via SSH!"""
  ip = resolve_ipv4(host, port)
  try:
    sock = socket.create_connection((ip, port), timeout=3)
    sock.settimeout(20)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return sock
  except OSError:
    print(f"[PC] Port {ip}:{port} not open (MIX 2S likely in camera mode). Auto-starting MIX 2S HIL stack via SSH...", flush=True)
    ssh_cmd = [
      "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-o", "StrictHostKeyChecking=no",
      f"comma@{ip}", "bash /data/openpilot/run_metadrive_hil.sh",
    ]
    res = subprocess.run(ssh_cmd, capture_output=True, text=True, timeout=35)
    if res.returncode != 0:
      print(f"[PC] SSH auto-start output:\n{res.stdout}\n{res.stderr}", flush=True)
      raise ConnectionError(f"Failed to auto-start HIL server on comma@{ip}")
    print("[PC] MIX 2S HIL stack started! Connecting...", flush=True)
    for attempt in range(10):
      try:
        sock = socket.create_connection((ip, port), timeout=5)
        sock.settimeout(20)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return sock
      except OSError:
        time.sleep(1.0)
    raise ConnectionError(f"MIX 2S HIL server on {ip}:{port} did not open after auto-start")


def main():
  parser = argparse.ArgumentParser(description="MetaDrive Closed-Loop HIL client -> Xiaomi MIX 2S native openpilot")
  parser.add_argument("--host", default="192.168.42.1", help="MIX 2S hostname or IP (default: USB NCM 192.168.42.1)")
  parser.add_argument("--port", type=int, default=5555, help="HIL TCP port")
  parser.add_argument("--render", action="store_true", help="Show interactive 3D MetaDrive window on PC")
  parser.add_argument("--headless", action="store_true", help="Force offscreen headless rendering")
  parser.add_argument("--traffic", type=float, default=0.05, help="AI traffic density (0.0 .. 0.2)")
  parser.add_argument("--cruise", type=float, default=70.0, help="Initial cruise speed in km/h (30..120)")
  parser.add_argument("--seed", type=int, default=-1, help="Random scenario seed (-1 = fresh random map every launch)")
  parser.add_argument("--steps", type=int, default=0, help="Max closed-loop steps (0 = until finish / infinite)")
  parser.add_argument("--one-lap", action="store_true", help="Exit cleanly with PASS scorecard once finish line is reached")
  parser.add_argument("--test-lc", choices=["", "left", "right"], default="", help="Auto-trigger blinker at step 150 to verify AI lane change")
  parser.add_argument("--save-cam", default="", help="Optional path to save sample road & wide camera frames")
  args = parser.parse_args()

  use_render = args.render and not args.headless
  patch_metadrive()

  run_seed = args.seed if args.seed >= 0 else random.randint(1, 99999)
  map_cfg, map_desc = create_random_highway_map(run_seed)

  config = {
    "use_render": use_render,
    "window_size": (1600, 900),
    "num_scenarios": 1,
    "start_seed": run_seed,
    "vehicle_config": {
      "enable_reverse": False,
      "image_source": "rgb_road",
      "show_navi_mark": False,
      "show_dest_mark": False,
      "show_line_to_dest": False,
      "spawn_lane_index": (">", ">>", 1),
    },
    "random_spawn_lane_index": False,  # Always start in center lane #1 so BOTH left (Q) & right (E) lanes are open!
    "sensors": {
      "rgb_road": (RGBCameraRoad, CAM_W, CAM_H),
      "rgb_wide": (RGBCameraWide, CAM_W, CAM_H),
    },
    "image_on_cuda": False,
    "image_observation": True,
    "interface_panel": [] if not use_render else ["dashboard"],
    "out_of_route_done": False,
    "on_continuous_line_done": False,
    "crash_vehicle_done": False,
    "crash_object_done": False,
    "traffic_density": args.traffic,
    "traffic_mode": "respawn",  # Active moving highway traffic (55 km/h)
    "map_config": map_cfg,
    "decision_repeat": 1,
    "physics_world_step_size": 0.05,
    "preload_models": False,
    "show_logo": False,
  }

  print(f"[PC] Launching Random 3-Lane Highway [seed={run_seed}, route={map_desc}] (render={use_render}, traffic={args.traffic}, cam={CAM_W}x{CAM_H})...", flush=True)
  env = MetaDriveEnv(config)
  env.reset()

  def setup_vehicle_and_cameras():
    env.vehicle.config["max_speed_km_h"] = 180
    # Place ego dead-center in middle lane #1 so BOTH Q (left -> lane#0) and E (right -> lane#2) are immediately available!
    try:
      mid_lane = env.current_map.road_network.get_lane((">", ">>", 1))
      env.vehicle.set_position(mid_lane.position(10.0, 0.0))
      env.vehicle.set_heading_theta(mid_lane.heading_theta_at(10.0))
    except Exception:
      pass
    # Boost moving traffic target speeds so highway traffic flows smoothly at 52-62 km/h (above 32.2 km/h LC threshold!)
    for idx, tv in enumerate(env.engine.traffic_manager.traffic_vehicles):
      tv.config["max_speed_km_h"] = 52.0 + (idx % 3) * 5.0
    # Hide ego vehicle mesh from sensor cameras ONLY (main 3D chase camera still shows ego car!)
    env.vehicle.origin.hide(SENSOR_CAM_MASK)
    for name in ("rgb_road", "rgb_wide"):
      cam = env.engine.sensors[name].get_cam()
      cam.node().setCameraMask(SENSOR_CAM_MASK)
      cam.reparentTo(env.vehicle.origin)
      cam.setPos(C3_POS)
      cam.setHpr(C3_HPR)

  setup_vehicle_and_cameras()

  # Interactive keyboard controls (direct MouseWatcher polling + Panda3D events -> immune to Chinese IME / CapsLock / camera hooks!)
  ui_cmd = {"cruise": float(args.cruise), "left_until": 0.0, "right_until": 0.0, "reset": False, "last_key_t": {}}

  def trigger_left(cur_v_kmh=0.0):
    now_t = time.monotonic()
    if now_t - ui_cmd["last_key_t"].get("L", 0.0) < 0.4:
      return
    ui_cmd["last_key_t"]["L"] = now_t
    ui_cmd["left_until"] = now_t + 5.0
    ui_cmd["right_until"] = 0.0
    if cur_v_kmh > 0.1 and cur_v_kmh < 33.0:
      print(f"[KEY] 左转向灯 ON (当前 {cur_v_kmh:.0f} km/h < 33 km/h，加速至 >33 km/h 后 AI 自动左变道)", flush=True)
    else:
      print("[KEY] LEFT BLINKER ON -> openpilot AI 向左变道!", flush=True)

  def trigger_right(cur_v_kmh=0.0):
    now_t = time.monotonic()
    if now_t - ui_cmd["last_key_t"].get("R_LC", 0.0) < 0.4:
      return
    ui_cmd["last_key_t"]["R_LC"] = now_t
    ui_cmd["right_until"] = now_t + 5.0
    ui_cmd["left_until"] = 0.0
    if cur_v_kmh > 0.1 and cur_v_kmh < 33.0:
      print(f"[KEY] 右转向灯 ON (当前 {cur_v_kmh:.0f} km/h < 33 km/h，加速至 >33 km/h 后 AI 自动右变道)", flush=True)
    else:
      print("[KEY] RIGHT BLINKER ON -> openpilot AI 向右变道!", flush=True)

  def speed_up():
    now_t = time.monotonic()
    if now_t - ui_cmd["last_key_t"].get("U", 0.0) < 0.25:
      return
    ui_cmd["last_key_t"]["U"] = now_t
    ui_cmd["cruise"] = min(120.0, ui_cmd["cruise"] + 5.0)
    print(f"[KEY] Cruise speed -> {ui_cmd['cruise']:.0f} km/h", flush=True)

  def speed_down():
    now_t = time.monotonic()
    if now_t - ui_cmd["last_key_t"].get("D", 0.0) < 0.25:
      return
    ui_cmd["last_key_t"]["D"] = now_t
    ui_cmd["cruise"] = max(35.0, ui_cmd["cruise"] - 5.0)
    print(f"[KEY] Cruise speed -> {ui_cmd['cruise']:.0f} km/h", flush=True)

  def req_reset():
    now_t = time.monotonic()
    if now_t - ui_cmd["last_key_t"].get("RST", 0.0) < 0.5:
      return
    ui_cmd["last_key_t"]["RST"] = now_t
    ui_cmd["reset"] = True
    print("[KEY] Reset requested!", flush=True)

  if use_render:
    for k in ("q", "raw-q", "arrow_left"):
      env.engine.accept(k, trigger_left)
    for k in ("e", "raw-e", "arrow_right"):
      env.engine.accept(k, trigger_right)
    for k in ("w", "raw-w", "arrow_up"):
      env.engine.accept(k, speed_up)
    for k in ("s", "raw-s", "arrow_down"):
      env.engine.accept(k, speed_down)
    for k in ("r", "raw-r"):
      env.engine.accept(k, req_reset)
    print("[PC] 3D Controls: [Q/Left]=左变道  [E/Right]=右变道  [W/Up]=巡航+5  [S/Down]=巡航-5  [R]=重置", flush=True)

  print(f"[PC] Connecting to Xiaomi MIX 2S Calibrated openpilot HIL {args.host}:{args.port}...", flush=True)
  sock = connect_with_autostart(args.host, args.port)
  print("[PC] Connected! Running Fast Calibrated Native openpilot Closed-Loop HIL!", flush=True)

  total_dist = 0.0
  prev_pos = np.array(env.vehicle.position, dtype=float)
  v_ego_prev = 0.0
  a_ego_filt = 0.0
  on_lane_steps = 0
  same_lane_steps = 0
  init_lane_idx = None
  step = 0
  ep_frame = 0
  launched = False
  t_start = time.monotonic()

  try:
    while args.steps == 0 or step < args.steps:
      t0 = time.monotonic()
      road_bgr = env.engine.sensors["rgb_road"].perceive(to_float=False)
      wide_bgr = env.engine.sensors["rgb_wide"].perceive(to_float=False)
      if args.save_cam and step == 40:
        cv2.imencode(".png", road_bgr)[1].tofile(args.save_cam)
        cv2.imencode(".png", wide_bgr)[1].tofile(args.save_cam.replace(".png", "_wide.png"))

      road_jpg = encode_jpeg_bgr(road_bgr, 88)
      wide_jpg = encode_jpeg_bgr(wide_bgr, 85)

      vx, vy = float(env.vehicle.velocity[0]), float(env.vehicle.velocity[1])
      v_ego = math.hypot(vx, vy)
      a_raw = (v_ego - v_ego_prev) / 0.05 if ep_frame > 0 else 0.0
      a_ego_filt = 0.5 * a_raw + 0.5 * a_ego_filt
      v_ego_prev = v_ego

      steer_wheel_deg = float(env.vehicle.steering * env.vehicle.MAX_STEERING)
      pos = np.array(env.vehicle.position, dtype=float)
      total_dist += float(np.linalg.norm(pos - prev_pos))
      prev_pos = pos
      _, lane_info, on_lane = env.vehicle.navigation._get_current_lane(env.vehicle)
      lane_id = lane_info[2] if lane_info is not None else -1
      if init_lane_idx is None and lane_id >= 0:
        init_lane_idx = lane_id

      now = time.monotonic()
      # Direct Panda3D MouseWatcher key polling (works even under Windows Chinese IME or CapsLock!)
      if use_render and getattr(env.engine, "mouseWatcherNode", None) is not None:
        mw = env.engine.mouseWatcherNode
        if mw.isButtonDown(KeyboardButton.asciiKey("q")) or mw.isButtonDown(KeyboardButton.left()):
          trigger_left(v_ego * 3.6)
        elif mw.isButtonDown(KeyboardButton.asciiKey("e")) or mw.isButtonDown(KeyboardButton.right()):
          trigger_right(v_ego * 3.6)
        if mw.isButtonDown(KeyboardButton.asciiKey("w")) or mw.isButtonDown(KeyboardButton.up()):
          speed_up()
        elif mw.isButtonDown(KeyboardButton.asciiKey("s")) or mw.isButtonDown(KeyboardButton.down()):
          speed_down()
        if mw.isButtonDown(KeyboardButton.asciiKey("r")):
          req_reset()

      # Optional automated CLI lane-change verification test
      if args.test_lc and step == 150:
        if args.test_lc == "left":
          trigger_left(v_ego * 3.6)
        else:
          trigger_right(v_ego * 3.6)

      lb = 1 if now < ui_cmd["left_until"] else 0
      rb = 1 if now < ui_cmd["right_until"] else 0

      ep_frame += 1
      # Header: <I f f f f B B f I I (34 bytes)
      hdr = struct.pack(
        "<IffffBBfII",
        ep_frame, v_ego, a_ego_filt, steer_wheel_deg, 1.0 if on_lane else 0.0,
        lb, rb, ui_cmd["cruise"], len(road_jpg), len(wide_jpg),
      )
      sock.sendall(hdr + road_jpg + wide_jpg)

      # Reply: <fffffffII (36 bytes)
      resp = recv_exact(sock, 36)
      steer_md, gas_md, curv, accel, lead_d, model_ms, steer_deg_cmd, plan_src, lc_state = struct.unpack("<fffffffII", resp)

      # Auto-cancel blinker once openpilot finishes the lane change so it changes exactly ONE lane cleanly!
      if lc_state == 2:
        ui_cmd["saw_lc_start"] = True
      elif ui_cmd.get("saw_lc_start") and lc_state != 2:
        ui_cmd["saw_lc_start"] = False
        ui_cmd["left_until"] = 0.0
        ui_cmd["right_until"] = 0.0

      if not launched:
        if v_ego >= 2.8 and ep_frame >= 5:
          launched = True
        else:
          steer_md = 0.0
          gas_md = 0.65

      _, _, terminated, _, info = env.step([float(np.clip(steer_md, -1.0, 1.0)), float(np.clip(gas_md, -1.0, 1.0))])
      step += 1
      if on_lane:
        on_lane_steps += 1
      if on_lane and lane_id == init_lane_idx:
        same_lane_steps += 1

      if step % 20 == 0 or step == 1:
        dt_ms = (time.monotonic() - t0) * 1000.0
        elapsed = time.monotonic() - t_start
        pct_lane = 100.0 * on_lane_steps / step
        pct_keep = 100.0 * same_lane_steps / step
        src_name = PLAN_SRC_NAMES.get(plan_src, str(plan_src))
        lc_tag = f" {LC_STATE_NAMES.get(lc_state, '')}" if lc_state else ""
        print(
          f"[HIL step={step:4d} {step/max(elapsed,1e-3):4.1f}Hz] "
          f"v={v_ego*3.6:5.1f}/{ui_cmd['cruise']:.0f}km/h dist={total_dist:6.1f}m lane#{lane_id}({pct_keep:5.1f}%/{pct_lane:5.1f}%) | "
          f"OP[{src_name:6s}{lc_tag}] strDeg={steer_deg_cmd:+6.1f} aCmd={accel:+.2f} lead={lead_d:5.1f}m | "
          f"GPU={model_ms:4.1f}ms RTT={dt_ms:4.1f}ms",
          flush=True,
        )

      if info.get("arrive_dest"):
        pct_keep = 100.0 * same_lane_steps / max(step, 1)
        pct_road = 100.0 * on_lane_steps / max(step, 1)
        print(
          f"[PC] === COURSE COMPLETE! === dist={total_dist:.1f}m steps={step} "
          f"same_lane={pct_keep:.1f}% on_road={pct_road:.1f}%",
          flush=True,
        )
        if args.one_lap:
          break
        env.reset()
        setup_vehicle_and_cameras()
        prev_pos = np.array(env.vehicle.position, dtype=float)
        v_ego_prev = 0.0
        a_ego_filt = 0.0
        ep_frame = 0
        launched = False

      if ui_cmd["reset"] or info.get("crash_vehicle") or info.get("out_of_road"):
        print(f"[PC] Resetting car at step {step} (info={info}, user_reset={ui_cmd['reset']})!", flush=True)
        ui_cmd["reset"] = False
        ui_cmd["left_until"] = 0.0
        ui_cmd["right_until"] = 0.0
        env.reset()
        setup_vehicle_and_cameras()
        prev_pos = np.array(env.vehicle.position, dtype=float)
        v_ego_prev = 0.0
        a_ego_filt = 0.0
        ep_frame = 0
        launched = False

      rem = 0.05 - (time.monotonic() - t0)
      if rem > 0:
        time.sleep(rem)
  finally:
    elapsed = max(time.monotonic() - t_start, 1e-3)
    print(
      f"[PC] Summary: steps={step}, dist={total_dist:.1f}m, "
      f"same_lane={100.0*same_lane_steps/max(step,1):.1f}%, on_road={100.0*on_lane_steps/max(step,1):.1f}%, "
      f"avg_hz={step/elapsed:.1f}Hz"
    )
    sock.close()
    env.close()


if __name__ == "__main__":
  main()
