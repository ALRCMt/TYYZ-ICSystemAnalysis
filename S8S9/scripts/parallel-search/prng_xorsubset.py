# -*- coding: utf-8 -*-
"""Gap closure + internal-structure tests:
E1. per-byte XOR subset of k=4..8 pool bytes + unknown constant across 6 cards.
E2. internal XOR relations inside S8A (pair/triple of byte positions == constant).
E3. S8A byte = subset of *bits* alias check (does any byte equal another byte ^ const).
"""
import itertools, time
from prng_lib import load, hx

cs = load()
FILES = [c["file"] for c in cs]
S8A = [bytes(c["s8a_bytes"]) for c in cs]
UID = [tuple(c["uid_bytes"]) for c in cs]
CN = [tuple(bytes([(c["cardno"] >> 16) & 255, (c["cardno"] >> 8) & 255, c["cardno"] & 255])) for c in cs]
DATE = [tuple(c["open_date"]) for c in cs]
FACT = [tuple(c["factory_bytes"]) for c in cs]
S1 = [tuple(c["s1_bytes"]) for c in cs]
S4 = [tuple(c["s4a_bytes"]) for c in cs]

POOL = []
for i in range(6):
    POOL.append(list(UID[i]) + list(CN[i]) + list(DATE[i]) + list(FACT[i]) + list(S1[i]) + list(S4[i]))
n = len(POOL[0])
print("pool size:", n)

def xor_of(pool, idx):
    v = 0
    for j in idx:
        v ^= pool[j]
    return v

print()
print("=" * 78)
print("E1. XOR subset k=4..8 of the 30-byte input pool, per output byte,")
print("    with one unknown per-byte constant (constant cancels on card0).")
print("=" * 78)
hits = []
for k in range(4, 9):
    t0 = time.time()
    cnt = 0
    for kb in range(6):
        tgt = [S8A[i][kb] for i in range(6)]
        for idx in itertools.combinations(range(n), k):
            C = xor_of(POOL[0], idx) ^ tgt[0]
            ok = True
            for i in range(1, 6):
                if xor_of(POOL[i], idx) ^ tgt[i] != C:
                    ok = False
                    break
            if ok:
                hits.append((k, kb, idx, C))
    print(f"  k={k}: {cnt if cnt else len(list(itertools.combinations(range(n),k)))} combos x 6 positions, {time.time()-t0:.1f}s, hits so far={len(hits)}")
print("HITS:", hits if hits else "NONE for k=4..8, all 6 output bytes")

print()
print("=" * 78)
print("E2. INTERNAL XOR RELATIONS: subset of S8A byte positions == constant")
print("=" * 78)
found = []
for k in (2, 3, 4):
    for idx in itertools.combinations(range(6), k):
        vals = [0] * 6
        for i in range(6):
            v = 0
            for j in idx:
                v ^= S8A[i][j]
            vals[i] = v
        if len(set(vals)) == 1:
            found.append((idx, vals[0]))
print("  hits:", found if found else "NONE (k=2,3,4)")

print()
print("=" * 78)
print("E3. BYTE EQUALITY MOD CONSTANT: S8A[p] ^ S8A[q] constant? / + constant?")
print("=" * 78)
found3 = []
for p, q in itertools.combinations(range(6), 2):
    xs = [S8A[i][p] ^ S8A[i][q] for i in range(6)]
    ds = [(S8A[i][p] - S8A[i][q]) % 256 for i in range(6)]
    if len(set(xs)) == 1:
        found3.append(("xor", p, q, xs[0]))
    if len(set(ds)) == 1:
        found3.append(("sub", p, q, ds[0]))
print("  hits:", found3 if found3 else "NONE")

print()
print("=" * 78)
print("E4. S8A COMPRESSIBILITY / RANDOMNESS SANITY (6 samples only)")
print("=" * 78)
raw = b"".join(S8A)
print("  36 bytes:", raw.hex().upper())
import zlib
print("  zlib len:", len(zlib.compress(raw, 9)), "of", len(raw), "(incompressible ~36)")
print("  byte histogram distinct:", len(set(raw)), "of 36; max count:",
      max(raw.count(b) for b in set(raw)))
bits = sum(bin(b).count("1") for b in raw)
print("  bit balance:", bits, "/288 ones  (expect ~144 +/- 8.5)")
