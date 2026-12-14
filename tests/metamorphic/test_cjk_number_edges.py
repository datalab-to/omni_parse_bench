"""Relations of a number beside a Han, kana or Hangul character (M381, M382): those scripts have no
spaces, so such a
character bounds a number as a space would, and a Latin letter glued to a number still does not."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, NUMBER, every_real_test, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard

NUMBERS = st.sampled_from(["1.115", "5795", "12.5", "0.36", "2023", "47", "3,456"])
BEFORE = st.sampled_from(["市场", "の", "한", "第", "約"])
AFTER = st.sampled_from(["亿美元", "万", "千", "円", "원", "个", "年", "人"])
SPACES = st.sampled_from(["", " "])


def page(before: str, number: str, after: str, sp1: str, sp2: str) -> str:
    return f"<p>{before}{sp1}{number}{sp2}{after}</p>"


@relation(
    HOLDS,
    domain="7 numbers, 5 characters before, 8 after (a magnitude, a unit, a counter), a space or none "
    "on each side",
    pool=None,
)
@given(NUMBERS, BEFORE, AFTER, SPACES, SPACES)
def test_a_space_between_a_cjk_character_and_a_number_never_changes_the_verdict(
    number, before, after, sp1, sp2
):
    """A number test passes a page that writes its number beside Han, kana or Hangul characters with
    or without a space on
    either side, exactly when it passes the page that writes the spaces. [M381]
    Why it matters for a score: Chinese, Japanese and Korean text has no spaces, so
    `市场1.115亿美元` and `市场 1.115 亿美元` hold the same number."""
    test = text_claims.Present(text_claims.Number(number))
    spaced = passes(test, page(before, number, after, " ", " "))
    assert spaced
    assert passes(test, page(before, number, after, sp1, sp2)), page(before, number, after, sp1, sp2)


@relation(
    HOLDS,
    domain="7 numbers with a digit changed or glued, a Latin letter glued to the number, a CJK character "
    "on the other side",
    pool=None,
)
@given(NUMBERS, BEFORE, AFTER, SPACES, st.sampled_from("abAxRT"), st.integers(0, 5))
def test_a_latin_letter_glued_to_a_number_still_does_not_bound_it(number, before, after, sp, letter, at):
    """The same test fails a page that writes another number (a digit changed, or one more digit
    glued) beside CJK
    characters, with or without spaces, and a Latin letter glued to the number (`RT5795A`) still
    makes it one word. [M382]
    Why it matters for a score: a CJK neighbour bounds a number, a letter does not, and a wrong
    number is wrong either way."""
    test = text_claims.Present(text_claims.Number(number))
    digits = [i for i, c in enumerate(number) if c.isdigit()]
    i = digits[at % len(digits)]
    wrong = number[:i] + str((int(number[i]) + 1) % 10) + number[i + 1 :]
    assert not passes(test, page(before, wrong, after, sp, sp))
    assert not passes(test, page(before, number + "7", after, sp, sp))
    assert not passes(test, f"<p>{before}{sp}{letter}{number}{letter}{sp}{after}</p>")
    assert not passes(test, f"<p>{letter}{number}</p>")


@every_real_test(
    {"M381": "number", "M382": "number"},
    note="every real number test passes its answer written beside CJK characters with or without spaces, "
    "and fails with a digit changed",
)
def test_every_real_number_ignores_a_space_beside_a_cjk_character():
    """Every real number test passes its answer page when the number stands between CJK characters,
    spaced or glued,
    whenever it passes the page that writes the number alone, and fails it with one digit changed.
    [M381, M382]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(NUMBER):
        number = t.params.content.number
        if not number.isdigit() and not number.replace(".", "", 1).isdigit():
            continue
        if not passes(t.params, f"<p>Value {number} here</p>"):
            continue
        for sp in ("", " "):
            if not passes(t.params, page("市场", number, "亿美元", sp, sp)):
                bad.append(t.id + f" (space {sp!r})")
        wrong = number[:-1] + str((int(number[-1]) + 1) % 10)
        if passes(t.params, page("市场", wrong, "亿美元", "", "")):
            bad.append(t.id + " (wrong)")
    assert not bad, f"{len(bad)} number tests read CJK neighbours wrongly: {bad[:6]}"
