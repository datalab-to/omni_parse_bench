"""Build the chain's cell sequence from a token list for a scoring point."""

from array import array


from ..core import (
    CASED,
    INF,
    PAIR_SPAN,
    POINTS,
    RANK,
    TRIPLE_SPAN,
    WORDS,
)
from ...reading import fold
from ...reading.classes import (
    ASCII_HYPHEN,
    ASCII_PERIOD,
    DECIMAL_POINTS,
    LEAD_DOTS,
    LETTER_RUN_RE,
    LOWERED_COUNT_PREVS,
    PLUS_MINUS_SIGN,
    SIGNED_DIGITS_RE,
    STRIKE_MARKUP,
    is_currency_symbol,
    script_digit_sym,
)
from ...reading.reader import (
    BREAK,
    BULLET,
    CONTENT,
    IMAGE,
    MARK,
    QTY,
    SPACE,
    SYM,
    WORD,
    Token,
)
from ...reading.classes import CASE_FRACTION_RE, CHARACTER, SPACED, script_class
from .cell import (
    COMMA_SYM,
    EMPTY_SYM,
    KIND_ALL_DIGIT,
    KIND_ALL_DIGIT_CHAR_SPACE,
    KIND_NUM_OR_SPACE,
    KIND_TEXT_DIGIT_QTY,
    KIND_TEXT_OR_DIGIT,
    MINUS_SYM,
    SPACE_SYM,
    Cell,
    CellContext,
    CellKind,
    PieceFlags,
    cell_as,
)
from .quantities import (
    unit_run_after,
    currency_break_number,
    quantity_cells,
    quantity_protection,
    sign_break_number,
    signed_starts,
)
from .raised import (
    mark_runs,
    raised_mark_touch,
    raised_run_tails,
    word_glyph_digits,
)
from .raised_plain import raised_digits, raised_numbers
from .exponents import (
    glyph_marks,
    matching_open_parens,
    raised_exponent_pass,
    unit_exponent_letters,
)
from .roles import digit_run, is_script_run
from .bullets import transparent
from .digit_runs import digit_run_cells, fix_digit_gaps
from .breaks import break_cells, seams
from .spacing import (
    affiliation_marks_free,
    bar_blank,
    blank_cells,
    fullwidth_blanks,
    number_follows,
    rejoin_combining_marks,
)
from .words import (
    dash_and_code_flags,
    gold_word_bundles,
    mark_cells,
    phrase_script_starts,
    precompute_comb_case,
    script_digit_cell,
    symbol_cells,
)
from .lists import bracket_context, in_math_bracket, list_parts, math_brackets
from omni_parse_bench.reading.classes import (
    ASCII_OPENERS,
    script_digit_plain,
    script_form_base,
    SUP_MINUS,
)
from .sites import apply_optional_sites, leader_runs
from ...reading import ucd


def _prepare_pieces(
    tokens: list[Token],
    split_brackets: bool,
    *,
    space_charged: bool = True,
) -> tuple[list[Token], list, list[bool] | None, PieceFlags]:
    """Prepare the `pieces` stream, `inside` flags, and `piece_flags` of `tokens`."""
    flags = PieceFlags(set(), {}, set())
    pieces = list(enumerate(tokens))
    if space_charged:
        pieces = leader_runs(pieces, tokens, flags=flags)
        pieces = glyph_marks(pieces, tokens, flags)
    inside = bracket_context(tokens)
    if inside is not None and not split_brackets:
        inside = [False] * len(tokens)
    if inside is not None:
        inside = math_brackets(inside, pieces)
    return tokens, pieces, inside, flags


def _emit_sub_digits(
    out: list[Cell], pieces: list, x: int, i: int, t: Token, group: int, flags: PieceFlags
) -> None:
    """Emit cells for a `<sub>`/`$_d$` digit run."""
    after_mathblank = x >= PAIR_SPAN and (
        pieces[x - 1][1].mathblank or "mathblank" in pieces[x - 1][1].markup
    )
    prev_piece = pieces[x - PAIR_SPAN][1] if after_mathblank else (pieces[x - 1][1] if x > 0 else None)
    glued_count = (
        all(ucd.isdigit(ch) for ch in t.canon)
        and prev_piece is not None
        # D11: lowered digits glued to a word, closing bracket, hyphen or period are a count/index
        and (
            prev_piece.cls == WORD
            or (
                prev_piece.cls == SYM
                and (ucd.is_close_bracket(prev_piece.canon) or prev_piece.canon in LOWERED_COUNT_PREVS)
            )
        )
        and (after_mathblank or prev_piece.end == t.start)
    )
    for k_ch, ch in enumerate(t.canon):
        if glued_count:
            out.append(
                script_digit_cell(
                    ch,
                    i,
                    k_ch == len(t.canon) - 1,
                    False,
                    group,
                    lowered=True,
                    words_kind="z",
                )
            )
        elif ucd.isdigit(ch):
            out.append(
                script_digit_cell(
                    ch,
                    i,
                    k_ch == len(t.canon) - 1,
                    False,
                    group,
                    lowered=True,
                    words_kind="z",
                    start=k_ch == 0,
                )
            )
        else:
            out.append(
                Cell(
                    ch,
                    CellKind.NUM if t.cls == QTY and not glued_count else CellKind.CHAR,
                    i,
                    k_ch == 0,
                    k_ch == len(t.canon) - 1,
                    False,
                    group,
                )
            )


def _emit_leader_run(
    out: list[Cell],
    pieces: list,
    x: int,
    i: int,
    t: Token,
    group: int,
    gold: bool,
    cased: bool,
) -> None:
    """Emit cells for a uniform leader run (`lrun`)."""
    from ...reading import leaders

    canon = t.canon if len(t.canon) > 1 else t.canon * leaders.MIN_WEIGHT
    unspaced = out and isinstance(out[-1].sym, str) and (script_class(out[-1].sym[-1:]) != SPACED)
    if out and out[-1].kind != "s" and not unspaced:
        after = next((u for _, u in pieces[x + 1 :] if u.cls != SPACE), None)
        ends = after is None or after.cls == BREAK or after.cell != t.cell
        out.append(
            Cell(
                SPACE_SYM,
                CellKind.SPACE,
                i,
                start=False,
                end=False,
                free=ends and cased,
                group=group,
                optional=ends and cased,
            )
        )
    out.append(Cell(canon, CellKind.CHAR, i, start=True, end=True, free=cased, group=group))


def _emit_qty_token(
    out: list[Cell], ctx: CellContext, i: int, t: Token, group: int, inside: list[bool] | None = None
) -> None:
    """Emit cells for an atomic `QTY` token with raised/lowered mark preservation."""
    tokens, r = ctx.tokens, ctx.r
    if (
        inside is not None
        and "," in t.canon
        and (inside[i] or in_math_bracket(inside, i, t))
        and len(parts := list_parts(t.canon)) > 1
    ):
        for n, part in enumerate(parts):
            if n:
                out.append(Cell(COMMA_SYM, CellKind.LIST, i, True, True, False, group))
            for k, ch in enumerate(part):
                ch_kind = CellKind.QTY if is_currency_symbol(ch) else CellKind.NUM
                out.append(Cell(ch, ch_kind, i, k == 0, k == len(part) - 1, False, group))
        return
    first_cell = len(out)
    quantity_cells(out, ctx, i, t, group)
    written = [m & {"sup", "sub"} for m in t.marks]
    if (
        r == RANK[CASED]
        and any(written)
        and len(written) == len(t.canon) == len(out) - first_cell
        and not CASE_FRACTION_RE.fullmatch(t.canon)  # (a case fraction is the fraction, not raised digits)
    ):
        out[first_cell:] = [
            cell_as(c, c.kind, script_digit_sym(c.sym, lowered="sub" in form))
            if form and c.kind == CellKind.NUM and ucd.isdecimal(c.sym)
            else c
            for c, form in zip(out[first_cell:], written, strict=True)
        ]
    if (
        i + 1 < len(tokens)
        and tokens[i + 1].start == t.end
        and tokens[i + 1].cls == WORD
        and tokens[i + 1].marks
        and all("sub" in m for m in tokens[i + 1].marks)
        and len(out) > first_cell
    ):
        out[-1] = out[-1]._replace(end=False)


def _apply_post_passes(
    out: list[Cell],
    ctx: CellContext,
    signed: list[int],
) -> list[Cell]:
    """Run all cell-stream post-passes after emission."""
    tokens, pieces, gold, r, cased = (
        ctx.tokens,
        ctx.pieces,
        ctx.gold,
        ctx.r,
        ctx.cased,
    )
    raised_exponent_pass(out, tokens, pieces, space_charged=ctx.space_charged)
    signed_starts(out, signed)
    quantity_protection(out, tokens, r)
    if ctx.currency_join:
        transparent(out, tokens, lambda o, t, _: currency_break_number(o, t))
    if ctx.sign_join and r >= RANK[CASED]:
        transparent(out, tokens, lambda o, t, _: sign_break_number(o, t))
    raised_mark_touch(out, tokens, gold, space_charged=ctx.space_charged)
    dash_and_code_flags(out, tokens, gold, space_charged=ctx.space_charged)
    phrase_script_starts(out, tokens, gold, space_charged=ctx.space_charged)
    listed = {c.tok for c in out if c.kind == CellKind.LIST}
    digit_run_cells(out, tokens, gold, spaced_separators=ctx.spaced_separators)
    out = rejoin_combining_marks(out, tokens, cased, space_charged=ctx.space_charged)
    out = fullwidth_blanks(out, tokens, cased, space_charged=ctx.space_charged)
    gold_word_bundles(out, tokens, gold, cased)
    out = affiliation_marks_free(out, tokens, gold, cased, space_charged=ctx.space_charged)
    if ctx.space_charged:
        mark_runs(out, tokens)
    word_glyph_digits(out, tokens, True)
    unit_exponent_letters(out)
    rebuilt: set[int] = set()
    out[:] = raised_numbers(out, tokens, gold, rebuilt=rebuilt)
    raised_digits(out, tokens)
    if rebuilt:
        transparent(out, tokens, lambda o, t, only: fix_digit_gaps(o, only, tokens=t), rebuilt)
    raised_run_tails(out, tokens)
    return _apply_final_edge_passes(out, ctx, listed)


def _mark_grouped_spaces(out: list[Cell], tokens: list[Token]) -> list[Cell]:
    """Mark non-ASCII digit-group spaces with `glue=True`."""
    seen: dict[int, int] = {}
    marked = []
    for c in out:
        ordinal = seen.get(c.tok, 0)
        seen[c.tok] = ordinal + 1
        t = tokens[c.tok] if c.tok < len(tokens) else None
        if c.kind == "n" and c.sym == " " and t is not None:
            grouped = (t.cls == SPACE and t.text != " ") or (
                t.cls == QTY
                and ordinal < len(t.text)
                and t.text[ordinal] not in DECIMAL_POINTS
                and t.text[ordinal] not in (" ", ",")
                and not ucd.isalnum(t.text[ordinal])
            )
            if grouped:
                c = c._replace(glue=True)
        marked.append(c)
    return marked


def _apply_final_edge_passes(
    out: list[Cell],
    ctx: CellContext,
    listed: set[int] | None = None,
) -> list[Cell]:
    """Apply bullet, optional-site, gold-group-space and bonding passes."""
    tokens, pieces, gold, r, cased = ctx.tokens, ctx.pieces, ctx.gold, ctx.r, ctx.cased
    for x, c in enumerate(out):
        if c.kind != "c":
            continue
        if c.sym == PLUS_MINUS_SIGN:
            i = c.tok
            bef, aft = i - 1, i + 1
            while bef >= 0 and tokens[bef].cls in (SPACE, BREAK):
                bef -= 1
            while aft < len(tokens) and tokens[aft].cls in (SPACE, BREAK):
                aft += 1
            if bef >= 0 and aft < len(tokens) and tokens[bef].cls == WORD and tokens[aft].cls == QTY:
                out[x] = c._replace(glue=True)
        elif c.sym == "/" and not c.glue and _between_numbers(out, x):
            out[x] = c._replace(glue=True)
    # laws.md (D12), reader.md: output BULLET cells free/optional; gold bullets compared.
    if not gold and any(t.cls == BULLET for t in tokens):
        out = [
            c._replace(free=True, optional=c.kind == "s", marker=True) if tokens[c.tok].cls == BULLET else c
            for c in out
        ]
        for x in range(1, len(out)):
            here, before = tokens[out[x].tok], tokens[out[x - 1].tok]
            if out[x].free and here.cls == BULLET and before.cls == BULLET and out[x].tok == out[x - 1].tok:
                out[x] = out[x]._replace(tail=True, start=False)
        for x in range(1, len(out)):
            if out[x].kind == "s" and out[x].free and tokens[out[x - 1].tok].cls == BULLET:
                out[x] = out[x]._replace(tail=True)
    # reader.md, laws.md: output marks/struck sites optional; gold marks exact.
    if not gold:
        out = apply_optional_sites(
            out, tokens, marks_free=ctx.marks_free, struck_gone=ctx.struck_gone,
            space_charged=ctx.space_charged, cased=cased,
        )
    else:
        out = [
            c._replace(role=1)
            if c.kind == "m"
            and c.tok > 0
            and tokens[c.tok].cls == MARK
            and tokens[c.tok - 1].cls == SPACE
            and (c.tok + 1 == len(tokens) or tokens[c.tok + 1].cls in (SPACE, BREAK))
            and not c.role
            else c
            for c in out
        ]
    out = [
        c._replace(free=False) if c.kind == "s" and c.free and bar_blank(tokens, c.tok, True) else c
        for c in out
    ]
    out = _mark_grouped_spaces(out, tokens)
    out = _raised_run_word_edge(out, tokens)
    if r:
        out = digit_token_edges(out, tokens)
        out = [
            c._replace(point=r) if (c.kind in KIND_ALL_DIGIT or c.kind == CellKind.CHAR) else c
            for c in out
        ]
    if ctx.space_charged:
        sym_listed = {i for i, t in pieces if t.cls == SYM and tokens[i].cls == QTY}
        out = bonded_cells(out, tokens, (listed or set()) | sym_listed)
        out = _atomic_separators(out, tokens)
    return out


def _emit_signed_sup_after_word(
    out: list[Cell], tokens: list[Token], i: int, t: Token, r: int, group: int
) -> bool:
    """Emit cells for a signed raised exponent after a word (`x<sup>-1</sup>`, `x⁻¹`, `x^{-1}`)."""
    if not (
        t.cls == QTY
        and (r >= RANK[CASED] or t.text[:1] == SUP_MINUS)
        and i > 0
        and tokens[i - 1].cls == WORD
        and tokens[i - 1].end == t.start
        and SIGNED_DIGITS_RE.fullmatch(t.canon)
        and ("sup" in t.markup or t.text[:1] == SUP_MINUS)
    ):
        return False
    if t.text[:1] == SUP_MINUS and r < RANK[CASED]:
        out.extend(
            Cell(ch, CellKind.GLYPH, i, start=False, end=True, free=False, group=group, between=True)
            for ch in t.text
        )
    else:
        out.append(Cell(MINUS_SYM, CellKind.NUM, i, start=True, end=False, free=False, group=group))
        out.extend(
            Cell(ch, CellKind.NUM, i, start=False, end=False, free=False, group=group) for ch in t.canon[1:]
        )
        out[-1] = out[-1]._replace(end=True)
    return True


def _emit_image_cell(out: list[Cell], i: int, t: Token, group: int) -> None:
    out.append(
        Cell(
            EMPTY_SYM,
            CellKind.IMAGE,
            i,
            start=True,
            end=True,
            free=False,
            group=group,
            struck=bool(t.markup & STRIKE_MARKUP),
        )
    )


def _is_sup_qty_digits(pieces: list, x: int, t: Token) -> bool:
    return (
        "sup" in t.markup
        and t.cls == QTY
        and bool(t.canon)
        and all(ucd.isdecimal(ch) for ch in t.canon)
        and x > 0
        and pieces[x - 1][1].cls in (WORD, QTY)
        and pieces[x - 1][1].end == t.start
    )


def _emit_sup_qty_digits(out: list[Cell], i: int, t: Token, group: int) -> None:
    for k_d, d_ch in enumerate(t.canon):
        out.append(script_digit_cell(d_ch, i, k_d == len(t.canon) - 1, False, group))


def _emit_bullet_cell(
    out: list[Cell],
    tokens: list[Token],
    pieces: list,
    x: int,
    i: int,
    t: Token,
    group: int,
    r: int,
    gold: bool,
    cased: bool,
) -> None:
    if x == 0 or pieces[x - 1][0] != i:
        sym = tokens[i].canon.strip()
        if cased:
            sym = fold.fold_gap(sym, line_start=True, keep_forms=True)
        if r >= RANK[WORDS]:
            sym = fold.fold_case(sym)
        # laws.md (D12), reader.md: gold bullet `j` cell costs 1 to delete, output costs 0.
        out.append(Cell(sym, CellKind.BULLET, i, True, True, False, group, point=r, role=1 if gold else 0))
        if gold and t.parts and t.parts[-1][0] == SPACE:
            # (an output bullet's blank is its own: no blank of the claim's content meets it)
            out.append(
                Cell(
                    SPACE_SYM,
                    CellKind.SPACE,
                    i,
                    start=False,
                    end=False,
                    free=cased,
                    group=group,
                    optional=cased,
                )
            )


def _emit_piece(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    t: Token,
    group: int,
    inside: list[bool] | None,
    flags: PieceFlags,
    signed: list[int],
) -> None:
    """Emit cells for one non-image, non-script-digit piece."""
    tokens, r, gold, cased = ctx.tokens, ctx.r, ctx.gold, ctx.cased
    if tokens[i].cls == BULLET and t.cls != SPACE:
        _emit_bullet_cell(out, tokens, ctx.pieces, x, i, t, group, r, gold, cased)
    elif t.group_only:
        return
    elif mark_cells(out, ctx, x, i, t, group, flags):
        return
    elif blank_cells(out, ctx, x, i, t, group, None):
        return
    elif break_cells(out, ctx, i, t, group):
        return
    elif _emit_signed_sup_after_word(out, tokens, i, t, r, group):
        return
    elif t.cls == QTY:
        _emit_qty_token(out, ctx, i, t, group, inside)
    elif t.cls == SYM and (i, t.start) in flags.lrun_at:
        _emit_leader_run(out, ctx.pieces, x, i, t, group, gold, cased)
    else:
        symbol_cells(out, ctx, x, i, t, inside, group, signed)


def cells(
    tokens: list[Token],
    point: str,
    *,
    gold: bool,
    marks_free: bool = True,
    currency_join: bool = False,
    sign_join: bool = False,
    struck_gone: bool = False,
    spaced_separators: bool = False,
    cell_windows: bool = True,
    space_charged: bool = True,
    space_charged_words: bool = True,
    free_marks: bool = False,
    split_brackets: bool = True,
) -> list[Cell]:
    """The cells of `tokens` read at `point`, as the gold (`gold`) or as the output. A number written `a,b` in
    a closed bracket reads as the list `a`, `,`, `b` (`split_brackets`); with `split_brackets` off it reads as
    the number, as outside a bracket: the other reading of the page, which the cell stream keeps as a fork."""
    if point not in RANK:
        raise ValueError(f"unknown point {point!r}; known: {POINTS}")
    r = RANK[point]
    out: list[Cell] = []
    after_image = False
    group, seen = 0, None
    tokens, pieces, inside, flags = _prepare_pieces(
        tokens, split_brackets, space_charged=space_charged
    )
    ctx = CellContext(
        tokens, pieces, gold, r,
        marks_free=marks_free, currency_join=currency_join, sign_join=sign_join,
        struck_gone=struck_gone, spaced_separators=spaced_separators, cell_windows=cell_windows,
        space_charged=space_charged, space_charged_words=space_charged_words, free_marks=free_marks,
        match_open=matching_open_parens(tokens), comb_case=precompute_comb_case(tokens), piece_flags=flags,
    )
    signed: list[int] = []  # cells that follow a formula's sign: a window does not start at them
    for x, (i, t) in enumerate(pieces):
        # (a marker opens its paragraph's group, as its words do)
        if t.cls in CONTENT or tokens[i].cls == BULLET:
            is_image = t.cls == IMAGE and not (t.markup & STRIKE_MARKUP)
            if after_image or is_image:
                group += 1
            after_image = is_image
        if t.cls == IMAGE:
            _emit_image_cell(out, i, t, group)
            continue
        # (a marker belongs to the group of its cell, as the text after it does)
        if (t.cls in CONTENT or tokens[i].cls == BULLET) and ctx.cell_windows:
            tok_cell = tokens[i].cell
            if seen is not None and tok_cell != seen[0] and not seams(seen[0], tok_cell, seen[1]):
                group += 1
            seen = (tok_cell, tokens[i].colspan or 1)
        if _is_sup_qty_digits(pieces, x, t):
            _emit_sup_qty_digits(out, i, t, group)
        elif (
            "sub" in t.markup
            and (t.cls in (MARK, QTY) or (t.cls == WORD and all(ucd.isdigit(ch) for ch in t.canon)))
            and any(ucd.isdigit(ch) for ch in t.canon)
        ):
            _emit_sub_digits(out, pieces, x, i, t, group, flags)
        elif t.cls == SPACE and not (
            tokens[i].cls == BULLET or t.group_only or mark_cells(out, ctx, x, i, t, group, flags)
        ):
            blank_cells(out, ctx, x, i, t, group, seen)
        else:
            _emit_piece(out, ctx, x, i, t, group, inside, flags, signed)
    return _apply_post_passes(out, ctx, signed)


def _lead(c: Cell) -> str:
    """The first character of what a cell is, under the form its key keeps at the point."""
    return script_form_base(c.sym)[:1]


def _raised_run_word_edge(out: list[Cell], tokens: list[Token]) -> list[Cell]:
    """A raised run is a letter at a word edge: a signed exponent (`m<sup>-1</sup>`) directly followed by
    letters (`s`) is not the end of its operand, nor the letters the start of a word of their own."""
    for x in range(len(out) - 1):
        a, b = out[x], out[x + 1]
        if (
            a.tok != b.tok
            and a.kind == "d"
            and a.up
            and a.end
            and b.kind == "c"
            and b.start
            and tokens[a.tok].cls == QTY
            and tokens[b.tok].cls == WORD
            and tokens[a.tok].end == tokens[b.tok].start
        ):
            out[x], out[x + 1] = a._replace(end=False), b._replace(start=False)
    return out


def bonded_cells(out: list[Cell], tokens: list[Token], listed: set[int] | None = None) -> list[Cell]:
    """A token is a number or code with its glued run of letters, one atom: a cell glued to the cell
    before it is bonded to it (a letter to a letter; a number and a run of up to three letters beside it). A
    spaced run is an ordinary word. The comma read out of a quantity inside a bracket
    (`(1.5,2)` as a list; its token is in `listed`) is a cell of its own, bonded to nothing."""
    listed = listed or set()
    trailing = False  # the cell before is a letter of a run glued after a digit
    has_digit: dict[int, bool] = {}
    raised_in: dict[int, bool] = {}
    for x in range(1, len(out)):
        c, p = out[x], out[x - 1]
        if (
            c.tok != p.tok
            and c.tok < len(tokens)
            and c.kind == "c"
            and p.kind in KIND_NUM_OR_SPACE
            and c.start
        ):
            # the unit run glued after a fraction glyph (`nM` of `1½nM`): its seam with the number is the
            # one-edit blank, as in `5nM`
            if p.tok == c.tok - 1 and tokens[p.tok].cls == QTY and unit_run_after(tokens, p.tok):
                out[x] = c._replace(bond="wq")
        if c.tok != p.tok or c.tok >= len(tokens) or c.kind == "s":
            trailing = False
            continue
        t = tokens[c.tok]
        if (
            t.cls == QTY
            and c.kind == "n"
            and p.kind == "n"
            and not (c.tok in listed and "," in (c.sym, p.sym))
        ):
            # the digits of one quantity: no edit puts a cell between them (none makes or splits a quantity)
            out[x] = c._replace(bond="q")
            trailing = False
            continue
        if c.tok not in has_digit:
            has_digit[c.tok] = any(ucd.isdigit(ch) for ch in t.canon)
            raised_in[c.tok] = _raised_in(t.text)
        if t.cls != WORD or t.math or not has_digit[c.tok] or raised_in[c.tok]:
            trailing = False
            continue
        # Every letter run glued to a number, on either side and of any length, is part of the token.
        numbered = ucd.isdigit(t.canon[:1])
        if ucd.isalpha(_lead(c)) and trailing and ucd.isalpha(_lead(p)):
            out[x] = c._replace(bond="q" if numbered else True, glue=True)
        elif ucd.isalpha(_lead(c)) and ucd.isdigit(_lead(p)):
            # a number's own letters (`7a`, `5meters`): no edit inside; a code's (`A12`) takes a hyphen
            out[x] = c._replace(bond=_seam(tokens, c.tok, "wq" if ucd.isdigit(t.canon[:1]) else "w"))
        elif ucd.isdigit(_lead(c)) and ucd.isalpha(_lead(p)):
            out[x] = c._replace(bond=_seam(tokens, c.tok, "w"))
            for y in range(x - 1, -1, -1):
                if out[y].tok != c.tok or not ucd.isalpha(_lead(out[y])):
                    break
                out[y] = out[y]._replace(lead=True)
        trailing = ucd.isalpha(_lead(c)) and (trailing or ucd.isdigit(_lead(p)))
    return out


def _seam(tokens: list[Token], i: int, seam: str) -> bool | str:
    """The bond of the cell at the seam of a number and the run of one to three letters glued to it: a blank
    across the seam is one edit (a spaced run is an ordinary word, the blank between it and the number
    an ordinary blank) when the token is the number and one run at its end (`5kg`, `kg5`, `12USD`, `\u00bdW`).
    A code with letters inside its digits (`AB4F8`, `0x1F`) and the unit that follows a number (`5 kg2`,
    its exponent) keep the seam closed: no blank enters, none leaves."""
    text = tokens[i].canon
    runs = LETTER_RUN_RE.findall(text)
    at_end = bool(runs) and (text.startswith(runs[0]) or text.endswith(runs[0]))
    before = tokens[i - 1] if i else None
    spaced = (
        i >= PAIR_SPAN and before is not None and before.cls == SPACE and tokens[i - PAIR_SPAN].cls == QTY
    )
    after_number = spaced or (before is not None and before.cls == QTY and before.end == tokens[i].start)
    unit_exponent = after_number and not (ucd.isdigit(text[:1]) or ucd.isnumeric(text[:1]))
    # (a run before another number, `100USD .5`, may be that number's currency code: a role change)
    code_of_next = seam == "wq" and number_follows(tokens, i + 1)
    if len(runs) == 1 and at_end and not unit_exponent and not code_of_next:
        return seam
    return "q" if seam == "wq" else True


def _atomic_separators(out: list[Cell], tokens: list[Token]) -> list[Cell]:
    """A gold `.` or `-` glued between two figures or a figure and a letter (`7-7`, `7.a`, `a.7`) is part of
    the token, as its digits are: no edit deletes it, as none puts one (none makes or splits a quantity); a
    substitution of it stays one edit. A hyphen after a letter (`a-7`) is a cell of its own, as a code's
    hyphen is."""
    for x in range(1, len(out) - 1):
        c, p, n = out[x], out[x - 1], out[x + 1]
        if (
            c.kind == "c"
            and c.tok < len(tokens)
            and tokens[c.tok].cls == SYM
            and tokens[c.tok].canon in (ASCII_PERIOD, ASCII_HYPHEN)
            and p.tok == c.tok - 1
            and n.tok == c.tok + 1
            and (ucd.isdigit(p.sym[:1]) or ucd.isdigit(n.sym[:1]))
            and (ucd.isdigit(p.sym[:1]) or ucd.isalpha(p.sym[:1]))
            and (ucd.isdigit(n.sym[:1]) or ucd.isalpha(n.sym[:1]))
            and not (tokens[c.tok].canon == ASCII_HYPHEN and ucd.isalpha(p.sym[:1]))
        ):
            out[x] = c._replace(role=INF)  # no edit deletes it (a substitution still costs one)
    return out


def _raised_in(text: str) -> bool:
    """Whether the text holds a raised or lowered digit glyph."""
    return any(script_digit_plain(ch) is not None for ch in text)


def _lowered_piece(t: Token) -> bool:
    """Whether the token is a lowered digit run: `<sub>` markup, subscript glyphs or a lowered TeX script."""
    return is_script_run(t, script="sub")


def _raised_piece(t: Token) -> bool:
    """Whether the token is written raised or lowered: a Mark, a `<sup>`/`<sub>` piece, or digit glyphs."""
    return is_script_run(t, allow_signs=True, mark_always=True) or (
        t.cls == QTY
        and (bool(t.markup & {"sup", "sub"}) or (bool(t.marks) and all(m & {"sup", "sub"} for m in t.marks)))
        and bool(t.canon)
        and all(ucd.isdecimal(ch) for ch in t.canon)
    )


def _glued_exponent_edges(out: list[Cell], tokens: list[Token], by_tok: dict[int, array]) -> None:
    """Close edges on raised/lowered digit words glued to word digits (`a7<sup>7</sup>`) and tokens after
    quantity exponents (`7⁷7`)."""
    for k, t in enumerate(tokens[1:], 1):
        prev = tokens[k - 1]
        if (
            t.cls == WORD
            and t.markup & {"sup", "sub"}
            and ucd.isdecimal(t.canon)
            and prev.cls == WORD
            and ucd.isdigit(prev.canon[-1:])
            and prev.end == t.start
            and k in by_tok
            and (k - 1) in by_tok
        ):
            last, first = by_tok[k - 1][-1], by_tok[k][0]
            out[last] = out[last]._replace(end=False, glue=True, touch=True)
            out[first] = out[first]._replace(start=False, glue=True, touch=True)
    for k, t in enumerate(tokens[1:], 1):
        prev = tokens[k - 1]
        if (
            prev.end == t.start
            and prev.math != t.math
            and prev.cls in (WORD, QTY)
            and t.cls in (WORD, QTY)
            and k in by_tok
            and (k - 1) in by_tok
            and not (
                t.cls == WORD
                and bool(prev.canon)
                and all(ucd.isdecimal(ch) for ch in prev.canon)
                and k >= PAIR_SPAN
                and tokens[k - PAIR_SPAN].cls == SYM
                and tokens[k - PAIR_SPAN].canon in DECIMAL_POINTS
                and tokens[k - PAIR_SPAN].end == prev.start
                and not (
                    k >= TRIPLE_SPAN
                    and tokens[k - TRIPLE_SPAN].cls == QTY
                    and tokens[k - TRIPLE_SPAN].end == tokens[k - PAIR_SPAN].start
                )
            )
            and not (
                bool(t.markup & {"sup", "sub"})
                and not (
                    k + 1 < len(tokens)
                    and tokens[k + 1].start == t.end
                    and tokens[k + 1].cls in (WORD, QTY)
                )
            )
        ):
            last, first = by_tok[k - 1][-1], by_tok[k][0]
            out[last] = out[last]._replace(end=False, glue=True, touch=True)
            out[first] = out[first]._replace(start=False, glue=True, touch=True)
    for k, t in enumerate(tokens[:-1]):
        nxt = tokens[k + 1]
        if (
            t.cls == QTY
            and k in by_tok
            and "^" in t.canon
            and nxt.cls in (WORD, QTY)
            and nxt.start == t.end
            and ucd.isalnum(nxt.canon[:1])
            and (k + 1) in by_tok
        ):
            last, first = by_tok[k][-1], by_tok[k + 1][0]
            out[last] = out[last]._replace(end=False, glue=True, touch=True)
            out[first] = out[first]._replace(start=False, glue=True, touch=True)


def _build_by_tok(out: list[Cell]) -> dict[int, array]:
    by_tok: dict[int, array] = {}
    for x, c in enumerate(out):
        run = by_tok.get(c.tok)
        if run is None:
            run = by_tok[c.tok] = array("q")
        run.append(x)
    return by_tok


def _bridge_decimal_point(
    out: list[Cell],
    tokens: list[Token],
    by_tok: dict[int, array],
    i: int,
    j: int,
    prev: Token | None,
    nxt: Token | None,
    after_stop: bool,
) -> bool:
    """Bridge a decimal point across a raised digit run before a glued Qty/Word (`7.$^7$7`, `.$^7$a`)."""
    has_int_before = (
        after_stop
        and i >= PAIR_SPAN
        and tokens[i - PAIR_SPAN].cls == QTY
        and tokens[i - PAIR_SPAN].end == prev.start
        and bool(tokens[i - PAIR_SPAN].canon)
        and all(ucd.isdecimal(ch) for ch in tokens[i - PAIR_SPAN].canon)
        and (i - PAIR_SPAN) in by_tok
    )
    if not (
        after_stop
        and all(ucd.isdecimal(ch) for k in range(i, j + 1) for ch in tokens[k].canon)
        and nxt is not None
        and nxt.cls in (QTY, WORD)
        and nxt.start == tokens[j].end
        and bool(nxt.canon)
        and (
            all(ucd.isdecimal(ch) for ch in nxt.canon)
            if nxt.cls == QTY
            else ucd.isalpha(nxt.canon[:1])
        )
        and (i - 1) in by_tok
        and (j + 1) in by_tok
    ):
        return False
    if has_int_before:
        out[by_tok[i - PAIR_SPAN][-1]] = out[by_tok[i - PAIR_SPAN][-1]]._replace(end=False)
    for sx in by_tok[i - 1]:
        out[sx] = cell_as(out[sx], CellKind.NUM, start=not has_int_before, end=False)
    out[by_tok[j + 1][0]] = out[by_tok[j + 1][0]]._replace(
        start=not (has_int_before or nxt.cls == QTY)
    )
    return True


def digit_token_edges(out: list[Cell], tokens: list[Token]) -> list[Cell]:
    """A number's start and end belong to its run of tokens: the glued Mark or raised glyph tokens of one
    form (`<sub>3.14</sub>` reads as `₃ . ₁ ₄`) are one run, whose first digit cell is a start and last digit
    cell an end (raised, lowered or plain, gold or page: the same for the same tokens), and a cell of a digit
    run that is the word's is `owned` when the run is glued after a word."""
    by_tok = _build_by_tok(out)
    i = 0
    while i < len(tokens):
        if not _raised_piece(tokens[i]) or i not in by_tok:
            i += 1
            continue
        j = i
        while (
            j + 1 < len(tokens)
            and _raised_piece(tokens[j + 1])
            and tokens[j + 1].start == tokens[j].end
            and tokens[j + 1].markup == tokens[i].markup
            and j + 1 in by_tok
        ):
            j += 1
        digits = [x for k in range(i, j + 1) for x in by_tok.get(k, ()) if out[x].kind in KIND_ALL_DIGIT]
        if digits and all(
            out[x].kind in KIND_ALL_DIGIT_CHAR_SPACE for k in range(i, j + 1) for x in by_tok.get(k, ())
        ):
            prev = tokens[i - 1] if i else None
            # (a run opened by its own bracket stands on the bracket, not on the word: `x<sup>(10)</sup>`)
            glued = (
                prev is not None
                and prev.cls == WORD
                and prev.end == tokens[i].start
                and not (tokens[i].cls == SYM and tokens[i].canon in ASCII_OPENERS)
            )
            nxt = tokens[j + 1] if j + 1 < len(tokens) else None
            runs_on = (
                nxt is not None
                and nxt.cls == WORD
                and nxt.start == tokens[j].end
                and not ucd.isdigit(nxt.canon[:1])  # a digit of another numeral system starts a token
                # (a Han or kana character is a word edge: its text writes no blank beside a formula)
                and script_class(nxt.canon[:1]) != CHARACTER
            )  # a letter glued after
            # A run glued before a letter or digit is inside that token, not a mark at a word's end.
            inside = (
                nxt is not None
                and nxt.cls in (WORD, QTY)
                and nxt.start == tokens[j].end
                and (ucd.isalnum(nxt.canon[:1]) or (nxt.cls == QTY and nxt.canon[:1] in LEAD_DOTS))
                and not nxt.script
                and script_class(nxt.canon[:1]) != CHARACTER
                and digit_run(tokens[i : j + 1])
            )
            if inside:
                runs_on = True
                for x in digits:
                    # no edit inserts or deletes a digit of the token
                    out[x] = out[x]._replace(glue=True, free=False, optional=False)
                if (first := by_tok.get(j + 1)) and out[first[0]].kind in KIND_TEXT_DIGIT_QTY:
                    out[first[0]] = out[first[0]]._replace(start=False, glue=True, touch=True)
                prior = tokens[i - 1] if i else None
                if (
                    prior is not None
                    and prior.cls in (WORD, QTY)
                    and prior.end == tokens[i].start
                    and (i - 1) in by_tok
                ):
                    last = by_tok[i - 1][-1]
                    if out[last].kind in KIND_TEXT_OR_DIGIT:
                        out[last] = out[last]._replace(end=False, glue=True, touch=True)
            # A lowered run glued after a number is an index of that quantity: the number does not end
            # before it, as before a raised run it does not (that one is part of the quantity's token).
            on_number = (
                prev is not None
                and prev.end == tokens[i].start
                and (i - 1) in by_tok
                and (
                    (
                        prev.cls == QTY
                        and (_lowered_piece(tokens[i]) or (tokens[i].cls == QTY and _raised_piece(tokens[i])))
                    )
                    # a word that ends in a digit (`a7`): the run after it is that digit's exponent or index
                    or (prev.cls == WORD and ucd.isdigit(prev.canon[-1:]) and digit_run(tokens[i : j + 1]))
                )
            )
            if on_number:
                last = by_tok[i - 1][-1]
                out[last] = out[last]._replace(end=False)
                if prev.cls == WORD:
                    for x in digits:  # an exponent of the digit: no free insertion or deletion of it
                        out[x] = out[x]._replace(free=False, optional=False, glue=True)
            # (a run glued after a stop is the stop's footnote mark: no window of a number opens at it)
            after_stop = (
                prev is not None
                and prev.cls == SYM
                and prev.canon in DECIMAL_POINTS
                and prev.end == tokens[i].start
            )
            decimal_bridge = _bridge_decimal_point(out, tokens, by_tok, i, j, prev, nxt, after_stop)
            for x in digits:
                out[x] = out[x]._replace(
                    owned=glued and not decimal_bridge,
                    start=x == digits[0] and not glued and not on_number and not after_stop,
                    end=x == digits[-1] and not runs_on and not decimal_bridge,
                )
        i = j + 1
    _glued_exponent_edges(out, tokens, by_tok)
    return out


def _between_numbers(out: list[Cell], x: int) -> bool:
    """Whether the cell `x` has a number cell on each side, past the free blanks the fraction box writes."""
    lo, hi = x - 1, x + 1
    while lo >= 0 and out[lo].kind == "s" and out[lo].free:
        lo -= 1
    while hi < len(out) and out[hi].kind == "s" and out[hi].free:
        hi += 1
    return lo >= 0 and hi < len(out) and out[lo].kind == "n" and out[hi].kind == "n"
