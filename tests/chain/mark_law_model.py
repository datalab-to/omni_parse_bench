"""Mark law (rules B/C, M, S/S1; exact cell pricing; a space matches any space at 0), brute-force
model.
Tokens: words (strings of EGCs, here ASCII letters) and marks '[n]'. Sequences are joined with single spaces.
Cells: each EGC, each space, each Mark. Marks are stripped for alignment; a space keeps a 'free' flag if
either neighbor in its own UNSTRIPPED string is a Mark (free to insert/delete), else ins/del costs 1. EGC
ins/del 1, EGC sub 1 (0 if equal); space<->EGC substitution not allowed. (b)/(c) checked on min-cost
alignments; a wholly deleted gold word pays one blank: a gold Mark's base is the word before it, and its
paired output Mark is on the word the base's last cell is aligned to (match or sub): the cost is that of the
cheapest alignment that holds every gold Mark (law `marks_compared`).
law_cost(gold_tokens, out_tokens) -> min over windows (token boundaries) of C(W), or None."""

import functools

COLLAPSE = [False]  # blank-run collapse, OFF by default: True turns S1 rows 2 -> 3


def is_mark(t):
    return t.startswith("[")


def cells(ts):
    """-> list of (char, free) for stripped cells, and marks [(stripped_pos, label)]"""
    raw = []
    for i, t in enumerate(ts):
        if i:
            raw.append(" ")
        raw.append(t) if is_mark(t) else raw.extend(t)
    out, marks = [], []
    for i, c in enumerate(raw):
        if is_mark(c):
            marks.append((len(out), c))
            continue
        free = c == " " and ((i > 0 and is_mark(raw[i - 1])) or (i + 1 < len(raw) and is_mark(raw[i + 1])))
        # the blank run a stripped Mark leaves is one blank
        if COLLAPSE[0] and c == " " and out and out[-1][0] == " ":
            out[-1] = (" ", out[-1][1] or free)
            continue
        out.append((c, free))
    return out, marks


def pairings(gm, om):
    res = []

    def rec(gi, oi, acc):
        if gi == len(gm):
            res.append(list(acc))
            return
        for k in range(oi, len(om)):
            if om[k][1] == gm[gi][1]:
                rec(gi + 1, k + 1, acc + [k])

    rec(0, 0, [])
    return res


INF = float("inf")
# (the property test sets False = SP; law.py defaults to False) SP (1.10.0): a missing gold space
# costs 1, as an inserted one does; Mark-adjacent spaces stay free (flag)
GOLD_SPACE_DEL_FREE = [True]


def gdc(c):
    return 0 if (c[0] == " " and GOLD_SPACE_DEL_FREE[0]) else dc(c)


def dc(c):
    return 0 if c[1] else 1


def sc(a, b):
    if (a[0] == " ") != (b[0] == " "):
        return INF
    return 0 if a[0] == b[0] else 1


def C_and_check(G, gm, OC, om):
    """Checked on min-cost alignments (pass iff some min-cost alignment is Mark-valid). Deletion
    price: a wholly deleted gold word pays exactly one blank (cost 1 even for the free blank beside a Mark);
    A Mark-adjacent blank is free only when no gold word is deleted next to it (a deleted free blank on
    either side of a wholly deleted word costs 1)."""
    n, m = len(G), len(OC)
    sp = lambda i: G[i][0] == " "
    wstart = lambda i: not sp(i) and (i == 0 or sp(i - 1))
    wend = lambda i: not sp(i) and (i == n - 1 or sp(i + 1))

    def solve(allow):
        @functools.lru_cache(None)
        def V(i, j, pd, cur, credit, prevdel=False):
            # pd: charge (0/1) of a deleted blank right before the current word, or None; cur: current word
            # all deleted so far;
            # credit: the previous word was wholly deleted with no blank yet, so the next deleted blank is its
            # paid blank (cost 0 now)
            if i == n and j == m:
                return 0
            r = INF
            if j < m:
                r = min(r, dc(OC[j]) + V(i, j + 1, pd, cur, credit, prevdel))
            if i < n:
                if sp(i):
                    # match/sub a blank
                    if j < m and (i not in allow or allow[i](j)):
                        r = min(
                            r,
                            sc(G[i], OC[j]) + V(i + 1, j + 1, None, True, False),
                        )
                    if i not in allow:  # delete a blank
                        # a free blank, priced 1 later if the next word is wholly deleted (via pd)
                        # free only when no gold word is deleted next to it
                        c = 0 if credit else (1 if prevdel else gdc(G[i]))
                        r = min(r, c + V(i + 1, j, None if credit else c, True, False))
                else:
                    st = wstart(i)
                    cu = True if st else cur
                    p0 = pd if st else pd

                    def after(i2, j2, alldel, base):
                        if wend(i):
                            if alldel:  # the word pays one blank
                                if p0:  # (a free blank before the word is no charge: the word pays its one)
                                    return base + (1 - p0) + V(i2, j2, None, True, False, True)
                                return base + 1 + V(i2, j2, None, True, True, True)
                            return base + V(i2, j2, None, True, False)
                        return base + V(i2, j2, p0, alldel, False)

                    if j < m and (i not in allow or allow[i](j)):
                        r = min(
                            r,
                            after(i + 1, j + 1, False, sc(G[i], OC[j])),
                        )
                    if i not in allow:
                        r = min(r, after(i + 1, j, cu, dc(G[i])))
                    # an adjacent swap of two letters of one word (OSA): the page's two letters may have free
                    # blanks between them (an optional run is skipped), one edit, neither edited again
                    if j < m and i + 1 < n and not wend(i) and OC[j][0] != " ":
                        j2 = j + 1
                        while j2 < m and OC[j2][0] == " " and OC[j2][1]:
                            j2 += 1
                        if (
                            j2 < m
                            and OC[j2][0] != " "
                            and G[i][0] == OC[j2][0]
                            and G[i + 1][0] == OC[j][0]
                            and G[i][0] != G[i + 1][0]
                            and (i not in allow or allow[i](j2))
                            and (i + 1 not in allow or allow[i + 1](j))
                        ):
                            nxt = (
                                V(i + 2, j2 + 1, None, True, False)
                                if wend(i + 1)
                                else V(i + 2, j2 + 1, p0, False, False)
                            )
                            r = min(r, 1 + nxt)
            return r

        return V(0, 0, None, True, False)

    best = solve({})
    if best == INF:
        return None, False

    def nb(pos):
        L = pos - 1
        while L >= 0 and G[L][0] == " ":
            L -= 1
        R = pos
        while R < n and G[R][0] == " ":
            R += 1
        return L, R

    held = None
    for pr in pairings(gm, om):
        allow = {}
        for (gp, _), k in zip(gm, pr, strict=True):
            j = om[k][0]
            L, _ = nb(gp)
            p = j - 1  # the word before the output Mark is its base
            while p >= 0 and OC[p][0] == " ":
                p -= 1
            ws = p
            while ws > 0 and OC[ws - 1][0] != " ":
                ws -= 1
            if (L < 0) != (p < 0):
                allow = None  # a Mark with a base is not held by one without, nor the converse
                break
            # the gold Mark's base word is aligned to the output Mark's base word: its last cell goes to a
            # cell of it
            for row, f in ((L, lambda x, ws=ws, j=j: ws <= x < j),):
                if 0 <= row < n:
                    prev = allow.get(row)
                    allow[row] = f if prev is None else (lambda x, p=prev, f=f: p(x) and f(x))
        if allow is not None:
            c = solve(allow)
            if c != INF and (held is None or c < held):
                held = c
    return (held, held is not None)


def law_cost(gold, out, model=None):
    if isinstance(gold, str):
        gold = gold.split()
    if isinstance(out, str):
        out = out.split()
    G, gm = cells(gold)
    best = None
    for a in range(len(out)):
        for b in range(a + 1, len(out) + 1):
            W = out[a:b]
            if all(is_mark(t) for t in W):
                continue  # a window with no word is no window (the window filters)
            OW, om = cells(W)
            if len(om) < len(gm):
                continue
            c, ok = C_and_check(tuple(G), tuple(gm), tuple(OW), tuple(om))
            if ok and (best is None or c < best):
                best = c
    return best


if __name__ == "__main__":
    for g, o, exp in [
        ("[2] c b [3] c", "[2] c b b b [3] c", 2),
        ("b a d [2] [3] a a a d", "b a d b [2] [3] d a a a d", 2),
        ("a [1] b", "a x [1] y b", 2),
        ("a b [1] c d", "a b c [1] d", None),
        ("a [1] b", "a [1] b", 0),
        ("cat [1] dog", "dog [1] cat", 6),
        ("a b [1]", "a [1] b", None),
    ]:
        print(repr(g), "~", repr(o), "->", law_cost(g, o), "expect", exp)
