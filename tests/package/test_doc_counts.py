"""The counts the docs quote are the dataset's.

Every `<!-- count:KEY -->..<!-- /count -->` marker of README.md and docs/ holds a number that
`scripts/doc_counts.py` generates from `docs/counts.json`. CI has no dataset, so it checks the
markers against that
file. With `OPB_DATASET` set (dataset mode, as in tests/README.md) the dataset is counted too, and
the file must be
what it gives. After a change to the dataset:

    python scripts/doc_counts.py --dataset path/to/omni_parse_bench --write
"""

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("doc_counts", ROOT / "scripts" / "doc_counts.py")
doc_counts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doc_counts)

DATASET = Path(os.environ.get("OPB_DATASET", "")).expanduser()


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
    assert c["family.text"] == sum(c[f"type.{r}"] for r in doc_counts.ROWS[:10])


@pytest.mark.skipif(
    not (DATASET / "manifest.parquet").exists(), reason="needs the dataset: set OPB_DATASET to its root"
)
def test_the_recorded_counts_are_the_datasets():
    assert doc_counts.count(DATASET) == pytest.approx(doc_counts.load()), (
        "docs/counts.json differs from the dataset; run scripts/doc_counts.py --dataset $OPB_DATASET --write"
    )
