"""Output and gold token readings, page-run caching, and optional reading variants.

Owns `tokens_of_output`, `tokens_of_gold`, `_Reading`, struck/mark-free/literal reading variants,
and the per-page context variables (`page_run`, `slash_bounds`, `spanning`, `reading_alt`).
"""

import bisect
import collections
import contextlib
import contextvars
import difflib
import functools
import itertools
import re
from collections.abc import Iterable

from ..math import katexread
from ..reading import caps, reader
from ..reading.classes import (
    EXPONENT_OPERATORS,
    FOOTNOTE_MARKS,
    GROUP_MARKS,
    STRIKE_OVERLAYS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_SIGNS,
    THIN_SPACES,
    VULGAR_FRACTIONS,
)
from ..reading.reader import BREAK, MARK, MATH, QTY, SPACE, SYM, WORD, Token, combs, qtyscan
from ..reading.reader.case_fractions import case_fractions
from .cell_build.raised import math_degree_with_unit, wholly_raised_as_baseline
from .cell_build.words import _unit_exponent_mark
from .core import read_gold, reader_rules

# The most readings of one page a claim reads (`_reading_sets`): the page as printed, and the page with each
# set of its optional features (struck text, combs, footnote marks) taken out. A page with k of the features
# has
# 2**k readings; past this many it is read as printed and with all of its features out, no other mix.
MAX_READINGS = 4

# the most pairs of tokens of two readings of a page that are aligned where they differ (see `_twins`)
TWIN_CELLS = 250_000

UNSET = object()

_BARE_NUMBER = re.compile(
    rf"\d+(?:[{re.escape(GROUP_MARKS + THIN_SPACES)}]\d+)*[{re.escape(GROUP_MARKS)};:]?"
)


@contextlib.contextmanager
def page_run():
    """Scope reusable readings and cells to a single page."""
    token = _PAGE_RUN.set({})
    try:
        yield
    finally:
        _PAGE_RUN.reset(token)


def page_cache() -> dict | None:
    return _PAGE_RUN.get()


def spanning_active() -> bool:
    return _SPANNING.get()


@contextlib.contextmanager
def reading_alt():
    """Scope the reading of an output to the reader's rules without `alt_text_out`: image alt text (an `alt`
    attribute, a markdown image) is read as text, as the reader does when that rule is off. Only
    `tokens_of_output` reads it; a gold text is read as before. Used by `figure_text` alone."""
    token = _ALT.set(True)
    try:
        yield
    finally:
        _ALT.reset(token)


@contextlib.contextmanager
def slash_bounds(gold: str):
    """Read the output of a claim of a bare number (`0.23`, `12,5`) with a slash between two numbers as a
    bound of both, as a space is (law `slash_bounds`): `0.23/0.14` holds `0.23` and `0.14`. Any other claim
    reads `a/b` as one fraction."""
    token = _SLASH.set(bool(_BARE_NUMBER.fullmatch(gold.strip())))
    try:
        yield
    finally:
        _SLASH.reset(token)


@contextlib.contextmanager
def spanning():
    """Scope the windows of the search to those that cover all of the output's text: the cell rule (a table
    cell is its whole text), read on the same readings as every other claim. A window that leaves any of the
    output's content cells outside it is dropped, in every reading the search makes of the output."""
    token = _SPANNING.set(True)
    try:
        yield
    finally:
        _SPANNING.reset(token)


def tokens_of_output(html: str, in_cell: bool = False) -> list[Token]:
    use_slash = _SLASH.get() and bool(_HAS_SLASH.search(html))
    rules = (
        reader_rules() - ({"alt_text_out"} if _ALT.get() else frozenset())
        | ({"slash_bounds"} if use_slash else frozenset())
        | ({"in_cell"} if in_cell else frozenset())
    )
    page = _PAGE_RUN.get()
    key = ("output", html, rules)
    if page is not None and key in page:
        return page[key]
    read = _read_output(html, rules)
    tokens = _Reading(read)
    tokens.text = read.text
    tokens.in_cell = in_cell
    has_math = "quantity_spec" in rules and "math_spans" in rules and any(t.cls == MATH for t in tokens)
    tokens.src = (html, rules, has_math, read.combed)
    if page is not None:
        page[key] = tokens
    return tokens


def tokens_of_gold(text: str, in_cell: bool = False) -> list[Token]:
    rules = reader_rules() | ({"in_cell"} if in_cell else frozenset())
    tokens = _Reading(read_gold(text, rules))
    if "comb_runs" in rules and _SPACED_COMMA.search(text):
        # a segmented field with a spaced comma (`35 , 000`) is read joined, and also as written
        other = read_gold(text, rules | {"spaced_separators"})
        if [t.text for t in other] != [t.text for t in tokens]:
            tokens.spaced = _Reading(other)
    features = []
    if "comb_runs" in rules and combs.has_comb(text):
        features.append("comb")
    for removed in _reading_sets(features):
        written = read_gold(text, _feature_rules(rules, removed))
        if _shape(written) != _shape(tokens):
            if tokens.galts is None:
                tokens.galts = {}
            tokens.galts[removed] = _Reading(written)
    return tokens


def unstruck(tokens: list[Token]) -> list[Token] | None:
    """The page read without its struck-through text (`<s>`, `<strike>`, `<del>`, a strike overlay), as if it
    had never been written: its neighbors' blank one blank, a quantity and its unit across the gap one
    quantity. None when there is none. A struck run is text the page crossed out, so a text claim may read the
    page with it or without it."""
    bare = getattr(tokens, "bare", None)
    if bare is not None:
        return bare
    if not any(_struck(t) for t in tokens):
        return None
    dropped = dropped_struck(tokens)
    if not dropped:
        return None
    kept: list[Token] = []
    for i, t in enumerate(tokens):
        if i in dropped:
            continue
        if t.cls in (SPACE, BREAK) and kept and kept[-1].cls in (SPACE, BREAK):
            if t.cls == BREAK and kept[-1].cls == SPACE:
                kept[-1] = t
            continue
        kept.append(t)
    return kept


def is_struck_or_blank(t: Token) -> bool:
    return t.cls in (SPACE, BREAK) or _struck(t)


def with_literal(
    tokens: list[Token],
    literal: list[Token],
    folded: list[Token] | None = None,
    folded_blanks: list[Token] | None = None,
) -> list[Token]:
    reading = _Reading(tokens)
    reading.literal = literal
    reading.folded = folded
    reading.folded_blanks = folded_blanks
    return reading


def literal_slice(
    out: list[Token],
    first: int,
    stop: int,
    gold: list[Token] | None = None,
) -> list[Token] | None:
    """The tokens of `out[first:stop]` in the literal reading of an output with paired math (None when it has
    none),
    placed by offsets: the literal tokens that start inside the span of the slice."""
    literal = _literal_for(out, gold)
    if literal is None or first >= stop or first >= len(out):
        return None
    lo, hi = out[first].start, out[min(stop, len(out)) - 1].end
    return [t for t in literal if lo <= t.start < hi]


def rendered_slices(
    out: list[Token],
    first: int,
    stop: int,
    gold: list[Token] | None = None,
) -> list[list[Token]]:
    """The tokens of `out[first:stop]` in each reading of the output that renders its math spans as text
    (the blanks TeX drops, and the blanks the author wrote), placed by offsets as `literal_slice` does. Empty
    for a gold that holds math (it keeps its own reading, `_literal_for`) and for an output with no math."""
    if (gold is not None and any(t.math for t in gold)) or first >= stop or first >= len(out):
        return []
    lo, hi = out[first].start, out[min(stop, len(out)) - 1].end
    return [
        [t for t in read if lo <= t.start < hi]
        for read in (getattr(out, "folded", None), getattr(out, "folded_blanks", None))
        if read is not None
    ]


_PAGE_RUN: contextvars.ContextVar[dict | None] = contextvars.ContextVar("chain_page_run", default=None)


def _page_reading(name, tokens, build, *args):
    """Reuse a deterministic alternate reading of these tokens within one page."""
    page = _PAGE_RUN.get()
    if page is None:
        return build(tokens, *args)
    key = (name, id(tokens), *args)
    cached = page.get(key)
    if cached is not None and cached[0] is tokens:
        return cached[1]
    result = build(tokens, *args)
    page[key] = (tokens, result)
    return result


page_reading = _page_reading

_SLASH: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_slash", default=False)

_ALT: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_alt", default=False)

_SPANNING: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_spanning", default=False)


class _Out(tuple):
    """The tokens of an output read, with the document text they point into."""

    text: str = ""
    combed: bool = False  # a comb was joined in it (`Document.combed`)


@functools.lru_cache(maxsize=256)
def _read_output(html: str, rules: frozenset[str]) -> tuple[Token, ...]:
    if "quantity_spec" in rules:
        html = html.replace("\u200b", "")  # grid1 L7: a zero-width space is invisible: no token, no break
    doc = reader.read(html, rules=rules)
    out = _Out(
        case_fractions(math_degree_with_unit(wholly_raised_as_baseline(doc.tokens)))
        if "quantity_spec" in rules
        else doc.tokens
    )
    out.text = doc.text
    out.combed = doc.combed
    return out


def _lone_digit_span(t: Token) -> bool:
    """Whether the math token is a lone raised or lowered digit run (`p$^{1}$`, `p$_{1}$`), which reads as
    `<sup>1</sup>` and `<sub>1</sub>` do (law: text claims never fork): its `$`, `^` and braces are no
    literal text to be dropped as free symbols around a gold's number, whatever other spans the page holds."""
    return t.cls == MATH and (
        katexread.raised_digits_only(t.text, caps.MARK_CHARS) is not None
        or katexread.is_lowered_digits(t.text)
    )


class _Reading(list):
    """The tokens of an output read with its dollar spans paired as math, carrying the literal reading too
    (
    M1: math pairing on an output is add-only, every `$` stays a literal character beside the paired
    reading)."""

    in_cell: bool = False  # the page is read as a table cell's text
    spaced: list | None = None  # a gold read with its spaced decimal separators kept (`tokens_of_gold`)
    galts: dict | None = None  # a gold read with its combs as written, its raised runs marks or text
    # the document text the tokens' offsets point into (the cut readings re-read it)
    text: str = ""
    cuts: list | None = None  # the cut parts of its Codes, read once (`_cut_parts`)
    src: tuple[str, frozenset[str], bool, bool] | None = None  # (html, rules, has_math, read_combed)
    _literal_val: object = UNSET
    _folded_val: object = UNSET
    _folded_blanks_val: object = UNSET
    _bare_val: object = UNSET
    _alts_val: object = UNSET

    @property
    def literal(self) -> list | None:
        if self._literal_val is not UNSET:
            return self._literal_val
        if (
            self.src is None
            or not self.src[2]
            or not any(t.cls == MATH and not _lone_digit_span(t) for t in self)
        ):
            self._literal_val = None
            return None
        html, rules = self.src[0], self.src[1]
        self._literal_val = _literal(self, _read_output(html, rules - {"math_spans"}))
        return self._literal_val

    @literal.setter
    def literal(self, value: list | None) -> None:
        self._literal_val = value

    @property
    def folded(self) -> list | None:
        if self._folded_val is not UNSET:
            return self._folded_val
        if self.src is None or not self.src[2]:
            self._folded_val = None
            return None
        html, rules = self.src[0], self.src[1]
        self._folded_val = _literal_fold(self, _read_output(html, (rules - {"math_spans"}) | {"math_fold"}))
        return self._folded_val

    @folded.setter
    def folded(self, value: list | None) -> None:
        self._folded_val = value

    @property
    def folded_blanks(self) -> list | None:
        if self._folded_blanks_val is not UNSET:
            return self._folded_blanks_val
        if self.src is None or not self.src[2]:
            self._folded_blanks_val = None
            return None
        html, rules = self.src[0], self.src[1]
        blanked = _read_output(html, (rules - {"math_spans"}) | {"math_fold", "math_blanks"})
        self._folded_blanks_val = _literal_fold(self, blanked)
        return self._folded_blanks_val

    @folded_blanks.setter
    def folded_blanks(self, value: list | None) -> None:
        self._folded_blanks_val = value

    @property
    def bare(self) -> list | None:
        if self._bare_val is not UNSET:
            return self._bare_val
        if self.src is None:
            self._bare_val = None
            return None
        html, rules = self.src[0], self.src[1]
        if any("s" in t.markup or any("strike" in m for m in t.marks) for t in self):
            bare_read = _read_output(html, rules | {"strike_free"})
            if bare_read.text != self.text:
                reading = _Reading(bare_read)
                reading.text = bare_read.text
                self._bare_val = reading
                return reading
        self._bare_val = None
        return None

    @bare.setter
    def bare(self, value: list | None) -> None:
        self._bare_val = value

    @property
    def alts(self) -> dict | None:
        if self._alts_val is not UNSET:
            return self._alts_val
        if self.src is None:
            self._alts_val = None
            return None
        html, rules, _has_math, combed = self.src
        features = []
        if self.bare is not None:
            features.append("struck")
        overlay = None
        if any(c in html for c in STRIKE_OVERLAYS):
            overlay = _read_output(html, rules | {"overlay_free"})
            if overlay.text == self.text:
                overlay = None
        if combed:
            features.append("comb")
        marks_html = html
        if _MARKS_HTML.search(html):
            marks_html = _SUP_BEFORE_UNIT.sub(_apart_mark, html)
            if _shape(_read_output(marks_html, _feature_rules(rules, {"marks"}))) != _shape(self):
                features.append("marks")
        built: dict | None = None
        for removed in _reading_sets(features):
            if removed == {"struck"}:
                continue
            alt = _read_output(marks_html if "marks" in removed else html, _feature_rules(rules, removed))
            reading = _Reading(alt)
            reading.text = alt.text
            if built is None:
                built = {}
            built[removed] = reading
        if overlay is not None:
            if built is None:
                built = {}
            built[frozenset({"overlay"})] = _Reading(overlay)
            built[frozenset({"overlay"})].text = overlay.text
        self._alts_val = built
        _mark_free_reading(self)
        return self._alts_val

    @alts.setter
    def alts(self, value: dict | None) -> None:
        self._alts_val = value


_RAISED = frozenset(SUPERSCRIPT_DIGITS + SUPERSCRIPT_SIGNS)

# a page that may hold a footnote mark in another reading: a raised run, a raised glyph, a bracketed number
_MARKS_HTML = re.compile(
    rf"<\s*sup\b|\[|[{SUPERSCRIPT_DIGITS}{SUPERSCRIPT_SIGNS}]",
    re.I,
)

_SUP_BEFORE_UNIT = re.compile(r"(\d\s*)<sup>\s*(\d{1,3})\s*</sup>(\s+)([^\W\d_]+)")


def _apart_mark(m: re.Match) -> str:
    if not qtyscan.is_short_letter_run(m[4]):
        return m[0]
    return f"{m[1]}<sup>{'†' * len(m[2])}</sup>{m[3]}{m[4]}"


def _shape(tokens) -> list[tuple[str, str]]:
    return [(t.cls, t.text) for t in tokens]


def _feature_rules(rules: frozenset[str], removed: Iterable[str]) -> frozenset[str]:
    """The reader's rules for the page read with the optional features `removed` taken out: struck text
    dropped, combs as written, every raised or bracketed run a mark."""
    removed = frozenset(removed)
    out = set(rules)
    if "struck" in removed:
        out.add("strike_free")
    if "comb" in removed:
        out.discard("comb_runs")
    if "marks" in removed:
        out.add("marks_any")
    return frozenset(out)


# the optional features of a page and the readings each adds: struck text (read without it), combs (as
# written),
# footnote marks (every raised or bracketed run a mark, and none a mark: a mark removed, a mark kept as text)
FEATURES = {"struck": ("struck",), "comb": ("comb",), "marks": ("marks",)}


def _reading_sets(features: list[str]) -> list[frozenset[str]]:
    """The sets of optional features a page is read with removed, besides none (the page as printed): one
    value of each feature it has, or none of it. Past `MAX_READINGS` readings (the page as printed counts) it
    is read as printed and with all its features out (the first value of each), no other mix."""
    values = [(None, *FEATURES[f]) for f in features]
    count = 1
    for v in values:
        count *= len(v)
    if count > MAX_READINGS:
        return [frozenset(f for f in features)] if features else []
    sets = []
    for pick in itertools.product(*values):
        chosen = frozenset(v for v in pick if v is not None)
        if chosen:
            sets.append(chosen)
    return sets


def _struck(t: Token) -> bool:
    return "s" in t.markup and t.cls in (WORD, QTY, SYM, SPACE, MATH)


def dropped_struck(tokens: list[Token]) -> set[int]:
    """The indices of the struck tokens that the page read without its struck text drops: every struck token
    (a struck blank at the edge of a run is no part of the run and stays), however long the run."""
    dropped: set[int] = set()
    i, n = 0, len(tokens)
    while i < n:
        if not _struck(tokens[i]) or tokens[i].cls == SPACE:
            i += 1
            continue
        j = last = i
        while j < n:
            if _struck(tokens[j]) and tokens[j].cls != SPACE:
                last = j
            elif not (tokens[j].cls in (SPACE, BREAK) or _struck(tokens[j])):
                break
            j += 1
        dropped.update(k for k in range(i, last + 1) if _struck(tokens[k]))
        i = last + 1
    return dropped


def _bare_origin(full: str, bare: str, deleted: list[tuple[int, int]]) -> list[int]:
    """For each offset of the page read without its struck text, the offset of the same character in the page
    read with it (the bare text is the full text less the struck spans and the blanks that collapsed)."""
    skip = bytearray(len(full) + 1)
    for a, b in deleted:
        skip[a:b] = b"\x01" * (b - a)
    origin, i = [], 0
    for ch in bare:
        while i < len(full) and (skip[i] or full[i] != ch):
            i += 1
        origin.append(min(i, max(len(full) - 1, 0)))
        i += 1
    origin.append(len(full))
    return origin


def _token_starts(tokens: list[Token]) -> list[int]:
    """Cached `[t.start for t in tokens]` within a page run."""
    page = _PAGE_RUN.get()
    if page is not None:
        key = ("starts", id(tokens))
        cached = page.get(key)
        if cached is not None and cached[0] is tokens:
            return cached[1]
        starts = [t.start for t in tokens]
        page[key] = (tokens, starts)
        return starts
    return [t.start for t in tokens]


def _literal_for(out: list[Token], gold: list[Token] | None) -> list[Token] | None:
    """The literal reading of an output with paired math that a gold is read against: a gold that holds a math
    span is read as the text view reads it (`fold`,), so the output's literal reading is
    read so too; any other gold meets the literal `$` (a plain `105` is not `$10^5$`)."""
    if gold is not None and any(t.math for t in gold):
        return getattr(out, "folded", None)
    return getattr(out, "literal", None)


# the lengths of the runs of items that cut a longer stretch, shortest first (see `_matching`)
_ANCHOR_RUNS = (1, 2, 4, 8, 16)


def _matching(left: list, right: list) -> list[tuple[int, int, int]]:
    """The runs `(i, j, size)` of equal items two readings share, in order. A stretch the readings differ over
    in at most TWIN_CELLS pairs is aligned by difflib. A longer one is cut at the items each reading holds
    exactly once (in order, the longest such chain; where there is none, the runs of 2, 4, 8 and 16 items each
    reading holds exactly once), and what lies between two of them is aligned the same way; where no such
    run cuts a stretch that is still over the bound, its items have no twin (difflib is quadratic in it; law
    `bounded_pages`)."""
    out: list[tuple[int, int, int]] = []
    todo = [(0, len(left), 0, len(right))]
    while todo:
        l0, l1, r0, r1 = todo.pop()
        while l0 < l1 and r0 < r1 and left[l0] == right[r0]:
            l0, r0 = l0 + 1, r0 + 1
            if not out or out[-1][0] + out[-1][2] != l0 - 1 or out[-1][1] + out[-1][2] != r0 - 1:
                out.append((l0 - 1, r0 - 1, 1))
            else:
                out[-1] = (out[-1][0], out[-1][1], out[-1][2] + 1)
        t0, t1 = l1, r1
        while l0 < t0 and r0 < t1 and left[t0 - 1] == right[t1 - 1]:
            t0, t1 = t0 - 1, t1 - 1
        tail = (t0, t1, l1 - t0)
        if l0 < t0 and r0 < t1:
            if (t0 - l0) * (t1 - r0) <= TWIN_CELLS:
                m = difflib.SequenceMatcher(None, left[l0:t0], right[r0:t1], autojunk=False)
                out.extend((l0 + i, r0 + j, size) for i, j, size in m.get_matching_blocks() if size)
            else:
                for n in _ANCHOR_RUNS:
                    # the runs of n items each reading holds exactly once, in order (the longest such
                    # chain); n grows only where no shorter run cuts the stretch
                    runs_l = [tuple(left[i : i + n]) for i in range(l0, t0 - n + 1)]
                    runs_r = [tuple(right[j : j + n]) for j in range(r0, t1 - n + 1)]
                    once_l, once_r = collections.Counter(runs_l), collections.Counter(runs_r)
                    where = {x: j for j, x in enumerate(runs_r, r0) if once_r[x] == 1}
                    pairs = [
                        (i, where[x])
                        for i, x in enumerate(runs_l, l0)
                        if once_l[x] == 1 and x in where and _beside(left, right, i, where[x], n)
                    ]
                    chain_ = _increasing(pairs)
                    if chain_:
                        pi, pj = l0, r0
                        for i, j in chain_:
                            if i < pi or j < pj:
                                continue
                            todo.append((pi, i, pj, j))
                            out.append((i, j, n))
                            pi, pj = i + n, j + n
                        todo.append((pi, t0, pj, t1))
                        break
        if tail[2]:
            out.append(tail)
    out.sort()
    return out


def _beside(left: list, right: list, i: int, j: int, n: int) -> bool:
    """Whether the run of n items at `i` in `left` and at `j` in `right` has an equal item before it or after
    it in both: a run that nothing around it shares (`4.90` before `(` in one reading, between two
    backslashes of a span in the other) is a chance twin, not a place the readings share."""
    before = i > 0 and j > 0 and left[i - 1] == right[j - 1]
    after = i + n < len(left) and j + n < len(right) and left[i + n] == right[j + n]
    return before or after


def _increasing(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The longest chain of `pairs` (sorted by first) whose seconds increase."""
    tails: list[int] = []  # the least second at the end of a chain of each length
    at: list[int] = []  # the pair index at the end of it
    back = [-1] * len(pairs)
    for n, (_, j) in enumerate(pairs):
        k = bisect.bisect_left(tails, j)
        if k == len(tails):
            tails.append(j)
            at.append(n)
        else:
            tails[k], at[k] = j, n
        back[n] = at[k - 1] if k else -1
    out = []
    n = at[-1] if at else -1
    while n >= 0:
        out.append(pairs[n])
        n = back[n]
    return out[::-1]


def _twins(tokens: list[Token], read) -> list[int]:
    """For each token of `read`, the index of its twin in the paired reading `tokens` (the same text, in the
    same order, in the same block), or -1. The readings differ only in how a math span is read (a span never
    crosses a block), so what they share is aligned. Blanks are left out of the alignment (one inside a span
    would match the blank of any other place) and each blank takes the twin its neighbour's twin leaves beside
    it; a line break is aligned, and holds a gap to the one cell or line it lies in."""
    a = [n for n, t in enumerate(tokens) if t.cls != SPACE]
    b = [n for n, t in enumerate(read) if t.cls != SPACE]
    ta, tb = [(tokens[n].text, tokens[n].block) for n in a], [(read[n].text, read[n].block) for n in b]
    head = 0
    while head < min(len(a), len(b)) and ta[head] == tb[head]:
        head += 1
    tail = 0
    while tail < min(len(a), len(b)) - head and ta[len(a) - 1 - tail] == tb[len(b) - 1 - tail]:
        tail += 1
    twin = [-1] * len(read)
    for n in range(head):
        twin[b[n]] = a[n]
    for n in range(tail):
        twin[b[len(b) - 1 - n]] = a[len(a) - 1 - n]
    left, right = ta[head : len(a) - tail], tb[head : len(b) - tail]
    for i, j, size in _matching(left, right):
        for n in range(size):
            twin[b[head + j + n]] = a[head + i + n]
    taken = {i for i in twin if i >= 0}
    for n, t in enumerate(read):  # a blank beside a twin: the blank the paired reading has beside its twin
        if t.cls != SPACE:
            continue
        for near, step in ((n - 1, 1), (n + 1, -1)):
            if 0 <= near < len(read) and twin[near] >= 0:
                i = twin[near] + step
                if 0 <= i < len(tokens) and i not in taken and tokens[i].text == t.text:
                    twin[n] = i
                    taken.add(i)
                    break
    return twin


def _anchored(tokens: list[Token], read) -> list[Token]:
    """The tokens of `read` carrying offsets in the paired reading's text. A token with a twin in the paired
    reading takes the twin's offsets; the tokens between two twins (a math span read another way, a span the
    paired reading did not take as math, the `$` of a literal one) keep their layout from the twin before
    them, held inside what lies between the two twins in the paired reading, and the last of them ends where
    it ends. Offsets here are never raw offsets of `read`, whatever the spans of the two readings are."""
    twin = _twins(tokens, read)
    nxt = [0] * len(read)  # where the next twin starts in the paired text
    end_of_text = tokens[-1].end if tokens else 0
    hi = end_of_text
    for n in range(len(read) - 1, -1, -1):
        if twin[n] >= 0:
            hi = tokens[twin[n]].start
        nxt[n] = hi
    out = []
    lo, read_lo = 0, 0  # the end of the last twin, in the paired text and in `read`
    for n, t in enumerate(read):
        if twin[n] >= 0:
            p = tokens[twin[n]]
            out.append(t.replace(start=p.start, end=p.end))
            lo, read_lo = p.end, t.end
            continue
        top = nxt[n]
        start, end = lo + t.start - read_lo, lo + t.end - read_lo
        if top > lo:
            start = max(lo, min(start, top - 1))
            end = max(start + 1, min(end, top))
            if n + 1 == len(read) or twin[n + 1] >= 0:
                end = top  # the last of them ends where the next twin starts
        else:
            start, end = lo, lo + 1
        out.append(t.replace(start=start, end=end))
    return out


def _literal_fold(tokens: list[Token], read) -> list[Token]:
    """The reading with every math span read as the text view reads it (`fold` of its source); its tokens
    inside a span carry `math` (their letters are exact). They are placed on the paired reading's offsets
    (`_anchored`): a span's tokens inside the paired `Math` token, and what follows it where the paired
    reading has it, whether the spans of the two readings pair up or not."""
    return _anchored(tokens, read)


def _literal(tokens: list[Token], read) -> list[Token]:
    """The reading with every `$` literal, placed on the paired reading's offsets (`_anchored`); its tokens
    inside a paired span carry `math` (their letters are exact)."""
    spans = sorted((t.start, t.end) for t in tokens if t.cls == MATH)
    starts = [a for a, _ in spans]
    ends: list[int] = []
    for _, end in spans:
        ends.append(max(ends[-1], end) if ends else end)
    lone = sorted((t.start, t.end, t) for t in tokens if _lone_digit_span(t))
    out = []
    for t in _anchored(tokens, read):
        if any(a <= t.start < b for a, b, _ in lone):
            continue  # a lone digit span keeps its raised reading (below), no literal `$`, `^` or braces
        i = bisect.bisect_right(starts, t.start) - 1
        out.append(t.replace(math=True) if i >= 0 and t.start < ends[i] else t)
    out.extend(t for _, _, t in lone)
    out.sort(key=lambda t: t.start)
    return out


_HAS_SLASH = re.compile(
    r"(?<!<)/(?!>)"
    rf"|[\u2044\u2215\uff0f\u29f8\u215f\u2100\u2101\u2105\u2106{VULGAR_FRACTIONS}]"
    r"|\\frac"
    r"|&(?:sol|frasl);"
    r"|&#0*(?:47|8260|8725|10744|65295)(?![0-9])"
    r"|&#[xX]0*(?:2[fF]|2044|2215|29[fF]8|[fF][fF]0[fF])(?![0-9A-Fa-f])"
)

_MARK_SYMBOLS = frozenset(FOOTNOTE_MARKS)

_OPERATORS = frozenset(EXPONENT_OPERATORS)


def _droppable_mark(base: list, i: int, key: frozenset) -> bool:
    """Whether the Mark `base[i]` is left out of the mark-free reading: a mark of the page that is no exponent
    (a raised glyph after a letter in the marks reading, the raised digit of a listed unit or of an operand of
    a listed operator: those readings are the older laws') and is not inside a word or between two numbers
    (it never joins or splits them)."""
    t = base[i]
    if "marks" in key and set(t.text) <= _RAISED:
        return False
    # a wall of marks is no footnote: more than a few in a row (blanks between) stay,
    # so words are not joined across it
    lo = hi = i
    while lo > 0 and base[lo - 1].cls in (MARK, SPACE):
        lo -= 1
    while hi + 1 < len(base) and base[hi + 1].cls in (MARK, SPACE):
        hi += 1
    if sum(1 for x in base[lo : hi + 1] if x.cls == MARK) > 3:
        return False
    before_idx = [j for j in range(i) if base[j].cls != SPACE][-3:]
    before = [base[j] for j in before_idx]
    after = next((x for x in base[i + 1 :] if x.cls != SPACE), None)
    host = before[-1] if before else None
    if len(before) >= 2 and before[-1].cls == WORD and before[-2].cls == SYM:
        op_j = before_idx[-2]
        op = before[-2]
        if op.text in _OPERATORS:
            return False
        if (
            op.text == "-"
            and not (op.markup & {"typo_dash", "folded_dash"})
            and op_j > 0
            and base[op_j - 1].cls == SPACE
            and op_j + 1 < len(base)
            and base[op_j + 1].cls == SPACE
        ):
            return False
    glued_before = host is not None and host.end == t.start and host.cls in (WORD, QTY)
    glued_after = i + 1 < len(base) and base[i + 1].start == t.end and base[i + 1].cls in (WORD, QTY)
    if glued_before and glued_after and not (host.script or base[i + 1].script):
        return False  # inside a word: it costs its character (a CJK character is a word of its own)
    if host is not None and host.cls == QTY and after is not None and after.cls == QTY:
        return False  # between two numbers: never joins them
    if _unit_exponent_mark(base, i):
        return False  # a unit exponent (`3250 m<sup>2</sup>`, `kg/m<sup>2</sup>`) is never a free mark
    return True


def _mark_free_reading(tokens: _Reading) -> None:
    """The page's tokens with every footnote Mark left out, the symbol marks glued after one with it
    (`Smith<sup>1</sup>†`) and the blank that followed it merged into the one before. Add-only, one more
    reading on the tokens the folds have already read: a mark that sits where a fold reads (`½<sup>1</sup>`,
    `中文<sup>1</sup>测试`, `A·B<sup>1</sup>`) is left out of the folded text as of the plain one. Each of
    the page's other readings (struck out, combs as written, raised runs marks) gets its own mark-free one."""
    readings = [(frozenset(), tokens)]
    readings += [(k, v) for k, v in list((tokens.alts or {}).items())]
    if tokens.bare is not None:
        readings.append((frozenset({"struck"}), tokens.bare))
    for key, base in readings:
        if not any(t.cls == MARK for t in base):
            continue
        out: list = []
        after_mark = False
        dropped = False
        for i, t in enumerate(base):
            if t.cls == MARK and _droppable_mark(base, i, key):
                after_mark = dropped = True
                continue
            if after_mark and t.cls == SYM and t.text in _MARK_SYMBOLS:
                continue
            after_mark = False
            if t.cls == SPACE and out and out[-1].cls == SPACE:
                continue
            out.append(t)
        if not dropped:
            continue
        alt = _Reading(out)
        alt.text = getattr(base, "text", "")
        if tokens.alts is None:
            tokens.alts = {}
        tokens.alts[key | {"nomark"}] = alt


_SPACED_COMMA = re.compile(r"\d , ?\d|\d ?, \d")
