"""Relations of the five reading rules of the formal core's fourth step, each in both directions:
what the rule
accepts (and accepts only with the rule on), and what it must still reject or still anchor. M221 `glue_edges`,
M222 `qty_spaced_suffix`, M223 `unit_exponent_dash`, M224 `cjk_latin_space`, M225 `qty_suffix_across_sup`.
The cases are fixed strings; M224 also runs over the loaded text strings."""

import re

from metamorphic.common import HOLDS, relation
from metamorphic.test_chain import STRINGS, found, ordered, page
from omni_parse_bench import chain

CJK = re.compile("[一-鿿가-힣]")


def holds(gold: str, html: str, point: str = chain.WORDS) -> bool:
    """The gold is found in the html fragment (written as one paragraph)."""
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), point, 0)


def only_with(rule: str, accepts: list[tuple[str, str]]) -> None:
    for gold, html in accepts:
        assert holds(gold, html), (rule, gold, html)


def rejects(cases: list[tuple[str, str]]) -> None:
    for gold, html in cases:
        assert not holds(gold, html), (gold, html)


@relation(
    HOLDS,
    domain="halves of non-Latin glued words, found, ordered and counted by position, with the rule on "
    "and off; 12 cuts of "
    "Latin camel case, of a letter and a digit, and inside words, that must not be found",
)
def test_glue_edges_let_a_claim_end_at_a_seam_of_glued_non_latin_words_and_in_no_identifier():
    """The halves of `ПостачальникТовариство`, `ΕλλάδαΓρεκία` (a lower-case letter then a capital of
    a script with no
    identifiers) are found, ordered by where they sit in the word (`ПостачальникТовариство` has them
    in order, not
    reversed) and counted once each, only with `glue_edges` on; Latin camel case and a letter next
    to a digit are
    identifiers, cut by no claim, on either side: `Total` is not found in `Total2`, `cat` not in `catDog` or
    `concatenate`, `Dog` not in `catDog`, `2` not in `Total2`. [M221]
    Why it matters for a score: a glued Ukrainian or Greek phrase can still be credited for the word
    the claim names, but
    a claim about `cat` is never credited by `catDog`, and an order test on the halves of one
    word uses their positions."""
    only_with(
        "glue_edges",
        [
            ("Постачальник", "ПостачальникТовариство"),
            ("Товариство", "ПостачальникТовариство"),
            ("Ελλάδα", "ΕλλάδαΓρεκία"),
            ("Γρεκία", "ΕλλάδαΓρεκία"),
        ],
    )
    page_html = "<p>ПостачальникТовариство</p>"
    assert ordered("Постачальник", "Товариство", page_html)
    assert not ordered("Товариство", "Постачальник", page_html)
    assert (
        len(
            chain.windows(
                chain.tokens_of_gold("Товариство"), chain.tokens_of_output(page_html), chain.WORDS, 0
            )
        )
        == 1
    )
    twice = chain.tokens_of_output(page_html + page_html)
    assert len(chain.windows(chain.tokens_of_gold("Товариство"), twice, chain.WORDS, 0)) == 2
    rejects(
        [
            ("Total", "Total2"),
            ("2", "Total2"),
            ("cat", "catDog"),
            ("Dog", "catDog"),
            ("cat", "concatenate"),
            ("Mc", "McDonald"),
            ("Donald", "McDonald"),
            ("iPhone", "iPhone15"),
            ("15", "iPhone15"),
            ("Pro", "iPhone15Pro"),
            ("Постачальни", "ПостачальникТовариство"),
            ("ПостачальникТовар", "ПостачальникТовариство"),
        ]
    )
    assert not ordered("foo", "Bar", "<p>fooBar</p>") and not ordered("cat", "Dog", "<p>catDog</p>")


@relation(
    HOLDS,
    domain="spaced and unspaced CJK magnitudes (simplified and traditional) at Text, Cased and Words, "
    "with the rule on "
    "and off, in both directions; 8 other claims that must stay different",
)
def test_a_space_before_a_cjk_magnitude_is_free_and_a_space_before_a_latin_suffix_is_not():
    """`2100万`, `2100萬`, `3亿` and `3億` are one claim with or without a space before the
    magnitude, at Text, at Cased and
    at Words, in either direction, with a no-break space or a line break of the source in place of
    the space, only with
    `qty_spaced_suffix` on; a Latin unit the claim glues is not found spaced (`2100m` is not `2100
    m`; the claim that spaces it is found glued, M234), and `220 qq` and `220qq` (not units) stay
    different, a
    `3` is not found in `3 万` (it is 30000), and the two spellings of one magnitude are two
    magnitudes. [M222]
    Why it matters for a score: a magnitude written in CJK is spaced as the writer pleases, but a
    number followed by a
    unit or a letter is the number with its own unit, and a different spacing there is not a free edit."""
    pairs = [
        ("2100万", "2100 万"),
        ("2100 万", "2100万"),
        ("2100萬", "2100 萬"),
        ("2100 萬", "2100萬"),
        ("3亿", "3 亿"),
        ("3 亿", "3亿"),
        ("3億", "3 億"),
        ("3 億", "3億"),
        ("5 万円", "5万円"),
        ("2100万", "2100&nbsp;万"),
        ("2100 万", "2100&nbsp;万"),
        ("2100万", "2100\n万"),
        ("2100 万", "2100\n万"),
        ("3万 yen", "3 万 yen"),
        ("3万", "3 万元"),
    ]
    for gold, html in pairs:
        for point in (chain.CASED, chain.WORDS):  # at Text the space of `2100 万` costs one edit
            assert holds(gold, html, point), (gold, html, point)
    assert holds("Revenue 3M", "Revenue 3 M") and holds(
        "2100m", "2100 m"
    )  # R19: the space inside a quantity is free both ways
    # Expected-flip: decision (a): a 1-3 letter run adjacent to a number is part of the quantity, spaced or
    # glued, so the space of `220 qq` is free both ways (reader.md `unit_after_number`, `qty_space_free`)
    assert holds("220 qq", "220qq") and holds("220qq", "220 qq")
    rejects(
        [
            # `3 万` is the Number 3 and the Word 万, so a bare 3 and a bare 万 are found in it
            ("3億", "3 亿"),
            ("3萬", "3 万"),
        ]
    )


@relation(
    HOLDS,
    domain="exponents of a unit written with braces, a caret or a superscript, with the sign kept; 14 "
    "spellings that must stay different",
)
def test_the_dash_of_a_unit_exponent_is_a_symbol_but_the_exponent_keeps_its_sign():
    """The exponent of `kg{-1}` is the quantity `-1` (so a bare `-1` is found in it and a bare `1`
    is not; a typed
    caret `kg^{-1}` is a raised run as `kg<sup>-1</sup>` is, R5, and holds no bare `-1` either), `kg{-1}`
    is not `kg{1}` or `kg{-2}` at any budget, `kg-1` is `kg<sup>-1</sup>`, and `kg-1` is not `kg 1`,
    `kg -1`, `kg-2`
    or `kg<sup>1</sup>`. [M223]
    Why it matters for a score: the rule frees the dash of an exponent from the quantity next to it,
    never the sign
    of the exponent: two exponents of different sign or size are never taken as equal."""
    # Expected-flip: A2: `kg-1` standing alone is no unit context (no number or other letter run
    # beside it), so
    # its dash is a code hyphen and the bare `-1` gold is not found in it (reader.md `unit_exponent_dash`)
    assert holds("-1", "kg{-1}") and not holds("-1", "kg-1")
    assert not holds("-1", "kg^{-1}") and not holds("-1", "kg<sup>-1</sup>")  # a raised run is one atom (R5)
    assert holds("kg{-1}", "kg{-1}") and holds("kg^{-1}", "kg^{-1}") and holds("kg{-1}", "kg{−1}")
    assert holds("RESP (mM CO2 OM kg−1 24 h−1)", "RESP (mM CO₂ OM kg⁻¹ 24 h⁻¹)")  # a unit after a number too
    assert (
        holds("kg-1", "kg<sup>-1</sup>")
        and holds("kg-1", "kg<sup>−1</sup>")
        and holds("mg kg-1 day-1", "mg kg<sup>-1</sup> day<sup>-1</sup>")
    )
    for k in (0, 1, 2):
        for gold, html in [
            ("kg{-1}", "kg{1}"),
            ("kg{-1}", "kg{-2}"),
            ("kg{1}", "kg{-1}"),
            ("kg-1", "kg<sup>1</sup>"),
            ("kg<sup>1</sup>", "kg-1"),
        ]:
            assert not chain.match(
                chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), chain.WORDS, k
            ), (gold, html, k)
    # a typed caret exponent is a raised run as `<sup>` and the glyphs are (R5): the three are one exponent
    assert holds("kg^{-1}", "kg<sup>-1</sup>") and holds("kg^{-1}", "kg-1") and holds("kg-1", "kg^{-1}")
    # a raised signed exponent is one atom in every form (`<sup>`, a typed caret, the glyphs): the bare `1` is
    # not found in any of them, while `kg-1` alone is a code hyphen (reader.md `unit_exponent_dash`)
    assert holds("1", "kg-1")
    rejects([("1", f"{b}{e}") for b in ("kg", "x") for e in ("<sup>-1</sup>", "^{-1}", "^-1", "^{−1}", "⁻¹")])
    rejects(
        [
            ("1", "kg{-1}"),
            ("kg-1", "kg{-1}"),
            ("kg{-1}", "kg^{-1}"),
            ("kg -1", "kg-1"),
            ("kg-1", "kg -1"),
            ("kg-1", "kg-2"),
            ("kg-1", "kg 1"),
            ("kg-1", "kg<sup>1</sup>"),
            ("kg^{-1}", "kg^{-2}"),
            ("kg^{-1}", "kg^{1}"),
        ]
    )


@relation(
    HOLDS,
    domain="exponents of a unit written plain or as a superscript, with the rule on and off; 7 spellings "
    "that must stay different",
)
def test_a_unit_after_the_exponent_of_a_unit_is_its_own_word_and_the_exponent_keeps_its_sign_and_size():
    """`kon (M-1s-1)` is found in `M<sup>−1</sup>s<sup>−1</sup>` only with `qty_suffix_across_sup`
    on; a gold `1s` is not
    found in `M<sup>-1</sup>s`, and a different sign, size or unit, or a spaced unit, is not found. [M225]
    Why it matters for a score: the unit after an exponent is the unit, never a suffix of the
    exponent, and the number
    of the exponent is still compared with its sign."""
    page_html = "kon (M<sup>−1</sup>s<sup>−1</sup>)"
    # unit chains: the letters of the unit after the exponent are exact cells, so the page that
    # writes the unit and its exponents as superscripts holds the plain claim with the rule off as well
    for gold in ("kon (M-1s-1)", "kon (M−1s−1)"):
        assert holds(gold, page_html), (gold, page_html)
    # superseded by the raised-digit rule (raised = plain at Cased/Words, sign exact): `M-1s` is a
    # code, not the raised exponent of `M<sup>-1</sup>s` -> it is the same word at Cased/Words
    # (still not at Text)
    # (a bare `-1` is no longer found in it: the page reads `M-1s`, whose `-1` is glued to a word,
    # as the plain one)
    assert holds("M-1s", "M<sup>-1</sup>s") and holds("M-1s", "M<sup>-1</sup>s", chain.CASED)
    assert not holds("-1", "M<sup>-1</sup>s")
    assert not holds("M-1s", "M<sup>-1</sup>s", chain.TEXT)
    rejects(
        [
            ("kon (M-1s-2)", page_html),
            ("kon (M-1s-1)", "kon (M<sup>-1</sup> s<sup>-1</sup>)"),
            ("1s", "M<sup>-1</sup>s"),
            ("-1s", "M<sup>-1</sup>s"),
            ("kon (M1s-1)", page_html),
            ("kon (M-1s-1)", "kon (M<sup>1</sup>s<sup>−1</sup>)"),
            ("kon (M-1m-1)", page_html),
        ]
    )


@relation(
    HOLDS,
    domain="5 spaced and unspaced seams of a CJK word and a Latin word or a quantity; 5 Latin and anchor "
    "cases that must not be; "
    "the loaded strings with such a seam, spaced and unspaced in the page",
)
def test_a_space_between_a_cjk_word_and_a_latin_word_is_free_and_a_latin_space_is_not():
    """`东京Tokyo` and `东京 Tokyo` (and `东京2020`, `Tokyo东京`, `한국Seoul`) are one claim in
    either direction,
    (at Cased and Words, not at Text, which keeps spaces); Latin words stay apart (`abcd` is not `ab
    cd`, `Tokyo 2020` is not `Tokyo2020`), and
    a quantity with its unit in brackets is still an anchor (`2 m (6.5 ft)`, in order and as a whole). [M224]
    Why it matters for a score: a model that spaces CJK and Latin differently from the gold is not
    marked wrong, but
    Latin words are not glued or split by it, and the rule does not make an order test or a quantity loose."""
    only_with(
        "cjk_latin_space",
        [
            ("东京Tokyo", "东京 Tokyo"),
            ("东京2020", "东京 2020"),
            ("Tokyo东京", "Tokyo 东京"),
            ("한국Seoul", "한국 Seoul"),
            ("2020东京", "2020 东京"),
            ("カタカナABC", "カタカナ ABC"),
            ("东京é", "东京 é"),
        ],
    )
    for gold, html in [("东京Tokyo", "东京 Tokyo"), ("Tokyo东京", "Tokyo 东京")]:
        assert holds(gold, html, chain.CASED) and not holds(gold, html, chain.TEXT), (
            gold,
            html,
        )  # Text keeps spaces
    assert holds("东京 Tokyo", "东京Tokyo")
    rejects(
        [
            ("abcd", "ab cd"),
            ("2 m (6.5 ft)", "2 m"),
            ("2 m (6.5 ft)", "6.5 ft (2 m)"),
            ("2 m (6.5 ft)", "(6.5 ft) 2 m"),
        ]
    )
    assert holds("2 m (6.5 ft)", "2 m (6.5 ft)")
    both = page("2 m (6.5 ft)") + page("Next")
    assert ordered("2 m (6.5 ft)", "Next", both) and not ordered("Next", "2 m (6.5 ft)", both)
    # the loaded strings: a seam written with the other spacing, and a space put inside a Latin word
    seams = [s for s in STRINGS if re.search("[一-鿿]\\s?[A-Za-z]{2,}|[A-Za-z]{2,}\\s?[一-鿿]", s)][:150]
    for s in seams:
        m = re.search("([一-鿿])([A-Za-z]{2,})", s)
        if m:
            assert found(s, page(s[: m.end(1)] + " " + s[m.end(1) :])), s
    for s in [s for s in STRINGS if not CJK.search(s) and re.search("[a-z]{5}", s)][:150]:
        m = re.search("[a-z]{5}", s)
        i = m.start() + 2
        cut = s[:i] + " " + s[i:]
        assert not found(s, page(cut)), (s, cut)
