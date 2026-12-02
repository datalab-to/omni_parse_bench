"""Exponents in the chain's cells: reading a raised or glyph exponent with its operand, protecting an
exponent's sign, and the passes that mark them.
"""

from __future__ import annotations

import dataclasses

import regex

from ...math import quantity
from ..core import _SUPERSCRIPTS, Cell
from ...reading.reader import MARK, MATH, QTY, SPACE, SYM, WORD, Token
from .raised import _MATH_LETTER_EXPONENT, _raised_glyph_run, _raised_run


def _raised_exponent_pass(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], pieces: list,
) -> None:
    """an output operand's raised digits are an exponent: one unit with the operand, never a free
    Mark."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # an operand's raised digits are an exponent: one unit with the operand, never a free
        # Mark
        raised = _exponents(pieces, tokens)
        for p, c in enumerate(out):
            if (c.tok, c.sym) in raised and p > 0 and c.kind in ("m", "d"):
                # (a raised `<sup>` digit touches its operand: a gold's glyph is the same exponent)
                out[p] = Cell(c.sym, c.kind, c.tok, False, True, False, c.group, touch=c.kind == "d")
                out[p - 1] = out[p - 1]._replace(end=False)
        _bare_math_exponents(out, tokens, pieces)


def _bare_math_exponents(out: list[Cell], tokens: list[Token], pieces: list) -> None:
    """the raised digit of a math span that is only a letter with it (`$x^2$`, `$\\chi^{2}$`), with no
    operator beside the operand, is the digit of the word, as `x<sup>2</sup>` is: a gold's glued `x2` meets it
    at no cost (the cell is charged as the continuation of a run, not as a form change). An operator beside
    the operand keeps the exponent."""
    for tok in {c.tok for c in out if c.kind == "m"}:
        t = tokens[tok]
        if t.cls != MATH or not _MATH_LETTER_EXPONENT.fullmatch(t.text):
            continue
        at = [x for x, (i, _) in enumerate(pieces) if i == tok]
        if not at:
            continue
        after = at[-1] + 1 + (at[-1] + 1 < len(pieces) and pieces[at[-1] + 1][1].cls == SPACE)
        bef = at[0] - 1 - (at[0] - 1 >= 0 and pieces[at[0] - 1][1].cls == SPACE)
        if _operator_at(pieces, after, False) or _operator_at(pieces, bef, True):
            continue
        for p, c in enumerate(out):
            if c.tok == tok and c.kind == "m" and len(c.sym) == 1 and c.sym in _SUPERSCRIPTS:
                out[p] = c._replace(cont=True)


_OPERATORS = frozenset("+\u2212=\u00d7\u00f7<>\u2264\u2265")


def _operator_at(pieces, j: int, before: bool) -> bool:
    """Whether `pieces[j]` is an operator on the side `before` (it stands before / after the operand): a
    symbol of `_OPERATORS`, glued or a blank away from the operand (the caller passes the index past the
    blank), or an ASCII `-` with a blank on both sides."""
    if not (0 <= j < len(pieces)) or pieces[j][1].cls != SYM:
        return False
    text = pieces[j][1].text
    if text in _OPERATORS:
        return True
    if text == "-":
        if pieces[j][1].markup & {"typo_dash", "folded_dash"}:  # only the ASCII `-` is an operator
            return False
        left, right = (j - 1, j + 1)
        return all(0 <= q < len(pieces) and pieces[q][1].cls == SPACE for q in (left, right))
    return False


def _exponents(pieces, tokens: list[Token], strict: bool = False) -> set[tuple[int, str]]:
    """the raised digits (token index, glyph) that are an exponent: on a Word that is an operand of an
    operator (the Word before or after it, glued or one blank away), or anywhere in math. Elsewhere a raised
    digit run on a word is a Mark."""
    found: set[tuple[int, str]] = set()
    for x, (i, t) in enumerate(pieces):
        raised = (
            (t.cls == SYM and _raised_run(t.text))
            or (t.cls == MARK and ("sup" in t.markup or t.text.isdigit()))
        )
        if not raised or x == 0 or pieces[x - 1][1].cls != WORD:
            continue
        # strict: the base is in the same math span (`$x^2$`), not a word before a bare `$^1$`
        in_math = tokens[i].cls == MATH and (not strict or pieces[x - 1][0] == i)
        after = x + 1 + (x + 1 < len(pieces) and pieces[x + 1][1].cls == SPACE)
        w = x - 1
        bef = w - 1 - (w - 1 >= 0 and pieces[w - 1][1].cls == SPACE)
        if in_math or _operator_at(pieces, after, False) or _operator_at(pieces, bef, True):
            found.update((i, ch) for ch in t.text)
    return found


# the marker of a scientific exponent (spec section 2.2)
_EXPONENT = regex.compile(r"(?<=\d)()[eE](?=[-+]?\d)")


def _exp_context(tokens: list[Token], i: int) -> bool:
    """the unit-exponent reading of a hyphen (token `i`) after a unit needs unit context: the unit
    is in a Quantity (after a Number) or in a run of 2+ units joined by a space, `\u00b7` or `/`. Elsewhere
    `X-d` is a code (`Room B-7`, standalone `m-2`) and its hyphen an ordinary edit."""
    joiners = ("\u00b7", "\u22c5", "/")
    in_context = False
    if i >= 3:
        before, pw = tokens[i - 2], tokens[i - 3]
        if before.cls == SPACE or (before.cls == SYM and before.text in joiners):
            in_context = pw.cls == QTY or (pw.cls == WORD and pw.text in quantity.UNITS)
        elif before.cls == WORD or before.cls == SYM:
            return False  # a letter or symbol glued before the unit (`xm-2`) is part of a word or code
    elif i == 2 and tokens[0].cls == WORD:
        return False
    j = i + 2
    if (
        not in_context and j + 1 < len(tokens)
        and (tokens[j].cls == SPACE or (tokens[j].cls == SYM and tokens[j].text in joiners))
    ):
        in_context = (
            tokens[j + 1].cls == WORD and tokens[j + 1].text in quantity.UNITS and tokens[j + 1].text != "in"
        )
    return in_context


def _protect_exponent_sign(tokens: list[Token], out: list[Cell]) -> None:
    """Rule D: the hyphen between a listed unit, in its exact spelling, and ONE digit that ends the
    token is the sign of an exponent (`m-2`, `A-2`, `pL-8`), read as a Code or as an exponent: losing or
    adding it changes the value, so no edit touches it. Two digits (`A-12`), a letter after the digit
    (`PL-8W`), a word that is no unit (`x-2`) and two reserved units joined by a space (`W K-1`, Q2) leave it
    an ordinary hyphen."""
    for x, c in enumerate(out):
        if c.kind != "c" or c.sym not in ("-", "\u2212"):
            continue
        i = c.tok
        t = tokens[i]
        if t.cls != SYM or i == 0 or i + 1 >= len(tokens):
            continue
        prev, nxt = tokens[i - 1], tokens[i + 1]
        if not (
            prev.cls == WORD and prev.end == t.start and prev.text in quantity.UNITS and prev.text != "in"
        ):
            continue
        if not (
            nxt.cls == QTY and nxt.start == t.end and len(nxt.canon.lstrip("-\u2212")) == 1
            and nxt.canon.lstrip("-\u2212").isdigit()
        ):
            continue
        if i + 2 < len(tokens) and tokens[i + 2].start == nxt.end and tokens[i + 2].cls in (WORD, QTY):
            continue
        if i + 3 < len(tokens) and tokens[i + 2].cls == SYM and tokens[i + 2].text == "/" and tokens[
            i + 2
        ].start == nxt.end and not (
            tokens[i + 3].cls == WORD and tokens[i + 3].text in quantity.UNITS
        ):
            # a `/` after the digit is a unit separator only when a listed unit follows it (`m-2/s`); `T-1/E`
            # is a code
            continue
        if not _exp_context(tokens, i):
            continue
        if (
            prev.text in quantity.RESERVED and i >= 3 and tokens[i - 2].cls == SPACE
            and tokens[i - 3].cls == WORD and tokens[i - 3].text in quantity.RESERVED
        ):
            continue
        out[x] = c._replace(kind="n")


def _exact_exponents(tokens: list[Token], sup: str) -> dict[int, tuple[str, dict[str, str]]]:
    """Spec exponent flattening law: a raised exponent (superscript glyphs, or a `<sup>` element) whose base
    is a number, a symbol or a closing bracket is printed, never flattened: its sign and digits are exact
    cells (token index -> (the printed text, digit -> printed digit)), at every level and k. After a letter
    the exponent may flatten (`x⁻¹` is `x-1` at Cased and Words), and `_glyph_exponents` reads that case."""
    subs = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
    tables = {"sup": {str(d): g for d, g in enumerate(sup)}, "sub": {str(d): g for d, g in enumerate(subs)}}
    signs = {"sup": "\u207b", "sub": "\u208b"}
    found: dict[int, tuple[str, dict[str, str]]] = {}
    base: dict[int, Token] = {}  # the token a run of raised or lowered glyphs stands on
    for i in range(1, len(tokens)):
        t, a = tokens[i], tokens[i - 1]
        if t.cls not in (SYM, QTY) or a.end != t.start:
            continue
        glyph = (
            bool(t.text)
            and (
                all(ch in sup or ch == "\u207b" for ch in t.text)
                or all(ch in subs or ch == "\u208b" for ch in t.text)
            )
        )
        form = "sub" if "sub" in t.markup else "sup"
        raised = ("sup" in t.markup or "sub" in t.markup) and (t.canon.isdecimal() or t.canon == "-")
        root = base.get(i - 1, a)
        if not (glyph or raised):
            if t.markup & {"sup", "sub"}:
                base[i] = root  # a bracket of a raised run stands on the run's base
            continue
        base[i] = root
        if root.cls == WORD:
            continue
        if root.cls == SPACE and not glyph:
            # a raised run set after a blank has no base to be an exponent of: a bracketed call mark
            # (`pas <sup>(2)</sup>`) reads as the inline one (`pas<sup>(2)</sup>`): a gold's `(2)` meets it
            continue
        if glyph:
            printed, table = t.text, tables[
                "sub" if all(ch in subs or ch == "\u208b" for ch in t.text) else "sup"
            ]
        else:
            printed = signs[form] if t.canon == "-" else "".join(tables[form].get(ch, ch) for ch in t.canon)
            table = tables[form]
        found[i] = (printed, table)
    return found


def _printed_cell(c: Cell, printed: str, table: dict[str, str]) -> str:
    """The printed glyph of one cell of a raised or lowered run: the token's printed text when the cell stands
    for all of it, else the glyph of its own digit or sign."""
    if len(c.sym) != 1:
        return printed
    if c.sym in "-\u2212\u207b\u208b":
        return printed[0] if printed[:1] in ("\u207b", "\u208b") else c.sym
    return table.get(c.sym, c.sym)


def _glyph_exponents(tokens: list[Token], out: list[Cell], at_text: bool) -> None:
    """ at Text the printed form of a letter's negative exponent counts (`x⁻¹` is not `x-1`;
    a `<sup>-1</sup>` is the glyph form). The sign and digits of one are glyph cells here; at Cased and Words
    the folded reading is read, where the forms are equal."""
    sup = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
    marked: dict[int, str] = {}
    for i in range(1, len(tokens) - 1):
        a, s, d = tokens[i - 1], tokens[i], tokens[i + 1]
        if not (a.cls == WORD and s.cls == SYM and s.canon == "-" and d.cls == QTY and d.canon.isdecimal()):
            continue
        if not (s.start == a.end and d.start == s.end):
            continue
        glyph = (
            (s.text == "\u207b" and d.text and all(ch in sup for ch in d.text))
            or ("sup" in s.markup and "sup" in d.markup)
        )
        if glyph:
            marked[i] = "\u207b"
            marked[i + 1] = d.canon
    exponent = _exact_exponents(tokens, sup)
    if exponent:
        for x, c in enumerate(out):
            if c.tok in exponent and c.kind in ("c", "n", "q", "z"):
                out[x] = c._replace(sym=_printed_cell(c, *exponent[c.tok]), kind="g", free=False, start=False)
    if not at_text:
        for x, c in enumerate(out):
            if c.sym == "\u207b" and c.kind in ("c", "n") and (
                tokens[c.tok].canon == "-"
                # (a formula's pieces share a token: a raised minus after a digit is a charge's)
                or (tokens[c.tok].cls == MATH and x and (out[x - 1].sym.isdigit() or out[x - 1].sym in sup))
            ):
                out[x] = c._replace(sym="-")  # Cased and Words read the folded sign
    if at_text:
        for x, c in enumerate(out):  # `12m²` is not `12m2` at Text: the printed exponent form 
            if c.kind == "u" and c.sym[:1] == "^" and c.sym[1:].lstrip("-").isdecimal() and tokens[
                c.tok
            ].cls == QTY \
                    and any(ch in sup for ch in tokens[c.tok].text):
                digits = "".join(sup[int(ch)] if ch.isdecimal() else ch for ch in c.sym[1:])
                out[x] = c._replace(sym="^" + digits)
    if not marked:
        return
    for x, c in enumerate(out):
        m = marked.get(c.tok)
        if m is None:
            continue
        if m == "\u207b":
            out[x] = c._replace(sym=m if at_text else "-", kind="g", between=True, free=False, start=False)
        elif at_text and c.sym.isdecimal():
            out[x] = c._replace(sym=sup[int(c.sym)], kind="g", between=True, start=False)


def _glyph_marks(pieces, tokens):
    """the page's raised digit written as glyphs (`Cases¹`) after a word that is no
    operand is a Mark, as `Cases<sup>1</sup>` is: the gold's plain digit meets it at the same price (one edit
    at Text, free from Cased on). An operand's exponent (`x² + y²`) stays what it is."""
    joined = []
    # the glyphs of one raised run (`Browser²⁴`, held whole by the reader) are one raised token, as
    # `<sup>24</sup>` is one Mark
    for i, t in pieces:
        if (joined and t.cls == SYM and _raised_run(t.text)
                and joined[-1][1].cls == SYM
                and joined[-1][1].end == t.start and all(ch in _SUPERSCRIPTS for ch in joined[-1][1].text)):
            joined[-1] = (
                joined[-1][0],
                dataclasses.replace(
                    joined[-1][1],
                    text=joined[-1][1].text + t.text,
                    canon=joined[-1][1].canon + t.canon,
                    end=t.end,
                ),
            )
        else:
            joined.append((i, t))
    pieces = joined
    # a math span's `$^1$` after a word is a Mark like the glyph ((e)); an operator beside it still makes
    # an exponent
    raised = _exponents(pieces, tokens, strict=True)
    out = []
    for x, (i, t) in enumerate(pieces):
        if (t.cls in (SYM, MARK) and _raised_run(t.text) and x > 0
                and pieces[x - 1][1].cls == WORD
                and not any((i, ch) in raised for ch in t.text) and t.cell == pieces[x - 1][1].cell):
            digits = "".join(str(_SUPERSCRIPTS.index(ch)) for ch in t.text)
            t = dataclasses.replace(t, cls=MARK, text=digits, canon=digits, markup=t.markup | {"sup"})
        elif (
            t.cls in (SYM, SPACE) and tokens[i].cls == MATH and tokens[i].text.startswith(("$^", "\\(^"))
            and _raised_glyph_run(pieces, x, i)
        ):
            # a math span that is only a raised glyph (`$^{\\ddagger}$`, a run of them: `$^{***}$`)
            # is the glyph's Mark like `<sup>‡</sup>`;: after a number too
            t = dataclasses.replace(t, cls=MARK) if t.cls == SYM else t
        out.append((i, t))
    return out
