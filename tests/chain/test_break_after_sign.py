"""A break between a sign and its number is the one blank the gold writes there (T7): `− 0.687` over
`−<br>0.687` and `<p>−</p><p>0.687</p>`, in a table cell too. The blank of SS1 still costs one: the gold
`−0.687` with no blank fails against the split at budget 0."""

import pytest

from omni_parse_bench import chain

BREAKS = [
    "<p>{s}<br>{n}</p>",
    "<p>{s}</p><p>{n}</p>",
    "<div>{s}</div><div>{n}</div>",
    "<ul><li>{s}</li><li>{n}</li></ul>",
]


def found(gold, page, k=0, cell=False):
    return chain.match(
        chain.tokens_of_gold(gold, in_cell=cell),
        chain.tokens_of_output(page, in_cell=cell),
        "Words",
        k,
    )


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize("shape", BREAKS)
@pytest.mark.parametrize(("sign", "num"), [("−", "0.687"), ("+", "5"), ("±", "2.5"), ("−", "12")])
def test_a_break_after_a_sign_is_the_gold_blank(sign, num, shape, cell):
    assert found(f"{sign} {num}", shape.format(s=sign, n=num), cell=cell)


@pytest.mark.parametrize("shape", BREAKS)
@pytest.mark.parametrize("sign", ["-", "–"])
def test_a_hyphen_is_a_sign_in_a_cell(sign, shape):
    assert found(f"{sign} 0.40", shape.format(s=sign, n="0.40"), cell=True)


@pytest.mark.parametrize("shape", BREAKS)
@pytest.mark.parametrize("sign", ["-", "–"])
def test_a_hyphen_in_text_stays_a_dash_with_a_blank(sign, shape):
    assert found(f"{sign} 5", shape.format(s=sign, n="5"))


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize("shape", BREAKS)
def test_a_gold_with_no_blank_costs_the_blank(shape, cell):
    page = shape.format(s="−", n="0.687")
    assert not found("−0.687", page, cell=cell)
    # SS1: the blank between a sign and its number costs one, as `− 0.687` against `−0.687` does
    assert found("−0.687", page, 1, cell)
    assert not found("−0.687", "<p>− 0.687</p>", 0, cell)


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize(
    "page",
    ["<p>−<br>0.688</p>", "<p>+<br>0.687</p>", "<p>0.687</p>", "<p>−</p><p>0.68</p>"],
)
def test_another_number_or_sign_fails(page, cell):
    assert not found("− 0.687", page, cell=cell)


@pytest.mark.parametrize(
    ("gold", "page"),
    [("+", "<p>+</p><p>12</p>"), ("−", "<p>−</p><p>0.687</p>"), ("-", "<p>-</p><p>5</p>")],
)
def test_the_join_is_add_only(gold, page):
    # a sign alone is still found beside the number that the join takes: the plain reading is always read
    assert found(gold, page)
    assert found(gold, page, cell=True)
