"""The cells of the chain's distance: one symbol per grapheme cluster, atomic quantity, space, break or wrap
of a token list, read at a point.

`cells` builds them in two stages. First an emitter per class of token (a space, an atomic quantity, any other
token) puts its cells in reading order. Then the post-passes run in a fixed order, each a function of the
cells and the tokens: raised exponents, formula signs, mixed numbers, quantity protection, raised-mark
contact, dash and code flags, phrase-script starts, digit runs, combining-mark rejoin, fullwidth blanks, gold
word bundles, affiliation marks. The order is part of the contract (a later pass reads what an earlier one
set). Every rule read is a named rule of `chain.CHAIN_RULES`, read where the rule acts. `chain.cells` is
this function.
"""
from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...math import quantity
from ..core import _SUBSCRIPTS, _SUPERSCRIPTS, CASED, POINTS, RANK, TEXT, WORDS, Cell, rules_now
from ...reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from .raised import _free_raised_blanks, _no_alnum_or_raised, _raised_mark_touch, _raised_run, _sup_digits
from .exponents import _EXPONENT, _glyph_marks, _raised_exponent_pass
from .units import (
    _after_glued_pm,
    _between_digits,
    _decade,
    _digit_run_cells,
    _exp_unit,
    _math_exp_unit,
    _expanded,
    _glyph_after_integer,
    _math_pm,
    _number_cells,
    _quantity_protection,
    _signed_after_unit,
    _signed_starts,
    _split_currency,
    _split_unit,
    _unit_word,
    _written_after,
)
from .roles import _inside_word
from .spacing import (
    _affiliation_marks_free,
    _colspan,
    _combining_blanks,
    _fullwidth_blanks,
    _gold_line_wrap,
    _gold_math_blanks,
    _gold_wrap_rules,
    _hyphen_seam,
    _mixed_seams,
    _rejoin_combining_marks,
    _seam_break,
    _seams,
    _space_cells,
    _underscore_runs,
)
from .words import (
    _dash_and_code_flags,
    _gold_word_bundles,
    _isotope_mass,
    _lower,
    _phrase_script_starts,
    _symbol_cells,
)
from .lists import _bracket_context, _math_brackets, _split_lists


def _lowercase_code_after(tokens: list[Token], i: int) -> tuple[Token, tuple[int, ...]] | None:
    """Signed v1.5k: at Words the letters of an ISO 4217 code fold with the rest, so a bare number followed by
    a lowercase code (`30 usd`) is the quantity `30 USD`: the merged token and the indices it takes over."""
    t = tokens[i]
    num = t.canon.lstrip("+-\u2212\u00b1")
    if not num or not num[-1].isdigit():
        return None
    if any(c.isalpha() or unicodedata.category(c) == "Sc" for c in t.canon):
        return None
    j = i + 1
    gap = ""
    if j < len(tokens) and tokens[j].cls == SPACE and tokens[j].text in (" ", "\u00a0"):
        gap, j = tokens[j].text, j + 1
    if j >= len(tokens) or tokens[j].cls != WORD:
        return None
    w = tokens[j]
    if len(w.text) != 3 or not w.text.islower() or w.text.upper() not in quantity.ISO4217:
        return None
    gap2 = j + 1 < len(tokens) and tokens[j + 1].cls == SPACE and tokens[j + 1].text in (" ", "\u00a0")
    after = j + 1 + gap2
    if after < len(tokens) and tokens[after].cls == QTY:
        return None  # `8386 usd 2`: the code is the prefix of the number after it, as `8386 USD 2` reads
    code = w.text.upper()
    sign = t.canon[: len(t.canon) - len(num)]
    merged = dataclasses.replace(t, text=t.text + gap + code, canon=sign + code + num, end=w.end)
    return merged, tuple(range(i + 1, j + 1))


def cells(
    tokens: list[Token],
    point: str,
    *,
    gold: bool,
    rules: frozenset[str] | None = None,
    keep_marks: bool = False,
    free_marks: bool = False,
) -> list[Cell]:
    """The cells of `tokens` read at `point`, as the gold (`gold`) or as the output."""
    if point not in RANK:
        raise ValueError(f"unknown point {point!r}; known: {POINTS}")
    rules = rules_now() if rules is None else rules
    r = RANK[point]
    cased, text = r >= RANK[CASED], r >= RANK[TEXT]
    out: list[Cell] = []
    group, seen = 0, None  # the cell group changes where content moves from one table cell to another
    pieces = list(_expanded(tokens))
    if gold and "space_charged" in rules and "quantity_spec" in rules:
        pieces = _gold_math_blanks(pieces)
    if "space_charged" in rules:
        pieces = _underscore_runs(pieces)
        if cased:
            # (at Text the blank is a counted edit and the pieces stay apart)
            pieces = _combining_blanks(pieces)
    if not gold and "space_charged" in rules and "quantity_spec" in rules and not keep_marks:
        pieces = _glyph_marks(pieces, tokens)
    inside = _bracket_context(tokens) if "quantity_spec" in rules else None
    if inside is not None:
        inside = _math_brackets(inside, pieces)
        pieces = list(_split_lists(tokens, pieces, inside))
    signed: list[int] = []  # cells that follow a formula's sign: a window does not start at them
    mixed: list[int] = []  # the implied boundary cells of a mixed number written with a fraction glyph
    skip: set[int] = set()  # tokens a lowercase ISO code merged into the quantity before them
    for x, (i, t) in enumerate(pieces):
        if i in skip:
            continue
        if r >= RANK[WORDS] and "quantity_spec" in rules and t.cls == QTY:
            merged = _lowercase_code_after(tokens, i)
            if merged is not None:
                t, dropped = merged
                skip.update(dropped)
        if t.cls in CONTENT:
            if "cell_windows" in rules:
                if seen is not None and t.cell != seen[0]:
                    if not ("row_windows" in rules and _seams(seen[0], t.cell, seen[1])):
                        group += 1
                seen = (t.cell, _colspan(t.markup))
        if (
            not gold
            and t.cls == MARK
            and "space_charged" in rules
            and "quantity_spec" in rules
            and not keep_marks
            and t.text
            and _no_alnum_or_raised(t.text)
            and i > 0
            and ((tokens[i - 1].end == tokens[i].start and tokens[i - 1].cls not in (SPACE, BREAK))
                 or (i > 1 and tokens[i - 1].cls == SPACE and tokens[i - 2].cls not in (SPACE, BREAK)))
        ):
            # a raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it
            # is a Mark with a free blank before it: a gold `Name ‡` meets it at
            # Cased/Words k0 and for one edit at Text (the glyph's Mark and the gold's plain symbol)
            # at Text the run is the plain run of the same glyphs, glued as written
            # (`2.61***` against `2.61$^{***}$`: no blank, equal cells); from Cased on the free blank and the
            # free Mark cells stay (`Name ***`, `1.57<sup>***</sup> (0.83-2.98)`)
            if cased and tokens[i - 1].cls != SPACE:
                out.append(Cell(" ", "s", i, False, False, True, group))
            for j, ch in enumerate(t.text):
                out.append(
                    Cell(ch, "m" if cased else "c", i, j == 0, j == len(t.text) - 1, cased, group, touch=True)
                )
            continue
        if (
            t.cls == MARK
            and cased
            and "marks_free" in rules
            and not keep_marks
            # B20: a mark between digits is no space
            and not (not gold and "quantity_spec" in rules and _between_digits(tokens, i))
            and not (
                gold and "quantity_spec" in rules and _raised_run(t.text)
            )
            and not ("quantity_spec" in rules and _isotope_mass(tokens, i))  # `<sup>14</sup>C`: exact digits
        ):
            if not gold and "sup_digits" in rules and _sup_digits(tokens, i):
                # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
                # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
                # a Mark inside a word costs one at every point
                in_word = "space_charged" in rules and _inside_word(tokens, i)
                for x, d in enumerate(t.text):
                    out.append(
                        Cell(_SUPERSCRIPTS[int(d)], "m", i, False, x == len(t.text) - 1, False, group)
                        if in_word else Cell(d, "d", i, False, x == len(t.text) - 1, True, group)
                    )
            elif (
                not gold and "quantity_spec" in rules and _raised_run(t.text)
            ):
                # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own
                # reading): the page's, free to leave out
                for x, d in enumerate(t.text):
                    out.append(Cell(d, "m", i, x == 0, x == len(t.text) - 1, True, group))
            elif (
                not gold and "quantity_spec" in rules and t.text.isdecimal() and len(t.text) <= 2
                and (i == 0 or tokens[i - 1].cls in (SPACE, BREAK))
            ):
                # a raised digit that opens its text (`<sup>2</sup> Contact us`) is the glyph `²` the gold
                # writes, free to leave out as a page's footnote mark is
                for x, d in enumerate(t.text):
                    out.append(Cell(_SUPERSCRIPTS[int(d)], "m", i, x == 0, x == len(t.text) - 1, True, group))
            continue
        if t.cls == SPACE and "mathblank" in t.markup:
            # free to insert, to delete and to match
            out.append(Cell(" ", "s", i, False, False, True, group))
            continue
        if t.cls == SPACE and "mark_blank" in t.markup:
            # a Mark read as the text view writes it: the blank is the Mark's own, never free
            out.append(Cell(" ", "s", i, False, False, False, group))
            continue
        if t.cls == SPACE and "quantity_spec" in rules and _signed_after_unit(tokens, i):
            # spec Q1: the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
            out.append(Cell(" ", "e", i, True, True, False, group))
            continue
        if t.cls == SPACE:
            _space_cells(out, x, i, pieces, tokens, gold, rules, cased, keep_marks, group, seen)
        elif t.cls == BREAK and "row_windows" in rules and (seams := _seam_break(tokens, i)):
            # B: one blank per seam; a seam beside punctuation, a bracket or a symbol is a blank beside
            # punctuation: free (SP-W), as the blank between two blocks is
            beside_punct = (
                "space_charged" in rules and not gold
                and not (
                    (tokens[i - 1].text[-1:].isalnum() or tokens[i - 1].text[-1:] in "-\u2010\u2011")
                    and tokens[i + 1].text[:1].isalnum()
                )  # (a hyphen before the seam is a broken word, not punctuation: the seam is charged)
            )
            out.extend(Cell(" ", "s", i, False, False, beside_punct, group, seam=True) for _ in range(seams))
        elif (
            t.cls == BREAK and not gold and "space_charged" in rules and "wrap_edge" in rules
            and _hyphen_seam(tokens, i)
        ):
            # the seam of two blocks after a hyphen is a blank, no Wrap: it costs what a table-cell
            # seam costs
            out.append(Cell(" ", "s", i, False, False, False, group, seam=True))
        elif t.cls == BREAK and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i - 1):
            # the line break after a gold's line-end hyphen, as the page's Wrap
            out.append(Cell(" ", "b", i, False, "wrap_edge" not in rules, True, group))
        elif t.cls == SYM and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i):
            # a Wrap is free in either direction: a gold's line-end hyphen is free to keep or
            # drop
            edge = "wrap_edge" not in rules
            if tokens[i - 1].canon[-1:].isdecimal():
                # O7: between digits the hyphen stays (a range keeps it); only the break is free
                out.append(Cell("-", "c", i, False, False, False, group))
            else:
                out.append(Cell("-", "w", i, edge, edge, True, group))
        elif t.cls == BREAK:
            free = cased and "break_free" in rules
            # SP: nor on a break: the gold blank matched by it would leave the deleted word's blank uncharged
            edge = not (not gold and "space_charged" in rules)
            seam = 0 < i and tokens[i].block != tokens[i - 1].block
            if (
                free and seam and not gold and "space_charged" in rules and i + 1 < len(tokens)
                and tokens[i - 1].text[-1:].isalnum() and tokens[i + 1].text[:1].isalnum()
            ):
                # (later than W2,): the seam of two blocks between letters or digits is a
                # blank the page inserted, charged like a table-cell seam; a line break (`<br>`) stays free
                free = False
            out.append(Cell(" ", "b", i, edge, edge, free, group, block=seam))
        elif t.cls == WRAP and t.canon.endswith(" "):
            # a word broken at a hyphen and a space on one line: free from Cased on, an edit at Text
            if cased and "wrap_free" in rules:
                edge = "wrap_edge" not in rules
                out.append(Cell("-", "w", i, edge, edge, True, group))
                out.append(Cell(" ", "b", i, False, edge, True, group))
            else:
                out.append(Cell("-", "c", i, True, "quantity_spec" in rules, False, group))
                out.append(Cell(" ", "b", i, False, True, False, group))
        elif t.cls == WRAP:
            if text and not gold and "wrap_free" in rules:
                edge = "wrap_edge" not in rules  # a window neither starts nor ends at the wrap's hyphen
                out.append(Cell("-", "w", i, edge, edge, True, group))
            else:
                out.append(Cell("-", "c", i, True, False, False, group))
                out.append(Cell(" ", "b", i, False, True, False, group))
        elif (
            t.cls == QTY
            and "quantity_spec" in rules
            and r >= RANK[CASED]
            and i > 0
            and tokens[i - 1].cls == WORD
            and tokens[i - 1].end == t.start
            and regex.fullmatch(r"[-\u2212]\d+", t.canon)
            and "sup" in t.markup
        ):
            # a signed `<sup>` exponent after a word (`5 x<sup>-1</sup>`) is the sign and its digits, as `x⁻¹`
            # reads (the forms are equal)
            out.append(Cell("-", "c", i, True, False, False, group))
            out.extend(Cell(ch, "n", i, False, False, False, group) for ch in t.canon[1:])
            out[-1] = out[-1]._replace(end=True)
        elif not gold and _math_pm(tokens, i):
            # row 12: the Sign of the number glued after it, read with that number (its cells carry the glyph)
            pass
        elif t.cls == QTY and "qty_atomic" in rules:
            _quantity_cells(out, i, t, tokens, rules, r, cased, gold, group, mixed)
        elif (
            t.cls == WORD and text and "quantity_spec" in rules
            and (cand := _unit_word(pieces, x, r >= RANK[WORDS]))
        ):
            ident, kind = cand
            last = len(ident) - 1
            for j, ch in enumerate(ident):
                out.append(Cell(ch, kind, i, j == 0, j == last, False, group, False, r >= RANK[WORDS]))
        elif t.cls == SYM and "urun" in t.markup:
            # a page's run with no gold counterpart is layout, free from Cased on (1 at Text);
            # a run of underscores is ONE cell, equal only to another run
            out.append(Cell("___", "c", i, True, True, cased and not gold, group))
        elif "quantity_spec" in rules and (_exp_unit(tokens, i) or _math_exp_unit(pieces, x, tokens)):
            # the unit's letters are exact cells, equal only to the same spelling
            last = len(t.text) - 1
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "u", i, j == 0, j == last, False, group, exp=True))
        else:
            _symbol_cells(
                out,
                x,
                i,
                t,
                pieces,
                tokens,
                inside,
                gold,
                rules,
                r,
                cased,
                keep_marks,
                free_marks,
                group,
                signed,
            )
    _raised_exponent_pass(out, tokens, gold, rules, pieces)
    _signed_starts(out, signed)
    _mixed_seams(out, mixed)
    _quantity_protection(out, tokens, gold, rules, r)
    _raised_mark_touch(out, tokens, gold, rules)
    _dash_and_code_flags(out, tokens, gold, rules)
    _phrase_script_starts(out, tokens, gold, rules)
    _digit_run_cells(out, tokens, rules)
    out = _rejoin_combining_marks(out, tokens, rules, cased)
    out = _fullwidth_blanks(out, tokens, rules, cased)
    _gold_word_bundles(out, tokens, gold, rules, cased)
    out = _affiliation_marks_free(out, tokens, gold, rules, cased)
    if not gold and "quantity_spec" in rules and "space_charged" in rules:
        for x in range(1, len(out)):
            if (
                out[x].kind == "m" and out[x].sym.isdigit() and out[x - 1].kind == "m"
                and out[x - 1].sym.isdigit() and out[x - 1].tok == out[x].tok
            ):
                out[x] = out[x]._replace(cont=True)
        for x, c in enumerate(out):
            if (
                c.kind == "m" and c.sym.isdigit() and c.tok > 0 and tokens[c.tok].cls == MARK
                and tokens[c.tok].text.isdecimal() and tokens[c.tok - 1].cls == SPACE
            ):
                # a raised digit the page sets after a blank (`Name <sup>1</sup>`) is no
                # gold's plain digit, spaced or glued: it never matches one
                out[x] = c._replace(sym=c.sym + "+")
    if not gold and text and "quantity_spec" in rules and "space_charged" in rules and not keep_marks:
        out = _free_raised_blanks(out, tokens, cased)
    if "quantity_spec" in rules:
        # a lowered or raised digit glyph inside a word (`2SO₂`, `2SO²`) is the digit of the word, as the
        # page's `<sub>` or `<sup>` digit is
        for x, c in enumerate(out):
            tok = tokens[c.tok]
            if c.kind != "d" or tok.cls not in (WORD, MATH) or (tok.cls == WORD and tok.math):
                continue
            if cased and c.sym in _SUBSCRIPTS:
                out[x] = c._replace(sym=str(ord(c.sym) - 0x2080), kind="z")
            elif gold and c.sym in _SUPERSCRIPTS:
                out[x] = c._replace(kind="g")
        for x in range(1, len(out)):  # the letters of a unit that carries an exponent
            if out[x].kind == "u" and out[x].sym[:1] == "^":
                y = x - 1
                while y >= 0 and out[y].kind == "u" and out[y].sym[:1] != "^":
                    out[y] = out[y]._replace(exp=True)
                    y -= 1
        if cased:
            # Option 1: at Cased and Words a raised digit is the plain digit (`m²` is `m2`, `x²` is `x2`; at
            # Text it stays a printed form, one edit). A signed exponent keeps its glyph digit (`x⁻²` is not
            # `x²`), and a footnote Mark keeps its own cell.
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
            out[:] = grown
            for x, c in enumerate(out):
                if c.kind == "m" and not gold and c.sym in _SUPERSCRIPTS and x and out[x - 1].kind in "cdu":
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
                if len(c.sym) != 1 or tokens[c.tok].cls == MARK:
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
    return out


def _unit_chain(tokens: list[Token], i: int) -> bool:
    """Whether the signed number at token `i` is an exponent of a chain of units (`M-1s-1`): a unit word and
    a sign after it, or a number and a unit word before it; the chain keeps its own cells."""
    after = i + 2 < len(tokens) and tokens[i + 1].cls == WORD and tokens[i + 2].canon in ("-", "\u2212")
    before = i >= 3 and tokens[i - 2].cls == WORD and tokens[i - 3].cls == QTY
    return after or before


_BASE_RAISED = regex.compile(r"(\d+)\^(\d+)")
_BASE_RAISED_NEG = regex.compile(r"(\d+)\^-(\d+)")


def _quantity_cells(
    out: list[Cell],
    i: int,
    t: Token,
    tokens: list[Token],
    rules: frozenset[str],
    r: int,
    cased: bool,
    gold: bool,
    group: int,
    mixed: list[int],
) -> None:
    """The cells of an atomic quantity: sign or currency, number, blank and unit."""
    if _glyph_after_integer(tokens, i, t, rules):
        mixed.append(len(out))
        out.append(Cell(" ", "s", i, False, False, True, group))  # the implied boundary: a free blank
    # the fraction slash U+2044 (NFKC writes a vulgar fraction with it) is the ASCII fraction stroke
    canon = t.canon.replace("\u2044", "/") if "quantity_spec" in rules else t.canon
    head, blank, unit = (
        (quantity.split_unit if "quantity_spec" in rules else _split_unit)(
            ("\u00b1" if i > 0 and not gold and _math_pm(tokens, i - 1) else "") + canon
        )
        if "unit_after_number" in rules
        else (canon, "", "")
    )
    if r >= RANK[WORDS] and "quantity_spec" in rules:
        head = _EXPONENT.sub(lambda m: "e", head)
    if (
        "quantity_spec" in rules and r < RANK[CASED] and "/" in head
        and _glyph_after_integer(tokens, i, t, rules)
    ):
        glyph = next((ch for ch in t.text if unicodedata.name(ch, "").startswith("VULGAR FRACTION")), None)
        if glyph is not None:
            # a fraction glyph is one cell, never equal to the spelled `1/2` at Text (gate1 B8:
            # the same at Cased)
            head = regex.sub(r"\d+/\d+", glyph, head, count=1)
    lead = _split_currency(head) if "unit_after_number" in rules else None
    if lead is not None:
        # a currency sign (and a sign) before the number: an exact cell, the blank after it (one at
        # most), then the number
        sign, gap, num = lead
        suffix = not cased and "quantity_spec" in rules and _written_after(t)
        if suffix:
            raw = t.text.rstrip()
            # `5 €` against `5€`: the blank costs one at Text 
            spaced = len(raw) > 1 and raw[-2].isspace()
            # `5€` against `€5`: the order is spelling at Text
            out.append(Cell("after:spaced" if spaced else "after:glued", "c", i, True, False, False, group))
        if cased and "quantity_spec" in rules and len(sign) > 1 and not sign.isalpha():
            sign = "".join(sorted(sign))  # `$-5` and `-$5` carry the same sign and currency
        if "quantity_spec" in rules and sign in quantity.ISO4217:
            # the letters of an ISO code are ordinary letters that no edit inserts or deletes;
            # a lowercase `usd` binds as USD at Words (the fold), a case change is an edit at Text
            for j, ch in enumerate(sign):
                low = r >= RANK[WORDS]
                out.append(
                    Cell(
                        _lower(ch) if low else ch, "c", i, (not suffix) and j == 0, False, False, group, True,
                    )
                )
        else:
            out.append(Cell(sign, "q", i, not suffix, False, False, group))
        if gap:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_number_cells(num, i, False, not unit, group, rules))
        if unit:
            if blank:
                free = cased and (gold or "qty_space_free" in rules)
                out.append(Cell(" ", "s", i, False, False, free, group))
            out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))
    elif not unit:
        out.extend(_number_cells(head, i, not _after_glued_pm(tokens, i, gold, rules), True, group, rules))
    else:
        # the number and its unit are two exact cells; the space between them (one at most) is free in
        # the gold from Cased on and costs an edit in the output
        decade = unit == "s" and "quantity_spec" in rules and _decade(tokens, i, head)
        out.extend(_number_cells(head, i, not _after_glued_pm(tokens, i, gold, rules), decade, group, rules))
        if blank:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))


def _unit_cells(unit: str, i: int, group: int, rules: frozenset[str], bound: bool = False) -> list[Cell]:
    """The cells of a unit (spec section 2.5): one exact cell for a percent or currency sign, else one exact
    cell per letter, so a unit and a word written after a number with the same letters are the same cells
    (`kon` unit candidate, below) and a different letter is infinity (`12 V` is not `12 W`)."""
    if "quantity_spec" not in rules or not any(c.isalpha() for c in unit):
        return [Cell(unit, "q", i, False, True, False, group)]
    # a chain of units: a letter per cell; a signed exponent is one exposed cell (`W·K-1` exposes `-1`, spec
    # section
    # 2.6), a positive one a hidden cell equal in every spelling (`m2`, `m²`, `m<sup>2</sup>`)
    cells = []
    for kind, value in quantity.unit_parts(unit):
        if kind == "e":
            cells.append(
                # not exposed to a bare number
                Cell(str(value), "q", i, not (bound and "quantity_spec" in rules), True, False, group)
                if value < 0
                else Cell(f"^{value}", "u", i, False, False, False, group)
            )
        else:
            cells.extend(Cell(c, "u", i, False, False, False, group) for c in str(value))
    return cells[:-1] + [cells[-1]._replace(end=True)]


