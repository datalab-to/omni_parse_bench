"""N1-N3: `table_cell` reads a cell through the chain and the shared laws when
`quantity_spec` is on (k = max_diffs, point Words, Cased with exact_case), not through the legacy fuzzy ratio
on `normalize.fold`; and the enclosed alphanumerics U+2460-24FF stay out of NFKC, one reading everywhere."""

import html

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims


def cell(gold: str, page_text: str, k: int = 0) -> bool:
    page = f"<table><tr><td>{html.escape(page_text, quote=False)}</td></tr></table>"
    return table_cells.table_cell(table_cells.TableCell(gold, {}, k), views.html(page))[0]


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8%", "4.8"),
        ("$12", "12"),
        ("5 kg", "5 mg"),
        ("①②", "12"),
        ("⑴", "1"),
        ("1", "⑴"),
        ("①", "②"),
    ],
)
def test_n1_a_table_cell_is_not_the_cell_the_fuzzy_ratio_would_accept(gold, out, k):
    assert not cell(gold, out, k)


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): a cell
# `x²` is not the cell `x2` -> it is (a raised digit is the plain digit)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_n1_a_table_cell_is_not_the_cell_the_fuzzy_ratio_would_accept_superseded(k):
    assert cell("x²", "x2", k)


@pytest.mark.parametrize("gold, out", [("⒈", "1."), ("⑴", "(1)")])
def test_p3_a_table_cell_with_a_parenthesized_or_full_stop_numeral_is_what_it_prints(gold, out):
    assert cell(gold, out, 0)


@pytest.mark.parametrize("gold, out", [("①", "1"), ("1", "①"), ("⑪", "11"), ("11", "⑪"), ("A ①", "A 1")])
def test_p3_a_table_cell_with_an_enclosed_numeral_is_not_its_plain_number(gold, out):
    assert not cell(gold, out, 0)
    assert cell(gold, gold, 0)


@pytest.mark.parametrize(
    "gold, out",
    [("5 kg", "5 kg"), ("4.8%", "4.8 %"), ("x²", "x²"), ("①", "①"), ("$12", "$ 12"), ("Revenue", "revenue")],
)
def test_n1_a_table_cell_still_equals_its_own_reading(gold, out):
    assert cell(gold, out, 0)


@pytest.mark.parametrize("gold, out", [("10 ㎡", "10 m²"), ("5 ㎏", "5 kg")])
def test_n2_a_compatibility_unit_symbol_reads_as_unit_plus_exponent(gold, out):
    assert cell(gold, out, 0)


def _present(gold: str, page_text: str, k: int = 0) -> bool:
    page = views.html(f"<p>{html.escape(page_text, quote=False)}</p>")
    return text_claims.found(text_claims.Text(gold, k), page)[0]


# table_cell takes wrap readings only from the chain's wrap law, so it agrees with present
# on the same text
@pytest.mark.parametrize(
    "gold, text",
    [
        ("fooβ", "foo- β"),
        ("FOObar", "FOO- bar"),
        ("shortand", "short- and"),
        ("5kg", "5 k- g"),
        ("foobar", "foo- bar"),
        ("foobar", "foo-bar"),
        ("well-known", "well- known"),
        ("Anglo-Saxon", "Anglo- Saxon"),
        ("data base", "data- base"),
        ("co-op", "co- op"),
        ("5 kg", "5 kg"),
        ("4.8%", "4.8 %"),
        ("$12", "$ 12"),
        ("5 kg", "5 mg"),
        ("x²", "x2"),
        ("①", "1"),
        ("10 ㎡", "10 m²"),
        ("12m²", "12m2"),
        ("−5", "-5"),
        ("1,000", "1 000"),
    ],
)
# k0: the gold covers the whole text, so window and whole agree
def test_n1_table_cell_agrees_with_present_on_the_same_text(gold, text):
    assert cell(gold, text, 0) == _present(gold, text, 0), (gold, text)


@pytest.mark.parametrize(
    "gold, text, want",
    [
        ("fooβ", "foo- β", False),
        ("FOObar", "FOO- bar", False),
        ("shortand", "short- and", True),
        ("5kg", "5 k- g", False),
    ],  # Option A2: no WRAP_CLOSED; wrapped word is no unit join
)
def test_n1_a_line_broken_hyphen_is_not_read_by_a_table_fallback(gold, text, want):
    assert cell(gold, text, 0) is want


# A cell is read with its markup (`<sup>`, `<sub>`), as `present` reads a `<p>`, not as
# flattened text
def _markup(gold: str, inner: str, k: int = 0) -> tuple[bool, bool]:
    cell_ok = table_cells.table_cell(
        table_cells.TableCell(gold, {}, k),
        views.html(f"<table><tr><td>{inner}</td></tr></table>"),
    )[0]
    para_ok = text_claims.found(text_claims.Text(gold, k), views.html(f"<p>{inner}</p>"))[0]
    return cell_ok, para_ok


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize(
    "gold, inner",
    [
        ("10⁵", "10<sup>5</sup>"),
        ("CO₂", "CO<sub>2</sub>"),
        ("x²", "x<sup>2</sup>"),
        ("m²", "m<sup>2</sup>"),
        ("12m²", "12m<sup>2</sup>"),
        ("x⁻¹ m²", "x⁻¹ m<sup>2</sup>"),
        ("H₂O", "H<sub>2</sub>O"),
        ("2⁻³", "2<sup>-3</sup>"),
        ("a₁", "a<sub>1</sub>"),
    ],
)
def test_n1_a_cell_with_sup_or_sub_markup_is_read_as_present_reads_it(gold, inner, k):
    cell_ok, para_ok = _markup(gold, inner, k)
    assert cell_ok == para_ok, (gold, inner)
    assert cell_ok


@pytest.mark.parametrize(
    "gold, inner",
    [
        ("10⁵", "10<sup>6</sup>"),
        ("CO₂", "CO<sub>3</sub>"),
        ("10⁵", "10<sub>5</sub>"),
    ],
)
def test_n1_a_cell_with_markup_is_not_a_cell_that_changes_the_exponent(gold, inner):
    cell_ok, para_ok = _markup(gold, inner, 0)
    assert cell_ok is para_ok is False


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): a cell
# `10⁵` is not the cell `105` (an exponent changed) -> it is (same digit; the
# changed digit `10<sup>6</sup>` above still fails)
def test_n1_a_cell_with_markup_is_not_a_cell_that_changes_the_exponent_superseded():
    cell_ok, para_ok = _markup("10⁵", "105", 0)
    assert cell_ok is para_ok is True


def test_n1_c34i_revised_a_digit_set_apart_from_the_number_is_the_raised_digit():
    """Metamorphic rule (was `10⁵` vs `10 5` False): a raised digit after a number is read set
    apart from it."""
    cell_ok, para_ok = _markup("10⁵", "10 5", 0)
    assert cell_ok is para_ok is True


@pytest.mark.parametrize("gold, inner", [("10⁵", "10<sup>5</sup>"), ("2⁻³", "2<sup>-3</sup>")])
# the same text, with and without markup, gives its own verdicts
def test_n1_a_markup_cell_is_not_cached_as_its_flattened_text(gold, inner):
    flat = inner.replace("<sup>", "").replace("</sup>", "").replace("<sub>", "").replace("</sub>", "")
    # superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the flattened
    # `10<sup>5</sup>` -> `105` was not the cell `10⁵` -> it is; so is the signed `2⁻³` vs `2-3` (the sign is
    # the plain sign, as `x⁻¹` is `x-1`)
    assert _markup(gold, inner)[0] and cell(gold, flat) and _markup(gold, inner)[0]


# table_cell on `<td>inner</td>` is present on `<p>inner</p>`, at
# every k (46 real-markup pairs)
CELL_VS_PRESENT = [
    ("10⁵", "10<sup>5</sup>"),
    ("10⁵", "105"),
    ("105", "10<sup>5</sup>"),
    ("x⁻¹", "x<sup>-1</sup>"),
    ("x⁻¹", "x-1"),
    ("12 m²", "12 m<sup>2</sup>"),
    ("12 m²", "12 m2"),
    ("m²", "m2"),
    ("m²", "m<sup>2</sup>"),
    ("CO₂", "CO<sub>2</sub>"),
    ("CO₂", "CO2"),
    ("CO₂", "CO<sub>3</sub>"),
    ("10₅", "10<sub>5</sub>"),
    ("10₅", "105"),
    ("x²", "x<sub>2</sub>"),
    ("x²", "x2"),
    ("Revenue¹", "Revenue<sup>1</sup>"),
    ("Revenue¹", "Revenue1"),
    ("Revenue", "Revenue<sup>1</sup>"),
    ("kg m⁻²", "kg m<sup>-2</sup>"),
    ("kg m⁻²", "kg m-2"),
    ("5 kg", "5<br>kg"),
    ("5 kg", "5\nkg"),
    ("HARBOR", "HAR-<br>BOR"),
    ("harbor", "har- bor"),
    ("foo-Bar", "foo- Bar"),
    ("1,000", "1,000"),
    ("1,000", "1 000"),
    ("1,000", "1000"),
    ("$12", "$ 12"),
    ("$12", "12 $"),
    ("4.8%", "4.8 %"),
    ("-5", "−5"),
    ("-5", "(5)"),
    ("5 kg", "5kg"),
    ("5 kg", "5 mg"),
    ("½", "1/2"),
    ("1½", "1 1/2"),
    ("1½", "11/2"),
    ("①", "1"),
    ("2023", "2023<sup>a</sup>"),
    ("10⁵", "10<sup>5</sup> kg"),
    ("Total 40", "Total40"),
    ("40", "Total40"),
    ("[1]", "<sup>1</sup>"),
    ("a [1] b", "a<sup>1</sup> b"),
]


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("gold, inner", CELL_VS_PRESENT)
def test_n1_a_cell_equals_present_on_the_same_markup(gold, inner, k):
    cell_ok, para_ok = _markup(gold, inner, k)
    if (gold, inner) == ("10\u2075", "10<sup>5</sup> kg"):
        # Option A2: `kg` is a separate Word token, so whole-cell `table_cell` fails while `present`
        # finds `10⁵`
        assert (cell_ok, para_ok) == (False, True)
    else:
        assert cell_ok == para_ok, (gold, inner, k)


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("gold, inner", [("5 kg", "5<br>kg"), ("a [1] b", "a<sup>1</sup> b")])
def test_n1_a_line_break_or_a_bracketless_note_does_not_make_the_claim(gold, inner, k):
    assert _markup(gold, inner, k) == (False, False)


@pytest.mark.parametrize("k", [0, 1, 2])
# Option A2 (reader.md:179): 1-3 raised letters glued after a whole number (`2023<sup>a</sup>`) are
# glued letters (`2023a`)
def test_n1_a_footnote_letter_after_a_number_is_not_cell_content(k):
    assert _markup("2023", "2023<sup>a</sup>", k) == (False, False)


# Mutation subset on 5416424 (189 newly wrong rows): a bracketed mark in a table cell, a row group or a cell,
# is compared like present's window compares it. Whole mode lacked the Mark law; these are
# the real rows' shapes.
def _cell_rows(args: dict, page: str, k: int = 0) -> bool:
    return table_cells.table_cell(
        table_cells.TableCell(
            args["cell"],
            args.get("relations", {}),
            k,
            row_groups=tuple(args.get("row_groups", ())),
        ),
        views.html(page),
    )[0]


@pytest.mark.parametrize(
    "gold, got, ok",
    [
        ("92 [41]", "92 [41]", True),
        ("92 [41]", "92 [42]", False),
        ("92 [41]", "92 [4]", False),
        ("92 [41]", "92", False),
        ("RNA hybrid [ 69 ]", "RNA hybrid [ 60 ]", False),
        ("RNA hybrid [ 69 ]", "RNA hybrid [ 69 ]", True),
    ],
)
def test_a_bracketed_mark_in_a_cell_is_compared_as_present_compares_it(gold, got, ok):
    assert cell(gold, got, 0) is ok
    assert _present(gold, got, 0) is ok


@pytest.mark.parametrize(
    "got, ok",
    [
        ("Yerrabothala, 2018 [ 45 ]; Boluda, 2021 [ 46 ]", True),
        ("Yerrabothala, 2018 [ 46 ]; Boluda, 2021 [ 45 ]", False),
        ("Yerrabothala, 2018 [ 45 ]; Boluda, 2021", False),
    ],
)
def test_a_bracketed_mark_in_a_row_group_is_compared(got, ok):
    gold = "Yerrabothala, 2018 [ 45 ]; Boluda, 2021 [ 46 ]"
    page = f'<table><tr><th rowspan="2">{got}</th><td>x</td></tr><tr><td></td></tr></table>'
    assert _cell_rows({"cell": "x", "row_groups": [gold]}, page) is ok
