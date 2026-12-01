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

import collections
import dataclasses
import unicodedata

import regex

from omni_parse_bench.math import quantity
from omni_parse_bench.reading import reader
from omni_parse_bench.chain.core import (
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
from omni_parse_bench.reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from omni_parse_bench.chain.cell_build.raised import (
    _free_raised_blanks,
    _no_alnum_or_raised,
    _raised_mark_touch,
    _raised_run,
    _sup_digits,
)
from omni_parse_bench.chain.cell_build.exponents import (
    _EXPONENT,
    _exp_context,
    _glyph_marks,
    _raised_exponent_pass,
)
from omni_parse_bench.chain.cell_build.units import (
    _after_glued_pm,
    _between_digits,
    _decade,
    _digit_run_cells,
    _exp_unit,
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
from omni_parse_bench.chain.cell_build.roles import _glued, _inside_word, _sign_of_word
from omni_parse_bench.chain.cell_build.spacing import (
    _BULLETS,
    _CLOSERS,
    _OPENERS,
    _affiliation_marks_free,
    _block_wrap,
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
            and _no_alnum_or_raised(t.text)
            and i > 0
            and ((tokens[i - 1].end == tokens[i].start and tokens[i - 1].cls not in (SPACE, BREAK))
                 or (i > 1 and tokens[i - 1].cls == SPACE and tokens[i - 2].cls not in (SPACE, BREAK)))
        ):
            # 1117 12:10 C / 11:50 (1): a raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it
            # is a Mark with a free blank before it: a gold `Name ‡` meets it at
            # Cased/Words k0 and for one edit at Text (the glyph's Mark and the gold's plain symbol)
            # 09:25(1)/09:15(2): at Text the run is the plain run of the same glyphs, glued as written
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
        ):
            if not gold and "sup_digits" in rules and _sup_digits(tokens, i):
                # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
                # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
                # 02:55 (a): a Mark inside a word costs one at every point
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
            continue
        if t.cls == SPACE and "mathblank" in t.markup:
            # 09:15 (3): free to insert, to delete and to match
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
            # B: one blank per seam, never free
            out.extend(Cell(" ", "s", i, False, False, False, group, seam=True) for _ in range(seams))
        elif (
            t.cls == BREAK and not gold and "space_charged" in rules and "wrap_edge" in rules
            and _hyphen_seam(tokens, i)
        ):
            # 14:55: the seam of two blocks after a hyphen is a blank, no Wrap: it costs what a table-cell
            # seam costs
            out.append(Cell(" ", "s", i, False, False, False, group, seam=True))
        elif t.cls == BREAK and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i - 1):
            # c3.4: the line break after a gold's line-end hyphen, as the page's Wrap
            out.append(Cell(" ", "b", i, False, "wrap_edge" not in rules, True, group))
        elif t.cls == SYM and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i):
            # c3.4 (v1.5f/m): a Wrap is free in either direction: a gold's line-end hyphen is free to keep or
            # drop
            edge = "wrap_edge" not in rules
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
                # SD:586-587 (later than W2, SD:269): the seam of two blocks between letters or digits is a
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
            # reads (v1.5j: the forms are equal)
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
            # 11:50 (5): a page's run with no gold counterpart is layout, free from Cased on (1 at Text);
            # 11:03: a run of underscores is ONE cell, equal only to another run
            out.append(Cell("___", "c", i, True, True, cased and not gold, group))
        elif "quantity_spec" in rules and _exp_unit(tokens, i):
            # v1.5m M3: the unit's letters are exact cells, equal only to the same spelling
            last = len(t.text) - 1
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "u", i, j == 0, j == last, False, group))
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
                # 1117 17:35 (c): a raised digit the page sets after a blank (`Name <sup>1</sup>`) is no
                # gold's plain digit, spaced or glued: it never matches one
                out[x] = c._replace(sym=c.sym + "+")
    if not gold and text and "quantity_spec" in rules and "space_charged" in rules and not keep_marks:
        out = _free_raised_blanks(out, tokens, cased)
    return out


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
    # QS:79: the fraction slash U+2044 (NFKC writes a vulgar fraction with it) is the ASCII fraction stroke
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
            # spec v1.5n-F: a fraction glyph is one cell, never equal to the spelled `1/2` at Text (gate1 B8:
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
            # `5 €` against `5€`: the blank costs one at Text (U6)
            spaced = len(raw) > 1 and raw[-2].isspace()
            # `5€` against `€5`: the order is spelling at Text
            out.append(Cell("after:spaced" if spaced else "after:glued", "c", i, True, False, False, group))
        if cased and "quantity_spec" in rules and len(sign) > 1 and not sign.isalpha():
            sign = "".join(sorted(sign))  # `$-5` and `-$5` carry the same sign and currency
        if "quantity_spec" in rules and sign in quantity.ISO4217:
            # spec v1.5k Q1: the letters of an ISO code are ordinary letters that no edit inserts or deletes;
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


def _symbol_cells(
    out: list[Cell],
    x: int,
    i: int,
    t: Token,
    pieces: list,
    tokens: list[Token],
    inside: list[bool] | None,
    gold: bool,
    rules: frozenset[str],
    r: int,
    cased: bool,
    keep_marks: bool,
    free_marks: bool,
    group: int,
    signed: list[int],
) -> None:
    """The cells of an ordinary token (a word, symbol, mark or math span): one per grapheme cluster, with the
    case, dash, digit, script and bullet rules."""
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
            # 13:00 (a): a word wrapped at a block end (`hydro-</p><p>gen`) is as inside its word
            if "space_charged" in rules:
                first = first and not (j == 0 and _block_wrap(tokens, i - 3))
                last = last and not (j == len(parts) - 1 and _block_wrap(tokens, i))
        if (
            wrap_edge and t.cls == SYM and not gold and "space_charged" in rules
            and _block_wrap(tokens, i - 1)
        ):
            # no window starts at the hyphen of that wrap; one may end after it (M22b: a gold that ends in the
            # hyphen)
            first = False
        if r >= RANK[WORDS] and word:
            c = "".join(_lower(x) for x in c) if len(c) > 1 else _lower(c)
            if "final_sigma" in rules and c == "ς":
                c = "σ"  # the capital has one lower case: ΚΟΣΜΟΣ is κοσμος
        if (
            cased and t.cls == SYM and c in "\u2212\u2010\u2011\u2012\u2013\u2014\u2015\ufe63\uff0d"
            and "quantity_spec" in rules
        ):
            c = "-"  # spec v1.5g: the dash variants are one dash at Cased/Words outside a Sign role
        if r >= RANK[WORDS] and t.cls == SYM and c == "X" and "quantity_spec" in rules:
            c = "x"  # S1: the dimension operator `X` is the `x` at Words
        if cased and t.cls == SYM and c == "х" and "quantity_spec" in rules:
            # spec v1.5 D10/Q8: the Cyrillic х between numbers is the dimension operator, an x at Cased
            c = "x"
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
            and (
                tokens[i].cls == MATH or tokens[i].math
                or (
                    i > 0 and tokens[i - 1].text[-1:] in ("^", "_") and tokens[i - 1].cls in (SYM, WORD)
                    and tokens[i - 1].end == t.start
                )
            )
            and c in _MATH_SIGNS
            and x + 1 < len(pieces)
            and (pieces[x + 1][1].canon[:1].isdigit() or pieces[x + 1][1].text[:1].isdigit())
            and (pieces[x + 1][0] == i or (tokens[i].cls != MATH and pieces[x + 1][1].start == t.end))
        ):
            digit = True
            signed.append(len(out) + 1)
        # spec v1.5b Q1: the dash of a unit exponent (`kg-1`) is part of the exponent it signs: an exact cell
        if (
            t.cls == SYM
            and "quantity_spec" in rules
            and c in ("-", "\u2212", "\u207b")
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == QTY
            and tokens[i + 1].canon[:1] == "-"
            and tokens[i + 1].text[:1] != "-"
            and tokens[i + 1].start == t.end
        ):
            if (
                i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start
                or tokens[i - 1].text not in quantity.UNITS or _exp_context(tokens, i)
            ):
                kind = "n"
        # spec v1.5c Q43: a subscript digit after a letter is a digit of the word, `CO₂` is `CO2` from Cased
        # on
        if (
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
            if (
                "space_charged" in rules and not gold and pieces[x - 1][1].cls == WORD
                and pieces[x - 1][1].text not in quantity.UNITS
            ):
                # 03:10 L6: only a listed unit's raised digit is its exponent; after any other word it is a
                # Mark (`P⁹`)
                kind, first = "m", True
        # spec exponent law: a raised or lowered glyph inside a word, on a digit or other non-letter base, is
        # printed, never flattened
        if (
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
            and (
                i == 0
                or tokens[i - 1].cls == BREAK
                or (tokens[i - 1].cls == SPACE and tokens[i - 1].soft)
                or (not gold and tokens[i - 1].line != t.line)
            )
        )  # a bullet that starts a line (of the page or the gold; after a source newline too) is free
        if kind == "m" and c.isspace() and "quantity_spec" in rules:
            c = " "  # spec v1.5g: a no-break space inside a citation Mark is a space
            bullet = bullet or cased  # spec v1.5f: the spaces of a citation Mark are free at Cased/Words
        # 02:55 (a): an output-only Mark at a token edge is free at every point
        edge_mark = (
            not gold and kind == "m" and {"marks_free", "space_charged", "quantity_spec"} <= rules
            and ("sup" in t.markup or t.text.isdigit()) and not _inside_word(tokens, i)
        )
        out.append(
            Cell(
                c,
                "d" if digit else kind,
                i,
                first,
                last,
                bullet or (free_marks and kind == "m") or edge_mark,
                group,
            )
        )


def _latin_letter(ch: str) -> bool:
    """A Latin letter: the merge `pH₂` of a word and a Code is a role change inside one script (a Cyrillic
    word before `H₂O`, or the end of a math span, is no such word)."""
    return bool(ch) and ch.isalpha() and unicodedata.name(ch, "").startswith("LATIN")


def _dash_and_code_flags(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """03:05 and grid1 L3: dash and standalone-code cell flags."""
    if "space_charged" in rules and "quantity_spec" in rules:
        # 03:05 (i): an en or em dash is no separator (S2): its cell, read as `-`, is flagged so the separator
        # law leaves it out
        for x, c in enumerate(out):
            if c.kind == "c" and c.sym == "-" and "typo_dash" in tokens[c.tok].markup:
                out[x] = c._replace(touch=True)
        # 03:05 (ii): `kg-1` standing alone is a code (rule D): the exponent-like Number's digit is the code's
        # digit, the hyphen a separator; flagged here so the digit and `kg 1`'s agree
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if (
                c.kind == "q" and c.sym[:1] in ("-", "\u2212") and t.cls == QTY
                and t.text[:1] not in ("-", "\u2212") and x > 0 and out[x - 1].kind == "c"
                and out[x - 1].sym in ("-", "\u2212") and out[x - 1].tok == c.tok - 1
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
        # 03:05 (ii): the one digit after a standalone word and a blank (`kg 1`): the digit the code `kg-1`
        # can be read as
        for x, c in enumerate(out):
            if (
                c.kind == "n" and c.start and c.end and len(c.sym) == 1 and c.sym.isdigit() and x > 0
                and out[x - 1].sym == " " and out[x - 1].kind in ("e", "s") and c.tok >= 2
                and tokens[c.tok - 1].cls == SPACE and tokens[c.tok].cls == QTY
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
            elif (gold and c.kind == "n" and len(c.sym) == 1 and c.sym.isdigit() and c.tok >= 2
                    and tokens[c.tok].cls == QTY and tokens[c.tok].text.isdigit()
                    and len(tokens[c.tok].text) <= 3
                  and tokens[c.tok - 1].cls == SPACE and _standalone_word(tokens, c.tok - 2)):
                # 1117 17:35: the digits of a short run after a word and a blank (`p 12`) meet a raised run as
                # the one digit does
                out[x] = c._replace(touch=True)
        if not gold:
            # grid1 L3: a digit glued after a dash continues the token (`B−5`, `m-5`): no window ends at the
            # dash
            for x, c in enumerate(out):
                if c.kind == "c" and c.sym in ("-", "\u2212") and c.end and c.tok + 1 < len(tokens):
                    t, nxt = tokens[c.tok], tokens[c.tok + 1]
                    if (
                        t.cls == SYM and nxt.start == t.end and nxt.cls == QTY and nxt.text[:1].isdigit()
                        and (x + 1 == len(out) or out[x + 1].tok != c.tok)
                    ):
                        out[x] = c._replace(end=False)


def _phrase_script_starts(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L2: a window never opens at a phrase-script cluster glued to another script's character."""
    if not gold and "space_charged" in rules:
        # grid1 L2: a window never opens at a phrase-script cluster glued to another script's character (`Bព្`,
        # `-ါင`): the page's extra character is an insertion
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if c.start and c.tok > 0 and (x == 0 or out[x - 1].tok != c.tok) and not c.sym.isspace():
                prev = tokens[c.tok - 1]
                if (
                    prev.end == t.start and prev.cls not in (SPACE, BREAK) and prev.text
                    and reader.script_class(c.sym[0]) == reader.PHRASE
                    and reader.script_class(prev.text[-1]) != reader.PHRASE
                ):
                    out[x] = c._replace(start=False)


def _gold_word_bundles(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool,
) -> None:
    """Spec W4: deleting a gold word costs its letters, its gold blank is free (an exact one too); the cells
    of a gold blank record the words that go with it."""
    if gold and "quantity_spec" in rules and "space_charged" in rules:
        # Q4 (17:55): a gold word, one blank and a Code (a word with a digit, or a letter with a subscript
        # digit glued) against the page's merged `pH₂`: three edits at Text and Words
        for x, c in enumerate(out):
            i = c.tok
            if (c.kind == "s" and c.sym == " " and tokens[i].cls == SPACE and 0 < i < len(tokens) - 2
                    and tokens[i - 1].cls == WORD and tokens[i + 1].cls == WORD
                    and tokens[i - 1].end == tokens[i].start
                    and not tokens[i - 1].math and not tokens[i + 1].math
                    and _latin_letter(tokens[i - 1].text[-1:]) and tokens[i + 1].start == tokens[i].end
                    and _latin_letter(tokens[i + 1].text[:1])
                    and (
                        any(ch.isdigit() for ch in tokens[i + 1].text)
                        or (
                            tokens[i + 2].cls == SYM and tokens[i + 2].start == tokens[i + 1].end
                            and tokens[i + 2].text in _SUBSCRIPTS
                        )
                    )):
                out[x] = c._replace(role=3, free=False)
    if gold and cased and "quantity_spec" in rules:
        # a word's cells are one run: its length is the count of its token
        per_tok = collections.Counter(c.tok for c in out)
        # spec W4: deleting a gold word costs its letters, its gold blank is free, an exact one too
        for x, c in enumerate(out):
            # Q1: the blank of `kg -1` goes with no word (deleting the unit leaves the exponent `-1` of `kg-1`
            # standing as a number)
            if c.kind == "e" and tokens[c.tok].cls == SPACE and not _signed_after_unit(tokens, c.tok):
                before = after = 0
                if x and tokens[out[x - 1].tok].cls == WORD:
                    before = per_tok[out[x - 1].tok]
                    if x - before > 0 and out[x - before - 1].kind not in ("s", "e", "b"):
                        # the cell left of the word is glued to it: deleting the word and the blank would
                        # merge two roles
                        before = 0
                if x + 1 < len(out) and tokens[out[x + 1].tok].cls == WORD:
                    after = per_tok[out[x + 1].tok]
                    if x + 1 + after < len(out) and out[x + 1 + after].kind not in ("s", "e", "b"):
                        after = 0  # likewise on the right
                if before and x - before > 0:
                    left = next(
                        (out[y] for y in range(x - before - 1, -1, -1) if out[y].kind not in ("s", "e", "b")),
                        None,
                    )
                    if (
                        left is not None and left.kind in EXACT and x + 1 < len(out)
                        and out[x + 1].kind in EXACT
                    ):
                        # deleting the word and its blanks would join two exact cells (`1 to 2` -> `12`): a
                        # merge
                        before = 0
                if after and x > 0:
                    right = next(
                        (
                            out[y] for y in range(x + 1 + after, len(out))
                            if out[y].kind not in ("s", "e", "b")
                        ),
                        None,
                    )
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


_CLUSTER = regex.compile(r"\X")


def _lower(c: str) -> str:
    if c == "İ":
        return "i"
    low = c.lower()
    return low if len(low) == len(c) else c


_GROUPED = regex.compile(r"\d{3}(?!\d)")


def _bracket_context(tokens: list[Token]) -> list[bool]:
    """For each token, whether it stands inside a CLOSED bracket of its own line and cell (spec section 2.2:
    an explicit bracket or tuple context; v1.5k Q8: an unclosed `(` is no list context). One pass; a line or
    cell boundary leaves every open bracket unclosed."""
    inside = [False] * len(tokens)
    stack: list[int] = []
    at = None
    for x, t in enumerate(tokens):
        key = (t.line, t.cell)
        if t.cls == BREAK or key != at:
            stack, at = [], key
        if t.cls == SYM and t.text in _OPENERS:
            stack.append(x)
        elif t.cls == SYM and t.text in _CLOSERS and stack:
            # a MATCHED pair (Q8): the closer is the kind of the innermost open bracket; `(1, 2]` is no list
            # context
            if tokens[stack[-1]].text == _OPENERS[_CLOSERS.index(t.text)]:
                for y in range(stack.pop() + 1, x):
                    inside[y] = True
    return inside


def _list_parts(canon: str) -> list[str]:
    """The numbers of a comma list a quantity's spelling may also be read as: `1.13,3.99` -> `1.13`, `3.99`; a
    comma before exactly three digits that follow a group of one to three is a grouping comma, not a
    separator."""
    parts = canon.split(",")
    if any(regex.match(r"0\d", p) for p in parts[1:]):
        # a part that starts with a zero and has more digits (`0,0295`) is no list element: a decimal comma,
        # one number
        return [canon]
    out = [parts[0]]
    for p in parts[1:]:
        if _GROUPED.match(p) and regex.search(r"(?<!\d)\d{1,3}$", out[-1]):
            out[-1] += "," + p
        else:
            out.append(p)
    return out


def _split_lists(tokens: list[Token], pieces, inside: list[bool]):
    """Spec section 2.2 (R2-2): inside a bracket or tuple a number written `a,b` with no space may also be
    read as the list `a`, `,`, `b`, so a gold that writes the list with a space aligns with it at Cased and
    Words. The spelling as one protected span stays the reading at Text."""
    for i, t in pieces:
        if t.cls == QTY and "," in t.canon and inside[i]:
            parts = _list_parts(t.canon)
            if len(parts) > 1:
                for n, part in enumerate(parts):
                    if n:
                        yield i, dataclasses.replace(t, cls=SYM, text=",", canon=",")
                    yield i, dataclasses.replace(t, text=part, canon=part)
                continue
        yield i, t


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
                # v1.5d: not exposed to a bare number
                Cell(str(value), "q", i, not (bound and "quantity_spec" in rules), True, False, group)
                if value < 0
                else Cell(f"^{value}", "u", i, False, False, False, group)
            )
        else:
            cells.extend(Cell(c, "u", i, False, False, False, group) for c in str(value))
    return cells[:-1] + [cells[-1]._replace(end=True)]


def _standalone_word(tokens: list[Token], w: int) -> bool:
    """The word at `w` stands alone (`kg-1` is a code, rule D): no unit or number before it, nor a unit
    operator glued to it."""
    if w < 0 or tokens[w].cls != WORD:
        return False
    if w == 0:
        return True
    prev = tokens[w - 1]
    if prev.cls in (SPACE, BREAK):
        p2 = tokens[w - 2] if w >= 2 else None
        return p2 is None or not (p2.cls == QTY or (p2.cls == WORD and p2.text in quantity.UNITS))
    return False


def _word_script_base(parts: list[str], j: int) -> bool:
    """Whether the glyph run that part `j` of a word belongs to stands on a letter (`CO₂`): False when its
    base is a digit or another character that is no letter (`kg10₅`, `)₂`)."""
    k = j - 1
    while k >= 0 and parts[k] in _SUBSCRIPTS + _SUPERSCRIPTS:
        k -= 1
    return k >= 0 and parts[k][-1:].isalpha()


def _index_base(prev: Token, glyphs: str, t: Token) -> bool:
    """Whether `t`, a glyph digit, follows a Word or a glyph digit of the same kind directly (`CO₂₃`)."""
    return prev.end == t.start and (
        prev.cls == WORD or (prev.cls == SYM and prev.text in glyphs)
        or (prev.cls == QTY and prev.canon[-1:].isdigit())
    )


