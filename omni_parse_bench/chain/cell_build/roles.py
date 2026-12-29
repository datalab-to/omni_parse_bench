"""Roles in the chain's cells: whether a stretch is glued text, code or a currency, how a blank changes role,
and the reading of a unit word that tells two roles apart.
"""

import functools

from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import (
    ASCII_PERIOD,
    BIG_TO_BINARY,
    CODE_PUNCT,
    GROUP_MARKS,
    GROUP_SPACES_RE,
    MATH_LARGE_OPERATORS,
    MINUS_SIGNS,
    SIGNS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    is_currency_symbol,
    is_script_form,
    script_digit_plain,
)

from ...reading import classes, quantity
from ...reading.reader import MARK, QTY, SPACE, SYM, WORD, Token
from ..core import PAIR_SPAN, TRIPLE_SPAN
from .digit_runs import is_digit_group_boundary
from .units import is_spaced_unit_run


def _glued_text(tokens: list[Token], i: int, step: int) -> str:
    """The text of the tokens glued (no gap) to `tokens[i]`, running from it away in direction `step`, as
    written."""
    run = [tokens[i]]
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (WORD, SYM, QTY) and not tokens[j].typo_dash:
        a, b = (tokens[j], run[-1]) if step < 0 else (run[-1], tokens[j])
        if a.end != b.start:
            break
        run.append(tokens[j])
        j += step
    return "".join(t.text for t in (reversed(run) if step < 0 else run))


def _is_code_at(tokens: list[Token], i: int, step: int) -> bool:
    """Whether the run of glued tokens at the edge `tokens[i]` (looking in `step`) is one Code (
    `A-12b`, `4K`)."""
    if tokens[i].cls not in (WORD, QTY):
        return False
    text = _glued_text(tokens, i, step)
    if step < 0 and text[:1] and is_currency_symbol(text[0]):
        # a currency sign before a Code (`€0x1F`) is a structured quantity, its Code still a Code
        text = text[1:]
    return is_code_text(text)


@functools.lru_cache(maxsize=65536)
# the glued text under the rule state, asked again by every cell pass
def is_code_text(text: str) -> bool:
    found = quantity.code_at(text, 0, classes.code_cluster)
    return (
        found is not None and found[0] == len(text) and any(ch in text for ch in CODE_PUNCT)
    )  # `Figure 2b` is no Code: a Code has a separator


def _unit_word_text(text: str) -> bool:
    return bool(text) and (
        classes.script_class(text[0]) != classes.SPACED or is_spaced_unit_run(text)
    )


def norm_read(text: str) -> list[tuple[str, str]]:
    """Kept for `chain.__init__` / `test_long_page_work` compatibility; `role_change` decides directly from
    reader tokens without re-tokenizing."""
    return [(WORD, GROUP_SPACES_RE.sub("", text))] if text.strip() else []


def role_change(tokens: list[Token], i: int) -> bool:
    """Deleting the gold space at `i` is free only if gluing `tokens[i - 1]` and `tokens[i + 1]` keeps
    their token roles (`5m 2` -> `5m2`, `0x1F 2` -> `0x1F2`, `1/2 kg` -> `1/2kg`, `5 xyzz` -> `5xyzz`)."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    unit_before = (
        i >= TRIPLE_SPAN
        and tokens[i - PAIR_SPAN].cls == SPACE
        and tokens[i - TRIPLE_SPAN].cls == QTY
        and prev.cls == WORD
        and nxt.cls == QTY
        and ucd.isdigit(nxt.canon[:1])
        and _unit_word_text(prev.text)
    )  # `5 s 2`: a unit after a number and the digits after it
    if unit_before:
        return True
    if not any(ucd.isdigit(ch) for ch in prev.text) or nxt.cls not in (WORD, QTY):
        return False
    if nxt.cls == QTY and is_digit_group_boundary(prev.text, nxt.canon, extra_stop=GROUP_MARKS):
        return False  # the blank of a digit group (`.5m 1 000`)
    if prev.cls == QTY:
        if nxt.cls == QTY:
            lch, rch = prev.canon[-1:], nxt.canon[:1]
            if classes.numeral_system_change(lch, rch):
                return False
            return ucd.isdigit(rch) or rch == ASCII_PERIOD
        if nxt.cls == WORD:
            if any(ucd.isdigit(ch) for ch in nxt.canon) or "/" in prev.canon or "^" in prev.canon:
                return True
            return not _unit_word_text(nxt.canon)
        return False
    if prev.cls == WORD and nxt.cls in (WORD, QTY):
        ps = prev.canon if prev.canon and not prev.text.isascii() else prev.text
        ns = nxt.canon if nxt.canon and not nxt.text.isascii() else nxt.text
        return (
            classes.script_class(ps[-1:]) == classes.SPACED
            and classes.script_class(ns[:1]) == classes.SPACED
        )
    return False


@functools.lru_cache(maxsize=65536)
def roles_differ(left: str, right: str) -> bool:
    """Compatibility wrapper for `chain.__init__`; `role_change` no longer re-tokenizes."""
    return bool(left and right and ucd.isalnum(left[-1]) and ucd.isalnum(right[0]))


def merge_role(tokens: list[Token], i: int) -> bool:
    """whether deleting the space between `prev` and `nxt` merges a word into a Currency or a
    Code (or a Code into a word): `the USD .5` / `theUSD .5`, `4K USD` / `4KUSD`, `A-12b price` /
    `A-12bprice`."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    code_before = _is_code_at(tokens, i - 1, -1)
    # an unspaced-script letter (Han, Kana, Thai,...) is its own cell and never glues into a Code
    ps = prev.canon if prev.canon and not prev.text.isascii() else prev.text
    ns = nxt.canon if nxt.canon and not nxt.text.isascii() else nxt.text
    word_before = prev.cls == WORD and classes.script_class(ps[-1:]) == classes.SPACED
    word_after = nxt.cls == WORD and classes.script_class(ns[:1]) == classes.SPACED
    if prev.cls == QTY and "^" in prev.canon and _is_code_at(tokens, i + 1, 1):
        return True  # a quantity with an exponent and the Code after it are two roles (`10⁵ A-12b`)
    return (word_before and _is_code_at(tokens, i + 1, 1)) or (code_before and word_after)


def sign_of_word(parts: list[str], j: int) -> bool:
    """Whether cluster `j` is the sign, the currency sign or the point of a decimal written without its
    integer part, that starts a word of digits and letters (`-3.2x1.5`, `$7a`, `.7a`): exact, as its
    digits are (a budget can no longer drop it)."""
    lead = (
        parts[0] in SIGNS or parts[0] == ASCII_PERIOD or (len(parts[0]) == 1 and is_currency_symbol(parts[0]))
    )
    return j == 0 and len(parts) > 1 and lead and ucd.isdigit(parts[1][:1])


def digit_run(run: list[Token]) -> bool:
    """Whether the tokens are a raised or lowered run of digits (glyphs, `<sup>`, `<sub>`, a maths script):
    the run a plain page writes as digits (`⁷` is `7`), not a footnote symbol (`‡`) that has no plain form."""
    return bool(run) and all(
        (t.cls in (MARK, SYM) or (t.cls == QTY and bool(t.markup & {"sup", "sub"})))
        and bool(t.canon)
        and all(ucd.isdecimal(ch) or ch in (SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS) for ch in t.canon)
        for t in run
    )


def digit_mark_seam(tokens: list[Token], i: int) -> bool:
    """Whether the blank at `i` stands between a raised or lowered digit run and a number (`⁷ 7`): two numbers
    are never one, so the blank is no free edit that would make them one."""
    if not 0 < i < len(tokens) - 1:
        return False
    prev, nxt = tokens[i - 1], tokens[i + 1]
    def digit(t: Token) -> bool:
        return t.cls in (WORD, QTY) and ucd.isdigit(t.canon[:1])

    return (prev.cls == MARK and digit_run([prev]) and digit(nxt)) or (
        nxt.cls == MARK and digit_run([nxt]) and digit(prev)
    )


def inside_word(tokens: list[Token], i: int) -> bool:
    """A Mark glued before a letter or digit (`a<sup>1</sup>s`, `a<sup>1</sup>7`, `<sup>1</sup>a`): it sits
    inside its word or number, which has no edge at the run. A raised run that tokenizes in several pieces
    (`Ŀ` is `L·`) is one Mark: the edges are the run's."""
    first = i
    while first > 0 and _same_run(tokens[first - 1], tokens[first]):
        first -= 1
    last = i
    while last + 1 < len(tokens) and _same_run(tokens[last], tokens[last + 1]):
        last += 1
    # (the blank TeX sets in a maths span is no gap of the text: `x^a\\quad b` keeps `b` glued to the run)
    run_end, run_start = tokens[last].end, tokens[first].start
    after, before = last + 1, first - 1
    while (
        after < len(tokens)
        and tokens[after].cls == SPACE
        and tokens[after].math
        and tokens[after].start == run_end
    ):
        run_end = tokens[after].end
        after += 1
    while (
        before >= 0
        and tokens[before].cls == SPACE
        and tokens[before].math
        and tokens[before].end == run_start
    ):
        run_start = tokens[before].start
        before -= 1
    prev = tokens[before] if before >= 0 else None
    nxt = tokens[after] if after < len(tokens) else None
    if nxt is None or nxt.start != run_end:
        return False
    if _limit_of_big_operator(tokens, before, run_start):
        return False  # (the limits belong to the operator's atom: the operator and its limits end a run)
    if (
        prev is not None
        and prev.cls == WORD
        and prev.end == run_start
        and nxt.cls in (WORD, QTY)
        # (a raised or lowered digit written as a glyph is a script of its own, not the word's letters)
        and not (nxt.cls == QTY and nxt.marks and all(m & {"sup", "sub"} for m in nxt.marks))
        # (a Han or kana character is a word edge: its text writes no blank beside a formula)
        and not (nxt.text and classes.script_class(nxt.text[0]) == classes.CHARACTER)
    ):
        return True  # between two glued letters or digits
    # a run of digits glued before a letter or digit is inside that token, with or without a host before it
    return (
        nxt.cls in (WORD, QTY)
        and ucd.isalnum(nxt.canon[:1])
        and not nxt.script
        and digit_run(tokens[first : last + 1])
    )


# (a big operator that carries a limit is read as its binary form: `\\bigcup_a` is `∪_a`)
_N_ARY = frozenset(MATH_LARGE_OPERATORS) | frozenset(BIG_TO_BINARY.values())


def is_script_run(
    t: Token,
    *,
    script: str = "any",
    allow_qty: bool = False,
    allow_signs: bool = False,
    allow_any_cls_markup: bool = False,
    mark_always: bool = False,
    digits_only: bool = False,
) -> bool:
    """Unified predicate for raised/lowered script runs (markup or script glyphs)."""
    kinds = (MARK, SYM, QTY) if allow_qty else (MARK, SYM)
    if t.markup & {"sup", "sub"} and (allow_any_cls_markup or t.cls in kinds):
        if script == "sub":
            return bool(t.text) and "sub" in t.markup
        if digits_only:
            return all(
                ucd.isdecimal(ch) or (allow_signs and (ch in MINUS_SIGNS or ch == "+")) for ch in t.text
            )
        return True
    if t.cls not in kinds:
        return False
    if mark_always and t.cls == MARK:
        return True
    if script == "sub":
        return bool(t.text) and all(ch in SUBSCRIPT_DIGITS for ch in t.text)
    return bool(t.text) and all(
        script_digit_plain(ch) is not None or (allow_signs and is_script_form(ch)) for ch in t.text
    )


def _limit_of_big_operator(tokens: list[Token], before: int, start: int) -> bool:
    """Whether the run that starts at `start` is a limit of a big operator (`\\int_a^b`, `\\sum_i^n`, or the
    glyph with `<sub>` and `<sup>`): the operator with its limits is one atom, whatever follows it. `before`
    is the token ahead of the run."""
    while (
        before >= 0
        and is_script_run(tokens[before], allow_any_cls_markup=True)
        and tokens[before].end == start
    ):
        start = tokens[before].start  # (the other limit, written first)
        before -= 1
    return (
        before >= 0
        and tokens[before].cls == SYM
        and tokens[before].text in _N_ARY
        and tokens[before].end == start
    )


def _same_run(a: Token, b: Token) -> bool:
    """Whether `b` continues the glued raised or lowered run that `a` is in."""
    return bool(a.markup & {"sup", "sub"}) and a.markup == b.markup and a.end == b.start
