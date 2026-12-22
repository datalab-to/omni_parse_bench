"""Deterministic line-count work bounds and linear scaling (D3; laws.md "Work is bounded in the page",
"Work stays within the bound"; chain.md "Cost of a page", "Free cells in a window")."""

import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support.matching import collect_windows_reference
from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import chain, score, work
from omni_parse_bench.chain import search
from omni_parse_bench.chain.cell_build import roles
from omni_parse_bench.chain.cell_build.cell import Cell, Cells
from omni_parse_bench.chain.cuts import cut_parts
from omni_parse_bench.chain.flags import Flags
from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import WORD, Token
from omni_parse_bench.scorers.unit_tests import compare, ops, schema, text_claims
from omni_parse_bench.scorers.unit_tests import tests as gold_tests

# --- Reader + search deterministic work bounds

WORK_CASES = {
    "full-width bars": "<p>" + "｜ " * 8000 + "</p>",
    "fraction chain": "<p>" + "1/" * 20000 + "1</p>",
    "repeated words": "<p>" + "lorem ipsum dolor sit amet " * 4000 + "</p>",
    "one symbol per cluster": "<p>" + "§" * 100000 + "</p>",
}


@pytest.mark.parametrize("name", WORK_CASES)
def test_reader_and_search_work_is_linear_in_the_input(name):
    html = WORK_CASES[name]
    work.BREACHES.clear()
    work.reset()
    toks = chain.tokens_of_output(html)
    read = work.snapshot()
    gold = chain.tokens_of_gold("dolor sit amet lorem ipsum")
    work.reset()
    chain.windows(gold, toks, chain.WORDS, 2)
    search_snap = work.snapshot()
    chars = len(html)
    assert read.get("diff_cells", 0) <= 100 * chars
    assert read.get("emit_runs", 0) <= 2 * chars
    assert search_snap.get("search_states", 0) <= 40 * chars
    assert not work.BREACHES, work.BREACHES


def test_a_search_over_its_bound_raises_where_enforced_and_is_listed_where_not():
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        work.check_search(10, 10, 10**9)
    assert not work.check_search(10, 10, 5)
    with work.enforcing(False):
        work.BREACHES.clear()
        assert work.check_search(10, 10, 10**9)
        assert work.check_search(10, 10, 2 * 10**9)
        assert [b.split(":")[0] for b in work.BREACHES] == ["search work over its bound"]
        work.BREACHES.clear()


# --- Free-run work bound


def _free_run_steps(n: int) -> int:
    test = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "17", "max_diffs": 0}},
        "settings": {},
    }
    page = "<p>" + " ".join(f"<sup>{100 + i % 900}</sup>" for i in range(n)) + "</p>"
    before = work.snapshot().get("search_states", 0)
    [verdict] = score({"html": page}, gold_tests.parse("p", {"tests": [test]}))
    assert verdict.result == "fail"
    return work.snapshot().get("search_states", 0) - before


def test_a_page_of_raised_marks_costs_a_few_steps_per_mark(monkeypatch):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    n = 4000
    steps = _free_run_steps(n)
    assert 0 < steps < 3 * search.FREE_RUN * n


def test_the_work_grows_with_the_page_not_with_its_square(monkeypatch):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    small, large = _free_run_steps(1000), _free_run_steps(4000)
    assert small > 0 and large < 6 * small


# --- Cut-readings work


KHMER = "ហ៎សញ្ញប៊្យីរតរខលាត្បៀ ខខិលកាករសសអកកប់ស្យហតដ្ឋិរបខលាត្បៀហងរ៍០០០០ខខិត្រេអ ខូហ៊ំខូដឈ៌ប៊្យីរហងរ៍ត្រេអ"


def test_a_cut_never_falls_inside_a_grapheme_cluster():
    for line in (KHMER, KHMER * 20, "สวัสดีครับ ทุกคน" * 20, "नमस्ते दुनिया" * 20):
        out = chain.tokens_of_output(f"<p>{line}</p>")
        marks = "\u17b6\u17bb\u17c6\u17cb\u0e31\u0e34\u093e\u0947"
        assert all(alt[0].text[:1] not in marks for _, alt in cut_parts(out))


@pytest.mark.parametrize("copies", [1, 10, 40])
def test_the_cut_readings_of_a_line_of_marks_do_not_grow_with_its_marks(copies):
    out = chain.tokens_of_output(f"<p>{KHMER * copies}</p>")
    assert len(cut_parts(out)) <= len(out)


def test_a_code_still_has_its_cut_readings():
    out = chain.tokens_of_output("<p>x·5 and m/s2 and x%5</p>")
    assert cut_parts(out)


# --- Long-page glued-gap work


def _grade_repeat(page: str) -> list[str]:
    g = gold_tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "no_excess_repeats",
                    "output_type": "html",
                    "derivation": "text_layer",
                    "tags": [],
                    "args": {"content": {"text": page}},
                    "settings": {"min_run": 16},
                }
            ]
        },
    )
    return [score({"html": h}, g)[0].result for h in (f"<p>{page}</p>", f"<p>{page} {page}</p>")]


def _norm_reads(words: int, monkeypatch) -> int:
    tag = uuid.uuid4().hex[:6]
    page = " ".join(f"w{tag}{i}" for i in range(words))
    calls = []
    real = roles.norm_read
    monkeypatch.setattr(roles, "norm_read", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    assert _grade_repeat(page) == ["pass", "fail"]
    return len(calls)


def test_the_glued_reading_of_a_gap_is_made_once_per_pair_of_neighbours(monkeypatch):
    n = 300
    assert _norm_reads(n, monkeypatch) <= 2 * n + 20


def test_the_work_is_linear_in_the_words(monkeypatch):
    small, large = _norm_reads(200, monkeypatch), _norm_reads(400, monkeypatch)
    assert large <= 2.2 * small


# --- Optional-reading bounds


CAP = 200_000
SIZES = (5_000, 10_000, 20_000)
LINES_A_CHAR = 900


def _optional_page(unit: str, chars: int) -> str:
    return "<p>" + unit * (chars // len(unit)) + "Smith and Jones</p>"


@pytest.mark.parametrize(
    "unit",
    [
        "w <s>x</s> ",
        "w <del>one two three four five</del> ",
        "A B ",
        "1 2 3 4 5 6 7 8 9 | ",
        "w 1 2 <s>x</s> ",
        "A<sup>12</sup> ",
        "w <sup>abcd</sup> x [1234] ",
        "a\u00b2\u00b3 <s>x</s> 1 2 ",
    ],
)
def test_a_page_of_optional_readings_at_every_word_costs_linear_work(unit):
    def read(page: str) -> None:
        chain.readings._read_output.cache_clear()
        chain.tokens_of_output(page)

    assert_linear_work(lambda n: lambda: read(_optional_page(unit, n)), sizes=SIZES, per_unit=LINES_A_CHAR)
    read(_optional_page(unit, CAP))


# --- Cached reading reuse


def test_repeated_claims_reuse_alternate_newspaper_readings_and_cells(monkeypatch):
    html = "<p>" + "entry ......... value and 12<sup>3</sup> " * 40 + "</p>"
    out = chain.tokens_of_output(html)
    gold = chain.tokens_of_gold("entry value")
    original = chain.align.build.cells
    builds = []

    def counted(tokens, point, **kwargs):
        if not kwargs["gold"]:
            builds.append(id(tokens))
        return original(tokens, point, **kwargs)

    monkeypatch.setattr(chain.align.build, "cells", counted)
    with chain.page_run():
        first = chain.windows(gold, out, chain.WORDS)
        count = len(builds)
        second = chain.windows(gold, out, chain.WORDS)
    assert first == second
    assert count > 0
    assert len(builds) == count


def test_cached_readings_stay_unchanged_across_claims():
    out = chain.tokens_of_output("<p>entry ....... value 12<sup>3</sup></p>")
    with chain.page_run():
        chain.windows(chain.tokens_of_gold("entry value"), out, chain.WORDS)
        page = chain.readings.PAGE_RUN.get()
        cached = {key: value for key, value in page.items() if key[0] == "leader_blanked"}
        assert {key[0] for key in cached} == {"leader_blanked"}
        snapshots = {key: repr(value) for key, value in cached.items()}
        chain.windows(chain.tokens_of_gold("value"), out, chain.WORDS)
        for key, value in cached.items():
            with witness_check(locals()):
                assert page[key] is value
            with witness_check(locals()):
                assert repr(value) == snapshots[key]


def test_cells_keep_optional_forks_and_cache_fields_when_wrapped():
    original = Cells([], ((0, 1, 2),))
    copied = Cells(original)
    assert copied.forks == original.forks
    assert copied.signed_exp is None
    assert copied.group_bounds is None
    copied.signed_exp = [(0, "+2")]
    assert original.signed_exp is None


# --- Digit-dense linear work


def _found_in(gold: str, page: str, k: int):
    v = views.html(f"<p>{page}</p>")
    return lambda: text_claims.found(schema.Text(gold, k), v)[0]


@pytest.mark.parametrize("last, want", [("Total due 41.5 0 50", False), ("Totl due 41.50", True)])
def test_many_near_copies_of_a_short_gold_cost_work_linear_in_the_copies(last, want, monkeypatch):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)

    def call(copies: int):
        page = " ".join(["Total due 41.5 0 50"] * (copies - 1) + [last])
        return _found_in("Total due 41.50", page, 2)

    assert_linear_work(call, sizes=(500, 1000, 2000), per_unit=33_000)
    assert call(3000)() is want


@pytest.mark.parametrize("good", [False, True])
def test_a_long_digit_dense_gold_on_a_long_page_costs_work_linear_in_the_page(good, monkeypatch):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    numbers = [f"{i * 37 % 1000:03d}" for i in range(100)]
    gold = " ".join(numbers)
    split = " ".join(numbers[:-1] + [numbers[-1][:2] + " " + numbers[-1][2:]])

    def call(copies: int):
        last = gold.replace(" ", " a ", 30) if good else split
        page = numbers[-1] + " " + " ".join([split] * (copies - 1) + [last])
        return _found_in(gold, page, 60)

    assert_linear_work(call, sizes=(12, 25, 49), per_unit=610_000)
    assert call(50)() is good


# --- Join-site bounded work


def test_a_long_page_with_a_symbol_and_number_across_breaks_is_read_in_bounded_work():
    def read(n: int) -> None:
        page = "<p>" + "Alpha beta gamma delta. " * 40 + "</p><p>1.1</p>" * n
        with chain.page_run():
            out = chain.tokens_of_output(page)
            for gold in ("Alpha beta", "gamma delta", "delta. 1.1", "absent words here"):
                chain.windows(chain.tokens_of_gold(gold), out, chain.WORDS)

    assert_linear_work(lambda n: lambda: read(n), sizes=(300, 600, 1500), per_unit=7000)


# --- Million-character word memory (`cpu_relative`)

CHILD = """
import resource, sys
sys.path.insert(0, {root!r})
from omni_parse_bench.scorers.unit_tests import ops
ops.match_math('x^2 + y', '<p>$x^2 + y$</p><p>$xx$</p>')
scale = 1 if sys.platform == 'darwin' else 1024
base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale
ops.match_math('x^2 + y', '<p>$x^2 + y$</p><p>$' + 'x' * {n} + '$</p>')
print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale - base)
"""


def _grown_by(n: int) -> int:
    code = CHILD.format(root=str(Path(ops.__file__).parents[3]), n=n)
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600)
    assert out.returncode == 0, f"exit {out.returncode}: " + out.stderr[-200:].replace("\n", " | ")
    return int(out.stdout.split()[-1])


@pytest.mark.cpu_relative
def test_a_million_character_word_and_its_memory_stay_fast_and_linear():
    half, full = _grown_by(1_000_000), _grown_by(2_000_000)
    print(f"MEMNUM half {half} full {full}")
    assert full <= 4 * half, f"half {half} full {full}"
    assert full < 1_000_000_000, f"full {full}"


# --- Search bound enforcement, inner-loop closures, anchor indexing, and early exits


def _present_or_absent_test(test_type: str, text: str, max_diffs: int = 0) -> gold_tests.Test:
    spec = {
        "id": "t1",
        "test_type": test_type,
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": max_diffs}},
        "settings": {},
    }
    [t] = gold_tests.parse("p", {"tests": [spec]})
    return t


def test_an_early_exit_does_not_fire_at_a_fork_midpoint():
    """An early exit never accepts a fork midpoint that `flags.stands` rejects (D3; chain.md)."""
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


def test_a_tied_window_list_search_over_the_bound_fails_with_bounded_prefix(monkeypatch):
    """A tied window-list search over the cell-pair bound raises and scores as `bounded:` (laws.md)."""
    html = f"<p>{'a ' * 1100}</p>"
    gold_toks = chain.tokens_of_gold("a a a")
    out_toks = chain.tokens_of_output(html)
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 1)
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        chain.windows(gold_toks, out_toks, chain.WORDS, 4, first=False)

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


@pytest.mark.parametrize("test_type", ["present", "absent"])
def test_a_lowered_search_bound_fails_with_bounded_prefix(monkeypatch, test_type: str):
    """Exceeding a lowered search bound fails both `present` and `absent` with `bounded:` (laws.md)."""
    t = _present_or_absent_test(test_type, "alpha beta", max_diffs=0)
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 0)
    [v] = compare.score({"html": "<p>alpha beta gamma</p>"}, [t], enforce_work=False)
    assert v.result == "fail"
    assert v.why.startswith(f"{compare.BOUNDED}: ")
    assert not v.why.startswith(compare.SCORER_ERROR)


def test_row_closure_stops_at_the_bound_inside_its_inner_loop(monkeypatch):
    """`search._Rows.close` raises as soon as its inner loop crosses the search bound (laws.md)."""
    b = [Cell("\n", "b", i, True, True, True, 0) for i in range(100)]
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 1)
    dp = search._Rows(b, 0, True, m=0)
    # bound = 1 * (0 + 1) * (100 + 1) = 101; 50 starts each walking up to 64 free cells exceeds it.
    row = {j: {j: 0} for j in range(50)}
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        dp.close(row, cap=64)
    assert dp.states == dp.bound + 1


def test_exact_search_closure_stops_at_the_bound_inside_its_inner_loop():
    """`search._k0_close` raises as soon as its inner loop crosses the search bound (laws.md)."""
    b = [Cell("\n", "b", i, True, True, True, 0) for i in range(100)]
    row = {j: {j: None} for j in range(50)}
    bound = 10
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        search._k0_close(row, b, [0] * len(b), {}, {}, cap=64, states=0, bound=bound, m=0)


def test_building_the_anchor_index_counts_and_bounds_its_cells(monkeypatch):
    """Building the anchor index counts visited cells and enforces the cell-pair bound (laws.md)."""
    b = [Cell("a", "c", i, True, True, False, 0) for i in range(2500)]
    work.reset()
    search._build_anchor_index(b, m=5)
    assert work.snapshot().get("anchor_index_cells", 0) == 2500
    monkeypatch.setitem(work.BOUNDS, "states_per_cell_pair", 0)
    with pytest.raises(work.WorkBoundExceeded, match="search work over its bound"):
        search._build_anchor_index(b, m=5)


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
        # Long noisy dots/letters with a large edit budget (pruned by lower bound)
        (
            "<p>" + (". , - a b c d e f " * 2_800) + "</p>",
            "Quarterly financial report consolidated balance sheet summary.",
            19,
            False,
        ),
    ],
    ids=["long_ascii_k4", "k0_opt", "marker_50k", "multi_script_50k", "noisy_pruned"],
)
def test_repetitive_50k_outputs_stay_within_the_search_bound(
    html: str, claim: str, k: int, must_run_dp: bool
):
    """Repetitive 50k-character outputs stay within the search state bound without exceeding it (laws.md)."""
    gold_toks = chain.tokens_of_gold(claim)
    out_toks = chain.tokens_of_output(html)
    a = chain.align.cells(gold_toks, chain.WORDS, gold=True)
    b = chain.align.cells(out_toks, chain.WORDS, gold=False)
    bound = work.BOUNDS["states_per_cell_pair"] * (len(a) + 1) * (len(b) + 1)
    work.reset()
    with work.enforcing(True):
        got = chain.windows(gold_toks, out_toks, chain.WORDS, k, first=True)
    states = work.snapshot().get("search_states", 0)
    assert got == []
    assert states <= bound
    if must_run_dp:
        assert states > 0


@given(
    claim=st.text(alphabet="abcde12345 ", min_size=1, max_size=16),
    page=st.text(alphabet="abcde12345 ", min_size=1, max_size=40),
    k=st.integers(min_value=0, max_value=4),
)
@settings(max_examples=150, deadline=None)
def test_the_existence_search_agrees_with_scanning_all_windows(claim: str, page: str, k: int):
    """Lower-bound pruning and early exit in `first=True` agree with `collect_windows` (D3; chain.md)."""
    gold_toks = chain.tokens_of_gold(claim)
    out_toks = chain.tokens_of_output(f"<p>{page}</p>")
    if not gold_toks or not out_toks:
        return
    fast_hit = bool(chain.windows(gold_toks, out_toks, chain.WORDS, k, first=True))
    ref_hit = bool(collect_windows_reference(gold_toks, out_toks, chain.WORDS, k, first=True))
    assert fast_hit is ref_hit


def test_the_existence_early_exit_stops_before_scanning_the_whole_page():
    """Passing `early_exit=flags.stands` returns a valid match with fewer states than scanning all (D3)."""
    target = "unique sentinel phrase"
    gold_toks = chain.tokens_of_gold(target)
    # Use k=1 with trailing noise so row m runs dp.close across the page unless early_exit stops it.
    tail = " ".join(f"filler{i}" for i in range(80))
    out_toks = chain.tokens_of_output(f"<p>{target} {tail}</p>")
    a = chain.align.cells(gold_toks, chain.WORDS, gold=True)
    b = chain.align.cells(out_toks, chain.WORDS, gold=False)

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
