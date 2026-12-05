# -*- coding: utf-8 -*-
"""S8A attack part 3: number-theoretic / arithmetic-expression mine, TEA/XXTEA,
non-crypto hashes, and (gap-closure) 4..5-element per-byte XOR subsets + unknown const.

Exact-match over 6 cards only; false-positive probability is negligible
(2^-40 per tested family member for the arithmetic families).
"""
import itertools, struct
from prng_lib import load, u48, u48le, hx, all_int_fields

cs = load()
FILES = [c["file"] for c in cs]
S8A = [bytes(c["s8a_bytes"]) for c in cs]
S8 = [u48(s) for s in S8A]
M48 = 1 << 48
M32 = 1 << 32

UID = [tuple(c["uid_bytes"]) for c in cs]
CN = [tuple(bytes([(c["cardno"] >> 16) & 255, (c["cardno"] >> 8) & 255, c["cardno"] & 255])) for c in cs]
DATE = [tuple(c["open_date"]) for c in cs]
FACT = [tuple(c["factory_bytes"]) for c in cs]
S1 = [tuple(c["s1_bytes"]) for c in cs]
S4 = [tuple(c["s4a_bytes"]) for c in cs]
S4B = [tuple(c["s4b_bytes"]) for c in cs]
MISC = [(c["role"], c["bcc"], c["status_s1b2"]) for c in cs]

def hamming_report(name, cand):
    hits = sum(1 for a, b in zip(cand, S8) if a == b)
    if hits:
        print(f"  HIT {name}: {hits}/6  {[hex(x) for x in cand]}")
    return hits

print("=" * 78)
print("A. AFFINE IN A DERIVED OPERAND:  y = a*b_i + c (mod 2^48 / 2^32 / 2^24)")
print("=" * 78)

fields = {}
# per-card integer base fields (full int)
for nm in ("uid_be", "uid_le", "cardno", "date_ymd16", "date_ymd10", "factory_be",
           "factory_le", "s1_be", "s1_le", "s4a_be", "s4a_le", "bcc", "role"):
    fields[nm] = [all_int_fields(c)[nm] for c in cs]

# byte-reversed variants of multi-byte fields
for nm, src in (("uid", UID), ("cardno", CN), ("date", DATE), ("factory", FACT),
                ("s1", S1), ("s4a", S4)):
    fields[nm + "_rev"] = [int.from_bytes(bytes(x)[::-1], "big") for x in src]

# derived b from a pair of base fields
base_names = ["uid_be", "uid_le", "cardno", "date_ymd16", "date_ymd10",
              "factory_be", "factory_le", "s1_be", "s1_le", "s4a_be", "s4a_le"]
derived = {}
for a_name, b_name in itertools.combinations(base_names, 2):
    A, B = fields[a_name], fields[b_name]
    derived[f"{a_name}^{b_name}"] = [x ^ y for x, y in zip(A, B)]
    derived[f"{a_name}+{b_name}"] = [(x + y) & (M48 - 1) for x, y in zip(A, B)]
    derived[f"{a_name}*{b_name}"] = [(x * y) & (M48 - 1) for x, y in zip(A, B)]
    derived[f"{a_name}-{b_name}"] = [(x - y) & (M48 - 1) for x, y in zip(A, B)]
derived["uid_be*cardno"] = fields["uid_be"]  # placeholder overwritten below
allb = dict(fields)
allb.update(derived)

def solve_affine(b, y, mod):
    """solve y_i = a*b_i + c mod mod for all i; return (a,c) or None"""
    db = (b[1] - b[0]) % mod
    dy = (y[1] - y[0]) % mod
    if db == 0:
        return None
    t = 0
    tmp = db
    while tmp % 2 == 0:
        tmp //= 2
        t += 1
    if mod & (mod - 1) == 0:
        w = mod.bit_length() - 1
        if t > 4 or t >= w:
            return None
        if (dy & ((1 << t) - 1)) != 0:
            return None
        u = db >> t
        red = 1 << (w - t)
        try:
            inv = pow(u, -1, red)
        except ValueError:
            return None
        a0 = ((dy >> t) * inv) % red
        cres = []
        for k in range(1 << t):
            a = a0 + k * red
            c = (y[0] - a * b[0]) % mod
            if all((a * b[i] + c) % mod == y[i] for i in range(len(b))):
                cres.append((a, c))
        return cres
    return None

hitsA = []
for bname, b in allb.items():
    for mod, yv, tag in ((M48, S8, "48"), (M32, [x & (M32 - 1) for x in S8], "32"),
                         (1 << 24, [x & 0xFFFFFF for x in S8], "24")):
        r = solve_affine(b, yv, mod)
        if r:
            hitsA.append((bname, tag, r))
            print(f"  HIT mod{tag} b={bname}: {[(hex(a),hex(c)) for a,c in r[:2]]}")
print("  tested:", len(allb), "operands x 3 moduli;", "hits:", len(hitsA) if hitsA else "NONE")

print()
print("=" * 78)
print("B. FIELD-PAIR ARITHMETIC (no secret constant): y = f(op g), byte orders")
print("=" * 78)
cand_ops = {
    "+": lambda x, y: (x + y) & (M48 - 1),
    "-": lambda x, y: (x - y) & (M48 - 1),
    "*": lambda x, y: (x * y) & (M48 - 1),
    "^": lambda x, y: x ^ y,
    "*x": lambda x, y: ((x * y) & (M48 - 1)) ^ x,
}
hitsB = []
for a_name, b_name in itertools.combinations(base_names, 2):
    A, B = fields[a_name], fields[b_name]
    for opname, f in cand_ops.items():
        vals = [f(x, y) & (M48 - 1) for x, y in zip(A, B)]
        if vals == S8 or [int.from_bytes(v.to_bytes(6, "big")[::-1], "big") for v in vals] == S8:
            hitsB.append((a_name, b_name, opname))
print("  hits:", hitsB if hitsB else "NONE (11 fields, all pairs, 5 ops, both byte orders)")

print()
print("=" * 78)
print("C. TEA / XTEA / XXTEA with card-field keys (Chinese MCU systems often use TEA)")
print("=" * 78)

M32_ = 0xFFFFFFFF
def tea_enc(v0, v1, k, rounds=32):
    s = 0
    d = 0x9E3779B9
    for _ in range(rounds):
        s = (s + d) & M32_
        v0 = (v0 + (((v1 << 4) + k[0]) ^ (v1 + s) ^ ((v1 >> 5) + k[1]))) & M32_
        v1 = (v1 + (((v0 << 4) + k[2]) ^ (v0 + s) ^ ((v0 >> 5) + k[3]))) & M32_
    return v0, v1

def xtea_enc(v0, v1, k, rounds=32):
    s = 0
    d = 0x9E3779B9
    for _ in range(rounds):
        v0 = (v0 + ((((v1 << 4) ^ (v1 >> 5)) + v1) ^ (s + k[s & 3]))) & M32_
        s = (s + d) & M32_
        v1 = (v1 + ((((v0 << 4) ^ (v0 >> 5)) + v0) ^ (s + k[(s >> 11) & 3]))) & M32_
    return v0, v1

def xxtea_enc(v, k, rounds=6):
    n = len(v)
    delta = 0x9E3779B9
    total = 0
    v = list(v)
    for _ in range(rounds):
        total = (total + delta) & M32_
        e = (total >> 2) & 3
        for p in range(n):
            y = v[(p + 1) % n]
            z = v[(p - 1) % n]
            mx = (((z >> 5) ^ (y << 2)) + ((y >> 3) ^ (z << 4))) ^ ((total ^ y) + (k[(p & 3) ^ e] ^ z))
            v[p] = (v[p] + mx) & M32_
    return v

def key_variants(i):
    """128-bit keys built from card i fields"""
    u = bytes(UID[i]); cn = bytes(CN[i]); dt = bytes(DATE[i]); f = bytes(FACT[i])
    s1 = bytes(S1[i]); s4 = bytes(S4[i]); s4b = bytes(S4B[i])
    ks = {
        "uid+cn+date+role": (u + cn + dt + bytes([MISC[i][0]]))[:16],
        "factory+uid+cn": (f + u + cn)[:16],
        "s1+s4+s4b": (s1 + s4 + s4b)[:16],
        "uid+factory": (u + f + b"\x00" * 4)[:16],
        "s1+s4": (s1 + s4 + b"\x00" * 4)[:16],
        "factory+s1": (f + s1 + b"\x00" * 2)[:16],
        "uid+s1": (u + s1 + b"\x00" * 6)[:16],
    }
    out = {}
    for nm, kb in ks.items():
        kb = (bytes(kb) + b"\x00" * 16)[:16]
        k = list(struct.unpack(">4I", kb))
        out[nm] = k
    return out

def block_variants(i):
    u = bytes(UID[i]); cn = bytes(CN[i]); dt = bytes(DATE[i]); f = bytes(FACT[i])
    s1 = bytes(S1[i]); s4 = bytes(S4[i])
    bs = {
        "uid+cn": (u + cn + b"\x00")[:8],
        "cn+date+zero": (cn + dt + b"\x00\x00")[:8],
        "factory8": f[:8],
        "date+cn": (dt + cn + b"\x00\x00")[:8],
        "s1+s4": (s1 + s4)[:8],
        "uid+date": (u + dt + b"\x00")[:8],
    }
    return {nm: (b[:8]) for nm, b in bs.items()}

hitsC = []
for ci in range(6):
    for knm, k in key_variants(ci).items():
        for bnm, blk in block_variants(ci).items():
            v0, v1 = struct.unpack(">2I", blk)
            outs = {
                "tea": tea_enc(v0, v1, k),
                "xtea": xtea_enc(v0, v1, k),
            }
            vv = xxtea_enc([v0, v1], k)
            outs["xxtea"] = (vv[0], vv[1])
            for onm, (o0, o1) in outs.items():
                ob = struct.pack(">2I", o0, o1)
                for sub in (ob[:6], ob[2:8], ob[::-1][:6], ob[::-1][2:8]):
                    if sub == S8A[ci]:
                        hitsC.append((FILES[ci], knm, bnm, onm, sub.hex()))
print("  hits:", hitsC if hitsC else f"NONE (6 cards x {len(key_variants(0))} keys x {len(block_variants(0))} blocks x 3 ciphers x 4 byte windows)")

print()
print("=" * 78)
print("D. NON-CRYPTO HASHES -> 6 bytes (FNV1a/64, Murmur3-32/64, djb2, sdbm, Jenkins, xxh32)")
print("=" * 78)

def fnv1a64(b):
    h = 0xCBF29CE484222325
    for x in b:
        h ^= x
        h = (h * 0x100000001B3) & ((1 << 64) - 1)
    return h
def fnv1a32(b):
    h = 0x811C9DC5
    for x in b:
        h ^= x
        h = (h * 0x01000193) & M32_
    return h
def djb2(b):
    h = 5381
    for x in b:
        h = ((h * 33) + x) & ((1 << 64) - 1)
    return h
def sdbm(b):
    h = 0
    for x in b:
        h = (x + (h << 6) + (h << 16) - h) & ((1 << 64) - 1)
    return h
def jenkins_oaat(b):
    h = 0
    for x in b:
        h = (h + x) & M32_
        h = (h + (h << 10)) & M32_
        h ^= h >> 6
    h = (h + (h << 3)) & M32_
    h ^= h >> 11
    h = (h + (h << 15)) & M32_
    return h
def murmur3_32(b, seed=0):
    c1, c2 = 0xcc9e2d51, 0x1b873593
    h = seed
    n = len(b)
    for i in range(0, n - n % 4, 4):
        k = struct.unpack_from("<I", b, i)[0]
        k = (k * c1) & M32_
        k = ((k << 15) | (k >> 17)) & M32_
        k = (k * c2) & M32_
        h ^= k
        h = ((h << 13) | (h >> 19)) & M32_
        h = (h * 5 + 0xe6546b64) & M32_
    k = 0
    tail = b[n - n % 4:]
    if len(tail) >= 3: k ^= tail[2] << 16
    if len(tail) >= 2: k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]
        k = (k * c1) & M32_; k = ((k << 15) | (k >> 17)) & M32_; k = (k * c2) & M32_
        h ^= k
    h ^= n
    h ^= h >> 16; h = (h * 0x85ebca6b) & M32_; h ^= h >> 13
    h = (h * 0xc2b2ae35) & M32_; h ^= h >> 16
    return h
def murmur64a(b, seed=0):
    m = 0xc6a4a7935bd1e995; r = 47
    h = (seed ^ (len(b) * m)) & ((1 << 64) - 1)
    n = len(b)
    for i in range(0, n - n % 8, 8):
        k = struct.unpack_from("<Q", b, i)[0]
        k = (k * m) & ((1 << 64) - 1); k ^= k >> r; k = (k * m) & ((1 << 64) - 1)
        h ^= k; h = (h * m) & ((1 << 64) - 1)
    tail = b[n - n % 8:]
    for i, x in enumerate(tail):
        h ^= x << (8 * i)
    if tail:
        h = (h * m) & ((1 << 64) - 1)
    h ^= h >> r; h = (h * m) & ((1 << 64) - 1); h ^= h >> r
    return h
def xxh32(b, seed=0):
    P1, P2, P3, P4, P5 = 2654435761, 2246822519, 3266489917, 668265263, 374761393
    n = len(b)
    if n >= 16:
        v1 = (seed + P1 + P2) & M32_; v2 = (seed + P2) & M32_
        v3 = seed & M32_; v4 = (seed - P1) & M32_
        def rnd(v, lane):
            v = (v + lane * P2) & M32_
            v = ((v << 13) | (v >> 19)) & M32_
            return (v * P1) & M32_
        i = 0
        while i + 16 <= n:
            v1 = rnd(v1, struct.unpack_from("<I", b, i)[0]); v2 = rnd(v2, struct.unpack_from("<I", b, i+4)[0])
            v3 = rnd(v3, struct.unpack_from("<I", b, i+8)[0]); v4 = rnd(v4, struct.unpack_from("<I", b, i+12)[0])
            i += 16
        h = (((v1 << 1) | (v1 >> 31)) + ((v2 << 7) | (v2 >> 25)) +
             ((v3 << 12) | (v3 >> 20)) + ((v4 << 18) | (v4 >> 14))) & M32_
    else:
        h = (seed + P5) & M32_
    h = (h + n) & M32_
    i = 0
    while i + 4 <= n:
        h = (h + struct.unpack_from("<I", b, i)[0] * P3) & M32_
        h = ((h << 17) | (h >> 15)) & M32_
        h = (h * P4) & M32_
        i += 4
    while i < n:
        h = (h + b[i] * P5) & M32_
        h = ((h << 11) | (h >> 21)) & M32_
        h = (h * P1) & M32_
        i += 1
    h ^= h >> 15; h = (h * P2) & M32_; h ^= h >> 13; h = (h * P3) & M32_; h ^= h >> 16
    return h

def encodings(i):
    u = bytes(UID[i]); cn = bytes(CN[i]); dt = bytes(DATE[i]); f = bytes(FACT[i])
    s1 = bytes(S1[i]); s4 = bytes(S4[i])
    d = {
        "uid": u,
        "uid_hex": cs[i]["uid"].encode(),
        "uid_hex_lower": cs[i]["uid"].lower().encode(),
        "cn3": cn,
        "cn_be": cn[::-1],
        "cn_dec": str(cs[i]["cardno"]).encode(),
        "date": dt,
        "factory": f,
        "s1": s1,
        "s4": s4,
        "uid+cn": u + cn,
        "uid+factory": u + f,
        "cn+date": cn + dt,
        "s1+s4": s1 + s4,
        "uid+cn+date": u + cn + dt,
        "factory+uid+cn+date": f + u + cn + dt,
    }
    return d

hashes = {"fnv1a64": fnv1a64, "fnv1a32": fnv1a32, "djb2": djb2, "sdbm": sdbm,
          "jenkins32": jenkins_oaat, "murmur3_32": murmur3_32,
          "murmur64a": murmur64a, "xxh32": xxh32}
hitsD = []
for ci in range(6):
    for enm, e in encodings(ci).items():
        for seedy in (0,):
            for hnm, hf in hashes.items():
                hv = hf(e) if "32" in hnm or hnm in ("jenkins32", "xxh32", "fnv1a32") else hf(e)
                for width in ((8,) if hv > M32_ else (4,)):
                    hb = hv.to_bytes(width, "big")
                    hbl = hv.to_bytes(width, "little")
                    for cand in (hb, hbl):
                        if cand[:6] == S8A[ci] or cand[-6:] == S8A[ci]:
                            hitsD.append((FILES[ci], enm, hnm, cand.hex()))
                        # try appending/repeating
                        rep = (cand * 2)[:6]
                        if rep == S8A[ci]:
                            hitsD.append((FILES[ci], enm, hnm + "_rep", rep.hex()))
print("  hits:", hitsD if hitsD else f"NONE (6 cards x {len(encodings(0))} encodings x {len(hashes)} hashes)")

print()
print("=" * 78)
print("E. GAP CLOSURE: per-byte XOR subset of k=4,5 pool bytes + unknown constant")
print("   (lead excluded only <=3 elements; pool = 30 input bytes)")
print("=" * 78)
POOL = []  # per card: list of 30 bytes
for i in range(6):
    POOL.append(list(UID[i]) + list(CN[i]) + list(DATE[i]) + list(FACT[i]) + list(S1[i]) + list(S4[i]))
print("  pool size:", len(POOL[0]), "bytes")

def xor_of(pool, idx):
    v = 0
    for j in idx:
        v ^= pool[j]
    return v

hitsE = []
import time
for k in (4, 5):
    t0 = time.time()
    n = len(POOL[0])
    for kb in range(6):     # output byte position
        tgt = [S8A[i][kb] for i in range(6)]
        found = 0
        for idx in itertools.combinations(range(n), k):
            x0 = xor_of(POOL[0], idx)
            C = x0 ^ tgt[0]
            ok = True
            for i in range(1, 6):
                if xor_of(POOL[i], idx) ^ tgt[i] != C:
                    ok = False
                    break
            if ok:
                hitsE.append((k, kb, idx, C))
                found += 1
    print(f"  k={k}: combos={sum(1 for _ in itertools.combinations(range(n), k))} time={time.time()-t0:.1f}s")
print("  hits:", hitsE if hitsE else "NONE (k=4,5 across all 6 output byte positions)")

print()
print("DONE arith")

