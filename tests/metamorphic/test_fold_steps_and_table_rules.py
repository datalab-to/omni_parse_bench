"""Relations of the fold steps no relation checked, of table_cell's `section`, `row_groups`,
`left_heading` and
floor ratio, and of layout_kind's list-or-form-as-text rule (M126 to M137)."""

from omni_parse_bench.scorers.unit_tests import layout_format

import re
import string

from hypothesis import given, settings
from hypothesis import strategies as st

from metamorphic.common import (
    HOLDS,
    TEXT,
    answer_page,
    escaped,
    every_real_test,
    passes,
    pool_shard,
    relation,
)
from omni_parse_bench import chain
from omni_parse_bench.reading import views

from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import repeat as repeat_runner
from omni_parse_bench.scorers.unit_tests import text_claims
# ------------------------------------------------------------------------------------- fold steps


def text_test(s: str, max_diffs: int = 0) -> text_claims.Present:
    return text_claims.Present(text_claims.Text(s, max_diffs))


def reads(gold: str, page: str, max_diffs: int = 0) -> bool:
    """Whether a text test of `gold` passes on a page whose one paragraph is `page`."""
    return passes(text_test(gold, max_diffs), f"<p>{escaped(page)}</p>")


NUMBERS = ["1,240", "12", "7.5", "3,000.25"]
SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
LETTERS = st.text(string.ascii_lowercase, min_size=2, max_size=5)


@relation(
    HOLDS,
    domain="4 numbers x 10 superscript digits, a text test and a number test, the digit set apart "
    "and the digit glued",
)
def test_a_superscript_digit_after_a_digit_is_set_apart_from_it():
    """A superscript digit right after a digit is not part of the number: a text test or a number test for
    `1,240` passes on `1,240¹`, a text test for the number with the digit glued on (`1,2401`) fails on it, and
    one for the number, a space and the digit passes. [M126]
    Why it matters for a score: a footnote marker set as a superscript after a figure (`1,240¹`) must not turn
    the figure into another one (`1,2401`), nor hide the figure it follows."""
    for n in NUMBERS:
        for sup in SUPERSCRIPTS:
            digit = str(SUPERSCRIPTS.index(sup))
            page = f"{n}{sup}"
            # Given a number followed by a superscript digit; When the number is asked for; Then it is found
            assert reads(n, page), (n, sup)
            assert passes(text_claims.Present(text_claims.Number(n)), f"<p>{page}</p>"), (n, sup)
            # And the number, a space and the digit is found
            assert reads(f"{n} {digit}", page), (n, sup)
            # superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the
            # digits glued (`121`) did not read `12¹` -> they do. A grouped or decimal number
            # (`1,240`, `7.5`) is
            # still not read by the glued form (`1,2401`, `7.51`): the code keeps the figure apart
            # from the mark
            # there; a case the stated law does not cover.
            assert reads(f"{n}{digit}", page) == n.isdigit(), (n, sup)
            # And the other way: a test written with the superscript passes on the spaced page
            assert reads(page, f"{n} {digit}"), (n, sup)
            # superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the
            # glued page did not meet the superscript test -> it does for a plain digit run (see above)
            assert reads(page, f"{n}{digit}") == n.isdigit(), (n, sup)
    # And the page's words are counted so: a figure and its raised digit are two words (`5²` is `5
    # 2`), as the fold sets them apart. A
    # sentence of 14 words and `5²` written twice holds the 16-word run twice, as it does with `5
    # 2`, and not as `55` (one word)
    from omni_parse_bench.scorers.unit_tests import no_excess

    lead = " ".join(f"w{i}x" for i in range(14))
    loop = no_excess.NoExcessRepeats(f"{lead} 5 2")
    for written, fails in ((f"{lead} 5\u00b2", True), (f"{lead} 5 2", True), (f"{lead} 55", False)):
        assert passes(loop, f"<p>{written}</p><p>{written}</p>") is not fails, written


WRITTEN = ["​", "‍", "­", "⁠", "‎", "‪", "⁦", "﻿", "", ""]


@relation(
    HOLDS,
    domain="3 words x every position x 10 invisible or private-use characters, 4 visible ones "
    "put there instead, and the Arabic number sign",
)
def test_invisible_and_private_use_characters_inside_a_word_change_no_text_verdict():
    """A zero-width space, a joiner that draws nothing (ZWNJ or ZWJ between Latin letters:
    `reading/joiners.py`), a soft hyphen, a word joiner, a bidi control, a byte-order mark or a
    private-use character put anywhere inside a word leaves a `present` text test for the word passing; a
    visible character put in the same place fails it; the visible number signs that are format characters (the
    Arabic `\u0600`) are kept, so a test that has one fails on a page without it. [M127]
    Why it matters for a score: a text layer carries these characters unseen; a reader sees the word whole.
    Credit: the documented rule 'private-use characters and format characters ... removed'
    (docs/contributors/internals.md)."""
    for word in ["Acme", "Total due", "Müller"]:
        for i in range(1, len(word)):
            if word[i - 1] == " " or word[i] == " ":
                continue
            # Given a word and an invisible character put inside it; When the word is asked for;
            # Then it is found
            for hidden in WRITTEN:
                assert reads(word, word[:i] + hidden + word[i:]), (word, i, hidden)
                assert reads(word[:i] + hidden + word[i:], word), (word, i, hidden)  # and the other way
            # But a visible character in its place fails
            for shown in ["|", "x", "9", "~"]:
                assert not reads(word, word[:i] + shown + word[i:]), (word, i, shown)
    # And a visible format character (the Arabic number sign, which draws under its digits) is kept: a test
    # that has it fails on a page without it, and passes on a page with it
    assert reads("\u0600123", "\u0600123")
    assert not reads("\u0600123", "123")


SINGLE = ["‘", "’", "‚", "‛", "ʼ", "`", "´", "′", "ꞌ", "Ꞌ", "ˈ"]
DOUBLE = ["“", "”", "„", "‟", "«", "»", "″"]


@relation(
    HOLDS,
    domain="11 single (the acute accent only inside a word; the saltillo and the IPA stress mark included) "
    "and 7 double quote glyphs x 2 words x both directions, TeX's two-glyph "
    "quotes, and the two families set against each other",
)
def test_quote_glyphs_of_a_family_read_as_one_quote():
    """A `present` text test with an ASCII `'` or `"` passes on a page that writes any glyph of its family
    (curly, low, reversed, prime, grave, saltillo, the IPA stress mark, and the acute accent between
    two letters, for `'`; guillemets and the
    double prime for `"`), and a test written with the glyph passes on the ASCII page; two of the
    single quotes in a row (`''`,
    ``` `` ```) read as the double quote; the single and the double family do not read as each other. [M128]
    Why it matters for a score: a system may print typographic quotes where the gold has plain ones, or the
    reverse; it is graded on the words."""
    for word in ["don't", "ship"]:
        # Note: a `´` after a letter is a spacing accent, and a quote only between two letters (`don´t`)
        for glyph in [g for g in SINGLE if "'" in word or g != "\u00b4"]:
            quoted = word.replace("'", glyph) if "'" in word else f"{glyph}{word}{glyph}"
            plain = word if "'" in word else f"'{word}'"
            assert reads(plain, quoted), (glyph, word)
            assert reads(quoted, plain), (glyph, word)
        for glyph in DOUBLE:
            assert reads(f'"{word}"', f"{glyph}{word}{glyph}"), (glyph, word)
            assert reads(f"{glyph}{word}{glyph}", f'"{word}"'), (glyph, word)
    # Given TeX's double quote, written with two single quotes or two grave accents
    for page in ["``ship''", "''ship''", "`'ship'`", "‘’ship‘’"]:
        # Then it is read as a double quote
        assert reads('"ship"', page), page
        assert reads(page, '"ship"'), page  # and the other way
    # But a single quote is not a double quote, and the families do not read as each other
    assert not reads('"ship"', "'ship'")
    assert not reads("``ship''", "'ship'")
    assert not reads("'ship'", '"ship"')
    assert not reads("‘ship’", "“ship”")


ARROWS = {"→": "⇒➡⟶↦➔➜⇨", "←": "⇐⬅⟵↤", "↑": "⇑⬆↥", "↓": "⇓⬇↧"}


@relation(
    HOLDS,
    domain="4 arrow directions x 3 to 7 members of each family x both directions, and the four "
    "directions set against each other",
)
def test_arrow_glyphs_of_a_family_read_as_one_arrow():
    """A `present` text test with a plain arrow (`→ ← ↑ ↓`) passes on a page that writes another arrow of its
    family (double, heavy, long, white, mapsto), and the other way round; an arrow of another direction does
    not read as it. [M129]
    Why it matters for a score: a table or a flow chart is drawn with whatever arrow the font offers; the
    gold and the system need not agree on its weight."""
    for plain, members in ARROWS.items():
        for member in members:
            # Given a plain arrow and a member of its family; Then each reads as the other
            assert reads(f"a {plain} b", f"a {member} b"), (plain, member)
            assert reads(f"a {member} b", f"a {plain} b"), (plain, member)
            # But no other direction does
            for other in ARROWS.keys() - {plain}:
                assert not reads(f"a {plain} b", f"a {other} b"), (plain, other)


def _lint_order(before: str, after: str):
    from omni_parse_bench.scorers.unit_tests import tests as unit_tests

    return unit_tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "t",
                    "derivation": "authored",
                    "tags": [],
                    "output_type": "html",
                    "test_type": "order",
                    "args": {
                        "before": {"text": before, "max_diffs": 0},
                        "after": {"text": after, "max_diffs": 0},
                    },
                    "settings": {},
                }
            ]
        },
    )[0]


FULL_WIDTH = {
    "。": ".",
    "、": ",",
    "，": ",",
    "．": ".",
    "：": ":",
    "；": ";",
    "！": "!",
    "？": "?",
    "（": "(",
    "）": ")",
    "％": "%",
    "＝": "=",
}


@relation(
    HOLDS, domain="12 full-width marks x 3 words x both directions, and each against another ASCII mark"
)
def test_full_width_punctuation_reads_as_its_ascii_mark():
    """A `present` text test with an ASCII mark (`. , : ; ! ? ( ) % =`) passes on a page that writes its
    full-width or ideographic form (`。 、 ， ． ： ； ！ ？ （ ） ％ ＝`), and the other way round;
    a different ASCII
    mark fails. [M130]
    Why it matters for a score: a Chinese or Japanese page, or a system that sets Latin text in a CJK font,
    writes these marks; the gold is graded on the same characters."""
    for wide, ascii_ in FULL_WIDTH.items():
        other = "?" if ascii_ != "?" else "!"
        for a, b in [("abc", "def"), ("12", "34"), ("12", "345"), ("x", "y")]:
            # Given a mark in its two forms between two words; Then each reads as the other, except
            # `。` and `、`:
            # `。` folds between two digits (R3, `12。34` = `12.34`), `、` before exactly three
            # (`1、234`); else their own marks
            digits = a[-1].isdigit() and b[0].isdigit()
            holds = wide not in "。、" or (digits and (wide == "。" or len(b) == 3))
            assert reads(f"{a}{ascii_}{b}", f"{a}{wide}{b}") == holds, (wide, a, b)
            assert reads(f"{a}{wide}{b}", f"{a}{ascii_}{b}") == holds, (wide, a, b)
            # But another mark does not
            assert not reads(f"{a}{other}{b}", f"{a}{wide}{b}"), (wide, a, b)
    # The marks no page or test reads alike are also the ones the order lint (`tests.order_lint`,
    # which reads a test's own
    # texts with `normalize.fold` alone, no reader) finds the same text: an ideographic comma before
    # exactly three digits is a
    # comma there, not a point, and a full-width mark is its ASCII mark (NFKC already writes them
    # so: `_CJK_PUNCT` repeats it)
    import unicodedata
    from omni_parse_bench.scorers.unit_tests import tests as unit_tests

    for wide, ascii_ in FULL_WIDTH.items():
        assert unicodedata.normalize("NFKC", wide) == ascii_ or wide in "。、", wide
    for before, after in [("a 1、234", "a 1,234"), ("a 1。5", "a 1.5"), ("a，b", "a,b")]:
        flagged = unit_tests.order_lint([_lint_order(before, after)])
        assert flagged == [("t", "before and after are the same text")], (before, after, flagged)
    for before, after in [("a 1、234", "a 1.234"), ("a 1、2345", "a 1,2345"), ("a 1。5", "a 1,5")]:
        assert not unit_tests.order_lint([_lint_order(before, after)]), (before, after)


@relation(
    HOLDS,
    domain="6 raised-decimal pages (4 middle dots, 2 CJK dots between digits), and 3 pages where the dot "
    "separates or multiplies, both directions",
)
def test_a_raised_decimal_point_reads_as_a_point_and_other_middle_dots_stay():
    """A middle dot or bullet operator that starts a decimal (`·79`, `p<·05`) or follows a digit and precedes
    one (`3·14`) reads as a decimal point, so a text test with `.79`, `p<.05` or `3.14` passes on it and the
    other way round; one after a letter or a closing bracket (`A·1`, `(a)·1`) is a separator and stays, so the
    test with a point fails; a `・` or `･` between two digits is a point (`3・11` is `3.11`). [M131]
    Why it matters for a score: a scan prints a decimal point raised, and a text layer keeps the raised dot;
    a product or a list separator written with the same glyph is not a decimal."""
    for point, raised in [(".79", "·79"), ("p<.05", "p<·05"), ("3.14", "3·14"), ("x = .5", "x = ∙5")]:
        # Given a decimal written with a point and with a raised dot; Then each reads as the other
        assert reads(point, raised), (point, raised)
        assert reads(raised, point), (point, raised)
    # But a middle dot after a letter or a closing bracket is no point
    for point, kept in [
        ("A.1", "A·1"),
        ("(a).1", "(a)·1"),
        ("x).2", "x)·2"),
    ]:
        assert not reads(point, kept), (point, kept)
        assert not reads(kept, point), (point, kept)
    # Expected-flip: reader.md (decimal point in decimal position): `・` and `･` between two digits are a
    # decimal point as `·` is (`3・11` was a CJK dot that stayed)
    for point, kept in [("3.11", "3・11"), ("3.11", "3･11")]:
        assert reads(point, kept), (point, kept)
        assert reads(kept, point), (point, kept)


LEADER_ITEMS = [".", "-", "=", "*"]


@relation(
    HOLDS,
    domain="4 characters (`.`, `-`, `=`, `*`) x runs of 1 to 5, written solid or with spaces "
    "between, between two words",
)
def test_between_two_words_only_a_run_of_three_or_more_equals_reads_as_a_space():
    """Between two words, a run of dashes or `*` of any length, and a run of one or two dots, is
    text (a leader
    is layout only at a line or cell end or before a number, so one before a word is content, and an asterisk
    run is content), so a text test for the two words alone fails and the test that writes the run
    passes. A run
    of three or more `=` still reads as one space (docs/scoring/chain.md:62: `_`, `=` runs fold
    away), a run of
    one or two is text; a run of three or more dots on the page is the gold's blank, and a gold that
    writes the
    run is not met by a space (M306 changed this from text; M132 stands for dashes, `*` and short
    dot runs). [M132]
    Why it matters for a score: a table of contents or a form is ruled with leaders that end a line
    or precede a
    number, and the same glyphs between two words are punctuation."""
    for item in LEADER_ITEMS:
        for n in range(1, 6):
            for joiner in ["", " "]:
                run = joiner.join(item * n) if joiner else item * n
                page = f"a {run} b"
                # Given two words with a run of n items between them
                if item == "=" and n >= 3:
                    # Then three or more `=` read as one space
                    assert reads("a b", page), (item, n, joiner)
                    assert reads(page, "a b"), (item, n, joiner)  # and a gold with the run, on a space
                elif item in ".-" and n >= 4:
                    # And four or more dots or dashes are the leader, layout on both sides (M306,
                    # M561: three are
                    # an ellipsis or a dash run, text)
                    assert reads("a b", page), (item, n, joiner)
                    assert reads(page, "a b"), (item, n, joiner)
                    assert reads(page, page), (item, n, joiner)
                else:
                    # But any other run stays text: the two words alone fail, the run as written passes
                    assert not reads("a b", page), (item, n, joiner)
                    assert not reads(page, "a b"), (item, n, joiner)  # and a gold with the run, on a space
                    assert reads(page, page), (item, n, joiner)


# ----------------------------------------------------------------------------------- table_cell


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


def th(text: str) -> str:
    return f"<th>{escaped(text)}</th>"


LABELS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)
LABELS4 = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=4, max_size=4, unique=True
)
VALUES = st.lists(st.integers(100, 999).map(str), min_size=4, max_size=4, unique=True)


@relation(
    HOLDS,
    domain="3 distinct labels and 4 values: 2 section rows over 2 body rows each, 3 ways to "
    "write a section row, every body cell; and a row-spanning cell, not in the first column",
)
def test_a_section_is_the_nearest_section_row_above_the_cell():
    """In a table of section rows each followed by body rows, a body cell's `section` is the nearest section
    row above it: its test passes for that row's label and fails for another section's; moving a body row
    across a section row flips both verdicts; a section row written once across the table, once in the first
    cell beside blank ones, or in every cell reads the same (a test naming the label of an earlier
    row written in
    every cell is read as that row, M120); two section rows in a row are read together; a
    row-spanning cell to the left is a section for the rows it spans; and the first cell of the
    cell's own row is a
    section too. [M133]
    Why it matters for a score: tables of the dataset group their rows under printed section labels; a
    system that lays out one group's rows under another's section must fail."""

    def build(first, second, a_rows, b_rows, style):
        def section(label):
            return {
                "merged": [td(label, colspan=2)],
                "blank": [td(label), td("")],
                "repeated": [td(label), td(label)],
            }[style]

        body = lambda rs: [[td(f"r{v}"), td(v)] for v in rs]
        return rows_html(
            [[th("Item"), th("Value")], section(first), *body(a_rows), section(second), *body(b_rows)]
        )

    @given(LABELS, VALUES)
    def check(labels, values):
        first, second, wrong = labels
        a_rows, b_rows = values[:2], values[2:]
        for style in ["merged", "blank", "repeated"]:
            page = build(first, second, a_rows, b_rows, style)
            for v in a_rows:
                # Given a body row under the first section; Then its cell has that section and not the second
                assert cell_passes(cell_test(v, section=first), page), (style, v)
                assert not cell_passes(cell_test(v, section=second), page), (style, v)
                assert not cell_passes(cell_test(v, section=wrong), page), (style, v)
            for v in b_rows:
                assert cell_passes(cell_test(v, section=second), page), (style, v)
                # Note: a row that repeats the label a test names is that section row (M120), so the
                # earlier repeated row of the first label reads for a test that names it
                assert style == "repeated" or not cell_passes(cell_test(v, section=first), page), (style, v)
                # And body rows between the two section rows end the run: the two labels are not read together
                assert not cell_passes(cell_test(v, section=f"{first} {second}"), page), (style, v)
            # When the last row of the first group is moved under the second section; Then its verdicts flip
            moved = build(first, second, a_rows[:1], [a_rows[1], *b_rows], style)
            assert cell_passes(cell_test(a_rows[1], section=second), moved), style
            assert style == "repeated" or not cell_passes(cell_test(a_rows[1], section=first), moved), style

    check()
    # Given two section rows in a row; Then both read together, the nearer one alone, the farther
    # one not alone
    page = rows_html([[td("Cohort", colspan=2)], [td("Males", colspan=2)], [td("row"), td("5")]])
    assert cell_passes(cell_test("5", section="Males"), page)
    assert cell_passes(cell_test("5", section="Cohort Males"), page)
    assert not cell_passes(cell_test("5", section="Cohort"), page)
    # And a row-spanning cell to the left, not in the first column, is a section for the rows it spans only
    page = rows_html(
        [
            [td("Alpha"), td("Group", rowspan=2), td("x"), td("1")],
            [td("Beta"), td("y"), td("2")],
            [td("Gamma"), td("Plain"), td("z"), td("3")],
        ]
    )
    for v in ("1", "2"):
        assert cell_passes(cell_test(v, section="Group"), page), v
        assert not cell_passes(cell_test(v, section="Plain"), page), v
    assert not cell_passes(cell_test("3", section="Group"), page)
    assert not cell_passes(cell_test("3", section="Plain"), page)  # a cell that spans no rows is no section
    # And a section above no row at all, or the first cell of the cell's own row, is its own case
    assert not cell_passes(cell_test("5", section="Cohort"), rows_html([[td("row"), td("5")]]))
    assert cell_passes(cell_test("5", section="row"), rows_html([[td("row"), td("5")]]))
    assert not cell_passes(cell_test("5", section="other"), rows_html([[td("row"), td("5")]]))


GROUPS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)


@relation(
    HOLDS,
    domain="3 distinct group labels, rows under 2 nested groups, a group written as a "
    "rowspan or once above blank cells, every body cell, 6 gold lists",
)
def test_row_groups_are_the_cells_to_the_left_that_span_the_cells_rows_in_order():
    """A body cell's `row_groups` test passes when its gold groups are, in the order they stand, among the
    cells to the left of the cell in its rows (a subsequence of them, so the outer group alone also passes),
    and fails for the groups of another block, for an unrelated label and for the order reversed; a group
    written once above blank cells instead of as a rowspan reads the same. [M134]
    Why it matters for a score: grouped rows (a country, then its cities) are the dataset's way to say which
    block a figure belongs to; a system that merges the blocks or loses the nesting must fail."""

    @given(GROUPS)
    def check(labels):
        outer, one, two = labels
        for style in ["rowspan", "blank"]:
            # Given an outer group over two inner groups of two rows each
            rows = []
            for k, inner in enumerate([one, one, two, two]):
                row = []
                if k == 0:
                    row.append(td(outer, rowspan=4) if style == "rowspan" else td(outer))
                elif style == "blank":
                    row.append(td(""))
                if k in (0, 2):
                    row.append(td(inner, rowspan=2) if style == "rowspan" else td(inner))
                elif style == "blank":
                    row.append(td(""))
                rows.append([*row, td(f"x{k}"), td(str(10 + k))])
            page = rows_html(rows)
            for k, inner in enumerate([one, one, two, two]):
                v = str(10 + k)
                other = two if inner == one else one
                # Then the cell's groups pass in order, as a subsequence, and fail for the other block, an
                # unrelated label and the reverse
                assert cell_passes(cell_test(v, row_groups=[outer, inner]), page), (style, k)
                assert cell_passes(cell_test(v, row_groups=[inner]), page), (style, k)
                assert cell_passes(cell_test(v, row_groups=[outer]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=[outer, other]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=[inner, outer]), page), (style, k)
                assert not cell_passes(cell_test(v, row_groups=["NOSUCHGROUP"]), page), (style, k)

    check()


@relation(
    HOLDS,
    domain="4 distinct row labels, rows of 2 to 4 columns, the label a `<th>` or a `<td>`, every "
    "cell right of the label, two `<th>` in a row, and a `<thead>` of `<td>` cells, to the left and above",
)
def test_a_cells_left_heading_is_the_label_of_its_own_row():
    """A cell's `left_heading` is the heading cell found walking left in the cell's own row (the first cell of
    the row when the walk meets no heading cell, any `<th>` or `<thead>` cell of the row to its left
    when it does): the test passes for its row's
    label, at any distance from the label, and fails for the label of another row; swapping the labels of two
    rows flips both verdicts; and the cells of a `<thead>` are headings, to the left in their row
    and above in their column; a cell over two columns has the headings its walk reaches. [M135]
    Why it matters for a score: row labels are what a reader reads a figure against; a figure under another
    row's label is a wrong figure."""

    @given(LABELS4, VALUES, st.integers(2, 4), st.booleans())
    def check(labels, values, width, header):
        def page(order):
            rows = []
            for lab, v in zip(order, values, strict=True):
                label = th(lab) if header else td(lab)
                rows.append([label, *[td(f"{v}{j}") for j in range(width - 1)]])
            return rows_html(rows)

        for j in range(width - 1):
            for i, (lab, v) in enumerate(zip(labels, values, strict=True)):
                target = f"{v}{j}"
                assert cell_passes(cell_test(target, {"left_heading": lab}), page(labels)), (i, j)
                for k, wrong in enumerate(labels):
                    if k != i:
                        assert not cell_passes(cell_test(target, {"left_heading": wrong}), page(labels)), (
                            i,
                            j,
                            k,
                        )
            # When two rows swap their labels; Then each cell's verdicts for the two labels flip
            swapped = [labels[1], labels[0], *labels[2:]]
            t0 = f"{values[0]}{j}"
            assert cell_passes(cell_test(t0, {"left_heading": labels[1]}), page(swapped))
            assert not cell_passes(cell_test(t0, {"left_heading": labels[0]}), page(swapped))

    check()
    # And a column's headings include the cells of a `<thead>`, `<td>` or `<th>`, which the walk to the edge
    # would not reach: only the top row of a table without one is read
    head = "<thead><tr><td>Group</td><td>Group</td></tr><tr><td>Name</td><td>Head</td></tr></thead>"
    for page, expected in [
        (f"<table>{head}<tr><td>Row</td><td>5</td></tr></table>", True),
        (f"<table>{head[7:-8]}<tr><td>Row</td><td>5</td></tr></table>", False),
    ]:
        assert cell_passes(cell_test("5", {"top_heading": "Head"}), page) == expected
        assert cell_passes(cell_test("5", {"top_heading": "Group"}), page)
        assert not cell_passes(cell_test("5", {"top_heading": "Row"}), page)
    # And a `<td>` of a `<thead>` row is a heading to the left: both cells read, and without the
    # `<thead>` only
    # the cell at the edge of the walk does
    for page, expected in [
        ("<table><thead><tr><td>Edge</td><td>Heading</td><td>5</td></tr></thead></table>", True),
        ("<table><tr><td>Edge</td><td>Heading</td><td>5</td></tr></table>", False),
    ]:
        assert cell_passes(cell_test("5", {"left_heading": "Heading"}), page) == expected
        assert cell_passes(cell_test("5", {"left_heading": "Edge"}), page)
    # And with two headings in a row, each is a heading of the cell; a `<td>` beside a `<th>` is not
    page = rows_html([[th("Group"), th("Name"), td("5")]])
    assert cell_passes(cell_test("5", {"left_heading": "Name"}), page)
    assert cell_passes(cell_test("5", {"left_heading": "Group"}), page)
    page = rows_html([[th("Group"), td("Name"), td("5")]])
    assert cell_passes(cell_test("5", {"left_heading": "Group"}), page)
    assert not cell_passes(cell_test("5", {"left_heading": "Name"}), page)
    # And a cell that covers two columns reads the headings its walk reaches, not every cell at the end of the
    # walk: the plain cell `z` on the top row is no heading while the `<th>` beside it is
    page = (
        "<table><tr><th>A</th><td>z</td></tr><tr><td>1</td><td>x</td></tr>"
        "<tr><td colspan=2>5</td></tr></table>"
    )
    assert cell_passes(cell_test("5", {"top_heading": "A"}), page)
    assert not cell_passes(cell_test("5", {"top_heading": "z"}), page)


FLOOR_GOLD = ["abcd", "abcdef", "abcdefgh", "abcdefghij"]


@relation(
    HOLDS,
    domain="4 golds of 4 to 10 distinct letters x every number of substitutions up to the whole "
    "cell x 4 edit budgets (0, half, the whole length, three times it)",
)
def test_a_cell_match_is_decided_by_the_edit_budget_alone_and_never_shrinks_with_it():
    """A `table_cell` test with a gold cell of n characters and any edit budget matches a cell with
    j characters
    substituted exactly when j is within the budget, however large the budget, and raising the
    budget never loses
    a match: there is no 0.5 ratio floor. [M136]
    Why it matters for a score: a cell reads the chain like a paragraph, so one edit budget means
    the same in both
    (docs/scoring/table_cell.md)."""
    # `table_cell` reads the chain and the 0.5 ratio
    # floor is gone, so a budget past n/2 widens the match (this test held the old floor; M136b
    # states the same law with its example)
    for gold in FLOOR_GOLD:
        n = len(gold)
        for j in range(n + 1):
            page = rows_html(
                [[td("Z" * j + gold[j:])]]
            )  # a letter for a letter: a digit would be a role change
            verdicts = {}
            for budget in [0, n // 2, n, 3 * n]:
                verdicts[budget] = cell_passes(cell_test(gold, max_diffs=budget), page)
                # Then it matches exactly when j is within the budget
                assert verdicts[budget] == (j <= budget), (gold, j, budget)
            # And raising the budget never loses a match
            assert verdicts[0] <= verdicts[n // 2] <= verdicts[n] <= verdicts[3 * n], (gold, j)


@relation(
    HOLDS,
    domain="4 golds of 4 to 10 distinct letters x every number of substitutions up to the whole "
    "cell x 4 edit budgets (0, half, the whole length, three times it), quantity_spec on",
)
def test_a_cell_matches_by_the_edit_budget_alone_with_no_ratio_floor():
    """With `quantity_spec` on, a `table_cell` test with a gold cell of n characters and any edit
    budget matches
    a cell with j characters substituted exactly when j is within the budget, as `present` does: there is no
    ratio floor, so a budget past n/2 widens the match. `Rent` matches `Rents!` with two edits and
    not with one.
    [M136b]
    Why it matters for a score: one edit budget means the same in a cell as in a paragraph (docs/scoring/
    table_cell.md). The old 0.5 floor is gone."""
    for gold in FLOOR_GOLD:
        n = len(gold)
        for j in range(n + 1):
            page = rows_html([[td("Z" * j + gold[j:])]])
            for budget in [0, n // 2, n, 3 * n]:
                assert cell_passes(cell_test(gold, max_diffs=budget), page) == (j <= budget), (
                    gold,
                    j,
                    budget,
                )
    page = rows_html([[td("Rents!")]])
    assert not cell_passes(cell_test("Rent", max_diffs=1), page)
    assert cell_passes(cell_test("Rent", max_diffs=2), page)


# ----------------------------------------------------------------------------------------- layout


@relation(
    HOLDS,
    domain="all 11 x 11 pairs of a block's label and a test's kind, the block alone on the page, "
    "and the same with a larger block of another label around it",
)
def test_a_list_or_form_block_is_text_for_a_text_test_and_nothing_else_is():
    """A layout_kind test of kind `text` passes when the block that holds its place is labeled `text`, `list`
    or `form`; every other kind passes only on its own label, so a `list` or `form` block fails a test for any
    other kind and a `text` block fails a `list` or `form` test. [M137]
    Why it matters for a score: vendors differ in whether they give a list item or a form field a block of its
    own; the dataset asks only that a line of text is not a heading or a table, and nothing else
    is forgiven."""
    place = (0.2, 0.2, 0.6, 0.25)
    for label in views.LABELS:
        for kind in views.LABELS:
            # Given a block of this label over the place; When a test of this kind reads it
            test = layout_format.LayoutKind(text_claims.Text("x", 0, (place,)), kind)
            ok, _ = layout_format.layout_kind(test, [views.Block(label, place, "")])
            # Then it passes on its own label, and for `text` also on a list or form
            assert ok == (label == kind or (kind == "text" and label in ("list", "form"))), (label, kind)
            # And it holds when a larger block of another label surrounds it
            big = views.Block("figure" if label != "figure" else "table", (0, 0, 1, 1), "")
            assert layout_format.layout_kind(test, [big, views.Block(label, place, "")])[0] == ok, (
                label,
                kind,
            )


LOCATORS = [
    "headings",
    "section",
    "row_groups",
    "top_heading",
    "left_heading",
    "right_heading",
    "up",
    "down",
    "left",
    "right",
]
WORDS = st.lists(st.text(string.ascii_lowercase, min_size=2, max_size=6), min_size=2, max_size=3, unique=True)


def locator_case(kind: str, label: str, other: str) -> tuple[table_cells.TableCell, str]:
    """A test whose `kind` relation is `label`, and a page that writes `other` there for the value `v`."""
    if kind == "headings":
        return cell_test("v", headings=[label]), rows_html([[td(other)], [td("v")]])
    if kind == "section":
        return cell_test("v", section=label), rows_html([[td(other, colspan=2)], [td("v"), td("w")]])
    if kind == "row_groups":
        return cell_test("v", row_groups=[label]), rows_html([[td(other), td("v")]])
    pages = {
        "top_heading": [[th(other)], [td("v")]],
        "left_heading": [[th(other), td("v")]],
        "right_heading": [[td("v"), th(other)]],
        "up": [[td(other)], [td("v")]],
        "down": [[td("v")], [td(other)]],
        "left": [[td(other), td("v")]],
        "right": [[td("v"), td(other)]],
    }
    return cell_test("v", {kind: label}), rows_html(pages[kind])


@relation(
    HOLDS,
    domain="10 relation kinds, 2 to 3 distinct lowercase words, a label written with its blanks "
    "dropped or added, a letter changed, a blank between two digits",
)
def test_a_relation_text_is_a_locator_read_with_blanks_free_except_between_digits():
    """In a `table_cell` test every relation text (`headings`, `section`, `row_groups`, a heading cell, a
    neighbor) passes on a page that writes it with a blank dropped or added; a changed letter fails at no
    budget, and so does a blank dropped from or added to the digits of `10 20`; the pivot cell
    itself keeps its
    blanks (`ab cd` is not `abcd` at no budget). [M278]
    Why it matters for a score: an OCR header written without its spaces (`Sample sizeb`) fails every cell
    under it; the header only locates the cell, and the cell's own text is still scored."""

    @given(WORDS)
    def check(words):
        spaced, glued = " ".join(words), "".join(words)
        for kind in LOCATORS:
            for gold, page in [(spaced, glued), (glued, spaced), (spaced, spaced)]:
                test, html = locator_case(kind, gold, page)
                assert cell_passes(test, html), (kind, gold, page)
            test, html = locator_case(kind, spaced, glued[:-1] + ("z" if glued[-1] != "z" else "y"))
            assert not cell_passes(test, html), kind
            for gold, page in [("10 20", "1020"), ("1020", "10 20")]:
                test, html = locator_case(kind, gold, page)
                assert not cell_passes(test, html), (kind, gold, page)
        # And the pivot cell keeps its blanks
        assert not cell_passes(cell_test(spaced), rows_html([[td(glued)]]))

    check()


@relation(
    HOLDS,
    domain="10 relation kinds, a word of 2 to 6 letters and a number, a unit-like letter run, a blank "
    "between the number and the letters dropped or added, a digit or letter changed",
)
def test_a_blank_between_a_number_and_letters_in_a_relation_text_is_free_both_ways():
    """In a `table_cell` test a relation text passes on a page that writes it with the blank between
    a number and
    its letters (`10 y`, `Stage 1 Pre-Op`, `B 2023`) dropped or added; a changed digit or letter fails at no
    budget; the blank between two digits stays exact. [M279]
    Why it matters for a score: a header `10y` or `Stage 1Pre-Op` is the same header as `10 y`; it
    only locates
    the cell, and the quantity rules that bind a number to its letters must not charge the blank there."""

    @given(
        st.text(string.ascii_uppercase, min_size=1, max_size=4),
        st.integers(2, 9999),
        st.text(string.ascii_lowercase, min_size=2, max_size=5),
    )
    def check(head, number, tail):
        for kind in LOCATORS:
            for left, right in [
                (f"{head} {number}", f"{head}{number}"),
                (f"{number} {tail}", f"{number}{tail}"),
                (f"{head} {number} {tail}", f"{head} {number}{tail}"),
            ]:
                for gold, page in [(left, right), (right, left)]:
                    test, html = locator_case(kind, gold, page)
                    assert cell_passes(test, html), (kind, gold, page)
            test, html = locator_case(kind, f"{number} {tail}", f"{number + 1} {tail}")
            assert not cell_passes(test, html), kind
            test, html = locator_case(kind, f"{number} {tail}", f"{number}{tail}"[:-1] + "0")
            assert not cell_passes(test, html), kind


MATH_VALUES = st.lists(st.integers(1, 9), min_size=3, max_size=5)


@relation(
    HOLDS,
    domain="a number of 3 to 5 digits with a decimal point, written plain, in a math span, and in a "
    "math span with a blank between every character; one digit changed",
)
def test_a_math_span_of_a_cell_is_read_as_it_renders():
    """In a `table_cell` test a cell that is a math span (`$..$`, `$$..$$`) passes where its
    rendered text is the
    gold, whatever blanks the span writes between its characters (blanks in math do not render); a span with
    another digit fails at no budget, as does a plain cell with another digit. [M286]
    Why it matters for a score: a model that writes a value as TeX (`$9 0 . 8$`) has printed the value; the
    cell was failing though the page shows it."""

    @given(MATH_VALUES, st.integers(1, 8))
    def check(digits, bump):
        text = f"{digits[0]}." + "".join(map(str, digits[1:]))
        wrong = text[:-1] + str((int(text[-1]) + bump) % 10)  # the last digit changed
        for written in (f"${text}$", f"$${text}$$", "$" + " ".join(text) + "$", "$$" + " ".join(text) + "$$"):
            assert cell_passes(cell_test(text), rows_html([[f"<td>{written}</td>"]])), written
        for written in (f"${wrong}$", "$" + " ".join(wrong) + "$", wrong):
            assert not cell_passes(cell_test(text), rows_html([[f"<td>{written}</td>"]])), written

    check()


@relation(
    HOLDS,
    domain="2 to 4 distinct lowercase words written as the lines of a cell by `<br>`, `<li>`, `<p>` "
    "or `<div>`; a text that is none of the lines",
)
def test_a_block_element_of_a_cell_makes_a_line_as_a_break_does():
    """In a `table_cell` test each line of a cell made by `<li>`, `<p>` or `<div>` matches the gold
    as a line made
    by `<br>` does; a text that is neither a line nor the whole cell fails at no budget in each form. [M287]
    Why it matters for a score: a list written inside a cell is read line by line whichever tags the
    model used for
    its lines."""

    @given(
        st.lists(st.text(string.ascii_lowercase, min_size=3, max_size=6), min_size=2, max_size=4, unique=True)
    )
    def check(words):
        forms = [
            "<br>".join(words),
            "<ul>" + "".join(f"<li>{w}</li>" for w in words) + "</ul>",
            "".join(f"<p>{w}</p>" for w in words),
            "".join(f"<div>{w}</div>" for w in words),
        ]
        for inner in forms:
            for w in words:
                assert cell_passes(cell_test(w), rows_html([[f"<td>{inner}</td>"]])), (inner, w)
            assert not cell_passes(cell_test(words[0] + "q"), rows_html([[f"<td>{inner}</td>"]])), inner

    check()


# ------------------------------------------------------------------------------ number notation spacing


def cell_reads(gold: str, page: str) -> bool:
    return cell_passes(cell_test(gold), rows_html([[td(page)]]))


def both_claims(gold: str, page: str) -> bool:
    """Whether a text test and a table_cell test of `gold` agree on `page`, and which verdict."""
    a, b = reads(gold, page), cell_reads(gold, page)
    assert a is b, (gold, page)
    return a


NUMBER = st.from_regex(r"[1-9][0-9]{0,2}\.[0-9]{2}", fullmatch=True)


@relation(
    HOLDS,
    domain="two numbers, 2 digits to 5 characters, a blank before, after, around or none at a "
    "plus-minus sign on either side, a changed digit",
)
@settings(max_examples=12, deadline=None)
@given(NUMBER, NUMBER)
def test_blanks_around_a_plus_minus_sign_between_numbers_are_free(a, b):
    """`a ±b`, `a± b`, `a±b` and `a ± b` pass each other in a text test and in a table_cell test, whichever
    side is the gold; a changed digit in either number fails. [M290]
    Why it matters for a score: OCR spaces `2.14 ± 0.14` any way it likes, and the value is the same."""
    forms = [f"{a} ±{b}", f"{a}± {b}", f"{a}±{b}", f"{a} ± {b}"]
    for gold in forms:
        for page in forms:
            assert both_claims(gold, page), (gold, page)
        for changed in (f"{a}±{b[:-1]}{'0' if b[-1] != '0' else '1'}",):
            assert not both_claims(gold, changed), (gold, changed)


@relation(
    HOLDS,
    domain="two integers, an ASCII, en or em dash, a blank on both sides or none, a blank on one "
    "side only, a sign with a blank after it",
)
@settings(max_examples=12, deadline=None)
@given(st.integers(10, 99), st.integers(100, 999), st.sampled_from("-–—"))
def test_a_range_dash_with_a_blank_on_each_side_is_the_dash_with_none(a, b, dash):
    """`a - b`, `a – b` and `a-b` pass each other in a text test and in a table_cell test; a dash
    with a blank on
    one side only (`a -b`, `a- b`) is not read as the symmetric form, and a minus sign still costs the blank
    between it and its number (`−0.018` is not `− 0.018`). [M291]
    Why it matters for a score: a range of figures is the same range spaced or tight, but `a -b` is a
    negative number."""
    tight, spaced = f"{a}-{b}", f"{a} {dash} {b}"
    for gold, page in [(tight, spaced), (spaced, tight), (spaced, f"{a} - {b}")]:
        assert both_claims(gold, page), (gold, page)
    assert not both_claims(tight, f"{a} -{b}")
    assert not both_claims(spaced, f"{a} -{b}")
    assert not both_claims(f"{a} -{b}", tight)
    assert not both_claims(f"{a}-{b}", f"{a + 1}-{b}")
    assert not both_claims("−0.018", "− 0.018")
    assert not both_claims("− 0.018", "−0.018")


@relation(
    HOLDS,
    domain="3 integers, a `;` with or without a blank, a `(` with or without a blank after a "
    "number, a `,` list, a digit group",
)
@settings(max_examples=12, deadline=None)
@given(st.integers(10, 99), st.integers(100, 999), st.integers(1000, 9999))
def test_a_blank_after_a_semicolon_or_before_a_bracket_between_numbers_is_free(a, b, c):
    """`(b;c)` and `(b; c)`, `a(b;c)` and `a (b; c)` pass each other in a text test and in a
    table_cell test; a
    changed digit fails; the blank of a `,` list (`a,b,c` and `a, b, c`) and of a digit group (`1 000` and
    `1000`) is still exact. [M292]
    Why it matters for a score: a statistic written `37 (30; 44)` is the one written `37(30;44)`, but
    `1 000` is not `1000`."""
    forms = [
        f"({b};{c})",
        f"({b}; {c})",
        f"{a}({b};{c})",
        f"{a} ({b}; {c})",
        f"{a} ({b};{c})",
        f"{a}({b}; {c})",
    ]
    for gold in forms:
        for page in forms:
            if gold.startswith("(") == page.startswith("("):
                assert both_claims(gold, page), (gold, page)
    assert not both_claims(f"{a}({b};{c})", f"{a} ({b}; {c + 1})")
    assert not both_claims(f"{a},{b},{c}", f"{a}, {b}, {c}")
    assert not both_claims(f"{a}, {b}, {c}", f"{a},{b},{c}")
    assert not both_claims("1 000", "1000") and not both_claims("1000", "1 000")


# ------------------------------------------------------------------------------------- raised digit
# for a plain one


@relation(
    HOLDS,
    domain="digits 0 to 9, a gold of one plain digit after a full stop or at the start, the digit "
    "raised as `<sup>`, a math script or a glyph, the same digit and another digit",
)
def test_a_raised_digit_is_the_gold_plain_digit_in_that_place():
    """When the gold has a plain digit by itself (`a. 2 Au`, `1 Surat`), the output's raised digit
    in that place
    reads as that digit: it passes on `<sup>2</sup>`, `$^{2}$` and `²`, a raised digit that is another digit
    fails, and a footnote mark the gold does not write (`a. Au` with `<sup>2</sup>`) is still free;
    the same after a
    standalone word and a blank (`Name 1` meets `Name <sup>1</sup>`; `Name 12` does not). [M301]
    Why it matters for a score: a verse or note number the page prints raised (`<sup>1</sup> Surat`) is the
    number the gold writes; deleting it as a footnote mark made the line fail on every system."""
    for d in string.digits:
        other = str((int(d) + 1) % 10)
        for gold, lead in [(f"a. {d} Au", "a. "), (f"{d} Au", "")]:
            raised = [f"<sup>{d}</sup>", f"$^{{{d}}}$", SUPERSCRIPTS[int(d)]]
            for form in raised:
                assert passes(text_test(gold), f"<p>{lead}{form} Au</p>"), (gold, form)
            assert not passes(text_test(gold), f"<p>{lead}<sup>{other}</sup> Au</p>"), (gold, other)
            assert passes(text_test(gold.replace(f"{d} ", "")), f"<p>{lead}<sup>{d}</sup> Au</p>"), gold
        # And after a hyphen (`iMyc-2`)
        assert passes(text_test(f"iMyc-{d}"), f"<p>iMyc-<sup>{d}</sup></p>"), d
        assert not passes(text_test(f"iMyc-{d}"), f"<p>iMyc-<sup>{other}</sup></p>"), d
        # And after a standalone word and a blank (`Name 1`)
        for form in (f"<sup>{d}</sup>", f"$^{{{d}}}$", SUPERSCRIPTS[int(d)]):
            assert passes(text_test(f"Name {d}"), f"<p>Name {form}</p>"), (d, form)
        assert not passes(text_test(f"Name {d}"), f"<p>Name <sup>{other}</sup></p>"), d
        assert not passes(text_test(f"Name {d}2"), f"<p>Name <sup>{d}</sup></p>"), d
        assert passes(text_test("Name"), f"<p>Name <sup>{d}</sup></p>"), d


@relation(
    HOLDS,
    domain="relation kinds headings, row_groups, left_heading and down, a label word and a digit 1 to 9, "
    "the mark glued, set apart or a different digit; a trailing run of dots or `…`",
)
def test_a_relation_text_meets_a_raised_digit_and_a_trailing_leader():
    """A relation text of the gold that ends in a plain digit (`Alleles (bp) 1`, `Bi et al. 16`) is
    found in an
    output that sets that digit raised, glued to its word or after a blank (`Alleles
    (bp)<sup>1</sup>`); another
    digit fails, and a gold without the mark is free of it. A run of four or more dots (`…` counts
    three), with or without
    blanks between, ending the output's text is layout and free (`Hettinger....` for `Hettinger`);
    and in a locator a
    trailing run of dots or `…` is free at any length, one included (`Hettinger.`: rule M565;
    a content claim keeps four, M560). [M304]
    Why it matters for a score: a heading or a row group is a locator; the footnote digit a table prints after
    it is the digit the gold writes, and a row of leader dots is the page's layout, not its text."""
    for d in "123456789":
        other = str((int(d) + 1) % 10)
        for lead in ("Alleles (bp)", "Bi et al.", "Control sample"):
            gold = f"{lead} {d}"
            for mark in (f"<sup>{d}</sup>", f"$^{{{d}}}$"):
                for sep in ("", " "):
                    head = cell_test("v", headings=[gold])
                    assert cell_passes(head, rows_html([[f"<th>{lead}{sep}{mark}</th>"], [td("v")]])), (
                        gold,
                        sep,
                        mark,
                    )
                    group = cell_test("v", row_groups=[gold])
                    assert cell_passes(group, rows_html([[f"<td>{lead}{sep}{mark}</td>", td("v")]])), (
                        gold,
                        sep,
                        mark,
                    )
            wrong = f"<sup>{other}</sup>"
            assert not cell_passes(
                cell_test("v", headings=[gold]), rows_html([[f"<th>{lead}{wrong}</th>"], [td("v")]])
            )
            assert not cell_passes(
                cell_test("v", row_groups=[gold]), rows_html([[f"<td>{lead}{wrong}</td>", td("v")]])
            )
            bare = cell_test("v", headings=[lead])
            assert cell_passes(bare, rows_html([[f"<th>{lead}<sup>{d}</sup></th>"], [td("v")]])), lead
    for run in ("....", ". . . .", "\u2026.", "\u2026 ..."):
        assert cell_passes(
            cell_test("v", {"left_heading": "Hettinger"}), rows_html([[th(f"Hettinger{run}"), td("v")]])
        ), run
        assert cell_passes(
            cell_test("v", {"down": "1 qualifying child"}),
            rows_html([[td("v")], [td(f"1 qualifying child {run}")]]),
        ), run
    # Note: rule A (M565): a run of dots or `…` that ends a locator is free at any length, one dot included
    for run in (".", "..", "...", ". . .", "\u2026"):
        assert cell_passes(
            cell_test("v", {"left_heading": "Hettinger"}), rows_html([[th(f"Hettinger{run}"), td("v")]])
        ), run


@relation(
    HOLDS,
    domain="a leader run of 3 to 9 dots, `…`, or a mix, glued or set apart by one blank each side, between "
    "two "
    "words of a paragraph, a cell and a relation text; two dots, a gold with no blank, another character",
)
def test_a_leader_run_between_two_words_is_the_gold_blank():
    """A gold that writes a blank between two words (`Line Regulation`) passes on a page that has a
    run of four
    or more dots (`…` counts three), there, glued or with a blank on each side, for a present claim,
    the `before` and
    `after` texts of an order claim, a table cell and a relation text; one to three dots, a gold with no blank
    (`LineRegulation`) and a gold with another character (`Line-Regulation`) fail. [M306]
    Why it matters for a score: a page's dot leader between two phrases is layout, as a trailing leader is
    (M304); the gold joins the phrases with the blank."""
    runs = ["." * n for n in range(4, 10)] + ["……", "… ...", ". . . .", "…."]
    for run in runs:
        for sep in ("", " "):
            page_text = f"Line{sep}{run}{sep}Regulation"
            page = f"<p>{page_text}</p>"
            assert passes(text_test("Line Regulation"), page), page_text
            assert passes(text_claims.Order("Line", "Regulation", 0), page), page_text
            assert not passes(text_test("LineRegulation"), page), page_text
            assert not passes(text_test("Line-Regulation"), page), page_text
            assert not passes(text_test("Line Regulations"), page), page_text
            assert cell_passes(cell_test("Line Regulation"), rows_html([[td(page_text)]])), page_text
            assert not cell_passes(cell_test("LineRegulation"), rows_html([[td(page_text)]])), page_text
            assert cell_passes(
                cell_test("v", {"left_heading": "Line Regulation"}), rows_html([[td(page_text), td("v")]])
            ), page_text
            assert not cell_passes(
                cell_test("v", {"left_heading": "Line-Regulation"}), rows_html([[td(page_text), td("v")]])
            ), page_text
    for run in (".", "..", "...", ". . .", "…", ". .", "·"):
        page = f"<p>Line {run} Regulation</p>"
        assert not passes(text_test("Line Regulation"), page), run
        assert not cell_passes(cell_test("Line Regulation"), rows_html([[td(f"Line {run} Regulation")]])), run


@relation(
    HOLDS,
    domain="4 capitalized word pairs, 3 single-capital or all-caps left parts, 4 lower-case compounds, "
    "a hyphen or a colon between them, a text test starting or ending at the sign, the sign dropped, "
    "a letter glued on the other side, a line-end wrap",
)
def test_a_hyphen_or_a_colon_is_a_word_edge():
    """An inner `-` or `:` of the output is a word edge only when the part on each side of it begins with an
    upper-case letter, or the part before it is one upper-case letter or an all-caps run: `Surgeon
    was` is found
    in `Art-Surgeon was`, `Art` in `Art:Surgeon`, `Direktur Politeknik` in `U-Direktur Politeknik`,
    `Report` in
    `ABC-Report`. A lower-case compound (`non-toxic`, `un-likely`, `foo-Bar`) and a line-end wrap
    (`peace- makers`)
    stay joined, so `toxic here` is not found in `non-toxic here`. The match must still be a whole word on its
    other side (`Surgeon` is not found in `Art-Surgeons`, `Art` not in `xArt-Surgeon`), and a sign
    dropped from the
    output (`ArtSurgeon`) leaves the word whole. [M307]
    Why it matters for a score: a hyphen between capitalized words, or after an initial, is a seam
    of two names or
    labels; a hyphen inside a lower-case word is part of the word, and a gold that quotes its second
    half is not
    found."""
    for left, right in (("Art", "Surgeon"), ("Dr", "Direktur"), ("North", "Fix"), ("Pre", "Fix")):
        for sign in ("-", ":", "\u2010"):
            assert reads(f"{right} was", f"the {left}{sign}{right} was here"), (left, sign)
            assert reads(f"the {left}", f"the {left}{sign}{right} was here"), (left, sign)
            assert not reads(f"{right}", f"the {left}{sign}{right}s was here"), (left, sign)
            assert not reads(f"{left}", f"the x{left}{sign}{right} was here"), (left, sign)
            assert not reads(f"{right} was", f"the {left}{right} was here"), (left, sign)
    for left, right in (("U", "direktur"), ("ABC", "report"), ("NASA", "Report")):
        for sign in ("-", ":"):
            assert reads(f"{right} was", f"the {left}{sign}{right} was here"), (left, sign)
            assert reads(f"the {left}", f"the {left}{sign}{right} was here"), (left, sign)
            assert not reads(f"{right} was", f"the {left}{right} was here"), (left, sign)
    for left, right in (("non", "toxic"), ("un", "likely"), ("foo", "bar"), ("foo", "Bar")):
        # (a colon is a token of its own and was always an edge; the narrowing concerns the hyphen)
        assert not reads(f"{right} here", f"it is {left}-{right} here"), (left, right)
        assert not reads(f"{left}", f"it is {left}-{right} here"), (left, right)
        assert reads(f"{left}-{right} here", f"it is {left}-{right} here"), (left, right)
    assert not reads("peace", "to compose peace- makers here")
    assert not reads("toxic here", "it is non-\ntoxic here")
    assert reads("Art-Surgeon was", "the Art-Surgeon was here")


@relation(
    HOLDS,
    domain="numbers 1 to 50 in the circled and dingbat forms where they exist, the parenthesized and "
    "full-stop forms, "
    "a text test and a table cell, the numeral in the gold and in the output, another number",
)
def test_an_enclosed_numeral_is_not_its_plain_number():
    """`⑪` is not `11` and `③` is not `3`, whichever side writes the numeral, in a paragraph and in
    a table cell; the
    glyph meets itself, and no other number reads it. [M308]
    Why it matters for a score: a circled number is the page's own symbol; an output that writes it
    plain (or a gold
    that does) has changed the text."""
    forms = {n: [chr(0x2460 + n - 1)] for n in range(1, 21)}
    for n in range(1, 11):
        forms[n] += [chr(0x2776 + n - 1)]
    for n in range(21, 36):
        forms[n] = [chr(0x3251 + n - 21)]
    for n in range(36, 51):
        forms[n] = [chr(0x32B1 + n - 36)]
    for n, glyphs in forms.items():
        other = n % 50 + 1
        for g in glyphs:
            assert reads(f"{g} Further", f"{g} Further"), (n, g)
            assert reads(f"Page {g}", f"Page {g}"), (n, g)
            assert not reads(f"{g} Further", f"{n} Further"), (n, g)
            assert not reads(f"{n} Further", f"{g} Further"), (n, g)
            assert not reads(f"Page {g}", f"Page {n}"), (n, g)
            assert not reads(f"Page {n}", f"Page{g}"), (n, g)
            assert not reads(f"{g} Further", f"{other} Further"), (n, g)
            assert not reads(f"{other} Further", f"{g} Further"), (n, g)
            assert not reads(f"Page{n}", f"Page {g}"), (n, g)
            assert cell_passes(cell_test(g), rows_html([[td(g)]])), (n, g)
            assert not cell_passes(cell_test(str(n)), rows_html([[td(g)]])), (n, g)
            assert not cell_passes(cell_test(g), rows_html([[td(str(n))]])), (n, g)
            assert not cell_passes(cell_test(g), rows_html([[td(str(other))]])), (n, g)


PLAIN_AS_MATH = [  # (the text the gold writes, its inline LaTeX, the same with a wrong digit or letter)
    ("(n = 15)", "($ n=15 $)", "($ n=16 $)"),
    ("(n = 15)", "($n=15$)", "($n=51$)"),
    ("(n = 15)", "(\\( n=15 \\))", "(\\( m=15 \\))"),
    ("<0.40 to ≥0.30 g/L", "$ <0.40 to \\ge0.30 g/L $", "$ <0.40 to \\ge0.31 g/L $"),
    ("p < 0.05", "$p < 0.05 $", "$p < 0.06 $"),
    ("channels 256 + 320 = 576 ok", "channels $ 256+320=576 $ ok", "channels $ 256+320=577 $ ok"),
    ("on 15th June", "on 15$ ^{th} $ June", "on 15$ ^{st} $ June"),
]


@relation(
    HOLDS,
    domain="7 plain-text formulas written as `$ .. $`, `$..$`, `\\( .. \\)` or with a raised `th`, in "
    "present, "
    "order, repeat and a table cell, a wrong digit or letter inside the math",
)
def test_plain_text_written_as_inline_latex_is_the_text_it_renders():
    """A gold written as plain text (`(n = 15)`, `<0.40 to ≥0.30 g/L`, `15th`) is found in an output
    that writes the
    same text as inline LaTeX (`($ n=15 $)`, `$ <0.40 to \\ge0.30 g/L $`), for `present`, `order`,
    `repeat` and a
    `table_cell` cell alike; a wrong digit or letter inside the math still fails. [M309]
    Why it matters for a score: a model that sets plain text in a math span has read the page; the
    page's text is
    what the span renders."""
    for gold, math, wrong in PLAIN_AS_MATH:
        page, bad = f"<p>{math}</p>", f"<p>{wrong}</p>"
        assert passes(text_test(gold), page), (gold, math)
        assert not passes(text_test(gold), bad), (gold, wrong)
        order = text_claims.Order("zzz", gold, 0)
        assert passes(order, f"<p>zzz</p>{page}"), (gold, math)
        assert not passes(order, f"<p>zzz</p>{bad}"), (gold, wrong)
        assert passes(repeat_runner.Repeat(text_claims.Text(gold, 0), 1), page), (gold, math)
        assert not passes(repeat_runner.Repeat(text_claims.Text(gold, 0), 1), bad), (gold, wrong)
        assert cell_passes(cell_test(gold), rows_html([[td(math)]])), (gold, math)
        assert not cell_passes(cell_test(gold), rows_html([[td(wrong)]])), (gold, wrong)
    for n in range(1, 21):
        paren, stop = chr(0x2474 + n - 1), chr(0x2488 + n - 1)
        assert reads(f"see ({n})", f"see {paren}") and reads(f"see {paren}", f"see ({n})"), n
        assert reads(f"see {n}.", f"see {stop}") and reads(f"see {stop}", f"see {n}."), n
        assert not reads(f"see {n}", f"see {paren}") and not reads(f"see {paren}", f"see {n}"), n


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
        passes(repeat_runner.Repeat(text_claims.Text(gold, 0), 1), f"<p>{inner}</p>"),
        cell_passes(cell_test(gold), f"<table><tr><td>{inner}</td></tr></table>"),
    ]
    return verdicts[0] if len(set(verdicts)) == 1 else None


@relation(
    HOLDS,
    domain="12 short raised marks and 12 longer raised runs, glued and set apart, in a gold's words; "
    "a raised word of 1 to 14 characters after a struck word, glued and set apart, and not "
    "after one; present, order, repeat and table_cell",
)
def test_a_raised_run_has_two_readings_as_a_mark_and_as_text_whatever_its_length():
    """A raised run (`<sup>`) between the words of a gold is read as a footnote mark (removed) and as page
    text; a positive claim passes on either, so `Smith and Jones` is found in `Smith <sup>wrong text</sup> and
    Jones` and in `apples on the <sup>Dr Ju</sup> ninth of`, at any length, one word or several,
    after a struck
    run or not (an interlined correction is one case of it). Present, order, repeat and table_cell read it the
    same. [M312]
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
        for page in (
            f"Smith<sup>{mark}</sup> and Jones",
            f"Smith <sup>{mark}</sup> and Jones",
            f"Smith and<sup>{mark}</sup> Jones",
        ):
            assert _on_every_claim(gold, page) is True, (mark, page)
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
        for page in (
            f"Smith <sup>{run}</sup> and Jones",
            f"Smith<sup>{run}</sup> and Jones",
            f"Smith and <sup>{run}</sup>Jones",
        ):
            assert _on_every_claim(gold, page) is True, (run, page)
    # (inside a longer text: present, not a whole cell)
    assert passes(
        text_test("apples on the ninth of"), "<p>crates of apples on the <sup>Dr Ju</sup> ninth of March</p>"
    )
    # an interlined correction: one raised word of at most 12 characters directly after a struck run
    gold = "this little entry"
    for word in ("tiny", "t", "smaller", "abcdefghijkl", "x" * 12, "Tiny"):
        for page in (
            f"this <del>little</del><sup>{word}</sup> entry",
            f"this <s>little</s> <sup>{word}</sup> entry",
            f"this <strike>little</strike><sup>{word}</sup> entry",
        ):
            assert _on_every_claim(gold, page) is True, (word, page)
    for word in ("a" * 13, "two words", "tiny one", "abcdefghijklmn"):
        for page in (
            f"this <del>little</del><sup>{word}</sup> entry",
            f"this <s>little</s> <sup>{word}</sup> entry",
        ):
            assert _on_every_claim(gold, page) is True, (word, page)
    # not after a struck run, the same word is a mark too (removed) and as text
    for word in ("tiny", "smaller", "abcdefghijkl"):
        assert _on_every_claim(gold, f"this little <sup>{word}</sup> entry") is True, word
        # (the struck word and a word between it and the raised one are in the way: no reading has the gold)
        assert _on_every_claim(gold, f"this <del>little</del> and <sup>{word}</sup> entry") is False, word


# ------------------------------------------------------------------------- every claim reads the page alike


def _holds_more(gold: str, page: str) -> bool:
    """Whether the page holds text beside the gold: `present` finds the gold, but no window that finds it
    covers all of the page's text (`the Art-Surgeon was here` for `Surgeon was`). A cell is its
    whole text, so a
    table cell for the gold is not asked of such a page: the whole-cell rule itself."""
    out, g, rules = chain.tokens_of_output(page), chain.tokens_of_gold(gold), text_claims.claim_rules(gold)
    if not chain.match(g, out, chain.WORDS, 0, rules=rules):
        return False
    with chain.spanning():
        return not chain.match(g, out, chain.WORDS, 0, rules=rules)


def claim_verdicts(gold: str, page: str) -> dict[str, bool]:
    """What each claim family says of `gold` on the page `page` (html): `present` finds it, `repeat` counts at
    least one copy, `order` finds it as a `before` text before a trivial `after`; for a gold that is a bare
    number, a number claim too."""
    out = {
        "present": passes(text_test(gold), page),
        "repeat": not passes(repeat_runner.Repeat(text_claims.Text(gold, 0), 0), page),
        "order": passes(text_claims.Order(gold, "Zed", 0), f"{page}<p>Zed</p>"),
        # absent is the negation of present
        "absent": not passes(text_claims.Present(text_claims.Text(gold, 0), absent=True), page),
    }
    # a cell is its whole text: a page that holds more text than the gold has no cell for it
    if not _holds_more(gold, page):
        out["table_cell"] = cell_passes(cell_test(gold), f"<table><tr><td>{page}</td></tr></table>")
    if re.fullmatch(r"[-+]?\d[\d,. ]*\d|\d", gold):
        out["number"] = passes(text_claims.Present(text_claims.Number(gold)), page)
        out["repeat_number"] = not passes(repeat_runner.Repeat(text_claims.Number(gold), 0), page)
    return out


def _strike(tag: str, run: str) -> str:
    return f"<{tag}>{run}</{tag}>"


_ALIKE: list[tuple[str, str]] = []
for _t in ("del", "s", "strike"):
    for _run in ("wrong", "wrong text", "wrong text that is long here", "x" * 21, "abcdefghij klmnopqrs"):
        _ALIKE += [
            ("Smith and Jones", f"Smith {_strike(_t, _run)} and Jones"),
            (f"Smith {_run} and Jones", f"Smith {_strike(_t, _run)} and Jones"),
            ("Smith and Jones", f"Smith{_strike(_t, _run)} and Jones"),
            ("Smith and Jones", f"{_strike(_t, _run)}{_strike(_t, 'again')} Smith and Jones"),
        ]
for _w in ("tiny", "t", "abcdefghijkl", "abcdefghijklm", "two words"):
    for _g in ("this little entry", "this tiny entry", "this entry", f"this {_w} entry"):
        _ALIKE += [
            (_g, f"this <del>little</del><sup>{_w}</sup> entry"),
            (_g, f"this <s>little</s> <sup>{_w}</sup> entry"),
            (_g, f"this little <sup>{_w}</sup> entry"),
            (_g, f"this little <sub>{_w}</sub> entry"),
        ]
for _m in ("1", "abc", "abcd", "wrong text", "A.B", "12"):
    for _p in (
        f"Smith<sup>{_m}</sup> and Jones",
        f"Smith <sup>{_m}</sup> and Jones",
        f"Smith<sub>{_m}</sub> and Jones",
        f"Smith <sub>{_m}</sub> and Jones",
    ):
        _ALIKE += [("Smith and Jones", _p), (f"Smith{_m} and Jones", _p), (f"Smith {_m} and Jones", _p)]
_ALIKE += [
    ("(n = 15)", "($ n=15 $)"),
    ("(n = 15)", "($ n=16 $)"),
    ("p < 0.05", "$p < 0.05 $"),
    ("on 15th June", "on 15$ ^{th} $ June"),
    ("on 15th June", "on 15$ ^{st} $ June"),
    ("Line Regulation", "Line ..... Regulation"),
    ("Line Regulation", "Line … Regulation"),
    ("Line Regulation", "Line .. Regulation"),
    ("Line Regulation", "Line Regulation ....."),
    ("Line Regulation", "Line.....Regulation"),
    ("LineRegulation", "Line ..... Regulation"),
    ("AB 12 14 CD", "<p>AB 12</p><p>14 CD</p>"),
    ("AB 1214 CD", "<p>AB 12</p><p>14 CD</p>"),
    ("AB 12 14 CD", "AB 12<br>14 CD"),
    ("10 kg", "<p>10</p><p>kg</p>"),
    ("1, 2", "<p>1,</p><p>2</p>"),
    ("1; 2", "<p>1;</p><p>2</p>"),
    ("1: 2", "<p>1:</p><p>2</p>"),
    ("1.5, 2.5", "<p>1.5,</p><p>2.5</p>"),
    ("1,2", "<p>1,</p><p>2</p>"),
    ("1, 2", "<p>1,</p><p>3</p>"),
    ("\u2212 0.687", "<p>\u2212<br>0.687</p>"),
    ("\u2212 0.687", "<p>\u2212</p><p>0.687</p>"),
    ("+ 5", "<p>+<br>5</p>"),
    ("- 5", "<p>-</p><p>5</p>"),
    ("\u2013 0.40", "<div>\u2013</div><div>0.40</div>"),
    ("\u22120.687", "<p>\u2212</p><p>0.687</p>"),
    ("\u2212 0.687", "<p>\u2212</p><p>0.688</p>"),
    ("$ 422,091", "<table><tr><td>$</td><td>422,091</td></tr></table>"),
    ("$422,091", "<table><tr><td>$</td><td>422,091</td></tr></table>"),
    ("$ 422,091", "<p>$</p><p>422,091</p>"),
    ("$ 422,091", "<p>$<br>422,091</p>"),
    ("11 Further", "⑪ Further"),
    ("⑪ Further", "11 Further"),
    ("12 Further", "⑪ Further"),
    ("Surgeon was", "the Art-Surgeon was here"),
    ("toxic here", "it is non-toxic here"),
    ("Direktur Politeknik", "U-Direktur Politeknik"),
    ("Report was", "ABC-Report was"),
    ("Surgeon", "Art-Surgeons"),
    ("compose peace", "to compose peace- makers"),
    ("677", "$677"),
    ("150", "USD 150 billion"),
    ("12", "12 kg"),
    ("12", "12.5 kg"),
    ("12", "12%"),
    ("677", "$6770"),
    ("677", "x677kg"),
    ("1,240", "1,240¹"),
    ("12", "1<sup>2</sup>"),
    ("Name 1", "Name <sup>1</sup>"),
    ("Name 1", "Name <sup>2</sup>"),
    ("Centre - KK0000", "x - KK$^{0}$000"),
    ("Centre - KK0000", "Centre - KK$^{0}$000"),
    ("12 345", "12 345 €"),
    ("12 345", "12 345 USD"),
    ("12 345", "12 345€"),
    ("10 000", "10 000€"),
    ("1.234,5", "1.234,5 €"),
    ("1.234,5", "1.234,5 USD"),
    ("12 345", "12 3456 €"),
    ("1.234,5", "1.234,56 €"),
    ("2 345", "12 345 €"),
    ("g L−1", "g L<sup>−1</sup>"),
    ("g L−1", "g L⁻¹"),
    ("g L−1", "g L<sup>-1</sup>"),
    ("g L⁻¹", "g L−1"),
    ("W m−2", "W m<sup>−2</sup>"),
    ("m s−2", "m s<sup>−2</sup>"),
    ("L h−1", "L h<sup>-1</sup>"),
    ("5 g L−1", "5 g L<sup>−1</sup>"),
    ("mol L−1", "mol L<sup>−1</sup>"),
    ("g L−2", "g L<sup>−1</sup>"),
    ("g L−1", "g L<sup>−2</sup>"),
    ("W m−2", "W m<sup>−1</sup>"),
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{mol}$"),
    ("3 kJ·mol", "$3 \\mathrm{kJ} \\cdot \\mathrm{mol}$"),
    ("3 kJ·mol", "$3 \\text{kJ}\\cdot\\text{mol}$"),
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{kg}$"),
    ("−252.79 kJ·mol⁻¹", "$-252.79 \\text{ kJ} \\cdot \\text{mol}^{-1}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-1}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-2}$"),
    ("at ~ 1 bar", "at \u223c 1 bar"),
    ("at ~ 1 bar", "at $\\sim 1$ bar"),
    ("a \u223c b", "a ~ b"),
    ("at ~ 1 bar", "at \uff5e 1 bar"),
    ("at ~ 1 bar", "at - 1 bar"),
    ("at ~ 1 bar", "at \u2248 1 bar"),
    ("Mg(OH)\u2082 x", "Mg(OH)2 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)3 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)<sub>2</sub> x"),
    ("pH\u2082", "pH2"),
    ("CaCO\u2083", "CaCO3"),
    ("Al\u2082(SO\u2084)\u2083 x", "Al2(SO4)3 x"),
    ("48: 105-9.", "48:105-9."),
    ("48:105-9.", "48: 105-9."),
    ("1: 2", "1:2"),
    ("1:2", "1: 2"),
    ("12:30", "12: 30"),
    ("1:2", "1: 3"),
]
_ALIKE = [(g, f"<p>{p}</p>" if not p.startswith("<") else p) for g, p in _ALIKE]


@relation(
    HOLDS,
    domain=f"{len(_ALIKE)} (gold, page) pairs drawn from every optional reading: struck runs within and "
    "beyond the cap, raised and lowered runs, interlined corrections, inline math, interior and "
    "trailing leaders, block breaks between numbers, after a list separator and after a sign, a "
    "currency sign split from its number, enclosed numerals, hyphen edges, a number inside a "
    "quantity, a raised digit inside a digit run, a trailing currency after a grouped number, a "
    "signed exponent after a one-letter unit, a blank after a colon between numbers, a product of units in "
    "TeX text groups around a middle dot, every spelling of the tilde, a lowered digit "
    "after a closing bracket",
)
def test_every_claim_reads_the_page_alike():
    """For a gold text and a page, `present` finds the text if and only if `repeat` counts at least
    one copy and
    `order` finds it as a `before` text with a trivial `after`, an `absent` claim on it fails (absent is the
    negation of present), and a table cell that is the text holds it; for a gold that is a bare
    number, a number
    claim (`present` and `repeat`) agrees too. Relation locators of a cell are not part of it. [M314]
    Why it matters for a score: one page read one way: a claim family that reads an optional reading (a struck
    run, a raised run, a leader, a break) differently from the others scores the same output two ways."""
    bad = []
    for gold, page in _ALIKE:
        v = claim_verdicts(gold, page)
        if len(set(v.values())) != 1:
            bad.append((gold, page, v))
    assert not bad, f"{len(bad)} disagreements: {bad[:8]}"


@every_real_test(
    {"M314": "present tests"},
    note="every real text test's answer page, bare and with struck and raised runs around it",
)
def test_every_real_text_test_reads_alike_in_every_claim_family():
    """On the answer page of every real text test, bare and with a struck run and a raised run written around
    it, `present`, `repeat` and `order` agree on the test's text, and a number claim agrees for a bare number.
    [M314]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(TEXT):
        if t.params.absent:
            continue
        page = answer_page(t.params)
        for variant in (
            page,
            f"<p><s>zz</s></p>{page}<p><del>qq 9</del><sup>x</sup></p>",
            f"<p>zz<sup>abcd efg</sup></p>{page}",
        ):
            v = claim_verdicts(t.params.content.text, variant)
            if len(set(v.values())) != 1:
                bad.append((t.id, v))
    assert not bad, f"{len(bad)} disagreements: {bad[:6]}"
