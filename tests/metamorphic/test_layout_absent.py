"""Relations of `layout_absent` tests (M174 to M177): a block of a forbidden kind added anywhere
fails the test;
a block of an allowed kind added, or a block relabeled within the allowed kinds, keeps the verdict; order,
boxes and text never change it; and on the loaded layout tests' own blocks the verdict is exactly whether the
block's label is forbidden."""

from omni_parse_bench.scorers.unit_tests import layout_format

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, LAYOUT, relation
from omni_parse_bench import score
from omni_parse_bench.reading import views
from support.shard import pool_shard, sharded

KINDS = [k for k in views.LABELS if k != "text"]  # what a test may forbid
BLANK = ("heading", "table", "caption", "equation", "footnote", "list", "code")

COORD = st.floats(0, 1, allow_nan=False)


@st.composite
def a_box(draw):
    x0, x1 = sorted((draw(COORD), draw(COORD)))
    y0, y1 = sorted((draw(COORD), draw(COORD)))
    return (x0, y0, x1, y1)


@st.composite
def a_test(draw):
    """A kinds set (the blank-page set, or any non-empty set of labels other than text) and the labels it
    allows."""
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


def passes(t, blocks) -> bool:
    return layout_format.layout_absent(t, blocks)[0]


@relation(
    HOLDS,
    domain="random kinds sets (the blank-page set, or any set of labels but text) x 0 to 6 blocks "
    "of allowed labels x a forbidden block of any label in the set, any box, at any place in "
    "the list",
)
@given(a_test(), st.data())
def test_a_forbidden_block_added_anywhere_fails(test, data):
    """A block list of allowed labels passes; the same list with one block of a forbidden label added, at any
    position, with any box (a whole page or a sliver) and any text, fails. [M174]
    Why it matters for a score: an invented heading, table or equation on a blank page is caught wherever and
    however small the system draws it."""
    t, allowed = test
    labels = data.draw(st.lists(st.sampled_from(allowed), max_size=6)) if allowed else []
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    assert passes(t, blocks_of(labels, boxes))
    i = data.draw(st.integers(0, len(labels)))
    bad = data.draw(st.sampled_from(t.kinds))
    labels2, boxes2 = [*labels[:i], bad, *labels[i:]], [*boxes[:i], data.draw(a_box()), *boxes[i:]]
    assert not passes(t, blocks_of(labels2, boxes2)), (t.kinds, labels2)


@relation(
    HOLDS,
    domain="random kinds sets x 0 to 6 blocks of any label x an allowed block added at any place, "
    "or an allowed block relabeled to another allowed label",
)
@given(a_test(), st.data())
def test_an_allowed_block_added_or_relabeled_within_the_allowed_kinds_keeps_the_verdict(test, data):
    """For any block list, passing or failing, adding a block whose label the test allows, at any position, or
    relabeling a block from one allowed label to another, keeps the verdict. [M175]
    Why it matters for a score: what the test allows (text, a folio as page furniture, a stain as a figure)
    never costs, and how a system splits or names it among the allowed kinds is free."""
    t, allowed = test
    labels = data.draw(st.lists(st.sampled_from(views.LABELS), max_size=6))
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    before = passes(t, blocks_of(labels, boxes))
    if allowed:
        i = data.draw(st.integers(0, len(labels)))
        labels2 = [*labels[:i], data.draw(st.sampled_from(allowed)), *labels[i:]]
        boxes2 = [*boxes[:i], data.draw(a_box()), *boxes[i:]]
        assert passes(t, blocks_of(labels2, boxes2)) is before, (t.kinds, labels2)
        mine = [j for j, b in enumerate(labels) if b in allowed]
        if mine:
            j = data.draw(st.sampled_from(mine))
            labels3 = [*labels[:j], data.draw(st.sampled_from(allowed)), *labels[j + 1 :]]
            assert passes(t, blocks_of(labels3, boxes)) is before, (t.kinds, labels3)


@relation(
    HOLDS,
    domain="random kinds sets x 0 to 6 blocks of any label x their order shuffled, every box "
    "replaced, every text replaced",
)
@given(a_test(), st.data(), st.randoms(use_true_random=False))
def test_order_boxes_and_text_do_not_change_the_verdict(test, data, rnd):
    """Shuffling the blocks, replacing every box, or replacing every block's text keeps the verdict. [M176]
    Why it matters for a score: the test reads labels only, so a system's reading order, geometry and
    transcription never move it."""
    t, _ = test
    labels = data.draw(st.lists(st.sampled_from(views.LABELS), max_size=6))
    boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    before = passes(t, blocks_of(labels, boxes))
    order = list(range(len(labels)))
    rnd.shuffle(order)
    assert passes(t, blocks_of([labels[i] for i in order], [boxes[i] for i in order])) is before
    new_boxes = data.draw(st.lists(a_box(), min_size=len(labels), max_size=len(labels)))
    assert passes(t, blocks_of(labels, new_boxes)) is before
    texts = data.draw(st.lists(st.text(max_size=20), min_size=len(labels), max_size=len(labels)))
    assert passes(t, blocks_of(labels, boxes, texts)) is before


@relation(
    HOLDS,
    domain="every loaded layout_kind test's own block (its label, its place's box, its text) x 3 "
    "kinds sets (the blank-page set, its own label, every label but its own and text)",
    pool="layout",
)
def test_on_each_loaded_layout_block_the_verdict_is_whether_its_label_is_forbidden():
    """Each loaded layout_kind test's answer, one block with the test's label over its place, passes a
    layout_absent test exactly when that label is not forbidden: under the blank-page set, under a set of its
    own label alone, and under a set of every other label but text. [M177]
    Why it matters for a score: on the dataset's own labels and places, the verdict is the label check and
    nothing else."""
    bad, n = [], 0
    for lt in pool_shard(LAYOUT):
        xs = lt.params.content.place
        box = (min(b[0] for b in xs), min(b[1] for b in xs), max(b[2] for b in xs), max(b[3] for b in xs))
        blocks = blocks_of([lt.params.kind], [box], [lt.params.content.text])
        others = tuple(k for k in KINDS if k != lt.params.kind)
        for kinds in {BLANK, (lt.params.kind,) if lt.params.kind != "text" else BLANK, others}:
            n += 1
            if passes(layout_format.LayoutAbsent(kinds), blocks) is (lt.params.kind in kinds):
                bad.append((lt.id, lt.params.kind, kinds))
    assert n or sharded(), "no loaded layout_kind test"
    assert not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:5]}"


def _page_gold(tests: list[dict]):
    """The tests of a page loaded the way a dataset loads it (`unit_tests.gold`, from a gold file)."""
    import json
    import tempfile
    from pathlib import Path

    from omni_parse_bench import data
    from omni_parse_bench.scorers.unit_tests import unit_tests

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
    "args": {},
    "settings": {"kinds": ["table"]},
}
_NEAR = {
    "id": "b",
    "test_type": "page_near_empty",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {},
    "settings": {"max_chars": 20},
}


@relation(
    HOLDS,
    domain="a page of one layout_absent test of kinds [table] with no page_near_empty test x an output "
    "of one text block, with and without a table block added",
)
@given(st.sampled_from(["text", "page_furniture", "figure", "form"]), a_box(), a_box())
def test_a_layout_absent_test_stands_alone_on_its_page_and_fails_only_a_forbidden_block(label, box, tbox):
    """A page whose only test is `layout_absent` (kinds `[table]`, no `page_near_empty`) loads; an
    output with a
    table block fails it, and the same output without that block passes. [M273]
    Why it matters for a score: a text page can state 'no table block' without being a blank page."""
    ts = _page_gold([_LA])
    assert [t.test_type for t in ts] == ["layout_absent"]
    t = ts[0].params
    assert passes(t, blocks_of([label], [box]))
    assert not passes(t, blocks_of([label, "table"], [box, tbox]))


@relation(
    HOLDS,
    domain="an output with no blocks (html empty or not) x a page with a layout_absent test alone, or "
    "with a page_near_empty test of any limit 0 to 500 added",
)
@given(st.sampled_from(["", "<p>x</p>"]), st.integers(0, 500))
def test_an_output_with_no_blocks_passes_layout_absent_with_or_without_a_page_near_empty_test(html, limit):
    """An output with no blocks passes a `layout_absent` test: silence is the right answer to a test
    that no block
    carries a label, on a page of that test alone and on a page that also holds a `page_near_empty`
    test of any
    limit (a negative test passes silence; it used to fail an empty output unless the page was blank). [M274]
    Why it matters for a score: a model that draws no block cannot have drawn the forbidden one, and the other
    tests of the page do not change that."""
    alone = _page_gold([_LA])
    paired = _page_gold([_LA, _NEAR | {"settings": {"max_chars": limit}}])
    pred = {"blocks": [], "html": html}
    a = {v.id: v for v in score(pred, alone)}["a"]
    b = {v.id: v for v in score(pred, paired)}["a"]
    assert a.result == "pass" and b.result == "pass", (a, b)
