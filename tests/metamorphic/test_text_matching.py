"""Relations of text matching: the edit budget (M3, M23), order (M4, M25), repeat (M5), words broken at a
hyphen (M11), digits glued to an answer (M13), numbers kept exact (M88, M89), vulgar fractions (M90) and
checkbox glyphs (M91, M92), a root sign (M195) and comb fields (M270, M271)."""

import random
import re
import string
import unicodedata

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st

from metamorphic.common import (
    CELL,
    HOLDS,
    ORDER,
    REPEAT,
    TEXT,
    answer_page,
    escaped,
    every_real_test,
    more_evidence,
    passes,
    relation,
    text_strings,
)
from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.reading.fold import fold
from omni_parse_bench.reading.reader import combs


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard, sharded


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
FIXED = (1, 8, 14)  # the letters M3 edits: none at an end of ANCHOR, none next to another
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
            lambda k: text_claims.Present(text_claims.Text(ANCHOR, k)),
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


@relation(HOLDS, pool="text, order, table_cell")
@given(st.sampled_from([*TEXT, *ORDER, *CELL]), st.integers(0, 3), st.randoms(use_true_random=False))
def test_a_test_that_passes_with_k_edits_allowed_passes_with_more(t, edits, rnd):
    """A text, order or table_cell test that passes with k edits allowed also passes with k + 1, and passes on
    its own answer at its own max_diffs. And on one fixed 26-character text with j = 0 to 3 of its inner
    letters edited, the budget needed is exactly j: for j substitutions in present, order and table_cell; for
    j inserted or j deleted letters in order; for j deleted letters inside a longer line in present (M23a
    gives inserted and deleted letters in present; M23b gives the edits table_cell forgives).
    [M3]
    Why it matters for a score: a larger edit budget may only forgive more, never fail a page it passed."""
    # Given a test, and a page holding its answer written `edits` edits off
    p = t.params
    if isinstance(p, text_claims.Present):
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
            if isinstance(p, text_claims.Present)
            else p._replace(max_diffs=k)
        )

    got = [passes(budget(k), page) for k in range(7)]
    # Then once it passes it keeps passing; with no edit it passes at its own budget (the gold's max_diffs)
    assert got == sorted(got), got
    if edits == 0:
        assert got[p.content.max_diffs if isinstance(p, text_claims.Present) else p.max_diffs]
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
        assert needs_exactly(got := verdicts(kind, edited(mode, at), padded), edits), (kind, mode, got)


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


@relation(HOLDS, domain=EDITS_DOMAIN + "; the page holds the text alone or between other words")
@example(mode="insert", positions={7, 15, 24}, padded=False)
@given(
    st.sampled_from(["insert", "delete"]),
    st.sets(st.sampled_from(INNER), min_size=1, max_size=4),
    st.booleans(),
)
def test_present_needs_one_edit_per_inserted_or_deleted_letter(mode, positions, padded):
    """A present test for a fixed 26-character text, on a page with j = 1 to 4 letters inserted into it or
    deleted from it, fails with every budget below j and passes with budget j, one more when the deletion
    takes a whole word, which pays its space too (SP). [M23a]
    Why it matters for a score: max_diffs says how many edits a page may make; a page that makes more must
    fail."""
    # Given the text with j letters inserted or deleted; When the present test runs with budgets 0..6
    # Then it fails below j and passes from j on
    forgives("present", mode, positions, padded)


@more_evidence()
def test_present_charges_the_edits_it_once_forgave():
    """Present charges the edit distance on the pages M23a's test does not draw: 3 inserted letters need
    budget 3; 3 letters deleted at the end need 3; 3 letters substituted in a text that ends or starts the
    page text need 3, as with a word on each side; a letter moved 3 places needs 2; two adjacent letters
    swapped need 1. [M23a]
    Why it matters for a score: a text at the edge of the page, or a moved letter, gets no larger budget."""

    def verdicts(gold, page):
        return [passes(text_claims.Present(text_claims.Text(gold, k)), f"<p>{page}</p>") for k in range(5)]

    # Given a gold, and a page that edits it; When the budget runs from 0 to 4
    # Then letters inserted, or deleted at its end, need one edit each
    assert needs_exactly(verdicts(ANCHOR, "lorem izpsum dolqor sit amjet"), 3)
    assert needs_exactly(verdicts(ANCHOR, "lorem ipsum dolor sit a"), 3)
    # And 3 substituted letters need 3, wherever the text sits in the page text
    for page in ("abc xxxem ipsum", "lorem ipxxx abc", "abc xxxem ipsum dolor"):
        assert needs_exactly(verdicts("lorem ipsum", page), 3), page
    # And a letter moved 3 places needs its edit distance, 2
    assert needs_exactly(verdicts("abcdefgh", "zz acdebfgh zz"), 2)
    # And two adjacent letters swapped need 1
    assert needs_exactly(verdicts("abcdefgh", "zz abdcefgh zz"), 1)


@relation(HOLDS, domain=EDITS_DOMAIN)
@example(mode="insert", positions={7, 15, 24})
@given(st.sampled_from(["insert", "delete"]), st.sets(st.sampled_from(INNER), min_size=1, max_size=4))
def test_table_cell_needs_one_edit_per_inserted_or_deleted_letter(mode, positions):
    """A table_cell test for a fixed 26-character cell, on a table whose cell has j = 1 to 4 letters inserted
    or deleted, fails with every budget below j and passes with budget j. [M23b]
    Why it matters for a score: as for M23a, for table cells."""
    # Given the cell with j letters inserted or deleted; When the table_cell test runs with budgets 0..6
    # Then it fails below j and passes from j on
    forgives("table_cell", mode, positions, False)


# ------------------------------------------------------------------------------------------- order

# Short items too: on a page 'x ab', 'x' is two characters before 'ab', which a check with slack would accept.
BEFORE_WORDS, AFTER_WORDS = ["lorem", "ipsum", "dolor", "ab"], ["quis", "vel", "amet", "x"]


@relation(HOLDS)
@example(before="ab", after="x", in_one_paragraph=True)
@given(phrase(BEFORE_WORDS), phrase(AFTER_WORDS), st.booleans())
def test_swapping_two_items_fails_order_but_not_present(before, after, in_one_paragraph):
    """Swapping two texts with no word in common on a page fails the order test of the two and passes the
    present test of each. [M4]
    Why it matters for a score: order grades reading order, and present does not."""
    # Given two texts with no word in common, on one line or in two paragraphs
    page = (lambda a, b: f"<p>{a} {b}</p>") if in_one_paragraph else (lambda a, b: f"<p>{a}</p><p>{b}</p>")
    # When the page holds them in that order, then swapped; Then order(before, after) passes, then fails
    assert passes(text_claims.Order(before, after, 0), page(before, after))
    assert not passes(text_claims.Order(before, after, 0), page(after, before))
    # And each text passes present in either order
    for html in (page(before, after), page(after, before)):
        assert passes(text_claims.Present(text_claims.Text(before, 0)), html)
        assert passes(text_claims.Present(text_claims.Text(after, 0)), html)


@every_real_test("order")
def test_every_real_order_test_fails_on_its_items_swapped():
    """Every real order test fails on a page holding its `after` text before its `before` text. [M4]
    Why it matters for a score: as for M4, over the whole dataset."""
    # Given every real order test; When the page holds `after` then `before`; Then the test fails
    bad = [
        t.id
        for t in pool_shard(ORDER)
        if passes(t.params, f"<p>{escaped(t.params.after)}</p><p>{escaped(t.params.before)}</p>")
    ]
    assert not bad, f"{len(bad)}/{len(ORDER)} real order tests pass swapped, e.g. {bad[:5]}"


@every_real_test("order")
def test_every_real_order_item_is_present_in_either_order():
    """Both items of every real order test pass a present test on their page, in either order. [M4]
    Why it matters for a score: as for M4, over the whole dataset."""
    # Given every real order test; When the page holds its items in either order; Then each passes present
    bad = []
    for t in pool_shard(ORDER):
        p = t.params
        for page in (
            f"<p>{escaped(p.before)}</p><p>{escaped(p.after)}</p>",
            f"<p>{escaped(p.after)}</p><p>{escaped(p.before)}</p>",
        ):
            bad += [
                (t.id, x[:40])
                for x in (p.before, p.after)
                if not passes(text_claims.Present(text_claims.Text(x, p.max_diffs)), page)
            ]
    assert not bad, f"{len(bad)} item/page pairs fail present, e.g. {bad[:5]}"


AB = st.lists(st.text("ab", min_size=1, max_size=3), min_size=1, max_size=2).map(" ".join)


def order_verdicts(before: str, after: str, page: str) -> list[bool]:
    """The verdicts of order(before, after) on a paragraph `page`, at each budget below both items'
    lengths."""
    return [
        passes(text_claims.Order(before, after, k), f"<p>{page}</p>")
        for k in range(min(len(fold(before)), len(fold(after))))
    ]


FILLER = st.lists(st.text("ab", min_size=1, max_size=3), max_size=2).map(" ".join)


@relation(HOLDS)
@example(before="a a", after="a a", gaps=("", "", ""))
@given(AB, AB, st.tuples(FILLER, FILLER, FILLER))
def test_an_order_test_that_passes_on_exact_copies_passes_with_any_budget(before, after, gaps):
    """An order test passes, with every budget below its items' lengths, on a page that writes both items
    exactly and in order, with other words around them: short strings of `a`, `b` and spaces, which overlap.
    [M25a]
    Why it matters for a score: an edit to spend may only forgive more; it must not hide an exact copy that
    passes."""
    # Given a page of words that holds `before`, then `after`, written exactly
    x, y, z = gaps
    page = " ".join(filter(None, [x, before, y, after, z]))
    # When the test runs with each budget; Then every verdict passes
    assert all(got := order_verdicts(before, after, page)), (page, got)


@relation(HOLDS)
@example(before="aa", after="a ba", page="b b a ab ab")
@given(AB, AB, st.lists(st.text("ab", min_size=1, max_size=3), min_size=1, max_size=5).map(" ".join))
def test_an_order_test_that_passes_with_k_edits_passes_with_more(before, after, page):
    """An order test of short strings of `a`, `b` and spaces that passes with k edits allowed also passes with
    k + 1, on any page of such strings. [M25b]
    Why it matters for a score: as for M3, on items that overlap on the page."""
    # Given two items and a page; When the budget grows; Then once the test passes it keeps passing
    got = order_verdicts(before, after, page)
    assert got == sorted(got), got


# ------------------------------------------------------------------------------------------ repeat


def page_with_lines(text: str, n: int, rnd: random.Random) -> str:
    """A page of n paragraphs holding `text` and three of filler words, shuffled."""
    items = [escaped(text)] * n + [rnd.choice(["foo", "bar", "baz"]) for _ in range(3)]
    rnd.shuffle(items)
    return "".join(f"<p>{x}</p>" for x in items)


@relation(HOLDS)
@given(
    phrase(["lorem", "ipsum", "dolor", "amet", "sed", "ut", "A7", "x9"]),
    st.integers(1, 4),
    st.randoms(use_true_random=False),
)
def test_repeat_needs_exactly_its_count(text, n, rnd):
    """A repeat test of n passes on a page with its text on n lines, and fails with n + 1 or n - 1. [M5]
    Why it matters for a score: repeat is the one test that catches a duplicated or a dropped line."""
    # Given a repeat test of n; When the page holds its text on n lines, among filler lines; Then it passes
    r = repeat.Repeat(text_claims.Text(text, 0), n)
    assert passes(r, page_with_lines(text, n, rnd))
    # When on n + 1 or n - 1 lines; Then it fails
    assert not passes(r, page_with_lines(text, n + 1, rnd))
    assert not passes(r, page_with_lines(text, n - 1, rnd))


@relation(HOLDS, domain="9 texts x 5 neighbors, 2 sides, 1 to 3 copies")
@given(
    st.sampled_from(["一年里的第", "资料来源", "ประเทศ", "ការ", "ありがとう", "안녕", "ab", "1", "第12"]),
    st.sampled_from(["一", "か", "한", "ก", "ក"]),
    st.sampled_from(["x", "Я", "7", "é", "Ω"]),
    st.booleans(),
    st.integers(1, 3),
)
def test_repeat_counts_a_copy_beside_a_script_written_without_spaces(text, unspaced, spaced, before, n):
    """A repeat test counts each copy of its text that has a letter of a script written without spaces (Han,
    kana, Hangul, Thai, Khmer) glued to either end, and counts exactly the copies `present` finds that have a
    letter or digit of a spaced script (Latin, Cyrillic, Greek) glued there. [M194]
    Why it matters for a score: a line that starts with the same words in Chinese or Thai has no space to end
    its word, so requiring one scored every system 0 on such a test; repeat counts the places `present` finds
    (chain windows), so a text whose glued end is itself of an unspaced script (`一年里的第x`) is found and
    counted there."""
    # Given n lines each holding the text with a neighbor glued before or after it
    glue = lambda c: f"{c}{text}" if before else f"{text}{c}"
    r = repeat.Repeat(text_claims.Text(text, 0), n)

    def counted(neighbor: str) -> bool:
        """Whether a test of n passes on n lines with the neighbor glued; and whether `present` finds the text
        on such a line: repeat counts exactly the places `present` finds, so the two agree."""
        line = glue(neighbor)
        found = text_claims.found(text_claims.Text(text, 0), views.html(f"<p>{line}</p>"))[0]
        assert passes(r, "".join(f"<p>{line}</p>" for _ in range(n))) == found
        return found

    # When the neighbor is of an unspaced script; Then every copy counts (`present` does not find a Thai or
    # Khmer text after a Han, kana or Hangul letter glued before it, so there none counts)
    unspaced_counts = counted(unspaced)
    assert unspaced_counts or (before and text[0] in "ประเทศការ")
    # When it is of a spaced script; Then it counts where `present` finds the text on that line, and
    # nowhere else
    counted(spaced)


@more_evidence(pool="repeat")
@given(st.sampled_from(REPEAT), st.randoms(use_true_random=False))
def test_repeat_needs_exactly_its_count_on_loaded_tests(t, rnd):
    """The same holds for each loaded repeat test and its own text and count. [M5]
    Why it matters for a score: as for M5, on the texts the tests really hold."""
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
        "present": (text_claims.Present(text_claims.Text(word, 0)), f"<p>{broken}</p>"),
        "order": (text_claims.Order(word, "tail", 0), f"<p>{broken}</p><p>tail</p>"),
        "repeat": (repeat.Repeat(text_claims.Text(word, 0), 1), f"<p>{broken}</p>"),
        "table_cell": (table_cells.TableCell(word, {}, 0), f"<table><tr><td>{broken}</td></tr></table>"),
    }[kind]


@relation(HOLDS)
@example(left="aa", right="bb", glue="<br>")
@example(left="aa", right="bb", glue=" ")
@given(LOWER, LOWER, GLUE)
def test_present_finds_a_hyphenated_word_broken_at_its_hyphen(left, right, glue):
    """A present test for a hyphenated word of two lowercase ASCII parts of 2-6 letters passes on a page that
    breaks it after its hyphen (with `<br>`, a space or a newline). [M11a]
    Why it matters for a score: a line break inside 'self-aware' is layout, not a misread word."""
    # Given a test for 'left-right'; When the page holds it whole, then broken after the hyphen
    # Then both pass
    for g in ("", glue):
        params, page = broken_word_check("present", left, right, g)
        assert passes(params, page), page


@relation(HOLDS)
@pytest.mark.parametrize("kind", ["order", "repeat", "table_cell"])
@example(left="aa", right="bb", glue="<br>")
@example(left="aa", right="bb", glue=" ")
@given(LOWER, LOWER, GLUE)
def test_other_text_tests_find_a_hyphenated_word_broken_at_its_hyphen(kind, left, right, glue):
    """Order, repeat and table_cell tests for a hyphenated word pass when it breaks after the hyphen, and a
    test whose gold holds the word broken after its hyphen passes on the word whole. [M11b]
    Why it matters for a score: as for M11a, for the test types other than present; a gold that holds the
    break is an artifact of its source, not what a page must write."""
    # Given a test for 'left-right'; When the page holds it whole, then broken after the hyphen
    # Then both pass; and a test for 'left- right' passes on 'left-right'
    # Expected-flip: A2, reader.md:166 (no WRAP_CLOSED dictionary; dropped WRAP_CLOSED exclusion)
    for g, in_gold in (("", False), (glue, False), (glue, True)):
        params, page = broken_word_check(kind, left, right, g, in_gold)
        assert passes(params, page), (params, page)


# -------------------------------------------------------------------- a digit glued to an answer


def digit_glued(text: str, d: str) -> list[str]:
    """`text` with the digit d glued before it if it starts with a digit, and after it if it ends with one."""
    s = text.strip()
    return [*([d + s] if s[0].isdigit() else []), *([s + d] if s[-1].isdigit() else [])]


def glued_pages(p, d: str) -> list[str]:
    """Pages holding the answer of a text, order or repeat test with the digit d glued to a digit end."""
    if isinstance(p, text_claims.Present):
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
            if isinstance(p, text_claims.Present)
            else [p.before, p.after]
            if isinstance(p, text_claims.Order)
            else [p.content.text]
        )
        return any((x := s.strip()) and x.isascii() and (x[0].isdigit() or x[-1].isdigit()) for s in strings)

    # an absent test is left out: a glued digit makes the reading not found, so an absent test passes it
    return [t for t in tests if edged(t.params) and not getattr(t.params, "absent", False)]


DIGIT_EDGED = {"present": digit_edged(TEXT), "order": digit_edged(ORDER), "repeat": digit_edged(REPEAT)}


@relation(HOLDS)
@given(st.integers(1, 99999), st.integers(0, 2), st.booleans(), st.sampled_from("0123456789"))
def test_a_digit_glued_to_a_text_that_ends_in_a_digit_fails_present(n, k, front, d):
    """A text test whose ASCII text starts or ends with a number fails with an ASCII digit glued to that
    number, with 0 to 2 edits allowed (real tests: their own max_diffs). [M13a]
    Why it matters for a score: '2019' must not pass on '20190', even with edits allowed."""
    # Given a text test for '{n} alpha' or 'alpha {n}' with 0 to 2 edits allowed: it passes on its text
    text = f"{n} alpha" if front else f"alpha {n}"
    p = text_claims.Present(text_claims.Text(text, k))
    assert passes(p, f"<p>{text}</p>")
    # When a digit is glued to the number, in the same word; Then it fails
    assert not passes(p, f"<p>{d + text if front else text + d}</p>")


@relation(HOLDS)
@given(st.integers(1, 99999), st.integers(1, 3), st.booleans(), st.sampled_from("0123456789"))
def test_a_digit_glued_to_a_line_that_ends_in_a_digit_fails_repeat(n, count, front, d):
    """A repeat test whose ASCII line starts or ends with a number fails with an ASCII digit glued to that
    number. [M13b]
    Why it matters for a score: as for M13a, for repeat."""
    # Given a repeat test of '{n} alpha' or 'alpha {n}': it passes on its lines
    text = f"{n} alpha" if front else f"alpha {n}"
    glued = d + text if front else text + d
    r = repeat.Repeat(text_claims.Text(text, 0), count)
    assert passes(r, "".join(f"<p>{text}</p>" for _ in range(count)))
    # When a digit is glued to each line's number; Then it fails
    assert not passes(r, "".join(f"<p>{glued}</p>" for _ in range(count)))


@more_evidence(
    pool="digit-edged text, repeat", case_of={"M13a": {"kind": "present"}, "M13b": {"kind": "repeat"}}
)
@pytest.mark.parametrize("kind", ["present", "repeat"])
@given(d=st.sampled_from("0123456789"), data=st.data())
def test_a_digit_glued_to_a_loaded_digit_edged_test_fails_it(kind, d, data):
    """The same holds for each loaded text and repeat test whose ASCII string starts or ends with a digit, at
    its own max_diffs. [M13a, M13b]
    Why it matters for a score: as for M13a, on the texts the tests really hold."""
    if not DIGIT_EDGED[kind]:
        pytest.skip(f"no digit-edged {kind} test is loaded")
    # Given a loaded test whose text has a digit at an end; When a digit is glued there; Then it fails
    t = data.draw(st.sampled_from(DIGIT_EDGED[kind]))
    assert not any(passes(t.params, page) for page in glued_pages(t.params, d))


@relation(
    HOLDS,
    domain="drawn from 320 combinations (n 1-8, digit 0-9, front or back, which item), so CI "
    "may not run every one",
)
@example(n=1, d="1", front=True, glue_before=True)
@given(st.integers(1, 8), st.sampled_from("0123456789"), st.booleans(), st.booleans())
def test_a_digit_glued_to_an_order_item_that_ends_in_a_digit_fails_order(n, d, front, glue_before):
    """An order test whose ASCII items start or end with a number passes on its items, and fails with an
    ASCII digit glued to either number. [M13c]
    Why it matters for a score: item '1.' must not be found in '11.'; the same for items that end in a
    digit."""
    # Given an order test of two numbered items
    before, after = (f"{n}. alpha", f"{n + 1}. beta") if front else (f"alpha {n}", f"beta {n + 1}")
    assert passes(text_claims.Order(before, after, 0), f"<p>{before}</p><p>{after}</p>")
    # When a digit is glued to the number of one item, in the same word; Then it fails
    glued = (lambda x: d + x) if front else (lambda x: x + d)
    page = f"<p>{glued(before)}</p><p>{after}</p>" if glue_before else f"<p>{before}</p><p>{glued(after)}</p>"
    assert not passes(text_claims.Order(before, after, 0), page)


@every_real_test({"M13a": "digit-edged text", "M13b": "digit-edged repeat", "M13c": "digit-edged order"})
@pytest.mark.parametrize("kind", ["present", "repeat", "order"])
def test_every_real_digit_edged_test_fails_with_a_digit_glued(kind):
    """Every real text, repeat or order test whose ASCII string starts or ends with a digit fails, at its own
    max_diffs, with any ASCII digit glued to that end. [M13a, M13b, M13c]
    Why it matters for a score: as for M13a to M13c, over the whole dataset."""
    # Given every real test with a digit at an end; When each digit 0-9 is glued there; Then it fails
    whole = DIGIT_EDGED[kind]
    tests = pool_shard(whole)
    assert whole, f"no digit-edged {kind} tests in the dataset"
    bad = [
        (t.id, page[:60])
        for t in tests
        for d in "0123456789"
        for page in glued_pages(t.params, d)
        if passes(t.params, page)
    ]
    assert not bad, f"{kind}: {len(bad)} glued digits still pass over {len(whole)} tests, e.g. {bad[:6]}"


@relation(HOLDS)
@example(left="self", right="aware", n=40, d="0", front=False)
@given(LOWER, LOWER, st.integers(1, 999), st.sampled_from("0123456789"), st.booleans())
def test_a_digit_glued_to_a_number_fails_present_when_a_word_breaks_at_its_hyphen(left, right, n, d, front):
    """A text test with no edits allowed for a hyphenated word and a number (`self-aware 40`, `40 self-aware`)
    passes on a page that breaks the word after its hyphen, and fails there with an ASCII digit glued to the
    number. [M13d]
    Why it matters for a score: the hyphen fallback must judge the number's edge as the main match does; '40'
    must not pass on '400'."""
    # Given a text test for a hyphenated word and a number, and the page with the word broken at its hyphen
    word, broken = f"{left}-{right}", f"{left}- {right}"
    text, page, glued = (
        (f"{n} {word}", f"{n} {broken}", f"{d}{n} {broken}")
        if front
        else (f"{word} {n}", f"{broken} {n}", f"{broken} {n}{d}")
    )
    p = text_claims.Present(text_claims.Text(text, 0))
    # When the number is as written; Then it passes. When a digit is glued to it; Then it fails
    assert passes(p, f"<p>{page}</p>")
    assert not passes(p, f"<p>{glued}</p>")


@relation(HOLDS)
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
    or after it. [M13e]
    Why it matters for a score: one acceptable copy anywhere on the page is enough; a rejected copy elsewhere
    must not cancel it."""
    # Given a text test with an edit to spend, and a paragraph one letter off that passes it
    text = f"{word}: {n}"
    near = f"q{word[1:]}: {n}"
    p = text_claims.Present(text_claims.Text(text, k))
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
    in_quantity = {i for t in chain.tokens_of_gold(s) if t.cls == chain.QTY for i in range(t.start, t.end)}
    at = [
        i
        for i, c in enumerate(s)
        if c.isalpha()
        and len(fold(c)) == 1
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
            # a Latin letter inside a Greek word reads that word's look-alikes as Latin (M268): one of its own
            q = "ξ" if s[i] in "ψΨ" else "ψ"
        else:
            q = "z" if s[i] in "qQ" else "q"
        out[i] = q.upper() if s[i].isupper() else q
    return "".join(out)


def _runs_beside_a_number(text: str) -> list[str]:
    """The 1-3 letter runs of `text` that stand beside a number, glued or across one blank (decision (a))."""
    import re

    toks = re.findall(r"\d+|[^\W\d_]+|\s|.", text)
    found = []
    for i, t in enumerate(toks):
        if t.isalpha() and len(t) <= 3:
            left = next((x for x in reversed(toks[max(0, i - 2) : i]) if not x.isspace()), "")
            right = next((x for x in toks[i + 1 : i + 3] if not x.isspace()), "")
            if left.isdigit() or right[:1].isdigit():
                found.append(t)
    return found


@relation(HOLDS)
@given(st.lists(PART, min_size=2, max_size=5), st.sampled_from([" ", ": "]), st.integers(1, 3), st.data())
def test_letter_edits_within_the_budget_keep_a_text_with_numbers_passing(parts, sep, k, data):
    """A text test with 1 to 3 edits allowed whose text holds a number passes on its text with up to that many
    letters substituted, inserted or deleted, wherever its numbers stand (real tests: up to their own budget
    of letters substituted). [M88]
    Why it matters for a score: keeping numbers exact must not cost the letter typos the budget forgives."""
    text = sep.join(parts)
    assume(any(c.isdigit() for c in text) and any(c.isalpha() for c in text))
    p = text_claims.Present(text_claims.Text(text, k))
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
    # Expected-flip: decision (a): a 1-3 letter run beside a number is part of its quantity and any
    # letter change
    # in it fails at every budget, so an edit that changes or makes such a run is no letter typo of the budget
    assume(_runs_beside_a_number(text) == _runs_beside_a_number("".join(out)))
    assert passes(p, f"<p>{''.join(out)}</p>"), "".join(out)


@relation(HOLDS)
@example(parts=["Total", "41"], sep=": ", k=1, at=0)
@example(parts=["Item", "1", "2"], sep=" ", k=3, at=0)
@given(
    st.lists(PART, min_size=2, max_size=5), st.sampled_from([" ", ": "]), st.integers(0, 3), st.integers(0)
)
def test_changing_a_number_fails_a_text_test_at_any_budget(parts, sep, k, at):
    """A text test with 0 to 3 edits allowed whose text holds a number fails on its text with one number
    changed: a digit changed, added or dropped, the number split by a space or a point, or joined to the next
    number (`Total: 41` fails on `Total: 40`, `Total: 410`, `Total: 4 1` and `Total 4.1`), at every budget.
    [M89]
    Why it matters for a score: an edit budget is for letters, and spacing is free only between words; a page
    that prints another number has the number wrong."""
    text = sep.join(parts)
    changes = number_changes(text)
    assume(changes)
    # (a gold of single characters apart is a comb, read joined as well: `0 0` is `00`, found in `00 0`)
    assume(not combs.has_comb(text))
    p = text_claims.Present(text_claims.Text(text, k))
    # Given the text: it passes; When one of its numbers is changed; Then it fails
    assert passes(p, f"<p>{text}</p>")
    changed = changes[at % len(changes)]
    assert not passes(p, f"<p>{changed}</p>"), changed


@more_evidence()
def test_a_glued_copy_and_a_changed_number_do_not_add_up_to_a_pass():
    """A text test with an edit to spend fails on a page that holds its text only cut out of a longer number
    (`price 1,000`) and elsewhere with its number changed (`price 2`); each alone fails, and together they
    still fail. A copy one letter off beside the glued one passes. [M89]
    Why it matters for a score: the edit budget and the number must be met by one stretch of the page, not
    one each."""
    for gold, glued, changed, near in [
        ("price 1", "price 1,000", "price 2", "prise 1"),
        ("total 4", "total 4.5", "total 7", "totl 4"),
    ]:
        p = text_claims.Present(text_claims.Text(gold, 1))
        # Given a glued copy and a changed number: each fails, and together they fail
        for page in (glued, changed, f"{glued} and {changed}", f"{changed} and {glued}"):
            assert not passes(p, f"<p>{page}</p>"), page
        # When a copy one letter off stands beside the glued one; Then it passes
        assert passes(p, f"<p>{glued} and {near}</p>")


# The loaded text tests whose folded text holds a digit, and those of them with an edit to spend.
# (an absent test is left out: a changed number makes its reading not found, so it passes)
NUMBERED = [t for t in TEXT if any(c.isdigit() for c in fold(t.params.content.text)) and not t.params.absent]
FUZZY_NUMBERED = [t for t in NUMBERED if t.params.content.max_diffs > 0]


@every_real_test({"M88": "fuzzy numbered text", "M89": "numbered text"})
def test_every_real_text_test_with_a_number_keeps_it_exact():
    """Every real text test with edits to spend whose text holds a number passes with up to its budget of
    letters substituted, and every real text test whose text holds a number fails with any one of its ASCII
    numbers changed. [M88, M89]
    Why it matters for a score: as for M88 and M89, over the whole dataset."""
    # Given every real text test with a number
    assert FUZZY_NUMBERED, "no text test with a budget and a number in the dataset"
    # When up to its budget of letters is substituted; Then it passes
    lettered = [
        (t, x)
        for t in pool_shard(FUZZY_NUMBERED)
        if (x := letters_changed(t.params.content.text, t.params.content.max_diffs)) is not None
    ]
    lost = [(t.id, x[:60]) for t, x in lettered if not passes(t.params, f"<p>{escaped(x)}</p>")]
    assert not lost, f"{len(lost)} letter edits within budget fail, e.g. {lost[:6]}"
    # When one of its numbers is changed; Then it fails
    kept = [
        (t.id, x[:60])
        for t in pool_shard(NUMBERED)
        for x in number_changes(t.params.content.text, t.params.content.max_diffs)
        if passes(t.params, f"<p>{escaped(x)}</p>")
    ]
    assert not kept, f"{len(kept)} changed numbers still pass, e.g. {kept[:6]}"


# ----------------------------------------------------------------------------------- vulgar fractions

VULGAR = re.compile("[\u00bc-\u00be\u2150-\u215e\u2189]")


# A vulgar fraction glued to a letter, or to a letter or digit after it, is no longer free to write
# in ASCII: a letter next to
# a digit is an identifier that is never cut (glue_edges; docs/scoring/chain.md:29), so `Total½` and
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


@relation(HOLDS)
# hypothesis derives the (derandomized) examples from the test's source, so wrapping its lines changed them;
@example(gold=["1½", "Total"], other=["11", "/2", "Total"], sep=" ", k=0)
@given(
    st.lists(FRACTION_PART, min_size=1, max_size=4),
    st.lists(FRACTION_PART, min_size=1, max_size=4),
    st.sampled_from([" ", ""]),
    st.integers(0, 2),
)
def test_a_vulgar_fraction_written_in_ascii_keeps_every_verdict(gold, other, sep, k):
    """A text test gives the same verdict when a vulgar fraction in its text or in the page is written in
    spaced ASCII (`1½` as `1 1/2`, `½` as `1/2`), on its own text and on another text. [M90]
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
        p = text_claims.Present(text_claims.Text(text, k))
        verdict = passes(p, f"<p>{page}</p>")
        # When the page's, or the test's, fractions are written in spaced ASCII; Then the verdict is the
        # same
        assert passes(p, f"<p>{ascii_fractions(page)}</p>") is verdict, page
        assert (
            passes(
                text_claims.Present(text_claims.Text(ascii_fractions(text), k)),
                f"<p>{page}</p>",
            )
            is verdict
        )


@every_real_test("fraction text")
def test_every_real_test_with_a_vulgar_fraction_passes_it_written_in_ascii():
    """Every real text, order, repeat and table_cell test whose strings hold a vulgar fraction passes on its
    answer with each fraction written in spaced ASCII. [M90]
    Why it matters for a score: as for M90, on the fractions the tests really hold."""
    # Given every real test with a vulgar fraction; When its answer writes them in ASCII; Then it passes
    tests = [
        t
        for t in pool_shard(TEXT + ORDER + REPEAT + CELL)
        if any(VULGAR.search(x) for x in text_strings(t.params))
    ]
    assert tests or sharded(), "no test with a vulgar fraction in the dataset"
    # a fraction glued to a letter or a digit after it (`Abends ½8`) is no longer free to write in
    # ASCII: `1/28` is one number (the
    # property test above assumes the same away)
    # and a fraction after `<digit>-` (`1974-¾`) is left out too: `1974-3/4` is one hyphenated
    # number token, not `1974-` and a fraction,
    # whatever space is put after the hyphen (a space before it, `1974 -3/4`, would make the 3/4 signed)
    bad = [
        t.id
        for t in tests
        if not GLUED_GLYPH.search(answer_page(t.params))
        and not re.search("\\d-" + VULGAR.pattern, answer_page(t.params))
        and not passes(t.params, ascii_fractions(answer_page(t.params)))
    ]
    assert not bad, bad


# ------------------------------------------------------------------------------------- checkboxes

# Checkbox rules: the complete lists. A tick and a cross each equal every checked form but not
# each other (M91, M258).
TICK_GLYPHS = ["✓", "✔", "✅"]
CROSS_GLYPHS = ["✗", "✘", "✕", "✖", "☓", "❌"]
CHECKED_GLYPHS = [
    "☒",
    "☑",
    "■",
    "◼",
    "▣",
    "⬛",
    "🗹",
    "●",
    "◉",
    "√",
    "[x]",
    "[X]",
    "[v]",
    "[V]",
    "[*]",
    "[ x ]",
    "[☑]",
    "[■]",
    "✔️",
    *TICK_GLYPHS,
    *CROSS_GLYPHS,
    "<input type=checkbox checked>",
    "<input type=radio checked>",
    "$\\boxtimes$",
    "<span role=checkbox aria-checked=true></span>",
]
UNCHECKED_GLYPHS = [
    "☐",
    "□",
    "◻",
    "❏",
    "▢",
    "⬜",
    "❑",
    "❒",
    "▫",
    "◽",
    "⬚",
    "🔲",
    "○",
    "◯",
    "[ ]",
    "[]",
    "[_]",
    "[□]",
    "<input type=checkbox>",
    "$\\square$",
    "<span role=checkbox aria-checked=false></span>",
]
# Note: a test's text is plain text, so only a page can write a box as an input, in maths or as an element.
TEXT_GLYPHS = [g for g in CHECKED_GLYPHS + UNCHECKED_GLYPHS if not g.startswith(("<", "$"))]


def _swap(a: str, b: str) -> bool:
    """A tick and a cross are the one pair of checked forms that differ (a yes-mark and a no-mark)."""
    return {a[:1] in TICK_GLYPHS, b[:1] in TICK_GLYPHS, a[:1] in CROSS_GLYPHS, b[:1] in CROSS_GLYPHS} >= {
        True
    } and (
        (a[:1] in TICK_GLYPHS and b[:1] in CROSS_GLYPHS) or (a[:1] in CROSS_GLYPHS and b[:1] in TICK_GLYPHS)
    )


PAIRS = [(g, w) for g in TEXT_GLYPHS for w in CHECKED_GLYPHS + UNCHECKED_GLYPHS]


@relation(HOLDS, domain=f"{len(PAIRS)} pairs: each text glyph as the gold, each spelling as the page")
@pytest.mark.parametrize("gold, page", PAIRS)
def test_a_checkbox_state_written_with_any_of_its_glyphs_keeps_every_verdict(gold, page):
    """An exact (`max_diffs` 0) present text test gives the same verdict when a checkbox in its text or in the
    page is written with another glyph of the same state (`☒`, `■`, `◼`, `⬛`, a `√` with no operand, `[x]`,
    `[v]`, `[☑]`, `\\boxtimes`, a checked input or an element with `aria-checked=true`; `☐`, `◻`, `○`, `[ ]`,
    `[]`, `\\square`, an input or `aria-checked=false`), except that a tick and a cross (`✓`, `✗`) are each a
    checked box and not each other, and a context that was wrong stays wrong. [M91]
    Why it matters for a score: a form's boxes are drawn with whichever glyph the font or the model chose; the
    state is the content, not the glyph."""
    # Given an exact text test for "Q <glyph> Yes" (after a label: a ■ or ● opening a line is a bullet), and a
    # page that writes the box with another glyph
    p = text_claims.Present(text_claims.Text(f"Q {gold} Yes", 0))
    # When the states agree; Then it passes, and when they differ it fails
    same = (gold in CHECKED_GLYPHS) == (page in CHECKED_GLYPHS) and not _swap(gold, page)
    assert passes(p, f"<p>Q {page} Yes</p>") is same, (gold, page)
    # And with the context wrong the verdict is a fail whatever the glyph
    assert not passes(p, f"<p>Q {page} No</p>"), (gold, page)


FLIPS = [(c, u) for c in CHECKED_GLYPHS for u in UNCHECKED_GLYPHS]


@relation(HOLDS, domain=f"{len(FLIPS)} pairs: each checked spelling against each unchecked one")
@pytest.mark.parametrize("checked, unchecked", FLIPS)
def test_flipping_a_checkbox_flips_the_verdict_of_a_test_that_reads_it(checked, unchecked):
    """An exact (`max_diffs` 0) present text test for a checked box fails on the page with that box
    unchecked, and the other way round, whatever the glyphs. [M92]
    Why it matters for a score: a model that reads a box wrong must not pass on the glyph it used."""
    # Given an exact test for each state and a page of each
    for gold, page in ((checked, unchecked), (unchecked, checked)):
        if gold.startswith(("<", "$")):
            gold = "☒" if gold in CHECKED_GLYPHS else "☐"  # a test's text is plain text
        # When the page has the other state; Then the test fails, and it passes on its own state
        p = text_claims.Present(text_claims.Text(f"Q {gold} Yes", 0))
        assert not passes(p, f"<p>Q {page} Yes</p>")
        assert passes(p, f"<p>Q {gold} Yes</p>")


@more_evidence()
def test_a_squared_times_sign_is_not_a_box():
    """A text test for `A⊠B` passes on `A⊠B` and fails on `A☒B`, and the other way round. [M91]
    Why it matters for a score: ⊠ is a maths operator as well as a box on some forms, and fold cannot tell the
    two apart, so it keeps ⊠ as written (a known limit: a form that draws its boxes with ⊠ is not folded)."""
    # Given exact text tests for a sign and for a box; When the page writes the other; Then they fail
    for text, page in (("A⊠B", "A⊠B"), ("A ⊠ B", "A ⊠ B")):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), f"<p>{page}</p>")
    for text, page in (("A⊠B", "A☒B"), ("A☒B", "A⊠B")):
        assert not passes(text_claims.Present(text_claims.Text(text, 0)), f"<p>{page}</p>"), (text, page)


@relation(HOLDS, domain="6 operands x 2 roots x 2 spacings")
@given(
    st.sampled_from(["2", "x", "(a+b)", "{x}", "-1", "2.5"]),
    st.sampled_from(["√", "√√"]),
    st.sampled_from(["", " "]),
)
@example(operand="2", root="√", space=" ")
def test_a_square_root_sign_with_an_operand_is_not_a_checked_box(operand, root, space):
    """A `√` with an operand after it (`√2`, `√x`, `√(a+b)`, `√{x}`, `√-1`, and a digit or bracket after a
    space) is a root: an exact present text test for it fails on a page that has a checked box in its place,
    and passes on its own text; the same sign alone before a word is a checked box. [M195]
    Why it matters for a score: a root is maths and a tick is a form's answer; reading every `√` as a tick
    would pass `☒2` for `√2`."""
    # Given a root; after a space only a digit or a bracket keeps it a root (a letter there is a label)
    assume(not space or operand[0] in "2({")
    text = f"{root}{space}{operand} Yes"
    # When a page writes a checked box in its place; Then the test fails, and it passes on the root itself
    p = text_claims.Present(text_claims.Text(text, 0))
    assert passes(p, f"<p>{text}</p>")
    assert not passes(p, f"<p>☒{space}{operand} Yes</p>"), text
    # And the sign alone before a word reads as the tick, for the checked glyphs
    assert passes(text_claims.Present(text_claims.Text("√ Yes", 0)), "<p>✓ Yes</p>")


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
        "present": (text_claims.Present(text_claims.Text(g, 0)), f"<p>No {page_text} fin</p>"),
        "order": (text_claims.Order("No", g, 0), f"<p>No</p><p>{page_text}</p>"),
        "repeat": (repeat.Repeat(text_claims.Text(g, 0), 2), f"<p>{page_text}</p><p>No {page_text}</p>"),
        "table_cell": (
            table_cells.TableCell(g, {}, 0),
            f"<table><tr><th>No</th></tr><tr><td>{page_text}</td></tr></table>",
        ),
    }[kind]


@relation(HOLDS, domain="3 to 14 letters or digits x 6 separators in the gold x 6 in the page x 4 test types")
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
    character changes. [M270]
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


@relation(
    HOLDS,
    domain="2 to 4 pieces of 1 to 4 digits x 3 printed separators x with and without spaces round "
    "them x one digit per box or joined x gold and page",
)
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
    space (`1, 2`, `3.31 .31`) keeps today's reading. [M271]
    Why it matters for a score: a date, a phone number or an amount printed in boxes with its separators is
    read by one model with spaces and by another without; the verdict must follow the characters."""
    # a comma or point with no space before it is a list or a decimal, never a box separator
    assume((gs == "both" or not gb) and (ps == "both" or not pb))
    # a spaced slash between two plain numbers is no fraction, so a slash field needs a second slash
    # or a comb on both sides
    assume(sep != "/" or len(parts) > 2 or (gb and pb))
    g, o = segmented(parts, sep, gs, gb), segmented(parts, sep, ps, pb)
    p = text_claims.Present(text_claims.Text(g, 0))
    assert passes(p, f"<p>No {o} fin</p>"), (g, o)
    flipped = [x[:-1] + ("7" if x[-1] != "7" else "8") for x in parts[:1]] + parts[1:]
    assert not passes(p, f"<p>No {segmented(flipped, sep, ps, pb)} fin</p>"), (g, o)


# a run glued to a sign (`-196`, `\u2212196`) or to a word that ends in a combining mark
# (`ឆ្នាំ១៩៦០`, `é1960`) is no comb (reader.md:210)
DIGIT_RUN = re.compile(r"(?<![\w.,/%+\-\u2212])\d{3,}(?![\w.,/%\-])")


NEIGHBOUR_BEFORE = re.compile(r"(?:(?<!\w)[A-Z]|\d(?: [/\-.,])?) $")
NEIGHBOUR_AFTER = re.compile(r"(?: [/\-.,])? (?:\d|[A-Z](?!\w))")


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
        out.append(
            DIGIT_RUN.sub(
                lambda m, piece=piece: (
                    m[0]
                    if NEIGHBOUR_BEFORE.search(piece[: m.start()])
                    or NEIGHBOUR_AFTER.match(piece, m.end())
                    or (m.start() and unicodedata.category(piece[m.start() - 1])[0] == "M")
                    else " ".join(m[0])
                ),
                piece,
            )
        )
    return "".join(out)


@every_real_test(
    "text tests",
    note="each test that passes on its answer page, with every digit run of that page written one digit "
    "per box",
)
def test_every_real_test_passing_on_its_answer_still_passes_with_its_digits_spaced():
    """Every real text, order, repeat or table_cell test that passes on the page that writes its answer still
    passes when that page writes each run of three or more digits one digit per box. [M270]
    Why it matters for a score: as for M270, over the whole dataset: a model that prints a number in comb
    boxes must not lose a test that its joined answer passes."""
    # Given each real test that passes on its answer page; When the digit runs of that page are spaced out
    bad = []
    for t in pool_shard([*TEXT, *ORDER, *REPEAT, *CELL]):
        page = answer_page(t.params)
        if (
            passes(t.params, page)
            and (spaced := spaced_digits(page)) != page
            and not passes(t.params, spaced)
        ):
            bad.append(t.id)
    # Then it still passes
    assert not bad, f"{len(bad)} real tests fail with their digits spaced, e.g. {bad[:6]}"
