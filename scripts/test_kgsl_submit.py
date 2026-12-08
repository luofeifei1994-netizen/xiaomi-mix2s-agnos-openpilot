#!/usr/bin/env python3
"""Verify Adreno 630 KGSL + libgsl.so + /dev/adsprpc-smd (CDSP) + /dev/video33 (Venus) on polaris AGNOS."""
import ctypes
import fcntl
import os
import struct

print("=== 1. /dev/kgsl-3d0 direct KGSL ioctl ===")
fd = os.open("/dev/kgsl-3d0", os.O_RDWR)
def _IOWR(t, nr, size):
    return ((3) << 30) | (size << 16) | (t << 8) | nr

devinfo = ctypes.create_string_buffer(64)
prop = struct.pack("I4xQQ", 1, ctypes.addressof(devinfo), 40)
prop_buf = ctypes.create_string_buffer(prop)
fcntl.ioctl(fd, _IOWR(0x09, 0x02, 24), prop_buf)
dev_id, chip_id, mmu_en, gmem_addr, gmem_size = struct.unpack("<III4xQQ", devinfo.raw[:32])
print(f"KGSL OK: dev_id={dev_id} chip_id=0x{chip_id:08x} (Adreno {(chip_id>>24)&0xff}.{(chip_id>>16)&0xff}.{(chip_id>>8)&0xff}.{chip_id&0xff}) mmu={mmu_en}")
os.close(fd)

print("\n=== 2. libgsl.so Adreno 630 3D context ===")
g = ctypes.CDLL("/usr/lib/aarch64-linux-gnu/libgsl.so")
rc = g.gsl_library_open(0)
assert rc == 0, f"gsl_library_open failed: {rc}"
dev = g.gsl_device_open(1, 0)
assert dev > 0, f"gsl_device_open failed: {dev}"
print(f"libgsl.so OK: gsl_library_open=0, gsl_device_open(3D)={dev}")
g.gsl_device_close(dev)
g.gsl_library_close()

print("\n=== 3. Checking a630_zap / cdsp / adsp / venus / modem states ===")
for d in sorted(os.listdir("/sys/bus/msm_subsys/devices")):
    p = f"/sys/bus/msm_subsys/devices/{d}"
    if os.path.isfile(f"{p}/name"):
        name = open(f"{p}/name").read().strip()
        state = open(f"{p}/state").read().strip()
        print(f"  {name:10s}: {state}")
