"""Heading-level laws (`heading_levels.md`): relative heading order, shared depth, demotion,
markdown/HTML parity, numeric prefixes, duplicate headings, first-line rule, and hidden/alt parity."""

import html

from hypothesis import assume, given
from hypothesis import strategies as st
from support.witness import witness_check

from metamorphic.common import passes
from omni_parse_bench import page
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings, runners, schema

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)
NUMBERS = st.sampled_from(
    ["3.2 ", "1 ", "2.1.3 ", "§ 4 ", "1. ", "12 ", "4.5. ", "IV. ", "(a) ", "a) ", "1) "]
)
OUTSIDE = st.sampled_from(["Chapter 3 ", "Part 1 ", "Intro 3.2 ", "No. 4 "])


def dense(depths: list[int]) -> tuple[int, ...]:
    rank = {d: i for i, d in enumerate(sorted(set(depths)))}
    return tuple(rank[d] for d in depths)


def gold_hl(words, depths) -> headings.HeadingLevels:
    return headings.HeadingLevels(tuple(words), dense(depths))


def html_of(words, levels, plain=()) -> str:
    return "".join(
        f"<p>{w}</p>" if i in plain else f"<h{lv}>{w}</h{lv}>"
        for i, (w, lv) in enumerate(zip(words, levels, strict=True))
    )


def md_of(words, levels) -> str:
    return "\n\n".join(f"{'#' * lv} {w}" for w, lv in zip(words, levels, strict=True))


def ok(t, page_html) -> bool:
    return headings.heading_levels(t, views.html(page_html))[0]


def heading_ok(words, depths, page_html: str) -> bool:
    return headings.heading_levels(
        headings.HeadingLevels(tuple(words), tuple(depths)), views.html(page_html)
    )[0]


@st.composite
def pages(draw, low=1, high=6):
    """Distinct words, a depth for each, and the levels of an output that follow the depths."""
    words = draw(st.lists(WORD, min_size=2, max_size=6, unique=True))
    depths = [draw(st.integers(0, 2)) for _ in words]
    assume(len(set(depths)) >= 2)
    t = gold_hl(words, depths)
    top = max(t.depths)
    gap = draw(st.integers(1, 2))
    start = draw(st.integers(low, max(low, high - top * gap)))
    assume(start + top * gap <= high)
    return t, [start + d * gap for d in t.depths]


@given(pages(), st.integers(-5, 5))
def test_shifting_every_level_keeps_the_verdict(page, shift):
    """Headings whose levels follow the gold's depths pass `heading_levels`, and moving every level
    up or down by the same amount keeps the pass."""
    t, levels = page
    assert ok(t, html_of(t.headings, levels))
    moved = [lv + shift for lv in levels]
    assume(all(1 <= lv <= 6 for lv in moved))
    assert ok(t, html_of(t.headings, moved))
    other = [1 + (i % 2) for i in range(len(levels))]
    assert ok(t, html_of(t.headings, other)) is ok(t, html_of(t.headings, [lv + 1 for lv in other]))


@given(pages(), st.data())
def test_swapping_a_parent_and_a_child_level_fails(page, data):
    """Exchanging the levels of a heading and one of a deeper depth fails."""
    t, levels = page
    pairs = [(i, j) for i in range(len(levels)) for j in range(len(levels)) if t.depths[i] < t.depths[j]]
    i, j = data.draw(st.sampled_from(pairs))
    swapped = list(levels)
    swapped[i], swapped[j] = levels[j], levels[i]
    assert ok(t, html_of(t.headings, levels))
    assert not ok(t, html_of(t.headings, swapped))


@given(pages(), st.data(), st.sampled_from(["<p>{}</p>", "<p><b>{}</b></p>", "<div>{}</div>", "<b>{}</b>"]))
def test_a_heading_demoted_to_plain_text_fails(page, data, wrap):
    """Writing any one of the headings as a paragraph, bold text, or a div fails."""
    t, levels = page
    i = data.draw(st.integers(0, len(levels) - 1))
    parts = [
        wrap.format(w) if k == i else f"<h{lv}>{w}</h{lv}>"
        for k, (w, lv) in enumerate(zip(t.headings, levels, strict=True))
    ]
    assert ok(t, html_of(t.headings, levels))
    assert not ok(t, "".join(parts))


@given(pages(), st.lists(st.integers(1, 6), min_size=6, max_size=6))
def test_markdown_and_html_of_the_same_headings_agree(page, any_levels):
    """The verdict on a markdown page equals the verdict on the HTML of the same headings."""
    t, levels = page
    for lv in (levels, any_levels[: len(t.headings)]):
        with witness_check(locals()):
            assert ok(t, markdown.to_html(md_of(t.headings, lv))) is ok(t, html_of(t.headings, lv))
    under = {1: "=" * 4, 2: "-" * 4}
    setext = "\n\n".join(
        f"{w}\n{under[lv]}" if lv in under else f"{'#' * lv} {w}"
        for w, lv in zip(t.headings, levels, strict=True)
    )
    assert ok(t, markdown.to_html(setext)) is ok(t, html_of(t.headings, levels))


@given(pages(), st.randoms(use_true_random=False))
def test_only_the_order_of_the_levels_and_not_the_page_order_decides(page, rnd):
    """Writing the headings in any order or relabeling levels by any increasing map still passes;
    giving two headings of different depths one level fails."""
    t, levels = page
    idx = list(range(len(levels)))
    rnd.shuffle(idx)
    assert ok(t, html_of([t.headings[i] for i in idx], [levels[i] for i in idx]))
    distinct = sorted(set(levels))
    relabel = {lv: 1 + k for k, lv in enumerate(distinct)}
    assert ok(t, html_of(t.headings, [relabel[lv] for lv in levels]))
    a, b = distinct[0], distinct[1]
    merged = [a if lv == b else lv for lv in levels]
    assert not ok(t, html_of(t.headings, merged))


TITLES = st.lists(WORD, min_size=2, max_size=6, unique=True)


def _out_titles(titles, depths, level_of) -> str:
    return "".join(f"<h{level_of(d)}>{t}</h{level_of(d)}>" for t, d in zip(titles, depths, strict=True))


def _ok_titles(titles, depths, level_of) -> bool:
    t = headings.HeadingLevels(tuple(titles), tuple(depths))
    return headings.heading_levels(t, views.html(_out_titles(titles, depths, level_of)))[0]


@given(TITLES, st.data())
def test_headings_written_at_their_gold_depths_pass(titles, data):
    """A `heading_levels` test passes an output that writes its gold headings at levels following
    the gold's depths."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    assert _ok_titles(titles, depths, lambda d: d + 1)


@given(TITLES, st.data(), st.integers(1, 3))
def test_a_uniform_level_shift_passes(titles, data, shift):
    """The same test passes the headings with every level shifted by the same amount."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    assert _ok_titles(titles, depths, lambda d: d + 1 + shift)


@given(TITLES, st.data())
def test_two_adjacent_depths_swapped_fail(titles, data):
    """The same test fails the headings with two adjacent depths swapped."""
    depths = [data.draw(st.integers(0, 2)) for _ in titles]
    ds = sorted(set(depths))
    if len(ds) < 2:
        depths[0], depths[-1] = 0, 1
        ds = [0, 1]
    a, b = ds[0], ds[1]
    assert not _ok_titles(titles, depths, lambda d: {a: b, b: a}.get(d, d) + 1)


@given(
    st.lists(WORD, min_size=2, max_size=5, unique=True),
    st.lists(NUMBERS, min_size=5, max_size=5),
    st.lists(st.integers(0, 1), min_size=5, max_size=5),
)
def test_a_number_before_every_heading_never_changes_the_verdict(titles, numbers, depths):
    """A `heading_levels` test passes an output whose headings carry a section number or list marker
    before their text whenever it passes the output without."""
    n = len(titles)
    ds = depths[:n]
    if len(set(ds)) < 2:
        ds = [0, *([1] * (n - 1))]
    levels = [lv + 1 for lv in ds]
    g = headings.HeadingLevels(tuple(titles), tuple(ds))
    plain = "".join(f"<h{lv}>{t}</h{lv}>" for t, lv in zip(titles, levels, strict=True))
    numbered = "".join(
        f"<h{lv}>{numbers[i]}{t}</h{lv}>" for i, (t, lv) in enumerate(zip(titles, levels, strict=True))
    )
    assert headings.heading_levels(g, views.html(plain))[0]
    assert headings.heading_levels(g, views.html(numbered))[0], numbered


@given(st.lists(WORD, min_size=2, max_size=4, unique=True), OUTSIDE, st.integers(0, 1))
def test_a_prefix_outside_the_rule_or_wrong_levels_still_fail(titles, prefix, how):
    """A heading prefix holding a letter run or numbered headings at wrong levels still fail."""
    n = len(titles)
    g = headings.HeadingLevels(tuple(titles), (0, *([1] * (n - 1))))
    if how == 0:
        out = f"<h1>{prefix}{titles[0]}</h1>" + "".join(f"<h2>{t}</h2>" for t in titles[1:])
    else:
        out = f"<h2>3.2 {titles[0]}</h2>" + "".join(
            f"<h1>3.{i} {t}</h1>" for i, t in enumerate(titles[1:], 1)
        )
    assert not headings.heading_levels(g, views.html(out))[0], out


@given(st.lists(WORD, min_size=2, max_size=4, unique=True), st.integers(1, 3), st.booleans())
def test_a_heading_written_twice_may_be_any_of_its_copies(words, gap, decoys_first):
    """A gold heading written more than once on the page passes when some choice of one copy for
    each gold heading keeps the depths."""
    depths = [0] + [1] * (len(words) - 1)
    real = "".join(f"<h{1 + gap * d}>{w}</h{1 + gap * d}>" for w, d in zip(words, depths, strict=True))
    decoys = "".join(f"<h1>{w}</h1>" for w in words[1:])
    assert heading_ok(words, depths, real)
    assert heading_ok(words, depths, decoys + real if decoys_first else real + decoys)
    assert not heading_ok(words, depths, f"<h1>{words[0]}</h1>" + decoys)


@given(st.lists(WORD, min_size=2, max_size=4, unique=True), st.integers(1, 5), st.data())
def test_gold_headings_of_one_depth_must_share_one_level(words, level, data):
    """Gold headings that are all siblings pass when written at one level and fail when any one is
    written at another level."""
    depths = [0] * len(words)
    same = "".join(f"<h{level}>{w}</h{level}>" for w in words)
    assert heading_ok(words, depths, same)
    i = data.draw(st.integers(0, len(words) - 1))
    other = data.draw(st.sampled_from([x for x in range(1, 7) if x != level]))
    moved = "".join(
        f"<h{other if j == i else level}>{w}</h{other if j == i else level}>" for j, w in enumerate(words)
    )
    assert not heading_ok(words, depths, moved)


@given(
    st.lists(WORD, min_size=2, max_size=4, unique=True),
    st.lists(WORD, max_size=3),
    st.sampled_from(["", "3.2 ", "1 ", "(a) ", "iv. "]),
    st.sampled_from(["upper", "title"]),
)
def test_a_heading_is_read_folded_behind_a_marker_and_before_more_text(words, more, prefix, case):
    """A gold heading is found in a page heading whose text begins with it after folding."""
    depths = [0] + [1] * (len(words) - 1)
    form = (lambda w: w.upper()) if case == "upper" else (lambda w: w.title())
    page = "".join(
        f"<h{1 + d}>{prefix}{form(w)}{' ' + ' '.join(more) if more else ''}</h{1 + d}>"
        for w, d in zip(words, depths, strict=True)
    )
    assert heading_ok(words, depths, page)
    wrong = "".join(
        f"<h{1 + d}>{prefix}{form('q' + w)}</h{1 + d}>" for w, d in zip(words, depths, strict=True)
    )
    assert not heading_ok(words, depths, wrong)


def _heading_vs_present(text: str, page_text: str) -> tuple[bool, bool]:
    page = f"<h1>{page_text}</h1>"
    heading = runners.run("heading_levels", headings.HeadingLevels((text,), (0,)), views.html(page))[0]
    present = runners.run("present", schema.Present(schema.Text(text, 0)), views.html(page))[0]
    return heading, present


@given(
    st.sampled_from(
        [
            "Related work here",
            "Introduction to methods",
            "Total due now",
            "Models of 10 kg",
            "Methods and results",
        ]
    ),
    st.sampled_from(["{}", "{0}<sup>1</sup>{1}", "{}<sup>1</sup>", "{}<sup>*</sup>", "{}\u00b2", "{0}{1}"]),
)
def test_a_headings_text_is_found_as_present_finds_it(gold, shape):
    """On a page that holds one heading and nothing else, `heading_levels` passes the heading's text
    exactly where `present` finds it."""
    words = gold.split(" ")
    written = {
        "{}": gold,
        "{0}<sup>1</sup>{1}": f"{words[0]}<sup>1</sup> {' '.join(words[1:])}",
        "{}<sup>1</sup>": gold + "<sup>1</sup>",
        "{}<sup>*</sup>": gold + "<sup>*</sup>",
        "{}\u00b2": gold + "\u00b2",
        "{0}{1}": gold.replace(" ", "", 1),
    }[shape]
    for page_text in (written, written.replace(" ", "<br>", 1)):
        heading, present = _heading_vs_present(gold, page_text)
        with witness_check(locals()):
            assert heading == present, (gold, page_text, heading, present)


@given(
    st.sampled_from(["Related work", "Methods and data", "Total due"]),
    st.sampled_from([0, 10, 1900, 2100, 5000, 50]),
    st.sampled_from([0, 100, 900, 1800, 2100, 3000]),
    st.booleans(),
)
def test_a_heading_is_its_first_line_whatever_the_attribute_or_the_block_after_it(gold, attr, extra, mark):
    """A heading is found by `heading_levels` as `present` finds it regardless of attribute length
    and nested blocks after its first line."""
    first, _, rest = gold.partition(" ")
    shown = f"{first}<sup>1</sup> {rest}" if mark else gold
    tail = "<p>" + ("and more text here " * (extra // 19 + 1))[:extra] + "</p>" if extra else ""
    page = f'<h1><span data-id="{"x" * attr}">{shown}</span>{tail}</h1>'
    heading = runners.run("heading_levels", headings.HeadingLevels((gold,), (0,)), views.html(page))[0]
    assert heading, (attr, extra, mark)
    assert not runners.run(
        "heading_levels", headings.HeadingLevels(("Other words",), (0,)), views.html(page)
    )[0]
    if extra:
        beyond = f"{gold} and more text"
        longer = headings.HeadingLevels((beyond,), (0,))
        assert not runners.run("heading_levels", longer, views.html(page))[0]


_ALT_WORDS = st.sampled_from(["Secret", "Revenue", "Alpha", "SecA", "Total", "Q1"])
_VIS_WORDS = st.sampled_from(["Visible", "Report", "Summary", "Item", "Data"])
_IMG_VARIANTS = st.sampled_from(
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
_HIDDEN_VARIANTS = st.sampled_from(
    [
        "<span hidden>{x}</span>",
        '<span style="display:none">{x}</span>',
        '<span style="visibility:hidden">{x}</span>',
        "<template>{x}</template>",
    ]
)


@given(_ALT_WORDS, _VIS_WORDS, _IMG_VARIANTS, _HIDDEN_VARIANTS)
def test_headings_read_matches_reader_on_img_alt_and_hidden_elements(hid_word, vis_word, img_tmpl, hid_tmpl):
    """Heading text comes from the one reader: an `<h1>` holding only an `<img ... alt=X>` or a hidden
    element is unread by `headings.read` and fails `heading_levels`, while visible text beside it passes."""
    img = img_tmpl.format(x=hid_word)
    hid = hid_tmpl.format(x=hid_word)
    assert page.heading_texts(f"<h1>{img}</h1>") == []
    assert page.heading_texts(f"<h1>{hid}</h1>") == []
    assert not passes(headings.HeadingLevels((hid_word, "Sub"), (0, 1)), f"<h1>{img}</h1><h2>Sub</h2>")
    assert not passes(headings.HeadingLevels((hid_word, "Sub"), (0, 1)), f"<h1>{hid}</h1><h2>Sub</h2>")

    vis_page = f"<h1>{vis_word} {img} {hid}</h1><h2>Sub</h2>"
    assert page.heading_texts(vis_page) == [(1, vis_word), (2, "Sub")]
    assert passes(headings.HeadingLevels((vis_word, "Sub"), (0, 1)), vis_page)

    ctrl_page = f'<h1><input value="{vis_word}"></h1><h2>Sub</h2>'
    assert page.heading_texts(ctrl_page) == [(1, vis_word), (2, "Sub")]
    assert passes(headings.HeadingLevels((vis_word, "Sub"), (0, 1)), ctrl_page)


def _page(t, level_of) -> str:
    p = t.params
    return "".join(
        f"<h{level_of(d)}>{html.escape(h)}</h{level_of(d)}>"
        for h, d in zip(p.headings, p.depths, strict=True)
    )
