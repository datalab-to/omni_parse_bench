"""Linear pre-scan cap enforcement before `html5lib.parse` in `views.html`."""

from __future__ import annotations

import html5lib
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.answers import answer, fixture_tests
from support.work_lines import assert_linear_work

from omni_parse_bench import score
from omni_parse_bench.reading import caps, views
from omni_parse_bench.reading.reader import htmltext, rawscan
from omni_parse_bench.scorers.unit_tests import degenerate


def _clear_caches() -> None:
    views._html_cached.cache_clear()
    htmltext.visible_views.cache_clear()


@pytest.mark.parametrize(
    "make_under,make_over,want_msg",
    [
        (
            lambda: "<div>" * caps.MAX_DEPTH + "x" + "</div>" * caps.MAX_DEPTH,
            lambda: "<div>" * (caps.MAX_DEPTH + 1) + "x" + "</div>" * (caps.MAX_DEPTH + 1),
            f"nesting deeper than {caps.MAX_DEPTH} elements",
        ),
        (
            lambda: "</i>" * caps.MAX_UNCLOSED + "x",
            lambda: "</i>" * (caps.MAX_UNCLOSED + 1) + "x",
            f"more than {caps.MAX_UNCLOSED:,} unbalanced formatting elements",
        ),
    ],
)
def test_cap_boundary_metamorphic_skips_html5lib_over_cap(
    monkeypatch, make_under, make_over, want_msg: str
) -> None:
    under_html = make_under()
    over_html = make_over()
    _clear_caches()

    # Over the cap: linear pre-scan returns `over_cap` without calling `html5lib.parse`.
    called = 0
    real_parse = html5lib.parse

    def guarded_parse(*args, **kwargs):
        nonlocal called
        called += 1
        return real_parse(*args, **kwargs)

    monkeypatch.setattr(html5lib, "parse", guarded_parse)
    assert degenerate.check(over_html) == want_msg
    v_over = views.html(over_html)
    assert v_over.over_cap == want_msg
    assert called == 0

    # At the exact cap: NOT degenerate, parsed normally by `html5lib.parse`.
    assert rawscan.measure(under_html)[-1] is None
    v_under = views.html(under_html)
    assert v_under.over_cap is None
    assert called > 0


@given(
    tags=st.lists(
        st.sampled_from(["<b>", "</b>", "<i>", "</i>", "<p>", "</p>", "<span>", "</span>", "x", " "]),
        min_size=1,
        max_size=40,
    )
)
@settings(max_examples=120, deadline=None)
def test_under_cap_pages_match_visible_views_identically(tags: list[str]) -> None:
    from omni_parse_bench.reading.reader.htmltree import serialize_body

    html = "".join(tags)
    assert rawscan.measure(html)[-1] is None
    _clear_caches()
    v = views.html(html)
    _clean, visible, _kept, images, alt_page = htmltext.visible_views(html)
    assert v.over_cap is None
    assert (v.text, v.images, v.alt_page) == (visible, images, alt_page)
    r_orig = html5lib.parse(html, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    r_view = html5lib.parse(v.html, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    assert serialize_body(r_orig) == serialize_body(r_view)


def test_fixture_suite_under_caps_and_preserves_views() -> None:
    seen: set[str] = set()
    for t in fixture_tests():
        if t.output_type != "html":
            continue
        html = answer(t).get("html", "")
        if not html or html in seen:
            continue
        seen.add(html)
        assert rawscan.measure(html)[-1] is None
        _clear_caches()
        v = views.html(html)
        clean, visible, kept, images, alt_page = htmltext.visible_views(html)
        assert v.over_cap is None
        assert (v.html, v.text, v.kept, v.images, v.alt_page) == (clean, visible, kept, images, alt_page)
        [verdict] = score({"html": html}, [t])
        assert verdict.result in ("pass", "fail")


@pytest.mark.parametrize(
    "html",
    [
        '<div title="a<b">' * 210 + "x",
        "<div title='a<b'>" * 210 + "x",
        '<b title="a<b">' * 2500 + "x",
        "<b title='a<b'>" * 2500 + "x",
        "<div/>" * 210 + "x",
        "<b/>" * 2500 + "x",
        '<div a=1"b>' + "<div>" * 210 + "x",
        "<div a=1'b>" + "<div>" * 210 + "x",
        "<nobr>" * 2500 + "x",
        "<strike>" * 2500 + "x",
    ],
    ids=[
        "div_dquote_lt",
        "div_squote_lt",
        "b_dquote_lt",
        "b_squote_lt",
        "div_selfclose",
        "b_selfclose",
        "unquoted_dquote_bypass",
        "unquoted_squote_bypass",
        "nobr_unclosed",
        "strike_unclosed",
    ],
)
def test_rawscan_adversarial_bypasses_caught_without_html5lib(monkeypatch, html: str) -> None:
    _clear_caches()
    called = 0
    real_parse = html5lib.parse

    def guarded_parse(*args, **kwargs):
        nonlocal called
        called += 1
        return real_parse(*args, **kwargs)

    monkeypatch.setattr(html5lib, "parse", guarded_parse)
    over = degenerate.check(html)
    assert over is not None
    assert views.html(html).over_cap == over
    assert called == 0


@pytest.mark.parametrize(
    "html",
    [
        "<!-- " + "<div>" * 210 + " -->x",
        "<script>" + "<div>" * 210 + "</script>x",
        "<style>" + "<div>" * 210 + "</style>x",
        "<textarea>" + "<div>" * 210 + "</textarea>x",
        "<title>" + "<div>" * 210 + "</title>x",
        "<![CDATA[" + "<div>" * 210 + "]]>x",
        "<br/>" * 250 + "x",
        '<img src="x"/>' * 250 + "x",
    ],
    ids=["comment", "script", "style", "textarea", "title", "cdata", "void_br", "void_img"],
)
def test_rawscan_skips_non_tag_bodies_and_void_selfclose(html: str) -> None:
    raw_text_len, depth, peak_unclosed, stray_closes, _elements, _groups, over = rawscan.measure(html)
    assert over is None
    assert raw_text_len >= 0
    assert depth <= caps.MAX_DEPTH
    assert peak_unclosed <= caps.MAX_UNCLOSED
    assert stray_closes <= caps.MAX_UNCLOSED


@pytest.mark.parametrize(
    "unit",
    ['<div title="a<b">', "<div/>", "<b/>", '<div title="unclosed', "<div "],
    ids=["attr_lt", "div_selfclose", "b_selfclose", "unclosed_quote", "no_gt"],
)
def test_rawscan_markup_is_linear_on_adversarial_inputs(unit: str) -> None:
    assert_linear_work(
        lambda n: lambda: rawscan.measure(unit * n + "x"),
        sizes=(1000, 2000, 4000),
        per_unit=260,
    )


def _html5lib_body_depth(html: str) -> int:
    from omni_parse_bench.reading.reader.htmltree import FORMATTING_TAGS, VOID_TAGS

    exempt = VOID_TAGS | FORMATTING_TAGS | frozenset(("nobr", "strike"))
    root = html5lib.parse(html, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    body = root.find("body")
    if body is None:
        return 0
    best = 0
    stack = [(child, 0) for child in body]
    while stack:
        el, d = stack.pop()
        tag = el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
        nd = d if tag in exempt else d + 1
        if nd > best:
            best = nd
        for child in el:
            stack.append((child, nd))
    return best


@given(
    pieces=st.lists(
        st.sampled_from(
            [
                "<div>",
                "</div>",
                "<span>",
                "</span>",
                "<b>",
                "</b>",
                "<i>",
                "</i>",
                "<em>",
                "</em>",
                "<nobr>",
                "</nobr>",
                "<strike>",
                "</strike>",
                "<p>",
                "</p>",
                "<br>",
                "</br>",
                "<br/>",
                "<a href='x'>",
                "</a>",
                "<h1>",
                "</h1>",
                "<h2>",
                "</h2>",
                "<h3>",
                "</h3>",
                "<h4>",
                "</h4>",
                "<h5>",
                "</h5>",
                "<h6>",
                "</h6>",
                "<table>",
                "</table>",
                "<thead>",
                "</thead>",
                "<tbody>",
                "</tbody>",
                "<tr>",
                "</tr>",
                "<td>",
                "</td>",
                "<li>",
                "</li>",
                "<dt>",
                "</dt>",
                "<dd>",
                "</dd>",
                "<option>",
                "</option>",
                '<div title="a<b">',
                "<!-- </i> -->",
                "<script></div></script>",
                "x",
                " ",
            ]
        ),
        min_size=1,
        max_size=40,
    )
)
@example(["<h1>", "foo", "</h2>", "bar"])
@example(["<table>", "<tr>", "<td>", "x", "</tbody>", "</table>"])
@example(["</tbody>"])
@settings(max_examples=250, deadline=None)
def test_strip_stray_end_tags_preserves_html5_dom(pieces: list[str]) -> None:
    from omni_parse_bench.reading.reader.htmltree import serialize_body

    html = "".join(pieces)
    res = rawscan.measure_clean(html)
    over_cap, cleaned = res[6], res[7]
    if over_cap is not None or cleaned == html:
        return
    r_orig = html5lib.parse(html, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    r_clean = html5lib.parse(cleaned, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    assert serialize_body(r_orig) == serialize_body(r_clean), f"{html!r} -> {cleaned!r}"


@given(
    pieces=st.lists(
        st.sampled_from(
            [
                "<div>",
                "</div>",
                "<div/>",
                "<b>",
                "</b>",
                "<b/>",
                "<i>",
                "</i>",
                "<p>",
                "</p>",
                "<br/>",
                '<div title="a<b">',
                '<div a=1"b>',
                "x",
            ]
        ),
        min_size=1,
        max_size=35,
    )
)
@settings(max_examples=120, deadline=None)
def test_rawscan_depth_never_undercounts_html5lib(pieces: list[str]) -> None:
    html = "".join(pieces)
    _raw_text_len, depth, _peak_unclosed, _stray, _elems, _groups, over = rawscan.measure(html)
    if over is not None:
        return
    assert depth >= _html5lib_body_depth(html), html
