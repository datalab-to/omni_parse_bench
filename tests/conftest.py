import os

import pytest
from hypothesis import HealthCheck, settings
from support import witness

from omni_parse_bench import work
from omni_parse_bench.scorers.unit_tests import compare

collect_ignore: list[str] = []
if os.environ.get("HYPOTHESIS_PROFILE", "ci") != "ci":
    collect_ignore.append("env_suites/fixture_ci")
if os.environ.get("OPB_MULTI_PYTHON") != "1":
    collect_ignore.append("env_suites/multi_python")

# ci replays the same fixed examples every run (derandomized, no database); only deep explores new ones
HEALTH = [HealthCheck.too_slow, HealthCheck.data_too_large]
settings.register_profile(
    "ci", max_examples=300, deadline=None, derandomize=True, database=None, suppress_health_check=HEALTH
)
settings.register_profile(
    "deep", max_examples=5000, deadline=None, database=None, suppress_health_check=HEALTH
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))


def pytest_configure(config):
    config.addinivalue_line("markers", "row(id): the row (B1, C10, ...) of a Gate 1 test")
    config.addinivalue_line("markers", "explain: the test reads the `[rule]` code of a failure")


@pytest.fixture(autouse=True)
def _suite_scorer_defaults(request, monkeypatch):
    """In the test suite, unexpected scorer errors and work-bound breaches raise; explain is opt-in."""
    if request.node.get_closest_marker("explain"):
        monkeypatch.setenv("OPB_EXPLAIN", "1")
    else:
        monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    with compare.raising_errors(True), work.enforcing(True):
        yield


def pytest_collection_modifyitems(config, items):
    """Gate 1: a Cased claim runs at budget 0 only (schema.Text), so a Cased row with k > 0 is no row.
    """
    keep, drop = [], []
    for item in items:
        params = getattr(getattr(item, "callspec", None), "params", {})
        gate1 = item.fspath.basename.startswith("test_gate1_")
        cased_k = gate1 and params.get("point") == "cased" and params.get("k", 0) > 0
        (drop if cased_k else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


@pytest.fixture(autouse=True)
def _clear_witness_failures():
    witness.failures.clear()
    yield
    witness.failures.clear()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """Fail the test (not its teardown) with every witness it recorded."""
    outcome = yield
    if witness.failures and outcome.excinfo is None:
        taken = witness.witness_take()
        try:
            raise AssertionError("\n" + "\n".join(taken))
        except AssertionError as exc:
            outcome.force_exception(exc)
