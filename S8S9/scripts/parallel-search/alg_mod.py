"""Family 3: 48-bit modular / bit-permutation models for S8A.

Candidates x = 6-byte windows over the concatenation of all card fields
(in two orders).  Model families with <=2 free parameters are fitted on the
first samples and verified on all 6.
"""
import itertools
from alg_common import load

data, pools, tgt = load()
N = len(data)
Y = [int.from_bytes(t, 'big') for t in tgt]
MASK = (1 << 48) - 1
HITS = []
COUNT = {}


def hit(fam, expr):
    HITS.append((fam, expr))
    print(f'[HIT] {fam}: S8A = {expr}')


def rotl48(x, k):
    k %= 48
    return ((x << k) | (x >> (48 - k))) & MASK if k else x


def bitrev48(x):
    r = 0
    for _ in range(48):
        r = (r << 1) | (x & 1)
        x >>= 1
    return r


def nibswap48(x):
    out = 0
    for i in range(12):
        b = (x >> (4 * i)) & 0xFF
        out |= ((b << 4) | (b >> 4)) & 0xFF << (4 * i)
    return out & MASK


def build_candidates():
    """per-sample 6-byte windows over ordered concatenation of fields."""
    lens = [len(p[1][0]) for p in pools]
    cat = [b''.join(p[1][i] for p in pools) for i in range(N)]
    cands = []
    L = len(cat[0])
    for off in range(0, L - 5):
        cands.append((f'win[{off}:{off+6}]', [c[off:off + 6] for c in cat]))
        cands.append((f'win[{off}:{off+6}]rev', [c[off:off + 6][::-1] for c in cat]))
    # also 6-byte windows of a reversed concat order
    cat2 = [b''.join(p[1][i] for p in reversed(pools)) for i in range(N)]
    for off in range(0, L - 5):
        cands.append((f'win2[{off}:{off+6}]', [c[off:off + 6] for c in cat2]))
    return cands


def fit_const(name, xs, trans, mode):
    """y = trans(x) <mode> c ; c fitted on sample0, verified on all."""
    r = [trans(x) for x in xs]
    if mode == 'xor':
        c = r[0] ^ Y[0]
        f = lambda v, c=c: v ^ c
    elif mode == 'add':
        c = (Y[0] - r[0]) & MASK
        f = lambda v, c=c: (v + c) & MASK
    elif mode == 'sub':
        c = (r[0] - Y[0]) & MASK
        f = lambda v, c=c: (v - c) & MASK
    else:
        raise ValueError
    COUNT['48bit model fits'] = COUNT.get('48bit model fits', 0) + 1
    if all(f(r[i]) == Y[i] for i in range(N)):
        hit(name, f'{mode}({trans.__name__}(x), {c:#014x})')
        return True
    return False


def t48():
    cands = build_candidates()
    for nm, vecs in cands:
        xs = [int.from_bytes(v, 'big') for v in vecs]
        locals()[f't_{nm}'] = None
        # raw transforms
        for mode in ('xor', 'add', 'sub'):
            fit_const(f'{nm} raw', xs, lambda x: x, mode)
            fit_const(f'{nm} NOT', xs, lambda x: (~x) & MASK, mode)
            fit_const(f'{nm} bitrev', xs, bitrev48, mode)
            fit_const(f'{nm} byteswap', xs, lambda x: int.from_bytes(x.to_bytes(6, 'big')[::-1], 'big'), mode)
            fit_const(f'{nm} nibswap', xs, nibswap48, mode)
            fit_const(f'{nm} x^2', xs, lambda x: (x * x) & MASK, mode)
            fit_const(f'{nm} x^3', xs, lambda x: (x * x * x) & MASK, mode)
            for k in range(1, 48):
                fit_const(f'{nm} ROL{k}', xs, lambda x, k=k: rotl48(x, k), mode)
                fit_const(f'{nm} shxor{k}', xs, lambda x, k=k: x ^ (x >> k), mode)
        # exact byte permutation (no constant)
        for perm in itertools.permutations(range(6)):
            COUNT['48bit byte-perm'] = COUNT.get('48bit byte-perm', 0) + 1
            ok = True
            for i in range(N):
                b = vecs[i]
                if bytes(b[p] for p in perm) != tgt[i]:
                    ok = False
                    break
            if ok:
                hit(f'{nm} byteperm', str(perm))


if __name__ == '__main__':
    t48()
    print('\n===== SUMMARY alg_mod =====')
    for k, v in COUNT.items():
        print(f'  {k}: {v}')
    print(f'  HITS: {len(HITS)}', HITS)
