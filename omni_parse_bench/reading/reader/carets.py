"""A typed caret exponent is a raised run (rule `caret_exponent`, law `caret-is-superscript`).

`10^2`, `x^4` and `m^-1` outside math are the base followed by a raised run, as `10<sup>2</sup>` and the
Unicode
`10²`, `x⁴`, `m⁻¹` are: one syntax written three ways, so the three are graded alike, and the run then follows
every
rule of a raised run (quantity exponents, the either-reading of a raised run glued to a word, marks).

The exponent is a braced group (`x^{n+1}`, read without its braces), a parenthesized group (`x^(n+1)`, read
with its
parentheses), or a number or a run of letters with an optional leading sign (`m^-1`, `x^n`). The base is the
character right before the caret: a letter, a digit or a closing bracket. A caret with no base, a space after
it
or no exponent stays a literal caret. Text already raised, lowered, code or a math span is left alone.
"""

from ...math import mathspans
from .records import CODE_TEXT, FmtSeg
from omni_parse_bench.reading.classes import (
    ASCII_CLOSERS,
    CARET_OPEN_PAIRS,
    READER_CARET_RUN_RE,
    READER_SUPERSCRIPT_GLYPH_CHARS,
    SUPERSCRIPT_GLYPHS_MAP,
    script_form_letter,
)
from omni_parse_bench.reading import ucd

_RUN = READER_CARET_RUN_RE
_CLOSERS = ASCII_CLOSERS
_OPEN = CARET_OPEN_PAIRS
_SKIP = ("sup", "sub", CODE_TEXT)
_GLYPHS = SUPERSCRIPT_GLYPHS_MAP
_GLYPH_SET = READER_SUPERSCRIPT_GLYPH_CHARS
_SUP_MARK = frozenset({"sup"})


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


def _collect_caret_ops(segments: list, is_math, line: str) -> list[tuple[int, int, int, int]]:
    inside = bytearray(len(line))
    found = [(x.start, x.end) for x in mathspans.find(line)]
    for a, b in found + _bracketed(line):
        inside[a:b] = bytes([1]) * (b - a)
    if "$" in line and (last := mathspans.opened_never_closed(line, found + _bracketed(line))) >= 0:
        inside[last:] = bytes([1]) * (len(line) - last)
    scan = "".join(
        "\0" * len(text) if (is_math(markup) or any(m in markup for m in _SKIP)) else text
        for text, markup in segments
    )
    braces, parens = _matches(scan, "{", "}"), _matches(scan, "(", ")")
    ops: list[tuple[int, int, int, int]] = []
    i = 0
    while (k := scan.find("^", i)) >= 0:
        i = k + 1
        if inside[k] or not k or k + 1 >= len(scan):
            continue
        base = line[k - 1]
        if not (ucd.isalnum(base) or base in _CLOSERS):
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
    return ops


def raise_carets(segments: list, is_math, raw_segs: list | None = None) -> tuple[list, list | None]:
    """`segments` with each caret exponent split into base text and raised segment, keeping raw slices."""
    line = "".join(t for t, _ in segments)
    if "^" not in line:
        return segments, raw_segs
    ops = _collect_caret_ops(segments, is_math, line)
    if not ops:
        return segments, raw_segs
    line_raw: list[str] | None = None
    if raw_segs is not None:
        line_raw = [
            rc for (t, _), r in zip(segments, raw_segs, strict=True) for rc in (r if r is not None else t)
        ]
    out: list = []
    out_raw: list | None = [] if raw_segs is not None else None
    a, oi = 0, 0
    for idx_s, (text, markup) in enumerate(segments):
        b = a + len(text)
        pos = a
        seg_r = raw_segs[idx_s] if raw_segs is not None else None
        if not text:
            out.append((text, markup))
            if out_raw is not None:
                out_raw.append(seg_r)
            continue
        while pos < b:
            if oi < len(ops) and ops[oi][0] < b:
                k, es, ee, end = ops[oi]
                if k > pos:
                    out.append((text[pos - a : k - a], markup))
                    if out_raw is not None:
                        out_raw.append(seg_r[pos - a : k - a] if seg_r is not None else None)
                    pos = k
                if a <= es < b:
                    # the exponent starts here: a raised segment (written as the glyphs when it has them)
                    exp = line[es:ee]
                    glyphs = all(ch in _GLYPH_SET for ch in exp)
                    out.append((exp.translate(_GLYPHS), markup) if glyphs else (exp, markup | _SUP_MARK))
                    if out_raw is not None and line_raw is not None:
                        exp_chunks = list(line_raw[es:ee])
                        prefix = "".join(line_raw[k:es])
                        suffix = "".join(line_raw[ee:end])
                        exp_chunks[0] = prefix + exp_chunks[0]
                        exp_chunks[-1] = exp_chunks[-1] + suffix
                        out_raw.append(tuple(exp_chunks))
                pos = min(b, end)
                if end <= b:
                    oi += 1
            else:
                out.append((text[pos - a :], markup))
                if out_raw is not None:
                    out_raw.append(seg_r[pos - a :] if seg_r is not None else None)
                pos = b
        a = b
    return out, out_raw


def raise_glyph_letters(
    segments: list, fmt_segs: list, raw_segs: list | None = None
) -> tuple[list, list, list | None]:
    """The glyph of a raised or lowered letter (`ᴰ`, `ₐ`) is the letter in a raised or lowered run."""
    if not any(script_form_letter(ch) for t, _ in segments for ch in t):
        return segments, fmt_segs, raw_segs
    out_segs: list = []
    out_fmt: list = []
    out_raw: list | None = [] if raw_segs is not None else None
    for idx_s, ((text, markup), entry) in enumerate(zip(segments, fmt_segs, strict=True)):
        fc, in_code, inert, sd = entry.chars, entry.in_code, entry.inert, entry.script_depth
        seg_r = raw_segs[idx_s] if raw_segs is not None else None
        pos = 0
        for k, ch in enumerate(text):
            if (form := script_form_letter(ch)) is None or form[1] in markup:
                continue
            if k > pos:
                out_segs.append((text[pos:k], markup))
                out_fmt.append(FmtSeg(fc[pos:k], in_code, inert, sd))
                if out_raw is not None:
                    out_raw.append(seg_r[pos:k] if seg_r is not None else None)
            out_segs.append((form[0], markup | {form[1]}))
            out_fmt.append(FmtSeg(fc[k : k + 1], in_code, inert, sd))
            if out_raw is not None:
                out_raw.append(seg_r[k : k + 1] if seg_r is not None else (ch,))
            pos = k + 1
        if pos < len(text) or not text:
            out_segs.append((text[pos:], markup))
            out_fmt.append(FmtSeg(fc[pos:], in_code, inert, sd))
            if out_raw is not None:
                out_raw.append(seg_r[pos:] if seg_r is not None else None)
    return out_segs, out_fmt, out_raw
