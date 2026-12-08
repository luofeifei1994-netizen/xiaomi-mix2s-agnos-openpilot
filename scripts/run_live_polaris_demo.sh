#!/usr/bin/env bash
# Live end-to-end Xiaomi MIX 2S (polaris) native openpilot demo:
#   Sony IMX363 (1928x1208 @ 20Hz via Spectra 280 IFE)
#   -> Adreno 630 tinygrad QCOM modeld (driving_tinygrad.pkl @ 20Hz)
#   -> Full-screen 2160x1080 openpilot Onroad AugmentedRoadView HUD
set -e

export PATH="/usr/local/venv/bin:$PATH"
export PYTHONPATH="/data/openpilot:/data/openpilot/tinygrad_repo"
export HOME=/home/comma
export XDG_CACHE_HOME=/data/tmp/cache
export TMPDIR=/data/tmp
export DEV=QCOM IMAGE=1 FLOAT16=1 NOLOCALS=1 JIT_BATCH_SIZE=0 OPENPILOT_HACKS=1

cd /data/openpilot

# Ensure magic.service (DRM fd broker /tmp/drmfd.sock) is active, stop competing UI/camerad/modeld
sudo systemctl start magic.service 2>/dev/null || true
pkill -f "/usr/comma/agnos-apps/setup" 2>/dev/null || true
pkill -f "openpilot.selfdrive.ui.ui" 2>/dev/null || true
pkill -f "/system/camerad/camerad" 2>/dev/null || true
pkill -f "openpilot.selfdrive.modeld.modeld" 2>/dev/null || true
pkill -f "polaris_onroad_demo.py" 2>/dev/null || true
sleep 1

echo "[1/4] Starting native Sony IMX363 camerad (Spectra 280 IFE -> 1928x1208 @ 20Hz)..."
DISABLE_ROAD=1 DISABLE_DRIVER=1 /data/openpilot/openpilot/system/camerad/camerad > /tmp/polaris_camerad.log 2>&1 &
sleep 2

echo "[2/4] Starting bench onroad state publisher..."
python3 /data/openpilot/polaris_onroad_demo.py > /tmp/polaris_bench.log 2>&1 &
sleep 1

echo "[3/4] Starting live Adreno 630 GPU modeld (20Hz)..."
python3 -c "from openpilot.selfdrive.modeld.modeld import main; main(demo=True)" > /tmp/polaris_modeld.log 2>&1 &
sleep 3

echo "[4/4] Starting full-screen 2160x1080 openpilot Onroad UI..."
nohup python3 -m openpilot.selfdrive.ui.ui > /tmp/polaris_ui.log 2>&1 &
sleep 3

ps -ef | grep -E "camerad|modeld|polaris_onroad_demo|selfdrive.ui.ui" | grep -v grep
echo "LIVE ONROAD DEMO RUNNING ON MIX 2S SCREEN!"
