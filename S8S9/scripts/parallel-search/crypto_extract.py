# -*- coding: utf-8 -*-
"""Extract candidate 8/16/24-byte constants from PCR532 binaries.
Save to extracted_consts.json for crypto_search.py."""
import re, json, os

BINS = [
    r"C:\工具Tools\PCR532\nfc-bin\nfc.dll",
    r"C:\工具Tools\PCR532\nfc-bin\nfd.dll",
    r"C:\工具Tools\PCR532\nfc-bin\libnfc.dll",
    r"C:\工具Tools\PCR532\nfc-bin\libnfc11.dll",
    r"C:\工具Tools\PCR532\nfc-bin\fctag.exe",
    r"C:\工具Tools\PCR532\nfc-bin\nfcemulatetag.exe",
    r"C:\工具Tools\PCR532\nfc-bin\nfc-mfsetuid.exe",
    r"C:\工具Tools\PCR532\nfc-bin\libnfc_hardnested.exe",
    r"C:\工具Tools\PCR532\PN532CardReader.exe",
    r"C:\工具Tools\PCR532\Crapto1Sharp.dll",
    r"C:\工具Tools\PCR532\ChameleonMiniGUI.exe",
]

hexstr = set()
# 1) ASCII hex strings of even length 12..48
pat_ascii = re.compile(rb'(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}){6,24}(?![0-9A-Fa-f])')
# 2) UTF-16LE hex strings
def utf16_le(b):
    out = []
    i = 0
    while i + 1 < len(b):
        ch = b[i]
        z = b[i+1]
        if z == 0 and 32 <= ch < 127:
            out.append(chr(ch)); i += 2
        else:
            out.append('\x00'); i += 1
    return ''.join(out)

pat_u16 = re.compile(r'(?:[0-9A-Fa-f]{2}){6,24}')

found_raw = []
for path in BINS:
    if not os.path.exists(path):
        continue
    b = open(path, 'rb').read()
    for m in pat_ascii.finditer(b):
        s = m.group().decode()
        if len(s) >= 12:
            hexstr.add(s.upper())
    u = utf16_le(b)
    for m in pat_u16.finditer(u):
        s = m.group()
        if len(s) >= 12:
            hexstr.add(s.upper())
    found_raw.append((os.path.basename(path), len(b)))

print("binaries scanned:", found_raw)
print("ascii/utf16 hex-string candidates:", len(hexstr))

# 3) raw high-entropy 8-byte runs (non-printable-heavy windows)
raw8 = set()
for path in BINS[:8]:
    if not os.path.exists(path):
        continue
    b = open(path, 'rb').read()
    # only in .rdata-ish? just scan whole file slide window
    for i in range(0, len(b) - 8, 1):
        w = b[i:i+8]
        # heuristics: no long run of same byte, not all zero/ff, has >=2 distinct
        if len(set(w)) < 6:
            continue
        # require at least 4 bytes with high nibble varied... keep cheap
        raw8.add(w)
print("raw 8-byte windows (distinct>=6):", len(raw8))

out = {
    "hexstrings": sorted(hexstr),
    "raw8_hex": sorted(x.hex().upper() for x in raw8),
}
json.dump(out, open(r"C:\工作面\s89\extracted_consts.json", "w"), indent=0)
print("saved. sample hexstrings:", sorted(hexstr)[:40])
