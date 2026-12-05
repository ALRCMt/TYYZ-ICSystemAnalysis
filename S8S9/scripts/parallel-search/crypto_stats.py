# -*- coding: utf-8 -*-
"""Recompute the exact tested key space (no cipher calls) for findings_crypto.md."""
import json, os, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(os.path.join(HERE, "dataset.json"), encoding="utf-8"))
ext = json.load(open(os.path.join(HERE, "extracted_consts.json"), encoding="utf-8"))

def expand8(k):
    if len(k) == 8: return [k]
    if len(k) == 6: return [k + b"\x00\x00", k + k[:2], k + b"\xFF\xFF", k + k[-2:]]
    if len(k) > 8: return [k[:8], k[-8:]]
    return []
def expand16(k):
    if len(k) == 16: return [k]
    if len(k) == 6: return [k*2 + k[:4], k + b"\x00"*10, k + b"\xFF"*10]
    if len(k) == 8: return [k*2, k + b"\x00"*8, k + b"\xFF"*8]
    if len(k) == 12: return [k + k[:4], k + b"\x00"*4]
    if len(k) > 16: return [k[:16], k[-16:]]
    return []
def expand24(k):
    if len(k) == 24: return [k]
    if len(k) == 6: return [(k*4)[:24], k + b"\x00"*18, k + b"\xFF"*18]
    if len(k) == 8: return [(k*3)[:24], k + b"\x00"*16, k + b"\xFF"*16]
    if len(k) == 12: return [k + k, k + b"\x00"*12]
    if len(k) == 16: return [k + k[:8], k + b"\x00"*8]
    if len(k) == 20: return [k + b"\x00"*4, k[:8] + k[8:16] + k[16:20] + b"\xFF"*4]
    if len(k) > 24: return [k[:24], k[-24:]]
    return []
def expand32(k):
    if len(k) == 32: return [k]
    if len(k) == 16: return [k*2]
    if len(k) == 8: return [k*4]
    if len(k) == 6: return [(k*6)[:32]]
    if len(k) > 32: return [k[:32], k[-32:]]
    return []

cand = set()
for s in ext["hexstrings"]:
    try: cand.add(bytes.fromhex(s))
    except Exception: pass
for b in ("A2020BC0718D", "A0A1A2A3A4A5", "B0B1B2B3B4B5"):
    cand.add(bytes.fromhex(b))
for b in ("0123456789ABCDEF", "FEDCBA9876543210", "0001020304050607",
          "0011223344556677", "1122334455667788", "A0A1A2A3A4A5A6A7",
          "D3F7D3F7D3F7D3F7", "5A5A5A5A5A5A5A5A", "484558414354",
          "A2020BC0718DA202", "A2020BC0718D0000", "FFFFFFFFFFFFFFFF",
          "FFFFFFFFFFFFFFFFFFFFFFFF", "00000000000000FF"):
    cand.add(bytes.fromhex(b))
cand.add(b"\x00"*16); cand.add(b"\xFF"*16); cand.add(b"\x00"*24); cand.add(b"\xFF"*24)
for s in ext["hexstrings"]:
    a = s.encode()
    if len(a) in (8, 16, 24, 32): cand.add(a)
for b in ("A2020BC0718D0000", "A2020BC0718D0000A2020BC0718D0000",
          "A0A1A2A3A4A5A0A1", "A0A1A2A3A4A5A0A1A2A3A4A5A0A1",
          "0123456789ABCDEF01234567", "1122334455667788AABBCCDD"):
    cand.add(bytes.fromhex(b))
fixed = {}
for k in cand:
    if len(set(k)) <= 2 and set(k) not in ({0}, {0xFF}):
        continue
    fixed[k.hex().upper()] = k
print("base key byte-strings:", len(fixed))
# distinct per algorithm
for name, ef in [("DES", expand8), ("TDES2", expand16), ("TDES3", expand24),
                 ("AES128", expand16), ("AES192", expand24), ("AES256", expand32)]:
    s = set()
    for k in fixed.values():
        for kk in ef(k):
            s.add(kk)
    print(name, "distinct keys:", len(s))
# vector counts
S8n, S16n = 28, 8
npts = 34
# fixed pass
tot, selchecks = 0, 0
for k in fixed.values():
    for alg, key, blk in ([("DES", x, 8) for x in expand8(k)] +
                          [("TDES2", x, 8) for x in expand16(k)] +
                          [("TDES3", x, 8) for x in expand24(k)] +
                          [("AES128", x, 16) for x in expand16(k)] +
                          [("AES192", x, 16) for x in expand24(k)] +
                          [("AES256", x, 16) for x in expand32(k)]):
        modes = 2 if blk == 16 else 3
        v16 = 3 if blk == 16 else 1
        nvec = v16 * modes * 2
        tot += nvec
        selchecks += nvec * (S16n if blk == 16 else S8n)
print("fixed-pass vectors:", tot, "selection checks:", selchecks)
# card key pass (7 builders x 6 cards)
builders = ["S1_6", "S4A_6", "S4B_6", "UID4", "FACT8", "S1+S4A_2", "S4A+S1_2"]
tot2, sel2 = 0, 0
for b in builders:
    pass
print("\nSM4 distinct 16B keys:", len({k for k in fixed} ) )
