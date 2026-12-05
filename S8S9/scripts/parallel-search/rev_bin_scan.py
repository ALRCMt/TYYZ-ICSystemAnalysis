# -*- coding: utf-8 -*-
"""Rev-eng scanner for PCR532 binaries: crypto tables, key blocks, strings.
Read-only. Outputs to stdout (tee'd to file by caller)."""
import os, sys, re, json, math
from collections import defaultdict

ROOT = r"C:\工具Tools\PCR532"
TARGETS = [
    r"PN532CardReader.exe", r"nfc-bin\nfc.dll", r"nfc-bin\nfd.dll",
    r"nfc-bin\libnfc.dll", r"nfc-bin\mfoc.exe", r"nfc-bin\mfocx64.exe",
    r"nfc-bin\libnfc_hardnested.exe", r"nfc-bin\nfc-mfsetuid.exe",
    r"nfc-bin\nlist.exe", r"nfc-bin\libnfc.dll", r"Crapto1Sharp.dll",
    r"DynamicExpresso.Core.dll", r"Newtonsoft.Json.dll",
]

out = []
def p(s=""):
    print(s)
    out.append(s)

# ---------- known crypto table signatures ----------
DES_S1 = bytes([14,4,13,1,2,15,11,8,3,10,6,12,5,9,0,7])
DES_SBOX_INT_LE = bytes([0x00,0x00,0x01,0x01,0x04,0x00,0x00,0x00,0x40,0x01,0x04,0x00,0x00,0x00,0x00,0x00])
AES_SBOX = bytes([0x63,0x7C,0x77,0x7B,0xF2,0x6B,0x6F,0xC5,0x30,0x01,0x67,0x2B,0xFE,0xD7,0xAB,0x76])
AES_RCON = bytes([0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1B,0x36])
SM4_SBOX = bytes([0xD6,0x90,0xE9,0xFE,0xCC,0xE1,0x3D,0xB7,0x16,0xB6,0x14,0xC2,0x28,0xFB,0x2C,0x05])
SM4_FK = bytes([0xA3,0xB1,0xBA,0xC6])
SM4_CK = bytes([0x00,0x00,0x70,0x00])

SIGS = {
 "DES_S1_table": DES_S1,
 "DES_SPbox_le": DES_SBOX_INT_LE,
 "AES_SBOX": AES_SBOX,
 "AES_RCON": AES_RCON,
 "SM4_SBOX": SM4_SBOX,
 "SM4_FK": SM4_FK,
 "SM4_CK": SM4_CK,
}

def find_all(buf, pat):
    r = []
    start = 0
    while True:
        i = buf.find(pat, start)
        if i < 0: break
        r.append(i)
        start = i + 1
        if len(r) > 40: break
    return r

def entropy(b):
    if not b: return 0.0
    c = defaultdict(int)
    for x in b: c[x]+=1
    n = len(b)
    return -sum((v/n)*math.log2(v/n) for v in c.values())

# ---------- load targets ----------
blobs = {}
for rel in TARGETS:
    fp = os.path.join(ROOT, rel)
    if os.path.isfile(fp):
        with open(fp, "rb") as f:
            blobs[rel] = f.read()

p("# Binary crypto-table / key scan")
p("# root: %s" % ROOT)
p()
p("## 1. files scanned")
for k,v in blobs.items():
    p("  %-40s %9d bytes" % (k, len(v)))
p()

p("## 2. known crypto table signatures")
for name, sig in SIGS.items():
    hits = []
    for rel, buf in blobs.items():
        for off in find_all(buf, sig):
            hits.append((rel, off))
    p("  %-16s %s" % (name, ("FOUND " + repr(hits)) if hits else "absent"))
p()

# ---------- permutation-table detection (256-byte S-box of any kind) ----------
p("## 3. 256-byte permutation blocks (potential S-boxes)")
for rel, buf in blobs.items():
    found = []
    for off in range(0, len(buf)-256, 4):
        win = buf[off:off+256]
        if len(set(win)) == 256:
            found.append(off)
    if found:
        p("  %s: %d permutation blocks at %s" % (rel, len(found), [hex(x) for x in found[:10]]))
        for off in found[:3]:
            p("      @%#x first16=%s" % (off, buf[off:off+16].hex().upper()))
p()

# ---------- UTF-16LE / GBK / ASCII strings with crypto keywords ----------
KW = ["key","Key","KEY","密钥","母卡","母密钥","PSAM","psam","diversif","Diversif","算法",
      "3DES","DES","AES","SM4","分散","一卡通","水控","出卡","发卡","扇区","sector","Sector",
      "M1","mifare","Mifare","nested","darkside","default","字典","密钥组","KeyA","KeyB"]
KWU = [k for k in KW]

def utf16_strings(buf, minlen=3):
    res = []
    i = 0
    n = len(buf)
    cur = []
    start = 0
    while i+1 < n:
        lo, hi = buf[i], buf[i+1]
        if hi == 0 and 0x20 <= lo <= 0x7e:
            if not cur: start = i
            cur.append(chr(lo))
            i += 2
        elif 0x4e00 <= (lo | (hi<<8)) <= 0x9fff:
            if not cur: start = i
            cur.append(chr(lo | (hi<<8)))
            i += 2
        else:
            if len(cur) >= minlen:
                res.append((start, "".join(cur)))
            cur = []
            i += 2
    if len(cur) >= minlen: res.append((start, "".join(cur)))
    return res

p("## 4. strings containing crypto keywords (UTF-16LE, in .NET exe)")
for rel, buf in blobs.items():
    if not rel.lower().endswith((".exe",".dll")): continue
    ss = utf16_strings(buf)
    hits = [(o,s) for o,s in ss if any(k in s for k in KWU)]
    p("  -- %s: %d utf16 strings, %d keyword hits" % (rel, len(ss), len(hits)))
    for o,s in hits[:60]:
        p("     %#08x %s" % (o, s))
p()

# ---------- high-entropy 16/24/32-byte windows ----------
p("## 5. high-entropy aligned 16-byte windows (>=7.0 bits/byte), rare")
for rel, buf in blobs.items():
    cands = []
    for off in range(0, len(buf)-16, 16):
        win = buf[off:off+16]
        if len(set(win)) < 13: continue
        e = entropy(win)
        if e < 3.7: continue   # 16 bytes -> max 4.0
        # rarity: the window must not repeat in file
        if buf.find(win, off+1) >= 0: continue
        cands.append((off, win))
    p("  -- %s: %d candidates" % (rel, len(cands)))
    for off, win in cands[:25]:
        p("     %#08x %s" % (off, win.hex().upper()))
p()

print()
print("### summary written to findings_rev.md by caller")
