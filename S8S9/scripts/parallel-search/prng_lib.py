# -*- coding: utf-8 -*-
"""Shared helpers for S8A PRNG / number-theory attack."""
import json, itertools, struct

PATH = r"C:\工作面\s89\dataset.json"

def hx(b):
    return b.hex().upper()

def load():
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)

def u48(bs):          # big-endian 6-byte -> int
    return int.from_bytes(bytes(bs), "big")

def u48le(bs):
    return int.from_bytes(bytes(bs), "little")

def all_int_fields(c):
    """Return dict name -> int for every per-card integer encoding we may seed with."""
    d = {}
    u = bytes(c["uid_bytes"])
    d["uid_be"] = int.from_bytes(u, "big")
    d["uid_le"] = int.from_bytes(u, "little")
    d["cardno"] = c["cardno"]
    y, m, dd = c["open_date"]
    d["date_ymd16"] = (y << 16) | (m << 8) | dd
    d["date_ymd10"] = y * 10000 + m * 100 + dd
    d["date_days"] = y * 372 + m * 31 + dd
    d["date_epoch"] = (y + 2000) * 10000 + m * 100 + dd
    f = bytes(c["factory_bytes"])
    d["factory_be"] = int.from_bytes(f, "big")
    d["factory_le"] = int.from_bytes(f, "little")
    s1 = bytes(c["s1_bytes"])
    d["s1_be"] = int.from_bytes(s1, "big")
    d["s1_le"] = int.from_bytes(s1, "little")
    s4 = bytes(c["s4a_bytes"])
    d["s4a_be"] = int.from_bytes(s4, "big")
    d["s4a_le"] = int.from_bytes(s4, "little")
    d["bcc"] = c["bcc"]
    d["role"] = c["role"]
    d["status"] = c["status_s1b2"]
    d["uid_xor_cardno"] = d["uid_be"] ^ d["cardno"]
    d["uid_add_cardno"] = d["uid_be"] + d["cardno"]
    d["uid_mul_cardno"] = (d["uid_be"] * d["cardno"]) & 0xFFFFFFFFFFFFFFFF
    d["uid_cardno_pack"] = (d["uid_be"] << 32) | d["cardno"]
    d["cardno_uid_pack"] = (d["cardno"] << 32) | d["uid_be"]
    d["cardno_date_pack"] = (d["cardno"] << 24) | d["date_ymd16"]
    d["factory_xor_uid"] = d["factory_be"] ^ d["uid_be"]
    d["s1_xor_uid"] = d["s1_be"] ^ d["uid_be"]
    d["s4a_xor_uid"] = d["s4a_be"] ^ d["uid_be"]
    d["s1_xor_s4"] = d["s1_be"] ^ d["s4a_be"]
    d["cardno_shl16"] = c["cardno"] << 16
    d["hash_uid_hex"] = hash(c["uid"]) & 0xFFFFFFFFFFFFFFFF
    # simple checksum-style seeds (systems often seed with a byte sum/xor)
    d["sum_uid_bytes"] = sum(u)
    d["xor_uid_bytes"] = c["bcc"]
    d["sum_factory"] = sum(f)
    d["xor_factory"] = d["factory_be"] & 0xFF  # placeholder, fixed below
    xorv = 0
    for x in f:
        xorv ^= x
    d["xor_factory"] = xorv
    d["sum_s1"] = sum(s1)
    xorv = 0
    for x in s1:
        xorv ^= x
    d["xor_s1"] = xorv
    d["sum_cn_bytes"] = (c["cardno"] >> 16) + ((c["cardno"] >> 8) & 255) + (c["cardno"] & 255)
    d["cardno_add_date"] = c["cardno"] + d["date_ymd10"]
    d["cardno_mul_date"] = (c["cardno"] * d["date_ymd10"]) & 0xFFFFFFFFFFFFFFFF
    d["uid_add_s1"] = (d["uid_be"] + d["s1_be"]) & 0xFFFFFFFFFFFFFFFF
    d["uid_xor_s1"] = d["uid_be"] ^ d["s1_be"]
    d["sum_all_bytes"] = sum(u) + sum(f) + sum(s1) + sum(s4) + sum(bytes([(c["cardno"] >> 16) & 255, (c["cardno"] >> 8) & 255, c["cardno"] & 255])) + sum(bytes(c["open_date"]))
    return d

STR_SEEDS = lambda c: {
    "uid_hex": c["uid"],
    "uid_hex_lower": c["uid"].lower(),
    "cardno_str": str(c["cardno"]),
    "file": c["file"],
}

def cards():
    return load()

if __name__ == "__main__":
    cs = cards()
    for c in cs:
        print(c["file"], hx(bytes(c["s8a_bytes"])), hex(c["cardno"]), c["uid"])
