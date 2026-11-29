"""The fast Mark-law search (`chain._marks_fit`) gives the verdict of the full-table search it replaced, on every input.

`_ref_marks_fit` below is the previous implementation, kept verbatim as the reference (dense tables, no pruning)."""
from __future__ import annotations

import bisect
import random

import pytest

from omni_parse_bench import chain, switches

import mark_law_model as model
from test_mark_law_property import _cases


def _ref_marks_fit(gold: list[Token], out: list[Token], lo: int, hi: int, k: int, point: str, need: list[str]) -> bool:
    """Spec v1.5m-B/C, exactly: some window `W` of the page (the supplied one `lo..hi` or any window that holds it, within
    `k` edits of the gold) and a minimum-cost alignment of the stripped gold against the stripped `W` keep every gold
    Mark. A gold Mark at gap `p` of the gold (rows `0..n`) is kept when the alignment's horizontal run on row `p` (the
    page cells inserted between the cell before the gap and the cell after it, both aligned, never deleted) holds the
    gap of an output Mark of the same text; marks of one row take distinct output marks in order. The runs of two rows
    are disjoint and ordered, so rows pair independently: a lattice search over (row, column, run start), polynomial,
    with no cap on candidates."""
    keep = ("s", "b")
    g = [c for c in chain.cells(gold, point, gold=True) if c.kind not in keep]
    g_tok = [c.tok for c in g]
    rows: dict[int, list[str]] = {}
    for x, t in enumerate(gold):
        if t.cls == chain.MARK and t.text.startswith("["):
            rows.setdefault(sum(1 for y in g_tok if y < x), []).append(chain._mark_text(t))
    all_w = [c for c in chain.cells(out, point, gold=False) if c.kind not in keep]
    inner = [i for i, c in enumerate(all_w) if lo <= c.tok <= hi]
    if inner:
        group = all_w[inner[0]].group
        wc = [c for c in all_w if c.group == group]
        first = wc.index(all_w[inner[0]])
        end = first + len(inner)
    else:
        wc = all_w
        first = end = sum(1 for c in wc if c.tok < lo)
    m, n = len(wc), len(g)
    if not wc:
        return False
    ins = chain._insertion_costs(out, wc)
    glo, ghi = wc[0].tok, wc[-1].tok
    while glo > 0 and out[glo - 1].cls in (chain.MARK, chain.SPACE):
        glo -= 1
    while ghi + 1 < len(out) and out[ghi + 1].cls in (chain.MARK, chain.SPACE):
        ghi += 1
    o_marks = [
        (chain._mark_text(out[x]), bisect.bisect_left([c.tok for c in wc], x))
        for x in range(glo, ghi + 1)
        if out[x].cls == chain.MARK and out[x].text.startswith("[")
    ]
    dg = [0 if c.free else 1 for c in g]
    sub = [[chain._sub(gi, wj) for wj in wc] for gi in g]
    big = 10**6

    memo: dict[tuple[int, int, int], bool] = {}

    def run_ok(p: int, s: int, e: int) -> bool:
        key = (p, s, e)
        if key not in memo:
            texts = rows[p]
            at = 0
            for text, q in o_marks:
                if s <= q <= e and at < len(texts) and text == texts[at]:
                    at += 1
            memo[key] = at == len(texts)
        return memo[key]

    def starts() -> list[int]:  # windows that start at `first` or earlier, spending at most n + k non-free cells
        out_c, c0, spent = [first], first, 0
        while c0 > 0 and spent <= n + k:
            c0 -= 1
            spent += 1 if ins[c0] else 0
            if wc[c0].start:
                out_c.append(c0)
        return out_c

    def ends() -> list[int]:
        out_c, c1, spent = [end], end, 0
        while c1 < m and spent <= n + k:
            spent += 1 if ins[c1] else 0
            c1 += 1
            if wc[c1 - 1].end:
                out_c.append(c1)
        return out_c

    cand_ends = ends()
    for c0 in starts():
        top = max(cand_ends)
        f = [[big] * (top + 1) for _ in range(n + 1)]
        f[0][c0] = 0
        for j in range(c0 + 1, top + 1):
            f[0][j] = min(f[0][j - 1] + ins[j - 1], big)
        for i in range(1, n + 1):
            f[i][c0] = min(f[i - 1][c0] + dg[i - 1], big)
            for j in range(c0 + 1, top + 1):
                f[i][j] = min(f[i - 1][j] + dg[i - 1], f[i][j - 1] + ins[j - 1], f[i - 1][j - 1] + sub[i - 1][j - 1], big)
        for c1 in cand_ends:
            best = f[n][c1]
            if c1 < c0 or (best > k and (c0, c1) != (first, end)):  # the supplied window passed the search at its cost
                continue
            if _ref_fit_path(n, c0, c1, f, best, dg, ins, sub, rows, run_ok, big):
                return True
    return False


def _ref_fit_path(n, c0, c1, f, best, dg, ins, sub, rows, run_ok, big) -> bool:
    """Whether a minimum-cost path from (0, c0) to (n, c1) keeps the row runs of `rows` (see `_marks_fit`)."""
    b = [[big] * (c1 + 2) for _ in range(n + 2)]
    b[n][c1] = 0
    for j in range(c1 - 1, c0 - 1, -1):
        b[n][j] = min(b[n][j + 1] + ins[j], big)
    for i in range(n - 1, -1, -1):
        b[i][c1] = min(b[i + 1][c1] + dg[i], big)
        for j in range(c1 - 1, c0 - 1, -1):
            b[i][j] = min(b[i + 1][j] + dg[i], b[i][j + 1] + ins[j], b[i + 1][j + 1] + sub[i][j], big)
    marked = set(rows)
    seen: set[tuple[int, int, int]] = set()
    start = c0 if 0 in marked else -1
    stack = [(0, c0, start)]
    while stack:
        i, j, s = stack.pop()
        if (i, j, s) in seen:
            continue
        seen.add((i, j, s))
        if i == n and j == c1:
            if i in marked and not run_ok(i, s, j):
                continue
            return True
        if j < c1 and f[i][j] + ins[j] + b[i][j + 1] == best:  # a page cell inserted: the run goes on
            stack.append((i, j + 1, s))
        if i < n and j < c1 and f[i][j] + sub[i][j] + b[i + 1][j + 1] == best:  # aligned: the run of row i ends here
            if i not in marked or run_ok(i, s, j):
                stack.append((i + 1, j + 1, j + 1 if i + 1 in marked else -1))
        if i < n and f[i][j] + dg[i] + b[i + 1][j] == best and i not in marked and i + 1 not in marked:  # a gold cell deleted
            stack.append((i + 1, j, -1))
    return False




def _verdict(gold: str, out: str, k: int, point: str = "Words") -> bool:
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def _both(gold: str, out: str, k: int, point: str = "Words"):
    fast = _verdict(gold, out, k, point)
    saved = chain._marks_fit
    chain._marks_fit = _ref_marks_fit
    try:
        ref = _verdict(gold, out, k, point)
    finally:
        chain._marks_fit = saved
    return fast, ref


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_fast_search_equals_the_full_search_on_model_cases(seed):
    bad = []
    for g, o, k, _ in _cases(seed, 120):
        fast, ref = _both(" ".join(g), " ".join(o), k)
        if fast != ref:
            bad.append((" ".join(g), " ".join(o), k, fast, ref))
    assert not bad, bad[:5]


def test_fast_search_equals_the_full_search_on_random_prose_with_marks():
    rnd = random.Random(5)
    words = ["alpha", "beta", "gamma", "delta", "x", "yy"]
    bad = []
    for _ in range(150):
        g = [rnd.choice(words) for _ in range(rnd.randint(2, 6))]
        for lab in rnd.sample(["[1]", "[2]", "[3]"], rnd.randint(1, 2)):
            g.insert(rnd.randint(0, len(g)), lab)
        o = list(g)
        for _ in range(rnd.randint(0, 3)):
            i = rnd.randrange(len(o) + 1)
            op = rnd.choice(["ins", "del", "mark", "swap", "typo"])
            if op == "ins":
                o.insert(i, rnd.choice(words + ["[1]", "[4]"]))
            elif op == "del" and o:
                o.pop(min(i, len(o) - 1))
            elif op == "mark":
                o.insert(i, rnd.choice(["[1]", "[2]", "[9]"]))
            elif op == "swap" and len(o) > 1:
                j = min(i, len(o) - 2)
                o[j], o[j + 1] = o[j + 1], o[j]
            elif op == "typo" and o:
                j = min(i, len(o) - 1)
                if not o[j].startswith("["):
                    o[j] = o[j][:-1] + "z"
        for k in (0, 1, 2, 4):
            fast, ref = _both(" ".join(g), " ".join(o), k)
            if fast != ref:
                bad.append((" ".join(g), " ".join(o), k, fast, ref))
    assert not bad, bad[:5]
