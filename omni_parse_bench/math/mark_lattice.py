"""The Mark lattice: whether a gold's footnote marks (`[12]`) survive in a window of an output (spec
 the Mark law).

The one public entry is `marks_agree(gold, out, window, k, point)`:

    gold, out   the token lists of the claim and of the output
    window      the candidate window (`chain.Window`: first and last content token); its Marks are the ones
                just beside its content
    k, point    the claim's edit budget and its point of the chain (the lattice is built at `point`)

The gold's marks pair, in order, with output marks of the same text; one minimum-cost alignment of the
stripped gold against the stripped window must put each gold mark's gap among the window gaps its paired mark
sits in. Only minimum-cost alignments count, so no budget pays for moving a mark. Alignments of cost at most
`k` (and the window's own) are looked at; there is no cap on candidates. The lattice of one (gold, output,
point, rule state) is built once (`_Fit`) and shared by every window of the claim; the cache is keyed on the
tokens' identity and on the rules in force (`chain.rules_now()`), so a rule change never reads a
stale lattice (tests/test_long_page_work.py). This module owns the policy: the chain (`chain/__init__.py`,
where it checks a window's Marks) calls `marks_agree`, nothing else.
"""
from __future__ import annotations

import bisect

from ..chain import equiv
from ..chain.cell_build import cells
from ..chain.core import CASED, INF, Cell, Window, _mark_text, rules_now
from ..chain.cost import _sub
from ..reading.reader import BREAK, MARK, SPACE, Token


def _line_seam(out: list[Token], y: int) -> bool:
    """A `<br>` between two tokens of one block (a block break is no line seam)."""
    return out[y].cls == BREAK and 0 < y < len(out) - 1 and out[y - 1].block == out[y + 1].block


def marks_agree(gold: list[Token], out: list[Token], w: Window, k: int = 0, point: str = CASED) -> bool:
    """A bracket mark (`[12]`) that both the gold and the window carry is compared: when the gold has any, the
    window holds none the gold lacks. A mark only the window carries is free when the gold has none, and a
    gold's mark the window lacks is free (marks are deleted from Cased on)."""
    have = {_mark_text(t) for t in gold if t.cls == MARK and t.text.startswith("[")}
    if not have:
        return True
    lo, hi = w.first, w.last
    # a <br> inside one block, before a mark, is a line's seam: the mark is still just after the
    # content (a block break is not)
    # a mark just before or after the window's content
    while lo > 0 and (out[lo - 1].cls in (MARK, SPACE) or _line_seam(out, lo - 1)):
        lo -= 1
    while hi + 1 < len(out) and (out[hi + 1].cls in (MARK, SPACE) or _line_seam(out, hi + 1)):
        hi += 1
    # a mark of the gold is part of its text: the window carries each one (`x[2] and y` is not `x and y`)
    need = [_mark_text(t) for t in gold if t.cls == MARK and t.text.startswith("[")]
    # (the Mark law): strip the marks from gold and window; the gold's marks pair, in order,
    # with window marks of the same text (the others are free), and ONE minimum-cost alignment of the stripped
    # gold against the stripped window must put each gold mark's gap among the window gaps its paired mark
    # sits in. Only minimum-cost alignments count, so no budget pays for moving a mark.
    return _marks_fit(gold, out, lo, hi, k, point, need)


def _spelled(c: Cell) -> str:
    """The cell's symbol as the page wrote it: before args.equiv mapped it, when it did."""
    return equiv.spelled(c.sym)


class _Fit:
    """What `_marks_fit` reads of one (gold, page, point): the stripped cells, the Mark rows of the gold, and
    per cell group of the page the stripped cells, their insertion costs and their Marks. Built once and
    shared by every window of the claim."""

    def __init__(self, gold: list[Token], out: list[Token], point: str) -> None:
        self.rules = rules_now()  # read once: the cost table runs per cell pair
        # held so that the ids of their tokens stay unique while this is cached
        self.gold, self.out = gold, out
        # spaces and breaks are cells: the law prices them one by one 
        self.g = cells(gold, point, gold=True)
        g_tok = [c.tok for c in self.g]
        letters = [x for x, c in enumerate(self.g) if not c.sym.isspace()]
        # a gold Mark sits between its nearest non-space neighbours L and R (both aligned, never
        # deleted); the Marks between the same two neighbours form one span whose texts pair, in order, with
        # Marks in the run between their images
        self.spans: list[list[str]] = []
        key_of: dict[tuple[int, int | None], int] = {}
        self.opens: dict[int, int] = {}  # gold cell L -> span that starts after it
        self.closes: dict[int, int] = {}  # gold cell R -> span that ends at it
        self.edge_left = self.edge_right = None
        for x, t in enumerate(gold):
            if t.cls == MARK and t.text.startswith("["):
                p = bisect.bisect_left(g_tok, x)
                left = bisect.bisect_left(letters, p) - 1
                lc = letters[left] if left >= 0 else -1
                rc = letters[left + 1] if left + 1 < len(letters) else None
                sid = key_of.get((lc, rc))
                if sid is None:
                    sid = key_of[(lc, rc)] = len(self.spans)
                    self.spans.append([])
                    if lc >= 0:
                        self.opens[lc] = sid
                    else:
                        self.edge_left = sid
                    if rc is not None:
                        self.closes[rc] = sid
                    else:
                        self.edge_right = sid
                self.spans[sid].append(_mark_text(t))
        # the gold cell pairs `swap` may take, whatever the page: two different letters, no span opening
        # (read as spelled: the alignments that count are those without args.equiv, see `_fit_search`)
        gc = self.g
        self.swappable = {
            i for i in range(len(gc) - 1)
            if gc[i].kind == gc[i + 1].kind == "c" and _spelled(gc[i]) != _spelled(gc[i + 1])
            and i not in self.opens
        }
        self.anchors = set(self.opens) | set(self.closes)  # the gold cells no alignment may delete
        self.dg = [0 if c.free else 1 for c in self.g]
        # the red team law (1128): a wholly deleted gold word pays exactly one blank; a free blank is free
        # only when no gold word is deleted next to it.
        # A per-word state machine over the gold cells (state = (pd, cur, credit, prevdel), see
        # `_word_states`), tabulated as `dtab[i][state] = (cost, next state)` for a deleted gold cell and
        # `atab[i][state]` for an aligned one.
        self.nstates, self.dtab, self.atab = (
            _word_tables(self.g, self.dg)
        )
        self.all_w = cells(out, point, gold=False)
        self.groups: dict[int | None, tuple] = {}
        self.sub: dict[tuple[int, int], int] = {}
        self.base: dict[tuple[int, int], int] = {}
        self.results: dict[tuple, bool] = {}
        # per (cell group, start column, budget): the forward table; per (.., end column): whether a
        # minimum-cost path keeps the Marks. Both read only the lattice, not the supplied window.
        self.forwards: dict[tuple, tuple] = {}
        self.paths: dict[tuple, bool] = {}
        self.good: set[tuple] = set()

    def group(self, key: int | None) -> tuple:
        got = self.groups.get(key)
        if got is None:
            out = self.out
            wc = self.all_w if key is None else [c for c in self.all_w if c.group == key]
            if wc:
                # an output space is free beside a Mark (a cell flag), every other cell costs 1
                ins = [0 if c.free else 1 for c in wc]
                glo, ghi = wc[0].tok, wc[-1].tok
                while glo > 0 and out[glo - 1].cls in (MARK, SPACE):
                    glo -= 1
                while ghi + 1 < len(out) and out[ghi + 1].cls in (MARK, SPACE):
                    ghi += 1
                toks = [c.tok for c in wc]
                o_marks = []
                for x in range(glo, ghi + 1):
                    if out[x].cls == MARK and out[x].text.startswith("["):
                        q = bisect.bisect_left(toks, x)
                        o_marks.append((_mark_text(out[x]), q, x))
            else:
                ins, o_marks, toks = [], [], []
            got = self.groups[key] = (wc, ins, o_marks, toks)
        return got

    def swap(self, i: int, j: int, wc: list[Cell]) -> bool:
        """Whether the gold cells `i`, `i + 1` are an adjacent swap of the page cells `j`, `j + 1` (OSA: one
        edit, /), no Mark span opening between them."""
        if "osa" not in self.rules or i not in self.swappable:
            return False
        g = self.g
        return (
            j + 1 < len(wc) and wc[j].kind == wc[j + 1].kind == "c"
            and _spelled(wc[j]) == _spelled(g[i + 1]) and _spelled(wc[j + 1]) == _spelled(g[i])
        )

    def base_cost(self, i: int, j: int, wc: list[Cell], key: int | None) -> int:
        """`cost` with every letter args.equiv mapped read as it was spelled: the cost without the
        declaration."""
        k = (i, j) if key is None else (i, j, key)
        v = self.base.get(k)  # type: ignore[call-overload]
        if v is None:
            g, o = self.g[i], wc[j]  # type: ignore[index]
            g, o = g._replace(sym=equiv.spelled(g.sym)), o._replace(sym=equiv.spelled(o.sym))
            v = self.base[k] = INF if g.sym.isspace() != o.sym.isspace() else _sub(g, o, self.rules)
        return v

    def cost(self, i: int, j: int, wc: list[Cell], key: int | None) -> int:
        k = (i, j) if key is None else (i, j, key)
        v = self.sub.get(k)  # type: ignore[call-overload]
        if v is None:
            g, o = self.g[i], wc[j]  # type: ignore[index]
            # a space is never substituted by a letter, whatever the word search allows
            v = self.sub[k] = INF if g.sym.isspace() != o.sym.isspace() else _sub(g, o, self.rules)
        return v


_FITS: dict[tuple, _Fit] = {}


def _fit_for(gold: list[Token], out: list[Token], point: str) -> _Fit:
    key = (tuple(map(id, gold)), tuple(map(id, out)), point, rules_now(), equiv.key())
    fit = _FITS.get(key)
    if fit is None:
        if len(_FITS) >= 8:
            _FITS.pop(next(iter(_FITS)))
        fit = _FITS[key] = _Fit(gold, out, point)
    return fit


def _marks_fit(
    gold: list[Token], out: list[Token], lo: int, hi: int, k: int, point: str, need: list[str],
) -> bool:
    """ exactly: some window `W` of the page (the supplied one `lo..hi` or any window that
    holds it, within `k` edits of the gold) and a minimum-cost alignment of the stripped gold against the
    stripped `W` keep every gold Mark. A gold Mark at gap `p` of the gold (rows `0..n`) is kept when the
    alignment's horizontal run on row `p` (the page cells inserted between the cell before the gap and the
    cell after it, both aligned, never deleted) holds the gap of an output Mark of the same text; marks of one
    row take distinct output marks in order. The runs of two rows are disjoint and ordered, so rows pair
    independently: a lattice search over (row, column, run start), polynomial, with no cap on candidates. Only
    alignments of cost at most `k` (and the supplied window's own) are ever looked at, so the tables hold just
    the cells that cheap: the answer is the full table's, in time that follows the cost."""
    fit = _fit_for(gold, out, point)
    all_w = fit.all_w
    first_tok = bisect.bisect_left([c.tok for c in all_w], lo)
    last_tok = bisect.bisect_right([c.tok for c in all_w], hi)
    inner = list(range(first_tok, last_tok)) if first_tok < last_tok else []
    if inner:
        # the cells of the window's own content: a space before its first letter may sit in the cell before (a
        # Mark and a space after a cell break), and a window across cells is refused later, so it is judged by
        # its first cell
        lead = next((n for n, x in enumerate(inner) if not all_w[x].sym.isspace()), 0)
        inner = inner[lead:]  # only the spaces BEFORE its first letter: the others are inside the window
        gkey: int | None = all_w[inner[0]].group
        inner = [x for x in inner if all_w[x].group == gkey]  # (a window across cells is refused later)
        wc, ins, o_marks, _ = fit.group(gkey)
        first = wc.index(all_w[inner[0]])
        end = first + len(inner)
    else:
        gkey = None
        wc, ins, o_marks, toks = fit.group(None)
        first = end = bisect.bisect_left(toks, lo)
    memo_key = (gkey, first, end, k)
    got = fit.results.get(memo_key)
    if got is None:
        got = fit.results[memo_key] = bool(wc) and _fit_search(fit, gkey, wc, ins, o_marks, first, end, k)
    return got


def _enc(pd: int | None, cur: bool, credit: bool, prevdel: bool) -> int:
    return (2 if pd is None else pd) + 3 * (cur + 2 * (credit + 2 * prevdel))


def _dec(fl: int) -> tuple[int | None, bool, bool, bool]:
    pd, rest = fl % 3, fl // 3
    return (None if pd == 2 else pd), bool(rest & 1), bool(rest >> 1 & 1), bool(rest >> 2 & 1)


_WORD_INIT = _enc(None, True, False, False)


def _word_tables(g: list[Cell], dg: list[int]) -> tuple[
    int, list[dict[int, tuple[int, int]]], list[dict[int, int]],
]:
    """The red team law's deletion price (1128) as a state machine over the gold cells, in the order of the
    gold.
    State: `pd`, the charge (0/1) of a deleted blank right before the current word (None: none); `cur`, the
    current word is all deleted so far; `credit`, the previous word was wholly deleted with no blank yet (the
    next deleted blank is its paid blank, now free); `prevdel`, the previous word was wholly deleted (a blank
    deleted next to it costs 1 even when it is free). A wholly deleted word pays exactly one blank. -> (number
    of states, `dtab[i][state] = (cost, next state)` for deleting cell i, `atab[i][state]` for aligning
    it)."""
    n = len(g)
    sp = [c.sym.isspace() for c in g]
    states = range(24)
    dtab: list[dict[int, tuple[int, int]]] = []
    atab: list[dict[int, int]] = []
    for i in range(n):
        wstart = not sp[i] and (i == 0 or sp[i - 1])
        wend = not sp[i] and (i == n - 1 or sp[i + 1])
        d: dict[int, tuple[int, int]] = {}
        a: dict[int, int] = {}
        for fl in states:
            pd, cur, credit, prevdel = _dec(fl)
            if sp[i]:
                c = 0 if credit else (1 if prevdel else dg[i])
                d[fl] = (c, _enc(None if credit else c, True, False, False))
                a[fl] = _WORD_INIT
            else:
                cu = True if wstart else cur
                if wend:
                    if cu:
                        d[fl] = (
                            dg[i] + ((1 - pd) if pd is not None else 1), _enc(None, True, pd is None, True),
                        )
                    else:
                        d[fl] = (dg[i], _WORD_INIT)
                    a[fl] = _WORD_INIT
                else:
                    d[fl] = (dg[i], _enc(pd, cu, False, False))
                    a[fl] = _enc(pd, False, False, False)
        dtab.append(d)
        atab.append(a)
    return 24, dtab, atab


def _fit_search(fit: _Fit, gkey, wc, ins, o_marks, first: int, end: int, k: int) -> bool:
    n, m = len(fit.g), len(wc)
    out, toks = fit.out, fit.group(gkey)[3]
    sub = lambda i, j: fit.cost(i, j, wc, gkey)  # noqa: E731
    swap = lambda i, j: fit.swap(i, j, wc)  # noqa: E731
    # args.equiv may only add witnesses (law L1): the law's "minimum-cost alignment" is the minimum under
    # the costs WITHOUT the declaration, which fixes the alignments that count; the declaration only makes
    # such an alignment cheaper to pay, so a window the page passed before is still passed. Without a
    # declaration the two costs agree.
    declared = equiv.current() is not None
    base = (lambda i, j: fit.base_cost(i, j, wc, gkey)) if declared else sub  # noqa: E731
    # a window's base cost may exceed k when the declaration pays for part of it
    bound = k + n if declared else k

    memo: dict[tuple[int, int, int, int, int], bool] = {}
    # the only spaces that carry an edge flag are the ones beside a Mark
    # 1128: a Mark belongs to a window of the law only when the window holds the space before it (after it),
    # where a window can hold it
    open_sp = {c.tok for c in wc if c.kind == "s" and c.start}
    close_sp = {c.tok for c in wc if c.kind == "s" and c.end}

    def bare(lo_: int, hi_: int, edge_sp: set[int]) -> bool:
        return all(
            out[y].cls == MARK or (out[y].cls == SPACE and y not in edge_sp)
            or _line_seam(out, y) for y in range(lo_, hi_)
        )

    def run_ok(p: int, s: int, e: int, c0: int, c1: int) -> bool:
        key = (p, s, e, c0, c1)
        if key not in memo:
            texts = fit.spans[p]
            at = 0
            for text, q, x in o_marks:
                # a Mark beside the window belongs to it when only spaces and Marks stand between it and the
                # window's first (last) cell
                inside = (
                    c0 < q < c1
                    or (q <= c0 < m and bare(x + 1, toks[c0], open_sp))
                    or (1 <= c1 <= q and bare(toks[c1 - 1] + 1, x, close_sp))
                )
                if inside and s <= min(max(q, c0), c1) <= e and at < len(texts) and text == texts[at]:
                    at += 1
            memo[key] = at == len(texts)
        return memo[key]

    # the supplied window is read from its first to its last letter
    while first < end and wc[first].sym.isspace():
        first += 1
    while end > first and wc[end - 1].sym.isspace():
        end -= 1

    # windows that start at `first` or earlier, spending at most n + k non-free cells
    def starts() -> list[int]:
        out_c, c0, spent = [first], first, 0
        while c0 > 0 and spent <= n + k:
            c0 -= 1
            spent += 1 if ins[c0] else 0
            # a window starts at a letter that lets it (never inside a word)
            if wc[c0].start and (not wc[c0].sym.isspace() or wc[c0].kind == "s"):
                out_c.append(c0)
        return out_c

    def ends() -> list[int]:
        out_c, c1, spent = [end], end, 0
        while c1 < m and spent <= n + k:
            spent += 1 if ins[c1] else 0
            c1 += 1
            # and ends after a letter that lets it
            if wc[c1 - 1].end and (not wc[c1 - 1].sym.isspace() or wc[c1 - 1].kind == "s"):
                out_c.append(c1)
        return out_c

    cand_ends = ends()
    ends_set = set(cand_ends)
    cand_starts = starts()
    # a (start, end) pair that kept the Marks for another window settles this one too, if both are candidates
    starts_set = set(cand_starts)
    if any(c0 in starts_set and c1 in ends_set for (g_, c0, c1, k_) in fit.good if g_ == gkey and k_ == k):
        return True
    for c0 in cand_starts:
        # the law's cost is the window's own: at most `k`, for every window. The table runs to the end of the
        # group: a cell inside the bound is the same whatever column the supplied window ends at
        fkey = (gkey, c0, k)
        got = fit.forwards.get(fkey)
        if got is None:
            f = _forward(n, c0, m, bound, ins, base, fit, swap)
            last: dict[int, int] = {}
            for (j, _fl), v in f[n].items():
                if v < last.get(j, INF):
                    last[j] = v
            got = fit.forwards[fkey] = (f, last)
        f, last = got
        # (the answer is an `any`: the end nearest the supplied window's own is tried first)
        for c1 in sorted(last, key=lambda c: (abs(c - end), c)):
            if c1 in ends_set:
                pkey = (gkey, c0, c1, k)
                ok = fit.paths.get(pkey)
                if ok is None:
                    ok = fit.paths[pkey] = _fit_path(
                        fit, n, c0, c1, f, last[c1], ins, base, run_ok, swap, sub, k,
                    )
                if ok:
                    fit.good.add(pkey)
                    return True
    return False


def _forward(n: int, c0: int, top: int, bound: int, ins, sub, fit, swap) -> list[dict[tuple[int, int], int]]:
    """Row `i` of the alignment table from (0, c0): (column, state of the gold's deletions up to cell i-1, see
    `_word_tables`) -> cost, for the cells that cost at most `bound`. A deleted gold word pays its blank when
    its last cell is deleted."""
    dtab, atab, ns = fit.dtab, fit.atab, fit.nstates

    def close(row: dict[tuple[int, int], int]) -> None:
        # left to right over the columns that hold a cell (the row is sparse: only cells within the bound)
        by: dict[int, list[int]] = {}
        for j, fl in row:
            by.setdefault(j, []).append(fl)
        if not by:
            return
        j, hi = max(min(by), c0), max(by)
        while j < top and j <= hi:
            for fl in by.get(j, ()):
                v = row[(j, fl)] + ins[j]
                if v <= bound and v < row.get((j + 1, fl), bound + 1):
                    if (j + 1, fl) not in row:
                        by.setdefault(j + 1, []).append(fl)
                        hi = max(hi, j + 1)
                    row[(j + 1, fl)] = v
            j += 1

    row: dict[tuple[int, int], int] = {(c0, _WORD_INIT if ns > 1 else 0): 0}
    close(row)
    f = [row]
    for i in range(1, n + 1):
        cand: dict[tuple[int, int], int] = {}
        for (j, fl), c in row.items():
            d, nf = dtab[i - 1][fl]
            v = c + d
            if v <= bound and v < cand.get((j, nf), bound + 1):
                cand[(j, nf)] = v
            if j < top:
                v = c + sub(i - 1, j)
                nf = atab[i - 1][fl]
                if v <= bound and v < cand.get((j + 1, nf), bound + 1):
                    cand[(j + 1, nf)] = v
        if i >= 2:
            # an adjacent swap of two gold cells is one edit (OSA), from the row two cells back
            for (j, fl), c in f[i - 2].items():
                if j + 2 <= top and c + 1 <= bound and swap(i - 2, j):
                    nf = atab[i - 1][atab[i - 2][fl]]
                    if c + 1 < cand.get((j + 2, nf), bound + 1):
                        cand[(j + 2, nf)] = c + 1
        row = cand
        close(row)
        f.append(row)
    return f


def _fit_path(fit, n, c0, c1, f, best, ins, sub, run_ok, swap, paid, k) -> bool:
    """Whether a minimum-cost path (by `sub`) from (0, c0) to (n, c1) keeps the Mark spans of `fit` (see
    `_marks_fit`), and costs at most `k` as `paid` prices its substitutions (`paid` is `sub` unless a
    declaration cheapens some)."""
    inf = best + 1
    dtab, atab, ns = fit.dtab, fit.atab, fit.nstates
    # The backward table is read only where the forward table `f` holds a cell (a cell on a minimum-cost path
    # has its prefix cost, at most `best`, in `f`) and only below `best`: a cell outside `f`, or a value over
    # `best`, never meets the equality `f + b == best` below, so the table is computed for those cells alone.
    b: list[dict[tuple[int, int], int]] = [{} for _ in range(n + 1)]
    for fl in range(ns):
        b[n][(c1, fl)] = 0
        for j in range(c1 - 1, c0 - 1, -1):
            nxt = b[n].get((j + 1, fl))
            if nxt is not None:
                b[n][(j, fl)] = nxt + ins[j]
    for i in range(n - 1, -1, -1):
        bi, bn = b[i], b[i + 1]
        keys = sorted(f[i], key=lambda t: -t[0])  # right to left: the inserted-cell step reads (j + 1, fl)
        fi = f[i]
        for j, fl in keys:
            if j > c1 or fi[(j, fl)] > best:
                continue
            d, nfd = dtab[i][fl]
            nfa = atab[i][fl]
            v = inf
            if (j, nfd) in bn:
                v = bn[(j, nfd)] + d
            if j < c1:
                if (j + 1, fl) in bi:
                    v = min(v, bi[(j + 1, fl)] + ins[j])
                if (j + 1, nfa) in bn:
                    v = min(v, bn[(j + 1, nfa)] + sub(i, j))
            if i + 2 <= n and j + 2 <= c1 and swap(i, j):
                nf2 = atab[i + 1][nfa]
                if (j + 2, nf2) in b[i + 2]:
                    v = min(v, b[i + 2][(j + 2, nf2)] + 1)
            if v < inf:
                bi[(j, fl)] = v
    opens, closes, anchors = fit.opens, fit.closes, fit.anchors
    seen: set[tuple[int, int, int, int, int]] = set()
    # s: where the open span's run starts (-1: none open); e: the cost paid so far
    stack = [(0, c0, _WORD_INIT if ns > 1 else 0, c0 if fit.edge_left is not None else -1, 0)]
    while stack:
        i, j, fl, s, e = stack.pop()
        if (i, j, fl, s, e) in seen:
            continue
        seen.add((i, j, fl, s, e))
        if e > k:
            continue
        if i == n and j == c1:
            if s >= 0 and not run_ok(fit.edge_right, s, j, c0, c1):
                continue
            return True
        fij = f[i].get((j, fl))
        if fij is None:
            continue
        # a page cell inserted: the run goes on
        if j < c1 and (j + 1, fl) in b[i] and fij + ins[j] + b[i][(j + 1, fl)] == best:
            stack.append((i, j + 1, fl, s, e + ins[j]))
        # aligned
        if (
            i < n and j < c1 and (j + 1, atab[i][fl]) in b[i + 1]
            and fij + sub(i, j) + b[i + 1][(j + 1, atab[i][fl])] == best
        ):
            # the span ends at this cell: its run is s..j
            if i in closes and not run_ok(closes[i], s, j, c0, c1):
                pass
            else:
                stack.append((
                    i + 1, j + 1, atab[i][fl], j + 1 if i in opens else (-1 if i in closes else s),
                    e + paid(i, j),
                ))
        # an adjacent swap: one edit; a span closing at its first cell ends before the pair, one at its second
        # cell or opening there as with an aligned cell
        if i + 2 <= n and j + 2 <= c1 and swap(i, j):
            nf2 = atab[i + 1][atab[i][fl]]
            if (j + 2, nf2) in b[i + 2] and fij + 1 + b[i + 2][(j + 2, nf2)] == best and not (
                (i in closes and not run_ok(closes[i], s, j, c0, c1))
                or ((i + 1) in closes and not run_ok(closes[i + 1], -1 if i in closes else s, j + 1, c0, c1))
            ):
                after = j + 2 if (i + 1) in opens else (-1 if (i in closes or (i + 1) in closes) else s)
                stack.append((i + 2, j + 2, nf2, after, e + 1))
        # a gold cell deleted
        if (
            i < n and i not in anchors and (j, dtab[i][fl][1]) in b[i + 1]
            and fij + dtab[i][fl][0] + b[i + 1][(j, dtab[i][fl][1])] == best
        ):
            stack.append((i + 1, j, dtab[i][fl][1], s, e + dtab[i][fl][0]))
    return False
