"""HTML5 parsing, visibility, alt text, unclosed title, CDATA, noncharacters, unforgeable tokens,
shared tree, and structural spans (D1, D2, D7, A1)."""

import dataclasses
import glob
import html as html_mod
import random

import html5lib
import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from metamorphic.common import passes
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain, page, tables
from omni_parse_bench.reading import classes, fold, reader, ucd, views
from omni_parse_bench.reading.reader import builder, htmltext, htmltree, htmlwalk, records, tags
from omni_parse_bench.reading.views import MalformedOutput
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    compare,
    figure,
    headings,
    list_markers,
    no_excess,
    schema,
    table_shape,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests

_HIDERS = [
    '<span style="display:none">Secret phrase</span>',
    '<span style="color:red; display : none !important">Secret phrase</span>',
    '<span style="visibility:hidden">Secret phrase</span>',
    "<span hidden>Secret phrase</span>",
    "<div hidden='until-found'>Secret phrase</div>",
    "<template>Secret phrase</template>",
    "<noscript>Secret phrase</noscript>",
    '<div style="display:none"><p><b>Secret</b> phrase</p></div>',
    "<script>Secret phrase</script>",
    "<style>Secret phrase</style>",
    "<title>Secret phrase</title>",
    "<head><title>Secret phrase</title></head>",
    "<!-- Secret phrase -->",
]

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

_NONCHARACTERS = sorted(classes.NONCHARACTERS)
_FORMER_PLACEHOLDERS = [chr(c) for c in range(0xFDD0, 0xFDD8)]
_ALL_POINTS = ["Id", "Cased", "Words"]
_DROPPED = frozenset(classes.NONCHARACTERS)
_ODD = [x for x in _FORMER_PLACEHOLDERS if x not in _DROPPED] + ["͸", "͹", "΀"]
_PIECE = st.sampled_from(_ODD + ["a", "b", "k", "5", "12", "3.5", "<sup>2</sup>", "<br>", "\n", "$", "\\$"])
_LINES = st.lists(_PIECE, min_size=1, max_size=9)
_OPT = settings(max_examples=400, deadline=None, suppress_health_check=list(HealthCheck))

_REAL_CIRCLED_PAGE = (
    '<img alt="logo: 向青春举杯">\n'
    "<h1>吟诵青春</h1>\n"
    "<p>忆往昔峥嵘岁月稠<sup>①</sup>。\n"
    "恰<sup>②</sup>同学少年，\n"
    "风华正茂；\n"
    "书生意气，\n"
    "挥斥方遒<sup>③</sup>。\n"
    "指点江山，\n"
    "激扬文字<sup>④</sup>，\n"
    "粪土当年万户侯<sup>⑤</sup>。\n"
    "曾记否，\n"
    "到中流击水<sup>⑥</sup>，\n"
    "浪遏<sup>⑦</sup>飞舟？</p>\n"
    "<p>1925 年</p>\n"
    '<img alt="image: calligraphy of Mao Zedong&#x27;s poem">\n'
    "<p>毛泽东《沁园春·长沙》手迹</p>\n"
    "<hr/>\n"
    "<p>① [峥嵘岁月稠] 不寻常的日子很多。峥嵘，山势高峻，比喻超越寻常，不平常。稠，多。\n"
    "② [恰] 正当，正好。 ③ [书生意气，挥斥方遒(qiú)] 青年学生意气奔放。</p>\n"
    "<p>4</p>\n"
)
_REAL_CIRCLED_GOLD = {
    "id": "p-ent-1",
    "test_type": "present",
    "output_type": "html",
    "derivation": "model_panel",
    "tags": ["Hani", "cmn"],
    "args": {"content": {"text": "向青春举杯", "max_diffs": 0}},
    "settings": {},
}

_ADVERSARIAL_BODIES = [
    "",
    " ",
    "   \t\n\f  ",
    "hello world",
    "a\u00a0b",
    "a &amp; b &lt; c &nbsp; d",
    "<!-- comment -->",
    "<![CDATA[raw]]>",
    "a < b > c",
    "x\ry\r\nz",
    "a\x00b",
    "$x^2 + y^2$",
    r"\(a + b\)",
    "a ![Secret phrase](x.png) b",
    "<s>struck</s>",
    "<p>nested</p>",
    "unclosed <span",
    "100% αβγ ①②③ ½",
    "A B C D",
    "  leading and trailing  ",
]


def _words(h: str) -> list[str]:
    return [t.text for t in reader.read(h).tokens if t.cls == "Word"]


def _doc_cells(h: str):
    d = reader.read(h)
    return d, [t for t in d.tokens if t.cls in reader.CONTENT]


def _texts(tokens) -> str:
    return "".join(t.text for t in tokens if t.cls not in (chain.BREAK,))


def _join(parts, sep=" "):
    return sep.join(parts)


def _p(gold: str, page_html: str, k: int, raw: bool = False) -> bool:
    html_str = page_html if raw else f"<p>{page_html}</p>"
    return text_claims.found(schema.Text(gold, k), views.html(html_str))[0]


def _snapshot(el) -> tuple:
    return (
        el.tag,
        tuple(sorted(el.attrib.items())),
        el.text,
        el.tail,
        tuple(_snapshot(c) for c in el),
    )


def _full_html5lib_read(h: str) -> records.Document:
    if "<" in h:
        h = htmltree.OPEN_TITLE.sub(
            lambda m: "<div>" if not htmltree.CLOSE_TITLE.search(h, m.end()) else m[0], h
        )
    h_in = htmltree._STRAY_LT.sub("&lt;", h)
    root = html5lib.parse(h_in, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    maths: dict[int, str] = {}
    for el in list(root.iter("math")):
        maths[id(el)] = htmltext.math_source(el)
        el.text = None
        for kid in list(el):
            el.remove(kid)
    hidden = lambda el: el.tag in htmltree.DROP_TAGS or htmltree.is_hidden_element(el)
    b = builder.Builder()
    htmlwalk.traverse(root, hidden, b, maths)
    return b.finish()


def _random_html_pages(n: int = 120) -> list[str]:
    rng = random.Random(20261212)
    frags = [
        "<p>hello world</p>",
        "<p>$x^2 + y^{3}$</p>",
        "<math><mi>x</mi><mo>+</mo><mn>1</mn></math>",
        "<table><tr><th>A</th><td>10<sup>2</sup></td></tr></table>",
        "<div style='display:none'>hidden</div>",
        "<script>var a = 1;</script>",
        "<!-- comment -->",
        "<span>a &amp; b &nbsp; c</span>",
        "<p>a ![alt](x.png) b</p>",
        "<p>1 2 3 4</p>",
        "<s>struck</s>",
        "<p>line1<br/>line2</p>",
    ]
    return ["".join(rng.choice(frags) for _ in range(rng.randint(1, 10))) for _ in range(n)]


@settings(max_examples=25, deadline=None)
@given(
    word=st.text(alphabet="abcdefghijklmnopqrstuvwxyzαβγ", min_size=1, max_size=8),
    wrapper=st.sampled_from(_HIDDEN_WRAPPERS),
)
@example(word="Alpha", wrapper=_HIDDEN_WRAPPERS[0])
@example(word="Secret", wrapper=_HIDDEN_WRAPPERS[3])
@example(word="42", wrapper=_HIDDEN_WRAPPERS[6])
def test_hidden_wrapper_invisibility(word: str, wrapper) -> None:
    """D2: wrapping any visible table in a hidden construct yields zero tokens, empty text view,
    and no tables."""
    _, wrap = wrapper
    plain = f"<table><tr><td>{word}</td><td>42</td></tr></table>"
    hidden_html = wrap(plain)
    assert reader.read(hidden_html).tokens == []
    assert word not in views.html(hidden_html).text
    assert tables.of(views.html(hidden_html)) == ()
    assert reader.read(plain).tokens
    (parsed_plain,) = tables.of(views.html(plain))
    assert parsed_plain.hidden is False


@settings(max_examples=30, deadline=None)
@given(
    left=st.text(alphabet="abcxyz", min_size=1, max_size=5),
    right=st.text(alphabet="abcxyz", min_size=1, max_size=5),
    nc=st.sampled_from(_NONCHARACTERS),
    fmt=st.sampled_from(("lit", "hex", "dec")),
)
@example(left="a", right="b", nc="\ufffe", fmt="lit")
@example(left="a", right="b", nc="\ufdd0", fmt="hex")
@example(left="alpha", right="beta", nc="\U0010ffff", fmt="dec")
def test_noncharacter_drop_invariance(left: str, right: str, nc: str, fmt: str) -> None:
    """D2/A1: inserting any noncharacter (literal or entity) between words reads identically
    to left + right."""
    encoded = nc if fmt == "lit" else (f"&#x{ord(nc):X};" if fmt == "hex" else f"&#{ord(nc)};")
    assert [t.text for t in reader.read(f"<p>{left}{encoded}{right}</p>").tokens] == [
        t.text for t in reader.read(f"<p>{left}{right}</p>").tokens
    ]
    assert all(t.cls not in (reader.IMAGE, "Math") for t in reader.read(f"<p>{encoded}</p>").tokens)


@pytest.mark.parametrize("body", _ADVERSARIAL_BODIES)
def test_plain_p_fast_path_adversarial_bodies(body: str) -> None:
    """D1/D2: plain `<p>` fast path equals full html5lib walk on adversarial inputs."""
    h = f"<p>{body}</p>"
    got = reader.read(h)
    ref = _full_html5lib_read(h)
    assert got.tokens == ref.tokens and got.blocks == ref.blocks
    assert got.text == ref.text and got.combed == ref.combed


@settings(max_examples=30, deadline=None)
@given(body=st.text(alphabet="abc123 \t\n\r\f\u00a0<>&$![]()-_\x00αβ", max_size=60))
@example(body="a &amp; b &lt; c &nbsp; d")
@example(body="$x^2 + y^2$")
def test_plain_p_fast_path_differential_vs_html5lib(body: str) -> None:
    """D1/D2: plain `<p>` fast path equals full html5lib walk on tokens, blocks, text, and combed."""
    h = f"<p>{body}</p>"
    got = reader.read(h)
    ref = _full_html5lib_read(h)
    with witness_check(locals()):
        assert got.tokens == ref.tokens, f"tokens mismatch for {h!r}"
        assert got.blocks == ref.blocks, f"blocks mismatch for {h!r}"
        assert got.text == ref.text, f"text mismatch for {h!r}"
        assert got.combed == ref.combed, f"combed mismatch for {h!r}"


@pytest.mark.parametrize("hider", _HIDERS)
def test_hidden_text_is_not_read(hider):
    assert _words(f"<p>Visible</p>{hider}<p>after</p>") == ["Visible", "after"]


def test_a_hidden_input_is_not_read_but_a_visible_value_is():
    assert _words('<input type="hidden" value="Secret phrase"><p>a</p>') == ["a"]
    assert _words('<p>a</p><input type="text" value="Typed value">') == ["a", "Typed", "value"]


def test_aria_hidden_text_is_printed_so_it_is_read():
    assert _words('<span aria-hidden="true">Printed</span> text') == ["Printed", "text"]


def test_css_that_hides_by_class_is_not_evaluated():
    assert _words('<style>.x{display:none}</style><span class="x">Declared limit</span>') == [
        "Declared",
        "limit",
    ]


def test_visibility_is_inherited_by_everything_inside():
    assert _words("<div hidden><p>a</p><table><tr><td>b</td></tr></table></div><p>c</p>") == ["c"]


def test_malformed_html_has_one_reading():
    assert _words("<p>a</p><div hidden><p>b<p>c</div><p>d") == ["a", "d"]
    assert _words("<b>x<i>y</b>z</i>") == ["xyz"]


def test_a_string_is_the_only_html():
    for bad in (None, 3, ["<p>"]):
        with pytest.raises(MalformedOutput):
            reader.read(bad)


def test_alt_text_is_not_text():
    assert _words('<p>a</p><img src="x.png" alt="Secret phrase"><p>b</p>') == ["a", "b"]
    assert _words("<p>a ![Secret phrase](x.png) b</p>") == ["a", "Secret", "phrase", "x", "png", "b"]


def test_a_figure_contributes_only_its_caption():
    assert _words('<figure><img alt="chart of sales"><figcaption>Figure 1: Sales</figcaption></figure>') == [
        "Figure",
        "Sales",
    ]


def test_each_cell_is_its_own_block_with_its_address():
    d, c = _doc_cells(
        "<table><tr><td>Total</td><td>Due</td></tr><tr><td colspan=2>x y</td><td>z</td></tr></table>"
    )
    assert [(t.text, t.cell) for t in c] == [
        ("Total", (1, 0, 0)),
        ("Due", (1, 0, 1)),
        ("x", (1, 1, 0)),
        ("y", (1, 1, 0)),
        ("z", (1, 1, 2)),
    ]
    assert [b.kind for b in d.blocks] == ["cell"] * 4


def test_a_window_stops_at_a_cell():
    d, _ = _doc_cells("<table><tr><td>Total</td><td>Due</td></tr></table>")
    idx = [i for i, t in enumerate(d.tokens) if t.cls == "Word"]
    assert d.crosses_cell(idx[0], idx[1])
    assert not d.crosses_cell(idx[0], idx[0])


def test_a_window_may_cross_paragraphs_and_lines_but_not_a_cell_boundary():
    d, _ = _doc_cells("<p>Total</p><p>Due</p><p>a<br>b</p>")
    idx = [i for i, t in enumerate(d.tokens) if t.cls == "Word"]
    assert not d.crosses_cell(idx[0], idx[-1])
    d, _ = _doc_cells("<p>Total</p><table><tr><td>Due</td></tr></table>")
    idx = [i for i, t in enumerate(d.tokens) if t.cls == "Word"]
    assert d.crosses_cell(idx[0], idx[1])


def test_cells_of_nested_tables_have_their_own_tables():
    _, c = _doc_cells("<table><tr><td>a<table><tr><td>b</td></tr></table>c</td></tr></table>")
    assert [(t.text, t.cell[0]) for t in c] == [("a", 1), ("b", 2), ("c", 1)]


@pytest.mark.parametrize("hider", _HIDERS[:8])
def test_the_text_view_leaves_out_what_a_page_hides(hider):
    v = views.html(f"<p>Visible</p>{hider}<p>after</p>")
    assert "Secret" not in v.text and "Visible" in v.text and "after" in v.text


def test_the_text_view_leaves_out_alt_text():
    v = views.html('<p>a</p><img alt="Secret phrase"><p>b</p>')
    assert "Secret" not in v.text and "Secret" not in "".join(t.text for t in reader.read(v.html).tokens)
    v2 = views.html('<p>A caption</p><img src="x.png" alt="a chart of sales"/>')
    assert "a chart of sales" not in v2.text and "A caption" in v2.text


def test_the_visible_html_of_malformed_input_is_html():
    assert "Secret" not in views.html("<div hidden><p>Secret<p>more</div><p>x").html


def test_a_rowspan_holds_its_column_in_the_rows_below():
    _, c = _doc_cells(
        "<table><tr><td rowspan=2>A</td><td>B</td></tr><tr><td>C</td></tr>"
        "<tr><td colspan=2 rowspan=2>D</td><td>E</td></tr><tr><td>F</td></tr></table>"
    )
    assert [(t.text, t.cell[1:]) for t in c] == [
        ("A", (0, 0)),
        ("B", (0, 1)),
        ("C", (1, 1)),
        ("D", (2, 0)),
        ("E", (2, 2)),
        ("F", (3, 2)),
    ]


def test_image_elements_emit_typed_image_token_not_sentinel():
    assert [(t.cls, t.text) for t in reader.read("a<img src=x>b").tokens] == [
        ("Word", "a"),
        ("Image", ""),
        ("Word", "b"),
    ]
    doc = reader.read("<p>a<img src=x>b</p>")
    assert [(t.cls, t.text, t.canon) for t in doc.tokens] == [
        ("Word", "a", "a"),
        ("Image", "", ""),
        ("Word", "b", "b"),
    ]
    assert doc.text == "ab"
    assert [t.cls for t in reader.read("<p><img src=x></p>").tokens] == [reader.IMAGE]
    assert all(t.cls != reader.IMAGE for t in reader.read("<p>a&#xFDE0;b</p>").tokens)
    for html_in in (
        '<td><img alt="chart"></td>',
        "<img src=chart.png>",
        "<svg><rect/></svg>",
        "<picture><img src=x></picture>",
    ):
        assert [(t.cls, t.text, t.canon) for t in reader.read(html_in).tokens] == [("Image", "", "")]


def test_reader_never_raises_on_noncharacters_surrogates_pua():
    samples = [
        "a\ufdd0b",
        "<p>a\ufdd0b</p>",
        "\ufffe\uffff\U0010ffff",
        "<p>\ue000\U000f0000</p>",
        "x\ud800y\udfffz",
        "<p>x\ud800y</p>",
        "\u0301",
        "<p>\u0301</p>",
        " \u0301\u0308",
        "\u200b\u200c\u200d\u2060\ufeff",
        "<p>\u200b\u200c\u200d\u2060\ufeff</p>",
    ]
    for s in samples:
        doc = reader.read(s)
        assert isinstance(doc.text, str)
        toks = reader.tokenize(s)
        assert isinstance(toks, list)


def test_reader_never_raises_over_all_assigned_codepoints():
    assigned = [chr(cp) for cp in range(0x110000) if ucd.category(chr(cp)) != "Cn"]
    batch_size = 2000
    for i in range(0, len(assigned), batch_size):
        chunk = assigned[i : i + batch_size]
        assert isinstance(reader.read(" ".join(chunk)).text, str)
        assert isinstance(reader.read(" ".join(f"a{c}b" for c in chunk)).text, str)


def test_page_with_circled_superscript_marks_scores_without_error():
    (v,) = compare.score(
        {"html": _REAL_CIRCLED_PAGE},
        [_tests.test("p", _REAL_CIRCLED_GOLD)],
        raise_errors=True,
    )
    assert not v.why.startswith(compare.SCORER_ERROR)


@pytest.mark.parametrize("mark", ["②", "①", "⑩", "２"])
def test_a_non_ascii_digit_mark_after_a_letter_never_raises(mark):
    g = chain.tokens_of_gold("Leng")
    for html in (f"<p>Leng<sup>{mark}</sup></p>", f"<p>3250 m<sup>{mark}</sup></p>"):
        chain.match(g, chain.tokens_of_output(html), "Words", 0)


def _token_payload(tok: reader.Token) -> tuple:
    return tuple(
        getattr(tok, f.name)
        for f in dataclasses.fields(reader.Token)
        if f.name not in ("block", "line", "start", "end")
    )


def test_wrap_renumber_keeps_soft_and_math_probes():
    d = reader.read("<p>a\nb</p><p>x-<br>y</p>")
    spaces = [t for t in d.tokens if t.cls == reader.SPACE]
    assert [(t.text, t.soft) for t in spaces] == [(" ", True)]
    assert any(t.cls == reader.WRAP for t in d.tokens)

    dm = reader.read("<p>$x+1$</p><p>x-<br>y</p>")
    assert any(t.cls == reader.WRAP for t in dm.tokens)
    drawn = dm.tokens[dm.blocks[0].first : dm.blocks[0].last]
    assert [(t.cls, t.canon) for t in drawn] == [(reader.WORD, "x"), (reader.SYM, "+"), (reader.QTY, "1")]
    assert all(t.math is True for t in drawn)


@pytest.mark.parametrize(
    "body",
    [
        "<p>a\nb</p>",
        "<p>a\nb\nc</p>",
        "<p><b>alpha</b>\n<i>beta</i> 12 kg</p>",
        "<p>$x+1$\n$y-2$</p>",
        "<table><tr><td>a\nb</td><td>10<sup>2</sup></td></tr></table>",
    ],
)
@pytest.mark.parametrize("where", ["before", "after", "both"])
def test_relation_wrap_joined_anywhere_preserves_all_other_token_fields(body, where):
    base = reader.read(body)
    if where == "before":
        wrapped = reader.read(f"<p>x-<br>y</p>{body}")
        plain = reader.read(f"<p>xy</p>{body}")
        w_body = wrapped.tokens[wrapped.blocks[1].first + 1 :]
        p_body = plain.tokens[plain.blocks[1].first + 1 :]
    elif where == "after":
        wrapped = reader.read(f"{body}<p>x-<br>y</p>")
        plain = reader.read(f"{body}<p>xy</p>")
        w_body = wrapped.tokens[: wrapped.blocks[-1].first]
        p_body = plain.tokens[: plain.blocks[-1].first]
        assert w_body == base.tokens
        assert p_body == base.tokens
    else:
        wrapped = reader.read(f"<p>p-<br>q</p>{body}<p>x-<br>y</p>")
        plain = reader.read(f"<p>pq</p>{body}<p>xy</p>")
        w_body = wrapped.tokens[wrapped.blocks[1].first + 1 : wrapped.blocks[-1].first]
        p_body = plain.tokens[plain.blocks[1].first + 1 : plain.blocks[-1].first]

    assert any(t.cls == reader.WRAP for t in wrapped.tokens)
    assert not any(t.cls == reader.WRAP for t in plain.tokens)
    assert [_token_payload(t) for t in w_body] == [_token_payload(t) for t in base.tokens]
    assert [_token_payload(t) for t in p_body] == [_token_payload(t) for t in base.tokens]
    assert [_token_payload(t) for t in w_body] == [_token_payload(t) for t in p_body]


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
    (h,) = doc.headings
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
    t1, t2, t3, t4 = doc.tables
    assert t1 == records.TableInfo(id=1, in_figure=False, parent=None, cells=())
    assert t2 == records.TableInfo(id=2, in_figure=False, parent=None, cells=())
    assert (t3.id, t3.in_figure, t3.parent) == (3, False, None)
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
    assert (t4.id, t4.in_figure, t4.parent) == (4, True, None)
    (c_fig,) = t4.cells
    assert c_fig.in_figure is True
    assert _span_text(doc, c_fig.first, c_fig.last) == "InFig"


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
    outer, inner = doc.tables
    assert inner.parent == (1, 0, 3)
    (inner_cell,) = inner.cells
    assert inner_cell.block_tags == ()
    assert _span_text(doc, inner_cell.first, inner_cell.last) == "inner"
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
def test_structural_fields_identical_for_page_and_gold(html):
    as_page = reader.read(html)
    as_gold_toks = reader.tokenize(html)
    assert as_page.tokens == as_gold_toks


def test_shared_tree_unmutated_across_all_readings():
    fixture_paths = sorted(glob.glob("tests/**/*.html", recursive=True))
    rand_pages = _random_html_pages(2000)
    pages = [open(p, encoding="utf-8").read() for p in fixture_paths] + rand_pages
    assert pages and pages[-2000:] == rand_pages

    for h in pages:
        htmltree.parse_readonly.cache_clear()
        root = htmltree.parse_readonly(h)
        before = _snapshot(root)
        reader.read(h)
        chain.tokens_of_output(h, in_cell=False)
        chain.tokens_of_output(h, in_cell=True)
        tables.of(views.html(h))
        after = _snapshot(root)
        with witness_check(locals()):
            assert after == before, "shared ET tree was mutated during reading"


@pytest.mark.parametrize("x", _FORMER_PLACEHOLDERS)
@pytest.mark.parametrize(
    "template",
    [
        "a{x}b",
        "5{x}",
        "{x}5 kg",
        "x{x}²{x}",
        "$x$ {x} \\$5",
        "see\n{x}\nmore",
        "[ ] {x} ①{x}",
        "√{x}2",
        "{x}{x}{x}",
    ],
)
def test_a_former_placeholder_in_both_gold_and_page_is_ordinary_text(x, template):
    text = template.format(x=x)
    page_str = text.replace("\n", "<br>") if "\n" in text else text
    for point in _ALL_POINTS:
        with witness_check(locals()):
            if x in _DROPPED:
                assert found(text, page_str, point) == found(
                    text.replace(x, ""), page_str.replace(x, ""), point
                )
            else:
                assert found(text, page_str, point), (point, text)
    if x in _DROPPED:
        assert x not in _texts(chain.tokens_of_gold(text)) and x not in _texts(
            chain.tokens_of_output(f"<p>{page_str}</p>")
        )
        return
    assert x in _texts(chain.tokens_of_gold(text)) and x in _texts(
        chain.tokens_of_output(f"<p>{page_str}</p>")
    )


@pytest.mark.parametrize("x", _FORMER_PLACEHOLDERS)
@pytest.mark.parametrize("other", ["$", "\\$", "", " ", "<sup>1</sup>", "\u2029", "a", "5", "$x$", "͸"])
@pytest.mark.parametrize("point", _ALL_POINTS)
def test_a_former_placeholder_is_not_what_it_used_to_stand_for(x, other, point):
    if x in _DROPPED:
        for gold, page_str in ((f"a{x}b", f"a{other}b"), (f"a{other}b", f"a{x}b"), (f"5 {x}", f"5 {other}")):
            assert found(gold, page_str, point) == found(gold.replace(x, ""), page_str.replace(x, ""), point)
        return
    assert not found(f"a{x}b", f"a{other}b", point)
    assert not found(f"a{other}b", f"a{x}b", point)
    assert not found(f"5 {x}", f"5 {other}", point)


@pytest.mark.parametrize(
    "x, y",
    [(a, b) for a in _FORMER_PLACEHOLDERS for b in _FORMER_PLACEHOLDERS if a != b],
)
def test_two_former_placeholders_are_two_different_characters(x, y):
    for point in _ALL_POINTS:
        with witness_check(locals()):
            if x in _DROPPED or y in _DROPPED:
                assert found(f"p{x}q", f"p{y}q", point) == found(
                    f"p{x}q".replace(x, "") if x in _DROPPED else f"p{x}q",
                    f"p{y}q".replace(y, "") if y in _DROPPED else f"p{y}q",
                    point,
                )
            else:
                assert not found(f"p{x}q", f"p{y}q", point)


@pytest.mark.parametrize("x", _FORMER_PLACEHOLDERS)
def test_a_line_that_holds_every_stand_in_candidate_still_reads_its_literals(x):
    crowd = "".join(chr(c) for c in range(0x378, 0x400) if not chr(c).isprintable())
    text = f"a{x}{crowd}b m<sup>2</sup>{x}\u0378 \\$5 $y$"
    toks = chain.tokens_of_output(f"<p>{text}</p>")
    got = "".join(t.text for t in toks)
    assert (x in got) == (x not in _DROPPED) and crowd in got and "\u0378" in got
    assert found(text.replace("<sup>2</sup>", "\u00b2"), text, "Words")


@pytest.mark.parametrize("stand_in, dollars", [("¦¨¯´¸»¿¡«∞∂∆¤§¶", False), ("¦¨¯´¸»¿¡«∞∂∆", True)])
@given(_LINES, st.data())
@_OPT
def test_scoring_is_the_same_with_the_odd_characters_read_as_ordinary_text(stand_in, dollars, parts, data):
    if not dollars:
        parts = [x for x in parts if "$" not in x]
        if not parts:
            return
    swap = str.maketrans(dict(zip(_ODD, stand_in, strict=False)))
    gold = _join(parts)
    page_parts = list(parts)
    if data.draw(st.booleans()) and len(page_parts) > 1:
        page_parts.pop(data.draw(st.integers(0, len(page_parts) - 1)))
    if data.draw(st.booleans()):
        page_parts.reverse()
    page_str = _join(page_parts)
    gold_plain = gold.replace("<sup>2</sup>", "\u00b2").replace("<br>", "\n")
    for point in _ALL_POINTS:
        with witness_check(locals()):
            assert found(gold_plain, page_str, point) == found(
                gold_plain.translate(swap),
                page_str.translate(swap),
                point,
            ), (gold_plain, page_str, point)


@given(st.lists(st.sampled_from(_ODD + ["a", "b", "5", "12", "k"]), min_size=1, max_size=12), st.booleans())
@_OPT
def test_every_token_gets_its_original_characters_back(parts, with_sup):
    text = " ".join(parts)
    page_str = f"<p>{text}" + ("<sup>7</sup>" if with_sup else "") + "</p>"
    for toks, want in (
        (chain.tokens_of_gold(text), text),
        (chain.tokens_of_output(page_str), text + ("7" if with_sup else "")),
    ):
        got = "".join("".join(t.text for t in toks if t.cls != chain.BREAK).split())
        with witness_check(locals()):
            assert got == "".join(want.split())


def test_nul_character_is_not_a_word_separator():
    assert _p("resign", "re\x00sign", 0)


@pytest.mark.parametrize(
    "start",
    ["<html><head><title>t", "<title>t<body>", "<html><head><title>t<meta>", "<TITLE>t"],
)
def test_an_unclosed_title_does_not_hide_the_page(start):
    page_str = start + "<p>aaa <b>aaaa</b> aaaaa</p>"
    assert _p("aaa aaaa aaaaa", page_str, 0, raw=True), page_str


def test_a_closed_title_still_hides_its_text():
    assert not _p("tt secret", "<html><head><title>tt secret</title></head><p>aaa</p>", 0, raw=True)
    html = "<html><head><title>Report</title><meta charset='utf-8'></head><body><p>Report</p></body></html>"
    assert views.text(html).split() == ["Report"]


@pytest.mark.parametrize(
    "html_in",
    ["<p>x <![CDATA[a>b]]>c y</p>", "<![CDATA[aaa]]>", "<p>x</p><![CDATA[aaa]]><p>y</p>"],
)
def test_cdata_reads_the_same_in_the_format_reader_and_the_text_view(html_in):
    text = views.html(html_in).text
    got = fold.tokens_to_marked(reader.read(html_in).tokens).text
    assert got == fold.fold_chars(text), html_in
    if "a>b" in html_in:
        assert "b]]>c" in text and "CDATA" not in text and "a>" not in text, text
        assert got == "xb]]>cy"


def test_form_value_reads_as_text():
    assert "ZQX184001TOKEN" in views.text('<input type="text" value="ZQX184001TOKEN"/>')


def test_image_alt_is_text():
    assert "Figure 13: caption" in views.text('<img src="x.png" alt="Figure 13: caption"/>')


def test_doctype_is_not_text():
    assert views.text("<!DOCTYPE html>\n<html><body><p>6</p></body></html>").strip().startswith("6")


def test_less_than_sign_is_not_a_tag():
    assert "0.05" in views.text("<p>P < 0.05 and the rest of the page</p>")


def test_a_less_than_sign_before_a_letter_does_not_swallow_the_blocks_after_it():
    html = "<p>p <q</p><p>Total due</p><p>r> s</p>"
    assert views.text(html).split() == ["p", "<q", "Total", "due", "r>", "s"]
    assert text_claims.found(schema.Text("Total due", 0), views.html(html))[0]


def test_a_comment_leaves_no_space():
    assert views.text("<p>12<!-- a note -->5</p>").strip() == "125"
    assert text_claims.found(schema.Number("125"), views.html("<p>12<!-- -->5</p>"))[0]


@pytest.mark.parametrize(
    "html",
    [
        "<p>Total<o:p></o:p> due</p>",
        "<p><w:sdt>Total</w:sdt> due<o:p/></p>",
    ],
)
def test_a_namespaced_tag_is_dropped_like_any_tag(html):
    assert views.text(html).split() == ["Total", "due"]


@pytest.mark.parametrize(
    "html",
    [
        '<p><a title="x>y">Total</a> due</p>',
        "<p><span title='a>b' class=\"c\">Total</span> due</p>",
    ],
)
def test_a_greater_than_sign_in_a_quoted_attribute_does_not_end_the_tag(html):
    assert views.text(html).split() == ["Total", "due"]


@pytest.mark.parametrize(
    "form",
    ["\ue000", "&#xe000;", "&#57344;", "\ue800", "&#xe800;", "\ufffe", "&#xfffe;", "&#65534;"],
)
def test_page_with_pua_or_noncharacter_reads_same_as_drawn_text(form):
    html = f"<p>alpha {form} beta</p>"
    doc = reader.read(html)
    v = views.html(html)
    is_nonchar = form in ("\ufffe", "&#xfffe;", "&#65534;")
    expected_text = "alpha beta" if is_nonchar else html_mod.unescape(f"alpha {form} beta")
    assert doc.text == expected_text
    assert [t.text for t in v.tokens()] == [t.text for t in doc.tokens]
    assert [ln.text for ln in page.lines(v)] == [expected_text]
    assert text_claims.found(schema.Text("alpha beta", 0, exact_case=True), v)[0]
    if is_nonchar:
        math_doc = reader.read(f"<p>{form} $x$</p>")
        assert [(t.cls, t.text, t.math) for t in math_doc.tokens] == [("Word", "x", True)]
        assert [t.text for t in views.html(f"<p>{form} $x$</p>").tokens()] == ["x"]


@pytest.mark.parametrize("form", ["\ufffc", "&#xfffc;", "&#65532;"])
def test_page_with_u_fffc_reads_same_as_drawn_text(form):
    html = f"<p>a {form} b</p>"
    doc = reader.read(html)
    v = views.html(html)
    assert [(t.cls, t.text) for t in doc.tokens] == [
        ("Word", "a"),
        ("Space", " "),
        ("Sym", "\ufffc"),
        ("Space", " "),
        ("Word", "b"),
    ]
    assert [t.text for t in v.tokens()] == [t.text for t in doc.tokens]
    assert [ln.text for ln in page.lines(v)] == ["a \ufffc b"]


def test_list_item_kind_stays_within_list_item_span():
    ol_p = views.html("<ol>\n<li>\n<p>Wash sample</p>\n</li>\n<li>\n<p>Dry sample</p>\n</li>\n</ol>\n")
    assert [(ln.kind, ln.text) for ln in page.lines(ol_p)] == [("ol", "Wash sample"), ("ol", "Dry sample")]
    empty_li = views.html("<ol><li></li></ol><p>Hello</p>")
    assert [(ln.kind, ln.text) for ln in page.lines(empty_li)] == [(None, "Hello")]


@pytest.mark.parametrize("form", [tags.EDGE, f"&#x{ord(tags.EDGE):x};", f"&#{ord(tags.EDGE)};"])
def test_page_with_edge_char_does_not_forge_math_or_script_edge(form):
    e = tags.EDGE
    plain = reader.read(f"<p>a {form} b</p>")
    assert plain.text == f"a {e} b"
    assert [(t.cls, t.text) for t in plain.tokens] == [
        ("Word", "a"),
        ("Space", " "),
        ("Sym", e),
        ("Space", " "),
        ("Word", "b"),
    ]
    with_math = reader.read(f"<p>$x$ {form} <sup>2</sup></p>")
    assert [(t.cls, t.text) for t in with_math.tokens] == [
        ("Word", "x"),
        ("Space", " "),
        ("Sym", e),
        ("Space", " "),
        ("Qty", "2"),
    ]
    assert [t.text for t in views.html(f"<p>$x$ {form} <sup>2</sup></p>").tokens()] == [
        "x",
        " ",
        e,
        " ",
        "2",
    ]


PREFIXES = st.sampled_from(["a <x", "p <q", "0 <n", "val <foo"])

WORDS = st.sampled_from(["Secret", "Alpha", "Report", "Summary"])


@given(PREFIXES, WORDS)
def test_every_view_sees_the_same_elements_as_reader_on_stray_lt(prefix, word):
    """On pages where a stray `<` precedes a real tag, every view (`views.html`/`present`, `table_shape`,
    `list_markers`, `headings`, `blank_fields`, `no_excess`, and `figure`) parses the exact same
    elements as `reader.read`."""
    img_page = f'<p>{prefix} <img alt="{word}"></p>'
    v_img = views.html(img_page)
    assert word not in v_img.html
    assert word not in reader.read(v_img.html).text
    assert not passes(schema.Present(schema.Text(word, 0)), img_page)
    assert figure.alt_images(v_img) == 1
    assert passes(figure.AltText(), img_page)
    assert passes(figure.FigureText(schema.Text(word, 0)), img_page)
    assert passes(figure.FigureText(schema.Latex(r"x^2")), f'<p>{prefix} <img alt="x^2"></p>')

    tbl_page = f"<p>{prefix} <table><tr><td>100</td></tr></table></p>"
    (_tbl,) = reader.read(tbl_page).tables
    assert not passes(table_shape.MaxTables(0), tbl_page)
    assert passes(table_shape.MaxTables(1), tbl_page)
    blk_cell_page = f"<table><tr><td>{prefix} <p>inner</p></td></tr></table>"
    assert not passes(table_shape.NoBlockInCell(), blk_cell_page)

    list_page = f"<p>{prefix} <ol><li>{word} item</li></ol></p>"
    (_lst,) = reader.read(list_page).lists
    assert passes(list_markers.ListMarkers((f"{word} item",)), list_page)

    head_page = f"<p>{prefix} <h1>{word}</h1><h2>Sub</h2></p>"
    _h1, _h2 = reader.read(head_page).headings
    assert page.heading_texts(head_page)[0] == (1, word)
    assert passes(headings.HeadingLevels((word, "Sub"), (0, 1)), head_page)

    bf_page = f"<p>{prefix} <p>Name: <span hidden>filled</span></p><p>Next: done</p></p>"
    assert "filled" not in reader.read(bf_page).text
    assert passes(
        blank_fields.BlankField(schema.Text("Name:", 0), stops=(schema.Text("Next:", 0),)),
        bf_page,
    )

    run = " ".join(f"w{i}" for i in range(20))
    ne_page = f"<p>{run}</p><p>{prefix} <figure><p>{run}</p></figure></p>"
    assert passes(no_excess.NoExcessRepeats(run, 16), ne_page)
