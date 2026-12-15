"""A slash between two numbers bounds both, as a space would (docs/scoring/present-number.md).
Real case: parsebench_docs-73e70f9d_docs_chart_pdf_f270146f8ca7_p25-p1-repeat-number-0 (0.23,
expected 2): `0.23/0.14` counted
once where `0.23 / 0.14` counted it."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, runners, text_claims


def copies(number: str, page: str) -> list[int]:
    v = views.html(f"<p>{page}</p>")
    return [k for k in range(6) if repeat.repeat(repeat.Repeat(text_claims.Number(number), k), v)[0]]


def found(number: str, page: str) -> bool:
    return runners.TYPES["present"][1](
        text_claims.Present(text_claims.Number(number)), views.html(f"<p>{page}</p>")
    )[0]


@pytest.mark.parametrize(
    "page", ["0.23/0.14 and 0.14/0.23", "0.23 / 0.14 and 0.14 / 0.23", "0.23/0.14 and 0.14 / 0.23"]
)
def test_a_number_on_either_side_of_a_slash_is_counted(page):
    assert copies("0.23", page) == [2]
    assert copies("0.14", page) == [2]


@pytest.mark.parametrize(
    "number, page",
    [
        ("1.5", "1.5/2"),
        ("2", "1.5/2"),
        ("12", "12/0.5"),
        ("0.5", "12/0.5"),
        ("0.23", "0.23/b"),
        ("0.23", "a/0.23"),
    ],
)
def test_present_finds_a_number_beside_a_slash(number, page):
    assert found(number, page)


@pytest.mark.parametrize(
    "number, page",
    [("0.23", "0.231/0.14"), ("0.14", "0.23/0.145"), ("1", "1.5/2"), ("5", "50/10.5"), ("0.23", "0.24/0.14")],
)
def test_another_number_beside_a_slash_is_not_found(number, page):
    assert not found(number, page)


@pytest.mark.parametrize(
    "number, page",
    [
        ("1", "1/2"),
        ("2", "1/2"),
        ("5", "5/10"),
        ("6351", "6351/409"),
        ("6351", "6351\u2044409"),
        ("12", "12/12/2020"),
    ],
)
def test_a_fraction_of_two_integers_stays_one_value(number, page):
    """Only a slash beside a decimal bounds the numbers; `1/2`, a date and a glyph fraction expose no part."""
    assert not found(number, page)
    assert copies(number, page) == [0]
