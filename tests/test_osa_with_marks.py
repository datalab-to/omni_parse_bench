"""An adjacent swap costs one edit (OSA, Q:89/Q:91) also when the claim holds a numeric Mark: the Mark pricing
sees the same cost as the search that found the window."""
import pytest

from omni_parse_bench import chain


def _found(gold, page, k, point="Words"):
    out = chain.tokens_of_output(f"<p>{page}</p>")
    return bool(chain.windows(chain.tokens_of_gold(gold), out, point, k))


@pytest.mark.parametrize("point", ["Words"])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("ab [1]", "ba [1]"),
        ("Greater x [1]", "Gerater x [1]"),
        ("[1] ab", "[1] ba"),
        ("ab x", "ba x"),  # no Mark: the control that always held
        ("a ab [1] c", "a ba [1] c"),
    ],
)
def test_an_adjacent_swap_costs_one_edit_beside_a_mark(gold, page, point):
    assert not _found(gold, page, 0, point)
    assert _found(gold, page, 1, point)


@pytest.mark.parametrize("point", ["Words"])
@pytest.mark.parametrize(
    "gold, page, k",
    [
        ("a [1] b", "b [1] a", 1),  # a swap across a Mark is not one: the Mark stays between the words
        ("ab [1] cd", "ab cd [1]", 1),
        ("ab [1]", "ba [2]", 1),  # a swap is one edit, but another Mark's text is never free
    ],
)
def test_a_swap_across_or_a_changed_mark_is_not_free(gold, page, k, point):
    assert not _found(gold, page, k, point)
