#!/usr/bin/env python3
# explore_water2_fields.py — 对多组 Block16 猜 b0/b1/b5/b15 等关系

samples = [
    # (整块 hex, 已知余额分)
    ("1AE9E603001600000000FA0100FB0021", 998),
    ("78878403007800000000FA0100FB0083", 900),
    ("6E959302006A00000000FA0100FB0075", 659),
    ("0BF6F501000900000000FA0100FB0014", 501),
    ("D6332F0400CC00000000F90100FA00D9", 1071),
    ("F20F0B0400F000000000F90100FA00FD", 1035),
    ("24E1DC05001E00000000F10100F2003B", 1500),
    ("26E1DC05001E00000000F80100F9002D", 1500),
    ("29D8D305002700000000F60100F7003A", 1491),
    ("0DFCFC00000300000000F70100F80014", 252),
]


def main():
    print("=== 余额与 b1 / b5 ===")
    print(f"{'fen':>6} {'LE':>6} {'b1':>4} {'lo+hi':>6} {'b5':>4} {'~b1':>4}")
    for hx, fen in samples:
        b = bytes.fromhex(hx)
        lo, hi = fen & 0xFF, (fen >> 8) & 0xFF
        print(
            f"{fen:6d} {b[2]:02X}{b[3]:02X}  {b[1]:02X}   {(lo + hi) & 0xFF:02X}    "
            f"{b[5]:02X}   {(~b[1]) & 0xFF:02X}"
        )

    print("\n=== b10 / b13 ===")
    for hx, fen in samples:
        b = bytes.fromhex(hx)
        print(
            f"  fen={fen:4d}  b10={b[10]:02X}  b13={b[13]:02X}  "
            f"b10+1={(b[10] + 1) & 0xFF:02X}"
        )

    print("\n=== b0 ?= XOR(1..14) ; b15 ?= ~(sum 1..14) ===")
    for hx, fen in samples:
        b = bytes.fromhex(hx)
        x = 0
        for i in range(1, 15):
            x ^= b[i]
        s = sum(b[1:15]) & 0xFF
        ok0 = "OK" if b[0] == x else "NO"
        ok15 = "OK" if b[15] == ((~s) & 0xFF) else "NO"
        print(
            f"  fen={fen:4d}  b0={b[0]:02X} xor={x:02X} {ok0}  "
            f"b15={b[15]:02X} ~sum={(~s) & 0xFF:02X} {ok15}"
        )


if __name__ == "__main__":
    main()
