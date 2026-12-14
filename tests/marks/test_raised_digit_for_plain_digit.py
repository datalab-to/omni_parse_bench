"""When the gold has a plain digit by itself, a raised digit in that place of the output reads as that digit,
not as a free footnote mark: `a. 2 Au` is found in `a. <sup>2</sup> Au`. A footnote mark
the gold does not write stays free, and a raised digit that is not the gold's digit still fails."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, html: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(html))[0]


@pytest.mark.parametrize(
    "page",
    [
        "<p>a. <sup>2</sup> Au</p>",
        "<p>a. $^{2}$ Au</p>",
        "<p>a. \\( ^{2} \\) Au</p>",
        "<p>a. ² Au</p>",
    ],
)
def test_a_raised_digit_meets_the_gold_digit_after_punctuation(page):
    assert present("a. 2 Au", page)


@pytest.mark.parametrize(
    "page", ["<p><sup>1</sup> Surat reꞌ ia</p>", "<p>$^{1}$ Surat reꞌ ia</p>", "<p>¹ Surat reꞌ ia</p>"]
)
def test_a_raised_digit_meets_the_gold_digit_at_the_start(page):
    assert present("1 Surat reꞌ ia", page)


@pytest.mark.parametrize("digit", "0123456789")
def test_every_digit(digit):
    assert present(f"a. {digit} Au", f"<p>a. <sup>{digit}</sup> Au</p>")


def test_a_footnote_mark_the_gold_does_not_write_stays_free():
    assert present("Surat reꞌ ia", "<p><sup>1</sup> Surat reꞌ ia</p>")
    assert present("a. Au", "<p>a. <sup>2</sup> Au</p>")


@pytest.mark.parametrize("page", ["<p>a. <sup>3</sup> Au</p>", "<p>a. $^{3}$ Au</p>", "<p>a. ³ Au</p>"])
def test_a_raised_digit_that_differs_from_the_gold_digit_fails(page):
    assert not present("a. 2 Au", page)


def test_a_digit_of_a_longer_number_is_not_the_raised_digit():
    assert not present("a. 12 Au", "<p>a. <sup>2</sup> Au</p>")


def test_a_glued_digit_keeps_its_verdict():
    assert present("m2", "<p>m<sup>2</sup></p>")


@pytest.mark.parametrize("page", ["<p>iMyc-<sup>2</sup></p>", "<p>iMyc-²</p>", "<p>iMyc-$^{2}$</p>"])
def test_a_raised_digit_after_a_hyphen_meets_the_gold_digit(page):
    assert present("iMyc-2", page)


def test_after_a_hyphen_another_digit_fails_and_an_unwritten_mark_is_free():
    assert not present("iMyc-2", "<p>iMyc-<sup>3</sup></p>")
    assert present("iMyc-", "<p>iMyc-<sup>2</sup></p>")


def test_an_exponent_with_a_sign_keeps_its_verdict():
    assert present("x-2", "<p>x<sup>-2</sup></p>")
    assert not present("x-2", "<p>x⁻³</p>")
    assert not present("x-2", "<p>x<sup>-3</sup></p>")
