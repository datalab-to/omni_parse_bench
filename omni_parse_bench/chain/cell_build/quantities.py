"""Quantity cell emission and quantity-protection passes for the chain."""

import itertools
from omni_parse_bench.reading.classes import PLUS_MINUS_SIGN, fraction_parts, is_currency_symbol


from ...reading import caps, fold, quantity
from ...reading.reader import (
    BREAK,
    QTY,
    SPACE,
    SYM,
    WORD,
    Token,
)
from ...reading.classes import SPACED, is_blank, is_letter_cluster, script_class
from ..core import CASED, PAIR_SPAN, RANK, WORDS
from .cell import (
    CARET_SYM,
    EMPTY_SYM,
    KIND_NUM_OR_DIGIT,
    KIND_NUM_OR_QTY,
    SLASH_SYM,
    SPACE_SYM,
    Cell,
    CellContext,
    CellKind,
    cell_as,
)
from .exponents import glyph_exponents, protect_exponent_sign
from .units import mark_glue
from omni_parse_bench.reading.classes import (
    ASCII_PERIOD,
    CASE_FRACTION_RE,
    CURRENCY_NUMBER_RE,
    CURRENCY_SPACED_SIGN_RE,
    DECIMAL_POINTS,
    FRACTION_SLASH_CHAR,
    PLAIN_DECIMAL_RE,
    PLAIN_DOTS,
    MINUS_SIGN,
    MINUS_SIGNS,
    PLUS_MINUS_SIGNS,
    PLUS_SIGNS,
    SCRIPT_DECIMAL_RE,
    SIGN_BEFORE_OPENERS,
    SIGN_NUMBER_RE,
    SIGNS,
    STRIKE_MARKUP,
    THIN_GROUPED_RE,
)
from omni_parse_bench.reading import ucd


def _fraction_quantity_cells(
    out: list[Cell],
    ctx: CellContext,
    i: int,
    t: Token,
    group: int,
    box: tuple[str, str],
) -> None:
    """Emit cells for a vulgar/case fraction quantity (`½`, `¹/₄`, `½%`, `⅓²`)."""
    _box_cells(out, ctx, i, box, group)
    for ch in _later_glyphs(t):
        _box_cells(out, ctx, i, ch, group)
    _, _, unit = quantity.split_unit(t.canon.replace(FRACTION_SLASH_CHAR, "/"))
    if unit:
        out.extend(_unit_cells(unit, i, group, ctx.r))
    elif (rest := t.canon.split("^", 1)) and len(rest) == PAIR_SPAN:
        out.append(Cell(CARET_SYM + rest[1], CellKind.QTY, i, False, True, False, group))


def _currency_quantity_cells(
    out: list[Cell],
    ctx: CellContext,
    i: int,
    t: Token,
    group: int,
    lead: tuple[str, str, str],
    unit: str,
    blank: str,
) -> None:
    """Emit cells for a currency-prefixed quantity (`$45`, `5 €`, `$-5`)."""
    tokens, cased, gold = ctx.tokens, ctx.cased, ctx.gold
    sign, gap, num = lead
    carried = [ch for ch in sign if ch in SIGNS]
    if len(carried) == 1 and len(sign) > 1 and not unit:
        sign = sign.replace(carried[0], EMPTY_SYM)
        num = carried[0] + num
    suffix = not cased and t.sign_after
    if suffix:
        raw = t.text.rstrip()
        spaced = len(raw) > 1 and ucd.isspace(raw[-2])
        out.append(Cell(EMPTY_SYM, CellKind.ORDER, i, True, False, False, group, order_spaced=spaced))
    if cased and len(sign) > 1 and not ucd.isalpha(sign):
        sign = EMPTY_SYM.join(sorted(sign))
    sign_kind = CellKind.CHAR if len(sign) == 1 and _has_equiv_punct(num) else CellKind.QTY
    cur_sign = sign
    out.append(Cell(cur_sign, sign_kind, i, not suffix, False, False, group))
    if gap:
        free = cased
        out.append(Cell(SPACE_SYM, CellKind.SPACE, i, False, False, free, group, optional=free))
    cells = _number_cells(num, i, False, not unit, group)
    out.extend(
        cells
        if _after_glued_pm(tokens, i, gold, space_charged=ctx.space_charged)
        else _number_edges(cells, sign, unit, signed=bool(carried))
    )
    if t.sign_after:
        out[-1] = out[-1]._replace(suffix=True)
    if unit:
        if blank:
            free = cased
            out.append(Cell(SPACE_SYM, CellKind.SPACE, i, False, False, free, group, optional=free))
        out.extend(_unit_cells(unit, i, group, ctx.r, lead[0][:1] not in MINUS_SIGNS))


def split_currency(num: str) -> tuple[str, str, str] | None:
    """A number written with a currency sign (Unicode Sc) before it cut into the sign (with any sign before
    it), the blank after it ("" when glued) and the number: `$ 45` -> `$`, ` `, `45`; None when there is no
    currency sign."""
    k = 0
    while k < len(num) and not ucd.isdigit(num[k]) and num[k] != ASCII_PERIOD:
        k += 1
    lead = num[:k]
    sign = "".join(c for c in lead if not ucd.isspace(c))
    if not any(is_currency_symbol(c) for c in lead):
        return None
    return sign, " " if len(sign) < len(lead) else "", num[k:]


def _apply_qty_struck(out: list[Cell], start: int, t: Token) -> None:
    if bool(t.markup & STRIKE_MARKUP) or (t.marks and all(m & STRIKE_MARKUP for m in t.marks)):
        for k in range(start, len(out)):
            out[k] = out[k]._replace(struck=True)
        return
    if not (t.marks and any(m & STRIKE_MARKUP for m in t.marks)):
        return
    marks = t.marks
    if len(out) - start == len(marks):
        for idx, k in enumerate(range(start, len(out))):
            if marks[idx] & STRIKE_MARKUP:
                out[k] = out[k]._replace(struck=True)
        return
    pos = 0
    for k in range(start, len(out)):
        sym = out[k].sym
        if sym and len(sym) == 1:
            while pos < len(t.text) and pos < len(marks) and t.text[pos] != sym:
                pos += 1
            if pos < len(marks) and (marks[pos] & STRIKE_MARKUP):
                out[k] = out[k]._replace(struck=True)
            pos += 1


def quantity_cells(
    out: list[Cell],
    ctx: CellContext,
    i: int,
    t: Token,
    group: int,
) -> None:
    """The cells of an atomic quantity: sign or currency, number, blank and unit."""
    start = len(out)
    tokens, cased, gold = ctx.tokens, ctx.cased, ctx.gold
    box = _glyph_box(t)
    if box is not None:
        _fraction_quantity_cells(out, ctx, i, t, group, box)
        _apply_qty_struck(out, start, t)
        return
    src = t.canon if cased else t.text
    canon = src.replace(FRACTION_SLASH_CHAR, "/")
    head, blank, unit = quantity.split_unit(canon)
    lead = split_currency(head)
    if (
        lead is None
        and not cased
        and t.sign_after
        and len(unit) == 1
        and is_currency_symbol(unit)
    ):
        lead = (head[0] + unit, blank, head[1:]) if head[:1] in SIGNS else (unit, blank, head)
        unit, blank = "", ""
    if lead is not None:
        _currency_quantity_cells(out, ctx, i, t, group, lead, unit, blank)
    elif not unit:
        touch = (
            ucd.isdecimal(head)
            and i > 0
            and tokens[i - 1].cls == WORD
            and tokens[i - 1].end == t.start
            and bool(tokens[i - 1].canon)
            and script_class(tokens[i - 1].canon[-1]) != SPACED
        )
        glued_word = (
            i + 1 < len(tokens)
            and tokens[i + 1].cls == WORD
            and t.end == tokens[i + 1].start
            and bool(tokens[i + 1].canon)
            and script_class(tokens[i + 1].canon[0]) == SPACED
            and not ucd.isdecimal(tokens[i + 1].canon[0])  # non-decimal digit is a token edge
            and not tokens[i + 1].markup & {"sup", "sub"}
            and not (  # D11/D14: signed exponent after a unit word (`M-1s`, `M $^{-1}$s`)
                i >= PAIR_SPAN
                and tokens[i - 1].cls == SYM
                and tokens[i - 1].canon in MINUS_SIGNS
                and tokens[i - PAIR_SPAN].cls == WORD
                and is_letter_cluster(tokens[i - PAIR_SPAN].canon)
                and len(head) <= caps.EXPONENT_DIGITS
            )
            and not (
                t.markup & {"sup", "sub"}
                and head[:1] in MINUS_SIGNS
                and len(head) <= 1 + caps.EXPONENT_DIGITS
                and i >= PAIR_SPAN
                and tokens[i - 1].cls == SPACE
                and tokens[i - PAIR_SPAN].cls == WORD
                and is_letter_cluster(tokens[i - PAIR_SPAN].canon)
            )
        )
        cells = _number_cells(
            head,
            i,
            not _after_glued_pm(tokens, i, gold, space_charged=ctx.space_charged),
            not glued_word,
            group,
            touch,
        )
        if t.markup & {"sup", "sub"} and cells[0].kind == "q" and cells[0].sym in SIGNS and len(cells) > 1:
            # A raised run's sign is its exponent's own; after an operator or at line start it is
            # the number's sign.
            k = i - 1
            while k >= 0 and tokens[k].cls == SPACE:
                k -= 1
            if k < 0 or tokens[k].cls in (WORD, QTY) or tokens[k].markup & {"sup", "sub"}:
                cells[0] = cell_as(cells[0], CellKind.CHAR, glue=False)
            cells[1:] = [c._replace(up=True) if c.kind == "n" else c for c in cells[1:]]
        out.extend(cells)
    else:
        # the number and its trailing symbol (`%`, `‰`, or currency sign) are two exact cells; the space
        # between them (one at most) is free from Cased on
        glued = not _after_glued_pm(tokens, i, gold, space_charged=ctx.space_charged)
        # a number that a glued plus-minus signs is no bare number whatever stands after it (`%`, `‰`, a
        # unit): its cells are not the edges of `number_in_qty`
        cells = _number_cells(head, i, glued, False, group)
        out.extend(_number_edges(cells, "", unit, blank) if glued else cells)
        if blank:
            free = cased
            out.append(Cell(SPACE_SYM, CellKind.SPACE, i, False, False, free, group, optional=free))
        out.extend(_unit_cells(unit, i, group, ctx.r, head[:1] not in MINUS_SIGNS))
    _apply_qty_struck(out, start, t)


def _unit_cells(unit: str, i: int, group: int, r: int, bound: bool = False) -> list[Cell]:
    """The cell(s) of a quantity's trailing unit or symbol (`%`, `‰`, currency sign, or glued letter run)."""
    if ucd.isalpha(unit[:1]):
        parts = ucd.clusters(unit)
        fold_case = r >= RANK[WORDS]
        return [
            Cell(
                fold.fold_case(EMPTY_SYM.join(ucd.lower(x) for x in ch)) if fold_case else ch,
                CellKind.CHAR,
                i,
                start=idx == 0,
                end=idx == len(parts) - 1,
                free=False,
                group=group,
                bond="wq" if (idx == 0 and bound) else ("q" if bound else False),
            )
            for idx, ch in enumerate(parts)
        ]
    return [Cell(unit, CellKind.QTY, i, False, True, False, group)]


def _glyph_box(t: Token) -> tuple[str, str] | None:
    """The numerator and denominator of the fraction glyph or case fraction a quantity holds, or None."""
    if (m := CASE_FRACTION_RE.fullmatch(t.canon)) and (
        t.text != t.canon or any(mk & {"sup", "sub"} for mk in t.marks)
    ):
        return m[1], m[2]  # a case fraction (`¹/₄`, `<sup>1</sup>/<sub>4</sub>`)
    return next((p for ch in t.text if (p := fraction_parts(ch)) is not None), None)


def _later_glyphs(t: Token) -> list[tuple[str, str]]:
    """The boxes of the fraction glyphs of a quantity after its first (`½½` holds two)."""
    boxes = [p for ch in t.text if (p := fraction_parts(ch)) is not None]
    return boxes[1:] if len(boxes) > 1 else []


def _box_cells(out: list[Cell], ctx: CellContext, i: int, box: tuple[str, str], group: int) -> None:
    """The cells of a fraction box (`classes.fraction_box`): a free blank, the numerator, the bar, the
    denominator, a free blank. The blanks close the box to its neighbours: no digit group and no window edge
    runs across it, as for a rendered `\\frac`."""
    num, den = box
    tokens = ctx.tokens
    t = tokens[i]
    blank = Cell(SPACE_SYM, CellKind.SPACE, i, False, False, True, group, optional=True)
    # a blank keeps the box apart from the digit or letter glued to it, and only there: nothing stands
    # between the box and a neighbour that is a blank, a break or the text's edge
    if not (out and out[-1].kind == "s") and i > 0 and _glued(tokens[i - 1], t.start):
        out.append(blank)
    out.extend(_number_cells(num, i, True, True, group))
    if not den:
        return  # the glyph `⅟`: the reader reads its bar as the next token, and the denominator after it
    out.append(Cell(SLASH_SYM, CellKind.CHAR, i, True, True, False, group))
    out.extend(_number_cells(den, i, True, True, group))
    if i + 1 < len(tokens) and _glued(tokens[i + 1], t.end) and not unit_run_after(tokens, i):
        out.append(blank)  # (a glued unit run of letters is the number's own: no blank)


def unit_run_after(tokens: list[Token], i: int) -> bool:
    """Whether the token after the quantity at `i` is a glued run of one to three letters of a spaced script
    (`nM` of `1\u00bdnM`): the number's own unit, not a neighbour the box closes against."""
    if i + 1 >= len(tokens):
        return False
    q, u = tokens[i], tokens[i + 1]
    q_last = q.text[-1:]
    if not (ucd.isdigit(q_last) or ucd.isnumeric(q_last)):
        return False
    return (
        u.cls == WORD
        and u.start == q.end
        and bool(u.canon)
        and all(ucd.isalpha(ch) and script_class(ch) == SPACED for ch in u.canon)
    )


def _glued(u: Token, edge: int) -> bool:
    """Whether the token `u` touches the offset `edge` and is content, not a blank or a break."""
    return u.cls not in (SPACE, BREAK) and edge in (u.start, u.end)


def _after_glued_pm(
    tokens: list[Token], i: int, gold: bool, *, space_charged: bool = True
) -> bool:
    """a Number glued after a plus-minus of a page belongs to it as its Sign: no bare-number
    window starts there (`x\u00b15.88` does not expose 5.88; a spaced `\u00b1 5.88` and `\u2213` do). Not so
    when a value stands before the plus-minus (`98.06\u00b15.88`, `6% \u00b1 2%`): there it is the binary
    operator and the number after it is a number of its own."""
    if not space_charged or i == 0:
        return False
    p = tokens[i - 1]
    return (
        p.cls == SYM
        and p.canon == PLUS_MINUS_SIGN
        and p.end == tokens[i].start
        and not _pm_value_before(tokens, i - 1)
    )


def _number_edges(
    cells: list[Cell], sign: str, unit: str, blank: str = " ", signed: bool = False
) -> list[Cell]:
    """Mark the first and last cell of the number part of a quantity that carries a currency sign (`sign`) or
    a unit or percent sign (`unit`) with `num_edge` (rule `number_in_qty`). A number that carries a sign
    (`-12`, `+12`) is marked from its sign cell: the signed number is compared whole, and the currency
    sign, unit or percent sign beside it is free as beside an unsigned number (`-7` is found in `-7%`).
    A single letter glued to the number (`5m`, `2023b`: `blank` is empty) is not marked: a letter after
    digits is not read as a unit here. A Han, kana or Hangul letter is no such letter: those scripts have no
    spaces, so one beside a number bounds it as a space would (`1.115亿`)."""
    if unit and not blank and len(unit) == 1 and ucd.isalpha(unit) and script_class(unit) == SPACED:
        return cells
    signed = signed or (len(cells) > 1 and cells[0].kind == "q" and cells[0].sym in SIGNS)
    leads_with_digit = ucd.isdigit(cells[0].sym[:1]) or (cells[0].sym in DECIMAL_POINTS and len(cells) > 1)
    if not (sign or unit) or any(c in SIGNS for c in sign) or not (signed or leads_with_digit):
        return cells
    return [cells[0]._replace(num_edge=1 | (2 * (len(cells) == 1)))] + (
        cells[1:-1] + [cells[-1]._replace(num_edge=2)] if len(cells) > 1 else []
    )


def _has_equiv_punct(num: str) -> bool:
    """Whether active `args.equiv` declares a punctuation class touching a mark inside `num`."""
    from .. import equiv

    eq = equiv.current()
    return eq is not None and any(
        equiv.punctuation(ch) and any(ch in cls for cls in eq.classes) for ch in num
    )


def _left_operand(tokens: list[Token], i: int) -> bool:
    """Whether the reader's `left_operand` finds a left operand for a sign at token `i`."""
    return tokens[i].left_operand


def _pm_value_before(tokens: list[Token], i: int) -> bool:
    """Whether the reader's `pm_value_before` finds a value before the `\u00b1` at token `i`."""
    return tokens[i].pm_value_before


def _number_cells(
    num: str,
    i: int,
    start: bool,
    end: bool,
    group: int,
    touch: bool = False,
) -> list[Cell]:
    """The cells of a whole number: one exact atom, or, for plain digits, a run of digit cells as a word's
    digits are, so a number and the digits of a word (`12` and `A12`) are compared cell by cell, and a window
    takes the complete run only (it starts and ends at the number's edges)."""
    if (
        len(num) >= PAIR_SPAN
        and num[0] in SIGNS
        and (
            ucd.isdecimal(num[1:])
            or PLAIN_DECIMAL_RE.fullmatch(num[1:])
            or THIN_GROUPED_RE.fullmatch(num[1:])
        )
    ):
        return [
            # the sign is a cell of its own, never edited: a lost, added or changed sign is another number
            Cell(
                num[0],
                CellKind.QTY,
                i,
                start=start,
                end=False,
                free=False,
                group=group,
                glue=True,
                touch=touch,
            ),
            *_number_cells(num[1:], i, False, end, group, touch=touch),
        ]
    if (
        ucd.isdecimal(num)
        or PLAIN_DECIMAL_RE.fullmatch(num)
        or THIN_GROUPED_RE.fullmatch(num)
        or SCRIPT_DECIMAL_RE.fullmatch(num)
    ):
        last = len(num) - 1
        return [
            Cell(c, CellKind.NUM, i, start and j == 0, end and j == last, False, group, touch=touch)
            for j, c in enumerate(num)
        ]
    return [Cell(num, CellKind.QTY, i, start, end, False, group)]


def signed_starts(out: list[Cell], signed: list[int]) -> None:
    """A window does not start at a cell that follows a formula's sign."""
    for p in signed:
        if p < len(out):
            out[p] = out[p]._replace(start=False)


def _lead_signs(out: list[Cell], tokens: list[Token]) -> None:
    """A sign symbol before a leading decimal point drawn as another dot (`+·3`) is the same sign cell as the
    one a signed quantity splits into (`+.3`): the two meet. After a glued letter or digit it is a hyphen."""
    for x, c in enumerate(out):
        if c.kind != "c" or c.glue or c.tok + PAIR_SPAN >= len(tokens) or c.sym not in SIGNS:
            continue
        t, dot, num = tokens[c.tok], tokens[c.tok + 1], tokens[c.tok + 2]
        if (
            t.cls != SYM
            or t.canon not in SIGNS
            or dot.cls != SYM
            or dot.canon not in PLAIN_DOTS
            or num.cls != QTY
        ):
            continue
        if c.tok and tokens[c.tok - 1].end == t.start and tokens[c.tok - 1].cls in (WORD, QTY):
            continue
        out[x] = cell_as(c, CellKind.QTY, glue=True)


def _spaced_signs(out: list[Cell], tokens: list[Token], cased: bool) -> None:
    """A sign with no left operand is a cell of its own beside its number, glued or spaced (`− 0.756`,
    `−0.756`): the sign is never edited, and the one blank between the sign and the digits is an ordinary
    blank that costs one, on either side."""
    x = 0
    while (x := x + 1) < len(out) - 1:  # `out` shrinks when a sign and a currency sign merge below
        c = out[x]
        t = tokens[c.tok]
        if c.kind != "s" or t.cls != SPACE:
            continue
        s_, n_ = out[x - 1], out[x + 1]
        a, b = tokens[s_.tok], tokens[n_.tok]
        if not (
            a.cls == SYM
            and a.canon in SIGNS
            and b.cls == QTY
            and bool(b.canon)
            and (ucd.isdigit(b.canon[0]) or is_currency_symbol(b.canon[0]))
            and s_.tok + PAIR_SPAN == n_.tok
        ):
            continue
        if _left_operand(tokens, s_.tok) or (
            a.canon in PLUS_MINUS_SIGNS and _pm_value_before(tokens, s_.tok)
        ):
            continue  # a binary operator: the sign has a left operand
        if n_.kind == "q" and len(n_.sym) == 1 and is_currency_symbol(n_.sym):
            # a sign and the currency sign after it are one cell as the glued `−$5` has (`$-`), the blank
            # between them the cell of its own
            merged_sym = EMPTY_SYM.join(sorted(s_.sym + n_.sym)) if cased else s_.sym + n_.sym
            out[x - 1 : x + 2] = [
                Cell(merged_sym, CellKind.QTY, s_.tok, s_.start, False, False, s_.group),
                Cell(SPACE_SYM, CellKind.SPACE, c.tok, False, False, False, c.group, sign_blank=True),
            ]
            continue
        out[x - 1] = s_._replace(glue=True)
        out[x] = c._replace(free=False)
        out[x + 1] = n_._replace(start=False)  # a window never starts between a sign and its digits


def _sign_blanks(out: list[Cell], tokens: list[Token]) -> None:
    """The one blank between a sign and its number is a cell of its own."""
    x = 0
    # The one blank between a sign and its number costs 1 (a cell of its own), in both directions
    while x < len(out):
        t = tokens[out[x].tok]
        if (
            t.cls == QTY
            and len(t.text) > PAIR_SPAN
            and t.text[0] in SIGNS
            and is_blank(t.text[1])
            and t.text[1:].strip()
            and (x == 0 or out[x - 1].tok != out[x].tok)
        ):
            last = x + 1 == len(out) or out[x + 1].tok != out[x].tok
            out[x] = out[x]._replace(end=False)
            # its own symbol: no page blank is this one
            out.insert(
                x + 1,
                Cell(
                    SPACE_SYM, CellKind.SPACE, out[x].tok, False, last, False, out[x].group, sign_blank=True
                ),
            )
            x += 1
        elif (
            t.cls == QTY
            and CURRENCY_SPACED_SIGN_RE.match(t.text)
            and (x == 0 or out[x - 1].tok != out[x].tok)
        ):
            # `$ − 5`, `USD − 5`: the blank after the sign, before the number, is the same cell
            y = x
            while y < len(out) and out[y].tok == out[x].tok and out[y].kind not in KIND_NUM_OR_DIGIT:
                y += 1
            if y < len(out) and out[y].tok == out[x].tok:
                out[y - 1] = out[y - 1]._replace(end=False) if y - 1 >= x else out[y - 1]
                out.insert(
                    y,
                    Cell(
                        SPACE_SYM,
                        CellKind.SPACE,
                        out[x].tok,
                        False,
                        False,
                        False,
                        out[x].group,
                        sign_blank=True,
                    ),
                )
                x = y
        x += 1



def quantity_protection(out: list[Cell], tokens: list[Token], r: int) -> None:
    """The quantity_spec passes: sign blanks, role-change flags, exponent protection, glue and unit words."""
    _sign_blanks(out, tokens)
    _lead_signs(out, tokens)
    _spaced_signs(out, tokens, r >= RANK[CASED])
    protect_exponent_sign(tokens, out)
    glyph_exponents(tokens, out, True)
    mark_glue(out, tokens)


def _display_math_dollar(tokens: list[Token], i: int) -> bool:
    """A `$` touching another `$` is a math delimiter (`$$`, the close of a display span written over lines),
    never a currency sign."""
    t = tokens[i]
    if t.canon != "$":
        return False
    return any(
        0 <= j < len(tokens)
        and tokens[j].cls == SYM
        and tokens[j].canon == "$"
        and (tokens[j].end == t.start or tokens[j].start == t.end)
        for j in (i - 1, i + 1)
    )


def join_sites(tokens: list[Token]) -> tuple[bool, bool]:
    """Return `(has_currency_join, has_sign_join)` for `tokens`: three tokens in a row, a one-character
    symbol, a break and a plain number, the symbol a currency sign (or one that a fold of the cell's letter
    makes one) for the first join, a sign of `sign_break_number` for the second."""
    has_currency = False
    has_sign = False
    for a, b, c in zip(
        tokens, itertools.islice(tokens, 1, None), itertools.islice(tokens, 2, None), strict=False
    ):
        if not (a.cls == SYM and len(a.canon) == 1 and b.cls == BREAK and c.cls == QTY):
            continue
        ch = a.canon
        if (
            not has_currency
            and CURRENCY_NUMBER_RE.fullmatch(c.canon)
            and any(
                len(x) == 1 and is_currency_symbol(x)  # a fold may make several characters (`¼`)
                for x in {ch, fold.nfkc(ch), fold.fold_case(ch)}
            )
        ):
            has_currency = True
        if (
            not has_sign
            and (ch in _SIGN_ALWAYS or ch in _SIGN_IN_CELL)
            and SIGN_NUMBER_RE.fullmatch(c.canon)
        ):
            has_sign = True
        if has_currency and has_sign:
            break
    return has_currency, has_sign


def currency_break_number(
    out: list[Cell],
    tokens: list[Token],
) -> None:
    """A currency sign split from its plain number by a cell boundary or a block break is the quantity the
    gold writes with a blank (`$ 422,091` over `<td>$</td><td>422,091</td>` or
    `<p>$</p><p>422,091</p>`): the same
    cells as `$ 422,091`, as the break between two numbers is the gold's blank. A `<br>` is no such break, and
    the gold with no blank (`$422,091`) still fails, since the quantity then has a blank the gold does not."""
    for a in range(len(out) - PAIR_SPAN):
        sign, gap, first = out[a], out[a + 1], out[a + 2]
        if not (
            sign.kind == "c"
            and sign.start
            and sign.end
            and gap.tok == sign.tok + 1 == first.tok - 1
            and (gap.kind == "s" or (gap.kind == "b" and gap.block))
            and first.kind in KIND_NUM_OR_QTY
            and first.start
            and tokens[sign.tok].cls == SYM
            and len(sign.sym) == 1
            and is_currency_symbol(sign.sym)
            and tokens[gap.tok].cls == BREAK
            and tokens[first.tok].cls == QTY
        ) or _display_math_dollar(tokens, sign.tok):
            continue
        end = a + 2
        while end + 1 < len(out) and out[end + 1].tok == first.tok:
            end += 1
        # a plain number: digits and their separators, no unit, sign or percent sign
        if not (CURRENCY_NUMBER_RE.fullmatch(tokens[first.tok].canon) and out[end].end):
            continue
        # the break is a blank that is not free, as the gap of two numbers is: a gold with no blank there
        # (`$422,091`) does not meet it, unlike the typographic blank of `$ 422,091` in one string
        out[a] = cell_as(sign, CellKind.QTY, end=False)
        out[a + 1] = cell_as(
            gap,
            CellKind.SPACE,
            sym=SPACE_SYM,
            free=gap.kind == "s",
            optional=gap.kind == "s",
            block=False,
            seam=False,
        )
        out[a + 2] = first._replace(start=False, num_edge=first.num_edge | 1)
        out[end] = out[end]._replace(num_edge=out[end].num_edge | 2)


_SIGN_ALWAYS = {MINUS_SIGN: "-", **{c: "+" for c in PLUS_SIGNS}, **{c: c for c in PLUS_MINUS_SIGNS}}
_SIGN_IN_CELL = {c: "-" for c in MINUS_SIGNS if c != MINUS_SIGN}
_SIGN_OPENERS = frozenset(SIGN_BEFORE_OPENERS)


def sign_break_number(
    out: list[Cell],
    tokens: list[Token],
) -> None:
    """A sign and its plain number split by a break (`<br>`, a block break) is the signed number the gold
    writes with one blank (`- 0.687` with a minus sign): the same cells as the gold's, a signed quantity and
    the blank between a sign and a number, which costs one and which no break is free of. The
    signs are the ones the reader reads as a sign with a blank after them (minus, plus, plus-minus), and a
    hyphen or an en dash only in a table cell. The gold with no blank (`-0.687`) still fails, as it does
    against `- 0.687`."""
    from ..readings import Reading

    in_cell = isinstance(tokens, Reading) and tokens.in_cell
    a = 0
    while a < len(out) - PAIR_SPAN:
        sign, gap, first = out[a], out[a + 1], out[a + 2]
        t0 = sign.tok
        if not (
            sign.kind == "c"
            and sign.start
            and sign.end
            and gap.kind == "b"
            and first.kind == "n"
            and first.start
            and gap.tok == t0 + 1 == first.tok - 1
            and tokens[t0].cls == SYM
            and tokens[gap.tok].cls == BREAK
            and tokens[first.tok].cls == QTY
            and tokens[t0].cell == tokens[first.tok].cell
        ):
            a += 1
            continue
        ch = tokens[t0].canon
        canon = _SIGN_ALWAYS.get(ch) or (_SIGN_IN_CELL.get(ch) if in_cell else None)
        num = tokens[first.tok].canon
        before = out[a - 1] if a else None
        if (
            canon is None
            or not SIGN_NUMBER_RE.fullmatch(num)
            or not (before is None or before.kind == "b" or before.sym in _SIGN_OPENERS)
        ):
            a += 1
            continue
        end = a + 2
        while end + 1 < len(out) and out[end + 1].tok == first.tok:
            end += 1
        if not out[end].end:
            a += 1
            continue
        # the cells of the gold's `- 0.687`: a sign of its own, the blank, the digits (as `_number_cells`)
        digits = out[a + 2 : end + 1]
        digits[0] = digits[0]._replace(start=False)
        out[a : end + 1] = [
            cell_as(sign, CellKind.QTY, canon, start=True, end=False, glue=True),
            Cell(SPACE_SYM, CellKind.SPACE, first.tok, False, False, False, sign.group, sign_blank=True),
            *digits,
        ]
        a += 2


# (CURRENCY_SPACED_SIGN_RE lives in reading/classes.py)
