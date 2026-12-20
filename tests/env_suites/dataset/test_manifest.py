"""Manifest parses, unique page_ids, every doc_path and gt_path exists, pages/ exact match."""

from __future__ import annotations

import collections


def test_manifest_and_page_files(dataset_ctx) -> None:
    if dataset_ctx.shard_index != 0:
        return
    pages = dataset_ctx.all_pages
    assert pages, "manifest has no pages"

    dups = [pid for pid, n in collections.Counter(p.page_id for p in pages).items() if n > 1]
    assert not dups, f"duplicate page_ids ({len(dups)}), e.g. {dups[:5]}"

    missing_gt = [p.page_id for p in pages if not p.gt_path.exists()]
    assert not missing_gt, f"missing gold files ({len(missing_gt)}), e.g. {missing_gt[:5]}"

    pages_dir = dataset_ctx.root.resolve() / "pages"
    assert pages_dir.is_dir(), f"pages/ directory missing at {pages_dir}"

    missing_doc = [p.page_id for p in pages if not p.doc_path.exists()]
    assert not missing_doc, f"missing page files ({len(missing_doc)}), e.g. {missing_doc[:5]}"

    expected = {p.doc_path.resolve() for p in pages}
    actual = {p.resolve() for p in pages_dir.iterdir()}
    extra = sorted(str(p.name) for p in actual - expected)
    missing = sorted(str(p.name) for p in expected - actual)
    assert not extra and not missing, (
        f"pages/ mismatch: {len(missing)} missing (e.g. {missing[:5]}), {len(extra)} extra (e.g. {extra[:5]})"
    )
