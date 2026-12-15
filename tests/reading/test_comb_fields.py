"""Comb fields (one box per character on a form): rule 1, a blank comb after a `blank_after` label counts as
nothing; rule 2 (reader rule `comb_runs`), a filled comb of three or more single characters
separated by single
spaces or `|` is the same characters joined, in the gold and in the output, for every text-family test."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, table_cells, text_claims, verbatim
from omni_parse_bench.scorers.unit_tests import tests as gold

LABEL = "Date de réception :"
STOPS = ["Nom :", "Lieu :"]


def text(s: str) -> dict:
    return {"text": s, "max_diffs": 0}


def blank(page: str, stops=STOPS) -> bool:
    a = {"content": text(LABEL), "stops": [text(s) for s in stops]}
    t = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": a,
                    "settings": {"blank_after": True},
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
    assert not blank(f"<p>| 3 | {LABEL}</p>")


def test_a_filled_comb_fails_a_blank_field_however_it_is_spaced():
    for comb in ("1 8 5", "1|8|5", "185", "| 1 | 8 | 5 |"):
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
    return text_claims.found(text_claims.Text(g, k), views.html(page))[0]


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
    for g, o in [("N A F", "NAF"), ("NAF", "N A F"), ("A 1 B 2", "A1B2"), ("AB12CD", "A B 1 2 C D")]:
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
    # Expected-flip: decision (a), reader.md:166
    want = (g, o) == ("a 1 b 22", "a1b22")
    assert present(g, f"<p>{o}</p>") is want, (g, o)


@pytest.mark.parametrize(
    "g, o",
    [
        ("1 2", "12"),
        ("12", "1 2"),
        ("A B", "AB"),
        ("AB", "A B"),  # the old cliff: two boxes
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
    """A run of two or more boxes is read joined and as written, and a claim passes on either."""
    assert present(g, f"<p>{o}</p>"), (g, o)


def test_groups_pass_on_themselves():
    for s in ("1 132 650", "10 000", "35 000 €", "1 85 05", "Total Due"):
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
        t = text_claims.Present(text_claims.Text(g, 0), absent=True)
        assert not text_claims.absent(t, views.html(f"<p>No {o} fin</p>"))[0], (g, o)
    t = text_claims.Present(text_claims.Text("185052505611913", 0), absent=True)
    assert text_claims.absent(t, views.html("<p>No 1 8 5 0 5 2 5 0 5 6 1 1 9 1 4</p>"))[0]


def test_order_reads_a_comb_either_way():
    for g, o in [("1 8 5", "185"), ("185", "1 8 5"), ("1|8|5", "1 8 5")]:
        t = text_claims.Order("Name", g, 0)
        assert text_claims.order(t, views.html(f"<p>Name</p><p>{o}</p>"))[0], (g, o)
        t = text_claims.Order(g, "Name", 0)
        assert text_claims.order(t, views.html(f"<p>{o}</p><p>Name</p>"))[0], (g, o)
    assert not text_claims.order(
        text_claims.Order("Name", "1 8 5", 0), views.html("<p>Name</p><p>1 8 6</p>")
    )[0]


def test_repeat_reads_a_comb_either_way():
    for g, o in [("1 8 5", "185"), ("185", "1 8 5"), ("1|8|5", "1 8 5")]:
        t = repeat.Repeat(text_claims.Text(g, 0), 2)
        assert repeat.repeat(t, views.html(f"<p>{o}</p><p>No {o}</p>"))[0], (g, o)
    assert not repeat.repeat(
        repeat.Repeat(text_claims.Text("1 8 5", 0), 2), views.html("<p>185</p><p>186</p>")
    )[0]


def test_table_cell_reads_a_comb_either_way():
    for g, o in [("1 8 5 0 5", "18505"), ("18505", "1 8 5 0 5"), ("18505", "|1|8|5|0|5|")]:
        t = table_cells.TableCell(g, {}, 0)
        page = f"<table><tr><th>No</th></tr><tr><td>{o}</td></tr></table>"
        assert table_cells.table_cell(t, views.html(page))[0], (g, o)
    page = "<table><tr><th>No</th></tr><tr><td>1 8 6 0 5</td></tr></table>"
    assert not table_cells.table_cell(table_cells.TableCell("18505", {}, 0), views.html(page))[0]


def test_verbatim_reads_a_comb_either_way():
    for g, o in [("1 8 5 0 5", "18505"), ("18505", "1 8 5 0 5"), ("18505", "1|8|5|0|5")]:
        t = verbatim.Verbatim("Numéro", None, g, 0)
        assert verbatim.verbatim(t, views.html(f"<p>Numéro</p><p>{o}</p>"))[0], (g, o)
    t = verbatim.Verbatim("Numéro", None, "18505", 0)
    assert not verbatim.verbatim(t, views.html("<p>Numéro</p><p>1 8 6 0 5</p>"))[0]


def test_a_script_without_spaces_is_not_a_comb():
    from omni_parse_bench.reading.reader.combs import join_combs

    for s in ("5 V 和", "你 好 吗", "ก ข ค", "한 글 자"):
        assert join_combs(s) == s, s
    assert join_combs("1 2 3 4") == "1234" and join_combs("A B C") == "ABC"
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
    ],
)
def test_lists_ranges_and_groups_keep_their_reading(g, o):
    assert not present(g, f"<p>{o}</p>"), (g, o)


@pytest.mark.parametrize(
    "g, o",
    [
        ("10 - 20", "10-20"),
        ("10-20", "10 - 20"),
        ("12.20 - 13.20", "12.20-13.20"),
        ("12.20-13.20", "12.20 - 13.20"),
    ],
)
def test_a_range_spaced_on_both_sides_is_the_tight_range(g, o):
    """Law N2 (chain.md): the blanks of a range dash between numbers are free; a one-sided blank is not."""
    assert present(g, f"<p>{o}</p>"), (g, o)


# ------------------------------------------------------------------------------------ printed punctuation (B)

PRINTED = [",", "€", "$", "%", "/", ":", "-", "\u2014", ".", "()", ", €", "€ ,", "( )", "/ /", "- €", "$ ."]


@pytest.mark.parametrize("p", PRINTED)
def test_printed_punctuation_and_currency_do_not_fill_a_blank_field(p):
    t = {"content": text("Montant :"), "stops": [text("Nom :")]}
    g = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": t,
                    "settings": {"blank_after": True},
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
    t = {"content": text("Montant :"), "stops": [text("Nom :")]}
    g = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["form"],
                    "args": t,
                    "settings": {"blank_after": True},
                }
            ]
        },
    )
    assert score({"html": f"<p>Montant : {p} {v}</p><p>Nom : Ann</p>"}, g)[0].result == "fail", (p, v)
    assert score({"html": f"<p>Montant : {v} {p}</p><p>Nom : Ann</p>"}, g)[0].result == "fail", (p, v)
