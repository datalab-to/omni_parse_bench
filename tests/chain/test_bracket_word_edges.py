"""Opening or closing brackets or quotes glued to Khmer or Lao text bound the word (docs/scoring/chain.md)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, schema, text_claims


def _found(gold: str, html: str) -> bool:
    return runners.TYPES["present"][1](schema.Present(schema.Text(gold, 0)), views.html(html))[0]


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
    assert _found(LAO, html)


@pytest.mark.parametrize(
    "html", ["<p>(ការ)</p>", "<p>x(ការ)x</p>", "<p>«ការ»</p>", "<p>“ការ”</p>", "<p>ការ</p>", "<p>( ការ )</p>"]
)
def test_a_khmer_word_is_found_in_or_out_of_brackets(html):
    assert _found("ការ", html)


def test_a_changed_khmer_letter_is_still_not_found():
    assert not _found("ទីក្រុង", "<p>(ការ)</p>")


def test_a_khmer_order_starts_after_an_opening_bracket():
    ordered = lambda h: runners.TYPES["order"][1](text_claims.Order("ការ", "ទីក្រុង", 0, None), views.html(h))[0]
    assert ordered("<p>(ការ) x ទីក្រុង</p>") == ordered("<p>ការ x ទីក្រុង</p>")
