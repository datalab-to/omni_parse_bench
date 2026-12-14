"""The gold file's `"blank": true` (docs/scoring/README.md, "Empty output"): its loader checks,
and what it changes."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold

ABSENT = {
    "id": "a",
    "test_type": "layout_absent",
    "output_type": "blocks",
    "derivation": "authored",
    "tags": [],
    "args": {},
    "settings": {"kinds": ["figure"]},
}


def test_blank_is_true_or_left_out():
    assert [t.blank for t in gold.parse("p", {"tests": [ABSENT], "blank": True})] == [True]
    assert [t.blank for t in gold.parse("p", {"tests": [ABSENT]})] == [False]
    for bad in (False, "yes", 1, None):
        with pytest.raises(ValueError, match="'blank' is true or left out"):
            gold.parse("p", {"tests": [ABSENT], "blank": bad})
    with pytest.raises(ValueError, match="unknown keys"):
        gold.parse("p", {"tests": [ABSENT], "empty": True})


def test_a_blank_marker_reads_missing_blocks_as_none_and_a_failed_page_still_fails():
    page = gold.parse("p", {"tests": [ABSENT], "blank": True})
    assert [(v.result, v.why) for v in score({"html": "<p>x</p>"}, page)] == [("pass", "")]
    assert [(v.result, v.why) for v in score({}, page)] == [("fail", "no blocks output")]
    assert [(v.result, v.why) for v in score({"html": "<p>x</p>"}, gold.parse("p", {"tests": [ABSENT]}))] == [
        ("fail", "no blocks output")
    ]
