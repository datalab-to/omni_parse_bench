"""Reading projections for substring cuts, leader blanks, set-apart raised runs, and alt golds.

Provides token-level slices and origin maps consumed by `chain.windows` when searching alternative
readings of a page.
"""

import bisect
import functools
import re


from ..reading import leaders
from ..reading.classes import (
    ARITHMETIC_SIGNS,
    GROUP_MARKS,
    MINUS_SIGNS,
    OPERATOR_SIGNS,
    SUPERSCRIPT_DIGITS,
    UNIT_DOTS,
)
from ..reading.reader import BREAK, QTY, SPACE, SYM, WORD, Token
from .cell_build import exponents
from omni_parse_bench.reading import ucd

_NUMBER_AHEAD = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}(]?\s?\d")

_LEADER_CHARS = leaders.WEIGHTS  # the leader glyphs and their weights (`reading/leaders.py`)

_LEADER_MIN = leaders.MIN_WEIGHT  # the one leader length: three dots are an ellipsis, text


def _leader_weight(t: Token) -> int:
    """What a dot or an ellipsis token counts towards a leader run (a dot 1, `…` 3), 0 for any other token."""
    return _LEADER_CHARS.get(t.canon, 0) if t.cls == SYM else 0


def leader_blanked_spans(
    tokens: list[Token], keep: frozenset[int] = frozenset()
) -> tuple[list[tuple[int, int]], int]:
    """Return `(first_tok, last_tok_excl)` token spans of interior leader runs not in `keep`, and total
    interior run count."""
    spans: list[tuple[int, int]] = []
    seen = 0
    i, n = 0, len(tokens)
    first_text = next((x for x, t in enumerate(tokens) if t.cls != SPACE), n)
    while i < n:
        if _leader_weight(tokens[i]) == 0:
            i += 1
            continue
        j = i
        while j < n and (_leader_weight(tokens[j]) or tokens[j].cls == SPACE):
            j += 1
        run_start = i
        if i > 0 and tokens[i - 1].cls not in (SPACE, BREAK) and tokens[i - 1].end == tokens[i].start:
            k = i
            while k < j and tokens[k].cls != SPACE:
                k += 1
            if (
                k < j
                and sum(_leader_weight(t) for t in tokens[i:k]) < _LEADER_MIN
                and sum(_leader_weight(t) for t in tokens[k:j]) >= _LEADER_MIN
            ):
                run_start = k
        interior = (
            j < n and tokens[j].cls != BREAK and first_text < run_start and tokens[run_start - 1].cls != BREAK
            if run_start > 0
            else False
        )
        weight = sum(_leader_weight(t) for t in tokens[run_start:j])
        ahead = "".join(t.canon for t in tokens[j : j + 3])
        if interior and weight >= _LEADER_MIN and not _NUMBER_AHEAD.match(ahead):
            seen += 1
            if seen - 1 not in keep:
                lo_tok = run_start
                while (
                    lo_tok > 0
                    and run_start == i
                    and tokens[lo_tok - 1].cls == SPACE
                    and tokens[lo_tok - 1].end == tokens[lo_tok].start
                ):
                    lo_tok -= 1
                spans.append((lo_tok, j))
        i = j
    return spans, seen


LEADER_RUN = re.compile(rf"(?:[{re.escape(leaders.GLYPHS)}]\s*)+")

LEADER_KEEPS = 48  # at most this many ways to choose the page's runs that stay dots


_CUT_RUN = 48  # a Code longer than this (in characters) has no cut reading


def cut_parts(out: list[Token]) -> list[tuple[int, list[Token]]]:
    """The cut readings of an output's Codes (window edges): in a run of touching words, symbols
    and quantities, an edge may fall at a letter|non-letter boundary (never inside a digit run), and what
    stands between two edges is read by its own roles: `-5` in `x-5` is a Sign and a Number, `¾` in `a¾` is a
    fraction. A part that starts at a letter or a digit is not a cut reading (a digit glued to a letter stays
    glued). Each is `(c1, tokens)` where `c1` is the part's start offset in `out.text` and `tokens` are
    original `Token` slices from `out` carrying global offsets in `out.text`."""
    cached = getattr(out, "cuts", None)
    if cached is not None:
        return cached
    text = getattr(out, "text", "")
    parts = _cut_parts_cached(tuple(out), text) if text else []
    try:
        out.cuts = parts
    except AttributeError:
        pass
    return parts


def _unit_exp_cut(
    out: tuple[Token, ...],
    text: str,
    a: int,
    b: int,
    starts: list[int],
    ordered: bool,
    cuts: list[int],
    c1: int,
) -> tuple[bool, int]:
    """Check whether `c1` is a valid unit-exponent cut and return `(valid, exp_end)`."""
    s0_chk = c1
    while s0_chk > a and ucd.isalpha(text[s0_chk - 1]):
        s0_chk -= 1
    prefix = text[s0_chk:c1]
    exp_end = next((c for c in cuts if c > c1), b)
    tail = text[c1 + 1 : exp_end]
    ti = bisect.bisect_left(starts, c1) if ordered else -1
    bound_qty = len(prefix) == 1 and ti >= 3 and out[ti - 2].cls == SPACE and out[ti - 3].cls == QTY
    valid = (
        not bound_qty
        and not (s0_chk > a and ucd.isalnum(text[s0_chk - 1]))
        and 1 <= len(prefix) <= 3
        and all(ucd.isalpha(c) for c in prefix)
        and len(tail) == 1
        and ucd.isdecimal(tail)
        and 0 <= ti < len(out)
        and out[ti].start == c1
        and (
            (
                ti >= 3
                and out[ti - 2].cls == SYM
                and out[ti - 2].text in UNIT_DOTS + OPERATOR_SIGNS[0] + "/"
            )
            if "sup" in out[ti].markup
            else exponents.exp_context(out, ti)
        )
    )
    return valid, exp_end


def _append_cut_parts(
    out: tuple[Token, ...],
    starts: list[int],
    ordered: bool,
    cuts: list[int],
    b: int,
    c1: int,
    exp_cut: bool,
    exp_end: int,
    parts: list[tuple[int, list[Token]]],
) -> None:
    for c2 in [c for c in cuts if c > c1] + [b]:
        if exp_cut and c2 != exp_end:
            continue
        lo = bisect.bisect_left(starts, c1) if ordered else 0
        hi = bisect.bisect_right(starts, c2) if ordered else len(out)
        here = [t for t in out[lo:hi] if c1 <= t.start and t.end <= c2 and t.cls in (WORD, QTY, SYM)]
        if not exp_cut:
            if here and sum(len(t.text) for t in here) == c2 - c1:
                parts.append((c1, here))
            continue
        alt = list(here)
        if not alt:
            continue
        sup_exp_here = exp_cut and len(here) == 1 and here[0].cls == QTY and "sup" in here[0].markup
        if not sup_exp_here and any(
            t.cls == QTY and (t.canon[:1] in ARITHMETIC_SIGNS or "^" in t.canon) for t in here
        ):
            continue
        if (
            not sup_exp_here
            and here
            and here[0].start == c1
            and here[-1].end == c2
            and [t.canon for t in here if t.cls == QTY] == [t.canon for t in alt if t.cls == QTY]
        ):
            continue
        parts.append((c1, alt))


@functools.lru_cache(maxsize=8)
def _cut_parts_cached(
    out: tuple[Token, ...],
    text: str,
) -> list[tuple[int, list[Token]]]:
    parts: list[tuple[int, list[Token]]] = []
    if not text:
        return parts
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
            edges = {a + m.end() for m in ucd.cluster_spans(text[a:b])}
            cuts = [
                p
                for p in range(a + 1, b)
                if p in edges and ucd.isalpha(text[p - 1]) != ucd.isalpha(text[p])
            ]
            for c1 in cuts:
                if ucd.isalpha(text[c1]) or ucd.isdecimal(text[c1]) or text[c1] in GROUP_MARKS:
                    continue
                if text[c1] in SUPERSCRIPT_DIGITS:
                    continue
                exp_cut, exp_end = False, b
                if text[c1] in MINUS_SIGNS and ucd.isalpha(text[c1 - 1]):
                    exp_cut, exp_end = _unit_exp_cut(out, text, a, b, starts, ordered, cuts, c1)
                    if not exp_cut:
                        continue
                _append_cut_parts(
                    out, starts, ordered, cuts, b, c1, exp_cut, exp_end, parts
                )
        i = j + 1
    return parts
