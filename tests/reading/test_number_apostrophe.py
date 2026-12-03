"""Inside a number the typographic apostrophe is the grouping apostrophe (Hunter 2026-12-02): gold
`CHF 1'250.00` finds `CHF 1’250.00` and the reverse. A space grouping is another spelling."""
from __future__ import annotations

import pytest

from omni_parse_bench.scorers.unit_tests import runners, text_claims
from omni_parse_bench.reading import views


def found(gold: str, page: str) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("a, b", [("CHF 1'250.00", "CHF 1’250.00"), ("1'250'000", "1’250’000"),
                                  ("1’250'000", "1'250’000")])
def test_both_spellings_are_one(a, b):
    assert found(a, b) and found(b, a)


@pytest.mark.parametrize("a, b", [("CHF 1'250.00", "CHF 1 250.00"), ("CHF 1’250.00", "CHF 1 250.00"),
                                  ("CHF 1'250.00", "CHF 1,250.00"), ("CHF 1'250.00", "CHF 1’251.00")])
def test_another_grouping_or_digit_differs(a, b):
    assert not found(a, b) and not found(b, a)


def test_a_word_apostrophe_is_untouched():
    assert found("it's", "it’s")
