"""The cells of the chain's distance: one symbol per grapheme cluster, atomic quantity, space, break or wrap of a token list, read at a point.

`cells` builds them in two stages. First an emitter per class of token (a space, an atomic quantity, any other token) puts its cells in
reading order. Then the post-passes run in a fixed order, each a function of the cells and the tokens: raised exponents, formula signs, mixed numbers, quantity
protection, raised-mark contact, dash and code flags, phrase-script starts, digit runs, combining-mark rejoin, fullwidth blanks, gold word bundles, affiliation marks.
The order is part of the contract (a later pass reads what an earlier one set). Every rule read is a named switch of `chain.CHAIN_RULES`, read where the rule
acts. `chain.cells` is this function.
"""
from __future__ import annotations

import collections
import unicodedata

import regex

from . import quantity, reader
from .chain import (
    _BULLETS,
    _CLUSTER,
    _CURRENCY_SPACED_SIGN,
    _EXPONENT,
    BREAK,
    CONTENT,
    MARK,
    MATH,
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
    Token,
    _between_digits,
    _bracket_context,
    _cjk_latin,
    _colspan,
    _combining_blanks,
    _decade,
    _exp_context,
    _exp_unit,
    _expanded,
    _exponents,
    _fix_digit_gaps,
    _glued,
    _glyph_after_integer,
    _glyph_exponents,
    _glyph_marks,
    _gold_math_blanks,
    _group_seam,
    _index_base,
    _inside_word,
    _lower,
    _mark_glue,
    _merge_role,
    _number_cells,
    _protect_exponent_sign,
    _role_change,
    _script_free,
    _seam_break,
    _seams,
    _sign_of_word,
    _signed_after_unit,
    _space_free_context,
    _split_currency,
    _split_lists,
    _split_unit,
    _standalone_word,
    _sup_digits,
    _underscore_runs,
    _unit_cells,
    _unit_character_words,
    _unit_word,
    _word_script_base,
    _written_after,
)
from .chain_core import (
    _MATH_SIGNS,
    _SUBSCRIPTS,
    _SUPERSCRIPTS,
    CASED,
    EXACT,
    POINTS,
    RANK,
    TEXT,
    WORDS,
    Cell,
    rules_now,
)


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
            pieces = _combining_blanks(pieces)  # (at Text the blank is a counted edit and the pieces stay apart)
    if not gold and "space_charged" in rules and "quantity_spec" in rules and not keep_marks:
        pieces = _glyph_marks(pieces, tokens)
    inside = _bracket_context(tokens) if "quantity_spec" in rules else None
    if inside is not None:
        pieces = list(_split_lists(tokens, pieces, inside))
    signed: list[int] = []  # cells that follow a formula's sign: a window does not start at them
    mixed: list[int] = []  # the implied boundary cells of a mixed number written with a fraction glyph
    for x, (i, t) in enumerate(pieces):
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
            and not any(ch.isalnum() or ch in _SUPERSCRIPTS for ch in t.text)
            and i > 0
            and tokens[i - 1].end == tokens[i].start
            and tokens[i - 1].cls not in (SPACE, BREAK)
        ):
            # 1117 12:10 C / 11:50 (1): a raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it is a Mark with a free blank before it: a gold `Name ‡` meets it at
            # Cased/Words k0 and for one edit at Text (the glyph's Mark and the gold's plain symbol)
            out.append(Cell(" ", "s", i, False, False, True, group))
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "m", i, j == 0, j == len(t.text) - 1, cased, group, touch=True))
            continue
        if (
            t.cls == MARK
            and cased
            and "marks_free" in rules
            and not keep_marks
            and not (not gold and "quantity_spec" in rules and _between_digits(tokens, i))  # B20: a mark between digits is no space
            and not (gold and "quantity_spec" in rules and t.text and all(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹" for ch in t.text))
        ):
            if not gold and "sup_digits" in rules and _sup_digits(tokens, i):
                # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
                # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
                in_word = "space_charged" in rules and _inside_word(tokens, i)  # 02:55 (a): a Mark inside a word costs one at every point
                for x, d in enumerate(t.text):
                    out.append(Cell(_SUPERSCRIPTS[int(d)], "m", i, False, x == len(t.text) - 1, False, group) if in_word else Cell(d, "d", i, False, x == len(t.text) - 1, True, group))
            elif not gold and "quantity_spec" in rules and t.text and all(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹" for ch in t.text):
                # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own reading): the page's, free to leave out
                for x, d in enumerate(t.text):
                    out.append(Cell(d, "m", i, x == 0, x == len(t.text) - 1, True, group))
            continue
        if t.cls == SPACE and "mathblank" in t.markup:
            out.append(Cell(" ", "s", i, False, False, True, group))  # 09:15 (3): free to insert, to delete and to match
            continue
        if t.cls == SPACE and "quantity_spec" in rules and _signed_after_unit(tokens, i):
            # spec Q1: the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
            out.append(Cell(" ", "e", i, True, True, False, group))
            continue
        if t.cls == SPACE:
            _space_cells(out, x, i, pieces, tokens, gold, rules, cased, keep_marks, group, seen)
        elif t.cls == BREAK and "row_windows" in rules and (seams := _seam_break(tokens, i)):
            out.extend(Cell(" ", "s", i, False, False, False, group, seam=True) for _ in range(seams))  # B: one blank per seam, never free
        elif t.cls == BREAK:
            free = cased and "break_free" in rules
            edge = not (not gold and "space_charged" in rules)  # SP: nor on a break: the gold blank matched by it would leave the deleted word's blank uncharged
            out.append(Cell(" ", "b", i, edge, edge, free, group))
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
            # a signed `<sup>` exponent after a word (`5 x<sup>-1</sup>`) is the sign and its digits, as `x⁻¹` reads (v1.5j: the forms are equal)
            out.append(Cell("-", "c", i, True, False, False, group))
            out.extend(Cell(ch, "n", i, False, False, False, group) for ch in t.canon[1:])
            out[-1] = out[-1]._replace(end=True)
        elif t.cls == QTY and "qty_atomic" in rules:
            _quantity_cells(out, i, t, tokens, rules, r, cased, gold, group, mixed)
        elif t.cls == WORD and text and "quantity_spec" in rules and (cand := _unit_word(pieces, x, r >= RANK[WORDS])):
            ident, kind = cand
            last = len(ident) - 1
            for j, ch in enumerate(ident):
                out.append(Cell(ch, kind, i, j == 0, j == last, False, group, False, r >= RANK[WORDS]))
        elif t.cls == SYM and "urun" in t.markup:
            out.append(Cell("___", "c", i, True, True, cased and not gold, group))  # 11:50 (5): a page's run with no gold counterpart is layout, free from Cased on (1 at Text); 11:03: a run of underscores is ONE cell, equal only to another run
        elif "quantity_spec" in rules and _exp_unit(tokens, i):
            last = len(t.text) - 1  # v1.5m M3: the unit's letters are exact cells, equal only to the same spelling
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "u", i, j == 0, j == last, False, group))
        else:
            _symbol_cells(out, x, i, t, pieces, tokens, inside, gold, rules, r, cased, keep_marks, free_marks, group, signed)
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
    return out


def _space_cells(out: list[Cell], x: int, i: int, pieces: list, tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool, keep_marks: bool, group: int, seen: tuple | None) -> None:
    """The cell of a space token under the rule state: free or charged, exact in a role change, with its window edges."""
    if "space_charged" in rules:
        # SP1: every space edit costs one at every level, gold side or output side; SP2: the unambiguous contexts stay free
        unit_gap = (
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and _unit_word(pieces, x + 1, True) is not None
        )
        run_gap = not gold and any(0 <= y < len(pieces) and "urun" in pieces[y][1].markup for y in (x - 1, x + 1))  # 11:50 (5): the blank beside a page's blank-field run goes with it
        free = cased and (unit_gap or run_gap or _space_free_context(tokens, i, rules, keep_marks))
    elif gold:
        free = cased or (  # a space of the gold is free from Cased on (one-sided, or squeezed); S1: beside a Mark from Text on
            "quantity_spec" in rules
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    else:
        joined = tokens[i].cls == SPACE and (
            _script_free(tokens, i) or ("cjk_latin_space" in rules and _cjk_latin(tokens, i))
        )
        # the space after a footnote mark left out of the reading is the mark's, no insertion
        after_mark = (
            "mark_space" in rules
            and not keep_marks
            and i > 0
            and tokens[i - 1].cls == MARK
            and "marks_free" in rules
        )
        if (  # spec 2 R2-2 / v1.5m: an output space beside a Mark costs nothing to insert, before it as after it
            "quantity_spec" in rules
            and "mark_space" in rules
            and not keep_marks
            and "marks_free" in rules
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == MARK
        ):
            after_mark = True
        unit_gap = (  # the space before a word that is also a unit (R19: free both ways inside a quantity)
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and _unit_word(pieces, x + 1, True) is not None
        )
        free = (cased and (joined or after_mark or unit_gap or "space_one_sided" not in rules)) or (
            "quantity_spec" in rules  # S1: an output space beside a Mark (read or left out) is free from Text on
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        gold
        and "digit_runs" in rules
        and "quantity_spec" not in rules  # spec: deleting the gold space before a letter is free from Cased on (C12)
        and prev is not None
        and prev.cls == QTY
        and prev.canon[-1:].isdecimal()
        and nxt is not None
        and nxt.cls == WORD
    ):
        # a space of the gold after a number is exact, as when the number was one atom: `220 qq` is
        # not `220qq`, a word glued to digits
        out.append(Cell(" ", "e", i, True, True, False, group))
    elif gold and "quantity_spec" in rules and prev is not None and nxt is not None and (_merge_role(tokens, i) or _role_change(tokens, i)):
        # spec v1.5k Q4: the space between a word and a Currency or a Code is exact (deleting it merges two roles)
        out.append(Cell(" ", "e", i, True, True, False, group))
    else:
        edge = not (not gold and "space_charged" in rules)  # SP (03:45): no window of the page opens or closes on a space, which would leave its gold neighbour's blank uncharged
        if not edge and not keep_marks:  # the law's windows are runs of tokens (1128): a window that opens on a Mark holds the space after it, one that closes on a Mark the space before it
            after = i > 0 and tokens[i - 1].cls == MARK
            # the blank after a Mark that opens a table cell is that cell's: the group of the content that follows
            moved = (
                after
                and "cell_windows" in rules
                and seen is not None
                and i + 1 < len(tokens)
                and tokens[i + 1].cls in CONTENT
                and tokens[i + 1].cell != seen[0]
                and not ("row_windows" in rules and _seams(seen[0], tokens[i + 1].cell, seen[1]))
            )
            out.append(Cell(" ", "s", i, after, i + 1 < len(tokens) and tokens[i + 1].cls == MARK, free, group + 1 if moved else group))
        else:
            out.append(Cell(" ", "s", i, edge, edge, free, group))


def _quantity_cells(out: list[Cell], i: int, t: Token, tokens: list[Token], rules: frozenset[str], r: int, cased: bool, gold: bool, group: int, mixed: list[int]) -> None:
    """The cells of an atomic quantity: sign or currency, number, blank and unit."""
    if _glyph_after_integer(tokens, i, t, rules):
        mixed.append(len(out))
        out.append(Cell(" ", "s", i, False, False, True, group))  # the implied boundary: a free blank
    head, blank, unit = (
        (quantity.split_unit if "quantity_spec" in rules else _split_unit)(t.canon)
        if "unit_after_number" in rules
        else (t.canon, "", "")
    )
    if r >= RANK[WORDS] and "quantity_spec" in rules:
        head = _EXPONENT.sub(lambda m: "e", head)
    if "quantity_spec" in rules and r < RANK[CASED] and "/" in head and _glyph_after_integer(tokens, i, t, rules):
        glyph = next((ch for ch in t.text if unicodedata.name(ch, "").startswith("VULGAR FRACTION")), None)
        if glyph is not None:
            # spec v1.5n-F: a fraction glyph is one cell, never equal to the spelled `1/2` at Text (gate1 B8: the same at Cased)
            head = regex.sub(r"\d+/\d+", glyph, head, count=1)
    lead = _split_currency(head) if "unit_after_number" in rules else None
    if lead is not None:
        # a currency sign (and a sign) before the number: an exact cell, the blank after it (one at
        # most), then the number
        sign, gap, num = lead
        suffix = not cased and "quantity_spec" in rules and _written_after(t)
        if suffix:
            raw = t.text.rstrip()
            spaced = len(raw) > 1 and raw[-2].isspace()  # `5 €` against `5€`: the blank costs one at Text (U6)
            out.append(Cell("after:spaced" if spaced else "after:glued", "c", i, True, False, False, group))  # `5€` against `€5`: the order is spelling at Text
        if cased and "quantity_spec" in rules and len(sign) > 1 and not sign.isalpha():
            sign = "".join(sorted(sign))  # `$-5` and `-$5` carry the same sign and currency
        if "quantity_spec" in rules and sign in quantity.ISO4217:
            # spec v1.5k Q1: the letters of an ISO code are ordinary letters that no edit inserts or deletes; a
            # lowercase `usd` binds as USD at Words (the fold), a case change is an edit at Text
            for j, ch in enumerate(sign):
                low = r >= RANK[WORDS]
                out.append(Cell(_lower(ch) if low else ch, "c", i, (not suffix) and j == 0, False, False, group, True))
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
        out.extend(_number_cells(head, i, True, True, group, rules))
    else:
        # the number and its unit are two exact cells; the space between them (one at most) is free in
        # the gold from Cased on and costs an edit in the output
        decade = unit == "s" and "quantity_spec" in rules and _decade(tokens, i, head)
        out.extend(_number_cells(head, i, True, decade, group, rules))
        if blank:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))


def _symbol_cells(out: list[Cell], x: int, i: int, t: Token, pieces: list, tokens: list[Token], inside: list[bool] | None, gold: bool, rules: frozenset[str], r: int, cased: bool, keep_marks: bool, free_marks: bool, group: int, signed: list[int]) -> None:
    """The cells of an ordinary token (a word, symbol, mark or math span): one per grapheme cluster, with the case, dash, digit, script and bullet rules."""
    word = t.cls == WORD
    body = t.canon if t.cls in (QTY, MATH) else t.text
    parts = _CLUSTER.findall(body)
    edges = "word_edges" in rules
    glue = "glue_edges" in rules and word
    wrap_edge = "wrap_edge" in rules and edges
    kind = "m" if t.cls == MARK else "c"  # a mark equals only a mark, never a letter or a quantity
    if inside is not None and t.cls == SYM and body == "," and inside[i]:
        kind = "l"  # a list comma: it does not split the digits around it (`(1, 2)`)
    for j, c in enumerate(parts):
        first = j == 0 or not edges or (glue and _glued(parts[j - 1], parts[j]))
        last = j == len(parts) - 1 or not edges or (glue and _glued(parts[j], parts[j + 1]))
        if wrap_edge and word:  # a word wrapped at a hyphen is inside its word: no edge at the wrap
            first = first and not (j == 0 and i > 0 and tokens[i - 1].cls == WRAP)
            nxt = tokens[i + 1].cls if i + 1 < len(tokens) else ""
            last = last and not (j == len(parts) - 1 and nxt == WRAP)
        if r >= RANK[WORDS] and word:
            c = "".join(_lower(x) for x in c) if len(c) > 1 else _lower(c)
            if "final_sigma" in rules and c == "ς":
                c = "σ"  # the capital has one lower case: ΚΟΣΜΟΣ is κοσμος
        if cased and t.cls == SYM and c in "\u2212\u2010\u2011\u2012\u2013\u2014\u2015\ufe63\uff0d" and "quantity_spec" in rules:
            c = "-"  # spec v1.5g: the dash variants are one dash at Cased/Words outside a Sign role
        if r >= RANK[WORDS] and t.cls == SYM and c == "X" and "quantity_spec" in rules:
            c = "x"  # S1: the dimension operator `X` is the `x` at Words
        if cased and t.cls == SYM and c == "х" and "quantity_spec" in rules:
            c = "x"  # spec v1.5 D10/Q8: the Cyrillic х between numbers is the dimension operator, an x at Cased
        digit = word and "digit_exact" in rules and (c[:1].isdigit() or _sign_of_word(parts, j))
        if (  # the decimal point inside a word between digits is one of the word's digits (`Summe1.240`)
            word
            and "quantity_spec" in rules
            and c in ".,"
            and 0 < j < len(parts) - 1
            and parts[j - 1][:1].isdigit()
            and parts[j + 1][:1].isdigit()
        ):
            digit = True
        if (  # the sign before a digit inside a formula is part of the number: `x^-2` is not `x^2`
            t.cls == SYM
            and "quantity_spec" in rules
            and (tokens[i].cls == MATH or tokens[i].math or (i > 0 and tokens[i - 1].text[-1:] in ("^", "_") and tokens[i - 1].cls in (SYM, WORD) and tokens[i - 1].end == t.start))
            and c in _MATH_SIGNS
            and x + 1 < len(pieces)
            and (pieces[x + 1][1].canon[:1].isdigit() or pieces[x + 1][1].text[:1].isdigit())
            and (pieces[x + 1][0] == i or (tokens[i].cls != MATH and pieces[x + 1][1].start == t.end))
        ):
            digit = True
            signed.append(len(out) + 1)
        if (  # spec v1.5b Q1: the dash of a unit exponent (`kg-1`) is part of the exponent it signs: an exact cell
            t.cls == SYM
            and "quantity_spec" in rules
            and c in ("-", "\u2212", "\u207b")
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == QTY
            and tokens[i + 1].canon[:1] == "-"
            and tokens[i + 1].text[:1] != "-"
            and tokens[i + 1].start == t.end
        ):
            if i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start or tokens[i - 1].text not in quantity.UNITS or _exp_context(tokens, i):
                kind = "n"
        if (  # spec v1.5c Q43: a subscript digit after a letter is a digit of the word, `CO₂` is `CO2` from Cased on
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUBSCRIPTS
            and x > 0
            and _index_base(pieces[x - 1][1], _SUBSCRIPTS, t)
        ):
            kind = "z"  # a subscript digit: equal to the plain digit of a word, never a bare number's witness
            first = False
            if cased:
                c = str(ord(c) - 0x2080)
        if (  # spec v1.5b Q6: a superscript digit glyph after a letter is the superscript, `m²` is not `m2`
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUPERSCRIPTS
            and x > 0
            and _index_base(pieces[x - 1][1], _SUPERSCRIPTS, t)
        ):
            kind, first = "g", False
            if "space_charged" in rules and not gold and pieces[x - 1][1].cls == WORD and pieces[x - 1][1].text not in quantity.UNITS:
                kind, first = "m", True  # 03:10 L6: only a listed unit's raised digit is its exponent; after any other word it is a Mark (`P⁹`)
        if (  # spec exponent law: a raised or lowered glyph inside a word, on a digit or other non-letter base, is printed, never flattened
            word
            and "quantity_spec" in rules
            and c in _SUBSCRIPTS + _SUPERSCRIPTS
            and j > 0
            and _word_script_base(parts, j) is False
        ):
            kind, digit, first = "g", False, False
        bullet = (
            cased
            and t.cls == SYM
            and c in _BULLETS
            and "bullet_free" in rules
            and (i == 0 or tokens[i - 1].cls == BREAK or (not gold and tokens[i - 1].line != t.line))
        )  # a bullet that starts a line (of the page or the gold) is free to leave out: a list marker
        if kind == "m" and c.isspace() and "quantity_spec" in rules:
            c = " "  # spec v1.5g: a no-break space inside a citation Mark is a space
            bullet = bullet or cased  # spec v1.5f: the spaces of a citation Mark are free at Cased/Words
        edge_mark = not gold and kind == "m" and "space_charged" in rules and "quantity_spec" in rules and ("sup" in t.markup or t.text.isdigit()) and not _inside_word(tokens, i)  # 02:55 (a): an output-only Mark at a token edge is free at every point
        out.append(Cell(c, "d" if digit else kind, i, first, last, bullet or (free_marks and kind == "m") or edge_mark, group))


def _raised_exponent_pass(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], pieces: list) -> None:
    """08:30/08:35: an output operand's raised digits are an exponent: one unit with the operand, never a free Mark."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        raised = _exponents(pieces, tokens)  # 08:30/08:35: an operand's raised digits are an exponent: one unit with the operand, never a free Mark
        for p, c in enumerate(out):
            if (c.tok, c.sym) in raised and p > 0 and c.kind in ("m", "d"):
                out[p] = Cell(c.sym, c.kind, c.tok, False, True, False, c.group)
                out[p - 1] = out[p - 1]._replace(end=False)


def _signed_starts(out: list[Cell], signed: list[int]) -> None:
    """A window does not start at a cell that follows a formula's sign."""
    for p in signed:
        if p < len(out):
            out[p] = out[p]._replace(start=False)


def _mixed_seams(out: list[Cell], mixed: list[int]) -> None:
    """A mixed number written with a fraction glyph is one protected value: no window starts or ends at its seam."""
    for p in mixed:  # one protected value: no window starts or ends at the seam
        out[p - 1] = out[p - 1]._replace(end=False)
        out[p + 1] = out[p + 1]._replace(start=False)


def _quantity_protection(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], r: int) -> None:
    """The quantity_spec passes: sign blanks, role-change flags, exponent protection, glue, unit words and the literal-reading window edges."""
    if "quantity_spec" in rules:
        x = 0
        while x < len(out):  # SS1: the one blank between a sign and its number costs 1 (a cell of its own), in both directions
            t = tokens[out[x].tok]
            if t.cls == QTY and len(t.text) > 2 and t.text[0] in "-\u2212\uff0d\ufe63+\uff0b\u00b1" and t.text[1] in " \u00a0\u202f\u2009" and t.text[2].strip() and (x == 0 or out[x - 1].tok != out[x].tok):
                last = x + 1 == len(out) or out[x + 1].tok != out[x].tok
                out[x] = out[x]._replace(end=False)
                out.insert(x + 1, Cell("\u2423", "s", out[x].tok, False, last, False, out[x].group))  # its own symbol: no page blank is this one
                x += 1
            elif t.cls == QTY and _CURRENCY_SPACED_SIGN.match(t.text) and (x == 0 or out[x - 1].tok != out[x].tok):
                y = x  # SS1b: `$ − 5`, `USD − 5`: the blank after the sign, before the number, is the same cell
                while y < len(out) and out[y].tok == out[x].tok and out[y].kind not in ("n", "d"):
                    y += 1
                if y < len(out) and out[y].tok == out[x].tok:
                    out[y - 1] = out[y - 1]._replace(end=False) if y - 1 >= x else out[y - 1]
                    out.insert(y, Cell("\u2423", "s", out[x].tok, False, False, False, out[x].group))
                    x = y
            x += 1
        if "quantity_spec" in rules:
            for x, c in enumerate(out):  # U2/SS1 (02:20): the sign after a blank behind a unit (`kg -1`) is a Sign, never the exponent of a unit (`kg-1`): a role change fails at every budget
                if c.kind == "q" and tokens[c.tok].text[:1] in ("-", "\u2212") and c.tok >= 2 and _signed_after_unit(tokens, c.tok - 1):
                    out[x] = c._replace(between=True)
        _protect_exponent_sign(tokens, out)
        _glyph_exponents(tokens, out, r == RANK[TEXT])
        _mark_glue(out, tokens, r >= RANK[WORDS] and "quantity_spec" in rules)
        _unit_character_words(tokens, out)
        for x, c in enumerate(out):  # spec v1.5n-R: in the literal reading no window opens inside a math span (its cells cost what they cost elsewhere)
            if tokens[c.tok].math and not gold:
                # a window neither starts nor ends inside the span: only at its opening and closing `$`
                edge_l = c.tok == 0 or not tokens[c.tok - 1].math
                edge_r = c.tok + 1 == len(tokens) or not tokens[c.tok + 1].math
                out[x] = c._replace(
                    start=c.start and edge_l and (x == 0 or out[x - 1].tok != c.tok),
                    end=c.end and edge_r and (x + 1 == len(out) or out[x + 1].tok != c.tok),
                )


def _raised_mark_touch(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L4: an output-only Mark may not touch a superscript digit."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        for x, c in enumerate(out):  # grid1 L4: an output-only Mark may not touch a superscript digit (`⁵<sup>1</sup>`): no free insertion beside it
            if c.kind == "m" and c.free and c.tok > 0:
                t = tokens[c.tok]
                prev = tokens[c.tok - 1]
                nxt = tokens[c.tok + 1] if c.tok + 1 < len(tokens) else None
                if (prev.cls == MARK and prev.end == t.start and prev.text in tuple(_SUPERSCRIPTS)) or (nxt is not None and nxt.cls == MARK and nxt.start == t.end and nxt.text in tuple(_SUPERSCRIPTS)):
                    out[x] = c._replace(free=False, glue=True)
            elif c.kind == "m" and c.sym in _SUPERSCRIPTS and (
                (c.tok + 1 < len(tokens) and tokens[c.tok + 1].cls == MARK and tokens[c.tok + 1].start == tokens[c.tok].end)
                or (c.tok > 0 and tokens[c.tok - 1].cls == MARK and tokens[c.tok - 1].end == tokens[c.tok].start)
            ):
                out[x] = c._replace(sym=c.sym + "+")  # a superscript digit with a Mark touching it is no gold's superscript digit: it never matches one


def _dash_and_code_flags(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """03:05 and grid1 L3: dash and standalone-code cell flags."""
    if "space_charged" in rules and "quantity_spec" in rules:
        for x, c in enumerate(out):  # 03:05 (i): an en or em dash is no separator (S2): its cell, read as `-`, is flagged so the separator law leaves it out
            if c.kind == "c" and c.sym == "-" and "typo_dash" in tokens[c.tok].markup:
                out[x] = c._replace(touch=True)
        for x, c in enumerate(out):  # 03:05 (ii): `kg-1` standing alone is a code (rule D): the exponent-like Number's digit is the code's digit, the hyphen a separator; flagged here so the digit and `kg 1`'s agree
            t = tokens[c.tok]
            if c.kind == "q" and c.sym[:1] in ("-", "\u2212") and t.cls == QTY and t.text[:1] not in ("-", "\u2212") and x > 0 and out[x - 1].kind == "c" and out[x - 1].sym in ("-", "\u2212") and out[x - 1].tok == c.tok - 1 and _standalone_word(tokens, c.tok - 2):
                out[x] = c._replace(touch=True)
        for x, c in enumerate(out):  # 03:05 (ii): the one digit after a standalone word and a blank (`kg 1`): the digit the code `kg-1` can be read as
            if c.kind == "n" and c.start and c.end and len(c.sym) == 1 and c.sym.isdigit() and x > 0 and out[x - 1].sym == " " and out[x - 1].kind in ("e", "s") and c.tok >= 2 and tokens[c.tok - 1].cls == SPACE and tokens[c.tok].cls == QTY and _standalone_word(tokens, c.tok - 2):
                out[x] = c._replace(touch=True)
        if not gold:
            for x, c in enumerate(out):  # grid1 L3: a digit glued after a dash continues the token (`B−5`, `m-5`): no window ends at the dash
                if c.kind == "c" and c.sym in ("-", "\u2212") and c.end and c.tok + 1 < len(tokens):
                    t, nxt = tokens[c.tok], tokens[c.tok + 1]
                    if t.cls == SYM and nxt.start == t.end and nxt.cls == QTY and nxt.text[:1].isdigit() and (x + 1 == len(out) or out[x + 1].tok != c.tok):
                        out[x] = c._replace(end=False)


def _phrase_script_starts(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L2: a window never opens at a phrase-script cluster glued to another script's character."""
    if not gold and "space_charged" in rules:
        for x, c in enumerate(out):  # grid1 L2: a window never opens at a phrase-script cluster glued to another script's character (`Bព្`, `-ါင`): the page's extra character is an insertion
            t = tokens[c.tok]
            if c.start and c.tok > 0 and (x == 0 or out[x - 1].tok != c.tok) and not c.sym.isspace():
                prev = tokens[c.tok - 1]
                if prev.end == t.start and prev.cls not in (SPACE, BREAK) and prev.text and reader.script_class(c.sym[0]) == reader.PHRASE and reader.script_class(prev.text[-1]) != reader.PHRASE:
                    out[x] = c._replace(start=False)


def _digit_run_cells(out: list[Cell], tokens: list[Token], rules: frozenset[str]) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space class; no Number forms across a seam."""
    if "digit_runs" in rules:
        _fix_digit_gaps(out)
        for x, c in enumerate(out):  # B (08:10): no Number forms across a seam: the seam that would be a group's blank (`1`|`000`) is no blank of a gold group
            if c.seam and c.kind == "n" and _group_seam(tokens, c.tok):
                out[x] = c._replace(sym="\u2423")
        if "quantity_spec" in rules:
            for x in range(1, len(out) - 1):  # D: the blank of a digit group is one cell on both sides (the gold's was exact before a decimal: `12\xa0345,5` was not its own match)
                if (
                    out[x].kind == "e"
                    and out[x].sym == " "
                    and tokens[out[x].tok].cls == SPACE
                    and out[x - 1].kind == out[x + 1].kind == "n"
                    and out[x - 1].tok != out[x + 1].tok
                ):
                    out[x] = out[x]._replace(kind="n")
        if "quantity_spec" in rules:
            for x, c in enumerate(out):  # D/S4 (02:20): the separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at every point: a change is free
                if c.kind == "n" and c.sym in ("\u2009", "\u202f", "\u00a0"):
                    out[x] = c._replace(sym=" ")


def _rejoin_combining_marks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """02:10 rule 5 / L2: a blank before a combining mark is an extraction artefact: the mark rejoins its base."""
    if "quantity_spec" in rules and "space_charged" in rules:
        merged: list[Cell] = []
        x = 0
        while x < len(out):  # 02:10 rule 5 / L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artefact: the mark rejoins its base, the blank is an ordinary space after them
            c = out[x]
            if (
                x > 0 and out[x - 1].kind == "c" and x + 2 < len(out)
                and c.kind == "c"
                and not c.sym.isspace()
                and out[x + 1].kind == "s"
                and out[x + 1].sym == " "
                and out[x + 2].kind == "c"
                and unicodedata.category(out[x + 2].sym[:1]) in ("Mn", "Mc")
                and tokens[out[x + 1].tok].cls == SPACE
            ):
                sp, mk = out[x + 1], out[x + 2]
                sym = unicodedata.normalize("NFC", c.sym + mk.sym)
                merged.append(sp._replace(start=False, end=False, free=cased or sp.free))  # the blank goes before the rejoined cluster, so every window that holds the cluster holds it
                merged.append(c._replace(sym=sym, end=mk.end))
                x += 3
                continue
            merged.append(c)
            x += 1
        out = merged
    return out


def _fullwidth_blanks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """D9 under SP: a fullwidth mark carries its typographic blank, a free optional one."""
    if cased and "quantity_spec" in rules and "space_charged" in rules:
        grown: list[Cell] = []
        for c in out:  # D9 under SP: a fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is `(1，2)`)
            grown.append(c)
            t = tokens[c.tok]
            if "typo_dash" in t.markup and c.end and ((c.kind == "c" and t.cls == SYM and t.canon not in ("-", "\u2212")) or (t.cls == QTY and c.sym == "," and c.kind in ("l", "n", "c"))):
                grown.append(Cell(" ", "s", c.tok, False, False, True, c.group))
        out = grown
    return out


def _gold_word_bundles(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool) -> None:
    """Spec W4: deleting a gold word costs its letters, its gold blank is free (an exact one too); the cells of a gold blank record the words that go with it."""
    if gold and cased and "quantity_spec" in rules:
        per_tok = collections.Counter(c.tok for c in out)  # a word's cells are one run: its length is the count of its token
        for x, c in enumerate(out):  # spec W4: deleting a gold word costs its letters, its gold blank is free, an exact one too
            if c.kind == "e" and tokens[c.tok].cls == SPACE and not _signed_after_unit(tokens, c.tok):  # Q1: the blank of `kg -1` goes with no word (deleting the unit leaves the exponent `-1` of `kg-1` standing as a number)
                before = after = 0
                if x and tokens[out[x - 1].tok].cls == WORD:
                    before = per_tok[out[x - 1].tok]
                    if x - before > 0 and out[x - before - 1].kind not in ("s", "e", "b"):
                        before = 0  # the cell left of the word is glued to it: deleting the word and the blank would merge two roles
                if x + 1 < len(out) and tokens[out[x + 1].tok].cls == WORD:
                    after = per_tok[out[x + 1].tok]
                    if x + 1 + after < len(out) and out[x + 1 + after].kind not in ("s", "e", "b"):
                        after = 0  # likewise on the right
                if before and x - before > 0:
                    left = next((out[y] for y in range(x - before - 1, -1, -1) if out[y].kind not in ("s", "e", "b")), None)
                    if left is not None and left.kind in EXACT and x + 1 < len(out) and out[x + 1].kind in EXACT:
                        before = 0  # deleting the word and its blanks would join two exact cells (`1 to 2` -> `12`): a merge
                if after and x > 0:
                    right = next((out[y] for y in range(x + 1 + after, len(out)) if out[y].kind not in ("s", "e", "b")), None)
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


def _affiliation_marks_free(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool) -> list[Cell]:
    """1117 (d): a run of raised letters the page glues after a word (an affiliation or footnote mark) is free to leave out from Cased on."""
    if not gold and cased and "quantity_spec" in rules and "space_charged" in rules:
        # 1117 (d): a run of raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`, `<sup>abc</sup>`) is an affiliation or footnote mark: free to leave out from Cased on
        lead: dict[int, bool] = {}
        free_tok: set[int] = set()
        for c in out:
            t = tokens[c.tok]
            if "sup" in t.markup and t.cls in (WORD, SYM) and c.kind not in EXACT:
                x = c.tok
                while x > 0 and (("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start) or (
                        tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - 2].markup)):
                    x -= 1
                glued = x > 0 and tokens[x - 1].cls == WORD and tokens[x - 1].end == tokens[x].start and "sup" not in tokens[x - 1].markup
                apart = x > 1 and tokens[x - 1].cls == SPACE and tokens[x - 2].cls in (WORD, SYM, QTY) and "sup" not in tokens[x - 2].markup  # 1117 (2): blank-separated
                lead[c.tok] = glued or apart
                if apart:
                    free_tok.add(x - 1)  # the blank before the run goes with it
                if lead[c.tok]:
                    free_tok.update(y for y in range(x, c.tok + 1) if tokens[y].cls == SPACE)  # the run's own blanks
        out = [c._replace(free=True) if (lead.get(c.tok) or c.tok in free_tok) else c for c in out]
    return out
