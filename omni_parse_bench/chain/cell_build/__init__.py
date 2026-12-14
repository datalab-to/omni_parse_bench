"""Build the chain's cell sequence from a token list for a scoring point."""

import regex

from ..core import CASED, POINTS, RANK, TEXT, Cell, CellContext, rules_now
from ...reading.reader import CONTENT, MATH, QTY, SPACE, SYM, WORD, Token
from .quantities import (
    currency_break_number,
    quantity_cells,
    quantity_protection,
    sign_break_number,
    signed_starts,
)
from .raised import (
    free_raised_blanks,
    mark_runs,
    raised_mark_touch,
    raised_run_inside_text,
    raised_run_tails,
    raised_word_edges,
    word_glyph_digits,
)
from .raised_plain import raised_digits, raised_numbers
from .exponents import glyph_marks, math_unit_exponents, raised_exponent_pass, unit_exponent_letters
from .units import math_pm
from .digit_runs import digit_run_cells, fix_digit_gaps
from .math_pieces import expanded
from .breaks import break_cells, colspan, mixed_seams, seams
from .spacing import (
    affiliation_marks_free,
    blank_cells,
    combining_blanks,
    fullwidth_blanks,
    gold_fill_runs,
    gold_math_blanks,
    rejoin_combining_marks,
    underscore_runs,
)
from .words import (
    dash_and_code_flags,
    gold_word_bundles,
    mark_cells,
    phrase_script_starts,
    symbol_cells,
)
from .lists import bracket_context, math_brackets, split_lists
from omni_parse_bench.reading.classes import MINUS_SIGNS, SIGN_SCRIPT_FORMS

SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]


def cells(
    tokens: list[Token],
    point: str,
    *,
    gold: bool,
    rules: frozenset[str] | None = None,
    keep_marks: bool = False,
    free_marks: bool = False,
    lists_anywhere: bool = False,
) -> list[Cell]:
    """The cells of `tokens` read at `point`, as the gold (`gold`) or as the output. `lists_anywhere` reads
    every number written `a,b` as the list `a`, `,`, `b`, as inside a closed bracket (`split_lists`)."""
    if point not in RANK:
        raise ValueError(f"unknown point {point!r}; known: {POINTS}")
    rules = rules_now() if rules is None else rules
    r = RANK[point]
    cased, text = r >= RANK[CASED], r >= RANK[TEXT]
    out: list[Cell] = []
    group, seen = 0, None  # the cell group changes where content moves from one table cell to another
    pieces = list(expanded(tokens))
    if gold and "space_charged" in rules and "quantity_spec" in rules:
        pieces = gold_math_blanks(pieces)
    if gold and cased and "space_charged" in rules:
        # from Cased on a gold's blank-line fill is no text, as a page's is layout; at Text both stay one
        # run token each, so a fill meets a fill and costs 1 against none, on either side
        pieces = gold_fill_runs(pieces)
    if "space_charged" in rules:
        pieces = underscore_runs(pieces)
        if cased:
            # (at Text the blank is a counted edit and the pieces stay apart)
            pieces = combining_blanks(pieces)
    if not gold and "space_charged" in rules and "quantity_spec" in rules and not keep_marks:
        pieces = glyph_marks(pieces, tokens)
    inside = bracket_context(tokens) if "quantity_spec" in rules else None
    if inside is not None and lists_anywhere:
        inside = [True] * len(tokens)
    if inside is not None:
        inside = math_brackets(inside, pieces)
        pieces = list(split_lists(tokens, pieces, inside))
    ctx = CellContext(tokens, pieces, gold, rules, r, keep_marks, free_marks)
    signed: list[int] = []  # cells that follow a formula's sign: a window does not start at them
    mixed: list[int] = []  # the implied boundary cells of a mixed number written with a fraction glyph
    for x, (i, t) in enumerate(pieces):
        if t.cls in CONTENT:
            if "cell_windows" in rules:
                if seen is not None and t.cell != seen[0]:
                    if not ("row_windows" in rules and seams(seen[0], t.cell, seen[1])):
                        group += 1
                seen = (t.cell, colspan(t.markup))
        if mark_cells(out, ctx, i, t, group):
            continue
        if blank_cells(out, ctx, x, i, t, group, seen):
            continue
        if break_cells(out, ctx, i, t, group):
            continue
        if (
            t.cls == QTY
            and "quantity_spec" in rules
            and (r >= RANK[CASED] or t.text[:1] == SUP_MINUS)
            and i > 0
            and (
                (tokens[i - 1].cls == WORD and tokens[i - 1].end == t.start)
                or (
                    tokens[i].cls == MATH
                    and i >= 2
                    and tokens[i - 1].cls == SPACE
                    and tokens[i - 2].cls == WORD
                )
                or (tokens[i].cls == MATH and tokens[i - 1].cls == WORD)
            )
            and regex.fullmatch(rf"[{regex.escape(MINUS_SIGNS)}]\d+", t.canon)
            and ("sup" in t.markup or t.text[:1] == SUP_MINUS)
        ):
            # a signed raised exponent after a word (`5 x<sup>-1</sup>`, `x⁻¹`, a typed `x^{-1}`) is the sign
            # and its digits, one atom in every form
            if t.text[:1] == SUP_MINUS and r < RANK[CASED]:
                # at Text the glyphs stay as printed: `x⁻¹` is not `x-1` there (each glyph one cell)
                out.extend(
                    Cell(ch, "g", i, start=False, end=True, free=False, group=group)._replace(between=True)
                    for ch in t.text
                )
            else:
                out.append(Cell("-", "n", i, start=True, end=False, free=False, group=group))
                out.extend(
                    Cell(ch, "n", i, start=False, end=False, free=False, group=group) for ch in t.canon[1:]
                )
                out[-1] = out[-1]._replace(end=True)
        elif not gold and math_pm(tokens, i):
            # row 12: the Sign of the number glued after it, read with that number (its cells carry the glyph)
            pass
        elif t.cls == QTY and "qty_atomic" in rules:
            quantity_cells(out, ctx, i, t, group, mixed)
        elif t.cls == SYM and "urun" in t.markup:
            # a page's run with no gold counterpart is layout, free from Cased on (1 at Text);
            # a run of underscores is ONE cell, equal only to another run
            out.append(Cell("___", "c", i, start=True, end=True, free=cased and not gold, group=group))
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
    mixed_seams(out, mixed)
    quantity_protection(out, tokens, gold, rules, r)
    currency_break_number(out, tokens, gold, rules)
    if r >= RANK[CASED]:
        sign_break_number(out, tokens, gold, rules)
    raised_mark_touch(out, tokens, gold, rules)
    dash_and_code_flags(out, tokens, gold, rules)
    phrase_script_starts(out, tokens, gold, rules)
    digit_run_cells(out, tokens, rules, gold)
    out = rejoin_combining_marks(out, tokens, rules, cased)
    out = fullwidth_blanks(out, tokens, rules, cased)
    # the bundles count the cells on each side of a blank: after the rejoin and the fullwidth blanks
    gold_word_bundles(out, tokens, gold, rules, cased)
    out = affiliation_marks_free(out, tokens, gold, rules, cased)
    # the form passes (raised.py, exponents.py, raised_plain.py): the mark runs, then the blank beside a
    # raised run, which inserts cells, then the digit glyphs and unit letters, then at Cased and Words
    # the raised-digit rule (the raised numbers rebuild the list; the raised digits read what they grew)
    if not gold and "quantity_spec" in rules and "space_charged" in rules:
        mark_runs(out, tokens)
    if not gold and text and "quantity_spec" in rules and "space_charged" in rules and not keep_marks:
        out = free_raised_blanks(out, tokens, cased)
    if "quantity_spec" in rules:
        word_glyph_digits(out, tokens, gold, cased)
        unit_exponent_letters(out)
        if cased:
            before = {id(c) for c in out}
            out[:] = raised_numbers(out, tokens, gold)
            raised_digits(out, tokens, gold)
            if "digit_runs" in rules:
                # the digits rebuilt from a raised number (`1 0²` read as `1 02`) meet the digit-gap law as
                # written digits do: the gaps beside a rebuilt cell
                fix_digit_gaps(out, {i for i, c in enumerate(out) if id(c) not in before}, tokens=tokens)
    if not gold and cased and "quantity_spec" in rules and "space_charged" in rules:
        math_unit_exponents(out, tokens)
    raised_run_inside_text(out, tokens, gold)
    raised_run_tails(out, tokens, gold)
    raised_word_edges(out, tokens, gold)
    if not gold and any("enumerator" in t.markup for t in tokens):
        # law `ol_enumerators`: the number an `<ol>` item is printed with is free, as a footnote mark is:
        # a gold that writes it meets it, a gold that does not leaves it out
        out = [c._replace(free=True) if "enumerator" in tokens[c.tok].markup else c for c in out]
    return out
