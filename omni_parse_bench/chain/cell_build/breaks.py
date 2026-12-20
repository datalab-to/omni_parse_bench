"""Line breaks, block breaks, line-end wraps, and table-row seams in the chain's cells."""

from omni_parse_bench.reading.classes import (
    ASCII_HYPHEN,
    COMPARISON_SIGNS,
    HYPHENS,
    NUMBER_RANGE_JOINERS,
    PLUS_MINUS_SIGN,
    READER_SCRIPT_TAGS,
    WRAP_HYPHENS,
    BREAK_OPERATOR_SET,
)

from ...reading.reader import (
    BREAK,
    BULLET,
    CONTENT,
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
    Token,
)
from .cell import Cell, CellContext, CellKind, NEWLINE_SYM, SPACE_SYM
from .units import is_spaced_unit_run
from ...reading.classes import is_base_letter, is_mark
from ..core import CASED, PAIR_SPAN, RANK, TRIPLE_SPAN
from omni_parse_bench.reading import ucd

_COMPARISONS = frozenset(COMPARISON_SIGNS)


def _emit_break(out: list[Cell], ctx: CellContext, i: int, group: int) -> None:
    """Emit a non-seam, non-wrap `BREAK` cell."""
    tokens, gold, cased = ctx.tokens, ctx.gold, ctx.cased
    edge = not (not gold and ctx.space_charged)
    seam = 0 < i and tokens[i].block != tokens[i - 1].block
    free = cased
    if not seam and not (i > 0 and tokens[i - 1].cls == SYM and tokens[i - 1].text in WRAP_HYPHENS):
        from .spacing import break_blank_free

        free = cased and break_blank_free(
            tokens,
            i,
            space_charged=ctx.space_charged,
            space_charged_words=ctx.space_charged_words,
            marks_free=ctx.marks_free,
        )
    if (
        cased
        and seam
        and i > 0
        and i + 1 < len(tokens)
        and tokens[i - 1].cls == QTY
        and "sup" not in tokens[i - 1].markup
        and ucd.isdigit(tokens[i - 1].canon[-1:])
        and tokens[i + 1].cls == WORD
        and is_spaced_unit_run(tokens[i + 1].text)
    ):
        # A block break never joins a number and its unit (docs/scoring/reader.md).
        out.append(
            Cell(NEWLINE_SYM, CellKind.NUM, i, start=edge, end=edge, free=False, group=group, block=seam)
        )
        return
    if not seam and ctx.space_charged_words and beside_operator(tokens, i):
        free = True
    nxt = i + 1
    while nxt < len(tokens) and tokens[nxt].cls == BULLET:
        nxt += 1
    # laws.md (D8): block seam between WORD/QTY is charged (`free=False`) on both sides
    if (
        free
        and seam
        and ctx.space_charged
        and nxt < len(tokens)
        and tokens[i - 1].cls in (WORD, QTY)
        and tokens[nxt].cls in (WORD, QTY)
    ):
        free = False
    out.append(Cell(SPACE_SYM, CellKind.BREAK, i, start=edge, end=edge, free=free, group=group, block=seam))


def break_cells(out: list[Cell], ctx: CellContext, i: int, t: Token, group: int) -> bool:
    """Emit cells for a break, table seam, or line-end wrap token; return True if emitted."""
    tokens, gold, cased = ctx.tokens, ctx.gold, ctx.cased
    text = ctx.r >= RANK[CASED]
    if t.cls == BREAK and (n_seams := _seam_break(tokens, i)):
        # laws.md (A2): output table-row seam beside punct is free; gold is exact.
        beside_punct = (
            ctx.space_charged
            and not gold
            and not (
                (tokens[i - 1].cls in (WORD, QTY) or tokens[i - 1].text[-1:] in HYPHENS)
                and tokens[i + 1].cls in (WORD, QTY)
            )
        )
        out.extend(
            Cell(
                SPACE_SYM,
                CellKind.SPACE,
                i,
                start=False,
                end=False,
                free=beside_punct,
                group=group,
                seam=True,
                optional=beside_punct,
            )
            for _ in range(n_seams)
        )
        return True
    if t.cls == BREAK and ctx.space_charged and _hyphen_seam(tokens, i):
        out.append(
            Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=False, group=group, seam=True)
        )
        return True
    if t.cls == BREAK and cased and _gold_line_wrap(tokens, i - 1):
        out.append(
            Cell(
                SPACE_SYM,
                CellKind.BREAK,
                i,
                start=False,
                end=False,
                free=True,
                group=group,
            )
        )
        return True
    if t.cls == SYM and cased and _gold_line_wrap(tokens, i):
        if ucd.isdecimal(tokens[i - 1].canon[-1:]):
            # Between digits the hyphen stays exact (a range); only the break is free.
            out.append(Cell(ASCII_HYPHEN, CellKind.CHAR, i, start=False, end=False, free=False, group=group))
        else:
            out.append(Cell(ASCII_HYPHEN, CellKind.WRAP, i, start=False, end=False, free=True, group=group))
        return True
    if t.cls == BREAK:
        _emit_break(out, ctx, i, group)
        return True
    if t.cls == WRAP and t.canon.endswith(" "):
        if text:
            out.append(Cell(ASCII_HYPHEN, CellKind.WRAP, i, start=False, end=False, free=True, group=group))
            out.append(Cell(SPACE_SYM, CellKind.BREAK, i, start=False, end=False, free=True, group=group))
        else:
            out.append(
                Cell(
                    ASCII_HYPHEN,
                    CellKind.CHAR,
                    i,
                    start=True,
                    end=True,
                    free=False,
                    group=group,
                )
            )
            out.append(Cell(SPACE_SYM, CellKind.BREAK, i, start=False, end=True, free=False, group=group))
        return True
    if t.cls == WRAP:
        if text:
            out.append(Cell(ASCII_HYPHEN, CellKind.WRAP, i, start=False, end=False, free=True, group=group))
        else:
            out.append(Cell(ASCII_HYPHEN, CellKind.CHAR, i, start=True, end=False, free=False, group=group))
            out.append(Cell(SPACE_SYM, CellKind.BREAK, i, start=False, end=True, free=False, group=group))
        return True
    return False


def block_wrap(tokens: list[Token], k: int) -> bool:
    """Whether `tokens[k:k+4]` is a word broken by a hyphen and a block break."""
    if k < 0 or k + TRIPLE_SPAN >= len(tokens):
        return False
    a, b, c, d = tokens[k : k + 4]
    return (
        a.cls == WORD
        and b.cls == SYM
        and b.text in HYPHENS
        and not b.typo_dash  # an em or en dash is no wrap hyphen
        and not b.markup & READER_SCRIPT_TAGS  # (a raised or lowered sign, `OH$^-$`, is a charge or an index)
        and c.cls == BREAK
        and d.cls == WORD
        and bool(a.text)
        and bool(d.text)
        and (is_base_letter(a.text[-1]) or is_mark(a.text[-1]))
        and b.wrap_ok
    )


def colspan(markup) -> int:
    """Column span width recorded on a cell token's markup (`colspanN`), defaulting to 1."""
    return next((int(m[7:]) for m in markup if m.startswith("colspan")), 1)


def seams(before: tuple[int, int, int] | None, after: tuple[int, int, int] | None, span: int = 1) -> int:
    """Blank count between two table cells in the same row (empty cells between plus one), else 0."""
    if (
        before is None
        or after is None
        or before[:PAIR_SPAN] != after[:PAIR_SPAN]
        or after[PAIR_SPAN] <= before[PAIR_SPAN]
    ):
        return 0
    return max(after[PAIR_SPAN] - before[PAIR_SPAN] - span + 1, 1)


def _seam_break(tokens: list[Token], i: int) -> int:
    if 0 < i < len(tokens) - 1 and tokens[i - 1].cls in CONTENT and tokens[i + 1].cls in CONTENT:
        span = tokens[i - 1].colspan or colspan(tokens[i - 1].markup)
        return seams(tokens[i - 1].cell, tokens[i + 1].cell, span)
    return 0


def _gold_line_wrap(tokens: list[Token], k: int) -> bool:
    if k < 1 or k + PAIR_SPAN >= len(tokens):
        return False
    a, h, b, c = tokens[k - 1], tokens[k], tokens[k + 1], tokens[k + 2]
    return (
        h.cls == SYM
        and h.text in HYPHENS
        and not h.markup & READER_SCRIPT_TAGS
        and a.cls in (WORD, QTY)
        and a.end == h.start
        and b.cls == BREAK
        and c.block == h.block
        and (
            (a.cls == WORD and c.cls == WORD and h.wrap_ok)
            or (ucd.isdecimal(a.canon[-1:]) and ucd.isdecimal(c.canon[:1]))
        )
    )


def _hyphen_seam(tokens: list[Token], i: int) -> bool:
    return (
        PAIR_SPAN <= i < len(tokens) - 1
        and tokens[i].block != tokens[i - 1].block
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in HYPHENS
        and not tokens[i - 1].typo_dash  # an em or en dash is no wrap hyphen
        and not tokens[i - 1].markup & READER_SCRIPT_TAGS
        and tokens[i - PAIR_SPAN].cls == WORD
        and tokens[i + 1].cls == WORD
    )


def _content_beside(tokens: list[Token], i: int, step: int) -> int | None:
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (SPACE, BREAK):
        j += step
    return j if 0 <= j < len(tokens) else None


def _operator(tokens: list[Token], j: int) -> bool:
    t = tokens[j]
    if t.cls != SYM:
        return False
    before, after = _content_beside(tokens, j, -1), _content_beside(tokens, j, 1)
    if t.text in _COMPARISONS or t.text in NUMBER_RANGE_JOINERS:
        return (
            before is not None
            and after is not None
            and tokens[before].cls == QTY
            and tokens[after].cls == QTY
        )
    if t.text == PLUS_MINUS_SIGN:
        return before is not None and (
            tokens[before].cls in (QTY, WORD)
            or (
                tokens[before].cls == SYM
                and bool(tokens[before].text)
                and ucd.is_close_bracket(tokens[before].text[-1])
            )
        )
    return t.text in BREAK_OPERATOR_SET


def beside_operator(tokens: list[Token], i: int) -> bool:
    return any(
        (j := _content_beside(tokens, i, step)) is not None and _operator(tokens, j) for step in (-1, 1)
    )
