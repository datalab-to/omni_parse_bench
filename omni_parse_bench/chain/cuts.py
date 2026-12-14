"""Reading projections for substring cuts, leader blanks, set-apart raised runs, and alt golds.

Provides token-level slices and origin maps consumed by `chain.windows` when searching alternative
readings of a page.
"""

import bisect
import functools
import re

from ..reading import fold, leaders, reader
from ..reading.classes import (
    ARITHMETIC_SIGNS,
    GROUP_MARKS,
    MINUS_SIGNS,
    OPERATOR_SIGNS,
    SUPERSCRIPT_DIGITS,
    UNIT_DOTS,
)
from ..reading.reader import BREAK, MATH, QTY, SPACE, SYM, WORD, Token, qtyscan
from .cell_build import exponents as _exponents
from .core import reader_rules

# the markup of a raised digit run set apart from the number it follows: a note on it, not text beside it
_RAISED_TAIL = frozenset({"raised_tail"})


def _subsequence_origin(base: str, variant: str) -> list[int]:
    """For each offset of `variant`, the offset in `base` of the character it is: `variant` is `base` with
    characters left out or blanks and box bars added (a struck run, a comb's boxes joined or as
    written). A blank maps to the character that follows it; the offset after the end maps to the end of
    `base`."""
    origin: list[int] = []
    j, n = 0, len(base)
    for ch in variant:
        # (a `|` the page's boxes are drawn between is a blank of the variant when the base has none there)
        if ch.isspace() or (ch == "|" and not base.startswith("|", j)):
            origin.append(min(j, max(n - 1, 0)))
            continue
        while j < n and base[j] != ch:
            j += 1
        origin.append(min(j, max(n - 1, 0)))
        j += 1
    origin.append(n)
    return origin


def _holds_letters(base: list[Token], variant: list[Token]) -> bool:
    """Whether the letters and digits of the variant's tokens are, in order, among those of the base tokens it
    was placed on (the variant is the base with something left out): a window placed where the variant's text
    is not the base's (a text the alignment lost) is no place of the base."""
    # (raised and lowered digits, fraction glyphs and fullwidth forms are the letters they fold to)
    want = [c for t in variant for c in fold.fold_case(fold.nfkc(t.canon)) if c.isalnum()]

    # a base token holds the letters of its canon or of its text, whichever has more (a math span's canon is
    # its first symbol, its text the source the variant read: `$A \\S A$` for the gold `A§A`)
    def letters(t: Token) -> list[str]:
        def f(s: str) -> list[str]:
            return [c for c in fold.fold_case(fold.nfkc(s)) if c.isalnum()]

        return max(f(t.canon), f(t.text), key=len)

    have = iter(c for t in base for c in letters(t))
    return all(c in have for c in want)


def _gold_for(gold, removed: frozenset[str]):
    """The gold read as the page is read with `removed`: its own variant for the features it has (combs as
    written, raised runs all marks), the gold as it is for the others."""
    alts = getattr(gold, "galts", None)
    if not alts:
        return gold
    key = removed & {"comb"}
    while key:
        if key in alts:
            return alts[key]
        # the largest variant of the gold within `key`
        key = max((k for k in alts if k < key), key=len, default=frozenset())
    return gold


# a plain number: a fraction glyph or a unit before the raised digits is another reading
_RAISED_AFTER_NUMBER = re.compile(
    rf"([{re.escape(ARITHMETIC_SIGNS)}]?\d[\d{re.escape(GROUP_MARKS)}]*)\^(\d+)"
)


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
            and all(ch.isdecimal() or ch in SUPERSCRIPT_DIGITS for ch in t.text[-len(m[2]) :])
        ):
            cut = t.end - len(m[2])
            out.append(t.replace(text=t.text[: -len(m[2])], canon=m[1], end=cut))
            out.append(t.replace(cls=SPACE, text=" ", canon=" ", start=cut, end=cut, markup=frozenset()))
            out.append(t.replace(text=m[2], canon=m[2], start=cut, markup=_RAISED_TAIL))
            changed = True
        else:
            out.append(t)
    return out if changed else None


def _explicit_exponent(gold: list[Token]) -> bool:
    """Whether a gold writes an exponent itself (`5^1`, `5e1`, a math span): then a raised digit is one."""
    return any(
        t.cls == MATH
        or t.text == "^"
        or (t.cls == QTY and re.search(rf"\d[eE][{re.escape(ARITHMETIC_SIGNS)}]?\d", t.canon))
        for t in gold
    )


_NUMBER_AHEAD = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}(]?\s?\d")

_LEADER_CHARS = leaders.WEIGHTS  # the leader glyphs and their weights (`reading/leaders.py`)

_LEADER_MIN = leaders.MIN_WEIGHT  # the one leader length: three dots are an ellipsis, text


def _leader_weight(t: Token) -> int:
    """What a dot or an ellipsis token counts towards a leader run (a dot 1, `…` 3), 0 for any other token."""
    return _LEADER_CHARS.get(t.text, 0) if t.cls == SYM else 0


def _leader_blanked(
    tokens: list[Token], keep: frozenset[int] = frozenset(), count: list[int] | None = None
) -> list[Token] | None:
    """The tokens with every interior leader run (four or more dots, `…` counting three, with or without
    blanks between) read as one blank, where the page has a leader between two words (`Regulation ..... Typ.`,
    `a.....b`); None when there is none. A run at the start or end of a line is not interior, and the dots of
    a full stop glued to the word before a blank that a longer run follows stay what they are (`End. ...`).
    The interior runs whose number (in order) is in `keep` stay what they are: they meet a dot run the gold
    writes itself (`_with_leader_blank`)."""
    out: list[Token] = []
    changed = False
    seen = 0
    i, n = 0, len(tokens)
    first_text = next((x for x, t in enumerate(tokens) if t.cls != SPACE), n)  # first non-blank token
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
        if i > 0 and tokens[i - 1].cls not in (SPACE, BREAK) and tokens[i - 1].end == tokens[i].start:
            # one or two dots glued to the word before, a blank, then a run of three: a full stop and the run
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
        # a run beginning at a blank that follows a break, or ending before one, is no interior run; one that
        # a number follows has its own law (`Total........40`, `Revenue ...5`)
        weight = sum(_leader_weight(t) for t in tokens[run_start:j])
        ahead = "".join(t.text for t in tokens[j : j + 3])
        if interior and weight >= _LEADER_MIN and not _NUMBER_AHEAD.match(ahead):
            seen += 1
            if seen - 1 in keep:
                out.extend(tokens[i:j])
                i = j
                continue
            first = tokens[run_start]
            out.extend(tokens[i:run_start])
            while out and out[-1].cls == SPACE and out[-1].end == first.start and run_start == i:
                first = out.pop()  # the blanks before the run are the run's
            out.append(
                first.replace(
                    cls=SPACE,
                    text=" ",
                    canon=" ",
                    end=tokens[j - 1].end,
                    markup=frozenset(),
                )
            )
            changed = True
        else:
            out.extend(tokens[i:j])
        i = j
    if count is not None:
        count.append(seen)
    return out if changed else None


_LEADER_RUN = re.compile(rf"(?:[{re.escape(leaders.GLYPHS)}]\s*)+")

_LEADER_KEEPS = 48  # at most this many ways to choose the page's runs that stay dots


def _interior_runs(tokens: list[Token]) -> int:
    """How many interior leader runs `_leader_blanked` reads in `tokens`."""
    counted: list[int] = []
    _leader_blanked(tokens, count=counted)
    return counted[0] if counted else 0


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
    out: tuple[Token, ...],
    text: str,
    rules: frozenset[str],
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
                    if text[c1].isalpha() or text[c1].isdecimal() or text[c1] in GROUP_MARKS:
                        continue  # a dot or comma after a letter opens no number
                    exp_cut = False
                    exp_end = b
                    if text[c1] in MINUS_SIGNS and text[c1 - 1].isalpha():
                        # docs/scoring/reader.md:186,190: a dash after a 1-3 letter unit run is a signed
                        # exponent only in unit context (a number or another unit before it via space,
                        # `·`, `⋅`, `×` or `/`, or a following unit+exponent `M-1s-1`) with a one-digit
                        # exponent; not inside a number-bound quantity (`5 K-1`)
                        s0_chk = c1
                        while s0_chk > a and text[s0_chk - 1].isalpha():
                            s0_chk -= 1
                        prefix = text[s0_chk:c1]
                        exp_end = next((c for c in cuts if c > c1), b)
                        tail = text[c1 + 1 : exp_end]
                        ti = bisect.bisect_left(starts, c1) if ordered else -1
                        bound_qty = (
                            len(prefix) == 1
                            and ti >= 3
                            and out[ti - 2].cls == SPACE
                            and out[ti - 3].cls == QTY
                        )
                        if (
                            not bound_qty
                            and not (s0_chk > a and text[s0_chk - 1].isalnum())
                            and qtyscan.is_short_letter_run(prefix)
                            and len(tail) == 1
                            and tail.isdecimal()
                            and 0 <= ti < len(out)
                            and out[ti].start == c1
                            and (
                                (
                                    ti >= 3
                                    and out[ti - 2].cls == SYM
                                    and out[ti - 2].text in UNIT_DOTS + OPERATOR_SIGNS[0] + "/"
                                )
                                if "sup" in out[ti].markup
                                else _exponents.exp_context(out, ti)
                            )
                        ):
                            exp_cut = True
                        else:
                            continue
                    for c2 in [c for c in cuts if c > c1] + [b]:
                        if exp_cut and c2 != exp_end:
                            continue
                        part = text[c1:c2]
                        alt = reader.tokenize(part, rules=rules - {"comb_runs"})
                        if sum(len(t.text) for t in alt) != len(part):
                            continue
                        s0 = c1
                        while s0 > a and text[s0 - 1].isalpha():
                            s0 -= 1
                        # the cut part read with the letters before it: a sign it owes to a lost name
                        # (`abc(1)x-5`, R15) is no cut reading
                        if s0 < c1 and not exp_cut:
                            ctx = {
                                t.end - (c1 - s0): t.canon
                                for t in reader.tokenize(text[s0:c2], rules=rules - {"comb_runs"})
                                if t.cls == QTY and t.start >= c1 - s0
                            }
                            if any(
                                t.cls == QTY
                                and t.canon != ctx.get(t.end, t.canon)
                                and t.canon.lstrip(ARITHMETIC_SIGNS) == ctx.get(t.end, "")
                                for t in alt
                            ):
                                continue
                        lo = bisect.bisect_left(starts, c1) if ordered else 0
                        hi = bisect.bisect_right(starts, c2) if ordered else len(out)
                        here = [
                            t
                            for t in out[lo:hi]
                            if c1 <= t.start and t.end <= c2 and t.cls in (WORD, QTY, SYM)
                        ]
                        sup_exp_here = (
                            exp_cut and len(here) == 1 and here[0].cls == QTY and "sup" in here[0].markup
                        )
                        if not sup_exp_here and any(
                            t.cls == QTY and (t.canon[:1] in ARITHMETIC_SIGNS or "^" in t.canon) for t in here
                        ):
                            # the page already reads a sign or an exponent here: a cut that drops its context
                            # (`W·K-1`) would lose it
                            continue
                        if (
                            not sup_exp_here
                            and here
                            and here[0].start == c1
                            and here[-1].end == c2
                            and [t.canon for t in here if t.cls == QTY]
                            == [t.canon for t in alt if t.cls == QTY]
                        ):
                            # the page reads its quantities so already (`K-1`: the exponent's sign is the
                            # page's)
                            continue
                        parts.append((c1, alt))
            i = j + 1
    return parts
