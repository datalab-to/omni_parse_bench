"""Reading nested tables costs no more than the size of what they hold (a table holds the rows of
the tables nested in it)."""

from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.work_lines import lines_run

from omni_parse_bench import tables
from omni_parse_bench.reading import views
from omni_parse_bench.tables import reads as tablereads

MIN_NESTING_DEPTH = 1
READ_CHECK_EXAMPLE_DEPTH = 40
CELLS_PER_LEVEL = 2
MAX_READS_PER_CELL = 2
READ_CHECK_EXAMPLES = 12

MIN_DOUBLING_DEPTH = 20
MAX_DOUBLING_DEPTH = 60
DOUBLING_MULTIPLIER = 2
QUADRATIC_DOUBLING_FACTOR = 6
DOUBLING_EXAMPLES = 4

DEEP_PAGE_DEPTH = 200
DEEP_PAGE_MAX_LINES = 5_500_000
BOUNDED_WORK_EXAMPLES = 4


def nested(depth: int) -> str:
    return (
        "".join(f"<table><tr><td>x{i}<br>y</td><td>" for i in range(depth))
        + "core"
        + "</td></tr></table>" * depth
    )


def lines(depth: int) -> int:
    """The lines run reading `depth` nested tables, the read cache emptied first."""
    views.html.cache_clear()
    page = nested(depth)
    with tablereads.page_run():
        return lines_run(lambda: tables.of(views.html(page)))[0]


@settings(max_examples=READ_CHECK_EXAMPLES)
@given(depth=st.integers(min_value=MIN_NESTING_DEPTH, max_value=READ_CHECK_EXAMPLE_DEPTH))
@example(depth=READ_CHECK_EXAMPLE_DEPTH)
def test_a_cell_is_read_twice_at_most_however_deep_the_tables_nest(depth: int) -> None:
    reads = []
    real = tables._cell_text

    def counting(tc, doc_text, toks):
        reads.append(id(tc.element))
        return real(tc, doc_text, toks)

    tables._cell_text = counting
    try:
        tables.of(views.html(nested(depth)))
    finally:
        tables._cell_text = real
    max_total_reads = MAX_READS_PER_CELL * CELLS_PER_LEVEL * depth
    assert len(reads) <= max_total_reads and max(reads.count(i) for i in set(reads)) <= MAX_READS_PER_CELL


@settings(max_examples=DOUBLING_EXAMPLES)
@given(small_depth=st.integers(min_value=MIN_DOUBLING_DEPTH, max_value=MAX_DOUBLING_DEPTH))
@example(small_depth=MAX_DOUBLING_DEPTH)
def test_the_work_of_nested_tables_is_quadratic_at_worst(small_depth: int) -> None:
    """Work per doubling of depth stays bounded by QUADRATIC_DOUBLING_FACTOR."""
    small, large = lines(small_depth), lines(DOUBLING_MULTIPLIER * small_depth)
    assert large < QUADRATIC_DOUBLING_FACTOR * small, (small_depth, small, large)


@settings(max_examples=BOUNDED_WORK_EXAMPLES)
@given(depth=st.integers(min_value=MIN_NESTING_DEPTH, max_value=DEEP_PAGE_DEPTH))
@example(depth=DEEP_PAGE_DEPTH)
def test_a_deep_page_is_read_in_bounded_work(depth: int) -> None:
    assert lines(depth) < DEEP_PAGE_MAX_LINES
