"""Relation of one stray-`<` HTML parse across every view (M960): `views.html`, `present`, `table_shape`,
`format_structure`, `headings`, `blank_fields`, `no_excess`, and `figure` all parse the same tree as
`reader.read` when a stray `<` precedes a real element."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import (
    figure,
    format_structure,
    headings,
    no_excess,
    table_shape,
    text_claims,
)

PREFIXES = st.sampled_from(["a <x", "p <q", "0 <n", "val <foo"])
WORDS = st.sampled_from(["Secret", "Alpha", "Report", "Summary"])


@relation(
    HOLDS,
    domain="4 stray-`<` prefixes x 4 words across all 7 views (text/views, table_shape, format_structure, "
    "headings, blank_fields, no_excess, figure)",
    pool=None,
)
@given(PREFIXES, WORDS)
def test_every_view_sees_the_same_elements_as_reader_on_stray_lt(prefix, word):
    """On pages where a stray `<` precedes a real tag (`<p>a <x <img alt=Secret></p>`, `<p>a <x <h1>...`),
    every view (`views.html`/`present`, `table_shape`, `format_structure`, `headings`, `blank_fields`,
    `no_excess`, and `figure`) parses the exact same elements as `reader.read`. [M960]
    Why it matters for a score: `visible_html` and `figure` previously parsed with `stray_lt=False`, turning
    `<x <img alt=Secret>` into one `<x>` tag with no `<img>`, disagreeing with `reader.read`."""
    # 1. views.html (text) + figure (`min_alt_images` & `figure_text` latex): `<img>` after stray `<` is real
    img_page = f'<p>{prefix} <img alt="{word}"></p>'
    v_img = views.html(img_page)
    assert word not in v_img.html
    assert word not in reader.read(v_img.html).text
    assert not passes(text_claims.Present(text_claims.Text(word, 0)), img_page)
    assert figure.alt_images(v_img) == 1
    assert passes(figure.MinAltImages(1), img_page)
    assert passes(figure.FigureText(text_claims.Text(word, 0)), img_page)
    assert passes(figure.FigureText(text_claims.Latex(r"x^2")), f'<p>{prefix} <img alt="x^2"></p>')

    # 2. table_shape (`max_tables`, `no_block_in_cell`): `<table>` and `<p>` after stray `<` are real
    tbl_page = f"<p>{prefix} <table><tr><td>100</td></tr></table></p>"
    assert len(reader.read(tbl_page).tables) == 1
    assert not passes(table_shape.MaxTables(0), tbl_page)
    assert passes(table_shape.MaxTables(1), tbl_page)
    blk_cell_page = f"<table><tr><td>{prefix} <p>inner</p></td></tr></table>"
    assert not passes(table_shape.NoBlockInCell(), blk_cell_page)

    # 3. format_structure (`list_markers`): `<ul><li>` after stray `<` is real
    list_page = f"<p>{prefix} <ol><li>{word} item</li></ol></p>"
    assert len(reader.read(list_page).lists) == 1
    assert passes(format_structure.ListMarkers((f"{word} item",)), list_page)

    # 4. headings (`heading_levels`): `<h1>` after stray `<` is real
    head_page = f"<p>{prefix} <h1>{word}</h1><h2>Sub</h2></p>"
    assert len(reader.read(head_page).headings) == 2
    assert headings.read(head_page)[0] == (1, word)
    assert passes(headings.HeadingLevels((word, "Sub"), (0, 1)), head_page)

    # 5. blank_fields: `<p>` and `<span hidden>` after stray `<` are real elements, leaving field blank
    bf_page = f"<p>{prefix} <p>Name: <span hidden>filled</span></p><p>Next: done</p></p>"
    assert "filled" not in reader.read(bf_page).text
    assert passes(
        text_claims.Present(
            text_claims.Text("Name:", 0), blank_after=True, stops=(text_claims.Text("Next:", 0),)
        ),
        bf_page,
    )

    # 6. no_excess: `<figure>` after stray `<` is unread by no_excess_repeats (not swallowed into `<x>`)
    run = " ".join(f"w{i}" for i in range(20))
    ne_page = f"<p>{run}</p><p>{prefix} <figure><p>{run}</p></figure></p>"
    assert passes(no_excess.NoExcessRepeats(run), ne_page)
