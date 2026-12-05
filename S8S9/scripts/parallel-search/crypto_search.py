# -*- coding: utf-8 -*-
"""
S8 KeyA = block-cipher dispersion test (pass 1: DES/3DES/AES; SM4 is pass 2 in crypto_sm4.py).
Hypothesis: S8A[6B] = Sel6( BC_master( pt(known card fields) ) ) XOR C
where C is one constant per (template, alg, mode) shared by all 6 cards, or C=0.
"""
import json, itertools, os, time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.algorithms import TripleDES  # deprecated but present

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(os.path.join(HERE, "dataset.json"), encoding="utf-8"))
TGT = [bytes(c["s8a_bytes"]) for c in data]

def card_pts(c):
    u = bytes(c["uid_bytes"]); cn = c["cardno"].to_bytes(4, "big"); cn3 = cn[1:]
    d = bytes(c["open_date"]); f = bytes(c["factory_bytes"])
    s1 = bytes(c["s1_bytes"]); s4a = bytes(c["s4a_bytes"]); s4b = bytes(c["s4b_bytes"])
    role = bytes([c["role"]])
    return {
        "uid4": u,
        "uid4+0000": u + b"\x00\x00\x00\x00",
        "uid4+bcc+000": u + bytes([c["bcc"]]) + b"\x00\x00\x00",
        "cardno3": cn3,
        "cardno3+00000": cn3 + b"\x00" * 5,
        "cardno3+uid4+00": cn3 + u + b"\x00",
        "cardno4+0000": cn + b"\x00\x00\x00\x00",
        "date3": d,
        "date3+00000": d + b"\x00" * 5,
        "date3+cardno3+00": d + cn3 + b"\x00\x00",
        "date3+uid4+00": d + u + b"\x00",
        "factory8": f,
        "s1_6": s1,
        "s1_6+0000": s1 + b"\x00\x00",
        "s1_6+dup": s1 + s1[:2],
        "s4a6+0000": s4a + b"\x00\x00",
        "s4a6+dup": s4a + s4a[:2],
        "s4b6+0000": s4b + b"\x00\x00",
        "s4b6+dup": s4b + s4b[:2],
        "uid4*2": u + u,
        "uid4_rev+0000": u[::-1] + b"\x00" * 4,
        "s1_6_rev+0000": s1[::-1] + b"\x00\x00",
        "role+status+000000": role + bytes([c["status_s1b2"]]) + b"\x00" * 6,
        "uid4+cardno3+role": u + cn3 + role,
        "uid4+date3+role": u + d + role,
        "05+uid4+000": b"\x05" + u + b"\x00\x00\x00",
        "uid4+s4a6[:3]": u + s4a[:3],
        "date3+s1_6[:5]": d + s1[:5],
        "factory4+uid4": f[:4] + u,
        "zeros8": b"\x00" * 8,
        # sector-number / index placeholder variants (offline systems often feed sector idx)
        "uid4+08+000": u + b"\x08\x00\x00\x00",
        "uid4+000+08": u + b"\x00\x00\x00\x08",
        "08+uid4+000": b"\x08" + u + b"\x00\x00\x00",
        "uid4+cardno3+08": u + cn3 + b"\x08",
    }

ALL_PTS = [card_pts(c) for c in data]
PT_NAMES = list(ALL_PTS[0].keys())

def expand8(k):
    if len(k) == 8: return [k]
    if len(k) == 6: return [k + b"\x00\x00", k + k[:2], k + b"\xFF\xFF", k + k[-2:]]
    if len(k) > 8:  return [k[:8], k[-8:]]
    return []

def expand16(k):
    if len(k) == 16: return [k]
    if len(k) == 6:  return [k * 2 + k[:4], k + b"\x00" * 10, k + b"\xFF" * 10]
    if len(k) == 8:  return [k * 2, k + b"\x00" * 8, k + b"\xFF" * 8]
    if len(k) == 12: return [k + k[:4], k + b"\x00" * 4]
    if len(k) > 16:  return [k[:16], k[-16:]]
    return []

def expand24(k):
    if len(k) == 24: return [k]
    if len(k) == 6:  return [(k * 4)[:24], k + b"\x00" * 18, k + b"\xFF" * 18]
    if len(k) == 8:  return [(k * 3)[:24], k + b"\x00" * 16, k + b"\xFF" * 16]
    if len(k) == 12: return [k + k, k + b"\x00" * 12]
    if len(k) == 16: return [k + k[:8], k + b"\x00" * 8]
    if len(k) == 20: return [(k + b"\x00" * 4), k[:8] + k[8:16] + k[16:20] + b"\xFF" * 4]
    if len(k) > 24:  return [k[:24], k[-24:]]
    return []

def expand32(k):
    if len(k) == 32: return [k]
    if len(k) == 16: return [k * 2]
    if len(k) == 8:  return [k * 4]
    if len(k) == 6:  return [(k * 6)[:32]]
    if len(k) > 32:  return [k[:32], k[-32:]]
    return []

# ---- fixed master-key candidate set ----
ext = json.load(open(os.path.join(HERE, "extracted_consts.json"), encoding="utf-8"))
cand = set()
for s in ext["hexstrings"]:
    try: cand.add(bytes.fromhex(s))
    except Exception: pass
cand.add(bytes.fromhex("A2020BC0718D")); cand.add(bytes.fromhex("A0A1A2A3A4A5"))
cand.add(bytes.fromhex("B0B1B2B3B4B5"))
for b in ("0123456789ABCDEF", "FEDCBA9876543210", "0001020304050607",
          "0011223344556677", "1122334455667788", "A0A1A2A3A4A5A6A7",
          "D3F7D3F7D3F7D3F7", "5A5A5A5A5A5A5A5A", "484558414354",
          "A2020BC0718DA202", "A2020BC0718D0000", "FFFFFFFFFFFFFFFF",
          "FFFFFFFFFFFFFFFFFFFFFFFF", "00000000000000FF"):
    cand.add(bytes.fromhex(b))
cand.add(b"\x00" * 16); cand.add(b"\xFF" * 16)
cand.add(b"\x00" * 24); cand.add(b"\xFF" * 24)
# ASCII forms of hex literals (keys sometimes stored as text) + 12B 3DES-2key forms
for s in ext["hexstrings"]:
    a = s.encode()
    if len(a) in (8, 16, 24, 32):
        cand.add(a)
for b in ("A2020BC0718D0000", "A2020BC0718D0000A2020BC0718D0000",
          "A0A1A2A3A4A5A0A1", "A0A1A2A3A4A5A0A1A2A3A4A5A0A1",
          "0123456789ABCDEF01234567", "112233445566778899AABBCC"):
    cand.add(bytes.fromhex(b))
# drop near-degenerate candidates (<=2 distinct bytes) except explicit all-00/FF
fixed = {}
for k in cand:
    if len(set(k)) <= 2 and set(k) not in ({0}, {0xFF}):
        continue
    fixed[k.hex().upper()] = k
print("candidate key bytes:", len(fixed), flush=True)

def variants(k):
    v = [("DES", x) for x in expand8(k)]
    v += [("TDES2", x) for x in expand16(k)]
    v += [("TDES3", x) for x in expand24(k)]
    v += [("AES128", x) for x in expand16(k)]
    v += [("AES192", x) for x in expand24(k)]
    v += [("AES256", x) for x in expand32(k)]
    return v

S8 = [tuple(c) for c in itertools.combinations(range(8), 6)]
S16 = [(0,1,2,3,4,5), (10,11,12,13,14,15), (0,2,4,6,8,10), (1,3,5,7,9,11),
       (2,3,4,5,6,7), (4,5,6,7,8,9), (6,7,8,9,10,11), (5,6,7,8,9,10)]

def pts16(p8):
    q = (p8 + b"\x00" * 8)[:8]
    return (q + q, (p8 + b"\x00" * 16)[:16], b"\x00" * 8 + q)

hits = []
tested = 0   # number of (template, key, alg, mode, dir[, 16exp]) test vectors
calls = 0

def check(name, outs, sels):
    global tested
    for sel in sels:
        if any(max(sel) >= len(o) for o in outs):
            return
        vec = [bytes(o[i] for i in sel) for o in outs]
        mask = bytes(a ^ b for a, b in zip(vec[0], TGT[0]))
        if all(bytes(a ^ b for a, b in zip(v, mask)) == t for v, t in zip(vec[1:], TGT[1:])):
            hits.append({"cand": name, "sel": list(sel), "mask": mask.hex().upper()})
            print("HIT", hits[-1], flush=True)

def run_fixed():
    global tested, calls
    for pname in PT_NAMES:
        for kn, kb in fixed.items():
            for alg, key in variants(kb):
                if alg == "DES" and len(key) != 8: continue
                if alg in ("TDES2", "TDES3") and len(key) not in (8, 16, 24): continue
                if alg.startswith("AES") and len(key) not in (16, 24, 32): continue
                block = 16 if alg.startswith("AES") else 8
                # DES/3DES: one plaintext expansion; AES: 3 expansions
                v16range = range(3) if block == 16 else range(1)
                for v16 in v16range:
                    for mode in ("ECB", "CBC", "CFB"):
                        if block == 16 and mode == "CFB":  # keep AES to ECB/CBC
                            continue
                        for direction in ("E", "D"):
                            outs = []
                            try:
                                for ci in range(6):
                                    p8 = ALL_PTS[ci][pname]
                                    pt = pts16((p8 + b"\x00"*16)[:16])[v16] if block == 16 else (p8 + b"\x00"*8)[:8]
                                    a = algorithms.AES(key) if block == 16 else TripleDES(key)
                                    m = modes.ECB() if mode == "ECB" else (
                                        modes.CBC(b"\x00" * block) if mode == "CBC" else modes.CFB(b"\x00" * block))
                                    c = Cipher(a, m)
                                    ctx = c.encryptor() if direction == "E" else c.decryptor()
                                    outs.append(ctx.update(pt) + ctx.finalize())
                                    calls += 1
                            except Exception:
                                continue
                            tested += 1
                            check(f"FIXED {kn}|{alg}|{mode}|{direction}|pt={pname}|v={v16}",
                                  outs, S16 if block == 16 else S8)

def run_card_keys():
    """per-card key from that card's own fields; key variant index aligned across cards."""
    global tested, calls
    builders = {
        "S1_6": lambda c: bytes(c["s1_bytes"]),
        "S4A_6": lambda c: bytes(c["s4a_bytes"]),
        "S4B_6": lambda c: bytes(c["s4b_bytes"]),
        "UID4": lambda c: bytes(c["uid_bytes"]),
        "FACT8": lambda c: bytes(c["factory_bytes"]),
        "S1+S4A_2": lambda c: bytes(c["s1_bytes"]) + bytes(c["s4a_bytes"][:2]),
        "S4A+S1_2": lambda c: bytes(c["s4a_bytes"]) + bytes(c["s1_bytes"][:2]),
        "S1_3+S4A_3": lambda c: bytes(c["s1_bytes"][:3]) + bytes(c["s4a_bytes"][:3]),
    }
    for pname in PT_NAMES:
        for bname, bf in builders.items():
            keysets = [bf(c) for c in data]
            exps = {"DES": expand8, "TDES2": expand16, "TDES3": expand24,
                    "AES128": expand16, "AES192": expand24, "AES256": expand32}
            for alg, ef in exps.items():
                block = 16 if alg.startswith("AES") else 8
                klists = [ef(k) for k in keysets]
                nv = min(len(x) for x in klists)
                for vi in range(nv):
                    v16range = range(3) if block == 16 else range(1)
                    for v16 in v16range:
                        for mode in ("ECB", "CBC", "CFB"):
                            if block == 16 and mode == "CFB": continue
                            for direction in ("E", "D"):
                                outs = []
                                try:
                                    for ci in range(6):
                                        key = klists[ci][vi]
                                        p8 = ALL_PTS[ci][pname]
                                        pt = pts16((p8 + b"\x00"*16)[:16])[v16] if block == 16 else (p8 + b"\x00"*8)[:8]
                                        a = algorithms.AES(key) if block == 16 else TripleDES(key)
                                        m = modes.ECB() if mode == "ECB" else (
                                            modes.CBC(b"\x00" * block) if mode == "CBC" else modes.CFB(b"\x00" * block))
                                        c = Cipher(a, m)
                                        ctx = c.encryptor() if direction == "E" else c.decryptor()
                                        outs.append(ctx.update(pt) + ctx.finalize())
                                        calls += 1
                                except Exception:
                                    continue
                                tested += 1
                                check(f"CARDKEY {bname}[{vi}]|{alg}|{mode}|{direction}|pt={pname}|v={v16}",
                                      outs, S16 if block == 16 else S8)

run_fixed()
print(f"fixed pass: tested={tested} cipher_calls={calls} hits={len(hits)} elapsed={round(time.time()-T0,1)}", flush=True)
run_card_keys()
print(f"card-key pass: tested={tested} cipher_calls={calls} hits={len(hits)} elapsed={round(time.time()-T0,1)}", flush=True)
json.dump({"tested": tested, "cipher_calls": calls, "hits": hits,
           "n_fixed_keys": len(fixed)},
          open(os.path.join(HERE, "crypto_result.json"), "w"), indent=1)
print("HITS:", len(hits))
for h in hits[:20]:
    print(h)
print("done in", round(time.time() - T0, 1), "s")

