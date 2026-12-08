#!/usr/bin/env python3
"""Dump all IMX363 resolutionData modes, initSettings, and Mode 2/3/4 register tables from com.qti.sensormodule.imx363.bin."""
import struct
import sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
sym_off, sym_sz = struct.unpack_from("<II", data, 0xA4)
dat_off, dat_sz = struct.unpack_from("<II", data, 0xB0)

syms = {}
for pos in range(sym_off, sym_off + sym_sz, 64):
    sid, name_b, parent, rel_off, size = struct.unpack_from("<I48siII", data, pos)
    name = name_b.split(b"\x00", 1)[0].decode("ascii", errors="replace")
    syms[sid] = {
        "id": sid, "name": name, "parent": parent,
        "rel_off": rel_off, "size": size,
        "payload": data[dat_off + rel_off : dat_off + rel_off + size],
    }

def dump_reg_list(start_id, count):
    """In QTI ParameterParser, a regSettings array has `regSetting` struct followed by slaveAddr/registerData/delayUs or similar."""
    # First inspect the exact payload structure of `regSetting` at start_id
    e = syms[start_id]
    # Each regSetting is 32 bytes (or check e['size'] / count)
    print(f"  regList start_id={start_id} name={e['name']} total_sz={e['size']} count={count} per_elem={e['size']/count if count else 0}")
    elem_sz = e["size"] // count
    regs = []
    for i in range(count):
        chunk = e["payload"][i * elem_sz : (i + 1) * elem_sz]
        vals = struct.unpack_from(f"<{elem_sz//4}I", chunk)
        # In QTI CamX RegSetting: [addr, addr_type, data_arr_cnt/ptr, data_type, op, delay_cnt/ptr, ...]
        regs.append((i, vals))
    # Also inspect child symbols right after start_id
    for k in range(start_id, min(start_id + 12, len(syms))):
        ce = syms[k]
        p = ce["payload"]
        u = struct.unpack_from(f"<{min(8, len(p)//4)}I", p) if len(p) >= 4 else ()
        print(f"    sym[{k}] {ce['name']:18s} sz={ce['size']:4d} u32={u}")

print("=== All 8 resolutionData structs (112 bytes each) ===")
res_raw = syms[19]["payload"]
for idx in range(8):
    chunk = res_raw[idx * 112 : (idx + 1) * 112]
    # Dump u32s and floats
    u32s = struct.unpack_from("<28I", chunk)
    f32s = struct.unpack_from("<28f", chunk)
    print(f"Mode {idx}:")
    print(f"  u32[0..13] : {u32s[0:14]}")
    print(f"  u32[14..27]: {u32s[14:28]}")
    # Look for frameRate float
    fps_candidates = [(j, round(f32s[j], 2)) for j in range(28) if 10.0 <= f32s[j] <= 250.0]
    print(f"  fps_floats : {fps_candidates}")

print("\n=== Inspecting initSettings (id=1938) ===")
print("  id=1938 payload:", struct.unpack("<3I", syms[1938]["payload"]))
dump_reg_list(1939, 24)
