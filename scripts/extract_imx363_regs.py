#!/usr/bin/env python3
"""Extract exact (addr, val, data_type, op) register tables from com.qti.sensormodule.imx363.bin."""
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

def extract_regs(reg_sym_id, count):
    e = syms[reg_sym_id]
    assert e["size"] == count * 40, f"Unexpected size {e['size']} vs {count*40}"
    out = []
    for i in range(count):
        u = struct.unpack_from("<10I", e["payload"], i * 40)
        # u[2]=reg_addr, u[3]=data_cnt, u[4]=data_sym_id, u[5]=addr_type, u[6]=data_type, u[7]=op, u[8]=delay_cnt, u[9]=delay_sym_id
        addr = u[2]
        data_cnt, data_sid = u[3], u[4]
        addr_type, data_type, op = u[5], u[6], u[7]
        delay_cnt, delay_sid = u[8], u[9]
        vals = struct.unpack_from(f"<{data_cnt}I", syms[data_sid]["payload"]) if data_cnt else ()
        delays = struct.unpack_from(f"<{delay_cnt}I", syms[delay_sid]["payload"]) if delay_cnt else ()
        out.append((addr, vals, addr_type, data_type, op, delays))
    return out

def print_regs(title, reg_sym_id, count):
    print(f"\n=== {title} (sym={reg_sym_id}, count={count}) ===")
    for addr, vals, at, dt, op, delays in extract_regs(reg_sym_id, count):
        vstr = ",".join(f"0x{v:02x}" for v in vals)
        dstr = f" delay={delays}" if any(delays) else ""
        print(f"  {{0x{addr:04x}, {vstr}}},  // at={at} dt={dt} op={op}{dstr}")

print_regs("initSettings", 1939, 24)
print_regs("Mode 2 (1920x1080 2x2-bin RAW10)", 491, 76)
print_regs("Mode 3 (1920x1080 2x2-bin RAW10 fast)", 724, 76)
# Check root sensorDriverData struct for streamOn/streamOff regSettings pointers
print("\n=== Searching for 0x0100 (MODE_SELECT stream on/off) across all regSetting tables ===")
for sid, e in syms.items():
    if e["name"] == "regSetting" and e["size"] >= 40:
        n = e["size"] // 40
        for i in range(n):
            u = struct.unpack_from("<10I", e["payload"], i * 40)
            if u[2] in (0x0100, 0x0103, 0x0104):
                vals = struct.unpack_from(f"<{u[3]}I", syms[u[4]]["payload"]) if u[3] else ()
                print(f"  sym={sid:4d} (n={n:2d}) idx={i:2d}: addr=0x{u[2]:04x} vals={[hex(v) for v in vals]} op={u[7]}")
