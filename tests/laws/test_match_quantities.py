"""`match` quantity propositions: atomic quantities, numeral systems, signs, currencies, glued units,
fractions, and spaces (`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import itertools
import re
import string
import sys

import pytest
import unicodedata2 as unicodedata
from hypothesis import example, given
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.chain import equiv
from omni_parse_bench.reading import views
from omni_parse_bench.reading.classes import (
    GROUP_SPACES,
    PER_MILLE,
    PER_TEN_THOUSAND,
    PERCENT_SIGNS,
)
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    repeat,
    schema,
    text_claims,
)

from .conftest import witness_check
from .registry import (
    esc,
    load_examples_json,
    mk_test,
)

_OPB_BLANKS = st.sampled_from(["", " ", "\xa0", "  ", "\n"])

_OPB_ANYWHERE = ["×", "÷", "≤", "≥", "≠", "≈"]

_OPB_SEVEN = ["±", *_OPB_ANYWHERE]

ATOMIC_QUANTITY_EXAMPLES = load_examples_json("atomic_quantities.json")


@given(
    st.integers(10, 9999),
    st.sampled_from(["", ".5"]),
    st.sampled_from(["", "-", "+"]),
    st.sampled_from(["", "$", "%", "kg", "meters"]),
    st.integers(0, 2),
)
def test_atomic_quantities_never_change_under_an_edit(n, dec, sign, suffix, k):
    """Proposition: Atomic quantities never change under an edit (A4): mutating any digit, sign,
    glued unit, or numeral system of an atomic quantity fails in both directions at every budget."""
    base = f"{sign}{n}{dec}{suffix}"
    muts = [
        f"{sign}{n + 1}{dec}{suffix}",
        f"{'+' if sign == '-' else '-'}{n}{dec}{suffix}",
        base.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")),
    ]
    if suffix in ("kg", "meters"):
        alt = "g" if suffix == "kg" else "grams"
        muts.append(f"{sign}{n}{dec}{alt}")
    for exact in (False, True):
        assert text_claims.present(
            schema.Present(schema.Text(base, k, exact_case=exact)),
            views.html(f"<p>{base}</p>"),
        )[0]
        for mut in muts:
            for claim, page in ((base, mut), (mut, base)):
                assert not text_claims.present(
                    schema.Present(schema.Text(claim, k, exact_case=exact)),
                    views.html(f"<p>{page}</p>"),
                )[0], (claim, page, k, exact)




_WHOLE_TOKEN_ROWS = [
    # claim, page text, verdict: a quantity token with its sign, currency or unit is compared whole
    ("$7", "7$", True),
    ("7$", "$7", True),
    ("$7", "$ 7", True),
    ("7 kg", "7 kg", True),
    ("-7", "+7", False),  # sign swap
    ("+7", "-7", False),
    ("-7", "7", False),  # missing sign
    ("$7", "7", False),  # missing currency
    ("7", "-7", False),  # extra sign
    ("7 kg", "7", False),  # missing unit
    ("7 kg", "7 g", False),  # letter unit
    ("7 kg", "7 mg", False),
    ("$7", "\u20ac7", False),  # another currency
    ("7", "7 kg", True),  # a bare number is found as the number of a standalone token
    ("7", "$7", True),
]


@pytest.mark.parametrize("n", ["7", "42", "1,250", "3.5"])
@pytest.mark.parametrize("claim, page, expected", _WHOLE_TOKEN_ROWS)
def test_a_quantity_with_its_sign_currency_or_unit_is_compared_whole(claim, page, expected, n):
    """Proposition: Atomic quantities never change under an edit (a token with its attached sign, currency or
    unit is compared whole; a currency sign before or after the number is one token)."""
    claim, page = claim.replace("7", n), page.replace("7", n)
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is expected, (claim, page, got, expected)


_LEADING_PERCENT_ROWS = [
    # claim, page text, budget, verdict: a percent sign before a number is punctuation, a trailing one is not
    ("%7", "7", 1, True),
    ("%7", "7", 0, False),
    ("%7", "%7", 0, True),
    ("%7", "8", 1, False),
    ("7%", "7", 0, False),
    ("7%", "7%", 0, True),
]

_BARE_NUMBER_EDGE_ROWS = [
    # bare-number claim, page text, verdict: a window may start or end beside a sign or spaced unit, never
    # inside a glued run of letters and digits
    ("7", "$7", True),
    ("7", "7%", True),
    ("7", "7 %", True),
    ("7", "7 kg", True),
    ("7", "kg 7", True),
    ("7", "7kg", False),
    ("7", "a7", False),
    ("7", "7a", False),
    ("7", "ab7cd", False),
    ("7", "kg7", False),
    ("7", "-7", False),
    ("7", "7.5", False),
]


@pytest.mark.parametrize("n", ["7", "42", "1,250"])
@pytest.mark.parametrize("claim, page, k, expected", _LEADING_PERCENT_ROWS)
def test_a_percent_sign_before_a_number_is_punctuation(claim, page, k, expected, n):
    """Proposition: Atomic quantities never change under an edit (a percent sign before a number is
    punctuation, not part of the quantity; only a trailing % attaches)."""
    claim, page = claim.replace("7", n), page.replace("7", n)
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is expected, (claim, page, k, got, expected)


@pytest.mark.parametrize("n", ["7", "42", "1250"])
@pytest.mark.parametrize("claim, page, expected", _BARE_NUMBER_EDGE_ROWS)
def test_a_bare_number_ends_beside_a_sign_or_unit_never_in_a_glued_run(claim, page, expected, n):
    """Proposition: Atomic quantities never change under an edit (a bare-number claim may start or end a
    window between a number and a sign or spaced unit attached to it, never inside a glued run of
    letters and digits)."""
    claim, page = claim.replace("7", n), page.replace("7", n)
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is expected, (claim, page, got, expected)


_ATOMIC_CELL_CLASSES = [
    ("quantity_digit", "val 12.34 ok", "val 12.35 ok"),
    ("quantity_separator", "val 1,240 ok", "val 1.240 ok"),
    ("sign", "net -5 total", "net 5 total"),
    ("unit", "mass 10kg ok", "mass 10mg ok"),  # a glued run is the quantity's unit; a spaced one is a word
    ("enclosed_numeral", "step ① done", "step ② done"),
    ("checkbox_state", "item ☑ done", "item ☐ done"),
    ("glued_edge", "code 40 ok", "code 40a ok"),
]


@given(
    st.sampled_from(_ATOMIC_CELL_CLASSES),
    st.sampled_from(["Words", "Cased"]),
    st.integers(0, 3),
)
def test_an_atomic_cell_never_passes_under_an_edit_at_any_budget(case, point, k):
    """An atomic cell (quantity, sign, unit, enclosed numeral, checkbox state, glued edge) fails at any k."""
    cls_name, gold, mutated = case
    exact = point == "Cased"
    assert text_claims.present(
        schema.Present(schema.Text(gold, k, exact_case=exact)), views.html(f"<p>{gold}</p>")
    )[0], cls_name
    assert not text_claims.present(
        schema.Present(schema.Text(gold, k, exact_case=exact)), views.html(f"<p>{mutated}</p>")
    )[0], (cls_name, point, k)


_NUMERAL_SYSTEMS = [
    ("ascii", "0123456789"),
    ("fullwidth", "０１２３４５６７８９"),
    ("arabic_indic", "٠١٢٣٤٥٦٧٨٩"),
    ("persian_ext_arabic_indic", "۰۱۲۳۴۵۶۷۸۹"),  # U+06F0..U+06F9 (Persian / Extended Arabic-Indic)
    ("devanagari", "०१२३४५६७८९"),
    ("bengali", "০১২৩৪৫৬৭৮৯"),
    ("tamil", "௦௧௨௩௪௫௬௭௮௯"),
    ("thai", "๐๑๒๓๔๕๖๗๘๙"),
    ("lao", "໐໑໒໓໔໕໖໗໘໙"),
    ("khmer", "០១២៣៤៥៦៧៨៩"),
    ("myanmar", "၀၁၂၃၄၅၆၇၈၉"),
]


def _trans_digits(s: str, digs: str) -> str:
    return s.translate(str.maketrans("0123456789", digs))


@given(
    st.sampled_from(_NUMERAL_SYSTEMS),
    st.sampled_from(_NUMERAL_SYSTEMS),
    st.integers(1, 9),
    st.integers(0, 9),
    st.integers(0, 9),
)
def test_decimal_numeral_systems_obey_the_same_quantity_laws_as_ascii_digits(sys_g, sys_o, a, b, c):
    """every numeral system obeys the same propositions internally; cross-system rejects."""
    name_g, digs_g = sys_g
    name_o, digs_o = sys_o
    g_num = f"{digs_g[a]}{digs_g[b]}.{digs_g[c]}"
    g_wrong = f"{digs_g[a]}{digs_g[b]}.{digs_g[(c + 1) % 10]}"
    o_num = f"{digs_o[a]}{digs_o[b]}.{digs_o[c]}"

    # Within-system invariance across all 6 text test types
    assert text_claims.present(
        schema.Present(schema.Text(f"val {g_num} ok", 1)), views.html(f"<p>val {g_num} ok</p>")
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Text(f"val {g_num} ok", 1)), views.html(f"<p>val {g_wrong} ok</p>")
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Text(f"val -{g_num} ok", 1)), views.html(f"<p>val {g_num} ok</p>")
    )[0]
    assert not text_claims.absent(
        schema.Absent(schema.Text(f"val {g_num} ok", 0)),
        views.html(f"<p>val {g_num} ok</p>"),
    )[0]
    assert text_claims.present(schema.Present(schema.Number(g_num)), views.html(f"<p>val {g_num} ok</p>"))[0]
    assert text_claims.order(
        text_claims.Order(f"val {g_num}", "tail", 0), views.html(f"<p>val {g_num}</p><p>tail</p>")
    )[0]
    assert repeat.repeat(
        repeat.Repeat(schema.Text(f"val {g_num}", 0), 2),
        views.html(f"<p>val {g_num}</p><p>val {g_num}</p>"),
    )[0]
    assert blank_fields.blank_after(
        blank_fields.BlankField(
            schema.Text(f"Field {g_num}:", 0),
            stops=(schema.Text("Next:", 0),),
        ),
        views.html(f"<p>Field {g_num}: ____</p><p>Next: x</p>"),
    )[0]

    # Cross-system: distinct numeral systems never match (fullwidth NFKC-folds to ASCII)
    same_family = name_g == name_o or {name_g, name_o} == {"ascii", "fullwidth"}
    if not same_family:
        assert not text_claims.present(
            schema.Present(schema.Text(f"val {g_num} ok", 0)), views.html(f"<p>val {o_num} ok</p>")
        )[0]
        assert not text_claims.present(
            schema.Present(schema.Number(g_num)), views.html(f"<p>val {o_num} ok</p>")
        )[0]

    # Superscript forms axis: caret exponent ($x^d$) vs <sup>d</sup> vs plain (xd) at folded & cased
    # must give the exact same verdict pattern in every numeral system as in ASCII.
    def _raised_pattern(dig: str) -> dict[tuple[str, str, str], bool]:
        forms = {"caret": f"$x^{dig}$", "sup": f"x<sup>{dig}</sup>", "plain": f"x{dig}"}
        return {
            (pt, k1, k2): text_claims.present(
                schema.Present(schema.Text(g, 0, exact_case=(pt == "Cased"))),
                views.html(f"<p>{h}</p>"),
            )[0]
            for pt in ("Words", "Cased")
            for k1, g in forms.items()
            for k2, h in forms.items()
        }

    assert _raised_pattern(digs_g[a]) == _raised_pattern(str(a)), (name_g, a)


@given(
    st.sampled_from(_OPB_SEVEN),
    st.sampled_from(["5.1", "5", "30.8"]),
    st.sampled_from(["5.5", "3", "25"]),
    _OPB_BLANKS,
    _OPB_BLANKS,
    _OPB_BLANKS,
    _OPB_BLANKS,
    st.integers(1, 6),
)
def test_a_changed_sign_or_operand_still_fails(sign, before, after, gl, gr, pl, pr, k):
    """Proposition: Atomic quantities never change under an edit (from test_operator_blanks.py — changed
    sign or digit fails)."""
    if "\n" in (pl, gl):
        return
    gold = f"was {before}{gl}{sign}{gr}{after} in b"
    other = _OPB_SEVEN[(_OPB_SEVEN.index(sign) + k) % len(_OPB_SEVEN)]
    assert not any(_opb_reads(gold, f"was {before}{pl}{other}{pr}{after} in b")), (gold, other)
    wrong = after[:-1] + str((int(after[-1]) + 1) % 10)
    assert not any(_opb_reads(gold, f"was {before}{pl}{sign}{pr}{wrong} in b")), (gold, wrong)


_SLASH_BOUND_CASES: list[tuple[str, bool, bool]] = [
    # (html, expect_023, expect_014) — direct slash-like characters
    ("<p>0.23/0.14</p>", True, True),
    ("<p>0.23\u20440.14</p>", True, True),
    ("<p>0.23\u22150.14</p>", True, True),
    ("<p>0.23\uff0f0.14</p>", True, True),
    ("<p>0.23\u29f80.14</p>", True, True),
    # HTML named & numeric entities (including leading zeros and semicolon-less forms)
    ("<p>0.23&sol;0.14</p>", True, True),
    ("<p>0.23&frasl;0.14</p>", True, True),
    ("<p>0.23&#47;0.14</p>", True, True),
    ("<p>0.23&#047;0.14</p>", True, True),
    ("<p>0.23&#47 0.14</p>", True, True),
    ("<p>0.23&#x2f;0.14</p>", True, True),
    ("<p>0.23&#X002F;0.14</p>", True, True),
    ("<p>0.23&#8260;0.14</p>", True, True),
    ("<p>0.23&#x2044;0.14</p>", True, True),
    ("<p>0.23&#8725;0.14</p>", True, True),
    ("<p>0.23&#x2215;0.14</p>", True, True),
    ("<p>0.23&#10744;0.14</p>", True, True),
    ("<p>0.23&#x29f8;0.14</p>", True, True),
    ("<p>0.23&#65295;0.14</p>", True, True),
    ("<p>0.23&#xff0f;0.14</p>", True, True),
    # Attributes vs text, closing tags, self-closing tags
    ('<p title="0.23/0.14">0.23 0.14</p>', True, True),
    ('<a href="https://example.com/0.23/0.14">0.23</a>', True, False),
    ('<img alt="0.23/0.14" src="x.png"/>', False, False),
    ("<p>0.23</p><p>0.14</p>", True, True),
    ("<p>0.23<br/>0.14</p>", True, True),
    ("<table><tr><td>0.23</td><td>0.14</td></tr></table>", True, True),
    ("<p>0.23/>0.14</p>", True, True),
    ("<p>0.23</p>", True, False),
    # Vulgar fractions
    ("<p>1\u00bd and 0.23\u215f0.14</p>", True, True),
]


@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize("html,expect_023,expect_014", _SLASH_BOUND_CASES)
def test_a_decimal_is_bounded_by_every_slash_form(point, html, expect_023, expect_014):
    """A decimal is bounded by every slash form (direct chars, HTML entities, vulgar fractions)."""
    exact = point == "Cased"
    v = views.html(html)
    assert text_claims.present(schema.Present(schema.Text("0.23", 0, exact_case=exact)), v)[0] is expect_023
    assert text_claims.present(schema.Present(schema.Text("0.14", 0, exact_case=exact)), v)[0] is expect_014
    assert not text_claims.present(schema.Present(schema.Text("0.24", 0, exact_case=exact)), v)[0]


_SLASH_NUMBERS = st.sampled_from(["0.23", "0.14", "5", "10", "12,5", "3.75", "2023"])

_SLASH_LEAD = st.sampled_from(["", "x ", "Ratio: "])

_SLASH_TAIL = st.sampled_from(["", " y", ", end"])


def _count_repeat_number(number: str, page: str) -> int:
    v = views.html(f"<p>{page}</p>")
    found = [k for k in range(10) if repeat.repeat(repeat.Repeat(schema.Number(number), k), v)[0]]
    (k,) = found
    return k




@given(_SLASH_NUMBERS, _SLASH_NUMBERS, _SLASH_LEAD)
def test_another_number_beside_a_slash_is_not_counted(a, b, lead):
    """A number beside a slash does not match a longer number with an extra digit."""
    longer = a + "7"
    for page in (
        f"{lead}{longer}/9999",
        f"{lead}{longer} / 9999",
        f"{lead}9999/{longer}",
        f"{lead}9999 / {longer}",
    ):
        with witness_check(locals()):
            assert _count_repeat_number(a, page) == 0, page


_SS_LEADS = ["", "0 , ", "a , ", "3 ; ", "x = ", "(", "Total: "]

_SS_SIGNS = ["-", "−", "+"]

_SS_NUMBERS = ["0", "5", "12", "3.5"]

_SS_BLANKS = [" ", "\t", "\n", "\r", "\u00a0", "\u2009", "\u202f", "\u2003", "\u3000"]


@given(
    st.sampled_from(_SS_LEADS),
    st.sampled_from(_SS_SIGNS),
    st.sampled_from(_SS_NUMBERS),
    st.lists(st.sampled_from(_SS_BLANKS), min_size=1, max_size=3).map("".join),
    st.booleans(),
)
def test_a_spaced_sign_passes_across_any_blank_and_fails_with_the_blank_removed(
    lead, sign, number, page_blank, exact
):
    """A spaced sign matches across any blank run of the fold and fails when the blank is removed."""
    p = schema.Present(schema.Text(f"{lead}{sign} {number}", 0, (), exact))
    assert text_claims.present(p, views.html(f"<p>{esc(f'{lead}{sign}{page_blank}{number}')}</p>"))[0]
    assert not text_claims.present(p, views.html(f"<p>{esc(f'{lead}{sign}{number}')}</p>"))[0]


_BD_CLAIMS = st.sampled_from(["47,5%", "12,5 μ", "3,75 kg", "0,36", "8,2 en 2020", "population 47,5% en"])

_BD_BRACKETS = st.sampled_from([("(", ")"), ("{", "}")])

_BD_LEAD = st.sampled_from(
    ["", "population ", "bis zu 10, an der Spitze ", "(in der Nähe 7—7,5 μ, ", "a (b) "]
)

_BD_TAIL = st.sampled_from(["", " en 2020", ". Next", " (1,5 μ)"])


@given(_BD_CLAIMS, _BD_BRACKETS, _BD_LEAD, _BD_TAIL)
def test_a_bracket_around_a_decimal_comma_number_never_changes_a_present_verdict(claim, brackets, lead, tail):
    """A closed bracket around a decimal-comma number never changes a present verdict."""
    test = schema.Present(schema.Text(claim, 0))
    plain = f"<p>{lead}{claim}{tail}</p>"
    assert text_claims.present(test, views.html(plain))[0], plain
    o, c = brackets
    wrapped = f"<p>{lead}{o}{claim}{c}{tail}</p>"
    assert text_claims.present(test, views.html(wrapped))[0], wrapped
    inner = f"<p>{lead}{o}x {claim}{tail}{c}</p>"
    assert text_claims.present(test, views.html(inner))[0], inner


@given(_BD_CLAIMS, _BD_BRACKETS, _BD_LEAD, st.integers(0, 3))
def test_a_different_number_in_a_bracket_still_fails(claim, brackets, lead, how):
    """A changed decimal-comma number inside a closed bracket still fails."""
    test = schema.Present(schema.Text(claim, 0))
    at = claim.index(",")
    bad = [
        claim[: at - 1] + str((int(claim[at - 1]) + 1) % 10) + claim[at:],
        claim[: at + 2] + "7" + claim[at + 2 :],
        claim.replace(",", ".", 1),
        claim.replace(",", ", ", 1),
    ][how]
    o, c = brackets
    assert not text_claims.present(test, views.html(f"<p>{lead}{bad}</p>"))[0], bad
    assert not text_claims.present(test, views.html(f"<p>{lead}{o}{bad}{c}</p>"))[0], bad


_NS_SIGNS = ["-", "−", "+", "±"]

_NS_CURRENCIES = ["$", "\u20ac", "\u00a3", "\u00a5", "", "USD"]

_NS_NUMBERS = ["5", "5.5", "1,000", "0,25"]

_NS_FRAMES = [("", ""), ("x ", ""), ("", " y"), ("Total: ", ", end"), ("(", ")")]

_NS_PLACES = ["before", "after", "before spaced", "after spaced"]

_NS_CUR_CHARS = [chr(c) for c in range(sys.maxunicode + 1) if unicodedata.category(chr(c)) == "Sc"]

_NS_SUFFIXES = (
    [
        f"{blank}{mark}"
        for mark in (*PERCENT_SIGNS, PER_MILLE, PER_TEN_THOUSAND, *_NS_CUR_CHARS)
        for blank in ("", *GROUP_SPACES)
    ]
    + ["\u00b0", "\u00b0C", " mg", "mg", " m/s", " \u03a9"]
    + [f"{blank}USD" for blank in ("", *GROUP_SPACES)]
)

_NS_FIRST = [
    "69.12",
    "5",
    "$5",
    "5%",
    "5\u2030",
    "\u20ac5",
    "5 mg",
    "5 USD",
    "1,000",
    "5\u00b0C",
    "5\u20ac",
    "5 \u20ac",
    "5 %",
    "5mg",
    "5 m\u00b2",
]

_NS_SECOND = ["6.11", "2", "0.178", "6.11%", "6.11\u2030", "6.11 mg"]

_NS_BLANKS = ["", " ", "\u00a0", "\u2009", "\u202f", "\n", " \n "]

_NS_SIGN_FRAMES = ["", "x ", "x", "Dose ", "Total: ", "a2 ", "B7 ", "a2 or "]

_NS_PROSE_BETWEEN = [
    "Group 9 error ",
    "9099 change ",
    "9 patients ",
    "Table 9 error ",
    "9009 temperature ",
    "Figure 9 tolerance ",
]


def _ns_page(lead: str, sign: str, cur: str, num: str, tail: str, place: str, box: str) -> str:
    gap = " " if cur and (cur == "USD" or "spaced" in place) else ""
    body = f"{sign}{cur}{gap}{num}" if place.startswith("before") else f"{sign}{num}{gap}{cur}"
    text = f"{lead}{body}{tail}"
    return f"<p>{text}</p>" if box == "p" else f"<table><tr><td>{text}</td></tr></table>"


@given(
    st.sampled_from(_NS_SIGNS),
    st.sampled_from(_NS_CURRENCIES),
    st.sampled_from(_NS_NUMBERS),
    st.sampled_from(_NS_FRAMES),
    st.sampled_from(_NS_PLACES),
    st.sampled_from(["p", "td"]),
)
def test_a_sign_before_a_number_or_its_currency_keeps_the_bare_number_out(sign, cur, num, frame, place, box):
    """A sign before a number or its currency keeps the bare number out."""
    lead, tail = frame
    signed = _ns_page(lead, sign, cur, num, tail, place, box)
    bare = _ns_page(lead, "", cur, num, tail, place, box)
    want_signed = cur == "USD" and place.startswith("before")
    for cls in (schema.Text, schema.Number):
        c = schema.Text(num, 0) if cls is schema.Text else schema.Number(num)
        with witness_check(locals()):
            assert text_claims.present(schema.Present(c), views.html(signed))[0] is want_signed
        with witness_check(locals()):
            assert text_claims.present(schema.Present(c), views.html(bare))[0]
        c_signed = schema.Text(sign + num, 0) if cls is schema.Text else schema.Number(sign + num)
        with witness_check(locals()):
            assert not text_claims.present(schema.Present(c_signed), views.html(bare))[0]


@pytest.mark.exhaustive
@given(
    st.sampled_from(["x", "dose", "error"]),
    st.sampled_from(["", " "]),
    st.sampled_from(["5", "5.2", "1,000"]),
)
def test_a_plus_minus_after_a_word_is_an_operator_only_before_a_plain_figure(word, blank, num):
    """After a word, ± before a figure with any currency/percent/unit suffix stays a signed quantity."""
    for suffix in _NS_SUFFIXES:
        page = f"<p>{word}{blank}\u00b1{num}{suffix}</p>"
        v = views.html(page)
        with witness_check(locals()):
            assert not text_claims.present(schema.Present(schema.Text(num, 0)), v)[0]
        with witness_check(locals()):
            assert not text_claims.present(schema.Present(schema.Number(num)), v)[0]
        with witness_check(locals()):
            assert not repeat.repeat(repeat.Repeat(schema.Text(num, 0), 1), v)[0]
        if blank:  # glued to the word, ± is a Sym of its own (reader.md: `x-5` is `x`, `-`, `5`), no sign
            with witness_check(locals()):
                assert text_claims.present(schema.Present(schema.Text(f"\u00b1{num}{suffix}", 0)), v)[0]






_CJK_NUMBERS = st.sampled_from(["1.115", "5795", "12.5", "0.36", "2023", "47", "3,456"])

_CJK_BEFORE = st.sampled_from(["市场", "の", "第", "約"])

_CJK_AFTER = st.sampled_from(["亿美元", "万", "千", "円", "个", "年", "人"])

_CJK_SPACES = st.sampled_from(["", " "])


@given(_CJK_NUMBERS, _CJK_BEFORE, _CJK_AFTER, _CJK_SPACES, st.sampled_from("abAxRT"), st.integers(0, 5))
def test_a_latin_letter_glued_to_a_number_still_does_not_bound_it(number, before, after, sp, letter, at):
    """A wrong digit beside CJK or a Latin letter glued to a number still fails."""
    test = schema.Present(schema.Number(number))
    digits = [i for i, c in enumerate(number) if c.isdigit()]
    i = digits[at % len(digits)]
    wrong = number[:i] + str((int(number[i]) + 1) % 10) + number[i + 1 :]
    assert not text_claims.present(test, views.html(f"<p>{before}{sp}{wrong}{sp}{after}</p>"))[0]
    assert not text_claims.present(test, views.html(f"<p>{before}{sp}{number}7{sp}{after}</p>"))[0]
    assert not text_claims.present(
        test, views.html(f"<p>{before}{sp}{letter}{number}{letter}{sp}{after}</p>")
    )[0]
    assert not text_claims.present(test, views.html(f"<p>{letter}{number}</p>"))[0]


_BEFORE_DECIMAL = [
    "",
    " ",
    "(",
    "[",
    "{",
    "+",
    "-",
    "−",
    "±",
    "$",
    "£",
    "€",
    "¥",
    "<",
    "=",
    "≈",
    "~",
    "×",
    "/",
    ":",
    '"',
    "%",
    "p<",
    "r=",
    " p = ",
]

_BEFORE_SEPARATOR = ["A", "(a)", "x)", "x]", "x}", "ab", "太原", "Ö", "Vol"]

_EQ_DIGITS = st.text(string.digits, min_size=1, max_size=8)

_EQ_SHOWN = st.text(string.ascii_lowercase, min_size=3, max_size=6)


@example(opening="", digits="79", shown="word")
@given(st.sampled_from(_BEFORE_DECIMAL), _EQ_DIGITS, _EQ_SHOWN)
def test_a_leading_raised_decimal_point_is_a_full_stop_in_either_order(opening, digits, shown):
    """leading raised dot · rejects . without args.equiv and matches under equiv."""
    for lead in ("", f"{shown} "):
        stop, raised = f"{lead}{opening}.{digits}", f"{lead}{opening}·{digits}"
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Text(stop, 0)), views.html(f"<p>{esc(raised)}</p>")
            )[0]
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Text(raised, 0)), views.html(f"<p>{esc(stop)}</p>")
            )[0]
        with equiv.using(equiv.of([["·", "."]])):
            with witness_check(locals()):
                assert text_claims.present(
                    schema.Present(schema.Text(stop, 0)), views.html(f"<p>{esc(raised)}</p>")
                )[0]
            with witness_check(locals()):
                assert text_claims.present(
                    schema.Present(schema.Text(raised, 0)), views.html(f"<p>{esc(stop)}</p>")
                )[0]
        with witness_check(locals()):
            assert text_claims.present(
                schema.Present(schema.Text(raised, 0)), views.html(f"<p>{esc(raised)}</p>")
            )[0]


@example(before="A", digits="1")
@given(st.sampled_from(_BEFORE_SEPARATOR), _EQ_DIGITS)
def test_a_raised_dot_after_a_letter_or_a_closing_bracket_is_not_a_decimal_point(before, digits):
    """A raised dot after a letter or closing bracket stays distinct from a full stop."""
    raised, stop = f"{before}·{digits}", f"{before}.{digits}"
    assert not text_claims.present(schema.Present(schema.Text(stop, 0)), views.html(f"<p>{esc(raised)}</p>"))[
        0
    ]
    assert not text_claims.present(schema.Present(schema.Text(raised, 0)), views.html(f"<p>{esc(stop)}</p>"))[
        0
    ]
    assert text_claims.present(schema.Present(schema.Text(raised, 0)), views.html(f"<p>{esc(raised)}</p>"))[0]


@example(whole="0", fraction="79", opening="")
@given(st.text(string.digits, min_size=1, max_size=4), _EQ_DIGITS, st.sampled_from(["", " ", "(", "£", "p<"]))
def test_a_number_test_reads_a_raised_dot_like_a_full_stop(whole, fraction, opening):
    """raised dot · rejects . without args.equiv and matches . with args.equiv."""
    n = schema.Present(schema.Number(f"{whole}.{fraction}"))
    assert not text_claims.present(n, views.html(f"<p>{esc(opening)}{whole}·{fraction}</p>"))[0]
    assert text_claims.present(n, views.html(f"<p>{esc(opening)}{whole}.{fraction}</p>"))[0]
    with equiv.using(equiv.of([["·", "."]])):
        assert text_claims.present(n, views.html(f"<p>{esc(opening)}{whole}·{fraction}</p>"))[0]


def test_raised_decimal_dot_matches_full_stop_only_with_args_equiv():
    """· vs . rejects by default and matches when declared via args.equiv."""
    for claim_s, html in (
        ("0.79", "<p>0·79</p>"),
        (".79", "<p>·79</p>"),
        ("p<.05", "<p>p&lt;·05</p>"),
        ("12.34", "<p>12·34</p>"),
    ):
        claim = schema.Present(schema.Text(claim_s, 0))
        with witness_check(locals()):
            assert not text_claims.present(claim, views.html(html))[0], (claim_s, html)
        with equiv.using(equiv.of([["·", "."]])):
            with witness_check(locals()):
                assert text_claims.present(claim, views.html(html))[0], (claim_s, html)


def _fraction_part_cases():
    for glyph, numerator, denominator in _vulgar_fraction_forms():
        for whole in ("", "7", "12"):
            yield glyph, numerator, denominator, whole


@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_a_number_inside_a_fraction_or_mixed_number_matches_on_its_own(point):
    """Whole part, numerator and denominator are each located alone, in every written form."""

    def present(claim, html):
        text = schema.Text(claim, 0, exact_case=point == "Cased")
        return text_claims.present(schema.Present(text), views.html(html))[0]

    for glyph, numerator, denominator, whole in _fraction_part_cases():
        lead = f"{whole} " if whole else ""
        forms = {
            "glyph": f"{whole}{glyph}",
            "fraction slash": f"{lead}{numerator}\u2044{denominator}",
            "slash": f"{lead}{numerator}/{denominator}",
            "TeX": rf"{whole}$\frac{{{numerator}}}{{{denominator}}}$",
        }
        parts = [p for p in (whole, numerator, denominator) if p]
        mutated = [part[:-1] + str((int(part[-1]) + 1) % 10) for part in parts]
        truncated = [part[:-1] for part in parts if len(part) > 1]
        joined = [a + b for a, b in itertools.permutations(parts, 2)]
        negatives = [c for c in dict.fromkeys(mutated + truncated + joined) if c and c not in parts]
        for name, form in forms.items():
            html = f"<p>{form}</p>"
            for claim in parts:
                got = present(claim, html)
                with witness_check(locals()):
                    assert got, (
                        f'Proposition "A number inside a fraction or mixed number matches on its '
                        f'own" broke at '
                        f"{point}: claim {claim!r} not found in {form!r} ({name})"
                    )
            for claim in negatives:
                got = present(claim, html)
                with witness_check(locals()):
                    assert not got, (
                        f'Proposition "A number inside a fraction or mixed number matches on its '
                        f'own" broke at '
                        f"{point}: claim {claim!r} wrongly found in {form!r} ({name})"
                    )


_UNIT_BLANK_QUANTITIES = {"integer": "12", "decimal": "3.14", "fraction denominator": "3/4"}

_UNIT_BLANK_AFTER = ["%", "€", "$"]

_UNIT_WORDS = ["kg", "ml", "cm", "mol", "GB"]  # a spaced unit word is a word: its blank is an ordinary blank

_UNIT_BLANK_BEFORE = ["€", "$"]


@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_in_a_claim_that_writes_a_quantity_and_its_percent_or_currency_sign_the_blank_between_them_is_free(
    point,
):
    """`%` or a currency sign matches with the one blank beside its quantity or without; a unit word does not
    (rule B: spaced it is a word, glued it is part of the quantity)."""

    def present(claim, html):
        text = schema.Text(claim, 0, exact_case=point == "Cased")
        return text_claims.present(schema.Present(text), views.html(html))[0]

    for name, quantity in _UNIT_BLANK_QUANTITIES.items():
        shapes = [(f"{quantity}{{b}}{u}", u) for u in _UNIT_BLANK_AFTER]
        shapes += [(f"{u}{{b}}{quantity}", u) for u in _UNIT_BLANK_BEFORE]
        for shape, unit in shapes:
            spaced, glued = shape.format(b=" "), shape.format(b="")
            for gold, page in ((spaced, glued), (glued, spaced), (spaced, spaced), (glued, glued)):
                got = present(gold, f"<p>a {page} b</p>")
                with witness_check(locals()):
                    assert got, (
                        'Proposition "In a claim that writes a quantity and its percent or currency sign '
                        'the blank between them is free" '
                        f"broke at {point}: "
                        f"claim {gold!r} not found in {page!r} ({name}, {unit!r})"
                    )
            for page in (shape.format(b=" x "), shape.format(b="x")):
                for gold in (spaced, glued):
                    got = present(gold, f"<p>a {page} b</p>")
                    with witness_check(locals()):
                        assert not got, (
                            'Proposition "In a claim that writes a quantity and its percent or currency sign '
                            f'the blank between them is free" broke at {point}: '
                            f"claim {gold!r} wrongly found in {page!r} ({name}, {unit!r}, a letter between)"
                        )
        for word in _UNIT_WORDS:
            spaced, glued = f"{quantity} {word}", f"{quantity}{word}"
            for gold, page in ((spaced, glued), (glued, spaced)):
                got = present(gold, f"<p>a {page} b</p>")
                with witness_check(locals()):
                    assert not got, f"claim {gold!r} wrongly found in {page!r} at {point} ({name}, unit word)"


@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_a_cell_seam_between_a_currency_sign_and_its_number_is_that_blank(point):
    """Proposition: One blank between a quantity and its unit is free in a claim that writes the unit. A cell
    seam between a currency sign and its number is the blank: the claim with the blank and the claim without
    it both find the cells."""

    def present(claim, html):
        text = schema.Text(claim, 0, exact_case=point == "Cased")
        return text_claims.present(schema.Present(text), views.html(html))[0]

    for quantity in ("12", "3.14", "1,240.50"):
        for sign in _UNIT_BLANK_BEFORE:
            page = f"<table><tr><td>a</td><td>{sign}</td><td>{quantity}</td></tr></table>"
            for gold in (f"{sign}{quantity}", f"{sign} {quantity}"):
                with witness_check(locals()):
                    assert present(gold, page), (gold, page, point)
            with witness_check(locals()):
                assert not present(f"{sign}x{quantity}", page), (sign, quantity, point)


_BARE_NUMBER_FOUND = ["${n}", "{n}%", "{n}‰", "{n}円", "{n} kg", "({n})", "{n}.", "x {n}"]

_BARE_NUMBER_NOT_FOUND = ["{n}kg", "{n}кг", "{n}a", "{n}th", "{n}G", "{n}mol", "a{n}"]


@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize("n", ["5", "42", "3.5"])
def test_a_bare_number_is_found_only_where_the_reader_makes_it_its_own_token(n, point):
    """Proposition: A bare number is found only as its own token. The number is found beside a currency
    sign, a percent sign, an unspaced CJK neighbour, a spaced unit or punctuation, and never inside a
    glued run of letters and digits (`5kg`, `5th`, `5G`, `a5`)."""

    def present(page):
        text = schema.Text(n, 0, exact_case=point == "Cased")
        return text_claims.present(schema.Present(text), views.html(f"<p>{page}</p>"))[0]

    for shape in _BARE_NUMBER_FOUND:
        page = shape.format(n=n)
        with witness_check(locals()):
            assert present(page), (n, page, point)
    for shape in _BARE_NUMBER_NOT_FOUND:
        page = shape.format(n=n)
        with witness_check(locals()):
            assert not present(page), (n, page, point)


_LETTER_RUNS = ["K", "Kg", "Kgs"]

_QUANTITY_NUMBERS = ["5", "0.05"]


@pytest.mark.parametrize("cased", [False, True])
@pytest.mark.parametrize("number", _QUANTITY_NUMBERS)
@pytest.mark.parametrize("letters", _LETTER_RUNS)
@pytest.mark.parametrize("spaced", [False, True])
@pytest.mark.parametrize("leading", [False, True])
def test_one_to_three_letters_beside_a_number_keep_their_case_at_every_point(
    leading, spaced, letters, number, cased
):
    """Proposition: Each fold family folds exactly the set it names (a one to three letter run glued to a
    number, on either side, is part of the quantity at every level: its case is exact at folded too; a
    spaced run is an ordinary word, whose case folds at folded, A6)."""
    blank = " " if spaced else ""

    def write(run):
        return f"{run}{blank}{number}" if leading else f"{number}{blank}{run}"

    gold, same, lower = write(letters), write(letters), write(letters.lower())
    text = schema.Text(gold, 0, exact_case=cased)
    with witness_check(locals()):
        assert text_claims.present(schema.Present(text), views.html(f"<p>{same}</p>"))[0]
        folds = spaced and not cased
        assert text_claims.present(schema.Present(text), views.html(f"<p>{lower}</p>"))[0] is folds


@pytest.mark.parametrize("cased", [False, True])
@pytest.mark.parametrize("budget", [1, 2])
@pytest.mark.parametrize("edit", ["insert", "delete", "substitute"])
@pytest.mark.parametrize("letters", ["Kg", "Kgs"])
@pytest.mark.parametrize("spaced", [False, True])
@pytest.mark.parametrize("leading", [False, True])
def test_a_letter_edit_in_a_run_beside_a_number_fails_at_every_budget(
    leading, spaced, letters, edit, budget, cased
):
    """Proposition: Each fold family folds exactly the set it names (the one to three letter run glued to a
    number is part of the quantity: inserting, deleting or substituting one of its letters fails at
    every budget; a spaced run is an ordinary word, so one letter edit costs one edit and passes from
    budget one)."""
    blank = " " if spaced else ""
    if edit == "insert" and spaced and len(letters) == 3:
        # the run grows to four letters across a blank: an ordinary word (proposition: a 4+ letter run is a
        # word)
        return
    changed = {"insert": letters + "x", "delete": letters[:-1], "substitute": letters[:-1] + "x"}[edit]

    def write(run):
        return f"{run}{blank}5" if leading else f"5{blank}{run}"

    text = schema.Text(write(letters), budget, exact_case=cased)
    with witness_check(locals()):
        got = text_claims.present(schema.Present(text), views.html(f"<p>{write(changed)}</p>"))[0]
        assert got is spaced


_FRACTIONS = {
    ("1", "2"): [
        "½",
        "1⁄2",
        "1/2",
        "$\\frac{1}{2}$",
        "\\(\\frac{1}{2}\\)",
        "¹⁄₂",
        "<sup>1</sup>/<sub>2</sub>",
    ],
    ("3", "4"): [
        "¾",
        "3⁄4",
        "3/4",
        "$\\frac{3}{4}$",
        "\\(\\frac{3}{4}\\)",
        "³⁄₄",
        "<sup>3</sup>/<sub>4</sub>",
    ],
}


@pytest.mark.parametrize("budget", [0, 1, 2])
@pytest.mark.parametrize("numbers", sorted(_FRACTIONS))
def test_a_fractions_numbers_never_match_the_number_written_without_its_bar(numbers, budget):
    """Proposition: A quantity is one atom (a fraction's bar is no edit: `12` is not `1/2` and `1/2` is not
    `12` in any spelling of the fraction, at any budget)."""
    flat = "".join(numbers)
    for form in _FRACTIONS[numbers]:
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Text(flat, budget)), views.html(f"<p>{form}</p>")
            )[0], (flat, form)
            assert not text_claims.present(
                schema.Present(schema.Text(form, budget)), views.html(f"<p>{flat}</p>")
            )[0], (form, flat)


@pytest.mark.parametrize("budget", [0, 1])
@pytest.mark.parametrize("numbers", sorted(_FRACTIONS))
def test_two_fractions_are_never_found_in_one(numbers, budget):
    """Proposition: A quantity is one atom (a claim of two fractions, `½½`, is not found in a page that writes
    one, in any spelling of either)."""
    for form in _FRACTIONS[numbers]:
        for other in _FRACTIONS[numbers]:
            if "<" in form or "<" in other:
                continue
            with witness_check(locals()):
                assert not text_claims.present(
                    schema.Present(schema.Text(form + other, budget)), views.html(f"<p>{other}</p>")
                )[0], (form + other, other)


_NUM_CONTEXTS = [
    "after_letter",
    "in_word",
    "after_number",
    "at_text_start",
    "after_hyphen",
    "after_rparen",
    "after_dot",
    "after_star",
    "after_bracket",
    "after_caret",
]


def _script_form_matrix(digs: str, d_idx: int, ctx: str, pt: str) -> dict[tuple[str, str], bool]:
    d = digs[d_idx]
    n10 = f"{digs[1]}{digs[0]}"
    if ctx == "after_letter":
        forms = {
            "caret": f"$x^{d}$",
            "sup": f"x<sup>{d}</sup>",
            "underscore": f"$x_{d}$",
            "sub": f"x<sub>{d}</sub>",
            "plain": f"x{d}",
        }
    elif ctx == "in_word":
        forms = {
            "caret": f"a$^{d}$b",
            "sup": f"a<sup>{d}</sup>b",
            "underscore": f"a$_{d}$b",
            "sub": f"a<sub>{d}</sub>b",
            "plain": f"a{d}b",
        }
    elif ctx == "after_number":
        forms = {
            "caret": f"${n10}^{d}$",
            "sup": f"{n10}<sup>{d}</sup>",
            "underscore": f"${n10}_{d}$",
            "sub": f"{n10}<sub>{d}</sub>",
            "plain": f"{n10}{d}",
        }
    elif ctx == "at_text_start":
        forms = {
            "caret": f"$^{d}$ ok",
            "sup": f"<sup>{d}</sup> ok",
            "underscore": f"$_{d}$ ok",
            "sub": f"<sub>{d}</sub> ok",
            "plain": f"{d} ok",
        }
    else:
        p = {
            "after_hyphen": "a-",
            "after_rparen": "a)",
            "after_dot": "a.",
            "after_star": "a*",
            "after_bracket": "a]",
            "after_caret": "a^",
        }[ctx]
        forms = {
            "caret": f"{p}$^{d}$",
            "sup": f"{p}<sup>{d}</sup>",
            "underscore": f"{p}$_{d}$",
            "sub": f"{p}<sub>{d}</sub>",
            "plain": f"{p}{d}",
        }
        if ctx == "after_caret":
            del forms["plain"]  # caret proposition: a digit typed after a caret is raised: no plain cell here
    exact = pt == "Cased"
    return {
        (k1, k2): text_claims.present(
            schema.Present(schema.Text(g, 0, exact_case=exact)),
            views.html(f"<p>{h}</p>"),
        )[0]
        for k1, g in forms.items()
        for k2, h in forms.items()
    }


@given(
    st.sampled_from(_NUMERAL_SYSTEMS),
    st.sampled_from(_NUM_CONTEXTS),
    st.sampled_from(["Words", "Cased"]),
    st.integers(1, 9),
)
def test_numeral_invariance_across_all_script_forms_and_contexts(system, ctx, pt, d_idx):
    """Full matrix: {caret, sup, underscore, sub, plain} x 7 contexts x {folded, cased} x 11 systems."""
    sys_name, digs = system
    categories = {
        "caret": "raised",
        "sup": "raised",
        "underscore": "lowered",
        "sub": "lowered",
        "plain": "plain",
    }
    matrix = _script_form_matrix(digs, d_idx, ctx, pt)
    ascii_matrix = _script_form_matrix("0123456789", d_idx, ctx, pt) if system[1] != "0123456789" else matrix
    with witness_check(locals()):
        assert matrix == ascii_matrix, (
            f'Proposition "The cased level keeps character case and script form; the folded level '
            f'folds them" '
            f"broke: the verdicts "
            f"of {sys_name} in {ctx} at {pt} differ from the ASCII digit's"
        )
    if ctx == "after_caret":
        return  # the expected verdicts after a TeX caret are the red row below (gap C19)
    for (gold_form, output_form), actual in matrix.items():
        expected = pt == "Words" or categories[gold_form] == categories[output_form]
        with witness_check(locals()):
            assert actual == expected, (
                f'Proposition "The cased level keeps character case and script form; the folded '
                f'level folds them" broke for '
                f"claim {sys_name} digit {digs[d_idx]!r} in {ctx}, form {gold_form}, "
                f"output form {output_form}, point {pt}: expected {expected}, got {actual}"
            )


def _trans_html_digits(html: str, digs: str) -> str:
    """Translate ASCII digits in HTML text nodes only, preserving tags (<...>) and entities (&...;)."""
    parts = re.split(r"(<[^>]+>|&[^;]+;)", html)
    return "".join(p if i % 2 else _trans_digits(p, digs) for i, p in enumerate(parts))


@pytest.mark.exhaustive
def test_every_number_bearing_witness_holds_across_all_eleven_numeral_systems():
    """Within-system invariance: translating both claim and html into any of 11 systems preserves matches."""
    witnesses = [
        (k, v)
        for k, v in ATOMIC_QUANTITY_EXAMPLES.items()
        if v.get("kind") in ("present.text", "present.number")
        and v.get("expect") is True
        and any(ch.isascii() and ch.isdigit() for ch in str(v.get("claim", "")))
        and "$" not in str(v.get("html", ""))
        and "<sup>" not in str(v.get("html", ""))
        and "<sub>" not in str(v.get("html", ""))
        and not any(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉" for ch in str(v.get("html", "")) + str(v.get("claim", "")))
    ]
    assert witnesses
    for sys_name, digs in _NUMERAL_SYSTEMS[1:]:
        for name, ex in witnesses[:40]:
            claim_s = _trans_digits(str(ex["claim"]), digs)
            html_s = _trans_html_digits(str(ex["html"]), digs)
            if ex["kind"] == "present.number":
                claim = schema.Present(schema.Number(claim_s))
            else:
                claim = schema.Present(
                    schema.Text(claim_s, int(ex.get("k", 0)), exact_case=ex.get("point") == "Cased")
                )
            with witness_check(locals()):
                assert text_claims.present(claim, views.html(html_s))[0], (sys_name, name, claim_s, html_s)


def test_cased_text_witnesses_for_numbers_hyphens_underscores_and_inline_math():
    """Re-expressed cased witnesses from retired verbatim: numbers, hyphens, underscores, and inline math."""

    def cased(gold: str, html: str, k: int = 0) -> bool:
        return text_claims.present(schema.Present(schema.Text(gold, k, exact_case=True)), views.html(html))[0]

    # Atomic numbers at k=2
    for got, want in (
        ("Net 12.5", "Net -12.5"),
        ("Rate 1,25", "Rate 1.25"),
        ("Rate 125", "Rate 1.25"),
        ("Rate 5", "Rate .5"),
        ("Rate .5", "Rate 5"),
        ("Net +.5", "Net -.5"),
    ):
        with witness_check(locals()):
            assert cased(want, f"<p>{want}</p>", 2)
        with witness_check(locals()):
            assert not cased(want, f"<p>{got}</p>", 2), (got, want)

    # Whitespace & word boundaries
    assert cased("Total 12 500", "<p>Total \n  12 500</p>")
    assert cased("Total 12 500", "<p>Total<br>12 500</p>")
    for got, want in (
        ("To tal 12 500", "Total 12 500"),
        ("Total 12500", "Total 12 500"),
        ("TotalDue", "Total Due"),
        ("into", "in to"),
        ("in to", "into"),
    ):
        with witness_check(locals()):
            assert not cased(want, f"<p>{got}</p>"), (got, want)

    # Line-end hyphens kept or joined
    for got in (
        "A self-aware system",
        "A self- aware system",
        "A self-\naware system",
        "A self-<br>aware system",
    ):
        with witness_check(locals()):
            assert cased("A self-aware system", f"<p>{got}</p>")
        with witness_check(locals()):
            assert cased("A selfaware system", f"<p>{got}</p>") is (got != "A self-aware system")

    for got, want in (
        ("resign the contract", "re-sign the contract"),
        ("re-sign the contract", "resign the contract"),
        ("A selfaware system", "A self-aware system"),
        ("foobar", "foo_bar"),
        ("foo_bar", "foobar"),
        ("foo bar", "foo_bar"),
    ):
        with witness_check(locals()):
            assert not cased(want, f"<p>{got}</p>"), (got, want)
        with witness_check(locals()):
            assert cased(want, f"<p>{want}</p>"), want

    # Hyphens after letters vs digits, and role changes
    for got, want in (
        ("Readings 10+12", "Readings 10-12"),
        ("x = - 5", "x = -5"),
        ("Strain COVID 19", "Strain COVID-19"),
        ("Δ+12", "Δ-12"),
        ("A+12", "A-12"),
    ):
        with witness_check(locals()):
            assert cased(want, f"<p>{got}</p>", 1), (got, want)
        with witness_check(locals()):
            assert not cased(want, f"<p>{got}</p>", 0), (got, want)
    assert cased("pages 10-12", "<p>pages 10–12</p>", 0)

    for got, want in (
        ("Rate 5", "Rate 5%"),
        ("Rate 5‰", "Rate 5%"),
        ("June 7, 2016", "June 7,2016"),
        ("Values 0.39,1.56", "Values 0.39, 1.56"),
        ("Unit kg -1", "Unit kg-1"),
        ("Unit dm-3", "Unit dm -3"),
        ("Sum 1 2", "Sum 1 +2"),
        ("12/05/2021", "12-05-2021"),
    ):
        for md in (0, 1, 2):
            with witness_check(locals()):
                assert not cased(want, f"<p>{got}</p>", md), (got, want, md)
        with witness_check(locals()):
            assert cased(want, f"<p>{want}</p>", 2)

    # A run of four or more underscores is a leader wherever it stands (laws.md: a leader is a run of four or
    # more of one repeated symbol): optional on both sides. Three are ordinary symbols.
    for got, want in (
        ("token", "token____"),
        ("set token now", "set token____ now"),
        ("token", "____token"),
    ):
        with witness_check(locals()):
            assert cased(want, f"<p>{got}</p>"), (got, want)
        with witness_check(locals()):
            assert cased(want, f"<p>{want}</p>"), want
    for got, want in (("foo bar", "foo___bar"), ("foobar", "foo___bar")):
        with witness_check(locals()):
            assert not cased(want, f"<p>{got}</p>"), (got, want)
        with witness_check(locals()):
            assert cased(want, f"<p>{want}</p>"), want
    for got in ("Name: ____", "Name: ", "Name:______ ", "Name: ____  ______"):
        with witness_check(locals()):
            assert cased("Name:", f"<p>{got}</p>"), got

    # Independent line-end hyphens & nine line-end hyphens
    for page, ok in (
        ("a module in b hyporeactivity c", True),
        ("a mod-ule in b hypo-reactivity c", True),
        ("a module in b hypo-reactivity c", True),
        ("a mod-ule in b hyporeactivity c", True),
        ("a mod ule in b hypo-reactivity c", False),
        ("a module in b hypo reactivity c", False),
        ("a module in b hypo-reactivityx c", False),
    ):
        with witness_check(locals()):
            assert cased("a mod-\nule in b hypo-\nreactivity c", f"<p>start {page} end</p>") is ok, page

    content = "".join(f"w{i}x-\ny{i} " for i in range(9)).strip()
    assert cased(content, f"<p>start {content.replace('-\n', '-')} end</p>")
    assert cased(content, f"<p>start {content.replace('-\n', '')} end</p>")

    # Inline math & formulas typed plainly vs LaTeX
    for page, ok in (
        ("see (p = 0.068) here", True),
        ("see ($p = 0.068$) here", True),
        ("see ( $p = 0.068$ ) here", True),
        ("see $(p = 0.068)$ here", True),
        ("see (p = $0.068$) here", True),
        ("see ($p = 0.069$) here", False),
        ("see ($p = 0.068$ x) here", False),
        ("see ($q = 0.068$) here", False),
    ):
        with witness_check(locals()):
            assert cased("see (p = 0.068) here", f"<p>start {page} end</p>") is ok, page

    for page, ok in (
        (r"SBP = $0.402 \times \text{body weight} + 90.8$", True),
        (r"$\text{SBP} = 0.402 \times \text{body weight} + 90.8$", True),
        (r"$SBP = 0.402 \times \text{body weight} + 90.8$", True),
        (r"$\text{SBP} = 0.403 \times \text{body weight} + 90.8$", False),
    ):
        with witness_check(locals()):
            assert cased("SBP = 0.402 × body weight + 90.8", f"<p>start {page} end</p>") is ok, page


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("2D-137", "2D-137", True),
        ("2D-137", "2d-137", False),  # a hyphen changes no compared form
        ("X-12-5KV", "x-12-5kv", False),
        ("2.4KV", "2.4kv", False),  # nor a decimal
        ("775nm", "775NM", False),  # glued: the case stays
        ("775nm", "775nm", True),
        ("775 nm", "775 NM", True),  # spaced: an ordinary word, folded at folded
        ("pcr", "Table 2 PCR", True),
        ("pcr", "Table 2PCR", False),  # glued: part of its number, no word of its own
    ],
)
def test_a_glued_units_case_is_decided_by_its_token_alone(claim, page, found):
    """Proposition: Atomic quantities never change under an edit (whether a glued unit keeps its letter
    case at Folded is decided by the token alone, the same for a claim and a page)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@given(
    st.sampled_from(["", "(", "-", "$"]), st.sampled_from(["·", "∙"]), st.sampled_from(["5", "25", "2480"])
)
def test_a_raised_dot_is_a_decimal_point_in_the_fold_only_between_two_digits(prefix, dot, digits):
    """raised dot ·/∙ does not fold to '.' in the folded level (only via args.equiv)."""
    assert chain.fold_text(f"{prefix}{dot}{digits}") == f"{prefix}{dot}{digits}".lower()
    assert chain.fold_text(f"2{dot}{digits}") == f"2{dot}{digits}"


_MATH_QUANTITIES = {
    "integer": ("427", ("428", "42")),
    "decimal": ("0.23", ("0.24", "0.2")),
    "grouped": ("12,345", ("12,346", "12,34")),
    "signed": ("-27", ("-28", "-2")),
}

_MATH_NUMBER_STRUCTURES = {
    "numerator": lambda number: rf"\frac{{{number}}}{{987654}}",
    "denominator": lambda number: rf"\frac{{987654}}{{{number}}}",
    "root argument": lambda number: rf"\sqrt{{{number}}}",
    "plain maths": lambda number: number,
}


@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize("shape", _MATH_QUANTITIES)
@pytest.mark.parametrize("structure", _MATH_NUMBER_STRUCTURES)
def test_a_number_in_maths_matches_the_same_number_in_prose(point, shape, structure):
    """The same quantity and digit mutations behave alike in prose and maths structures."""
    number, mutations = _MATH_QUANTITIES[shape]
    prose = f"<p>{number}</p>"
    output = f"<p>${_MATH_NUMBER_STRUCTURES[structure](number)}$</p>"
    for claim, expected in ((number, True), *((mutation, False) for mutation in mutations)):
        test = schema.Present(schema.Text(claim, 0, exact_case=point == "Cased"))
        for html in (prose, output):
            actual = text_claims.present(test, views.html(html))[0]
            with witness_check(locals()):
                assert actual == expected, (
                    f'Proposition "Same rendering, same verdict" broke for '
                    f"claim {claim!r} and output {html!r} ({structure}, {shape}, {point}): "
                    f"expected {expected}, got {actual}"
                )


def _vulgar_fraction_forms():
    for codepoint in range(sys.maxunicode + 1):
        glyph = chr(codepoint)
        decomposition = unicodedata.decomposition(glyph).split()
        if not decomposition or decomposition[0] != "<fraction>":
            continue
        linear = "".join(chr(int(part, 16)) for part in decomposition[1:])
        numerator, denominator = linear.split("⁄")
        if not denominator:
            # The fraction-numerator-one glyph supplies the numerator and bar only.
            denominator = "2"
            glyph += denominator
        yield glyph, numerator, denominator


@pytest.mark.parametrize("glyph,numerator,denominator", list(_vulgar_fraction_forms()))
@pytest.mark.parametrize("whole", ["", "1"])
@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_vulgar_fractions_match_their_rendered_forms(glyph, numerator, denominator, whole, point):
    """A vulgar fraction and its TeX and slash forms have the same verdict in both directions."""
    forms = {
        "glyph": f"{whole}{glyph}",
        "TeX": rf"{whole}$\frac{{{numerator}}}{{{denominator}}}$",
        "slash": f"{whole + chr(32) if whole else ''}{numerator}⁄{denominator}",
    }
    failures = []
    for claim_name, claim in forms.items():
        for output_name, output in forms.items():
            html = f"<p>{output}</p>"
            actual = text_claims.present(
                schema.Present(schema.Text(claim, 0, exact_case=point == "Cased")), views.html(html)
            )[0]
            if not actual:
                failures.append(
                    f'Proposition "Same rendering, same verdict" broke for '
                    f"claim {claim!r} ({claim_name}) and output {html!r} ({output_name}) at {point}"
                )
    assert not failures, "\n" + "\n".join(failures)


def _opb_reads(gold: str, page: str) -> list[bool]:
    html = "<p>" + page.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</p>"
    v = views.html(html)
    return [
        text_claims.present(schema.Present(schema.Text(gold, 0, exact_case=True)), v)[0],
        text_claims.present(schema.Present(schema.Text(gold, 0)), v)[0],
        repeat.repeat(repeat.Repeat(schema.Text(gold, 0), 1), v)[0],
    ]


@pytest.mark.parametrize("digits", ["\u1811\u1812", "\u0f21\u0f22", "\u1b51\u1b52", "\U0001d7ce\U0001d7cf"])
def test_every_decimal_numeral_system_is_atomic_within_itself(digits):
    """Proposition: Atomic quantities never change under an edit (every Nd numeral system, not eleven of
    them)."""
    changed = digits[:-1] + chr(ord(digits[-1]) + 1)
    with witness_check(locals()):
        assert text_claims.present(schema.Present(schema.Text(digits, 1)), views.html(f"<p>{digits}</p>"))[0]
        assert not text_claims.present(
            schema.Present(schema.Text(digits, 1)), views.html(f"<p>{changed}</p>")
        )[0]


@pytest.mark.parametrize(
    "claim,page,k,found",
    [
        ("5%", "5\ufe6a", 0, True),  # the fold runs before the quantity scan
        ("\u0665\u066a", "\u0665", 1, False),  # a percent sign of any script is part of its quantity
        ("\u0665\u0609", "\u0665", 1, False),
        ("5\u2031", "5", 1, False),
    ],
)
def test_a_percent_sign_of_any_script_is_part_of_its_quantity(claim, page, k, found):
    """Proposition: Atomic quantities never change under an edit (a percent or per-mille sign of any
    script)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)


@pytest.mark.parametrize("sign", ["$", "\u20b9", "\u20a9", "\u20ac", "\u058f", "\u0e3f"])
def test_the_number_loader_accepts_every_currency_sign_the_reader_glues(sign):
    """Proposition: Atomic quantities never change under an edit (one currency set: the loader accepts what
    the reader glues)."""
    with witness_check(locals()):
        mk_test("cur", "present", {"content": {"number": f"{sign}5"}})


_ONE_EDIT_RUN_ROWS = [
    ("5 meters", "5meters"),
    ("5meters", "5 meters"),
    ("5 kg", "5kg"),
    ("5kg", "5 kg"),
    ("p 0.05", "p0.05"),
    ("p0.05", "p 0.05"),
    ("No 5", "No5"),
    ("No5", "No 5"),
    ("Ch 3", "Ch3"),
    ("Ch3", "Ch 3"),
]


@pytest.mark.parametrize(
    "gold,out",
    [
        ("10kg", "10 kg"),
        ("10 kg", "10kg"),
        ("1\u00bdnM", "1\u00bd nM"),  # a fraction glyph is a number
        ("1\u00bd nM", "1\u00bdnM"),
        ("\u00bdnM", "\u00bd nM"),
        ("\u00bd nM", "\u00bdnM"),
        ("5kg", "5 kg"),
        ("5 kg", "5kg"),
        ("12USD", "12 USD"),
        ("kg 5", "kg5"),
        ("kg5", "kg 5"),
        ("5 KG", "5KG"),
        *_ONE_EDIT_RUN_ROWS,
    ],
)
@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_a_glued_and_a_spaced_unit_are_one_edit_apart(gold, out, point):
    """Proposition: a spaced run is an ordinary word and the blank between it and the number an ordinary
    blank, one edit when absent on one side (`10 kg` and `10kg` are not found at k=0, found from k=1)."""
    with witness_check(locals()):
        for k, expected in ((0, False), (1, True), (2, True), (3, True)):
            got = _html_found(gold, f"<p>{out}</p>", k, point == "Cased")
            assert got is expected, (gold, out, point, k)


@pytest.mark.parametrize(
    "claim,page",
    [("7a", ".7a"), ("5kg", ".5kg"), (".5kg", "5kg"), (".7a", "7a"), ("\u0667a", ".\u0667a")],
)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_the_point_of_a_decimal_without_its_integer_part_is_never_dropped_or_added(claim, page, k):
    """Proposition (reader.md, leading-dot decimal): `.5kg` is one quantity spelled with its point, so a
    budget can no longer drop it: `5kg` is not found in `.5kg`, nor `.5kg` in `5kg`, at any budget."""
    with witness_check(locals()):
        assert not _html_found(claim, f"<p>{page}</p>", k), (claim, page, k)


@pytest.mark.parametrize(
    "claim,page",
    [
        ("7a", "$7a"),
        ("$7a", "7a"),
        ("7a", "-7a"),
        ("-7a", "7a"),
        ("7a", "\u20ac7a"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_a_sign_leading_a_word_of_digits_and_letters_is_never_dropped_or_added(claim, page, k):
    """Proposition (reader.md: the whole run is one Word that starts with its sign, exact like the digits; A4
    signs are atomic): `7a` is not found in `-7a` or `$7a`, nor `$7a` in `7a`, at any budget."""
    with witness_check(locals()):
        assert not _html_found(claim, f"<p>{page}</p>", k), (claim, page, k)


_SIGNED_BESIDE_ROWS = [
    # (claim, page, found): the claim's number, with its sign, is compared whole; a currency sign, a percent
    # sign or a unit beside it on the page is free, signed or not
    ("-7", "-7%", True),
    ("-7%", "-7%", True),
    ("+7", "+7%", True),
    ("+7", "-7%", False),
    ("7", "-7%", False),
    ("-7", "7%", False),
    ("7", "7%", True),
    ("-7", "-$7", True),
    ("-7", "$-7", True),
    ("-7", "-7 kg", True),
    ("7", "-$7", False),
    ("$7", "-$7", False),
]


@pytest.mark.parametrize(("claim", "page", "found"), _SIGNED_BESIDE_ROWS)
def test_a_signed_number_is_compared_whole_and_what_stands_beside_it_is_free(claim, page, found):
    """Proposition (present-number.md: a currency sign, a percent sign or a unit beside the number is free;
    the sign is part of the number, laws.md atomic quantities): `-7` is found in `-7%` as `7` is in
    `7%`, and a number of the other sign is another number."""
    with witness_check(locals()):
        assert _html_found(claim, f"<p>{page}</p>", 0) is found, (claim, page)


_SUFFIX_ROWS = [
    (sign, claim)
    for sign in ("$", "\u20ac", "\u00a3")
    for claim in ("$", "%", "a", "b", "7a", "7", "$a", "7 a")
    if sign not in claim
]


@pytest.mark.parametrize(("sign", "claim"), _SUFFIX_ROWS)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_a_currency_sign_after_a_number_ends_its_token_as_a_percent_sign_does(sign, claim, k):
    """Proposition (reader.md: a suffix glued to the digits is `%`, `\u2030` or a currency sign; a suffix
    ends the
    token): the letters after `7$` are a word of their own, as after `7%`: the page `7$a` gives the verdicts
    of `7%a` for every claim that holds neither sign (`$` is found at one edit, `7a` is never found)."""
    with witness_check(locals()):
        got = _html_found(claim, f"<p>7{sign}a</p>", k)
        assert got == _html_found(claim, "<p>7%a</p>", k), (sign, claim, k)


def _latex_found(claim, display, delim="$"):
    page = display if delim == "html" else f"<p>{delim}{display}{delim}</p>"
    return text_claims.present(schema.Present(schema.Latex(claim)), views.html(page))[0]


def _text_found(claim, page, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]


_NUMERAL_EDGE_ROWS = [
    # base-failing rows (blank between systems)
    ("7\u0667", "7 \u0667", True),
    ("7 \u0667", "7\u0667", True),
    ("\u06677", "\u0667 7", True),
    ("\u0667 7", "\u06677", True),
    # only-witnesses: glued letters belong to the number they follow
    ("7", "7\u0667a", True),
    ("\u0667a", "7\u0667a", True),
]


_HYPHEN_AFTER_LETTER_ROWS = [
    ("-", "a-7", True),
    ("a-", "a-7", True),
    ("7", "a-7", True),
    ("-7", "a-7", False),
]


@pytest.mark.parametrize("claim,page,found", _HYPHEN_AFTER_LETTER_ROWS)
def test_a_hyphen_after_a_letter_is_its_own_cell_not_the_sign_of_the_number(claim, page, found):
    """Proposition: A hyphen after a letter is its own cell, not the sign of the number that follows."""
    with witness_check(locals()):
        assert _text_found(claim, page, 0, True) is found


_NARROW_SPACE_ROWS = [  # (claim, display, found) as prose pages, both ways
    ("1000", "1\u2009000", True),
    ("1000", "1\u202f000", True),
    ("22", "2\u20092", True),
    ("22", "2\u202f2", True),
    ("1\u2009000", "1\u202f000", True),
    ("1,000", "1\u2009000", False),
    ("1 000", "1\u2009000", False),
    ("\u0661\u0662", "\u0661\u2009\u0662", True),
]

_WIDE_SPACE_ROWS = [
    ("22", "2\u00a02", False),
    ("22", "2 2", False),
    ("22", "2\u20032", False),
    ("1 234", "1\u00a0234", True),
]

_MATH_SPACE_ROWS = [  # (claim, display, found) as maths spans, both ways
    ("22", r"2\,2", True),
    ("22", r"2\:2", True),
    ("22", r"2\thinspace 2", True),
    ("22", r"2\medspace 2", True),
    ("22", r"2\;2", False),
    ("22", r"2\ 2", False),
    ("22", "2~2", False),
    # spacing commands that stand together draw one gap of their widths added, a negative one included
    # (`\\!` is -3mu, `~` is 6mu): `\\!~` draws 3mu, a narrow space
    ("22", r"2\!~2", True),  # RED today: `\!` is dropped, so the gap is 6mu
    ("2~2", r"2\!~2", False),  # RED today
    ("22", r"2\quad 2", False),
    ("22", r"2\enspace 2", False),
    (r"2\,2", "22", True),
    (r"2\;2", "22", False),
]


@pytest.mark.parametrize("claim,page,found", _NARROW_SPACE_ROWS + _WIDE_SPACE_ROWS)
def test_a_narrow_space_between_digits_joins_them_and_a_wide_one_ends_the_run(claim, page, found):
    """Proposition: A narrow space between digits joins them and a wide one ends the run."""
    with witness_check(locals()):
        assert _text_found(claim, page, 0, True) is found and _text_found(page, claim, 0, True) is found


@pytest.mark.parametrize("claim,display,found", _MATH_SPACE_ROWS)
def test_a_narrow_space_between_digits_joins_them_in_maths_and_a_wide_one_ends_the_run(claim, display, found):
    """Proposition: A narrow space between digits joins them and a wide one ends the run (maths)."""
    with witness_check(locals()):
        assert _latex_found(claim, display) is found and _latex_found(display, claim) is found


@pytest.mark.parametrize(
    "kind,a,b",
    [("row", r, None) if isinstance(r, tuple) else r for r in _NUMERAL_EDGE_ROWS]
    + [("pair", sys_a, sys_b) for sys_a in _NUMERAL_SYSTEMS for sys_b in _NUMERAL_SYSTEMS],
)
def test_a_change_of_digit_system_inside_a_digit_run_is_a_token_edge_in_both_directions(kind, a, b):
    """Proposition "A number is read as spelled, never by value" (P11): a digit run is the digits of one
    numeral system, so a change of system inside a run is a token edge."""
    if kind == "row":
        claim, page, found = a
        with witness_check(locals()):
            assert _text_found(claim, page, 0, True) is found
        return
    sys_a, sys_b = a, b
    from omni_parse_bench.reading import reader

    name_a, digs_a = sys_a
    name_b, digs_b = sys_b
    if name_a == name_b or {name_a, name_b} == {"ascii", "fullwidth"}:
        return  # (a fullwidth digit is the ASCII digit's width form, folded before the run is read)
    a, b = digs_a[3], digs_b[7]
    for page, sep in ((f"{a}{b}", ""), (f"{a}.{b}", ".")):
        toks = [(t.cls, t.canon) for t in reader.tokenize(page)]
        with witness_check(locals()):
            fold = lambda x: unicodedata.normalize("NFKC", x)  # noqa: E731  (the reader reads a fullwidth digit as ASCII)
            assert ("Qty", fold(a)) in toks and ("Qty", fold(b)) in toks, (page, sep, toks)
            assert ("Qty", fold(page)) not in toks, (page, sep, toks)
        for claim in (a, b):
            for point in (False, True):
                with witness_check(locals()):
                    assert text_claims.present(
                        schema.Present(schema.Text(claim, 0, exact_case=point)),
                        views.html(f"<p>{page}</p>"),
                    )[0], (claim, page, point)


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
def test_a_sign_after_a_percent_with_no_number_before_it_is_a_sign(k, point):
    """Proposition "A bare number may cut at its sign": a leading percent sign is punctuation, so the sign
    after it is the number's (`-7` is found in `%-7`); with a number before the percent (`5%-7`) the
    dash is binary."""

    def found(claim, page):
        arg = schema.Present(schema.Text(claim, k, exact_case=point))
        return text_claims.present(arg, views.html(f"<p>{page}</p>"))[0]

    assert found("-7", "%-7") and found("-7", "a%-7")
    assert not found("-7", "5%-7")


_QUANTITY_RULE_ROWS = [
    ("-3", "(-3)", True),
    ("-3", "x -3", True),
    ("-3", "\u3002-3", True),
    ("-3", "a-3", False),  # after a letter the dash is a hyphen
    (".5", ".5", True),
    (".5", "0.5", False),
    ("0.5", ".5", False),
    ("5", ".5", False),
    ("3\u5343\u4e07", "3\u5343\u4e07", True),
    ("3\u5343", "3\u5343\u4e07", False),  # a glued magnitude run is one quantity
    ("\u4e07", "3\u5343\u4e07", False),
    ("5kg-1", "5kg<sup>-1</sup>", True),  # a glued unit's exponent, written two ways
    ("1s", "M<sup>-1</sup>s", False),  # after an exponent a unit word is the next unit
    ("5 kg-1", "5kg-1", False),  # a spaced run is a word
]


@pytest.mark.parametrize(
    "claim,page,found", _QUANTITY_RULE_ROWS, ids=[str(i) for i in range(len(_QUANTITY_RULE_ROWS))]
)
def test_a_quantity_rule_row_holds(claim, page, found):
    """Proposition: Atomic quantities never change under an edit (a sign before a number, a decimal without
    its integer part, a glued run of magnitude characters, a unit exponent)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


_SPACED_SIGN_ROWS = [
    ("5", "net \u2212 5", 0, True),  # the sign is its own cell, so the bare number is found
    ("net 5", "net \u2212 5", 0, False),
    ("net 5", "net \u2212 5", 1, True),
    # an attached sign is compared whole with its quantity (laws.md#quantities-match-atomically), a spaced
    # sign after a value is a
    # binary Sym (reader.md#what-a-quantity-is): the two never match, at any budget
    ("net \u22125", "net \u2212 5", 0, False),
    ("net \u22125", "net \u2212 5", 1, False),
    ("net \u22125", "net \u2212 5", 2, False),
    ("net \u22125", "net \u2212 5", 3, False),
    ("net \u2212 5", "net \u22125", 0, False),
    ("net \u2212 5", "net \u22125", 1, False),
    ("net \u2212 5", "net \u22125", 2, False),
    ("net \u2212 5", "net \u22125", 3, False),
    ("loss \u22125%", "loss \u2212 5%", 0, False),
    ("loss \u22125%", "loss \u2212 5%", 1, False),
    ("loss \u22125%", "loss \u2212 5%", 2, False),
    ("loss \u22125%", "loss \u2212 5%", 3, False),
    ("loss \u2212 5%", "loss \u22125%", 0, False),
    ("loss \u2212 5%", "loss \u22125%", 1, False),
    ("loss \u2212 5%", "loss \u22125%", 2, False),
    ("loss \u2212 5%", "loss \u22125%", 3, False),
    ("USD \u22125", "USD \u2212 5", 0, False),
    ("USD \u22125", "USD \u2212 5", 1, False),
    ("USD \u22125", "USD \u2212 5", 2, False),
    ("USD \u22125", "USD \u2212 5", 3, False),
    ("USD \u2212 5", "USD \u22125", 0, False),
    ("USD \u2212 5", "USD \u22125", 1, False),
    ("USD \u2212 5", "USD \u22125", 2, False),
    ("USD \u2212 5", "USD \u22125", 3, False),
    ("\u22125", "$ \u22125", 0, True),  # after a currency sign the sign has no left operand
    ("\u22125", "(\u2212 5)", 0, False),  # after a bracket it binds, and its blank costs one edit
    ("\u22125", "(\u2212 5)", 1, True),
    ("x + 1", "$x+1$", 0, True),
    ("$x+1$", "x + 1", 0, True),
    ("body weight + 90.8", "$\\text{body weight} + 90.8$", 0, True),
    ("$\\text{body weight} + 90.8$", "body weight + 90.8", 0, True),
]


@pytest.mark.parametrize(
    "claim,page,k,found", _SPACED_SIGN_ROWS, ids=[str(i) for i in range(len(_SPACED_SIGN_ROWS))]
)
def test_a_spaced_sign_is_binary_after_a_value(claim, page, k, found):
    """Proposition: A sign before a number is a sign or a hyphen by what stands before it (a spaced sign
    after a letter, word, quantity or closing bracket is its own cell)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)


_SIGN_BLANK_ROWS = [
    ("5 %", "5%", True),
    ("5%", "5 %", True),
    ("$ 5", "$5", True),
    ("5 \u5186", "5\u5186", True),
    ("5\u5186", "5 \u5186", True),
    ("5 kg", "5kg", False),
    ("5kg", "5 kg", False),
    ("5 \u5343\u4e07", "5\u5343\u4e07", False),
    ("5\u5343\u4e07", "5 \u5343\u4e07", False),
    ("2100 \u4e07", "2100\u4e07", False),
]


@pytest.mark.parametrize(
    "claim,page,found", _SIGN_BLANK_ROWS, ids=[str(i) for i in range(len(_SIGN_BLANK_ROWS))]
)
def test_the_blank_before_a_sign_is_free_and_before_a_word_is_not(claim, page, found):
    """Proposition: In a claim that writes a quantity and its percent or currency sign the blank between
    them is free (a letter run or a magnitude spaced from its number is a word, whose blank is an
    ordinary blank)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


_LINEAR_FRACTIONS = [
    ("1/2", "\u00bd", True),
    ("1/2", "$\\frac{1}{2}$", True),
    ("\u00bd", "1/2", True),
    ("\u00bd", "$\\frac{1}{2}$", True),
    ("\\frac{1}{2}", "1/2", True),
    ("a/b", "$\\frac{a}{b}$", True),
    ("(ab)/c", "$\\frac{ab}{c}$", True),
    ("\\frac{ab}{c}", "(ab)/c", True),
    ("ab/c", "$\\frac{ab}{c}$", False),
    ("22/x", "$2\\frac{2}{x}$", False),
]


@pytest.mark.parametrize("claim,page,found", _LINEAR_FRACTIONS, ids=[str(i) for i in range(10)])
def test_a_fraction_written_in_its_linear_notation_is_the_fraction(claim, page, found):
    """Proposition: A fraction written in its linear notation is the fraction (A2: a standard linear
    notation is the same content as the structure)."""
    html = f"<p>{page}</p>"
    if claim.startswith("\\"):
        test = mk_test("linear_frac", "present", {"content": {"latex": claim}})
        got = {v.id: v.result for v in scorer.score({"html": html}, [test])}["linear_frac"] == "pass"
    else:
        got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(html))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


def _html_found(claim, html, k=0, case=False):
    return text_claims.present(schema.Present(schema.Text(claim, k, exact_case=case)), views.html(html))[0]


@given(
    st.integers(1, 999),
    st.text("abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=8),
    st.sampled_from(["after", "before"]),
)
def test_any_length_glued_letter_run_keeps_case_and_is_one_blank_from_spaced(n, word, side):
    """Proposition: Every letter run glued to a number, on either side and of any length, is part of the
    quantity or code token (A4), keeps its case at every level (A6), and is one blank edit from its spaced
    form (D3)."""
    glued = f"{n}{word}" if side == "after" else f"{word}{n}"
    spaced = f"{n} {word}" if side == "after" else f"{word} {n}"
    glued_upper = f"{n}{word.upper()}" if side == "after" else f"{word.upper()}{n}"
    for point in (False, True):
        for a, b in ((glued, spaced), (spaced, glued)):
            assert not _html_found(a, f"<p>{b}</p>", 0, point), (a, b, point)
            assert _html_found(a, f"<p>{b}</p>", 1, point), (a, b, point)
        assert not _html_found(glued, f"<p>{glued_upper}</p>", 0, point), (glued, glued_upper, point)
        assert not _html_found(glued_upper, f"<p>{glued}</p>", 0, point), (glued, glued_upper, point)


_SLASH_CHAIN_ROWS = [  # (claim, page, found at folded, found at cased), k = 0
    ("2024", "12/03/2024", False, False),  # a chain of integers joined by typed slashes is one token
    ("2", "1/2/3", False, False),
    ("12/03/2024", "12/03/2024", True, True),
    ("\u00bd", "1/2", True, True),  # a fraction glyph is its fraction
    ("1/2", "\u00bd", True, True),
    ("1\u00bd", "1 1/2", True, True),
    ("1 1/2", "1\u00bd", True, True),
]


@pytest.mark.parametrize("claim,page,words,cased", _SLASH_CHAIN_ROWS)
def test_a_chain_of_typed_slashes_is_one_token_and_a_fraction_glyph_is_its_fraction(
    claim, page, words, cased
):
    """Proposition: Atomic quantities never change under an edit (integers joined by typed slashes, three or
    more, are one atomic token; a fraction glyph is the fraction it draws)."""
    with witness_check(locals()):
        assert _html_found(claim, f"<p>{page}</p>", 0, False) is words
        assert _html_found(claim, f"<p>{page}</p>", 0, True) is cased


@pytest.mark.parametrize("gold,out", [("1\u00bd nM", "1\u00bdmM"), ("\u00bdnM", "\u00bd mM")])
def test_a_changed_letter_after_a_fraction_glyph_is_never_found(gold, out):
    """Proposition: a unit's letters are exact (`10 kg` is not `10 mg`): the blank is one edit, the letter
    none."""
    with witness_check(locals()):
        for k in (0, 1, 2, 3):
            got = text_claims.present(schema.Present(schema.Text(gold, k)), views.html(f"<p>{out}</p>"))[0]
            assert not got, (gold, out, k)


_TRAILING_HYPHEN_ROWS = [  # (claim, page, k, found)
    ("7-", "<p>7-</p>", 0, True),
    ("7-", "<p>7</p>", 0, False),
    ("7-", "<p>7</p>", 1, True),
    ("7-", "<p>7.</p>", 1, True),
    ("7-", "<p>7$</p>", 0, False),
    ("7-", "<p>7$</p>", 1, False),  # A4 + D14: 7$ is a currency quantity atom; 7- never matches inside it
    ("7,", "<p>7$</p>", 1, False),
    ("7-", "<p>7a</p>", 1, False),
    ("7-", "<p>77</p>", 1, False),
]


@pytest.mark.parametrize("level", ["Words", "Cased"])
@pytest.mark.parametrize("claim, page, k, found", _TRAILING_HYPHEN_ROWS)
def test_a_hyphen_after_a_number_with_nothing_after_it_is_a_plain_mark(claim, page, k, found, level):
    """Proposition: A hyphen after a number with nothing after it is a plain mark like the stop after a number
    (it has no right operand, so it is no sign): a bare number may end before it, and the mark costs one
    edit when the page does not write it."""
    got = chain.match(chain.tokens_of_gold(claim), chain.tokens_of_output(page), level, k)
    assert bool(got) is found


_SIGNS = ["-", "\u2212", "+"]
# left context -> (left text, has a left operand, glued left letter or digit)
_LEFT = {
    "start": ("", False, False),
    "value": ("net ", True, False),
    "letter": ("a", True, True),
    "digit": ("1", True, True),
    "currency": ("$", False, False),
    "currency-blank": ("$ ", False, False),
    "open": ("(", False, False),
    "cjk": ("\u3002", False, False),
}


def _sc_found(claim, page, k=0):
    arg = schema.Present(schema.Text(claim, k, exact_case=True))
    return text_claims.present(arg, views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("sign", _SIGNS)
@pytest.mark.parametrize("left", list(_LEFT))
def test_a_sign_glued_to_a_digit_is_decided_by_its_left_operand(left, sign):
    """Definition: Role of a sign character (D13): glued to a digit with no left operand it is the number's
    sign; glued after a letter or digit it is a hyphen cell and the digit its own number; after a value and
    a blank the attached sign belongs to its number."""
    text, operand, glued = _LEFT[left]
    page = f"{text}{sign}7"
    with witness_check(locals()):
        if glued:
            assert _sc_found("7", page) and not _sc_found(f"{sign}7", page), page
        else:
            assert _sc_found(f"{sign}7", page) and not _sc_found("7", page), page


@pytest.mark.parametrize("sign", _SIGNS)
@pytest.mark.parametrize("left", list(_LEFT))
def test_a_sign_before_a_blank_and_a_digit_is_decided_by_its_left_operand(left, sign):
    """Definition: Role of a sign character (D13): after a left operand and a blank the sign is a binary
    cell (the bare number is found, the signed number never); with no left operand it is a bound sign whose
    blank costs one edit; a hyphen at the start of a line followed by content is the list bullet."""
    text, operand, glued = _LEFT[left]
    page = f"{text}{sign} 7"
    with witness_check(locals()):
        if glued:  # a hyphen cell, a blank, then the number: the number is found, the signed number is not
            assert _sc_found("7", page) and not _sc_found(f"{sign}7", page), page
        elif operand:
            assert _sc_found("7", page) and not _sc_found(f"{sign}7", page, 3), page
        elif left == "start" and sign == "-":
            assert _sc_found("7", page) and not _sc_found("-7", page), page
        else:
            assert not _sc_found(f"{sign}7", page, 0) and _sc_found(f"{sign}7", page, 1), page


@pytest.mark.parametrize("sign", _SIGNS)
@pytest.mark.parametrize("left", ["start", "value", "currency-blank", "open"])
def test_a_sign_followed_by_nothing_is_its_own_symbol_cell(left, sign):
    """Definition: Role of a sign character (D13): followed by nothing the character is never a sign: the
    claim of the character alone finds it."""
    text = _LEFT[left][0]
    page = f"{text}{sign}"
    with witness_check(locals()):
        assert _sc_found(sign, page), page


_CURRENCY = ["$", "\u20ac", "\u00a3", "\u00a5", "\u5186", "\u5143", "\u5713", "\u5706", "\uc6d0"]
_ARRANGE = ["{c}10", "{c} 10", "10{c}", "10 {c}"]


@pytest.mark.parametrize("gold", _ARRANGE)
@pytest.mark.parametrize("page", _ARRANGE)
@pytest.mark.parametrize("c", _CURRENCY)
def test_a_currency_and_its_number_are_one_atom_whatever_the_position(c, page, gold):
    """Definition: Currency and unit position (D14): a currency sign and its number are one atom whichever
    side the sign stands and whether or not a blank separates them."""
    with witness_check(locals()):
        assert _sc_found(gold.format(c=c), page.format(c=c)), (gold, page)


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("5 %", "5%", True),
        ("5%", "5 %", True),
        ("5 kg", "5kg", False),
        ("5kg", "5 kg", False),
        ("2100 \u4e07", "2100\u4e07", False),
        ("2100\u4e07", "2100 \u4e07", False),
    ],
)
def test_the_blank_before_a_percent_is_free_and_before_a_unit_or_a_magnitude_is_not(claim, page, found):
    """Definition: Currency and unit position (D14): a percent sign's blank is free, a unit word's or a
    magnitude's is not."""
    with witness_check(locals()):
        assert _sc_found(claim, page) == found, (claim, page)


UNIT_SYMBOL_ROWS = [
    # one row per character class (a-7, - 7, -7%, $.7, 7$., $7a)
    ("a7", "a-7", "cased", 0, False),
    ("7", "- 7", "cased", 0, True),
    ("-7", "-7%", "cased", 0, True),
    (".7", "$.7", "cased", 0, True),
    ("7.", "7$.", "cased", 0, False),
    ("7a", "$7a", "cased", 0, False),
]


def test_unit_symbol_law_over_generator():
    """Proposition: `%` and a currency sign form the same quantity atom, while `-` and `.` keep their
    role by context."""
    from hypothesis import given, settings
    from hypothesis import strategies as st

    @settings(derandomize=True, max_examples=60, deadline=None)
    @given(
        st.sampled_from(["$", "€", "%", "‰"]),
        st.sampled_from(["7", "-7", ".7"]),
        st.booleans(),
        st.integers(0, 2),
    )
    def check(sym, num, suffix, k):
        page = f"{num}{sym}" if suffix else f"{sym}{num}"
        if not suffix and sym in ("%", "‰"):
            return  # leading % is punctuation
        for exact in (False, True):
            assert text_claims.present(
                schema.Present(schema.Text(num, k, exact_case=exact)), views.html(f"<p>{page}</p>")
            )[0]

    check()


@pytest.mark.parametrize("claim,page,level,k,found", UNIT_SYMBOL_ROWS)
def test_unit_symbol_row(claim, page, level, k, found):
    view = views.html(f"<p>{page}</p>")
    text = schema.Text(claim, k, exact_case=(level == "cased"))
    assert text_claims.present(schema.Present(text), view)[0] is found
