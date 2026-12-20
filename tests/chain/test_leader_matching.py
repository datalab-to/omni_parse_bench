"""Interior leader runs (A2, D3, D9; chain.md "Underscores and leaders", `leader_after_period`)."""

import pytest
from metamorphic.gate1 import para

from omni_parse_bench import chain

GOLD = "Excellent Line Regulation Typ. 0.02%/V"


def _found(gold, page, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), "Words", k)


@pytest.mark.parametrize(
    "run",
    ["..... ", " ..... ", " .....", " . . . . ", " …. ", " … ... ", ".....", "...."],
)
def test_a_leader_run_between_two_words_is_the_gold_blank(run):
    assert _found(GOLD, f"<p>Excellent Line Regulation{run}Typ. 0.02%/V</p>")
    assert _found("a b", f"<p>a{run}b</p>")
    assert _found(f"a{run}b", "<p>a b</p>")


@pytest.mark.parametrize("run", [" . ", " .. ", ".", "..", " . . ", "... ", " ... ", "… ", " … ", " . . . "])
def test_one_or_two_dots_are_not_the_blank(run):
    assert not _found(GOLD, f"<p>Excellent Line Regulation{run}Typ. 0.02%/V</p>")


@pytest.mark.parametrize("page", ["<p>a.....b</p>", "<p>a ..... b</p>", "<p>a … b</p>"])
def test_a_gold_without_a_blank_or_with_another_character_fails(page):
    assert not _found("ab", page)
    assert not _found("a-b", page)
    assert not _found("a/b", page)
    assert not _found("a b", page.replace("b<", "c<"))


def test_the_same_run_in_a_table_cell_and_a_locator():
    cell = "<table><tr><td>Line ..... Regulation</td><td>5</td></tr></table>"
    assert _found("Line Regulation", cell)
    assert not _found("LineRegulation", cell)


def test_a_full_stop_before_the_run_stays():
    assert _found("End. Next", "<p>End. ..... Next</p>")
    assert not _found("End Next", "<p>End. ..... Next</p>")


def test_a_run_before_a_number_keeps_its_own_law():
    assert not _found("Revenue 5", "<p>Revenue ...5</p>")
    assert _found("Revenue 5", "<p>Revenue ....5</p>")


def test_a_gold_that_writes_the_run_meets_the_same_run():
    assert _found("a ..... b", "<p>a ..... b</p>")


@pytest.mark.parametrize("run", ["。。。。", "。。。。。", "｡｡｡｡"])
def test_a_run_of_four_or_more_ideographic_full_stops_between_two_words_is_a_leader(run):
    """The `Text` point is retired into `Cased`: a leader run of 4+ is one optional cell at Cased (and
    Words)."""
    for point in (chain.CASED, chain.WORDS):
        assert chain.match(
            chain.tokens_of_gold("a b"), chain.tokens_of_output(para(f"a {run} b")), point, 0
        ), point
