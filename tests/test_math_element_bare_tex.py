"""1350 item B: a `<math>` element whose text is bare TeX (no MathML children, no annotation) reads as the `$..$` form inside its line: 'Shots for 3σ' is found in `Shots for 3<math>\\sigma</math>`
(rulings 08:37, 09:10(c): math-form agnostic). A `<math>` holding a MathML child tree stays as it was. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def eq(gold, page, point="Text"):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


PAIRS = [
    ("Shots for 3σ", "<p>Shots for 3<math>\\sigma</math></p>"),
    ("Shots for 3σ", "<p>Shots for 3$\\sigma$</p>"),
    ("83.8 ± 20.0", "<p>83.8 <math>\\pm</math> 20.0</p>"),
    ("83.8 ± 20.0", "<p>83.8 $\\pm$ 20.0</p>"),
]


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, page", PAIRS)
def test_bare_tex_in_a_math_element_reads_like_the_dollar_form(gold, page, point):
    assert eq(gold, page, point)


def test_a_math_element_with_a_mathml_child_tree_stays_a_block_of_its_own():
    from omni_parse_bench import reader

    doc = reader.read("<p>Shots for 3<math><mi>σ</mi></math></p>")
    assert [b.kind for b in doc.blocks] == ["text", "math"]
