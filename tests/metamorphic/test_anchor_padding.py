"""M930: unrelated text added before or after a claim's match never changes a `present` or `order` verdict,
whether the page stays below or crosses the anchor-slicing threshold (`search._SLICE_MIN_CELLS`), in either
verdict direction (pass stays pass, fail stays fail), over every cost-0 substitution pair class of
`chain/cost.py` (Turkish dotted/dotless i, case pairs, unit-word candidates, bound unit exponents, fold-equal
pairs, free raised cells, digits/separators and checkboxes)."""

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.gate1 import order, present
from omni_parse_bench import chain
from omni_parse_bench.chain import cost, search

PAD_SHORT = "alpha beta gamma " * 10  # ~170 cells: below search._SLICE_MIN_CELLS (2000)
PAD_LONG = "alpha beta gamma " * 200  # ~3400 cells: above search._SLICE_MIN_CELLS (2000)

# (label, gold, body_html, k, exact_case, expected_verdict)
# Covers every cost-0 substitution pair class of cost.sub, in both gold<->output directions and both verdict
# directions (passing pairs and near-miss failing pairs).
PRESENT_CASES: list[tuple[str, str, str, int, bool, bool]] = [
    # Turkish dotted/dotless i (cost.sub: capital_i / caps == "I")
    ("turkish-I-to-dotless", "ISTANBUL", "ıstanbul", 0, False, True),
    ("turkish-dotless-to-I", "ıstanbul", "ISTANBUL", 0, False, True),
    ("turkish-multi-I-to-dotless", "DIYARBAKIR", "dıyarbakır", 0, False, True),
    ("turkish-multi-dotless-to-I", "dıyarbakır", "DIYARBAKIR", 0, False, True),
    ("turkish-I-to-dotless-k1", "ISTANBUL", "ıstanbol", 1, False, True),
    ("turkish-lower-i-not-dotless", "istanbul", "ıstanbul", 0, False, False),
    ("turkish-exact-case-fails", "ISTANBUL", "ıstanbul", 0, True, False),
    # Case pairs (Words folds case; Cased keeps case)
    ("case-latin-mixed", "Alpha Bravo", "ALPHA bravo", 0, False, True),
    ("case-latin-reverse", "ALPHA bravo", "Alpha Bravo", 0, False, True),
    ("case-latin-exact-fails", "Alpha Bravo", "ALPHA bravo", 0, True, False),
    ("case-umlaut", "ÜBER", "über", 0, False, True),
    ("case-umlaut-reverse", "über", "ÜBER", 0, False, True),
    ("case-greek", "ΩMEGA", "ωmega", 0, False, True),
    ("case-cyrillic", "МОСКВА", "москва", 0, False, True),
    # Unit-word candidates (cost.sub: kind x / p with words=True)
    ("unit-word-reserved", "ma and pa", "MA and PA", 0, False, True),
    ("unit-word-reserved-reverse", "MA and PA", "ma and pa", 0, False, True),
    ("unit-word-candidate", "total m value", "Total M Value", 0, False, True),
    # Bound unit letter with raised exponent (cost.sub: kind u with exp=True)
    ("unit-exp-plain-to-glyph", "area 10m2", "area 10m²", 0, False, True),
    ("unit-exp-glyph-to-plain", "area 10m²", "area 10m2", 0, False, True),
    # Fold-equal pairs (final sigma, NFKC micro/mu, curly quote, en-dash)
    ("fold-final-sigma", "λόγος", "λόγοσ", 0, False, True),
    ("fold-final-sigma-reverse", "λόγοσ", "λόγος", 0, False, True),
    ("fold-micro-mu", "5 µm", "5 μm", 0, False, True),
    ("fold-micro-mu-reverse", "5 μm", "5 µm", 0, False, True),
    ("fold-apostrophe", "don’t", "don't", 0, False, True),
    ("fold-dash", "a–b", "a-b", 0, False, True),
    # Free raised cell matching an anchor letter (cost.sub: c vs free c/m)
    ("free-raised-letter-words", "smitha writes", "Smith<sup>a</sup> writes", 0, False, True),
    ("free-raised-letter-cased", "Smitha writes", "Smith<sup>a</sup> writes", 0, True, True),
    ("free-raised-dotless-i", "SMITHI writes", "Smith<sup>ı</sup> writes", 0, False, True),
    # Digits and separators (cost.sub: exact n/d/g/m, exponent sign, list punctuation)
    ("digits-grouped-exact", "total 1,240.50", "total 1,240.50", 0, False, True),
    ("digits-grouped-mismatch", "total 1,240", "total 1240", 0, False, False),
    ("digits-decimal-mismatch", "total 1,240", "total 1.240", 0, False, False),
    ("digits-list-separators", "values 1, 2; 3: 4", "values 1, 2; 3: 4", 0, False, True),
    ("digits-raised-sup", "value 10⁵", "value 10<sup>5</sup>", 0, False, True),
    ("digits-exponent-minus", "unit kg-1", "unit kg−1", 0, False, True),
    # Checkboxes (cost._box_sub)
    ("checkbox-checked-equiv", "[x] Done", "☑ Done", 0, False, True),
    ("checkbox-checked-reverse", "☑ Done", "[x] Done", 0, False, True),
    ("checkbox-unchecked-mismatch", "[x] Done", "[ ] Done", 0, False, False),
]

# (label, before_gold, after_gold, before_body, after_body, k, expected_verdict)
ORDER_CASES: list[tuple[str, str, str, str, str, int, bool]] = [
    ("order-turkish-pass", "ISTANBUL", "ANKARA", "ıstanbul", "ankara", 0, True),
    ("order-turkish-reverse-gold-pass", "ıstanbul", "DIYARBAKIR", "ISTANBUL", "dıyarbakır", 0, True),
    ("order-turkish-wrong-order-fail", "ANKARA", "ISTANBUL", "ıstanbul", "ankara", 0, False),
    ("order-case-and-fold-pass", "ÜBER", "λόγος", "über", "λόγοσ", 0, True),
    ("order-unit-and-digits-pass", "ma and pa", "total 1,240.50", "MA and PA", "total 1,240.50", 0, True),
    ("order-digits-mismatch-fail", "ISTANBUL", "total 1,240", "ıstanbul", "total 1240", 0, False),
]


@relation(
    HOLDS,
    domain="37 present cases across every cost-0 substitution pair class (Turkish I/ı, case pairs, unit-word "
    "candidates, unit exponents, fold-equal pairs, free raised letters, digits/separators, checkboxes) "
    "x padding below and above _SLICE_MIN_CELLS x placement (before, after, both), both verdict directions",
    pool=None,
)
@pytest.mark.parametrize("case", PRESENT_CASES, ids=lambda c: c[0])
def test_unrelated_text_before_or_after_never_changes_present(case):
    """Adding unrelated text before or after a claim's match never changes a `present` verdict, whether the
    page is shorter or longer than the anchor-slicing threshold (`search._SLICE_MIN_CELLS`), in either
    verdict direction (pass stays pass, fail stays fail). [M930]
    Why it matters for a score: anchor slicing is a pure speedup of the chain search; if its anchor equality
    misses a cost-0 substitution pair that `cost.sub` accepts, a faithful transcription passes on a short
    page and fails on a long page."""
    label, gold, body, k, exact, want = case
    assert len(PAD_SHORT) < search._SLICE_MIN_CELLS < len(PAD_LONG)
    bare = present(gold, f"<p>{body}</p>", k, exact=exact)
    assert bare is want, f"{label}: bare verdict was {bare}, expected {want}"
    for pad_name, pad in (("short", PAD_SHORT), ("long", PAD_LONG)):
        for where, html in (
            ("before", f"<p>{pad}{body}</p>"),
            ("after", f"<p>{body} {pad}</p>"),
            ("both", f"<p>{pad}{body} {pad}</p>"),
        ):
            got = present(gold, html, k, exact=exact)
            assert got is bare, f"{label}: {pad_name} padding {where} flipped verdict {bare} -> {got}"


@more_evidence(pool=None)
@pytest.mark.parametrize("case", ORDER_CASES, ids=lambda c: c[0])
def test_unrelated_text_before_between_or_after_never_changes_order(case):
    """Adding unrelated text before, between or after the two claims of an `order` test never changes its
    verdict, below or above the anchor-slicing threshold, in either verdict direction. [M930]
    Why it matters for a score: an `order` test locates both claims through chain search; if anchor slicing
    drops a cost-0 match on a long page, a faithful transcription fails `order` because of unrelated prose."""
    label, b_gold, a_gold, b_body, a_body, k, want = case
    bare = order(b_gold, a_gold, f"<p>{b_body} {a_body}</p>", k)
    assert bare is want, f"{label}: bare verdict was {bare}, expected {want}"
    for pad_name, pad in (("short", PAD_SHORT), ("long", PAD_LONG)):
        for where, html in (
            ("before", f"<p>{pad}{b_body} {a_body}</p>"),
            ("between", f"<p>{b_body} {pad}{a_body}</p>"),
            ("after", f"<p>{b_body} {a_body} {pad}</p>"),
        ):
            got = order(b_gold, a_gold, html, k)
            assert got is bare, f"{label}: {pad_name} padding {where} flipped verdict {bare} -> {got}"


@more_evidence(pool=None)
def test_anchor_equal_is_cost_sub_zero():
    """The anchor equality predicate (`cost.anchor_equal`) is exact equality with `cost.sub == 0` under the
    same rules, and `cost.cost_key` preserves `sub`. [M930]
    Why it matters for a score: sharing one predicate between `cost.sub` and `search._anchor_slices` ensures
    the anchor index cannot drift from the edit distance when cost-0 rules change."""
    rules = chain.rules_now()
    gold_cells = chain.cells(chain.tokens_of_gold("ISTANBUL ıstanbul area 10m2 ma"), chain.WORDS, gold=True)
    out_cells = chain.cells(
        chain.tokens_of_output("<p>ıstanbul ISTANBUL area 10m² MA Smith<sup>a</sup></p>"),
        chain.WORDS,
        gold=False,
    )
    for g in gold_cells:
        for o in out_cells:
            assert cost.anchor_equal(g, o, rules) is (cost.sub(g, o, rules) == 0)
            assert cost.sub(cost.cost_key(g), cost.cost_key(o), rules) == cost.sub(g, o, rules)
