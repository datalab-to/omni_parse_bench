"""Reading nested tables costs no more than the size of what they hold (a table holds the rows of
the tables nested in it)."""

from omni_parse_bench import tables
from support.timing import least_cpu


def nested(depth: int) -> str:
    return (
        "".join(f"<table><tr><td>x{i}<br>y</td><td>" for i in range(depth))
        + "core"
        + "</td></tr></table>" * depth
    )


def cpu(depth: int) -> float:
    page = nested(depth)
    return least_cpu(lambda: tables.parse(page), before=tables.parse.cache_clear)


def test_a_cell_is_read_twice_at_most_however_deep_the_tables_nest():
    reads = []
    real = tables._cell_text

    def counting(tc, doc_text, toks, memo):
        reads.append(id(tc.element))
        return real(tc, doc_text, toks, memo)

    tables._cell_text = counting
    try:
        tables.parse.cache_clear()
        tables.parse(nested(40))
    finally:
        tables._cell_text = real
    assert len(reads) <= 2 * 80 and max(reads.count(i) for i in set(reads)) <= 2
    tables.parse.cache_clear()


def test_the_cost_of_nested_tables_is_quadratic_at_worst():
    """Cost per doubling of depth stays near 4 (the cells of table k hold what is nested in
    them): the cubic cost of reading every cell again for each table around it was 7 to 8."""
    cpu(30)
    small, large = cpu(60), cpu(120)
    assert large < 6 * small, (small, large)


def test_a_deep_page_is_read_in_bounded_time():
    assert cpu(200) < 8.0
