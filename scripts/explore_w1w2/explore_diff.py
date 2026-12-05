#!/usr/bin/env python3
# explore_diff.py — 两个已知余额 dump 逐块对比，找随余额变化的扇区

import sys


def diff(path_a, path_b, label_a="A", label_b="B"):
    a = open(path_a, "rb").read()
    b = open(path_b, "rb").read()
    if len(a) != 1024 or len(b) != 1024:
        print("需要两个 1024 字节的 MIFARE 1K dump")
        return
    print(f"Diff {label_a} vs {label_b}")
    changed = 0
    for off in range(0, 1024, 16):
        if a[off : off + 16] != b[off : off + 16]:
            s, blk = off // 64, (off % 64) // 16
            print(f"  0x{off:03X} S{s}B{blk}:")
            print(f"    {label_a}: {a[off:off+16].hex(' ').upper()}")
            print(f"    {label_b}: {b[off:off+16].hex(' ').upper()}")
            changed += 1
    if changed == 0:
        print("  无差异")
    else:
        print(f"  共 {changed} 个块不同")


def main():
    if len(sys.argv) >= 3:
        path_a, path_b = sys.argv[1], sys.argv[2]
        la = sys.argv[3] if len(sys.argv) > 3 else "A"
        lb = sys.argv[4] if len(sys.argv) > 4 else "B"
        diff(path_a, path_b, la, lb)
    else:
        print("用法: python explore_diff.py <dump_a> <dump_b> [标签A] [标签B]")
        print("示例: python explore_diff.py 0元.dump 15元.dump 0元 15元")


if __name__ == "__main__":
    main()
