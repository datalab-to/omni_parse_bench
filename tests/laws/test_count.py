"""Propositions of `count` in the exact order of docs/scoring/laws.md §4."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench.chain import Window, search
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import ops, repeat, schema, text_claims

from .conftest import witness_check, witness_note
from .registry import CountingScorer, ans_html, esc, mismatch, mk_test, run_examples, run_law, verdict_word

OVERLAP_EXAMPLES = {
    "overlapping_words_count_once": {
        "claim": mk_test(
            "ex_ov_1", "repeat", {"content": {"text": "foo bar foo", "max_diffs": 0}, "count": {"value": 1}}
        ),
        "html": "<p>foo bar foo bar foo</p>",
        "expect": True,
    },
    "overlapping_words_do_not_count_twice": {
        "claim": mk_test(
            "ex_ov_2", "repeat", {"content": {"text": "foo bar foo", "max_diffs": 0}, "count": {"value": 2}}
        ),
        "html": "<p>foo bar foo bar foo</p>",
        "expect": False,
    },
    "two_separate_copies_count_twice": {
        "claim": mk_test(
            "ex_sep_2", "repeat", {"content": {"text": "foo bar foo", "max_diffs": 0}, "count": {"value": 2}}
        ),
        "html": "<p>foo bar foo</p><p>foo bar foo</p>",
        "expect": True,
    },
    "substring_inside_word_does_not_match": {
        "claim": mk_test(
            "ex_sub_1", "repeat", {"content": {"text": "aba", "max_diffs": 0}, "count": {"value": 1}}
        ),
        "html": "<p>ababa</p>",
        "expect": False,
    },
}


def test_positive_count_passes_on_its_own_answer():
    """Every positive count test passes on its own canonical answer page."""

    def check(t, p, sc: CountingScorer):
        html = ans_html(t)
        ok, why = sc.verdict({"html": html}, t)
        if not ok:
            return mismatch(html, "pass", "fail", why or "scorer rejected the claim's own answer")
        return None

    run_law(
        law_name="positive_count_passes_on_its_own_answer",
        statement="Every positive count test passes on its own canonical answer page.",
        home="count",
        cost_contract="O(1)·V (1 call)",
        domain=lambda p, t: p.op == "count" and (p.lo or 0) >= 1,
        check=check,
    )


def test_silent_output_passes_only_when_zero_is_allowed():
    """An empty, whitespace-only, empty-tag, or alt-only output passes count(windows, lo, hi) iff lo == 0."""

    def check(t, p, sc: CountingScorer):
        expect = p.lo == 0
        for silent in ("", "   \n\t  ", "<p></p><div></div>", '<img alt="Some alt text">'):
            ok, why = sc.verdict({"html": silent}, t)
            if ok != expect:
                witness_note(
                    mismatch(
                        silent,
                        verdict_word(expect),
                        verdict_word(ok),
                        why or f"lo={p.lo} requires {verdict_word(expect)} on silent output",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="silent_output_passes_only_when_zero_is_allowed",
        statement="A silent output passes count(windows, lo, hi) if and only if lo == 0.",
        home="count",
        cost_contract="O(1)·V (4 calls)",
        domain=lambda p, t: p.op == "count",
        check=check,
    )


def test_a_latex_claim_that_renders_to_nothing_fails_on_every_page():
    """Silence is not a match for a claim with no rendered symbols: it fails on a silent page and on a full
    one."""
    failures = [
        f"claim {tex!r} on {html!r} passed"
        for tex in ("{}", r"\,", r"\quad")
        for html in ("", "<p></p>", "<p>x</p>")
        if ops.match_math(tex, html)[0]
    ]
    assert not failures, "\n" + "\n".join(failures)


def test_overlapping_windows_are_counted_once():
    """At budget zero, count selects leftmost-longest non-overlapping windows so overlaps count once."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "non-overlapping window count disagreed with leftmost-longest selection",
            )
        return None

    run_examples(
        law_name="overlapping_windows_are_counted_once",
        statement="At budget zero, overlapping occurrences are counted once via non-overlapping selection.",
        home="count",
        cost_contract="O(1)·V (4 examples)",
        examples=OVERLAP_EXAMPLES,
        check=check,
    )
    # Earliest-end greedy selects the maximum non-overlapping set: (0,1) and (2,4) -> count 2 (not 1)
    ws = [Window(0, 4, 0, 0, 4), Window(0, 1, 0, 0, 1), Window(2, 4, 0, 2, 4)]
    assert [(w.first, w.last) for w in ops.non_overlapping(ws)] == [(0, 1), (2, 4)]


def test_widening_the_count_range_preserves_a_pass():
    """Widening [lo, hi] to a containing range [lo', hi'] never turns a passing count into a failure."""

    def check(t, p, sc: CountingScorer):
        page = ans_html(t)
        ok_base, why_base = sc.verdict({"html": page}, t)
        if not ok_base:
            return mismatch(page, "pass", "fail", why_base or "base answer failed before range widening")
        pres = mk_test(
            f"{t.id}_wide",
            "present",
            {"content": {"number": p.claim_text} if p.is_number else {"text": p.claim_text, "max_diffs": 0}},
        )
        ok_wide, why = sc.verdict({"html": page}, pres)
        if not ok_wide:
            return mismatch(page, "pass", "fail", why or f"widening [{p.lo}, {p.hi}] to [1, inf) failed")
        return None

    run_law(
        law_name="widening_the_count_range_preserves_a_pass",
        statement="Widening [lo, hi] to a containing range never turns a passing count into a failure.",
        home="count",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: (
            p.op == "count"
            and p.k == 0
            and (p.lo or 0) >= 1
            and p.hi is not None
            and p.claim_text is not None
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )


def test_adding_unrelated_text_never_breaks_a_found_claim():
    """Appending or prepending an unrelated block separated at a word and block edge preserves the count."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed before context transform")
        filler = "<p>Zqxjkv unrelated context paragraph nine.</p>"
        for html in (base + filler, filler + base):
            ok, why = sc.verdict({"html": html}, t)
            if ok != ok0:
                witness_note(
                    mismatch(
                        html,
                        verdict_word(ok0),
                        verdict_word(ok),
                        why or "adding unrelated block changed the verdict",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="adding_unrelated_text_never_breaks_a_found_claim",
        statement="Appending or prepending an unrelated block preserves the count verdict.",
        home="count",
        cost_contract="O(1)·V (3 calls)",
        domain=lambda p, t: p.op == "count",
        check=check,
    )


_PAD_SHORT = "alpha beta gamma " * 10
_PAD_LONG = "alpha beta gamma " * 200
_ANCHOR_PRESENT_CASES: list[tuple[str, str, str, int, bool, bool]] = [
    ("turkish-I-to-dotless", "ISTANBUL", "ıstanbul", 0, False, True),
    ("turkish-dotless-to-I", "ıstanbul", "ISTANBUL", 0, False, True),
    ("turkish-multi-I-to-dotless", "DIYARBAKIR", "dıyarbakır", 0, False, True),
    ("turkish-multi-dotless-to-I", "dıyarbakır", "DIYARBAKIR", 0, False, True),
    ("turkish-I-to-dotless-k1", "ISTANBUL", "ıstanbol", 1, False, True),
    ("turkish-lower-i-not-dotless", "istanbul", "ıstanbul", 0, False, False),
    ("turkish-exact-case-fails", "ISTANBUL", "ıstanbul", 0, True, False),
    ("case-latin-mixed", "Alpha Bravo", "ALPHA bravo", 0, False, True),
    ("case-latin-reverse", "ALPHA bravo", "Alpha Bravo", 0, False, True),
    ("case-latin-exact-fails", "Alpha Bravo", "ALPHA bravo", 0, True, False),
    ("case-umlaut", "ÜBER", "über", 0, False, True),
    ("case-umlaut-reverse", "über", "ÜBER", 0, False, True),
    ("case-greek", "ΩMEGA", "ωmega", 0, False, True),
    ("case-cyrillic", "МОСКВА", "москва", 0, False, True),
    ("unit-word-reserved", "ma and pa", "MA and PA", 0, False, True),
    ("unit-word-reserved-reverse", "MA and PA", "ma and pa", 0, False, True),
    ("unit-word-candidate", "total m value", "Total M Value", 0, False, True),
    ("unit-exp-plain-to-glyph", "area 10m2", "area 10m²", 0, False, True),
    ("unit-exp-glyph-to-plain", "area 10m²", "area 10m2", 0, False, True),
    ("fold-final-sigma", "λόγος", "λόγοσ", 0, False, True),
    ("fold-final-sigma-reverse", "λόγοσ", "λόγος", 0, False, True),
    ("fold-micro-mu", "5 µm", "5 μm", 0, False, True),
    ("fold-micro-mu-reverse", "5 μm", "5 µm", 0, False, True),
    ("fold-apostrophe", "don’t", "don't", 0, False, True),
    ("fold-dash", "a–b", "a-b", 0, False, True),
    ("free-raised-letter-words", "smitha writes", "Smith<sup>a</sup> writes", 0, False, True),
    # (at cased a letter's form is an edit of one: laws.md "cased keeps character case and script form...")
    ("free-raised-letter-cased", "Smitha writes", "Smith<sup>a</sup> writes", 0, True, False),
    ("free-raised-dotless-i", "SMITHI writes", "Smith<sup>ı</sup> writes", 0, False, True),
    ("digits-grouped-exact", "total 1,240.50", "total 1,240.50", 0, False, True),
    ("digits-grouped-mismatch", "total 1,240", "total 1240", 0, False, False),
    ("digits-decimal-mismatch", "total 1,240", "total 1.240", 0, False, False),
    ("digits-list-separators", "values 1, 2; 3: 4", "values 1, 2; 3: 4", 0, False, True),
    ("digits-raised-sup", "value 10⁵", "value 10<sup>5</sup>", 0, False, True),
    ("digits-exponent-minus", "unit kg-1", "unit kg−1", 0, False, True),
    ("checkbox-checked-equiv", "[x] Done", "☑ Done", 0, False, True),
    ("checkbox-checked-reverse", "☑ Done", "[x] Done", 0, False, True),
    ("checkbox-unchecked-mismatch", "[x] Done", "[ ] Done", 0, False, False),
]


@pytest.mark.exhaustive
@pytest.mark.parametrize("case", _ANCHOR_PRESENT_CASES, ids=lambda c: c[0])
def test_unrelated_text_before_or_after_never_changes_present(case):
    """Unrelated padding below or above _SLICE_MIN_CELLS never flips a present verdict."""
    label, gold, body, k, exact, want = case
    assert len(_PAD_SHORT) < search._SLICE_MIN_CELLS < len(_PAD_LONG)
    claim = schema.Present(schema.Text(gold, k, exact_case=exact))
    bare = text_claims.present(claim, views.html(f"<p>{body}</p>"))[0]
    assert bare is want, f"{label}: bare verdict was {bare}, expected {want}"
    for pad_name, pad in (("short", _PAD_SHORT), ("long", _PAD_LONG)):
        for where, html in (
            ("before", f"<p>{pad}{body}</p>"),
            ("after", f"<p>{body} {pad}</p>"),
            ("both", f"<p>{pad}{body} {pad}</p>"),
        ):
            got = text_claims.present(claim, views.html(html))[0]
            with witness_check(locals()):
                assert got is bare, f"{label}: {pad_name} padding {where} flipped verdict {bare} -> {got}"


def test_adding_a_copy_raises_the_count_by_one():
    """At budget zero, n isolated copies pass [n, n] while n - 1 and n + 1 isolated copies fail."""

    def check(t, p, sc: CountingScorer):
        n = p.lo
        assert n is not None and p.claim_text is not None
        copy = f"<p>{esc(p.claim_text)}</p>"
        filler = "<p>Unrelated filler line.</p>"
        page_n = (copy * n) if n > 0 else filler
        ok_n, why_n = sc.verdict({"html": page_n}, t)
        if not ok_n:
            return mismatch(page_n, "pass", "fail", why_n or f"{n} isolated copies should pass [{n}, {n}]")
        if n >= 1:
            page_lo = (copy * (n - 1)) if n > 1 else filler
            if sc.verdict({"html": page_lo}, t)[0]:
                return mismatch(page_lo, "fail", "pass", f"{n - 1} copies is below lo={n}")
        page_hi = copy * (n + 1)
        if sc.verdict({"html": page_hi}, t)[0]:
            return mismatch(page_hi, "fail", "pass", f"{n + 1} copies is above hi={n}")
        return None

    run_law(
        law_name="adding_a_copy_raises_the_count_by_one",
        statement="At budget zero, n isolated copies pass [n, n] while n - 1 and n + 1 isolated copies fail.",
        home="count",
        cost_contract="O(1)·V (3-4 calls)",
        domain=lambda p, t: (
            p.op == "count"
            and p.k == 0
            and p.lo is not None
            and p.hi is not None
            and p.lo == p.hi
            and p.preset == "repeat"
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )


def test_zero_count_and_at_least_one_are_complements_at_equal_budget():
    """At equal match parameters and budget, count(windows, 0, 0) passes iff count(windows, 1, inf) fails."""

    def check(t, p, sc: CountingScorer):
        assert p.claim_text is not None
        pres = mk_test(f"{t.id}_p", "present", {"content": {"text": p.claim_text, "max_diffs": p.k}})
        for html in (
            f"<p>{esc(p.claim_text)}</p>",
            "<p>Zqxjkv completely unrelated prose.</p>",
            f"<p><s>{esc(p.claim_text)}</s></p>",
        ):
            va, _ = sc.verdict({"html": html}, t)
            vp, _ = sc.verdict({"html": html}, pres)
            if va != (not vp):
                witness_note(
                    mismatch(
                        html,
                        verdict_word(not vp),
                        verdict_word(va),
                        f"present at equal budget k={p.k} gave {verdict_word(vp)}",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="zero_count_and_at_least_one_are_complements_at_equal_budget",
        statement=(
            "At equal match parameters and budget, count(windows, 0, 0) passes iff "
            "count(windows, 1, inf) fails."
        ),
        home="count",
        cost_contract="O(1)·V (6 calls)",
        domain=lambda p, t: (
            p.op == "count" and p.lo == 0 and p.hi == 0 and p.preset == "absent" and p.claim_text is not None
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )


_RZ_WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=8)
_RZ_PAGE = st.lists(_RZ_WORD, min_size=0, max_size=8)
_RZ_BOX = st.sampled_from(["☐", "☒"])
_RZ_INPUT = {"☐": "<input type='checkbox'>", "☒": "<input type='checkbox' checked>"}


def _repeat_zero(glyph: str, html: str) -> bool:
    return repeat.repeat(repeat.Repeat(schema.Text(glyph, 0), 0), views.html(html))[0]


def _rz_page(words, at=None, mark="") -> str:
    parts = [f"<p>{w}</p>" for w in words]
    if at is not None:
        parts.insert(at % (len(parts) + 1), f"<p>{mark}</p>")
    return "".join(parts)


@given(_RZ_PAGE, _RZ_BOX, st.integers(0, 20))
def test_a_box_added_flips_a_count_of_zero_and_removing_it_flips_back(words, glyph, at):
    """Inserting a checkbox flips repeat(0) from pass to fail, and removing it flips back."""
    base = _rz_page(words)
    assert _repeat_zero(glyph, base)
    assert not _repeat_zero(glyph, _rz_page(words, at, glyph))
    assert _repeat_zero(glyph, _rz_page(words, at, glyph).replace(f"<p>{glyph}</p>", ""))


@given(_RZ_PAGE, _RZ_BOX, st.integers(0, 20), st.sampled_from(["p", "inline"]))
def test_an_input_checkbox_counts_as_its_glyph(words, glyph, at, how):
    """An <input type=checkbox> counts as its glyph (☐ or ☒) at count 0, and the opposite box does not."""
    other = "☒" if glyph == "☐" else "☐"
    wrap = (lambda x: f"<p>{x}</p>") if how == "p" else (lambda x: f"<p>label {x} text</p>")
    for box in (glyph, _RZ_INPUT[glyph]):
        with witness_check(locals()):
            assert not _repeat_zero(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(box))
    assert _repeat_zero(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(_RZ_INPUT[other]))
    assert _repeat_zero(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(other))
    assert _repeat_zero(glyph, "".join(f"<p>{w}</p>" for w in words)) is True


@given(st.lists(_RZ_WORD, min_size=1, max_size=8, unique=True), st.data())
def test_a_count_of_zero_has_no_minimum_length(words, data):
    """repeat(0) and repeat(1) are complements on a page with or without the word, at any length."""
    w = data.draw(st.sampled_from(words))
    others = [x for x in words if x != w]
    absent = "".join(f"<p>{x}</p>" for x in others if w not in x and x not in w)

    def verdict(html, n):
        return repeat.repeat(repeat.Repeat(schema.Text(w, 0), n), views.html(html))[0]

    assert verdict(absent, 0) and not verdict(absent, 1)
    held = absent + f"<p>{w}</p>"
    assert not verdict(held, 0) and verdict(held, 1)


@pytest.mark.parametrize("hi", [None, 0])
def test_count_at_a_budget_allows_only_existence_and_non_existence(hi):
    """Proposition: At k > 0 counting is forbidden; only [1, inf) and [0, 0] are defined (`count` takes a
    budget and refuses every other range there; at k = 0 every range is defined)."""
    g = ops.tokens_of_gold("a")
    o = ops.tokens_of_gold("a")
    lo = 1 if hi is None else 0
    for k in (1, 2):
        with witness_check(locals()):
            assert ops.count(g, o, "folded", lo, hi, k=k) is (hi is None)
    for lo2, hi2 in [(1, 1), (2, 2), (1, 3), (0, 1), (2, None), (0, None)]:
        for k in (1, 2):
            with witness_check(locals()), pytest.raises(ValueError):
                ops.count(g, o, "folded", lo2, hi2, k=k)
        assert isinstance(ops.count(g, o, "folded", lo2, hi2, k=0), bool)


@pytest.mark.parametrize("budget", [1, 2])
@pytest.mark.parametrize("n", [1, 2])
def test_a_repeat_test_with_an_edit_budget_is_refused_by_the_loader(budget, n):
    """Proposition: At k > 0 counting is forbidden (a repeat test counts at no edits: the loader refuses
    `max_diffs` above zero, and the scorer raises on a count over a budget)."""
    with witness_check(locals()), pytest.raises(ValueError, match="counting is forbidden"):
        mk_test("rep", "repeat", {"content": {"text": "a b", "max_diffs": budget}, "count": {"value": n}})
    with witness_check(locals()), pytest.raises(ValueError, match="counting is forbidden"):
        repeat.repeat(
            repeat.Repeat(schema.Text("a b", budget), n), views.html("<p>a b</p>")
        )
