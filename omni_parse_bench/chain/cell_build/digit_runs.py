"""The digit-run pass: the blank of a digit group is one cell on both sides, its separators are one Space
class."""

from ..core import LAST_HOUR, LAST_MINUTE, PAIR_SPAN, QUAD_SPAN, TRIPLE_SPAN
from .bullets import transparent
from .cell import (
    KIND_CHAR_OR_LIST,
    KIND_CHAR_OR_NUM,
    KIND_NUM_OR_DIGIT,
    KIND_SPACE_BREAK,
    SPACE_SYM,
    Cell,
    CellKind,
    cell_as,
)
from ...reading import ucd
from ...reading.reader import BULLET, MARK, SPACE, Token
from omni_parse_bench.reading.classes import (
    ASCII_PERIOD,
    DASH_FAMILY,
    DIGIT_RUN_SEPARATORS,
    SEMICOLON_COLON,
    digit_script,
    GROUP_SPACES,
    HYPHENS,
    LIST_SEPARATORS,
    NON_ASCII_GROUP_SPACES,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    THIN_SPACES,
)

_SCRIPT_DIGITS = frozenset(SUBSCRIPT_DIGITS + SUPERSCRIPT_DIGITS)


def digit_run_cells(
    out: list[Cell],
    tokens: list[Token],
    gold: bool = False,
    *,
    spaced_separators: bool = False,
) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space
    class."""
    transparent(
        out,
        tokens,
        lambda o, t, _: fix_digit_gaps(o, tokens=t, spaced=spaced_separators),
    )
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
            out[x] = cell_as(out[x], CellKind.NUM)
    _script_group_blanks(out, tokens)
    # The separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at
    # every point: a change is free.
    for x, c in enumerate(out):
        if c.kind == "n" and c.sym in NON_ASCII_GROUP_SPACES:
            out[x] = cell_as(c, c.kind, sym=SPACE_SYM)


def _script_group_blanks(out: list[Cell], tokens: list[Token]) -> None:
    """The blank inside a raised or lowered digit group of the page (`<sub>1 234</sub>`) is read as the page
    written plain reads it (Words keeps the verdict of the plain page): a blank or no-break space is the
    group's blank cell, a thin or narrow no-break space is absorbed into the number (no cell)."""
    x = 1
    while x < len(out) - 1:
        c = out[x]
        if (
            c.kind == "s"
            and tokens[c.tok].cls == SPACE
            and out[x - 1].kind == out[x + 1].kind == "g"
            and out[x - 1].tok != out[x + 1].tok
            and out[x - 1].sym in _SCRIPT_DIGITS
            and out[x + 1].sym in _SCRIPT_DIGITS
            and (out[x - 1].sym in SUBSCRIPT_DIGITS) == (out[x + 1].sym in SUBSCRIPT_DIGITS)
            and tokens[c.tok].text in GROUP_SPACES
        ):
            if tokens[c.tok].text in THIN_SPACES:
                del out[x]
                continue
            out[x] = cell_as(c, CellKind.NUM, free=False, optional=False)
        x += 1


def is_digit_group_boundary(left: str, right: str, *, full: bool = False, extra_stop: str = "") -> bool:
    """Whether `left` ends with 1-3 digits (not preceded by a digit) and `right` starts with (or is,
    when `full`) exactly 3 digits."""
    n = 0
    for ch in reversed(left):
        if ucd.isdecimal(ch):
            n += 1
            if n > TRIPLE_SPAN:
                return False
        else:
            break
    if not 1 <= n <= TRIPLE_SPAN:
        return False
    if len(right) < TRIPLE_SPAN or not all(ucd.isdecimal(ch) for ch in right[:TRIPLE_SPAN]):
        return False
    if full:
        return len(right) == TRIPLE_SPAN
    if len(right) > TRIPLE_SPAN and (
        ucd.isdecimal(right[TRIPLE_SPAN]) or (extra_stop and right[TRIPLE_SPAN] in extra_stop)
    ):
        return False
    return True


def _group_boundary(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` sits where a digit group's blank would: 1-3 digits before,
    exactly three after."""
    before, after = tokens[i - 1], tokens[i + 1]
    return is_digit_group_boundary(before.canon, after.canon, full=True)


_RANGE_DASHES = frozenset(DASH_FAMILY)


def _blank(c: Cell) -> bool:
    return c.kind in KIND_SPACE_BREAK and not c.block


def _symmetric_range_dash(out: list[Cell], x: int, y: int) -> bool:
    """A range dash with one blank on each side (`36 - 50`) between two numbers. Its
    blanks are typography, free both ways; the dash stays exact. A one-sided blank (`36 -50`, `36- 50`) is
    not this gap."""
    return (
        y == x + QUAD_SPAN
        and _blank(out[x + 1])
        and out[x + PAIR_SPAN].kind in KIND_CHAR_OR_NUM
        and out[x + PAIR_SPAN].sym in _RANGE_DASHES
        and _blank(out[x + 3])
    )


def _is_hour(s: str) -> bool:
    if not (1 <= len(s) <= PAIR_SPAN and ucd.isdecimal(s)):
        return False
    return 0 <= int("".join(str(ucd.digit(ch)) for ch in s)) <= LAST_HOUR


def _is_minute(s: str) -> bool:
    if not (len(s) == PAIR_SPAN and ucd.isdecimal(s)):
        return False
    return 0 <= int("".join(str(ucd.digit(ch)) for ch in s)) <= LAST_MINUTE


def _is_time(tokens: list[Token], i: int, j: int) -> bool:
    """Whether the numbers at tokens `i` and `j` around a colon read as one time of day (`12:30`,
    `12:30:45`): an hour of one or two digits (or the minutes of a time before) and exactly two digits."""
    left, right = tokens[i].canon, tokens[j].canon
    if not _is_minute(right):
        return False
    if _is_hour(left):
        return True
    return (
        _is_minute(left)
        and i >= PAIR_SPAN
        and tokens[i - 1].canon == ":"
        and _is_hour(tokens[i - PAIR_SPAN].canon)
    )


def _semicolon_blank(out: list[Cell], x: int, y: int, tokens: list[Token] | None = None) -> bool:
    """A `;` and one blank between two numbers (`(3828; 10778)`): the blank is
    typography, free both ways; the `;` stays what it is without the blank. (A `,` is not this gap: its
    blank can be a grouping or a decimal mark.) A `:` is the same gap (`48: 105-9.` and `48:105-9.`),
    except between the hour and the minutes of one time (`12:30`, one quantity: it keeps its
    verdict, so `12: 30` is not `12:30`)."""
    if not (
        y == x + TRIPLE_SPAN
        and out[x + 1].kind in KIND_CHAR_OR_NUM
        and out[x + 1].sym in SEMICOLON_COLON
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
    while z < len(out) and (tokens[out[z].tok].cls == BULLET or out[z].kind in KIND_SPACE_BREAK):
        z += 1
    return z < len(out) and out[z].kind in KIND_NUM_OR_DIGIT


def _fix_block_gap(out: list[Cell], tokens: list[Token] | None, x: int, y: int, gap: range) -> None:
    """Handle a digit-run gap containing a block break."""
    if (
        len(gap) == 1
        and out[x + 1].kind == "b"
        and out[x].tok != out[y].tok
        and tokens is not None
        and not _group_boundary(tokens, out[x + 1].tok)
    ):
        out[x + 1] = cell_as(out[x + 1], CellKind.NUM, sym=SPACE_SYM, free=False, optional=False)
    elif (
        len(gap) == PAIR_SPAN
        and out[x + 1].kind == "c"
        and out[x + 1].sym in LIST_SEPARATORS
        and out[x + PAIR_SPAN].kind == "b"
        and out[x + 2].block
        and out[x].kind == out[y].kind == "n"
        and out[x].tok != out[y].tok
        and tokens is not None
        and not _group_boundary(tokens, out[x + 2].tok)
    ):
        out[x + 1] = cell_as(out[x + 1], CellKind.NUM, free=False, optional=False)
        if out[x + 1].sym == ";" or (out[x + 1].sym == ":" and not _is_time(tokens, out[x].tok, out[y].tok)):
            out[x + 2] = out[x + 2]._replace(block=False, seam=False)
        else:
            out[x + 2] = cell_as(out[x + 2], CellKind.NUM, sym=SPACE_SYM, free=False, optional=False)


def _fix_nonblock_gap(
    out: list[Cell],
    tokens: list[Token] | None,
    x: int,
    y: int,
    gap: range,
    spaced: bool,
) -> None:
    """Handle a digit-run gap without a block break."""
    if _symmetric_range_dash(out, x, y):
        out[x + 2] = cell_as(out[x + 2], CellKind.NUM, free=False, optional=False)
        return
    if _semicolon_blank(out, x, y, tokens):
        if out[x + 1].kind == "c":
            out[x + 1] = cell_as(out[x + 1], CellKind.NUM, free=False, optional=False)
        return
    if (
        len(gap) == PAIR_SPAN
        and out[x + 1].kind == "c"
        and out[x + 1].sym == ASCII_PERIOD
        and out[x + PAIR_SPAN].kind in KIND_SPACE_BREAK
    ):
        return
    if (
        len(gap) == PAIR_SPAN
        and out[x + 1].sym in HYPHENS
        and out[x + 1].kind in KIND_CHAR_OR_NUM
        and out[x + PAIR_SPAN].kind in KIND_SPACE_BREAK
        and not out[x + 2].block
        and out[x].tok + 1 == out[x + 1].tok
    ):
        out[x + 1] = cell_as(out[x + 1], CellKind.NUM, free=False, optional=False)
        out[x + 2] = cell_as(out[x + 2], CellKind.BREAK)
        return
    if any(out[z].kind == "l" for z in gap):
        for z in gap:
            if out[z].kind == "l":
                out[z] = cell_as(out[z], CellKind.NUM, free=False, optional=False)
        return
    if (
        spaced
        and len(gap) == TRIPLE_SPAN
        and out[x + 1].kind == "s"
        and out[x + TRIPLE_SPAN].kind == "s"
        and out[x + PAIR_SPAN].kind == "c"
        and out[x + PAIR_SPAN].sym == ","
    ):
        out[x + 2] = cell_as(out[x + 2], CellKind.NUM, free=False, optional=False)
        return
    if (
        len(gap) >= PAIR_SPAN
        or out[x + 1].kind in KIND_SPACE_BREAK
        or (
            out[x].kind == out[y].kind == "n"
            and out[x].tok != out[y].tok
            and out[x + 1].sym in LIST_SEPARATORS
        )
    ):
        for z in gap:
            sym = SPACE_SYM if out[z].kind in KIND_SPACE_BREAK else out[z].sym
            out[z] = cell_as(out[z], CellKind.NUM, sym=sym, free=False, optional=False)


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
        if (
            out[x].kind not in KIND_NUM_OR_DIGIT
            or (out[x].kind == "d" and out[x].free)
            # (nor is a raised run a gold writes: it is a run of its own, no number forms across it)
            or (out[x].kind == "d" and tokens is not None and tokens[out[x].tok].cls == MARK)
        ):
            x += 1
            continue
        y = x + 1
        while y < n and (
            out[y].kind in KIND_SPACE_BREAK
            or (out[y].kind in KIND_CHAR_OR_LIST and out[y].sym in DIGIT_RUN_SEPARATORS)
        ):
            y += 1
        if y < n and out[y].kind in KIND_NUM_OR_DIGIT and y > x + 1:
            if digit_script(out[x].sym[-1:]) != digit_script(out[y].sym[:1]):
                # A change of numeral system is a token edge: a blank there is an ordinary blank.
                x = max(y, x + 1)
                continue
            if tokens is not None and (tokens[out[y].tok].cls == BULLET or tokens[out[x].tok].cls == BULLET):
                # An `<ol>` enumerator is no digit of a neighbouring number (`ol_enumerators`), and when left
                # out a lone block break before it becomes the blank between the numbers either side.
                if (
                    y == x + PAIR_SPAN
                    and out[x + 1].kind == "b"
                    and tokens[out[y].tok].cls == BULLET
                    and tokens[out[x].tok].cls != BULLET
                    and _past_enumerator(out, tokens, y)
                ):
                    out[x + 1] = cell_as(out[x + 1], CellKind.NUM, sym=SPACE_SYM, free=False, optional=False)
                x = max(y, x + 1)
                continue
            if only is not None and x not in only and y not in only:
                x = max(y, x + 1)
                continue
            gap = range(x + 1, y)
            if any(out[z].kind == "b" and out[z].block for z in gap):
                _fix_block_gap(out, tokens, x, y, gap)
                x = max(y, x + 1)
                continue
            _fix_nonblock_gap(out, tokens, x, y, gap, spaced)
        x = max(y, x + 1)
