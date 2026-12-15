"""N4a: a degenerate test is a load error. A text claim whose budget k reaches the cost of deleting
the whole claim
(in the chain's edit units: a blank costs nothing) is passed by any output, so the loader refuses
it; a claim holding a
Quantity, a digit of a word or any exact cell is never degenerate (rule N4/N4a)."""

import pytest

from omni_parse_bench.scorers.unit_tests import tests as gold


def load(text: str, k: int) -> tuple[gold.Test, ...]:
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": text, "max_diffs": k}},
                    "settings": {},
                }
            ]
        },
    )


@pytest.mark.parametrize(
    "text, k", [("①", 1), ("A①", 2), ("x y", 3), ("a b c", 5), ("ab", 2)]
)  # SP: deleting the whole claim also costs its gold spaces (W4+SP): x y = 2+1, a b c = 3+2
def test_a_budget_that_reaches_the_cost_of_the_whole_claim_is_a_load_error(text, k):
    with pytest.raises(ValueError, match="max_diffs"):
        load(text, k)


@pytest.mark.parametrize(
    "text, k",
    [
        ("①", 0),
        ("A①", 1),
        ("x y", 1),
        ("a b c", 2),
        ("ab", 1),
        ("pay 10 now", 2),
        ("FY2023", 3),
        ("USD 5", 4),
        ("5 mg", 3),
    ],
)
def test_a_budget_below_the_cost_of_the_claim_or_a_claim_with_a_quantity_loads(text, k):
    assert load(text, k)


# a gold numeric citation Mark is protected like digits: deleting it is no edit, so a claim holding
# one has no deletion cost
@pytest.mark.parametrize(
    "claim", ["[25]", "[28]", "[2]", "[1,2]", "[12] [12]", "x [25]", "[25] a", "25", "(25)", "[25.1]"]
)
def test_a_claim_with_a_numeric_citation_mark_is_never_deleted(claim):
    from omni_parse_bench import chain

    assert chain.claim_cost(claim) is None, claim


@pytest.mark.parametrize("text", ["[25]", "[28]"])
def test_a_present_claim_that_is_a_numeric_citation_mark_loads_at_budget_zero_and_one(text):
    assert load(text, 0) and load(text, 1)


def test_a_page_of_braces_nested_49000_deep_is_stopped_before_any_reading():
    """The brace-depth scan is one linear pass over the raw text: `$^{x^{x...1}}$` 49,000 deep is
    degenerate in
    well under a second and a few MB, where reading it cost 39 CPU seconds and 827 MB."""
    import time
    import tracemalloc

    from omni_parse_bench.scorers.unit_tests import compare, degenerate

    page = "<p>hello $" + "^{x" * 49000 + "1" + "}" * 49000 + "$</p>"
    tracemalloc.start()
    t0 = time.perf_counter()
    got = degenerate.check(page)
    took, (_, peak) = time.perf_counter() - t0, tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert got == f"braces nested deeper than {degenerate.MAX_GROUPS} groups"
    assert took < 1 and peak < 100e6, (took, peak)
    spec = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "hello", "max_diffs": 0}},
        "settings": {},
    }
    from omni_parse_bench.scorers.unit_tests import tests as _tests

    t0 = time.perf_counter()
    [v] = compare.score({"html": page}, _tests.parse("p", {"tests": [spec]}))
    assert (
        v.result == "fail" and v.why.startswith("degenerate output: braces") and time.perf_counter() - t0 < 1
    )
