"""List and bracket context in the chain's cells: whether a bracket or a list marker is a mark or text,
and how a list of items splits.
"""

from __future__ import annotations

import dataclasses

import regex

from omni_parse_bench.reading.reader import BREAK, QTY, SYM, Token
from omni_parse_bench.chain.cell_build.spacing import _CLOSERS, _OPENERS


_GROUPED = regex.compile(r"\d{3}(?!\d)")


def _bracket_context(tokens: list[Token]) -> list[bool]:
    """For each token, whether it stands inside a CLOSED bracket of its own line and cell (spec section 2.2:
    an explicit bracket or tuple context; v1.5k Q8: an unclosed `(` is no list context). One pass; a line or
    cell boundary leaves every open bracket unclosed."""
    inside = [False] * len(tokens)
    stack: list[int] = []
    at = None
    for x, t in enumerate(tokens):
        key = (t.line, t.cell)
        if t.cls == BREAK or key != at:
            stack, at = [], key
        if t.cls == SYM and t.text in _OPENERS:
            stack.append(x)
        elif t.cls == SYM and t.text in _CLOSERS and stack:
            # a MATCHED pair (Q8): the closer is the kind of the innermost open bracket; `(1, 2]` is no list
            # context
            if tokens[stack[-1]].text == _OPENERS[_CLOSERS.index(t.text)]:
                for y in range(stack.pop() + 1, x):
                    inside[y] = True
    return inside


def _list_parts(canon: str) -> list[str]:
    """The numbers of a comma list a quantity's spelling may also be read as: `1.13,3.99` -> `1.13`, `3.99`; a
    comma before exactly three digits that follow a group of one to three is a grouping comma, not a
    separator."""
    parts = canon.split(",")
    if any(regex.match(r"0\d", p) for p in parts[1:]):
        # a part that starts with a zero and has more digits (`0,0295`) is no list element: a decimal comma,
        # one number
        return [canon]
    out = [parts[0]]
    for p in parts[1:]:
        if _GROUPED.match(p) and regex.search(r"(?<!\d)\d{1,3}$", out[-1]):
            out[-1] += "," + p
        else:
            out.append(p)
    return out


def _split_lists(tokens: list[Token], pieces, inside: list[bool]):
    """Spec section 2.2 (R2-2): inside a bracket or tuple a number written `a,b` with no space may also be
    read as the list `a`, `,`, `b`, so a gold that writes the list with a space aligns with it at Cased and
    Words. The spelling as one protected span stays the reading at Text."""
    for i, t in pieces:
        if t.cls == QTY and "," in t.canon and inside[i]:
            parts = _list_parts(t.canon)
            if len(parts) > 1:
                for n, part in enumerate(parts):
                    if n:
                        yield i, dataclasses.replace(t, cls=SYM, text=",", canon=",")
                    yield i, dataclasses.replace(t, text=part, canon=part)
                continue
        yield i, t
