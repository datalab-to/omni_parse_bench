"""Relations for Step 2 (ONE fold): M932 (one fold via reading/fold.py), M933 (r_order_containment uses
reader script_class for spaced scripts), M934 (_diffs gated by claim_cost only), M935 (mathread keep_blanks
explicit parameter without ContextVar state)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.math import mathread
from omni_parse_bench.reading import fold
from omni_parse_bench.reading.reader import markmap
from omni_parse_bench.scorers.unit_tests import lint
from omni_parse_bench.scorers.unit_tests import tests as T


# ---------------------------------------------------------------------------------------------------- M932
_FOLD_KEPT = [
    ("wait...", "wait..."),
    ("a --- b", "a --- b"),
    ("x *** y", "x *** y"),
    ("✓ yes", "✓ yes"),
    ("✗ no", "✗ no"),
    ("Name 。。。 5", "name 。。。 5"),
]
_FOLD_LEADERS = [
    ("wait....", "wait"),
    ("Name .... 5", "name 5"),
    ("Name ---- 5", "name 5"),
    ("Name 。。。。 5", "name 5"),
]


@relation(
    HOLDS,
    domain="6 content strings that the deleted second fold misread ('wait...', 'a --- b', 'x *** y', "
    "'✓ yes', '✗ no', 'Name 。。。 5') and 4 weight>=4 leader strings ('wait....', 'Name .... 5', "
    "'Name ---- 5', 'Name 。。。。 5')",
    pool=None,
)
@given(st.sampled_from(_FOLD_KEPT))
def test_one_fold_keeps_three_glyph_content_and_tick_cross_apart_and_folds_weight_four_leaders(pair):
    """The one fold (`reading/fold.py`) keeps three dots/dashes/ideographic stops, mid-line asterisks, and
    distinct tick/cross marks (`✓` vs `✗`), folds weight>=4 leaders (`leaders.MIN_WEIGHT=4`), is idempotent,
    and `marks.fold` routes through `fold.fold_gap`. [M932]
    Why it matters for a score: the deleted `normalize.fold` disagreed with `fold_gap` on all four shapes."""
    raw, want = pair
    got = fold.fold(raw)
    assert got == want
    assert fold.fold(got) == got
    assert markmap.fold_chars(raw) == "".join(
        fold.fold_gap(raw, line_start=False, bullet_start=False).casefold().split()
    )
    for lraw, lwant in _FOLD_LEADERS:
        assert fold.fold(lraw) == lwant


# ---------------------------------------------------------------------------------------------------- M933
_SPACED_SUBSTRING_PAIRS = [
    ("Arabic", "كتب", "مكتبة"),
    ("Hebrew", "ספר", "ספרים"),
    ("Devanagari", "कर", "करना"),
    ("Armenian", "տուն", "տունը"),
    ("Georgian", "სახლი", "სახლის"),
    ("Latin", "cancer", "cancers"),
]
_SPACED_WHOLE_WORD_PAIRS = [
    ("Arabic", "كتب", "قرأ كتب كثيرة"),
    ("Hebrew", "ספר", "קרא ספר חדש"),
    ("Devanagari", "कर", "यह कर दो"),
    ("Armenian", "տուն", "մեր տուն մեծ"),
    ("Georgian", "სახლი", "ჩემი სახლი აქ"),
    ("CJK", "東京", "東京都"),
]


def _order_test(before: str, after: str) -> T.Test:
    return T.test(
        "p1",
        {
            "id": "t1",
            "test_type": "order",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"before": {"text": before, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}},
            "settings": {},
        },
    )


@relation(
    HOLDS,
    domain="6 spaced-script substring pairs (Arabic, Hebrew, Devanagari, Armenian, Georgian, Latin) in "
    "both directions (no hit) and 6 whole-word / unspaced-script containment pairs in both directions "
    "(hit)",
    pool=None,
)
@given(st.sampled_from(_SPACED_SUBSTRING_PAIRS))
def test_order_containment_uses_reader_spaced_script_facts_in_both_directions(pair):
    """`lint.r_order_containment` uses `charscripts.script_class == SPACED`, not a Latin/Greek/Cyrillic list:
    a word inside a longer word in Arabic, Hebrew, Indic, Armenian or Georgian is not a containment hit
    (in either before/after direction), while whole-word containment in those scripts and substring
    containment in unspaced scripts (CJK) are hits. [M933]
    Why it matters for a score: hard-coding Latin/Greek/Cyrillic flagged valid non-Latin order tests."""
    _script, short, longer = pair
    assert lint.r_order_containment(_order_test(short, longer), "s") == []
    assert lint.r_order_containment(_order_test(longer, short), "s") == []
    for _sc, inner, outer in _SPACED_WHOLE_WORD_PAIRS:
        assert lint.r_order_containment(_order_test(inner, outer), "s") != []
        assert lint.r_order_containment(_order_test(outer, inner), "s") != []


# ---------------------------------------------------------------------------------------------------- M934
def _present_spec(text: str, max_diffs: int) -> dict:
    return {
        "id": "t1",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": max_diffs}},
        "settings": {},
    }


@relation(
    HOLDS,
    domain="present claims across 3-dot ellipsis ('...', cost 3), 4-dot leader ('....', cost 0), 3-letter "
    "word ('abc', cost 3), and digit-protected claim ('42', cost None) at valid and invalid max_diffs",
    pool=None,
)
@given(
    st.sampled_from(
        [
            ("...", 0, True),
            ("...", 2, True),
            ("...", 3, False),
            ("....", 0, False),
            ("abc", 2, True),
            ("abc", 3, False),
            ("42", 0, True),
            ("42", 2, True),
        ]
    )
)
def test_diffs_loader_gate_uses_claim_cost_only(case):
    """`tests._diffs` gates `max_diffs` by `chain.claim_cost` only: a claim with `claim_cost == 0` (`....`)
    or `max_diffs >= claim_cost` is refused, while `max_diffs < claim_cost` (including `'...'` whose cost is 3
    under P16) and digit-protected claims (`claim_cost is None`) load. [M934]
    Why it matters for a score: gating with both a second fold's length and `claim_cost` rejected valid
    claims like `'...'` and disagreed with the chain."""
    text, d, ok = case
    if ok:
        assert T.test("p1", _present_spec(text, d)).test_type == "present"
    else:
        with pytest.raises(ValueError):
            T.test("p1", _present_spec(text, d))


# ---------------------------------------------------------------------------------------------------- M935
@relation(
    HOLDS,
    domain="LaTeX math spans with internal blanks read with keep_blanks=True and keep_blanks=False in "
    "alternating order",
    pool=None,
)
@given(st.sampled_from([r"$\mathrm{A} \mathrm{B}$", r"$x \ge 0$", r"$a \times b$"]))
def test_mathread_keep_blanks_is_explicit_and_stateless(src):
    """`mathread.reading` threads `keep_blanks` as an explicit parameter (no `ContextVar`): reading with
    `keep_blanks=True` and `keep_blanks=False` in either order preserves blanks only when requested, never
    leaks state between calls, and `mathread.math_to_text` is the single LaTeX-to-text entry point. [M935]
    Why it matters for a score: the ContextVar split math-to-text across two modules and risked
    state leaks."""
    a1 = mathread.reading(src, keep_blanks=False)
    b1 = mathread.reading(src, keep_blanks=True)
    a2 = mathread.reading(src, keep_blanks=False)
    b2 = mathread.reading(src, keep_blanks=True)
    assert a1 != b1 and a1 == a2 and b1 == b2
    assert mathread.math_to_text(src, keep_blanks=False) == a1
    assert mathread.math_to_text(src, keep_blanks=True) == b1
