"""Negative-test empty-output gate, gold `"blank": true`, and `page_near_empty`
(docs/scoring/page_near_empty.md, docs/scoring/README.md "Empty output")."""

import json

import pytest
from support import schema_form

from omni_parse_bench import data, score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import empty_page
from omni_parse_bench.scorers.unit_tests import tests as gold

H = "Johnathan Quincy Smithers"
PAGE = "The committee met on Monday to review the budget and the plans for the new library downtown."


def t(test_type, args, settings=None, output="html", i="a"):
    return {
        "id": i,
        "test_type": test_type,
        "output_type": output,
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(test_type, args, settings),
    }


NEGATIVE = {
    "absent": (t("absent", {"content": {"text": H, "max_diffs": 0}}), "html"),
    "no_excess_repeats": (
        t("no_excess_repeats", {"content": {"text": PAGE}}, {"min_run": 16}),
        "html",
    ),
    "layout_absent": (t("layout_absent", {"kinds": {"value": ["table"]}}, output="blocks"), "blocks"),
}
BLANK = t("page_near_empty", {"max": {"value": 20}}, i="blank")
EMPTY = {"html": "", "blocks": []}
WRITTEN = {"html": f"<p>{PAGE}</p>", "blocks": [{"label": "text", "bbox": [0, 0, 1, 1], "text": PAGE}]}


def verdict(name, pred, blank=False):
    test, _ = NEGATIVE[name]
    g = gold.parse("p", {"tests": [test] + ([BLANK] if blank else [])})
    return {r.id: r for r in score(pred, g)}["a"]


@pytest.mark.parametrize("name", NEGATIVE)
def test_an_empty_output_passes_on_a_normal_page(name):
    assert verdict(name, EMPTY).result == "pass"


@pytest.mark.parametrize("name", ["absent", "no_excess_repeats"])
@pytest.mark.parametrize(
    "html",
    [
        " ",
        "<p> </p><br>",
        "<img src='scan.png' alt='a long description of a scan'>",
        f"<img alt='{H}'>",
        "<p>&nbsp;&nbsp;</p>",
        "<br>",
    ],
)
def test_an_output_with_nothing_to_read_is_empty(name, html):
    assert verdict(name, {"html": html}).result == "pass"


def test_a_page_of_only_invisible_characters_is_empty():
    from omni_parse_bench.reading import classes

    invisibles = (
        classes.SPLITTING_INVISIBLES
        + classes.MATH_INVISIBLES
        + classes.NON_ASCII_GROUP_SPACES
        + classes.NULL_CHAR
    )
    for ch in invisibles:
        for name in ("absent", "no_excess_repeats"):
            assert verdict(name, {"html": f"<p>{ch}</p>"}).result == "pass", repr(ch)
    assert verdict("absent", {"html": "<p>&#0;</p>"}).result == "pass"


@pytest.mark.parametrize("name", NEGATIVE)
def test_an_empty_output_passes_on_a_blank_page(name):
    assert verdict(name, EMPTY, blank=True).result == "pass"


@pytest.mark.parametrize("name", NEGATIVE)
def test_an_output_that_avoids_the_banned_reading_still_passes(name):
    assert verdict(name, WRITTEN).result == "pass"


def test_the_banned_reading_still_fails_where_it_is_written():
    r = verdict("absent", {"html": f"<p>{H}</p>"})
    assert r.result == "fail" and "found" in r.why


def test_a_missing_output_is_not_a_blank_page():
    assert verdict("absent", {}, blank=False).why == "no html output"


def test_a_blank_page_does_not_excuse_a_written_banned_reading():
    assert verdict("absent", {"html": f"<p>{H}</p>"}, blank=True).result == "fail"


def test_a_page_with_layout_absent_loads_with_or_without_a_page_near_empty_test(tmp_path):
    def page(name, tests, outputs):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({"tests": tests}))
        return data.Page(name, name, "s", tmp_path / f"{name}.png", path, outputs)

    absent = NEGATIVE["layout_absent"][0]
    assert scorer.gold(page("a", [absent], ("blocks",)))
    assert scorer.gold(page("b", [absent, BLANK], ("blocks", "html")))


ABSENT_FIG = t("layout_absent", {"kinds": {"value": ["figure"]}}, output="blocks")


def test_blank_is_true_or_left_out():
    assert [x.blank for x in gold.parse("p", {"tests": [ABSENT_FIG], "blank": True})] == [True]
    assert [x.blank for x in gold.parse("p", {"tests": [ABSENT_FIG]})] == [False]
    for bad in (False, "yes", 1, None):
        with pytest.raises(ValueError, match="'blank' is true or left out"):
            gold.parse("p", {"tests": [ABSENT_FIG], "blank": bad})
    with pytest.raises(ValueError, match="unknown keys"):
        gold.parse("p", {"tests": [ABSENT_FIG], "empty": True})


def test_a_blank_marker_reads_missing_blocks_as_none_and_a_failed_page_still_fails():
    page = gold.parse("p", {"tests": [ABSENT_FIG], "blank": True})
    assert [(v.result, v.why) for v in score({"html": "<p>x</p>"}, page)] == [("pass", "")]
    assert [(v.result, v.why) for v in score({}, page)] == [("fail", "no blocks output")]
    assert [
        (v.result, v.why) for v in score({"html": "<p>x</p>"}, gold.parse("p", {"tests": [ABSENT_FIG]}))
    ] == [("fail", "no blocks output")]
    # multi-kind layout_absent + fox sentence no_excess_repeats on empty/missing blocks
    fox = t(
        "no_excess_repeats",
        {"content": {"text": "The quick brown fox jumps over the lazy dog.", "max_diffs": 0}, "min_run": 16},
    )
    assert score({"html": ""}, gold.parse("p", {"tests": [fox]}))[0].result == "pass"
    la = t("layout_absent", {}, {"kinds": ["heading", "table"]}, output="blocks")
    assert score({"blocks": []}, gold.parse("p", {"tests": [la]}))[0].result == "pass"
    assert score({"html": "<p></p>"}, gold.parse("p", {"blank": True, "tests": [la]}))[0].result == "pass"
    assert score({"html": "<p></p>"}, gold.parse("p", {"tests": [la]}))[0].result == "fail"


@pytest.mark.parametrize(
    "source, count",
    [
        ("", 0),
        ("<p> \t\n&nbsp;\u2003</p>", 0),
        ('<img alt="a blank, ruled sheet of paper">', 0),
        ("<p>A caption</p>", 8),
        ("<p>A</p><p>B</p>", 2),
        ('<img alt="description"><p>Invented!</p>', 8),
        ("<p>é 中!</p>", 2),
    ],
)
def test_page_near_empty_counts_content_cells_outside_alt_text(source, count):
    v = views.html(source)
    assert empty_page.page_near_empty(empty_page.PageNearEmpty(count), v) == (True, "")
    if count:
        assert empty_page.page_near_empty(empty_page.PageNearEmpty(count - 1), v) == (
            False,
            f"{count} content cells (limit {count - 1})",
        )


@pytest.mark.parametrize(
    "blank",
    ["\u200b", "\ufeff", "\u00ad", "<math></math>", "<ol><li></li></ol>", "<input type=hidden value=v>"],
)
def test_page_near_empty_does_not_count_what_shows_nothing(blank):
    assert empty_page.page_near_empty(empty_page.PageNearEmpty(0), views.html(f"<p>{blank}</p>")) == (
        True,
        "",
    )


def test_page_near_empty_counts_a_list_items_number():
    assert not empty_page.page_near_empty(empty_page.PageNearEmpty(0), views.html("<ol><li>x</li></ol>"))[0]
