"""The one place the bullet an item draws is transparent to the joins.

A browser draws a marker for every list item (a `Bullet` token the page's reading holds, free and optional).
It sits between a line break and the item's text, so a sign, a break and a number that a plain page has in a
row (`$`, break, `5`) have the item's bullet between them when the number starts an item. The joins that read
such a row (`currency_break_number`, `sign_break_number`, the digit-gap pass, and `join_sites` over the
tokens) are read over the page with the bullets taken out, and the bullet cells go back where they were: a
pass reads no bullet and none of them is patched, and no pass deletes a bullet cell."""

import copy
from collections.abc import Callable

from omni_parse_bench.reading.reader import BULLET, Token
from .cell import Cell

_tuple_new = tuple.__new__
assert len(Cell._fields) == 35 and Cell._fields[2] == "tok"


def _with_tok(c: Cell, tok: int) -> Cell:
    return _tuple_new(
        Cell,
        (
            c[0], c[1], tok, c[3], c[4], c[5], c[6],
            c[7], c[8], c[9], c[10], c[11], c[12], c[13],
            c[14], c[15], c[16], c[17], c[18], c[19], c[20],
            c[21], c[22], c[23], c[24], c[25], c[26], c[27],
            c[28], c[29], c[30], c[31], c[32], c[33], c[34],
        ),
    )


def without(tokens: list[Token]) -> list[Token]:
    """The tokens with the bullets an item draws taken out (the tokens themselves when there is none); the
    view keeps the reading's attributes (`in_cell`, ...)."""
    if not any(t.cls == BULLET for t in tokens):
        return tokens
    view = copy.copy(tokens)
    view[:] = [t for t in tokens if t.cls != BULLET]
    return view


def transparent(out: list, tokens: list[Token], run: Callable, only: set[int] | None = None):
    """Run `run(view_cells, view_tokens, view_only)` on the cells `out` holds without the cells of a drawn
    bullet, then write the result back into `out` with the bullet cells where they were (before the first
    cell of a later token). `only` (indices of cells, for a pass that reads just those) is mapped to the view
    and `run` gets it as its third argument."""
    first_b = -1
    for idx_t, t in enumerate(tokens):
        if t.cls == BULLET:
            first_b = idx_t
            break
    if first_b < 0 or not any(tokens[c.tok].cls == BULLET for c in out):
        run(out, tokens, only)
        return
    n_tok = len(tokens)
    keep_tok: list[int] = []
    new_of = [-1] * n_tok
    for j, t in enumerate(tokens):
        if t.cls != BULLET:
            new_of[j] = len(keep_tok)
            keep_tok.append(j)
    bullets: list = []
    view: list = []
    view_only: set[int] | None = set() if only is not None else None
    for x, c in enumerate(out):
        nt = new_of[c.tok]
        if nt < 0:
            bullets.append(c)
        else:
            if view_only is not None and x in only:
                view_only.add(len(view))
            view.append(c if nt == c.tok else _with_tok(c, nt))
    view_tokens = copy.copy(tokens)
    view_tokens[:] = [tokens[j] for j in keep_tok]
    run(view, view_tokens, view_only)
    rebuilt: list = []
    bi, nb = 0, len(bullets)
    append = rebuilt.append
    for c in view:
        ot = keep_tok[c.tok]
        m = c if ot == c.tok else _with_tok(c, ot)
        while bi < nb and bullets[bi].tok < ot:
            append(bullets[bi])
            bi += 1
        append(m)
    if bi < nb:
        rebuilt.extend(bullets[bi:])
    out[:] = rebuilt
