# ruff: noqa: E501
"""Relation of a bracket or quote glued to unspaced-script text (M402): it bounds a word in every script, as in Latin."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

WORDS = st.sampled_from(["ការ", "ទីក្រុង", "ອັງກິດ", "ເປັນ", "ภาษา", "foo", "ဗမာ", "ບໍ່"])
PAIRS = st.sampled_from([("(", ")"), ("[", "]"), ("{", "}"), ("«", "»"), ("“", "”"), ("„", "“")])
LEAD = st.sampled_from(["", "x ", "Miss Universe "])


@relation(HOLDS, domain="8 words (Khmer, Lao, Thai, Burmese, Latin), 6 bracket or quote pairs, 3 lead-ins; the bracket glued, or spaced inside, or spaced outside", pool=None)
@given(WORDS, WORDS, PAIRS, LEAD, st.sampled_from(["", " "]), st.sampled_from(["", " "]))
def test_a_bracket_glued_to_a_word_never_changes_a_verdict(w1, w2, pair, lead, inner, outer):
    """A present text test whose gold is a word or two passes a page that writes them inside brackets or quotes, glued or with
    a space inside or outside, exactly when it passes the page that writes them bare; a changed letter still fails. [M402]
    Why it matters for a score: a Khmer or Lao passage in parentheses is the same text as outside them, as a Latin one is."""
    o, c = pair
    gold = f"{w1} {w2}"
    assert passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{lead}{gold}</p>")
    page = f"<p>{lead}{outer}{o}{inner}{gold}{inner}{c}{outer} x</p>"
    assert passes(text_claims.Present(text_claims.Text(gold, 0)), page), page
    assert passes(text_claims.Present(text_claims.Text(w1, 0)), page), page
    wrong = f"{w1} {w2[:-1]}" if len(w2) > 1 else f"{w1} z"
    assert not passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{lead}{o}{wrong}{c}</p>")
