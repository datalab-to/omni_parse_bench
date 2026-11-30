# ruff: noqa: E501
"""Inventory and snapshot metadata for the scorer refactor (Phase C, item 1). Tooling only: it reads the tree, never changes a verdict.

    python scripts/refactor_inventory.py --write     # rewrite tests/data/refactor_inventory.json
    python scripts/refactor_inventory.py --check     # exit 1 when the committed inventory is stale
    python scripts/refactor_inventory.py --snapshot  # run metadata to record with a replay: commit, dirty, policy, versions
    python scripts/refactor_inventory.py --authors   # per test file, commit authors from git (live; not pinned)

`tests/data/refactor_inventory.json` is the static part: the pinned base commit, the switch table with its production
and test consumers, the public import surface, the entry points, the Hunter-test classification and the hashes of the
fixture and data files. `tests/test_refactor_inventory.py` fails when a tree no longer matches it, so a refactor
commit that moves a switch read, drops a public name or edits a fixture must update the inventory in the same commit
and say why. docs/refactor-inventory.md explains it and holds the replay command.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "omni_parse_bench"
INVENTORY = ROOT / "tests" / "data" / "refactor_inventory.json"
BASE_COMMIT = "e473441a26b75248303663a6ce91e16d2c4947d3"  # the commit the inventory was taken at
REPLAY = [
    "uv sync --extra dev",
    "PYTHONPATH=. uv run pytest -q",
    "OPB_SWITCHES=all PYTHONPATH=. uv run pytest -q",
    "PYTHONPATH=. uv run python tests/metamorphic/mutation_check.py",
    "PYTHONPATH=. uv run python tests/metamorphic/render_certificate.py --run",
    "uv run python scripts/refactor_inventory.py --check",
]
# fixture and data files whose bytes the replay depends on (hashed, sha256)
HASHED = ("tests/fixtures", "tests/data", "tests/metamorphic/known_deviations.json",
          "tests/metamorphic/verbatim_old_verdicts.json", "tests/metamorphic/CERTIFICATE.md",
          "omni_parse_bench/quantity_tables.json", "omni_parse_bench/katex", "uv.lock", "pyproject.toml")
# who owns what (the plan's module map, as of the base commit)
OWNERSHIP = {
    "reader.py": "visible HTML/tree, markup/source coordinates, scanning, quantity/sign/code and script classification, folding, math/wrap handling, document tokens",
    "quantity.py": "unit/ISO/P/compound identities, candidate boundaries, canonical parts (data: quantity_tables.json)",
    "chain.py": "cell construction, cost/equality, protected roles, window matching, glue rereads, math alternative readings, Mark optimal alignment and fit cache",
    "fold.py": "Text typography mapping and released compatibility/text folds",
    "normalize.py": "released fold chain; math text helpers",
    "mathspans.py": "math delimiter pairing",
    "equations.py": "KaTeX atom extraction, equation projection",
    "texsymbols.py": "symbol tables",
    "views.py": "view construction and cache",
    "tables.py": "grid/rowspan structure",
    "marks.py": "markup/format target resolution",
    "scorers/unit_tests/runners.py": "typed adapters (present, order, verbatim, repeat, layout, table), region and blank-field paths",
    "scorers/unit_tests/schema.py": "gold schema validation",
    "scorers/unit_tests/tests.py": "gold test parsing and argument validation",
    "scorers/unit_tests/compare.py": "verdict and reason assembly",
    "scorers/unit_tests/quantifiers.py": "quantifiers",
    "scorers/unit_tests/hyphenation.py": "hyphenation repeat candidates",
    "switches.py": "named reversible switches, OPB_SWITCHES, using/pinned/set_all",
    "work.py": "work and budget accounting",
}
SWITCH_CALLS = {"using", "pinned", "on"}


def _py(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _files(folder: Path, *, skip: tuple[str, ...] = ()) -> list[Path]:
    # this inventory's own test is left out: it names what it checks and would list itself
    return sorted(p for p in folder.rglob("*.py") if "__pycache__" not in p.parts and not any(s in p.parts for s in skip)
                  and p.name != "test_refactor_inventory.py")


def _rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def switch_table() -> tuple[dict[str, dict], dict]:
    sys.path.insert(0, str(ROOT))
    from omni_parse_bench import switches  # noqa: PLC0415
    table = {n: {"step": s.step, "wired": s.wired, "in_all": n not in switches.MEASUREMENT} for n, s in switches.SWITCHES.items()}
    return table, {"DEFAULT_ON": switches.DEFAULT_ON, "MEASUREMENT": sorted(switches.MEASUREMENT)}


def _spec_names(text: str, names: set[str]) -> tuple[set[str], set[str]]:
    """The names an OPB_SWITCHES-style string turns on and off."""
    on, off = set(), set()
    for part in text.replace(" ", "").split(","):
        if part in ("all", "none"):
            (on if part == "all" else off).update(names)
        elif part.removeprefix("-") in names:
            (off if part.startswith("-") else on).add(part.removeprefix("-"))
    return on, off


def consumers(names: set[str]) -> tuple[dict, dict]:
    """Per switch, where production reads it, and which test files force it on or off."""
    prod: dict[str, dict[str, set[str]]] = {n: {} for n in names}
    tests: dict[str, dict[str, set[str]]] = {n: {"on": set(), "off": set()} for n in names}
    for path in _files(PKG, skip=("harness",)):
        if path.name == "switches.py":
            continue
        rel = _rel(path)
        for node in ast.walk(_py(path)):
            if isinstance(node, ast.Call):
                fn = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if fn == "on":
                    for a in node.args:
                        if isinstance(a, ast.Constant) and a.value in names:
                            prod[a.value].setdefault(rel, set()).add("on()")
                elif fn in ("using", "pinned"):
                    for k in node.keywords:
                        if k.arg in names:
                            prod[k.arg].setdefault(rel, set()).add(fn)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in names:
                prod[node.value].setdefault(rel, set()).add("literal")
    for path in _files(ROOT / "tests"):
        rel = _rel(path)
        text = path.read_text(encoding="utf-8")
        if "switches" not in text and "OPB_SWITCHES" not in text:
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Call):
                fn = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if fn in ("using", "pinned"):
                    for k in node.keywords:
                        if k.arg in names:
                            on = not (isinstance(k.value, ast.Constant) and k.value.value is False)
                            tests[k.arg]["on" if on else "off"].add(rel)
                elif fn == "set_all" and node.args and isinstance(node.args[0], ast.Constant):
                    for n in names:
                        tests[n]["on" if node.args[0].value else "off"].add(rel)
                elif fn in ("setenv", "environ", "get") or "OPB_SWITCHES" in ast.dump(node):
                    for a in node.args:
                        if isinstance(a, ast.Constant) and isinstance(a.value, str):
                            on, off = _spec_names(a.value, names)
                            for n in on:
                                tests[n]["on"].add(rel)
                            for n in off:
                                tests[n]["off"].add(rel)
            elif isinstance(node, ast.Assign) and "OPB_SWITCHES" in ast.dump(node):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    on, off = _spec_names(node.value.value, names)
                    for n in on:
                        tests[n]["on"].add(rel)
                    for n in off:
                        tests[n]["off"].add(rel)
    return ({n: {f: sorted(k) for f, k in sorted(v.items())} for n, v in prod.items()},
            tests)


def public_surface() -> dict:
    """Top-level public names per production module, the package `__all__`, and the names tests import."""
    out: dict[str, list[str]] = {}
    for path in _files(PKG, skip=("harness", "katex")):
        mod = ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")
        names: list[str] = []
        for node in _py(path).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                names.append(node.name)
            elif isinstance(node, ast.Assign):
                names += [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.append(node.target.id)
        out[mod] = sorted({n for n in names if not n.startswith("_")})
    sys.path.insert(0, str(ROOT))
    import omni_parse_bench  # noqa: PLC0415
    imported: dict[str, dict[str, int]] = {}
    for path in _files(ROOT / "tests") + _files(ROOT / "scripts"):
        if path.name == "refactor_inventory.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("omni_parse_bench"):
                for a in node.names:
                    imported.setdefault(node.module, {}).setdefault(a.name, set()).add(_rel(path))
    return {"package_all": sorted(omni_parse_bench.__all__),
            "modules": out,
            "names_imported_by_tests_and_scripts": {m: {n: len(f) for n, f in sorted(d.items())} for m, d in sorted(imported.items())
                                                    if not m.startswith("omni_parse_bench.harness")}}


def entry_points() -> dict:
    proj = tomllib.loads((ROOT / "pyproject.toml").read_text())
    cli = _py(PKG / "cli.py")
    subs = sorted({n.args[0].value for n in ast.walk(cli) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and n.func.attr == "add_parser" and n.args and isinstance(n.args[0], ast.Constant)})
    env: dict[str, list[str]] = {}
    for path in _files(PKG, skip=("harness",)):  # the provider adapters' own variables are not the scorer's
        for var in sorted(set(re.findall(r"\bOPB_[A-Z_]+", path.read_text(encoding="utf-8")))):
            env.setdefault(var, []).append(_rel(path))
    tests_env = sorted({v for p in _files(ROOT / "tests") for v in re.findall(r"\bOPB_[A-Z_]+", p.read_text(encoding="utf-8"))})
    return {"scripts": dict(sorted(proj["project"]["scripts"].items())), "cli_subcommands": subs,
            "environment_variables": {k: sorted(v) for k, v in sorted(env.items())}, "environment_variables_in_tests": tests_env}


def test_classification() -> dict:
    """Test files that exercise the switches, the old-reading data they use and the history they compare to (the Hunter-test audit list)."""
    data = sorted(p.name for p in (ROOT / "tests" / "data").iterdir())
    out: dict[str, dict] = {}
    for path in _files(ROOT / "tests"):
        text = path.read_text(encoding="utf-8")
        rel = _rel(path)
        row: dict = {}
        if re.search(r"\bswitches\b|OPB_SWITCHES", text):
            row["uses_switches"] = True
        used = [d for d in data if d in text]
        if used:
            row["data_files"] = used
        if re.search(r"\b222f0cd\b|old package|historical", text) or "verbatim_old_verdicts" in text:
            row["compares_history"] = True
        if row:
            out[rel] = row
    return dict(sorted(out.items()))


def hashes() -> dict[str, str]:
    out: dict[str, str] = {}
    for entry in HASHED:
        base = ROOT / entry
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        for f in files:
            if f == INVENTORY:  # it holds the hashes
                continue
            out[_rel(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def locked_versions() -> dict[str, str]:
    """Versions `uv.lock` pins, for every dependency pyproject names (direct, with the optional extras)."""
    proj = tomllib.loads((ROOT / "pyproject.toml").read_text())
    wanted = set()
    for spec in proj["project"]["dependencies"] + [d for g in proj["project"]["optional-dependencies"].values() for d in g]:
        m = re.match(r"[A-Za-z0-9_.\-]+", spec)
        if m and not m.group(0).startswith("omni-parse-bench"):
            wanted.add(m.group(0).lower().replace("_", "-"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    return {p["name"]: p.get("version", "") for p in lock["package"] if p["name"] in wanted}


def build() -> dict:
    table, policy = switch_table()
    names = set(table)
    prod, tests = consumers(names)
    for n, row in table.items():
        row["production"] = prod[n]
        row["tests_force_on"] = sorted(tests[n]["on"])
        row["tests_force_off"] = sorted(tests[n]["off"])
    return {
        "base_commit": BASE_COMMIT,
        "policy": {**policy, "default": "every switch off (DEFAULT_ON False); `OPB_SWITCHES=all` or `switches.set_all(True)` turns on every one not in MEASUREMENT",
                   "test_environment": {"HYPOTHESIS_PROFILE": "ci", "OPB_RAISE_SCORER_ERRORS": "1", "OPB_EXPLAIN": "1"}},
        "replay": REPLAY,
        "locked_versions": locked_versions(),
        "ownership": OWNERSHIP,
        "switches": table,
        "public": public_surface(),
        "entry_points": entry_points(),
        "tests": test_classification(),
        "hashes": hashes(),
    }


def snapshot() -> dict:
    """What to record next to a replay's result: the exact tree, the policy in force and what was installed."""
    def git(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    sys.path.insert(0, str(ROOT))
    from omni_parse_bench import switches  # noqa: PLC0415
    installed = {}
    for name in locked_versions():
        try:
            installed[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            installed[name] = None
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain")), "base_commit": BASE_COMMIT,
            "python": platform.python_version(), "platform": platform.platform(),
            "OPB_SWITCHES": os.environ.get("OPB_SWITCHES"), "policy": switches.state(),
            "locked_versions": locked_versions(), "installed_versions": installed,
            "hashes_sha256": hashlib.sha256(json.dumps(hashes(), sort_keys=True).encode()).hexdigest(),
            "replay": REPLAY}


def authors() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for rel in test_classification():
        log = subprocess.run(["git", "log", "--format=%an", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
        counts: dict[str, int] = {}
        for a in filter(None, log):
            counts[a] = counts.get(a, 0) + 1
        out[rel] = counts
    return out


def render(data: dict) -> str:
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    for flag in ("write", "check", "snapshot", "authors"):
        g.add_argument(f"--{flag}", action="store_true")
    a = ap.parse_args(argv)
    if a.snapshot:
        print(render(snapshot()), end="")
    elif a.authors:
        print(render(authors()), end="")
    elif a.write:
        INVENTORY.write_text(render(build()), encoding="utf-8")
    else:
        if INVENTORY.read_text(encoding="utf-8") != render(build()):
            print("tests/data/refactor_inventory.json is stale: python scripts/refactor_inventory.py --write", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
