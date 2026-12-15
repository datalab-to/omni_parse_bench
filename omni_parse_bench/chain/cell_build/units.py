"""Script-agnostic unit-gap, sign, currency, and digit-letter glue helpers for chain cells."""

import itertools
import unicodedata

import regex

from ...reading import reader
from ...reading.reader.charscripts import is_letter_cluster
from ...reading.reader.qtyscan import is_short_letter_run
from ..core import Cell
from ...reading.reader import MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    GROUP_MARKS,
    MINUS_SIGNS,
    PLUS_MINUS_SIGNS,
    SIGNS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_SIGNS,
)


def trailing_unit_gap(pieces, x: int) -> bool:
    """Whether `pieces[x]` is a single space between a standalone number and a 1-3 letter run in any script
    on either side (docs/scoring/reader.md:166, present-number.md:231,247); a wrapped word does not join."""
    if x <= 0 or x + 1 >= len(pieces):
        return False
    sp = pieces[x][1]
    if sp.cls != SPACE or len(sp.text) != 1 or not sp.text.isspace():
        return False
    prev, nxt = pieces[x - 1][1], pieces[x + 1][1]
    # Trailing side: `10 kg`, `5.00 CHF`, `1 st`
    if (
        not (x + 2 < len(pieces) and pieces[x + 2][1].cls == WRAP)
        and not (
            x >= 2
            and len(prev.canon) == 1
            and pieces[x - 2][1].cls == SYM
            and pieces[x - 2][1].text in MINUS_SIGNS
            and pieces[x - 2][1].end == prev.start
        )
        and prev.cls == QTY
        and "sup" not in prev.markup
        and not (prev.text and (prev.text[0] in SUPERSCRIPT_SIGNS or prev.text[0] in SUPERSCRIPT_DIGITS))
        and bool(prev.canon)
        and (prev.canon[-1].isdigit() or "^" in prev.canon)
        and nxt.cls == WORD
        and is_short_letter_run(nxt.text)
    ):
        return True
    # Leading side: `CHF 5.00`, `ZAR 45,414`
    if (
        not (x >= 2 and pieces[x - 2][1].cls == WRAP)
        and prev.cls == WORD
        and is_short_letter_run(prev.text)
        and nxt.cls == QTY
        and "sup" not in nxt.markup
        and bool(nxt.canon)
        and (nxt.canon[:1].isdigit() or (nxt.canon[:1] in SIGNS and nxt.canon[1:2].isdigit()))
    ):
        return True
    return False


def math_pm(tokens: list[Token], i: int) -> bool:
    """A math span that is only a plus-minus (`$\\pm$`) glued to the digit after it reads as the
    glyph, and is that number's Sign as the literal `\u00b17` is."""
    t = tokens[i]
    return (
        t.cls == MATH
        and t.canon == "\u00b1"
        and i + 1 < len(tokens)
        and tokens[i + 1].cls == QTY
        and tokens[i + 1].start == t.end
        and tokens[i + 1].canon[:1].isdigit()
    )


def between_digits(tokens: list[Token], i: int) -> bool:
    """A Mark whose neighbors are numbers (with at most one space after it): `12[3] 4`, `12[3]4`."""
    a = tokens[i - 1] if i > 0 else None
    j = i + 1
    if j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    b = tokens[j] if j < len(tokens) else None
    return bool(
        a and b and a.cls == QTY and b.cls == QTY and a.canon[-1:].isdigit() and b.canon[:1].isdigit()
    )


def signed_after_unit(tokens: list[Token], i: int) -> bool:
    t = tokens[i]
    if not (t.cls == SPACE and len(t.text) == 1 and t.text.isspace()) or i == 0 or i + 1 >= len(tokens):
        return False
    a, b = tokens[i - 1], tokens[i + 1]
    raised = bool(a.markup & {"sup", "sub"})
    unit = (
        a.cls == WORD
        and bool(a.text)
        and reader.script_class(a.text[0]) == reader.SPACED
        and is_short_letter_run(a.text)
        and not raised
    ) or (a.cls == QTY and a.canon[-1:].isalpha())
    return unit and b.cls == QTY and b.canon[:1] in MINUS_SIGNS


def split_currency(num: str) -> tuple[str, str, str] | None:
    """A number written with a currency sign (Unicode Sc) before it cut into the sign (with any sign before
    it), the blank after it ("" when glued) and the number: `$ 45` -> `$`, ` `, `45`; None when there is no
    currency sign."""
    k = 0
    while k < len(num) and not num[k].isdigit() and num[k] != ".":
        k += 1
    lead = num[:k]
    sign = "".join(c for c in lead if not c.isspace())
    if not any(unicodedata.category(c) == "Sc" for c in lead):
        return None
    return sign, " " if len(sign) < len(lead) else "", num[k:]


def binary_pm(tokens: list[Token], j: int) -> bool:
    """Whether token `j` is a ± or ∓ operator between two Numbers (each side a Quantity, blanks aside)."""
    if not (0 <= j < len(tokens)) or tokens[j].cls != SYM or tokens[j].text not in PLUS_MINUS_SIGNS:
        return False
    a = j - 1
    while a >= 0 and tokens[a].cls == SPACE:
        a -= 1
    b = j + 1
    while b < len(tokens) and tokens[b].cls == SPACE:
        b += 1
    return (
        a >= 0
        and b < len(tokens)
        and tokens[a].cls == QTY
        and tokens[b].cls == QTY
        and tokens[b].text[:1].isdigit()
    )


def is_unit_token(tokens: list[Token], i: int) -> bool:
    """Whether `tokens[i]` is a spaced (or `°`-preceded) 1-3 letter trailing unit after a standalone number
    (`5 mV`, `10 kg`, `20°C`, `20 °C`), excluding wrapped words (`5 k- g`)."""
    t = tokens[i]
    if t.cls != WORD or not is_short_letter_run(t.text):
        return False
    if i + 1 < len(tokens) and tokens[i + 1].cls == WRAP:
        return False
    if (
        i >= 2
        and tokens[i - 1].cls == SPACE
        and len(tokens[i - 1].text) == 1
        and tokens[i - 1].text.isspace()
        and tokens[i - 2].cls == QTY
        and "sup" not in tokens[i - 2].markup
        and not (
            tokens[i - 2].text
            and (tokens[i - 2].text[0] in SUPERSCRIPT_SIGNS or tokens[i - 2].text[0] in SUPERSCRIPT_DIGITS)
        )
        and tokens[i - 2].canon[-1:].isdigit()
        and not (
            i >= 4
            and tokens[i - 3].cls == SYM
            and tokens[i - 3].text in MINUS_SIGNS
            and tokens[i - 3].end == tokens[i - 2].start
            and tokens[i - 4].cls == WORD
            and tokens[i - 4].end == tokens[i - 3].start
        )
    ):
        return True
    if (
        i >= 2
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text == "\u00b0"
        and tokens[i - 1].end == t.start
        and (
            (
                tokens[i - 2].cls == QTY
                and "sup" not in tokens[i - 2].markup
                and tokens[i - 2].canon[-1:].isdigit()
            )
            or (
                i >= 3
                and tokens[i - 2].cls == SPACE
                and tokens[i - 3].cls == QTY
                and "sup" not in tokens[i - 3].markup
                and tokens[i - 3].canon[-1:].isdigit()
            )
        )
    ):
        return True
    return False


def glued_unit_start(parts: list[str]) -> int | None:
    """Index in grapheme-cluster list `parts` where a glued 1-3 letter trailing unit begins after a
    standalone number (`5mV` -> 1, `4.8kg` -> 3, `-5kg` -> 2, `70μA` -> 2), or None."""
    n = len(parts)
    if n < 2:
        return None
    k = 1 if parts[0] in SIGNS and n >= 3 and parts[1][:1].isdigit() else 0
    if not parts[k][:1].isdigit():
        return None
    while k < n:
        if parts[k][:1].isdigit():
            k += 1
        elif parts[k] in GROUP_MARKS + APOSTROPHE_GROUP_MARKS and k + 1 < n and parts[k + 1][:1].isdigit():
            k += 1
        else:
            break
    if k >= n:
        return None
    tail = "".join(parts[k:]).rstrip(SUPERSCRIPT_DIGITS)
    return k if is_short_letter_run(tail) else None


def mark_glue(out: list[Cell], tokens: list[Token] | None = None, fold: bool = False) -> None:
    """A letter cell directly next to a digit cell of a number or word is glued to it, and
    an edit of it (insertion, deletion, substitution) costs infinity, so `40` is not `40a` nor `Total40`'s
    digits and `2023` is not `FY2023`. A cell of an unspaced script is exempt, and so is any cell not directly
    adjacent: a space or a mark between them keeps the ordinary cost."""
    digits = ("d", "n")
    for x, c in enumerate(out):
        if c.kind != "c" or not is_letter_cluster(c.sym):
            continue
        before = x > 0 and out[x - 1].kind in digits and out[x - 1].sym != "\n"
        if reader.script_class(c.sym[0]) != reader.SPACED:
            if before:
                # an unspaced-script character glued right after a digit (`3万`, `5円`) is exact;
                # a maximal contiguous run of numeric magnitude characters (`3千万`) is one span
                out[x] = c._replace(glue=True, touch=True)
                if len(c.sym) == 1 and unicodedata.numeric(c.sym, None) is not None:
                    y = x + 1
                    while (
                        y < len(out)
                        and out[y].kind == "c"
                        and len(out[y].sym) == 1
                        and unicodedata.numeric(out[y].sym, None) is not None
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
            op = before and after
            if op and c.sym in "xX" and out[x - 1].sym == "0" and (x < 2 or out[x - 2].kind not in digits):
                tail = ""  # `0x1F` is a hex number, one value: its x is no operator
                for d in itertools.islice(out, x + 1, None):
                    if d.kind not in ("d", "n", "c") or len(d.sym) != 1 or not d.sym.isalnum():
                        break
                    tail += d.sym
                op = not (tail and all(ch in "0123456789abcdefABCDEF" for ch in tail))
            out[x] = c._replace(glue=True, touch=True, between=op)
    # Every letter of a glued or spaced 1-3 letter trailing unit after a standalone number is exact
    # (docs/scoring/reader.md:166).
    if tokens is not None:
        unit_toks = {i for i in range(len(tokens)) if is_unit_token(tokens, i)}
        x = 0
        while x < len(out):
            c = out[x]
            if (
                c.kind == "c"
                and c.tok in unit_toks
                and is_letter_cluster(c.sym)
                and reader.script_class(c.sym[0]) == reader.SPACED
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
                    and is_letter_cluster(out[y].sym)
                ):
                    y += 1
                tail_text = "".join(out[k].sym for k in range(x, y))
                if (
                    is_short_letter_run(tail_text)
                    and (y == len(out) or out[y].tok != c.tok)
                    and all(out[k].kind in digits for k in range(x - 1, -1, -1) if out[k].tok == c.tok)
                ):
                    for k in range(x, y):
                        out[k] = out[k]._replace(glue=True, touch=True)
                x = y
                continue
            x += 1
        _signed_number_cells(out, tokens)


_SIGNED_NUMBER_WORD = regex.compile(
    rf"([{regex.escape(SIGNS)}])(\d+(?:[{regex.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}]\d+)*)[^\W\d_]+"
)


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
        m = _SIGNED_NUMBER_WORD.fullmatch(t.text)
        if m and y - x == len(t.text) and all(c.kind == "d" for c in out[x : x + len(m[1]) + len(m[2])]):
            n = len(m[1]) + len(m[2])
            first, last = out[x], out[x + n - 1]
            sign = m[1].replace("\u2212", "-")
            out[x : x + n] = [
                first._replace(sym=sign + m[2], kind="q", end=last.end, touch=False, glue=False)
            ]
            y -= n - 1
        x = y
