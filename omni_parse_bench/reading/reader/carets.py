"""A typed caret exponent is a raised run (rule `caret_exponent`, law `caret-is-superscript`).

`10^2`, `x^4` and `m^-1` outside math are the base followed by a raised run, as `10<sup>2</sup>` and the
Unicode
`10²`, `x⁴`, `m⁻¹` are: one syntax written three ways, so the three are graded alike, and the run then follows
every
rule of a raised run (quantity exponents, the either-reading of a raised run glued to a word, marks).

The exponent is a braced group (`x^{n+1}`, read without its braces), a parenthesized group (`x^(n+1)`, read
with its
parentheses), or a run of digits and letters with an optional leading sign (`m^-1`, `x^n`). The base is the
character right before the caret: a letter, a digit or a closing bracket. A caret with no base, a space after
it
or no exponent stays a literal caret. Text already raised, lowered, code or a math span is left alone.
"""

import re

from ...math import mathspans
from .records import CODE_TEXT
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    ASCII_CLOSERS,
    SIGN_SCRIPT_FORMS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_OTHERS,
)

_RUN = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}]?[^\W_]+")
_CLOSERS = ASCII_CLOSERS
_OPEN = {"{": "}", "(": ")"}
_SKIP = ("sup", "sub", CODE_TEXT)
# the Unicode superscript glyphs: an exponent that has them is written as them, the form a raised run is read
# in too
_GLYPHS = str.maketrans(
    "0123456789+-\u2212=()in",
    SUPERSCRIPT_DIGITS
    + SIGN_SCRIPT_FORMS["+"][0]
    + SIGN_SCRIPT_FORMS["-"][0]
    + SIGN_SCRIPT_FORMS["-"][0]
    + SUPERSCRIPT_OTHERS,
)
_GLYPH_SET = frozenset(_GLYPHS)


def _matches(line: str, open_: str, close: str) -> dict[int, int]:
    """For each `open_` of `line` that closes, the index just past its `close` (one pass with a stack, so an
    unclosed run of them costs its length, not its square)."""
    out: dict[int, int] = {}
    stack: list[int] = []
    for i, ch in enumerate(line):
        if ch == open_:
            stack.append(i)
        elif ch == close and stack:
            out[stack.pop()] = i + 1
    return out


def _bracketed(line: str) -> list[tuple[int, int]]:
    """The spans `\\( .. \\)` and `\\[ .. \\]`; an opening with no close ends the search (no later one can
    close)."""
    spans = []
    for o, c in (("\\(", "\\)"), ("\\[", "\\]")):
        i = 0
        while (a := line.find(o, i)) >= 0:
            b = line.find(c, a + 2)
            if b < 0:
                break
            spans.append((a, b + 2))
            i = b + 2
    return spans


def raise_carets(segments: list, is_math) -> list:
    """`segments` (text, markup) with each caret exponent of the plain ones split into the base text and a
    raised segment. `is_math(markup)` says a segment stands for a math span. The line's text is read as one
    across inline markup (`x^<b>2</b>` is `x^2`, as the words of a line are): the exponent takes the markup of
    the segment it starts in."""
    line = "".join(t for t, _ in segments)
    if "^" not in line:
        return segments
    # Note: a caret inside a math span (`$..$`, `\\(..\\)`, `\\[..\\]`) is the span's own, read as math
    inside = bytearray(len(line))
    found = [(x.start, x.end) for x in mathspans.find(line)]
    for a, b in found + _bracketed(line):
        inside[a:b] = b"\1" * (b - a)
    # Note: a `$` that opens math (a letter, a command or a bracket right after it) and never closes, as in a
    # claim cut inside a span (`$ax^2 + bx`), runs to the end of the line, as the page's own span does
    if (
        "$" in line
        and (last := line.rfind("$")) >= 0
        and not inside[last]
        and line[last - 1 : last] != "\\"
        and (line[last + 1 : last + 2].isalpha() or line[last + 1 : last + 2] in ("\\", "(", "[", "{"))
    ):
        inside[last:] = b"\1" * (len(line) - last)
    # the text a caret exponent is read in: the characters of a raised, lowered, code or math segment are not
    # part of it (they stay as they are), whatever stands beside them
    scan = []
    for text, markup in segments:
        barrier = is_math(markup) or any(m in markup for m in _SKIP)
        scan.append("\0" * len(text) if barrier else text)
    scan = "".join(scan)
    braces, parens = _matches(scan, "{", "}"), _matches(scan, "(", ")")
    ops: list[
        tuple[int, int, int, int]
    ] = []  # caret, start of the exponent, its end in the text, end of the group
    i = 0
    while (k := scan.find("^", i)) >= 0:
        i = k + 1
        if inside[k] or not k or k + 1 >= len(scan):
            continue
        base = line[k - 1]
        if not (base.isalnum() or base in _CLOSERS):
            continue
        c = scan[k + 1]
        if c in _OPEN:
            end = (braces if c == "{" else parens).get(k + 1, -1)
            es, ee = (k + 2, end - 1) if c == "{" else (k + 1, end)
        elif m := _RUN.match(scan, k + 1):
            es, ee = k + 1, m.end()
            end = ee
        else:
            continue
        if end < 0 or not scan[es:ee].strip("()") or "\0" in scan[es:ee]:
            continue
        ops.append((k, es, ee, end))
        i = end
    if not ops:
        return segments
    out: list = []
    a, oi = 0, 0
    for text, markup in segments:
        b = a + len(text)
        pos = a
        if not text:
            out.append((text, markup))
            continue
        while pos < b:
            if oi < len(ops) and ops[oi][0] < b:
                k, es, ee, end = ops[oi]
                if k > pos:
                    out.append((text[pos - a : k - a], markup))
                    pos = k
                if a <= es < b:
                    # the exponent starts here: a raised segment (written as the glyphs when it has them)
                    exp = line[es:ee]
                    glyphs = all(ord(ch) in _GLYPH_SET for ch in exp)
                    out.append((exp.translate(_GLYPHS), markup) if glyphs else (exp, markup | {"sup"}))
                pos = min(b, end)
                if end <= b:
                    oi += 1
            else:
                out.append((text[pos - a :], markup))
                pos = b
        a = b
    return out
