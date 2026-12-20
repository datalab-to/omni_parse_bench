"""Deterministic linear work-bound checks for caret constructs and raised-digit runs."""

from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import chain
from omni_parse_bench.math import mathread
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

CARET_CONSTRUCTS = [
    "x^{",
    "x^(",
    "x^{a^{",
    "$a$ x^2 ",
    "\\( x^2 ",
    "x^<b>2</b> ",
    "x^2 ",
    "$x^2$ y^3 ",
    "x<sup>2</sup> $a$ ",
]


def test_the_work_on_caret_constructs_grows_in_proportion_to_the_page(monkeypatch):
    """Grading a page of `n` and one of `2n` of the same caret construct costs at most 2.8 times the
    first."""
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)

    def works(unit):
        def make(n):
            page = views.html("<p>" + unit * n + "</p>")
            return lambda: text_claims.found(schema.Text("a b", 0), page)

        return make

    for unit in CARET_CONSTRUCTS:
        with witness_check(locals()):
            assert_linear_work(works(unit), sizes=(100, 200, 400), per_unit=120_000, ratio=1.4)

    def across(n):
        segs = [("ab", frozenset({"b"})) if i % 2 else ("cd", frozenset()) for i in range(2 * n)]
        plain = "".join(t for t, _ in segs)
        found = [(4 * i, 4 * i + 3) for i in range(n)]
        return lambda: mathread.across(segs, plain, found)

    assert_linear_work(across, sizes=(1000, 2000, 5000), per_unit=72, ratio=1.4)


def test_a_long_run_of_raised_digits_costs_work_in_proportion_to_its_length():
    """Building the cells of a page whose one math span holds carets costs work in proportion to the run."""
    rules = frozenset({"marks_free", "space_charged", "quantity_spec", "word_edges"})

    def build(n):
        out = chain.tokens_of_output(views.html("<p>hello world sample $x" + "^2" * n + "$</p>").html)
        return lambda: chain.cells(out, chain.WORDS, gold=False, rules=rules)

    assert_linear_work(build, sizes=(2500, 5000, 10000), ratio=1.4)
