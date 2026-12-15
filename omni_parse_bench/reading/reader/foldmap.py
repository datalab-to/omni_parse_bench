"""The reader's fold map: aligns the raw text of a line with its folded text, and keeps what an offset
in one is in the other.
"""

import functools
import re
import unicodedata

from ..fold import enclosed as _norm_enclosed, fold_gap, fold_gap_map
from .records import QTY, SPACE, SYM, WORD
from .qtyscan import SUP_DIGITS, SUP_GLYPH_CHARS, SUP_MINUS
from .tags import SOFT_BREAK, SUP_CLOSE, SUP_OPEN
from .linescan import tokenize_line
from omni_parse_bench.reading.classes import ARITHMETIC_SIGNS, HYPHENS, SUBSCRIPT_DIGITS, WORD_INNER_MARKS

_WORD_INNER = frozenset(WORD_INNER_MARKS)
_INLINE_WRAP = frozenset(HYPHENS)


def _enclosed(c: str) -> bool:
    """enclosed alphanumerics (U+2460-24FF, U+3200-32FF) are excluded from the NFKC fold."""
    # (+ the ideographic comma stays a list separator; / superscript and
    # subscript digits)
    if c.isascii():
        return False
    return _norm_enclosed(c) or c in SUBSCRIPT_DIGITS or c == "\u3001"


def _exponent_base(prev: str, c: str) -> bool:
    """Whether a superscript glyph `c` after `prev` is held: after a letter a digit is
    held (`m²` is not `m2`); after any other non-blank base (a number, a symbol, a closing bracket) its
    digits and sign are held too, since flattening them would create or change a Number. The rest of a run is
    not held."""
    if prev.isalpha():
        return c in SUP_DIGITS
    return not prev.isspace() and prev not in SUP_DIGITS and prev != SUP_MINUS


@functools.lru_cache(maxsize=8)
def _digit_run_starts(raw: str) -> tuple[int, ...]:
    """For each position, where the run of superscript digits ending there starts (one pass, so a long run
    costs its length, not its square)."""
    out, start = [], 0
    for k, ch in enumerate(raw):
        start = start if ch in SUP_DIGITS and k and raw[k - 1] in SUP_DIGITS else k
        out.append(start)
    return tuple(out)


def _digit_run_start(raw: str, k: int) -> int:
    return _digit_run_starts(raw)[k]


def _held(raw: str, k: int, before: str = "", frac: bool = False, run: bool = False) -> bool:
    c = raw[k]
    if c.isascii():
        return False
    prev = raw[k - 1] if k > 0 else before
    if run and c in SUP_DIGITS and prev in SUP_DIGITS:
        b = _digit_run_start(raw, k - 1)
        if (raw[b - 1] if b > 0 else before).isalpha():
            # (space_charged): a raised digit run glued after a letter is held whole (`Browser²⁴`), as
            # `<sup>24</sup>` is one Mark
            return True
    if frac and prev.isalpha() and unicodedata.name(c, "").startswith("VULGAR FRACTION"):
        # a fraction glyph glued to a letter keeps its glyph (the fold's `3/4` would leak its `3`
        # into the word)
        return True
    # `m²` is not `m2`; a minus sign is a dash variant that folds only at Cased/Words
    return (
        _enclosed(c)
        or c == "\u2212"
        or ((c in SUP_DIGITS or c == SUP_MINUS) and bool(prev) and _exponent_base(prev, c))
    )


def _fold_around(
    raw: str,
    held: list[bool],
    line_start: bool,
    leader_start: bool | None = None,
    box_start: bool = False,
) -> tuple[
    str,
    list[tuple[int, int]],
]:
    """`fold_gap(raw)` with the characters flagged in `held` left as they are, and for each character of the
    result the (first, last) raw positions it comes from. The fold runs on each stretch between held
    characters (a held character is an annotation by offset, not a character the fold could mistake) and a
    held character maps to itself."""

    out: list[str] = []
    span: list[tuple[int, int]] = []
    k, n = 0, len(raw)
    while k < n:
        j = k
        if held[k]:
            while j < n and held[j]:
                j += 1
            out.append(raw[k:j])
            span.extend((x, x) for x in range(k, j))
        else:
            while j < n and not held[j]:
                j += 1
            first = line_start and k == 0
            piece = fold_gap(
                raw[k:j],
                line_start=first,
                leader_start=None if leader_start is None else leader_start and k == 0,
                bullet_start=box_start and k == 0,
            )
            out.append(piece)
            span.extend((k + x, k + y) for x, y in _fold_map(raw[k:j], piece, first))
        k = j
    return "".join(out), span


def fold_records(
    u: str,
    recs: list[tuple],
    rules: frozenset[str],
    math_slots: frozenset[int] = frozenset(),
    u_fmt: list[frozenset[str]] | None = None,
) -> list[tuple]:
    """The Id -> Text fold between the quantity scan and word tokenization: each run of Word, Sym and Space
    records is folded as text and, when the fold changed it, read into tokens again. A quantity, a mark and a
    wrap keep what the scan made of them. A re-read token stands for the whole run in the source (`lo:hi`)."""

    out: list[tuple] = []
    spec = "quantity_spec" in rules
    i, n = 0, len(recs)
    while i < n:
        if recs[i][0] not in (WORD, SYM, SPACE):
            out.append(recs[i])
            i += 1
            continue
        j = i
        while j < n and recs[j][0] in (WORD, SYM, SPACE):
            j += 1
            # a raised run is a run of its own: the fold of the text around it (a curly closing quote) must
            # not read it into the word before it (`Appearance<sup>a</sup>”`)
            if (
                j < n
                and recs[j][0] in (WORD, SYM, SPACE)
                and any(u[x] in (SUP_OPEN, SUP_CLOSE) for x in range(recs[j - 1][4], recs[j][3]))
            ):
                break
        lo, hi = recs[i][3], recs[j - 1][4]
        at = [x for x in range(lo, hi) if u[x] not in (SUP_OPEN, SUP_CLOSE)]  # raw position -> offset in u
        # a source line end keeps its newline for the fold, which a leader run never crosses (`funny
        # ...` then `...` on the next line)
        raw = "".join(" " if u[x] == SOFT_BREAK else u[x] for x in at)
        # the newline is carried to the fold only (a leader run never crosses it); everywhere else it is the
        # blank it reads as (W2a)
        fold_raw = (
            "".join("\n" if u[x] == SOFT_BREAK else u[x] for x in at)
            if "space_charged" in rules and SOFT_BREAK in u[lo:hi]
            else raw
        )
        at_start = i == 0 and "bullet_free" not in rules  # a bullet that starts a line is text
        before = u[lo - 1] if lo > 0 and u[lo - 1] not in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK) else ""
        raised = u.rfind(SUP_OPEN, 0, lo) > u.rfind(SUP_CLOSE, 0, lo)  # in a raised or lowered run
        if raw.isascii():
            has_flags = bool(math_slots) and any(x in math_slots for x in at)
            flags = [x in math_slots for x in at] if has_flags else None
        else:
            roots = _root_held(raw, u[hi : hi + 2])
            win_edges = "window_edges" in rules
            sp_chg = "space_charged" in rules
            flags = [
                (spec and _held(raw, k, before, win_edges, sp_chg)) or k in roots or at[k] in math_slots
                for k in range(len(raw))
            ]
            has_flags = any(flags)
        span = None
        if has_flags:
            assert flags is not None
            # enclosed alphanumerics, subscripts and the superscript digit of a letter
            # keep their glyph
            folded, span = _fold_around(
                raw,
                flags,
                at_start,
                (i == 0 and "math_reading" not in rules) if "space_charged" in rules else None,
                i == 0,
            )
        else:
            folded = fold_gap(
                fold_raw,
                line_start=at_start,
                leader_start=(i == 0 and "math_reading" not in rules) if "space_charged" in rules else None,
                bullet_start=i == 0,
            )
        if folded == raw:
            out.extend(recs[i:j])
        else:
            again: list[tuple] = []
            span = span or _fold_map(raw, folded, line_start=at_start)
            # the digits that stood as superscript glyphs (`x⁻¹`) are an exponent's: no Number that binds a
            # unit
            # (a prefix count of those glyphs answers each span in constant time: wide spans stay linear)
            sup_before = [0]
            for ch in raw:
                sup_before.append(sup_before[-1] + (ch in SUP_GLYPH_CHARS))
            printed = frozenset(
                x
                for x, (a0, b0) in enumerate(span)
                if (r := range(*slice(a0, b0 + 1).indices(len(raw))))
                and sup_before[r.stop] > sup_before[r.start]
            )
            # a dash the fold turned into `-` (e.g. an em/en dash or minus sign) is no inline dash+space wrap,
            # and an em/en dash is no word-inner hyphen
            no_wrap = frozenset(
                x
                for x, ch in enumerate(folded)
                if ch in _INLINE_WRAP and x < len(span) and raw[span[x][0]] not in _INLINE_WRAP
            )
            no_inner = frozenset(
                x
                for x, ch in enumerate(folded)
                if ch in _WORD_INNER and x < len(span) and raw[span[x][0]] not in _WORD_INNER
            )
            # S3: a sign that ends the stretch is the sign of the exponent the scan took as the next record
            # (`½ W·K-1`): the re-read sees it, and what it reads there stays the record's (a token inside it
            # is dropped, one across it takes it)
            tail_at: list[int] = []
            if (
                spec
                and j < n
                and recs[j][0] == QTY
                and recs[j][3] == hi
                and folded[-1:] in ARITHMETIC_SIGNS
                and folded[-2:-1].isalpha()
            ):
                tail_at = [x for x in range(recs[j][3], recs[j][4]) if u[x] not in (SUP_OPEN, SUP_CLOSE)]
            tail = "".join(u[x] for x in tail_at)
            scan, whole = folded + tail, len(folded)
            span = span + [(len(raw) + m, len(raw) + m) for m in range(len(tail))]
            at = at + tail_at
            raw = raw + tail
            tokenize_line(
                scan,
                [frozenset()] * len(scan),
                lambda *r, _a=again: _a.append(r),
                output=False,
                rules=rules,
                cut=i > 0,
                printed=printed,
                no_wrap=no_wrap,
                no_inner=no_inner,
                before=before,
            )
            if tail:
                # a token wholly inside the exponent is the record's own
                again = [r for r in again if r[3] < whole]
                if again and again[-1][4] > whole:
                    j += 1  # a token reads across into the exponent: it takes the record
            while again and again[0][0] == SPACE and not out:
                again.pop(0)
            while again and again[-1][0] == SPACE and j == n:
                again.pop()
            prev = None  # the token before (a Sym ends where a signed number starts)
            for c, t, k, a, b, sc in again:
                src = [span[x] for x in range(a, b)] or [span[min(a, len(scan) - 1)]]
                r_lo, r_hi = min(x[0] for x in src), max(x[1] for x in src)
                lo_, hi_ = at[r_lo], at[r_hi] + 1
                char_marks: tuple[frozenset[str], ...] | None = None
                if u_fmt is not None:

                    def _span_mark(a0: int, b0: int, at=at):
                        if a0 == b0:
                            return u_fmt[at[a0]]
                        ms = [u_fmt[at[r]] for r in range(a0, b0 + 1)]
                        return frozenset.intersection(*ms) if all(type(m) is frozenset for m in ms) else ms[0]

                    if b - a == len(t):
                        char_marks = tuple([_span_mark(span[x][0], span[x][1]) for x in range(a, b)])
                    else:
                        char_marks = tuple(
                            [
                                _span_mark(src[min(d, len(src) - 1)][0], src[min(d, len(src) - 1)][1])
                                for d in range(len(t))
                            ]
                        )
                if "quantity_spec" in rules and c == SPACE and t == " ":
                    raw_sp = raw[r_lo : r_hi + 1]
                    if len(raw_sp) == 1 and raw_sp != " " and raw_sp.isspace():
                        t = raw_sp  # the printed space (a no-break space between digit groups costs at Text)
                        if u_fmt is not None:
                            char_marks = (u_fmt[at[r_lo]],)
                if "quantity_spec" in rules and c in (SYM, QTY):
                    glyphs = raw[r_lo : r_hi + 1]
                    if glyphs and glyphs != t and all(ch == SUP_MINUS or ch in SUP_DIGITS for ch in glyphs):
                        # the printed form of a superscript glyph exponent (`x⁻¹`): the text of its sign and
                        # of its digits; the canon stays folded
                        # (a number that keeps the sign of the dash Sym before it, `kg⁻¹`, prints its digits:
                        # the sign is that Sym's, never printed twice)
                        signed = k.isdecimal() or (
                            k[:1] == "-"
                            and k[1:].isdecimal()
                            and prev is not None
                            and prev[0] == SYM
                            and prev[4] == a
                            and raised
                        )
                        if c == SYM and glyphs[0] == "\u207b":
                            t = glyphs[:1]
                            if u_fmt is not None:
                                char_marks = (u_fmt[at[r_lo]],)
                        elif c == QTY and glyphs[0] == "\u207b" and signed:
                            t = glyphs[1:]
                            if u_fmt is not None:
                                char_marks = tuple(u_fmt[at[r]] for r in range(r_lo + 1, r_hi + 1))
                        else:
                            t = glyphs
                            if u_fmt is not None:
                                char_marks = tuple(u_fmt[at[r]] for r in range(r_lo, r_hi + 1))
                if "quantity_spec" in rules and c == QTY:
                    glyphs = raw[r_lo : r_hi + 1]
                    if glyphs != t and any(
                        unicodedata.name(ch, "").startswith("VULGAR FRACTION") for ch in glyphs
                    ):
                        # the text keeps the fraction glyph (the canon stays `1/2`): one cell at
                        # Text and Cased
                        t = glyphs
                        if u_fmt is not None:
                            char_marks = tuple(u_fmt[at[r]] for r in range(r_lo, r_hi + 1))
                if u_fmt is not None:
                    out.append((c, t, k, lo_, hi_, sc, char_marks))
                else:
                    out.append((c, t, k, lo_, hi_, sc))
                prev = (c, t, k, a, b)
        i = j
    return out


_ROOT_NEXT = re.compile(rf"[\w(\[{{\\\u221a.{re.escape(ARITHMETIC_SIGNS)}]")


_ROOT_NEXT_SPACED = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}]?[\d(\[{{\\]")


def _root_held(raw: str, after: str) -> set[int]:
    """The offsets in `raw` of its last `√` run, kept from the checkbox fold when the character right after
    the stretch (a quantity, a bracket, a backslash: what the fold cannot see) makes it a root (`√2`, `√ 2`),
    not a tick."""
    body = raw.rstrip()
    if not body.endswith("\u221a") or not after:
        return set()
    spaced = len(body) < len(raw)
    if (_ROOT_NEXT_SPACED if spaced else _ROOT_NEXT).match(after):
        return set(range(len(body.rstrip("\u221a")), len(body)))
    return set()


@functools.lru_cache(maxsize=8192)
def _fold_map_cached(raw: str, line_start: bool) -> tuple[str, tuple[tuple[int, int], ...]]:
    return fold_gap_map(raw, line_start=line_start)


def _fold_map(raw: str, folded: str, line_start: bool = False) -> list[tuple[int, int]]:
    """For each character of `folded`, the (first, last) raw positions it comes from, tracked directly through
    the one fold (`reading/fold.py:fold_gap_map`)."""
    if raw == folded:
        return [(x, x) for x in range(len(raw))]
    got, spans = _fold_map_cached(raw, line_start)
    if got == folded:
        return list(spans)
    return [(0, max(len(raw) - 1, 0))] * len(folded)
