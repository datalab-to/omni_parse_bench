"""The normalizer chain Id < Text < Cased < Words and the one distance.

A claim is read at one point of the chain. The point fixes how the gold and the output are read (the same for
both) and which edits are free:

    Id      every character the reader holds
    Text    typography folded (the reader's Id -> Text fold); footnote marks kept; a wrapped hyphen of the
            output free
    Cased   footnote marks deleted; a space of the gold free; a space between two Hangul syllables or two
            phrase-spaced clusters free on both sides; a line or block break free
    Words   case of words folded (`lower()`, with `İ` as `i` first); a quantity keeps its case

`windows` is the one search: the output's windows, at token edges, within `k` edits of the gold under the OSA
distance over grapheme clusters. A quantity is one atomic symbol: it matches its own spelling for nothing and
any other edit touching one costs more than any budget. Every rule here is named, so a verdict can say
which rule decided it (`blame`).

Tokens are fixed per output (the reader), so a window at one point is a window at every coarser one: the
raw candidates only grow along the chain (law L1). A candidate is identified by the content tokens it covers.
"""

from __future__ import annotations

import bisect
import collections
import contextlib
import contextvars
import dataclasses
import difflib
import functools
import itertools
import re
import unicodedata
from collections.abc import Iterable

from . import equiv
from . import search as chain_search
from ..math import mark_lattice, quantity
from ..reading import reader
from ..reading.reader import qtyscan
from ..reading.reader.htmltree import struck_run_dropped
from .cell_build.roles import merge_role, role_change
from ..reading.reader.case_fractions import case_fractions
from .cell_build.raised import math_degree_with_unit, wholly_raised_as_baseline
from .cell_build import cells as _cells
from .cell_build import lists
# test-facing names: caches cleared and seams priced by name
from .cell_build.spacing import _seams  # noqa: F401
from .cell_build.roles import _is_code_text, _norm_read, _roles_differ  # noqa: F401
from .core import (  # noqa: F401
    CASED,
    CHAIN_RULES,
    EXACT,
    ID,
    INF,
    POINTS,
    RANK,
    TEXT,
    WORDS,
    Cell,
    Window,
    _mark_text,
    _read_gold,
    reader_rules,
    rules_now,
)
from ..reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token  # noqa: F401


_PAGE_RUN: contextvars.ContextVar[dict | None] = contextvars.ContextVar("chain_page_run", default=None)


@contextlib.contextmanager
def page_run():
    """Scope reusable readings and cells to a single page."""
    token = _PAGE_RUN.set({})
    try:
        yield
    finally:
        _PAGE_RUN.reset(token)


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


_SLASH: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_slash", default=False)
_ALT: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_alt", default=False)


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


_SPANNING: contextvars.ContextVar[bool] = contextvars.ContextVar("chain_spanning", default=False)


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


def cells(tokens, point, *, gold, rules=None, keep_marks=False, free_marks=False, lists_anywhere=False):
    page = _PAGE_RUN.get()
    if page is None:
        return _cells(
            tokens, point, gold=gold, rules=rules, keep_marks=keep_marks, free_marks=free_marks,
            lists_anywhere=lists_anywhere,
        )
    effective_rules = rules_now() if rules is None else frozenset(rules)
    key = (
        "cells", id(tokens), point, gold, effective_rules, keep_marks, free_marks, equiv.key(),
        lists_anywhere,
    )
    cached = page.get(key)
    if cached is not None and cached[0] is tokens:
        return list(cached[1])
    result = _cells(
        tokens, point, gold=gold, rules=effective_rules, keep_marks=keep_marks, free_marks=free_marks,
        lists_anywhere=lists_anywhere,
    )
    page[key] = (tokens, tuple(result))
    return result


def _windows_read(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """`_windows_read_base` with the currency join (`currency_break_number`) and the sign join
    (`sign_break_number`) as add-only readings: the plain reading, a sign and its number apart, is always
    read; the windows of the joined reading are added to it, so a join only turns a fail into a pass."""
    rules = rules_now() if rules is None else frozenset(rules)
    joins = frozenset({"currency_join", "sign_join"})
    found = _windows_read_base(gold, out, point, k, whole=whole, rules=rules - joins)
    has_sign = any(t.cls == SYM and len(t.text) == 1 for t in out)
    for join in ("currency_join", "sign_join"):
        if join not in rules or not has_sign:
            continue
        more = _windows_read_base(gold, out, point, k, whole=whole, rules=(rules - joins) | {join})
        if whole:
            found = found or more
            continue
        have = {(w.first, w.last, w.lo) for w in found}
        extra = [w for w in more if (w.first, w.last, w.lo) not in have]
        if extra:
            found = sorted(found + extra, key=lambda w: (w.first, -w.last))
    return found


def _windows_read_base(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the raw candidates. Identified by
    the content tokens they cover, the cheapest per identity. With `gold_glued_units` the gold is also read
    with the space between a number and its unit, `%` or currency sign taken out (`10 kg` as `10kg`)."""
    rules = rules_now() if rules is None else frozenset(rules)
    found = _windows(gold, out, point, k, whole, rules)
    alternatives = []
    if "gold_glued_units" in rules and point in (CASED, WORDS):
        alternatives.append(_glued_units(gold))
    spaced = getattr(gold, "spaced", None)
    if point in (CASED, WORDS):
        # `878519 , 878520` is joined by the reader; the blanks it had are still free beside the comma
        alternatives.append(spaced)
    for other in alternatives:
        if other is None:
            continue
        more = _windows(
            other, out, point, k, whole, rules | {"spaced_separators"} if other is spaced else rules,
        )
        if whole:
            found = found or more
        else:
            have = {(w.first, w.last, w.lo) for w in found}
            found = sorted(
                found + [w for w in more if (w.first, w.last, w.lo) not in have],
                key=lambda w: (w.first, -w.last),
            )
    return found


class _Reading(list):
    """The tokens of an output read with its dollar spans paired as math, carrying the literal reading too
    (
    M1: math pairing on an output is add-only, every `$` stays a literal character beside the paired
    reading)."""

    literal: list | None = None
    in_cell: bool = False  # the page is read as a table cell's text
    spaced: list | None = None  # a gold read with its spaced decimal separators kept (`tokens_of_gold`)
    folded: list | None = None
    folded_blanks: list | None = None  # the same, with the blanks of each span kept (plain text as math)
    bare: list | None = None  # the page read without its struck-through text, when it has any
    # the document text the tokens' offsets point into (the cut readings re-read it)
    text: str = ""
    cuts: list | None = None  # the cut parts of its Codes, read once (`_cut_parts`)


def _windows_paired(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`; for an output with paired math also
    the windows of its literal reading, placed on the paired tokens by their offsets (add-only,)."""
    found = _windows_read(gold, out, point, k, whole=whole, rules=rules)
    if not whole:
        found = _with_cuts(found, gold, out, point, k, rules)
    found = _with_set_apart(found, gold, out, point, k, whole, rules)
    found = _with_unstruck(found, gold, out, point, k, whole, rules)
    found = _with_leader_blank(found, gold, out, point, k, whole, rules)
    literal = _literal_for(out, gold)
    gold_literal = getattr(gold, "literal", None)
    if literal is None and gold_literal is None:
        return found
    literal = out if literal is None else literal
    more = _windows_read(
        gold if gold_literal is None else gold_literal, literal, point, k, whole=whole, rules=rules,
    )
    if whole:
        return found or more
    if literal is out:
        return sorted(
            found + [w for w in more if (w.first, w.last) not in {(f.first, f.last) for f in found}],
            key=lambda w: (w.first, -w.last),
        )
    starts = [t.start for t in out]

    def place(off: int) -> int:
        return max(bisect.bisect_right(starts, off) - 1, 0)

    have = {(w.first, w.last) for w in found}
    mapped = []
    for w in more:
        a, b = place(literal[w.first].start), place(literal[w.last].end - 1)
        if (a, b) not in have:
            have.add((a, b))
            mapped.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + mapped, key=lambda w: (w.first, -w.last))


def windows(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the paired and literal readings
    (`_windows_paired`), and for a gold with no math the output's math spans read as they render too."""
    found = _windows_paired(gold, out, point, k, whole=whole, rules=rules)
    return _with_rendered_math(found, gold, out, point, k, whole, rules_now() if rules is None else rules)


_RAISED = frozenset("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b")


def _same_span(folded: list[Token], starts: list[int], n: int) -> bool:
    """Whether tokens n and n + 1 of a rendered reading are two tokens of one math span."""
    if not 0 <= n < len(folded) - 1 or not (folded[n].math and folded[n + 1].math):
        return False
    return bisect.bisect_right(starts, folded[n].start) == bisect.bisect_right(starts, folded[n + 1].start)


def _rendered_windows(
    gold: list[Token], folded: list[Token], starts: list[int], point: str, k: int, whole: bool, rules,
) -> list[tuple[int, int, Window]]:
    """The windows of one rendered reading, as (first, last, window) placed on the paired tokens: a window
    that ends inside a span, or on a math exponent the gold does not write, is left out."""
    placed = []
    for w in _windows_read(gold, folded, point, k, whole=whole, rules=rules):
        if _same_span(folded, starts, w.first - 1) or _same_span(folded, starts, w.last):
            continue  # a span is read whole or not at all
        end = folded[w.last]
        raised = end.text in _RAISED
        written = gold[-1].text[-1:]
        if end.math and end.cls == SYM and raised and not (written.isdigit() or written in _RAISED):
            continue  # a math exponent the gold does not write is exact, not a free mark
        a = max(bisect.bisect_right(starts, folded[w.first].start) - 1, 0)
        b = max(bisect.bisect_right(starts, folded[w.last].end - 1) - 1, 0)
        placed.append((a, b, Window(a, b, w.cost, w.lo, w.hi)))
    return placed


def _with_rendered_math(
    found: list[Window], gold: list[Token], out: list[Token], point: str, k: int, whole: bool, rules,
) -> list[Window]:
    """Add-only: a gold with no math is also read against the output with each math span read as it renders
    (`($ n=15 $)` is `(n=15)`, as `table_cell` reads a cell), once with the blanks TeX
    drops
    and once with the blanks the span's author wrote; the windows of those readings are placed on the paired
    tokens by their offsets. A gold that holds math keeps its own reading (`_literal_for`)."""
    if any(t.math for t in gold):
        return found
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    mapped = []
    for folded in (getattr(out, "folded", None), getattr(out, "folded_blanks", None)):
        if folded is None:
            continue
        placed = _rendered_windows(gold, folded, starts, point, k, whole, rules)
        if whole and placed:
            return found or [w for _, _, w in placed]
        for a, b, w in placed:
            if (a, b) not in have:
                have.add((a, b))
                mapped.append(w)
    return sorted(found + mapped, key=lambda w: (w.first, -w.last)) if mapped else found


# a page that may hold struck-through text: its tags, a strike overlay, a line-through style
_STRIKE_HTML = re.compile(r"<\s*(?:s|strike|del)\b|[\u0335\u0336]|line-through", re.I)


def _struck(t: Token) -> bool:
    return "s" in t.markup and t.cls in (WORD, QTY, SYM, SPACE, MATH)


def _dropped_struck(tokens: list[Token]) -> set[int]:
    """The indices of the struck tokens that the page read without its struck text drops: the runs of
    struck tokens (blanks between two struck tokens belong to the run) of at most two words and 20
    characters; a longer run stays text."""
    text = getattr(tokens, "text", "")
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
        if text:
            run = text[tokens[i].start:tokens[last].end]
        else:
            run = " ".join(t.text for t in tokens[i:last + 1])
        if struck_run_dropped(run):
            dropped.update(k for k in range(i, last + 1) if _struck(tokens[k]))
        i = last + 1
    return dropped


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
    dropped = _dropped_struck(tokens)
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


def _with_unstruck(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """The windows of the page read without its struck-through text, added to those of the page as it is
    (add-only, as the cut and set-apart readings are), placed on the page's tokens by their offsets."""
    bare = unstruck(out)
    if bare is None:
        return found
    more = _windows_read(gold, bare, point, k, whole=whole, rules=rules)
    if whole:
        return found or more
    starts = [t.start for t in out]
    if getattr(bare, "text", ""):
        dropped = _dropped_struck(out)
        origin = _bare_origin(
            getattr(out, "text", ""), bare.text,
            [(t.start, t.end) for i, t in enumerate(out) if i in dropped],
        )
    else:
        origin = None

    def at(off: int) -> int:
        return off if origin is None else origin[min(off, len(origin) - 1)]

    have = {(w.first, w.last) for w in found}
    placed = []
    for w in more:
        a = max(bisect.bisect_right(starts, at(bare[w.first].start)) - 1, 0)
        b = max(bisect.bisect_right(starts, at(max(bare[w.last].end - 1, 0))) - 1, 0)
        if (a, b) not in have:
            have.add((a, b))
            placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


# a plain number: a fraction glyph or a unit before the raised digits is another reading
_RAISED_AFTER_NUMBER = re.compile(r"([+\-\u2212]?\d[\d,.]*)\^(\d+)")


def _set_apart(tokens: list[Token]) -> list[Token] | None:
    """The tokens with every raised digit run read right after a number set apart from it: the number, a
    blank, the digits (`1,240\u00b9` is `1,240 1`, as the text view reads it); None when there is none."""
    out: list[Token] = []
    changed = False
    for t in tokens:
        m = _RAISED_AFTER_NUMBER.fullmatch(t.canon) if t.cls == QTY else None
        if (
            m is not None
            and len(t.text) > len(m[2])
            and all(
                ch.isdecimal() or ch in "\u00b2\u00b3\u00b9\u2070\u2074\u2075\u2076\u2077\u2078\u2079"
                for ch in t.text[-len(m[2]) :]
            )
        ):
            cut = t.end - len(m[2])
            out.append(dataclasses.replace(t, text=t.text[: -len(m[2])], canon=m[1], end=cut))
            out.append(
                dataclasses.replace(t, cls=SPACE, text=" ", canon=" ", start=cut, end=cut, markup=frozenset())
            )
            out.append(dataclasses.replace(t, text=m[2], canon=m[2], start=cut, markup=_RAISED_TAIL))
            changed = True
        else:
            out.append(t)
    return out if changed else None


# the markup of a raised digit run set apart from the number it follows: a note on it, not text beside it
_RAISED_TAIL = frozenset({"raised_tail"})


def _explicit_exponent(gold: list[Token]) -> bool:
    """Whether a gold writes an exponent itself (`5^1`, `5e1`, a math span): then a raised digit is one."""
    return any(
        t.cls == MATH or t.text == "^" or (t.cls == QTY and re.search(r"\d[eE][+-\u2212]?\d", t.canon))
        for t in gold
    )


def _with_set_apart(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """With `sup_exponent`, a raised digit right after a number is
    also read set apart from it, on the gold and on the page (add-only, as the cut and literal readings are):
    the windows of that reading, placed on the page's tokens by their offsets, unless the gold writes an
    exponent itself."""
    if _explicit_exponent(gold):
        return found
    apart_gold = _set_apart(gold)
    apart_out = _page_reading("set_apart", out, _set_apart)
    if apart_gold is None and apart_out is None:
        return found
    more = _windows_read(
        gold if apart_gold is None else apart_gold,
        out if apart_out is None else apart_out,
        point,
        k,
        whole=whole,
        rules=rules,
    )
    if whole:
        return found or more
    alt = out if apart_out is None else apart_out
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    placed = []
    for w in more:
        a = max(bisect.bisect_right(starts, alt[w.first].start) - 1, 0)
        b = max(bisect.bisect_right(starts, alt[w.last].end - 1) - 1, 0)
        if (a, b) not in have:
            have.add((a, b))
            placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


_NUMBER_AHEAD = re.compile(r"[-+\u2212(]?\s?\d")
_LEADER_CHARS = {".": 1, "\u2026": 3}


def _leader_weight(t: Token) -> int:
    """What a dot or an ellipsis token counts towards a leader run (a dot 1, `…` 3), 0 for any other token."""
    return _LEADER_CHARS.get(t.text, 0) if t.cls == SYM else 0


def _leader_blanked(tokens: list[Token], keep: frozenset[int] = frozenset(),
                    count: list[int] | None = None) -> list[Token] | None:
    """The tokens with every interior leader run (three or more dots, `…` counting three, with or without
    blanks between) read as one blank, where the page has a leader between two words (`Regulation ..... Typ.`,
    `a.....b`); None when there is none. A run at the start or end of a line is not interior, and the dots of
    a full stop glued to the word before a blank that a longer run follows stay what they are (`End. ...`).
    The interior runs whose number (in order) is in `keep` stay what they are: they meet a dot run the gold
    writes itself (`_with_leader_blank`)."""
    out: list[Token] = []
    changed = False
    seen = 0
    i, n = 0, len(tokens)
    while i < n:
        if _leader_weight(tokens[i]) == 0:
            out.append(tokens[i])
            i += 1
            continue
        j = i
        while j < n and (_leader_weight(tokens[j]) or tokens[j].cls == SPACE):
            j += 1
        # tokens[i:j] is a run of dots and blanks
        run_start = i
        if (
            i > 0 and tokens[i - 1].cls not in (SPACE, BREAK) and tokens[i - 1].end == tokens[i].start
        ):
            # one or two dots glued to the word before, a blank, then a run of three: a full stop and the run
            k = i
            while k < j and tokens[k].cls != SPACE:
                k += 1
            if (
                k < j and sum(_leader_weight(t) for t in tokens[i:k]) < 3
                and sum(_leader_weight(t) for t in tokens[k:j]) >= 3
            ):
                run_start = k
        before = [t for t in tokens[:run_start] if t.cls != SPACE]
        interior = (
            j < n and tokens[j].cls != BREAK and bool(before) and tokens[run_start - 1].cls != BREAK
            if run_start > 0 else False
        )
        # a run beginning at a blank that follows a break, or ending before one, is no interior run; one that
        # a number follows has its own law (`Total........40`, `Revenue ...5`)
        weight = sum(_leader_weight(t) for t in tokens[run_start:j])
        if interior and weight >= 3 and not _NUMBER_AHEAD.match("".join(t.text for t in tokens[j:j + 3])):
            seen += 1
            if seen - 1 in keep:
                out.extend(tokens[i:j])
                i = j
                continue
            first = tokens[run_start]
            out.extend(tokens[i:run_start])
            while out and out[-1].cls == SPACE and out[-1].end == first.start and run_start == i:
                first = out.pop()  # the blanks before the run are the run's
            out.append(dataclasses.replace(
                first, cls=SPACE, text=" ", canon=" ", end=tokens[j - 1].end, markup=frozenset(),
            ))
            changed = True
        else:
            out.extend(tokens[i:j])
        i = j
    if count is not None:
        count.append(seen)
    return out if changed else None


_LEADER_RUN = re.compile(r"(?:\.\s*){3,}|\u2026")
_LEADER_KEEPS = 48  # at most this many ways to choose the page's runs that stay dots


def _interior_runs(tokens: list[Token]) -> int:
    """How many interior leader runs `_leader_blanked` reads in `tokens`."""
    counted: list[int] = []
    _leader_blanked(tokens, count=counted)
    return counted[0] if counted else 0


def _with_leader_blank(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """An interior leader run of the page is also read as the blank the gold writes
    there (add-only, as the set-apart reading is): the windows of that reading, placed on the page's tokens by
    their offsets. A gold that has no blank there, or another character, is not met by it. Not read under
    exact_case (the Cased point)."""
    if point == CASED:  # exact_case keeps the page's characters: no interior-leader reading
        return found
    blank = _page_reading("leader_blanked", out, _leader_blanked)
    if blank is None:
        return found
    # the gold's own dot runs (`x... a b`) meet the page's: the page's interior leader that is the gold's
    # blank is the one read as a blank, whichever of the page's runs the gold's dots meet
    blanks = [blank]
    runs = len(_LEADER_RUN.findall("".join(t.text for t in gold)))
    n_runs = _page_reading("interior_runs", out, _interior_runs)
    if runs and n_runs > 1:
        blanks += [
            b for keep in itertools.islice(
                itertools.combinations(range(n_runs), min(runs, n_runs - 1)), _LEADER_KEEPS)
            if (b := _page_reading("leader_blanked", out, _leader_blanked, frozenset(keep))) is not None
        ]
    more_all = [(b, _windows_read(gold, b, point, k, whole=whole, rules=rules)) for b in blanks]
    if whole:
        return found or next((m for _, m in more_all if m), [])
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    placed = []
    for blank, more in more_all:
        for w in more:
            a = max(bisect.bisect_right(starts, blank[w.first].start) - 1, 0)
            b = max(bisect.bisect_right(starts, blank[w.last].end - 1) - 1, 0)
            if (a, b) not in have:
                have.add((a, b))
                placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


_CUT_RUN = 48  # a Code longer than this (in characters) has no cut reading


def _cut_parts(out: list[Token]) -> list[tuple[int, list[Token]]]:
    """The cut readings of an output's Codes (window edges): in a run of touching words, symbols
    and quantities, an edge may fall at a letter|non-letter boundary (never inside a digit run), and what
    stands between two edges is read by its own roles: `-5` in `x-5` is a Sign and a Number, `¾` in `a¾` is a
    fraction. A part that starts at a letter or a digit is not a cut reading (a digit glued to a letter stays
    glued). Each is (offset of the part in the text, its tokens); only those that read otherwise than the
    page's tokens."""
    cached = getattr(out, "cuts", None)
    if cached is not None:
        return cached
    text = getattr(out, "text", "")
    parts = _cut_parts_cached(tuple(out), text, reader_rules()) if text else []
    try:
        out.cuts = parts
    except AttributeError:
        pass
    return parts


@functools.lru_cache(maxsize=8)
def _cut_parts_cached(
    out: tuple[Token, ...], text: str, rules: frozenset[str],
) -> list[tuple[int, list[Token]]]:
    parts: list[tuple[int, list[Token]]] = []
    if text:
        starts = [t.start for t in out]
        ordered = all(a <= b for a, b in zip(starts, starts[1:], strict=False))
        n, i = len(out), 0
        while i < n:
            if out[i].cls not in (WORD, QTY, SYM):
                i += 1
                continue
            j = i
            while j + 1 < n and out[j].end == out[j + 1].start and out[j + 1].cls in (WORD, QTY, SYM):
                j += 1
            a, b = out[i].start, out[j].end
            if j > i and 0 < b - a <= _CUT_RUN and b <= len(text):
                cuts = [p for p in range(a + 1, b) if text[p - 1].isalpha() != text[p].isalpha()]
                for c1 in cuts:
                    if text[c1].isalpha() or text[c1].isdecimal() or text[c1] in ".,":
                        continue  # a dot or comma after a letter opens no number 
                    if text[c1] in "-\u2212" and text[c1 - 1].isalpha():
                        # a dash after a letter is no Sign of a cut part (`F-16`, `x-5`); an exponent (`K-1`)
                        # is the page's own reading (O6, R16/R16b)
                        continue
                    for c2 in [c for c in cuts if c > c1] + [b]:
                        part = text[c1:c2]
                        alt = reader.tokenize(part, rules=rules)
                        if sum(len(t.text) for t in alt) != len(part):
                            continue
                        s0 = c1
                        while s0 > a and text[s0 - 1].isalpha():
                            s0 -= 1
                        # the cut part read with the letters before it: a sign it owes to a lost name
                        # (`abc(1)x-5`, R15) is no cut reading
                        if s0 < c1:
                            ctx = {
                                t.end - (c1 - s0): t.canon for t in reader.tokenize(text[s0:c2], rules=rules)
                                if t.cls == QTY and t.start >= c1 - s0
                            }
                            if any(
                                t.cls == QTY and t.canon != ctx.get(t.end, t.canon)
                                and t.canon.lstrip("-\u2212+") == ctx.get(t.end, "") for t in alt
                            ):
                                continue
                        lo = bisect.bisect_left(starts, c1) if ordered else 0
                        hi = bisect.bisect_right(starts, c2) if ordered else len(out)
                        here = [
                            t for t in out[lo:hi]
                            if c1 <= t.start and t.end <= c2 and t.cls in (WORD, QTY, SYM)
                        ]
                        if any(t.cls == QTY and (t.canon[:1] in "-\u2212+" or "^" in t.canon) for t in here):
                            # the page already reads a sign or an exponent here: a cut that drops its context
                            # (`W·K-1`) would lose it
                            continue
                        if (
                            here and here[0].start == c1 and here[-1].end == c2
                            and [t.canon for t in here if t.cls == QTY] == [
                                t.canon for t in alt if t.cls == QTY
                            ]
                        ):
                            # the page reads its quantities so already (`K-1`: the exponent's sign is the
                            # page's)
                            continue
                        parts.append((c1, alt))
            i = j + 1
    return parts


def _with_cuts(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    rules: frozenset[str] | None,
) -> list[Window]:
    """`found` and the windows of the cut readings of `out`, placed on the page's tokens by their offsets."""
    rules_ = rules_now() if rules is None else frozenset(rules)
    if (
        "window_edges" not in rules_ or "quantity_spec" not in rules_ or not any(t.cls == QTY for t in gold)
        or not getattr(out, "text", "")
    ):
        return found
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    more: list[Window] = []
    matches: dict[tuple[Token, ...], list[Window]] = {}
    for c1, alt in _cut_parts(out):
        key = tuple(alt)
        if key not in matches:
            matches[key] = _windows_read(gold, alt, point, k, rules=rules_)
        for w in matches[key]:
            first = max(bisect.bisect_right(starts, c1 + alt[w.first].start) - 1, 0)
            last = max(bisect.bisect_right(starts, c1 + alt[w.last].end - 1) - 1, 0)
            if (first, last) not in have:
                have.add((first, last))
                more.append(Window(first, last, w.cost, w.lo, w.hi))
    return sorted(found + more, key=lambda w: (w.first, -w.last)) if more else found


def with_literal(
    tokens: list[Token], literal: list[Token], folded: list[Token] | None = None,
    folded_blanks: list[Token] | None = None,
) -> list[Token]:
    reading = _Reading(tokens)
    reading.literal = literal
    reading.folded = folded
    reading.folded_blanks = folded_blanks
    return reading


def _literal_for(out: list[Token], gold: list[Token] | None) -> list[Token] | None:
    """The literal reading of an output with paired math that a gold is read against: a gold that holds a math
    span is read as the text view reads it (`fold`,), so the output's literal reading is
    read so too; any other gold meets the literal `$` (a plain `105` is not `$10^5$`)."""
    if gold is not None and any(t.math for t in gold):
        return getattr(out, "folded", None)
    return getattr(out, "literal", None)


def literal_slice(
    out: list[Token], first: int, stop: int, gold: list[Token] | None = None,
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
    out: list[Token], first: int, stop: int, gold: list[Token] | None = None,
) -> list[list[Token]]:
    """The tokens of `out[first:stop]` in each reading of the output that renders its math spans as text
    (the blanks TeX drops, and the blanks the author wrote), placed by offsets as `literal_slice` does. Empty
    for a gold that holds math (it keeps its own reading, `_literal_for`) and for an output with no math."""
    if (gold is not None and any(t.math for t in gold)) or first >= stop or first >= len(out):
        return []
    lo, hi = out[first].start, out[min(stop, len(out)) - 1].end
    return [
        [t for t in read if lo <= t.start < hi]
        for read in (getattr(out, "folded", None), getattr(out, "folded_blanks", None)) if read is not None
    ]


def _glued_units(gold: list[Token]) -> list[Token] | None:
    """The gold with the one space dropped between a quantity and a unit word, `%` or a currency sign (and
    between a currency sign and its number), or None when it has none."""
    parts, changed = [], False
    for i, t in enumerate(gold):
        if t.cls == SPACE and 0 < i < len(gold) - 1 and len(t.text) == 1 and t.text.isspace():
            a, b = gold[i - 1], gold[i + 1]
            if (
                (
                    a.cls == QTY and _unit_like(b)
                    and not (
                        merge_role(gold, i) or role_change(gold, i)
                    )
                ) or (_currency(a) and b.cls == QTY)
            ):
                changed = True
                continue
        parts.append(t.text if t.cls != BREAK else "\n")
    return tokens_of_gold("".join(parts)) if changed else None


def _currency(t: Token) -> bool:
    if t.cls == WORD and t.text in quantity.ISO4217 and t.text.isupper():
        return True  # an ISO code between two numbers takes the route of a currency symbol
    return t.cls == SYM and len(t.text) == 1 and unicodedata.category(t.text) == "Sc"


def _unit_like(t: Token) -> bool:
    return (
        (t.cls == WORD and (t.text in reader.QTY_SUFFIX or t.text in qtyscan._CJK_MAGNITUDES_SPACED))
        or (t.cls == SYM and t.text in ("%", "‰"))
    )




_SIGN_CELLS = frozenset("-\u2212\u207b")


def _signed_exponents(cs: list[Cell]) -> list[tuple[int, str]]:
    """(index of the sign cell, digits) of each signed unit exponent a side reads as a sign cell followed by
    a number cell `-d` (`L<sup>-1</sup>`, `L\u207b\u00b9`, `mol L-1`)."""
    found = []
    for x in range(len(cs) - 1):
        sign, num = cs[x], cs[x + 1]
        if (
            sign.kind == "n" and sign.sym in _SIGN_CELLS and num.kind == "q" and num.tok == sign.tok + 1
            and num.sym[:1] == "-" and num.sym[1:].isdigit()
        ):
            found.append((x, num.sym[1:]))
    return found


def _dropped_exponent_digits(cs: list[Cell]) -> set[str]:
    """The digit runs a side reads after a sign that is no exponent's (`g L-1`: two listed units joined by a
    blank, `W K-1`, a code): the sign cell, then the digits as plain number cells."""
    found = set()
    for x in range(len(cs) - 1):
        if not (cs[x].kind == "c" and cs[x].sym in _SIGN_CELLS and cs[x + 1].kind == "n"):
            continue
        run = ""
        for c in cs[x + 1 :]:
            if c.kind != "n" or c.tok != cs[x + 1].tok or not c.sym.isdigit():
                break
            run += c.sym
        if run:
            found.add(run)
    return found


_RAISED_GLYPHS = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b"
_SIGNED_Q = re.compile(r"-\d+")


def _has_unit_exponent(cs: list[Cell]) -> bool:
    """A side that holds a chain of signed unit exponents: a unit followed by its exponent cell (`s-1` after
    another exponent: the gold reads `1 s-1` as one quantity with a unit chain), or two signed exponent cells
    (`M-1s-1`, `M<sup>-1</sup> s<sup>-1</sup>`)."""
    signed = 0
    for x in range(1, len(cs)):
        c, p = cs[x], cs[x - 1]
        if c.kind == "q" and _SIGNED_Q.fullmatch(c.sym):
            if p.kind == "u" and p.tok == c.tok:
                return True
            signed += p.sym in _SIGN_CELLS and p.kind in ("n", "c")
    return signed > 1


def _digit_cells(num: Cell, digits: str) -> list[Cell]:
    return [
        num._replace(sym=d, kind="n", start=num.start and j == 0, end=num.end and j == len(digits) - 1)
        for j, d in enumerate(digits)
    ]


def _in_math(c: Cell, toks: list[Token]) -> bool:
    return 0 <= c.tok < len(toks) and (toks[c.tok].cls == MATH or "$" in toks[c.tok].text)


def _plain_unit_exponents(cs: list[Cell], toks: list[Token], folded: bool) -> tuple[list[Cell], set[int]]:
    """Read every signed exponent a chain of units carries as the sign cell and plain digits: `M-1 s-1` as
    the gold reads it holds `-1` after `M` and `s`'s exponent as one cell after the unit, a raised
    `M<sup>-1</sup>` an exponent cell after a sign, a plain `s-1` a sign and a number. All three are the
    sign cell and the digit cells. A unit letter read as a letter is lowercased when `folded` (see
    `_align_unit_chains`), and keeps its case otherwise."""
    out: list[Cell] = []
    raised: set[int] = set()  # ids of the sign cells a math span's raised exponent made
    x = 0
    while x < len(cs):
        c = cs[x]
        nxt = cs[x + 1] if x + 1 < len(cs) else None
        if c.kind in ("u", "p", "x") and c.sym.isalpha():
            # a unit letter is a letter
            out.append(c._replace(kind="c", sym=c.sym.lower() if folded else c.sym))
        elif c.kind == "u" and c.sym == " ":
            out.append(c._replace(kind="s"))  # the blank between two units of a unit string
        elif c.kind == "q" and _SIGNED_Q.fullmatch(c.sym):
            prev = out[-1] if out else None
            if prev is not None and prev.kind in ("u", "c") and prev.tok == c.tok:
                out.append(c._replace(sym="-", kind="n"))  # the unit's own exponent
                out.extend(_digit_cells(c, c.sym[1:]))
            elif (
                prev is not None and prev.kind == "s" and len(out) > 1 and out[-2].kind == "c"
                and out[-2].sym.isalpha()
            ):
                out.pop()  # a signed exponent set apart from its unit by a blank (`M $^{-1}$`)
                out.append(c._replace(sym="-", kind="n"))
                if _in_math(c, toks):
                    raised.add(id(out[-1]))
                out.extend(_digit_cells(c, c.sym[1:]))
            elif prev is not None and prev.sym in _SIGN_CELLS and prev.kind in ("n", "c"):
                out[-1] = prev._replace(kind="n")
                if _in_math(c, toks) or _in_math(prev, toks):
                    raised.add(id(out[-1]))
                out.extend(_digit_cells(c, c.sym[1:]))
            else:
                out.append(c)
        elif (
            c.kind in ("n", "c") and c.sym in _SIGN_CELLS and nxt is not None and nxt.kind == "n"
            and nxt.sym.isdigit()
            and out and (
                (out[-1].kind in ("u", "c") and out[-1].sym.isalpha())
                or (
                    out[-1].kind == "s" and len(out) > 1 and out[-2].kind in ("u", "c")
                    and out[-2].sym.isalpha()
                )
            )
        ):
            out.append(c._replace(kind="n"))
            if x > 0 and cs[x - 1].kind == "s" and _in_math(c, toks):
                raised.add(id(out[-1]))
        else:
            out.append(c)
        x += 1
    return out, {k for k, (x, _) in enumerate(_exponent_spans(out)) if id(out[x]) in raised}


def _exponent_spans(cs: list[Cell]) -> list[tuple[int, int]]:
    """(index of the sign cell, index after its last digit) of each signed exponent a chain reads."""
    spans = []
    for x in range(len(cs) - 1):
        if (
            cs[x].kind == "n" and cs[x].sym in _SIGN_CELLS and cs[x + 1].kind == "n"
            and cs[x + 1].sym.isdigit()
        ):
            y = x + 1
            while y < len(cs) and cs[y].kind == "n" and cs[y].sym.isdigit():
                y += 1
            spans.append((x, y))
    return spans


def _drop_chain_blanks(cs: list[Cell], ks: set[int]) -> list[Cell]:
    """The blank between a unit letter and the sign of its exponent (`M <sup>-1</sup>`), and the blank between
    an exponent and the next unit, of the exponents `ks` (the ones a math span raised, on either side) go: a
    plain chain keeps its own blanks (`M-1s-1` is not `M-1 s-1`), and so does a `<sup>` one (M225)."""
    drop = set()
    for k, (x, y) in enumerate(_exponent_spans(cs)):
        if k not in ks:
            continue
        if x > 0 and cs[x - 1].kind == "s" and x > 1 and cs[x - 2].kind == "c" and cs[x - 2].sym.isalpha():
            drop.add(x - 1)
        if y + 1 < len(cs) and cs[y].kind == "s" and cs[y + 1].kind == "c" and cs[y + 1].sym.isalpha():
            drop.add(y)
    return [c for x, c in enumerate(cs) if x not in drop]


def _align_unit_chains(
    a: list[Cell], b: list[Cell], a_toks: list[Token], b_toks: list[Token], point: str,
) -> tuple[list[Cell], list[Cell]]:
    """Where either side holds a unit with its signed exponent after a further one (`M-1 s-1`, `J mol-1 K-1`,
    `5 mg L-1 h-1`), both sides read each signed exponent alike, so plain, raised and glyph spellings of any
    of the exponents meet; a changed digit, a lost sign or a dropped unit still differ (M328)."""
    if not (_has_unit_exponent(a) or _has_unit_exponent(b)):
        return a, b
    if not any(
        t.cls == MATH or "sup" in t.markup or any(ch in _RAISED_GLYPHS for ch in t.text)
        for t in a_toks + b_toks
    ):
        return a, b  # two plain chains keep their own blanks (`M-1s-1` is not `M-1 s-1`)
    # A unit keeps its case as a quantity does (`mg` is not `Mg`, M334). At Words, where the reader took some
    # of the chain's letters as a word's (lowercased), both sides' unit letters are lowercased alike. Under
    # exact_case (Cased and below) every letter keeps its case: `S` is not `s`.
    folded = RANK[point] >= RANK[WORDS] and any(
        c.kind == "c" and c.sym.isalpha() for c in a + b
    ) and all(c.sym == c.sym.lower() for c in a + b if c.kind == "c" and c.sym.isalpha())
    (ca, ra), (cb, rb) = _plain_unit_exponents(a, a_toks, folded), _plain_unit_exponents(b, b_toks, folded)
    if any(a[x].kind == "c" and a[x].sym.isalpha() and a[x + 1].kind == "d" for x in range(len(a) - 1)):
        return a, b  # a gold unit with a bare digit (`M1s-1`) has lost its sign: no reading makes it good
    ks = ra | rb
    return _drop_chain_blanks(ca, ks), _drop_chain_blanks(cb, ks)


def _align_signed_exponents(cs: list[Cell], other: list[Cell]) -> list[Cell]:
    """A signed exponent beside a unit the other side reads the sign of as no exponent's. `g L-1` is two
    listed units and a code (`W K-1`, a signed reading), so its sign is an ordinary sign cell and its digit a
    plain digit; the output's `g L<sup>-1</sup>` or a raised-glyph `g L-1` is that same exponent written
    raised. Where the other side reads the same digits that way, this side's sign cell and digits are read
    the same way, so the two spell one signed exponent alike; another digit stays another exponent."""
    dropped = _dropped_exponent_digits(other)
    if not dropped:
        return cs
    signed = _signed_exponents(cs)
    if _signed_exponents(other) or any(d not in dropped for _, d in signed):
        return cs  # a run with a signed exponent of its own, or another digit, keeps its reading
    out = list(cs)
    for x, digits in reversed(signed):
        sign, num = cs[x], cs[x + 1]
        plain = [
            num._replace(sym=d, kind="n", start=num.start and j == 0, end=num.end and j == len(digits) - 1)
            for j, d in enumerate(digits)
        ]
        out[x : x + 2] = [sign._replace(kind="c")] + plain
    return out


def _reglue_quantity_tails(
    cs: list[Cell], toks: list[Token], other: list[Cell], other_toks: list[Token],
) -> list[Cell]:
    """the letters a Word runs on past a one-letter unit are ordinary (`7CD`), unless the other
    side holds the Quantity itself (`7m` against `7mx`): the extra letter is then glued to that Quantity, an
    edit of it never ordinary."""
    quantities = {t.text for t in other_toks if t.cls == QTY}
    if not quantities:
        return cs
    out = cs
    for x, c in enumerate(cs):
        if (
            c.kind == "y" and not c.glue and toks[c.tok].cls == WORD
            and any(q != toks[c.tok].text and toks[c.tok].text.startswith(q) for q in quantities)
        ):
            if out is cs:
                out = list(cs)
            out[x] = c._replace(glue=True)
    return out


def _windows(
    gold: list[Token], out: list[Token], point: str, k: int, whole: bool, rules: frozenset[str]
) -> list[Window]:
    found = _windows_under(gold, out, point, k, whole, rules)
    if whole or equiv.current() is None or not found:
        return found
    # args.equiv never moves an existing window: a window is identified by its content tokens, and where
    # the page would give it without the declaration, its cell bounds are those (the declaration may make
    # another alignment of the same tokens cheaper, which must not change the bounds the verdict reports and a
    # selection reads)
    with equiv.using(None):
        base = _windows_under(gold, out, point, k, whole, rules)
    by_tokens: dict[tuple[int, int], list[Window]] = collections.defaultdict(list)
    for w in base:
        by_tokens[w.first, w.last].append(w)
    now: dict[tuple[int, int], list[Window]] = collections.defaultdict(list)
    for w in found:
        now[w.first, w.last].append(w)
    out_w = []
    for w in found:
        same = sorted(now[w.first, w.last], key=lambda b: (b.lo, b.hi))
        was = sorted(by_tokens.get((w.first, w.last), []), key=lambda b: (b.lo, b.hi))
        if len(same) == len(was):  # one window per identity, or as many readings of it: pair them in order
            b = was[same.index(w)]
            w = w._replace(lo=b.lo, hi=b.hi)
        out_w.append(w)
    return out_w


_BARE_NUMBER = re.compile(r"\d+(?:[.,\u2009\u202f]\d+)*[,.;:]?")


def _open_number_edges(gold: list[Token], b: list[Cell], out: list[Token]) -> list[Cell]:
    """Rule `number_in_qty`: a gold that is a bare number (digits and separators, at most a `,` `.` `;` or `:`
    after them, however the reader cuts it into Quantities and Syms) may start at the first cell and, when its
    last token is a Quantity, end at the last cell of the number part of an output quantity that carries a
    currency sign, a unit or a percent sign (`num_edge`). The number is still matched whole: its digit run has
    no other edge."""
    content = [t for t in gold if t.cls != SPACE]
    if (
        not content or content[0].cls != QTY or any(t.cls not in (QTY, SYM) for t in content)
        or not _BARE_NUMBER.fullmatch("".join(t.canon for t in content))
    ):
        return b
    last = content[-1].cls == QTY
    if len(content) > 1:
        b = _drop_trailing_currency_lead(b, out)
    return [
        c._replace(start=c.start or bool(c.num_edge & 1), end=c.end or (last and bool(c.num_edge & 2)))
        if c.num_edge else c
        for c in b
    ]

_BARE_GROUPED = re.compile(r"\d+(?:[.,\u2009\u202f]\d+)*")


def _drop_trailing_currency_lead(b: list[Cell], out: list[Token]) -> list[Cell]:
    """Rule `number_in_qty`, a grouped gold number (`12 345`, `1.234,5`: more than one token) against a
    grouped number whose last group carries a trailing currency (`12 345 EUR`, `10 000 EUR`,
    `1.234,5 USD`). The reader cuts the page there into `12`, a blank and `EUR345` (the currency read
    before the digits, the cells of the currency written after in front of the digits), so those cells
    would sit inside the number. They are left out of the window and the currency stays the quantity's, as
    a unit after the number does. Only a last group that follows a plain number (a blank or a `,` `.`
    between) reads so: a number is never found inside a longer one."""
    drop: set[int] = set()
    done: set[int] = set()
    for x, c in enumerate(b):
        j = c.tok
        if j in done or out[j].cls != QTY or not c.num_edge & 1 or x == 0 or b[x - 1].tok != j:
            continue
        done.add(j)
        before = [k for k in range(j - 1, -1, -1) if out[k].cls != SPACE][:2]
        if before and out[before[0]].cls == SYM and out[before[0]].text in ",." and len(before) > 1:
            before = before[1:]
        if not before or out[before[0]].cls != QTY or not _BARE_GROUPED.fullmatch(out[before[0]].canon):
            continue
        lead = [y for y in range(x) if b[y].tok == j]
        if lead and all(b[y].kind in ("c", "q", "s") for y in lead):
            drop.update(lead)
    return [c for y, c in enumerate(b) if y not in drop]


def _comma_numbers(toks: list[Token]) -> set[int]:
    """The tokens that are a Quantity written `a,b` that a closed bracket would read as a list."""
    return {
        i for i, t in enumerate(toks)
        if t.cls == QTY and "," in t.canon and len(lists._list_parts(t.canon)) > 1
    }


def _windows_under(
    gold: list[Token], out: list[Token], point: str, k: int, whole: bool, rules: frozenset[str]
) -> list[Window]:
    """The windows of the gold in the output. A number written `a,b` inside a closed bracket reads as the list
    `a`, `,`, `b` and as one number: a gold that writes it so (a decimal comma, `47,5`) is also read as the
    list where the window holds such a number of the output, which the bracket splits (law
    `bracket_decimal`)."""
    found = _windows_once(gold, out, point, k, whole, rules)
    if whole or "quantity_spec" not in rules or point == TEXT or not _comma_numbers(gold):
        return found
    commas = _comma_numbers(out)
    if not commas:
        return found
    inside = lists.bracket_context(out)
    split = {i for i in commas if inside[i]}
    if not split:
        return found
    seen = {(w.first, w.last, w.lo, w.hi): w for w in found}
    for w in _windows_once(gold, out, point, k, whole, rules, lists_anywhere=True):
        key = (w.first, w.last, w.lo, w.hi)
        held = [i for i in commas if w.first <= i <= w.last]
        if held and all(i in split for i in held) and (key not in seen or w.cost < seen[key].cost):
            seen[key] = w
    return sorted(seen.values(), key=lambda w: (w.first, -w.last))


def _windows_once(
    gold: list[Token], out: list[Token], point: str, k: int, whole: bool, rules: frozenset[str],
    lists_anywhere: bool = False,
) -> list[Window]:
    if point == CASED and k:
        raise ValueError(
            "a Cased claim keeps its budget at 0 (case-protected edits with a budget are defeated by "
            "deleting then inserting)"
        )
    # a gold that is nothing but footnote marks keeps them, and so does the output it is read against
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    a = cells(gold, point, gold=True, rules=rules, keep_marks=keep, lists_anywhere=lists_anywhere)
    b = cells(out, point, gold=False, rules=rules, keep_marks=keep)
    a, b = _reglue_quantity_tails(a, gold, b, out), _reglue_quantity_tails(b, out, a, gold)
    a, b = _align_unit_chains(a, b, gold, out, point)
    a, b = _align_signed_exponents(a, b), _align_signed_exponents(b, a)
    if not whole and "number_in_qty" in rules:
        b = _open_number_edges(gold, b, out)
    if whole:
        # the whole supplied unit: one cell group (a unit across table cells is refused), and an empty gold
        # equals an empty unit (free spaces and breaks aside)
        if len({c.group for c in b if out[c.tok].cls in CONTENT}) > 1:
            return []
        found = [
            Window(-1, -1, c, 0, len(b)) for _,
            _,
            c in chain_search._search(a, b, k, whole=True, osa="osa" in rules, rules=rules)
        ]
        if found and "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]:
            # the Mark law holds for the whole unit as for a window (a gold's `[1]` is not a printed `1`)
            ends = [x for x, t in enumerate(out) if t.cls in CONTENT or t.cls == MARK]
            if (
                ends and not mark_lattice.marks_agree(
                    gold, out, Window(ends[0], ends[-1], 0, 0, len(b)), k, point,
                )
            ):
                return []
        return found
    if not any(c.kind != "s" and c.kind != "b" for c in a):
        return []
    found = chain_search._collect_windows(a, b, out, k, whole, rules)
    wins = sorted(found.values(), key=lambda w: (w.first, -w.last))
    if _SPANNING.get():
        wins = [w for w in wins if _spans_output(w, b, out)]
    if "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]:
        wins = [w for w in wins if mark_lattice.marks_agree(gold, out, w, k, point)]
    return wins



def _spans_output(w: Window, b: list[Cell], out: list[Token]) -> bool:
    """Whether the window covers all the content cells of the output (`spanning`). A window that opens or ends
    on the number of a quantity (rule `number_in_qty`, `num_edge`) covers its currency sign, unit or percent
    sign too: the quantity is the number's, as a window that finds the number inside it reads it. A raised
    digit run set apart from the number before it (`1,240\u00b9`) is a note on it, not text beside it."""
    held = [i for i, c in enumerate(b)
            if out[c.tok].cls in CONTENT and not c.free and not out[c.tok].markup & _RAISED_TAIL]
    if not held:
        return True
    lo, hi = w.lo, w.hi
    if 0 <= lo < len(b) and b[lo].num_edge & 1:
        while lo > 0 and b[lo - 1].tok == b[lo].tok:
            lo -= 1
    if 0 < hi <= len(b) and b[hi - 1].num_edge & 2:
        while hi < len(b) and b[hi].tok == b[hi - 1].tok:
            hi += 1
    return lo <= held[0] and held[-1] < hi


def match(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """Whether some window of `out` is within `k` edits of `gold` at `point`."""
    return bool(windows(gold, out, point, k, rules=rules))


def equal(
    gold: list[Token], other: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """The whole-mode relation: `other` as a whole is within `k` edits of `gold` at `point`. Where `rules`
    leave marks_free out, a Mark of either side is content, read as the text view writes it."""
    if rules is not None:
        rules = frozenset(rules)
        if "marks_free" not in rules:
            # both sides are read as the text view writes them: a Mark the gold writes (`x [2]`, `² Note`) is
            # the Mark its page writes
            gold, other = _marks_as_text(gold), _marks_as_text(other)
    return bool(windows(gold, other, point, k, whole=True, rules=rules))


def _marks_as_text(tokens: list[Token]) -> list[Token]:
    """Each Mark as the text view writes it: a blank (unless one is there) and a word of its own, a number
    when it is digits (`parsing.<sup>1</sup>` reads `parsing. 1`). The blank is the Mark's: never free."""
    out: list[Token] = []
    for t in tokens:
        if t.cls == MARK and "inline_mark" in t.markup:
            # a symbol printed on the line (`x*`): the text view writes it glued, the symbol the gold reads
            t = dataclasses.replace(t, cls=SYM, canon=t.text)
        elif t.cls == MARK:
            if out and out[-1].cls not in (SPACE, BREAK):
                blank = frozenset({"mark_blank"})
                out.append(dataclasses.replace(t, cls=SPACE, text=" ", canon=" ", markup=blank))
            t = dataclasses.replace(t, cls=QTY if t.text.isdigit() else WORD, canon=t.text)
        out.append(t)
    return out


def blame(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> list[str]:
    """The rules whose removal alone makes a failed match pass: the rules that decided the verdict."""
    on = rules_now() if rules is None else frozenset(rules)
    return [r for r in sorted(on) if match(gold, out, point, k, rules=on - {r})]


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
    return out


class _Out(tuple):
    """The tokens of an output read, with the document text they point into."""

    text: str = ""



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
    middle = difflib.SequenceMatcher(None, ta[head : len(a) - tail], tb[head : len(b) - tail], autojunk=False)
    for i, j, size in middle.get_matching_blocks():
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
            out.append(dataclasses.replace(t, start=p.start, end=p.end))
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
        out.append(dataclasses.replace(t, start=start, end=end))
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
    out = []
    for t in _anchored(tokens, read):
        i = bisect.bisect_right(starts, t.start) - 1
        out.append(dataclasses.replace(t, math=True) if i >= 0 and t.start < ends[i] else t)
    return out


def tokens_of_output(html: str, in_cell: bool = False) -> list[Token]:
    rules = (reader_rules() - ({"alt_text_out"} if _ALT.get() else frozenset())
             | ({"slash_bounds"} if _SLASH.get() else frozenset())
             | ({"in_cell"} if in_cell else frozenset()))
    page = _PAGE_RUN.get()
    key = ("output", html, rules)
    if page is not None and key in page:
        return page[key]
    read = _read_output(html, rules)
    tokens = _Reading(read)
    tokens.text = read.text
    tokens.in_cell = in_cell
    if _STRIKE_HTML.search(html):
        bare_read = _read_output(html, rules | {"strike_free"})
        if bare_read.text != read.text:
            tokens.bare = _Reading(bare_read)
            tokens.bare.text = bare_read.text
    if "quantity_spec" in rules and "math_spans" in rules and any(t.cls == MATH for t in tokens):
        tokens.literal = _literal(tokens, _read_output(html, rules - {"math_spans"}))
        tokens.folded = _literal_fold(tokens, _read_output(html, (rules - {"math_spans"}) | {"math_fold"}))
        blanked = _read_output(html, (rules - {"math_spans"}) | {"math_fold", "math_blanks"})
        tokens.folded_blanks = _literal_fold(tokens, blanked)
    if page is not None:
        page[key] = tokens
    return tokens


def claim_cost(text: str) -> int | None:
    """What deleting the whole of a gold claim costs in the chain's edit units (a free blank costs nothing);
    None when a cell no edit touches (a quantity, a digit of a word, a glued or protected cell) keeps it from
    ever being deleted."""
    # the loader asks it of every gold, more than once
    return _claim_cost(text)


@functools.lru_cache(maxsize=None)
def _claim_cost(text: str) -> int | None:
    tokens = tokens_of_gold(text)
    cells_ = cells(tokens, WORDS, gold=True)
    if any(t.cls == MARK and any(ch.isdigit() for ch in t.text) for t in tokens):
        # a numeric citation Mark (`[25]`) is protected like digits: no edit deletes it 
        return None
    if any(c.kind in EXACT or c.glue or (c.kind == "m" and not c.sym.isspace()) for c in cells_):
        return None
    return sum(1 for c in cells_ if not c.free)


_SPACED_COMMA = re.compile(r"\d , ?\d|\d ?, \d")


def tokens_of_gold(text: str, in_cell: bool = False) -> list[Token]:
    rules = reader_rules() | ({"in_cell"} if in_cell else frozenset())
    tokens = _Reading(_read_gold(text, rules))
    if "comb_runs" in rules and _SPACED_COMMA.search(text):
        # a segmented field with a spaced comma (`35 , 000`) is read joined, and also as written
        other = _read_gold(text, rules | {"spaced_separators"})
        if [t.text for t in other] != [t.text for t in tokens]:
            tokens.spaced = _Reading(other)
    return tokens


def before(x: Window, y: Window) -> bool:
    """Whether the window `x` ends before the window `y` begins: by tokens, and by position when both sit in
    one word (the two halves of glued words)."""
    return x.last < y.first or (x.last == y.first and x.hi <= y.lo)
