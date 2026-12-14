"""The digit-run pass: the blank of a digit group is one cell on both sides, its separators are one Space
class, and no Number forms across a seam."""

import regex

from ..core import Cell
from ...reading.reader import MATH, SPACE, Token
from omni_parse_bench.reading.classes import (
    DASH_FAMILY,
    DIGIT_RUN_SEPARATORS,
    HYPHENS,
    LIST_SEPARATORS,
    NON_ASCII_GROUP_SPACES,
)


def digit_run_cells(
    out: list[Cell],
    tokens: list[Token],
    rules: frozenset[str],
    gold: bool = False,
) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space
    class; no Number forms across a seam."""
    if "digit_runs" in rules:
        fix_digit_gaps(out, tokens=tokens, spaced=gold and "spaced_separators" in rules)
        # B: no Number forms across a seam: the seam that would be a group's blank (`1`|`000`) is no
        # blank of a gold group (`group_seam`: a Number claim, or a gold grouped by a no-break or thin space;
        # a Text claim's ASCII space never groups, so a cell seam is its blank, O3/R2 item 6)
        for x, c in enumerate(out):
            if "group_seam" in rules and c.seam and c.kind == "n" and _group_seam(tokens, c.tok):
                out[x] = c._replace(sym="\u2423")
        if "quantity_spec" in rules:
            # D: the blank of a digit group is one cell on both sides (the gold's was exact before a decimal:
            # `12\xa0345,5` was not its own match)
            for x in range(1, len(out) - 1):
                if (
                    out[x].kind == "e"
                    and out[x].sym == " "
                    and tokens[out[x].tok].cls == SPACE
                    and out[x - 1].kind == out[x + 1].kind == "n"
                    and out[x - 1].tok != out[x + 1].tok
                ):
                    out[x] = out[x]._replace(kind="n")
        if "quantity_spec" in rules:
            # D/S4: the separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at
            # every point: a change is free
            for x, c in enumerate(out):
                if c.kind == "n" and c.sym in NON_ASCII_GROUP_SPACES:
                    out[x] = c._replace(sym=" ")


_GROUP_HEAD = regex.compile(r"(?:^|\D)\d{1,3}$")


def _group_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` between two cells sits where a digit group's blank would: 1-3 digits before,
    exactly three after."""
    before, after = tokens[i - 1], tokens[i + 1]
    return bool(_GROUP_HEAD.search(before.canon) and regex.fullmatch(r"\d{3}", after.canon))


_RANGE_DASHES = frozenset(DASH_FAMILY)


def _blank(c: Cell) -> bool:
    return c.kind in ("s", "b") and not c.block


def _symmetric_range_dash(out: list[Cell], x: int, y: int) -> bool:
    """Number-notation law N2: a range dash with one blank on each side (`36 - 50`) between two numbers. Its
    blanks are typography, free both ways; the dash stays exact. A one-sided blank (`36 -50`, `36- 50`) is
    not this gap."""
    return (
        y == x + 4
        and _blank(out[x + 1])
        and out[x + 2].kind in ("c", "n")
        and out[x + 2].sym in _RANGE_DASHES
        and _blank(out[x + 3])
    )


_HOUR = regex.compile(r"(?:[01]?\d|2[0-4])")
_MINUTE = regex.compile(r"[0-5]\d")


def _is_time(tokens: list[Token], i: int, j: int) -> bool:
    """Whether the numbers at tokens `i` and `j` around a colon read as one time of day (`12:30`,
    `12:30:45`): an hour of one or two digits (or the minutes of a time before) and exactly two digits."""
    left, right = tokens[i].canon, tokens[j].canon
    if not _MINUTE.fullmatch(right):
        return False
    if _HOUR.fullmatch(left):
        return True
    return (
        _MINUTE.fullmatch(left) is not None
        and i >= 2
        and tokens[i - 1].canon == ":"
        and _HOUR.fullmatch(tokens[i - 2].canon) is not None
    )


def _semicolon_blank(out: list[Cell], x: int, y: int, tokens: list[Token] | None = None) -> bool:
    """Number-notation law N3: a `;` and one blank between two numbers (`(3828; 10778)`): the blank is
    typography, free both ways; the `;` stays what it is without the blank. (A `,` is not this gap: its
    blank can be a grouping or a decimal mark.) A `:` is the same gap (`48: 105-9.` and `48:105-9.`),
    except between the hour and the minutes of one time (`12:30`, one quantity: it keeps its
    verdict, so `12: 30` is not `12:30`)."""
    if not (
        y == x + 3
        and out[x + 1].kind in ("c", "n")
        and out[x + 1].sym in (";", ":")
        and _blank(out[x + 2])
        and out[x].kind == out[y].kind == "n"
        and out[x].tok != out[y].tok
    ):
        return False
    if out[x + 1].sym == ":":
        return tokens is not None and not _is_time(tokens, out[x].tok, out[y].tok)
    return True


def _past_enumerator(out: list[Cell], tokens: list[Token], y: int) -> bool:
    """Whether the cells after the enumerator that begins at `y` lead to a digit cell of another token, the
    enumerator's own cells and blanks between."""
    z = y
    while z < len(out) and ("enumerator" in tokens[out[z].tok].markup or out[z].kind in ("s", "b")):
        z += 1
    return z < len(out) and out[z].kind in ("d", "n")


def fix_digit_gaps(
    out: list[Cell],
    only: set[int] | None = None,
    spaced: bool = False,
    tokens: list[Token] | None = None,
) -> None:
    """What stands between two digit cells splits the digits of a number (`1 2`, `4- 2`, `1, 240`): a space, a
    break, or two or more of those and separators are exact, neither inserted nor deleted for free. One
    separator alone (`1-2`, `1,240`) stays an ordinary cell, so a hyphen and a space still replace each
    other. With `only`, just the gaps beside one of those cells (a second pass over gaps already read is not
    idempotent). With `spaced` (the gold read as written, `chain.tokens_of_gold`) the blanks on both sides of
    a comma stay the gold's own free blanks (`35 , 000`: any blank beside the comma meets them). The
    blanks a math span's reading puts between its parts (`1 : 22` for `$1:22$`) are no part of a gap: with
    them left out, one separator is no gap (`tokens` tells which cells come from a math span)."""
    n, x = len(out), 0
    while x < n:
        # a `<sup>` digit is no digit of a number (`m³ 7`)
        if out[x].kind not in ("d", "n") or (out[x].kind == "d" and out[x].free):
            x += 1
            continue
        y = x + 1
        while y < n and (
            out[y].kind in ("s", "b") or (out[y].kind in ("c", "l") and out[y].sym in DIGIT_RUN_SEPARATORS)
        ):
            y += 1
        if y < n and out[y].kind in ("d", "n") and y > x + 1:
            if tokens is not None and (
                "enumerator" in tokens[out[y].tok].markup or "enumerator" in tokens[out[x].tok].markup
            ):
                # the number an `<ol>` item is printed with is no digit of a number the text before it
                # writes (law `ol_enumerators`: `Remarks 8.1:` then the item `1.` is no `8.1:1`), and it is
                # optional: with it left out, a lone block break before it is the blank between the numbers
                # either side of it (`address 1` / `<li>` / `79` over a gold's `address 1 79`)
                if (
                    y == x + 2
                    and out[x + 1].kind == "b"
                    and "enumerator" in tokens[out[y].tok].markup
                    and "enumerator" not in tokens[out[x].tok].markup
                    and _past_enumerator(out, tokens, y)
                ):
                    out[x + 1] = out[x + 1]._replace(sym=" ", kind="n", free=False)
                x = max(y, x + 1)
                continue
            if only is not None and x not in only and y not in only:
                x = max(y, x + 1)
                continue
            gap = range(x + 1, y)
            core = [
                z
                for z in gap
                if not (tokens is not None and out[z].kind == "s" and tokens[out[z].tok].cls == MATH)
            ]
            if len(core) < 2 and len(core) < len(gap):
                # the blanks of a math span's reading: the one separator left is the plain one's cell
                if (
                    core
                    and out[x].kind == out[y].kind == "n"
                    and (out[x].tok != out[y].tok or tokens[out[x].tok].cls == MATH)
                    and out[core[0]].sym in LIST_SEPARATORS
                ):
                    out[core[0]] = out[core[0]]._replace(kind="n", free=False)
                x = max(y, x + 1)
                continue
            if any(out[z].kind == "b" and out[z].block for z in gap):
                # a block break (not a <br> or a line of one block) ends a number's context:
                # the symbols before it are not the gap of digits that open the next block
                # (`$5.00 ...` then a paragraph `1,000`); but a lone block break between two numbers is the
                # blank the gold writes there (`12 14` over `<p>12</p><p>14</p>`): present, order, number and
                # repeat read it as the `<br>` and the source newline are read. Not where the blank would
                # group one number (`12 500`: 1-3 digits, then exactly three), which the reader reads as one
                # quantity that a paragraph break must not join
                if (
                    len(gap) == 1
                    and out[x + 1].kind == "b"
                    and out[x].tok != out[y].tok
                    and tokens is not None
                    and not _group_seam(tokens, out[x + 1].tok)
                ):
                    out[x + 1] = out[x + 1]._replace(sym=" ", kind="n", free=False)
                # and after a list comma, semicolon or colon between two numbers (`1, 2` over
                # `<p>1,</p><p>2</p>`):
                # the separator and the blank are what the gold's `1, 2` reads as, as with a `<br>` (N4)
                elif (
                    len(gap) == 2
                    and out[x + 1].kind == "c"
                    and out[x + 1].sym in LIST_SEPARATORS
                    and out[x + 2].kind == "b"
                    and out[x + 2].block
                    and out[x].kind == out[y].kind == "n"
                    and out[x].tok != out[y].tok
                    and tokens is not None
                    and not _group_seam(tokens, out[x + 2].tok)
                ):
                    out[x + 1] = out[x + 1]._replace(kind="n", free=False)
                    if out[x + 1].sym == ";" or (
                        out[x + 1].sym == ":" and not _is_time(tokens, out[x].tok, out[y].tok)
                    ):
                        # N3, M329: the blank after a `;` or a colon (not in a time) is free
                        out[x + 2] = out[x + 2]._replace(block=False, seam=False)
                    else:
                        out[x + 2] = out[x + 2]._replace(sym=" ", kind="n", free=False)
                x = max(y, x + 1)
                continue
            if _symmetric_range_dash(out, x, y):
                # N2: the blanks stay free; the dash is exact as it was (never dropped for free)
                out[x + 2] = out[x + 2]._replace(kind="n", free=False)
                x = max(y, x + 1)
                continue
            if _semicolon_blank(out, x, y, tokens):
                # N3: the `;` or `:` reads as it does with no blank, the blank is left free
                if out[x + 1].kind == "c":
                    out[x + 1] = out[x + 1]._replace(kind="n", free=False)
                x = max(y, x + 1)
                continue
            if (
                len(gap) == 2
                and out[x + 1].kind == "c"
                and out[x + 1].sym == "."
                and out[x + 2].kind in ("s", "b")
            ):
                # RC: a period and its blank end a sentence (`863. 18`), they do not split one number's digits
                x = max(y, x + 1)
                continue
            if (
                len(gap) == 2
                and out[x + 1].sym in HYPHENS
                and out[x + 1].kind in ("c", "n")
                and out[x + 2].kind in ("b", "s")
                and not out[x + 2].block
                and out[x].tok + 1 == out[x + 1].tok
            ):
                # O7: a hyphen glued to digits and a line break before more digits are a Wrap whose halves
                # join: the hyphen stays, the break is free (`90-<br>95%`, a gold's `90-` and `95%`)
                out[x + 1] = out[x + 1]._replace(kind="n", free=False)
                # (the blank that a page keeps for the line break, `90- 95%`, is that break's join)
                out[x + 2] = out[x + 2]._replace(kind="b")
                x = max(y, x + 1)
                continue
            if any(out[z].kind == "l" for z in gap):
                # a bracketed list comma between two numbers (`(1.13, 3.99)`): the comma is exact
                # (`(1.13, 3.99)` != `(1.133.99)`), while the blank beside it stays free (`(1.13,3.99)`)
                for z in gap:
                    if out[z].kind == "l":
                        out[z] = out[z]._replace(kind="n", free=False)
                x = max(y, x + 1)
                continue
            if (
                spaced
                and len(gap) == 3
                and out[x + 1].kind == "s"
                and out[x + 3].kind == "s"
                and out[x + 2].kind == "c"
                and out[x + 2].sym == ","
            ):
                out[x + 2] = out[x + 2]._replace(kind="n", free=False)
                x = max(y, x + 1)
                continue
            if (
                len(gap) >= 2
                or out[x + 1].kind in ("s", "b")
                or (
                    out[x].kind == out[y].kind == "n"
                    and out[x].tok != out[y].tok
                    and out[x + 1].sym in LIST_SEPARATORS
                )
            ):
                for z in gap:
                    sym = " " if out[z].kind in ("s", "b") else out[z].sym
                    out[z] = out[z]._replace(sym=sym, kind="n", free=False)
        x = max(y, x + 1)
