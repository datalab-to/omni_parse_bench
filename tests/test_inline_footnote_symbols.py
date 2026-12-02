"""One to three of `† ‡ * § ¶` glued to the end of a word or number is a footnote Mark, free from Cased on
like a raised one (Hunter 2026-12-02). Between operands, alone or opening a list item the symbol is text;
at Text it is kept."""
from __future__ import annotations

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, page: str, k: int = 0) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("mark", ["†", "‡", "*", "§", "¶", "††", "†‡*", "***"])
def test_a_glued_symbol_is_free(mark):
    assert found("Total revenue", f"Total{mark} revenue")


@pytest.mark.parametrize("mark", ["†", "*", "‡"])
def test_after_a_number_and_at_the_end(mark):
    assert found("Rev 5 now", f"Rev 5{mark} now")
    assert found("Total", f"Total{mark}")


def test_four_symbols_are_text():
    assert not found("Total revenue", "Total**** revenue")


def test_between_operands_alone_or_opening_an_item_the_symbol_is_text():
    assert not found("5 3", "5*3")
    assert found("5*3", "5*3")
    assert not found("Total revenue", "Total * revenue")
    assert not found("Total revenue", "Total †revenue")
    assert not found("a b", "a * b")


def test_the_page_symbol_is_free_not_the_gold_one_kept_missing():
    assert found("Total† revenue", "Total† revenue")
    assert not found("Total† revenue", "Totalx revenue")


def test_other_text_after_the_symbol_still_counts():
    assert not found("Total revenue", "Total† income")
