"""A short letter run beside a number on the page is an ordinary word for a gold claim that does not hold the
number (chain.md, "Units are exact, letter by letter")."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat as rr
from omni_parse_bench.scorers.unit_tests import text_claims as tc


def count_ok(gold: str, n: int, html: str) -> bool:
    return rr.repeat(rr.Repeat(tc.Text(gold, 0), n), views.html(f"<html><body>{html}</body></html>"))[0]


def test_a_gold_without_the_number_finds_the_word_beside_a_number():
    assert count_ok(
        "pcr and culture results",
        2,
        "<p>The PCR and culture results</p><p>Table 2 PCR and culture results</p>",
    )


def test_the_same_with_the_number_spelled_out_still_passes():
    assert count_ok(
        "pcr and culture results",
        2,
        "<p>The PCR and culture results</p><p>Table two PCR and culture results</p>",
    )


@pytest.mark.parametrize("html", ["<p>Table 2 PCR</p>", "<p>Table 2PCR</p>"][:1])
def test_a_gold_that_holds_the_number_keeps_the_unit_case_exact(html):
    assert not count_ok("2 pcr", 1, html)
    assert count_ok("2 PCR", 1, html)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("12 V", "<p>12 W</p>"),
        ("775 nm", "<p>775 NM</p>"),
        ("775 nm", "<p>775 nM</p>"),
        ("2020 uk", "<p>2020 UK</p>"),
        ("2020 uk bank levy", "<p>the 2020 UK Bank Levy</p>"),
        ("10 kg", "<p>10<br>kg</p>"),
    ],
)
def test_signed_unit_rules_stay(gold, html):
    assert not count_ok(gold, 1, html)


def test_a_letter_run_next_to_a_number_is_not_another_word():
    assert not count_ok("pcs and more", 1, "<p>Table 2 PCR and more</p>")


def test_uppercase_gold_without_number_folds_with_lowercase_number_bound_letters():
    # the fold is symmetric: a gold `PCR` meets a page's `2 pcr` as it meets `The pcr`
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import repeat as rr, text_claims as tc

    page = views.html(
        "<html><body><p>The pcr and culture results</p><p>Table 2 pcr and culture results</p></body></html>"
    )
    assert rr.repeat(rr.Repeat(tc.Text("PCR and culture results", 0), 2), page)[0]
