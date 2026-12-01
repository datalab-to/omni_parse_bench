"""Row 12 (synth2_sva1a4f5e5_scan_p2): a plus-minus written as the math command `\\pm` and glued to the digit
after it is the Sign of that number, as the literal `±7` is (14:45; spec 09:15: a math command is its
glyph)."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims
FORMS = [
    ("±7 ppm", "<p>$\\pm$7 ppm</p>"),
    ("±7", "<p>$\\pm$7</p>"),
    ("±7 ppm", "<p>$ \\pm $7 ppm</p>"),
    ("±7", "<p>\\(\\pm\\)7</p>"),
    ("±7", "<p>$\\pm 7$</p>"),
    ("±7", "<p>±7</p>"),
]


@pytest.mark.parametrize("gold, out", FORMS)
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_math_plus_minus_glued_to_a_digit_is_its_sign(gold, out, point):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, 0)


def test_present_in_a_paragraph_and_in_a_cell():
    assert R.present(text_claims.Present(text_claims.Text("±7 ppm", 0)), views.html("<p>$\\pm$7 ppm</p>"))[0]
    assert R.present(
        text_claims.Present(text_claims.Text("±7 ppm", 0)),
        views.html("<table><tr><td>$\\pm$7 ppm</td></tr></table>"),
    )[0]


def test_the_glued_sign_is_not_a_bare_number():
    out = chain.tokens_of_output("<p>$\\pm$7 ppm</p>")
    assert not chain.match(chain.tokens_of_gold("7 ppm"), out, "Words", 0)
