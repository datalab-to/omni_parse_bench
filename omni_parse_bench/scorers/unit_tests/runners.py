"""The dispatch of the unit-test scorer: `TYPES` maps a test's `test_type` to its parameter NamedTuple and its
runner, `VALID` holds what a type's parameters must satisfy beyond their types, and `run` gives one test's
verdict on one output's view.

A runner is a pure function of the parameters and one output's view, returning whether the test passed and,
if not, why. Each family of test types lives in its own module (see `__init__`); nothing is matched here.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from omni_parse_bench.math import marks
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    blank_fields, empty_page, format_structure, layout_format, no_excess, numbers, repeat, schema,
    table_cells, table_shape, text_claims, verbatim,
)

Mark = tuple[bool, str]                            # passed, and why not


def present(t: text_claims.Present, v: views.Html) -> Mark:
    """A text claim, in the way its settings ask: a known-wrong reading is not found (`absent`), a form
    field's label is followed by nothing (`blank_after`), any other content is found (`found`)."""
    if t.absent:
        return text_claims.absent(t, v)
    return blank_fields.blank_after(t, v) if t.blank_after else text_claims.found(t.content, v)


# --------------------------------------------------------------------------- negative tests need an output


def negative(params: Any) -> bool:
    """Whether a test only says what the output must not hold, so that an empty output passes it by writing
    nothing: the rows of `schema` whose gate is `blank` (`present` with `{"absent": true}`,
    `no_excess_repeats`, `layout_absent`, `table_shape`). Every other type needs a positive reading (its text,
    cell, anchor or kind) and fails an empty output already."""
    kinds = {text_claims.Present: "present", no_excess.NoExcessRepeats: "no_excess_repeats",
             layout_format.LayoutAbsent: "layout_absent"}
    kinds[table_shape.TableShape] = "table_shape"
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
    "present": (text_claims.Present, present),
    "order": (text_claims.Order, text_claims.order),
    "repeat": (repeat.Repeat, repeat.repeat),
    "page_near_empty": (empty_page.PageNearEmpty, empty_page.page_near_empty),
    "verbatim": (verbatim.Verbatim, verbatim.verbatim),
    "no_excess_repeats": (no_excess.NoExcessRepeats, no_excess.no_excess_repeats),
    "table_cell": (table_cells.TableCell, table_cells.table_cell),
    "layout_kind": (layout_format.LayoutKind, layout_format.layout_kind),
    "layout_absent": (layout_format.LayoutAbsent, layout_format.layout_absent),
    "format": (layout_format.Format, layout_format.format_mark),
    "table_shape": (table_shape.TableShape, table_shape.table_shape),
    "list_markers": (format_structure.ListMarkers, format_structure.list_markers),
    "code_block": (format_structure.CodeBlock, format_structure.code_block),
}


# What a test type's parameters must satisfy beyond their types, checked when a test is loaded.
VALID: dict[str, tuple[Callable[[Any], bool], str]] = {
    "present": (lambda t: not isinstance(t.content, text_claims.Number)
                or numbers.number(t.content.number) is not None,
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
    "code_block": (lambda t: 1 <= t.min_lines <= t.max_lines,
                   "min_lines must be a whole number from 1, and max_lines at least min_lines"),
    "layout_kind": (lambda t: bool(t.content.place) and t.kind in views.LABELS,
                    f"its content needs a place, and its kind must be one of {views.LABELS}"),
}
