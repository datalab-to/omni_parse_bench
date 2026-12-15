"""The law page generator (tools/law_page.py) runs at the tip and every example it prints is true."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]


def load():
    sys.path.insert(0, str(ROOT / "tests"))
    spec = importlib.util.spec_from_file_location("law_page", ROOT / "tools" / "law_page.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod


def test_the_law_page_has_no_stale_example_no_missing_example_and_no_missing_class():
    """Every op of `fold.FOLD` and rule of `reader.RULES` has a class
    (tests/package/test_principles.py) and a canonical example, and
    each example gives at the tip the verdict the page prints: 0 stale."""
    assert load().problems() == []


def test_the_law_page_fails_on_a_rule_missing_from_its_class_table():
    """The live finding (caret_exponent had no class at 50b4a6a2): drop a rule from RULE_CLASS
    and the check names it."""
    mod = load()
    src = (
        (ROOT / "tests/package/test_principles.py")
        .read_text(encoding="utf-8")
        .replace('"caret_exponent": TOKEN,', "")
    )
    assert "no class for caret_exponent" in mod.problems(src)


def test_the_law_page_fails_on_a_stale_example():
    mod = load()
    saved = dict(mod.EXAMPLES)
    try:
        mod.EXAMPLES["wingdings"] = ("☐ yes", " yes", False)
        assert "stale example for wingdings" in mod.problems()
    finally:
        mod.EXAMPLES.clear()
        mod.EXAMPLES.update(saved)


def test_the_law_page_completeness_check_passes_at_the_tip():
    """The generator's own completeness check (tools/law_page.py, exit 2): a principle that says
    MISSING/PENDING while relations that
    fit exist, a decision no text mentions, a pending ledger entry whose repro already gives the
    ruled verdict. Run strict: every issue
    fails the test, but one tied to an open ledger entry (named in the issue) is an expected
    failure until that entry is flipped."""
    import subprocess
    import tempfile

    import pytest
    import yaml

    with tempfile.TemporaryDirectory() as d:
        run = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "law_page.py"), "--out", f"{d}/law.html"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env={**__import__("os").environ, "PYTHONPATH": str(ROOT)},
        )
    issues = [
        ln.removeprefix("COMPLETENESS: ") for ln in run.stderr.splitlines() if ln.startswith("COMPLETENESS: ")
    ]
    assert run.returncode in (0, 2), run.stderr[-500:]
    open_ids = {
        e["id"]
        for e in yaml.safe_load((ROOT / "tests/regressions/found_defects.yaml").read_text(encoding="utf-8"))[
            "entries"
        ]
        if "pending" in e or e.get("kind") == "open"
    }
    untied = [i for i in issues if not any(f'"{n}"' in i for n in open_ids)]
    assert not untied, "law page issues:\n" + "\n".join(untied)
    if issues:
        pytest.xfail("tied to open ledger entries: " + "; ".join(issues))
