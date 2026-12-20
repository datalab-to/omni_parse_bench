"""Dataset-mode @every_real_test checks from test_heading_real.py."""

from __future__ import annotations

import html

from metamorphic.common import every_real_test

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings

from ._helpers import run_meta


def _page(t, level_of) -> str:
    p = t.params
    return "".join(
        f"<h{level_of(d)}>{html.escape(h)}</h{level_of(d)}>"
        for h, d in zip(p.headings, p.depths, strict=True)
    )


def _passes(t, level_of) -> bool:
    return headings.heading_levels(t.params, views.html(_page(t, level_of)))[0]


@every_real_test(
    "heading tests",
    note="every real heading_levels test passes the gold's headings written at levels depth + 1",
)
def test_every_real_heading_test_passes_its_own_headings(dataset_ctx, sample_pools):
    """Every real `heading_levels` test passes an output that writes its gold headings, in order, as
    `<hN>` with N the gold's depth plus one. [M495]
    Why it matters for a score: a faithful output of the gold's own headings must score."""
    tests = [t for t in sample_pools.headings if max(t.params.depths) <= 4]

    def _check(t, _state) -> list[str]:
        return [] if _passes(t, lambda d: d + 1) else [t.id]

    bad = run_meta(dataset_ctx, "heading_own", tests, _check)
    assert not bad, f"{len(bad)} of {len(tests)} real heading tests fail their own gold headings: {bad[:6]}"


@every_real_test(
    "heading tests", note="every real heading_levels test passes the same headings shifted one level down"
)
def test_every_real_heading_test_ignores_a_uniform_level_shift(dataset_ctx, sample_pools):
    """Every real `heading_levels` test that passes its own gold headings also passes them all one
    level lower (`<h2>` for `<h1>`). [M496]
    Why it matters for a score: the levels themselves are never read, only how they relate."""
    tests = [t for t in sample_pools.headings if max(t.params.depths) <= 4]

    def _check(t, _state) -> list[str]:
        if not _passes(t, lambda d: d + 1):
            return []
        return [] if _passes(t, lambda d: d + 2) else [t.id]

    bad = run_meta(dataset_ctx, "heading_shift", tests, _check)
    assert not bad, f"{len(bad)} of {len(tests)} real heading tests read a level shift: {bad[:6]}"


@every_real_test(
    "heading tests",
    note="every real heading_levels test with two or more depths fails with two adjacent depths swapped",
)
def test_every_real_heading_test_fails_with_two_adjacent_depths_swapped(dataset_ctx, sample_pools):
    """Every real `heading_levels` test with two or more distinct depths that passes its own gold
    headings fails them with two adjacent depths swapped. [M497]
    Why it matters for a score: a page whose headings are nested the wrong way round is not the
    gold's outline."""

    def _check(t, _state) -> list[str]:
        ds = sorted(set(t.params.depths))
        if len(ds) < 2 or max(ds) > 4 or not _passes(t, lambda d: d + 1):
            return []
        a, b = ds[0], ds[1]
        return [t.id] if _passes(t, lambda d, a=a, b=b: {a: b, b: a}.get(d, d) + 1) else []

    bad = run_meta(dataset_ctx, "heading_depth_swap", sample_pools.headings, _check)
    assert not bad, f"{len(bad)} real heading tests pass with two depths swapped: {bad[:6]}"
