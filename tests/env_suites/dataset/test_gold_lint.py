"""Strict gold lint (zero unexempted hits per page)."""

from __future__ import annotations

import pytest

from omni_parse_bench.scorers.unit_tests import lint

from ._bounds import run_bounded
from .conftest import NUM_BUCKETS


@pytest.mark.parametrize("bucket", range(NUM_BUCKETS))
def test_strict_gold_lint(dataset_ctx, bucket: int) -> None:
    pages = dataset_ctx.bucket_pages(bucket)
    exempt = dataset_ctx.exemptions()

    def _lint_page(page, _state) -> list[str]:
        try:
            ts = dataset_ctx.read_page(page)
        except ValueError as exc:
            return [f"{page.page_id}: unreadable ({exc})"]
        hits = lint.lint([page], ts, exempt, strict=True)
        return [f"{page.page_id}/{h.test_id}: [{h.rule}] {h.why}" for h in hits]

    bad = run_bounded(
        f"gold_lint[{bucket}]",
        pages,
        _lint_page,
        item_id=lambda p: (p.page_id, ""),
        item_timeout_s=dataset_ctx.page_timeout * 2.0,
        deadline=dataset_ctx.deadline,
        shard=dataset_ctx.shard,
    )
    assert not bad, f"{len(bad)} strict lint hits, e.g. {bad[:5]}"
