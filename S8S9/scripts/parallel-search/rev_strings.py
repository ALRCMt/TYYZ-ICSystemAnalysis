# -*- coding: utf-8 -*-
"""Targeted strings analysis of PN532CardReader.exe + config, for crypto/algorithm clues."""
import os, re
ROOT = r"C:\工具Tools\PCR532"
fp = os.path.join(ROOT, "PN532CardReader.exe")
buf = open(fp, "rb").read()

def utf16(buf, minlen=3):
    res=[]; cur=[]; start=0; i=0; n=len(buf)
    while i+1 < n:
        cp = buf[i] | (buf[i+1]<<8)
        if 0x20 <= cp <= 0x7e or 0x4e00 <= cp <= 0x9fff or cp in (0x3001,0x3002,0xff08,0xff09,0xff1a,0xff0c,0xff1f,0xff01,0x2018,0x2019,0x201c,0x201d):
            if not cur: start=i
            cur.append(chr(cp)); i+=2
        else:
            if len(cur)>=minlen: res.append((start,"".join(cur)))
            cur=[]; i+=2
    if len(cur)>=minlen: res.append((start,"".join(cur)))
    return res

ss = utf16(buf)
print("# PN532CardReader.exe  utf16 strings: %d" % len(ss))

CRYPTO = ["DES","Rijndael","AES","SHA","MD5","Crypto","crypto","HMAC","RandomNumber",
          "RNGCrypto","KeySize","Cipher","Encrypt","Decrypt","PasswordDerive"]
print("\n## A. crypto-API related strings")
seen=set()
for o,s in ss:
    if any(k in s for k in CRYPTO) and s not in seen:
        seen.add(s); print("  %#08x %s" % (o,s))

CN = ["密钥","母卡","分散","算法","发卡","出卡","一卡通","水控","扇区","密码","初始","默认","诱导","计算","生成","PSAM"]
print("\n## B. Chinese keyword strings")
seen=set()
for o,s in ss:
    if any(k in s for k in CN) and s not in seen:
        seen.add(s); print("  %#08x %s" % (o,s))

print("\n## C. all strings >=5 chars that look like ui/log text (ASCII, filtered)")
seen=set()
res=[]
for o,s in ss:
    if len(s)>=6 and re.fullmatch(r"[A-Za-z0-9 _\-\.:/\\]{6,60}", s) and s not in seen:
        seen.add(s); res.append((o,s))
print("  count=%d (omitted; see keyword hits above)" % len(res))
