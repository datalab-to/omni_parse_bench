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
import functools
import unicodedata

import regex

from omni_parse_bench.math import mathread, quantity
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
    _read_gold,
    reader_rules,
    rules_now,
)
from omni_parse_bench.chain.cost import _script_glyph
from omni_parse_bench.reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token

# `_mark_glue` only needs to try prefixes up to the longest known unit. Longer
# prefixes cannot equal any member of `quantity.UNITS`.
_MAX_UNIT_LENGTH = max(map(len, quantity.UNITS), default=0)


_SUB_DIGITS = {ch: str(d) for d, ch in enumerate(_SUBSCRIPTS)} | {"\u208b": "-"}


def _raised_token(t: Token) -> bool:
    """A token written raised or lowered by markup: inside `<sup>`/`<sub>`. A superscript glyph is baseline
    text here (grid1 L4: a gold `⁵` is not `⁵<sup>1</sup>`)."""
    return "sup" in t.markup or "sub" in t.markup


_RUN = (WORD, QTY, SYM, SPACE)


def _reread_runs(line: list[Token]) -> list[Token]:
    """The digits of a wholly raised line were read one by one (`₁₂%`); read each run of plain tokens of it
    again as the text it now is (`12%`), keeping the block, line, cell, soft blanks and the other markup."""
    result: list[Token] = []
    k = 0
    while k < len(line):
        j = k
        while j < len(line) and line[j].cls in _RUN:
            j += 1
        run = line[k:j]
        if len(run) < 2 or not any(t.cls in (QTY, SYM) for t in run):
            result.extend(line[k:max(j, k + 1)])
            k = max(j, k + 1)
            continue
        base = run[0].start
        at = {t.start - base + off: t for t in run for off in range(len(t.text))}
        fresh = reader.tokenize("".join(t.text for t in run), output=True, rules=reader_rules())
        if not all(f.end - f.start == len(f.text) and f.start in at for f in fresh):
            result.extend(run)
        else:
            for f in fresh:
                o = at[f.start]
                result.append(dataclasses.replace(
                    f, block=o.block, line=o.line, start=base + f.start, end=base + f.end,
                    markup=o.markup, cell=o.cell, soft=o.soft and f.cls == SPACE,
                ))
        k = j
    return result


def wholly_raised_as_baseline(tokens: list[Token]) -> list[Token]:
    """1117 c3.4-Y: a raised or lowered digit counts as raised (an exponent, a subscript, a footnote Mark)
    only next to baseline text on its line (the tokens between two Breaks). A line wholly inside `<sup>` or
    `<sub>` reads as baseline text: its tokens lose the markup, its subscript glyphs and lone raised digits
    read as the digits they are. Returns `tokens` itself when no line is such."""
    out, a, spans = None, 0, []
    n = len(tokens)
    while a < n:
        b = a
        while b < n and tokens[b].cls != BREAK:
            b += 1
        line = tokens[a:b]
        if (
            any("sup" in t.markup or "sub" in t.markup for t in line)
            and not any(
                t.cls in (WORD, QTY, SYM, MATH, MARK) and t.text and not _raised_token(t) for t in line
            )
        ):
            if out is None:
                out = list(tokens)
            for k in range(a, b):
                t = tokens[k]
                if "sup" not in t.markup and "sub" not in t.markup:
                    continue
                text = "".join(_SUB_DIGITS.get(ch, ch) for ch in t.text)
                cls = QTY if t.cls in (MARK, SYM) and text.isdigit() else t.cls
                out[k] = dataclasses.replace(
                    t, cls=cls, text=text, canon=text if cls == QTY else t.canon, markup=frozenset(),
                )
            spans.append((a, b))
        a = b + 1
    for a, b in reversed(spans):
        out[a:b] = _reread_runs(out[a:b])
    return tokens if out is None else out


def _raised_run(text: str) -> bool:
    """A non-empty run of superscript digit glyphs."""
    return bool(text) and all(ch in _SUPERSCRIPTS for ch in text)


def _no_alnum_or_raised(text: str) -> bool:
    """Whether `text` holds no letter, digit or superscript digit glyph."""
    return not any(ch.isalnum() or ch in _SUPERSCRIPTS for ch in text)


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


def _word_seam(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: the characters on both sides of the space at `i` are letters or digits of any
    script (a combining mark counts as its base letter). No token beside it (a space at an edge), a Mark or a
    Math is no seam."""
    if i == 0 or i + 1 >= len(tokens):
        return False
    prev, nxt = tokens[i - 1], tokens[i + 1]
    if (
        prev.cls in (MARK, MATH, SPACE, BREAK)
        or nxt.cls in (MARK, MATH, SPACE, BREAK)
        or not prev.text
        or not nxt.text
    ):
        return False
    # the base of a trailing mark
    last = next(
        (ch for ch in reversed(prev.text) if unicodedata.category(ch) not in ("Mn", "Mc", "Me")),
        prev.text[-1],
    )
    first = nxt.text[0]
    if _is_currency(nxt) and nxt.canon[:1] == first:
        # spec v1.5 D13, W3m: an ISO code before a number is a currency sign, a sign beside it as for a
        # symbol: the blank before it is no letter seam
        return False
    return (last.isalnum() or unicodedata.category(last) in ("Mn", "Mc", "Me")) and (
        first.isalnum() or unicodedata.category(first) in ("Mn", "Mc", "Me")
    )


def _wrap_blank(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: the blank at `i` follows a hyphen that closes a word and precedes a letter (a
    line-end wrap candidate, `Anglo- Saxon`). The wrap reading (v1.5j/l: the same case on both sides is a
    Wrap, mixed case a compound hyphen) comes before the space charge and is not changed by it: this blank is
    no leftover blank beside punctuation, so the word-seam rule does not free it."""
    if i < 2 or i + 1 >= len(tokens):
        return False
    hyphen, before, after = tokens[i - 1], tokens[i - 2], tokens[i + 1]
    return (
        hyphen.cls == SYM and hyphen.text == "-" and before.cls == WORD and after.cls == WORD
        and after.text[:1].isalpha()
    )


def _wrap_closed(tokens: list[Token], i: int) -> bool:
    """The word after the blank at `i` is one that closes a phrase (`foo- and`), no wrap candidate (R2-8)."""
    return unicodedata.normalize("NFC", tokens[i + 1].text).lower() in quantity.WRAP_CLOSED


def _space_cells(
    out: list[Cell],
    x: int,
    i: int,
    pieces: list,
    tokens: list[Token],
    gold: bool,
    rules: frozenset[str],
    cased: bool,
    keep_marks: bool,
    group: int,
    seen: tuple | None,
) -> None:
    """The cell of a space token under the rule state: free or charged, exact in a role change, with its
    window edges."""
    # measurement: the space charge reads only at a seam of letters or digits; narrower than `space_charged`,
    # it wins
    letters_only = "space_charged_words" in rules
    if letters_only:
        rules = rules | {"space_charged"}
    if "space_charged" in rules:
        # SP1: every space edit costs one at every level, gold side or output side; SP2: the unambiguous
        # contexts stay free
        unit_gap = (
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and _unit_word(pieces, x + 1, True) is not None
        )
        # 11:50 (5): the blank beside a page's blank-field run goes with it
        run_gap = (
            not gold and any(0 <= y < len(pieces) and "urun" in pieces[y][1].markup for y in (x - 1, x + 1))
        )
        # a source newline that ends a line and the bullet that starts the next one: the newline is the line
        # start, as a <br> or a block end is (bullet_free)
        newline_bullet = (
            "bullet_free" in rules
            and tokens[i].soft
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == SYM
            and tokens[i + 1].text in _BULLETS
        )
        free = cased and (
            unit_gap or run_gap or newline_bullet or _space_free_context(tokens, i, rules, keep_marks)
        )
        if letters_only and not _word_seam(tokens, i) and not _wrap_blank(tokens, i):
            # a blank beside punctuation, a bracket or a symbol is typography: free both ways at every point
            free = True
        elif letters_only and _wrap_blank(tokens, i):
            if _wrap_closed(tokens, i):
                # a closed-class word is not joined across the break (R2-8), but the blank it leaves beside
                # the hyphen is a blank next to punctuation: free both ways at every point (SP-W addendum,
                # spec_decisions_v15.md:664-665: SP-W frees the whitespace left after the wrap reading)
                free = True
            else:
                # a line-end hyphen followed by white space always allows the hyphen-kept reading
                # (`Anglo- Saxon` is `Anglo-Saxon`): the blank is free, the hyphen stays exact; the
                # same-case joined reading is the Wrap's
                free = cased
    elif gold:
        # a space of the gold is free from Cased on (one-sided, or squeezed); S1: beside a Mark from Text on
        free = cased or (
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
        # spec 2 R2-2 / v1.5m: an output space beside a Mark costs nothing to insert, before it as after it
        if (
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
            # S1: an output space beside a Mark (read or left out) is free from Text on
            "quantity_spec" in rules
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        gold
        and "digit_runs" in rules
        # spec: deleting the gold space before a letter is free from Cased on (C12)
        and "quantity_spec" not in rules
        and prev is not None
        and prev.cls == QTY
        and prev.canon[-1:].isdecimal()
        and nxt is not None
        and nxt.cls == WORD
    ):
        # a space of the gold after a number is exact, as when the number was one atom: `220 qq` is
        # not `220qq`, a word glued to digits
        out.append(Cell(" ", "e", i, True, True, False, group))
    elif (
        gold and "quantity_spec" in rules and prev is not None and nxt is not None
        and (_merge_role(tokens, i) or _role_change(tokens, i))
    ):
        # spec v1.5k Q4: the space between a word and a Currency or a Code is exact (deleting it merges two
        # roles)
        out.append(Cell(" ", "e", i, True, True, False, group))
    else:
        # SP (03:45): no window of the page opens or closes on a space, which would leave its gold neighbour's
        # blank uncharged
        edge = not (not gold and "space_charged" in rules)
        # the law's windows are runs of tokens (1128): a window that opens on a Mark holds the space after it,
        # one that closes on a Mark the space before it
        if not edge and not keep_marks:
            after = i > 0 and tokens[i - 1].cls == MARK
            # the blank after a Mark that opens a table cell is that cell's: the group of the content that
            # follows
            moved = (
                after
                and "cell_windows" in rules
                and seen is not None
                and i + 1 < len(tokens)
                and tokens[i + 1].cls in CONTENT
                and tokens[i + 1].cell != seen[0]
                and not ("row_windows" in rules and _seams(seen[0], tokens[i + 1].cell, seen[1]))
            )
            out.append(
                Cell(
                    " ",
                    "s",
                    i,
                    after,
                    i + 1 < len(tokens) and tokens[i + 1].cls == MARK,
                    free,
                    group + 1 if moved else group,
                )
            )
        else:
            out.append(Cell(" ", "s", i, edge, edge, free, group))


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


_RAISED_MATH = regex.compile(r"\$[_^](?:\{(?![\d\s-])[^$]*\}|[^\d{}$\\])\$")
# a base then a lowered or raised NON-digit run (`$p_{H_2}$`): the run starts after the base's letters
_RAISED_MATH_TAIL = regex.compile(r"\$([^\s_^{}$\\]+)[_^](?:\{(?![\d\s-])[^$]*\}|[^\d{}$\\])\$")


def _raised_run_token(t: Token) -> bool:
    """A token that is a raised or lowered run of NON-digit characters (`<sup>b</sup>`, `<sub>merge</sub>`,
    `$_{x}$`, `$^{x}$`)."""
    if t.cls == MATH:
        return bool(_RAISED_MATH.fullmatch(t.text))
    if t.cls == MARK:
        # a raised glyph Mark (`‡`) the reader leaves without markup when text follows it
        return (
            bool(t.text) and not any(ch.isdigit() or ch in _SUPERSCRIPTS for ch in t.text)
            and not t.text.startswith("[")
        )
    return (
        t.cls in (WORD, SYM, MARK) and bool(t.text) and ("sup" in t.markup or "sub" in t.markup)
        and not any(ch.isdigit() or ch in _SUPERSCRIPTS or ch in _SUBSCRIPTS for ch in t.text)
    )


def _free_raised_blanks(out: list[Cell], tokens: list[Token], cased: bool = True) -> list[Cell]:
    """1117 11:50 / 12:40: a blank beside a raised or lowered NON-digit run (`Name <sup>b</sup>`,
    `p<sub>x</sub>`, `p$_{x}$`) is free from Cased on, one edit at Text, either side, gold or
    output: the gold's `Name b` and the page's glued run meet. The cell for the blank the page leaves out is
    free to insert; the page's own blank is free by `_space_free_context`. A raised DIGIT run is an exponent
    whose blank stays ordinary."""
    res: list[Cell] = []
    seen: dict[int, int] = {}
    for x, c in enumerate(out):
        t = tokens[c.tok]
        if c.kind != "s":
            seen[c.tok] = seen.get(c.tok, 0) + 1
            if (
                t.cls == MATH and not (res and res[-1].kind == "s")
                and (m := _RAISED_MATH_TAIL.fullmatch(t.text)) and seen[c.tok] == len(m[1]) + 1
            ):
                # 1117 (nested runs): the blank before the run inside a math span, as before `<sub>H</sub>`
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        prev = out[x - 1] if x else None
        if _raised_run_token(t) and c.kind != "s" and (prev is None or prev.tok != c.tok):
            j = c.tok - 1
            run_before = j >= 0 and _raised_run_token(tokens[j]) and tokens[j].end == t.start
            glued = (
                j >= 0 and tokens[j].end == t.start and tokens[j].cls not in (SPACE, BREAK) and not run_before
            )
            if glued and not (res and res[-1].kind == "s"):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        res.append(c)
        nxt = out[x + 1] if x + 1 < len(out) else None
        if (
            _raised_run_token(t) and c.kind != "s" and nxt is not None and nxt.tok != c.tok
            and nxt.kind != "s"
        ):
            nt = tokens[nxt.tok]
            # a lowered digit after the run joins it
            if (
                nt.start == t.end and nt.cls not in (SPACE, BREAK) and not _raised_run_token(nt)
                and not ("sub" in nt.markup or "sup" in nt.markup)
            ):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
    return res


def _latin_letter(ch: str) -> bool:
    """A Latin letter: the merge `pH₂` of a word and a Code is a role change inside one script (a Cyrillic
    word before `H₂O`, or the end of a math span, is no such word)."""
    return bool(ch) and ch.isalpha() and unicodedata.name(ch, "").startswith("LATIN")


def _raised_exponent_pass(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], pieces: list,
) -> None:
    """08:30/08:35: an output operand's raised digits are an exponent: one unit with the operand, never a free
    Mark."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # 08:30/08:35: an operand's raised digits are an exponent: one unit with the operand, never a free
        # Mark
        raised = _exponents(pieces, tokens)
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
    """A mixed number written with a fraction glyph is one protected value: no window starts or ends at its
    seam."""
    for p in mixed:  # one protected value: no window starts or ends at the seam
        out[p - 1] = out[p - 1]._replace(end=False)
        out[p + 1] = out[p + 1]._replace(start=False)


def _quantity_protection(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], r: int,
) -> None:
    """The quantity_spec passes: sign blanks, role-change flags, exponent protection, glue, unit words and the
    literal-reading window edges."""
    if "quantity_spec" in rules:
        x = 0
        # SS1: the one blank between a sign and its number costs 1 (a cell of its own), in both directions
        while x < len(out):
            t = tokens[out[x].tok]
            if (
                t.cls == QTY and len(t.text) > 2 and t.text[0] in "-\u2212\uff0d\ufe63+\uff0b\u00b1"
                and t.text[1] in " \u00a0\u202f\u2009" and t.text[2].strip()
                and (x == 0 or out[x - 1].tok != out[x].tok)
            ):
                last = x + 1 == len(out) or out[x + 1].tok != out[x].tok
                out[x] = out[x]._replace(end=False)
                # its own symbol: no page blank is this one
                out.insert(x + 1, Cell("\u2423", "s", out[x].tok, False, last, False, out[x].group))
                x += 1
            elif (
                t.cls == QTY and _CURRENCY_SPACED_SIGN.match(t.text)
                and (x == 0 or out[x - 1].tok != out[x].tok)
            ):
                # SS1b: `$ − 5`, `USD − 5`: the blank after the sign, before the number, is the same cell
                y = x
                while y < len(out) and out[y].tok == out[x].tok and out[y].kind not in ("n", "d"):
                    y += 1
                if y < len(out) and out[y].tok == out[x].tok:
                    out[y - 1] = out[y - 1]._replace(end=False) if y - 1 >= x else out[y - 1]
                    out.insert(y, Cell("\u2423", "s", out[x].tok, False, False, False, out[x].group))
                    x = y
            x += 1
        if "quantity_spec" in rules:
            # U2/SS1 (02:20): the sign after a blank behind a unit (`kg -1`) is a Sign, never the exponent of
            # a unit (`kg-1`): a role change fails at every budget
            for x, c in enumerate(out):
                if (
                    c.kind == "q" and tokens[c.tok].text[:1] in ("-", "\u2212") and c.tok >= 2
                    and _signed_after_unit(tokens, c.tok - 1)
                ):
                    out[x] = c._replace(between=True)
        _protect_exponent_sign(tokens, out)
        _glyph_exponents(tokens, out, r == RANK[TEXT])
        _mark_glue(out, tokens, r >= RANK[WORDS] and "quantity_spec" in rules)
        _unit_character_words(tokens, out)
        # the tokens of a literal span that holds a TeX command (`\\alpha`): it is atomic, windows only at its
        # `$` edges (ruling 18:25; v1.5m M1 allows inside only for a span without one)
        tex_span = set()
        if not gold and "space_charged" in rules:
            i = 0
            while i < len(tokens):
                if not tokens[i].math:
                    i += 1
                    continue
                j = i
                while j < len(tokens) and tokens[j].math:
                    j += 1
                if any(
                    tokens[y].text[-1:] == "\\" and y + 1 < j
                    and tokens[y].end == tokens[y + 1].start for y in range(i, j)
                ):
                    tex_span.update(range(i, j))
                i = j
        # spec v1.5n-R: in the literal reading no window opens inside a math span (its cells cost what they
        # cost elsewhere)
        for x, c in enumerate(out):
            if tokens[c.tok].math and not gold:
                # a window neither starts nor ends inside the span: only at its opening and closing `$`
                edge_l = c.tok == 0 or not tokens[c.tok - 1].math
                edge_r = c.tok + 1 == len(tokens) or not tokens[c.tok + 1].math
                # v1.5m M1 (18:40a): the literal reading is add-only, its characters are text: a window may
                # open or close inside the span, never at the name of a TeX command (`alpha` after `\`)
                if "space_charged" in rules and c.tok not in tex_span:
                    # an exponent or index read as glyphs (`m¹⁰`) stays glued to its operand: no window opens
                    # at it or ends before it
                    raised = tokens[c.tok].text[:1] and _script_glyph(tokens[c.tok].text[0])
                    t = tokens[c.tok]
                    edge_l = (
                        edge_l or not (
                            raised or t.text in ("^", "_", "{", "}")
                            or (tokens[c.tok - 1].text[-1:] == "\\" and tokens[c.tok - 1].end == t.start)
                        )
                    )
                    last = c.tok
                    while last + 1 < len(tokens) and _raised_pair(tokens[last], tokens[last + 1]):
                        # the glyphs of one raised run (`m¹⁰`) are one token after `_glyph_marks`: the edge is
                        # after the run's last glyph
                        last += 1
                    # nor at the caret or brace that opens an exponent
                    edge_r = (
                        (
                            last + 1 == len(tokens)
                            or not (tokens[last + 1].text[:1] and _script_glyph(tokens[last + 1].text[0]))
                        ) and not (
                            last == c.tok and t.text in ("^", "_", "{") and last + 1 < len(tokens)
                            and tokens[last + 1].math
                        )
                    )
                out[x] = c._replace(
                    start=c.start and edge_l and (x == 0 or out[x - 1].tok != c.tok),
                    end=c.end and edge_r and (x + 1 == len(out) or out[x + 1].tok != c.tok),
                )
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # 1117 13:45 (2): a math span's unit with a raised exponent (`3250 $m^{2}$`), one blank after a
        # number, is the unit `m²`: no window ends at the unit before its exponent
        for x, c in enumerate(out[:-1]):
            n = out[x + 1]
            if (
                c.kind == "p" and c.end and n.kind == "g" and n.tok == c.tok and tokens[c.tok].cls == MATH
                and c.tok >= 2 and tokens[c.tok - 1].cls == SPACE and tokens[c.tok - 2].cls == QTY
            ):
                out[x] = c._replace(end=False)


def _raised_mark_touch(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L4: an output-only Mark may not touch a superscript digit."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # grid1 L4: an output-only Mark may not touch a superscript digit (`⁵<sup>1</sup>`): no free insertion
        # beside it
        for x, c in enumerate(out):
            if c.kind == "m" and c.free and c.tok > 0:
                t = tokens[c.tok]
                prev = tokens[c.tok - 1]
                nxt = tokens[c.tok + 1] if c.tok + 1 < len(tokens) else None
                if (
                    (prev.cls == MARK and prev.end == t.start and prev.text in tuple(_SUPERSCRIPTS))
                    or (
                        nxt is not None and nxt.cls == MARK and nxt.start == t.end
                        and nxt.text in tuple(_SUPERSCRIPTS)
                    )
                ):
                    out[x] = c._replace(free=False, glue=True)
            elif c.kind == "m" and c.sym in _SUPERSCRIPTS and (
                (
                    c.tok + 1 < len(tokens) and tokens[c.tok + 1].cls == MARK
                    and tokens[c.tok + 1].start == tokens[c.tok].end
                )
                or (
                    c.tok > 0 and tokens[c.tok - 1].cls == MARK
                    and tokens[c.tok - 1].end == tokens[c.tok].start
                )
            ):
                # a superscript digit with a Mark touching it is no gold's superscript digit: it never matches
                # one
                out[x] = c._replace(sym=c.sym + "+")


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


def _digit_run_cells(out: list[Cell], tokens: list[Token], rules: frozenset[str]) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space
    class; no Number forms across a seam."""
    if "digit_runs" in rules:
        _fix_digit_gaps(out)
        # B (08:10): no Number forms across a seam: the seam that would be a group's blank (`1`|`000`) is no
        # blank of a gold group
        for x, c in enumerate(out):
            if c.seam and c.kind == "n" and _group_seam(tokens, c.tok):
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
            # D/S4 (02:20): the separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at
            # every point: a change is free
            for x, c in enumerate(out):
                if c.kind == "n" and c.sym in ("\u2009", "\u202f", "\u00a0"):
                    out[x] = c._replace(sym=" ")


def _rejoin_combining_marks(
    out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool,
) -> list[Cell]:
    """02:10 rule 5 / L2: a blank before a combining mark is an extraction artefact: the mark rejoins its
    base."""
    if "quantity_spec" in rules and "space_charged" in rules:
        merged: list[Cell] = []
        x = 0
        # 02:10 rule 5 / L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artefact: the mark
        # rejoins its base, the blank is an ordinary space after them
        while x < len(out):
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
                # the blank goes before the rejoined cluster, so every window that holds the cluster holds it
                merged.append(sp._replace(start=False, end=False, free=cased or sp.free))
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
        # D9 under SP: a fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is
        # `(1，2)`)
        for c in out:
            grown.append(c)
            t = tokens[c.tok]
            if (
                "typo_dash" in t.markup and c.end
                and (
                    (c.kind == "c" and t.cls == SYM and t.canon not in ("-", "\u2212"))
                    or (t.cls == QTY and c.sym == "," and c.kind in ("l", "n", "c"))
                )
            ):
                grown.append(Cell(" ", "s", c.tok, False, False, True, c.group))
        out = grown
    return out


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


def _affiliation_marks_free(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool,
) -> list[Cell]:
    """1117 (d): a run of raised letters the page glues after a word (an affiliation or footnote mark) is free
    to leave out from Cased on."""
    if not gold and cased and "quantity_spec" in rules and "space_charged" in rules:
        # 1117 (d): a run of raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`,
        # `<sup>abc</sup>`) is an affiliation or footnote mark: free to leave out from Cased on
        lead: dict[int, bool] = {}
        free_tok: set[int] = set()
        for c in out:
            t = tokens[c.tok]
            if "sup" in t.markup and t.cls in (WORD, SYM) and c.kind not in EXACT:
                x = c.tok
                while x > 0 and (("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start) or (
                        tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - 2].markup)):
                    x -= 1
                glued = (
                    x > 0 and tokens[x - 1].cls == WORD and tokens[x - 1].end == tokens[x].start
                    and "sup" not in tokens[x - 1].markup
                )
                # 1117 (2): blank-separated
                apart = (
                    x > 1 and tokens[x - 1].cls == SPACE and tokens[x - 2].cls in (WORD, SYM, QTY)
                    and "sup" not in tokens[x - 2].markup
                )
                lead[c.tok] = glued or apart
                if apart:
                    free_tok.add(x - 1)  # the blank before the run goes with it
                if lead[c.tok]:
                    # the run's own blanks
                    free_tok.update(y for y in range(x, c.tok + 1) if tokens[y].cls == SPACE)
        out = [c._replace(free=True) if (lead.get(c.tok) or c.tok in free_tok) else c for c in out]
    return out


_BULLETS = frozenset("•‣◦▪▶∙●")


_CLUSTER = regex.compile(r"\X")


_CURRENCY_SPACED_SIGN = regex.compile(
    r"(?:\p{Sc}|[A-Z]{3})[ \u00a0\u202f\u2009]?[-\u2212\uff0d\ufe63+\uff0b\u00b1][ \u00a0\u202f\u2009]\S"
)


def _colspan(markup) -> int:
    """The width of the cell a token sits in, when it is wider than one column (the reader flags it:
    `colspan2`)."""
    return next((int(m[7:]) for m in markup if m.startswith("colspan")), 1)


def _seams(before: tuple[int, int, int] | None, after: tuple[int, int, int] | None, span: int = 1) -> int:
    """B: the blanks between two table cells when a window may run across them: the empty cells between plus
    one, in one row of one table; else 0. A cell that spans `span` columns is ONE cell: the seam after it is
    one blank, not one per column."""
    if before is None or after is None or before[:2] != after[:2] or after[2] <= before[2]:
        return 0
    return max(after[2] - before[2] - span + 1, 1)


def _seam_break(tokens: list[Token], i: int) -> int:
    """B: the seams a Break stands for, when the content on both sides of it is in adjacent cells of one row
    (an empty cell adds one)."""
    if 0 < i < len(tokens) - 1 and tokens[i - 1].cls in CONTENT and tokens[i + 1].cls in CONTENT:
        return _seams(tokens[i - 1].cell, tokens[i + 1].cell, _colspan(tokens[i - 1].markup))
    return 0


_GROUP_HEAD = regex.compile(r"(?:^|\D)\d{1,3}$")


def _group_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` between two cells sits where a digit group's blank would: 1-3 digits before,
    exactly three after."""
    before, after = tokens[i - 1], tokens[i + 1]
    return bool(_GROUP_HEAD.search(before.canon) and regex.fullmatch(r"\d{3}", after.canon))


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
        left, right = (j - 1, j + 1)
        return all(0 <= q < len(pieces) and pieces[q][1].cls == SPACE for q in (left, right))
    return False


def _exponents(pieces, tokens: list[Token], strict: bool = False) -> set[tuple[int, str]]:
    """08:30: the raised digits (token index, glyph) that are an exponent: on a Word that is an operand of an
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


def _gold_wrap_rules(rules: frozenset[str]) -> bool:
    return "wrap_free" in rules and "quantity_spec" in rules


def _gold_line_wrap(tokens: list[Token], k: int) -> bool:
    """A gold's line-end hyphen at token `k`: a word, a hyphen glued to it and a line break, then a word of
    the same case and script (spec v1.5l)."""
    if k < 1 or k + 2 >= len(tokens):
        return False
    a, h, b, c = tokens[k - 1], tokens[k], tokens[k + 1], tokens[k + 2]
    return (
        h.cls == SYM
        and h.text in ("-", "\u2010", "\u2011")
        and a.cls == WORD
        and a.end == h.start
        and b.cls == BREAK
        and c.cls == WORD
        and c.block == h.block
        and reader._wrap_case_ok(c.text[:1], reader._word_base(a.text))
    )


def _hyphen_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` is the seam between two blocks (not a <br> or a source line) right after a
    word's hyphen."""
    return (
        2 <= i < len(tokens) - 1
        and tokens[i].block != tokens[i - 1].block
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in ("-", "\u2010", "\u2011")
        and tokens[i - 2].cls == WORD
        and tokens[i + 1].cls == WORD
    )


def _block_wrap(tokens: list[Token], k: int) -> bool:
    """A word, a hyphen and a break, then a lower-case word, from token `k` on: a word wrapped at the end of a
    block."""
    if k < 0 or k + 3 >= len(tokens):
        return False
    a, b, c, d = tokens[k : k + 4]
    return (
        a.cls == WORD
        and b.cls == SYM
        and b.text in "-\u2010\u2011"
        and c.cls == BREAK
        and d.cls == WORD
        and d.text[:1].islower()
        and a.text[-1:].isalpha()
    )


def _lower(c: str) -> str:
    if c == "İ":
        return "i"
    low = c.lower()
    return low if len(low) == len(c) else c


# the marker of a scientific exponent (spec section 2.2)
_EXPONENT = regex.compile(r"(?<=\d)()[eE](?=[-+]?\d)")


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


def _decade(tokens: list[Token], i: int, head: str) -> bool:
    """Spec section 2.2 (v1.2): a number of a glued `s` is also a decade candidate that adds an edge at the
    number: four digits from 1000 to 2099 ending in 0 (`1990s`), or a tens number of two digits after an
    apostrophe (`'80s`; a bare `80s` stays seconds). The reading with the unit stays."""
    if not head.isdecimal():
        return False
    if len(head) == 4:
        return 1000 <= int(head) <= 2099 and head.endswith("0")
    prev = tokens[i - 1] if i else None
    return (
        len(head) == 2
        and head.endswith("0")
        and prev is not None
        and prev.cls == SYM
        and prev.text in ("'", "\u2019", "\u2018")
        and prev.end == tokens[i].start
    )


def _glyph_after_integer(tokens: list[Token], i: int, t: Token, rules: frozenset[str]) -> bool:
    """Spec section 2.3 (U9/B8, v1.4): a vulgar fraction glyph directly after an integer is a mixed number
    with an implied zero-width boundary: `1½` is `1 1/2`, one protected value."""
    if "quantity_spec" not in rules or i == 0:
        return False
    prev = tokens[i - 1]
    return (
        prev.cls == QTY
        and prev.end == t.start
        and prev.canon[-1:].isdigit()
        and regex.match(r"\d+/\d+", t.canon) is not None  # glued to an integer, only a glyph reads so
    )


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


_UNIT_DOTS = "\u00b7\u2219\u22c5"


def _glued_text(tokens: list[Token], i: int, step: int) -> str:
    """The text of the tokens glued (no gap) to `tokens[i]`, running from it away in direction `step`, as
    written."""
    run = [tokens[i]]
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (WORD, SYM, QTY):
        a, b = (tokens[j], run[-1]) if step < 0 else (run[-1], tokens[j])
        if a.end != b.start:
            break
        run.append(tokens[j])
        j += step
    return "".join(t.text for t in (reversed(run) if step < 0 else run))


def _is_code_at(tokens: list[Token], i: int, step: int) -> bool:
    """Whether the run of glued tokens at the edge `tokens[i]` (looking in `step`) is one Code (spec 2.4:
    `A-12b`, `4K`)."""
    if tokens[i].cls not in (WORD, QTY):
        return False
    text = _glued_text(tokens, i, step)
    if step < 0 and text[:1] and unicodedata.category(text[0]) == "Sc":
        # v1.5k Q5: a currency sign before a Code (`€0x1F`) is a structured quantity, its Code still a Code
        text = text[1:]
    return _is_code_text(text, reader_rules())


@functools.lru_cache(maxsize=65536)
# the glued text under the rule state, asked again by every cell pass (`rules` keys the cache)
def _is_code_text(text: str, rules: frozenset[str]) -> bool:
    found = quantity.code_at(text, 0, reader._code_cluster)
    return (
        found is not None
        and found[0] == len(text)
        and (reader._IDENTIFIER.fullmatch(text) is not None or any(ch in text for ch in "-_\u00b7/"))
    )  # `Figure 2b` is no Code: a Code has a separator (U8) or is a pinned identifier


def _is_currency(t: Token) -> bool:
    if t.cls != QTY:
        return False
    lead = _split_currency(t.canon)
    return lead is not None and lead[0].strip("+-\u2212\u00b1") in quantity.ISO4217


def _unlisted_chain(tokens: list[Token], i: int) -> bool:
    """Whether the word at `i` starts a glued slash or dot chain that is no listed compound unit (`A/B`)."""
    text = _glued_text(tokens, i, 1)
    return any(ch in text for ch in "/\u00b7") and text not in quantity.COMPOUNDS


def _unit_word_text(text: str) -> bool:
    return (
        quantity.identity(text, fold=True) is not None
        or quantity.reserved(text)
        or text in reader.QTY_SUFFIX
        or text in reader._CJK_MAGNITUDES_SPACED
    )


def _norm_read(text: str, rules: frozenset[str] | None = None) -> list[tuple[str, str]]:
    """The tokens of `text` as (class, canon without blanks), a number and the unit word after it as one
    quantity (`12 V` and `12V` are the one value read two ways, spec D2/Q9 candidates)."""
    out: list[tuple[str, str]] = []
    for t in _read_gold(text, reader_rules() if rules is None else rules):
        if t.cls in (SPACE, BREAK):
            continue
        canon = regex.sub(r"[ \u00a0\u202f\u2009]", "", t.canon)
        if out and out[-1][0] == QTY and t.cls == WORD and _unit_word_text(t.text):
            out[-1] = (QTY, out[-1][1] + canon)
        else:
            out.append((t.cls, canon))
    return out


def _role_change(tokens: list[Token], i: int) -> bool:
    """Spec v1.5n-J: deleting the gold space at `i` is free only if re-reading the glued text gives the same
    tokens with the same roles (`5m 2` glued is a unit with an exponent, `0x1F 2` a longer Code, `5 xy` a
    Word). Checked for a space after a token that holds a digit; a number glued to a listed unit, the blank of
    a digit group is no deletion."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    unit_before = (
        prev.cls == WORD and nxt.cls == QTY and nxt.canon[:1].isdigit() and _unit_word_text(prev.text)
    )  # `5 s 2`: the unit and the digits after it
    if not (any(ch.isdigit() for ch in prev.text) or unit_before) or nxt.cls not in (WORD, QTY):
        return False
    if (
        nxt.cls == QTY and regex.match(r"\d{3}(?![\d.,])", nxt.canon)
        and regex.search(r"(?<!\d)\d{1,3}$", prev.text)
    ):
        return False  # the blank of a digit group (`.5m 1 000`)
    right = _glued_text(tokens, i + 1, 1)
    left = _glued_text(tokens, i - 1, -1)
    return _roles_differ(left, right, reader_rules())


@functools.lru_cache(maxsize=65536)
def _roles_differ(left: str, right: str, rules: frozenset[str]) -> bool:
    """The glued re-reading of one gap, once per pair of neighbours: `cells` runs once per cell pass (each
    claim, each point, the page and the gold), always over the same gaps, and each reading is a full
    tokenize."""
    return _norm_read(left + " " + right, rules) != _norm_read(left + right, rules)


def _merge_role(tokens: list[Token], i: int) -> bool:
    """Spec v1.5k Q4: whether deleting the space between `prev` and `nxt` merges a word into a Currency or a
    Code (or a Code into a word): `the USD .5` / `theUSD .5`, `4K USD` / `4KUSD`, `A-12b price` /
    `A-12bprice`."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    code_before = _is_code_at(tokens, i - 1, -1)
    # v1.5n N3: an unspaced-script letter (Han, Kana, Thai, ...) is its own cell and never glues into a Code
    word_before = prev.cls == WORD and reader.script_class(prev.text[-1:]) == reader.SPACED
    word_after = nxt.cls == WORD and reader.script_class(nxt.text[:1]) == reader.SPACED
    if prev.cls == QTY and prev.canon[-1:].isdigit() and nxt.cls == WORD and word_after:
        # v1.5n G8: a space between a number and a letter-initial slash/dot chain that is no listed unit:
        # deleting it glues a suffix onto the number (`7,2016 A/B` is not `7,2016A/B`); a listed unit (`10
        # kg`, `5 m/s`) stays free (F8)
        if _unlisted_chain(tokens, i + 1):
            return True
    if prev.cls == QTY and "^" in prev.canon and _is_code_at(tokens, i + 1, 1):
        return True  # v1.5k Q5: a quantity with an exponent and the Code after it are two roles (`10⁵ A-12b`)
    return (word_before and (_is_currency(nxt) or _is_code_at(tokens, i + 1, 1))) or (
        code_before and (word_after or _is_currency(nxt))
    )


def _exp_unit(tokens: list[Token], i: int) -> bool:
    """Spec v1.5m M3: a word that is an exact unit spelling and carries its exponent (`m²`, or after a unit
    operator `K-1`, `K⁻¹`) is that unit: its letters are exact at every level, a case change is no edit."""
    t = tokens[i]
    if t.cls != WORD or quantity.identity(t.text, fold=False) is None:
        return False
    nxt = tokens[i + 1] if i + 1 < len(tokens) and tokens[i + 1].start == t.end else None
    if nxt is not None and nxt.cls == MARK and nxt.text.isdigit() and len(nxt.text) <= 2:
        return True  # `m<sup>2</sup>`: the exponent as markup is the exponent of `m²`
    if nxt is None or nxt.cls != SYM:
        return False
    if nxt.text in quantity._SUP_GLYPHS:
        return True  # `m²`
    after = tokens[i + 2] if i + 2 < len(tokens) and tokens[i + 2].start == nxt.end else None
    negative = after is not None and after.cls == QTY and (
        (nxt.text in "-\u2212" and after.canon[:1] in "-\u2212" and len(after.canon) == 2)
        or (nxt.text == "\u207b" and after.canon.isdigit())
    )
    prev = tokens[i - 1] if i > 0 and tokens[i - 1].end == t.start else None
    # `·K-1`, `·K⁻¹`
    return bool(negative and prev is not None and prev.cls == SYM and prev.text in _UNIT_DOTS)


def _unit_word(pieces, x: int, fold: bool) -> tuple[str, str] | None:
    """Spec section 2.5: a word written after a number, across one plain space, that names a unit is also read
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
        if before.end == num.start and (
            before.cls == WORD and before.text in quantity.UNITS
            or before.cls == SYM and before.text in "-\u2212"
        ):
            return None  # `M-1s`: the number is the exponent of the unit before it
    ident = quantity.identity(t.text, fold=fold)
    if ident is None:
        return None
    return ident, ("p" if quantity.reserved(ident) else "x")


def _exp_context(tokens: list[Token], i: int) -> bool:
    """02:20 (Q9): the unit-exponent reading of a hyphen (token `i`) after a unit needs unit context: the unit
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


def _protect_exponent_sign(tokens: list[Token], out: list[Cell]) -> None:
    """Rule D (1117): the hyphen between a listed unit, in its exact spelling, and ONE digit that ends the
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


def _mark_glue(out: list[Cell], tokens: list[Token] | None = None, fold: bool = False) -> None:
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
            and reader._IDENTIFIER.fullmatch(tokens[c.tok].canon)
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
            # `7CD`/`7KG` are Code letters: a one-letter unit before more letters is no Quantity, 1117 15:35)
            # # 1117 (15:20, 02:55 (b), 03:10): only the digit run and the letter touching it are protected; a
            # later letter of a word that is no unit is an ordinary edit
            later = (
                p.kind == "y" and tail not in quantity.UNITS
                and not any(
                    tail[:n] in quantity.UNITS for n in range(2, min(n_run, _MAX_UNIT_LENGTH) + 1)
                )
            )
            # Q38: a letter glued to a number's digits is never edited (F8); 02:55 (b): a later letter glued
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
    """Spec section 2.5 at Words, a number glued to letters that are no exact unit (`30BQ`): the letters fold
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


# D: digit groups in a thin or narrow no-break space: cells like the NBSP reading, so a space of another width
# is one edit at Text
_THIN_GROUPED = regex.compile(r"\d{1,3}(?:[\u2009\u202f]\d{3})+(?:[.,]\d+)?")


# one separator between digit runs: cells too, as a word's digits are
_PLAIN_DECIMAL = regex.compile(r"\d+[.,]\d+")


def _after_glued_pm(tokens: list[Token], i: int, gold: bool, rules: frozenset[str]) -> bool:
    """14:45 (oracle): a Number glued after a plus-minus of a page belongs to it as its Sign: no bare-number
    window starts there (`98.06\u00b15.88` does not expose 5.88; a spaced `\u00b1 5.88` and `\u2213` do)."""
    if gold or "space_charged" not in rules or i == 0:
        return False
    p = tokens[i - 1]
    return p.cls == SYM and p.text == "\u00b1" and p.end == tokens[i].start


def _math_pm(tokens: list[Token], i: int) -> bool:
    """Row 12: a math span that is only a plus-minus (`$\\pm$`) glued to the digit after it reads as the
    glyph, and is that number's Sign as the literal `\u00b17` is (14:45; spec 09:15: a math command is its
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


def _number_cells(num: str, i: int, start: bool, end: bool, group: int, rules: frozenset[str]) -> list[Cell]:
    """The cells of a whole number: one exact atom, or, for plain digits, a run of digit cells as a word's
    digits are, so a number and the digits of a word (`12` and `A12`) are compared cell by cell, and a window
    takes the complete run only (it starts and ends at the number's edges)."""
    if (
        "digit_runs" in rules
        and (
            num.isdecimal()
            or ("quantity_spec" in rules and (_PLAIN_DECIMAL.fullmatch(num) or _THIN_GROUPED.fullmatch(num)))
        )
    ):
        last = len(num) - 1
        return [Cell(c, "n", i, start and j == 0, end and j == last, False, group) for j, c in enumerate(num)]
    return [Cell(num, "q", i, start, end, False, group)]


_SEPARATORS = frozenset("-,.\u2010\u2011\u3001")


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
                len(gap) >= 2 or out[x + 1].kind in ("s", "b")
                or (
                    out[x].kind == out[y].kind == "n" and out[x].tok != out[y].tok
                    and out[x + 1].sym in (",", "\u3001")
                )
            ):
                for z in gap:
                    sym = " " if out[z].kind in ("s", "b") else out[z].sym
                    out[z] = out[z]._replace(sym=sym, kind="n", free=False)
        x = max(y, x + 1)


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


def _between_digits(tokens: list[Token], i: int) -> bool:
    """A Mark whose neighbours are numbers (with at most one space after it): `12[3] 4`, `12[3]4`."""
    a = tokens[i - 1] if i > 0 else None
    j = i + 1
    if j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    b = tokens[j] if j < len(tokens) else None
    return bool(
        a and b and a.cls == QTY and b.cls == QTY and a.canon[-1:].isdigit() and b.canon[:1].isdigit()
    )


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
        if not (glyph or raised):
            continue
        root = base.get(i - 1, a)
        base[i] = root
        if root.cls == WORD:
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
    """Spec v1.5j ruling: at Text the printed form of a letter's negative exponent counts (`x⁻¹` is not `x-1`;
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
            if c.sym == "\u207b" and c.kind in ("c", "n") and tokens[c.tok].canon == "-":
                out[x] = c._replace(sym="-")  # Cased and Words read the folded sign
    if at_text:
        for x, c in enumerate(out):  # `12m²` is not `12m2` at Text: the printed exponent form (Q2, v1.5k)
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


def _unit_character_words(tokens: list[Token], out: list[Cell]) -> None:
    """Spec (v1.5h, Q4 guard): a word after a number that starts with a reserved unit character is that word,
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


def _signed_after_unit(tokens: list[Token], i: int) -> bool:
    t = tokens[i]
    if not (t.cls == SPACE and len(t.text) == 1 and t.text.isspace()) or i == 0 or i + 1 >= len(tokens):
        return False
    a, b = tokens[i - 1], tokens[i + 1]
    unit = (a.cls == WORD and a.text in quantity.UNITS) or (a.cls == QTY and a.canon[-1:].isalpha())
    return unit and b.cls == QTY and b.canon[:1] in ("-", "\u2212")


def _written_after(t: Token) -> bool:
    """A quantity whose currency sign is written after the number (the reader keeps its canon with the sign
    first)."""
    w = t.text.rstrip()
    w = w.lstrip("+-\u2212\u00b1")  # a leading sign does not change the side of the currency sign
    if w[-3:] in quantity.ISO4217 and w[-3:].isupper() and not w[:1].isalpha():
        return True  # spec v1.5 W3: an ISO 4217 code after the number is a suffix currency, as a symbol is
    return bool(w) and unicodedata.category(w[-1]) == "Sc" and unicodedata.category(w[0]) != "Sc"


def _split_currency(num: str) -> tuple[str, str, str] | None:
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


def _split_unit(canon: str) -> tuple[str, str, str]:
    """A quantity's spelling cut into its number, the blank before the unit ("" when glued) and its unit
    or percent sign: `4.8 kg` -> `4.8`, ` `, `kg`. A quantity that ends in a digit has no unit."""
    k = len(canon)
    while k > 0 and not canon[k - 1].isdigit():
        k -= 1
    if k == 0 or k == len(canon):
        return canon, "", ""
    head, tail = canon[:k], canon[k:]
    if tail[0].isspace():
        return head, " ", tail[1:] or ""
    return head, "", tail


def _sign_of_word(parts: list[str], j: int) -> bool:
    """Whether cluster `j` is the sign that starts a word of digits and letters (`-3.2x1.5`): exact."""
    signs = ("-", "−", "－", "﹣", "+", "＋", "±")
    return j == 0 and len(parts) > 1 and parts[0] in signs and parts[1][:1].isdigit()


_CJK_NAMES = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL")


def _inside_word(tokens: list[Token], i: int) -> bool:
    """A Mark between two glued letters or digits (`a<sup>1</sup>s`, `a<sup>1</sup>7`): it sits inside its
    word."""
    t = tokens[i]
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    return bool(
        prev and nxt and prev.cls == WORD and prev.end == t.start and prev.text[-1:].isalnum()
        and nxt.start == t.end and nxt.cls in (WORD, QTY) and nxt.text[:1].isalnum()
    )


def _sup_digits(tokens: list[Token], i: int) -> bool:
    """A mark of one to three digits written right after a letter (`m<sup>2</sup>`, `Leng<sup>1</sup>`)."""
    t = tokens[i]
    prev = tokens[i - 1] if i else None
    text = t.text
    if (
        t.cls == MATH
        and (m := regex.fullmatch(r"\$\^\{?(\d{1,3})\}?\$", text))
    ):
        # 1117 (e): a math span that is only a raised digit (`Cases$^1$`) is the digit's Mark like
        # `<sup>1</sup>`
        text = m.group(1)
    return (
        text.isdigit()
        and len(text) <= 3
        and prev is not None
        and prev.cls == WORD
        and prev.end == t.start
        and prev.text[-1:].isalpha()
    )


def _cjk_latin(tokens: list[Token], i: int) -> bool:
    """A space between a Han, kana or Hangul character and a Latin letter or a digit, by the Unicode script of
    the character on each side of the space (not of the token): Arabic, Hebrew, Indic, Greek and Cyrillic next
    to CJK keep the space as a difference."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]

    def cjk(t: Token, end: int) -> bool:
        return t.cls == WORD and bool(t.text) and unicodedata.name(t.text[end], "").startswith(_CJK_NAMES)

    def latin(t: Token, end: int) -> bool:
        if not t.text or t.cls not in (WORD, QTY):
            return False
        text = t.text
        if end == 0 and t.cls == QTY:
            # spec D8: the sign after a Han letter is glued to its number
            text = text.lstrip("+-\u2212") or text
        name = unicodedata.name(text[end], "")
        return name.startswith(("LATIN", "DIGIT"))

    return (cjk(a, -1) and latin(b, 0)) or (latin(a, -1) and cjk(b, 0))


def _glued(a: str, b: str) -> bool:
    """Whether two neighbouring clusters of one Word sit at the seam of two glued words: a lower-case letter
    then an upper-case one of a script that has no identifiers of its own (`ПостачальникТовариство`). Latin
    camel case (`catDog`) and a letter next to a digit (`Total2`) are identifiers: no claim ends in one."""
    x, y = a[:1], b[:1]
    if not (x.islower() and y.isupper()):
        return False
    nx, ny = unicodedata.name(x, ""), unicodedata.name(y, "")
    # 1117: an Armenian word takes a capital only at its start: the glued `ըՄ` is no seam
    return bool(nx) and not nx.startswith(("LATIN", "ARMENIAN")) and nx.split()[0] == ny.split()[0]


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


def _expanded(tokens: list[Token]):
    """(index, token) pairs, a `Math` token replaced by the tokens of its text reading, each with the math
    token's index: math reads as words, quantities and symbols as the text around it does."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.cls == MATH:
            reading = mathread.exponents(t.text, t.canon)
            read, used = list(reader.tokenize(reading, rules=reader_rules() | {"math_reading"})), 1
            if (bound := _math_quantity(tokens, i, reading)) is not None:
                read, used = bound
            if (used == 1 and len(read) == 1 and read[0].cls == SYM and read[0].canon in ("-", "+")
                    and i + 1 < len(tokens)
                    and tokens[i + 1].cls == QTY and tokens[i + 1].start == t.end
                    and tokens[i + 1].canon[:1].isdigit()):
                # 1117 (8): a math span that is only a sign, glued to a number, is that number's sign (`$-$11`
                # is `-11`)
                q = tokens[i + 1]
                yield i, dataclasses.replace(
                    q, text=read[0].canon + q.text, canon=read[0].canon + q.canon, start=t.start, cell=t.cell,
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
                        # 1117 12:40: `_{2}` glued after a letter is the subscript digit ₂, as `<sub>2</sub>`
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
                    # 09:15 (3): a blank in a math span's reading is no content: a free blank between its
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


def _raised_pair(a: Token, b: Token) -> bool:
    """Whether two touching symbol tokens are glyphs of one raised digit run (`m¹⁰`), which `_glyph_marks`
    reads as one token."""
    return (a.cls == SYM and b.cls == SYM and a.end == b.start and bool(a.text) and bool(b.text)
            and all(ch in _SUPERSCRIPTS for ch in a.text + b.text))


def _raised_glyph_run(pieces, x: int, i: int) -> bool:
    """Whether piece `x` is within the reading of math span `i` that is only raised non-alphanumeric glyphs,
    set after a word, a symbol or a number."""
    a = x
    while a > 0 and pieces[a - 1][0] == i:
        a -= 1
    b = x
    while b + 1 < len(pieces) and pieces[b + 1][0] == i:
        b += 1
    return a > 0 and pieces[a - 1][1].cls in (WORD, SYM, QTY) and all(
        p.cls == SPACE
        or (p.cls == SYM and p.text and _no_alnum_or_raised(p.text)) for _,
        p in pieces[a : b + 1])


def _glyph_marks(pieces, tokens):
    """09:30 / fix list (e): the page's raised digit written as glyphs (`Cases¹`) after a word that is no
    operand is a Mark, as `Cases<sup>1</sup>` is: the gold's plain digit meets it at the same price (one edit
    at Text, free from Cased on). An operand's exponent (`x² + y²`) stays what it is."""
    joined = []
    # 13:50 D: the glyphs of one raised run (`Browser²⁴`, held whole by the reader) are one raised token, as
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
    # a math span's `$^1$` after a word is a Mark like the glyph (1117 (e)); an operator beside it still makes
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
            # 12:10 C: a math span that is only a raised glyph (`$^{\\ddagger}$`, a run of them: `$^{***}$`)
            # is the glyph's Mark like `<sup>‡</sup>`; 13:50 E: after a number too
            t = dataclasses.replace(t, cls=MARK) if t.cls == SYM else t
        out.append((i, t))
    return out


def _combining_blanks(pieces):
    """1117 12:10 B/K, 11:58: the edit unit is the grapheme cluster, so a blank before a combining mark
    (Mn/Mc) that the page or the gold writes apart (`ꤢꤨ ꤭`) is an artefact: the mark joins the cluster it
    belongs to, and the blank stays as a cell after it (free from Cased on by `_space_free_context`, one edit
    at Text). 11:25 (2): every mark of a stack (`น ี ้`) rejoins in turn."""
    out, x = [], 0
    while x < len(pieces):
        i, t = pieces[x]
        if t.cls != WORD:
            out.append(pieces[x])
            x += 1
            continue
        joined, blanks, y, last = t, [], x, i
        # Note: a line break inside a block is a blank here too (a gold's newline, a page's <br>); a paragraph
        # or cell seam is not
        while (y + 2 < len(pieces) and len(pieces[y + 1][1].text) == 1
               and pieces[y + 2][1].cls in (WORD, SYM)
               and (pieces[y + 1][1].cls == SPACE
                    or (pieces[y + 1][1].cls == BREAK
                        and pieces[y + 1][1].block == pieces[y + 2][1].block))
               and pieces[y + 2][1].text and unicodedata.category(pieces[y + 2][1].text[0]) in ("Mn", "Mc")
               and pieces[y + 2][1].cell == t.cell
               and pieces[y + 1][0] == last + 1 and pieces[y + 2][0] == last + 2
               and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in pieces[y + 2][1].text)):
            m = pieces[y + 2][1]
            joined = dataclasses.replace(
                joined,
                text=unicodedata.normalize("NFC", joined.text + m.text),
                canon=unicodedata.normalize("NFC", joined.canon + m.canon),
                end=joined.end,
            )
            blanks.append(pieces[y + 1])
            last += 2
            y += 2
        out.append((i, joined))
        out.extend(blanks)
        x = y + 1
    return out


def _underscore_runs(pieces):
    """11:03: a run of three or more glued underscore symbols is ONE token `___` (never a leader): gold `__`
    against the page's run is a substitution and a deletion. No character stands in for it, so no real
    character can meet it."""
    out, k = [], 0
    while k < len(pieces):
        i, t = pieces[k]
        if t.cls == SYM and t.text == "_":
            j = k
            while (
                j < len(pieces) and pieces[j][1].cls == SYM and pieces[j][1].text == "_"
                and pieces[j][1].cell == t.cell
            ):
                j += 1
            if j - k >= 3:
                out.append((i, dataclasses.replace(t, text="___", canon="___", markup=t.markup | {"urun"})))
                k = j
                continue
            if j - k == 2:
                # 12:50: two glued underscores are content and one unit: no window starts or ends between them
                # ('a b' ~ 'a __ b' is 2 edits)
                out.append((i, dataclasses.replace(t, text="__", canon="__", markup=t.markup)))
                k = j
                continue
        out.append(pieces[k])
        k += 1
    return out


def _gold_math_blanks(pieces):
    """10:30 (c): the gold's math reads like the page's: a blank between two tokens of one math span (and one
    the span writes) is free to insert, to delete and to match (09:15 (3)), so `$\\alpha + \\beta$` and `α +
    β` are equal both ways."""
    # a run of math tokens that holds a raised or lowered glyph keeps the page's reading (printed exponent
    # cells): no gold blank in it
    raised, run = set(), []
    for x, (_i, t) in enumerate(list(pieces) + [(None, None)]):
        if t is not None and t.math:
            run.append(x)
        else:
            if any(_script_glyph(ch) for y in run for ch in pieces[y][1].text):
                raised.update(run)
            run = []
    out, prev = [], None
    for x, (i, t) in enumerate(pieces):
        if t.math and t.cls not in (SPACE, BREAK):
            if (
                prev is not None and prev.math and prev.cls not in (SPACE, BREAK) and x not in raised
                and not any(_script_glyph(ch) for ch in prev.text[-1:] + t.text[:1])
            ):
                out.append(
                    (
                        i,
                        dataclasses.replace(
                            t, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), math=True,
                        ),
                    )
                )
        elif t.cls == SPACE and t.math:
            t = dataclasses.replace(t, markup=t.markup | {"mathblank"})
        out.append((i, t))
        prev = t
    return out


def _binary_pm(tokens: list[Token], j: int) -> bool:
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


_DAGGERS = frozenset("\u2020\u2021\u00a7\u00b6")


def _space_free_context(tokens: list[Token], i: int, rules: frozenset[str], keep_marks: bool) -> bool:
    """SP2 (space_charged): the contexts where a space edit stays free from Cased on, on either side: a space
    beside a Mark that is left out of the reading (v1.5n-S1); between Han/kana, Hangul or phrase-spaced
    clusters or beside a Latin letter or digit (reader); next to a script written without word spaces
    (script-free)."""
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        "marks_free" in rules
        and ((prev is not None and prev.cls == MARK) or (nxt is not None and nxt.cls == MARK))
    ):
        # 02:35: no special case for a claim of Marks only: its blanks beside a Mark are as free as with a
        # word around it
        return True
    if prev is None or nxt is None:
        return False
    if _script_free(tokens, i) or _cjk_latin(tokens, i):
        return True
    if (
        "space_charged" in rules and "quantity_spec" in rules
        and (_raised_run_token(prev) or _raised_run_token(nxt))
    ):
        # 1117 17:35: the page's own blank beside a raised or lowered non-digit run (`a <sub>x</sub> b`) is
        # free from Cased on, one edit at Text
        return True
    if "space_charged" in rules and nxt.text and unicodedata.category(nxt.text[0]) in ("Mn", "Mc"):
        # 1117 12:10 B/K: a blank before ANY combining mark (Mn/Mc), also after a base+vowel+tone stack, is an
        # artefact: free from Cased on, one edit at Text
        return True
    if (
        "space_charged" in rules and nxt.cls == SYM and nxt.text in _DAGGERS and prev.cls in (WORD, SYM)
        and not nxt.text.isspace()
    ):
        # 1117 12:10 C, every form: a blank before a dagger-class glyph (the plain form of a raised mark) is
        # free from Cased on, one edit at Text
        return True
    if "quantity_spec" in rules and (_binary_pm(tokens, i - 1) or _binary_pm(tokens, i + 1)):
        return True  # 02:25: the blanks of a binary ± or ∓ between two Numbers are typographic
    if (
        "space_charged" in rules
        and ((prev.cls == SYM and prev.text in _INNER_OPEN) or (nxt.cls == SYM and nxt.text in _INNER_CLOSE))
    ):
        # 10:25 (C11 family): a blank on the INNER side of a bracket is typographic, free from Cased on (one
        # edit at Text)
        return True
    if "quantity_spec" in rules and ("typo_dash" in prev.markup or "typo_dash" in nxt.markup):
        # S2 (03:45): the spacing of an em or en dash is typographic, free both ways from Cased on
        return True

    def unspaced(t: Token, end: int) -> bool:
        return (
            t.cls == WORD and bool(t.text)
            and reader.script_class(t.text[end]) in (reader.CHARACTER, reader.PHRASE)
        )

    if (
        "space_charged" in rules and prev.text
        and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in prev.text)
        and not _rejoined_mark(tokens, i - 1)
    ):
        # grid1 L2: only a blank BEFORE a combining mark is an artefact; one after a dependent sign, before a
        # letter, costs
        return False
    return unspaced(prev, -1) or unspaced(nxt, 0)


def _rejoined_mark(tokens: list[Token], m: int) -> bool:
    """11:25 (2): a lone mark that the page writes after a blank behind its base (`ข ้ า`) rejoins that base
    (`_combining_blanks`), so the blank after the joined cluster is an ordinary blank beside an unspaced
    script; a mark with no base before it (`ី ម`) keeps its charge."""
    return (m >= 2 and tokens[m - 1].cls == SPACE and len(tokens[m - 1].text) == 1
        and (
            tokens[m - 2].cls == WORD
            or (
                tokens[m - 2].cls == SYM and bool(tokens[m - 2].text)
                and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in tokens[m - 2].text)
            )
        ) and tokens[m - 2].cell == tokens[m].cell
            and tokens[m - 1].start == tokens[m - 2].end and tokens[m].start == tokens[m - 1].end)


def _script_free(tokens: list[Token], i: int) -> bool:
    """A space between two Hangul syllables or two phrase-spaced clusters."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    return a.cls == WORD and b.cls == WORD and a.script == b.script and a.script in ("hangul", "phrase")


_OPENERS, _CLOSERS = "([{", ")]}"


_INNER_OPEN, _INNER_CLOSE = frozenset("([{"), frozenset(")]}")
