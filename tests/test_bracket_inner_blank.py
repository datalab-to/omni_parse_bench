"""1117 10:25 (C11 family): a blank on the INNER side of a bracket (right after ( [ { or right before ) ] })
is typographic: free at Cased and Words, one edit at Text, both directions. An OUTER-side blank stays an
ordinary space (priced as before)."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold: str, out: str, point: str, top: int = 3):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


PAIRS = [
    ("Agona ( n = 14)", "Agona (n = 14)"),
    ("[ 44 ]", "[44]"),
    ("x ( y )", "x (y)"),
    ("Agona (n = 14)", "Agona ( n = 14)"),
    ("{ a }", "{a}"),
    ("Agona ($n = 14$)", "Agona ( $n = 14$ )"),
    ("($n=45$)", "( $n=45$ )"),
    ("Agona (n = 14 )", "Agona (n = 14)"),
    ("f { x } g", "f {x} g"),
]


@pytest.mark.parametrize("gold, out", PAIRS)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_inner_blank_is_free_from_cased_on(gold, out, point):
    assert least(gold, out, point) == 0
    assert least(out, gold, point) == 0


@pytest.mark.parametrize(
    "gold, out, cost",
    [("Agona ( n = 14)", "Agona (n = 14)", 1), ("[ 44 ]", "[44]", 2), ("x ( y )", "x (y)", 2)],
)
def test_an_inner_blank_costs_one_edit_each_at_text(gold, out, cost):
    assert least(gold, out, "Text") == cost
    assert least(out, gold, "Text") == cost


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_outer_blank_costs(point):
    assert least("Agona(n)", "Agona (n)", point, top=0) is None
    assert least(")x", ") x", point, top=0) is None


def test_a_multi_line_label_with_math_is_free():
    for point in ("Text", "Cased", "Words"):
        assert least("All Patients (n = 176)", "All<br>Patients<br>($n = 176$)", point, top=0) == 0


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Agona (n = 14)", "Agona(n = 14)"),
        ("x (5) y", "x (5)y"),
        ("x (5)y", "x (5) y"),
        ("Agona(n = 14)", "Agona (n = 14)"),
    ],
)
def test_an_outer_blank_fails_at_words_k0_and_passes_with_one_edit(gold, out):
    """1117 red team (suite 1491)."""
    assert least(gold, out, "Words", top=0) is None
    assert least(gold, out, "Words") == 1


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_single_inner_blank_is_free_and_costs_one_at_text(point):
    assert least("Agona ( n = 14)", "Agona (n = 14)", point, top=0) == 0
    assert least("Agona ( n = 14)", "Agona (n = 14)", "Text", top=0) is None
    assert least("Agona ( n = 14)", "Agona (n = 14)", "Text") == 1
