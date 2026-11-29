from __future__ import annotations

import os

from hypothesis import HealthCheck, settings

# ci replays the same fixed examples every run (derandomized, no database); only deep explores new ones
HEALTH = [HealthCheck.too_slow, HealthCheck.data_too_large]
settings.register_profile("ci", max_examples=300, deadline=None, derandomize=True, database=None,
                          suppress_health_check=HEALTH)
settings.register_profile("deep", max_examples=5000, deadline=None, database=None,
                          suppress_health_check=HEALTH)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))

# a scorer bug fails the suite; in a grade run it fails one test with a logged reason (see compare.py)
os.environ.setdefault("OPB_RAISE_SCORER_ERRORS", "1")


def pytest_configure(config):
    config.addinivalue_line("markers", "row(id): the formal-core row (B1, C10, ...) of a Gate 1 test")


def pytest_collection_modifyitems(config, items):
    """Gate 1: a Cased claim runs at budget 0 only (runners.Text), so a Cased row with k > 0 is no row."""
    keep, drop = [], []
    for item in items:
        params = getattr(getattr(item, "callspec", None), "params", {})
        gate1 = item.fspath.basename.startswith("test_gate1_")
        cased_k = gate1 and params.get("point") == "cased" and params.get("k", 0) > 0
        (drop if cased_k else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
