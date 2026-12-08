#!/usr/bin/env bash
set +e

echo "================ AGNOS POLARIS BRINGUP CHECK ================"
echo "--- Kernel & OS ---"
uname -a
cat /POLARIS /VERSION /BUILD 2>/dev/null
echo "CMDLINE: $(cat /proc/cmdline)"

echo ""
echo "--- Mounts ---"
df -h / /data /cache /firmware /dsp /persist /tmp /var /home 2>/dev/null

echo ""
echo "--- Systemd Services ---"
systemctl --failed --no-pager
for s in boot adbd ssh wifi magic comma polaris-usb-net; do
  printf "  %-18s : %s\n" "$s" "$(systemctl is-active ${s}.service 2>/dev/null)"
done

echo ""
echo "--- Qualcomm Subsystems ---"
for d in /sys/bus/msm_subsys/devices/subsys*; do
  [ -d "$d" ] && printf "  %-10s : %s\n" "$(cat "$d/name" 2>/dev/null)" "$(cat "$d/state" 2>/dev/null)"
done

echo ""
echo "--- Device Nodes & Display ---"
ls -la /dev/kgsl-3d0 /dev/adsprpc-smd /dev/ion /dev/dri/card0 /dev/video33 /dev/input/by-path/platform-894000.i2c-event 2>&1
echo "Backlight: $(cat /sys/class/backlight/panel0-backlight/brightness 2>/dev/null)/$(cat /sys/class/backlight/panel0-backlight/max_brightness 2>/dev/null) bl_power=$(cat /sys/class/backlight/panel0-backlight/bl_power 2>/dev/null)"
echo "DRM modes: $(cat /sys/class/drm/card0-DSI-1/modes 2>/dev/null | tr '\n' ' ')"
echo "DRM socket: $(ls -la /tmp/drmfd.sock 2>&1)"

echo ""
echo "--- Network (USB NCM + Wi-Fi) ---"
ip -brief addr
nmcli -t -f DEVICE,TYPE,STATE device 2>/dev/null

echo ""
echo "--- Key dmesg Lines (GPU/Wi-Fi/DRM/Touch/Camera/Firmware) ---"
dmesg | grep -iE 'kgsl|a630|zap|ipa|wlan|cnss|subsys|mdss|sde|dsi|synaptics|cam_req|firmware.*fail|PIL' | tail -n 50
