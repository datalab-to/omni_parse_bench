# ruff: noqa: E501
"""Relations of `heading_levels`: only the order of the levels is read, so a shift or a monotone relabel of every
level keeps the verdict, swapping a parent's level with its child's flips it, a heading that is no heading
fails, and a markdown page reads as the HTML of the same headings (docs/scoring/heading_levels.md)."""
from __future__ import annotations

from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import markdown, views
from omni_parse_bench.scorers.unit_tests import headings

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)
# gold: 2 to 6 distinct headings, each with a depth; the depths are made dense from 0 (`dense`)
TREE = st.tuples(st.lists(WORD, min_size=2, max_size=6, unique=True), st.data())


def dense(depths: list[int]) -> tuple[int, ...]:
    rank = {d: i for i, d in enumerate(sorted(set(depths)))}
    return tuple(rank[d] for d in depths)


def gold(words, depths) -> headings.HeadingLevels:
    return headings.HeadingLevels(tuple(words), dense(depths))


def html_of(words, levels, plain=()) -> str:
    return "".join(f"<p>{w}</p>" if i in plain else f"<h{lv}>{w}</h{lv}>" for i, (w, lv) in enumerate(zip(words, levels, strict=True)))


def md_of(words, levels) -> str:
    return "\n\n".join(f"{'#' * lv} {w}" for w, lv in zip(words, levels, strict=True))


def ok(t, html) -> bool:
    return headings.heading_levels(t, views.html(html))[0]


@st.composite
def pages(draw, low=1, high=6):
    """Distinct words, a depth for each, and the levels of an output that follow the depths: a depth is one level."""
    words = draw(st.lists(WORD, min_size=2, max_size=6, unique=True))
    depths = [draw(st.integers(0, 2)) for _ in words]
    assume(len(set(depths)) >= 2)
    t = gold(words, depths)
    top = max(t.depths)
    gap = draw(st.integers(1, 2))
    start = draw(st.integers(low, max(low, high - top * gap)))
    assume(start + top * gap <= high)
    return t, [start + d * gap for d in t.depths]


@relation(HOLDS, domain="random pages of 2 to 6 distinct headings at 2 or 3 depths, each depth one level, a step of 1 or 2 "
                        "between levels x every shift of all levels that keeps them within h1 to h6")
@given(pages(), st.integers(-5, 5))
def test_shifting_every_level_keeps_the_verdict(page, shift):
    """Headings whose levels follow the gold's depths pass `heading_levels`, and moving every level up or down by
    the same amount, or spreading the levels apart, keeps the pass; the verdict of levels that do not follow the
    depths is also unchanged by a shift. [M418]
    Why it matters for a score: the test asks for the hierarchy, never for `h1` and `h2` in particular, so a page
    that starts its headings at `h2` is graded like one that starts at `h1`."""
    t, levels = page
    assert ok(t, html_of(t.headings, levels))
    moved = [lv + shift for lv in levels]
    assume(all(1 <= lv <= 6 for lv in moved))
    assert ok(t, html_of(t.headings, moved))
    other = [1 + (i % 2) for i in range(len(levels))]       # levels that need not follow the depths
    assert ok(t, html_of(t.headings, other)) is ok(t, html_of(t.headings, [lv + 1 for lv in other]))


@relation(HOLDS, domain="random pages of 2 to 6 distinct headings at 2 or 3 depths x every pair of headings of two "
                        "depths, their levels swapped")
@given(pages(), st.data())
def test_swapping_a_parent_and_a_child_level_fails(page, data):
    """For a page that passes, exchanging the levels of a heading and one of a deeper depth fails: the child is
    above its parent. [M419]
    Why it matters for a score: a system that inverts its hierarchy (the section as a title, the title as a
    section) cannot pass by having the right set of levels."""
    t, levels = page
    pairs = [(i, j) for i in range(len(levels)) for j in range(len(levels)) if t.depths[i] < t.depths[j]]
    i, j = data.draw(st.sampled_from(pairs))
    swapped = list(levels)
    swapped[i], swapped[j] = levels[j], levels[i]
    assert ok(t, html_of(t.headings, levels))
    assert not ok(t, html_of(t.headings, swapped))


@relation(HOLDS, domain="random pages of 2 to 6 distinct headings at 2 or 3 depths x every heading written as a "
                        "paragraph, bold text or a div instead of a heading")
@given(pages(), st.data(), st.sampled_from(["<p>{}</p>", "<p><b>{}</b></p>", "<div>{}</div>", "<b>{}</b>"]))
def test_a_heading_demoted_to_plain_text_fails(page, data, wrap):
    """For a page that passes, writing any one of the headings as a paragraph, bold text or a div fails: the text
    is there, but the output did not mark it as a heading. [M420]
    Why it matters for a score: bold text on a line of its own is how a system that missed the structure writes a
    heading, and the hierarchy is lost."""
    t, levels = page
    i = data.draw(st.integers(0, len(levels) - 1))
    parts = [wrap.format(w) if k == i else f"<h{lv}>{w}</h{lv}>" for k, (w, lv) in enumerate(zip(t.headings, levels, strict=True))]
    assert ok(t, html_of(t.headings, levels))
    assert not ok(t, "".join(parts))


@relation(HOLDS, domain="random pages of 2 to 6 distinct headings x any levels h1 to h6 for each, written as "
                        "HTML headings and as markdown `#` headings, and as markdown with a setext underline "
                        "for levels 1 and 2")
@given(pages(), st.lists(st.integers(1, 6), min_size=6, max_size=6))
def test_markdown_and_html_of_the_same_headings_agree(page, any_levels):
    """The verdict on a markdown page equals the verdict on the HTML of the same headings, for levels that follow
    the depths and for any levels. [M421]
    Why it matters for a score: a markdown system and an HTML system are graded alike on the same hierarchy."""
    t, levels = page
    for lv in (levels, any_levels[:len(t.headings)]):
        assert ok(t, markdown.to_html(md_of(t.headings, lv))) is ok(t, html_of(t.headings, lv))
    under = {1: "=" * 4, 2: "-" * 4}
    setext = "\n\n".join(f"{w}\n{under[lv]}" if lv in under else f"{'#' * lv} {w}" for w, lv in zip(t.headings, levels, strict=True))
    assert ok(t, markdown.to_html(setext)) is ok(t, html_of(t.headings, levels))


@relation(HOLDS, domain="random pages of 2 to 6 distinct headings at 2 or 3 depths x the headings in any order, "
                        "their levels stretched by any increasing map, and two depths merged into one level")
@given(pages(), st.randoms(use_true_random=False))
def test_only_the_order_of_the_levels_and_not_the_page_order_decides(page, rnd):
    """For a page that passes, writing the headings in any order, or relabeling the levels by any increasing map,
    still passes; giving two headings of different depths one level fails. [M422]
    Why it matters for a score: where a heading stands is `order`'s test, and how deep it is, is this one's: a
    system is not penalised twice for one mistake, and a hierarchy drawn at other absolute levels is the same
    hierarchy."""
    t, levels = page
    idx = list(range(len(levels)))
    rnd.shuffle(idx)
    assert ok(t, html_of([t.headings[i] for i in idx], [levels[i] for i in idx]))
    distinct = sorted(set(levels))
    relabel = {lv: 1 + k for k, lv in enumerate(distinct)}
    assert ok(t, html_of(t.headings, [relabel[lv] for lv in levels]))
    a, b = distinct[0], distinct[1]
    merged = [a if lv == b else lv for lv in levels]
    assert not ok(t, html_of(t.headings, merged))
