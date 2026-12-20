"""A raised run and a lowered run side by side on one base are one stack, written in one order.

Unicode and plain HTML cannot draw a stack (a raised run above a lowered one on one base), so a raised run
and a lowered run that touch, right after a base, are the stack in any spelling (`x²₂`, `x₂²`,
`x<sup>2</sup><sub>2</sub>`, `x<sub>2</sub><sup>2</sup>`; `x_2^2` and `x^2_2` in maths already read so). The
builder writes every such pair lowered first, then raised, as it emits the tokens of a line, for a claim and
for a page alike. A raised run apart from the lowered one, by a blank or by another cell, is no stack: its
order is as drawn.
"""

from itertools import chain
from operator import attrgetter
from typing import NamedTuple

from ..classes import LOWERED_GLYPHS, RAISED_GLYPHS, READER_SCRIPT_TAGS, script_glyph_form
from .. import ucd
from .records import MARK, QTY, SYM, WORD

_BASES = (WORD, QTY)
_FORMS = READER_SCRIPT_TAGS
_GLYPHS = frozenset(RAISED_GLYPHS + LOWERED_GLYPHS)
_SCRIPTS = (WORD, QTY, SYM, MARK)  # (the form of each character is checked: a raised letter run is a Word)


class Record(NamedTuple):
    """A line record emitted by the builder before token creation."""

    cls: str
    text: str
    canon: str
    markup: frozenset[str]
    script: str
    math: bool
    soft: bool
    marks: object
    opt_mark: bool = False
    sign_after: bool = False
    typo_dash: bool = False
    inline_mark: bool = False
    folded_dash: bool = False
    comb_site: int | None = None
    colspan: int | None = None
    in_figure: bool = False
    in_figure_region: bool = False
    in_table_caption: bool = False
    hex_literal: bool = False
    tab: bool = False
    fullwidth_sep: bool = False
    wrap_ok: bool = False
    left_operand: bool = False
    pm_value_before: bool = False
    group_only: bool = False
    format_marks: tuple = ()  # (the format view of `marks` where it differs: `recscan.split_wrapped`)


def script_form(record: Record) -> str | None:
    """`sup` or `sub` when the reading draws every character of the token in that form, else None: its
    markup, or a script glyph (a baseline line's format marks keep a script its reading does not)."""
    cls, text, marks = record.cls, record.text, record.marks
    if cls not in _SCRIPTS or not text or type(marks) is not tuple:
        return None
    if cls != MARK and not (record.markup & _FORMS) and _GLYPHS.isdisjoint(text):
        return None  # (nothing written raised or lowered: the common token, rejected cheaply)
    for form in READER_SCRIPT_TAGS:
        if form in record.markup or all(script_glyph_form(ch) == form for ch in text):
            return form
    if cls == MARK and all(ucd.isdigit(ch) for ch in text):
        return "sup"  # (a footnote mark of digits is a raised run)
    return None


def _written_in_a_form(records: tuple[Record, ...]) -> bool:
    """Whether any token of the line is written raised or lowered (a mark, a markup or a glyph): a line with
    none holds no stack, decided in a few passes of the builtins over the line, not token by token."""
    marks = tuple(map(attrgetter("marks"), records))
    if set(map(type, marks)) - {tuple}:
        return True  # (a maths token reads its marks when asked: it may hold a form)
    forms = frozenset().union(*map(attrgetter("markup"), records), *chain.from_iterable(marks))
    return not _FORMS.isdisjoint(forms) or not _GLYPHS.isdisjoint("".join(map(attrgetter("text"), records)))


def canonical(records: tuple[Record, ...]) -> tuple[Record, ...]:
    """The records of a line with each stack (a base, a raised run, then a lowered run, no blank between)
    written lowered first, then raised."""
    if not _written_in_a_form(records):
        return records
    out = list(records)
    i = 1
    while i + 1 < len(out):
        base, a, b = out[i - 1], out[i], out[i + 1]
        if (
            base.cls in _BASES
            and script_form(a) == "sup"
            and script_form(b) == "sub"
            and script_form(base) is None
        ):
            out[i], out[i + 1] = b, a
            i += 2
        else:
            i += 1
    return tuple(out)
