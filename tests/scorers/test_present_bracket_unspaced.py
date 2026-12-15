"""An opening or closing bracket or quote glued to Khmer or Lao text bounds the word, as in Latin
(docs/scoring/chain.md).
Real cases: retypeset-multiling_retypeset_kmlo_am-km_06-p1-order-0 (Khmer, a gold that starts after `(`) and
retypeset-multiling_retypeset_kmlo_am-lo_01-p1-present-0."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, html: str) -> bool:
    return runners.TYPES["present"][1](text_claims.Present(text_claims.Text(gold, 0)), views.html(html))[0]


def ordered(before: str, after: str, html: str) -> bool:
    return runners.TYPES["order"][1](text_claims.Order(before, after, 0, None), views.html(html))[0]


LAO = "ອັງກິດ: Miss Universe 2022"


@pytest.mark.parametrize(
    "html",
    [
        f"<p>x ({LAO}) ເປັນ</p>",
        f"<p>x {LAO} ເປັນ</p>",
        f"<p>x ( {LAO} ) ເປັນ</p>",
        f"<p>x «{LAO}» ເປັນ</p>",
        f"<p>x [{LAO}]</p>",
    ],
)
def test_the_lao_gold_is_found_in_or_out_of_brackets(html):
    assert found(LAO, html)


@pytest.mark.parametrize(
    "html", ["<p>(ការ)</p>", "<p>x(ការ)x</p>", "<p>«ការ»</p>", "<p>“ការ”</p>", "<p>ការ</p>", "<p>( ការ )</p>"]
)
def test_a_khmer_word_is_found_in_or_out_of_brackets(html):
    assert found("ការ", html)


def test_a_changed_khmer_letter_is_still_not_found():
    assert not found("ទីក្រុង", "<p>(ការ)</p>")


def test_a_khmer_order_starts_after_an_opening_bracket():
    assert ordered("ការ", "ទីក្រុង", "<p>(ការ) x ទីក្រុង</p>") == ordered("ការ", "ទីក្រុង", "<p>ការ x ទីក្រុង</p>")
