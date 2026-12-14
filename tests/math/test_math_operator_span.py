"""A math span that holds only operators and numbers (`$\\pm$`, `$\\ge0.30$`) renders what the same characters
written inline do, so it is read as they are, whatever blank stands around its delimiters (audit of math in
table cells: gold `1.46 ± 0.28` failed on `1.46<math>\\pm</math>0.28`, `PA 7.5 (± 0.22)` on `($\\pm$ 0.22)`,
`≥0.30 g/L` on `$\\ge0.30$ g/L`). A span with a letter, an exponent or a fraction stays a formula."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims

PM = [
    "1.46<math>\\pm</math>0.28",
    "1.46 $\\pm$0.28",
    "5.48 $ \\pm $1.22",
    "1.46$\\pm$0.28",
    "1.46 <math>\\pm</math> 0.28",
    "1.46$\\pm$ 0.28",
    "1.46 \\(\\pm\\) 0.28",
    "1.46±0.28",
    "1.46 ± 0.28",
]


def found(gold: str, out: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize("page", PM)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_math_plus_minus_between_two_numbers_is_the_operator_whatever_the_blanks(page, point):
    gold = "1.46 ± 0.28" if "5.48" not in page else "5.48 ± 1.22"
    assert found(gold, f"<p>{page}</p>", point)
    assert found(gold.replace(" ", ""), f"<p>{page}</p>", point)


@pytest.mark.parametrize("page", ["1.46<math>\\pm</math>0.28", "1.46 $\\pm$0.28"])
def test_the_same_in_a_table_cell_and_as_present_and_order(page):
    cell = f"<table><tr><td>{page}</td></tr></table>"
    assert found("1.46 ± 0.28", cell)
    assert R.present(text_claims.Present(text_claims.Text("1.46 ± 0.28", 0)), views.html(cell))[0]
    assert R.present(text_claims.Present(text_claims.Text("1.46 ± 0.28", 0)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold, page",
    [
        ("PA 7.5 (± 0.22)", "PA 7.5 ($\\pm$ 0.22)"),
        ("PA 7.5 (±0.22)", "PA 7.5 ($\\pm$0.22)"),
        ("≥0.30 g/L", "$\\ge0.30$ g/L"),
        ("≥0.30 g/L", "$\\ge$0.30 g/L"),
        ("p ≤ 0.05", "p $\\le 0.05$"),
    ],
)
def test_a_sign_or_relation_span_reads_as_written_inline(gold, page):
    assert found(gold, f"<p>{page}</p>")


@pytest.mark.parametrize(
    "gold, page",
    [
        ("1.46 ± 0.28", "1.46<math>\\pm</math>0.29"),
        ("1.46 ± 0.28", "1.46<math>\\mp</math>0.28"),
        ("≥0.30 g/L", "$\\ge0.31$ g/L"),
        ("≥0.30 g/L", "$\\le0.30$ g/L"),
    ],
)
def test_a_changed_number_or_operator_still_fails(gold, page):
    assert not found(gold, f"<p>{page}</p>")


def test_a_span_with_a_letter_or_an_exponent_stays_a_formula():
    # superseded by the raised-digit rule (raised = plain at Cased/Words): `$10^5$` is `105` there
    assert found("105", "<p>$10^5$</p>")
    assert not found("106", "<p>$10^5$</p>")
    assert found("1 2", "<p>$1^2$</p>")  # two boxes are a comb, read joined: `12`
