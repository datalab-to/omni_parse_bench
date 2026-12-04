"""A cell boundary or a block break between a currency sign and its number is the gold's blank, as the break
between two numbers is (M305): `$ 422,091` is found in `<td>$</td><td>422,091</td>` and in
`<p>$</p><p>422,091</p>`. A gold with no blank there, another number and another currency still fail."""

import pytest

from omni_parse_bench import chain

SPLITS = [
    "<table><tr><td>{s}</td><td>{n}</td></tr></table>",
    "<p>{s}</p><p>{n}</p>",
    "<div>{s}</div><div>{n}</div>",
    "<ul><li>{s}</li><li>{n}</li></ul>",
]


def found(gold, page, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), "Words", k)


@pytest.mark.parametrize("shape", SPLITS)
@pytest.mark.parametrize("sign", ["$", "€", "£", "¥"])
def test_a_break_between_the_sign_and_its_number_is_the_gold_blank(shape, sign):
    assert found(f"{sign} 422,091", shape.format(s=sign, n="422,091"))
    assert found(f"{sign} 422,091", "<p>Total</p>" + shape.format(s=sign, n="422,091") + "<p>x</p>")


def test_the_break_may_have_words_around_it():
    row = "<table><tr><td>Total</td><td>$</td><td>422,091</td><td>x</td></tr></table>"
    assert found("Total $ 422,091 x", row)
    assert found("Total $ 422,091 x", "<p>Total $</p><p>422,091 x</p>")


def test_the_real_case_four_amounts_in_a_row():
    row = "".join(f"<td>$</td><td>{n}</td>" for n in ("422,091", "413,590", "429,180", "406,998"))
    assert found("$ 422,091 $ 413,590 $ 429,180 $ 406,998", f"<table><tr>{row}</tr></table>")


@pytest.mark.parametrize("shape", SPLITS)
def test_a_gold_with_no_blank_is_not_met_by_a_break(shape):
    assert not found("$422,091", shape.format(s="$", n="422,091"))


@pytest.mark.parametrize("shape", SPLITS)
def test_another_number_or_another_currency_fails(shape):
    assert not found("$ 422,091", shape.format(s="$", n="422,092"))
    assert not found("$ 422,091", shape.format(s="€", n="422,091"))
    assert not found("€ 422,091", shape.format(s="$", n="422,091"))


def test_the_page_written_in_one_string_is_unchanged():
    assert found("$ 422,091", "<p>$ 422,091</p>")
    assert found("$422,091", "<p>$ 422,091</p>")
    assert found("$422,091", "<p>$422,091</p>")


def test_a_br_is_no_such_break():
    assert not found("$ 422,091", "<p>$<br>422,091</p>")


def test_a_break_before_a_signed_number_or_a_word_is_no_currency_prefix():
    assert not found("$ -5", "<p>$</p><p>5</p>")
    assert not found("$ 5", "<p>$</p><p>five</p>")
