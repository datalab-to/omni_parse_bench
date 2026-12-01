"""1117 11:23 (7): the number a browser draws for an <ol> item is not text the page printed: under
space_charged the view does not synthesize "3. " before an item, so a gold "3. X" fails on a page that prints
no "3."; a page that prints it still passes. With the switch off the view keeps its synthesized numbers (the
1.9.0 reading)."""

from omni_parse_bench import switches, views

PAGE = '<ol start="3"><li>alpha</li><li>beta</li></ol>'


def test_the_default_view_keeps_its_synthesized_numbers():
    with switches.set_all(False):
        assert "3. alpha" in views.text(PAGE)


def test_under_space_charged_the_view_prints_no_number_of_its_own():
    with switches.set_all(True):
        assert "3." not in views.text(PAGE) and "alpha" in views.text(PAGE)


def test_a_printed_number_stays_text():
    with switches.set_all(True):
        assert "3. alpha" in views.text('<ol><li>3. alpha</li></ol>')


def test_the_chain_reads_no_browser_number_before_an_ol_item():
    """1117 (1) on combined 1bc3384: the reader writes no `3. ` into the chain's text under space_charged:
    gold '3. X' fails on a page that prints no number; '<ul>' as before."""
    from omni_parse_bench import chain

    def found(gold, html, point="Words"):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)

    with switches.set_all(True):
        three = "<ol><li>a</li><li>b</li><li>X</li></ol>"
        assert not found("3. X", three) and not found("1. X", "<ol><li>X</li></ol>")
        assert found("X", three) and found("3. X", "<ol><li>3. X</li></ol>")
        assert not found("3. X", "<ul><li>a</li><li>b</li><li>X</li></ul>")
    with switches.set_all(False):
        assert found("3. X", three)
