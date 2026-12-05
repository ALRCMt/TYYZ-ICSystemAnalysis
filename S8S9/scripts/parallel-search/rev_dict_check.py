# -*- coding: utf-8 -*-
"""Check whether our 6 S8A keys appear in public key dictionaries shipped with PCR532.
Also report dictionary format/statistics. Read-only."""
import os, re, json

ROOT = r"C:\工具Tools\PCR532"
DICTS = [
    r"nfc-bin\libnfc.db",
    r"auto_keys\history.db",
    r"auto_keys\h.dic",
    r"nfc-bin\blank.db",
    r"nfc-bin\blankq.db",
]

TARGET = [  # s8a, s8b, s9a, s9b per card
    ("11.dump",   "B4F230555FB9","D4761D555FB5","B4F310555FBD","D4773D555FB1"),
    ("实验1.dump","C289EDBF780E","A20DC0BF7802","C288CDBF780A","A20CE0BF7806"),
    ("实验2.dump","DDF888D15F3D","BD7CA5D15F31","DDF9A8D15F39","BD7D85D15F35"),
    ("实验3.dump","2E0CA56BAC6D","4E88886BAC61","2E0D856BAC69","4E89A86BAC65"),
    ("实验4.dump","31131815A8F6","51973515A8FA","31123815A8F2","51961515A8FE"),
    ("新1.dump",  "9EC9AA1BEA2B","FE4D871BEA27","9EC88A1BEA2F","FE4CA71BEA23"),
]

def load(rel):
    fp = os.path.join(ROOT, rel)
    if not os.path.isfile(fp):
        return None
    with open(fp, "rb") as f:
        return f.read()

print("# Dictionary membership test for S8/S9 keys")
for rel in DICTS:
    buf = load(rel)
    if buf is None:
        print("  %-24s MISSING" % rel); continue
    print("\n== %s (%d bytes) ==" % (rel, len(buf)))
    # crude format report
    printable = sum(1 for b in buf[:4096] if 32 <= b < 127)
    print("   first 64 bytes: %s" % buf[:64].hex().upper())
    print("   printable ratio first4k: %.2f" % (printable/4096))
    # guess key record size by looking for newline structure
    nl = buf.count(b"\n")
    crlf = buf.count(b"\r\n")
    print("   LF=%d CRLF=%d" % (nl, crlf))
    head = buf[:400].decode("latin-1").replace("\r","<CR>").replace("\n","<LF>\n      ")
    print("   head: %s" % head)
    # membership: raw binary 6-byte, hex-ascii upper/lower, with separators
    hits = []
    for card, *keys in TARGET:
        for k in keys:
            kb = bytes.fromhex(k)
            found = []
            if kb in buf: found.append("raw-bin")
            if k.encode() in buf: found.append("hex-upper-ascii")
            if k.lower().encode() in buf: found.append("hex-lower-ascii")
            if b" ".join(kb[i:i+1].hex().upper().encode() for i in range(6)) in buf: found.append("hex-spaced")
            if b":".join(kb[i:i+1].hex().upper().encode() for i in range(6)) in buf: found.append("hex-colon")
            if found:
                hits.append((card, k, found))
    if hits:
        print("   *** HITS:")
        for h in hits: print("      ", h)
    else:
        print("   no hits for any of the 24 S8/S9 keys (bin or hex-ascii forms)")

# Also: does libnfc.db contain the S1/S4 keys (known-broken, likely public defaults)?
print("\n# sanity: known S1/S4 keys present in libnfc.db?")
buf = load(r"nfc-bin\libnfc.db")
if buf:
    for name, k in [("s1_11","62FADD835FBE"),("s1_exp1","9D67891EA059"),
                    ("s4b_const","A2020BC0718D"),("s4a_11","04C886069681"),
                    ("FKEY-A","A0A1A2A3A4A5"),("NDEF","D3F7D3F7D3F7")]:
        kb = bytes.fromhex(k)
        print("  %-10s %s  raw=%s hexU=%s" % (name, k, kb in buf, k.encode() in buf))
