"""A paragraph, list item or other block break between two numbers matches the gold's blank, as a `<br>`
and a source newline do (the law of `break_free`: a break always matches a gold space)."""

import pytest

from omni_parse_bench import chain


def found(gold, page, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), "Words", k)


@pytest.mark.parametrize(
    "page",
    [
        "<p>AB 12</p><p>14 CD</p>",
        "<p>AB 12<br>14 CD</p>",
        "<p>AB 12\n14 CD</p>",
        "<ul><li>AB 12</li><li>14 CD</li></ul>",
        "<div>AB 12</div><div>14 CD</div>",
        "<p>AB 12 14 CD</p>",
    ],
)
def test_a_break_between_two_numbers_is_the_gold_blank(page):
    assert found("AB 12 14 CD", page)


def test_the_real_case():
    page = "<p>EC-87/NAT.12</p><p>14 March 2018</p><p>ENGLISH only</p>"
    assert found("EC-87/NAT.12 14 March 2018 ENGLISH only", page)


@pytest.mark.parametrize(
    "page",
    ["<p>AB 12</p><p>14 CD</p>", "<p>AB 12<br>14 CD</p>", "<ul><li>AB 12</li><li>14 CD</li></ul>"],
)
def test_a_gold_without_a_blank_is_not_met_by_a_break(page):
    assert not found("AB 1214 CD", page)


@pytest.mark.parametrize(
    "page",
    ["<p>AB 12</p><p>15 CD</p>", "<p>AB 13</p><p>14 CD</p>", "<p>AB 12</p><p>1 CD</p>"],
)
def test_a_changed_digit_still_fails(page):
    assert not found("AB 12 14 CD", page)


def test_a_break_before_a_unit_stays_as_pinned():
    assert not found("10 kg", "<p>10</p><p>kg</p>")
    assert not found("10 kg", "<p>10<br>kg</p>")


@pytest.mark.parametrize("page", ["<p>12</p><p>500</p>", "<p>Page 12</p><p>500 items</p>"])
def test_a_break_does_not_join_one_grouped_number(page):
    assert not found("12 500", page)


@pytest.mark.parametrize("page", ["<p>12<br>500</p>", "<p>12\n500</p>"])
def test_a_line_break_still_does(page):
    assert found("12 500", page)
