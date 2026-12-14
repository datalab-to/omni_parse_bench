"""Pair dollar-delimited math spans (`$..$`, `$$..$$`) once for both the text and equation paths.

Uses line-level dynamic programming (`find`) to distinguish math delimiters from currency signs and
provides span body classifiers (`dense`, `prose`, `too_long`, `balanced`, `has_markup`, `text_groups`).
"""

import functools
import re
from typing import NamedTuple

import regex

from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    FORMULA_CORE_OPERATORS,
    GROUP_MARKS,
    MULTIPLY_DIVIDE,
    PER_MILLE,
    PERCENT_SIGNS,
    PLAIN_MATH_OPS,
    PLUS_SIGNS,
    RANGE_DASHES,
    letter_script,
)

from ..reading import views

LETTERS = re.compile(r"[^\W\d_]{1,3}")
MAX_LEN, MAX_SPACES = 120, 4
SPACED_DIGITS = re.compile(rf"\d[\d{re.escape(GROUP_MARKS)}]*(?:\s+[\d{re.escape(GROUP_MARKS)}]+)+")

_LATEX_MARKUP = re.compile(r"[\\{}]|[_^](?=\s*\S)")
_PROSE_WORDS = 3
_PROSE_WORD = regex.compile(r"(?<![\\\w&])(?![\p{Lu}]+\b)[^\W\d_]{3,}")
_BRACED = re.compile(r"\{[^{}]*\}")
_MATH_TEXT = re.compile(
    r"\\(?:text\w*|mbox|operatorname)\s*\{(?:[^{}]|\{[^{}]*\})*\}(?:(?=\s*\\cdot(?![A-Za-z]))|\s*)"
)
_COMMAND_SPACE = re.compile(r"(\\[A-Za-z]+)\s+")
_CONTROL_SPACE = re.compile(r"(?<!\\)\\\s+")
_PADDED_OPEN = re.compile(r"(?<![\\$])\$(?=\s)")
_CURRENCY = re.compile(r"\s?(?:\d|\.\d)")
_CURRENCY_CODE = re.compile(r"(?:^|\s)[A-Z]{1,3}$")
_LINE_END = re.compile(r"[\n\u2029]")
_OPERAND = rf"[\w{re.escape(GROUP_MARKS)}%()\[\]]+"
_FORMULA = re.compile(rf"{_OPERAND}(?:\s*[{re.escape(PLAIN_MATH_OPS + '/')}]\s*{_OPERAND})+")
_FORMULA_OPERATOR = re.compile(
    rf"[{re.escape(FORMULA_CORE_OPERATORS)}]|\d\s*[{re.escape(PLUS_SIGNS + MULTIPLY_DIVIDE)}]\s*\d"
)
_GROUP_RE = re.escape(GROUP_MARKS)
_NUMBER = (
    rf"[{re.escape(ARITHMETIC_SIGNS + RANGE_DASHES)}]?"
    rf"(?:\d{{1,3}}(?:[ {_GROUP_RE}]\d{{3}})+(?:[{_GROUP_RE}]\d+)?"
    rf"|\d+(?:[{_GROUP_RE}]\d+)?|[{_GROUP_RE}]\d+)"
)
_ONE_VALUE = re.compile(
    rf"{_NUMBER}(?:\s*(?:[{re.escape(PERCENT_SIGNS + PER_MILLE)}]"
    rf"|\u00b0(?:\s?[^\W\d_])?|[^\W\d_]{{1,4}}(?:/[^\W\d_]{{1,4}})?))?"
)
_NEXT_PRICE = re.compile(rf"\s*[{_GROUP_RE}]?\d")
_TEXT_MODE = re.compile(r"\\(?:text|textbf|textit|textrm|textsf|texttt|textnormal|mbox|hbox)\s*\{")
_TEXT_MODE_EMPTY = re.compile(_TEXT_MODE.pattern + r"\}")


class Span(NamedTuple):
    start: int
    end: int
    body: str
    read: bool
    display: bool


def find(s: str, pads: bool | None = None, apart: tuple[tuple[int, int], ...] = ()) -> list[Span]:
    """Dollar-delimited math spans of `s` in order (`$$..$$` displays and single-dollar pairs)."""
    if "$" not in s:
        return []
    return list(_found(s, pads, apart))


def pads_math(s: str) -> bool:
    """Whether `s` contains a padded inline math span around a command or script (`$ x_1 $`)."""
    for m in _PADDED_OPEN.finditer(s):
        end = s.find("$", m.end())
        if end < 0:
            return False
        body = s[m.end() : end]
        if (
            len(body) > 2
            and body[-1].isspace()
            and "\n" not in body
            and s[end + 1 : end + 2] != "$"
            and re.search(r"[\\^_]", body[1:-1])
        ):
            return True
    return False


def strip_delimiters(span: str) -> str:
    """The TeX body inside `$..$`, `$$..$$`, `\\(..\\)`, or `\\[..\\]`, or `span` as is."""
    if (span.startswith("$$") and span.endswith("$$") and len(span) >= 4) or (
        span.startswith(("\\(", "\\[")) and span.endswith(("\\)", "\\]")) and len(span) >= 4
    ):
        return span[2:-2]
    if span.startswith("$") and span.endswith("$") and len(span) >= 2:
        return span[1:-1]
    return span


def dense(body: str) -> str:
    """`body` without math-mode spaces that render nothing (preserving text groups and command spaces)."""
    body, held = views.hold(body, _MATH_TEXT)
    body = _COMMAND_SPACE.sub(lambda m: m[1] + "\0", _CONTROL_SPACE.sub("\0", body))
    return views.release(re.sub(r"\s+", "", body).replace("\0", " "), held)


def prose(body: str) -> bool:
    """Whether `body` holds at least `_PROSE_WORDS` bare non-acronym words outside its braces."""
    return len(_PROSE_WORD.findall(_unbrace(body))) >= _PROSE_WORDS


def has_bare_word(body: str) -> bool:
    """Whether `body` holds any bare 3+ letter word outside its braces (including all-caps)."""
    return bool(re.search(r"(?<![\\\w])[^\W\d_]{3,}", _unbrace(body)))


def text_groups(body: str) -> list[str]:
    """Content of each balanced text-mode `{...}` group in `body`, in order."""
    return [body[a : b - 1] for a, b in _iter_text_groups(body)]


def has_math_beside_text(body: str) -> bool:
    """Whether `body` holds both text-mode groups and non-script math tokens beside them."""
    rest = _TEXT_MODE_EMPTY.sub("", _without_text(body))
    rest = re.sub(r"[\^_](?:\{[^{}]*\}|\S)", "", rest)
    return bool(text_groups(body)) and bool(rest.strip(" \t\n{}$"))


def too_long(body: str) -> bool:
    """Whether `body`'s math-mode portion exceeds `MAX_SPACES` rendered blanks or `MAX_LEN` chars."""
    body = _without_text(body)
    return dense(body).count(" ") > MAX_SPACES or len(body) > MAX_LEN


def balanced(body: str) -> bool:
    """Whether unescaped `{` and `}` braces in `body` balance."""
    depth = 0
    for c in re.sub(r"\\[{}]", "", body):
        depth += (c == "{") - (c == "}")
        if depth < 0:
            return False
    return depth == 0


def has_markup(body: str) -> bool:
    """Whether `body` contains a LaTeX command, brace, or non-trailing script operator."""
    return bool(_LATEX_MARKUP.search(body))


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
def _found(s: str, pads: bool | None, apart: tuple[tuple[int, int], ...]) -> tuple[Span, ...]:
    return tuple(_pair(s, pads_math(s) if pads is None else pads, apart))


def _tokens(s: str, start: int, end: int) -> list[_Token]:
    out, i = [], start
    while (i := s.find("$", i, end)) != -1:
        j = i
        while j < end and s[j] == "$":
            j += 1
        backslashes = 0
        while i - 1 - backslashes >= start and s[i - 1 - backslashes] == "\\":
            backslashes += 1
        if backslashes % 2 == 0:
            k = i
            if (j - i) % 2:
                out.append(_Token(k, 1))
                k += 1
            out += [_Token(k + 2 * m, 2) for m in range((j - k) // 2)]
        i = j
    return out


def _pair(s: str, pads: bool, apart: tuple[tuple[int, int], ...] = ()) -> list[Span]:
    toks = _tokens(s, 0, len(s))
    n = len(toks)
    if n < 2:
        return []
    g = [[0.0, 0.0] for _ in range(n + 2)]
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
                and (t.run == 2 or u == 0)
                and not _LINE_END.search(body)
                and not (apart and _crosses(t.opener, toks[i + 1].closer + 1, apart))
            ):
                unused = _stray(s, t.closer) if (t.run == 2 and u == 0) else 0.0
                score = _score(body, s, toks[i + 1].closer, pads)[0]
                options.append((score + g[i + 1][1] - unused, "inline"))
            if (
                u == 0
                and t.run == 2
                and (j := _partner(toks, i)) is not None
                and not (apart and _crosses(t.pos, toks[j].pos + 2, apart))
            ):
                nested = _nested_value(toks, i, j, s, pads)
                options.append((_display_value(s[t.pos + 2 : toks[j].pos]) + nested + g[j + 1][0], "display"))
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
            math, read = _math(s[a + 1 : b], s, b, pads)
            if math:
                out.append(Span(a, b + 1, s[a + 1 : b], read, False))
            i, u = i + 1, 1
        elif name == "display":
            j = _partner(toks, i)
            close = toks[j].pos
            if j - 1 > i and toks[j - 1].run == 1 and toks[j - 1].pos + 1 == close:
                close = toks[j - 1].pos  # `$$x$$$5`: trailing `$` starts the price, not the display
            body = s[t.pos + 2 : close]
            if _display_value(body) > 0:
                out.append(Span(t.pos, close + 2, body, True, True))
            i, u = j + 1, 0
        else:
            i, u = i + 1, 0
    return out


def _score(body: str, s: str, closer: int, pads: bool) -> tuple[float, bool]:
    inner = body.strip()
    if not inner or "$" in body.replace("\\$", "") or "__" in body:
        return -3.0, False
    markup = has_markup(body)
    if markup and not balanced(body):
        return 1.0, True
    if s[closer + 1 : closer + 2].isdecimal() and (
        (
            _CURRENCY_CODE.search(body)
            and not (LETTERS.fullmatch(inner) and not _glued_before(s, closer - len(body) - 1))
        )
        or (body[:1].isdecimal() and (body[-1:].isspace() or not _strong_markup(body)))
    ):
        return -3.0, False
    hugs = body == inner
    if LETTERS.fullmatch(inner):
        if hugs:
            return 3.0, True
        if len(inner) == 1 or not inner.islower() or any(letter_script(c) == "GREEK" for c in inner):
            return 2.0, True
        return (1.0, True) if pads else (-1.0, False)
    if SPACED_DIGITS.fullmatch(body):
        return 3.0, True
    if not hugs and inner.isalpha() and inner.isupper():
        return 2.0, True
    if not hugs and _ONE_VALUE.fullmatch(inner) and not _NEXT_PRICE.match(s, closer + 1):
        return 2.0, True
    if prose(body):
        return -3.0, False
    if markup:
        return (1.0, False) if too_long(body) else (4.0, True)
    if too_long(body):
        return -3.0, False
    if hugs:
        return 2.0, True
    if _FORMULA.fullmatch(inner) and not _stray_currency(inner):
        return 1.0, True
    return (1.0 if pads else -1.0), pads


def _math(body: str, s: str, closer: int, pads: bool) -> tuple[bool, bool]:
    v, read = _score(body, s, closer, pads)
    return v > 0, read


def _stray(s: str, d: int) -> float:
    return 0.5 if _CURRENCY.match(s, d + 1) else 2.0


def _display_value(body: str) -> float:
    return -3.0 if not body.strip() or "__" in body else 5.0


def _partner(toks: list[_Token], i: int) -> int | None:
    j = i + 1
    while j < len(toks) and toks[j].run == 1:
        j += 1
    return j if j < len(toks) else None


def _nested_value(toks: list[_Token], i: int, j: int, s: str, pads: bool) -> float:
    inner = toks[i + 1 : j]
    total = 0.0
    for a, b in zip(inner[::2], inner[1::2], strict=False):
        body = s[a.opener + 1 : b.closer]
        if _LINE_END.search(body) or not _in_text_group(s[toks[i].pos + 2 : a.pos]):
            continue
        total += max(0.0, _score(body, s, b.closer, pads)[0])
    return total


def _in_text_group(before: str) -> bool:
    for m in reversed(list(_TEXT_MODE.finditer(before))):
        depth = 1
        for c in before[m.end() :]:
            depth += (c == "{") - (c == "}")
            if depth == 0:
                break
        else:
            return True
    return False


def _crosses(a: int, b: int, apart: tuple[tuple[int, int], ...]) -> bool:
    return any(a < y and x < b and not (x <= a and b <= y) for x, y in apart)


def _glued_before(s: str, opener: int) -> bool:
    return opener > 0 and s[opener - 1].isalnum()


def _stray_currency(inner: str) -> bool:
    return _FORMULA_OPERATOR.search(inner) is None


def _strong_markup(body: str) -> bool:
    return bool(re.search(r"[\\{}]|[_^](?=\S)", body))


def _unbrace(body: str) -> str:
    for _ in range(16):
        if (unbraced := _BRACED.sub(" ", body)) == body:
            break
        body = unbraced
    return body


def _iter_text_groups(body: str):
    i = 0
    while m := _TEXT_MODE.search(body, i):
        depth, j = 1, m.end()
        while j < len(body) and depth:
            c = body[j]
            if c == "\\":
                j += 1
            else:
                depth += (c == "{") - (c == "}")
            j += 1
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
