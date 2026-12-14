"""The reader's quantity scanner: where a number, its sign, its unit and its exponent begin and end."""

import re
import unicodedata

import regex

from .tags import SOFT_BREAK, SUP_CLOSE, SUP_OPEN
from .charscripts import (
    SPACED,
    digit_zero,
    glues,
    is_digit,
    is_letter,
    is_zero_digit,
    script_class,
)
from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    ASCII_CLOSERS,
    ELLIPSIS,
    ARITHMETIC_SIGNS,
    CURRENCY_SIGNS,
    DASH_FAMILY,
    DECIMAL_POINTS,
    DIGIT_MARKS,
    FOOTNOTE_MARKS,
    FULLWIDTH_CLOSERS,
    GROUP_MARKS,
    GROUP_SPACES,
    HYPHENS,
    LEADER_DOTS,
    MINUS_SIGNS,
    PER_MILLE,
    PERCENT_SIGNS,
    PLUS_MINUS_SIGNS,
    RAISED_DOTS,
    SIGNS,
    SIGN_BEFORE,
    SIGN_BEFORE_OPENERS,
    SIGN_SCRIPT_FORMS,
    SUPERSCRIPT_DIGITS,
    THIN_SPACES,
    TIMES_LETTERS,
)


# docs/scoring/reader.md:170: "a standalone number|1 to 3 trailing letters in any script"
MAX_TRAILING_UNIT_LETTERS = 3


def is_short_letter_run(text: str) -> bool:
    """Whether `text` is 1 to `MAX_TRAILING_UNIT_LETTERS` base letters (with optional combining marks) in ANY
    script (docs/scoring/reader.md:170)."""
    if not text:
        return False
    n_letters = 0
    for ch in text:
        cat = unicodedata.category(ch)[0]
        if cat == "L":
            n_letters += 1
            if n_letters > MAX_TRAILING_UNIT_LETTERS:
                return False
        elif cat != "M":
            return False
    return 1 <= n_letters <= MAX_TRAILING_UNIT_LETTERS


SIGNS_SET = frozenset(SIGNS)


_MINUS = frozenset(MINUS_SIGNS)


_PERCENT = frozenset(PERCENT_SIGNS + PER_MILLE)


_THIN = frozenset(THIN_SPACES)


_RAISED_DOTS = frozenset(RAISED_DOTS)
_CLOSERS = frozenset(
    ASCII_CLOSERS + FULLWIDTH_CLOSERS
)  # the full-width closers fold to the ASCII ones (NFKC)


_LEAD_DOTS = frozenset(DECIMAL_POINTS)  # DOT in decimal position, a leading one too


_DECIMAL_POINTS = frozenset(
    DECIMAL_POINTS + DIGIT_MARKS
)  # between two digits; decimal-point and group variants


SUP_DIGITS = {c: str(i) for i, c in enumerate(SUPERSCRIPT_DIGITS)}


SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]


SUP_GLYPH_CHARS = frozenset(SIGN_SCRIPT_FORMS["-"][0] + SUPERSCRIPT_DIGITS)


# the squared and cubed unit symbols read as unit + Exponent (`㎡` is `m²`), not as NFKC's `m2`
_SQUARED_UNITS = {
    ord(k): v
    for k, v in {
        "㎡": "m²",
        "㎥": "m³",
        "㎠": "cm²",
        "㎢": "km²",
        "㎟": "mm²",
        "㎦": "km³",
        "㎤": "cm³",
        "㎣": "mm³",
    }.items()
}


# A character that, directly before a sign, makes it a sign: a start of line, space, opening bracket, "=", an
# operator or a CJK character. After a letter or a digit with no space a sign is a `Sym`.
_SIGN_BEFORE = frozenset(SIGN_BEFORE)


_FOOTNOTE_BRACKET = regex.compile(r"\[\^\s*\w{1,3}\s*\]|\[\s*\d{1,3}\s*\]")


_FOOTNOTE_LIST = regex.compile(
    rf"\[\s*\d{{1,3}}(?:\s*[{re.escape(',;' + DASH_FAMILY)}]\s*\d{{1,3}})+\s*\]"
)  # `[12, 13]`, `[3-5]`


_FOOTNOTE_ANY = regex.compile(_FOOTNOTE_BRACKET.pattern + "|" + _FOOTNOTE_LIST.pattern)


# the footnote marks of the reading in which a digit run has no limit (`marks_any`; a page is read in it
# beside the reading with a mark of at most three digits):
# a raised run of any length and content (digits, letters, symbols), `[12345]`, `[12, 13, 14, 15]`
_FOOTNOTE_ANY_LENGTH = regex.compile(
    rf"\[\^\s*\w{{1,3}}\s*\]|\[\s*\d+\s*\]|\[\s*\d+(?:\s*[{re.escape(',;' + DASH_FAMILY)}]\s*\d+)+\s*\]"
)


_SUP_MARK_ANY = regex.compile(rf"{SUP_OPEN}[^{SUP_OPEN}{SUP_CLOSE}]+{SUP_CLOSE}")


_SUP_MARK = regex.compile(rf"{SUP_OPEN}\s*(?:\d{{1,3}}|[{re.escape(FOOTNOTE_MARKS)}]{{1,3}})\s*{SUP_CLOSE}")


_SUP_EXPONENT = regex.compile(rf"{SUP_OPEN}\s*([{re.escape(MINUS_SIGNS)}]?\d+)\s*{SUP_CLOSE}")


_COMPAT_CURRENCY = frozenset(CURRENCY_SIGNS)


def _canon_digit(ch: str) -> str:
    return "0123456789"[ord(ch) - 0xFF10] if "０" <= ch <= "９" else ch


_NBSP = "\u00a0"
_DOUBLE_BLANK = regex.compile(rf"{_NBSP} | {_NBSP}")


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
                "^"
                + ("-" if body[:1] in _MINUS else "")
                + "".join(map(_canon_digit, body.lstrip(MINUS_SIGNS)))
            )
            i = j + 1
            continue
        if c in SUP_DIGITS or c == SUP_MINUS:
            j = i
            while j < n and (text[j] in SUP_DIGITS or (j == i and text[j] == SUP_MINUS)):
                j += 1
            out.append(
                "^"
                + ("-" if c == SUP_MINUS else "")
                + "".join(SUP_DIGITS[x] for x in text[i:j] if x in SUP_DIGITS)
            )
            i = j
            continue
        if c.isspace():
            # the gap of a spaced sign; a grouping space is content
            if "".join(out) in ("-", "+") or "".join(out) in PLUS_MINUS_SIGNS:
                i += 1
                continue
            out.append(c)
            i += 1
            continue
        if c in _MINUS:
            out.append("-")
        elif c == "\uff0b":
            out.append("+")
        elif c == "％":
            out.append("%")
        elif c in _COMPAT_CURRENCY:
            out.append(unicodedata.normalize("NFKC", c))  # `￥` is `¥`, `＄` is `$`, `￡` is `£` (NFKC)
        elif c in DECIMAL_POINTS:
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
    if i >= n or not is_digit(u[i]):
        return i
    zero, j = digit_zero(u[i]), i + 1
    while j < n and is_digit(u[j]) and digit_zero(u[j]) == zero:
        j += 1
    return j


_DATE = re.compile(
    r"(?:(?P<a>\d{1,2})(?P<s>[/.\-])(?P<b>\d{1,2})(?P=s)(?P<y>\d{2,4})|(?P<y1>\d{4})(?P<s1>[/.\-])(?P<c>\d{1,2})(?P=s1)(?P<d>\d{1,2}))"
)


def _date_fields(m) -> bool:
    """a date has a month of 1-12 and a day of 1-31 (either order, no calendar check) and a
    year of two to four digits (exactly four when it comes first); both separators are one of `/`, `-`,
    `.`."""
    if m["y1"]:
        x, y = int(m["c"]), int(m["d"])
    else:
        x, y = int(m["a"]), int(m["b"])
    return (1 <= x <= 12 and 1 <= y <= 31) or (1 <= x <= 31 and 1 <= y <= 12)


# a decimal point, or a decimal comma (not a thousands comma: exactly three digits after it, unless the
# integer part is a single zero digit of its script, e.g. `0,250` or `٠,٢٥٠`)
_DECIMAL = regex.compile(rf"\d[.{APOSTROPHE_GROUP_MARKS}]\d|\d,(?:\d{{1,2}}|\d{{4,}})(?!\d)")


def _has_decimal(s: str) -> bool:
    """Whether `s` carries a decimal point or decimal comma (including leading-zero `0,ddd` in any digit
    script)."""
    if _DECIMAL.search(s):
        return True
    for k, ch in enumerate(s):
        if (
            ch == ","
            and k > 0
            and is_zero_digit(s[k - 1])
            and (k < 2 or not is_digit(s[k - 2]))
            and k + 1 < len(s)
            and is_digit(s[k + 1])
        ):
            return True
    return False


def _decimal_slash(u, i, j, dot, sup_exponent, spaced_suffix, spaced_unit, spec) -> bool:
    """Whether the slash at `u[j]` stands between two numbers of which one is written with a decimal point or
    comma (`0.23/0.14`, `0,250/10`, `1.5/2`)."""
    r, _ = _qty_one(u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True)
    if r is None:
        return False
    return _has_decimal(u[i:j]) or _has_decimal(u[j + 1 : r])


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
        spec and not exponent and i >= 2 and u[i - 1] in _MINUS and is_letter(u[i - 2]) and u[i] != u[i - 1]
    )
    j, core = _qty_one(
        u,
        i,
        sign_ok,
        sup_exponent,
        spaced_ok,
        dot,
        spaced_suffix,
        exponent,
        spaced_unit,
        spec,
    )
    if j is None:
        return None, core
    if (
        code_tail
        and j > core
        and regex.fullmatch(
            rf"[{GROUP_SPACES}]\p{{L}}[{re.escape(SUPERSCRIPT_DIGITS)}{SUP_MINUS}]+", u[core:j]
        )
    ):
        # H2: a one-letter unit with an exponent glyph after the digits of a code is no unit of them (`Q-3
        # m²`); a multi-letter one binds (W6: `RNA-400 mL`)
        j, core = _qty_one(u, i, sign_ok, sup_exponent, spaced_ok, dot, spaced_suffix, exponent, False, spec)
        if j is None:
            return None, core
    n = len(u)
    if (
        slash_bounds
        and j < n
        and u[j] in "/\u2044"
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
            u,
            j + 1,
            False,
            sup_exponent,
            False,
            dot,
            spaced_suffix,
            False,
            spaced_unit,
            spec,
            True,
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
    """Phase 1 of `_qty_one`: where the number of the quantity starting at `i` begins, after its sign,
    currency sign (Unicode Sc) and a leading dot; None when a sign is there that may not start a quantity."""
    n, j = len(u), i
    if j < n and u[j] in SIGNS_SET:
        if not sign_ok:
            return None
        j += 1
        if j < n and u[j].isspace() and spaced_ok:
            k = j
            while k < n and u[k].isspace():
                k += 1
            if k < n and (
                is_digit(u[k])
                or unicodedata.category(u[k]) == "Sc"
                or (dot and u[k] in _LEAD_DOTS and k + 1 < n and is_digit(u[k + 1]))
            ):
                j = k
    if j < n and unicodedata.category(u[j]) == "Sc":
        j += 1
        if (
            spaced_unit
            and j + 1 < n
            and u[j] in _SPACE_BEFORE_UNIT
            and (
                is_digit(u[j + 1])
                or (dot and u[j + 1] in _LEAD_DOTS and j + 2 < n and is_digit(u[j + 2]))
                or (spec and u[j + 1] in SIGNS_SET and j + 2 < n and is_digit(u[j + 2]))
                # SS1b: `$ − 5`
                or (
                    spec
                    and u[j + 1] in SIGNS_SET
                    and j + 3 < n
                    and u[j + 2] in _SPACE_BEFORE_UNIT
                    and is_digit(u[j + 3])
                )
            )
        ):
            # `$ 45`, `$ .5`, `$ -5`: one space between a currency sign and its number (signed or not) is
            # inside the quantity
            j += 1
    if (
        j > i
        and j < n
        and u[j] in SIGNS_SET
        and u[j - 1] not in SIGNS_SET
        and j + 1 < n
        and is_digit(u[j + 1])
    ):
        j += 1  # a sign after the currency sign: `$-5` is the quantity `-$5`
    elif (
        spec
        and j > i
        and j + 2 < n
        and u[j] in SIGNS_SET
        and u[j - 1] not in SIGNS_SET
        and u[j + 1] in _SPACE_BEFORE_UNIT
        and is_digit(u[j + 2])
    ):
        # SS1b: a sign, one blank and the number after a currency sign: `$ − 5`
        j += 2
    if dot and j + 1 < n and u[j] in _LEAD_DOTS and is_digit(u[j + 1]):
        j += 1  # a leading-dot decimal: `.5`
    return j


def _qty_date(u: str, i: int, j: int, spec: bool, second: bool) -> int | None:
    """Phase 2 of `_qty_one`: the end of a protected date at `j` when nothing was consumed before it
    (`j == i`), else None. The second part of a fraction is no date."""
    if spec and j == i and not second:
        m = _DATE.match(u, j)
        if m and _date_fields(m) and not (m.end() < len(u) and glues(u[m.end()])):
            return m.end()
    return None


def _qty_digits(u: str, j: int, spec: bool) -> int | None:
    """Phase 3 of `_qty_one`: the end of the digits of one script starting at `j` with their group and decimal
    separators; None when there are no digits."""
    n = len(u)
    d = _digit_run(u, j)
    if d == j:
        return None
    zero = digit_zero(u[j])
    first_len = d - j
    j = d
    seen_point = False
    while (
        j + 1 < n
        and (u[j] in _DECIMAL_POINTS or u[j] in _THIN or (spec and u[j] == "\u2019"))
        and is_digit(u[j + 1])
        and digit_zero(u[j + 1]) == zero
    ):
        if spec:
            if u[j] == "," and seen_point:
                # a comma after a decimal point separates two numbers (`12.5,3`, `1.066,50`)
                break
        elif u[j] == "," and _digit_run(u, j + 1) - (j + 1) >= 4:
            break  # a comma before four digits or more is no number separator (`7,2016`): punctuation
        seen_point |= u[j] in _DECIMAL_POINTS and u[j] != ","
        if spec and u[j] in APOSTROPHE_GROUP_MARKS and (first_len > 3 or _digit_run(u, j + 1) - (j + 1) != 3):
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
        if k < n and u[k] in ARITHMETIC_SIGNS:
            k += 1
        e = _digit_run(u, k)
        if e > k:
            j = e
    elif sup_exponent and j < n and u[j] == SUP_OPEN and (m := _SUP_EXPONENT.match(u, j)):
        j = m.end()
    elif sup_exponent and j < n and (u[j] in SUP_DIGITS or u[j] == SUP_MINUS):
        k = j + 1 if u[j] == SUP_MINUS else j
        e = k
        while e < n and u[e] in SUP_DIGITS:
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
    """Phase 5 of `_qty_one`: the end of the quantity after its trailing symbol (`%`, `‰`, or Unicode `Sc`
    currency sign, glued or after one space)."""
    n = len(u)
    if exponent and j < n and u[j] == SUP_CLOSE:
        return j, True  # the end of a superscript exponent: what follows is the next unit
    if j < n and (
        u[j] in _PERCENT
        or (unicodedata.category(u[j]) == "Sc" and not (spec and _digit_after_symbol(u, j + 1, dot)))
    ):
        j += 1
    elif spaced_unit and (e := _spec_spaced_end(u, j)) is not None:
        j = e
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
    if spec and j == core and j + 1 < n and u[j] in TIMES_LETTERS and _operand_start(u, j + 1, dot):
        # `3x4` is two numbers and an operator, but `0x1F` (hex: digits glued to a non-operator letter)
        # is a Word.
        op_d = _digit_run(u, j + 1 + (1 if u[j + 1] in SIGNS_SET else 0))
        if not (
            u[j] in "xX"
            and j == i + 1
            and u[i] == "0"
            and op_d < n
            and is_letter(u[op_d])
            and script_class(u[op_d]) == SPACED
            and u[op_d] not in TIMES_LETTERS
        ):
            return j, core  # `3x4` is two numbers and an operator
    if exponent and j == core and core == i + 1 and j + 1 < n and is_letter(u[j]) and u[j + 1] in _MINUS:
        return core, core  # exponent of a unit (`M-1s-1`): trailing unit letter starts the next unit+exponent
    if j == core and j < n and glues(u[j]) and not (script_class(u[j]) != SPACED and is_letter(u[j])):
        return None, core  # letters, digits or marks glued on: a Word
    return j, core


_SEPARATOR_HYPHENS = frozenset(HYPHENS)


# W2a: a source newline reads as a Space in the Quantity scan
_SPACE_BEFORE_UNIT = frozenset(GROUP_SPACES + SOFT_BREAK)


def _operand_start(u: str, k: int, dot: bool) -> bool:
    """Whether a numeric operand starts at `u[k]`: a digit, a sign and a digit, or a leading dot and a
    digit."""
    n = len(u)
    if k < n and u[k] in SIGNS_SET:
        k += 1
    if k < n and u[k] in _LEAD_DOTS and dot:
        k += 1
    return k < n and is_digit(u[k])


_LEADER_DASHES = frozenset(DASH_FAMILY)


_LEADER_DOTS = frozenset(LEADER_DOTS + ELLIPSIS)


def _ends_leader_run(u: str, i: int) -> bool:
    """Whether the dash or dot at `u[i]` is the last character of a glued run that is layout before a number:
    three dashes, or dots that weigh three (an ellipsis weighs three; a leader folds from four, but a run of
    three dots is no more a decimal point than a longer one: `...2 000` is the number `2 000` after dots, not
    `.2 000`). No sign or decimal point is taken from it (`fold.leaders_sp`)."""
    c = u[i]
    if i + 1 >= len(u) or not is_digit(u[i + 1]):
        return False  # only the last character of a run, before a digit, can end one: no scan back otherwise
    if c in _LEADER_DASHES:
        run, family = 0, _LEADER_DASHES
    elif c in _LEADER_DOTS or c in _LEAD_DOTS:
        run, family = 0, _LEADER_DOTS
    else:
        return False
    k = i
    while k >= 0 and (u[k] in family or (family is _LEADER_DOTS and u[k] in _LEAD_DOTS)):
        run += 3 if u[k] == ELLIPSIS else 1
        k -= 1
    return run >= 3


def _spec_sign_ok(u: str, j: int) -> bool:
    """a dash glued to a number is a sign after the start, a space, an opening bracket, an
    operator or punctuation, not directly after a letter or digit, a dot that follows a digit, or a percent
    sign; a closing bracket that ends a numeric group (`(3)`) ends a value, so the dash after it is binary."""
    p = u[j]
    if p.isspace() or p == SOFT_BREAK:
        return True
    if p in ")]}":
        k = j - 1
        while k >= 0 and (
            u[k].isdigit() or u[k] in GROUP_SPACES + GROUP_MARKS + ARITHMETIC_SIGNS + PERCENT_SIGNS
        ):
            k -= 1
        if p == "]" and k >= 0 and u[k] == "[" and (m := _FOOTNOTE_ANY.match(u, k)) and m.end() == j + 1:
            # the `]` that closes a citation Mark is punctuation: a dash after it is a sign
            return True
        return not (
            k >= 0 and u[k] == {")": "(", "]": "[", "}": "{"}[p] and any(x.isdigit() for x in u[k + 1 : j])
        )
    if p == "." and j >= 1 and is_digit(u[j - 1]):
        return False
    if p in _PERCENT:
        return False
    cat = unicodedata.category(p)
    if cat[0] == "L" and script_class(p) != SPACED:
        # after a letter of an unspaced script (Han, kana, Hangul, Thai, ...) the dash is a sign
        return True
    return (
        cat.startswith("P") or cat == "Sm" or p in TIMES_LETTERS and _number_before_operator(u, j, True, True)
    )


def _blank_before_binary_pm(u: str, i: int) -> bool:
    """Number-notation law N1: a `±` whose figure follows glued and whose left operand is a number past a
    blank (`2.14 ±0.14`) is the binary operator, as with no blank (`2.14±0.14`) or a blank on both sides:
    the blank before it is typography, never the gap of a signed number."""
    if u[i] != "±" or i + 1 >= len(u) or not is_digit(u[i + 1]):
        return False
    k = i - 1
    while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
        k -= 1
    return 0 <= k < i - 1 and (is_digit(u[k]) or u[k] in _PERCENT)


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
        i + 2 < n
        and u[i + 1] in _SPACE_BEFORE_UNIT
        and (
            is_digit(u[i + 2])
            or unicodedata.category(u[i + 2]) == "Sc"
            or (dot and u[i + 2] in _LEAD_DOTS and i + 3 < n and is_digit(u[i + 3]))
        )
    ):
        return False
    j = i - 1
    while j >= 0 and (u[j].isspace() or u[j] in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)):
        j -= 1
    # (amends SS1): a separator hyphen with a blank on both sides, after a Word or a Number, is a
    # separator
    if (
        separator
        and u[i] in _SEPARATOR_HYPHENS
        and 0 <= j < i - 1
        and u[i - 1] in _SPACE_BEFORE_UNIT
        and (u[j].isalnum() or u[j] in _PERCENT)
    ):
        return False
    if j < 0:
        # the start of a line: a bare hyphen there is a list marker (`- 12`; in a table cell it is a sign),
        # the other signs are signs
        return in_cell or u[i] != "-"
    p = u[j]
    if p in SIGN_BEFORE_OPENERS:
        return True
    if not (is_letter(p) and script_class(p) == SPACED):
        return False
    e = j + 1
    while j >= 0 and is_letter(u[j]) and script_class(u[j]) == SPACED:
        j -= 1
    # only a short letter run glued to a preceding digit or percent (`10kg − 5`, `10% − 5`) is a left
    # operand; a spaced word like `to` in `− 42.0 to − 23.4` leaves the following minus a sign
    bound = j >= 0 and (is_digit(u[j]) or u[j] in _PERCENT) and is_short_letter_run(u[j + 1 : e])
    return not bound


def _digit_after_symbol(u: str, k: int, dot: bool) -> bool:
    """Whether a number starts at `u[k]` after a currency symbol ends there, one blank allowed."""
    n = len(u)
    if k < n and u[k] in _SPACE_BEFORE_UNIT:
        k += 1
    if k < n and u[k] in SIGNS_SET and k + 1 < n:
        k += 1
        if k + 1 < n and u[k] in _SPACE_BEFORE_UNIT and is_digit(u[k + 1]):
            k += 1
    return k < n and (is_digit(u[k]) or (dot and u[k] in _LEAD_DOTS and k + 1 < n and is_digit(u[k + 1])))


def _spec_spaced_end(u: str, j: int) -> int | None:
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and u[j + 1] in _PERCENT:
        return j + 2
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and unicodedata.category(u[j + 1]) == "Sc":
        after = u[j + 2 : j + 3]
        spaced = after in _SPACE_BEFORE_UNIT
        if spaced:
            after = u[j + 3 : j + 4]
        if not (after and (is_digit(after) or after in SIGNS_SET or after in _LEAD_DOTS)):
            # one blank and a currency sign after a number (`45 $`), unless a digit, dot or
            # sign follows (a letter does not stop it: `2020 $n`)
            return j + 2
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
        while k >= 0 and (u[k] in _SPACE_BEFORE_UNIT or is_digit(u[k]) or u[k] in GROUP_MARKS):
            k -= 1
        if k < 0 or u[k] != "(" or not any(is_digit(x) for x in u[k + 1 : close]):
            return False
        k -= 1
        return not (k >= 0 and (is_letter(u[k]) or is_digit(u[k]) or u[k] == "_"))
    if k < 0 or not is_digit(u[k]):
        return False
    while k >= 0 and (is_digit(u[k]) or u[k] in GROUP_MARKS):
        k -= 1
    if spec and k >= 0 and u[k] in TIMES_LETTERS:
        return _number_before_operator(u, k, spec)  # `3.2x1.5x-1`: the first x is an operator too
    if exponent and k >= 1 and (u[k] in _MINUS or u[k] == SUP_MINUS) and is_letter(u[k - 1]):
        # the digits are the exponent of the unit before (`x-1 x-1`), no number stands before this x
        return False
    return not (k >= 0 and (is_letter(u[k]) or u[k] == "_"))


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
UNIT_CHARACTERS = _unit_characters() | {0xFF64: "\u3001"} | _SQUARED_UNITS
