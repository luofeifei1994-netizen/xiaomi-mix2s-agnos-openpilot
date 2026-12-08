#!/usr/bin/env python3
"""Patch polaris 4.9 kernel for AGNOS:
1. Ignore ABL appended root=/dev/dm-0 in init/do_mounts.c
2. Set polaris-mp*.dts model string to end with 'comma tizi' so AGNOS/openpilot use full-screen 2160x1080 UI
"""
import re
from pathlib import Path

ksrc = Path("/mnt/data/agnos-polaris/android_kernel_xiaomi_sdm845")

# 1. Patch init/do_mounts.c
p = ksrc / "init/do_mounts.c"
src = p.read_text()
marker = 'if (!strcmp(line, "/dev/dm-0"))'
if marker in src:
    print("do_mounts.c already patched.")
else:
    old = "static int __init root_dev_setup(char *line)\n{\n\tstrlcpy(saved_root_name, line, sizeof(saved_root_name));"
    new = (
        "static int __init root_dev_setup(char *line)\n"
        "{\n"
        '\tif (!strcmp(line, "/dev/dm-0"))\n'
        "\t\treturn 1;\n"
        "\tstrlcpy(saved_root_name, line, sizeof(saved_root_name));"
    )
    assert old in src, "Expected root_dev_setup signature not found!"
    p.write_text(src.replace(old, new, 1))
    print("Successfully patched do_mounts.c to ignore ABL root=/dev/dm-0.")

# 2. Patch polaris-mp*.dts model string -> "... comma tizi"
for dts in sorted((ksrc / "arch/arm64/boot/dts/qcom").glob("polaris-mp*.dts")):
    txt = dts.read_text()
    if "comma tizi" in txt:
        print(f"{dts.name} already has comma tizi model.")
    else:
        new_txt, count = re.subn(
            r'model\s*=\s*"([^"]+)"\s*;',
            r'model = "Xiaomi MIX 2S polaris comma tizi";',
            txt,
            count=1,
        )
        assert count == 1, f"model line not found in {dts}"
        dts.write_text(new_txt)
        print(f"Patched {dts.name} -> model = 'Xiaomi MIX 2S polaris comma tizi'")

