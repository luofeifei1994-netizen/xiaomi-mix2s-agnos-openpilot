#!/usr/bin/env bash
# Helper launcher for openpilot on Xiaomi MIX 2S (polaris) AGNOS 20.8
set -euo pipefail

export PYTHONPATH=/data/openpilot
export HOME=/home/comma
export XDG_CACHE_HOME=/data/tmp/cache
export TMPDIR=/data/tmp
export PATH=/usr/local/venv/bin:/usr/local/bin:/usr/bin:/bin
export DEV=QCOM
export IMAGE=1
export FLOAT16=1
export NOLOCALS=1
export JIT_BATCH_SIZE=0
export OPENPILOT_HACKS=1

mkdir -p /data/tmp/cache
cd /data/openpilot

MODE=${1:-ui}
case "$MODE" in
  ui)
    echo "Launching openpilot 2160x1080 native UI on MIX 2S..."
    pkill -f "/usr/comma/agnos-apps/setup" 2>/dev/null || true
    exec /usr/local/venv/bin/python -m openpilot.selfdrive.ui.ui
    ;;
  camerad)
    echo "Launching native Sony IMX363 Spectra 280 camerad (wideRoad 1928x1208)..."
    export DISABLE_ROAD=${DISABLE_ROAD:-1}
    export DISABLE_DRIVER=${DISABLE_DRIVER:-1}
    exec /data/openpilot/openpilot/system/camerad/camerad
    ;;
  webcam)
    CAM_ID=${2:-3}
    echo "Launching openpilot webcamerad on /dev/video${CAM_ID}..."
    export USE_WEBCAM=1
    export ROAD_CAM="$CAM_ID"
    exec /usr/local/venv/bin/python -m openpilot.system.camerad.webcam.camerad
    ;;
  bench)
    echo "Benchmarking dmonitoring_model.onnx & driving_supercombo.onnx on Adreno 630 (QCOM)..."
    taskset -c 0-7 /usr/local/venv/bin/python /data/openpilot/tinygrad_repo/examples/openpilot/compile_onnx.py \
      /data/openpilot/openpilot/selfdrive/modeld/models/driving_supercombo.onnx \
      /data/openpilot/openpilot/selfdrive/modeld/models/driving_tinygrad.pkl \
      --out-of-band --benchmark-runs 10
    ;;
  *)
    echo "Usage: $0 [ui|camerad|webcam <video_id>|bench]"
    exit 1
    ;;
esac
