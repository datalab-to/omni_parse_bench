"""One runner per test type, and the registry that maps a test's `test_type` to it (`TYPES`).

A test type is the structure a test checks (`present`: the content is found; `order`: found before;
`table_cell`: found in a cell, under its headings). It is a NamedTuple of parameters and a runner, a pure
function of the parameters and one output's view, returning whether the test passed and, if not, why.
HTML test types read a `views.Html`; layout test types read a tuple of `views.Block`s. A test type's
constants (a threshold, a fill ratio) are module constants here, never parameters.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from collections.abc import Callable
from typing import Any, NamedTuple


from omni_parse_bench import (
    marks, normalize, quantity, reader, views,
)
from omni_parse_bench.scorers.unit_tests import (
    blank_fields, empty_page, layout_format, no_excess, numbers, schema, table_cells, verbatim,
)
from omni_parse_bench.scorers.unit_tests.text_claims import (
    Number, Order, Present, Text, absent, found, order,
)

Box = views.Box
Block = views.Block
Mark = tuple[bool, str]                            # passed, and why not


# --------------------------------------------------------------------------- text




















def present(t: Present, v: views.Html) -> Mark:
    if t.absent:
        return absent(t, v)
    return blank_fields.blank_after(t, v) if t.blank_after else found(t.content, v)


# --------------------------------------------------------------------------- known-wrong readings









# --------------------------------------------------------------------------- blank form fields





































class Repeat(NamedTuple):
    content: Text | Number      # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int


def repeat(t: Repeat, v: views.Html) -> Mark:
    """Count non-overlapping places where present finds the same claim."""
    from omni_parse_bench import chain

    text = t.content.number if isinstance(t.content, Number) else t.content.text
    point = chain.CASED if isinstance(t.content, Text) and t.content.exact_case else chain.WORDS
    gold, out = chain.tokens_of_gold(text), chain.tokens_of_output(v.html)
    windows = sorted(chain.windows(gold, out, point, 0), key=lambda w: (w.first, w.last))
    count, end = 0, -1
    for window in windows:
        if window.first > end:
            count += 1
            end = window.last
    return _mark(count == t.expected_count, f"{text[:50]!r} appears {count}x, not {t.expected_count}x")


@functools.lru_cache(maxsize=64)
def _number_lines(html: str, marks: bool = False) -> tuple[str, ...]:
    """The lines a page shows without alt text, for counting numbers: its text view with each block and each
    <br> a line of its own, a footnote marker (`<sup>2</sup>`, `[2]`) and a list's numbers left out, each line
    folded. A line is the unit because a space groups digits ("12 500") and a block break is a space to
    fold. With `marks`, a footnote marker is kept, as `present` reads it (a spaced number)."""
    page = re.sub(r"<br\s*/?>", views.BREAK, re.sub(r"<(/?)ol\b", r"<\1ul", html, flags=re.I), flags=re.I)
    q = views.reading(views.Seq(page), alt=False, marks=marks)
    # case kept: an ISO code is upper case
    return tuple(line if marks else normalize.unmarked_cased(line) for line in q.s.split(views.BREAK))


def _number_copies(text: str, v: views.Html) -> int:
    """How many copies of the number `text` the page holds: the places `_number_found` accepts, each counted
    once (a copy is a match of `_number_pattern` with the gold's sign and, if the gold has one, its percent
    sign), counted line by line (`_number_lines`). Matches never overlap and are bounded by non-digits, so
    12.5 is not a copy inside 12.5.7. A gold of plain or space-grouped digits ("500", "12 500") is also no
    copy where a group of digits continues across a space: 500 is not a copy in "12 500" and neither is 12 (a
    gold of three digits is not preceded by a number of up to three digits and a space, a gold is not followed
    by a space and three digits). `present` is more lenient on both counts."""
    n = numbers.number(text)
    if n is None:
        raise ValueError(f"invalid repeat number: {text!r}")
    given = numbers.NUMBER.match(text.strip())
    written = given["body"]
    pattern, plain = _number_pattern(written), re.sub(r"\s", " ", written)
    # digits that a further group could continue, and ones that are themselves a group to continue
    grouped = bool(re.fullmatch(r"\d{1,3}(?: \d{3})*", plain))
    starts_group = grouped and bool(re.match(r"\d{3}(?: |$)", plain))
    copies = 0
    gold_currency = bool(given["cur"])  # a gold `$1` counts the qualified copies of itself
    # Note: a gold written with spaces ("12 500") has a place between its groups where a footnote marker could
    # be dropped and join two numbers that `present` reads as two ("12<sup>2</sup> 500"), so it is counted on
    # the lines with their markers kept; a marker after it ("12 500<sup>1</sup>") is still not a group
    for line in _number_lines(v.html, " " in plain):
        line = line.translate(_NUM_CLEAN)
        for m in pattern.finditer(line):
            if ((m["pre"] or "").strip() == "-") != n.negative or not (m["pct"] or not n.percent):
                continue
            if (
                
                    bool(m["pct"]) != n.percent or _unit_follows(line, m.end())
                    or (
                        bool(_CURRENCY_FIRST.match(m[0])) or _currency_around(line, m.start(), m.end())
                    ) != gold_currency
                
            ):
                # 1117 real1 (R17): a bare Number is no copy of a qualified quantity (`$1,500`, `100%`, `100
                # kg`), as `present` finds it
                continue
            if (
                re.match(r"[/\u2044]\d", line[m.end():])
                and not re.search(r"\d[/\u2044]$", line[:m.start()])
            ):
                # 1117 (A): the numerator of a fraction (`(102/635)`) is no copy of the Number; only a glued
                # a/b is a Fraction (`6351 / 409` is Number, Sym, Number)
                continue
            if _glued_to_letters(line, m):
                # fix list (4): digits inside a glued code (`SNUVR220803`) or a glued quantity (`75亿`) are no
                # copy, as the reader's tokens have it
                continue
            if (starts_group and re.search(r"(?<![\w.,])\d{1,3}(?: \d{3})* $", line[:m.start()])
                    or grouped and re.match(r" \d{3}(?!\w)", line[m.end():])):
                continue
            copies += 1
    return copies


def _unit_follows(line: str, at: int) -> bool:
    """Whether a unit or percent sign follows the number that ends at `at` (R17: the number is then no bare
    Number). A unit after a blank that the reader leaves a word (`spaced_end`, spec 2.5:
    `as`, `am`, `pm`; a chain glued to more letters or digits, `428 ml min1`) is no unit (`P < 0.05 as
    compared`)."""
    if not _UNIT_AFTER_CASED.match(line, at):
        return False
    if at < len(line) and line[at] in " \u00a0\u202f\u2009" and reader._spec_spaced_end(line, at) is None:
        word = line[at + 1 : at + 1 + len(_UNIT_AFTER_CASED.match(line, at)[0].strip())]
        # only a lower-case P word the reader leaves a word is no unit (`as`); a unit outside P cut by the
        # identifier guard (`428 ml min1`) still binds (2.5 item 5), an upper-case member of P (`123 ET`)
        # stays one, as the pinned test has it
        return word not in quantity.RESERVED or not word.islower()
    return True


def _glued_to_letters(line: str, m: re.Match) -> bool:
    """Whether the number of the match has a letter glued right before its digits (a code: `SNUVR220803`) or
    right after them (`75亿`)."""
    body_start = m.start() + len(m.group("pre") or "")
    before = line[body_start - 1] if body_start > 0 else ""
    after = line[m.end()] if m.end() < len(line) else ""
    cur = m[0][:1] in "$€£¥" if m[0] else False
    return (bool(before) and before.isalpha() and not cur) or bool(after) and after.isalpha()














# --------------------------------------------------------------------------- negative tests need an output


def negative(params: Any) -> bool:
    """Whether a test only says what the output must not hold, so that an empty output passes it by writing
    nothing: the rows of `schema` whose gate is `blank` (`present` with `{"absent": true}`,
    `no_excess_repeats`, `layout_absent`). Every other type needs a positive reading (its text, cell, anchor
    or kind) and fails an empty output already."""
    kinds = {Present: "present", no_excess.NoExcessRepeats: "no_excess_repeats",
             layout_format.LayoutAbsent: "layout_absent"}
    name = kinds.get(type(params))
    return name is not None and schema.variant(name, params).gate == schema.BLANK


def silent(view: Any) -> bool:
    """Whether the output holds nothing a reader sees: an html output with no characters outside image alt
    text (`page_near_empty` at 0, so an image alone is silent), a blocks output with no block."""
    return empty_page.characters(view) == 0 if isinstance(view, views.Html) else not view


SILENT = ("no output: a test of what the page does not hold passes only an output that writes something, "
          "unless the page is blank (a page_near_empty test)")


def run(test_type: str, params: Any, view: Any, blank: bool = False) -> Mark:
    """One test's verdict on its output's view: its runner's, except that a negative test fails an empty
    output (`SILENT`) unless `blank`, the page's gold holding a `page_near_empty` test. See
    docs/scoring/README.md, "Empty output"."""
    if not blank and negative(params) and silent(view):
        return False, SILENT
    return TYPES[test_type][1](params, view)


# --------------------------------------------------------------------------- closed regions
































# --------------------------------------------------------------------------- repeated text

# --------------------------------------------------------------------------- tables












# --------------------------------------------------------------------------- layout












# --------------------------------------------------------------------------- format






# --------------------------------------------------------------------------- registry

Runner = Callable[[Any, Any], Mark]

TYPES: dict[str, tuple[type, Runner]] = {
    "present": (Present, present),
    "order": (Order, order),
    "repeat": (Repeat, repeat),
    "page_near_empty": (empty_page.PageNearEmpty, empty_page.page_near_empty),
    "verbatim": (verbatim.Verbatim, verbatim.verbatim),
    "no_excess_repeats": (no_excess.NoExcessRepeats, no_excess.no_excess_repeats),
    "table_cell": (table_cells.TableCell, table_cells.table_cell),
    "layout_kind": (layout_format.LayoutKind, layout_format.layout_kind),
    "layout_absent": (layout_format.LayoutAbsent, layout_format.layout_absent),
    "format": (layout_format.Format, layout_format.format_mark),
}


# What a test type's parameters must satisfy beyond their types, checked when a test is loaded.
VALID: dict[str, tuple[Callable[[Any], bool], str]] = {
    "present": (lambda t: not isinstance(t.content, Number) or numbers.number(t.content.number) is not None,
                "a number must read as one number, e.g. 1,240.00 or -4.8%"),
    "repeat": (lambda t: t.expected_count > 0, "expected_count must be a positive whole number"),
    "page_near_empty": (lambda t: t.max_chars >= 0, "max_chars must be a whole number, 0 or more"),
    "format": (lambda t: t.max_diffs == 0 and marks.letters(t.span) > 0 and bool(t.marks) != bool(t.absent)
               and len(set(t.marks)) == len(t.marks) and len(set(t.absent)) == len(t.absent)
               and not (set(t.marks) | set(t.absent)) - set(marks.KINDS)
               and not {"sup", "sub"} <= set(t.marks)
               and (marks.letters(t.span) >= 3 or marks.letters((t.before or "") + (t.after or "")) > 0),
               "a format test has no edit budget (max_diffs 0), a span with a letter or digit, exactly one "
               "of "
               f"marks and absent, distinct kinds of {marks.KINDS} (a span is not both superscript and "
               "subscript), and a context with a letter or digit when its span has fewer than 3"),
    "layout_kind": (lambda t: bool(t.content.place) and t.kind in views.LABELS,
                    f"its content needs a place, and its kind must be one of {views.LABELS}"),
}


# --------------------------------------------------------------------------- numbers




def _unit_pattern(flags: int = re.I) -> re.Pattern[str]:
    """What may follow a number as its unit: `%` or `‰`, a unit of two letters or more after one space or
    none, any unit of the glued table right after it."""
    units = reader.QTY_SUFFIX
    long_ = sorted((re.escape(u) for u in units if len(u) >= 2 and u != "in"), key=lambda x: -len(x))
    every = sorted((re.escape(u) for u in units), key=lambda x: -len(x))
    # the text is folded (lower case), so the units are read in any case
    return re.compile(rf" ?(?:[%‰]|(?:{'|'.join(long_)})(?!\w))|(?:{'|'.join(every)})(?!\w)", flags)


# a line that keeps its case binds a unit as the reader does: `123 et` is no `123 ET`
_UNIT_AFTER_CASED = _unit_pattern(0)
_CURRENCY_FIRST = re.compile(r"(?:-|\(\s?)?[$€£¥]")
_CODE_BEFORE = re.compile(r"(?<![^\W\d_])([A-Z]{3})\s?$")
_CODE_AFTER = re.compile(r"\s?([A-Z]{3})(?![^\W\d_])")


def _currency_around(line: str, start: int, end: int) -> bool:
    """Whether the number at `line[start:end]` is a quantity of money as the reader reads one: a currency
    symbol before it (`$100`, `-$5`, `₹100`, `$ 100`) or after it (`100€`), an ISO 4217 code before it
    (`USD100`, `USD 100`) or after it (`100USD`, `100 USD`)."""
    before, after = line[:start], line[end:]
    head = before.rstrip()[-1:] if before[-1:] in " \u00a0" else before[-1:]
    if head and unicodedata.category(head) == "Sc":
        return True
    tail = after.lstrip(" \u00a0")[:1] if after[:1] in " \u00a0" else after[:1]
    if tail == "$" and before.count("$") % 2 == 1:
        # 1117 (2): the '$' that closes a math span (`$ (p = 0.03) $`) is no currency sign of the number
        # inside it
        tail = ""
    if tail and unicodedata.category(tail) == "Sc":
        return True
    b, a = _CODE_BEFORE.search(before), _CODE_AFTER.match(after)
    return bool(b and b[1] in quantity.ISO4217) or bool(a and a[1] in quantity.ISO4217)
_NUM_CLEAN = str.maketrans({"\u00a0": " ", "\u202f": " ", "−": "-", "–": "-", "—": "-"})




def _number_pattern(written: str) -> re.Pattern[str]:
    """The number anywhere in a text, its digits and separators as `written` ("1,240" is not in "1240",
    "1 240" nor "1.240"; a space of any width is a space).

    A number starts after anything but a digit or a digit's separator, so "No.12345" holds 12345, and
    ends before anything but a digit or a separator and a digit, so "12.5" is not in "12.5.7" nor
    "12.5,3", but is in "12.5. Next"; a "-" is its sign only after a non-word character, so "E-4065"
    and "COVID-19" are positive."""
    return re.compile(r"(?<!\d)(?<!\d[.,])(?P<pre>(?<!\w)-(?=[\d$€£¥])|\(\s?)?(?:[$€£¥]\s?)?"
                      + re.escape(written.translate(_NUM_CLEAN)) + r"(?![.,]\d)(?P<pct>\s?%)?\)?(?![\d])")


# --------------------------------------------------------------------------- helpers


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why




































































