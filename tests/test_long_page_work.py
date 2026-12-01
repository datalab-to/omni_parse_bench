"""A long page is graded with work linear in its words, whatever the switches: the glued-text re-reading of a
gold space (`chain._role_change`) is done once per distinct pair of neighbours, not once per cell pass (BUG-E
/ N4a: 3000 words took 25 s with every switch on). Counts calls, so it does not depend on the machine."""
from __future__ import annotations

import contextlib
import json
import uuid
from pathlib import Path

from omni_parse_bench import chain, score, switches
from omni_parse_bench.scorers.unit_tests import tests as gold


def _grade(page: str) -> list[str]:
    g = gold.parse("p", {"tests": [{"id": "a", "test_type": "no_excess_repeats", "output_type": "html",
                                    "derivation": "text_layer",
                                    "tags": [],
                                    "args": {"content": {"text": page, "max_diffs": 0}},
                                    "settings": {}}]})
    return [score({"html": h}, g)[0].result for h in (f"<p>{page}</p>", f"<p>{page} {page}</p>")]


def _norm_reads(words: int, monkeypatch) -> int:
    tag = uuid.uuid4().hex[:6]  # distinct neighbours, so no earlier test's cache serves them
    page = " ".join(f"w{tag}{i}" for i in range(words))
    calls = []
    real = chain._norm_read
    monkeypatch.setattr(chain, "_norm_read", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    with switches.set_all(True):
        assert _grade(page) == ["pass", "fail"]
    return len(calls)


def test_the_glued_reading_of_a_gap_is_made_once_per_pair_of_neighbours(monkeypatch):
    n = 300
    # two readings (spaced, glued) of each of the n - 1 gaps; not once more for the page printed twice or per
    # cell pass
    assert _norm_reads(n, monkeypatch) <= 2 * n + 20


def test_the_work_is_linear_in_the_words(monkeypatch):
    small, large = _norm_reads(200, monkeypatch), _norm_reads(400, monkeypatch)
    assert large <= 2.2 * small


def test_the_rule_set_is_the_switches_asked_one_by_one(monkeypatch):
    names = tuple(switches.SWITCHES)
    # the environment alone, asked again
    for text in ("", "all", "osa,-marks_free", "all,-space_charged,-space_charged_words", "none,osa"):
        monkeypatch.setenv("OPB_SWITCHES", text)
        assert switches.enabled(names) == frozenset(n for n in names if switches.on(n))
        assert switches.enabled(names) == frozenset(n for n in names if switches.on(n))
    for ctx in (switches.set_all(True), switches.set_all(False), switches.using(osa=True, marks_free=False),
                switches.pinned(space_charged=False, space_charged_words=False)):
        with ctx:
            assert switches.enabled(names) == frozenset(n for n in names if switches.on(n))
    with (
        switches.set_all(True),
        switches.pinned(space_charged=False, space_charged_words=False),
        switches.using(osa=False),
    ):
        assert switches.enabled(names) == frozenset(n for n in names if switches.on(n))
        assert "space_charged" not in switches.enabled(names) and "osa" not in switches.enabled(names)


def test_the_caches_do_not_carry_one_switch_state_into_another():
    """One process, one input, three switch states in turn (and again): each verdict is the one a fresh state
    gives."""
    rows = [(r["html"], r["test"]) for name in ("reflexive_rows", "mark_rework_rows")
            for r in map(
                json.loads, (Path(__file__).parent / "data" / f"{name}.jsonl").read_text().splitlines(),
            )]
    rows += [
        (
            "<p>5 m 2 and word1 word2 A-12 b 4K USD .5</p>",
            {
                "id": "x",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "5m 2 and word1word2 A-12b 4KUSD .5", "max_diffs": 1}},
                "settings": {},
            },
        )
    ]
    states = {
        "default": contextlib.nullcontext,
        "all": lambda: switches.set_all(True),
        "partial": lambda: switches.using(space_charged=False, space_charged_words=False, quantity_spec=True),
    }

    def run(state: str) -> list[tuple[str, str]]:
        with states[state]():
            return [
                (r.result, r.why) for h, t in rows
                for r in score({"html": h}, gold.parse("p", {"tests": [t]}))
            ]

    for _name in states:
        chain._roles_differ.cache_clear()
        chain._is_code_text.cache_clear()
        chain._claim_cost.cache_clear()
        chain._read_gold.cache_clear()
    fresh = {}
    for name in states:  # each state on cold caches
        chain._roles_differ.cache_clear()
        chain._is_code_text.cache_clear()
        chain._claim_cost.cache_clear()
        chain._read_gold.cache_clear()
        fresh[name] = run(name)
    for name in ("all", "partial", "default", "all", "default", "partial"):  # warm caches, alternating
        assert run(name) == fresh[name], name
