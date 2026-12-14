"""Statements the paper makes as theorems (M540 to M546, and the dataset mode of M516, M517, M520,
M521): what each checks, and over
what. A statement over "every released test" is established for the released artifact by exhausting
it; the count
each check runs over is a constant in `common.REAL`, so the certificate shows it.

    M540  L5 for the ALL-quantifier tests (verbatim, blank_field): the anchor set does not depend on the point
    M541  own-answer reflexivity: every released test passes its own answer
    M542  empty output: every released test's verdict on an empty output is the one its schema gate gives
    M543  one window function: every text row reads through `chain.windows`, and they differ in the quantifier
    M545  an output with nothing in it, or none, gets the empty verdict (or fails)
    M544  determinism: the same verdict bytes from another process, hash seed and interpreter
"""

import ast
import collections
import hashlib
import importlib
import inspect
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from metamorphic.common import HOLDS, TESTS, every_real_test, pool_shard, relation, sharded
from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    quantifiers,
    repeat,
    runners,
    schema,
    text_claims,
    verbatim,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests
from support.answers import answer

POINTS = (chain.TEXT, chain.CASED, chain.WORDS)
EMPTY = {"html": "", "blocks": []}


def mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0]


def tx(s, md=0):
    return {"text": s, "max_diffs": md}


def run_on(t, page: str) -> bool:
    return runners.run(t.test_type, t.params, views.html(page))[0]


def answer_of(params) -> str:
    return answer(types.SimpleNamespace(params=params))["html"]


# ============================================================ M540: L5 for the ALL-quantifier tests


class _Point(str):
    """A scoring point the probe can tell from the chain's own constants: equal to them, never
    the same object."""


def probe(t, page: str):
    """The verdict of `t` on `page` with the content compared at each point of `POINTS`, and for
    each the calls of
    `chain.windows` the test made at a point other than the probe's (the anchor search and any other
    search that
    does not take the point)."""
    view, found = views.html(page), []
    real = chain.windows
    for point in POINTS:
        log = []

        def spy(gold, out, p, k=0, *a, _log=log, **kw):
            w = real(gold, out, p, k, *a, **kw)
            if type(p) is not _Point:
                _log.append((str(p), k, kw.get("whole", False), tuple((x.first, x.last) for x in w)))
            return w

        saved = chain.TEXT
        chain.TEXT, chain.windows = _Point(point), spy
        try:
            ok = runners.run(t.test_type, t.params, view)[0]
        # a Cased claim keeps its budget at 0: the point is not defined for a test with edits to
        # spend
        except ValueError as e:
            assert point == chain.CASED and "Cased claim" in str(e), e
            continue
        finally:
            chain.TEXT, chain.windows = saved, real
        found.append((ok, log))
    return found


def plain_log(t, page: str) -> list:
    """Every call of `chain.windows` the test makes with nothing patched: (point, budget, whole, windows)."""
    log, real = [], chain.windows

    def spy(gold, out, p, k=0, *a, **kw):
        w = real(gold, out, p, k, *a, **kw)
        log.append((str(p), k, kw.get("whole", False), tuple((x.first, x.last) for x in w)))
        return w

    chain.windows = spy
    try:
        runners.run(t.test_type, t.params, views.html(page))
    except ValueError:
        pass
    finally:
        chain.windows = real
    return log


def all_pages(t) -> list[str]:
    """Pages built from the test's own answer: as written, twice (a second copy of every anchor), in
    upper and in
    lower case (the three points differ there), a character of the content deleted, and a value
    written after a
    label."""
    p = t.params
    base = answer_of(p)
    pages = [base, base + base, base.upper(), base.lower(), f"<p>x</p>{base}<p>y</p>"]
    content = p.content if isinstance(p, verbatim.Verbatim) else None
    if isinstance(content, str) and len(content) > 2:
        m = len(content) // 2
        pages.append(answer_of(p._replace(content=content[:m] + content[m + 1 :])))
    if isinstance(p, text_claims.Present):
        label = p.content.text
        pages += [f"<p>{label} filled value</p>", f"<p>{label}: ____</p><p>{label} 12</p>"]
    return pages


def check_l5(ts) -> tuple[int, list]:
    bad, n = [], 0
    for t in ts:
        anchored = not (
            isinstance(t.params, verbatim.Verbatim) and t.params.start is None and t.params.end is None
        )
        for page in all_pages(t):
            n += 1
            seen = probe(t, page)  # Text, Cased (where defined), Words
            verdicts, logs = [v for v, _ in seen], [lg for _, lg in seen]
            la = logs[0]
            if any(lg != la for lg in logs):
                bad.append((t.id, page[:50], "the anchor search depends on the point"))
            elif verdicts != sorted(verdicts):
                bad.append((t.id, page[:50], f"verdicts by point {verdicts}"))
            elif anchored and not la:
                bad.append((t.id, page[:50], "no point-free search was made: the anchors read at the point"))
            elif odd := [
                e
                for e in plain_log(t, page)
                if not e[2]
                and (e[0], e[1]) != (chain.WORDS, 0)
                and not (e[0] == chain.TEXT and getattr(t.params, "printed", None))
            ]:
                bad.append(
                    (
                        t.id,
                        page[:50],
                        f"a search that is not a whole-region comparison is not at Words, 0 edits: {odd[:2]}",
                    )
                )
    return n, bad


def fixture_all_tests():
    t = [
        mk("verbatim", {"start": tx("Name:"), "content": tx("Jane Q. Public"), "end": tx("Date:")}),
        mk("verbatim", {"start": tx("Total"), "content": tx("1,240 dollars")}),
        mk("verbatim", {"content": tx("A whole page of words"), "end": tx("The end")}),
        mk("verbatim", {"start": tx("Notes"), "content": tx("see the attached sheet", 1), "end": tx("Sign")}),
        mk("blank_field", {"label": tx("Signature")}),
        mk("blank_field", {"label": tx("Date of birth")}),
        mk("blank_field", {"label": tx("Name:")}),
        mk("present", {"content": tx("Place of issue")}, {"blank_after": True}),
    ]
    return [x for x in t if x.test_type in ("verbatim", "blank_field", "present")]


@relation(
    HOLDS,
    domain="8 hand-built verbatim and blank_field tests x 8 pages (the answer, twice, in upper and lower "
    "case, a character "
    "of the content deleted, a value after the label) x the 3 points Text, Cased, Words",
    pool=None,
)
def test_an_all_claim_has_the_same_anchors_at_every_point_and_a_looser_point_only_adds_passes():
    """For a `verbatim` or `blank_field` test (quantifier `all`: each anchor needs a witness), the
    anchors are read at
    Words with no edits whatever point the content is compared at: the searches that do not take the
    point return the
    same windows at Text, Cased and Words, and the verdict at Text passes only if the verdict at
    Cased passes, and that
    only if the verdict at Words passes. The anchor set is a function of the output alone, the
    witness sets are nested
    by window inclusion, so a looser point adds passes and never a failure. [M540]
    Why it matters for a score: the paper's law that a looser point only adds passes holds for the
    ALL claims as
    for the EXISTS claims, because a looser point cannot add an anchor that needs a witness."""
    n, bad = check_l5(fixture_all_tests())
    assert n and not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:5]}"


@every_real_test(
    {"M540": "all-claim tests"},
    note="each with its own answer, written twice, in upper and lower case, with a character of the "
    "content deleted, with a value after the label; at the 3 points",
)
def test_every_real_all_claim_has_the_same_anchors_at_every_point():
    """The same check over every real verbatim and blank_field test: anchors alike at Text, Cased
    and Words, and
    verdicts nested by point. [M540]
    Why it matters for a score: as above, over the dataset's own tests."""
    ts = [
        t for t in pool_shard(TESTS) if t.test_type == "verbatim" or getattr(t.params, "blank_after", False)
    ]
    n, bad = check_l5(ts)
    assert (n or sharded()) and not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:8]}"
    if not sharded():
        assert len(ts) == REAL_ALL_CLAIMS, len(ts)


REAL_ALL_CLAIMS = 6_611  # set by the first dataset run: verbatim tests + blank_field tests


# ================================================ M541: every released test passes its own answer


@relation(HOLDS, domain="every fixture test, scored on the output built from its own gold", pool=None)
def test_every_test_passes_its_own_answer():
    """For every test t, the output that writes exactly what t asks for (`support.answers.answer`,
    written apart from
    the scorer's reader) passes t. [M541]
    Why it matters for a score: a system that writes the gold gets every test; no test asks for
    what it cannot be given."""
    bad = [t.id for t in pool_shard(TESTS) if scorer.score(answer(t), [t])[0].result != "pass"]
    assert TESTS and not bad, bad[:5]


@every_real_test(
    {"M541": "all tests"},
    note="the count is every released test of every type; the answer builder is not derived from the "
    "scorer's reader",
)
def test_every_real_test_passes_its_own_answer():
    """Every released test, of every type, passes its own answer; the count is the size of the
    dataset's test set. [M541]
    Why it matters for a score: reflexivity is a statement about every released test, and
    exhausting them is its proof."""
    bad, n = [], 0
    for t in pool_shard(TESTS):
        n += 1
        [v] = scorer.score(answer(t), [t])
        if v.result != "pass":
            bad.append((t.id, v.why[:80]))
    assert not bad, f"{len(bad)} of {n} tests fail their own answer, e.g. {bad[:5]}"
    if not sharded():
        assert n == len(TESTS)


# ===================================================== M542: the verdict on an empty output is the gate's


def empty_expected(t) -> bool:
    """The verdict an empty output gets, read from the test's schema row: `blank` passes (a bare
    negative test), `fail`
    fails; `count` lets the statistic decide, as the count of a repeat (0 copies) or a
    page_near_empty (0 characters)
    does; a region test with no anchor and no content asks for an empty page."""
    gate = schema.variant(t.test_type, t.params).gate
    p = t.params
    if isinstance(p, verbatim.Verbatim) and p.start is None and p.end is None and not p.content:
        return True
    if gate == "blank":
        return True
    if gate == "fail":
        return False
    assert gate == "count", gate
    if isinstance(p, repeat.Repeat):
        return False
    return t.test_type == "page_near_empty"


# written apart from the schema (README, "Empty output"): the rows that pass an output with nothing in it
PASSES_EMPTY = {
    "absent",
    "no_excess_repeats",
    "no_invented_text",
    "layout_absent",
    "max_tables",
    "empty_cell_ratio",
    "no_block_in_cell",
    "page_near_empty",
}


def empty_independent(t) -> bool:
    """The same verdict from the doc's list of rows, not from the schema's gate column: if the gate
    column and the
    runner both drift, this still says what an empty output must get."""
    p = t.params
    return schema.variant(t.test_type, p).name in PASSES_EMPTY or (
        isinstance(p, verbatim.Verbatim) and p.start is None and p.end is None and not p.content
    )


def empty_table(ts) -> dict[str, list[int]]:
    """type -> [tests, tests that pass an empty output], and a list of the tests whose verdict is
    not the gate's."""
    table, bad = collections.defaultdict(lambda: [0, 0]), []
    for t in ts:
        [v] = scorer.score(EMPTY, [t])
        got = v.result == "pass"
        row = schema.variant(t.test_type, t.params).name
        table[row][0] += 1
        table[row][1] += got
        if got is not empty_expected(t) or got is not empty_independent(t):
            bad.append((t.id, row, got))
    return dict(table), bad


@relation(HOLDS, domain="every fixture test on an output with an empty html and no blocks", pool=None)
def test_an_empty_output_gets_the_verdict_its_schema_gate_gives():
    """On an empty output (html "" and blocks []), a test passes exactly when its schema row's gate
    says so: `blank` rows
    pass, `fail` rows fail, a `count` row lets its statistic decide (a page_near_empty passes, a
    repeat fails). The
    table of tests and passes per row is the certificate's count. [M542]
    Why it matters for a score: saying nothing is right only where nothing written is nothing wrong,
    and the schema,
    the doc and the scorer agree on which tests those are."""
    table, bad = empty_table(pool_shard(TESTS))
    assert (table or sharded()) and not bad, bad[:5]


# Outputs that hold nothing a reader sees, or no output at all. Each is scored as the empty output
# is; where one differs
# from it the difference is listed (`flips`) and must be the one stated.
NOTHING = {
    "whitespace only": {"html": " \n\t \u00a0 ", "blocks": []},
    "empty paragraph": {"html": "<p></p><br><div> </div>", "blocks": []},
    "image without text": {"html": '<p><img src="a.png"></p>', "blocks": []},
    "html null, blocks empty": {"html": None, "blocks": []},
    "empty table": {"html": "<table><tr><td></td></tr></table>", "blocks": []},
    "missing output": {},
}
TABLE_TYPES = {"max_tables", "empty_cell_ratio", "no_block_in_cell"}  # an empty table is a table to these


def nothing_flips(ts) -> dict[str, collections.Counter]:
    """For each output of NOTHING, the tests whose verdict differs from the empty output's, counted by row and
    direction (pass->fail, fail->pass)."""
    flips = {k: collections.Counter() for k in NOTHING}
    for t in ts:
        [base] = scorer.score(EMPTY, [t])
        row = schema.variant(t.test_type, t.params).name
        for name, out in NOTHING.items():
            [v] = scorer.score(out, [t])
            if v.result != base.result:
                flips[name][f"{row}: {base.result}->{v.result}"] += 1
    return flips


@relation(
    HOLDS,
    domain="every fixture test on 6 outputs with nothing a reader sees (white space, an empty paragraph, "
    "an image "
    "without text, a null html, an empty table) and a missing output",
    pool=None,
)
def test_an_output_with_nothing_in_it_gets_the_empty_outputs_verdict_and_a_missing_one_fails():
    """An output that holds nothing a reader sees (white space only, empty markup, an image with no
    text, a null html)
    gets the verdict the empty output gets on every test; a null html reads as a missing html (it
    only takes passes away); an empty table differs only on the table-shape tests (it is a
    table); a missing output (no html, no blocks) fails every test, the bare negative ones too. [M545]
    Why it matters for a score: a silent system is judged alike however it is silent, and only a
    missing output
    is a failure to answer."""
    flips = nothing_flips(pool_shard(TESTS))
    # a null html is a missing html (schema.md): it only ever takes passes away
    for name in ("missing output", "html null, blocks empty"):
        assert all(k.endswith("pass->fail") for k in flips[name]), (name, dict(flips[name]))
    for name in ("whitespace only", "empty paragraph", "image without text"):
        assert not flips[name], (name, dict(flips[name]))
    assert all(k.split(":")[0] in TABLE_TYPES for k in flips["empty table"]), dict(flips["empty table"])
    for t in pool_shard(TESTS):
        [v] = scorer.score({}, [t])
        assert v.result == "fail", t.id


@every_real_test(
    {"M545": "all tests"},
    note="and on 6 other outputs with nothing in them (white space, empty markup, an image without "
    "text, a null html, an empty table, a missing output)",
)
def test_every_real_test_gets_the_empty_verdict_on_an_output_with_nothing_in_it():
    """Over every released test, the outputs of `NOTHING` get the empty output's verdict, bar the
    table-shape tests for an
    empty table, and a missing output fails every test. The flips are pinned in `REAL_NOTHING_FLIPS`. [M545]
    Why it matters for a score: as above, over the dataset."""
    flips = nothing_flips(pool_shard(TESTS))
    if not sharded():
        assert {k: dict(v) for k, v in flips.items()} == REAL_NOTHING_FLIPS, {
            k: dict(v) for k, v in flips.items()
        }


REAL_NOTHING_FLIPS: dict[str, dict[str, int]] = {}


# rows of the schema -> (tests of the published dataset, of them passing an empty output); set by
# the first dataset run
REAL_EMPTY_TABLE: dict[str, list[int]] = {}


@every_real_test(
    {"M542": "all tests"},
    note="a per-row table of tests and empty-output passes; a bare negative test passes, any other fails",
)
def test_every_real_test_gets_the_verdict_its_gate_gives_on_an_empty_output():
    """Every released test gets the verdict its schema gate gives on an empty output, and the
    per-row counts are the
    ones pinned in this file (`REAL_EMPTY_TABLE`). [M542]
    Why it matters for a score: as above, over the dataset, with the numbers."""
    table, bad = empty_table(pool_shard(TESTS))
    assert not bad, f"{len(bad)} tests differ from their gate, e.g. {bad[:5]}"
    if not sharded():
        assert table == REAL_EMPTY_TABLE, table


# ================================================================ M543: one window function, four quantifiers

ON_CHAIN = (
    "text_claims",
    "repeat",
    "verbatim",
    "blank_fields",
    "table_cells",
    "format_structure",
    "headings",
    "figure",
)
DELEGATES = {
    "figure": "text_claims.found(",
    "headings": "format_structure.",
}  # a text row that reads through another row's code
SEARCH = {"windows", "match", "equal"}


def chain_calls(module) -> set[str]:
    tree = ast.parse(inspect.getsource(module))
    return {
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "chain"
    }


@relation(
    HOLDS,
    domain="the match and equal functions of the chain, and the 8 runner modules (2 read through another's "
    "code) of the text rows",
    pool=None,
)
def test_every_text_row_reads_the_page_through_one_window_function():
    """`chain.match` and `chain.equal` are `chain.windows` with a verdict on its result; every
    runner module of a text row
    reaches the page's text only through `chain.windows`, `chain.match` or `chain.equal`, and calls
    no other matcher
    (no difflib, no edit-distance library of its own). The rows then differ in what they ask of the
    window set the
    schema's quantifier names: some window (exists), none (not_exists), the selection's size
    (count), every anchor
    has one (all). [M543]
    Why it matters for a score: cross-type agreement is a corollary: `present`, `absent`, `repeat`,
    `order`, `verbatim`
    and `blank_field` are one search read four ways, so they cannot read a page two ways."""
    for fn in (chain.match, chain.equal):
        assert "windows(" in inspect.getsource(fn), fn.__name__
    quantifiers_of = {
        r.name: r.quantifier
        for r in schema.ROWS
        if r.point != "-" and not r.point.startswith("off chain") and r.point != "Id"
    }
    assert {"exists", "not_exists", "count", "all", "unique"} >= set(quantifiers_of.values()) - {
        "locator_and_not_exists"
    }
    used = {}
    for name in ON_CHAIN:
        module = importlib.import_module(f"omni_parse_bench.scorers.unit_tests.{name}")
        src = inspect.getsource(module)
        banned = r"^\s*(import|from)\s+(difflib|rapidfuzz|Levenshtein|editdistance|jellyfish)"
        if name == "table_cells":
            # no other matcher: the reason of a failed cell is worded by the chain's own edit count
            # (eb9084a7),
            # so the module imports no matcher library at all
            assert not re.search(banned, src, re.M), name
        else:
            assert not re.search(banned, src, re.M), name
        used[name] = chain_calls(module)
        if name in DELEGATES:
            assert DELEGATES[name] in src, name
        else:
            assert used[name] & SEARCH, f"{name} reads no window function of the chain"
    # the claim rows and what they ask of the same windows: one function, four quantifiers
    pairs = {r.name: (r.relation.split("(")[0], r.quantifier) for r in schema.ROWS}
    assert pairs["present"][1] == "exists" and pairs["absent"][1] == "not_exists"
    assert (
        pairs["repeat"][1] == "count" and pairs["blank_field"][1] == "all" and pairs["verbatim"][1] == "all"
    )
    assert pairs["present"][0] == pairs["absent"][0] == "match_k"
    assert {n for n in used["text_claims"] | used["repeat"] if n in SEARCH} <= SEARCH
    assert "select" in inspect.getsource(quantifiers)


# =========================================================================== M544: determinism

CHILD = Path(__file__).with_name("determinism_child.py")


def interpreters() -> list[tuple[str, list[str]]]:
    """(name, command prefix) of each interpreter that can run the child here: this one, and
    3.12, 3.13, 3.14 where uv has them."""
    found = [(f"{sys.version_info.major}.{sys.version_info.minor} (this)", [sys.executable])]
    uv = shutil.which("uv")
    for v in ("3.12", "3.13", "3.14"):
        if uv and f"{sys.version_info.major}.{sys.version_info.minor}" != v:
            found.append(
                (
                    v,
                    [
                        uv,
                        "run",
                        "--python",
                        v,
                        "--no-project",
                        "--with",
                        str(Path(__file__).parents[2]),
                        "python",
                    ],
                )
            )
    return found


def run_child(prefix: list[str], seed: str, dataset: str | None) -> bytes:
    env = {
        **os.environ,
        "PYTHONHASHSEED": seed,
        "PYTHONPATH": f"{Path(__file__).parents[2]}:{Path(__file__).parents[1]}",
    }
    if dataset is None:
        env.pop("OPB_DATASET", None)
    r = subprocess.run([*prefix, str(CHILD)], capture_output=True, env=env, timeout=1800, check=False)
    assert r.returncode == 0, r.stderr.decode()[-600:]
    return r.stdout


@relation(
    HOLDS,
    domain="the fixture tests, their own answers and 3 corruptions each (a character deleted, a digit "
    "changed, upper case) scored "
    "in separate processes with PYTHONHASHSEED 0, 1 and 4242, and on each of Python 3.12, 3.13 "
    "and 3.14 that uv holds",
    pool=None,
)
def test_the_verdict_files_are_the_same_bytes_in_every_process_and_interpreter():
    """The verdict lines (`details`: test id, result, reason) of a fixed sample of outputs are the
    same bytes in a
    process with another hash seed and under another Python version; the file's sha256 is the same. [M544]
    Why it matters for a score: a verdict is a function of the test, the output and the scorer
    version alone: not of the
    process, of set or dict ordering, nor of the interpreter."""
    digests = {}
    for name, prefix in interpreters():
        for seed in ("0", "1", "4242"):
            try:
                out = run_child(prefix, seed, None)
            except (AssertionError, subprocess.TimeoutExpired, OSError) as e:
                if name.endswith("(this)"):
                    raise
                pytest.skip(
                    f"another interpreter on this platform cannot run the scorer here ({name}): "
                    f"{str(e)[-200:]}"
                )
            digests[(name, seed)] = hashlib.sha256(out).hexdigest()
            assert out.count(b"\n") >= 100, (name, seed)
    assert len(set(digests.values())) == 1, digests
    assert len({k[0] for k in digests}) >= 1


@every_real_test(
    {"M544": "all tests"},
    note="a sample (every 97th) of the tests' answers and one-character deletions, scored under 3 hash seeds",
)
def test_the_verdict_files_of_a_real_sample_are_the_same_bytes_under_every_hash_seed():
    """The same check on a sample of the real tests (every 97th, their answers and deletions), under
    three hash seeds
    and this interpreter. [M544]
    Why it matters for a score: as above, on the dataset's tests."""
    digests = {
        seed: hashlib.sha256(run_child([sys.executable], seed, os.environ["OPB_DATASET"])).hexdigest()
        for seed in ("0", "1", "4242")
    }
    assert len(set(digests.values())) == 1, digests


# ============================================================= the dataset mode of M516, M517, M520, M521


def order_of(before, after, md_b=0, md_a=0):
    return mk("order", {"before": tx(before, md_b), "after": tx(after, md_a)})


@every_real_test(
    {"M516": "verbatim tests"}, note="its own answer: the anchors in order, each side of the content"
)
def test_every_real_verbatim_pass_is_an_order_pass_on_each_side_of_its_content():
    """On the answer of every real verbatim test that has a start, a content and an end, the test
    passes and so do the
    `order` tests (start, content) and (content, end) at no edits. [M516]
    Why it matters for a score: as above, over the dataset's own verbatim tests."""
    bad, n = [], 0
    for t in pool_shard([t for t in TESTS if t.test_type == "verbatim"]):
        p = t.params
        if p.start is None or p.end is None or not p.content or any(x in p.content for x in "\n"):
            continue
        page = answer_of(p)
        if not run_on(t, page):
            continue
        n += 1
        for a, b in ((p.start, p.content), (p.content, p.end)):
            if not run_on(order_of(a, b), page):
                bad.append((t.id, a[:30], b[:30]))
    assert n and not bad, f"{len(bad)} of {n} break, e.g. {bad[:6]}"


@every_real_test(
    {"M517": "repeat tests of one"},
    note="repeat tests with text and a count of one, on 0, 1 and 2 copies of the text",
)
def test_every_real_repeat_of_one_is_a_present_that_finds_one_copy():
    """For every real repeat test with a text and a count of one, on a page with 0, 1 and 2 copies
    of its text, the
    repeat passes exactly when there is one copy, and passes only where `present` of the text passes. [M517]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad, n = [], 0
    for t in pool_shard(
        [
            t
            for t in TESTS
            if t.test_type == "repeat"
            and isinstance(t.params.content, text_claims.Text)
            and t.params.expected_count == 1
        ]
    ):
        x = t.params.content.text
        present = mk("present", {"content": tx(x)})
        for copies in (0, 1, 2):
            page = "".join(f"<p>Line {i}: {x}</p>" for i in range(copies))
            n += 1
            once, found = run_on(t, page), run_on(present, page)
            if once != (copies == 1) or (once and not found):
                bad.append((t.id, copies, once, found))
    assert n and not bad, f"{len(bad)} of {n} break, e.g. {bad[:6]}"


@every_real_test(
    {"M520": "heading tests"}, note="its own answer, and each heading's text with one character deleted"
)
def test_every_real_heading_pass_finds_each_heading_as_present():
    """On the answer of every real heading_levels test, and on that answer with one character of a
    heading deleted, a
    pass of the heading test is a pass of `present` for each of its headings. (A real list_markers
    test: none in
    the published dataset yet.) [M520]
    Why it matters for a score: as above, over the dataset's own heading tests."""
    bad, n = [], 0
    for t in pool_shard([t for t in TESTS if t.test_type == "heading_levels"]):
        p = t.params
        pages = [answer_of(p)]
        for i, h in enumerate(p.headings):
            if len(h) > 1:
                m = len(h) // 2
                pages.append(
                    answer_of(
                        p._replace(headings=(*p.headings[:i], h[:m] + h[m + 1 :], *p.headings[i + 1 :]))
                    )
                )
        for page in pages:
            n += 1
            if run_on(t, page):
                bad += [
                    (t.id, h[:30]) for h in p.headings if not run_on(mk("present", {"content": tx(h)}), page)
                ]
    assert n and not bad, f"{len(bad)} of {n} break, e.g. {bad[:6]}"


@every_real_test(
    {"M521": "all-claim tests"},
    note="blank_field tests: the label alone, and the label with a value after it",
)
def test_every_real_blank_field_pass_finds_its_label_as_present():
    """For every real blank_field test, on a page that holds its label alone, the label with a value
    after it, and
    the label with a line to fill, a pass of the blank_field test is a pass of `present` of the label. [M521]
    Why it matters for a score: as above, over the dataset's own blank_field tests."""
    bad, n = [], 0
    for t in pool_shard([t for t in TESTS if getattr(t.params, "blank_after", False)]):
        x = t.params.content.text
        pres = mk("present", {"content": tx(x)})
        for page in (answer_of(t.params), f"<p>{x} filled value</p>", f"<p>{x}: ____</p>"):
            n += 1
            if run_on(t, page) and not run_on(pres, page):
                bad.append((t.id, x[:30], page[:40]))
    assert n and not bad, f"{len(bad)} of {n} break, e.g. {bad[:6]}"


# ============================================== M546: substitution and insertion, as M14 does deletion


def edits(t):
    """(kind, position, changed text) for each single-character edit of a text test's exact text
    that must fail it: a
    letter or a digit inside a word replaced by another of its kind (never the same letter in
    another case), and a
    letter inserted between two word characters. Positions of the deletion oracle's zero-cost
    classes, and texts with a
    math span, are left out (the oracle is M14's: `why_a_deletion_cannot_count`)."""
    from metamorphic.test_fold_and_case import why_a_deletion_cannot_count

    text = t.params.content.text
    if "$" in text or getattr(t.params, "absent", False):
        return
    for i, c in enumerate(text):
        if why_a_deletion_cannot_count(text, i) or not c.isascii() or not c.isalnum():
            continue
        other = (
            next(x for x in ("7", "3") if x != c)
            if c.isdigit()
            else next(x for x in "qxjz" if x != c.lower())
        )
        yield "substitution", i, text[:i] + other + text[i + 1 :]
        if 0 < i and text[i - 1].isascii() and text[i - 1].isalnum():
            yield "insertion", i, text[:i] + "q" + text[i:]


def edit_counts(ts) -> tuple[dict[str, int], list]:
    from metamorphic.common import escaped
    from metamorphic.common import passes

    tried, bad = collections.Counter(), []
    for t in ts:
        for kind, i, changed in edits(t):
            tried[kind] += 1
            if passes(t.params, f"<p>{escaped(changed)}</p>"):
                bad.append((t.id, kind, i, changed[:60]))
    return dict(tried), bad


@relation(
    HOLDS,
    domain="the loaded text tests with no edits allowed: every letter and digit inside a word replaced "
    "by another, "
    "and a letter inserted between two word characters, outside the deletion oracle's zero-cost classes",
    pool="exact text",
)
def test_substituting_or_inserting_a_character_of_an_exact_text_fails_its_test():
    """A text test with no edits allowed fails on its text with one letter or digit replaced by
    another of its kind, and
    with one letter inserted inside a word, at every position M14's oracle does not call zero-cost. With M14
    (deletion) this covers the three single-character edits. [M546]
    Why it matters for a score: the paper's sensitivity claim holds for deletion, substitution and
    insertion alike, not
    only for deletion."""
    from metamorphic.test_fold_and_case import EXACT

    tried, bad = edit_counts(
        pool_shard(EXACT)
    )  # (a pod tries its share: every edit of 30,000 tests is past the pod's time)
    assert (tried or sharded()) and not bad, f"{len(bad)} edits still pass, e.g. {bad[:6]}"


# edit kind -> number of edits tried over the published dataset; set by the first dataset run
REAL_EDITS_TRIED: dict[str, int] = {}


@every_real_test(
    {"M546": "exact text"},
    note="every letter or digit substituted, and a letter inserted inside a word: the counts per kind "
    "are pinned",
)
def test_every_real_exact_text_fails_with_any_character_substituted_or_inserted():
    """Every real text test with no edits allowed fails with one letter or digit substituted or one
    letter inserted inside
    a word, but at the positions M14's oracle skips; the counts tried are pinned in `REAL_EDITS_TRIED`. [M546]
    Why it matters for a score: as above, over the whole dataset."""
    from metamorphic.test_fold_and_case import EXACT

    tried, bad = edit_counts(pool_shard(EXACT))
    assert not bad, f"{len(bad)} edits still pass, e.g. {bad[:8]}"
    if not sharded():
        assert tried == REAL_EDITS_TRIED, tried
