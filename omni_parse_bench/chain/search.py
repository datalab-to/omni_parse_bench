"""The window search: the sparse edit-distance rows of the gold's cells against the output's cells, and the
windows it yields.

`search` is the one dynamic program (OSA over cells, an exact cell touched by no edit, a deleted gold word
priced as a bundle); `_Rows` holds its row transitions and the deterministic count of relaxations the work
budget reads; `collect_windows` runs it in each cell group of the output and keeps the cheapest window of
each identity. `windows.windows` decides what to search and filters the result.
"""

import bisect
import re
from collections.abc import Callable, Iterator

from .. import work
from . import equiv
from .cell_build import cells
from .core import CASED, EXACT, INF, Cell, Window, mark_text, rules_now
from .cost import sub, anchor_equal, cost_key
from ..reading.reader import BREAK, CONTENT, MARK, SPACE, Token
from omni_parse_bench.reading.classes import FOOTNOTE_MARKS

Row = dict[int, dict[int, int]]


def _gone(spec: bool, g: Cell) -> int:
    """What deleting the gold's cell `g` costs: INF when no edit touches it."""
    if g.role:
        return g.role
    # a gold Mark is protected
    return (
        INF
        if g.kind in EXACT or g.glue or (spec and g.kind == "m" and not g.sym.isspace())
        else (0 if g.free else 1)
    )


# A window takes in at most this many free cells (blanks, breaks, raised marks) in a row between two cells it
# matches or starts and ends on: a longer run is a wall the claim is not found across (law `free_run`).
FREE_RUN = 64

# A window that is not the whole unit starts on the cell it first matches or at most this many free cells
# before it: a window that opens on more of them reads the same text (law `free_run`).
LEADING_FREE = 3


class _Rows:
    """The search's row transitions over the output's cells `b`: a relaxation (counted, the deterministic
    measure of the search's work) and the insertions of the output's cells along a row."""

    def __init__(self, b: list[Cell], k: int, spec_ins: bool) -> None:
        self.b, self.k, self.spec_ins = b, k, spec_ins
        self.states = 0

    def relax(self, row: Row, j: int, c: int, st: int) -> None:
        self.states += 1
        d = row.setdefault(j, {})
        if c < d.get(st, INF):
            d[st] = c

    def close(self, row: Row, cap: int = 0, whole_run: bool = True) -> None:
        """Insertions of the output's cells along the row; at most `cap` free in a row (`FREE_RUN` if 0)."""
        cap = cap or FREE_RUN
        b, n, k, spec_ins = self.b, len(self.b), self.k, self.spec_ins
        # (the states the row holds on entry: an insertion run starts from those, not from the states it
        # writes, or each would restart the count of free cells and the bound would be no bound)
        written: dict[tuple[int, int], int] = {}  # (offset, start) the run wrote: what it held (INF: none)
        for j0 in sorted(row):
            for st, c0 in list(row[j0].items()):
                if written and (was := written.get((j0, st))) is not None:
                    if was == INF:
                        continue
                    c0 = was
                j, c = j0, c0
                free = 0  # the free cells this insertion run has taken in a row
                while j < n:
                    # Note: a later cell of a raised run is free only inserted with the run (`Cell.tail`)
                    gratis = b[j].free and not (b[j].tail and j == j0)
                    if gratis:
                        free += 1
                        if free > cap:
                            break
                    else:
                        free = 0
                    c += (
                        0
                        if gratis
                        else (
                            INF
                            if b[j].kind in EXACT
                            or (
                                b[j].glue
                                and not (b[j].kind == "y" and b[j].between and not b[j].touch and spec_ins)
                            )
                            else 1
                        )
                    )
                    if c > k:
                        break
                    j += 1
                    self.states += 1
                    if whole_run and j < n and b[j].tail:
                        continue  # a raised run is inserted whole: no state stops inside it (`Cell.tail`)
                    d = row.setdefault(j, {})
                    held = d.get(st, INF)
                    if held <= c:
                        break
                    written.setdefault((j, st), held)
                    d[st] = c


def _swappable(c: Cell) -> bool:
    """A gold letter an adjacent swap may move: a plain letter, or a later letter of a word glued after digits
    (kind `y` not glued: only the digit run and the letter touching it are protected). The page's
    letters carry no protection of their own: the swap moves them with the gold's."""
    return (c.kind == "c" and not c.glue) or (c.kind == "y" and not c.glue)


_FOOTNOTE_MARKS = frozenset(FOOTNOTE_MARKS)  # * † ‡ § ¶


def _whole_run(g: Cell, nxt: Cell | None = None) -> bool:
    """Whether the output's raised run is one atom beside the gold cell `g` (`nxt` the gold cell after it):
    it is, except where the gold has plain footnote marks (1 to 3 of `† ‡ * § ¶`, marks under
    present-text.md): a part of a raised run of marks meets those (`178.3**` is found in
    `178.3 <sup>***</sup>`). A gold of digits or letters meets a raised run whole or not at all
    (`Quartile2` is not found in `Quartile<sup>e2</sup>`)."""
    return g.sym not in _FOOTNOTE_MARKS and (nxt is None or nxt.sym not in _FOOTNOTE_MARKS)


def _search_k0(
    a: list[Cell],
    b: list[Cell],
    *,
    whole: bool,
    rules: frozenset[str],
) -> list[tuple[int, int, int]]:
    """Exact fast path of `search` for `k == 0` when no 0-cost bundle deletion can fire."""
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    states = 0
    row: dict[int, dict[int, None]] = {}
    if whole:
        row[0] = {0: None}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: None}

    def close0(r: dict[int, dict[int, None]], cap: int, whole_run: bool = True) -> None:
        nonlocal states
        written: set[tuple[int, int]] = set()
        for j0 in sorted(r):
            if j0 >= n or not b[j0].free:
                continue
            for st in list(r[j0]):
                if written and (j0, st) in written:
                    continue
                j = j0
                free = 0
                while j < n:
                    bj = b[j]
                    if not (bj.free and not (bj.tail and j == j0)):
                        break
                    free += 1
                    if free > cap:
                        break
                    j += 1
                    states += 1
                    if whole_run and j < n and b[j].tail:
                        continue  # a raised run is inserted whole: no state stops inside it (`Cell.tail`)
                    d = r.get(j)
                    if d is None:
                        r[j] = {st: None}
                        written.add((j, st))
                    elif st in d:
                        break
                    else:
                        d[st] = None
                        written.add((j, st))

    close0(row, FREE_RUN if whole else LEADING_FREE)
    for i in range(m):
        g = a[i]
        dg0 = _gone(spec, g) == 0
        g_plain_c = (
            g.kind == "c"
            and not (g.caps or g.apart or g.glue or g.capital_i)
            and type(g.sym) is str
            and g.sym.isascii()
        )
        g_sym = g.sym
        new: dict[int, dict[int, None]] = {}
        for j, d in row.items():
            if dg0:
                states += len(d)
                nd = new.get(j)
                if nd is None:
                    new[j] = dict(d)
                else:
                    nd.update(d)
            if j < n:
                bj = b[j]
                if g_plain_c and bj.kind == "c" and not (bj.apart or bj.glue):
                    sub0 = g_sym == bj.sym
                else:
                    sub0 = sub(g, bj, rules) == 0
                if sub0:
                    states += len(d)
                    nd = new.get(j + 1)
                    if nd is None:
                        new[j + 1] = dict(d)
                    else:
                        nd.update(d)
        close0(new, FREE_RUN, _whole_run(g, a[i + 1] if i + 1 < m else None))
        row = new
        if not row:
            work.add("search_states", states)
            return []
    work.add("search_states", states)
    work.check_search(m, n, states)
    if whole:
        return [(0, n, 0)] if n in row and 0 in row[n] else []
    return [(st, j, 0) for j, d in row.items() if j == 0 or b[j - 1].end for st in d]


def _enc_wd(pd: int | None, cur: bool, credit: bool, prevdel: bool) -> int:
    return (2 if pd is None else pd) + 3 * (cur + 2 * (credit + 2 * prevdel))


def _dec_wd(fl: int) -> tuple[int | None, bool, bool, bool]:
    pd, rest = fl % 3, fl // 3
    return (None if pd == 2 else pd), bool(rest & 1), bool(rest >> 1 & 1), bool(rest >> 2 & 1)


_WORD_INIT = _enc_wd(None, True, False, False)


def _word_tables(
    g: list[Cell], dg: list[int]
) -> tuple[list[dict[int, tuple[int, int]]], list[dict[int, int]]]:
    """Per-word deletion-blank state machine over gold cells `g`: a wholly deleted gold word pays 1 blank."""
    n = len(g)
    sp = [c.sym.isspace() for c in g]
    dtab: list[dict[int, tuple[int, int]]] = []
    atab: list[dict[int, int]] = []
    for i in range(n):
        wstart = not sp[i] and (i == 0 or sp[i - 1])
        wend = not sp[i] and (i == n - 1 or sp[i + 1])
        d: dict[int, tuple[int, int]] = {}
        a: dict[int, int] = {}
        for fl in range(24):
            pd, cur, credit, prevdel = _dec_wd(fl)
            if sp[i]:
                c = 0 if credit else (1 if prevdel else dg[i])
                d[fl] = (c, _enc_wd(None if credit else c, True, False, False))
                a[fl] = _WORD_INIT
            else:
                cu = True if wstart else cur
                if wend:
                    if cu:
                        d[fl] = (
                            dg[i] + ((1 - pd) if pd is not None else 1),
                            _enc_wd(None, True, pd is None, True),
                        )
                    else:
                        d[fl] = (dg[i], _WORD_INIT)
                    a[fl] = _WORD_INIT
                else:
                    d[fl] = (dg[i], _enc_wd(pd, cu, False, False))
                    a[fl] = _enc_wd(pd, False, False, False)
        dtab.append(d)
        atab.append(a)
    return dtab, atab


def search(
    a: list[Cell],
    b: list[Cell],
    k: int,
    *,
    whole: bool,
    osa: bool,
    rules: frozenset[str],
    word_del_blank: bool = False,
) -> list[tuple[int, int, int]]:
    """(start, end, cost) of each window of `b` (cell offsets) within `k` of `a`: starting at a cell a
    window may start before, ending after one it may end after; `whole` takes `b` entire. One row per cell of
    `a`, kept sparse: for each offset of `b`, the starts whose cost is at most `k`.
    With `word_del_blank=True` (requires `whole=True`), a wholly deleted gold word pays 1 blank
    (the Mark law)."""
    if not word_del_blank and k == 0 and ("space_charged" in rules or not any(c.bundle != (0, 0) for c in a)):
        return _search_k0(a, b, whole=whole, rules=rules)
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    # a letter inserted after the first of a unit's letters glues to that letter, not to the Number
    spec_ins = spec and "space_charged" in rules
    dp = _Rows(b, k, spec_ins)
    relax, close = dp.relax, dp.close
    dtab, atab = _word_tables(a, [_gone(spec, c) for c in a]) if word_del_blank else (None, None)
    row: Row = {}
    if whole:
        row[0] = {_WORD_INIT if word_del_blank else 0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    # each row before the page's insertions along it: a deleted word follows a match
    raw: list[Row] = [{j: dict(d) for j, d in row.items()}]
    close(row, FREE_RUN if whole else LEADING_FREE)
    prev2: Row = {}

    pending: dict[int, Row] = {}
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = _gone(spec, g)
        new: Row = {}
        due = pending.pop(i, {})
        if i < m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        if not word_del_blank and g.bundle != (0, 0):
            before, after = g.bundle
            # W4 under SP: the gold blank deleted with its word costs its one
            blank = 1 if "space_charged" in rules else 0
            if (
                before
                and (cost := blank + sum(_gone(spec, a[x]) for x in range(i - 1 - before, i - 1))) < INF
            ):
                for j, d in raw[i - 1 - before].items():  # the word before the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(new, j, c + cost, st)
            if after and (cost := blank + sum(_gone(spec, a[x]) for x in range(i, i + after))) < INF:
                for j, d in raw[i - 1].items():  # the word after the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(pending.setdefault(i + after, {}), j, c + cost, st)
        for j, d in row.items():
            sub_cost = None  # g against b[j]: one price for every state at j
            for st, c in d.items():
                if word_del_blank:
                    del_c, nf_d = dtab[i - 1][st]  # type: ignore[index]
                    if c + del_c <= k:
                        relax(new, j, c + del_c, nf_d)
                elif c + dg <= k:
                    relax(new, j, c + dg, st)
                if j < n:
                    if sub_cost is None:
                        sub_cost = sub(g, b[j], rules)
                    if (cs := c + sub_cost) <= k:
                        nf_a = atab[i - 1][st] if word_del_blank else st  # type: ignore[index]
                        relax(new, j + 1, cs, nf_a)
        if osa and i >= 2 and _swappable(g) and _swappable(a[i - 2]) and g.sym != a[i - 2].sym:
            for j, d in prev2.items():
                if (
                    j + 1 < n
                    and (b[j].kind == "y" or (b[j].kind == "c" and not b[j].glue))
                    and (b[j + 1].kind == "y" or (b[j + 1].kind == "c" and not b[j + 1].glue))
                    and b[j].sym == g.sym
                    and b[j + 1].sym == a[i - 2].sym
                ):
                    for st, c in d.items():
                        if c + 1 <= k:
                            nf_s = atab[i - 1][atab[i - 2][st]] if word_del_blank else st  # type: ignore[index]
                            relax(new, j + 2, c + 1, nf_s)
        raw.append({j: dict(d) for j, d in new.items()})
        close(new, 0, _whole_run(g, a[i] if i < m else None))
        # the gold ends with a deleted word: no letter of the page may be inserted after it (that is a merge,
        # not a deletion)
        if i == m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        prev2, row = row, new
        if not row and not pending:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        if word_del_blank:
            return [(0, n, min(row[n].values()))] if n in row and row[n] else []
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


# A group shorter than this many cells is searched whole: slicing it saves less than finding the slices costs.
_SLICE_MIN_CELLS = 2000

# Slices that cover more than this share of a group are not worth it: the group is searched whole.
_SLICE_MAX_SHARE = 0.5

_KEY_BASE, _FREE_KEY_BASE = 0xE000, 0xF0000  # an anchor letter's code: on a held cell, on a free cell
_OTHER, _FREE_OTHER = "\x00", "\x01"  # a cell that matches no anchor letter: held, free
_SIG_BASE = 0x0100
_SIG_MAX = 0x10FFFF - 0x0800 - _SIG_BASE

AnchorIndex = tuple[list[int], str, list[int], tuple[tuple[Cell, str], ...], tuple[Cell, ...]]


def _sig_code(n: int) -> str:
    """One non-ASCII, non-surrogate Unicode character for signature index `n` (never a regex
    metacharacter)."""
    cp = _SIG_BASE + n
    if cp >= 0xD800:
        cp += 0x0800
    return chr(cp)


def _anchor_letter(c: Cell) -> bool:
    """A gold cell an anchor may hold: a plain letter that no edit costs nothing to delete, swap away or
    bundle away (`_gone` is 1). Its equality against output cells is `cost.anchor_equal`
    (see `_anchor_slices`)."""
    return (
        c.kind == "c"
        and isinstance(c.sym, str)
        and c.sym.isalpha()
        and not (c.glue or c.free or c.apart or c.role)
        and c.bundle == (0, 0)
    )


def _anchor_runs(a: list[Cell], k: int) -> list[tuple[int, int]]:
    """Disjoint, non-adjacent runs of `_anchor_letter`s of the gold, as (start, length): each maximal run, and
    while there are fewer than k + 1 of them, the longest run that can be split into two of at least
    `_ANCHOR_MIN` letters, with the one letter between them left out (so no swap takes a letter of each)."""
    m = len(a)
    runs: list[tuple[int, int]] = []
    x = 0
    while x < m:
        if _anchor_letter(a[x]):
            y = x
            while y < m and _anchor_letter(a[y]):
                y += 1
            runs.append((x, y - x))
            x = y
        else:
            x += 1
    while len(runs) <= k:
        p, n = max(runs, key=lambda r: (r[1], -r[0]), default=(0, 0))
        if n < 2 * _ANCHOR_MIN + 1:
            break
        h = (n - 1) // 2
        runs.remove((p, n))
        runs += [(p, h), (p + h + 1, n - h - 1)]
    return sorted(runs)


# The shortest run a split leaves: a run of one letter matches nearly everywhere.
_ANCHOR_MIN = 2


def _build_anchor_index(b: list[Cell]) -> AnchorIndex | None:
    """Precompute per-group anchor search structures once for a cell group `b`:
    - `nf`: prefix sums of non-free cells (`nf[i]` = held cells in `b[:i]`);
    - `nonfree_text`: one signature code per non-free cell of `b`;
    - `nonfree_pos`: index in `b` of each character in `nonfree_text`;
    - `nonfree_sigs`: `(cost_key, code)` for each distinct non-free cell signature in `b`;
    - `free_sigs`: each distinct `cost_key` among free cells of `b`."""
    nf = [0]
    chars: list[str] = []
    pos: list[int] = []
    nf_map: dict[Cell, str] = {}
    fr_set: dict[Cell, None] = {}
    acc = 0
    for i, c in enumerate(b):
        ck = cost_key(c)
        if c.free:
            nf.append(acc)
            fr_set[ck] = None
        else:
            acc += 1
            nf.append(acc)
            code = nf_map.get(ck)
            if code is None:
                if len(nf_map) >= _SIG_MAX:
                    return None
                code = _sig_code(len(nf_map))
                nf_map[ck] = code
            chars.append(code)
            pos.append(i)
    return nf, "".join(chars), pos, tuple(nf_map.items()), tuple(fr_set)


def _anchor_slices(
    a: list[Cell],
    b: list[Cell],
    k: int,
    index: AnchorIndex | None = None,
    rules: frozenset[str] | None = None,
) -> list[tuple[int, int]] | None:
    """The cell ranges of `b` that hold every window `search(a, b, k)` returns, or None when the gold has too
    few anchors to tell (the group is then searched whole).

    An anchor is a run of gold cells that are `_anchor_letter`s (`_anchor_runs`): the runs are disjoint and no
    two are adjacent. Take any path of the search within `k`. An edit that costs c > 0 touches at most c
    anchors: a substitution, a deletion and an insertion between two of an anchor's cells touch one; a swap
    moves two adjacent letters, so at most one anchor; a deleted word (`bundle`) costs at least one for each
    anchor letter it takes. So among any k + 1 anchors one is untouched: each of its letters meets an output
    cell at cost 0, which is `cost.anchor_equal(g, o, rules)` (`sub(g, o, rules) == 0`), and only free cells
    (inserted for 0) lie between them. The anchor's search below finds every such run. From that run's first
    cell x, the window's start has at most p + k held (not free) cells before x (p gold cells before the
    anchor, each meeting at most one; at most k inserted), and its end at most m - p + k held cells from x on.

    Which k + 1 anchors is free; those found in the fewest places give the smallest ranges. A window's cost
    depends only on the cells it covers (`search` reads nothing outside them), so searching each range alone
    finds exactly the windows the whole group gives, with the same costs."""
    m = len(a)
    runs = _anchor_runs(a, k)
    if len(runs) <= k:
        return None
    if index is None:
        index = _build_anchor_index(b)
        if index is None:
            return None
    if rules is None:
        rules = rules_now()
    nf, nonfree_text, nonfree_pos, nonfree_sigs, free_sigs = index
    nf_matches: dict[Cell, tuple[tuple[Cell, str], ...]] = {}
    fr_matches: dict[Cell, tuple[Cell, ...]] = {}
    for p, n in runs:
        for i in range(p, p + n):
            gk = cost_key(a[i])
            if gk not in nf_matches:
                nf_matches[gk] = tuple(
                    (sig, code) for sig, code in nonfree_sigs if anchor_equal(gk, sig, rules)
                )
                fr_matches[gk] = tuple(sig for sig in free_sigs if anchor_equal(gk, sig, rules))
    found = []  # (where each anchor could match untouched, its start, its length)
    fallback_runs: list[tuple[int, int]] = []
    for p, n in runs:
        gks = [cost_key(a[i]) for i in range(p, p + n)]
        if any(not nf_matches[gk] and not fr_matches[gk] for gk in gks):
            found.append(([], p, n))
        elif all(not fr_matches[gk] for gk in gks):
            code_lists = [[code for _, code in nf_matches[gk]] for gk in gks]
            if all(len(cs) == 1 for cs in code_lists):
                word = "".join(cs[0] for cs in code_lists)
                hits: list[int] = []
                at = nonfree_text.find(word)
                while at >= 0:
                    hits.append(nonfree_pos[at])
                    at = nonfree_text.find(word, at + 1)
            else:
                pattern = "".join(cs[0] if len(cs) == 1 else f"[{''.join(cs)}]" for cs in code_lists)
                hits = [nonfree_pos[h.start()] for h in re.finditer(f"(?={pattern})", nonfree_text)]
            found.append((hits, p, n))
        else:
            fallback_runs.append((p, n))
    if fallback_runs:
        used_nf: dict[Cell, str] = {}
        used_fr: dict[Cell, str] = {}
        for p, n in fallback_runs:
            for i in range(p, p + n):
                gk = cost_key(a[i])
                for sig, _ in nf_matches[gk]:
                    if sig not in used_nf:
                        used_nf[sig] = chr(_KEY_BASE + len(used_nf))
                for sig in fr_matches[gk]:
                    if sig not in used_fr:
                        used_fr[sig] = chr(_FREE_KEY_BASE + len(used_fr))
        if len(used_nf) > 0x18FF or len(used_fr) > 0xFFFD:
            return None
        text = "".join(
            used_fr.get(cost_key(c), _FREE_OTHER) if c.free else used_nf.get(cost_key(c), _OTHER) for c in b
        )
        gap = f"[{_FREE_OTHER}{chr(_FREE_KEY_BASE)}-{chr(_FREE_KEY_BASE + len(used_fr) - 1)}]*"
        for p, n in fallback_runs:
            pieces = []
            for i in range(p, p + n):
                gk = cost_key(a[i])
                chars = "".join(
                    [used_nf[sig] for sig, _ in nf_matches[gk]] + [used_fr[sig] for sig in fr_matches[gk]]
                )
                pieces.append(chars if len(chars) == 1 else f"[{chars}]")
            pattern = gap.join(pieces)
            hits = [h.start() for h in re.finditer(f"(?=(?:{pattern}))", text)]
            found.append((hits, p, n))
    spans: list[tuple[int, int]] = []
    for hits, p, _ in sorted(found, key=lambda f: (len(f[0]), -f[2], f[1]))[: k + 1]:
        before, after = p + k, m - p + k
        for x in hits:
            lo = bisect.bisect_left(nf, nf[x] - before)
            hi = bisect.bisect_right(nf, nf[x] + after) - 1
            spans.append((lo, hi))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in spans:
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def _group_triples(
    a: list[Cell],
    b: list[Cell],
    k: int,
    osa: bool,
    rules: frozenset[str],
    index: AnchorIndex | None = None,
) -> tuple[list[tuple[int, int, int]], bool]:
    """`search(a, b, k)` of one cell group, and whether it was read in slices (`_anchor_slices`): the same
    windows and costs, in slice order rather than the order of the whole search."""
    if len(b) >= _SLICE_MIN_CELLS and equiv.current() is None:
        slices = _anchor_slices(a, b, k, index=index, rules=rules)
        if slices is not None and sum(hi - lo for lo, hi in slices) <= _SLICE_MAX_SHARE * len(b):
            triples = []
            for lo, hi in slices:
                part = search(a, b[lo:hi], k, whole=False, osa=osa, rules=rules)
                triples += [(lo + s, lo + e, c) for s, e, c in part]
            return triples, True
    return search(a, b, k, whole=False, osa=osa, rules=rules), False


def _ties(placed: list[tuple[tuple, Window]]) -> bool:
    """Whether the windows of one group leave a choice to the order they come in: an identity with two windows
    at its lowest cost (`collect_windows` keeps the first), or two identities over the same tokens (the sort
    by tokens keeps them in the order they were found)."""
    best: dict[tuple, int] = {}
    count: dict[tuple, int] = {}
    for key, w in placed:
        if key not in best or w.cost < best[key]:
            best[key], count[key] = w.cost, 1
        elif w.cost == best[key]:
            count[key] += 1
    if any(n > 1 for n in count.values()):
        return True
    spans = [(key[0], key[1]) for key in best]
    return len(set(spans)) != len(spans)


def collect_windows(
    a: list[Cell],
    b: list[Cell],
    out: list[Token],
    k: int,
    whole: bool,
    rules: frozenset[str],
    ok: Callable[[Window], bool] | None = None,
) -> dict[tuple, Window]:
    """The cheapest window of each identity (the content tokens it covers; inside a word, also where its first
    and last letters sit), searched in each cell group of `b` alone. A long group may be read in slices
    (`_anchor_slices`), which finds the same windows; where the order they come in could then pick another
    of two equal windows (`_ties`), the group is searched whole instead, so the result is the same.

    With `ok` (a caller that needs to know only whether a window passes it) the search stops at the first
    window of a group read whole that costs nothing (no window is cheaper) and passes `ok`: the dict then
    holds that window, and the windows found before it."""
    found: dict[tuple[int, int], Window] = {}
    osa = "osa" in rules
    bounds = getattr(b, "group_bounds", None)
    if bounds is None:
        bounds = [0]
        for x in range(1, len(b)):
            if b[x].group != b[x - 1].group:
                bounds.append(x)
        bounds.append(len(b))
        if hasattr(b, "group_bounds"):
            b.group_bounds = bounds
    has_idx = hasattr(b, "anchor_indices")
    for lo, hi in zip(bounds, bounds[1:], strict=False):
        group = b if (lo == 0 and hi == len(b)) else b[lo:hi]
        idx = None
        if has_idx and len(group) >= _SLICE_MIN_CELLS and equiv.current() is None:
            cache = b.anchor_indices
            if cache is None:
                cache = b.anchor_indices = {}
            if (lo, hi) not in cache:
                cache[(lo, hi)] = _build_anchor_index(group)
            idx = cache[(lo, hi)]
        triples, sliced = _group_triples(a, group, k, osa, rules, index=idx)
        if ok is not None and not sliced:
            for key, w in _place_iter(triples, lo, b, out):
                old = found.get(key)
                if old is None or w.cost < old.cost:
                    found[key] = w
                    if w.cost == 0 and ok(w):
                        return found
            continue
        placed = _place(triples, lo, b, out)
        if sliced and _ties(placed):
            placed = _place(search(a, group, k, whole=False, osa=osa, rules=rules), lo, b, out)
        for key, w in placed:
            old = found.get(key)
            if old is None or w.cost < old.cost:
                found[key] = w
    return found


def substring_within(needle: str, haystack: str, k: int) -> bool:
    """Whether `needle` is within `k` character edits (insert, delete, substitute) of some substring of
    `haystack`, computed by the chain's one edit-distance dynamic program (`search`)."""
    if k < 0:
        return False
    if len(needle) <= k:
        return True
    if not haystack:
        return False
    a = [Cell(ch, "c", i, True, True, False, 0) for i, ch in enumerate(needle)]
    b = [Cell(ch, "c", i, True, True, False, 0) for i, ch in enumerate(haystack)]
    return bool(search(a, b, k, whole=False, osa=False, rules=frozenset()))


def _place(
    triples: list[tuple[int, int, int]],
    lo: int,
    b: list[Cell],
    out: list[Token],
) -> list[tuple[tuple, Window]]:
    """Each (start, end, cost) of a group's search as its window and the identity it is kept under, in order;
    a window that holds no content is left out."""
    return list(_place_iter(triples, lo, b, out))


def _place_iter(
    triples: list[tuple[int, int, int]],
    lo: int,
    b: list[Cell],
    out: list[Token],
) -> Iterator[tuple[tuple, Window]]:
    """`_place`, one window at a time."""
    for s, e, cost in triples:
        toks = [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls in CONTENT]
        toks = toks or [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK]
        have = frozenset(toks)
        if toks and all(b[x].free for x in range(lo + s, lo + e) if b[x].tok in have):
            # the content of the window is free marks alone (a raised run) and it matches a Mark (a gold
            # `[25]`): the Mark is a token of it, else the run is counted beside the Mark
            marks = [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK and not b[x].free]
            if marks and marks[-1] > toks[-1]:
                toks = [*toks, marks[-1]]
            if marks and marks[0] < toks[0]:
                toks = [marks[0], *toks]
        if not toks:
            continue
        w = Window(toks[0], toks[-1], cost, lo + s, lo + e)
        # a window that starts or ends inside a word (glued words) is told apart by where it sits
        inside = (lo + s > 0 and b[lo + s - 1].tok == b[lo + s].tok) or (
            lo + e < len(b) and b[lo + e - 1].tok == b[lo + e].tok
        )
        if inside:  # where its first and last letters sit, whatever spaces the window also holds
            body = [x for x in range(lo + s, lo + e) if b[x].kind not in ("s", "b")]
            if not body:
                continue  # a window of blanks alone inside one token holds no content
            key = (w.first, w.last, body[0], body[-1])
        else:
            key = (w.first, w.last)
        yield key, w


# ------------------------------------------------------------------------------- the Mark law (via `search`)
def _line_seam(out: list[Token], y: int) -> bool:
    """A `<br>` between two tokens of one block (a block break is no line seam)."""
    return out[y].cls == BREAK and 0 < y < len(out) - 1 and out[y - 1].block == out[y + 1].block


def _spelled_cells(cs: list[Cell]) -> list[Cell]:
    return [c._replace(sym=equiv.spelled(c.sym)) for c in cs]


def _min_whole_cost(a: list[Cell], b: list[Cell], bound: int, osa: bool, rules: frozenset[str]) -> int:
    """Minimum alignment cost of `a` against `b` (within `bound`, else `INF`) via the one edit distance
    `search`."""
    if not a:
        cost = sum(0 if c.free else (INF if c.kind in EXACT or c.glue else 1) for c in b)
        return cost if cost <= bound else INF
    got = search(a, b, bound, whole=True, osa=osa, rules=rules, word_del_blank=True)
    return min((c for _, _, c in got), default=INF)


class _MarkFit:
    """Per-(gold, out, point, rules, equiv) cache for `marks_agree`, pricing every alignment through
    `search`."""

    def __init__(self, gold: list[Token], out: list[Token], point: str) -> None:
        self.rules = rules_now()
        self.osa = "osa" in self.rules
        self.gold, self.out = gold, out
        self.g = cells(gold, point, gold=True)
        self.g_base = _spelled_cells(self.g) if equiv.current() is not None else self.g
        g_tok = [c.tok for c in self.g]
        letters = [x for x, c in enumerate(self.g) if not c.sym.isspace()]
        self.spans: list[tuple[int, int | None, list[str]]] = []
        key_of: dict[tuple[int, int | None], int] = {}
        for x, t in enumerate(gold):
            if t.cls == MARK and t.text.startswith("["):
                p = bisect.bisect_left(g_tok, x)
                left = bisect.bisect_left(letters, p) - 1
                lc = letters[left] if left >= 0 else -1
                rc = letters[left + 1] if left + 1 < len(letters) else None
                sid = key_of.get((lc, rc))
                if sid is None:
                    sid = key_of[(lc, rc)] = len(self.spans)
                    self.spans.append((lc, rc, []))
                self.spans[sid][2].append(mark_text(t))
        self.spans.sort(key=lambda s: (s[0], -1 if s[1] is None else s[1]))
        self.anchors = {lc for lc, _, _ in self.spans if lc >= 0} | {
            rc for _, rc, _ in self.spans if rc is not None
        }
        self.g_anc = [c._replace(role=INF) if i in self.anchors else c for i, c in enumerate(self.g)]
        self.g_anc_base = _spelled_cells(self.g_anc) if equiv.current() is not None else self.g_anc
        self.all_w = cells(out, point, gold=False)
        self.groups: dict[int | None, tuple] = {}
        self.results: dict[tuple, bool] = {}
        self.paths: dict[tuple, bool] = {}
        self.good: set[tuple] = set()

    def group(self, key: int | None) -> tuple:
        got = self.groups.get(key)
        if got is None:
            out = self.out
            wc = self.all_w if key is None else [c for c in self.all_w if c.group == key]
            if wc:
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
                        o_marks.append((mark_text(out[x]), q, x))
                wc_base = _spelled_cells(wc) if equiv.current() is not None else wc
            else:
                ins, o_marks, toks, wc_base = [], [], [], []
            got = self.groups[key] = (wc, wc_base, ins, o_marks, toks)
        return got


_MARK_FITS: dict[tuple, _MarkFit] = {}


def _mark_fit_for(gold: list[Token], out: list[Token], point: str) -> _MarkFit:
    key = (tuple(map(id, gold)), tuple(map(id, out)), point, rules_now(), equiv.key())
    fit = _MARK_FITS.get(key)
    if fit is None:
        if len(_MARK_FITS) >= 8:
            _MARK_FITS.pop(next(iter(_MARK_FITS)))
        fit = _MARK_FITS[key] = _MarkFit(gold, out, point)
    return fit


def marks_agree(gold: list[Token], out: list[Token], w: Window, k: int = 0, point: str = CASED) -> bool:
    """The Mark law, priced by the chain's one edit distance (`search`): when the gold has bracket Marks
    (`[12]`), some candidate window around `w` within `k` edits has a minimum-cost alignment that places
    each gold Mark's gap over a paired output Mark of the same text in order."""
    if not any(t.cls == MARK and t.text.startswith("[") for t in gold):
        return True
    lo, hi = w.first, w.last
    while lo > 0 and (out[lo - 1].cls in (MARK, SPACE) or _line_seam(out, lo - 1)):
        lo -= 1
    while hi + 1 < len(out) and (out[hi + 1].cls in (MARK, SPACE) or _line_seam(out, hi + 1)):
        hi += 1
    fit = _mark_fit_for(gold, out, point)
    all_w = fit.all_w
    first_tok = bisect.bisect_left([c.tok for c in all_w], lo)
    last_tok = bisect.bisect_right([c.tok for c in all_w], hi)
    inner = list(range(first_tok, last_tok)) if first_tok < last_tok else []
    if inner:
        lead = next((n for n, x in enumerate(inner) if not all_w[x].sym.isspace()), 0)
        inner = inner[lead:]
        gkey: int | None = all_w[inner[0]].group
        inner = [x for x in inner if all_w[x].group == gkey]
        wc, wc_base, ins, o_marks, toks = fit.group(gkey)
        first = wc.index(all_w[inner[0]])
        end = first + len(inner)
    else:
        gkey = None
        wc, wc_base, ins, o_marks, toks = fit.group(None)
        first = end = bisect.bisect_left(toks, lo)
    memo_key = (gkey, first, end, k)
    got = fit.results.get(memo_key)
    if got is None:
        got = fit.results[memo_key] = bool(wc) and _mark_fit_search(
            fit,
            gkey,
            wc,
            wc_base,
            ins,
            o_marks,
            toks,
            first,
            end,
            k,
        )
    return got


def _mark_fit_search(
    fit: _MarkFit,
    gkey,
    wc,
    wc_base,
    ins,
    o_marks,
    toks,
    first: int,
    end: int,
    k: int,
) -> bool:
    n, m = len(fit.g), len(wc)
    out = fit.out
    declared = equiv.current() is not None
    bound = k + n if declared else k
    osa, rules = fit.osa, fit.rules

    open_sp = {c.tok for c in wc if c.kind == "s" and c.start}
    close_sp = {c.tok for c in wc if c.kind == "s" and c.end}

    def bare(lo_: int, hi_: int, edge_sp: set[int]) -> bool:
        return all(
            out[y].cls == MARK or (out[y].cls == SPACE and y not in edge_sp) or _line_seam(out, y)
            for y in range(lo_, hi_)
        )

    run_memo: dict[tuple[int, int, int, int, int], bool] = {}

    def run_ok(p: int, s: int, e: int, c0: int, c1: int) -> bool:
        key = (p, s, e, c0, c1)
        if key not in run_memo:
            texts = fit.spans[p][2]
            at = 0
            for text, q, x in o_marks:
                inside = (
                    c0 < q < c1
                    or (q <= c0 < m and bare(x + 1, toks[c0], open_sp))
                    or (1 <= c1 <= q and bare(toks[c1 - 1] + 1, x, close_sp))
                )
                if inside and s <= min(max(q, c0), c1) <= e and at < len(texts) and text == texts[at]:
                    at += 1
            run_memo[key] = at == len(texts)
        return run_memo[key]

    while first < end and wc[first].sym.isspace():
        first += 1
    while end > first and wc[end - 1].sym.isspace():
        end -= 1

    def starts() -> list[int]:
        out_c, c0, spent = [first], first, 0
        while c0 > 0 and spent <= n + k:
            c0 -= 1
            spent += 1 if ins[c0] else 0
            if wc[c0].start and (not wc[c0].sym.isspace() or wc[c0].kind == "s"):
                out_c.append(c0)
        return out_c

    def ends() -> list[int]:
        out_c, c1, spent = [end], end, 0
        while c1 < m and spent <= n + k:
            spent += 1 if ins[c1] else 0
            c1 += 1
            if wc[c1 - 1].end and (not wc[c1 - 1].sym.isspace() or wc[c1 - 1].kind == "s"):
                out_c.append(c1)
        return out_c

    cand_ends = sorted(ends(), key=lambda c: (abs(c - end), c))
    cand_starts = starts()
    starts_set, ends_set = set(cand_starts), set(cand_ends)
    if any(c0 in starts_set and c1 in ends_set for (g_, c0, c1, k_) in fit.good if g_ == gkey and k_ == k):
        return True

    seg_cache: dict[tuple[bool, int, int, int, int], int] = {}

    def seg_cost(use_base: bool, gi: int, gj: int, bi: int, bj: int, lim: int) -> int:
        if lim < 0:
            return INF
        ckey = (use_base, gi, gj, bi, bj)
        cached = seg_cache.get(ckey)
        if cached is not None:
            return cached if cached <= lim else INF
        ga = (fit.g_anc_base if use_base else fit.g_anc)[gi:gj]
        gb = (wc_base if use_base else wc)[bi:bj]
        val = _min_whole_cost(ga, gb, bound, osa, rules)
        seg_cache[ckey] = val
        return val if val <= lim else INF

    def window_keeps_marks(c0: int, c1: int) -> bool:
        best = _min_whole_cost(fit.g_base, wc_base[c0:c1], bound, osa, rules)
        if best > bound:
            return False
        if declared and _min_whole_cost(fit.g, wc[c0:c1], k, osa, rules) > k:
            return False
        spans = fit.spans

        def dfs(si: int, gi: int, bi: int, base_rem: int, paid_rem: int) -> bool:
            if si == len(spans):
                bc = seg_cost(True, gi, n, bi, c1, base_rem)
                if bc != base_rem:
                    return False
                if not declared:
                    return True
                return seg_cost(False, gi, n, bi, c1, paid_rem) <= paid_rem
            lc, rc, _ = spans[si]
            left_ends = [bi] if lc < 0 else range(bi + 1, c1 + 1)
            for b_gap_lo in left_ends:
                if lc >= 0:
                    bc_l = seg_cost(True, gi, lc + 1, bi, b_gap_lo, base_rem)
                    if bc_l > base_rem:
                        continue
                    pc_l = seg_cost(False, gi, lc + 1, bi, b_gap_lo, paid_rem) if declared else bc_l
                    if pc_l > paid_rem:
                        continue
                else:
                    bc_l = pc_l = 0
                if rc is None:
                    if not run_ok(si, b_gap_lo, c1, c0, c1):
                        continue
                    bc_g = seg_cost(True, lc + 1, n, b_gap_lo, c1, base_rem - bc_l)
                    if bc_g != base_rem - bc_l:
                        continue
                    if not declared:
                        return True
                    if seg_cost(False, lc + 1, n, b_gap_lo, c1, paid_rem - pc_l) <= paid_rem - pc_l:
                        return True
                else:
                    for b_gap_hi in range(b_gap_lo, c1):
                        if not run_ok(si, b_gap_lo, b_gap_hi, c0, c1):
                            continue
                        bc_g = seg_cost(True, lc + 1, rc, b_gap_lo, b_gap_hi, base_rem - bc_l)
                        if bc_g > base_rem - bc_l:
                            continue
                        pc_g = (
                            seg_cost(False, lc + 1, rc, b_gap_lo, b_gap_hi, paid_rem - pc_l)
                            if declared
                            else bc_g
                        )
                        if pc_g > paid_rem - pc_l:
                            continue
                        if dfs(si + 1, rc, b_gap_hi, base_rem - bc_l - bc_g, paid_rem - pc_l - pc_g):
                            return True
            return False

        return dfs(0, 0, c0, best, k)

    for c0 in cand_starts:
        for c1 in cand_ends:
            if c1 < c0:
                continue
            pkey = (gkey, c0, c1, k)
            ok = fit.paths.get(pkey)
            if ok is None:
                ok = fit.paths[pkey] = window_keeps_marks(c0, c1)
            if ok:
                fit.good.add(pkey)
                return True
    return False
