"""Spec v1.5m-B/C: pairing a gold Mark with an output Mark has no cap on the candidates (a search bound that can give a
wrong fail is not allowed): the verdict does not depend on how many marks precede."""
from __future__ import annotations

import pytest

from test_spec_scanner_regressions import found


@pytest.mark.parametrize("count", [199, 200, 201, 400])
def test_a_gold_mark_pairs_with_the_right_output_mark_however_many_marks_precede_it(count):
    # no cap on the candidate pairings: 'a[1] b' is found after `count` unrelated '[1]' marks
    assert found("a[1] b", "[1]" * count + "a[1] b", "Words")


@pytest.mark.parametrize("count", [199, 200, 201, 400])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_text_with_many_marks_is_found_in_itself(count, point):
    text = "a" + "[1]" * count + " b"
    assert found(text, text, point)
