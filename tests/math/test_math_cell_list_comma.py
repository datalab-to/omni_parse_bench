"""A number list inside brackets written as math (`$(1,1) = 2$`) is read as the same list as plain text:
the comma is a list comma, so a gold written `(1,1) = 2` or `(1, 1) = 2` is found in it
(docs/scoring/reader.md,
`math_spans`: math is compared as the text it renders; docs/scoring/chain.md: a list comma in a bracket)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "gold,page",
    [
        ("(1,1) = 2", "$(1,1) = 2$"),
        ("(1,2) = 2", "$(1,2) = 2$"),
        ("(1, 1) = 2", "$(1, 1) = 2$"),
        ("(1,1) = 2", "\\((1,1) = 2\\)"),
        ("f(1,1) = 2", "$f(1,1) = 2$"),
        ("(1,2,3) = 6", "$(1,2,3) = 6$"),
        ("see (1,1) = 2 here", "see $(1,1) = 2$ here"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_a_list_in_brackets_written_as_math_is_found_by_the_plain_gold(gold, page, k):
    assert present(gold, page, k)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("(1,1) = 3", "$(1,1) = 2$"),  # a changed digit still fails
        ("(1,1) = 2", "$(1,2) = 2$"),
    ],
)
def test_a_changed_digit_in_the_math_list_still_fails(gold, page):
    assert not present(gold, page, 0)


def test_a_grouped_number_in_brackets_is_not_a_list():
    assert present("(1,240) = 2", "$(1,240) = 2$", 0)
    assert not present("(1,241) = 2", "$(1,240) = 2$", 0)
