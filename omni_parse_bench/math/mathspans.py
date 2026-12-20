"""Pair dollar-delimited math spans (`$..$`, `$$..$$`) once for both the text and equation paths.

Uses line-level dynamic programming (`find`) to distinguish math delimiters from currency signs and
provides span body classifiers (`dense`, `prose`, `too_long`, `balanced`, `has_markup`).
"""

import functools
from typing import NamedTuple

from omni_parse_bench.math import tex_prepass
from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.caps import MATH_SPAN_LETTERS_MAX, MATH_SPAN_MAX_LEN, MATH_SPAN_MAX_SPACES
from omni_parse_bench.reading.classes import (
    DISPLAY_DOLLARS,
    DOLLAR,
    DOUBLE_UNDERSCORE,
    ESCAPED_DOLLAR,
    KATEX_OPERATOR_NAMES,
    LINE_END,
    MATH_BARE_WORD_RE,
    MATH_COMMAND_SPACE_RE,
    MATH_CONTROL_SPACE_RE,
    MATH_CURRENCY_CODE_RE,
    MATH_CURRENCY_RE,
    MATH_FORMULA_OP_RE,
    MATH_FORMULA_RE,
    MATH_LATEX_MARKUP_RE,
    MATH_NEXT_PRICE_RE,
    MATH_ONE_VALUE_RE,
    MATH_RAW_PERCENT_RE,
    MATH_SPACED_DIGITS_RE,
    MATH_STRONG_MARKUP_RE,
    MATH_TEXT_BLOCK_RE,
    MATH_TEXT_MODE_OPEN_RE,
    TEX_ESCAPE,
    TEX_INLINE_CLOSE_DELIMS,
    TEX_INLINE_DELIMS,
    TEX_OPEN_AFTER_DOLLAR,
    TEX_SPACE,
    WORD_RUN_RE,
    letter_script,
)

from ..reading import views

_INLINE_DELIM_LEN = 2
_DISPLAY_DELIM_LEN = 4
_DISPLAY_RUN = 2


class Span(NamedTuple):
    start: int
    end: int
    body: str
    read: bool
    display: bool


def find(s: str, apart: tuple[tuple[int, int], ...] = ()) -> list[Span]:
    """Dollar-delimited math spans of `s` in order (`$$..$$` displays and single-dollar pairs)."""
    if DOLLAR not in s:
        return []
    return list(_found(s, apart))


def opened_never_closed(line: str, found: list[tuple[int, int]]) -> int:
    """Where a `$` opens math that never closes in `line` (a letter, a command or a bracket right after it,
    and not inside a span of `found`): a claim cut inside a span (`$ax^2 + bx`). -1 when there is none."""
    last = line.rfind(DOLLAR)
    if last < 0 or line[last - 1 : last] == "\\" or any(a <= last < b for a, b in found):
        return -1
    after = line[last + 1 : last + 2]
    return last if ucd.isalpha(after) or after in TEX_OPEN_AFTER_DOLLAR else -1


def delimited(body: str, display: bool) -> str:
    """`body` written as a display (`$$..$$`) or an inline (`$..$`) maths span. A body that is TeX by the
    claim's own word but that the pairing does not read inline as the one span it is (`cbabcb=cbacbc`:
    letters and signs, no command; a `$` inside a `\\text{}` group) is a display, which the pairing takes
    as maths whatever it holds."""
    inline = f"${body}$"
    if not display and [(m.start, m.end) for m in find(inline)] == [(0, len(inline))]:
        return inline
    return f"$${body}$$"


def escape_raw_percent(tex: str) -> str:
    """Escape each unescaped `%` in `tex` as `\\%`."""
    return MATH_RAW_PERCENT_RE.sub(lambda m: m[1] + r"\%", tex)


def strip_delimiters(span: str) -> str:
    """The TeX body inside `$..$`, `$$..$$`, `\\(..\\)`, or `\\[..\\]`, or `span` as is."""
    if (
        span.startswith(DISPLAY_DOLLARS)
        and span.endswith(DISPLAY_DOLLARS)
        and len(span) >= _DISPLAY_DELIM_LEN
    ) or (
        span.startswith(TEX_INLINE_DELIMS)
        and span.endswith(TEX_INLINE_CLOSE_DELIMS)
        and len(span) >= _DISPLAY_DELIM_LEN
    ):
        return span[_INLINE_DELIM_LEN:-_INLINE_DELIM_LEN]
    if span.startswith(DOLLAR) and span.endswith(DOLLAR) and len(span) >= _INLINE_DELIM_LEN:
        return span[1:-1]
    return span


def has_comment(tex: str) -> bool:
    r"""Whether `tex` holds a TeX comment: a `%` that no backslash escapes (`\%` draws a percent sign)."""
    return bool(MATH_RAW_PERCENT_RE.search(tex))


def dense(body: str) -> str:
    """`body` without math-mode spaces that render nothing (preserving text groups and command spaces)."""
    body, held = views.hold(body, MATH_TEXT_BLOCK_RE)
    kept = [(m, m[1]) for m in MATH_COMMAND_SPACE_RE.finditer(body)]
    kept += [(m, TEX_ESCAPE) for m in MATH_CONTROL_SPACE_RE.finditer(body)]
    parts, pos = [], 0
    for m, head in sorted(kept, key=lambda k: k[0].start()):
        parts += ["".join(body[pos : m.start()].split()), head, TEX_SPACE]
        pos = m.end()
    parts.append("".join(body[pos:].split()))
    return views.release("".join(parts), held)


def prose(body: str) -> bool:
    """Whether the text between two dollars is prose: it holds two prose words next to each other with only
    a blank between them (laws.md, a dollar sign opens a maths span only where a closing one leaves maths
    between them), so a sign or a control word between two words breaks the pair. A prose word is as in a
    display span: two or more letters naming no maths operator, outside braces."""
    text = _unbrace(body)
    words = [m for m in MATH_BARE_WORD_RE.finditer(text) if m[0] not in KATEX_OPERATOR_NAMES]
    for a, b in zip(words, words[1:], strict=False):
        gap = text[a.end() : b.start()]
        if gap and all(ucd.isspace(c) for c in gap):
            return True
    return False


def has_bare_word(body: str) -> bool:
    """Whether `body` holds a prose word outside its braces: a run of two or more letters of any case that
    names no maths operator and is not glued to a letter, digit, `_` or backslash before it (laws.md, a
    display math span)."""
    return any(m[0] not in KATEX_OPERATOR_NAMES for m in MATH_BARE_WORD_RE.finditer(_unbrace(body)))


def too_long(body: str) -> bool:
    """Whether `body`'s math-mode portion exceeds `MATH_SPAN_MAX_SPACES` rendered blanks or
    `MATH_SPAN_MAX_LEN` chars."""
    body = _without_text(body)
    return dense(body).count(" ") > MATH_SPAN_MAX_SPACES or len(body) > MATH_SPAN_MAX_LEN


def balanced(body: str) -> bool:
    """Whether unescaped `{` and `}` braces in `body` balance."""
    if "{" not in body and "}" not in body:
        return True
    depth, i, n = 0, 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\" and i + 1 < n:
            i += 2
            continue
        if c == "{":
            i, rem = tex_prepass.scan_braced(body, i + 1)
            if rem != 0:
                return False
            continue
        if c == "}":
            return False
        i += 1
    return depth == 0


def has_markup(body: str) -> bool:
    """Whether `body` contains a LaTeX command, brace, or non-trailing script operator."""
    return MATH_LATEX_MARKUP_RE.search(body) is not None


# ------------------------------------------------------------------------------------------ pairing DP


class _Token(NamedTuple):
    pos: int
    run: int  # 1: `$`, 2: `$$`

    @property
    def closer(self) -> int:
        return self.pos

    @property
    def opener(self) -> int:
        return self.pos + self.run - 1


@functools.lru_cache(maxsize=16384)
def _found(s: str, apart: tuple[tuple[int, int], ...]) -> tuple[Span, ...]:
    return tuple(_pair(s, apart))


def _tokens(s: str, start: int, end: int) -> list[_Token]:
    out, i = [], start
    while (i := s.find(DOLLAR, i, end)) != -1:
        j = i
        while j < end and s[j] == DOLLAR:
            j += 1
        backslashes = 0
        while i - 1 - backslashes >= start and s[i - 1 - backslashes] == "\\":
            backslashes += 1
        # (a backslash makes the first dollar of its run a literal one: `\$$`)
        k = i + (backslashes % _DISPLAY_RUN)
        if (j - k) % _DISPLAY_RUN:
            out.append(_Token(k, 1))
            k += 1
        out += [_Token(k + _DISPLAY_RUN * m, _DISPLAY_RUN) for m in range((j - k) // _DISPLAY_RUN)]
        i = j
    return out


def _pair(s: str, apart: tuple[tuple[int, int], ...] = ()) -> list[Span]:
    toks = _tokens(s, 0, len(s))
    n = len(toks)
    if n < _INLINE_DELIM_LEN:
        return []
    g = [[0.0, 0.0] for _ in range(n + _DISPLAY_RUN)]
    how: dict[tuple[int, int], str] = {}
    for i in range(n - 1, -1, -1):
        t = toks[i]
        for u in (0, 1):
            if t.run == 1:
                strays = 0.0 if u else _stray(s, t.pos)
            else:
                strays = (0.0 if u else _stray(s, t.closer)) + _stray(s, t.opener)
            # Stray listed first so ties leave earlier dollars as strays (currency before math).
            options = [(g[i + 1][0] - strays, "stray")]
            body = s[t.opener + 1 : toks[i + 1].closer] if i + 1 < n else ""
            if (
                i + 1 < n
                and (t.run == _DISPLAY_RUN or u == 0)
                and not LINE_END.search(body)
                and not (apart and _crosses(t.opener, toks[i + 1].closer + 1, apart))
            ):
                unused = _stray(s, t.closer) if (t.run == _DISPLAY_RUN and u == 0) else 0.0
                score, _ = _score(body, s, toks[i + 1].closer)
                options.append((score + g[i + 1][1] - unused, "inline"))
            if (
                u == 0
                and t.run == _DISPLAY_RUN
                and (j := _partner(toks, i)) is not None
                and not (apart and _crosses(t.pos, toks[j].pos + _DISPLAY_RUN, apart))
            ):
                nested = _nested_value(toks, i, j, s)
                options.append(
                    (_display_value(s[t.pos + _DISPLAY_RUN : toks[j].pos]) + nested + g[j + 1][0], "display")
                )
            value, name = options[0]
            for v, nm in options[1:]:
                if v > value:
                    value, name = v, nm
            g[i][u], how[(i, u)] = value, name
    out, i, u = [], 0, 0
    while i < n:
        t = toks[i]
        name = how[(i, u)]
        if t.run == 1 and u == 1:
            i, u = i + 1, 0
            continue
        if name == "inline":
            a, b = t.opener, toks[i + 1].closer
            math, read = _math(s[a + 1 : b], s, b)
            if math:
                out.append(Span(a, b + 1, s[a + 1 : b], read, False))
            i, u = i + 1, 1
        elif name == "display":
            j = _partner(toks, i)
            close = toks[j].pos
            if j - 1 > i and toks[j - 1].run == 1 and toks[j - 1].pos + 1 == close:
                close = toks[j - 1].pos  # `$$x$$$5`: trailing `$` starts the price, not the display
            body = s[t.pos + _DISPLAY_RUN : close]
            if _display_value(body) > 0:
                out.append(Span(t.pos, close + _DISPLAY_RUN, body, True, True))
            i, u = j + 1, 0
        else:
            i, u = i + 1, 0
    return out


def _score(body: str, s: str, closer: int) -> tuple[float, bool]:
    inner = body.strip()
    if not inner or body.count(DOLLAR) > body.count(ESCAPED_DOLLAR) or DOUBLE_UNDERSCORE in body:
        return -3.0, False
    markup = has_markup(body)
    if markup and not balanced(body):
        return 1.0, True
    if (
        ucd.isdecimal(s[closer + 1 : closer + 2])
        and (
            (
                MATH_CURRENCY_CODE_RE.search(body)
                and not (
                    WORD_RUN_RE.fullmatch(inner)
                    and len(inner) <= MATH_SPAN_LETTERS_MAX
                    and not _glued_before(s, closer - len(body) - 1)
                )
            )
            or (
                ucd.isdecimal(body[:1])
                # a bare number hugged by both dollars is math, as a bare letter is (`$7$7`)
                and not ucd.isdecimal(body)
                and (ucd.isspace(body[-1:]) or not MATH_STRONG_MARKUP_RE.search(body))
            )
        )
    ):
        return -3.0, False
    hugs = body == inner
    if WORD_RUN_RE.fullmatch(inner) and len(inner) <= MATH_SPAN_LETTERS_MAX:
        if hugs:
            return 3.0, True
        if len(inner) == 1 or not ucd.islower(inner) or any(letter_script(c) == "GREEK" for c in inner):
            return 2.0, True
        return -1.0, False
    if MATH_SPACED_DIGITS_RE.fullmatch(body):
        return 3.0, True
    if not hugs and ucd.isalpha(inner) and ucd.isupper(inner):
        return 2.0, True
    if not hugs and MATH_ONE_VALUE_RE.fullmatch(inner) and not MATH_NEXT_PRICE_RE.match(s, closer + 1):
        return 2.0, True
    if prose(body):
        return -3.0, False
    if markup:
        return (1.0, False) if too_long(body) else (4.0, True)
    if too_long(body):
        return -3.0, False
    if hugs:
        return 2.0, True
    if MATH_FORMULA_RE.fullmatch(inner) and not _stray_currency(inner):
        return 1.0, True
    return -1.0, False


def _math(body: str, s: str, closer: int) -> tuple[bool, bool]:
    v, read = _score(body, s, closer)
    return v > 0, read


def _stray(s: str, d: int) -> float:
    return 0.5 if MATH_CURRENCY_RE.match(s, d + 1) else 2.0


def _display_value(body: str) -> float:
    return -3.0 if not body.strip() or DOUBLE_UNDERSCORE in body else 5.0


def _partner(toks: list[_Token], i: int) -> int | None:
    j = i + 1
    while j < len(toks) and toks[j].run == 1:
        j += 1
    return j if j < len(toks) else None


def _nested_value(toks: list[_Token], i: int, j: int, s: str) -> float:
    inner = toks[i + 1 : j]
    start, end = toks[i].pos + 2, toks[j].pos
    text_spans: list[tuple[int, int]] = []
    pos = start
    while m := MATH_TEXT_MODE_OPEN_RE.search(s, pos, end):
        close, depth = tex_prepass.scan_braced(s, m.end())
        close = min(close, end)
        text_spans.append((m.end(), close if depth == 0 else end))
        pos = close
    total = 0.0
    g = 0
    for a, b in zip(inner[::2], inner[1::2], strict=False):
        while g < len(text_spans) and text_spans[g][1] <= a.pos:
            g += 1
        in_text = g < len(text_spans) and text_spans[g][0] <= a.pos
        body = s[a.opener + 1 : b.closer]
        if LINE_END.search(body) or not in_text:
            continue
        score, _ = _score(body, s, b.closer)
        total += max(0.0, score)
    return total


def _crosses(a: int, b: int, apart: tuple[tuple[int, int], ...]) -> bool:
    return any(a < y and x < b and not (x <= a and b <= y) for x, y in apart)


def _glued_before(s: str, opener: int) -> bool:
    return opener > 0 and ucd.isalnum(s[opener - 1])


def _stray_currency(inner: str) -> bool:
    return MATH_FORMULA_OP_RE.search(inner) is None


def _unbrace(body: str) -> str:
    if "{" not in body:
        return body
    out: list[str] = []
    i, n = 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\" and i + 1 < n:
            out.append(body[i : i + 2])
            i += 2
        elif c == "{":
            end, rem = tex_prepass.scan_braced(body, i + 1)
            if rem == 0:
                out.append(" ")
                i = end
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _iter_text_groups(body: str):
    i = 0
    while m := MATH_TEXT_MODE_OPEN_RE.search(body, i):
        j, depth = tex_prepass.scan_braced(body, m.end())
        if depth:
            break
        yield m.end(), j
        i = j


def _without_text(body: str) -> str:
    out, i = [], 0
    for open_end, close_end in _iter_text_groups(body):
        out.append(body[i:open_end])
        out.append("}")
        i = close_end
    return "".join(out) + body[i:]
