# -*- coding: utf-8 -*-
"""Cross-card differential / statistical probing of S8A (6 samples, trend-only)."""
import json, itertools, math
from prng_lib import load, u48, hx

cs = load()
files = [c["file"] for c in cs]
S8A = [bytes(c["s8a_bytes"]) for c in cs]
S8B = [bytes(c["s8b_bytes"]) for c in cs]
S9A = [bytes(c["s9a_bytes"]) for c in cs]
S1 = [bytes(c["s1_bytes"]) for c in cs]
S4A = [bytes(c["s4a_bytes"]) for c in cs]
UID = [bytes(c["uid_bytes"]) for c in cs]
CARDNO = [c["cardno"] for c in cs]
DATE = [tuple(c["open_date"]) for c in cs]
FACT = [bytes(c["factory_bytes"]) for c in cs]

print("=" * 78)
print("0. SANITY: fixed relations within a card")
print("=" * 78)
for i, c in enumerate(cs):
    print(f"{files[i]:>12} s8a={hx(S8A[i])} s8b^s8a={hx(bytes(a^b for a,b in zip(S8B[i],S8A[i])))} "
          f"s9a^s8a={hx(bytes(a^b for a,b in zip(S9A[i],S8A[i])))}")

print()
print("=" * 78)
print("1. CONSTANT-BIT / BYTE STRUCTURE OF S8A ACROSS 6 CARDS")
print("=" * 78)
andb = [0xFF] * 6
orb = [0] * 6
for s in S8A:
    for j in range(6):
        andb[j] &= s[j]
        orb[j] |= s[j]
print("AND:", " ".join(f"{x:02X}" for x in andb))
print("OR :", " ".join(f"{x:02X}" for x in orb))
const0 = [(j, b) for j in range(6) for b in range(8) if not (orb[j] >> b) & 1]
const1 = [(j, b) for j in range(6) for b in range(8) if (andb[j] >> b) & 1]
print("bits always 0:", const0)
print("bits always 1:", const1)
print("per-byte distinct values:", [sorted({s[j] for s in S8A}) for j in range(6)])

print()
print("=" * 78)
print("2. PAIRWISE CROSS-CARD DIFFERENTIALS  (XOR, diff mod 2^48, and vs uid/cardno/date)")
print("=" * 78)
uid_int = [int.from_bytes(u, "big") for u in UID]
s8_int = [u48(s) for s in S8A]
print(f"{'i-j':>6} {'xor(S8A)':>14} {'diff48(S8A)':>14} {'xor(UID)':>10} {'dcardno':>8} {'ddays':>6}")
DD = {i: (DATE[i][1], DATE[i][2]) for i in range(6)}
for i, j in itertools.combinations(range(6), 2):
    x = u48(S8A[i]) ^ u48(S8A[j])
    d = (s8_int[i] - s8_int[j]) % (1 << 48)
    ux = uid_int[i] ^ uid_int[j]
    print(f"{i}-{j:>5} {x:014X} {d:014X} {ux:010X} {CARDNO[i]-CARDNO[j]:>8} "
          f"{(DATE[i][1]-DATE[j][1])*31+(DATE[i][2]-DATE[j][2]):>6}")

print()
print("=" * 78)
print("3. IS diff CONSTANT ACROSS ADJACENT CARDNO (issuance order)?  (key = f(prev key))")
print("=" * 78)
order = sorted(range(6), key=lambda i: CARDNO[i])
seq = [S8A[i] for i in order]
print("order by cardno:", [(CARDNO[i], hx(S8A[i])) for i in order])
print("\nconsecutive XOR diffs:")
for a, b in zip(seq, seq[1:]):
    print("  ", hx(bytes(x ^ y for x, y in zip(a, b))))
print("consecutive diff mod 2^48:")
for a, b in zip(seq, seq[1:]):
    print("  ", f"{(u48(a) - u48(b)) % (1<<48):014X}")
print("consecutive cardno gaps:", [CARDNO[order[k+1]] - CARDNO[order[k]] for k in range(5)])

# test x_{n+1} = x_n ^ const, x_n + const, rotl(x_n) etc
def rot(x, n, w=48):
    n %= w
    return ((x << n) | (x >> (w - n))) & ((1 << w) - 1)

print("\nSame shift applied to every adjacent pair?  (shift, value) per pair:")
for k in range(5):
    x, y = s8_int[order[k]], s8_int[order[k+1]]
    print(f"  pair{k}: xor={x^y:012X} sub={ (y-x)%(1<<48):012X} "
          f"add={ (y+x)%(1<<48):012X}")

print()
print("=" * 78)
print("4. INTERNAL REDUNDANCY INSIDE S8A (checksum-like relations, 6 samples)")
print("=" * 78)
for name, fn in [
    ("last == xor(first5)", lambda s: s[5] == (s[0]^s[1]^s[2]^s[3]^s[4])),
    ("last == sum(first5)&0xFF", lambda s: s[5] == (sum(s[:5]) & 0xFF)),
    ("last == ~xor(first5)", lambda s: s[5] == ((s[0]^s[1]^s[2]^s[3]^s[4])^0xFF)),
    ("b3 == b4", lambda s: s[3] == s[4]),
    ("b3 == xor(all others)", lambda s: s[3] == (s[0]^s[1]^s[2]^s[4]^s[5])),
]:
    hits = [files[i] for i, s in enumerate(S8A) if fn(s)]
    print(f"  {name:28} hits={len(hits)}/6 {hits}")

# sum of all six bytes
print("  sum6 mod 256:", [f"{sum(s)&0xFF:02X}" for s in S8A])
print("  xor6        :", [f"{s[0]^s[1]^s[2]^s[3]^s[4]^s[5]:02X}" for s in S8A])

print()
print("=" * 78)
print("5. BYTE-LEVEL MATCH: is any S8A byte always equal to some source byte?")
print("=" * 78)
srcs = {"uid": UID, "s1": S1, "s4a": S4A, "factory": FACT}
for nm, pool in srcs.items():
    for k in range(6):
        for p in range(len(pool[0])):
            if all(S8A[i][k] == pool[i][p] for i in range(6)):
                print(f"  HIT S8A[{k}] == {nm}[{p}] on all 6")
print("  (nothing printed above => no constant byte-position identity)")

print()
print("=" * 78)
print("6. MUTUAL INFORMATION / CORRELATION  [6 samples -> TREND ONLY, not evidence]")
print("=" * 78)
def mi_bits(ys, xs):
    # byte->bit expansion, MI between each pair of bit positions
    out = []
    for a in range(8):
        yv = [(y >> a) & 1 for y in ys]
        for b in range(8):
            xv = [(x >> b) & 1 for x in xs]
            # MI in bits
            n = len(yv)
            p = {}
            for u, v in zip(yv, xv):
                p[(u, v)] = p.get((u, v), 0) + 1
            m = 0.0
            for (u, v), cnt in p.items():
                puv = cnt / n
                pu = sum(c for (uu, vv), c in p.items() if uu == u) / n
                pv = sum(c for (uu, vv), c in p.items() if vv == v) / n
                m += puv * math.log2(puv / (pu * pv))
            out.append((m, a, b))
    return sorted(out, reverse=True)

best = []
for nm, pool in srcs.items():
    for kb in range(6):          # s8a byte position
        for kp in range(len(pool[0])):  # source byte position
            mi = mi_bits([s[kb] for s in S8A], [pool[i][kp] for i in range(6)])
            best.append((mi[0][0], nm, kb, kp, mi[0][1], mi[0][2]))
best.sort(reverse=True)
print("Top 12 bit-pair MI (S8A byte/bit vs source byte/bit):")
for m, nm, kb, kp, ba, bb in best[:12]:
    print(f"  MI={m:.3f}  S8A[{kb}].bit{ba} vs {nm}[{kp}].bit{bb}")

# Spearman of s8a_int vs cardno / uid
def spearman(xs, ys):
    def rank(v):
        s = sorted(range(len(v)), key=lambda i: v[i])
        r = [0] * len(v)
        for pos, i in enumerate(s):
            r[i] = pos + 1
        return r
    rx, ry = rank(xs), rank(ys)
    n = len(xs)
    mx = sum(rx) / n; my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0

print("\nSpearman (trend only, n=6):")
print("  s8a_int ~ cardno :", round(spearman(s8_int, CARDNO), 3))
print("  s8a_int ~ uid    :", round(spearman(s8_int, uid_int), 3))
for k in range(6):
    print(f"  s8a[{k}] ~ cardno:", round(spearman([s[k] for s in S8A], CARDNO), 3),
          f" ~ uid:", round(spearman([s[k] for s in S8A], uid_int), 3))
