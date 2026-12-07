"""Exponents in the chain's cells: reading a raised or glyph exponent with its operand, protecting an
exponent's sign, and the passes that mark them.
"""

from __future__ import annotations

import dataclasses

import regex

from ...math import quantity
from ..core import _SUPERSCRIPTS, Cell
from ...reading.reader import MARK, MATH, QTY, SPACE, SYM, WORD, Token
from .raised import MATH_LETTER_EXPONENT, raised_glyph_run, raised_run


def raised_exponent_pass(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], pieces: list,
) -> None:
    """Make an output operand's raised digits one unit with the operand, not a free mark.

    Edits `out` in place, and only for non-gold output under the `space_charged` and `quantity_spec` rules.
    """
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # a raised digit touches its operand, as a gold's glyph of the same exponent does
        raised = _exponents(pieces, tokens)
        for p, c in enumerate(out):
            if (c.tok, c.sym) in raised and p > 0 and c.kind in ("m", "d"):
                out[p] = Cell(c.sym, c.kind, c.tok, False, True, False, c.group, touch=c.kind == "d")
                out[p - 1] = out[p - 1]._replace(end=False)
        _bare_math_exponents(out, tokens, pieces)


def math_unit_exponents(out: list[Cell], tokens: list[Token]) -> None:
    """A listed unit with a signed one-digit exponent in a math span (`$kg^{-1}$`, `24 $h^{-1}$`) reads as the
    unit and exponent of the text `kg-1`, `24 h-1` and of `kg<sup>-1</sup>`: after a number the sign and the
    digit are the one exposed cell of the unit's exponent, alone the digit touches the code it follows. A run
    of two such units glued (`$M^{-1}s^{-1}$`, `M$^{-1}$s$^{-1}$`) reads as the run the gold writes
    (`M-1s-1`): each exponent is the signed cell the gold's reader makes of it."""
    found = _unit_exponents(out, tokens)
    for n, (w, x, _) in enumerate(found):
        in_run = (n > 0 and found[n - 1][1] + 2 == w) or (n + 1 < len(found) and found[n + 1][0] == x + 2)
        b, d = out[x], out[x + 1]
        if in_run:
            out[x + 1] = Cell("-" + d.sym, "q", d.tok, False, True, False, d.group)
        elif w < x and out[w].tok == b.tok:
            after_number = (
                w >= 2 and out[w - 1].sym == " " and out[w - 1].kind == "s" and out[w - 2].kind in ("n", "d")
                and all(c.kind in ("u", "p", "x") for c in out[w:x])
            )
            if after_number:
                out[x:x + 2] = [Cell("-" + d.sym, "q", b.tok, False, True, False, b.group)]
                return math_unit_exponents(out, tokens)
            out[x + 1] = d._replace(touch=True)


def _unit_exponents(out: list[Cell], tokens: list[Token]) -> list[tuple[int, int, str]]:
    """Find the signed one-digit exponents of a listed unit in a math span, as (start of the unit's letters,
    index of the sign, the unit). The letters stand in the span, or before a span that is only the raised
    exponent (`M$^{-1}$`), glued to it."""
    found = []
    for x in range(1, len(out) - 1):
        b, d = out[x], out[x + 1]
        if not (
            b.kind == "c" and b.sym in ("-", "\u2212") and d.kind == "n" and len(d.sym) == 1
            and d.sym.isdigit() and b.tok == d.tok and tokens[b.tok].cls == MATH and d.end
        ):
            continue
        w = x
        while (
            w > 0 and out[w - 1].tok == b.tok and out[w - 1].kind in ("c", "u", "p", "x")
            and out[w - 1].sym.isalpha()
        ):
            w -= 1
        if w == x and tokens[b.tok].text.lstrip("$ \\()").startswith("^"):
            while (
                w > 0 and out[w - 1].tok != b.tok and out[w - 1].kind in ("c", "u", "p", "x")
                and out[w - 1].sym.isalpha() and tokens[out[w - 1].tok].end == tokens[b.tok].start
            ):
                w -= 1
        word = "".join(c.sym for c in out[w:x])
        if word and word != "in" and word in quantity.UNITS:
            found.append((w, x, word))
    return found


def _bare_math_exponents(out: list[Cell], tokens: list[Token], pieces: list) -> None:
    """Make the raised digit of a math span that is only a letter with it (`$x^2$`) a digit of the word,
    as in `x<sup>2</sup>`. An operator beside the operand keeps it an exponent."""
    for tok in {c.tok for c in out if c.kind == "m"}:
        t = tokens[tok]
        if t.cls != MATH or not MATH_LETTER_EXPONENT.fullmatch(t.text):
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
    """Whether `pieces[j]` is an operator on the `before` side of an operand: a symbol in `_OPERATORS`,
    or an ASCII `-` with a blank on both sides. The caller passes `j` past any blank by the operand."""
    if not (0 <= j < len(pieces)) or pieces[j][1].cls != SYM:
        return False
    text = pieces[j][1].text
    if text in _OPERATORS:
        return True
    if text == "-":
        if pieces[j][1].markup & {"typo_dash", "folded_dash"}:  # a typographic dash is not an operator
            return False
        left, right = (j - 1, j + 1)
        return all(0 <= q < len(pieces) and pieces[q][1].cls == SPACE for q in (left, right))
    return False


def _exponents(pieces, tokens: list[Token], strict: bool = False) -> set[tuple[int, str]]:
    """Find the raised digits that are exponents, as (token index, glyph) pairs. A raised digit is an
    exponent anywhere in math, or on a word next to an operator, glued or one blank away. A raised digit
    run on any other word is a mark."""
    found: set[tuple[int, str]] = set()
    for x, (i, t) in enumerate(pieces):
        raised = (
            (t.cls == SYM and raised_run(t.text))
            or (t.cls == MARK and ("sup" in t.markup or t.text.isdigit()))
        )
        if not raised or x == 0 or pieces[x - 1][1].cls != WORD:
            continue
        # strict: the base must be in the same math span (`$x^2$`), not a word before a bare `$^1$`
        in_math = tokens[i].cls == MATH and (not strict or pieces[x - 1][0] == i)
        after = x + 1 + (x + 1 < len(pieces) and pieces[x + 1][1].cls == SPACE)
        w = x - 1
        bef = w - 1 - (w - 1 >= 0 and pieces[w - 1][1].cls == SPACE)
        if in_math or _operator_at(pieces, after, False) or _operator_at(pieces, bef, True):
            found.update((i, ch) for ch in t.text)
    return found


# Marker of a scientific-notation exponent, such as the `e` in `1e-5`
EXPONENT = regex.compile(r"(?<=\d)()[eE](?=[-+]?\d)")


_ROOTS = "\u221a\u221b\u221c"


def closing_bracket_base(tokens: list[Token], p: int, t: Token) -> bool:
    """Whether `t`, a glyph digit, stands directly on a closing bracket the text wrote (`Mg(OH)₂`, `(x)₂`): a
    count of the group, as after a letter. The bracket a root reads as (`\\sqrt{2}_5`) is no
    bracket of the text: a lowered digit after a root stays printed."""
    prev = tokens[p]
    if not (prev.cls == SYM and prev.text == ")" and prev.end == t.start):
        return False
    depth = 0
    for k in range(p, -1, -1):
        depth += (tokens[k].text == ")") - (tokens[k].text == "(")
        if depth == 0 and tokens[k].text == "(":
            return not (k and tokens[k - 1].text[-1:] in _ROOTS)
    return True


def exp_context(tokens: list[Token], i: int) -> bool:
    """Whether a hyphen (token `i`) after a unit reads as a unit exponent. That needs unit context: the unit
    is in a Quantity (after a Number) or in a run of 2+ units joined by a space, a middle dot or `/`.
    Elsewhere `X-d` is a code (`Room B-7`, a standalone `m-2`) and its hyphen an ordinary edit."""
    joiners = ("\u00b7", "\u22c5", "/")
    in_context = False
    if i >= 3:
        before, pw = tokens[i - 2], tokens[i - 3]
        if before.cls == SPACE or (before.cls == SYM and before.text in joiners):
            in_context = pw.cls == QTY or (pw.cls == WORD and pw.text in quantity.UNITS)
        elif before.cls == WORD or before.cls == SYM:
            return False  # a letter or symbol glued before the unit (`xm-2`) makes a word or code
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


def _exponent_run_follows(tokens: list[Token], j: int) -> bool:
    """Whether `tokens[j:]` is the next unit and its signed one-digit exponent of a run glued to the one
    before (`s-1` in `M-1s-1`): a listed unit, a hyphen and one digit, glued, so the exponent before it is
    no code."""
    if j + 2 >= len(tokens):
        return False
    u, s, d = tokens[j], tokens[j + 1], tokens[j + 2]
    if not (u.cls == WORD and u.text in quantity.UNITS and u.text != "in"):
        return False
    digit = d.canon.lstrip("-\u2212")
    return (
        s.cls == SYM and s.text in ("-", "\u2212") and s.start == u.end and d.cls == QTY and d.start == s.end
        and len(digit) == 1 and digit.isdigit()
        and not (j + 3 < len(tokens) and tokens[j + 3].start == d.end and tokens[j + 3].cls in (WORD, QTY))
    )


def protect_exponent_sign(tokens: list[Token], out: list[Cell]) -> None:
    """Protect the hyphen of a unit exponent sign, so no edit touches it. The sign is a listed unit in its
    exact spelling, then a hyphen and ONE digit ending the token (`m-2`, `A-2`, `pL-8`), since losing or
    adding it changes the value. Two digits (`A-12`), a letter after the digit (`PL-8W`), a word that is no
    unit (`x-2`), and two reserved units joined by a space (`W K-1`) stay ordinary hyphens."""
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
            if not _exponent_run_follows(tokens, i + 2):
                continue
        if i + 3 < len(tokens) and tokens[i + 2].cls == SYM and tokens[i + 2].text == "/" and tokens[
            i + 2
        ].start == nxt.end and not (
            tokens[i + 3].cls == WORD and tokens[i + 3].text in quantity.UNITS
        ):
            # a `/` after the digit separates units only when a listed unit follows (`m-2/s`); `T-1/E`
            # is a code
            continue
        if not exp_context(tokens, i):
            continue
        if (
            prev.text in quantity.RESERVED and i >= 3 and tokens[i - 2].cls == SPACE
            and tokens[i - 3].cls == WORD and tokens[i - 3].text in quantity.RESERVED
        ):
            continue
        out[x] = c._replace(kind="n")


# the symbols a raised or lowered digit after them has no operand to stand on: a hyphen, a slash, a point,
# a comma, a colon, a semicolon or an underscore is a separator (`iMyc-₂`), not a base (the raised-digit rule)
_SEPARATORS = frozenset("-/.,:;_\u2010\u2011")


def _separator(t: Token) -> bool:
    """Whether `t` is a separator written as such: a hyphen the page folded from a lowered or raised minus
    (`x₋₁`) or from a dash is no separator, and a raised or lowered symbol has no run to stand on."""
    folded = {"sup", "sub", "folded_dash", "typo_dash"}
    return t.cls == SYM and t.text in _SEPARATORS and not t.markup & folded


def _exact_exponents(
    tokens: list[Token], sup: str, flat: bool = False,
) -> dict[int, tuple[str, dict[str, str]]]:
    """Map the token index of each raised or lowered exponent on a number, symbol or closing bracket to its
    printed text and digit table. Such an exponent is printed exactly, never flattened, so its sign and
    digits stay exact cells. After a letter the exponent may flatten (`x⁻¹` reads as `x-1` at Cased and
    Words), which `glyph_exponents` handles. With `flat` (Cased and Words, either side), a run on a
    separator has no base and is left out: the raised-digit rule reads its digits as plain ones."""
    subs = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
    tables = {"sup": {str(d): g for d, g in enumerate(sup)}, "sub": {str(d): g for d, g in enumerate(subs)}}
    signs = {"sup": "\u207b", "sub": "\u208b"}
    found: dict[int, tuple[str, dict[str, str]]] = {}
    base: dict[int, Token] = {}  # the token that a run of raised or lowered glyphs stands on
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
                base[i] = root  # a bracket inside a raised run takes the run's base
            continue
        base[i] = root
        if root.cls == WORD:
            continue
        if root.cls == SYM and root.text == ")" and (
            all(ch in subs or ch == "\u208b" for ch in t.text) if glyph else form == "sub"
        ) and closing_bracket_base(tokens, next(k for k, u in enumerate(tokens) if u is root), t):
            continue  # a lowered digit after a closing bracket counts the group, as after a letter
        if flat and _separator(root):
            continue
        if root.cls == SPACE and not glyph:
            # after a blank a raised run has no base, so it is a call mark: `pas <sup>(2)</sup>` reads
            # like the inline `pas<sup>(2)</sup>`, and a gold's `(2)` meets it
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
    """The printed glyph of one cell of a raised or lowered run: the token's whole printed text when the
    cell stands for all of it, else the glyph of its own digit or sign."""
    if len(c.sym) != 1:
        return printed
    if c.sym in "-\u2212\u207b\u208b":
        return printed[0] if printed[:1] in ("\u207b", "\u208b") else c.sym
    return table.get(c.sym, c.sym)


def _plain_after_separator(tokens: list[Token], out: list[Cell], sup: str, exact: dict) -> None:
    """The raised-digit rule after a separator (`iMyc-₂`, `x/<sup>2</sup>`): the raised or lowered digits that
    `_exact_exponents` left out read as the plain digits they stand for, as after a letter. A run with a sign
    keeps its cells."""
    subs = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
    flat: set[int] = set()  # the tokens of the runs on a separator
    for i in range(1, len(tokens)):
        t = tokens[i]
        if i in exact or tokens[i - 1].end != t.start or not t.text:
            continue
        form = "sup" if "sup" in t.markup else "sub" if "sub" in t.markup else ""
        if t.cls == MATH:
            run = _LOWERED_MATH.fullmatch(t.text) is not None
        else:
            run = t.cls in (SYM, QTY) and (
                all(ch in sup or ch in subs for ch in t.text) or bool(form and t.canon.isdecimal())
            )
            # (the reader keeps one glyph of a raised run that is a word of its own: `x-¹²` is `¹2`)
            run = run or (t.cls == WORD and any(ch in sup for ch in t.text) and all(
                ch in sup or ch.isdecimal() for ch in t.text))
        root = tokens[i - 1]
        if run and (i - 1 in flat or _separator(root)):
            flat.add(i)
    for x, c in enumerate(out):
        if c.tok in flat and c.kind in ("c", "n", "q", "z", "d") and len(c.sym) == 1:
            glyphs = sup if c.sym in sup else subs
            digit = str(glyphs.index(c.sym)) if c.sym in glyphs else c.sym
            if digit.isdecimal():
                out[x] = c._replace(sym=digit, kind="n", up=True, free=False)


_LOWERED_MATH = regex.compile(r"(?:\$|\\\()_(?:\d+|\{\d+\})(?:\$|\\\))")


def glyph_exponents(tokens: list[Token], out: list[Cell], at_text: bool) -> None:
    """Turn the printed glyphs of raised or lowered exponents into glyph cells. At Text, the printed form of
    a letter's negative exponent counts (`x⁻¹` is not `x-1`, and `<sup>-1</sup>` is the glyph form). At
    Cased and Words the folded reading is used, where the two forms are equal."""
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
    exponent = _exact_exponents(tokens, sup, not at_text)
    if not at_text:
        _plain_after_separator(tokens, out, sup, exponent)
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
        for x, c in enumerate(out):  # at Text, `12m²` is not `12m2`: keep the printed exponent form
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


def glyph_marks(pieces, tokens):
    """Turn a page's raised digits written as glyphs (`Cases¹`) after a word that is no operand into a mark,
    as `Cases<sup>1</sup>` is. A gold's plain digit meets it at the same price (one edit at Text, free from
    Cased on). An operand's exponent (`x² + y²`) stays as it is."""
    joined = []
    # the glyphs of one raised run (`Browser²⁴`, held whole by the reader) form one token, as
    # `<sup>24</sup>` does
    for i, t in pieces:
        if (joined and t.cls == SYM and raised_run(t.text)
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
    # a math span's `$^1$` after a word is a mark like a glyph; an operator beside it still makes an exponent
    raised = _exponents(pieces, tokens, strict=True)
    out = []
    for x, (i, t) in enumerate(pieces):
        if (t.cls in (SYM, MARK) and raised_run(t.text) and x > 0
                and pieces[x - 1][1].cls == WORD
                and not any((i, ch) in raised for ch in t.text) and t.cell == pieces[x - 1][1].cell):
            digits = "".join(str(_SUPERSCRIPTS.index(ch)) for ch in t.text)
            t = dataclasses.replace(t, cls=MARK, text=digits, canon=digits, markup=t.markup | {"sup"})
        elif (
            t.cls in (SYM, SPACE) and tokens[i].cls == MATH and tokens[i].text.startswith(("$^", "\\(^"))
            and raised_glyph_run(pieces, x, i)
        ):
            # a math span that is only a raised glyph (`$^{\\ddagger}$`, or a run such as `$^{***}$`)
            # is a mark like `<sup>‡</sup>`, after a number too
            t = dataclasses.replace(t, cls=MARK) if t.cls == SYM else t
        out.append((i, t))
    return out


def unit_exponent_letters(out: list[Cell]) -> None:
    """Marks the unit letters before an exponent's `^` cell (`m²`) as `exp`."""
    for x in range(1, len(out)):
        if out[x].kind == "u" and out[x].sym[:1] == "^":
            y = x - 1
            while y >= 0 and out[y].kind == "u" and out[y].sym[:1] != "^":
                out[y] = out[y]._replace(exp=True)
                y -= 1
