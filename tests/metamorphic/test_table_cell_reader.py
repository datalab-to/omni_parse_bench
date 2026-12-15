"""Relations of table cell and heading text coming from the one reader (M947-M949): `table_cell`, `present`,
and `heading_levels` agree on image alt text (including attributes containing `>` before `alt=`) and hidden
elements."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench import tables
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings, table_cells, text_claims

WORDS = st.sampled_from(["Secret", "Revenue", "Alpha", "SecA", "Total", "Q1"])
VISIBLE = st.sampled_from(["Visible", "Report", "Summary", "Item", "Data"])
IMG_VARIANTS = st.sampled_from(
    [
        '<img alt="{x}">',
        "<img alt='{x}'>",
        "<img alt={x}>",
        '<img title="a>b" alt="{x}">',
        "<img title='a>b' alt='{x}'>",
        '<img data-x="1>0" alt={x}>',
        '<img alt="{x}" title="a>b">',
        '<img title="a>b" src="u.png" alt="{x}">',
        '<image alt="{x}">',
        '<image title="a>b" alt="{x}">',
        '<img\nalt="{x}">',
    ]
)
HIDDEN_VARIANTS = st.sampled_from(
    [
        "<span hidden>{x}</span>",
        '<span style="display:none">{x}</span>',
        '<span style="visibility:hidden">{x}</span>',
        "<template>{x}</template>",
    ]
)


@relation(
    HOLDS,
    domain="words x visible words x 8 <img> attribute-order and quoting variants (including '>' before alt=)",
    pool=None,
)
@given(WORDS, VISIBLE, IMG_VARIANTS)
def test_table_cell_and_present_agree_on_img_alt_in_both_directions(alt_word, vis_word, tmpl):
    """`table_cell` and `present` agree on an `<img>` cell in both directions across attribute orders and
    quoting variants: alt text never leaks into `table_cell`, `left`, `section`, or `top_heading`, and visible
    text beside the `<img>` passes both `present` and `table_cell`. [M947]
    Why it matters for a score: a table cell must not match text that the reader hides."""
    img = tmpl.format(x=alt_word)
    # Direction 1: alt-only cell — views.html strips alt, tables.parse sees "", and both present and
    # table_cell fail
    page = f"<table><tr><td>{img}</td><td>100</td></tr></table>"
    assert alt_word not in views.html(page).html
    assert tables.parse(page)[0].text[(0, 0)] == ""
    assert not passes(text_claims.Present(text_claims.Text(alt_word, 0)), page)
    assert not passes(table_cells.TableCell(alt_word, {}, 0), page)
    assert not passes(table_cells.TableCell("100", {"left": alt_word}, 0), page)

    # Phantom section row and phantom top heading must not appear either
    sec_page = f"<table><tr><td>{img}</td><td></td></tr><tr><td>Row1</td><td>100</td></tr></table>"
    assert not passes(text_claims.Present(text_claims.Text(alt_word, 0)), sec_page)
    assert not passes(table_cells.TableCell("100", {}, 0, section=alt_word), sec_page)

    head_page = f"<table><tr><th>RealHead</th></tr><tr><th>{img}</th></tr><tr><td>100</td></tr></table>"
    assert not passes(text_claims.Present(text_claims.Text(alt_word, 0)), head_page)
    assert not passes(table_cells.TableCell("100", {"top_heading": alt_word}, 0), head_page)
    assert passes(table_cells.TableCell("100", {"top_heading": "RealHead"}, 0), head_page)

    # Direction 2: visible text beside the same <img> passes both present and table_cell
    both_page = f"<table><tr><td>{vis_word} {img}</td><td>100</td></tr></table>"
    assert passes(text_claims.Present(text_claims.Text(vis_word, 0)), both_page)
    assert passes(table_cells.TableCell(vis_word, {}, 0), both_page)
    assert not passes(text_claims.Present(text_claims.Text(alt_word, 0)), both_page)
    assert not passes(table_cells.TableCell(alt_word, {}, 0), both_page)

    # Entity-escaped &lt;img alt="..."&gt; is literal text (not an <img> tag): present and table_cell agree
    ent_page = f"<table><tr><td>&lt;img alt=&quot;{alt_word}&quot;&gt;</td><td>100</td></tr></table>"
    assert passes(text_claims.Present(text_claims.Text(alt_word, 0)), ent_page)
    assert passes(table_cells.TableCell(f'<img alt="{alt_word}">', {}, 0), ent_page)


@relation(HOLDS, domain="words x visible words x 4 hidden-element forms inside a table cell", pool=None)
@given(WORDS, VISIBLE, HIDDEN_VARIANTS)
def test_table_cell_and_present_agree_on_hidden_elements_in_cells(hid_word, vis_word, tmpl):
    """Hidden elements inside a table cell are unread by both `present` and `table_cell` (and `tables.parse`),
    while visible text beside them passes both. [M948]
    Why it matters for a score: table cells read their text through the one reader, so hidden markup never
    leaks into cell text."""
    hid = tmpl.format(x=hid_word)
    page = f"<table><tr><td>{hid}</td><td>100</td></tr></table>"
    assert tables.parse(page)[0].text[(0, 0)] == ""
    assert not passes(text_claims.Present(text_claims.Text(hid_word, 0)), page)
    assert not passes(table_cells.TableCell(hid_word, {}, 0), page)

    both_page = f"<table><tr><td>{vis_word} {hid}</td><td>100</td></tr></table>"
    assert passes(text_claims.Present(text_claims.Text(vis_word, 0)), both_page)
    assert passes(table_cells.TableCell(vis_word, {}, 0), both_page)
    assert not passes(table_cells.TableCell(hid_word, {}, 0), both_page)

    # Multi-character leader / fill-underscore runs in cells: cell text matches reader.read and
    # table_cell/present agree
    from omni_parse_bench.reading import reader

    for raw_cell, probe in (("....", "a"), ("a....", "a"), ("____", "____"), ("a___b", "a___b")):
        l_page = f"<table><tr><td>{raw_cell}</td><td>100</td></tr></table>"
        assert (
            tables.parse(l_page)[0].text[(0, 0)]
            == reader.read(f"<table><tr><td>{raw_cell}</td></tr></table>").text.strip()
        )
        assert passes(table_cells.TableCell(probe, {}, 0), l_page) == passes(
            text_claims.Present(text_claims.Text(probe, 0)), l_page
        )
    assert passes(
        table_cells.TableCell("100", {}, 0, shapes={"left": "empty"}),
        "<table><tr><td>....</td><td>100</td></tr></table>",
    )


@relation(HOLDS, domain="words x visible words x <img> variants and hidden elements inside <h1>", pool=None)
@given(WORDS, VISIBLE, IMG_VARIANTS, HIDDEN_VARIANTS)
def test_headings_read_matches_reader_on_img_alt_and_hidden_elements(hid_word, vis_word, img_tmpl, hid_tmpl):
    """Heading text comes from the one reader: an `<h1>` holding only an `<img ... alt=X>` or a hidden element
    is unread by `headings.read` and fails `heading_levels`, while visible text beside it is read as the
    heading and passes `heading_levels`. [M949]
    Why it matters for a score: heading_levels must not accept text the reader hides."""
    img = img_tmpl.format(x=hid_word)
    hid = hid_tmpl.format(x=hid_word)
    assert headings.read(f"<h1>{img}</h1>") == []
    assert headings.read(f"<h1>{hid}</h1>") == []
    assert not passes(headings.HeadingLevels((hid_word, "Sub"), (0, 1)), f"<h1>{img}</h1><h2>Sub</h2>")
    assert not passes(headings.HeadingLevels((hid_word, "Sub"), (0, 1)), f"<h1>{hid}</h1><h2>Sub</h2>")

    page = f"<h1>{vis_word} {img} {hid}</h1><h2>Sub</h2>"
    assert headings.read(page) == [(1, vis_word), (2, "Sub")]
    assert passes(headings.HeadingLevels((vis_word, "Sub"), (0, 1)), page)

    # An input control inside a heading is text to the reader (unlike BS4 get_text)
    ctrl_page = f'<h1><input value="{vis_word}"></h1><h2>Sub</h2>'
    assert headings.read(ctrl_page) == [(1, vis_word), (2, "Sub")]
    assert passes(headings.HeadingLevels((vis_word, "Sub"), (0, 1)), ctrl_page)
