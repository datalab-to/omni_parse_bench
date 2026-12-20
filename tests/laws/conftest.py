"""Pytest configuration for tests/laws: OPB_EXPLAIN=0, Hypothesis dev/ci profile, and telemetry."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from support.witness import (  # noqa: F401  (one family: tests/support/witness.py)
    witness_check,
    witness_note,
    witness_take,
)

from . import registry

_HEALTH = [HealthCheck.too_slow, HealthCheck.data_too_large]
settings.register_profile(
    "dev",
    max_examples=25,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=_HEALTH,
)


def selected_hypothesis_profile(env: dict[str, str] | None = None) -> str:
    """Return the Hypothesis profile to load: repo default (`ci`), or `dev` only when explicitly
    requested (`OPB_LAWS_FAST=1` or `HYPOTHESIS_PROFILE=dev`) and `CI` is not set."""
    e = os.environ if env is None else env
    if e.get("CI"):
        return "ci"
    if e.get("HYPOTHESIS_PROFILE"):
        return e["HYPOTHESIS_PROFILE"]
    if e.get("OPB_LAWS_FAST") == "1":
        return "dev"
    return "ci"


settings.load_profile(selected_hypothesis_profile())


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "exhaustive: tests with exhaustive inner loops",
    )


@pytest.fixture(autouse=True)
def _no_blame_explain(monkeypatch):
    """Every proposition check runs with OPB_EXPLAIN=0 (docs/scoring/laws.md §8)."""
    monkeypatch.setenv("OPB_EXPLAIN", "0")


def pytest_sessionfinish(session, exitstatus):
    out_path = os.environ.get("OPB_LAWS_REPORT_JSON")
    if not out_path:
        return
    Path(out_path).write_text(
        json.dumps([r.to_dict() for r in registry.REPORTS], indent=2, sort_keys=True) + "\n"
    )
