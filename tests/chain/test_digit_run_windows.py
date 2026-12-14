"""A number is never merged with the next one by deleting what separates them: `5: 5` does not match the
page's `55: 5` at any budget, as `5, 5` does not."""

import pytest

from omni_parse_bench import chain


def _match(gold, page, k, point):
    out = chain.tokens_of_output(f"<p>{page}</p>")
    return bool(chain.windows(chain.tokens_of_gold(gold), out, point, k))


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("0: 0", "00: 0"),
        ("5: 5", "55: 5"),
        ("5; 5", "55; 5"),
        ("5: 7", "55: 7"),
        ("5, 5", "55, 5"),
        ("5, 5", "55, 5"),
    ],
)
def test_a_separator_between_equal_numbers_is_not_deleted_to_merge_them(gold, page, k, point):
    assert not _match(gold, page, k, point)


@pytest.mark.parametrize("sep", [":", ";", ","])
def test_the_same_numbers_still_match_themselves(sep):
    assert _match(f"5{sep} 5", f"5{sep} 5", 0, "Text")


@pytest.mark.parametrize("k", [1, 2])
def test_a_window_never_starts_inside_a_digit_run(k):
    out = chain.tokens_of_output("<p>55: 5</p>")
    for w in chain.windows(chain.tokens_of_gold("a: 5"), out, "Text", k):
        # a window that starts at the page's number starts at its first digit, or after it
        assert w.first != 0 or w.lo == 0
