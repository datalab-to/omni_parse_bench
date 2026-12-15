"""No Greek or Cyrillic letter folds to a Latin look-alike (kappa retired 2026-12-14)."""

import pytest

from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, page: str, k: int = 0) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


# Retired: Hunter 2026-12-14 (no cross-script lookalike fold) — kappa included unconditionally.
OTHERS = list(zip("κονρι", "kovpi", strict=True)) + list(zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX", strict=True))


@pytest.mark.parametrize("letter, latin", OTHERS)
def test_every_greek_letter_stays_greek_in_a_latin_word(letter, latin):
    """No Greek letter is read as a Latin letter: `κ` is not `k`, `ρ` is not `p`, Greek capital Nu is not
    `N`."""
    assert not found(f"a{latin}b", f"a{letter}b")
    assert not found(f"a{letter}b", f"a{latin}b")


@pytest.mark.parametrize("word", ["κοινο", "ΝΟΡ", "Στρας", "ΑΒ"])
def test_an_all_greek_word_is_untouched(word):
    assert fold.fold(word) == word.lower()


def test_cyrillic_is_not_greek():
    assert not found("Sop", "Sор")  # Cyrillic о and р


def test_accents_and_other_letters_stay():
    assert not found("aoB", "aόB")  # an accented omicron is another letter
    assert fold.fold("aσb") == "aσb"
