"""1117 11:23 (7): the number a browser draws for an <ol> item is not text the page printed: under space_charged the view does not synthesize "3. " before an item, so a gold
"3. X" fails on a page that prints no "3."; a page that prints it still passes. With the switch off the view keeps its synthesized numbers (the 1.9.0 reading)."""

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
