"""Raised forms read as plain digits at Cased and Words: a raised number becomes its plain digits (`m²` reads
as `m2`), and a raised digit, mark or math exponent reads as the digit it stands for. `cells` runs
raised_numbers, then raised_digits."""

import regex

from ...reading.reader import MARK, MATH, QTY, SYM, WORD, Token
from ..core import Cell
from omni_parse_bench.reading.classes import MINUS_SIGNS, SIGN_SCRIPT_FORMS, SUPERSCRIPT_DIGITS

_SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]


def _unit_chain(tokens: list[Token], i: int) -> bool:
    """Whether the signed number at token `i` is an exponent in a chain of units (`M-1s-1`).
    That is a unit word and a sign after it, or a number and a unit word before it. Such exponents
    keep their own cells, so `raised_numbers` does not rewrite them as plain digits."""
    after = i + 2 < len(tokens) and tokens[i + 1].cls == WORD and tokens[i + 2].canon in MINUS_SIGNS
    before = i >= 3 and tokens[i - 2].cls == WORD and tokens[i - 3].cls == QTY
    return after or before


_BASE_RAISED = regex.compile(r"(\d+)\^(\d+)")
_BASE_RAISED_NEG = regex.compile(r"(\d+)\^-(\d+)")


def raised_numbers(out: list[Cell], tokens: list[Token], gold: bool) -> list[Cell]:
    """At Cased and Words, a raised number becomes plain digits (`m²` reads as `m2`, `10²` as `102`).
    At Text a raised digit stays a printed form, so this pass does not run there. A raised signed
    exponent keeps its sign (`x⁻²` is not `x²`), and a footnote mark keeps its own cell."""
    grown: list[Cell] = []
    for c in out:
        if (
            c.kind == "q"
            and not gold
            and tokens[c.tok].cls == MATH
            and c.sym[:1] == "-"
            and c.sym[1:].isdigit()
        ):
            # a math span's signed exponent (`$s^{-1}$`, `s$^{-1}$`) is the plain sign and digits. A
            # number (`$-70^{\\circ}F$`, `$[-100,-60]$`) is no exponent and keeps its cell
            y = len(grown)
            while y and grown[y - 1].tok == c.tok and grown[y - 1].kind == "s":
                y -= 1
            last = grown[y - 1] if y else None
            sign = last is not None and last.tok == c.tok and (last.kind, last.sym) == ("c", _SUP_MINUS)
            if not sign and not tokens[c.tok].text.startswith(("$^", "\\(^")):
                grown.append(c)
                continue
            del grown[(y - 1 if sign else y) :]
            while grown and grown[-1].tok == c.tok and grown[-1].kind == "s":
                grown.pop()
            if grown and grown[-1].kind == "u" and grown[-1].tok == c.tok and not grown[-1].exp:
                grown.append(c)  # a unit's signed exponent after a number (`5 kg⁻¹`) keeps the gold's cell
                continue
            if grown and grown[-1].kind == "u" and grown[-1].exp and grown[-1].tok == c.tok:
                # a unit chain's signed exponent is written as the plain `kg·m-3`
                grown.append(c._replace(sym="-", kind="n", start=True, end=True, free=False))
                grown.append(c._replace(start=True, end=True))
                continue
            grown.append(c._replace(sym="-", kind="c", start=False, end=False, free=False))
            for j, ch in enumerate(c.sym[1:]):
                grown.append(
                    c._replace(
                        sym=ch,
                        kind="n",
                        start=False,
                        end=j == len(c.sym) - 2,
                        up=True,
                    )
                )
            continue
        if (
            c.kind == "q"
            and c.sym[:1] == "-"
            and c.sym[1:].isdigit()
            and ("sup" in tokens[c.tok].markup or any(ch in SUPERSCRIPT_DIGITS for ch in tokens[c.tok].text))
            and grown
            and grown[-1].sym == "-"
            and grown[-1].kind == "c"
            and not _unit_chain(tokens, c.tok)
        ):
            # a raised signed number (`M<sup>-1</sup>s`) is the plain sign and digits (`M-1s`)
            grown[-1] = grown[-1]._replace(free=False)
            for j, ch in enumerate(c.sym[1:]):
                grown.append(
                    c._replace(
                        sym=ch,
                        kind="n",
                        start=False,
                        end=j == len(c.sym) - 2,
                        up=True,
                    )
                )
            continue
        neg = _BASE_RAISED_NEG.fullmatch(c.sym) if c.kind == "q" else None
        if neg is not None and not ("^" in tokens[c.tok].text and tokens[c.tok].cls != MATH):
            # a number's raised signed exponent (`10⁻³`) is written as the plain `10-3`
            parts = [(ch, "n") for ch in neg[1]] + [("-", "c")] + [(ch, "n") for ch in neg[2]]
            for j, (ch, kind) in enumerate(parts):
                grown.append(
                    c._replace(
                        sym=ch,
                        kind=kind,
                        start=c.start and j == 0,
                        end=c.end and j == len(parts) - 1,
                        up=j > len(neg[1]),
                    )
                )
            continue
        m = _BASE_RAISED.fullmatch(c.sym) if c.kind == "q" else None
        if m is None or ("^" in tokens[c.tok].text and tokens[c.tok].cls != MATH):
            grown.append(c)
            continue
        # a number's raised digits (`10²`, `10<sup>2</sup>`) are its plain digits (`102`)
        digits = m[1] + m[2]
        for j, ch in enumerate(digits):
            last = len(digits) - 1
            grown.append(
                c._replace(
                    sym=ch,
                    kind="n",
                    start=c.start and j == 0,
                    end=c.end and j == last,
                    touch=gold,
                    up=j > 0,
                )
            )
    return grown


def raised_digits(out: list[Cell], tokens: list[Token], gold: bool) -> None:
    """Runs after `raised_numbers`, at Cased and Words. A raised digit (a glyph, a mark, a math span's
    exponent) is read as the plain digit it stands for. A math span's exponent sign is read as the gold's
    printed sign."""
    # the first cell that is no blank: no edit below makes a blank of a cell or a cell of a blank, so "a cell
    # before x is no blank" is `first_cell < x`, not a scan of everything before x for each cell
    first_cell = next((k for k, b in enumerate(out) if b.kind != "s"), len(out))
    for x, c in enumerate(out):
        if (
            c.kind == "m"
            and not c.apart
            and not gold
            and c.sym in SUPERSCRIPT_DIGITS
            and x
            and out[x - 1].kind in "cdu"
        ):
            out[x] = c._replace(cont=True)  # after a c, d or u cell it continues that cell, free at Cased
            continue
        if (
            c.kind == "d"
            and not c.up
            and (
                tokens[c.tok].cls == MARK
                or (tokens[c.tok].cls == SYM and tokens[c.tok].text in SUPERSCRIPT_DIGITS)
                or (tokens[c.tok].cls == MATH and "^" in tokens[c.tok].text)
            )
        ):
            out[x] = c = c._replace(up=True)  # a raised digit the page reads as a plain one
            if c.sym in SUPERSCRIPT_DIGITS:
                out[x] = c = c._replace(sym=str(SUPERSCRIPT_DIGITS.index(c.sym)))
        if len(c.sym) != 1 or tokens[c.tok].cls == MARK or c.apart:
            continue
        if c.sym == _SUP_MINUS and c.kind == "d":
            # a math span's exponent sign reads as the gold's printed sign (`x⁻²`)
            out[x] = c._replace(sym="-", kind="g", between=True)
            continue
        if c.kind == "g" and c.sym in SUPERSCRIPT_DIGITS:
            if x and out[x - 1].kind == "g" and out[x - 1].between:
                continue
            out[x] = c._replace(sym=str(SUPERSCRIPT_DIGITS.index(c.sym)), kind="d", between=False, up=True)
            if x and out[x - 1].kind == "c" and out[x - 1].end and not out[x - 1].free:
                # the letter is glued to its digit (`x2`), so it is not a word on its own
                out[x - 1] = out[x - 1]._replace(end=False, glue=True, touch=True)
        elif c.kind == "m" and c.sym in SUPERSCRIPT_DIGITS and tokens[c.tok].cls == MATH and first_cell < x:
            out[x] = c._replace(sym=str(SUPERSCRIPT_DIGITS.index(c.sym)), kind="d", up=True)
