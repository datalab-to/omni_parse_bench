"""Text-matching laws (`chain.md`, `present-text.md`, `order.md`, `repeat.md`, `present-absent.md`):
edit budgets, word edges, order/repeat, `present`/`absent` duality, `every_copy`, wraps, and leaders."""

import random
import re
import string

import pytest
import regex
import unicodedata2 as unicodedata
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from support import schema_form
from support.answers import TESTS
from support.shard import pool_shard
from support.witness import witness_check

from metamorphic.common import (
    CELL,
    ORDER,
    REPEAT,
    TEXT,
    answer_page,
    escaped,
    passes,
    text_strings,
)
from metamorphic.common import (
    cell_passes as _fs_cell_passes,
)
from metamorphic.common import (
    cell_test as _fs_cell_test,
)
from metamorphic.common import (
    reads as _fs_reads,
)
from metamorphic.common import (
    rows_html as _fs_rows_html,
)
from metamorphic.common import (
    ru_a as _ru_a,
)
from metamorphic.common import (
    ru_parse as _ru_parse,
)
from metamorphic.common import (
    ru_verdicts as _ru_verdicts,
)
from metamorphic.common import (
    td as _fs_td,
)
from metamorphic.common import (
    text_test as _fs_text_test,
)
from metamorphic.common import (
    th as _fs_th,
)
from metamorphic.test_cross_type_invariances import claim_verdicts
from metamorphic.test_scripts_and_optional import _says_what_it_recorded
from omni_parse_bench import chain
from omni_parse_bench.chain import equiv
from omni_parse_bench.chain.cell_build.units import glued_unit_start, is_unit_token
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import fold, views
from omni_parse_bench.reading.classes import CHECKBOX_KEY, CHECKED_KEY, CROSS_KEY, TICK_KEY, UNCHECKED_KEY
from omni_parse_bench.reading.reader import combs
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    ops,
    repeat,
    runners,
    schema,
    table_cells,
    table_shape,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import (
    repeat as repeat_runner,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests

# --- test_text_matching


def phrase(words):
    return st.lists(st.sampled_from(words), min_size=1, max_size=3).map(" ".join)


# ------------------------------------------------------------------------------------- edit budget


def with_edits(text: str, rnd: random.Random, k: int) -> str:
    """`text` with k random edits: a character replaced by '#', a '#' inserted, or a character deleted."""
    out = list(text)
    for _ in range(min(k, len(out))):
        i = rnd.randrange(len(out))
        match rnd.choice("sid"):
            case "s":
                out[i] = "#"
            case "i":
                out.insert(i, "#")
            case _:
                del out[i]
    return "".join(out)


ANCHOR = "lorem ipsum dolor sit amet"
FIXED = (1, 8, 14)  # non-adjacent inner letters of ANCHOR
INNER = [i for i, c in enumerate(ANCHOR) if c != " " and 0 < i < len(ANCHOR) - 1]  # its 22 inner letters
KINDS = ("present", "order", "table_cell")


def edited(mode: str, positions) -> str:
    """ANCHOR with the letters at `positions` replaced by '#' (`sub`), each preceded by an inserted 'z'
    (`insert`), or deleted (`delete`)."""
    return "".join(
        {"sub": "#", "insert": "z" + c, "delete": ""}[mode] if i in positions else c
        for i, c in enumerate(ANCHOR)
    )


def verdicts(kind: str, written: str, padded: bool = False) -> list[bool]:
    """The verdicts at max_diffs 0..6 of a `kind` test for ANCHOR on a page that writes it as `written`: alone
    in a paragraph (`padded`: between other words, for present), before a paragraph 'tail' (order), or as
    the one cell of a table (table_cell)."""
    pad = "qq vv " if padded else ""
    make, page = {
        "present": (
            lambda k: schema.Present(schema.Text(ANCHOR, k)),
            f"<p>{pad}{written}{pad[::-1]}</p>",
        ),
        "order": (lambda k: text_claims.Order(ANCHOR, "tail", k), f"<p>{written}</p><p>tail</p>"),
        "table_cell": (
            lambda k: table_cells.TableCell(ANCHOR, {}, k),
            f"<table><tr><td>{written}</td></tr></table>",
        ),
    }[kind]
    return [passes(make(k), page) for k in range(7)]


def needs_exactly(got: list[bool], j: int) -> bool:
    """Whether verdicts at budgets 0..6 fail below j and pass from j on: the budget is j edits, exactly."""
    return not any(got[:j]) and all(got[j:])


@given(st.sampled_from([*TEXT, *ORDER, *CELL]), st.integers(0, 3), st.randoms(use_true_random=False))
def test_a_test_that_passes_with_k_edits_allowed_passes_with_more(t, edits, rnd):
    """A text, order or table_cell test that passes with k edits allowed also passes with k + 1, and passes on
    its own answer at its own max_diffs. And on one fixed 26-character text with j = 0 to 3 of its inner
    letters edited, the budget needed is exactly j: for j substitutions in present, order and table_cell; for
    j inserted or j deleted letters in order; for j deleted letters inside a longer line in present.
    Why it matters for a score: a larger edit budget may only forgive more, never fail a page it passed."""
    # Given a test, and a page holding its answer written `edits` edits off
    p = t.params
    if isinstance(p, schema.Present):
        garbled = p._replace(content=p.content._replace(text=with_edits(p.content.text, rnd, edits)))
    elif isinstance(p, text_claims.Order):
        garbled = p._replace(before=with_edits(p.before, rnd, edits), after=with_edits(p.after, rnd, edits))
    else:
        garbled = p._replace(cell=with_edits(p.cell, rnd, edits))
    page = answer_page(garbled)

    # When the test is run with max_diffs 0, 1, ..., 6
    def budget(k):
        return (
            p._replace(content=p.content._replace(max_diffs=k))
            if isinstance(p, schema.Present)
            else p._replace(max_diffs=k)
        )

    # Reuse the page readings across budgets, as when scoring a page's tests together.
    with chain.page_run():
        got = [passes(budget(k), page) for k in range(7)]
    # Then once it passes it keeps passing; with no edit it passes at its own budget (the gold's max_diffs)
    assert got == sorted(got), got
    if edits == 0:
        assert got[p.content.max_diffs if isinstance(p, schema.Present) else p.max_diffs]
    # And on the fixed text j = `edits` edits off, no budget below j passes ("always pass" fails here) and
    # budget j passes (table_cell too: it gets the same float slack as present)
    at = FIXED[:edits]
    exact = [
        *((k, "sub", False) for k in KINDS),
        ("order", "insert", False),
        ("order", "delete", False),
        ("present", "delete", True),
    ]
    for kind, mode, padded in exact:
        with chain.page_run():
            got = verdicts(kind, edited(mode, at), padded)
        with witness_check(locals()):
            assert needs_exactly(got, edits), (kind, mode, got)


def forgives(kind: str, mode: str, positions, padded: bool) -> None:
    """The budget a `kind` test needs for ANCHOR with the letters at `positions` inserted or deleted is
    exactly their number."""
    got = verdicts(kind, edited(mode, positions), padded)
    assert needs_exactly(got, len(positions) + whole_words_deleted(mode, positions)), (
        edited(mode, positions),
        got,
    )


def whole_words_deleted(mode: str, positions) -> int:
    """The space charge (space_charged): a deleted gold word also pays its space, so each ANCHOR word whose
    letters are all deleted costs one edit more than its letters."""
    if mode != "delete":
        return 0
    spans, start = [], 0
    for word in ANCHOR.split(" "):
        spans.append(range(start, start + len(word)))
        start += len(word) + 1
    return sum(all(i in positions for i in span) for span in spans)


EDITS_DOMAIN = (
    "1-4 of the 22 inner letters of a fixed 26-character text, each deleted or with a 'z' inserted before it"
)


@example(mode="insert", positions={7, 15, 24}, padded=False)
@given(
    st.sampled_from(["insert", "delete"]),
    st.sets(st.sampled_from(INNER), min_size=1, max_size=4),
    st.booleans(),
)
def test_present_needs_one_edit_per_inserted_or_deleted_letter(mode, positions, padded):
    """A present test for a fixed 26-character text, on a page with j = 1 to 4 letters inserted into it or
    deleted from it, fails with every budget below j and passes with budget j, one more when the deletion
    takes a whole word, which pays its space too (SP).
    Why it matters for a score: max_diffs says how many edits a page may make; a page that makes more must
    fail."""
    # Given the text with j letters inserted or deleted; When the present test runs with budgets 0..6
    # Then it fails below j and passes from j on
    forgives("present", mode, positions, padded)


def test_present_charges_the_edits_it_once_forgave():
    """Present charges the edit distance on edge and transposition cases: 3 inserted letters need budget 3;
    3 letters deleted at the end need 3; 3 letters substituted at a page boundary need 3; a letter moved
    3 places needs 2; two adjacent letters swapped need 1."""

    def verdicts(gold, page):
        return [passes(schema.Present(schema.Text(gold, k)), f"<p>{page}</p>") for k in range(5)]

    # Given a gold, and a page that edits it; When the budget runs from 0 to 4
    # Then letters inserted, or deleted at its end, need one edit each
    assert needs_exactly(verdicts(ANCHOR, "lorem izpsum dolqor sit amjet"), 3)
    assert needs_exactly(verdicts(ANCHOR, "lorem ipsum dolor sit a"), 3)
    # And 3 substituted letters need 3, wherever the text sits in the page text
    for page in ("abc xxxem ipsum", "lorem ipxxx abc", "abc xxxem ipsum dolor"):
        with witness_check(locals()):
            assert needs_exactly(verdicts("lorem ipsum", page), 3), page
    # And a letter moved 3 places needs its edit distance, 2
    assert needs_exactly(verdicts("abcdefgh", "zz acdebfgh zz"), 2)
    # And two adjacent letters swapped need 1
    assert needs_exactly(verdicts("abcdefgh", "zz abdcefgh zz"), 1)


@example(mode="insert", positions={7, 15, 24})
@given(st.sampled_from(["insert", "delete"]), st.sets(st.sampled_from(INNER), min_size=1, max_size=4))
def test_table_cell_needs_one_edit_per_inserted_or_deleted_letter(mode, positions):
    """A table_cell test for a fixed 26-character cell, on a table whose cell has j = 1 to 4 letters inserted
    or deleted, fails with every budget below j and passes with budget j."""
    # Given the cell with j letters inserted or deleted; When the table_cell test runs with budgets 0..6
    # Then it fails below j and passes from j on
    forgives("table_cell", mode, positions, False)


# ------------------------------------------------------------------------------------------- order

# Short items too: on a page 'x ab', 'x' is two characters before 'ab', which a check with slack would accept.
BEFORE_WORDS, AFTER_WORDS = ["lorem", "ipsum", "dolor", "ab"], ["quis", "vel", "amet", "x"]


@example(before="ab", after="x", in_one_paragraph=True)
@given(phrase(BEFORE_WORDS), phrase(AFTER_WORDS), st.booleans())
def test_swapping_two_items_fails_order_but_not_present(before, after, in_one_paragraph):
    """Swapping two texts with no word in common on a page fails the order test of the two and passes the
    present test of each.
    Why it matters for a score: order grades reading order, and present does not."""
    # Given two texts with no word in common, on one line or in two paragraphs
    page = (lambda a, b: f"<p>{a} {b}</p>") if in_one_paragraph else (lambda a, b: f"<p>{a}</p><p>{b}</p>")
    # When the page holds them in that order, then swapped; Then order(before, after) passes, then fails
    assert passes(text_claims.Order(before, after, 0), page(before, after))
    assert not passes(text_claims.Order(before, after, 0), page(after, before))
    # And each text passes present in either order
    for html in (page(before, after), page(after, before)):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(before, 0)), html)
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(after, 0)), html)


AB = st.lists(st.text("ab", min_size=1, max_size=3), min_size=1, max_size=2).map(" ".join)


def order_verdicts(before: str, after: str, page: str) -> list[bool]:
    """The verdicts of order(before, after) on a paragraph `page`, at each budget below both items'
    lengths."""
    return [
        passes(text_claims.Order(before, after, k), f"<p>{page}</p>")
        for k in range(min(len(chain.fold_text(before)), len(chain.fold_text(after))))
    ]


FILLER = st.lists(st.text("ab", min_size=1, max_size=3), max_size=2).map(" ".join)


@example(before="a a", after="a a", gaps=("", "", ""))
@given(AB, AB, st.tuples(FILLER, FILLER, FILLER))
def test_an_order_test_that_passes_on_exact_copies_passes_with_any_budget(before, after, gaps):
    """An order test passes, with every budget below its items' lengths, on a page that writes both items
    exactly and in order, with other words around them: short strings of `a`, `b` and spaces, which overlap.
    Why it matters for a score: an edit to spend may only forgive more; it must not hide an exact copy that
    passes."""
    # Given a page of words that holds `before`, then `after`, written exactly
    x, y, z = gaps
    page = " ".join(filter(None, [x, before, y, after, z]))
    # When the test runs with each budget; Then every verdict passes
    assert all(got := order_verdicts(before, after, page)), (page, got)


@example(before="aa", after="a ba", page="b b a ab ab")
@given(AB, AB, st.lists(st.text("ab", min_size=1, max_size=3), min_size=1, max_size=5).map(" ".join))
def test_an_order_test_that_passes_with_k_edits_passes_with_more(before, after, page):
    """An order test of short strings of `a`, `b` and spaces that passes with k edits allowed also passes with
    k + 1, on any page of such strings."""
    # Given two items and a page; When the budget grows; Then once the test passes it keeps passing
    got = order_verdicts(before, after, page)
    assert got == sorted(got), got


# ------------------------------------------------------------------------------------------ repeat


def page_with_lines(text: str, n: int, rnd: random.Random) -> str:
    """A page of n paragraphs holding `text` and three of filler words, shuffled."""
    items = [escaped(text)] * n + [rnd.choice(["foo", "bar", "baz"]) for _ in range(3)]
    rnd.shuffle(items)
    return "".join(f"<p>{x}</p>" for x in items)


@given(
    phrase(["lorem", "ipsum", "dolor", "amet", "sed", "ut", "A7", "x9"]),
    st.integers(1, 4),
    st.randoms(use_true_random=False),
)
def test_repeat_needs_exactly_its_count(text, n, rnd):
    """A repeat test of n passes on a page with its text on n lines, and fails with n + 1 or n - 1.
    Why it matters for a score: repeat is the one test that catches a duplicated or a dropped line."""
    # Given a repeat test of n; When the page holds its text on n lines, among filler lines; Then it passes
    r = repeat.Repeat(schema.Text(text, 0), n)
    assert passes(r, page_with_lines(text, n, rnd))
    # When on n + 1 or n - 1 lines; Then it fails
    assert not passes(r, page_with_lines(text, n + 1, rnd))
    assert not passes(r, page_with_lines(text, n - 1, rnd))


@given(
    st.sampled_from(["一年里的第", "资料来源", "ประเทศ", "ការ", "ありがとう", "ab", "1", "第12"]),
    st.sampled_from(["一", "か", "ก", "ក"]),
    st.sampled_from(["x", "Я", "7", "é", "Ω"]),
    st.booleans(),
    st.integers(1, 3),
)
def test_repeat_counts_a_copy_beside_a_script_written_without_spaces(text, unspaced, spaced, before, n):
    """A repeat test counts each copy of its text that has a letter of a script written without spaces (Han,
    kana, Hangul, Thai, Khmer) glued to either end, and counts exactly the copies `present` finds that have a
    letter or digit of a spaced script (Latin, Cyrillic, Greek) glued there.
    Why it matters for a score: a line that starts with the same words in Chinese or Thai has no space to end
    its word, so requiring one scored every system 0 on such a test; repeat counts the places `present` finds
    (chain windows), so a text whose glued end is itself of an unspaced script (`一年里的第x`) is found and
    counted there."""
    # Given n lines each holding the text with a neighbor glued before or after it
    glue = lambda c: f"{c}{text}" if before else f"{text}{c}"
    r = repeat.Repeat(schema.Text(text, 0), n)

    def counted(neighbor: str) -> bool:
        """Whether a test of n passes on n lines with the neighbor glued; and whether `present` finds the text
        on such a line: repeat counts exactly the places `present` finds, so the two agree."""
        line = glue(neighbor)
        found = text_claims.found(schema.Text(text, 0), views.html(f"<p>{line}</p>"))[0]
        assert passes(r, "".join(f"<p>{line}</p>" for _ in range(n))) == found
        return found

    # When the neighbor is of an unspaced script; Then every copy counts (`present` does not find a Thai or
    # Khmer text after a Han, kana or Hangul letter glued before it, so there none counts)
    unspaced_counts = counted(unspaced)
    assert unspaced_counts or (before and text[0] in "ประเทศការ")
    # When it is of a spaced script; Then it counts where `present` finds the text on that line, and
    # nowhere else
    counted(spaced)


@given(st.sampled_from(REPEAT), st.randoms(use_true_random=False))
def test_repeat_needs_exactly_its_count_on_loaded_tests(t, rnd):
    """The same holds for each loaded repeat test and its own text and count."""
    # Given a loaded repeat test; When its text is on exactly its count of lines, or one more or fewer
    # Then it passes, then fails twice
    p = t.params
    assert passes(p, page_with_lines(p.content.text, p.expected_count, rnd))
    assert not passes(p, page_with_lines(p.content.text, p.expected_count + 1, rnd))
    assert not passes(p, page_with_lines(p.content.text, p.expected_count - 1, rnd))


# ------------------------------------------------------------------------- a word broken at a hyphen

LOWER = st.text(string.ascii_lowercase, min_size=2, max_size=6)
GLUE = st.sampled_from(["<br>", " ", "\n", "<br> "])


def broken_word_check(kind: str, left: str, right: str, glue: str, in_gold: bool = False):
    """The test of kind `kind` for 'left-right', and the page holding the word broken after its hyphen by
    `glue`; with `in_gold`, the test for the word broken by a space and the page holding 'left-right'."""
    word, broken = f"{left}-{right}", f"{left}-{glue}{right}"
    if in_gold:
        word, broken = f"{left}- {right}" if glue else word, word
    return {
        "present": (schema.Present(schema.Text(word, 0)), f"<p>{broken}</p>"),
        "order": (text_claims.Order(word, "tail", 0), f"<p>{broken}</p><p>tail</p>"),
        "repeat": (repeat.Repeat(schema.Text(word, 0), 1), f"<p>{broken}</p>"),
        "table_cell": (table_cells.TableCell(word, {}, 0), f"<table><tr><td>{broken}</td></tr></table>"),
    }[kind]


@example(left="aa", right="bb", glue="<br>")
@example(left="aa", right="bb", glue=" ")
@given(LOWER, LOWER, GLUE)
def test_present_finds_a_hyphenated_word_broken_at_its_hyphen(left, right, glue):
    """A present test for a hyphenated word of two lowercase ASCII parts of 2-6 letters passes on a page that
    breaks it after its hyphen (with `<br>`, a space or a newline).
    Why it matters for a score: a line break inside 'self-aware' is layout, not a misread word."""
    # Given a test for 'left-right'; When the page holds it whole, then broken after the hyphen
    # Then both pass
    for g in ("", glue):
        params, page = broken_word_check("present", left, right, g)
        with witness_check(locals()):
            assert passes(params, page), page


@pytest.mark.parametrize("kind", ["order", "repeat", "table_cell"])
@example(left="aa", right="bb", glue="<br>")
@example(left="aa", right="bb", glue=" ")
@given(LOWER, LOWER, GLUE)
def test_other_text_tests_find_a_hyphenated_word_broken_at_its_hyphen(kind, left, right, glue):
    """Order, repeat and table_cell tests for a hyphenated word pass when it breaks after the hyphen, and a
    test whose gold holds the word broken after its hyphen passes on the word whole."""
    # Given a test for 'left-right'; When the page holds it whole, then broken after the hyphen
    # Then both pass; and a test for 'left- right' passes on 'left-right'
    # Expected flip: no unit dictionary, see reader.md (no WRAP_CLOSED dictionary; dropped WRAP_CLOSED
    # exclusion)
    for g, in_gold in (("", False), (glue, False), (glue, True)):
        params, page = broken_word_check(kind, left, right, g, in_gold)
        with witness_check(locals()):
            assert passes(params, page), (params, page)


# -------------------------------------------------------------------- a digit glued to an answer


def digit_glued(text: str, d: str) -> list[str]:
    """`text` with the digit d glued before it if it starts with a digit, and after it if it ends with one."""
    s = text.strip()
    return [*([d + s] if s[0].isdigit() else []), *([s + d] if s[-1].isdigit() else [])]


def glued_pages(p, d: str) -> list[str]:
    """Pages holding the answer of a text, order or repeat test with the digit d glued to a digit end."""
    if isinstance(p, schema.Present):
        return [f"<p>{escaped(g)}</p>" for g in digit_glued(p.content.text, d)]
    if isinstance(p, text_claims.Order):
        return [
            *(f"<p>{escaped(g)}</p><p>{escaped(p.after)}</p>" for g in digit_glued(p.before, d)),
            *(f"<p>{escaped(p.before)}</p><p>{escaped(g)}</p>" for g in digit_glued(p.after, d)),
        ]
    return [
        "".join(f"<p>{escaped(g)}</p>" for _ in range(p.expected_count))
        for g in digit_glued(p.content.text, d)
    ]


def digit_edged(tests):
    """The tests with an ASCII string that starts or ends with a digit."""

    def edged(p):
        strings = (
            [p.content.text]
            if isinstance(p, schema.Present)
            else [p.before, p.after]
            if isinstance(p, text_claims.Order)
            else [p.content.text]
        )
        return any((x := s.strip()) and x.isascii() and (x[0].isdigit() or x[-1].isdigit()) for s in strings)

    # an absent test is left out: a glued digit makes the reading not found, so an absent test passes it
    return [t for t in tests if edged(t.params) and not getattr(t.params, "absent", False)]


DIGIT_EDGED = {"present": digit_edged(TEXT), "order": digit_edged(ORDER), "repeat": digit_edged(REPEAT)}


@given(st.integers(1, 99999), st.integers(0, 2), st.booleans(), st.sampled_from("0123456789"))
def test_a_digit_glued_to_a_text_that_ends_in_a_digit_fails_present(n, k, front, d):
    """A text test whose ASCII text starts or ends with a number fails with an ASCII digit glued to that
    number, with 0 to 2 edits allowed (real tests: their own max_diffs).
    Why it matters for a score: '2019' must not pass on '20190', even with edits allowed."""
    # Given a text test for '{n} alpha' or 'alpha {n}' with 0 to 2 edits allowed: it passes on its text
    text = f"{n} alpha" if front else f"alpha {n}"
    p = schema.Present(schema.Text(text, k))
    assert passes(p, f"<p>{text}</p>")
    # When a digit is glued to the number, in the same word; Then it fails
    assert not passes(p, f"<p>{d + text if front else text + d}</p>")


@given(st.integers(1, 99999), st.integers(1, 3), st.booleans(), st.sampled_from("0123456789"))
def test_a_digit_glued_to_a_line_that_ends_in_a_digit_fails_repeat(n, count, front, d):
    """A repeat test whose ASCII line starts or ends with a number fails with an ASCII digit glued to that
    number."""
    # Given a repeat test of '{n} alpha' or 'alpha {n}': it passes on its lines
    text = f"{n} alpha" if front else f"alpha {n}"
    glued = d + text if front else text + d
    r = repeat.Repeat(schema.Text(text, 0), count)
    assert passes(r, "".join(f"<p>{text}</p>" for _ in range(count)))
    # When a digit is glued to each line's number; Then it fails
    assert not passes(r, "".join(f"<p>{glued}</p>" for _ in range(count)))


@pytest.mark.parametrize("kind", ["present", "repeat"])
@given(d=st.sampled_from("0123456789"), data=st.data())
def test_a_digit_glued_to_a_loaded_digit_edged_test_fails_it(kind, d, data):
    """The same holds for each loaded text and repeat test whose ASCII string starts or ends with a digit, at
    its own max_diffs."""
    assert DIGIT_EDGED[kind], f"no digit-edged {kind} test is loaded"
    # Given a loaded test whose text has a digit at an end; When a digit is glued there; Then it fails
    t = data.draw(st.sampled_from(DIGIT_EDGED[kind]))
    assert not any(passes(t.params, page) for page in glued_pages(t.params, d))


@example(n=1, d="1", front=True, glue_before=True)
@given(st.integers(1, 8), st.sampled_from("0123456789"), st.booleans(), st.booleans())
def test_a_digit_glued_to_an_order_item_that_ends_in_a_digit_fails_order(n, d, front, glue_before):
    """An order test whose ASCII items start or end with a number passes on its items, and fails with an
    ASCII digit glued to either number.
    Why it matters for a score: item '1.' must not be found in '11.'; the same for items that end in a
    digit."""
    # Given an order test of two numbered items
    before, after = (f"{n}. alpha", f"{n + 1}. beta") if front else (f"alpha {n}", f"beta {n + 1}")
    assert passes(text_claims.Order(before, after, 0), f"<p>{before}</p><p>{after}</p>")
    # When a digit is glued to the number of one item, in the same word; Then it fails
    glued = (lambda x: d + x) if front else (lambda x: x + d)
    page = f"<p>{glued(before)}</p><p>{after}</p>" if glue_before else f"<p>{before}</p><p>{glued(after)}</p>"
    assert not passes(text_claims.Order(before, after, 0), page)


@example(left="self", right="aware", n=40, d="0", front=False)
@given(LOWER, LOWER, st.integers(1, 999), st.sampled_from("0123456789"), st.booleans())
def test_a_digit_glued_to_a_number_fails_present_when_a_word_breaks_at_its_hyphen(left, right, n, d, front):
    """A text test with no edits allowed for a hyphenated word and a number (`self-aware 40`, `40 self-aware`)
    passes on a page that breaks the word after its hyphen, and fails there with an ASCII digit glued to the
    number.
    Why it matters for a score: the hyphen fallback must judge the number's edge as the main match does; '40'
    must not pass on '400'."""
    # Given a text test for a hyphenated word and a number, and the page with the word broken at its hyphen
    word, broken = f"{left}-{right}", f"{left}- {right}"
    text, page, glued = (
        (f"{n} {word}", f"{n} {broken}", f"{d}{n} {broken}")
        if front
        else (f"{word} {n}", f"{broken} {n}", f"{broken} {n}{d}")
    )
    p = schema.Present(schema.Text(text, 0))
    # When the number is as written; Then it passes. When a digit is glued to it; Then it fails
    assert passes(p, f"<p>{page}</p>")
    assert not passes(p, f"<p>{glued}</p>")


@example(word="Total", n=40, d="0", k=1, glued_first=True)
@given(
    st.sampled_from(["Total", "Fee", "Item no", "x"]),
    st.integers(10, 999),
    st.sampled_from("0123456789"),
    st.integers(1, 2),
    st.booleans(),
)
def test_a_copy_with_a_digit_glued_does_not_veto_a_match_elsewhere(word, n, d, k, glued_first):
    """A text test with 1 or 2 edits allowed (`Total: 40`) that passes on a paragraph one letter off
    (`qotal: 40`) still passes when another paragraph holds its text with a digit glued (`Total: 400`), before
    or after it.
    Why it matters for a score: one acceptable copy anywhere on the page is enough; a rejected copy elsewhere
    must not cancel it."""
    # Given a text test with an edit to spend, and a paragraph one letter off that passes it
    text = f"{word}: {n}"
    near = f"q{word[1:]}: {n}"
    p = schema.Present(schema.Text(text, k))
    assert passes(p, f"<p>{near}</p>")
    # When a paragraph holds the text with a digit glued, before or after; Then it still passes
    glued = f"<p>{text}{d}</p>"
    assert passes(p, glued + f"<p>{near}</p>" if glued_first else f"<p>{near}</p>" + glued)


# ------------------------------------------------------------------------ numbers within an edit budget

WORDS = ["Total", "page", "Item", "Figure", "Room"]  # longer than any budget, so no word is edited away
PART = st.one_of(st.sampled_from(WORDS), st.integers(0, 9999).map(str))


def number_changes(s: str, budget: int = 0) -> list[str]:
    """`s` with one ASCII number (a maximal run of 0-9) changed: its last digit changed, a digit added or
    dropped, split by a space or a point, or joined to the next number one character after it; every way. With
    an edit to spend (`budget`), a lone character that is no blank is one ordinary cell to drop or
    add, so those
    two ways are left out."""
    runs = list(re.finditer(r"[0-9]+", s))
    out = []
    for m in runs:
        a, b = m.span()
        out += [s[: b - 1] + str((int(s[b - 1]) + 1) % 10) + s[b:], s[:b] + "0" + s[b:], s[: b - 1] + s[b:]]
        # (a point inside a code (`GAO-14-7.04G`) is one more separator: an ordinary cell, as a lone one is)
        in_a_code = budget and (s[a - 1 : a] == "-" or s[b : b + 1].isalpha())
        # (a space between the two digits of a two-digit number is two boxes, a comb read joined:
        # the same number)
        out += [
            s[: a + 1] + sep + s[a + 1 :]
            for sep in " ."
            if b - a > 1 and not (sep == "." and in_a_code) and not (sep == " " and b - a == 2)
        ]
    # (a lone character that is no blank between two numbers is an ordinary cell, one edit to drop:
    # docs/scoring/chain.md, "What stands between two digits", so `1-2` for `12` is one edit and no changed
    # number; a space or a break is exact)
    out += [
        s[: x.end()] + s[y.start() :]
        for x, y in zip(runs, runs[1:], strict=False)
        if y.start() - x.end() == 1 and not (budget and not s[x.end()].isspace())
    ]
    return out


def glued_to_a_digit(s: str, i: int) -> bool:
    """Whether the run of letters and marks around `s[i]` has a digit right before or after it
    (`9th`, `C3`)."""
    a, b = i, i + 1
    while a and (s[a - 1].isalpha() or unicodedata.category(s[a - 1])[0] == "M"):
        a -= 1
    while b < len(s) and (s[b].isalpha() or unicodedata.category(s[b])[0] == "M"):
        b += 1
    return s[a - 1 : a].isdigit() and a > 0 or s[b : b + 1].isdigit()


def letters_changed(s: str, k: int) -> str | None:
    """`s` with up to k of its letters, spread through it, each replaced by another letter of its case (`q`,
    or `z` for a `q`; in Greek `ψ`, or `ξ` for a `ψ`); None when it has no letter that folds to one
    character."""
    # a word a digit touches is an identifier's (`2011թ`, `C3`, `코로나19`: never cut, glue_edges,
    # docs/scoring/chain.md);
    # a letter inside a quantity is its unit (`kV`, `ppm`, `S·m²`: another unit is another
    # quantity); a letter with a
    # mark after it (a Khmer subscript sign) is one cluster, and `q` + the sign is no letter of that script
    tokens = chain.tokens_of_gold(s)
    in_quantity = {
        j
        for i, t in enumerate(tokens)
        if t.cls == chain.QTY
        or is_unit_token(tokens, i)
        or (t.cls == chain.WORD and glued_unit_start(list(t.text)) is not None)
        for j in range(t.start, t.end)
    }
    at = [
        i
        for i, c in enumerate(s)
        if c.isalpha()
        and len(chain.fold_text(c)) == 1
        and i not in in_quantity
        and not glued_to_a_digit(s, i)
        and (
            i == 0 or s[i - 1] != "\u17d2"
        )  # a letter after a coeng is a subscript cluster: `q` there costs two edits
        and unicodedata.category(s[i + 1 : i + 2] or "a")[0] != "M"
    ]
    if not at:
        return None
    out = list(s)
    for i in at[:: max(1, len(at) // k)][:k]:
        if unicodedata.name(s[i], "").startswith("GREEK"):
            # a Latin letter inside a Greek word reads that word's look-alikes as Latin: one of its own
            q = "ξ" if s[i] in "ψΨ" else "ψ"
        else:
            q = "z" if s[i] in "qQ" else "q"
        out[i] = q.upper() if s[i].isupper() else q
    return "".join(out)


def _unit_reading(text: str) -> list[str]:
    """The reader's protected quantity and unit tokens, in order."""
    tokens = chain.tokens_of_gold(text)
    return [
        t.text
        for i, t in enumerate(tokens)
        if t.cls == chain.QTY
        or is_unit_token(tokens, i)
        or (t.cls == chain.WORD and glued_unit_start(list(t.text)) is not None)
    ]


@given(st.lists(PART, min_size=2, max_size=5), st.sampled_from([" ", ": "]), st.integers(1, 3), st.data())
def test_letter_edits_within_the_budget_keep_a_text_with_numbers_passing(parts, sep, k, data):
    """A text test with 1 to 3 edits allowed whose text holds a number passes on its text with up to that many
    letters substituted, inserted or deleted outside protected quantities and units, wherever its numbers
    stand (real tests: up to their own budget of letters substituted).
    Why it matters for a score: keeping numbers exact must not cost the letter typos the budget forgives."""
    text = sep.join(parts)
    assume(any(c.isdigit() for c in text) and any(c.isalpha() for c in text))
    p = schema.Present(schema.Text(text, k))
    # Given the text: it passes
    assert passes(p, f"<p>{text}</p>")
    # When up to k of its letters are substituted, inserted before, or deleted; Then it still passes
    letters = [i for i, c in enumerate(text) if c.isalpha()]
    edits = data.draw(
        st.lists(
            st.tuples(st.sampled_from(letters), st.sampled_from("sid")), max_size=k, unique_by=lambda e: e[0]
        )
    )
    out = list(text)
    for i, kind in sorted(edits, reverse=True):
        match kind:
            case "s":
                out[i] = "z" if out[i] == "q" else "q"
            case "i":
                out.insert(i, "q")
            case _:
                del out[i]
    # Expected flip: a 1-3 letter run beside a number is part of its quantity and any
    # letter change
    # in it fails at every budget, so an edit that changes or makes such a run is no letter typo of the budget
    assume(_unit_reading(text) == _unit_reading("".join(out)))
    assert passes(p, f"<p>{''.join(out)}</p>"), "".join(out)


@example(parts=["Total", "41"], sep=": ", k=1, at=0)
@example(parts=["Item", "1", "2"], sep=" ", k=3, at=0)
@given(
    st.lists(PART, min_size=2, max_size=5), st.sampled_from([" ", ": "]), st.integers(0, 3), st.integers(0)
)
def test_changing_a_number_fails_a_text_test_at_any_budget(parts, sep, k, at):
    """A text test with 0 to 3 edits allowed whose text holds a number fails on its text with one number
    changed: a digit changed, added or dropped, the number split by a space or a point, or joined to the next
    number (`Total: 41` fails on `Total: 40`, `Total: 410`, `Total: 4 1` and `Total 4.1`), at every budget.
    Why it matters for a score: an edit budget is for letters, and spacing is free only between words; a page
    that prints another number has the number wrong."""
    text = sep.join(parts)
    changes = number_changes(text)
    assume(changes)
    # (a gold of single characters apart is a comb, read joined as well: `0 0` is `00`, found in `00 0`)
    assume(not ((" " in text or "|" in text) and combs.join_combs(text) != text))
    p = schema.Present(schema.Text(text, k))
    # Given the text: it passes; When one of its numbers is changed; Then it fails
    assert passes(p, f"<p>{text}</p>")
    changed = changes[at % len(changes)]
    assert not passes(p, f"<p>{changed}</p>"), changed


def test_a_glued_copy_and_a_changed_number_do_not_add_up_to_a_pass():
    """A text test with an edit to spend fails on a page that holds its text only cut out of a longer number
    (`price 1,000`) and elsewhere with its number changed (`price 2`); each alone fails, and together they
    still fail. A copy one letter off beside the glued one passes.
    Why it matters for a score: the edit budget and the number must be met by one stretch of the page, not
    one each."""
    for gold, glued, changed, near in [
        ("price 1", "price 1,000", "price 2", "prise 1"),
        ("total 4", "total 4.5", "total 7", "totl 4"),
    ]:
        p = schema.Present(schema.Text(gold, 1))
        # Given a glued copy and a changed number: each fails, and together they fail
        for page in (glued, changed, f"{glued} and {changed}", f"{changed} and {glued}"):
            with witness_check(locals()):
                assert not passes(p, f"<p>{page}</p>"), page
        # When a copy one letter off stands beside the glued one; Then it passes
        with witness_check(locals()):
            assert passes(p, f"<p>{glued} and {near}</p>")


# The loaded text tests whose folded text holds a digit, and those of them with an edit to spend.
# (an absent test is left out: a changed number makes its reading not found, so it passes)
NUMBERED = [
    t
    for t in TEXT
    if any(c.isdigit() for c in chain.fold_text(t.params.content.text))
    and isinstance(t.params, schema.Present)
]
FUZZY_NUMBERED = [t for t in NUMBERED if t.params.content.max_diffs > 0]


# ----------------------------------------------------------------------------------- vulgar fractions

VULGAR = re.compile("[\u00bc-\u00be\u2150-\u215e\u2189]")


# A vulgar fraction glued to a letter, or to a letter or digit after it, is no longer free to write
# in ASCII: a letter next to
# a digit is an identifier that is never cut (glue_edges; docs/scoring/chain.md#the-distance), so `Total½` and
# `Total1/2` are different words, and `½0` is a fraction and a number, never 1/20
# (and `0½` is one mixed number, which the lone `0` of another test is not found in, though it is in `0 1/2`)
GLUED_GLYPH = re.compile("[^\\W\\d_]\\d*" + VULGAR.pattern + "|" + VULGAR.pattern + "[^\\W_]")
GLUED_TO_A_DIGIT = re.compile("\\d" + VULGAR.pattern)


def ascii_fractions(s: str) -> str:
    """`s` with each vulgar fraction written in ASCII (`½` -> `1/2`), set apart from a digit before it by a
    space (`1½` -> `1 1/2`)."""
    return VULGAR.sub(
        lambda m: (
            (" " if m.start() and s[m.start() - 1].isdigit() else "")
            + unicodedata.normalize("NFKC", m[0]).replace("\u2044", "/")
        ),
        s,
    )


FRACTION_PART = st.one_of(
    PART, st.sampled_from("½¼¾⅓⅔⅛⅞↉"), st.builds("{}{}".format, st.integers(0, 99), st.sampled_from("½¼¾⅓⅛"))
)


@given(
    st.lists(FRACTION_PART, min_size=1, max_size=4),
    st.lists(FRACTION_PART, min_size=1, max_size=4),
    st.sampled_from([" ", ""]),
    st.integers(0, 2),
)
def test_a_vulgar_fraction_written_in_ascii_keeps_every_verdict(gold, other, sep, k):
    """A text test gives the same verdict when a vulgar fraction in its text or in the page is written in
    spaced ASCII (`1½` as `1 1/2`, `½` as `1/2`), on its own text and on another text.
    Why it matters for a score: `1½` and `1 1/2` print the same quantity; neither may glue the whole number
    to the numerator (`11/2`)."""
    text = sep.join(gold)
    # Given a text test and two pages: its text, and another text
    # With `chain` on, `½0` (the fraction and a digit) and `1/20` (one number) are two different values
    # (an earlier reading made a fraction glyph one cell with no digit seam); the old reading holds
    # with `chain` off. The pin wraps the verdicts only.
    assume(not GLUED_GLYPH.search(text))
    for page in (text, sep.join(other)):
        if GLUED_GLYPH.search(page) or (page != text and GLUED_TO_A_DIGIT.search(page)):
            continue
        p = schema.Present(schema.Text(text, k))
        verdict = passes(p, f"<p>{page}</p>")
        # When the page's, or the test's, fractions are written in spaced ASCII; Then the verdict is the
        # same
        with witness_check(locals()):
            assert passes(p, f"<p>{ascii_fractions(page)}</p>") is verdict, page
        with witness_check(locals()):
            assert (
                passes(
                    schema.Present(schema.Text(ascii_fractions(text), k)),
                    f"<p>{page}</p>",
                )
                is verdict
            )


# ------------------------------------------------------------------------------------- checkboxes

# Checkbox rules: the complete lists. A box is its state; a bare tick and a bare cross are each their own
# symbol, equal to no box and not to each other.
# The glyphs come from the one key table (`classes.CHECKBOX_KEY`): a box glyph is its state, a tick and a
# cross are their own symbols. The forms the table does not hold (brackets, markup, maths, elements, a
# glyph with a variation selector) are listed with their state.
TICK_GLYPHS = [g for g, k in CHECKBOX_KEY.items() if k == TICK_KEY]
CROSS_GLYPHS = [g for g, k in CHECKBOX_KEY.items() if k == CROSS_KEY]
CHECKED_FORMS = [
    "[x]",
    "[X]",
    "[v]",
    "[V]",
    "[*]",
    "[ x ]",
    "[☑]",
    "[■]",
    "<input type=checkbox checked>",
    "<input type=radio checked>",
    "$\\boxtimes$",
    "<span role=checkbox aria-checked=true></span>",
]
UNCHECKED_FORMS = [
    "[ ]",
    "[]",
    "[_]",
    "[□]",
    "<input type=checkbox>",
    "$\\square$",
    "<span role=checkbox aria-checked=false></span>",
]
EXTRA_TICKS = ["✔️"]
CHECKED_GLYPHS = [
    *(g for g, k in CHECKBOX_KEY.items() if k == CHECKED_KEY),
    *CHECKED_FORMS,
    *EXTRA_TICKS,
    *TICK_GLYPHS,
    *CROSS_GLYPHS,
]
UNCHECKED_GLYPHS = [*(g for g, k in CHECKBOX_KEY.items() if k == UNCHECKED_KEY), *UNCHECKED_FORMS]
# Note: a test's text is plain text, so only a page can write a box as an input, in maths or as an element.
TEXT_GLYPHS = [g for g in CHECKED_GLYPHS + UNCHECKED_GLYPHS if not g.startswith(("<", "$"))]


def _state(g: str) -> str:
    """The class of a spelling: its key in the one table, or the state listed for a form the table lacks."""
    if g in EXTRA_TICKS:
        return TICK_KEY
    if g in CHECKBOX_KEY:
        return CHECKBOX_KEY[g]
    return CHECKED_KEY if g in CHECKED_FORMS else UNCHECKED_KEY


PAIRS = [(g, w) for g in TEXT_GLYPHS for w in CHECKED_GLYPHS + UNCHECKED_GLYPHS]


@pytest.mark.parametrize("gold, page", PAIRS)
def test_a_checkbox_state_written_with_any_of_its_glyphs_keeps_every_verdict(gold, page):
    """An exact (`max_diffs` 0) present text test gives the same verdict when a checkbox in its text or in the
    page is written with another glyph of the same state (`☒`, `■`, `◼`, `⬛`, `[x]`,
    `[v]`, `[☑]`, `\\boxtimes`, a checked input or an element with `aria-checked=true`; `☐`, `◻`, `○`, `[ ]`,
    `[]`, `\\square`, an input or `aria-checked=false`), while a bare tick (`✓`) and a bare cross
    (`✗`) are each their own symbol, equal to no box and not each other, and a context that was
    wrong stays wrong.
    Why it matters for a score: a form's boxes are drawn with whichever glyph the font or the model chose; the
    state is the content, not the glyph."""
    # Given an exact text test for "Q <glyph> Yes" (after a label: a ■ or ● opening a line is a bullet), and a
    # page that writes the box with another glyph
    p = schema.Present(schema.Text(f"Q {gold} Yes", 0))
    # When the states agree; Then it passes, and when they differ it fails
    same = _state(gold) == _state(page)
    assert passes(p, f"<p>Q {page} Yes</p>") is same, (gold, page)
    # And with the context wrong the verdict is a fail whatever the glyph
    assert not passes(p, f"<p>Q {page} No</p>"), (gold, page)


FLIPS = [(c, u) for c in CHECKED_GLYPHS for u in UNCHECKED_GLYPHS]


@pytest.mark.parametrize("checked, unchecked", FLIPS)
def test_flipping_a_checkbox_flips_the_verdict_of_a_test_that_reads_it(checked, unchecked):
    """An exact (`max_diffs` 0) present text test for a checked box fails on the page with that box
    unchecked, and the other way round, whatever the glyphs.
    Why it matters for a score: a model that reads a box wrong must not pass on the glyph it used."""
    # Given an exact test for each state and a page of each
    for gold, page in ((checked, unchecked), (unchecked, checked)):
        if gold.startswith(("<", "$")):
            gold = "☒" if gold in CHECKED_GLYPHS else "☐"  # a test's text is plain text
        # When the page has the other state; Then the test fails, and it passes on its own state
        p = schema.Present(schema.Text(f"Q {gold} Yes", 0))
        with witness_check(locals()):
            assert not passes(p, f"<p>Q {page} Yes</p>")
        with witness_check(locals()):
            assert passes(p, f"<p>Q {gold} Yes</p>")


def test_a_squared_times_sign_is_not_a_box():
    """A text test for `A⊠B` passes on `A⊠B` and fails on `A☒B`, and the other way round.
    Why it matters for a score: ⊠ is a maths operator as well as a box on some forms, and fold cannot tell the
    two apart, so it keeps ⊠ as written (a known limit: a form that draws its boxes with ⊠ is not folded)."""
    # Given exact text tests for a sign and for a box; When the page writes the other; Then they fail
    for text, page in (("A⊠B", "A⊠B"), ("A ⊠ B", "A ⊠ B")):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(text, 0)), f"<p>{page}</p>")
    for text, page in (("A⊠B", "A☒B"), ("A☒B", "A⊠B")):
        with witness_check(locals()):
            assert not passes(schema.Present(schema.Text(text, 0)), f"<p>{page}</p>"), (text, page)


@given(
    st.sampled_from(["2", "x", "(a+b)", "{x}", "-1", "2.5"]),
    st.sampled_from(["√", "√√"]),
    st.sampled_from(["", " "]),
)
@example(operand="2", root="√", space=" ")
def test_a_square_root_sign_with_an_operand_is_not_a_checked_box(operand, root, space):
    """A `√` with an operand after it (`√2`, `√x`, `√(a+b)`, `√{x}`, `√-1`, and a digit or bracket after a
    space) is a root: an exact present text test for it fails on a page that has a checked box in its place,
    and passes on its own text; the same sign alone before a word is still a root sign, no tick or box.
    Why it matters for a score: a root is maths and a tick is a form's answer; reading any `√` as a tick or a
    box would pass `☒2` for `√2`."""
    # Given a root; after a space only a digit or a bracket keeps it a root (a letter there is a label)
    assume(not space or operand[0] in "2({")
    text = f"{root}{space}{operand} Yes"
    # When a page writes a checked box in its place; Then the test fails, and it passes on the root itself
    p = schema.Present(schema.Text(text, 0))
    assert passes(p, f"<p>{text}</p>")
    assert not passes(p, f"<p>☒{space}{operand} Yes</p>"), text
    # And the sign alone before a word is still the root sign, no tick
    assert not passes(schema.Present(schema.Text("√ Yes", 0)), "<p>✓ Yes</p>")


# ------------------------------------------------------------------------------------- comb fields

COMB = st.text(string.digits + string.ascii_uppercase, min_size=3, max_size=14)
JOINERS = ("", " ", "|", " | ", " |", "| ")


def combed(chars: str, joiner: str) -> str:
    return joiner.join(chars)


def comb_pages(kind: str, g: str, page_text: str):
    """(test params, page) of a `kind` test whose gold text is `g`, on a page that writes
    `page_text` where the
    gold has it."""
    return {
        "present": (schema.Present(schema.Text(g, 0)), f"<p>No {page_text} fin</p>"),
        "order": (text_claims.Order("No", g, 0), f"<p>No</p><p>{page_text}</p>"),
        "repeat": (repeat.Repeat(schema.Text(g, 0), 2), f"<p>{page_text}</p><p>No {page_text}</p>"),
        "table_cell": (
            table_cells.TableCell(g, {}, 0),
            f"<table><tr><th>No</th></tr><tr><td>{page_text}</td></tr></table>",
        ),
    }[kind]


@given(
    COMB,
    st.sampled_from(JOINERS),
    st.sampled_from(JOINERS),
    st.sampled_from(list(("present", "order", "repeat", "table_cell"))),
)
@example(chars="185052505611913", gold_joiner=" ", page_joiner="", kind="present")
def test_rewriting_the_separators_of_a_comb_never_changes_a_verdict(chars, gold_joiner, page_joiner, kind):
    """A text, order, repeat or table_cell test whose text holds a comb (three or more single
    letters or digits
    written one per box) gives the same verdict whether the gold and the page write its boxes joined, one
    space apart, or between `|`: it passes on the same characters however separated, and fails when one
    character changes.
    Why it matters for a score: a form field printed one box per character is read by one model as `1 8 5`
    and by another as `185`; the verdict must follow the characters, not the separators."""
    # a capital after digits at the end is a unit or label letter, no box (rule `comb_runs`)
    assume(not (chars[-1].isupper() and chars[-2].isdigit()))
    # Given a comb written with one separator in the gold; When the page writes it with another;
    # Then it passes
    p, page = comb_pages(kind, combed(chars, gold_joiner), combed(chars, page_joiner))
    assert passes(p, page), (chars, gold_joiner, page_joiner, kind)
    # And when one character of the page differs, it fails
    other = chars[:-1] + ("7" if chars[-1] != "7" else "8")
    p, page = comb_pages(kind, combed(chars, gold_joiner), combed(other, page_joiner))
    assert not passes(p, page), (chars, other, gold_joiner, page_joiner, kind)


SEGMENT = st.lists(st.text(string.digits, min_size=1, max_size=4), min_size=2, max_size=4)
SEPARATORS = ("/", ",", ".")


def segmented(parts, sep: str, spaced: str, boxed: bool) -> str:
    """The pieces joined by the printed separator `sep`: `none`, one space either side (`both`), and
    the digits of
    each piece one per box (`boxed`)."""
    pieces = [" ".join(x) if boxed else x for x in parts]
    return {"none": sep, "both": f" {sep} "}[spaced].join(pieces)


@given(
    SEGMENT,
    st.sampled_from(SEPARATORS),
    st.sampled_from(("none", "both")),
    st.sampled_from((False, True)),
    st.sampled_from(("none", "both")),
    st.sampled_from((False, True)),
)
def test_spaces_round_a_printed_separator_of_a_segmented_field_never_change_a_verdict(
    parts, sep, gs, gb, ps, pb
):
    """A present test whose text is a segmented field (`12 / 03 / 1980`, `1 2 / 0 3`, `35 , 000`)
    passes on the
    same field written with or without spaces round the printed `/`, `,` or `.`, and with its digits joined or
    one per box, and fails when a digit changes. A comma or point needs a space either side; a one-sided
    space (`1, 2`, `3.31 .31`) keeps today's reading.
    Why it matters for a score: a date, a phone number or an amount printed in boxes with its separators is
    read by one model with spaces and by another without; the verdict must follow the characters."""
    # a comma or point with no space before it is a list or a decimal, never a box separator
    assume((gs == "both" or not gb) and (ps == "both" or not pb))
    # a spaced slash between two plain numbers is no fraction, so a slash field needs a second slash
    # or a comb on both sides
    assume(sep != "/" or len(parts) > 2 or (gb and pb))
    g, o = segmented(parts, sep, gs, gb), segmented(parts, sep, ps, pb)
    p = schema.Present(schema.Text(g, 0))
    assert passes(p, f"<p>No {o} fin</p>"), (g, o)
    flipped = [x[:-1] + ("7" if x[-1] != "7" else "8") for x in parts[:1]] + parts[1:]
    assert not passes(p, f"<p>No {segmented(flipped, sep, ps, pb)} fin</p>"), (g, o)


# a run glued to a sign (`-196`, `\u2212196`) or to a word that ends in a combining mark
# (`ឆ្នាំ១៩៦០`, `é1960`) is no comb (reader.md#a-filled-comb-rule-comb_runs)
DIGIT_RUN = re.compile(r"(?<![\w.,/%+\-\u2212])\d{3,}(?![\w.,/%\-])")


# (a box is a digit, a capital of a cased script or a letter of a caseless one, reader.md rule `comb_runs`)
NEIGHBOUR_BEFORE = regex.compile(r"(?:(?<!\w)[\p{Lu}\p{Lo}]|\d(?: [/\-.,])?) $")
NEIGHBOUR_AFTER = regex.compile(r"(?: [/\-.,])? (?:\d|[\p{Lu}\p{Lo}](?!\w))")


# a bracketed list of numbers is a footnote mark, not a comb (reader.md, "A filled comb")
BRACKETED_NUMBERS = re.compile(r"\[[0-9\s,;.\-–]*\]")


def test_a_spaced_run_in_square_brackets_is_a_mark_not_a_comb():
    """`1 1 3` is the comb `113`; `[1 1 3]` is a bracketed list of numbers, a footnote mark, and not `[113]`
    (reader.md, "A filled comb"). The spacing helper leaves a bracketed run as written."""
    from omni_parse_bench.scorers.unit_tests import schema

    assert passes(schema.Present(schema.Text("113", 0)), "<p>1 1 3</p>")
    assert not passes(schema.Present(schema.Text("[113]", 0)), "<p>[1 1 3]</p>")
    assert spaced_digits("<p>[113] and 185</p>") == "<p>[113] and 1 8 5</p>"


def spaced_digits(html_text: str) -> str:
    """The page with every isolated run of three or more digits in its text written one digit per
    box, except a
    run that a single space (or a spaced `/ - . ,`) joins to another digit group or to a single
    capital letter: boxes beside those are
    one longer comb (rule `comb_runs`: `11111 11111` is not `1 1 1 1 1 1 1 1 1 1`, `A 563` is not
    `A 5 6 3`)."""
    out = []
    for piece in re.split(r"(<[^>]*>)", html_text):
        if piece.startswith("<"):
            out.append(piece)
            continue
        marks = [g.span() for g in BRACKETED_NUMBERS.finditer(piece)]
        out.append(
            DIGIT_RUN.sub(
                lambda m, piece=piece, marks=marks: (
                    m[0]
                    if any(lo < m.start() and m.end() < hi for lo, hi in marks)
                    or NEIGHBOUR_BEFORE.search(piece[: m.start()])
                    or NEIGHBOUR_AFTER.match(piece, m.end())
                    or (m.start() and unicodedata.category(piece[m.start() - 1])[0] == "M")
                    else " ".join(m[0])
                ),
                piece,
            )
        )
    return "".join(out)


def test_letter_edit_selection_detects_a_missing_unit_guard(monkeypatch):
    """`letters_changed` edits outside glued units and catches a missing quantity guard
    (`present-text.md`)."""
    assert letters_changed("7kg ordinary", 1) == "7kg qrdinary"
    assert letters_changed("7 kg ordinary", 1) == "7 qg ordinary"
    monkeypatch.setattr(chain, "tokens_of_gold", lambda s: [])
    monkeypatch.setitem(globals(), "glued_to_a_digit", lambda s, i: False)
    assert letters_changed("7kg ordinary", 1) != "7kg qrdinary"


# --- test_present_absent


def strings() -> list[str]:
    """The loaded text strings an absent test may hold: 20 or more characters after fold. With
    OPB_POOL_SHARD, those of
    this pod's share of the tests (a string held by tests of two shards is checked in both)."""
    out = {x for t in pool_shard(TESTS) for x in text_strings(t.params) if ops.absent_floor_ok(x)}
    return sorted(out)


def budget(x: str) -> int:
    return text_claims.absent_budget(x)


@pytest.fixture(autouse=True)
def _verdicts_only(monkeypatch):
    """These relations read only verdicts: no failure here needs its `[rule]` named, which re-runs the match
    once per rule (`text_claims._blame`) and took an hour on a few mark-heavy strings."""
    monkeypatch.setenv("OPB_EXPLAIN", "0")


def absent(x: str, md: int, page: str) -> bool:
    return text_claims.absent(schema.Absent(schema.Text(x, md)), views.html(page))[0]


def present(x: str, md: int, page: str) -> bool:
    return text_claims.present(schema.Present(schema.Text(x, md)), views.html(page))[0]


def alt_text_is_ignored(x: str, md: int, html: str, visible: str) -> bool:
    """When visible text does not match, alt text alone cannot make it match."""
    return present(x, md, visible) or (not present(x, md, html) and absent(x, md, html))


# Places a reader sees; the reading is written between two words of other text, set apart by ";" so that no
# punctuation of the string runs into theirs.
# a spaced sign before a number: a list marker at a line start, a sign inline and in a table cell
# (SS1, qtyscan
# `_spaced_sign`)
LEADING_SIGN = re.compile(r"[+\-\u2212\u2013\u00b1]\s\d")
PLACES = {
    "paragraph": lambda x: f"<p>Before.</p><p>{x}</p><p>After.</p>",
    "inline": lambda x: f"<p>Before; {x}; after</p>",
    "table cell": lambda x: f"<table><tr><td>Name</td><td>{x}</td></tr></table>",
    "list item": lambda x: f"<ul><li>One</li><li>{x}</li></ul>",
    "heading": lambda x: f"<h2>{x}</h2><p>Body.</p>",
    "written twice": lambda x: f"<p>{x}</p><p>Then.</p><p>{x}</p>",
    "markdown": lambda x: x,
}
# Note: a markdown writer escapes what would be read as markup: a block marker at the start of the line (a
# heading's "#", a list's "-", "1."), and emphasis, code, link and html marks anywhere.
# (a number opens a list only in ASCII digits: the reader keeps `๔.` and `១)` as a paragraph's
# words; a backslash escapes
# the ASCII punctuation after it, so a writer doubles one that stands before it)
_MD_BLOCK = re.compile(r"^(\s*)(#{1,6}(?=\s|$)|[-+*>](?=\s|$)|[0-9]+(?=[.)](?:\s|$))|=+\s*$|-{3,})")
_MD_INLINE = re.compile(r"(\\(?=[!-/:-@\[-`{-~])|[*_`])")
# Note: a bracket or an angle bracket is written as its entity: "\\[" would open a math span.
_MD_ENTITY = {ord("["): "&#91;", ord("]"): "&#93;", ord("<"): "&lt;", ord(">"): "&gt;", ord("&"): "&amp;"}


_MD_MATH = re.compile(r"(\$[^$\n]*\$)")


def md_escaped(x: str) -> str:
    # markdown leaves a `$..$` math span as written, so a writer escapes no `_` or `*` inside one
    # (`$X_3$` is not `$X\_3$`)
    escaped_inline = "".join(
        part if i % 2 else _MD_INLINE.sub(r"\\\1", part)
        for i, part in enumerate(_MD_MATH.split(x.translate(_MD_ENTITY)))
    )
    return _MD_BLOCK.sub(r"\1\\\2", escaped_inline)


def page_of(place: str, x: str) -> str:
    if place == "markdown":
        return (
            markdown.to_html(f"Before.\n\n{md_escaped(x)}\n\nAfter.")
            if x
            else markdown.to_html("Before.\n\nAfter.")
        )
    return PLACES[place](escaped(x))


def test_an_absent_test_is_the_negation_of_a_present_test_on_the_visible_page():
    """For each loaded text string of 20 or more folded characters, an absent test with a budget of
    0, half the
    cap or the cap (a quarter of its folded length) passes exactly where a `present` test of the same text arg
    fails on the same page (an image is a hard edge for both): on an empty page, the string, the
    string with a character dropped or doubled, its words reversed, the string beside other text, and the
    string written only as an image description, where `present` fails and the absent test passes when the
    visible text does not match
    (with `alt_text_out`, the image description is ignored).
    Why it matters for a score: an absent test inherits every rule of the `present` search (fold,
    numbers, glued words,
    line hyphens) and no other, on what the page shows, so what `present` would credit as the reading in the
    visible text, an absent test faults, and a figure's description is never faulted."""
    xs, bad, n = strings(), [], 0
    assert xs, "no loaded text string of 20 or more folded characters (in this shard)"
    for x in xs:
        mid = len(x) // 2
        texts = [
            "",
            x,
            x[:mid] + x[mid + 1 :],
            x[:mid] + x[mid] + x[mid:],
            " ".join(x.split()[::-1]),
            f"Before. {x} After.",
        ]
        alt = x.replace('"', "&quot;").replace("<", "&lt;")
        pages = [(f"<p>{escaped(t)}</p>" if t else "", f"<p>{escaped(t)}</p>" if t else "") for t in texts]
        pages.append((f'<p>Before.</p><img alt="{alt}">', f'<p>Before.</p><img alt="{alt}">'))
        # an image is a hard edge for both, between two words of the string as anywhere
        between = f'<p>{escaped(x[:mid])}<img alt="x"> {escaped(x[mid:])}</p>'
        pages.append((between, between))
        for md in sorted({0, budget(x) // 2, budget(x)}):
            for html, visible in pages:
                n += 1
                if absent(x, md, html) is present(x, budget(x), visible):  # absent reads at k_a, whatever md
                    bad.append((x[:40], md, html[:40]))
            # Note: with `alt_text_out` an image description is no page text: present fails on it,
            # absent passes
            if not alt_text_is_ignored(x, md, *pages[-2]):
                bad.append((x[:40], md, "image description: present and absent disagree with alt_text_out"))
    assert not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:5]}"


def test_a_reading_written_anywhere_visible_fails_and_left_out_passes():
    """Each loaded text string of 20 or more folded characters, as a known wrong reading with no budget, fails
    an output that writes it in a paragraph, inline, in a table cell, in a list item, in a heading,
    twice, or in
    markdown, and passes the same output with it left out. Each written page is first checked to hold the
    string, as `present` finds it: a page that does not is the generator's error, reported apart.
    Why it matters for a score: the wrong reading is faulted wherever the output shows it, and the page around
    it costs nothing."""
    xs, bad, unfaithful = strings(), [], []
    for x in xs:
        for place in PLACES:
            if place in ("inline", "table cell") and LEADING_SIGN.match(x):
                continue  # a spaced sign before a number opens a list item alone but is a sign there (SS1)
            page = page_of(place, x)
            if not present(x, 0, page):
                unfaithful.append((x[:40], place))
            elif absent(x, 0, page):
                bad.append((x[:40], place, "written"))
            if not absent(x, 0, page_of(place, "")):
                bad.append((x[:40], place, "left out"))
    assert xs and not unfaithful, (
        f"{len(unfaithful)} generated pages do not hold their string, e.g. {unfaithful[:5]}"
    )
    assert not bad, f"{len(bad)} of {len(xs) * 2 * len(PLACES)} cases break, e.g. {bad[:5]}"


LETTER = re.compile(r"[^\W\d_]")


@given(
    st.sampled_from(
        [
            "Johnathan Quincy Smithers",
            "Chapter 4. The harbor at night",
            "Margarethe von Altenburg-Hesse",
            "Received from the Treasurer",
            "The meeting is adjourned sine die.",
            "Signed in the presence of witnesses",
            "Dr. Aurelio Benedetti-Ruiz Jr.",
            "Lot 17, Block C, Plan 4402",
            "Not to be removed from the library",
            "Second reading: amended clause four",
            "Patient refused the procedure",
            "Estimated arrival: early spring",
        ]
    ),
    st.data(),
    st.sampled_from(list(PLACES)),
)
def test_a_near_copy_within_the_budget_fails(x, data, place):
    """A known wrong reading with k of its letters replaced (k from 1 to its budget, a quarter of its folded
    length, at positions at least two apart), written in any of the places above, fails a test with that
    budget.
    Why it matters for a score: a system that misreads a few letters of the hidden text has still read it,
    and the budget catches it."""
    md = budget(x)
    # a one to three letter run beside a number is part of its quantity and case-exact: no budget pays for it
    fixed = {
        i
        for m in re.finditer(r"(?<![^\W\d_])[^\W\d_]{1,3}(?![^\W\d_])", x)
        if re.search(r"\d ?$", x[: m.start()]) or re.match(r" ?\d", x[m.end() :])
        for i in range(m.start(), m.end())
    }
    spots = [i for i, c in enumerate(x) if LETTER.match(c) and i not in fixed]
    k = data.draw(st.integers(1, md))
    chosen = sorted(data.draw(st.lists(st.sampled_from(spots), min_size=k, max_size=k, unique=True)))
    if any(b - a < 2 for a, b in zip(chosen, chosen[1:], strict=False)):
        chosen = chosen[:1]
    near = "".join(("z" if c.lower() != "z" else "q") if i in chosen else c for i, c in enumerate(x))
    assert not absent(x, md, page_of(place, near)), (near, place)


def test_a_copy_with_a_number_changed_passes_at_any_budget():
    """Each loaded text string of 20 or more folded characters that holds a digit, written with the last digit
    of one of its numbers changed, passes an absent test of the string at a budget of 0, half the cap or the
    cap: numbers are exact, as in `present`.
    Why it matters for a score: a page that prints a different number than the wrong reading does not hold the
    reading, so a faithful output there is never faulted."""
    xs, n, bad = [x for x in strings() if re.search(r"\d", x)], 0, []
    for x in xs:
        for m in re.finditer(r"\d+", x):
            j = m.end() - 1
            changed = x[:j] + str((int(x[j]) + 1) % 10) + x[j + 1 :]
            n += 1
            for md in sorted({0, budget(x) // 2, budget(x)}):
                if not absent(x, md, f"<p>{escaped(changed)}</p>"):
                    bad.append((x[:40], changed[:40], md))
    assert n, "no loaded string of 20 or more folded characters holds a digit"
    assert not bad, f"{len(bad)} cases break, e.g. {bad[:5]}"


def test_alt_text_guard_detects_a_reader_that_reads_the_image(monkeypatch):
    """The check that an image description is no page text (`alt_text_is_ignored`) fails for a `present`
    that finds the phrase in an `<img alt>`.
    Why it matters for a score: the image-description case of the relation can fail, so a reader that
    credited an image's description would be caught."""
    x = "A sufficiently long hidden phrase"
    visible = "<p>Before.</p>"
    html = f'<p>Before.</p><img alt="{x}">'
    assert alt_text_is_ignored(x, 0, html, visible)
    original = present
    monkeypatch.setitem(
        globals(), "present", lambda x, md, page: True if "<img" in page else original(x, md, page)
    )
    assert not alt_text_is_ignored(x, 0, html, visible)


def test_alt_text_guard_allows_visible_matches_after_fill_removal():
    """For a string that the visible page already matches (`Before.` and a fill of underscores), an image
    with an unrelated description still leaves `present` passing the visible page and an absent test failing
    the page, and the image-description check holds.
    Why it matters for a score: a phrase the visible text matches is credited whatever an image says, so
    the guard faults only a reader that takes an image's description for text."""
    x = "Before. ____________________"
    visible = "<p>Before.</p>"
    html = '<p>Before.</p><img alt="unrelated">'
    assert present(x, 0, visible) and not absent(x, 0, html)
    assert alt_text_is_ignored(x, 0, html, visible)


# --- test_every_copy


DOB, MASK, VALUE = "Date of birth:", "__/__/____", "12/03/1985"
_EC_STOPS = ("Name:", "Place of birth:", "Phone:")


def blank(printed: str | None = MASK, stops=_EC_STOPS):

    return schema.BlankField(
        content=schema.Text(DOB, 0),
        printed=schema.Text(printed, 0) if printed else None,
        stops=tuple(schema.Text(x, 0) for x in stops),
    )


def paragraphs(dob: str) -> str:
    return f"<p>Name: Ann Lee</p><p>{DOB} {dob}</p><p>Place of birth: Paris</p><p>Phone: 555 0101</p>"


def two_columns(dob: str) -> str:
    return (
        "<table><tr><td>Name:</td><td>Ann Lee</td></tr>"
        f"<tr><td>{DOB}</td><td>{dob}</td></tr>"
        "<tr><td>Place of birth:</td><td>Paris</td></tr><tr><td>Phone:</td><td>555 0101</td></tr></table>"
    )


def header_row(dob: str) -> str:
    return (
        "<table><tr><th>Name:</th><th>" + DOB + "</th><th>Place of birth:</th><th>Phone:</th></tr>"
        f"<tr><td>Ann Lee</td><td>{dob}</td><td>Paris</td><td>555 0101</td></tr></table>"
    )


_EC_FORMS = {"paragraphs": paragraphs, "two columns": two_columns, "header row": header_row}
BLANKS = ["", MASK, "____", " "]


@pytest.mark.parametrize("first", _EC_FORMS)
@pytest.mark.parametrize("second", _EC_FORMS)
@pytest.mark.parametrize("blank_form", BLANKS)
@pytest.mark.parametrize("filled", [0, 1])
def test_a_form_written_twice_passes_blank_after_only_when_every_copy_is_blank(
    first, second, blank_form, filled
):
    """A page that holds the form twice (a duplicated block, in the same layout or another) passes a
    `blank_after` test only when the _ec_field is blank in both copies; with a value in the first copy, or in
        the
    second, it fails. A label printed twice in one paragraph or one table row, blank both times,
    passes, and
        fails when either copy holds a value.
    Why it matters for a score: an output that writes one clean copy of a _ec_field and one filled
    copy is not
        graded as leaving the _ec_field blank, and a form that prints a label twice is not failed for it."""
    # Given the form twice, with the _ec_field blank in both copies
    copies = (_EC_FORMS[first], _EC_FORMS[second])
    values = [blank_form, blank_form]
    assert passes(blank(), copies[0](values[0]) + copies[1](values[1]))
    # When one copy holds a value (the first or the second); Then the test fails
    values[filled] = f"{blank_form} {VALUE}".strip()
    page = copies[0](values[0]) + copies[1](values[1])
    assert not passes(blank(), page), page


@pytest.mark.parametrize("blank_form", ["", MASK, "____"])
@pytest.mark.parametrize("filled", [0, 1])
def test_a_label_printed_twice_in_one_line_or_row_needs_both_copies_blank(blank_form, filled):
    """The label written twice in one paragraph, or twice in one table row (with or without a blank cell
    between), passes `blank_after` when both copies are blank, and fails when either holds a value.
    Why it matters for a score: a form that prints a label twice is graded on both fields."""
    values = [blank_form, blank_form]
    pages = {
        "paragraph": lambda v: f"<p>{DOB} {v[0]} {DOB} {v[1]} Place of birth: Paris</p>",
        "row": lambda v: (
            f"<table><tr><td>{DOB}</td><td>{v[0]}</td><td></td><td>{DOB}</td><td>{v[1]}</td></tr></table>"
        ),
    }
    for name, page in pages.items():
        with witness_check(locals()):
            assert passes(blank(), page(values)), (name, page(values))
        filled_values = list(values)
        filled_values[filled] = f"{blank_form} {VALUE}"
        with witness_check(locals()):
            assert not passes(blank(), page(filled_values)), (name, page(filled_values))


@pytest.mark.parametrize(
    "name, page",
    [
        (
            "before the label in its paragraph",
            f"<p>Name: Ann Lee</p><p>{VALUE} {DOB} {MASK}</p><p>Place of birth: Paris</p>",
        ),
        (
            "before the label in its cell",
            f"<table><tr><td>Name:</td><td>Ann Lee</td></tr><tr><td>{VALUE} {DOB}</td>"
            f"<td>{MASK}</td></tr></table>",
        ),
        # a cell LEFT of the label is never its value (1.11.1, reading order): see test_form_labels
        ("two cells right of the label", f"<table><tr><td>{DOB}</td><td></td><td>{VALUE}</td></tr></table>"),
        (
            "below a blank right cell",
            f"<table><tr><td>{DOB}</td><td></td></tr><tr><td>{VALUE}</td><td></td>"
            f"</tr><tr><td>Name:</td><td>Ann "
            f"Lee</td></tr></table>",
        ),
        (
            "two rows below the label of a header-row table",
            f"<table><tr><td>Name:</td><td>{DOB}</td></tr><tr><td>Ann Lee</td><td>"
            f"</td></tr><tr><td></td><td>{VALUE}</td></tr></table>",
        ),
        (
            "in a table after the label's table",
            f"<table><tr><td>Name:</td><td>Ann Lee</td></tr><tr><td>{DOB}</td><td>"
            f"</td></tr></table><table><tr><td>{VALUE}</td></tr></table><p>Place "
            f"of birth: Paris</p>",
        ),
        (
            "in a paragraph after the label's table",
            f"<table><tr><td>{DOB}</td><td></td></tr></table><p>{VALUE}</p>",
        ),
        (
            "in the blank right cell's column, below",
            f"<table><tr><td>{DOB}</td><td></td></tr><tr><td></td><td>{VALUE}</td>"
            f"</tr><tr><td>Name:</td><td>Ann "
            f"Lee</td></tr></table>",
        ),
        ("in a paragraph after a one-column table", f"<table><tr><td>{DOB}</td></tr></table><p>{VALUE}</p>"),
        (
            "in the label's cell on a second line",
            f"<table><tr><td>{DOB}<br>{VALUE}</td><td></td></tr></table>",
        ),
    ],
)
def test_a_value_written_around_a_blank_field_fails_blank_after_and_elsewhere_it_does_not(name, page):
    """A value written in a blank _ec_field's own place (on a second line of the label's cell) fails its
    `blank_after` test; a value written outside the _ec_field passes (in a table, the _ec_field is the rest
        of the
    label's own cell, then the cell to its right, or the cell below when its row is all header
    cells: a value
    before the label on its line or in its cell, two cells right, below a blank right cell of a row
    of data
    cells, two rows down, in the blank right cell's column, in a table or a paragraph after the
    label's table
    is no value of this _ec_field; nothing before the label counts). The same value written in another
        _ec_field's
        place (after that _ec_field's label) keeps the verdict.
    Why it matters for a score: invented content is caught where the _ec_field is, and a neighbour's
    value is
        not charged to a blank _ec_field."""
    # Given the page with the value near the _ec_field
    outside = name in OUTSIDE_THE_FIELD
    assert passes(blank(), page) is outside, (name, page)
    # When the value is taken out, or moved to the next _ec_field; Then the _ec_field passes
    emptied = page.replace(VALUE, "")
    assert passes(blank(), emptied), (name, emptied)
    moved = emptied.replace("Place of birth:", f"Place of birth: {VALUE}", 1)
    assert passes(blank(), moved) or "Place of birth:" not in emptied, (name, moved)


OUTSIDE_THE_FIELD = {
    "before the label in its paragraph",
    "before the label in its cell",
    "two rows below the label of a header-row table",
    "two cells right of the label",
    "below a blank right cell",
    "in a table after the label's table",
    "in a paragraph after the label's table",
    "in the blank right cell's column, below",
    "in a paragraph after a one-column table",
}


EMPTY = table_cells.TableCell("100", {}, 0, shapes={"right": "empty"})
DOWN_END = table_cells.TableCell("70", {}, 0, shapes={"down": "end"})
RIGHT_END = table_cells.TableCell("80", {}, 0, shapes={"right": "end"})
HEAD = "<tr><th>Item</th><th>Q1</th><th>Q2</th></tr>"
FUEL = "<tr><td>Fuel</td><td>70</td><td>80</td></tr>"


def table(rent: str = "<td>Rent</td><td>100</td><td></td>", head: str = HEAD, fuel: str = FUEL) -> str:
    return f"<table>{head}<tr>{rent}</tr>{fuel}</table>"


FAITHFUL = table()
FILLED = table(rent="<td>Rent</td><td>100</td><td>200</td>")


@pytest.mark.parametrize("order", ["faithful first", "faithful last"])
def test_a_table_shape_guard_holds_for_every_cell_that_matches_the_anchor(order):
    """A `table_cell` test with `{"empty": true}` fails when any table or cell that matches the
    anchor (and its
    relations) has something beside it: a table written twice with the value in one copy, the anchor text in
    a second cell with a value beside it, or a second line in the anchor's own cell; a faithful table written
    twice passes.
    Why it matters for a score: one clean copy of a table next to an invented one is not a pass."""
    pair = (FAITHFUL, FILLED) if order == "faithful first" else (FILLED, FAITHFUL)
    # Given the faithful table, alone and twice
    assert passes(EMPTY, FAITHFUL) and passes(EMPTY, FAITHFUL + FAITHFUL)
    # When one copy holds a value; Then the test fails
    assert not passes(EMPTY, "".join(pair))
    assert not passes(EMPTY, table(fuel="<tr><td>Fuel</td><td>100</td><td>200</td></tr>"))
    assert passes(EMPTY, table(fuel="<tr><td>Fuel</td><td>70</td><td>80</td></tr>"))
    assert not passes(EMPTY, table(rent="<td>Rent</td><td>100<br>200</td><td></td>"))


CONT = "<tr><td>Tax</td><td>9</td><td>8</td></tr>"


@pytest.mark.parametrize("glue", ["", "\n", "<!-- x -->", "<p></p>"])
@pytest.mark.parametrize("wrap", [False, True])
def test_end_reads_only_the_anchors_own_table_a_following_table_is_another_table(glue, wrap):
    """`{"end": true}` keeps its verdict when a table is written after the anchor's table, however close
    (white space, a comment, an empty element, wrapper `<div>`s between them): with or without a heading, the
    same columns or another number, text before it, the anchor again, or a column of the same height to the
    right, it is another table and is not read; the same row written inside the anchor's own table fails.
    The price: a row an output moves into a second table after the last row is not caught, nor is a
    paragraph, a caption or a column table written after the table.
    Why it matters for a score: a page with two complete tables is not failed for the second one, and the
    first table's end is read from the first table alone."""
    put = (lambda x: f"<div>{x}</div>") if wrap else (lambda x: x)
    # Given the table with nothing after its last row
    assert passes(DOWN_END, put(FAITHFUL))
    # When another table follows, headerless, with a header, narrower, or after text; Then the verdict stays
    for other in (
        f"<table>{CONT}</table>",
        f"<table>{HEAD}{CONT}</table>",
        "<table><tr><th>Cost</th><th>Q3</th><th>Q4</th></tr>" + CONT + "</table>",
        "<table><tr><td>Tax</td><td>9</td></tr></table>",
        "<p>Note.</p>" + f"<table>{CONT}</table>",
        FAITHFUL,
    ):
        assert passes(DOWN_END, put(FAITHFUL) + glue + put(other)), (glue, wrap, other)
    # When the row is written inside the anchor's own table; Then it fails
    assert not passes(DOWN_END, put(table(fuel=FUEL + CONT)))
    assert not passes(DOWN_END, put(FAITHFUL) + glue + put(table(fuel=FUEL + CONT)))
    # And to the right: a table of the same height is another table
    column = "<table><tr><td>a</td></tr><tr><td>b</td></tr><tr><td>c</td></tr></table>"
    assert passes(RIGHT_END, put(FAITHFUL) + glue + put(column))
    assert passes(RIGHT_END, put(FAITHFUL) + glue + put(column.replace("<td>a", "<th>Q3")))


@pytest.mark.parametrize("mask", [MASK, "__/__", "DD__MM__YYYY"])
def test_a_printed_mask_of_underscores_passes_in_markdown_as_in_html(mask):
    """A mask of underscores (`__/__/____`) the page prints in a blank _ec_field passes the _ec_field's
    `blank_after`
    test written once in markdown, as it does in html, though the markdown converter reads the pairs of
    underscores as bold; a value written beside it fails in both.
    Why it matters for a score: a system that answers in markdown is not failed for copying a blank
    _ec_field's
    printed mask."""
    test = blank(printed=mask)
    for write in (lambda s: s, markdown.to_html):
        with witness_check(locals()):
            assert passes(
                test,
                write(
                    f"Name: Ann\n\n{DOB} {mask}\n\nPlace of birth: Paris"
                    if write is markdown.to_html
                    else f"<p>Name: Ann</p><p>{DOB} {mask}</p><p>Place of birth: Paris</p>"
                ),
            )
    assert not passes(test, markdown.to_html(f"Name: Ann\n\n{DOB} {mask} {VALUE}\n\nPlace of birth: Paris"))
    # printed punctuation is no value (comb/blank rules): the lost underscores leave only `//`
    assert passes(test, f"<p>{DOB} //</p>")


TARGET = "Date of birth:"
OTHERS = {
    "Name:": "Ann Lee",
    "Place of birth:": "Paris",
    "Phone:": "555 0101",
    "Email:": "ann at example.org",
}


def blank_test(labels=tuple(OTHERS), label=TARGET):
    """The _ec_field's test: its label, its printed mask, and the other fields' labels as stops."""

    return schema.BlankField(
        content=schema.Text(label, 0),
        printed=schema.Text(MASK, 0),
        stops=tuple(schema.Text(x, 0) for x in labels),
    )


def one_line(fields):
    return "<p>" + " ".join(f"{label} {value}" for label, value in fields) + "</p>"


def two_columns_th(fields):
    return (
        "<table>"
        + "".join(f"<tr><th>{label}</th><td>{value}</td></tr>" for label, value in fields)
        + "</table>"
    )


def read_across(fields):
    rows = [fields[i : i + 2] for i in range(0, len(fields), 2)]
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<td>{label}</td><td>{value}</td>" for label, value in row) + "</tr>"
            for row in rows
        )
        + "</table>"
    )


def header_row_layout(fields):
    """The labels in one row of header cells and each value under its label."""
    return (
        "<table><tr>"
        + "".join(f"<th>{label}</th>" for label, _ in fields)
        + "</tr><tr>"
        + "".join(f"<td>{value}</td>" for _, value in fields)
        + "</tr></table>"
    )


def in_cell(fields):
    """Each _ec_field in a cell of its own: the label and its value in one cell."""
    return "<table>" + "".join(f"<tr><td>{label} {value}</td></tr>" for label, value in fields) + "</table>"


LAYOUTS = {
    "paragraphs": paragraphs,
    "one line": one_line,
    "two columns": two_columns,
    "two columns th": two_columns_th,
    "header row": header_row_layout,
    "read across": read_across,
    "label and value in one cell": in_cell,
}


FIELD = st.integers(0, len(OTHERS))  # where the target sits among the others


ORDER = st.permutations(list(OTHERS))


LAYOUT = st.sampled_from(list(LAYOUTS))


def fields_of(order, k, value, label=TARGET, shown=None):
    """The others in `order` with the target, holding `value`, inserted at position k; each other _ec_field
    holds
    its own value (`shown` replaces one's)."""
    got = [(x, (shown or {}).get(x, OTHERS[x])) for x in order]
    got.insert(k, (label, value))
    return got


@given(LAYOUT, st.sampled_from(BLANKS), FIELD, ORDER, st.sampled_from(["as printed", "upper", "lower"]))
def test_every_spelling_of_a_blank_field_passes_in_every_layout(layout, blank, k, order, case):
    """A form _ec_field written as nothing, white space, `&nbsp;`, `<br>`, a run of underscores or dots
        (also two, or
        spaced), `…`, a middle dot, a comb of bars, boxes or `[ ]`, printed punctuation or currency (`,
        € $ % / : - —
        . ()`), the printed mask (once, also with a leader), an empty element or an empty
        `<input>` passes its `blank_after` test, in a paragraph, a one-line form, a
        two-column table (`<td>` or `<th>` labels), a header-row table, a table read across or one cell per
        _ec_field, wherever the _ec_field sits among the others and in any case of the labels.
    Why it matters for a score: a system that draws a blank _ec_field in any of these ways is graded as one
        that
        leaves it blank."""
    # Given a form of five fields, the target blank in one spelling at one position, the labels in one case
    shape = {"as printed": str, "upper": str.upper, "lower": str.lower}[case]
    fields = [(shape(label), value) for label, value in fields_of(order, k, blank)]
    # When it is written in a layout; Then the test passes
    page = LAYOUTS[layout](fields)
    assert passes(blank_test(), page), (layout, page)


# --- test_bracket_surd_heading
_bsh_LISTS = st.sampled_from(["7, 8", "1000, 2500", "29.7, 30.2", "1993, 2000", "3, 5, 9"])

_bsh_LEAD = st.sampled_from(["", "see ", "(Medina et al., ", "weighing (Mr "])

_bsh_TAIL = st.sampled_from(["", " and", " and 5000 cd", "). Consistently,"])


def _bsh_present(gold: str, page: str) -> bool:
    return passes(
        schema.Present(schema.Text(gold, 0)),
        "<p>" + page.replace("&", "&amp;").replace("<", "&lt;") + "</p>",
    )


_bsh_RADICANDS = st.sampled_from(["2", "q", "x", "{x+1}", "n"])

_bsh_SPACES = st.sampled_from(["\\,", "\\;", "\\:", "\\quad", "\\ ", "\\qquad", "\\!"])

_bsh_SYMBOLS = st.sampled_from(["\\surd", "\\sqrt"])

_bsh_LEFT = st.sampled_from(["a ", "x + ", "f = "])

_bsh_RIGHT = st.sampled_from(["= 0", "+ 1", ""])


def _bsh_eq(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), f"<p>$${page}$$</p>")


_bsh_TITLE = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)

_bsh_NUMBERS = st.sampled_from(
    ["3.2 ", "1 ", "2.1.3 ", "§ 4 ", "1. ", "12 ", "4.5. ", "IV. ", "(a) ", "a) ", "1) "]
)

_bsh_OUTSIDE = st.sampled_from(["Chapter 3 ", "Part 1 ", "Intro 3.2 ", "No. 4 "])


@given(_bsh_LISTS, _bsh_LEAD, _bsh_TAIL)
def test_closing_or_opening_a_bracket_around_a_gold_never_changes_the_verdict(items, lead, tail):
    """A present text test whose string is part of a page, with a number list `N, N` and a bracket
    that it opens or closes
    unmatched, passes the page that closes the bracket, whenever it passes the page as written: `(7,
    8` in `(7, 8)`, `7, 8) and`
    in `(7, 8) and`.
    Why it matters for a score: a gold cut from a passage keeps half of a bracket, and the page
    may close it."""
    # an opened bracket that the page closes
    opened = f"({items}"
    assert _fs_reads(opened, f"{lead}{opened}")
    assert _fs_reads(opened, f"{lead}({items}){tail}"), (opened, lead, tail)
    # a closed bracket that the page opened
    closed = f"{items}) and"
    assert _fs_reads(closed, f"{lead}({items}) and"), closed
    assert _fs_reads(closed, f"{lead}{items}) and")


@given(_bsh_LISTS, _bsh_LEAD, st.integers(0, 1))
def test_a_changed_number_in_the_closed_bracket_still_fails(items, lead, how):
    """The same test fails the page whose list has another number, or a list that a word splits.
    Why it matters for a score: only the bracket is free; the numbers and their order are not."""
    opened = f"({items}"
    first = items.split(",")[0]
    page_items = {
        0: items.replace(first, str(int(float(first)) + 1), 1)
        if first.replace(".", "").isdigit()
        else items + "1",
        1: items.replace(", ", ", x ", 1),
    }[how]
    assert not _fs_reads(opened, f"{lead}({page_items})"), (opened, page_items)


# --- test_doc_contradictions
def _dc_reads(gold: str, page: str) -> bool:
    return passes(
        schema.Present(schema.Text(gold, 0)),
        page if page.startswith("<") else f"<p>{escaped(page)}</p>",
    )


_dc_NUM = st.integers(min_value=1000, max_value=999999)


# --- test_fold_steps_and_table_rules


_fs_NUMBERS = ["1,240", "12", "7.5", "3,000.25"]

_fs_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"

_fs_LETTERS = st.text(string.ascii_lowercase, min_size=2, max_size=5)

_fs_WRITTEN = ["​", "‍", "­", "⁠", "‎", "‪", "⁦", "﻿", "", ""]

_fs_SINGLE = ["‘", "’", "‛", "ʼ", "`", "´", "′", "ꞌ", "Ꞌ"]

_fs_DOUBLE = ["“", "”", "‟", "″"]

_fs_SINGLE_STAYS = ["‚", "ˈ", "ʻ", "ʿ", "ʾ"]

_fs_DOUBLE_STAYS = ["„", "«", "»"]

_fs_ARROWS = {"→": "➜➔➡⟶", "←": "⬅⟵", "↑": "⬆", "↓": "⬇"}

_fs_ARROWS_STAY = {"→": "⇒↣↠⇝↦", "←": "⇐↤", "↑": "⇑↥", "↓": "⇓↧"}


def lint_order(before: str, after: str):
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


_fs_FULL_WIDTH = {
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

_fs_LEADER_ITEMS = [".", "-", "=", "*"]


_fs_LABELS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)

_fs_LABELS4 = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=4, max_size=4, unique=True
)

_fs_VALUES = st.lists(st.integers(100, 999).map(str), min_size=4, max_size=4, unique=True)

_fs_GROUPS = st.lists(
    st.text(string.ascii_uppercase, min_size=4, max_size=6), min_size=3, max_size=3, unique=True
)

_fs_FLOOR_GOLD = ["abcd", "abcdef", "abcdefgh", "abcdefghij"]

_fs_LOCATORS = [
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

_fs_WORDS = st.lists(
    st.text(string.ascii_lowercase, min_size=2, max_size=6), min_size=2, max_size=3, unique=True
)


def _fs_locator_case(kind: str, label: str, other: str) -> tuple[table_cells.TableCell, str]:
    """A test whose `kind` relation is `label`, and a page that writes `other` there for the value `v`."""
    if kind == "headings":
        return _fs_cell_test("v", headings=[label]), _fs_rows_html([[_fs_td(other)], [_fs_td("v")]])
    if kind == "section":
        return _fs_cell_test("v", section=label), _fs_rows_html(
            [[_fs_td(other, colspan=2)], [_fs_td("v"), _fs_td("w")]]
        )
    if kind == "row_groups":
        return _fs_cell_test("v", row_groups=[label]), _fs_rows_html([[_fs_td(other), _fs_td("v")]])
    pages = {
        "top_heading": [[_fs_th(other)], [_fs_td("v")]],
        "left_heading": [[_fs_th(other), _fs_td("v")]],
        "right_heading": [[_fs_td("v"), _fs_th(other)]],
        "up": [[_fs_td(other)], [_fs_td("v")]],
        "down": [[_fs_td("v")], [_fs_td(other)]],
        "left": [[_fs_td(other), _fs_td("v")]],
        "right": [[_fs_td("v"), _fs_td(other)]],
    }
    return _fs_cell_test("v", {kind: label}), _fs_rows_html(pages[kind])


_fs_MATH_VALUES = st.lists(st.integers(1, 9), min_size=3, max_size=5)


def _fs_cell_reads(gold: str, page: str) -> bool:
    return _fs_cell_passes(_fs_cell_test(gold), _fs_rows_html([[_fs_td(page)]]))


def _fs_both_claims(gold: str, page: str) -> bool:
    """Whether a text test and a table_cell test of `gold` agree on `page`, and which verdict."""
    a, b = _fs_reads(gold, page), _fs_cell_reads(gold, page)
    assert a is b, (gold, page)
    return a


_fs_NUMBER = st.from_regex(r"[1-9][0-9]{0,2}\.[0-9]{2}", fullmatch=True)

_fs_PLAIN_AS_MATH = [  # (the text the gold writes, its inline LaTeX, the same with a wrong digit or letter)
    ("(n = 15)", "($ n=15 $)", "($ n=16 $)"),
    ("(n = 15)", "($n=15$)", "($n=51$)"),
    ("(n = 15)", "(\\( n=15 \\))", "(\\( m=15 \\))"),
    # (maths draws no blank, laws.md section on spacing: the blanks between a number and its words are the
    # blanks of a text group, `\\text{ to }`; written bare, `0.40 to` is `0.40to`, one edit away)
    (
        "<0.40 to ≥0.30 g/L",
        "$ <0.40\\text{ to }\\ge0.30\\text{ g/L} $",
        "$ <0.40\\text{ to }\\ge0.31\\text{ g/L} $",
    ),
    ("p < 0.05", "$p < 0.05 $", "$p < 0.06 $"),
    ("channels 256 + 320 = 576 ok", "channels $ 256+320=576 $ ok", "channels $ 256+320=577 $ ok"),
    ("on 15th June", "on 15$ ^{_fs_th} $ June", "on 15$ ^{st} $ June"),
]


def on_every_claim(gold: str, inner: str) -> bool | None:
    """The verdict of `gold` on a page that holds `inner`, for a present claim, an order claim (`gold`, then a
    word that follows it), a repeat claim of one copy and a table cell: True when all four pass,
    False when all
    four fail, None when they disagree (the relation then fails: present, order, repeat and
    table_cell read one
    page the same way)."""
    verdicts = [
        passes(_fs_text_test(gold), f"<p>{inner}</p>"),
        passes(text_claims.Order(gold, "Zed", 0), f"<p>{inner}</p><p>Zed</p>"),
        passes(repeat_runner.Repeat(schema.Text(gold, 0), 1), f"<p>{inner}</p>"),
        _fs_cell_passes(_fs_cell_test(gold), f"<table><tr><td>{inner}</td></tr></table>"),
    ]
    return verdicts[0] if len(set(verdicts)) == 1 else None


def set_off_run_is_a_token(gold: str, page: str, run: str, cells: bool = True) -> None:
    """Law ("A superscript run is an optional mark only when glued to the end of a word"): a raised run set
    off
    from its word by a blank is its own token, not an optional footnote mark. No claim passes the page at no
    edit; a present claim passes it with edits to spend for the run's characters."""
    if cells:
        with witness_check(locals()):
            assert on_every_claim(gold, page) is False, (run, page)
    else:
        assert not passes(_fs_text_test(gold), f"<p>{page}</p>"), (run, page)
    assert passes(_fs_text_test(gold, len(run) + 2), f"<p>{page}</p>"), (run, page)


def holds_more(gold: str, page: str) -> bool:
    """Whether the page holds text beside the gold: `present` finds the gold, but no window that finds it
    covers all of the page's text (`the Art-Surgeon was here` for `Surgeon was`). A cell is its
    whole text, so a
    table cell for the gold is not asked of such a page: the whole-cell rule itself."""
    out, g = chain.tokens_of_output(page), chain.tokens_of_gold(gold)
    if not chain.match(g, out, chain.WORDS, 0):
        return False
    with chain.spanning():
        return not chain.match(g, out, chain.WORDS, 0)


def repeat_finds_a_copy(gold: str, page: str) -> bool:
    """`repeat` counts at least one copy: its count range runs from the copies of the base reading to every
    copy, so a copy only a struck run supplies is optional (law: Repeat preset agrees with present and
    absent) and a claim of one copy passes on it though a claim of none passes too."""
    repeat = repeat_runner.Repeat
    text = schema.Text(gold, 0)
    return passes(repeat(text, 1), page) or not passes(repeat(text, 0), page)


def _fs_claim_verdicts(gold: str, page: str) -> dict[str, bool]:
    """What each claim family says of `gold` on the page `page` (html): `present` finds it, `repeat` counts at
    least one copy, `order` finds it as a `before` text before a trivial `after`; for a gold that is a bare
    number, a number claim too."""
    out = {
        "present": passes(_fs_text_test(gold), page),
        "repeat": repeat_finds_a_copy(gold, page),
        "order": passes(text_claims.Order(gold, "Zed", 0), f"{page}<p>Zed</p>"),
    }
    # a cell is its whole text: a page that holds more text than the gold has no cell for it
    if not holds_more(gold, page):
        out["table_cell"] = _fs_cell_passes(_fs_cell_test(gold), f"<table><tr><td>{page}</td></tr></table>")
    if re.fullmatch(r"[-+]?\d[\d,. ]*\d|\d", gold):
        out["number"] = passes(schema.Present(schema.Number(gold)), page)
        out["repeat_number"] = not passes(repeat_runner.Repeat(schema.Number(gold), 0), page)
    return out


def _fs_absent_reads_as_present(gold: str, page: str) -> bool:
    """`absent` is the exact negation of `present` at the absent budget (law: Absent is never present): it
    passes exactly when `present` at that budget fails."""
    k = text_claims.absent_budget(gold)
    absent = passes(schema.Absent(schema.Text(gold, 0)), page)
    return absent == (not passes(_fs_text_test(gold, k), page))


def strike(tag: str, run: str) -> str:
    return f"<{tag}>{run}</{tag}>"


ALIKE: list[tuple[str, str]] = []

ALIKE = [(g, f"<p>{p}</p>" if not p.startswith("<") else p) for g, p in ALIKE]


@pytest.mark.explain
def test_between_two_words_only_a_run_of_four_or_more_equals_reads_as_a_space():
    """Between two words, a run of dashes or `*` of any length, and a run of one or two dots, is
    text (a leader is layout only at a line or cell end or before a number, so one before a word is
    content, and an asterisk run is content), so a text test for the two words alone fails and the test
    that writes the run passes. A run of four or more `=` _fs_reads as one space (`leaders.MIN_WEIGHT = 4`,
    docs/scoring/chain.md#underscores-and-leaders), a run of one to three is text; a run of four or more
    dots on the page is the gold's blank, and a gold that writes the run is not met by a space.
    Why it matters for a score: a table of contents or a form is ruled with leaders that end a line
    or precede a number, and the same glyphs between two words are punctuation."""
    from omni_parse_bench.reading import classes, leaders

    for item in _fs_LEADER_ITEMS:
        for n in range(1, 6):
            for joiner in ["", " "]:
                run = joiner.join(item * n) if joiner else item * n
                page = f"a {run} b"
                # Given two words with a run of n items between them
                if item == "=" and classes.LEADER_EQUALS_RE.fullmatch(run):
                    # Then four or more `=` read as one space (leaders.MIN_WEIGHT = 4)
                    with witness_check(locals()):
                        assert _fs_reads("a b", page), (item, n, joiner)
                    with witness_check(locals()):
                        assert _fs_reads(page, "a b"), (
                            item,
                            n,
                            joiner,
                        )  # and a gold with the run, on a space
                elif item in ".-" and leaders.is_leader(run):
                    # And four or more dots or dashes are the leader, layout on both sides (three are
                    # an ellipsis or a dash run, text)
                    with witness_check(locals()):
                        assert _fs_reads("a b", page), (item, n, joiner)
                    with witness_check(locals()):
                        assert _fs_reads(page, "a b"), (item, n, joiner)
                    with witness_check(locals()):
                        assert _fs_reads(page, page), (item, n, joiner)
                else:
                    # But any other run stays text: the two words alone fail, the run as written passes
                    with witness_check(locals()):
                        assert not _fs_reads("a b", page), (item, n, joiner)
                    with witness_check(locals()):
                        assert not _fs_reads(page, "a b"), (
                            item,
                            n,
                            joiner,
                        )  # and a gold with the run, on a space
                    with witness_check(locals()):
                        assert _fs_reads(page, page), (item, n, joiner)

    assert not _says_what_it_recorded(["cell-stars"])
    assert fold.leaders_sp("a _ _ _ b") == "a ___ b"
    assert fold.leaders_sp("a _ _ b") == "a _ _ b"
    assert fold.leaders_sp("***") == " "
    assert fold.leaders_sp("* * *") == " "
    assert fold.leaders_sp("**") == "**"
    assert fold.leaders_sp("* *") == "* *"


@settings(max_examples=12, deadline=None)
@given(st.integers(10, 99), st.integers(100, 999), st.integers(1000, 9999))
def test_a_blank_after_a_semicolon_or_before_a_bracket_between_numbers_is_free(a, b, c):
    """`(b;c)` and `(b; c)`, `a(b;c)` and `a (b; c)` pass each other in a text test and in a
    table_cell test; a
    changed digit fails; the blank of a `,` list (`a,b,c` and `a, b, c`) and of a digit group (`1 000` and
    `1000`) is still exact.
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
                with witness_check(locals()):
                    assert _fs_both_claims(gold, page), (gold, page)
    assert not _fs_both_claims(f"{a}({b};{c})", f"{a} ({b}; {c + 1})")
    assert not _fs_both_claims(f"{a},{b},{c}", f"{a}, {b}, {c}")
    assert not _fs_both_claims(f"{a}, {b}, {c}", f"{a},{b},{c}")
    assert not _fs_both_claims("1 000", "1000") and not _fs_both_claims("1000", "1 000")


def test_a_hyphen_or_a_colon_is_a_word_edge():
    """An inner `-` or `:` of the output between two letters is a word edge in every script, whatever the case
    of its sides (law: Each fold family folds exactly the set it names): `Surgeon was` is found in
    `Art-Surgeon
    was`, `Art` in `Art:Surgeon`, `Direktur Politeknik` in `U-Direktur Politeknik`, `Report` in `ABC-Report`,
    and `toxic here` in `non-toxic here`, `un` in `un-likely`; a line-end wrap (`peace- makers`) is the wrap
    of one word, not an edge. The match must still be a whole word on its other side (`Surgeon` is not found
    in `Art-Surgeons`, `Art` not in `xArt-Surgeon`), and a sign dropped from the output (`ArtSurgeon`)
    leaves the word whole.
    Why it matters for a score: a hyphen between two letters is a seam of two words; a gold that quotes one
    half is found."""
    for left, right in (("Art", "Surgeon"), ("Dr", "Direktur"), ("North", "Fix"), ("Pre", "Fix")):
        for sign in ("-", ":", "\u2010"):
            with witness_check(locals()):
                assert _fs_reads(f"{right} was", f"the {left}{sign}{right} was here"), (left, sign)
            with witness_check(locals()):
                assert _fs_reads(f"the {left}", f"the {left}{sign}{right} was here"), (left, sign)
            with witness_check(locals()):
                assert not _fs_reads(f"{right}", f"the {left}{sign}{right}s was here"), (left, sign)
            with witness_check(locals()):
                assert not _fs_reads(f"{left}", f"the x{left}{sign}{right} was here"), (left, sign)
            with witness_check(locals()):
                assert not _fs_reads(f"{right} was", f"the {left}{right} was here"), (left, sign)
    for left, right in (("U", "direktur"), ("ABC", "report"), ("NASA", "Report")):
        for sign in ("-", ":"):
            with witness_check(locals()):
                assert _fs_reads(f"{right} was", f"the {left}{sign}{right} was here"), (left, sign)
            with witness_check(locals()):
                assert _fs_reads(f"the {left}", f"the {left}{sign}{right} was here"), (left, sign)
            with witness_check(locals()):
                assert not _fs_reads(f"{right} was", f"the {left}{right} was here"), (left, sign)
    for left, right in (("non", "toxic"), ("un", "likely"), ("foo", "bar"), ("foo", "Bar")):
        # an inner hyphen between two letters is a word edge in every script, whatever their case
        with witness_check(locals()):
            assert _fs_reads(f"{right} here", f"it is {left}-{right} here"), (left, right)
        with witness_check(locals()):
            assert _fs_reads(f"{left}", f"it is {left}-{right} here"), (left, right)
        with witness_check(locals()):
            assert _fs_reads(f"{left}-{right} here", f"it is {left}-{right} here"), (left, right)
    assert not _fs_reads("peace", "to compose peace- makers here")
    assert not _fs_reads("toxic here", "it is non-\ntoxic here")
    assert _fs_reads("Art-Surgeon was", "the Art-Surgeon was here")


# --- test_number_classes_relations

_nc_ROMAN = {
    chr(0x2160 + i): letters
    for i, letters in enumerate(
        ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "L", "C", "D", "M"]
    )
}

_nc_LABEL_PAIRS = [
    ("1234", "|1|2|3|4|"),
    ("10²", "10^2"),
    ("kg^{-1}", "kg<sup>-1</sup>"),
    ("kg⁻¹", "kg<sup>-1</sup>"),
    ("λόγος", "λόγοσ"),
    ("Name¹", "Name<sup>1</sup>"),
    ("Name", "Name¹"),
    ("Name", "Name<sup>1234</sup>"),
    ("Name here", "Name ____ here"),
    ("x ≤ 5", "$x \\le 5$"),
    ("ABC", "A B C"),
    ("Name :", "Name&nbsp;:"),
    ("Name", "Vu<br>Name"),
]


def default_ignorables() -> list[str]:
    import sys

    import regex

    return regex.findall(r"\p{Default_Ignorable_Code_Point}", "".join(map(chr, range(sys.maxunicode + 1))))


_nc_FRACTION_FORMS = [
    ("{a} {b}/{c}", "{a}{b}/{c}"),
    ('{a} {b}/{c}"', '{a}{b}/{c}"'),
    ("w {a} {b}/{c} in", "w {a}{b}/{c} in"),
    ("{a} / {b} / 19{c}{c}", "{a}{b} / {b} / 19{c}{c}"),
    ("{a} {b} / {c} {a}", "{a}{b} / {c}{a}"),
]

_nc_CARET_GOLDS = ["e^x", "e^-x", "e^2 ab", "m^-1", "x^y", "n^ab", "a^2", "2^-x", "t^12 s"]


def caret_insertions(gold: str) -> list[str]:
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


_nc_PROSE_WORDS = ["d'Avaray", "Smith", "the comte", "Louis", "Kodak"]

_nc_MARK_FORMS = ["⁵", "<sup>5</sup>", "<sup>a</sup>", "^5", "<sup>†</sup>"]


def cell(gold: str, cell: str, budget: int = 0) -> bool:
    from metamorphic.common import runners
    from omni_parse_bench.scorers.unit_tests.table_cells import TableCell

    claim = TableCell(
        cell=gold,
        relations={"left_heading": "Row"},
        max_diffs=budget,
        headings=("Col",),
        section=None,
        row_groups=(),
        shapes={},
    )
    page = f"<table><tr><th></th><th>Col</th></tr><tr><td>Row</td><td>{cell}</td></tr></table>"
    return runners.TYPES["table_cell"][1](claim, views.html(page))[0]


_nc_CODE_SHAPES = ["DL", "LD", "DLD", "LDL", "DLDL", "LDLD", "DLDLD", "LDLDL", "DLDLDL"]

_nc_CODE_RUNS = [("A", "B", "C"), ("AB", "CD", "EF"), ("ABC", "DEF", "GHI")]

_nc_CODE_DIGITS = ("9", "12", "305")


def code_words(shape: str, letters: tuple[str, ...]) -> str:
    """A code of the shape (`D` a digit group, `L` a letter run), its runs taken in turn from `letters`."""
    runs, digits = iter(letters * 2), iter(_nc_CODE_DIGITS * 3)
    return "".join(next(digits) if ch == "D" else next(runs) for ch in shape)


_nc_RAISED_HOSTS = ["Quartile", "Total", "Nutrient Quartile"]

_nc_RAISED_GOLDS = ["2", "23", "e", "ab", "e2", "x9"]  # a plain run of digits, of letters, of both

_nc_RAISED_EXTRAS = [
    ("7{g}", "a digit before"),
    ("{g}7", "a digit after"),
    ("q{g}", "a letter before"),
    ("{g}q", "a letter after"),
]


def raised(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{html}</p>")


_nc_ORDINAL_FORMS = [
    "{a}",
    "{a} to {b}",
    "{a}–{b}",
    "{a}-{b}",
    "{a} – {b}",
    "the {a}–{b} day",
    "{a}, {b}",
    "{a}/{b}",
]

_nc_ORDINAL_PAIRS = [
    ("1st", "2nd"),
    ("2nd", "3rd"),
    ("3rd", "4th"),
    ("10th", "100th"),
    ("21st", "22nd"),
    ("5th", "1st"),
]

_nc_DATE_FORMS = ["{d}.{m}.{y}", "{d}/{m}/{y}", "{y}-{m}-{d}"]

_nc_EXP_UNITS = ["kg", "m", "s", "mol", "L", "mol·kg", "m s", "x 5 m", "kg m"]

_nc_EXP_GLYPHS = ["⁻¹", "⁻²", "²", "⁻³"]

_nc_WRAPPERS = ["{}", "<sub>{}</sub>", "<sup>{}</sup>", "<sub><b>{}</b></sub>"]


@given(
    st.sampled_from([("hello", "world"), ("one", "two"), ("Name", "here")]),
    st.sampled_from(["li", "p", "li-two"]),
)
def test_a_line_break_inside_a_list_item_is_a_blank(words, shape):
    """`list_markers` reads an item that a `<br>` breaks as the item with a blank in its place:
    `hello<br>world` holds the item `hello world`, in an `<li>` and in a written `1.
    hello<br>world`.
    Why it matters for a score: a line break inside an item is a blank in every other type; a
    list whose item wraps in the model's output must not fail its numbering."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import list_markers

    a, b = words
    html = {
        "li": f"<ol><li>{a}<br>{b}</li><li>second item</li></ol>",
        "p": f"<p>1. {a}<br>{b}<br>2. second item</p>",
        "li-two": f"<ol><li>{a}<br>{b}</li><li>second<br>item</li></ol>",
    }[shape]
    assert list_markers.list_markers(list_markers.ListMarkers((f"{a} {b}", "second item")), views.html(html))[
        0
    ]


# --- test_reader_uniform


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
    write the run pass.
    Why it matters for a score: one leader predicate for both sides (chain.md, "Underscores and
    leaders"); a rule on one side only passes a page for a gold it fails the other way round."""
    a, b = words.split("|")
    run = glyph * n
    want = n >= 4

    def present(gold, page):
        return runners.run(
            "present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(f"<p>{page}</p>")
        )[0]

    def cell(gold, page):
        t = table_cells.TableCell(gold, {}, 0, (), None, (), {})
        return table_cells.table_cell(t, views.html(f"<table><tr><td>{page}</td></tr></table>"))[0]

    def present_exact(gold, page):
        from omni_parse_bench.scorers.unit_tests import schema, text_claims

        return text_claims.found(schema.Text(gold, 0, (), True), views.html(f"<p>{page}</p>"))[0]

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

    for check in (present, present_exact, cell, *locators):
        with witness_check(locals()):
            assert check(f"{a} {b}", f"{a} {run} {b}") == want, (check.__name__, n, "page")
        with witness_check(locals()):
            assert check(f"{a} {run} {b}", f"{a} {b}") == want, (check.__name__, n, "gold")
        with witness_check(locals()):
            assert check(f"{a} {run} {b}", f"{a} {run} {b}"), (check.__name__, n, "both")


@given(
    st.sampled_from([".", "-", "\u00b7"]), st.integers(0, 3), st.integers(0, 3), st.booleans(), st.booleans()
)
def test_leaders_and_struck_text_compose_and_each_side_reads_its_own_leader(
    glyph, gold_at, page_at, struck, gold_has
):
    """A gold and a page that say the same five words are one verdict (pass) whatever leader runs of
    four dots, middle dots or dashes either side writes between two of them, wherever each writes
    them, and whether or not the page also writes a short struck word: the leader readings and the
    struck reading compose.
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
        "present",
        _ru_parse("present", {"content": _ru_a(write(gold_at, gold_has))}),
        views.html(f"<p>{page}</p>"),
    )[0], (write(gold_at, gold_has), page)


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
            ("Name", "Na\u200cme"),
            ("Na\u200cme", "Name"),
            ("می\u200cخواهم", "میخواهم"),
            ("میخواهم", "می\u200cخواهم"),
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
    numeral, Greek letters, joiners and the Turkish dotted capital."""
    gold, page = pair
    v = _ru_verdicts(gold, page)
    assert v["blank_field"] == v["present"], (pair, v["blank_field"], v["present"])


@given(
    st.sampled_from(["123", "4057", "AB12CD", "185052"]),
    st.data(),
    st.sampled_from(["b", "i", "em", "strong", "span"]),
)
def test_inline_markup_on_a_comb_box_changes_no_verdict(joined, data, tag):
    """On a comb written one box per character with blanks, `present` gives the same verdict for a
    gold of the characters joined (found) and for a gold that changes one character (not found)
    whether or not any run of boxes is wrapped in `b`, `i`, `em`, `strong` or `span`.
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
        with witness_check(locals()):
            assert runners.run("present", _ru_parse("present", {"content": _ru_a(joined)}), view)[0], page
        with witness_check(locals()):
            assert not runners.run("present", _ru_parse("present", {"content": _ru_a(wrong)}), view)[0], page


@given(
    st.lists(st.sampled_from("0123456789"), min_size=2, max_size=5),
    st.lists(st.sampled_from("ABCDEFGH"), min_size=1, max_size=3),
    st.sampled_from(["|", " | "]),
    st.sampled_from(["{}", "boxes"]),
)
def test_a_barred_run_reads_each_cell_as_one_box_a_trailing_letter_too(digits, letters, sep, joined_gold):
    """In a run of boxes separated by `|` every cell is one box, a capital after the digits
    included: gold `12A` is found on the page `1|2|A` and `1 | 2 | A`, by `present` and `order`;
    a run of blanks keeps its unit-letter exception (`0.005 8 8 S`, in `combs.py`), and
    an underscore is no separator (`1_2_3` is not `123`).
    Why it matters for a score: a bar is a drawn box, so what it holds is a character of the field."""
    boxes = [*digits, *letters]
    text = "".join(boxes)
    gold = text if joined_gold == "{}" else sep.join(boxes)
    page = sep.join(boxes)
    html = f"<p>N° {page}</p>"
    assert runners.run("present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(html))[0], (
        gold,
        page,
    )
    assert runners.run(
        "order", _ru_parse("order", {"before": _ru_a("N°"), "after": _ru_a(gold)}), views.html(html)
    )[0], (
        gold,
        page,
    )
    assert not runners.run(
        "present", _ru_parse("present", {"content": _ru_a(text)}), views.html(f"<p>N° {'_'.join(boxes)}</p>")
    )[0]


@given(st.sampled_from(ANCHORS), st.sampled_from(ANCHORS), st.sampled_from(["BODYTEXT", "some words here"]))
def test_a_page_that_writes_the_anchors_and_the_content_passes_present(start, end, body):
    """A `present` test whose text is a start anchor, a body and an end anchor, written on the page in
    that order, passes on that page, whatever the anchors end in (a quantity and its unit, a footnote
    mark, a leader, a comb of barred boxes): what an anchor writes is the anchor's, not the body's.
    Why it matters for a score: a page identical to its gold must pass every test written from it."""
    if start == end:
        return
    page = f"<p>{start} {body} {end}</p>"
    params = _ru_parse("present", {"content": _ru_a(f"{start} {body} {end}")})
    got = runners.run("present", params, views.html(page))
    assert got[0], (start, end, body, got)


@given(
    st.sampled_from([",", ";", ":"]),
    st.sampled_from(["a 12", "Medicine 1980", "x 3.5"]),
    st.sampled_from(["85", "85: 1851-6.", "7 kg"]),
)
def test_a_before_text_ending_in_a_list_separator_is_found_before_a_number(sep, before, after):
    """`order(before="a 12;", after="85")` passes the page `<p>a 12;</p><p>85</p>` at budget 0: the
    separator is the same character in the list of numbers the page reads and at the end of the
    text.
    Why it matters for a score: the perfect answer to an order test failed it when the second
    text began with a number."""
    text = before + sep
    page = f"<p>{text}</p><p>{after}</p>"
    assert runners.run(
        "order",
        _ru_parse(
            "order", {"before": {"text": text, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}}
        ),
        views.html(page),
    )[0], (text, after)
    assert runners.run("present", _ru_parse("present", {"content": _ru_a(text)}), views.html(page))[0], text


# --- test_release_defects
_rd_BASES = st.sampled_from(["L", "g", "a", "x", "f"])

_rd_SUBS = st.sampled_from(["i", "0", "j", "n"])

_rd_PRIMES = st.sampled_from([("'", "′"), ("''", "″"), ("'''", "‴")])


def _rd_equation(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), "<p>$$" + page + "$$</p>")


_rd_ANCHORS = st.sampled_from([("a b*", "c"), ("Mean (SD)*", "d"), ("Table 3*", "e"), ("x y†", "z")])


def _rd_region(text: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(text, 0)), page)


_rd_UNITS = st.sampled_from(["°C", "°F", "mm", "kg", "%", "m/s"])

_rd_RUNS = st.sampled_from(["  ", "   ", "    "])

_rd_LEADS = st.sampled_from(["x", "at", "Temp"])


def _rd_present(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>")


_rd_FRACTIONS = st.sampled_from([("¼", "1/4"), ("½", "1/2"), ("¾", "3/4"), ("⅓", "1/3"), ("⅛", "1/8")])

_rd_WHOLES = st.sampled_from(["1974", "12", "7", "250"])

_rd_HYPHENS = st.sampled_from(["-", "–"])

_rd_GAPS = st.sampled_from(["{h}", " {h} ", "{h} "])

_rd_FIRSTS = st.sampled_from(["alpha", "Total", "see", "Smith"])

_rd_SECONDS = st.sampled_from(["beta", "due", "table", "Jones"])

_rd_MARKS = st.sampled_from([" ¹", " <sup>1</sup>", "¹ "])

_rd_TEXT_CMDS = st.sampled_from(["text", "textbf", "textit", "textrm", "mbox"])

_rd_PHRASES = st.sampled_from(
    [
        "retain a copy of this request",
        "keep this notice for your own records",
        "return the form to the office by mail",
    ]
)


def _rd_page_passes(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), "<p>" + html + "</p>")


_rd_END_MARKS = st.sampled_from(
    [
        "<sup>a</sup>",
        "<sup>1</sup>",
        "<sup>a,b</sup>",
        "\u1d43",
        "\u00b9",
        "$^{a}$",
        "\\( ^a \\)",
        "*",
        "\u2020",
    ]
)

_rd_LABELS = st.sampled_from(["Men reporting sex with men (GBMSM)", "Total", "Age group", "Smoking status"])

_rd_RELATIONS = st.sampled_from(["left_heading", "left", "top_heading"])


def _rd_cell_test(relation_kind: str, label: str) -> table_cells.TableCell:
    return table_cells.TableCell("0.513", {relation_kind: label}, 0, ("P value",), "", (), {})


def _rd_label_page(relation_kind: str, label: str, mark: str) -> str:
    if relation_kind == "top_heading":
        return f"<table><tr><td>{label}{mark}</td></tr><tr><td>0.513</td></tr></table>"
    return f"<table><tr><td></td><td>P value</td></tr><tr><td>{label}{mark}</td><td>0.513</td></tr></table>"


_rd_ITEMS = st.sampled_from(
    ["Two numbers differ", "Another item here", "Samples were washed twice", "Results follow"]
)

_rd_ORDERS = st.sampled_from(
    [
        ("1", 1, ""),
        ("a", 1, ' type="a"'),
        ("A", 2, ' type="A"'),
        ("i", 3, ' type="i"'),
        ("3", 3, ' start="3"'),
    ]
)


def ol(items: list[str], attrs: str = "") -> str:
    return f"<ol{attrs}>" + "".join(f"<li>{x}</li>" for x in items) + "</ol>"


def _rd_enumerator(kind: str, n: int) -> str:
    return {
        "1": str(n),
        "a": "abcdefgh"[n - 1],
        "A": "ABCDEFGH"[n - 1],
        "i": ["i", "ii", "iii", "iv", "v"][n - 1],
    }[kind]


def _rd_present_test(name: str, text: str = "hello"):
    spec = {
        "id": name,
        "test_type": "_rd_present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


def _rd_absent_test(name: str, text: str = "zzzq wxyv quux plugh frobnicate"):
    spec = {
        "id": name,
        "test_type": "absent",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


def _rd_sized(cap: str, n: int) -> str:
    """An output `n` over/under one cap, the words `hello` first: text (`hello` + filler), depth,
    elements or raw size."""
    from omni_parse_bench.reading import caps

    if cap == "text":
        return "<p>hello " + "a" * (caps.MAX_TEXT - 6 + n) + "</p>"
    if cap == "depth":
        return "<p>hello</p>" + "<div>" * (caps.MAX_DEPTH + n) + "</div>" * (caps.MAX_DEPTH + n)
    if cap == "groups":
        return (
            "<p>hello</p><p>$" + "^{x" * (caps.MAX_GROUPS + n) + "1" + "}" * (caps.MAX_GROUPS + n) + "$</p>"
        )
    if cap == "unclosed":
        return "<p>hello</p>" + "<b>x</i>" * (caps.MAX_UNCLOSED + n)
    if cap == "elements":
        return "<p>hello</p>" + "<b></b>" * (caps.MAX_ELEMENTS - 1 + n)
    return "<p>hello</p><!--" + "x" * (caps.MAX_RAW - 19 + n) + "-->"


_rd_CAPS = st.sampled_from(["text", "depth", "groups", "unclosed", "elements", "raw"])

_rd_EQUATIONS = st.sampled_from(
    [("x^2+(2m-4)x<0", "x²+(2m-4)x&lt;0"), ("y^2=4ax", "y²=4ax"), ("a^2+b^2=c^2", "a²+b²=c²")]
)

_rd_CJK_RUNS = st.text(
    alphabet=st.sampled_from("因为所以解得由此可故のこうしてカタカナ"), min_size=1, max_size=3
)


def _rd_latex_page(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), f"<p>{html}</p>")


def _rd_repeated(content, count: int, page: str) -> bool:
    return passes(repeat.Repeat(content, count), page)


_rd_NUMBERS = st.sampled_from(["33", "55", "11"])


def _rd_passages(n: int, text_chars: int) -> str:
    """A page of about `text_chars` characters of text in which one 16-word run occurs `n` times: `hello`, a
    word written `n + 15` times (every window of it is the same run), and distinct words to fill the rest."""
    body = "<p>hello</p><p>" + "a " * (n + 15) + "</p>"
    fill, k = [], 0
    while len(body) + sum(len(w) + 1 for w in fill) < text_chars:
        fill.append(f"w{k:x}q")
        k += 1
    return body + "<p>" + " ".join(fill) + "</p>"


def _rd_ratio_passes(ratio: float, rows: list[list[str]]) -> bool:
    page = (
        "<p>Results</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )
    return table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(ratio), views.html(page))[0]


_rd_NAMES = st.sampled_from(["Marcus Thompson", "Albert Smith", "Wolfe Powell"])

_rd_FIELDS = st.sampled_from(["Date of birth:", "Place of issue:", "Signature:"])

_rd_TAGS = st.sampled_from(["<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"])


def _rd_blank(label: str, page: str) -> bool:
    return passes(
        schema.Present(
            schema.Text(label, 0),
        ),
        page,
    )


_rd_GROUPS = ["SERVICE NOT INCLUDED OVER 400 AMPS", "Residential", "Fees for new dwellings"]

_rd_LABEL_ROWS = [
    "<tr><td colspan=3>{g}</td></tr>",
    "<tr><td colspan='3'><b>{g}</b></td></tr>",
    "<tr><td>{g}</td><td></td><td></td></tr>",
]


def _rd_grouped(group: str, label_row: str, rows: int, other: str | None = None) -> str:
    """A table with a header row, a row group `group` written as a row of its own, `rows` rows of
    data under it,
    and (with `other`) a second group row and its row of data below."""
    body = "".join(f"<tr><td>C{i}</td><td>d{i}</td><td>${100 + i}</td></tr>" for i in range(rows))
    more = label_row.format(g=other) + "<tr><td>Z</td><td>zz</td><td>$999</td></tr>" if other else ""
    return (
        "<table><tr><td>Code</td><td>Description</td><td>Fee</td></tr>"
        + label_row.format(g=group)
        + body
        + more
        + "</table>"
    )


def t(kind, args, settings=None, output="html"):
    return {
        "id": "a",
        "test_type": kind,
        "output_type": output,
        "derivation": "authored",
        "tags": ["Latn", "eng"],
        **schema_form.placed(kind, args, settings),
    }


TX = {"text": "Johnathan Quincy Smithers", "max_diffs": 2}

LB = {"text": "Name:", "max_diffs": 0}

SPAN = {"text": "Total due", "max_diffs": 0}

_rd_PAIRS = {
    "absent": (
        t("absent", {"content": TX}),
        t("_rd_present", {"content": TX}, {"absent": True}),
    ),
    "blank_field": (
        t("blank_field", {"label": LB}),
        t("_rd_present", {"content": LB}, {"blank_after": True}),
    ),
    "count": (
        t("repeat", {"content": LB, "count": {"value": 3}}),
        t("repeat", {"content": LB}, {"expected_count": 3}),
    ),
    "max_tables": (t("max_tables", {"max": {"value": 2}}), t("max_tables", {}, {"max_tables": 2})),
    "empty_cell_ratio": (
        t("empty_cell_ratio", {"max": {"value": 0.5}}),
        t("empty_cell_ratio", {}, {"max_empty_cell_ratio": 0.5}),
    ),
    "layout_absent": (
        t("layout_absent", {"kinds": {"value": ["table"]}}, output="blocks"),
        t("layout_absent", {}, {"kinds": ["table"]}, output="blocks"),
    ),
    "format_marks": (
        t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True}}}),
        t("format", {"span": SPAN}, {"marks": ["bold"]}),
    ),
    "format_forbidden": (
        t("format", {"span": {"text": "Total due"}, "marks": {"value": {"italic": False}}}),
        t("format", {"span": SPAN}, {"absent": ["italic"]}),
    ),
    "format_mixed": (
        t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True, "italic": False}}}),
        t("format", {"span": SPAN}, {"marks": ["bold"], "absent": ["italic"]}),
    ),
}

FM = {"bold": True, "italic": False}

MATHY = (
    "<p><b>Lemma 3.4.2.</b> <i>Let <math>\\mathbf{m} = \\mathbf{m}_1 + \\dots + \\mathbf{m}_k "
    "\\in \\mathcal{Mult}_{R, \\square}</math> as above. Then</i></p>"
    '<p><math display="block">\\mathcal{W}(\\mathcal{S}_{gen}(\\mathbf{m})) \\cong '
    "\\mathcal{S}_{gen}(\\mathbf{m}_1) "
    "\\times \\dots \\times \\mathcal{S}_{gen}(\\mathbf{m}_k)</math></p>"
    "<p><i>and hence for <math>\\mathbf{m}' \\in \\mathcal{Mult}_{R, \\square}</math> a second "
    "multisegment</i></p>"
)

FORMAT_PAGES = [
    # name, before, span, after, marks, absent, page, expected
    ("caret-sup", "x", "2", "+ 1", ("sup",), (), "<p>x^2 + 1</p>", True),
    ("caret-sup-tag", "x", "2", "+ 1", ("sup",), (), "<p>x<sup>2</sup> + 1</p>", True),
    ("caret-sup-glyph", "x", "2", "+ 1", ("sup",), (), "<p>x\u00b2 + 1</p>", True),
    ("caret-not-absent", "x", "2", "+ 1", (), ("sup",), "<p>x^2 + 1</p>", False),
    ("plain-not-sup", "x", "2", "+ 1", ("sup",), (), "<p>x2 + 1</p>", False),
    ("caps-exact", None, "US", None, ("bold",), (), "<p>in <b>US</b></p>", True),
    ("caps-case-folds", None, "US", None, ("bold",), (), "<p>in <b>us</b></p>", True),
    ("caps-in-context", "in US ", "total", None, ("bold",), (), "<p>in us <b>total</b></p>", True),
    (
        "edge-symbols",
        "-",
        "distinguishing",
        ")",
        (),
        ("italic",),
        "<p><i>future distinguishing</i> and a d-distinguishing) one</p>",
        True,
    ),
    (
        "edge-symbols-other",
        "-",
        "distinguishing",
        ")",
        (),
        ("italic",),
        "<p>a d-distinguishing) one and <i>future distinguishing</i></p>",
        True,
    ),
    ("across-math", None, "a second multisegment", None, ("italic",), (), MATHY, True),
    ("across-math-absent", None, "a second multisegment", None, (), ("italic",), MATHY, False),
]

SPAN_CLAIMS = [
    ("sign", "x ", "-5", None, "<p>x <b>5</b></p>", False),
    ("sign-kept", "x ", "-5", None, "<p>x <b>-5</b></p>", True),
    ("separator", None, "1,240", " total", "<p><b>1240</b> total</p>", False),
    ("separator-kept", None, "1,240", " total", "<p><b>1,240</b> total</p>", True),
    ("currency", "cost ", "$677", None, "<p>cost <b>677</b></p>", False),
    ("_rd_blank-between-digits", "code ", "10 20", " ok", "<p>code <b>1020</b> ok</p>", False),
    ("caps-inside", "start ", "start US end", None, "<p>start <b>start us end</b></p>", True),
    ("caps-inside-kept", "start ", "start US end", None, "<p>start <b>start US end</b></p>", True),
    ("footnote-dagger", None, "Total†", " revenue", "<p><b>Total</b> revenue</p>", False),
    ("kaf", None, "كتب", None, "<p><b>کتب</b></p>", True),
    ("math-in-span", None, "$x \\le 5$", None, "<p><b>x ≤ 5</b></p>", True),
    ("edge-inside-a-word", "con", "cat", "enate", "<p>con<b>cat</b>enate</p>", True),
    (
        "edge-inside-italic",
        "l'",
        "Histoire des plantes",
        " de",
        "<p>l'<i>Histoire des plantes</i> de</p>",
        True,
    ),
    (
        "mark-inside-span",
        None,
        "Smith and Jones",
        " said",
        "<p><b>Smith<sup>1</sup> and Jones</b> said</p>",
        True,
    ),
    ("bracket-inside-span", None, "Smith and Jones", " said", "<p><b>Smith [1] and Jones</b> said</p>", True),
    (
        "struck-after-span",
        None,
        "Smith and Jones",
        " said",
        "<p><b>Smith and Jones</b><s>extra</s> said</p>",
        True,
    ),
]


@given(_rd_LEADS, st.integers(5, 95), _rd_UNITS, _rd_RUNS, _rd_RUNS, st.booleans())
def test_a_run_of_spaces_in_a_gold_is_one_blank(lead, n, unit, run1, run2, gap_in_page):
    """A text test whose string holds a run of spaces (`x 20  °C y`) passes the page that writes the
    same run and the page
    that writes one space, and the string with one space passes the page that writes the run.
    Why it matters for a score: a run of white space is one _rd_blank on a page, and the gold's run
    reads as the page's does."""
    gold = f"{lead}{run1}{n}{run2}{unit} y"
    single = f"{lead} {n} {unit} y"
    page = single if gap_in_page else gold
    assert _rd_present(gold, page), (gold, page)
    assert _rd_present(single, gold), (single, gold)
    assert _rd_present(gold, single), (gold, single)

    assert [t.text for t in chain.tokens_of_gold("1/2  $ab")] == ["1", "/", "2 $", "ab"]
    _canon = lambda text: [t.canon for t in chain.tokens_of_gold(text)]
    assert _canon("%_$)12    *1,240^$") == _canon("%_$)12 *1,240^$")


@given(_rd_LEADS, st.integers(5, 95), _rd_UNITS, _rd_RUNS, st.integers(0, 1))
def test_a_run_of_spaces_does_not_hide_a_changed_number_or_unit(lead, n, unit, run, how):
    """The same test fails the page whose number is one more and the page with another unit, as the
    string with one space does.
    Why it matters for a score: reading the gold's run as one _rd_blank must not make a different
    quantity equal."""
    gold = f"{lead} {n}{run}{unit} y"
    other_unit = "km" if unit != "km" else "mm"
    page = {0: f"{lead} {n + 1} {unit} y", 1: f"{lead} {n} {other_unit} y"}[how]
    assert not _rd_present(gold, page), (gold, page)
    assert not _rd_present(f"{lead} {n} {unit} y", page), page


@given(_rd_ITEMS, st.integers(0, 2))
def test_a_wrong_ol_number_fails(item, before):
    """The same test fails when the gold writes another number than the item is drawn with.
    Why it matters for a score: the number is checked, not only the text beside it."""
    items = ["Filler item one"] * before + [item]
    assert not _rd_page_passes(f"{before + 2}. {item}", ol(items)), (item, before)


@given(_rd_ITEMS, _rd_ITEMS, _rd_ORDERS)
def test_a_gold_without_the_ol_number_is_free_of_it(first, second, order):
    """A text test that writes no number passes the same page: the number is free where the gold
    does not write it, also between two
    items.
    Why it matters for a score: a gold transcribed without list numbers must keep the verdict it
    had before the page's numbers were read."""
    _, _, attrs = order
    assert _rd_page_passes(first, ol([first, second], attrs))
    assert _rd_page_passes(f"{first} {second}", ol([first, second], attrs))


@given(_rd_ITEMS)
def test_a_bullet_list_has_no_number_and_a_number_alone_is_no_text(item):
    """A `<ul>` item is drawn with no number, so a test that writes one fails it; and a test that is
    only the number of an `<ol>`
    item (`1.`) is not found by the number the list draws.
    Why it matters for a score: a bullet is no number, and a page of empty numbered items is no
    text the gold can find."""
    assert not _rd_page_passes(f"1. {item}", f"<ul><li>{item}</li></ul>"), item
    assert not _rd_page_passes("1.", "<ol><li></li><li></li></ol>"), item


@given(_rd_ITEMS, st.integers(1, 4), st.integers(2, 4))
def test_a_list_number_is_not_text_the_page_wrote(item, number, size):
    """An absent test of a number (`3`) passes an `<ol>` page that writes it nowhere, and a text
    test that is only a number is not
    found by a number the list draws, so it fails the page where it is found only as that number.
    Why it matters for a score: a number the page did not write is not a hit for a test that
    counts or forbids it."""
    page = ol([item] * size)
    assert text_claims.absent(schema.Absent(schema.Text(str(number), 0)), views.html(page))[0], (
        number,
        size,
    )
    assert not _rd_page_passes(str(number), page), (number, size)


@given(_rd_EQUATIONS)
def test_a_latin_letter_or_another_symbol_still_fails(eq):
    """The same test fails when Latin letters are glued before the _rd_equation, and when an exponent is
    another, whether or not CJK
    characters stand before it.
    Why it matters for a score: only a CJK character is an edge; a word, a different symbol or a
    longer number is another expression."""
    gold, text = eq
    assert not _rd_latex_page(gold, "ab" + text), gold
    assert not _rd_latex_page(gold, "因为" + text.replace("²", "³", 1)), gold


@given(_rd_NUMBERS)
def test_an_enumerator_opens_no_copy_of_a_number(number):
    """A repeat test of a number counts the copies the page writes: the number an `<ol>` item is
    printed with, then the item's own first digit, is no copy of
    a two-digit number.
    Why it matters for a score: the list's number is free text; a `33` read across it and the
    digit after it is a copy nobody wrote."""
    d = number[0]
    page = f"<p>Lat {number} N</p><ol start='{d}'><li>{d}. The first item</li></ol>"
    assert _rd_repeated(schema.Number(number), 1, page), number
    assert not _rd_repeated(schema.Number(number), 2, page), number


@given(st.sampled_from(["Remarks 8.1:", "Note 2.5:", "Case 12.3:"]))
def test_a_number_before_a_list_does_not_run_into_its_enumerator(heading):
    """A page whose heading ends with a number and a colon, followed by an ordered list, holds the
    heading once.
    Why it matters for a score: the colon belongs to the heading; reading it as part of a ratio
    with the list's first number makes the heading unfindable."""
    page = f"<h1>{heading}</h1><ol><li>(i) a</li><li>(ii) b</li></ol>"
    assert _rd_repeated(schema.Text(heading, 0), 1, page), heading
    # nor is the list's number a digit of the heading's number with an edit to spend: a claim that
    # adds it (`Table 1 1`) is not
    # found where the page writes `Table 1` and a list (the browser prints the `1.`; it is no text
    # the page wrote)
    for bare in ("Table 1", "Item 3,"):
        for items in ("<li>(i) a</li>", "<li>a</li><li>b</li>"):
            with witness_check(locals()):
                assert not passes(
                    schema.Present(schema.Text(bare + " 1", 1)), f"<h1>{bare}</h1><ol>{items}</ol>"
                ), (bare, items)


@given(
    st.sampled_from([("1", "Office, Agency, or Court"), ("2", "Current address"), ("3", "Alien last name")])
)
def test_a_claim_that_writes_the_number_of_a_list_item_finds_it(item):
    """A repeat test whose text opens on the number an `<ol>` item is printed with (`1. Office,
    Agency, or Court`) counts that item once, and finds none where the item
    is numbered otherwise or the text has no number.
    Why it matters for a score: the printed number is the claim's own first word; a list number
    creates no copy of a text that does not write it, and removes none of one that does."""
    number, text = item
    page = f"<ol start='{number}'><li>{text}</li></ol>"
    assert _rd_repeated(schema.Text(f"{number}. {text}", 0), 1, page), page
    # (and not zero: the item that opens on the number the claim writes is a place of it, the
    # claim's own first word)
    assert not _rd_repeated(schema.Text(f"{number}. {text}", 0), 0, page), page
    other = str(int(number) % 3 + 1)
    assert _rd_repeated(schema.Text(f"{other}. {text}", 0), 0, page), page
    assert _rd_repeated(schema.Text(text, 0), 1, page), page


@given(
    st.sampled_from(
        [
            ("Current address 1", "79 Albert Terrace"),
            ("Ship to 7", "12 Elm Road"),
            ("Unit 2", "8 High Street"),
        ]
    )
)
def test_a_list_number_inside_a_claim_is_optional(item):
    """A _rd_present test over text that runs from one `<li>` into the next passes whether its text
    leaves out the number the list prints before the second item, or writes it,
    and fails where its text writes another number there.
    Why it matters for a score: an _rd_enumerator is an optional token: never an edit and never in
    the way of a text that does not write it."""
    first, second = item
    page = (
        f"<ol><li>Name</li><li>{first}</li><li>{second}</li></ol>"  # the browser numbers the third item `3.`
    )
    for claim in (f"{first} {second}", f"{first} 3. {second}"):
        with witness_check(locals()):
            assert passes(blank_fields.BlankField(schema.Text(claim, 0)), page), (claim, page)
    assert not passes(schema.Present(schema.Text(f"{first} 8. {second}", 0)), page), page


@given(st.text("0123456789", min_size=3, max_size=6), st.sampled_from(["’s", "'s", ""]))
def test_a_possessive_after_a_comb_is_read_with_its_number(digits, suffix):
    """A text test whose text is a number with a possessive (`810’s`) passes the page that writes
    the number one digit per box (`8 1 0’s`), and fails when one digit changes.
    Why it matters for a score: a comb's boxes are free spacing of the number, and a possessive
    after it is the number's own ending."""
    gold = f"section {digits}{suffix} requirements"
    boxes = f"section {' '.join(digits)}{suffix} requirements"
    assert passes(schema.Present(schema.Text(gold, 0)), f"<p>{boxes}</p>"), boxes
    other = str((int(digits[0]) + 1) % 10) + digits[1:]
    assert not passes(
        schema.Present(schema.Text(gold, 0)),
        f"<p>section {' '.join(other)}{suffix} requirements</p>",
    ), other


@given(st.sampled_from(["☐", "☒", "☑", "✓", "✗", "□"]), st.sampled_from(["char", "dec", "hex", "cell"]))
def test_an_absent_claim_of_one_symbol_glyph_fails_where_the_page_writes_it(glyph, how):
    """A _rd_present test with absent of one symbol glyph (no letter, no digit) is accepted without the
    floor of words or characters, passes an output that does not write the glyph, and fails one that
    writes it as the character, as an entity or in a cell; one letter, a digit or two glyphs still
    fail the loader's floor.
    Why it matters for a score: a checkbox is a claim of one character; the floor of words or
    characters is for text that names a reading with letters or digits (_rd_present-absent.md)."""
    test = _tests._absent("w", {"content": {"text": glyph, "max_diffs": 0}}, {})
    written = {"char": glyph, "dec": f"&#{ord(glyph)};", "hex": f"&#x{ord(glyph):x};", "cell": glyph}[how]
    page = (
        f"<table><tr><td>{written}</td></tr></table>" if how == "cell" else f"<p>{written} Pay by cheque</p>"
    )
    assert not passes(test, page), (glyph, how)
    assert passes(test, "<p>Pay by cheque</p>"), glyph
    for short in ("a", "5", glyph + glyph, "ab"):
        try:
            _tests._absent("w", {"content": {"text": short, "max_diffs": 0}}, {})
        except ValueError:
            continue
        raise AssertionError(f"{short!r} accepted as an absent claim")


# --- test_text_edges
def _wrap_page(p: str) -> str:
    return p if p.startswith("<") else f"<p>{p}</p>"


def agree(pairs: list[tuple[str, str]], expected: bool) -> list:
    """The (gold, page, verdicts) of the pairs on which the claims disagree or do not give `expected`."""
    bad = []
    for gold, page in pairs:
        v = claim_verdicts(gold, _wrap_page(page))
        if set(v.values()) != {expected}:
            bad.append((gold, page, v))
    return bad


PADDED_TEXT = [
    ("Total", "$ Total $"),
    ("Total", "$ Total$"),
    ("Total", "$Total $"),
    ("kg", "$ kg $"),
    ("a b", "$ a b $"),
    ("mg/L", "$ mg/L $"),
    ("Total due", "$ Total due $"),
    ("n = 15", "$ n = 15 $"),
    ("Total", "<table><tr><td>$ Total $</td></tr></table>"),
]

PADDED_TEXT_WRONG = [
    ("Totals", "$ Total $"),
    ("Total", "$ Totals $"),
    ("1 001", "\\(1 000\\)"),
    ("1 000", "\\(1 000\\)"),  # TeX drops the blank: the span reads `1000`, a different quantity
    ("a c", "$ a b $"),
]

VALUES = [".77", "5%", "31.5%", "−0.5", "-0.5", "12", "0.77"]

PADS = ["$ {} $", "$ {}$", "${} $", "${}$"]

PADDED_VALUE = [(v, p.format(v)) for v in VALUES for p in PADS]

SPACED_BODIES = ["5 kg", "10 mg", "1 000"]

PADDED_UNIT = [("".join(b.split()), p.format(b)) for b in SPACED_BODIES for p in PADS]

PADDED_UNIT_SPACED = [(b, f"${b}$") for b in SPACED_BODIES]

PADDED_VALUE_WRONG = [("0.78", "$ .77 $"), ("5 g", "$ 5 kg $"), ("6%", "$ 5% $"), ("0.5", "$ −0.5 $")]

TWO_PRICES = [("5 - 3", "$ 5 - 3 $")]

QUOTES = [("“", "”"), ("‘", "’"), ("«", "»"), ("„", "“"), ("(", ")"), ('"', '"'), ("'", "'")]

QUOTED = [
    (f"{a}{w}{b}", f"{a}{w}<sup>{m}</sup>{b}")
    for a, b in QUOTES
    for w in ("Appearance", "a")
    for m in ("a", "ab", "abcd", "wrong text", "1234567890123")
]

QUOTED_WRONG = [
    ("“Appearance”", "“Appearances<sup>a</sup>”"),
    ("“Appearance”", "“Appearanc<sup>wrong text</sup>”"),
    ("“Appearance”", "“Appearance<sup>abcd</sup>s”"),
]

INTERLINED = [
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

INTERLINED_WRONG = [
    ("−1.62", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("[26]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("”b", "”<sup>a</sup>a"),
]

LEADERS = [
    ("x.... a b", "x.... a .... b"),
    ("x..... a b", "x..... a .... b"),
    ("etc..... a b", "etc..... a .... b"),
    ("[double meaning] ok.... etc.....", "[double .... meaning] ok.... etc....."),
    ("a b c", "a .... b .... c"),
    ("a.... b c d", "a.... b .... c .... d"),
    ("a b.... c", "a .... b.... c"),
    ("x…. a b", "x…. a …. b"),
]

LEADERS_WRONG = [
    ("x.... a b", "x.... a .... c"),
    ("x.... a b", "x... a .... b"),
    ("x.... a b", "x.... a ..b"),
    ("x.... a b", "x.... a ... b"),
    ("x... a b", "x... a ... b"),
]

WRAPPED = [
    ("Meet", "Me-\net"),
    ("Meet", "me-\net"),
    ("Moet", "Mo-\net"),
    ("Develop", "Deve-\nlop"),
    ("develop", "de-\nvelop"),
    ("Developers", "Develop-\ners"),
    ("Meeting", "Meet-\ning"),
    ("Mee", "Me-\ne"),
    ("Meet", "Me-\n et"),
]

WRAPPED_WRONG = [("Meat", "Me-\net"), ("Meet", "Me-\nat"), ("Me et", "Me-\net")]

NAMES = ["FL", "AB", "ABC", "TNFSF", "FeS", "ID"]

CLOSED = [(f"{n}160", p.format(n=n, d="160")) for n in NAMES for p in ("${n}${d}", "\\({n}\\){d}")]

CLOSED_WRONG = [("FL161", "$FL$160"), ("FM160", "$FL$160"), ("TNFSF11", "$ TNFSF $10")]

PRICES = [("US$5", "US$5"), ("5 $5", "5 $5"), ("$5 $6", "$5 $6")]

CH = "്\u200d"  # virama + ZWJ, the legacy tail of a chillu

CHILLU_PAIRS = [
    (a, f"{c}{CH}") for a, c in (("ൺ", "ണ"), ("ൻ", "ന"), ("ർ", "ര"), ("ൽ", "ല"), ("ൾ", "ള"), ("ൿ", "ക"))
]


CHILLU_WRONG = [
    ("എഴുതാൻ", "എഴുതാൽ"),  # ൻ against ൽ
    ("എഴുതാൻ", "എഴുതാന്\u200d".replace("ന", "ല")),
    ("എഴുതാൻ", "എഴുതാന"),  # no virama: ന
    ("എഴുതാൻ", "എഴുതാന\u200d"),
    ("സാധിക്കില്ല", "സാധിക്കില്\u200cല"),
]  # a ZWNJ after a virama before a consonant is drawn

PERSIAN = [("می\u200cخواهم", "میخواهم"), ("میخواهم", "می\u200cخواهم")]

CDOT_GOLDS = [
    ("3 kJ·mol", "kJ", "mol", ""),
    ("−252.79 kJ·mol⁻¹", "kJ", "mol", "^{-1}"),
    ("0.010 mol·kg⁻¹", "mol", "kg", "^{-1}"),
    ("5 mg·L", "mg", "L", ""),
    ("kJ·mol", "kJ", "mol", ""),
]


CDOT_WRONG = [
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{kg}$"),
    ("3 kJ·mol", "$3 \\text{ J} \\cdot \\text{mol}$"),
    ("−252.79 kJ·mol⁻¹", "$-252.79 \\text{ kJ} \\cdot \\text{mol}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}$"),
    ("0.010 mol·kg⁻¹", "$0.011 \\text{ mol} \\cdot \\text{kg}^{-1}$"),
]

PRODUCT_DOTS = equiv.of([["·", "⋅"]])  # the test declares the look-alike class (equiv.md: LOOKALIKE_MARKS)

TILDES = ("~", "\u223c", "\uff5e", "$\\sim$")


TILDE_WRONG = [
    ("at ~ 1 bar", "at - 1 bar"),
    ("at ~ 1 bar", "at \u2248 1 bar"),
    ("at \u223c 1 bar", "at \u2248 1 bar"),
    ("a ~ b", "a - b"),
    ("at ~ 1 bar", "at $\\approx 1$ bar"),
    ("at ~ 1 bar", "at ~ 2 bar"),
    ("at $\\sim 1$ bar", "at - 1 bar"),
]

GROUPS = [
    "Mg(OH)\u2082 x",
    "Ca(OH)\u2082 is",
    "Al\u2082(SO\u2084)\u2083 here",
    "(NH\u2084)\u2082SO\u2084 is",
    "Fe(NO\u2083)\u2083 x",
    "Ca\u2083(PO\u2084)\u2082 x",
    "pH\u2082 x",
    "CaCO\u2083 x",
]

PLAIN = str.maketrans("\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089", "0123456789")

LOWERED = {"\u2082": "<sub>2</sub>", "\u2083": "<sub>3</sub>", "\u2084": "<sub>4</sub>"}


GROUP_WRONG = [
    ("Mg(OH)\u2082 x", "Mg(OH)3 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)\u2083 x"),
    ("Mg(OH)\u2082 x", "Mg(OH) x"),
    ("Al\u2082(SO\u2084)\u2083 here", "Al2(SO4)2 here"),
    ("Fe(NO\u2083)\u2083 x", "Fe(NO3)4 x"),
]


def test_a_gold_with_its_own_dot_run_meets_the_page_leaders():
    """A gold that writes a leader run of four or more dots itself (`x.... a b`) meets the page's
        run as written, and
    the page's interior leader is still the gold's blank (`x.... a .... b`), in every _te_claim; a wrong
        word, a
        run of two or three dots (an ellipsis is text) fails.
    Why it matters for a score: the page's leaders were all read as blanks, so the gold's own dots
    had no run
        to meet."""
    assert not agree(LEADERS, True)
    assert not agree(LEADERS_WRONG, False)


def test_a_table_cell_reads_a_line_end_wrap_as_the_page_reads_it():
    """A hyphen that ends a source line of a cell (`<td>Me-\\net</td>`) joins its word as it does in the text
    (`<p>Me-\\net</p>`): `Meet` is found by `present`, `order`, `repeat` and `table_cell` alike, with a
    capitalized first part and a short second part (`et`); another letter or more text fails.
    Why it matters for a score: the cell read the raw newline as a blank, and a flat `Me- et` is no wrap."""
    assert not agree([(g, f"<p>{p}</p>") for g, p in WRAPPED], True)
    assert not agree([(g, f"<p>{p}</p>") for g, p in WRAPPED_WRONG], False)


@given(
    prefix=st.sampled_from(["", "intro ", "(47,8) ", "x±5 ", "alpha beta gamma delta ", "x " * 12]),
    suffix=st.sampled_from(["", " tail", " omega zeta theta", " y" * 10]),
    pair=st.sampled_from(
        [
            ("CPH-1-A", "www.census.gov/prod/cen2010/cph-1-a.pdf"),
            ("bar-2-b", "docs/ref/bar-2-b/index.html"),
            ("1/2", "ratio(1/2)x"),
            ("<0.05", "sig:p<0.05;ok"),
            ("$5", "price=$5/unit"),
            ("-5", "val(-5)z"),
            ("K-1", "5 W·K-1"),
            ("12345", "a/(47,5)/12345....b"),
        ]
    ),
)
def test_cut_windows_do_not_shift_or_duplicate_under_prefix_and_suffix_padding(prefix, suffix, pair):
    """Adding prefix or suffix text (including site-fork prefixes like `(47,8)` or `x±5`) around a
    cuttable Code never duplicates a `repeat` count, never shifts a window onto unrelated tokens,
    keeps `(lo, hi)` aligned with the forked page cell stream, and never reverses an `order` verdict.
    Why it matters for a score: `_with_cuts` previously added `c1` twice to global token offsets, emitting
    phantom windows clamped onto later tokens and breaking `repeat` and `order` on URLs and codes."""
    from omni_parse_bench.chain.policy import Policy
    from omni_parse_bench.chain.windows import _searched_cells, _tok_cell_spans

    claim, code = pair
    page = f"<p>{prefix}PREMARK {escaped(code)} POSTMARK{suffix}</p>"
    out = chain.tokens_of_output(page)
    gold = ops.tokens_of_gold(claim)
    ws = ops.match(gold, out, "folded", 0)
    b_out = _searched_cells(gold, out, chain.WORDS, Policy())
    spans = _tok_cell_spans(b_out)
    [sole] = ops.non_overlapping(ws)
    assert sole in ws
    for w in ws:
        first_span = spans.get(w.first)
        last_span = spans.get(w.last)
        assert first_span and last_span and first_span[0] <= w.lo < w.hi <= last_span[1]
        span_text = "".join(t.text for t in out[w.first : w.last + 1])
        assert "PREMARK" not in span_text and "POSTMARK" not in span_text and "pdf" not in span_text
    assert passes(repeat.Repeat(schema.Text(claim, 0), 1), page)
    assert not passes(repeat.Repeat(schema.Text(claim, 0), 2), page)
    assert passes(text_claims.Order("PREMARK", claim, 0), page)
    assert not passes(text_claims.Order(claim, "PREMARK", 0), page)
    assert passes(text_claims.Order(claim, "POSTMARK", 0), page)
    assert not passes(text_claims.Order("POSTMARK", claim, 0), page)
