"""Every gold test passes its own reference rendering."""

from __future__ import annotations

import pytest
from support.answers import answer

from omni_parse_bench.scorers import unit_tests as scorer

from ._bounds import run_bounded
from .conftest import NUM_BUCKETS


@pytest.mark.parametrize("bucket", range(NUM_BUCKETS))
def test_every_gold_test_passes_its_own_reference_rendering(dataset_ctx, bucket: int) -> None:
    pages = dataset_ctx.bucket_pages(bucket)

    def _check_page(page, state) -> list[str]:
        try:
            ts = dataset_ctx.read_page(page)
        except ValueError as exc:
            return [f"{page.page_id}: unreadable ({exc})"]
        out: list[str] = []
        for t in ts:
            state.test_id = t.id
            [v] = scorer.score(
                answer(t),
                [t],
                explain=False,
                enforce_work=True,
                raise_errors=True,
            )
            if v.result != "pass":
                out.append(f"{page.page_id}/{t.id}: {v.result} ({v.why[:100]})")
        return out

    bad = run_bounded(
        f"reflexivity[{bucket}]",
        pages,
        _check_page,
        item_id=lambda p: (p.page_id, ""),
        item_timeout_s=dataset_ctx.page_timeout,
        deadline=dataset_ctx.deadline,
        shard=dataset_ctx.shard,
    )
    assert not bad, f"{len(bad)} tests failed their own reference rendering, e.g. {bad[:5]}"
