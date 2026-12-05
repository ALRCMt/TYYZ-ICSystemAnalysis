#!/usr/bin/env python3
# explore_water1_crc.py — 对已知 (余额分, 卡内校验) 试 CRC 公式


def crc16(data, poly, init, xorout=0):
    crc = init
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ poly) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc ^ xorout


# 从 dump 里抠出来的真实样本 (余额分, 期望校验)
samples = [
    (0, 0x20F5),
    (1, 0x30D4),
    (130, 0x913F),
    (200, 0x78B1),
    (400, 0x907D),
    (600, 0x9D6A),
    (1200, 0x4BEA),
    (1491, 0x241E),
    (1500, 0xD5F1),
]


def main():
    print("=== 试 CRC-16-CCITT (poly=0x1021, init=0) + 不同 final XOR ===")
    for xorout in [0x0000, 0xFFFF, 0x20F5, 0xF520]:
        ok = 0
        for fen, expect in samples:
            raw = crc16(fen.to_bytes(2, "big"), poly=0x1021, init=0x0000, xorout=0)
            got = raw ^ xorout
            if got == expect:
                ok += 1
        print(f"  xorout=0x{xorout:04X}  命中 {ok}/{len(samples)}")

    print("\n=== 最终公式验证: CRC16-CCITT 再 XOR 0x20F5 ===")
    for fen, expect in samples:
        got = crc16(fen.to_bytes(2, "big"), poly=0x1021, init=0x0000, xorout=0x20F5)
        status = "OK" if got == expect else "FAIL"
        print(f"  {fen:5d} 分 -> {got:04X}  期望 {expect:04X}  {status}")


if __name__ == "__main__":
    main()
