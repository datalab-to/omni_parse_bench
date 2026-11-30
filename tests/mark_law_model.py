"""Mark law v1.5m-B/C + v1.5n-M + v1.5n-S/S1 (exact cell pricing; a space matches any space at 0), brute-force model.
Tokens: words (strings of EGCs, here ASCII letters) and marks '[n]'. Sequences are joined with single spaces.
Cells: each EGC, each space, each Mark. Marks are stripped for alignment; a space keeps a 'free' flag if either
neighbour in its own UNSTRIPPED string is a Mark (free to insert/delete), else ins/del costs 1. EGC ins/del 1,
EGC sub 1 (0 if equal); space<->EGC substitution not allowed. (b)/(c) checked on ONE min-cost alignment (v1.5n-M):
each gold Mark's nearest non-space neighbours (or scope edge) are aligned by match/sub and bracket its paired output Mark.
law_cost(gold_tokens, out_tokens) -> min over windows (token boundaries) of C(W), or None."""
import functools
def is_mark(t): return t.startswith('[')
def cells(ts):
    """-> list of (char, free) for stripped cells, and marks [(stripped_pos, label)]"""
    raw = []
    for i, t in enumerate(ts):
        if i: raw.append(' ')
        raw.append(t) if is_mark(t) else raw.extend(t)
    out, marks = [], []
    for i, c in enumerate(raw):
        if is_mark(c): marks.append((len(out), c)); continue
        free = c == ' ' and ((i > 0 and is_mark(raw[i-1])) or (i + 1 < len(raw) and is_mark(raw[i+1])))
        out.append((c, free))
    return out, marks
def pairings(gm, om):
    res = []
    def rec(gi, oi, acc):
        if gi == len(gm): res.append(list(acc)); return
        for k in range(oi, len(om)):
            if om[k][1] == gm[gi][1]: rec(gi + 1, k + 1, acc + [k])
    rec(0, 0, []); return res
INF = float('inf')
GOLD_SPACE_DEL_FREE = [True]   # Cased/Words: deleting a gold space is free (spec cost model, lead 00:42)
def gdc(c): return 0 if (c[0] == " " and GOLD_SPACE_DEL_FREE[0]) else dc(c)
def dc(c): return 0 if c[1] else 1
def sc(a, b):
    if (a[0] == ' ') != (b[0] == ' '): return INF
    return 0 if a[0] == b[0] else 1
def bits(c):
    """SP (1117 02:30): in a run of deleted gold cells, bit 1 = a letter, bit 4 = a charged blank."""
    if GOLD_SPACE_DEL_FREE[0]: return 0
    return 1 if c[0] != ' ' else (0 if c[1] else 4)
def price(fl):
    """A deleted gold word always pays one blank: a run with a letter and no charged blank pays one more."""
    return 1 if (fl & 1 and not fl & 4) else 0
def C_and_check(G, gm, O, om):
    n, m = len(G), len(O)
    @functools.lru_cache(None)
    def B(i, j, fl):   # min cost from (i,j) to end, fl = the bits of the run of deleted gold cells just before
        if i == n and j == m: return price(fl)
        r = INF
        if i < n and j < m: r = min(r, sc(G[i], O[j]) + price(fl) + B(i + 1, j + 1, 0))
        if i < n: r = min(r, gdc(G[i]) + B(i + 1, j, fl | bits(G[i])))
        if j < m: r = min(r, dc(O[j]) + B(i, j + 1, fl))
        return r
    best = B(0, 0, 0)
    if best == INF: return None, False
    def nb(pos):
        L = pos - 1
        while L >= 0 and G[L][0] == ' ': L -= 1
        R = pos
        while R < n and G[R][0] == ' ': R += 1
        return L, R
    ok = False
    for pr in pairings(gm, om):
        allow = {}   # gold row -> predicate on out column for its diagonal step; row must be diagonal
        good = True
        for (gp, _), k in zip(gm, pr):
            j = om[k][0]; L, R = nb(gp)
            for row, f in ((L, lambda x, j=j: x < j), (R, lambda x, j=j: x >= j)):
                if 0 <= row < n:
                    prev = allow.get(row)
                    allow[row] = f if prev is None else (lambda x, p=prev, f=f: p(x) and f(x))
        @functools.lru_cache(None)
        def reach(i, j, fl, acc):   # can we reach the end along optimal edges with constraints, acc = cost so far
            if i == n and j == m: return acc + price(fl) == best
            if i < n and j < m:
                c = sc(G[i], O[j]) + price(fl)
                if acc + c + B(i + 1, j + 1, 0) == best and (i not in allow or allow[i](j)) and reach(i + 1, j + 1, 0, acc + c): return True
            if i < n and i not in allow:
                c = gdc(G[i])
                if acc + c + B(i + 1, j, fl | bits(G[i])) == best and reach(i + 1, j, fl | bits(G[i]), acc + c): return True
            if j < m:
                c = dc(O[j])
                if acc + c + B(i, j + 1, fl) == best and reach(i, j + 1, fl, acc + c): return True
            return False
        if reach(0, 0, 0, 0): ok = True; break
    return best, ok
def law_cost(gold, out, model=None):
    if isinstance(gold, str): gold = gold.split()
    if isinstance(out, str): out = out.split()
    G, gm = cells(gold); best = None
    for a in range(len(out)):
        for b in range(a + 1, len(out) + 1):
            W = out[a:b]
            if not gm and all(is_mark(t) for t in W): continue
            O, om = cells(W)
            if len(om) < len(gm): continue
            c, ok = C_and_check(tuple(G), tuple(gm), tuple(O), tuple(om))
            if ok and (best is None or c < best): best = c
    return best
if __name__ == '__main__':
    for g, o, exp in [('[2] c b [3] c', '[2] c b b b [3] c', 2), ('b a d [2] [3] a a a d', 'b a d b [2] [3] d a a a d', 2),
                      ('a [1] b', 'a x [1] y b', 2), ('a b [1] c d', 'a b c [1] d', None), ('a [1] b', 'a [1] b', 0),
                      ('cat [1] dog', 'dog [1] cat', 6), ('a b [1]', 'a [1] b', None)]:
        print(repr(g), '~', repr(o), '->', law_cost(g, o), 'expect', exp)
