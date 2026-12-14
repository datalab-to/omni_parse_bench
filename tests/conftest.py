import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

# ci replays the same fixed examples every run (derandomized, no database); only deep explores new ones
HEALTH = [HealthCheck.too_slow, HealthCheck.data_too_large]
settings.register_profile(
    "ci", max_examples=300, deadline=None, derandomize=True, database=None, suppress_health_check=HEALTH
)
settings.register_profile(
    "deep", max_examples=5000, deadline=None, database=None, suppress_health_check=HEALTH
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))

# a scorer bug fails the suite; in a grade run it fails one test with a logged reason (see compare.py)
os.environ.setdefault("OPB_RAISE_SCORER_ERRORS", "1")
# the `[rule]` code of a chain failure costs one match per rule; a grade run skips it, the suite asks for it
# (OPB_EXPLAIN)
os.environ.setdefault("OPB_EXPLAIN", "1")


def pytest_configure(config):
    config.addinivalue_line("markers", "row(id): the row (B1, C10, ...) of a Gate 1 test")


# A known deviation (tests/metamorphic/known_deviations.json) the scorer no longer has: its strict xfail would
# XPASS (a failure), so the test runs as a plain test of the relation.
_DEVIATION_ENDED = ("M22b",)


def pytest_collection_modifyitems(config, items):
    """Gate 1: a Cased claim runs at budget 0 only (text_claims.Text), so a Cased row with k > 0 is no row.
    A test of tests/expected_flips.txt is a strict expected failure."""
    flips = _expected_flips()
    if flips:
        for item in items:
            if item.nodeid in flips:
                item.add_marker(
                    pytest.mark.xfail(
                        strict=not flips[item.nodeid].startswith("TIMING"),
                        reason=f"expected flip: {flips[item.nodeid]}",
                    )
                )
    for item in items:
        for label in _DEVIATION_ENDED:
            item.own_markers[:] = [
                m
                for m in item.own_markers
                if not (
                    m.name == "xfail"
                    and f"known_deviations.json, {label}." in str(m.kwargs.get("reason", ""))
                )
            ]
    keep, drop = [], []
    for item in items:
        params = getattr(getattr(item, "callspec", None), "params", {})
        gate1 = item.fspath.basename.startswith("test_gate1_")
        cased_k = gate1 and params.get("point") == "cased" and params.get("k", 0) > 0
        (drop if cased_k else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


def _expected_flips() -> dict[str, str]:
    """The node ids of tests/expected_flips.txt, each with its reason."""
    out = {}
    for line in (Path(__file__).parent / "expected_flips.txt").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            node, _, why = line.partition("#")
            out[node.strip()] = why.strip() or "listed in tests/expected_flips.txt"
    return out


def pytest_sessionfinish(session, exitstatus):
    """A whole-suite run fails when a certificate relation has no test that ran."""
    cfg = session.config
    narrowed = cfg.option.keyword or cfg.option.markexpr or cfg.option.collectonly
    if narrowed or os.environ.get("OPB_NO_RAN_CHECK"):
        return
    reporter = cfg.pluginmanager.get_plugin("terminalreporter")
    if reporter is None:
        return
    from metamorphic import ran_check

    ran, seen = set(), set()
    for kind in ("passed", "failed", "xfailed", "xpassed", "skipped", "error"):
        for rep in reporter.stats.get(kind, []):
            path, _, rest = rep.nodeid.partition("::")
            seen.add(path)
            if kind not in ("skipped", "error") and rest:
                ran.add(rest.split("[")[0].split("::")[-1])
    if not ran_check.whole_suite(seen):
        return
    holes = ran_check.unbacked(ran)
    if holes:
        reporter.write_sep("=", "relations with no test that ran")
        reporter.write_line("every test of these relations was skipped or deselected: " + ", ".join(holes))
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
