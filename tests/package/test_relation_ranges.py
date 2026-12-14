"""Relation ids are unique and reserved per area: across the test files (read from their source, so a
duplicate is named even when importing them would fail), the certificate and the ledger; and an
id of M601 or more lies in a reserved range."""

import ast
import re
from pathlib import Path

import yaml

HERE = Path(__file__).parents[1] / "metamorphic"
RANGES = yaml.safe_load((HERE / "relation_ranges.yaml").read_text())
LABEL = re.compile(r"\[(M\d+[a-z]?)\]\s*$")


def _relation_labels() -> list[tuple[str, str]]:
    """(label, file) of every function decorated with `relation(...)`, from the source of every
    test file of the certificate."""
    out = []
    for path in sorted(HERE.glob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.FunctionDef):
                continue
            if not any(
                isinstance(d, ast.Call) and getattr(d.func, "id", getattr(d.func, "attr", "")) == "relation"
                for d in node.decorator_list
            ):
                continue
            doc = " ".join((ast.get_docstring(node) or "").split("Why it matters")[0].split())
            if m := LABEL.search(doc):
                out.append((m[1], path.name))
    return out


RELATION_LABELS = _relation_labels()


def test_no_relation_id_is_used_by_two_relations():
    seen: dict[str, list[str]] = {}
    for label, file in RELATION_LABELS:
        seen.setdefault(label, []).append(file)
    twice = {label: files for label, files in seen.items() if len(files) > 1}
    assert not twice, f"relation ids used twice: {twice}"


def test_the_certificate_has_one_row_per_relation_id():
    rows = re.findall(r"(?m)^\| (M\d+[a-z]?) \|", (HERE / "CERTIFICATE.md").read_text())
    twice = sorted({r for r in rows if rows.count(r) > 1})
    assert not twice, f"certificate rows used twice: {twice}"
    assert set(rows) >= {label for label, _ in RELATION_LABELS}, (
        "a relation is missing from the certificate (regenerate it)"
    )


def test_the_reserved_ranges_do_not_overlap():
    spans = sorted((lo, hi, area) for area, rs in RANGES["ranges"].items() for lo, hi in rs)
    for (lo1, hi1, o1), (lo2, hi2, o2) in zip(spans, spans[1:], strict=False):
        assert hi1 < lo2, f"{o1} {lo1}-{hi1} overlaps {o2} {lo2}-{hi2}"
    assert all(lo <= hi for lo, hi, _ in spans)


def test_a_relation_numbered_601_or_more_is_in_a_reserved_range_or_grandfathered():
    spans = [(lo, hi) for rs in RANGES["ranges"].values() for lo, hi in rs]
    stray = []
    for label, file in RELATION_LABELS:
        n = int(re.match(r"M(\d+)", label)[1])
        if n >= 601 and not any(lo <= n <= hi for lo, hi in spans) and label not in RANGES["grandfathered"]:
            stray.append(f"{label} ({file})")
    assert not stray, (
        f"relation ids outside every reserved range (take one from its reserved range, "
        f"relation_ranges.yaml): "
        f"{stray}"
    )


def test_a_ledger_relation_exists():
    """Every `relation:` of the ledger (and every alias target) is a label of a relation in the test files."""
    labels = {label for label, _ in RELATION_LABELS}
    ledger = yaml.safe_load((HERE.parent / "regressions" / "found_defects.yaml").read_text())
    named = {e["relation"] for e in ledger["entries"]}
    assert not named - labels - set(ledger.get("relation_aliases", {})), sorted(named - labels)
