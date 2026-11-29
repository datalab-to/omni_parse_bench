"""Vendored from the red team (markfuzz/law.py): a brute-force model of Mark law v1.5m-C on single-letter word sequences (unit cost per word ins/del/sub).
Tokens: words 'a'..'d', marks '[1]','[2]'. law_cost(gold, out) -> min k at which the claim passes, or None."""
import functools, itertools
def is_mark(t): return t.startswith('[')
def strip(ts):
    words, gaps = [], []          # gaps: list of (gap_index, mark) ; gap i = before words[i]
    for t in ts:
        if is_mark(t): gaps.append((len(words), t))
        else: words.append(t)
    return words, gaps
def alignments(g, o, ins=None):
    """All minimum-cost monotone alignments; each is a dict gold_index->out_index (deleted golds absent).
    ins: per-output-word insertion cost (default 1)."""
    n, m = len(g), len(o)
    ins = ins or (1,) * m
    @functools.lru_cache(None)
    def D(i, j):
        if i == n: return sum(ins[j:])
        if j == m: return n - i
        return min(D(i+1, j+1) + (g[i] != o[j]), D(i+1, j) + 1, D(i, j+1) + ins[j])
    out = []
    def walk(i, j, acc):
        if i == n and j == m: out.append(dict(acc)); return
        if i < n and j < m and D(i, j) == D(i+1, j+1) + (g[i] != o[j]): walk(i+1, j+1, acc + [(i, j)])
        if i < n and D(i, j) == D(i+1, j) + 1: walk(i+1, j, acc)
        if j < m and D(i, j) == D(i, j+1) + ins[j]: walk(i, j+1, acc)
    walk(0, 0, [])
    return D(0, 0), out
def pairings(gm, om):
    """Order-preserving injective pairings of gold marks to output marks with equal label."""
    res = []
    def rec(gi, oi, acc):
        if gi == len(gm): res.append(list(acc)); return
        for k in range(oi, len(om)):
            if om[k][1] == gm[gi][1]: rec(gi+1, k+1, acc + [k])
    rec(0, 0, []); return res
def ok_alignment(al, Sg, Sog, gm, om, pair):
    for (gap, lab), k in zip(gm, pair):
        j = om[k][0]
        L, R = gap - 1, gap               # gold neighbour indices
        if L >= 0:
            if L not in al: return False
            lo = al[L] + 1                # output gap must be after L's image
        else: lo = 0
        if R < len(Sg):
            if R not in al: return False
            hi = al[R]                    # output gap must be at or before R's image
        else: hi = len(Sog)
        if not (lo <= j <= hi): return False
    return True
def ins_costs(W, model):
    if model == 'word': return None
    c = []
    idx = [i for i, t in enumerate(W) if not is_mark(t)]
    for i in idx:
        touch = (i > 0 and is_mark(W[i-1])) or (i + 1 < len(W) and is_mark(W[i+1]))
        c.append(1 if touch else 2)
    return tuple(c)
def law_cost(gold, out, model="chain"):
    Sg, gm = strip(gold)
    best = None
    for a in range(len(out)):
        for b in range(a + 1, len(out) + 1):
            W = out[a:b]
            So, om = strip(W)
            if not gm and not any(not is_mark(t) for t in W): continue
            c, als = alignments(tuple(Sg), tuple(So), ins_costs(W, model))
            if best is not None and c >= best: continue
            prs = pairings(gm, om)
            if not prs: continue
            if any(ok_alignment(al, Sg, So, gm, om, p) for al in als for p in prs):
                best = c
    return best
