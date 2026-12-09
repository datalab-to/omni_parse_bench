"""The reader's quantity scanner: the unit and magnitude tables, and where a number, its sign, its unit
and its exponent begin and end.
"""

from __future__ import annotations

import re
import unicodedata

import regex

from ...math import quantity
from .charscripts import (
    SPACED,
    _digit_zero,
    _glues,
    _glues_or_underscore,
    _is_digit,
    _is_letter,
    script_class,
)


# Note: the suffixes a number may carry glued to its digits (no space): a published table. SI base units with
# every SI prefix, common units, and magnitudes. Letters glued to digits that are not in it make the whole run
# a `Word` (`5pm`, `A4`, `10kgs`).
_SI_UNITS = (
    "m",
    "g",
    "s",
    "A",
    "K",
    "mol",
    "cd",
    "Hz",
    "N",
    "Pa",
    "J",
    "W",
    "C",
    "V",
    "F",
    "Ω",
    "S",
    "Wb",
    "T",
    "H",
    "lm",
    "lx",
    "Bq",
    "Gy",
    "Sv",
    "L",
    "l",
    "B",
    "b",
    "bit",
    "Wh",
    "eV",
    "bar",
)


_SI_PREFIXES = (
    "",
    "Y",
    "Z",
    "E",
    "P",
    "T",
    "G",
    "M",
    "k",
    "h",
    "da",
    "d",
    "c",
    "m",
    "µ",
    "μ",
    "n",
    "p",
    "f",
    "a",
    "z",
    "y",
)


_COMMON_UNITS = (
    "kg",
    "mm",
    "km",
    "ml",
    "lb",
    "oz",
    "in",
    "ft",
    "mi",
    "yd",
    "cm",
    "min",
    "sec",
    "hr",
    "h",
    "yr",
    "px",
    "pt",
    "dpi",
    "rpm",
    "mph",
    "kph",
    "psi",
    "atm",
    "cal",
    "kcal",
    "ppm",
    "ppb",
    "mmHg",
    "°C",
    "°F",
    "°",
    "KB",
    "MB",
    "GB",
    "TB",
    "KiB",
    "MiB",
    "GiB",
    "TiB",
    "gal",
    "pc",
    "ha",
    "rad",
    "sr",
)


_MAGNITUDES = ("k", "K", "M", "B", "bn", "mn", "十", "百", "千", "万", "億", "兆")


QTY_SUFFIX: frozenset[str] = frozenset(
    {p + u for u in _SI_UNITS for p in _SI_PREFIXES} | set(_COMMON_UNITS) | set(_MAGNITUDES)
)


_CJK_MAGNITUDES = frozenset(s for s in _MAGNITUDES if not s.isascii())


_SPEC_UNITS = ("mM", "\u03bcM", "nM")  # the unit table adds these to U


_TRADITIONAL_MAGNITUDES = ("萬", "亿")  # with qty_spaced_suffix the other CJK spellings bind too


_CJK_MAGNITUDES_SPACED = _CJK_MAGNITUDES | frozenset(_TRADITIONAL_MAGNITUDES)


_CJK_FIRST = frozenset(s[0] for s in _CJK_MAGNITUDES_SPACED)


def _blank(c: str) -> bool:
    """A space the number and its CJK magnitude may be written with: a plain or no-break space, or the line
    break of the source text (HTML reads it as a space); a `<br>` is not one."""
    return (c.isspace() and c not in "\n\r\u2028\u2029") or c == SOFT_BREAK


_SUFFIX_BY_LENGTH = tuple(sorted(QTY_SUFFIX, key=lambda s: (-len(s), s)))


_SUFFIX_FIRST = frozenset(s[0] for s in QTY_SUFFIX)


_SIGNS = frozenset("-−－﹣+＋±∓")


_MINUS = frozenset("-−－﹣")


_PERCENT = frozenset("%‰％")


_THIN = frozenset("  ")


_RAISED_DOTS = frozenset("·∙・･")
_CLOSERS = frozenset(")]}）］｝")  # the full-width closers fold to the ASCII ones (NFKC)


_LEAD_DOTS = frozenset(".．·∙・･")  # DOT in decimal position, a leading one too


_DECIMAL_POINTS = frozenset(".,'．·∙")  # between two digits; the last three are decimal-point variants


_SUP_DIGITS = quantity._SUP_GLYPHS


_SUP_MINUS = "⁻"


_SUP_GLYPH_CHARS = frozenset("⁻" + quantity.SUP_DIGITS)


# the squared and cubed unit symbols read as unit + Exponent (`㎡` is `m²`), not as NFKC's `m2`
_SQUARED_UNITS = {
    ord(k): v for k,
    v in {
        "㎡": "m²", "㎥": "m³", "㎠": "cm²", "㎢": "km²", "㎟": "mm²", "㎦": "km³", "㎤": "cm³", "㎣": "mm³",
    }.items()
}


# A character that, directly before a sign, makes it a sign: a start of line, space, opening bracket, "=", an
# operator or a CJK character. After a letter or a digit with no space a sign is a `Sym`.
_SIGN_BEFORE = frozenset("([{<=:;,/*×÷^|&~\"'“‘«¿¡")


# The scan alphabet: characters of `u`, the line the scanner reads, that no text can be (a literal one in a
# line is replaced by an unassigned stand-in the line does not hold, and takes its own character back in each
# token).
SUP_OPEN, SUP_CLOSE = "﷐", "﷑"  # wrap a <sup> run on the raw line, so a scan sees it


# a source line break inside a text node (not a <br>); before the scan it is a segment tagged `_SOFT`
SOFT_BREAK = "﷒"


_FOOTNOTE_BRACKET = regex.compile(r"\[\^\s*\w{1,3}\s*\]|\[\s*\d{1,3}\s*\]")


_FOOTNOTE_LIST = regex.compile(r"\[\s*\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})+\s*\]")  # `[12, 13]`, `[3-5]`


_FOOTNOTE_ANY = regex.compile(_FOOTNOTE_BRACKET.pattern + "|" + _FOOTNOTE_LIST.pattern)


_SUP_MARK = regex.compile(rf"{SUP_OPEN}\s*(?:\d{{1,3}}|[*†‡§¶#]{{1,3}})\s*{SUP_CLOSE}")


_SUP_EXPONENT = regex.compile(rf"{SUP_OPEN}\s*([-−]?\d+)\s*{SUP_CLOSE}")


def _canon_digit(ch: str) -> str:
    return "0123456789"[ord(ch) - 0xFF10] if "０" <= ch <= "９" else ch


_DOUBLE_BLANK = regex.compile(r"\u00a0 | \u00a0")


def qty_canon(text: str) -> str:
    """A quantity's spelling for comparison: both superscript forms of an exponent written `^`, full-width
    digits as ASCII, minus variants as "-", decimal-point variants as ".", the space of a spaced sign and the
    markers of a `<sup>` removed. Digit scripts, thousands separators and case are left as written:
    equality is by spelling, never by value."""
    out: list[str] = []
    text = _DOUBLE_BLANK.sub(" ", text)  # a no-break space beside a plain space is the one blank
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == SUP_OPEN:
            j = text.find(SUP_CLOSE, i)
            body = text[i + 1 : j].strip()
            out.append(
                "^" + ("-" if body[:1] in _MINUS else "") + "".join(map(_canon_digit, body.lstrip("-−")))
            )
            i = j + 1
            continue
        if c in _SUP_DIGITS or c == _SUP_MINUS:
            j = i
            while j < n and (text[j] in _SUP_DIGITS or (j == i and text[j] == _SUP_MINUS)):
                j += 1
            out.append(
                "^"
                + ("-" if c == _SUP_MINUS else "")
                + "".join(_SUP_DIGITS[x] for x in text[i:j] if x in _SUP_DIGITS)
            )
            i = j
            continue
        if c.isspace():
            # the gap of a spaced sign; a grouping space is content
            if "".join(out) in ("-", "+", "±", "∓"):
                i += 1
                continue
            out.append(c)
            i += 1
            continue
        if c in _MINUS:
            out.append("-")
        elif c in "＋":
            out.append("+")
        elif c == "％":
            out.append("%")
        elif c in "．·∙・･":
            out.append(".")
        elif c == "\u2019" and out and out[-1].isdigit() and text[i + 1 : i + 2].isdigit():
            out.append("'")  # inside a number the typographic apostrophe is the grouping apostrophe
        else:
            out.append(_canon_digit(c))
        i += 1
    return "".join(out)


def _digit_run(u: str, i: int) -> int:
    """The end of the digits of one script starting at `i` (== `i` when there are none)."""
    n = len(u)
    if i >= n or not _is_digit(u[i]):
        return i
    zero, j = _digit_zero(u[i]), i + 1
    while j < n and _is_digit(u[j]) and _digit_zero(u[j]) == zero:
        j += 1
    return j


_DATE = re.compile(
    r"(?:(?P<a>\d{1,2})(?P<s>[/.\-])(?P<b>\d{1,2})(?P=s)(?P<y>\d{2,4})|(?P<y1>\d{4})(?P<s1>[/.\-])(?P<c>\d{1,2})(?P=s1)(?P<d>\d{1,2}))"
)


def _date_fields(m) -> bool:
    """ a date has a month of 1-12 and a day of 1-31 (either order, no calendar check) and a
    year of two to four digits (exactly four when it comes first); both separators are one of `/`, `-`,
    `.`."""
    if m["y1"]:
        x, y = int(m["c"]), int(m["d"])
    else:
        x, y = int(m["a"]), int(m["b"])
    return (1 <= x <= 12 and 1 <= y <= 31) or (1 <= x <= 31 and 1 <= y <= 12)


# a decimal point, or a decimal comma (not a thousands comma: exactly three digits after it)
_DECIMAL = regex.compile(r"\d[.\u2019']\d|\d,(?:\d{1,2}|\d{4,})(?!\d)")


def _decimal_slash(u, i, j, dot, sup_exponent, spaced_suffix, spaced_unit, spec) -> bool:
    """Whether the slash at `u[j]` stands between two numbers of which one is written with a decimal point or
    comma (`0.23/0.14`, `1.5/2`)."""
    r, _ = _qty_one(u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True)
    if r is None:
        return False
    return bool(_DECIMAL.search(u[i:j]) or _DECIMAL.search(u[j + 1 : r]))


def _qty_end(
    u: str,
    i: int,
    sign_ok: bool,
    sup_exponent: bool = True,
    spaced_ok: bool = False,
    dot: bool = False,
    spaced_suffix: bool = False,
    exponent: bool = False,
    spaced_unit: bool = False,
    spec: bool = False,
    slash_bounds: bool = False,
) -> tuple[int | None, int]:
    """Where the quantity starting at `i` ends (see `_qty_one`), extended over a fraction chain `a/b/c`
    (iteratively: a long run of slashes must not recurse). With `slash_bounds` (a claim of a bare number) a
    slash between two numbers, one of them with a decimal point or comma, ends the quantity: it bounds both
    numbers as a space would. A fraction of two integers stays one value."""
    code_tail = (
        spec and not exponent and i >= 2 and u[i - 1] in _MINUS and _is_letter(u[i - 2]) and u[i] != u[i - 1]
    )
    j, core = _qty_one(
        u, i, sign_ok, sup_exponent, spaced_ok, dot, spaced_suffix, exponent, spaced_unit, spec,
    )
    if j is None:
        return None, core
    if (
        code_tail and j > core
        and regex.fullmatch(r"[ \u00a0\u202f\u2009]\p{L}[\u00b2\u00b3\u00b9\u2070-\u2079\u207b]+", u[core:j])
    ):
        # H2: a one-letter unit with an exponent glyph after the digits of a code is no unit of them (`Q-3
        # m²`); a multi-letter one binds (W6: `RNA-400 mL`)
        j, core = _qty_one(u, i, sign_ok, sup_exponent, spaced_ok, dot, spaced_suffix, exponent, False, spec)
        if j is None:
            return None, core
    n = len(u)
    if (
        slash_bounds and j < n and u[j] in "/\u2044"
        and _decimal_slash(u, i, j, dot, sup_exponent, spaced_suffix, spaced_unit, spec)
    ):
        return j, core
    if spec and (j != core or _DATE.fullmatch(u, i, j)):
        return j, core  # a fraction is one `a/b` of two bare numbers
    if code_tail:
        # the digits after the hyphen of a code are its tail (`J-800/50` is `J800/50` with a hyphen):
        # no fraction
        return j, core
    while j < n and u[j] in "/\u2044":
        r, _ = _qty_one(
            u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True,
        )
        if r is None:
            break
        j = r
        if spec:
            break
    return j, core


def _qty_prefix(
    u: str, i: int, sign_ok: bool, spaced_ok: bool, dot: bool, spaced_unit: bool, spec: bool
) -> int | None:
    """Phase 1 of `_qty_one`: where the number of the quantity starting at `i` begins, after its sign, ISO
    code or currency sign and a leading dot; None when a sign is there that may not start a quantity."""
    n, j = len(u), i
    if j < n and u[j] in _SIGNS:
        if not sign_ok:
            return None
        j += 1
        if j < n and u[j].isspace() and spaced_ok:
            k = j
            while k < n and u[k].isspace():
                k += 1
            if k < n and (
                _is_digit(u[k])
                or unicodedata.category(u[k]) == "Sc"
                or (dot and u[k] in _LEAD_DOTS and k + 1 < n and _is_digit(u[k + 1]))
            ):
                j = k
    if (
        spec and j > i and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper()
        and _digit_after_code(u, j + 3, dot)
    ):
        # a sign before an ISO code before its number (`-USD5`) is the sign of that quantity,
        # as `-$5`
        j += 3
        if j < n and u[j] in _SPACE_BEFORE_UNIT:
            j += 1
    elif j < n and unicodedata.category(u[j]) == "Sc":
        j += 1
        if (
            spaced_unit
            and j + 1 < n
            and u[j] in _SPACE_BEFORE_UNIT
            and (
                _is_digit(u[j + 1])
                or (dot and u[j + 1] in _LEAD_DOTS and j + 2 < n and _is_digit(u[j + 2]))
                or (spec and u[j + 1] in _SIGNS and j + 2 < n and _is_digit(u[j + 2]))
                # SS1b: `$ − 5`
                or (
                    spec and u[j + 1] in _SIGNS and j + 3 < n and u[j + 2] in _SPACE_BEFORE_UNIT
                    and _is_digit(u[j + 3])
                )
            )
        ):
            # `$ 45`, `$ .5`, `$ -5`: one space between a currency sign and its number (signed or not) is
            # inside the quantity 
            j += 1
    if j > i and j < n and u[j] in _SIGNS and u[j - 1] not in _SIGNS and j + 1 < n and _is_digit(u[j + 1]):
        j += 1  # a sign after the currency sign: `$-5` is the quantity `-$5`
    elif (
        spec and j > i and j + 2 < n and u[j] in _SIGNS and u[j - 1] not in _SIGNS
        and u[j + 1] in _SPACE_BEFORE_UNIT and _is_digit(u[j + 2])
    ):
        # SS1b: a sign, one blank and the number after a currency sign: `$ − 5` (no left operand: the
        # currency)
        j += 2
    if dot and j + 1 < n and u[j] in _LEAD_DOTS and _is_digit(u[j + 1]):
        j += 1  # a leading-dot decimal: `.5`
    return j


def _qty_date(u: str, i: int, j: int, spec: bool, second: bool) -> int | None:
    """Phase 2 of `_qty_one`: the end of a protected date at `j` when nothing was consumed before it
    (`j == i`), else None. The second part of a fraction is no date."""
    if spec and j == i and not second:
        m = _DATE.match(u, j)
        if m and _date_fields(m) and not (m.end() < len(u) and _glues(u[m.end()])):
            return m.end()
    return None


def _qty_digits(u: str, j: int, spec: bool) -> int | None:
    """Phase 3 of `_qty_one`: the end of the digits of one script starting at `j` with their group and decimal
    separators; None when there are no digits."""
    n = len(u)
    d = _digit_run(u, j)
    if d == j:
        return None
    zero = _digit_zero(u[j])
    first_len = d - j
    j = d
    seen_point = False
    while (
        j + 1 < n
        and (u[j] in _DECIMAL_POINTS or u[j] in _THIN or (spec and u[j] == "\u2019"))
        and _is_digit(u[j + 1])
        and _digit_zero(u[j + 1]) == zero
    ):
        if spec:
            if u[j] == "," and seen_point:
                # a comma after a decimal point separates two numbers (`12.5,3`, `1.066,50`)
                break
        elif u[j] == "," and _digit_run(u, j + 1) - (j + 1) >= 4:
            break  # a comma before four digits or more is no number separator (`7,2016`): punctuation
        seen_point |= u[j] in _DECIMAL_POINTS and u[j] != ","
        if spec and u[j] in "'\u2019" and (first_len > 3 or _digit_run(u, j + 1) - (j + 1) != 3):
            # an apostrophe groups only a 1-3 digit first group and exactly three
            # digits
            break
        j = _digit_run(u, j + 1)
    return j


def _qty_exponent(u: str, j: int, sup_exponent: bool) -> int:
    """Phase 4 of `_qty_one`: the end of the exponent of the number ending at `j` (`e5`, a superscript run or
    glyphs), or `j` when it has none."""
    n = len(u)
    if j < n and u[j] in "eE":
        k = j + 1
        if k < n and u[k] in "+-−":
            k += 1
        e = _digit_run(u, k)
        if e > k:
            j = e
    elif sup_exponent and j < n and u[j] == SUP_OPEN and (m := _SUP_EXPONENT.match(u, j)):
        j = m.end()
    elif sup_exponent and j < n and (u[j] in _SUP_DIGITS or u[j] == _SUP_MINUS):
        k = j + 1 if u[j] == _SUP_MINUS else j
        e = k
        while e < n and u[e] in _SUP_DIGITS:
            e += 1
        if e > k:
            j = e
    return j


def _qty_suffix(
    u: str,
    j: int,
    core: int,
    sup_exponent: bool,
    dot: bool,
    spaced_suffix: bool,
    exponent: bool,
    spaced_unit: bool,
    spec: bool,
) -> tuple[int, bool]:
    """Phase 5 of `_qty_one`: the end of the quantity after the suffix (percent, currency, ISO code, unit,
    magnitude) of the number whose core ends at `core`, and whether that end is final (a `return` of the
    recognizer: the next unit or the prefix of the next number, not a suffix)."""
    n = len(u)
    if exponent and j < n and u[j] == SUP_CLOSE:
        return j, True  # the end of a superscript exponent: what follows is the next unit
    if exponent and any(
        u.startswith(x, j) and not (j + len(x) < n and _glues(u[j + len(x)])) for x in _SUFFIX_BY_LENGTH
    ):
        return j, True
    if (
        j < n and (
            u[j] in _PERCENT
            or (unicodedata.category(u[j]) == "Sc" and not (spec and _digit_after_code(u, j + 1, dot)))
        )
    ):
        # (not before a number, whose prefix it is) (a currency sign glued after
        # a number binds too)
        j += 1
    elif (
        spec and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper()
        and _digit_after_code(u, j + 3, dot)
    ):
        # `100USD12` is `100$12`: the code is the prefix of the number that follows, not a
        # suffix
        return j, True
    elif spec and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper() and not _glues_or_underscore(
        u[_visible(u, j + 3) : _visible(u, j + 3) + 1]
    ) and not (
        u[j + 3 : j + 4] in _SPACE_BEFORE_UNIT and (u[j + 4 : j + 5].isdigit() or u[j + 4 : j + 5] in _SIGNS)
    ):
        # a glued ISO 4217 code after a number binds as a glued symbol does (`10USD` as `10€`)
        j += 3
    elif spec and spaced_unit and (e := _spec_spaced_end(u, j)) is not None:
        # one space, then a percent sign, or a unit outside P, or a P member continued
        j = e
    elif spaced_unit and not spec and (e := _spaced_unit_end(u, j)) is not None:
        j = e  # `4.8 %`, `4.8 kg`: one space or no-break space, then a percent sign or an unambiguous unit
    elif j < n and (
        u[j] in _SUFFIX_FIRST
        or (spaced_suffix and u[j] in _TRADITIONAL_MAGNITUDES)
        # (no spaced magnitude)
        or (spaced_suffix and not spec and _blank(u[j]) and j + 1 < n and u[j + 1] in _CJK_FIRST)
    ):
        # one space may stand between a number and a CJK magnitude
        spaced = _blank(u[j])
        at = j + 1 if spaced else j
        for s in _SUFFIX_BY_LENGTH + (_TRADITIONAL_MAGNITUDES if spaced_suffix else ()) + (
            _SPEC_UNITS if spec else ()
        ):
            if spaced and s not in _CJK_MAGNITUDES_SPACED:
                continue  # after a space only a CJK magnitude binds: a spaced unit stays a word of its own
            if u.startswith(s, at) and (
                not (at + len(s) < n and _glues(u[at + len(s)]))
                or (
                    spec and s in quantity.LENGTH_UNITS and u[at + len(s)] in "23"
                    and not _word_after(u, at + len(s) + 1)
                )
                or (  # `3千5百万` is one run of (digits magnitude) pairs
                    spec
                    and not spaced
                    and s in _CJK_MAGNITUDES_SPACED
                    and (d := _digit_run(u, at + len(s))) > at + len(s)
                    and d < n
                    and u[d] in _CJK_MAGNITUDES_SPACED
                )
            ):
                j = at + len(s)
                if spec and not spaced and s not in _CJK_MAGNITUDES_SPACED:
                    j = quantity.chain_end(u, j, s)  # exponents and a chain of units
                break
        while spec and j > core and u[j - 1] in _CJK_MAGNITUDES_SPACED:
            # a glued run of magnitude characters, or of (digits magnitude) pairs, is one
            # span
            if j < n and u[j] in _CJK_MAGNITUDES_SPACED:
                j += 1
            elif (d := _digit_run(u, j)) > j and d < n and u[d] in _CJK_MAGNITUDES_SPACED:
                j = d + 1
            else:
                break
    return j, False


def _qty_one(
    u: str,
    i: int,
    sign_ok: bool,
    sup_exponent: bool = True,
    spaced_ok: bool = False,
    dot: bool = False,
    spaced_suffix: bool = False,
    exponent: bool = False,
    spaced_unit: bool = False,
    spec: bool = False,
    second: bool = False,
) -> tuple[int | None, int]:
    """Where the quantity starting at `i` ends, or (None, core_end): no quantity, with the end of the number
    when letters glued to it are what rule it out (the run is then one Word). `sign_ok` says a sign may start
    it. `exponent` says the number is the exponent of a unit (`kg-1`): a unit word after it is the next unit,
    not its suffix."""
    n = len(u)
    j = _qty_prefix(u, i, sign_ok, spaced_ok, dot, spaced_unit, spec)
    if j is None:
        return None, i
    if (e := _qty_date(u, i, j, spec, second)) is not None:
        return e, e  # a protected date: one span, literal separators
    j = _qty_digits(u, j, spec)
    if j is None:
        return None, i
    j = _qty_exponent(u, j, sup_exponent)
    core = j
    j, done = _qty_suffix(u, j, core, sup_exponent, dot, spaced_suffix, exponent, spaced_unit, spec)
    if done:
        return j, core
    if spec and j == core and j + 1 < n and u[j] in "xX\u00d7\u0445\u0425" and _operand_start(u, j + 1, dot):
        return j, core  # `3x4` is two numbers and an operator
    if j == core and j < n and _glues(u[j]) and not (script_class(u[j]) != SPACED and _is_letter(u[j])):
        return None, core  # letters, digits or marks glued on: a Word
    return j, core


_AMBIGUOUS_UNITS = frozenset({"in"})  # words that are also units: they bind only glued


_SEPARATOR_HYPHENS = frozenset("-\u2010\u2011")


# W2a: a source newline reads as a Space in the Quantity scan
_SPACE_BEFORE_UNIT = frozenset(" \u00a0\u202f\u2009" + SOFT_BREAK)


def _operand_start(u: str, k: int, dot: bool) -> bool:
    """Whether a numeric operand starts at `u[k]`: a digit, a sign and a digit, or a leading dot and a
    digit."""
    n = len(u)
    if k < n and u[k] in _SIGNS:
        k += 1
    if k < n and u[k] in _LEAD_DOTS and dot:
        k += 1
    return k < n and _is_digit(u[k])


_LEADER_DASHES = frozenset("-\u2010\u2011\u2012\u2013\u2014\u2015\u2212")


_LEADER_DOTS = frozenset(".\u2026\u00b7\u3002")


def _ends_leader_run(u: str, i: int) -> bool:
    """Whether the dash or dot at `u[i]` is the last character of a glued run that is layout before a number:
    three dashes, or dots that weigh three (an ellipsis weighs three; a leader folds from four, but a run of
    three dots is no more a decimal point than a longer one: `...2 000` is the number `2 000` after dots, not
    `.2 000`). No sign or decimal point is taken from it (`normalize._leader_run_sp`)."""
    c = u[i]
    if i + 1 >= len(u) or not _is_digit(u[i + 1]):
        return False  # only the last character of a run, before a digit, can end one: no scan back otherwise
    if c in _LEADER_DASHES:
        run, family = 0, _LEADER_DASHES
    elif c in _LEADER_DOTS or c in _LEAD_DOTS:
        run, family = 0, _LEADER_DOTS
    else:
        return False
    k = i
    while k >= 0 and (u[k] in family or (family is _LEADER_DOTS and u[k] in _LEAD_DOTS)):
        run += 3 if u[k] == "\u2026" else 1
        k -= 1
    return run >= 3


def _spec_sign_ok(u: str, j: int) -> bool:
    """ a dash glued to a number is a sign after the start, a space, an opening bracket, an
    operator or punctuation, not directly after a letter or digit, a dot that follows a digit, or a percent
    sign; a closing bracket that ends a numeric group (`(3)`) ends a value, so the dash after it is binary."""
    p = u[j]
    if p.isspace() or p == SOFT_BREAK:
        return True
    if p in ")]}":
        k = j - 1
        while k >= 0 and (u[k].isdigit() or u[k] in " \u00a0.,+-\u2212%％"):
            k -= 1
        if p == "]" and k >= 0 and u[k] == "[" and (m := _FOOTNOTE_ANY.match(u, k)) and m.end() == j + 1:
            # the `]` that closes a citation Mark is punctuation: a dash after it is a sign
            return True
        return not (
            k >= 0 and u[k] == {")": "(", "]": "[", "}": "{"}[p] and any(x.isdigit() for x in u[k + 1 : j])
        )
    if p == "." and j >= 1 and _is_digit(u[j - 1]):
        return False
    if p in _PERCENT:
        return False
    cat = unicodedata.category(p)
    if cat[0] == "L" and script_class(p) != SPACED:
        # after a letter of an unspaced script (Han, kana, Hangul, Thai, ...) the dash is a sign
        return True
    return cat.startswith("P") or cat == "Sm" or p in "x\u00d7X" and _number_before_operator(u, j, True, True)


def _blank_before_binary_pm(u: str, i: int) -> bool:
    """Number-notation law N1: a `±` whose figure follows glued and whose left operand is a number past a
    blank (`2.14 ±0.14`) is the binary operator, as with no blank (`2.14±0.14`) or a blank on both sides:
    the blank before it is typography, never the gap of a signed number."""
    if u[i] != "±" or i + 1 >= len(u) or not _is_digit(u[i + 1]):
        return False
    k = i - 1
    while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
        k -= 1
    return 0 <= k < i - 1 and (_is_digit(u[k]) or u[k] in _PERCENT)


def _spaced_sign(u: str, i: int, dot: bool, in_cell: bool = False, separator: bool = False) -> bool:
    """SS1: the sign at `u[i]` is followed by exactly one blank and a number, and has no left operand: the
    nearest non-blank before it is the start of the line, an opening bracket, `,` `;` `:` `=`, or a Word (not
    a unit that stands after a number)."""
    n = len(u)
    if u[i] == "\u00b1":
        k = i - 1
        while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
            k -= 1
        if k >= 0 and u[k].isalnum():
            # a spaced plus-minus after a Word or a Number is a Sym of its own (`x \u00b1 5.88`, `34.8
            # \u00b1 2.6`); with no left operand it is a Sign (SS1)
            return False
    if not (
        i + 2 < n and u[i + 1] in _SPACE_BEFORE_UNIT
        and (
            _is_digit(u[i + 2]) or unicodedata.category(u[i + 2]) == "Sc"
            or (dot and u[i + 2] in _LEAD_DOTS and i + 3 < n and _is_digit(u[i + 3]))
        )
    ):
        return False
    j = i - 1
    while j >= 0 and (u[j].isspace() or u[j] in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)):
        j -= 1
    # (amends SS1): a separator hyphen with a blank on both sides, after a Word or a Number, is a
    # separator
    if (
        separator and u[i] in _SEPARATOR_HYPHENS and 0 <= j < i - 1 and u[i - 1] in _SPACE_BEFORE_UNIT
        and (u[j].isalnum() or u[j] in "%\u2030％")
    ):
        return False
    if j < 0:
        # the start of a line: a bare hyphen there is a list marker (`- 12`; in a table cell it is a sign),
        # the other signs are signs
        return in_cell or u[i] != "-"
    p = u[j]
    if p in "([{,;:=\uff08\uff1a\uff1b\uff0c":
        return True
    if not (_is_letter(p) and script_class(p) == SPACED):
        return False
    e = j + 1
    while j >= 0 and _is_letter(u[j]) and script_class(u[j]) == SPACED:
        j -= 1
    k = j
    while k >= 0 and (u[k].isspace() or u[k] in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)):
        k -= 1
    bound = k >= 0 and (_is_digit(u[k]) or u[k] in "%\u2030％") and u[j + 1 : e] in QTY_SUFFIX
    return not bound  # a unit after a number is the left operand; any other word is not


def _word_after(u: str, k: int) -> bool:
    return k < len(u) and (u[k].isalnum() or u[k] == "_")


def _digit_after_code(u: str, k: int, dot: bool) -> bool:
    """Whether a number starts at `u[k]` after an ISO code ends there, one blank allowed (a sign: `USD-5`,
    `USD 5`)."""
    n = len(u)
    if k < n and u[k] in _SPACE_BEFORE_UNIT:
        k += 1
    if k < n and u[k] in _SIGNS and k + 1 < n:
        k += 1
        if k + 1 < n and u[k] in _SPACE_BEFORE_UNIT and _is_digit(u[k + 1]):
            k += 1  # SS1b: `USD − 5`, the blank after the sign
    return k < n and (_is_digit(u[k]) or (dot and u[k] in _LEAD_DOTS and k + 1 < n and _is_digit(u[k + 1])))


def _spec_spaced_end(u: str, j: int) -> int | None:
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and u[j + 1] in _PERCENT:
        return j + 2
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and unicodedata.category(u[j + 1]) == "Sc":
        after = u[j + 2 : j + 3]
        spaced = after in _SPACE_BEFORE_UNIT
        if spaced:
            after = u[j + 3 : j + 4]
        if not (after and (_is_digit(after) or after in _SIGNS or after in _LEAD_DOTS)):
            # one blank and a currency sign after a number (`45 $`), unless a digit, dot or
            # sign follows (a letter does not stop it: `2020 $n`)
            return j + 2
    code = u[j + 1 : j + 4]
    if j + 3 < len(u) and u[j] in _SPACE_BEFORE_UNIT and code in quantity.ISO4217 and code.isupper():
        e = j + 4
        # past invisible format characters: `EUR<ZWSP>OPE` is a word
        if not _glues_or_underscore(u[_visible(u, e) : _visible(u, e) + 1]):
            after = u[e : e + 1]
            if after in _SPACE_BEFORE_UNIT:
                after = u[e + 1 : e + 2]
            if not (after and (_is_digit(after) or after in _SIGNS or after in _LEAD_DOTS)):
                # an ISO 4217 code, a whole word, one blank after a number binds as the symbol
                # does 
                return e
    return quantity.spaced_end(u, j)


def _spaced_unit_end(u: str, j: int) -> int | None:
    """Where a unit or percent sign written after one space (or no-break space) at `u[j]` ends, or None:
    `%`, `‰`, and a unit of the glued table of two letters or more that is no ordinary word (`kg`, `°C`)."""
    n = len(u)
    if j + 1 >= n or u[j] not in _SPACE_BEFORE_UNIT:
        return None
    at = j + 1
    if u[at] in _PERCENT:
        return at + 1
    for s in _SUFFIX_BY_LENGTH:
        if len(s) >= 2 and s not in _AMBIGUOUS_UNITS and u.startswith(s, at):
            e = at + len(s)
            if not (e < n and _glues(u[e])):
                return e
    return None


def _number_before_operator(u: str, j: int, spec: bool = False, exponent: bool = False) -> bool:
    """Whether the `x` at `u[j]` stands after a whole number (spaces between allowed, or a `)` that
    closes one): `3.2x`, `3 x`, `(3)x`; not after a digit that ends an identifier (`abc1x`, `a_1x`)."""
    k = j - 1
    while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
        k -= 1
    if k >= 1 and u[k] == ")":  # `(3)x`, `( 3 )x`: a group of one number that no name or digit stands before
        close = k
        k -= 1
        while k >= 0 and (u[k] in _SPACE_BEFORE_UNIT or _is_digit(u[k]) or u[k] in ".,"):
            k -= 1
        if k < 0 or u[k] != "(" or not any(_is_digit(x) for x in u[k + 1 : close]):
            return False
        k -= 1
        return not (k >= 0 and (_is_letter(u[k]) or _is_digit(u[k]) or u[k] == "_"))
    if k < 0 or not _is_digit(u[k]):
        return False
    while k >= 0 and (_is_digit(u[k]) or u[k] in ".,"):
        k -= 1
    if spec and k >= 0 and u[k] in "xX\u00d7\u0445\u0425":
        return _number_before_operator(u, k, spec)  # `3.2x1.5x-1`: the first x is an operator too
    if exponent and k >= 1 and (u[k] in _MINUS or u[k] == _SUP_MINUS) and _is_letter(u[k - 1]):
        # the digits are the exponent of the unit before (`x-1 x-1`), no number stands before this x
        return False
    return not (k >= 0 and (_is_letter(u[k]) or u[k] == "_"))


def _unit_exponent_dash(u: str, i: int, cut: bool = False, glyph: bool = False) -> bool:
    """Whether the minus at `u[i]` is the dash of a unit exponent: directly after a unit word (after a number
    too: `24 h-1`, as the superscript form `24 h⁻¹` reads), perhaps with a `{` (or `^{`) between (`kg{-1}`,
    `kg^{-1}`). A space before the dash keeps it a sign (`dm -3` beside `dm$^{-3}$`)."""
    j = i - 1
    while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
        j -= 1
    if j >= 0 and u[j] == "{":
        j -= 1
        if j >= 0 and u[j] == "^":
            j -= 1
    end = j + 1
    while j >= 0 and u[j].isalpha() and script_class(u[j]) == SPACED:
        j -= 1
    word = u[j + 1 : end]
    if word not in QTY_SUFFIX or word == "in":  # "in -5" is a word and a number
        return False
    d = j
    while d >= 0 and _is_digit(u[d]):
        d -= 1
    if d < j and d >= 0 and u[d].isalpha():
        # the letters follow the digits of a code (`X9kg-3`, `H2a-24`, `B5s-7`): a word's tail, not a unit
        return False
    m = i + 1
    while m < len(u) and _is_digit(u[m]):
        m += 1
    if m > i + 1 and m < len(u) and u[m].isalpha() and script_class(u[m]) == SPACED:
        w = m
        while w < len(u) and u[w].isalpha() and script_class(u[w]) == SPACED:
            w += 1
        if u[m:w] in QTY_SUFFIX and not (w < len(u) and (u[w] in _MINUS or u[w] == SUP_OPEN)):
            # rule D: unit letters right after the exponent digit make the token a code (`PL-8W`), unless a
            # unit with its own exponent follows (`M-1s-1`); other letters (`kg-1st`) leave a Word with no
            # exponent
            return False
    if len(word) == 1:
        # a one-letter unit symbol is also the letter of a code (`F-16`, `B-7`, `model m-3`): an explicit
        # superscript is always its exponent; a dash is one only when a number or another unit stands before
        # the symbol (a space, `·`, `⋅`, `×` or `/` between) and the exponent is one digit (`W·K-1`, `5 m-3`);
        # the unit that follows the exponent glued to it (`M-1s-1`) says the same
        if u[i - 1] == SUP_OPEN or glyph:  # `glyph`: the dash was printed as a raised minus (`s⁻¹`)
            return True
        m = i + 1
        while m < len(u) and (_is_digit(u[m]) or u[m] in _SUP_DIGITS):
            m += 1
        if m - (i + 1) != 1:
            return False
        s0 = m
        while s0 < len(u) and u[s0] in _UNIT_SEPARATORS:
            s0 += 1
        w = s0
        while w < len(u) and u[w].isalpha() and script_class(u[w]) == SPACED:
            w += 1
        own = w < len(u) and (u[w] in _MINUS or u[w] == SUP_OPEN)
        if w > s0 and u[s0:w] in QTY_SUFFIX and u[s0:w] != "in" and own:
            return True  # a chain of units, each with its own exponent (`M-1s-1`, `M-1 s-1`, `M-1/s-1`)
        k = j
        while k >= 0 and u[k] in _UNIT_SEPARATORS:
            k -= 1
        if k < 0:
            return cut  # the start of a cut stretch: what stood before is unknown
        # U2: `10⁵·K-1`: a number with a superscript exponent stands before the symbol
        if _is_digit(u[k]) or u[k] in _SUP_DIGITS:
            d = k
            while d >= 0 and (_is_digit(u[d]) or u[d] in _SUP_DIGITS):
                d -= 1
            if (
                d >= 1 and (u[d] in _MINUS or u[d] == _SUP_MINUS)
                and (u[d - 1].isalpha() or u[d - 1] in (SUP_OPEN, SUP_CLOSE)) and k != j
                and word in ("x", "X")
            ):
                # the digit is the exponent of the unit before (`x-1 x-1`): no number stands before this
                # symbol
                return False
            return True
        if k == j:
            return False
        e = k + 1
        while k >= 0 and u[k].isalpha() and script_class(u[k]) == SPACED:
            k -= 1
        before = u[k + 1 : e]
        if before in quantity.RESERVED and word in quantity.RESERVED and not u[e : j + 1].strip(" \u00a0"):
            # two reserved units joined by a space and no number: `W K-1` is a Code, not a
            # chain
            return False
        return before in QTY_SUFFIX and before != "in"
    return True


_UNIT_SEPARATORS = frozenset(" \u00a0·⋅×/")


def _visible(u: str, k: int) -> int:
    """The index of the first character at or after `k` that is not an invisible format character (zero-width
    space, soft hyphen, BOM): the scorer strips those, so what stands past them is what the letters before
    them glue to."""
    while k < len(u) and unicodedata.category(u[k]) == "Cf":
        k += 1
    return k


def _unit_characters() -> dict[int, str]:
    """A compatibility character of a unit (`℃`, `Ω`, `K`, `㎏`, `µ`) is its NFKC spelling at
    every point."""
    table = {}
    for cp in (0xB5, 0x2103, 0x2109, 0x2126, 0x212A, 0x212B, *range(0x3371, 0x33E0)):
        k = unicodedata.normalize("NFKC", chr(cp))
        if k != chr(cp) and all(c.isalnum() or c in "\u00b0%/" for c in k):
            table[cp] = k
    return table


# + U+FF64 is U+3001 (NFKC); + `㎡` is `m²`
_UNIT_CHARACTERS = _unit_characters() | {0xFF64: "\u3001"} | _SQUARED_UNITS
