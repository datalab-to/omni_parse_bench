"""`chain.windows` returns every witness of the gold in the output, not only the first ones: each
paragraph that passes `present` alone is a window, and `repeat` counts them."""

import pytest

from omni_parse_bench import chain

PY = "Text"


def _firsts(gold, html, point=PY, k=0):
    out = chain.tokens_of_output(html)
    return [w.first for w in chain.windows(chain.tokens_of_gold(gold), out, point, k)], out


@pytest.mark.parametrize(
    "gold, html, n",
    [
        ("-4.8%", "<p>-4.8%</p><p>-4.8%</p><p>bar</p><p>-4.8%</p><p>foo</p>", 3),
        ("-4.8%", "<p>-4.8%</p><p>x</p><p>-4.8%</p><p>y</p><p>-4.8%</p>", 3),
        ("hello", "<p>hello</p><p>hello</p><p>bar</p><p>hello</p><p>foo</p>", 3),
        ("hello world", "<p>hello world</p><p>a</p><p>hello world</p><p>b</p><p>hello world</p>", 3),
        ("12", "<p>12</p><p>12</p><p>bar</p><p>12</p><p>foo</p>", 3),
        (
            "-4.8%",
            "<table><tr><td>-4.8%</td><td>-4.8%</td></tr><tr><td>bar</td><td>-4.8%</td></tr></table>",
            3,
        ),
    ],
)
@pytest.mark.parametrize("point", ["Text", "Words"])
def test_windows_returns_every_nonoverlapping_witness(gold, html, n, point):
    firsts, _ = _firsts(gold, html, point)
    assert len(set(firsts)) == n


@pytest.mark.parametrize("unit", ["bar", "kg", "ml"])
def test_a_unit_word_ending_a_paragraph_does_not_make_the_next_sign_an_exponent_role(unit):
    html = f"<p>-4.8%</p><p>{unit}</p><p>-4.8%</p><p>foo</p>"
    firsts, _ = _firsts("-4.8%", html)
    assert len(set(firsts)) == 2
