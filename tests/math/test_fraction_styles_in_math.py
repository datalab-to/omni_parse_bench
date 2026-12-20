"""LaTeX `\\dfrac`, `\\tfrac`, and `\\cfrac` command folding inside math spans."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views


@pytest.mark.parametrize("style", ["dfrac", "tfrac", "cfrac"])
def test_a_fraction_style_folds_as_a_frac(style):
    assert chain.fold_text(rf"$\{style}{{1}}{{2}}$") == chain.fold_text(r"$\frac{1}{2}$") == "1/2"
    assert chain.fold_text(views.text(f"<td>12$\\{style}{{1}}{{2}}$</td>")) == "12 1/2"


def test_a_fraction_style_keeps_its_numerator_and_denominator_apart():
    assert chain.fold_text(r"$\dfrac{1}{23}$") != chain.fold_text(r"$\dfrac{12}{3}$")


@pytest.mark.parametrize("alignment", ["l", "r"])
def test_an_aligned_cfrac_folds_as_a_frac(alignment):
    assert chain.fold_text(rf"$\cfrac[{alignment}]{{1}}{{2}}$") == chain.fold_text(r"$\frac{1}{2}$") == "1/2"


@pytest.mark.parametrize("alignment", ["l", "r"])
def test_an_aligned_cfrac_keeps_its_numerator_and_denominator_apart(alignment):
    assert chain.fold_text(rf"$\cfrac[{alignment}]{{1}}{{23}}$") != chain.fold_text(
        rf"$\cfrac[{alignment}]{{12}}{{3}}$"
    )
