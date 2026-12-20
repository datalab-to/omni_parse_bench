"""Rendered inline math span text and quantity matching (docs/scoring/laws.md A2)."""

import pytest

from omni_parse_bench import chain


def _ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("x", "<p>$x$</p>"),
        ("α", "<p>$\\alpha$</p>"),
        ("x²", "<p>$x^2$</p>"),
        ("Let x ok", "<p>Let $x$ ok</p>"),
    ],
)
def test_a_math_span_is_read_as_the_text_it_renders(gold, html):
    assert _ok(gold, html) and _ok(gold, html, "Cased")
    assert not _ok("TeX", "<p>$x$</p>") and not _ok("alpha", "<p>$\\alpha$</p>")


def test_a_quantity_in_math_is_atomic_like_one_outside():
    assert _ok("5", "<p>$5$</p>") and _ok("10kg", "<p>$10kg$</p>")
    assert not _ok("5", "<p>$6$</p>", k=1) and not _ok("10kg", "<p>$10mg$</p>", k=1)
