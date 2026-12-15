"""A page of symbols inside one math span costs time in proportion to its size (no per-character work over
the whole span, no per-cell scan of a long token): doubling the page at most about doubles the time."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import text_claims
from support.timing import least_cpu

FORMS = {
    "carets": lambda n: "$" + "^2" * n + "$",
    "nested-braced-carets": lambda n: "$" + "^{x" * n + "1" + "}" * n + "$",
}


def took(form: str, n: int, **how) -> float:
    page = f"<p>{FORMS[form](n)}</p>"
    return least_cpu(lambda: text_claims.found(text_claims.Text("a b", 0), views.html(page)), **how)


@pytest.mark.parametrize("form,n", [("carets", 4000), ("nested-braced-carets", 2000)])
def test_doubling_a_symbol_dense_math_span_about_doubles_the_time(form, n):
    small = took(form, n, enough=0.05)
    limit = 2.8 * max(small, 0.05)
    large = took(form, 2 * n, enough=limit, far=10 * limit)
    # a quadratic path gives 4x; 2.8x leaves room for allocation noise on a loaded machine
    assert large < limit, (form, small, large)


def test_a_caret_page_scored_with_every_kind_of_test_costs_in_proportion_to_its_size():
    """The scorer's own entry (all the tests of a page: present, absent, page_near_empty) over
    `$x^2^2...$`: the
    literal-math edges and the raised-digit pass once rescanned the run for each cell (4x the
    page cost 15x)."""
    import json
    import tempfile

    from omni_parse_bench.scorers.unit_tests import compare, unit_tests
    from omni_parse_bench.scorers.unit_tests import tests as T

    tests = [
        {
            "id": f"t{i}",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": tx, "max_diffs": 0}},
            "settings": {},
        }
        for i, tx in enumerate(["hello world sample", "tail"])
    ]
    tests.append(
        {
            "id": "near",
            "test_type": "page_near_empty",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {},
            "settings": {"max_chars": 5},
        }
    )
    path = tempfile.mkdtemp() + "/page.json"
    json.dump({"tests": tests}, open(path, "w"))
    parsed = T.read(path)

    def took(n, **how):
        pred = unit_tests.UnitTests().prediction(
            {"pages": [{"html": "<p>hello world sample $x" + "^2" * n + "$</p>"}]}
        )
        return least_cpu(lambda: compare.score(pred, parsed), **how)

    small = took(2000, enough=0.05)
    limit = 8 * max(small, 0.05)
    large = took(8000, enough=limit, far=10 * limit)
    assert large < limit, (small, large)  # 4x the page: quadratic is 16x, linear 4x
