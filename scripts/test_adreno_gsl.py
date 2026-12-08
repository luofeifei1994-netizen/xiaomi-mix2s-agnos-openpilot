#!/usr/bin/env python3
"""Verify Adreno 630 hardware acceleration via AGNOS libgsl.so + libEGL_adreno.so + libGLESv2_adreno.so."""
import ctypes

print("=== 1. libgsl.so (Qualcomm Adreno 630 GSL -> /dev/kgsl-3d0) ===")
g = ctypes.CDLL("/usr/lib/aarch64-linux-gnu/libgsl.so")
rc = g.gsl_library_open(0)
assert rc == 0, f"gsl_library_open failed: {rc}"
dev = g.gsl_device_open(1, 0)  # GSL_DEVICE_3D = 1
assert dev > 0, f"gsl_device_open failed: {dev}"
clk = g.gsl_device_get_gpu_clock(dev)
print(f"gsl_library_open=0, gsl_device_open(3D)={dev}, gpu_clock={clk} Hz")
g.gsl_device_close(dev)
g.gsl_library_close()

print("\n=== 2. libEGL_adreno.so + libGLESv2_adreno.so ===")
egl = ctypes.CDLL("/usr/lib/aarch64-linux-gnu/libEGL_adreno.so")
gles = ctypes.CDLL("/usr/lib/aarch64-linux-gnu/libGLESv2_adreno.so")
egl.eglGetDisplay.restype = ctypes.c_void_p
egl.eglCreateContext.restype = ctypes.c_void_p
egl.eglCreatePbufferSurface.restype = ctypes.c_void_p
gles.glGetString.restype = ctypes.c_char_p

dpy = egl.eglGetDisplay(ctypes.c_void_p(0))
maj, minv = ctypes.c_int(0), ctypes.c_int(0)
ok = egl.eglInitialize(dpy, ctypes.byref(maj), ctypes.byref(minv))
assert ok == 1, "eglInitialize failed"
print(f"EGL initialized: v{maj.value}.{minv.value}")

cfg_attrs = (ctypes.c_int * 11)(
    0x3033, 0x0001,  # EGL_SURFACE_TYPE = EGL_PBUFFER_BIT
    0x3040, 0x0040,  # EGL_RENDERABLE_TYPE = EGL_OPENGL_ES3_BIT
    0x3024, 8, 0x3023, 8, 0x3022, 8,
    0x3038,          # EGL_NONE
)
cfg = ctypes.c_void_p(0)
ncfg = ctypes.c_int(0)
assert egl.eglChooseConfig(dpy, cfg_attrs, ctypes.byref(cfg), 1, ctypes.byref(ncfg)) == 1 and ncfg.value > 0
ctx_attrs = (ctypes.c_int * 3)(0x3098, 3, 0x3038)  # EGL_CONTEXT_CLIENT_VERSION=3
ctx = egl.eglCreateContext(dpy, cfg, ctypes.c_void_p(0), ctx_attrs)
assert ctx, "eglCreateContext failed"
pb_attrs = (ctypes.c_int * 5)(0x3057, 64, 0x3056, 64, 0x3038)
surf = egl.eglCreatePbufferSurface(dpy, cfg, pb_attrs)
assert surf, "eglCreatePbufferSurface failed"
assert egl.eglMakeCurrent(dpy, surf, surf, ctx) == 1

print("GL_VENDOR  :", gles.glGetString(0x1F00).decode())
print("GL_RENDERER:", gles.glGetString(0x1F01).decode())
print("GL_VERSION :", gles.glGetString(0x1F02).decode())
print("ADRENO 630 HARDWARE GPU + EGL/GLES3 VERIFIED!")
