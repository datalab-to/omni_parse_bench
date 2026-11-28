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


def _expected_flips() -> dict[str, str]:
    """The node ids of tests/expected_flips.txt, each with its reason."""
    out = {}
    for line in (Path(__file__).parent / "expected_flips.txt").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            node, _, why = line.partition("#")
            out[node.strip()] = why.strip() or "listed in tests/expected_flips.txt"
    return out


def pytest_collection_modifyitems(config, items):
    """With every switch on, a test of tests/expected_flips.txt is a strict expected failure."""
    flips = _expected_flips()
    if not flips or not all(switches.state().values()):
        return
    for item in items:
        if item.nodeid in flips:
            item.add_marker(pytest.mark.xfail(strict=True, reason=f"expected flip: {flips[item.nodeid]}"))
