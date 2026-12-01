"""Mutants that the first Mark-position rework (a5f95dd) rejected and 5ac8537 accepted (mutation run full12):
markup, no-break spaces, entities, dashes beside a Mark must stay free edits (spec v1.5m-A/B/C: marks are
compared on the aligned cells after free folds)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from omni_parse_bench import score, switches
from omni_parse_bench.scorers.unit_tests import tests as gold

ROWS = [
    json.loads(line)
    for line in (Path(__file__).parent / "data" / "mark_rework_rows.jsonl").read_text().splitlines()
]
BASE = {"output_type": "html", "derivation": "authored", "settings": {}, "tags": ["eng"]}


@pytest.mark.parametrize("row", ROWS, ids=[r["id"] for r in ROWS])
def test_a_free_edit_beside_a_mark_keeps_the_verdict(row):
    with switches.set_all(True):
        tests = gold.parse("p", {"tests": [BASE | row["test"]]})
        verdict = score({"html": row["html"]}, tests)[0]
    assert str(verdict.result).lower() == row["expect"]
