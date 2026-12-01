"""Ruling 18:25 (oracle d237275): a literal `$` span that holds a TeX command is atomic for window edges
(windows only at its `$` edges): gold `alpha` on `$\\alpha$` fails at k0-2 and passes at k3 (Text and Words).
A span without a TeX command (`$p = 5.44x10^{-4}$`) still allows a window inside it (v1.5m M1)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def first(gold: str, html: str, point: str) -> int | None:
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(html)
    return next((k for k in range(5) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    "gold, html, want",
    [
        ("alpha", "<p>$\\alpha$</p>", 3),
        ("beta", "<p>$\\beta$</p>", 3),
        ("frac", "<p>$\\frac{a}{b}$</p>", 3),
        ("alpha", "<p>$\\alpha_{1}$</p>", None),
        ("alpha", "<p>$x + \\alpha$</p>", None),
        ("alpha", "<p>$\\alpha + 1$</p>", None),
        ("pm", "<p>$\\pm$7</p>", None), ("7", "<p>$\\pm$7</p>", None), ("m", "<p>$\\mathrm{m}$</p>", 0),
        ("5.44x10", "<p>$p = 5.44x10^{-4}$</p>", 0), ("alpha", "<p>$p = alpha$</p>", 0),
    ],
)
def test_a_span_with_a_tex_command_is_atomic_for_window_edges(gold, html, want, point):
    assert first(gold, html, point) == want
