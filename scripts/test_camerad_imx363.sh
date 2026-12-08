#!/usr/bin/env bash
set +e
pkill -f "system/camerad/camerad" 2>/dev/null || true
sleep 0.5

export PYTHONPATH=/data/openpilot
export DEBUG_FRAMES=1
export DISABLE_ROAD=1
export DISABLE_DRIVER=1

echo "=== Starting native Sony IMX363 camerad (wideRoad 1928x1208 RAW10 -> Spectra 280 IFE -> NV12) ==="
rm -f /dev/shm/msgq_visionipc_camerad_* /tmp/imx363_live.png /tmp/imx363_live.nv12
chmod 1777 /dev/shm
su - comma -c "PYTHONPATH=/data/openpilot DISABLE_ROAD=1 DISABLE_DRIVER=1 timeout 12 /data/openpilot/openpilot/system/camerad/camerad" >/tmp/camerad_imx363.log 2>&1 &
CAM_PID=$!
sleep 2

if kill -0 "$CAM_PID" 2>/dev/null; then
  echo "camerad is RUNNING (pid=$CAM_PID)! Grabbing live VisionIPC frame..."
  su - comma -c "PYTHONPATH=/data/openpilot /usr/local/venv/bin/python /tmp/grab_imx363_frame.py"
else
  echo "camerad exited early!"
fi

kill "$CAM_PID" 2>/dev/null || true
wait "$CAM_PID" 2>/dev/null || true

echo "=== camerad log ==="
cat /tmp/camerad_imx363.log
echo "=== recent camera dmesg ==="
dmesg | grep -iE "CAM-|cam_|csiphy|ife|isp|sensor" | tail -n 25
