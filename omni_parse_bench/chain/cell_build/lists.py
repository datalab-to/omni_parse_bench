"""List and bracket context in the chain's cells: whether a bracket or a list marker is a mark or text,
and how a list of items splits.
"""

from ..core import PAIR_SPAN
from ...reading import ucd
from ...reading.reader import BREAK, SYM, Token
from .digit_runs import is_digit_group_boundary
from omni_parse_bench.reading.classes import ASCII_CLOSERS, ASCII_OPENERS


class _Inside(list):
    """`bracket_context`'s flags by token, and `math`: the pieces of a math span that stand inside a closed
    bracket of that span, as `(token index, start, text)`."""

    math: set


def in_math_bracket(inside, i: int, t: Token) -> bool:
    return isinstance(inside, _Inside) and (i, t.start, t.text) in inside.math


def math_brackets(inside: list[bool], pieces) -> list[bool]:
    """`inside` with the pieces of each math span read for their own closed brackets: `$(1,1) = 2$` is a list
    in a tuple as `(1,1) = 2` is."""
    out = _Inside(inside)
    out.math = set()
    at = 0
    while at < len(pieces):
        i = pieces[at][0]
        end = at
        while end < len(pieces) and pieces[end][0] == i:
            end += 1
        if i < len(out) and any(p.cls == SYM and p.text in ASCII_OPENERS for _, p in pieces[at:end]):
            flags = bracket_context([p for _, p in pieces[at:end]])
            out.math |= {(i, p.start, p.text) for (_, p), f in zip(pieces[at:end], flags, strict=True) if f}
        at = end
    return out


def bracket_context(tokens: list[Token]) -> list[bool]:
    """For each token, whether it stands inside a CLOSED bracket of its own line and cell (
    an explicit bracket or tuple context; an unclosed `(` is no list context). One pass; a line or
    cell boundary leaves every open bracket unclosed."""
    cover = [0] * (len(tokens) + 1)  # the tokens inside a matched pair, by a difference array (nested pairs
    stack: list[int] = []  # would mark them again and again)
    at = None
    for x, t in enumerate(tokens):
        key = (t.line, t.cell)
        if t.cls == BREAK or key != at:
            stack, at = [], key
        if t.cls == SYM and t.text in ASCII_OPENERS:
            stack.append(x)
        elif t.cls == SYM and t.text in ASCII_CLOSERS and stack:
            # a MATCHED pair: the closer is the kind of the innermost open bracket; `(1, 2]` is no list
            # context
            if tokens[stack[-1]].text == ASCII_OPENERS[ASCII_CLOSERS.index(t.text)]:
                cover[stack.pop() + 1] += 1
                cover[x] -= 1
    inside, depth = [], 0
    for x in range(len(tokens)):
        depth += cover[x]
        inside.append(depth > 0)
    return inside


def list_parts(canon: str) -> list[str]:
    """The numbers of a comma list a quantity's spelling may also be read as: `1.13,3.99` -> `1.13`, `3.99`; a
    comma before exactly three digits that follow a group of one to three is a grouping comma, not a
    separator."""
    parts = canon.split(",")
    if any(len(p) >= PAIR_SPAN and p[0] == "0" and ucd.isdecimal(p[1]) for p in parts[1:]):
        # a part that starts with a zero and has more digits (`0,0295`) is no list element: a decimal comma,
        # one number
        return [canon]
    out = [parts[0]]
    for p in parts[1:]:
        if is_digit_group_boundary(out[-1], p):
            out[-1] += "," + p
        else:
            out.append(p)
    return out
