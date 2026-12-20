"""Deterministic line-count work bounds and linear scaling (D3; laws.md "Work is bounded in the page",
"Work stays within the bound"; chain.md "Cost of a page", "Free cells in a window")."""

import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import chain, score, work
from omni_parse_bench.chain import search
from omni_parse_bench.chain.cell_build import roles
from omni_parse_bench.chain.cell_build.cell import Cells
from omni_parse_bench.chain.cuts import cut_parts
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import ops, schema, text_claims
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
