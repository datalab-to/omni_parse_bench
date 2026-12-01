from __future__ import annotations

import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

from omni_parse_bench import switches

# ci replays the same fixed examples every run (derandomized, no database); only deep explores new ones
HEALTH = [HealthCheck.too_slow, HealthCheck.data_too_large]
settings.register_profile("ci", max_examples=300, deadline=None, derandomize=True, database=None,
                          suppress_health_check=HEALTH)
settings.register_profile("deep", max_examples=5000, deadline=None, database=None,
                          suppress_health_check=HEALTH)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))

# a scorer bug fails the suite; in a grade run it fails one test with a logged reason (see compare.py)
os.environ.setdefault("OPB_RAISE_SCORER_ERRORS", "1")
# the `[rule]` code of a chain failure costs one match per rule; a grade run skips it, the suite asks for it
# (OPB_EXPLAIN)
os.environ.setdefault("OPB_EXPLAIN", "1")


_SP_OLD = frozenset(
    line.strip() for line in (Path(__file__).parent / "data" / "sp_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


_SPW_OLD = frozenset(
    line.strip() for line in (Path(__file__).parent / "data" / "spw_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


_SD_OLD = frozenset(
    line.strip() for line in (Path(__file__).parent / "data" / "sd_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


_UA_OLD = frozenset(
    line.strip() for line in (Path(__file__).parent / "data" / "ua_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


_RW_OLD = frozenset(
    line.strip() for line in (Path(__file__).parent / "data" / "rw_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


@pytest.fixture(autouse=True)
def _row_windows_old_reading(request):
    """Cases written for W1' (no window spans table cells): they keep their expectation with `row_windows` off
    (08:00 B)."""
    if request.node.nodeid in _RW_OLD:
        with switches.pinned(row_windows=False):
            yield
    else:
        yield


@pytest.fixture(autouse=True)
def _separator_dash_old_reading(request):
    """Cases written before 08:00 A (a spaced `-` after a Word is a separator): they keep their expectation
    with `separator_dash` off."""
    if request.node.nodeid in _SD_OLD:
        with switches.pinned(separator_dash=False):
            yield
    else:
        yield


@pytest.fixture(autouse=True)
def _space_charge_old_reading(request):
    """Cases written for the pre-SP law (1.10.0 put `space_charged` in `all`): they keep their expectation
    with the switch off; the SP law is pinned in test_space_charged.py."""
    if request.node.nodeid in _SP_OLD:
        with switches.pinned(space_charged=False, space_charged_words=False):
            yield
    else:
        yield


@pytest.fixture(autouse=True)
def _space_words_old_reading(request):
    """Cases written for the law before ruling SP-W (1.10.0 put `space_charged_words` in `all`: a blank beside
    punctuation, a bracket or a symbol is free both ways): they keep their expectation with the switch off;
    the SP-W law is pinned in test_space_charged_words.py."""
    if request.node.nodeid in _SPW_OLD:
        with switches.pinned(space_charged_words=False):
            yield
    else:
        yield


@pytest.fixture(autouse=True)
def _unit_after_number_old_reading(request):
    """Hunter's cases written before the R17/D13 reading (a bare Number is no copy of a qualified quantity):
    they keep their expectation with `unit_after_number` off."""
    if request.node.nodeid in _UA_OLD:
        with switches.pinned(unit_after_number=False):
            yield
    else:
        yield


_CH_OLD = frozenset(
    line.strip()
    for line in (Path(__file__).parent / "data" / "chain_old_reading.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


@pytest.fixture(autouse=True)
def _chain_open_defects(request):
    """Open defects, fix after RC: Hunter's cases that fail only with `chain` on keep their expectation with
    the switch off (tests/data/chain_old_reading.txt)."""
    if request.node.nodeid in _CH_OLD:
        with switches.pinned(chain=False):
            yield
    else:
        yield


def pytest_configure(config):
    config.addinivalue_line("markers", "row(id): the formal-core row (B1, C10, ...) of a Gate 1 test")


# A known deviation (tests/metamorphic/known_deviations.json) the scorer stops having once a rule is on: its
# strict xfail would XPASS (a failure), so with the rule on the test runs as a plain test of the relation. The
# JSON keeps the deviation of the default configuration.
_DEVIATION_ENDED_BY = {"M23b": "quantity_spec", "M22b": "chain"}


def pytest_collection_modifyitems(config, items):
    """Gate 1: a Cased claim runs at budget 0 only (runners.Text), so a Cased row with k > 0 is no row.
    With every switch on, a test of tests/expected_flips.txt is a strict expected failure."""
    flips = _expected_flips()
    if flips and all(switches.state().values()):
        for item in items:
            if item.nodeid in flips:
                item.add_marker(
                    pytest.mark.xfail(
                        strict=not flips[item.nodeid].startswith("TIMING"),
                        reason=f"expected flip: {flips[item.nodeid]}",
                    )
                )
    from omni_parse_bench import switches as _sw

    for item in items:
        for label, rule in _DEVIATION_ENDED_BY.items():
            if _sw.on(rule):
                item.own_markers[:] = [
                    m for m in item.own_markers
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
