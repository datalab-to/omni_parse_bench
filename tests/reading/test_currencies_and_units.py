"""Currency symbols, ISO codes, glued vs spaced units, CJK magnitudes, and unit-exponent dashes (D14, A4)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, reader, views
from omni_parse_bench.scorers.unit_tests import (
    schema,
    table_cells,
    text_claims,
)

_BLANKS = ["", " ", " ", " "]


def _page(h: str) -> list:
    return chain.tokens_of_output(h)


def _w3(gold: str, out: str, k: int) -> bool:
    from omni_parse_bench.scorers.unit_tests import schema

    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{out}</p>"))[0]


_SYMBOL_CASES = [
    ("$10", "10$"),
    ("10$", "$10"),
    ("€10", "10 €"),
    ("10 €", "€10"),
    ("$10", "10 $"),
    ("10 $", "$10"),
    ("$ 10", "10 $"),
    ("10€", "10 €"),
    ("10 €", "10€"),
    ("10 €", "10 €"),
    ("€10", "€ 10"),
    ("€ 10", "€10"),
    ("€ 5", "€ 5"),
    ("10 €", "10<br>€"),
    ("10 €", "10\n€"),
    ("10 €", "10 € 5"),
    ("10 €", "10 €.5"),
    ("10 €", "10 € .5"),
    ("10 €", "10 € -5"),
    ("10 €", "10 € +5"),
    ("10 €", "10 €."),
    ("10 € now", "10 € now"),
    ("pay 10 now", "pay 10 € now"),
    ("pay 10 € now", "pay 10 now"),
    ("10 €", "<p>10</p><p>€</p>"),
    ("10 €", "$10$ €"),
    ("€10", "$10$ €"),
    ("10 €", "10 € x"),
]


def _code(s: str) -> str:
    return s.replace("€", "EUR") if "$10$" in s else s.replace("$", "USD").replace("€", "EUR")


def _p(gold: str, page: str, k: int, cell: bool = False, raw: bool = False) -> bool:
    from omni_parse_bench.scorers.unit_tests import schema

    if raw:
        return text_claims.found(schema.Text(gold, k), views.html(page))[0]
    if cell:
        return table_cells.table_cell(
            table_cells.TableCell(gold, {}, k),
            views.html(f"<table><tr><td>{page}</td></tr></table>"),
        )[0]
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


UNIT_CASE_NOT_THE_UNIT = [
    ("Yb", "YB"),
    ("zWb", "zwb"),
    ("PB", "Pb"),
    ("ZSv", "ZSV"),
    ("mWh", "MwH"),
    ("Gl", "gl"),
    ("MGy", "mgY"),
    ("yHz", "Yhz"),
    ("fb", "Fb"),
    ("MSv", "MSV"),
    ("ZBq", "zbQ"),
    ("ks", "Ks"),
    ("M", "m"),
    ("zHz", "ZHZ"),
    ("dag", "Dag"),
    ("Pcd", "pCD"),
    ("GL", "Gl"),
    ("MN", "Mn"),
    ("Zlm", "ZLM"),
    ("Zbit", "ZBIT"),
    ("MF", "mf"),
    ("S", "s"),
    ("MPa", "mpA"),
    ("hB", "hb"),
    ("ZeV", "ZEV"),
    ("MA", "Ma"),
    ("yK", "Yk"),
    ("in", "IN"),
    ("MeV", "MEV"),
    ("Pl", "PL"),
    ("mS", "MS"),
    ("mPa", "MpA"),
    ("MB", "mb"),
    ("kS", "ks"),
    ("mA", "MA"),
    ("ZSv", "zsV"),
    ("Gs", "GS"),
    ("zs", "ZS"),
    ("Pg", "pG"),
    ("Gl", "GL"),
    ("hS", "hs"),
    ("yWh", "YwH"),
    ("Mlm", "MLM"),
    ("YHz", "Yhz"),
    ("Zbit", "zBIT"),
    ("Mmol", "mmol"),
    ("fs", "FS"),
    ("Mbit", "MBIT"),
    ("kB", "kb"),
    ("YSv", "ysV"),
    ("hb", "HB"),
    ("yH", "YH"),
    ("nB", "Nb"),
    ("PPa", "ppa"),
    ("MW", "mw"),
    ("ks", "KS"),
    ("mT", "mt"),
    ("PT", "Pt"),
    ("ZGy", "Zgy"),
    ("MSv", "msv"),
    ("hA", "Ha"),
    ("pC", "pc"),
    ("MBq", "MBQ"),
    ("hs", "HS"),
    ("MA", "ma"),
    ("mL", "Ml"),
    ("Pb", "pB"),
    ("daL", "DAL"),
    ("ms", "Ms"),
    ("fT", "FT"),
]

UNIT_CASE_THE_UNIT = [
    ("dT", "dt"),
    ("min", "Min"),
    ("cC", "cc"),
    ("daHz", "DAHZ"),
    ("fWb", "FWB"),
    ("daF", "DAF"),
    ("cal", "CAL"),
    ("bar", "BAR"),
    ("aHz", "ahz"),
    ("nC", "nc"),
    ("TW", "tw"),
    ("kF", "Kf"),
    ("mmHg", "Mmhg"),
    ("aH", "Ah"),
    ("GJ", "gj"),
    ("fPa", "fpa"),
    ("bar", "Bar"),
    ("deV", "DEv"),
    ("daV", "Dav"),
    ("yd", "YD"),
    ("cSv", "Csv"),
    ("kT", "Kt"),
    ("daBq", "dabq"),
    ("aeV", "Aev"),
    ("fmol", "FMOL"),
    ("GGy", "ggY"),
    ("GeV", "gev"),
    ("daeV", "Daev"),
    ("dPa", "DpA"),
    ("THz", "Thz"),
    ("kg", "Kg"),
    ("cSv", "CsV"),
    ("Sv", "sV"),
    ("daT", "DAT"),
    ("dSv", "DSV"),
    ("Ebar", "eBAR"),
    ("hbit", "HBIT"),
    ("GHz", "Ghz"),
    ("kmol", "KMOL"),
    ("fH", "fh"),
    ("fPa", "FpA"),
    ("nBq", "NbQ"),
    ("nPa", "NPA"),
    ("cPa", "cpa"),
    ("kC", "KC"),
    ("cV", "cv"),
    ("fbar", "Fbar"),
    ("daW", "DAW"),
    ("fV", "FV"),
    ("nF", "nf"),
    ("daF", "daf"),
    ("GF", "Gf"),
    ("nWh", "Nwh"),
    ("GSv", "gsv"),
    ("aW", "Aw"),
    ("daK", "DAk"),
    ("kC", "kc"),
    ("hWh", "Hwh"),
    ("GBq", "gbQ"),
    ("Emol", "eMOL"),
    ("kV", "KV"),
    ("kGy", "KgY"),
    ("cBq", "Cbq"),
    ("hSv", "HsV"),
    ("fSv", "Fsv"),
    ("hlx", "Hlx"),
    ("nSv", "NSV"),
    ("daBq", "DABQ"),
    ("acd", "Acd"),
    ("kK", "kk"),
]

ISO_MIRROR = [
    ("100 C.5", "100C.5"),
    ("100 C .5", "100 C.5"),
    ("100 C .5", "100C .5"),
    ("100 C12", "100C12"),
    ("100 C 12", "100C12"),
    ("100 C 12", "100 C12"),
    ("100 C12", "100 C 12"),
    ("x C.5 y", "x C .5 y"),
    ("C12", "C 12"),
    ("C 12", "C12"),
    ("12C", "12 C"),
    ("12 C", "12C"),
    ("10C", "C10"),
    ("C10", "10C"),
    ("pay 10 C now", "pay C10 now"),
    ("pay C10 now", "pay 10 C now"),
    ("pay 10 C now", "pay 10C now"),
    ("12 C 13", "12C13"),
    ("12 C 13", "12 C13"),
    ("12 C 13", "12C 13"),
    ("C1,000", "C 1,000"),
    ("C12.5", "C 12.5"),
    ("-C5", "C-5"),
    ("C-5", "C 5"),
    ("C5", "C6"),
    ("C5", "5"),
    ("5", "C5"),
    ("5", "5 C"),
    ("pay 10 now", "pay 10 C now"),
    ("pay 10 now", "pay C 10 now"),
    ("C .5", "C.5"),
    (".5 C", ".5C"),
    ("C12 and C13", "C12 and C 13"),
    ("100 C12 total", "100C12 total"),
]

ISO_PAIRS = [("$", "USD"), ("€", "EUR"), ("£", "GBP")]

W8_PASS = [
    ("100 C 12", "100 C12"),
    ("100 C12", "100 C 12"),
    ("12 C 13", "12 C13"),
    ("12 C13", "12 C 13"),
    ("100 C .5", "100 C.5"),
    ("100 C.5", "100 C .5"),
    ("100 C .5", "100C .5"),
    ("100 C.5", "100C.5"),
    ("12 C 13", "12C 13"),
    ("100 C 12", "100C12"),
    ("12 C 13", "12C13"),
    ("5C 7", "5C7"),
    ("5C7", "5C 7"),
]

_DIGIT_SCRIPTS = {"ascii": "0123456789", "arabic-indic": "٠١٢٣٤٥٦٧٨٩", "fullwidth": "０１２３４５６７８９"}


def _digits(s: str, script: str) -> str:
    return s.translate(str.maketrans("0123456789", _DIGIT_SCRIPTS[script]))


ISO_SIGNED = [
    ("1C -5", "1C-5"),
    ("1C-5", "1C -5"),
    ("1 C -5", "1 C-5"),
    ("1 C-5", "1C -5"),
    ("1 C -5", "1C-5"),
    ("1C +5", "1C+5"),
    ("1 C +5", "1C+5"),
    ("1C+5", "1 C +5"),
    ("1 C-5", "1 C -5"),
    ("1 C -5", "1 C -5"),
    ("1C -5", "1 C-5"),
    ("1 C +5", "1 C+5"),
    ("1 C+5", "1 C +5"),
    ("1C -5", "1C -5"),
]

W9_SIGNED = [
    ("1C -5", "1C-5"),
    ("1C-5", "1C -5"),
    ("C -5", "C-5"),
    ("C-5", "C -5"),
    ("1 C -5", "1 C-5"),
    ("1 C-5", "1 C -5"),
    ("1 C -5", "1 C -5"),
    ("1 C-5", "1 C-5"),
    ("C +5", "C+5"),
    ("C+5", "C +5"),
]

SS1B_PAIRS = [
    ("$ − 5", "$ −5"),
    ("€ + 7", "€ +7"),
    ("−$5.5 total", "− $5.5 total"),
    ("-5", "- 5"),
]

CODE_HYPHEN = [
    ("XR1020V", "XR-1020V"),
    ("QX7K", "QX-7K"),
    ("MX5A", "MX-5A"),
    ("GT1020B", "GT-1020B"),
    ("GTMSK1020B", "GTMSK-1020B"),
    ("SI2C", "SI-2C"),
    ("SI2C", "SI2-C"),
    ("A12", "A-12"),
    ("ZT30s", "ZT-30s"),
    ("KB12m", "KB-12m"),
    ("SPD1220", "SPD-1220"),
]


def _first_qty(s: str):
    from omni_parse_bench.reading import reader

    return next(t for t in reader.tokenize(s) if t.cls == "Qty")


def _all_qty(s: str):
    from omni_parse_bench.reading import reader

    return [t for t in reader.tokenize(s) if t.cls == "Qty"]


H2_ROWS = [
    ("T1/E", "T-1/E"),
    ("T1/E1", "T-1/E1"),
    ("T1/E1/CEPT", "T-1/E1/CEPT"),
    ("SPD1220/1", "SPD-1220/1"),
    ("SPD1220/18", "SPD-1220/18"),
    ("SPD1220/18/00175", "SPD-1220/18/00175"),
    ("FE07/002", "FE-07/002"),
    ("5DAC5618", "5DAC-5618"),
    ("Barta 5DAC5618BBC74D4", "Barta 5DAC-5618BBC74D4"),
    ("Q3 m²", "Q-3 m²"),
    ("Q3 m² x", "Q-3 m² x"),
    ("Q3 x", "Q-3 x"),
    ("J800/50 T", "J-800/50 T"),
    ("J800 T", "J-800 T"),
    ("J800", "J-800"),
    ("AC5618", "AC-5618"),
    ("Q3 m", "Q-3 m"),
    ("45mL Q3 March", "45mL Q-3 March"),
    ("X1", "X-1"),
]


@pytest.mark.parametrize("page", ["- $1□- $4", "<p>x - $1 - $4 - $9</p>", "- $ 1 - $ 4"])
def test_a_sign_and_a_currency_sign_merged_twice_on_a_line_never_raises(page):
    """The cells are a list that shrinks when a sign joins its currency sign: the scan goes on over the
    shorter list (a scorer error is a failed test for a faithful page)."""
    g = chain.tokens_of_gold("Total 5")
    html = page if page.startswith("<") else f"<p>{page}</p>"
    chain.match(g, chain.tokens_of_output(html), "Words", 0)


def gold(s: str, **kw) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text)
        for t in reader.tokenize(s, **kw)
        if t.cls not in ("Space", "Break")
    ]


@pytest.mark.parametrize(
    "s", ["x123y", "x123", "123y", "A4", "COVID19", "10kgs", "5th", "1.5x", "v1.2.3", "3abc"]
)
def test_digits_glued_to_letters_of_a_spaced_script_make_one_word(s):
    assert gold(s) == [("Word", s)]


def test_digits_glued_to_a_unit_are_a_quantity_and_to_cjk_are_not_glued():
    assert gold("10 kg") == [("Qty", "10"), ("Word", "kg")]
    assert gold("3章") == [("Qty", "3"), ("Word", "章")]
    assert gold("第3章") == [("Word", "第"), ("Qty", "3"), ("Word", "章")]


def test_one_space_before_a_cjk_magnitude_is_not_part_of_the_quantity_when_the_rule_is_on():
    # a glued run of CJK magnitude characters is part of its number
    # (laws.md#a-glued-run-of-cjk-magnitude-characters-is-one-quantity); a spaced one is a word
    assert gold("2100万") == [("Qty", "2100万")]
    assert gold("2100 万") == [("Qty", "2100"), ("Word", "万")]
    a, b = reader.tokenize("3.5 億"), reader.tokenize("3.5億")
    assert [t.canon for t in a] == ["3.5", " ", "億"] and [t.canon for t in b] == ["3.5億"]
    assert [t.cls for t in reader.tokenize("2100  万")] == ["Qty", "Space", "Word"]
    assert [t.cls for t in reader.tokenize("5kg")] == ["Word"]
    assert [t.cls for t in reader.tokenize("5s")] == ["Word"]


def test_the_dash_of_a_unit_exponent_is_a_symbol_when_the_rule_is_on():
    kinds = lambda s: [t.cls for t in reader.tokenize(s)]
    assert kinds("kg -1") == ["Word", "Space", "Qty"]
    assert kinds("kg{-1}") == ["Word", "Sym", "Qty", "Sym"]
    # a raised signed run is one atom (reader.md `raised-run-whole`)
    assert kinds("kg^{-1}") == kinds("kg\u207b\u00b9") == ["Word", "Qty"]
    assert kinds("kg-1") == ["Word", "Sym", "Qty"]
    assert kinds("temperature -1") == ["Word", "Space", "Qty"]
    assert kinds("5 kg -1")[-1] == "Qty" and kinds("5 kg -1")[-2] == "Space"


def test_a_unit_after_the_exponent_of_a_unit_is_its_own_word_when_the_rule_is_on():
    html = "<p>kon (M<sup>−1</sup>s<sup>−1</sup>)</p>"
    got = [(t.cls, t.text, t.canon) for t in reader.read(html).tokens if t.cls not in ("Space", "Sym")]
    assert ("Qty", "−1", "-1") in got and ("Word", "s", "s") in got
    assert [t.canon for t in reader.read(html).tokens if t.cls == "Qty"] == ["-1", "-1"]
    assert [t.canon for t in reader.tokenize("M-1s-1") if t.cls == "Qty"] == ["1"]
    # Expected flip: no unit dictionary, see reader.md
    assert [t.cls for t in reader.tokenize("kg-1st")] == ["Word", "Sym", "Word"]
    assert [t.canon for t in reader.tokenize("kg{-1}") if t.cls == "Qty"] == ["-1"]
    assert [t.canon for t in reader.tokenize("kg{1}") if t.cls == "Qty"] == ["1"]


def test_trailing_unit_letters_unbounded():
    """laws.md: every letter run glued to a number, of any length (4+ letters too), is part of the
    token and keeps its unit role in `qtyscan` (e.g. `pm_after_value` and `spec_sign_ok`)."""
    assert [(t.cls, t.canon) for t in reader.read("<p>5meters</p>").tokens] == [("Word", "5meters")]
    assert [(t.cls, t.canon) for t in reader.read("<p>5 meters</p>").tokens] == [
        ("Qty", "5"),
        ("Space", " "),
        ("Word", "meters"),
    ]
    assert [(t.cls, t.canon) for t in reader.read("<p>5meters±0.5</p>").tokens] == [
        ("Word", "5meters"),
        ("Sym", "±"),
        ("Qty", "0.5"),
    ]
    assert [(t.cls, t.canon) for t in reader.read("<p>5 meters±0.5</p>").tokens] == [
        ("Qty", "5"),
        ("Space", " "),
        ("Word", "meters"),
        ("Sym", "±"),
        ("Qty", "0.5"),
    ]


def test_us_currency_glued_letters_is_qty():
    """laws.md: a letter run glued to a currency quantity (`US$5item`) reads as `Qty('$5item')`."""
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>US$5item</p>").tokens] == [
        ("Word", "US", "US"),
        ("Qty", "$5item", "$5item"),
    ]
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>US$5 item</p>").tokens] == [
        ("Word", "US", "US"),
        ("Qty", "$5", "$5"),
        ("Space", " ", " "),
        ("Word", "item", "item"),
    ]


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_iso_code_before_a_leading_dot_decimal_is_one_quantity(point):
    # ISO codes are ordinary letters, not currency symbols
    assert not found("USD.5", "USD .5", point) and not found("USD .5", "USD.5", point)


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
@pytest.mark.parametrize("out", ["USD .5", "USD.5"])
def test_a_bare_leading_dot_decimal_is_not_found_inside_an_iso_quantity(point, out):
    # ISO codes are ordinary words, so `.5` is found in spaced `USD .5` and not in glued `USD.5`
    assert found(".5", out, point) is (out == "USD .5")


@pytest.mark.parametrize("gold, out", [("5€", "€5"), ("€5", "5€")])
def test_the_source_order_of_a_currency_sign_costs_at_text(gold, out):
    # the Text point is retired: the order of a sign and its number is exact at Id, one edit buys it there
    assert not found(gold, out, "Id") and found(gold, out, "Id", 1)
    assert found(gold, out, "Cased") and found(gold, out, "Words")


@pytest.mark.parametrize("gold, out", [("-5€", "-€5"), ("+5€", "+€5"), ("-€5", "-5€"), ("+€5", "+5€")])
def test_the_source_order_of_a_signed_currency_costs_at_text(gold, out):
    assert not found(gold, out, "Id") and found(gold, out, "Id", 1)
    assert found(gold, out, "Cased") and found(gold, out, "Words")


@pytest.mark.parametrize(
    "gold, out",
    [("-5€", "€-5"), ("€-5", "-5€"), ("+5€", "€+5"), ("-50€", "-€50"), ("-50€", "€-50"), ("50€", "€50")],
)
def test_signed_and_multidigit_currency_order_costs_one_at_id(gold, out):
    """D14: moving the currency sign to the other side costs 1 at Id and 0 at Cased/Words."""
    assert not found(gold, out, "Id", 0) and found(gold, out, "Id", 1)
    assert found(gold, out, "Cased", 0) and found(gold, out, "Words", 0)


@settings(max_examples=25, deadline=None)
@given(
    sign=st.sampled_from(("", "-", "+")),
    cur=st.sampled_from(("€", "$", "£", "¥")),
    num=st.sampled_from(("5", "50", "12.5")),
    prefix_style=st.sampled_from(("sign_first", "cur_first")),
)
def test_currency_side_flip_costs_one_at_id_both_ways(sign, cur, num, prefix_style):
    """Metamorphic (both directions): flipping a currency sign between suffix and prefix costs 1 at Id
    and 0 at Cased/Words, whether signed or unsigned and regardless of digit count."""
    suffix = f"{sign}{num}{cur}"
    prefix = f"{sign}{cur}{num}" if prefix_style == "sign_first" else f"{cur}{sign}{num}"
    for a, b in ((suffix, prefix), (prefix, suffix)):
        assert not found(a, b, "Id", 0) and found(a, b, "Id", 1), (a, b)
        assert found(a, b, "Cased", 0) and found(a, b, "Words", 0), (a, b)


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [("5 €", "see 5 € here"), ("5€", "see 5€ here"), ("45 $", "a 45 $ b"), ("5 €", "see 5 €")],
)
def test_a_suffix_currency_quantity_is_found_in_its_own_sentence(point, gold, out):
    assert found(gold, out, point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_number_after_a_spaced_currency_sign_keeps_the_sign_out_of_the_first_number(point):
    assert not found("5 €", "5 € 6", point)


@pytest.mark.parametrize(
    "gold, out, point, k",
    [
        # bracketed number lists
        ("[17, 18]", "[17,18]", "Cased", 0),
        ("[17,18]", "[17, 18]", "Words", 0),
        # NBSP = space
        ("Smith [17, 18] and", "Smith [17, 18] and", "Words", 0),
        # F3
        ("5 nM", "5nM", "Words", 3),  # glued, the letters join the number: another token, no budget buys it
        (".5 mM", ".5mM", "Cased", 0),
        ("5nM", "5 nM", "Words", 3),
        # F4
        ("$30 price", "$30price", "Cased", 0),
        ("US$5 item", "US$5item", "Words", 0),
        ("item —", "item—", "Cased", 0),  # F5
        ("€-3 较", "€-3较", "Cased", 0),  # F6
        # F7
        ("1990kg A-12b", "1990kg a-12b", "Words", 2),
        # F9
        ("80 W", "80 w", "Cased", 1),
        # S6
        ("5%", "5\\%", "Cased", 0),
        ("\\$5", "$5", "Cased", 0),
    ],
)
def test_quantity_unit_and_escaped_symbol_rows(gold, out, point, k):
    # a deleted gold space: the gold space before `price` / `item` is in no quantity: cost 1 (Cased, budget 0,
    # fails; Words passes at k1)
    if (gold, out) in (("$30 price", "$30price"), ("US$5 item", "US$5item")):
        assert not chain.match(
            chain.tokens_of_gold(gold),
            chain.tokens_of_output(f"<p>{out}</p>"),
            point,
            k,
        )
        assert point == "Cased" or chain.match(
            chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, 1
        )
        return
    # Expected flip: a 1-3 letter run after a number keeps its case
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k) is (
        gold not in (".5 mM", "5 nM", "5nM") or k >= 1 and gold != ".5 mM"
    )


@pytest.mark.parametrize("spaced, tight", [("[17, 18]", "[17,18]"), ("[1, 2, 5]", "[1,2,5]")])
def test_bracketed_number_list_blanks_are_free_at_cased_and_words(spaced, tight):
    """D9: internal blanks of a bracketed number list are free at Cased/Words both ways;
    digits remain protected."""
    for a, b in ((spaced, tight), (tight, spaced)):
        assert found(a, b, "Cased", 0) and found(a, b, "Words", 0), (a, b)
    assert not found("[17, 18]", "[17, 19]", "Cased", 3)


@settings(max_examples=25, deadline=None)
@given(
    nums=st.lists(st.integers(min_value=1, max_value=99), min_size=2, max_size=3),
)
def test_bracketed_number_list_internal_blanks_free_both_ways_at_cased(nums):
    """Metamorphic (both directions): inserting or removing blanks after commas inside a bracketed
    number list is free at Cased and Words, while changing a number fails."""
    spaced = "[" + ", ".join(map(str, nums)) + "]"
    tight = "[" + ",".join(map(str, nums)) + "]"
    for a, b in ((spaced, tight), (tight, spaced)):
        assert found(a, b, "Cased", 0) and found(a, b, "Words", 0), (a, b)
    changed = "[" + ", ".join(map(str, [*nums[:-1], nums[-1] + 1])) + "]"
    assert not found(spaced, changed, "Cased", 2)


@pytest.mark.parametrize("point, k", [("Cased", 2), ("Words", 1), ("Words", 2)])
def test_a_glued_letter_makes_a_different_token_at_every_budget(point, k):  # F8
    assert not chain.match(
        chain.tokens_of_gold("1990kg"),
        chain.tokens_of_output("<p>1990kgx</p>"),
        point,
        k,
    )


@pytest.mark.parametrize("gold, out", [("5 Ω", "5 Ωm"), ("5 Ωm", "5 Ω")])
@pytest.mark.parametrize("point, k", [("Cased", 0), ("Cased", 3), ("Words", 3)])
def test_a_unit_character_is_not_the_start_of_a_longer_word(gold, out, point, k):
    # an ordinary word: one letter edit costs one
    assert found(gold, out, point, k) is (k >= 1)


def test_a_word_that_starts_with_a_unit_character_equals_itself():
    assert found("5 Ωm", "5 Ωm", "Cased")


def test_a_start_anchor_may_cut_between_a_number_and_its_unit():  # start side
    # the `verbatim` region is retired (it is a present claim at Cased): the claim `Peak (795 nm)` is found
    # whole, and the unit stays exact
    assert found("Peak (795 nm)", "Peak (795 nm) was seen", "Cased")
    assert found("Peak (795", "Peak (795 nm) was seen", "Cased")
    assert not found("Peak (795 mm)", "Peak (795 nm) was seen", "Cased")
    assert not found("Peak (795 mm)", "Peak (795 nm) was seen", "Words")


@pytest.mark.parametrize(
    "gold, out, k",
    [("0x1Fs", "0x1FS", 1), ("ab1Fs", "ab1FS", 1), ("0x1Fs", "0X1FS", None), ("1Fs", "1FS", None)],
)
def test_a_case_edit_of_a_glued_letter_no_digit_touches_is_ordinary(gold, out, k):
    # a case edit of a letter no digit touches costs one edit; a case change of a letter touching a digit
    # (`x` in `0x1`, `F` in `1F`) is never found, at any budget (the next test)
    if k is None:
        assert not found(gold, out, "Cased", 3)
        return
    assert found(gold, out, "Cased", k) and not found(gold, out, "Cased", k - 1)


@pytest.mark.parametrize(
    "gold, out",
    [("0x1F", "0X1F"), ("1F", "1f"), ("x1F", "X1F"), ("W11", "w11"), ("0xAb", "0XAb")],
)
def test_a_case_edit_of_a_letter_touching_a_digit_fails_at_text(gold, out):
    assert not found(gold, out, "Cased", 3)


@pytest.mark.parametrize("page", ["<p>x<sup>-1</sup> x⁻¹</p>", "<p>x⁻¹ x<sup>-1</sup></p>"])
def test_the_exponent_of_a_unit_is_no_number_before_the_next_letter_x(page):  # mutation E2 sup-after-letter
    from metamorphic.gate1 import at

    assert at("x⁻¹ x⁻¹", page, "words", 0)


@pytest.mark.parametrize(
    "gold, out, point, ok",
    [
        ("$+2kg item", "$+2KG ITEM", "Words", True),
        ("$-2kg", "$-2KG", "Words", True),
        # 4K is a Code
        # Expected flip: a 1-3 letter run after a number keeps its case
        ("4K", "4k", "Words", False),
        ("4K", "4K", "Words", True),
        # G4
        ("0x1F万", "0x1f万", "Words", True),
        ("0x1F万", "0x1f万", "Cased", False),
    ],
)
def test_glued_unit_and_hex_literal_case_rules(gold, out, point, ok):
    assert found(gold, out, point) is ok


@pytest.mark.parametrize(
    "gold, out, k, ok",
    [
        ("5 €", "5€", 0, False),
        ("5 €", "5€", 1, True),
        ("10⁵ €", "10⁵€", 0, False),
        ("12m²", "12m2", 0, False),
        ("12m²", "12m2", 1, False),  # the form belongs to the number: no edit (laws.md P4, P6)
        # a digit-group space of another width is
        # free at Text
        ("1 000 kg", "1 000 kg", 0, True),
        ("1 000 kg", "1 000 kg", 1, True),
    ],
)
def test_printed_form_costs_at_text(gold, out, k, ok):
    assert found(gold, out, "Id", k) is ok
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize("other", ["10⁵€", "10^5€", "10<sup>5</sup>€", "$10^5$€"])
def test_raised_quantity_currency_blank_costs_one_at_id_both_ways(other):
    """D14: `10⁵ €` vs glued written forms costs 1 edit at Id and 0 at Cased/Words."""
    for a, b in (("10⁵ €", other), (other, "10⁵ €")):
        assert not found(a, b, "Id", 0) and found(a, b, "Id", 1), (a, b)
        assert found(a, b, "Cased", 0) and found(a, b, "Words", 0), (a, b)


@settings(max_examples=25, deadline=None)
@given(
    base=st.sampled_from(("10", "2", "5")),
    exp=st.sampled_from(("²", "³", "⁵")),
    cur=st.sampled_from(("€", "$", "£", "¥")),
)
def test_exponent_quantity_blank_before_currency_costs_one_at_id_both_ways(base, exp, cur):
    """Metamorphic (both directions): adding or removing the blank between an exponentiated quantity
    and a trailing currency sign costs 1 at Id and 0 at Cased/Words."""
    spaced = f"{base}{exp} {cur}"
    glued = f"{base}{exp}{cur}"
    for a, b in ((spaced, glued), (glued, spaced)):
        assert not found(a, b, "Id", 0) and found(a, b, "Id", 1), (a, b)
        assert found(a, b, "Cased", 0) and found(a, b, "Words", 0), (a, b)


@pytest.mark.parametrize(
    "point, k, ok",
    [("Words", 0, True), ("Cased", 0, False)],
)
def test_a_lowercase_iso_code_binds_at_words_only(point, k, ok):
    assert found("pay USD .5 now", "pay usd .5 now", point, k) is ok


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0), ("Words", 2), ("Words", 4)])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("the USD .5", "theUSD .5"),
        ("4K USD .5", "4KUSD .5"),
        ("A-12b price", "A-12bprice"),
        ("A-12b FY", "A-12bFY"),
    ],
)
def test_deleting_the_space_that_merges_a_word_into_a_currency_or_code_fails(gold, out, point, k):
    # `USD` is an ordinary word, so `the USD .5` vs `theUSD .5` is a 1-space edit when k >= 1
    assert found(gold, out, point, k) is (gold == "the USD .5" and k >= 1)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("the USD .5", "the USD .5"),
        ("A-12b price", "A-12b price"),
        ("the cat", "thecat"),
        ("a Total 40", "a Total40"),
    ],
)
def test_a_space_beside_no_currency_or_code_is_still_free_to_delete(gold, out):
    # no space is free there any more: `the cat` ~ `thecat` and `a Total 40` ~ `a Total40`
    # cost 1 (the others delete nothing)
    k = 1 if gold in ("the cat", "a Total 40") else 0
    assert found(gold, out, "Words", k) and (k == 0 or not found(gold, out, "Words", 0))


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_deleting_the_space_before_an_unlisted_chain_fails(point):
    # the glued letter joins the number: another token, no budget buys it back
    assert not found("7,2016 A/B", "7,2016A/B", point, 0)


@pytest.mark.parametrize("gold, out", [("10 kg", "10kg"), ("5 m/s", "5m/s")])
def test_a_listed_unit_after_a_number_is_a_word_when_spaced(gold, out):
    # no unit list: a spaced run is an ordinary word, the blank between it and the number an ordinary blank
    assert not found(gold, out, "Words", 0) and found(gold, out, "Words", 1) and found(gold, out, "Words", 3)


def test_a_currency_between_two_numbers_is_the_prefix_of_the_second():
    assert found("100 $12", "100$12", "Words", 1)


def test_deleting_space_between_unit_and_number_is_a_role_change():
    assert not found(".5m 1 000", ".5m1 000", "Words", 2)
    assert not found(".5m 1 000", ".5m1 000", "Words", 0)


def test_a_nbsp_and_a_space_between_a_number_and_its_unit_are_one_blank():
    assert found("$12.5 W·K-1", "$12.5  W·K-1", "Words", 0)
    assert found("12 kg", "12  kg", "Words", 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("5m 2", "5m²"),
        ("3m 2", "3m2"),
        ("10 km 3", "10 km3"),
        ("5 cm 3", "5 cm3"),
        ("10⁵m 2", "10⁵m2"),
        ("the 5m 2 x", "the 5m2 x"),
        ("5 s 2", "5 s2"),
        ("5 kg 2", "5 kg2"),
        ("5 kg 1,000", "5 kg1,000"),
        ("€0x1F 2", "€0x1F2"),
        ("0x1F 2", "0x1F2"),
        ("4K 12", "4K12"),
        (".5m 1 000", ".5m1 000"),
        ("$0x1F m", "$0x1Fm"),
        ("€0x1F m2", "€0x1Fm2"),
    ],
)
def test_a_gold_space_deletion_that_re_reads_as_another_token_is_a_role_change(gold, out, point):
    # glued, a run of 1-3 letters (or a digit run) joins its neighbour: another token, no budget buys it
    assert not any(found(gold, out, point, k) for k in (0, 1, 3))


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("3 apples", "3apples"), ("30 price", "30price")])
def test_a_word_of_more_than_three_letters_glued_to_a_number_is_one_deleted_blank(gold, out, point):
    # only a run of 1-3 letters joins a number as another token; a longer word glued to it is a deleted blank
    assert not found(gold, out, point, 0) and found(gold, out, point, 1)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("10 kg", "10kg"),
        ("1/2 kg", "1/2kg"),
        ("5 m/s", "5m/s"),
        ("7,2016 A/B", "7,2016A/B"),
        ("5 x/y", "5x/y"),
        ("5 a/b", "5a/b"),
        ("5 xy", "5xy"),
        ("220 qq", "220qq"),
        ("5 x/y z", "5x/y z"),
    ],
)
def test_a_gold_space_deletion_before_a_glued_run_of_letters_is_one_edit(gold, out, point):
    # a spaced run is an ordinary word, the blank between it and the number an ordinary blank: one edit when
    # absent on one side, not free (rule B: `5 kg` and `5kg` are two spellings one edit apart)
    assert not found(gold, out, point, 0)
    assert all(found(gold, out, point, k) and found(out, gold, point, k) for k in (1, 3))


def test_a_word_then_a_number_is_still_free_to_glue():  # C12: 'Total40' re-reads as a Word and a Number
    # the deleted gold space costs 1: Cased (budget 0) fails, Words passes at k1
    assert (
        not found("Total 40", "Total40", "Cased", 0)
        and found("Total 40", "Total40", "Words", 1)
        and not found("Total 40", "Total40", "Words", 0)
    )


@pytest.mark.parametrize(
    "text",
    ["2020 $n", "2020\u00a0$n", "12 March 2020 $n = $10$ page", "5 €x", "5\u202f€x"],
)
def test_a_currency_one_blank_after_a_number_binds_even_before_a_letter(text):
    tokens = chain.tokens_of_gold(text)
    assert any(
        t.cls == "Qty" and t.text[-1:] in "$€" and len(t.text) > 2 and t.text[-2].isspace() for t in tokens
    ), [(t.text, t.cls) for t in tokens]


@pytest.mark.parametrize("text", ["5 $7", "5 $.5", "5 $-3", "5 $ 7", "5\u00a0$7"])
def test_a_currency_before_a_digit_dot_or_sign_is_the_prefix_of_what_follows(text):
    tokens = chain.tokens_of_gold(text)
    assert not any(t.cls == "Qty" and t.text[-1:] == "$" for t in tokens), [(t.text, t.cls) for t in tokens]


@pytest.mark.parametrize(
    "gold, html, k",
    [
        (
            "$n = 10$ $n = 10$ 12 March 2020 $n = 10$ page",
            "<p>$n = 10$ $n = 10$ 12 March 2020 $n = $10$ page</p>",
            1,
        ),
        ("45 kg $n = 10$ $n = 10$ не x⁻¹ $n = 10$", "<p>45 kg $n = 10$ $n = $10$ не x⁻¹ $n = 10$</p>", 1),
        ("Итого 7% $0.05$ $n = 10$ Итого 7%", "<p>Итого 7% $0.05$ $n = $10$ Итого 7%</p>", 1),
        ("$n = 10$ n", "<p>$n = 10$ $n</p>", 1),  # counterexample: the '$' binds as the suffix of 10
        ("$n = 10$ n", "<p>$n = 10$\u00a0$n</p>", 1),  # NBSP twin
        ("$n = 10$ n", "<p>$n = 10$\u202f$n</p>", 1),
        ("the value 10 n", "<p>the value 10 $n</p>", 1),  # the same law on a text number
    ],
)
def test_a_stray_currency_one_blank_after_a_number_changes_that_quantity(gold, html, k):
    assert not chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), "Words", k)


@pytest.mark.parametrize("html", ["<p>$n = 10$ $7</p>", "<p>$n = 10$ $.5</p>", "<p>$n = 10$ $-3</p>"])
def test_a_currency_before_a_digit_dot_or_sign_after_math_does_not_bind(html):
    assert chain.match(chain.tokens_of_gold("$n = 10$"), chain.tokens_of_output(html), "Words", 0)


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0), ("Words", 1)])
@pytest.mark.parametrize("cur", ["€", "£"])
@pytest.mark.parametrize("blank", _BLANKS)
@pytest.mark.parametrize("gold, out", [("10", "$10${b}{c}"), ("$10$", "10{b}{c}"), ("10", "10{b}{c}")])
def test_a_bare_number_is_found_only_as_the_number_part_of_a_quantity_whose_currency_binds_after_it(
    gold,
    out,
    blank,
    cur,
    point,
    k,
):
    # a bare number gold is the number part of the quantity (number_in_qty); a math-wrapped gold on
    # a math-wrapped
    # page keeps the quantity whole
    assert found(gold, out.format(b=blank, c=cur), point, k) is (gold == "10" or out.startswith("10"))


@pytest.mark.parametrize("cur", ["€", "£"])
@pytest.mark.parametrize("blank", _BLANKS)
@pytest.mark.parametrize(
    "gold, out",
    [("10{b}{c}", "$10${b}{c}"), ("$10${b}{c}", "10{b}{c}"), ("$10${b}{c}", "$10${b}{c}")],
)
def test_a_qualified_quantity_equals_itself_whether_its_number_is_math_or_text(gold, out, blank, cur):
    for point in ("Cased", "Words"):
        with witness_check(locals()):
            assert found(gold.format(b=blank, c=cur), out.format(b=blank, c=cur), point, 0)


@pytest.mark.parametrize("blank", _BLANKS)
@pytest.mark.parametrize("code", ["FY2023", "x2"])
def test_a_code_ending_in_a_digit_is_no_number_a_currency_cannot_bind_it(code, blank):
    assert found(code, f"${code}${blank}€", "Words", 0) and found(code, f"{code}{blank}€", "Words", 0)
    assert found(f"${code}$", f"{code}{blank}€", "Words", 0)


@pytest.mark.parametrize("k", range(0, 8))
@pytest.mark.parametrize("gold_blank", [" ", " "])
@pytest.mark.parametrize("out_blank", [" ", " ", " "])
def test_a_stray_currency_after_math_changes_the_quantity_at_every_k(gold_blank, out_blank, k):
    gold, out = f"$n = 10${gold_blank}n", f"$n = 10${out_blank}$n"
    assert not found(gold, out, "Words", k) and not found(gold, out, "Cased", k)


@pytest.mark.parametrize("num", ["$10$", "10"])
def test_a_br_between_a_number_and_a_currency_binds_nothing(num):
    h = f"<p>{num}<br>€</p>"
    assert chain.match(chain.tokens_of_gold("10"), _page(h), "Words", 0)
    assert not chain.match(chain.tokens_of_gold("10 €"), _page(h), "Words", 0)


@pytest.mark.parametrize("sep", ["\n", "\r"])
@pytest.mark.parametrize("num", ["$10$", "10"])
def test_a_source_newline_between_a_number_and_a_currency_binds_like_a_blank(num, sep):
    h, blank = f"<p>{num}{sep}€</p>", f"<p>{num} €</p>"
    for gold in ("10", "10 €"):
        with witness_check(locals()):
            assert chain.match(chain.tokens_of_gold(gold), _page(h), "Words", 0) == chain.match(
                chain.tokens_of_gold(gold),
                _page(blank),
                "Words",
                0,
            )
    assert chain.match(chain.tokens_of_gold("10"), _page(h), "Words", 0)  # the number part (number_in_qty)
    assert chain.match(chain.tokens_of_gold("10 €"), _page(h), "Words", 0)


def test_a_table_cell_boundary_binds_nothing_for_math_and_text():
    for num in ("$10$", "10"):
        page = _page(f"<table><tr><td>{num}</td><td>€</td></tr></table>")
        with witness_check(locals()):
            assert chain.match(chain.tokens_of_gold("10"), page, "Words", 0)
        with witness_check(locals()):
            assert not chain.match(chain.tokens_of_gold("10 €"), page, "Words", 0)


@pytest.mark.parametrize("blank", [" ", " ", " ", ""])
@pytest.mark.parametrize("num", ["$10$", "10"])
def test_an_ordinary_blank_still_binds(num, blank):
    page = _page(f"<p>{num}{blank}€</p>")
    assert chain.match(chain.tokens_of_gold("10"), page, "Words", 0)  # the number part (number_in_qty)
    assert chain.match(chain.tokens_of_gold("10 €"), page, "Words", 0)
    assert not chain.match(chain.tokens_of_gold("10 £"), page, "Words", 0)


@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
@pytest.mark.parametrize(
    "gold, out, cost",
    [
        ("pay 10 now", "pay 10 USD now", 3),
        ("pay 10 USD now", "pay 10 now", 4),
        ("pay 10 now", "pay 10 EUR now", 3),
        ("pay 10 now", "pay 10\xa0USD now", 3),
        ("pay 10 now", "pay 10 $ now", None),
    ],
)
def test_a_code_after_a_number_is_not_free_text(gold, out, cost, k):
    # a spaced code is an ordinary word: adding it costs its letters, dropping it its letters and a blank
    assert _w3(gold, out, k) is (cost is not None and k >= cost)


def test_a_code_stays_a_word_when_it_is_not_bound():
    assert _w3("10 USDx now", "10 USDx now", 0)
    # v1.5k: the letters of a code fold with the rest at Words: `usd` after a number is the code, no free text
    assert not _w3("pay 10 now", "pay 10 usd now", 2) and _w3("pay 10 now", "pay 10 usd now", 3)
    # a spaced word's case is ignored at Words
    assert _w3("pay 10 usd now", "pay 10 USD now", 0)
    assert not _w3("10 USD", "10 USDx", 0)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("gold, out", _SYMBOL_CASES)
def test_a_code_after_a_number_follows_the_symbol_law_both_ways(gold, out, k):
    # ISO codes are ordinary 3-letter words (same verdict as any non-ISO 3-letter
    # word, both ways)
    cg, co = _code(gold), _code(out)
    pg, po = cg.replace("USD", "FOO").replace("EUR", "BAR"), co.replace("USD", "FOO").replace("EUR", "BAR")
    assert _w3(cg, co, k) == _w3(pg, po, k), (cg, co, k)
    assert _w3(co, cg, k) == _w3(po, pg, k), (co, cg, k)


@pytest.mark.parametrize("k", [0, 3])
@pytest.mark.parametrize(
    "gold, out, ok",
    [
        ("10 USD", "USD10", True),
        ("USD 10", "10 USD", True),
        ("10USD", "10 USD", True),
        ("10 USD", "10USD", True),
        ("10 EUR", "10 EUR", True),
        ("10 EUR", "$10$ EUR", True),
        ("10 USD", "10 USDx", False),
        ("10USD", "10USDx", False),
        ("pay 10 now", "pay 10USD now", False),
        ("10 EUR", "10 EUR 5", False),
        ("pay 10 USD now", "pay USD 10 now", True),
        ("pay 10 USD now", "pay USD10 now", True),
        ("pay USD 10 now", "pay 10 USD now", True),
        ("pay 10 $ now", "pay $10 now", True),
        ("pay 10 € now", "pay €10 now", True),
        ("pay 10 now", "pay USD 10 now", False),
    ],
)
def test_currency_symbol_and_word_position_anchors(gold, out, ok, k):
    # ISO codes are ordinary 1-3 letter words (do not swap prefix/suffix)
    _A2_FALSE = {
        ("10 USD", "USD10"),
        ("USD 10", "10 USD"),
        ("pay 10 USD now", "pay USD 10 now"),
        ("pay 10 USD now", "pay USD10 now"),
        ("pay USD 10 now", "pay 10 USD now"),
    }
    _A2_TRUE = {("10 EUR", "10 EUR 5")}
    _ONE_EDIT = {("10USD", "10 USD"), ("10 USD", "10USD")}  # the blank beside the run is an ordinary blank
    if (gold, out) in _A2_FALSE:
        assert not _w3(gold, out, k)
    elif (gold, out) in _A2_TRUE:
        assert _w3(gold, out, k)
    elif (gold, out) in _ONE_EDIT:
        assert _w3(gold, out, k) is (k >= 1)
    elif (gold, out) == ("10 USD", "10 USDx"):
        assert _w3(gold, out, k) is (k >= 1)
    elif (gold, out) == ("10USD", "10USDx"):
        # Expected flip: a 1-3 letter run after a number keeps its case
        assert not _w3(gold, out, k)
    elif (gold, out) == ("pay 10 now", "pay USD 10 now"):
        assert _w3(gold, out, k) is (k >= 3)
    else:
        assert _w3(gold, out, k) == ok


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize(
    "gold, page, k_min",
    # + the deleted word's gold space
    [
        ("pay 10 now", "pay 10", 4),
        ("now pay 10", "pay 10", 4),
        ("pay 10 now", "10", 8),
        ("pay $10 now", "pay $10", 4),
        ("pay 10 kg now", "pay 10 kg", 4),
        ("pay 10 now", "pay 10 nxx", 2),
    ],
)
def test_deleting_a_gold_word_next_to_a_number_costs_its_letters(gold, page, k_min, cell):
    # a spaced word is an ordinary word (laws.md: only a glued run of 1-3 letters joins a number)
    assert not _p(gold, page, k_min - 1, cell) and _p(gold, page, k_min, cell)


@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
# `10 now` is not `10now`, the budget notwithstanding
def test_the_blank_after_a_number_stays_exact_when_the_word_stays(k):
    # `now` is a glued run of three letters: the blank between it and the number is one edit (no word list)
    assert _p("pay 10 now", "pay 10now", k) is (k >= 1)


@pytest.mark.parametrize("gold, out", UNIT_CASE_NOT_THE_UNIT)
def test_glued_spelling_keeps_its_exact_letters(gold, out):
    # a letter run glued to a number keeps its case, of any length (laws.md, glued unit case)
    assert not _p(f"30{gold}", f"30{out}", 0)


@pytest.mark.parametrize("gold, out", UNIT_CASE_THE_UNIT)
def test_glued_unit_matches_its_own_spelling(gold, out):
    # a letter run glued to a number keeps its case, of any length (laws.md, glued unit case)
    assert not _p(f"30{gold}", f"30{out}", 0)


@pytest.mark.parametrize("sep", ["/", "_", "·", "-"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("EV RNA{s}400 mL", "EV RNA{s}400mL"),
        ("EV RNA{s}400mL", "EV RNA{s}400 mL"),
        ("EV RNA{s}400 mL of culture (ng)", "EV RNA{s}400mL of culture (ng)"),
    ],
)
def test_a_unit_after_the_number_beyond_a_separator_is_a_word_when_spaced(sep, gold, out):
    # a spaced unit is an ordinary word: the blank before it costs one edit, absent on either side
    assert not _p(gold.format(s=sep), out.format(s=sep), 0) and _p(gold.format(s=sep), out.format(s=sep), 1)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("/400 mL", "/500mL"),
        ("EV RNA/400 mL", "EV RNA/500 mL"),
        ("S450L", "S450 L"),
        ("S450 L", "S450L"),
        ("M-1s-1", "M-1 s-1"),
        ("M-1 s-1", "M-1s-1"),
        # Per docs/scoring/laws.md#gluing-a-letter-to-a-word-edge-breaks-an-exact-match, letter `X`
        # between digits is a letter/Word part (not an operator), so `-` is one edit at `k=0` in both
        # directions; only non-letter `×` (`U+00D7`) splits as an operator and stays failing at `k=5`.
        ("250X110X0.06mm", "250X-110X0.06mm"),
        ("250X110X0.06mm", "250X110X-0.06mm"),
        ("250×110×0.06mm", "250×-110×0.06mm"),
        ("250×110×0.06mm", "250×110×-0.06mm"),
        ("EV RNA/400 mL", "EV RNA/400 mg"),
    ],
)
def test_controls_that_stay_failing(gold, out):
    assert not _p(gold, out, 0) and not _p(out, gold, 0)
    if gold == "250×110×0.06mm":
        assert not _p(gold, out, 5) and not _p(out, gold, 5)


@pytest.mark.parametrize(
    "gold, page",
    [("2023", "FY2023"), ("A_12", "A_13"), ("12", "A_13b"), ("400 mL", "run_500mL")],
)
def test_an_identifier_without_a_separator_stays_protected_and_digits_still_differ(gold, page):
    assert not _p(gold, page, 0)


@pytest.mark.parametrize("k", [0, 1, 2])
# x⁻¹ m² ~ x⁻¹ m<sup>2</sup>, the digit printed as a glyph is the exponent's
def test_a_superscript_exponent_is_never_a_number_that_binds_a_unit(k):
    for gold in ("x⁻¹ m²", "x⁻² m³", "x⁻¹ kg m²"):
        page = gold.replace("m²", "m<sup>2</sup>").replace("m³", "m<sup>3</sup>")
        with witness_check(locals()):
            assert _p(gold, page, k)


@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("sym, code", ISO_PAIRS)
def test_a_sign_after_a_code_before_digits_is_a_sign_not_a_separator(sym, code, k):
    # symbols (`$`, `€`, `£`) keep currency-sign law; ISO codes are ordinary words
    assert not _p(f"{sym}-5", f"{sym} 5", k)
    assert _p(f"100 {sym}12", f"100{sym}12", 0)
    assert not _p(f"-{code}5", f"{code}-5", 0) and not _p(f"{code}-5", f"-{code}5", 0)


@pytest.mark.parametrize("script", list(_DIGIT_SCRIPTS))
@pytest.mark.parametrize("unit", ["b", "m", "L"])
def test_digit_script_a_reserved_unit_after_a_separator_leaves_the_digits_exposed(script, unit):
    # bare number `12` never matches glued `A-12b`/`A-12m`/`A-12L`
    assert not _p(_digits("12", script), _digits(f"A-12{unit}", script), 0)


@pytest.mark.parametrize("script", list(_DIGIT_SCRIPTS))
def test_digit_script_a_non_reserved_unit_after_a_separator_binds(script):
    # a spaced unit is an ordinary word: the blank before it costs one edit; a changed digit costs more
    for gold, out in (("400 mL", "RNA/400mL"), ("RNA/400 mL", "RNA/400mL"), ("RNA/400mL", "RNA/400 mL")):
        assert not _p(_digits(gold, script), _digits(out, script), 0)
        assert _p(_digits(gold, script), _digits(out, script), 1)
    assert not any(_p(_digits("RNA/400 mL", script), _digits("RNA/500mL", script), k) for k in (0, 1, 2))


@pytest.mark.parametrize("sym, code", ISO_PAIRS)
@pytest.mark.parametrize("gold, out", W9_SIGNED)
def test_a_dash_glued_to_a_digit_after_a_currency_is_a_sign_both_ways(gold, out, sym, code):
    # currency symbols keep the sign law; ISO codes are ordinary words
    assert _p(gold.replace("C", sym), out.replace("C", sym), 0), (gold, out, sym)


@pytest.mark.parametrize("sym, code", ISO_PAIRS)
def test_a_dash_that_is_not_glued_to_the_digit_stays_a_separator(sym, code):
    for c in (sym, code):
        with witness_check(locals()):
            assert not _p(f"{c}-5", f"{c} 5", 0)
        with witness_check(locals()):
            assert not _p(f"{c} 5", f"{c}-5", 0)


@pytest.mark.parametrize("k", range(6))
def test_deleting_the_blank_after_a_rate_unit_merges_a_word_into_it(k):
    assert not _p("€2x2/s price", "€2x2/sprice", k)


@pytest.mark.parametrize("k", range(4))
@pytest.mark.parametrize(
    "gold, out",
    [("dm -3", "dm-3"), ("kg -1", "kg-1"), ("dm-3", "dm -3"), ("kg-1", "kg -1")],
)
def test_the_blank_between_a_unit_and_a_signed_number_is_never_deleted_with_the_unit(gold, out, k):
    assert not _p(gold, out, k)


def test_a_slash_letter_after_no_number_is_no_unit():
    # the deleted gold space is in no quantity: cost 1
    assert _p("x/s price", "x/sprice", 1) and not _p("x/s price", "x/sprice", 0)
    assert not any(_p("€2x2/s price", "€2x2/sprice", k) for k in range(6))


def test_a_source_newline_and_an_in_block_br_are_one_blank():
    assert _p("5 kg", "5\nkg", 0)
    assert _p("5 kg", "5<br>kg", 0)
    assert _p("5 kg", "5\nkg", 0, cell=True)
    assert _p("5 kg", "5<br>kg", 0, cell=True)
    assert not _p("5 kg", "<p>5</p><p>kg</p>", 0)


@pytest.mark.parametrize("k", range(6))
@pytest.mark.parametrize("gold, out", [("Pages 1 to 2", "Pages 12"), ("p 1 and 2", "p 12")])
def test_deleting_the_word_between_two_numbers_never_joins_them(gold, out, k):
    assert not _p(gold, out, k)


@pytest.mark.parametrize("k", range(4))
@pytest.mark.parametrize(
    "gold, out, same_as",
    [
        ("pay $10 now", "pay $\n10 now", "pay $ 10 now"),
        ("pay USD 10 now", "pay USD\n10 now", "pay USD 10 now"),
        ("pay €10 now", "pay €\n10 now", "pay € 10 now"),
        ("total 10 here", "total 10\n$ here", "total 10 $ here"),
        ("total 10 here", "total 10\nUSD here", "total 10 USD here"),
        ("total 10 $ here", "total 10\n$ here", "total 10 $ here"),
        ("5 kg", "5\nkg", "5 kg"),
    ],
)
def test_a_source_newline_binds_like_a_blank_for_a_currency_too(gold, out, same_as, k):
    assert _p(gold, out, k) == _p(gold, same_as, k)
    assert _p(gold, out, k, cell=True) == _p(gold, same_as, k, cell=True)


def test_source_newline_between_currency_and_number():
    assert _p("pay $10 now", "pay $\n10 now", 0)
    assert not any(_p("total 10 here", "total 10\n$ here", k) for k in range(6))


@pytest.mark.parametrize("gold, out", [("10⁵·K-1", "10⁵·k-1"), ("10⁵·K⁻¹", "10⁵·k⁻¹")])
def test_a_letter_after_a_dot_and_a_number_with_an_exponent_is_a_word(gold, out):
    assert _p(gold, out, 0) and not found(gold, out, "Cased", 0)


def test_the_same_unit_after_the_same_number_matches_itself_and_is_a_word_at_words():
    assert _p("10⁵·K-1", "10⁵·K-1", 0) and _p("5·K-1", "5·k-1", 0) and not found("5·K-1", "5·k-1", "Cased", 0)


def test_the_case_of_a_spaced_p_unit_is_a_word_case():
    from omni_parse_bench import chain

    def m(g, o, point, k):
        return chain.match(chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), point, k)

    # a spaced letter is an ordinary word: its case is free at Words and one edit at Cased
    assert not m("30 V", "30 v", "Cased", 0) and m("30 V", "30 v", "Cased", 1)
    assert m("30 V", "30 v", "Words", 0)
    # a glued one joins the number and keeps its case
    assert not any(m("30V", "30v", "Cased", k) for k in range(4))
    # another letter is one edit
    assert (
        not m("30 V", "30 W", "Cased", 0) and m("30 V", "30 W", "Cased", 1) and m("30 V", "30 W", "Words", 1)
    )


@pytest.mark.parametrize(
    "gold, out, cell", [(g, o, c) for g, o in SS1B_PAIRS for c in (False, True) if g != "-5"]
)
def test_a_spaced_sign_after_or_before_a_currency_costs_one_blank_both_ways(gold, out, cell):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not _p(a, b, 0, cell=cell) and _p(a, b, 1, cell=cell), (a, b, cell)


@pytest.mark.parametrize(
    "gold, lost",
    [
        ("$ − 5", "$ 5"),
        ("−$5.5 total", "$5.5 total"),
        ("−$5.5 total", "$ 5.5 total"),
        ("$ 5", "$ − 5"),
    ],
)
@pytest.mark.parametrize("cell", [False, True])
def test_a_lost_or_added_sign_fails_at_every_budget(gold, lost, cell):
    for a, b in ((gold, lost), (lost, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k, cell=cell) for k in range(6)), (a, b, cell)


@pytest.mark.parametrize(
    "gold_s, out_s",
    [
        *CODE_HYPHEN,
        *H2_ROWS,
        ("PL8W", "PL-8W"),
        ("MG2A", "MG-2A"),
        ("A12", "A-12"),
        ("F16", "F-16"),
        ("W K1", "W K-1"),
        ("m12", "m-12"),
        ("x2", "x-2"),
    ],
)
def test_a_hyphen_inserted_in_a_code_costs_one(gold_s, out_s):
    if (gold_s, out_s) == ("SPD1220/18/00175", "SPD-1220/18/00175"):
        assert not any(_p(gold_s, out_s, k) for k in range(4)), (gold_s, out_s)
        return
    assert not _p(gold_s, out_s, 0) and _p(gold_s, out_s, 1), (gold_s, out_s)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("CD4F8", "CD4F 8"),
        ("AB4K8", "AB4K 8"),
        ("AB4F8", "AB4F 8"),
        ("FFBB4F8", "FFBB4F 8"),
        ("XY4m8", "XY4m 8"),
    ],
)
def test_a_space_inserted_after_the_letter_of_a_code_is_a_role_change(gold, out):
    # a spaced digit run is a number of its own, the glued one is part of the code: no budget buys it
    assert not any(_p(gold, out, k) for k in range(4)), (gold, out)


@pytest.mark.parametrize("gold, out", [("AB4F 8", "AB4F8"), ("CD4F 8", "CD4F8")])
def test_a_number_the_gold_stands_alone_is_not_glued_into_the_code(gold, out):
    assert not any(_p(gold, out, k) for k in range(5)), (gold, out)


@pytest.mark.parametrize(
    "gold",
    [
        "H2a-24 signs shall be mounted a minimum of",
        "K3m-12 signs shall be",
        "B5s-7 signs shall be",
        "X9kg-3 signs shall be",
        "the H2a-24 signs",
    ],
)
def test_the_case_fold_at_words_reaches_a_code_that_holds_unit_letters(gold):
    page = "unrelated words that say nothing " + gold.upper()
    assert _p(gold, page, 0), (gold, page)


@pytest.mark.parametrize("gold, out", [("½0", "1/20"), ("A7 lorem", "#7 lorem")])
def test_a_change_of_role_is_no_edit_at_any_budget_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k) for k in range(4)), (a, b)


@pytest.mark.parametrize("s", ["PL-8W", "MG-2A", "XR-1020V", "pL-8W", "m-2K"])
def test_a_letter_after_the_exponent_digits_makes_a_code_not_an_exponent(s):
    # `PL-8W` etc. are Codes with no exposed Qty
    assert _all_qty(s) == [], s


@pytest.mark.parametrize("s", ["pL-8", "kg m-2 s-1", "PL-8 ", "PL-8,", "M-1s-1", "W·K-1"])
def test_a_dash_before_exponent_digits_that_end_the_token_is_an_exponent(s):
    # no unit-exponent-dash dictionary; hyphen after letters is a Sym, digits are unsigned
    assert all(not t.canon.startswith("-") for t in _all_qty(s)), s


def test_a_number_before_a_one_letter_unit_keeps_its_exponent():
    # `5 m-2.` reads `Qty("5")`, `Word("m")`, `Sym("-")`, `Qty("2")`
    assert _first_qty("5 m-2.").text == "5"


@pytest.mark.parametrize(
    "gold, out",
    [
        ("kg m-2", "kg m2"),
        ("m-2 s", "m2 s"),
        ("s-1 m", "s1 m"),
        ("W m-2 sr-1", "W m2 sr-1"),
        ("5 m-2", "5 m2"),
        ("5 kg-1", "5 kg1"),
        ("5 cm-3", "5 cm3"),
        ("m-2·s", "m2·s"),
        ("kg/m-2", "kg/m2"),
    ],
)
# in a Quantity or a run of 2+ units
def test_the_sign_of_a_unit_exponent_is_protected_in_unit_context_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k) for k in range(4)), (a, b)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("pL-8", "pL8"),
        ("PL-8", "PL8"),
        ("m-2", "m2"),
        ("kg-1", "kg1"),
        ("cm-3", "cm3"),
        ("sr-1", "sr1"),
        ("A-2", "A2"),
        ("B-7", "B7"),
        ("Room B-7", "Room B7"),
        ("the H-2 gas", "the H2 gas"),
        ("C-3.", "C3."),
        ("model m-3 here", "model m3 here"),
    ],
)
def test_outside_unit_context_the_hyphen_is_a_code_hyphen_costing_one(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not _p(a, b, 0) and _p(a, b, 1), (a, b)


def test_kg_1st_is_a_word_with_no_exponent():
    from omni_parse_bench.reading import reader

    # '1st' is one Word: no unit letters follow the digit, so the dash is no exponent's
    assert [t.cls for t in reader.tokenize("kg-1st")] == ["Word", "Sym", "Word"]


@pytest.mark.parametrize("gold, out", [("kg-1st", "kg1st")])
def test_kg_1st_has_no_exponent_so_a_hyphen_is_one_edit_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not _p(a, b, 0) and _p(a, b, 1), (a, b)


@pytest.mark.parametrize("gold, out", [("m-2/s", "m2/s"), ("kg m-2 s", "kg m2 s")])
def test_a_slash_after_the_exponent_digit_before_a_listed_unit_keeps_the_exponent_sign(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k) for k in range(4)), (a, b)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("EV RNA-400 mL", "EV RNA-400mL"),
        ("EV RNA-400 mL of culture (ng)", "EV RNA-400mL of culture (ng)"),
        ("EV RNA-400mL", "EV RNA-400 mL"),
    ],
)
def test_a_multi_letter_unit_after_a_code_separator_is_a_word_when_spaced(gold, out):
    # a spaced unit is an ordinary word: the blank before it costs one edit, absent on either side
    for point in ("Cased", "Words"):
        assert not found(gold, out, point, 0) and found(gold, out, point, 1), (gold, out)


@pytest.mark.parametrize("page", ["Box 111 C-7-30", "Box 111 B-7-30", "Box 111 m-7-30"])
def test_a_hyphen_and_a_digit_after_the_exponent_digit_continue_a_code(page):
    from omni_parse_bench.scorers.unit_tests import schema

    assert text_claims.present(schema.Present(schema.Number("111")), views.html(f"<p>{page}</p>"))[0], page


@pytest.mark.parametrize("gold, out", [("5 m-2", "5 m2"), ("5 m-2.", "5 m2."), ("kg m-2", "kg m2")])
def test_a_real_exponent_before_a_blank_or_punctuation_stays_protected(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k) for k in range(4)), (a, b)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("100 $12", "100$12"),
        ("100 €12", "100€12"),
        ("2023 $1,000", "2023$1,000"),
    ],
)
def test_a_gold_space_deletion_that_re_reads_the_same_is_free(gold, out):
    # the blank before a currency sign leaves the token sequence unchanged (laws.md: a blank is free exactly
    # when removing it leaves the token sequence unchanged); `10 kg` and `1/2 kg` are not here: the glued
    # letters join the number
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("sym, code", ISO_PAIRS)
@pytest.mark.parametrize("gold, out", ISO_MIRROR)
def test_an_iso_code_has_the_verdict_of_the_currency_symbol(gold, out, sym, code, k):
    # ISO codes are ordinary 3-letter words (identical verdict to `XYZ` both ways)
    assert _p(gold.replace("C", code), out.replace("C", code), k) == _p(
        gold.replace("C", "XYZ"), out.replace("C", "XYZ"), k
    ), (gold, out, code, k)
    assert _p(out.replace("C", code), gold.replace("C", code), k) == _p(
        out.replace("C", "XYZ"), gold.replace("C", "XYZ"), k
    ), (out, gold, code, k)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("sym, code", [("$", "USD"), ("€", "EUR"), ("£", "GBP")])
@pytest.mark.parametrize("gold, out", W8_PASS)
def test_a_currency_between_two_numbers_prefixes_the_following_one(gold, out, sym, code, point):
    from omni_parse_bench import chain

    # the blank before a currency sign or code is not a
    # letter or digit seam: deleting it is free, for the sign and the code alike
    # currency symbols keep positional binding; ISO codes are ordinary words
    g, o = (
        chain.tokens_of_gold(gold.replace("C", sym)),
        chain.tokens_of_output(f"<p>{out.replace('C', sym)}</p>"),
    )
    assert chain.match(g, o, point, 0), (gold, out, sym)


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("sym, code", ISO_PAIRS)
@pytest.mark.parametrize("gold, out", ISO_SIGNED)
def test_a_code_before_a_signed_number_has_the_verdict_of_the_symbol(gold, out, sym, code, k):
    # ISO codes are ordinary 3-letter words (identical verdict to `XYZ` both ways)
    assert _p(gold.replace("C", code), out.replace("C", code), k) == _p(
        gold.replace("C", "XYZ"), out.replace("C", "XYZ"), k
    ), (gold, out, code, k)
    assert _p(out.replace("C", code), gold.replace("C", code), k) == _p(
        out.replace("C", "XYZ"), gold.replace("C", "XYZ"), k
    ), (out, gold, code, k)


@pytest.mark.parametrize("blank", ["\u3000", "\u2003", "\t", "\r", "\n", "\u00a0\u3000"])
@pytest.mark.parametrize("gold", ["45 $", "45 \u20ac", "45 %", "A - 0", "x - 5"])
def test_a_gap_before_a_unit_or_a_separator_is_free_across_any_blank(gold, blank):
    # the blank between a figure and its currency sign or percent, and the one around a separator
    # hyphen, is any blank of the fold

    for exact in (False, True):
        test = schema.Present(schema.Text(gold, 0, (), exact))
        for page in (gold.replace(" ", blank), gold.replace(" ", blank, 1)):
            with witness_check(locals()):
                assert text_claims.present(test, views.html(f"<p>{page}</p>"))[0], (gold, page, exact)


@settings(max_examples=25, deadline=None)
@given(
    sym=st.sampled_from(("$", "€", "£", "¥", "円")),
    n=st.sampled_from(("5", "12.5", "100")),
    pos=st.sampled_from(("pre", "pre_sp", "post", "post_sp")),
)
@example(sym="$", n="5", pos="pre")
@example(sym="€", n="12.5", pos="post_sp")
def test_currency_position_and_iso_as_word_invariance(sym: str, n: str, pos: str) -> None:
    """D14/A4: all 4 currency positions match at k=0, bare n is found inside each,
    and ISO codes act like XYZ."""
    forms = {
        "pre": f"{sym}{n}",
        "pre_sp": f"{sym} {n}",
        "post": f"{n}{sym}",
        "post_sp": f"{n} {sym}",
    }
    q = forms[pos]
    for other in forms.values():
        assert found(q, other, "Words", 0)
    assert found(n, q, "Words", 0)
    for code in ("USD", "EUR", "GBP"):
        assert _p(f"{code} {n}", f"{code} {n}", 0) == _p(f"XYZ {n}", f"XYZ {n}", 0)


@pytest.mark.parametrize(
    "gold, out, point, k",
    [("€0x1F m2", "€0x1Fm2", "Cased", 1)],
)
def test_deleting_the_space_between_a_structured_quantity_and_a_code_fails(gold, out, point, k):
    assert not found(gold, out, point, k)


@pytest.mark.parametrize(
    "gold, page",
    [
        ("2023", "FY_2023"),
        ("5", "x_5_y"),
        ("12", "A-12b"),
        ("run_400 mL", "run_400mL"),
        ("run_400mL", "run_400 mL"),
        ("run_400 mL", "run_400 mL"),
    ],
)
def test_a_digit_run_after_a_separator_is_exposed_underscore_included(gold, page):
    # a bare `12` is exposed after `_`, not after `-`; a spaced unit differs from a glued one
    assert _p(gold, page, 0) is (gold == page or page in ("A_12b", "FY_2023", "x_5_y"))


@pytest.mark.parametrize("text", ["$", "€", "₹", "円"])
def test_a_currency_sign_is_a_currency_symbol(text):
    assert classes.is_currency_symbol(text)


@pytest.mark.parametrize("text", ["$5", "ๆู", "कि", "é", "US$"])
def test_a_text_of_several_code_points_is_no_currency_symbol_and_does_not_raise(text):
    # a cell's text may be a cluster of several code points; the check reads it, never raises on it
    assert not classes.is_currency_symbol(text)
