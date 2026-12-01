"""The near-empty-page test family, and what the text view counts as nothing (`NOTHING`), which the
blank-field and verbatim runners read the same way."""
from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

from omni_parse_bench.reading import views

Mark = tuple[bool, str]


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


class PageNearEmpty(NamedTuple):
    max_chars: int


# Note: marks the text view writes for an element that holds nothing: the `$$` of an empty <math>, the
# number of an empty list item, the value of a hidden input.
NOTHING = re.compile(
    r"<math\b[^<>]*>\s*</math>|<li\b[^<>]*>\s*</li>|<input\b[^<>]*\btype=[\"']?hidden\b[^<>]*>", re.I)


def page_near_empty(t: PageNearEmpty, v: views.Html) -> Mark:
    """A blank page yields at most `max_chars` characters a reader sees outside image alt text: no white
    space, no invisible format character (a zero-width space, a byte-order mark, a soft hyphen), and none of
    the marks the text view writes for an element that holds nothing."""
    n = characters(v)
    return _mark(n <= t.max_chars, f"{n} non-space characters (limit {t.max_chars})")


def characters(v: views.Html) -> int:
    """How many characters a reader sees outside image alt text (`page_near_empty` counts them)."""
    seen = views.text(NOTHING.sub("", v.html), alt=False).replace("\x00", "\ufffd")
    # 03:20/04:41: blanks, controls and invisibles after the reader (a NUL is already U+FFFD, visible)
    return sum(unicodedata.category(c) not in ("Cf", "Cc", "Zs", "Zl", "Zp") for c in re.sub(r"\s", "", seen))
