"""The offsets the emitters save (`signed`, `mixed`) are indexes into the cell list; `quantity_protection`
INSERTS a cell (the blank of a spaced sign, `\u2423`), so the passes that read the offsets
(`signed_starts`, `_mixed_seams`) must run before it. A spaced signed quantity before a glued mixed number
in one reading puts the insertion before the mixed seam: if the offsets were applied after it the seam's
protection would land one cell early. The order is pinned here end to end (the cells' window edges) and by
verdicts (a bare fraction is not found inside the mixed number, in both directions, at every point)."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import reader
from omni_parse_bench.scorers.unit_tests import compare
from omni_parse_bench.scorers.unit_tests import tests as T

TEXTS = ["− 5 1½", "x − 5 1½", "a = − 5, 1½"]
POINTS = ["Text", "Cased", "Words"]


@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold", [True, False])
def test_the_mixed_seam_is_protected_where_it_is_after_the_sign_blank_is_inserted(text, point, gold):
    cells = chain.cells(reader.tokenize(text), point, gold=gold)
    assert any(c.sym == "␣" for c in cells), "the spaced sign's own blank is inserted"
    seam = len(cells) - 2  # the blank between the integer and the fraction glyph: `1` ` ` `½`
    assert cells[seam].kind == "s" and cells[seam - 1].kind == "n" and cells[seam + 1].kind == "q"
    assert not cells[seam - 1].end and not cells[seam + 1].start


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold", [True, False])
def test_no_window_starts_at_the_digit_after_a_formulas_sign_when_a_spaced_sign_came_before(point, gold):
    cells = chain.cells(reader.tokenize("\u2212 5 x ^-2"), point, gold=gold)
    assert any(c.sym == "\u2423" for c in cells)
    assert cells[-1].sym == "2" and not cells[-1].start and cells[-2].sym == "-"


def present(gold, html):
    t = T.test(
        "p",
        {
            "id": "x",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": gold, "max_diffs": 0}},
            "settings": {},
        },
    )
    return compare.score({"html": html}, [t])[0].result == "pass"


@pytest.mark.parametrize("text", TEXTS)
def test_the_whole_mixed_number_is_found_and_a_part_of_it_is_not(text):
    assert present(text, f"<p>{text}</p>")
    assert present("1½", f"<p>{text}</p>")
    assert not present("½", f"<p>{text}</p>")
