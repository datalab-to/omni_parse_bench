"""Every public view of a maths span reads from the one MathML walk, so the views agree on what the span
draws: the glyph text, the checked text, the pieces and the script shape of a span are one
reading seen through different fields [A1]."""

import json
from pathlib import Path

import pytest

from omni_parse_bench.math import katexread, mathspans
from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import MATH_INVISIBLES

ROOT = Path(__file__).resolve().parents[2]


# a fraction side whose operator stands between spacing commands: its pieces read the side as `to_text` does
SPACED_SIDES = (r"\frac{m}{1 \, . \, 2} z", r"\frac{a}{1 \; . \; 2}")


def _spans() -> list[str]:
    found: set[str] = set()

    def grab(node):
        if isinstance(node, str):
            found.update(span.body for span in mathspans.find(node))
        elif isinstance(node, dict):
            for value in node.values():
                grab(value)
        elif isinstance(node, list):
            for value in node:
                grab(value)

    grab(json.loads((ROOT / "tests" / "data" / "mathread_corpus.json").read_text(encoding="utf-8")))
    return sorted(found | set(SPACED_SIDES))


SPANS = _spans()


def _drawn(text: str) -> str:
    """The clusters a text draws, as `symbols` counts them: no blank and no invisible mark."""
    return "".join(c for c in ucd.clusters(text) if not ucd.isspace(c) and c not in MATH_INVISIBLES)


@pytest.mark.parametrize("display", [False, True])
def test_the_checked_text_is_the_glyph_text(display):
    """`to_text_checked` is the glyph view with its unglyphable flag; the text is the same field."""
    bad = [
        (tex, checked, glyph)
        for tex in SPANS
        if (checked := katexread.to_text_checked(tex, display)[0])
        != (glyph := katexread.to_text(tex, display, True))
    ]
    assert not bad, bad[:10]


def test_the_pieces_are_the_plain_text_drawn():
    bad = [
        (tex, "".join(p.text for p in pieces), plain)
        for tex in SPANS
        if (plain := katexread.to_text(tex)) is not None
        and (pieces := katexread.read_pieces(tex)) is not None
        and _drawn("".join(p.text for p in pieces)) != _drawn(plain)
    ]
    assert not bad, bad[:10]


def test_a_script_shape_is_its_base_then_its_script_as_the_plain_text_reads_them():
    bad = [
        (tex, shape, plain)
        for tex in SPANS
        if (shape := katexread.read_span(tex).shape) is not None
        and (plain := katexread.to_text(tex)) is not None
        and _drawn(shape.base + shape.script) != _drawn(plain)
    ]
    assert not bad, bad[:10]
