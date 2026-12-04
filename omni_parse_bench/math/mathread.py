"""Math spans read several ways, behind one pairing primitive: where a line's spans are, and each reading of
them the reader and the chain's cells ask for.

Each projection is explicit and none converts into another:

* `spans` -- delimiter pairing (`$..$`, `$$..$$`, `\\(..\\)`, `\\[..\\]`) over a flat line: [(start, end)] in
  source coordinates (the bracket pairs that hold no dollar, then `mathspans.find` apart from them).
* `segments` / `across` -- the source-mapped projection: a line's (text, markup) segments with each span one
  placeholder segment (tagged `_MATH_SEG`) and the span sources in order.
* `scripts` -- the output direction: `<sub>`/`<sup>` inside a span become `_x` / `^x`.
* `reading` -- the gold fold: the span's text as the released text view writes it (`normalize._math_to_text`).
* `exponents` -- the add-only output reading: a `^`/`_` group keeps the glyph script the page would write.
* `escaped_plain` -- an escaped currency or percent sign inside a span reads as the plain
  character.

And the line-level entry points the reader calls before its scan: `unescape_dollars` and `unescape` (an
escaped `$` is text, not a delimiter), `project_math` (the span projection the rules and direction pick) and
`project` (`unescape` then `project_math`).

The tags and the scan-alphabet helper live in `reader`; they are imported where used (a function-level
import, as the reader imports `mathspans`), so `reader` and `chain` may import this module at the top.
"""
from __future__ import annotations

import re

import regex

from . import quantity

BRACKET = re.compile(r"\\\((?P<a>.+?)\\\)|\\\[(?P<b>.+?)\\\]", re.S)
ESCAPE = re.compile(r"\\([$%#&_])")


def _brackets(plain: str) -> list:
    return [m for m in BRACKET.finditer(plain) if "$" not in m[0][2:-2]]


def spans(plain: str) -> list[tuple[int, int]]:
    """Every math span of `plain` as sorted, distinct (start, end) pairs."""
    from . import mathspans

    brackets = _brackets(plain)
    apart = tuple((m.start(), m.end()) for m in brackets)
    return sorted(
        {(m.start(), m.end()) for m in brackets}
        | {(x.start, x.end) for x in mathspans.find(plain, apart=apart)}
    )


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


# stands for a blank inside a math group while the span is read; it never reaches a token
_GROUP_BLANK = "\uf8ff"


def _group_blanks(src: str) -> str:
    """`src` with each blank run between two words inside a brace group written as `_GROUP_BLANK` (a blank
    after a command name is that command's end, never one)."""
    out, depth, i, n = [], 0, 0, len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            j = i + 2 if i + 1 < n and not src[i + 1].isalpha() else i + 1
            while j < n and j > i + 1 and src[j].isalpha():
                j += 1
            out.append(src[i:j])
            i = j
            continue
        depth += (c == "{") - (c == "}" and depth > 0)
        if c.isspace() and depth and out and out[-1][-1:].strip() and out[-1][-1:] not in "{\\":
            j = i
            while j < n and src[j].isspace():
                j += 1
            if (
                j < n and src[j] not in "{}\\^_"
                and not (out[-1][0] == "\\" and out[-1][-1:].isalpha() and len(out[-1]) > 1)
            ):
                out.append(_GROUP_BLANK)
                i = j
                continue
        out.append(c)
        i += 1
    return "".join(out)


def reading(src: str, group_blanks: bool = False, keep_blanks: bool = False) -> str:
    """Port of `reader._math_reading`: the gold fold of one span. `group_blanks`: a blank inside
    a brace group is an ordinary blank the reading keeps (`\\underline{Global Agricultural}`)."""
    from ..reading import normalize

    token = normalize.KEEP_BLANKS.set(keep_blanks)
    try:
        read = normalize._math_to_text(src)
        if group_blanks and read != src and (marked := _group_blanks(src)) != src:
            with_blanks = normalize._math_to_text(marked)
            if with_blanks.replace(_GROUP_BLANK, "") == read:
                read = with_blanks.replace(_GROUP_BLANK, " ")
    except Exception:
        return src
    finally:
        normalize.KEEP_BLANKS.reset(token)
    return read if read and read != src else src


def segments(segs: list, across_markup: bool = False, escaped: frozenset[int] = frozenset()) -> tuple[
    list, list[str],
]:
    """Port of `reader._math_segments`."""
    from ..reading.reader import builder

    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs, []
    joined: list = []
    for text, markup in segs:
        if joined and joined[-1][1] == markup and builder._SOFT not in markup:
            joined[-1] = (joined[-1][0] + text, markup)
        else:
            joined.append((text, markup))
    segs = joined
    real = "".join(t for t, _ in segs)
    line_break, not_dollar = builder._unassigned(real, 2)
    plain = "".join(line_break if builder._SOFT in m else t for t, m in segs)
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
                out.append((builder._MATH_FILL, markup | {builder._MATH_SEG}))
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
    from ..reading.reader import builder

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
        out.append((builder._MATH_FILL, common | {builder._MATH_SEG}))
        srcs.append(plain[s0:s1])
        cur = s1
    copy(cur, len(plain))
    return out, srcs


# (a charge, digits then a sign in a brace group, is a raised run too: `^{2-}` is `²⁻`)
_TEX_INDEX = regex.compile(r"([\^_])(?:\{(-?\d{1,3}|\d{1,2}[+-])\}|(\d))")
# a brace group written twice around an index after a letter (`h^{{-1}}`) is the one group
_DOUBLE_GROUP = regex.compile(r"(?<=\p{L})([\^_])\{\s*\{\s*(-?\d{1,3}|\d{1,2}[+-])\s*\}\s*\}")
# a span that is only a letter with its exponent is read as the script glyph with a spaced or doubled brace
# group (`$\mathrm { m } ^ { 2 }$`)
_TEX_INDEX_SPACED = regex.compile(r"([\^_])(?:\s*\{\s*\{?\s*(-?\d{1,2})\s*\}?\s*\}|(\d))")
_ONLY_EXPONENT = regex.compile(
    r"(?:\$|\\\()\s*\\(?:mathrm|text|rm)\s*\{\s*\p{L}{1,3}\s*\}\s*\^\s*\{\s*\{?\s*\d{1,2}\s*\}?\s*\}"
    r"\s*(?:\$|\\\))"
)
# a letter with a signed unbraced exponent (`x^-2`): the sign is the exponent's (a plain `-` elsewhere)
_SIGNED_LETTER = regex.compile(r"\s*(?:\$|\\\()?\s*\p{L}\s*\^\s*-\s*\d{1,2}\s*(?:\$|\\\))?\s*")
_SUP_TABLE = str.maketrans("-+0123456789", "⁻⁺" + quantity.SUP_DIGITS)
_SUB_TABLE = str.maketrans("-+0123456789", "₋₊₀₁₂₃₄₅₆₇₈₉")


# a span that is only a raised digit on an empty base (`${}^2$`, `${ }^{2}$`): the exponent alone
_EMPTY_BASE = regex.compile(r"^\s*\{\s*\}\s*(\^\s*(?:\{\s*-?\d{1,2}\s*\}|\d))\s*$")


_CE = regex.compile(r"\\ce\{([^{}]*)\}")


def _ce_scripts(m: regex.Match) -> str:
    """The mhchem source written with the scripts it renders: the count after an element or a bracket is a
    subscript, a charge (`^2-`) a braced superscript, and the `.` before a hydrate's coefficient its dot."""
    count = lambda k: "_" + (k[1] if len(k[1]) == 1 else "{" + k[1] + "}")  # noqa: E731
    body = regex.sub(r"(?<=[A-Za-z)\]])(\d+)", count, m[1])
    body = regex.sub(r"\^(\d{1,2}[+-])", r"^{\1}", body)
    body = regex.sub(r"(?<=[A-Za-z0-9)\]}])\.(?=\d)", r"\\cdot ", body)
    return "\\ce{" + body + "}"


def exponents(tex: str, read: str) -> str:
    """Port of `chain._math_exponents`."""
    if "\\ce{" in tex:
        tex = _CE.sub(_ce_scripts, tex)
    if "^" not in tex and "_" not in tex:
        return read
    from ..reading import normalize

    tex = _EMPTY_BASE.sub(r"\1", tex)
    tex = _DOUBLE_GROUP.sub(r"\1{\2}", tex)  # `h^{{-1}}` is `h^{-1}`: the one group written twice
    index = _TEX_INDEX_SPACED if _ONLY_EXPONENT.fullmatch(tex.strip()) else _TEX_INDEX
    if _SIGNED_LETTER.fullmatch(tex.strip()):
        tex = regex.sub(r"\^\s*-\s*(\d)", r"^{-\1}", tex)
    tex = regex.sub(r"\s+(?=[\^_])", "", tex)
    swapped = index.sub(
        lambda m: (m[2] or m[3]).translate(_SUP_TABLE if m[1] == "^" else _SUB_TABLE), tex,
    )
    try:
        out = normalize._math_to_text(swapped)
        if out == swapped:
            # C9 (math close): a span whose only markup was the scripts is no math once they are glyphs
            # (`R_{1}=237` -> `R₁=237`): the text view leaves it, `$` and all, and the closing `$` sticks to
            # the number before it. The glyph in a brace group keeps the span math.
            braced = index.sub(
                lambda m: "{" + (m[2] or m[3]).translate(_SUP_TABLE if m[1] == "^" else _SUB_TABLE) + "}",
                tex,
            )
            if (again := normalize._math_to_text(braced)) != braced:
                out = again
    except Exception:
        return read
    return out or read


def unescape_dollars(segs: list) -> tuple[list, frozenset[int]]:
    """An escaped dollar reads as `$` and is never a math delimiter: the segments with each `\\$` as
    `$`, and where each one is (offsets in the unescaped line). Port of the first block of `Reader._tokenize`;
    the caller applies it only under `quantity_spec`."""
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
    """`unescape_dollars` where the rules read it (`quantity_spec` and a `\\$` in the line), else the line as
    it is."""
    if "quantity_spec" in rules and any("\\$" in t for t, _ in segs):
        return unescape_dollars(segs)
    return segs, frozenset()


def project_math(
    segs: list, escaped: frozenset[int], rules: frozenset[str], output: bool, baseline: bool = False,
) -> tuple[list, list[str]]:
    """The math projection of a line (after `unescape`), as `Reader._tokenize` takes it before the scan:
    (segments, the span sources the scan reads as `Math` tokens). Three explicit projections, chosen by the
    rules and direction:

    * output with `math_spans`, or a gold without `quantity_spec`: spans become `_MATH_SEG` placeholders
      (sources kept);
    * `quantity_spec` and (`math_fold`, or a gold with `math_spans`): each span is its gold fold with the
      add-only exponent reading, tagged `_MATH_FOLD` (the span sources are consumed);
    * otherwise the segments are unchanged.

    `baseline`: the line is wholly inside `<sup>` or `<sub>`, which reads as baseline text: no
    math span of it is an exponent. The rule reads stay with the caller, who passes `rules`."""
    from ..reading.reader import builder

    raised = any("sub" in m or "sup" in m for _, m in segs)
    if output and "quantity_spec" in rules and raised and not baseline:
        segs = scripts(segs)
    across_markup = "math_across_markup" in rules
    if "math_spans" in rules and (output or "quantity_spec" not in rules):
        placed, found = segments(segs, across_markup, escaped)
        return _inline_plain(placed, found) if "quantity_spec" in rules else (placed, found)
    if "quantity_spec" in rules and ("math_fold" in rules or (not output and "math_spans" in rules)):
        segs, found = segments(segs, across_markup, escaped)
        found = list(found)
        return [
            (
                exponents(src := found.pop(0), reading(src, keep_blanks="math_blanks" in rules)),
                (m - {builder._MATH_SEG}) | {builder._MATH_FOLD},
            )
            if builder._MATH_SEG in m else (t, m)
            for t, m in segs
        ], []
    return segs, []


# a span that holds operators and numbers only (`$\pm$`, `$\ge0.30$`): its glyphs are what the same
# characters written inline are, whatever blank stands around the delimiters
_PLAIN_MATH = regex.compile(r"[\d.,\s]*[±∓×÷≤≥≠≈<>=+\u2212-][\d.,\s±∓×÷≤≥≠≈<>=+\u2212-]*")


# a span that is a chain of units with exponents (`$\mathrm{kg}\cdot\mathrm{m}^{-3}$`): its glyph reading is
# the chain a gold writes (`kg·m⁻³`), so the same unit rules meet it as the plain text
_SUPS = "⁻" + quantity.SUP_DIGITS
_UNIT_FACTOR = rf"\p{{L}}{{1,3}}[{_SUPS}]*"
_UNIT_CHAIN = regex.compile(rf"{_UNIT_FACTOR}(?:[ ·/]{_UNIT_FACTOR})+")
_UNIT_SRC = regex.compile(r"[\p{L}\d\s\\{}^_\-\u2212·/]*")


def _unit_chain(src: str) -> str | None:
    """The glyph reading of a span that is only a chain of units and their exponents, else None."""
    src = regex.sub(r"^\s*(?:\$|\\\()|(?:\$|\\\))\s*$", "", src)
    if not _UNIT_SRC.fullmatch(src) or "^" not in src:
        return None
    body = regex.sub(r"\\(?:cdot|mathrm|text|rm)\b\s*", lambda m: "·" if "cdot" in m[0] else "", src)
    body = regex.sub(r"\{\s*((?:\p{L}\s*){1,3})\}", lambda m: regex.sub(r"\s+", "", m[1]), body)
    body = regex.sub(r"([\^_])\s*\{\s*(-?)\s*(\d{1,2})\s*\}", r"\1{\2\3}", body)
    glyph = exponents(body, body.replace("{", "").replace("}", ""))
    glyph = regex.sub(r"\s*([·/])\s*", r"\1", regex.sub(r"\s+", " ", glyph.strip()))
    return glyph if _UNIT_CHAIN.fullmatch(glyph) and any(c in _SUPS for c in glyph) else None


def _inline_plain(segs: list, found: list[str]) -> tuple[list, list[str]]:
    """The segments of a line with each span of only operators and numbers read as the text it renders, as
    written inline: the same sign, spacing and unit rules meet it (`1.46$\\pm$0.28` is `1.46±0.28`)."""
    from ..reading.reader import builder

    if not found:
        return segs, found
    rest = list(found)
    out: list = []
    kept: list[str] = []
    for x, (text, markup) in enumerate(segs):
        if builder._MATH_SEG in markup:
            src = rest.pop(0)
            read = reading(src).strip()
            if _PLAIN_MATH.fullmatch(read) and not any(c in src for c in "^_{}"):
                before = "".join(t for t, _ in out)
                after = segs[x + 1][0] if x + 1 < len(segs) else ""
                between = before[-1:].isspace() and before.rstrip()[-1:].isdigit() and after[:1].isdigit()
                if len(read) == 1 and between:
                    read += " "  # between two numbers it is the binary operator, no sign of the second
                out.append((read, markup - {builder._MATH_SEG}))
                continue
            if (chain_read := _unit_chain(src)) is not None:
                out.append((chain_read, markup - {builder._MATH_SEG}))
                continue
            kept.append(src)
        out.append((text, markup))
    return out, kept


def project(segs: list, rules: frozenset[str], output: bool) -> tuple[list, list[str]]:
    """`unescape` then `project_math`: the whole math prologue of a line."""
    segs, escaped = unescape(segs, rules)
    return project_math(segs, escaped, rules, output)
