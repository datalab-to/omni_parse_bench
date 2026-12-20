"""HTML parsing, visibility, styling, empty-output gate, blank-page rule, degenerate caps, and
missing/malformed output & score aggregation laws (`reader.md`, `laws.md`)."""

import re
import statistics
import types
from itertools import zip_longest

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from omni_bench_core.errors import SystemFailed
from support.answers import TESTS, answer
from support.shard import pool_shard
from support.strategies import MARK, WORD
from support.witness import witness_check
from support.work_lines import assert_linear_work

from metamorphic.common import NUMBER, TEXT, escaped, passes, text_strings
from metamorphic.common import ru_verdicts as _ru_verdicts
from omni_parse_bench import score
from omni_parse_bench.chain import fold_text as fold
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    compare,
    empty_page,
    ops,
    runners,
    schema,
    table_cells,
)
from omni_parse_bench.scorers.unit_tests import (
    layout as layout_format,
)
from omni_parse_bench.scorers.unit_tests import (
    tests as gold,
)

# ------------------------------------------------------------------------------------ blank-page rule

KINDS = ["figure", "form", "table", "equation", "code", "list"]
LABELS = ["text", "heading", "figure", "form", "table", "page_furniture"]
NEAR = {
    "id": "near",
    "test_type": "page_near_empty",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {"max": {"value": 20}},
    "settings": {},
}
BOX = [[0.1, 0.1, 0.9, 0.2]]
EMPTY_HTML = ["", " \n ", "<p> </p>", "<div></div>"]


def layout_absent(i: str, kinds: list[str]) -> dict:
    return {
        "id": i,
        "test_type": "layout_absent",
        "output_type": "blocks",
        "derivation": "authored",
        "tags": [],
        "args": {"kinds": {"value": kinds}},
        "settings": {},
    }


def layout_kind(i: str, kind: str) -> dict:
    return {
        "id": i,
        "test_type": "layout_kind",
        "output_type": "blocks",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": "x", "place": BOX}, "kind": {"value": kind}},
        "settings": {},
    }


def _blank_verdicts(page: dict, pred: dict) -> dict[str, tuple[str, str]]:
    return {v.id: (v.result, v.why) for v in score(pred, gold.parse("p", page))}


def layout_tests(kinds: list[str], label: str) -> list[dict]:
    return [layout_absent("a", kinds), layout_kind("k", label)]


@given(
    st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True),
    st.sampled_from(LABELS),
    st.sampled_from(["near", "flag", "both"]),
    st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]),
)
def test_on_a_blank_page_a_missing_blocks_output_reads_as_no_blocks(kinds, label, how, html):
    """On a blank page, a missing or None `blocks` output reads as `[]` for every layout test."""
    tests = layout_tests(kinds, label) + ([NEAR] if how in ("near", "both") else [])
    page = {"tests": tests} | ({"blank": True} if how in ("flag", "both") else {})
    empty = _blank_verdicts(page, {"html": html, "blocks": []})
    assert _blank_verdicts(page, {"html": html}) == empty
    assert _blank_verdicts(page, {"html": html, "blocks": None}) == empty
    assert empty["a"][0] == "pass"


@given(
    st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True),
    st.sampled_from(LABELS),
    st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]),
)
def test_on_a_page_that_is_not_blank_a_missing_blocks_output_fails_every_layout_test(kinds, label, html):
    """On a non-blank page, missing or None `blocks` fails every layout test with `no blocks output`."""
    page = {"tests": layout_tests(kinds, label)}
    for pred in ({"html": html}, {"html": html, "blocks": None}):
        with witness_check(locals()):
            assert _blank_verdicts(page, pred) == {
                "a": ("fail", "no blocks output"),
                "k": ("fail", "no blocks output"),
            }
    blank = {"tests": layout_tests(kinds, label) + [NEAR], "blank": True}
    assert {r for r, _ in _blank_verdicts(blank, {}).values()} == {"fail"}
    assert {r for r, _ in _blank_verdicts(blank, {"html": None, "blocks": None}).values()} == {"fail"}


@given(
    st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True),
    st.sampled_from(["near", "flag"]),
    st.sampled_from(EMPTY_HTML),
)
def test_taking_the_blank_marker_away_turns_a_missing_blocks_output_back_into_a_failure(kinds, how, html):
    """Removing the blank marker turns a missing `blocks` output back into a failure."""
    tests = [layout_absent("a", kinds)]
    blank = {"tests": tests + [NEAR]} if how == "near" else {"tests": tests, "blank": True}
    plain = {"tests": tests}
    assert _blank_verdicts(blank, {"html": html})["a"][0] == "pass"
    assert _blank_verdicts(plain, {"html": html})["a"] == ("fail", "no blocks output")


@given(
    st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True),
    st.sampled_from(LABELS),
    st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]),
    st.sampled_from(
        [None, "missing", [], [{"label": "figure", "bbox": BOX[0]}], [{"label": "text", "bbox": BOX[0]}]]
    ),
)
def test_a_page_near_empty_test_and_the_blank_marker_give_the_same_verdicts(kinds, label, html, blocks):
    """`page_near_empty` and `"blank": true` give the same layout verdicts."""
    pred = {"html": html} if blocks == "missing" else {"html": html, "blocks": blocks}
    tests = layout_tests(kinds, label)
    by_test = _blank_verdicts({"tests": tests + [NEAR]}, pred)
    by_flag = _blank_verdicts({"tests": tests, "blank": True}, pred)
    assert {k: v for k, v in by_test.items() if k != "near"} == by_flag


# ------------------------------------------------------------------------------------ empty-output gate

EG_STRINGS = sorted({x for t in TESTS for x in text_strings(t.params) if ops.absent_floor_ok(x)})
EG_KINDS = [k for k in views.LABELS if k != "text"]
EG_EMPTY_HTML = [
    "",
    " \n ",
    "<p> </p><br>",
    "\u200b\ufeff\u00ad",
    "<div></div>",
    "<img src='a.png' alt='a long description of the scan'>",
]
EG_BLANK = {
    "id": "blank",
    "test_type": "page_near_empty",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {"max": {"value": 20}},
    "settings": {},
}


def _eg_raw(kind: str, x: str, i: str = "a") -> dict:
    base = {"id": i, "derivation": "authored", "tags": [], "output_type": "html"}
    if kind == "absent":
        return base | {
            "test_type": "absent",
            "args": {"content": {"text": x, "max_diffs": 0}},
            "settings": {},
        }
    if kind == "no_excess_repeats":
        return base | {
            "test_type": "no_excess_repeats",
            "args": {"content": {"text": x}},
            "settings": {"min_run": 16},
        }
    return base | {
        "test_type": "layout_absent",
        "output_type": "blocks",
        "args": {"kinds": {"value": [EG_KINDS[len(x) % len(EG_KINDS)]]}},
        "settings": {},
    }


def _eg_loadable(kind: str, x: str) -> bool:
    try:
        gold.parse("p", {"tests": [_eg_raw(kind, x)]})
    except ValueError:
        return False
    return True


def _eg_verdict(kind: str, x: str, pred: dict, blank: bool = False, limit: int = 20) -> tuple[bool, str]:
    near = EG_BLANK | {"args": {"max": {"value": limit}}}
    r = {
        r.id: r
        for r in score(pred, gold.parse("p", {"tests": [_eg_raw(kind, x), *([near] if blank else [])]}))
    }["a"]
    return r.result == "pass", r.why


def _eg_own(kind: str, x: str, pred: dict) -> bool:
    [t] = gold.parse("p", {"tests": [_eg_raw(kind, x)]})
    if t.output_type == "blocks":
        return layout_format.layout_absent(t.params, views.blocks(pred["blocks"]))[0]
    return runners.TYPES[t.test_type][1](t.params, views.html(pred["html"]))[0]


@given(
    st.sampled_from(EG_STRINGS),
    st.sampled_from(["absent", "no_excess_repeats", "layout_absent"]),
    st.sampled_from(EG_EMPTY_HTML),
)
def test_an_empty_output_passes_a_negative_test_on_a_normal_page(x, kind, html):
    """An empty output passes negative tests (`absent`, `no_excess_repeats`, `layout_absent`) on a
    normal page."""
    assume(_eg_loadable(kind, x))
    ok, why = _eg_verdict(kind, x, {"html": html, "blocks": []})
    assert ok, (kind, html, why)


@given(
    st.sampled_from(EG_STRINGS),
    st.sampled_from(["absent", "no_excess_repeats", "layout_absent"]),
    st.sampled_from(EG_EMPTY_HTML),
    st.integers(0, 500),
)
def test_an_empty_output_passes_a_negative_test_on_a_blank_page(x, kind, html, limit):
    """An empty output passes negative tests on a blank page."""
    assume(_eg_loadable(kind, x))
    assert _eg_verdict(kind, x, {"html": html, "blocks": []}, blank=True, limit=limit)[0], (
        kind,
        html,
        limit,
    )
    if kind == "layout_absent":
        no_blocks = {"html": html, "blocks": None}
        assert _eg_verdict(kind, x, no_blocks, blank=True, limit=limit)[0], (kind, html, limit)
        assert not _eg_verdict(kind, x, no_blocks)[0], (kind, html)


@given(
    st.sampled_from(EG_STRINGS),
    st.sampled_from(["absent", "no_excess_repeats", "layout_absent"]),
    st.integers(0, 4),
    st.booleans(),
)
def test_an_output_that_writes_something_gets_its_runners_verdict(x, kind, which, blank):
    """For an output that writes something, `score` gives a negative test its runner's verdict."""
    assume(_eg_loadable(kind, x))
    e = escaped(x)
    html = [
        f"<p>{e}</p>",
        f"<p>{escaped(x[:5] + x[6:])}</p>",
        "<p>Some other text, unrelated.</p>",
        f"<img src='a.png' alt='{e}'><p>Other text.</p>",
        f"<p>{e} {e}</p>",
    ][which]
    blocks = [
        {"label": "table", "bbox": [0, 0, 1, 1], "text": x},
        {"label": "text", "bbox": [0, 0, 1, 1], "text": x},
        {"label": "heading", "bbox": [0, 0, 1, 1], "text": ""},
        {"label": "text", "bbox": [0, 0, 1, 1], "text": ""},
        {"label": "table", "bbox": [0, 0, 1, 1], "text": ""},
    ][which]
    pred = {"html": html, "blocks": [blocks]}
    assert _eg_verdict(kind, x, pred, blank)[0] == _eg_own(kind, x, pred), (kind, html, blocks, blank)


# ------------------------------------------------------------------------------------ markdown, styling, HTML

CELL_TEXT = st.one_of(WORD, MARK).map(str.strip).filter(bool)
GRID = st.integers(2, 3).flatmap(
    lambda w: st.lists(st.lists(CELL_TEXT, min_size=w, max_size=w), min_size=2, max_size=4)
)


def as_markdown_and_html(paragraphs) -> tuple[str, str]:
    return markdown.to_html("\n\n".join(paragraphs)), "".join(f"<p>{escaped(x)}</p>" for x in paragraphs)


@example(rows=[["a", "b", "c"], ["$5", "x_1", "US$6"]])
@given(GRID)
def test_a_table_as_markdown_or_html_gets_the_same_cell_verdicts(rows):
    """A table written as markdown pipe table or HTML gets the same `table_cell` verdicts."""
    line = lambda r: "| " + " | ".join(r) + " |"
    md = markdown.to_html("\n".join([line(rows[0]), "|" + "---|" * len(rows[0]), *map(line, rows[1:])]))
    head = "<thead><tr>" + "".join(f"<th>{escaped(x)}</th>" for x in rows[0]) + "</tr></thead>"
    body = "".join("<tr>" + "".join(f"<td>{escaped(x)}</td>" for x in r) + "</tr>" for r in rows[1:])
    html = f"<table>{head}<tbody>{body}</tbody></table>"
    for i, row in enumerate(rows[1:], 1):
        for j, x in enumerate(row):
            near = {
                "top_heading": rows[0][j],
                "up": rows[i - 1][j],
                "left": row[j - 1] if j else None,
                "right": row[j + 1] if j + 1 < len(row) else None,
                "down": rows[i + 1][j] if i + 1 < len(rows) else None,
            }
            p = table_cells.TableCell(x, {k: v for k, v in near.items() if v is not None}, 0)
            with witness_check(locals()):
                assert passes(p, html), (html, p)
            with witness_check(locals()):
                assert passes(p, md) == passes(p, html), (md, html, p)




@example(paragraphs=["lorem _", "• ____"])
@given(st.lists(st.sampled_from(["lorem _", "• ____", "ipsum", "• dolor", "• ___"]), min_size=2, max_size=3))
def test_a_paragraph_opening_with_a_bullet_gets_the_same_verdict_as_markdown_or_html(paragraphs):
    """Paragraphs opening with a bullet glyph get the same text verdicts as markdown or HTML."""
    md, html = as_markdown_and_html(paragraphs)
    for x in paragraphs:
        p = schema.Present(schema.Text(x, 0))
        if x in ("ipsum", "\u2022 dolor"):
            with witness_check(locals()):
                assert passes(p, md) and passes(p, html), (md, html, x)
    for x in paragraphs:
        p = schema.Present(schema.Text(x, 0))
        with witness_check(locals()):
            assert passes(p, md) == passes(p, html), (md, html, x)


@example(words=["Revenue", "12"], marker="-", at=1)
@given(
    st.lists(st.sampled_from(["Revenue", "lorem", "ipsum", "12", "x9"]), min_size=1, max_size=3),
    st.sampled_from("-*+"),
    st.integers(0, 3),
)
def test_a_paragraph_that_is_only_a_list_marker_is_an_empty_item_in_markdown(words, marker, at):
    """A paragraph that is only `-`, `*`, or `+` is an empty list marker in markdown, never text."""
    paragraphs = [*words[:at], marker, *words[at:]]
    md, html = as_markdown_and_html(paragraphs)
    for x in paragraphs:
        p = schema.Present(schema.Text(x, 0))
        with witness_check(locals()):
            assert passes(p, html) and passes(p, md) == (x != marker), (md, html, x)


def test_a_trailing_underscore_beside_a_bullet_blank_passes_as_markdown_and_as_html():
    """`'lorem _'` before `'• ____'` passes as markdown and as HTML."""

    def verdicts(first, second):
        md, html = as_markdown_and_html([first, second])
        p = schema.Present(schema.Text(first, 0))
        return passes(p, md), passes(p, html)

    for first, second in (
        ("lorem _", "\u2022 ____"),
        ("lorem _", "\u2022 dolor"),
        ("lorem _", "\u2022 x ____"),
        ("lorem", "\u2022 ____"),
    ):
        with witness_check(locals()):
            assert verdicts(first, second) == (True, True), (first, second)


ANSWERS = [t.params for t in [*TEXT, *NUMBER] if isinstance(t.params, schema.Present)]


def answer_text(p) -> str:
    return p.content.text if isinstance(p.content, schema.Text) else p.content.number


@given(
    st.sampled_from(ANSWERS),
    st.sampled_from(["b", "i", "span", "em", "strong", "u", "small", "a"]),
    st.sampled_from(["all", "head", "tail"]),
    st.integers(0, 500),
)
def test_inline_styling_does_not_change_a_present_verdict(p, tag, where, cut):
    """Inline styling (`<b>`, `<i>`, `<span>`, `<em>`, `<strong>`, `<u>`, `<small>`, `<a>`) does not
    change a `present` verdict."""
    s = answer_text(p)
    cut = cut % (len(s) + 1)
    a, b = escaped(s[:cut]), escaped(s[cut:])
    styled = {
        "all": f"<{tag}>{escaped(s)}</{tag}>",
        "head": f"<{tag}>{a}</{tag}>{b}",
        "tail": f"{a}<{tag}>{b}</{tag}>",
    }
    assert passes(p, f"<p>{styled[where]}</p>")




@example(p=schema.Present(schema.Number("1,240.00")))
@given(st.sampled_from(ANSWERS))
def test_a_footnote_mark_before_the_answer_does_not_change_a_present_verdict(p):
    """A text or number test passes on its answer preceded by `<sup>1</sup>` and a blank."""
    assume(answer_text(p)[:1] not in "²³¹⁰⁴⁵⁶⁷⁸⁹")
    assert passes(p, f"<p><sup>1</sup> {escaped(answer_text(p))}</p>")


PHRASE = st.lists(
    st.sampled_from(["Smith", "and", "Jones", "Probiotic", "strains", "lorem", "ipsum"]),
    min_size=2,
    max_size=4,
)


@example(words=["Smith", "and", "Jones"], at=0, n=1, spaced=False, a=12, b=4)
@given(PHRASE, st.integers(0, 2), st.integers(1, 99), st.booleans(), st.integers(1, 999), st.integers(0, 999))
def test_a_bracketed_footnote_marker_inside_a_phrase_is_ignored(words, at, n, spaced, a, b):
    """A bracketed footnote marker `[n]` after an inner word is ignored; between two numbers it keeps
    them apart."""
    at = at % (len(words) - 1)
    marked = [f"{w}{' ' * spaced}[{n}]" if i == at else w for i, w in enumerate(words)]
    assert passes(schema.Present(schema.Text(" ".join(words), 0)), f"<p>{' '.join(marked)}</p>")
    assume(f"{a}{b}" not in f"{a}{n}{b}")
    assert not passes(schema.Present(schema.Text(f"{a}{b}", 0)), f"<p>{a}[{n}]{b}</p>")


@example(words=["Probiotic", "strains"], at=0, n=1)
@given(PHRASE, st.integers(0, 2), st.integers(1, 99))
def test_a_superscript_footnote_mark_inside_a_phrase_is_ignored(words, at, n):
    """A `<sup>n</sup>` footnote mark after an inner word is ignored."""
    at = at % (len(words) - 1)
    marked = [f"{w}<sup>{n}</sup>" if i == at else w for i, w in enumerate(words)]
    assert passes(schema.Present(schema.Text(" ".join(words), 0)), f"<p>{' '.join(marked)}</p>")


LETTERS = st.text("abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=4)
ANSWER = st.lists(
    st.sampled_from(["Total", "due", "lorem", "ipsum", "12", "x9"]), min_size=1, max_size=3
).map(" ".join)


@example(name="q", middle=["Total due"])
@given(LETTERS, st.lists(ANSWER, min_size=1, max_size=3))
def test_a_stray_less_than_sign_stays_text_and_keeps_the_blocks_after_it(name, middle):
    """A stray `<` stays text and a later `>` does not erase the blocks between them."""
    page = f"<p>p <{name}</p>" + "".join(f"<p>{x}</p>" for x in middle) + "<p>r> s</p>"
    for x in [f"p <{name}", *middle, "r> s"]:
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(x, 0)), page), (page, x)


@example(n=125, cut=2, comment=" x ")
@given(st.integers(10, 99999), st.integers(1, 4), st.text("abc -", max_size=5))
def test_a_comment_inside_a_number_leaves_no_space(n, cut, comment):
    """An HTML comment between two digits of a number leaves no space."""
    s = str(n)
    cut = 1 + cut % (len(s) - 1)
    assert passes(schema.Present(schema.Number(s)), f"<p>{s[:cut]}<!--{comment}-->{s[cut:]}</p>")


@example(answer="Total due", tag="o:p", at=1)
@given(ANSWER, st.sampled_from(["o:p", "w:sdt", "st1:place", "v:shape"]), st.integers(0, 5))
def test_a_namespaced_tag_is_dropped_like_any_tag(answer, tag, at):
    """Empty namespaced tags (`<o:p></o:p>`, etc.) are dropped like any tag."""
    words = answer.split(" ")
    at = at % len(words)
    tagged = " ".join(f"{w}<{tag}></{tag}>" if i == at else w for i, w in enumerate(words))
    assert passes(schema.Present(schema.Text(answer, 0)), f"<p>{tagged}</p>")


@example(answer="Total", tag="span", value="a>b", quote='"')
@given(
    ANSWER,
    st.sampled_from(["span", "a", "p", "div", "td"]),
    st.text("ab> =", max_size=6),
    st.sampled_from(["'", '"']),
)
def test_a_greater_than_sign_inside_a_quoted_attribute_does_not_end_the_tag(answer, tag, value, quote):
    """A `>` inside a quoted attribute does not end the tag."""
    body = f"<{tag} title={quote}{value}{quote}>{escaped(answer)}</{tag}>"
    page = f"<table><tr>{body}</tr></table>" if tag == "td" else f"<p>{body}</p>"
    assert fold(views.text(page)) == fold(answer), views.text(page)
    assert passes(schema.Present(schema.Text(answer, 0)), page)


PARAGRAPH = st.lists(st.one_of(WORD, MARK), min_size=1, max_size=6).map(" ".join).map(str.strip).filter(bool)




def test_an_added_paragraph_does_not_join_a_leader_run():
    """A block break stops a leader run."""

    def text(x):
        return schema.Present(schema.Text(x, 0))

    assert passes(text("a _"), "<p>a _</p><p>___</p>") and passes(text("a _"), "<p>___</p><p>a _</p>")
    assert passes(text("a b"), "<p>a ____ b</p>") and not passes(text("a b"), "<p>a ___ b</p>")


@example(text="well-", extra="known")
@given(st.sampled_from(["well-", "Head-", "re-"]), st.sampled_from(["known", "quarters", "done"]))
def test_adding_a_paragraph_does_not_join_a_text_tests_line_end_hyphen(text, extra):
    """A paragraph added after a hyphen-ending paragraph does not join it."""
    p = schema.Present(schema.Text(text, 0))
    assert passes(p, f"<p>{text}</p>")
    assert passes(p, f"<p>{text}</p><p>{extra}</p>")


NOTHING = [
    "",
    " ",
    "\n",
    "\u00a0",
    "\u200b",
    "\ufeff",
    "\u00ad",
    "<br>",
    "<!-- c -->",
    "<p> </p>",
    "<math></math>",
    "<img alt='stamp'>",
    "<input type=hidden value=v>",
    "<ol><li></li></ol>",
]


@given(st.text("abc ", max_size=6), st.lists(st.sampled_from(NOTHING), max_size=4), st.integers(0, 6))
def test_adding_what_shows_nothing_does_not_change_a_near_empty_verdict(letters, extras, limit):
    """Adding markup or characters that show nothing never changes a `page_near_empty` verdict."""
    test = empty_page.PageNearEmpty(limit)
    base = f"<p>{letters}</p>"
    inside = "".join(x for pair in zip_longest(letters, extras, fillvalue="") for x in pair)
    for page in ("".join(extras) + base, base + "".join(extras), f"<p>{inside}</p>"):
        with witness_check(locals()):
            assert passes(test, page) == passes(test, base)


# ------------------------------------------------------------------------------------ outputs and scores

OUTPUTS = ("html", "blocks")
BAD_HTML = [0, 1.5, True, [], {}, b"<p>x</p>", ["<p>x</p>"], {"html": "<p>x</p>"}]
GOOD_BOX = [0.1, 0.1, 0.5, 0.2]
BAD_BLOCKS = [
    {},
    "text",
    5,
    (1, 2),
    [1],
    ["text"],
    [{"label": "text"}],
    [{"bbox": GOOD_BOX}],
    [{"label": "text", "bbox": GOOD_BOX, "extra": 1}],
    [{"label": "paragraph", "bbox": GOOD_BOX}],
    [{"label": 5, "bbox": GOOD_BOX}],
    [{"label": "text", "bbox": GOOD_BOX[:3]}],
    [{"label": "text", "bbox": [*GOOD_BOX, 0.9]}],
    [{"label": "text", "bbox": [0.1, 0.1, 1.5, 0.2]}],
    [{"label": "text", "bbox": [-0.1, 0.1, 0.5, 0.2]}],
    [{"label": "text", "bbox": ["0.1", 0.1, 0.5, 0.2]}],
    [{"label": "text", "bbox": [True, 0.1, 0.5, 0.2]}],
    [{"label": "text", "bbox": "0.1 0.1 0.5 0.2"}],
    [{"label": "text", "bbox": GOOD_BOX, "text": 5}],
    [{"label": "text", "bbox": GOOD_BOX}, "x"],
]
HTML_TESTS = [t for t in TESTS if t.output_type == "html"]
NOISY = HTML_TESTS[:: max(1, len(HTML_TESTS) // 60)]
PAGES: dict[str, list] = {}
for _t in TESTS:
    PAGES.setdefault(_t.page_id, []).append(_t)
SAMPLE = dict(
    pool_shard(
        [(p, ts) for i, (p, ts) in enumerate(PAGES.items()) if i % (20 if len(PAGES) > 200 else 1) == 0]
    )
)
NEGATIVE_TYPES = (
    "page_near_empty",
    "layout_absent",
    "no_excess_repeats",
    "max_tables",
    "empty_cell_ratio",
    "no_block_in_cell",
    "no_invented_text",
    "alt_text",
)
FAMILY = {
    "present": "text",
    "order": "text",
    "repeat": "text",
    "page_near_empty": "text",
    "table_cell": "tables",
    "layout_kind": "layout",
    "format": "format",
}
READS = {**dict.fromkeys(FAMILY, "html"), "layout_kind": "blocks"}


def verdict_of(pred, t):
    [v] = compare.score(pred, [t])
    return v


@settings(deadline=None)
@given(t=st.sampled_from(list(pool_shard(TESTS))))
@example(t=TESTS[0])
def test_a_test_whose_output_is_missing_fails_as_no_output_and_the_others_are_unaffected(t):
    """A test fails as `no <output> output` when its output is absent or None."""
    blank = {x.page_id for x in TESTS if x.blank or x.test_type == "page_near_empty"}
    right = answer(t)
    other = next(o for o in OUTPUTS if o != t.output_type)
    stand_in = {other: [] if other == "blocks" else "<p>x</p>"}
    assert verdict_of(right, t).result == "pass", t.id
    reads_blocks_as_none = t.page_id in blank and t.output_type == "blocks"
    stand_ins = [] if reads_blocks_as_none else [stand_in, {**stand_in, t.output_type: None}]
    for pred in [{}, {t.output_type: None}, *stand_ins]:
        got = verdict_of(pred, t)
        with witness_check(locals()):
            assert (got.result, got.why) == ("fail", f"no {t.output_type} output"), (t.id, pred)
    for pred in [right, {**right, other: None}, {**right, other: BAD_HTML[0] if other == "html" else {}}]:
        with witness_check(locals()):
            assert verdict_of(pred, t).result == "pass", (t.id, pred)


@settings(deadline=None)
@given(t=st.sampled_from(list(pool_shard(TESTS))), bad_idx=st.integers(0, len(BAD_BLOCKS) - 1))
@example(t=TESTS[0], bad_idx=0)
def test_an_output_of_the_wrong_shape_fails_only_the_tests_that_read_it(t, bad_idx):
    """A malformed output fails only the tests that read that output type and never raises."""
    right = answer(t)
    bad = BAD_HTML if t.output_type == "html" else BAD_BLOCKS
    value = bad[bad_idx % len(bad)]
    got = verdict_of({**right, t.output_type: value}, t)
    assert got.result == "fail" and got.why.startswith(f"malformed {t.output_type} output"), (
        t.id,
        value,
        got,
    )
    other = "blocks" if t.output_type == "html" else "html"
    other_bad = BAD_BLOCKS[bad_idx % 3] if other == "blocks" else BAD_HTML[bad_idx % 3]
    assert verdict_of({**right, other: other_bad}, t).result == "pass", (t.id, other, other_bad)

    html_tests = [x for x in TESTS if x.output_type == "html"][:5]
    layout_tests_list = [x for x in TESTS if x.output_type == "blocks"][:5]
    for h, b in zip(html_tests, layout_tests_list, strict=False):
        both = {**answer(h), **answer(b)}
        for tests in ([h, b], [b, h]):
            for bad_k, good_t in [("blocks", h), ("html", b)]:
                bad_test = b if bad_k == "blocks" else h
                v_bad = BAD_BLOCKS[0] if bad_k == "blocks" else BAD_HTML[0]
                res = {v.id: v for v in compare.score({**both, bad_k: v_bad}, tests)}
                assert res[good_t.id].result == "pass"
                assert res[bad_test.id].result == "fail"
                assert res[bad_test.id].why.startswith(f"malformed {bad_k} output")


@settings(deadline=None, max_examples=40)
@given(
    t=st.sampled_from(list(pool_shard(TESTS))),
    noise=st.text("<>/=\"'&;!-ptdrbhx\n 5$\\_[]", max_size=60),
)
@example(t=TESTS[0], noise="<<<p><b>")
def test_an_empty_output_fails_with_its_documented_reason_and_markup_noise_never_raises(t, noise):
    """An empty output fails non-negative tests with its documented reason, and markup noise never raises."""
    empty_passes = (
        t.test_type in NEGATIVE_TYPES
        or t.settings.get("absent") is True
        or getattr(t.params, "absent", False) is True
    )
    if t.output_type == "html":
        got = verdict_of({"html": ""}, t)
        assert got.result == ("pass" if empty_passes else "fail"), (t.id, got)
        if t.test_type == "table_cell":
            assert got.why == "no tables found", (t.id, got)
    else:
        got = verdict_of({"blocks": []}, t)
        if empty_passes:
            assert got.result == "pass", (t.id, got)
        else:
            assert (got.result, got.why) == ("fail", "no block covers 50% of its place"), (t.id, got)

    field = schema.BlankField(
        schema.Text("Date of birth:", 0),
        schema.Text("__/__/____", 0),
        (schema.Text("Name:", 0), schema.Text("Place of birth:", 0)),
    )
    rows = (
        "<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td>01/02/1990</td>"
        "<td></td></tr></table>"
    )
    flat = "<table><td>Date of birth:</td><td>Place of birth:</td><td>01/02/1990</td><td></td></table>"
    beside = "<table><td>Date of birth:</td><td>01/02/1990</td></table>"
    assert blank_fields.blank_after(field, views.html(rows)) == (True, "")
    header_rows = rows.replace(
        "<td>Date of birth:</td><td>Place of birth:</td>", "<th>Date of birth:</th><th>Place of birth:</th>"
    )
    assert not blank_fields.blank_after(field, views.html(header_rows))[0]
    assert blank_fields.blank_after(field, views.html(flat)) == (True, "")
    ok, why = blank_fields.blank_after(field, views.html(beside))
    assert not ok and "'Date of birth:'" in why
    for nt in NOISY[:5]:
        assert verdict_of({"html": noise}, nt).result in ("pass", "fail"), (nt.id, noise)


def merged(outputs: list[dict]) -> dict:
    html = "".join(o["html"] for o in outputs if "html" in o)
    blocks = [b for o in outputs for b in o.get("blocks", [])]
    return {"html": html, "blocks": blocks}


@settings(deadline=None)
@given(
    bad=st.sampled_from(
        [None, [], {}, {"pages": []}, {"pages": [{}, {}]}, {"pages": "x"}, {"pages": [3]}]
    )
)
@example(bad=None)
@example(bad={"pages": []})
def test_a_failed_page_fails_every_one_of_its_tests_and_costs_no_more(bad):
    """A failed page fails every one of its tests as `no <output> output` and adds only tests to totals."""
    unit = scorer.UnitTests()
    tests = [t for ts in SAMPLE.values() for t in ts]
    failed = unit.score_failure(tests)
    assert failed.result["passed"] == 0 and failed.result["tests"] == len(tests)
    assert [d["result"] for d in failed.details] == ["fail"] * len(tests)
    assert [d["why"] for d in failed.details] == [f"no {t.output_type} output" for t in tests]
    assert unit.prediction({"pages": [{"html": "<p>x</p>"}]}) == {"html": "<p>x</p>"}
    with pytest.raises(SystemFailed, match="a row is one page"):
        unit.prediction(bad)
    ok = [unit.score(merged([answer(t) for t in ts]), ts) for ts in SAMPLE.values()]
    rows = [{"row": {"document": f"a{i}", "suite": "s"}, **r.result} for i, r in enumerate(ok)]
    rows.append({"row": {"document": "b", "suite": "s"}, **failed.result})
    alone = unit.summarize(rows[:-1])
    both = unit.summarize(rows)
    for family, entry in alone["families"].items():
        with witness_check(locals()):
            assert both["families"][family]["tests"] == 2 * entry["tests"], family
        with witness_check(locals()):
            assert both["families"][family]["score"] == pytest.approx(entry["score"] / 2), family


def make_line(page, document, kind, ok, n):
    return {
        "page_id": page,
        "document": document,
        "suite": "s",
        "test_id": f"{page}-{n}",
        "test_type": kind,
        "output_type": READS[kind],
        "derivation": "d",
        "tags": [],
        "args": {},
        "settings": {},
        "result": "pass" if ok else "fail",
        "why": "",
    }


def lines_of(plan: dict[str, list[tuple[str, bool]]]) -> list[dict]:
    return [
        make_line(page, page[0], kind, ok, n)
        for page, items in plan.items()
        for n, (kind, ok) in enumerate(items)
    ]


TYPES = st.sampled_from(
    ["present", "order", "repeat", "page_near_empty", "table_cell", "layout_kind", "format"]
)
PLAN = st.dictionaries(
    st.sampled_from(["a1", "a2", "b1", "c1", "c2"]),
    st.lists(st.tuples(TYPES, st.booleans()), min_size=1, max_size=8),
    min_size=1,
    max_size=5,
)


def expected(plan):
    count: dict[str, list[int]] = {}
    for items in plan.values():
        for kind, ok in items:
            c = count.setdefault(FAMILY[kind], [0, 0])
            c[0] += ok
            c[1] += 1
    heads = [p / n for f, (p, n) in count.items() if f in ("text", "tables", "layout")]
    every = [p / n for p, n in count.values()]
    return count, statistics.fmean(heads or every)


@given(PLAN)
def test_a_family_score_is_its_share_of_passed_tests_and_the_headline_their_mean(plan):
    """Each family's score is passed/tests, and the headline is the mean of text, tables, and layout."""
    got = scorer.summarize(lines_of(plan))
    count, headline = expected(plan)
    assert set(got["families"]) == set(count)
    for family, (passed, n) in count.items():
        with witness_check(locals()):
            assert got["families"][family]["score"] == passed / n, family
        with witness_check(locals()):
            assert got["families"][family]["tests"] == n, family
    assert got["score"] == pytest.approx(headline)


@given(PLAN, st.randoms(use_true_random=False))
def test_a_summary_does_not_depend_on_the_order_or_the_page_split_of_its_tests(plan, rnd):
    """Summaries are invariant to test-line order, page splits within a document, and test doubling."""
    base = scorer.summarize(lines_of(plan))

    def scores(s):
        return s["score"], {f: (e["score"], e["tests"]) for f, e in s["families"].items()}

    shuffled = lines_of(plan)
    rnd.shuffle(shuffled)
    assert scores(scorer.summarize(shuffled))[0] == pytest.approx(scores(base)[0])
    assert scores(scorer.summarize(shuffled))[1] == scores(base)[1]
    moved = {p: list(items) for p, items in plan.items()}
    if "a1" in moved and "a2" in moved and len(moved["a1"]) > 1:
        moved["a2"].append(moved["a1"].pop())
        assert scores(scorer.summarize(lines_of(moved)))[0] == pytest.approx(scores(base)[0])
        assert scores(scorer.summarize(lines_of(moved)))[1] == scores(base)[1]
    doubled = {**plan, **{f"{p}x": items for p, items in plan.items()}}
    got = scorer.summarize(lines_of(doubled))
    assert got["score"] == pytest.approx(base["score"])
    assert {f: e["score"] for f, e in got["families"].items()} == pytest.approx(
        {f: e["score"] for f, e in base["families"].items()}
    )


@settings(deadline=None)
@given(name=st.sampled_from(["both", "html", "blocks", "none"]))
@example(name="both")
@example(name="html")
@example(name="blocks")
@example(name="none")
def test_the_page_scores_and_the_test_lines_summarize_to_the_same_headline(name):
    """Page-level `UnitTests.score` and line-level `scorer.lines` summarize to the same headline."""
    unit = scorer.UnitTests()
    pages = {
        k: ts for k, ts in SAMPLE.items() if not any(t.blank or t.test_type == "page_near_empty" for t in ts)
    }
    right = {t.id: answer(t) for ts in pages.values() for t in ts}
    keep_map = {"both": OUTPUTS, "html": ("html",), "blocks": ("blocks",), "none": ()}
    results = {}
    for kname in ("both", name):
        keep = keep_map[kname]
        rows, test_lines = [], []
        for page_id, tests in pages.items():
            pred = merged([right[t.id] for t in tests])
            pred = {k: v for k, v in pred.items() if k in keep}
            page = types.SimpleNamespace(page_id=page_id, suite="s", document=page_id)
            rows.append({"row": {"document": page_id, "suite": "s"}, **unit.score(pred, tests).result})
            test_lines += scorer.lines(compare.score(pred, tests), tests, page)
        by_pages, by_lines = unit.summarize(rows), scorer.summarize(test_lines)
        assert by_pages["score"] == pytest.approx(by_lines["score"]), kname
        assert {f: (e["score"], e["tests"]) for f, e in by_pages["families"].items()} == {
            f: (e["score"], e["tests"]) for f, e in by_lines["families"].items()
        }, kname
        results[kname] = by_pages

    present = results["both"]["families"]
    if name == "html" and "layout" in present:
        assert results["html"]["families"].get("layout", {"score": 0.0})["score"] == 0.0
    if name == "none" and "layout" in present:
        assert results["none"]["families"]["layout"]["score"] == 0.0
    for family in ("text", "tables"):
        if family in present:
            if name == "blocks":
                assert results["blocks"]["families"][family]["score"] == 0.0
            if name == "none":
                assert results["none"]["families"][family]["score"] == 0.0
            if name == "html":
                assert (
                    results["html"]["families"][family]["score"]
                    == results["both"]["families"][family]["score"]
                )
    if name == "blocks" and "layout" in present:
        assert (
            results["both"]["families"]["layout"]["score"]
            == results["blocks"]["families"]["layout"]["score"]
        )


# ------------------------------------------------------------------------------------ reader visibility

RESERVED = re.compile("[\\ufdd0-\\ufdd2\\u2029\\n]")
R_STRINGS = sorted({x for t in TESTS for x in text_strings(t.params) if x.strip() and not RESERVED.search(x)})
R_LONG = [x for x in R_STRINGS if ops.absent_floor_ok(x)]
R_SPLITTABLE = [x for x in R_STRINGS if len(x.split()) >= 2]
HIDERS = [
    '<span style="display:none">{}</span>',
    '<span style="visibility:hidden">{}</span>',
    "<span hidden>{}</span>",
    "<template>{}</template>",
    "<noscript>{}</noscript>",
    '<input type="hidden" value="{}">',
    '<div style="display: none"><p>{}</p></div>',
]


def _r_raw_test(kind: str, x: str) -> dict:
    base = {"id": "a", "derivation": "authored", "tags": [], "output_type": "html"}
    if kind == "present":
        return base | {
            "test_type": "present",
            "args": {"content": {"text": x, "max_diffs": 0}},
            "settings": {},
        }
    return base | {
        "test_type": "absent",
        "args": {"content": {"text": x, "max_diffs": 0}},
        "settings": {},
    }


def _r_passes(kind: str, x: str, html: str) -> bool:
    r = score({"html": html, "blocks": []}, gold.parse("p", {"tests": [_r_raw_test(kind, x)]}))[0]
    return r.result == "pass"


def _r_loadable(kind: str, x: str) -> bool:
    try:
        gold.parse("p", {"tests": [_r_raw_test(kind, x)]})
    except ValueError:
        return False
    return True


def _tokens(html: str) -> list[tuple[str, str]]:
    return [(t.cls, t.text) for t in reader.read(html).tokens]


@given(st.sampled_from(R_LONG), st.sampled_from(HIDERS))
def test_text_the_page_hides_is_not_read(x, hider):
    """Text inside hidden markup is not read by `present` and passes `absent`."""
    assume(_r_loadable("absent", x))
    hidden = f"<p>Other text on the page.</p>{hider.format(escaped(x))}"
    shown = f"<p>Other text on the page.</p><p>{escaped(x)}</p>"
    assert not _r_passes("present", x, hidden), hidden
    assert _r_passes("absent", x, hidden), hidden
    assert _r_passes("present", x, shown) and not _r_passes("absent", x, shown), shown




@given(st.sampled_from(R_SPLITTABLE), st.data())
def test_a_window_stops_at_a_cell_and_not_at_a_paragraph(x, data):
    """A window crosses a cell boundary when split across cells, and does not across paragraphs."""
    words = x.split()
    k = data.draw(st.integers(1, len(words) - 1))
    a, b = " ".join(words[:k]), " ".join(words[k:])
    cells = reader.read(f"<table><tr><td>{escaped(a)}</td><td>{escaped(b)}</td></tr></table>")
    paras = reader.read(f"<p>{escaped(a)}</p><p>{escaped(b)}</p>")
    for d, crosses in ((cells, True), (paras, False)):
        content = [i for i, t in enumerate(d.tokens) if t.cls in reader.CONTENT]
        assume(len(content) >= 2)
        with witness_check(locals()):
            assert d.crosses_cell(content[0], content[-1]) is crosses, (a, b)


@given(st.sampled_from(R_STRINGS), st.integers(0, 3))
def test_two_writings_of_one_page_read_as_the_same_tokens(x, how):
    """Entities, wrapper tags, attributes, and outer white space yield the same tokens."""
    assume(not RESERVED.search(x))
    e = escaped(x)
    ent = "".join(f"&#{ord(c)};" if c.isalnum() or c in ".,;:-" else escaped(c) for c in x)
    page = [
        f"<p>{e}</p>",
        f"<p>{ent}</p>",
        f"<div class='a' id='b'><span style='color:red'>{e}</span></div>",
        f"\n <p>\n{e}\n</p> \n",
    ][how]
    assert _tokens(page) == _tokens(f"<p>{e}</p>"), page


def _nfkc(s: str) -> str:
    import unicodedata2 as unicodedata

    return unicodedata.normalize("NFKC", s)


_INVISIBLE = "\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"


def _written(s: str) -> str:
    import unicodedata2 as unicodedata

    return "".join(c for c in s if (c in "\t\n\r" or unicodedata.category(c) != "Cc") and c not in _INVISIBLE)




@given(st.sampled_from(R_STRINGS), st.data())
def test_case_and_a_footnote_mark_change_no_token_boundary(x, data):
    """Swapping a Word's case or appending `<sup>1</sup>` leaves other token boundaries unchanged."""
    assume(not RESERVED.search(x))

    def read(text: str) -> list[reader.Token]:
        return list(reader.read(f"<p>{escaped(text)}</p>").tokens)

    base = read(x)
    assume(
        not any(
            a.cls == b.cls == "Word"
            and m.cls == "Sym"
            and m.text == "-"
            and a.end == m.start
            and m.end == b.start
            for a, m, b in zip(base, base[1:], base[2:], strict=False)
        )
    )
    ws = [
        i
        for i, t in enumerate(base)
        if t.cls == "Word"
        and t.text.isalpha()
        and t.text.swapcase() != t.text
        and not (i and base[i - 1].cls == "Qty" and base[i - 1].end == t.start)
        and not (i > 1 and base[i - 1].cls == "Space" and base[i - 2].cls == "Qty")
    ]
    assume(ws)
    i = data.draw(st.sampled_from(ws))
    w = base[i]
    at = x.find(w.text)
    assume(at >= 0 and w.start == at)
    chain_str = re.search(r"[\w'\u2019-]*", x[at:]).group(0)
    start_str = re.search(r"[\w'\u2019-]*$", x[:at]).group(0)
    assume(not ("-" in start_str + chain_str and re.search(r"\d", start_str + chain_str)))
    assume(not re.match(r"[.·]\d", x[at + len(w.text) :]))
    cased = read(x[:at] + w.text.swapcase() + x[at + len(w.text) :])
    assume(len(cased) == len(base))
    assert [t.cls for t in cased] == [t.cls for t in base]
    assert [t.text for j, t in enumerate(cased) if j != i] == [t.text for j, t in enumerate(base) if j != i]
    marked = [
        t
        for t in reader.read(f"<p>{escaped(x[: w.end])}<sup>1</sup>{escaped(x[w.end :])}</p>").tokens
        if t.cls != "Mark"
    ]
    assert [(t.cls, t.text) for t in marked] == [(t.cls, t.text) for t in base if t.cls != "Mark"], (
        x,
        w.text,
    )


def test_a_hidden_string_is_hidden_whatever_the_visible_text_is_near():
    """Hidden content is never read; visible near-copies still fail `absent`."""
    x = "The Age"
    hidden = f'<span style="display:none">{x}</span>'
    assert not _r_passes("present", x, f"<p>Unrelated words about nothing.</p>{hidden}")
    assert _r_passes("absent", x, f"<p>Unrelated words about nothing.</p>{hidden}")
    assert not _r_passes("absent", x, f"<p>Other text on the page.</p>{hidden}")


def test_a_list_or_form_block_is_text_for_a_text_test_and_nothing_else_is():
    """`layout_kind` of kind `text` accepts `text`, `list`, and `form` blocks; every other kind
    accepts only its own label."""
    place = (0.2, 0.2, 0.6, 0.25)
    for label in views.LABELS:
        for kind in views.LABELS:
            test = layout_format.LayoutKind(schema.Text("x", 0, (place,)), kind)
            ok, _ = layout_format.layout_kind(test, [views.Block(label, place, "")])
            with witness_check(locals()):
                assert ok == (label == kind or (kind == "text" and label in ("list", "form"))), (label, kind)
            big = views.Block("figure" if label != "figure" else "table", (0, 0, 1, 1), "")
            with witness_check(locals()):
                assert layout_format.layout_kind(test, [big, views.Block(label, place, "")])[0] == ok, (
                    label,
                    kind,
                )


_TAG_NAME = re.compile(r"(</?)([a-zA-Z][a-zA-Z0-9]*)")








@given(
    st.sampled_from(
        [
            "val R<sup>2</sup> ok",
            "x<sub>1</sub> and y<sub>2</sub>",
            "the <b>bold</b> word",
            "one<br>two",
            "a <s>struck</s> run",
            'see <a href="u">the link</a> now',
            "Smith<sup>1</sup> and Jones",
            "H<sub>2</sub>O is water",
        ]
    )
)
def test_the_case_of_a_tag_name_never_changes_a_verdict(page):
    """HTML tag names are case-insensitive across all text-reading types."""
    plain = re.sub(r"<[^>]*>", "", page).replace("\n", " ")
    glyphs = re.sub(
        r"<sup>(\d)</sup>", lambda m: "\u00b2\u00b3\u00b9"[int(m[1]) % 3] if m[1] in "123" else m[1], page
    )
    glyphs = re.sub(r"<sub>(\d)</sub>", lambda m: chr(0x2080 + int(m[1])), glyphs)
    for g in (plain, re.sub(r"<[^>]*>", "", glyphs)):
        base = _ru_verdicts(g, page)
        for case in (str.upper, lambda n: n[0].upper() + n[1:].lower()):
            other = _ru_verdicts(
                g, page, lambda pg, case=case: _TAG_NAME.sub(lambda m: m[1] + case(m[2]), pg)
            )
            with witness_check(locals()):
                assert other == base, (g, page, case("x"))


# ------------------------------------------------------------------------------------ degenerate caps

def _present_t(name: str, text: str = "hello"):
    spec = {
        "id": name,
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return gold.parse("p", {"tests": [spec]})[0]


def _absent_t(name: str, text: str = "zzzq wxyv quux plugh frobnicate"):
    spec = {
        "id": name,
        "test_type": "absent",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return gold.parse("p", {"tests": [spec]})[0]


def sized(cap: str, n: int) -> str:
    from omni_parse_bench.reading import caps

    if cap == "text":
        return "<p>hello " + "a" * (caps.MAX_TEXT - 6 + n) + "</p>"
    if cap == "depth":
        return "<p>hello</p>" + "<div>" * (caps.MAX_DEPTH + n) + "</div>" * (caps.MAX_DEPTH + n)
    if cap == "groups":
        return (
            "<p>hello</p><p>$"
            + "^{x" * (caps.MAX_GROUPS + n)
            + "1"
            + "}" * (caps.MAX_GROUPS + n)
            + "$</p>"
        )
    if cap == "unclosed":
        return "<p>hello</p>" + "<b>x</i>" * (caps.MAX_UNCLOSED + n)
    if cap == "elements":
        return "<p>hello</p>" + "<b></b>" * (caps.MAX_ELEMENTS - 1 + n)
    return "<p>hello</p><!--" + "x" * (caps.MAX_RAW - 19 + n) + "-->"


CAPS = st.sampled_from(["text", "depth", "groups", "unclosed", "elements", "raw"])


@given(CAPS, st.integers(-3, -1))
def test_an_output_just_under_every_cap_is_read_as_any_other(cap, under):
    """An output just under any guard cap is graded normally."""
    page = sized(cap, under)
    assert compare.score({"html": page}, [_present_t("a")])[0].result == "pass", cap
    assert compare.score({"html": page}, [_absent_t("b")])[0].result == "pass", cap
    if cap == "unclosed":

        def read(n):
            small = "<p>hello</p>" + "<b>x</i>" * n

            def run():
                assert compare.score({"html": small}, [_present_t("a")])[0].result == "pass"
                assert compare.score({"html": small}, [_absent_t("b")])[0].result == "pass"

            return run

        assert_linear_work(read, sizes=(200, 400, 800), per_unit=20000)


@given(CAPS, st.integers(1, 3))
def test_an_output_over_a_cap_fails_every_test_with_the_cap_named(cap, over):
    """An output over any cap fails every test with `degenerate output: <cap>`."""
    page = sized(cap, over)
    for t in (_present_t("a"), _absent_t("b")):
        [v] = compare.score({"html": page}, [t])
        with witness_check(locals()):
            assert v.result == "fail" and v.why.startswith("degenerate output: "), (cap, v)


@given(CAPS, st.integers(1, 3), st.sampled_from(["before", "after"]))
def test_padding_a_degenerate_output_never_passes_a_test(cap, over, where):
    """Padding a degenerate output with the right text never makes a test pass."""
    page = sized(cap, over)
    page = f"<p>hello</p>{page}" if where == "before" else f"{page}<p>hello</p>"
    assert compare.score({"html": page}, [_present_t("a")])[0].result == "fail", (cap, where)
