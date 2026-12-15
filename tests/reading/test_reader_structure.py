"""Tests and metamorphic relations for Wave 1 Step 4:
1. Wrap renumbering preserves every Token field (`soft`, `math`, etc.).
2. Unified hidden-content predicate between reader and tables.
3. Reader structural fields (headings, lists/list_items, tables/cells, block_tags) and P4 symmetry.
"""

import dataclasses

import pytest

from omni_parse_bench import tables
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import records


def _token_payload(tok: reader.Token) -> tuple:
    """Every field of `tok` except position-dependent indices (`block`, `line`, `start`, `end`)."""
    return tuple(
        getattr(tok, f.name)
        for f in dataclasses.fields(reader.Token)
        if f.name not in ("block", "line", "start", "end")
    )


def test_wrap_renumber_keeps_soft_and_math_probes():
    d = reader.read("<p>a\nb</p><p>x-<br>y</p>")
    spaces = [t for t in d.tokens if t.cls == reader.SPACE]
    assert len(spaces) == 1
    assert spaces[0].soft is True
    assert any(t.cls == reader.WRAP for t in d.tokens)

    rules = (frozenset(reader.RULES) - {"math_spans"}) | {"math_fold"}
    dm = reader.read("<p>$x+1$</p><p>x-<br>y</p>", rules=rules)
    assert any(t.cls == reader.WRAP for t in dm.tokens)
    first_block_toks = dm.tokens[dm.blocks[0].first : dm.blocks[0].last]
    assert first_block_toks
    assert all(t.math is True for t in first_block_toks)


@pytest.mark.parametrize(
    "body,rules",
    [
        ("<p>a\nb</p>", None),
        ("<p>a\nb\nc</p>", None),
        ("<p><b>alpha</b>\n<i>beta</i> 12 kg</p>", None),
        ("<p>$x+1$\n$y-2$</p>", (frozenset(reader.RULES) - {"math_spans"}) | {"math_fold"}),
        ("<table><tr><td>a\nb</td><td>10<sup>2</sup></td></tr></table>", None),
    ],
)
@pytest.mark.parametrize("where", ["before", "after", "both"])
def test_relation_wrap_joined_anywhere_preserves_all_other_token_fields(body, rules, where):
    """Relation (both directions): adding or removing a joined wrap anywhere on the page
    never changes any field of any token in the other blocks."""
    base = reader.read(body, rules=rules)
    if where == "before":
        wrapped = reader.read(f"<p>x-<br>y</p>{body}", rules=rules)
        plain = reader.read(f"<p>xy</p>{body}", rules=rules)
        # Slice strictly past the inter-block leading Break of block 1
        w_body = wrapped.tokens[wrapped.blocks[1].first + 1 :]
        p_body = plain.tokens[plain.blocks[1].first + 1 :]
    elif where == "after":
        wrapped = reader.read(f"{body}<p>x-<br>y</p>", rules=rules)
        plain = reader.read(f"{body}<p>xy</p>", rules=rules)
        w_body = wrapped.tokens[: wrapped.blocks[-1].first]
        p_body = plain.tokens[: plain.blocks[-1].first]
        # When wrap is after, even start/end/block/line of every earlier token are identical
        assert w_body == base.tokens
        assert p_body == base.tokens
    else:
        wrapped = reader.read(f"<p>p-<br>q</p>{body}<p>x-<br>y</p>", rules=rules)
        plain = reader.read(f"<p>pq</p>{body}<p>xy</p>", rules=rules)
        w_body = wrapped.tokens[wrapped.blocks[1].first + 1 : wrapped.blocks[-1].first]
        p_body = plain.tokens[plain.blocks[1].first + 1 : plain.blocks[-1].first]

    assert any(t.cls == reader.WRAP for t in wrapped.tokens)
    assert not any(t.cls == reader.WRAP for t in plain.tokens)
    assert [_token_payload(t) for t in w_body] == [_token_payload(t) for t in base.tokens]
    assert [_token_payload(t) for t in p_body] == [_token_payload(t) for t in base.tokens]
    assert [_token_payload(t) for t in w_body] == [_token_payload(t) for t in p_body]


# -------------------------------------------------------------------------------- unified hidden predicate
_HIDDEN_WRAPPERS = [
    ("attr-on-table", lambda inner: inner.replace("<table>", "<table hidden>", 1)),
    ("attr-on-div", lambda inner: f"<div hidden>{inner}</div>"),
    ("display-none-table", lambda inner: inner.replace("<table>", '<table style="display:none">', 1)),
    ("display-none-div", lambda inner: f'<div style="display:none">{inner}</div>'),
    (
        "visibility-hidden-table",
        lambda inner: inner.replace("<table>", '<table style="visibility:hidden">', 1),
    ),
    ("visibility-hidden-div", lambda inner: f'<div style="visibility:hidden">{inner}</div>'),
    ("template", lambda inner: f"<template>{inner}</template>"),
    ("noscript", lambda inner: f"<noscript>{inner}</noscript>"),
]


@pytest.mark.parametrize("name,wrap", _HIDDEN_WRAPPERS, ids=[n for n, _ in _HIDDEN_WRAPPERS])
def test_relation_reader_and_tables_agree_on_hidden_content(name, wrap):
    """Relation (both directions): a table hidden by any reader visibility rule is unseen by the reader
    and marked `hidden=True` by `tables.parse`; removing the hiding makes it visible to both."""
    plain = "<table><tr><td>Alpha</td><td>42</td></tr></table>"
    hidden_html = wrap(plain)

    # Hidden direction
    assert reader.read(hidden_html).tokens == []
    parsed_hidden = tables.parse(hidden_html)
    assert all(tb.hidden for tb in parsed_hidden)
    # Note: html5lib with scripting=True parses <noscript> children as raw text, not a <table> tag;
    # every other wrapper keeps a <table> element in the tree and must mark it hidden=True.
    if name != "noscript":
        assert len(parsed_hidden) == 1 and parsed_hidden[0].hidden is True

    # Visible direction
    assert len(reader.read(plain).tokens) > 0
    parsed_plain = tables.parse(plain)
    assert len(parsed_plain) == 1 and parsed_plain[0].hidden is False


@pytest.mark.parametrize(
    "between",
    [
        "<div hidden>gap</div>",
        '<span style="display:none">gap</span>',
        '<span style="visibility:hidden">gap</span>',
        "<template>gap</template>",
        "<noscript>gap</noscript>",
        '<input type="hidden" value="gap">',
    ],
)
def test_relation_hidden_separator_between_tables_preserves_follower(between):
    """Relation (both directions): hidden content between two tables does not break `Table.follower`,
    while visible text between them does."""
    t1 = "<table><tr><td>A</td></tr></table>"
    t2 = "<table><tr><td>B</td></tr></table>"

    with_hidden = tables.parse(f"{t1}{between}{t2}")
    assert len(with_hidden) == 2
    assert with_hidden[0].follower == 1

    with_visible = tables.parse(f"{t1}<p>gap</p>{t2}")
    assert len(with_visible) == 2
    assert with_visible[0].follower is None


# ---------------------------------------------------------------------------- reader structural fields
def _span_text(doc: records.Document, first: int, last: int) -> str:
    return "".join(t.text for t in doc.tokens[first:last])


def test_headings_carry_levels_h1_to_h6_and_spans():
    html = (
        "<h1>One</h1><h2>Two</h2><h3>Three</h3>"
        "<h4>Four</h4><h5>Five</h5><h6>Six</h6>"
        "<h3></h3>"
        "<h2 hidden>Hidden</h2>"
        "<div style='display:none'><h1>Also hidden</h1></div>"
    )
    doc = reader.read(html)
    assert [h.level for h in doc.headings] == [1, 2, 3, 4, 5, 6, 3]
    assert [_span_text(doc, h.first, h.last) for h in doc.headings] == [
        "One",
        "Two",
        "Three",
        "Four",
        "Five",
        "Six",
        "",
    ]


def test_headings_rebound_after_wrap():
    doc = reader.read("<p>pre-<br>fix</p><h2>head-<br>ing</h2><p>post</p>")
    assert len(doc.headings) == 1
    h = doc.headings[0]
    assert h.level == 2
    assert any(t.cls == reader.WRAP for t in doc.tokens[h.first : h.last])
    assert _span_text(doc, h.first, h.last) == "head-\ning"


def test_lists_carry_kind_ol_ul_and_start():
    html = (
        "<ol><li>a</li><li>b</li></ol>"
        "<ol start='5'><li>five</li><li>six</li></ol>"
        "<ol start='-2'><li>neg</li></ol>"
        "<ol start='bad'><li>fallback</li></ol>"
        "<ul><li>u1</li><li>u2</li></ul>"
        "<ol start='7'></ol>"
        "<ol start='3'><li>outer<ul><li>inner</li></ul></li></ol>"
    )
    doc = reader.read(html)
    assert [(lst.kind, lst.start) for lst in doc.lists] == [
        ("ol", 1),
        ("ol", 5),
        ("ol", -2),
        ("ol", 1),
        ("ul", None),
        ("ol", 7),
        ("ol", 3),
        ("ul", None),
    ]
    # Empty <ol start='7'> has empty token span
    empty_ol = doc.lists[5]
    assert empty_ol.first == empty_ol.last
    assert [(it.kind, it.start) for it in doc.list_items] == [
        ("ol", 1),
        ("ol", 1),
        ("ol", 5),
        ("ol", 5),
        ("ol", -2),
        ("ol", 1),
        ("ul", None),
        ("ul", None),
        ("ol", 3),
        ("ul", None),
    ]
    assert _span_text(doc, doc.list_items[6].first, doc.list_items[6].last) == "u1"
    assert _span_text(doc, doc.list_items[9].first, doc.list_items[9].last) == "inner"


def test_empty_tables_and_empty_cells_are_preserved():
    html = (
        "<table></table>"
        "<table><tr></tr></table>"
        "<table><thead><tr><th>H1</th><td></td></tr></thead>"
        "<tbody><tr><td>   </td><td colspan='2' rowspan='2'>Val</td></tr></tbody></table>"
        "<figure><table><tr><td>InFig</td></tr></table></figure>"
    )
    doc = reader.read(html)
    assert len(doc.tables) == 4
    assert doc.tables[0] == records.TableInfo(id=1, in_figure=False, parent=None, cells=())
    assert doc.tables[1] == records.TableInfo(id=2, in_figure=False, parent=None, cells=())

    t3 = doc.tables[2]
    assert (t3.id, t3.in_figure, t3.parent) == (3, False, None)
    assert len(t3.cells) == 4
    c0, c1, c2, c3 = t3.cells
    assert (c0.row, c0.col, c0.header, _span_text(doc, c0.first, c0.last)) == (0, 0, True, "H1")
    assert (c1.row, c1.col, c1.header, c1.first == c1.last) == (0, 1, True, True)
    assert (c2.row, c2.col, c2.header, c2.first == c2.last) == (1, 0, False, True)
    assert (c3.row, c3.col, c3.header, c3.rowspan, c3.colspan, _span_text(doc, c3.first, c3.last)) == (
        1,
        1,
        False,
        2,
        2,
        "Val",
    )

    t4 = doc.tables[3]
    assert (t4.id, t4.in_figure, t4.parent) == (4, True, None)
    assert len(t4.cells) == 1
    assert t4.cells[0].in_figure is True
    assert _span_text(doc, t4.cells[0].first, t4.cells[0].last) == "InFig"


def test_cell_block_tags_and_double_br():
    html = (
        "<table><tr>"
        "<td>plain</td>"
        "<td><p>para</p></td>"
        "<td><ul><li>x</li><li>y</li></ul></td>"
        "<td><table><tr><td>inner</td></tr></table></td>"
        "<td>a<br><br>b</td>"
        "<td>a<br> <span> </span> <br>b</td>"
        "<td>a<br>b<br>c</td>"
        "<td>a<br><img src='x'><br>b</td>"
        "</tr></table>"
    )
    doc = reader.read(html)
    assert len(doc.tables) == 2
    outer, inner = doc.tables
    assert inner.parent == (1, 0, 3)
    assert len(inner.cells) == 1
    assert inner.cells[0].block_tags == ()
    assert _span_text(doc, inner.cells[0].first, inner.cells[0].last) == "inner"

    cells = outer.cells
    assert [c.block_tags for c in cells] == [
        (),
        ("p",),
        ("ul", "li", "li"),
        ("table",),
        (),
        (),
        (),
        (),
    ]
    assert [c.double_br for c in cells] == [False, False, False, False, True, True, False, False]


def _structural_signature(doc: records.Document) -> tuple:
    """Every structural field on `doc` independent of token-index shifts from output-only wrap joining."""
    return (
        [(h.level, h.first == h.last) for h in doc.headings],
        [(lst.kind, lst.start, lst.first == lst.last) for lst in doc.lists],
        [(it.kind, it.start, it.first == it.last) for it in doc.list_items],
        [
            (
                tb.id,
                tb.in_figure,
                tb.parent,
                [
                    (
                        c.table,
                        c.row,
                        c.col,
                        c.header,
                        c.rowspan,
                        c.colspan,
                        c.first == c.last,
                        c.block_tags,
                        c.double_br,
                        c.in_figure,
                    )
                    for c in tb.cells
                ],
            )
            for tb in doc.tables
        ],
    )


@pytest.mark.parametrize(
    "html",
    [
        "<h1>A</h1><h3>B</h3><h6></h6>",
        "<ol start='4'><li>one<ul><li>sub</li></ul></li><li>two</li></ol><ol start='9'></ol>",
        "<table></table><table><tr><th>H</th><td></td></tr><tr><td><p>x</p></td><td><ul><li>i</li></ul></td></tr></table>",
        "<table><tr><td><table><tr><td>inner</td></tr></table></td><td>a<br><br>b</td></tr></table>",
        "<figure><table><tr><td><p>fig</p></td></tr></table></figure><h2 hidden>no</h2>",
        "<h1>wrap-<br>ped</h1><ol start='2'><li>item-<br>two</li></ol>"
        "<table><tr><td>cell-<br>val</td></tr></table>",
    ],
)
def test_relation_p4_structural_fields_identical_for_page_and_gold(html):
    """P4 relation (both directions): reading `html` as page (`output=True`) or as gold (`output=False`)
    produces identical structural fields; when no wrap is joined, even token spans match identically."""
    as_page = reader.read(html, output=True)
    as_gold = reader.read(html, output=False)

    assert _structural_signature(as_page) == _structural_signature(as_gold)
    if not any(t.cls == reader.WRAP for t in as_page.tokens):
        assert as_page.headings == as_gold.headings
        assert as_page.lists == as_gold.lists
        assert as_page.list_items == as_gold.list_items
        assert as_page.tables == as_gold.tables
