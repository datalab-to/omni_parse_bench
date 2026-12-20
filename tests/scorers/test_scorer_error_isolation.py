"""Scorer error isolation: a raising test fails one test with a logged reason without aborting the run."""

from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import compare, runners, tests


def test_a_scorer_error_fails_one_test_and_not_the_run(monkeypatch, caplog):
    """A test that raises on a well-formed output fails with a logged reason; the page's other tests run."""
    real = runners.run

    def run_bad(*a):
        raise ValueError("zip mismatch")

    spec = {
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "hello", "max_diffs": 0}},
        "settings": {},
    }
    boom = {"content": {"text": "boom", "max_diffs": 0}}
    bad, ok = tests.parse("p", {"tests": [{**spec, "id": "bad", "args": boom}, {**spec, "id": "ok"}]})
    monkeypatch.setattr(runners, "run", lambda *a: real(*a) if a[1] == ok.params else run_bad(*a))
    with caplog.at_level("ERROR", logger="omni_parse_bench.scorer"):
        out = compare.score({"html": "<p>hello</p>"}, [bad, ok], raise_errors=False)
    assert [(v.id, v.result) for v in out] == [("bad", "fail"), ("ok", "pass")]
    assert out[0].why.startswith("scorer error: ValueError: zip mismatch")
    assert any("test bad" in r.getMessage() for r in caplog.records)
    with compare.raising_errors(False):
        page = scorer.UnitTests().score({"html": "<p>hello</p>"}, [bad, ok])
    assert page.result["scorer_errors"] == 1
