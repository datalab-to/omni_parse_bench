"""Pytest configuration and shared session fixtures for bounded dataset mode.

Entry point:
    pytest tests/env_suites/dataset --dataset PATH
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from omni_bench_core import data as core_data

from omni_parse_bench import data
from omni_parse_bench.scorers.unit_tests import lint
from omni_parse_bench.scorers.unit_tests import tests as gold

from ._bounds import parse_shard, shard_slice
from ._sample import SamplePools, build_pools, sample_from_pages

NUM_BUCKETS = 8


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("dataset", "bounded dataset-mode verification")
    group.addoption(
        "--dataset",
        action="store",
        default=None,
        help="Path to a dataset root holding manifest.parquet and gold/.",
    )
    group.addoption(
        "--shard",
        action="store",
        default="0/1",
        help="Page-level shard i/N (0 <= i < N) across multi-pod runs.",
    )
    group.addoption(
        "--page-timeout",
        action="store",
        type=float,
        default=0.0,
        help="Per-item wall-clock timeout in seconds (lint: 2x); 0, the default, is none.",
    )
    group.addoption(
        "--run-budget",
        action="store",
        type=float,
        default=0.0,
        help="Whole-run wall-clock budget in seconds across all checks; 0, the default, is none.",
    )
    group.addoption(
        "--check-doc-counts",
        action="store_true",
        default=False,
        help="Also verify docs/counts.json and doc markers against the dataset.",
    )
    group.addoption(
        "--meta-sample-per-type",
        action="store",
        type=int,
        default=100,
        help="Stratified real-gold sample cap per test type for metamorphic_real.",
    )
    group.addoption(
        "--meta-seed",
        action="store",
        type=int,
        default=0,
        help="Deterministic seed for metamorphic_real stratified sampling.",
    )


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    if collection_path.name == "test_doc_counts.py" and not config.getoption("--check-doc-counts"):
        return True
    return None


@dataclass
class DatasetContext:
    root: Path
    all_pages: tuple[data.Page, ...]
    shard_pages: tuple[data.Page, ...]
    shard: str
    shard_index: int
    shard_total: int
    page_timeout: float
    deadline: float
    meta_sample_per_type: int
    meta_seed: int
    _page_cache: dict[str, tuple[gold.Test, ...]] = field(default_factory=dict)
    _exemptions: dict[str, dict[str, str]] | None = None
    _sample_pools: SamplePools | None = None

    def bucket_pages(self, bucket: int) -> list[data.Page]:
        return list(self.shard_pages[bucket::NUM_BUCKETS])

    def read_page(self, page: data.Page) -> tuple[gold.Test, ...]:
        cached = self._page_cache.get(page.page_id)
        if cached is not None:
            return cached
        ts = gold.read(page.gt_path)
        self._page_cache[page.page_id] = ts
        return ts

    def exemptions(self) -> dict[str, dict[str, str]]:
        if self._exemptions is None:
            self._exemptions = lint.exemptions(self.root)
        return self._exemptions

    def sample_pools(self) -> SamplePools:
        if self._sample_pools is None:
            sampled = sample_from_pages(
                self.all_pages,
                per_type=self.meta_sample_per_type,
                seed=self.meta_seed,
            )
            self._sample_pools = build_pools(sampled)
        return self._sample_pools


@pytest.fixture(scope="session")
def dataset_ctx(request: pytest.FixtureRequest) -> DatasetContext:
    raw_path = request.config.getoption("--dataset")
    if not raw_path:
        raise pytest.UsageError("dataset mode requires --dataset PATH")
    root = Path(raw_path).expanduser()
    if not (root / core_data.MANIFEST).exists():
        raise pytest.UsageError(f"--dataset {str(root)!r} holds no {core_data.MANIFEST}")
    shard_spec = request.config.getoption("--shard")
    shard_index, shard_total = parse_shard(shard_spec)
    page_timeout = float(request.config.getoption("--page-timeout"))
    run_budget = float(request.config.getoption("--run-budget"))
    meta_sample_per_type = int(request.config.getoption("--meta-sample-per-type"))
    meta_seed = int(request.config.getoption("--meta-seed"))

    _, pages = data.read_manifest(root)
    ordered = tuple(sorted(pages, key=lambda p: p.page_id))
    sliced = tuple(shard_slice(ordered, shard_spec))
    return DatasetContext(
        root=root,
        all_pages=ordered,
        shard_pages=sliced,
        shard=shard_spec,
        shard_index=shard_index,
        shard_total=shard_total,
        page_timeout=page_timeout,
        deadline=time.monotonic() + run_budget if run_budget > 0 else math.inf,
        meta_sample_per_type=meta_sample_per_type,
        meta_seed=meta_seed,
    )


@pytest.fixture(scope="session")
def sample_pools(dataset_ctx: DatasetContext) -> SamplePools:
    return dataset_ctx.sample_pools()
