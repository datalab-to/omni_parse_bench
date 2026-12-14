"""A footnote mark written as TeX renders as the raised mark and equals it: `cancer$^{\\S}$`,
`$cancer^{\\P}$`,
`\\( ^{\\dagger} \\)` and `$^{\\ddagger}$` are `cancer<sup>§</sup>`, `<sup>¶</sup>`, `<sup>†</sup>`,
`<sup>‡</sup>`.
A mark that is not raised in running math stays a symbol; a different mark fails."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "mark,forms",
    [
        ("†", ["$^{\\dagger}$", "\\( ^{\\dagger} \\)", "$^\\dagger$", "$^{†}$", "<sup>†</sup>"]),
        ("‡", ["$^{\\ddagger}$", "$^{\\ddag}$", "$^{‡}$", "<sup>‡</sup>"]),
        ("§", ["$^{\\S}$", "\\(^{\\S}\\)", "$^\\S$", "<sup>§</sup>"]),
        ("¶", ["$^{\\P}$", "\\(^{\\P}\\)", "<sup>¶</sup>"]),
    ],
)
@pytest.mark.parametrize("point_k", [0, 1])
def test_a_tex_raised_mark_is_the_mark(mark, forms, point_k):
    for form in forms:
        assert present(f"History of cancer{mark}", f"History of cancer{form} next", point_k), form
    assert present(f"History of cancer{mark}", f"History of $cancer^{{{mark}}}$ next", point_k)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("History of cancer†", "History of cancer$^{\\ddagger}$"),
        ("History of cancer§", "History of cancer$^{\\P}$"),
        ("History of cancer‡", "History of cancer$^{\\S}$"),
    ],
)
def test_a_different_mark_fails(gold, page):
    assert not present(gold, page)


def test_a_symbol_in_running_math_is_not_a_raised_mark():
    assert not present("cancer§", "cancer and $x^{2}$ $a \\S b$")
