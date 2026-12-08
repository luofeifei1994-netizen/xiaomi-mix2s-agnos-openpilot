#!/usr/bin/env bash
set -euo pipefail

WORK=/mnt/data/agnos-polaris
OFFICIAL_RAW=$WORK/official/system.raw.img
WORK_RAW=$WORK/work/system-polaris.raw.img
MNT=/mnt/agnos_polaris_rw
OVERLAY=$WORK/overlay
FW_DIR=$WORK/polaris-firmware
WIFI_INI=$WORK/android_device_xiaomi_sdm845-common/wifi/WCNSS_qcom_cfg.ini
OUT=$WORK/output

mkdir -p "$WORK/work" "$MNT" "$OUT"

echo "=== [1/5] Copying clean official AGNOS 20.8 system.raw.img ==="
cp --sparse=always "$OFFICIAL_RAW" "$WORK_RAW"

cleanup() {
  if mountpoint -q "$MNT"; then
    sync
    umount "$MNT"
  fi
}
trap cleanup EXIT

echo "=== [2/5] Mounting rootfs read-write ==="
mount -o rw,loop "$WORK_RAW" "$MNT"

echo "=== [3/5] Installing Xiaomi MIX 2S (polaris) signed firmware blobs ==="
# Replace comma-signed GPU/IPA/Camera firmware with Xiaomi-signed polaris blobs
rm -f "$MNT"/lib/firmware/a630_zap.* "$MNT"/lib/firmware/ipa_fws.* "$MNT"/lib/firmware/CAMERA_ICP.elf
cp -av "$FW_DIR"/* "$MNT/lib/firmware/"
chmod 644 "$MNT"/lib/firmware/*.bin "$MNT"/lib/firmware/*.fw "$MNT"/lib/firmware/*.elf "$MNT"/lib/firmware/*.mdt "$MNT"/lib/firmware/*.b0* "$MNT"/lib/firmware/*.prog "$MNT"/lib/firmware/*.coeff 2>/dev/null || true

# Use Xiaomi sdm845 Wi-Fi config; remove comma bdwlan so WCN3990 uses polaris /firmware/image/bdwlan.*
if [ -f "$WIFI_INI" ]; then
  mkdir -p "$MNT/lib/firmware/wlan/qca_cld"
  cp -av "$WIFI_INI" "$MNT/lib/firmware/wlan/qca_cld/WCNSS_qcom_cfg.ini"
  chmod 644 "$MNT/lib/firmware/wlan/qca_cld/WCNSS_qcom_cfg.ini"
fi
rm -rf "$MNT/usr/comma/wlan"

echo "=== [4/5] Applying polaris AGNOS userspace overlay ==="
install -m 755 "$OVERLAY/usr/comma/boot.sh" "$MNT/usr/comma/boot.sh"
install -m 755 "$OVERLAY/usr/sbin/abctl" "$MNT/usr/sbin/abctl"
install -m 755 "$OVERLAY/usr/comma/polaris_usb_net.sh" "$MNT/usr/comma/polaris_usb_net.sh"
install -m 644 "$OVERLAY/usr/lib/systemd/system/polaris-usb-net.service" "$MNT/usr/lib/systemd/system/polaris-usb-net.service"
if [ -s "$OVERLAY/usr/comma/setup_keys" ]; then
  install -m 644 "$OVERLAY/usr/comma/setup_keys" "$MNT/usr/comma/setup_keys"
else
  echo "  (note: overlay/usr/comma/setup_keys not provided; skipping default SSH key injection)"
fi

# Enable polaris USB NCM static IP service
ln -sfn /usr/lib/systemd/system/polaris-usb-net.service \
  "$MNT/etc/systemd/system/multi-user.target.wants/polaris-usb-net.service"

# Guard touch_count in comma.sh for polaris
sed -i 's|elif (( "$(cat /sys/class/input/input2/device/touch_count)" > 4 )); then|elif [ -f /sys/class/input/input2/device/touch_count ] \&\& (( "$(cat /sys/class/input/input2/device/touch_count)" > 4 )); then|' "$MNT/usr/comma/comma.sh"

# Make uevent-helper.service resilient when no USB host devices are attached
sed -i 's|chmod 664 /dev/bus/usb/\*/\*|chmod 664 /dev/bus/usb/*/* 2>/dev/null \|\| true|' "$MNT/usr/lib/systemd/system/uevent-helper.service"

# Mask comma-3-only hardware services that don't apply to Xiaomi MIX 2S
for svc in lte.service modem.service power_monitor.service power_drop_monitor.service ultimate_provisioning.service brightnessd.service; do
  rm -f "$MNT/etc/systemd/system/multi-user.target.wants/$svc"
  ln -sfn /dev/null "$MNT/etc/systemd/system/$svc"
done

# Stamp polaris port marker
echo "polaris-agnos-port $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$MNT/POLARIS"

df -h "$MNT"
sync
umount "$MNT"

echo "=== [5/5] Checking ext4 filesystem and converting to Android sparse image ==="
e2fsck -f -p "$WORK_RAW" || e2fsck -f -y "$WORK_RAW" || true
python3 "$WORK/sparse_img.py" img2simg "$WORK_RAW" "$OUT/agnos-polaris-system.img"

ls -lh "$OUT/agnos-polaris-system.img" "$OUT/agnos-polaris-boot.img"
echo "DONE: $OUT/agnos-polaris-system.img"
