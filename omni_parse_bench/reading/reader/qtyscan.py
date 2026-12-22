"""The reader's quantity scanner: where a number, its sign, its unit and its exponent begin and end."""

from typing import NamedTuple

from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    ARITHMETIC_SIGNS,
    ASCII_CLOSERS,
    BREAK as BREAK_CHAR,
    CJK_MAGNITUDES,
    CLOSING_OR_PERCENT,
    CURRENCY_SIGNS,
    DASH_FAMILY,
    DECIMAL_AND_DIGIT_MARKS,
    DECIMAL_POINTS,
    DEGREE_SIGN,
    ELLIPSIS,
    EXPONENT_MARKERS,
    FULLWIDTH_DIGIT_HI,
    FULLWIDTH_DIGIT_LO,
    FULLWIDTH_PERCENT,
    FULLWIDTH_PLUS,
    GROUP_MARKS,
    GROUP_SPACES,
    HYPHENS,
    LEAD_DOTS,
    LEADER_DOTS,
    MINUS_SIGNS,
    OPEN_BRACKETS,
    PER_MILLE,
    PER_TEN_THOUSAND,
    PERCENT_SIGNS,
    PLUS_MINUS_SIGN,
    PLUS_MINUS_SIGNS,
    READER_ASCII_SIGNS,
    READER_DOUBLE_BLANK_RE,
    READER_INLINE_BLANKS,
    READER_SLASH_CHAIN_RE,
    SIGN_BEFORE_OPENERS,
    SIGNS,
    SLASHES,
    SUBSCRIPT_DIGITS,
    SUP_MINUS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_SIGNS,
    THIN_SPACES,
    TIMES_LETTERS,
    footnote_res,
    is_currency_symbol,
)

from .. import caps
from ..classes import (
    SPACED,
    digit_zero,
    glues,
    numeral_system_change,
    script_class,
)
from ..classes import (
    is_base_letter as is_letter,
)
from ..classes import (
    is_decimal_digit as is_digit,
)
from .tags import Scan, close_of, is_blank, is_close, is_open


def is_short_letter_run(text: str) -> bool:
    """Whether `text` is one or more base letters (with optional combining marks) in ANY script."""
    if not text:
        return False
    n_letters = 0
    for ch in text:
        cat = ucd.category(ch)[0]
        if cat == "L":
            n_letters += 1
        elif cat != "M":
            return False
    return n_letters >= 1


SIGNS_SET = frozenset(SIGNS)


_MINUS = frozenset(MINUS_SIGNS)


_PERCENT = frozenset(PERCENT_SIGNS + PER_MILLE + PER_TEN_THOUSAND)


_THIN = frozenset(THIN_SPACES)


def _is_qty_suffix_sym(ch: str) -> bool:
    """Whether `ch` is a trailing percent or currency symbol that glues onto a Quantity."""
    return len(ch) == 1 and (ch in _PERCENT or is_currency_symbol(ch))


def adjacent_glue(
    left_cls: str,
    left_canon: str,
    right_cls: str,
    right_canon: str,
    *,
    left_after_qty: bool = False,
    word_cls: str = "Word",
    qty_cls: str = "Qty",
    sym_cls: str = "Sym",
) -> bool:
    """One home for whether two adjacent tokens glue/re-tokenize if the blank between them is removed."""
    lch, rch = left_canon[-1:], right_canon[:1]
    if left_cls == word_cls and right_cls == word_cls:
        return script_class(lch) == SPACED and script_class(rch) == SPACED
    if left_cls == qty_cls and right_cls == qty_cls:
        if is_digit(lch) and is_digit(rch):
            return not numeral_system_change(lch, rch)
        return is_digit(rch) or ucd.isnumeric(rch)
    if left_cls == qty_cls and right_cls == word_cls:
        return script_class(rch) == SPACED
    if left_cls == word_cls and right_cls == qty_cls:
        return not is_currency_symbol(rch)
    if left_cls == sym_cls and right_cls == qty_cls:
        if left_canon in GROUP_MARKS and left_after_qty:
            return True
        return left_canon in SIGNS_SET or left_canon in GROUP_MARKS
    if left_cls == qty_cls and right_cls == sym_cls:
        return _is_qty_suffix_sym(right_canon) or right_canon in GROUP_MARKS
    return False


SUP_DIGITS = {c: str(i) for i, c in enumerate(SUPERSCRIPT_DIGITS)}
SCRIPT_RUN_CHARS = frozenset(SUPERSCRIPT_DIGITS + SUPERSCRIPT_SIGNS + SUBSCRIPT_DIGITS)


(
    FOOTNOTE_BRACKET,
    FOOTNOTE_ANY,
    FOOTNOTE_ANY_LENGTH,
    _SUP_MARK_BODY,
    _SUP_DIGITS_BODY,
) = footnote_res(caps.MARK_CHARS)


class Run(NamedTuple):
    """A raised or lowered run of a scanned line: where it ends (after its closing edge) and what it holds."""

    end: int
    body: str


def _sup_run(u: str, i: int) -> Run | None:
    """The raised or lowered run that opens at `i` of the scanned line `u`, else None."""
    if not is_open(u, i):
        return None
    close = close_of(u, i)
    return None if close < 0 else Run(close + 1, str(u[i + 1 : close]))


def sup_mark_any(u: str, i: int) -> Run | None:
    """A run of any content that opens at `i` (a footnote mark of any length)."""
    run = _sup_run(u, i)
    return run if run is not None and run.body else None


def sup_mark(u: str, i: int) -> Run | None:
    """A run of one to three digits, or of one to three footnote symbols, that opens at `i`."""
    run = _sup_run(u, i)
    return run if run is not None and _SUP_MARK_BODY.fullmatch(run.body) else None


def _sup_digits_only(u: str, i: int) -> Run | None:
    if (run := _sup_run(u, i)) is None:
        return None
    return run if _SUP_DIGITS_BODY.fullmatch(run.body) else None


_COMPAT_CURRENCY = frozenset(CURRENCY_SIGNS)


_PAIR = 2
_TRIPLE = 3


def _canon_digit(ch: str) -> str:
    return ucd.canon_digit(ch) if FULLWIDTH_DIGIT_LO <= ch <= FULLWIDTH_DIGIT_HI else ch


_DOUBLE_BLANK = READER_DOUBLE_BLANK_RE


def _one_blank(text: str) -> str:
    """`text` with a no-break space beside a plain space as the one blank, the flagged positions of a scanned
    line (its run edges and line breaks) kept."""
    if not isinstance(text, Scan):
        return _DOUBLE_BLANK.sub(" ", text)
    out: list[str] = []
    moved: dict[int, int] = {}  # position in `text` -> position in the result
    i = 0
    while i < len(text):
        pair = _DOUBLE_BLANK.match(text, i)
        moved[i] = len(out)
        out.append(" " if pair else text[i])
        i += 2 if pair else 1
    return Scan(
        "".join(out),
        frozenset(moved[k] for k in text.soft if k in moved),
        frozenset(moved[k] for k in text.opens if k in moved),
        frozenset(moved[k] for k in text.closes if k in moved),
    )


def qty_canon(text: str) -> str:
    """A quantity's spelling for comparison: both superscript forms of an exponent written `^`, full-width
    digits as ASCII, minus variants as "-", decimal-point variants as ".", the space of a spaced sign and the
    markers of a `<sup>` removed. Digit scripts, thousands separators and case are left as written:
    equality is by spelling, never by value."""
    out: list[str] = []
    text = _one_blank(text)  # a no-break space beside a plain space is the one blank
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        in_decimal = bool(out) and out[-1] == "."
        if is_open(text, i) and in_decimal and close_of(text, i) > i:
            # a raised run glued after a decimal point is a digit of that number, in the one glyph form
            j = close_of(text, i)
            digits = [int(_canon_digit(x)) for x in text[i + 1 : j] if ucd.isdigit(x)]
            out.append("".join(SUPERSCRIPT_DIGITS[d] for d in digits))
            i = j + 1
            continue
        if c in SUP_DIGITS and in_decimal:
            out.append(c)
            i += 1
            continue
        if is_open(text, i):
            j = close_of(text, i)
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
        if c in THIN_SPACES and out and is_digit(out[-1][-1:]) and i + 1 < n and is_digit(text[i + 1]):
            i += 1  # a narrow space between digits joins them: the number has the unspaced value
            continue
        if is_blank(c):
            # the gap of a spaced sign; a grouping space is content
            if "".join(out) in READER_ASCII_SIGNS or "".join(out) in PLUS_MINUS_SIGNS:
                i += 1
                continue
            r = i
            while r < n and is_blank(text[r]):
                r += 1
            if r < n and not is_digit(text[r]):
                # the gap before a unit, a percent or a currency sign: a run of blanks is one blank
                out.append(c)
                i = r
                continue
            out.append(c)
            i += 1
            continue
        if c in _MINUS:
            out.append("-")
        elif c == FULLWIDTH_PLUS:
            out.append("+")
        elif c == FULLWIDTH_PERCENT:
            out.append("%")
        elif c in _COMPAT_CURRENCY:
            out.append(ucd.normalize("NFKC", c))  # `￥` is `¥`, `＄` is `$`, `￡` is `£` (NFKC)
        elif c in DECIMAL_POINTS:
            out.append(".")
        elif (
            c in APOSTROPHE_GROUP_MARKS and out and ucd.isdigit(out[-1]) and ucd.isdigit(text[i + 1 : i + 2])
        ):
            out.append("'")  # inside a number any apostrophe group mark (' ’ ʼ) is the grouping apostrophe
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


# three or more integers joined by typed slashes: one atomic token, whatever the numbers
SLASH_CHAIN = READER_SLASH_CHAIN_RE


def _slash_between_numbers(u, i, j, dot, sup_exponent, spaced_suffix, spaced_unit, spec) -> bool:
    """Whether the slash at `u[j]` stands between two numbers (`0.23/0.14`, `1/2`): it bounds both (D2)."""
    r, _ = _qty_one(u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True)
    if r is None:
        return False
    return True


def _extend_slash_chain(
    u: str,
    j: int,
    core: int,
    sup_exponent: bool,
    dot: bool,
    spaced_suffix: bool,
    spaced_unit: bool,
    spec: bool,
) -> int | None:
    n = len(u)
    while j < n and u[j] in SLASHES:
        r, _ = _qty_one(
            u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True
        )
        if r is None:
            break
        j = r
        if spec:
            break
    return j


def qty_end(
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
    mk: list[frozenset[str]] | None = None,
) -> tuple[int | None, int]:
    """Where the quantity starting at `i` ends (see `_qty_one`), extended over a fraction chain `a/b/c`
    (iteratively: a long run of slashes must not recurse). With `slash_bounds` a slash between two numbers
    ends the quantity: it bounds both numbers as a space would (D2)."""
    code_tail = (
        spec
        and not exponent
        and i >= _PAIR
        and u[i - 1] in _MINUS
        and is_letter(u[i - _PAIR])
        and u[i] != u[i - 1]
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
        mk=mk,
    )
    if j is None:
        return None, core
    n = len(u)
    if (
        slash_bounds
        and j < n
        and u[j] in SLASHES
        and _slash_between_numbers(u, i, j, dot, sup_exponent, spaced_suffix, spaced_unit, spec)
    ):
        return j, core
    if spec and j != core:
        return j, core  # a fraction is one `a/b` of two bare numbers
    if code_tail:
        # the digits after the hyphen of a code are its tail (`a-800/50` is `a800/50` with a hyphen):
        # no fraction
        return j, core
    out = _extend_slash_chain(
        u, j, core, sup_exponent, dot, spaced_suffix, spaced_unit, spec
    )
    return out, core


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
        if j < n and is_blank(u[j]) and spaced_ok and not operand_before(u, i):
            # a sign with no operand on its left binds to the number after its blank (`- 5`, `(− 5)`); after a
            # word, a number or a closing bracket it is the binary operator (`x + 2`), its own symbol
            k = j
            while k < n and is_blank(u[k]):
                k += 1
            if k < n and (
                (is_digit(u[k]) and adjacent_glue("Sym", u[i], "Qty", u[k]))
                or is_currency_symbol(u[k])
                or (dot and u[k] in LEAD_DOTS and k + 1 < n and is_digit(u[k + 1]))
            ):
                j = k
    if j < n and is_currency_symbol(u[j]):
        j += 1
        if (
            spaced_unit
            and j + 1 < n
            and is_blank(u[j])
            and (
                is_digit(u[j + 1])
                or (dot and u[j + 1] in LEAD_DOTS and j + _PAIR < n and is_digit(u[j + _PAIR]))
                or (spec and u[j + 1] in SIGNS_SET and j + _PAIR < n and is_digit(u[j + _PAIR]))
                # sign + one blank + number after a currency sign: `$ − 5`
                or (
                    spec
                    and u[j + 1] in SIGNS_SET
                    and j + _TRIPLE < n
                    and is_blank(u[j + _PAIR])
                    and is_digit(u[j + _TRIPLE])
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
        and j + _PAIR < n
        and u[j] in SIGNS_SET
        and u[j - 1] not in SIGNS_SET
        and is_blank(u[j + 1])
        and is_digit(u[j + 2])
    ):
        # sign + one blank + number after a currency sign: `$ − 5`
        j += 2
    if (
        dot
        and j + 1 < n
        and u[j] in LEAD_DOTS
        and (is_digit(u[j + 1]) or inner_script_run(u, j + 1, True) > j + 1)
    ):
        j += 1  # a leading-dot decimal: `.5`, `.⁷7` (a raised run a baseline digit follows is inside it)
    return j


def _qty_date(u: str, i: int, j: int, spec: bool, second: bool) -> int | None:
    """Phase 2 of `_qty_one`: the end of a protected date at `j` when nothing was consumed before it
    (`j == i`), else None. The second part of a fraction is no date."""
    if spec and j == i and not second:
        c = SLASH_CHAIN.match(u, j)
        if c and not (c.end() < len(u) and glues(u[c.end()])):
            return c.end()  # a typed slash has no implied blanks: `12/03/2024` and `1/2/3` are one token
    return None


def script_digits(u: str, i: int) -> int:
    """The end of a raised or lowered digit run at `i` (glyphs, or one `<sup>`/`<sub>` run of digits), or `i`
    when there is none: after a decimal point it is a digit of that number (a raised run glued inside a digit
    run is that number's cell, in every writing)."""
    n = len(u)
    if i < n and is_open(u, i):
        run = _sup_digits_only(u, i)
        return run.end if run else i
    j = i
    while j < n and (u[j] in SUP_DIGITS or u[j] in SUBSCRIPT_DIGITS):
        j += 1
    return j


def inner_script_run(u: str, i: int, lead: bool = False) -> int:
    """The end of a raised or lowered digit run at `i` that a baseline digit follows (the run is inside the
    digit run of a number, as after the point of `1.⁷7`), or `i`: a run that ends the word is no digit. After
    a leading point (`lead`), a run before a word is a cell of that word (`.⁴⁷The`), not of a number."""
    e = script_digits(u, i)
    if not (e > i and e < len(u) and is_digit(u[e])):
        return i
    if lead:
        d = _digit_run(u, e)
        if d < len(u) and ucd.isalpha(u[d]):
            return i
    return e


def _qty_digits(u: str, j: int, spec: bool) -> int | None:
    """Phase 3 of `_qty_one`: the end of the digits of one script starting at `j` with their group and decimal
    separators; None when there are no digits."""
    n = len(u)
    d = _digit_run(u, j)
    if d == j:
        e = inner_script_run(u, j, True)
        if e > j and j > 0 and u[j - 1] in DECIMAL_POINTS:
            return (
                e  # (`.⁷7`: the run after the leading point is inside the number, a baseline digit follows)
            )
        return None  # a raised run is no digit of a number: a script ends a digit run
    zero = digit_zero(u[j])
    j = d
    while (
        j + 1 < n
        and (u[j] in DECIMAL_AND_DIGIT_MARKS or u[j] in _THIN or (spec and u[j] in APOSTROPHE_GROUP_MARKS))
        and (
            (is_digit(u[j + 1]) and digit_zero(u[j + 1]) == zero)
            or (u[j] in DECIMAL_POINTS and inner_script_run(u, j + 1) > j + 1)
        )
    ):
        j = max(_digit_run(u, j + 1), inner_script_run(u, j + 1))
    return j


def _qty_exponent(u: str, j: int, sup_exponent: bool, mk: list[frozenset[str]] | None = None) -> int:
    """Phase 4 of `_qty_one`: the end of an `e`/`E` scientific exponent glued after a number at `j`
    (never a raised run: `10⁵` / `10<sup>5</sup>` emit `Qty('10')` + `Mark('5', {'sup'})`)."""
    n = len(u)
    if j < n and u[j] in EXPONENT_MARKERS:
        k = j + 1
        if k < n and u[k] in ARITHMETIC_SIGNS:
            k += 1
        e = _digit_run(u, k)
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
    if exponent and j < n and is_close(u, j):
        return j, True  # the end of a superscript exponent: what follows is the next unit
    if j < n and u[j] in CJK_MAGNITUDES:
        # glued magnitude characters are part of the quantity, with the (digits magnitude) pairs after them
        # (`2100万`, `3千5百万`); one space before one makes it a word
        while j < n and u[j] in CJK_MAGNITUDES:
            j += 1
            e = _digit_run(u, j)
            if e > j and e < n and u[e] in CJK_MAGNITUDES:
                j = e
        return j, False
    if (
        j < n
        and u[j] not in GROUP_MARKS
        and adjacent_glue("Qty", u[j - 1] if j > 0 else "", "Sym", u[j])
        and not (is_currency_symbol(u[j]) and spec and _digit_after_symbol(u, j + 1, dot))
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
    mk: list[frozenset[str]] | None = None,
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
    j = _qty_exponent(u, j, sup_exponent, mk)
    core = j
    j, done = _qty_suffix(u, j, core, sup_exponent, dot, spaced_suffix, exponent, spaced_unit, spec)
    if done:
        return j, core
    if (
        spec
        and j == core
        and j + 1 < n
        and u[j] in TIMES_LETTERS
        and not is_letter(u[j])
        and operand_start(u, j + 1, dot)
    ):
        return j, core  # `3×4` is two numbers and a multiplication sign operator
    if exponent and j == core and core == i + 1 and j + 1 < n and is_letter(u[j]) and u[j + 1] in _MINUS:
        return core, core  # exponent of a unit (`M-1s-1`): trailing unit letter starts the next unit+exponent
    if j == core and j < n and glues(u[j]) and not (script_class(u[j]) != SPACED and is_letter(u[j])):
        if is_digit(u[j]) and is_digit(u[j - 1]) and digit_zero(u[j]) != digit_zero(u[j - 1]):
            # a change of digit system is a token edge: the next system's digits are a number of their own
            return j, core
        return None, core  # letters, digits or marks glued on: a Word
    return j, core


_SEPARATOR_HYPHENS = frozenset(HYPHENS)


# The blanks before a `\u00b1`: a tab is a blank like a space (chain.md N1); a line break there is the start
# of a line, where the `\u00b1` is a Sign, so this is the one place the kind of blank matters; every other gap
# uses `is_blank`.
_SPACE_BEFORE_UNIT = frozenset(GROUP_SPACES) | frozenset(READER_INLINE_BLANKS)


def left_of_raised(u: str, k: int, past_blanks: bool = True) -> int:
    """The nearest position at or before `k` that is no run edge, no character of a raised or lowered run
    and, with `past_blanks`, no blank: a sign reads as it would without the run (D11: a raised run is no
    left operand, and the page reads as it does without it), or -1 at the start of the line."""
    depth = 0
    while k >= 0:
        if is_close(u, k):
            depth += 1
        elif is_open(u, k):
            depth = max(depth - 1, 0)
        elif not (depth or (past_blanks and is_blank(u[k])) or u[k] in SCRIPT_RUN_CHARS):
            break
        k -= 1
    return k


def operand_before(u: str, i: int) -> bool:
    """Whether an operand stands just before `u[i]` (past blanks and raised or lowered runs): a digit, a
    letter, a `%` or a closing bracket (a word or letter is an operand, in prose and in maths alike). No
    operand: a line or cell start, punctuation, an opening bracket, a currency sign."""
    k = left_of_raised(u, i - 1)
    if k < 0:
        return False
    c = u[k]
    return is_digit(c) or c in CLOSING_OR_PERCENT or (is_letter(c) and script_class(c) == SPACED)


def operand_start(u: str, k: int, dot: bool) -> bool:
    """Whether a numeric operand starts at `u[k]`: a digit, a sign and a digit, or a leading dot and a
    digit."""
    n = len(u)
    if k < n and u[k] in SIGNS_SET:
        k += 1
    if k < n and u[k] in LEAD_DOTS and dot:
        k += 1
    return k < n and is_digit(u[k])


_LEADER_DASHES = frozenset(DASH_FAMILY)


_LEADER_DOTS = frozenset(LEADER_DOTS + ELLIPSIS)


def ends_leader_run(u: str, i: int) -> bool:
    """Whether the dash or dot at `u[i]` is the last character of a glued run that is layout before a number:
    three dashes, or dots that weigh three (an ellipsis weighs three; a leader folds from four, but a run of
    three dots is no more a decimal point than a longer one: `...2 000` is the number `2 000` after dots, not
    `.2 000`). No sign or decimal point is taken from it (`fold.leaders_sp`)."""
    c = u[i]
    nxt = i + 1
    while nxt < len(u) and is_blank(u[nxt]):
        nxt += 1
    if nxt >= len(u) or not is_digit(u[nxt]):
        return False  # only the last character of a run, before a digit (any blanks), can end one
    if c in _LEADER_DASHES:
        run, family = 0, _LEADER_DASHES
    elif c in _LEADER_DOTS or c in LEAD_DOTS:
        run, family = 0, _LEADER_DOTS
    else:
        return False
    k = i
    spaced = i > 0 and is_blank(u[i - 1]) and u[i - 1] != "\n" and u[i - 1] != BREAK_CHAR
    while k >= 0 and run < _TRIPLE:
        c_k = u[k]
        if c_k in family or (family is _LEADER_DOTS and c_k in LEAD_DOTS):
            run += 3 if c_k == ELLIPSIS else 1
            k -= 1
            if run >= _TRIPLE:
                break
            if spaced:
                if k < 0 or not (is_blank(u[k]) and u[k] != "\n" and u[k] != BREAK_CHAR):
                    break
                while k >= 0 and is_blank(u[k]) and u[k] != "\n" and u[k] != BREAK_CHAR:
                    k -= 1
        else:
            break
    return run >= _TRIPLE


def spec_sign_ok(u: str, j: int) -> bool:
    """a dash glued to a number is a sign after the start, a space, an opening bracket, an
    operator or punctuation, not directly after a letter or digit, a dot that follows a digit, or a percent
    sign; a closing bracket that ends a numeric group (`(3)`) ends a value, so the dash after it is binary."""
    p = u[j]
    if is_blank(p):
        return True
    if p in ASCII_CLOSERS:
        k = j - 1
        while k >= 0 and (
            ucd.isdigit(u[k]) or u[k] in GROUP_SPACES + GROUP_MARKS + ARITHMETIC_SIGNS + PERCENT_SIGNS
        ):
            k -= 1
        if p == "]" and k >= 0 and u[k] == "[" and (m := FOOTNOTE_ANY.match(u, k)) and m.end() == j + 1:
            # the `]` that closes a citation Mark is punctuation: a dash after it is a sign
            return True
        opener = OPEN_BRACKETS[ASCII_CLOSERS.index(p)]
        return not (k >= 0 and u[k] == opener and any(ucd.isdigit(x) for x in u[k + 1 : j]))
    if p == "." and j >= 1 and is_digit(u[j - 1]):
        return False
    if p in _PERCENT:
        # the sign after a percent sign is binary when a number stands before it (`5%-7`); a leading `%` with
        # no number is punctuation (`%-7` is `-7`)
        return not (j >= 1 and (is_digit(u[j - 1]) or u[j - 1] in SUPERSCRIPT_DIGITS))
    cat = ucd.category(p)
    if cat[0] == "L" and script_class(p) != SPACED:
        # after a letter of an unspaced script (Han, kana, Hangul, Thai, ...) the dash is a sign
        return True
    return (
        cat.startswith("P")
        or cat == "Sm"
        or (p in TIMES_LETTERS and not is_letter(p) and number_before_operator(u, j, True, True))
    )


def value_before_pm(u: str, i: int) -> bool:
    """Whether a numeric value (a figure, with its own `%`, `\u2030`, currency sign or unit, and
    optional blanks) stands just before `u[i]`."""
    k = i - 1
    while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
        k -= 1
    if k < 0:
        return False
    if is_digit(u[k]):
        return not _digits_follow_letter(u, k)
    if u[k] in _PERCENT:
        return True
    unit_marks = "/" + DEGREE_SIGN + SUPERSCRIPT_DIGITS + SUPERSCRIPT_SIGNS
    if is_currency_symbol(u[k]) or is_letter(u[k]) or u[k] in unit_marks or is_close(u, k):
        # a currency sign, a code or a unit after a figure: only a unit (a short letter run in each `/` part)
        depth = 0
        base_chars: list[str] = []
        while k >= 0 and (
            depth
            or is_close(u, k)
            or is_open(u, k)
            or is_letter(u[k])
            or u[k] in unit_marks
            or is_currency_symbol(u[k])
        ):
            if is_close(u, k):
                depth += 1
            elif is_open(u, k):
                depth = max(depth - 1, 0)
            elif (
                not depth
                and u[k] not in DEGREE_SIGN + SUPERSCRIPT_DIGITS + SUPERSCRIPT_SIGNS
                and not is_currency_symbol(u[k])
            ):
                base_chars.append(u[k])
            k -= 1
        if not all(
            not part or is_short_letter_run(part)
            for part in "".join(reversed(base_chars)).split("/")
        ):
            return False
        while k >= 0 and u[k] in GROUP_SPACES:
            k -= 1
        return k >= 0 and (u[k] in _PERCENT or (is_digit(u[k]) and not _digits_follow_letter(u, k)))
    return False


def pm_after_value(u: str, i: int) -> bool:
    """Distinguishing operator from sign: a `\u00b1` whose figure follows glued
    and that has a value before it (a figure, with its own `%`, `\u2030`, currency sign or unit, and optional
    blanks) is the binary operator: `2.14 \u00b10.14` is `2.14\u00b10.14`, `6% \u00b1 2%`, `5 mg \u00b10.3`.
    After a word, or at a start, it is a sign (`x \u00b15%`, `\u00b112`)."""
    if u[i] != PLUS_MINUS_SIGN or i + 1 >= len(u):
        return False
    k = i + 1
    if is_currency_symbol(u[k]):
        k += 1
        if k < len(u) and is_blank(u[k]):
            k += 1
    if k < len(u) and u[k] in LEAD_DOTS:
        k += 1
    if k >= len(u) or not is_digit(u[k]):
        return False
    return value_before_pm(u, i)


def _digits_follow_letter(u: str, k: int) -> bool:
    """Whether the digits that end at `u[k]` follow a letter at once (`a2`, `b7`, `h2`)."""
    while k >= 0 and (is_digit(u[k]) or u[k] in GROUP_MARKS):
        k -= 1
    return k >= 0 and is_letter(u[k])


def spaced_sign(u: str, i: int, dot: bool, separator: bool = False) -> bool:
    """The sign at `u[i]` is followed by one blank (a run of blanks is one) and a number, and has no left
    operand: the nearest non-blank before it is the start of the line, an opening bracket, `,` `;` `:` `=`,
    or a Word (not a unit that stands after a number)."""
    n = len(u)
    if u[i] == PLUS_MINUS_SIGN:
        k = i - 1
        while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
            k -= 1
        if k >= 0 and (ucd.isalnum(u[k]) or value_before_pm(u, i)):
            # a spaced plus-minus after a Word or a Number (including trailing currency, permille or
            # superscripted unit) is a Sym of its own (`x \u00b1 5.88`, `34.8 \u00b1 2.6`, `5 € \u00b1 2 €`);
            # with no left operand it is a Sign
            return False
    # the blank is a run of blanks, as a run of white space is one blank everywhere else
    b = i + 1
    while b < n and is_blank(u[b]):
        b += 1
    if not (
        b > i + 1
        and b < n
        and (
            is_digit(u[b])
            or is_currency_symbol(u[b])
            or (dot and u[b] in LEAD_DOTS and b + 1 < n and is_digit(u[b + 1]))
        )
    ):
        return False
    if i > 0 and u[i] in _LEADER_DASHES and u[i - 1] in _LEADER_DASHES:
        return False
    j = left_of_raised(u, i - 1)
    # A separator hyphen with a blank on both sides, after a Word or a Number, is a separator, not a Sign.
    # separator
    if (
        separator
        and u[i] in _SEPARATOR_HYPHENS
        and 0 <= j < i - 1
        and is_blank(u[i - 1])
        and (ucd.isalnum(u[j]) or u[j] in _PERCENT)
    ):
        return False
    if j < 0:
        # the start of a line: a bare hyphen there is a list marker (`- 12`), in a paragraph and in a cell
        # alike (a whole-cell claim reads as the same text in a paragraph); the other signs are signs
        return u[i] != "-"
    p = u[j]
    if p in SIGN_BEFORE_OPENERS:
        return True
    if not (is_letter(p) and script_class(p) == SPACED):
        return not operand_before(u, i)  # no left operand (a CJK character or punctuation): a bound sign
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
    if k < n and is_blank(u[k]):
        k += 1
    if k < n and u[k] == PLUS_MINUS_SIGN:
        # the `\u00b1` after a figure and its currency sign is an operator, not the sign of a number
        return False
    if k < n and u[k] in SIGNS_SET and k + 1 < n:
        k += 1
        if k + 1 < n and is_blank(u[k]) and is_digit(u[k + 1]):
            k += 1
    return k < n and (is_digit(u[k]) or (dot and u[k] in LEAD_DOTS and k + 1 < n and is_digit(u[k + 1])))


def _spec_spaced_end(u: str, j: int) -> int | None:
    b = j
    while b < len(u) and is_blank(u[b]):  # a run of blanks is one blank
        b += 1
    if b == j:
        return None
    if b < len(u) and u[b] in _PERCENT:
        return b + 1
    if b < len(u) and is_currency_symbol(u[b]):
        after = u[b + 1 : b + 2]
        spaced = is_blank(after)
        if spaced:
            after = u[b + 2 : b + 3]
        if not (
            after
            and (is_digit(after) or (after in SIGNS_SET and after != PLUS_MINUS_SIGN) or after in LEAD_DOTS)
        ):
            # one blank and a currency sign after a number (`45 $`), unless a digit, dot or
            # sign follows (a letter does not stop it: `2020 $n`)
            return b + 1
    return None


def number_before_operator(u: str, j: int, spec: bool = False, exponent: bool = False) -> bool:
    """Whether the `x` at `u[j]` stands after a whole number (spaces between allowed, or a `)` that
    closes one): `3.2x`, `3 x`, `(3)x`; not after a digit that ends an identifier (`abc1x`, `a_1x`)."""
    k = j - 1
    while k >= 0 and is_blank(u[k]):
        k -= 1
    if k >= 1 and u[k] == ")":  # `(3)x`, `( 3 )x`: a group of one number that no name or digit stands before
        close = k
        k -= 1
        while k >= 0 and (is_blank(u[k]) or is_digit(u[k]) or u[k] in GROUP_MARKS):
            k -= 1
        if k < 0 or u[k] != "(" or not any(is_digit(x) for x in u[k + 1 : close]):
            return False
        k -= 1
        return not (k >= 0 and (is_letter(u[k]) or is_digit(u[k]) or u[k] == "_"))
    if k < 0 or not is_digit(u[k]):
        return False
    while k >= 0 and (is_digit(u[k]) or u[k] in GROUP_MARKS):
        k -= 1
    if spec and k >= 0 and u[k] in TIMES_LETTERS and not is_letter(u[k]):
        return number_before_operator(u, k, spec)  # `3.2x1.5x-1`: the first x is an operator too
    if exponent and k >= 1 and (u[k] in _MINUS or u[k] == SUP_MINUS) and is_letter(u[k - 1]):
        # the digits are the exponent of the unit before (`x-1 x-1`), no number stands before this x
        return False
    return not (k >= 0 and (is_letter(u[k]) or u[k] == "_"))
