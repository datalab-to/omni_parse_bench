"""A root, a bar and a fraction written as math read as the glyphs a gold writes them with.
`\\sqrt{x}` is `√x`, `\\sqrt[3]{x}` is `∛x` (`[4]`: `∜`), a bar over one letter (`\\bar{x}`, `\\bar x`,
`\\overline{x}`) is the letter with U+0304, MathML `<msqrt>` is `√` and `<mfrac>` is `a/b`. A root of more
than one symbol keeps its brackets (`√(x+1)`), as a bar over more than one letter keeps its bar."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point="Words", k=0):
    return bool(chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k))


@pytest.mark.parametrize(
    "gold,tex",
    [
        ("√x", r"\sqrt{x}"),
        ("√x", r"\sqrt x"),
        ("√2", r"\sqrt{2}"),
        ("∛x", r"\sqrt[3]{x}"),
        ("∜x", r"\sqrt[4]{x}"),
        ("x̄", r"\bar{x}"),
        ("x̄", r"\bar x"),
        ("x̄", r"\overline{x}"),
        ("x̂", r"\hat{x}"),
        ("ȳ", r"\bar{y}"),
    ],
)
@pytest.mark.parametrize("wrap", ["<p>a ${}$ b</p>", "<p>a \\({}\\) b</p>"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_root_or_bar_in_math_is_its_glyph(gold, tex, wrap, point):
    assert at(f"a {gold} b", wrap.replace("{}", tex), point)


@pytest.mark.parametrize(
    "gold,out",
    [
        ("√x", "<p><math><msqrt><mi>x</mi></msqrt></math></p>"),
        ("√2", "<p><math><msqrt><mn>2</mn></msqrt></math></p>"),
        ("a/b", "<p><math><mfrac><mi>a</mi><mi>b</mi></mfrac></math></p>"),
    ],
)
def test_mathml_roots_and_fractions_read_as_glyphs(gold, out):
    assert at(gold, out)


@pytest.mark.parametrize(
    "gold,tex",
    [
        ("√x", r"\sqrt{y}"),
        ("∛x", r"\sqrt{x}"),
        ("√x", r"\sqrt[3]{x}"),
        ("x̄", r"\hat{x}"),
        ("x̄", r"\bar{y}"),
        ("√x", r"x"),
    ],
)
def test_a_different_root_or_bar_still_fails(gold, tex):
    assert not at(f"a {gold} b", f"<p>a ${tex}$ b</p>")


def test_a_root_of_a_sum_keeps_its_brackets():
    assert at("√(x+1)", "<p>$\\sqrt{x+1}$</p>")
    assert not at("√x+1", "<p>$\\sqrt{x+1}$</p>")


def test_spaced_katex_in_a_cell_is_the_plain_text():
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import table_cells as TCm

    for tex, gold in [
        (r"$\mathrm { m } ^ { 2 }$", "m²"),
        (r"$\mathrm { k g } \cdot \mathrm { m } ^ { - 3 }$", "kg·m⁻³"),
    ]:
        v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{tex}</td><td>7</td></tr></table>")
        assert TCm.table_cell(TCm.TableCell(gold, {"right": "7"}, 0), v)[0]
