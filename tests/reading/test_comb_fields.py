"""Comb fields (D8, D2; comb_runs) and segmented fields (`present-text.md` Blank fields)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, schema, table_cells, text_claims
from omni_parse_bench.scorers.unit_tests import tests as gold

LABEL = "Date de réception :"
STOPS = ["Nom :", "Lieu :"]


def text(s: str) -> dict:
    return {"text": s, "max_diffs": 0}


def blank(page: str, stops=STOPS) -> bool:
    a = {"label": text(LABEL), "stops": [text(s) for s in stops]}
    t = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "blank_field",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": a,
                    "settings": {},
                }
            ]
        },
    )
    return score({"html": page}, t)[0].result == "pass"


# ------------------------------------------------------------------------------------------ rule 1:
# blank combs

BLANK_COMBS = [
    "| | | | |",
    "|||||",
    "☐☐☐☐",
    "☐ ☐ ☐ ☐",
    "□□□□",
    "▢▢▢",
    "◻ ◻ ◻",
    "⬜⬜⬜",
    "[ ][ ][ ]",
    "[ ] [ ] [ ]",
    "____",
    "_ _ _ _",
    "....",
    ". . . .",
    "----",
    "- - - -",
    "| ☐ | ☐ | ☐ |",
    "☐|☐|☐",
    "[ ]|__|..",
    "|  |  |",
]


@pytest.mark.parametrize("comb", BLANK_COMBS)
def test_a_blank_comb_after_the_label_is_nothing(comb):
    assert blank(f"<p>{LABEL} {comb}</p><p>Nom : Ann</p>"), comb
    assert blank(f"<p>{LABEL} {comb}</p>"), comb


def test_empty_cells_after_the_label_are_nothing():
    assert blank(f"<table><tr><td>{LABEL}</td><td></td><td></td><td></td></tr></table>")
    assert blank(f"<table><tr><td>{LABEL}</td><td>|</td><td>☐</td><td>[ ]</td></tr></table>")
    assert blank(f"<table><tr><td>{LABEL}</td><td> </td><td>__</td></tr></table>")
    assert blank(f"<table><tr><td>{LABEL} | | |</td><td></td></tr></table>")


@pytest.mark.parametrize(
    "value", ["1", "A", "☑", "☒", "✓", "✗", "x", "| 1 | |", "☐ ☒ ☐", "[ ] 5 [ ]", "|a|", "---- N/A", "✔", "✘"]
)
def test_a_letter_digit_or_checked_box_in_the_comb_still_fails(value):
    assert not blank(f"<p>{LABEL} {value}</p><p>Nom : Ann</p>"), value
    assert not blank(f"<table><tr><td>{LABEL}</td><td>{value}</td></tr></table>"), value


def test_a_bracket_word_stays_a_value_and_a_lone_dash_does_not():
    assert blank(f"<p>{LABEL} -</p>")
    assert not blank(f"<p>{LABEL} [blank]</p>")
    assert not blank(f"<p>{LABEL} N/A</p>")


def test_a_comb_before_the_label_is_nothing_too():
    assert blank(f"<p>| | | {LABEL}</p>")
    # before the label nothing counts, and a lone boxed `3` is no comb (a pair is two tokens): it is a field
    # number at most (present-text.md, "Before the label"), so the field after the label is still blank
    assert blank(f"<p>| 3 | {LABEL}</p>")
    assert not blank(f"<p>| 3 | {LABEL} 7</p>")


def test_a_filled_comb_fails_a_blank_field_however_it_is_spaced():
    for comb in ("1 8 5", "1|8|5", "185", "| 1 | 8 | 5 |"):
        with witness_check(locals()):
            assert not blank(f"<p>{LABEL} {comb}</p>"), comb


# ------------------------------------------------------------------------------------------ rule 2:
# filled combs

DIGITS, SPACED, BARS = "185052505611913", "1 8 5 0 5 2 5 0 5 6 1 1 9 1 3", "|1|8|5|0|5|2|5|0|5|6|1|1|9|1|3|"
SPELLINGS = [
    DIGITS,
    SPACED,
    BARS,
    " | ".join(DIGITS),
    "|".join(DIGITS),
    " |".join(DIGITS),
    "| ".join(DIGITS),
    "| " + " | ".join(DIGITS) + " |",
    "|" + " ".join(DIGITS) + "|",
]


def present(g: str, page: str, k: int = 0) -> bool:
    return text_claims.found(schema.Text(g, k), views.html(page))[0]


@pytest.mark.parametrize("g", SPELLINGS)
@pytest.mark.parametrize("o", SPELLINGS)
def test_a_present_comb_is_its_characters_joined(g, o):
    assert present(g, f"<p>N° {o}</p>"), (g, o)


@pytest.mark.parametrize(
    "g, o",
    [
        ("1 8 5", "1 8 6"),
        ("185", "1 8 6"),
        ("1 8 5", "186"),
        ("1850", "1 8 5"),
        ("ABC", "A B D"),
        ("ABC", "A B"),
        ("1 | 8 | 5", "1|8|6"),
    ],
)
def test_a_changed_character_in_a_comb_still_fails(g, o):
    assert not present(g, f"<p>{o}</p>"), (g, o)


def test_letters_are_a_comb_too():
    # `A 1 B 2` is not here: a spaced letter before a number is part of that quantity (`A 1`, `B 2`: two
    # quantities, case-exact, ), so it is no comb; the page's `A 1 B 2` still reads as `A1B2`
    for g, o in [("N A F", "NAF"), ("NAF", "N A F"), ("A1B2", "A 1 B 2"), ("AB12CD", "A B 1 2 C D")]:
        with witness_check(locals()):
            assert present(g, f"<p>{o}</p>"), (g, o)


def test_the_comb_may_sit_inside_a_longer_line():
    assert present("Numéro 1 8 5 0 5 fin", "<p>Numéro 18505 fin</p>")
    assert present("Numéro 18505 fin", "<p>Numéro 1 8 5 0 5 fin</p>")
    assert present("Numéro 1850 fin", "<p>Numéro |1|8|5|0| fin</p>")


@pytest.mark.parametrize(
    "g, o",
    [
        ("1 132 650", "1132650"),
        ("1132650", "1 132 650"),
        ("10 000", "10000"),
        ("10000", "10 000"),
        ("35 000 €", "35000 €"),
        ("1 85 05", "18505"),
        ("18505", "1 85 05"),
        ("Total Due", "TotalDue"),
        ("a 1 b 22", "a1b22"),
    ],
)
def test_groups_and_words_keep_their_reading(g, o):
    # a 1 to 3 letter run glued to a number is one token with it: no blank is put inside a token, so the
    # spaced claim is never found in the glued page (laws: no edit makes or splits a quantity)
    want = False
    assert present(g, f"<p>{o}</p>") is want, (g, o)


@pytest.mark.parametrize(
    "g, o",
    [
        ("1 2", "12"),
        ("12", "1 2"),
        ("A B", "AB"),
        ("AB", "A B"),  # two boxes: a pair is no comb
        ("1 2 3", "123"),
        ("123", "1 2 3"),
        ("A B C", "ABC"),
        ("ABC", "A B C"),  # and three
        ("1 8 5", "1 8 5 0"),
        ("1 8", "1 8 5"),
        ("A B", "N A B"),
    ],
)
def test_two_boxes_and_three_are_a_comb_in_either_reading(g, o):
    """A run of three or more boxes is read joined and as written, and a claim passes on either; a pair of
    boxes is two tokens and no comb : `12` is not `1 2`, `AB` is not `A B`."""
    pair = len(g.split()) == 2 and len(o.split()) == 1 or len(o.split()) == 2 and len(g.split()) == 1
    assert present(g, f"<p>{o}</p>") is not pair, (g, o)


def test_groups_pass_on_themselves():
    for s in ("1 132 650", "10 000", "35 000 €", "1 85 05", "Total Due"):
        with witness_check(locals()):
            assert present(s, f"<p>{s}</p>"), s


def test_a_comb_beside_a_number_or_a_sign_is_not_a_comb():
    # a digit run that belongs to a longer number, a decimal or a hyphenated code is not cut out of it
    assert not present("12", "<p>1 2 3 4</p>")
    assert not present("1.2.3", "<p>1.2 3 4</p>")


def test_a_comb_is_not_made_of_what_is_not_a_single_character():
    assert present("É É É", "<p>ÉÉÉ</p>")
    assert not present("E E E", "<p>ÉEE</p>")


def test_no_comb_two_digits_wide():
    assert not present("1 2 34", "<p>1234</p>")
    assert not present("12 3 4", "<p>1234</p>")


# the same relation for every text-family test


def test_absent_reads_a_comb_either_way():
    for g, o in [(DIGITS, SPACED), (SPACED, DIGITS), (DIGITS, BARS)]:
        t = schema.Absent(schema.Text(g, 0))
        with witness_check(locals()):
            assert not text_claims.absent(t, views.html(f"<p>No {o} fin</p>"))[0], (g, o)
    t = schema.Absent(schema.Text("185052505611913", 0))
    assert text_claims.absent(t, views.html("<p>No 1 8 5 0 5 2 5 0 5 6 1 1 9 1 4</p>"))[0]


def test_order_reads_a_comb_either_way():
    for g, o in [("1 8 5", "185"), ("185", "1 8 5"), ("1|8|5", "1 8 5")]:
        t = text_claims.Order("Name", g, 0)
        with witness_check(locals()):
            assert text_claims.order(t, views.html(f"<p>Name</p><p>{o}</p>"))[0], (g, o)
        t = text_claims.Order(g, "Name", 0)
        with witness_check(locals()):
            assert text_claims.order(t, views.html(f"<p>{o}</p><p>Name</p>"))[0], (g, o)
    assert not text_claims.order(
        text_claims.Order("Name", "1 8 5", 0), views.html("<p>Name</p><p>1 8 6</p>")
    )[0]


def test_repeat_reads_a_comb_either_way():
    for g, o in [("1 8 5", "185"), ("185", "1 8 5"), ("1|8|5", "1 8 5")]:
        t = repeat.Repeat(schema.Text(g, 0), 2)
        with witness_check(locals()):
            assert repeat.repeat(t, views.html(f"<p>{o}</p><p>No {o}</p>"))[0], (g, o)
    assert not repeat.repeat(repeat.Repeat(schema.Text("1 8 5", 0), 2), views.html("<p>185</p><p>186</p>"))[0]


def test_table_cell_reads_a_comb_either_way():
    for g, o in [("1 8 5 0 5", "18505"), ("18505", "1 8 5 0 5"), ("18505", "|1|8|5|0|5|")]:
        t = table_cells.TableCell(g, {}, 0)
        page = f"<table><tr><th>No</th></tr><tr><td>{o}</td></tr></table>"
        with witness_check(locals()):
            assert table_cells.table_cell(t, views.html(page))[0], (g, o)
    page = "<table><tr><th>No</th></tr><tr><td>1 8 6 0 5</td></tr></table>"
    assert not table_cells.table_cell(table_cells.TableCell("18505", {}, 0), views.html(page))[0]


def test_a_script_without_spaces_is_not_a_comb():
    from omni_parse_bench.reading.reader.combs import join_combs

    for s in ("5 V 和", "你 好 吗", "ก ข ค", "한 글 자"):
        with witness_check(locals()):
            assert join_combs(s) == s, s
    # spaced digit or capital combs stay spaced in join_combs (the match reads them as combs); only barred or
    # segmented fields join
    assert join_combs("1 2 3 4") == "1 2 3 4" and join_combs("A B C") == "A B C"
    assert join_combs("1|2|3|4") == "1234" and join_combs("12 / 03 / 1980") == "12/03/1980"
    # lower-case single letters are words, not boxes
    assert join_combs("a b c d") == "a b c d" and join_combs("x 2 y") == "x 2 y"


# ------------------------------------------------------------------------------------ segmented fields (A)

SEGMENTED = [
    ("12 / 03 / 1980", "12/03/1980"),
    ("1 2 / 0 3 / 1 9 8 0", "12/03/1980"),
    ("1 2 / 0 3 / 1980", "12/03/1980"),
    ("(5 5 5) 1 2 3 - 4 5 6 7", "(555) 123-4567"),
    ("( 5 5 5 ) 1 2 3 - 4 5 6 7", "(555) 123-4567"),
    ("35 , 000", "35,000"),
    ("1 250 , 00", "1 250,00"),
    ("1 2 , 5 0", "12,50"),
    ("1 . 2 5", "1.25"),
]


@pytest.mark.parametrize("a, b", SEGMENTED)
def test_a_printed_separator_takes_the_spaces_round_it_in_both_directions(a, b):
    assert present(a, f"<p>No {b} fin</p>"), (a, b)
    assert present(b, f"<p>No {a} fin</p>"), (b, a)
    assert present(a, f"<p>No {a} fin</p>")
    assert not present(a, f"<p>No {b[:-1]}9 fin</p>"), (a, b)


@pytest.mark.parametrize(
    "g, o",
    [
        ("1, 2, 3", "1,2,3"),
        ("1,2,3", "1, 2, 3"),
        ("1 250", "1250"),
        ("1 250,00", "1250,00"),
        ("page 3, 4", "page 3,4"),
        ("6351 / 409", "6351/409"),
        ("1 1/2", "11/2"),
        ("1 / 2", "1/2"),
        # a piece that already holds a decimal point is a number, not a piece of a segmented field
        ("1.5 , 3", "1.5,3"),
        ("1.5,3", "1.5 , 3"),
        ("3 , 1.5", "3,1.5"),
    ],
)
def test_lists_ranges_and_groups_keep_their_reading(g, o):
    assert not present(g, f"<p>{o}</p>"), (g, o)


_DIGITS = tuple("0123456789")
_UPPER = tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


@settings(max_examples=25, deadline=None)
@given(
    chars=st.one_of(
        st.lists(st.sampled_from(_DIGITS), min_size=2, max_size=7),
        st.lists(st.sampled_from(_UPPER), min_size=2, max_size=7),
    ),
    sep=st.sampled_from((" ", "|", " | ")),
)
@example(chars=["1", "8", "5", "0", "5"], sep=" ")
@example(chars=["1", "2", "3", "4"], sep="|")
@example(chars=["A", "B", "C", "D"], sep=" ")
@example(chars=["3", "4"], sep=" ")
@example(chars=["A", "B"], sep=" ")
def test_comb_joining_threshold_and_fidelity(chars: list[str], sep: str) -> None:
    """D8/D2 (comb_runs): 3+ single uppercase/digit boxes join in both directions; 2 boxes do not."""
    joined = "".join(chars)
    spaced = sep.join(chars)
    # homogeneous digits or uppercase letters join in both directions
    if len(chars) >= 3:
        assert present(joined, f"<p>No {spaced} fin</p>"), (joined, spaced)
        assert present(spaced, f"<p>No {joined} fin</p>"), (spaced, joined)
        mutated = "9" if chars[-1] != "9" else "8"
        bad = "".join(chars[:-1]) + mutated
        assert not present(joined, f"<p>No {bad} fin</p>"), (joined, bad)
    elif sep == " ":
        assert not present(joined, f"<p>No {spaced} fin</p>"), (joined, spaced)
        assert not present(spaced, f"<p>No {joined} fin</p>"), (spaced, joined)


# ------------------------------------------------------------------------------------ printed punctuation (B)

PRINTED = [",", "€", "$", "%", "/", ":", "-", "\u2014", ".", "()", ", €", "€ ,", "( )", "/ /", "- €", "$ ."]


@pytest.mark.parametrize("p", PRINTED)
def test_printed_punctuation_and_currency_do_not_fill_a_blank_field(p):
    t = {"label": text("Montant :"), "stops": [text("Nom :")]}
    g = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "blank_field",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": t,
                    "settings": {},
                }
            ]
        },
    )
    assert score({"html": f"<p>Montant : {p}</p><p>Nom : Ann</p>"}, g)[0].result == "pass", p
    assert (
        score({"html": f"<table><tr><td>Montant :</td><td>{p}</td></tr></table>"}, g)[0].result == "pass"
    ), p


@pytest.mark.parametrize("p", [", €", "€", "-", "/"])
@pytest.mark.parametrize("v", ["1", "A", "é", "N/A", "[blank]", "(en euros)", "5 €", "€ 5", "☒", "x"])
def test_any_letter_digit_or_checked_box_fills_it_whatever_is_printed_beside(p, v):
    t = {"label": text("Montant :"), "stops": [text("Nom :")]}
    g = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "blank_field",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": t,
                    "settings": {},
                }
            ]
        },
    )
    assert score({"html": f"<p>Montant : {p} {v}</p><p>Nom : Ann</p>"}, g)[0].result == "fail", (p, v)
    assert score({"html": f"<p>Montant : {v} {p}</p><p>Nom : Ann</p>"}, g)[0].result == "fail", (p, v)
