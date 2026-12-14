"""Relation of the one HTML parser for `format` (M931; Wave 1 Step 3): `marks.read` walks the reader's
WHATWG HTML5 parse (`reading/reader/htmltree.parse_readonly`), so any two pages that parse to the same
WHATWG tree (misnested tags, unclosed tags, comments, script/style content, doctype, stray `<` and `&`)
give `format` the same verdict as the reader-equivalent page, in both directions (positive and negative).
"""

import string

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, more_evidence, passes, relation
from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.scorers.unit_tests import layout_format

LETTERS = st.text(string.ascii_lowercase, min_size=3, max_size=7)
TRIPLE = st.lists(LETTERS, min_size=3, max_size=3, unique=True).map(
    lambda ws: (ws[0] + " ", ws[1], " " + ws[2])
)


def fmt(before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def _cases(before: str, span: str, after: str) -> list[tuple[str, str, str, layout_format.Format, bool]]:
    """`(label, raw_html, canonical_html, test, expected)` pairs whose two HTML strings parse to the same
    WHATWG tree (as `htmltree.parse_readonly(..., stray_lt=True)` reads them), covering both positive and
    negative directions."""
    a = after.strip()
    canon_bold = f"<p>{before}<b>{span}</b>{after}</p>"
    pos_bold = fmt(before, span, after, kind="bold")
    neg_bold = fmt(before, span, after, absent="bold")
    return [
        # 1. Misnested formatting elements (WHATWG Adoption Agency Algorithm)
        (
            "misnested-b-i-pos-bold",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            fmt(before, span, f" {a}", kind="bold"),
            True,
        ),
        (
            "misnested-b-i-pos-italic",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            fmt(None, a, None, kind="italic"),
            True,
        ),
        (
            "misnested-b-i-neg-bold-after",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            fmt(f"{span} ", a, None, absent="bold"),
            True,
        ),
        (
            "misnested-b-i-pos-bold-after-fail",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            fmt(f"{span} ", a, None, kind="bold"),
            False,
        ),
        # Non-formatting <ins> crossed by <i>: WHATWG closes <ins> without reopening it
        (
            "misnested-i-ins-pos-fail",
            f"<p>{before}<i><ins>{span}</i> {a}</ins></p><p><b>9999</b></p>",
            f"<p>{before}<i><ins>{span}</ins></i> {a}</p><p><b>9999</b></p>",
            fmt(f"{span} ", a, None, kind="inserted"),
            False,
        ),
        (
            "misnested-i-ins-neg-pass",
            f"<p>{before}<i><ins>{span}</i> {a}</ins></p><p><b>9999</b></p>",
            f"<p>{before}<i><ins>{span}</ins></i> {a}</p><p><b>9999</b></p>",
            fmt(f"{span} ", a, None, absent="inserted"),
            True,
        ),
        # 2. Unclosed tags & block auto-closing <p>
        ("unclosed-p-pos", f"<p>{before}<b>{span}</b>{after}", canon_bold, pos_bold, True),
        ("unclosed-p-neg", f"<p>{before}<b>{span}</b>{after}", canon_bold, neg_bold, False),
        (
            "block-pre-closes-p-span-pos-fail",
            f'<p><span style="font-weight:bold"><pre>{span}</pre></span></p><p><i>9999</i></p>',
            f"<p></p><pre>{span}</pre><p><i>9999</i></p>",
            fmt(None, span, None, kind="bold"),
            False,
        ),
        (
            "block-pre-closes-p-span-neg-pass",
            f'<p><span style="font-weight:bold"><pre>{span}</pre></span></p><p><i>9999</i></p>',
            f"<p></p><pre>{span}</pre><p><i>9999</i></p>",
            fmt(None, span, None, absent="bold"),
            True,
        ),
        (
            "unclosed-title-pos",
            f"<html><head><title>t<p>{before}<b>{span}</b>{after}</p>",
            f"<div>t<p>{before}<b>{span}</b>{after}</p></div>",
            pos_bold,
            True,
        ),
        # 3. Comments (closed, unclosed, processing instruction, CDATA in HTML body)
        (
            "closed-comment-pos",
            f"<p>{before}<!-- <b>{span}</b> --><b>{span}</b>{after}</p>",
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "closed-comment-neg",
            f"<p>{before}<!-- <b>{span}</b> --><b>{span}</b>{after}</p>",
            canon_bold,
            neg_bold,
            False,
        ),
        (
            "unclosed-comment-hides",
            f"<p>intro</p><!-- <p>{before}<b>{span}</b>{after}</p>",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        (
            "bogus-pi-pos",
            f'<?xml version="1.0"?><p>{before}<b>{span}</b>{after}</p>',
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "bogus-cdata-pos",
            f"<p>{before}<![CDATA[hidden]]><b>{span}</b>{after}</p>",
            canon_bold,
            pos_bold,
            True,
        ),
        # 4. Script and style content (closed and unclosed)
        (
            "closed-script-style-pos",
            f'<script>var x = "<b>{span}</b>";</script><style>.a{{font-weight:bold}}</style>{canon_bold}',
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "closed-script-style-neg",
            f'<script>var x = "<b>{span}</b>";</script><style>.a{{font-weight:bold}}</style>{canon_bold}',
            canon_bold,
            neg_bold,
            False,
        ),
        (
            "hidden-title-mark-no-evidence",
            f"<head><title><b>9999</b></title></head><p>{before}{span}{after}</p>",
            f"<p>{before}{span}{after}</p>",
            neg_bold,
            False,
        ),
        (
            "hidden-script-mark-no-evidence",
            f"<script><b>9999</b></script><p>{before}{span}{after}</p>",
            f"<p>{before}{span}{after}</p>",
            neg_bold,
            False,
        ),
        (
            "unclosed-script-hides",
            f"<p>intro</p><script>{before}<b>{span}</b>{after}",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        (
            "unclosed-style-hides",
            f"<p>intro</p><style>{before}<b>{span}</b>{after}",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        # 5. Doctype
        ("doctype-pos", f"<!DOCTYPE html>{canon_bold}", canon_bold, pos_bold, True),
        ("doctype-neg", f"<!DOCTYPE html>{canon_bold}", canon_bold, neg_bold, False),
        # 6. Stray < and &
        (
            "stray-lt-amp-pos",
            f"<p>x <y {before}<b>{span}</b>{after} c&d</p>",
            f"<p>x &lt;y {before}<b>{span}</b>{after} c&amp;d</p>",
            pos_bold,
            True,
        ),
        (
            "stray-lt-amp-neg",
            f"<p>x <y {before}<b>{span}</b>{after} c&d</p>",
            f"<p>x &lt;y {before}<b>{span}</b>{after} c&amp;d</p>",
            neg_bold,
            False,
        ),
        # 7. Foreign content breakout in <math>
        (
            "math-breakout-pos",
            f"<p>{before}<math><b>{span}</b></math>{after}</p>",
            f"<p>{before}<math></math><b>{span}</b>{after}</p>",
            pos_bold,
            True,
        ),
        (
            "math-breakout-neg",
            f"<p>{before}<math><b>{span}</b></math>{after}</p>",
            f"<p>{before}<math></math><b>{span}</b>{after}</p>",
            neg_bold,
            False,
        ),
    ]


@relation(
    HOLDS,
    domain="28 WHATWG-equivalent page pairs (misnested formatting and non-formatting tags, unclosed tags "
    "and block auto-close, closed/unclosed/bogus comments and CDATA, closed/unclosed script and "
    "style and hidden-mark evidence, doctype, stray < and &, foreign-content breakout) x positive "
    "and negative format tests, both directions",
    pool=None,
)
@given(TRIPLE, st.integers(0, 27))
def test_whatwg_equivalent_pages_give_format_the_same_verdict(triple, idx):
    """Any two pages that parse to the same WHATWG HTML5 tree under the reader's one parser (`htmltree.parse`)
    give `format` the same verdict, positive and negative, in both directions: misnested tags, unclosed tags,
    comments, script/style content, doctype, stray `<` and `&`, and foreign-content breakout. [M931]
    Why it matters for a score: `format` walks the reader's one parse instead of a second stdlib HTMLParser
    with regex pre-patches, so malformed HTML has one reading across every test type."""
    before, span, after = triple
    label, raw_html, canon_html, test, expected = _cases(before, span, after)[idx]
    v_raw = passes(test, raw_html)
    v_canon = passes(test, canon_html)
    assert v_raw is expected, (label, raw_html, v_raw, expected)
    assert v_canon is expected, (label, canon_html, v_canon, expected)
    assert v_raw is v_canon, (label, raw_html, canon_html, v_raw, v_canon)


@more_evidence(pool=None)
def test_marks_read_reuses_the_readers_cached_parse_without_reparsing():
    """`format_mark` reads marks directly from the reader's cached parse without reparsing HTML. [M931]
    Why it matters for a score: sharing the cached WHATWG parse guarantees `format` and `reader.read` read the
    exact same tree with no second parse pass."""
    h = "<p>the <b>total</b> due and <i>tax</i></p>"
    htmltree.parse_readonly.cache_clear()
    reader.read(h)
    before = htmltree.parse_readonly.cache_info()
    ok, _ = layout_format.format_mark(fmt("the ", "total", " due", kind="bold"), views.html(h))
    after = htmltree.parse_readonly.cache_info()
    assert ok
    assert after.misses == before.misses, (
        f"format_mark reparsed instead of hitting cache: {before} -> {after}"
    )
