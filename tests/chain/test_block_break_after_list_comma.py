"""A block break after a list comma, semicolon or colon between two numbers is the blank of the gold's `1, 2`
(N4), as a `<br>` already was: the law of `break_free`, a break always matches a gold space."""

import pytest

from omni_parse_bench import chain


def found(gold, page, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), "Words", k)


@pytest.mark.parametrize("sep", [",", ";", ":"])
@pytest.mark.parametrize(
    "shape",
    [
        "<p>1{s}</p><p>2</p>",
        "<div>1{s}</div><div>2</div>",
        "<ul><li>1{s}</li><li>2</li></ul>",
        "<p>1{s}<br>2</p>",
        "<p>1{s}\n2</p>",
        "<table><tr><td>1{s}</td><td>2</td></tr></table>",
    ],
)
def test_a_break_after_a_list_separator_is_the_gold_blank(sep, shape):
    assert found(f"1{sep} 2", shape.format(s=sep))


@pytest.mark.parametrize(
    ("gold", "page"),
    [
        ("1.5, 2.5", "<p>1.5,</p><p>2.5</p>"),
        ("x 1, 2", "<p>x 1,</p><p>2</p>"),
        ("85: 1851-6.", "<p>85:</p><p>1851-6.</p>"),
        ("12 14", "<p>12</p><p>14</p>"),
        ("a, b", "<p>a,</p><p>b</p>"),
    ],
)
def test_the_neighbours_still_pass(gold, page):
    assert found(gold, page)


@pytest.mark.parametrize("sep", [","])
def test_a_gold_with_no_blank_is_not_met_by_the_split(sep):
    page = f"<p>1{sep}</p><p>2</p>"
    assert not found(f"1{sep}2", page)
    # as with a `<br>`: the blank after a separator between digits is exact
    assert not found(f"1{sep}2", f"<p>1{sep}<br>2</p>")


def test_the_blank_after_a_colon_is_free_so_the_split_meets_a_gold_without_it():
    # M329: as after a `;`, the blank after a colon between numbers is free
    assert found("1:2", "<p>1:</p><p>2</p>")
    assert found("1:2", "<p>1:<br>2</p>")


def test_the_blank_after_a_semicolon_is_free_as_with_a_br():
    # N3: `1;2` and `1; 2` are one, whatever breaks the line there
    for page in ("<p>1;<br>2</p>", "<p>1;</p><p>2</p>", "<p>1; 2</p>"):
        assert found("1;2", page), page


@pytest.mark.parametrize("page", ["<p>1,</p><p>3</p>", "<p>0,</p><p>2</p>", "<p>1;</p><p>2</p>"])
def test_a_changed_digit_or_separator_fails(page):
    assert not found("1, 2", page)


@pytest.mark.parametrize(
    ("gold", "page", "ok"),
    [
        ("48: 105-9.", "48:105-9.", True),
        ("48:105-9.", "48: 105-9.", True),
        ("1: 2", "1:2", True),
        ("1:2", "1: 2", True),
        ("12:30", "12: 30", False),
        ("12: 30", "12:30", False),
        ("12:30:45", "12:30: 45", False),
        ("1:2", "1: 3", False),
        ("1,2", "1, 2", False),
    ],
)
def test_the_blank_after_a_colon_is_free_but_a_time_is_one_quantity(gold, page, ok):
    assert found(gold, f"<p>{page}</p>") is ok
