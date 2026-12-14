"""Relations of `heading_levels` over the real tests (M495 to M497): the gold's own headings,
written as an output's
headings at levels that follow the gold's depths, pass; the same with the levels shifted pass; the
same with two
adjacent depths swapped fail. M436 and M437 pin the rule on fixtures; these run it over every real test."""

import html

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, of, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings
from support.shard import pool_shard


TITLES = st.lists(
    st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9), min_size=2, max_size=6, unique=True
)


def _gold(titles, depths):
    return headings.HeadingLevels(tuple(titles), tuple(depths))


def _out(titles, depths, level_of) -> str:
    return "".join(f"<h{level_of(d)}>{t}</h{level_of(d)}>" for t, d in zip(titles, depths, strict=True))


def _ok(titles, depths, level_of) -> bool:
    return headings.heading_levels(_gold(titles, depths), views.html(_out(titles, depths, level_of)))[0]


@relation(
    HOLDS,
    domain="2 to 6 distinct titles at 1 to 3 depths in any order, written as headings at levels depth + 1",
    pool=None,
)
@given(TITLES, st.data())
def test_headings_written_at_their_gold_depths_pass(titles, data):
    """A `heading_levels` test passes an output that writes its gold headings, in order, at levels
    that follow the gold's depths. [M495]
    Why it matters for a score: a faithful output of the gold's own headings must score."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    assert _ok(titles, depths, lambda d: d + 1)


@relation(HOLDS, domain="the outputs of M495 with every level shifted down by 1 to 3", pool=None)
@given(TITLES, st.data(), st.integers(1, 3))
def test_a_uniform_level_shift_passes(titles, data, shift):
    """The same test passes the headings with every level shifted by the same amount (`<h2>` for
    `<h1>`). [M496]
    Why it matters for a score: the level numbers are never read, only how the levels relate."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    assert _ok(titles, depths, lambda d: d + 1 + shift)


@relation(
    HOLDS,
    domain="the titles of M495 with at least two depths, the levels of the two lowest depths swapped",
    pool=None,
)
@given(TITLES, st.data())
def test_two_adjacent_depths_swapped_fail(titles, data):
    """The same test fails the headings with every heading of one depth written at the level of the
    next depth and the reverse. [M497]
    Why it matters for a score: a page whose headings nest the wrong way round is not the gold's outline."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    ds = sorted(set(depths))
    if len(ds) < 2:
        depths[0], depths[-1] = 0, 1
        ds = [0, 1]
    a, b = ds[0], ds[1]
    assert not _ok(titles, depths, lambda d: {a: b, b: a}.get(d, d) + 1)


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
def test_every_real_heading_test_passes_its_own_headings():
    """Every real `heading_levels` test passes an output that writes its gold headings, in order, as
    `<hN>` with N the gold's depth plus one. [M495]
    Why it matters for a score: a faithful output of the gold's own headings must score; a test
    that fails its own gold is a gold error."""
    tests = [t for t in pool_shard(of(headings.HeadingLevels)) if max(t.params.depths) <= 4]
    bad = [t.id for t in tests if not _passes(t, lambda d: d + 1)]
    assert not bad, f"{len(bad)} of {len(tests)} real heading tests fail their own gold headings: {bad[:6]}"


@every_real_test(
    "heading tests", note="every real heading_levels test passes the same headings shifted one level down"
)
def test_every_real_heading_test_ignores_a_uniform_level_shift():
    """Every real `heading_levels` test that passes its own gold headings also passes them all one
    level lower (`<h2>` for `<h1>`). [M496]
    Why it matters for a score: the levels themselves are never read, only how they relate."""
    tests = [
        t
        for t in pool_shard(of(headings.HeadingLevels))
        if max(t.params.depths) <= 4 and _passes(t, lambda d: d + 1)
    ]
    bad = [t.id for t in tests if not _passes(t, lambda d: d + 2)]
    assert not bad, f"{len(bad)} of {len(tests)} real heading tests read a level shift: {bad[:6]}"


@every_real_test(
    "heading tests",
    note="every real heading_levels test with two or more depths fails with two adjacent depths swapped",
)
def test_every_real_heading_test_fails_with_two_adjacent_depths_swapped():
    """Every real `heading_levels` test with two or more distinct depths that passes its own gold
    headings fails them with two adjacent depths swapped
    (every heading of one depth written at the other's level and the reverse). [M497]
    Why it matters for a score: a page whose headings are nested the wrong way round is not the
    gold's outline."""
    bad, n = [], 0
    for t in pool_shard(of(headings.HeadingLevels)):
        ds = sorted(set(t.params.depths))
        if len(ds) < 2 or max(ds) > 4 or not _passes(t, lambda d: d + 1):
            continue
        n += 1
        a, b = ds[0], ds[1]
        if _passes(t, lambda d, a=a, b=b: {a: b, b: a}.get(d, d) + 1):
            bad.append(t.id)
    assert not bad, f"{len(bad)} of {n} real heading tests pass with two depths swapped: {bad[:6]}"
