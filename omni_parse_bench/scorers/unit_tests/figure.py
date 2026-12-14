"""The figure test types: `figure_text`, text printed inside a figure, which a system may write as the
figure's alt text or as page text, and `min_alt_images`, how many images carry a description. The only
tests that read image alt text; every other test reads the page without it (docs/scoring/figure_text.md)."""

from typing import NamedTuple

from omni_parse_bench.reading import fold, invisible, views
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.scorers.unit_tests import text_claims

Mark = tuple[bool, str]


class FigureText(NamedTuple):
    content: text_claims.Arg  # as `present`'s content: a text (with `exact_case`), a number or latex


class MinAltImages(NamedTuple):
    min: int  # the fewest images whose alt text is not blank


def figure_text(t: FigureText, v: views.Html) -> Mark:
    """`present`'s search (`text_claims.found`: the same chain, number guard, budget, case point and latex
    reading, for every kind of content) on the output read with its image alt text as text, whether the
    content is in an `alt` or written on the page."""
    from omni_parse_bench import chain

    page = views.with_alt(v)
    if isinstance(t.content, text_claims.Latex):
        page = _alt_as_text(page)
    with chain.reading_alt():
        ok, why = text_claims.found(t.content, page)
    return (True, "") if ok else (False, why)


def _alt_as_text(v: views.Html) -> views.Html:
    """The page with each image's alt text written where the image is, as page text (a caption's reader, the
    text view of `in_text`, never reads an `alt` attribute): `<img alt="√2">` is `<span>√2</span>`."""
    root = htmltree.parse(v.html)
    changed = False
    for parent in root.iter():
        for i, el in enumerate(list(parent)):
            if el.tag == "img" and (alt := el.attrib.get("alt")):
                span = type(el)("span")
                span.text, span.tail = alt, el.tail
                parent[i] = span
                changed = True
    return views.Html(htmltree.serialize(root), v.text, v.seen, v.kept) if changed else v


_MD_IMAGE = htmltree.MD_IMAGE


def alt_images(v: views.Html) -> int:
    """How many images of the output carry alt text that is not blank: `<img alt>` elements and markdown
    images `![alt](src)`; an alt of white space only, or of characters that draw nothing (a zero-width
    space, any Default_Ignorable_Code_Point), is blank. `<code>` and `<pre>` hold literal text: a
    markdown image written in them is no image."""
    page = v.kept or v.html
    root = htmltree.parse(page)
    n = sum(1 for el in root.iter("img") if _visible(el.attrib.get("alt") or ""))
    prose = "".join(_prose(root))
    return n + sum(1 for m in _MD_IMAGE.finditer(prose) if _visible(m[1]))


def _prose(root) -> list[str]:
    """The text of `root` outside `<code>` and `<pre>` (their tails stay: they follow the element). Iterative:
    a page nested past the recursion limit is read like any other."""
    out: list[str] = []
    stack: list = [(root, False)]  # (element, leaving)
    while stack:
        el, leaving = stack.pop()
        literal = el.tag in ("code", "pre")
        if leaving:
            if el is not root:
                out.append(el.tail or "")
            continue
        if not literal:
            out.append(el.text or "")
        stack.append((el, True))
        if not literal:
            stack.extend((child, False) for child in reversed(list(el)))
    return out


def _visible(alt: str) -> bool:
    """Whether an alt text has content that draws: after the invisible characters are dropped, something other
    than white space is left."""
    return bool(fold.invisible(alt).strip()) and not invisible.draws_nothing(alt)


def min_alt_images(t: MinAltImages, v: views.Html) -> Mark:
    """At least `t.min` images carry alt text that is not blank."""
    n = alt_images(v)
    return (True, "") if n >= t.min else (False, f"{n} images carry alt text, fewer than {t.min}")
