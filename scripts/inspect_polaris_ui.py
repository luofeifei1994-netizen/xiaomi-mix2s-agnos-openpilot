#!/usr/bin/env python3
"""Inspect polaris DT model, screen dimensions, touch bounds, and camera subdevs."""
import os
from pathlib import Path
import evdev

model = Path("/sys/firmware/devicetree/base/model").read_bytes().rstrip(b"\x00").decode(errors="replace")
print("DT model:", repr(model))
print("Root markers:", [f for f in ["/TICI", "/TIZI", "/MICI", "/AGNOS", "/POLARIS"] if os.path.exists(f)])

touch_path = "/dev/input/by-path/platform-894000.i2c-event"
d = evdev.InputDevice(touch_path)
print("Touch device:", d.name, "phys:", d.phys, "realpath:", os.path.realpath(touch_path))
abs_caps = d.capabilities(absinfo=True).get(evdev.ecodes.EV_ABS, [])
for code, info in abs_caps:
    name = evdev.ecodes.ABS.get(code, str(code))
    print(f"  {name}: min={info.min} max={info.max} fuzz={info.fuzz} res={info.resolution}")

print("\nDRM modes:", Path("/sys/class/drm/card0-DSI-1/modes").read_text().strip().splitlines())
print("agnos-apps:", sorted(os.listdir("/usr/comma/agnos-apps")))
