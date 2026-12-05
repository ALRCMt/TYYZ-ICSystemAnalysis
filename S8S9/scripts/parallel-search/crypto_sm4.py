# -*- coding: utf-8 -*-
"""
S8 KeyA = SM4 dispersion test (pass 2). Grouped jobs -> Node SM4 engine -> selection + XOR-const fit.
"""
import json, os, subprocess, time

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
        "uid4": u, "uid4+0000": u + b"\x00"*4, "cardno3": cn3,
        "cardno3+00000": cn3 + b"\x00"*5, "cardno3+uid4+00": cn3 + u + b"\x00",
        "cardno4+0000": cn + b"\x00"*4, "date3": d, "date3+00000": d + b"\x00"*5,
        "date3+cardno3+00": d + cn3 + b"\x00"*2, "date3+uid4+00": d + u + b"\x00",
        "factory8": f, "s1_6": s1, "s1_6+0000": s1 + b"\x00"*2, "s1_6+dup": s1 + s1[:2],
        "s4a6+0000": s4a + b"\x00"*2, "s4a6+dup": s4a + s4a[:2],
        "s4b6+0000": s4b + b"\x00"*2, "s4b6+dup": s4b + s4b[:2],
        "uid4*2": u + u, "uid4_rev+0000": u[::-1] + b"\x00"*4,
        "s1_6_rev+0000": s1[::-1] + b"\x00"*2,
        "role+status+000000": role + bytes([c["status_s1b2"]]) + b"\x00"*6,
        "uid4+cardno3+role": u + cn3 + role, "uid4+date3+role": u + d + role,
        "05+uid4+000": b"\x05" + u + b"\x00"*3, "zeros8": b"\x00"*8,
        "factory4+uid4": f[:4] + u,
        "uid4+08+000": u + b"\x08\x00\x00\x00", "uid4+000+08": u + b"\x00\x00\x00\x08",
        "08+uid4+000": b"\x08" + u + b"\x00\x00\x00", "uid4+cardno3+08": u + cn3 + b"\x08",
    }
ALL_PTS = [card_pts(c) for c in data]
PT_NAMES = list(ALL_PTS[0].keys())

def p16(p8):
    q = (p8 + b"\x00" * 8)[:8]
    return (q + q, (p8 + b"\x00" * 16)[:16], b"\x00" * 8 + q)

def expand16(k):
    if len(k) == 16: return [k]
    if len(k) == 6:  return [k*2 + k[:4], k + b"\x00"*10, k + b"\xFF"*10]
    if len(k) == 8:  return [k*2, k + b"\x00"*8, k + b"\xFF"*8]
    if len(k) == 12: return [k + k[:4], k + b"\x00"*4]
    if len(k) > 16:  return [k[:16], k[-16:]]
    return []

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
cand.add(b"\x00"*16); cand.add(b"\xFF"*16)
for s in ext["hexstrings"]:
    a = s.encode()
    if len(a) in (16, 32):
        cand.add(a)

jobs, meta = [], []
seen = set()
kid = 0
for k in cand:
    for kk in expand16(k):
        if kk in seen: continue
        seen.add(kk); kid += 1
        jobs.append({"key": kk.hex()}); meta.append(("FIXED%d:%s" % (kid, kk.hex().upper()), None))
print("distinct 16B fixed keys:", kid, flush=True)

builders = {
    "S1_6": lambda c: bytes(c["s1_bytes"]),
    "S4A_6": lambda c: bytes(c["s4a_bytes"]),
    "S4B_6": lambda c: bytes(c["s4b_bytes"]),
    "UID4": lambda c: bytes(c["uid_bytes"]),
    "FACT8": lambda c: bytes(c["factory_bytes"]),
    "S1+S4A_2": lambda c: bytes(c["s1_bytes"]) + bytes(c["s4a_bytes"][:2]),
    "S4A+S1_2": lambda c: bytes(c["s4a_bytes"]) + bytes(c["s1_bytes"][:2]),
}
for bname, bf in builders.items():
    exps = [expand16(bf(c)) for c in data]
    nv = min(len(e) for e in exps)
    for vi in range(nv):
        kl = [e[vi] for e in exps]
        jobs.append({"key": kl[0].hex(), "keys": [x.hex() for x in kl]})
        meta.append(("CARD_%s[%d]" % (bname, vi), kl))
print("total base keys:", len(jobs), flush=True)

MODE_DIR = [(m, d) for m in ("ecb", "cbc", "cfb") for d in ("E", "D")]
work, wmeta = [], []
for (label, kl) in meta:
    for pname in PT_NAMES:
        for v16 in range(3):
            pts = [p16(ALL_PTS[ci][pname])[v16].hex() for ci in range(6)]
            for mode, d in MODE_DIR:
                j = {"key": jobs[len(wmeta)]["key"] if False else (kl[0].hex() if kl else None),
                     "mode": mode, "dir": d, "pts": pts}
                # fixed keys: job key varies per base entry; rebuild properly below
                work.append(j); wmeta.append((label, kl, pname, v16, mode, d))
# rebuild keys correctly
work = []
wmeta = []
for (label, kl) in meta:
    if kl is None:
        base_key = None
    else:
        base_key = [x.hex() for x in kl]
    # find the fixed key hex from label
    if kl is None:
        khex = label.split(":", 1)[1]
        job = {"key": khex}
    else:
        job = {"key": base_key[0], "keys": base_key}
    for pname in PT_NAMES:
        for v16 in range(3):
            pts = [p16(ALL_PTS[ci][pname])[v16].hex() for ci in range(6)]
            for mode, d in MODE_DIR:
                j = dict(job); j["mode"] = mode; j["dir"] = d; j["pts"] = pts
                work.append(j); wmeta.append((label, pname, v16, mode, d))

print("sm4 jobs:", len(work), flush=True)
json.dump(work, open(os.path.join(HERE, "sm4_jobs.json"), "w"))
r = subprocess.run(["node", os.path.join(HERE, "crypto_sm4.js")], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout.strip(), r.stderr.strip()[:2000], flush=True)
if not os.path.exists(os.path.join(HERE, "sm4_results.json")):
    raise SystemExit("node failed")
res = json.load(open(os.path.join(HERE, "sm4_results.json")))

S16 = [(0,1,2,3,4,5), (10,11,12,13,14,15), (0,2,4,6,8,10), (1,3,5,7,9,11),
       (2,3,4,5,6,7), (4,5,6,7,8,9), (6,7,8,9,10,11), (5,6,7,8,9,10)]
hits = []
for wi, (w, o) in enumerate(zip(wmeta, res)):
    outs = [bytes.fromhex(h) for h in o]
    if any(len(x) != 16 for x in outs):
        continue
    for sel in S16:
        vec = [bytes(x[i] for i in sel) for x in outs]
        mask = bytes(a ^ b for a, b in zip(vec[0], TGT[0]))
        if all(bytes(a ^ b for a, b in zip(v, mask)) == t for v, t in zip(vec[1:], TGT[1:])):
            hits.append({"idx": wi, "jobkey": work[wi].get("key"), "cand": str(w), "sel": list(sel), "mask": mask.hex().upper()})
            print("HIT", hits[-1], flush=True)

print("SM4 tested:", len(work), "hits:", len(hits), "elapsed:", round(time.time()-T0,1))
json.dump({"tested": len(work), "hits": hits},
          open(os.path.join(HERE, "crypto_sm4_result.json"), "w"), indent=1)
