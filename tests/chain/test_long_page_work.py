"""A long page is graded with work linear in its words, the glued-text re-reading of a
gold space (`chain.role_change`) is done once per distinct pair of neighbors, not once per cell pass (BUG-E
/ N4a: 3000 words took 25 s). Counts calls, so it does not depend on the machine."""

import uuid

from omni_parse_bench import score
from omni_parse_bench.chain.cell_build import roles
from omni_parse_bench.scorers.unit_tests import tests as gold


def _grade(page: str) -> list[str]:
    g = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "no_excess_repeats",
                    "output_type": "html",
                    "derivation": "text_layer",
                    "tags": [],
                    "args": {"content": {"text": page, "max_diffs": 0}},
                    "settings": {},
                }
            ]
        },
    )
    return [score({"html": h}, g)[0].result for h in (f"<p>{page}</p>", f"<p>{page} {page}</p>")]


def _norm_reads(words: int, monkeypatch) -> int:
    tag = uuid.uuid4().hex[:6]  # distinct neighbors, so no earlier test's cache serves them
    page = " ".join(f"w{tag}{i}" for i in range(words))
    calls = []
    real = roles.norm_read  # `roles_differ` calls it from its own module
    monkeypatch.setattr(roles, "norm_read", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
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
