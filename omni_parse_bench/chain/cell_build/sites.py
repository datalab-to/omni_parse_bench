"""Per-site optionality for the cell stream: 2-way site forks (combs, ambiguous `±`) and 1-way optional
sites (struck runs and droppable footnote marks)."""

from omni_parse_bench.reading.classes import FOOTNOTE_MARKS, MINUS_SIGNS, PLUS_MINUS_SIGN, STRIKE_MARKUP

from types import SimpleNamespace

from ...reading.reader import BREAK, MARK, QTY, SPACE, SYM, WORD, Token
from ...reading.classes import is_decimal_digit
from ..core import PAIR_SPAN, comb_tag
from .cell import Cell, CellKind, Cells, KIND_TEXT_OR_DIGIT, PieceFlags, cell_as
from .roles import digit_mark_seam
from omni_parse_bench.reading import ucd


def _ambiguous_pm_toks(tokens: list[Token]) -> set[int]:
    """Token indices of `±N` quantities immediately after a word (`x±5`)."""
    pm_toks: set[int] = set()
    for ti, t in enumerate(tokens):
        if t.cls == QTY and t.text.startswith(PLUS_MINUS_SIGN) and ucd.isdigit(t.text[1:2]) and ti:
            j = ti - 1
            if tokens[j].cls == SPACE:
                j -= 1
            if j >= 0 and tokens[j].cls == WORD:
                pm_toks.add(ti)
    return pm_toks


def _emit_pm_fork(rebuilt: list[Cell], c0: Cell) -> tuple[int, int, int]:
    """Append a 2-way fork for `±N` (signed quantity vs `±` operator + quantity)."""
    s0 = len(rebuilt)
    rebuilt.append(c0)
    mid = len(rebuilt)
    rebuilt.append(cell_as(c0, CellKind.DIGIT, sym=PLUS_MINUS_SIGN, end=True))
    rest = c0.sym[1:]
    for idx_r, ch in enumerate(rest):
        rebuilt.append(
            cell_as(c0, CellKind.NUM, sym=ch, start=False, end=c0.end if idx_r == len(rest) - 1 else False)
        )
    return s0, mid, len(rebuilt)


def apply_site_forks(
    out: list[Cell],
    tokens: list[Token],
    other: list[Cell] | None = None,
    units: list[set[int]] | None = None,
) -> list[Cell]:
    """Represent each 2-way optional site as one fork `(s0, mid, end)`:
    - A number list in a closed bracket (`(47,5)`, `(7, 8)`), one fork per `units` entry (the tokens of the
      list): `[s0..mid)` the cells as the bracket reads them (the list) and `[mid..end)` the same tokens as
      `other` reads them (the number, as outside a bracket); the page's two readings, whatever the claim.
    - Space-separated comb site (`comb:N` tagged by `combs.comb_spans`): `[s0..mid)` joined (with interior
      start/end edges closed so `'21'` never matches `'2 1 2'`) and `[mid..end)` spaced.
    - Ambiguous `±` after a word (`x±5`): `[s0..mid)` signed quantity `±5` and `[mid..end)` operator `±` +
      quantity `5`."""
    has_comb = any(t.comb_site is not None or comb_tag(t) is not None for t in tokens)
    pm_toks = _ambiguous_pm_toks(tokens)
    unit_of = {t: u for u in units or () for t in u}
    # (a claim's numbered marker, `6.`, is its marker or the characters it writes: the page may write them as
    # text, D12; `role` is set on the claim's markers only)
    markers = {
        x for x, c in enumerate(out) if c.kind == "j" and c.role and any(ucd.isalnum(ch) for ch in c.sym)
    }
    if not has_comb and not pm_toks and not unit_of and not markers:
        return out

    other_by_tok: dict[int, list[Cell]] = {}
    if unit_of and other is not None:
        for c in other:
            if c.tok in unit_of:
                lst = other_by_tok.get(c.tok)
                if lst is None:
                    other_by_tok[c.tok] = [c]
                else:
                    lst.append(c)

    rebuilt: list[Cell] = []
    forks: list[tuple[int, int, int]] = []
    i, n = 0, len(out)
    while i < n:
        tok_i = out[i].tok
        if tok_i in unit_of and other is not None:
            unit = unit_of[tok_i]
            j = i
            while j < n and out[j].tok in unit:
                j += 1
            alt = [c for t_id in sorted(unit) for c in other_by_tok.get(t_id, ())]
            if alt and alt != out[i:j]:
                s0 = len(rebuilt)
                rebuilt.extend(out[i:j])
                mid = len(rebuilt)
                rebuilt.extend(alt)
                forks.append((s0, mid, len(rebuilt)))
            else:
                rebuilt.extend(out[i:j])
            i = j
            continue
        if i in markers:
            s0 = len(rebuilt)
            rebuilt.append(out[i])
            mid = len(rebuilt)
            rebuilt.extend(
                Cell(
                    ch,
                    CellKind.NUM if ucd.isdecimal(ch) else CellKind.CHAR,
                    tok_i,
                    True,
                    True,
                    False,
                    out[i].group,
                )
                for ch in out[i].sym
            )
            forks.append((s0, mid, len(rebuilt)))
            i += 1
            continue
        if (
            tok_i in pm_toks
            and out[i].kind == "q"
            and out[i].sym.startswith(PLUS_MINUS_SIGN)
            and len(out[i].sym) > 1
            and all(is_decimal_digit(ch) for ch in out[i].sym[1:])
        ):
            forks.append(_emit_pm_fork(rebuilt, out[i]))
            i += 1
            continue
        tag = comb_tag(tokens[tok_i]) if has_comb else None
        if tag is None:
            rebuilt.append(out[i])
            i += 1
            continue
        j = i + 1
        while j < n and comb_tag(tokens[out[j].tok]) == tag:
            j += 1
        spaced = out[i:j]
        joined_raw = [c for c in spaced if tokens[c.tok].cls != SPACE]
        if len(joined_raw) < PAIR_SPAN or len(joined_raw) == len(spaced):
            rebuilt.extend(spaced)
            i = j
            continue
        joined = [
            c._replace(
                start=spaced[0].start if idx == 0 else False,
                end=spaced[-1].end if idx == len(joined_raw) - 1 else False,
            )
            for idx, c in enumerate(joined_raw)
        ]
        s0 = len(rebuilt)
        rebuilt.extend(joined)
        mid = len(rebuilt)
        rebuilt.extend(spaced)
        end = len(rebuilt)
        forks.append((s0, mid, end))
        i = j
    return Cells(rebuilt, tuple(forks)) if forks else out


def site_readings(out: list[Cell], tokens: list[Token]) -> list[list[Cell]]:
    """The whole readings of the cells `out` of `tokens` that its 2-way sites make: every site as written (the
    comb spaced), then every site joined. One reading where there is no site."""
    forked = apply_site_forks(out, tokens)
    forks = forked.forks if isinstance(forked, Cells) else ()
    if not forks:
        return [out]
    first = {i for s0, mid, _ in forks for i in range(s0, mid)}
    last = {i for _, mid, end in forks for i in range(mid, end)}
    return [[c for i, c in enumerate(forked) if i not in drop] for drop in (first, last)]


def _glued_across(out: list[Cell], tokens: list[Token], opt_cells: set[int]) -> set[int]:
    """The cells of a word on each side of an optional run that touches letters or digits on both sides
    (`a<s>b</s>a`): the word reads with and without the run, so no word edge stands at the run, and the cells
    keep the edge flags of the whole word (a claim `a` is found in neither `aa` nor `aba`)."""
    glued: set[int] = set()
    n = len(out)
    x = 0
    while x < n:
        if x in opt_cells and x > 0 and (x - 1) not in opt_cells:
            y = x
            while y + 1 < n and (y + 1) in opt_cells:
                y += 1
            if y + 1 < n:
                before, after = out[x - 1], out[y + 1]
                if (
                    before.kind in KIND_TEXT_OR_DIGIT
                    and after.kind in KIND_TEXT_OR_DIGIT
                    and ucd.isalnum(before.sym[:1])
                    and ucd.isalnum(after.sym[:1])
                    and (before.tok == out[x].tok or tokens[before.tok].end == tokens[out[x].tok].start)
                    and (after.tok == out[y].tok or tokens[out[y].tok].end == tokens[after.tok].start)
                ):
                    glued.update((x - 1, y + 1))
            x = y + 1
        else:
            x += 1
    return glued


def _leader_cells(out: list[Cell], tokens: list[Token]) -> set[int]:
    """The cells that are a leader run (four of one symbol): an optional site, as a struck run is."""
    from ...reading import leaders

    return {
        x
        for x, c in enumerate(out)
        if c.kind == "c"
        and len(c.sym) == leaders.MIN_WEIGHT
        and len(set(c.sym)) == 1
        and c.sym[0] in leaders.WEIGHTS
        and tokens[c.tok].cls == SYM
        and tokens[c.tok].text[:1] == c.sym[0]
    }


def _mark_alone_beside(tokens: list[Token], i: int, marks: set[int]) -> bool:
    """Whether the blank at `i` is the only blank beside a mark that is glued to a word on its other side
    (`x² y`): that blank is no free typography, it costs one (no blank beside a raised run is free)."""
    if i - 1 in marks:
        return (
            i >= PAIR_SPAN
            and tokens[i - PAIR_SPAN].cls != SPACE
            and tokens[i - PAIR_SPAN].end == tokens[i - 1].start
        )
    if i + 1 in marks:
        return (
            i + PAIR_SPAN < len(tokens)
            and tokens[i + PAIR_SPAN].cls != SPACE
            and tokens[i + PAIR_SPAN].start == tokens[i + 1].end
        )
    return False


def _one_blank_with_the_site(out: list[Cell], tokens: list[Token], opt_cells: set[int]) -> None:
    """An optional site carries the one blank that sets it apart from its neighbour: where a blank stands on
    each side of the site, the one after it goes with it and the one before it stays, so the page without the
    site keeps one blank (`a ..... b` and `a <s>x</s> b` read `a b`, never `ab`)."""
    n = len(out)
    x = 0
    while x < n:
        if x in opt_cells and (x == 0 or (x - 1) not in opt_cells):
            y = x
            while y + 1 < n and (y + 1) in opt_cells:
                y += 1
            if (
                x > 0
                and y + 1 < n
                and out[x - 1].kind == "s"
                and out[y + 1].kind == "s"
                and tokens[out[x - 1].tok].cls == SPACE
                and tokens[out[y + 1].tok].cls == SPACE
                and out[x - 1].free
            ):
                out[x - 1] = out[x - 1]._replace(free=False)
            x = y + 1
        else:
            x += 1


def _droppable_mark_toks(out: list[Cell], tokens: list[Token], droppable_mark) -> set[int]:
    """Token indices of droppable footnote marks on output cells."""
    unit_exp_toks = {
        c.tok
        for c in out
        if c.kind == "u"
        or (c.kind == "n" and "sup" in tokens[c.tok].markup and tokens[c.tok].canon[:1] in MINUS_SIGNS)
    }
    mark_toks: set[int] = set()
    i, n_toks = 0, len(tokens)
    while i < n_toks:
        t = tokens[i]
        if i in unit_exp_toks:
            i += 1
            continue
        if t.opt_mark or "opt_mark" in t.markup:
            j = i
            while (
                j + 1 < n_toks
                and (tokens[j + 1].opt_mark or "opt_mark" in tokens[j + 1].markup)
                and (j + 1) not in unit_exp_toks
            ):
                j += 1
            site_tok = SimpleNamespace(
                cls=MARK,
                text=t.text,
                canon=t.canon,
                block=t.block,
                line=t.line,
                start=t.start,
                end=tokens[j].end,
                markup=t.markup,
                script=t.script,
                math=t.math,
                cell=t.cell,
                parts=t.parts,
                marks=t.marks,
                opt_mark=t.opt_mark,
                inline_mark=t.inline_mark,
            )
            if droppable_mark(tokens, i, frozenset(), token=site_tok, after_idx=j + 1):
                mark_toks.update(range(i, j + 1))
            i = j + 1
            continue
        if t.cls == MARK and droppable_mark(tokens, i, frozenset()):
            mark_toks.add(i)
        elif t.cls == SYM and t.text in FOOTNOTE_MARKS and i - 1 in mark_toks:
            mark_toks.add(i)
        i += 1
    return mark_toks


def apply_optional_sites(
    out: list[Cell],
    tokens: list[Token],
    *,
    marks_free: bool = True,
    struck_gone: bool = False,
    space_charged: bool = True,
    cased: bool,
) -> list[Cell]:
    """Mark per-site optional cells for struck text (`"s"` markup / per-char `"strike"`) and droppable
    footnote marks (`droppable_mark`) on output cells."""
    from ..readings import droppable_mark, struck_sites, struck_term_signs

    struck_toks = {
        i
        for i, t in enumerate(tokens)
        if bool(t.markup & STRIKE_MARKUP) or (bool(t.marks) and all(m & STRIKE_MARKUP for m in t.marks))
    }
    mark_toks = _droppable_mark_toks(out, tokens, droppable_mark) if marks_free else set()
    term_signs = struck_term_signs(tokens)
    opt_toks = struck_toks | mark_toks | term_signs
    leader_cells = _leader_cells(out, tokens)
    has_struck = any(c.struck for c in out if not c.block)
    if not (opt_toks or has_struck or leader_cells):
        return out
    bare_mark_toks = mark_toks - struck_toks
    opt_cells: set[int] = set()
    for x, c in enumerate(out):
        if c.block:
            continue
        if c.struck or c.tok in opt_toks:
            opt_cells.add(x)
    out = [
        c._replace(
            free=True,
            optional=x in opt_cells or c.kind == "s",
            struck=c.struck or (c.tok in struck_toks or c.tok in term_signs),
        )
        if not c.block
        and (
            x in opt_cells
            or (
                tokens[c.tok].cls in (SPACE, BREAK)
                and (c.tok - 1 in opt_toks or c.tok + 1 in opt_toks)
                and not digit_mark_seam(tokens, c.tok)
                and not _mark_alone_beside(tokens, c.tok, bare_mark_toks)
            )
        )
        else c
        for x, c in enumerate(out)
    ]
    # a struck run is skipped whole or read whole, never in part (law "Skippable cells never break a match"):
    # each cell after the first of a run is a `tail`, free to insert only with the run (`Cell.tail`)
    struck_cells = {x for x in opt_cells if out[x].struck}
    for x in sorted(struck_cells):
        if x - 1 in struck_cells and not out[x].tail:
            out[x] = out[x]._replace(tail=True)
    # A quantity inside a mark site is left out with the site whole (`[0036]` in `[00369]`).
    out = [
        c._replace(tail=True)
        if x in opt_cells and tokens[c.tok].cls == QTY and c.tok in bare_mark_toks
        else c
        for x, c in enumerate(out)
    ]
    _one_blank_with_the_site(out, tokens, leader_cells)
    glued = _glued_across(out, tokens, opt_cells)
    for x in range(len(out)):
        if x in opt_cells:
            continue
        if x > 0 and (x - 1) in opt_cells:
            out[x] = out[x]._replace(start=out[x].start if x in glued else True)
        if x + 1 < len(out) and (x + 1) in opt_cells:
            out[x] = out[x]._replace(end=out[x].end if x in glued else True)
    if cased and space_charged:
        out = [c._replace(optional=False) if c.optional and not c.free else c for c in out]
    if struck_gone and (struck_toks or has_struck or term_signs):
        # a reading that uses no struck run: its cells are not there (applied after opt_cells and word edges
        # so glued/edge flags stay aligned)
        out = _without_struck(out, struck_sites(tokens))
    return out


def _without_struck(out: list[Cell], whole: set[int]) -> list[Cell]:
    """`out` without the cells of struck text: those of the struck tokens and signs, and of the struck
    characters of a token struck in part."""
    return [c for c in out if c.block or (not c.struck and c.tok not in whole)]


def leader_runs(pieces, tokens=(), flags: PieceFlags | None = None):
    """A run of 4+ glued identical leader symbols (`....`, `----`, `····`, `。。。。`) is ONE indivisible
    `lrun` token: dot != dash != underscore, run length is free, and no single `.` can match inside it."""
    from ...reading import leaders

    out, k = [], 0
    while k < len(pieces):
        i, t = pieces[k]
        if (
            t.cls == SYM
            and len(t.canon) == leaders.MIN_WEIGHT
            and len(set(t.canon)) == 1
            and t.canon[0] in leaders.WEIGHTS
        ):
            if flags is not None:
                flags.lrun_at.add((i, t.start))
            out.append((i, t))
            k += 1
            continue
        if t.cls == SYM and len(t.canon) == 1 and t.canon in leaders.WEIGHTS:
            sym = t.canon
            j = k
            while (
                j < len(pieces)
                and pieces[j][1].cls == SYM
                and pieces[j][1].canon == sym
                and tokens[pieces[j][0]].cell == tokens[i].cell
                and (j == k or pieces[j][1].start == pieces[j - 1][1].end)
            ):
                j += 1
            if j - k >= leaders.MIN_WEIGHT:
                if flags is not None:
                    flags.lrun_at.add((i, t.start))
                out.append((i, t))
                k = j
                continue
        out.append(pieces[k])
        k += 1
    return out
