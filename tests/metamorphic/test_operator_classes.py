"""Relations of the Step 6b operator-class merges (M955-M957): `∓` in padded formula spans, spaced vs unspaced
ASCII `-` in `_droppable_mark`, and `÷`/`∓` vs `-` in `w_order_math_edge`."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import lint, tests as ut_tests, text_claims

DIGITS = st.integers(1, 99)
LETTERS = st.sampled_from(["a", "b", "x", "y", "n"])


@relation(
    HOLDS,
    domain="pairs of integers (1..99) and letters in padded `$ a ∓ b $` vs stray-currency `$ 5 - 3 $` "
    "/ `$ 1,000 / 2 $`",
    pool=None,
)
@given(DIGITS, DIGITS, LETTERS, LETTERS)
def test_padded_minus_plus_formula_span_matches_like_plus_minus(n1, n2, a, b):
    """A padded inline math span with `∓` (`$ 1 ∓ 2 $`, `$ a ∓ b $`) is recognized as a formula span just like
    `±`, while stray-currency spans with only `-` or `/` (`$ 5 - 3 $`, `$ 1,000 / 2 $`) are still rejected by
    `_stray_currency`. [M955]
    Why it matters for a score: `FORMULA_SPAN_OPERATORS` and `FORMULA_CORE_OPERATORS` previously drifted from
    `PLAIN_MATH_OPS` by omitting `∓`."""
    assert passes(text_claims.Present(text_claims.Text(f"{n1} ∓ {n2}", 0)), f"<p>$ {n1} ∓ {n2} $</p>")
    assert passes(text_claims.Present(text_claims.Text(f"{a} ∓ {b}", 0)), f"<p>$ {a} ∓ {b} $</p>")
    # Negative direction: stray currency between two dollar signs is not a formula span
    from omni_parse_bench.math import mathspans

    assert mathspans._stray_currency(f"{n1} - {n2}")
    assert mathspans._stray_currency(f"{n1} / {n2}")
    assert not mathspans._stray_currency(f"{n1} ∓ {n2}")


@relation(
    HOLDS,
    domain="words and single-letter operands beside spaced vs unspaced ASCII `-` before a raised digit",
    pool=None,
)
@given(st.sampled_from(["a", "x", "y", "z"]), st.sampled_from(["1", "2", "3"]))
def test_droppable_mark_keeps_exponent_after_spaced_minus_and_drops_after_unspaced_hyphen(var, exp):
    """In `_droppable_mark`, a raised digit on a word after a spaced ASCII `-` (`a - x²`) is kept as an
    exponent (so `a - x end` fails while `a - x² end` passes), whereas after an unspaced ASCII `-` it is not
    protected by `_OPERATORS` (matching `exponents._operator_at`). [M956]
    Why it matters for a score: `SIGN_CELL_OPERATORS` and `EXPONENT_OPERATORS` share the same exponent-after-
    operator law; unspaced hyphens are not binary minus operators."""
    spaced_html = f"<p>a - {var}<sup>{exp}</sup> end</p>"
    assert not passes(text_claims.Present(text_claims.Text(f"a - {var} end", 0)), spaced_html)
    assert passes(text_claims.Present(text_claims.Text(f"a - {var}{exp} end", 0)), spaced_html)

    # Direct check on `_droppable_mark`: unspaced `-` before `WORD` + `MARK` is droppable, spaced `-` is not
    toks_spaced = list(chain.tokens_of_output(spaced_html))
    mark_spaced = next(i for i, t in enumerate(toks_spaced) if t.cls == chain.MARK)
    assert not chain.readings._droppable_mark(toks_spaced, mark_spaced, frozenset())

    toks_unspaced = list(chain.tokens_of_output(f"<p>1-{var}<sup>{exp}</sup> end</p>"))
    mark_unspaced = next(i for i, t in enumerate(toks_unspaced) if t.cls == chain.MARK)
    assert chain.readings._droppable_mark(toks_unspaced, mark_unspaced, frozenset())


@relation(HOLDS, domain="unbalanced order anchors holding `÷` or `∓` vs hyphenated prose words", pool=None)
@given(st.sampled_from(["÷", "∓"]), st.sampled_from(["co-author", "well-known", "pre-existing"]))
def test_gold_lint_warns_on_divide_and_minus_plus_but_not_hyphen(op, hyphen_word):
    """`w_order_math_edge` warns on unbalanced parentheses around `÷` or `∓` (fixed drift in
    `GOLD_MATH_OPERATORS`) and does not warn on a plain ASCII hyphen inside a word. [M957]
    Why it matters for a score: `GOLD_MATH_OPERATORS` keeps its real role (excluding ASCII `-` for prose
    hyphens) without accidentally omitting `÷` or `∓`."""
    t_math = ut_tests.Test(
        id="t_math",
        page_id="p1",
        test_type="order",
        output_type="html",
        derivation="human_authored",
        tags=(),
        args={"before": {"text": f"(a {op} b", "max_diffs": 0}, "after": {"text": "done", "max_diffs": 0}},
        settings={},
    )
    t_hyph = ut_tests.Test(
        id="t_hyph",
        page_id="p1",
        test_type="order",
        output_type="html",
        derivation="human_authored",
        tags=(),
        args={
            "before": {"text": f"({hyphen_word}", "max_diffs": 0},
            "after": {"text": "done", "max_diffs": 0},
        },
        settings={},
    )
    assert len(lint.w_order_math_edge(t_math, "s")) == 1
    assert lint.w_order_math_edge(t_hyph, "s") == []


_SCORER_CLASS_CASES = [
    *[("EXPONENT_OPERATORS", c) for c in "+\u2212=<>\u00d7\u00f7\u2264\u2265"],
    *[("MATH_MARK_CHARS", c) for c in "\\^_=<>+\u00b1\u00d7\u00b7\u2212"],
    *[("PLAIN_MATH_OPS", c) for c in "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-"],
    *[("FORMULA_CORE_OPERATORS", c) for c in "=<>\u2264\u2265\u2260\u2248\u00b1\u2213"],
    *[("MULTIPLY_DIVIDE", c) for c in "\u00d7\u00f7"],
]


@relation(
    HOLDS,
    domain="all 45 members across the 5 kept scorer operator classes (EXPONENT_OPERATORS 9, MATH_MARK_CHARS "
    "11, PLAIN_MATH_OPS 14, FORMULA_CORE_OPERATORS 9, MULTIPLY_DIVIDE 2) plus excluded contrast "
    "members",
    pool=None,
)
@pytest.mark.parametrize("cls_name,op", _SCORER_CLASS_CASES, ids=lambda x: f"{x}")
def test_kept_scorer_operator_classes_every_member_matters(cls_name, op):
    """Every member of each of the 5 kept scorer operator classes changes a concrete public-entry verdict or
    check, while excluded contrast members behave oppositely, proving each class has a real distinct
    role. [M958]
    Why it matters for a score: removing any member from any kept operator class flips a verdict."""
    from omni_parse_bench.reading import reader

    if cls_name == "EXPONENT_OPERATORS":
        html = f"<p>a {op} x<sup>2</sup> end</p>"
        assert not passes(text_claims.Present(text_claims.Text(f"a {op} x end", 0)), html)
        assert passes(text_claims.Present(text_claims.Text(f"a {op} x2 end", 0)), html)
        assert passes(text_claims.Present(text_claims.Text("a x end", 0)), "<p>a x<sup>2</sup> end</p>")
    elif cls_name == "MATH_MARK_CHARS":
        samples = {"\\": r"\alpha x", "^": "x^2", "_": "x_1"}
        assert text_claims.plain(samples.get(op, f"a{op}b"))
        assert not text_claims.plain("2024-01")
        assert not text_claims.plain("1/2")
    elif cls_name == "PLAIN_MATH_OPS":
        assert passes(text_claims.Present(text_claims.Text(f"1{op}2", 0)), f"<p>1${op}$2</p>")
        assert not any(t.cls == reader.MATH for t in reader.read(f"<p>1${op}$2</p>").tokens)
        assert any(t.cls == reader.MATH for t in reader.read("<p>$1/2$</p>").tokens)
    elif cls_name == "FORMULA_CORE_OPERATORS":
        assert passes(
            text_claims.Present(text_claims.Text(f"val a {op} b end", 0)),
            f"<p>val $ a {op} b $ end</p>",
        )
    elif cls_name == "MULTIPLY_DIVIDE":
        assert passes(
            text_claims.Present(text_claims.Text(f"val 2 {op} 3 end", 0)),
            f"<p>val $ 2 {op} 3 $ end</p>",
        )
        assert not passes(
            text_claims.Present(text_claims.Text(f"val a {op} b end", 0)),
            f"<p>val $ a {op} b $ end</p>",
        )


@relation(HOLDS, domain="all 15 members of GOLD_MATH_OPERATORS plus excluded ASCII '-'", pool=None)
@pytest.mark.parametrize("op", list("=<>\u2264\u2265\u00b1\u2213\u00d7\u00f7\u2212+/^\u2248\u2260"))
def test_gold_math_operators_every_member_triggers_order_math_edge(op):
    """Every member of `GOLD_MATH_OPERATORS` triggers `w_order_math_edge` in an unbalanced order anchor, while
    plain ASCII `-` (`(co-author`) does not. [M959]
    Why it matters for a score: proves every member of `GOLD_MATH_OPERATORS` has an active role."""
    t = ut_tests.Test(
        id="t_op",
        page_id="p1",
        test_type="order",
        output_type="html",
        derivation="human_authored",
        tags=(),
        args={"before": {"text": f"(a {op} b", "max_diffs": 0}, "after": {"text": "done", "max_diffs": 0}},
        settings={},
    )
    assert len(lint.w_order_math_edge(t, "s")) == 1
    t_dash = ut_tests.Test(
        id="t_dash",
        page_id="p1",
        test_type="order",
        output_type="html",
        derivation="human_authored",
        tags=(),
        args={"before": {"text": "(co-author", "max_diffs": 0}, "after": {"text": "done", "max_diffs": 0}},
        settings={},
    )
    assert lint.w_order_math_edge(t_dash, "s") == []
