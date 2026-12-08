#!/usr/bin/env bash
# Persistent AGNOS boot entrypoint for Xiaomi MIX 2S (polaris) native openpilot
# Executed automatically by comma.service (/usr/comma/comma.sh -> exec /data/continue.sh)
set -u

export PATH="/usr/local/venv/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONPATH="/data/openpilot:/data/openpilot/tinygrad_repo"
export HOME="/home/comma"
export XDG_CACHE_HOME="/data/tmp/cache"
export TMPDIR="/data/tmp"
export DEV=QCOM IMAGE=1 FLOAT16=1 NOLOCALS=1 JIT_BATCH_SIZE=0 OPENPILOT_HACKS=1

mkdir -p /data/tmp/cache
cd /data/openpilot

# Mark boot healthy & keep ADB/SSH permanently enabled
sudo /usr/sbin/abctl --set_success 2>/dev/null || true
if [ -d /data/params/d ]; then
  echo -n 1 > /data/params/d/AdbEnabled
  echo -n 1 > /data/params/d/SshEnabled
fi

# Wait for DRM fd broker (magic.service) and Spectra camera req-mgr
for _ in $(seq 1 100); do
  if [ -S /tmp/drmfd.sock ] && [ -e /dev/v4l/by-path/platform-soc:qcom_cam-req-mgr-video-index0 ]; then
    break
  fi
  sleep 0.2
done

# Kill any leftover setup or old processes
pkill -f "/usr/comma/setup" 2>/dev/null || true
pkill -f "/system/camerad/camerad" 2>/dev/null || true
pkill -f "openpilot.selfdrive.modeld.modeld" 2>/dev/null || true
pkill -f "polaris_onroad_demo.py" 2>/dev/null || true
pkill -f "openpilot.selfdrive.ui.ui" 2>/dev/null || true
sleep 0.5

# Helper: supervised background runner
run_supervised() {
  local log_file="$1"
  shift
  (
    while true; do
      "$@" >> "$log_file" 2>&1
      sleep 2
    done
  ) &
}

# 1. Native Sony IMX363 camerad (Spectra 280 IFE -> 1928x1208 @ 20Hz)
run_supervised /tmp/polaris_camerad.log env DISABLE_ROAD=1 DISABLE_DRIVER=1 /data/openpilot/openpilot/system/camerad/camerad
sleep 2

# 2. Bench onroad state publisher (skip if /data/polaris_offroad exists)
if [ ! -f /data/polaris_offroad ]; then
  run_supervised /tmp/polaris_bench.log /usr/local/venv/bin/python /data/openpilot/polaris_onroad_demo.py
  sleep 0.5
fi

# 3. Live Adreno 630 GPU modeld (driving_tinygrad.pkl @ 20Hz)
run_supervised /tmp/polaris_modeld.log /usr/local/venv/bin/python -c "from openpilot.selfdrive.modeld.modeld import main; main(demo=True)"
sleep 2

# 4. Full-screen 2160x1080 Chinese openpilot UI (foreground supervised loop)
while true; do
  /usr/local/venv/bin/python -m openpilot.selfdrive.ui.ui >> /tmp/polaris_ui.log 2>&1
  sleep 2
done
