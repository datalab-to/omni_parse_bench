"""Output and gold token readings, page-run caching, and optional reading variants.

Owns `tokens_of_output`, `tokens_of_gold`, `_Reading`, struck/mark-free reading variants,
and the per-page context variables (`page_run`, `spanning`).
"""

import bisect
import contextlib
import contextvars
import dataclasses
import functools
from collections.abc import Sequence

from ..reading import fold, reader, views
from ..reading.classes import (
    is_category,
    DECIMAL_POINTS,
    MINUS_SIGNS,
    EXPONENT_OPERATOR_SET,
    FOOTNOTE_MARKS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_SIGNS,
)
from ..reading.reader import BREAK, MARK, QTY, SPACE, SYM, WORD, Token
from .cell_build.raised import wholly_raised_as_baseline
from .cell_build.roles import digit_run
from .cell_build.words import unit_exponent_mark
from .core import read_gold
from omni_parse_bench.reading import ucd

OPEN_SITE, CLOSE_SITE = "\x00", "\x01"  # the forms of an optional site, in `script_forms` with `sites`


@contextlib.contextmanager
def page_run():
    """Scope reusable readings and cells to a single page."""
    token = PAGE_RUN.set({})
    try:
        yield
    finally:
        PAGE_RUN.reset(token)


def page_cache() -> dict | None:
    return PAGE_RUN.get()


def spanning_active() -> bool:
    return SPANNING.get()


@contextlib.contextmanager
def spanning():
    """Scope the windows of the search to those that cover all of the output's text: the cell rule (a table
    cell is its whole text), read on the same readings as every other claim. A window that leaves any of the
    output's content cells outside it is dropped, in every reading the search makes of the output."""
    token = SPANNING.set(True)
    try:
        yield
    finally:
        SPANNING.reset(token)


def tokens_of_output(html: str, in_cell: bool = False, bare_lines: bool = False) -> list[Token]:
    """The tokens of a page under the one reader."""
    distinct = fold.DISTINCT_CURRENT.get()
    page = PAGE_RUN.get()
    key = ("output", html, in_cell, distinct)
    if page is not None and key in page:
        return page[key]
    read = _read_output(views.html(html).doc, distinct)
    tokens = _Reading(read)
    tokens.text = read.text
    tokens.tables = read.tables
    tokens.item_kinds = read.item_kinds
    tokens.heading_spans = read.heading_spans
    tokens.in_cell = in_cell
    if page is not None:
        page[key] = tokens
    return tokens


def view(reading: "_Reading", first: int, last: int, *, bare: bool = False) -> "_Reading":
    """The tokens `first..last` of the page's table tokens as a reading of their own, read as a table cell: a
    stretch of the one reading, not a second read of its text. With `bare`, a last raised run (a footnote
    mark) is left out."""
    if first >= last:
        lo = hi = reading[first].start if first < len(reading) else (reading[-1].end if reading else 0)
    else:
        lo, hi = reading[first].start, reading[last - 1].end

    def cut(tokens: "_Reading") -> "_Reading":
        starts, ends = tokens._offsets()
        return _Reading(tokens[bisect.bisect_left(starts, lo) : bisect.bisect_right(ends, hi)])

    out = cut(reading)
    if bare:
        # a trailing footnote note: the last raised run, of 1-3 letters or footnote marks, that is not a short
        # letter run glued after a whole number (`2023<sup>a</sup>` is a word's letters)
        kept = list(out)
        while kept and kept[-1].cls in (SPACE, BREAK):
            kept.pop()
        n = len(kept)
        while n and "sup" in kept[n - 1].markup:
            n -= 1
        note = "".join(t.text for t in kept[n:]).strip()
        if n == len(kept) or n == 0 or not 1 <= len(note) <= 3:
            return None
        if not all(ucd.isalpha(c) or c in FOOTNOTE_MARKS for c in note):
            return None
        before = getattr(reading, "text", "")[lo : kept[n].start]
        if (
            before
            and ucd.isdigit(before[-1])
            and 1 <= len(note) <= 3
            and all(ucd.isalpha(c) for c in note)
            and not (len(before) >= 2 and before[-2] in DECIMAL_POINTS and ucd.isdecimal(before[-1]))
        ):
            return None
        hi = kept[n - 1].end
        out = cut(reading)
    out.text = getattr(reading, "text", "")
    out.in_cell = True
    out.spaced = None
    return out


def tokens_of_gold(text: str, in_cell: bool = False) -> list[Token]:
    """The tokens of a gold text. Within one page the same text is one reading (one object), so what is built
    on a reading (its cells, its windows) is built once for every line of the page it is held against."""
    page = PAGE_RUN.get()
    if page is None:
        return _tokens_of_gold(text, in_cell)
    key = ("gold", text, in_cell, fold.DISTINCT_CURRENT.get())
    if key not in page:
        page[key] = _tokens_of_gold(text, in_cell)
    return page[key]


def tokens_of_gold_base(text: str) -> list[Token]:
    """The tokens of a gold text in its base reading: tokens struck whole are left out."""
    toks = tokens_of_gold(text)
    if not any(is_struck(t) for t in toks):
        return toks
    return [t for t in toks if not _struck(t)]


def _tokens_of_gold(text: str, in_cell: bool) -> list[Token]:
    tokens = _Reading(_page_passes(read_gold(text)))
    tokens.in_cell = in_cell
    return tokens


def is_struck_or_blank(t: Token) -> bool:
    return t.cls in (SPACE, BREAK) or _struck(t)


PAGE_RUN: contextvars.ContextVar[dict | None] = contextvars.ContextVar("chain_page_run", default=None)


def token_cache_key(page: dict, tokens) -> int:
    """O(1) identity key for `tokens` inside an active `page_run()` cache.

    Retains a strong reference to `tokens` in `page` for the lifetime of the `page_run()` context so Python
    cannot garbage-collect `tokens` and reuse its `id()` for a later list in the same page run.
    """
    tid = id(tokens)
    refs = page.get("_refs")
    if refs is None:
        refs = {}
        page["_refs"] = refs
    if tid not in refs:
        refs[tid] = tokens
    return tid


def page_reading(name, tokens, build, *args):
    """Reuse a deterministic alternate reading of these tokens within one page."""
    page = PAGE_RUN.get()
    if page is None:
        return build(tokens, *args)
    key = (name, token_cache_key(page, tokens), *args)
    cached = page.get(key)
    if cached is not None:
        return cached
    result = build(tokens, *args)
    page[key] = result
    return result


SPANNING: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_spanning", default=False)


class _Out(tuple):
    """Output read tokens with document `text`, `combed` flag, `item_kinds`, and `heading_spans`."""

    text: str = ""
    combed: bool = False
    item_kinds: dict = {}
    heading_spans: tuple = ()


def _page_passes(tokens) -> list[Token]:
    """The passes over a reading's tokens, the same for a page and a claim."""
    return wholly_raised_as_baseline(list(tokens))


@functools.lru_cache(maxsize=256)
def _read_output_cached(
    tokens: tuple[Token, ...],
    text: str,
    combed: bool,
    tables: tuple,
    list_items: tuple,
    headings: tuple,
    distinct: frozenset[str],
) -> tuple[Token, ...]:
    out = _Out(_page_passes(tokens))
    out.text = text
    out.combed = combed
    out.tables = _tables_on(tables, tokens, out)
    item_kinds: dict[int, str] = {}
    for li in list_items:
        if li.first < li.last:
            item_kinds.setdefault(tokens[li.first].line, li.kind)
            for t in tokens[li.first : li.last]:
                if t.cls != reader.BREAK and not (t.cls == reader.BULLET and not t.text):
                    item_kinds.setdefault(t.line, li.kind)
                    break
    out.item_kinds = item_kinds
    out.heading_spans = tuple(
        (h.level, tokens[h.first].start, tokens[h.last - 1].end)
        for h in headings
        if h.first < h.last
    )
    return out


def _read_output(
    doc: reader.Document | None, distinct: frozenset[str] = frozenset()
) -> tuple[Token, ...]:
    if doc is None:
        return _Out(())
    return _read_output_cached(
        tuple(doc.tokens),
        doc.text,
        doc.combed,
        tuple(doc.tables),
        tuple(doc.list_items),
        tuple(doc.headings),
        distinct,
    )


_read_output.cache_clear = lambda: (  # type: ignore[attr-defined]
    views.html.cache_clear(),
    _read_output_cached.cache_clear(),
)


def _tables_on(tables: list, read: Sequence[Token], passed: Sequence[Token]) -> list:
    """The reader's tables with their cells' token ranges placed on the tokens the page passes left (a pass
    may join tokens into one, as in a raised fraction): a range is the stretch of the document text its
    tokens cover, so it is found again by offset."""
    if len(passed) == len(read) or not tables:
        return tables
    starts = [t.start for t in passed]
    ends = [t.end for t in passed]

    def place(first: int, last: int) -> tuple[int, int]:
        if first >= last:
            at = bisect.bisect_left(starts, read[first].start) if first < len(read) else len(passed)
            return at, at
        return bisect.bisect_left(starts, read[first].start), bisect.bisect_right(ends, read[last - 1].end)

    def cell(c):
        first, last = place(c.first, c.last)
        return dataclasses.replace(c, first=first, last=last)

    return [dataclasses.replace(tb, cells=tuple(cell(c) for c in tb.cells)) for tb in tables]


class _Reading(list):
    """The tokens of a page or a claim, with the facts read once beside them (text, tables, cells)."""

    in_cell: bool = False
    spaced: list | None = None
    galts: dict | None = None
    text: str = ""
    tables: list = ()
    item_kinds: dict = {}
    heading_spans: tuple = ()
    cuts: list | None = None
    _optional_tokens: frozenset[int] | None = None

    @functools.cached_property
    def table_grids(self) -> tuple:
        """Placed `Table` grids for this reading, built once."""
        from ..tables import grids

        return grids(self)
    _offsets_val: tuple[tuple[int, ...], tuple[int, ...]] | None = None

    def _offsets(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Immutable (starts, ends) offsets cached once per `_Reading` for O(log N) `view()`/`cut()` (D1)."""
        if self._offsets_val is None:
            self._offsets_val = (
                tuple(t.start for t in self),
                tuple(t.end for t in self),
            )
        return self._offsets_val


RAISED = frozenset(SUPERSCRIPT_DIGITS + SUPERSCRIPT_SIGNS)


def struck_run(t: Token) -> bool:
    """Whether the token is in a struck element (`<s>`, `<del>`, a line-through style): an optional site."""
    return "s" in t.markup


def struck_overlay(t: Token) -> bool:
    """Whether some character of the token is drawn with a strike overlay: an optional site."""
    return any("strike" in m for m in t.marks)


def is_struck(t: Token) -> bool:
    """A struck token (an optional site): the one definition, for a cell stream and a character stream."""
    return struck_run(t) or struck_overlay(t)


def _struck(t: Token) -> bool:
    """A token struck whole: a struck run, or every character of it struck (`\\sout{b}` of a maths span)."""
    if t.cls not in (WORD, QTY, SYM, SPACE):
        return False
    return struck_run(t) or (struck_overlay(t) and all("strike" in m for m in t.marks))


def as_written(tokens: list[Token]) -> list[Token] | None:
    """The tokens marked to read without strike (`no_strike`), or None when no token has strike."""
    if not any(t.marks and any("strike" in m for m in t.marks) for t in tokens):
        return None
    out = _Reading(tokens)
    out.no_strike = True
    return out


def struck_sites(tokens: Sequence[Token]) -> set[int]:
    """The indices of the tokens a page leaves out when it is read without its struck runs: the tokens struck
    whole and the signs that go with a struck term (a token struck in part keeps its other characters: the
    cell stream drops the struck ones, `is_struck`). The one definition of what a struck run takes with it."""
    return {i for i, t in enumerate(tokens) if _struck(t)} | struck_term_signs(tokens)


def shown(tokens: Sequence[Token]) -> list[Token]:
    """The tokens a reader sees: every struck run left out (a struck run is a skippable site; the format and
    layout checks ask what the page shows, never read it as if present)."""
    gone = struck_sites(tokens)
    return [t for i, t in enumerate(tokens) if i not in gone]


def any_struck(tokens: Sequence[Token]) -> bool:
    """Whether the page holds a struck run (of a token or of a character of one)."""
    return any(is_struck(t) for t in tokens)


def struck_term_signs(tokens: Sequence[Token]) -> set[int]:
    """The indices of the signs that go with a struck term: where a struck run stands between two equal
    operator signs (`a+\\sout{b}+c`, `a+<del>q</del>+b`), the second joined the dropped term, so it is an
    optional site as the term is. Proposition:
    docs/scoring/laws.md#a-struck-terms-joining-sign-is-skippable-too."""
    signs: set[int] = set()
    n = len(tokens)
    struck = {i for i, t in enumerate(tokens) if _struck(t)}
    for i in sorted(struck):
        if i - 1 in struck:
            continue  # (a run is read from its first token)
        j = i
        while j + 1 < n and (j + 1 in struck or tokens[j + 1].cls == SPACE):
            j += 1
        if all(tokens[k].cls == SPACE for k in range(i, j + 1)):
            continue  # (a struck blank alone is no run)
        before = next((k for k in range(i - 1, -1, -1) if tokens[k].cls != SPACE), None)
        after = next((k for k in range(j + 1, n) if tokens[k].cls != SPACE), None)
        sign = [
            k is not None
            and k not in struck
            and tokens[k].cls == SYM
            and is_category(tokens[k].text[:1], "Sm")
            and tokens[k].text[:1] not in MINUS_SIGNS  # (a minus is no operator sign: the law)
            for k in (before, after)
        ]
        if all(sign) and tokens[before].text == tokens[after].text:
            signs.add(after)
        elif sign[0] and after is None:
            signs.add(before)  # (a struck term that ends the expression takes the sign before it)
        elif sign[1] and before is None:
            signs.add(after)  # (and one that opens it, the sign after it)
    return signs


def droppable_mark(
    base: list,
    i: int,
    key: frozenset = frozenset(),
    *,
    token: Token | None = None,
    after_idx: int | None = None,
) -> bool:
    """Whether the Mark `base[i]` is left out of the mark-free reading: a mark of the page that is no exponent
    (a raised glyph after a letter in the marks reading, the raised digit of a listed unit or of an operand of
    a listed operator: those readings are the older laws') and is not inside a word or between two numbers
    (it never joins or splits them)."""
    t = base[i] if token is None else token
    if "marks" in key and set(t.text) <= RAISED:
        return False
    nxt = i + 1 if after_idx is None else after_idx
    n_base = len(base)
    before_idx: list[int] = []
    j = i - 1
    while j >= 0 and len(before_idx) < 3:
        if base[j].cls != SPACE:
            before_idx.append(j)
        j -= 1
    before_idx.reverse()
    before = [base[k] for k in before_idx]
    after = None
    for k in range(nxt, n_base):
        if base[k].cls != SPACE:
            after = base[k]
            break
    host = before[-1] if before else None
    if len(before) >= 2 and before[-1].cls == WORD and before[-2].cls == SYM:
        op_j = before_idx[-2]
        op = before[-2]
        if op.text in EXPONENT_OPERATOR_SET:
            return False
        if (
            op.text == "-"
            and not (op.markup & {"typo_dash", "folded_dash"})
            and op_j > 0
            and base[op_j - 1].cls == SPACE
            and op_j + 1 < n_base
            and base[op_j + 1].cls == SPACE
        ):
            return False
    glued_before = host is not None and host.end == t.start and host.cls in (WORD, QTY)
    glued_after = nxt < n_base and base[nxt].start == t.end and base[nxt].cls in (WORD, QTY)
    if glued_before and host.cls == WORD and ucd.isdigit(host.canon[-1:]) and digit_run([t]):
        return False  # a raised digit run glued after a digit is that digit's exponent (D10), no mark
    follow = nxt
    prev_end = t.end
    digits_only = digit_run([t])
    while (
        follow < n_base
        and base[follow].start == prev_end
        and base[follow].cls in (MARK, SYM)
        and (
            base[follow].markup & {"sup", "sub"} or set(base[follow].text) <= RAISED | set("$^_{}0123456789")
        )
    ):
        prev_end = base[follow].end
        follow += 1  # the glued raised runs after it are one run with it
    if (
        digits_only
        and follow < n_base
        and base[follow].start == prev_end
        and base[follow].cls in (WORD, QTY)
        and ucd.isalnum(base[follow].canon[:1])
        and not base[follow].script
    ):
        return False  # glued before a letter or digit it is that token's own text, no mark at a word's end
    if glued_before and glued_after and not (host.script or base[nxt].script):
        return False  # inside a word: it costs its character (a CJK character is a word of its own)
    if host is not None and host.cls == QTY and after is not None and after.cls == QTY:
        return False  # between two numbers: never joins them
    if not glued_before and host is not None and host.cls in (WORD, QTY) and not t.text.startswith("["):
        return False  # a raised run set off by a blank from its word is a token of its own, no mark (law)
    if unit_exponent_mark(base, i, token=t):
        return False  # a unit exponent (`3250 m<sup>2</sup>`, `kg/m<sup>2</sup>`) is never a free mark
    return True


Reading = _Reading
