# -*- coding: utf-8 -*-
"""第三轮：从 dataset33 取原 15 张卡，做 S8A 稀疏结构分析（2026-12-05）

输出：
  1. UID 矩阵秩、各 UID 字节取值数
  2. 每个 S8A bit 的 <=3 稀疏候选数量（常数 ^ 若干 UID bit 异或）
  3. 候选唯一的 bit
  4. 函数依赖：哪些 bit 只由 UID 的某个字节决定
"""
import json, os, sys, itertools
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "dataset33.json")
ROUND3_UIDS = {
    "0C2A17D2", "3714136A", "3779F969", "3CC7E5D1", "3DE6F4C1",
    "404C47BD", "4CE705D2", "5D3FF8C1", "6D28F5C1", "7AE9B2D2",
    "BD6BFBC1", "CDA7E3C1", "D036A5F4", "D086ADF4", "ECC9FCD1",
}
cards = [c for c in json.load(open(DATA, encoding="utf-8"))["cards"]
         if c["uid"].upper() in ROUND3_UIDS]

uids = [int(c["uid"], 16) for c in cards]
keys = [bytes.fromhex(c["s8a"]) for c in cards]
n = len(uids)
assert n == 15, f"本脚本按 15 张卡写，当前 {n}"

print(f"样本数: {n}")
print("各 UID 字节取值数 (byte0 为显示的第一个字节):", [len({(u >> (8*(3-b))) & 0xFF for u in uids}) for b in range(4)])

# 15 x 32 矩阵秩
def rank(rows):
    rs = rows[:]; r = 0
    for col in range(32):
        piv = next((i for i in range(r, len(rs)) if (rs[i] >> col) & 1), None)
        if piv is None:
            continue
        rs[r], rs[piv] = rs[piv], rs[r]
        for i in range(len(rs)):
            if i != r and (rs[i] >> col) & 1:
                rs[i] ^= rs[r]
        r += 1
    return r

rows = []
for u in uids:
    m = 0
    for b in range(32):
        if (u >> b) & 1:
            m |= 1 << b
    rows.append(m)
print("UID 矩阵秩:", rank(rows))

# 每个 UID bit 在 15 张卡上的模式
pat = []
for b in range(32):
    v = 0
    for k in range(n):
        if (uids[k] >> b) & 1:
            v |= 1 << k
    pat.append(v)

# 每个 S8A bit 的模式
outpat = []
for i in range(6):
    for j in range(8):
        v = 0
        for k in range(n):
            if (keys[k][i] >> j) & 1:
                v |= 1 << k
        outpat.append(v)
FULL = (1 << n) - 1

print("\n每个 S8A bit 的 <=3 稀疏候选:")
allc = {}
for o in range(48):
    cands = []
    for r in range(1, 4):
        for combo in itertools.combinations(range(32), r):
            x = 0
            for b in combo:
                x ^= pat[b]
            if x == outpat[o]:
                cands.append((combo, 0))
            elif (x ^ FULL) == outpat[o]:
                cands.append((combo, 1))
    allc[o] = cands
    if cands:
        best = min(cands, key=lambda t: len(t[0]))
        print(f"  byte{o//8} bit{o%8}: {len(cands)} 个候选, 最简={best[0]} const={best[1]}")
    else:
        print(f"  byte{o//8} bit{o%8}: 无 <=3 候选")

uniq = [o for o in range(48) if len(allc[o]) == 1]
print(f"\n候选唯一的 bit: {len(uniq)} 个")
for o in uniq:
    print(f"  bit{o:02d} = uid{allc[o][0][0]} const={allc[o][0][1]}")

covered = sum(1 for o in range(48) if allc[o])
print(f"\n有 <=3 表示的 bit: {covered}/48")

print("\n函数依赖（密钥 bit 是否只由 UID 某字节决定）:")
for b in range(4):
    shift = 8 * (3 - b)   # b=0 对应显示的第一个字节
    hit = []
    for o in range(48):
        i, j = divmod(o, 8)
        groups = {}
        ok = True
        for k in range(n):
            v = (uids[k] >> shift) & 0xFF
            kv = (keys[k][i] >> j) & 1
            if v in groups and groups[v] != kv:
                ok = False
                break
            groups[v] = kv
        if ok:
            hit.append(o)
    print(f"  UID 字节{b}: {len(hit)} 个 bit 只依赖它 {hit[:12]}")
print("")
print("说明：byte1/byte2 在 15 张卡里取值全不同，48 个 bit 是『空成立』，没有信息量；")
print("      byte0 只有 2 个重复约束，23 个接近随机期望（~12），证据弱；")
print("      byte3 有 8 个重复约束，11 个远高于随机期望（~0.2），是真实信号。")


