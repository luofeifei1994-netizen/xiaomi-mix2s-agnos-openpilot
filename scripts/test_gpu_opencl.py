#!/usr/bin/env python3
"""Verify Adreno 630 GPU (/dev/kgsl-3d0), OpenCL/EGL, and tinygrad QCOM compute on polaris AGNOS."""
import ctypes
import fcntl
import os
import struct
import time

print("=== 1. Testing /dev/kgsl-3d0 (Adreno 630 KGSL + Xiaomi a630_zap PIL) ===")
fd = os.open("/dev/kgsl-3d0", os.O_RDWR)
print(f"Opened /dev/kgsl-3d0 fd={fd}")

# IOCTL_KGSL_DEVICE_GETPROPERTY = _IOWR(0x09, 0x02, struct kgsl_device_getproperty)
# struct kgsl_device_getproperty { unsigned int type; void *value; size_t sizebytes; } -> 24 bytes on arm64
# KGSL_PROP_DEVICE_INFO = 1 -> struct kgsl_devinfo (40 bytes)
KGSL_IOC_TYPE = 0x09
_IOC_WRITE = 1
_IOC_READ = 2
def _IOWR(t, nr, size):
    return ((_IOC_READ | _IOC_WRITE) << 30) | (size << 16) | (t << 8) | nr

devinfo = ctypes.create_string_buffer(64)
prop = struct.pack("I4xQQ", 1, ctypes.addressof(devinfo), 40)
prop_buf = ctypes.create_string_buffer(prop)
fcntl.ioctl(fd, _IOWR(KGSL_IOC_TYPE, 0x02, 24), prop_buf)
dev_id, chip_id, mmu_en, gmem_addr, gmem_size = struct.unpack("<III4xQQ", devinfo.raw[:32])
print(f"KGSL dev_id={dev_id} chip_id=0x{chip_id:08x} (Adreno {(chip_id>>24)&0xff}.{(chip_id>>16)&0xff}.{(chip_id>>8)&0xff}.{chip_id&0xff}) mmu={mmu_en} gmem={gmem_size//1024}KiB")
os.close(fd)

print("\n=== 2. Checking OpenCL / pyopencl / tinygrad in AGNOS venv ===")
try:
    import pyopencl as cl
    for plat in cl.get_platforms():
        print("OpenCL Platform:", plat.name, plat.version)
        for dev in plat.get_devices():
            print("  Device:", dev.name, f"CU={dev.max_compute_units} freq={dev.max_clock_frequency}MHz mem={dev.global_mem_size//(1024*1024)}MiB")
except Exception as e:
    print("pyopencl:", repr(e))

try:
    os.environ["QCOM"] = "1"
    from tinygrad import Tensor, Device
    print("tinygrad default device:", Device.DEFAULT)
    a = Tensor.ones(512, 512).realize()
    b = Tensor.ones(512, 512).realize()
    t0 = time.monotonic()
    c = (a @ b).realize()
    dt = (time.monotonic() - t0) * 1000
    val = c[0, 0].item()
    print(f"tinygrad QCOM Adreno 630 512x512 matmul OK! val={val} (expected 512.0), time={dt:.2f}ms")
except Exception as e:
    print("tinygrad QCOM:", repr(e))
