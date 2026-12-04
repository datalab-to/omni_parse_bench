"""The math-piece expansion: a Math token replaced by the tokens of its text reading, so that math reads as
words, quantities and symbols as the text around it does."""

from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...math import mathread, quantity
from ...reading import reader
from ..core import _SUBSCRIPTS, _SUPERSCRIPTS, reader_rules
from ...reading.reader import BREAK, MATH, QTY, SPACE, SYM, WORD, Token
from .units import MATH_RAISED_DIGITS, raised_after_unit


def _math_quantity(tokens: list[Token], i: int, reading: str):
    """Spec v1.5 D17, the one Quantity binding law (`reader._spec_spaced_end`, through the shared scanner) for
    a Number whatever
    its source: when the reading of the math span at `i` ends in a Number and a currency sign follows it after
    one blank (NBSP included) or none, the scanner reads the two as one Quantity. Returns (the tokens of the
    reading with that Quantity, the count of source tokens consumed), or None. A Code that ends in a digit is
    no Number: the scanner does not bind it."""
    j = i + 1
    # W2a: a source newline is a Space here too (a <br> is a Break token)
    blank = tokens[j].text if j < len(tokens) and tokens[j].cls == SPACE and len(tokens[j].text) == 1 else ""
    j += bool(blank)
    # W3: a code binds as a sign does
    code = (
        j < len(tokens) and tokens[j].cls == WORD and tokens[j].text in quantity.ISO4217
        and tokens[j].text.isupper()
    )
    if not (
        code or (
            j < len(tokens) and tokens[j].cls == SYM and len(tokens[j].text) == 1
            and unicodedata.category(tokens[j].text) == "Sc"
        )
    ):
        return None
    follow = "".join(u.text for u in tokens[j + 1 : j + 3])[:2]
    line = reading + blank + tokens[j].text + follow
    read = list(reader.tokenize(line, rules=reader_rules()))
    stop = len(reading) + len(blank) + len(tokens[j].text)
    for n, u in enumerate(read):
        if u.cls == QTY and u.start < len(reading) <= stop <= u.end:
            return read[: n + 1], j + 1 - i
    return None


def _degree_quantities(read: list[Token]) -> list[Token]:
    """A number and the degree sign glued after it in a math span's reading (`09^\\circ 15` reads `09°15`) are
    one quantity, as the degree sign ends one at the end of a span (`$09^\\circ$`) and in the page's text."""
    out: list[Token] = []
    for u in read:
        p = out[-1] if out else None
        if (
            p is not None and p.cls == QTY and p.canon[-1:].isdigit() and u.cls == SYM and u.text == "\u00b0"
            and u.start == p.end
        ):
            out[-1] = dataclasses.replace(p, text=p.text + u.text, canon=p.canon + u.text, end=u.end)
        else:
            out.append(u)
    return out


def expanded(tokens: list[Token]):
    """(index, token) pairs, a `Math` token replaced by the tokens of its text reading, each with the math
    token's index: math reads as words, quantities and symbols as the text around it does."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.cls == MATH:
            reading = mathread.exponents(t.text, t.canon)
            if MATH_RAISED_DIGITS.fullmatch(t.text) and raised_after_unit(tokens, i):
                # a span that is only an exponent (`$ ^{{2}} $`) right after a unit is that unit's exponent
                reading = "".join(_SUPERSCRIPTS[int(d)] for d in regex.findall(r"\d", t.text))
            read, used = list(reader.tokenize(reading, rules=reader_rules() | {"math_reading"})), 1
            read = _degree_quantities(read)
            if (bound := _math_quantity(tokens, i, reading)) is not None:
                read, used = bound
            if (used == 1 and len(read) == 1 and read[0].cls == SYM and read[0].canon in ("-", "+")
                    and i + 1 < len(tokens)
                    and tokens[i + 1].cls == QTY and tokens[i + 1].start == t.end
                    and tokens[i + 1].canon[:1].isdigit()):
                # (8): a math span that is only a sign, glued to a number, is that number's sign (`$-$11`
                # is `-11`)
                q = tokens[i + 1]
                yield i, dataclasses.replace(
                    q, text=read[0].canon + q.text, canon=read[0].canon + q.canon, start=t.start, cell=t.cell,
                )
                i += 2
                continue
            if (
                used == 1 and len(read) == 1 and read[0].cls == WORD and i + 1 < len(tokens)
                and tokens[i + 1].cls == WORD and tokens[i + 1].start == t.end
                and not tokens[i + 1].math
            ):
                # a math symbol glued to the letters after it is one word, as `$\mu L$` is (`200 $\mu$L` is
                # `200 μL`)
                w = tokens[i + 1]
                yield i, dataclasses.replace(
                    read[0], text=read[0].text + w.text, canon=read[0].canon + w.canon, start=t.start,
                    end=w.end, cell=t.cell,
                )
                i += 2
                continue
            prev = None
            anchor = (
                tokens[i - 1].end if i > 0 and tokens[i - 1].end == t.start
                and tokens[i - 1].cls in (WORD, QTY) else None
            )
            for u in read:
                if anchor is not None:
                    if u.cls == SYM and u.text and all(ch in _SUBSCRIPTS for ch in u.text):
                        # `_{2}` glued after a letter is the subscript digit ₂, as `<sub>2</sub>`
                        # is (`H$_{2}$O` is `H₂O`)
                        u = dataclasses.replace(u, start=anchor, end=anchor + len(u.text))
                        anchor = u.end
                    else:
                        anchor = None
                if (
                    prev is not None and prev.cls not in (SPACE, BREAK)
                    and u.cls not in (SPACE, BREAK)
                    and not (set(prev.text[-1:] + u.text[:1]) & set(_SUPERSCRIPTS + _SUBSCRIPTS))
                ):
                    # a blank in a math span's reading is no content: a free blank between its
                    # tokens
                    yield i, dataclasses.replace(
                        u, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), cell=t.cell,
                    )
                yield i, dataclasses.replace(
                    u, cell=t.cell, markup=u.markup | {"mathblank"} if u.cls == SPACE else u.markup,
                )
                prev = u
            i += used
        else:
            yield i, t
            i += 1
