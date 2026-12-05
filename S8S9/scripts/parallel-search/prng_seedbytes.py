# -*- coding: utf-8 -*-
"""MT19937 seeded with a BYTE-ARRAY seed (Python init_by_array path) and numpy
array-seeded RandomState.  Common when a developer seeds with a card UID buffer
instead of an integer.  Byte-order / offset variants included.
"""
import random
import numpy as np
from prng_lib import load

cs = load()
FILES = [c["file"] for c in cs]
TARGETS = [bytes(c["s8a_bytes"]) for c in cs]
REV = bytes(int(f"{b:08b}"[::-1], 2) for b in range(256))
NIB = bytes(((b & 0x0F) << 4) | (b >> 4) for b in range(256))

def buf_variants(c):
    u = bytes(c["uid_bytes"]); f = bytes(c["factory_bytes"]); s1 = bytes(c["s1_bytes"])
    s4 = bytes(c["s4a_bytes"]); dt = bytes(c["open_date"])
    cn = bytes([(c["cardno"] >> 16) & 255, (c["cardno"] >> 8) & 255, c["cardno"] & 255])
    raw = {
        "uid": u, "uid_rev": u[::-1], "factory": f, "factory_rev": f[::-1],
        "s1": s1, "s4": s4, "cn3": cn, "cn3_rev": cn[::-1], "date3": dt,
        "uid+cn": u + cn, "cn+uid": cn + u, "uid+factory": u + f,
        "factory+uid": f + u, "s1+s4": s1 + s4, "all": u + cn + dt + f + s1 + s4,
        "uid_hex_ascii": c["uid"].encode(), "uid_hex_lower": c["uid"].lower().encode(),
        "cn_dec": str(c["cardno"]).encode(),
    }
    return raw

print("=" * 78)
print("MT19937 with byte-array seeds (Python init_by_array) incl. bit/nibble variants")
print("=" * 78)
hits = []
tested = 0
for ci, c in enumerate(cs):
    tgt = TARGETS[ci]
    for name, buf in buf_variants(c).items():
        seeds = [buf]
        if buf:
            seeds.append(buf[::-1])
        for sidx, sb in enumerate(seeds):
            for gname, gen in (
                ("randbytes", lambda s: random.Random(s).randbytes(768)),
                ("getbits48be", lambda s: b"".join(
                    random.Random(s).getrandbits(48).to_bytes(6, "big") for _ in range(20))),
                ("getbits48le", lambda s: b"".join(
                    random.Random(s).getrandbits(48).to_bytes(6, "little") for _ in range(20))),
                ("npseed_array", lambda s: np.random.RandomState(
                    list(s) or [0]).randint(0, 1 << 32, size=200, dtype=np.uint32).tobytes()),
            ):
                stream = gen(sb)
                tested += 1
                for vname, st in (("raw", stream), ("bitrev", stream.translate(REV)),
                                  ("nibble", stream.translate(NIB))):
                    if st.find(tgt) >= 0:
                        hits.append((FILES[ci], name, sidx, gname, vname, st.find(tgt)))
print(f"tested={tested}  hits={hits if hits else 'NONE'}")
