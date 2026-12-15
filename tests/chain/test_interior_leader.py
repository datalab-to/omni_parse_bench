"""A leader run between two words (four or more dots, `…` counting three, with or without blanks) is the
blank the gold writes there, for every claim alike, on the gold's side as on the page's. One to
three dots (three
dots and a lone `…` are an ellipsis), a gold with no blank and a gold with another character are
not met by it."""

import pytest

from omni_parse_bench import chain

GOLD = "Excellent Line Regulation Typ. 0.02%/V"


def found(gold, page, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), "Words", k)


@pytest.mark.parametrize(
    "run",
    ["..... ", " ..... ", " .....", " . . . . ", " …. ", " … ... ", ".....", "...."],
)
def test_a_leader_run_between_two_words_is_the_gold_blank(run):
    assert found(GOLD, f"<p>Excellent Line Regulation{run}Typ. 0.02%/V</p>")
    assert found("a b", f"<p>a{run}b</p>")
    assert found(f"a{run}b", "<p>a b</p>")  # the same on the gold's side


@pytest.mark.parametrize("run", [" . ", " .. ", ".", "..", " . . ", "... ", " ... ", "… ", " … ", " . . . "])
def test_one_or_two_dots_are_not_the_blank(run):
    assert not found(GOLD, f"<p>Excellent Line Regulation{run}Typ. 0.02%/V</p>")


@pytest.mark.parametrize("page", ["<p>a.....b</p>", "<p>a ..... b</p>", "<p>a … b</p>"])
def test_a_gold_without_a_blank_or_with_another_character_fails(page):
    assert not found("ab", page)
    assert not found("a-b", page)
    assert not found("a/b", page)
    assert not found("a b", page.replace("b<", "c<"))


def test_the_same_run_in_a_table_cell_and_a_locator():
    cell = "<table><tr><td>Line ..... Regulation</td><td>5</td></tr></table>"
    assert found("Line Regulation", cell)
    assert not found("LineRegulation", cell)


def test_a_full_stop_before_the_run_stays():
    assert found("End. Next", "<p>End. ..... Next</p>")
    assert not found("End Next", "<p>End. ..... Next</p>")


def test_a_run_before_a_number_keeps_its_own_law():
    assert not found("Revenue 5", "<p>Revenue ...5</p>")
    assert found("Revenue 5", "<p>Revenue ....5</p>")


def test_a_gold_that_writes_the_run_meets_the_same_run():
    assert found("a ..... b", "<p>a ..... b</p>")
