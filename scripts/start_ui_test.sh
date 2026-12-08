#!/usr/bin/env bash
set +e
chmod +x /data/openpilot/launch_openpilot_polaris.sh
chown comma: /data/openpilot/launch_openpilot_polaris.sh

echo "=== Testing webcamerad & messaging imports ==="
PYTHONPATH=/data/openpilot /usr/local/venv/bin/python -c "import msgq.visionipc, openpilot.cereal.messaging, openpilot.system.camerad.webcam.camerad; print('WEBCAMERAD_IMPORTS_OK')"

echo "=== Stopping setup UI and launching openpilot native UI ==="
systemctl stop comma.service 2>/dev/null || true
pkill -f "/usr/comma/agnos-apps/setup" 2>/dev/null || true
pkill -f "openpilot.selfdrive.ui.ui" 2>/dev/null || true
sleep 1

su - comma -c "nohup /data/openpilot/launch_openpilot_polaris.sh ui >/tmp/op_ui.log 2>&1 </dev/null &"
sleep 6
ps -ef | grep -E "selfdrive\.ui|magic" | grep -v grep
echo "=== /tmp/op_ui.log ==="
tail -n 25 /tmp/op_ui.log
/usr/comma/screen screenshot --now /tmp/openpilot_ui.png 2>&1
ls -lh /tmp/openpilot_ui.png
