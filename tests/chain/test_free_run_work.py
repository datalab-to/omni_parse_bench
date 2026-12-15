"""The work of the search along a run of free cells is bounded (law `free_run`): an insertion run starts from
the states a row holds on entry, so a page that is nothing but raised marks costs a bounded number of steps
for each mark (the run bound), not the square of the page."""

from omni_parse_bench import score, work
from omni_parse_bench.chain import search


def _steps(n: int) -> int:
    test = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "17", "max_diffs": 0}},
        "settings": {},
    }
    from omni_parse_bench.scorers.unit_tests import tests as _tests

    page = "<p>" + " ".join(f"<sup>{100 + i % 900}</sup>" for i in range(n)) + "</p>"
    before = work.snapshot().get("search_states", 0)
    [verdict] = score({"html": page}, _tests.parse("p", {"tests": [test]}))
    assert verdict.result == "fail"
    return work.snapshot().get("search_states", 0) - before


def test_a_page_of_raised_marks_costs_a_few_steps_per_mark():
    n = 4000
    steps = _steps(n)
    assert 0 < steps < 2 * search.FREE_RUN * n


def test_the_work_grows_with_the_page_not_with_its_square():
    small, large = _steps(1000), _steps(4000)
    assert small > 0 and large < 6 * small
