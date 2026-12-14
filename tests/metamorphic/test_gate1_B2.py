"""Gate 1, row B2: an absent test catches the forbidden reading when the page prints it broken at a hyphen
and a space (`The har- bor at night`), as it catches the reading printed whole. The wrapped print is the
reading (B1), so the absent test fails on it; a different reading stays absent (the page passes)."""

import pytest

from metamorphic.gate1 import absent, para, present

pytestmark = pytest.mark.row("B2")

READING = "Chapter 4. The harbor at night"  # over the 20-character floor of an absent text
SELF = "A self-aware system has no self-doubt"


@pytest.mark.parametrize(
    "page",
    [
        "Chapter 4. The har- bor at night",
        "Chapter 4. The harbor at night",
        "Chapter 4. The har-\nbor at night",
        "Chapter 4. The harbor at night.",
        "CHAPTER 4. THE HAR- BOR AT NIGHT",
        "Chapter 4. The har‐ bor at night",
        "Chapter 4. The harbor at ni- ght",
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_B2_a_wrapped_print_of_the_forbidden_reading_fails_the_absent_test(page, k):
    assert not absent(READING, para(page), k)


@pytest.mark.parametrize("page", [SELF, "A self- aware system has no self- doubt"])
def test_gate1_B2_a_wrapped_compound_is_found_in_either_reading(page):
    assert not absent(SELF, para(page))


@pytest.mark.parametrize(
    "page",
    [
        "Chapter 4. The harbour at night",
        "Chapter 5. The har- bor at night",
        "Chapter 4. The har- bor at noon",
        "Chapter 4. The harbor",
        "The har- bor at night, Chapter 4",
    ],
)
def test_gate1_B2_guard_a_different_reading_stays_absent(page):
    assert absent(READING, para(page))


@pytest.mark.parametrize("page", ["Chapter 4. The har bor at night", "Chapter 4. The harbor at nigh t"])
def test_gate1_B2_guard_a_space_with_no_hyphen_is_not_a_wrap(page):
    # a printed break with no hyphen is a different reading (one-sided space: the output may not split a word)
    assert absent(READING, para(page))


def test_gate1_B2_the_same_page_passes_a_present_test_for_the_reading():
    # absent is the negation of present at the same budget on the visible page
    for page in (
        "Chapter 4. The har- bor at night",
        "Chapter 4. The harbor at night",
        "Chapter 4. The harbour at night",
    ):
        assert present(READING, para(page)) is not absent(READING, para(page)), page


@pytest.mark.parametrize(
    "page", ["A selfaware system has no self-doubt", "A self- aware system has no selfdoubt"]
)
def test_gate1_B2_guard_an_unwrapped_hyphen_is_required_or_forbidden_as_the_gold_says(page):
    # unwrapped, `selfaware` is not `self-aware` (B1 keeps both readings only where a line broke)
    assert absent(SELF, para(page))
