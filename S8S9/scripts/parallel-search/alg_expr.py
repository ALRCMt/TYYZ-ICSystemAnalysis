"""Family 2: bottom-up expression synthesis over S8A bytes.

Node value representation = that expression's value on each of the 6 cards,
i.e. a 6-byte vector.  Leaves = card-field bytes + constants.  Unary ops
{ROL1..ROL7, SWAPNIB, NOT}, binary ops {XOR, ADD mod 256, SUB mod 256}.

Search is complete for every expression with <=3 operator nodes:
  * 1-2 nodes directly;
  * 3 nodes = unary(<=2-node node), binop(<=2-node, leaf), binop(leaf, <=2-node);
  * the small-constant run additionally covers 4-node binop(<=2-node, <=2-node).
Membership is tested with inverse-op lookups: for a candidate second operand b
and target vector t, solve a op b = t and test a against the node dictionary.
This is exact and turns 10^7 tree evaluations into ~10^5-10^6 dict lookups.

Usage: python alg_expr.py small|full|internal
"""
import sys
import time
from alg_common import load

data, pools, tgt = load()
N = len(tgt[0])
# target vectors: TB[j] = values of s8a byte j over the 6 cards
TB = [tuple(tgt[i][j] for i in range(N)) for j in range(6)]


def rotl(x, k):
    return ((x << k) | (x >> (8 - k))) & 0xFF


UN = [(f'ROL{k}', (lambda kk: (lambda x: rotl(x, kk)))(k)) for k in range(1, 8)]
UN += [('SWN', lambda x: ((x << 4) | (x >> 4)) & 0xFF), ('NOT', lambda x: x ^ 0xFF)]
UN_INV = [(f'ROL{k}', (lambda kk: (lambda x: rotl(x, 8 - kk)))(k)) for k in range(1, 8)]
UN_INV += [('SWN', lambda x: ((x << 4) | (x >> 4)) & 0xFF), ('NOT', lambda x: x ^ 0xFF)]

OPS = [('^', 'xor'), ('+', 'add'), ('-', 'sub')]


def leaves():
    out = []
    for name, per in pools:
        for pos in range(len(per[0])):
            out.append((f'{name}[{pos}]', tuple(per[i][pos] for i in range(N))))
    return out


LEAVES = leaves()


def build_A1(consts, extra=()):
    A1 = {}
    for name, vals in list(extra) + LEAVES:
        A1.setdefault(bytes(vals), name)
    for c in consts:
        A1.setdefault(bytes([c] * N), f'0x{c:02X}')
    return A1


def build_A2(A1):
    A2 = dict(A1)
    for ka, ea in A1.items():
        for nm, fn in UN:
            A2.setdefault(bytes(fn(v) for v in ka), f'{nm}({ea})')
    items = list(A1.items())
    for ka, ea in items:
        for kb, eb in items:
            A2.setdefault(bytes(x ^ y for x, y in zip(ka, kb)), f'({ea}^{eb})')
            A2.setdefault(bytes((x + y) & 0xFF for x, y in zip(ka, kb)), f'({ea}+{eb})')
            A2.setdefault(bytes((x - y) & 0xFF for x, y in zip(ka, kb)), f'({ea}-{eb})')
    return A2


def inv_second(bv, tv, op):
    """a such that a op b == t."""
    if op == 'xor':
        return bytes(x ^ y for x, y in zip(tv, bv))
    if op == 'add':
        return bytes((x - y) & 0xFF for x, y in zip(tv, bv))
    return bytes((x + y) & 0xFF for x, y in zip(tv, bv))  # sub


def search(A1, A2, targets, allow_4node=True):
    hits = []
    for j, t in targets:
        tk = bytes(t)
        if tk in A1:
            hits.append((j, A1[tk], '1'))
        elif tk in A2:
            hits.append((j, A2[tk], '2'))
        for nm, inv in UN_INV:
            kk = bytes(inv(v) for v in t)
            if kk in A2:
                hits.append((j, f'{nm}({A2[kk]})', '3'))
    for kb, eb in A1.items():                       # binop(A2, leaf)
        for j, t in targets:
            for opstr, op in OPS:
                need = inv_second(kb, t, op)
                if need in A2:
                    hits.append((j, f'({A2[need]}{opstr}{eb})', '3'))
    for kb, eb in A2.items():                       # binop(leaf, A2) / binop(A2, A2)
        for j, t in targets:
            for opstr, op in OPS:
                need = inv_second(kb, t, op)
                if need in A1:
                    hits.append((j, f'({A1[need]}{opstr}{eb})', '3'))
                elif allow_4node and need in A2:
                    hits.append((j, f'({A2[need]}{opstr}{eb})', '4'))
    return hits


def run(consts, label, allow_4node=True, extra=(), targets=None):
    t0 = time.time()
    targets = targets if targets is not None else list(enumerate(TB))
    A1 = build_A1(consts, extra)
    A2 = build_A2(A1)
    hits = search(A1, A2, targets, allow_4node)
    print(f'--- {label}: |A1|={len(A1)} |A2|={len(A2)} 4node={allow_4node} '
          f'({time.time()-t0:.1f}s)')
    if not hits:
        print('    no expression fits all 6 samples')
    for j, e, ncnt in hits:
        print(f'    HIT s8a[{j}] ({ncnt} ops): {e}')
    return hits


def internal():
    # relations among the six S8A bytes themselves; target byte excluded from leaves
    hits = []
    for j in range(6):
        extra = [(f's8a[{k}]', tuple(tgt[i][k] for i in range(N))) for k in range(6) if k != j]
        hits += run([0x00, 0xFF, 0x5A, 0x69], f'internal s8a[{j}]', True, extra, [(j, TB[j])])
    return hits


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'small'
    if mode == 'small':
        run([0x00, 0xFF, 0x5A, 0x69, 0x20, 0x04, 0x81], 'small-const set (7)')
    elif mode == 'full':
        run(list(range(256)), 'all-256-constant leaves (<=3 ops)', False)
    elif mode == 'internal':
        internal()
