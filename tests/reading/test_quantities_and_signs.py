"""Quantity scanning, sign roles (D13), leading-dot & raised-dot decimals, digit grouping spaces,
and bracket lists (A4, A5, D13)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import schema, table_cells, text_claims

_NARROW_SPACES = ("\u202f", "\u2009")
_WIDE_SPACES = (" ", "\u00a0")
_GROUP_SPACES = ["\u00a0", "\u202f", "\u2009"]

_SS1_PAIRS = [
    ("− 0.756", "−0.756"),
    ("(− 5)", "(-5)"),
    ("x = − 5", "x = −5"),
    ("a: + 7", "a: +7"),
    ("; ± 3", "; ±3"),
]


def _gold(s: str, **kw) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text)
        for t in reader.tokenize(s, **kw)
        if t.cls not in ("Space", "Break")
    ]


def _qtys(s: str) -> list[str]:
    return [x for c, x in _gold(s) if c == "Qty"]


def _p(gold: str, page: str, k: int, cell: bool = False) -> bool:
    if cell:
        return table_cells.table_cell(
            table_cells.TableCell(gold, {}, k),
            views.html(f"<table><tr><td>{page}</td></tr></table>"),
        )[0]
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


@settings(max_examples=25, deadline=None)
@given(
    n=st.sampled_from(("0.756", "5", "13.20")),
    sign=st.sampled_from(("-", "−", "+")),
    left=st.sampled_from(("", "(", "x = ", "net ")),
)
@example(n="0.756", sign="−", left="")
@example(n="5", sign="−", left="(")
@example(n="5", sign="−", left="x = ")
@example(n="5", sign="−", left="net ")
def test_sign_role_and_atomic_sign_law(n: str, sign: str, left: str) -> None:
    """D13/A4: without a left operand, spaced vs glued sign costs 1 blank both ways;
    with a left operand, they differ at every k."""
    if left == "" and sign == "-":
        return  # line-start '- ' is a list bullet, not a sign
    right = ")" if left == "(" else ""
    spaced = f"{left}{sign} {n}{right}"
    glued = f"{left}{sign}{n}{right}"
    if left == "net ":
        for k in range(5):
            assert not _p(spaced, glued, k)
            assert not _p(glued, spaced, k)
    else:
        assert not _p(spaced, glued, 0) and _p(spaced, glued, 1)
        assert not _p(glued, spaced, 0) and _p(glued, spaced, 1)
        bare = f"{left}{n}{right}"
        assert not any(_p(spaced, bare, k) for k in range(5))


@settings(max_examples=48, deadline=None)
@given(
    hi=st.integers(1, 999),
    lo=st.integers(100, 999),
    narrow=st.sampled_from(_NARROW_SPACES),
    wide=st.sampled_from(_WIDE_SPACES),
    tail=st.sampled_from(("", ",5", ".5", ".50")),
)
@example(hi=1, lo=240, narrow="\u2009", wide=" ", tail="")
@example(hi=1, lo=240, narrow="\u202f", wide="\u00a0", tail="")
@example(hi=12, lo=345, narrow="\u2009", wide="\u00a0", tail=",5")
@example(hi=12, lo=345, narrow="\u202f", wide=" ", tail=".50")
def test_narrow_vs_wide_digit_group_space_law(hi: int, lo: int, narrow: str, wide: str, tail: str) -> None:
    """A4: narrow digit-group spaces join into the unspaced number; wide spaces match plain space
    and never narrow."""
    narrow_s = f"{hi}{narrow}{lo}{tail}"
    unspaced_s = f"{hi}{lo}{tail}"
    wide_s = f"{hi}{wide}{lo}{tail}"
    plain_s = f"{hi} {lo}{tail}"
    for pt in ("Cased", "Words"):
        assert found(narrow_s, unspaced_s, pt, 0)
        assert found(unspaced_s, narrow_s, pt, 0)
        assert found(wide_s, plain_s, pt, 0)
        assert found(plain_s, wide_s, pt, 0)
        assert not found(narrow_s, plain_s, pt, 0)
        assert not found(plain_s, narrow_s, pt, 0)


@pytest.mark.parametrize(
    "s, want",
    [
        ("1,240.5", ["1,240.5"]),
        ("1,000 vs 1000", ["1,000", "1000"]),
        ("1,5 vs 1.5", ["1,5", "1.5"]),
        ("1.2.3 and 1.2", ["1.2.3", "1.2"]),
        ("12 500", ["12", "500"]),
        ("1'000", ["1'000"]),
        ("٣ and 3", ["٣", "3"]),
        ("１２３", ["123"]),
        ("−5", ["-5"]),
        ("－5", ["-5"]),
        ("3．14", ["3.14"]),
        ("1e3 and 10^2", ["1e3", "10", "2"]),
        ("1e-3", ["1e-3"]),
        ("2E5", ["2E5"]),
        ("10²", ["10", "2"]),
        ("10⁻²", ["10", "-2"]),
        ("5³⁴", ["5", "34"]),
        ("$45 €45 ¥45 ₹45", ["$45", "€45", "¥45", "₹45"]),
        ("-$45", ["-$45"]),
        ("45%", ["45%"]),
        ("5‰", ["5‰"]),
        ("1M and 1m", []),
        ("10kg", []),
        ("3千 3万", ["3千", "3万"]),
        ("12 3万", ["12", "3万"]),
        ("1/2 and 1/3", ["1", "2", "1", "3"]),
        ("½ and 1⁄3", ["1/2", "1/3"]),
        ("12/05/2024", ["12/05/2024"]),
        ("1 / 2", ["1", "2"]),
        ("+1.55 ±0.3", ["+1.55", "0.3"]),
        ("5kg/m", []),
        ("3/4kg", ["3"]),
    ],
)
def test_quantities(s, want):
    assert _qtys(s) == want


@pytest.mark.parametrize(
    "s, want",
    [
        ("10-12", [("Qty", "10"), ("Sym", "-"), ("Qty", "12")]),
        ("x-5", [("Word", "x"), ("Sym", "-"), ("Qty", "5")]),
        ("(-5)", [("Sym", "("), ("Qty", "-5"), ("Sym", ")")]),
        ("= -5", [("Sym", "="), ("Qty", "-5")]),
        ("a -5", [("Word", "a"), ("Qty", "-5")]),
        ("- 0.756", [("Bullet", "- "), ("Qty", "0.756")]),
        ("a - 0.756", [("Word", "a"), ("Sym", "-"), ("Qty", "0.756")]),
        ("a − 0.756", [("Word", "a"), ("Sym", "−"), ("Qty", "0.756")]),
        ("5 − 3", [("Qty", "5"), ("Sym", "−"), ("Qty", "3")]),
        ("中-5", [("Word", "中"), ("Qty", "-5")]),
        ("COVID-19", [("Word", "COVID"), ("Sym", "-"), ("Qty", "19")]),
    ],
)
def test_signs(s, want):
    assert _gold(s) == want


def test_a_quantity_keeps_its_case_and_its_script():
    a, b = _gold("1M")[0], _gold("1m")[0]
    assert a != b
    assert _gold("٣") != _gold("3")


def test_a_grouping_space_is_part_of_a_quantity_and_a_sign_gap_is_not():
    assert _gold("1\u2009234")[0] == ("Qty", "1234") == _gold("1234")[0]
    assert reader.tokenize("1\u2009234")[0].text == "1\u2009234"
    assert _gold("a - 0.756") == [("Word", "a"), ("Sym", "-"), ("Qty", "0.756")]


def test_a_quantity_keeps_its_spelling_through_the_fold():
    q_toks = [t for t in reader.read("<p>１２３ 4,5</p>").tokens if t.cls == "Qty"]
    assert [t.canon for t in q_toks] == ["123", "4,5"]
    assert [t.text for t in q_toks] == ["１２３", "4,5"]


@pytest.mark.parametrize("sign", ["±", "-", "+", "\u2212"])
def test_a_sign_glued_after_a_letter_is_a_symbol_the_plus_minus_sign_too(sign):
    glued = [(t.cls, t.text) for t in reader.read(f"<p>x{sign}5</p>").tokens]
    assert glued == [("Word", "x"), ("Sym", sign), ("Qty", "5")]
    spaced = [(t.cls, t.text) for t in reader.read(f"<p>x {sign}5</p>").tokens]
    assert spaced == [("Word", "x"), ("Space", " "), ("Qty", f"{sign}5")]


def test_left_operand_field():
    toks_net = reader.read("<p>net − 5</p>").tokens
    sign = next(t for t in toks_net if t.cls == "Sym" and t.text == "−")
    assert sign.left_operand is True
    for html in ("<p>(− 5)</p>", "<p>$ − 5</p>", "<p>(− x)</p>", "<p>$ − x</p>"):
        toks = reader.read(html).tokens
        assert not any(t.left_operand for t in toks), html


def test_pm_value_before_field():
    for html in ("<p>98.06 ±0.14</p>", "<p>6% ± 2%</p>"):
        toks = reader.read(html).tokens
        pm = next(t for t in toks if t.cls == "Sym" and t.text == "±")
        assert pm.pm_value_before is True, html
    for html in ("<p>x ±5%</p>", "<p>±12</p>", "<p>x ± 5%</p>", "<p>± 12</p>"):
        toks = reader.read(html).tokens
        assert not any(t.pm_value_before for t in toks), html


@pytest.mark.parametrize(
    "gold, out",
    [("x ( $7,2016", "x ( $7, 2016"), ("( 年 1,000 V", "see ( 年 1, 000 V here")],
)
def test_an_unclosed_bracket_is_no_list_context(gold, out):
    assert not found(gold, out, "Words", 1)


def test_a_closed_bracket_is_still_a_list_context():
    assert found("x ($7,2016)", "x ($7, 2016)", "Words", 1)


def test_a_dash_after_a_citation_mark_is_a_sign():
    assert found("[1] -3 %", "[1]-3 %", "Cased", 2)
    assert not found("(3) -5", "(3)-5", "Words", 3)


@pytest.mark.parametrize(
    "gold, out",
    [("(1, 2]", "(1,2]"), ("[1, 2)", "[1,2)"), ("{1, 2)", "{1,2)"), ("(1, 2]", "(1, 2)")],
)
def test_mismatched_brackets_are_no_list_context(gold, out):
    assert not found(gold, out, "Words", 0)


@pytest.mark.parametrize(
    "gold, out", [("3,5 7", "3,5\u00a07"), ("3.5 7", "3.5\u00a07"), ("3,5\u00a07", "3,5 7")]
)
def test_a_no_break_space_after_a_decimal_is_a_plain_space_at_text(gold, out):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Cased", 0)


def test_a_no_break_space_inside_a_digit_group_is_free_at_text():
    assert chain.match(chain.tokens_of_gold("1 000"), chain.tokens_of_output("<p>1\u00a0000</p>"), "Cased", 0)
    assert chain.match(chain.tokens_of_gold("1 000"), chain.tokens_of_output("<p>1\u00a0000</p>"), "Cased", 1)


@pytest.mark.parametrize("gold, out", _SS1_PAIRS)
def test_a_spaced_sign_with_no_left_operand_costs_one_blank_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not _p(a, b, 0) and _p(a, b, 1), (a, b)


@pytest.mark.parametrize("gold, out", [("− 0.756", "−0.756"), ("−0.756", "− 0.756")])
def test_the_same_in_a_table_cell(gold, out):
    assert not _p(gold, out, 0, cell=True) and _p(gold, out, 1, cell=True)


def test_two_blanks_cost_two():
    for a, b in (("+ 0.30 (+ 23%)", "+0.30 (+23%)"), ("+0.30 (+23%)", "+ 0.30 (+ 23%)")):
        with witness_check(locals()):
            assert not _p(a, b, 1) and _p(a, b, 2)


@pytest.mark.parametrize(
    "gold, lost",
    [("− 0.756", "0.756"), ("(− 5)", "(5)"), ("0.756", "− 0.756")],
)
def test_a_lost_or_added_sign_fails_at_every_budget(gold, lost):
    assert not any(_p(gold, lost, k) for k in range(5)), (gold, lost)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("12.20 -13.20", "12.20 - 13.20"),
        ("(3) -4", "(3) - 4"),
        ("5 kg -2", "5 kg - 2"),
        ("net −5", "net − 5"),
        ("USD −5", "USD − 5"),
    ],
)
def test_with_a_left_operand_spaced_and_glued_signs_differ_at_every_budget_both_ways(gold, out):
    for a, b in ((gold, out), (out, gold)):
        with witness_check(locals()):
            assert not any(_p(a, b, k) for k in range(5)), (a, b)
        with witness_check(locals()):
            assert not any(_p(a, b, k, cell=True) for k in range(5)), (a, b)


@pytest.mark.parametrize("sep", ["\u202f", "\u2009"])
def test_a_changed_digit_or_a_dropped_group_space_still_fails(sep):
    for gold, out in (
        (f"1{sep}240", "1 241"),
        ("1 240", f"1{sep}241"),
        (f"1{sep}240", "12 40"),
    ):
        with witness_check(locals()):
            assert not any(found(gold, out, "Cased", k) for k in range(3)), (gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Total 5,", "Total 5, 6"),
        ("meet C&MS Items 630,", "meet C&MS Items 630, 632, 633 and"),
        ("conform with C&MS 625.11 and 725.06,", "conform with C&MS 625.11 and 725.06, 730"),
        ("A 630,", "A 630, 632"),
        ("630,", "630, x"),
    ],
)
def test_a_gold_that_stops_at_the_comma_of_a_list_of_numbers_passes(gold, out):
    assert _p(gold, out, 0) and _p(gold, out, 1), (gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [("Total 5,", "Total 5; 6"), ("Total 5,", "Total 5 6"), ("Total 5, 7", "Total 5, 6")],
)
def test_a_dropped_comma_or_a_changed_digit_still_fails(gold, out):
    assert not _p(gold, out, 0), (gold, out)


@pytest.mark.parametrize("sep", _GROUP_SPACES)
@pytest.mark.parametrize("tail", ["", ",5", ".5", ".50"])
@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
def test_a_grouped_number_matches_itself_at_every_point(sep, tail, point):
    s = f"12{sep}345{tail}"
    assert found(s, s, point, 0), (s, point)


@pytest.mark.parametrize("sep", [" "] + _GROUP_SPACES)
def test_the_decimal_mark_stays_protected_beside_a_group_separator(sep):
    assert not found(f"12{sep}345,5", "12 345.5", "Cased", 0) and not found(
        f"12{sep}345,5", "12 345.5", "Cased", 1
    )
    assert not found(f"12{sep}345,5", "12 345.5", "Cased", 0) and not found(
        f"12{sep}345,5", "12 345.5", "Words", 0
    )


def test_a_nbsp_between_two_numbers_is_free_at_text():
    for gold, out in (("12 34", "12\u00a034"), ("12\u00a034", "12 34")):
        with witness_check(locals()):
            assert found(gold, out, "Cased", 0), (gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [("863.", "in 863. 18"), ("item 5.", "item 5. 6 more"), ("12.", "of 12. 3"), ("863.", "in 863. x")],
)
def test_a_gold_ending_in_a_period_is_found_before_a_blank_and_digits(gold, out):
    assert all(found(gold, out, pt, 0) for pt in ("Cased", "Words")), (gold, out)


def test_a_matched_pair_is_a_list_context_gold_space_free():
    assert found("([1, 2])", "([1, 2])", "Words", 0)


@pytest.mark.parametrize("gold, out", [("(1, 2)", "(1,2)"), ("{1, 2}", "{1,2}")])
def test_the_blank_after_a_comma_between_numbers_costs_one(gold, out):
    assert not found(gold, out, "Words", 0) and found(gold, out, "Words", 1)


@pytest.mark.parametrize("blank", ["\n", "\r", "　", " ", "\t", " \u00a0", "\n\n", "　　"])
@pytest.mark.parametrize("exact", [False, True])
def test_a_spaced_sign_after_a_comma_reads_across_any_blank(blank, exact):
    test = schema.Present(schema.Text("0 , - 0", 0, (), exact))
    assert text_claims.present(test, views.html(f"<p>0 , -{blank}0</p>"))[0]
    assert not text_claims.present(test, views.html("<p>0 , -0</p>"))[0]


def test_a_tab_before_a_plus_minus_is_a_blank_so_the_plus_minus_is_the_operator():
    held = [(t.cls, t.text) for t in chain.tokens_of_gold("69.12\t±6.11")]
    assert [x for x in held if x[0] != "Space"] == [("Qty", "69.12"), ("Sym", "±"), ("Qty", "6.11")], held
    page = views.html("<pre>69.12\t±6.11</pre>")
    assert text_claims.present(schema.Present(schema.Text("69.12\t\u00b16.11", 0)), page)[0]
    assert text_claims.present(schema.Present(schema.Text("69.12 ± 6.11", 0)), page)[0]


@pytest.mark.parametrize(
    "text, classes",
    [
        ("7a\u0667", ["Word", "Qty"]),
        ("\u0667a7", ["Word", "Qty"]),
        ("7\u0667", ["Qty", "Qty"]),
        ("a\u0667", ["Word"]),
    ],
)
def test_the_part_after_a_change_of_numeral_system_is_its_own_quantity(text, classes):
    for toks in (chain.tokens_of_gold(text), chain.tokens_of_output(f"<p>{text}</p>")):
        assert [t.cls for t in toks] == classes


def test_fold_leaves_money_alone():
    assert "$1,000.01" in chain.fold_text("b $1,000.01 to $2,000.00")
    form = "Amount enclosed $____ Date paid ____ Balance $"
    assert chain.fold_text(form) == "amount enclosed $____ date paid ____ balance $"


def test_fold_keeps_a_raised_dot_everywhere():
    assert chain.fold_text("4·5 and 0∙7") == "4·5 and 0∙7"
    assert chain.fold_text("mol·dm") == "mol·dm"


def test_fold_keeps_the_printed_number_signs():
    assert "؀" in chain.fold_text("؀١٢")
    assert chain.fold_text("۝12") != chain.fold_text("12")


@pytest.mark.parametrize(
    "text",
    [
        "·79",
        " ·2480550383",
        "a ·2",
        "(·5)",
        "[·5]",
        "{·5}",
        "-·25",
        "+·25",
        "−·25",
        "±·25",
        "$·5",
        "£·5",
        "€·5",
        "¥·5",
        "p<·05",
        "p=·05",
        "r=·45",
        "≈·5",
        "~·5",
        "×·5",
        "a/·5",
        "a:·5",
        '"·5',
        "≥·5",
        "%·5",
        "<·5",
    ],
)
def test_a_leading_raised_dot_stays_a_raised_dot_in_the_fold(text):
    assert "·" in chain.fold_text(text) and "." not in chain.fold_text(text)


def test_a_raised_dot_between_two_digits_stays_a_raised_dot():
    assert chain.fold_text("2·3") == "2·3" and chain.fold_text("2∙3") == "2∙3"


@pytest.mark.parametrize("text", ["(a)·1", "x)·2", "A·1", "太原·2020", "a·1", "x]·2", "x}·2", "ab·5", "Ö·5"])
def test_a_raised_dot_after_anything_else_is_a_separator_not_a_decimal(text):
    assert "·" in chain.fold_text(text) and "." not in chain.fold_text(text).replace("·", "")


@pytest.mark.parametrize(
    "spaced, glued",
    [("; ± 3", "; ±3"), ("; ± 3", ";±3"), ("; ∓ 3", "; ∓3"), ("; ∓ 3", ";∓3")],
)
def test_spaced_plus_minus_after_semicolon_costs_one_blank_both_ways(spaced, glued):
    """D13: `±`/`∓` with no left operand binds to its number; the blank costs 1 both ways."""
    for a, b in ((spaced, glued), (glued, spaced)):
        for pt in ("Cased", "Words"):
            assert not found(a, b, pt, 0) and found(a, b, pt, 1), (a, b, pt)


@settings(max_examples=25, deadline=None)
@given(
    opener=st.sampled_from((";", ":", ",", "(", "=")),
    sign=st.sampled_from(("±", "∓")),
    num=st.sampled_from(("3", "0.5", "12")),
    gap_after_opener=st.sampled_from(("", " ")),
)
def test_spaced_plus_minus_without_left_operand_costs_one_both_ways(opener, sign, num, gap_after_opener):
    """Metamorphic (both directions): adding or removing the blank between `±`/`∓` and its number
    with no left operand costs exactly 1 edit at Cased and Words."""
    close = ")" if opener == "(" else ""
    spaced = f"{opener} {sign} {num}{close}"
    glued = f"{opener}{gap_after_opener}{sign}{num}{close}"
    for a, b in ((spaced, glued), (glued, spaced)):
        for pt in ("Cased", "Words"):
            assert not found(a, b, pt, 0) and found(a, b, pt, 1), (a, b, pt)


_PM_DIGIT_SCRIPTS = (
    ("ASCII", "0123456789"),
    ("Arabic-Indic", "٠١٢٣٤٥٦٧٨٩"),
    ("Persian", "۰۱۲۳۴۵۶۷۸۹"),
    ("Devanagari", "०१२३४५६७८९"),
    ("Thai", "๐๑๒๓๔๕๖๗८๙"),
)


def _tr_digits(text: str, digits: str) -> str:
    return text.translate(str.maketrans("0123456789", digits))


@pytest.mark.parametrize(
    "spaced, glued, right_bare",
    [
        ("5 € ± 2 €", "5 € ±2 €", "2 €"),
        ("5€ ± 2€", "5€ ±2€", "2€"),
        ("12$ ± $5", "12$ ±$5", "$5"),
        ("5‰ ± 2‰", "5‰ ±2‰", "2‰"),
        ("5‱ ± 2‱", "5‱ ±2‱", "2‱"),
        ("12 ± .5", "12 ±.5", ".5"),
        ("12 ± $ 5", "12 ±$ 5", "$ 5"),
        ("5.0 m² ± 0.2", "5.0 m² ±0.2", "0.2"),
        ("5.0 m⁻¹ ± 0.2", "5.0 m⁻¹ ±0.2", "0.2"),
    ],
)
@pytest.mark.parametrize("_script, digits", _PM_DIGIT_SCRIPTS)
def test_binary_pm_after_currency_permille_sup_and_before_dot_or_spaced_currency(
    spaced, glued, right_bare, _script, digits
):
    """chain.md N1 (`operator_blanks`): binary `±` between values ignores blanks both ways and sets
    `pm_value_before=True`, identically across digit scripts."""
    s_t, g_t, r_t = (_tr_digits(x, digits) for x in (spaced, glued, right_bare))
    for a, b in ((s_t, g_t), (g_t, s_t)):
        assert found(a, f"<p>{b}</p>", "Cased", 0), (a, b)
    assert found(r_t, f"<p>{g_t}</p>", "Cased", 0), (r_t, g_t)
    toks = reader.read(f"<p>{g_t}</p>").tokens
    pm = next(t for t in toks if t.cls == "Sym" and t.text == "±")
    assert pm.pm_value_before is True, toks


@pytest.mark.parametrize("_script, digits", _PM_DIGIT_SCRIPTS)
def test_binary_pm_html_sup_unit_matches_unicode_glyph(_script, digits):
    """A2 + chain.md N1: HTML `<sup>` unit before `±` matches its Unicode glyph form in both directions,
    and script-digit `<sup>` exponents behave identically under spacing."""
    v = _tr_digits("5.0", digits)
    w = _tr_digits("0.2", digits)
    html_glued = f"<p>{v} m<sup>2</sup> ±{w}</p>"
    html_spaced = f"<p>{v} m<sup>2</sup> ± {w}</p>"
    glyph_glued = f"{v} m² ±{w}"
    glyph_spaced = f"{v} m² ± {w}"
    for claim, html in (
        (glyph_spaced, html_glued),
        (glyph_glued, html_spaced),
        (w, html_glued),
    ):
        assert found(claim, html, "Cased", 0), (claim, html)
    for html in (html_glued, html_spaced):
        pm = next(t for t in reader.read(html).tokens if t.cls == "Sym" and t.text == "±")
        assert pm.pm_value_before is True, html
    # Script-digit exponent inside <sup> (no Unicode glyph equivalent) still gets binary ±.
    exp = _tr_digits("2", digits)
    s_glued = f"<p>{v} m<sup>{exp}</sup> ±{w}</p>"
    s_spaced = f"{v} m<sup>{exp}</sup> ± {w}"
    assert found(s_spaced, s_glued, "Cased", 0), (s_spaced, s_glued)
    assert found(w, s_glued, "Cased", 0), (w, s_glued)
    pm = next(t for t in reader.read(s_glued).tokens if t.cls == "Sym" and t.text == "±")
    assert pm.pm_value_before is True, s_glued


@pytest.mark.parametrize(
    "html, forbidden",
    [
        ("<p>±$5</p>", ("5", "$5")),
        ("<p>x ±5%</p>", ("5", "5%")),
    ],
)
def test_unary_pm_remains_atomic_with_pm_value_before_false(html, forbidden):
    toks = reader.read(html).tokens
    assert not any(t.pm_value_before for t in toks), html
    for claim in forbidden:
        assert not found(claim, html, "Cased", 0), (claim, html)


@settings(max_examples=30, deadline=None)
@given(
    left=st.sampled_from(("5", "5%", "5‰", "5 €", "5.0 mg", "5.0 m²", "5.0 m<sup>2</sup>", "5.0 m⁻¹")),
    right=st.sampled_from(("2", ".5", "2%", "$5", "$ 5")),
    digits=st.sampled_from([d for _, d in _PM_DIGIT_SCRIPTS]),
)
def test_binary_pm_spacing_is_symmetric_across_forms_and_scripts(left, right, digits):
    """Metamorphic (N1, both directions): all four spacing patterns around binary `±` agree."""
    l_t, r_t = _tr_digits(left, digits), _tr_digits(right, digits)
    forms = (f"{l_t}±{r_t}", f"{l_t} ±{r_t}", f"{l_t}± {r_t}", f"{l_t} ± {r_t}")
    for a in forms:
        for b in forms:
            assert found(a, f"<p>{b}</p>", "Cased", 0), (a, b)

