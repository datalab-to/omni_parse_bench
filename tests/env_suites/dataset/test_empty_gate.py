"""Empty-output gate and page_near_empty max_chars + 1 rejection."""

from __future__ import annotations

import pytest

from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    empty_page,
    figure,
    no_excess,
    no_invented,
    table_shape,
)
from omni_parse_bench.scorers.unit_tests import layout as layout_format
from omni_parse_bench.scorers.unit_tests import tests as gold

from ._bounds import run_bounded
from .conftest import NUM_BUCKETS

EMPTY = {"html": "", "blocks": []}
_PASSES_EMPTY = (
    empty_page.PageNearEmpty
    | layout_format.LayoutAbsent
    | no_excess.NoExcessRepeats
    | no_invented.NoInventedText
    | table_shape.MaxTables
    | table_shape.EmptyCellRatio
    | table_shape.NoBlockInCell
    | figure.AltText
)


def _passes_empty(t: gold.Test) -> bool:
    return isinstance(t.params, _PASSES_EMPTY) or t.test_type == "absent"  # its gate is blank (schema.py)


@pytest.mark.parametrize("bucket", range(NUM_BUCKETS))
def test_empty_output_gate(dataset_ctx, bucket: int) -> None:
    pages = dataset_ctx.bucket_pages(bucket)

    def _check_page(page, state) -> list[str]:
        try:
            ts = dataset_ctx.read_page(page)
        except ValueError as exc:
            return [f"{page.page_id}: unreadable ({exc})"]
        out: list[str] = []
        verdicts = scorer.score(
            EMPTY,
            ts,
            explain=False,
            enforce_work=True,
            raise_errors=True,
        )
        for t, v in zip(ts, verdicts, strict=True):
            state.test_id = t.id
            want = "pass" if _passes_empty(t) else "fail"
            if v.result != want:
                out.append(f"{page.page_id}/{t.id}: EMPTY got {v.result}, want {want} ({v.why[:80]})")
            if isinstance(t.params, empty_page.PageNearEmpty):
                over = {"html": f"<p>{'x' * (t.params.max_chars + 1)}</p>"}
                [vo] = scorer.score(
                    over,
                    [t],
                    explain=False,
                    enforce_work=True,
                    raise_errors=True,
                )
                if vo.result != "fail":
                    out.append(f"{page.page_id}/{t.id}: max_chars+1 passed ({vo.why[:80]})")
        return out

    bad = run_bounded(
        f"empty_gate[{bucket}]",
        pages,
        _check_page,
        item_id=lambda p: (p.page_id, ""),
        item_timeout_s=dataset_ctx.page_timeout,
        deadline=dataset_ctx.deadline,
        shard=dataset_ctx.shard,
    )
    assert not bad, f"{len(bad)} empty-gate failures, e.g. {bad[:5]}"
