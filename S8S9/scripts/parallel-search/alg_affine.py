"""Family 1: GF(2)/GF(2^8) linear-affine & low-parameter per-byte models for S8A.

All models are fully determined by <=3 free parameters and are fit on the first
few samples, then verified on all 6.  Search spaces are counted and reported.
"""
import itertools
import math
import operator
import functools
from alg_common import load, leaves_from_pools

data, pools, tgt = load()
N = len(data)
TG = [tuple(t) for t in tgt]
LEAVES = leaves_from_pools(pools, N)
HITS = []
COUNT = {}


def hit(fam, j, expr):
    HITS.append((fam, j, expr))
    print(f'[HIT] {fam}: s8a[{j}] = {expr}')


def rotl(x, k):
    return ((x << k) | (x >> (8 - k))) & 0xFF


def swapn(x):
    return ((x << 4) | (x >> 4)) & 0xFF


# ---------------------------------------------------------------- T1 functional determinacy
def t1():
    cnt = 0
    for name, vals in LEAVES:
        for j in range(6):
            seen = {}
            for i in range(N):
                v = vals[i]
                if v in seen:
                    if seen[v] != TG[i][j]:
                        cnt += 1
                        break
                else:
                    seen[v] = TG[i][j]
    COUNT['T1 pairs ruled out by functional collision'] = cnt


# ---------------------------------------------------------------- T2 mod-256 affine
def t2():
    cnt = 0
    for name, vals in LEAVES:
        for j in range(6):
            for a in range(256):
                b = (TG[0][j] - a * vals[0]) & 0xFF
                cnt += 1
                if all(((a * vals[i] + b) & 0xFF) == TG[i][j] for i in range(1, N)):
                    hit('affine_mod256', j, f'(({a}*{name}+{b})&0xFF)')
    COUNT['T2 y=(a*x+b) mod 256 models'] = cnt


# ---------------------------------------------------------------- T3 GF(2^8) scalar affine
POLYS = [0x11B, 0x11D, 0x12B, 0x163, 0x187, 0x18D, 0x1F5, 0x1CF]


def gmul(a, b, p):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= (p & 0xFF)
        b >>= 1
    return r


def gpow(a, e, p):
    r = 1
    while e:
        if e & 1:
            r = gmul(r, a, p)
        a = gmul(a, a, p)
        e >>= 1
    return r


def ginv(a, p):
    return gpow(a, 254, p) if a else 0


def t3():
    cnt = 0
    for p in POLYS:
        for name, vals in LEAVES:
            for j in range(6):
                for i1, i2 in itertools.combinations(range(N), 2):
                    dx = vals[i1] ^ vals[i2]
                    if dx == 0:
                        continue
                    a = gmul(TG[i1][j] ^ TG[i2][j], ginv(dx, p), p)
                    b = TG[i1][j] ^ gmul(a, vals[i1], p)
                    cnt += 1
                    if all((gmul(a, vals[i], p) ^ b) == TG[i][j] for i in range(N)):
                        hit('GF256_affine', j, f'gmul({a:#04x},{name},{p:#06x})^{b:#04x}')
    COUNT['T3 GF(2^8) y=a*x^b models'] = cnt


# ---------------------------------------------------------------- T4 rotate/nibble + const
def t4():
    cnt = 0
    for name, vals in LEAVES:
        for j in range(6):
            for k in range(1, 8):
                r = [rotl(v, k) for v in vals]
                for mode in ('xor', 'add', 'sub'):
                    if mode == 'xor':
                        c = r[0] ^ TG[0][j]
                        f = lambda x, c=c: x ^ c
                    elif mode == 'add':
                        c = (TG[0][j] - r[0]) & 0xFF
                        f = lambda x, c=c: (x + c) & 0xFF
                    else:
                        c = (r[0] - TG[0][j]) & 0xFF
                        f = lambda x, c=c: (x - c) & 0xFF
                    cnt += 1
                    if all(f(r[i]) == TG[i][j] for i in range(N)):
                        hit('rotl_const', j, f'{mode}(ROL{k}({name}),{c:#04x})')
            for nm, fn in (('SWN', swapn), ('NOT', lambda x: x ^ 0xFF)):
                r = [fn(v) for v in vals]
                for mode in ('xor', 'add'):
                    if mode == 'xor':
                        c = r[0] ^ TG[0][j]
                        f = lambda x, c=c: x ^ c
                    else:
                        c = (TG[0][j] - r[0]) & 0xFF
                        f = lambda x, c=c: (x + c) & 0xFF
                    cnt += 1
                    if all(f(r[i]) == TG[i][j] for i in range(N)):
                        hit('unary_const', j, f'{mode}({nm}({name}),{c:#04x})')
    COUNT['T4 rotl/swapnib/not + const models'] = cnt


# ---------------------------------------------------------------- T5 x^k mod 256
def t5():
    cnt = 0
    for name, vals in LEAVES:
        for j in range(6):
            for k in range(2, 9):
                r = [pow(v, k, 256) for v in vals]
                for mode in ('xor', 'add', 'sub'):
                    if mode == 'xor':
                        c = r[0] ^ TG[0][j]
                        f = lambda x, c=c: x ^ c
                    elif mode == 'add':
                        c = (TG[0][j] - r[0]) & 0xFF
                        f = lambda x, c=c: (x + c) & 0xFF
                    else:
                        c = (r[0] - TG[0][j]) & 0xFF
                        f = lambda x, c=c: (x - c) & 0xFF
                    cnt += 1
                    if all(f(r[i]) == TG[i][j] for i in range(N)):
                        hit('pow_const', j, f'{mode}({name}^{k} mod 256, {c:#04x})')
    COUNT['T5 x^k + const models'] = cnt


# ---------------------------------------------------------------- T6 quadratic mod 256
def solve_cong(d, e, mod=256):
    d &= 0xFF
    e &= 0xFF
    if d == 0:
        return list(range(mod)) if e == 0 else []
    g = math.gcd(d, mod)
    if e % g:
        return []
    m1 = mod // g
    if m1 == 1:
        return [0]
    inv = pow(d // g, -1, m1)
    b0 = ((e // g) * inv) % m1
    return [b0 + t * m1 for t in range(g)]


def t6():
    cnt = 0
    for name, vals in LEAVES:
        xs = list(vals)
        for j in range(6):
            for a in range(256):
                f = [(a * x * x) & 0xFF for x in xs]
                d1 = (xs[1] - xs[0]) & 0xFF
                e1 = (TG[1][j] - TG[0][j] - f[1] + f[0]) & 0xFF
                for b in solve_cong(d1, e1):
                    c = (TG[0][j] - f[0] - b * xs[0]) & 0xFF
                    cnt += 1
                    if all(((f[i] + b * xs[i] + c) & 0xFF) == TG[i][j] for i in range(1, N)):
                        hit('quad_mod256', j, f'({a}*{name}^2+{b}*{name}+{c})&0xFF')
    COUNT['T6 quadratic mod256 models'] = cnt


# ---------------------------------------------------------------- T7 internal relations among s8a bytes
def t7():
    T = [list(t) for t in TG]
    cnt = 0
    for j in range(6):
        others = [k for k in range(6) if k != j]
        for r in range(1, 5):
            for sub in itertools.combinations(others, r):
                rv = [functools.reduce(operator.xor, [T[i][k] for k in sub]) for i in range(N)]
                sv = [sum(T[i][k] for k in sub) & 0xFF for i in range(N)]
                for mode, base in (('xor', rv), ('add', sv)):
                    for constmode in ('c', '0'):
                        if constmode == '0':
                            c = 0
                        else:
                            c = (base[0] ^ TG[0][j]) if mode == 'xor' else ((TG[0][j] - base[0]) & 0xFF)
                        if mode == 'xor':
                            f = lambda x, c=c: x ^ c
                        else:
                            f = lambda x, c=c: (x + c) & 0xFF
                        cnt += 1
                        if all(f(base[i]) == T[i][j] for i in range(N)):
                            hit('s8a_internal', j, f'{mode}(subset{c if constmode=="c" else ""},{c:#04x})')
        # 2-byte affine among s8a bytes
        for k in others:
            for a in range(256):
                b = (T[0][j] - a * T[0][k]) & 0xFF
                cnt += 1
                if all(((a * T[i][k] + b) & 0xFF) == T[i][j] for i in range(1, N)):
                    hit('s8a_internal_affine', j, f'(({a}*s8a[{k}]+{b})&0xFF)')
    COUNT['T7 internal s8a byte-relation models'] = cnt


# ---------------------------------------------------------------- T9 bit-source scan
def t9():
    inbits = []
    for name, vals in LEAVES:
        for k in range(8):
            inbits.append((f'{name}[{k}]', tuple((v >> k) & 1 for v in vals)))
    best = []
    for ob in range(48):
        j, k = divmod(ob, 8)
        tv = tuple((TG[i][j] >> k) & 1 for i in range(N))
        nmatch = sum(1 for _, bv in inbits if bv == tv or tuple(1 - v for v in bv) == tv)
        best.append((ob, nmatch))
    COUNT['T9 input bits = %d; per output bit #single-bit sources' % len(inbits)] = None
    print('T9 single-bit-source candidates per output bit (min/max):',
          min(b for _, b in best), max(b for _, b in best))


# ---------------------------------------------------------------- T10 shared per-byte transform
def t10():
    cnt = 0
    for name, per in pools:
        L = len(per[0])
        if L < 6:
            continue
        for off in range(0, L - 5):
            src = [bytes(per[i][off:off + 6]) for i in range(N)]
            if len(set(src)) < N:
                continue
            for rev in (False, True):
                S = [s[::-1] if rev else s for s in src]
                x = [[S[i][j] for i in range(N)] for j in range(6)]
                # shared affine mod 256: y_j = a*x_j+b
                for a in range(256):
                    b = (TG[0][0] - a * x[0][0]) & 0xFF
                    cnt += 1
                    ok = all(((a * x[j][i] + b) & 0xFF) == TG[i][j] for i in range(N) for j in range(6))
                    if ok:
                        hit('shared_affine_mod256', -1, f'(({a}*{name}[{off}+j])+{b})&0xFF')
                # shared rotl+const: y_j = rotl(x_j,k)^c
                for k in range(1, 8):
                    r = [[rotl(x[j][i], k) for i in range(N)] for j in range(6)]
                    for mode in ('xor', 'add'):
                        if mode == 'xor':
                            c = r[0][0] ^ TG[0][0]
                            f = lambda v, c=c: v ^ c
                        else:
                            c = (TG[0][0] - r[0][0]) & 0xFF
                            f = lambda v, c=c: (v + c) & 0xFF
                        cnt += 1
                        if all(f(r[j][i]) == TG[i][j] for i in range(N) for j in range(6)):
                            hit('shared_rotl', -1, f'{mode}(ROL{k}({name}[{off}+j]),{c:#04x})')
    COUNT['T10 shared-transform models'] = cnt


if __name__ == '__main__':
    for fn in (t1, t2, t3, t4, t5, t6, t7, t9, t10):
        fn()
        print('  done', fn.__name__)
    print('\n===== SUMMARY alg_affine =====')
    for k, v in COUNT.items():
        print(f'  {k}: {v}')
    print(f'  HITS: {len(HITS)}')
    for h in HITS:
        print('  HIT', h)
