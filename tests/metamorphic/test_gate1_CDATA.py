"""Gate 1, row CDATA (blocks CI): in an HTML body `<![CDATA[aaa]]>` is a bogus comment (design §2, the WHATWG
parser) and is HIDDEN: every text path (present, absent, order, repeat) and the format reader drop
it, in both states of
`alt_text_out`, and the text and the marks next to it stay intact. In SVG and MathML foreign content
CDATA is a real section:
its text is visible there, to every reader. The fix is the format reader (`marks.read`), not `views`."""

from omni_parse_bench.scorers.unit_tests import layout_format
import pytest

from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.reader import markmap
from omni_parse_bench.scorers.unit_tests import runners as R

from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims

pytestmark = pytest.mark.row("CDATA")

LIT = "<![CDATA[aaa]]>"
BOTH = pytest.mark.parametrize("alt", [True, False], ids=["alt_text_out", "alt_text_in"])


def run(kind, params, html, alt):
    return R.TYPES[kind][1](params, views.html(html))[0]


def present(gold, html, alt, k=0, absent=False):
    return run("present", text_claims.Present(text_claims.Text(gold, k), absent=absent), html, alt)


def texts(html, alt):
    return (
        views.html(html).text,
        markmap.fold_chars(views.html(html).text),
        markmap.tokens_to_marked(reader.read(html).tokens).text,
    )


HTML_PAGES = [
    f"<p>x {LIT} y</p>",
    f"<p>x</p>{LIT}<p>y</p>",
    f"{LIT}<p>x y</p>",
    f"<p>x {LIT}y</p>",
    f"<p>x <b>tot</b>{LIT}<i>al</i> y</p>",
]


@BOTH
@pytest.mark.parametrize("html", HTML_PAGES)
def test_gate1_CDATA_both_readers_drop_it_in_an_html_body(html, alt):
    text, folded, fmt_text = texts(html, alt)
    assert "cdata" not in fmt_text.lower() and "aaa" not in fmt_text, fmt_text
    assert "CDATA" not in text and "aaa" not in text, text
    assert fmt_text == folded


@BOTH
@pytest.mark.parametrize("html", HTML_PAGES[:4])
def test_gate1_CDATA_the_text_around_it_is_intact_and_joins_across_it(html, alt):
    assert present("x", html, alt) and present("y", html, alt)
    assert not present(LIT, html, alt)
    assert not present("aaa", html, alt)


@BOTH
def test_gate1_CDATA_present_finds_a_gold_across_it(alt):
    assert present("x y", f"<p>x {LIT} y</p>", alt)
    assert not present("x aaa y", f"<p>x {LIT} y</p>", alt)
    assert not present("x <![CDATA[aaa]]> y", f"<p>x {LIT} y</p>", alt)


@BOTH
def test_gate1_CDATA_absent_does_not_see_it(alt):
    reading = "Chapter 4 <![CDATA[aaa]]> harbor night"
    assert present(reading, f"<p>Chapter 4 {LIT} harbor night</p>", alt, absent=True)
    assert not present("Chapter 4 harbor night", f"<p>Chapter 4 {LIT} harbor night</p>", alt, absent=True)


@BOTH
def test_gate1_CDATA_order_and_repeat_do_not_see_it(alt):
    page = f"<p>alpha</p><p>{LIT}</p><p>omega</p>"
    assert run("order", text_claims.Order("alpha", "omega", 0), page, alt)
    assert not run("order", text_claims.Order("alpha", LIT, 0), page, alt)
    assert not run("repeat", repeat.Repeat(text_claims.Text(LIT, 0), 1), f"<p>{LIT}</p>", alt)
    assert run("repeat", repeat.Repeat(text_claims.Text("x", 0), 2), f"<p>x {LIT}</p><p>{LIT} x</p>", alt)


def fmt(before, span, after, kind=None, absent=None):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


@BOTH
def test_gate1_CDATA_format_keeps_the_marks_and_the_context_around_it(alt):
    page = f"<p>x {LIT} <b>total</b> due</p>"
    assert run("format", fmt("x ", "total", " due", "bold"), page, alt)
    assert not run("format", fmt("x ", "total", " due", "italic"), page, alt)
    assert not run("format", fmt("x ", "total", " due", "bold"), f"<p>x {LIT} total due</p>", alt)
    assert not run("format", fmt("x <![CDATA[aaa]]> ", "total", " due", "bold"), page, alt)
    split = f"<p><b>tot</b>{LIT}<b>al</b></p>"
    assert run("format", fmt(None, "total", None, "bold"), split, alt)


@BOTH
def test_gate1_CDATA_probe_fm_cdata_page(alt):
    page = "<![CDATA[x]]><?xml v?><p>a<b the <b>total</b> due</p>"
    assert run("format", fmt("the ", "total", " due", "bold"), page, alt)


# --- foreign content: CDATA is a real section there, and visible to every reader
FOREIGN = ["<svg><text>x <![CDATA[aaa]]> y</text></svg>", "<math><mi><![CDATA[aaa]]></mi></math>"]


@BOTH
@pytest.mark.parametrize("html", FOREIGN)
def test_gate1_CDATA_in_svg_or_mathml_its_text_is_visible_to_both_readers(html, alt):
    text, folded, fmt_text = texts(html, alt)
    assert "aaa" in text and "CDATA" not in text, text
    assert "aaa" in fmt_text and "cdata" not in fmt_text.lower(), fmt_text
    assert fmt_text == folded


@BOTH
def test_gate1_CDATA_in_svg_present_finds_the_content_not_the_markers(alt):
    page = "<svg><text>x <![CDATA[aaa]]> y</text></svg>"
    assert present("x aaa y", page, alt)
    assert not present("x <![CDATA[aaa]]> y", page, alt)
