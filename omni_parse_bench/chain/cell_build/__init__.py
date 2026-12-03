"""The cells of the chain's distance: one symbol per grapheme cluster, atomic quantity, space, break or wrap
of a token list, read at a point.

`cells` builds them in two stages. First an emitter per class of token (a space, an atomic quantity, any other
token) puts its cells in reading order. Then the post-passes run in a fixed order, each a function of the
cells and the tokens: raised exponents, formula signs, mixed numbers, quantity protection, raised-mark
contact, dash and code flags, phrase-script starts, digit runs, combining-mark rejoin, fullwidth blanks, gold
word bundles, affiliation marks, then the raised-form passes (`raised.py`, `exponents.py`,
`raised_plain.py`). The order is part of the contract (a later pass reads what an earlier one set).
Every rule read is a named rule of `chain.CHAIN_RULES`, read where the rule acts. `chain.cells` is this
function.
"""
from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...math import quantity
from ..core import _SUPERSCRIPTS, CASED, POINTS, RANK, TEXT, WORDS, Cell, CellContext, rules_now
from ...reading.reader import BREAK, CONTENT, MARK, QTY, SPACE, SYM, WORD, WRAP, Token
from .quantities import quantity_cells, quantity_protection, signed_starts
from .raised import (
    free_raised_blanks,
    mark_runs,
    no_alnum_or_raised,
    raised_mark_touch,
    raised_run,
    sup_digits,
    word_glyph_digits,
)
from .raised_plain import raised_digits, raised_numbers
from .exponents import glyph_marks, raised_exponent_pass, unit_exponent_letters
from .units import (
    between_digits,
    digit_run_cells,
    exp_unit,
    expanded,
    math_exp_unit,
    math_pm,
    signed_after_unit,
    unit_word,
)
from .roles import inside_word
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
    _underscore_runs,
    space_cells,
)
from .words import (
    _dash_and_code_flags,
    _gold_word_bundles,
    _isotope_mass,
    _phrase_script_starts,
    symbol_cells,
)
from .lists import bracket_context, math_brackets, split_lists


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
    pieces = list(expanded(tokens))
    if gold and "space_charged" in rules and "quantity_spec" in rules:
        pieces = _gold_math_blanks(pieces)
    if "space_charged" in rules:
        pieces = _underscore_runs(pieces)
        if cased:
            # (at Text the blank is a counted edit and the pieces stay apart)
            pieces = _combining_blanks(pieces)
    if not gold and "space_charged" in rules and "quantity_spec" in rules and not keep_marks:
        pieces = glyph_marks(pieces, tokens)
    inside = bracket_context(tokens) if "quantity_spec" in rules else None
    if inside is not None:
        inside = math_brackets(inside, pieces)
        pieces = list(split_lists(tokens, pieces, inside))
    ctx = CellContext(tokens, pieces, gold, rules, r, keep_marks, free_marks)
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
            and no_alnum_or_raised(t.text)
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
                out.append(Cell(" ", "s", i, start=False, end=False, free=True, group=group))
            for j, ch in enumerate(t.text):
                out.append(
                    Cell(
                        ch, "m" if cased else "c", i,
                        start=j == 0, end=j == len(t.text) - 1, free=cased, group=group,
                        touch=True,
                    )
                )
            continue
        if (
            t.cls == MARK
            and cased
            and "marks_free" in rules
            and not keep_marks
            # B20: a mark between digits is no space
            and not (not gold and "quantity_spec" in rules and between_digits(tokens, i))
            and not (
                gold and "quantity_spec" in rules and raised_run(t.text)
            )
            and not ("quantity_spec" in rules and _isotope_mass(tokens, i))  # `<sup>14</sup>C`: exact digits
        ):
            if not gold and "sup_digits" in rules and sup_digits(tokens, i):
                # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
                # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
                # a Mark inside a word costs one at every point
                in_word = "space_charged" in rules and inside_word(tokens, i)
                for x, d in enumerate(t.text):
                    out.append(
                        Cell(
                            _SUPERSCRIPTS[int(d)], "m", i,
                            start=False, end=x == len(t.text) - 1, free=False, group=group,
                        )
                        if in_word else Cell(
                            d, "d", i,
                            start=False, end=x == len(t.text) - 1, free=True, group=group,
                        )
                    )
            elif (
                not gold and "quantity_spec" in rules and raised_run(t.text)
            ):
                # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own
                # reading): the page's, free to leave out
                for x, d in enumerate(t.text):
                    out.append(
                        Cell(d, "m", i, start=x == 0, end=x == len(t.text) - 1, free=True, group=group)
                    )
            elif (
                not gold and "quantity_spec" in rules and t.text.isdecimal() and len(t.text) <= 2
                and (i == 0 or tokens[i - 1].cls in (SPACE, BREAK))
            ):
                # a raised digit that opens its text (`<sup>2</sup> Contact us`) is the glyph `²` the gold
                # writes, free to leave out as a page's footnote mark is
                for x, d in enumerate(t.text):
                    out.append(
                        Cell(
                            _SUPERSCRIPTS[int(d)], "m", i,
                            start=x == 0, end=x == len(t.text) - 1, free=True, group=group,
                        )
                    )
            continue
        if t.cls == SPACE and "mathblank" in t.markup:
            # free to insert, to delete and to match
            out.append(Cell(" ", "s", i, start=False, end=False, free=True, group=group))
            continue
        if t.cls == SPACE and "mark_blank" in t.markup:
            # a Mark read as the text view writes it: the blank is the Mark's own, never free
            out.append(Cell(" ", "s", i, start=False, end=False, free=False, group=group))
            continue
        if t.cls == SPACE and "quantity_spec" in rules and signed_after_unit(tokens, i):
            # spec Q1: the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
            out.append(Cell(" ", "e", i, start=True, end=True, free=False, group=group))
            continue
        if t.cls == SPACE:
            space_cells(out, ctx, x, i, group, seen)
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
            out.extend(
                Cell(" ", "s", i, start=False, end=False, free=beside_punct, group=group, seam=True)
                for _ in range(seams)
            )
        elif (
            t.cls == BREAK and not gold and "space_charged" in rules and "wrap_edge" in rules
            and _hyphen_seam(tokens, i)
        ):
            # the seam of two blocks after a hyphen is a blank, no Wrap: it costs what a table-cell
            # seam costs
            out.append(Cell(" ", "s", i, start=False, end=False, free=False, group=group, seam=True))
        elif t.cls == BREAK and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i - 1):
            # the line break after a gold's line-end hyphen, as the page's Wrap
            out.append(Cell(" ", "b", i, start=False, end="wrap_edge" not in rules, free=True, group=group))
        elif t.cls == SYM and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i):
            # a Wrap is free in either direction: a gold's line-end hyphen is free to keep or
            # drop
            edge = "wrap_edge" not in rules
            if tokens[i - 1].canon[-1:].isdecimal():
                # O7: between digits the hyphen stays (a range keeps it); only the break is free
                out.append(Cell("-", "c", i, start=False, end=False, free=False, group=group))
            else:
                out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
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
            out.append(Cell(" ", "b", i, start=edge, end=edge, free=free, group=group, block=seam))
        elif t.cls == WRAP and t.canon.endswith(" "):
            # a word broken at a hyphen and a space on one line: free from Cased on, an edit at Text
            if cased and "wrap_free" in rules:
                edge = "wrap_edge" not in rules
                out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
                out.append(Cell(" ", "b", i, start=False, end=edge, free=True, group=group))
            else:
                out.append(
                    Cell("-", "c", i, start=True, end="quantity_spec" in rules, free=False, group=group)
                )
                out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
        elif t.cls == WRAP:
            if text and not gold and "wrap_free" in rules:
                edge = "wrap_edge" not in rules  # a window neither starts nor ends at the wrap's hyphen
                out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
            else:
                out.append(Cell("-", "c", i, start=True, end=False, free=False, group=group))
                out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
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
            out.append(Cell("-", "c", i, start=True, end=False, free=False, group=group))
            out.extend(
                Cell(ch, "n", i, start=False, end=False, free=False, group=group) for ch in t.canon[1:]
            )
            out[-1] = out[-1]._replace(end=True)
        elif not gold and math_pm(tokens, i):
            # row 12: the Sign of the number glued after it, read with that number (its cells carry the glyph)
            pass
        elif t.cls == QTY and "qty_atomic" in rules:
            quantity_cells(out, ctx, i, t, group, mixed)
        elif (
            t.cls == WORD and text and "quantity_spec" in rules
            and (cand := unit_word(pieces, x, r >= RANK[WORDS]))
        ):
            ident, kind = cand
            last = len(ident) - 1
            for j, ch in enumerate(ident):
                out.append(
                    Cell(
                        ch, kind, i,
                        start=j == 0, end=j == last, free=False, group=group,
                        glue=False, words=r >= RANK[WORDS],
                    )
                )
        elif t.cls == SYM and "urun" in t.markup:
            # a page's run with no gold counterpart is layout, free from Cased on (1 at Text);
            # a run of underscores is ONE cell, equal only to another run
            out.append(Cell("___", "c", i, start=True, end=True, free=cased and not gold, group=group))
        elif "quantity_spec" in rules and (exp_unit(tokens, i) or math_exp_unit(pieces, x, tokens)):
            # the unit's letters are exact cells, equal only to the same spelling
            last = len(t.text) - 1
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "u", i, start=j == 0, end=j == last, free=False, group=group, exp=True))
        else:
            symbol_cells(
                out,
                ctx,
                x,
                i,
                t,
                inside,
                group,
                signed,
            )
    # The order of the post-passes is the contract; the dependencies that are known:
    raised_exponent_pass(out, tokens, gold, rules, pieces)
    # `signed` and `mixed` hold integer offsets saved at emission: both passes run before any pass that
    # inserts or removes a cell ahead of them, first `quantity_protection` (it inserts a spaced sign's
    # blank; tests/test_cell_offsets_after_insertion.py)
    signed_starts(out, signed)
    _mixed_seams(out, mixed)
    quantity_protection(out, tokens, gold, rules, r)
    raised_mark_touch(out, tokens, gold, rules)
    _dash_and_code_flags(out, tokens, gold, rules)
    _phrase_script_starts(out, tokens, gold, rules)
    digit_run_cells(out, tokens, rules)
    out = _rejoin_combining_marks(out, tokens, rules, cased)
    out = _fullwidth_blanks(out, tokens, rules, cased)
    # the bundles count the cells on each side of a blank: after the rejoin and the fullwidth blanks
    _gold_word_bundles(out, tokens, gold, rules, cased)
    out = _affiliation_marks_free(out, tokens, gold, rules, cased)
    # the form passes (raised.py, exponents.py, raised_plain.py): the mark runs, then the blank beside a
    # raised run, which inserts cells, then the digit glyphs and unit letters, then at Cased and Words
    # Option 1 (the raised numbers rebuild the list; the raised digits read what they grew)
    if not gold and "quantity_spec" in rules and "space_charged" in rules:
        mark_runs(out, tokens)
    if not gold and text and "quantity_spec" in rules and "space_charged" in rules and not keep_marks:
        out = free_raised_blanks(out, tokens, cased)
    if "quantity_spec" in rules:
        word_glyph_digits(out, tokens, gold, cased)
        unit_exponent_letters(out)
        if cased:
            out[:] = raised_numbers(out, tokens, gold)
            raised_digits(out, tokens, gold)
    return out
