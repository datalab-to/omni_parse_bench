"""The math-piece expansion: a Math token replaced by the tokens of its text reading, so that math reads as
words, quantities and symbols as the text around it does."""

import unicodedata

import regex

from ...math import katexread, mathread, mathspans
from ...reading import reader
from ..core import reader_rules
from ...reading.reader import BREAK, MATH, QTY, SPACE, SYM, WORD, Token
from .units import is_short_letter_run
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    MINUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
)


def _math_quantity(tokens: list[Token], i: int, reading: str):
    """The one Quantity binding rule (`reading.reader.qtyscan`, through the shared scanner) for
    a Number whatever its source: when the reading of the math span at `i` ends in a Number and a currency
    sign (Unicode Sc) follows it after one blank (NBSP included) or none, the scanner reads the two as one
    Quantity."""
    j = i + 1
    blank = tokens[j].text if j < len(tokens) and tokens[j].cls == SPACE and len(tokens[j].text) == 1 else ""
    j += bool(blank)
    if not (
        j < len(tokens)
        and tokens[j].cls == SYM
        and len(tokens[j].text) == 1
        and unicodedata.category(tokens[j].text) == "Sc"
    ):
        return None
    follow = "".join(u.text for u in tokens[j + 1 : j + 3])[:2]
    line = reading + blank + tokens[j].text + follow
    read = list(reader.tokenize(line, rules=reader_rules() - {"comb_runs"}))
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
            p is not None
            and p.cls == QTY
            and p.canon[-1:].isdigit()
            and u.cls == SYM
            and u.text == "\u00b0"
            and u.start == p.end
        ):
            out[-1] = p.replace(text=p.text + u.text, canon=p.canon + u.text, end=u.end)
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
            if (
                t.canon == t.text
                and len(t.text) > mathspans.MAX_LEN
                and not any(ch.isspace() for ch in t.text)
            ):
                # An unrendered math span past `MAX_LEN` with no whitespace stays as written (M470):
                # avoid tokenizing hundreds of thousands of `^`/`2` pairs and injecting `mathblank` spaces.
                yield i, t
                i += 1
                continue
            reading = mathread.exponents(t.text, t.canon)
            j_host = i - 2 if i >= 2 and tokens[i - 1].cls == SPACE else i - 1
            raised_math_exp = (
                katexread.is_raised_digits(t.text)
                and j_host >= 0
                and tokens[j_host].cls == WORD
                and is_short_letter_run(tokens[j_host].text)
            )
            if raised_math_exp:
                # a span that is only an exponent (`$ ^{2} $`, `\( ^{-1} \)`) right after a short letter run
                # reads as its raised sign + raised digits (`²`, `⁻¹`)
                m_exp = regex.search(rf"([{regex.escape(MINUS_SIGNS)}])?(\d{{1,2}})", t.text)
                if m_exp:
                    reading = (SIGN_SCRIPT_FORMS["-"][0] if m_exp[1] else "") + "".join(
                        SUPERSCRIPT_DIGITS[int(d)] for d in m_exp[2]
                    )
            rules = (reader_rules() - {"comb_runs"}) | {"math_reading"}
            read, used = list(reader.tokenize(reading, rules=rules)), 1
            if raised_math_exp:
                read = [u.replace(markup=u.markup | {"sup"}) for u in read]
            read = _degree_quantities(read)
            if (bound := _math_quantity(tokens, i, reading)) is not None:
                read, used = bound
            if (
                used == 1
                and len(read) == 1
                and read[0].cls == SYM
                and read[0].canon in ARITHMETIC_SIGNS
                and i + 1 < len(tokens)
                and tokens[i + 1].cls == QTY
                and tokens[i + 1].start == t.end
                and tokens[i + 1].canon[:1].isdigit()
            ):
                # (8): a math span that is only a sign, glued to a number, is that number's sign (`$-$11`
                # is `-11`)
                q = tokens[i + 1]
                yield (
                    i,
                    q.replace(
                        text=read[0].canon + q.text,
                        canon=read[0].canon + q.canon,
                        start=t.start,
                        cell=t.cell,
                    ),
                )
                i += 2
                continue
            if (
                used == 1
                and len(read) == 1
                and read[0].cls == WORD
                and i + 1 < len(tokens)
                and tokens[i + 1].cls == WORD
                and tokens[i + 1].start == t.end
                and not tokens[i + 1].math
            ):
                # a math symbol glued to the letters after it is one word, as `$\mu L$` is (`200 $\mu$L` is
                # `200 μL`)
                w = tokens[i + 1]
                yield (
                    i,
                    read[0].replace(
                        text=read[0].text + w.text,
                        canon=read[0].canon + w.canon,
                        start=t.start,
                        end=w.end,
                        cell=t.cell,
                    ),
                )
                i += 2
                continue
            prev = None
            anchor = (
                tokens[i - 1].end
                if i > 0 and tokens[i - 1].end == t.start and tokens[i - 1].cls in (WORD, QTY)
                else None
            )
            for u in read:
                if anchor is not None:
                    if u.cls == SYM and u.text and all(ch in SUBSCRIPT_DIGITS for ch in u.text):
                        # `_{2}` glued after a letter is the subscript digit ₂, as `<sub>2</sub>`
                        # is (`H$_{2}$O` is `H₂O`)
                        u = u.replace(start=anchor, end=anchor + len(u.text))
                        anchor = u.end
                    else:
                        anchor = None
                if (
                    prev is not None
                    and prev.cls not in (SPACE, BREAK)
                    and u.cls not in (SPACE, BREAK)
                    and not (set(prev.text[-1:] + u.text[:1]) & set(SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS))
                ):
                    # a blank in a math span's reading is no content: a free blank between its
                    # tokens
                    yield (
                        i,
                        u.replace(
                            cls=SPACE,
                            text=" ",
                            canon=" ",
                            markup=frozenset({"mathblank"}),
                            cell=t.cell,
                        ),
                    )
                yield (
                    i,
                    u.replace(
                        cell=t.cell,
                        markup=u.markup | {"mathblank"} if u.cls == SPACE else u.markup,
                    ),
                )
                prev = u
            i += used
        else:
            yield i, t
            i += 1
