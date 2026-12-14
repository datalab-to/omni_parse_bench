"""Line breaks, block breaks, line-end wraps, and table-row seams in the chain's cells."""

from omni_parse_bench.reading.classes import (
    ASCII_CLOSERS,
    COMPARISON_SIGNS,
    HYPHENS,
    OPERATOR_SIGNS,
    PLUS_MINUS_SIGNS,
)

from ...reading import reader
from ...reading.reader import BREAK, CONTENT, QTY, SPACE, SYM, WORD, WRAP, Token, wraps
from ..core import RANK, TEXT, Cell, CellContext
from .units import is_short_letter_run

_OPERATORS = frozenset(PLUS_MINUS_SIGNS + OPERATOR_SIGNS)
_COMPARISONS = frozenset(COMPARISON_SIGNS)


def break_cells(out: list[Cell], ctx: CellContext, i: int, t: Token, group: int) -> bool:
    """Emit cells for a break, table seam, or line-end wrap token; return True if emitted."""
    tokens, gold, rules, cased = ctx.tokens, ctx.gold, ctx.rules, ctx.cased
    text = ctx.r >= RANK[TEXT]
    if t.cls == BREAK and "row_windows" in rules and (n_seams := _seam_break(tokens, i)):
        # A hyphen before a seam is a broken word, not punctuation, so the seam stays charged.
        beside_punct = (
            "space_charged" in rules
            and not gold
            and not (
                (tokens[i - 1].text[-1:].isalnum() or tokens[i - 1].text[-1:] in HYPHENS)
                and tokens[i + 1].text[:1].isalnum()
            )
        )
        out.extend(
            Cell(" ", "s", i, start=False, end=False, free=beside_punct, group=group, seam=True)
            for _ in range(n_seams)
        )
        return True
    if (
        t.cls == BREAK
        and not gold
        and "space_charged" in rules
        and "wrap_edge" in rules
        and _hyphen_seam(tokens, i)
    ):
        out.append(Cell(" ", "s", i, start=False, end=False, free=False, group=group, seam=True))
        return True
    if t.cls == BREAK and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i - 1):
        out.append(Cell(" ", "b", i, start=False, end="wrap_edge" not in rules, free=True, group=group))
        return True
    if t.cls == SYM and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i):
        edge = "wrap_edge" not in rules
        if tokens[i - 1].canon[-1:].isdecimal():
            # Between digits the hyphen stays exact (a range); only the break is free.
            out.append(Cell("-", "c", i, start=False, end=False, free=False, group=group))
        else:
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
        return True
    if t.cls == BREAK:
        free = cased and "break_free" in rules
        edge = not (not gold and "space_charged" in rules)
        seam = 0 < i and tokens[i].block != tokens[i - 1].block
        if (
            not gold
            and cased
            and "quantity_spec" in rules
            and i > 0
            and i + 1 < len(tokens)
            and tokens[i - 1].cls == QTY
            and "sup" not in tokens[i - 1].markup
            and tokens[i - 1].canon[-1:].isdigit()
            and tokens[i + 1].cls == WORD
            and bool(tokens[i + 1].text)
            and reader.script_class(tokens[i + 1].text[0]) == reader.SPACED
            and is_short_letter_run(tokens[i + 1].text)
        ):
            # Unit join is within a line (docs/scoring/reader.md): a break never joins a number and unit.
            out.append(Cell("\n", "n", i, start=edge, end=edge, free=False, group=group, block=seam))
            return True
        if not seam and "space_charged_words" in rules and _beside_operator(tokens, i):
            free = True
        if (
            free
            and seam
            and not gold
            and "space_charged" in rules
            and i + 1 < len(tokens)
            and tokens[i - 1].text[-1:].isalnum()
            and tokens[i + 1].text[:1].isalnum()
        ):
            # A block seam between alphanumeric characters is charged; a line break (<br>) stays free.
            free = False
        out.append(Cell(" ", "b", i, start=edge, end=edge, free=free, group=group, block=seam))
        return True
    if t.cls == WRAP and t.canon.endswith(" "):
        if cased and "wrap_free" in rules:
            edge = "wrap_edge" not in rules
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
            out.append(Cell(" ", "b", i, start=False, end=edge, free=True, group=group))
        else:
            out.append(Cell("-", "c", i, start=True, end="quantity_spec" in rules, free=False, group=group))
            out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
        return True
    if t.cls == WRAP:
        if text and not gold and "wrap_free" in rules:
            edge = "wrap_edge" not in rules
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
        else:
            out.append(Cell("-", "c", i, start=True, end=False, free=False, group=group))
            out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
        return True
    return False


def block_wrap(tokens: list[Token], k: int) -> bool:
    """Whether `tokens[k:k+4]` is a word broken by a hyphen and a block break before a lower-case word."""
    if k < 0 or k + 3 >= len(tokens):
        return False
    a, b, c, d = tokens[k : k + 4]
    return (
        a.cls == WORD
        and b.cls == SYM
        and b.text in HYPHENS
        and c.cls == BREAK
        and d.cls == WORD
        and d.text[:1].islower()
        and a.text[-1:].isalpha()
    )


def colspan(markup) -> int:
    """Column span width recorded on a cell token's markup (`colspanN`), defaulting to 1."""
    return next((int(m[7:]) for m in markup if m.startswith("colspan")), 1)


def seams(before: tuple[int, int, int] | None, after: tuple[int, int, int] | None, span: int = 1) -> int:
    """Blank count between two table cells in the same row (empty cells between plus one), else 0."""
    if before is None or after is None or before[:2] != after[:2] or after[2] <= before[2]:
        return 0
    return max(after[2] - before[2] - span + 1, 1)


def mixed_seams(out: list[Cell], mixed: list[int]) -> None:
    """Close window edges across the implied seam of a mixed fraction glyph (`1½`)."""
    for p in mixed:
        out[p - 1] = out[p - 1]._replace(end=False)
        out[p + 1] = out[p + 1]._replace(start=False)


def _seam_break(tokens: list[Token], i: int) -> int:
    if 0 < i < len(tokens) - 1 and tokens[i - 1].cls in CONTENT and tokens[i + 1].cls in CONTENT:
        return seams(tokens[i - 1].cell, tokens[i + 1].cell, colspan(tokens[i - 1].markup))
    return 0


def _gold_wrap_rules(rules: frozenset[str]) -> bool:
    return "wrap_free" in rules and "quantity_spec" in rules


def _gold_line_wrap(tokens: list[Token], k: int) -> bool:
    if k < 1 or k + 2 >= len(tokens):
        return False
    a, h, b, c = tokens[k - 1], tokens[k], tokens[k + 1], tokens[k + 2]
    return (
        h.cls == SYM
        and h.text in HYPHENS
        and a.cls in (WORD, QTY)
        and a.end == h.start
        and b.cls == BREAK
        and c.block == h.block
        and (
            (a.cls == WORD and c.cls == WORD and wraps.wrap_case_ok(c.text[:1], wraps.word_base(a.text)))
            or (a.canon[-1:].isdecimal() and c.canon[:1].isdecimal())
        )
    )


def _hyphen_seam(tokens: list[Token], i: int) -> bool:
    return (
        2 <= i < len(tokens) - 1
        and tokens[i].block != tokens[i - 1].block
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in HYPHENS
        and tokens[i - 2].cls == WORD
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
    if t.text in _COMPARISONS:
        return (
            before is not None
            and after is not None
            and tokens[before].cls == QTY
            and tokens[after].cls == QTY
        )
    if t.text == "\u00b1":
        return before is not None and (
            tokens[before].cls in (QTY, WORD)
            or (tokens[before].cls == SYM and tokens[before].text in ASCII_CLOSERS)
        )
    return t.text in _OPERATORS


def _beside_operator(tokens: list[Token], i: int) -> bool:
    return any(
        (j := _content_beside(tokens, i, step)) is not None and _operator(tokens, j) for step in (-1, 1)
    )
