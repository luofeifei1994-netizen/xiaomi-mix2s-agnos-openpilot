#!/usr/bin/env bash
set -euo pipefail

WORK=/mnt/data/agnos-polaris
KSRC=$WORK/android_kernel_xiaomi_sdm845
KOUT=$WORK/out-kernel
OUT=$WORK/output
TOOLCHAIN=$WORK/toolchains/gcc-arm-9.2-2019.12-x86_64-aarch64-none-linux-gnu/bin/aarch64-none-linux-gnu-
MKBOOTIMG=$WORK/agnos-builder/tools/mkbootimg
ROOT_DEV=${ROOT_DEV:-/dev/sde48}

mkdir -p "$KOUT" "$OUT"

export ARCH=arm64
export SUBARCH=arm64
export CROSS_COMPILE="$TOOLCHAIN"
export KCFLAGS="-w"
export KBUILD_BUILD_USER="agnos"
export KBUILD_BUILD_HOST="polaris"

cd "$KSRC"

echo "=== [1/4] Merging defconfig (mi845_defconfig + polaris.config + agnos_polaris.config) ==="
make O="$KOUT" vendor/xiaomi/mi845_defconfig
./scripts/kconfig/merge_config.sh -m -O "$KOUT" \
  "$KOUT/.config" \
  "$KSRC/arch/arm64/configs/vendor/xiaomi/polaris.config" \
  "$WORK/agnos_polaris.config"
make O="$KOUT" olddefconfig

echo "=== [2/4] Verifying critical AGNOS kernel options ==="
for opt in \
  CONFIG_DEVTMPFS CONFIG_DEVTMPFS_MOUNT CONFIG_FHANDLE CONFIG_CGROUPS \
  CONFIG_CPUSETS CONFIG_MEMCG CONFIG_OVERLAY_FS CONFIG_USB_CONFIGFS_F_FS \
  CONFIG_USB_CONFIGFS_NCM CONFIG_ANDROID_PARANOID_NETWORK CONFIG_QCA_CLD_WLAN \
  CONFIG_MACH_XIAOMI_D5X CONFIG_TOUCHSCREEN_SYNAPTICS_DSX_CORE_FORCE; do
  grep -E "^(${opt}=|# ${opt} is not set)" "$KOUT/.config" || echo "  (missing: $opt)"
done

echo "=== [3/4] Compiling Image.gz-dtb with $(nproc) cores ==="
make -j"$(nproc)" O="$KOUT" Image.gz-dtb

echo "=== [4/4] Packing agnos-polaris-boot.img (root=${ROOT_DEV}) ==="
# Create a minimal valid empty gzipped cpio ramdisk so ABL never rejects ramdisk_size == 0
EMPTY_RD="$WORK/out-kernel/empty-ramdisk.cpio.gz"
printf '' | cpio -o -H newc 2>/dev/null | gzip -9 > "$EMPTY_RD"

CMDLINE="console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xA84000 androidboot.hardware=qcom androidboot.console=ttyMSM0 ehci-hcd.park=3 lpm_levels.sleep_disabled=1 service_locator.enable=1 swiotlb=2048 androidboot.configfs=true androidboot.usbcontroller=a600000.dwc3 androidboot.boot_devices=soc/1d84000.ufshc androidboot.selinux=permissive firmware_class.path=/firmware/image net.ifnames=0 root=${ROOT_DEV} ro rootwait init=/usr/comma/init"

python3 "$MKBOOTIMG" \
  --kernel "$KOUT/arch/arm64/boot/Image.gz-dtb" \
  --ramdisk "$EMPTY_RD" \
  --cmdline "$CMDLINE" \
  --pagesize 4096 \
  --base 0x00000000 \
  --kernel_offset 0x00008000 \
  --ramdisk_offset 0x01000000 \
  --tags_offset 0x00000100 \
  --output "$OUT/agnos-polaris-boot.img"

ls -lh "$KOUT/arch/arm64/boot/Image.gz-dtb" "$OUT/agnos-polaris-boot.img"
echo "DONE: $OUT/agnos-polaris-boot.img"
