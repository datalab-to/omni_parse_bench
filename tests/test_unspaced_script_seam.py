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


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("mark", ["<sup>1</sup>", "[1]", "<sup>*</sup>"])
@pytest.mark.parametrize("gold", ["ยกเว้น", "ຫຼື", "ទាំង", "税金"])
def test_a_leading_mark_glued_to_an_unspaced_script_does_not_block_the_window(gold, mark, point):
    # Q:182: an output-only Mark is free at Cased and Words, and a Mark is no spaced-script letter for the
    # seam rule (SD:105/449)
    assert _found(gold, f"{mark}{gold}", point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("raised", ["<sup>a</sup>", "<sup>st</sup>", "<sub>a</sub>"])
def test_a_raised_or_lowered_letter_run_before_a_phrase_script_is_a_mark_and_does_not_block_it(raised, point):
    # SD:466 (09:25) / SD:612: a raised run with no digit keeps its Mark role wherever it stands, and an
    # unmatched output-only Mark is free (Q:182); only a spaced-script letter or a sign blocks (SD:105/449)
    assert _found("ยกเว้น", f"{raised}ยกเว้น", point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_plain_spaced_script_letter_glued_before_a_phrase_script_still_blocks_it(point):
    assert not _found("ยกเว้น", "aยกเว้น", point) and not _found("ยกเว้น", "Bยกเว้น", point)
