"""The grammar of one written number claim: a number token must read as one number (`number`), which the
loader checks, and the repeat-number runner reads the same pattern (`NUMBER`)."""

from typing import NamedTuple
from .. import classes
from ..classes import (
    GROUP_MARKS,
    READER_GROUP_MARKS_RE,
    READER_GROUP_SPACES_RE,
    READER_NUMBER_RE,
)
from ..classes import is_zero_digit
from omni_parse_bench.reading import ucd


_THOUSANDS_DIGITS = 3
_DECIMAL_DIGITS = 2


class Digits(NamedTuple):
    core: str  # digits, and "." as the decimal point
    negative: bool
    percent: bool


NUMBER = READER_NUMBER_RE


def number(text: str) -> Digits | None:
    """The number a token writes, or None when it isn't one or its separators are ambiguous.

    The decimal point is the last "." or "," followed by 1-2 digits (or any count after a "."), and
    every other separator is a thousands mark. One separator followed by exactly three digits is a
    thousands mark after a ",", and a decimal point after a "." ("8.455"). One "," followed by one or
    two digits is ambiguous: "16,17" may be two numbers. Parentheses aren't a sign.
    """
    m = NUMBER.match(text.strip())
    if not m:
        return None
    if len({classes.digit_script(c) for c in m["body"] if ucd.isdigit(c)}) > 1:
        return None  # one script, as spelled
    core = READER_GROUP_SPACES_RE.sub("", m["body"])
    seps = [i for i, ch in enumerate(core) if ch in GROUP_MARKS]
    if len(seps) == 1:
        i = seps[0]
        whole, frac = core[:i], core[i + 1 :]
        if core[i] == "," and len(frac) == _THOUSANDS_DIGITS and not is_zero_digit(whole):
            core = whole + frac
        elif core[i] == "," and len(frac) <= _DECIMAL_DIGITS:
            return None
        else:
            core = whole + "." + frac
    elif seps:
        last = seps[-1]
        frac, others = core[last + 1 :], {core[i] for i in seps[:-1]}
        decimal = core[last] not in others or len(frac) in (1, _DECIMAL_DIGITS)
        core = (
            READER_GROUP_MARKS_RE.sub("", core[:last]) + "." + frac
            if decimal
            else READER_GROUP_MARKS_RE.sub("", core)
        )
    return Digits(core, bool(m["sign"]), bool(m["pct"]))
