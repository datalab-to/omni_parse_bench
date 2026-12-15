"""The near-empty-page test family."""

from typing import NamedTuple

from omni_parse_bench.reading import invisible, views
from omni_parse_bench.reading.reader import htmlquery

Mark = tuple[bool, str]


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


class PageNearEmpty(NamedTuple):
    max_chars: int


def page_near_empty(t: PageNearEmpty, v: views.Html) -> Mark:
    """A blank page yields at most `max_chars` characters a reader sees outside image alt text: no white
    space, no invisible format character (a zero-width space, a byte-order mark, a soft hyphen), and none of
    the marks the text view writes for an element that holds nothing."""
    n = characters(v)
    return _mark(n <= t.max_chars, f"{n} non-space characters (limit {t.max_chars})")


def characters(v: views.Html) -> int:
    """How many characters a reader sees outside image alt text (`page_near_empty` counts them)."""
    seen = views.text(htmlquery.strip_empty_marks(v.html), alt=False).replace("\x00", "\ufffd")
    # blanks, controls and invisibles after the reader (a NUL is already U+FFFD, visible)
    return sum(not invisible.draws_nothing(c) for c in seen)
