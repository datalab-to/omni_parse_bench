"""Layout laws (`layout_kind.md`, `layout_absent.md`): box scaling/shifting invariance, half-area
threshold, equal-area ties, block order/splitting/merging/text-irrelevance, and `layout_absent` duality."""

import json
import tempfile
from pathlib import Path

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st
from support.answers import answer
from support.shard import pool_shard, sharded
from support.witness import witness_check

from metamorphic.common import LAYOUT
from omni_parse_bench import data, score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import layout as layout_format
from omni_parse_bench.scorers.unit_tests import schema, unit_tests
from omni_parse_bench.scorers.unit_tests.layout import box_area as area
from omni_parse_bench.scorers.unit_tests.layout import box_intersection as intersection

LABELS = st.sampled_from(views.LABELS)
GRID_BOX = st.tuples(*[st.integers(0, 64).map(lambda k: k / 64)] * 4).map(
    lambda b: (min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3]))
)
WIDE_BOX = st.tuples(*[st.floats(0, 0.5)] * 2, *[st.floats(0.05, 0.5)] * 2).map(
    lambda b: (b[0], b[1], b[0] + b[2], b[1] + b[3])
)
BLOCKS = st.lists(st.tuples(LABELS, GRID_BOX), max_size=5)

INEXACT = (
    st.lists(WIDE_BOX, min_size=1, max_size=2),
    LABELS,
    st.lists(st.tuples(LABELS, WIDE_BOX), max_size=4),
    st.floats(0.05, 1),
    st.floats(0, 1),
    st.floats(0, 1),
)


def layout_passes(place, kind, blocks, scale=1.0, dx=0.0, dy=0.0) -> bool:
    """Whether a `layout_kind` test of `kind` at `place` passes on `blocks`, every box scaled then shifted."""
    move = lambda b: (b[0] * scale + dx, b[1] * scale + dy, b[2] * scale + dx, b[3] * scale + dy)
    test = layout_format.LayoutKind(schema.Text("x", 0, tuple(map(move, place))), kind)
    return layout_format.layout_kind(test, [views.Block(label, move(b), "") for label, b in blocks])[0]


@given(
    st.lists(GRID_BOX, min_size=1, max_size=2),
    LABELS,
    BLOCKS,
    st.sampled_from([1 / 2, 1 / 4, 1 / 8, 1]),
    st.integers(0, 64),
    st.integers(0, 64),
)
def test_a_layout_verdict_survives_scaling_and_shifting_every_box(place, kind, blocks, scale, fx, fy):
    """A `layout_kind` verdict is the same after every box is scaled by 1/2, 1/4, or 1/8 and shifted
    within the page."""
    dx, dy = int(fx * (1 - scale)) / 64, int(fy * (1 - scale)) / 64
    verdict = layout_passes(place, kind, blocks)
    assert layout_passes(place, kind, blocks, scale) == verdict
    assert layout_passes(place, kind, blocks, scale, dx, dy) == verdict
    assert layout_passes(place, kind, blocks, 1.0, dx, dy) == verdict


def kept_for_inexact_scale(place, blocks) -> bool:
    """No block within 1e-6 of covering half the place, and no area tie between distinct labels."""
    total = sum(area(b) for b in place)
    return all(
        abs(sum(area(intersection(x, blk)) for x in place) / total - 0.5) > 1e-6 for _, blk in blocks
    ) and all(
        abs(area(a) - area(b)) > 1e-7 * max(area(a), area(b)) or la == lb
        for i, (la, a) in enumerate(blocks)
        for lb, b in blocks[i + 1 :]
    )


@example(
    place=[(0, 0, 0.1, 0.1)],
    kind="text",
    scale=0.05,
    fx=0.0,
    fy=0.0,
    blocks=[("heading", (0, 0, 0.1000001, 0.1)), ("text", (0, 0, 0.1, 0.1))],
)
@given(*INEXACT)
def test_a_layout_verdict_survives_inexact_scaling_and_shifting(place, kind, blocks, scale, fx, fy):
    """A `layout_kind` verdict is unchanged when every box is scaled and shifted within the page."""
    assume(kept_for_inexact_scale(place, blocks))
    dx, dy = fx * (1 - scale) * 0.5, fy * (1 - scale) * 0.5
    assert layout_passes(place, kind, blocks, scale, dx, dy) == layout_passes(place, kind, blocks)


@given(
    st.sampled_from(LAYOUT),
    st.lists(st.tuples(LABELS, GRID_BOX), max_size=4),
    st.sampled_from([1 / 2, 1 / 4, 1]),
    st.floats(0, 1),
    st.floats(0, 1),
)
def test_a_layout_verdict_survives_scaling_and_shifting_on_loaded_tests(t, extra, scale, fx, fy):
    """Scaling and shifting invariance on loaded `layout_kind` tests."""
    p = t.params
    blocks = [(p.kind, tuple(answer(t)["blocks"][0]["bbox"])), *extra]
    dx, dy = int(fx * (1 - scale) * 64) / 64, int(fy * (1 - scale) * 64) / 64
    place = p.content.place
    assert layout_passes(place, p.kind, blocks) == layout_passes(place, p.kind, blocks, scale, dx, dy)


@pytest.mark.parametrize(
    "scale, dx, dy", [(1.0, 0.0, 0.0), (0.5, 0.25, 0.0), (0.25, 0.5, 0.5), (1 / 8, 0.0, 0.75)]
)
def test_known_blocks_give_known_verdicts_at_every_scale_and_shift(scale, dx, dy):
    """A heading inside a table holds a place and decides its verdict at every scale and shift."""
    place, heading, table = (0.25, 0.25, 0.5, 0.375), (0.125, 0.125, 0.75, 0.5), (0, 0, 1, 1)
    elsewhere = (0.8, 0.8, 1, 1)
    both = [("table", table), ("heading", heading)]
    assert layout_passes([place], "heading", both, scale, dx, dy)
    assert not layout_passes([place], "text", both, scale, dx, dy)
    assert not layout_passes([place], "table", both, scale, dx, dy)
    assert layout_passes([place], "table", [("table", table)], scale, dx, dy)
    assert not layout_passes([place], "heading", [], scale, dx, dy)
    assert not layout_passes([place], "table", [("table", elsewhere)], scale, dx, dy)


@example(place=(0.623881554931733, 0.0, 0.9572148882650664, 0.5), kind="text", scale=0.375)
@given(WIDE_BOX, st.sampled_from(["text", "table"]), st.floats(0.05, 1))
def test_a_block_covering_exactly_half_a_place_holds_it_at_every_scale(place, kind, scale):
    """A block covering exactly half of a place covers it, and one covering a millionth less does not."""
    half = (place[0], place[1], (place[0] + place[2]) / 2, place[3])
    assert layout_passes([place], kind, [(kind, half)])
    assert layout_passes([place], kind, [(kind, half)], scale)
    under = (place[0], place[1], place[0] + (place[2] - place[0]) * (0.5 - 1e-6), place[3])
    assert not layout_passes([place], kind, [(kind, under)])
    assert not layout_passes([place], kind, [(kind, under)], scale)


@example(place=(0.25, 0.25, 0.5, 0.5), first="text", second="heading")
@given(WIDE_BOX, LABELS, LABELS)
def test_of_two_blocks_with_one_box_both_hold_the_place_whichever_order_they_are_listed_in(
    place, first, second
):
    """Of two blocks with the same box over a place, both hold it regardless of listing order."""
    for kind in (first, second):
        one = layout_passes([place], kind, [(first, place), (second, place)])
        other = layout_passes([place], kind, [(second, place), (first, place)])
        assert one == other
        both = all(layout_passes([place], kind, [(x, place)]) for x in (first, second))
        assert one == both


@example(x=2, y=8, w=2, h=1)
@given(st.integers(0, 5), st.integers(0, 5), st.integers(1, 4), st.integers(1, 4))
def test_of_two_blocks_with_equal_areas_both_hold_the_place_whichever_order_they_are_listed_in(x, y, w, h):
    """Two blocks over a place whose areas are equal both hold the place regardless of listing order."""
    assume(w != h)
    x0, y0, s = x / 10, y / 10, min(w, h) / 10
    place = (x0, y0, x0 + s, y0 + s)
    wide, tall = (x0, y0, (x + w) / 10, (y + h) / 10), (x0, y0, (x + h) / 10, (y + w) / 10)
    assert not layout_passes([place], "heading", [("heading", wide), ("text", tall)])
    assert not layout_passes([place], "heading", [("heading", tall), ("text", wide)])


@given(st.lists(GRID_BOX, min_size=1, max_size=2), LABELS, BLOCKS, GRID_BOX, LABELS)
def test_a_block_away_from_the_place_does_not_change_a_layout_verdict(place, kind, blocks, extra, label):
    """Adding a block that shares no area with a place leaves its `layout_kind` verdict the same."""
    assume(all(area(intersection(x, extra)) == 0 for x in place))
    verdict = layout_passes(place, kind, blocks)
    assert layout_passes(place, kind, [*blocks, (label, extra)]) == verdict
    assert layout_passes(place, kind, [(label, extra), *blocks]) == verdict


def cover(place, box) -> float:
    """The share of the place's area that `box` covers."""
    return sum(area(intersection(x, box)) for x in place) / sum(area(x) for x in place)


def holder_index(place, blocks) -> int | None:
    """The index of the block that holds `place`, or None."""
    best = None
    for i, (_, box) in enumerate(blocks):
        if cover(place, box) >= 1 / 2 and (best is None or area(box) < area(blocks[best][1])):
            best = i
    return best


def verdicts(places, blocks) -> dict:
    return {(i, k): layout_passes(p, k, blocks) for i, p in enumerate(places) for k in views.LABELS}


def units(box) -> tuple:
    return tuple(v / 64 for v in box)


def pad(box, m) -> tuple:
    return (
        max(0, box[0] - m / 64),
        max(0, box[1] - m / 64),
        min(1, box[2] + m / 64),
        min(1, box[3] + m / 64),
    )


def with_text(blocks, texts=None) -> list:
    texts = texts or [""] * len(blocks)
    return [
        {"label": label, "bbox": list(box)} | ({} if t is None else {"text": t})
        for (label, box), t in zip(blocks, texts, strict=True)
    ]


def raw_passes(place, kind, raw) -> bool:
    test = layout_format.LayoutKind(schema.Text("x", 0, tuple(place)), kind)
    return layout_format.layout_kind(test, views.blocks(raw))[0]


@st.composite
def a_box_in(draw, x0, y0, x1, y1, least=1):
    a, c = draw(st.integers(x0, x1 - least)), draw(st.integers(y0, y1 - least))
    return units((a, c, draw(st.integers(a + least, x1)), draw(st.integers(c + least, y1))))


@st.composite
def a_split(draw):
    label = draw(LABELS)
    x, y = draw(st.integers(0, 32)), draw(st.integers(0, 32))
    x1, y1 = x + draw(st.integers(8, 32)), y + draw(st.integers(8, 32))
    places = [[draw(a_box_in(x, y, x1, y1, least=4))] for _ in range(draw(st.integers(1, 3)))]
    new = [pad(p[0], draw(st.integers(-1, 3))) for p in places]
    others = draw(BLOCKS)
    return label, units((x, y, x1, y1)), places, new, others, draw(st.integers(0, len(others)))


def split_pair(label, holder, places, new, others, at):
    if any(cover(p, n) < 1 / 2 for p, n in zip(places, new, strict=True)):
        return None
    before = [*others[:at], (label, holder), *others[at:]]
    after = [*others[:at], *[(label, n) for n in new], *others[at:]]
    for p in places:
        j, i = holder_index(p, after), holder_index(p, before)
        if j is not None and at <= j < at + len(new) and (i is None or before[i][0] != label):
            return None
    return before, after


def known_splits() -> None:
    lines = [[units((0, 0, 16, 4))], [units((0, 4, 16, 8))]]
    whole = ("heading", units((0, 0, 16, 8)))
    rows = [("heading", units((0, 0, 64, 4))), ("heading", units((0, 4, 64, 8)))]
    page = ("text", units((0, 0, 64, 64)))
    assert verdicts(lines, [page, whole]) == verdicts(lines, [page, *rows])
    assert layout_passes(lines[0], "heading", [page, *rows])
    line = [units((0, 0, 16, 8))]
    halves = [("heading", units((0, 0, 8, 8))), ("heading", units((8, 0, 16, 8)))]
    assert verdicts([line], [whole]) == verdicts([line], halves)
    assert layout_passes(line, "heading", halves) and not layout_passes(line, "text", halves)


@given(a_split())
def test_splitting_a_block_into_blocks_of_its_label_keeps_every_verdict(draw):
    """Replacing a block of label L by several blocks of label L covering half of each place keeps
    every `layout_kind` verdict."""
    known_splits()
    label, holder, places, new, others, at = draw
    pair = split_pair(label, holder, places, new, others, at)
    assume(pair is not None)
    before, after = pair
    assert verdicts(places, after) == verdicts(places, before)


@st.composite
def a_merge(draw):
    label = draw(LABELS)
    x0, y0 = draw(st.integers(0, 24)), draw(st.integers(0, 24))
    x1 = x0 + draw(st.integers(8, 32))
    ys = [y0]
    for _ in range(draw(st.integers(2, 3))):
        ys.append(ys[-1] + draw(st.integers(4, 12)))
    strips = [units((x0, a, x1, b)) for a, b in zip(ys, ys[1:], strict=False)]
    places = [[draw(a_box_in(x0, a, x1, b, least=2))] for a, b in zip(ys, ys[1:], strict=False)]
    others = draw(BLOCKS)
    return label, strips, units((x0, y0, x1, ys[-1])), places, others, draw(st.integers(0, len(others)))


def known_merges() -> None:
    first, second = units((0, 0, 32, 8)), units((0, 8, 32, 16))
    places, union, page = (
        [[first], [second]],
        ("text", units((0, 0, 32, 16))),
        ("figure", units((0, 0, 64, 64))),
    )
    assert verdicts(places, [("text", first), ("text", second), page]) == verdicts(places, [union, page])
    middle = ("heading", units((0, 0, 32, 12)))
    apart = verdicts(places, [("text", first), ("text", second), middle, page])
    merged = verdicts(places, [union, middle, page])
    for i in range(2):
        assert apart[i, "text"] and not apart[i, "heading"]
        assert merged[i, "heading"] and not merged[i, "text"]


@given(a_merge())
def test_merging_adjacent_blocks_of_one_label_keeps_every_verdict_unless_a_block_lies_between(draw):
    """Replacing adjacent blocks of one label by their union keeps every `layout_kind` verdict unless
    an intervening block has an area between the smallest block and the union."""
    known_merges()
    label, strips, union, places, others, at = draw
    low = min(area(s) for s in strips)
    for p in places:
        for _, o in others:
            assume(cover(p, o) < 1 / 2 or not low <= area(o) <= area(union))
    before = [*others[:at], *[(label, s) for s in strips], *others[at:]]
    after = [*others[:at], (label, union), *others[at:]]
    assert verdicts(places, after) == verdicts(places, before)


TEXTS = st.one_of(
    st.none(),
    st.just(""),
    st.text(max_size=30),
    st.sampled_from(["<table><tr><td>1</td></tr></table>", "<b>x</b>", "$$x$$", "&amp;" * 50, "\n\n"]),
)


@given(st.lists(GRID_BOX, min_size=1, max_size=2), BLOCKS, st.lists(TEXTS, min_size=5, max_size=5))
def test_a_blocks_text_never_changes_a_layout_verdict(place, blocks, texts):
    """Replacing the text of any block, or leaving it out, keeps every `layout_kind` verdict."""
    for kind in views.LABELS:
        plain = raw_passes(place, kind, with_text(blocks))
        with witness_check(locals()):
            assert raw_passes(place, kind, with_text(blocks, texts[: len(blocks)])) == plain
        with witness_check(locals()):
            assert raw_passes(place, kind, with_text(blocks, ["a line of text"] * len(blocks))) == plain
    box = units((0, 0, 32, 8))
    for text in ("", None, "<p>caption</p>", "a line of text"):
        with witness_check(locals()):
            assert raw_passes([box], "heading", with_text([("heading", box)], [text]))
        with witness_check(locals()):
            assert not raw_passes([box], "text", with_text([("heading", box)], [text]))
        both = with_text([("text", box), ("figure", units((0, 0, 64, 64)))], [text, "x"])
        with witness_check(locals()):
            assert raw_passes([box], "text", both) and not raw_passes([box], "figure", both)


@st.composite
def a_nested_block(draw):
    place = [draw(a_box_in(8, 8, 56, 56, least=4))]
    holder = (draw(LABELS), pad(place[0], draw(st.integers(2, 12))))
    others = draw(BLOCKS)
    return place, holder, others, draw(st.integers(0, len(others))), draw(LABELS), draw(st.integers(-1, 1))


def known_nested() -> None:
    place = [units((0, 0, 32, 8))]
    page, line, nested = (
        ("figure", units((0, 0, 64, 64))),
        ("text", units((0, 0, 40, 12))),
        ("caption", units((0, 0, 32, 8))),
    )
    assert layout_passes(place, "text", [page, line])
    assert not layout_passes(place, "text", [page, line, nested])
    assert not layout_passes(place, "text", [nested, line, page])
    assert layout_passes(place, "text", [page, line, ("list", units((0, 0, 32, 8)))])
    assert not layout_passes(place, "figure", [page, line, nested])


@given(a_nested_block())
def test_a_smaller_covering_block_of_a_failing_label_inside_the_holder_flips_pass_to_fail(draw):
    """Adding a smaller covering block of a failing label inside the holder flips pass to fail."""
    known_nested()
    place, holder, others, at, label, move = draw
    blocks = [*others[:at], holder, *others[at:]]
    assume(holder_index(place, blocks) == at)
    kind, box = holder
    assume(label != kind and not (kind == "text" and label in ("list", "form")))
    inside = intersection(pad(place[0], move), box)
    assume(cover(place, inside) >= 1 / 2 and area(inside) < area(box))
    for pos in {at, at + 1}:
        added = [*blocks[:pos], (label, inside), *blocks[pos:]]
        with witness_check(locals()):
            assert layout_passes(place, kind, blocks)
        with witness_check(locals()):
            assert not layout_passes(place, kind, added)
        with witness_check(locals()):
            assert layout_passes(place, kind, [*added[:pos], *added[pos + 1 :]])


@st.composite
def a_page_with_a_small_block(draw):
    places = [
        draw(st.lists(a_box_in(0, 0, 64, 64, least=2), min_size=1, max_size=2))
        for _ in range(draw(st.integers(1, 3)))
    ]
    blocks = draw(BLOCKS)
    return places, blocks, draw(LABELS), draw(GRID_BOX), draw(st.integers(0, len(blocks)))


def known_sub_half() -> None:
    place = [units((0, 0, 32, 8))]
    page = ("text", units((0, 0, 64, 64)))
    for width in (13, 15):
        small = ("heading", units((0, 0, width, 8)))
        assert layout_passes(place, "text", [page, small]) and not layout_passes(
            place, "heading", [page, small]
        )
        assert layout_passes(place, "text", [small, page])


@given(a_page_with_a_small_block())
def test_a_block_covering_less_than_half_of_every_place_changes_no_verdict(draw):
    """Adding a block covering less than half of every place keeps every `layout_kind` verdict."""
    known_sub_half()
    places, blocks, label, box, at = draw
    assume(all(cover(p, box) < 1 / 2 for p in places))
    assert verdicts(places, [*blocks[:at], (label, box), *blocks[at:]]) == verdicts(places, blocks)


@st.composite
def a_grown_holder(draw):
    place = [draw(a_box_in(8, 8, 56, 56, least=4))]
    holder = (draw(LABELS), pad(place[0], draw(st.integers(0, 8))))
    others = draw(BLOCKS)
    return (
        place,
        holder,
        others,
        draw(st.integers(0, len(others))),
        [draw(st.integers(0, 6)) for _ in range(4)],
    )


def known_growth() -> None:
    place, page = [units((0, 0, 16, 8))], ("figure", units((0, 0, 64, 64)))
    own = [page, ("text", units((0, 0, 16, 8)))]
    for grown in (units((0, 0, 32, 8)), units((0, 0, 48, 8)), units((0, 0, 32, 32))):
        assert verdicts([place], [page, ("text", grown)]) == verdicts([place], own)
        assert layout_passes(place, "text", [page, ("text", grown)])


@given(a_grown_holder())
def test_growing_the_holder_while_it_stays_the_smallest_cover_keeps_the_verdict(draw):
    """Enlarging the block that holds a place keeps every `layout_kind` verdict while it stays smallest."""
    known_growth()
    place, holder, others, at, grow = draw
    blocks = [*others[:at], holder, *others[at:]]
    i = holder_index(place, blocks)
    assume(i == at)
    label, box = holder
    big = (
        max(0, box[0] - grow[0] / 64),
        max(0, box[1] - grow[1] / 64),
        min(1, box[2] + grow[2] / 64),
        min(1, box[3] + grow[3] / 64),
    )
    after = [*blocks[:i], (label, big), *blocks[i + 1 :]]
    assume(holder_index(place, after) == i)
    assert verdicts([place], after) == verdicts([place], blocks)


@given(st.sampled_from(LAYOUT), st.sampled_from([None, "", "<b>x</b>", "a line of text"]), st.integers(1, 4))
def test_block_granularity_keeps_verdicts_on_loaded_tests(t, text, extra):
    """Block granularity laws on loaded `layout_kind` tests."""
    p = t.params
    place, kind = list(p.content.place), p.kind
    box = tuple(answer(t)["blocks"][0]["bbox"])
    page = ("figure" if kind != "figure" else "table", (0.0, 0.0, 1.0, 1.0))
    verdict = layout_passes(place, kind, [page, (kind, box)])
    assume(verdict and sum(area(b) for b in place) > 0)
    wide, rows = pad(box, 1), [pad(tuple(b), 0.25) for b in place]
    assume(all(area(r) < area(wide) and cover([b], r) >= 1 / 2 for b, r in zip(place, rows, strict=True)))
    assert layout_passes(place, kind, [page, *[(kind, r) for r in rows]]) == layout_passes(
        place, kind, [page, (kind, wide)]
    )
    height = box[3] - box[1]
    for twin in ((box[0], box[3], box[2], box[3] + height), (box[0], box[1] - height, box[2], box[1])):
        if 0 <= twin[1] and twin[3] <= 1:
            union = (box[0], min(box[1], twin[1]), box[2], max(box[3], twin[3]))
            with witness_check(locals()):
                assert layout_passes(place, kind, [page, (kind, box), (kind, twin)]) == verdict
            with witness_check(locals()):
                assert layout_passes(place, kind, [page, (kind, union)]) == verdict
    assert raw_passes(place, kind, with_text([page, (kind, box)], [text, text])) == verdict
    grown = [page, (kind, pad(box, extra))]
    assume(holder_index(place, grown) == 1)
    assert layout_passes(place, kind, grown) == verdict
    x0, y0, x1, y1 = (f(b[i] for b in place) for f, i in ((min, 0), (min, 1), (max, 2), (max, 3)))
    sliver = ("heading" if kind != "heading" else "table", (x0, y0, x0 + (x1 - x0) / 5, y1))
    assume(cover(place, sliver[1]) < 0.4)
    assert layout_passes(place, kind, [page, (kind, box), sliver]) == verdict
    shrunk = (box[0], box[1], box[2] - (box[2] - box[0]) / 100, box[3])
    assume(cover(place, shrunk) >= 1 / 2)
    assert not layout_passes(
        place, kind, [page, (kind, box), ("figure" if kind != "figure" else "table", shrunk)]
    )


KINDS = [k for k in views.LABELS if k != "text"]
BLANK = ("heading", "table", "caption", "equation", "footnote", "list", "code")
COORD = st.floats(0, 1, allow_nan=False)


@st.composite
def a_box(draw):
    x0, x1 = sorted((draw(COORD), draw(COORD)))
    y0, y1 = sorted((draw(COORD), draw(COORD)))
    return (x0, y0, x1, y1)


@st.composite
def a_test(draw):
    kinds = draw(
        st.one_of(st.just(BLANK), st.lists(st.sampled_from(KINDS), min_size=1, unique=True).map(tuple))
    )
    return layout_format.LayoutAbsent(kinds), [k for k in views.LABELS if k not in kinds]


def blocks_of(labels, boxes, texts=None) -> tuple[views.Block, ...]:
    raw = [
        {"label": b, "bbox": list(box), "text": (texts or [""] * len(labels))[i]}
        for i, (b, box) in enumerate(zip(labels, boxes, strict=True))
    ]
    return views.blocks(raw)


def _la_passes(t, blocks) -> bool:
    return layout_format.layout_absent(t, blocks)[0]


@given(a_test(), st.data())
def test_a_forbidden_block_added_anywhere_fails(test, data):
    """A block list of allowed labels passes `layout_absent`; adding one forbidden block fails."""
    t, allowed = test
    labels = data.draw(st.lists(st.sampled_from(allowed), max_size=6)) if allowed else []
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    assert _la_passes(t, blocks_of(labels, boxes))
    i = data.draw(st.integers(0, len(labels)))
    bad = data.draw(st.sampled_from(t.kinds))
    labels2, boxes2 = [*labels[:i], bad, *labels[i:]], [*boxes[:i], data.draw(a_box()), *boxes[i:]]
    assert not _la_passes(t, blocks_of(labels2, boxes2)), (t.kinds, labels2)


@given(a_test(), st.data())
def test_an_allowed_block_added_or_relabeled_within_the_allowed_kinds_keeps_the_verdict(test, data):
    """Adding or relabeling a block within allowed kinds keeps the `layout_absent` verdict."""
    t, allowed = test
    labels = data.draw(st.lists(st.sampled_from(views.LABELS), max_size=6))
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    before = _la_passes(t, blocks_of(labels, boxes))
    if allowed:
        i = data.draw(st.integers(0, len(labels)))
        labels2 = [*labels[:i], data.draw(st.sampled_from(allowed)), *labels[i:]]
        boxes2 = [*boxes[:i], data.draw(a_box()), *boxes[i:]]
        assert _la_passes(t, blocks_of(labels2, boxes2)) is before, (t.kinds, labels2)
        mine = [j for j, b in enumerate(labels) if b in allowed]
        if mine:
            j = data.draw(st.sampled_from(mine))
            labels3 = [*labels[:j], data.draw(st.sampled_from(allowed)), *labels[j + 1 :]]
            assert _la_passes(t, blocks_of(labels3, boxes)) is before, (t.kinds, labels3)


@given(a_test(), st.data(), st.randoms(use_true_random=False))
def test_order_boxes_and_text_do_not_change_the_verdict(test, data, rnd):
    """Shuffling blocks, replacing boxes, or replacing text keeps the `layout_absent` verdict."""
    t, _ = test
    labels = data.draw(st.lists(st.sampled_from(views.LABELS), max_size=6))
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    before = _la_passes(t, blocks_of(labels, boxes))
    order = list(range(len(labels)))
    rnd.shuffle(order)
    assert _la_passes(t, blocks_of([labels[i] for i in order], [boxes[i] for i in order])) is before
    new_boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    assert _la_passes(t, blocks_of(labels, new_boxes)) is before
    texts = data.draw(st.lists(st.text(max_size=20), min_size=len(labels), max_size=len(labels)))
    assert _la_passes(t, blocks_of(labels, boxes, texts)) is before


def test_on_each_loaded_layout_block_the_verdict_is_whether_its_label_is_forbidden():
    """On loaded `layout_kind` blocks, `layout_absent` fails iff the label is forbidden."""
    bad, n = [], 0
    for lt in pool_shard(LAYOUT):
        xs = lt.params.content.place
        box = (min(b[0] for b in xs), min(b[1] for b in xs), max(b[2] for b in xs), max(b[3] for b in xs))
        blocks = blocks_of([lt.params.kind], [box], [lt.params.content.text])
        others = tuple(k for k in KINDS if k != lt.params.kind)
        for kinds in {BLANK, (lt.params.kind,) if lt.params.kind != "text" else BLANK, others}:
            n += 1
            if _la_passes(layout_format.LayoutAbsent(kinds), blocks) is (lt.params.kind in kinds):
                bad.append((lt.id, lt.params.kind, kinds))
    assert n or sharded(), "no loaded layout_kind test"
    assert not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:5]}"


def _page_gold(tests: list[dict]):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "p.json"
        path.write_text(json.dumps({"tests": tests}))
        outputs = ("blocks",) if all(t["output_type"] == "blocks" for t in tests) else ("blocks", "html")
        page = data.Page("p", "p", "s", Path(d) / "p.png", path, outputs)
        ts = unit_tests.gold(page)
    return ts


_LA = {
    "id": "a",
    "test_type": "layout_absent",
    "output_type": "blocks",
    "derivation": "authored",
    "tags": [],
    "args": {"kinds": {"value": ["table"]}},
    "settings": {},
}
_NEAR = {
    "id": "b",
    "test_type": "page_near_empty",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {"max": {"value": 20}},
    "settings": {},
}


@given(st.sampled_from(["text", "page_furniture", "figure", "form"]), a_box(), a_box())
def test_a_layout_absent_test_stands_alone_on_its_page_and_fails_only_a_forbidden_block(label, box, tbox):
    """A page whose only test is `layout_absent` loads and fails only a forbidden block."""
    ts = _page_gold([_LA])
    assert [t.test_type for t in ts] == ["layout_absent"]
    t = ts[0].params
    assert _la_passes(t, blocks_of([label], [box]))
    assert not _la_passes(t, blocks_of([label, "table"], [box, tbox]))


@given(st.sampled_from(["", "<p>x</p>"]), st.integers(0, 500))
def test_an_output_with_no_blocks_passes_layout_absent_with_or_without_a_page_near_empty_test(html, limit):
    """An output with no blocks passes `layout_absent` with or without `page_near_empty`."""
    alone = _page_gold([_LA])
    paired = _page_gold([_LA, _NEAR | {"args": {"max": {"value": limit}}}])
    pred = {"blocks": [], "html": html}
    a = {v.id: v for v in score(pred, alone)}["a"]
    b = {v.id: v for v in score(pred, paired)}["a"]
    assert a.result == "pass" and b.result == "pass", (a, b)
