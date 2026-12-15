"""A Quantity that binds past the start of a later component of a Code leaves only that component's
unconsumed tail: the tokens tile the text, with no character read twice (`A/9/1₂`)."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, page: str) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("text", ["A/9/1₂", "A/7/1/13²", "A/9/1₃"])
def test_the_tokens_tile_the_text(text):
    toks = chain.tokens_of_gold(text)
    assert "".join(t.text for t in toks) == text
    assert all(a.end == b.start for a, b in zip(toks, toks[1:], strict=False))


@pytest.mark.parametrize("text", ["A/9/1₂", "A/7/1/13²"])
def test_the_same_text_is_found(text):
    assert found(text, text)


@pytest.mark.parametrize(
    "gold, page", [("A/9/1₂", "A/9/1₃"), ("A/7/1/13²", "A/7/1/13³"), ("A/9/1₂", "A/9/11₂")]
)
def test_a_changed_digit_still_fails(gold, page):
    assert not found(gold, page)
