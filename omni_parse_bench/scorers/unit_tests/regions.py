"""The structure of a closed region (`verbatim.verbatim`): pairing each opening anchor with its end, the
failure text of a copy, and the white space a region's tokens are trimmed of. No rule is read here and no
token is
compared: what a region leaves out (`verbatim._uncompared`, `_dots_blank`) and how it is compared stay in the
runner.
"""
from __future__ import annotations

from typing import NamedTuple


class Copy(NamedTuple):
    """One opening anchor's region: it runs from the token after `last` to the token `stop` (the page end for
    an unbounded one); `why` is why it has no region ("" when it has one)."""
    last: int
    stop: int | None
    why: str


def pair(
    start: str | None, end: str | None, opens: list[tuple[int, int]], ends: list | None, n: int,
) -> list[Copy]:
    """Each opening anchor `(first, last)` paired with the first copy of `end` (a window with `.first`) that
    begins after it; `ends` is None when there is no end, and the region then runs to token `n`. An anchor is
    not closed when no end follows it, or when the next anchor opens before that end."""
    out: list[Copy] = []
    for k, (_, last) in enumerate(opens):
        nxt = opens[k + 1][0] if k + 1 < len(opens) else None
        if ends is None:
            out.append(Copy(last, n, ""))
            continue
        e = next((w for w in ends if w.first > last), None)
        if e is None:
            out.append(Copy(last, None, f"no end {end[:60]!r} after start {start[:60]!r}"))
        elif nxt is not None and nxt < e.first:
            out.append(Copy(last, None, f"start {start[:60]!r} opened again before an end {end[:60]!r}"))
        else:
            out.append(Copy(last, e.first, ""))
    return out


def label(k: int, copies: int, why: str) -> str:
    """The failure of copy `k` (from 0) of `copies`, named by its place when there are several."""
    return f"copy {k + 1} of {copies}: {why}" if copies > 1 else why


def summary(reasons: list[str]) -> tuple[bool, str]:
    """The verdict of a region test from the failures of its copies: the first, and how many more."""
    if not reasons:
        return True, ""
    return False, reasons[0] + (f" (and {len(reasons) - 1} more)" if len(reasons) > 1 else "")


def trim(tokens: list) -> list:
    """`tokens` without the white space (spaces and line breaks) at either end."""
    from omni_parse_bench import chain
    i, j = 0, len(tokens)
    while i < j and tokens[i].cls in (chain.SPACE, chain.BREAK):
        i += 1
    while j > i and tokens[j - 1].cls in (chain.SPACE, chain.BREAK):
        j -= 1
    return tokens[i:j]
