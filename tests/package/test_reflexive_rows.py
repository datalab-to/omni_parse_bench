"""Reflexivity (mutation controls, 726-row set): a gold scored as its own output passes.
These rows passed once and a later draft failed 486 of the 726, so a law on gold spaces is
only right if every row here still passes."""
from __future__ import annotations

import json

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold
from support.paths import TESTS_DIR

ROWS = [
    json.loads(line)
    for line in (TESTS_DIR / "data" / "reflexive_rows.jsonl").read_text().splitlines()
]


@pytest.mark.parametrize("row", ROWS, ids=[r["id"] for r in ROWS])
def test_a_gold_scored_as_its_own_output_passes(row):
    tests = gold.parse("p", {"tests": [row["test"]]})
    verdict = score({"html": row["html"]}, tests)[0]
    assert str(verdict.result).lower() == "pass"
