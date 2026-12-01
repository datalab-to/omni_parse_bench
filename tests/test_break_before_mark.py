"""1117 11:23 (real6 rows 6-8, 'RNA<br>[69]'): a <br> is a line; content must match whole and the seam is a
blank. A Break before a Mark equals a gold Space exactly as before a Word (Cased/Words k0, Text as for a
letter/digit line), also inside a table cell. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold: str, out: str, point: str, top: int = 3):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(out)
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("line", ["[69]", "[ab]", "69", "(69)", "(ab)", "[1,2]"])
def test_a_break_before_a_mark_costs_what_it_costs_before_a_word_or_number(line):
    ref = least("RNA hybrid 69", "<p>RNA hybrid<br>69</p>", "Text")
    got = least(f"RNA hybrid {line}", f"<p>RNA hybrid<br>{line}</p>", "Text")
    assert least(f"RNA hybrid {line}", f"<p>RNA hybrid<br>{line}</p>", "Cased") == 0
    assert least(f"RNA hybrid {line}", f"<p>RNA hybrid<br>{line}</p>", "Words") == 0
    assert got == ref


def test_the_cell_form():
    g = "RNA hybrid [69]"
    o = "<table><tr><th>a</th><th>b</th></tr><tr><td>RNA hybrid<br>[69]</td><td>x</td></tr></table>"
    gt, ot = chain.tokens_of_gold(g), chain.tokens_of_output(o)
    assert chain.match(gt, ot, "Cased", 0) and chain.match(gt, ot, "Words", 0)
