# -*- coding: utf-8 -*-
"""S8A attack: PRNG family sweep. Seeds = card fields (many encodings);
byte-stream variants = raw / bit-reversed bytes / nibble-swapped.
A hit requires the exact 6-byte S8A to appear in the PRNG byte stream
(any offset, any of the stream variants) AND for every one of the 6 cards.
"""
import random, itertools
import numpy as np
from prng_lib import load, all_int_fields, STR_SEEDS, hx

cs = load()
TARGETS = [bytes(c["s8a_bytes"]) for c in cs]
FILES = [c["file"] for c in cs]
NBYTES = 640

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
MASK48 = (1 << 48) - 1

REV = bytes(int(f"{b:08b}"[::-1], 2) for b in range(256))
NIB = bytes(((b & 0x0F) << 4) | (b >> 4) for b in range(256))

def variants(stream):
    return [
        ("raw", stream),
        ("bitrev", stream.translate(REV)),
        ("nibble", stream.translate(NIB)),
    ]

# ---------------- generators: name -> f(seed, nbytes) -> bytes ----------------

def _mt_py(seed, n):
    return random.Random(seed).randbytes(n)

def _mt_py48be(seed, n):
    r = random.Random(seed); out = bytearray()
    while len(out) < n:
        out += r.getrandbits(48).to_bytes(6, "big")
    return bytes(out[:n])

def _mt_py48le(seed, n):
    r = random.Random(seed); out = bytearray()
    while len(out) < n:
        out += r.getrandbits(48).to_bytes(6, "little")
    return bytes(out[:n])

def _mt_py32be(seed, n):
    r = random.Random(seed); out = bytearray()
    while len(out) < n:
        out += r.getrandbits(32).to_bytes(4, "big")
    return bytes(out[:n])

def _mt_py32le(seed, n):
    r = random.Random(seed); out = bytearray()
    while len(out) < n:
        out += r.getrandbits(32).to_bytes(4, "little")
    return bytes(out[:n])

def _mt_np(seed, n):
    rs = np.random.RandomState(seed & MASK32)
    w = rs.randint(0, 1 << 32, size=(n // 4) + 2, dtype=np.uint32)
    return w.tobytes()[:n]

def _mk_lcg(a, c, m, shift=0, bits=32, le=False):
    def gen(seed, n):
        st = seed % m
        out = bytearray()
        while len(out) < n:
            st = (a * st + c) % m
            v = (st >> shift) & ((1 << bits) - 1)
            out += v.to_bytes((bits + 7) // 8, "little" if le else "big")
        return bytes(out[:n])
    return gen

def _xorshift32(seed, n):
    x = (seed & MASK32) or 0x12345678
    out = bytearray()
    while len(out) < n:
        x ^= (x << 13) & MASK32; x ^= x >> 17; x ^= (x << 5) & MASK32
        x &= MASK32
        out += x.to_bytes(4, "big")
    return bytes(out[:n])

def _xorshift64(seed, n):
    x = (seed & MASK64) or 0x123456789ABCDEF
    out = bytearray()
    while len(out) < n:
        x ^= (x << 13) & MASK64; x ^= x >> 7; x ^= (x << 17) & MASK64
        x &= MASK64
        out += x.to_bytes(8, "big")
    return bytes(out[:n])

def _splitmix64(seed, n):
    st = seed & MASK64
    out = bytearray()
    while len(out) < n:
        st = (st + 0x9E3779B97F4A7C15) & MASK64
        z = st
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        z ^= z >> 31
        out += z.to_bytes(8, "big")
    return bytes(out[:n])

def _pcg32(seed, n):
    st = seed & MASK64
    inc = 1442695040888963407 & MASK64
    out = bytearray()
    while len(out) < n:
        st = (st * 6364136223846793005 + inc) & MASK64
        xs = (((st >> 18) ^ st) >> 27) & MASK32
        rot = st >> 59
        v = ((xs >> rot) | (xs << ((-rot) & 31))) & MASK32
        out += v.to_bytes(4, "big")
    return bytes(out[:n])

GENS = {
    "mt_py_randbytes": _mt_py,
    "mt_py_48be": _mt_py48be,
    "mt_py_48le": _mt_py48le,
    "mt_py_32be": _mt_py32be,
    "mt_py_32le": _mt_py32le,
    "mt_numpy": _mt_np,
    "glibc_type0": _mk_lcg(1103515245, 12345, 1 << 32, 0, 32),
    "glibc_type0_hi15": _mk_lcg(1103515245, 12345, 1 << 32, 16, 15),
    "msvc": _mk_lcg(214013, 2531011, 1 << 32, 16, 15),
    "borland": _mk_lcg(22695477, 1, 1 << 32, 16, 15),
    "nr_1664525": _mk_lcg(1664525, 1013904223, 1 << 32, 0, 32),
    "java48_le": _mk_lcg(25214903917, 11, 1 << 48, 0, 48, le=True),
    "java48_next32_hi": _mk_lcg(25214903917, 11, 1 << 48, 16, 32),
    "knuth_mmix": _mk_lcg(6364136223846793005, 1442695040888963407, 1 << 64, 0, 64),
    "xorshift32": _xorshift32,
    "xorshift64": _xorshift64,
    "splitmix64": _splitmix64,
    "pcg32": _pcg32,
}

print("=" * 78)
print("PRNG SWEEP: per-card seeds, search exact S8A in stream (any offset)")
print(f"generators={len(GENS)}; byte variants=3; stream={NBYTES}B")
print("=" * 78)

hits = []
tested = 0
for ci, c in enumerate(cs):
    target = TARGETS[ci]
    tacgt_rev = target  # stream variants already transpose
    seeds = all_int_fields(c)
    sseeds = STR_SEEDS(c)
    for gname, gfn in GENS.items():
        for sname, seed in seeds.items():
            try:
                stream = gfn(seed, NBYTES)
            except Exception as e:
                print("  gen error", gname, sname, e); continue
            tested += 1
            for vname, st in variants(stream):
                off = st.find(target)
                if off >= 0:
                    hits.append((FILES[ci], gname, sname, seed, vname, off))
    # string seeds only meaningful for Python-hash-seeded MT
    for sname, sstr in sseeds.items():
        for gname in ("mt_py_randbytes", "mt_py_48be", "mt_py_32be"):
            stream = GENS[gname](sstr, NBYTES)
            tested += 1
            for vname, st in variants(stream):
                if st.find(target) >= 0:
                    hits.append((FILES[ci], gname, sname, sstr, vname, st.find(target)))

print(f"per-card seed tests: {tested}  (~{tested*2/2**48:.2e} expected false positives)")
print("HITS:", hits if hits else "NONE")

print()
print("=" * 78)
print("BATCH MODE: one fixed seed emits the 6 keys in sequence")
print("(patterns built from S8A in file order / cardno order / uid order)")
print("=" * 78)
uid_int = [int.from_bytes(bytes(c["uid_bytes"]), "big") for c in cs]
cardno = [c["cardno"] for c in cs]
ord_card = sorted(range(6), key=lambda i: cardno[i])
ord_uid = sorted(range(6), key=lambda i: uid_int[i])
patterns = {
    "file_order": b"".join(TARGETS),
    "cardno_order": b"".join(TARGETS[i] for i in ord_card),
    "uid_order": b"".join(TARGETS[i] for i in ord_uid),
    "cardno_order_rev": b"".join(TARGETS[i] for i in reversed(ord_card)),
}

def draw_keys_mt(seed, order="big"):
    r = random.Random(seed)
    out = bytearray()
    for _ in range(6):
        v = r.getrandbits(48)
        out += v.to_bytes(6, order)
    return bytes(out)

def draw_keys_splitmix(seed, order="big"):
    st = seed & MASK64
    out = bytearray()
    for _ in range(6):
        st = (st + 0x9E3779B97F4A7C15) & MASK64
        z = st
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        z ^= z >> 31
        out += (z & MASK48).to_bytes(6, order)
    return bytes(out)

def draw_keys_lcg48(seed, order="big"):
    st = seed & MASK48
    out = bytearray()
    for _ in range(6):
        st = (25214903917 * st + 11) & MASK48
        out += st.to_bytes(6, order)
    return bytes(out)

found = []
seeds_checked = 0
# 1) small seeds 0..30000
for seed in range(30000):
    seeds_checked += 1
    for pname, pat in patterns.items():
        if draw_keys_mt(seed) == pat or draw_keys_mt(seed, "little") == pat:
            found.append(("mt", seed, pname))
    if draw_keys_splitmix(seed) == patterns["cardno_order"]:
        found.append(("splitmix", seed, "cardno_order"))
print(f"small-seed batch check (seed 0..29999): {seeds_checked} seeds, hits={found}")

# 2) timestamp seeds: every second in a window around each open_date (y stored as 24..26)
import datetime
found2 = []
cnt = 0
for y, m, d in sorted({(c["open_date"][0], c["open_date"][1], c["open_date"][2]) for c in cs}):
    base = datetime.datetime(2000 + y, m, d, tzinfo=datetime.timezone.utc)
    for dts in range(-43200, 43200 + 1):   # +-12h around midnight, 1 s steps
        seed = int(base.timestamp()) + dts
        cnt += 1
        for pname in ("cardno_order", "file_order"):
            if draw_keys_mt(seed) == patterns[pname]:
                found2.append(("mt", seed, pname))
print(f"timestamp-seed batch check: {cnt} seeds, hits={found2}")

# 3) millisecond timestamps, coarse: +-12h at 100 ms steps would be 864k; do 1s*1000 offsets sample
found3 = []
cnt3 = 0
for y, m, d in sorted({(c["open_date"][0], c["open_date"][1], c["open_date"][2]) for c in cs}):
    base = int(datetime.datetime(2000 + y, m, d, tzinfo=datetime.timezone.utc).timestamp()) * 1000
    for ms in range(0, 86400000, 500):   # 1 day / 0.5 s, 172800 seeds per date
        cnt3 += 1
        if draw_keys_mt(base + ms) == patterns["cardno_order"]:
            found3.append(("mt_ms", base + ms, "cardno_order"))
print(f"millisecond-seed sample check: {cnt3} seeds, hits={found3}")

print()
print("=" * 78)
print("PER-CARD timestamp seed around open date (single 48-bit draw)")
print("=" * 78)
found4 = []
cnt4 = 0
for ci, c in enumerate(cs):
    y, m, d = c["open_date"]
    base = int(datetime.datetime(2000 + y, m, d, tzinfo=datetime.timezone.utc).timestamp())
    for dts in range(-86400, 86400 + 1, 1):
        seed = base + dts
        cnt4 += 1
        if draw_keys_mt(seed) == TARGETS[ci]:
            found4.append((FILES[ci], seed))
print(f"per-card ts seeds: {cnt4}, hits={found4}")
print()
print("DONE")

