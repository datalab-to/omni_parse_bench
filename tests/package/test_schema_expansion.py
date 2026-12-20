
"""Target schema parameter expansion equivalence against older test forms."""

from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench.scorers.unit_tests import lint
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _t(kind, args, settings=None, output="html"):
    return {
        "id": "a",
        "test_type": kind,
        "output_type": output,
        "derivation": "authored",
        "tags": ["Latn", "eng"],
        "args": args,
        "settings": settings or {},
    }


_TX = {"text": "Johnathan Quincy Smithers", "max_diffs": 2}
_LB = {"text": "Name:", "max_diffs": 0}
_SPAN = {"text": "Total due", "max_diffs": 0}
PAIRS = {
    "absent": (_t("absent", {"content": _TX}), _t("present", {"content": _TX}, {"absent": True})),
    "blank_field": (
        _t("blank_field", {"label": _LB}),
        _t("present", {"content": _LB}, {"blank_after": True}),
    ),
    "count": (
        _t("repeat", {"content": _LB, "count": {"value": 3}}),
        _t("repeat", {"content": _LB}, {"expected_count": 3}),
    ),
    "max_tables": (_t("max_tables", {"max": {"value": 2}}), _t("max_tables", {}, {"max_tables": 2})),
    "empty_cell_ratio": (
        _t("empty_cell_ratio", {"max": {"value": 0.5}}),
        _t("empty_cell_ratio", {}, {"max_empty_cell_ratio": 0.5}),
    ),
    "layout_absent": (
        _t("layout_absent", {"kinds": {"value": ["table"]}}, output="blocks"),
        _t("layout_absent", {}, {"kinds": ["table"]}, output="blocks"),
    ),
    "format_marks": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True}}}),
        _t("format", {"span": _SPAN}, {"marks": ["bold"]}),
    ),
    "format_forbidden": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"italic": False}}}),
        _t("format", {"span": _SPAN}, {"absent": ["italic"]}),
    ),
    "format_mixed": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True, "italic": False}}}),
        _t("format", {"span": _SPAN}, {"marks": ["bold"], "absent": ["italic"]}),
    ),
}


@given(st.sampled_from(sorted(PAIRS)))
def test_a_test_in_the_target_schema_loads_and_its_older_form_reads_as_the_same_test(name):
    """A test written in the 1.0 schema loads cleanly with no lint hits. Its older form (the published v1.0
    dataset writes it) loads as the same test, except `format`, which has one form only."""
    new_raw, old_raw = PAIRS[name]
    new = _tests.parse("p", {"tests": [new_raw]})[0]
    page = SimpleNamespace(page_id="p", suite="synth_exact")
    assert not lint.lint([page], [new], strict=True), name
    if name.startswith("format"):
        with pytest.raises(ValueError):
            _tests.parse("p", {"tests": [old_raw]})
        return
    old = _tests.parse("p", {"tests": [old_raw]})[0]
    assert (old.test_type, old.params) == (new.test_type, new.params), name
    zero = _t("repeat", {"content": _LB, "count": {"value": 0}})
    assert _tests.parse("p", {"tests": [zero]})[0].params.expected_count == 0
