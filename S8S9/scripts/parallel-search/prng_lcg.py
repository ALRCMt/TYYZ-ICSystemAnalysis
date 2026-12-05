# -*- coding: utf-8 -*-
"""S8A attack: LCG / linear-recurrence structure solving.

Tests, for every card ordering (all 720 permutations + cardno order + file order),
whether S8A values form:
  * x_{n+1} = (a*x_n + c) mod 2^48          (full 6-byte state)
  * x_{n+1} = (a*x_n + c) mod 2^32, 2^24    (low bits as Java/C rand state)
  * x_{n+1} = (a*x_n) mod 2^48              (c = 0)
  * x_{n}   = (a*n + c) mod 2^48            (linear in issuance index)
  * x_{n+1} = x_n ^ c  / x_n + c            (constant transforms)
  * x_{n+1} = rotl(x_n, r) ^ c
Solves a,c from the first 3 points then verifies on the remaining ones.
Also tests standard LCG constants seeded with card fields (already in prng_search,
here we only do state-recurrence solving).
"""
import itertools
from prng_lib import load, u48, u48le, hx, all_int_fields

cs = load()
FILES = [c["file"] for c in cs]
S8A = [bytes(c["s8a_bytes"]) for c in cs]
CARDNO = [c["cardno"] for c in cs]
UID = [int.from_bytes(bytes(c["uid_bytes"]), "big") for c in cs]
M48 = 1 << 48

X_be = [u48(s) for s in S8A]
X_le = [u48le(s) for s in S8A]

orders = {"file": list(range(6)), "cardno": sorted(range(6), key=lambda i: CARDNO[i]),
          "uid": sorted(range(6), key=lambda i: UID[i])}
for perm in itertools.permutations(range(6)):
    orders["perm" + "".join(map(str, perm))] = list(perm)

def solve_lcg(mod, xs, trace=False):
    """Return list of (a,c) consistent with all xs under x_{n+1}=a*x_n+c mod mod."""
    if len(xs) < 3:
        return []
    x0, x1, x2 = xs[0], xs[1], xs[2]
    d = (x1 - x0) % mod
    r = (x2 - x1) % mod
    if d == 0:
        return []
    t = 0
    tmp = d
    while tmp % 2 == 0:
        tmp //= 2
        t += 1
    if t > 12:          # too many free bits -> skip enumerated branch
        return []
    # round mod down to 2^(sizeof) if mod is power of two
    if mod & (mod - 1) == 0:
        modbits = mod.bit_length() - 1
        if t >= modbits:
            return []
        red = 1 << (modbits - t)
        if r & ((1 << t) - 1):
            return []
        u = d >> t
        rhs = r >> t
        try:
            inv = pow(u, -1, red)
        except ValueError:
            return []
        a_base = (rhs * inv) % red
        cands = []
        for k in range(1 << t):
            a = a_base + k * red
            a %= mod
            c = (x1 - a * x0) % mod
            ok = True
            for i in range(len(xs) - 1):
                if (a * xs[i] + c) % mod != xs[i + 1]:
                    ok = False
                    break
            if ok:
                cands.append((a, c))
        return cands
    return []

print("=" * 78)
print("A. FULL 48-bit STATE LCG:  x_{n+1} = a*x_n + c (mod 2^48)")
print("=" * 78)
any_hit = []
for oname, order in orders.items():
    xs = [X_be[i] for i in order]
    sols = solve_lcg(M48, xs)
    if sols:
        any_hit.append((oname, sols))
        print(f"  {oname}: {len(sols)} solutions e.g. {[(hex(a),hex(c)) for a,c in sols[:3]]}")
print("  hits:" if any_hit else "  NO ordering yields a consistent 48-bit LCG (all 720 permutations + 3 natural orders)")

print()
print("=" * 78)
print("B. LCG ON TRUNCATED STATE (mod 2^32 / 2^24), various byte windows")
print("=" * 78)
windows = {
    "be_low4( bytes 2..5 )": lambda s: int.from_bytes(s[2:], "big"),
    "be_high4( bytes 0..3 )": lambda s: int.from_bytes(s[:4], "big"),
    "le_low4": lambda s: int.from_bytes(s[:4], "little"),
    "le_high4": lambda s: int.from_bytes(s[2:], "little"),
}
foundB = []
for wname, wf in windows.items():
    for modb in (32, 24, 16):
        mod = 1 << modb
        for oname, order in orders.items():
            xs = [wf(S8A[i]) & (mod - 1) for i in order]
            sols = solve_lcg(mod, xs)
            if sols:
                foundB.append((wname, modb, oname, sols[:3]))
                print(f"  HIT {wname} mod2^{modb} order={oname}: {[(hex(a),hex(c)) for a,c in sols[:3]]}")
if not foundB:
    print("  none (all windows x mod 2^32/2^24/2^16 x all orders)")

print()
print("=" * 78)
print("C. MULTIPLICATIVE LCG  x_{n+1} = a*x_n (mod 2^48), and x_n = a*n + c")
print("=" * 78)
def check_mult(mod, xs):
    # x_{n+1} = a*x_n mod mod : a = x2*x1^-1 (needs odd x1)
    out = []
    for i in range(1, len(xs) - 1):
        num = (xs[i + 1] - xs[i]) if False else None
    if all(x % 2 == 1 for x in xs):
        try:
            a = (xs[1] * pow(xs[0], -1, mod)) % mod
        except ValueError:
            return out
        if all((a * xs[i]) % mod == xs[i + 1] for i in range(len(xs) - 1)):
            out.append((a, 0))
    return out

hitsC = []
for oname, order in orders.items():
    xs = [X_be[i] for i in order]
    if all(x % 2 == 1 for x in xs):
        try:
            a = (xs[1] * pow(xs[0], -1, M48)) % M48
        except ValueError:
            a = None
        if a is not None and all((a * xs[i]) % M48 == xs[i + 1] for i in range(5)):
            hitsC.append(("mult", oname, a))
    # linear in index: x_n = a*n + c mod 2^48, n = 0..5
    d = (xs[2] - xs[1]) % M48
    r = (xs[1] - xs[0]) % M48
    if d == r and all((xs[i + 1] - xs[i]) % M48 == r for i in range(5)):
        hitsC.append(("lin_index", oname, r))
print("  hits:", hitsC if hitsC else "none")

print()
print("=" * 78)
print("D. AFFINE TRANSFORM OF PREVIOUS KEY: x' = rotl(x,r) ^ c  /  x' = (x*k+c)")
print("=" * 78)
def rotl(x, r, w=48):
    r %= w
    return ((x << r) | (x >> (w - r))) & ((1 << w) - 1) if r else x

hitsD = []
for oname, order in orders.items():
    xs = [X_be[i] for i in order]
    for r in range(48):
        cs_ = [rotl(xs[i], r) ^ xs[i + 1] for i in range(5)]
        if len(set(cs_)) == 1:
            hitsD.append(("rotl_xor", oname, r, cs_[0]))
    for r in range(48):
        cs_ = [(xs[i + 1] - rotl(xs[i], r)) % M48 for i in range(5)]
        if len(set(cs_)) == 1:
            hitsD.append(("rotl_add", oname, r, cs_[0]))
print("  hits:", hitsD if hitsD else "none (all rotations 0..47, all orders)")

print()
print("=" * 78)
print("E. 'SAME TRANSFORM ON EVERY ADJACENT PAIR' with cardno-scaled step")
print("   test delta_i = (x_{i+1}-x_i) mod 2^48  vs  gap_i = cardno diff")
print("=" * 78)
order = sorted(range(6), key=lambda i: CARDNO[i])
D = [(u48(S8A[order[k + 1]]) - u48(S8A[order[k]])) % M48 for k in range(5)]
G = [CARDNO[order[k + 1]] - CARDNO[order[k]] for k in range(5)]
print("  deltas:", [f"{d:012X}" for d in D])
print("  gaps  :", G)
# Is D_i = a*G_i mod 2^48 for one a?  solve from odd G
ok_any = []
for k in range(5):
    for j in range(5):
        if k == j:
            continue
        g = G[j]
        if g % 2 == 0:
            continue
        try:
            a = (D[j] * pow(g, -1, M48)) % M48
        except ValueError:
            continue
        if all((a * G[i]) % M48 == D[i] for i in range(5)):
            ok_any.append((k, j, a))
print("  D_i proportional to cardno-gap for a single a:", ok_any if ok_any else "no")
# also XOR relation: D_i XOR D_j vs G_i XOR G_j -- no structure possible with 5 points
print()
print("DONE lcg")
