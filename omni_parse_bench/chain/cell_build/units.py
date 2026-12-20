"""Script-agnostic unit-gap, sign, currency, and digit-letter glue helpers for chain cells."""

from omni_parse_bench.reading.classes import script_form_base


from ...reading import classes
from ...reading.classes import NUMBER_RANGE_JOINERS, is_letter_cluster, is_mark
from ..core import PAIR_SPAN, TRIPLE_SPAN
from .cell import Cell, CellKind, cell_as
from ...reading.reader import (
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
    Token,
)
from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    DEGREE_SIGN,
    MINUS_SIGN,
    GROUP_MARKS,
    MIDDLE_DOT,
    MINUS_SIGNS,
    PLUS_MINUS_SIGNS,
    SIGNED_NUMBER_WORD_RE,
    SIGNS,
    SUPERSCRIPT_DIGITS,
)
from omni_parse_bench.reading import ucd



def between_digits(tokens: list[Token], i: int) -> bool:
    """A Mark whose neighbors are numbers (with at most one space after it): `12[3] 4`, `12[3]4`."""
    a = tokens[i - 1] if i > 0 else None
    j = i + 1
    if j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    b = tokens[j] if j < len(tokens) else None
    return bool(
        a and b and a.cls == QTY and b.cls == QTY and ucd.isdigit(a.canon[-1:]) and ucd.isdigit(b.canon[:1])
    )


def signed_after_unit(tokens: list[Token], i: int) -> bool:
    t = tokens[i]
    if not (t.cls == SPACE and len(t.text) == 1 and ucd.isspace(t.text)) or i == 0 or i + 1 >= len(tokens):
        return False
    a, b = tokens[i - 1], tokens[i + 1]
    raised = bool(a.markup & {"sup", "sub"})
    unit = (a.cls == WORD and is_spaced_unit_run(a.canon) and not raised) or (
        a.cls == QTY and ucd.isalpha(a.canon[-1:])
    )
    # (a raised run is an exponent with its own sign, not a signed number)
    return unit and b.cls == QTY and b.canon[:1] in MINUS_SIGNS and not b.markup & {"sup", "sub"}


def adjacent_quantities(tokens: list[Token], j: int) -> tuple[Token, Token] | None:
    """Return the non-space `(left, right)` tokens around `j` when both are `QTY`, else None."""
    a = j - 1
    while a >= 0 and tokens[a].cls == SPACE:
        a -= 1
    b = j + 1
    while b < len(tokens) and tokens[b].cls == SPACE:
        b += 1
    if a >= 0 and b < len(tokens) and tokens[a].cls == QTY and tokens[b].cls == QTY:
        return tokens[a], tokens[b]
    return None


def binary_pm(tokens: list[Token], j: int) -> bool:
    """Whether token `j` is a ± or ∓ operator between two Numbers (each side a Quantity, blanks aside)."""
    if not (0 <= j < len(tokens)) or tokens[j].cls != SYM or tokens[j].text not in PLUS_MINUS_SIGNS:
        return False
    pair = adjacent_quantities(tokens, j)
    return pair is not None and ucd.isdigit(pair[1].canon[:1])


def range_joiner(tokens: list[Token], j: int) -> bool:
    """Whether token `j` joins a range between two Numbers (present-number.md num-range: a dash or a tilde,
    each side a Quantity, blanks aside): its blanks are typographic, as those of a binary ±."""
    if not (0 <= j < len(tokens)) or tokens[j].cls != SYM or tokens[j].text not in NUMBER_RANGE_JOINERS:
        return False
    pair = adjacent_quantities(tokens, j)
    return pair is not None and ucd.isdigit(pair[1].canon[:1])


def is_short_letter_run(text: str) -> bool:
    """Whether `text` is a run of one to three letters, each with any combining marks (chain.md: a unit is a
    1 to 3 letter run; there is no unit dictionary)."""
    return is_letter_cluster(text) and sum(not is_mark(ch) for ch in text) <= TRIPLE_SPAN


def is_spaced_unit_run(text: str) -> bool:
    """Whether `text` is a short (1-3 letter) spaced-script letter run."""
    return bool(text) and is_short_letter_run(text) and classes.script_class(text[0]) == classes.SPACED


def is_letter_run(text: str) -> bool:
    """Whether `text` is a non-empty spaced-script letter run of any length (`kg`, `meters`)."""
    return (
        bool(text)
        and classes.script_class(text[0]) == classes.SPACED
        and any(ucd.isalpha(ch) for ch in text)
        and all(ucd.isalpha(ch) or is_mark(ch) for ch in text)
    )


def _exponent_unit(tokens: list[Token], i: int) -> bool:
    """Whether `tokens[i]` is the unit of a product with a typed exponent (`10⁵·K-1`): a 1-3 letter run right
    after `·`, with a minus and an integer glued after it. It is exact, as the glyph form `K⁻¹` is."""
    t = tokens[i]
    return (
        t.cls == WORD
        and is_short_letter_run(t.text)
        and 0 < i
        and i + PAIR_SPAN < len(tokens)
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].canon == MIDDLE_DOT
        and tokens[i - 1].end == t.start
        and tokens[i + 1].cls == SYM
        and tokens[i + 1].text in MINUS_SIGNS
        and tokens[i + 1].start == t.end
        and tokens[i + PAIR_SPAN].cls == QTY
        and tokens[i + PAIR_SPAN].start == tokens[i + 1].end
        and ucd.isdigit(tokens[i + 2].canon)
    )


def is_unit_token(tokens: list[Token], i: int) -> bool:
    """Whether `tokens[i]` is a `°`-preceded 1-3 letter trailing unit after a standalone number (`20°C`,
    `20 °C`), excluding wrapped words. A spaced run of letters is an ordinary word."""
    t = tokens[i]
    if t.cls != WORD or not is_short_letter_run(t.text):
        return False
    if i + 1 < len(tokens) and tokens[i + 1].cls == WRAP:
        return False
    if (
        i >= PAIR_SPAN
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text == DEGREE_SIGN
        and tokens[i - 1].end == t.start
        and (
            (
                tokens[i - PAIR_SPAN].cls == QTY
                and "sup" not in tokens[i - PAIR_SPAN].markup
                and ucd.isdigit(tokens[i - 2].canon[-1:])
            )
            or (
                i >= TRIPLE_SPAN
                and tokens[i - PAIR_SPAN].cls == SPACE
                and tokens[i - TRIPLE_SPAN].cls == QTY
                and "sup" not in tokens[i - TRIPLE_SPAN].markup
                and ucd.isdigit(tokens[i - 3].canon[-1:])
            )
        )
    ):
        return True
    return False


def glued_unit_start(parts: list[str]) -> int | None:
    """Index in grapheme-cluster list `parts` where a glued 1-3 letter trailing unit begins after a
    standalone number (`5mV` -> 1, `4.8kg` -> 3, `-5kg` -> 2, `70μA` -> 2), or None."""
    n = len(parts)
    if n < PAIR_SPAN:
        return None
    k = 1 if parts[0] in SIGNS and n >= TRIPLE_SPAN and ucd.isdigit(parts[1][:1]) else 0
    if not ucd.isdigit(parts[k][:1]):
        return None
    while k < n:
        if ucd.isdigit(parts[k][:1]):
            k += 1
        elif parts[k] in GROUP_MARKS + APOSTROPHE_GROUP_MARKS and k + 1 < n and ucd.isdigit(parts[k + 1][:1]):
            k += 1
        else:
            break
    if k >= n:
        return None
    tail = "".join(parts[k:]).rstrip(SUPERSCRIPT_DIGITS)
    return k if is_letter_run(tail) else None


def glued_leading_end(parts: list[str]) -> int | None:
    """Index in grapheme-cluster list `parts` where a glued letter run before a standalone number ends
    (`kg5` -> 2, `K2` -> 1, `FY2023` -> 2, `meters5` -> 6): the mirror of `glued_unit_start`, or None."""
    k = 0
    while k < len(parts) and ucd.isalpha(parts[k][:1]):
        k += 1
    if k == 0 or k >= len(parts) or not is_letter_run("".join(parts[:k])):
        return None
    rest = parts[k:]
    j = 1 if rest[0] in SIGNS and len(rest) >= PAIR_SPAN else 0
    if not ucd.isdigit(rest[j][:1]):
        return None
    m = len(rest)
    while m > j + 1 and ucd.isalpha(rest[m - 1][:1]):
        m -= 1  # letters after the number (`H2O`) are the word's own tail
    if not all(
        ucd.isdigit(c[:1]) or c in GROUP_MARKS + APOSTROPHE_GROUP_MARKS or c == "." for c in rest[j:m]
    ):
        return None
    return k


def mark_glue(out: list[Cell], tokens: list[Token] | None = None) -> None:
    """A letter cell directly next to a digit cell of a number or word is glued to it, and
    an edit of it (insertion, deletion, substitution) costs infinity, so `40` is not `40a` nor `Total40`'s
    digits and `2023` is not `FY2023`. A cell of an unspaced script is exempt, and so is any cell not directly
    adjacent: a space or a mark between them keeps the ordinary cost."""
    digits = ("d", "n")
    for x, c in enumerate(out):
        if c.kind != "c" or not is_letter_cluster(script_form_base(c.sym)):
            continue
        before = (
            x > 0
            and out[x - 1].kind in digits
            and out[x - 1].sym != "\n"
            and not out[x - 1].suffix
            and (
                tokens is None
                or out[x - 1].tok == c.tok
                or ucd.isdigit(tokens[out[x - 1].tok].text[-1:])
                or ucd.isnumeric(tokens[out[x - 1].tok].text[-1:])
            )
        )
        if classes.script_class(script_form_base(c.sym)[0]) != classes.SPACED:
            if before:
                # an unspaced-script character glued right after a digit (`3万`, `5円`) is exact;
                # a maximal contiguous run of numeric magnitude characters (`3千万`) is one span
                out[x] = c._replace(glue=True, touch=True)
                if len(c.sym) == 1 and ucd.isnumeric(c.sym):
                    y = x + 1
                    while (
                        y < len(out)
                        and out[y].kind == "c"
                        and len(out[y].sym) == 1
                        and ucd.isnumeric(out[y].sym)
                        and (tokens is None or tokens[out[y].tok].start == tokens[out[y - 1].tok].end)
                    ):
                        y += 1
                    if y > x + 1:
                        for k in range(x, y):
                            out[k] = out[k]._replace(
                                glue=True,
                                touch=True,
                                start=out[k].start if k == x else False,
                                end=out[k].end if k == y - 1 else False,
                            )
            continue
        after = x + 1 < len(out) and out[x + 1].kind in digits and out[x + 1].sym != "\n"
        if before or after:
            formed = (before and (out[x - 1].up or out[x - 1].low)) or (
                after and (out[x + 1].up or out[x + 1].low)
            )
            # (a letter beside a raised or lowered digit is glued to it, but no plain digit touches it: its
            # case is one edit at Cased, as `m²` against `M²`)
            out[x] = c._replace(glue=True, touch=not formed)
    # The letters of a Word before its glued digit (`a7`, `xa7`, `FY2023`) are the code's: each is glued, so
    # an edit of one (an `x` inserted before `a7`) costs infinity.
    for x in range(len(out) - 1, 0, -1):
        c = out[x]
        if (
            c.kind == "c"
            and c.glue
            and c.touch
            and out[x - 1].kind == "c"
            and out[x - 1].tok == c.tok
            and not out[x - 1].glue
            and is_letter_cluster(script_form_base(out[x - 1].sym))
            and classes.script_class(script_form_base(out[x - 1].sym)[0]) == classes.SPACED
            and x + 1 < len(out)
            and out[x + 1].kind in digits
            and out[x + 1].tok == c.tok
        ):
            out[x - 1] = out[x - 1]._replace(glue=True, touch=True)
    # Every letter of a glued or spaced 1-3 letter trailing unit after a standalone number is exact.
    if tokens is not None:
        _mark_exact_units(out, tokens)
        _signed_number_cells(out, tokens)


def _mark_exact_units(out: list[Cell], tokens: list[Token]) -> None:
    """Mark every letter of a glued or spaced 1-3 letter trailing unit after a standalone number exact."""
    digits = ("d", "n")
    unit_toks = {i for i in range(len(tokens)) if is_unit_token(tokens, i) or _exponent_unit(tokens, i)}
    x = 0
    while x < len(out):
        c = out[x]
        if (
            c.kind == "c"
            and c.tok in unit_toks
            and is_letter_cluster(script_form_base(c.sym))
            and classes.script_class(script_form_base(c.sym)[0]) == classes.SPACED
        ):
            out[x] = c._replace(glue=True, touch=True)
        elif (
            c.kind == "c"
            and c.glue
            and c.touch
            and x > 0
            and out[x - 1].kind in digits
            and out[x - 1].tok == c.tok
        ):
            # glued trailing letters in the same Word (`4.8kg`, NFD `4.8me\u0301`, Indic `5मि`):
            # count base letters with their combining marks (`is_short_letter_run`, NFD-safe)
            y = x
            while (
                y < len(out)
                and out[y].tok == c.tok
                and out[y].kind == "c"
                and is_letter_cluster(script_form_base(out[y].sym))
            ):
                y += 1
            tail_text = "".join(script_form_base(out[k].sym) for k in range(x, y))
            if (
                is_letter_run(tail_text)
                and (y == len(out) or out[y].tok != c.tok)
                and all(out[k].kind in digits for k in range(x - 1, -1, -1) if out[k].tok == c.tok)
            ):
                for k in range(x, y):
                    out[k] = out[k]._replace(glue=True, touch=True)
            x = y
            continue
        x += 1


def _signed_number_cells(out: list[Cell], tokens: list[Token]) -> None:
    """A Word that opens with a sign, a number and trailing letters (`±100ppm`, `-5kg`): its sign and number
    are the one `q` cell that a Quantity reads (`±100 ppm`, `-5 kg`), so `-5kg` and `-5 kg` match cell by
    cell."""
    x = 0
    while x < len(out):
        t = tokens[out[x].tok]
        if t.cls != WORD or not t.text or t.text[0] not in SIGNS:
            x += 1
            continue
        y = x
        while y < len(out) and out[y].tok == out[x].tok:
            y += 1
        m = SIGNED_NUMBER_WORD_RE.fullmatch(t.canon)
        if (
            m
            and y - x == len(t.canon)
            and all(c.kind == "d" for c in out[x : x + len(m[1]) + len(m[PAIR_SPAN])])
        ):
            n = len(m[1]) + len(m[PAIR_SPAN])
            first, last = out[x], out[x + n - 1]
            sign = m[1].replace(MINUS_SIGN, "-")
            out[x : x + n] = [
                cell_as(first, CellKind.QTY, sign + m[2], end=last.end, touch=False, glue=False)
            ]
            y -= n - 1
        x = y
