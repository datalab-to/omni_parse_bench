"""docs/counts.json and the doc markers match the dataset (run with --check-doc-counts)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location("doc_counts", _ROOT / "scripts" / "doc_counts.py")
assert _SPEC and _SPEC.loader
_doc_counts = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_doc_counts)


def test_doc_counts_match_dataset(dataset_ctx) -> None:
    if dataset_ctx.shard_index != 0:
        return
    recorded = _doc_counts.load()
    assert _doc_counts.count(dataset_ctx.root) == pytest.approx(recorded), (
        "docs/counts.json differs from the dataset; run scripts/doc_counts.py --dataset PATH --write"
    )
    stale = _doc_counts.stale(recorded)
    assert not stale, "doc count markers out of date:\n  " + "\n  ".join(stale)
