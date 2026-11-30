# ruff: noqa: E501
"""The refactor inventory (docs/refactor-inventory.md) matches the tree.

A commit that moves a switch read, a public name, a fixture or a dependency pin changes what the inventory records;
it must rewrite `tests/data/refactor_inventory.json` (`python scripts/refactor_inventory.py --write`) in the same
commit, so the change is visible in review. Nothing here asserts a verdict.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "tests" / "data" / "refactor_inventory.json"
DOC = ROOT / "docs" / "refactor-inventory.md"


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("refactor_inventory", ROOT / "scripts" / "refactor_inventory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def committed():
    return json.loads(INVENTORY.read_text(encoding="utf-8"))


def test_the_committed_inventory_is_current(tool, committed):
    assert tool.render(tool.build()) == INVENTORY.read_text(encoding="utf-8"), (
        "refactor inventory is stale: python scripts/refactor_inventory.py --write")


def test_the_base_commit_is_a_full_sha(committed):
    assert re.fullmatch(r"[0-9a-f]{40}", committed["base_commit"])


def test_every_switch_is_inventoried_with_its_default_and_its_readers(committed):
    from omni_parse_bench import switches
    assert set(committed["switches"]) == set(switches.SWITCHES)
    for name, row in committed["switches"].items():
        assert row["wired"] == switches.SWITCHES[name].wired
        assert row["step"] == switches.SWITCHES[name].step
        assert row["in_all"] == (name not in switches.MEASUREMENT)
    assert committed["policy"]["DEFAULT_ON"] is switches.DEFAULT_ON


def test_a_wired_switch_has_a_production_reader(committed):
    unread = [n for n, r in committed["switches"].items() if r["wired"] and not r["production"]]
    assert unread == []


def test_the_inventory_names_what_the_plan_asks_for(committed):
    assert committed["replay"] and committed["ownership"] and committed["locked_versions"]
    assert {"regex", "html5lib", "rapidfuzz", "pylatexenc", "beautifulsoup4", "fuzzysearch"} <= set(committed["locked_versions"])
    assert committed["public"]["package_all"] and committed["public"]["modules"]["omni_parse_bench.reader"]
    assert committed["entry_points"]["scripts"]["opb"] == "omni_parse_bench.cli:main"
    assert "score" in committed["entry_points"]["cli_subcommands"]
    assert "OPB_SWITCHES" in committed["entry_points"]["environment_variables"]
    assert any(h.startswith("tests/fixtures/") for h in committed["hashes"]) and "uv.lock" in committed["hashes"]
    for hunter in ("tests/test_reader.py", "tests/test_spec_scanner_regressions.py", "tests/metamorphic/gate1.py",
                   "tests/metamorphic/test_blank_fields.py"):
        assert hunter in committed["tests"], hunter


def test_every_listed_test_and_data_file_exists(committed):
    for rel in committed["tests"]:
        assert (ROOT / rel).is_file(), rel
    for rel in committed["hashes"]:
        assert (ROOT / rel).is_file(), rel


def test_the_snapshot_records_the_tree_and_the_policy_in_force(tool):
    from omni_parse_bench import switches
    snap = tool.snapshot()
    json.dumps(snap)
    assert {"commit", "dirty", "base_commit", "python", "policy", "locked_versions", "installed_versions",
            "hashes_sha256", "replay"} <= set(snap)
    assert snap["policy"] == switches.state()
    assert set(snap["installed_versions"]) == set(snap["locked_versions"])


def test_the_doc_carries_the_replay_command_and_the_matrix(committed):
    doc = DOC.read_text(encoding="utf-8")
    for cmd in committed["replay"]:
        assert cmd in doc, cmd
    for module in committed["ownership"]:
        assert module in doc, module
    assert committed["base_commit"] in doc
