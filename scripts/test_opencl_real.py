#!/usr/bin/env python3
"""End-to-end OpenCL compute test on Xiaomi MIX 2S Adreno 630 via AGNOS libOpenCL / libCB."""
import ctypes
import ctypes.util
import os
import time

lib_path = None
for cand in [
    "/usr/lib/aarch64-linux-gnu/libOpenCL.so",
    "/usr/lib/aarch64-linux-gnu/libOpenCL.so.1",
    "/usr/lib/aarch64-linux-gnu/libCB.so",
    ctypes.util.find_library("OpenCL"),
]:
    if cand and os.path.exists(cand):
        lib_path = cand
        break

print("Using OpenCL library:", lib_path)
cl = ctypes.CDLL(lib_path)

cl_uint = ctypes.c_uint32
cl_int = ctypes.c_int32
cl_ulong = ctypes.c_uint64
cl_platform_id = ctypes.c_void_p
cl_device_id = ctypes.c_void_p

num_plats = cl_uint(0)
err = cl.clGetPlatformIDs(0, None, ctypes.byref(num_plats))
assert err == 0 and num_plats.value > 0, f"clGetPlatformIDs count failed: err={err}, n={num_plats.value}"
plats = (cl_platform_id * num_plats.value)()
cl.clGetPlatformIDs(num_plats.value, plats, None)

def get_info_str(fn, obj, param):
    buf = ctypes.create_string_buffer(256)
    sz = ctypes.c_size_t(0)
    fn(obj, cl_uint(param), 256, buf, ctypes.byref(sz))
    return buf.value.decode("utf-8", errors="replace")

for i, p in enumerate(plats):
    pname = get_info_str(cl.clGetPlatformInfo, p, 0x0902)
    pver = get_info_str(cl.clGetPlatformInfo, p, 0x0901)
    print(f"Platform[{i}]: {pname} ({pver})")
    num_devs = cl_uint(0)
    err = cl.clGetDeviceIDs(p, cl_ulong(0xFFFFFFFF), 0, None, ctypes.byref(num_devs))
    assert err == 0 and num_devs.value > 0, f"clGetDeviceIDs failed: err={err}"
    devs = (cl_device_id * num_devs.value)()
    cl.clGetDeviceIDs(p, cl_ulong(0xFFFFFFFF), num_devs.value, devs, None)
    for j, d in enumerate(devs):
        dname = get_info_str(cl.clGetDeviceInfo, d, 0x102B)
        dver = get_info_str(cl.clGetDeviceInfo, d, 0x102F)
        cu = cl_uint(0)
        freq = cl_uint(0)
        mem = cl_ulong(0)
        cl.clGetDeviceInfo(d, cl_uint(0x1002), 4, ctypes.byref(cu), None)
        cl.clGetDeviceInfo(d, cl_uint(0x100C), 4, ctypes.byref(freq), None)
        cl.clGetDeviceInfo(d, cl_uint(0x101F), 8, ctypes.byref(mem), None)
        print(f"  Device[{j}]: {dname} | {dver} | CU={cu.value} | max_freq={freq.value}MHz | global_mem={mem.value//(1024*1024)}MiB")

# Run an actual OpenCL GPU kernel on Device[0]
dev = devs[0]
cl.clCreateContext.restype = ctypes.c_void_p
cl.clCreateCommandQueue.restype = ctypes.c_void_p
cl.clCreateBuffer.restype = ctypes.c_void_p
cl.clCreateProgramWithSource.restype = ctypes.c_void_p
cl.clCreateKernel.restype = ctypes.c_void_p

err = cl_int(0)
ctx = cl.clCreateContext(None, 1, ctypes.byref(dev), None, None, ctypes.byref(err))
assert err.value == 0, f"clCreateContext failed: {err.value}"
q = cl.clCreateCommandQueue(ctx, dev, cl_ulong(0), ctypes.byref(err))
assert err.value == 0, f"clCreateCommandQueue failed: {err.value}"

src = b"__kernel void vadd(__global const float* a, __global const float* b, __global float* c) { int i = get_global_id(0); c[i] = a[i] * 2.0f + b[i]; }"
src_p = ctypes.c_char_p(src)
src_len = ctypes.c_size_t(len(src))
prog = cl.clCreateProgramWithSource(ctx, 1, ctypes.byref(src_p), ctypes.byref(src_len), ctypes.byref(err))
assert err.value == 0
err_i = cl.clBuildProgram(prog, 1, ctypes.byref(dev), None, None, None)
assert err_i == 0, f"clBuildProgram failed: {err_i}"
kern = cl.clCreateKernel(prog, b"vadd", ctypes.byref(err))
assert err.value == 0

N = 1024 * 1024  # 1M floats
arr_t = ctypes.c_float * N
ha = arr_t(*([3.0] * N))
hb = arr_t(*([1.5] * N))
hc = arr_t()
nbytes = ctypes.c_size_t(N * 4)

CL_MEM_READ_ONLY = 1 << 2
CL_MEM_WRITE_ONLY = 1 << 1
CL_MEM_COPY_HOST_PTR = 1 << 5

ba = cl.clCreateBuffer(ctx, cl_ulong(CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR), nbytes, ha, ctypes.byref(err))
assert err.value == 0
bb = cl.clCreateBuffer(ctx, cl_ulong(CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR), nbytes, hb, ctypes.byref(err))
assert err.value == 0
bc = cl.clCreateBuffer(ctx, cl_ulong(CL_MEM_WRITE_ONLY), nbytes, None, ctypes.byref(err))
assert err.value == 0

ba_p, bb_p, bc_p = ctypes.c_void_p(ba), ctypes.c_void_p(bb), ctypes.c_void_p(bc)
cl.clSetKernelArg(kern, 0, ctypes.sizeof(ctypes.c_void_p), ctypes.byref(ba_p))
cl.clSetKernelArg(kern, 1, ctypes.sizeof(ctypes.c_void_p), ctypes.byref(bb_p))
cl.clSetKernelArg(kern, 2, ctypes.sizeof(ctypes.c_void_p), ctypes.byref(bc_p))

gsz = ctypes.c_size_t(N)
t0 = time.monotonic()
err_i = cl.clEnqueueNDRangeKernel(q, kern, 1, None, ctypes.byref(gsz), None, 0, None, None)
assert err_i == 0, f"clEnqueueNDRangeKernel failed: {err_i}"
cl.clFinish(q)
dt_ms = (time.monotonic() - t0) * 1000

err_i = cl.clEnqueueReadBuffer(q, bc, cl_uint(1), ctypes.c_size_t(0), nbytes, hc, 0, None, None)
assert err_i == 0
assert hc[0] == 7.5 and hc[N - 1] == 7.5, f"Unexpected result: {hc[0]}, {hc[N - 1]}"
print(f"OpenCL GPU kernel PASSED! 1M-float vadd: c[0]={hc[0]}, c[-1]={hc[N-1]} (expected 7.5) in {dt_ms:.2f} ms")
