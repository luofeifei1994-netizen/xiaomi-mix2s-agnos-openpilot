#!/usr/bin/env python3
"""Connect to openpilot camerad VisionIPC (VISION_STREAM_WIDE_ROAD) and save a live IMX363 frame as PNG."""
import subprocess
import sys
import time
from msgq.visionipc import VisionIpcClient
from openpilot.cereal.visionipc import VisionStreamType

stream = VisionStreamType.VISION_STREAM_WIDE_ROAD
client = VisionIpcClient("camerad", stream, False)

t0 = time.monotonic()
while not client.connect(False):
    if time.monotonic() - t0 > 10.0:
        print("ERROR: Timed out waiting for camerad VisionIPC stream!")
        sys.exit(1)
    time.sleep(0.1)

print(f"Connected to VisionIPC! {client.width}x{client.height} stride={client.stride} uv_offset={client.uv_offset}")

# Grab 10 frames so AE settles slightly, measure FPS, save last frame
ts = []
buf = None
for i in range(15):
    b = client.recv()
    if b is not None:
        buf = b
        ts.append(time.monotonic())
        if i in (0, 7, 14):
            print(f"  frame {i}: idx={b.idx} len={len(b.data)} sof={client.timestamp_sof/1e6:.2f}ms")

assert buf is not None, "No frames received"
if len(ts) >= 2:
    fps = (len(ts) - 1) / (ts[-1] - ts[0])
    print(f"Measured live IMX363 FPS: {fps:.2f} Hz")

# Pack tight NV12 from strided VisionBuf (stride, uv_offset)
w, h, stride, uv_off = client.width, client.height, client.stride, client.uv_offset
raw = bytes(buf.data)
out_nv12 = bytearray(w * h * 3 // 2)
for row in range(h):
    out_nv12[row * w : (row + 1) * w] = raw[row * stride : row * stride + w]
uv_dst = w * h
for row in range(h // 2):
    out_nv12[uv_dst + row * w : uv_dst + (row + 1) * w] = raw[uv_off + row * stride : uv_off + row * stride + w]

with open("/tmp/imx363_live.nv12", "wb") as f:
    f.write(out_nv12)

subprocess.check_call([
    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
    "-f", "rawvideo", "-pix_fmt", "nv12", "-s", f"{w}x{h}",
    "-i", "/tmp/imx363_live.nv12",
    "/tmp/imx363_live.png",
])
print("Saved /tmp/imx363_live.png!")
