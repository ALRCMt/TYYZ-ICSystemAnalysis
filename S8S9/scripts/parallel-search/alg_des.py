"""Family 4 (bonus): block-cipher key diversification test.

CONTEXT says the remaining plausible direction is DES/3DES/AES/SM4
diversification with an *unknown mother key*.  But if the effective key is a
card-derived value we already know (S1A, S4A, S4B, factory bytes, UID), the
scheme is testable.  Exhaustively test:
  key   in {derivations of s1a/s4a/s4b/factory/uid}  (8B for DES, 16B for 3DES/AES)
  plain in {derivations of uid/cardno/date/factory/s4a/s1a/consts}
  out   = E_k(p) or D_k(p), take first 6 bytes == S8A ?
"""
import itertools
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from alg_common import load

data, pools, tgt = load()
N = len(data)


def be(n, l):
    return bytes((n >> (8 * (l - 1 - i))) & 0xFF for i in range(l))


def enc(algo, key, pt):
    try:
        c = Cipher(algo(key), modes.ECB())
        e = c.encryptor()
        return e.update(pt) + e.finalize()
    except Exception:
        return None


def dec(algo, key, ct):
    try:
        c = Cipher(algo(key), modes.ECB())
        d = c.decryptor()
        return d.update(ct) + d.finalize()
    except Exception:
        return None


def z8(b):
    return (b + b'\x00' * 8)[:8]


def build():
    keys = []   # (name, 8-byte key)
    pts = []    # (name, 8-byte plain)
    for i in range(N):
        s = data[i]
        uid = bytes(s['uid_bytes'])
        cno = be(s['cardno'], 3)
        dat = bytes(s['open_date'])
        role = bytes([s['role']])
        fac = bytes(s['factory_bytes'])
        s1 = bytes(s['s1_bytes'])
        s4a = bytes(s['s4a_bytes'])
        s4b = bytes(s['s4b_bytes'])
        sta = bytes([s['status_s1b2']])
        bcc = bytes([s['bcc']])
        K = {
            's1a+00': s1 + b'\x00\x00',
            's1a+s1a[:2]': s1 + s1[:2],
            's1a+s4a[:2]': s1 + s4a[:2],
            's1a+uid[:2]': s1 + uid[:2],
            's1a+FF': s1 + b'\xFF\xFF',
            's1a[::-1]+00': s1[::-1] + b'\x00\x00',
            's4a+00': s4a + b'\x00\x00',
            's4a+uid[:2]': s4a + uid[:2],
            's4b+00': s4b + b'\x00\x00',
            'uid+s1a[:4]': uid + s1[:4],
            'fac[:6]+00': fac[:6] + b'\x00\x00',
            'fac[2:8]': fac[2:8],
            's1a+rol4(s1a[:2])': s1 + bytes(((x << 4) | (x >> 4)) & 0xFF for x in s1[:2]),
        }
        P = {
            'uid+0000': uid + b'\x00' * 4,
            'uid+s1a[:4]': uid + s1[:4],
            'uid+FF': uid + b'\xFF' * 4,
            'cno+00000': cno + b'\x00' * 5,
            'cno+dat+ro': cno + dat + role + b'\x00',
            'cno+uid+ro': cno + uid + role,
            'uid+dat3+ro': uid + dat + role,
            'dat+ro+sta+bcc+uid': z8(dat + role + sta + bcc + uid),
            'fac[:8]': fac[:8],
            'fac[0:8][::-1]': fac[:8][::-1],
            's4a': s4a + b'\x00\x00',
            's1a+role': s1 + role + b'\x00',
            'zero': b'\x00' * 8,
            'FF': b'\xFF' * 8,
            'uid+sta+bcc': uid + sta + bcc + b'\x00\x00',
            'cno+dat+uid1': cno + dat + uid[:1] + b'\x00',
            's4a+s4b[:2]': s4a + s4b[:2],
            's1a+s4a[:2]': s1 + s4a[:2],
        }
        keys.append({k: z8(v) for k, v in K.items()})
        pts.append({k: z8(v) for k, v in P.items()})

    # cross-sample: keys and plaintexts must be *the same derivation*, consistency
    # is already implied by per-sample vectors in the dicts.
    return keys, pts


def main():
    keys, pts = build()
    kn = list(keys[0].keys())
    pn = list(pts[0].keys())
    tgt6 = [bytes(t) for t in tgt]
    count = 0
    hits = []
    # --- DES / 3DES with 8-byte keys (3DES: k1=k2=k3 degenerate == DES)
    for kname in kn:
        for pname in pn:
            for direction in ('E', 'D'):
                outs = []
                for i in range(N):
                    k = keys[i][kname]
                    p = pts[i][pname]
                    o = enc(algorithms.TripleDES, k * 3, p) if direction == 'E' \
                        else dec(algorithms.TripleDES, k * 3, p)
                    if o is None:
                        return
                    outs.append(o)
                count += 1
                for cut in ('first6',):
                    if all(outs[i][:6] == tgt6[i] for i in range(N)):
                        hits.append(('TripleDES8', kname, pname, direction, cut))
                        print('[HIT]', hits[-1])
    # --- 3DES with 16-byte keys from card data
    for kname in kn:
        for pname in pn:
            for direction in ('E', 'D'):
                outs = []
                ok = True
                for i in range(N):
                    s1 = bytes(data[i]['s1_bytes'])
                    s4a = bytes(data[i]['s4a_bytes'])
                    uid = bytes(data[i]['uid_bytes'])
                    fac = bytes(data[i]['factory_bytes'])
                    k16 = (s1 + s1)[:16]
                    if kname.startswith('s4a'):
                        k16 = (s4a + s4a)[:16]
                    elif kname.startswith('uid'):
                        k16 = (uid + s1 + s1[:4])[:16]
                    elif kname.startswith('fac'):
                        k16 = (fac + s1)[:16]
                    p = pts[i][pname]
                    o = enc(algorithms.TripleDES, k16, p) if direction == 'E' \
                        else dec(algorithms.TripleDES, k16, p)
                    if o is None:
                        ok = False
                        break
                    outs.append(o)
                if not ok:
                    continue
                count += 1
                if all(outs[i][:6] == tgt6[i] for i in range(N)):
                    hits.append(('3DES16', kname, pname, direction))
                    print('[HIT]', hits[-1])
    # --- AES-128 with 16-byte key, first 6 bytes of output
    for kname in kn:
        for pname in pn:
            for direction in ('E', 'D'):
                outs = []
                for i in range(N):
                    s1 = bytes(data[i]['s1_bytes'])
                    s4a = bytes(data[i]['s4a_bytes'])
                    uid = bytes(data[i]['uid_bytes'])
                    k8 = keys[i][kname]
                    k16 = (k8 + s1 + s1[:2])[:16]
                    p = (pts[i][pname] + pts[i][pname])[:16]
                    o = enc(algorithms.AES, k16, p) if direction == 'E' \
                        else dec(algorithms.AES, k16, p)
                    if o is None:
                        return
                    outs.append(o)
                count += 1
                if all(outs[i][:6] == tgt6[i] for i in range(N)):
                    hits.append(('AES', kname, pname, direction))
                    print('[HIT]', hits[-1])
    print(f'\nblock-cipher schemes tested: {count}')
    print(f'HITS: {len(hits)}')
    for h in hits:
        print('HIT', h)


if __name__ == '__main__':
    main()
