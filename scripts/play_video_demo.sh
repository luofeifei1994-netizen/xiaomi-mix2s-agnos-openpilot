#!/usr/bin/env bash
# Play an MP4 road video directly through MIX 2S Adreno 630 modeld + 2160x1080 Chinese openpilot UI
# To switch back to live Sony IMX363 camera anytime: sudo systemctl restart comma.service
set -u

VIDEO="${1:-/data/tmp/road_4k.mp4}"
START_SEC="${2:-30}"

export PATH="/usr/local/venv/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONPATH="/data/openpilot:/data/openpilot/tinygrad_repo"
export HOME="/home/comma"
export XDG_CACHE_HOME="/data/tmp/cache"
export TMPDIR="/data/tmp"
export DEV=QCOM IMAGE=1 FLOAT16=1 NOLOCALS=1 JIT_BATCH_SIZE=0 OPENPILOT_HACKS=1

cd /data/openpilot

# Pause comma.service (keeps magic.service DRM broker running!) and stop hardware camerad
sudo systemctl stop comma.service 2>/dev/null || true
pkill -f "/system/camerad/camerad" 2>/dev/null || true
pkill -f "play_video_openpilot.py" 2>/dev/null || true
pkill -f "openpilot.selfdrive.modeld.modeld" 2>/dev/null || true
pkill -f "polaris_onroad_demo.py" 2>/dev/null || true
pkill -f "openpilot.selfdrive.ui.ui" 2>/dev/null || true
sleep 1

echo "[1/4] Starting VisionIPC MP4 road streamer: $VIDEO (start=${START_SEC}s)..."
nohup python3 /data/openpilot/play_video_openpilot.py "$VIDEO" --start "$START_SEC" > /tmp/polaris_video_cam.log 2>&1 < /dev/null &
sleep 2

echo "[2/4] Starting 60 km/h onroad + lead-car state bridge..."
nohup python3 /data/openpilot/polaris_onroad_demo.py > /tmp/polaris_bench.log 2>&1 < /dev/null &
sleep 1

echo "[3/4] Starting live Adreno 630 GPU modeld (20 Hz)..."
nohup python3 -c "from openpilot.selfdrive.modeld.modeld import main; main(demo=True)" > /tmp/polaris_modeld.log 2>&1 < /dev/null &
sleep 3

echo "[4/4] Starting 2160x1080 Chinese openpilot Onroad UI..."
nohup python3 -m openpilot.selfdrive.ui.ui > /tmp/polaris_ui.log 2>&1 < /dev/null &
sleep 3

ps -ef | grep -E "play_video_openpilot|modeld|polaris_onroad_demo|selfdrive.ui.ui" | grep -v grep
echo "VIDEO DEMO LIVE ON MIX 2S SCREEN!"
