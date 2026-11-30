"""Math spans read three ways, behind one pairing primitive: the ports of the reader's and the chain's math helpers.

Each projection is explicit and none converts into another:

* `spans` -- delimiter pairing (`$..$`, `$$..$$`, `\\(..\\)`, `\\[..\\]`) over a flat line: [(start, end)] in source
  coordinates. One definition of what the reader's `_math_segments`, `_script_math` and `_escaped_math_plain` each
  rebuilt (the bracket pairs that hold no dollar, then `mathspans.find` apart from them).
* `segments` / `across` -- the source-mapped projection: a line's (text, markup) segments with each span one
  placeholder segment (tagged `_MATH_SEG`) and the span sources in order.
* `scripts` -- the output direction: `<sub>`/`<sup>` inside a span become `_x` / `^x` (spec v1.5n-R, C9).
* `reading` -- the gold fold: the span's text as the released text view writes it (`normalize._math_to_text`).
* `exponents` -- the add-only output reading: a `^`/`_` group keeps the glyph script the page would write.
* `escaped_plain` -- spec v1.5h: an escaped currency or percent sign inside a span reads as the plain character.

The tags and the scan-alphabet helper still live in `reader`; they are imported where used (a function-level import,
as the reader imports `mathspans`), so `reader` and `chain` may import this module at the top.
"""
from __future__ import annotations

import re

import regex

BRACKET = re.compile(r"\\\((?P<a>.+?)\\\)|\\\[(?P<b>.+?)\\\]", re.S)
ESCAPE = re.compile(r"\\([$%#&_])")


def _brackets(plain: str) -> list:
    return [m for m in BRACKET.finditer(plain) if "$" not in m[0][2:-2]]


def spans(plain: str) -> list[tuple[int, int]]:
    """Every math span of `plain` as sorted, distinct (start, end) pairs."""
    from . import mathspans

    brackets = _brackets(plain)
    apart = tuple((m.start(), m.end()) for m in brackets)
    return sorted({(m.start(), m.end()) for m in brackets} | {(x.start, x.end) for x in mathspans.find(plain, apart=apart)})


def escaped_plain(s: str) -> str:
    """Port of `reader._escaped_math_plain`."""
    from . import mathspans

    brackets = _brackets(s)
    apart = tuple((m.start(), m.end()) for m in brackets)
    found = {(m.start(), m.end(), m[0][2:-2]) for m in brackets}
    found |= {(x.start, x.end, x.body) for x in mathspans.find(s, apart=apart)}
    out, pos = [], 0
    for a, b, body in sorted(found):
        if a < pos or not ESCAPE.search(body):
            continue
        plain = ESCAPE.sub(r"\1", body.strip())
        if mathspans.has_markup(plain) or mathspans.LETTERS.fullmatch(plain):
            continue
        out += [s[pos:a], plain]
        pos = b
    return "".join(out) + s[pos:]


def reading(src: str) -> str:
    """Port of `reader._math_reading`: the gold fold of one span."""
    from . import normalize

    try:
        read = normalize._math_to_text(src)
    except Exception:
        return src
    return read if read and read != src else src


def segments(segs: list, across_markup: bool = False, escaped: frozenset[int] = frozenset()) -> tuple[list, list[str]]:
    """Port of `reader._math_segments`."""
    from . import reader as r

    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs, []
    joined: list = []
    for text, markup in segs:
        if joined and joined[-1][1] == markup and r._SOFT not in markup:
            joined[-1] = (joined[-1][0] + text, markup)
        else:
            joined.append((text, markup))
    segs = joined
    real = "".join(t for t, _ in segs)
    line_break, not_dollar = r._unassigned(real, 2)
    plain = "".join(line_break if r._SOFT in m else t for t, m in segs)
    if escaped:
        plain = "".join(not_dollar if x in escaped else c for x, c in enumerate(plain))
    found = spans(plain)
    if across_markup:
        return across(segs, real, [x for x in found if line_break not in plain[x[0] : x[1]]])
    out: list = []
    srcs: list[str] = []
    pos = 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        at = lo
        for s0, s1 in found:
            if s0 >= at and s1 <= hi:
                if s0 > at:
                    out.append((real[at:s0], markup))
                out.append((r._MATH_FILL, markup | {r._MATH_SEG}))
                srcs.append(real[s0:s1])
                at = s1
        if at < hi:
            out.append((real[at:hi], markup))
        pos = hi
    return out, srcs


def scripts(segs: list) -> list:
    """Port of `reader._script_math`."""
    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs
    found = spans(plain)
    out, pos = [], 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        pos = hi
        mark = "_" if "sub" in markup else "^" if "sup" in markup else ""
        if mark == "^" and text.isdigit():
            mark = ""
        if mark and text and any(a <= lo and hi <= b for a, b in found) and plain[lo - 1 : lo] != mark:
            text = mark + (text if len(text) == 1 else "{" + text + "}")
            markup = markup - {"sub", "sup"}
        out.append((text, markup))
    return out


def across(segs: list, plain: str, found: list) -> tuple[list, list[str]]:
    """Port of `reader._math_across`."""
    from . import reader as r

    bounds, pos = [], 0
    for text, markup in segs:
        bounds.append((pos, pos + len(text), markup))
        pos += len(text)
    out: list = []
    srcs: list[str] = []

    def copy(lo: int, hi: int) -> None:
        for a, b, markup in bounds:
            x, y = max(a, lo), min(b, hi)
            if x < y:
                out.append((plain[x:y], markup))

    cur = 0
    for s0, s1 in found:
        if s0 < cur:
            continue
        copy(cur, s0)
        common = frozenset.intersection(*[m for a, b, m in bounds if a < s1 and b > s0])
        out.append((r._MATH_FILL, common | {r._MATH_SEG}))
        srcs.append(plain[s0:s1])
        cur = s1
    copy(cur, len(plain))
    return out, srcs


_TEX_INDEX = regex.compile(r"([\^_])(?:\{(-?\d{1,2})\}|(\d))")
_SUP_TABLE = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUB_TABLE = str.maketrans("-0123456789", "₋₀₁₂₃₄₅₆₇₈₉")


def exponents(tex: str, read: str) -> str:
    """Port of `chain._math_exponents`."""
    if "^" not in tex and "_" not in tex:
        return read
    from . import normalize

    tex = regex.sub(r"\s+(?=[\^_])", "", tex)
    swapped = _TEX_INDEX.sub(lambda m: (m[2] or m[3]).translate(_SUP_TABLE if m[1] == "^" else _SUB_TABLE), tex)
    try:
        out = normalize._math_to_text(swapped)
    except Exception:
        return read
    return out or read
