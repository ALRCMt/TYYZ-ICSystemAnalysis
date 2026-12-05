"""Shared loader for S8A algebraic search.

Pools are per-sample byte strings; leaf values are per-sample ints.
"""
import json

DATA_PATH = r'C:\工作面\s89\dataset.json'


def be(n, l):
    return bytes((n >> (8 * (l - 1 - i))) & 0xFF for i in range(l))


def load(include_meta=True):
    data = json.load(open(DATA_PATH, encoding='utf-8'))
    n = len(data)
    pools = []  # (name, [bytes per sample])
    pools.append(('uid', [bytes(s['uid_bytes']) for s in data]))
    pools.append(('cno', [be(s['cardno'], 3) for s in data]))
    pools.append(('dat', [bytes(s['open_date']) for s in data]))
    pools.append(('rol', [bytes([s['role']]) for s in data]))
    pools.append(('fac', [bytes(s['factory_bytes']) for s in data]))
    pools.append(('s1', [bytes(s['s1_bytes']) for s in data]))
    pools.append(('s4a', [bytes(s['s4a_bytes']) for s in data]))
    pools.append(('s4b', [bytes(s['s4b_bytes']) for s in data]))
    if include_meta:
        pools.append(('bcc', [bytes([s['bcc']]) for s in data]))
        pools.append(('sta', [bytes([s['status_s1b2']]) for s in data]))
    tgt = [bytes(s['s8a_bytes']) for s in data]
    return data, pools, tgt


def leaves_from_pools(pools, n):
    """leaf = (name, values tuple over samples), one per byte position."""
    out = []
    for name, per in pools:
        for pos in range(len(per[0])):
            out.append((f'{name}[{pos}]', tuple(per[i][pos] for i in range(n))))
    return out


if __name__ == '__main__':
    data, pools, tgt = load()
    print('samples', len(data))
    for name, per in pools:
        print(name, len(per[0]), [b.hex().upper() for b in per])
    print('s8a', [t.hex().upper() for t in tgt])
