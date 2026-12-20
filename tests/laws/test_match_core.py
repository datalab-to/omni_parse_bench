"""Core `match` propositions: purity, work bounds, OSA swaps, budgets, levels, word edges, and wraps
(`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import itertools
import re
import sys

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from omni_parse_bench import chain, work
from omni_parse_bench.chain import cost, equiv
from omni_parse_bench.reading import classes, ucd, views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    ops,
    schema,
    text_claims,
)

from .conftest import selected_hypothesis_profile, witness_check, witness_note
from .registry import (
    CountingScorer,
    check_witness,
    esc,
    load_examples_json,
    mismatch,
    mk_test,
    run_examples,
    run_law,
)

EQUIVALENT_FOLD_EXAMPLES = load_examples_json("equivalent_folds.json")

TRANSPOSITION_EXAMPLES = load_examples_json("transpositions.json")

WORD_EDGE_EXAMPLES = load_examples_json("word_edges.json")

ONE_EDIT_EXAMPLES = load_examples_json("one_edit_breaks_exact.json")

LARGER_BUDGET_EXAMPLES = load_examples_json("larger_budget.json")

def _prose_page(n: int) -> str:
    return "<p>" + " ".join(f"w{i}" for i in range(n)) + "</p>"

def _maths_page(n: int) -> str:
    return "<p>$" + " + ".join(f"x_{{{i}}}^{{2}}" for i in range(n)) + "$</p>"

def _table_page(n: int) -> str:
    return "<table>" + "".join(f"<tr><td>w{i}</td><td>v{i}</td></tr>" for i in range(n)) + "</table>"

def _words(n: int, seed: int) -> str:
    """`n` characters of lower-case words, the same each time."""
    import random

    rnd = random.Random(seed)
    out: list[str] = []
    while sum(len(w) + 1 for w in out) < n:
        out.append("".join(rnd.choice("abcdefghijklmnop") for _ in range(rnd.randint(3, 8))))
    return " ".join(out)[:n]

BUDGETED_SIZES = (200, 228, 285, 320, 480)

WORK_EXAMPLES = {
    "doubling_prose_256_512_1024": {
        "claim": mk_test("ex_work", "present", {"content": {"text": "Alpha Beta", "max_diffs": 0}}),
        "sizes": (256, 512, 1024),
        "page": _prose_page,
        "forced_bound": True,
    },
    "doubling_maths_256_512_1024": {
        "claim": mk_test("ex_work_m", "present", {"content": {"latex": "x_{3}^{2} + x_{4}^{2}"}}),
        "sizes": (256, 512, 1024),
        "page": _maths_page,
    },
    "doubling_table_256_512_1024": {
        "claim": mk_test("ex_work_t", "present", {"content": {"text": "Alpha Beta", "max_diffs": 0}}),
        "sizes": (256, 512, 1024),
        "page": _table_page,
    },
    **{
        f"budgeted_absent_{size}_{page}": {
            "claim": mk_test(
                "ex_work_b", "absent", {"content": {"text": _words(size, size), "max_diffs": 0}}
            ),
            "text": _words(size, size),
            "page": page,
        }
        for size in BUDGETED_SIZES
        for page in ("same", "one_deleted", "one_changed", "unrelated")
    },
}

def _class_positions(text: str) -> list[int]:
    """All ASCII alnum positions for len <= 60; class-boundary positions beyond."""
    if len(text) <= 60:
        return [i for i, c in enumerate(text) if c.isascii() and c.isalnum()]
    out = []
    prev_cls = ""
    for i, c in enumerate(text):
        cls = "D" if c.isdigit() else ("L" if c.isalpha() else "O")
        if c.isascii() and c.isalnum() and (cls != prev_cls or i == len(text) - 1):
            out.append(i)
        prev_cls = cls
    return out

def test_ci_always_uses_full_hypothesis_profile():
    """Under CI=1, the active Hypothesis profile is always `ci` (300 examples), never `dev`."""
    assert selected_hypothesis_profile({"CI": "1"}) == "ci"
    assert selected_hypothesis_profile({"CI": "1", "OPB_LAWS_FAST": "1"}) == "ci"
    assert selected_hypothesis_profile({"CI": "1", "HYPOTHESIS_PROFILE": "dev"}) == "ci"
    assert selected_hypothesis_profile({}) == "ci"
    assert selected_hypothesis_profile({"OPB_LAWS_FAST": "1"}) == "dev"

def _clear_scorer_caches():
    """Empty every functools cache of the scorer package: a verdict may not depend on what was cached."""
    for name, module in list(sys.modules.items()):
        if name.startswith("omni_parse_bench") and module is not None:
            for obj in list(vars(module).values()):
                if callable(getattr(obj, "cache_clear", None)):
                    obj.cache_clear()


def test_an_anchor_matches_when_its_text_is_equal_after_folding():
    """An anchor matches a cell if and only if substituting the two costs zero after folding."""
    rules = chain.RULES
    gold_cells = chain.cells(chain.tokens_of_gold("ISTANBUL ıstanbul area 10m2 ma"), chain.WORDS, gold=True)
    out_cells = chain.cells(
        chain.tokens_of_output("<p>ıstanbul ISTANBUL area 10m² MA Smith<sup>a</sup></p>"),
        chain.WORDS,
        gold=False,
    )
    for g in gold_cells:
        for o in out_cells:
            with witness_check(locals()):
                assert cost.anchor_equal(g, o, rules) is (cost.sub(g, o, rules) == 0)
            with witness_check(locals()):
                assert cost.sub(cost.cost_key(g), cost.cost_key(o), rules) == cost.sub(g, o, rules)

def test_work_stays_within_the_bound():
    """Work stays within the bound on doubling and breaches yield an explicit bounded outcome."""

    def check(name, case, sc: CountingScorer):
        if "text" in case:
            # the bound holds at every budget k, not only k = 0: states <= 16 (m + 1) (n + 1) on the claim's
            # own cells; a breach would be the "bounded" reason beside the verdict, never a changed verdict
            x = case["text"]
            shown = {
                "same": x,
                "one_deleted": x[:5] + x[6:],
                "one_changed": x[:5] + "Z" + x[6:],
                "unrelated": "Some other text, unrelated.",
            }[case["page"]]
            work.reset()
            passed, why = sc.verdict({"html": f"<p>{esc(shown)}</p>"}, case["claim"])
            states = work.snapshot().get("search_states", 0)
            bound = work.BOUNDS["states_per_cell_pair"] * (len(x) + 1) * (len(x) + 1)
            if states > bound or "bounded" in why:
                return mismatch(
                    f"{len(x)} cells, {case['page']}",
                    f"<= {bound} states",
                    f"{states} states ({why!r})",
                    "the search of an absent text at its budget k passed the work bound",
                )
            if passed != (case["page"] == "unrelated"):
                return mismatch(case["page"], "the verdict of the text", f"pass={passed}", "wrong verdict")
            return None
        series = []
        for n in case["sizes"]:
            work.reset()
            sc.verdict({"html": case["page"](n)}, case["claim"])
            series.append(work.snapshot())
        for counter in sorted({c for snap in series for c in snap}):
            counts = [snap.get(counter, 0) for snap in series]
            if counts[1] > 0 and counts[2] > 4 * max(counts[1], 100):
                return mismatch(
                    f"{counter} at N={case['sizes']}",
                    "<= 4x growth",
                    str(counts),
                    "work grew more than four times on doubling",
                )
        if not case.get("forced_bound"):
            return None
        with work.enforcing(False):
            if work.check_search(10, 10, 10**9) is not True:
                return mismatch("10^9 states", "flagged", "unflagged", "work.check_search missed 10^9 states")
            work.BREACHES.clear()
            # End-to-end behavioural check: with a forced tiny work bound, scoring a real page must not
            # drop the page, keep the verdict it computes and add the reason 'bounded' to it.
            real_page = "<p>Alpha Beta " + " ".join(f"word{i}" for i in range(64)) + "</p>"
            expected = scorer.score({"html": real_page}, [case["claim"]], enforce_work=False)
            saved_bounds = dict(work.BOUNDS)
            work.BOUNDS.update(
                diff_cells_per_char=0, diff_cells_floor=0, emit_runs_per_char=0, states_per_cell_pair=0
            )
            try:
                verdicts = scorer.score({"html": real_page}, [case["claim"]], enforce_work=False)
            finally:
                work.BOUNDS.clear()
                work.BOUNDS.update(saved_bounds)
        if len(verdicts) != 1:
            return mismatch(
                real_page[:40],
                "1 verdict (page not dropped)",
                f"{len(verdicts)} verdicts",
                "page was dropped",
            )
        v = verdicts[0]
        why = (getattr(v, "why", None) or "").lower()
        if v.result != expected[0].result or "bounded" not in why:
            return mismatch(
                real_page[:40],
                f"{expected[0].result} with a 'bounded' reason",
                f"{v.result} ({why!r})",
                "forced tiny work bound changed the verdict or did not add the 'bounded' reason",
            )
        return None

    run_examples(
        law_name="work_stays_within_the_bound",
        statement="Work stays within the bound on doubling and breaches yield an explicit bounded outcome.",
        home="match",
        cost_contract="O(log N)·V (3 calls)",
        examples=WORK_EXAMPLES,
        check=check,
    )

def _editable_positions(txt: str) -> list[int]:
    in_bracket = {idx for m in re.finditer(r"\[\d+\]", txt) for idx in range(m.start(), m.end())}
    return [i for i in _class_positions(txt) if i not in in_bracket]

def test_one_edit_outside_the_fold_breaks_an_exact_match():
    """At edit budget zero, replacing an editable character outside every fold class breaks a single match."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        for i in _editable_positions(txt):
            c = txt[i]
            rep = (
                next(x for x in ("7", "3") if x != c)
                if c.isdigit()
                else next(x for x in "qxjz" if x != c.lower())
            )
            html = f"<p>{esc(txt[:i] + rep + txt[i + 1 :])}</p>"
            if sc.verdict({"html": html}, t)[0]:
                witness_note(
                    mismatch(html, "fail", "pass", f"k=0 matched after replacing pos {i} ({c!r}->{rep!r})"),
                    locals(),
                )
        return None

    run_law(
        law_name="one_edit_outside_the_fold_breaks_an_exact_match",
        statement="At budget zero, replacing an editable character outside the fold breaks a single match.",
        home="match",
        cost_contract="O(m·|A|)·V (all pos for m<=60, class boundaries beyond)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.k == 0
            and p.claim_text is not None
            and "$" not in p.claim_text
            and bool(_editable_positions(p.claim_text))
        ),
        check=check,
    )
    run_examples(
        law_name="one_edit_outside_the_fold_breaks_an_exact_match",
        statement="At budget zero, replacing an editable character outside the fold breaks a single match.",
        home="match",
        cost_contract=f"O(1)·V ({len(ONE_EDIT_EXAMPLES)} witnesses)",
        examples=ONE_EDIT_EXAMPLES,
        check=check_witness,
    )

def _swappable_word(txt: str) -> tuple[re.Match[str], int] | None:
    m = re.search(r"\b([A-Za-z]{4,})\b", txt)
    if not m:
        return None
    w = m.group(1)
    idx = next((i for i in range(len(w) - 1) if w[i].lower() != w[i + 1].lower()), None)
    return None if idx is None else (m, idx)

def test_adjacent_character_swap_costs_one_edit():
    """Proposition: An edit costs one on an editable cell. Swapping two adjacent editable letters costs one
    OSA edit (fails at k=0, passes at k=1)."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        found = _swappable_word(txt)
        assert found is not None
        m, idx = found
        w = m.group(1)
        swapped_w = w[:idx] + w[idx + 1] + w[idx] + w[idx + 2 :]
        html = f"<p>{esc(txt[: m.start()] + swapped_w + txt[m.end() :])}</p>"
        t0 = mk_test(f"{t.id}_k0", "present", {"content": {"text": txt, "max_diffs": 0}})
        t1 = mk_test(f"{t.id}_k1", "present", {"content": {"text": txt, "max_diffs": 1}})
        v0, _ = sc.verdict({"html": html}, t0)
        v1, why1 = sc.verdict({"html": html}, t1)
        if v0:
            return mismatch(html, "fail", "pass", f"adjacent swap {w!r}->{swapped_w!r} passed at k=0")
        if not v1:
            return mismatch(html, "pass", "fail", why1 or f"adjacent swap {w!r}->{swapped_w!r} failed at k=1")
        return None

    run_law(
        law_name="adjacent_character_swap_costs_one_edit",
        statement="Swapping two adjacent editable letters costs one OSA edit.",
        home="match",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.point == "Words"
            and p.claim_text is not None
            and _swappable_word(p.claim_text) is not None
        ),
        check=check,
    )
    run_examples(
        law_name="adjacent_character_swap_costs_one_edit__examples",
        statement="Swapping two adjacent editable letters costs one OSA edit.",
        home="match",
        cost_contract=f"O(1)·V ({len(TRANSPOSITION_EXAMPLES)} witnesses)",
        examples=TRANSPOSITION_EXAMPLES,
        check=check_witness,
    )

@pytest.mark.parametrize(
    "claim,page,case,k0,k1",
    [
        ("ab", "Ab", False, True, True),  # a case change costs nothing at folded
        ("ab", "Ab", True, False, True),  # and one at cased
        ("ab", "ab ab", False, True, True),
        ("ab", "aab ab", False, True, True),  # the second ab is still an exact window: the side condition
        ("ab", "aab", False, False, True),  # with no other window the edit costs one
    ],
)
def test_the_distance_of_one_edit_is_one_where_the_edit_changes_the_compared_form(claim, page, case, k0, k1):
    """Proposition: An edit costs one on an editable cell (the case change; the side condition of the verdict
    corollary)."""
    for k, found in ((0, k0), (1, k1)):
        got = text_claims.present(
            schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
        )[0]
        with witness_check(locals()):
            assert got is found, (claim, page, case, k, got, found)

@given(
    st.sampled_from(["harbor", "meadow", "lantern", "kestrel", "saffron", "juniper", "cobalt"]),
    st.sampled_from(["substitute", "delete", "insert"]),
    st.sampled_from(["Words", "Cased"]),
)
def test_an_edit_to_an_editable_cell_costs_one_edit(word, edit_kind, point):
    """One character substituted, deleted, or inserted inside a word costs one edit (fail k=0, pass k=1)."""
    mid = len(word) // 2
    if edit_kind == "substitute":
        rep = "z" if word[mid] != "z" else "q"
        mut = word[:mid] + rep + word[mid + 1 :]
    elif edit_kind == "delete":
        mut = word[:mid] + word[mid + 1 :]
    else:
        mut = word[:mid] + "z" + word[mid:]
    exact = point == "Cased"
    assert text_claims.present(
        schema.Present(schema.Text(word, 0, exact_case=exact)), views.html(f"<p>{word}</p>")
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Text(word, 0, exact_case=exact)), views.html(f"<p>{mut}</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(word, 1, exact_case=exact)), views.html(f"<p>{mut}</p>")
    )[0]

def test_gluing_a_letter_to_a_word_edge_breaks_an_exact_match():
    """Every window starts and ends at token edges, so gluing a letter onto a word edge breaks k=0."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        glued = f"<p>z{esc(txt)}</p>"
        if sc.verdict({"html": glued}, t)[0]:
            return mismatch(glued, "fail", "pass", "k=0 matched inside a glued word boundary")
        return None

    run_law(
        law_name="gluing_a_letter_to_a_word_edge_breaks_an_exact_match",
        statement=(
            "Every window starts and ends at token edges, so gluing a letter onto a word edge breaks k=0."
        ),
        home="match",
        cost_contract="O(1)·V (1 call)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.k == 0
            and bool(p.claim_text)
            and p.claim_text[0].isascii()
            and p.claim_text[0].isalpha()
        ),
        check=check,
    )
    run_examples(
        law_name="gluing_a_letter_to_a_word_edge_breaks_an_exact_match__examples",
        statement=(
            "Every window starts and ends at token edges, so gluing a letter onto a word edge breaks k=0."
        ),
        home="match",
        cost_contract=f"O(1)·V ({len(WORD_EDGE_EXAMPLES)} witnesses)",
        examples=WORD_EDGE_EXAMPLES,
        check=check_witness,
    )

_EQ_PUNCT_CLASS = [["·", "."]]

_EQ_PUNCT_WORDS = st.sampled_from(
    ["doit", "tenir", "pour", "temps", "perdu", "Et", "dit", "il", "mesmes", "Saint", "dce", "meffait"]
)

_EQ_PUNCT_SENTS = st.lists(_EQ_PUNCT_WORDS, min_size=3, max_size=6)

_EQ_PUNCT_POS = st.lists(st.booleans(), min_size=6, max_size=6)

def _punct_text(words: list[str], marks: list[bool], mark: str, spaced: bool = True) -> str:
    out = []
    for i, w in enumerate(words):
        glued = i < len(words) - 1 and marks[i]
        out.append(w + ("" if not glued else f" {mark}" if spaced else mark))
    return " ".join(out)

def _run_punct(gold_text: str, page_text: str, declared: bool) -> bool:
    test = schema.Present(schema.Text(gold_text, 0))
    with equiv.using(equiv.of(_EQ_PUNCT_CLASS) if declared else None):
        return text_claims.present(test, views.html(f"<p>{page_text}</p>"))[0]

@given(
    _EQ_PUNCT_SENTS, _EQ_PUNCT_POS, st.booleans(), st.sampled_from(["·", "."]), st.sampled_from(["·", "."])
)
def test_a_declared_punctuation_class_reads_the_marks_alike(words, marks, spaced, in_gold, in_page):
    """A declared punctuation equivalence class reads its member marks alike in either direction."""
    own = _punct_text(words, marks, in_gold, spaced)
    swapped = _punct_text(words, marks, in_page, spaced)
    assert _run_punct(own, own, True)
    assert _run_punct(own, swapped, True), (own, swapped)
    assert not _run_punct(own, swapped.replace(words[0], words[0] + "x", 1), True)

@given(_EQ_PUNCT_SENTS, _EQ_PUNCT_POS, st.booleans(), st.sampled_from([("·", "."), (".", "·")]))
def test_without_the_declaration_the_two_marks_stay_apart(words, marks, spaced, pair):
    """Without a punctuation equivalence declaration, distinct marks stay apart."""
    gold_mark, page_mark = pair
    marks = [True, *marks[1:]]
    g, p = _punct_text(words, marks, gold_mark, spaced), _punct_text(words, marks, page_mark, spaced)
    assert _run_punct(g, g, False)
    assert not _run_punct(g, p, False), (g, p)
    assert _run_punct(g, p, True)

@given(_EQ_PUNCT_SENTS, st.integers(0, 4), st.sampled_from(["o", "x", "", " ", ",", ":", ";", "-", "'"]))
def test_the_class_never_lets_the_mark_match_a_letter_or_a_space(words, at, other):
    """A declared punctuation equivalence class never matches a letter, space, nothing, or outside mark."""
    at %= len(words) - 1
    head, tail = " ".join(words[: at + 1]), " ".join(words[at + 1 :])
    g = f"{head} · {tail}"
    p = f"{head} {other} {tail}" if other else f"{head} {tail}"
    assert _run_punct(g, f"{head} . {tail}", True)
    assert not _run_punct(g, p, True), (g, p)

_BLANK_CLAIMS = [" ", "   ", "\u00a0", "\u2003", "\n", " \u00a0 "]

_BLANK_PAGES = [
    "<p>a b</p>",
    "<p> </p>",
    "<p>a</p><p>b</p>",
    "<table><tr><td>a</td><td></td></tr></table>",
    "<p></p>",
]

@pytest.mark.parametrize("budget", [0, 1, 2])
@pytest.mark.parametrize("claim", _BLANK_CLAIMS)
def test_a_match_covers_at_least_one_content_cell(claim, budget):
    """Proposition: A match covers at least one content cell (a window of blanks and edges alone never
    matches, at any budget, on any page)."""
    for page in _BLANK_PAGES:
        got = text_claims.present(schema.Present(schema.Text(claim, budget)), views.html(page))[0]
        with witness_check(locals()):
            assert not got, (claim, budget, page)

_IMAGE_SPANS = [
    ("alpha beta", "<p>alpha<img src='x.png'>beta</p>"),
    ("alpha beta", "<p>alpha <img src='x.png'> beta</p>"),
    ("alphabeta", "<p>alpha<img src='x.png'>beta</p>"),
    ("12", "<p>1<img src='x.png'>2</p>"),
    ("alpha beta", "<p>alpha<img src='x.png' alt='pic'>beta</p>"),
]

_IMAGE_BESIDE = [
    ("alpha", "<p>alpha<img src='x.png'>beta</p>"),
    ("beta", "<p>alpha<img src='x.png'>beta</p>"),
    ("beta gamma", "<p>alpha<img src='x.png'>beta gamma</p>"),
    ("alpha beta", "<p>alpha beta<img src='x.png'>gamma</p>"),
]

@pytest.mark.parametrize("budget", [0, 1])
@pytest.mark.parametrize("claim,page", _IMAGE_SPANS)
def test_no_text_span_crosses_an_image(claim, page, budget):
    """Proposition: An image is a floating element: no text span crosses it (a claim spanning an inline image
    fails at every budget, one beside it passes)."""
    got = text_claims.present(schema.Present(schema.Text(claim, budget)), views.html(page))[0]
    with witness_check(locals()):
        assert not got, (claim, page, budget)

@pytest.mark.parametrize("budget", [0, 1])
@pytest.mark.parametrize("claim,page", _IMAGE_BESIDE)
def test_a_span_beside_an_image_is_found(claim, page, budget):
    """Proposition: An image is a floating element: no text span crosses it (a claim spanning an inline image
    fails at every budget, one beside it passes)."""
    got = text_claims.present(schema.Present(schema.Text(claim, budget)), views.html(page))[0]
    with witness_check(locals()):
        assert got, (claim, page, budget)

def test_region_text_present_witnesses():
    """Re-expressed present.text witnesses from retired region/verbatim tests."""
    for name, ex in EQUIVALENT_FOLD_EXAMPLES.items():
        if not name.startswith("region text ("):
            continue
        claim = schema.Present(
            schema.Text(ex["claim"], ex["k"], exact_case=(ex["point"] == "Cased"))
        )
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(ex["html"]))[0] is ex["expect"], name

def test_a_failed_text_claim_names_its_text_and_budget():
    """Proposition: Verdict is pure (from test_verbatim_reading.py — failure reason names text and budget)."""
    for text in ("Total due", "Account number", "Date of birth", "Place of birth"):
        for md in (0, 1):
            ok, why = text_claims.found(
                schema.Text(text, md), views.html("<p>Nothing relevant here</p>")
            )
            with witness_check(locals()):
                assert not ok and repr(text) in why and f"not found within {md} edits" in why, (text, md, why)

def test_larger_edit_budget_never_loses_a_match():
    """Proposition: Looser levels and larger budgets never lose a match.
    Edit budget works at every level (including cased with k>0) and raising k never loses a match."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        idx = next(i for i, c in enumerate(txt) if c.isascii() and c.isalpha())
        rep = next(x for x in "qxjz" if x != txt[idx].lower())
        page = f"<p>{esc(txt[:idx] + rep + txt[idx + 1 :])}</p>"
        k = p.k
        if p.preset == "absent":
            t_hi = mk_test(f"{t.id}_k1", "absent", {"content": {"text": txt, "max_diffs": k + 1}})
            v_lo, _ = sc.verdict({"html": page}, t)
            v_hi, _ = sc.verdict({"html": page}, t_hi)
            if v_hi and not v_lo:
                return mismatch(page, "fail", "pass", f"absent passed at k={k + 1} after failing at k={k}")
        else:
            content_hi: dict[str, object] = {"text": txt, "max_diffs": k + 1}
            if p.point == "Cased":
                content_hi["exact_case"] = True
            try:
                t_hi = mk_test(f"{t.id}_k1", "present", {"content": content_hi})
            except ValueError as exc:
                return mismatch(
                    page, "valid Cased test with k>0", f"ValueError({exc})", "budget must work at Cased"
                )
            v_lo, _ = sc.verdict({"html": page}, t)
            v_hi, why = sc.verdict({"html": page}, t_hi)
            if v_lo and not v_hi:
                return mismatch(
                    page, "pass", "fail", why or f"present failed at k={k + 1} after passing at k={k}"
                )
        return None

    run_law(
        law_name="larger_edit_budget_never_loses_a_match",
        statement="Raising the edit budget never loses a positive match at Cased or Words.",
        home="match",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.claim_text is not None
            and any(c.isascii() and c.isalpha() for c in p.claim_text)
        ),
        check=check,
    )
    run_examples(
        law_name="larger_edit_budget_never_loses_a_match",
        statement="Raising the edit budget never loses a positive match at Cased or Words.",
        home="match",
        cost_contract=f"O(1)·V ({len(LARGER_BUDGET_EXAMPLES)} witnesses)",
        examples=LARGER_BUDGET_EXAMPLES,
        check=check_witness,
    )

def test_looser_match_levels_keep_every_match():
    """Every window found at a stricter match level is also found at every looser level."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        t_cased = mk_test(
            f"{t.id}_c", "present", {"content": {"text": txt, "max_diffs": 0, "exact_case": True}}
        )
        t_words = mk_test(
            f"{t.id}_w", "present", {"content": {"text": txt, "max_diffs": 0, "exact_case": False}}
        )
        for page in (f"<p>{esc(txt)}</p>", f"<p>{esc(txt.swapcase())}</p>"):
            vc, _ = sc.verdict({"html": page}, t_cased)
            vw, why = sc.verdict({"html": page}, t_words)
            if vc and not vw:
                witness_note(
                    mismatch(page, "pass", "fail", why or "Cased passed but looser point Words failed"),
                    locals(),
                )
        return None

    run_law(
        law_name="looser_reading_points_keep_every_match",
        statement="Every window found at a stricter reading point is also found at every looser point.",
        home="match",
        cost_contract="O(1)·V (4 calls)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.k == 0
            and p.claim_text is not None
            and any(
                c not in classes.ENCLOSED_LETTERS and ucd.lower(c) != ucd.upper(c)
                for c in chain.fold_text(p.claim_text, chain.CASED)
            )
        ),
        check=check,
    )

@pytest.mark.parametrize(
    "claim,page,found",
    [
        (r"$x_2^3$", r"$x^3_2$", True),  # a stack of scripts is drawn together: unordered
        (r"$x_a^b$", r"$x^b_a$", True),
        (r"$\sum_i^n$", r"$\sum^n_i$", True),
        ("ab", "ba", False),  # side by side: the drawn order stays
        (r"$x_a y_b$", r"$y_b x_a$", False),
        (r"$a b$", r"$b a$", False),
        # marks at different positions commute; marks at one position stack in their drawn order
        ("x\u0323\u0301", "x\u0301\u0323", True),  # below + above
        (r"$\hat{\underline{x}}$", r"$\underline{\hat{x}}$", True),
        ("x\u0301\u0302", "x\u0302\u0301", False),  # both above: stacked in order
        (r"$\hat{\bar{x}}$", r"$\bar{\hat{x}}$", False),
    ],
)
def test_the_reader_imposes_no_order_the_drawing_lacks(claim, page, found):
    """Proposition: The reader imposes no order the drawing lacks."""
    html = page if page.startswith("<") else f"<p>{page}</p>"
    kind = schema.Latex(claim[1:-1]) if claim.startswith("$") else schema.Text(claim, 0)
    test = schema.Present(kind)
    with witness_check(locals()):
        assert text_claims.present(test, views.html(html))[0] is found

def _found_at(claim, page, k, point):
    test = schema.Present(schema.Text(claim, k, exact_case=point == "Cased"))
    return text_claims.present(test, views.html(f"<p>{page}</p>"))[0]

@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "claim,page", [("gaς7", "kgaς7"), ("ß", "x"), ("kg5", "kg5"), ("5kg", "5 kg"), ("ss", "ß")]
)
def test_a_cell_kept_exact_only_stops_new_equalities_never_removes_one(claim, page, k):
    """Proposition: Looser levels and larger budgets never lose a match (two cells equal at a level are
    equal at every looser level). RED today: `gaς7` on `kgaς7` and `ß` on `x` pass at `cased` and not at
    `folded`."""
    cased = _found_at(claim, page, k, "Cased")
    words = _found_at(claim, page, k, "Words")
    with witness_check(locals()):
        assert words or not cased, (claim, page, k, cased, words)

_BREAK_BLANK_ROWS = [
    # (gold, page, k, found): a `<br>` within a block is a blank, and a unit binds across a blank
    ("7 a", "<p>7<br>a</p>", 0, True),
    ("7 kg", "<p>7<br>kg</p>", 0, True),
    ("12 mg", "<p>12<br>mg</p>", 0, True),
    ("7 a", "<p>7</p><p>a</p>", 0, False),
    ("7 a", "<p>7<br>b</p>", 0, False),
    ("7a", "<p>7<br>a</p>", 0, False),
    ("7a", "<p>7<br>a</p>", 1, True),
    ("7 a", "<p>7 a</p>", 0, True),
    ("a b", "<p>a<br>b</p>", 0, True),
    # and a blank is no letter either way: `aaa` takes two edits in `a a` and in `a<br>a`
    ("aaa", "<p>a a</p>", 1, False),
    ("aaa", "<p>a a</p>", 2, True),
    ("aaa", "<p>a<br>a</p>", 1, False),
    ("aaa", "<p>a<br>a</p>", 2, True),
]

@pytest.mark.parametrize(("gold", "page", "k", "found"), _BREAK_BLANK_ROWS)
def test_a_line_break_reads_as_a_blank_beside_a_number_and_in_the_edit_cost(gold, page, k, found):
    """Proposition: A line break within a block reads as a blank (chain.md `break_free`; a blank for any other
    character costs two), and a unit binds across a blank: a number and its unit are one reading across a
    `<br>` as across a space, and a break is no cheaper than a blank to turn into a letter."""
    with witness_check(locals()):
        got = text_claims.present(schema.Present(schema.Text(gold, k)), views.html(page))[0]
        assert got is found, (gold, page, k, got)

_WRAP_HALVES = [
    ("mod", "ule"),
    ("hypo", "reactivity"),
    ("self", "aware"),
    ("devel", "oper"),
    ("neuro", "plastic"),
    ("photo", "synthesis"),
]

def _wrap_content(parts: list[tuple[str, str]]) -> str:
    return " ".join(f"a {a}-\n{b}" for a, b in parts) + " end of it"

def _wrap_forms(parts: list[tuple[str, str]]) -> list[str]:
    return [
        " ".join(f"a {a}{'' if j else '-'}{b}" for (a, b), j in zip(parts, joined, strict=True))
        + " end of it"
        for joined in itertools.product((False, True), repeat=len(parts))
    ]

@given(st.lists(st.sampled_from(_WRAP_HALVES), min_size=1, max_size=3, unique=True))
def test_each_line_end_hyphen_is_kept_or_joined_on_its_own(parts):
    """Proposition: Same rendering, same verdict (from test_verbatim_wraps.py, re-expressed at cased)."""
    claim = schema.Present(schema.Text(_wrap_content(parts), 0, exact_case=True))
    assert text_claims.present(claim, views.html(f"<p>Begin {_wrap_forms(parts)[0]} Finish</p>"))[0]
    for text in _wrap_forms(parts):
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(f"<p>Begin {text} Finish</p>"))[0], text

@given(st.lists(st.sampled_from(_WRAP_HALVES), min_size=1, max_size=3, unique=True), st.integers(0, 3))
def test_a_wrap_read_as_a_space_or_another_hyphen_still_fails(parts, which):
    """Proposition: Same rendering, same verdict (from test_verbatim_wraps.py, re-expressed at cased)."""
    which %= len(parts)
    claim = schema.Present(schema.Text(_wrap_content(parts) + " re-sign it", 0, exact_case=True))
    for text in _wrap_forms(parts):
        a, b = parts[which]
        spaced = (
            text.replace(f"{a}-{b}", f"{a} {b}")
            if f"{a}-{b}" in text
            else text.replace(f"{a}{b}", f"{a} {b}")
        )
        with witness_check(locals()):
            v = views.html(f"<p>Begin {spaced} re-sign it Finish</p>")
            assert not text_claims.present(claim, v)[0], spaced
        with witness_check(locals()):
            v = views.html(f"<p>Begin {text} resign it Finish</p>")
            assert not text_claims.present(claim, v)[0], text
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(f"<p>Begin {text} re-sign it Finish</p>"))[0], text

@pytest.mark.parametrize(
    "claim,page,classes,found",
    [
        ("kg\u00b7m", "kg\u22c5m", [["\u00b7", "\u22c5"]], True),
        ("kg\u22c5m", "kg\u00b7m", [["\u00b7", "\u22c5"]], True),
        ("kg\u00b7m", "kg\u22c5m", [], False),
        ("a\u00b7b", "$a\\cdot b$", [["\u00b7", "\u22c5"]], True),
        ("a\u00b7b", "$a\\cdot b$", [], False),
        ("a\u22c5b", "$a\\cdot b$", [["\u00b7", "\u22c5"]], True),
        ("kg\u00b7m", "kg.m", [["\u00b7", "\u22c5"]], False),  # a look-alike class never makes a dot a stop
        ("kg\u00b7m", "kgam", [["\u00b7", "\u22c5"]], False),  # nor a letter
    ],
)
def test_a_class_of_look_alike_marks_equates_cells_of_one_role_and_only_when_declared(
    claim, page, classes, found
):
    """Proposition: A test's own identifications only add matches and its separations only remove them (a
    class of look-alike marks equates two cells of the same role, in both directions, and only on the
    test that declares it)."""
    args = {"content": {"text": claim, "max_diffs": 0}}
    if classes:
        args["equiv"] = classes
    test = mk_test("eq_marks", "present", args)
    got = {v.id: v.result for v in scorer.score({"html": f"<p>{page}</p>"}, [test])}["eq_marks"] == "pass"
    with witness_check(locals()):
        assert got is found, (claim, page, classes, got, found)

_PROP_FRAGMENTS = (
    "Alpha",
    "alpha",
    "ALPHA",
    "café",
    "cafe\u0301",
    "ſtar",
    "İstanbul",
    "x²",
    "x2",
    "a\u00a0b",
    "a b",
    "a--b",
    "a\u2013b",
    "a-b",
    "\u201cq\u201d",
    '"q"',
    "\u2192",
    "\u21d2",
    "->",
    "\u2611",
    "\u2713",
    "\u2612",
    "\u2610",
    "١٢٣",
    "123",
    "1,234.5",
    "1 234.5",
    "10 kg",
    "10kg",
    "ﬁne",
    "fine",
    "ｆｕｌｌ",
    "full",
    "a\u200bb",
    "ab",
    "Cuo\u00b4",
    "Cuo\u0301",
    "a...",
    "a\u2026",
    "x\u00b7y",
    "x.y",
    "I",
    "J",
)

_PROP_MATHS = ("$x_1$", "$xq1$", "$x^2$", "$x2$", "$x_{12}$", "$a_b$", "$ab$", "$x_1^2$")

_PROP_FRAGMENTS = _PROP_FRAGMENTS + _PROP_MATHS

_PROP_PAIR_POOL = _PROP_FRAGMENTS[::3]

_PROP_POINTS = ("Cased", "Words")

def _prop_gold(text):
    return chain.tokens_of_gold(text)

def _prop_page(text):
    return chain.tokens_of_output(f"<p>{esc(text)}</p>")

def _prop_equal(claim, page, point, k=0):
    """Whether the page text as a whole equals the claim text at `point` within `k` edits."""
    return chain.equal(_prop_gold(claim), _prop_page(page), point, k)

def _has_optional_site(text):
    """Whether the reader reads `text`, as a page, with a site a claim may leave out (a superscript mark a
    word carries, a struck run): the page's skippable cells cost a claim nothing to omit and a gold's
    own never are, so equality about such a text is one-sided by design."""
    return any(
        (c.free and c.kind != "s") or c.kind == "m"
        for point in _PROP_POINTS
        for c in chain.cells(_prop_page(text), point, gold=False)
    )

_PROP_SYMMETRIC = tuple(s for s in _PROP_FRAGMENTS if not _has_optional_site(s))

def _has_free_cell(text):
    """Whether the reader reads `text`, as a page, with any cell free to leave out or put in (a blank beside a
    script too): equality through such a text is not transitive at k = 0 by design (`a b` = `$a_b$` =
    `ab`)."""
    return any(c.free for point in _PROP_POINTS for c in chain.cells(_prop_page(text), point, gold=False))

_PROP_CHAINED = tuple(s for s in _PROP_SYMMETRIC if not _has_free_cell(s))


def _text_found(claim, page, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]

@pytest.mark.parametrize(
    "claim,page,k0,k1",
    [
        ("7.", "7 .", True, True),  # the tokens are equal, so the blank before a trailing stop is free
        ("7 .", "7.", True, True),
        ("7.a", "7 .a", True, True),
        ("77", "7-7", False, False),  # a glued run is atomic, separators included
        ("7a", "7.a", False, False),
        ("a7", "a.7", False, False),
        ("7-7", "77", False, False),  # and the separator is no edit to delete either (both directions)
        ("7.a", "7a", False, False),
        ("a.7", "a7", False, False),
        ("7-a", "7a", False, False),
    ],
)
def test_a_trailing_stop_blank_is_free_and_no_edit_makes_or_splits_a_quantity(claim, page, k0, k1):
    """Proposition: A blank is free exactly when removing it leaves the token sequence unchanged (the blank
    before a trailing stop is free); no edit makes or splits a quantity (the rows `77` in `7-7`, `7a` in
    `7.a`, `a7` in `a.7`)."""
    with witness_check(locals()):
        assert _text_found(claim, page, 0, True) is k0
    with witness_check(locals()):
        assert all(_text_found(claim, page, k, True) is k1 for k in (1, 2))

@pytest.mark.parametrize("page", ["abXcd", "a bcd"])
def test_a_blank_is_not_a_letter(page):
    """Proposition: A blank is not a letter (replacing one by the other, or swapping them, is two edits)."""
    for k, found in ((0, False), (1, False), (2, True)):
        got = text_claims.present(
            schema.Present(schema.Text("ab cd", k)), views.html(f"<p>{page}</p>")
        )[0]
        with witness_check(locals()):
            assert got is found, (page, k, got, found)

def test_exact_equality_is_symmetric_and_transitive():
    """At k = 0 two texts equal each other whichever is the claim, and equality chains. Texts the reader reads
    with a skippable cell are one-sided by design and are not in the pool."""
    for point in _PROP_POINTS:
        for k in (0, 1, 2):
            for a in _PROP_SYMMETRIC:
                for b in _PROP_SYMMETRIC:
                    with witness_check(locals()):
                        assert _prop_equal(a, b, point, k) == _prop_equal(b, a, point, k), (
                            f'Proposition "Exact equality is symmetric" broke at {point}, k={k}: claim {a!r} '
                            f"page {b!r} and claim {b!r} page {a!r} disagree"
                        )
        for b in _PROP_CHAINED:
            for a in _PROP_PAIR_POOL:
                if not _prop_equal(a, b, point):
                    continue
                for c in _PROP_PAIR_POOL:
                    if _prop_equal(b, c, point):
                        with witness_check(locals()):
                            assert _prop_equal(a, c, point), (
                                f'Proposition "Exact equality is transitive" broke at {point}: {a!r} = {b!r} '
                                f"and {b!r} = {c!r} but {a!r} != {c!r}"
                            )


_PROP_EQUIV = (("I", "J"), ("u", "v"), ("a", "b"), ("x", "y"))

_PROP_DISTINCT = ("ſ", "İ", "é", "ß")

def _prop_present(identifier, text, equiv_classes=(), distinct=()):
    args = {"content": {"text": text, "max_diffs": 0}}
    if equiv_classes:
        args["equiv"] = [list(c) for c in equiv_classes]
    if distinct:
        args["distinct"] = list(distinct)
    return mk_test(identifier, "present", args)


_PROP_SPLIT_WORDS = (
    "Alpha",
    "beta",
    "café",
    "cafe\u0301",
    "ſtar",
    "İstanbul",
    "ﬁne",
    "Ａbc",
    "x²",
    "ab",
    "a-b",
)

def test_splitting_a_paragraph_at_a_space_keeps_a_match():
    """The same two words in two blocks match wherever they match in one paragraph."""
    for point in _PROP_POINTS:
        for w1 in _PROP_SPLIT_WORDS:
            for w2 in _PROP_SPLIT_WORDS:
                claim = _prop_gold(f"{w1} {w2}")
                one = chain.tokens_of_output(f"<p>{esc(w1)} {esc(w2)}</p>")
                two = chain.tokens_of_output(f"<p>{esc(w1)}</p><p>{esc(w2)}</p>")
                if ops.match(claim, one, point, 0):
                    with witness_check(locals()):
                        assert ops.match(claim, two, point, 0), (
                            f'Proposition "Splitting a paragraph at a space keeps a match" broke at {point}: '
                            f"claim {w1!r} {w2!r} matched one block but not two"
                        )

_CB_WORDS = st.sampled_from(["alpha", "bravo", "cobalt", "delta", "ember", "harbor", "island", "meadow"])


_THAI_GLUED = "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35\u0e04\u0e23\u0e31\u0e1a"

_THAI_SPACED = "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35 \u0e04\u0e23\u0e31\u0e1a"

_BLANK_ROWS = [
    ("\u4e2d\u6587abc", "\u4e2d\u6587 abc", True, True),
    ("\u4e2d\u6587 abc", "\u4e2d\u6587abc", True, True),
    ("abc\u4e2d\u6587", "abc \u4e2d\u6587", True, True),
    ("ab cd", "abcd", False, True),
    ("abcd", "ab cd", False, True),
    ("2100 \u4e07", "2100\u4e07", False, True),
    ("2100\u4e07", "2100 \u4e07", False, True),
    # an unspaced script: the reader puts no word edge at a blank, so the readings give the same tokens
    ("\u76ee\u6b21", "\u76ee \u6b21", True, True),
    ("\u76ee \u6b21", "\u76ee\u6b21", True, True),
    ("\u65e5\u672c\u8a9e", "\u65e5\u672c \u8a9e", True, True),
    (_THAI_SPACED, _THAI_GLUED, True, True),
    (_THAI_GLUED, _THAI_SPACED, True, True),
]

@pytest.mark.parametrize("claim,page,k0,k1", _BLANK_ROWS, ids=[str(i) for i in range(len(_BLANK_ROWS))])
def test_a_blank_is_free_exactly_when_removing_it_leaves_the_token_sequence_unchanged(claim, page, k0, k1):
    """Proposition: A blank is free exactly when removing it leaves the token sequence unchanged."""
    for k, found in ((0, k0), (1, k1)):
        got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[
            0
        ]
        with witness_check(locals()):
            assert got is found, (claim, page, k, got, found)

def _html_found(claim, html, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(html)
    )[0]

_CELL_SEAM_ROWS = [  # (claim, html, found at folded, found at cased), k = 0
    ("10 kg", "<table><tr><td>10</td><td>kg</td></tr></table>", True, True),  # a cell seam is one blank
    ("10kg", "<table><tr><td>10</td><td>kg</td></tr></table>", False, False),
    ("developers", "<table><tr><td>develop-</td><td>ers</td></tr></table>", False, False),
    ("developers", "<p>develop-\ners</p>", True, True),  # a wrap joins only inside one block
]

@pytest.mark.parametrize("claim,html,words,cased", _CELL_SEAM_ROWS)
def test_a_cell_seam_is_one_blank_and_a_wrap_joins_only_inside_one_block(claim, html, words, cased):
    """Proposition: A blank is free exactly when removing it leaves the token sequence unchanged (a cell seam
    within a row is one blank; a hyphen wrap joins a word only across a line break inside one block)."""
    with witness_check(locals()):
        assert _html_found(claim, html, 0, False) is words
        assert _html_found(claim, html, 0, True) is cased

_ORDERED_ITEM_ROWS = [  # (claim, html, found at folded, found at cased), k = 0
    ("1. Item", "<ol><li>Item</li></ol>", True, True),  # an <ol> item renders its numeral
    ("Item", "<ol><li>Item</li></ol>", True, True),
    ("1. Item", "<p>1. Item</p>", True, True),
]

@pytest.mark.parametrize("claim,html,words,cased", _ORDERED_ITEM_ROWS)
def test_a_typed_item_numeral_and_an_ordered_list_item_are_one_rendering(claim, html, words, cased):
    """Proposition: Same rendering, same verdict (an `<ol>` item renders its numeral, so the typed `1.` and
    the list item read alike)."""
    with witness_check(locals()):
        assert _html_found(claim, html, 0, False) is words
        assert _html_found(claim, html, 0, True) is cased


def test_verdict_is_pure_after_other_claims():
    """The same claims and outputs keep their verdicts after 200 other proposition cases are scored."""
    sample = []
    other = []
    for filename in (
        "seams.json",
        "word_edges.json",
        "word_case.json",
        "one_edit_breaks_exact.json",
        "transpositions.json",
    ):
        cases = [case for case in load_examples_json(filename).values() if case["kind"] == "present.text"]
        # Spread cases across each domain instead of drawing only from its first examples.
        cases = [cases[i * len(cases) // 44] for i in range(44)]
        sample.extend(cases[:4])
        other.extend(cases[4:])

    def verdict(case):
        claim = schema.Text(case["claim"], int(case["k"]), exact_case=case["point"] == "Cased")
        return text_claims.present(schema.Present(claim), views.html(case["html"]))[0]

    before = [verdict(case) for case in sample]
    for case in other:
        verdict(case)
    after = [verdict(case) for case in sample]
    for case, first, second in zip(sample, before, after, strict=True):
        with witness_check(locals()):
            assert first == second, (
                f'Proposition "Verdict is pure" broke for claim {case["claim"]!r} and output '
                f'{case["html"]!r}: '
                f"before other claims the verdict was {first}, after them it was {second}"
            )


def _all_text_cases() -> list[dict]:
    from .registry import EXAMPLE_COUNTS

    cases = []
    for filename in sorted(EXAMPLE_COUNTS):
        cases.extend(
            case for case in load_examples_json(filename).values() if case.get("kind") == "present.text"
        )
    return cases


def test_every_fixture_reads_alike_twice_and_in_reverse_order():
    """Proposition: a page read twice in one process, in any order, gets the same verdict. A pass that keys on
    the identity of a freed object (`id()`) reads a page differently the second time round."""
    cases = _all_text_cases()

    def verdict(case):
        claim = schema.Text(case["claim"], int(case["k"]), exact_case=case["point"] == "Cased")
        return text_claims.present(schema.Present(claim), views.html(case["html"]))[0]

    first = [verdict(case) for case in cases]
    second = [verdict(case) for case in reversed(cases)][::-1]
    differing = [(c["claim"], c["html"]) for c, a, b in zip(cases, first, second, strict=True) if a != b]
    assert not differing, f"{len(differing)} cases read differently the second time: {differing[:3]}"


FRAGMENTS = [
    *["7", "a", "A", "b", ".", " ", "-", "+", "x", "1", "٧", "$^7$", "$_7$", "$^{7}$"],
    *["<sup>7</sup>", "<sub>7</sub>", "⁷", "₇", "²", "<sup>a</sup>", "<s>b</s>", "<b>a</b>"],
    *["&nbsp;", "<br>", "kg", "%", "$", "ss", "ς", "σ", "ı", "I", "i"],
]


def _held(page: str, claim: str, k: int) -> tuple[bool, bool]:
    v = views.html(page)
    cased = text_claims.present(schema.Present(schema.Text(claim, k, exact_case=True)), v)[0]
    words = text_claims.present(schema.Present(schema.Text(claim, k, exact_case=False)), v)[0]
    return bool(cased), bool(words)


REPROS = [
    ("<p>ς-1</p>", "ς", 0),
    ("<p>ς<br>1</p>", "ς1", 0),
    ("<p>1kgI-σ</p>", "1kgI", 0),
    ("<p><s>b</s>٧A</p>", "٧A", 0),
    ("<p>ssiA7</p>", "iA7", 2),
    ("<p>1kgI-kg7σ</p>", "1kgI", 0),
    ("<p>ςıς<br>1</p>", "ıς1", 1),
    ("<p>kgaς٧</p>", "gaς٧", 1),
    ("<p>ba+7ıςkg</p>", "ba+7ıςk", 1),
    ("<p>-kgbςkg-1</p>", ".ςkg-1", 3),
    ("<p>7<sup>a</sup></p>", "7", 0),
    ("<p>٧<sup>a</sup></p>", "٧", 0),
    ("<p>xςb₇٧<sup>a</sup>ςσ</p>", "xςb₇٧", 0),
    ("<p>1$^7$<s>b</s>a</p>", "x", 1),
    ("<p>ς<sup>7</sup></p>", "ς", 0),
    ("<p>ς$^{7}$</p>", "ς$⁷", 1),
]


@pytest.mark.parametrize("page, claim, k", REPROS)
def test_a_claim_held_at_cased_is_held_at_folded(page, claim, k):
    """Level monotonicity (`docs/scoring/laws.md` §3): `present(Cased, k)` implies `present(Words, k)`."""
    cased, words = _held(page, claim, k)
    assert words or not cased, f"{claim!r} (k={k}) is found at Cased and not at Words in {page!r}"


@settings(derandomize=True, max_examples=150)
@given(
    frags=st.lists(st.sampled_from(FRAGMENTS), min_size=1, max_size=8),
    claim_frags=st.lists(st.sampled_from(FRAGMENTS[:8] + ["ς", "σ"]), min_size=1, max_size=5),
    k=st.integers(min_value=0, max_value=2),
)
def test_a_claim_held_at_cased_is_held_at_folded_on_random_pages(frags, claim_frags, k):
    """Level monotonicity (`docs/scoring/laws.md` §3) over generated fragment pages."""
    page = "<p>" + "".join(frags) + "</p>"
    claim = "".join(claim_frags)
    if not claim.strip():
        return
    cased, words = _held(page, claim, k)
    assert words or not cased, f"{claim!r} (k={k}) is found at Cased and not at Words in {page!r}"
