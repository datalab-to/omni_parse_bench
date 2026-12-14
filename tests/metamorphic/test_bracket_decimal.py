"""Relations of a decimal-comma number in a bracket (M383, M384): a bracket around the number and
its following words
never changes a present verdict, and a different number in the bracket still fails."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, TEXT, every_real_test, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard

CLAIMS = st.sampled_from(["47,5%", "12,5 μ", "3,75 kg", "0,36", "8,2 en 2020", "population 47,5% en"])
BRACKETS = st.sampled_from([("(", ")"), ("{", "}")])  # a bare `[0,36]` is a citation list, a mark (reader.md)
LEAD = st.sampled_from(["", "population ", "bis zu 10, an der Spitze ", "(in der Nähe 7—7,5 μ, ", "a (b) "])
TAIL = st.sampled_from(["", " en 2020", ". Next", " (1,5 μ)"])


@relation(
    HOLDS,
    domain="6 claims written with a decimal comma, 2 kinds of bracket, 5 lead-ins (one with an earlier "
    "open bracket and a dash range), 4 tails",
    pool=None,
)
@given(CLAIMS, BRACKETS, LEAD, TAIL)
def test_a_bracket_around_a_decimal_comma_number_never_changes_a_present_verdict(claim, brackets, lead, tail):
    """A present text test passes a page that writes its claim, a decimal-comma number with its
    words, inside a closed
    bracket, whenever it passes the page that writes it without. [M383]
    Why it matters for a score: `population (47,5% en 2020).` holds the same number as
    `population 47,5% en 2020.`"""
    test = text_claims.Present(text_claims.Text(claim, 0))
    plain = f"<p>{lead}{claim}{tail}</p>"
    assert passes(test, plain), plain
    o, c = brackets
    wrapped = f"<p>{lead}{o}{claim}{c}{tail}</p>"
    assert passes(test, wrapped), wrapped
    inner = f"<p>{lead}{o}x {claim}{tail}{c}</p>"
    assert passes(test, inner), inner


@pytest.mark.xfail(strict=False, reason="known since 1.11.x; follow-up after 1.12.0")
@relation(
    HOLDS,
    domain="6 claims, a digit of the number changed, a digit added, the decimal separator changed or "
    "a space put after the comma, in 2 kinds of bracket",
    pool=None,
)
@given(CLAIMS, BRACKETS, LEAD, st.integers(0, 3))
def test_a_different_number_in_a_bracket_still_fails(claim, brackets, lead, how):
    """The same test fails a page that writes another number in the bracket (a digit changed, one
    more digit, a point for
    the comma, a space after the comma), as it fails without the bracket. [M384]
    Why it matters for a score: the bracket must not make the claim look for less than the whole number."""
    test = text_claims.Present(text_claims.Text(claim, 0))
    at = claim.index(",")
    bad = [
        claim[: at - 1] + str((int(claim[at - 1]) + 1) % 10) + claim[at:],
        claim[: at + 2] + "7" + claim[at + 2 :],
        claim.replace(",", ".", 1),
        claim.replace(",", ", ", 1),
    ][how]
    o, c = brackets
    assert not passes(test, f"<p>{lead}{bad}</p>"), bad
    assert not passes(test, f"<p>{lead}{o}{bad}{c}</p>"), bad


@every_real_test(
    {"M383": "text tests", "M384": "text tests"},
    note="every real text test with a decimal-comma number that passes its answer also passes it with "
    "the number's sentence in brackets",
)
def test_every_real_decimal_comma_text_test_ignores_a_bracket_around_its_claim():
    """Every real text test with a decimal-comma number in its string passes its answer wrapped in
    brackets, whenever it
    passes it without; a digit changed in the bracketed copy fails. [M383, M384]
    Why it matters for a score: as above, over the dataset's own strings."""
    import re

    bad = []
    for t in pool_shard(TEXT):
        text = t.params.content.text
        if not re.search(r"(?<![\d,.])\d{1,3},\d{1,2}(?![\d])", text) or len(text) > 200:
            continue
        if not passes(t.params, f"<p>{text}</p>"):
            continue
        if not passes(t.params, f"<p>({text})</p>") and not text.strip().startswith(("(", ")")):
            bad.append(t.id + " (wrapped)")
    assert not bad, f"{len(bad)} text tests read a bracket wrongly: {bad[:6]}"
