"""The one grammar of written list markers and item numbers: what stands before a list item's text.

An item number is a positive 1-3 decimal digit number of any numeral system (not all zeros), optionally
with one letter (`9`, `12B`, `3a`, `١٢`). A written marker wraps an item number, a single letter of any
script or a short run of roman numeral letters (`1.`, `(1)`, `a)`, `а)`, `क.`, `一、`, `iv.`, `[12]`); its
value is never read. Scorers ask these functions and read no text themselves.
"""

from collections.abc import Sequence

from .. import ucd
from ..classes import (
    BULLET_PAREN,
    BULLETS,
    ITEM_NUMBER_STOPS,
    READER_ITEM_MARKER_RE,
    READER_ITEM_MARKER_RUN_RE,
    READER_ITEM_NUMBER_RE,
    READER_SECTION_NUMBER_RE,
    STOP_NEEDS_NO_BLANK,
    TYPED_BULLET_SIGNS,
)
from .records import QTY, SPACE, SYM

_ITEM_NUMBER = READER_ITEM_NUMBER_RE
_MARKER = READER_ITEM_MARKER_RE
# a section number before a heading's text: `3`, `1.2.`, `\u00a7 4.1`
_SECTION_NUMBER = READER_SECTION_NUMBER_RE
_TWO_PARTS = 2
_THREE_PARTS = 3


def may_open_typed_bullet(ch: str) -> bool:
    """Whether a line starting with `ch` can start with a typed list marker: it begins with a bullet symbol,
    `-` or `*`, a digit or an opening parenthesis (so the line scanner reads only such lines' first word)."""
    return ch in TYPED_BULLET_SIGNS + BULLETS + BULLET_PAREN[0] or ucd.isdecimal(ch)


def is_typed_bullet(parts: Sequence[tuple[str, str]]) -> bool:
    """Whether `parts`, the (class, text) of the tokens the line scanner reads a line's first word as (the
    blank after it ends it), are a list marker: a bullet symbol, `-` or `*`; a number (a run of decimal digits
    of any script) and its closer (`1.`, `2024)`); or a number in parentheses (`(1)`). A marker typed in text
    draws as the item's number or bullet does (`1. a` and an `<ol>` item `a` are one text)."""
    words = [(cls, text) for cls, text in parts if cls != SPACE]
    if len(words) == 1:
        cls, text = words[0]
        return cls == SYM and len(text) == 1 and text in TYPED_BULLET_SIGNS + BULLETS
    if len(words) == _TWO_PARTS:
        (c1, t1), (c2, t2) = words
        return c1 == QTY and ucd.isdecimal(t1) and c2 == SYM and len(t2) == 1 and t2 in ITEM_NUMBER_STOPS
    if len(words) == _THREE_PARTS:
        (c1, t1), (c2, t2), (c3, t3) = words
        return (
            (c1, t1, c3, t3) == (SYM, BULLET_PAREN[0], SYM, BULLET_PAREN[1])
            and c2 == QTY
            and ucd.isdecimal(t2)
        )
    return False


def is_number_closer(text: str) -> bool:
    """Whether `text` is the one closing character of an item number, written apart from it."""
    return bool(text) and len(text) == 1 and text in ITEM_NUMBER_STOPS


def ends_with_number_closer(text: str) -> bool:
    """Whether `text` ends in a closing character of an item number (`12.`, `9)`)."""
    return text.endswith(tuple(ITEM_NUMBER_STOPS))


def is_item_number(text: str) -> bool:
    """`text` is a positive item number (at least one non-zero decimal digit), with at most one closing
    `.` or `)`."""
    return _ITEM_NUMBER.match(text) is not None and any(
        ucd.isdecimal(ch) and ucd.digit(ch) > 0 for ch in text
    )


_MARKER_RUN = READER_ITEM_MARKER_RUN_RE


def is_marker_run(text: str) -> bool:
    """`text` is one written marker or several stacked (`(iii) (a) (1)`), blanks between, nothing more: a
    marker is read by the closed grammar whatever the length of the run."""
    return _MARKER_RUN.fullmatch(text.strip()) is not None


def opens(prefix: str, sections: bool = False) -> bool:
    """`prefix`, what stands before an item's or a heading's text on its line, holds no text: only symbols
    and written markers, of any number and length (`1.1.1.1 `, `(iii) (a) `); a word or a letter run that is
    no marker is text. With `sections` a section number (`3.2 `, `§ 4 `) is a marker too."""
    pos = 0
    while pos < len(prefix):
        for pattern in (_SECTION_NUMBER, _MARKER) if sections else (_MARKER,):
            m = pattern.match(prefix, pos)
            if m is None or m.end() == pos:
                continue
            end = m.end()
            closed = (
                end == len(prefix)
                or ucd.isspace(prefix[end : end + 1])
                or prefix[end - 1] in STOP_NEEDS_NO_BLANK
            )
            if pattern is _SECTION_NUMBER or closed:
                pos = end
                break
        else:
            if ucd.isalnum(prefix[pos : pos + 1]):
                return False
            pos += 1  # a symbol or a blank
    return True


def opens_item_text(prefix: str) -> bool:
    """`prefix` stands before an item's text: symbols alone, or a run of written markers and nothing else."""
    return not any(ucd.isalnum(ch) for ch in prefix) or is_marker_run(prefix)


def starts_item(line: str) -> bool:
    """Whether `line` opens with a written marker followed by a blank (or a CJK stop) and text."""
    s = line.lstrip()
    m = _MARKER.match(s)
    if m is None or m.end() == len(s):
        return False
    end = m.end()
    return ucd.isspace(s[end : end + 1]) or s[end - 1] in STOP_NEEDS_NO_BLANK
