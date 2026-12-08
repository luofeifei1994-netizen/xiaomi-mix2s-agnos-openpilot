#!/usr/bin/env python3
"""Parse Qualcomm CamX ParameterParser V1.1.0 com.qti.sensormodule.imx363.bin."""
import struct
import sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
sym_off, sym_sz = struct.unpack_from("<II", data, 0xA4)
dat_off, dat_sz = struct.unpack_from("<II", data, 0xB0)
print(f"Symbol table: off=0x{sym_off:x} sz=0x{sym_sz:x} ({sym_sz // 64} entries)")
print(f"Data section: off=0x{dat_off:x} sz=0x{dat_sz:x}")

syms = {}
sym_list = []
for pos in range(sym_off, sym_off + sym_sz, 64):
    sid, name_b, parent, rel_off, size = struct.unpack_from("<I48siII", data, pos)
    name = name_b.split(b"\x00", 1)[0].decode("ascii", errors="replace")
    payload = data[dat_off + rel_off : dat_off + rel_off + size]
    entry = {"id": sid, "name": name, "parent": parent, "rel_off": rel_off, "size": size, "payload": payload}
    syms[sid] = entry
    sym_list.append(entry)

def dump_reg_array(sid):
    """Extract (addr, val, addr_type, data_type, op, delay) from a regSetting array symbol."""
    e = syms[sid]
    buf = e["payload"]
    # Check element size by inspecting child regSetting entries or fixed 32-byte records
    # In QTI ParameterParser, a regSetting array has N structs; let's inspect exact struct size
    return buf

# Print top-level / important symbols
for e in sym_list:
    if e["name"] in (
        "sensorName", "laneAssign", "isComboMode", "sensorSlaveAddress",
        "realToRegGain", "regToRealGain", "resolutionInfo", "resolutionData",
        "initSettings", "streamConfiguration", "integrationInfo", "powerSetting",
    ):
        p = e["payload"]
        preview = ""
        if e["name"] in ("sensorName", "realToRegGain", "regToRealGain"):
            preview = repr(p.rstrip(b"\x00").decode("ascii", errors="replace"))
        elif len(p) <= 16:
            preview = str(struct.unpack_from(f"<{len(p)//4}I", p)) if len(p) >= 4 else p.hex()
        else:
            vals = struct.unpack_from(f"<{min(12, len(p)//4)}I", p)
            preview = f"u32[:12]={vals}"
        print(f"id={e['id']:4d} name={e['name']:24s} rel=0x{e['rel_off']:05x} sz={e['size']:5d} {preview}")
