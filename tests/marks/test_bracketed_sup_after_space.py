"""A bracketed raised call mark after a space reads as the inline one (Hunter 2026-12-02): gold `pas (2)`
finds `pas <sup>(2)</sup>` as it finds `pas<sup>(2)</sup>`."""
from __future__ import annotations

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import text_claims


def found(gold: str, page: str, k: int = 0) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, k)), views.html(page))[0]


@pytest.mark.parametrize("mark", ["(1)", "(2)", "(12)", "(a)", "*", "[3]"])
@pytest.mark.parametrize("sep", ["", " "])
def test_the_mark_is_found_glued_or_after_a_space(mark, sep):
    assert found(f"pas {mark}", f"<p>pas{sep}<sup>{mark}</sup></p>")


def test_the_french_form_line_of_the_report():
    assert found("☒ je n'autorise pas (2)", "<p>☑ je n'autorise pas <sup>(2)</sup></p>")


def test_a_different_mark_still_fails():
    assert not found("pas (2)", "<p>pas <sup>(3)</sup></p>")
    assert not found("pas (2)", "<p>pas <sup>2</sup></p>")
