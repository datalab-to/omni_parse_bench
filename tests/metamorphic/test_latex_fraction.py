"""Relation of a fraction's two forms (M266): a stacked fraction and its parenthesized slash form are one."""
# ruff: noqa: E501
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation

from omni_parse_bench.scorers.unit_tests import text_claims

ATOMS = ["a", "b", "12", "x", "2.5", "(a+b)", "(x-1)"]
PARTS = ATOMS + ["a+b", "x-1", "a b", "x^2"]


def forms(num: str, den: str) -> tuple[str, str]:
    """A fraction stacked, and written with a slash, parenthesizing each part that is not one atom."""
    wrap = lambda p: p if p in ATOMS else f"({p})"  # noqa: E731
    return rf"\frac{{{num}}}{{{den}}}", f"{wrap(num)}/{wrap(den)}"


@relation(HOLDS, domain="at most 300 examples; 11 numerators x 11 denominators, one atom or not, as gold and as page, both ways",
          pool=None)
@given(st.sampled_from(PARTS), st.sampled_from(PARTS))
def test_rewriting_a_fraction_between_stacked_and_parenthesized_slash_form_never_changes_a_verdict(num, den):
    """A `present` test with a latex arg passes on a page after a fraction in the gold or in the page is rewritten
    between its stacked form and its slash form with each part that is not one atom in parentheses, in either
    direction, whenever it passed before; a slash without the parentheses is not the fraction. [M266]
    Why it matters for a score: a system that writes a/b for a stacked fraction has the same equation; one that drops
    the parentheses of a+b over c has a different one."""
    stacked, slash = forms(num, den)
    for gold, page in ((stacked, slash), (slash, stacked), (stacked, stacked), (slash, slash)):
        assert passes(text_claims.Present(text_claims.Latex(gold)), f"<p>${page}$</p>"), (gold, page)
    if num not in ATOMS:
        bare = f"{num}/{den if den in ATOMS else f'({den})'}"
        assert not passes(text_claims.Present(text_claims.Latex(stacked)), f"<p>${bare}$</p>"), bare
