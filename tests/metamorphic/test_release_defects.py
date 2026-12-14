"""Relations of three edges found in the release triage (M458 to M539): a Unicode prime after a subscript
(law `tex-primes`), a `verbatim` anchor that writes a footnote-like mark itself, and a run of spaces in a gold
(a run of white space is one blank, as on a page)."""

from types import SimpleNamespace

from hypothesis import given, settings
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import lint, repeat, runners, table_cells, text_claims, verbatim
from omni_parse_bench.scorers.unit_tests import compare, degenerate
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.scorers.unit_tests import table_shape

# ------------------------------------------------------------------------------ M458: primes after
# a subscript

BASES = st.sampled_from(["L", "g", "a", "x", "f"])
SUBS = st.sampled_from(["i", "0", "j", "n"])
PRIMES = st.sampled_from([("'", "′"), ("''", "″"), ("'''", "‴")])


def equation(gold: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Latex(gold)), "<p>$$" + page + "$$</p>")


@relation(
    HOLDS,
    domain="5 base letters, 4 subscripts, 1 to 3 primes, each written as LaTeX primes or as the Unicode "
    "marks, set before or after the subscript, braced or not",
    pool=None,
)
@given(BASES, SUBS, PRIMES, st.booleans(), st.booleans())
def test_a_unicode_prime_is_the_latex_prime_after_a_subscript_too(base, sub, primes, prime_first, braced):
    """An equation test whose LaTeX writes primes (`L_i'`, `g_0''`) passes the page that writes them
    as the Unicode marks
    (`L_i′`, `g_0″`), and the page that writes the marks passes the test the other way round,
    whether the primes come before or
    after the subscript. [M458]
    Why it matters for a score: `′` is a prime, so a system that writes the mark is not penalized
    for an equation it has right."""
    tex, mark = primes
    s = "{" + sub + "}" if braced else sub

    def form(p):
        return f"{base}{p}_{s}" if prime_first else f"{base}_{s}{p}"

    assert equation(form(tex), form(tex))
    assert equation(form(tex), form(mark)), (form(tex), form(mark))
    assert equation(form(mark), form(tex)), (form(mark), form(tex))


@relation(
    HOLDS,
    domain="the bases, subscripts and primes of M458; a prime added or taken away, or a different subscript",
    pool=None,
)
@given(BASES, SUBS, PRIMES, st.integers(0, 2))
def test_a_unicode_prime_is_no_other_equation(base, sub, primes, how):
    """The same test fails the page with one prime more, one less (or none), and the page with
    another subscript, whether the
    primes are written as LaTeX or as the Unicode marks. [M459]
    Why it matters for a score: reading the mark as a prime must not make a different equation equal."""
    tex, mark = primes
    gold = f"{base}_{sub}{tex}"
    other_sub = "k" if sub != "k" else "m"
    page = {0: f"{base}_{sub}{mark}′", 1: f"{base}_{sub}", 2: f"{base}_{other_sub}{mark}"}[how]
    assert not equation(gold, page), (gold, page)


# ------------------------------------------------------------------------------ M459: a verbatim
# anchor with a mark

ANCHORS = st.sampled_from([("a b*", "c"), ("Mean (SD)*", "d"), ("Table 3*", "e"), ("x y†", "z")])


def region(start: str, page: str) -> bool:
    return passes(verbatim.Verbatim(start, "END", "", 0), page)


@relation(
    HOLDS,
    domain="4 anchors that end in a mark (`*`, a dagger), with and without a word after, on a page that "
    "writes the anchor as printed, in a paragraph before `END`",
    pool=None,
)
@given(ANCHORS, st.booleans())
def test_a_verbatim_anchor_that_writes_a_mark_is_found_as_printed(anchor, tailed):
    """A verbatim test whose start writes a mark itself (`a b* c`, `Mean (SD)*`) passes the page
    that prints the start as written
    and holds nothing between it and the end, whether a word follows the mark or not. [M460]
    Why it matters for a score: an anchor is located by its text; a mark in it is text the page
    prints, and the region is not lost to it."""
    start, word = anchor
    text = f"{start} {word}" if tailed else start
    assert region(text, f"<p>{text}</p><p>END</p>"), text
    assert region(text, f"<p>{text}</p><p>END</p><p>more</p>"), text


@relation(
    HOLDS,
    domain="the anchors of M460; the page without the mark, or with a letter added to the first word",
    pool=None,
)
@given(ANCHORS, st.integers(0, 1))
def test_a_verbatim_anchor_with_a_mark_is_not_found_without_it(anchor, how):
    """The same test fails the page that leaves the mark out, and the page that changes a word of
    the anchor. [M461]
    Why it matters for a score: reading the page's marks as the anchor's own must not find an
    anchor the page does not print."""
    start, word = anchor
    text = f"{start} {word}"
    page_text = {0: text.replace(start[-1], "", 1), 1: "Q" + text}[how]
    assert not region(text, f"<p>{page_text}</p><p>END</p>"), page_text


# ------------------------------------------------------------------------------ M460: a run of
# spaces in a gold

UNITS = st.sampled_from(["°C", "°F", "mm", "kg", "%", "m/s"])
RUNS = st.sampled_from(["  ", "   ", "    "])
LEADS = st.sampled_from(["x", "at", "Temp"])


def present(gold: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page}</p>")


@relation(
    HOLDS,
    domain="3 lead-ins, numbers 5 to 95, 6 units (degree units, a length, a mass, a percent sign, a speed), "
    "the gap before the unit and the gap after the lead-in written as 1 to 4 ASCII spaces in the "
    "gold, the page written with the run or with one space",
    pool=None,
)
@given(LEADS, st.integers(5, 95), UNITS, RUNS, RUNS, st.booleans())
def test_a_run_of_spaces_in_a_gold_is_one_blank(lead, n, unit, run1, run2, gap_in_page):
    """A text test whose string holds a run of spaces (`x 20  °C y`) passes the page that writes the
    same run and the page
    that writes one space, and the string with one space passes the page that writes the run. [M462]
    Why it matters for a score: a run of white space is one blank on a page, and the gold's run
    reads as the page's does."""
    gold = f"{lead}{run1}{n}{run2}{unit} y"
    single = f"{lead} {n} {unit} y"
    page = single if gap_in_page else gold
    assert present(gold, page), (gold, page)
    assert present(single, gold), (single, gold)
    assert present(gold, single), (gold, single)


@relation(
    HOLDS,
    domain="the leads, numbers, units and runs of M462; the number changed by one, or the unit changed",
    pool=None,
)
@given(LEADS, st.integers(5, 95), UNITS, RUNS, st.integers(0, 1))
def test_a_run_of_spaces_does_not_hide_a_changed_number_or_unit(lead, n, unit, run, how):
    """The same test fails the page whose number is one more and the page with another unit, as the
    string with one space does. [M463]
    Why it matters for a score: reading the gold's run as one blank must not make a different
    quantity equal."""
    gold = f"{lead} {n}{run}{unit} y"
    other_unit = "km" if unit != "km" else "mm"
    page = {0: f"{lead} {n + 1} {unit} y", 1: f"{lead} {n} {other_unit} y"}[how]
    assert not present(gold, page), (gold, page)
    assert not present(f"{lead} {n} {unit} y", page), page


# ------------------------------------------------------------------------------ M464, M465: a
# hyphen between a number and a fraction

FRACTIONS = st.sampled_from([("¼", "1/4"), ("½", "1/2"), ("¾", "3/4"), ("⅓", "1/3"), ("⅛", "1/8")])
WHOLES = st.sampled_from(["1974", "12", "7", "250"])
HYPHENS = st.sampled_from(["-", "–"])
GAPS = st.sampled_from(["{h}", " {h} ", "{h} "])


@relation(
    HOLDS,
    domain="4 whole numbers, 5 vulgar fractions, 2 hyphens (hyphen-minus, en dash), the fraction written "
    "as a glyph or as digits with a slash, the hyphen glued or with a blank after it or on both "
    "sides, the string read against the page written either way",
    pool=None,
)
@given(WHOLES, FRACTIONS, HYPHENS, GAPS, st.booleans())
def test_a_fraction_after_a_hyphen_is_read_as_after_a_hyphen_between_numbers(
    whole, fraction, hyphen, gap, glyph_in_gold
):
    """A text test that writes a number, a hyphen glued to it and a fraction (`1974-¾`) passes the
    page that writes the fraction
    as digits (`1974-3/4`, `1974 - 3/4`, `1974- 3/4`), and the test written with digits passes the
    page that writes the glyph, as the hyphen between two
    whole numbers (`1974-5`) is read. [M464]
    Why it matters for a score: a hyphen after a digit is the separator of a range or a date,
    never the sign of the fraction after it."""
    glyph, digits = fraction
    glued = f"{whole}{hyphen}"
    gold = glued + (glyph if glyph_in_gold else digits)
    page = whole + gap.format(h=hyphen) + (digits if glyph_in_gold else glyph)
    assert present(gold, glued + (glyph if glyph_in_gold else digits)), gold
    assert present(gold, page), (gold, page)
    assert present(gold, glued + (digits if glyph_in_gold else glyph)), (gold, glued)


@relation(
    HOLDS,
    domain="the wholes, fractions and hyphens of M464; the fraction changed, the whole number changed, "
    "or the hyphen left out",
    pool=None,
)
@given(WHOLES, FRACTIONS, HYPHENS, st.integers(0, 2))
def test_a_fraction_after_a_hyphen_is_no_other_quantity(whole, fraction, hyphen, how):
    """The same test fails the page with another fraction, another whole number, and the page that
    leaves the hyphen out. [M465]
    Why it matters for a score: reading the hyphen as a separator must not make a different quantity equal."""
    glyph, digits = fraction
    other = "7/8" if digits != "7/8" else "1/8"
    gold = f"{whole}{hyphen}{glyph}"
    page = {0: f"{whole}{hyphen}{other}", 1: f"{int(whole) + 1}{hyphen}{digits}", 2: f"{whole} {digits}"}[how]
    assert not present(gold, page), (gold, page)


# ------------------------------------------------------------------------------ M466, M467: a
# window takes in a bounded run of free cells

FIRSTS = st.sampled_from(["alpha", "Total", "see", "Smith"])
SECONDS = st.sampled_from(["beta", "due", "table", "Jones"])
MARKS = st.sampled_from([" ¹", " <sup>1</sup>", "¹ "])


@relation(
    HOLDS,
    domain="4 first words, 4 second words, 3 ways to write a raised mark (glyph, `<sup>`, mark then blank), "
    "0 to 20 marks written in a row between the two words",
    pool=None,
)
@given(FIRSTS, SECONDS, MARKS, st.integers(0, 20))
def test_a_claim_is_found_across_a_short_run_of_raised_marks(first, second, mark, n):
    """A text test of two words passes the page that writes them with up to twenty raised marks
    between them, as with none. [M466]
    Why it matters for a score: a few footnote marks never hide the text they sit in; the run of
    free cells a window takes in is
    bounded (`FREE_RUN`, 64 cells), far above any footnote list."""
    gold = f"{first} {second}"
    assert present(gold, f"{first}{mark * n} {second}"), (first, n)


@relation(
    HOLDS, domain="the words and marks of M466; 100 to 150 marks in a row between the two words", pool=None
)
@given(FIRSTS, SECONDS, MARKS, st.integers(100, 150))
def test_a_claim_is_not_found_across_a_wall_of_raised_marks(first, second, mark, n):
    """The same test fails the page that writes a hundred or more raised marks in a row between the
    two words. [M467]
    Why it matters for a score: a window that took in any number of free cells would cost time
    without bound on a page that
    is nothing but marks; the bound is a rule, and a wall longer than it is not text the claim is
    found across."""
    gold = f"{first} {second}"
    assert not present(gold, f"{first}{mark * n} {second}"), (first, n)
    if (
        n == 100
        # (the shortest wall, which hypothesis tries first: a search with an edit to spend costs far
        # more per page)
    ):
        # the search that spends edits bounds its free run by the same `FREE_RUN`, in a second
        # implementation of the bound
        assert not passes(
            text_claims.Present(text_claims.Text(gold, 1)), f"<p>{first}{mark * n} {second}</p>"
        ), (first, n, "1 edit")


# ------------------------------------------------------------------------------ M468 to M471: text
# groups in a math span are prose

TEXT_CMDS = st.sampled_from(["text", "textbf", "textit", "textrm", "mbox"])
PHRASES = st.sampled_from(
    [
        "retain a copy of this request",
        "keep this notice for your own records",
        "return the form to the office by mail",
    ]
)


def page_passes(gold: str, html: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), "<p>" + html + "</p>")


@relation(
    HOLDS,
    domain="5 text-mode commands, 3 phrases of five or more words, written alone or under `\\underline`; "
    "a gold that runs from the words before the span into it",
    pool=None,
)
@given(TEXT_CMDS, PHRASES, st.booleans())
def test_a_text_group_in_math_is_read_as_words_however_long(cmd, phrase, under):
    """A text test that runs from the words before a `$...$` span into the words of its
    `\\text`-style group passes, however many
    blanks or characters the group holds. [M468]
    Why it matters for a score: the group is words as printed, so a page that sets a phrase in a
    text group, as many models set
    a bold line of a form, is not marked missing for the limits that apply to math."""
    inner = f"\\{cmd}{{{phrase}}}"
    span = f"$\\underline{{{inner}}}$" if under else f"${inner}$"
    first = " ".join(phrase.split()[:2])
    assert page_passes(f"please note {first}", f"please note {span}"), (cmd, phrase)
    assert page_passes(f"please note {phrase}", f"please note {span}"), (cmd, phrase)


@relation(
    HOLDS, domain="the phrases of M468, written in a text group with one of its words changed", pool=None
)
@given(TEXT_CMDS, PHRASES)
def test_a_text_group_with_another_word_still_fails(cmd, phrase):
    """The same test fails when the text group holds another word than the gold's. [M469]
    Why it matters for a score: reading a text group as words must not make the page match what
    it does not say."""
    words = phrase.split()
    other = " ".join([*words[:-1], "unrelated"])
    assert not page_passes(f"please note {phrase}", f"please note $\\{cmd}{{{other}}}$"), (cmd, phrase)


@relation(
    HOLDS,
    domain="the phrases of M468 written as math (no text command), which has five or more rendered blanks",
    pool=None,
)
@given(PHRASES)
def test_a_long_math_span_is_still_left_as_written(phrase):
    """A math-mode span of more than four rendered blanks, or more than 120 characters, stays as
    written, with its dollars: a
    test that runs from the words before it into it fails. [M470]
    Why it matters for a score: the limit keeps two prices (`$5 ... $6`) from being read as math;
    it still applies to math mode."""
    assert not page_passes(f"please note {phrase}", f"please note ${phrase}$"), phrase
    assert not page_passes("costs 5 dollars and then 6", "costs $5 dollars and then $6 more"), phrase


@relation(HOLDS, domain="the text commands of M468 around a phrase of more than 120 characters", pool=None)
@given(TEXT_CMDS)
def test_a_text_group_past_the_character_limit_is_read_as_words(cmd):
    """A text group of more than 120 characters is read as its words as well. [M471]
    Why it matters for a score: the character limit, like the blank limit, counts math mode only."""
    phrase = " ".join(["retain a copy of this request"] * 5)
    assert page_passes(f"please note {phrase}", f"please note $\\{cmd}{{{phrase}}}$"), cmd


# ------------------------------------------------------------------------------ M472, M473: a
# footnote mark ends a locator text

END_MARKS = st.sampled_from(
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
LABELS = st.sampled_from(["Men reporting sex with men (GBMSM)", "Total", "Age group", "Smoking status"])
RELATIONS = st.sampled_from(["left_heading", "left", "top_heading"])


def cell_test(relation_kind: str, label: str) -> table_cells.TableCell:
    return table_cells.TableCell("0.513", {relation_kind: label}, 0, ("P value",), "", (), {})


def label_page(relation_kind: str, label: str, mark: str) -> str:
    if relation_kind == "top_heading":
        return f"<table><tr><td>{label}{mark}</td></tr><tr><td>0.513</td></tr></table>"
    return f"<table><tr><td></td><td>P value</td></tr><tr><td>{label}{mark}</td><td>0.513</td></tr></table>"


@relation(
    HOLDS,
    domain="4 labels, 3 relations (a left heading, a left neighbor, a top heading), 9 ways to end the "
    "label's cell with a footnote mark",
    pool=None,
)
@given(RELATIONS, LABELS, END_MARKS)
def test_a_footnote_mark_ending_a_locator_cell_is_free(kind, label, mark):
    """A `table_cell` test that names the label of a neighbor or heading in the gold passes the page
    whose cell writes a footnote
    mark after the label (raised, Unicode raised, raised TeX, or a symbol), as it passes the page
    with none. [M472]
    Why it matters for a score: `present` reads such a mark as free; a cell that locates a value is
    read the same way, so a system
    that keeps the page's footnote marks is not marked wrong for finding the right cell."""
    kind_gold = {"left": "left"}.get(kind, kind)
    t = cell_test(kind_gold, label)
    if kind == "top_heading":
        t = table_cells.TableCell("0.513", {}, 0, (label,), "", (), {})
    assert passes(t, label_page(kind, label, mark)), (kind, label, mark)


@relation(
    HOLDS,
    domain="the labels and relations of M472; a baseline letter after the label, or a mark in the middle "
    "of it",
    pool=None,
)
@given(RELATIONS, LABELS)
def test_a_letter_or_a_mark_inside_a_locator_cell_still_fails(kind, label):
    """The same test fails the page whose label cell ends in a plain baseline letter, and the page
    that writes a mark inside a word of
    the label. [M473]
    Why it matters for a score: only a footnote mark ending the text is free; a letter is a word,
    and a mark inside the text is
    not at its end."""
    t = (
        table_cells.TableCell("0.513", {}, 0, (label,), "", (), {})
        if kind == "top_heading"
        else cell_test(kind, label)
    )
    assert not passes(t, label_page(kind, label, "b")), (kind, label)
    inside = label[:2] + "\u2020" + label[2:]
    assert not passes(t, label_page(kind, inside, "")), (kind, label)


# ------------------------------------------------------------------------------ M474 to M477: the
# number of an <ol> item

ITEMS = st.sampled_from(
    ["Two numbers differ", "Another item here", "Samples were washed twice", "Results follow"]
)
ORDERS = st.sampled_from(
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


def enumerator(kind: str, n: int) -> str:
    return {
        "1": str(n),
        "a": "abcdefgh"[n - 1],
        "A": "ABCDEFGH"[n - 1],
        "i": ["i", "ii", "iii", "iv", "v"][n - 1],
    }[kind]


@relation(
    HOLDS,
    domain="4 items; the numbering types 1, a, A, i and a start of 3; the item asked for among 1 to 3 items",
    pool=None,
)
@given(ITEMS, ORDERS, st.integers(0, 2))
def test_the_number_an_ol_item_is_drawn_with_is_found(item, order, before):
    """A text test that writes the number of an `<ol>` item before its text (`2. X`, `b. X`, `iii.
    X`) passes the page whose list
    draws that number (its type, its `start`, a `value` on the item). [M474]
    Why it matters for a score: the number is part of what the page shows; a gold that transcribes
    it is right, whichever way the
    page's markup draws it."""
    kind, start, attrs = order
    n_start = start if "start" in attrs else 1
    items = ["Filler item one"] * before + [item]
    number = enumerator(kind if kind in "1aAi" else "1", n_start + before)
    gold = f"{number}. {item}"
    assert page_passes(gold, ol(items, attrs)), (gold, attrs)
    assert page_passes(f"7. {item}", f'<ol><li value="7">{item}</li></ol>'), item


@relation(
    HOLDS,
    domain="the items and numberings of M474; a gold that writes a number the item is not drawn with",
    pool=None,
)
@given(ITEMS, st.integers(0, 2))
def test_a_wrong_ol_number_fails(item, before):
    """The same test fails when the gold writes another number than the item is drawn with. [M475]
    Why it matters for a score: the number is checked, not only the text beside it."""
    items = ["Filler item one"] * before + [item]
    assert not page_passes(f"{before + 2}. {item}", ol(items)), (item, before)


@relation(
    HOLDS,
    domain="the items of M474, written in a gold with no number, or two items run together with no numbers "
    "between them",
    pool=None,
)
@given(ITEMS, ITEMS, ORDERS)
def test_a_gold_without_the_ol_number_is_free_of_it(first, second, order):
    """A text test that writes no number passes the same page: the number is free where the gold
    does not write it, also between two
    items. [M476]
    Why it matters for a score: a gold transcribed without list numbers must keep the verdict it
    had before the page's numbers were read."""
    _, _, attrs = order
    assert page_passes(first, ol([first, second], attrs))
    assert page_passes(f"{first} {second}", ol([first, second], attrs))


@relation(HOLDS, domain="the items of M474 in a `<ul>`, and a gold that is only a list number", pool=None)
@given(ITEMS)
def test_a_bullet_list_has_no_number_and_a_number_alone_is_no_text(item):
    """A `<ul>` item is drawn with no number, so a test that writes one fails it; and a test that is
    only the number of an `<ol>`
    item (`1.`) is not found by the number the list draws. [M477]
    Why it matters for a score: a bullet is no number, and a page of empty numbered items is no
    text the gold can find."""
    assert not page_passes(f"1. {item}", f"<ul><li>{item}</li></ul>"), item
    assert not page_passes("1.", "<ol><li></li><li></li></ol>"), item


@relation(
    HOLDS,
    domain="the items of M474 in an `<ol>` of two to four items; the numbers 1 to 4 asked to be absent "
    "or counted once",
    pool=None,
)
@given(ITEMS, st.integers(1, 4), st.integers(2, 4))
def test_a_list_number_is_not_text_the_page_wrote(item, number, size):
    """An absent test of a number (`3`) passes an `<ol>` page that writes it nowhere, and a text
    test that is only a number is not
    found by a number the list draws, so it fails the page where it is found only as that number. [M478]
    Why it matters for a score: a number the page did not write is not a hit for a test that
    counts or forbids it."""
    page = ol([item] * size)
    assert runners.present(
        text_claims.Present(text_claims.Text(str(number), 0), absent=True), views.html(page)
    )[0], (number, size)
    assert not page_passes(str(number), page), (number, size)


# ------------------------------------------------------------------------------ M479 to M481: a
# degenerate output fails every test


def present_test(name: str, text: str = "hello"):
    spec = {
        "id": name,
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


def absent_test(name: str, text: str = "zzzq wxyv quux plugh frobnicate"):
    spec = {
        "id": name,
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {"absent": True},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


def sized(cap: str, n: int) -> str:
    """An output `n` over/under one cap, the words `hello` first: text (`hello` + filler), depth,
    elements or raw size."""
    if cap == "text":
        return "<p>hello " + "a" * (degenerate.MAX_TEXT - 6 + n) + "</p>"
    if cap == "depth":
        return "<p>hello</p>" + "<div>" * (degenerate.MAX_DEPTH + n) + "</div>" * (degenerate.MAX_DEPTH + n)
    if cap == "groups":
        return (
            "<p>hello</p><p>$"
            + "^{x" * (degenerate.MAX_GROUPS + n)
            + "1"
            + "}" * (degenerate.MAX_GROUPS + n)
            + "$</p>"
        )
    if cap == "unclosed":
        return "<p>hello</p>" + "<b>x</i>" * (degenerate.MAX_UNCLOSED + n)
    if cap == "elements":
        return "<p>hello</p>" + "<b></b>" * (degenerate.MAX_ELEMENTS - 1 + n)
    return "<p>hello</p><!--" + "x" * (degenerate.MAX_RAW - 19 + n) + "-->"


CAPS = st.sampled_from(["text", "depth", "groups", "unclosed", "elements", "raw"])


@relation(
    HOLDS,
    domain="the 6 caps (text, depth, braces, unclosed formatting, elements, raw size), an output 1 to "
    "3 under it with `hello` on it, a present test and an absent test",
    pool=None,
)
@given(CAPS, st.integers(-3, -1))
def test_an_output_just_under_every_cap_is_read_as_any_other(cap, under):
    """An output at most one under a cap of the guard (200,000 characters of text, nesting of 200,
    braces nested 200, 2,000 unclosed formatting elements, 50,000 elements, 1,000,000 raw
    characters) is graded as before: a present test of its words passes and an absent test of other
    words passes. [M479]
    Why it matters for a score: the caps sit above every page a system wrote in the published
    runs; a page under them is read."""
    import time

    page = sized(cap, under)
    start = time.process_time()
    assert compare.score({"html": page}, [present_test("a")])[0].result == "pass", cap
    assert compare.score({"html": page}, [absent_test("b")])[0].result == "pass", cap
    # the cost row of the unclosed-formatting cap: the html parser is quadratic in them (0.2 s at
    # the cap, 18 s at 20,000)
    assert cap != "unclosed" or time.process_time() - start < 10


@relation(HOLDS, domain="the 6 caps; an output 1 to 3 over it, a present test, an absent test", pool=None)
@given(CAPS, st.integers(1, 3))
def test_an_output_over_a_cap_fails_every_test_with_the_cap_named(cap, over):
    """An output over a cap fails every test of its page, an absent test included, with the reason
    `degenerate output: <the cap>`. [M480]
    Why it matters for a score: a loop that fills the page is not a transcription, and grading it
    must cost no more than
    any page: the verdict is the same whatever the output holds."""
    page = sized(cap, over)
    for t in (present_test("a"), absent_test("b")):
        [v] = compare.score({"html": page}, [t])
        assert v.result == "fail" and v.why.startswith("degenerate output: "), (cap, v)


@relation(
    HOLDS,
    domain="the 6 caps; a degenerate output with the words of a present test written before, inside or "
    "after the filler",
    pool=None,
)
@given(CAPS, st.integers(1, 3), st.sampled_from(["before", "after"]))
def test_padding_a_degenerate_output_never_passes_a_test(cap, over, where):
    """Writing the words a test asks for into a degenerate output, before or after the filler, does
    not make the test pass. [M481]
    Why it matters for a score: the cap is on the output, not on what it holds; no amount of the
    right text rescues it."""
    page = sized(cap, over)
    page = f"<p>hello</p>{page}" if where == "before" else f"{page}<p>hello</p>"
    assert compare.score({"html": page}, [present_test("a")])[0].result == "fail", (cap, where)


# ------------------------------------------------------------------------------ M482 to M485: the
# plain-text equation and CJK text

EQUATIONS = st.sampled_from(
    [("x^2+(2m-4)x<0", "x²+(2m-4)x&lt;0"), ("y^2=4ax", "y²=4ax"), ("a^2+b^2=c^2", "a²+b²=c²")]
)
CJK_RUNS = st.text(
    alphabet=st.sampled_from("因为所以解得由此可故のこうしてカタカナ한국어수학"), min_size=1, max_size=3
)


def latex_page(gold: str, html: str) -> bool:
    return passes(text_claims.Present(text_claims.Latex(gold)), f"<p>{html}</p>")


@relation(
    HOLDS,
    domain="3 plain equations; a run of 1 to 3 CJK ideographs, kana or hangul glued before it, after "
    "it, or both",
    pool=None,
)
@given(EQUATIONS, CJK_RUNS, CJK_RUNS)
def test_a_cjk_character_is_a_word_edge_of_a_plain_equation(eq, before, after):
    """An equation test passes the page that writes it as plain text with CJK characters glued to it
    on either side, as it passes
    with a blank or nothing there. [M482]
    Why it matters for a score: CJK text writes no blank between a sentence and its formula
    (`因为x²+...`); the formula is
    there, and one character of it glued is read the same as three."""
    gold, text = eq
    assert latex_page(gold, text)
    assert latex_page(gold, before + text), (gold, before)
    assert latex_page(gold, text + after), (gold, after)
    assert latex_page(gold, before + text + after), (gold, before, after)


@relation(
    HOLDS,
    domain="the equations of M482; two Latin letters glued before it, a different exponent with CJK before",
    pool=None,
)
@given(EQUATIONS)
def test_a_latin_letter_or_another_symbol_still_fails(eq):
    """The same test fails when Latin letters are glued before the equation, and when an exponent is
    another, whether or not CJK
    characters stand before it. [M483]
    Why it matters for a score: only a CJK character is an edge; a word, a different symbol or a
    longer number is another expression."""
    gold, text = eq
    assert not latex_page(gold, "ab" + text), gold
    assert not latex_page(gold, "因为" + text.replace("²", "³", 1)), gold


@relation(
    HOLDS,
    domain="the equations of M482 written with full-width forms (parentheses, signs, `＜`, `＝`, letters) "
    "for their ASCII",
    pool=None,
)
@given(EQUATIONS, st.booleans())
def test_full_width_forms_are_their_ascii_in_a_plain_equation(eq, cjk):
    """An equation test passes the page that writes the equation with full-width forms (`（2m-4）`,
    `＜`, `＝`, `＋`, `ｘ`), as it
    passes the ASCII. [M484]
    Why it matters for a score: the text fold reads a full-width form as its ASCII; the
    plain-text equation is read as the text is."""
    gold, text = eq
    wide = "".join(
        chr(ord(c) + 0xFEE0) if c in "()=+<" or (c.isascii() and c.isalpha() and c in "xy") else c
        for c in text.replace("&lt;", "<")
    )
    assert latex_page(gold, ("因为" if cjk else "") + wide.replace("<", "&lt;")), (gold, wide)


@relation(HOLDS, domain="the equations of M482 with no raised exponent (digits on the line)", pool=None)
@given(EQUATIONS)
def test_a_cjk_edge_does_not_make_a_digit_exponent_pass(eq):
    """An equation test whose gold has an exponent fails the page that writes the digit on the line
    (`x2`), with CJK characters
    before it as without. [M485]
    Why it matters for a score: the edge frees what stands beside the equation, never a change inside it."""
    gold, text = eq
    flat = text.replace("²", "2")
    assert not latex_page(gold, "因为" + flat), gold


# ------------------------------------------------------------------------------ M486 to M488: what
# `repeat` counts beside a list and in math


def repeated(content, count: int, page: str) -> bool:
    return passes(repeat.Repeat(content, count), page)


NUMBERS = st.sampled_from(["33", "55", "11"])


@relation(
    HOLDS,
    domain="3 numbers written twice (as `NN`) on a line, then an ordered list whose first item is that "
    "number's first digit, started at it",
    pool=None,
)
@given(NUMBERS)
def test_an_enumerator_opens_no_copy_of_a_number(number):
    """A repeat test of a number counts the copies the page writes: the number an `<ol>` item is
    printed with, then the item's own first digit, is no copy of
    a two-digit number. [M486]
    Why it matters for a score: the list's number is free text; a `33` read across it and the
    digit after it is a copy nobody wrote."""
    d = number[0]
    page = f"<p>Lat {number} N</p><ol start='{d}'><li>{d}. The first item</li></ol>"
    assert repeated(text_claims.Number(number), 1, page), number
    assert not repeated(text_claims.Number(number), 2, page), number


@relation(
    HOLDS, domain="a heading that ends in a colon and a number, 3 headings, then an ordered list", pool=None
)
@given(st.sampled_from(["Remarks 8.1:", "Note 2.5:", "Case 12.3:"]))
def test_a_number_before_a_list_does_not_run_into_its_enumerator(heading):
    """A page whose heading ends with a number and a colon, followed by an ordered list, holds the
    heading once. [M487]
    Why it matters for a score: the colon belongs to the heading; reading it as part of a ratio
    with the list's first number makes the heading unfindable."""
    page = f"<h1>{heading}</h1><ol><li>(i) a</li><li>(ii) b</li></ol>"
    assert repeated(text_claims.Text(heading, 0), 1, page), heading
    # nor is the list's number a digit of the heading's number with an edit to spend: a claim that
    # adds it (`Table 1 1`) is not
    # found where the page writes `Table 1` and a list (the browser prints the `1.`; it is no text
    # the page wrote)
    for bare in ("Table 1", "Item 3,"):
        for items in ("<li>(i) a</li>", "<li>a</li><li>b</li>"):
            assert not passes(
                text_claims.Present(text_claims.Text(bare + " 1", 1)), f"<h1>{bare}</h1><ol>{items}</ol>"
            ), (bare, items)


@relation(
    HOLDS,
    domain="3 words; a span of math holding a text-mode group of the word beside other math, or a span "
    "of the text group alone",
    pool=None,
)
@given(st.sampled_from(["Armijo", "Wolfe", "Newton"]))
def test_text_groups_in_math_are_copies_once(word):
    """A repeat test of a word counts the copies in the text of the page and in the text-mode groups
    of math spans that also hold math, and a span of a
    text group alone once. [M488]
    Why it matters for a score: the words of a `\\text{..}` group are prose wherever they stand
    (law `text_groups_are_prose`), as `present` finds them."""
    content = text_claims.Text(word, 0)
    mixed = f"<p>an {word} rule</p><p>$a \\xleftarrow{{\\text{{{word} conditions}}}} b$</p>"
    assert repeated(content, 2, mixed) and not repeated(content, 1, mixed), word
    whole = f"<p>an {word} rule</p><p>$\\text{{{word}}}$</p>"
    assert repeated(content, 2, whole) and not repeated(content, 3, whole), word


# ------------------------------------------------------------------------------ M489 to M490: a
# long output that writes one passage 500 times is a loop


def passages(n: int, text_chars: int) -> str:
    """A page whose text for `no_excess_repeats` (`_repeat_text`) is exactly `text_chars`
    characters, in which one 16-word run occurs `n` times: `hello`, a word
    written `n + 15` times (every window of it is the same run), and distinct words to fill the rest."""
    from omni_parse_bench.scorers.unit_tests import no_excess

    def page(fill: int) -> str:
        words = [f"w{k:x}q" for k in range(fill)]
        return "<p>hello</p><p>" + "a " * (n + 15) + "</p><p>" + " ".join(words) + "</p>"

    lo, hi = 0, text_chars  # the text grows with the number of filler words: find the one that fits
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(no_excess.repeat_text(page(mid))) <= text_chars:
            lo = mid
        else:
            hi = mid - 1
    out = page(lo)
    pad = text_chars - len(no_excess.repeat_text(out))
    return (
        out.replace(
            "</p><p>" + " ".join(f"w{k:x}q" for k in range(lo)) + "</p>",
            "</p><p>" + " ".join(f"w{k:x}q" for k in range(lo)) + "z" * pad + "</p>",
        )
        if lo
        else out
    )


@relation(
    HOLDS,
    domain="19,999 characters of text with 600 copies of an 18-word passage; 20,000 characters with 499; "
    "the 868-copy map page of under 17,000 characters; a present test and an absent test",
    pool=None,
)
@settings(max_examples=3, deadline=None)
@given(st.sampled_from([(19_999, 600), (20_000, 499), (16_000, 868)]))
def test_a_passage_under_the_loop_cap_is_read_as_any_other(case):
    """An output under 20,000 characters of text, or one that writes a 16-word passage at most 499
    times, is graded as before: a present test of its
    words passes and an absent test of other words passes. [M489]
    Why it matters for a score: the map-label pages repeat a label 868 times in under 17,000
    characters, and a faithful long page at most 88 times; neither is a loop."""
    chars, n = case
    page = passages(n, chars)
    assert degenerate.check(page) is None, case
    assert compare.score({"html": page}, [present_test("a")])[0].result == "pass", case
    assert compare.score({"html": page}, [absent_test("b")])[0].result == "pass", case


@relation(
    HOLDS,
    domain="20,000 to 30,000 characters of text with a passage written 500 to 600 times; a present test "
    "and an absent test",
    pool=None,
)
@settings(max_examples=3, deadline=None)
@given(st.sampled_from([(20_000, 500), (20_000, 600), (30_000, 550)]))
def test_a_long_output_that_writes_a_passage_500_times_fails_every_test(case):
    """An output of 20,000 characters of text or more in which a run of 16 consecutive words occurs
    500 times or more fails every test of its page, an
    absent test included, with the reason `degenerate output: a 16-word passage written N times`. [M490]
    Why it matters for a score: such an output is a loop, and grading it costs minutes; the
    verdict is the same whatever else it holds."""
    chars, n = case
    page = passages(n, chars)
    assert (over := degenerate.check(page)) is not None and over.startswith("a 16-word passage written"), case
    for t in (present_test("a"), absent_test("b")):
        [v] = compare.score({"html": page}, [t])
        assert v.result == "fail" and v.why.startswith("degenerate output: a 16-word passage written"), (
            case,
            v,
        )


# ------------------------------------------------------------------------------ M491 to M493:
# group-heading rows in `empty_cell_ratio`


def ratio_passes(ratio: float, rows: list[list[str]]) -> bool:
    page = (
        "<p>Results</p><table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )
    return table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(ratio), views.html(page))[0]


@relation(
    HOLDS,
    domain="a table of 3 to 6 groups, each a heading row (a label and 3 empty cells) over 3 to 4 rows "
    "of 4 filled cells; a limit of 0 to 0.2",
    pool=None,
)
@given(st.integers(3, 6), st.integers(3, 4), st.sampled_from([0.0, 0.1, 0.2]))
def test_group_heading_rows_are_left_out_of_the_ratio(groups, rows, ratio):
    """A table of filled rows under group-heading rows (a label, then empty cells) passes any limit
    of the ratio, and the same table with each heading row's
    empty cells written as text still passes. [M491]
    Why it matters for a score: a label over a block of rows is how a table prints a group, not
    an empty cell a parser left."""
    body = [
        row
        for g in range(groups)
        for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}{j}" for j in range(4)] for i in range(rows)))
    ]
    assert ratio_passes(ratio, body)
    assert ratio_passes(ratio, [[c or "-" for c in r] for r in body])


@relation(
    HOLDS,
    domain="the table of M491 with the values of each row after the first blanked; a limit of 0.1 to 0.5",
    pool=None,
)
@given(st.integers(3, 6), st.integers(3, 4), st.sampled_from([0.1, 0.3, 0.5]))
def test_blanked_values_under_group_rows_fail(groups, rows, ratio):
    """The table of M491 with every row but the headings reduced to its first cell (the values
    blanked) fails a limit under its share of empty cells. [M492]
    Why it matters for a score: a table of labels with nothing under them is the grid of empty
    cells the test is for; the heading rule never rescues it."""
    body = [
        row
        for g in range(groups)
        for row in ([f"G{g}", "", "", ""], *([f"v{g}{i}", "", "", ""] for i in range(rows)))
    ]
    assert not ratio_passes(ratio, body)


@relation(
    HOLDS, domain="tables of 20 to 500 rows of a number and 3 empty cells, at a limit of 0.5", pool=None
)
@given(st.sampled_from([20, 100, 500]))
def test_a_table_of_group_rows_alone_is_judged_whole(n):
    """A table whose rows are all a label and empty cells (`year | | |`) fails the ratio: the rows
    hold the floor (80%) of its cells, so none is left out. [M493]
    Why it matters for a score: the rule must not let a grid of empty cells call itself a table
    of headings, and the 20-cell minimum is read before cells are left out."""
    assert not ratio_passes(0.5, [[str(1900 + i), "", "", ""] for i in range(n)])


@relation(
    HOLDS,
    domain="20 group rows of a label and 3 empty cells beside 20 filled cells in rows of their own, 0 "
    "to 40 empty cells added in rows of their own; a limit of 0.45",
    pool=None,
)
@given(st.integers(0, 40))
def test_adding_empty_cells_beside_group_rows_never_makes_a_failing_table_pass(extra):
    """A table of 20 group rows (a label and 3 empty cells: 60 empty of 80) and 20 filled cells in
    rows of their own fails a limit of 0.45, and keeps
    failing as empty cells are added to it. [M494]
    Why it matters for a score: the cells a group row excuses are paid for by filled cells outside
    it, so padding a table with empty cells can never
    lower its share: the excuse does not grow with the padding."""
    rows = [[f"G{i}", "", "", ""] for i in range(20)] + [[f"v{i}", "x", "y", "z"] for i in range(5)]
    rows += [[""] * 4 for _ in range(extra // 4)] + ([[""] * (extra % 4)] if extra % 4 else [])
    assert not ratio_passes(0.45, rows), extra


# ------------------------------------------------------------------------------ M498 to M501: one
# place counted once; an `<ol>` number is optional; a chance twin is no anchor

NAMES = st.sampled_from(["Marcus Thompson", "Albert Smith", "Wolfe Powell"])


@relation(
    HOLDS,
    domain="3 names written once in a paragraph and once in a text group of a span of math (underlined, "
    "in a fraction, in an array), with math beside the group",
    pool=None,
)
@given(
    NAMES,
    st.sampled_from(
        [
            "\\underline{{\\text{{{n}}}}}",
            "\\frac{{\\text{{{n}}}}}{{2}}",
            "\\begin{{array}}{{c}} \\text{{{n}}} \\\\ x \\end{{array}}",
            "a + \\text{{{n}}} + b",
        ]
    ),
)
def test_a_text_group_in_math_is_counted_once(name, form):
    """A repeat test of a name written in the paragraph and in a text group of a span of math with
    math beside it counts it twice, and not three or four times,
    whether the page's own reading finds the group or not. [M498]
    Why it matters for a score: the words of a `\\text` group are prose wherever they stand (law
    `text_groups_are_prose`), once: a place the page's reading already
    counts is not counted again."""
    page = f"<p>{name} was here</p><p>${form.format(n=name)}$</p>"
    content = text_claims.Text(name, 0)
    assert repeated(content, 2, page), page
    assert not repeated(content, 3, page) and not repeated(content, 4, page), page
    two = f"<p>${form.format(n=name)}$</p><p>again ${form.format(n=name)}$</p>"
    assert repeated(content, 2, two), two


@relation(
    HOLDS,
    domain="3 claims that begin with their printed number (`1. Office, Agency, or Court`), over an `<ol>` "
    "item that the browser numbers, and over the same item with another number",
    pool=None,
)
@given(
    st.sampled_from([("1", "Office, Agency, or Court"), ("2", "Current address"), ("3", "Alien last name")])
)
def test_a_claim_that_writes_the_number_of_a_list_item_finds_it(item):
    """A repeat test whose text opens on the number an `<ol>` item is printed with (`1. Office,
    Agency, or Court`) counts that item once, and finds none where the item
    is numbered otherwise or the text has no number. [M499]
    Why it matters for a score: the printed number is the claim's own first word; a list number
    creates no copy of a text that does not write it (M486), and removes none
    of one that does."""
    number, text = item
    page = f"<ol start='{number}'><li>{text}</li></ol>"
    assert repeated(text_claims.Text(f"{number}. {text}", 0), 1, page), page
    # (and not zero: the item that opens on the number the claim writes is a place of it, the
    # claim's own first word)
    assert not repeated(text_claims.Text(f"{number}. {text}", 0), 0, page), page
    other = str(int(number) % 3 + 1)
    assert repeated(text_claims.Text(f"{other}. {text}", 0), 0, page), page
    assert repeated(text_claims.Text(text, 0), 1, page), page


@relation(
    HOLDS,
    domain="3 address texts across a list break (`Current address 1`, then an item `79 Albert Terrace`, "
    "numbered by the browser), claims that write the number the list prints, leave it out, or "
    "write another",
    pool=None,
)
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
    """A present test over text that runs from one `<li>` into the next passes whether its text
    leaves out the number the list prints before the second item, or writes it,
    and fails where its text writes another number there. [M500]
    Why it matters for a score: an enumerator is an optional token: never an edit and never in
    the way of a text that does not write it."""
    first, second = item
    page = (
        f"<ol><li>Name</li><li>{first}</li><li>{second}</li></ol>"  # the browser numbers the third item `3.`
    )
    for claim in (f"{first} {second}", f"{first} 3. {second}"):
        assert passes(text_claims.Present(text_claims.Text(claim, 0)), page), (claim, page)
    assert not passes(text_claims.Present(text_claims.Text(f"{first} 8. {second}", 0)), page), page


@relation(
    HOLDS,
    domain="a paragraph of spans of math (`$98.06 \\pm 5.88\\ \\text{N}$`) and one span read as text "
    "(`$106.89 \\pm 4.90$`) beside a later one of the same last number, the twin bound cut to "
    "500, 2,000 and 20,000 pairs",
    pool=None,
)
@given(st.sampled_from([500, 2_000, 20_000]))
def test_a_bounded_alignment_places_the_places_a_free_one_does(bound):
    """The windows of a number in a paragraph of math spans (`$98.06 \\pm 5.88$`), one of them read
    as text and another with the same number after its `\\pm`, are the same with the twin
    bound cut to 500 to 20,000 pairs of tokens and with none: one place per copy (3 of `5.88`), and
    none on a token that only shares its text with another place. [M501]
    Why it matters for a score: two readings of a page that are aligned only in part (law
    `bounded_pages`) must put each place of a text where it is, not on a token of another
    place that happens to be the only one of its kind."""
    from omni_parse_bench import chain
    from omni_parse_bench.scorers.unit_tests.text_claims import claim_rules

    page = (
        "<p>supplementation for 20 weeks. During this intervention, doses of 0, 10, "
        "or $20\\ \\mu\\text{g/day}$ "
        "were supplemented, giving rise to three different groups. "
        "Associations between muscle strength and the plasma levels of 25OHD were found through "
        "analyses stratified by sex before supplementation. A positive association "
        "between 25OHD and muscle strength (HGS) was observed in female children ($p=0.005$). "
        "After supplementation, all children had vitamin D levels $\\geqslant 50$ nmol/L "
        "and muscle strength did not differ between groups. Before supplementation, the HGS was "
        "$92.18 \\pm 4.9\\ \\text{N}$ (placebo group), $107.87 \\pm 5.88\\ \\text{N}$ "
        "($10\\ \\mu\\text{g/day}$) and $106.89 \\pm 4.90$ ($20\\ \\mu\\text{g/day}$). "
        "After supplementation, "
        "the HGS was $98.06 \\pm 5.88\\ \\text{N}$ (placebo group), "
        "$112.78 \\pm 5.88\\ \\text{N}$ ($10\\ \\mu\\text{g/day}$) and $109.83 \\pm 4.90\\ \\text{N}$ "
        "($20\\ \\mu\\text{g/day}$). In this study, there was no difference "
        "between the sexes in terms of muscle strength.</p>"
    )
    gold = chain.tokens_of_gold("5.88")
    rules = claim_rules("5.88", True)

    def places(limit: int) -> list[tuple[int, int]]:
        was, chain.readings.TWIN_CELLS = chain.readings.TWIN_CELLS, limit
        chain.readings._read_output.cache_clear()
        try:
            out = chain.tokens_of_output(page)
            return sorted(
                (out[w.first].start, out[w.last].end)
                for w in chain.windows(gold, out, chain.WORDS, 0, rules=rules)
            )
        finally:
            chain.readings.TWIN_CELLS = was
            chain.readings._read_output.cache_clear()

    assert places(bound) == places(100_000_000)
    assert len(places(bound)) == 3, places(bound)


# ------------------------------------------------------------------------------ M502 to M503: a
# struck entry in a blank field

FIELDS = st.sampled_from(["Date of birth:", "Place of issue:", "Signature:"])
TAGS = st.sampled_from(["<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"])


def blank(label: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(label, 0), blank_after=True), page)


# ------------------------------------------------------------------------------ M505 to M506: a
# possessive after a comb; an empty script on a radicand


@relation(
    HOLDS,
    domain="3 to 6 digits and 3 suffixes (`’s`, `'s`, none), written joined in the gold and one digit "
    "per box in the page, and with one digit changed",
    pool=None,
)
@given(st.text("0123456789", min_size=3, max_size=6), st.sampled_from(["’s", "'s", ""]))
def test_a_possessive_after_a_comb_is_read_with_its_number(digits, suffix):
    """A text test whose text is a number with a possessive (`810’s`) passes the page that writes
    the number one digit per box (`8 1 0’s`), and fails when one digit changes. [M505]
    Why it matters for a score: a comb's boxes are free spacing of the number, and a possessive
    after it is the number's own ending."""
    gold = f"section {digits}{suffix} requirements"
    boxes = f"section {' '.join(digits)}{suffix} requirements"
    assert passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{boxes}</p>"), boxes
    other = str((int(digits[0]) + 1) % 10) + digits[1:]
    assert not passes(
        text_claims.Present(text_claims.Text(gold, 0)),
        f"<p>section {' '.join(other)}{suffix} requirements</p>",
    ), other


@relation(
    HOLDS,
    domain="4 equations that write `\\surd` and a one-symbol radicand, the radicand written with an empty "
    "subscript or superscript, and with a subscript that holds a symbol",
    pool=None,
)
@given(
    st.sampled_from(["M + N \\surd q", "a \\surd x + 1", "\\surd q", "N \\surd p"]),
    st.sampled_from(["_{}", "^{}"]),
)
def test_an_empty_script_on_the_radicand_of_a_surd_changes_nothing(tex, script):
    """An equation test that writes `\\surd` over a symbol passes the page that writes that symbol
    with an empty script (`q_{}`), and fails the page whose script holds a symbol. [M506]
    Why it matters for a score: an empty script is no symbol, and the radicand it follows is
    still one symbol."""

    def equation(page: str) -> bool:
        return passes(text_claims.Present(text_claims.Latex(tex)), "<p>$$" + page + "$$</p>")

    import re

    last = re.search(r"\\surd (\w)", tex)
    marked = tex[: last.end()] + script + tex[last.end() :]
    assert equation(tex) and equation(marked), marked
    assert not equation(tex[: last.end()] + "_{a}" + tex[last.end() :]), tex


@relation(
    HOLDS,
    domain="4 labels ending in a one-letter unit with an exponent (`J-1`, `K-1`, `W-1`, `m-3`), 4 codes "
    "of a letter and digits (`a2`, `B7`, `x12`, `Q3`) before the label, and a number (`2`, `12`) "
    "before it",
    pool=None,
)
@given(
    st.sampled_from(["J-1", "K-1", "W-1", "m-3"]),
    st.sampled_from(["a2", "B7", "x12", "Q3"]),
    st.sampled_from(["2", "12"]),
)
def test_a_code_before_a_unit_exponent_label_never_lends_it_its_digits(label, code, number):
    """A text test of a label that ends in a unit with its exponent (`J-1`) passes the page that
    writes a code of a letter and digits (`a2`, `B7`) before it, as it passes the page without the
    code; with a plain number before it (`2 J-1`) the two are one quantity and the label alone is
    not found. [M507]
    Why it matters for a score: `a2` is one token (law `field_number`); its digits are no number
    of a quantity."""
    claim = text_claims.Present(text_claims.Text(label, 0))
    assert passes(claim, f"<p>{label}</p>")
    assert passes(claim, f"<p>{code} {label}</p>"), code
    # Expected-flip: decision (a): the letter run is part of the quantity `2 J-1`, a window of letters inside
    # a quantity is found like `kg` in `5 kg` (M507 retired with the unit dictionary)
    assert passes(claim, f"<p>{number} {label}</p>"), number
    assert not passes(text_claims.Present(text_claims.Text("-1", 0)), f"<p>{number} {label}</p>"), number


# ------------------------------------------------------------------------------ M508 to M509: a row
# group written as a row of its own

GROUPS = ["SERVICE NOT INCLUDED OVER 400 AMPS", "Residential", "Fees for new dwellings"]
LABEL_ROWS = [
    "<tr><td colspan=3>{g}</td></tr>",
    "<tr><td colspan='3'><b>{g}</b></td></tr>",
    "<tr><td>{g}</td><td></td><td></td></tr>",
]


def grouped(group: str, label_row: str, rows: int, other: str | None = None) -> str:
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


@relation(
    HOLDS,
    domain="3 group labels, 3 ways to write the label row (one cell across the table, bold or not, or "
    "the label alone in its row), 1 to 6 rows of data under it; the cell of any of the rows",
    pool=None,
)
@given(st.sampled_from(GROUPS), st.sampled_from(LABEL_ROWS), st.integers(1, 6), st.data())
def test_a_group_written_as_a_row_of_its_own_is_the_row_group_of_the_rows_below_it(
    group, label_row, rows, data
):
    """A `table_cell` test whose row group is the label of a row of its own over the rows it groups
    (a cell across the table, bold or not, or the only text of its row) passes on any cell of those
    rows. [M508]
    Why it matters for a score: a printed table sets a group label on a line above its rows; a
    model that writes it that way has written the row group."""
    i = data.draw(st.integers(0, rows - 1))
    test = table_cells.TableCell(f"${100 + i}", {}, 0, (), None, (group,), {})
    assert passes(test, grouped(group, label_row, rows)), (group, label_row, i)


@relation(
    HOLDS,
    domain="the groups and label rows of M508; the label changed, the cell above the label row, the cell "
    "under a second group row",
    pool=None,
)
@given(st.sampled_from(GROUPS), st.sampled_from(LABEL_ROWS), st.integers(1, 6))
def test_a_row_group_written_as_a_row_groups_only_the_rows_below_it(group, label_row, rows):
    """The `table_cell` test of M508 fails when its label differs by a word, when its cell lies
    above the label row, and when a second group row lies between the label row and its cell. [M509]
    Why it matters for a score: the label groups the rows under it, up to the next group; it is
    not a free tag of the table."""
    test = table_cells.TableCell("$100", {}, 0, (), None, (group,), {})
    wrong = table_cells.TableCell("$100", {}, 0, (), None, (group + " plus",), {})
    assert passes(test, grouped(group, label_row, rows))
    assert not passes(wrong, grouped(group, label_row, rows))
    above = grouped(group, label_row, rows).replace(
        "<tr><td>Code</td><td>Description</td><td>Fee</td></tr>",
        "<tr><td>Above</td><td>aa</td><td>$100</td></tr>",
    )
    assert not passes(table_cells.TableCell("$100", {"left": "Above"}, 0, (), None, (group,), {}), above)
    assert not passes(
        table_cells.TableCell("$999", {}, 0, (), None, (group,), {}),
        grouped(group, label_row, rows, other="Another group"),
    )


# ------------------------------------------------------------------------------ M510: a gold of
# only dots is a blank region


@relation(
    HOLDS,
    domain="4 golds of only dots (`.`, `·`, `…`, `....`), 4 pages for the region (nothing, a dot, a run "
    "of dots, a word), 3 layouts",
    pool=None,
)
@given(
    st.sampled_from([".", "·", "…", "...."]),
    st.sampled_from(["", ".", "· ·", "........"]),
    st.sampled_from(["paragraph", "inline", "cell"]),
)
def test_a_verbatim_gold_of_only_dots_is_the_blank_region(gold, page, layout):
    """A verbatim test between two anchors whose content is only dots passes the region that holds
    nothing or only dots, and fails the region that holds a word. [M510]
    Why it matters for a score: dots are blank on the page's side (space_charged); a gold of only
    dots reads the same, so a blank region and a dot region agree."""
    start, end = "§ region start §", "§ region end §"
    layouts = {
        "paragraph": "<p>{s}</p><p>{x}</p><p>{e}</p>",
        "inline": "<p>{s} {x} {e}</p>",
        "cell": "<p>{s}</p><table><tr><td>{x}</td></tr></table><p>{e}</p>",
    }
    test = verbatim.Verbatim(start, end, gold, 0)
    assert passes(test, layouts[layout].format(s=start, x=page, e=end)), (gold, page, layout)
    assert not passes(test, layouts[layout].format(s=start, x="word", e=end)), (gold, layout)


# ------------------------------------------------------------------------------ M511: a sign leaves
# a unit's case rule as it is


@relation(
    HOLDS,
    domain="6 units (two whose case fold has one member, `ppm` and `kg`... and others with several: `nm`, "
    "`mg`), 4 signs (`-`, `+`, `\u00b1`, `\u2212`), the unit written as the gold has it, in capitals "
    "or with its first letter capital, a number of 1 to 3 digits, a digit changed",
    pool=None,
)
@given(
    st.sampled_from(["ppm", "nm", "ms", "kg", "mg", "Hz"]),
    st.sampled_from(["-", "+", "\u00b1", "\u2212"]),
    st.integers(1, 999),
    st.sampled_from([str.upper, str.capitalize, lambda u: u]),
    st.booleans(),
)
def test_a_sign_before_a_number_does_not_change_how_its_unit_reads_in_another_case(
    unit, sign, number, case, flip
):
    """A text test of `<sign><number><unit>` (the unit glued) gets the verdict on the page that
    writes the unit in another case that the same test without the sign gets, and fails when a digit
    changes, whichever of the two is the gold and the page. [M511]
    Why it matters for a score: `-5ppm` and `5ppm` are quantities with a unit alike (chain.md,
    "Units are exact, letter by letter"); a sign is no reason for the letters to be read
    otherwise."""
    gold, page = (f"x {number}{unit}", f"x {number}{case(unit)}")
    if flip:
        gold, page = page, gold
    signed = (gold.replace("x ", f"x {sign}", 1), page.replace("x ", f"x {sign}", 1))
    assert passes(text_claims.Present(text_claims.Text(signed[0], 0)), f"<p>{signed[1]}</p>") == passes(
        text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page}</p>"
    ), (signed, gold, page)
    other = signed[1].replace(str(number), str(number + 1), 1)
    assert not passes(text_claims.Present(text_claims.Text(signed[0], 0)), f"<p>{other}</p>"), (signed, other)


# ------------------------------------------------------------------------------ M512: one symbol
# glyph is a whole absent claim


@relation(
    HOLDS,
    domain="6 symbol glyphs (checkboxes, ticks, a cross), the page without the glyph, with "
    "it as a character, "
    "as a decimal or hex entity, in a cell, 4 other short texts the loader refuses",
    pool=None,
)
@given(st.sampled_from(["☐", "☒", "☑", "✓", "✗", "□"]), st.sampled_from(["char", "dec", "hex", "cell"]))
def test_an_absent_claim_of_one_symbol_glyph_fails_where_the_page_writes_it(glyph, how):
    """A present test with absent of one symbol glyph (no letter, no digit) is accepted without the
    floor of words or characters, passes an output that does not write the glyph, and fails one that
    writes it as the character, as an entity or in a cell; one letter, a digit or two glyphs still
    fail the loader's floor. [M512]
    Why it matters for a score: a checkbox is a claim of one character; the floor of words or
    characters is for text that names a reading with letters or digits (present-absent.md)."""
    test = _tests._absent("w", {"content": {"text": glyph, "max_diffs": 0}}, {"absent": True})
    written = {"char": glyph, "dec": f"&#{ord(glyph)};", "hex": f"&#x{ord(glyph):x};", "cell": glyph}[how]
    page = (
        f"<table><tr><td>{written}</td></tr></table>" if how == "cell" else f"<p>{written} Pay by cheque</p>"
    )
    assert not passes(test, page), (glyph, how)
    assert passes(test, "<p>Pay by cheque</p>"), glyph
    for short in ("a", "5", glyph + glyph, "ab"):
        try:
            _tests._absent("w", {"content": {"text": short, "max_diffs": 0}}, {"absent": True})
        except ValueError:
            continue
        raise AssertionError(f"{short!r} accepted as an absent claim")


# ------------------------------------------------------------------------------ M513: an anchor may
# stand in a text group of a math span


@relation(
    HOLDS,
    domain="6 formatting commands (none, `\\underline`, `\\textbf`, `\\emph`, `\\mathrm`, `\\boxed`) "
    "around a `\\text` group, the end anchor in the group or after the span, the region's words "
    "right or wrong",
    pool=None,
)
@given(
    st.sampled_from(["", "\\underline", "\\textbf", "\\emph", "\\mathrm", "\\boxed"]),
    st.booleans(),
    st.booleans(),
)
def test_a_verbatim_end_anchor_inside_a_text_group_of_a_math_span_closes_the_region(
    command, anchor_inside, right
):
    """A verbatim test whose end anchor is written inside the `\\text` group of a `$...$` span
    passes when the region before it holds the gold's words and fails when it does not, as when the
    anchor is written after the span. [M513]
    Why it matters for a score: the content of a text group is words (law
    `text_groups_are_prose`); an anchor in it is as findable as one after it."""
    words = "alpha beta" if right else "alpha gamma"
    group = "\\text{" + (words + " (section 3)." if anchor_inside else words) + "}"
    span = "$ " + (command + "{" + group + "}" if command else group) + " $"
    page = f"<p>Adds a {span}{'' if anchor_inside else ' (section 3).'}</p>"
    test = verbatim.Verbatim("Adds a", "(section 3).", "alpha beta", 0)
    assert passes(test, page) == right, (page, right)


# ------------------------------------------------------------------------------ M514: the target
# schema reads as the older form


def _t(kind, args, settings=None, output="html"):
    return {
        "id": "a",
        "test_type": kind,
        "output_type": output,
        "derivation": "authored",
        "tags": ["Latn", "eng"],
        "args": args,
        "settings": settings or {},
    }


_TX = {"text": "Johnathan Quincy Smithers", "max_diffs": 2}
_LB = {"text": "Name:", "max_diffs": 0}
_SPAN = {"text": "Total due", "max_diffs": 0}
PAIRS = {
    "absent": (_t("absent", {"content": _TX}), _t("present", {"content": _TX}, {"absent": True})),
    "blank_field": (
        _t("blank_field", {"label": _LB}),
        _t("present", {"content": _LB}, {"blank_after": True}),
    ),
    "count": (
        _t("repeat", {"content": _LB, "count": {"value": 3}}),
        _t("repeat", {"content": _LB}, {"expected_count": 3}),
    ),
    "page_near_empty": (
        _t("page_near_empty", {"max": {"value": 20}}),
        _t("page_near_empty", {}, {"max_chars": 20}),
    ),
    "max_tables": (_t("max_tables", {"max": {"value": 2}}), _t("max_tables", {}, {"max_tables": 2})),
    "empty_cell_ratio": (
        _t("empty_cell_ratio", {"max": {"value": 0.5}}),
        _t("empty_cell_ratio", {}, {"max_empty_cell_ratio": 0.5}),
    ),
    "min_alt_images": (_t("min_alt_images", {"min": {"value": 1}}), _t("min_alt_images", {}, {"min": 1})),
    "layout_absent": (
        _t("layout_absent", {"kinds": {"value": ["table"]}}, output="blocks"),
        _t("layout_absent", {}, {"kinds": ["table"]}, output="blocks"),
    ),
    "format_marks": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True}}}),
        _t("format", {"span": _SPAN}, {"marks": ["bold"]}),
    ),
    "format_forbidden": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"italic": False}}}),
        _t("format", {"span": _SPAN}, {"absent": ["italic"]}),
    ),
    "format_mixed": (
        _t("format", {"span": {"text": "Total due"}, "marks": {"value": {"bold": True, "italic": False}}}),
        _t("format", {"span": _SPAN}, {"marks": ["bold"], "absent": ["italic"]}),
    ),
}


@relation(
    HOLDS,
    domain="10 test forms of the target schema (absent, blank_field, repeat count, page_near_empty, "
    "max_tables, "
    "empty_cell_ratio, min_alt_images, layout_absent, format marks and forbidden), each against "
    "its older form",
    pool=None,
)
@given(st.sampled_from(sorted(PAIRS)))
def test_a_test_in_the_target_schema_has_the_parameters_of_its_older_form(name):
    """A test written in the target schema (its own test type, thresholds and marks as args, no
    budget where the type has none) has the parameters the same test has in the older form, and only
    the older form is a `legacy-form` hit of the gold lint. [M514]
    Why it matters for a score: the schema changes how a gold says a claim, never what the claim
    is (building-tests.md, "Test schema")."""
    new, old = (_tests.parse("p", {"tests": [x]})[0] for x in PAIRS[name])
    assert new.params == old.params, name
    page = SimpleNamespace(page_id="p", suite="synth_exact")
    # (the budget rule is another relation's: these forms carry whatever budget the older form had)
    assert not [h for h in lint.lint([page], [new], strict=True) if h.rule != "budget-rule"], name
    assert {h.rule for h in lint.lint([page], [old], strict=True)} - {"budget-rule"} == {"legacy-form"}, name
    # a repeat of count 0 is no form of the target schema: an absence is an `absent` test
    zero = _t("repeat", {"content": _LB, "count": {"value": 0}})
    try:
        _tests.parse("p", {"tests": [zero]})
    except ValueError:
        return
    raise AssertionError("count 0 accepted")


# ------------------------------------------------------------------------------ M522:
# no_invented_text passes an output with no letter


@relation(
    HOLDS,
    domain="3 outputs with no letter (nothing, white space, an image alone), a few words of the page, "
    "the page, the page with an invented sentence",
    pool=None,
)
@given(st.sampled_from(["", "   ", "<p></p><br>", "<img src='a.png' alt='alpha'>"]))
def test_no_invented_text_passes_an_output_with_no_letter_and_still_fails_a_short_or_invented_one(silent):
    """`no_invented_text` passes an output with no letter, on a blank page or not; it still fails an
    output with some letters but under a quarter of the page's, and one that holds an invented
    40-letter run, and passes the page itself. [M522]
    Why it matters for a score: nothing written is nothing invented (README, "Empty output"); a
    few words are not a reading to check."""
    page = (
        "The committee met on Monday to review the budget and the plans for the new library downtown, "
        "and it adjourned late."
    )
    test = _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "no_invented_text",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": page}, "extra": []},
                    "settings": {},
                }
            ]
        },
    )[0].params
    assert runners.run("no_invented_text", test, views.html(silent))[0]
    assert not runners.run("no_invented_text", test, views.html("<p>The committee met.</p>"))[0]
    assert runners.run("no_invented_text", test, views.html(f"<p>{page}</p>"))[0]
    assert not runners.run(
        "no_invented_text",
        test,
        views.html(
            f"<p>{page}</p><p>Quarterly figures for the northern district show steady growth in tourism.</p>"
        ),
    )[0]


# ------------------------------------------------------------------------------ M525: format's
# marks are one dict

_FM = {"bold": True, "italic": False}


@relation(
    HOLDS,
    domain="a span in 5 pages (bold only, bold and italic, italic only, plain beside a bold word, neither), "
    "marks as one dict {mark: true|false} of 3 shapes (true only, false only, both), and the 2 "
    "earlier list forms",
    pool=None,
)
@given(
    st.sampled_from(
        [
            "<b>Total due</b>",
            "<b><i>Total due</i></b>",
            "<i>Total due</i>",
            "Total due <b>x</b>",
            "<u>Total due</u> <b>x</b>",
        ]
    ),
    st.sampled_from([{"bold": True}, {"italic": False}, _FM]),
)
def test_format_marks_in_one_dict_pass_when_every_true_mark_is_on_the_span_and_every_false_mark_off_it(
    page, marks
):
    """A format test whose `marks` is `{mark: true|false}` passes exactly when every true mark is on
    the span (and none spills onto its neighbours) and every false mark is off it, on an output that
    shows some mark; its earlier forms, a `forbidden` arg and a `marks` list, load to the same
    parameters and are `legacy-form` hits. [M525]
    Why it matters for a score: one claim, one form (format.md); a mixed test is the two claims at once."""
    ctx = {"span": {"text": "Total due"}}
    new = _tests.parse("p", {"tests": [_t("format", {**ctx, "marks": {"value": marks}})]})[0]
    on = [k for k, v in marks.items() if v]
    off = [k for k, v in marks.items() if not v]
    old = _tests.parse(
        "p",
        {
            "tests": [
                _t(
                    "format",
                    {"span": _SPAN},
                    {**({"marks": on} if on else {}), **({"absent": off} if off else {})},
                )
            ]
        },
    )[0]
    assert new.params == old.params
    pg = SimpleNamespace(page_id="p", suite="synth_exact")
    assert not lint.lint([pg], [new], strict=True) and {
        h.rule for h in lint.lint([pg], [old], strict=True)
    } == {"legacy-form"}
    got = runners.run("format", new.params, views.html(f"<p>{page}</p>"))[0]
    carried = {
        "<b>Total due</b>": {"bold"},
        "<b><i>Total due</i></b>": {"bold", "italic"},
        "<i>Total due</i>": {"italic"},
        "Total due <b>x</b>": set(),
        "<u>Total due</u> <b>x</b>": {"underline"},
    }[page]
    assert got == (all(m in carried for m in on) and not any(m in carried for m in off)), (page, marks)
    if on:  # the first target form, a list of marks, and `forbidden` are still read, and refused by the gate
        lst = _tests.parse("p", {"tests": [_t("format", {**ctx, "marks": {"value": on}})]})[0]
        assert lst.params.marks == tuple(on) and {h.rule for h in lint.lint([pg], [lst], strict=True)} == {
            "legacy-form"
        }
    if off:
        fb = _tests.parse("p", {"tests": [_t("format", {**ctx, "forbidden": {"value": off}})]})[0]
        assert fb.params.absent == tuple(off) and {h.rule for h in lint.lint([pg], [fb], strict=True)} == {
            "legacy-form"
        }


# ------------------------------------------------------------------------------ M800: format reads
# what present reads

# a display formula, then an italic stretch with maths in it (from a real page): the two readers
# hold the formulas
# differently (the chain what they render, the marks reader the LaTeX they are written in)
_MATHY = (
    "<p><b>Lemma 3.4.2.</b> <i>Let <math>\\mathbf{m} = \\mathbf{m}_1 + \\dots + \\mathbf{m}_k "
    "\\in \\mathcal{Mult}_{R, \\square}</math> as above. Then</i></p>"
    '<p><math display="block">\\mathcal{W}(\\mathcal{S}_{gen}(\\mathbf{m})) \\cong '
    "\\mathcal{S}_{gen}(\\mathbf{m}_1) "
    "\\times \\dots \\times \\mathcal{S}_{gen}(\\mathbf{m}_k)</math></p>"
    "<p><i>and hence for <math>\\mathbf{m}' \\in \\mathcal{Mult}_{R, \\square}</math> a second "
    "multisegment</i></p>"
)
_FORMAT_PAGES = [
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
    ("across-math", None, "a second multisegment", None, ("italic",), (), _MATHY, True),
    ("across-math-absent", None, "a second multisegment", None, (), ("italic",), _MATHY, False),
]


@relation(
    HOLDS,
    domain="12 pages: a typed caret exponent, a raised tag and a raised glyph as `sup` (and a plain digit "
    "not), an all-caps span in capitals or not, a context with edge symbols placed where it is "
    "written, a span after 6 maths spans",
)
@given(st.sampled_from(_FORMAT_PAGES))
def test_format_reads_a_caret_a_case_edge_symbols_and_a_math_stretch_as_present_does(row):
    """`format` reads a typed caret exponent as a raised run (as `<sup>` and a Unicode superscript
    are), finds an all-caps span in another case (case folds at Words), places a context with edge
    symbols (`-distinguishing)`) where the page writes them, and keeps its place after a stretch the
    two readers hold differently (maths). [M800]
    Why it matters for a score: the one reading of the page (reader.md, law
    `caret-is-superscript`; present's case fold, one place for a context); a format test that
    places its span elsewhere than present does passes or fails the wrong text."""
    from omni_parse_bench.scorers.unit_tests import layout_format

    name, before, span, after, on, off, page, expected = row
    got = layout_format.format_mark(layout_format.Format(before, span, after, 0, on, off), views.html(page))[
        0
    ]
    assert got is expected, (name, got)


# (name, before, span, after, page, format passes): the span of a format test is a claim, read as
# `present` reads a
# text with its word edges relaxed (the span may start or end inside a word of the page); the
# context only locates it
_SPAN_CLAIMS = [
    ("sign", "x ", "-5", None, "<p>x <b>5</b></p>", False),
    ("sign-kept", "x ", "-5", None, "<p>x <b>-5</b></p>", True),
    ("separator", None, "1,240", " total", "<p><b>1240</b> total</p>", False),
    ("separator-kept", None, "1,240", " total", "<p><b>1,240</b> total</p>", True),
    ("currency", "cost ", "$677", None, "<p>cost <b>677</b></p>", False),
    ("blank-between-digits", "code ", "10 20", " ok", "<p>code <b>1020</b> ok</p>", False),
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


@relation(
    HOLDS,
    domain="16 spans (a sign, a separator, a currency sign, a blank between digits, a footnote dagger, "
    "kaf and keheh, a maths span, an edge inside a word, a footnote mark or a struck run inside "
    "or after the span) x the page that keeps or changes them",
    pool=None,
)
@given(st.sampled_from(_SPAN_CLAIMS))
def test_format_passes_only_a_span_whose_text_is_found_with_word_edges_relaxed(row):
    """`format` passes a span only when the span's own text is found on the page as `present` reads
    a text with its word edges relaxed and nothing else: a sign, a digit separator, a currency sign,
    a blank between digits and a footnote dagger of the span must be on the page as written (a mark
    inside the span, a struck run, `ک` for `ك` need not); the context before and after only locates
    it. [M801]
    Why it matters for a score: a format test is a claim about its span's text; a page that
    writes `1240` for `1,240` or `us` for `US` must not carry the mark for the span."""
    from omni_parse_bench import chain
    from omni_parse_bench.scorers.unit_tests import layout_format, text_claims

    name, before, span, after, page, expected = row
    kind = "italic" if "<i>" in page else "bold"
    got = layout_format.format_mark(
        layout_format.Format(before, span, after, 0, (kind,), ()), views.html(page)
    )[0]
    assert got is expected, (name, got)
    if got:  # a pass means the span's text is on the page with its word edges relaxed
        toks = chain.tokens_of_output(views.html(page).html)
        gold = chain.tokens_of_gold(span)
        rules = text_claims.claim_rules(span) - layout_format.EDGE_RULES
        assert chain.windows(gold, toks, chain.WORDS, 0, rules=rules) or name == "math-in-span", name
