"""`layout_absent` and `layout_kind` runner laws (docs/scoring/layout_absent.md, layout_kind.md)."""

import pytest
from support.witness import witness_check

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import layout as layout_format
from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests import tests as gold

BLANK = ["heading", "table", "caption", "equation", "footnote", "list", "code"]
ALLOWED = [k for k in views.LABELS if k not in BLANK]


def gold_of(settings, args=None) -> tuple[gold.Test, ...]:
    a = dict(args or {})
    st = dict(settings)
    if "kinds" in st:
        a["kinds"] = {"value": st.pop("kinds")}
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "layout_absent",
                    "output_type": "blocks",
                    "derivation": "model_panel",
                    "tags": [],
                    "args": a,
                    "settings": st,
                }
            ]
        },
    )


def block(label, box=(0.2, 0.4, 0.8, 0.5), text=""):
    return {"label": label, "bbox": list(box), "text": text}


def verdict(blocks, kinds=BLANK) -> tuple[bool, str]:
    r = score({"blocks": blocks}, gold_of({"kinds": list(kinds)}))[0]
    return r.result == "pass", r.why


def test_the_loader_takes_the_kinds():
    [t] = gold_of({"kinds": BLANK})
    assert t.params == layout_format.LayoutAbsent(tuple(BLANK))
    assert set(ALLOWED) == {"text", "page_furniture", "figure", "form"}


@pytest.mark.parametrize(
    "settings, args, why",
    [
        ({"kinds": ["heading"]}, {"content": {"text": "x", "max_diffs": 0}}, "has no role"),
        ({}, None, "needs args"),
        ({"kinds": ["heading"], "kind": "table"}, None, "no settings"),
        ({"kinds": []}, None, "non-empty list"),
        ({"kinds": "heading"}, None, "non-empty list"),
        ({"kinds": ["heading", 3]}, None, "non-empty list"),
        ({"kinds": ["headline"]}, None, "not block labels"),
        ({"kinds": ["heading", "heading"]}, None, "repeat"),
        ({"kinds": ["heading", "text"]}, None, "cannot forbid text"),
    ],
)
def test_the_loader_refuses(settings, args, why):
    with pytest.raises(ValueError, match=why):
        gold_of(settings, args)


@pytest.mark.parametrize(
    "blocks",
    [
        [block("text", text="7")],
        [block("page_furniture", (0.4, 0.02, 0.6, 0.05), "- 7 -")],
        [block("figure", (0, 0, 1, 1))],
        [block(k) for k in ALLOWED] * 3,
    ],
)
def test_allowed_blocks_pass(blocks):
    assert verdict(blocks) == (True, "")


def test_no_blocks_passes_a_normal_page():
    assert verdict([])[0]


@pytest.mark.parametrize("kind", BLANK)
def test_each_forbidden_kind_fails_alone_and_among_allowed_ones(kind):
    assert not verdict([block(kind)])[0]
    assert not verdict([block("text"), block("figure"), block(kind, (0.5, 0.5, 0.51, 0.51))])[0]


def test_only_the_listed_kinds_are_forbidden():
    assert verdict([block("heading")], kinds=["table"])[0]
    assert not verdict([block("table")], kinds=["table"])[0]


def test_labels_are_compared_as_written():
    assert not verdict([block("list")], kinds=["list"])[0]
    assert verdict([block("text")], kinds=["list", "form"])[0]


def test_the_why_names_the_first_forbidden_block_and_counts_the_rest():
    blocks = [
        block("text", text="7"),
        block("equation", (0.1, 0.2, 0.3, 0.4), "x = 1"),
        block("heading"),
        block("code"),
    ]
    assert verdict(blocks) == (False, "an equation block at [0.10, 0.20, 0.30, 0.40]: 'x = 1' (and 2 more)")
    assert verdict([block("heading", text="SAMPLE HEADING")]) == (
        False,
        "a heading block at [0.20, 0.40, 0.80, 0.50]: 'SAMPLE HEADING'",
    )


def test_text_and_boxes_of_allowed_blocks_are_not_read():
    assert verdict([block("text", (0, 0, 1, 1), "SAMPLE TITLE " * 50)])[0]


def test_without_a_blocks_output_the_test_fails_as_every_layout_test_does():
    r = score({"html": "<p></p>"}, gold_of({"kinds": BLANK}))[0]
    assert (r.result, r.why) == ("fail", "no blocks output")


def test_a_page_with_a_layout_absent_test_is_asked_for_blocks():
    ts = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "layout_absent",
                    "output_type": "blocks",
                    "derivation": "model_panel",
                    "tags": [],
                    "args": {"kinds": {"value": BLANK}},
                    "settings": {},
                },
                {
                    "id": "b",
                    "test_type": "page_near_empty",
                    "output_type": "html",
                    "derivation": "model_panel",
                    "tags": [],
                    "args": {"max": {"value": 20}},
                    "settings": {},
                },
            ]
        },
    )
    assert {t.output_type for t in ts} == {"blocks", "html"}


def test_a_block_covering_half_a_place_holds_it_at_any_scale():
    place = (0.623881554931733, 0.0, 0.9572148882650664, 0.5)
    half = (0.623881554931733, 0.0, 0.7905482215983997, 0.5)
    for scale in (1.0, 0.375):
        t = layout_format.LayoutKind(schema.Text("x", 0, (tuple(x * scale for x in place),)), "text")
        with witness_check(locals()):
            assert layout_format.layout_kind(
                t, (views.Block("text", tuple(x * scale for x in half), ""),)
            )[0], scale


def test_layout_kind_reads_the_smallest_block_holding_the_place():
    place = ((0.1, 0.1, 0.4, 0.15),)
    page = views.Block("table", (0.0, 0.0, 1.0, 1.0), "")
    line = views.Block("heading", (0.09, 0.09, 0.5, 0.16), "Results")
    t = layout_format.LayoutKind(schema.Text("Results", 0, place), "heading")
    assert layout_format.layout_kind(t, (page, line))[0]
    assert not layout_format.layout_kind(t, (page,))[0]
    assert not layout_format.layout_kind(t, (views.Block("heading", (0.5, 0.5, 0.9, 0.9), ""),))[0]


def test_of_two_blocks_of_equal_area_both_hold_the_place_in_either_order():
    place = ((0.2, 0.8, 0.3, 0.9),)
    heading, text = (
        views.Block("heading", (0.2, 0.8, 0.4, 0.9), ""),
        views.Block("text", (0.2, 0.8, 0.3, 1.0), ""),
    )
    assert set(layout_format.holders(place, (heading, text))) == {heading, text}
    assert set(layout_format.holders(place, (text, heading))) == {heading, text}


def test_the_area_tie_does_not_depend_on_the_scale_of_the_boxes():
    for k in (1, 0.05, 0.001):
        place = ((0, 0, 0.1 * k, 0.1 * k),)
        heading = views.Block("heading", (0, 0, 0.1000001 * k, 0.1 * k), "")
        text = views.Block("text", (0, 0, 0.1 * k, 0.1 * k), "")
        with witness_check(locals()):
            assert layout_format.holders(place, (heading, text)) == [text], k


def test_a_list_item_or_form_field_block_is_text_and_nothing_else_is():
    place = ((0.1, 0.1, 0.4, 0.15),)
    text, heading = (
        layout_format.LayoutKind(schema.Text("1. Mix well", 0, place), k) for k in ("text", "heading")
    )
    for label in ("text", "list", "form", "table", "heading"):
        blk = (views.Block(label, (0.09, 0.09, 0.5, 0.16), ""),)
        with witness_check(locals()):
            assert layout_format.layout_kind(text, blk)[0] == (label in ("text", "list", "form")), label
