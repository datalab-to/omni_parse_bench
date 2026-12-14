"""M700 to M706: the number classes that were an accident of a library before a survey of the
dataset named them
(docs/scoring/present-number.md, "The number classes"; the full table is
tests/numbers/test_number_classes.py)."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from metamorphic.gate1 import number, para, present
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import numbers, text_claims, verbatim
from omni_parse_bench.reading.invisible import KEPT as KEPT_IGNORABLES

ROMAN = {
    chr(0x2160 + i): letters
    for i, letters in enumerate(
        ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "L", "C", "D", "M"]
    )
}
ROMAN |= {chr(0x2170 + i): letters.lower() for i, letters in enumerate(ROMAN.values())}


@relation(
    HOLDS,
    domain="16 capital Roman numeral glyphs and 16 small ones, each against its letters, in both directions",
    pool=None,
)
@given(st.sampled_from(sorted(ROMAN)))
def test_a_roman_numeral_glyph_reads_as_its_letters(glyph):
    """A Roman numeral glyph (U+2160 to U+217F, `Ⅻ`, `ⅷ`) is its letters (`XII`, `viii`): the glyph
    and the letters draw the same thing, which a circled numeral (`①` and `1`) does not. [M700]
    Why it matters for a score: a model that writes `Ⅻ` for a gold `XII`, or the reverse, copied
    the page; the reading is the rule `num-roman`, not an accident of NFKC."""
    letters = ROMAN[glyph]
    assert present(letters, para(glyph)) and present(glyph, para(letters))
    assert not present("1", para("①")) and not present("①", para("1"))


@relation(
    HOLDS,
    domain="8 digit scripts x 3 claims, each against its own spelling, every other script and a mix of two",
    pool=None,
)
@given(
    st.sampled_from(
        [
            "٠١٢٣٤٥٦٧٨٩",
            "۰۱۲۳۴۵۶۷۸۹",
            "०१२३४५६७८९",
            "০১২৩৪৫৬৭৮৯",
            "០១២៣៤៥៦៧៨៩",
            "೦೧೨೩೪೫೬೭೮೯",
            "๐๑๒๓๔๕๖๗๘๙",
            "0123456789",
        ]
    ),
    st.sampled_from(["123", "507", "908"]),
)
def test_a_number_argument_is_matched_in_the_digit_script_it_is_written_in(digits, claim):
    """A number argument is one digit script, matched as spelled: it passes on its own spelling and
    fails on the same number in the ASCII digits or in another script, and the loader refuses a
    claim that mixes two scripts. [M701]
    Why it matters for a score: `int("٣")` is 3, so a value comparison would credit a page that
    writes another script's digits for the gold's (principle P11); 413 gold number arguments are
    native digits."""
    own = "".join(digits[int(c)] for c in claim)
    assert numbers.number(own) is not None and number(own, para(own))
    for other in ["0123456789", "٠١٢٣٤٥٦٧٨٩", "०१२३४५६७८९"]:
        spelled = "".join(other[int(c)] for c in claim)
        if spelled != own:
            assert not number(own, para(spelled)), (own, spelled)
    assert numbers.number(own[0] + "٣" if digits != "٠١٢٣٤٥٦٧٨٩" else own[0] + "3") is None


@relation(HOLDS, domain="3 comma glyphs x 4 digit counts after it, in both directions", pool=None)
@given(st.sampled_from(["、", "､", "﹑"]), st.integers(min_value=1, max_value=4))
def test_an_ideographic_comma_is_a_thousands_comma_before_exactly_three_digits(glyph, count):
    """An ideographic `、`, a half-width `､` or a small ideographic `﹑` comma between two digits is
    the thousands comma when exactly three digits follow (`1、234` is `1,234`) and its own mark
    otherwise (`1、23`, `1、2345`), in a text claim and a number claim. [M702]
    Why it matters for a score: a model that writes the comma of a CJK page copied the number;
    but a list `1、2` is two items, and folding it would credit the wrong text."""
    tail = "1234"[:count]
    assert present(f"1,{tail}", para(f"1{glyph}{tail}")) is (count == 3)
    assert present(f"1{glyph}{tail}", para(f"1,{tail}")) is (count == 3)
    assert number("1,234", para(f"1{glyph}234"))
    # (the tokens read it so too, as the real string `6 楼 613、614 室` shows: the
    # covered-by-its-tokens check of
    # test_reader folds the written side the same way)
    from omni_parse_bench.reading import reader

    read = "".join(
        t.text for t in reader.tokenize(f"6 楼 61{glyph}{tail} 室", rules=set(reader.RULES) - {"text_fold"})
    )
    assert (f"61,{tail}" in read) is (count == 3), read


# (gold label, the label as the page writes it): the pairs the container-independence finding named,
# and neighbours
LABEL_PAIRS = [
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


@relation(
    HOLDS,
    domain="12 label pairs (combs, raised runs, final sigma, footnote marks, a fill line, math) x 3 tails, "
    "in a paragraph and in a table cell",
    pool=None,
)
@given(st.sampled_from(LABEL_PAIRS), st.sampled_from([" ____", " :", " 12"]))
def test_a_blank_field_verdict_does_not_depend_on_whether_the_label_is_in_a_paragraph_or_a_cell(pair, tail):
    """A `blank_after` claim reads its label with one reader: the verdict on `<p>text</p>` is the
    verdict on `<table><tr><td>text</td></tr></table>`. [M703]
    Why it matters for a score: a form that draws the same field in a table or in running text
    must score the same; a label located by one reader in cells and another in paragraphs
    credited one copy and failed the other."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import blank_fields, text_claims

    gold, written = pair
    claim = text_claims.Present(text_claims.Text(gold, 0))
    in_p = blank_fields.blank_after(claim, views.html(f"<p>{written}{tail}</p>"))[0]
    in_td = blank_fields.blank_after(claim, views.html(f"<table><tr><td>{written}{tail}</td></tr></table>"))[
        0
    ]
    assert in_p == in_td, (gold, written, tail)


@relation(
    HOLDS,
    domain="3 item texts x 3 ways to break a line inside an item (`<br>` in an `<li>`, in a `<p>` with "
    "a written marker, in an `<li>` after a marker-less line)",
    pool=None,
)
@given(
    st.sampled_from([("hello", "world"), ("one", "two"), ("Name", "here")]),
    st.sampled_from(["li", "p", "li-two"]),
)
def test_a_line_break_inside_a_list_item_is_a_blank(words, shape):
    """`list_markers` reads an item that a `<br>` breaks as the item with a blank in its place:
    `hello<br>world` holds the item `hello world`, in an `<li>` and in a written `1.
    hello<br>world`. [M704]
    Why it matters for a score: a line break inside an item is a blank in every other type; a
    list whose item wraps in the model's output must not fail its numbering."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import format_structure

    a, b = words
    html = {
        "li": f"<ol><li>{a}<br>{b}</li><li>second item</li></ol>",
        "p": f"<p>1. {a}<br>{b}<br>2. second item</p>",
        "li-two": f"<ol><li>{a}<br>{b}</li><li>second<br>item</li></ol>",
    }[shape]
    assert format_structure.list_markers(
        format_structure.ListMarkers((f"{a} {b}", "second item")), views.html(html)
    )[0]


def _default_ignorables() -> list[str]:
    import sys

    from omni_parse_bench.reading import invisible

    return [chr(c) for c in range(sys.maxunicode + 1) if invisible.is_default_ignorable(chr(c))]


@relation(
    HOLDS,
    domain="every Default_Ignorable_Code_Point (4,174 of them) x 2 words, one inserted inside the word "
    "on the page",
    pool=None,
)
@given(st.sampled_from(["hello", "world"]))
def test_a_default_ignorable_character_inside_a_word_changes_nothing_unless_a_decision_keeps_it(word):
    """A Default_Ignorable_Code_Point inserted inside a word on the page leaves the claim passing
    (the zero-width, joiner, variation-selector, tag, filler and reserved ones included), except the
    Mongolian free variation selectors, which a decision keeps; a Hangul filler inside Hangul is
    part of the syllable and is kept. [M705]
    Why it matters for a score: a character that draws nothing is not text, and which one a page
    happens to hold (a combining grapheme joiner, a Khmer inherent vowel) is no error of the
    model."""
    for c in _default_ignorables():
        passes = present(word, para(word[:3] + c + word[3:]))
        assert passes is (c not in KEPT_IGNORABLES), hex(ord(c))
    assert not present("한글", para("한ㅤ글"))


@relation(
    HOLDS,
    domain="12 alts that draw nothing (white space, each ignorable character) and 3 wrappers (an img "
    "alt, a markdown image in a paragraph, one in code or pre), against an alt with text",
    pool=None,
)
@given(
    st.sampled_from(["​", "͏", "⁠", "﻿", "­", "ㅤ", " ​ ", "᠋​"[1:], "︀", "\U000e0001", "឴", " "]),
    st.sampled_from(["img", "md", "code", "pre"]),
)
def test_an_alt_that_draws_nothing_and_a_markdown_image_in_code_count_for_no_image(blank, wrapper):
    """`min_alt_images` counts an image only when its alt text has content that draws (an alt of
    zero-width or other ignorable characters has none), and never counts a markdown image written
    inside `<code>` or `<pre>` (their content is literal text). [M706]
    Why it matters for a score: an invisible alt is no description, and a code sample that shows
    markdown is no image on the page."""
    from omni_parse_bench.scorers.unit_tests import figure

    def n(html):
        return figure.alt_images(views.html(html))

    assert n(f'<img alt="{blank}">') == 0 and n(f"<p>![{blank}](x.png)</p>") == 0
    assert n('<img alt="a chart">') == 1 and n("<p>![a chart](x.png)</p>") == 1
    assert n("<code>![a chart](x.png)</code>") == 0 and n("<pre>![a chart](x.png)</pre>") == 0
    if wrapper == "img":
        assert n(f'<img alt="{blank}"><img alt="a chart">') == 1


@relation(
    HOLDS,
    domain="6 lines above a label (a value, a date, checkbox lines, a name, a reference) x a paragraph "
    "and a table cell x the label alone on its line, with a value after it, and with the line "
    "above not broken",
    pool=None,
)
@given(
    st.sampled_from(["01/02/1990", "Vu", "\u2610 Oui", "\u2612 a<br>\u2610 b", "Smith", "Dossier No. 8"]),
    st.sampled_from(["p", "td"]),
)
def test_a_blank_field_is_a_line_a_line_above_its_label_never_counts(above, box):
    """A `<br>` ends the line above a `blank_after` label, whatever that line holds (a value, checkbox
    lines): it never counts, and the label passes when nothing follows it; the same text on the
    label's own line
    before it, or a value after the label, fails. [M707]
    Why it matters for a score: a form printed as lines (a checkbox list, then `Motif :`) has its
    field blank; a
    model that leaves it blank is right, and one that writes a value after the label is wrong."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import blank_fields, text_claims

    claim = text_claims.Present(text_claims.Text("Motif :", 0))

    def verdict(markup):
        html = f"<p>{markup}</p>" if box == "p" else f"<table><tr><td>{markup}</td></tr></table>"
        return blank_fields.blank_after(claim, views.html(html))[0]

    assert verdict(f"{above}<br>Motif :")
    assert not verdict(f"{above} Motif :")
    assert not verdict(f"{above}<br>Motif : Paris")


FRACTION_FORMS = [
    ("{a} {b}/{c}", "{a}{b}/{c}"),
    ('{a} {b}/{c}"', '{a}{b}/{c}"'),
    ("w {a} {b}/{c} in", "w {a}{b}/{c} in"),
    ("{a} / {b} / 19{c}{c}", "{a}{b} / {b} / 19{c}{c}"),
    ("{a} {b} / {c} {a}", "{a}{b} / {c}{a}"),
]


@relation(
    HOLDS,
    domain="3 whole numbers x 3 numerators x 3 denominators x 5 forms (a mixed number, quoted, "
    "in a sentence, "
    "a date, a spaced "
    "field), the gold and the page each written as the form or with its blank before the numerator taken out",
    pool=None,
)
@given(
    st.sampled_from(["4", "12", "100"]),
    st.sampled_from(["1", "3", "12"]),
    st.sampled_from(["2", "4", "8"]),
    st.sampled_from(FRACTION_FORMS),
    st.sampled_from([0, 1]),
    st.sampled_from([0, 1]),
)
def test_a_fraction_slash_reads_as_the_ascii_stroke_in_a_mixed_number_and_a_field(a, b, c, form, g, o):
    """A gold that writes a mixed number or a segmented field with U+2044 (`4 1⁄2"`) gets the
    verdict the same text gets
    with `/` (`4 1/2"`), against a page written either way, and the same the other way round: `4
    1⁄2` is not found in `41⁄2`
    (a changed number), as `4 1/2` is not found in `41/2`. [M684]
    Why it matters for a score: the fraction slash is the stroke (chain.md); a comb rule that read
    `4 1⁄2` as the boxes `4 1`
    joined gave `41⁄2` for it and passed a page that wrote another number."""
    gold_slash, page_slash = form[g].format(a=a, b=b, c=c), form[o].format(a=a, b=b, c=c)
    gold_frac, page_frac = gold_slash.replace("/", "⁄"), page_slash.replace("/", "⁄")
    want = present(gold_slash, para(page_slash))
    assert present(gold_frac, para(page_frac)) is want, (gold_frac, page_frac)
    assert present(gold_frac, para(page_slash)) is want, (gold_frac, page_slash)
    assert present(gold_slash, para(page_frac)) is want, (gold_slash, page_frac)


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


@relation(
    HOLDS,
    domain="9 golds with a caret exponent (a letter or digit exponent, a signed one, one before a word, "
    "a number base, a two-digit "
    "one) x every place inside the exponent or right after the caret x a letter and a digit, in "
    "`present` and in a "
    "`verbatim` region, in both directions",
    pool=None,
)
def test_a_letter_or_digit_put_inside_or_right_after_a_caret_exponent_is_an_edit():
    """A gold `e^-x` is not found, at budget 0, in a page that writes `e^q-x`, `e^-qx` or `e^-x7`,
    in a `present`
    test or in a `verbatim` region between two anchors; and the gold with the letter is not found in the page
    without it. [M685]
    Why it matters for a score: an exponent is a raised run, one atom (`raised-run-whole`); a
    character put in it,
    or glued before it, changes the number or the word, and the optional raised run (a footnote mark) is free
    only whole, not as its first letter."""
    start, end = "§ region start §", "§ region end §"
    for gold in CARET_GOLDS:
        for other in _caret_insertions(gold):
            for page_text, claim in ((other, gold), (gold, other)):
                assert not present(claim, para(page_text)), (claim, page_text)
                region = f"<p>{start} {page_text} {end}</p>"
                assert not passes(verbatim.Verbatim(start, end, claim, 0), region), (
                    "verbatim",
                    claim,
                    page_text,
                )
                # (with the one edit spent on another word, the letter is the second: the optional
                # raised run is
                # no free way round it)
                assert present(f"cat {gold}", para(f"cut {gold}"), 1), gold
                assert not present(f"cat {claim}", para(f"cut {page_text}"), 1), (claim, page_text)


PROSE_WORDS = ["d'Avaray", "Smith", "the comte", "Louis", "Kodak"]
MARK_FORMS = ["⁵", "<sup>5</sup>", "<sup>a</sup>", "^5", "<sup>†</sup>"]


@relation(
    HOLDS,
    domain="5 prose words x 3 joins (em dash, en dash, hyphen) x 5 mark forms (a glyph, `<sup>` digit "
    "and letter, a caret "
    "digit, a `<sup>` dagger), the mark glued to the word, at budget 0, in `present`",
    pool=None,
)
def test_a_footnote_mark_glued_to_a_word_before_a_dash_or_hyphen_is_free():
    """A gold `Smith-who` is found, at budget 0, in `Smith⁵—who`, `Smith<sup>a</sup>-who` and the
    like: a raised run between a
    prose word and a dash or hyphen is a footnote mark, free; only an exponent sign after a
    one-letter base (`e^-x`) makes
    the run text. [M687]
    Why it matters for a score: the footnote-mark law holds before punctuation; a mark before a
    dash cost an edit once."""
    for word in PROSE_WORDS:
        for join in ("—", "–", "-"):
            gold = f"{word}{join}who"
            for mark in MARK_FORMS:
                page = f"{word}{mark}{join}who"
                assert passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page}</p>"), (gold, page)
    # the exponent reading stays: a raised run glued between a one-letter base and a sign is text
    assert not present("e^-x", para("e^q-x"))
    assert present("e^-x", para("e^7-x")) and present("x-y", para("x²-y"))  # a glyph digit run is a mark


def _cell(gold: str, cell: str, budget: int = 0) -> bool:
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


@relation(
    HOLDS,
    domain="3 numbers x 5 mark characters (* † ‡ § ¶) x a gold of 1 to 3 plain marks x a raised `<sup>` "
    "run of the same "
    "mark, as long as the gold's or longer (up to 3), a table cell with a blank before the run",
    pool=None,
)
def test_a_cell_gold_with_plain_footnote_marks_is_met_by_a_raised_run_of_the_same_marks():
    """A cell gold `178.3**` is found, at budget 0, in `178.3 <sup>***</sup>` and `178.3
    <sup>**</sup>`: plain marks glued to a
    number are marks (present-text.md), met by a raised run of the same mark that is at least as
    long, whole; a gold whose own
    run is raised keeps the whole-run law (`x²` is not found in `x²³`). [M688]
    Why it matters for a score: the raised-run law (`raised-run-whole`) is for a raised gold; a cell
    `178.3**` read against
    `178.3 <sup>***</sup>` is the number and its marks, not a run cut short."""
    for number_text in ("178.3", "701.4", "9"):
        for mark in "*†‡§¶":
            for have in (1, 2, 3):
                for page_len in range(have, 4):
                    gold, page = number_text + mark * have, f"{number_text} <sup>{mark * page_len}</sup>"
                    assert _cell(gold, page), (gold, page)
                    # (with an edit to spend, on another word: the search that takes edits reads the
                    # run the same way)
                    assert _cell(f"cat {gold}", f"cut {page}", 1), (gold, page)
    for gold, page in (
        ("x²", "x²³"),
        ("x^2", "x^23"),
        ("x2", "x<sup>23</sup>"),
        ("x²", "x<sup>23</sup>"),
        ("e^x", "e^qx"),
        ("e^2 ab", "e^q2 ab"),
        ("x²", "x^2x"),
    ):
        assert not present(gold, para(page)), (gold, page)
        assert not present(f"cat {gold}", para(f"cut {page}"), 1), (gold, page)


CODE_SHAPES = ["DL", "LD", "DLD", "LDL", "DLDL", "LDLD", "DLDLD", "LDLDL", "DLDLDL"]
CODE_RUNS = [("A", "B", "C"), ("AB", "CD", "EF"), ("ABC", "DEF", "GHI")]
CODE_DIGITS = ("9", "12", "305")


def _code_words(shape: str, letters: tuple[str, ...]) -> str:
    """A code of the shape (`D` a digit group, `L` a letter run), its runs taken in turn from `letters`."""
    runs, digits = iter(letters * 2), iter(CODE_DIGITS * 3)
    return "".join(next(digits) if ch == "D" else next(runs) for ch in shape)


@relation(
    HOLDS,
    domain="9 digit-letter shapes (letter runs at the start, middle and end, digit- and letter-initial) "
    "x 3 run lengths (1 to 3 "
    "letters) x every letter of the code changed to another letter, in `present`, both directions, budget 0",
    pool=None,
)
def test_a_changed_letter_of_a_digit_letter_code_is_never_free():
    """A code (`9A1B`, `A1B2`, `305ABC12DEF`) is read letter by letter: a letter of it changed to
    another letter fails at
    budget 0, wherever its run sits (the start, a middle run, the end), and so does a middle run
    written in the other case; the
    code against itself passes. Only the final run of a documented unit after a number folds (`775
    nm` is `775 NM`).
    [M689]
    Why it matters for a score: letters glued after a number are exact (chain.md, "Units are exact,
    letter by letter"); a unit
    fold that took its tail from the end of the token let a middle run of a code take the final
    run's letters (`9A1B` was found in
    `9q1B`)."""
    for shape in CODE_SHAPES:
        for letters in CODE_RUNS:
            code = _code_words(shape, letters)
            assert present(code, para(code)), code
            for i, ch in enumerate(code):
                if not ch.isalpha():
                    continue
                for other in ("q", "z", "Q", "X"):
                    if other.lower() == ch.lower():
                        continue
                    changed = code[:i] + other + code[i + 1 :]
                    assert not present(code, para(changed)), (code, changed)
                    assert not present(changed, para(code)), (changed, code)
                    assert not present(f"Dept. {code}, 34", para(f"Dept. {changed}, 34")), (code, changed)
    # Expected-flip: decision (a), reader.md:185 (1-3 letter unit run after a number keeps its case at Words)
    assert not present("775 nm", para("775 NM")) and not present("10nm", para("10NM"))


RAISED_HOSTS = ["Quartile", "Total", "Nutrient Quartile"]
RAISED_GOLDS = ["2", "23", "e", "ab", "e2", "x9"]  # a plain run of digits, of letters, of both
RAISED_EXTRAS = [
    ("7{g}", "a digit before"),
    ("{g}7", "a digit after"),
    ("q{g}", "a letter before"),
    ("{g}q", "a letter after"),
]


def _raised(gold: str, html: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{html}</p>")


@relation(
    HOLDS,
    domain="3 hosts x 6 plain gold runs (digits, letters, both) x {the equal raised run, the run plain, "
    "the raised run with a "
    "digit or a letter before or after it}, in `present`, budget 0; and the plain marks `*` `**` "
    "`†††` against a raised "
    "run of marks in a table cell",
    pool=None,
)
def test_a_plain_gold_run_meets_a_raised_run_only_whole_and_plain_marks_meet_part_of_one():
    """A gold of plain digits or letters (`Quartile2`) is found in the page that writes the same run raised
    (`Quartile<sup>2</sup>`) or plain, and not in a page whose raised run holds more than it
    (`Quartile<sup>e2</sup>`, `<sup>72</sup>`,
    `<sup>2q</sup>`): the raised run is whole. A gold of plain footnote marks (1 to 3 of `† ‡ * § ¶`
    glued to a number in a
    cell) meets a raised run of marks that is as long or longer (`178.3**` in `178.3 <sup>***</sup>`). [M690]
    Why it matters for a score: a raised run is one atom (`raised-run-whole`); only a mark is free
    to meet part of one, as a
    footnote mark is free to leave out."""
    for host in RAISED_HOSTS:
        for g in RAISED_GOLDS:
            gold = f"{host}{g}"
            assert _raised(gold, f"{host}<sup>{g}</sup>"), (gold, "raised equal")
            assert _raised(gold, gold), (gold, "plain equal")
            for form, why in RAISED_EXTRAS:
                page = f"{host}<sup>{form.format(g=g)}</sup>"
                assert not _raised(gold, page), (gold, page, why)
    for number_text in ("178.3", "701.4"):
        for marks in ("*", "**", "†††"):
            assert _cell(number_text + marks, f"{number_text} <sup>{marks}</sup>"), marks
            assert _cell(number_text + marks[:1], f"{number_text} <sup>{marks}</sup>"), marks


ORDINAL_FORMS = [
    "{a}",
    "{a} to {b}",
    "{a}–{b}",
    "{a}-{b}",
    "{a} – {b}",
    "the {a}–{b} day",
    "{a}, {b}",
    "{a}/{b}",
]
ORDINAL_PAIRS = [
    ("1st", "2nd"),
    ("2nd", "3rd"),
    ("3rd", "4th"),
    ("10th", "100th"),
    ("21st", "22nd"),
    ("5th", "1st"),
]


@relation(
    HOLDS,
    domain="8 forms (alone, `to`, en dash, hyphen, spaced dash, in a sentence, a comma, a slash) x 6 "
    "ordinal pairs (st, nd, rd, "
    "th) x the page in upper, lower and swapped case, in `present`",
    pool=None,
)
def test_an_ordinal_suffix_folds_in_a_range_and_a_glued_unit_stays_exact():
    """A gold with ordinals (`10th`, `10th–100th`, `the 3rd-4th day`) is found, at budget 0, in the
    page written in
    upper, lower or swapped case; a glued unit that is no ordinal stays exact (`10nm–20nm` is not
    `10NM–20NM`). [M691]
    Why it matters for a score: an ordinal suffix is a word's letters whatever the case
    (present-number.md, `num-ordinal`);
    `10th–100th` read the second suffix as the unit `TH`, exact, and failed on `10TH–100TH`."""
    for form in ORDINAL_FORMS:
        for a, b in ORDINAL_PAIRS:
            gold = form.format(a=a, b=b)
            for change in (str.upper, str.lower, str.swapcase):
                changed = change(gold)
                # Expected-flip: decision (a), reader.md:185 (1-3 letter run after a number keeps
                # its case at Words)
                if changed != gold:
                    assert not present(gold, para(changed)), (gold, change.__name__)
                else:
                    assert present(gold, para(changed)), (gold, change.__name__)
    for gold in ("10nm", "10nm–20nm", "10nm-20nm", "5kg–10kg"):
        # Expected-flip: decision (a), reader.md:185
        assert not present(gold, para(gold.upper())), gold


DATE_FORMS = ["{d}.{m}.{y}", "{d}/{m}/{y}", "{y}-{m}-{d}"]


@relation(
    HOLDS,
    domain="3 date forms x 4 words (ISO 4217 codes `all`, `usd`, `try`, and a word) x gold lower/upper, "
    "page in the other case, "
    "after a number as after a date, in `present`",
    pool=None,
)
def test_a_code_after_a_date_folds_as_after_a_number():
    """`13.02.1999 all` is found in `13.02.1999 ALL` as `5 all` is in `5 ALL`: what follows a date
    folds as what follows
    a number does. [M692]
    Why it matters for a score: the date path read the code as an exact unit, so a page in
    capitals lost the line."""
    for form in DATE_FORMS:
        date = form.format(d="13", m="02", y="1999")
        for word in ("all", "usd", "try", "more"):
            for gold_w, page_w in ((word, word.upper()), (word.upper(), word)):
                after_number = present(f"5 {gold_w}", para(f"5 {page_w}"))
                after_date = present(f"{date} {gold_w}", para(f"{date} {page_w}"))
                assert after_date == after_number, (date, gold_w, page_w)
                # Expected-flip: decision (a), reader.md:185 (1-3 letter run after a number/date
                # keeps its case; 4+ letter `more` folds)
                assert after_date is (len(word) > 3), (date, gold_w, page_w)


@relation(
    HOLDS,
    domain="6 words (min, max, north, C, F, Fahrenheit) x gold and page in either case, after `45° `, "
    "in `present`",
    pool=None,
)
def test_a_word_after_a_degree_sign_and_a_blank_is_a_word():
    """A word after `45\u00b0 ` is a word, found in either case (`45\u00b0 Min` is `45\u00b0 min`);
    glued `45\u00b0C` stays exact. [M693]
    Why it matters for a score: a blank is granted between a number and its unit alone
    (chain.md), so `min` was read as a unit."""
    for word in ("min", "max", "north", "C", "F", "Fahrenheit"):
        for a, b in ((word, word.upper()), (word.upper(), word), (word.capitalize(), word.lower())):
            assert present(f"45° {a}", para(f"45° {b}")), (a, b)
    # Expected-flip: decision (a), reader.md:185
    assert not present("45°C", para("45°c"))


EXP_UNITS = ["kg", "m", "s", "mol", "L", "mol·kg", "m s", "x 5 m", "kg m"]
EXP_GLYPHS = ["⁻¹", "⁻²", "²", "⁻³"]
WRAPPERS = ["{}", "<sub>{}</sub>", "<sup>{}</sup>", "<sub><b>{}</b></sub>"]


@relation(
    HOLDS,
    domain="9 units x 4 glyph exponents (`⁻¹`, `⁻²`, `²`, `⁻³`) x 4 wrappers (none, `<sub>`, `<sup>`, "
    "`<sub><b>`) x the exponent changed (sign dropped, digit changed), in `present`",
    pool=None,
)
@given(st.sampled_from(EXP_UNITS), st.sampled_from(EXP_GLYPHS), st.sampled_from(WRAPPERS))
def test_a_glyph_exponent_reads_the_same_bare_or_inside_a_raised_or_lowered_run(unit, exp, wrapper):
    """A unit with a superscript-glyph exponent (`kg⁻¹`) is found in the page that writes it inside
    a `<sub>`, `<sup>` or both marks, as in the page that writes it bare (the sign is never read
    twice), and not in the page whose exponent differs. [M696]
    Why it matters for a score: a page that sets whole words in a lowered run (every word marked)
    changed no verdict of any other test, and read `kg⁻¹` as `kg--1`."""
    gold = f"{unit}{exp}"
    assert present(gold, f"<p>{wrapper.format(gold)}</p>"), (gold, wrapper)
    for other in EXP_GLYPHS:
        if other != exp:
            assert not present(gold, f"<p>{wrapper.format(unit + other)}</p>"), (gold, other, wrapper)
    # a number before the unit and a word after it, all inside the run (num-raised-lowered: a
    # lowered digit is the same text)
    for lead in ("0.010 ", "5.5 ", ""):
        assert present(f"{lead}{gold} z", f"<p>{wrapper.format(f'{lead}{gold} z')}</p>"), (
            lead,
            gold,
            wrapper,
        )
        assert present(f"z {lead}{gold}", f"<p>{wrapper.format(f'z {lead}{gold}')}</p>"), (
            lead,
            gold,
            wrapper,
        )
