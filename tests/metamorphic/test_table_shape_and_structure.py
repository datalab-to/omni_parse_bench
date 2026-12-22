"""Table-shape and structure laws (`table_shape.md`, `max_tables.md`, `empty_cell_ratio.md`,
`no_block_in_cell.md`, `list_markers.md`, `page_near_empty.md`, and `code` format marks)."""

from hypothesis import assume, given
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import tables
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    list_markers,
    runners,
    table_shape,
)
from omni_parse_bench.scorers.unit_tests import (
    format_marks as layout_format,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=8)
WORD4 = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)
RATIO = st.sampled_from([0.0, 0.1, 0.25, 0.5, 0.75, 0.9])
INVISIBLE = ["\u200b", "\u200d", "\ufeff", "\u00ad", " ", "\u00a0", "\u2060"]
IMG = '<img src="a.png" alt="a">'


def _parse(kind: str, args: dict):
    return _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": kind,
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )[0].params


def _tx(s: str, md: int = 0) -> dict:
    return {"text": s, "max_diffs": md}


def table(cells: list[str], per_row: int) -> str:
    rows = [cells[i : i + per_row] for i in range(0, len(cells), per_row)]
    return (
        "<p>x</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )


def grid(cells: list[str], per_row: int = 5) -> str:
    rows = [cells[i : i + per_row] for i in range(0, len(cells), per_row)]
    return (
        "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    )


def shape_ok(html, **kw) -> bool:
    v = views.html(html)
    ok = True
    if kw.get("ratio") is not None:
        ok &= table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(kw["ratio"]), v)[0]
    if kw.get("blocks"):
        ok &= table_shape.no_block_in_cell(table_shape.NoBlockInCell(), v)[0]
    if kw.get("tables") is not None:
        ok &= table_shape.max_tables(table_shape.MaxTables(kw["tables"]), v)[0]
    return ok


def ratio_ok(ratio: float, html: str) -> bool:
    return table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(ratio), views.html(html))[0]


def list_ok(items, html: str) -> bool:
    return list_markers.list_markers(list_markers.ListMarkers(tuple(items)), views.html(html))[0]


@given(
    st.lists(st.one_of(st.just(""), WORD), min_size=20, max_size=60),
    st.integers(2, 10),
    RATIO,
    st.integers(1, 30),
)
def test_adding_empty_cells_never_makes_a_failing_ratio_pass(cells, per_row, ratio, extra):
    """Adding empty cells never makes a failing `empty_cell_ratio` pass."""
    before = shape_ok(table(cells, per_row), ratio=ratio)
    after = shape_ok(table(cells + [""] * extra, per_row), ratio=ratio)
    if not before:
        assert not after, (ratio, len(cells), extra)
    empty, n = cells.count("") + extra, len(cells) + extra
    page = table(cells + [""] * extra, per_row)
    if not any(table_shape._group_cells(tb) for tb in tables.of(views.html(page))):
        assert after is (empty <= ratio * n + 1e-9)
    assert shape_ok(table(cells + [""] * extra, per_row) + table(["w"] * 40, 5), ratio=ratio) is after


BLOCK = st.sampled_from(["p", "div", "h3", "ul", "ol", "li", "pre", "blockquote", "table", "dl"])


@given(st.lists(WORD, min_size=1, max_size=6), BLOCK, st.data())
def test_block_markup_added_to_a_cell_never_makes_a_failing_test_pass(words, tag, data):
    """Wrapping a cell in a block element or adding two `<br>` fails `no_block_in_cell`."""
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
    return list_markers.list_markers(list_markers.ListMarkers(tuple(items)), views.html(html))[0]


def as_lines(items, style, start, step=1) -> str:
    return "".join(f"<p>{style.format(n=start + step * i, t=t)}</p>" for i, t in enumerate(items))


@given(ITEMS, st.sampled_from(STYLES), st.integers(0, 90), st.integers(0, 3), st.integers(0, 90))
def test_renumbering_list_markers_keeps_the_verdict(items, style, start, step, other):
    """Renumbering a list keeps the `list_markers` verdict."""
    assert numbered_ok(as_lines(items, style, start, step), items)
    assert numbered_ok(as_lines(items, style, other, 0), items)
    assert numbered_ok(as_lines(items, style, start, 1), items) is numbered_ok(
        as_lines(items, style, other, 2), items
    )


@given(ITEMS, st.sampled_from(STYLES), st.sampled_from(["-", "*", "•", ""]))
def test_a_bullet_or_unmarked_list_never_passes_where_the_numbered_one_fails(items, style, bullet):
    """Changing `<ol>` to `<ul>` or replacing numbered markers with bullets fails `list_markers`."""
    ol = "<ol>" + "".join(f"<li>{t}</li>" for t in items) + "</ol>"
    assert numbered_ok(ol, items) and numbered_ok(as_lines(items, style, 1), items)
    assert not numbered_ok(ol.replace("ol>", "ul>"), items)
    assert not numbered_ok("".join(f"<p>{bullet} {t}</p>" for t in items), items)


@given(ITEMS, st.sampled_from(["{n}. {t}", "{n}) {t}", "({n}) {t}"]), st.sampled_from(["-", "*", "+", ""]))
def test_a_numbered_list_passes_in_markdown_html_ol_or_paragraphs_and_loses_it_with_bullets(
    items, style, bullet
):
    """A numbered list passes in markdown, `<ol>`, and paragraphs, and fails with bullets."""
    numbered = [style.format(n=i + 1, t=t) for i, t in enumerate(items)]
    plain = [f"{bullet} {t}".strip() for t in items]
    forms = (
        lambda xs: "<p>" + "<br>".join(xs) + "</p>",
        lambda xs: "".join(f"<p>{x}</p>" for x in xs),
    )
    if style != "({n}) {t}":
        forms = (lambda xs: markdown.to_html("\n".join(xs)), *forms)
    for form in forms:
        with witness_check(locals()):
            assert numbered_ok(form(numbered), items), form(numbered)
        with witness_check(locals()):
            assert not numbered_ok(form(plain), items), form(plain)
    assert numbered_ok("<ol>" + "".join(f"<li>{t}</li>" for t in items) + "</ol>", items)
    assert not numbered_ok("<ul>" + "".join(f"<li>{t}</li>" for t in items) + "</ul>", items)


LINES = st.lists(
    st.text("abcdefghij =+()", min_size=2, max_size=14)
    .map(str.strip)
    .filter(lambda x: any(c.isalpha() for c in x)),
    min_size=2,
    max_size=8,
)
PROSE = st.text("klmnopqrstuvwxyz", min_size=3, max_size=8)


def code_text(lines) -> str:
    return "\n".join(lines)


def code_ok(lines, page, before=None, after=None, absent=()) -> bool:
    kinds = {"marks": () if absent else ("code",), "absent": tuple(absent)}
    t = layout_format.Format(before, code_text(lines), after, 0, kinds["marks"], kinds["absent"])
    return runners.TYPES["format"][1](t, views.html(page))[0]


def as_pre(lines) -> str:
    return "<pre>" + code_text(lines) + "</pre>"


def as_fence(lines) -> str:
    return markdown.to_html("lead\n\n```\n" + code_text(lines) + "\n```").replace("<p>lead</p>", "")


def as_inline(lines) -> str:
    return "<code>" + "<br>".join(lines) + "</code>"


def as_prose(lines) -> str:
    return "".join(f"<p>{x}</p>" for x in lines)


@given(LINES, st.data())
def test_code_with_a_line_removed_never_passes_and_spacing_and_case_do_not_matter(lines, data):
    """Removing any line from a code block fails `format` for `code`; spacing and case do not."""
    assert code_ok(lines, as_pre(lines))
    assert code_ok(lines, as_pre(["    " + x.upper().replace(" ", "  ") + " " for x in lines]) + "\n\n")
    k = data.draw(st.integers(0, len(lines) - 1))
    assert not code_ok(lines, as_pre(lines[:k] + lines[k + 1 :]))
    assert not code_ok(lines, as_pre(lines[:-1]))


@given(LINES, PROSE, PROSE)
def test_code_in_a_pre_a_fence_or_code_gets_one_verdict_and_prose_fails(lines, before, after):
    """Code in `<pre>`, a markdown fence, or `<code>` gets the same verdict, and prose fails."""
    for page in (as_pre(lines), as_fence(lines), as_inline(lines)):
        with witness_check(locals()):
            assert code_ok(lines, f"<p>{before}</p>{page}<p>{after}</p>", before, after)
        with witness_check(locals()):
            assert code_ok(lines, page)
    assert not code_ok(lines, f"<p>{before}</p>{as_prose(lines)}<p>{after}</p>", before, after)
    assert not code_ok(lines, as_prose(lines))


@given(LINES, st.lists(PROSE, min_size=1, max_size=3).map(" ".join), st.booleans(), st.booleans())
def test_text_after_a_code_mark_block_never_changes_its_verdict(lines, tail, whole, in_paragraph):
    """Text following a code block never changes its `code` format verdict."""
    shown = lines if whole else lines[:-1]
    for write in (as_pre, as_fence, as_inline):
        block = write(shown)
        follows = f"<p>{tail}</p>" if in_paragraph else tail
        with witness_check(locals()):
            assert code_ok(lines, block + follows) is code_ok(lines, block) is whole


@given(LINES, PROSE, PROSE)
def test_the_code_mark_does_not_leak_onto_the_prose_beside_the_block(lines, before, after):
    """The `code` mark does not leak onto prose beside a code block."""
    assume(before != after)
    for write in (as_pre, as_fence):
        block = write(lines)
        plain = f"<p>{before}</p>{block}<p>{after}</p>"
        with witness_check(locals()):
            assert code_ok(lines, plain, before, after)
        with witness_check(locals()):
            assert not code_ok(lines, f"<p><code>{before}</code></p>{block}<p>{after}</p>", before, after)
        with witness_check(locals()):
            assert not code_ok(lines, f"<p>{before}</p>{block}<p><code>{after}</code></p>", before, after)
    plain_word = layout_format.Format(None, before, None, 0, (), ("code",))
    mixed = f"<p>{before}</p>{as_pre(lines)}"
    assert runners.TYPES["format"][1](plain_word, views.html(mixed))[0]
    coded = f"<p><code>{before}</code></p>{as_pre(lines)}"
    assert not runners.TYPES["format"][1](plain_word, views.html(coded))[0]


@given(st.integers(0, 6), st.integers(0, 6), st.booleans())
def test_max_tables_passes_exactly_up_to_its_limit(n, limit, nested):
    """`max_tables` passes iff the count of `<table>` elements (including nested) is at most the limit."""
    one = "<table><tr><td>a</td></tr></table>"
    page = "<p>x</p>" + (
        one * n if not nested or n == 0 else "<table><tr><td>" + one * (n - 1) + "</td></tr></table>"
    )
    t = table_shape.MaxTables(limit)
    assert table_shape.max_tables(t, views.html(page))[0] is (n <= limit)
    assert not table_shape.max_tables(
        t, views.html(page + one * (limit - n + 1) if n <= limit else page + one)
    )[0]


@given(st.integers(0, 6), st.integers(0, 6), st.integers(1, 4))
def test_a_table_inside_a_figure_never_counts_and_a_bare_one_always_does(n, limit, k):
    """A table inside `<figure>` never counts toward `max_tables`."""
    one = "<table><tr><td>a</td></tr></table>"
    bare = "<p>x</p>" + one * n
    t = table_shape.MaxTables(limit)
    ok = lambda html: table_shape.max_tables(t, views.html(html))[0]
    wrapped = bare + "<figure>" + one * k + "</figure>"
    assert ok(wrapped) is (n <= limit)
    assert ok(wrapped) >= ok(bare + one * k)
    assert ok(bare) is (n <= limit)
    assert ok(f"<figure><p>c</p><figure>{one}</figure>{one}</figure>" + one * limit)


@given(st.integers(0, 24), RATIO, st.booleans())
def test_a_table_in_a_figure_is_judged_by_neither_empty_cell_ratio_nor_no_block_in_cell(empty, ratio, block):
    """A table inside `<figure>` is judged by neither `empty_cell_ratio` nor `no_block_in_cell`."""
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
    wrapped = lambda inner: f"<table><tr><td>{inner}</td></tr></table>"
    assert ok_er(wrapped(fig)) and ok_nb(wrapped(fig))
    assert not ok_nb(wrapped(bare)) and not ok_nb(wrapped(fig + bare))


@given(st.integers(0, 20), RATIO)
def test_empty_cell_ratio_passes_exactly_while_the_empty_share_is_within_it(empty, ratio):
    """A table of 20 cells passes `empty_cell_ratio` iff `empty / 20 <= ratio`."""
    cells = ["w"] * (20 - empty) + [""] * empty
    t = table_shape.EmptyCellRatio(ratio)
    assert table_shape.empty_cell_ratio(t, views.html(table(cells, 1)))[0] is (empty <= ratio * 20 + 1e-9)
    assert table_shape.empty_cell_ratio(t, views.html(table([""] * 19, 5)))[0]


@given(WORD, BLOCK)
def test_no_block_in_cell_fails_only_block_markup_inside_a_cell(word, tag):
    """`no_block_in_cell` fails only on block markup or two consecutive `<br>` inside a cell."""
    t, v = table_shape.NoBlockInCell(), views.html
    assert table_shape.no_block_in_cell(t, v(table([word + "<br>" + word], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([f"<{tag}>{word}</{tag}>"], 1)))[0]
    assert not table_shape.no_block_in_cell(t, v(table([word + "<br><br>" + word], 1)))[0]
    assert table_shape.no_block_in_cell(t, v(table([word], 1) + f"<{tag}>{word}</{tag}>"))[0]


@given(st.integers(20, 40), st.integers(0, 40), st.sampled_from([0.0, 0.1, 0.25, 0.5]), st.data())
def test_a_cell_with_no_visible_text_is_empty_and_an_image_is_not(n, k, ratio, data):
    """A cell holding only white space or invisible characters counts as empty; an image does not."""
    k = min(k, n)
    blank = [data.draw(st.sampled_from(INVISIBLE)) * data.draw(st.integers(1, 3)) for _ in range(k)]
    filled = ["x"] * (n - k)
    nothing = ratio_ok(ratio, grid([""] * k + filled))
    assert ratio_ok(ratio, grid(blank + filled)) is nothing
    assert ratio_ok(ratio, grid([IMG] * k + filled)) is ratio_ok(ratio, grid(["x"] * n))
    assert ratio_ok(ratio, grid([IMG] * k + filled)) is True


@given(st.sampled_from([12, 20]), st.sampled_from([0.1, 0.3, 0.5]))
def test_each_table_of_a_page_is_judged_on_its_own(empty, ratio):
    """On a page with several tables, `empty_cell_ratio` fails iff any visible table fails."""
    good, bloated = grid(["x"] * 20), grid([""] * empty + ["x"] * (20 - empty))
    alone = ratio_ok(ratio, bloated)
    assert alone is (empty <= ratio * 20 + 1e-9)
    assert ratio_ok(ratio, good + bloated) is alone
    assert ratio_ok(ratio, bloated + good) is alone
    assert ratio_ok(ratio, good + good + bloated) is alone
    assert ratio_ok(ratio, good + f"<div hidden>{bloated}</div>") is True


@given(
    st.sampled_from(
        [
            ("max_tables", table_shape.MaxTables(0)),
            ("empty_cell_ratio", table_shape.EmptyCellRatio(0.5)),
            ("no_block_in_cell", table_shape.NoBlockInCell()),
        ]
    ),
    st.sampled_from(["", " ", "<p></p>", "<p>\u200b</p>"]),
)
def test_the_table_shape_tests_pass_an_empty_output(named, empty):
    """`max_tables`, `empty_cell_ratio`, and `no_block_in_cell` pass an empty output."""
    name, params = named
    assert runners.run(name, params, views.html(empty))[0]
    assert runners.run(name, params, views.html("<p>text</p>"))[0]


ITEMS4 = st.lists(WORD4, min_size=2, max_size=6, unique=True)


@given(ITEMS4, st.randoms(use_true_random=False))
def test_list_items_are_read_in_the_gold_order(items, rnd):
    """`list_markers` passes only when numbered items appear in the gold order."""
    lines = lambda xs: "".join(f"<p>{i + 1}. {t}</p>" for i, t in enumerate(xs))
    ol = lambda xs: "<ol>" + "".join(f"<li>{t}</li>" for t in xs) + "</ol>"
    assert list_ok(items, lines(items)) and list_ok(items, ol(items))
    shuffled = list(items)
    rnd.shuffle(shuffled)
    assume(shuffled != items)
    assert not list_ok(items, lines(shuffled)) and not list_ok(items, ol(shuffled))


@given(ITEMS4, st.sampled_from(["-", "*", "•"]), st.data())
def test_one_bullet_among_numbered_items_fails_the_list(items, bullet, data):
    """A single bullet among numbered items fails `list_markers`."""
    i = data.draw(st.integers(0, len(items) - 1))
    lines = "".join(f"<p>{bullet if j == i else f'{j + 1}.'} {t}</p>" for j, t in enumerate(items))
    assert not list_ok(items, lines)
    assert list_ok(items, "".join(f"<p>{j + 1}. {t}</p>" for j, t in enumerate(items)))




@given(
    st.sampled_from(["a<br><br>b", "a<br>b", "a<p>b</p>", "a<ul><li>b</li></ul>", "a b"]),
    st.sampled_from(["<span></span>", "<b> </b>", "<i></i>", "<span> </span>"]),
    st.integers(0, 12),
)
def test_an_empty_inline_element_inserted_anywhere_never_changes_no_block_in_cell(cell, empty, at):
    """Inserting an empty or blank inline element never changes `no_block_in_cell`."""
    spots = [i for i in range(len(cell) + 1) if cell[:i].count("<") == cell[:i].count(">")]
    i = spots[at % len(spots)]
    params = _parse("no_block_in_cell", {})

    def verdict(c):
        return runners.run("no_block_in_cell", params, views.html(f"<table><tr><td>{c}</td></tr></table>"))[0]

    assert verdict(cell[:i] + empty + cell[i:]) == verdict(cell), (cell, empty, i)


@given(
    st.sampled_from(["Introduction to methods", "Related work here", "Total due now", "Models of ten kilos"]),
    st.sampled_from(
        [
            "{}",
            "flat",
            "break",
            "mark",
            "struck",
            "plainbreak",
            "drop",
            "u2010",
            "u2011",
            "endash",
            "u2012",
            "emdash",
            "fe63",
            "ff0d",
            "shy",
            "minus",
        ]
    ),
)
def test_a_list_items_text_is_found_as_present_finds_it(gold, shape):
    """`list_markers` finds an item's text exactly where `present` finds it."""
    words = gold.split(" ")
    first, rest = words[0], " ".join(words[1:])
    written = {
        "{}": gold,
        "flat": f"{first[:4]}- {first[4:]} {rest}",
        "break": f"{first[:4]}-<br>{first[4:]} {rest}",
        "mark": f"{first}<sup>1</sup> {rest}",
        "struck": f"{first[:3]}<del>x</del>{first[3:]} {rest}",
        "plainbreak": f"{first}<br>{rest}",
        "drop": gold[:-1],
        "u2010": f"{first[:4]}\u2010<br>{first[4:]} {rest}",
        "u2011": f"{first[:4]}\u2011<br>{first[4:]} {rest}",
        "endash": f"{first[:4]}\u2013<br>{first[4:]} {rest}",
        "u2012": f"{first[:4]}\u2012<br>{first[4:]} {rest}",
        "emdash": f"{first[:4]}\u2014<br>{first[4:]} {rest}",
        "fe63": f"{first[:4]}\ufe63<br>{first[4:]} {rest}",
        "ff0d": f"{first[:4]}\uff0d<br>{first[4:]} {rest}",
        "shy": f"{first[:4]}\u00ad<br>{first[4:]} {rest}",
        "minus": f"{first[:4]}\u2212<br>{first[4:]} {rest}",
    }[shape]
    items = runners.run(
        "list_markers",
        _parse("list_markers", {"items": [_tx(gold), _tx("second item")]}),
        views.html(f"<ol><li>{written}</li><li>second item</li></ol>"),
    )[0]
    present = runners.run(
        "present", _parse("present", {"content": _tx(gold)}), views.html(f"<ol><li>{written}</li></ol>")
    )[0]
    assert items == present, (gold, written, items, present)
    two = runners.run(
        "list_markers",
        _parse("list_markers", {"items": [_tx(first + "-"), _tx("Beta")]}),
        views.html(f"<p>1. {first}-<br>2. Beta</p>"),
    )[0]
    assert two, first


def ratio_passes(ratio: float, rows: list[list[str]]) -> bool:
    page = (
        "<p>Results</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )
    return table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(ratio), views.html(page))[0]


@given(st.integers(3, 6), st.integers(3, 4), st.sampled_from([0.0, 0.1, 0.2]))
def test_group_heading_rows_are_left_out_of_the_ratio(groups, rows, ratio):
    """Group-heading rows are left out of `empty_cell_ratio`."""
    body = [
        row
        for g in range(groups)
        for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}{j}" for j in range(4)] for i in range(rows)))
    ]
    assert ratio_passes(ratio, body)
    assert ratio_passes(ratio, [[c or "-" for c in r] for r in body])


@given(st.integers(3, 6), st.integers(3, 4), st.sampled_from([0.1, 0.3, 0.5]))
def test_blanked_values_under_group_rows_fail(groups, rows, ratio):
    """Blanked values under group-heading rows fail `empty_cell_ratio`."""
    body = [
        row
        for g in range(groups)
        for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}", "", "", ""] for i in range(rows)))
    ]
    assert not ratio_passes(ratio, body)


@given(st.sampled_from([20, 100, 500]))
def test_a_table_of_group_rows_alone_is_judged_whole(n):
    """A table whose rows are all group-heading rows is judged whole and fails."""
    assert not ratio_passes(0.5, [[str(1900 + i), "", "", ""] for i in range(n)])


@given(st.integers(0, 40))
def test_adding_empty_cells_beside_group_rows_never_makes_a_failing_table_pass(extra):
    """Adding empty cells beside group rows never makes a failing table pass."""
    rows = [[f"G{i}", "", "", ""] for i in range(20)] + [[f"v{i}", "x", "y", "z"] for i in range(5)]
    rows += [[""] * 4 for _ in range(extra // 4)] + ([[""] * (extra % 4)] if extra % 4 else [])
    assert not ratio_passes(0.45, rows), extra


_NUMERAL_DIGITS = st.sampled_from(
    [
        ("1", "2", "3"),  # ASCII / Latin
        ("\u0661", "\u0662", "\u0663"),  # Arabic-Indic
        ("\u06f1", "\u06f2", "\u06f3"),  # Extended Arabic-Indic / Persian
        ("\u0967", "\u0968", "\u0969"),  # Devanagari
        ("\u0e51", "\u0e52", "\u0e53"),  # Thai
    ]
)


@given(st.lists(WORD, min_size=2, max_size=3, unique=True), _NUMERAL_DIGITS)
def test_in_block_newline_matches_space_and_flips_against_br(items, digits):
    """Inside `<p>`, `\\n` is a blank (laws.md, D12, A2): `\\n` and `" "` give the same verdict (fail)
    across numeral scripts, while replacing `\\n` with `<br>` flips fail to pass and vice versa."""
    with_nl = "<p>" + "\n".join(f"{digits[i]}. {w}" for i, w in enumerate(items)) + "</p>"
    with_sp = "<p>" + " ".join(f"{digits[i]}. {w}" for i, w in enumerate(items)) + "</p>"
    with_br = "<p>" + "<br>".join(f"{digits[i]}. {w}" for i, w in enumerate(items)) + "</p>"
    assert not list_ok(items, with_nl), with_nl
    assert list_ok(items, with_nl) == list_ok(items, with_sp), (with_nl, with_sp)
    assert list_ok(items, with_br), with_br
    assert list_ok(items, with_br.replace("<br>", "\n")) is False, with_br
    assert list_ok(items, with_nl.replace("\n", "<br>")) is True, with_nl
