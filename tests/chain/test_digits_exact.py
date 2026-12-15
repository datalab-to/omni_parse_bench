"""Present text comparisons preserve exact numeric roles across edits."""

import time

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from omni_parse_bench.reading import fold, views


from omni_parse_bench.scorers.unit_tests import text_claims


def passes(gold: str, page: str, k: int) -> bool:
    return text_claims.found(text_claims.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold, page, k, want",
    [
        ("Total: 41", "Total: 41", 1, True),
        ("Total: 41", "Total: 40", 1, False),  # a number differs
        ("Total: 41", "Total: 40", 3, False),  # at any budget
        ("Total: 41", "Total: 400", 1, False),
        ("Total: 41", "Totel: 41", 1, True),  # a letter edit is within the budget
        ("Total: 41", "Totel: 41", 2, True),
        ("Total: 41", "Total: 4 1", 1, True),  # one digit per box is the number joined (two boxes are a comb)
        ("Total: 41", "Total: 4 1", 3, True),
        ("Total: 41", "Total 4.1", 3, False),  # split by a dot
        ("Total 41", "Tota1 41", 1, False),  # a number added
        ("Total 41", "Tota1 41", 3, False),
        ("Figure 3", "Figure 3 2019 data", 0, True),  # what follows the stretch is outside it
        ("Figure 3", "Figure 3 2019 data", 1, True),
        ("Figure 3", "Figure 3 2019 data", 3, True),
        ("Pages 1 to 2", "Pages 12", 3, False),  # two numbers joined
        ("1,000", "1000", 1, False),
        ("1000", "1,000", 1, False),
        ("3.", "๓.", 1, False),  # another script's digit is another number
        ("3 x", "３ x", 1, True),  # full width folds to ASCII first
        ("ab 12", "ab 12", 1, True),
        ("Total 41", "41 Total", 2, False),  # the letters must still be within budget
        ("price 1", "price 1,000 and price 2", 1, False),  # a glued copy and a changed number: two stretches
        ("total 4", "total 4.5 and total 7", 1, False),
        ("total 4", "total 4.5 and totl 4", 1, True),
    ],
)
def test_the_documented_consequences(gold, page, k, want):
    assert passes(gold, page, k) is want


@pytest.mark.parametrize(
    "gold, page",
    [
        ("Totl: 41", "Total: 41"),  # a deleted letter
        ("Total: 41", "Totl: 41"),  # an inserted letter
    ],
)
def test_letter_edits_pass_in_both_directions(gold, page):
    assert passes(gold, page, 1) and passes(page, gold, 1)


def test_a_unit_changed_within_the_budget_is_not_found_in_either_direction():
    # law qty_atomic (present-text.md, case text-budget-unit): a unit is part of its quantity, so a
    # budget never
    # pays for `kg` against `kgs`
    assert not passes("Total 41 kg", "Total 41 kgs", 1) and not passes("Total 41 kgs", "Total 41 kg", 1)


@pytest.mark.parametrize(
    "gold, page",
    [
        ("Total: 41", "Total: 40"),
        ("Total: 41", "Total: 4.1"),
        ("1,000", "1000"),
        ("Pages 1 to 2", "Pages 12"),
        ("Tota 41", "Tota1 41"),
    ],
)
def test_number_edits_fail_in_both_directions(gold, page):
    assert not passes(gold, page, 2) and not passes(page, gold, 2)


def test_no_digit_keeps_todays_verdicts():
    # A gold without a digit never reaches the rule: the verdict is `_contains`'s.
    assert passes("Totl", "Total 400", 1)
    # A deleted gold space costs 1 ("Total Due" vs "TotalDue" fails at k0, passes at k1): the deleted gold
    # space costs 1, so the verdict is `_contains`'s at budget 1, not 0
    assert not passes("Total due", "TotalDue 41", 0) and passes("Total due", "TotalDue 41", 1)


@pytest.mark.parametrize(
    "gold, page, want",
    [
        ("Total: 41", "Total: 41", True),
        ("Total: 41", "Total:41", True),  # spacing between a word and a number stays free
        ("Total: 41", "Total: 40", False),
        ("21", "2 1 2", False),  # the squeezed retry never joins two numbers
        ("11", "2ab 1 1 bb", True),  # two boxes are a comb
        ("305357", "3 0 5 3 5 7", True),  # one digit per box is the number joined (comb_runs)
        ("40", "400 4 0", True),
        ("1 2", "12", True),
        # superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): an
        # exponent is
        # not part of the number (`12` != `1<sup>2</sup>`) -> a raised digit is the plain digit
        # (`12` == `1<sup>2</sup>`)
        ("12", "1<sup>2</sup>", True),
    ],
)
def test_with_no_budget_numbers_are_exact_too(gold, page, want):
    assert passes(gold, page, 0) is want
    assert passes(gold, page, 1) is want  # and k = 1 agrees: no fail-to-pass from k = 0 to 1


@pytest.mark.parametrize(
    "gold, page, want",
    [
        ("1½", "1 1/2", True),
        ("1 1/2", "1½", True),  # the whole number stays apart from the numerator
        ("1½", "11/2", False),
        ("11/2", "1½", False),
        ("1½", "1/2", False),
        ("¾", "3/4", True),
        ("3/4", "¾", True),
        ('10½" pitch', '10 1/2" pitch', True),
    ],
)
def test_a_vulgar_fraction_after_a_digit_is_a_number_of_its_own(gold, page, want):
    assert fold.fold("½") == "1/2"
    assert passes(gold, page, 0) is want


def test_the_failure_says_a_number_differs():
    ok, why = text_claims.found(text_claims.Text("Total: 41", 1), views.html("<p>Total: 40</p>"))
    # law (present-text.md, "Failure reasons"): the why reads `[rule] 'gold' not found within k
    # edits at Words`,
    # the rule being the one whose removal alone would pass (case edge-fuzzy)
    assert not ok and why == "[qty_atomic] 'Total: 41' not found within 1 edits at Words"


def test_the_retries_keep_numbers_exact():
    # Footnote markers dropped
    assert passes("Smith and Jones 41", "Smith[1] and Jones 41", 1)
    assert passes("Smith and Jones 41", "Smith[1] and Jones 4 1", 1)  # two boxes are a comb
    # A word broken at a line end
    assert passes("Developers have 41", "Develop- ers have 41", 1)
    assert passes("Developers have 41", "Develop- ers have 4 1", 1)
    assert passes("Developers have 4 1", "Develop- ers have 41", 1)
    # Squeezed: spacing between words is free, between two numbers it is not
    assert passes("Total 41 kg", "Total41kg", 1)
    assert passes("1 2 kg", "12 kg", 1)  # two boxes are a comb, joined or as written


def test_a_private_use_character_on_the_page_is_not_a_number():
    assert not passes("Total 41", "Total \U000f0001", 1)


# ------------------------------------------------------------------------------------- reference

ALPHABET = "ab12 .,"
NUMBER = "\U000f0000"


@example("21", "2 1 2", 0)
@example("11", "2ab 1 1 bb", 0)
@given(st.text(ALPHABET, min_size=1, max_size=8), st.text(ALPHABET, max_size=16), st.integers(0, 3))
def test_a_pass_at_one_budget_passes_at_the_next(gold, page, k):
    if passes(gold, page, k):
        assert passes(gold, page, k + 1)


# ------------------------------------------------------------------------------------- speed
# Note: the worst shapes for the rule are pages that `_contains` passes and the rule fails everywhere, with
# every number of the gold on the page (else `_tokens` ends it at once). Each runs in well under a second;
# the bounds are generous so a slow machine never fails them.


def seconds(gold: str, page: str, k: int) -> tuple[float, bool]:
    v = views.html(f"<p>{page}</p>")
    start = time.perf_counter()
    ok = text_claims.found(text_claims.Text(gold, k), v)[0]
    return time.perf_counter() - start, ok


@pytest.mark.parametrize("last, want", [("Total due 41.5 0 50", False), ("Totl due 41.50", True)])
def test_many_near_copies_of_a_short_gold_stay_fast(last, want, monkeypatch):
    # grading speed is the bound: OPB_EXPLAIN re-runs the search once per rule and is only for review
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    page = " ".join(["Total due 41.5 0 50"] * 2999 + [last])  # each copy splits a number
    took, ok = seconds("Total due 41.50", page, 2)
    assert ok is want and took < 10, took


@pytest.mark.parametrize("good", [False, True])
def test_a_long_digit_dense_gold_on_a_long_page_stays_fast(good, monkeypatch):
    # grading speed is the bound: OPB_EXPLAIN re-runs the search once per rule and is only for review
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    numbers = [f"{i * 37 % 1000:03d}" for i in range(100)]
    gold = " ".join(numbers)  # 399 characters, 100 numbers
    split = " ".join(numbers[:-1] + [numbers[-1][:2] + " " + numbers[-1][2:]])
    # 30 separators gain a letter (two edits each: the letter and its blank), numbers kept; a `/` between two
    # numbers would form a Fraction, a whole extra Quantity, which is infinite
    copies = [split] * 49 + [gold.replace(" ", " a ", 30) if good else split]
    page = numbers[-1] + " " + " ".join(copies)  # about 20,000 characters
    took, ok = seconds(gold, page, 60)
    # Expected-flip: decision (a), reader.md:166
    assert ok is False and took < 10, took
