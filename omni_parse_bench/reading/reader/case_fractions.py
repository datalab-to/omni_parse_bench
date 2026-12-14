"""The Unicode case fraction: a raised numerator, a `/` (or U+2044) with no blank, a lowered denominator
(`¹/₄`, `<sup>1</sup>/<sub>4</sub>`) is one Fraction `1/4`, the reading of the vulgar glyph `¼`. After a
digit it is a mixed number, like `1¼`. It is one whatever stands before it (`a¹/₄` holds `1/4`, as `a¼` holds
it). A raised numerator over a plain denominator is no fraction: `m<sup>2</sup>/s` and `x²/y` stay
exponents."""

import unicodedata

import regex

from .charscripts import is_digit
from .records import MARK, QTY, SYM, Token
from omni_parse_bench.reading.classes import SUBSCRIPT_DIGITS, SUPERSCRIPT_DIGITS

_RAISED_BASE = regex.compile(r"(\d+)\^(\d+)")
_UNICODE_CASE_FRACTION = regex.compile(
    rf"(?<![\w^_])([{SUPERSCRIPT_DIGITS}]+)\s*[/\u2044]\s*([{SUBSCRIPT_DIGITS}]+)"
)
_UNICODE_CASE_DIGITS = str.maketrans(SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS, "0123456789" * 2)


def fold_unicode_case_fractions(text: str) -> str:
    """Plain-text Unicode case fractions (`¹/₄`, `¹⁄₄`) written as `1/4`."""
    if "/" not in text and "\u2044" not in text:
        return text
    return _UNICODE_CASE_FRACTION.sub(
        lambda m: f"{m[1].translate(_UNICODE_CASE_DIGITS)}/{m[2].translate(_UNICODE_CASE_DIGITS)}",
        text,
    )


def _raised(t: Token) -> str:
    """The digits of a raised numerator token (a `<sup>` Mark, a run of superscript glyphs), else ''."""
    if t.cls == MARK and t.text and all(is_digit(ch) for ch in t.text):
        return "".join(str(unicodedata.digit(ch)) for ch in t.text)
    if t.cls in (MARK, SYM) and t.text and all(ch in SUPERSCRIPT_DIGITS for ch in t.text):
        return "".join(str(SUPERSCRIPT_DIGITS.index(ch)) for ch in t.text)
    return ""


def _lowered(t: Token) -> str:
    if t.cls == SYM and t.text and all(ch in SUBSCRIPT_DIGITS for ch in t.text):
        return "".join(str(SUBSCRIPT_DIGITS.index(ch)) for ch in t.text)
    return ""


def case_fractions(tokens: list[Token]) -> list[Token]:
    """`tokens` with each case fraction one `Qty` (canon `N/D`); the number glued before it stays its own
    `Qty`, the whole number of a mixed number. Returns `tokens` itself when there is none."""
    out: list[Token] | None = None
    n = len(tokens)
    x = 0
    while x < n:
        t = tokens[x]
        whole = None
        num = _raised(t)
        if t.cls == QTY and (m := _RAISED_BASE.fullmatch(t.canon)) and len(t.text) == len(m[1]) + len(m[2]):
            # `1¹/₄`, `1<sup>1</sup>/<sub>4</sub>`: the reader took the raised numerator for an exponent
            whole, num = m[1], m[2]
        # (a raised digit glued to a word before a plain denominator is its exponent: `x²/y`,
        # `m<sup>2</sup>/s`
        # have no lowered denominator below, so they are no fraction whatever stands before them)
        if (
            num
            and x + 1 < n
            and tokens[x + 1].cls == SYM
            and tokens[x + 1].text in ("/", "⁄")
            and tokens[x + 1].start == t.end
        ):
            y = x + 2
            den = ""
            while y < n and tokens[y].start == tokens[y - 1].end and (d := _lowered(tokens[y])):
                den += d
                y += 1
            if den:
                if out is None:
                    out = list(tokens[:x])
                start = t.start
                if whole is not None:
                    cut = t.start + len(whole)
                    out.append(t.replace(text=t.text[: len(whole)], canon=whole, end=cut))
                    start = cut
                out.append(
                    t.replace(
                        cls=QTY,
                        text="".join(k.text for k in tokens[x:y])
                        if whole is None
                        else t.text[len(whole) :] + "".join(k.text for k in tokens[x + 1 : y]),
                        canon=f"{num}/{den}",
                        start=start,
                        end=tokens[y - 1].end,
                        markup=frozenset(),
                    )
                )
                x = y
                continue
        if out is not None:
            out.append(t)
        x += 1
    return tokens if out is None else out
