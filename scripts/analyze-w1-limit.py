#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取 dumps/w1-Limit/ 的刷前/刷后 dump，摘要 S8 B34 与 S9 余额/CRC。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent / "dumps" / "w1-Limit"


def crc16_water1(balance: bytes) -> int:
    crc = 0
    for b in balance:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc ^ 0x20F5


def show(folder: Path):
    print(f"\n== {folder.name} ==")
    for p in sorted(folder.glob("*.dump")):
        d = p.read_bytes()
        if len(d) < 1024:
            print(p.name, "size", len(d), "SKIP")
            continue
        b34 = d[34 * 16:35 * 16]
        b37 = d[37 * 16:38 * 16]
        b38 = d[38 * 16:39 * 16]
        bal = int.from_bytes(b37[4:6], "big")
        crc = int.from_bytes(b37[6:8], "big")
        ok = crc16_water1(b37[4:6]) == crc and b37[:2] == b"\x10\xac"
        mirror = b37 == b38
        xor = b34[6] ^ b34[7]
        print(f"{p.name:38s} B34[6:8]={b34[6]:02X} {b34[7]:02X} xor={xor:02X} "
              f"bal={bal/100:6.2f} crc={'OK' if ok else 'BAD'} mirror={'OK' if mirror else 'BAD'}")


if __name__ == "__main__":
    if not ROOT.exists():
        raise SystemExit(f"找不到 {ROOT}")
    for name in ("before", "after"):
        if (ROOT / name).exists():
            show(ROOT / name)
