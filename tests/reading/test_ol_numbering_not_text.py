"""The text view does not synthesize the number a browser draws for an <ol> item (the chain's reader does,
free: law `ol_enumerators`, relations M474 to M477)."""

from omni_parse_bench.reading import views

PAGE = '<ol start="3"><li>alpha</li><li>beta</li></ol>'


def test_the_view_prints_no_number_of_its_own():
    assert "3." not in views.text(PAGE) and "alpha" in views.text(PAGE)


def test_a_printed_number_stays_text():
    assert "3. alpha" in views.text("<ol><li>3. alpha</li></ol>")


def test_the_chain_reads_the_browser_number_before_an_ol_item_as_free():
    """Law `ol_enumerators` (1.11.3): the reader writes the browser's number into the chain's text, free: a
    gold
    '3. X' finds it, a gold 'X' leaves it out, a wrong number fails, and '<ul>' is as before."""
    from omni_parse_bench import chain

    def found(gold, html, point="Words"):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)

    three = "<ol><li>a</li><li>b</li><li>X</li></ol>"
    assert found("3. X", three) and not found("2. X", three) and found("X", three)
    assert found("3. X", "<ol><li>3. X</li></ol>")
    assert not found("3. X", "<ul><li>a</li><li>b</li><li>X</li></ul>")
