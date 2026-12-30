"""The package's public surface: what a user imports and the command a user types."""

import tomllib

import pytest
from support.paths import ROOT
from support.witness import witness_check

import omni_parse_bench
from omni_parse_bench import cli

COMMANDS = (
    "check",
    "compare",
    "grade",
    "init",
    "intervals",
    "predict",
    "reliability",
    "reread",
    "resume",
    "run",
    "score",
    "systems",
    "tests",
    "verify-release",
)


def test_the_package_exports_its_public_names():
    assert omni_parse_bench.__doc__
    assert sorted(omni_parse_bench.__all__) == sorted(
        [
            "check",
            "data",
            "gold",
            "lines",
            "markdown",
            "score",
            "scorers",
            "summarize",
            "UnitTests",
            "Verdict",
            "views",
        ]
    )
    for name in omni_parse_bench.__all__:
        with witness_check(locals()):
            assert getattr(omni_parse_bench, name) is not None, name


def test_both_command_names_run_the_cli():
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts == {"opb": "omni_parse_bench.cli:main", "omni-parse-bench": "omni_parse_bench.cli:main"}


@pytest.mark.parametrize("command", COMMANDS)
def test_each_command_is_offered(command, capsys):
    with pytest.raises(SystemExit) as done:
        cli.main([command, "--help"])
    assert done.value.code == 0


def test_no_scorer_switch_is_read():
    """1.10.0 is one scorer: no environment variable selects another."""
    for path in (ROOT / "omni_parse_bench").rglob("*.py"):
        with witness_check(locals()):
            assert "OPB_SWITCHES" not in path.read_text(encoding="utf-8"), path
