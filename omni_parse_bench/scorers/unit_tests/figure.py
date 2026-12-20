"""The figure test types: `figure_text`, text printed inside a figure, which a system may write as the
figure's alt text or as page text, and `alt_text`, that every image the output draws carries a
description. The only tests that read image alt text; every other test reads the page without it
(docs/scoring/figure_text.md)."""

from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


class FigureText(NamedTuple):
    content: tuple  # as `present`'s content: a text (with `exact_case`), a number or latex


class AltText(NamedTuple):
    """Every image carries alt text that draws; the test has no setting."""


def figure_text(t: FigureText, v: page.Reading) -> Mark:
    """`present`'s search (`ops.found`: the same chain, number guard, budget, case point and latex
    reading, for every kind of content) on the output read with its image alt text as text, whether the
    content is in an `alt` or written on the page."""
    p = v.with_alt().alt_as_text()
    ok, why = ops.found(t.content, p)
    return (True, "") if ok else (False, why)


def alt_images(v: page.Reading) -> int:
    """How many images of the output carry alt text that draws."""
    return sum(1 for a in v.image_alts() if classes.has_visible_text(a))


def alt_text(t: AltText, v: page.Reading) -> Mark:
    """Every image of the output carries alt text that draws something (a page with no image passes): an
    image with no `alt`, an empty one, one of white space only or of characters that draw nothing is
    blank. See docs/scoring/alt_text.md."""
    alts = v.image_alts()
    if blank := sum(1 for a in alts if not classes.has_visible_text(a)):
        return False, f"{blank} of {len(alts)} images carry no alt text that draws"
    return True, ""
