"""Units in the chain's cells: unit candidates and unit words, signs and currency, and digit-run
cells. Quantity emission and quantity protection live in `quantities.py`, which imports from this
module.
"""

from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...math import mathread, quantity
from ...reading import reader
from ...reading.reader import linescan
from ..core import _SUBSCRIPTS, _SUPERSCRIPTS, Cell, reader_rules
from ...reading.reader import BREAK, MARK, MATH, QTY, SPACE, SYM, WORD, Token


def digit_run_cells(out: list[Cell], tokens: list[Token], rules: frozenset[str]) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space
    class; no Number forms across a seam."""
    if "digit_runs" in rules:
        _fix_digit_gaps(out)
        # B: no Number forms across a seam: the seam that would be a group's blank (`1`|`000`) is no
        # blank of a gold group (`group_seam`: a Number claim, or a gold grouped by a no-break or thin space;
        # a Text claim's ASCII space never groups, so a cell seam is its blank, O3/R2 item 6)
        for x, c in enumerate(out):
            if "group_seam" in rules and c.seam and c.kind == "n" and _group_seam(tokens, c.tok):
                out[x] = c._replace(sym="\u2423")
        if "quantity_spec" in rules:
            # D: the blank of a digit group is one cell on both sides (the gold's was exact before a decimal:
            # `12\xa0345,5` was not its own match)
            for x in range(1, len(out) - 1):
                if (
                    out[x].kind == "e"
                    and out[x].sym == " "
                    and tokens[out[x].tok].cls == SPACE
                    and out[x - 1].kind == out[x + 1].kind == "n"
                    and out[x - 1].tok != out[x + 1].tok
                ):
                    out[x] = out[x]._replace(kind="n")
        if "quantity_spec" in rules:
            # D/S4: the separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at
            # every point: a change is free
            for x, c in enumerate(out):
                if c.kind == "n" and c.sym in ("\u2009", "\u202f", "\u00a0"):
                    out[x] = c._replace(sym=" ")


_GROUP_HEAD = regex.compile(r"(?:^|\D)\d{1,3}$")


def _group_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` between two cells sits where a digit group's blank would: 1-3 digits before,
    exactly three after."""
    before, after = tokens[i - 1], tokens[i + 1]
    return bool(_GROUP_HEAD.search(before.canon) and regex.fullmatch(r"\d{3}", after.canon))


_UNIT_DOTS = "\u00b7\u2219\u22c5"


_UNIT_OPERATORS = "/" + _UNIT_DOTS


_MATH_RAISED_DIGITS = regex.compile(
    r"(?:\$|\\\()\s*\^\s*(?:\{\s*\{?\s*\d{1,2}\s*\}?\s*\}|\d{1,2})\s*(?:\$|\\\))"
)


def _multi_reserved(word: str) -> bool:
    """A reserved word of two letters or more (`MA`, `PA`, `ET`, `das`): a word that is also a unit symbol but
    no one-letter SI unit (`m`, `K`, `W`, `s`), whose exponent is the unit's wherever it stands."""
    return len(word) > 1 and quantity.reserved(word)


def _unit_context(tokens: list[Token], i: int) -> bool:
    """Whether the word `i` stands in a unit context: glued after a unit operator, or after a number (glued
    or across one blank)."""
    if i == 0:
        return False
    prev = tokens[i - 1]
    if prev.end == tokens[i].start:
        return (prev.cls == SYM and prev.text in _UNIT_OPERATORS) or prev.cls == QTY
    return prev.cls == SPACE and i > 1 and tokens[i - 2].cls == QTY


def exp_unit(tokens: list[Token], i: int) -> bool:
    """ a word that is an exact unit spelling and carries its exponent (`m²`, or after a unit
    operator `K-1`, `K⁻¹`) is that unit: its letters are exact at every level, a case change is no edit."""
    t = tokens[i]
    if t.cls != WORD or quantity.identity(t.text, fold=False) is None:
        return False
    nxt = tokens[i + 1] if i + 1 < len(tokens) and tokens[i + 1].start == t.end else None
    if (
        nxt is not None and nxt.cls == SPACE and i + 2 < len(tokens)
        and tokens[i + 2].cls == MATH and tokens[i + 2].start == nxt.end
        and _MATH_RAISED_DIGITS.fullmatch(tokens[i + 2].text)
    ):
        nxt = tokens[i + 2]  # `kg/m $^{2}$`: a span of only the exponent, a blank after the unit
    # a reserved word of two letters or more (`MA<sup>6</sup>`, `MA⁶`, `MA$^{6}$`) is a unit only after a unit
    # operator or a number, elsewhere a word with a footnote digit
    bound = not _multi_reserved(t.text) or _unit_context(tokens, i)
    if nxt is not None and nxt.cls == MARK and nxt.text.isdigit() and len(nxt.text) <= 2:
        return bound  # `m<sup>2</sup>`: the exponent as markup is the exponent of `m²`
    if nxt is not None and nxt.cls == MATH and _MATH_RAISED_DIGITS.fullmatch(nxt.text):
        return bound  # `m$^2$`: the exponent in math is the exponent of `m²`
    if nxt is None or nxt.cls != SYM:
        return False
    if nxt.text in quantity._SUP_GLYPHS:
        return bound  # `m²`
    after = tokens[i + 2] if i + 2 < len(tokens) and tokens[i + 2].start == nxt.end else None
    negative = after is not None and after.cls == QTY and (
        (nxt.text in "-\u2212\u207b" and after.canon[:1] in "-\u2212" and len(after.canon) == 2)
        or (nxt.text == "\u207b" and after.canon.isdigit())
    )
    prev = tokens[i - 1] if i > 0 and tokens[i - 1].end == t.start else None
    # `·K-1`, `·K⁻¹`
    return bool(negative and prev is not None and prev.cls == SYM and prev.text in _UNIT_DOTS)


def math_exp_unit(pieces, x: int, tokens: list[Token]) -> bool:
    """`exp_unit` for a word inside a math span (`$\\text{m}^2$`, `$W/m^2$`): an exact unit spelling whose
    raised digits follow it in the span is that unit, as `m²` is."""
    i, t = pieces[x]
    if t.cls != WORD or tokens[i].cls != MATH or quantity.identity(t.text, fold=False) is None:
        return False
    if x + 1 >= len(pieces):
        return False
    b = x - 1
    while b >= 0 and pieces[b][0] == i and pieces[b][1].cls == SPACE and "mathblank" in pieces[b][1].markup:
        b -= 1  # the blanks the span's reading puts between its parts
    if _multi_reserved(t.text) and not (
        b >= 0 and pieces[b][0] == i and pieces[b][1].cls == SYM and pieces[b][1].text in _UNIT_OPERATORS
    ):
        return False  # a reserved word is a unit only after a unit operator
    j, nxt = pieces[x + 1]
    if j == i and nxt.start == t.end and nxt.cls == SYM and nxt.text in quantity._SUP_GLYPHS:
        return True
    # `kg\\cdot m^{-3}`: a signed exponent after a unit operator, as `kg\u00b7m-3` reads
    def after(y: int) -> int:
        while y < len(pieces) and pieces[y][0] == i and pieces[y][1].cls == SPACE:
            if "mathblank" not in pieces[y][1].markup:
                break
            y += 1
        return y

    y = after(x + 1)
    z = after(y + 1)
    return bool(
        y < len(pieces) and z < len(pieces) and pieces[y][0] == i and pieces[z][0] == i
        and pieces[y][1].cls == SYM and pieces[y][1].text in "-\u2212\u207b"
        and b >= 0 and pieces[b][0] == i and pieces[b][1].cls == SYM and pieces[b][1].text in _UNIT_DOTS
        and pieces[z][1].cls == QTY and len(pieces[z][1].canon) == 2 and pieces[z][1].canon[:1] in "-\u2212"
    )


def _raised_after_unit(tokens: list[Token], i: int) -> bool:
    """Whether the math span `i` follows (glued or across one blank) a word that binds its exponent."""
    j = i - 1
    if j >= 0 and tokens[j].cls == SPACE:
        j -= 1
    return j >= 0 and tokens[j].cls == WORD and exp_unit(tokens, j)


def unit_word(pieces, x: int, fold: bool) -> tuple[str, str] | None:
    """ a word written after a number, across one plain space, that names a unit is also read
    as that
    unit: the unit it names (an exact member of U; at Words a unique case-fold of one) and the kind of its
    cells, `p` for a reserved form, `x` for any other unit; both stay a word too, equal to their own
    letters."""
    t = pieces[x][1]
    k = x - 1
    if k >= 0 and pieces[k][1].cls == SPACE and len(pieces[k][1].text) == 1 and pieces[k][1].text.isspace():
        k -= 1
    if k < 0 or pieces[k][1].cls != QTY or not pieces[k][1].canon[-1:].isdigit():
        return None
    num = pieces[k][1]
    if "sup" in num.markup:
        # the exponent of a unit: the word after it is the next unit, never a suffix (spec section 2.6)
        return None
    if k >= 1:
        before = pieces[k - 1][1]
        # the dash of `M-1s` or `XR-1020V` follows a word (a unit it signs, or a code) whose letters are glued
        # to the number; after a number it is a range's (`1-2 kg`), and a spaced unit (`goals-20 min`) binds
        # by its own spelling
        range_dash = (
            k >= 2 and pieces[k - 2][1].cls == QTY and pieces[k - 2][1].end == before.start
        )
        if before.end == num.start and (
            before.cls == WORD and before.text in quantity.UNITS
            or before.cls == SYM and before.text in "-\u2212" and not range_dash and t.start == num.end
        ):
            return None  # `M-1s`: the number is the exponent of the unit before it
    ident = quantity.identity(t.text, fold=fold)
    if ident is None:
        return None
    return ident, ("p" if quantity.reserved(ident) else "x")


def math_pm(tokens: list[Token], i: int) -> bool:
    """Row 12: a math span that is only a plus-minus (`$\\pm$`) glued to the digit after it reads as the
    glyph, and is that number's Sign as the literal `\u00b17` is (; spec: a math command is its
    glyph)."""
    t = tokens[i]
    return (
        t.cls == MATH
        and t.canon == "\u00b1"
        and i + 1 < len(tokens)
        and tokens[i + 1].cls == QTY
        and tokens[i + 1].start == t.end
        and tokens[i + 1].canon[:1].isdigit()
    )


_SEPARATORS = frozenset("-,.:;\u2010\u2011\u3001")


def _fix_digit_gaps(out: list[Cell]) -> None:
    """What stands between two digit cells splits the digits of a number (`1 2`, `4- 2`, `1, 240`): a space, a
    break, or two or more of those and separators are exact, neither inserted nor deleted for free. One
    separator alone (`1-2`, `1,240`) stays an ordinary cell, so a hyphen and a space still replace each
    other."""
    n, x = len(out), 0
    while x < n:
        # a `<sup>` digit is no digit of a number (`m³ 7`)
        if out[x].kind not in ("d", "n") or (out[x].kind == "d" and out[x].free):
            x += 1
            continue
        y = x + 1
        while y < n and (out[y].kind in ("s", "b") or (out[y].kind == "c" and out[y].sym in _SEPARATORS)):
            y += 1
        if y < n and out[y].kind in ("d", "n") and y > x + 1:
            gap = range(x + 1, y)
            if any(out[z].kind == "b" and out[z].block for z in gap):
                # a block break (not a <br> or a line of one block) ends a number's context:
                # the symbols before it are not the gap of digits that open the next block
                # (`$5.00 ...` then a paragraph `1,000`)
                x = max(y, x + 1)
                continue
            if (
                len(gap) == 2 and out[x + 1].kind == "c" and out[x + 1].sym == "."
                and out[x + 2].kind in ("s", "b")
            ):
                # RC: a period and its blank end a sentence (`863. 18`), they do not split one number's digits
                x = max(y, x + 1)
                continue
            if (
                len(gap) == 2 and out[x + 1].sym in "-\u2010\u2011" and out[x + 1].kind in ("c", "n")
                and out[x + 2].kind in ("b", "s") and not out[x + 2].block
                and out[x].tok + 1 == out[x + 1].tok
            ):
                # O7: a hyphen glued to digits and a line break before more digits are a Wrap whose halves
                # join: the hyphen stays, the break is free (`90-<br>95%`, a gold's `90-` and `95%`)
                out[x + 1] = out[x + 1]._replace(kind="n", free=False)
                # (the blank that a page keeps for the line break, `90- 95%`, is that break's join)
                out[x + 2] = out[x + 2]._replace(kind="b")
                x = max(y, x + 1)
                continue
            if (
                len(gap) >= 2 or out[x + 1].kind in ("s", "b")
                or (
                    out[x].kind == out[y].kind == "n" and out[x].tok != out[y].tok
                    and out[x + 1].sym in (",", ":", ";", "\u3001")
                )
            ):
                for z in gap:
                    sym = " " if out[z].kind in ("s", "b") else out[z].sym
                    out[z] = out[z]._replace(sym=sym, kind="n", free=False)
        x = max(y, x + 1)


def between_digits(tokens: list[Token], i: int) -> bool:
    """A Mark whose neighbours are numbers (with at most one space after it): `12[3] 4`, `12[3]4`."""
    a = tokens[i - 1] if i > 0 else None
    j = i + 1
    if j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    b = tokens[j] if j < len(tokens) else None
    return bool(
        a and b and a.cls == QTY and b.cls == QTY and a.canon[-1:].isdigit() and b.canon[:1].isdigit()
    )


def signed_after_unit(tokens: list[Token], i: int) -> bool:
    t = tokens[i]
    if not (t.cls == SPACE and len(t.text) == 1 and t.text.isspace()) or i == 0 or i + 1 >= len(tokens):
        return False
    a, b = tokens[i - 1], tokens[i + 1]
    unit = (a.cls == WORD and a.text in quantity.UNITS) or (a.cls == QTY and a.canon[-1:].isalpha())
    return unit and b.cls == QTY and b.canon[:1] in ("-", "\u2212")


def split_currency(num: str) -> tuple[str, str, str] | None:
    """A number written with a currency sign before it cut into the sign (with any sign before it), the blank
    after it ("" when glued) and the number: `$ 45` -> `$`, ` `, `45`; None when there is no currency sign."""
    k = 0
    while k < len(num) and not num[k].isdigit() and num[k] != ".":
        k += 1
    lead = num[:k]
    sign = "".join(c for c in lead if not c.isspace())
    if (
        not any(unicodedata.category(c) == "Sc" for c in lead)
        and sign.strip("+-\u2212\u00b1") not in quantity.ISO4217
    ):
        # (spec v1.5 D13: an ISO 4217 code is a currency sign too, a sign beside it as for a symbol, W3m)
        return None
    return sign, " " if len(sign) < len(lead) else "", num[k:]


def _math_quantity(tokens: list[Token], i: int, reading: str):
    """Spec v1.5 D17, the one Quantity binding law (`reader._spec_spaced_end`, through the shared scanner) for
    a Number whatever
    its source: when the reading of the math span at `i` ends in a Number and a currency sign follows it after
    one blank (NBSP included) or none, the scanner reads the two as one Quantity. Returns (the tokens of the
    reading with that Quantity, the count of source tokens consumed), or None. A Code that ends in a digit is
    no Number: the scanner does not bind it."""
    j = i + 1
    # W2a: a source newline is a Space here too (a <br> is a Break token)
    blank = tokens[j].text if j < len(tokens) and tokens[j].cls == SPACE and len(tokens[j].text) == 1 else ""
    j += bool(blank)
    # W3: a code binds as a sign does
    code = (
        j < len(tokens) and tokens[j].cls == WORD and tokens[j].text in quantity.ISO4217
        and tokens[j].text.isupper()
    )
    if not (
        code or (
            j < len(tokens) and tokens[j].cls == SYM and len(tokens[j].text) == 1
            and unicodedata.category(tokens[j].text) == "Sc"
        )
    ):
        return None
    follow = "".join(u.text for u in tokens[j + 1 : j + 3])[:2]
    line = reading + blank + tokens[j].text + follow
    read = list(reader.tokenize(line, rules=reader_rules()))
    stop = len(reading) + len(blank) + len(tokens[j].text)
    for n, u in enumerate(read):
        if u.cls == QTY and u.start < len(reading) <= stop <= u.end:
            return read[: n + 1], j + 1 - i
    return None


def expanded(tokens: list[Token]):
    """(index, token) pairs, a `Math` token replaced by the tokens of its text reading, each with the math
    token's index: math reads as words, quantities and symbols as the text around it does."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.cls == MATH:
            reading = mathread.exponents(t.text, t.canon)
            if _MATH_RAISED_DIGITS.fullmatch(t.text) and _raised_after_unit(tokens, i):
                # a span that is only an exponent (`$ ^{{2}} $`) right after a unit is that unit's exponent
                reading = "".join(_SUPERSCRIPTS[int(d)] for d in regex.findall(r"\d", t.text))
            read, used = list(reader.tokenize(reading, rules=reader_rules() | {"math_reading"})), 1
            if (bound := _math_quantity(tokens, i, reading)) is not None:
                read, used = bound
            if (used == 1 and len(read) == 1 and read[0].cls == SYM and read[0].canon in ("-", "+")
                    and i + 1 < len(tokens)
                    and tokens[i + 1].cls == QTY and tokens[i + 1].start == t.end
                    and tokens[i + 1].canon[:1].isdigit()):
                # (8): a math span that is only a sign, glued to a number, is that number's sign (`$-$11`
                # is `-11`)
                q = tokens[i + 1]
                yield i, dataclasses.replace(
                    q, text=read[0].canon + q.text, canon=read[0].canon + q.canon, start=t.start, cell=t.cell,
                )
                i += 2
                continue
            if (
                used == 1 and len(read) == 1 and read[0].cls == WORD and i + 1 < len(tokens)
                and tokens[i + 1].cls == WORD and tokens[i + 1].start == t.end
                and not tokens[i + 1].math
            ):
                # a math symbol glued to the letters after it is one word, as `$\mu L$` is (`200 $\mu$L` is
                # `200 μL`)
                w = tokens[i + 1]
                yield i, dataclasses.replace(
                    read[0], text=read[0].text + w.text, canon=read[0].canon + w.canon, start=t.start,
                    end=w.end, cell=t.cell,
                )
                i += 2
                continue
            prev = None
            anchor = (
                tokens[i - 1].end if i > 0 and tokens[i - 1].end == t.start
                and tokens[i - 1].cls in (WORD, QTY) else None
            )
            for u in read:
                if anchor is not None:
                    if u.cls == SYM and u.text and all(ch in _SUBSCRIPTS for ch in u.text):
                        # `_{2}` glued after a letter is the subscript digit ₂, as `<sub>2</sub>`
                        # is (`H$_{2}$O` is `H₂O`)
                        u = dataclasses.replace(u, start=anchor, end=anchor + len(u.text))
                        anchor = u.end
                    else:
                        anchor = None
                if (
                    prev is not None and prev.cls not in (SPACE, BREAK)
                    and u.cls not in (SPACE, BREAK)
                    and not (set(prev.text[-1:] + u.text[:1]) & set(_SUPERSCRIPTS + _SUBSCRIPTS))
                ):
                    # a blank in a math span's reading is no content: a free blank between its
                    # tokens
                    yield i, dataclasses.replace(
                        u, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), cell=t.cell,
                    )
                yield i, dataclasses.replace(
                    u, cell=t.cell, markup=u.markup | {"mathblank"} if u.cls == SPACE else u.markup,
                )
                prev = u
            i += used
        else:
            yield i, t
            i += 1


def binary_pm(tokens: list[Token], j: int) -> bool:
    """Whether token `j` is a ± or ∓ operator between two Numbers (each side a Quantity, blanks aside)."""
    if not (0 <= j < len(tokens)) or tokens[j].cls != SYM or tokens[j].text not in ("\u00b1", "\u2213"):
        return False
    a = j - 1
    while a >= 0 and tokens[a].cls == SPACE:
        a -= 1
    b = j + 1
    while b < len(tokens) and tokens[b].cls == SPACE:
        b += 1
    return (
        a >= 0 and b < len(tokens) and tokens[a].cls == QTY and tokens[b].cls == QTY
        and tokens[b].text[:1].isdigit()
    )


# `mark_glue` only needs to try prefixes up to the longest known unit. Longer
# prefixes cannot equal any member of `quantity.UNITS`.
_MAX_UNIT_LENGTH = max(map(len, quantity.UNITS), default=0)


def unit_character_words(tokens: list[Token], out: list[Cell]) -> None:
    """Spec (guard): a word after a number that starts with a reserved unit character is that word,
    not the unit plus letters (`5 Ωm` is not `5 Ω`): its letters are never inserted or deleted."""
    for x, c in enumerate(out):
        t = tokens[c.tok]
        if (
            c.kind != "c" or t.cls != WORD or len(t.text) < 2 or t.text[0].isascii()
            or not quantity.reserved(t.text[0])
        ):
            continue
        j = c.tok - 1
        if j >= 0 and tokens[j].cls == SPACE:
            j -= 1
        if j >= 0 and tokens[j].cls == QTY and tokens[j].canon[-1:].isdecimal():
            out[x] = c._replace(glue=True)


def mark_glue(out: list[Cell], tokens: list[Token] | None = None, fold: bool = False) -> None:
    """Spec §4 (Q37-Q38): a letter cell directly next to a digit cell of a number or word is glued to it, and
    an edit of it (insertion, deletion, substitution) costs infinity, so `40` is not `40a` nor `Total40`'s
    digits and `2023` is not `FY2023`. A cell of an unspaced script is exempt, and so is any cell not directly
    adjacent: a space or a mark between them keeps the ordinary cost."""
    digits = ("d", "n")
    for x, c in enumerate(out):
        if c.kind != "c" or not c.sym.isalpha() or reader.script_class(c.sym[0]) != reader.SPACED:
            continue
        before = x > 0 and out[x - 1].kind in digits
        after = x + 1 < len(out) and out[x + 1].kind in digits
        if before or after:
            op = before and after
            if op and c.sym in "xX" and out[x - 1].sym == "0" and (x < 2 or out[x - 2].kind not in digits):
                tail = ""  # `0x1F` is a hex number, one value: its x is no operator
                for d in out[x + 1 :]:
                    if d.kind not in ("d", "y", "n", "c") or len(d.sym) != 1 or not d.sym.isalnum():
                        break
                    tail += d.sym
                op = not (tail and all(ch in "0123456789abcdefABCDEF" for ch in tail))
            out[x] = c._replace(glue=True, touch=True, between=op)
    # the letters of a word after its digits are a unit candidate's letters: kind `y`. `run` is the `y` cells
    # directly before x in one token, grown one cell at a time (a long glued word stays linear); past the
    # longest unit it is no unit, so only its length and first letters are kept
    tails: dict[int, str] = {}
    run, run_len, run_tok = "", 0, -1
    for x in range(1, len(out)):
        c, p = out[x], out[x - 1]
        if p.kind == "y":
            if run_len == 0 or p.tok != run_tok:
                run, run_len, run_tok = "", 0, p.tok
            run_len += 1
            if run_len <= _MAX_UNIT_LENGTH:
                run += p.sym
        else:
            run, run_len = "", 0
        if (
            tokens is not None and tokens[c.tok].cls == WORD
            and linescan._IDENTIFIER.fullmatch(tokens[c.tok].canon)
        ):
            # spec C4: `4K` and `0x1F` are Codes, their letters no unit candidate (roles are classified before
            # the fold)
            continue
        if c.kind == "c" and c.sym.isalpha() and c.tok == p.tok and p.kind in ("d", "y"):
            mine = run_len > 0 and run_tok == c.tok
            n_run, run_mine = (run_len, run) if mine else (0, "")
            if c.tok not in tails:
                tails[c.tok] = _letter_tail(tokens, c)
            tail = tails[c.tok]
            # (a letter glued after a Quantity's multi-letter unit spelling, `1990kgx`, stays glued: F8;
            # `7CD`/`7KG` are Code letters: a one-letter unit before more letters is no Quantity,)
            # #: only the digit run and the letter touching it are protected; a
            # later letter of a word that is no unit is an ordinary edit
            later = (
                p.kind == "y" and tail not in quantity.UNITS
                and not any(
                    tail[:n] in quantity.UNITS for n in range(2, min(n_run, _MAX_UNIT_LENGTH) + 1)
                )
            )
            # a letter glued to a number's digits is never edited;: a later letter glued
            # to letters that are no listed unit is the word's, `between` marks it insertable
            out[x] = c._replace(
                kind="y",
                glue=not later,
                touch=p.kind == "d" or p.kind == "n",
                between=(p.kind == "y" and (n_run > _MAX_UNIT_LENGTH or run_mine not in quantity.UNITS))
                or (p.kind in ("d", "n") and len(tail) == 1 and tail not in quantity.UNITS),
            )
    if fold and tokens is not None:
        _fold_unit_case(out, tokens)


def _letter_tail(tokens: list[Token] | None, c: Cell) -> str:
    """The letters of c's token after its digits (`P` of `0P`): what the Number would be read as a unit of."""
    if tokens is None:
        return ""
    m = regex.search(r"\p{L}+$", tokens[c.tok].text)
    # (no letters, or the operator `x`: read as a role, never as a plain letter)
    return "m" if m is None or m.group().lower() == "x" else m.group()


def _fold_unit_case(out: list[Cell], tokens: list[Token]) -> None:
    """at Words, a number glued to letters that are no exact unit (`30BQ`): the letters fold
    to the unit identity when exactly one member of U has their case fold and no reserved form does
    (`quantity.identity`), so they are that unit's letters (`30Bq`); otherwise they are a plain word's, which
    is never a unit's letters (`30AB` is not `30ab`, whose fold is ambiguous). The cells of such a word keep
    `words` set: the flag of letters read as a word."""
    x = 0
    while x < len(out):
        if out[x].kind != "y":
            x += 1
            continue
        y = x
        while y < len(out) and out[y].kind == "y" and out[y].tok == out[x].tok:
            y += 1
        t = tokens[out[x].tok]
        tail = regex.search(r"[^\W\d_]+$", t.text) if t.cls == WORD else None
        k = out[x].tok
        if (
            tail is not None and k + 2 < len(tokens) and tokens[k + 1].cls == SYM
            and tokens[k + 1].text in ("-", "\u2212") and tokens[k + 1].start == t.end
            and tokens[k + 2].cls == QTY and tokens[k + 2].start == tokens[k + 1].end
        ):
            # H2: the letters of a word whose code goes on after a hyphen and digits (`5DAC-5618`) are no
            # unit's letters, as in `5DAC5618`
            tail = None
        if tail is not None and len(tail.group()) == y - x and t.text[:1].isalpha():
            # a code (`SI2C`, `AB4F8`, `H2a`) has no unit's letters to fold: its letters keep the case fold of
            # a word's
            pass
        elif tail is not None and len(tail.group()) == y - x:
            ident = quantity.identity(tail.group(), fold=True)
            if ident is not None and len(ident) == y - x:
                for j in range(x, y):
                    out[j] = out[j]._replace(sym=ident[j - x])
            else:
                for j in range(x, y):
                    out[j] = out[j]._replace(words=True)
        x = y

