"""Exponents in the chain's cells: reading a raised or glyph exponent with its operand, protecting an
exponent's sign, and the passes that mark them.
"""

from ..core import PAIR_SPAN, TRIPLE_SPAN
from .cell import (
    CARET_SYM,
    KIND_CHAR_OR_NUM,
    KIND_DIGIT_OR_GLYPH,
    KIND_SCRIPT_BASE,
    KIND_SCRIPT_DIGIT,
    KIND_SCRIPT_FLAT,
    MINUS_SYM,
    Cell,
    CellKind,
    cell_as,
)
from ...reading.reader import BULLET, MARK, QTY, SPACE, SYM, WORD, Token
from .raised import raised_run
from .units import is_letter_run, is_spaced_unit_run
from omni_parse_bench.reading.classes import (
    CLOSE_PAREN,
    CODE_SEPARATORS,
    EXPONENT_OPERATOR_SET,
    MATH_ROOTS,
    MINUS_SIGNS,
    OPEN_PAREN,
    SCRIPT_SIGN_MAP,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUBSCRIPT_ZERO,
    script_digit_plain,
    script_digit_sym,
    SUPERSCRIPT_DIGITS,
    UNIT_PRODUCT_SIGNS,
)
from omni_parse_bench.reading import ucd


def raised_exponent_pass(
    out: list[Cell],
    tokens: list[Token],
    pieces: list,
    *,
    space_charged: bool = True,
) -> None:
    """Make an output operand's raised digits one unit with the operand, not a free mark.

    Edits `out` in place, on the gold as on the page, when `space_charged` is enabled.
    """
    if space_charged:
        # a raised digit touches its operand, as a gold's glyph of the same exponent does
        raised = _exponents(pieces, tokens)
        for p, c in enumerate(out):
            plain = script_digit_plain(c.sym, lowered=False) or c.sym
            if (
                ((c.tok, c.sym) in raised or (c.tok, plain) in raised)
                and p > 0
                and c.kind in KIND_SCRIPT_DIGIT
            ):
                out[p] = Cell(
                    c.sym,
                    c.kind,
                    c.tok,
                    False,
                    True,
                    False,
                    c.group,
                    touch=c.kind in KIND_DIGIT_OR_GLYPH,
                    struck=c.struck,
                )
                out[p - 1] = out[p - 1]._replace(end=False)




def _operator_at(pieces, j: int) -> bool:
    """Whether `pieces[j]` is an operator beside an operand: a symbol in
    `EXPONENT_OPERATOR_SET`, or an ASCII `-` with a blank on both sides. The caller passes `j` past any
    blank by the operand."""
    if not (0 <= j < len(pieces)) or pieces[j][1].cls != SYM:
        return False
    text = pieces[j][1].canon
    if text in EXPONENT_OPERATOR_SET:
        return True
    if text == "-":
        if (
            pieces[j][1].typo_dash or pieces[j][1].folded_dash or "folded_dash" in pieces[j][1].markup
        ):  # a typographic dash is not an operator
            return False
        left, right = (j - 1, j + 1)
        return all(0 <= q < len(pieces) and pieces[q][1].cls == SPACE for q in (left, right))
    return False


def _exponents(pieces, tokens: list[Token]) -> set[tuple[int, str]]:
    """Find the raised digits that are exponents, as (token index, glyph) pairs. A raised digit is an
    exponent anywhere in math, or on a word next to an operator, glued or one blank away. A raised digit
    run on any other word is a mark."""
    found: set[tuple[int, str]] = set()
    for x, (i, t) in enumerate(pieces):
        raised = (t.cls == SYM and raised_run(t.canon)) or (
            t.cls == MARK and ("sup" in t.markup or ucd.isdigit(t.canon))
        )
        if not raised or x == 0 or pieces[x - 1][1].cls != WORD:
            continue
        after = x + 1 + (x + 1 < len(pieces) and pieces[x + 1][1].cls == SPACE)
        w = x - 1
        bef = w - 1 - (w - 1 >= 0 and pieces[w - 1][1].cls == SPACE)
        if _operator_at(pieces, after) or _operator_at(pieces, bef):
            found.update((i, ch) for ch in t.canon)
    return found


def matching_open_parens(tokens: list[Token]) -> dict[int, int]:
    """Map each `)` token index to its matching `(` token index in one linear pass."""
    stack: list[int] = []
    match: dict[int, int] = {}
    for k, u in enumerate(tokens):
        if u.text == OPEN_PAREN:
            stack.append(k)
        elif u.text == CLOSE_PAREN and stack:
            match[k] = stack.pop()
    return match


def closing_bracket_base(
    tokens: list[Token],
    p: int,
    t: Token,
    match_open: dict[int, int] | None = None,
) -> bool:
    """Whether `t`, a glyph digit, stands directly on a closing bracket the text wrote (`Mg(OH)₂`, `(x)₂`): a
    count of the group, as after a letter. The bracket a root reads as (`\\sqrt{2}_5`) is no
    bracket of the text: a lowered digit after a root stays printed."""
    prev = tokens[p]
    if not (prev.cls == SYM and prev.canon == CLOSE_PAREN and prev.end == t.start):
        return False
    if match_open is not None:
        k = match_open.get(p)
        if k is not None:
            return not (k and tokens[k - 1].text[-1:] in MATH_ROOTS)
        return True
    depth = 0
    for k in range(p, -1, -1):
        depth += (tokens[k].canon == CLOSE_PAREN) - (tokens[k].canon == OPEN_PAREN)
        if depth == 0 and tokens[k].canon == OPEN_PAREN:
            return not (k and tokens[k - 1].text[-1:] in MATH_ROOTS)
    return True


def _next_unit_has_exp(tokens: list[Token], k: int) -> bool:
    """Whether `tokens[k]` is a short unit word immediately followed by a signed 1-digit exponent (`s-1`)."""
    return (
        k + PAIR_SPAN < len(tokens)
        and tokens[k].cls == WORD
        and is_letter_run(tokens[k].canon)
        and tokens[k + 1].cls == SYM
        and tokens[k + 1].canon in MINUS_SIGNS
        and tokens[k + 1].start == tokens[k].end
        and tokens[k + PAIR_SPAN].cls == QTY
        and tokens[k + PAIR_SPAN].start == tokens[k + 1].end
        and len(tokens[k + PAIR_SPAN].canon.lstrip(MINUS_SIGNS)) == 1
        and ucd.isdigit(tokens[k + 2].canon.lstrip(MINUS_SIGNS))
    )


def exp_context(tokens: list[Token], i: int) -> bool:
    """Whether a hyphen (token `i`) after a short letter run reads as an exponent (after a number, or
    beside another short letter run joined by a space or unit joiner in `UNIT_PRODUCT_SIGNS`). A one-letter
    capital (`H-2`, `K-1`, `T-1`, `Q-3`, docs/scoring/reader.md, rule `unit_exponent_dash`) requires a
    number, or a short letter run joined by a unit joiner (`·`, `×`, `/`), before it, or a following unit
    with its own exponent (`M-1s-1`, `M-1 s-1`)."""
    one_cap = len(tokens[i - 1].canon) == 1 and ucd.isupper(tokens[i - 1].canon)
    in_context = False
    if i >= TRIPLE_SPAN:
        before, pw = tokens[i - 2], tokens[i - 3]
        if before.cls == QTY and before.end == tokens[i - 1].start:
            in_context = True
        elif before.cls == SPACE:
            in_context = not one_cap and (
                pw.cls == QTY
                or (pw.cls == WORD and len(pw.canon) <= TRIPLE_SPAN and is_spaced_unit_run(pw.canon))
            )
        elif before.cls == SYM and before.canon in UNIT_PRODUCT_SIGNS:
            in_context = pw.cls == QTY or (
                pw.cls == WORD and len(pw.canon) <= TRIPLE_SPAN and is_spaced_unit_run(pw.canon)
            )
        elif before.cls == WORD or before.cls == SYM:
            return False
    elif i == PAIR_SPAN and tokens[0].cls == WORD:
        return False
    j = i + 2
    if not in_context and j < len(tokens):
        if tokens[j].start == tokens[i + 1].end and _next_unit_has_exp(tokens, j):
            in_context = True
        elif j + 1 < len(tokens) and tokens[j].cls == SPACE:
            if _next_unit_has_exp(tokens, j + 1):
                in_context = True
            elif not one_cap:
                t_next = tokens[j + 1]
                in_context = (
                    t_next.cls == WORD
                    and len(t_next.canon) <= TRIPLE_SPAN
                    and is_spaced_unit_run(t_next.canon)
                )
        elif not one_cap and j + 1 < len(tokens) and (
            tokens[j].cls == SYM and tokens[j].canon in UNIT_PRODUCT_SIGNS
        ):
            t_next = tokens[j + 1]
            in_context = (
                t_next.cls == WORD
                and len(t_next.canon) <= TRIPLE_SPAN
                and is_spaced_unit_run(t_next.canon)
            )
    return in_context


def _number_and_unit_word(text: str) -> bool:
    """Whether `text` is a number glued to a trailing letter run of any length (`5kg`, `10.5meters`)."""
    k = len(text)
    while k > 0 and not ucd.isdigit(text[k - 1]):
        k -= 1
    return 0 < k < len(text) and ucd.isdigit(text[0]) and is_letter_run(text[k:])


def protect_exponent_sign(tokens: list[Token], out: list[Cell]) -> None:
    """Protect the hyphen of a unit exponent sign, so no edit touches it. By
    `docs/scoring/laws.md#a-unit-exponent-belongs-to-a-glued-unit-run`, a dash+digit is an exponent only
    after a unit run glued to a number (`5kg-1`, not `Attachment-1` or `5 kg-1`)."""
    for x, c in enumerate(out):
        if c.kind != "c" or c.sym not in MINUS_SIGNS:
            continue
        i = c.tok
        t = tokens[i]
        if t.cls != SYM or i == 0 or i + 1 >= len(tokens):
            continue
        prev, nxt = tokens[i - 1], tokens[i + 1]
        glued_num_unit = (
            prev.cls == WORD
            and prev.end == t.start
            and (
                (
                    _number_and_unit_word(prev.canon)
                    and not (
                        i >= PAIR_SPAN
                        and tokens[i - PAIR_SPAN].cls == SYM
                        and tokens[i - PAIR_SPAN].text == "_"
                        and tokens[i - PAIR_SPAN].end == prev.start
                    )
                )
                or (is_spaced_unit_run(prev.canon) and exp_context(tokens, i))
            )
        )
        if not glued_num_unit:
            continue
        if not (
            nxt.cls == QTY
            and nxt.start == t.end
            and len(nxt.canon.lstrip(MINUS_SIGNS)) == 1
            and ucd.isdigit(nxt.canon.lstrip(MINUS_SIGNS))
        ):
            continue
        if (
            i + PAIR_SPAN < len(tokens)
            and tokens[i + PAIR_SPAN].start == nxt.end
            and tokens[i + PAIR_SPAN].cls in (WORD, QTY)
            and not _next_unit_has_exp(tokens, i + 2)
        ):
            continue
        out[x] = cell_as(c, CellKind.NUM, end=False, start=False)
        if x + 1 < len(out) and out[x + 1].tok == i + 1:
            out[x + 1] = out[x + 1]._replace(start=False)


# the symbols a raised or lowered digit after them has no operand to stand on: a hyphen, a slash, a point,
# a comma, a colon, a semicolon or an underscore is a separator (`iMyc-₂`), not a base (the raised-digit rule)
_SEPARATORS = frozenset(CODE_SEPARATORS)


def _separator(t: Token) -> bool:
    """Whether `t` is a separator written as such: a hyphen the page folded from a lowered or raised minus
    (`x₋₁`) or from a dash is no separator, and a raised or lowered symbol has no run to stand on."""
    return (
        t.cls == SYM
        and t.canon in _SEPARATORS
        and not (t.markup & {"sup", "sub", "folded_dash"} or t.folded_dash or t.typo_dash)
    )


def _exact_exponents(
    tokens: list[Token],
    sup: str,
    flat: bool = False,
) -> dict[int, tuple[str, dict[str, str]]]:
    """Map the token index of each raised or lowered exponent on a number, symbol or closing bracket to its
    printed text and digit table. Such an exponent is printed exactly, never flattened, so its sign and
    digits stay exact cells. After a letter the exponent may flatten (`x⁻¹` reads as `x-1` at Cased and
    Words), which `glyph_exponents` handles. With `flat` (Cased and Words, either side), a run on a
    separator has no base and is left out: the raised-digit rule reads its digits as plain ones."""
    subs = SUBSCRIPT_DIGITS
    tables = {"sup": {str(d): g for d, g in enumerate(sup)}, "sub": {str(d): g for d, g in enumerate(subs)}}
    signs = {"sup": SIGN_SCRIPT_FORMS["-"][0], "sub": SIGN_SCRIPT_FORMS["-"][1]}
    found: dict[int, tuple[str, dict[str, str]]] = {}
    base: dict[int, int] = {}  # token index of the base that a run of raised or lowered glyphs stands on
    match_open: dict[int, int] | None = None
    for i in range(1, len(tokens)):
        t, a = tokens[i], tokens[i - 1]
        if t.cls not in (SYM, QTY) or a.cls == BULLET or a.end != t.start:
            continue
        glyph_src = t.text if any(ch in sup or ch in subs for ch in t.text) else t.canon
        glyph = bool(glyph_src) and (
            all(ch in sup or ch == signs["sup"] for ch in glyph_src)
            or all(ch in subs or ch == signs["sub"] for ch in glyph_src)
        )
        wrapped = bool(t.markup & {"wrapped:sup", "wrapped:sub"})
        sub_marks = not wrapped and bool(t.marks) and all("sub" in m for m in t.marks)
        form = "sub" if ("sub" in t.markup or sub_marks) else "sup"
        form_marks = not wrapped and bool(t.marks) and all(form in m for m in t.marks)
        raised = (
            ("sup" in t.markup or "sub" in t.markup or form_marks)
            and (not t.marks or all(form in m for m in t.marks))
            and (
                ucd.isdecimal(t.canon[1:] if t.canon[:1] in MINUS_SIGNS else t.canon)
                or t.canon in MINUS_SIGNS
            )
        )
        root_i = base.get(i - 1, i - 1)
        root = tokens[root_i]
        if not (glyph or raised):
            if t.markup & {"sup", "sub"}:
                base[i] = root_i  # a bracket inside a raised run takes the run's base
            continue
        base[i] = root_i
        if root.cls == WORD and flat:
            continue
        if (
            root.cls == SYM
            and root.canon == ")"
            and (all(ch in subs or ch == signs["sub"] for ch in t.canon) if glyph else form == "sub")
        ):
            if match_open is None:
                match_open = matching_open_parens(tokens)
            if closing_bracket_base(tokens, root_i, t, match_open):
                continue  # a lowered digit after a closing bracket counts the group, as after a letter
        if flat and _separator(root):
            continue
        if root.cls == SPACE:
            # after a blank a raised run has no base, however it is written (D11): it is its own token, so
            # `pas <sup>(2)</sup>` and `pas ⁽²⁾` read like the inline `pas<sup>(2)</sup>`, and a gold's `(2)`
            # meets them
            continue
        if glyph:
            printed, table = (
                glyph_src,
                tables["sub" if all(ch in subs or ch == signs["sub"] for ch in glyph_src) else "sup"],
            )
        else:
            printed = "".join(
                signs[form] if ch in MINUS_SIGNS else tables[form].get(ch, ch) for ch in t.canon
            )
            table = tables[form]
        found[i] = (printed, table)
    return found


def _printed_cell(c: Cell, printed: str, table: dict[str, str]) -> str:
    """The printed glyph of one cell of a raised or lowered run: the token's whole printed text when the
    cell stands for all of it, else the glyph of its own digit or sign."""
    if len(c.sym) != 1:
        return printed
    if SCRIPT_SIGN_MAP.get(c.sym, c.sym) in MINUS_SIGNS:
        return printed[0] if printed[:1] in SIGN_SCRIPT_FORMS["-"] else c.sym
    return table.get(c.sym, c.sym)


def _plain_after_separator(tokens: list[Token], out: list[Cell], sup: str, exact: dict) -> None:
    """The raised-digit rule after a separator (`iMyc-₂`, `x/<sup>2</sup>`): the raised or lowered digits that
    `_exact_exponents` left out read as the plain digits they stand for, as after a letter. A run with a sign
    keeps its cells."""
    subs = SUBSCRIPT_DIGITS
    flat: set[int] = set()  # the tokens of the runs on a separator
    for i in range(1, len(tokens)):
        t = tokens[i]
        if i in exact or tokens[i - 1].end != t.start or not t.text:
            continue
        form = "sup" if "sup" in t.markup else "sub" if "sub" in t.markup else ""
        run = t.cls in (SYM, QTY, MARK) and (
            all(ch in sup or ch in subs for ch in t.canon) or bool(form and ucd.isdecimal(t.canon))
        )
        # (the reader keeps one glyph of a raised run that is a word of its own: `x-¹²` is `¹2`)
        run = run or (
            t.cls == WORD
            and any(ch in sup for ch in t.canon)
            and all(ch in sup or ucd.isdecimal(ch) for ch in t.canon)
        )
        root = tokens[i - 1]
        if run and (i - 1 in flat or _separator(root)):
            flat.add(i)
    for x, c in enumerate(out):
        if c.tok in flat and c.kind in KIND_SCRIPT_FLAT:
            digit = script_digit_plain(c.sym) or c.sym
            if ucd.isdecimal(digit):
                t = tokens[c.tok]
                lowered = "sub" in t.markup or all(ch in subs for ch in t.canon)
                out[x] = cell_as(c, CellKind.NUM, sym=digit, up=True, low=lowered, free=False)


def _expand_exponent_cell(grown: list[Cell], c: Cell, exp_info: tuple[str, dict[str, str]]) -> None:
    """Append printed exponent cells for base cell `c`."""
    printed = _printed_cell(c, *exp_info)
    lowered = exp_info[1].get("0") == SUBSCRIPT_ZERO
    for n, ch in enumerate(printed):
        last = c.end and n == len(printed) - 1
        prev = grown[-1] if grown else None
        on_letter = prev is not None and prev.kind == "c" and ucd.isalpha(prev.sym[-1:])
        charge = prev is not None and (prev.up or prev.low or prev.kind == "g")
        sign = ch in SCRIPT_SIGN_MAP and not on_letter and not charge and n == 0
        if lowered and c.kind == "z":
            sym = script_digit_sym(ch, lowered=True) if ucd.isdecimal(ch) else ch
            grown.append(cell_as(c, CellKind.LOW, sym=sym, free=False, start=False, end=last, sgn=sign))
        elif ucd.isdecimal(ch):
            grown.append(
                cell_as(
                    c, CellKind.DIGIT, sym=ch, up=not lowered, low=lowered, free=False, start=False, end=last
                )
            )
        else:
            k = CellKind.LOW if lowered and c.kind == "z" else CellKind.GLYPH
            grown.append(cell_as(c, k, sym=ch, free=False, start=False, end=last, sgn=sign))


def glyph_exponents(tokens: list[Token], out: list[Cell], at_text: bool) -> None:
    """Turn the printed glyphs of raised or lowered exponents into glyph cells. At Text, the printed form of
    a letter's negative exponent counts (`x⁻¹` is not `x-1`, and `<sup>-1</sup>` is the glyph form). At
    Cased and Words the folded reading is used, where the two forms are equal."""
    sup = SUPERSCRIPT_DIGITS
    sup_minus = SIGN_SCRIPT_FORMS["-"][0]
    marked: dict[int, str] = {}
    for i in range(1, len(tokens) - 1):
        a, s, d = tokens[i - 1], tokens[i], tokens[i + 1]
        if not (
            a.cls == WORD and s.cls == SYM and s.canon == "-" and d.cls == QTY and ucd.isdecimal(d.canon)
        ):
            continue
        if not (s.start == a.end and d.start == s.end):
            continue
        glyph = (s.text == sup_minus and d.text and all(ch in sup for ch in d.text)) or (
            "sup" in s.markup and "sup" in d.markup
        )
        if glyph:
            marked[i] = sup_minus
            marked[i + 1] = d.canon
    exponent = _exact_exponents(tokens, sup, not at_text)
    if not at_text:
        _plain_after_separator(tokens, out, sup, exponent)
    if exponent:
        grown: list[Cell] = []
        for c in out:
            if c.tok in exponent and c.kind in KIND_SCRIPT_BASE:
                _expand_exponent_cell(grown, c, exponent[c.tok])
            else:
                grown.append(c)
        out[:] = grown
    if not at_text:
        for x, c in enumerate(out):
            if (
                c.sym == sup_minus
                and c.kind in KIND_CHAR_OR_NUM
                and tokens[c.tok].canon == "-"
            ):
                out[x] = cell_as(c, c.kind, sym=MINUS_SYM)  # Cased and Words read the folded sign
    if at_text:
        for x, c in enumerate(out):  # at Exact, `12m²` is not `12m2`: keep the printed exponent form
            if (
                c.kind == "u"
                and c.sym[:1] == "^"
                and ucd.isdecimal(c.sym[1:].lstrip("-"))
                and tokens[c.tok].cls == QTY
                and any(ch in sup for ch in tokens[c.tok].text)
            ):
                digits = "".join(sup[int(ch)] if ucd.isdecimal(ch) else ch for ch in c.sym[1:])
                out[x] = cell_as(c, c.kind, CARET_SYM + digits)
    if not marked:
        return
    for x, c in enumerate(out):
        m = marked.get(c.tok)
        if m is None:
            continue
        if m == sup_minus:
            out[x] = cell_as(
                c, CellKind.GLYPH, m if at_text else MINUS_SYM, between=True, free=False, start=False
            )
        elif at_text and ucd.isdecimal(c.sym):
            out[x] = cell_as(c, CellKind.GLYPH, sup[int(c.sym)], between=True, start=False)


def glyph_marks(pieces, tokens, flags=None):
    """Turn adjacent superscript glyphs after a word (`Browser²⁴`) and raised math glyph marks
    (`$^\\ddagger$`) into `flags.mark_at` / `flags.skip_at` metadata without rewriting tokens."""
    runs: list[tuple[int, int, str]] = []
    skip: set[tuple[int, int]] = set()
    glyphs_only = False
    for i, t in pieces:
        if (
            runs
            and t.cls == SYM
            and raised_run(t.canon)
            and tokens[runs[-1][0]].cls == SYM
            and runs[-1][1] + len(runs[-1][PAIR_SPAN]) == t.start
            and glyphs_only
        ):
            pi, ps, pc = runs[-1]
            runs[-1] = (pi, ps, pc + t.canon)
            skip.add((i, t.start))
        else:
            runs.append((i, t.start, t.canon))
            glyphs_only = all(ch in SUPERSCRIPT_DIGITS for ch in t.canon)
    raised = _exponents(pieces, tokens)
    if flags is None:
        return pieces
    flags.skip_at.update(skip)
    run_canon = {(i, s): c for i, s, c in runs}
    for x, (i, t) in enumerate(pieces):
        if (i, t.start) in skip:
            continue
        canon = run_canon.get((i, t.start), t.canon)
        if (
            t.cls in (SYM, MARK)
            and raised_run(canon)
            and x > 0
            and pieces[x - 1][1].cls == WORD
            and not any((i, ch) in raised for ch in canon)
            and tokens[i].cell == tokens[pieces[x - 1][0]].cell
        ):
            digits = "".join(str(SUPERSCRIPT_DIGITS.index(ch)) for ch in canon)
            flags.mark_at[(i, t.start)] = (digits, t.markup | {"sup"})
    return pieces


def unit_exponent_letters(out: list[Cell]) -> None:
    """Marks the unit letters before an exponent's `^` cell (`m²`) as `exp`."""
    for x in range(1, len(out)):
        if out[x].kind == "u" and out[x].sym[:1] == "^":
            y = x - 1
            while y >= 0 and out[y].kind == "u" and out[y].sym[:1] != "^":
                out[y] = out[y]._replace(exp=True)
                y -= 1
