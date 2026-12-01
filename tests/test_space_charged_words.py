"""Switch `space_charged_words`: the space charge reads only at a seam whose two sides are letters or
digits of any script. A space beside punctuation, a bracket or a symbol is free in both directions at every
point and in every test type. The switch alone turns this narrower law on (with `space_charged` off); with
`space_charged` on it wins (the words-only charge). Part of `all` (ruling SP-W, 1.10.0: it joins `all`; this
file first read it as measurement-only, never in `all`); off, nothing moves."""

from __future__ import annotations

import pytest

from omni_parse_bench import chain, switches
from omni_parse_bench.scorers.unit_tests import tests as gold_tests
from omni_parse_bench.scorers.unit_tests import score

POINTS = ["Text", "Cased", "Words"]
FREE = [("M (SD)", "M(SD)"), ("8.8 ± 9.7", "8.8±9.7"), ("( n = 2878)", "(n=2878)"), ("a / b", "a/b"),
        ("x = 5", "x=5"), ("up - down", "up-down"), ("see: this", "see:this")]
CHARGED = [("Total Due", "TotalDue"), ("therapist", "the rapist"), ("مرحبا بك", "مرحبابك"),
           ("Дом мир", "Доммир"), ("á b", "áb")]
BOTH = [True, False]  # `space_charged` on / off beside the switch


def both_ways(pairs):
    for g, p in pairs:
        yield g, p
        yield p, g


def ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def words(sc: bool = True):
    return switches.using(space_charged_words=True, space_charged=sc)


@pytest.fixture(autouse=True)
def rules_on(request):
    if "environment" in request.node.name:  # these read OPB_SWITCHES itself: no block-local override over it
        yield
        return
    with switches.set_all(True):  # `all` turns it on (SP-W)
        yield


# ------------------------------------------------------------------------------------------------- the switch


def test_all_includes_it_and_it_can_be_left_out_or_asked_for_by_name_environment(monkeypatch):
    assert "space_charged_words" not in switches.MEASUREMENT
    for spec, expect in (
        ("all", True),
        ("all,-space_charged_words", False),
        ("space_charged_words", True),
        ("none,space_charged_words", True),
        ("all,-space_charged_words,space_charged_words", True),
        ("none", False),
    ):
        monkeypatch.setenv("OPB_SWITCHES", spec)
        assert switches.on("space_charged_words") is expect, spec
        assert ("space_charged_words" in chain.rules_now()) is expect, spec
    monkeypatch.delenv("OPB_SWITCHES")
    assert not switches.on("space_charged_words")


def test_set_all_turns_it_on_and_off():
    with switches.set_all(True):
        assert switches.on("space_charged_words")
    with switches.set_all(False):
        assert not switches.on("space_charged_words")


def test_off_the_default_reading_is_unchanged():
    with switches.set_all(False):
        for g, p in both_ways([("M (SD)", "M(SD)"), ("x = 5", "x=5")]):
            assert ok(g, f"<p>{p}</p>", "Words"), (g, p)  # the 1.9.0 reading: the one-sided law
    with switches.using(space_charged=True, space_charged_words=False):
        for g, p in both_ways([("M (SD)", "M(SD)"), ("x = 5", "x=5")]):
            assert not ok(g, f"<p>{p}</p>", "Words"), (g, p)  # `space_charged` charges them


# ------------------------------------------------------------------------------------------------- the law


@pytest.mark.parametrize("sc", BOTH)
@pytest.mark.parametrize("point", POINTS)
def test_a_space_beside_punctuation_or_a_symbol_is_free_both_ways(point, sc):
    with words(sc):
        for g, p in both_ways(FREE):
            assert ok(g, f"<p>{p}</p>", point), (g, p, point)


@pytest.mark.parametrize("sc", BOTH)
@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_space_between_letters_or_digits_of_any_script_costs_one_both_ways(point, sc):
    with words(sc):
        for g, p in both_ways(CHARGED):
            assert not ok(g, f"<p>{p}</p>", point), (g, p, point)
            assert ok(g, f"<p>{p}</p>", point, k=1), (g, p, point)


@pytest.mark.parametrize("sc", BOTH)
def test_cased_charges_the_letter_seam_too(sc):
    with words(sc):
        for g, p in both_ways(CHARGED):
            assert not ok(g, f"<p>{p}</p>", "Cased"), (g, p)


@pytest.mark.parametrize("sc", BOTH)
def test_a_digit_and_a_letter_stay_charged_and_nothing_is_cheaper_than_the_default(sc):
    with words(sc):
        for point in POINTS:
            assert not ok("30 price", "<p>30price</p>", point) and not ok("30price", "<p>30 price</p>", point)
        assert not ok("a 1", "<p>a1</p>", "Words") and ok("a 1", "<p>a1</p>", "Words", k=1)


@pytest.mark.parametrize("sc", BOTH)
def test_a_combining_mark_counts_as_its_base_letter(sc):
    with words(sc):
        assert not ok("é x", "<p>éx</p>", "Text") and not ok("x é", "<p>xé</p>", "Text")
        assert ok("é (x)", "<p>é(x)</p>", "Text")  # base letter then a bracket: free
        assert ok("(é) x", "<p>(é)x</p>", "Text")  # a mark behind a closing bracket is not the seam's letter


def test_the_switch_alone_charges_the_letter_seam_where_space_charged_is_off():
    with words(sc=False):
        assert not ok("Total Due", "<p>TotalDue</p>", "Words")
        assert not ok("TotalDue", "<p>Total Due</p>", "Words")
    with switches.using(space_charged=False, space_charged_words=False):
        # without it the one-sided law of `space_charged` off
        assert ok("Total Due", "<p>TotalDue</p>", "Words")


def test_with_both_on_the_narrower_rule_wins():
    with switches.using(space_charged=True, space_charged_words=False):
        assert not ok("M (SD)", "<p>M(SD)</p>", "Words")
    with words(True):
        assert ok("M (SD)", "<p>M(SD)</p>", "Words") and not ok("Total Due", "<p>TotalDue</p>", "Words")


@pytest.mark.parametrize("sc", BOTH)
def test_a_space_the_other_side_lacks_is_free_in_a_table_cell(sc):
    with words(sc):
        for g, p in both_ways([("M (SD)", "M(SD)"), ("8.8 ± 9.7", "8.8±9.7")]):
            assert ok(g, f"<table><tr><td>{p}</td></tr></table>", "Words"), (g, p)
        assert not ok("Total Due", "<table><tr><td>TotalDue</td></tr></table>", "Words")


# ------------------------------------------------------------------------ every test type (scorer)


def run(test_type: str, args: dict, html: str, settings: dict | None = None) -> str:
    t = {
        "id": "a",
        "derivation": "authored",
        "tags": [],
        "output_type": "html",
        "test_type": test_type,
        "args": args,
        "settings": settings or {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0].result


def text(s: str, k: int = 0) -> dict:
    return {"text": s, "max_diffs": k}


@pytest.mark.parametrize("sc", BOTH)
def test_present_and_absent_read_the_law(sc):
    with words(sc):
        for g, p in both_ways([("M (SD)", "M(SD)"), ("( n = 2878)", "(n=2878)")]):
            assert run("present", {"content": text(g)}, f"<p>{p}</p>") == "pass", (g, p)
        long_gold = "Mean age in years M (SD) of the sample"
        long_page = "Mean age in years M(SD) of the sample"
        # the page has it: free space
        got = run("present", {"content": text(long_gold)}, f"<p>{long_page}</p>", {"absent": True})
        assert got == "fail"
        assert run("present", {"content": text(long_page)}, f"<p>{long_gold}</p>", {"absent": True}) == "fail"
        assert run("present", {"content": text("Total Due")}, "<p>TotalDue</p>") == "fail"
        assert run("present", {"content": text("Total Due", 1)}, "<p>TotalDue</p>") == "pass"
        # four seams: not there
        got = run(
            "present",
            {"content": text("Total Due Amount Payable Now")},
            "<p>TotalDueAmountPayableNow</p>",
            {"absent": True},
        )
        assert got == "pass"


@pytest.mark.parametrize("sc", BOTH)
def test_order_reads_the_law(sc):
    with words(sc):
        got = run(
            "order", {"before": text("M (SD)"), "after": text("8.8 ± 9.7")}, "<p>M(SD)</p><p>8.8±9.7</p>"
        )
        assert got == "pass"
        got = run(
            "order", {"before": text("M(SD)"), "after": text("8.8±9.7")}, "<p>M (SD)</p><p>8.8 ± 9.7</p>"
        )
        assert got == "pass"
        got = run("order", {"before": text("Total Due"), "after": text("x")}, "<p>TotalDue</p><p>x</p>")
        assert got == "fail"


@pytest.mark.parametrize("sc", BOTH)
def test_verbatim_reads_the_law(sc):
    page = "<p>Name: Ann</p><p>Dose: {v}</p><p>Site: Paris</p>"
    args = {"start": text("Dose:"), "end": text("Site:"), "content": text("8.8 ± 9.7")}
    with words(sc):
        assert run("verbatim", args, page.format(v="8.8±9.7")) == "pass"
        assert run("verbatim", {**args, "content": text("8.8±9.7")}, page.format(v="8.8 ± 9.7")) == "pass"
        assert run("verbatim", {**args, "content": text("Total Due")}, page.format(v="TotalDue")) == "fail"


@pytest.mark.parametrize("sc", BOTH)
def test_table_cell_reads_the_law(sc):
    page = "<table><tr><th>Group</th><th>Score</th></tr><tr><td>A</td><td>{v}</td></tr></table>"
    with words(sc):
        for g, p in both_ways([("8.8 ± 9.7", "8.8±9.7")]):
            got = run("table_cell", {"cell": text(g), "up": text("Score")}, page.format(v=p))
            assert got == "pass", (g, p)
        page_v = page.format(v="TotalDue")
        assert run("table_cell", {"cell": text("Total Due"), "up": text("Score")}, page_v) == "fail"
