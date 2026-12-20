"""Scripts, footnote marks, struck-through optional text, and checkbox laws (`laws.md`, `chain.md`):
raised/lowered scripts, caret/`<sup>`/Unicode equivalence, raised-run atomicity, struck optional text
across all families, and checkbox state indivisibility."""

import os
import re
import string
import sys
from pathlib import Path
from unittest import mock

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from support import schema_form
from support.verdicts import para
from support.witness import witness_check

from metamorphic.common import escaped, passes, text_strings
from metamorphic.test_cross_type_invariances import claim_verdicts
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    schema,
    table_cells,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import (
    repeat as repeat_runner,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _cb_parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _cb_a(s):
    return {"text": s, "max_diffs": 0}


def _nc_present(gold: str, page: str, k: int = 0) -> bool:
    return passes(schema.Present(schema.Text(gold, k)), f"<p>{page}</p>")


def _nc_cell(gold: str, page: str, k: int = 0) -> bool:
    return passes(table_cells.TableCell(gold, {}, k), f"<table><tr><td>{page}</td></tr></table>")


_PROBES = Path(__file__).resolve().parent.parent / "scoring_probes"
if str(_PROBES) not in sys.path:
    sys.path.insert(0, str(_PROBES))
import render as _probe_render  # noqa: E402

_PROBE_RECORD = _probe_render.parse((_PROBES / "observed.txt").read_text())
_PROBE_CASES: dict | None = None


def _probe_case(label: str):
    global _PROBE_CASES
    if _PROBE_CASES is None:
        _PROBE_CASES = {
            c.label: (t, c) for tables, _ in _probe_render.load().values() for t in tables for c in t.cases
        }
    return _PROBE_CASES[label]


def _says_what_it_recorded(labels: list[str]) -> list:
    bad = []
    for label in labels:
        table, case = _probe_case(label)
        result, why = case.run()
        recorded = _PROBE_RECORD[table.id][label]
        if (result, why.replace("\n", "\\n")) != recorded or result != case.expect:
            bad.append((label, (result, why), recorded, case.expect))
    return bad


# the glyphs a box is written with that are never a list bullet: they can sit at the start of a line
UNAMBIGUOUS_CHECKED = "☑☒✓✔✗✘"
UNAMBIGUOUS_UNCHECKED = "☐□"
BOX_GLYPH = re.compile(f"[{UNAMBIGUOUS_CHECKED}{UNAMBIGUOUS_UNCHECKED}]")
TICKS, CROSSES = "✓✔✅", "✗✘✕✖☓❌"
CHECKED_FORMS = ["☒", "☑", "⬛", "▣", "🗹", "[x]", "[X]", "[v]", "[ x ]", "[☑]"]
UNCHECKED_FORMS = ["☐", "□", "▢", "◻", "⬜", "❑", "[ ]", "[]", "[_]", "[□]"]
# Words of four or more letters: a budget of three cannot delete one with its blank to go round a box
WORDS = st.text(string.ascii_lowercase, min_size=4, max_size=7)


def _flip(box: str) -> str:
    return "☐" if box in CHECKED_FORMS else "☒"


@st.composite
def answers(draw):
    """A gold of words and boxes with at least one box, as a list of tokens, and the index of one box."""
    words = draw(st.lists(WORDS, min_size=2, max_size=4, unique=True))
    boxes = draw(st.lists(st.sampled_from(CHECKED_FORMS[:5] + UNCHECKED_FORMS[:5]), min_size=1, max_size=3))
    tokens = [w for pair in zip(words, boxes + [None] * len(words), strict=False) for w in pair if w]
    tokens += words[len(boxes) :] if len(words) > len(boxes) else []
    assume(any(t in CHECKED_FORMS + UNCHECKED_FORMS for t in tokens))
    return tokens


def _test_kinds(gold: str, k: int) -> list:
    """The same claim as each text test: present, order (before a marker), repeat once, table cell."""
    return [
        schema.Present(schema.Text(gold, k)),
        text_claims.Order(gold, "zzzz", k),
        repeat.Repeat(schema.Text(gold, 0), 1),
        table_cells.TableCell(gold, {}, k),
    ]


def _page_for(params, text: str) -> str:
    p = f"<p>{escaped(text)}</p>"
    if isinstance(params, text_claims.Order):
        return p + "<p>zzzz</p>"
    if isinstance(params, table_cells.TableCell):
        return f"<table><tr><td>{escaped(text)}</td></tr></table>"
    return p




def _boxes_in(params) -> list[str]:
    return [x for x in text_strings(params) if BOX_GLYPH.search(x)]


def _rewrite_nth(page: str, n: int, new: str) -> str:
    seen = [-1]

    def sub(m: re.Match) -> str:
        seen[0] += 1
        return new if seen[0] == n else m[0]

    return BOX_GLYPH.sub(sub, page)


FORMS = [(c, w) for c in CHECKED_FORMS for w in CHECKED_FORMS] + [
    (u, w) for u in UNCHECKED_FORMS for w in UNCHECKED_FORMS
]


@given(
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.integers(0, 2),
)
def test_a_box_written_in_any_form_of_its_state_keeps_the_verdict_of_every_text_test(a, b, a2, b2, k):
    """A text test with two boxes gives the same verdict when each box of the gold, or of the page, is written
    in another form of its state (`☒ ☑ ⬛ ▣ 🗹 [x] [X] [v] [ x ] [☑]`; `☐ □ ▢ ◻ ⬜ ❑ [ ] [] [_]
    [□]`): it passes
    when the states agree and fails when either differs.
    Why it matters for a score: the box is the state, not its glyph, in every test type and with a
    budget, for two boxes at once."""
    same = ((a in CHECKED_FORMS) == (a2 in CHECKED_FORMS)) and ((b in CHECKED_FORMS) == (b2 in CHECKED_FORMS))
    # Given a gold `Name <a> Done <b>` and a page that writes each box in another form
    gold = f"Name {a} Done {b}"
    page = f"Name {a2} Done {b2}"
    # When the four text tests run; Then the verdict follows the states
    for params in _test_kinds(gold, k):
        with witness_check(locals()):
            assert passes(params, _page_for(params, page)) is same, (gold, page, k, type(params).__name__)


@given(st.sampled_from(TICKS), st.sampled_from(CROSSES), st.sampled_from(["☒", "☑", "🗹", "[x]", "⬛", "▣"]))
def test_a_tick_and_a_cross_are_each_their_own_symbol_and_no_box(tick, cross, neutral):
    """A text test for `✓` (or `✔`, `✅`) fails on `✗` (or `✘ ✕ ✖ ☓ ❌`) and the other way round, and fails on
    `☒` and its other checked forms (both ways), at every budget; each passes on itself. Equality of the
    boxes and marks is a partition: ✓, ✗ and the checked box are three classes.
    Why it matters for a score: a yes-mark and a no-mark are opposite answers, and a bare mark is not a form
    control: exact equality must be symmetric and transitive."""
    for k in (0, 1, 3):
        for gold, page in (
            (tick, cross),
            (cross, tick),
            (tick, neutral),
            (neutral, tick),
            (cross, neutral),
            (neutral, cross),
        ):
            for params in _test_kinds(f"Q {gold} Done", k):
                with witness_check(locals()):
                    assert not passes(params, _page_for(params, f"Q {page} Done")), (gold, page, k)
        for same in (tick, cross):
            for params in _test_kinds(f"Q {same} Done", k):
                with witness_check(locals()):
                    assert passes(params, _page_for(params, f"Q {same} Done")), (same, k)


NOT_BOXES = [
    "a[x]",
    "f[X]",
    "m[i][j]",
    "a = []",
    "n += [ ]",
    "2 × 3",
    "5×3",
    "3 x 4",
    "box x",
    "Xerox",
    "√2",
    "x = 2",
]


@pytest.mark.parametrize("text", NOT_BOXES)
def test_code_a_product_a_variable_and_a_root_are_never_read_as_a_box(text):
    """A bracket glued to a word or after an operator (`a[x]`, `f[X]`, `a = []`), a `×` between two
    operands or
    an `x` inside a word, and a `√` with an operand are text, not a box: a test for the text passes on it and
    fails on the same text with a box in its place, in every text test.
    Why it matters for a score: code and maths are not forms; reading them as boxes would make `a[x]` pass for
    `a☒` and fail for itself."""
    box = (
        text.replace("[x]", "☒")
        .replace("[X]", "☒")
        .replace("[i]", "☒")
        .replace("[ ]", "☐")
        .replace("[]", "☐")
    )
    box = (
        box.replace("×", "☒")
        .replace("√", "☒")
        .replace(" x ", " ☒ ")
        .replace("box x", "box ☒")
        .replace("Xerox", "☒erox")
    )
    box = box.replace("3x4", "☒").replace("x = 2", "☒ = 2")
    assume(box != text)
    for params in _test_kinds(text, 0):
        with witness_check(locals()):
            assert passes(params, _page_for(params, text)), (text, type(params).__name__)
        with witness_check(locals()):
            assert not passes(params, _page_for(params, box)), (text, box, type(params).__name__)


BULLETS = ["• ", "- ", "* ", "▪ ", "", "◦ ", "■ ", "◼ "]


@given(
    st.sampled_from(["■ ", "▪ ", "■", "◼ "]),
    st.sampled_from(BULLETS),
    st.sampled_from(["<p>{}</p>", "<ul><li>{}</li></ul>"]),
    WORDS,
    WORDS,
)
def test_a_square_that_opens_a_list_item_is_a_bullet_and_any_bullet_or_none_will_do(
    gold_bullet, bullet, wrap, w1, w2
):
    """A text test whose gold opens with ■, ◼ or ▪ before a label passes on a page whose line opens with any
    bullet (`•`, `-`, `*`, `▪`, `■`) in a paragraph, and on a list item, which draws a bullet of its own
    outside its content (one it also prints is a second, free one); on a paragraph line with no bullet it
    costs one edit, as any bullet a claim writes does; the same square after a label in a line that has
    another box is a box.
    Why it matters for a score: a list drawn with ■ is a list; its bullet is no answer to be given
    back, and no
    box to be ticked."""
    # Given a gold that opens with a square and a label, and a page whose line opens another way
    label = f"{w1} {w2}"
    text = f"{gold_bullet}{label}"
    page = wrap.format(f"{bullet}{label}")
    # When the present and the order tests run; Then they pass (one edit where the line has no bullet)
    if wrap.startswith("<p>") and not bullet:
        assert not passes(schema.Present(schema.Text(text, 0)), page), (text, page)
        assert passes(schema.Present(schema.Text(text, 1)), page), (text, page)
        return
    assert passes(schema.Present(schema.Text(text, 0)), page), (text, page)
    assert passes(text_claims.Order(text, "zzzz", 0), page + "<p>zzzz</p>"), (text, page)
    # And a square in a form line is a box: it is not the bullet for another box's state
    assert not passes(schema.Present(schema.Text(f"■ {label} ☐ No", 0)), f"<p>{label} ☒ No</p>")


@given(st.sampled_from(["X", "×"]), st.sampled_from(["☒", "☑", "[x]"]), st.integers(0, 2))
def test_a_lone_x_or_cross_is_never_a_box(mark, box, k):
    """A lone `X` or `×` is a letter or an operator, never a box: a gold with a checked box is not met by a
    page that writes the mark in its place, a gold with the mark is not met by a box, and each is met by
    itself; nor is a box met by a letter in a word or by a product.
    Why it matters for a score: exact equality is symmetric; a one-way reading of X as a box made it
    one-sided (spec gap C7)."""
    for params in _test_kinds(f"Name {box} Done", k):
        with witness_check(locals()):
            assert not passes(params, _page_for(params, f"Name {mark} Done")), (mark, box, k)
        with witness_check(locals()):
            assert not passes(params, _page_for(params, "Name 2 × 3"))
        with witness_check(locals()):
            assert not passes(params, _page_for(params, f"Name {mark}erox Done"))
    for params in _test_kinds(f"Name {mark} Done", k):
        with witness_check(locals()):
            assert passes(params, _page_for(params, f"Name {mark} Done"))
        with witness_check(locals()):
            assert not passes(params, _page_for(params, f"Name {box} Done"))


@given(WORDS, st.sampled_from(["(1)", "(2)", "(12)", "(a)", "*", "[3]"]), st.integers(0, 2))
def test_a_bracketed_footnote_mark_after_a_space_reads_as_the_one_glued_to_its_word(word, mark, k):
    """A text test for `<word> (2)` passes on a page that writes the mark in `<sup>` after a space,
    glued to the
    word, or not raised at all, and passes the same on all three.
    Why it matters for a score: `pas<sup>(2)</sup>` passed and `pas <sup>(2)</sup>` did not; the
    blank before a
    superscript is typesetting, not text."""
    # Given a gold with a call mark; When the page writes it in three ways; Then the three give one verdict
    gold = f"Q {word} {mark}"
    pages = [
        f"<p>Q {word}<sup>{mark}</sup></p>",
        f"<p>Q {word} <sup>{mark}</sup></p>",
        f"<p>Q {word} {mark}</p>",
    ]
    verdicts = {passes(schema.Present(schema.Text(gold, k)), p) for p in pages}
    assert verdicts == {True}, (gold, pages)
    # And a gold with the mark and another word is not found without it
    assert not passes(schema.Present(schema.Text(f"{gold} other", k)), pages[1])




STRIKES = ["<s>{}</s>", "<strike>{}</strike>", "<del>{}</del>"]
WORDS = st.lists(
    st.sampled_from(["total", "due", "Ann", "Lee", "40", "12.5", "USD", "by", "Monday", "kg"]),
    min_size=2,
    max_size=6,
)
JUNK = st.sampled_from(
    [
        "extra words",
        "40",
        "Ann Lee",
        "1 2",
        "x y9",
        "x y z",
        "a long crossed out correction of twenty-one letters",
    ]
)


def struck_at(words: list[str], at: int, junk: str, tag: str) -> str:
    words = list(words)
    words.insert(at, tag.format(junk))
    return " ".join(words)


@given(WORDS, JUNK, st.integers(0, 6), st.sampled_from(STRIKES))
def test_inserting_struck_text_anywhere_never_turns_a_text_pass_into_a_fail(words, junk, at, tag):
    """A text, order, repeat and table_cell test passes on a page after struck-through text of any
    length (the either-reading
    law: the page is read as printed and without its struck text; no word or character cap) is
    written at any place in it
    (`<s>`, `<strike>`, `<del>`), whenever it passed before; an absent test is the negation of present.
    Why it matters for a score: text a page crosses out is a correction, not content; a system that keeps it
    is not told it invented the words."""
    text = " ".join(words)
    at = min(at, len(words))
    page = struck_at(words, at, junk, tag)
    for html in (f"<p>{text}</p>", f"<table><tr><td>{text}</td></tr></table>"):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(text, 0)), html)
    for html in (f"<p>{page}</p>", f"<table><tr><td>{page}</td></tr></table>"):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(text, 0)), html), html
    assert passes(table_cells.TableCell(text, {}, 0), f"<table><tr><td>{page}</td></tr></table>"), page
    # the strike overlay spelling (U+0336 after each letter), in the plain `<p>text</p>` shape the
    # reader reads on a fast path
    drawn = "".join(c + "\u0336" for c in junk)
    drawn_page = " ".join(words[:at] + [drawn] + words[at:])
    assert passes(schema.Present(schema.Text(text, 0)), f"<p>{drawn_page}</p>"), drawn_page
    half = max(1, len(words) // 2)
    first, second = " ".join(words[:half]), " ".join(words[half:])
    if first != second:
        assert passes(
            text_claims.Order(first, second, 0),
            f"<p>{first}</p><p>{struck_at(words[half:], 0, junk, tag)}</p>",
        )
    absent = schema.Absent(schema.Text("zz qq " + text, 0))
    assert not passes(absent, f"<p>{tag.format('zz qq')} {text}</p>")  # absent is the negation of present
    if len(words) == 2:
        once = repeat.Repeat(schema.Text(text, 0), 1)
        assert passes(once, f"<p>{text}</p><p>{tag.format(text)}</p>")


TERMS = st.lists(
    st.sampled_from(["a", "b", "x_1", "y^2", "c", "n", "\\alpha", "k"]), min_size=2, max_size=4, unique=True
)


@given(WORDS, JUNK, st.integers(0, 6), st.sampled_from(STRIKES))
def test_an_absent_text_is_found_in_either_reading_of_a_struck_page(words, junk, at, tag):
    """An `absent` test of a text fails on a page that holds the text in either reading: written
    outright, written
    with struck words anywhere in it (the reading without them holds the text), or written only
    struck (the struck text
    is on the page); and it holds on a page that holds the text in neither.
    Why it matters for a score: a forbidden reading a page prints, even crossed out, is printed:
    struck text is optional for a
    positive claim, never a way out of a forbidden one."""
    text = " ".join(words)
    # Note: an absent test also excludes near copies (a quarter of its length in edits), so the lead the
    # holding pages lack is longer than that budget (more than a third of the text)
    lead = "zz qq " * (len(text) // 9 + 2)
    gold = schema.Absent(schema.Text(lead + text, 0))
    at = min(at, len(words))
    for html in (
        f"<p>{lead}{text}</p>",
        f"<p>{lead}{struck_at(words, at, junk, tag)}</p>",
        f"<p>{tag.format(lead + text)}</p>",
        f"<table><tr><td>{tag.format(lead + text)}</td></tr></table>",
    ):
        with witness_check(locals()):
            assert not passes(gold, html), html
    for html in (f"<p>{text}</p>", f"<p>{tag.format('other words')} {text}</p>", "<p>nothing of it</p>"):
        with witness_check(locals()):
            assert passes(gold, html), html




DRAWN = [
    '<input type="checkbox"/>',
    '<input type="checkbox" checked/>',
    '<img alt="mark">',
    "<checked></checked>",
    "<unchecked></unchecked>",
    "<math><mi>x</mi></math>",
]


@given(
    WORDS,
    st.sampled_from(["extra", "40", "Ann", "x9"]),
    st.integers(0, 6),
    st.sampled_from(STRIKES),
    st.sampled_from(DRAWN),
    st.booleans(),
)
def test_a_box_image_or_formula_inside_struck_text_is_dropped_with_it(words, junk, at, tag, drawn, first):
    """A struck run of any length that holds a checkbox, an input, an image or a formula is read like
    any struck run: a present test of the text around it passes whenever it passed without the run, and an
    absent test of the struck words fails, as it does for a run without the box; scoring the page
    never raises.
    Why it matters for a score: a crossed-out form entry often holds a box; a page that writes one must be
    graded, not failed for a scorer error."""
    text = " ".join(words)
    at = min(at, len(words))
    inner = f"{drawn} {junk}" if first else f"{junk} {drawn}"
    page = struck_at(words, at, inner, tag)
    for html in (f"<p>{page}</p>", f"<table><tr><td>{page}</td></tr></table>", f"<ul><li>{page}</li></ul>"):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(text, 0)), html), html
        with witness_check(locals()):
            assert passes(table_cells.TableCell(text, {}, 0), f"<table><tr><td>{page}</td></tr></table>"), (
                page
            )
    absent = schema.Absent(schema.Text("zz", 0))
    assert not passes(
        absent, f"<p>{tag.format(drawn + ' zz')} {text}</p>"
    )  # absent is the negation of present


def text_test(s: str, max_diffs: int = 0) -> schema.Present:
    return schema.Present(schema.Text(s, max_diffs))


def reads(gold: str, page: str, max_diffs: int = 0) -> bool:
    """Whether a text test of `gold` passes on a page whose one paragraph is `page`."""
    return passes(text_test(gold, max_diffs), f"<p>{escaped(page)}</p>")


NUMBERS = ["1,240", "12", "7.5", "3,000.25"]

SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"


def cell_test(cell, relations=None, max_diffs=0, headings=(), section=None, row_groups=()):
    return table_cells.TableCell(
        cell, relations or {}, max_diffs, tuple(headings), section, tuple(row_groups)
    )


def cell_passes(params, page: str) -> bool:
    return passes(params, page)


def rows_html(rows: list[list[str]]) -> str:
    """A table from rows of ready-made cell tags."""
    return "<table>" + "".join(f"<tr>{''.join(r)}</tr>" for r in rows) + "</table>"


def td(text: str, **attrs) -> str:
    return f"<td{''.join(f' {k}={v}' for k, v in attrs.items())}>{escaped(text)}</td>"


def _on_every_claim(gold: str, inner: str) -> bool | None:
    """The verdict of `gold` on a page that holds `inner`, for a present claim, an order claim (`gold`, then a
    word that follows it), a repeat claim of one copy and a table cell: True when all four pass,
    False when all
    four fail, None when they disagree (the relation then fails: present, order, repeat and
    table_cell read one
    page the same way)."""
    verdicts = [
        passes(text_test(gold), f"<p>{inner}</p>"),
        passes(text_claims.Order(gold, "Zed", 0), f"<p>{inner}</p><p>Zed</p>"),
        passes(repeat_runner.Repeat(schema.Text(gold, 0), 1), f"<p>{inner}</p>"),
        cell_passes(cell_test(gold), f"<table><tr><td>{inner}</td></tr></table>"),
    ]
    return verdicts[0] if len(set(verdicts)) == 1 else None


def _set_off_run_is_a_token(gold: str, page: str, run: str, cells: bool = True) -> None:
    """Law ("A superscript run is an optional mark only when glued to the end of a word"): a raised run set
    off
    from its word by a blank is its own token, not an optional footnote mark. No claim passes the page at no
    edit; a present claim passes it with edits to spend for the run's characters."""
    if cells:
        with witness_check(locals()):
            assert _on_every_claim(gold, page) is False, (run, page)
    else:
        assert not passes(text_test(gold), f"<p>{page}</p>"), (run, page)
    assert passes(text_test(gold, len(run) + 2), f"<p>{page}</p>"), (run, page)




def test_a_raised_digit_is_the_gold_plain_digit_in_that_place():
    """When the gold has a plain digit by itself (`a. 2 Au`, `1 Surat`), the output's raised digit
    in that place
    reads as that digit: it passes on `<sup>2</sup>`, `$^{2}$` and `²`, a raised digit that is another digit
    fails, and a raised digit set off by a blank that the gold does not write (`a. Au` with `<sup>2</sup>`)
    is a token of its own
    (laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word),
    no free mark;
    the same after a
    standalone word and a blank (`Name 1` meets `Name <sup>1</sup>`; `Name 12` does not).
    Why it matters for a score: a verse or note number the page prints raised (`<sup>1</sup> Surat`) is the
    number the gold writes; deleting it as a footnote mark made the line fail on every system."""
    for d in string.digits:
        other = str((int(d) + 1) % 10)
        for gold, lead in [(f"a. {d} Au", "a. "), (f"{d} Au", "")]:
            raised = [f"<sup>{d}</sup>", f"$^{{{d}}}$", SUPERSCRIPTS[int(d)]]
            for form in raised:
                with witness_check(locals()):
                    assert passes(text_test(gold), f"<p>{lead}{form} Au</p>"), (gold, form)
            with witness_check(locals()):
                assert not passes(text_test(gold), f"<p>{lead}<sup>{other}</sup> Au</p>"), (gold, other)
            with witness_check(locals()):
                # (laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word: set
                # off by
                # a blank the run is a token of its own, no free mark: the text of
                # the page that the gold without it lacks)
                # (only inside the text: before the claim's first word it is outside the window)
                held = passes(text_test(gold.replace(f"{d} ", "")), f"<p>{lead}<sup>{d}</sup> Au</p>")
                assert held is (not lead), gold
        # And after a hyphen (`iMyc-2`)
        with witness_check(locals()):
            assert passes(text_test(f"iMyc-{d}"), f"<p>iMyc-<sup>{d}</sup></p>"), d
        with witness_check(locals()):
            assert not passes(text_test(f"iMyc-{d}"), f"<p>iMyc-<sup>{other}</sup></p>"), d
        # And after a standalone word and a blank (`Name 1`)
        for form in (f"<sup>{d}</sup>", f"$^{{{d}}}$", SUPERSCRIPTS[int(d)]):
            with witness_check(locals()):
                assert passes(text_test(f"Name {d}"), f"<p>Name {form}</p>"), (d, form)
        with witness_check(locals()):
            assert not passes(text_test(f"Name {d}"), f"<p>Name <sup>{other}</sup></p>"), d
        with witness_check(locals()):
            assert not passes(text_test(f"Name {d}2"), f"<p>Name <sup>{d}</sup></p>"), d
        with witness_check(locals()):
            assert passes(text_test("Name"), f"<p>Name <sup>{d}</sup></p>"), d


def test_a_raised_run_has_two_readings_as_a_mark_and_as_text_whatever_its_length():
    """A raised run (`<sup>`) glued to the end of a word is read as a footnote mark (removed) and as page
    text; a positive claim passes on either, so `Smith and Jones` is found in `Smith<sup>wrong text</sup> and
    Jones`, at any length, one word or several; set off by a blank it is its own token (law heading "A raised
    run is an optional mark only when glued to the end of a word"), found at an edit, not free, e.g. in
    `Smith <sup>wrong text</sup> and Jones` and `apples on the <sup>Dr Ju</sup> ninth of`,
    after a struck
    run or not (an interlined correction is one case of it). Present, order, repeat and table_cell read it the
    same.
    Why it matters for a score: the old cliff at 3 characters (12 after a struck run) scored a mark of 4
    characters as invented text; the claim passes on the reading that suits it."""
    gold = "Smith and Jones"
    for mark in [
        "1",
        "a",
        "12",
        "ab",
        "abc",
        "*",
        "\u2020",
        "\u2020\u2020",
        "\u2020\u2020\u2020",
        "A.B",
        "iv",
        "a b",
    ]:
        for page in (f"Smith<sup>{mark}</sup> and Jones", f"Smith and<sup>{mark}</sup> Jones"):
            with witness_check(locals()):
                assert _on_every_claim(gold, page) is True, (mark, page)
        if mark.isdigit():  # (:611, :1022: a set-off digit run is the plain page's digit, nothing else)
            page = f"Smith <sup>{mark}</sup> and Jones"
            with witness_check(locals()):
                assert _on_every_claim(gold, page) == _on_every_claim(gold, f"Smith {mark} and Jones"), mark
        elif any(c.isalnum() for c in mark):
            _set_off_run_is_a_token(gold, f"Smith <sup>{mark}</sup> and Jones", mark)
        else:  # (a bare symbol mark, `*` or a dagger, set off is a token of its own: :1022, ask 21)
            with witness_check(locals()):
                assert _on_every_claim(gold, f"Smith <sup>{mark}</sup> and Jones") is False, mark
    long_runs = [
        "wrong text",
        "Dr Ju",
        "abcd",
        "wordy",
        "abcdefghij",
        "two words",
        "Dr. Ju",
        "wrong",
        "abcdefghijklm",
        "ABCD",
        "note one",
    ]
    for run in long_runs:
        with witness_check(locals()):
            assert _on_every_claim(gold, f"Smith<sup>{run}</sup> and Jones") is True, run
        for page in (f"Smith <sup>{run}</sup> and Jones", f"Smith and <sup>{run}</sup>Jones"):
            _set_off_run_is_a_token(gold, page, run)
    # (inside a longer text: present, not a whole cell; the run set off by blanks is a token, found at an
    # edit per the law, the same run glued to its word is free)
    _set_off_run_is_a_token(
        "apples on the ninth of",
        "crates of apples on the <sup>Dr Ju</sup> ninth of March",
        "Dr Ju",
        cells=False,
    )
    assert passes(
        text_test("apples on the ninth of"), "<p>crates of apples on the<sup>Dr Ju</sup> ninth of March</p>"
    )
    # an interlined correction: one raised word of at most 12 characters directly after a struck run
    gold = "this little entry"
    for word in ("tiny", "t", "smaller", "abcdefghijkl", "x" * 12, "Tiny"):
        for page in (
            f"this <del>little</del><sup>{word}</sup> entry",
            f"this <strike>little</strike><sup>{word}</sup> entry",
        ):
            with witness_check(locals()):
                assert _on_every_claim(gold, page) is True, (word, page)
        # (set off from the struck run by a blank, the raised word is its own token: law heading "A raised run
        # is an optional mark only when glued to the end of a word")
        _set_off_run_is_a_token(gold, f"this <s>little</s> <sup>{word}</sup> entry", word)
    for word in ("a" * 13, "two words", "tiny one", "abcdefghijklmn"):
        with witness_check(locals()):
            assert _on_every_claim(gold, f"this <del>little</del><sup>{word}</sup> entry") is True, word
        _set_off_run_is_a_token(gold, f"this <s>little</s> <sup>{word}</sup> entry", word)
    # not after a struck run, the same word set off by blanks is a token too, found at an edit; glued to its
    # word it is a mark (removed) and as text
    for word in ("tiny", "smaller", "abcdefghijkl"):
        _set_off_run_is_a_token(gold, f"this little <sup>{word}</sup> entry", word)
        with witness_check(locals()):
            assert _on_every_claim(gold, f"this little<sup>{word}</sup> entry") is True, word
        # (the struck word and a word between it and the raised one are in the way: no reading has the gold)
        with witness_check(locals()):
            assert _on_every_claim(gold, f"this <del>little</del> and <sup>{word}</sup> entry") is False, word






CARET_GOLDS = ["e^x", "e^-x", "e^2 ab", "m^-1", "x^y", "n^ab", "a^2", "2^-x", "t^12 s"]


def _caret_insertions(gold: str) -> list[str]:
    """The gold with a letter or a digit put at every place inside its caret exponent or right after the caret
    (`e^-x`: `e^q-x`, `e^-qx`, `e^-xq`, and with `7`)."""
    caret = gold.index("^")
    end = caret + 1
    while end < len(gold) and gold[end] not in " ":
        end += 1
    # (a raised digit put before the sign, `e^7-x`, is the glyph `e⁷-x`: a footnote mark glued to a
    # word and a hyphen, free,
    # as `x²-y` is; only a letter, a `<sup>` run, makes the run text there)
    return [
        gold[:i] + ch + gold[i:]
        for ch in "q7"
        for i in range(caret + 1, end + 1)
        if not (ch == "7" and i == caret + 1 and gold[i : i + 1] == "-")
    ]


PROSE_WORDS = ["d'Avaray", "Smith", "the comte", "Louis", "Kodak"]

MARK_FORMS = ["⁵", "<sup>5</sup>", "<sup>a</sup>", "^5", "<sup>†</sup>"]

RAISED_HOSTS = ["Quartile", "Total", "Nutrient Quartile"]

RAISED_GOLDS = ["2", "23", "e", "ab", "e2", "x9"]  # a plain run of digits, of letters, of both

RAISED_EXTRAS = [
    ("7{g}", "a digit before"),
    ("{g}7", "a digit after"),
    ("q{g}", "a letter before"),
    ("{g}q", "a letter after"),
]


def _raised(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{html}</p>")




def test_a_footnote_mark_glued_to_a_word_before_a_dash_or_hyphen_is_free():
    """A gold `Smith-who` is found, at budget 0, in `Smith⁵—who`, `Smith<sup>a</sup>-who` and the
    like: a raised run between a
    prose word and a dash or hyphen is a footnote mark, free; only an exponent sign after a
    one-letter base (`e^-x`) makes
    the run text.
    Why it matters for a score: the footnote-mark law holds before punctuation; a mark before a
    dash cost an edit once."""
    for word in PROSE_WORDS:
        for join in ("—", "–", "-"):
            gold = f"{word}{join}who"
            for mark in MARK_FORMS:
                page = f"{word}{mark}{join}who"
                with witness_check(locals()):
                    assert passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>"), (
                        gold,
                        page,
                    )
    # the exponent reading stays: a raised run glued between a one-letter base and a sign is text
    assert not _nc_present("e^-x", para("e^q-x"))
    assert _nc_present("e^-x", para("e^7-x")) and _nc_present(
        "x-y", para("x²-y")
    )  # a glyph digit run is a mark


def test_a_cell_gold_with_plain_footnote_marks_is_met_by_a_raised_run_of_the_same_marks():
    """A cell gold `178.3**` is found, at budget 0, in `178.3<sup>***</sup>` and `178.3
    <sup>**</sup>`: plain marks glued to a
    number are marks (present-text.md), met by a raised run of the same mark that is at least as
    long, whole; a gold whose own
    run is raised keeps the whole-run law (`x²` is not found in `x²³`).
    Why it matters for a score: the raised-run law (`raised-run-whole`) is for a raised gold; a cell
    `178.3**` read against
    `178.3<sup>***</sup>` is the number and its marks, not a run cut short."""
    for number_text in ("178.3", "701.4", "9"):
        for mark in "*†‡§¶":
            for have in (1, 2, 3):
                for page_len in range(have, 4):
                    gold, page = number_text + mark * have, f"{number_text}<sup>{mark * page_len}</sup>"
                    with witness_check(locals()):
                        assert _nc_cell(gold, page), (gold, page)
                    # (with an edit to spend, on another word: the search that takes edits reads the
                    # run the same way)
                    with witness_check(locals()):
                        assert _nc_cell(f"cats {gold}", f"cuts {page}", 1), (gold, page)
    for gold, page in (
        ("x²", "x²³"),
        ("x^2", "x^23"),
        ("x2", "x<sup>23</sup>"),
        ("x²", "x<sup>23</sup>"),
        ("e^x", "e^qx"),
        ("e^2 ab", "e^q2 ab"),
        ("x²", "x^2x"),
    ):
        with witness_check(locals()):
            assert not _nc_present(gold, para(page)), (gold, page)
        with witness_check(locals()):
            assert not _nc_present(f"cats {gold}", para(f"cuts {page}"), 1), (gold, page)


def test_a_plain_gold_run_meets_a_raised_run_only_whole_and_plain_marks_meet_part_of_one():
    """A gold of plain digits or letters (`Quartile2`) is found in the page that writes the same run raised
    (`Quartile<sup>2</sup>`) or plain, and not in a page whose raised run holds more than it
    (`Quartile<sup>e2</sup>`, `<sup>72</sup>`,
    `<sup>2q</sup>`): the raised run is whole. A gold of plain footnote marks (1 to 3 of `† ‡ * § ¶`
    glued to a number in a
    cell) meets a raised run of marks that is as long or longer (`178.3**` in `178.3<sup>***</sup>`).
    Why it matters for a score: a raised run is one atom (`raised-run-whole`); only a mark is free
    to meet part of one, as a
    footnote mark is free to leave out."""
    for host in RAISED_HOSTS:
        for g in RAISED_GOLDS:
            gold = f"{host}{g}"
            with witness_check(locals()):
                assert _raised(gold, f"{host}<sup>{g}</sup>"), (gold, "raised equal")
            with witness_check(locals()):
                assert _raised(gold, gold), (gold, "plain equal")
            for form, why in RAISED_EXTRAS:
                page = f"{host}<sup>{form.format(g=g)}</sup>"
                with witness_check(locals()):
                    assert not _raised(gold, page), (gold, page, why)
    for number_text in ("178.3", "701.4"):
        for marks in ("*", "**", "†††"):
            with witness_check(locals()):
                assert _nc_cell(number_text + marks, f"{number_text}<sup>{marks}</sup>"), marks
            with witness_check(locals()):
                assert _nc_cell(number_text + marks[:1], f"{number_text}<sup>{marks}</sup>"), marks


STRUCK_FORMS = [
    "<s>x</s>",
    "<del>x</del>",
    "<strike>x</strike>",
    "x\u0336",
    '<span style="text-decoration:line-through">x</span>',
    '<span style="color:red; text-decoration-line: underline line-through">x</span>',
    '<b style="text-decoration: line-through">x</b>',
]

CARETS = [("10", "2"), ("x", "4"), ("m", "-1"), ("kg/m", "2"), ("s", "-2"), ("E", "3"), ("a", "n")]

TYPED = ["x^2", "m^-1", "10^2", "x^{n+1}", "a^b", "(a+b)^2"]




@pytest.mark.explain
@given(st.sampled_from(CARETS), st.sampled_from(["{}", "the value is {} here"]))
def test_a_superscript_written_as_a_caret_a_sup_or_a_unicode_glyph_never_flips_a_verdict(pair, context):
    """A power written as `base^exp`, as `base<sup>exp</sup>` or with Unicode superscripts is one syntax: a
    `present` text test whose gold is a caret or a glyph form is found in a page that writes any of
    the three, and a page
    that writes another exponent fails each.
    Why it matters for a score: a typed caret is a superscript; grading them differently is unfair (law
    `caret-is-superscript`)."""
    base, exp = pair
    gold_forms = [f"{base}^{exp}", f"{base}{exp.translate(SUPERSCRIPTS)}"]
    pages = [*gold_forms, f"{base}<sup>{exp}</sup>"]
    other = f"{base}<sup>7</sup>"

    def found(gold, page):
        return text_claims.found(schema.Text(gold, 0), views.html(f"<p>{context.format(page)}</p>"))[0]

    for gold in gold_forms:
        for page in pages:
            with witness_check(locals()):
                assert found(gold, page), (gold, page)
        with witness_check(locals()):
            assert not found(gold, other), (gold, other)

    assert not _says_what_it_recorded(
        [
            "text-caret-open-dollar-price",
            "text-caret-other",
            "text-raised-longer-caret",
            "text-raised-longer-caret-edit",
            "text-raised-shorter-caret",
            "text-raised-word-edge-caret",
        ]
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
    `x<sup>23</sup>`, `x^23` or `x^2x`).
    Why it matters for a score: the exponent is part of the value (P9 whole expressions, P22); a longer run
    is another power."""
    glyphs = str.maketrans(
        "0123456789-n", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b\u207f"
    )

    def forms(exp):
        return [f"{base}^{exp}", f"{base}<sup>{exp}</sup>", f"{base}{exp.translate(glyphs)}"]

    def found(gold, page):
        return text_claims.found(schema.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]

    for gold in (forms(gold_exp)[0], forms(gold_exp)[2]):
        for page in forms(page_exp):
            with witness_check(locals()):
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
                with witness_check(locals()):
                    assert not text_claims.found(schema.Text(gold, budget), views.html(f"<p>{page}</p>"))[
                        0
                    ], (gold, page, budget)
    # a footnote letter the gold copies glued to its word (`bOne`) is found in `<sup>b</sup>One`
    # (law heading "A superscript run is an optional mark only when glued to the end of a word": a blank
    # beside a
    # raised run set off from its word is a real blank, so the spaced gold `b One` is one edit from the page)
    assert found(f"b{base}", f"<sup>b</sup>{base}") and not found(f"b {base}", f"<sup>b</sup>{base}")
    assert text_claims.found(schema.Text(f"b {base}", 1), views.html(f"<p><sup>b</sup>{base}</p>"))[0]


@given(
    st.sampled_from(["x", "m", "kg/m"]), st.sampled_from(["2", "3", "-1"]), st.sampled_from(["y", "s", "xy"])
)
def test_a_raised_run_is_a_letter_at_a_word_edge(base, exp, tail):
    """A raised run (caret, `<sup>` or Unicode superscripts) behaves as a letter at a word edge: where a gold
    word is not found in the page's longer word (`cat` in `cats`), a gold `base^exp` is not found in the same
    power with a letter glued after it (`x²y`), and is found with a blank or a full stop after it.
    Why it matters for a score: one rule for word edges, whatever the characters at the edge."""
    glyphs = str.maketrans(
        "0123456789-", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b"
    )
    assert not text_claims.found(schema.Text("cat", 0), views.html("<p>cats</p>"))[0]
    gold = f"{base}{exp.translate(glyphs)}"
    for form in (f"{base}^{exp}", f"{base}<sup>{exp}</sup>", gold):

        def found(page):
            return text_claims.found(schema.Text(gold, 0), views.html(f"<p>{page}</p>"))[0]

        with witness_check(locals()):
            assert not found(form + tail), (gold, form, tail)
        with witness_check(locals()):
            assert found(f"{form} {tail}") and found(f"{form}."), (gold, form, tail)




@given(st.sampled_from(TYPED), st.data())
def test_a_caret_exponent_is_read_across_inline_markup(typed, data):
    """A gold that writes a caret exponent is found in a page that writes the same characters with
    any stretch of
    them in `<b>`: the exponent is read on the line's text, as its words are.
    Why it matters for a score: where a model puts its markup is no part of what the page writes."""
    a = data.draw(st.integers(0, len(typed)))
    b = data.draw(st.integers(a, len(typed)))
    page = f"{typed[:a]}<b>{typed[a:b]}</b>{typed[b:]}"
    assert text_claims.found(schema.Text(typed, 0), views.html(f"<p>{page}</p>"))[0], page






@given(
    st.integers(1, 3),
    st.integers(1, 2),
    st.sampled_from(["<p>{}</p>", "<li>{}</li>", "<table><tr><td>{}</td></tr></table>"]),
)
def test_a_repeat_count_is_the_count_of_either_reading_of_struck_text(plain, struck, shape):
    """A repeat claim passes with the count of the page as written (struck copies counted) and with
    the count of the
    page without its struck copies, and fails with another count.
    Why it matters for a score: struck text is optional, so both counts are the page's."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp

    body = "".join(shape.format("Ann Lee") for _ in range(plain)) + "".join(
        shape.format("<s>Ann Lee</s>") for _ in range(struck)
    )
    if "<li>" in shape:
        body = f"<ul>{body}</ul>"
    page = views.html(body)
    holds = lambda n: rp.repeat(rp.Repeat(schema.Text("Ann Lee", 0), n), page)[0]
    assert holds(plain) and holds(plain + struck) and not holds(plain + struck + 1)


@given(st.integers(2, 4), st.sampled_from(["\u2217", "\u2020", "\u2021", "*"]))
def test_a_footnote_mark_glyph_adds_no_copy_to_a_repeat_count(copies, glyph):
    """A repeat claim of the number of copies the page prints passes, and one more fails, whatever glyph the
    footnote mark is written with (the marks reading of a repeat treats a raised `\u2217`, `\u2020`,
    `\u2021` or `*` as a footnote mark, and the
    page read with its marks out must place its windows on the page's own tokens).
    Why it matters for a score: a mark is free; it cannot add a copy to every count of the page."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp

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
    holds = lambda n: rp.repeat(rp.Repeat(schema.Text("Wells score", 0), n), page)[0]
    assert holds(copies) and not holds(copies + 1)


@given(st.sampled_from(["[83]", "[21]", "[7]"]))
def test_a_page_read_without_its_marks_places_no_window_off_the_page_text(mark):
    """The count of a number held once in a cell is one, whatever math and marks the paragraphs
    before it carry
    (a window the marks-out reading finds where its letters are not those of the page's tokens is no
    copy).
    Why it matters for a score: the extra reading may only re-find copies the page has."""
    from omni_parse_bench.scorers.unit_tests import repeat as rp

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
    assert rp.repeat(rp.Repeat(schema.Number("0.067"), 1), page)[0]


ANCHORS = st.sampled_from([("a b*", "c"), ("Mean (SD)*", "d"), ("Table 3*", "e"), ("x y†", "z")])


def region(text: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(text, 0)), page)


def present(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>")


FIRSTS = st.sampled_from(["alpha", "Total", "see", "Smith"])

SECONDS = st.sampled_from(["beta", "due", "table", "Jones"])

MARKS = st.sampled_from([" ¹", " <sup>1</sup>", "¹ "])


@given(ANCHORS, st.booleans())
def test_a_text_that_writes_a_mark_is_found_as_printed(anchor, tailed):
    """A text test whose string writes a mark itself (`a b* c`, `Mean (SD)*`) passes the page
    that prints the string as written, whether a word follows the mark or not.
    Why it matters for a score: a text is located by its characters; a mark in it is text the page
    prints, and the test is not lost to it."""
    start, word = anchor
    text = f"{start} {word}" if tailed else start
    assert region(text, f"<p>{text}</p><p>END</p>"), text
    assert region(text, f"<p>{text}</p><p>END</p><p>more</p>"), text


@given(ANCHORS, st.integers(0, 1))
def test_a_text_with_a_mark_is_not_found_without_it(anchor, how):
    """The same test fails the page that leaves the mark out, and the page that changes a word of
    the text.
    Why it matters for a score: reading the page's marks as the text's own must not find a
    text the page does not print."""
    start, word = anchor
    text = f"{start} {word}"
    page_text = {0: text.replace(start[-1], "", 1), 1: "Q" + text}[how]
    assert not region(text, f"<p>{page_text}</p><p>END</p>"), page_text


@given(FIRSTS, SECONDS, MARKS, st.integers(0, 20))
def test_a_claim_is_found_across_a_short_run_of_raised_marks(first, second, mark, n):
    """A text test of two words passes the page that writes them with up to twenty raised marks
    glued to the first word between them, as with none; marks set off by a blank are tokens of their own, not
    found within one edit (law heading: "A raised run is an optional mark only when glued to the end of a
    word").
    Why it matters for a score: a few footnote marks never hide the text they sit in; the run of
    free cells a window takes in is
    bounded (`FREE_RUN`, 64 cells), far above any footnote list."""
    gold = f"{first} {second}"
    page = f"{first}{mark * n} {second}"
    # law: "A superscript run is an optional mark only when glued to the end of a word": a mark glued to its
    # word
    # (`alpha¹ beta`) is free; a mark set off by a blank (` ¹`, ` <sup>1</sup>`, and the second of `¹ ¹`) is a
    # token of its own, a digit of the page the claim lacks: no edit takes a number away, so it is found at no
    # edit and at none within one.
    glued = mark == "¹ " and n <= 1
    if glued or n == 0:
        assert present(gold, page), (first, n)
    else:
        assert not present(gold, page), (first, n)
        assert not passes(schema.Present(schema.Text(gold, 1)), f"<p>{page}</p>"), (first, n)


@given(FIRSTS, SECONDS, MARKS, st.integers(100, 150))
def test_a_claim_is_not_found_across_a_wall_of_raised_marks(first, second, mark, n):
    """The same test fails the page that writes a hundred or more raised marks in a row between the
    two words.
    Why it matters for a score: a window that took in any number of free cells would cost time
    without bound on a page that
    is nothing but marks; the bound is a rule, and a wall longer than it is not text the claim is
    found across."""
    # the verdict is the bound here: explain mode would re-run each failing search once per rule (30 times)
    with mock.patch.dict(os.environ):
        os.environ.pop("OPB_EXPLAIN", None)
        gold = f"{first} {second}"
        assert not present(gold, f"{first}{mark * n} {second}"), (first, n)
        if (
            n == 100
            # (the shortest wall, which hypothesis tries first: a search with an edit to spend costs far
            # more per page)
        ):
            # the search that spends edits bounds its free run by the same `FREE_RUN`, in a second
            # implementation of the bound
            assert not passes(schema.Present(schema.Text(gold, 1)), f"<p>{first}{mark * n} {second}</p>"), (
                first,
                n,
                "1 edit",
            )


def _page(p: str) -> str:
    return p if p.startswith("<") else f"<p>{p}</p>"


def _agree(pairs: list[tuple[str, str]], expected: bool) -> list:
    """The (gold, page, verdicts) of the pairs on which the claims disagree or do not give `expected`."""
    bad = []
    for gold, page in pairs:
        v = claim_verdicts(gold, _page(page))
        if set(v.values()) != {expected}:
            bad.append((gold, page, v))
    return bad


_QUOTES = [("“", "”"), ("‘", "’"), ("«", "»"), ("„", "“"), ("(", ")"), ('"', '"'), ("'", "'")]

_QUOTED = [
    (f"{a}{w}{b}", f"{a}{w}<sup>{m}</sup>{b}")
    for a, b in _QUOTES
    for w in ("Appearance", "a")
    for m in ("a", "ab", "abcd", "wrong text", "1234567890123")
]

_QUOTED_WRONG = [
    ("“Appearance”", "“Appearances<sup>a</sup>”"),
    ("“Appearance”", "“Appearanc<sup>wrong text</sup>”"),
    ("“Appearance”", "“Appearance<sup>abcd</sup>s”"),
]

_INTERLINED = [
    ("−1.61", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("-1.61", "<p><del>x</del><sup>ab</sup> -1.61</p>"),
    ("–5", "<p><del>x</del><sup>ab</sup> –5</p>"),
    ("+5", "<p><del>x</del><sup>ab</sup> +5</p>"),
    ("[25]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("[25]", "<p>foo<sup>ab</sup> [25]</p>"),
    ("”a", "”<sup>a</sup>a"),
    ("“a", "“<sup>a</sup>a"),
    ("”a", "”<sup>ab</sup>a"),
]

_INTERLINED_WRONG = [
    ("−1.62", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("[26]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("”b", "”<sup>a</sup>a"),
]

_GROUPS = [
    "Mg(OH)\u2082 x",
    "Ca(OH)\u2082 is",
    "Al\u2082(SO\u2084)\u2083 here",
    "(NH\u2084)\u2082SO\u2084 is",
    "Fe(NO\u2083)\u2083 x",
    "Ca\u2083(PO\u2084)\u2082 x",
    "pH\u2082 x",
    "CaCO\u2083 x",
]
_PLAIN = str.maketrans("\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089", "0123456789")
_LOWERED = {"\u2082": "<sub>2</sub>", "\u2083": "<sub>3</sub>", "\u2084": "<sub>4</sub>"}
_GROUP_SAME = [
    pair
    for _g in _GROUPS
    for pair in ((_g, _g.translate(_PLAIN)), (_g, "".join(_LOWERED.get(_c, _c) for _c in _g)))
]

_GROUP_WRONG = [
    ("Mg(OH)\u2082 x", "Mg(OH)3 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)\u2083 x"),
    ("Mg(OH)\u2082 x", "Mg(OH) x"),
    ("Al\u2082(SO\u2084)\u2083 here", "Al2(SO4)2 here"),
    ("Fe(NO\u2083)\u2083 x", "Fe(NO3)4 x"),
]


def test_a_raised_letter_run_before_a_closing_quote_is_a_free_mark():
    """A raised run of any length (a letter, a word, thirteen digits) glued to a word before a
    closing curly or angle
    quote (`“Appearance<sup>a</sup>”`) is a free footnote mark, as it is before `)` and a straight
    `"`, in every
    claim (the marks law: a raised run is read as printed and as a mark, no length cliff); a wrong
    word or a raised
    run that continues the word (`Appearance<sup>abcd</sup>s`) still fails.
    Why it matters for a score: the closing quote folded the raised letters into the word; a length
    limit made the
    verdict depend on how long the note is."""
    assert not _agree(_QUOTED, True)
    assert not _agree(_QUOTED_WRONG, False)




def test_a_lowered_digit_after_a_closing_bracket_reads_as_after_a_letter():
    """A lowered digit glued after `)` counts the group as it counts a letter: the gold
    `Mg(OH)\u2082 x` is found
    in `Mg(OH)2 x` and in `Mg(OH)<sub>2</sub> x`, as `pH\u2082` is in `pH2`; another digit, a lost
    digit is not it; a raised digit is it at Words only.
    Why it matters for a score: an output that wrote the plain digit of a hydroxide or sulfate group failed a
    gold with the glyph, while the same digit after a letter passed."""
    assert not _agree(_GROUP_SAME, True)
    assert not _agree(_GROUP_WRONG, False)
    # a raised digit is the same digit in another form: found at Words, and not at Cased (A6)
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import schema, text_claims

    page = views.html("<p>Mg(OH)\u00b2 x</p>")
    assert text_claims.found(schema.Text("Mg(OH)\u2082 x", 0, exact_case=False), page)[0]
    assert not text_claims.found(schema.Text("Mg(OH)\u2082 x", 0, exact_case=True), page)[0]
