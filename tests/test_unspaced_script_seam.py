"""SD:105/449: each letter of an unspaced script is its own cell, and the seam between two unspaced scripts is
no word boundary: a Thai, Lao, Khmer or Myanmar letter is found after a Han, kana or Hangul one as they are
found after each other. Beside a spaced script's letter or a sign the phrase-script letter is still an
insertion (grid1 L2)."""
import pytest

from omni_parse_bench import chain


def _found(gold, page, point):
    out = chain.tokens_of_output(f"<p>{page}</p>")
    return bool(chain.windows(chain.tokens_of_gold(gold), out, point, 0))


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("化", "理化"),  # Han after Han
        ("あ", "理あ"),  # kana after Han
        ("한", "理한"),  # Hangul after Han
        ("ไ", "一ไ"),  # Thai after Han
        ("ไทย", "一ไทย"),
        ("កេ", "一កេ"),  # Khmer after Han
        ("ไทย", "あไทย"),  # Thai after kana
        ("ไทย", "한ไทย"),  # Thai after Hangul
        ("ไทย", "กไทย"),  # Thai after Thai
        ("ไทย", "あ ไทย"),  # after a space, as before
    ],
)
def test_a_letter_is_found_across_a_seam_between_unspaced_scripts(gold, page, point):
    assert _found(gold, page, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("ព្", "Bព្"),  # the grid1 L2 pins: after a Latin letter
        ("ព្", "-ព្"),  # after a sign
        ("ไทย", "5ไทย"),  # after a digit
    ],
)
def test_a_phrase_script_after_a_spaced_script_character_is_still_no_window_start(gold, page, point):
    assert not _found(gold, page, point)
