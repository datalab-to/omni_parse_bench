"""The window filters of an existence search, stated per cell.

A window the search finds stands only if it passes filters that read the cells it covers, as the trimmed
edges leave it: it holds a content token, a window that costs something holds a word, it does not end on an
`<ol>` enumerator, and a spanning window covers every cell of the page's text. Each of these is a function of
the cells the window covers, so each is a small state the search carries along its path: the search then
keeps the cheapest path per (cell pair, state), costs a few states per pair of cells, and its answer
(`Flags.stands`) is the answer of the filters applied to every window.

The trim (`search._place_iter`): leading free cells are left out of the window, and trailing free cells that
are not optional; a window of free cells alone is read whole. A cell is *committed* when it is not free (or
is optional): what lies after the last committed cell is *pending* until a later cell commits it.
"""

from __future__ import annotations

from ..reading import ucd
from ..reading.reader import BREAK, CONTENT, MARK, SPACE, Token
from .align import mark_text
from .cell_build.roles import digit_run
from .cell_build.cell import Cell
from .cost import PAGE, free_for

# State tuple fields (kept as a small int through `Flags.code`): ph, S, C/M/Q/E/H, MK, NR, NRM,
# pending p*, all A*, SA, HA, MKA, ANR, ANRM, R, W, B.
_FIELDS = (
    "ph",
    "S",
    "C",
    "M",
    "Q",
    "E",
    "H",
    "MK",
    "NR",
    "NRM",
    "pC",
    "pM",
    "pQ",
    "pE",
    "pNR",
    "pNRM",
    "AC",
    "AM",
    "AQ",
    "AE",
    "SA",
    "HA",
    "MKA",
    "ANR",
    "ANRM",
)
_IDX = {f: i for i, f in enumerate(_FIELDS)}
_R = len(_FIELDS)  # where the tail of a state starts: R, W, B
_EMPTY = (False,) * (len(_FIELDS) + 1) + (False, 0, 0)


class Flags:
    """The per-cell facts of the cell list `b` read against the output tokens `out`, and the state change
    that taking a cell makes. `held`: None (not spanning), False (no cell to cover) or the first and last
    cell a spanning window must cover."""

    def __init__(
        self,
        b: list[Cell],
        out: list[Token],
        held: tuple[int, int] | bool | None,
        a: list[Cell] | None = None,
        gold: list[Token] | None = None,
        prev_is_j: bool = False,
    ) -> None:
        n_b = len(b)
        self.n = n_b
        self.out = out
        self.b = b
        self.keep_head = bool(a) and a[0].kind == "j"
        self.keep_tail = bool(a) and a[-1].kind == "j"
        # Mark law: `want[i]` holds the Marks after gold cell `i`; `lead` holds leading Marks.
        self.want: dict[int, list[str]] = {}
        self.lead: list[str] = []
        if a is not None and gold is not None:
            self.want, self.lead = _gold_marks(a, gold)
        self.after: dict[int, list[str]] = {}
        self.before: dict[int, list[str]] = {}
        last_of_word = [False] * n_b
        word_end = [0] * n_b
        if n_b:
            last_of_word[n_b - 1] = True
            end_x = n_b - 1
            word_end[end_x] = end_x
            next_tok = b[end_x].tok
            for x in range(n_b - 2, -1, -1):
                cur_tok = b[x].tok
                if cur_tok != next_tok:
                    last_of_word[x] = True
                    end_x = x
                    next_tok = cur_tok
                word_end[x] = end_x
        self.last_of_word = last_of_word
        self.word_end = word_end
        # Gold words with Marks price blanks beside them as a wholly deleted word pays.
        self.priced = bool(self.want or self.lead)
        self.gold = a if self.priced else []
        self.bracket_marks: frozenset[int] = (
            frozenset(
                i
                for i, c in enumerate(a)
                if c.kind == "m" and 0 <= c.tok < len(gold) and gold[c.tok].text.startswith("[")
            )
            if self.priced and a is not None and gold is not None
            else frozenset()
        )
        self.first_cell = [i == 0 or a[i - 1].tok != c.tok for i, c in enumerate(self.gold)]
        self.last_cell = [
            i + 1 == len(self.gold) or self.gold[i + 1].tok != c.tok for i, c in enumerate(self.gold)
        ]
        self.consumed: dict[tuple, int] = {}
        spanning = held is not None
        self.spanning = spanning
        sigs: dict[tuple, int] = {}
        self.sigs = sigs
        cell_sig = [0] * n_b
        start_ok = [True] * n_b
        marker_ok = [True] * n_b
        self.cell_sig = cell_sig
        self.start_ok = start_ok
        self.marker_ok = marker_ok
        keep_head = self.keep_head
        keep_either = keep_head or self.keep_tail
        renum_cache: dict[int, bool] = {}
        renum_fn = None
        if keep_head:
            from .search import renumbers_the_marker

            head_marker = a[0]
            renum_fn = lambda tok: renumbers_the_marker(head_marker, out, tok)
        seen_non_space = prev_is_j
        prev_tok = -1
        t_in_content = False
        t_is_mark = False
        t_non_digit_content = False
        t_is_enum = False
        for x, c in enumerate(b):
            ctok = c.tok
            if ctok != prev_tok:
                prev_tok = ctok
                t = out[ctok]
                tcls = t.cls
                t_in_content = tcls in CONTENT
                t_is_mark = tcls == MARK
                t_non_digit_content = t_in_content and not digit_run([t])
                t_is_enum = "enumerator" in t.markup
            is_j = c.kind == "j"
            if keep_head:
                mk_ok = True if is_j else not seen_non_space
                if c.kind != "s":
                    seen_non_space = is_j
                if t_in_content or t_is_mark:
                    nr_ok = renum_cache.get(ctok)
                    if nr_ok is None:
                        nr_ok = renum_cache[ctok] = not renum_fn(ctok)
                else:
                    nr_ok = True
                if not mk_ok:
                    marker_ok[x] = False
            else:
                mk_ok = True
                nr_ok = True
            if spanning:
                s_ok = self._start_ok(b, x, held)
                e_ok = self._end_ok(b, x, held)
                if not s_ok:
                    start_ok[x] = False
            else:
                s_ok = True
                e_ok = True
            facts = (
                free_for(PAGE, c),
                bool(c.optional),
                t_in_content,
                t_is_mark,
                t_non_digit_content,
                t_is_enum,
                s_ok,
                e_ok,
                is_j if keep_either else False,
                mk_ok,
                nr_ok,
            )
            sid = sigs.get(facts)
            if sid is None:
                sid = len(sigs)
                sigs[facts] = sid
            cell_sig[x] = sid
        self.facts = list(self.sigs)
        self.codes: dict[tuple, int] = {}
        self.states: list[tuple] = []
        self.table: dict[tuple[int, int], int] = {}
        self.runs: dict[tuple[int, int, int], int] = {}

    @staticmethod
    def _start_ok(b: list[Cell], x: int, held) -> bool:
        """Whether a spanning window whose first cell is `x` covers the first cell the page's text holds."""
        if not held:
            return True
        lo = x
        if b[lo].num_edge & 1:
            while lo > 0 and b[lo - 1].tok == b[lo].tok:
                lo -= 1
        return lo <= held[0]

    @staticmethod
    def _end_ok(b: list[Cell], x: int, held) -> bool:
        """Whether a spanning window whose last cell is `x` covers the last cell the page's text holds."""
        if not held:
            return True
        hi = x + 1
        if b[x].num_edge & 2:
            while hi < len(b) and b[hi].tok == b[hi - 1].tok:
                hi += 1
        return held[1] < hi

    def _canonical(self, s: tuple) -> tuple:
        """The state without what no later read of it can tell apart: the Mark bit is read only with the
        content bit (`C or M`), so it holds both; the facts of a window of free cells alone (`A..`,
        `SA`, `HA`) are read only until a cell is committed; the start and end facts of a spanning
        window are no fact of another; marker bits are kept only when the claim opens on a marker."""
        (
            ph,
            S,
            C,
            M,
            Q,
            E,
            H,
            MK,
            NR,
            NRM,
            pC,
            pM,
            pQ,
            pE,
            pNR,
            pNRM,
            AC,
            AM,
            AQ,
            AE,
            SA,
            HA,
            MKA,
            ANR,
            ANRM,
            *tail,
        ) = s
        M, pM = M or C, pM or pC
        if ph:
            AC = AM = AQ = AE = SA = HA = MKA = ANR = ANRM = False
        else:
            AM = AM or AC
            S = H = MK = NR = NRM = pNR = pNRM = False
        if not self.spanning:
            S = H = SA = HA = False
        if not self.keep_head:
            MK = NR = NRM = pNR = pNRM = MKA = ANR = ANRM = False
        else:
            if C:
                NRM = pNRM = False
            else:
                NR = False
            if not pC:
                pNR = False
            if not pM or pC:
                pNRM = False
            if AC:
                ANRM = False
        return (
            ph,
            S,
            C,
            M,
            Q,
            E,
            H,
            MK,
            NR,
            NRM,
            pC,
            pM,
            pQ,
            pE,
            pNR,
            pNRM,
            AC,
            AM,
            AQ,
            AE,
            SA,
            HA,
            MKA,
            ANR,
            ANRM,
            *tail,
        )

    def code(self, state: tuple) -> int:
        state = self._canonical(state)
        got = self.codes.get(state)
        if got is None:
            got = self.codes[state] = len(self.states)
            self.states.append(state)
        return got

    def init(self, j: int) -> int | None:
        """The state of a window that starts at cell `j`; None when the gold's first Marks have no page Mark
        of the same text with no base just before it."""
        if self.lead and j < self.n and not _held(self.lead, self._leading(j)):
            return None
        s = list(_EMPTY)
        s[_IDX["SA"]] = self.start_ok[j] if j < self.n else True
        s[_IDX["MKA"]] = self.marker_ok[j] if j < self.n else True
        return self.code(tuple(s))

    def _leading(self, j: int) -> list[str]:
        """The Marks of the page that stand before its cell `j` with no word of its block before them."""
        if j not in self.before:
            self.before[j] = _marks_before(self.out, self.b[j].tok)
        return self.before[j]

    def _marks_after(self, x: int) -> list[str]:
        if x not in self.after:
            self.after[x] = _marks_after(self.out, self.b[x].tok)
        return self.after[x]

    def consume(self, st: int, i: int, j: int, x: int | None, aligned: bool = False) -> int | None:
        """The state after the window takes the gold's cell `i` (whose cell of the page is `x`, or none: it is
        deleted) at the output position `j`; None when the cells may not meet: the base of a gold Mark is
        never
        deleted, and is aligned only to a word a page Mark of the same text follows."""
        if i not in self.want:
            return st if x is None else self._met(self.take(st, x))
        key = (st, i, x, aligned)
        got = self.consumed.get(key, -1)
        if got == -1:
            got = self.consumed[key] = self._base(st, i, x, aligned)
        return got

    def _base(self, st: int, i: int, x: int | None, aligned: bool) -> int | None:
        if x is None:
            return self._met(st) if aligned else None  # (a swap aligns it)
        before = self.states[st]
        start = before[_R + 3] if before[_R] else 0  # the page Marks an earlier base of this word has used
        end = _held_to(self.want[i], self._marks_after(x), start)
        if end is None:
            return None
        st = self._met(self.take(st, x))
        if self.last_of_word[x]:
            return st
        s = self.states[st]
        return self.code((*s[:_R], True, *s[_R + 1 : _R + 3], end))

    def _met(self, st: int) -> int:
        """The state after a cell of the gold is met by one of the page: no word of it is being deleted."""
        if not self.priced:
            return st
        s = self.states[st]
        return st if not s[_R + 1] and not s[_R + 2] else self.code((*s[: _R + 1], False, 0, s[_R + 3]))

    def gone(self, st: int, i: int, j: int, dg: int) -> tuple[int | None, int]:
        """The state after the gold's cell `i` is deleted at the output position `j`, and its price (`dg`
        alone,
        but a gold word deleted whole pays its letters and one blank: a blank beside a Mark is free alone, not
        with the word that goes)."""
        if self.priced:
            return self._gone_priced(st, i, dg)
        return self.consume(st, i, j, None), dg

    def is_bracket_mark(self, i: int) -> bool:
        """Whether gold cell `i` is a bracket Mark enforced by the Mark law (`want`/`lead`)."""
        return i in self.bracket_marks

    def _gone_priced(self, st: int, i: int, dg: int) -> tuple[int | None, int]:
        if i in self.want:
            return None, dg  # (the base of a gold Mark is never deleted)
        c = self.gold[i]
        if self.is_bracket_mark(i):
            return st, dg  # (a gold bracket Mark is held by the page's Marks, never a deleted word)
        s = self.states[st]
        run, w, b = s[_R], s[_R + 1], s[_R + 2]
        price = dg
        if ucd.isspace(c.sym) or c.kind in ("s", "e", "b", "w"):
            if b == 2:
                price = 0  # the blank of the word that went before
            else:
                b = 1 if price > 0 else 0
            return self.code((*s[:_R], run, False, b, s[_R + 3])), price
        if self.first_cell[i]:
            w, b = True, (1 if b == 1 else 0)
        if self.last_cell[i]:
            if w and b == 0:
                price, b = dg + 1, 2
            elif w and b == 1:
                b = 3
            elif not w:
                b = 0
            w = False
        return self.code((*s[:_R], run, w, b, s[_R + 3])), price

    def consume_swap(self, st: int, i: int, j: int, j2: int) -> int | None:
        """The state after the gold's cells `i - 2` and `i - 1` are swapped against the page's cells from `j`
        to `j2`: their Marks are held in the gold's order, as for any base (`_base`)."""
        pairs = ((i - 2, j2), (i - 1, j))  # (the gold's cell, the page's cell it is aligned to), gold order
        before = self.states[st]
        used = {self.word_end[j]: before[_R + 3]} if before[_R] else {}  # the page Marks used, by page word
        for g, x in pairs:
            if g in self.want:
                end = _held_to(self.want[g], self._marks_after(x), used.get(self.word_end[x], 0))
                if end is None:
                    return None
                used[self.word_end[x]] = end
        st = self.take_run(self._met(st), j, j2 + 1)
        s = self.states[st]
        last = self.word_end[j2]
        if last > j2 and any(g in self.want for g, _ in pairs):  # it stops inside the word a Mark rests on
            return self._met(self.code((*s[:_R], True, *s[_R + 1 : _R + 3], used.get(last, 0))))
        return self._met(st)

    def take(self, st: int, x: int) -> int:
        """The state after the window takes the page's cell `x`."""
        key = (st, self.cell_sig[x], self.last_of_word[x])
        got = self.table.get(key)
        if got is None:
            s = self._take(self.states[st], self.facts[key[1]], self.keep_head, self.keep_tail)
            if s[_R] and self.last_of_word[x]:
                s = (
                    *s[:_R],
                    False,
                    *s[_R + 1 : _R + 3],
                    0,
                )  # the window has reached the end of the word a Mark follows
            got = self.table[key] = self.code(s)
        return got

    def take_run(self, st: int, lo: int, hi: int) -> int:
        """The state after the window takes the cells `lo` up to `hi`."""
        key = (st, lo, hi)
        got = self.runs.get(key)
        if got is None:
            got = st
            for x in range(lo, hi):
                got = self.take(got, x)
            self.runs[key] = got
        return got

    @staticmethod
    def _take(s: tuple, f: tuple, keep_head: bool = False, keep_tail: bool = False) -> tuple:
        (
            ph,
            S,
            C,
            M,
            Q,
            E,
            H,
            MK,
            NR,
            NRM,
            pC,
            pM,
            pQ,
            pE,
            pNR,
            pNRM,
            AC,
            AM,
            AQ,
            AE,
            SA,
            HA,
            MKA,
            ANR,
            ANRM,
            *tail,
        ) = s
        free, opt, cont, mark, qual, enum, oks, oke, is_j, mk_ok, nr_ok = f
        if not AC and cont:
            ANR = nr_ok
        if not AM and mark:
            ANRM = nr_ok
        AC, AM, AQ = AC or cont, AM or mark, AQ or qual
        AE = enum if cont else AE
        HA = oke
        stops_lead = not free or (not ph and keep_head and is_j)
        if not stops_lead and not ph:  # a leading free cell: left out of the trimmed window
            return (
                ph,
                S,
                C,
                M,
                Q,
                E,
                H,
                MK,
                NR,
                NRM,
                pC,
                pM,
                pQ,
                pE,
                pNR,
                pNRM,
                AC,
                AM,
                AQ,
                AE,
                SA,
                HA,
                MKA,
                ANR,
                ANRM,
                *tail,
            )
        if stops_lead and not ph:
            ph, S, MK = True, oks, mk_ok
            commit = True
        elif not free:
            commit = True
        else:
            commit = opt or (keep_tail and is_j)  # an optional (or tail marker) free cell stays at right edge
        if commit:
            if not C and pC:
                NR = pNR
            if not M and pM:
                NRM = pNRM
            C, M, Q = C or pC, M or pM, Q or pQ
            E = pE if pC else E
            pC = pM = pQ = pE = pNR = pNRM = False
            if not C and cont:
                NR = nr_ok
            if not M and mark:
                NRM = nr_ok
            C, M, Q = C or cont, M or mark, Q or qual
            E = enum if cont else E
            H = oke
        else:
            if not pC and cont:
                pNR = nr_ok
            if not pM and mark:
                pNRM = nr_ok
            pC, pM, pQ = pC or cont, pM or mark, pQ or qual
            pE = enum if cont else pE
        return (
            ph,
            S,
            C,
            M,
            Q,
            E,
            H,
            MK,
            NR,
            NRM,
            pC,
            pM,
            pQ,
            pE,
            pNR,
            pNRM,
            AC,
            AM,
            AQ,
            AE,
            SA,
            HA,
            MKA,
            ANR,
            ANRM,
            *tail,
        )

    def pending(self, st: int) -> bool:
        """Whether the window ends inside the page word a gold Mark rests on."""
        return bool(self.states[st][_R])

    def stands(self, st: int, cost: int) -> bool:
        """Whether a window that ends in state `st` at `cost` passes the filters."""
        (
            ph,
            S,
            C,
            M,
            Q,
            E,
            H,
            MK,
            NR,
            NRM,
            _,
            _,
            _,
            _,
            _,
            _,
            AC,
            AM,
            AQ,
            AE,
            SA,
            HA,
            MKA,
            ANR,
            ANRM,
            run,
            _,
            _,
            _,
        ) = self.states[st]
        if run:
            return False  # the window ends inside the page word a gold Mark rests on
        if ph:
            has, word, enum, left, right = C or M, Q, E and C, S, H
            mk_ok = MK
            rn_ok = NR if C else (NRM if M else True)
        else:
            has, word, enum, left, right = AC or AM, AQ, AE and AC, SA, HA
            mk_ok = MKA
            rn_ok = ANR if AC else (ANRM if AM else True)
        return bool(
            has
            and (cost == 0 or word)
            and not enum
            and (not self.spanning or (left and right))
            and (not self.keep_head or (mk_ok and rn_ok))
        )


def _held_to(want: list[str], page: list[str], start: int) -> int | None:
    """Where the gold's Marks `want` end among the page's `page` from `start`, in order (None: not held)."""
    at = start
    for w in want:
        while at < len(page) and page[at] != w:
            at += 1
        if at == len(page):
            return None
        at += 1
    return at


def _held(want: list[str], page: list[str]) -> bool:
    """Whether the gold's Marks `want` are among the page's `page`, in order (the page's others are free)."""
    it = iter(page)
    return all(any(w == p for p in it) for w in want)


def _skip(out: list[Token], y: int) -> bool:
    """A token a Mark may stand beyond: a blank, a Mark, or a `<br>` inside one block."""
    t = out[y]
    return t.cls in (SPACE, MARK) or (
        t.cls == BREAK and 0 < y < len(out) - 1 and out[y - 1].block == out[y + 1].block
    )


def _marks_after(out: list[Token], tok: int) -> list[str]:
    """The bracket Marks that follow the page token `tok`, through blanks, Marks and line breaks."""
    found, y = [], tok + 1
    while y < len(out) and _skip(out, y):
        if out[y].cls == MARK and out[y].text.startswith("["):
            found.append(mark_text(out[y]))
        y += 1
    return found


def _marks_before(out: list[Token], tok: int) -> list[str]:
    """The bracket Marks directly before the page token `tok` (through blanks, Marks and line breaks): a
    window
    that starts at it holds them, and no word of its own stands before them."""
    found, y = [], tok if 0 <= tok < len(out) and out[tok].cls == MARK else tok - 1
    while y >= 0 and _skip(out, y):
        if out[y].cls == MARK and out[y].text.startswith("["):
            found.append(mark_text(out[y]))
        y -= 1
    return found[::-1]


def _gold_marks(a: list[Cell], gold: list[Token]) -> tuple[dict[int, list[str]], list[str]]:
    """The gold's bracket Marks: for the cell of `a` that ends the word before them, the texts that follow it;
    and the texts of the Marks before every word."""
    last: dict[int, int] = {}
    for x, c in enumerate(a):
        if not ucd.isspace(c.sym):
            last[c.tok] = x
    want: dict[int, list[str]] = {}
    lead: list[str] = []
    for y, t in enumerate(gold):
        if t.cls != MARK or not t.text.startswith("["):
            continue
        z = y - 1
        while z >= 0 and _skip(gold, z):
            z -= 1
        text = mark_text(t)
        if z < 0 or gold[z].cls == BREAK or z not in last:
            lead.append(text)
        else:
            want.setdefault(last[z], []).append(text)
    return want, lead
