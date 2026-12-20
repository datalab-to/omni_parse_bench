"""`match` script and mark propositions: superscripts/subscripts, carets, ordinals, footnotes,
leaders, struck text, and brackets (`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import itertools
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    schema,
    text_claims,
)

from .conftest import witness_check, witness_note
from .registry import (
    CountingScorer,
    ans_html,
    check_witness,
    esc,
    load_examples_json,
    mismatch,
    mk_test,
    run_examples,
    run_law,
)

OPTIONAL_SITE_EXAMPLES = load_examples_json("optional_sites.json")

EQUIVALENT_FOLD_EXAMPLES = load_examples_json("equivalent_folds.json")

ATOMIC_QUANTITY_EXAMPLES = load_examples_json("atomic_quantities.json")

STRUCK_MATH_EXAMPLES = {
    "sout_term_inside_math_span": {
        "claim": mk_test("ex_sm_1", "present", {"content": {"latex": "a+c"}}),
        "html": r"<p>$a+\sout{b}+c$</p>",
        "expect": True,
    },
    "del_term_inside_fraction_span": {
        "claim": mk_test("ex_sm_2", "present", {"content": {"latex": r"\frac{a}{c}=1"}}),
        "html": r"<p>$\frac{a}{c}<del>b</del>=1$</p>",
        "expect": True,
    },
    "sout_term_between_two_symbols": {
        "claim": mk_test("ex_sm_3", "present", {"content": {"latex": "ac"}}),
        "html": r"<p>$a\sout{b}c$</p>",
        "expect": True,
    },
    "sout_term_between_two_letters": {
        "claim": mk_test("ex_sm_4", "present", {"content": {"latex": "xy"}}),
        "html": r"<p>$x\sout{z}y$</p>",
        "expect": True,
    },
    "sout_term_after_a_relation": {
        "claim": mk_test("ex_sm_5", "present", {"content": {"latex": "x=1"}}),
        "html": r"<p>$x=\sout{2}1$</p>",
        "expect": True,
    },
    "sout_term_before_a_relation": {
        "claim": mk_test("ex_sm_6", "present", {"content": {"latex": "x=1"}}),
        "html": r"<p>$x\sout{2}=1$</p>",
        "expect": True,
    },
    "sout_term_after_an_operator": {
        "claim": mk_test("ex_sm_8", "present", {"content": {"latex": "a+c"}}),
        "html": r"<p>$a+\sout{b}c$</p>",
        "expect": True,
    },
    "sout_elsewhere_collapses_no_operators": {
        "claim": mk_test("ex_sm_9", "present", {"content": {"latex": "a+b+c"}}),
        "html": r"<p>$a\sout{z}+b++c$</p>",
        "expect": False,
    },
    "sout_elsewhere_leaves_a_doubled_sign": {
        "claim": mk_test("ex_sm_10", "present", {"content": {"latex": "a+c"}}),
        "html": r"<p>$a++c\sout{z}$</p>",
        "expect": False,
    },
    "sout_elsewhere_leaves_a_doubled_sign_in_text": {
        "claim": mk_test("ex_sm_11", "present", {"content": {"latex": "a+c"}}),
        "html": r"<p>$a++c$ <del>z</del></p>",
        "expect": False,
    },
    "bracket_interval_in_a_maths_span": {
        "claim": mk_test("ex_sm_20", "present", {"content": {"latex": r"\varepsilon \in [0, 1]"}}),
        "html": r"<p>$$\varepsilon \in [0, 1]$$</p>",
        "expect": True,
    },
    "bracket_interval_pair_in_a_display": {
        "claim": mk_test("ex_sm_21", "present", {"content": {"latex": r"(x,y) \in [0,1] \times [0,1]"}}),
        "html": r"<p>$$(x,y) \in [0,1] \times [0,1]$$</p>",
        "expect": True,
    },
    "bracket_raised_bracket_before_a_symbol": {
        "claim": mk_test("ex_sm_22", "present", {"content": {"latex": r"^{[8]}\mathrm{Zr}^{4+}"}}),
        "html": r"<p>$$^{[8]}\mathrm{Zr}^{4+}$$</p>",
        "expect": True,
    },
    "sout_term_with_nested_braces": {
        "claim": mk_test("ex_sm_30", "present", {"content": {"latex": "xy"}}),
        "html": r"<p>$x\sout{a{b}c}y$</p>",
        "expect": True,
    },
    "sout_term_before_a_thin_blank": {
        "claim": mk_test("ex_sm_7", "present", {"content": {"latex": "a+c"}}),
        "html": r"<p>$a+\sout{b}\,c$</p>",
        "expect": True,
    },
}

_LI_WORD = st.sampled_from(
    ["Alpha", "Cl", "Section", "Total", "Revenue", "Notes", "Index", "Smith", "12", "2016"]
)

_LI_WORDS = st.lists(_LI_WORD, min_size=1, max_size=4)

_LI_LEADERS = st.sampled_from(
    ["......", "....", ".........", " ... ...", "----", "-----", "====", "\u2026\u2026"]
)

_LI_AFTER = st.sampled_from(["", " 7", " 705/41", " 12"])

_LI_LEAD = st.sampled_from(["", "(52) ", "see "])


@given(_LI_LEAD, _LI_WORDS, _LI_LEADERS, _LI_AFTER, st.integers(0, 2))
def test_a_leader_is_no_full_stop_and_no_other_text(lead, words, leader, after, how):
    """A leader run never stands in for a missing full stop or changed word."""
    gold = f"{lead}{' '.join(words)}."
    head = {0: f"{lead}{' '.join(words)}", 1: f"{lead}{' '.join(words)}x.", 2: f"{lead}{' '.join(words)},"}[
        how
    ]
    assert not text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>{esc(f'{head} {leader}{after}')}</p>")
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>{esc(f'{head}{after}')}</p>")
    )[0]

_UNSPACED_WORDS = st.sampled_from(["ការ", "ទីក្រុង", "ອັງກິດ", "ເປັນ", "ภาษา", "foo", "ဗမာ", "ບໍ່"])

_BRACKET_PAIRS = st.sampled_from([("(", ")"), ("[", "]"), ("{", "}"), ("«", "»"), ("“", "”"), ("„", "“")])

_BRACKET_LEAD = st.sampled_from(["", "x ", "Miss Universe "])

@given(
    _UNSPACED_WORDS,
    _UNSPACED_WORDS,
    _BRACKET_PAIRS,
    _BRACKET_LEAD,
    st.sampled_from(["", " "]),
    st.sampled_from(["", " "]),
)
def test_a_bracket_glued_to_a_word_never_changes_a_verdict(w1, w2, pair, lead, inner, outer):
    """Brackets and quotes bound words in unspaced scripts (Khmer, Lao, Thai, Burmese) just as in Latin."""
    o, c = pair
    gold = f"{w1} {w2}"
    assert text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>{lead}{gold}</p>")
    )[0]
    page = f"<p>{lead}{outer}{o}{inner}{gold}{inner}{c}{outer} x</p>"
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(page))[0], page
    assert text_claims.present(schema.Present(schema.Text(w1, 0)), views.html(page))[0], page
    wrong = f"{w1} {w2[:-1]}" if len(w2) > 1 else f"{w1} z"
    assert not text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>{lead}{o}{wrong}{c}</p>")
    )[0]

_BRACKET_LISTS = st.sampled_from(["7, 8", "1000, 2500", "29.7, 30.2", "1993, 2000", "3, 5, 9"])

_BRACKET_LEAD = st.sampled_from(["", "see ", "(Medina et al., ", "weighing (Mr "])

_BRACKET_TAIL = st.sampled_from(["", " and", " and 5000 cd", "). Consistently,"])

@given(_BRACKET_LISTS, _BRACKET_LEAD, _BRACKET_TAIL)
def test_closing_or_opening_a_bracket_around_a_gold_never_changes_the_verdict(items, lead, tail):
    """Closing or opening an unmatched bracket around a number list never changes the verdict."""
    opened = f"({items}"
    assert text_claims.present(
        schema.Present(schema.Text(opened, 0)), views.html(f"<p>{esc(lead + opened)}</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(opened, 0)),
        views.html(f"<p>{esc(f'{lead}({items}){tail}')}</p>"),
    )[0]
    closed = f"{items}) and"
    assert text_claims.present(
        schema.Present(schema.Text(closed, 0)), views.html(f"<p>{esc(f'{lead}({items}) and')}</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(closed, 0)), views.html(f"<p>{esc(f'{lead}{items}) and')}</p>")
    )[0]

@given(_BRACKET_LISTS, _BRACKET_LEAD, st.integers(0, 1))
def test_a_changed_number_in_the_closed_bracket_still_fails(items, lead, how):
    """Changing a number or inserting a word inside a bracketed list still fails."""
    opened = f"({items}"
    first = items.split(",")[0]
    page_items = {
        0: items.replace(first, str(int(float(first)) + 1), 1)
        if first.replace(".", "").isdigit()
        else items + "1",
        1: items.replace(", ", ", x ", 1),
    }[how]
    assert not text_claims.present(
        schema.Present(schema.Text(opened, 0)), views.html(f"<p>{esc(f'{lead}({page_items})')}</p>")
    )[0]

@given(st.sampled_from(["a", "x", "y", "z"]), st.sampled_from(["1", "2", "3"]))
def test_droppable_mark_keeps_exponent_after_spaced_minus_and_drops_after_unspaced_hyphen(var, exp):
    """A superscript digit after a spaced ASCII minus is kept as an exponent, not dropped as a mark."""
    spaced_html = f"<p>a - {var}<sup>{exp}</sup> end</p>"
    assert not text_claims.present(
        schema.Present(schema.Text(f"a - {var} end", 0)), views.html(spaced_html)
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(f"a - {var}{exp} end", 0)), views.html(spaced_html)
    )[0]
    toks_spaced = list(chain.tokens_of_output(spaced_html))
    mark_spaced = next(i for i, t in enumerate(toks_spaced) if t.cls == chain.MARK)
    assert not chain.readings.droppable_mark(toks_spaced, mark_spaced, frozenset())
    toks_unspaced = list(chain.tokens_of_output(f"<p>1-{var}<sup>{exp}</sup> end</p>"))
    mark_unspaced = next(i for i, t in enumerate(toks_unspaced) if t.cls == chain.MARK)
    assert chain.readings.droppable_mark(toks_unspaced, mark_unspaced, frozenset())

_FILL_PAIRS = [("Code Postal", "Commune :"), ("Nom", "Prenom :"), ("Date", "Lieu :"), ("Rue", "Ville :")]

_FILL_RUNS = st.integers(4, 20).map(lambda n: "_" * n)  # a leader: four or more of one symbol

def _fill_copies(gold: str, page: str) -> int:
    v = views.html(page)
    found = [k for k in range(8) if repeat.repeat(repeat.Repeat(schema.Text(gold, 0), k), v)[0]]
    (k,) = found
    return k

@given(st.sampled_from(_FILL_PAIRS), _FILL_RUNS, _FILL_RUNS, st.booleans(), st.booleans())
def test_a_fill_run_between_words_changes_no_verdict_on_either_side(
    pair, gold_run, page_run, gold_has, page_has
):
    """A free-standing underscore fill run between words is optional on both sides for present and repeat."""
    a, b = pair
    gold = f"{a} {gold_run} {b}" if gold_has else f"{a} {b}"
    plain = f"{a} {b}"
    page = (
        "".join(f"<p>{a} {page_run} {b}</p>" if i == 1 else f"<p>{plain}</p>" for i in range(3))
        if page_has
        else "".join(f"<p>{plain}</p>" for _ in range(3))
    )
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(page))[0]
    assert _fill_copies(gold, f"<p>{a} {page_run} {b}</p><p>{plain}</p><p>{a} {gold_run} {b}</p>") == 3

@given(st.sampled_from(["token", "field", "name", "init"]), _FILL_RUNS)
def test_an_underscore_run_that_touches_a_letter_is_a_leader_like_any_other(word, run):
    """A run of four or more underscores is a leader wherever it stands, glued or not: optional on both
    sides."""
    gold = f"see {word}{run} here"
    assert text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>see {word}{run} here</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>see {word} here</p>")
    )[0]

@given(st.sampled_from(["token", "field", "name", "init"]), st.integers(1, 3).map(lambda n: "_" * n))
def test_fewer_than_four_underscores_are_ordinary_text(word, run):
    gold = f"see {word}{run} here"
    assert not text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>see {word} here</p>")
    )[0]

@pytest.mark.parametrize("length", [1, 63, 64, 65, 500])
@pytest.mark.parametrize("k", [0, 1])
def test_a_claim_matches_across_a_struck_run_of_any_length(length, k):
    """An optional struck run is skipped for free at any length."""
    struck = "x" * length
    page = f"<p>Alpha <s>{struck}</s> Beta</p>"
    assert text_claims.found(schema.Text("Alpha Beta", k), views.html(page))[0]
    assert not text_claims.found(schema.Text("Alpha Gamma", 0), views.html(page))[0]

_LETTER_RUNS = ["K", "Kg", "Kgs"]

_STRUCK_COUNT_ROWS = [
    # page, (repeat[1,1], repeat[0,0], absent) as passes
    ("<p>b <s>b</s></p>", (True, False, False)),
    ("<p><s>b</s></p>", (True, True, False)),
    ("<p>b</p>", (True, False, False)),
    ("<p>a</p>", (False, True, True)),
]

_MANDATORY_ROWS = [
    # claim, page, (repeat[1,1], repeat[0,0], absent): a copy that needs struck text is optional
    ("ab", "<p>a<s>b</s></p>", (True, True, False)),
    ("a b", "<p>a <s>b</s></p>", (True, True, False)),
    # a struck run glued to a word is no word edge (A2): the word is `a` or `ab`, the run skipped whole or
    # read whole, so `a` is a copy only in the reading without the run: optional, not mandatory
    ("a", "<p>a<s>b</s></p>", (True, True, False)),
]


@pytest.mark.parametrize("page,expected", _STRUCK_COUNT_ROWS)
def test_repeat_counts_are_the_interval_of_mandatory_and_total_copies(page, expected):
    """Proposition: Repeat verdict rule agrees with present and absent (repeat counts are the interval of
    mandatory and total copies; absent fails on any copy, struck included)."""
    from omni_parse_bench.scorers.unit_tests import repeat as repeat_runner

    html = views.html(page)
    text = schema.Text("b", 0)
    got = (
        repeat_runner.repeat(repeat_runner.Repeat(text, 1, 1), html)[0],
        repeat_runner.repeat(repeat_runner.Repeat(text, 0, 0), html)[0],
        text_claims.absent(schema.Absent(text), html)[0],
    )
    with witness_check(locals()):
        assert got == expected, (page, got, expected)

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

_BASELINE_ROWS = [
    ("3", "<p><sup>3</sup></p>", "Cased", True),
    ("3", "<p><sup>3</sup></p>", "Words", True),
    ("7", "<p>\u2077</p>", "Cased", True),
    ("7", "<p>$^7$</p>", "Cased", True),
    ("2", "<p><sub>2</sub></p>", "Cased", True),
    ("x3", "<p>x<sup>3</sup></p>", "Cased", False),  # baseline text on the line: the 3 is raised
    ("x3", "<p>x<sup>3</sup></p>", "Words", True),
    ("x3", "<p>x\u00b3</p>", "Cased", False),
]

_BASELINE_IDS = [str(i) for i in range(len(_BASELINE_ROWS))]

@pytest.mark.parametrize("claim,page,point,found", _BASELINE_ROWS, ids=_BASELINE_IDS)
def test_a_superscript_form_is_raised_against_baseline_text_on_its_line(claim, page, point, found):
    """Proposition: The cased level keeps character case and script form; the folded level folds them (a
    superscript or subscript form is raised against baseline text on its line; a line with none reads as
    ordinary text)."""
    text = schema.Text(claim, 0, exact_case=point == "Cased")
    got = text_claims.present(schema.Present(text), views.html(page))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, point, got, found)

_PR_LETTERS = st.sampled_from(["k", "i=n", "j", "1", "2", r"\alpha", "m+1"])

def _stack_forms(a: str, b: str) -> list[str]:
    return [
        f"{{{a} \\atop {b}}}",
        f"\\substack{{{a}\\\\{b}}}",
        f"\\genfrac{{}}{{}}{{0pt}}{{}}{{{a}}}{{{b}}}",
        f"\\underset{{{b}}}{{{a}}}",
    ]

@given(_PR_LETTERS, _PR_LETTERS, st.sampled_from([r"\sum_{%s} x", r"a_{%s\cdot b}", r"\prod^{%s} y"]))
def test_stacked_indices_read_alike_however_written(top, bottom, frame):
    """Proposition: Stacked indices read alike however they are written (every spelling of the stack)."""
    for gold in _stack_forms(top, bottom):
        for out in _stack_forms(top, bottom):
            html = f'<p><math display="block">{frame % out}</math></p>'
            with witness_check(locals()):
                assert text_claims.present(
                    schema.Present(schema.Latex(frame % gold)), views.html(html)
                )[0]

@given(_PR_LETTERS, _PR_LETTERS)
def test_stacked_indices_with_other_content_still_fail(top, bottom):
    """Proposition: Stacked indices read alike however they are written (a swapped or flattened stack
    differs)."""
    if top == bottom:
        return
    test = schema.Present(schema.Latex(r"\sum_{" + _stack_forms(top, bottom)[0] + "} x"))
    others = [r"\sum_{" + s + "} x" for s in _stack_forms(bottom, top) + _stack_forms(top, bottom + "x")]
    others += [rf"\sum_{{{top}_{{{bottom}}}}} x", rf"\sum_{{{top} {bottom}}} x"]
    for out in others:
        with witness_check(locals()):
            assert not text_claims.present(test, views.html(f'<p><math display="block">{out}</math></p>'))[0]

_STACK_SPELLINGS = [
    "x\u00b2\u2083",
    "x\u2083\u00b2",
    "x<sup>2</sup><sub>3</sub>",
    "x<sub>3</sub><sup>2</sup>",
    "x$_3^2$",
    "x$^2_3$",
]

@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("claim", _STACK_SPELLINGS, ids=range(len(_STACK_SPELLINGS)))
@pytest.mark.parametrize("page", _STACK_SPELLINGS, ids=range(len(_STACK_SPELLINGS)))
def test_a_superscript_and_a_subscript_run_on_one_base_form_one_stack(claim, page, point):
    """Proposition: The reader imposes no order the drawing lacks (a superscript run and a subscript run on
    one base form one stack, whatever the spelling, and the reader writes a stack in one order,
    subscript then superscript). RED today: a raised-then-lowered writing is not found in a
    lowered-then-superscript one."""
    got = _found_at(claim, page, 0, point)
    with witness_check(locals()):
        assert got, (claim, page, point)

@pytest.mark.parametrize(
    "claim,page",
    [
        ("x\u00b2 \u2083", "x \u2083\u00b2"),  # runs apart (a blank between) keep their drawn order
        ("x\u00b2\u2083", "x\u00b2 \u2083"),
        ("x\u00b2y\u2083", "x\u2083y\u00b2"),  # a cell between
    ],
)
def test_runs_apart_keep_their_drawn_order(claim, page):
    """Proposition: The reader imposes no order the drawing lacks (runs apart, a blank or a cell between, keep
    their drawn order)."""
    for a, b in ((claim, page), (page, claim)):
        got = _found_at(a, b, 0, "Cased")
        with witness_check(locals()):
            assert not got, (a, b)

@pytest.mark.parametrize(
    "claim,page,found,k",
    [
        ("Smith [12] and Jones", "Smith [12] and Jones", True, 0),
        ("Smith [12] and Jones", "Smith and Jones [12]", False, 0),  # a mark moved to another word
        ("Smith [12] and Jones", "Smith [13] and Jones", False, 0),  # another mark
        ("Smith [12] and Jones", "Smith and [12] Jones", False, 0),
        ("alpha [1] beta", "alpha [1] beta", True, 0),
        ("alpha [1] beta", "[1] beta", False, 0),  # the base of the mark is gone
        ("Hull et al [11]", "Hull et aI [11]", False, 0),  # an edit to the base costs as usual
        ("Hull et al [11]", "Hull et aI [11]", True, 1),
        ("see [11]", "see [12]", False, 0),  # a mark's text never changes under an edit
        ("see [11]", "see [12]", False, 1),
        ("see [11]", "see [12]", False, 5),
        ("the dog [1] sat on", "the dog sat [1] on", False, 0),  # another base: the alignment costs more
        ("the dog [1] sat on", "the dog sat [1] on", False, 1),
        ("the dog [1] sat on", "the dog sat [1] on", False, 3),
        ("the dog [1] sat on", "the dog sat [1] on", True, 4),  # (the model's least cost, mark_law_model)
        ("the dog [1] sat on", "the dog sat [1] on", True, 5),
        ("a [1] a", "a a [1]", False, 1),  # the mark's base moves: insert one `a`, delete one `a`
        ("a [1] a", "a a [1]", True, 2),
    ],
)
def test_a_gold_mark_is_held_only_by_a_mark_of_the_same_text_on_the_same_base(claim, page, found, k):
    """Proposition: A superscript run is an optional mark only when glued to the end of a word (a mark is
    attached to the token immediately before it: a gold mark is held only by an output mark of the same text
    whose base is the token aligned with the gold mark's base). RED today: `a [1] a` is not found in `a a [1]`
    at k=2 (insert one `a`, delete one `a`)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)

def _found_at(claim, page, k, point):
    test = schema.Present(schema.Text(claim, k, exact_case=point == "Cased"))
    return text_claims.present(test, views.html(f"<p>{page}</p>"))[0]

_SITE_NUMBER_ROWS = [
    # (gold, page, found): a number inside a footnote-mark site is left out with the site or read whole
    ("[0036] Der", "[00360] Der", False),
    ("[0036] Der", "[00369] Der", False),
    ("[0036] Der", "[10036] Der", False),
    ("x [0036] y", "x [00360] y", False),
    ("[0036] Der", "[0036] Der", True),
    ("a b", "a [00369] b", True),
    ("a b", "a [12, 13, 14, 15] b", True),
    ("Smith and", "Smith [12345] and", True),
]

@pytest.mark.parametrize(("gold", "page", "found"), _SITE_NUMBER_ROWS)
def test_a_number_in_a_mark_site_is_left_out_with_the_site_or_read_whole(gold, page, found):
    """Proposition: A quantity token is compared whole, with no edit (A4): the claim's `[0036]` is not
    found as the front of the page's `[00360]`, whose digits are one number, while a longer citation is
    a mark the page's reading leaves out whole (`a b` is found in `a [00369] b`)."""
    with witness_check(locals()):
        got = text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]
        assert got is found, (gold, page, got)

_COMB_MARK_ROWS = [
    # (gold, page, found): a page that draws a number one digit per box is read joined as well, marks included
    ("2015 [29]", "2 0 1 5 [29]", True),
    ("2015 [3]", "2 0 1 5[3]", True),
    ("Yamauchi et al. 2015 [29]", "Yamauchi et al. 2 0 1 5 [29]", True),
    ("124 IDs. [8]", "1 2 4 IDs. [8]", True),
    ("2015 [29]", "2 0 1 5 [30]", False),
    ("2015 [29]", "2 0 1 5 29", False),
    ("2015", "2 0 1 5 [29]", True),
]

@pytest.mark.parametrize(("gold", "page", "found"), _COMB_MARK_ROWS)
def test_a_comb_number_beside_a_mark_is_read_joined_as_it_is_without_one(gold, page, found):
    """Proposition: A comb is read as written and joined, and a positive claim passes on either reading
    (reader.md, "Two readings"): the mark beside the boxes does not change that, and a gold's mark is still a
    mark the page must write."""
    with witness_check(locals()):
        got = text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]
        assert got is found, (gold, page, got)

_DIGIT_RUN_ROWS = [
    ("22_x", "{22}_x", True),
    ("{22}_x", "22_x", True),
    (r"2\,2_x", "22_x", True),
    ("22_x", r"2\,2_x", True),
    (r"2\,{2_x}^y", "{22_x}^y", False),  # a group ends the run
    ("{22_x}^y", r"2\,{2_x}^y", False),
    (r"2\;2_x", "22_x", False),  # a wide space ends the run: 2 and 2_x
    ("22_x", r"2\;2_x", False),
    (r"2\;2_x", r"2\,2_x", False),
    ("23", r"2\quad 3", False),  # a quad ends the run as a wide space does
    (r"2\quad 3", "23", False),
    ("22_x", r"2\quad 2_x", False),
    (r"2\quad 2_x", "22_x", False),
    ("23", r"2\qquad 3", False),
]


def _latex_found(claim, display, delim="$"):
    page = display if delim == "html" else f"<p>{delim}{display}{delim}</p>"
    return text_claims.present(schema.Present(schema.Latex(claim)), views.html(page))[0]

_DECIMAL_ROWS = [
    # the baseline `.5` after a script is a number of its own, a glued operand, and a claim matches a whole
    # expression (laws.md#a-latex-claim-matches-a-whole-expression-never-across-an-operator-at-either-edge):
    # `x^2` is no more found in `x^2.5` than in `x^2y`, in a maths span, on a bare line or in prose
    ("x^2", "<p>x^2.5</p>", False),  # RED today
    ("x_1", "<p>x_1.5</p>", False),
    ("x^2", "<p>$x^2.5$</p>", False),  # RED today
    ("x^2", "<p>$$x^2.5$$</p>", False),  # RED today
    ("x_1", "<p>$x_1.5$</p>", False),  # RED today
    ("x^2", "<p>so x^2.5 grows</p>", False),
    ("x_1", "<p>so x_1.5 grows</p>", False),
    ("x^{2.5}", "<p>$x^2.5$</p>", False),
    ("x^{2.5}", "<p>so x^2.5 grows</p>", True),
    ("5", "<p>$5.5$</p>", False),
    ("5", "<p>$2.5$</p>", False),
    ("x=2", "<p>$x=2.5$</p>", False),
    ("x=2.5", "<p>$x=2.5$</p>", True),
]

_SCRIPT_AFTER_POINT_ROWS = [
    ("1.77", "1.\u2077" + "7", True, False),  # `1.⁷7` is the number 1.77 at folded
    ("1.77", "1.<sup>7</sup>7", True, False),
    ("1.", "1.\u2077" + "7", False, False),  # the stop is inside the number 1.77
    ("1.", "1.<sup>7</sup>7", False, False),
    (".77", ".\u2077" + "7", True, False),
    (".77", ".<sup>7</sup>7", True, False),
    ("(0.75).47The", "(0.75).\u2074\u2077" + "The", False, False),
    ("(0.75).47The", "(0.75).<sup>47</sup>The", False, False),  # RED today at folded
    ("(0.75).", "(0.75).\u2074\u2077" + "The", True, True),
    ("(0.75).", "(0.75).<sup>47</sup>The", True, True),
    # after a stop the number has ended: the digit and the stop are found, the decimal is not
    ("7", "7.\u2077", True, True),
    ("7.", "7.\u2077", True, True),
    ("7.", "7.<sup>7</sup>", True, True),
    ("7.7", "7.\u2077", False, False),
    ("7.7", "7.<sup>7</sup>", False, False),
    # before the number: the script run is an ordinary cell of it, read plain at folded, never found at cased
    (".7", "\u2077" + ".7", False, False),
    (".7", "<sup>7</sup>.7", False, False),
    ("7.7", "\u2077" + ".7", True, False),  # RED today at folded (the glyph page reads `⁷` and `.7`)
    ("7.7", "<sup>7</sup>.7", True, False),  # RED today at folded
]


@pytest.mark.parametrize("claim,page,found", _DECIMAL_ROWS)
def test_a_script_ending_in_a_digit_is_not_found_before_a_decimal_part(claim, page, found):
    """Proposition: A script ending in a digit is not found before a decimal part."""
    with witness_check(locals()):
        assert _latex_found(claim, page, "html") is found

def _text_found(claim, page, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]

_SWAP_ACROSS_ROWS = [
    ("ab", "b<s>b</s>a"),
    ("ba", "a<s>b</s>b"),
    ("ab", "b<s>x</s>a"),
    ("abc", "a<s>x</s>cb"),
    ("ab", "b <s>b</s> a"),
]

@pytest.mark.parametrize("claim,page", _SWAP_ACROSS_ROWS)
def test_two_letters_with_only_an_optional_run_between_them_are_adjacent(claim, page):
    """Proposition: Two letters with only an optional run between them are adjacent."""
    with witness_check(locals()):
        assert not _text_found(claim, page, 0) and _text_found(claim, page, 1)

_RAISED_SET_OFF_ROWS = [  # (claim, page, found at folded k0, found at cased k0); found at k1 in every row
    ("a b", "a\u2077 b", True, True),
    ("a b", "a<sup>7</sup> b", True, True),
    ("a b", "a \u2077 b", False, False),
    ("a b", "a <sup>7</sup> b", False, False),
    ("a b", "a \u2077b", False, False),
    ("a b", "a \u207f b", False, False),
    # the detached run is its own token and its form folds at folded: the window `7 b` is the last `7`
    # (the folded run) and `b`; at cased the superscript form stays raised
    ("7 b", "7 \u2077 b", True, False),
    # both directions: a detached run in the claim is text the page must have
    ("a \u2077 b", "a b", False, False),
    ("a \u2077 b", "a \u2077 b", True, True),
    # no blank beside a superscript run is free: `x\u00b2y` and `x\u00b2 y` differ by one edit, both ways
    ("x\u00b2y", "x\u00b2 y", False, False),
    ("x\u00b2 y", "x\u00b2y", False, False),
    # a bare symbol mark (footnote mark) on the page is a skippable cell only glued after a word (:1022,
    # ask 21); set off by a blank it is its own token: text the claim lacks. A claim that writes it needs it
    ("a b", "a* b", True, True),
    ("a b", "a \u2020 b", False, False),
    ("a b", "a * b", False, False),
    ("a \u2020 b", "a b", False, False),  # a claim that writes the mark needs it (one edit)
    ("a * b", "a b", False, False),
]


_SET_OFF_RUN_ROWS = {
    ("a b", "a \u2077 b"),
    ("a b", "a <sup>7</sup> b"),
    ("a b", "a \u2077b"),
    ("a \u2077 b", "a b"),
}

_QUANTITY_FORMS = {
    "plain": "{n}/{d}",
    "typed bar": "{n}⁄{d}",
    "inline maths": "${n}/{d}$",
    "frac": r"$\frac{{{n}}}{{{d}}}$",
    "dfrac": r"$\dfrac{{{n}}}{{{d}}}$",
}

_OPTIONAL_SITES = {
    "struck run": "<s>old</s>",
    "struck run (del)": "<del>old</del>",
    "footnote mark": "<sup>*</sup>",
}

def _fraction_pages(site, whole):
    """(label, html) of `add [1 ]1/2 cup` in each form of the quantity with the optional `site` before,
    after and (for a mixed number) between its parts, in each form."""
    forms = dict(_QUANTITY_FORMS)
    forms["glyph"] = "½"
    pages = []
    for form_name, form in forms.items():
        box = form.format(n=1, d=2)
        head = "1 " if whole else ""
        for place, html in {
            "before": f"add {site} {head}{box} cup",
            "after": f"add {head}{box} {site} cup",
            "after-glued": f"add {head}{box}{site} cup",
            **({"between": f"add 1 {site} {box} cup"} if whole else {}),
        }.items():
            if "<sup>" in site and place != "after-glued":
                # (laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word: a
                # footnote
                # mark is optional only glued to the end of a word)
                continue
            pages.append((f"{form_name} {place}", f"<p>{html}</p>"))
    return pages


_SUP_DIGITS = "⁰¹²³⁴⁵⁶⁷⁸⁹"

_SUB_DIGITS = "₀₁₂₃₄₅₆₇₈₉"

def _plain_written(html: str) -> str:
    """The page with each superscript or subscript digit run written as the plain digits, glued where it
    stood."""
    html = re.sub(r"<su[pb]>(\d+)</su[pb]>", r"\1", html)
    return "".join(
        str(_SUP_DIGITS.index(c))
        if c in _SUP_DIGITS
        else str(_SUB_DIGITS.index(c))
        if c in _SUB_DIGITS
        else c
        for c in html
    )

def test_folded_form_fold_is_invisible_where_the_claim_spells_the_digits_glued():
    """At folded a superscript or subscript digit run glued to the letters before it reads as the plain digits
    glued there: the verdict on the page equals the verdict on the page written plain, for a claim that spells
    the word and its digits glued. A footnote mark the claim does not spell, and a superscript run after a
    number (its own exponent atom), are outside this proposition."""
    checked = 0
    for examples in (OPTIONAL_SITE_EXAMPLES, EQUIVALENT_FOLD_EXAMPLES, ATOMIC_QUANTITY_EXAMPLES):
        for name, case in examples.items():
            if case.get("point") != "Words" or case.get("kind") not in ("present.text", "ops.match"):
                continue
            html = case.get("html", "")
            plain = _plain_written(html)
            if plain == html:
                continue
            scripts = _SUP_DIGITS + _SUB_DIGITS
            runs = re.findall(r"([^\W\d_]+)(?:<su[pb]>(\d+)</su[pb]>|([" + scripts + r"]+))", html)
            glued = [w + _plain_written(a + b) for w, a, b in runs]
            if not glued or not all(g in case["claim"] for g in glued):
                continue
            sc = CountingScorer()
            as_written = dict(case)
            as_plain = dict(case, html=plain)
            with witness_check(locals()):
                assert (check_witness(name, as_written, sc) is None) == (
                    check_witness(name, as_plain, sc) is None
                ), (
                    f'Proposition "Words form fold is invisible" broke: claim {case["claim"]!r} on {html!r} '
                    f"differs from the same page written plain {plain!r}"
                )
            checked += 1
    assert checked >= 20, f"only {checked} witnesses exercised the form-fold oracle"

def test_a_digit_after_a_tex_caret_follows_the_script_form_law():
    """Gap C19 (open): after a TeX caret typed in text (`a^`) a superscript, subscript and plain digit
    follow the same verdicts as after any other character: the same form matches at cased, every form
    matches at folded."""
    categories = {"caret": "raised", "sup": "raised", "underscore": "lowered", "sub": "lowered"}
    categories["plain"] = "plain"
    wrong = [
        (pt, g, o)
        for pt in ("Cased", "Words")
        for (g, o), actual in _script_form_matrix("0123456789", 1, "after_caret", pt).items()
        if actual != (pt == "Words" or categories[g] == categories[o])
    ]
    assert not wrong, wrong

_RAISED_WRITINGS = {"glyph": "⁷", "sup": "<sup>7</sup>", "tex": "$^7$"}

_LOWERED_WRITINGS = {"glyph": "₇", "sub": "<sub>7</sub>", "tex": "$_7$"}

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("claim_form", [*_RAISED_WRITINGS, *_LOWERED_WRITINGS, "plain"])
def test_a_line_with_no_baseline_reads_its_script_run_as_baseline_in_every_writing(claim_form, point):
    """Proposition "A superscript or subscript run is raised relative to baseline text on its line; a line
    with none reads as baseline": the three writings of a superscript run and of a subscript run, alone
    on their line, are the plain `7` at both levels; beside baseline text (`a`) they keep the form at
    cased (the form proposition) and a bare number glued before them takes them as its exponent (D10),
    never as a mark it may leave out."""
    writings = {"plain": "7", **{f"r_{k}": v for k, v in _RAISED_WRITINGS.items()}} | {
        f"l_{k}": v for k, v in _LOWERED_WRITINGS.items()
    }
    claim = writings.get(claim_form) or writings.get(f"r_{claim_form}") or writings.get(f"l_{claim_form}")

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, 0, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for page in writings.values():
        with witness_check(locals()):
            assert found(claim, page), (claim, page, "alone")
            assert found(page, claim), (page, claim, "alone")
    for name in ("10", "7", "a7"):
        for form in _RAISED_WRITINGS.values():
            page = f"{name}{form}"
            if name[0].isdigit():
                with witness_check(locals()):
                    assert not found(name, page), (name, page, "an exponent digit, not a mark")

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("number", ["10", "4.2"])
def test_a_script_run_glued_to_a_number_belongs_to_that_quantity_in_every_writing(number, k, point):
    """Proposition D10 (A4): a superscript or subscript run glued to a number is an exponent or an index of
    that quantity. The bare number is never found on the number with the run (any of the three writings
    of either form), and the number with the run is never found on the bare number."""

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for forms in (_RAISED_WRITINGS, _LOWERED_WRITINGS):
        for run in forms.values():
            page = number + run
            with witness_check(locals()):
                assert not found(number, page), (number, page, "the number alone")
            with witness_check(locals()):
                assert not found(page, number), (page, number, "the number with its run")

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("number", ["10", "1", "4.2"])
def test_a_number_a_blank_and_a_digit_never_match_the_number_with_its_script_run(number, k, point):
    """Proposition A4: two numbers are never one at any budget. The claim `N d` (a number, a blank, a
    digit) is never found on `N` with a superscript or subscript digit run in any writing, nor the claim
    `N` with its run found on `N d`, as `N d` is never found on the plain `Nd`."""

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for forms in (_RAISED_WRITINGS, _LOWERED_WRITINGS):
        for run in forms.values():
            digit = "7"  # every writing of the run spells the digit seven
            with witness_check(locals()):
                assert not found(f"{number} {digit}", number + run), (number, digit, run)
            with witness_check(locals()):
                assert not found(number + run, f"{number} {digit}"), (number, digit, run)

_RUN_IN_A_TOKEN = [
    ("{r}7", ["7", "77"]),
    ("{r}{r}7", ["7", "77", "777"]),
    ("7{r}7", ["7", "77", "777"]),
    ("{r}a", ["a", "7a"]),
    ("a{r}a", ["a", "aa", "a7a"]),
    ("a{r}7", ["a", "a7", "a77"]),
    ("{r}a{r}", ["a", "7a7"]),  # a run at the word's end is a mark: `7a` is found in `⁷a⁷`
]

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("shape", [s for s, _ in _RUN_IN_A_TOKEN])
def test_a_superscript_run_glued_inside_a_token_is_a_cell_of_that_token(shape, writing, k, point):
    """Proposition "A superscript run is an optional footnote mark only at a word's end (followed by a blank,
    punctuation or the line end)": glued before or inside a word or number it is an ordinary cell of that
    token, so at folded the raised page gives the verdict of the same page written plain (D10, A6): the claim
    `a` is not found in `a⁷a`, nor `aa`, and `7` is not found in `⁷7` or `7⁷7`; at cased no claim is found
    that the plain page does not give."""
    claims = dict(_RUN_IN_A_TOKEN)[shape]
    run = _RAISED_WRITINGS[writing]

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    raised, plain = shape.replace("{r}", run), shape.replace("{r}", "7")
    for claim in claims:
        with witness_check(locals()):
            if not point:  # Folded: the plain-form oracle
                assert found(claim, raised) == found(claim, plain), (claim, raised)
            else:
                assert found(claim, raised) <= found(claim, plain), (claim, raised)

_RUN_BESIDE_A_POINT = [("{r}.7", ["7", ".7"]), (".{r}", ["7", ".7"]), ("7.{r}", ["7.7"])]

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("shape", [s for s, _ in _RUN_BESIDE_A_POINT])
def test_a_superscript_run_glued_to_a_decimal_point_reads_as_the_plain_page(shape, writing, point):
    """Proposition: A superscript or subscript run is an optional footnote mark only at a word's end (a run
    glued before a number is an ordinary cell of it, read plain at folded; after a stop it is a mark on the
    stop: the bare digit and the number with a baseline decimal part are not found in the page with the run,
    at any level)."""
    claims = dict(_RUN_BESIDE_A_POINT)[shape]
    run = _RAISED_WRITINGS[writing]

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, 0, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    raised = shape.replace("{r}", run)
    for claim in claims:
        with witness_check(locals()):
            assert not found(claim, raised), (claim, raised)

@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("shape", [s for s, _ in _RUN_BESIDE_A_POINT])
def test_a_superscript_run_beside_a_decimal_point_keeps_its_form_at_cased(shape, writing, k):
    """Proposition "A superscript or subscript run glued to a decimal point is a digit cell of that
    number": at cased the cell keeps its superscript form, so the plain decimal is not found in the page
    with the run and the other way round, at any budget below the edit that would change the form (none:
    A4)."""
    run = _RAISED_WRITINGS[writing]

    def found(claim, page):
        arg = schema.Present(schema.Text(claim, k, exact_case=True))
        return text_claims.present(arg, views.html(f"<p>{page}</p>"))[0]

    raised, plain = shape.replace("{r}", run), shape.replace("{r}", "7")
    assert found(plain.strip(), raised) is False and found(raised.strip(), plain) is False

_SCRIPT_CLAIMS = ["a", "aa", "7", "a7", "a⁷", "a ⁷", "7⁷", "⁷", "⁷ a", "a⁷⁷", "a7⁷"]

_SCRIPT_PAGES = ["a{r}", "a {r}", "{r}7{r}", "{r} a", "a.{r}", "a{r}{r}", "7 {r}", "{r}a", "{r} 7", "a7{r}"]

@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
def test_folded_passes_whatever_cased_passes_beside_a_script_run(writing, k):
    """Proposition "The match levels are ordered" (A6): a claim found at cased is found at folded at the same
    budget, whichever way the superscript run is written, wherever it stands against the words and numbers
    around it."""
    run = _RAISED_WRITINGS[writing]

    def found(text, page, point):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for template in _SCRIPT_PAGES:
        page = template.replace("{r}", run)
        for claim in _SCRIPT_CLAIMS:
            with witness_check(locals()):
                assert found(claim, page, False) or not found(claim, page, True), (claim, page)

@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
def test_a_superscript_run_after_the_letters_of_a_digit_led_word_is_an_optional_mark(writing, k, point):
    """Proposition "A superscript run is an optional footnote mark only at a word's end": the run glued
    after the letters of a word that starts with a digit (`7a`, `a7a`) is that mark as after any word,
    so the claim without it is found, in every writing, at every level and budget."""
    run = _RAISED_WRITINGS[writing]
    for claim, page in (("7a", f"7a{run}"), ("a7a", f"a7a{run}"), ("12ab", f"12ab{run}")):
        with witness_check(locals()):
            claim_arg = schema.Present(schema.Text(claim, k, exact_case=point))
            assert text_claims.present(claim_arg, views.html(f"<p>{page}</p>"))[0], (claim, page)

_PLAIN_ATOMS = ["a", "A", "7", "x", " ", ".", "ab", "12"]

_PAGE_ATOMS = ["a", "A", "7", " ", ".", "{r}", "{r}{r}", "x", "12"]


@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
def test_a_letter_never_edits_into_a_superscript_run(writing, k, point):
    """Proposition A4: a quantity or a superscript run is no letter, so no budget turns a claim of letters
    into a page that holds only a figure and a superscript run (or the run alone)."""
    run = _RAISED_WRITINGS[writing]

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for claim in ("a", "aa"):
        for template in ("7 {r}", "{r} 7", "{r}aa", "7{r}", "7 {r} 7"):
            page = template.replace("{r}", run)
            if claim == "a" and "aa" in page:
                continue  # `a` is found in `aa`'s words
            with witness_check(locals()):
                assert not found(claim, page), (claim, page)

@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("writing", list(_RAISED_WRITINGS))
@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
def test_a_superscript_run_after_a_digit_or_a_required_mark_is_not_left_out(writing, k, point):
    """Proposition A4 (D10): a superscript run glued after a digit is that digit's exponent, so `a7` is not
    found in `a7⁷` nor `7`, `⁷` in it; and the mark a claim writes is required: `a⁷` is found in no page
    that holds a lone blank-set `⁷`, a figure and a mark apart, or a mark before another word."""
    run = _RAISED_WRITINGS[writing]

    def found(text, page):
        return text_claims.present(
            schema.Present(schema.Text(text, k, exact_case=point)), views.html(f"<p>{page}</p>")
        )[0]

    for claim in ("a7", "7", "a⁷".replace("⁷", run)):
        with witness_check(locals()):
            assert not found(claim, "a7" + run) or claim == "a7" + run, (claim, run)
    for page in ("7 {r}", "{r} 7", "{r} a" if k < 2 else "7 {r}"):
        with witness_check(locals()):
            assert not found("a" + run, page.replace("{r}", run)), page

_LEADER_SITE_ROWS = [
    ("a 5", "a \u00b7\u00b7\u00b7\u00b7\u00b7 5"),
    ("a 5", "a ..... 5"),
    ("a ..... 5", "a \u00b7\u00b7\u00b7\u00b7\u00b7 5"),
    ("a \u00b7\u00b7\u00b7\u00b7\u00b7 5", "a ..... 5"),
    ("Intro ----- 5", "Intro ..... 5"),
    ("Intro 5", "Intro _____ 5"),
]

@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("claim,page", _LEADER_SITE_ROWS)
def test_a_leader_run_is_a_skippable_cell_whatever_its_symbol(claim, page, point):
    """Proposition: Skippable cells never break a match (a leader, four or more of one repeated symbol, is
    free on the page and required of no claim: any two leaders drop alike, so a claim with one finds a
    page with another)."""
    got = text_claims.present(
        schema.Present(schema.Text(claim, 0, exact_case=point)), views.html(f"<p>{page}</p>")
    )[0]
    with witness_check(locals()):
        assert got is True, (claim, page, point)

def test_skippable_cells_never_break_a_match():
    """A footnote mark the gold doesn't have never breaks a match, at any level; struck counts for absent."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        if p.preset == "absent":
            html = f"<p><s>{esc(txt)}</s></p>"
            if sc.verdict({"html": html}, t)[0]:
                return mismatch(html, "fail", "pass", "struck text still counts as printed for absent")
            return None
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed before optional-site transform")
        with_mark = f"<p>{esc(txt)}[1]</p>"
        if p.preset == "verbatim" and " " in txt:
            first, rest = txt.split(" ", 1)
            with_mark = f"<p>{esc(first)}[1] {esc(rest)}</p>"
        for html in (base + "<p><s>deleted</s></p>", with_mark):
            ok, why = sc.verdict({"html": html}, t)
            if not ok:
                witness_note(
                    mismatch(html, "pass", "fail", why or f"optional site broke match at point {p.point}"),
                    locals(),
                )
        return None

    run_law(
        law_name="optional_sites_never_break_a_match",
        statement=(
            "A footnote mark the gold doesn't have never breaks a match, at any point; "
            "struck copies count for absent."
        ),
        home="match",
        cost_contract="O(1)·V (1-3 calls)",
        domain=lambda p, t: (
            p.op == "count"
            and p.kind == "text"
            and p.claim_text is not None
            and p.preset in ("present.text", "verbatim", "absent")
        ),
        check=check,
    )
    run_examples(
        law_name="optional_sites_never_break_a_match__examples",
        statement=(
            "A footnote mark the gold doesn't have never breaks a match, at any point; "
            "struck copies count for absent."
        ),
        home="match",
        cost_contract=f"O(1)·V ({len(OPTIONAL_SITE_EXAMPLES)} witnesses)",
        examples=OPTIONAL_SITE_EXAMPLES,
        check=check_witness,
    )

_FR_WORDS = st.sampled_from(["Total", "revenue", "due", "Ann", "Lee", "USD", "kg", "Monday"])

@given(
    st.lists(_FR_WORDS, min_size=2, max_size=5),
    st.integers(0, 4),
    st.sampled_from("†‡*§¶"),
    st.integers(1, 3),
    st.integers(0, 2),
)
def test_a_glued_footnote_symbol_never_turns_a_text_pass_into_a_fail(words, at, sym, n, k):
    """Gluing one to three footnote symbols (†‡*§¶) onto a word never breaks a passing text match."""
    text = " ".join(words)
    at = min(at, len(words) - 1)
    marked = " ".join(w + sym * n if i == at else w for i, w in enumerate(words))
    assert text_claims.present(schema.Present(schema.Text(text, k)), views.html(f"<p>{text}</p>"))[0]
    assert text_claims.present(schema.Present(schema.Text(text, k)), views.html(f"<p>{marked}</p>"))[0]

_SL_DECIMALS = st.sampled_from(["0.003", "0.009", "12.5", "4.75", "0.36", "3.14159", "0,5"])

_SL_LETTERS = st.sampled_from(["e", "a", "b", "c", "d", "x"])

_SL_WRAPS = st.sampled_from(["{}", "<b>{}</b>", "<i>{}</i>"])

@given(_SL_DECIMALS, _SL_LETTERS, _SL_WRAPS)
def test_a_raised_letter_after_a_decimal_number_never_changes_the_verdict(number, letter, wrap):
    """A superscript footnote letter after a decimal number never breaks a number match."""
    test = schema.Present(schema.Number(number))
    assert text_claims.present(test, views.html(f"<p>Value {number} in the table</p>"))[0]
    html = f"<p>Value {wrap.format(number)}<sup>{letter}</sup> in the table</p>"
    assert text_claims.present(test, views.html(html))[0], html

@given(_SL_DECIMALS, _SL_LETTERS, st.integers(0, 5))
def test_a_wrong_decimal_number_with_a_raised_letter_still_fails(number, letter, at):
    """A wrong decimal number followed by a superscript footnote letter still fails."""
    digits = [i for i, c in enumerate(number) if c.isdigit()]
    i = digits[at % len(digits)]
    wrong = number[:i] + str((int(number[i]) + 1) % 10) + number[i + 1 :]
    test = schema.Present(schema.Number(number))
    assert not text_claims.present(test, views.html(f"<p>Value {wrong} in the table</p>"))[0]
    assert not text_claims.present(
        test, views.html(f"<p>Value {wrong}<sup>{letter}</sup> in the table</p>")
    )[0]

_CB_TARGET = "832"

_CB_OTHERS = st.sampled_from(["1", "3", "7", "12", "45", "90"])

_CB_LISTS = st.tuples(_CB_OTHERS, _CB_OTHERS).map(lambda p: f"[{p[0]}, {_CB_TARGET}, {p[1]}]")

_CB_WRAPS = st.sampled_from(["pre", "code"])

_CB_LEAD = st.sampled_from(["Shape", "The tensor shape", "Output"])

def _cb_count(page: str) -> int:
    v = views.html(page)
    with chain.page_run():
        found = [
            k for k in range(40) if repeat.repeat(repeat.Repeat(schema.Number(_CB_TARGET), k), v)[0]
        ]
    (k,) = found
    return k



_STRUCK_WORDS = st.lists(
    st.sampled_from(["alpha", "bravo", "cobalt", "delta", "ember", "fjord", "garnet", "harbor"]),
    min_size=3,
    max_size=6,
)

_STRUCK_JUNK = st.lists(st.sampled_from(["one", "two", "three", "four", "five"]), min_size=1, max_size=4)

_STRUCK_TAGS = ["<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"]

@given(_STRUCK_WORDS, _STRUCK_JUNK, st.integers(0, 6), st.sampled_from(_STRUCK_TAGS))
def test_an_absent_text_is_found_in_either_reading_of_a_struck_page(words, junk, at, tag):
    """Proposition: Skippable cells never break a match (from test_struck_text.py — struck copies count for
    absent)."""
    text = " ".join(words)
    gold = schema.Absent(schema.Text("zz qq " + text, 0))
    at = min(at, len(words))
    struck = " ".join([*words[:at], tag.format(" ".join(junk)), *words[at:]])
    for html in (
        f"<p>zz qq {text}</p>",
        f"<p>zz qq {struck}</p>",
        f"<p>{tag.format('zz qq ' + text)}</p>",
        f"<table><tr><td>{tag.format('zz qq ' + text)}</td></tr></table>",
    ):
        with witness_check(locals()):
            assert not text_claims.absent(gold, views.html(html))[0], html
    for html in ("<p>completely unrelated prose</p>", f"<p>{tag.format('other words')} unrelated prose</p>"):
        with witness_check(locals()):
            assert text_claims.absent(gold, views.html(html))[0], html


_CB_WORDS = st.sampled_from(["alpha", "bravo", "cobalt", "delta", "ember", "harbor", "island", "meadow"])

@given(_CB_WORDS, st.sampled_from(["(1)", "(2)", "(12)", "(a)", "*", "[3]"]), st.integers(0, 2))
def test_a_bracketed_footnote_mark_after_a_space_reads_as_the_one_glued_to_its_word(word, mark, k):
    """Proposition: Skippable cells never break a match (from test_checkbox.py — spaced vs glued sup footnote
    mark)."""
    gold = f"Q {word} {mark}"
    pages = [
        f"<p>Q {word}<sup>{mark}</sup></p>",
        f"<p>Q {word} <sup>{mark}</sup></p>",
        f"<p>Q {word} {mark}</p>",
    ]
    assert {
        text_claims.present(schema.Present(schema.Text(gold, k)), views.html(p))[0] for p in pages
    } == {True}
    assert not text_claims.present(
        schema.Present(schema.Text(f"{gold} other", k)), views.html(pages[1])
    )[0]

_SS_GLYPH = {"sup": "⁰¹²³⁴⁵⁶⁷⁸⁹", "sub": "₀₁₂₃₄₅₆₇₈₉"}

@given(
    st.sampled_from(["R", "x", "Mg", "cm", "Table"]),
    st.sampled_from(["2", "3", "12", "10"]),
    st.sampled_from([" of", " was", ", and"]),
    st.sampled_from(["sup", "sub"]),
)
def test_every_script_spelling_matches_its_glyph_at_cased(base, d, tail, kind):
    """A superscript or subscript digit run matches across <sup>/<sub>, inline math, and Unicode glyphs at
    cased."""
    mark = "^" if kind == "sup" else "_"
    glyph = "".join(_SS_GLYPH[kind][int(c)] for c in d)
    spellings = [
        f"<{kind}>{d}</{kind}>",
        f"${mark}{{{d}}}$",
        *([f"${mark}{d}$"] if len(d) == 1 else []),
        glyph,
    ]
    gold = schema.Present(schema.Text(f"{base}{glyph}{tail}", 0, exact_case=True))
    for spelled in spellings:
        with witness_check(locals()):
            assert text_claims.present(gold, views.html(f"<p>ZQXS {base}{spelled}{tail} ZQXE</p>"))[0]
    wrong = str((int(d[0]) + 1) % 10) + d[1:]
    assert not text_claims.present(
        gold, views.html(f"<p>ZQXS {base}<{kind}>{wrong}</{kind}>{tail} ZQXE</p>")
    )[0]

@pytest.mark.parametrize(
    "claim,page,found",
    [
        # (a) the second of two equal signs with a struck run between them goes with the run
        ("a+c", r"$a+\sout{b}+c$", True),
        ("a+b", "a+<del>q</del>+b", True),
        ("a+b", "a<s>+q</s>+b", True),
        ("a-b", "a-<s>q</s>-b", False),  # a hyphen-minus is no operator sign: nothing goes with the run
        ("a\u2212b", "a\u2212<s>q</s>\u2212b", False),  # nor the typographic minus
        # (b) the sign before a struck run that ends the expression
        (r"n+\alpha", r"$n+\alpha+<s>q</s>$", True),
        # (c) the sign after a struck run that opens it
        ("a+b", "<s>q</s>+a+b", True),
        # signs that differ, or a sign that stays between two terms of the claim, stay as written
        ("a+c", "a+<s>b</s>=c", False),
        ("a+c", "a+b+c", False),  # nothing struck: nothing skipped
        ("a+b+c", "a+<s>b</s>+c", True),  # the claim's own second sign is held by the page's
        ("a+b+c", "a+<s>b</s>c", False),
    ],
)
def test_a_struck_terms_joining_operator_sign_is_skippable(claim, page, found):
    """Proposition: A struck term's joining sign is skippable too (the sign that joined a struck term to its
    expression goes with it)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)

@pytest.mark.parametrize(
    "claim,page,k,found",
    [
        ("x", "x<sup>-2</sup>", 0, True),  # skipped whole
        ("x-2", "x<sup>-2</sup>", 0, True),  # read whole
        ("x\u00b2", "x<sup>-2</sup>", 0, False),  # not by dropping only the sign
        ("x\u207b", "x<sup>-2</sup>", 0, False),
        ("xa", "x<sup>ab</sup>", 0, False),
        ("x\u00b2", "x<sup>ab</sup>", 0, False),
        ("x y", "x <del>a b</del> y", 0, True),  # a struck run skipped whole
        ("x a b y", "x <del>a b</del> y", 0, True),  # read whole
        ("x a y", "x <del>a b</del> y", 0, False),  # RED today: only the last word of the run dropped
        ("x b", "x <del>a b</del>", 0, False),  # RED today: only the first word of the run dropped
    ],
)
def test_a_run_of_skippable_cells_is_skipped_whole_or_read_whole(claim, page, k, found):
    """Proposition: Skippable cells never break a match (a run of skippable cells is skipped whole or read
    whole, never in part)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)


_CARET_ROWS = [
    # a bare exponent is one run: a digit-led run ends at its last digit, a letter run takes trailing digits
    ("x^2y", "x<sup>2</sup>y", True, True),
    ("x^2y", "x<sup>2y</sup>", True, False),
    ("e^x7", "e<sup>x7</sup>", True, True),
    ("e^x7", "e<sup>x</sup>7", True, False),  # RED today: found at cased
    ("e^xa", "e<sup>x</sup>a", True, False),
    ("10\u00b2", "10^2", True, True),
    ("10^2", "10\u00b2", True, True),
    ("x\u2074", "x^4", True, True),
    ("x^2", "x\u00b2", True, True),
    ("m\u207b\u00b9", "m^-1", True, True),
    ("kg/m2", "kg/m^2", True, False),  # a plain digit is a superscript run only at folded
    ("kg/m^2", "kg/m2", True, False),
    ("x\u00b2", "x^{2}", True, True),
    ("x^2", "x^ 2", False, False),  # a space after the caret: a literal caret
    ("^2", "^2", True, True),  # no base: a literal caret, kept
    ("x^2y", "so x^2y grows", True, True),
    ("x^{2.5}", "so x^2.5 grows", True, True),  # the exponent is the whole number run
    ("x^2", "so x^2.5 grows", False, False),
    ("x^2.5", "x^{2.5}", True, True),
    # a bare caret takes the maximal run of digits and letters (reader.md, A caret exponent): `e^x7` is `e`
    # raised `x7`, as `e^xa` is `e` raised `xa` (outside maths: a math span keeps TeX's one-token script)
    ("e^x", "e^x7", False, False),
    ("e^x", "e^xa", False, False),
    ("e^x7", "e^x7", True, True),
    # each caret is read by itself: carets never nest
    ("x\u00b2\u00b3", "x^2^3", True, True),
    ("x^2^3", "x\u00b2\u00b3", True, True),
    ("x^2^3", "x<sup>2</sup><sup>3</sup>", True, True),
    ("x\u00b2\u207b\u00b3", "x^2^-3", True, True),
    ("x^2^-3", "x\u00b2\u207b\u00b3", True, True),  # RED today at folded
    ("a^1", "a\u00b9", True, True),
    ("a\u00b9", "a^1", True, True),
    ("a^1", "a<sup>1</sup>", True, True),
    ("a<sup>1</sup>", "a^1", True, True),
    ("x\u1d43\u1d47", "x^a^b", True, True),
    ("x^a^b", "x\u1d43\u1d47", True, True),
]

@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize("claim,page,words,cased", _CARET_ROWS, ids=[str(i) for i in range(len(_CARET_ROWS))])
def test_a_typed_caret_exponent_is_the_superscript_run_it_writes(claim, page, words, cased, point):
    """Proposition: Same rendering, same verdict (a typed caret exponent outside maths
    is the superscript run it writes)."""
    got = chain.match(chain.tokens_of_gold(claim), chain.tokens_of_output(f"<p>{page}</p>"), point, 0)
    found = words if point == "Words" else cased
    with witness_check(locals()):
        assert got is found, (claim, page, point, got, found)

@pytest.mark.parametrize("raised", ["\u00b2", "<sup>2</sup>"])
@pytest.mark.parametrize("letters", _LETTER_RUNS)
def test_cased_keeps_a_superscript_digit_after_a_code_apart_and_folded_folds_it(letters, raised):
    """Proposition: The cased level keeps character case and script form; the folded level folds them (`MA2`
    against
    `MA\u00b2`: the
    superscript form differs at cased and matches at folded, as any superscript run does)."""
    claim = f"{letters}2"
    page = views.html(f"<p>{letters}{raised}</p>")
    with witness_check(locals()):
        assert not text_claims.present(schema.Present(schema.Text(claim, 0, exact_case=True)), page)[0]
        assert text_claims.present(schema.Present(schema.Text(claim, 0)), page)[0]

def _html_found(claim, html, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(html)
    )[0]

@pytest.mark.parametrize("claim,page", [("p", "p<sup>1</sup>"), ("p", "p\u00b9"), ("No", "No<sup>1</sup>")])
@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_a_superscript_digit_after_bare_letters_is_an_optional_mark_at_both_points(claim, page, point):
    """Proposition: Skippable cells never break a match: a superscript digit after bare letters (`p¹`,
    `No<sup>1</sup>`) is an optional mark, so the bare claim finds the page at `folded` and at `cased`."""
    with witness_check(locals()):
        assert _html_found(claim, f"<p>{page}</p>", 0, point == "Cased")

@pytest.mark.parametrize(
    "claim, page, level, found",
    [
        ("1st", "<p>1<sup>st</sup></p>", "Words", True),
        ("1st", "<p>1<sup>st</sup></p>", "Cased", False),  # the letter form is an edit of one at cased
        # a claim is plain text, so the superscript form is written with glyphs (`1ˢᵗ`); a letter's form
        ("1\u02e2\u1d57", "<p>1st</p>", "Words", True),
        ("1\u02e2\u1d57", "<p>1st</p>", "Cased", False),
        ("1\u02e2\u1d57", "<p>1</p>", "Words", False),  # a claim's superscript run is not free
        ("1st", "<p>1st</p>", "Cased", True),
        ("1", "<p>1<sup>st</sup></p>", "Words", False),  # a script glued to a number is never dropped
        ("1", "<p>1<sup>st</sup></p>", "Cased", False),
    ],
)
def test_an_ordinal_suffix_is_a_superscript_run_glued_to_its_number(claim, page, level, found):
    """Proposition: A superscript run is an optional mark only when glued to the end of a word (an ordinal
    suffix is such a run: `1st` is found in `1<sup>st</sup>` at folded and not at cased, where the
    superscript form of a letter is an edit, and the bare number `1` is not found in it)."""
    got = chain.match(chain.tokens_of_gold(claim), chain.tokens_of_output(page), level, 0)
    assert bool(got) is found

# content -> {writing: the run as written}
_RUNS = {
    "digits": {
        "glyph": ("7", "\u2077"),
        "sup": ("7", "<sup>7</sup>"),
        "sub": ("7", "<sub>7</sub>"),
        "style_sup": ("7", '<span style="vertical-align: super">7</span>'),
        "style_sub": ("7", '<span style="vertical-align: sub">7</span>'),
        "tex": ("7", "$^7$"),
        "sub_tex": ("7", "$_7$"),
    },
    "letters": {
        "glyph": ("n", "\u207f"),
        "sup": ("n", "<sup>n</sup>"),
        "sub": ("n", "<sub>n</sub>"),
        "style_sup": ("n", '<span style="vertical-align: super">n</span>'),
        "style_sub": ("n", '<span style="vertical-align: sub">n</span>'),
        "tex": ("n", "$^n$"),
        "sub_tex": ("n", "$_n$"),
    },
    "symbols": {
        "sup": ("*", "<sup>*</sup>"),
        "sub": ("*", "<sub>*</sub>"),
        "style_sup": ("*", '<span style="vertical-align: super">*</span>'),
        "style_sub": ("*", '<span style="vertical-align: sub">*</span>'),
        "tex": ("*", "$^*$"),
        "sub_tex": ("*", "$_*$"),
    },
}
_BEFORE = ["", "a ", "a", "7", "7.", ".", "a\u2020"]
_GLUED_AFTER = ["7", "a"]
_END_AFTER = [" b", "."]


def _sr_found(claim, page, point, k=0):
    arg = schema.Present(schema.Text(claim, k, exact_case=point))
    return text_claims.present(arg, views.html(f"<p>{page}</p>"))[0]


def _cases(afters):
    return [
        pytest.param(before, after, kind, writing, id=f"{before!r}-{kind}-{writing}-{after!r}")
        for before in _BEFORE
        for after in afters
        for kind in _RUNS
        for writing in _RUNS[kind]
    ]


def _substrings(plain):
    return sorted({plain[i:j] for i in range(len(plain)) for j in range(i + 1, len(plain) + 1)} - {" "})


@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("before,after,kind,writing", _cases(_GLUED_AFTER))
def test_a_run_glued_to_a_baseline_character_is_a_cell_of_that_token(before, after, kind, writing, point):
    """Definition: Role of a superscript or subscript run (D11), case 1: glued to a baseline character after
    it, the run is an ordinary cell of the token the glue forms: at folded the page reads as the same page
    written plain, at cased no claim is found that the plain page does not give."""
    plain_run, raised_run = _RUNS[kind][writing]
    raised, plain = before + raised_run + after, before + plain_run + after
    for claim in _substrings(plain):
        with witness_check(locals()):
            if not point:
                assert _sr_found(claim, raised, False) == _sr_found(claim, plain, False), (claim, raised)
            else:
                assert _sr_found(claim, raised, True) <= _sr_found(claim, plain, True), (claim, raised)




@pytest.mark.parametrize("value", ["5px", "50%", "0.5em", "top", "middle", "bottom", "text-top"])
@pytest.mark.parametrize("char", ["7", "n"])
def test_non_script_vertical_align_values_stay_plain(value, char):
    """Definition: Role of a superscript or subscript run (D11): vertical-align is keyword-only (`super` or
    `sub`); length, percentage, and other alignment keywords stay plain at Cased."""
    page = f'x<span style="vertical-align: {value}">{char}</span>'
    with witness_check(locals()):
        assert _sr_found(f"x{char}", page, True), page


HOSTS = ["Name", "p", "Non-responders"]
RUNS = ["b", "xy", "D.J.u", "™"]
ELEMENTS = ["sup", "sub", "math_sup", "math_sub"]  # (a maths span reads as the text it renders)
PLACES = ["glued", "set_off", "between_words"]
SPELLINGS = ["leaves_out", "glued", "blank"]
POINTS = ["Words", "Cased"]
NEXT_WORD = "ninth"


def page(host: str, run: str, element: str, place: str) -> str:
    mark = (
        f"$^{{{run}}}$"
        if element == "math_sup"
        else f"$_{{{run}}}$"
        if element == "math_sub"
        else f"<{element}>{run}</{element}>"
    )
    return {
        "glued": f"<p>{host}{mark}</p>",
        "set_off": f"<p>{host} {mark}</p>",
        "between_words": f"<p>{host} {mark} {NEXT_WORD}</p>",
    }[place]


def claim(host: str, run: str, place: str, spelling: str) -> str:
    tail = f" {NEXT_WORD}" if place == "between_words" else ""
    return {
        "leaves_out": f"{host}{tail}",
        "glued": f"{host}{run}{tail}",
        "blank": f"{host} {run}{tail}",
    }[spelling]


def expected(place: str, spelling: str, point: str) -> bool:
    """The verdict at no edit that the propositions give; the run is a letter run."""
    if place == "glued":
        if spelling == "leaves_out":
            return True  # an optional mark at a word's end
        if spelling == "glued":
            return point == "Words"  # a letter's form is an edit of one, folded at folded
        return False  # no blank beside a superscript run is free
    if place == "set_off":
        if spelling == "leaves_out":
            return True  # the claim stops at the host: what follows is not part of it
        if spelling == "blank":
            return point == "Words"  # its own token: the form folds at folded only
        return False  # the blank is not free
    if spelling == "leaves_out":
        return False  # its own token between two words: not an optional mark
    if spelling == "blank":
        return point == "Words"
    return False


CASES = [
    c
    for c in itertools.product(HOSTS, RUNS, ELEMENTS, PLACES, SPELLINGS, POINTS)
    if not (c[2].startswith("math") and c[1] not in ("b", "xy"))
]


@pytest.mark.parametrize("host,run,element,place,spelling,point", CASES, ids=["-".join(c) for c in CASES])
def test_a_superscript_run_by_its_place_in_the_text_is_told_what_the_laws_tell_it(
    host, run, element, place, spelling, point
):
    """Proposition: a superscript run is an optional mark only glued to the end of a word; set off by a
    blank, or before a word, it is its own token; no blank beside a superscript run is free."""
    html = page(host, run, element, place)
    text = claim(host, run, place, spelling)
    got = text_claims.present(
        schema.Present(schema.Text(text, 0, exact_case=point == "Cased")), views.html(html)
    )[0]
    assert got is expected(place, spelling, point), (text, html, point)


MULTI_RUNS = ["Dr", "A.J", "wrong text", "abc"]


@pytest.mark.parametrize("run", MULTI_RUNS)
@pytest.mark.parametrize("point", POINTS)
def test_a_superscript_run_between_two_words_is_not_skipped_by_a_claim_that_leaves_it_out(run, point):
    """Set off by a blank and before a word, a run is its own token whatever it spells: the claim without it
    is not found, a run being optional only glued to the end of a word."""
    html = f"<p>apples on the <sup>{run}</sup> ninth of</p>"
    got = text_claims.present(
        schema.Present(schema.Text("apples on the ninth of", 0, exact_case=point == "Cased")),
        views.html(html),
    )[0]
    assert got is False, html


@pytest.mark.parametrize("first,second", [("sup", "sub"), ("sub", "sup"), ("sub", "sub"), ("sup", "sup")])
@pytest.mark.parametrize("text", ["z n m", "zn m", "z nm"])
@pytest.mark.parametrize("point", POINTS)
def test_two_runs_glued_after_a_word_are_not_read_as_separate_words(first, second, text, point):
    """`z<sup>n</sup><sub>m</sub>` has no blank in it: a claim that spells a blank anywhere in it is not found
    (no blank beside a superscript run is free)."""
    html = f"<p>z<{first}>n</{first}><{second}>m</{second}></p>"
    got = text_claims.present(
        schema.Present(schema.Text(text, 0, exact_case=point == "Cased")), views.html(html)
    )[0]
    assert got is False, (text, html)


@pytest.mark.parametrize("symbol", ["‡", "***"])
def test_a_footnote_symbol_set_off_by_a_blank_is_text_not_an_optional_mark(symbol):
    """Ask #21: a footnote symbol is optional only glued after a word. Set off it is text, raised: a claim
    that spells it glued is not found, and one that spells it raised and set off is not found in a page
    that writes it glued."""
    set_off, glued = f"<p>Name <sup>{symbol}</sup></p>", f"<p>Name{symbol}</p>"
    present = lambda text, html: text_claims.present(  # noqa: E731
        schema.Present(schema.Text(text, 0, exact_case=True)), views.html(html)
    )[0]
    assert present(f"Name{symbol}", set_off) is False
    assert present(f"Name <sup>{symbol}</sup>", glued) is False
    assert present("Name", set_off) is True


@pytest.mark.parametrize("page_run", ["p<sub>H<sub>2</sub></sub>", "p<sub>H₂</sub>"])
@pytest.mark.parametrize(
    "claim,words,cased",
    [
        ("steady p H₂ values", False, False),  # a blank beside a subscript run is not free
        ("steady p H2 values", False, False),
        ("steady pH₂ values", True, False),  # glued: the form folds at folded, is an edit at cased
        ("steady pH2 values", True, False),
    ],
)
def test_a_subscript_run_inside_a_subscript_run_is_one_run_glued_to_its_word(page_run, claim, words, cased):
    """`p<sub>H<sub>2</sub></sub>` is one subscript run glued to `p`: the blank a claim spells before it is
    not free, and the glued spelling is found at folded and not at cased (a letter's form is an edit of
    one)."""
    html = f"<p>steady {page_run} values</p>"
    for exact, want in ((False, words), (True, cased)):
        got = text_claims.present(
            schema.Present(schema.Text(claim, 0, exact_case=exact)), views.html(html)
        )[0]
        assert got is want, (claim, html, "Cased" if exact else "Words")


@pytest.mark.parametrize("point", POINTS)
def test_a_footnote_symbol_set_off_between_two_figures_is_text(point):
    """Ask #21: set off by blanks between two words or figures, `***` is page text the claim must spell."""
    html = "<p>1.57 <sup>***</sup> (0.83–2.98)</p>"
    claim = schema.Present(schema.Text("1.57 (0.83–2.98)", 0, exact_case=point == "Cased"))
    assert text_claims.present(claim, views.html(html))[0] is False


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize(
    "claim,html",
    [("a x b", "<p>a<sub>x</sub>b</p>"), ("axb", "<p>a <sub>x</sub> b</p>")],
)
def test_a_run_glued_on_both_sides_and_one_set_off_on_both_differ_by_their_blanks(point, claim, html):
    """No blank beside a superscript or subscript run is free: `a x b` is not `a<sub>x</sub>b`, nor `axb` the
    run set off by a blank on each side."""
    got = text_claims.present(
        schema.Present(schema.Text(claim, 0, exact_case=point == "Cased")), views.html(html)
    )[0]
    assert got is False


@pytest.mark.parametrize(
    "claim,html,words,cased",
    [
        # (the form of a letter is an edit of one at Cased: laws.md "Cased keeps character case and script
        # form while folded folds them")
        ("1st", "<p>1<sup>st</sup></p>", True, False),
        ("1 st", "<p>1<sup>st</sup></p>", False, False),  # a blank beside a superscript run is not free
        ("1st", "<p>1 <sup>st</sup></p>", False, False),  # nor is one the claim leaves out
    ],
)
def test_a_superscript_ordinal_suffix_is_read_by_the_form_of_its_letters(claim, html, words, cased):
    """`1st` is found in `1<sup>st</sup>` at folded and not at Cased (the letters' form)."""
    for exact, want in ((False, words), (True, cased)):
        got = text_claims.present(
            schema.Present(schema.Text(claim, 0, exact_case=exact)), views.html(html)
        )[0]
        assert got is want, (claim, html, "Cased" if exact else "Words")


@pytest.mark.parametrize("k", [0, 1, 2, 5])
@pytest.mark.parametrize("exact", [False, True])
@pytest.mark.parametrize("html", ["<p>1<sup>st</sup></p>", "<p>1<sup>x</sup></p>", "<p>10<sup>2</sup></p>"])
def test_a_superscript_run_glued_to_a_number_is_part_of_that_number(html, exact, k):
    """The number alone is never found in it, at any level or budget: the run belongs to that quantity (as
    `10` is not found in `10²`), so no edit leaves it out."""
    claim = html[3 : html.index("<sup>")]
    got = text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=exact)), views.html(html)
    )[0]
    assert got is False, (claim, html, k, "Cased" if exact else "Words")
