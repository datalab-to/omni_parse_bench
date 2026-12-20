"""Every gold JSON conforms to schema, outputs match manifest, and global test.id uniqueness."""

from __future__ import annotations

import collections
import json

import pytest

from omni_parse_bench.scorers.unit_tests import tests as gold

from ._bounds import run_bounded
from .conftest import NUM_BUCKETS


@pytest.mark.parametrize("bucket", range(NUM_BUCKETS))
def test_schema_and_structural_invariants(dataset_ctx, bucket: int) -> None:
    pages = dataset_ctx.bucket_pages(bucket)

    def _check_page(page, _state) -> list[str]:
        try:
            ts = dataset_ctx.read_page(page)
        except ValueError as exc:
            return [f"{page.page_id}: {exc}"]
        if not ts:
            return [f"{page.page_id}: gold file has no tests"]
        wants = gold.wants(ts)
        if frozenset(page.outputs) != wants:
            return [f"{page.page_id}: manifest outputs {sorted(page.outputs)} != gold wants {sorted(wants)}"]
        return []

    bad = run_bounded(
        f"schema[{bucket}]",
        pages,
        _check_page,
        item_id=lambda p: (p.page_id, ""),
        item_timeout_s=dataset_ctx.page_timeout,
        deadline=dataset_ctx.deadline,
        shard=dataset_ctx.shard,
    )
    assert not bad, f"{len(bad)} schema/invariant failures, e.g. {bad[:5]}"


def test_global_test_id_uniqueness(dataset_ctx) -> None:
    if dataset_ctx.shard_index != 0:
        return
    counts: collections.Counter[str] = collections.Counter()
    bad_json: list[str] = []
    for p in dataset_ctx.all_pages:
        try:
            doc = json.loads(p.gt_path.read_bytes())
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            bad_json.append(f"{p.page_id}: {exc}")
            continue
        for raw in doc.get("tests", ()) if isinstance(doc, dict) else ():
            if isinstance(raw, dict) and "id" in raw:
                counts[str(raw["id"])] += 1
    assert not bad_json, f"{len(bad_json)} unreadable gold files, e.g. {bad_json[:5]}"
    dups = [tid for tid, n in counts.items() if n > 1]
    assert not dups, f"{len(dups)} duplicate test ids across dataset, e.g. {dups[:5]}"
