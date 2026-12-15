"""Relations of `no_invented_text` tests (M350 to M359): text the page does not hold, written as a block of 40
letters or more, fails; supported text, in any order, layout, case and markup, with blocks left out (down to a
quarter of the page's letters) or written twice as separate blocks, or with a word of the page
added, passes; a
short invented run does not flip a pass; the `extra` strings are support; a figure's body, an image
description,
digits and punctuation are not read, and its caption is; and an output under a quarter of the page's letters
fails.

The fixture relations draw the page from one alphabet and the invented text from another, so no invented
letter is in the page's text and the verdict follows the rule and not a chance match."""

import hashlib
import random

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, NO_INVENTED, escaped, every_real_test, passes, relation
from omni_parse_bench.scorers.unit_tests import no_invented as ni

RUN = 40  # the documented run (docs/scoring/no_invented_text.md), not read from the scorer
SUPPORT = "abcdefghijklm"
OTHER = "nopqrstuvwxyz"
WORD = st.text(SUPPORT, min_size=4, max_size=9)


def invented_word(n: int):
    return st.text(OTHER, min_size=n, max_size=n)


@st.composite
def a_page(draw):
    """(words, blocks): 30 to 70 distinct words, cut into 3 to 6 blocks of three words or more."""
    words = draw(st.lists(WORD, min_size=30, max_size=70, unique=True))
    k = draw(st.integers(3, 6))
    cuts = sorted(
        draw(st.lists(st.integers(1, len(words) // 3 - 1), min_size=k - 1, max_size=k - 1, unique=True))
    )
    edges = [0, *(3 * c for c in cuts), len(words)]
    return words, [" ".join(words[a:b]) for a, b in zip(edges, edges[1:], strict=False)]


def gold_of(words: list[str], extra: tuple[str, ...] = ()) -> ni.NoInventedText:
    return ni.NoInventedText(" ".join(words), extra)


LAYOUTS = {
    "paragraphs": lambda bs: "".join(f"<p>{b}</p>" for b in bs),
    "heading and list": lambda bs: (
        f"<h2>{bs[0]}</h2><ul>" + "".join(f"<li>{b}</li>" for b in bs[1:]) + "</ul>"
    ),
    "table": lambda bs: "<table>" + "".join(f"<tr><td>{b}</td></tr>" for b in bs) + "</table>",
    "one row": lambda bs: "<table><tr>" + "".join(f"<td>{b}</td>" for b in bs) + "</tr></table>",
    "upper case, bold": lambda bs: "".join(f"<p><b>{b.upper()}</b></p>" for b in bs),
}
LAYOUT = st.sampled_from(list(LAYOUTS))


def letters_of(blocks: list[str]) -> int:
    return sum(len(ni.letters(b)) for b in blocks)


def pad(n: int, alphabet: str = OTHER) -> str:
    """`n` letters of `alphabet` in words of six."""
    s = "".join(alphabet[(i * 5 + i // 4) % len(alphabet)] for i in range(n))
    return " ".join(s[i : i + 6] for i in range(0, n, 6))


# ------------------------------------------------------------------------------------------ what fails


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x an invented block of 40 to 120 letters "
    "from another alphabet x 5 layouts x every place among the blocks",
    pool=None,
)
@given(a_page(), st.integers(40, 120), LAYOUT, st.integers(0, 6), st.data())
def test_an_invented_block_of_forty_letters_fails_an_output_that_passed(page, n, layout, at, data):
    """An output that writes the page's blocks passes, and fails once a block of 40 letters or more that the
    page's text lacks is written among them, at any place and in any layout. [M350]
    Why it matters for a score: this is the test's purpose: a model that makes text up fails it."""
    words, blocks = page
    new = data.draw(st.lists(invented_word(8), min_size=n // 8 + 1, max_size=n // 8 + 1))
    invented = " ".join(new)[:n]
    assume(len(ni.letters(invented)) >= RUN)
    test = gold_of(words)
    assert passes(test, LAYOUTS[layout](blocks))
    out = [*blocks]
    out.insert(min(at, len(out)), invented)
    assert not passes(test, LAYOUTS[layout](out)), (layout, invented)


# ------------------------------------------------------------------------------------------ what passes


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x every order of the blocks x 5 layouts "
    "(paragraphs, heading and list, table, one row, upper case in bold)",
    pool=None,
)
@given(a_page(), LAYOUT, st.randoms(use_true_random=False))
def test_the_order_layout_case_and_markup_of_supported_blocks_never_change_the_verdict(page, layout, rnd):
    """An output that writes the page's blocks passes in any order of the blocks, in any layout (paragraphs, a
    list, table cells), in upper case and with markup. [M351]
    Why it matters for a score: a text layer is in no reading order and tables are laid out in many ways; none
    of that is invention."""
    words, blocks = page
    test = gold_of(words)
    shuffled = list(blocks)
    rnd.shuffle(shuffled)
    assert passes(test, LAYOUTS[layout](blocks))
    assert passes(test, LAYOUTS[layout](shuffled))
    assert passes(test, LAYOUTS[layout](shuffled[::-1]))


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x every subset of the blocks that keeps "
    "a quarter of the page's letters x 5 layouts",
    pool=None,
)
@given(a_page(), LAYOUT, st.data())
def test_leaving_blocks_out_never_fails_an_output_that_keeps_a_quarter_of_the_page(page, layout, data):
    """An output that writes the page's blocks still passes with some of them left out, as long as it keeps a
    quarter of the page's letters. [M352]
    Why it matters for a score: text left out is the business of `present` and `order`; this test asks only
    whether what is written is the page's."""
    words, blocks = page
    keep = data.draw(st.lists(st.booleans(), min_size=len(blocks), max_size=len(blocks)))
    kept = [b for b, k in zip(blocks, keep, strict=True) if k]
    assume(letters_of(kept) >= 0.25 * letters_of(blocks))
    assert passes(gold_of(words), LAYOUTS[layout](kept))


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x 1 to 3 blocks written again, as separate "
    "blocks, at any place x 5 layouts",
    pool=None,
)
@given(a_page(), LAYOUT, st.lists(st.tuples(st.integers(0, 5), st.integers(0, 8)), min_size=1, max_size=3))
def test_writing_a_supported_block_again_as_its_own_block_never_fails_an_output(page, layout, copies):
    """An output that writes the page's blocks still passes when some of them are written again,
    each copy as a
    block of its own. A copy inside one block is not covered, as each place of the page's text covers one
    stretch of a block (docs/scoring/no_invented_text.md). [M353]
    Why it matters for a score: repeated text is `no_excess_repeats`'s business, not this test's."""
    words, blocks = page
    out = list(blocks)
    for src, at in copies:
        out.insert(min(at, len(out)), blocks[src % len(blocks)])
    assert passes(gold_of(words), LAYOUTS[layout](out))


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x a word of the page inserted into a block "
    "at any place x 5 layouts",
    pool=None,
)
@given(a_page(), LAYOUT, st.integers(0, 5), st.integers(0, 40), st.integers(0, 69))
def test_adding_a_word_of_the_page_inside_a_block_never_fails_an_output(page, layout, b, at, w):
    """An output that writes the page's blocks still passes when a word the page holds is written once more at
    any place inside a block. [M354]
    Why it matters for a score: a stutter or a repeated word is a copy of the page's own text,
    not invention."""
    words, blocks = page
    b %= len(blocks)
    parts = blocks[b].split()
    parts.insert(min(at, len(parts)), words[w % len(words)])
    out = [*blocks[:b], " ".join(parts), *blocks[b + 1 :]]
    assert passes(gold_of(words), LAYOUTS[layout](out)), out[b]


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x an invented block of 1 to 39 letters at "
    "any place among them x 5 layouts",
    pool=None,
)
@given(a_page(), st.integers(1, 39), LAYOUT, st.integers(0, 6))
def test_an_invented_block_under_forty_letters_does_not_turn_a_pass_into_a_fail(page, n, layout, at):
    """An output that passes still passes when one block of fewer than 40 letters that the page's
    text lacks is
    written among its supported blocks. [M355]
    Why it matters for a score: 40 letters is where the test starts to fail, so a short insertion is a blind
    spot the documentation names, not a failure."""
    words, blocks = page
    invented = pad(n)
    assert len(ni.letters(invented)) == n
    out = [*blocks]
    out.insert(min(at, len(out)), invented)
    assert passes(gold_of(words), LAYOUTS[layout](out)), invented


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x an invented run of 1 to 20 letters at any "
    "word of any block x 5 layouts",
    pool=None,
)
@given(a_page(), st.integers(1, 20), LAYOUT, st.integers(0, 5), st.integers(0, 40))
def test_a_short_invented_run_inside_a_block_does_not_turn_a_pass_into_a_fail(page, n, layout, b, at):
    """An output that passes still passes when a run of 20 letters or fewer that the page's text
    lacks is written
    inside one of its blocks. [M356]
    Why it matters for a score: the aligner leaves at most 9 letters uncovered on each side of an insertion
    (it covers stretches of 10 letters or more), so 20 letters stay under the 40 of a failure."""
    words, blocks = page
    b %= len(blocks)
    parts = blocks[b].split()
    parts.insert(min(at, len(parts)), pad(n))
    out = [*blocks[:b], " ".join(parts), *blocks[b + 1 :]]
    assert passes(gold_of(words), LAYOUTS[layout](out)), out[b]


# ------------------------------------------------------------------------------------------ extra,
# figures, empty


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x 1 to 3 extra strings of 45 to 90 letters "
    "from another alphabet x written as table cells in either order x strings with fewer than two "
    "letters, or already in the page's text",
    pool=None,
)
@given(a_page(), st.lists(st.integers(45, 90), min_size=1, max_size=3), st.booleans())
def test_the_extra_strings_are_support_and_nothing_else_is(page, sizes, flip):
    """A cell that only an `extra` string holds fails when the string is not given and passes when
    it is, in any
    order of the cells; an `extra` string of fewer than two letters, or one the page's text already holds,
    changes no verdict. [M357]
    Why it matters for a score: the publisher's cells and headings are printed on the page though
    its text layer
    lacks them, and only they may stand in for text the layer does not hold."""
    words, blocks = page
    cells = [pad(n, OTHER[i:] + OTHER[:i]) for i, n in enumerate(sizes)]
    assume(len({ni.letters(c) for c in cells}) == len(cells))
    page_html = LAYOUTS["paragraphs"](blocks)
    table = (
        "<table>" + "".join(f"<tr><td>{c}</td></tr>" for c in (cells[::-1] if flip else cells)) + "</table>"
    )
    assert not passes(gold_of(words), page_html + table)
    assert passes(gold_of(words, tuple(cells)), page_html + table)
    assert passes(gold_of(words, (*cells, "x", "1 2", blocks[0], " ".join(words))), page_html + table)
    assert passes(gold_of(words, ("x", blocks[0])), page_html)


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x an invented run of 40 to 120 letters as "
    "a figure's body, an image description, digits and punctuation, or a figure's caption",
    pool=None,
)
@given(a_page(), st.integers(40, 120), LAYOUT)
def test_a_figures_body_an_image_description_and_digits_are_not_read_and_its_caption_is(page, n, layout):
    """An output that passes still passes when a run of 40 letters or more is written as the body of
    a `<figure>`,
    as an image description or as digits and punctuation, and fails when the same run is the
    `<figcaption>`. [M358]
    Why it matters for a score: a figure's text and an image description may say anything about the figure,
    numbers are not letters, and a caption is page text."""
    words, blocks = page
    invented = pad(n)
    test = gold_of(words)
    base = LAYOUTS[layout](blocks)
    assert passes(test, base)
    assert passes(
        test,
        base + f"<figure><img src='a.png'><p>{invented}</p><figcaption>{blocks[0]}</figcaption></figure>",
    )
    assert passes(test, base + f"<img alt='{invented}'>")
    assert passes(test, base + "<p>" + " ".join(f"{i * 7919 % 10007}.{i}," for i in range(1, 60)) + "</p>")
    assert not passes(test, base + f"<figure><img src='a.png'><figcaption>{invented}</figcaption></figure>")


@relation(
    HOLDS,
    domain="pages of 30 to 70 distinct words in 3 to 6 blocks x the first blocks up to just under a quarter "
    "of the page's letters (or nothing), x empty and white-space outputs x 5 layouts",
    pool=None,
)
@given(a_page(), LAYOUT)
def test_an_output_under_a_quarter_of_the_pages_letters_fails_and_one_over_it_passes(page, layout):
    """An output with letters but fewer than a quarter of the letters of the page's text fails, whatever it
    writes; an output with no letter passes (nothing written is nothing invented: M522, `page_near_empty` and
    `present` are the tests of an empty page); the same blocks that make a quarter or more pass. [M359]
    Why it matters for a score: a few words of a page are no reading to check."""
    words, blocks = page
    test = gold_of(words)
    total, short, n = letters_of(blocks), [], 0
    for b in blocks:
        if n + len(ni.letters(b)) >= 0.25 * total:
            break
        short.append(b)
        n += len(ni.letters(b))
    assert not passes(test, LAYOUTS[layout](short)) if short else True
    for empty in (
        "",
        "  ",
        "<p> </p>",
        "<div></div>",
        "<img src='a.png' alt='a long description of a scan'>",
    ):
        assert passes(test, empty)
    assert passes(test, LAYOUTS[layout]([*short, blocks[len(short)]]))


# ------------------------------------------------------------------------------------------ over
# the real tests


def real(fn):
    """The tests of the dataset: each real `no_invented_text` test, or a clean skip when it has none."""

    def run():
        if not NO_INVENTED:
            pytest.skip("no no_invented_text test in this dataset")
        return fn(NO_INVENTED)

    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def lines(t) -> list[str]:
    """The blocks a page's text is written in: its lines with a letter."""
    return [x for x in t.params.content.split("\n") if len(ni.letters(x)) >= 2]


def cells(t) -> list[str]:
    return [x for x in t.params.extra if len(ni.letters(x)) >= 2]


def page(blocks: list[str], cs: list[str] = ()) -> str:
    """The lines as paragraphs, the extra strings as table cells."""
    return "".join(f"<p>{escaped(b)}</p>" for b in blocks) + (
        "<table>" + "".join(f"<tr><td>{escaped(c)}</td></tr>" for c in cs) + "</table>" if cs else ""
    )


def stranger(t, n: int) -> str:
    """`n` letters that the page's text, as far as one can tell, lacks: seeded by the test."""
    r = random.Random(hashlib.sha256(t.id.encode()).digest())
    s = "".join(r.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(n))
    return " ".join(s[i : i + 8] for i in range(0, n, 8))


def check(label: str, tests, ok) -> None:
    bad = [t.id for t in tests if not ok(t)]
    assert not bad, f"{label}: {len(bad)} of {len(tests)} real tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M350": "no_invented_text tests"},
    note="every real test fails a page that adds an invented block of 60 letters, wherever it is written, "
    "and passes the page's own lines first",
)
@real
def test_every_real_test_fails_an_invented_block(tests):
    """Every real no_invented_text test passes on its own lines (and extra strings as cells), and fails when a
    block of 60 letters that the page lacks is written first, last or between them. [M350]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, cs, new = lines(t), cells(t), stranger(t, 60)
        return (
            passes(t.params, page(bs, cs))
            and not passes(t.params, page([new, *bs], cs))
            and not passes(t.params, page([*bs, new], cs))
            and not passes(t.params, page([*bs[:1], new, *bs[1:]], cs))
        )

    check("an invented block", tests, ok)


@every_real_test(
    {"M351": "no_invented_text tests"},
    note="every real test passes its own lines in reverse order, upper case and in table cells",
)
@real
def test_every_real_test_ignores_order_case_and_layout(tests):
    """Every real no_invented_text test passes on its page's lines in reverse order, in upper case,
    and written
    as the cells of a table. [M351]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, cs = lines(t), cells(t)
        as_cells = "<table>" + "".join(f"<tr><td>{escaped(b)}</td></tr>" for b in bs) + "</table>"
        return (
            passes(t.params, page(bs[::-1], cs))
            and passes(t.params, page([b.upper() for b in bs], cs))
            and passes(t.params, as_cells + page([], cs))
        )

    check("order, case and layout", tests, ok)


@every_real_test(
    {"M352": "no_invented_text tests"},
    note="every real test passes with every second line left out, when a quarter of its letters remains",
)
@real
def test_every_real_test_passes_with_lines_left_out(tests):
    """Every real no_invented_text test passes on its page's lines with every second line left out, whenever a
    quarter of the page's letters remains. [M352]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs = lines(t)
        kept = bs[::2]
        if letters_of(kept) < 0.25 * len(ni.letters(t.params.content)):
            return True
        return passes(t.params, page(kept, cells(t)))

    check("lines left out", tests, ok)


@every_real_test(
    {"M353": "no_invented_text tests"},
    note="every real test passes with its lines written twice, each as a block of its own",
)
@real
def test_every_real_test_passes_with_every_line_written_twice(tests):
    """Every real no_invented_text test passes on its page's lines written twice over, each copy a
    block of its
    own. [M353]
    Why it matters for a score: as above, over the dataset's own pages."""
    check("lines twice", tests, lambda t: passes(t.params, page([*lines(t), *lines(t)], cells(t))))


@every_real_test(
    {"M354": "no_invented_text tests"},
    note="every real test passes with a word of its page written again inside every second line",
)
@real
def test_every_real_test_passes_with_a_word_of_the_page_added(tests):
    """Every real no_invented_text test passes on its page's lines with a word of the page written
    once more at
    the middle of every second line of 6 words or more (a stray word in each of several adjacent short lines
    adds up, as the unsupported letters of neighbouring blocks do). [M354]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        ws = t.params.content.split()
        if not ws:
            return True
        out = []
        for i, b in enumerate(lines(t)):
            parts = b.split()
            if len(parts) >= 6 and i % 2 == 0:
                parts.insert(len(parts) // 2, ws[(7 * i) % len(ws)])
            out.append(" ".join(parts))
        return passes(t.params, page(out, cells(t)))

    check("a word added", tests, ok)


@every_real_test(
    {"M355": "no_invented_text tests"},
    note="every real test passes with a block of 30 invented letters among its lines",
)
@real
def test_every_real_test_passes_with_a_short_invented_block(tests):
    """Every real no_invented_text test passes on its page's lines with a block of 30 letters that
    the page lacks
    written first, in the middle and last. [M355]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, new = lines(t), stranger(t, 30)
        return all(
            passes(t.params, page(b, cells(t)))
            for b in ([new, *bs], [*bs[: len(bs) // 2], new, *bs[len(bs) // 2 :]], [*bs, new])
        )

    check("a short invented block", tests, ok)


@every_real_test(
    {"M356": "no_invented_text tests"},
    note="every real test passes with 15 invented letters written inside every second line, up to ten",
)
@real
def test_every_real_test_passes_with_a_short_invented_run_inside_lines(tests):
    """Every real no_invented_text test passes on its page's lines with a run of 15 letters that the
    page lacks
    written in the middle of every second line of 6 words or more, up to ten lines (insertions in adjacent
    short lines add up). [M356]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        new, out, n = stranger(t, 15).replace(" ", ""), [], 0
        for i, b in enumerate(lines(t)):
            parts = b.split()
            if len(parts) >= 6 and n < 10 and i % 2 == 0:
                parts.insert(len(parts) // 2, new)
                n += 1
            out.append(" ".join(parts))
        return passes(t.params, page(out, cells(t)))

    check("a short run inside lines", tests, ok)


@every_real_test(
    {"M357": "no_invented_text tests"},
    note="every real test passes with its extra strings as table cells, and ignores the extra strings "
    "of a page that does not need them",
)
@real
def test_every_real_test_reads_its_extra_strings_as_support(tests):
    """Every real no_invented_text test passes on its page's lines with its extra strings written as
    table cells,
    and still passes when a copy of each extra string is written once more. [M357]
    Why it matters for a score: as above, over the dataset's own pages."""
    check("extra strings", tests, lambda t: passes(t.params, page(lines(t), cells(t) * 2)))


@every_real_test(
    {"M358": "no_invented_text tests"},
    note="every real test ignores a 60-letter figure body, image description and numbers, and fails "
    "a caption of it",
)
@real
def test_every_real_test_ignores_figure_bodies_and_reads_captions(tests):
    """Every real no_invented_text test passes on its page's lines with a run of 60 invented letters
    as a figure's
    body, as an image description and with a run of digits, and fails when the run is a figure's
    caption. [M358]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        base, new = page(lines(t), cells(t)), stranger(t, 60)
        return (
            passes(t.params, base + f"<figure><p>{new}</p><figcaption>Figure 1</figcaption></figure>")
            and passes(t.params, base + f"<img alt='{new}'>")
            and passes(t.params, base + "<p>" + " ".join(f"{i * 7919 % 10007}" for i in range(80)) + "</p>")
            and not passes(t.params, base + f"<figure><figcaption>{new}</figcaption></figure>")
        )

    check("figures", tests, ok)


@every_real_test(
    {"M359": "no_invented_text tests"},
    note="every real test passes an empty output (M522), fails the page's first lines up to under a "
    "quarter of its letters, and passes at a quarter",
)
@real
def test_every_real_test_fails_an_output_under_a_quarter_of_its_letters(tests):
    """Every real no_invented_text test passes an empty output (M522) and fails a page of its own first lines
    that holds fewer than a quarter of its letters. [M359]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        total, short, n = len(ni.letters(t.params.content)), [], 0
        for b in lines(t):
            if n + len(ni.letters(b)) >= 0.25 * total:
                break
            short.append(b)
            n += len(ni.letters(b))
        return passes(t.params, "") and (not short or not passes(t.params, page(short)))

    check("under a quarter", tests, ok)
