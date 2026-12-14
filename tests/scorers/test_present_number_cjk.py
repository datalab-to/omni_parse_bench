"""A Han, kana or Hangul character beside a number bounds it as a space would
(docs/scoring/present-number.md).
Real case: docparsing_images-images_ecf03532_images_finance_research_report_00020-p1-v2-number-1
(1.115) on `市场1.115亿美元`."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, runners, text_claims


def found(number: str, html: str) -> bool:
    return runners.TYPES["present"][1](text_claims.Present(text_claims.Number(number)), views.html(html))[0]


def repeats(number: str, html: str, expected: int) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Number(number), expected), views.html(html))[0]


@pytest.mark.parametrize(
    "html",
    [
        "<p>市场1.115亿美元</p>",
        "<p>市场 1.115 亿美元</p>",
        "<p>市场1.115 亿美元</p>",
        "<p>市场 1.115亿美元</p>",
        "<p>1.115亿</p>",
        "<p>1.115万</p>",
        "<p>1.115千</p>",
        "<p>1.115美元</p>",
        "<td>1.115亿</td>",
    ],
)
def test_a_cjk_character_beside_the_number_leaves_it_found(html):
    assert found("1.115", html)


@pytest.mark.parametrize(
    "number, html",
    [
        ("5795", "<p>市5795场</p>"),
        ("5795", "<p>の5795円</p>"),
        ("5795", "<p>한5795원</p>"),
        ("5795", "<p>5795人</p>"),
        ("5795", "<p>第5795号</p>"),
    ],
)
def test_han_kana_and_hangul_bound_an_integer(number, html):
    assert found(number, html)


@pytest.mark.parametrize(
    "number, html",
    [
        ("5795", "<p>RT5795A</p>"),
        ("5795", "<p>a5795</p>"),
        ("5795", "<p>5795b</p>"),
        ("5795", "<p>市5795m</p>"),
        ("1.115", "<p>市场1.1157亿</p>"),
        ("1.115", "<p>市场1.116亿</p>"),
        ("5795", "<p>市57950场</p>"),
    ],
)
def test_a_latin_letter_glued_or_another_number_is_still_not_found(number, html):
    assert not found(number, html)


def test_repeat_counts_a_number_beside_cjk_as_spaced():
    assert repeats("1.115", "<p>市场1.115亿美元 与 1.115亿</p>", 2)
    assert repeats("1.115", "<p>市场 1.115 亿美元 与 1.115 亿</p>", 2)
    assert not repeats("1.115", "<p>市场1.115亿美元 与 1.115亿</p>", 1)
