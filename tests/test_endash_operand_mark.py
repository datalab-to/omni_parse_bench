# ruff: noqa: E501
"""A raised digit run after a word is an exponent only when the word is an operand of an operator, and the operators
are + U+2212 = × ÷ < > ≤ ≥ and an ASCII `-` with a blank on both sides (spec_decisions_v15.md:435, 08:30 L6 amended).
A spaced en or em dash is no operator (the reader folds it to `-` for matching, which says nothing about its role as an
operator), so `<sup>1</sup>` after `Health – Dental` is a Mark, free when only the page has it (QS:182)."""
import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("dash", ["–", "—", "‒", "―", "‐", "‑"])
@pytest.mark.parametrize("gold", ["Health {d} Dental", "CHAPTER 4 {d} PERMITTED", "charge {d} No"])
@pytest.mark.parametrize("k", [0, 1])
def test_a_raised_digit_after_a_word_beside_a_spaced_dash_is_a_free_mark(dash, gold, k):
    gold = gold.format(d=dash)
    assert present(gold, gold + "<sup>1</sup>", k)


@pytest.mark.parametrize("gold", ["Health - Dental", "Health = Dental", "Light × Temperature", "cat − dog"])
def test_a_raised_digit_on_an_operand_of_a_listed_operator_is_an_exponent(gold):
    assert not present(gold, gold + "<sup>1</sup>", 0)
    assert not present(gold, gold + "<sup>1</sup>", 1)
