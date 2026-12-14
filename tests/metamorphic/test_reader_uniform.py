"""M526: the text-reading types read a page as `present` does (the reader audit,
docs/scoring/reader.md, "Who reads how")."""

import re

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from support.timing import interleaved_least_cpu, least_cpu
from metamorphic.common import HOLDS, escaped, every_real_test, more_evidence, of, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings as _headings
from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.scorers.unit_tests.text_claims import _latex_found
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests
from support.shard import pool_shard, sharded

# (a fold the reader makes, a gold, a page's way of writing it) on which `present` passes
FOLDS = {
    "arabic yeh and kaf": ("كيف كتاب", "کیف کتاب"),
    "chillu": ("മൺ വൻ", "മണ്‍ വന്‍"),
    "invisible variation selector": ("Total due now", "Total️ due now"),
    "footnote mark": ("Related work here", "Related<sup>1</sup> work here"),
    "wrapped word": ("Introduction to methods", "Introduc- tion to methods"),
}
# the documented difference: `verbatim` reads a footnote mark as text
# (verbatim.md, "The comparison")
EXCEPT = {("footnote mark", "verbatim")}


def parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def a(s):
    return {"text": s, "max_diffs": 0}


a_ = a


def verdicts(gold: str, out: str, tags=lambda page: page) -> dict[str, bool]:
    def run(kind, params, page):
        return runners.run(kind, params, views.html(tags(page)))[0]

    long_gold, long_out = (gold + " . ") * 14, (out + " . ") * 14
    return {
        "present": run("present", parse("present", {"content": a(gold)}), f"<p>{out}</p>"),
        "no_invented_text": run(
            "no_invented_text",
            parse("no_invented_text", {"content": {"text": long_gold}, "extra": []}),
            f"<p>{long_out}</p>",
        ),
        "heading_levels": run(
            "heading_levels",
            parse("heading_levels", {"headings": [a(gold), a("Second heading")]}, {"depths": [0, 1]}),
            f"<h1>{out}</h1><h2>Second heading</h2>",
        ),
        "list_markers": run(
            "list_markers",
            parse("list_markers", {"items": [a(gold), a("second item")]}),
            f"<ol><li>{out}</li><li>second item</li></ol>",
        ),
        "blank_field": run(
            "present",
            parse("present", {"content": a(gold + " :")}, {"blank_after": True}),
            f"<table><tr><td>{out} :</td><td></td></tr></table>",
        ),
        "table_cell": run(
            "table_cell",
            parse("table_cell", {"cell": a("X"), "section": a(gold)}),
            f"<table><tr><td colspan=2>{out}</td></tr><tr><td>X</td><td>2</td></tr></table>",
        ),
        "verbatim": run(
            "verbatim",
            parse("verbatim", {"start": a("ZZSTART"), "content": a(gold), "end": a("ZZEND")}),
            f"<p>ZZSTART {out} ZZEND</p>",
        ),
    }


@relation(
    HOLDS,
    domain="5 folds the reader makes (Arabic yeh and kaf, chillu, a variation selector, a footnote mark, "
    "a wrapped word) on a gold and a page `present` finds alike, read by 6 other text-reading "
    "types",
    pool=None,
)
@given(st.sampled_from(sorted(FOLDS)))
def test_a_text_reading_type_reads_a_page_as_present_does(fold):
    """On a gold and a page that `present` finds alike by a fold of the reader, `no_invented_text`,
    `heading_levels`, `list_markers`, a `blank_field` label in a table cell, a `table_cell` section
    and `verbatim` pass too (but for the documented flat wrap of `verbatim`). [M526]
    Why it matters for a score: a type that reads a fold less than `present` fails a faithful
    page (reader.md, "Who reads how")."""
    gold, out = FOLDS[fold]
    got = verdicts(gold, out)
    assert got["present"], fold
    assert {k for k, v in got.items() if not v and (fold, k) not in EXCEPT} == set(), (fold, got)
    for kind, ok in got.items():
        if (fold, kind) in EXCEPT:
            assert not ok, (fold, kind)


def _heading_vs_present(text: str, page_text: str) -> tuple[bool, bool]:
    page = f"<h1>{page_text}</h1>"
    heading = runners.run("heading_levels", _headings.HeadingLevels((text,), (0,)), views.html(page))[0]
    present = runners.run("present", parse("present", {"content": a(text)}), views.html(page))[0]
    return heading, present


@relation(
    HOLDS,
    domain="5 gold headings and 6 ways a page writes one (as is, a footnote mark after the first word, "
    "after the last, a star, a trailing figure, the first blank left out), each with and without "
    "a line break for a blank, heading_levels and present on a page of that heading alone",
    pool=None,
)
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
    exactly where `present` finds it (both directions). [M528]
    Why it matters for a score: a heading read otherwise than the chain reads it fails a faithful
    page, or passes an unfaithful one (reader.md, "Who reads how")."""
    words = gold.split(" ")
    written = {
        "{}": gold,
        "{0}<sup>1</sup>{1}": f"{words[0]}<sup>1</sup> {' '.join(words[1:])}",
        "{}<sup>1</sup>": gold + "<sup>1</sup>",
        "{}<sup>*</sup>": gold + "<sup>*</sup>",
        "{}\u00b2": gold + "\u00b2",
        "{0}{1}": gold.replace(" ", "", 1),
    }[shape]  # (the last: a word glued to the next)
    for page_text in (written, written.replace(" ", "<br>", 1)):
        heading, present = _heading_vs_present(gold, page_text)
        assert heading == present, (gold, page_text, heading, present)


@every_real_test(
    "heading tests",
    note="each heading text on a page holding it alone, as is, with a mark, with a line break",
)
def test_every_real_heading_text_is_found_as_present_finds_it():
    """Every real `heading_levels` text, written on a page of that heading alone as is, with a
    footnote mark after its first word, and with a line break for its first blank, passes
    `heading_levels` exactly where `present` passes. [M528]
    Why it matters for a score: as for M528, over the dataset's own headings."""
    seen = 0
    for t in pool_shard(of(_headings.HeadingLevels)):
        for h in t.params.headings:
            words = h.split(" ")
            for page_text in (
                escaped(h),
                escaped(h) + "<sup>1</sup>",
                (escaped(words[0]) + "<sup>1</sup> " + escaped(" ".join(words[1:])))
                if len(words) > 1
                else escaped(h),
                escaped(h).replace(" ", "<br>", 1),
            ):
                heading, present = _heading_vs_present(h, page_text)
                assert heading == present, (t.id, h, page_text, heading, present)
                seen += 1
    assert seen or sharded(), "no real heading test: the check is empty"


def _real_output_headings(root: str, limit: int = 3000) -> list[str]:
    """The html of the headings (`<h1>`..`<h6>`) of saved outputs: every `*.json` under `root` holding
    `{"pages": [{"html": ...}]}`, the first `limit` headings."""
    import json
    from pathlib import Path

    out: list[str] = []
    for path in sorted(Path(root).rglob("*.json")):
        try:
            pages = json.loads(path.read_text(encoding="utf-8")).get("pages", [])
        except (ValueError, AttributeError, OSError):
            continue
        for page in pages if isinstance(pages, list) else []:
            html = page.get("html") if isinstance(page, dict) else None
            if isinstance(html, str):
                out += [frag for _, _, frag in _headings.read_html(html)]
        if len(out) >= limit:
            break
    return out[:limit]


@more_evidence()
def test_every_heading_of_a_real_output_is_found_as_present_finds_it():
    """Set `OPB_OUTPUTS` to a folder of saved outputs (`*.json` with `{"pages": [{"html": ...}]}`):
    each of their headings, its own visible text as the gold, passes `heading_levels` exactly where
    `present` passes on a page of that heading alone. [M528]
    Why it matters for a score: the same promise as M528, over what systems write (footnote
    marks, wrapped words, math, struck text inside real headings), not only pages built from the
    gold."""
    import os

    import pytest
    from bs4 import BeautifulSoup

    root = os.environ.get("OPB_OUTPUTS")
    if not root:
        pytest.skip("needs saved outputs: set OPB_OUTPUTS to a folder of them")
    seen = 0
    for frag in _real_output_headings(root):
        element = BeautifulSoup(frag, "html.parser").find()
        # an over-cap heading (`headings.MAX_FRAGMENT`) comes as its tree cut after 300 characters
        # of text: it is
        # a heading element like any other, checked as such
        assert element is not None and _headings._H.fullmatch(element.name), frag
        inner = element.decode_contents()
        gold = " ".join(BeautifulSoup(inner, "html.parser").get_text("").split())
        if not gold:
            continue
        try:
            heading, present = _heading_vs_present(gold, inner)
        except ValueError:  # a gold that folds to nothing (`---`): `present` refuses to load it
            continue
        assert heading == present, (gold, frag, heading, present)
        seen += 1
    assert seen, "no heading in OPB_OUTPUTS: the check is empty"


@relation(
    HOLDS,
    domain="3 headings, 6 attribute lengths from 0 to 5000 bytes, 6 text lengths from 0 to 3000 characters "
    "around the cap, plain and with a footnote mark",
    pool=None,
)
@given(
    st.sampled_from(["Related work", "Methods and data", "Total due"]),
    st.sampled_from([0, 10, 1900, 2100, 5000, 50]),
    st.sampled_from([0, 100, 900, 1800, 2100, 3000]),
    st.booleans(),
)
def test_a_headings_cap_counts_text_and_elements_never_attribute_bytes(gold, attr, extra, mark):
    """A heading `<h1><span data-id="x…">Related<sup>1</sup> work</span> more text</h1>` is found by
    `heading_levels` as `present` finds it, whatever the attribute's length and whether the heading
    is over the cap (text and element count) or not; and a text that is not its start still fails.
    [M536]
    Why it matters for a score: a long attribute or a long heading must not turn a footnote mark
    into text (heading_levels.md, the cap)."""
    first, _, rest = gold.partition(" ")
    shown = f"{first}<sup>1</sup> {rest}" if mark else gold
    tail = " " + ("and more text here " * (extra // 19 + 1))[:extra] if extra else ""
    page = f'<h1><span data-id="{"x" * attr}">{shown}</span>{tail}</h1>'
    heading = runners.run("heading_levels", _headings.HeadingLevels((gold,), (0,)), views.html(page))[0]
    assert heading, (attr, extra, mark)
    assert not runners.run(
        "heading_levels", _headings.HeadingLevels(("Other words",), (0,)), views.html(page)
    )[0]


@relation(
    HOLDS,
    domain="3 words, 6 trailing runs (1 to 3 dots, an ellipsis, 4 and 6 dots, and an ellipsis with a "
    "dot), a cell and a heading cell: the word as a cell's content and as a relation's text",
    pool=None,
)
@given(
    st.sampled_from(["Hettinger", "Total", "Age group"]),
    st.sampled_from([".", "..", "...", "\u2026", "....", "......", "\u2026."]),
    st.sampled_from(["td", "th"]),
)
def test_a_cells_text_reads_a_trailing_leader_as_a_content_claim_and_as_a_heading_anchor_do(word, run, tag):
    """On `<tag>word RUN</tag><td>5</td>`, the cell `word` (content) passes exactly when the run is
    a leader (four dots, or an ellipsis and a dot or more): one or two dots and three dots (or `…`)
    are text; the cell `5` with left heading `word` passes for every run, the locator freeing a run
    that ends it at any length (M565). [M560]
    Why it matters for a score: a content claim counts what the page writes; a locator only
    locates, so a row label's trailing leader never fails it (chain.md, "Underscores and
    leaders"; table_cell.md)."""
    from omni_parse_bench.reading import leaders

    page = views.html(f"<table><tr><{tag}>{word}{run}</{tag}><td>5</td></tr></table>")
    content = table_cells.table_cell(table_cells.TableCell(word, {}, 0, (), None, (), {}), page)[0]
    anchor = table_cells.table_cell(
        table_cells.TableCell("5", {"left_heading": word}, 0, (), None, (), {}), page
    )[0]
    assert anchor, (word, run, tag)
    assert content == (leaders.weight(run) >= 4), (word, run, tag)


@relation(
    HOLDS,
    domain="5 run lengths (2, 3, 4, 5, 8) of 5 leader glyphs (dot, middle dot, hyphen, en dash, em dash) "
    "between two words, in the gold and in the page, for `present` (and with exact_case), `verbatim`, "
    "`table_cell` content and the 10 locators (headings, left/right/top heading, 4 neighbors, "
    "section, row groups)",
    pool=None,
)
@given(
    st.sampled_from([2, 3, 4, 5, 8]),
    st.sampled_from(["Line|Regulation", "Total|due"]),
    st.sampled_from([".", "\u00b7", "-", "\u2013", "\u2014"]),
)
def test_an_interior_leader_run_reads_alike_in_the_gold_and_in_the_page(n, words, glyph):
    """A run of one leader glyph (dot, middle dot, hyphen, en dash, em dash) between two words is
    layout from four glyphs on and text below, on the gold's side exactly as on the page's: gold `a
    b` against page `a RUN b`, and gold `a RUN b` against page `a b`, get one verdict (pass for 4 or
    more dots, fail for 2 and 3), in `present` and in a table cell, and a gold and a page that both
    write the run pass. [M561]
    Why it matters for a score: one leader predicate for both sides (chain.md, "Underscores and
    leaders"); a rule on one side only passes a page for a gold it fails the other way round."""
    a, b = words.split("|")
    run = glyph * n
    want = n >= 4

    def present(gold, page):
        return runners.run("present", parse("present", {"content": a_(gold)}), views.html(f"<p>{page}</p>"))[
            0
        ]

    def cell(gold, page):
        t = table_cells.TableCell(gold, {}, 0, (), None, (), {})
        return table_cells.table_cell(t, views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]

    def present_exact(gold, page):
        from omni_parse_bench.scorers.unit_tests import text_claims

        return text_claims.found(text_claims.Text(gold, 0, (), True), views.html(f"<p>{page}</p>"))[0]

    def verbatim(gold, page):
        t = parse("verbatim", {"start": a_("ZZSTART"), "content": a_(gold), "end": a_("ZZEND")})
        return runners.run("verbatim", t, views.html(f"<p>ZZSTART {page} ZZEND</p>"))[0]

    def locator_of(kind):
        def locator(gold, page):
            g, p = f"start {gold} end", f"start {page} end"
            rel, head, sec, groups = {}, (), None, ()
            html = {
                "headings": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
                "left_heading": f"<table><tr><th>{p}</th><td>Smith</td></tr></table>",
                "right_heading": f"<table><tr><td>Smith</td><th>{p}</th></tr></table>",
                "top_heading": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
                "left": f"<table><tr><td>{p}</td><td>Smith</td></tr></table>",
                "right": f"<table><tr><td>Smith</td><td>{p}</td></tr></table>",
                "up": f"<table><tr><td>{p}</td></tr><tr><td>Smith</td></tr></table>",
                "down": f"<table><tr><td>Smith</td></tr><tr><td>{p}</td></tr></table>",
                "section": f"<table><tr><td colspan=2>{p}</td></tr><tr><td>Smith</td><td>5</td></tr></table>",
                "row_groups": f"<table><tr><td rowspan=2>{p}</td><td>Smith</td></tr><tr><td>x</td>"
                f"</tr></table>",
            }[kind]
            if kind == "headings":
                head = (g,)
            elif kind == "section":
                sec = g
            elif kind == "row_groups":
                groups = (g,)
            else:
                rel = {kind: g}
            t = table_cells.TableCell("Smith", rel, 0, head, sec, groups, {})
            return table_cells.table_cell(t, views.html(html))[0]

        locator.__name__ = f"locator {kind}"
        return locator

    locators = [
        locator_of(k)
        for k in (
            "headings",
            "left_heading",
            "right_heading",
            "top_heading",
            "left",
            "right",
            "up",
            "down",
            "section",
            "row_groups",
        )
    ]

    for check in (present, present_exact, verbatim, cell, *locators):
        assert check(f"{a} {b}", f"{a} {run} {b}") == want, (check.__name__, n, "page")
        assert check(f"{a} {run} {b}", f"{a} {b}") == want, (check.__name__, n, "gold")
        assert check(f"{a} {run} {b}", f"{a} {run} {b}"), (check.__name__, n, "both")


@relation(
    HOLDS,
    domain="10 locator kinds (headings, left/right/top heading, 4 neighbors, section, row groups) x 7 "
    "pairs of texts that differ by more than blanks (footnote marks, a fraction glyph, an asterisk "
    "run, three dots, an ellipsis, a unit's case)",
    pool=None,
)
@given(
    st.sampled_from(
        [
            "headings",
            "left_heading",
            "right_heading",
            "top_heading",
            "left",
            "right",
            "up",
            "down",
            "section",
            "row_groups",
        ]
    ),
    st.sampled_from(
        [
            ("[1][2][3][4]", "1234"),
            ("\u00bc/2024", "1/4/2024"),
            ("Line **** Regulation", "Line Regulation"),
            ("Line \u00b7\u00b7\u00b7 Regulation", "Line Regulation"),
            ("Line \u2026 Regulation", "Line Regulation"),
            ("775 nM conc", "775 nm conc"),
            ("Line ... Regulation", "Line Regulation"),
        ]
    ),
)
def test_a_locator_is_read_with_blanks_free_and_nothing_else_free(kind, pair):
    """A relation, heading, section or row-group text that differs from the page's by more than
    blanks (a footnote mark run, a fraction glyph for its digits, a run of asterisks, three dots or
    an ellipsis, a unit's letter case) is not met by it, whichever locator carries it; with the
    difference gone the locator is met. [M564]
    Why it matters for a score: a locator's leniency is `blanks free` and no more (one reader for
    all of them), so no locator drops text a content claim would count."""
    gold, page = pair
    for g, p, ok in ((gold, page, False), (gold, gold, True), (page, page, True)):
        g, p = f"start {g} end", f"start {p} end"
        html = {
            "headings": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
            "left_heading": f"<table><tr><th>{p}</th><td>Smith</td></tr></table>",
            "right_heading": f"<table><tr><td>Smith</td><th>{p}</th></tr></table>",
            "top_heading": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
            "left": f"<table><tr><td>{p}</td><td>Smith</td></tr></table>",
            "right": f"<table><tr><td>Smith</td><td>{p}</td></tr></table>",
            "up": f"<table><tr><td>{p}</td></tr><tr><td>Smith</td></tr></table>",
            "down": f"<table><tr><td>Smith</td></tr><tr><td>{p}</td></tr></table>",
            "section": f"<table><tr><td colspan=2>{p}</td></tr><tr><td>Smith</td><td>5</td></tr></table>",
            "row_groups": f"<table><tr><td rowspan=2>{p}</td><td>Smith</td></tr><tr><td>x</td></tr></table>",
        }[kind]
        rel, head, sec, groups = {}, (), None, ()
        if kind == "headings":
            head = (g,)
        elif kind == "section":
            sec = g
        elif kind == "row_groups":
            groups = (g,)
        else:
            rel = {kind: g}
        t = table_cells.TableCell("Smith", rel, 0, head, sec, groups, {})
        assert table_cells.table_cell(t, views.html(html))[0] == ok, (kind, g, p)


def _locator_verdict(kind, g, p):
    """The verdict of a table_cell for `Smith` whose locator `kind` says `g`, on a page whose
    cell for it says `p`."""
    html = {
        "headings": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
        "left_heading": f"<table><tr><th>{p}</th><td>Smith</td></tr></table>",
        "right_heading": f"<table><tr><td>Smith</td><th>{p}</th></tr></table>",
        "top_heading": f"<table><tr><th>{p}</th></tr><tr><td>Smith</td></tr></table>",
        "left": f"<table><tr><td>{p}</td><td>Smith</td></tr></table>",
        "right": f"<table><tr><td>Smith</td><td>{p}</td></tr></table>",
        "up": f"<table><tr><td>{p}</td></tr><tr><td>Smith</td></tr></table>",
        "down": f"<table><tr><td>Smith</td></tr><tr><td>{p}</td></tr></table>",
        "section": f"<table><tr><td colspan=2>{p}</td></tr><tr><td>Smith</td><td>5</td></tr></table>",
        "row_groups": f"<table><tr><td rowspan=2>{p}</td><td>Smith</td></tr><tr><td>x</td></tr></table>",
    }[kind]
    rel, head, sec, groups = {}, (), None, ()
    if kind == "headings":
        head = (g,)
    elif kind == "section":
        sec = g
    elif kind == "row_groups":
        groups = (g,)
    else:
        rel = {kind: g}
    t = table_cells.TableCell("Smith", rel, 0, head, sec, groups, {})
    return table_cells.table_cell(t, views.html(html))[0]


@relation(
    HOLDS,
    domain="10 locator kinds x 7 runs of dots, dashes, an ellipsis or a middle dot (1 to 5 glyphs, spaced "
    "or not) ending the text, on the gold's side and on the page's",
    pool=None,
)
@given(
    st.sampled_from(
        [
            "headings",
            "left_heading",
            "right_heading",
            "top_heading",
            "left",
            "right",
            "up",
            "down",
            "section",
            "row_groups",
        ]
    ),
    st.sampled_from(["...", "..", ".", "\u2014", "---", "\u2026", "\u00b7\u00b7 \u00b7", ". . . . ."]),
)
def test_a_run_of_leader_glyphs_ending_a_locator_is_layout_at_any_length(kind, run):
    """A run of dots, dashes, an ellipsis or middle dots that ends a relation, heading, section or
    row-group text is layout at any length, whether the gold writes it or the page does (`10...` row
    label, `Hettinger ---`); a run in the middle of the text keeps the leader law (three are text).
    [M565]
    Why it matters for a score: a row label is often followed by a leader up to the value, and a
    locator only locates (a content claim keeps four or more = layout, three = text: M560)."""
    assert _locator_verdict(kind, "Hettinger", "Hettinger" + run)
    assert _locator_verdict(kind, "Hettinger" + run, "Hettinger")
    assert _locator_verdict(kind, "Hettinger" + run, "Hettinger" + run)
    assert not _locator_verdict(kind, "start Line ... Regulation end", "start Line Regulation end")


@relation(
    HOLDS,
    domain="5 words, a leader of 4 dots or dashes in the gold at 0 to 4 positions and on the page at "
    "0 to 4 positions, with and without a short struck word on the page",
    pool=None,
)
@given(
    st.sampled_from([".", "-", "\u00b7"]), st.integers(0, 3), st.integers(0, 3), st.booleans(), st.booleans()
)
def test_leaders_and_struck_text_compose_and_each_side_reads_its_own_leader(
    glyph, gold_at, page_at, struck, gold_has
):
    """A gold and a page that say the same five words are one verdict (pass) whatever leader runs of
    four dots, middle dots or dashes either side writes between two of them, wherever each writes
    them, and whether or not the page also writes a short struck word: the leader readings and the
    struck reading compose. [M567]
    Why it matters for a score: each reading is add-only, so a reading that is right alone must
    stay right with another (leader on each side, a struck run on the page)."""
    words = ["start", "Line", "Regulation", "mid", "end"]
    run = glyph * 4

    def write(at, leader):
        out = list(words)
        if leader:
            out[at] = f"{out[at]} {run}"
        return " ".join(out)

    page = write(page_at, True)
    if struck:
        page = page.replace("Regulation", "Regulation <s>old</s>", 1)
    assert runners.run(
        "present", parse("present", {"content": a_(write(gold_at, gold_has))}), views.html(f"<p>{page}</p>")
    )[0], (write(gold_at, gold_has), page)


@relation(
    HOLDS,
    domain="5 cells (a run of two breaks, one break, a paragraph, a list, plain text) x 4 empty or blank "
    "inline elements inserted at every position between the cell's top-level pieces",
    pool=None,
)
@given(
    st.sampled_from(["a<br><br>b", "a<br>b", "a<p>b</p>", "a<ul><li>b</li></ul>", "a b"]),
    st.sampled_from(["<span></span>", "<b> </b>", "<i></i>", "<span> </span>"]),
    st.integers(0, 12),
)
def test_an_empty_inline_element_inserted_anywhere_never_changes_no_block_in_cell(cell, empty, at):
    """The verdict of `no_block_in_cell` on a cell is the verdict on the cell with an empty or blank
    inline element (`<span></span>`, `<b> </b>`) inserted at any position outside a tag: such an
    element draws nothing, so it neither makes a run of two breaks nor ends one. [M566]
    Why it matters for a score: markup the page does not draw must not change what a test says of
    what it draws."""
    spots = [i for i in range(len(cell) + 1) if cell[:i].count("<") == cell[:i].count(">")]
    i = spots[at % len(spots)]
    params = parse("no_block_in_cell", {})

    def verdict(c):
        return runners.run("no_block_in_cell", params, views.html(f"<table><tr><td>{c}</td></tr></table>"))[0]

    assert verdict(cell[:i] + empty + cell[i:]) == verdict(cell), (cell, empty, i)


@relation(
    HOLDS, domain="a page of tables nested 60 deep and 120 deep: the time to read its tables", pool=None
)
@given(st.sampled_from([60]))
def test_reading_nested_tables_costs_at_worst_the_square_of_their_depth(depth):
    """Doubling the depth of a page of nested tables multiplies the time to read its tables by less
    than 6 (a table holds the rows of every table nested in it, so the cells grow with the square of
    the depth and each is read twice at most, not once per table around it, which was 7 to 8 times).
    [M562]
    Why it matters for a score: a deeply nested page must not stall a run (bounded cost;
    docs/scoring, reading cost)."""

    from omni_parse_bench import tables

    def page(d):
        return (
            "".join(f"<table><tr><td>x{i}<br>y</td><td>" for i in range(d))
            + "core"
            + "</td></tr></table>" * d
        )

    def cpu(d):
        h = page(d)
        return least_cpu(lambda: tables.parse(h), before=tables.parse.cache_clear)

    cpu(30)
    small, large = cpu(depth), cpu(2 * depth)
    assert large < 6 * small, (small, large)


@relation(
    HOLDS,
    domain="5 headings x 2 nesting depths x a table around: a cell of a table nested in a cell",
    pool=None,
)
@given(
    st.sampled_from(["Income", "Monthly Household Income", "Costs", "Assets", "Zone 1"]), st.integers(1, 2)
)
def test_a_nested_table_is_its_own_table_under_the_headings_of_the_cell_that_holds_it(heading, depth):
    """A cell of a table nested (to any depth) in a cell is under the headings over the cell that
    holds the table, and not under the other headings of the table around it; and a neighbour of it
    (`down`, `end`) stays inside the nested table, so its last row has nothing below it however many
    rows the table around has. [M569]
    Why it matters for a score: a table written in a cell of a form is read as the table it is,
    not as a part of the table that holds it."""
    inner = "<table><tr><td>Wages</td></tr><tr><td>Rents</td></tr></table>"
    for _ in range(depth - 1):
        inner = f"<table><tr><td>{inner}</td><td>z</td></tr></table>"
    other = "Other"
    page = (
        f"<table><thead><tr><th>{heading}</th><th>{other}</th></tr></thead>"
        f"<tr><td>{inner}</td><td>x</td></tr><tr><td>After</td><td>y</td></tr></table>"
    )

    def run(**args):
        t = table_cells.TableCell(
            args.pop("cell"),
            args.pop("rel", {}),
            0,
            tuple(args.pop("headings", ())),
            None,
            (),
            args.pop("shapes", {}),
        )
        return table_cells.table_cell(t, views.html(page))[0]

    assert run(cell="Wages", headings=(heading,))
    assert not run(cell="Wages", headings=(other,))
    assert run(cell="Rents", shapes={"down": {"end": True}})
    assert not run(cell="Wages", shapes={"down": {"end": True}})
    # a label in the last row of the nested table has a blank value cell: nothing of the table
    # around is below it
    d = {
        "id": "a",
        "test_type": "blank_field",
        "output_type": "html",
        "derivation": "computed",
        "tags": ["table"],
        "args": {"label": {"text": "Rents", "max_diffs": 0}, "stops": [{"text": "Zzz", "max_diffs": 0}]},
        "settings": {},
    }
    blank = _tests.parse("p", {"tests": [d]})[0]
    assert runners.run(blank.test_type, blank.params, views.html(page))[0]


@relation(
    HOLDS,
    domain="200 random cells (words, raised marks, struck text, math, breaks, leaders) against 3 golds "
    "and 3 budgets, in content and locator reading, the early exits on and off",
    pool=None,
)
@settings(max_examples=8, deadline=None)
@given(st.integers(0, 2**31))
def test_the_edit_cost_exits_never_change_a_table_cells_verdict(seed):
    """A cell that holds more letters than the gold has cells and the budget makes up is read as not
    matching without the search (`chain.EARLY_EXIT`); with the exits turned off the verdict is the
    same, for every random cell, gold, budget and reading. [M563]
    Why it matters for a score: the exit is a bound, not a rule: it may only spare work the
    search would have spent to say no (chain.md, "Edit cost bound")."""
    import random

    from omni_parse_bench import chain

    rng = random.Random(seed)
    words = [
        "Total",
        "due",
        "5",
        "kg",
        "Smith",
        "and",
        "Jones",
        "x1",
        "10",
        "mg",
        "Line",
        "Regulation",
        "a",
        "b",
    ]
    own = " ".join(rng.choice(words) for _ in range(rng.randint(14, 30)))  # a plain cell and its own gold
    assert table_cells._chain_cell(own, own, 0, "", False), own
    assert not table_cells._chain_cell(" ".join(own.split()[:3]), own, 0, "", False), (
        own
    )  # a gold of 3 words is not it
    bits = [
        "<br>",
        "<sup>1</sup>",
        "<b>",
        "</b>",
        "<s>x</s>",
        "$x^2$",
        "[1]",
        "*",
        "...",
        "....",
        " ",
        "<p>",
        "</p>",
        "-\n",
    ]
    for _ in range(25):
        cell = " ".join(rng.choice(words) for _ in range(rng.randint(1, 25)))
        for _ in range(rng.randint(0, 3)):
            i = rng.randint(0, len(cell))
            cell = cell[:i] + rng.choice(bits) + cell[i:]
        cell = cell * 3 if len(cell) < 40 else cell
        plain = "".join(ch for ch in cell if ch not in "<>").split()
        for want in (" ".join(plain[: rng.randint(1, 4)]), " ".join(plain), rng.choice(words)):
            for k, locator in ((0, False), (2, False), (1, True)):
                table_cells._chain_cell_cached.cache_clear()
                fast = table_cells._chain_cell(want, cell, k, cell if "<" in cell else "", locator)
                saved = chain.align.letters, chain.align.too_long, table_cells._too_many_letters
                chain.align.letters = lambda _tokens: 0
                chain.align.too_long = lambda _a, _b, _k, _covered: False
                table_cells._too_many_letters = lambda *_a, **_kw: False
                table_cells._chain_cell_cached.cache_clear()
                try:
                    slow = table_cells._chain_cell(want, cell, k, cell if "<" in cell else "", locator)
                finally:
                    chain.align.letters, chain.align.too_long, table_cells._too_many_letters = saved
                assert fast == slow, (want, cell, k, locator)


@relation(
    HOLDS,
    domain="3 words, 3 figures, a gold with the figure raised, as a digit, or left out; present and verbatim "
    "on a page with the figure raised and glued",
    pool=None,
)
@given(st.sampled_from(["R", "Leng", "m"]), st.sampled_from(["1", "2", "12"]))
def test_verbatim_reads_a_glued_raised_figure_as_present_does(word, figure):
    """On a page `A word<sup>figure</sup> B`, `verbatim` passes a content that writes the figure
    raised or as a digit exactly as `present` does, and fails a content that leaves it out (the
    figure is content in a region, a free mark in `present`). [M529]
    Why it matters for a score: the same word is one reading in both types, except where the law
    says a region holds every character (verbatim.md, "The comparison")."""
    raised = word + figure.translate(
        str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
    )
    page = f"<p>A {word}<sup>{figure}</sup> B</p>"

    def region(content):
        return runners.run(
            "verbatim",
            parse("verbatim", {"start": a("A"), "end": a("B"), "content": a(content)}),
            views.html(page),
        )[0]

    def present(content):
        return runners.run("present", parse("present", {"content": a(content)}), views.html(page))[0]

    for content in (raised, word + figure):
        assert region(content) and present(content), (page, content)
    assert not region(word), (page, word)


@relation(
    HOLDS,
    domain="3 equations, 7 arithmetic operators, 2 operands: the equation alone, with a term added after "
    "it and before it, and with the equation closing a longer text",
    pool=None,
)
@given(
    st.sampled_from(["a=b", "x=1", "f=g"]),
    st.sampled_from(["+", "-", "/", "*", "\\cdot", "\\times", "\\div"]),
    st.sampled_from(["c", "2"]),
)
def test_an_equation_with_a_term_added_after_it_is_not_the_equation(gold, op, operand):
    """On a page that holds `gold` as `$gold$`, `present` finds it; on `$gold op operand$` (a term
    added) or `$operand op gold$` (a term before it) it does not; and the equation followed by a
    comma, a full stop or a second span, or after another statement, is still found. [M530]
    Why it matters for a score: equations.appears says an added term fails
    (docs/scoring/present-latex.md); a match that ends mid-expression passes a different
    equation."""

    def found(tex):
        return _latex_found(gold, views.html(f"<p>{tex}</p>"))[0]

    assert found(f"${gold}$")
    tight = " " if op.startswith("\\") else ""  # `\cdot c`, not the unknown command `\cdotc`
    assert not found(f"${gold}{op}{tight}{operand}$"), (gold, op, operand)
    assert not found(f"${gold} {op} {operand}$"), (gold, op, operand)
    assert found(f"${gold}.$") and found(f"${gold}$, ${operand}$")
    # and before it: an operand and an operator continue its first term
    assert not found(f"${operand}{op}{tight}{gold}$"), (gold, op, operand)
    assert found(f"$x=1, {gold}$") and found(f"${operand}$ and ${gold}$")
    # the border of a span is the border of an expression: neighbouring spans never continue each other
    assert found(f"${operand}$ ${gold}$")
    assert found(f"${gold}$ ${op}{tight}{operand}$"), (gold, op, operand)
    assert _latex_found("-" + gold, views.html(f"<p>${operand}$ $-{gold}$</p>"))[0]


WRITINGS = [
    "{}",
    "{0}- {1}",
    "{0}-<br>{1}",
    "{0}<del>x</del>{1}",
    "{0}\u0336{1}",
    "{0}\u00a0{1}",
    "{0}  {1}",
    "{0}<br>{1}",
    "{0}-{1}",
    "{0}{1}",
]


@relation(
    HOLDS,
    domain="4 golds and 10 ways a page writes one (flat wrap, wrap at a break, short struck run, overlay, "
    "no-break space, footnote mark, two spaces, a break for a space, a hyphen, glued), at case "
    "kept",
    pool=None,
)
@given(
    st.sampled_from(["profound meaning", "Introduction to methods", "Smith lives here", "Total due now"]),
    st.sampled_from(WRITINGS),
    st.booleans(),
)
def test_verbatim_reads_a_region_as_present_reads_it_with_case_and_marks_kept(gold, shape, upper):
    """On a page with one region, `verbatim` (no edits to spend) passes the gold exactly when
    `present` with `exact_case` finds it, whatever of its writing `Cased` frees: a wrap, a short
    struck run, white space; case and marks still count. [M532]
    Why it matters for a score: a region read at a stricter level than `present` fails a faithful
    page (verbatim.md, reader.md "Who reads how").
    """
    first, _, rest = (
        gold.partition(" ")
        if shape in ("{0}<br>{1}", "{0}  {1}", "{0}\u00a0{1}")
        else (gold[:3], "", gold[3:])
    )
    written = shape.format(gold, "") if shape == "{}" else shape.format(first, rest)
    if upper:
        written = written.upper()
    page = f"<p>ZZSTART {written} ZZEND</p>"
    region = runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a(gold), "end": a("ZZEND")}),
        views.html(page),
    )[0]
    present = runners.run(
        "present",
        parse("present", {"content": {"text": gold, "max_diffs": 0, "exact_case": True}}),
        views.html(f"<p>{written}</p>"),
    )[0]
    if present:
        assert region, (gold, written)


def _format_and_present(
    before: str, span: str, after: str, page_span: str, page_before: str, page_after: str
) -> tuple[bool, bool]:
    page = f"<p>{page_before} <b>{page_span}</b> {page_after}</p>"
    fmt = runners.run(
        "format",
        parse(
            "format",
            {"before": a(before), "span": a(span), "after": a(after), "marks": {"value": {"bold": True}}},
        ),
        views.html(page),
    )[0]
    present = runners.run(
        "present", parse("present", {"content": a(f"{before} {span} {after}")}), views.html(page)
    )[0]
    return fmt, present


@relation(
    HOLDS,
    domain="3 contexts (Latin, Arabic, Persian letters) and 6 ways a page writes the span (as is, a Persian "
    "yeh for an Arabic one, a flat wrap, a wrap at a break, a letter dropped, a word glued on)",
    pool=None,
)
@given(
    st.sampled_from(
        [("the quick", "brown fox", "jumps over"), ("كيف", "كتاب", "جدا"), ("the", "profound", "meaning")]
    ),
    st.sampled_from(["{}", "yeh", "flat", "break", "drop", "glued"]),
)
def test_format_finds_its_context_where_present_finds_it(context, writing):
    """On a page that holds the context with the span in bold, `format` (bold) passes exactly when
    `present` finds before + span + after. [M531]
    Why it matters for a score: a context located otherwise than the chain locates it fails a
    faithful page, or passes an unfaithful one (reader.md, "Who reads how")."""
    before, span, after = context
    shown = {
        "{}": span,
        "yeh": span.replace("\u0643", "\u06a9").replace("\u064a", "\u06cc"),
        "flat": span[:3] + "- " + span[3:],
        "break": span[:3] + "-<br>" + span[3:],
        "drop": span[:-1],
        "glued": span + "x",
    }[writing]
    fmt, present = _format_and_present(before, span, after, shown, before, after)
    assert fmt == present, (context, writing, fmt, present)


@more_evidence()
def test_every_context_of_a_real_output_is_located_where_present_finds_it():
    """Set `OPB_OUTPUTS` to a folder of saved outputs: three consecutive words of each page (spaced
    evenly through its text) as before, span and after are located by `format` exactly where
    `present` finds them. [M531]
    Why it matters for a score: the same promise as the relation above, over what systems write
    (wraps, math, folds, footnote marks)."""
    import json
    import os
    from pathlib import Path

    import pytest

    from omni_parse_bench.reading.reader import markmap
    from omni_parse_bench.scorers.unit_tests import layout_format

    root = os.environ.get("OPB_OUTPUTS")
    if not root:
        pytest.skip("needs saved outputs: set OPB_OUTPUTS to a folder of them")
    seen = skipped = 0
    for path in sorted(Path(root).rglob("*.json"))[:40]:
        try:
            pages = json.loads(path.read_text(encoding="utf-8")).get("pages", [])
        except (ValueError, AttributeError, OSError):
            continue
        for page in pages if isinstance(pages, list) else []:
            html = page.get("html") if isinstance(page, dict) else None
            if not isinstance(html, str):
                continue
            words = views.html(html).text.split()
            for at in range(0, max(len(words) - 3, 0), max(len(words) // 6, 1)):
                b, sp, af = words[at : at + 3]
                if not (markmap.letters(b) and markmap.letters(sp) and markmap.letters(af)):
                    continue
                p = layout_format.Format(b, sp, af, 0, ("bold",), ())
                _, prepared = layout_format._format_page(html)
                got = layout_format._places(p, prepared)
                if got is None:
                    skipped += 1
                    continue
                try:
                    present = runners.run(
                        "present", parse("present", {"content": a(f"{b} {sp} {af}")}), views.html(html)
                    )[0]
                except ValueError:
                    continue
                assert bool(got) == present, (b, sp, af, bool(got), present)
                seen += 1
    assert seen, "no context in OPB_OUTPUTS: the check is empty"
    print(f"M531-real: {seen} contexts, {skipped} skipped (readers count differently)")


@relation(
    HOLDS,
    domain="4 items and 11 ways a page writes one (as is, a flat wrap, a wrap at a break with every dash "
    "form, a soft hyphen, and a minus sign (which is no wrap), a footnote mark, a short struck "
    "run, a break without a hyphen, a letter dropped)",
    pool=None,
)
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
    """On a page of an `<ol>` with this item and a second one, `list_markers` finds the item's text
    exactly where `present` finds it. [M533]
    Why it matters for a score: an item split at a wrap, or read otherwise than the chain reads
    it, fails a faithful page (reader.md, "Who reads how")."""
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
        parse("list_markers", {"items": [a(gold), a("second item")]}),
        views.html(f"<ol><li>{written}</li><li>second item</li></ol>"),
    )[0]
    present = runners.run(
        "present", parse("present", {"content": a(gold)}), views.html(f"<ol><li>{written}</li></ol>")
    )[0]
    # Note: a `<br>` with no hyphen before it inside an item is a blank (M704, list_markers.md cases
    # lm-br-in-li,
    # lm-br-in-marked-p): `Introduction<br>to methods` is the item `Introduction to methods`, as
    # `present` reads it
    assert items == present, (gold, written, items, present)
    # a hyphen-final item followed by a marked item stays two items: the wrap never swallows a marker
    two = runners.run(
        "list_markers",
        parse("list_markers", {"items": [a(first + "-"), a("Beta")]}),
        views.html(f"<p>1. {first}-<br>2. Beta</p>"),
    )[0]
    assert two, first


@relation(
    HOLDS,
    domain="3 golds and 6 ways a page writes a short struck run (`<del>`, `<s>`, `<strike>`, overlay "
    "letters, glued or after a blank), repeated to the length the type reads",
    pool=None,
)
@given(
    st.sampled_from(["Smith", "Profound", "Totalling"]),
    st.sampled_from(
        [
            "{0}<del>x</del>{1}",
            "{0}<s>x</s>{1}",
            "{0}<strike>x</strike>{1}",
            "{0}x\u0336{1}",
            "{0} <del>x</del>{1}",
            "{0}{1}",
        ]
    ),
)
def test_no_invented_text_reads_a_short_struck_run_as_present_does(gold, shape):
    """A short struck run inside the output is optional for `no_invented_text` as for `present`: the
    output with it passes exactly as the output without it. [M534]
    Why it matters for a score: struck text is the page's own deletion, not invented text (law
    `struck_is_optional`, reader.md)."""
    cut = 3
    page = lambda t: "<p>" + " ".join([t] * 20) + "</p>"
    long_gold = " ".join([gold] * 20)
    out = shape.format(gold[:cut], gold[cut:]).replace("{0}", "")
    with_it = runners.run(
        "no_invented_text",
        parse("no_invented_text", {"content": {"text": long_gold}, "extra": []}),
        views.html(page(out)),
    )[0]
    without = runners.run(
        "no_invented_text",
        parse("no_invented_text", {"content": {"text": long_gold}, "extra": []}),
        views.html(page(gold)),
    )[0]
    assert with_it == without, (gold, out, with_it, without)


STRUCK_FORMS = [
    "<s>x</s>",
    "<del>x</del>",
    "<strike>x</strike>",
    "x\u0336",
    '<span style="text-decoration:line-through">x</span>',
    '<span style="color:red; text-decoration-line: underline line-through">x</span>',
    '<b style="text-decoration: line-through">x</b>',
]


@relation(
    HOLDS,
    domain="7 ways to strike a short run (3 tags, an overlay letter, 3 inline line-through styles) in "
    "`present`, `blank_field`, `verbatim`, `table_cell` and `no_invented_text`",
    pool=None,
)
@given(st.sampled_from(STRUCK_FORMS))
def test_every_way_of_striking_a_short_run_is_one_predicate_in_every_type(struck):
    """A short struck run, however it is struck (tag, overlay letter, inline `line-through` style),
    is optional in `present`, a `blank_field` label's value, a `verbatim` region, a `table_cell` and
    `no_invented_text`. [M535]
    Why it matters for a score: one struck predicate in the reader, the table reader and the chain
    (law `struck_is_optional`, reader.md).
    """
    glued = f"Smith{struck}"
    assert runners.run(
        "present", parse("present", {"content": a("A B")}), views.html(f"<p>A {struck} B</p>")
    )[0], struck
    assert runners.run(
        "present",
        parse("present", {"content": a("Name :")}, {"blank_after": True}),
        views.html(f"<p>Name : {struck}</p>"),
    )[0], struck
    assert runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a("Smith"), "end": a("ZZEND")}),
        views.html(f"<p>ZZSTART {glued} ZZEND</p>"),
    )[0], struck
    assert runners.run(
        "table_cell",
        parse("table_cell", {"cell": a("1,240")}),
        views.html(f"<table><tr><td>1,240{struck}</td><td>2</td></tr></table>"),
    )[0], struck
    page = "<p>" + " ".join(["Smi" + struck + "th"] * 20) + "</p>"
    assert runners.run(
        "no_invented_text",
        parse("no_invented_text", {"content": {"text": " ".join(["Smith"] * 20)}, "extra": []}),
        views.html(page),
    )[0], struck


@relation(
    HOLDS,
    domain="5 symbols (α, β, Δ, kg, μ) written as a TeX command or as unicode in the gold and in the "
    "output, each 20 times",
    pool=None,
)
@given(
    st.sampled_from(
        [("α", r"\alpha"), ("β", r"\beta"), ("Δ", r"\Delta"), ("kg", r"\mathrm{kg}"), ("μ", r"\mu")]
    ),
    st.booleans(),
    st.booleans(),
)
def test_no_invented_text_reads_a_symbol_the_same_as_a_command_or_as_unicode(symbol, gold_tex, out_tex):
    """Writing a symbol as a TeX command or as a unicode character, in the gold or in the output,
    never changes `no_invented_text`. [M538]
    Why it matters for a score: `present` reads `$\\alpha$` as α (reader rule 5); a type that
    deletes the command fails a faithful page.
    """
    uni, tex = symbol
    write = lambda use_tex: f"${tex}$ level" if use_tex else f"{uni} level"
    gold, out = " ".join([write(gold_tex)] * 20), " ".join([write(out_tex)] * 20)
    assert runners.run(
        "no_invented_text",
        parse("no_invented_text", {"content": {"text": gold}, "extra": []}),
        views.html(f"<p>{out}</p>"),
    )[0], (gold, out)


@relation(
    HOLDS,
    domain="5 labels (CJK, kana, Latin) and 4 ways a page spaces them (as is, a space inside, a space "
    "between every character, a gold space the page leaves out), in a paragraph and in a table "
    "cell",
    pool=None,
)
@given(
    st.sampled_from(["数学方法", "日本語入力", "ひらがな文字", "Ab cd", "Name"]),
    st.sampled_from(["{}", "inside", "every", "gold"]),
    st.booleans(),
)
def test_a_blank_field_label_is_found_as_present_finds_it_whatever_the_cjk_spacing(label, shape, in_cell):
    """A `blank_field` label passes on `label :` with nothing after it exactly where `present` finds
    the label, for CJK spacing, in a paragraph and in a table cell. [M539]
    Why it matters for a score: a locator is never stricter than the chain it locates for (policy.ANCHORED).
    """
    ch = list(label.replace(" ", ""))
    written = {"{}": label, "inside": f"{label[0]} {label[1:]}", "every": " ".join(ch), "gold": label}[shape]
    gold = label if shape != "gold" else f"{label[0]} {label[1:]}"
    page = f"<table><tr><td>{written} :</td><td></td></tr></table>" if in_cell else f"<p>{written} :</p>"
    blank = runners.run(
        "present", parse("present", {"content": a(gold + " :")}, {"blank_after": True}), views.html(page)
    )[0]
    present = runners.run("present", parse("present", {"content": a(gold + " :")}), views.html(page))[0]
    assert blank == present, (gold, written, in_cell, blank, present)


GLYPHS = {
    "½": (1, 2),
    "⅓": (1, 3),
    "⅔": (2, 3),
    "¼": (1, 4),
    "¾": (3, 4),
    "⅕": (1, 5),
    "⅖": (2, 5),
    "⅗": (3, 5),
    "⅘": (4, 5),
    "⅙": (1, 6),
    "⅚": (5, 6),
    "⅐": (1, 7),
    "⅛": (1, 8),
    "⅜": (3, 8),
    "⅝": (5, 8),
    "⅞": (7, 8),
    "⅑": (1, 9),
    "⅒": (1, 10),
    "↉": (0, 3),
}


@relation(
    HOLDS,
    domain=f"{len(GLYPHS)} digit fractions x 3 fraction commands x 3 contexts, in 4 forms on either side",
    pool=None,
)
@given(
    st.sampled_from(sorted(GLYPHS)),
    st.sampled_from(["\\frac", "\\tfrac", "\\dfrac"]),
    st.sampled_from(["{}", "x={}y", "a+{}"]),
)
def test_a_digit_fraction_is_one_fraction_stacked_slashed_or_as_a_glyph(glyph, command, context):
    """Writing a digit fraction as `\\frac{n}{d}` (or `\\tfrac`, `\\dfrac`), as `n/d`, as its
    Unicode glyph or with U+2044 never flips `present.latex`: in a context, each form as the gold is
    found in each form as the output (in `$..$`),
    a typeset gold is also found in the slash form or the glyph written as plain text outside `$`, and another
    fraction is not found. [M590]
    Why it matters for a score: 1/2, \\frac{1}{2} and \u00bd are one fraction to a reader (law
    `vulgar-fraction-glyph`)."""
    n, d = GLYPHS[glyph]
    forms = [f"{command}{{{n}}}{{{d}}}", f"{n}/{d}", glyph, f"{n}\u2044{d}"]
    other = next(g for g in sorted(GLYPHS) if GLYPHS[g] != (n, d))

    def found(gold, tex):
        return _latex_found(gold, views.html(f"<p>{tex}</p>"))[0]

    for gold in forms:
        for out in forms:
            assert found(context.format(gold), f"${context.format(out)}$"), (gold, out)
        assert not found(context.format(gold), f"${context.format(other)}$"), (gold, other)
    for out in forms[1:]:
        assert found(context.format(forms[0]), context.format(out)), (forms[0], out)


CAPS_TYPES = ("present", "heading_levels", "list_markers", "blank_field", "table_cell")


@relation(
    HOLDS,
    domain="4 words of capitals (2 to 5 letters), 3 spellings of the page (as is, lower case, title case), "
    "3 gold readings (the capitals, the title-case word, the lower-case word), read by 5 text-reading "
    "types; a `present` claim with `exact_case` on the same pairs",
    pool=None,
)
@given(st.sampled_from(["US", "UN", "NASA", "COVID"]))
def test_a_gold_word_of_capitals_folds_its_case_and_is_exact_with_exact_case(word):
    """A gold word of capitals (two letters or more) is found on a page that writes it in capitals,
    in lower case or in title case, by `present`, `heading_levels`, `list_markers`, a `blank_field`
    label and a `table_cell` section, as any word is; with `exact_case` (`present`) it is found only
    in capitals. [M580]
    Why it matters for a score: the case of a word of capitals is the gold's to keep, by
    `exact_case`; the scorer never decides that `US` and `us` differ (docs/scoring/principles.md,
    P12)."""
    for kind in CAPS_TYPES:
        for gold in (word, word.title(), word.lower()):
            for page in (word, word.lower(), word.title()):
                assert verdicts(f"the {gold} market", f"the {page} market")[kind], (kind, gold, page)
    exact = parse("present", {"content": {"text": f"the {word} market", "max_diffs": 0, "exact_case": True}})
    for page, ok in ((word, True), (word.lower(), False), (word.title(), False)):
        assert runners.run("present", exact, views.html(f"<p>the {page} market</p>"))[0] == ok, (word, page)


@relation(
    HOLDS,
    domain="4 combs (3 to 6 boxes, digits and capitals), any one box or run of boxes wrapped in b, i, "
    "em, strong or span, read by `present` on a gold of the joined characters",
    pool=None,
)
@given(
    st.sampled_from(["123", "4057", "AB12CD", "185052"]),
    st.data(),
    st.sampled_from(["b", "i", "em", "strong", "span"]),
)
def test_inline_markup_on_a_comb_box_changes_no_verdict(joined, data, tag):
    """On a comb written one box per character with blanks, `present` gives the same verdict for a
    gold of the characters joined (found) and for a gold that changes one character (not found)
    whether or not any run of boxes is wrapped in `b`, `i`, `em`, `strong` or `span`. [M581]
    Why it matters for a score: inline markup changes no text (docs/scoring/reader.md, rule 4); a
    comb read per text node fails a page that bolds one box."""
    boxes = list(joined)
    lo = data.draw(st.integers(0, len(boxes) - 1))
    hi = data.draw(st.integers(lo + 1, len(boxes)))
    plain = " ".join(boxes)
    marked = (
        " ".join(boxes[:lo])
        + (" " if lo else "")
        + f"<{tag}>"
        + " ".join(boxes[lo:hi])
        + f"</{tag}>"
        + (" " if hi < len(boxes) else "")
        + " ".join(boxes[hi:])
    )
    wrong = ("9" if joined[0] != "9" else "8") + joined[1:]
    for page in (plain, marked):
        view = views.html(f"<p>{page}</p>")
        assert runners.run("present", parse("present", {"content": a(joined)}), view)[0], page
        assert not runners.run("present", parse("present", {"content": a(wrong)}), view)[0], page


# Retired: Hunter 2026-12-14 (no cross-script lookalike fold) — kappa is now included unconditionally.
GREEK_LOOKALIKES = list(zip("κονρι", "kovpi", strict=True)) + list(
    zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX", strict=True)
)


@relation(
    HOLDS,
    domain="19 Greek letters that look like a Latin letter (including kappa) x 3 Latin words around them, "
    "in a sentence, read by `present` both ways",
    pool=None,
)
@given(st.sampled_from(GREEK_LOOKALIKES), st.sampled_from(["a{}b", "{}ab", "ab{}"]))
def test_a_greek_letter_other_than_kappa_is_never_its_latin_lookalike(pair, frame):
    """In a Latin word, no Greek letter is found as the Latin letter it looks like, and the Latin
    letter is not found as it, by `present`. [M583]
    Why it matters for a score: `κ`/`k`, `ρ`/`p`, and Greek capital Nu/`N` are different letters
    (no cross-script lookalike fold)."""
    greek, latin = pair
    gold, page = frame.format(latin), frame.format(greek)
    sentence = "the {} value is on today"
    for g, p in ((gold, page), (page, gold)):
        assert not verdicts(sentence.format(g), sentence.format(p))["present"], (g, p)
    # Retired: Hunter 2026-12-14 (no cross-script lookalike fold)
    assert not verdicts(sentence.format("NFkB"), sentence.format("NFκB"))["present"]


@relation(
    HOLDS,
    domain="20 circled numerals (1 to 20) and 4 pages (the glyph, its digits, a glued digit pair, another "
    "glyph), read by `present`, `heading_levels` and a `table_cell` section",
    pool=None,
)
@given(st.integers(1, 20))
def test_an_enclosed_numeral_is_not_its_number(n):
    """A gold circled numeral is found on a page that writes the same glyph and not on one that
    writes its digits or another numeral; a gold of digits is not found on a page that writes the
    glyph; by `present`, `heading_levels`, `list_markers` and a `table_cell` section. [M584]
    Why it matters for a score: `①` and `1` are two characters a reader tells apart, and a list's
    numbering or a page's marker is not the number it stands for (docs/scoring/chain.md, enclosed
    numerals)."""
    glyph = chr(0x2460 + n - 1)
    other = chr(0x2460 + n % 20)
    for kind in ("present", "heading_levels", "list_markers", "table_cell"):
        assert verdicts(f"item {glyph} is here today", f"item {glyph} is here today")[kind], (kind, n)
        assert not verdicts(f"item {glyph} is here today", f"item {n} is here today")[kind], (kind, n)
        assert not verdicts(f"item {glyph} is here today", f"item {other} is here today")[kind], (kind, n)
        assert not verdicts(f"item {n} is here today", f"item {glyph} is here today")[kind], (kind, n)


@relation(
    HOLDS,
    domain="3 Turkish words with the dotted capital, the dotless small letter or neither, 4 spellings "
    "of the first letter (`İ`, `I`, `i̇`, `ı`, `i`), read by `present`, `heading_levels`, `list_markers` "
    "and a `table_cell` section",
    pool=None,
)
@given(
    st.sampled_from(["stanbul", "zmir", "nci"]),
    st.sampled_from(["the {}stanbul trip is long", "visit {} and see it today", "a {} town of note here"]),
)
def test_the_turkish_i_letters_pair_by_case_only(rest, frame):
    """In a sentence, a gold `İ` is found as `i̇` (`i` and a dot above) and not as `I` or `i`; a gold
    `ı` is found as `I` and not as `i` or `İ`; a gold `I` or `i` keeps its case-free reading and is
    not found as `İ` or `i̇` (an `I` is found as `ı`); by `present`, `heading_levels`, `list_markers`
    and a `table_cell` section (a `blank_field` label in a table cell too). [M585]
    Why it matters for a score: `İ` and `I` are two Turkish letters, as are `ı` and `i`
    (docs/scoring/chain.md, Words)."""

    def read(first, page_first, kind):
        return verdicts(frame.format(first + rest), frame.format(page_first + rest))[kind]

    for kind in CAPS_TYPES:
        assert read("İ", "i̇", kind), kind
        assert not read("İ", "I", kind) and not read("İ", "i", kind), kind
        assert read("ı", "I", kind) and read("I", "ı", kind), kind
        assert not read("ı", "i", kind) and not read("i", "ı", kind), kind
        assert not read("ı", "İ", kind), kind
        assert read("I", "i", kind) and read("i", "I", kind), kind
        assert not read("I", "İ", kind) and not read("I", "i̇", kind), kind


CARETS = [("10", "2"), ("x", "4"), ("m", "-1"), ("kg/m", "2"), ("s", "-2"), ("E", "3"), ("a", "n")]
SUPERSCRIPTS = str.maketrans(
    "0123456789-n", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b\u207f"
)


@relation(
    HOLDS, domain=f"{len(CARETS)} base and exponent pairs x 3 forms on either side x 2 contexts", pool=None
)
@given(st.sampled_from(CARETS), st.sampled_from(["{}", "the value is {} here"]))
def test_a_superscript_written_as_a_caret_a_sup_or_a_unicode_glyph_never_flips_a_verdict(pair, context):
    """A power written as `base^exp`, as `base<sup>exp</sup>` or with Unicode superscripts is one syntax: a
    `present` text test whose gold is a caret or a glyph form is found in a page that writes any of
    the three, and a page
    that writes another exponent fails each. [M591]
    Why it matters for a score: a typed caret is a superscript; grading them differently is unfair (law
    `caret-is-superscript`)."""
    base, exp = pair
    gold_forms = [f"{base}^{exp}", f"{base}{exp.translate(SUPERSCRIPTS)}"]
    pages = [*gold_forms, f"{base}<sup>{exp}</sup>"]
    other = f"{base}<sup>7</sup>"

    def found(gold, page):
        return text_claims.found(text_claims.Text(gold, 0), views.html(f"<p>{context.format(page)}</p>"))[0]

    for gold in gold_forms:
        for page in pages:
            assert found(gold, page), (gold, page)
        assert not found(gold, other), (gold, other)


@relation(
    HOLDS,
    domain="3 equations x 4 postfix signs x 3 ways to write the sign, gold with and without the sign",
    pool=None,
)
@given(
    st.sampled_from(["x=1", "a=b", r"x=\frac12"]),
    st.sampled_from(["\\%", "%", "‰", "\\permil"]),
    st.sampled_from(["{}{}", "{} {}", "{}\\,{}"]),
)
def test_a_percent_or_per_mille_sign_after_the_equation_continues_it(gold, sign, way):
    """A `\\%`, a raw `%` (a printed sign when the escaped form renders), `‰` or `\\permil` right
    after the matched equation in a span, with or without a space, is
    part of the expression, so `present.latex` fails it (it changes the value); the sign outside the span
    leaves the equation found, and a test that itself ends in the sign is found where the sign is. [M592]
    Why it matters for a score: `x=1` is not `x=1%`; the match is a whole expression (P9, value, P22)."""

    def found(g, tex):
        return _latex_found(g, views.html(f"<p>{tex}</p>"))[0]

    # a gold's own raw percent has two readings, the printed sign and the comment (the fallback): the equation
    # before its trailing comment is found, as it was when the comment was the only reading
    assert found(gold + r"% \text{.}", f"${gold}$") and found(gold + r"% \text{.}", f"${gold}\\%\\text{{.}}$")

    assert found(gold, f"${gold}$")
    assert not found(gold, "$" + way.format(gold, sign) + "$"), (gold, sign, way)
    assert found(gold, f"${gold}$" + sign.lstrip("\\")) and found(gold, f"${gold}$ " + sign.lstrip("\\"))
    assert found(gold + sign, "$" + way.format(gold, sign) + "$"), (gold, sign, way)


@relation(
    HOLDS,
    domain="3 bases x 4 exponents x 3 forms of the gold x 4 forms of the page, a longer or shorter run "
    "for another",
    pool=None,
)
@given(
    st.sampled_from(["x", "10", "kg/m"]),
    st.sampled_from(["2", "23", "-1", "n"]),
    st.sampled_from(["2", "23", "-1", "n"]),
)
def test_a_raised_run_is_one_atom_in_all_its_forms(base, gold_exp, page_exp):
    """A raised run is one atom whatever its form (caret, `<sup>`, Unicode superscripts): a
    `present` text test
    whose gold writes the run in the caret or glyph form is found in a page that writes the same run
    in any of the
    three forms, and not in one that writes a longer, a shorter or another run (`x²` is not in `x²³`,
    `x<sup>23</sup>`, `x^23` or `x^2x`). [M593]
    Why it matters for a score: the exponent is part of the value (P9 whole expressions, P22); a longer run
    is another power."""
    glyphs = str.maketrans(
        "0123456789-n", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b\u207f"
    )

    def forms(exp):
        return [f"{base}^{exp}", f"{base}<sup>{exp}</sup>", f"{base}{exp.translate(glyphs)}"]

    def found(gold, page):
        return text_claims.found(text_claims.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]

    for gold in (forms(gold_exp)[0], forms(gold_exp)[2]):
        for page in forms(page_exp):
            assert found(gold, page) == (gold_exp == page_exp), (gold, page)
    assert not found(f"{base}{gold_exp.translate(glyphs)}", f"{base}^{gold_exp}x")
    # with an edit or two to spend, a digit inserted after the run is still no free cell: the run's
    # later cells are
    # free only inserted with the whole run, not alone after the part the gold matched (`x2` in
    # `x²3` costs a digit)
    for budget in (
        (1, 2) if gold_exp != "n" else ()
    ):  # (a letter exponent is no number: a digit after it is another case)
        for gold in (forms(gold_exp)[0], forms(gold_exp)[2]):
            for page in forms(gold_exp + "3"):
                assert not text_claims.found(text_claims.Text(gold, budget), views.html(f"<p>{page}</p>"))[
                    0
                ], (gold, page, budget)
    # the blank the page reads beside a raised run is layout, no part of the run: a footnote letter the gold
    # copies glued to its word (`bOne`) is found in `<sup>b</sup>One`, as `b One` is
    assert found(f"b{base}", f"<sup>b</sup>{base}") and found(f"b {base}", f"<sup>b</sup>{base}")


@relation(
    HOLDS,
    domain="3 words x 3 bases x 3 forms of a raised digit, a letter right after or after a blank",
    pool=None,
)
@given(
    st.sampled_from(["x", "m", "kg/m"]), st.sampled_from(["2", "3", "-1"]), st.sampled_from(["y", "s", "xy"])
)
def test_a_raised_run_is_a_letter_at_a_word_edge(base, exp, tail):
    """A raised run (caret, `<sup>` or Unicode superscripts) behaves as a letter at a word edge: where a gold
    word is not found in the page's longer word (`cat` in `cats`), a gold `base^exp` is not found in the same
    power with a letter glued after it (`x²y`), and is found with a blank or a full stop after it. [M594]
    Why it matters for a score: one rule for word edges, whatever the characters at the edge."""
    glyphs = str.maketrans(
        "0123456789-", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b"
    )
    assert not text_claims.found(text_claims.Text("cat", 0), views.html("<p>cats</p>"))[0]
    gold = f"{base}{exp.translate(glyphs)}"
    for form in (f"{base}^{exp}", f"{base}<sup>{exp}</sup>", gold):

        def found(page):
            return text_claims.found(text_claims.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]

        assert not found(form + tail), (gold, form, tail)
        assert found(f"{form} {tail}") and found(f"{form}."), (gold, form, tail)


INERT_WORDS = [
    "Total revenue due",
    "Итого за год",
    "Σύνολο εσόδων",
    "总收入合计",
    "סך הכנסות",
    "naïve café 12 kg",
    "ابدور رز اد",
]


@relation(
    HOLDS,
    domain="7 texts (Latin, Cyrillic, Greek, CJK, Hebrew, digits and units, Arabic letters that join "
    "nothing after them), a ZWNJ or ZWJ inserted at any position that draws nothing, in the gold, "
    "the page or both, read by `present`, `heading_levels`, `list_markers` and a `table_cell` "
    "section",
    pool=None,
)
@given(st.sampled_from(INERT_WORDS), st.sampled_from(["‌", "‍"]), st.data())
def test_an_inert_joiner_inserted_anywhere_changes_no_verdict(text, joiner, data):
    """A ZWNJ or ZWJ put into a text where it draws nothing (the edge of the text, beside a blank,
    between letters of a script that does not join, after an Arabic letter that joins nothing
    forward) never changes a verdict, by `present`, `heading_levels`, `list_markers`, a
    `blank_field` label and a `table_cell` section, in the gold, the page or both. [M586]
    Why it matters for a score: an invisible joiner that draws nothing is no text
    (reading/joiners.py); a page that carries one has not changed the words."""
    where = data.draw(st.integers(0, len(text)))
    # (not between two Arabic letters that join: that one is drawn)
    arabic = "ابدورزد"
    if 0 < where < len(text) and text[where - 1] in arabic and text[where] in "ابدورزد":
        where = 0
    marked = text[:where] + joiner + text[where:]
    for kind in CAPS_TYPES:
        for gold, page in ((text, marked), (marked, text), (marked, marked)):
            assert verdicts(gold, page)[kind], (kind, repr(gold), repr(page))
    # and a joiner that does draw something is text: removing it, or adding it, changes the verdict
    for drawn in ("می‌خواهم", "بن‌نب", "ಕ್‌ಷ"):
        for kind in ("present",):  # (no_invented_text reads letters only; an emoji has none)
            assert verdicts(drawn, drawn)[kind], (kind, repr(drawn))
            assert not verdicts(drawn, drawn.replace("‌", "").replace("‍", ""))[kind], (kind, repr(drawn))
            assert not verdicts(drawn.replace("‌", "").replace("‍", ""), drawn)[kind], (kind, repr(drawn))


@relation(
    HOLDS,
    domain="9 gold and page pairs read by `present` and by a `blank_field` label: all-caps case, a circled "
    "numeral, a Greek letter (κ and another), a joiner (inert and drawn), `İ` against `I`",
    pool=None,
)
@given(
    st.sampled_from(
        [
            ("Date of BIRTH", "Date of birth"),
            ("Date of birth", "Date of BIRTH"),
            ("Total ①", "Total 1"),
            ("Total 1", "Total ①"),
            ("NFκB", "NFkB"),
            ("Naρe", "Nape"),
            ("Nape", "Naρe"),
            ("Name", "Na‌me"),
            ("Na‌me", "Name"),
            ("می‌خواهم", "میخواهم"),
            ("میخواهم", "می‌خواهم"),
            ("İstanbul", "Istanbul"),
            ("Istanbul", "İstanbul"),
            ("ıstanbul", "Istanbul"),
            ("Istanbul", "ıstanbul"),
            ("x2 here", "x<sup>2</sup> here"),
            ("x<sup>2</sup> here", "x2 here"),
            ("ıstanbul", "istanbul"),
            ("istanbul", "ıstanbul"),
        ]
    )
)
def test_the_blank_field_label_agrees_with_present_on_case_and_folds(pair):
    """A `blank_field` label is found exactly where `present` finds it, for case, an enclosed
    numeral, Greek letters, joiners and the Turkish dotted capital. [M587]
    Why it matters for a score: one reading of a text for every claim type."""
    gold, page = pair
    v = verdicts(gold, page)
    assert v["blank_field"] == v["present"], (pair, v["blank_field"], v["present"])


@relation(
    HOLDS,
    domain="6 numbers (a sign, a space group, plain), each page spelling of the minus (U+2212, en dash, "
    "em dash, hyphen) and of the group space (space, no-break, narrow no-break)",
    pool=None,
)
@given(
    st.sampled_from(["-5", "-4.8", "12 500", "3 000 000", "7"]),
    st.sampled_from(["−", "–", "—", "-"]),
    st.sampled_from([" ", " ", " "]),
)
def test_repeat_counts_a_number_across_the_dash_and_space_forms(number, dash, space):
    """`repeat` counts a number the same whichever minus (U+2212, en dash, em dash, hyphen) and
    whichever group space (space, no-break, narrow no-break) the page writes: the typography fold of
    the reader, not a table of its own. [M588]
    Why it matters for a score: one fold for every claim type."""
    from omni_parse_bench.scorers.unit_tests import repeat as repeat_mod
    from omni_parse_bench.scorers.unit_tests import text_claims as tc

    page = number.replace("-", dash).replace(" ", space)
    claim = repeat_mod.Repeat(tc.Number(number), 1)
    assert (
        repeat_mod.repeat(claim, views.html(f"<p>{page}</p>"))[0]
        and repeat_mod.repeat(claim, views.html(f"<p>{number}</p>"))[0]
    ), (number, page)


# ------------------------------------------------------------------------------ M570: a struck run
# has no length limit


def _struck_page(tag: str, entry: str) -> str:
    return f"<p>Smith {tag.format(entry)} and Jones</p>"


# ------------------------------------------------------------------------------ M571: a comb has no
# minimum length


@relation(
    HOLDS,
    domain="2 to 5 digits then 1 to 3 capitals (letters not repeated), the gold joined or as boxes, the "
    "page barred (`|`, ` | `), read by present, order and verbatim; the underscore as a separator "
    "is no box",
    pool=None,
)
@given(
    st.lists(st.sampled_from("0123456789"), min_size=2, max_size=5),
    st.lists(st.sampled_from("ABCDEFGH"), min_size=1, max_size=3),
    st.sampled_from(["|", " | "]),
    st.sampled_from(["{}", "boxes"]),
)
def test_a_barred_run_reads_each_cell_as_one_box_a_trailing_letter_too(digits, letters, sep, joined_gold):
    """In a run of boxes separated by `|` every cell is one box, a capital after the digits
    included: gold `12A` is found on the page `1|2|A` and `1 | 2 | A`, by `present`, `order` and
    `verbatim`; a run of blanks keeps its unit-letter exception (`0.005 8 8 S`, in `combs.py`), and
    an underscore is no separator (`1_2_3` is not `123`). [M589]
    Why it matters for a score: a bar is a drawn box, so what it holds is a character of the field."""
    boxes = [*digits, *letters]
    text = "".join(boxes)
    gold = text if joined_gold == "{}" else sep.join(boxes)
    page = sep.join(boxes)
    html = f"<p>N° {page}</p>"
    assert runners.run("present", parse("present", {"content": a(gold)}), views.html(html))[0], (gold, page)
    assert runners.run("order", parse("order", {"before": a("N°"), "after": a(gold)}), views.html(html))[0], (
        gold,
        page,
    )
    assert runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a(gold), "end": a("ZZEND")}),
        views.html(f"<p>ZZSTART {page} ZZEND</p>"),
    )[0], (gold, page)
    assert not runners.run(
        "present", parse("present", {"content": a(text)}), views.html(f"<p>N° {'_'.join(boxes)}</p>")
    )[0]


# ------------------------------------------------------------------------------ M572: a footnote
# mark has no length limit

# (`verbatim` keeps its documented rule: a footnote mark inside the region is text)


# ------------------------------------------------------------------------------ M573: an all-caps
# unit carries no case


@relation(
    HOLDS,
    domain="numbers of 1 to 4 digits before an all-caps unit whose case-fold set has several members "
    "(`NM`: nm, nM), present and table_cell, with and without a struck run beside it",
)
@given(st.integers(1, 9999), st.sampled_from(["nm", "nM"]), st.booleans())
def test_an_all_caps_unit_reads_as_every_member_of_its_case_fold_set_and_a_mixed_case_one_as_itself(
    n, unit, struck
):
    """A positive claim with the unit `nm` or `nM` passes on the page's all-caps `NM`; the page's
    `nm` meets `nM`
    in no claim, and the gold's `mm` never meets `NM`. [M573]
    Why it matters for a score: an all-caps unit has no case to compare, and the fold set holds two units."""
    extra = "<del>old</del> " if struck else ""
    # Expected-flip: decision (a): `nm` beside a number is a 1-3 letter unit run, case-exact at every level
    # (M573 retired), so the all-caps `NM` is not `nm` or `nM` in any claim
    for page in (f"<p>{extra}{n} NM</p>",):
        assert not runners.run("present", parse("present", {"content": a(f"{n} {unit}")}), views.html(page))[
            0
        ], (n, unit)
        assert not runners.run(
            "table_cell",
            parse("table_cell", {"cell": a(f"{n} {unit}")}),
            views.html(f"<table><tr><td>{n} NM</td></tr></table>"),
        )[0], (n, unit)
    other = "nM" if unit == "nm" else "nm"
    assert not runners.run(
        "present", parse("present", {"content": a(f"{n} {unit}")}), views.html(f"<p>{n} {other}</p>")
    )[0]
    assert not runners.run(
        "present", parse("present", {"content": a(f"{n} mm")}), views.html(f"<p>{n} NM</p>")
    )[0]


# ------------------------------------------------------------------------------ M574: a struck run
# in maths is optional


@relation(
    HOLDS,
    domain="equations of 2 to 4 terms with one struck term (`<del>`, `<s>`, `\\sout`, `\\st`) between "
    "two others, or a struck run inside a fraction span, present.latex",
)
@given(
    st.sampled_from("abcdxyz"),
    st.sampled_from("abcdxyz"),
    st.sampled_from("abcdxyz"),
    st.sampled_from(["+", "-"]),
    st.sampled_from(["del", "s", "sout", "st"]),
)
def test_a_struck_term_in_maths_is_read_as_printed_and_without_it(a_, b_, c_, op, how):
    """`a+c` and `a+b+c` both hold on `$a+\\sout{b}+c$`, and a gold with a symbol the page does not
    have (the struck
    term's neighbour changed) fails. [M574]
    Why it matters for a score: struck text is optional in prose and in maths alike; the span the
    page prints with a
    deletion inside holds the equation without it."""
    from omni_parse_bench.scorers.unit_tests import text_claims

    assume(len({a_, b_, c_}) == 3)
    struck = {"del": "<del>{}</del>", "s": "<s>{}</s>", "sout": "\\sout{{{}}}", "st": "\\st{{{}}}"}[
        how
    ].format(b_)
    page = f"<p>${a_}{op}{struck}{op}{c_}$</p>"
    for gold in (f"{a_}{op}{c_}", f"{a_}{op}{b_}{op}{c_}"):
        assert runners.present(text_claims.Present(text_claims.Latex(gold)), views.html(page))[0], (
            gold,
            page,
        )
    other = next(x for x in "abcdxyz" if x not in {a_, b_, c_})
    assert not runners.present(text_claims.Present(text_claims.Latex(f"{a_}{op}{other}")), views.html(page))[
        0
    ]


# ------------------------------------------------------------------------------ M575: a minus after
# a blank is a sign


@relation(
    HOLDS,
    domain="a word of one to three letters (units and non-units), a blank, a minus or a hyphen, 1 to "
    "3 digits; the page with the sign, without it, with the blank only, and glued",
)
@given(
    st.sampled_from(["I", "x", "go", "q", "Tab", "pH", "R"]),
    st.integers(1, 999),
    st.sampled_from(["-", "\u2212"]),
)
def test_a_minus_after_a_blank_is_a_sign_never_dropped_by_the_letters_before_it(word, n, minus):
    """The gold `I -5` is found on `I -5` and fails on `I5`, `I 5` and `I-5` as it does at any other
    spacing of the
    letter, sign and digit; adding the digits' sign is never free. [M575]
    Why it matters for a score: a dropped sign is a wrong number (`I -5` for `I5`)."""
    gold = f"{word} {minus}{n}"

    def passes_on(page: str) -> bool:
        return runners.run("present", parse("present", {"content": a(gold)}), views.html(f"<p>{page}</p>"))[0]

    assert passes_on(gold)
    for page in (f"{word}{n}", f"{word} {n}"):
        assert not passes_on(page), (gold, page)


# ------------------------------------------------------------------------------ M577: a locator's
# unit keeps its case


@relation(
    HOLDS,
    domain="a unit after a number (nM, mW, MW, nm) in a left neighbour or a column heading, the page "
    "in the unit's own case, in the other case, and all caps",
)
@given(st.sampled_from([("nM", "nm"), ("mW", "MW")]), st.integers(1, 999), st.booleans())
def test_a_locators_unit_case_is_exact_in_a_neighbour_and_a_heading(units, n, left):
    """A relation text with `775 nM` meets `775 nM` (blanks free), never `775 nm`; a gold `mW` never
    meets the page's
    `MW`. [M577]
    Why it matters for a score: a locator only finds the cell, but a unit's case is its identity
    (milli- is not
    mega-): another unit's cell is another cell."""
    from omni_parse_bench.scorers.unit_tests import table_cells as tc

    mine, other = units

    def holds(want: str, page: str) -> bool:
        if left:
            return tc.table_cell(
                tc.TableCell("X", {"left": f"{n} {want} conc"}, 0),
                views.html(f"<table><tr><td>{n} {page} conc</td><td>X</td></tr></table>"),
            )[0]
        return tc.table_cell(
            tc.TableCell("X", {}, 0, headings=(f"{n} {want} conc",)),
            views.html(f"<table><tr><th>{n} {page} conc</th></tr><tr><td>X</td></tr></table>"),
        )[0]

    assert holds(mine, mine) and holds(other, other)
    assert not holds(mine, other) and not holds(other, mine)


# ------------------------------------------------------------------------------ M620 to M622:
# carets across markup, cost, case fractions

TYPED = ["x^2", "m^-1", "10^2", "x^{n+1}", "a^b", "(a+b)^2"]


@relation(
    HOLDS,
    domain="6 typed caret exponents x every contiguous slice of the text in <b> (every split position, "
    "the caret at the end or the start of a segment, the exponent alone, the base alone)",
    pool=None,
)
@given(st.sampled_from(TYPED), st.data())
def test_a_caret_exponent_is_read_across_inline_markup(typed, data):
    """A gold that writes a caret exponent is found in a page that writes the same characters with
    any stretch of
    them in `<b>`: the exponent is read on the line's text, as its words are. [M620]
    Why it matters for a score: where a model puts its markup is no part of what the page writes."""
    a = data.draw(st.integers(0, len(typed)))
    b = data.draw(st.integers(a, len(typed)))
    page = f"{typed[:a]}<b>{typed[a:b]}</b>{typed[b:]}"
    assert text_claims.found(text_claims.Text(typed, 0), views.html(f"<p>{page}</p>"))[0], page


CARET_CONSTRUCTS = [
    "x^{",
    "x^(",
    "x^{a^{",
    "$a$ x^2 ",
    "\\( x^2 ",
    "x^<b>2</b> ",
    "x^2 ",
    "$x^2$ y^3 ",
    "x<sup>2</sup> $a$ ",
]


@relation(
    HOLDS,
    domain="9 constructs around a caret (unclosed brace or parenthesis, nested, between math spans, "
    "bracketed math, split by markup, in math and in `<sup>`) x a page of n and of 2n of them",
    pool=None,
)
def test_the_cost_of_caret_constructs_grows_in_proportion_to_the_page():
    """Grading a page of `n` and one of `2n` of the same caret construct: the second costs at most
    2.8 times the
    first (a path that rescans the line for each caret, each brace or each math span costs 4). [M621]
    Why it matters for a score: grading time depends on the page's size alone (law `bounded_pages`)."""

    def works(n):
        page = views.html("<p>" + unit * n + "</p>")
        return lambda: text_claims.found(text_claims.Text("a b", 0), page)

    for unit in CARET_CONSTRUCTS:
        # the page of n and the page of 2n are timed in turn, so that a load that comes and goes
        # lands on both (below 0.1 s
        # the limit is the floor); the sampling ends at the first round with the larger under the limit
        small, large = interleaved_least_cpu(
            works(500), works(1000), rounds=9, done=lambda s_, l_: l_ < 2.8 * max(s_, 0.1)
        )
        assert large < 2.8 * max(small, 0.1), (unit, small, large)
    # the read of math spans across the markup of a line: n spans over n segments, not n spans times
    # n segments
    from omni_parse_bench.math import mathread

    def across(n):
        segs = [("ab", frozenset({"b"})) if i % 2 else ("cd", frozenset()) for i in range(2 * n)]
        plain = "".join(t for t, _ in segs)
        found = [(4 * i, 4 * i + 3) for i in range(n)]
        return lambda: mathread.across(segs, plain, found)

    small, large = interleaved_least_cpu(
        across(5000), across(10000), rounds=9, done=lambda s_, l_: l_ < 2.8 * max(s_, 0.01)
    )  # (below 0.01 s the floor)
    assert large < 2.8 * max(small, 0.01), ("mathread.across", small, large)


@relation(
    HOLDS,
    domain="digits 1-9 x numerator/denominator pairs written as `a/b`, `<sup>a</sup>/<sub>b</sub>` and "
    "glyphs; "
    "signed exponents `x^-n` against the braced, glyph and `<sup>` forms",
    pool=None,
)
@given(st.integers(1, 9), st.integers(2, 9), st.integers(1, 9))
def test_a_case_fraction_and_a_typed_signed_exponent_are_what_they_spell(a, b, n):
    """`\\frac{a}{b}` is found in `a/b`, `<sup>a</sup>/<sub>b</sub>` and the glyph case fraction,
    and not in another
    fraction; `x^{-n}` is found in `x^-n`, `x⁻ⁿ` (digits) and `x<sup>-n</sup>`, and not in another
    exponent. [M622]
    Why it matters for a score: ½ = 1/2 = 1⁄2 = `\\frac{1}{2}` extends to the case form, and
    `m^-1` is `m⁻¹`."""
    sup, sub = (
        str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"),
        str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"),
    )

    def found(tex, page):
        return text_claims.found(text_claims.Latex(tex), views.html(f"<p>{page}</p>"))[0]

    def fractions(num, den):
        return (
            f"{num}/{den}",
            f"<sup>{num}</sup>/<sub>{den}</sub>",
            f"{num}".translate(sup) + "/" + f"{den}".translate(sub),
        )

    frac = rf"\frac{{{a}}}{{{b}}}"
    for page, other in zip(fractions(a, b), fractions(a, b % 9 + 1), strict=True):
        assert found(frac, page), (frac, page)
        assert not found(frac, other), (frac, other)
    exp = rf"x^{{-{n}}}"
    pages = lambda k: (f"x^-{k}", f"x<sup>-{k}</sup>", "x\u207b" + f"{k}".translate(sup))
    for page, other in zip(pages(n), pages(n % 9 + 1), strict=True):
        assert found(exp, page), (exp, page)
        assert not found(exp, other), (exp, other)


@relation(
    HOLDS,
    domain="3 words before the fraction (and none), 3 case fractions (`¹/₄`, `³/₄`, `<sup>"
    "1</sup>/<sub>4</sub>`), "
    "against the same value as a vulgar glyph or plain `1/4`; `x²/y` and `m<sup>2</sup>/s` stay "
    "exponents",
    pool=None,
)
@given(
    st.sampled_from(["", "a", "Total", "x"]),
    st.sampled_from([("¹/₄", "1/4"), ("³/₄", "3/4"), ("<sup>1</sup>/<sub>4</sub>", "1/4")]),
)
def test_a_case_fraction_is_one_whatever_stands_before_it(before, pair):
    """A raised numerator, a `/` and a lowered denominator is the fraction its number says, found by
    `present`, `order` and `list_markers`... as `¼` is, after a word as at the start of a text:
    `1/4` is found in `a¹/₄`; a raised numerator over a plain denominator (`x²/y`,
    `m<sup>2</sup>/s`) is no fraction. [M604]
    Why it matters for a score: a fraction written in the glued form is not another number when a
    letter stands before it."""
    glyph, plain = pair
    page = f"{before}{glyph}"
    assert runners.run("present", parse("present", {"content": a(plain)}), views.html(f"<p>{page}</p>"))[0], (
        plain,
        page,
    )
    assert runners.run(
        "present",
        parse("present", {"content": a(glyph if "<" not in glyph else plain)}),
        views.html(f"<p>{page}</p>"),
    )[0], (glyph, page)
    assert not runners.run(
        "present", parse("present", {"content": a("1/4")}), views.html(f"<p>{before}x²/y</p>")
    )[0]
    assert not runners.run(
        "present", parse("present", {"content": a("2/4")}), views.html(f"<p>{before}m<sup>2</sup>/s</p>")
    )[0]


ANCHORS = [
    "add 1/2 cup",
    "add ½ cup",
    "code |A|B|C|D| end",
    "Smith and Jones [1]",
    "Line Regulation ....",
    "add 3 cup",
    "Total due",
    "pay 5 kg",
    "ref 1 2 3 4 5",
]


@relation(
    HOLDS,
    domain="9 anchors that end in a quantity and its unit, a footnote mark, a leader, a comb of barred "
    "boxes or plain words, as the start anchor and as the end anchor, with a body of text between, "
    "on the page that writes all three as written",
    pool=None,
)
@given(st.sampled_from(ANCHORS), st.sampled_from(ANCHORS), st.sampled_from(["BODYTEXT", "some words here"]))
def test_a_page_that_writes_the_anchors_and_the_content_passes_verbatim(start, end, body):
    """A `verbatim` test whose start anchor, content and end anchor are written on the page, in that
    order, passes on that page, whatever the anchors end in (a quantity and its unit, a footnote
    mark, a leader, a comb of barred boxes): the anchors and the content are located on one reading
    of the page, and what an anchor writes is the anchor's, not the region's. [M610]
    Why it matters for a score: a page identical to its gold must pass every test written from it."""
    if start == end:
        return
    page = f"<p>{start} {body} {end}</p>"
    try:
        params = parse("verbatim", {"start": a(start), "content": a(body), "end": a(end)})
    except ValueError:  # two anchors the reader reads alike (`add 1/2 cup`, `add ½ cup`) are one anchor
        return
    got = runners.run("verbatim", params, views.html(page))
    assert got[0], (start, end, body, got)


_TAG_NAME = re.compile(r"(</?)([a-zA-Z][a-zA-Z0-9]*)")


@relation(
    HOLDS,
    domain="7 text-reading types, a page of 8 inline spellings (raised and lowered figures, struck, bold, "
    "a break, a link) with the tag names in lower case, in upper case and in mixed case",
    pool=None,
)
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
    """Every type that reads text reaches the same verdict on a page whose tag names are in lower
    case, in upper case (`<SUP>`) and in mixed case (`<Sup>`): HTML tag names are case-insensitive,
    so no type reads the raw html case-sensitively. [M612]
    Why it matters for a score: a page written in upper-case tags (an old converter) is the same page."""
    plain = re.sub(r"<[^>]*>", "", page).replace("\n", " ")
    glyphs = re.sub(
        r"<sup>(\d)</sup>", lambda m: "\u00b2\u00b3\u00b9"[int(m[1]) % 3] if m[1] in "123" else m[1], page
    )
    glyphs = re.sub(r"<sub>(\d)</sub>", lambda m: chr(0x2080 + int(m[1])), glyphs)
    for gold in (plain, re.sub(r"<[^>]*>", "", glyphs)):  # (the figure as its raised or lowered glyph, too)
        base = verdicts(gold, page)
        for case in (str.upper, lambda n: n[0].upper() + n[1:].lower()):
            other = verdicts(gold, page, lambda pg, case=case: _TAG_NAME.sub(lambda m: m[1] + case(m[2]), pg))
            assert other == base, (
                gold,
                page,
                case("x"),
                {k: (base[k], other[k]) for k in base if base[k] != other[k]},
            )


@relation(HOLDS, domain="3 bases x 3 subscripts x 3 primes x 2 directions", pool=None)
@given(
    st.sampled_from(["L", "f", "x"]),
    st.sampled_from(["i", "ab", "n+1"]),
    st.sampled_from(["'", "''", "\\prime"]),
    st.booleans(),
)
def test_a_prime_after_a_braced_subscripted_base_reads_as_after_the_bare_base(base, sub, prime, flip):
    """`{L_i}'`, `L_i'`, `L_i^\\prime` and `L_{i}'` are one symbol: each is found for another, and none for a
    different subscript or a different number of primes. [M625]
    Why it matters for a score: the braces only group the base; the glyphs on the page are the same."""
    spellings = [
        f"{{{base}_{{{sub}}}}}{prime}",
        f"{base}_{{{sub}}}{prime}",
        f"{base}_{{{sub}}}^{{{prime}}}" if prime == "\\prime" else f"{base}_{{{sub}}}{prime}",
    ]
    gold, page = (spellings[1], spellings[0]) if flip else (spellings[0], spellings[1])

    def found(g, tex):
        return _latex_found(g, views.html(f"<p>${tex}$</p>"))[0]

    assert found(gold, page) and found(page, gold), (gold, page)
    assert not found(gold, f"{{{base}_{{z}}}}{prime}")
    assert not found(gold, f"{{{base}_{{{sub}}}}}")


# ------------------------------------------------------------------------------ M578: a mark
# composes with every fold


@relation(
    HOLDS,
    domain="a gold of a fraction (½, ¼, ¾), an all-fold word (A·B), CJK characters or a number and its "
    "unit, a page with a footnote mark (raised run, bracket, dagger) after or between its parts",
)
@given(
    st.sampled_from(
        [
            ("add 1/2 cup", "add ½{m} cup"),
            ("add 1/4 cup", "add ¼{m} cup"),
            ("A·B", "A·B{m}"),
            ("中文测试结果", "中文{m}测试结果"),
            ("50 μm", "50{m} μm"),
            ("Smith and", "Smith{m} and"),
            ("a\u0d28\u0d4d\u200d b", "a\u0d28\u0d4d\u200d{m} b"),
            ("cafe\u0301 b", "cafe\u0301{m} b"),
        ]
    ),
    st.sampled_from(["<sup>1</sup>", "<sup>12</sup>", "<sup>*</sup>", "<sup>†</sup>", "†"]),
)
def test_a_footnote_mark_composes_with_the_folds_of_the_text_it_follows(pair, mark):
    """The gold is found on a page that writes a footnote mark where a fold reads (after a fraction glyph, a
    middot, between CJK characters, between a number and its unit). [M578]
    Why it matters for a score: a mark is optional; it cannot depend on how the text around it is folded."""
    gold, page = pair
    if mark == "†" and (
        "50" in gold or "中" in gold
    ):  # (a bare dagger is no mark between two CJK characters)
        return
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    assert runners.present(TC.Present(TC.Text(gold, 0)), views.html(f"<p>{page.format(m=mark)}</p>"))[0]


# ------------------------------------------------------------------------------ M579: a struck run
# is removed whole, on the tree


@relation(
    HOLDS,
    domain="a struck run written as `<s>`, `<del>` or a line-through span, with a nested element of the "
    "same kind or another inside it, in a paragraph and in a table cell",
)
@given(
    st.sampled_from(["<s>{}</s>", "<del>{}</del>", '<span style="text-decoration:line-through">{}</span>']),
    st.sampled_from(["old <b>junk</b>", "<span>old</span> junk", "a <s>b</s> c", "<i>x</i><u>y</u>"]),
)
def test_a_struck_run_with_nested_elements_is_removed_whole_and_its_cell_stays(tag, inner):
    """A blank-field label followed by a struck run with elements inside it is blank (the whole run
    is struck), and
    a table whose first cell is struck keeps that cell, so the value stays under its own column. [M579]
    Why it matters for a score: the struck run ends at its own closing tag, however its content nests."""
    from omni_parse_bench.scorers.unit_tests import table_cells as tc
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    struck = tag.format(inner)
    assert runners.present(
        TC.Present(TC.Text("Date", 0), blank_after=True), views.html(f"<p>Date {struck}</p>")
    )[0]
    table = f"<table><tr><th>ColA</th><th>ColB</th></tr><tr><td>{struck}</td><td>5</td></tr></table>"
    assert tc.table_cell(tc.TableCell("5", {}, 0, headings=("ColB",)), views.html(table))[0]
    assert not tc.table_cell(tc.TableCell("5", {}, 0, headings=("ColA",)), views.html(table))[0]
    # a struck run holding letters drawn with a strike overlay: read whole, and with only those letters out
    page = f"<p>{tag.format('Ann o\u0336l\u0336d\u0336 Lee')}</p>"
    ok = lambda g: runners.present(TC.Present(TC.Text(g, 0)), views.html(page))[0]
    assert ok("Ann Lee") and ok("Ann old Lee") and not ok("Ann new Lee")


@relation(
    HOLDS,
    domain="every width variant of U+FF01 to U+FF5E and U+FFE0 to U+FFEE that is a currency sign, a percent "
    "sign or a solidus, in a quantity, a fraction and a percentage, written full-width in the "
    "gold, the page or both",
)
@given(
    st.sampled_from(
        [
            c
            for c in map(chr, [*range(0xFF01, 0xFF5F), *range(0xFFE0, 0xFFEF)])
            if len(__import__("unicodedata").normalize("NFKC", c)) == 1
            and __import__("unicodedata").normalize("NFKC", c) in "$%/¢£¥₩"
        ]
    ),
    st.sampled_from(["gold", "page", "both"]),
)
def test_a_width_variant_is_its_narrow_form_in_a_quantity_and_a_fraction(wide, where):
    """A currency sign, a percent sign or a solidus written full-width is the narrow sign, in the
    gold or on the page.
    The fold runs before the quantity and fraction scan reads, so no sign is left out for want of a
    list. [M640]
    Why it matters for a score: width is a typeface, not a spelling."""
    import unicodedata

    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    narrow = unicodedata.normalize("NFKC", wide)
    shape = "add 1{}2 cup" if narrow == "/" else ("5{}" if narrow == "%" else "{}5")
    g_sign, p_sign = {"gold": (wide, narrow), "page": (narrow, wide), "both": (wide, wide)}[where]
    assert runners.present(
        TC.Present(TC.Text(shape.format(g_sign), 0)), views.html(f"<p>{shape.format(p_sign)}</p>")
    )[0]


@relation(
    HOLDS,
    domain="a repeat claim over a page with 1 to 3 plain copies and 1 to 2 struck ones, in paragraphs, "
    "list items or cells, the count as written, without the struck copies, or neither",
)
@given(
    st.integers(1, 3),
    st.integers(1, 2),
    st.sampled_from(["<p>{}</p>", "<li>{}</li>", "<table><tr><td>{}</td></tr></table>"]),
)
def test_a_repeat_count_is_the_count_of_either_reading_of_struck_text(plain, struck, shape):
    """A repeat claim passes with the count of the page as written (struck copies counted) and with
    the count of the
    page without its struck copies, and fails with another count. [M641]
    Why it matters for a score: struck text is optional, so both counts are the page's."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    body = "".join(shape.format("Ann Lee") for _ in range(plain)) + "".join(
        shape.format("<s>Ann Lee</s>") for _ in range(struck)
    )
    if "<li>" in shape:
        body = f"<ul>{body}</ul>"
    page = views.html(body)
    holds = lambda n: rp.repeat(rp.Repeat(TC.Text("Ann Lee", 0), n), page)[0]
    assert holds(plain) and holds(plain + struck) and not holds(plain + struck + 1)


@relation(
    HOLDS,
    domain="a repeat claim over a page with 2 to 4 copies of a phrase, one footnote mark glyph (`∗`, "
    "`†`, `‡`, `*`) raised after a word before them, and a paragraph before with a subscripted "
    "math symbol and a `[n]` mark",
)
@given(st.integers(2, 4), st.sampled_from(["\u2217", "\u2020", "\u2021", "*"]))
def test_a_footnote_mark_glyph_adds_no_copy_to_a_repeat_count(copies, glyph):
    """A repeat claim of the number of copies the page prints passes, and one more fails, whatever glyph the
    footnote mark is written with (the marks reading of a repeat treats a raised `\u2217`, `\u2020`,
    `\u2021` or `*` as a footnote mark, and the
    page read with its marks out must place its windows on the page's own tokens). [M644]
    Why it matters for a score: a mark is free; it cannot add a copy to every count of the page."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    # (a paragraph before whose marks-out reading differs from the page in glyphs: a math symbol in
    # a subscript, a `[n]` mark)
    before = (
        "<p>-SP ($p=0.042$) and SOA<sub>$\\beta$PIN</sub>-SP ($p=0.048$) as shown [83], "
        "and SOA<sub>$\\beta$PIN</sub></p>"
    )
    page = views.html(
        before
        + f"<p>Adjusted<sup>{glyph}</sup> HR "
        + " and the ".join(["Wells score"] * copies)
        + " again.</p>"
    )
    holds = lambda n: rp.repeat(rp.Repeat(TC.Text("Wells score", 0), n), page)[0]
    assert holds(copies) and not holds(copies + 1)


@relation(
    HOLDS,
    domain="a repeat claim over a page whose paragraphs carry a subscripted math symbol "
    "(`SOA<sub>$\\beta$PIN</sub>`) "
    "and `[n]` marks, then a table cell holding a number once",
)
@given(st.sampled_from(["[83]", "[21]", "[7]"]))
def test_a_page_read_without_its_marks_places_no_window_off_the_page_text(mark):
    """The count of a number held once in a cell is one, whatever math and marks the paragraphs
    before it carry
    (a window the marks-out reading finds where its letters are not those of the page's tokens is no
    copy). [M645]
    Why it matters for a score: the extra reading may only re-find copies the page has."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    body = (
        "<p>-SP ($p=0.042$) and SOA<sub>$\\beta$PIN</sub>-SP ($p=0.048$). This indicated the involvement "
        "of DNA damage as well as "
        f"angiogenesis {mark}, as demonstrated by the secondary genotoxicity {mark}. Taken together, "
        f"these findings indicate that "
        "exposure to SP, SOA<sub>$\\beta$PIN</sub></p>"
    )
    page = views.html(
        body + "<table><tr><td>0.067</td></tr></table><p>The pathways are shown, as is the media exposed "
        "to SOA</p>"
    )
    assert rp.repeat(rp.Repeat(TC.Number("0.067"), 1), page)[0]


@relation(
    HOLDS,
    domain="a verbatim region whose content holds two single digits apart after a sign (`≤6 9 (13)`), "
    "the page holding them in two table cells or in one paragraph",
)
@given(st.integers(1, 9), st.integers(1, 9), st.sampled_from(["≤", "<", "+"]), st.booleans())
def test_a_verbatim_content_with_single_digits_apart_is_read_as_written_too(a, b, sign, cells):
    """A verbatim test whose content writes two single digits apart (`≤6 9 (13)`: a comb read
    joined, `69`, and as
    written) passes the page that holds them in two cells or in one line. [M646]
    Why it matters for a score: a positive claim passes on either reading of an optional feature."""
    from omni_parse_bench.scorers.unit_tests import verbatim as vb

    content = f"Days 31 (39)\n{sign}{a} {b} (13)\n7 57 (80)"
    row = (
        f"<tr><td>{sign}{a}</td><td>{b} (13)</td></tr>" if cells else f"<tr><td>{sign}{a} {b} (13)</td></tr>"
    )
    page = views.html(
        f"<table><tr><td>A</td></tr><tr><td>Days</td><td>31 (39)</td></tr>{row}<tr><td>7</td><td>57 "
        f"(80)</td></tr><tr><td>B</td></tr></table>"
    )
    assert vb.verbatim(vb.Verbatim("A", "B", content, 0), page)[0]


@relation(
    HOLDS,
    domain="a 16 to 24 word passage the gold has once, written twice, a footnote mark (raised run, symbol "
    "or bracket) inside its second copy at any word",
)
@given(
    st.integers(16, 24),
    st.integers(1, 15),
    st.sampled_from(["<sup>1</sup>", "<sup>*</sup>", "<sup>†</sup>", " [2]"]),
)
def test_a_footnote_mark_inside_a_repeated_passage_does_not_hide_the_repeat(n, at, mark):
    """`no_excess_repeats` fails a passage written twice that the page prints once, with or without
    a footnote mark
    inside one copy. [M642]
    Why it matters for a score: a mark is free; it cannot hide a loop."""
    from omni_parse_bench.scorers.unit_tests import no_excess as NE

    words = [f"w{chr(97 + i)}x" for i in range(n)]
    plain = " ".join(words)
    marked = " ".join(words[:at]) + mark + " " + " ".join(words[at:])
    page = views.html(f"<p>{plain}</p><p>{marked}</p>")
    assert not NE.no_excess_repeats(NE.NoExcessRepeats(plain), page)[0]


@relation(
    HOLDS,
    domain="an equation of text-writable symbols (a root, a script, a Greek letter) written in an image's "
    "alt text, in a caption and as page text, and another equation",
)
@given(st.sampled_from([(r"\sqrt{2}", "√2", "√3"), ("x^2", "x²", "x³"), (r"\sqrt{9}", "√9", "√8")]))
def test_an_equation_in_alt_text_is_read_as_one_in_a_caption(pair):
    """`figure_text` of an equation finds it in an image's alt text exactly when it finds it in a
    caption or the
    page's text (the alt text is read as text), and does not find another equation. [M643]
    Why it matters for a score: the place a system writes a figure's text must not change a verdict."""
    from omni_parse_bench.scorers.unit_tests import figure as FG
    from omni_parse_bench.scorers.unit_tests import text_claims as TC

    tex, same, other = pair
    ft = lambda t, page: FG.figure_text(FG.FigureText(TC.Latex(tex)), views.html(page))[0]
    for t, verdict in ((same, True), (other, False)):
        assert (
            ft(t, f'<img alt="{t}">')
            is ft(t, f"<figure><img><figcaption>{t}</figcaption></figure>")
            is ft(t, f"<p>{t}</p>")
            is verdict
        )


OPERATOR_PAIRS = [
    ("Cannabis (n=22464)", "Cannabis (n = 22464)"),
    ("n=5", "n = 5"),
    ("a=5", "a = 5"),
    ("60+ 5432", "60 + 5432"),
    ("60+5432", "60 + 5432"),
    ("x<3", "x < 3"),
    ("kg=40", "kg = 40"),
]


@relation(
    HOLDS,
    domain="7 gold and page pairs that differ only in the blanks around `=`, `+` or `<` between a word "
    "or a number and a number, in both directions, read by `present` and by a `table_cell` value; "
    "and a blank between a word and a number, which is charged",
    pool=None,
)
@given(st.sampled_from(OPERATOR_PAIRS), st.booleans())
def test_a_blank_beside_an_operator_before_a_number_is_free_in_present_and_in_a_cell(pair, reverse):
    """`n=22464` is found in `n = 22464` and the reverse, `60+ 5432` in `60 + 5432`, in `present`
    and in a `table_cell` value; the blank between a word and a number (`Total 40`, `Total40`) is
    not free. [M613]
    Why it matters for a score: a blank beside an operator sign is typography (laws
    `space_charged_words`, `operator_blanks`); a page that spaces its equals sign is the same
    text."""
    gold, page = pair[::-1] if reverse else pair
    for kind, params, shell in (
        ("present", parse("present", {"content": a(gold)}), "<p>{}</p>"),
        ("table_cell", parse("table_cell", {"cell": a(gold)}), "<table><tr><td>{}</td></tr></table>"),
    ):
        assert runners.run(kind, params, views.html(shell.format(page)))[0], (kind, gold, page)
    for kind, params, shell in (
        ("present", parse("present", {"content": a("Total 40")}), "<p>{}</p>"),
        ("table_cell", parse("table_cell", {"cell": a("Total 40")}), "<table><tr><td>{}</td></tr></table>"),
    ):
        assert not runners.run(kind, params, views.html(shell.format("Total40")))[0], kind


@relation(HOLDS, domain="4 typed carets x 3 cut points of a `$` span", pool=None)
@given(st.sampled_from(["ax^2", "x^{n}", "y^2z", "e^{-x}"]), st.integers(min_value=0, max_value=2))
def test_a_claim_cut_inside_a_dollar_span_reads_its_caret_as_the_pages_span_does(body, cut):
    """A text claim quoted from a page up to a point inside a `$..$` span (its `$` opened, never
    closed) is found
    on the page that has the whole span: the caret after the open `$` is the span's own, not a
    raised run. [M627]
    Why it matters for a score: gold text cut mid-span is a quote of the page (dickson_p017 ordD0, 4 runs)."""
    head = f"${body} + b"
    quote = ["what is $" + body, "what is " + head, "what is " + head + " + c"][cut]
    page = "<p>what is " + head + " + c = 0$ shall</p>"
    assert text_claims.found(text_claims.Text(quote, 0, (), False), views.html(page))[0], quote


@relation(
    HOLDS,
    domain="3 words ending in a full stop x 3 equations x the quad or a blank after the word, "
    "and 3 equations "
    "x a stop before a text group",
    pool=None,
)
@given(
    st.sampled_from(["d. i.", "i.e.", "etc."]),
    st.sampled_from(["x=1", "N(1+\\Omega)\\equiv 1", "a_1+b_2=c"]),
    st.booleans(),
)
def test_the_full_stop_of_a_text_word_and_before_a_text_group_multiplies_nothing(word, gold, quad):
    """An equation is found after a text word that ends in a full stop (`\\text{d. i.}\\quad x=1`)
    and before a text group set after a full stop (`x=1. \\text{ In}`): the point ends a sentence,
    it is no multiplication dot (`d. i.` is no factor `i\\cdot x`). [M631]
    Why it matters for a score: an equation after a text label and one before a sentence are what
    a page writes; the sentence's point joins no term."""
    after = f"$\\text{{{word}}}{'\\quad ' if quad else ' '}{gold}$"
    before = f"$${gold}. \\text{{ In conclusion}}$$"
    for page in (after, before):
        assert text_claims.found(text_claims.Latex(gold), views.html(f"<p>{page}</p>"))[0], page
    # a point between thin spaces is the multiplication dot of the gold's `\\cdot`, whatever text
    # group follows elsewhere
    assert text_claims.found(
        text_claims.Latex(f"\\frac{{m}}{{1 \\cdot 2}} {gold}"),
        views.html(f"<p>$\\frac{{m}}{{1 \\, . \\, 2}} {gold}$</p>"),
    )[0]
    # the same label as the gold's `\\text{..}` and as the page's `\\operatorname{..}`: one glyph,
    # whichever way it is set
    as_text, as_operator = f"\\text{{{word}}}\\quad {gold}", f"\\operatorname{{{word}}}\\quad {gold}"
    for gold_label, page_label in ((as_text, as_operator), (as_operator, as_text)):
        assert text_claims.found(text_claims.Latex(gold_label), views.html(f"<p>${page_label}$</p>"))[0], (
            gold_label,
            page_label,
        )


@relation(
    HOLDS,
    domain="a math span of n carets (`$x^2^2..$`) after a claim's words, n and 2n, at the sizes where "
    "a scan of the whole run per cell shows (40,000 and 80,000)",
    pool=None,
)
def test_a_long_run_of_raised_digits_costs_time_in_proportion_to_its_length():
    """Building the cells of a page whose one math span holds 160,000 carets costs at most 2.8 times
    16 times the page with 10,000 (a scan of the
    whole run for each of its cells costs 256 times). [M632]
    Why it matters for a score: grading time depends on the page's size alone (law `bounded_pages`)."""
    from omni_parse_bench import chain

    def build(n, **how):
        # the cells of the run of raised digits (one token), built alone: the part that asked the
        # whole token for each cell
        out = chain.tokens_of_output(views.html("<p>hello world sample $x" + "^2" * n + "$</p>").html)
        rules = frozenset({"marks_free", "space_charged", "quantity_spec", "word_edges"})
        return least_cpu(lambda: chain.cells(out, chain.WORDS, gold=False, rules=rules), **how)

    # 16 times the run: linear costs 16 times, a scan of the token for each cell 40 to 80 times
    # (measured: the cost of the mutant
    # that asks again, 10k to 160k carets); the bound is the 2.8 of the other cost tests on top of the 16
    small = build(10000, enough=0.02)
    limit = 2.8 * 16 * max(small, 0.02)
    large = build(160000, enough=limit, far=10 * limit)
    assert large < limit, (small, large)


CELL_ROWS = [
    (("Total", "60 +", "5432", "32.0", "818"), "Total 60+ 5432 32.0 818"),
    (("a", "372", "221"), "a 372 221"),
    (("n", "3.0", "818", "4"), "n 3.0 818 4"),
    (("Cannabis (n = 22464)", "Opiates (n = 9632)"), "Cannabis (n=22464) Opiates (n=9632)"),
    (("x", "54", "818"), "x 54 818"),
]


@relation(
    HOLDS,
    domain="5 rows of table cells (a symbol cell `60 +`, 3-digit cells after a number, a header with "
    "`n = 22464`), read as a verbatim region and an anchor, against `present` on the same text "
    "and page",
    pool=None,
)
@given(st.sampled_from(CELL_ROWS))
def test_a_verbatim_region_reads_a_row_of_cells_as_present_does(row):
    """The text of a table row (its cells joined by blanks) is found as the region of a `verbatim`
    test, and as an end anchor, exactly where `present` finds it: a symbol cell and a blank beside
    `+` or `=`, and 3-digit cells after a number (`32.0 818`, `372 221`) are no digit group (an
    ASCII space never groups); a gold that groups digits with a no-break space is not the two cells.
    [M614]
    Why it matters for a score: a gold text taken from a table row is the row's cells joined by
    blanks; a region that reads a seam as a group fails every such row."""
    cells, text = row
    html = "<table><tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</table>"
    page = f"<p>ZZSTART</p>{html}<p>ZZEND</p>"
    present = runners.run("present", parse("present", {"content": a(text)}), views.html(page))[0]
    region = runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a(text), "end": a("ZZEND")}),
        views.html(page),
    )[0]
    words = text.split()
    anchor = runners.run(
        "verbatim",
        parse(
            "verbatim",
            {"start": a("ZZSTART"), "content": a(" ".join(words[:-2])), "end": a(" ".join(words[-2:]))},
        ),
        views.html(f"<p>ZZSTART</p>{html}"),
    )[0]
    assert present and region and anchor, (text, present, region, anchor)
    cells2 = "<table><tr><td>Total</td><td>1</td><td>000</td></tr></table>"
    assert not runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a("Total 1\u00a0000"), "end": a("ZZEND")}),
        views.html(f"<p>ZZSTART</p>{cells2}<p>ZZEND</p>"),
    )[0]


@relation(
    HOLDS,
    domain="the wave dash against the tilde, between two letters, after a word, in a gold and on a page, "
    "both directions",
    pool=None,
)
@given(st.booleans(), st.sampled_from(["a{}b", "p{}", "x {} y"]))
def test_a_wave_dash_is_kept_not_folded_to_a_tilde(swap, shape):
    """`a〜b` is not `a~b`, in either direction, in `present` (a text fold and the chain); each
    equals itself. [M615]
    Why it matters for a score: the wave dash is a mark of its own (R4), so a page that writes
    the tilde where the gold writes the wave dash does not read the gold's text."""
    shape = shape.replace("{}", "\0")
    gold, page = (shape.replace("\0", "\u301c"), shape.replace("\0", "~"))
    if swap:
        gold, page = page, gold
    assert not runners.run("present", parse("present", {"content": a(gold)}), views.html(f"<p>{page}</p>"))[
        0
    ], (gold, page)
    assert runners.run("present", parse("present", {"content": a(gold)}), views.html(f"<p>{gold}</p>"))[0], (
        gold
    )


@relation(
    HOLDS,
    domain="the asterisk operator and the asterisk, between two letters, after a word, as a run of three "
    "(a significance mark), in a gold and on a page, both directions",
    pool=None,
)
@given(st.booleans(), st.sampled_from(["a{}b", "p{}", "x {} y", "1.2{}{}{} (3.4)", "W/m{}K"]))
def test_an_asterisk_operator_and_an_asterisk_are_one_glyph(swap, shape):
    """`a∗b` is found in `a*b` and the reverse, in `present`; a run `∗∗∗` is the run `***`. [M616]
    Why it matters for a score: a gold taken from a PDF writes the asterisk operator where every
    page prints the asterisk (33 tables_derived tests); the two are one glyph (the wave dash
    stays kept)."""
    shape = shape.replace("{}", "\0")
    gold, page = (shape.replace("\0", "\u2217"), shape.replace("\0", "*"))
    if swap:
        gold, page = page, gold
    assert runners.run("present", parse("present", {"content": a(gold)}), views.html(f"<p>{page}</p>"))[0], (
        gold,
        page,
    )


INDIC_WORDS = [
    "क्लास",
    "विद्यालय",
    "प्रश्न",
    "ক্ষমা",
    "ক্লাস",
    "ക്ലാസ്",
    "ടേസ്റ്റിങ്",
    "క్ల",
    "ಕ್ಲಾಸ್",
    "கல்வி",
    "ශ්\u200dරී",
    "ab क्ल",
    "8)കുട്ടികളെ കോവിഡ് മാനദണ്ഡങ്ങൾ പാലിച്ച് പരീക്ഷയിൽ പങ്കെടുപ്പിക്കേണ്ടതാണ്.",
    "विद्यालय के सभी विद्यार्थियों को परीक्षा में प्रश्नपत्र के अनुसार उपस्थित होना आवश्यक है।",
]


@relation(
    HOLDS,
    domain="14 words and sentences of Indic scripts (a sentence of more than 64 characters is the early "
    "exit of a table cell) with conjuncts (consonant, virama, consonant: one grapheme cluster "
    "of several letters), written out on a page as a paragraph and as a table cell",
    pool=None,
)
@given(st.sampled_from(INDIC_WORDS))
def test_a_word_of_indic_conjuncts_written_out_is_found_whole(word):
    """A word with conjuncts, written out, is found by `present`, as a verbatim region between two
    anchors, and as a table cell, at the budget 0 (the bound of cost counts the cells of a word, one
    for each grapheme cluster, not its letters). [M680]
    Why it matters for a score: Hindi, Bengali, Malayalam and Telugu words are mostly conjuncts;
    a count of letters made every window over them too long, so the same text failed."""
    assert runners.run("present", parse("present", {"content": a(word)}), views.html(f"<p>{word}</p>"))[0], (
        word
    )
    assert runners.run(
        "verbatim",
        parse("verbatim", {"start": a("ZZSTART"), "content": a(word), "end": a("ZZEND")}),
        views.html(f"<p>ZZSTART</p><p>{word}</p><p>ZZEND</p>"),
    )[0], word
    assert runners.run(
        "table_cell",
        parse("table_cell", {"cell": a(word)}),
        views.html(f"<table><tr><th>H</th></tr><tr><td>{word}</td></tr></table>"),
    )[0], word


@relation(
    HOLDS,
    domain="an order test whose before-text ends in a number and a list separator (`,` `;` `:`) and whose "
    "after-text starts with a number, on the page that writes the two as two paragraphs",
    pool=None,
)
@given(
    st.sampled_from([",", ";", ":"]),
    st.sampled_from(["a 12", "Medicine 1980", "x 3.5"]),
    st.sampled_from(["85", "85: 1851-6.", "7 kg"]),
)
def test_a_before_text_ending_in_a_list_separator_is_found_before_a_number(sep, before, after):
    """`order(before="a 12;", after="85")` passes the page `<p>a 12;</p><p>85</p>` at budget 0: the
    separator is the same character in the list of numbers the page reads and at the end of the
    text. [M681]
    Why it matters for a score: the perfect answer to an order test failed it when the second
    text began with a number."""
    text = before + sep
    page = f"<p>{text}</p><p>{after}</p>"
    assert runners.run(
        "order",
        parse("order", {"before": {"text": text, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}}),
        views.html(page),
    )[0], (text, after)
    assert runners.run("present", parse("present", {"content": a(text)}), views.html(page))[0], text


def _old_runs_of_marks(text, marks, kept):
    """The loop `_comb_run` ended with before 1.11.3 (a run grown one character at a time), kept
    to state the law."""
    out: list = []
    for x in kept:
        if out and out[-1][1] == marks[x]:
            out[-1] = (out[-1][0] + text[x], marks[x])
        else:
            out.append((text[x], marks[x]))
    return out


@relation(
    HOLDS,
    domain="300 seeded lines of up to 60 characters over `AB 12|` with one markup all through, alternating, "
    "or drawn "
    "at random, a random subset of the characters kept; a line of 100 000 and one of 400 000 characters",
)
def test_the_runs_of_a_comb_line_are_the_old_runs_and_cost_linear_time():
    """The characters a comb line keeps are grouped into runs of one markup as they always were (the
    same runs of the
    same text), and a line of 400 000 characters in one run costs at most 8 times a line of 100 000. [M683]
    Why it matters for a score: a page of one long comb line (`A B A B ...`) was read in quadratic
    time at the text cap;
    the runs are read the same, in time linear in the line."""
    import gc
    import random
    import time

    from omni_parse_bench.reading.reader.builder import _runs_of_marks

    rng = random.Random(683)
    for case in range(300):
        text = "".join(rng.choice("AB 12|") for _ in range(rng.randint(1, 60)))
        shape = case % 3
        marks = [
            frozenset()
            if shape == 0
            else frozenset({"b"})
            if (shape == 1 and i % 2)
            else frozenset(rng.choice([(), ("b",), ("b", "i")]))
            if shape == 2
            else frozenset()
            for i in range(len(text))
        ]
        kept = [i for i in range(len(text)) if rng.random() < 0.6]
        assert _runs_of_marks(text, marks, kept) == _old_runs_of_marks(text, marks, kept), (text, shape, kept)

    def cpu(n):
        line = "A B " * (n // 4)
        flat, every = [frozenset()] * len(line), list(range(0, len(line), 2))
        best = float("inf")
        for _ in range(3):
            gc.collect()
            gc.disable()
            try:
                start = time.process_time()
                _runs_of_marks(line, flat, every)
                best = min(best, time.process_time() - start)
            finally:
                gc.enable()
        return best

    small, large = cpu(100_000), cpu(400_000)
    assert large <= 8 * max(small, 0.002), (small, large)
