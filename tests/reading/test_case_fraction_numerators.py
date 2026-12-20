"""Case fractions with one- or two-digit raised numerators after a word."""

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def _found(gold: str, page: str) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


def test_a_one_digit_numerator_after_a_word_is_a_case_fraction():
    assert _found("1/4", "a¹/₄") and _found("3/4", "Total³/₄")


def test_a_two_digit_numerator_after_a_word_is_a_case_fraction():
    assert _found("10/10", "a¹⁰/₁₀")


def test_a_plain_fraction_glued_to_a_letter_is_the_case_fraction_written_so():
    assert _found("term a1/4 end", "term a¹/₄ end") and _found("term a¹/₄ end", "term a1/4 end")
