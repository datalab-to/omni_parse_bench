"""1117 10:25 (C11 family): a blank on the INNER side of a bracket (right after ( [ { or right before ) ] })
is typographic: free at Cased and Words, one edit at Text, both directions. An OUTER-side blank stays an
ordinary space (priced as before)."""

import pytest

from omni_parse_bench import chain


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


def test_a_multi_line_label_with_math_is_free():
    for point in ("Text", "Cased", "Words"):
        assert least("All Patients (n = 176)", "All<br>Patients<br>($n = 176$)", point, top=0) == 0


@pytest.mark.parametrize(
    "gold, out, cost",
    [("Agona ( n = 14)", "Agona (n = 14)", 0), ("[ 44 ]", "[44]", 2), ("x ( y )", "x (y)", 0)],
# SD = ~/git/.hv/1117-opus-opb-overseer/rewrite/spec_decisions_v15.md (line numbers of the 1.10.0 rulings)
    # SP-W (SD:658-662): a blank beside a round bracket is free at Text too; a Mark `[44]` keeps its two
)
def test_an_inner_blank_costs_at_text_what_sp_w_prices(gold, out, cost):
    assert least(gold, out, "Text") == cost
    assert least(out, gold, "Text") == cost
