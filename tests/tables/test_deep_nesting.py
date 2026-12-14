"""A page nested past Python's recursion limit is read like any other (tables._soup_of builds its tree
iteratively), so its tests are scored, not failed by a scorer error."""

import pytest

from omni_parse_bench import tables
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings, runners


@pytest.mark.parametrize("depth", [1500, 5000])
def test_a_deeply_nested_page_is_read(depth):
    inner = "<h1>Intro</h1><h2>Methods</h2><table><tr><td>5</td></tr></table>"
    page = "<div>" * depth + inner + "</div>" * depth
    test = headings.HeadingLevels(("Intro", "Methods"), (0, 1))
    assert runners.run("heading_levels", test, views.html(page))[0]
    assert len(tables.parse(page)) == 1
