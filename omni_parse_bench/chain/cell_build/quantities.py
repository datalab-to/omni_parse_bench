"""Quantities in the chain's cells: this module owns quantity emission and quantity protection.

Emission: `quantity_cells` is the emitter `cells` calls for a `Qty` token, the cells of an atomic
quantity as the spec reads them (sign or currency, number, blank and unit; section 2.5 for the unit
cells, 2.6 for a signed exponent; `quantity_spec`, `unit_after_number`, `qty_atomic`). `_unit_cells`
is the cells of a unit (one exact cell per letter, a signed exponent one exposed cell).

Protection: `quantity_protection` runs the quantity_spec passes that keep a quantity atomic (sign
blanks, role changes, exponent protection, glue, unit words and the literal-reading window edges).
The passes that later read these cells are named at the call site in `cells`.

The unit candidates, the currency and sign splits and the digit-run cells stay in `units.py`, which
this module imports from; `units.py` never imports from this module.
"""
from __future__ import annotations

import unicodedata

import regex

from ...math import quantity
from ...reading import reader
from ...reading.reader import linescan
from ...reading.reader import MATH, QTY, SPACE, SYM, WORD, Token
from ..core import CASED, RANK, TEXT, WORDS, Cell
from ..cost import _script_glyph
from .exponents import EXPONENT, glyph_exponents, protect_exponent_sign
from .raised import raised_pair
from .units import math_pm, signed_after_unit, split_currency
from .words import _lower


def quantity_cells(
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
            # a fraction glyph is one cell, never equal to the spelled `1/2` at Text (gate1 B8:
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
        return True  # spec v1.5 W3: an ISO 4217 code after the number is a suffix currency, as a symbol is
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


# `_mark_glue` only needs to try prefixes up to the longest known unit. Longer
# prefixes cannot equal any member of `quantity.UNITS`.
_MAX_UNIT_LENGTH = max(map(len, quantity.UNITS), default=0)


def signed_starts(out: list[Cell], signed: list[int]) -> None:
    """A window does not start at a cell that follows a formula's sign."""
    for p in signed:
        if p < len(out):
            out[p] = out[p]._replace(start=False)


def quantity_protection(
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
            # U2/SS1: the sign after a blank behind a unit (`kg -1`) is a Sign, never the exponent of
            # a unit (`kg-1`): a role change fails at every budget
            for x, c in enumerate(out):
                if (
                    c.kind == "q" and tokens[c.tok].text[:1] in ("-", "\u2212") and c.tok >= 2
                    and signed_after_unit(tokens, c.tok - 1)
                ):
                    out[x] = c._replace(between=True)
        protect_exponent_sign(tokens, out)
        glyph_exponents(tokens, out, r == RANK[TEXT])
        _mark_glue(out, tokens, r >= RANK[WORDS] and "quantity_spec" in rules)
        _unit_character_words(tokens, out)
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
                    and tokens[y].end == tokens[y + 1].start for y in range(i, j)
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
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # a math span's unit with a raised exponent (`3250 $m^{2}$`), one blank after a
        # number, is the unit `m²`: no window ends at the unit before its exponent
        for x, c in enumerate(out[:-1]):
            n = out[x + 1]
            if (
                c.kind == "p" and c.end and n.kind == "g" and n.tok == c.tok and tokens[c.tok].cls == MATH
                and c.tok >= 2 and tokens[c.tok - 1].cls == SPACE and tokens[c.tok - 2].cls == QTY
            ):
                out[x] = c._replace(end=False)


_CURRENCY_SPACED_SIGN = regex.compile(
    r"(?:\p{Sc}|[A-Z]{3})[ \u00a0\u202f\u2009]?[-\u2212\uff0d\ufe63+\uff0b\u00b1][ \u00a0\u202f\u2009]\S"
)


def _unit_character_words(tokens: list[Token], out: list[Cell]) -> None:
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
