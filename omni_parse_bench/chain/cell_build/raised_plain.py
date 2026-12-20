"""Raised forms read as plain digits at Cased and Words: a raised number becomes its plain digits (`m²` reads
as `m2`), and a raised digit, mark or math exponent reads as the digit it stands for. `cells` runs
raised_numbers, then raised_digits."""

from ...reading.reader import BOUNDARY, MARK, QTY, SYM, WORD, Token
from ..core import PAIR_SPAN, TRIPLE_SPAN
from .cell import (
    KIND_ALL_DIGIT,
    KIND_CHAR_DIGIT_UNIT,
    MINUS_SYM,
    Cell,
    CellKind,
    cell_as,
)
from omni_parse_bench.reading.classes import (
    ASCII_OPENERS,
    BASE_RAISED_NEG_RE,
    BASE_RAISED_RE,
    MINUS_SIGNS,
    SUP_MINUS,
    SUPERSCRIPT_DIGITS,
    script_digit_plain,
)
from omni_parse_bench.reading import ucd

_SUP_MINUS = SUP_MINUS


def _unit_chain(tokens: list[Token], i: int) -> bool:
    """Whether the signed number at token `i` is an exponent in a chain of units (`M-1s-1`).
    That is a unit word and a sign after it, or a number and a unit word before it. Such exponents
    keep their own cells, so `raised_numbers` does not rewrite them as plain digits."""
    after = (
        i + PAIR_SPAN < len(tokens)
        and tokens[i + 1].cls == WORD
        and tokens[i + PAIR_SPAN].canon in MINUS_SIGNS
    )
    before = i >= TRIPLE_SPAN and tokens[i - PAIR_SPAN].cls == WORD and tokens[i - TRIPLE_SPAN].cls == QTY
    return after or before


def raised_numbers(
    out: list[Cell], tokens: list[Token], gold: bool, rebuilt: set[int] | None = None
) -> list[Cell]:
    """At Cased and Words, a raised number becomes plain digits (`m²` reads as `m2`, `10²` as `102`).
    At Text a raised digit stays a printed form, so this pass does not run there. A raised signed
    exponent keeps its sign (`x⁻²` is not `x²`), and a footnote mark keeps its own cell."""
    grown: list[Cell] = []
    for c in out:
        if (
            c.kind == "q"
            and c.sym[:1] == "-"
            and ucd.isdigit(c.sym[1:])
            and ("sup" in tokens[c.tok].markup or any(ch in SUPERSCRIPT_DIGITS for ch in tokens[c.tok].canon))
            and grown
            and grown[-1].sym == "-"
            and grown[-1].kind == "c"
            and not _unit_chain(tokens, c.tok)
        ):
            # a raised signed number (`M<sup>-1</sup>s`) is the plain sign and digits (`M-1s`)
            grown[-1] = grown[-1]._replace(free=False)
            if rebuilt is not None:
                rebuilt.add(len(grown) - 1)
            for j, ch in enumerate(c.sym[1:]):
                if rebuilt is not None:
                    rebuilt.add(len(grown))
                grown.append(
                    cell_as(
                        c,
                        CellKind.NUM,
                        sym=ch,
                        start=False,
                        end=j == len(c.sym) - PAIR_SPAN,
                        up=True,
                    )
                )
            continue
        neg = BASE_RAISED_NEG_RE.fullmatch(c.sym) if c.kind == "q" else None
        if neg is not None and "^" not in tokens[c.tok].text:
            # a number's raised signed exponent (`10⁻³`) is written as the plain `10-3`
            parts = (
                [(ch, CellKind.NUM) for ch in neg[1]]
                + [(MINUS_SYM, CellKind.CHAR)]
                + [(ch, CellKind.NUM) for ch in neg[2]]
            )
            for j, (ch, kind) in enumerate(parts):
                if rebuilt is not None:
                    rebuilt.add(len(grown))
                grown.append(
                    cell_as(
                        c,
                        kind,
                        sym=ch,
                        start=c.start and j == 0,
                        end=c.end and j == len(parts) - 1,
                        up=j > len(neg[1]),
                    )
                )
            continue
        m = BASE_RAISED_RE.fullmatch(c.sym) if c.kind == "q" else None
        if m is None or "^" in tokens[c.tok].text:
            grown.append(c)
            continue
        # a number's raised digits (`10²`, `10<sup>2</sup>`) are its plain digits (`102`)
        digits = m[1] + m[2]
        for j, ch in enumerate(digits):
            last = len(digits) - 1
            if rebuilt is not None:
                rebuilt.add(len(grown))
            grown.append(
                cell_as(
                    c,
                    CellKind.NUM,
                    sym=ch,
                    start=c.start and j == 0,
                    end=c.end and j == last,
                    touch=True,
                    up=j > 0,
                )
            )
    return grown


def raised_digits(out: list[Cell], tokens: list[Token]) -> None:
    """Runs after `raised_numbers`, at Cased and Words. A raised digit (a glyph, a mark, a math span's
    exponent) is read as the plain digit it stands for."""
    for x, c in enumerate(out):
        if c.kind not in KIND_ALL_DIGIT:
            continue
        if (
            c.kind == "n"
            and not c.up
            and tokens[c.tok].cls == QTY
            and ("sup" in tokens[c.tok].markup or tokens[c.tok].canon in tuple(SUPERSCRIPT_DIGITS))
            and (c.tok == 0 or tokens[c.tok - 1].cls in BOUNDARY)
        ):
            # A raised number that stands apart (after a blank or at line start) keeps its raised form,
            # so Cased tells it from the plain number.
            out[x] = c = c._replace(up=True)
        if (
            c.kind == "m"
            and not c.apart
            and script_digit_plain(c.sym, lowered=False) is not None
            and x
            and out[x - 1].kind in KIND_CHAR_DIGIT_UNIT
        ):
            out[x] = c._replace(cont=True)  # after a c, d or u cell it continues that cell, free under Words
            continue
        if (
            c.kind == "d"
            and not c.up
            and (
                tokens[c.tok].cls == MARK
                or (tokens[c.tok].cls == SYM and tokens[c.tok].canon in SUPERSCRIPT_DIGITS)
            )
        ):
            out[x] = c = c._replace(up=True)  # a raised digit the page reads as a plain one
            if (plain := script_digit_plain(c.sym, lowered=False)) is not None:
                out[x] = c = c._replace(sym=plain)
        if (len(c.sym) != 1 and script_digit_plain(c.sym) is None) or tokens[c.tok].cls == MARK or c.apart:
            continue
        if c.sym == _SUP_MINUS and (
            c.kind == "d"
            or (
                c.kind == "g" and x > 0 and ("sup" in tokens[out[x - 1].tok].markup or out[x - 1].kind == "n")
            )
        ):
            # a math span's exponent sign reads as the gold's printed sign (`x⁻²`)
            out[x] = cell_as(c, CellKind.GLYPH, sym=MINUS_SYM, between=True)
            continue
        if (
            c.kind == "g"
            and (plain := script_digit_plain(c.sym, lowered=False)) is not None
            and tokens[c.tok].cls == QTY
            and c.tok
            and tokens[c.tok - 1].cls == SYM
            and tokens[c.tok - 1].canon in ASCII_OPENERS
            and "sup" in tokens[c.tok - 1].markup
        ):
            # a number inside a raised run's own bracket is no exponent: it stands on the bracket, not on the
            # word, and reads as the number it is (present-text.md, "Footnote markers")
            first, last = (x == 0 or out[x - 1].tok != c.tok), (x + 1 == len(out) or out[x + 1].tok != c.tok)
            out[x] = cell_as(c, CellKind.NUM, sym=plain, up=True, owned=False, start=first, end=last)
            continue
        if c.kind == "g" and script_digit_plain(c.sym, lowered=False) is not None:
            if x and out[x - 1].kind == "g" and out[x - 1].between:
                continue
            out[x] = cell_as(
                c, CellKind.DIGIT, sym=script_digit_plain(c.sym, lowered=False), between=False, up=True
            )
            if (
                tokens[c.tok].cls == QTY
                and (c.tok == 0 or tokens[c.tok - 1].cls in BOUNDARY)
                and (x == 0 or out[x - 1].tok != c.tok)
            ):
                # A raised glyph that stands apart (after a blank or break) reads plain, so a window opens.
                out[x] = out[x]._replace(start=True)
            if (
                x
                and out[x - 1].kind == "c"
                and out[x - 1].end
                and not out[x - 1].free
                and ucd.isalnum(out[x - 1].sym)
            ):
                # the letter is glued to its digit (`x2`), so it is not a word on its own
                out[x - 1] = out[x - 1]._replace(end=False, glue=True, touch=True)
        elif c.kind == "z" and ucd.isdecimal(c.sym) and x:
            # A lowered digit glued to its letter reads plain (`x₁` -> `x1`): the letter is no word on
            # its own, even across a free math blank.
            b = x - 1
            while b > 0 and out[b].kind == "s" and out[b].free:
                b -= 1
            if out[b].kind == "c" and out[b].end and not out[b].free:
                out[b] = out[b]._replace(end=False, glue=True, touch=True)
