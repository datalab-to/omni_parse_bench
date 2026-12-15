"""Math-span delimiter pairing and explicit text/segment/script/exponent projections.

Provides one pairing primitive (`spans`, `read_math`) and the line-level projections used by the reader
and the chain (`math_to_text`, `reading`, `exponents`, `escaped_plain`, `project`, `segments`, `scripts`).
"""

import bisect
import functools
import re

import regex

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import tags
from omni_parse_bench.reading.classes import (
    GROUP_MARKS,
    MINUS_SIGNS,
    PLAIN_MATH_OPS,
    SIGN_SCRIPT_FORMS,
    SUPERSCRIPT_DIGITS,
    UNIT_PRODUCT_SIGNS,
)

from . import katexread, mathspans, tex_prepass

BRACKET = re.compile(r"\\\((?P<a>.+?)\\\)|\\\[(?P<b>.+?)\\\]", re.S)
ESCAPE = re.compile(r"\\([$%#&_])")

_GROUP_BLANK = "\uf8ff"
_BRACKET_MATH = re.compile(r"\\\[([^\u2029]+?)\\\]")
_PAREN_MATH = re.compile(r"\\\(([^\u2029]+?)\\\)")
_OWN_DOLLAR = re.compile(r"(?<!\\)\$")
_LATEX_RESIDUE = re.compile(r"[_^{}\\]")
_HELD_DOLLAR = "\ue002"
_PLAIN_MATH_OPS = regex.escape(PLAIN_MATH_OPS)
_PLAIN_MATH = regex.compile(
    rf"[\d{regex.escape(GROUP_MARKS)}\s]*[{_PLAIN_MATH_OPS}][\d{regex.escape(GROUP_MARKS)}\s{_PLAIN_MATH_OPS}]*"
)
_SUPS = SIGN_SCRIPT_FORMS["-"][0] + SUPERSCRIPT_DIGITS
_UNIT_FACTOR = rf"\p{{L}}{{1,3}}[{_SUPS}]*"
_UNIT_CHAIN = regex.compile(rf"{_UNIT_FACTOR}(?:[ {regex.escape(UNIT_PRODUCT_SIGNS)}]{_UNIT_FACTOR})+")
_UNIT_SRC = regex.compile(rf"[\p{{L}}\d\s\\{{}}^_{regex.escape(MINUS_SIGNS + UNIT_PRODUCT_SIGNS)}]*")


def spans(plain: str) -> list[tuple[int, int]]:
    """Every math span of `plain` as sorted, distinct `(start, end)` pairs."""
    brackets = _brackets(plain)
    apart = tuple((m.start(), m.end()) for m in brackets)
    return sorted(
        {(m.start(), m.end()) for m in brackets}
        | {(x.start, x.end) for x in mathspans.find(plain, apart=apart)}
    )


def read_math(
    q: views.Seq, *, keep_blanks: bool = False
) -> tuple[views.Seq, list[mathspans.Span], list[mathspans.Span]]:
    """Read `\\(..\\)`, `\\[..\\]`, and dollar-delimited math spans of a text view once for both the text
    and equation paths."""
    parens: list[mathspans.Span] = []
    held: list[tuple[int, int]] = []
    placed: list[tuple[int, int]] = []
    apart: list[tuple[int, int]] = []
    if "\\[" in q.s or "\\(" in q.s:
        q = q.sub(_BRACKET_MATH, lambda m: f"$${m[1]}$$")
        kept: list[tuple[str, str | None, bool]] = []

        def paren(m: re.Match[str]) -> str:
            t = _display_or_paren(m[0], m[1], inline=True, keep_blanks=keep_blanks)
            kept.append((m[1], t, t != m[0]))
            return f"${m[1]}$" if t is None else t

        q = q.sub(_PAREN_MATH, paren, placed)
        for (a, b), (body, t, read) in zip(placed, kept, strict=True):
            if not _OWN_DOLLAR.search(body):
                apart.append((a, b))
            if t is None:
                held += [(a, b - 1)]
            if t is not None or body.strip():
                parens.append(mathspans.Span(a, b, body, read, False))
    # Hold unread `\(..\)` dollars so outer `find` does not pair them with surrounding text.
    chars = list(q.s)
    for a, b in held:
        chars[a] = chars[b] = _HELD_DOLLAR
    fed = "".join(chars) if held else q.s
    found = [
        x._replace(body=q.s[x.start + (d := 2 if x.display else 1) : x.end - d])
        for x in mathspans.find(fed, apart=tuple(apart))
    ]
    if held:
        pads = mathspans.pads_math(q.s)
        for a, b in held:
            found += [
                x._replace(start=x.start + a, end=x.end + a)
                for x in mathspans.find(q.s[a : b + 1], pads)
                if (x.start, x.end) == (0, b + 1 - a)
            ]
        found.sort(key=lambda x: x.start)
    return q, parens, found


def math_to_text(s: str, *, keep_blanks: bool = False) -> str:
    """Replace readable math spans in `s` with their plain-text KaTeX projection."""
    if "$" not in s and "\\(" not in s and "\\[" not in s:
        return s
    q, _, found = read_math(views.Seq(s), keep_blanks=keep_blanks)
    s = q.s
    out, i = [], 0
    for span in found:
        if span.display:
            t = _display_or_paren(s[span.start : span.end], span.body, inline=False, keep_blanks=keep_blanks)
            if t is None or t == s[span.start : span.end]:
                continue
        elif span.read:
            t = _read(span.body, keep_blanks=keep_blanks)
        else:
            continue
        out += [s[i : span.start], t]
        i = span.end
    return "".join(out) + s[i:]


@functools.lru_cache(maxsize=16384)
def reading(src: str, group_blanks: bool = False, keep_blanks: bool = False) -> str:
    """Gold text fold of one math span (with optional intra-group blank preservation)."""
    try:
        read = math_to_text(src, keep_blanks=keep_blanks)
        if group_blanks and read != src and (marked := tex_prepass.group_blanks(src, _GROUP_BLANK)) != src:
            with_blanks = math_to_text(marked, keep_blanks=keep_blanks)
            if with_blanks.replace(_GROUP_BLANK, "") == read:
                read = with_blanks.replace(_GROUP_BLANK, " ")
    except Exception:
        return src
    return read if read and read != src else src


def exponents(tex: str, read: str) -> str:
    """Read a span through the cached KaTeX tree with numeric/charge scripts written as Unicode glyphs."""
    tex = tex_prepass.prepare_exponents(tex)
    if "^" not in tex and "_" not in tex:
        return read
    body = mathspans.strip_delimiters(tex.strip())
    dense = mathspans.dense(body)
    out = katexread.to_text(dense, glyph_scripts=True)
    if out:
        return _LATEX_RESIDUE.sub("", out) or read
    return read


def escaped_plain(s: str) -> str:
    """Replace math spans holding only an escaped plain symbol (`\\$`, `\\%`, `\\#`, `\\&`, `\\_`)
    with the symbol."""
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


def unescape_dollars(segs: list) -> tuple[list, frozenset[int]]:
    """Rewrite `\\$` to `$` across `segs` and return the unescaped offsets so they never act as delimiters."""
    escaped: set[int] = set()
    plain, pos = [], 0
    for text, markup in segs:
        head, *rest = text.split("\\$")
        for part in rest:
            escaped.add(pos + len(head))
            head += "$" + part
        plain.append((head, markup))
        pos += len(head)
    return plain, frozenset(escaped)


def unescape(segs: list, rules: frozenset[str]) -> tuple[list, frozenset[int]]:
    """Run `unescape_dollars` when `quantity_spec` is active and `\\$` appears in `segs`."""
    if "quantity_spec" in rules and any("\\$" in t for t, _ in segs):
        return unescape_dollars(segs)
    return segs, frozenset()


def project(segs: list, rules: frozenset[str], output: bool) -> tuple[list, list[str]]:
    """Run `unescape` then `project_math` on a line's segments."""
    segs, escaped = unescape(segs, rules)
    out, found, _ = project_math(segs, escaped, rules, output)
    return out, found


def project_math(
    segs: list,
    escaped: frozenset[int],
    rules: frozenset[str],
    output: bool,
    baseline: bool = False,
) -> tuple[list, list[str], list[tuple[int, int]]]:
    """Project math spans in `segs` according to `rules` and `output` direction."""
    raised = any("sub" in m or "sup" in m for _, m in segs)
    pos_map: list[int] | None = None
    if output and "quantity_spec" in rules and raised and not baseline:
        segs, pos_map = scripts(segs)
    across_markup = "math_across_markup" in rules
    if "math_spans" in rules and (output or "quantity_spec" not in rules):
        placed, found, proj_spans = segments(segs, across_markup, escaped)
        if pos_map is not None:
            proj_spans = [(pos_map[a], pos_map[b]) for a, b in proj_spans]
        if "quantity_spec" in rules:
            placed, found = _inline_plain(placed, found)
        return placed, found, proj_spans
    if "quantity_spec" in rules and ("math_fold" in rules or (not output and "math_spans" in rules)):
        segs, found, proj_spans = segments(segs, across_markup, escaped)
        if pos_map is not None:
            proj_spans = [(pos_map[a], pos_map[b]) for a, b in proj_spans]
        found = list(found)
        out: list = []
        last = ""  # the last character written before a segment
        for t, m in segs:
            if tags.MATH_SEG_TAG in m:
                src = found.pop(0)
                t = exponents(src, reading(src, keep_blanks="math_blanks" in rules))
                if last.isdigit() and re.fullmatch(r"\d+/\d+", t):
                    t = " " + t  # `1$\frac{1}{2}$` is the mixed number `1 1/2`, not `11/2` (P22)
                m = (m - {tags.MATH_SEG_TAG}) | {tags.MATH_FOLD_TAG}
            out.append((t, m))
            last = t[-1:] or last
        return out, [], proj_spans
    return segs, [], []


def segments(
    segs: list,
    across_markup: bool = False,
    escaped: frozenset[int] = frozenset(),
) -> tuple[list, list[str], list[tuple[int, int]]]:
    """Replace each math span in `segs` with a `MATH_SEG_TAG` placeholder,
    returning `(segments, sources, spans)`."""
    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs, [], []
    joined: list = []
    parts: list[str] = []
    cur_m = None
    for text, markup in segs:
        if parts and cur_m == markup and tags.SOFT_TAG not in markup:
            parts.append(text)
        else:
            if parts:
                joined.append(("".join(parts), cur_m))
            parts = [text]
            cur_m = markup
    if parts:
        joined.append(("".join(parts), cur_m))
    segs = joined
    real = "".join(t for t, _ in segs)
    line_break, not_dollar = tags.unassigned(real, 2)
    plain = "".join(line_break if tags.SOFT_TAG in m else t for t, m in segs)
    if escaped:
        plain = "".join(not_dollar if x in escaped else c for x, c in enumerate(plain))
    found = spans(plain)
    if across_markup:
        return across(segs, real, [x for x in found if line_break not in plain[x[0] : x[1]]])
    out: list = []
    srcs: list[str] = []
    out_spans: list[tuple[int, int]] = []
    pos = 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        at = lo
        for s0, s1 in found:
            if s0 >= at and s1 <= hi:
                if s0 > at:
                    out.append((real[at:s0], markup))
                out.append((tags.MATH_FILL, markup | {tags.MATH_SEG_TAG}))
                srcs.append(real[s0:s1])
                out_spans.append((s0, s1))
                at = s1
        if at < hi:
            out.append((real[at:hi], markup))
        pos = hi
    return out, srcs, out_spans


def across(segs: list, plain: str, found: list) -> tuple[list, list[str], list[tuple[int, int]]]:
    """Replace math spans that cross inline markup boundaries, returning `(segments, sources, spans)`."""
    bounds, pos = [], 0
    for text, markup in segs:
        bounds.append((pos, pos + len(text), markup))
        pos += len(text)
    out: list = []
    srcs: list[str] = []
    out_spans: list[tuple[int, int]] = []
    ends = [b for _, b, _ in bounds]

    def overlapping(lo: int, hi: int):
        k = bisect.bisect_right(ends, lo)
        while k < len(bounds) and bounds[k][0] < hi:
            yield bounds[k]
            k += 1

    def copy(lo: int, hi: int) -> None:
        for a, b, markup in overlapping(lo, hi):
            x, y = max(a, lo), min(b, hi)
            if x < y:
                out.append((plain[x:y], markup))

    cur = 0
    for s0, s1 in found:
        if s0 < cur:
            continue
        copy(cur, s0)
        common = frozenset.intersection(*[m for _, _, m in overlapping(s0, s1)])
        out.append((tags.MATH_FILL, common | {tags.MATH_SEG_TAG}))
        srcs.append(plain[s0:s1])
        out_spans.append((s0, s1))
        cur = s1
    copy(cur, len(plain))
    return out, srcs, out_spans


def scripts(segs: list) -> tuple[list, list[int] | None]:
    """Rewrite `<sub>`/`<sup>` segments inside math spans to `_x`/`^x`,
    returning `(segments, post_to_pre_offset_map)`."""
    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs, None
    found = spans(plain)
    out: list = []
    pos_map: list[int] = []
    pos = 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        pos = hi
        mark = "_" if "sub" in markup else "^" if "sup" in markup else ""
        if mark == "^" and text.isdigit():
            mark = ""
        if mark and text and any(a <= lo and hi <= b for a, b in found) and plain[lo - 1 : lo] != mark:
            pos_map.append(lo)
            if len(text) > 1:
                pos_map.append(lo)
            pos_map.extend(range(lo, hi))
            if len(text) > 1:
                pos_map.append(hi)
            text = mark + (text if len(text) == 1 else "{" + text + "}")
            markup = markup - {"sub", "sup"}
        else:
            pos_map.extend(range(lo, hi))
        out.append((text, markup))
    pos_map.append(pos)
    return out, pos_map


# ------------------------------------------------------------------------------------------ helpers


def _brackets(plain: str) -> list:
    end = max(plain.rfind("\\)"), plain.rfind("\\]"))
    if end < 0:
        return []
    return [m for m in BRACKET.finditer(plain, 0, end + 2) if "$" not in m[0][2:-2]]


def _display_or_paren(whole: str, body: str, *, inline: bool, keep_blanks: bool = False) -> str | None:
    if "__" in body:
        return None
    if mathspans.LETTERS.fullmatch(body.strip()):
        return body.strip()
    if mathspans.SPACED_DIGITS.fullmatch(body):
        return mathspans.dense(body)
    if mathspans.too_long(body):
        return whole
    if inline and mathspans.prose(body):
        return None
    if not mathspans.has_markup(body):
        return body if body == body.strip() else _padded_plain(body)
    return _read(body, keep_blanks=keep_blanks)


def _padded_plain(body: str) -> str | None:
    return None if "$" in body else body.strip() or None


def _read(body: str, *, keep_blanks: bool = False) -> str:
    inner = body.strip()
    if mathspans.LETTERS.fullmatch(inner):
        return inner
    dense = re.sub(r"\s+", " ", inner) if keep_blanks else mathspans.dense(body)
    if mathspans.SPACED_DIGITS.fullmatch(body):
        return dense
    if not mathspans.has_markup(body):
        return inner
    t = katexread.to_text(dense, keep_blanks=keep_blanks)
    if t is None:
        t = body.replace("∘", "°").replace("\\circ", "°")
    return _LATEX_RESIDUE.sub("", t)


def _unit_chain(src: str) -> str | None:
    body = mathspans.strip_delimiters(src.strip())
    if not _UNIT_SRC.fullmatch(body) or "^" not in body:
        return None
    glyph = exponents(body, body.replace("{", "").replace("}", ""))
    glyph = regex.sub(
        rf"\s*([{regex.escape(UNIT_PRODUCT_SIGNS)}])\s*", r"\1", regex.sub(r"\s+", " ", glyph.strip())
    )
    # the KaTeX read folds `⋅` to `·`: the chain keeps the product sign as the source wrote it
    written = [c for c in body if c in UNIT_PRODUCT_SIGNS]
    if len(written) == sum(c in UNIT_PRODUCT_SIGNS for c in glyph):
        signs = iter(written)
        glyph = "".join(next(signs) if c in UNIT_PRODUCT_SIGNS else c for c in glyph)
    return glyph if _UNIT_CHAIN.fullmatch(glyph) and any(c in _SUPS for c in glyph) else None


def _inline_plain(segs: list, found: list[str]) -> tuple[list, list[str]]:
    if not found:
        return segs, found
    rest = list(found)
    out: list = []
    kept: list[str] = []
    for x, (text, markup) in enumerate(segs):
        if tags.MATH_SEG_TAG in markup:
            src = rest.pop(0)
            read = reading(src).strip()
            if _PLAIN_MATH.fullmatch(read) and not any(c in src for c in "^_{}"):
                before = "".join(t for t, _ in out)
                after = segs[x + 1][0] if x + 1 < len(segs) else ""
                between = before[-1:].isspace() and before.rstrip()[-1:].isdigit() and after[:1].isdigit()
                if len(read) == 1 and between:
                    read += " "  # keep binary operator separate from the second number's sign
                out.append((read, markup - {tags.MATH_SEG_TAG}))
                continue
            if (chain_read := _unit_chain(src)) is not None:
                out.append((chain_read, markup - {tags.MATH_SEG_TAG}))
                continue
            kept.append(src)
        out.append((text, markup))
    return out, kept
