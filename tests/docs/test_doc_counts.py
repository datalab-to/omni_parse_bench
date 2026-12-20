"""The counts the docs quote are the dataset's.

Every `<!-- count:KEY -->..<!-- /count -->` marker of README.md and docs/ holds a number that
`scripts/doc_counts.py` generates from `docs/counts.json`. CI has no dataset, so it checks the
markers against that
file. `docs/counts.json` records the counts of the published dataset. To verify it against a dataset:

    pytest tests/env_suites/dataset --dataset path/to/omni_parse_bench --check-doc-counts

After a change to the published dataset:

    python scripts/doc_counts.py --dataset path/to/omni_parse_bench --write
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("doc_counts", ROOT / "scripts" / "doc_counts.py")
doc_counts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doc_counts)


def test_the_markers_show_the_recorded_counts():
    bad = doc_counts.stale(doc_counts.load())
    assert not bad, "counts out of date; run python scripts/doc_counts.py --write:\n  " + "\n  ".join(bad)


def test_every_marker_names_a_recorded_count():
    counts = doc_counts.load()
    unknown = sorted(
        {
            m[2]
            for p in doc_counts.pages()
            for m in doc_counts.MARKER.finditer(p.read_text("utf-8"))
            if m[2] not in counts
        }
    )
    assert not unknown, f"markers with no count in docs/counts.json: {unknown}"


def test_the_recorded_counts_agree_with_each_other():
    c = doc_counts.load()
    assert c["tests"] == c["output.html"] + c["output.blocks"]
    assert c["tests"] == sum(c[f"family.{f}"] for f in ("text", "tables", "layout", "format", "figure"))
    assert c["tests"] == sum(c[f"type.{r}"] for r in doc_counts.ROWS)
    assert c["type.present"] == sum(c[f"type.present_{k}"] for k in ("text", "number", "latex", "absent"))
    assert c["family.text"] == sum(c[f"type.{r}"] for r in doc_counts.ROWS[:9])


def test_rewrite_changes_only_synthetic_count_markers():
    source = "A <!-- count:tests -->12<!-- /count --> B <!-- count:pages -->3<!-- /count -->"
    unchanged, unknown = doc_counts.rewrite(source, {"tests": 12, "pages": 3})
    assert unchanged == source and not unknown
    changed, unknown = doc_counts.rewrite(source, {"tests": 42, "pages": 3})
    assert changed == source.replace("-->12<!--", "-->42<!--") and not unknown
