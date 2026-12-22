"""The dispatch of the unit-test scorer: `TYPES` maps a test's `test_type` to its parameter NamedTuple and its
runner, `VALID` holds what a type's parameters must satisfy beyond their types, and `run` gives one test's
verdict on one output's view.

A runner is a pure function of the parameters and one output's view, returning whether the test passed and,
if not, why. Each family of test types lives in its own module (see `__init__`); nothing is matched here.
"""

import importlib
from collections.abc import Callable
from typing import Any, NamedTuple

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, reader, views
from omni_parse_bench.scorers.unit_tests import ops, schema
from omni_parse_bench.scorers.unit_tests.schema import Mark

_FORMAT_MIN_LETTERS = 3
_PKG = "omni_parse_bench.scorers.unit_tests"


def _mod(name: str):
    return importlib.import_module(f"{_PKG}.{name}")


# --------------------------------------------------------------------------- negative tests and silence


def _dispatch(test_type: str, params: Any, view: Any) -> Mark:
    entry = TYPES.get(test_type)
    if entry is not None and isinstance(params, entry[0]):
        return entry[1](params, view)
    for cls, runner in TYPES.values():
        if isinstance(params, cls):
            return runner(params, view)
    raise TypeError(f"no runner for expanded form {type(params).__name__}")


def run(test_type: str, params: Any, view: Any) -> Mark:
    """One test's verdict on its output's view: its runner's, dispatched through the `TYPES` registry.
    A test that only says what the output must not hold (`absent`, `no_excess_repeats`, `layout_absent`,
    `max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `alt_text`) passes an output with nothing in it:
    nothing written is nothing wrong written. See docs/scoring/README.md, "Empty output"."""
    if chain.page_cache() is None:
        with chain.page_run():
            return _dispatch(test_type, params, view)
    return _dispatch(test_type, params, view)


# --------------------------------------------------------------------------- registry

Runner = Callable[[Any, Any], Mark]


class _Spec(NamedTuple):
    """Where a test type's parameter class and its runner live."""

    cls_module: str
    cls: str
    runner_module: str
    runner: str


_SPECS: dict[str, _Spec] = {
    "present": _Spec("schema", "Present", "text_claims", "present"),
    "absent": _Spec("schema", "Absent", "text_claims", "absent"),
    "blank_field": _Spec("schema", "BlankField", "blank_fields", "blank_after"),
    "order": _Spec("text_claims", "Order", "text_claims", "order"),
    "repeat": _Spec("repeat", "Repeat", "repeat", "repeat"),
    "page_near_empty": _Spec("empty_page", "PageNearEmpty", "empty_page", "page_near_empty"),
    "no_excess_repeats": _Spec("no_excess", "NoExcessRepeats", "no_excess", "no_excess_repeats"),
    "no_invented_text": _Spec("no_invented", "NoInventedText", "no_invented", "no_invented_text"),
    "table_cell": _Spec("table_cells", "TableCell", "table_cells", "table_cell"),
    "layout_kind": _Spec("layout", "LayoutKind", "layout", "layout_kind"),
    "layout_absent": _Spec("layout", "LayoutAbsent", "layout", "layout_absent"),
    "format": _Spec("format_marks", "Format", "format_marks", "format_mark"),
    "max_tables": _Spec("table_shape", "MaxTables", "table_shape", "max_tables"),
    "empty_cell_ratio": _Spec("table_shape", "EmptyCellRatio", "table_shape", "empty_cell_ratio"),
    "no_block_in_cell": _Spec("table_shape", "NoBlockInCell", "table_shape", "no_block_in_cell"),
    "table_shape": _Spec("table_shape", "TableShape", "table_shape", "table_shape"),
    "list_markers": _Spec("list_markers", "ListMarkers", "list_markers", "list_markers"),
    "heading_levels": _Spec("headings", "HeadingLevels", "headings", "heading_levels"),
    "figure_text": _Spec("figure", "FigureText", "figure", "figure_text"),
    "alt_text": _Spec("figure", "AltText", "figure", "alt_text"),
}

TYPES: dict[str, tuple[type, Runner]] = {
    k: (
        getattr(_mod(spec.cls_module), spec.cls),
        getattr(_mod(spec.runner_module), spec.runner),
    )
    for k, spec in _SPECS.items()
}


def _valid_format(t: Any) -> bool:
    """Validate a `format` test's parameters (`docs/scoring/format.md`)."""
    span_letters = ops.span_alnum_count(t.span)
    ctx_letters = ops.span_alnum_count((t.before or "") + (t.after or ""))
    marks_set, absent_set = set(t.marks), set(t.absent)
    fg = ops.gap_folded(t.span)
    return (
        t.max_diffs == 0
        and (span_letters > 0 or (bool(fg) and all(c in classes.FOOTNOTE_MARKS for c in fg)))
        and bool(t.marks or t.absent)
        and not (marks_set & absent_set)
        and len(marks_set) == len(t.marks)
        and len(absent_set) == len(t.absent)
        and not ((marks_set | absent_set) - set(classes.FORMAT_MARK_KINDS))
        and not ({"sup", "sub"} <= marks_set)
        and (span_letters >= _FORMAT_MIN_LETTERS or ctx_letters > 0)
    )


# What a test type's parameters must satisfy beyond their types, checked when a test is loaded.
VALID_PRESENT: tuple[Callable[[Any], bool], str] = (
    lambda t: not isinstance(t.content, schema.Number) or reader.number_claim(t.content.number) is not None,
    "a number must read as one number, e.g. 1,240.00 or -4.8%",
)

VALID: dict[str, tuple[Callable[[Any], bool], str]] = {
    "present": VALID_PRESENT,
    "repeat": (lambda t: t.expected_count >= 0, "expected_count must be a whole number, 0 or more"),
    "page_near_empty": (lambda t: t.max_chars >= 0, "max_chars must be a whole number, 0 or more"),
    "format": (
        _valid_format,
        "a format test has no edit budget (max_diffs 0), a span with a letter or digit (or only "
        "footnote symbols, with a context that has one), marks, absent marks or both (none in both), "
        f"distinct kinds of {classes.FORMAT_MARK_KINDS} (a span is not both superscript and "
        "subscript), and a context with a letter or digit when its span has fewer than 3",
    ),
    "figure_text": VALID_PRESENT,
    "layout_kind": (
        lambda t: bool(t.content.place) and t.kind in views.LABELS,
        f"its content needs a place, and its kind must be one of {views.LABELS}",
    ),
}
