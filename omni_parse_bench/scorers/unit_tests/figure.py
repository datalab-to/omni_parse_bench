"""The figure test types: `figure_text`, text printed inside a figure, which a system may write as the
figure's alt text or as page text, and `min_alt_images`, how many images carry a description. The only
tests that read image alt text; every other test reads the page without it (docs/scoring/figure_text.md)."""
from __future__ import annotations

import re
from typing import NamedTuple

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.scorers.unit_tests import text_claims

Mark = tuple[bool, str]


class FigureText(NamedTuple):
    content: text_claims.Arg     # as `present`'s content: a text (with `exact_case`), a number or latex


class MinAltImages(NamedTuple):
    min: int        # the fewest images whose alt text is not blank


def figure_text(t: FigureText, v: views.Html) -> Mark:
    """`present`'s search (`text_claims.found`: the same chain, number guard, budget, case point and latex
    reading, for every kind of content) on the output read with its image alt text as text, whether the
    content is in an `alt` or written on the page."""
    from omni_parse_bench import chain

    with chain.reading_alt():
        ok, why = text_claims.found(t.content, views.with_alt(v))
    return (True, "") if ok else (False, why)


_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


def alt_images(v: views.Html) -> int:
    """How many images of the output carry alt text that is not blank: `<img alt>` elements and markdown
    images `![alt](src)`; an alt of white space only is blank."""
    page = v.kept or v.html
    root = htmltree._parse(page)
    n = sum(1 for el in root.iter("img") if (el.attrib.get("alt") or "").strip())
    return n + sum(1 for m in _MD_IMAGE.finditer("".join(root.itertext())) if m[1].strip())


def min_alt_images(t: MinAltImages, v: views.Html) -> Mark:
    """At least `t.min` images carry alt text that is not blank."""
    n = alt_images(v)
    return (True, "") if n >= t.min else (False, f"{n} images carry alt text, fewer than {t.min}")
