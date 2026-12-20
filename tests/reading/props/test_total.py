"""The reader is total, deterministic and bounded on any string, not only on well-formed pages.

Laws: Same input, same verdict (D1: `R` is a deterministic function of its inputs; caches and order change
nothing), Page checks (D7: missing or degenerate HTML fails every text claim, it does not raise), Edit cost
(D3: work per call is bounded as a resource limit). The sources are generated pages cut and spliced at
random with markup fragments (broken tags, comments, CDATA, math, tables), and raw strings of every Unicode
class.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench import work
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.views import MalformedOutput

from . import pagegen as g

# pieces of HTML syntax, whole and broken: what a model's output can hold that a tree of elements cannot
FRAGMENTS = (
    "<",
    ">",
    "&",
    ";",
    "</",
    "/>",
    "<!--",
    "-->",
    "<![CDATA[",
    "]]>",
    "<!DOCTYPE html>",
    "<?php ?>",
    "<p>",
    "</p>",
    "<table>",
    "</table>",
    "<tr>",
    "<td colspan=9999999999>",
    "<td rowspan=-1>",
    "</td>",
    "<math>",
    "</math>",
    "<svg>",
    "</svg>",
    "<sub>",
    "</sub>",
    "<sup>",
    "</sup>",
    "<b>",
    "</i>",
    "<ol start=99999999999999999999>",
    "<li value=x>",
    "<input type=checkbox checked>",
    "<img alt='",
    "<a href=",
    "<span style='display:none",
    "<span hidden>",
    "<title>",
    "<script>",
    "<pre>\n",
    "<br/>",
    "<br>",
    "&#0;",
    "&#xD800;",
    "&#x110000;",
    "&#99999999999;",
    "&nbsp",
    "$",
    "$$",
    "\\(",
    "\\[",
    "\\frac{",
    "\\begin{array}",
    "\\end{array}",
    "^{",
    "}",
    "\x00",
    "\r\n",
    "\r",
)


@st.composite
def hostile(draw) -> str:
    """A rendered page with up to six fragments spliced in at random places, or cut short."""
    src = g.render(draw(g.page()), draw(g.STYLES))
    for _ in range(draw(st.integers(0, 6))):
        at = draw(st.integers(0, len(src)))
        src = src[:at] + draw(st.sampled_from(FRAGMENTS)) + src[at:]
    if draw(st.booleans()):
        src = src[: draw(st.integers(0, len(src)))]
    return src


RAW = st.one_of(
    st.text(max_size=300),
    st.lists(
        st.sampled_from(FRAGMENTS)
        | st.sampled_from(sorted(g.CLASS_SOURCES)).flatmap(lambda k: g.CLASS_SOURCES[k]),
        max_size=80,
    ).map("".join),
)


def signature(doc) -> tuple:
    return (
        doc.text,
        [
            (t.cls, t.text, t.canon, t.block, t.line, t.start, t.end, t.markup, t.cell, t.script)
            for t in doc.tokens
        ],
        [(b.kind, b.cell, b.first, b.last) for b in doc.blocks],
    )


@given(st.one_of(hostile(), RAW))
def test_any_string_reads_the_same_twice_without_breaching_a_bound(source):
    """(D1, D7, D3) A string is read to a document, never raises, and reads the same again; a read over its
    work bound raises under the suite's enforcement, so this is the bound too."""
    before = work.snapshot()
    a = reader.read(source)
    assert work.check_read(len(source), before) == []
    b = reader.read(source)
    assert signature(a) == signature(b)


@given(st.one_of(hostile(), RAW))
def test_a_document_is_consistent_with_its_tokens_and_blocks(source):
    """(A1) Every token's block, line, offsets and cell agree with the document: blocks cover their tokens in
    order, a token's block holds it, a token has its block's cell (a Break has none),
    offsets lie in the text."""
    doc = reader.read(source)
    at = 0
    for i, b in enumerate(doc.blocks):
        assert 0 <= b.first <= b.last and b.last <= len(doc.tokens)
        assert b.first >= at or b.first == b.last
        at = max(at, b.last)
        for t in doc.tokens[b.first : b.last]:
            assert t.block == i
            assert t.cell == b.cell or (t.cell is None and t.cls == "Break")
    for t in doc.tokens:
        assert 0 <= t.start <= t.end and t.end <= len(doc.text)


@pytest.mark.parametrize("bad", [None, 1, b"<p>x</p>", ["<p>"], {"html": "x"}])
def test_a_non_string_is_a_malformed_output_and_nothing_else(bad):
    """(D7) Missing or degenerate input fails as one named error."""
    with pytest.raises(MalformedOutput):
        reader.read(bad)
