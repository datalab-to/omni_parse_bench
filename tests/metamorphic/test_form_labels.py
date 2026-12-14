"""Relations of the blank-field test (`present` with `blank_after`) on how a form prints its labels:
a symbol printed on the
line (M390, M391) and paragraphs in one cell (M392, M393)."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests.text_claims import Present, Text
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat

NAMES = ["Code postal", "Commune", "Ville", "Pays", "Motif", "Usage", "Adresse", "Telephone"]
VALUES = ["38610", "Gieres", "travaux", "Paris", "0612"]
FILLERS = ["Vu les pieces", "Oui", "Note", "Section 2", "Remplir en majuscules"]
SYMBOLS = ["*", "**"]


def blank(label: str, stops: list[str]) -> Present:
    return Present(Text(label, 0), True, None, tuple(Text(s, 0) for s in stops))


@relation(
    HOLDS,
    domain="2 field names out of 8, a `*` or `**` after each stop, in the page and the gold, the page "
    "only, or neither (not the gold only)",
    pool=None,
)
@given(
    st.permutations(NAMES).map(lambda p: p[:3]),
    st.sampled_from(SYMBOLS),
    st.booleans(),
    st.booleans(),
    st.sampled_from(VALUES),
)
def test_a_symbol_printed_after_a_stop_reads_the_same_on_both_sides(names, sym, gold_star, page_star, value):
    """A blank-field test's verdict does not depend on whether the gold's stops and the page's
    labels both write a symbol
    (`*`) after the field name, the page only, or neither: a page whose next field is `Code postal*
    : 38610` passes a field
    left blank above it, whichever way the stop is written. [M390]
    Why it matters for a score: a form marks required fields with `*`; the page copies it, the
    gold may or may not."""
    label, stop, other = names
    if gold_star and not page_star:
        return  # a stop the gold writes with a symbol the page does not print is another text
    mark = sym if page_star else ""
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : ____________</p><p>{stop}{mark} : {value} {other}{mark} : {value}</p>"
    assert passes(blank(label + " :", stops), page), (stops, page)


@relation(
    HOLDS,
    domain="2 field names out of 8 with a `*` after each, a value written after the field's own label",
    pool=None,
)
@given(
    st.permutations(NAMES).map(lambda p: p[:3]),
    st.sampled_from(SYMBOLS),
    st.booleans(),
    st.sampled_from(VALUES),
)
def test_a_value_after_the_label_still_fails_whatever_the_symbols(names, sym, gold_star, value):
    """The same test fails when the field's own label is followed by a value, however the stops are
    written. [M391]
    Why it matters for a score: reading `*` as part of the text must not make a filled field read as blank."""
    label, stop, other = names
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : {value}</p><p>{stop}{sym} : x {other}{sym} : y</p>"
    assert not passes(blank(label + " :", stops), page), (stops, page)


def cell(*paragraphs: str) -> str:
    return "<table><tr><td>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</td></tr></table>"


def flat(*paragraphs: str) -> str:
    return "".join(f"<p>{p}</p>" for p in paragraphs)


@relation(
    HOLDS,
    domain="0-2 filler paragraphs before and after a label paragraph, with a blank or filled field, in "
    "one cell or not",
    pool=None,
)
@given(
    st.lists(st.sampled_from(FILLERS), max_size=2),
    st.lists(st.sampled_from(FILLERS), max_size=2),
    st.sampled_from(["", "____", "travaux"]),
)
def test_paragraphs_in_a_cell_judge_a_label_as_the_same_paragraphs_outside_one(before, after, value):
    """A blank-field test over a label that is its own paragraph gives the same verdict whether its
    paragraphs stand in
    one table cell or outside a table, whatever the paragraphs before it and the value after it. [M392]
    Why it matters for a score: a form cell with several lines is one cell of the table, not one
    line of text."""
    test = blank("Motif :", ["Usage :"])
    paras = [*before, "Motif :" + (f" {value}" if value else ""), *after, "Usage : x"]
    assert passes(test, flat(*paras)) == passes(test, cell(*paras)), paras


@relation(
    HOLDS,
    domain="a label paragraph with a filler paragraph before it in a cell, and a value in the label's "
    "own paragraph or the next one",
    pool=None,
)
@given(st.sampled_from(FILLERS), st.sampled_from(VALUES), st.booleans())
def test_a_value_in_the_cell_after_the_label_still_fails(filler, value, own_line):
    """The same test fails when a value follows the label on its own line or in the next paragraph
    of its cell. [M393]
    Why it matters for a score: separate lines must not hide a value the output invented."""
    test = blank("Motif :", ["Usage :"])
    paras = [filler, f"Motif : {value}", "Usage : x"] if own_line else [filler, "Motif :", value, "Usage : x"]
    assert not passes(test, cell(*paras)), paras


# ---------------------------------------------------------------------------------- fill runs in the gold


PAIRS = [("Code Postal", "Commune :"), ("Nom", "Prenom :"), ("Date", "Lieu :"), ("Rue", "Ville :")]
RUNS = st.integers(3, 20).map(lambda n: "_" * n)


def copies(gold: str, page: str) -> int:
    v = views.html(page)
    found = [k for k in range(8) if repeat.repeat(repeat.Repeat(Text(gold, 0), k), v)[0]]
    assert len(found) == 1, (gold, page, found)
    return found[0]


@relation(
    HOLDS,
    domain="4 label pairs, a fill run of 3-20 underscores between them in the gold, the page, both or "
    "neither; present and repeat",
    pool=None,
)
@given(st.sampled_from(PAIRS), RUNS, RUNS, st.booleans(), st.booleans())
def test_a_fill_run_between_words_changes_no_verdict_on_either_side(
    pair, gold_run, page_run, gold_has, page_has
):
    """A blank-line fill (three or more underscores between two words) written or left out of the
    gold, and written or left
    out of the page, never changes whether the gold is present or how many copies of it the page holds. [M394]
    Why it matters for a score: the fill is the form's line to write on, not text a system must
    copy or may not."""
    a, b = pair
    gold = f"{a} {gold_run} {b}" if gold_has else f"{a} {b}"
    plain = f"{a} {b}"
    page = (
        "".join(f"<p>{a} {page_run} {b}</p>" if i == 1 else f"<p>{plain}</p>" for i in range(3))
        if page_has
        else "".join(f"<p>{plain}</p>" for _ in range(3))
    )
    assert passes(Present(Text(gold, 0)), page)
    assert copies(gold, f"<p>{a} {page_run} {b}</p><p>{plain}</p><p>{a} {gold_run} {b}</p>") == 3


@relation(
    HOLDS,
    domain="4 words, 3-20 underscores glued to a letter on one side, in the gold; a page that writes "
    "them or not",
    pool=None,
)
@given(st.sampled_from(["token", "field", "name", "init"]), RUNS)
def test_underscores_that_touch_a_letter_are_still_text(word, run):
    """Underscores glued to a word (`token____`) are text of the gold, not a fill: a page without
    them does not hold the gold,
    and a page with them does. [M395]
    Why it matters for a score: an identifier with underscores is a value; only a free-standing
    run is a fill."""
    gold = f"see {word}{run} here"
    assert passes(Present(Text(gold, 0)), f"<p>see {word}{run} here</p>")
    assert not passes(Present(Text(gold, 0)), f"<p>see {word} here</p>")


# ------------------------------------------------------------------ neighbour cells and field
# numbers (items 9, 13)

NUMBERS = st.sampled_from(["", "9 ", "9B. ", "12. ", "104 ", "3a "])
TAILS = st.sampled_from(["", " Barnaby Thorne", " (708) 330 1234", " 02/06/2003", " QE 53"])


def two(a: str, b: str, *rest: str) -> str:
    return (
        "<table><tr><td>"
        + a
        + "</td><td>"
        + b
        + "</td></tr>"
        + "".join(f"<tr><td>{x}</td><td></td></tr>" for x in rest)
        + "</table>"
    )


@relation(
    HOLDS,
    domain="a label, a cell right of it or below it that begins with another field's label (with or without "
    "a field number), 5 texts after that label",
    pool=None,
)
@given(NUMBERS, TAILS, st.booleans())
def test_a_neighbour_that_begins_with_another_label_never_changes_the_verdict(number, tail, right):
    """A blank-field test passes whatever text follows another field's label at the start of the
    cell right of the label or
    below it, with or without a field number before that label. [M396]
    Why it matters for a score: that text is the other field's value, which the other field's own
    test judges."""
    test = blank("NAME (print)", ["SIGNATURE", "INSPECTOR ID NO."])
    other = f"{number}SIGNATURE{tail}"
    page = two("NAME (print)", other) if right else two("NAME (print)", "", other)
    assert passes(test, page), page


@relation(
    HOLDS,
    domain="a label, a value cell right of it or below it that does not begin with a field's label, 5 values",
    pool=None,
)
@given(st.sampled_from(VALUES), st.booleans())
def test_a_value_cell_that_begins_with_no_label_still_fails(value, right):
    """The same test fails when the cell right of the label, or below it, holds a value that does
    not begin with another
    field's label (a label written inside the value does not make it one). [M397]
    Why it matters for a score: only a cell that begins with a label is another field."""
    test = blank("NAME (print)", ["SIGNATURE", "INSPECTOR ID NO."])
    page = two("NAME (print)", value) if right else two("NAME (print)", "", f"{value} SIGNATURE")
    assert not passes(test, page), page


@relation(
    HOLDS,
    domain="a label, a cell left of it that is empty or holds one of 5 values, and text after the table",
    pool=None,
)
@given(st.sampled_from(["", *VALUES]), st.sampled_from(["", "<p>license fees - submit payment</p>"]))
def test_a_cell_left_of_the_label_and_the_text_after_a_row_end_label_are_never_its_value(left, after):
    """A label that ends its row in a table of several columns is blank when no value stands in the
    cell below it, whatever
    stands in the cell to its left and whatever the text after the table. [M398]
    Why it matters for a score: a form reads left to right, and a row's label is not filled by
    the text that follows."""
    test = blank("Federal Tax ID:", ["Name of Legal Entity:"])
    page = (
        f"<table><tr><td>Name of Legal Entity:</td><td>{left}</td><td>Federal Tax ID:</td>"
        f"</tr></table>{after}"
    )
    assert passes(test, page), page
    below = (
        f"<table><tr><td>Name of Legal Entity:</td><td></td><td>Federal Tax ID:</td></tr>"
        f"<tr><td></td><td></td><td>{left or 'x'}</td></tr></table>"
    )
    assert not passes(test, below), below


@relation(
    HOLDS,
    domain="a label cell with no field number or one of 5 numbers before it, blank or with a value after",
    pool=None,
)
@given(NUMBERS, st.sampled_from(["", "____", "travaux"]))
def test_a_field_number_before_the_label_never_changes_the_verdict(number, value):
    """A field number (digits, an optional letter and `.`) before the label at the start of its cell
    changes no verdict, and a
    value after the label still fails. [M399]
    Why it matters for a score: forms number their fields; the number is not a value of the field."""
    test = blank("CITY", ["PHONE"])
    page = f"<table><tr><td>{number}CITY{(' ' + value) if value else ''}</td><td></td></tr></table>"
    assert passes(test, page) == (value != "travaux"), page
