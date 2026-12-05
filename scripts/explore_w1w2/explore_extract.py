#!/usr/bin/env python3
# explore_extract.py — 批量抽出水控1/2，方便看规律

import os
import glob

DUMP_DIR = "/home/workdir/attachments"


def show(path):
    d = open(path, "rb").read()
    if len(d) < 1024:
        return
    name = os.path.basename(path)
    b37 = d[0x250:0x260]  # 水控1
    b16 = d[0x100:0x110]  # 水控2
    print(f"\n===== {name} =====")
    print(f"S9 B37: {b37.hex(' ').upper()}")
    if b37[:4] == bytes.fromhex("10AC0CAF"):
        fen = int.from_bytes(b37[4:6], "big")
        chk = int.from_bytes(b37[6:8], "big")
        print(f"  -> 余额(大端分)={fen}  校验={chk:04X}")
    print(f"S4 B16: {b16.hex(' ').upper()}")
    if b16[0] != 0xFF:
        fen = int.from_bytes(b16[2:4], "little")
        print(f"  -> 余额(小端分)={fen}")
        print(
            f"  -> b0={b16[0]:02X} b1={b16[1]:02X} b4={b16[4]:02X} b5={b16[5]:02X} "
            f"b10={b16[10]:02X} b11={b16[11]:02X} b13={b16[13]:02X} b15={b16[15]:02X}"
        )
    else:
        print("  -> 空模板")


def main():
    paths = sorted(glob.glob(os.path.join(DUMP_DIR, "*.dump")))
    if not paths:
        print(f"未找到 dump，请把文件放在 {DUMP_DIR} 或修改 DUMP_DIR")
        return
    for p in paths:
        show(p)


if __name__ == "__main__":
    main()
