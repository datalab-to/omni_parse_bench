"""`heading_levels`: what a gold file may say, and the verdicts it gives, each rule in both directions
(docs/scoring/heading_levels.md)."""

import pytest
from support.witness import witness_check

from omni_parse_bench import page as _page
from omni_parse_bench import score
from omni_parse_bench.harness import markdown
from omni_parse_bench.scorers.unit_tests import headings, runners
from omni_parse_bench.scorers.unit_tests import tests as gold


def text(s):
    return {"text": s, "max_diffs": 0}


def gold_of(args, settings):
    settings = dict(settings)
    if "depths" in settings:
        args = {**args, "depths": {"value": settings.pop("depths")}}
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




def test_a_parent_above_its_child_passes_at_any_levels():
    for a, b in [(1, 2), (2, 3), (1, 6), (3, 5)]:
        with witness_check(locals()):
            assert verdict(f"<h{a}>Intro</h{a}><h{b}>Methods</h{b}>", ["Intro", "Methods"], [0, 1]) == (
                True,
                "",
            )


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


SITES = [
    "<del>Old chapter title</del>",
    "<s>Old chapter title</s>",
    "<strike>x</strike>",
    "<sup>1</sup>",
    "<sup>*</sup>",
    "<sup>12</sup>",
    "<del>Old</del><sup>1</sup>",
]


@pytest.mark.parametrize("site", SITES)
def test_an_optional_site_before_the_text_of_a_heading_or_item_is_no_text_before_it(site):
    """A heading or list item that opens with an optional site (a struck run, a footnote mark) opens with the
    text after it, as the site is optional wherever it stands (docs/scoring/laws.md, "Optional sites never
    break a match"): `heading_levels` and `list_markers` read the one rule that `present` does."""
    from metamorphic.sweep_types import _run

    for want in ("Intro", "Ann Lee and Sam"):
        h = f"<h1>{site} {want}</h1><h2>Methods</h2>"
        assert verdict(h, [want, "Methods"], [0, 1])[0], h
        assert not verdict(f"<h1>{site} {want}</h1><h1>Methods</h1>", [want, "Methods"], [0, 1])[0]
        assert not verdict(f"<h1>{site} Other</h1><h2>Methods</h2>", [want, "Methods"], [0, 1])[0]
        items = {"items": [{"text": want, "max_diffs": 0}, {"text": "second item", "max_diffs": 0}]}
        for page in (
            f"<ol><li>{site} {want}</li><li>second item</li></ol>",
            f"<p>1. {site} {want}</p><p>2. second item</p>",
        ):
            # (:1022: a raised run set off by a blank is a token of its own, no optional site: a list item
            # `1 Intro` or `1. * Intro` is not `Intro`; a heading's own leading marker run still opens it)
            own = site.startswith("<sup>") and (site != "<sup>*</sup>" or page.startswith("<p>"))
            assert _run("list_markers", items, page)[0] is not own, page






def test_a_line_break_inside_a_heading_is_no_end_of_it():
    """A heading is the run of its element before its first nested block: a `<br>` is a line break within it,
    and a typed marker after the break (`2.`) is no new line of the page's lines either."""
    assert [t for _, t in _page.heading_texts("<h1>Intro<br>2. More<p>Body</p></h1>")] == ["Intro 2. More"]
