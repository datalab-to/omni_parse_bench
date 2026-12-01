"""1117 13:50 (3) (KNOWN RESIDUAL: `$}5-5S$5` at Words: the gold reads its glued `5S5` as a word, the page as
Qty, unit, Qty): a gold that is a page's own math matches that page at every point (reflexivity): a math run
that holds a raised or lowered glyph keeps the page's reading, so the gold's blanks between the run's tokens
do not appear. space_charged."""

import itertools

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def same(text, point, k=0):
    return chain.match(chain.tokens_of_gold(text), chain.tokens_of_output(f"<p>{text}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("text", ["$0-1y^{-1}$", "\\[2-1+^{-1}\\]", "$^10-1S$5", "$1_{-1}$", "$1.5+^2$"])
def test_a_math_gold_matches_its_own_page(text, point):
    assert same(text, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_atoms_of_a_math_span_match_themselves(point):
    atoms = ["0", "1", "-", "+", "^", "_", "{", "}", "y", "S"]
    bad = [
        t for n in (3, 4) for c in itertools.product(atoms, repeat=n) if "^" in (t := "$" + "".join(c) + "$")
        or "_" in t if not same(t, point)
    ]
    assert not bad[:5], bad[:5]
