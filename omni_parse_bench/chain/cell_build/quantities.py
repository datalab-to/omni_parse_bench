"""Quantities in the chain's cells: this module owns quantity emission and quantity protection.

Emission: `quantity_cells` is the emitter `cells` calls for a `Qty` token, the cells of an atomic
quantity as the scorer reads them (sign or currency, number, blank and unit;
`quantity_spec`, `unit_after_number`, `qty_atomic`). `_unit_cells` is the cells of a unit (one exact cell
per letter, a signed exponent one exposed cell).

Protection: `quantity_protection` runs the quantity_spec passes that keep a quantity atomic (sign
blanks, role changes, exponent protection, glue, unit words and the literal-reading window edges).
The passes that later read these cells are named at the call site in `cells`.

The unit candidates, the currency and sign splits and the digit-run cells stay in `units.py`, which
this module imports from; `units.py` never imports from this module.
"""
from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...math import quantity
from ...reading.reader import BREAK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from ...reading.reader.charscripts import SPACED, script_class
from ..core import CASED, RANK, TEXT, WORDS, Cell, CellContext
from ..cost import _script_glyph
from .exponents import EXPONENT, glyph_exponents, protect_exponent_sign
from .raised import raised_pair
from .units import mark_glue, math_pm, signed_after_unit, split_currency, unit_character_words
from .words import lower


def quantity_cells(
    out: list[Cell],
    ctx: CellContext,
    i: int,
    t: Token,
    group: int,
    mixed: list[int],
) -> None:
    """The cells of an atomic quantity: sign or currency, number, blank and unit."""
    tokens, rules, r, cased, gold = ctx.tokens, ctx.rules, ctx.r, ctx.cased, ctx.gold
    if _glyph_after_integer(tokens, i, t, rules):
        mixed.append(len(out))
        out.append(Cell(" ", "s", i, False, False, True, group))  # the implied boundary: a free blank
    # the fraction slash U+2044 (NFKC writes a vulgar fraction with it) is the ASCII fraction stroke
    canon = t.canon.replace("\u2044", "/") if "quantity_spec" in rules else t.canon
    head, blank, unit = (
        (quantity.split_unit if "quantity_spec" in rules else _split_unit)(
            ("\u00b1" if i > 0 and not gold and math_pm(tokens, i - 1) else "") + canon
        )
        if "unit_after_number" in rules
        else (canon, "", "")
    )
    if r >= RANK[WORDS] and "quantity_spec" in rules:
        head = EXPONENT.sub(lambda m: "e", head)
    if (
        "quantity_spec" in rules and r < RANK[CASED] and "/" in head
        and _glyph_after_integer(tokens, i, t, rules)
    ):
        glyph = next((ch for ch in t.text if unicodedata.name(ch, "").startswith("VULGAR FRACTION")), None)
        if glyph is not None:
            # a fraction glyph is one cell, never equal to the spelled `1/2` at Text (row B8:
            # the same at Cased)
            head = regex.sub(r"\d+/\d+", glyph, head, count=1)
    lead = split_currency(head) if "unit_after_number" in rules else None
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
                        lower(ch) if low else ch, "c", i, (not suffix) and j == 0, False, False, group, True,
                    )
                )
        else:
            out.append(Cell(sign, "q", i, not suffix, False, False, group))
        if gap:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_number_edges(_number_cells(num, i, False, not unit, group, rules), sign, unit))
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
        glued = not _after_glued_pm(tokens, i, gold, rules)
        out.extend(_number_edges(_number_cells(head, i, glued, decade, group, rules), "", unit, blank))
        if blank:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))


def _unit_cells(unit: str, i: int, group: int, rules: frozenset[str], bound: bool = False) -> list[Cell]:
    """The cells of a unit: one exact cell for a percent or currency sign, else one exact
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


def _decade(tokens: list[Token], i: int, head: str) -> bool:
    """ a number of a glued `s` is also a decade candidate that adds an edge at the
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
    """ a vulgar fraction glyph directly after an integer is a mixed number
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


def _after_glued_pm(tokens: list[Token], i: int, gold: bool, rules: frozenset[str]) -> bool:
    """a Number glued after a plus-minus of a page belongs to it as its Sign: no bare-number
    window starts there (`98.06\u00b15.88` does not expose 5.88; a spaced `\u00b1 5.88` and `\u2213` do)."""
    if gold or "space_charged" not in rules or i == 0:
        return False
    p = tokens[i - 1]
    return p.cls == SYM and p.text == "\u00b1" and p.end == tokens[i].start


# D: digit groups in a thin or narrow no-break space: cells like the NBSP reading, so a space of another width
# is one edit at Text
_THIN_GROUPED = regex.compile(r"\d{1,3}(?:[\u2009\u202f]\d{3})+(?:[.,]\d+)?")


# one separator between digit runs: cells too, as a word's digits are
_PLAIN_DECIMAL = regex.compile(r"\d+[.,]\d+")


def _number_edges(cells: list[Cell], sign: str, unit: str, blank: str = " ") -> list[Cell]:
    """Mark the first and last cell of the number part of a quantity that carries a currency sign (`sign`) or
    a unit or percent sign (`unit`) with `num_edge` (rule `number_in_qty`). A number that carries a sign
    (`-12`, `+12`) is not marked: its cells hold the sign, a different number. Nor is a single letter glued to
    the number (`5m`, `2023b`: `blank` is empty): a letter after digits is not read as a unit here. A Han, kana
    or Hangul letter is no such letter: those scripts have no spaces, so one beside a number bounds it as a
    space would (`1.115亿`)."""
    if unit and not blank and len(unit) == 1 and unit.isalpha() and script_class(unit) == SPACED:
        return cells
    if not (sign or unit) or "+" in sign or "-" in sign or "\u2212" in sign or not cells[0].sym[:1].isdigit():
        return cells
    return [cells[0]._replace(num_edge=1 | (2 * (len(cells) == 1)))] + (
        cells[1:-1] + [cells[-1]._replace(num_edge=2)] if len(cells) > 1 else []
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


def _written_after(t: Token) -> bool:
    """A quantity whose currency sign is written after the number (the reader keeps its canon with the sign
    first)."""
    w = t.text.rstrip()
    w = w.lstrip("+-\u2212\u00b1")  # a leading sign does not change the side of the currency sign
    if w[-3:] in quantity.ISO4217 and w[-3:].isupper() and not w[:1].isalpha():
        return True  # an ISO 4217 code after the number is a suffix currency, as a symbol is
    return bool(w) and unicodedata.category(w[-1]) == "Sc" and unicodedata.category(w[0]) != "Sc"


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


def signed_starts(out: list[Cell], signed: list[int]) -> None:
    """A window does not start at a cell that follows a formula's sign."""
    for p in signed:
        if p < len(out):
            out[p] = out[p]._replace(start=False)


def _sign_blanks(out: list[Cell], tokens: list[Token]) -> None:
    """The one blank between a sign and its number is a cell of its own (SS1, SS1b)."""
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


def _unit_sign_roles(out: list[Cell], tokens: list[Token]) -> None:
    """A sign after a blank behind a unit (`kg -1`) is a Sign, never a unit's exponent (U2, SS1)."""
    # U2/SS1: the sign after a blank behind a unit (`kg -1`) is a Sign, never the exponent of
    # a unit (`kg-1`): a role change fails at every budget
    for x, c in enumerate(out):
        if (
            c.kind == "q" and tokens[c.tok].text[:1] in ("-", "\u2212") and c.tok >= 2
            and signed_after_unit(tokens, c.tok - 1)
        ):
            out[x] = c._replace(between=True)


def _literal_math_edges(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """In the literal reading a window opens or closes inside a math span only where its characters allow."""
    # the tokens of a literal span that holds a TeX command (`\\alpha`): it is atomic, windows only at its
    # `$` edges (; allows inside only for a span without one)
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
                and tokens[y].end == tokens[y + 1].start
                # the delimiters `\(` and `\)` that open and close the span are no TeX command
                and not (tokens[y + 1].text in "()[]" and y in (i, j - 2))
                for y in range(i, j)
            ):
                tex_span.update(range(i, j))
            i = j
    # in the literal reading no window opens inside a math span (its cells cost what they
    # cost elsewhere)
    for x, c in enumerate(out):
        if tokens[c.tok].math and not gold:
            # a window neither starts nor ends inside the span: only at its opening and closing `$`
            edge_l = c.tok == 0 or not tokens[c.tok - 1].math
            edge_r = c.tok + 1 == len(tokens) or not tokens[c.tok + 1].math
            # the literal reading is add-only, its characters are text: a window may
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
                while last + 1 < len(tokens) and raised_pair(tokens[last], tokens[last + 1]):
                    # the glyphs of one raised run (`m¹⁰`) are one token after `glyph_marks`: the edge is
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


def _math_unit_exponent_edge(out: list[Cell], tokens: list[Token]) -> None:
    """No window ends at a math span's unit before its raised exponent (`3250 $m^{2}$`)."""
    # a math span's unit with a raised exponent (`3250 $m^{2}$`), one blank after a
    # number, is the unit `m²`: no window ends at the unit before its exponent
    for x, c in enumerate(out[:-1]):
        n = out[x + 1]
        if (
            c.kind == "p" and c.end and n.kind == "g" and n.tok == c.tok and tokens[c.tok].cls == MATH
            and c.tok >= 2 and tokens[c.tok - 1].cls == SPACE and tokens[c.tok - 2].cls == QTY
        ):
            out[x] = c._replace(end=False)


def quantity_protection(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], r: int,
) -> None:
    """The quantity_spec passes: sign blanks, role-change flags, exponent protection, glue, unit words and the
    literal-reading window edges."""
    if "quantity_spec" in rules:
        _sign_blanks(out, tokens)
        _unit_sign_roles(out, tokens)
        protect_exponent_sign(tokens, out)
        glyph_exponents(tokens, out, r == RANK[TEXT])
        mark_glue(out, tokens, r >= RANK[WORDS] and "quantity_spec" in rules)
        unit_character_words(tokens, out)
        _literal_math_edges(out, tokens, gold, rules)
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        _math_unit_exponent_edge(out, tokens)


def _display_math_dollar(tokens: list[Token], i: int) -> bool:
    """A `$` touching another `$` is a math delimiter (`$$`, the close of a display span written over lines),
    never a currency sign."""
    t = tokens[i]
    if t.text != "$":
        return False
    return any(
        0 <= j < len(tokens) and tokens[j].cls == SYM and tokens[j].text == "$"
        and (tokens[j].end == t.start or tokens[j].start == t.end)
        for j in (i - 1, i + 1)
    )


def currency_break_number(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str],
) -> None:
    """A currency sign split from its plain number by a cell boundary or a block break is the quantity the
    gold writes with a blank (`$ 422,091` over `<td>$</td><td>422,091</td>` or
    `<p>$</p><p>422,091</p>`): the same
    cells as `$ 422,091`, as the break between two numbers is the gold's blank. A `<br>` is no such break, and
    the gold with no blank (`$422,091`) still fails, since the quantity then has a blank the gold does not."""
    if gold or "currency_join" not in rules or "quantity_spec" not in rules or "qty_atomic" not in rules:
        return
    for a in range(len(out) - 2):
        sign, gap, first = out[a], out[a + 1], out[a + 2]
        if not (
            sign.kind == "c" and sign.start and sign.end and gap.tok == sign.tok + 1 == first.tok - 1
            and (gap.kind == "s" or (gap.kind == "b" and gap.block))
            and first.kind in ("n", "q") and first.start
            and tokens[sign.tok].cls == SYM and len(sign.sym) == 1 and unicodedata.category(sign.sym) == "Sc"
            and tokens[gap.tok].cls == BREAK and tokens[first.tok].cls == QTY
        ) or _display_math_dollar(tokens, sign.tok):
            continue
        end = a + 2
        while end + 1 < len(out) and out[end + 1].tok == first.tok:
            end += 1
        # a plain number: digits and their separators, no unit, sign or percent sign
        if not (regex.fullmatch(r"\d[\d.,\u2019\u2009\u202f]*", tokens[first.tok].canon) and out[end].end):
            continue
        # the break is a blank that is not free, as the gap of two numbers is: a gold with no blank there
        # (`$422,091`) does not meet it, unlike the typographic blank of `$ 422,091` in one string
        out[a] = sign._replace(kind="q", end=False)
        out[a + 1] = gap._replace(sym=" ", kind="s", free=False, block=False, seam=False)
        out[a + 2] = first._replace(start=False, num_edge=first.num_edge | 1)
        out[end] = out[end]._replace(num_edge=out[end].num_edge | 2)


_SIGN_ALWAYS = {"\u2212": "-", "+": "+", "\uff0b": "+", "\u00b1": "\u00b1", "\u2213": "\u2213"}
_SIGN_IN_CELL = {"-": "-", "\uff0d": "-", "\ufe63": "-"}
_SIGN_OPENERS = frozenset("([{,;:=\uff08\uff1a\uff1b\uff0c")


def sign_break_number(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str],
) -> None:
    """A sign and its plain number split by a break (`<br>`, a block break) is the signed number the gold
    writes with one blank (`- 0.687` with a minus sign): the same cells as the gold's, a signed quantity and
    the blank of SS1, which costs one and which no break between a sign and a number is free of (T7). The
    signs are the ones the reader reads as a sign with a blank after them (minus, plus, plus-minus), and a
    hyphen or an en dash only in a table cell. The gold with no blank (`-0.687`) still fails, as it does
    against `- 0.687`."""
    if gold or "sign_join" not in rules or "quantity_spec" not in rules or "qty_atomic" not in rules:
        return
    in_cell = getattr(tokens, "in_cell", False)
    a = 0
    while a < len(out) - 2:
        sign, gap, first = out[a], out[a + 1], out[a + 2]
        t0 = sign.tok
        if not (
            sign.kind == "c" and sign.start and sign.end and gap.kind == "b" and first.kind == "n"
            and first.start and gap.tok == t0 + 1 == first.tok - 1
            and tokens[t0].cls == SYM and tokens[gap.tok].cls == BREAK and tokens[first.tok].cls == QTY
            and tokens[t0].cell == tokens[first.tok].cell
        ):
            a += 1
            continue
        ch = tokens[t0].text
        canon = _SIGN_ALWAYS.get(ch) or (_SIGN_IN_CELL.get(ch) if in_cell else None)
        num = tokens[first.tok].canon
        before = out[a - 1] if a else None
        if (
            canon is None or not regex.fullmatch(r"\d+(?:[.,]\d+)*", num)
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
        out[a:end + 1] = [
            sign._replace(sym=canon + num, kind="q", start=True, end=False),
            Cell("\u2423", "s", first.tok, False, True, False, sign.group),
        ]
        a += 2


_CURRENCY_SPACED_SIGN = regex.compile(
    r"(?:\p{Sc}|[A-Z]{3})[ \u00a0\u202f\u2009]?[-\u2212\uff0d\ufe63+\uff0b\u00b1][ \u00a0\u202f\u2009]\S"
)


def lowercase_code_after(tokens: list[Token], i: int) -> tuple[Token, tuple[int, ...]] | None:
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
    if j + 1 < len(tokens) and tokens[j + 1].cls == WRAP and tokens[j + 1].start == w.end:
        return None  # `1 cop-` then `aa`: the letters run on past a line-end hyphen, a word and no code
    gap2 = j + 1 < len(tokens) and tokens[j + 1].cls == SPACE and tokens[j + 1].text in (" ", "\u00a0")
    after = j + 1 + gap2
    if after < len(tokens) and tokens[after].cls == QTY:
        return None  # `8386 usd 2`: the code is the prefix of the number after it, as `8386 USD 2` reads
    code = w.text.upper()
    sign = t.canon[: len(t.canon) - len(num)]
    merged = dataclasses.replace(t, text=t.text + gap + code, canon=sign + code + num, end=w.end)
    return merged, tuple(range(i + 1, j + 1))
