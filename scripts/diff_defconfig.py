#!/usr/bin/env python3
"""Compare commaai/agnos-kernel-sdm845 tici_defconfig against polaris 4.9 defconfig."""
from pathlib import Path


def parse_cfg(paths):
    d = {}
    for p in paths:
        for line in Path(p).read_text().splitlines():
            line = line.strip()
            if line.startswith("CONFIG_") and "=" in line:
                k, v = line.split("=", 1)
                d[k] = v
            elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
                d[line.split()[1]] = "n"
    return d


root = Path("/mnt/data/agnos-polaris")
tici = parse_cfg([root / "agnos-kernel-sdm845/arch/arm64/configs/tici_defconfig"])
pol = parse_cfg([
    root / "android_kernel_xiaomi_sdm845/arch/arm64/configs/vendor/xiaomi/mi845_defconfig",
    root / "android_kernel_xiaomi_sdm845/arch/arm64/configs/vendor/xiaomi/polaris.config",
])

prefixes = (
    "CONFIG_CGROUP", "CONFIG_NAMESPACES", "CONFIG_USER_NS", "CONFIG_PID_NS",
    "CONFIG_NET_NS", "CONFIG_IPC_NS", "CONFIG_UTS_NS", "CONFIG_OVERLAY_FS",
    "CONFIG_TMPFS", "CONFIG_DEVTMPFS", "CONFIG_FHANDLE", "CONFIG_AUTOFS",
    "CONFIG_ANDROID_PARANOID", "CONFIG_SECURITY_SELINUX", "CONFIG_USB_CONFIGFS",
    "CONFIG_USB_FUNCTIONFS", "CONFIG_USB_ETH", "CONFIG_USB_F_NCM",
    "CONFIG_VT", "CONFIG_FRAMEBUFFER_CONSOLE", "CONFIG_DRM_FBDEV",
    "CONFIG_EXT4", "CONFIG_F2FS", "CONFIG_VFAT", "CONFIG_BLK_DEV_LOOP",
    "CONFIG_SYSVIPC", "CONFIG_POSIX_MQUEUE", "CONFIG_FANOTIFY", "CONFIG_INOTIFY",
    "CONFIG_SECCOMP", "CONFIG_BPF", "CONFIG_QCA_CLD_WLAN", "CONFIG_CNSS",
    "CONFIG_MSM_KGSL", "CONFIG_MEDIA_", "CONFIG_VIDEO_", "CONFIG_USB_VIDEO_CLASS",
    "CONFIG_USB_SERIAL", "CONFIG_USB_ACM", "CONFIG_QCOM_", "CONFIG_MSM_",
)

print("=== In TICI (=y/m) but different in POLARIS (selected subsystems) ===")
for k in sorted(tici):
    if tici[k] in ("y", "m") and pol.get(k, "n") != tici[k]:
        if k.startswith(prefixes):
            print(f"  {k}: tici={tici[k]} polaris={pol.get(k, 'unset')}")

print("\n=== Critical Linux / systemd / AGNOS flags ===")
critical = [
    "CONFIG_ANDROID_PARANOID_NETWORK",
    "CONFIG_SECURITY_SELINUX",
    "CONFIG_SECURITY_SELINUX_BOOTPARAM",
    "CONFIG_SECURITY_SELINUX_DEVELOP",
    "CONFIG_INITRAMFS_FORCE",
    "CONFIG_BUILD_ARM64_APPENDED_DTB_IMAGE",
    "CONFIG_BUILD_ARM64_DT_OVERLAY",
    "CONFIG_CMDLINE",
    "CONFIG_CMDLINE_FORCE",
    "CONFIG_CMDLINE_EXTEND",
    "CONFIG_USB_CONFIGFS_F_FS",
    "CONFIG_USB_CONFIGFS_NCM",
    "CONFIG_USB_CONFIGFS_RNDIS",
    "CONFIG_USB_G_ANDROID",
    "CONFIG_DEVTMPFS",
    "CONFIG_DEVTMPFS_MOUNT",
    "CONFIG_TMPFS_POSIX_ACL",
    "CONFIG_TMPFS_XATTR",
    "CONFIG_BLK_DEV_INITRD",
    "CONFIG_EXT4_FS",
    "CONFIG_EXT4_FS_POSIX_ACL",
    "CONFIG_EXT4_FS_SECURITY",
    "CONFIG_FHANDLE",
    "CONFIG_CGROUPS",
    "CONFIG_MEMCG",
    "CONFIG_CGROUP_PIDS",
    "CONFIG_CGROUP_SCHED",
    "CONFIG_CPUSETS",
    "CONFIG_CGROUP_CPUACCT",
    "CONFIG_NAMESPACES",
    "CONFIG_UTS_NS",
    "CONFIG_IPC_NS",
    "CONFIG_USER_NS",
    "CONFIG_PID_NS",
    "CONFIG_NET_NS",
    "CONFIG_OVERLAY_FS",
    "CONFIG_SYSVIPC",
    "CONFIG_POSIX_MQUEUE",
    "CONFIG_FANOTIFY",
    "CONFIG_AUTOFS4_FS",
    "CONFIG_SHMEM",
    "CONFIG_WIREGUARD",
    "CONFIG_UINPUT",
    "CONFIG_HIDRAW",
    "CONFIG_USB_HIDDEV",
]
for k in critical:
    print(f"  {k}: tici={tici.get(k, 'unset')} polaris={pol.get(k, 'unset')}")
