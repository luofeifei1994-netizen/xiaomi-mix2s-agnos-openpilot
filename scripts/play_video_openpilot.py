#!/usr/bin/env python3
"""Stream any 16:9 MP4 road driving video directly into openpilot VisionIPC (1928x1208 Venus NV12 @ 20Hz)
with ZERO horizontal or vertical cropping:
- ffmpeg scales 16:9 -> 1928x1084 (exact 16:9, 0% crop)
- NumPy centers 1928x1084 inside 1928x1208 (62px black bars top/bottom, hidden in 2160x1080 overscan)
"""
import argparse
import subprocess
import time
import numpy as np

from msgq.visionipc import VisionIpcServer
from openpilot.cereal import messaging
from openpilot.cereal.visionipc import VisionStreamType
from openpilot.system.camerad.cameras.nv12_info import get_nv12_info

W, H = 1928, 1208
VID_W, VID_H = 1928, 1084  # Exact 16:9 (1280/720 * 1084 = 1927.1), even height for NV12
PAD_Y = (H - VID_H) // 2   # 62 px top & bottom (even for NV12 UV alignment!)


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("video", help="Path to MP4 video file")
  parser.add_argument("--start", type=float, default=65.0, help="Start offset in seconds (default: 65)")
  parser.add_argument("--fps", type=float, default=20.0, help="Target FPS (default: 20)")
  args = parser.parse_args()

  stride, y_height, uv_height, yuv_size = get_nv12_info(W, H)
  uv_offset = stride * y_height

  vipc = VisionIpcServer("camerad")
  vipc.create_buffers_with_sizes(
    VisionStreamType.VISION_STREAM_WIDE_ROAD, 10, W, H, yuv_size, stride, uv_offset
  )
  vipc.start_listener()
  pm = messaging.PubMaster(["wideRoadCameraState"])

  # Reusable Venus-aligned NV12 buffer pre-filled with black (Y=16, UV=128)
  buf = np.empty(yuv_size, dtype=np.uint8)
  buf[:uv_offset] = 16
  buf[uv_offset:] = 128
  y_dst = buf[:uv_offset].reshape(y_height, stride)[PAD_Y:PAD_Y + VID_H, :VID_W]
  uv_dst = buf[uv_offset:uv_offset + uv_height * stride].reshape(uv_height, stride)[PAD_Y // 2:PAD_Y // 2 + VID_H // 2, :VID_W]

  y_bytes = VID_W * VID_H
  uv_bytes = VID_W * (VID_H // 2)
  frame_bytes = y_bytes + uv_bytes
  dt = 1.0 / args.fps
  frame_id = 1

  print(f"Streaming {args.video} (start={args.start}s) -> VisionIPC WIDE_ROAD {VID_W}x{VID_H} inside {W}x{H} @ {args.fps}Hz (ZERO CROP)", flush=True)

  first_pass = True
  while True:
    ss = args.start if first_pass else 0.0
    first_pass = False
    cmd = [
      "/usr/local/venv/bin/ffmpeg",
      "-hide_banner", "-loglevel", "error",
      "-ss", str(ss),
      "-i", args.video,
      "-r", str(int(args.fps)),
      "-vf", f"scale={VID_W}:{VID_H}",
      "-pix_fmt", "nv12",
      "-f", "rawvideo",
      "pipe:1",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 2)
    next_t = time.monotonic()

    try:
      while True:
        raw = proc.stdout.read(frame_bytes)
        if len(raw) < frame_bytes:
          break

        y_src = np.frombuffer(raw, dtype=np.uint8, count=y_bytes).reshape(VID_H, VID_W)
        uv_src = np.frombuffer(raw, dtype=np.uint8, offset=y_bytes, count=uv_bytes).reshape(VID_H // 2, VID_W)
        np.copyto(y_dst, y_src)
        np.copyto(uv_dst, uv_src)

        now = time.monotonic()
        if next_t > now:
          time.sleep(next_t - now)
        next_t = max(next_t + dt, time.monotonic() - dt)

        ts_ns = time.monotonic_ns()
        vipc.send(VisionStreamType.VISION_STREAM_WIDE_ROAD, buf.tobytes(), frame_id, ts_ns, ts_ns)

        msg = messaging.new_message("wideRoadCameraState")
        cs = msg.wideRoadCameraState
        cs.frameId = frame_id
        cs.requestId = frame_id
        cs.timestampSof = ts_ns
        cs.timestampEof = ts_ns
        cs.sensor = "ox03c10"
        pm.send("wideRoadCameraState", msg)

        if frame_id % 100 == 1:
          print(f"  sent frame {frame_id}", flush=True)
        frame_id += 1
    finally:
      proc.terminate()
      proc.wait()


if __name__ == "__main__":
  main()
