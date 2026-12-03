"""The form passes that close `cells`: how a mark run, a lowered or raised digit and a raised number read
once the emitters and the earlier post-passes are done. `cells` calls them in this order, after
`_affiliation_marks_free`: `_mark_runs` (a run of raised mark digits is one form change; a raised digit set
after a blank is no plain digit), then the page's blank beside a raised run (`raised._free_raised_blanks`),
`_word_glyph_digits` (a glyph digit inside a word is the word's digit), `_unit_exponent_letters` (the
letters of a unit that carries an exponent), and at Cased and Words (Option 1: a raised digit is the plain
digit) `_raised_numbers` then `_raised_digits`. Each reads what the one before set; the order is part of
the contract (Hunter 2026-12-02, Options 1 and 1')."""
from __future__ import annotations

import regex

from ...reading.reader import MARK, MATH, QTY, SPACE, SYM, WORD, Token
from ..core import _SUBSCRIPTS, _SUPERSCRIPTS, Cell

def _unit_chain(tokens: list[Token], i: int) -> bool:
    """Whether the signed number at token `i` is an exponent of a chain of units (`M-1s-1`): a unit word and
    a sign after it, or a number and a unit word before it; the chain keeps its own cells."""
    after = i + 2 < len(tokens) and tokens[i + 1].cls == WORD and tokens[i + 2].canon in ("-", "\u2212")
    before = i >= 3 and tokens[i - 2].cls == WORD and tokens[i - 3].cls == QTY
    return after or before


_BASE_RAISED = regex.compile(r"(\d+)\^(\d+)")
_BASE_RAISED_NEG = regex.compile(r"(\d+)\^-(\d+)")


def _mark_runs(out: list[Cell], tokens: list[Token]) -> None:
    """The page's mark digits: the second digit of a raised run continues its first, and a raised digit set
    after a blank is `apart` (it never matches a gold's plain digit, spaced or glued)."""
    for x in range(1, len(out)):
        if (
            out[x].kind == "m" and out[x].sym.isdigit() and not out[x].apart and out[x - 1].kind == "m"
            and out[x - 1].sym.isdigit() and not out[x - 1].apart and out[x - 1].tok == out[x].tok
        ):
            out[x] = out[x]._replace(cont=True)
    for x, c in enumerate(out):
        if (
            c.kind == "m" and c.sym.isdigit() and not c.apart and c.tok > 0 and tokens[c.tok].cls == MARK
            and tokens[c.tok].text.isdecimal() and tokens[c.tok - 1].cls == SPACE
        ):
            # a raised digit the page sets after a blank (`Name <sup>1</sup>`) is no
            # gold's plain digit, spaced or glued: it never matches one
            out[x] = c._replace(apart=True)


def _word_glyph_digits(out: list[Cell], tokens: list[Token], gold: bool, cased: bool) -> None:
    """A lowered or raised digit glyph inside a word (`2SO₂`, `2SO²`) is the digit of the word, as the page's
    `<sub>` or `<sup>` digit is."""
    for x, c in enumerate(out):
        tok = tokens[c.tok]
        if c.kind != "d" or tok.cls not in (WORD, MATH) or (tok.cls == WORD and tok.math):
            continue
        if cased and c.sym in _SUBSCRIPTS:
            out[x] = c._replace(sym=str(ord(c.sym) - 0x2080), kind="z")
        elif gold and c.sym in _SUPERSCRIPTS:
            out[x] = c._replace(kind="g")


def _unit_exponent_letters(out: list[Cell]) -> None:
    """The letters of a unit that carries an exponent (`m²`) are marked `exp`."""
    for x in range(1, len(out)):
        if out[x].kind == "u" and out[x].sym[:1] == "^":
            y = x - 1
            while y >= 0 and out[y].kind == "u" and out[y].sym[:1] != "^":
                out[y] = out[y]._replace(exp=True)
                y -= 1


def _raised_numbers(out: list[Cell], tokens: list[Token], gold: bool) -> list[Cell]:
    """Option 1: at Cased and Words a raised digit is the plain digit (`m²` is `m2`, `x²` is `x2`; at Text
    it stays a printed form, one edit). A signed exponent keeps its glyph digit (`x⁻²` is not `x²`), and a
    footnote Mark keeps its own cell. The cells with a raised number's digits written out as cells."""
    grown: list[Cell] = []
    for c in out:
        if (
            c.kind == "q" and not gold and tokens[c.tok].cls == MATH
            and c.sym[:1] == "-" and c.sym[1:].isdigit()
        ):
            # a math span's signed exponent (`$s^{-1}$`, `s$^{-1}$`) is the plain sign and digits; a
            # number (`$-70^{\\circ}F$`, `$[-100,-60]$`) is no exponent and keeps its cell
            y = len(grown)
            while y and grown[y - 1].tok == c.tok and grown[y - 1].kind == "s":
                y -= 1
            last = grown[y - 1] if y else None
            sign = last is not None and last.tok == c.tok and (last.kind, last.sym) == ("c", "\u207b")
            if not sign and not tokens[c.tok].text.startswith(("$^", "\\(^")):
                grown.append(c)
                continue
            del grown[(y - 1 if sign else y):]
            while grown and grown[-1].tok == c.tok and grown[-1].kind == "s":
                grown.pop()
            if grown and grown[-1].kind == "u" and grown[-1].tok == c.tok and not grown[-1].exp:
                grown.append(c)  # a unit's signed exponent after a number (`5 kg⁻¹`): the gold's cell
                continue
            if grown and grown[-1].kind == "u" and grown[-1].exp and grown[-1].tok == c.tok:
                # a unit chain's signed exponent keeps the cells of the plain `kg·m-3`
                grown.append(c._replace(sym="-", kind="n", start=True, end=True, free=False))
                grown.append(c._replace(start=True, end=True))
                continue
            grown.append(c._replace(sym="-", kind="c", start=False, end=False, free=False))
            for j, ch in enumerate(c.sym[1:]):
                grown.append(c._replace(
                    sym=ch, kind="n", start=False, end=j == len(c.sym) - 2, up=True,
                ))
            continue
        if (
            c.kind == "q" and c.sym[:1] == "-" and c.sym[1:].isdigit()
            and ("sup" in tokens[c.tok].markup
                 or any(ch in _SUPERSCRIPTS for ch in tokens[c.tok].text))
            and grown and grown[-1].sym == "-" and grown[-1].kind == "c"
            and not _unit_chain(tokens, c.tok)
        ):
            # a raised signed number (`M<sup>-1</sup>s`) is the plain sign and digits (`M-1s`)
            grown[-1] = grown[-1]._replace(free=False)
            for j, ch in enumerate(c.sym[1:]):
                grown.append(c._replace(
                    sym=ch, kind="n", start=False, end=j == len(c.sym) - 2, up=True,
                ))
            continue
        neg = _BASE_RAISED_NEG.fullmatch(c.sym) if c.kind == "q" else None
        if neg is not None and not ("^" in tokens[c.tok].text and tokens[c.tok].cls != MATH):
            # a number's raised signed exponent (`10⁻³`, `10<sup>-3</sup>`) is the plain `10-3`: the
            # number, the sign, the digits
            parts = [(ch, "n") for ch in neg[1]] + [("-", "c")] + [(ch, "n") for ch in neg[2]]
            for j, (ch, kind) in enumerate(parts):
                grown.append(c._replace(
                    sym=ch, kind=kind, start=c.start and j == 0, end=c.end and j == len(parts) - 1,
                    up=j > len(neg[1]),
                ))
            continue
        m = _BASE_RAISED.fullmatch(c.sym) if c.kind == "q" else None
        if m is None or ("^" in tokens[c.tok].text and tokens[c.tok].cls != MATH):
            grown.append(c)
            continue
        # a number's raised digits (`10²`, `10<sup>2</sup>`) are its plain digits (`102`)
        digits = m[1] + m[2]
        for j, ch in enumerate(digits):
            last = len(digits) - 1
            grown.append(c._replace(
                sym=ch, kind="n", start=c.start and j == 0, end=c.end and j == last,
                touch=gold, up=j > 0,
            ))
    return grown


def _raised_digits(out: list[Cell], tokens: list[Token], gold: bool) -> None:
    """Option 1, after `_raised_numbers`: a raised digit (a glyph, a Mark, a math span's exponent) that
    stands for the plain digit is read as it, and the sign of a math span's exponent as the gold's printed
    sign."""
    for x, c in enumerate(out):
        if (
            c.kind == "m" and not c.apart and not gold and c.sym in _SUPERSCRIPTS and x
            and out[x - 1].kind in "cdu"
        ):
            out[x] = c._replace(cont=True)  # a plain digit of the gold costs nothing at Cased on
            continue
        if c.kind == "d" and not c.up and (
            tokens[c.tok].cls == MARK
            or (tokens[c.tok].cls == SYM and tokens[c.tok].text in _SUPERSCRIPTS)
            or (tokens[c.tok].cls == MATH and "^" in tokens[c.tok].text)
        ):
            out[x] = c = c._replace(up=True)  # a raised digit the page reads as a plain one
            if c.sym in _SUPERSCRIPTS:
                out[x] = c = c._replace(sym=str(_SUPERSCRIPTS.index(c.sym)))
        if len(c.sym) != 1 or tokens[c.tok].cls == MARK or c.apart:
            continue
        if c.sym == "\u207b" and c.kind == "d":
            # the sign of a math span's exponent is the printed sign of a gold's (`x⁻²`)
            out[x] = c._replace(sym="-", kind="g", between=True)
            continue
        if c.kind == "g" and c.sym in _SUPERSCRIPTS:
            if x and out[x - 1].kind == "g" and out[x - 1].between:
                continue
            out[x] = c._replace(sym=str(_SUPERSCRIPTS.index(c.sym)), kind="d", between=False, up=True)
            if x and out[x - 1].kind == "c" and out[x - 1].end and not out[x - 1].free:
                # the letter is glued to its digit as in `x2`: it is no free-standing word
                out[x - 1] = out[x - 1]._replace(end=False, glue=True, touch=True)
        elif (
            c.kind == "m" and c.sym in _SUPERSCRIPTS and tokens[c.tok].cls == MATH
            and any(b.kind != "s" for b in out[:x])
        ):
            out[x] = c._replace(sym=str(_SUPERSCRIPTS.index(c.sym)), kind="d", up=True)
