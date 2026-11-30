"""N1-N3 (1117, spec §9.3): `table_cell` reads a cell through the chain and the shared laws when `quantity_spec` is on (k = max_diffs,
point Words, Cased with exact_case), not through the legacy fuzzy ratio on `normalize.fold`; and the enclosed alphanumerics U+2460-24FF stay out
of NFKC, one reading everywhere."""

import html

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


def cell(gold: str, page_text: str, k: int = 0) -> bool:
    page = f"<table><tr><td>{html.escape(page_text, quote=False)}</td></tr></table>"
    with switches.set_all(True):
        return R.table_cell(R.TableCell(gold, {}, k), views.html(page))[0]


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize(
    "gold, out",
    [("①", "1"), ("x²", "x2"), ("4.8%", "4.8"), ("$12", "12"), ("5 kg", "5 mg"), ("①②", "12"), ("A1", "A①"), ("⑴", "(1)"), ("⒈", "1."), ("1", "①"), ("(1)", "⑴")],
)
def test_n1_a_table_cell_is_not_the_cell_the_fuzzy_ratio_would_accept(gold, out, k):
    assert not cell(gold, out, k)


@pytest.mark.parametrize("gold, out", [("5 kg", "5 kg"), ("4.8%", "4.8 %"), ("x²", "x²"), ("①", "①"), ("$12", "$ 12"), ("Revenue", "revenue")])
def test_n1_a_table_cell_still_equals_its_own_reading(gold, out):
    assert cell(gold, out, 0)


@pytest.mark.parametrize("gold, out", [("10 ㎡", "10 m²"), ("5 ㎏", "5 kg")])
def test_n2_a_compatibility_unit_symbol_reads_as_unit_plus_exponent(gold, out):
    assert cell(gold, out, 0)


def _present(gold: str, page_text: str, k: int = 0) -> bool:
    with switches.set_all(True):
        return R.found(R.Text(gold, k), views.html(f"<p>{html.escape(page_text, quote=False)}</p>"))[0]


# Terra on a8006ed: table_cell takes wrap readings only from the chain's wrap law, so it agrees with present on the same text
@pytest.mark.parametrize(
    "gold, text",
    [("fooβ", "foo- β"), ("FOObar", "FOO- bar"), ("shortand", "short- and"), ("5kg", "5 k- g"), ("foobar", "foo- bar"), ("foobar", "foo-bar"),
     ("well-known", "well- known"), ("Anglo-Saxon", "Anglo- Saxon"), ("data base", "data- base"), ("co-op", "co- op"), ("5 kg", "5 kg"),
     ("4.8%", "4.8 %"), ("$12", "$ 12"), ("5 kg", "5 mg"), ("x²", "x2"), ("①", "1"), ("10 ㎡", "10 m²"), ("12m²", "12m2"), ("−5", "-5"), ("1,000", "1 000")],
)
def test_n1_table_cell_agrees_with_present_on_the_same_text(gold, text):  # k0: the gold covers the whole text, so window and whole agree
    assert cell(gold, text, 0) == _present(gold, text, 0), (gold, text)


@pytest.mark.parametrize("gold, text", [("fooβ", "foo- β"), ("FOObar", "FOO- bar"), ("shortand", "short- and"), ("5kg", "5 k- g")])
def test_n1_a_line_broken_hyphen_is_not_read_by_a_table_fallback(gold, text):
    assert not cell(gold, text, 0)


def test_n1_the_cell_verdict_cache_is_keyed_on_the_switch_state():  # a stale hit would give the first verdict to every state
    def verdict() -> bool:
        return R.table_cell(R.TableCell("4.8%", {}, 0), views.html("<table><tr><td>4.8 %</td></tr></table>"))[0]

    with switches.set_all(True):
        first = verdict()
        with switches.using(qty_space_free=False):
            other = verdict()
        again = verdict()
    assert (first, other, again) == (True, False, True)
