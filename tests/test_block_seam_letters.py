# ruff: noqa: E501
"""A block break between two letters or digits is a blank the page inserted, so it costs 1 at Cased and Words, as
a table-cell seam does (15:00, spec_decisions_v15.md:586-587: "A block seam is a blank, not a Wrap ... costs like the
cell seam"; SP, :384, an inserted blank between letters is charged). 1117 ruled 14:34 that this is later than W2
(:269, a Break is free to insert) for a BLOCK break; a LINE break (`<br>`) stays free (W2; chain.md `break_free`)."""
import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims
def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(text_claims.Present(text_claims.Text(gold, k)), views.html(page))[0]


SEAMS = [("Cardiac", "<p>Card</p><p>iac</p>"), ("Total40", "<p>Total</p><p>40</p>"),
         ("Cardiac", "<div>Card</div><div>iac</div>"), ("Cardiac", "<ul><li>Card</li><li>iac</li></ul>"),
         ("Cardiac", "<table><tr><td>Card</td><td>iac</td></tr></table>")]


@pytest.mark.parametrize("gold, page", SEAMS)
def test_a_block_seam_between_letters_costs_one(gold, page):
    assert not present(gold, page, 0)
    assert present(gold, page, 1)


@pytest.mark.parametrize("gold, page", [("Cardiac", "<p>Card<br>iac</p>"), ("Total40", "<p>Total<br>40</p>")])
def test_a_line_break_between_letters_stays_free(gold, page):
    assert present(gold, page, 0)


@pytest.mark.parametrize("gold, page", [("Card iac", "<p>Card</p><p>iac</p>"), ("Total 40", "<p>Total</p><p>40</p>"),
                                        ("a, b", "<p>a,</p><p>b</p>"), ("a,b", "<p>a,</p><p>b</p>"),
                                        ("Cardiac iac", "<p>Cardiac</p><p>iac</p>")])
def test_a_block_break_still_matches_a_gold_space_and_a_blank_beside_punctuation_is_free(gold, page):
    assert present(gold, page, 0)
