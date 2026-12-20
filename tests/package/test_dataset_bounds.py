"""Unit tests for bounded dataset-mode execution, sharding, stratification, and compare.score kwargs."""

from __future__ import annotations

import time

import pytest
from env_suites.dataset._bounds import (
    PageTimeoutError,
    RunBudgetExceededError,
    parse_shard,
    run_bounded,
    shard_slice,
)
from env_suites.dataset._sample import build_pools, sample_tests, stratum_of_test
from support.answers import fixture_tests

from omni_parse_bench import work
from omni_parse_bench.scorers.unit_tests import compare, runners, tests as gold


def test_parse_shard_and_disjoint_union() -> None:
    assert parse_shard("0/1") == (0, 1)
    assert parse_shard("2/5") == (2, 5)
    for bad in ("", "1/1", "-1/2", "a/2", "0/0", "0/1/2"):
        with pytest.raises(ValueError):
            parse_shard(bad)

    items = list(range(37))
    parts = [shard_slice(items, f"{i}/5") for i in range(5)]
    flat = [x for p in parts for x in p]
    assert sorted(flat) == items
    assert len(flat) == len(set(flat))


def test_page_timeout_error_format() -> None:
    def _slow(_item, _state):
        time.sleep(0.5)
        return []

    with pytest.raises(PageTimeoutError) as exc_info:
        run_bounded(
            "reflexivity",
            [("pg_9", "t_42")],
            _slow,
            item_id=lambda x: x,
            item_timeout_s=0.05,
            deadline=time.monotonic() + 5.0,
            shard="1/4",
        )
    msg = str(exc_info.value)
    assert "TIMEOUT check=reflexivity" in msg
    assert "page_id=pg_9" in msg
    assert "test_id=t_42" in msg
    assert "shard=1/4" in msg
    assert "progress=0/1" in msg


def test_run_budget_exceeded_error_format() -> None:
    with pytest.raises(RunBudgetExceededError) as exc_info:
        run_bounded(
            "gold_lint",
            [("pg_1", "t_1")],
            lambda _item, _state: [],
            item_id=lambda x: x,
            item_timeout_s=5.0,
            deadline=time.monotonic() - 1.0,
            shard="0/2",
        )
    msg = str(exc_info.value)
    assert "BUDGET_EXCEEDED check=gold_lint" in msg
    assert "next_page_id=pg_1" in msg
    assert "next_test_id=t_1" in msg
    assert "shard=0/2" in msg
    assert "progress=0/1" in msg


def test_stratified_sample_is_deterministic_and_bounded_per_type() -> None:
    fixtures = fixture_tests()
    a = sample_tests(fixtures, per_type=2, seed=0)
    b = sample_tests(fixtures, per_type=2, seed=0)
    assert a == b
    counts: dict[str, int] = {}
    for t in a:
        s = stratum_of_test(t)
        counts[s] = counts.get(s, 0) + 1
    assert counts and all(n <= 2 for n in counts.values())
    pools = build_pools(fixtures)
    assert pools.tests == tuple(fixtures)
    assert pools.text and pools.order and pools.cell


def test_compare_score_keyword_arguments(monkeypatch) -> None:
    spec = {
        "id": "t1",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "alpha beta", "max_diffs": 0}},
        "settings": {},
    }
    [t] = gold.parse("p", {"tests": [spec]})

    [v_plain] = compare.score({"html": "<p>gamma</p>"}, [t], explain=False)
    [v_explain] = compare.score({"html": "<p>gamma</p>"}, [t], explain=True)
    assert v_plain.result == v_explain.result == "fail"
    assert v_plain.why.startswith("[chain] ")

    real_run = runners.run
    monkeypatch.setattr(runners, "run", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError, match="boom"):
        compare.score({"html": "<p>alpha beta</p>"}, [t], raise_errors=True)
    [v_caught] = compare.score({"html": "<p>alpha beta</p>"}, [t], raise_errors=False)
    assert v_caught.result == "fail" and v_caught.why.startswith(compare.SCORER_ERROR)
    monkeypatch.setattr(runners, "run", real_run)

    for key in ("diff_cells_per_char", "diff_cells_floor", "emit_runs_per_char", "states_per_cell_pair"):
        monkeypatch.setitem(work.BOUNDS, key, 0)
    with pytest.raises(work.WorkBoundExceeded):
        compare.score({"html": "<p>alpha beta</p>"}, [t], enforce_work=True, raise_errors=True)
    [v_bounded] = compare.score({"html": "<p>alpha beta</p>"}, [t], enforce_work=False)
    assert compare.BOUNDED in v_bounded.why
