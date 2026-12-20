"""Nested table parsing work bound: at worst quadratic in nesting depth."""

from hypothesis import given
from hypothesis import strategies as st
from support.work_lines import lines_run

from omni_parse_bench import tables
from omni_parse_bench.reading import views


@given(st.sampled_from([60]))
def test_reading_nested_tables_costs_at_worst_the_square_of_their_depth(depth):
    """Doubling the depth of a page of nested tables multiplies the work to read its tables by less
    than 6."""

    def page(d):
        return (
            "".join(f"<table><tr><td>x{i}<br>y</td><td>" for i in range(d))
            + "core"
            + "</td></tr></table>" * d
        )

    def lines(d):
        h = page(d)
        return lines_run(lambda: tables.of(views.html(h)))[0]

    small, large = lines(depth), lines(2 * depth)
    assert large < 6 * small, (small, large)
