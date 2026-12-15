"""`heading_levels`: what a gold file may say, and the verdicts it gives, each rule in both directions
(docs/scoring/heading_levels.md)."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.reading import markdown
from omni_parse_bench.scorers.unit_tests import headings, runners
from omni_parse_bench.scorers.unit_tests import tests as gold


def text(s):
    return {"text": s, "max_diffs": 0}


def gold_of(args, settings):
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "heading_levels",
                    "output_type": "html",
                    "derivation": "model_panel",
                    "tags": ["heading"],
                    "args": args,
                    "settings": settings,
                }
            ]
        },
    )


def verdict(html, texts, depths) -> tuple[bool, str]:
    r = score({"html": html}, gold_of({"headings": [text(t) for t in texts]}, {"depths": list(depths)}))[0]
    return r.result == "pass", r.why


def test_the_loader_takes_heading_levels():
    [t] = gold_of({"headings": [text("A b"), text("C d"), text("E f")]}, {"depths": [0, 1, 1]})
    assert t.params == headings.HeadingLevels(("A b", "C d", "E f"), (0, 1, 1))
    assert runners.VALID.get("heading_levels") is None and "heading_levels" in runners.TYPES
    assert (
        gold_of({"headings": [text("alpha"), text("...")]}, {"depths": [0, 1]})[0].test_type
        == "heading_levels"
    )


@pytest.mark.parametrize(
    "args, settings, why",
    [
        ({"headings": [text("alpha")]}, {"depths": [0]}, "two or more"),
        ({"headings": text("alpha")}, {"depths": [0, 1]}, "a list of args"),
        ({"headings": [text("alpha"), {"text": "beta", "max_diffs": 1}]}, {"depths": [0, 1]}, "max_diffs 0"),
        ({"headings": [text("alpha"), text("Alpha")]}, {"depths": [0, 1]}, "distinct"),
        ({"headings": [text("alpha"), text("....")]}, {"depths": [0, 1]}, "left after folding"),
        ({"headings": [text("alpha"), text("beta")]}, {}, "exactly"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0, 1], "x": 1}, "exactly"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0]}, "one whole number"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0, 2]}, "none left out"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [1, 2]}, "none left out"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0, -1]}, "one whole number"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0, True]}, "one whole number"),
        ({"headings": [text("alpha"), text("beta")]}, {"depths": [0, 1.0]}, "one whole number"),
        ({}, {"depths": []}, "needs args"),
        ({"headings": [text("alpha"), text("beta")], "content": text("x")}, {"depths": [0, 1]}, "no role"),
    ],
)
def test_the_loader_refuses_bad_heading_levels(args, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of(args, settings)


def test_a_parent_above_its_child_passes_at_any_levels():
    for a, b in [(1, 2), (2, 3), (1, 6), (3, 5)]:
        assert verdict(f"<h{a}>Intro</h{a}><h{b}>Methods</h{b}>", ["Intro", "Methods"], [0, 1]) == (True, "")


@pytest.mark.parametrize("a, b", [(2, 1), (2, 2), (3, 3), (6, 1)])
def test_a_child_above_or_level_with_its_parent_fails(a, b):
    ok, why = verdict(f"<h{a}>Intro</h{a}><h{b}>Methods</h{b}>", ["Intro", "Methods"], [0, 1])
    assert not ok and why.startswith("[heading] ")


def test_siblings_share_a_level():
    assert verdict("<h2>A a</h2><h2>B b</h2>", ["A a", "B b"], [0, 0])[0]
    assert not verdict("<h2>A a</h2><h3>B b</h3>", ["A a", "B b"], [0, 0])[0]
    assert not verdict("<h3>A a</h3><h2>B b</h2>", ["A a", "B b"], [0, 0])[0]


def test_three_levels_and_a_sibling():
    t = ["Doc", "Part", "Sect", "Part two"]
    d = [0, 1, 2, 1]
    assert verdict("<h1>Doc</h1><h2>Part</h2><h3>Sect</h3><h2>Part two</h2>", t, d)[0]
    assert verdict("<h2>Doc</h2><h4>Part</h4><h6>Sect</h6><h4>Part two</h4>", t, d)[0]
    assert not verdict("<h1>Doc</h1><h2>Part</h2><h3>Sect</h3><h3>Part two</h3>", t, d)[0]
    assert not verdict("<h1>Doc</h1><h2>Part</h2><h2>Sect</h2><h2>Part two</h2>", t, d)[0]


def test_text_that_is_no_heading_fails_with_its_reason():
    assert verdict("<h1>Intro</h1><p>Methods</p>", ["Intro", "Methods"], [0, 1]) == (
        False,
        "[heading] 'Methods' is written but not as a heading",
    )
    assert verdict("<h1>Intro</h1><h2>Results</h2>", ["Intro", "Methods"], [0, 1]) == (
        False,
        "[heading] 'Methods' is not a heading of the page",
    )
    assert not verdict("<h1>Intro</h1><p><b>Methods</b></p>", ["Intro", "Methods"], [0, 1])[0]
    assert not verdict("", ["Intro", "Methods"], [0, 1])[0]


def test_a_hidden_heading_is_not_read():
    assert not verdict("<h1>Intro</h1><h2 hidden>Methods</h2>", ["Intro", "Methods"], [0, 1])[0]
    assert not verdict("<h1>Intro</h1><h2 style='display:none'>Methods</h2>", ["Intro", "Methods"], [0, 1])[0]


def test_a_heading_is_read_by_its_text():
    assert verdict("<h1>1. INTRO</h1><h2>Methods and more</h2>", ["Intro", "Methods"], [0, 1])[0]
    assert verdict("<h1><span>In</span>tro</h1><h2>Meth<b>ods</b></h2>", ["Intro", "Methods"], [0, 1])[0]
    assert not verdict("<h1>The Intro</h1><h2>Methods</h2>", ["Intro", "Methods"], [0, 1])[0]
    assert not verdict("<h1>Intr</h1><h2>Methods</h2>", ["Intro", "Methods"], [0, 1])[0]


def test_headings_in_any_order_are_read_by_level_only():
    assert verdict("<h2>Methods</h2><h1>Intro</h1>", ["Intro", "Methods"], [0, 1])[0]


def test_a_copy_of_a_heading_may_decide_and_two_texts_never_share_one_heading():
    assert verdict("<h2>Intro</h2><h2>Methods</h2><h1>Intro</h1>", ["Intro", "Methods"], [0, 1])[0]
    assert not verdict("<h1>Intro and aims</h1>", ["Intro", "Intro and"], [0, 1])[0]


@pytest.mark.parametrize(
    "md, passes",
    [
        ("# Intro\n\n## Methods", True),
        ("## Intro\n\n### Methods", True),
        ("Intro\n===\n\nMethods\n---", True),
        ("# Intro\n\n# Methods", False),
        ("## Intro\n\n# Methods", False),
        ("# Intro\n\n**Methods**", False),
    ],
)
def test_markdown_is_read_as_its_html(md, passes):
    assert verdict(markdown.to_html(md), ["Intro", "Methods"], [0, 1])[0] is passes


def test_a_failed_page_fails_the_test():
    r = score({}, gold_of({"headings": [text("A a"), text("B b")]}, {"depths": [0, 1]}))[0]
    assert r.result == "fail"
