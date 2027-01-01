# -*- coding: utf-8 -*-
"""33 张卡的线性结构分析（第四轮，2027-01-01）

输入：S8S9/data/dataset33.json（33 张卡：UID + S8 KeyA）
输出：
  1. UID 特征矩阵的秩（32 个 UID bit + 常数项）
  2. 48 个 S8A bit 是否都能由 UID+常数仿射解释，以及默认解的自由度
  3. 每个 bit 的最小权重解分布（权重 1 = 直接等于某个 UID bit/常数）
  4. <=3 稀疏表达式的覆盖数量
  5. 随机对照（任意标签；随机稠密线性映射）

本脚本只描述观测数据上的线性关系，不代表已经得到唯一算法。
"""
import itertools
import json
import os
import random
import sys

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "dataset33.json")


def rank(rows, ncols):
    a = rows[:]
    r = 0
    for col in range(ncols):
        p = next((i for i in range(r, len(a)) if (a[i] >> col) & 1), None)
        if p is None:
            continue
        a[r], a[p] = a[p], a[r]
        for i in range(len(a)):
            if i != r and ((a[i] >> col) & 1):
                a[i] ^= a[r]
        r += 1
    return r, a


def rref(a, ncols):
    a = a[:]
    r = 0
    piv = []
    for col in range(ncols):
        p = next((i for i in range(r, len(a)) if (a[i] >> col) & 1), None)
        if p is None:
            continue
        a[r], a[p] = a[p], a[r]
        for i in range(len(a)):
            if i != r and ((a[i] >> col) & 1):
                a[i] ^= a[r]
        piv.append(col)
        r += 1
    return a, r, piv


def main():
    cards = json.load(open(DATA, encoding="utf-8"))["cards"]
    uids = [int(c["uid"], 16) for c in cards]
    keys = [bytes.fromhex(c["s8a"]) for c in cards]
    n = len(uids)

    # UID bits 0..31 + 常数项 bit 32。
    rows = [u | (1 << 32) for u in uids]
    a, r, piv = rref(rows, 33)
    free = [c for c in range(33) if c not in piv]

    # 零空间基（对每个自由变量取 1）。
    null = []
    for f in free:
        v = 1 << f
        for i, p in enumerate(piv):
            if (a[i] >> f) & 1:
                v |= 1 << p
        null.append(v)

    def solve_one(ys):
        aug = [rows[i] | (ys[i] << 33) for i in range(n)]
        aa, rr, pp = rref(aug, 33)
        for row in aa:
            if (row & ((1 << 33) - 1)) == 0 and ((row >> 33) & 1):
                return None
        sol = 0
        for i, p in enumerate(pp):
            if (aa[i] >> 33) & 1:
                sol |= 1 << p
        return sol

    def all_solutions(sol):
        for mask in range(1 << len(null)):
            v = sol
            for j, nv in enumerate(null):
                if (mask >> j) & 1:
                    v ^= nv
            yield v

    consistent_bits = 0
    min_weights = []
    min_weight_multi = []
    weight1 = []
    for o in range(48):
        ys = [(k[o // 8] >> (o % 8)) & 1 for k in keys]
        sol = solve_one(ys)
        if sol is None:
            continue
        consistent_bits += 1
        sols = list(all_solutions(sol))
        mw = min(v.bit_count() for v in sols)
        mins = [v for v in sols if v.bit_count() == mw]
        min_weights.append(mw)
        min_weight_multi.append(len(mins))
        if mw == 1:
            v = mins[0]
            weight1.append([o, v.bit_length() - 1, (v >> 32) & 1])

    # <=3 稀疏表达式（常数 XOR 1..3 个 UID bit）。
    full = (1 << n) - 1
    pats = []
    for b in range(32):
        v = 0
        for i, u in enumerate(uids):
            if (u >> b) & 1:
                v |= 1 << i
        pats.append(v)
    sparse_hit = 0
    sparse_unique = 0
    sparse_by_size = {1: 0, 2: 0, 3: 0}
    for o in range(48):
        out = 0
        for i, k in enumerate(keys):
            if (k[o // 8] >> (o % 8)) & 1:
                out |= 1 << i
        cands = []
        for rsz in (1, 2, 3):
            for combo in itertools.combinations(range(32), rsz):
                x = 0
                for b in combo:
                    x ^= pats[b]
                if x == out:
                    cands.append((combo, 0))
                elif (x ^ full) == out:
                    cands.append((combo, 1))
        if cands:
            sparse_hit += 1
            sparse_by_size[len(min(cands, key=lambda t: len(t[0]))[0])] += 1
            if len(cands) == 1:
                sparse_unique += 1

    # 随机对照 1：任意 33-bit 标签，单个输出 bit 落在列空间的概率。
    random.seed(20270101)
    random_bits_ok = 0
    for _ in range(200):
        ys = [random.getrandbits(1) for _ in range(n)]
        if solve_one(ys) is not None:
            random_bits_ok += 1

    # 随机对照 2：随机稠密线性映射（48 bit 都由 UID+常数线性生成）。
    linear_sparse = []
    for _ in range(50):
        # 逐个 bit 生成独立随机线性映射，统计 <=3 表达覆盖。
        c3 = 0
        for o in range(48):
            c = random.getrandbits(33)
            y = [((rows[i] & c).bit_count() & 1) for i in range(n)]
            # 该 y 一定在列空间；枚举零空间，检查 <=3 解。
            sol = solve_one(y)
            if sol is None:
                continue
            if any(v.bit_count() <= 3 for v in all_solutions(sol)):
                c3 += 1
        linear_sparse.append(c3)

    out = {
        "cards": n,
        "uid_rank": rank([u for u in uids], 32)[0],
        "uid_const_rank": r,
        "free_dimensions_per_bit": len(free),
        "affine_consistent_bits": consistent_bits,
        "min_weight_counts": {str(w): min_weights.count(w) for w in sorted(set(min_weights))},
        "min_weight_unique_bits": sum(1 for x in min_weight_multi if x == 1),
        "weight1_bits": len(weight1),
        "weight1_mapping": weight1,
        "sparse_le3_bits": sparse_hit,
        "sparse_le3_unique_bits": sparse_unique,
        "random_arbitrary_bit_ok": random_bits_ok,
        "random_arbitrary_trials": 200,
        "random_linear_sparse_mean": sum(linear_sparse) / len(linear_sparse),
    }

    print("样本数:", n)
    print("UID rank:", out["uid_rank"], " UID+常数 rank:", r, " 自由维数/bit:", len(free))
    print("48 bit 中与 UID+常数仿射一致的:", consistent_bits)
    print("最小权重分布:", out["min_weight_counts"])
    print("最小权重解唯一的 bit:", out["min_weight_unique_bits"])
    print("权重 1 的 bit:", out["weight1_bits"])
    print("<=3 稀疏覆盖:", sparse_hit, "/48", "唯一候选:", sparse_unique)
    print("随机任意标签单 bit 落在列空间:", random_bits_ok, "/200")
    print("随机稠密线性映射 <=3 稀疏覆盖均值:", "%.2f" % out["random_linear_sparse_mean"], "/48")


if __name__ == "__main__":
    main()
