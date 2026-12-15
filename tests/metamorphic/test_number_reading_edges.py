"""Number-reading edges found by an edge search: a raised digit glyph never raises (M315), a trailing
currency after a grouped number (M316) and a signed exponent after a one-letter unit word (M317),
the blank after a colon (M329) and a unit chain's case under exact_case (M334)."""

import re

from hypothesis import example, given, settings
from hypothesis import strategies as st

from metamorphic.test_fold_steps_and_table_rules import claim_verdicts
from metamorphic.common import HOLDS, more_evidence, passes, relation

from omni_parse_bench.scorers.unit_tests import repeat, text_claims

SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=5)
LETTERS = st.text(alphabet="ABKXcm", min_size=1, max_size=4)
RAISED = st.one_of(
    st.just("$^{{{d}}}$"),
    st.just("<sup>{d}</sup>"),
    st.just("{g}"),
    st.just("$^{{{d}}}$ "),
    st.just(" $^{{{d}}}$"),
)


def _raise(form: str, d: str) -> str:
    return form.format(d=d, g=SUP[int(d)])


@relation(
    HOLDS,
    domain="a letter run, a digit run with one digit raised (TeX, `<sup>`, glyph) or the gold written with "
    "raised digits, after a hyphen or not; as gold and as page, for present, repeat, order and absent",
)
@example("KK", "", "000", 0, "$^{{{d}}}$", "x - ", "Center - ", False)  # the page that raised ValueError
@settings(max_examples=25, deadline=None)
@given(
    LETTERS,
    DIGITS,
    DIGITS,
    st.integers(0, 9),
    RAISED,
    st.sampled_from(["", "x - ", ": ", "ab - "]),
    st.sampled_from(["", "x - ", "Center - ", ": "]),
    st.booleans(),
)
def test_a_raised_digit_never_raises_an_error(letters, head, tail, d, form, page_lead, gold_lead, glyph_gold):
    """A gold and a page made of letters and digit runs, either with a digit written raised
    (`$^{0}$`, `<sup>0</sup>`,
    a superscript glyph), are read by `present`, `repeat`, `order` and `absent` without an error, whichever is
    the gold and whichever the page (a page with another lead-in than the gold included); the raised
    `0` inside a
    digit run after a hyphen is read as the page reads any raised digit. [M315]
    Why it matters for a score: a page that raised an error would score no test at all."""
    plain = f"{gold_lead}{letters}{head}{d}{tail}"
    raised = f"{page_lead}{letters}{head}" + _raise(form, str(d)) + tail
    gold = (
        plain
        if not glyph_gold
        else raised.replace("$^{" + str(d) + "}$", SUP[d]).replace(f"<sup>{d}</sup>", SUP[d])
    )
    for page in (f"<p>{plain}</p>", f"<p>{raised}</p>", f"<p>{gold}</p>"):
        for g in (gold, plain, "a"):
            passes(text_claims.Present(text_claims.Text(g, 0)), page)
            passes(repeat.Repeat(text_claims.Text(g, 0), 1), page)
            passes(text_claims.Order(g, "Zed", 0), f"{page}<p>Zed</p>")
            passes(text_claims.Present(text_claims.Text(g, 0), absent=True), page)


@more_evidence()
def test_the_raised_zero_in_a_digit_run_is_the_plain_zero():
    """`Centre - KK0000` is found in `Centre - KK$^{0}$000` and `: Matulya Centre - KKBK0000638` in
    `: Matulya Centre - KKBK$^{0}$000638`, as in every claim; a different digit is not found. [M315]
    Why it matters for a score: the first read raised a ValueError."""
    for gold, page in (
        ("Centre - KK0000", "Centre - KK$^{0}$000"),
        (": Matulya Centre - KKBK0000638", ": Matulya Centre - KKBK$^{0}$000638"),
    ):
        assert passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page}</p>")
        assert not passes(
            text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page.replace('^{0}', '^{1}')}</p>"
        )


_CURRENCY = ["€", "$", "£", "USD", "EUR"]
GROUPED = ["12 345", "10 000", "1 132 650", "106 000", "1.234,5", "1.234.567,8", "12.480.000,0"]


@relation(
    HOLDS,
    domain="7 grouped numbers, 5 trailing currencies, with a blank or glued; the same page with a "
    "longer last group or another number; present, repeat, order, number, table cell",
)
@given(st.sampled_from(GROUPED), st.sampled_from(_CURRENCY), st.sampled_from([" ", ""]))
def test_a_grouped_number_is_found_before_a_trailing_currency(gold, cur, blank):
    """A gold number grouped by blanks (`12 345`) or by dots and a comma (`1.234,5`) is found in the same
    number written before a currency sign or code (`12 345 €`, `10 000€`, `1.234,5 USD`), by `present`,
    `repeat`, `order`, a number claim and `table_cell` alike; the number is matched whole: a longer last group
    (`12 3456 €`, `1.234,56 €`) is another number. [M316]
    Why it matters for a score: `12 345` before `€` is the number the gold names, as before `kg` or `%`."""
    page = f"<p>{gold}{blank}{cur}</p>"
    # Expected-flip: A2, reader.md:166 (bare number matches Sc symbol or spaced word, not glued
    # letters `12 345USD`)
    want = not (blank == "" and cur.isalpha())
    assert set(claim_verdicts(gold, page).values()) == {want}, page
    longer = f"<p>{gold}6{blank}{cur}</p>"
    assert set(claim_verdicts(gold, longer).values()) == {False}, longer


UNITS = [("g L", 1), ("W m", 2), ("m s", 2), ("L h", 1), ("5 g L", 1), ("mol L", 1), ("g L", 3)]
SUP = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
RAISED_FORMS = ["{u}<sup>\u2212{e}</sup>", "{u}<sup>-{e}</sup>", "{u}\u207b{g}", "{u}$^{{-{e}}}$"]


@relation(
    HOLDS,
    domain="7 unit words (one-letter units after a blank included), exponents 1 to 3, 4 raised spellings "
    "(`<sup>` with a minus or a hyphen, raised glyphs, TeX), the glyph form as gold too; another "
    "exponent digit; present, repeat, order, table cell",
)
@given(st.sampled_from(UNITS), st.sampled_from(RAISED_FORMS))
def test_a_signed_exponent_after_a_unit_word_reads_alike_plain_and_raised(unit, form):
    """A unit word with a signed exponent written plain (`g L\u22121`) and the same written raised
    (`g L<sup>\u22121</sup>`,
    `g L<sup>-1</sup>`, `g L\u207b\u00b9`, `g L$^{-1}$`) are found in each other, in every claim, whether the
    first unit is a word of several letters (`mol L`) or one letter (`g L`, `W m`); another exponent digit is
    another exponent (`g L\u22122` is not found in `g L<sup>\u22121</sup>`). [M317]
    Why it matters for a score: the exponent of a concentration or a rate is the same unit however it is
    typeset; the gold read the sign of two one-letter units as a code's and dropped it."""
    base, e = unit[0], unit[1]
    raised = form.format(u=base, e=e, g=SUP[e])
    plain = f"{base}\u2212{e}"
    assert set(claim_verdicts(plain, f"<p>{raised}</p>").values()) == {True}, (plain, raised)
    if "\u207b" in form:  # the glyph form written as the gold, the plain form the page
        assert set(claim_verdicts(raised, f"<p>{plain}</p>").values()) == {True}, (raised, plain)
    other = f"{base}\u2212{e % 9 + 1}"
    assert set(claim_verdicts(other, f"<p>{raised}</p>").values()) == {False}, (other, raised)


CHAINS = [
    "M−1 s−1",
    "J mol−1 K−1",
    "μmol m−2 s−1",
    "mol L−1 s−1",
    "M−1 cm−1",
    "kg m−1 s−1",
    "5 mg L−1 h−1",
    "M−1s−1",
    "kon (M−1s−1)",
]
CHAIN_FORMS = [
    "<sup>−{d}</sup>",
    "<sup>-{d}</sup>",
    "⁻{g}",
    "$^{{-{d}}}$",
    " $^{{-{d}}}$",
    " \\( ^{{-{d}}} \\)",
]
_EXP = re.compile(r"−(\d)")


def _raised_chain(chain: str, form: str, mask: tuple[bool, ...]) -> str:
    """The chain with the exponents the mask selects written in `form`."""
    it = iter(mask)
    return _EXP.sub(
        lambda m: form.format(d=m.group(1), g=SUP[int(m.group(1))]) if next(it) else m.group(0), chain
    )


@relation(
    HOLDS,
    domain="9 chains of signed unit exponents (one-letter units, words, a number before, glued and blank-"
    "separated), 6 raised spellings applied to every subset of the exponents; the plain chain as "
    "gold, the glyph form as gold too; a changed exponent, a changed sign, a dropped unit; present, "
    "repeat, order, absent, table cell",
)
@given(st.sampled_from(CHAINS), st.sampled_from(CHAIN_FORMS), st.data())
def test_a_chain_of_signed_unit_exponents_reads_alike_plain_and_raised(chain, form, data):
    """A chain of units each with a signed exponent (`M−1 s−1`, `J mol−1 K−1`, `5 mg L−1 h−1`)
    written plain is
    found in the page that writes any of its exponents raised (`<sup>`, a hyphen or a minus, glyphs, TeX, with
    blanks inside or around the math), the other exponents plain, in every claim and a table cell; a gold with
    raised glyphs is found in the plain chain. A changed exponent digit, a lost sign or a dropped unit is not
    found. [M328]
    Why it matters for a score: the rate constant `k_on (M−1s−1)` is the same unit however each exponent is
    typeset; the gold read a chain's later exponents as one quantity and the page did not."""
    count = len(_EXP.findall(chain))
    mask = tuple(data.draw(st.booleans()) for _ in range(count))
    raised = _raised_chain(chain, form, mask)
    assert set(claim_verdicts(chain, f"<p>{raised}</p>").values()) == {True}, (chain, raised)
    if "⁻" in form:
        assert set(claim_verdicts(raised, f"<p>{chain}</p>").values()) == {True}, (raised, chain)
    last = chain.rindex("\u2212")
    assert set(claim_verdicts(chain[:last] + "\u22129" + chain[last + 2 :], f"<p>{raised}</p>").values()) == {
        False
    }, raised
    if "\\(" not in form:  # a spaced `\( ^{-1} \)` already reads without its sign (a single exponent too)
        assert set(claim_verdicts(chain[:last] + chain[last + 1 :], f"<p>{raised}</p>").values()) == {
            False
        }, raised
    j = last
    while j > 0 and chain[j - 1].isalpha():
        j -= 1
    if j < last and j > 0:  # the last unit dropped from the page, its exponent kept
        page = _raised_chain(chain[:j] + chain[last:], form, mask)
        assert set(claim_verdicts(chain, f"<p>{page}</p>").values()) == {False}, (chain, page)


CASED_CHAINS = CHAINS + ["5 S·m²·mol⁻¹", "0.005 88 S·m²·mol⁻¹", "W m−2 K−1"]


def _swaps(s: str) -> list[str]:
    """`s` with the case of each of its cased letters swapped, one letter at a time."""
    return [
        s[:k] + s[k].swapcase() + s[k + 1 :]
        for k, c in enumerate(s)
        if c.swapcase() != c and len(c.swapcase()) == 1 and c.swapcase().swapcase() == c
    ]


def _cased(text: str) -> text_claims.Present:
    return text_claims.Present(text_claims.Text(text, 0, (), True))


@relation(
    HOLDS,
    domain="12 chains of signed unit exponents (the 9 of M328, a Siemens chain with a number and a raised "
    "square, a grouped number before it, `W m−2 K−1`), plain and with every exponent raised in the "
    "6 spellings of M328; each cased letter's case swapped in turn; present with exact_case",
)
def test_a_unit_chain_keeps_its_case_under_exact_case():
    """Under exact_case a chain of units with signed exponents keeps its case: the chain is found in its own
    spelling and in any raised spelling of its exponents, and a page that swaps the case of any one letter
    (`5 s·m²·mol⁻¹` for `5 S·m²·mol⁻¹`) is not found. [M334]
    Why it matters for a score: `S` (siemens) and `s` (seconds) are different units; the unit-chain reading
    (M328) once lowercased a raised chain's units at every point, so exact_case let a wrong-case
    unit through."""
    for chain in CASED_CHAINS:
        n = len(_EXP.findall(chain))
        for form in [None] + CHAIN_FORMS:
            page = chain if form is None else _raised_chain(chain, form, (True,) * n)
            assert passes(_cased(chain), f"<p>{page}</p>", exact=True), (chain, page)
            for swapped in _swaps(chain):
                shown = swapped if form is None else _raised_chain(swapped, form, (True,) * n)
                assert not passes(_cased(chain), f"<p>{shown}</p>", exact=True), (chain, shown)


COLON_PAIRS = [("48", "105-9."), ("1", "2"), ("85", "1851-6."), ("7", "300"), ("12", "5"), ("13", "3")]
TIMES = [("12", "30"), ("9", "05"), ("23", "59"), ("1", "15")]


@relation(
    HOLDS,
    domain="6 pairs of numbers around a colon (a one digit or a long part), tight and with a blank, as gold "
    "and as page, 4 times of day, a changed digit and a comma; present, repeat, order, absent, "
    "table cell",
)
def test_the_blank_after_a_colon_between_numbers_is_free_but_a_time_is_one_quantity():
    """The blank after a colon between two numbers is free, as after a semicolon (`48: 105-9.` and
    `48:105-9.`,
    `1: 2` and `1:2`), in every claim and a table cell, either side the gold; a changed digit fails
    and the blank
    after a comma (`1, 2`) stays exact. An hour and its two-digit minutes (`12:30`) are one time,
    one quantity:
    `12: 30` is not `12:30`. [M329]
    Why it matters for a score: a page that spaces a reference `48: 105-9.` the way the source
    prints it is the
    reference; a time is not respaced."""
    for a, b in COLON_PAIRS:
        tight, spaced = f"{a}:{b}", f"{a}: {b}"
        for gold, page in [(tight, spaced), (spaced, tight), (spaced, spaced)]:
            assert set(claim_verdicts(gold, f"<p>{page}</p>").values()) == {True}, (gold, page)
        assert set(claim_verdicts(tight, f"<p>{a}: {b}9</p>").values()) == {False}
        assert set(claim_verdicts(spaced, f"<p>{int(a) + 1}:{b}</p>").values()) == {False}
        assert set(claim_verdicts(f"{a},{b}", f"<p>{a}, {b}</p>").values()) == {False}
        assert set(claim_verdicts(f"{a}, {b}", f"<p>{a},{b}</p>").values()) == {False}
    for h, m in TIMES:
        assert set(claim_verdicts(f"{h}:{m}", f"<p>{h}: {m}</p>").values()) == {False}, (h, m)
        assert set(claim_verdicts(f"{h}: {m}", f"<p>{h}:{m}</p>").values()) == {False}, (h, m)
        assert set(claim_verdicts(f"{h}:{m}", f"<p>{h}:{m}</p>").values()) == {True}, (h, m)
