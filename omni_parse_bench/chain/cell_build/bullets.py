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
    if not any(tokens[c.tok].cls == BULLET for c in out):
        run(out, tokens, only)
        return
    keep_tok = [j for j, t in enumerate(tokens) if t.cls != BULLET]
    new_of = {j: n for n, j in enumerate(keep_tok)}
    bullets = [c for c in out if tokens[c.tok].cls == BULLET]
    where = [x for x, c in enumerate(out) if tokens[c.tok].cls != BULLET]
    view = [out[x]._replace(tok=new_of[out[x].tok]) for x in where]
    index = {x: n for n, x in enumerate(where)}
    view_only = None if only is None else {index[x] for x in only if x in index}
    run(view, without(tokens), view_only)
    merged = [c._replace(tok=keep_tok[c.tok]) for c in view]
    rebuilt: list = []
    bi, nb = 0, len(bullets)
    for m in merged:
        while bi < nb and bullets[bi].tok < m.tok:
            rebuilt.append(bullets[bi])
            bi += 1
        rebuilt.append(m)
    if bi < nb:
        rebuilt.extend(bullets[bi:])
    out[:] = rebuilt
