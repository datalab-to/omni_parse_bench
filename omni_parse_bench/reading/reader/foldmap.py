"""The reader's fold map: aligns the raw text of a line with its folded text, and keeps what an offset
in one is in the other.
"""

from __future__ import annotations

import re
import unicodedata

from ... import work
from .records import QTY, SPACE, SYM, WORD
from .charscripts import _WRAP_HYPHEN
from .qtyscan import SOFT_BREAK, SUP_CLOSE, SUP_OPEN, _SUP_DIGITS, _SUP_GLYPH_CHARS, _SUP_MINUS
from .linescan import _tokenize_line  # noqa: F401


def _enclosed(c: str) -> bool:
    """ enclosed alphanumerics (U+2460-24FF, U+3200-32FF) are excluded from the NFKC fold."""
    # (+ the ideographic comma stays a list separator; / superscript and
    # subscript digits)
    from ..normalize import enclosed

    return enclosed(c) or 0x2080 <= ord(c) <= 0x2089 or c == "\u3001"


def _exponent_base(prev: str, c: str) -> bool:
    """Whether a superscript glyph `c` after `prev` is held (spec exponent law): after a letter a digit is
    held (`m²` is not `m2`, Q6); after any other non-blank base (a number, a symbol, a closing bracket) its
    digits and sign are held too, since flattening them would create or change a Number. The rest of a run is
    not held."""
    if prev.isalpha():
        return c in _SUP_DIGITS
    return not prev.isspace() and prev not in _SUP_DIGITS and prev != _SUP_MINUS


def _held(raw: str, k: int, before: str = "", frac: bool = False, run: bool = False) -> bool:
    c = raw[k]
    prev = raw[k - 1] if k > 0 else before
    if run and c in _SUP_DIGITS and prev in _SUP_DIGITS:
        b = k - 1
        while b > 0 and raw[b - 1] in _SUP_DIGITS:
            b -= 1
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
        _enclosed(c) or c == "\u2212"
        or ((c in _SUP_DIGITS or c == _SUP_MINUS) and bool(prev) and _exponent_base(prev, c))
    )


def _fold_around(
    raw: str, held: list[bool], line_start: bool, leader_start: bool | None = None, box_start: bool = False,
) -> tuple[
    str, list[tuple[int, int]],
]:
    """`fold_gap(raw)` with the characters flagged in `held` left as they are, and for each character of the
    result the (first, last) raw positions it comes from. The fold runs on each stretch between held
    characters (a held character is an annotation by offset, not a character the fold could mistake) and a
    held character maps to itself."""
    from ..fold import fold_gap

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


def _fold_records(
    u: str, recs: list[tuple], rules: frozenset[str], math_slots: frozenset[int] = frozenset(),
) -> list[tuple]:
    """The Id -> Text fold between the quantity scan and word tokenization: each run of Word, Sym and Space
    records is folded as text and, when the fold changed it, read into tokens again. A quantity, a mark and a
    wrap keep what the scan made of them. A re-read token stands for the whole run in the source (`lo:hi`)."""
    from ..fold import fold_gap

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
            if j < n and recs[j][0] in (WORD, SYM, SPACE) and any(
                u[x] in (SUP_OPEN, SUP_CLOSE) for x in range(recs[j - 1][4], recs[j][3])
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
            "".join("\n" if u[x] == SOFT_BREAK else u[x] for x in at) if "space_charged" in rules
            and SOFT_BREAK in u[lo:hi] else raw
        )
        roots = _root_held(raw, u[hi : hi + 2])
        at_start = i == 0 and "bullet_free" not in rules  # a bullet that starts a line is text 
        before = u[lo - 1] if lo > 0 and u[lo - 1] not in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK) else ""
        flags = [
            (spec and _held(raw, k, before, "window_edges" in rules, "space_charged" in rules)) or k in roots
            or at[k] in math_slots for k in range(len(raw))
        ]
        span = None
        if any(flags):
            # spec v1.5 D5/Q6/Q43: enclosed alphanumerics, subscripts and the superscript digit of a letter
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
            # unit (W6, Terra's law)
            # (a prefix count of those glyphs answers each span in constant time: wide spans stay linear)
            sup_before = [0]
            for ch in raw:
                sup_before.append(sup_before[-1] + (ch in _SUP_GLYPH_CHARS))
            printed = frozenset(
                x for x, (a0, b0) in enumerate(span)
                if (r := range(*slice(a0, b0 + 1).indices(len(raw))))
                and sup_before[r.stop] > sup_before[r.start]
            )
            # a dash the fold turned into `-` (an em dash) is no line-break hyphen: it never was one 
            no_wrap = frozenset(
                x for x,
                ch in enumerate(folded) if ch in _WRAP_HYPHEN and x < len(span)
                and raw[span[x][0]] not in _WRAP_HYPHEN
            )
            # S3: a sign that ends the stretch is the sign of the exponent the scan took as the next record
            # (`½ W·K-1`): the re-read sees it, and what it reads there stays the record's (a token inside it
            # is dropped, one across it takes it)
            tail_at: list[int] = []
            if (
                spec and j < n and recs[j][0] == QTY and recs[j][3] == hi
                and folded[-1:] in ("-", "\u2212", "+") and folded[-2:-1].isalpha()
            ):
                tail_at = [x for x in range(recs[j][3], recs[j][4]) if u[x] not in (SUP_OPEN, SUP_CLOSE)]
            tail = "".join(u[x] for x in tail_at)
            scan, whole = folded + tail, len(folded)
            span = span + [(len(raw) + m, len(raw) + m) for m in range(len(tail))]
            at = at + tail_at
            raw = raw + tail
            _tokenize_line(
                scan,
                [frozenset()] * len(scan),
                lambda *r, _a=again: _a.append(r),
                output=False,
                rules=rules,
                cut=i > 0,
                printed=printed,
                no_wrap=no_wrap,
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
            for c, t, k, a, b, sc in again:
                src = [span[x] for x in range(a, b)] or [span[min(a, len(scan) - 1)]]
                lo_, hi_ = at[min(x[0] for x in src)], at[max(x[1] for x in src)] + 1
                if "quantity_spec" in rules and c == SPACE and t == " ":
                    raw_sp = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if len(raw_sp) == 1 and raw_sp != " " and raw_sp.isspace():
                        t = raw_sp  # the printed space (a no-break space between digit groups costs at Text)
                if "quantity_spec" in rules and c in (SYM, QTY):
                    glyphs = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if (
                        glyphs and glyphs != t
                        and all(
                            ch in "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
                            for ch in glyphs
                        )
                    ):
                        # the printed form of a superscript glyph exponent (`x⁻¹`): the text of its sign and
                        # of its digits; the canon stays folded
                        t = (
                            glyphs[:1] if c == SYM and glyphs[0] == "\u207b" else glyphs[1:] if c == QTY
                            and glyphs[0] == "\u207b" and k.isdecimal() else glyphs
                        )
                if "quantity_spec" in rules and c == QTY:
                    glyphs = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if (
                        glyphs != t and any(
                            unicodedata.name(ch, "").startswith("VULGAR FRACTION") for ch in glyphs
                        )
                    ):
                        # the text keeps the fraction glyph (the canon stays `1/2`): one cell at
                        # Text and Cased
                        t = glyphs
                out.append((c, t, k, lo_, hi_, sc))
        i = j
    return out


_ROOT_NEXT = re.compile(r"[\w(\[{\\\u221a.+\-\u2212]")


_ROOT_NEXT_SPACED = re.compile(r"[+\-\u2212]?[\d(\[{\\]")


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


_CHUNKS = (64, 512, 4096)  # a stretch longer than the first is aligned piece by piece (difflib is quadratic)


def _pieces(raw: str, size: int) -> list[str]:
    """`raw` cut into pieces of about `size` characters, each cut before a starter (not a mark, a format
    character or a space, so a run of white space stays whole): the cuts the fold is likely to leave alone."""
    out, last, n = [], 0, len(raw)
    while n - last > size:
        x = last + size
        while x < n and (
            unicodedata.category(raw[x]) in ("Mn", "Mc", "Me", "Cf", "Zs", "Cc") or raw[x].isspace()
        ):
            x += 1
        if x >= n:
            break
        out.append(raw[last:x])
        last = x
    out.append(raw[last:])
    return out


def _fold_map(raw: str, folded: str, line_start: bool = False) -> list[tuple[int, int]]:
    """For each character of `folded`, the (first, last) raw positions it comes from: an unchanged stretch
    maps one to one, a rewritten stretch (`ﬁ` to `fi`) maps each of its characters to the raw stretch."""
    p = 0
    while p < min(len(raw), len(folded)) and raw[p] == folded[p]:
        p += 1
    q = 0
    while q < min(len(raw), len(folded)) - p and raw[-1 - q] == folded[-1 - q]:
        q += 1
    out = [(x, x) for x in range(p)]
    rm, fm = raw[p : len(raw) - q], folded[p : len(folded) - q]
    out.extend((p + a, p + b) for a, b in _align(rm, fm, line_start and p == 0))
    out.extend((len(raw) - q + x, len(raw) - q + x) for x in range(q))
    return out


def _align(rm: str, fm: str, line_start: bool) -> list[tuple[int, int]]:
    """The (first, last) positions of `rm` each character of `fm` comes from."""
    import difflib

    from ..fold import fold_gap

    if len(rm) > _CHUNKS[0] and len(fm) > _CHUNKS[0]:
        for size in _CHUNKS:
            parts = _pieces(rm, size)
            folds = [fold_gap(x, line_start=line_start and k == 0) for k, x in enumerate(parts)]
            if len(parts) > 1 and "".join(folds) == fm:
                out, base = [], 0
                for x, f in zip(parts, folds, strict=True):
                    out.extend((base + a, base + b) for a, b in _align(x, f, False))
                    base += len(x)
                return out
        if len(rm) * len(fm) > 4_000_000:  # no cheap alignment: the whole stretch maps to its whole source
            return [(0, max(len(rm) - 1, 0))] * len(fm)
    work.add("diff_cells", len(rm) * len(fm))
    out = []
    for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, rm, fm, autojunk=False).get_opcodes():
        if tag == "equal":
            out.extend((a0 + d, a0 + d) for d in range(a1 - a0))
        elif b1 > b0:
            out.extend([(a0, max(a1, a0 + 1) - 1)] * (b1 - b0))
    return out
