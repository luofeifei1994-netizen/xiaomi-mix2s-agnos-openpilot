#!/usr/bin/env bash
# Launch Xiaomi MIX 2S (polaris) FULL NATIVE OPENPILOT MetaDrive Closed-Loop HIL Stack:
#   1. metadrive_hil_polaris.py (dual-cam VisionIPC + 100Hz vehicle/sensor heartbeat + TCP :5555)
#   2. Adreno 630 GPU modeld (driving_tinygrad.pkl @ 20Hz)
#   3. radard (Kalman lead tracker + vision lead fusion -> radarState)
#   4. plannerd (compiled ACADOS LongitudinalMpc + CurveSpeed + AccelBoost -> longitudinalPlan)
#   5. controlsd (clip_curvature + LatControlAngle/VehicleModel + LongControl PID -> carControl)
#   6. 2160x1080 Chinese openpilot Onroad HUD
# To restore native Sony IMX363 camera mode anytime: sudo systemctl restart comma.service
set -u

export PATH="/usr/local/venv/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONPATH="/data/openpilot:/data/openpilot/tinygrad_repo"
export HOME="/home/comma"
export XDG_CACHE_HOME="/data/tmp/cache"
export TMPDIR="/data/tmp"
export DEV=QCOM IMAGE=1 FLOAT16=1 NOLOCALS=1 JIT_BATCH_SIZE=0 OPENPILOT_HACKS=1

cd /data/openpilot

sudo systemctl stop comma.service 2>/dev/null || true
pkill -f "/system/camerad/camerad" 2>/dev/null || true
pkill -f "play_video_openpilot.py" 2>/dev/null || true
pkill -f "polaris_onroad_demo.py" 2>/dev/null || true
pkill -f "metadrive_hil_polaris.py" 2>/dev/null || true
pkill -f "openpilot.selfdrive.modeld.modeld" 2>/dev/null || true
pkill -f "openpilot.selfdrive.controls.radard" 2>/dev/null || true
pkill -f "openpilot.selfdrive.controls.plannerd" 2>/dev/null || true
pkill -f "openpilot.selfdrive.controls.controlsd" 2>/dev/null || true
pkill -f "openpilot.selfdrive.ui.ui" 2>/dev/null || true
sleep 1

echo "[1/6] Starting MetaDrive HIL Bridge & 100Hz Telemetry on :5555..."
nohup python3 /data/openpilot/metadrive_hil_polaris.py > /tmp/polaris_hil.log 2>&1 < /dev/null &
sleep 2

echo "[2/6] Starting Dual-Camera Adreno 630 GPU modeld (20 Hz)..."
nohup python3 -c "from openpilot.selfdrive.modeld.modeld import main; main(demo=True)" > /tmp/polaris_modeld.log 2>&1 < /dev/null &
sleep 2

echo "[3/6] Starting native openpilot radard (lead fusion)..."
nohup python3 -m openpilot.selfdrive.controls.radard > /tmp/polaris_radard.log 2>&1 < /dev/null &

echo "[4/6] Starting native openpilot plannerd (ACADOS LongitudinalMpc + CurveSpeed)..."
nohup python3 -m openpilot.selfdrive.controls.plannerd > /tmp/polaris_plannerd.log 2>&1 < /dev/null &

echo "[5/6] Starting native openpilot controlsd (LatControlAngle + LongControl PID)..."
nohup python3 -m openpilot.selfdrive.controls.controlsd > /tmp/polaris_controlsd.log 2>&1 < /dev/null &
sleep 2

echo "[6/6] Starting 2160x1080 Chinese openpilot Onroad UI..."
nohup python3 -m openpilot.selfdrive.ui.ui > /tmp/polaris_ui.log 2>&1 < /dev/null &
sleep 3

ps -ef | grep -E "metadrive_hil_polaris|modeld|radard|plannerd|controlsd|selfdrive.ui.ui" | grep -v grep
tail -n 3 /tmp/polaris_hil.log /tmp/polaris_radard.log /tmp/polaris_plannerd.log /tmp/polaris_controlsd.log /tmp/polaris_modeld.log
echo "MIX 2S FULL NATIVE OPENPILOT HIL READY ON PORT 5555!"
