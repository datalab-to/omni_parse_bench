"""One to three of `† ‡ * § ¶` glued to the end of a word or number is a footnote Mark, free from Cased on
like a raised one. Between operands, alone or opening a list item the symbol is text;
at Text it is kept."""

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


@pytest.mark.parametrize("text", ["248.0*", "x*", "Total†", "Total†††", "Rev 5§ now"])
def test_a_region_holding_a_glued_symbol_equals_itself(text):
    """With footnote marks compared (a verbatim region), the symbol printed on the line reads glued, as the
    gold writes it; a raised one keeps its own blank."""
    from omni_parse_bench.scorers.unit_tests import verbatim

    def region(content, written):
        html = f"<p>Zqstart:</p><p>{written}</p><p>Zqend:</p>"
        return verbatim.verbatim(verbatim.Verbatim("Zqstart:", "Zqend:", content, 0), views.html(html))[0]

    assert region(text, text)
    assert not region(text.replace("*", "").replace("†", "").replace("§", "").strip(), text)


def test_a_raised_symbol_in_a_region_keeps_its_blank():
    from omni_parse_bench.scorers.unit_tests import verbatim

    html = "<p>Zqstart:</p><p>x<sup>*</sup></p><p>Zqend:</p>"
    assert verbatim.verbatim(verbatim.Verbatim("Zqstart:", "Zqend:", "x *", 0), views.html(html))[0]
    # the region reads at present's level (Cased): a raised symbol glued after a word is the same mark
    assert verbatim.verbatim(verbatim.Verbatim("Zqstart:", "Zqend:", "x*", 0), views.html(html))[0]
