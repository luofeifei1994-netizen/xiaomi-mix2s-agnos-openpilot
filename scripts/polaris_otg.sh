#!/usr/bin/env bash
# Switch Xiaomi MIX 2S (polaris) USB-C port between Device (ADB+NCM) and Host (OTG for Panda / UVC webcam)
# Note: With a USB-C PD Hub supporting DRP/PR_SWAP, Host mode automatically engages on plug-in.
set -e
MODE=${1:-status}
OTG_DIR=/sys/class/dual_role_usb/otg_default

case "$MODE" in
  status)
    echo "mode            : $(cat $OTG_DIR/mode)"
    echo "power_role      : $(cat $OTG_DIR/power_role)"
    echo "data_role       : $(cat $OTG_DIR/data_role)"
    echo "supported_modes : $(cat $OTG_DIR/supported_modes)"
    echo "usb devices     :"
    lsusb 2>/dev/null || ls /sys/bus/usb/devices/
    ;;
  host|dfp)
    echo "Switching USB-C to Host (DFP) mode for Panda / UVC camera..."
    echo dfp > "$OTG_DIR/mode"
    echo source > "$OTG_DIR/power_role" 2>/dev/null || true
    echo host > "$OTG_DIR/data_role" 2>/dev/null || true
    ;;
  device|ufp)
    echo "Switching USB-C back to Device (UFP) mode for ADB + NCM..."
    echo ufp > "$OTG_DIR/mode"
    echo sink > "$OTG_DIR/power_role" 2>/dev/null || true
    echo device > "$OTG_DIR/data_role" 2>/dev/null || true
    ;;
  *)
    echo "Usage: $0 [status|host|device]"
    exit 1
    ;;
esac
