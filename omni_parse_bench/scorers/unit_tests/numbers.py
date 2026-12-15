"""What a number claim may be: a written number (`Number`) must read as one number (`number`), which the
loader checks, and the repeat-number runner reads the same pattern (`NUMBER`)."""

import re
import unicodedata
from typing import NamedTuple
from omni_parse_bench.reading.classes import (
    CURRENCY_SIGNS,
    GROUP_MARKS,
    GROUP_SPACES,
    MINUS_SIGNS,
    PERCENT_SIGNS,
)
from omni_parse_bench.reading.reader.charscripts import is_zero_digit


class Digits(NamedTuple):
    core: str  # digits, and "." as the decimal point
    negative: bool
    percent: bool


NUMBER = re.compile(
    rf"^(?P<open>\()?(?P<sign>[{re.escape(MINUS_SIGNS + '\u2013')}])?(?P<cur>[{re.escape(CURRENCY_SIGNS)}])?"
    rf"(?P<body>\d{{1,3}}(?:[{re.escape(GROUP_MARKS)}{GROUP_SPACES}]\d{{3}})*(?:[{re.escape(GROUP_MARKS)}]\d+)?|\d+(?:[{re.escape(GROUP_MARKS)}]\d+)?)"
    rf"(?P<pct>[{PERCENT_SIGNS}])?(?P<close>\))?[{re.escape(GROUP_MARKS)};:]?$"
)


def _script(digit: str) -> str:
    """The digit script of `digit` (`ARABIC-INDIC`, `FULLWIDTH`, ...), or "" for ASCII.
    A number is read as spelled, never by value: `int("٣")` is 3, a digit-script equivalence P11 refuses."""
    name = unicodedata.name(digit, "")
    return name.split(" DIGIT")[0] if " DIGIT" in name else ""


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
    if len({_script(c) for c in m["body"] if c.isdigit()}) > 1:
        return None  # one script, as spelled
    core = re.sub(f"[{GROUP_SPACES}]", "", m["body"])
    seps = [i for i, ch in enumerate(core) if ch in GROUP_MARKS]
    if len(seps) == 1:
        i = seps[0]
        whole, frac = core[:i], core[i + 1 :]
        if core[i] == "," and len(frac) == 3 and not is_zero_digit(whole):
            core = whole + frac
        elif core[i] == "," and len(frac) <= 2:
            return None
        else:
            core = whole + "." + frac
    elif seps:
        last = seps[-1]
        frac, others = core[last + 1 :], {core[i] for i in seps[:-1]}
        decimal = core[last] not in others or len(frac) in (1, 2)
        core = (
            re.sub(rf"[{re.escape(GROUP_MARKS)}]", "", core[:last]) + "." + frac
            if decimal
            else re.sub(rf"[{re.escape(GROUP_MARKS)}]", "", core)
        )
    return Digits(core, bool(m["sign"]), bool(m["pct"]))
