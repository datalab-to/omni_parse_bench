"""Bounded-cost existence routing, early exits, and binding work-bound enforcement tests."""

from __future__ import annotations

import importlib

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support.answers import fixture_tests

from omni_parse_bench import chain, score, work
from omni_parse_bench.chain import search
from omni_parse_bench.chain.cell_build.cell import Cell
from omni_parse_bench.chain.core import WORDS
from omni_parse_bench.chain.readings import SPANNING
from omni_parse_bench.scorers.unit_tests import compare, tests as gold_tests

chain_windows = importlib.import_module("omni_parse_bench.chain.windows")

DIGIT_SCRIPTS = {
    "ascii": "0123456789",
    "arabic_indic": "٠١٢٣٤٥٦٧٨٩",
    "persian": "۰۱۲۳۴۵۶۷۸۹",
    "devanagari": "०१२३४५६७८९",
    "thai": "๐๑๒๓४५६७८९",
}


def _trans_digits(text: str, script: str) -> str:
    return text.translate(str.maketrans("0123456789", DIGIT_SCRIPTS[script]))


def _make_test(
    test_type: str,
    text: str,
    max_diffs: int = 0,
    test_id: str = "t1",
) -> gold_tests.Test:
    spec = {
        "id": test_id,
        "test_type": test_type,
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": max_diffs}},
        "settings": {},
    }
    [t] = gold_tests.parse("p", {"tests": [spec]})
    return t


def _old_exists(gold_toks, out_toks, point: str, k: int) -> bool:
    saved = chain_windows.EXISTENCE_BY_FLAGS
    chain_windows.EXISTENCE_BY_FLAGS = False
    try:
        return bool(chain_windows.windows(gold_toks, out_toks, point, k, first=True))
    finally:
        chain_windows.EXISTENCE_BY_FLAGS = saved


# --- 1. Targeted existence-routing tests


@pytest.mark.parametrize(
    "gold_text,html,k",
    [
        # Page has marker `2.` followed by free optional/struck cells before the body word
        ("1. Alpha beta", "<ol><li>2. <s>noise</s> Alpha beta</li></ol>", 1),
        ("1. Alpha beta", "<p>2. <sup>1</sup> Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>2.  Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>1. <s>noise</s> Alpha beta</p>", 0),
        ("1. Alpha beta", "<p>1. <s>noise</s> Alpha beta</p>", 1),
    ],
)
def test_marker_claim_with_leading_free_cells_matches_old_path(gold_text: str, html: str, k: int) -> None:
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    new_hit = bool(chain_windows.windows(gold_toks, out_toks, WORDS, k, first=True))
    old_hit = _old_exists(gold_toks, out_toks, WORDS, k)
    assert new_hit is old_hit


@pytest.mark.parametrize(
    "claim,html,k",
    [
        ("Total*", "<p>Total filler*</p>", 0),
        ("Total†", "<p>Total filler†</p>", 0),
        ("1. Total*", "<p>1. Total</p>", 0),
        ("1. Total*", "<p>1. Total</p>", 1),
        # marker + [bracket] Mark + missing non-bracket '*' (flags.priced is True)
        ("1. Alpha [1] Total*", "<p>1. Alpha [1] Total</p>", 0),
        ("1. Alpha [1] Total*", "<p>1. Alpha [1] Total</p>", 1),
    ],
)
def test_non_bracket_marks_not_deleted_for_free(claim: str, html: str, k: int) -> None:
    t = _make_test("present", claim, max_diffs=k)
    [v_new] = score({"html": html}, [t])
    saved = chain_windows.EXISTENCE_BY_FLAGS
    chain_windows.EXISTENCE_BY_FLAGS = False
    try:
        [v_old] = score({"html": html}, [t])
    finally:
        chain_windows.EXISTENCE_BY_FLAGS = saved
    assert v_new.result == v_old.result == "fail"


@pytest.mark.parametrize(
    "claim,html,k",
    [
        # Documented behaviour: non-bracket footnote marks (*, †, ‡, §, ¶) are protected and are never
        # deleted free on short groups when k > 0 (matching collect_windows / _gone(True, g) == INF).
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
def test_tightening_non_bracket_marks_short_claims_k_gt_0(claim: str, html: str, k: int) -> None:
    t = _make_test("present", claim, max_diffs=k)
    [v_new] = score({"html": html}, [t])
    assert v_new.result == "fail"


@pytest.mark.parametrize(
    "gold_text,html,k",
    [
        ("1. Alpha beta", "<p>1. Alpha beta</p>", 0),
        ("1. Alpha beta", "<p>2. Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>1. Alpha gamma</p>", 2),
        ("2. Total 42", "<p>2. Total 42</p>", 0),
        ("2. Total 42", "<p>3. Total 42</p>", 1),
        # Multi-line interior numbered marker (Finding #2)
        ("1. Alpha Beta", "<p>1. Alpha<br>2. Beta</p>", 0),
        ("1. Alpha Beta", "<p>1. Alpha<br>2. Beta</p>", 1),
    ],
)
def test_spanning_numbered_marker_matches_collect_windows(gold_text: str, html: str, k: int) -> None:
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    tok = SPANNING.set(True)
    try:
        new_hit = bool(chain_windows.windows(gold_toks, out_toks, WORDS, k, first=True))
        old_hit = _old_exists(gold_toks, out_toks, WORDS, k)
    finally:
        SPANNING.reset(tok)
    assert new_hit is old_hit


def test_early_exit_does_not_fire_on_fork_mid() -> None:
    from omni_parse_bench.chain.cell_build.cell import Cells
    from omni_parse_bench.chain.flags import Flags
    from omni_parse_bench.reading.reader import WORD, Token

    out = [
        Token(WORD, "a", "a", 0, 1, 0, 0, frozenset()),
        Token(WORD, "1.", "1.", 2, 4, 0, 0, frozenset({"enumerator"})),
    ]
    a = [Cell("a", "c", 0, True, True, False, 0)]
    b = Cells(
        [Cell("a", "c", 0, True, True, False, 0), Cell("b", "c", 1, True, True, False, 0)],
        forks=((0, 1, 2),),
    )
    fl1 = Flags(b, out, None, a, None)
    fl2 = Flags(b, out, None, a, None)
    no_ee = [
        r
        for r in search.search(a, b, 0, whole=False, osa=True, collapse=True, flags=fl1)
        if fl1.stands(r[0], r[2])
    ]
    with_ee = [
        r
        for r in search.search(
            a, b, 0, whole=False, osa=True, collapse=True, flags=fl2, early_exit=fl2.stands
        )
        if fl2.stands(r[0], r[2])
    ]
    assert with_ee == no_ee == []


def test_flags_take_does_not_commit_trailing_free_j_when_keep_tail_false() -> None:
    from omni_parse_bench.chain.flags import Flags, _IDX
    from omni_parse_bench.reading.reader import WORD, Token

    out = [
        Token(WORD, "a", "a", 0, 1, 0, 0, frozenset()),
        Token(WORD, "1.", "1.", 2, 4, 0, 0, frozenset({"enumerator"})),
    ]
    a = [Cell("1.", "j", 1, True, True, True, 0), Cell("a", "c", 0, True, True, False, 0)]
    b = [Cell("a", "c", 0, True, True, False, 0), Cell("1.", "j", 1, True, True, True, 0)]
    fl = Flags(b, out, None, a, None)
    assert fl.keep_head is True and fl.keep_tail is False
    st = fl.init(0)
    assert st is not None
    st = fl.take(st, 0)  # committed 'a' (ph=True)
    st_after = fl.take(st, 1)  # trailing free 'j' must remain pending, NOT committed
    assert fl.states[st_after][_IDX["E"]] is False
    assert fl.states[st_after][_IDX["pE"]] is True
    assert fl.stands(st_after, 0) is True


def test_first_false_ties_fails_bounded_deterministically(monkeypatch) -> None:
    # Build a >= 2000-cell group with repeated identical content so _ties triggers start-keyed whole search
    # and exceeds a non-zero bound (`states_per_cell_pair=1`) deterministically inside the DP.
    html = f"<p>{'a ' * 1100}</p>"
    gold_toks = chain.tokens_of_gold("a a a")
    out_toks = chain.tokens_of_output(html)
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 1)
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        chain_windows.windows(gold_toks, out_toks, WORDS, 4, first=False)

    # Through compare.score with a first=False test type (`order`): deterministic FAIL with `bounded:`.
    spec = {
        "id": "o1",
        "test_type": "order",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {
            "before": {"text": "a a a", "max_diffs": 4},
            "after": {"text": "a a a", "max_diffs": 4},
        },
        "settings": {},
    }
    [t] = gold_tests.parse("p", {"tests": [spec]})
    [v] = compare.score({"html": html}, [t], enforce_work=False)
    assert v.result == "fail"
    assert v.why.startswith(f"{compare.BOUNDED}: ")
    assert not v.why.startswith(compare.SCORER_ERROR)


# --- 2. Enforcement tests (present & absent, inner-loop close, anchor-index build)


@pytest.mark.parametrize("test_type", ["present", "absent"])
def test_lowered_bound_fails_with_bounded_prefix(monkeypatch, test_type: str) -> None:
    t = _make_test(test_type, "alpha beta", max_diffs=0)
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 0)
    [v] = compare.score({"html": "<p>alpha beta gamma</p>"}, [t], enforce_work=False)
    assert v.result == "fail"
    assert v.why.startswith(f"{compare.BOUNDED}: ")
    assert not v.why.startswith(compare.SCORER_ERROR)


def test_rows_close_stops_inside_inner_loop(monkeypatch) -> None:
    b = [Cell("\n", "b", i, True, True, True, 0) for i in range(100)]
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 1)
    dp = search._Rows(b, 0, True, m=0)
    # bound = 1 * (0 + 1) * (100 + 1) = 101; 50 starts each walking up to 64 free cells exceeds it.
    row = {j: {j: 0} for j in range(50)}
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        dp.close(row, cap=64)
    assert dp.states == dp.bound + 1


def test_k0_close_stops_inside_inner_loop(monkeypatch) -> None:
    b = [Cell("\n", "b", i, True, True, True, 0) for i in range(100)]
    row = {j: {j: None} for j in range(50)}
    bound = 10
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        search._k0_close(row, b, [0] * len(b), {}, {}, cap=64, states=0, bound=bound, m=0)


def test_anchor_index_build_is_counted_and_bounded(monkeypatch) -> None:
    b = [Cell("a", "c", i, True, True, False, 0) for i in range(2500)]
    work.reset()
    search._build_anchor_index(b, m=5)
    assert work.snapshot().get("anchor_index_cells", 0) == 2500
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 0)
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        search._build_anchor_index(b, m=5)


# --- 3. Adversarial 50k-char outputs (long-group, k=0, marker, multi-script)


@pytest.mark.parametrize(
    "html,claim,k,must_run_dp",
    [
        # Repetitive ASCII, long group (>= 2000 cells), k > 0 (alphabet covers claim so DP actually runs)
        ("<p>" + ("ab cd ef " * 5_600) + "</p>", "ef ef ef ef ef ef ef", 4, True),
        # Repetitive optional/free noise, k = 0 (alphabet covers claim so DP actually runs)
        ("<p>" + ("a <s>x</s> b " * 3_900) + "</p>", "a a b", 0, True),
        # Repetitive marker claim on 50k chars
        ("<p>" + ("1. a " * 10_000) + "</p>", "1. never present here", 4, True),
        # Multi-script repetitive 50k output (CJK / Arabic / Devanagari / Thai / Greek)
        ("<p>" + ("漢字 العربية हिन्दी ไทย αβγ " * 2_000) + "</p>", "αβγ ไทย हिन्दी العربية 漢字", 2, True),
        # Bleedfoxing-like absent-2: 63-char claim, k=19 on 50k noisy dots/letters (pruned by lower bound)
        (
            "<p>" + (". , - a b c d e f " * 2_800) + "</p>",
            "Quarterly financial report consolidated balance sheet summary.",
            19,
            False,
        ),
    ],
    ids=["long_ascii_k4", "k0_opt", "marker_50k", "multi_script_50k", "bleedfoxing_like"],
)
def test_adversarial_50k_outputs_stay_within_bound(
    html: str, claim: str, k: int, must_run_dp: bool
) -> None:
    gold_toks = chain.tokens_of_gold(claim)
    out_toks = chain.tokens_of_output(html)
    a = chain.align.cells(gold_toks, WORDS, gold=True)
    b = chain.align.cells(out_toks, WORDS, gold=False)
    bound = work.BOUNDS["states_per_cell_pair"] * (len(a) + 1) * (len(b) + 1)
    work.reset()
    with work.enforcing(True):
        got = chain_windows.windows(gold_toks, out_toks, WORDS, k, first=True)
    states = work.snapshot().get("search_states", 0)
    assert got == []
    assert states <= bound
    if must_run_dp:
        assert states > 0


# --- 4. Early exits: lower bound has zero false negatives & early_exit stops on row m


@given(
    claim=st.text(alphabet="abcde12345 ", min_size=1, max_size=16),
    page=st.text(alphabet="abcde12345 ", min_size=1, max_size=40),
    k=st.integers(min_value=0, max_value=4),
)
@settings(max_examples=150, deadline=None)
def test_no_window_possible_matches_existence_soundness(claim: str, page: str, k: int) -> None:
    gold_toks = chain.tokens_of_gold(claim)
    out_toks = chain.tokens_of_output(f"<p>{page}</p>")
    if not gold_toks or not out_toks:
        return
    # Compare against the old non-flagged search: never disagrees on existence.
    new_hit = bool(chain_windows.windows(gold_toks, out_toks, WORDS, k, first=True))
    old_hit = _old_exists(gold_toks, out_toks, WORDS, k)
    assert new_hit is old_hit


def test_existence_early_exit_stops_before_scanning_full_page() -> None:
    from omni_parse_bench.chain.flags import Flags

    target = "unique sentinel phrase"
    gold_toks = chain.tokens_of_gold(target)
    # Use k=1 with trailing noise so row m runs dp.close across the page unless early_exit stops it.
    tail = " ".join(f"filler{i}" for i in range(80))
    out_toks = chain.tokens_of_output(f"<p>{target} {tail}</p>")
    a = chain.align.cells(gold_toks, WORDS, gold=True)
    b = chain.align.cells(out_toks, WORDS, gold=False)

    fl1 = Flags(b, out_toks, None, a, None)
    work.reset()
    hit_ee = search.search(a, b, 1, whole=False, osa=True, collapse=True, flags=fl1, early_exit=fl1.stands)
    early_states = work.snapshot().get("search_states", 0)

    fl2 = Flags(b, out_toks, None, a, None)
    work.reset()
    hit_full = search.search(a, b, 1, whole=False, osa=True, collapse=True, flags=fl2)
    full_states = work.snapshot().get("search_states", 0)

    assert any(fl1.stands(st, c) for st, _, c in hit_ee)
    assert any(fl2.stands(st, c) for st, _, c in hit_full)
    assert early_states < full_states


# --- 5. Metamorphic relations around the 2000-cell _SLICE_MIN_CELLS threshold


def _pad_to_cells(prefix: str, target_cells: int, point: str = WORDS) -> str:
    base = chain.tokens_of_output(f"<p>{prefix}</p>")
    have = len(chain.align.cells(base, point, gold=False))
    # Each " qz" adds ~3 cells (space + q + z)
    need = max(0, target_cells - have)
    filler = " ".join("z" for _ in range(need // 2 + 2))
    html = f"<p>{prefix} {filler}</p>"
    cur = chain.tokens_of_output(html)
    while len(chain.align.cells(cur, point, gold=False)) > target_cells and filler:
        filler = filler[:-2]
        html = f"<p>{prefix} {filler}</p>"
        cur = chain.tokens_of_output(html)
    return html


@pytest.mark.parametrize(
    "claim,snippet,k,want",
    [
        ("Total amount 1234", "Total amount 1234", 0, True),
        ("Total amount 1234", "Total amount 1235", 1, False),
        ("1. Alpha beta", "1. Alpha beta", 0, True),
        ("1. Alpha beta", "2. Alpha beta", 1, False),
    ],
)
def test_metamorphic_keep_across_2000_cell_threshold(claim: str, snippet: str, k: int, want: bool) -> None:
    lo_html = _pad_to_cells(snippet, search._SLICE_MIN_CELLS - 1)
    hi_html = _pad_to_cells(snippet, search._SLICE_MIN_CELLS + 1)
    gold_toks = chain.tokens_of_gold(claim)
    lo_toks = chain.tokens_of_output(lo_html)
    hi_toks = chain.tokens_of_output(hi_html)
    lo_got = bool(chain_windows.windows(gold_toks, lo_toks, WORDS, k, first=True))
    hi_got = bool(chain_windows.windows(gold_toks, hi_toks, WORDS, k, first=True))
    assert lo_got is want
    assert hi_got is want


def test_metamorphic_flip_above_2000_cell_threshold() -> None:
    claim = "Total balance 4567"
    good_html = _pad_to_cells("Total balance 4567", search._SLICE_MIN_CELLS + 10)
    bad_html = _pad_to_cells("Total balance 4568", search._SLICE_MIN_CELLS + 10)
    t_present = _make_test("present", claim, max_diffs=1)
    t_absent = _make_test("absent", claim, max_diffs=1)
    v_good = score({"html": good_html}, [t_present, t_absent])
    v_bad = score({"html": bad_html}, [t_present, t_absent])
    assert [v.result for v in v_good] == ["pass", "fail"]
    assert [v.result for v in v_bad] == ["fail", "pass"]


# --- 6. Numbers invariance across digit scripts (property test)


@given(
    num=st.integers(min_value=10, max_value=99999),
    script=st.sampled_from(list(DIGIT_SCRIPTS)),
    match=st.booleans(),
)
@settings(max_examples=80, deadline=None)
def test_numbers_invariance_across_digit_scripts(num: int, script: str, match: bool) -> None:
    page_num = num if match else num + 1
    ascii_gold = chain.tokens_of_gold(f"Invoice {num}")
    ascii_out = chain.tokens_of_output(f"<p>Invoice {page_num}</p>")
    script_gold = chain.tokens_of_gold(f"Invoice {_trans_digits(str(num), script)}")
    script_out = chain.tokens_of_output(f"<p>Invoice {_trans_digits(str(page_num), script)}</p>")
    ascii_got = bool(chain_windows.windows(ascii_gold, ascii_out, WORDS, 0, first=True))
    script_got = bool(chain_windows.windows(script_gold, script_out, WORDS, 0, first=True))
    assert script_got is ascii_got
    assert script_got is match
    # Cross-script (ASCII claim vs non-ASCII page) also matches the non-flagged path exactly.
    cross_new = bool(chain_windows.windows(ascii_gold, script_out, WORDS, 0, first=True))
    cross_old = _old_exists(ascii_gold, script_out, WORDS, 0)
    assert cross_new is cross_old


# --- 7. Differential on fixture suite (present / absent)


def test_differential_fixture_suite_present_absent() -> None:
    fixtures = [
        t for t in fixture_tests() if t.test_type in ("present", "absent") and t.output_type == "html"
    ]
    assert fixtures
    diffs = []
    for t in fixtures:
        text = t.args.get("content", {}).get("text", "")
        # Test positive (itself), negative (unrelated page), and partial (first half dropped).
        pages = [f"<p>{text}</p>", "<p>unrelated filler text 98765</p>"]
        if len(text) > 8:
            pages.append(f"<p>{text[: len(text) // 2]}</p>")
        for page_html in pages:
            [v_new] = compare.score({"html": page_html}, [t])
            saved = chain_windows.EXISTENCE_BY_FLAGS
            chain_windows.EXISTENCE_BY_FLAGS = False
            try:
                [v_old] = compare.score({"html": page_html}, [t])
            finally:
                chain_windows.EXISTENCE_BY_FLAGS = saved
            if v_new.result != v_old.result:
                diffs.append((t.id, t.test_type, page_html[:40], v_old.result, v_new.result))
    assert not diffs, diffs[:10]


# --- 8. _search_k0 vs general flagged DP parity audit


@pytest.mark.parametrize(
    "label,gold_text,html,point",
    [
        # 1. Wrap-hyphen (`kind == "w"`) deleted at bonded position `b[j].bond`
        ("wrap_hyphen_at_bond", "w0x-\ny0", "<p>start w0xy0 end</p>", "Cased"),
        # 2. Free blank (`kind == "s"`) beside a bonded token
        ("free_space_at_bond", "10 mg", "<p>10mg</p>", WORDS),
        # 3. Multi-codepoint ligature / run-fold (`_spells`) at k=0
        ("run_fold_ligature", "ﬁle", "<p>file</p>", WORDS),
        ("run_fold_reverse", "file", "<p>ﬁle</p>", WORDS),
        # 4. Caps / plain-char fast path in _k0_step vs sub()
        ("caps_fold", "Alpha", "<p>ALPHA</p>", WORDS),
        # 5. Bonded gold token with free raised mark inside output
        ("free_mark_inside_bonded", "12mg", "<p>12<sup>1</sup>mg</p>", WORDS),
        # 6. Glued letter run with free break/mark between letters
        ("glued_run_with_free_mark", "ab", "<p>a<sup>1</sup>b</p>", WORDS),
        # 7. Bundle deletion guard (space_charged=False skips _search_k0 anyway)
        ("plain_word_k0", "total due", "<p>prefix total due suffix</p>", WORDS),
    ],
)
def test_k0_vs_flagged_dp_parity(label: str, gold_text: str, html: str, point: str) -> None:
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    new_hit = bool(chain_windows.windows(gold_toks, out_toks, point, 0, first=True))
    old_hit = _old_exists(gold_toks, out_toks, point, 0)
    assert new_hit is old_hit, f"{label}: flagged={new_hit} vs k0={old_hit}"


def test_k0_flagged_collapses_starts_on_free_runs() -> None:
    html = "<p>" + "<sup>1</sup> " * 300 + "target</p>"
    gold_toks = chain.tokens_of_gold("target")
    out_toks = chain.tokens_of_output(html)
    a = chain.align.cells(gold_toks, WORDS, gold=True)
    b = chain.align.cells(out_toks, WORDS, gold=False)
    from omni_parse_bench.chain.flags import Flags

    fl = Flags(b, out_toks, None, a, None)
    work.reset()
    flagged_res = search.search(a, b, 0, whole=False, osa=True, collapse=True, flags=fl, early_exit=fl.stands)
    flagged_states = work.snapshot().get("search_states", 0)
    assert any(fl.stands(st, c) for st, _, c in flagged_res)

    work.reset()
    k0_res = search.search(a, b, 0, whole=False, osa=True)
    k0_states = work.snapshot().get("search_states", 0)
    assert k0_res
    assert flagged_states <= k0_states


# --- 9. Deterministic tie-break keeps collect_windows slicing exact and linear


def test_collect_windows_ties_keep_slicing_and_pass() -> None:
    struck_blob = "<s>x</s> " * 600
    html = f"<p>{'z ' * 500}{struck_blob}{'z ' * 500}<s>x</s>ab cd ef gh ij kl {'z ' * 500}</p>"
    spec = {
        "id": "o_ties",
        "test_type": "order",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {
            "before": {"text": "ab cd ef", "max_diffs": 1},
            "after": {"text": "gh ij kl", "max_diffs": 0},
        },
        "settings": {},
    }
    [t] = gold_tests.parse("p", {"tests": [spec]})
    work.reset()
    [v] = compare.score({"html": html}, [t], enforce_work=False)
    states = work.snapshot().get("search_states", 0)
    assert v.result == "pass", v.why
    assert states < 1000, f"expected linear sliced search, got {states} states"


@given(
    claim_parts=st.lists(st.sampled_from(["a", "ab", "b", "aa"]), min_size=2, max_size=4),
    leading_marker=st.booleans(),
    body_parts=st.lists(
        st.sampled_from(["a", "aa", "ab", "b", "<s>x</s>", "<s>a</s>", "<sup>1</sup>", "1.", "2."]),
        min_size=4,
        max_size=12,
    ),
    glued=st.lists(st.booleans(), min_size=12, max_size=12),
    k=st.sampled_from([0, 1, 2]),
)
@settings(max_examples=200, deadline=None)
def test_collect_windows_sliced_equals_whole_property(
    claim_parts: list[str],
    leading_marker: bool,
    body_parts: list[str],
    glued: list[bool],
    k: int,
) -> None:
    claim = ("1. " if leading_marker else "") + " ".join(claim_parts)
    body = "".join(p + ("" if g else " ") for p, g in zip(body_parts, glued, strict=False))
    html = f"<p>{body}</p>"
    a = chain.align.cells(chain.tokens_of_gold(claim), WORDS, gold=True)
    out = chain.tokens_of_output(html)
    b = chain.align.cells(out, WORDS, gold=False)
    saved = (search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE)
    try:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 10**9, 0.0
        whole = list(search.collect_windows(a, b, out, k, whole=False, early_stop=False).items())
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 0, 1.0
        sliced = list(search.collect_windows(a, b, out, k, whole=False, early_stop=False).items())
    finally:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = saved
    assert sliced == whole


def test_collect_windows_ties_metamorphic_keep_and_flip() -> None:
    def _order_test(before_text: str, after_text: str, before_k: int = 1, after_k: int = 0):
        spec = {
            "id": "o_mr",
            "test_type": "order",
            "output_type": "html",
            "derivation": "publisher_markup",
            "tags": [],
            "args": {
                "before": {"text": before_text, "max_diffs": before_k},
                "after": {"text": after_text, "max_diffs": after_k},
            },
            "settings": {},
        }
        return gold_tests.parse("p", {"tests": [spec]})[0]

    core = "<s>x</s>ab cd ef gh ij kl"
    lo_html = f"<p>{'z ' * 50}{core} {'z ' * 50}</p>"
    hi_html = f"<p>{'z ' * 1050}{core} {'z ' * 1050}</p>"
    t_fwd = _order_test("ab cd ef", "gh ij kl", 1, 0)
    t_rev = _order_test("gh ij kl", "ab cd ef", 0, 1)

    # Keep across _SLICE_MIN_CELLS boundary (verdict and windows agree).
    [v_lo] = compare.score({"html": lo_html}, [t_fwd], enforce_work=False)
    [v_hi] = compare.score({"html": hi_html}, [t_fwd], enforce_work=False)
    assert v_lo.result == v_hi.result == "pass"

    # Flip when swapping before/after on the >2000-cell tie page (not bounded:).
    [v_flip] = compare.score({"html": hi_html}, [t_rev], enforce_work=False)
    assert v_flip.result == "fail"
    assert not v_flip.why.startswith(f"{compare.BOUNDED}: ")

    # Keep across numeral scripts on the >2000-cell tie page.
    base_before, base_after = "ab 12 cd", "ef 34 gh"
    t_num = _order_test(base_before, base_after, 1, 0)
    for name, digits in DIGIT_SCRIPTS.items():
        tr = str.maketrans("0123456789", digits)
        pair = f"{base_before.translate(tr)} {base_after.translate(tr)}"
        num_html = f"<p>{'z ' * 1050}<s>x</s>{pair} {'z ' * 1050}</p>"
        t_scr = _order_test(base_before.translate(tr), base_after.translate(tr), 1, 0)
        [v_scr] = compare.score({"html": num_html}, [t_scr], enforce_work=False)
        assert v_scr.result == "pass", f"{name}: {v_scr.why}"
        assert t_num.test_type == t_scr.test_type


