"""Footnote marks, inline footnote symbols, superscript/subscript roles, and raised ordinals/exponents
(A2, A6, D11; chain.md `marks_free`, `sup_digits`; reader.md `marks_compared`)."""

import json

import mark_law_model as model
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.matching import collect_windows_reference
from support.matching import found as match_found
from support.paths import TESTS_DIR

from omni_parse_bench import chain, score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims
from omni_parse_bench.scorers.unit_tests import table_cells as TCELL
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def _ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def _present(gold: str, page: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


def _cell(gold: str, page: str) -> bool:
    html = views.html(f"<table><tr><td>{page}</td></tr></table>")
    return TCELL.table_cell(TCELL.TableCell(gold, {}, 0), html)[0]


# --- Footnote mark law: property vs brute-force model, reference cases, rework rows, pairing, OSA


def _mark_scorer(gold: str, out: str, k: int) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k)


@st.composite
def _mark_law_case(draw):
    letters = "abcd"
    g = [draw(st.sampled_from(letters)) for _ in range(draw(st.integers(2, 5)))]
    for lab in draw(st.lists(st.sampled_from(["[1]", "[2]"]), min_size=1, max_size=2, unique=True)):
        g.insert(draw(st.integers(0, len(g))), lab)
    o = list(g)
    for _ in range(draw(st.integers(1, 3))):
        op = draw(st.sampled_from(["move", "move", "ins", "del", "sub", "extra", "dupword"]))
        ms = [i for i, t in enumerate(o) if t.startswith("[")]
        ws = [i for i, t in enumerate(o) if not t.startswith("[")]
        if op == "move" and ms:
            t = o.pop(draw(st.sampled_from(ms)))
            o.insert(draw(st.integers(0, len(o))), t)
        elif op == "ins":
            o.insert(draw(st.integers(0, len(o))), draw(st.sampled_from(letters)))
        elif op == "del" and len(ws) > 1:
            o.pop(draw(st.sampled_from(ws)))
        elif op == "sub" and ws:
            o[draw(st.sampled_from(ws))] = draw(st.sampled_from(letters))
        elif op == "extra":
            o.insert(draw(st.integers(0, len(o))), draw(st.sampled_from(["[1]", "[2]", "[3]"])))
        elif op == "dupword" and ws:
            i = draw(st.sampled_from(ws))
            o.insert(i, o[i])
    return " ".join(g), " ".join(o)


@settings(deadline=None, max_examples=900, derandomize=True)
@given(_mark_law_case())
@example(("d d [2] [1] [2] d", "d [2] [1] [2] b d"))
@example(("d b b a [3] b [3] [1]", "d b a [3] [3] b a [3] [1]"))
@example(("b d [3] d [1] d b [3] a", "a [3] d [1] d b [3] b"))
@example(("d d [2] d", "d [2] b d"))
@example(("d d [2] [1] d", "d [2] [1] b d"))
def test_the_scorer_agrees_with_the_model_of_the_mark_law(case):
    """`chain.match(g, o, 'Words', k)` holds iff `mark_law_model.law_cost(g, o) <= k` (D3, D11)."""
    gold, out = case
    model.GOLD_SPACE_DEL_FREE[0] = False
    try:
        cost = model.law_cost(gold, out)
    finally:
        model.GOLD_SPACE_DEL_FREE[0] = True
    if cost is None:
        assert not _mark_scorer(gold, out, 4), (gold, out, cost)
    else:
        assert _mark_scorer(gold, out, cost), (gold, out, cost)
        if cost > 0:
            assert not _mark_scorer(gold, out, cost - 1), (gold, out, cost)


def _mark_cost(g: str, o: str, top: int = 10):
    return next((k for k in range(top) if _mark_scorer(g, o, k)), None)


_MOVES = [
    ("alpha [1] beta", "[1] beta"),
    ("b a [1] b [2]", "b a ab [2] [1]"),
    ("ab [1] d [2]", "ab [2] [1] d"),
    ("c ab [2] d cd [1] ab", "c ab [1] [2] cd ab"),
    ("xy [1] ab [2]", "xyba [2] [1]"),
    ("x [1] ab [2]", "xba [2] [1]"),
    ("ab [1] cd [2]", "ba [2] [1]"),
]

_MOVED = [
    ("a b [1] c d", "a b c [1] d", 4),
    ("x a [1] a y", "x a a [1] y", 3),
    ("a [1] a", "a a [1]", 2),
    ("the cat [1] sat on", "the cat sat [1] on", 4),
    ("alpha [1] beta gamma", "alpha beta [1] gamma", 4),
    ("a b [1]", "a [1] b", 3),
    ("d [1] e d [2]", "dd [1] [2]", 2),
    ("d [1] e cd [2]", "cd [1] [2]", 4),
    ("xy [1] ab [2]", "xyba [1] [2]", 1),
    ("ab [1] cd [2]", "ba [1] [2]", 3),
    ("c c [3] b [3]", "c [3] c b [3]", 3),
    ("a a [2] c a a [2] d", "a [2] c a [2] a d", 5),
]


@pytest.mark.parametrize(("g", "o"), _MOVES)
def test_a_mark_whose_base_is_gone_fails_at_every_budget(g, o):
    assert _mark_cost(g, o, 13) is None


@pytest.mark.parametrize(("g", "o", "want"), _MOVED)
def test_a_moved_mark_costs_what_the_alignment_costs(g, o, want):
    assert _mark_cost(g, o, 13) == want


@pytest.mark.parametrize(
    ("g", "o", "want"),
    [
        ("[2] c b [3] c", "[2] c b b b [3] c", 4),
        ("b a d [2] [3] a a a d", "b a d b [2] [3] d a a a d", 4),
        ("a [1] b", "a x [1] y b", 2),
        ("d c c b [2] [2] [2] b", "d c c b b b [2] [2] [2] b", 3),
        ("a b [1] c d", "b [1] c d", 2),
        ("alpha [1] beta", "alpha gamma [1] beta", 4),
        ("alpha [1] beta", "alpha [1] gamma beta", 4),
        ("cat [1] dog", "dog [1] cat", 4),
    ],
)
def test_paid_claims_pass_at_their_cost(g, o, want):
    assert _mark_cost(g, o) == want


_REWORK_ROWS = [
    json.loads(line)
    for line in (TESTS_DIR / "data" / "mark_rework_rows.jsonl").read_text().splitlines()
]
_REWORK_BASE = {"output_type": "html", "derivation": "authored", "settings": {}, "tags": ["eng"]}


@pytest.mark.parametrize("row", _REWORK_ROWS, ids=[r["id"] for r in _REWORK_ROWS])
def test_a_free_edit_beside_a_mark_keeps_the_verdict(row):
    tests = gold_tests.parse("p", {"tests": [_REWORK_BASE | row["test"]]})
    verdict = score({"html": row["html"]}, tests)[0]
    assert str(verdict.result).lower() == row["expect"]


@pytest.mark.parametrize("count", [199, 200, 201, 400])
def test_a_gold_mark_pairs_with_the_right_output_mark_however_many_marks_precede_it(count):
    assert match_found("a[1] b", "[1]" * count + "a[1] b", "Words")


@pytest.mark.parametrize("count", [199, 200, 201, 400])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_text_with_many_marks_is_found_in_itself(count, point):
    text = "a" + "[1]" * count + " b"
    assert match_found(text, text, point)


def _osa_found(gold, page, k, point="Words"):
    out = chain.tokens_of_output(f"<p>{page}</p>")
    return bool(chain.windows(chain.tokens_of_gold(gold), out, point, k))


@pytest.mark.parametrize("point", ["Words"])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("ab [1]", "ba [1]"),
        ("Greater x [1]", "Gerater x [1]"),
        ("[1] ab", "[1] ba"),
        ("ab x", "ba x"),
        ("a ab [1] c", "a ba [1] c"),
    ],
)
def test_an_adjacent_swap_costs_one_edit_beside_a_mark(gold, page, point):
    assert not _osa_found(gold, page, 0, point)
    assert _osa_found(gold, page, 1, point)


@pytest.mark.parametrize("point", ["Words"])
@pytest.mark.parametrize(
    "gold, page, k",
    [
        ("a [1] b", "b [1] a", 1),
        ("ab [1] cd", "ab cd [1]", 1),
        ("ab [1]", "ba [2]", 1),
    ],
)
def test_a_swap_across_or_a_changed_mark_is_not_free(gold, page, k, point):
    assert not _osa_found(gold, page, k, point)


# --- Gold-side marks & bracketed raised runs


def test_a_quantity_matches_only_a_quantity_and_a_mark_never_stands_for_one():
    sup = chain.tokens_of_output("<sup>1</sup>")
    assert chain.equal(chain.tokens_of_gold("1"), sup, "Cased")
    assert chain.equal(chain.tokens_of_gold("1"), sup, "Words")
    page = "<p>Smith<sup>1</sup></p>"
    assert not _ok("Smith 1", page) and not _ok("Smith 1", page, "Cased")
    assert _ok("Smith1", page)
    assert _ok("Smith", page, "Cased") and _ok("Smith", page, "Words")


@pytest.mark.parametrize("point", ["Words"])
@pytest.mark.parametrize("gold", ["a frustration(10) and a", "a x(10) b"])
def test_a_bracketed_raised_run_after_a_word_is_read_as_the_text_it_is(gold, point):
    run = gold[gold.index("(") : gold.index(")") + 1]
    out = gold.replace(run, f"<sup>{run}</sup>")
    assert _ok(gold, f"<p>{out}</p>", point)
    assert _ok(gold.replace(run, ""), f"<p>{out}</p>", point)
    assert not _ok(gold.replace(run, "(11)"), f"<p>{out}</p>", point)


def test_gold_inline_mark_is_compared_at_every_level():
    for mark in ("*", "†", "‡", "§", "¶"):
        claim = f"word{mark}"
        for pt in ("Id", "Cased", "Words"):
            assert _ok(claim, f"<p>{claim}</p>", pt, 0)
            assert not _ok(claim, "<p>word</p>", pt, 0)


@pytest.mark.parametrize("gold, out", [("105 [42]", "105"), ("Smith [12] J.", "Smith J.")])
def test_a_bracket_mark_the_claim_writes_is_compared(gold, out):
    assert not chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", 0)


# --- Inline footnote symbols (`† ‡ * § ¶`)


@pytest.mark.parametrize("mark", ["†", "‡", "*", "§", "¶", "††", "†‡*", "***"])
def test_a_glued_symbol_is_free(mark):
    assert _present("Total revenue", f"Total{mark} revenue")


@pytest.mark.parametrize("mark", ["†", "*", "‡"])
def test_after_a_number_and_at_the_end(mark):
    assert _present("Rev 5 now", f"Rev 5{mark} now")
    assert _present("Total", f"Total{mark}")


def test_four_symbols_are_text():
    assert not _present("Total revenue", "Total**** revenue")


def test_a_footnote_symbol_is_an_optional_site_only_glued_after_a_word():
    assert not _present("5 3", "5*3")
    assert _present("5*3", "5*3")
    assert _present("Total revenue", "Total* revenue")
    assert not _present("Total revenue", "Total * revenue")
    assert not _present("Total revenue", "Total †revenue")
    assert not _present("a b", "a * b")
    assert _present("one two", "<ul><li>* one</li><li>* two</li></ul>")
    assert not _present("one two", "<ul><li>*one</li><li>*two</li></ul>")


def test_the_page_symbol_is_free_not_the_gold_one_kept_missing():
    assert _present("Total† revenue", "Total† revenue")
    assert not _present("Total† revenue", "Totalx revenue")


def test_other_text_after_the_symbol_still_counts():
    assert not _present("Total revenue", "Total† income")


@pytest.mark.parametrize("text", ["248.0*", "x*", "Total†", "Total†††", "Rev 5§ now"])
def test_a_region_holding_a_glued_symbol_equals_itself(text):
    assert _present(text, f"Zqstart:</p><p>{text}</p><p>Zqend:")
    changed = text.replace("x", "y").replace("2", "3").replace("T", "S").replace("R", "S")
    assert changed != text
    assert not _present(text, f"Zqstart:</p><p>{changed}</p><p>Zqend:")


def test_a_raised_symbol_in_a_region_keeps_its_blank():
    page = "Zqstart:</p><p>x<sup>*</sup></p><p>Zqend:"
    assert _present("x *", page)
    assert _present("x*", page)


# --- Raised/lowered digits after separators, ordinals, formulas, and superscript tag invariance


_SUB_TR = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SUP_TR = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


@settings(deadline=None)
@given(
    w=st.sampled_from(["iMyc", "x", "a", "col"]),
    sep=st.sampled_from(["-", "/", ".", "_"]),
    d=st.sampled_from(["2", "5", "12", "34"]),
    form=st.sampled_from(["sub_glyph", "sup_glyph", "sub_tag", "tex_sub"]),
)
@example(w="iMyc", sep="-", d="2", form="sub_glyph")
@example(w="iMyc", sep="-", d="2", form="sup_glyph")
@example(w="x", sep="-", d="12", form="sub_tag")
def test_script_digit_after_separator_is_the_plain_digit(w, sep, d, form):
    """A raised or lowered digit run after a separator equals the plain digit in `present` and
    `table_cell`, and fails if any digit changes (A2, A6, D11)."""
    if form == "sub_glyph":
        rendered = d.translate(_SUB_TR)
    elif form == "sup_glyph":
        rendered = d.translate(_SUP_TR)
    elif form == "sub_tag":
        rendered = f"<sub>{d}</sub>"
    else:
        rendered = f"$_{{{d}}}$"
    gold = f"{w}{sep}{d}"
    page = f"{w}{sep}{rendered}"
    assert _present(gold, page) and _cell(gold, page)
    other_d = str(int(d) + 1)
    bad_gold = f"{w}{sep}{other_d}"
    assert not _present(bad_gold, page) and not _cell(bad_gold, page)


@pytest.mark.parametrize(
    "gold,page",
    [
        ("iMyc-2", "iMyc-₂"),
        ("iMyc-2", "iMyc-<sub>2</sub>"),
        ("iMyc-2", "iMyc-$_2$"),
        ("iMyc-2", "iMyc-$_{2}$"),
        ("x/2", "x/₂"),
        ("x.2", "x.₂"),
        ("x_2", "x_₂"),
        ("a-5", "a-₅"),
        ("x-12", "x-₁₂"),
        ("x-12", "x-<sub>12</sub>"),
        ("x-1-2", "x-₁-₂"),
        ("iMyc-2", "iMyc-²"),
        ("x/2", "x/²"),
        ("x.2", "x.²"),
        ("x-12", "x-¹²"),
    ],
)
def test_script_digit_after_separator_examples(gold, page):
    assert _present(gold, page) and _cell(gold, page)


@pytest.mark.parametrize(
    "gold,page", [("iMyc-2", "iMyc-₃"), ("iMyc-2", "iMyc-<sub>3</sub>"), ("x-12", "x-₁₃")]
)
def test_a_changed_lowered_digit_still_fails(gold, page):
    assert not _present(gold, page)
    assert not _cell(gold, page)


@pytest.mark.parametrize("gold,page", [("H2O", "H₂O"), ("CO2", "CO<sub>2</sub>")])
def test_after_a_letter_it_still_holds(gold, page):
    assert _present(gold, page)
    assert _cell(gold, page)


def test_a_raised_minus_is_a_sign_not_a_separator_before_a_subscript():
    assert _present("x-2", "x⁻²") and _cell("x-2", "x⁻²")
    assert _present("x-2", "x<sup>-2</sup>")
    assert not _present("x-2", "x⁻³")
    assert not _present("x-2", "x-⁻²") and not _cell("x-2", "x-⁻²")
    assert _present("x-2", "x−₂") and _cell("x-2", "x−₂")


def test_a_gold_with_its_own_lowered_digit_reads_as_plain_too():
    assert _present("x-₂", "x-₂") and _present("x-₂", "x-2") and _present("x-₂", "x-²")


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "digits, suffix",
    [("12", "th"), ("1", "st"), ("2", "nd"), ("3", "rd"), ("1", "er"), ("2", "ème"), ("1", "º"), ("1", "ª")],
)
def test_a_raised_ordinal_suffix_reads_as_the_plain_ordinal(digits, suffix, point):
    plain = digits + suffix
    found = point == "Words" or suffix in "\u00ba\u00aa"
    assert _ok(plain, f"<p>{digits}<sup>{suffix}</sup></p>", point) is found
    assert _ok(f"{plain} national", f"<p>{digits}<sup>{suffix}</sup> national</p>", point) is found
    assert not _ok(digits, f"<p>{digits}<sup>{suffix}</sup></p>", point)
    assert not _ok(plain, f"<p>{digits}<sup>x{suffix}</sup></p>", point)
    assert not _ok("the place", f"<p>the {digits}<sup>{suffix}</sup> place</p>", point)


def test_a_raised_ordinal_suffix_is_the_glyph_ordinal():
    assert _ok("12ᵗʰ", "<p>12<sup>th</sup></p>") and _ok("12th", "<p>12ᵗʰ</p>")
    assert not _ok("12th", "<p>12<sup>st</sup></p>")


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("2SO₂(g)", "2SO<sub>2</sub>(g)"),
        ("=2SO₃(g)", "=2SO<sub>3</sub>(g)"),
        ("2SO₃(g)在", "2SO<sub>3</sub>(g)在"),
        ("2SO₂(g)+O₂(g)=2SO₃(g)", "2SO<sub>2</sub>(g)+O<sub>2</sub>(g)=2SO<sub>3</sub>(g)"),
        ("SO₂", "SO<sub>2</sub>"),
        ("H₂O", "H<sub>2</sub>O"),
    ],
)
def test_a_lowered_digit_is_one_form_in_a_digit_led_formula(gold, out, point):
    assert _ok(gold, f"<p>{out}</p>", point), (gold, out, point)
    wrong = (
        out.replace("<sub>2</sub>", "<sub>3</sub>", 1)
        if "<sub>2" in out
        else out.replace("<sub>3</sub>", "<sub>2</sub>", 1)
    )
    assert not _ok(gold, f"<p>{wrong}</p>", point), (gold, wrong, point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_raised_digit_is_one_form_in_a_digit_led_word(point):
    assert _ok("2SO²(g)", "<p>2SO<sup>2</sup>(g)</p>", point)
    assert not _ok("2SO²(g)", "<p>2SO<sup>3</sup>(g)</p>", point)


@pytest.mark.parametrize(
    "gold, digits",
    [
        ("s⁻¹", "1"),
        ("m⁻³", "3"),
        ("K⁻¹", "1"),
        ("kg⁻¹", "1"),
        ("kg·m⁻³", "3"),
        ("W·K⁻¹", "1"),
        ("koff (s⁻¹)", "1"),
    ],
)
@pytest.mark.parametrize("sign", ["−", "-"])
def test_a_raised_minus_glyph_after_a_unit_is_the_sign_of_a_raised_exponent(gold, digits, sign):
    glyph = "⁻" + "¹²³"[int(digits) - 1]
    page = "<p>" + gold.replace(glyph, f"<sup>{sign}{digits}</sup>") + "</p>"
    assert _ok(gold, page, "Words") and _ok(gold, page, "Words", 1)
    other = str(int(digits) + 1)
    assert not _ok(gold, page.replace(f"{sign}{digits}", f"{sign}{other}"), "Words", 1)
    assert not _ok(gold, page.replace(f"{sign}{digits}", digits), "Words", 1)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_the_dash_form_of_a_unit_chain_is_the_raised_form_at_words_superseded(k):
    assert _ok("M-1s", "<p>M<sup>-1</sup>s</p>", "Words", k)
    if k == 0:
        assert not _ok("M-1s", "<p>M<sup>-1</sup>s</p>", "Cased")
    assert not _ok("M-1s", "<p>M<sup>-2</sup>s</p>", "Words", 0)
    assert not _ok("M-1s", "<p>M<sup>1</sup>s</p>", "Words", 0)
    assert not _ok("M1s", "<p>M<sup>-1</sup>s</p>", "Words", 0)
    assert not _ok("M-1s", "<p>m<sup>-1</sup>s</p>", "Cased")


@pytest.mark.parametrize("gold", ["R1", "R¹"])
def test_attributed_sup_in_a_present_claim(gold):
    page = '<p>R<sup class="x">1</sup></p>'
    assert _present(gold, page[3:-4])


@pytest.mark.parametrize("tag", ["<SUP>1</SUP>", '<sup class="x">1</sup>'])
@pytest.mark.parametrize("gold", ["5¹ mg", "51 mg", "5 mg"])
def test_sup_before_a_unit_with_tag_spelling(tag, gold):
    assert _ok(gold, f"<p>5{tag} mg</p>") == _ok(gold, "<p>5<sup>1</sup> mg</p>") == (gold != "5 mg")


def _present_test(text: str, max_diffs: int = 0) -> gold_tests.Test:
    spec = {
        "id": "t1",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": max_diffs}},
        "settings": {},
    }
    [t] = gold_tests.parse("p", {"tests": [spec]})
    return t


@pytest.mark.parametrize(
    "claim,html,k",
    [
        ("Total*", "<p>Total filler*</p>", 0),
        ("Total†", "<p>Total filler†</p>", 0),
        ("1. Total*", "<p>1. Total</p>", 0),
        ("1. Total*", "<p>1. Total</p>", 1),
        # marker + [bracket] Mark + missing non-bracket '*'
        ("1. Alpha [1] Total*", "<p>1. Alpha [1] Total</p>", 0),
        ("1. Alpha [1] Total*", "<p>1. Alpha [1] Total</p>", 1),
    ],
)
def test_non_bracket_footnote_marks_are_not_deleted_for_free(claim: str, html: str, k: int):
    """Non-bracket footnote marks are never deleted free and agree with `collect_windows` (D11; chain.md)."""
    t = _present_test(claim, max_diffs=k)
    [v] = score({"html": html}, [t])
    gold_toks = chain.tokens_of_gold(claim)
    out_toks = chain.tokens_of_output(html)
    fast_hit = bool(chain.windows(gold_toks, out_toks, chain.WORDS, k, first=True))
    ref_hit = bool(collect_windows_reference(gold_toks, out_toks, chain.WORDS, k, first=True))
    assert fast_hit is ref_hit is False
    assert v.result == "fail"


@pytest.mark.parametrize(
    "claim,html,k",
    [
        # Non-bracket footnote marks (*, †, ‡, §, ¶) stay protected on short claims when k > 0.
        ("Total*", "<p>Total</p>", 1),
        ("Total*", "<p>Total</p>", 2),
        ("Total†", "<p>Total</p>", 1),
        ("Total‡", "<p>Total</p>", 1),
        ("Section§", "<p>Section</p>", 1),
        ("Note¶", "<p>Note</p>", 1),
        ("Value*", "<p>Value amount</p>", 1),
        ("Alpha† beta", "<p>Alpha beta</p>", 1),
        ("Alpha‡ beta", "<p>Alpha beta</p>", 2),
    ],
)
def test_non_bracket_footnote_marks_stay_protected_on_short_claims_with_positive_budget(
    claim: str, html: str, k: int
):
    """Short claims with a non-bracket footnote mark fail when the mark is missing, even for `k > 0` (D11)."""
    t = _present_test(claim, max_diffs=k)
    [v] = score({"html": html}, [t])
    assert v.result == "fail"
