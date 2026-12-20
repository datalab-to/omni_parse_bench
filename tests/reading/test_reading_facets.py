"""`Reading` facets and `Reading.segments` views of the one reading (docs/scoring/reader.md)."""

import pytest

from omni_parse_bench.reading import views


def test_a_page_without_math_indexes_its_own_tokens():
    v = views.html("<table><tr><td>a</td><td>7</td></tr></table>")
    assert list(v.table_tokens()) == list(v.tokens())


def test_the_ranges_of_the_cells_index_the_tokens_the_page_passes_left():
    v = views.html(
        "<table><tr><td>9 \u2079/\u2081\u2086</td><td>14 \u215b</td></tr>"
        "<tr><td>3</td><td>1 \u00bd</td></tr></table>"
    )
    (table,) = v.tables()
    tokens = v.table_tokens()
    cells = {(c.row, c.col): "".join(t.text for t in tokens[c.first : c.last]) for c in table.cells}
    assert cells == {(0, 0): "9 \u2079/\u2081\u2086", (0, 1): "14 \u215b", (1, 0): "3", (1, 1): "1 \u00bd"}


def _seg(html: str, scope: str = "all", *, base: bool = False) -> list[str]:
    return [x.strip() for x in views.html(html).segments(scope, base=base)]


def test_blocks_and_cells_are_one_segment_each_in_order():
    assert _seg("<p>a b</p><table><tr><td>c</td><td>d</td></tr></table><p>e</p>") == ["a b", "c", "d", "e"]


def test_scope_splits_text_from_tables():
    h = "<p>a</p><table><tr><td>c</td></tr></table><p>e</p>"
    assert _seg(h, "text") == ["a", "e"]
    assert _seg(h, "table") == ["c"]


def test_a_table_caption_is_in_the_table_scope():
    h = "<p>a</p><table><caption>cap</caption><tr><td>c</td></tr></table>"
    assert _seg(h, "text") == ["a"]
    assert _seg(h, "table") == ["cap", "c"]


def test_a_nested_table_stays_with_the_table_that_holds_it():
    h = "<p>a</p><table><tr><td>x<table><tr><td>in</td></tr></table></td></tr></table>"
    assert _seg(h, "text") == ["a"]
    assert sorted(_seg(h, "table")) == ["in", "x"]


def test_a_figure_gives_its_caption_and_not_its_body():
    h = "<figure><table><tr><td>body</td></tr></table><figcaption>cap</figcaption></figure><p>t</p>"
    assert _seg(h) == ["cap", "t"]


def test_an_ol_numeral_is_no_segment_text():
    assert _seg("<ol><li>aa</li></ol>") == ["aa"]


@pytest.mark.parametrize(
    "markup", ["<s>gone</s>", "<del>gone</del>", '<span style="text-decoration:line-through">gone</span>']
)
def test_the_base_leaves_struck_text_out(markup):
    h = f"<p>kept {markup}</p>"
    assert _seg(h) == ["kept gone"]
    assert _seg(h, base=True) == ["kept"]


def test_an_unknown_scope_is_refused():
    with pytest.raises(ValueError):
        _seg("<p>a</p>", "nope")
