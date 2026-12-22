"""The window search: the sparse edit-distance rows of the gold's cells against the output's cells, and the
windows it yields.

`search` is the one dynamic program (OSA over cells, an exact cell touched by no edit, a deleted gold word
priced as a bundle); `_Rows` holds its row transitions and the deterministic count of relaxations the work
budget reads; `collect_windows` runs it in each cell group of the output and keeps the cheapest window of
each identity. `windows.windows` decides what to search and filters the result.
"""

import bisect
from array import array
from collections.abc import Callable, Iterator

from .. import work
from . import equiv
from .cell_build.cell import EXACT, Cell
from .core import INF, Window
from .readings import PAGE_RUN
from .cost import open_edges
from .cost import GOLD, PAGE, anchor_equal, capital_i_for, cost_key, free_for, sub
from ..reading import fold
from ..reading.reader import BREAK, BULLET, CONTENT, MARK, QTY, SPACE, SYM, Token
from omni_parse_bench.reading.classes import (
    DOTLESS_I,
    FOOTNOTE_MARKS,
    HYPHENS,
    SYMBOL_BULLETS,
    VOWEL_MARKS,
    is_currency_symbol,
    script_digit_plain,
)
from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import content_cells

Row = dict[int, dict[int, int]]


# the kinds of cell that are a blank, a break or a wrap: what a token's atom keeps out of itself
BLANKS = ("s", "e", "b", "w")


def _gone(spec: bool, g: Cell) -> int:
    """What deleting the gold's cell `g` costs: INF when no edit touches it."""
    if g.role:
        return g.role
    # a gold Mark is protected, and so is a gold's raised or lowered digit (a digit no budget deletes)
    return (
        INF
        if g.kind in EXACT
        or g.glue
        or (spec and g.kind == "m" and not ucd.isspace(g.sym))
        or (spec and g.kind in ("g", "z") and script_digit_plain(g.sym) is not None)
        else (0 if free_for(GOLD, g) else 1)
    )


delete_cost = _gone  # what deleting a gold cell costs, read by the guards' exact local alignment

# `Cell.bond` values at the seam of a number and its glued letters: a blank across it is one edit
_SEAMS = frozenset({"w", "wq"})

# A window takes in at most this many free cells (blanks, breaks, raised marks) in a row between two cells it
# matches or starts and ends on: a longer run is a wall the claim is not found across (law `free_run`).
FREE_RUN = 64

# A window that is not the whole unit starts on the cell it first matches or at most this many free cells
# before it: a window that opens on more of them reads the same text (law `free_run`).
LEADING_FREE = 3


def _optional_run_ends(b: list[Cell]) -> list[int]:
    """For every cell index `j` in a contiguous run of `optional` cells, return the exclusive end index
    of that run (0 when `b[j]` is not optional). One jump edge per contiguous optional run keeps search
    work `O((m + 1) * (n + 1))` for optional runs of any length."""
    n = len(b)
    ends = [0] * n
    i = n - 1
    while i >= 0:
        if b[i].optional:
            end = i + 1
            while i > 0 and b[i - 1].optional and b[i].tail:
                i -= 1
            for x in range(i, end):
                ends[x] = end
        i -= 1
    return ends


class _Rows:
    """The search's row transitions over the output's cells `b`: a relaxation (counted, the deterministic
    measure of the search's work) and the insertions of the output's cells along a row."""

    def __init__(
        self,
        b: list[Cell],
        k: int,
        spec_ins: bool,
        flags=None,
        unit: int = 1,
        width: int = 0,
        m: int = 0,
        early_exit: Callable[[int, int], bool] | None = None,
    ) -> None:
        # (with `unit` above 1 a cost is held as `unit * cost + the start's rank`: see `search`, `best_start`)
        self.b, self.spec_ins = b, spec_ins
        self.k, self.unit, self.width = k * unit + unit - 1, unit, width
        self.flags = flags  # the window filters as a state the rows carry (`flags.Flags`), or None
        self.opt_end = _optional_run_ends(b)
        forks = getattr(b, "forks", ())
        self.fork_start = {s0: mid for s0, mid, _ in forks}
        self.fork_exit = {mid: end for _, mid, end in forks}
        self.states = 0
        self.m = m
        self.bound = work.BOUNDS["states_per_cell_pair"] * (m + 1) * (len(b) + 1)
        self.early_exit = early_exit
        self.final_row = False
        self.hit: tuple[int, int, int] | None = None

    def _over_bound(self) -> None:
        work.add("search_states", self.states)
        raise work.WorkBoundExceeded(
            f"search work over its bound: {self.states} states for {self.m} x {len(self.b)} cells"
        )

    def _check_hit(self, j: int, st: int, c: int) -> bool:
        if (
            self.final_row
            and self.early_exit is not None
            and j not in self.fork_exit
            and (j == 0 or self.b[j - 1].end)
            and self.early_exit(st, c)
        ):
            self.hit = (st, j, c)
            return True
        return False

    def over(self, c: int, inc: int) -> bool:
        """Whether taking `inc` more of cost leaves the budget (`width`: the cost is the low part of `c`)."""
        return (c % self.width) + inc > self.k if self.width else c + inc > self.k

    def relax(self, row: Row, j: int, c: int, st: int) -> None:
        self.states += 1
        if self.states > self.bound:
            self._over_bound()
        d = row.setdefault(j, {})
        if c < d.get(st, INF):
            d[st] = c
            self._check_hit(j, st, c)

    def _apply_forks(self, row: Row) -> None:
        """Apply 2-way site fork jumps on `b`: exit Branch A (`mid -> end`) without falling into Branch B,
        and fork `s0 -> mid` to enter Branch B."""
        if not self.fork_start:
            return
        fl = self.flags
        for mid, end in self.fork_exit.items():
            if mid in row:
                moved = row.pop(mid)
                d = row.setdefault(end, {})
                for st, c in moved.items():
                    self.states += 1
                    if self.states > self.bound:
                        self._over_bound()
                    if fl is not None:
                        st = fl.take_run(st, mid, end)  # the cells of the branch left are in the window
                    if c < d.get(st, INF):
                        d[st] = c
                        if self._check_hit(end, st, c):
                            return
        for s0, mid in self.fork_start.items():
            if s0 in row:
                d = row.setdefault(mid, {})
                for st, c in list(row[s0].items()):
                    self.states += 1
                    if self.states > self.bound:
                        self._over_bound()
                    if fl is not None:
                        st = fl.take_run(st, s0, mid)
                    if c < d.get(st, INF):
                        d[st] = c
                        if self._check_hit(mid, st, c):
                            return

    def close(
        self,
        row: Row,
        cap: int = 0,
        whole_run: bool = True,
        bonded: bool | str = False,
        atom_end: bool = False,
    ) -> None:
        """Insertions of the output's cells along the row; at most `cap` non-optional free cells in a row
        (`FREE_RUN` if 0), while each contiguous optional run is traversed via one O(1) jump edge."""
        self._apply_forks(row)
        if self.hit is not None:
            return
        cap = cap or FREE_RUN
        b, n, spec_ins, opt_end = self.b, len(self.b), self.spec_ins, self.opt_end
        fl, unit, bound = self.flags, self.unit, self.bound
        # An insertion run starts from entry states only, so free-cell counts stay bounded.
        written: dict[tuple[int, int], int] = {}  # (offset, start) the run wrote: what it held (INF: none)
        crossed: set[tuple[int, int, int]] = set()
        for j0 in sorted(row):
            for st, c0 in list(row[j0].items()):
                if written and (was := written.get((j0, st))) is not None:
                    if was == INF:
                        continue
                    c0 = was
                if self._check_hit(j0, st, c0):
                    return
                j, c = j0, c0
                cur = st  # the state the cells taken along the run have made of `st`
                free = 0  # the non-optional free cells this insertion run has taken in a row
                while j < n:
                    # Note: a later cell of a raised run is free only inserted with the run (`Cell.tail`)
                    gratis = free_for(PAGE, b[j]) and not (b[j].tail and j == j0)
                    if gratis and b[j].optional and free + (end := opt_end[j]) - j >= cap:
                        # One O(1) jump edge across a long contiguous optional run (any length L).
                        if fl is not None:
                            cur = fl.take_run(cur, j, end)
                        j = end  # (an optional run is no free cell: the count of the others stays)
                        self.states += 1
                        if self.states > bound:
                            self._over_bound()
                        if whole_run and j < n and b[j].tail:
                            continue
                        d = row.setdefault(j, {})
                        held = d.get(cur, INF)
                        if held <= c:
                            break
                        written.setdefault((j, cur), held)
                        d[cur] = c
                        if self._check_hit(j, cur, c):
                            return
                        continue
                    if gratis:
                        free += 1
                        if free > cap:
                            break
                    else:
                        if bonded and (
                            bonded == "q"
                            or (b[j].kind in BLANKS and bonded not in _SEAMS)
                            or (b[j].kind not in BLANKS and (bonded == "wq" or b[j].sym not in HYPHENS))
                        ):
                            # inside one token only a code's hyphen goes (a quantity's digits: no cell); at
                            # the seam of a number and its glued letters a blank goes for one edit
                            break
                        if atom_end and b[j].kind == "c" and ucd.isalpha(b[j].sym[:1]):
                            break  # no letter joins a glued run of the gold: atoms compare whole (rule B)
                        free = 0
                    inc = (
                        0
                        if gratis
                        else (
                            INF
                            if b[j].kind in EXACT
                            or (
                                b[j].glue
                                and not (b[j].kind == "y" and b[j].between and not b[j].touch and spec_ins)
                            )
                            else unit
                        )
                    )
                    if self.over(c, inc):
                        break
                    c += inc
                    if fl is not None:
                        cur = fl.take(cur, j)
                    j += 1
                    self.states += 1
                    if self.states > bound:
                        self._over_bound()
                    if whole_run and j < n and b[j].tail:
                        # a raised run is inserted whole: no state stops inside it (`Cell.tail`); a walk that
                        # meets a cell inside it, at a cost another walk of this state met it at, ends there
                        if (j, st, c) in crossed:
                            break
                        crossed.add((j, st, c))
                        continue
                    d = row.setdefault(j, {})
                    held = d.get(cur, INF)
                    if held <= c:
                        break
                    written.setdefault((j, cur), held)
                    d[cur] = c
                    if self._check_hit(j, cur, c):
                        return
        self._apply_forks(row)


def _gone_run(flags, st: int, lo: int, hi: int, j: int) -> int | None:
    """The state once the gold's cells `lo` up to `hi` are deleted at the output position `j`."""
    if flags is None:
        return st
    for i in range(lo, hi):
        st = flags.consume(st, i, j, None)
        if st is None:
            return None
    return st


_RUN_MIN, _RUN_MAX = (
    2,
    3,
)  # a cell's key spells 2 or 3 letters; a run of 1 to 3 cells spells it (law: a fold never
# changes how many cells a page has)


def _single(c: Cell) -> bool:
    return c.kind == "c" and len(c.sym) == 1 and not c.glue


def _spells(key: Cell, run: list[Cell]) -> bool:
    """Whether the single-letter cells `run` spell the key of the cell `key`."""
    return all(_single(c) for c in run) and "".join(c.sym for c in run) == key.sym


def _take_aligned(flags, st: int, i0: int, j: int, r: int) -> int | None:
    """The state after the gold's cell `i0` is aligned with the page's cells `j` to `j + r`."""
    if flags is None:
        return st
    st = flags.consume(st, i0, j, j, True)
    return None if st is None else flags.take_run(st, j + 1, j + r)


def _spend_run(flags, st: int, lo: int, hi: int, j: int) -> int | None:
    """The state after the gold's cells `lo` up to `hi` are aligned with the page's one cell `j`."""
    if flags is None:
        return st
    st = flags.consume(st, lo, j, j, True)
    for x in range(lo + 1, hi):
        if st is None:
            return None
        st = flags.consume(st, x, j + 1, None, True)
    return st


def _swappable(c: Cell) -> bool:
    """A gold letter an adjacent swap may move: a plain letter, or a later letter of a word glued after digits
    (kind `y` not glued: only the digit run and the letter touching it are protected). The page's
    letters carry no protection of their own: the swap moves them with the gold's."""
    return (c.kind == "c" and not c.glue) or (c.kind == "y" and not c.glue)


def _swappable_pair(c1: Cell, c2: Cell) -> bool:
    """Two adjacent cells an edit may swap: two swappable letters, or a currency sign (`q`) adjacent to
    its number (`n`) on the same token (`5€` vs `€5` at Id)."""
    if _swappable(c1) and _swappable(c2):
        return True
    return (
        c1.tok == c2.tok
        and {c1.kind, c2.kind} == {"q", "n"}
        and is_currency_symbol(c1.sym if c1.kind == "q" else c2.sym)
    )


_FOOTNOTE_MARKS = frozenset(FOOTNOTE_MARKS)  # * † ‡ § ¶


def _whole_run(g: Cell, nxt: Cell | None = None) -> bool:
    """Whether the output's raised run is one atom beside the gold cell `g` (`nxt` the gold cell after it):
    it is, except where the gold has plain footnote marks (1 to 3 of `† ‡ * § ¶`, marks under
    present-text.md): a part of a raised run of marks meets those (`178.3**` is found in
    `178.3 <sup>***</sup>`). A gold of digits or letters meets a raised run whole or not at all
    (`Quartile2` is not found in `Quartile<sup>e2</sup>`)."""
    return g.sym not in _FOOTNOTE_MARKS and (nxt is None or nxt.sym not in _FOOTNOTE_MARKS)


def _k0_apply_forks(
    r: dict[int, dict[int, None]],
    fork_b_start: dict[int, int],
    fork_b_exit: dict[int, int],
) -> int:
    if not fork_b_start:
        return 0
    added = 0
    for mid, end in fork_b_exit.items():
        if mid in r:
            moved = r.pop(mid)
            r.setdefault(end, {}).update(moved)
            added += len(moved)
    for s0, mid in fork_b_start.items():
        if s0 in r:
            r.setdefault(mid, {}).update(r[s0])
            added += len(r[s0])
    return added


def _k0_close(
    r: dict[int, dict[int, None]],
    b: list[Cell],
    opt_end: list[int],
    fork_b_start: dict[int, int],
    fork_b_exit: dict[int, int],
    cap: int,
    whole_run: bool = True,
    states: int = 0,
    bound: int | None = None,
    m: int = 0,
) -> int:
    n = len(b)
    states += _k0_apply_forks(r, fork_b_start, fork_b_exit)
    if bound is not None and states > bound:
        work.add("search_states", states)
        raise work.WorkBoundExceeded(f"search work over its bound: {states} states for {m} x {n} cells")
    written: set[tuple[int, int]] = set()
    crossed: set[tuple[int, int]] = set()
    for j0 in sorted(r):
        if j0 >= n or not free_for(PAGE, b[j0]):
            continue
        for st in list(r[j0]):
            if written and (j0, st) in written:
                continue
            j, free = j0, 0
            while j < n:
                bj = b[j]
                if not (free_for(PAGE, bj) and not (bj.tail and j == j0)):
                    break
                if bj.optional and free + (end := opt_end[j]) - j >= cap:
                    j = end
                    states += 1
                else:
                    free += 1
                    if free > cap:
                        break
                    j += 1
                    states += 1
                if bound is not None and states > bound:
                    work.add("search_states", states)
                    raise work.WorkBoundExceeded(
                        f"search work over its bound: {states} states for {m} x {n} cells"
                    )
                if whole_run and j < n and b[j].tail:
                    if (j, st) in crossed:
                        break
                    crossed.add((j, st))
                    continue
                d = r.get(j)
                if d is None:
                    r[j] = {st: None}
                    written.add((j, st))
                elif st in d:
                    break
                else:
                    d[st] = None
                    written.add((j, st))
    states += _k0_apply_forks(r, fork_b_start, fork_b_exit)
    if bound is not None and states > bound:
        work.add("search_states", states)
        raise work.WorkBoundExceeded(f"search work over its bound: {states} states for {m} x {n} cells")
    return states


def _k0_step(
    a: list[Cell],
    b: list[Cell],
    i: int,
    row: dict[int, dict[int, None]],
    history: list[dict[int, dict[int, None]]],
    space_charged: bool,
    sub_fn: Callable[[Cell, Cell, bool], int] = sub,
) -> tuple[dict[int, dict[int, None]], int]:
    n = len(b)
    g = a[i]
    states = 0
    dg0 = _gone(True, g) == 0
    g_plain_c = (
        g.kind == "c"
        and not (g.caps or g.apart or g.glue or capital_i_for(GOLD, g))
        and type(g.sym) is str
        and g.sym != DOTLESS_I
        and not fold.is_enclosed_numeral(g.sym)
        and not any(c in VOWEL_MARKS for c in g.sym)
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
            if g_plain_c and bj.kind == "c" and not (bj.apart or bj.glue or bj.marker):
                sub0 = g_sym == bj.sym or (bool(bj.caps) and sub_fn(g, bj, space_charged) == 0)
            else:
                sub0 = sub_fn(g, bj, space_charged) == 0
            if sub0:
                states += len(d)
                nd = new.get(j + 1)
                if nd is None:
                    new[j + 1] = dict(d)
                else:
                    nd.update(d)
    if _RUN_MIN <= len(g_sym) <= _RUN_MAX and g.kind == "c":
        for j, d in row.items():
            for r in range(2, _RUN_MAX + 1):
                if j + r <= n and _spells(g, b[j : j + r]):
                    states += len(d)
                    new.setdefault(j + r, {}).update(d)
    for r in range(2, min(_RUN_MAX, i + 1) + 1):
        if all(_single(a[x]) for x in range(i + 1 - r, i + 1)):
            for j, d in history[i + 1 - r].items():
                if (
                    j < n
                    and _RUN_MIN <= len(b[j].sym) <= _RUN_MAX
                    and b[j].kind == "c"
                    and _spells(b[j], a[i + 1 - r : i + 1])
                ):
                    states += len(d)
                    new.setdefault(j + 1, {}).update(d)
    return new, states


def _search_k0(
    a: list[Cell],
    b: list[Cell],
    *,
    whole: bool,
    space_charged: bool = True,
    sub_fn: Callable[[Cell, Cell, bool], int] = sub,
) -> list[tuple[int, int, int]]:
    """Exact fast path of `search` for `k == 0` when no 0-cost bundle deletion can fire."""
    m, n = len(a), len(b)
    row: dict[int, dict[int, None]] = {}
    if whole:
        row[0] = {0: None}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: None}

    opt_end = _optional_run_ends(b)
    forks_b = getattr(b, "forks", ())
    fork_b_start = {s0: mid for s0, mid, _ in forks_b}
    fork_b_exit = {mid: end for _, mid, end in forks_b}
    forks_a = getattr(a, "forks", ())
    fork_a_start = {s0: mid for s0, mid, _ in forks_a}
    fork_a_mid = {mid: end for _, mid, end in forks_a}

    bound = work.BOUNDS["states_per_cell_pair"] * (m + 1) * (n + 1)
    states = _k0_close(
        row,
        b,
        opt_end,
        fork_b_start,
        fork_b_exit,
        FREE_RUN if whole else LEADING_FREE,
        states=0,
        bound=bound,
        m=m,
    )
    history: list[dict[int, dict[int, None]]] = []
    saved_a_mid: dict[int, dict[int, dict[int, None]]] = {}
    saved_a_end: dict[int, dict[int, dict[int, None]]] = {}
    for i in range(m):
        if i in fork_a_start:
            saved_a_mid[fork_a_start[i]] = {j: dict(d) for j, d in row.items()}
        if i in fork_a_mid:
            saved_a_end[fork_a_mid[i]] = row
            row = saved_a_mid.pop(i)
        g = a[i]
        history.append(row)
        new, step_states = _k0_step(a, b, i, row, history, space_charged, sub_fn=sub_fn)
        states += step_states
        if states > bound:
            work.add("search_states", states)
            raise work.WorkBoundExceeded(f"search work over its bound: {states} states for {m} x {n} cells")
        states = _k0_close(
            new,
            b,
            opt_end,
            fork_b_start,
            fork_b_exit,
            FREE_RUN,
            _whole_run(g, a[i + 1] if i + 1 < m else None),
            states=states,
            bound=bound,
            m=m,
        )
        if (i + 1) in saved_a_end:
            for j, d in saved_a_end.pop(i + 1).items():
                nd = new.get(j)
                if nd is None:
                    new[j] = dict(d)
                else:
                    nd.update(d)
        row = new
        if not row and not saved_a_mid and not saved_a_end and not any(history[-(_RUN_MAX - 1) :]):
            work.add("search_states", states)
            return []
    work.add("search_states", states)
    if states > bound:
        raise work.WorkBoundExceeded(f"search work over its bound: {states} states for {m} x {n} cells")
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
    sp = [ucd.isspace(c.sym) for c in g]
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


def _search_init_row(
    b: list[Cell],
    whole: bool,
    flags,
    word_del_blank: bool,
    collapse: bool,
    best: int,
    n: int,
    width: int,
) -> Row:
    row: Row = {}
    if whole:
        st0 = flags.init(0) if flags is not None and not word_del_blank else None
        row[0] = (
            {_WORD_INIT if word_del_blank else (0 if flags is None else st0): 0}
            if (flags is None or word_del_blank or st0 is not None)
            else {}
        )
        return row
    for j in range(n):
        if b[j].start:
            st0 = flags.init(j) if flags is not None else 0
            if st0 is None:
                continue
            if best:
                row[j] = {st0: n - j if best == 1 else j * width}
            else:
                row[j] = {st0 if collapse else j: 0}
    return row


def _search_step_runs(
    dp: _Rows,
    a: list[Cell],
    b: list[Cell],
    i: int,
    row: Row,
    prev2: Row,
    raw: list[Row],
    new: Row,
    osa: bool,
    word_del_blank: bool,
    flags,
    atab,
    unit: int,
) -> None:
    n = len(b)
    i0 = i - 1
    g = a[i0]
    relax, over = dp.relax, dp.over
    if _RUN_MIN <= len(g.sym) <= _RUN_MAX and g.kind == "c":
        for j, d in row.items():
            for r in range(1, _RUN_MAX + 1):
                if j + r <= n and _spells(g, b[j : j + r]):
                    for st, c in d.items():
                        if (nst := _take_aligned(flags, st, i0, j, r)) is not None:
                            relax(new, j + r, c, nst)
    for r in range(2, min(_RUN_MAX, i) + 1):
        if not all(_single(a[x]) for x in range(i - r, i)):
            continue
        for j, d in raw[i - r].items():
            if (
                j < n
                and _RUN_MIN <= len(b[j].sym) <= _RUN_MAX
                and b[j].kind == "c"
                and _spells(b[j], a[i - r : i])
            ):
                for st, c in d.items():
                    if (nst := _spend_run(flags, st, i - r, i, j)) is not None:
                        relax(new, j + 1, c, nst)
    if osa and i >= 2 and _swappable_pair(a[i - 2], g) and g.sym != a[i - 2].sym:
        for j, d in prev2.items():
            j2 = j + 1
            while j2 < n and b[j2].optional and free_for(PAGE, b[j2]):
                j2 = dp.opt_end[j2]
            if (
                j2 < n
                and j < n
                and _swappable_pair(b[j], b[j2])
                and b[j].sym == g.sym
                and b[j2].sym == a[i - 2].sym
            ):
                for st, c in d.items():
                    if not over(c, unit):
                        nf_s = atab[i - 1][atab[i - 2][st]] if word_del_blank else st
                        if flags is not None:
                            nf_s = flags.consume_swap(st, i, j, j2)
                        if nf_s is not None:
                            relax(new, j2 + 1, c + unit, nf_s)


def _search_step(
    dp: _Rows,
    a: list[Cell],
    b: list[Cell],
    i: int,
    row: Row,
    prev2: Row,
    raw: list[Row],
    pending: dict[int, Row],
    due: Row,
    space_charged: bool,
    osa: bool,
    word_del_blank: bool,
    flags,
    dtab,
    atab,
    unit: int,
    k: int,
    sub_fn: Callable[[Cell, Cell, bool], int] = sub,
) -> Row:
    m, n = len(a), len(b)
    g = a[i - 1]
    dg = 0 if (flags is not None and flags.is_bracket_mark(i - 1)) else _gone(True, g)
    relax, over = dp.relax, dp.over
    new: Row = {}
    if i < m:
        for j, d in due.items():
            for st, c in d.items():
                relax(new, j, c, st)
    if not word_del_blank and g.bundle != (0, 0):
        before, after = g.bundle
        blank = 1 if space_charged else 0
        if before and (cost := blank + sum(_gone(True, a[x]) for x in range(i - 1 - before, i - 1))) < INF:
            for j, d in raw[i - 1 - before].items():
                for st, c in d.items():
                    if (
                        not over(c, cost * unit)
                        and (st := _gone_run(flags, st, i - 1 - before, i, j)) is not None
                    ):
                        relax(new, j, c + cost * unit, st)
        if after and (cost := blank + sum(_gone(True, a[x]) for x in range(i, i + after))) < INF:
            for j, d in raw[i - 1].items():
                for st, c in d.items():
                    if (
                        not over(c, cost * unit)
                        and (st := _gone_run(flags, st, i - 1, i + after, j)) is not None
                    ):
                        relax(pending.setdefault(i + after, {}), j, c + cost * unit, st)
    for j, d in row.items():
        sub_cost = None
        for st, c in d.items():
            if word_del_blank:
                del_c, nf_d = dtab[i - 1][st]
                if c + del_c <= k:
                    relax(new, j, c + del_c, nf_d)
            elif not (
                g.kind in BLANKS
                and g.kind != "w"
                and j < n
                and b[j].bond
                and (b[j].bond not in _SEAMS or i >= m or sub_fn(a[i], b[j], space_charged) > 0)
            ):
                nst, price = (st, dg) if flags is None else flags.gone(st, i - 1, j, dg)
                if nst is not None and not over(c, price * unit):
                    relax(new, j, c + price * unit, nst)
            if j < n:
                if sub_cost is None:
                    sub_cost = sub_fn(g, b[j], space_charged)
                if not over(c, sub_cost * unit):
                    cs = c + sub_cost * unit
                    nf_a = atab[i - 1][st] if word_del_blank else st
                    if flags is not None:
                        nf_a = flags.consume(st, i - 1, j, j, True)
                    if nf_a is not None:
                        relax(new, j + 1, cs, nf_a)
    _search_step_runs(dp, a, b, i, row, prev2, raw, new, osa, word_del_blank, flags, atab, unit)
    return new


def _search_results(
    row: Row,
    b: list[Cell],
    n: int,
    whole: bool,
    word_del_blank: bool,
    flags,
    best: int,
    unit: int,
    width: int,
) -> list[tuple[int, int, int]]:
    if whole:
        if word_del_blank:
            return [(0, n, min(row[n].values()))] if n in row and row[n] else []
        if flags is not None:
            costs = [c for st, c in row.get(n, {}).items() if not flags.pending(st)]
            return [(0, n, min(costs))] if costs else []
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    if best:
        return [
            (n - c % unit, j, c // unit) if best == 1 else (c // width, j, c % width)
            for j, d in row.items()
            if j == 0 or b[j - 1].end
            for st, c in d.items()
            if flags.stands(st, c // unit if best == 1 else c % width)
        ]
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


def search(
    a: list[Cell],
    b: list[Cell],
    k: int,
    *,
    whole: bool,
    osa: bool,
    space_charged: bool = True,
    word_del_blank: bool = False,
    collapse: bool = False,
    flags=None,
    best_start: int = 0,
    on_row: Callable[[int, Row], None] | None = None,
    early_exit: Callable[[int, int], bool] | None = None,
) -> list[tuple[int, int, int]]:
    """(start, end, cost) of each window of `b` (cell offsets) within `k` of `a`."""
    if (
        on_row is None
        and flags is None
        and not word_del_blank
        and k == 0
        and (space_charged or not any(c.bundle != (0, 0) for c in a))
    ):
        return _search_k0(
            a, b, whole=whole, space_charged=space_charged, sub_fn=lambda g, o, sc: sub(g, o, sc)
        )
    m, n = len(a), len(b)
    best = best_start if flags is not None and not collapse and not word_del_blank else 0
    unit = n + 1 if best == 1 else 1
    width = k + 1 if best == 2 else 0
    stop_fn = early_exit if collapse and flags is not None and not whole and not word_del_blank else None
    dp = _Rows(b, k, space_charged, flags, unit, width, m=m, early_exit=stop_fn)
    dtab, atab = _word_tables(a, [_gone(True, c) for c in a]) if word_del_blank else (None, None)
    row = _search_init_row(b, whole, flags, word_del_blank, collapse, best, n, width)
    raw: list[Row] = [{j: dict(d) for j, d in row.items()}]
    dp.close(row, FREE_RUN if whole else LEADING_FREE)
    prev2: Row = {}
    pending: dict[int, Row] = {}
    forks_a = getattr(a, "forks", ())
    fork_a_start = {s0: mid for s0, mid, _ in forks_a}
    fork_a_mid = {mid: end for _, mid, end in forks_a}
    saved_a_mid: dict[int, Row] = {}
    saved_a_end: dict[int, Row] = {}
    for i in range(1, m + 1):
        i0 = i - 1
        if i == m and stop_fn is not None:
            dp.final_row = True
        if i0 in fork_a_start:
            saved_a_mid[fork_a_start[i0]] = {j: dict(d) for j, d in row.items()}
        if i0 in fork_a_mid:
            saved_a_end[fork_a_mid[i0]] = row
            row = saved_a_mid.pop(i0)
            prev2 = {}
        due = pending.pop(i, {})
        new = _search_step(
            dp,
            a,
            b,
            i,
            row,
            prev2,
            raw,
            pending,
            due,
            space_charged,
            osa,
            word_del_blank,
            flags,
            dtab,
            atab,
            unit,
            k,
            sub_fn=lambda g, o, sc: sub(g, o, sc),
        )
        if dp.hit is not None:
            work.add("search_states", dp.states)
            return [dp.hit]
        raw.append({j: dict(d) for j, d in new.items()})
        g = a[i0]
        dp.close(
            new,
            0,
            _whole_run(g, a[i] if i < m else None),
            i < m and a[i].bond,
            g.glue and g.kind == "c" and ucd.isalpha(g.sym[:1]),
        )
        if dp.hit is not None:
            work.add("search_states", dp.states)
            return [dp.hit]
        if i == m:
            for j, d in due.items():
                for st, c in d.items():
                    dp.relax(new, j, c, st)
                    if dp.hit is not None:
                        work.add("search_states", dp.states)
                        return [dp.hit]
        if i in saved_a_end:
            for j, d in saved_a_end.pop(i).items():
                for st, c in d.items():
                    dp.relax(new, j, c, st)
                    if dp.hit is not None:
                        work.add("search_states", dp.states)
                        return [dp.hit]
        if on_row is not None:
            on_row(i, new)
        prev2, row = row, new
        if not row and not pending and not saved_a_mid and not saved_a_end and not any(raw[-_RUN_MAX:-1]):
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    return _search_results(row, b, n, whole, word_del_blank, flags, best, unit, width)


# A group shorter than this many cells is searched whole: slicing it saves less than finding the slices costs.
_SLICE_MIN_CELLS = 2000

# Slices that cover more than this share of a group are not worth it: the group is searched whole.
_SLICE_MAX_SHARE = 0.5

_KEY_BASE, _FREE_KEY_BASE = 0xE000, 0xF0000  # an anchor letter's code: on a held cell, on a free cell
_OTHER, _FREE_OTHER = "\x00", "\x01"  # a cell that matches no anchor letter: held, free
_SIG_BASE = 0x0100
_SIG_MAX = 0x10FFFF - 0x0800 - _SIG_BASE

AnchorIndex = tuple[list[int] | array, str, list[int] | array, tuple[tuple[Cell, str], ...], tuple[Cell, ...]]


def _sig_code(n: int) -> str:
    """One non-ASCII, non-surrogate Unicode character for signature index `n` (never a regex
    metacharacter)."""
    cp = _SIG_BASE + n
    if cp >= 0xD800:
        cp += 0x0800
    return chr(cp)


def _letter(c: Cell) -> bool:
    """A cell that writes one letter."""
    return c.kind == "c" and isinstance(c.sym, str) and ucd.isalpha(c.sym)


def _anchor_letter(c: Cell) -> bool:
    """A gold cell an anchor may hold: a plain letter that no edit costs nothing to delete, swap away or
    bundle away (`_gone` is 1). Its equality against output cells is `cost.anchor_equal`
    (see `_anchor_slices`)."""
    return _letter(c) and not (c.glue or free_for(PAGE, c) or c.apart or c.role) and c.bundle == (0, 0)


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
_FLAT_GROUP = 100_000


def _build_anchor_index(b: list[Cell], m: int = 0) -> AnchorIndex | None:
    """Precompute per-group anchor search structures once for a cell group `b`:
    - `nf`: prefix sums of non-free cells (`nf[i]` = held cells in `b[:i]`);
    - `nonfree_text`: one signature code per non-free cell of `b`;
    - `nonfree_pos`: index in `b` of each character in `nonfree_text`;
    - `nonfree_sigs`: `(cost_key, code)` for each distinct non-free cell signature in `b`;
    - `free_sigs`: each distinct `cost_key` among free cells of `b`."""
    # (a group of a hundred thousand cells or more keeps flat arrays, eight bytes a cell; a smaller one lists
    # ints, which a hit shares rather than makes again)
    flat = len(b) >= _FLAT_GROUP
    nf = array("q", [0]) if flat else [0]
    chars: list[str] = []
    pos = array("q") if flat else []
    nf_map: dict[Cell, str] = {}
    fr_set: dict[Cell, None] = {}
    acc = 0
    bound = work.BOUNDS["states_per_cell_pair"] * (m + 1) * (len(b) + 1) if m else None
    for i, c in enumerate(b):
        if bound is not None and i + 1 > bound:
            work.add("anchor_index_cells", i + 1)
            raise work.WorkBoundExceeded(
                f"search work over its bound: {i + 1} states for {m} x {len(b)} cells"
            )
        ck = cost_key(c)
        if free_for(PAGE, c):
            nf.append(acc)
            fr_set[ck] = None
        else:
            acc += 1
            nf.append(acc)
            code = nf_map.get(ck)
            if code is None:
                if len(nf_map) >= _SIG_MAX:
                    work.add("anchor_index_cells", i + 1)
                    return None
                code = _sig_code(len(nf_map))
                nf_map[ck] = code
            chars.append(code)
            pos.append(i)
    work.add("anchor_index_cells", len(b))
    return nf, "".join(chars), pos, tuple(nf_map.items()), tuple(fr_set)


def _run_hits(pieces: list[frozenset[str]], text: str, reach: list[int] | None) -> list[int]:
    """The positions of `text` where a run of anchor letters starts: piece i is a character of `pieces[i]`,
    and the next piece is the next character (`reach` None) or the first after only free cells (`reach[j]`:
    the first held cell at or after j, or the last index; any character in `text[j..reach[j]]` may be next).
    One backward pass over the pieces, each by the sorted positions that could hold it: no pattern is built
    from the text, so the time is bounded by the pieces times the occurrences, whatever the text holds."""
    n = len(text)
    page = PAGE_RUN.get()
    where: dict[str, list[int]] | None = None
    w_key = None
    if page is not None:
        w_key = ("run_hits_where", id(text))
        where = page.get(w_key)
    if where is None:
        where = {}
        for i, ch in enumerate(text):
            lst = where.get(ch)
            if lst is None:
                where[ch] = [i]
            else:
                lst.append(i)
        if page is not None and w_key is not None:
            page.setdefault("_refs", {})[id(text)] = text
            page[w_key] = where

    def holds(piece: frozenset[str]) -> list[int]:
        lists = [where[ch] for ch in piece if ch in where]
        return lists[0] if len(lists) == 1 else sorted(x for lst in lists for x in lst)

    ok = holds(pieces[-1])
    for piece in reversed(pieces[:-1]):
        nxt: list[int] = []
        for pos in holds(piece):
            lo = pos + 1
            if lo >= n:
                break
            hi = lo if reach is None else reach[lo]
            at = bisect.bisect_left(ok, lo)
            if at < len(ok) and ok[at] <= hi:
                nxt.append(pos)
        ok = nxt
        if not ok:
            break
    return ok


def _is_plain_sym_cell(c: Cell) -> bool:
    """Whether `c` is a plain char cell that can only `anchor_equal` another plain char cell with the
    exact same `sym` (never cross-matching a different `sym` among plain char cells)."""
    if c.kind != "c" or c.caps or c.apart or c.glue or c.up or c.low:
        return False
    s = c.sym
    if type(s) is not str or not s or s == "i" or s == DOTLESS_I or s in SYMBOL_BULLETS:
        return False
    if s.isascii():
        return True
    if script_digit_plain(s) is not None:
        return False
    return not any(ch in VOWEL_MARKS for ch in s)


def _partition_nf_sigs(
    nonfree_sigs: tuple[tuple[Cell, str], ...],
) -> tuple[dict[str, list[tuple[Cell, str]]], list[tuple[Cell, str]]]:
    by_sym: dict[str, list[tuple[Cell, str]]] = {}
    special: list[tuple[Cell, str]] = []
    for item in nonfree_sigs:
        sig = item[0]
        if _is_plain_sym_cell(sig):
            lst = by_sym.get(sig.sym)
            if lst is None:
                by_sym[sig.sym] = [item]
            else:
                lst.append(item)
        else:
            special.append(item)
    return by_sym, special


def _partition_sigs(sigs) -> tuple[dict[str, list[Cell]], list[Cell]]:
    by_sym: dict[str, list[Cell]] = {}
    special: list[Cell] = []
    for sig in sigs:
        if _is_plain_sym_cell(sig):
            lst = by_sym.get(sig.sym)
            if lst is None:
                by_sym[sig.sym] = [sig]
            else:
                lst.append(sig)
        else:
            special.append(sig)
    return by_sym, special


def _anchor_slices(
    a: list[Cell],
    b: list[Cell],
    k: int,
    index: AnchorIndex | None = None,
    space_charged: bool = True,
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
    nf, nonfree_text, nonfree_pos, nonfree_sigs, free_sigs = index
    page = PAGE_RUN.get()
    if page is not None:
        sig_key = ("anchor_sig_match", id(index), space_charged, equiv.key())
        cached_m = page.get(sig_key)
        if cached_m is None:
            nf_matches: dict[Cell, tuple[tuple[Cell, str], ...]] = {}
            fr_matches: dict[Cell, tuple[Cell, ...]] = {}
            nf_by_sym, nf_special = _partition_nf_sigs(nonfree_sigs)
            fr_by_sym, fr_special = _partition_sigs(free_sigs)
            page.setdefault("_refs", {})[id(index)] = index
            page[sig_key] = (nf_matches, fr_matches, nf_by_sym, nf_special, fr_by_sym, fr_special)
        else:
            nf_matches, fr_matches, nf_by_sym, nf_special, fr_by_sym, fr_special = cached_m
    else:
        nf_matches = {}
        fr_matches = {}
        nf_by_sym, nf_special = _partition_nf_sigs(nonfree_sigs)
        fr_by_sym, fr_special = _partition_sigs(free_sigs)
    for p, n in runs:
        for i in range(p, p + n):
            gk = cost_key(a[i])
            if gk not in nf_matches:
                if _is_plain_sym_cell(gk):
                    s = gk.sym
                    nf_cands = nf_by_sym.get(s)
                    nf_pool = (nf_cands or ()) if not nf_special else (*(nf_cands or ()), *nf_special)
                    nf_matches[gk] = tuple(
                        (sig, code)
                        for sig, code in nf_pool
                        if anchor_equal(gk, sig, space_charged)
                    )
                    fr_cands = fr_by_sym.get(s)
                    fr_matches[gk] = tuple(
                        sig
                        for sig in ((fr_cands or ()) if not fr_special else (*(fr_cands or ()), *fr_special))
                        if anchor_equal(gk, sig, space_charged)
                    )
                else:
                    nf_matches[gk] = tuple(
                        (sig, code) for sig, code in nonfree_sigs if anchor_equal(gk, sig, space_charged)
                    )
                    fr_matches[gk] = tuple(sig for sig in free_sigs if anchor_equal(gk, sig, space_charged))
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
                pieces = [frozenset(cs) for cs in code_lists]
                hits = [nonfree_pos[h] for h in _run_hits(pieces, nonfree_text, None)]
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
            used_fr.get(cost_key(c), _FREE_OTHER) if free_for(PAGE, c) else used_nf.get(cost_key(c), _OTHER)
            for c in b
        )
        reach = [0] * len(b)  # the first held cell at or after j (the last index if none)
        for j in range(len(b) - 1, -1, -1):
            reach[j] = j if j == len(b) - 1 or not free_for(PAGE, b[j]) else reach[j + 1]
        for p, n in fallback_runs:
            pieces = []
            for i in range(p, p + n):
                gk = cost_key(a[i])
                pieces.append(
                    frozenset(
                        [used_nf[sig] for sig, _ in nf_matches[gk]] + [used_fr[sig] for sig in fr_matches[gk]]
                    )
                )
            found.append((_run_hits(pieces, text, reach), p, n))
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
    space_charged: bool = True,
    index: AnchorIndex | None = None,
) -> tuple[list[tuple[int, int, int]], bool]:
    """`search(a, b, k)` of one cell group, and whether it was read in slices (`_anchor_slices`): the same
    windows and costs, in slice order rather than the order of the whole search."""
    if (
        len(b) >= _SLICE_MIN_CELLS
        and equiv.current() is None
        and not getattr(a, "forks", ())
        and not getattr(b, "forks", ())
        and not any(
            _RUN_MIN <= len(c.sym) <= _RUN_MAX and c.kind == "c" for c in (*a, *b)
        )  # (a run of cells)
    ):
        slices = _anchor_slices(a, b, k, index=index, space_charged=space_charged)
        if slices is not None and sum(hi - lo for lo, hi in slices) <= _SLICE_MAX_SHARE * len(b):
            triples = []
            for lo, hi in slices:
                part = search(a, b[lo:hi], k, whole=False, osa=osa, space_charged=space_charged)
                triples += [(lo + s, lo + e, c) for s, e, c in part]
            return triples, True
    return search(a, b, k, whole=False, osa=osa, space_charged=space_charged), False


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


def _groups(b: list[Cell]) -> list[tuple[int, int, list[Cell]]]:
    """The cell groups of `b` as (first cell, end, the group's cells, with the forks inside it): windows are
    searched in each group alone."""
    bounds = getattr(b, "group_bounds", None)
    if bounds is None:
        bounds = [0]
        for x in range(1, len(b)):
            if b[x].group != b[x - 1].group:
                bounds.append(x)
        bounds.append(len(b))
        if hasattr(b, "group_bounds"):
            b.group_bounds = bounds
    out = []
    for lo, hi in zip(bounds, bounds[1:], strict=False):
        group = b if (lo == 0 and hi == len(b)) else b[lo:hi]
        if lo != 0 or hi != len(b):
            if b_forks := getattr(b, "forks", ()):
                from .cell_build import Cells

                g_forks = tuple(
                    (s0 - lo, mid - lo, end - lo) for s0, mid, end in b_forks if lo <= s0 and end <= hi
                )
                if g_forks:
                    group = Cells(group, g_forks)
        out.append((lo, hi, group))
    return out


def numbered_markers(a: list[Cell], b: list[Cell]) -> list[Cell]:
    """The page's cells as a claim reads them (D1): when the claim writes a numbered marker (`1.`, `(2)`),
    the page's numbered markers are no longer free to leave out (A4). When the claim writes none (e.g. `a. `
    or a number inside a multi-item claim), a numbered `j` cell on the page is read as its ordinary
    characters, each free and marked, so `3.` in the claim meets it; a claim that writes no numeral leaves
    the marker one free cell, so `.` or `a.` meets nothing of it. Built as a fresh `Cells`
    object per `(b, mode)` so no cached field (`group_bounds`, `anchor_indices`, ...) leaks from `b`,
    and cached in `PAGE_RUN` so repeated tests on the same page reuse the transformed `Cells` and its
    `anchor_indices` / `_b_summary`."""
    page = PAGE_RUN.get()
    if page is not None:
        has_key = ("has_num_j", id(b))
        has_num_j = page.get(has_key)
        if has_num_j is None:
            has_num_j = any(c.kind == "j" and free_for(PAGE, c) and _numbered(c.sym) for c in b)
            page.setdefault("_refs", {})[id(b)] = b
            page[has_key] = has_num_j
        if not has_num_j:
            return b
    elif not any(c.kind == "j" and free_for(PAGE, c) and _numbered(c.sym) for c in b):
        return b

    if any(c.kind == "j" and _numbered(c.sym) for c in a):
        mode = 0
    elif not any(ucd.isdecimal(ch) for c in a for ch in str(c.sym)):
        mode = 1
    else:
        mode = 2

    if page is not None:
        nm_key = ("num_markers", id(b), mode)
        cached = page.get(nm_key)
        if cached is not None:
            return cached

    from .cell_build.cell import Cells

    b_forks = getattr(b, "forks", ())
    if mode == 0:
        items = [c._replace(free=False) if c.kind == "j" and _numbered(c.sym) else c for c in b]
        res = Cells(items, b_forks) if isinstance(b, Cells) else items
    elif mode == 1:
        # (a claim that writes no numeral meets no letter of one: the marker stays one free cell)
        res = Cells(list(b), b_forks) if isinstance(b, Cells) else list(b)
    else:
        pos: list[int] = []
        expanded: list[Cell] = []
        for c in b:
            pos.append(len(expanded))
            if c.kind == "j" and free_for(PAGE, c) and _numbered(c.sym):
                expanded.extend(
                    Cell(
                        ch,
                        "n" if ucd.isdecimal(ch) else "c",
                        c.tok,
                        k == 0,
                        k == len(c.sym) - 1,
                        True,
                        c.group,
                        marker=True,
                    )
                    for k, ch in enumerate(c.sym)
                )
            else:
                expanded.append(c)
        pos.append(len(expanded))
        forks = tuple((pos[s0], pos[mid], pos[end]) for s0, mid, end in b_forks)
        res = Cells(expanded, forks) if isinstance(b, Cells) else expanded

    if page is not None:
        page[nm_key] = res
    return res


def _numbered(sym: str) -> bool:
    return any(ucd.isalnum(ch) for ch in sym)


def renumbers_the_marker(marker: Cell, out: list[Token], first: int) -> bool:
    """Whether a window that leaves out the claim's numbered marker starts where the page writes another
    numeral in the marker's place: the stretch of its line before the window is symbols, blanks and a number
    that is not the marker's (`(+5) and`, `2024 x` for the claim `(5) and`, `2025. x`). No edit changes the
    marker's numeral (laws.md D12, A4); a page with nothing there lacks the marker, and one that writes its
    numeral with another closer (`5 and`) changed the closer: one edit either way."""
    own = "".join(ch for ch in marker.sym if ucd.isalnum(ch))
    if not own or out[first].cls == BULLET or out[first].canon == own:
        return False  # (a window that starts on the marker's own numeral meets the marker as text)
    line, block = out[first].line, out[first].block
    numeral = ""
    for t in reversed(out[:first]):
        if t.line != line or t.block != block or t.cls == BREAK:
            break  # (the line starts here)
        if t.cls == BULLET:  # (the page's own marker in its place: a symbol or another numeral changes it)
            return "".join(ch for ch in t.canon if ucd.isalnum(ch)) + numeral != own
        if t.cls not in (SPACE, SYM, QTY):
            return False
        if t.cls == QTY or any(ucd.isdecimal(ch) for ch in t.canon):
            numeral = t.canon + numeral
    return bool(numeral) and numeral != own


def collect_windows(
    a: list[Cell],
    b: list[Cell],
    out: list[Token],
    k: int,
    whole: bool,
    space_charged: bool = True,
    ok: Callable[[Window], bool] | None = None,
    edges: int = 0,
    early_stop: bool = True,
) -> dict[tuple, Window]:
    """The cheapest window of each identity (the content tokens it covers; inside a word, also where its first
    and last letters sit), searched in each cell group of `b` alone. A long group may be read in slices
    (`_anchor_slices`), which finds the same windows. Ties within an identity are broken deterministically by
    `(w.cost, w.lo, w.hi)` (earliest start, then earliest end) and the returned mapping is ordered by
    `(w.first, -w.last, w.cost, w.lo, w.hi)`, so slicing never needs to fall back to a whole-group search.

    With `ok` (a caller that needs to know only whether a window passes it) the search stops at the first
    window of a group read whole that costs nothing (no window is cheaper) and passes `ok`: the dict then
    holds that window, and the windows found before it."""
    found: dict[tuple[int, int], Window] = {}
    osa = True
    b = open_edges(b, edges)  # the claim's reading of the page's number edges (`align.claim_number_edges`)
    b = numbered_markers(a, b)
    has_idx = hasattr(b, "anchor_indices")
    for lo, hi, group in _groups(b):
        idx = None
        if has_idx and len(group) >= _SLICE_MIN_CELLS and equiv.current() is None:
            cache = b.anchor_indices
            if cache is None:
                cache = b.anchor_indices = {}
            if (lo, hi) not in cache:
                cache[(lo, hi)] = _build_anchor_index(group, m=len(a))
            idx = cache[(lo, hi)]
        triples, sliced = _group_triples(a, group, k, osa, space_charged, index=idx)
        if ok is not None and early_stop and not sliced:
            for key, w in _place_iter(triples, lo, b, out, a):
                if not ok(w):
                    continue
                old = found.get(key)
                if old is None or (w.cost, w.lo, w.hi) < (old.cost, old.lo, old.hi):
                    found[key] = w
                    if w.cost == 0:
                        return found
            continue
        placed = _place(triples, lo, b, out, a)
        for key, w in placed:
            if ok is not None and not ok(w):
                continue
            old = found.get(key)
            if old is None or (w.cost, w.lo, w.hi) < (old.cost, old.lo, old.hi):
                found[key] = w
    return dict(
        sorted(found.items(), key=lambda kv: (kv[1].first, -kv[1].last, kv[1].cost, kv[1].lo, kv[1].hi))
    )


def _b_summary(
    group: list[Cell], b_ref: tuple[list[Cell], int, int] | None = None
) -> tuple[dict[Cell, int], set[str], set[str]]:
    """Per-group cell summary for `_no_window_possible`, cached per `page_run()`."""
    page = PAGE_RUN.get() if b_ref is not None else None
    key = None
    if page is not None and b_ref is not None:
        b_obj, lo, hi = b_ref
        key = ("b_summary", id(b_obj), lo, hi)
        cached = page.get(key)
        if cached is not None:
            return cached
    b_cnt: dict[Cell, int] = {}
    b_single_syms: set[str] = set()
    b_fold_chars: set[str] = set()
    for o in group:
        ck = cost_key(o)
        b_cnt[ck] = b_cnt.get(ck, 0) + 1
        if _single(o):
            b_single_syms.add(o.sym)
        elif _RUN_MIN <= len(o.sym) <= _RUN_MAX and o.kind == "c":
            b_fold_chars.update(o.sym)
    res = (b_cnt, b_single_syms, b_fold_chars)
    if page is not None and key is not None and b_ref is not None:
        page.setdefault("_refs", {})[id(b_ref[0])] = b_ref[0]
        page[key] = res
    return res


def _no_window_possible(
    a: list[Cell],
    b: list[Cell],
    k: int,
    space_charged: bool = True,
    bracket_toks: frozenset[int] = frozenset(),
    b_ref: tuple[list[Cell], int, int] | None = None,
) -> bool:
    """Exact O(m + n) character-count lower bound: True only when no window of `b` can be within `k`
    edits of `a` (zero false negatives). Skipped when bundles, gold forks, or custom equivalences can
    match multiple cells together or skip cells below unit cost; run-fold cells are accounted for
    conservatively so multi-codepoint grapheme clusters never disable the bound."""
    if equiv.current() is not None or getattr(a, "forks", ()):
        return False
    if any(g.bundle != (0, 0) for g in a):
        return False
    b_cnt, b_single_syms, b_fold_chars = _b_summary(b, b_ref)
    req: dict[Cell, int] = {}
    unmatched = 0
    for g in a:
        if bracket_toks and g.kind == "m" and g.tok in bracket_toks:
            continue
        if _gone(True, g) < 1:
            continue
        if _RUN_MIN <= len(g.sym) <= _RUN_MAX and g.kind == "c":
            # A multi-codepoint gold cell may match a run of single-letter output cells (`_spells`).
            if all(ch in b_single_syms for ch in g.sym):
                continue
        if _single(g) and g.sym in b_fold_chars:
            # A single-letter gold cell may be part of a run matching a folded output cell.
            continue
        ck = cost_key(g)
        req[ck] = req.get(ck, 0) + 1
    if not b_cnt:
        return unmatched + sum(req.values()) > k
    if not req:
        return unmatched > k
    # Group overlapping match sets with union-find so shared output signatures are never double-subtracted.
    g_keys = list(req)
    page = PAGE_RUN.get()
    if page is not None:
        m_key = ("nwp_sig_match", id(b_cnt), space_charged, equiv.key())
        cached_nwp = page.get(m_key)
        if cached_nwp is None:
            m_cache: dict[Cell, list[Cell]] = {}
            b_by_sym, b_special = _partition_sigs(b_cnt)
            page.setdefault("_refs", {})[id(b_cnt)] = b_cnt
            page[m_key] = (m_cache, b_by_sym, b_special)
        else:
            m_cache, b_by_sym, b_special = cached_nwp
        g_matches: list[list[Cell]] = []
        for gk in g_keys:
            ms = m_cache.get(gk)
            if ms is None:
                if _is_plain_sym_cell(gk):
                    bc = b_by_sym.get(gk.sym)
                    cands = (bc or ()) if not b_special else (*(bc or ()), *b_special)
                    ms = [sig for sig in cands if anchor_equal(gk, sig, space_charged)]
                else:
                    ms = [sig for sig in b_cnt if anchor_equal(gk, sig, space_charged)]
                m_cache[gk] = ms
            g_matches.append(ms)
    else:
        b_by_sym, b_special = _partition_sigs(b_cnt)
        g_matches = []
        for gk in g_keys:
            if _is_plain_sym_cell(gk):
                bc = b_by_sym.get(gk.sym)
                cands = (bc or ()) if not b_special else (*(bc or ()), *b_special)
                g_matches.append([sig for sig in cands if anchor_equal(gk, sig, space_charged)])
            else:
                g_matches.append([sig for sig in b_cnt if anchor_equal(gk, sig, space_charged)])
    owner: dict[Cell, int] = {}
    parent = list(range(len(g_keys)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, ms in enumerate(g_matches):
        if not ms:
            unmatched += req[g_keys[i]]
            continue
        for sig in ms:
            prev = owner.get(sig)
            if prev is None:
                owner[sig] = i
            else:
                ra, rb = find(prev), find(i)
                if ra != rb:
                    parent[ra] = rb
    if unmatched > k:
        return True
    comp_need: dict[int, int] = {}
    comp_have: dict[int, int] = {}
    for i, ms in enumerate(g_matches):
        if not ms:
            continue
        r = find(i)
        comp_need[r] = comp_need.get(r, 0) + req[g_keys[i]]
    for sig, i in owner.items():
        r = find(i)
        comp_have[r] = comp_have.get(r, 0) + b_cnt[sig]
    for r, need in comp_need.items():
        unmatched += max(0, need - comp_have.get(r, 0))
        if unmatched > k:
            return True
    return False


def _prev_is_j(b: list[Cell], lo: int) -> bool:
    before = lo - 1
    while before >= 0 and b[before].kind == "s":
        before -= 1
    return before >= 0 and b[before].kind == "j"


def window_exists(
    a: list[Cell],
    b: list[Cell],
    out: list[Token],
    k: int,
    space_charged: bool = True,
    held: tuple[int, int] | bool | None = None,
    gold: list[Token] | None = None,
) -> bool:
    """Whether some window of `b` within `k` of `a` passes the window filters (`flags`): not ending on an
    enumerator, holding a content token (and a word if it costs anything), covering the page's text when
    `held` is not None, and respecting claim markers (`markers_met`). With `gold` its bracket Marks are
    compared (the Mark law): each stands between two letters of the gold and the page's Marks the window
    passes between the cells those two meet include them, in order. One search per cell group, which keeps
    the cheapest path per (cell pair, state): a few states per pair of cells whatever `k` is."""
    from .flags import Flags

    if not isinstance(held, tuple):
        b = numbered_markers(a, b)
    osa = True
    bracket_toks = (
        frozenset(y for y, t in enumerate(gold) if t.cls == MARK and t.text.startswith("["))
        if gold
        else frozenset()
    )
    for lo, hi, group in _groups(b):
        if _no_window_possible(a, group, k, space_charged, bracket_toks=bracket_toks, b_ref=(b, lo, hi)):
            continue
        local = held if not isinstance(held, tuple) else (held[0] - lo, held[1] - lo)
        fl = Flags(group, out, local, a, gold, prev_is_j=_prev_is_j(b, lo))
        for st, _, cost in search(
            a,
            group,
            k,
            whole=False,
            osa=osa,
            space_charged=space_charged,
            collapse=True,
            flags=fl,
            early_exit=fl.stands,
        ):
            if fl.stands(st, cost):
                return True
    return False


def collect_flagged(
    a: list[Cell],
    b: list[Cell],
    out: list[Token],
    k: int,
    space_charged: bool = True,
    held: tuple[int, int] | bool | None = None,
    gold: list[Token] | None = None,
) -> dict[tuple, Window]:
    """`collect_windows` for the windows that pass the window filters (`flags`): the cheapest window of each
    identity, one search per cell group that keeps one start per end and state (see `search`)."""
    from .flags import Flags

    if not isinstance(held, tuple):
        b = numbered_markers(a, b)
    osa = True
    found: dict[tuple, Window] = {}
    for lo, _, group in _groups(b):
        local = held if not isinstance(held, tuple) else (held[0] - lo, held[1] - lo)
        fl = Flags(group, out, local, a, gold)
        triples = [
            *search(a, group, k, whole=False, osa=osa, space_charged=space_charged, flags=fl, best_start=1),
            *search(a, group, k, whole=False, osa=osa, space_charged=space_charged, flags=fl, best_start=2),
        ]
        for key, w in _place(triples, lo, b, out, a):
            old = found.get(key)
            if old is None or w.cost < old.cost:
                found[key] = w
    return found


def _place(
    triples: list[tuple[int, int, int]],
    lo: int,
    b: list[Cell],
    out: list[Token],
    a: list[Cell] | None = None,
) -> list[tuple[tuple, Window]]:
    """Each (start, end, cost) of a group's search as its window and the identity it is kept under, in order;
    a window that holds no content is left out."""
    return list(_place_iter(triples, lo, b, out, a))


def _place_iter(
    triples: list[tuple[int, int, int]],
    lo: int,
    b: list[Cell],
    out: list[Token],
    a: list[Cell] | None = None,
) -> Iterator[tuple[tuple, Window]]:
    """`_place`, one window at a time."""
    keep_head = bool(a) and a[0].kind == "j"
    keep_tail = bool(a) and a[-1].kind == "j"
    for s, e, cost in triples:
        # Trim free edge cells unless the whole window is free; a claim's marker keeps its edge.
        a_lo, a_hi = lo + s, lo + e
        # (a struck, optional cell on the right edge was matched, or the window would end before it: it
        # stays, so a later claim cannot take the same struck text again)
        while a_lo < a_hi and free_for(PAGE, b[a_lo]) and not (keep_head and b[a_lo].kind == "j"):
            a_lo += 1
        while (
            a_hi > a_lo
            and free_for(PAGE, b[a_hi - 1])
            and not b[a_hi - 1].optional
            and not (keep_tail and b[a_hi - 1].kind == "j")
        ):
            a_hi -= 1
        if a_lo < a_hi:
            s, e = a_lo - lo, a_hi - lo
        toks = [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls in CONTENT]
        toks = toks or [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK]
        have = frozenset(toks)
        if toks and all(free_for(PAGE, b[x]) for x in range(lo + s, lo + e) if b[x].tok in have):
            # the content of the window is free marks alone (a raised run) and it matches a Mark (a gold
            # `[25]`): the Mark is a token of it, else the run is counted beside the Mark
            marks = [
                b[x].tok
                for x in range(lo + s, lo + e)
                if out[b[x].tok].cls == MARK and not free_for(PAGE, b[x])
            ]
            if marks and marks[-1] > toks[-1]:
                toks = [*toks, marks[-1]]
            if marks and marks[0] < toks[0]:
                toks = [marks[0], *toks]
        if not toks:
            continue
        w = Window(toks[0], toks[-1], cost, lo + s, lo + e)
        if keep_head and renumbers_the_marker(a[0], out, w.first):
            continue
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


def covered(
    unit: list[Cell],
    page: list[Cell],
    min_span: int,
    edit_rate: int = 0,
    max_window: int = 0,
    known: list[bool] | None = None,
) -> list[bool]:
    """Per-cell coverage flags for `unit` against `page`: a cell is covered iff it lies in a run of
    `n = min(min_span, content cells of the unit)` consecutive content cells of `unit` that the chain finds
    equal (`anchor_equal`, cost 0), cell by cell and in order, to `n` consecutive content cells of `page`.
    Content cells are the letters and digits the reader reads; blanks, symbols, output-only optional cells
    and marks are skipped on both sides. Cells in `known` stay covered. One set of the page's `n`-grams and
    one pass over the unit: the work is linear. An edit uncovers only the cells no clean run of `n` holds;
    `edit_rate` and `max_window` are not read."""
    m = len(unit)
    out = list(known) if known is not None else [False] * m
    if not m or not page:
        return out
    pos = [i for i, c in enumerate(unit) if _run_cell(c)]
    if not pos:
        return out
    n = min(min_span, len(pos))
    grams, classes = _page_grams(page, n)
    ids = [classes.of(cost_key(unit[i])) for i in pos]
    work.add("invented_gram_cells", len(pos))
    for j in range(len(pos) - n + 1):
        window = ids[j : j + n]
        if None not in window and tuple(window) in grams:
            for i in range(pos[j], pos[j + n - 1] + 1):
                out[i] = True
    return out


def _run_cell(c: Cell) -> bool:
    """Whether `c` is a content cell of a run: a letter or digit that is no optional cell and no free mark, on
    the output and on the page alike."""
    return bool(content_cells(c.sym)) and not c.optional and not (c.kind == "m" and free_for(PAGE, c))


class _Classes:
    """The page's content cells in classes of cells the chain finds equal (`anchor_equal`, cost 0), and the
    class an output cell falls in: the class of a page cell it equals, or None when it equals none."""

    def __init__(self, page_keys: list[Cell]) -> None:
        self.keys = list(dict.fromkeys(page_keys))
        parent = list(range(len(self.keys)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i, a in enumerate(self.keys):
            for j in range(i):
                if anchor_equal(a, self.keys[j]) or anchor_equal(self.keys[j], a):
                    parent[find(i)] = find(j)
        self.page_id = {k: find(i) for i, k in enumerate(self.keys)}
        self._out: dict[Cell, int | None] = {}

    def of(self, key: Cell) -> int | None:
        if key not in self._out:
            self._out[key] = next((self.page_id[g] for g in self.keys if anchor_equal(g, key)), None)
        return self._out[key]


_PAGE_GRAMS: dict[tuple[int, int], tuple[list[Cell], set[tuple], _Classes]] = {}


def _page_grams(page: list[Cell], n: int) -> tuple[set[tuple], _Classes]:
    """Every run of `n` consecutive content cells of `page` (blanks and symbols skipped), by class, built
    once per page and `n`."""
    hit = _PAGE_GRAMS.get((id(page), n))
    if hit is not None and hit[0] is page:
        return hit[1], hit[2]
    keys = [cost_key(c) for c in page if _run_cell(c)]
    work.add("invented_index_cells", len(keys))
    classes = _Classes(keys)
    ids = [classes.page_id[k] for k in keys]
    grams = {tuple(ids[j : j + n]) for j in range(len(ids) - n + 1)}
    if len(_PAGE_GRAMS) >= 64:
        _PAGE_GRAMS.clear()
    _PAGE_GRAMS[(id(page), n)] = (page, grams, classes)
    return grams, classes
