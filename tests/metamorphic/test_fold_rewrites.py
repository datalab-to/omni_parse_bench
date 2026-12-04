"""Relations of the Greek look-alike, tatweel and number-apostrophe folds (M268) and of a glued footnote symbol (M269)."""
# ruff: noqa: E501
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation

from omni_parse_bench.scorers.unit_tests import text_claims

LATIN = st.text("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=2, max_size=6)
ARABIC = st.text("كتابمدرسة", min_size=2, max_size=5)
GREEK = str.maketrans("kovpiABEZHIKMNOPTYX", "κονρι" "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ")
NUMBERS = st.tuples(st.integers(1, 99), st.integers(100, 999)).map(lambda t: f"{t[0]}'{t[1]}.00")
WORDS = st.sampled_from(["Total", "revenue", "due", "Ann", "Lee", "USD", "kg", "Monday"])


def greek(w: str) -> str:
    """Look-alike letters written Greek, in a word where ASCII letters stay at least half of the letters (a mostly Greek
    word is another word)."""
    if not (w.isascii() and w.isalpha() and any(c not in "kovpiABEZHIKMNOPTYX" for c in w)):
        return w
    room, out = len(w) // 2, []
    for c in w:
        g = c.translate(GREEK)
        if g != c and room:
            room -= 1
            c = g
        out.append(c)
    return "".join(out)


def stretch(w: str) -> str:
    return "ـ".join(w)


@relation(HOLDS, domain="2-4 Latin words with look-alike letters, Arabic words, grouped numbers, rewritten by the folds in gold, page or both")
@given(st.lists(st.one_of(LATIN, ARABIC, NUMBERS), min_size=2, max_size=4), st.integers(0, 2))
def test_rewriting_a_text_by_the_fold_never_changes_a_verdict(words, k):
    """A text test passes on a page after Greek look-alikes in Latin words are written as the Latin letters or the
    reverse, a tatweel is put inside Arabic words, or a number's `'` is written `’`, in the gold, the page or
    both, whenever it passed before. [M268]
    Why it matters for a score: these are the same letters and the same number in another spelling."""
    plain = " ".join(words)
    greek_text = " ".join(greek(w) for w in words)
    fancy = " ".join(stretch(w) if not w.isascii() else w.replace("'", "’") for w in words)
    both = " ".join(stretch(w) if not w.isascii() else greek(w).replace("'", "’") for w in words)
    assert passes(text_claims.Present(text_claims.Text(plain, k)), f"<p>{plain}</p>")
    for gold in (plain, greek_text, fancy, both):
        for page in (plain, greek_text, fancy, both):
            assert passes(text_claims.Present(text_claims.Text(gold, k)), f"<p>{page}</p>"), (gold, page)


@relation(HOLDS, domain="2-5 words, one to three of the five symbols glued to the end of one word, a paragraph, at 3 budgets")
@given(st.lists(WORDS, min_size=2, max_size=5), st.integers(0, 4), st.sampled_from("†‡*§¶"), st.integers(1, 3), st.integers(0, 2))
def test_a_glued_footnote_symbol_never_turns_a_text_pass_into_a_fail(words, at, sym, n, k):
    """A text test passes on a page after one to three of `† ‡ * § ¶` are glued to the end of a word in it,
    whenever it passed before. [M269]
    Why it matters for a score: a page that carries a call mark the gold does not print has not changed the
    words; the mark is free like a raised one."""
    text = " ".join(words)
    at = min(at, len(words) - 1)
    marked = " ".join(w + sym * n if i == at else w for i, w in enumerate(words))
    assert passes(text_claims.Present(text_claims.Text(text, k)), f"<p>{text}</p>")
    assert passes(text_claims.Present(text_claims.Text(text, k)), f"<p>{marked}</p>"), marked
