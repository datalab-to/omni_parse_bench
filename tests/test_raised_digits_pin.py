# ruff: noqa: E501
"""A raised run of digits after a word is read by what it is: in HTML (`<sup>`) it is a raised run the page may
drop (SD:435, 09:10); as a math exponent (`\\(Cardiac^{02}\\)`) the letters and digits inside the math are exact
(SD:457, 09:15), so the same characters do not pass at budget 0 when they sit in math."""
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims
def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(text_claims.Present(text_claims.Text(gold, k)), views.html(page))[0]


def test_a_raised_run_of_digits_after_a_word_may_be_dropped_in_html():
    assert present("Cardiac", "<p>Cardiac<sup>02</sup></p>")


def test_a_math_exponent_after_a_word_is_exact():
    assert not present("Cardiac", r"<p>\(Cardiac^{02}\)</p>")
