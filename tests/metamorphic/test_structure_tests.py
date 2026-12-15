"""Relations of `max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `list_markers` and the code
mark of `format` (M247 to M251,
M275 to M277, M335 to M338): empty cells only raise the ratio,
block markup in a cell never makes a failing test pass, renumbering a list keeps the verdict, a
bullet list never
passes where a numbered one fails, and a code block with a line removed never passes
(docs/scoring/max_tables.md, empty_cell_ratio.md,
no_block_in_cell.md, list_markers.md, format.md)."""

from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench import tables
from omni_parse_bench.reading import markdown, views
from omni_parse_bench.scorers.unit_tests import format_structure, layout_format, runners, table_shape

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=8)
RATIO = st.sampled_from([0.0, 0.1, 0.25, 0.5, 0.75, 0.9])


def table(cells: list[str], per_row: int) -> str:
    rows = [cells[i : i + per_row] for i in range(0, len(cells), per_row)]
    return (
        "<p>x</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )


def shape_ok(html, **kw) -> bool:
    """The verdict of the table tests the keywords name: `ratio`, `blocks` (true), `tables`; all must pass."""
    v = views.html(html)
    ok = True
    if kw.get("ratio") is not None:
        ok &= table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(kw["ratio"]), v)[0]
    if kw.get("blocks"):
        ok &= table_shape.no_block_in_cell(table_shape.NoBlockInCell(), v)[0]
    if kw.get("tables") is not None:
        ok &= table_shape.max_tables(table_shape.MaxTables(kw["tables"]), v)[0]
    return ok


@relation(
    HOLDS,
    domain="random tables of 20 to 60 cells, each filled or empty x a ratio limit x 1 to 30 empty "
    "cells added at the end",
)
@given(
    st.lists(st.one_of(st.just(""), WORD), min_size=20, max_size=60),
    st.integers(2, 10),
    RATIO,
    st.integers(1, 30),
)
def test_adding_empty_cells_never_makes_a_failing_ratio_pass(cells, per_row, ratio, extra):
    """Adding empty cells to a table that fails `empty_cell_ratio` keeps it failing, and a table that passes
    it with `k` empty cells passes at the same ratio only while the empty share stays within it. [M247]
    Why it matters for a score: a parser cannot get a bloated grid past the test by padding it, and an empty
    cell never counts for a system."""
    before = shape_ok(table(cells, per_row), ratio=ratio)
    after = shape_ok(table(cells + [""] * extra, per_row), ratio=ratio)
    if not before:
        assert not after, (ratio, len(cells), extra)
    empty, n = cells.count("") + extra, len(cells) + extra
    page = table(cells + [""] * extra, per_row)
    if not any(table_shape._group_cells(tb) for tb in tables.parse(page)):
        # the plain share is defined where no group-heading row excuses empty cells (M491 to M494)
        assert after is (empty <= ratio * n + 1e-9)
    # another table of filled cells beside it never dilutes it: the verdict is the table's own
    assert shape_ok(table(cells + [""] * extra, per_row) + table(["w"] * 40, 5), ratio=ratio) is after


BLOCK = st.sampled_from(["p", "div", "h3", "ul", "ol", "li", "pre", "blockquote", "table", "dl"])


@relation(
    HOLDS,
    domain="random 1 to 6 row tables of plain cells x any cell wrapped in a block element, or given "
    "a run of two line breaks, at any place",
)
@given(st.lists(WORD, min_size=1, max_size=6), BLOCK, st.data())
def test_block_markup_added_to_a_cell_never_makes_a_failing_test_pass(words, tag, data):
    """A table of plain cells passes `no_block_in_cell`; wrapping any one cell's text in a block element, or
    adding a run of two `<br>`, makes it fail, and a failing table stays failing when more is added. [M248]
    Why it matters for a score: block markup in a cell cannot be hidden among good cells, however few are
    wrapped."""
    plain = table(words, 1)
    assert shape_ok(plain, blocks=True)
    i = data.draw(st.integers(0, len(words) - 1))
    wrapped = [f"<{tag}>{w}</{tag}>" if j == i else w for j, w in enumerate(words)]
    assert not shape_ok(table(wrapped, 1), blocks=True)
    runs = [f"{w}<br><br>x" if j == i else w for j, w in enumerate(words)]
    assert not shape_ok(table(runs, 1), blocks=True)
    j = data.draw(st.integers(0, len(words) - 1))
    both = [f"<{tag}>{w}</{tag}>" if k in (i, j) else w for k, w in enumerate(words)]
    assert not shape_ok(table(both, 1), blocks=True)


ITEMS = st.lists(WORD, min_size=2, max_size=6, unique=True)
STYLES = ["{n}. {t}", "{n}) {t}", "({n}) {t}", "[{n}] {t}"]


def numbered_ok(html, items) -> bool:
    return format_structure.list_markers(format_structure.ListMarkers(tuple(items)), views.html(html))[0]


def as_lines(items, style, start, step=1) -> str:
    return "".join(f"<p>{style.format(n=start + step * i, t=t)}</p>" for i, t in enumerate(items))


@relation(
    HOLDS,
    domain="random lists of 2 to 6 items x 4 marker styles x any start and step, so any numbers "
    "(also a list of one repeated number)",
)
@given(ITEMS, st.sampled_from(STYLES), st.integers(0, 90), st.integers(0, 3), st.integers(0, 90))
def test_renumbering_list_markers_keeps_the_verdict(items, style, start, step, other):
    """A list written with numbered markers passes `list_markers` whatever the numbers are:
    renumbering it from
    any start, at any step, or repeating one number, keeps the verdict. [M249]
    Why it matters for a score: the test asks whether the list kept its numbers, not whether a system counted
    them as the page does, so a restart or a skipped number costs nothing here."""
    assert numbered_ok(as_lines(items, style, start, step), items)
    assert numbered_ok(as_lines(items, style, other, 0), items)
    assert numbered_ok(as_lines(items, style, start, 1), items) is numbered_ok(
        as_lines(items, style, other, 2), items
    )


@relation(
    HOLDS,
    domain="random lists of 2 to 6 items x an ol list, written markers and a ul list x every item "
    "lost its marker or got a bullet",
)
@given(ITEMS, st.sampled_from(STYLES), st.sampled_from(["-", "*", "•", ""]))
def test_a_bullet_or_unmarked_list_never_passes_where_the_numbered_one_fails(items, style, bullet):
    """For one list, the `<ol>` and the written-marker forms pass, and changing the `<ol>` to a `<ul>`, or
    replacing the written markers with a bullet or nothing, fails. [M250]
    Why it matters for a score: a numbered list that a system flattens into bullets or plain paragraphs is
    caught however the items are written."""
    ol = "<ol>" + "".join(f"<li>{t}</li>" for t in items) + "</ol>"
    assert numbered_ok(ol, items) and numbered_ok(as_lines(items, style, 1), items)
    assert not numbered_ok(ol.replace("ol>", "ul>"), items)
    assert not numbered_ok("".join(f"<p>{bullet} {t}</p>" for t in items), items)


@relation(
    HOLDS,
    domain="random lists of 2 to 6 items x 3 written-marker styles x markdown, `<ol>`, one "
    "paragraph per item and one paragraph with newlines, with the markers, bullets or nothing",
)
@given(ITEMS, st.sampled_from(["{n}. {t}", "{n}) {t}", "({n}) {t}"]), st.sampled_from(["-", "*", "+", ""]))
def test_a_numbered_list_passes_in_markdown_html_ol_or_paragraphs_and_loses_it_with_bullets(
    items, style, bullet
):
    """A numbered list passes `list_markers` written as markdown (which the harness turns into one
    paragraph with
    a newline between the items), as an `<ol>`, as one paragraph per item and as one paragraph with newlines;
    the same list with a bullet before each item (`- a`), or with its markers removed, fails in each of those
    forms except `<ol>`, where the nearest list decides: the items stay numbered with a bullet written in
    them, and the list fails as a `<ul>`. [M338]
    Why it matters for a score: a markdown system is graded like an HTML one, and a numbered list collapsed to
    bullets or plain lines is caught whichever way it is written."""
    numbered = [style.format(n=i + 1, t=t) for i, t in enumerate(items)]
    plain = [f"{bullet} {t}".strip() for t in items]
    forms = (
        lambda xs: markdown.to_html("\n".join(xs)),
        lambda xs: "<p>" + "\n".join(xs) + "</p>",
        lambda xs: "".join(f"<p>{x}</p>" for x in xs),
    )
    for form in forms:
        assert numbered_ok(form(numbered), items), form(numbered)
        assert not numbered_ok(form(plain), items), form(plain)
    assert numbered_ok("<ol>" + "".join(f"<li>{t}</li>" for t in items) + "</ol>", items)
    assert not numbered_ok("<ul>" + "".join(f"<li>{t}</li>" for t in items) + "</ul>", items)


# Note: M251 was about the retired code test type (truncated code never passes); `format` now reads
# code as the
# mark `code`, so M251 states the same promise for it (docs/scoring/format.md)
LINES = st.lists(
    st.text("abcdefghij =+()", min_size=2, max_size=14)
    .map(str.strip)
    .filter(lambda x: any(c.isalpha() for c in x)),
    min_size=2,
    max_size=8,
)


# Note: prose words from letters no code line uses, so a word is never found inside the code
PROSE = st.text("klmnopqrstuvwxyz", min_size=3, max_size=8)


def code_text(lines) -> str:
    return "\n".join(lines)


def code_ok(lines, page, before=None, after=None, absent=()) -> bool:
    """The verdict of a `format` test for the mark `code` on the whole of `lines`, on `page`."""
    kinds = {"marks": () if absent else ("code",), "absent": tuple(absent)}
    t = layout_format.Format(before, code_text(lines), after, 0, kinds["marks"], kinds["absent"])
    return runners.TYPES["format"][1](t, views.html(page))[0]


def as_pre(lines) -> str:
    return "<pre>" + code_text(lines) + "</pre>"


def as_fence(lines) -> str:
    # Note: a page that is one fence is unwrapped by the harness (`markdown.unwrapped`), so a paragraph leads
    return markdown.to_html("lead\n\n```\n" + code_text(lines) + "\n```").replace("<p>lead</p>", "")


def as_inline(lines) -> str:
    return "<code>" + code_text(lines) + "</code>"


def as_prose(lines) -> str:
    return "".join(f"<p>{x}</p>" for x in lines)


@relation(
    HOLDS,
    domain="random code of 2 to 8 lines x any one line removed (first, middle or last), or "
    "indentation, white space inside a line and case changed",
)
@given(LINES, st.data())
def test_code_with_a_line_removed_never_passes_and_spacing_and_case_do_not_matter(lines, data):
    """The test for the mark `code` on a code block passes on the block shown whole, also with changed
    indentation, white space inside a line, blank lines or case; the same block with any one line removed, the
    first, a middle one or the last, fails. [M251]
    Why it matters for a score: a block cut off by a system's length limit, or with a line dropped, is caught
    whatever the line, and formatting that the page does not show costs nothing."""
    assert code_ok(lines, as_pre(lines))
    assert code_ok(lines, as_pre(["    " + x.upper().replace(" ", "  ") + " " for x in lines]) + "\n\n")
    k = data.draw(st.integers(0, len(lines) - 1))
    assert not code_ok(lines, as_pre(lines[:k] + lines[k + 1 :]))
    assert not code_ok(lines, as_pre(lines[:-1]))


@relation(
    HOLDS,
    domain="random code of 2 to 8 lines x written in `<pre>`, a markdown fence, `<code>` or as "
    "paragraphs of prose, with prose before and after it",
)
@given(LINES, PROSE, PROSE)
def test_code_in_a_pre_a_fence_or_code_gets_one_verdict_and_prose_fails(lines, before, after):
    """The test for the mark `code` passes on the same code written in `<pre>`, in a markdown fence or in
    `<code>`, with prose around it; the same lines as paragraphs of prose fail. [M335]
    Why it matters for a score: a system is not graded on how it writes a code block, only on whether it sets
    the code as code, and code run into the page's text is caught."""
    for page in (as_pre(lines), as_fence(lines), as_inline(lines)):
        assert code_ok(lines, f"<p>{before}</p>{page}<p>{after}</p>", before, after)
        assert code_ok(lines, page)
    assert not code_ok(lines, f"<p>{before}</p>{as_prose(lines)}<p>{after}</p>", before, after)
    assert not code_ok(lines, as_prose(lines))


@relation(
    HOLDS,
    domain="random code of 2 to 8 lines, whole or truncated x written in `<pre>`, a fence or "
    "`<code>` x text of 1 to 3 words after the block, in a paragraph or run on",
)
@given(LINES, st.lists(PROSE, min_size=1, max_size=3).map(" ".join), st.booleans(), st.booleans())
def test_text_after_a_code_mark_block_never_changes_its_verdict(lines, tail, whole, in_paragraph):
    """The verdict of the test for the mark `code` on a block does not change when text follows the block,
    outside it, in a paragraph or run on after the end tag: a block that passes alone passes with it, and one
    that fails alone fails with it. [M336]
    Why it matters for a score: the prose after a block is graded by the text tests; a format test reads the
    block and cannot be moved by what comes next."""
    shown = lines if whole else lines[:-1]
    for write in (as_pre, as_fence, as_inline):
        block = write(shown)
        follows = f"<p>{tail}</p>" if in_paragraph else tail
        assert code_ok(lines, block + follows) is code_ok(lines, block) is whole


@relation(
    HOLDS,
    domain="random code of 2 to 8 lines in `<pre>`, a fence or `<code>` x plain prose beside it, "
    "or the word beside it in `<code>` too",
)
@given(LINES, PROSE, PROSE)
def test_the_code_mark_does_not_leak_onto_the_prose_beside_the_block(lines, before, after):
    """With the words beside the block as its context, the test for the mark `code` passes when the prose is
    plain, and fails when the word beside the block is in `<code>` too (the mark runs onto it); a test for no
    `code` on that plain word passes on the page, and fails on the word in `<code>`. [M337]
    Why it matters for a score: a block that takes in the sentence next to it is not the block the gold marks,
    and prose that is plain is not penalized for sitting beside code."""
    assume(before != after)
    for write in (as_pre, as_fence):
        block = write(lines)
        plain = f"<p>{before}</p>{block}<p>{after}</p>"
        assert code_ok(lines, plain, before, after)
        assert not code_ok(lines, f"<p><code>{before}</code></p>{block}<p>{after}</p>", before, after)
        assert not code_ok(lines, f"<p>{before}</p>{block}<p><code>{after}</code></p>", before, after)
    plain_word = layout_format.Format(None, before, None, 0, (), ("code",))
    mixed = f"<p>{before}</p>{as_pre(lines)}"
    assert runners.TYPES["format"][1](plain_word, views.html(mixed))[0]
    coded = f"<p><code>{before}</code></p>{as_pre(lines)}"
    assert not runners.TYPES["format"][1](plain_word, views.html(coded))[0]


@relation(HOLDS, domain="a page of n tables x a limit of 0 to 6, n from 0 to 6, plain or nested")
@given(st.integers(0, 6), st.integers(0, 6), st.booleans())
def test_max_tables_passes_exactly_up_to_its_limit(n, limit, nested):
    """The test passes a page of `n` `<table>` elements exactly when `n` is at most the limit, nested tables
    counted; one table more than the limit fails. [M275]
    Why it matters for a score: a system that splits a table, or writes one where the page has none, is caught
    by the count and by nothing else."""
    one = "<table><tr><td>a</td></tr></table>"
    page = "<p>x</p>" + (
        one * n if not nested or n == 0 else "<table><tr><td>" + one * (n - 1) + "</td></tr></table>"
    )
    t = table_shape.MaxTables(limit)
    assert table_shape.max_tables(t, views.html(page))[0] is (n <= limit)
    assert not table_shape.max_tables(
        t, views.html(page + one * (limit - n + 1) if n <= limit else page + one)
    )[0]


@relation(
    HOLDS, domain="a page of n bare tables x a limit of 0 to 6 x k extra tables, bare or inside a figure"
)
@given(st.integers(0, 6), st.integers(0, 6), st.integers(1, 4))
def test_a_table_inside_a_figure_never_counts_and_a_bare_one_always_does(n, limit, k):
    """Wrapping an extra table in `<figure>` never lowers the verdict of `max_tables`: a page that
    passes with the
    table bare passes with it wrapped, and one that fails bare passes wrapped exactly when the bare tables
    alone are within the limit; unwrapping can only fail, and a figure's table hides no bare one. [M802]
    Why it matters for a score: a chart a system reads as a table inside its own figure is the system's
    reading of the figure, not a table of the page."""
    one = "<table><tr><td>a</td></tr></table>"
    bare = "<p>x</p>" + one * n
    t = table_shape.MaxTables(limit)
    ok = lambda html: table_shape.max_tables(t, views.html(html))[0]
    wrapped = bare + "<figure>" + one * k + "</figure>"
    assert ok(wrapped) is (n <= limit)
    assert ok(wrapped) >= ok(bare + one * k)
    assert ok(bare) is (n <= limit)
    # a figure inside a figure hides its tables, and not a bare one beside it
    assert ok(f"<figure><p>c</p><figure>{one}</figure>{one}</figure>" + one * limit)


@relation(
    HOLDS,
    domain="a table of 24 cells, 0 to 24 empty or holding a paragraph, bare or in a figure (also beside "
    "a bare one, and the figure inside a cell of another table) x ratio list",
)
@given(st.integers(0, 24), RATIO, st.booleans())
def test_a_table_in_a_figure_is_judged_by_neither_empty_cell_ratio_nor_no_block_in_cell(empty, ratio, block):
    """A table inside a `<figure>` passes `empty_cell_ratio` and `no_block_in_cell` whatever it
    holds, the same table
    bare gets the verdict it gets alone, and a figure's table never hides a bare one beside it. [M694]
    Why it matters for a score: a chart a system reads as a table inside its own figure is its reading of the
    figure, not a table of the page; one law for the three table guards, as for `max_tables`."""
    cell = "<td><p>x</p></td>" if block else "<td>x</td>"
    rows = "".join("<tr>" + ("<td></td>" if i < empty else cell) + "</tr>" for i in range(24))
    bare = f"<table>{rows}</table>"
    er = table_shape.EmptyCellRatio(ratio)
    nb = table_shape.NoBlockInCell()
    ok_er = lambda h: table_shape.empty_cell_ratio(er, views.html(h))[0]
    ok_nb = lambda h: table_shape.no_block_in_cell(nb, views.html(h))[0]
    fig = f"<figure>{bare}</figure>"
    assert ok_er(fig) and ok_nb(fig)
    assert ok_er(fig + "<p>t</p>") and ok_nb(f"<figure><p>c</p>{bare}</figure>")
    assert ok_er(bare) is ok_er(bare + fig) and ok_nb(bare) is ok_nb(bare + fig)
    assert ok_er(fig + bare) is ok_er(bare) and ok_nb(fig + bare) is ok_nb(bare)
    # a figure in a cell of another table is a figure still: the outer table holds no block, and a
    # bare one does
    wrapped = lambda inner: f"<table><tr><td>{inner}</td></tr></table>"
    assert ok_er(wrapped(fig)) and ok_nb(wrapped(fig))
    assert not ok_nb(wrapped(bare)) and not ok_nb(wrapped(fig + bare))


@relation(HOLDS, domain="a table of 20 cells, 0 to 20 empty, x a limit from the ratio list")
@given(st.integers(0, 20), RATIO)
def test_empty_cell_ratio_passes_exactly_while_the_empty_share_is_within_it(empty, ratio):
    """A table of 20 cells, `empty` of them without text, passes exactly when `empty / 20` is at most the
    ratio; a table of 19 cells, however empty, is never judged. [M276]
    Why it matters for a score: a grid padded with empty cells fails at the limit and not before, and a small
    table is left alone."""
    cells = ["w"] * (20 - empty) + [""] * empty
    t = table_shape.EmptyCellRatio(ratio)
    # one column: a table with no group-heading row, which is what the plain share is defined on
    # (M491 to M494)
    assert table_shape.empty_cell_ratio(t, views.html(table(cells, 1)))[0] is (empty <= ratio * 20 + 1e-9)
    assert table_shape.empty_cell_ratio(t, views.html(table([""] * 19, 5)))[0]


@relation(
    HOLDS,
    domain="a one-cell table with text, a block element or a run of two line breaks added in the "
    "cell, or put outside the table",
)
@given(WORD, BLOCK)
def test_no_block_in_cell_fails_only_block_markup_inside_a_cell(word, tag):
    """A cell of plain text, or of text and one line break, passes; the same cell with a block element or two
    line breaks in a row fails; the same block element beside the table, outside every cell, passes. [M277]
    Why it matters for a score: a parser that puts paragraphs, lists or tables in a cell is caught, and
    ordinary text around a table is not."""
    t, v = table_shape.NoBlockInCell(), views.html
    assert table_shape.no_block_in_cell(t, v(table([word + "<br>" + word], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([f"<{tag}>{word}</{tag}>"], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([word + "<br><br>" + word], 1)))[0]
    assert table_shape.no_block_in_cell(t, v(table([word], 1) + f"<{tag}>{word}</{tag}>"))[0]
