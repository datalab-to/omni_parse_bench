"""The Unicode case fraction: a raised numerator, a `/` (or U+2044) with no blank, a lowered denominator
(`¹/₄`, `<sup>1</sup>/<sub>4</sub>`) is one Fraction `1/4`, the reading of the vulgar glyph `¼`. After a
digit it is a mixed number, like `1¼`. Digits only, both sides: `m<sup>2</sup>/s` and `x²/y` stay
exponents."""

from __future__ import annotations

import dataclasses

import regex

from ...math import quantity
from .records import MARK, QTY, SYM, WORD, Token

_RAISED_BASE = regex.compile(r"(\d+)\^(\d+)")


def _raised(t: Token) -> str:
    """The digits of a raised numerator token (a `<sup>` Mark, a run of superscript glyphs), else ''."""
    if t.cls == MARK and t.text.isascii() and t.text.isdigit():
        return t.text
    if t.cls in (MARK, SYM) and t.text and all(ch in quantity.SUP_DIGITS for ch in t.text):
        return "".join(str(quantity.SUP_DIGITS.index(ch)) for ch in t.text)
    return ""


def _lowered(t: Token) -> str:
    if t.cls == SYM and t.text and all(ch in quantity.SUB_DIGITS for ch in t.text):
        return "".join(str(quantity.SUB_DIGITS.index(ch)) for ch in t.text)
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
        if whole is None and x and tokens[x - 1].cls == WORD and tokens[x - 1].end == t.start:
            num = ""  # a raised digit glued to a word is its exponent (`x²/₄`, `m<sup>2</sup>/s`)
        if num and x + 1 < n and tokens[x + 1].cls == SYM and tokens[x + 1].text in ("/", "⁄") \
                and tokens[x + 1].start == t.end:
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
                    out.append(dataclasses.replace(t, text=t.text[: len(whole)], canon=whole, end=cut))
                    start = cut
                out.append(
                    dataclasses.replace(
                        t, cls=QTY, text="".join(k.text for k in tokens[x:y]) if whole is None
                        else t.text[len(whole):] + "".join(k.text for k in tokens[x + 1:y]),
                        canon=f"{num}/{den}", start=start, end=tokens[y - 1].end, markup=frozenset(),
                    )
                )
                x = y
                continue
        if out is not None:
            out.append(t)
        x += 1
    return tokens if out is None else out
