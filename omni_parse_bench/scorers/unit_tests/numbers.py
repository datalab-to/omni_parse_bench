"""What a number claim may be: a written number (`Number`) must read as one number (`number`), which the
loader checks, and the repeat-number runner reads the same pattern (`NUMBER`)."""
from __future__ import annotations

import re
from typing import NamedTuple


class Digits(NamedTuple):
    core: str        # digits, and "." as the decimal point
    negative: bool
    percent: bool


NUMBER = re.compile(
    r"^(?P<open>\()?(?P<sign>[-−–])?(?P<cur>[$€£¥])?"
    r"(?P<body>\d{1,3}(?:[,.\u202f ]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?P<pct>%)?(?P<close>\))?[.,;:]?$")


def number(text: str) -> Digits | None:
    """The number a token writes, or None when it isn't one or its separators are ambiguous.

    The decimal point is the last "." or "," followed by 1-2 digits (or any count after a "."), and
    every other separator is a thousands mark. One separator followed by exactly three digits is a
    thousands mark after a ",", and a decimal point after a "." ("8.455"). One "," followed by one or
    two digits is ambiguous: "16,17" may be two numbers. Parentheses aren't a sign.
    """
    m = NUMBER.match(text.strip())
    if not m: return None
    core = m["body"].replace(" ", "").replace("\u202f", "")
    seps = [i for i, ch in enumerate(core) if ch in ".,"]
    if len(seps) == 1:
        i = seps[0]
        whole, frac = core[:i], core[i + 1:]
        if core[i] == "," and len(frac) == 3 and whole != "0":
            core = whole + frac
        elif core[i] == "," and len(frac) <= 2:
            return None
        else:
            core = whole + "." + frac
    elif seps:
        last = seps[-1]
        frac, others = core[last + 1:], {core[i] for i in seps[:-1]}
        decimal = core[last] not in others or len(frac) in (1, 2)
        core = re.sub(r"[.,]", "", core[:last]) + "." + frac if decimal else re.sub(r"[.,]", "", core)
    return Digits(core, bool(m["sign"]), bool(m["pct"]))
