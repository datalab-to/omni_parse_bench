"""Search equivalence, early-exit soundness, coverage oracle, and literal offsets (D1, D3, D4, D8;
chain.md "The distance", "Edit cost bound", "Readings of one page")."""

import ast
import contextlib
import html as html_lib
import importlib
import inspect
import random
import re
import sys
from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from support.answers import fixture_tests
from support.matching import collect_windows_reference
from support.strategies import DIGIT_SCRIPTS
from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import chain, score, work
from omni_parse_bench.chain import cell_key, cost, search
from omni_parse_bench.chain.cell_build.cell import Cell
from omni_parse_bench.chain.core import Window
from omni_parse_bench.chain.flags import Flags, _IDX
from omni_parse_bench.chain.readings import SPANNING
from omni_parse_bench.chain.windows import windows_paired
from omni_parse_bench.reading import classes, views
from omni_parse_bench.reading.reader import WORD, Token
from omni_parse_bench.scorers.unit_tests import (
    compare,
    ops,
    repeat,
    runners,
    schema,
    table_cells,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as gold_tests

# --- Anchor-sliced search equivalence


@contextlib.contextmanager
def _slicing(on: bool, *, forced: bool = True):
    saved = search._anchor_slices, search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE
    if not on:
        search._anchor_slices = lambda *a, **kw: None
    elif forced:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 0, 1.0
    try:
        yield
    finally:
        search._anchor_slices, search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = saved


def _both_sliced(gold_text: str, html: str, k: int, point: str = chain.WORDS):
    gold, out = chain.tokens_of_gold(gold_text), chain.tokens_of_output(html)
    with _slicing(False):
        whole = collect_windows_reference(gold, out, point, k)
    with _slicing(True):
        sliced = collect_windows_reference(gold, out, point, k)
    return whole, sliced


_SLICE_LETTERS = "abcdefghijklmnopqrstuvwxyzéüçßαβγабв"
_SLICE_WORDS = st.text(alphabet=_SLICE_LETTERS, min_size=1, max_size=9).map(
    lambda w: w.upper() if len(w) % 3 == 0 else (w.capitalize() if len(w) % 3 == 1 else w)
)
_SLICE_SEPS = st.sampled_from(
    [
        " ",
        " ",
        " ",
        " ",
        "",
        "-",
        "­",
        "\n",
        "<br>",
        "</p><p>",
        "<sup>1</sup> ",
        "¹ ",
        " [2] ",
        ", ",
        ". ",
        " 12 ",
        " 3.5 kg ",
        " (",
        ") ",
        "<b>",
        "</b>",
        " $x^2$ ",
        "</td><td>",
        "‐\n",
    ]
)


def _slice_page(words: list[str], seps: list[str]) -> str:
    body = "".join(w + s for w, s in zip(words, seps, strict=True))
    return f"<p>{body}</p>" if "<td>" not in body else f"<table><tr><td>{body}</td></tr></table>"


def _slice_edit(text: str, rng: random.Random, n: int) -> str:
    for _ in range(n):
        if not text:
            break
        i = rng.randrange(len(text))
        op = rng.randrange(5)
        if op == 0:
            text = text[:i] + text[i + 1 :]
        elif op == 1:
            text = text[:i] + rng.choice("aeiou x") + text[i:]
        elif op == 2:
            text = text[:i] + rng.choice("aeiouq") + text[i + 1 :]
        elif op == 3 and i + 1 < len(text):
            text = text[:i] + text[i + 1] + text[i] + text[i + 2 :]
        else:
            text = text[:i] + text[i].swapcase() + text[i + 1 :]
    return text


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    words=st.lists(_SLICE_WORDS, min_size=4, max_size=60),
    data=st.data(),
    k=st.integers(min_value=0, max_value=4),
    edits=st.integers(min_value=0, max_value=5),
    seed=st.integers(min_value=0, max_value=2**16),
)
def test_sliced_search_gives_the_windows_of_the_whole_search(words, data, k, edits, seed):
    seps = data.draw(st.lists(_SLICE_SEPS, min_size=len(words), max_size=len(words)))
    html = _slice_page(words, seps)
    lo = data.draw(st.integers(min_value=0, max_value=len(words) - 1))
    hi = data.draw(st.integers(min_value=lo + 1, max_value=min(len(words), lo + 12)))
    gold = _slice_edit(" ".join(words[lo:hi]), random.Random(seed), edits)
    if not gold.strip():
        return
    whole, sliced = _both_sliced(gold, html, k)
    assert sliced == whole


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    words=st.lists(_SLICE_WORDS, min_size=4, max_size=40),
    data=st.data(),
    k=st.integers(min_value=0, max_value=3),
)
def test_a_gold_from_elsewhere_finds_what_the_whole_search_finds(words, data, k):
    seps = data.draw(st.lists(_SLICE_SEPS, min_size=len(words), max_size=len(words)))
    gold = " ".join(data.draw(st.lists(_SLICE_WORDS, min_size=1, max_size=8)))
    whole, sliced = _both_sliced(gold, _slice_page(words, seps), k)
    assert sliced == whole


_FILLER = " ".join(f"filler{c}{d}" for c in "bcdfg" for d in "hjklmnpqrs")
_W, _C = chain.WORDS, chain.CASED
_EDGES = {
    "k held cells inserted before the clean anchor": (
        "ab longanchorword cd",
        "aqb longanchorword cxd",
        2,
        _W,
    ),
    "k held cells inserted after the clean anchor": (
        "longanchorword ab cd",
        "longanchorword aqb cxd",
        2,
        _W,
    ),
    "an anchor letter on a free raised cell, Cased": ("Smith\u1d43", "Smith<sup>a</sup> said", 0, _C),
    "an anchor letter on a free raised cell, Words": ("smitha writes", "Smith<sup>a</sup> writes", 0, _W),
    "a Cased claim with capitals": ("Alpha Bravo", "Alpha Bravo", 0, _C),
    "a Words claim against capitals": ("alpha bravo charlie", "ALPHA Bravo cHARLIE", 0, _W),
    "a split word, an edit in two of its runs": ("developments", "dxvelopmentz", 2, _W),
    "a split word, a swap beside a letter left out": ("developments", "devleopmemts", 2, _W),
    "a split word, a swap inside a run": ("developments", "dveelopmenst", 2, _W),
    "a split word, a swap over the letter left out": ("developments", "deveolpmentz", 2, _W),
}


def test_the_edges_of_a_slice_keep_their_window():
    for name, (gold, printed, k, point) in _EDGES.items():
        whole, sliced = _both_sliced(gold, f"<p>{_FILLER} {printed} {_FILLER}</p>", k, point)
        with witness_check(locals()):
            assert whole, name
        with witness_check(locals()):
            assert sliced == whole, name


def test_a_long_page_is_searched_in_slices_with_less_work():
    rng = random.Random(7)
    letters = "abcdefghijklmnopqrstuvwxyz"
    words = ["".join(rng.choice(letters) for _ in range(rng.randint(3, 9))) for _ in range(3000)]
    html = "<p>" + " ".join(words) + "</p>"
    gold_text = " ".join(words[1500:1515])
    gold, out = chain.tokens_of_gold(gold_text), chain.tokens_of_output(html)
    counts = {}
    for on in (False, True):
        with _slicing(on, forced=False):
            work.reset()
            counts[on] = (chain.windows(gold, out, chain.WORDS, 3), work.snapshot().get("search_states", 0))
    assert counts[True][0] == counts[False][0] and counts[True][0]
    assert counts[True][1] * 10 < counts[False][1]


def test_too_few_anchors_search_the_whole_group():
    cell = Cell("a", "c", 0, True, True, False, 0)
    gold = [cell._replace(sym=ch, tok=i) for i, ch in enumerate("ab")]
    out = [cell._replace(sym=ch, tok=i) for i, ch in enumerate("ab" * 10)]
    assert search._anchor_slices(gold, out, 0) is not None
    assert search._anchor_slices(gold, out, 1) is None


def test_a_tie_between_equal_windows_is_seen():
    w = Window(3, 5, 1, 10, 20)
    assert search._ties([((3, 5), w), ((3, 5), w._replace(lo=11))])
    assert not search._ties([((3, 5), w), ((3, 5), w._replace(lo=11, cost=2))])
    assert search._ties([((3, 5), w), ((3, 5, 10, 19), w._replace(hi=19))])
    assert not search._ties([((3, 5), w), ((4, 5), w._replace(first=4))])


def _regex_run_hits(pieces, text, free):
    cls = [f"[{re.escape(''.join(sorted(p)))}]" for p in pieces]
    gap = f"[{re.escape(''.join(sorted(free)))}]*" if free else ""
    pattern = gap.join(cls) if free else "".join(cls)
    return [h.start() for h in re.finditer(f"(?=(?:{pattern}))", text)]


@given(
    st.lists(st.sets(st.sampled_from("abcd"), min_size=1, max_size=3), min_size=1, max_size=4),
    st.text(alphabet="abcdAB", min_size=0, max_size=30),
    st.booleans(),
)
@settings(max_examples=400, deadline=None, suppress_health_check=list(HealthCheck))
def test_the_bounded_run_scan_finds_the_runs_the_pattern_finds(pieces, text, gapped):
    pieces = [frozenset(p) for p in pieces]
    free = "AB" if gapped else ""
    reach = None
    if gapped:
        reach = [0] * len(text)
        for j in range(len(text) - 1, -1, -1):
            reach[j] = j if j == len(text) - 1 or text[j] not in free else reach[j + 1]
    with witness_check(locals()):
        assert search._run_hits(pieces, text, reach) == _regex_run_hits(pieces, text, free)


def test_a_run_of_anchors_over_a_long_run_of_free_cells_stays_fast():
    cell = Cell("a", "c", 0, True, True, False, 0)
    out = [cell._replace(sym="c", tok=0)]
    out += [cell._replace(sym="a", tok=i + 1, free=True) for i in range(50_000)]
    gold: list[Cell] = []
    for _ in range(4):
        gold += [cell._replace(sym="a", tok=len(gold) + j) for j in range(4)]
        gold += [cell._replace(sym="c", tok=len(gold)), cell._replace(sym="-", kind="y", tok=len(gold) + 1)]

    def run(n):
        part = out[: n + 1]
        return lambda: search._anchor_slices(gold, part, 2)

    assert_linear_work(run, sizes=(5_000, 10_000, 20_000), per_unit=100)
    search._anchor_slices(gold, out, 2)


# --- Budgeted existence (`first`) equivalence


def _words(n: int, seed: int) -> str:
    rnd = random.Random(seed)
    out: list[str] = []
    while sum(len(w) + 1 for w in out) < n:
        out.append("".join(rnd.choice("abcdefghijklmnop") for _ in range(rnd.randint(3, 8))))
    return " ".join(out)[:n]


_ABSENT_PAGES = {
    "the text": lambda x: x,
    "the text with a letter deleted": lambda x: x[:5] + x[6:],
    "the text with a letter changed": lambda x: x[:5] + "Z" + x[6:],
    "unrelated words": lambda x: "Some other text, unrelated.",
}


@pytest.mark.parametrize("size", [200, 320, 480])
@pytest.mark.parametrize("page", _ABSENT_PAGES)
def test_an_absent_text_of_hundreds_of_cells_is_searched_within_the_bound(size, page):
    x = _words(size, seed=size)
    work.reset()
    passes, _ = text_claims.absent(
        schema.Present(schema.Text(x, 0)), views.html(f"<p>{html_lib.escape(_ABSENT_PAGES[page](x))}</p>")
    )
    states = work.snapshot().get("search_states", 0)
    m = n = len(x)
    assert states <= work.BOUNDS["states_per_cell_pair"] * (m + 1) * (n + 1), (states, m, n)
    assert passes == (page == "unrelated words")


_MARKED_ALPHA = "abc d[1]2"
_WRAPS = (
    "<p>{}</p>",
    "<ol><li>{}</li><li>b c</li></ol>",
    "<p>2. {}</p>",
    "<p>{}<sup>12</sup></p>",
    "<p>{} <sup>[1]</sup></p>",
)


@settings(max_examples=300, deadline=None, derandomize=True)
@given(
    st.text(alphabet=_MARKED_ALPHA, min_size=3, max_size=14),
    st.text(alphabet=_MARKED_ALPHA, min_size=0, max_size=30),
    st.integers(1, 8),
    st.sampled_from(_WRAPS),
    st.booleans(),
)
def test_asking_only_whether_a_window_is_found_answers_as_the_search_for_every_window(
    gold, page, k, wrap, spanning
):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(wrap.format(html_lib.escape(page)))
    for point in (chain.WORDS, chain.CASED):
        with chain.readings.spanning() if spanning else contextlib.nullcontext():
            every = bool(ops.match(g, o, point, k))
            first = bool(windows_paired(g, o, point, k, first=True))
        assert first == every, (gold, page, k, point, spanning)


# --- Edit-cost early-exit soundness


_EC_WORDS = (
    "Total",
    "due",
    "5",
    "kg",
    "Smith",
    "and",
    "Jones",
    "x1",
    "10",
    "mg",
    "Line",
    "Regulation",
    "a",
    "b",
    "é",
    "ΔT",
)
_EC_BITS = (
    "<br>",
    "<sup>1</sup>",
    "<b>",
    "</b>",
    "<s>x</s>",
    "$x^2$",
    "[1]",
    "*",
    "...",
    "....",
    " ",
    "<i>",
    "</i>",
    "<p>",
    "</p>",
    "-\n",
)


@contextlib.contextmanager
def _without_early_exits():
    saved = chain.align.letters, chain.align.too_long
    chain.align.letters = lambda _tokens: 0
    chain.align.too_long = lambda _a, _b, _k, _covered: False
    try:
        yield
    finally:
        chain.align.letters, chain.align.too_long = saved


def _ec_verdict(want, cell, k):
    ops._chain_cell_cached.cache_clear()
    return ops.cell_matches(want, cell, k, cell if "<" in cell else "")


@st.composite
def _ec_case(draw):
    words = draw(st.lists(st.sampled_from(_EC_WORDS), min_size=1, max_size=20))
    s = " ".join(words)
    for _ in range(draw(st.integers(0, 3))):
        i = draw(st.integers(0, len(s)))
        s = s[:i] + draw(st.sampled_from(_EC_BITS)) + s[i:]
    plain = "".join(ch for ch in s if ch not in "<>")
    pwords = plain.split() or [draw(st.sampled_from(_EC_WORDS))]
    mode = draw(st.sampled_from(["prefix", "all", "word"]))
    if mode == "prefix":
        want = " ".join(pwords[: draw(st.integers(1, min(4, len(pwords))))])
    elif mode == "all":
        want = " ".join(pwords)
    else:
        want = draw(st.sampled_from(_EC_WORDS))
    if not want.strip():
        want = "Total"
    target = s * 3 if len(s) < 40 else s
    k = draw(st.sampled_from([0, 1, 2]))
    return want, target, k


@settings(deadline=None, max_examples=10_000)
@given(_ec_case())
def test_the_early_exits_never_change_a_verdict(case):
    """Early exits (`align.letters`, `align.too_long`) never change `ops.cell_matches` (D1, D3)."""
    want, target, k = case
    with chain.page_run():
        fast = _ec_verdict(want, target, k)
        with _without_early_exits():
            slow = _ec_verdict(want, target, k)
    assert fast == slow, (want, target, k)


def test_the_early_exits_never_change_a_verdict_on_the_table_cell_fixtures():
    probes_dir = str(Path(__file__).resolve().parents[1] / "scoring_probes")
    if probes_dir not in sys.path:
        sys.path.insert(0, probes_dir)
    import table_cell as probes

    for table in probes.TABLES:
        for case in table.cases:
            ops._chain_cell_cached.cache_clear()
            fast = case.run()
            with _without_early_exits():
                ops._chain_cell_cached.cache_clear()
                slow = case.run()
            with witness_check(locals()):
                assert fast == slow, case.label


def test_a_cell_with_more_letters_than_the_gold_can_make_up_is_not_read():
    big = "<table><tr><td>" + " ".join(f"word{i}" for i in range(400)) + "</td><td>5</td></tr></table>"
    t = table_cells.TableCell("Smith", {}, 0, (), None, (), {})
    assert not table_cells.table_cell(t, views.html(big))[0]
    with _without_early_exits():
        ops._chain_cell_cached.cache_clear()
        assert not table_cells.table_cell(t, views.html(big))[0]


def test_plain_tree_markup_preserves_the_cell_verdict_with_the_bound():
    text = "alpha " * 15
    for markup in (f"<b>{text}</b>", f'<span class="x">{text}</span>', f"<p>{text}</p>"):
        for want in (text.strip(), "different"):
            ops._chain_cell_cached.cache_clear()
            fast = ops.cell_matches(want, text, 0, markup)
            with _without_early_exits():
                ops._chain_cell_cached.cache_clear()
                slow = ops.cell_matches(want, text, 0, markup)
            with witness_check(locals()):
                assert fast == slow, (want, markup)


# --- Local coverage oracle equivalence and region-filter soundness


_COV_WORDS = ("alpha", "beta", "gamma", "delta", "epsilon", "123", "45.6", "mg", "kg", "total", "rate")


def _cov_cells(text: str, *, gold: bool) -> list[chain.Cell]:
    toks = chain.tokens_of_gold(text) if gold else chain.tokens_of_output(f"<p>{text}</p>")
    return list(chain.cells(toks, chain.WORDS, gold=gold))


def _brute_covered(
    unit: list[chain.Cell], page: list[chain.Cell], min_span: int, edit_rate: int
) -> list[bool]:
    """The cell-run law by brute force (docs/scoring/no_invented_text.md): a cell is covered iff it lies in
    `n = min(min_span, content cells)` consecutive content cells of the unit (optional cells and free marks
    passed over) that equal, cell by cell (`anchor_equal`), `n` consecutive content cells of the page."""
    from omni_parse_bench.chain import cost

    pos = [
        i
        for i, c in enumerate(unit)
        if classes.content_cells(c.sym)
        and not c.optional
        and not (c.kind == "m" and cost.free_for(cost.PAGE, c))
    ]
    out = [False] * len(unit)
    if not pos or not page:
        return out
    n = min(min_span, len(pos))
    pc = [
        c
        for c in page
        if classes.content_cells(c.sym)
        and not c.optional
        and not (c.kind == "m" and cost.free_for(cost.PAGE, c))
    ]
    for j in range(len(pos) - n + 1):
        if any(
            all(cost.anchor_equal(pc[k + t], unit[pos[j + t]]) for t in range(n))
            for k in range(len(pc) - n + 1)
        ):
            for i in range(pos[j], pos[j + n - 1] + 1):
                out[i] = True
    return out


@st.composite
def _covered_case(draw):
    page_words = draw(st.lists(st.sampled_from(_COV_WORDS), min_size=6, max_size=28))
    n = len(page_words)
    lo = draw(st.integers(0, max(0, n - 4)))
    hi = draw(st.integers(lo + 1, min(n, lo + 12)))
    unit_words = list(page_words[lo:hi])
    for i in range(len(unit_words)):
        if draw(st.booleans()):
            if draw(st.booleans()):
                unit_words[i] = draw(st.sampled_from(_COV_WORDS))
            elif len(unit_words[i]) > 2:
                unit_words[i] = unit_words[i][:1] + "x" + unit_words[i][2:]
    page_cells = _cov_cells(" ".join(page_words), gold=False)
    unit_cells = _cov_cells(" ".join(unit_words), gold=True)
    min_span = draw(st.integers(3, 12))
    edit_rate = draw(st.integers(2, 10))
    return unit_cells, page_cells, min_span, edit_rate


@settings(deadline=None, max_examples=50)
@given(_covered_case())
def test_covered_matches_oracle(case):
    """`chain.search.covered` equals brute-force `search` over all word-bounded windows (D3, D4)."""
    unit_cells, page_cells, min_span, edit_rate = case
    got = search.covered(unit_cells, page_cells, min_span, edit_rate)
    want = _brute_covered(unit_cells, page_cells, min_span, edit_rate)
    assert got == want


@pytest.mark.parametrize(
    "unit_html, page_text, min_span, edit_rate",
    [
        ("<p>zzzzz abcd<sup>1</sup> efgh</p>", "abcd efgh", 8, 10),
        ("<p>zzzzz ab<sup>1</sup> cd<sup>2</sup> ef<sup>3</sup> gh<sup>4</sup></p>", "ab cd ef gh", 8, 6),
        ("<p>abcde<del>qqqqq</del>fghij zzzzz</p>", "abcdefghij", 10, 10),
        ("<p>zzzzz ab <del>x</del> cd ef gh</p>", "ab cd ef gh", 8, 10),
        ("<p>abcd efgh</p>", "abcd¹ efgh", 8, 10),
    ],
)
def test_covered_matches_oracle_with_optional_and_free_cells(
    unit_html: str, page_text: str, min_span: int, edit_rate: int
) -> None:
    unit_cells = _cov_cells(unit_html.removeprefix("<p>").removesuffix("</p>"), gold=False)
    page_cells = _cov_cells(page_text, gold=True)
    got = search.covered(unit_cells, page_cells, min_span, edit_rate)
    want = _brute_covered(unit_cells, page_cells, min_span, edit_rate)
    assert got == want


_FILTER_WORDS = (
    "the of and to in is that for it as was with be by on not he this are or his from at which but have an "
    "had they you were their one all we can her has there been if more when will would who so no out other "
    "into them than then some could time these two may first only new now like over such our man even most "
    "made after"
).split()


def _brute_cells_region(unit: list, page: list, edit_rate: int, min_span: int) -> list[bool]:
    return _brute_covered(unit, page, min_span, edit_rate)


@pytest.mark.parametrize("seed", range(24))
def test_the_region_filter_loses_no_covered_cell(seed):
    rnd = random.Random(seed)
    page_words = [rnd.choice(_FILTER_WORDS) for _ in range(rnd.randint(30, 50))]
    start = rnd.randrange(len(page_words) - 12)
    unit_words = page_words[start : start + rnd.randint(8, 14)]
    rate = rnd.choice([0.0, 0.1, 0.25, 0.4])
    out = [
        w[::-1] if rnd.random() < rate / 2 else (w[:1] + "x" + w[2:] if rnd.random() < rate else w)
        for w in unit_words
    ]
    if rnd.random() < 0.3:
        out = out[: rnd.randint(1, len(out))] + rnd.sample(_FILTER_WORDS, 2) + out[:2]
    page, unit = _cov_cells(" ".join(page_words), gold=False), _cov_cells(" ".join(out), gold=True)
    edit_rate, min_span = rnd.choice([(10, 10), (5, 6), (8, 12), (8, 4), (7, 7)])
    got = search.covered(unit, page, min_span, edit_rate)
    plain = _brute_cells_region(unit, page, edit_rate, min_span)
    content = [classes.content_cells(c.sym) > 0 for c in unit]
    assert [f for f, c in zip(got, content, strict=True) if c] == [
        f for f, c in zip(plain, content, strict=True) if c
    ]


_KEY_CORPUS = """Hello World, it's 3.14 and 1,234.5 kg m² H₂O x² y₁ 10^-3 50% $5 € 7
İstanbul ıspanak Iab ıab IJ ǅ ﬁne ＡＢＣ １２３ ① ② ⑴ ⓐ
كتب الطالب درسه كَتَبَ الطَّالِبُ دَرْسَهُ שָׁלוֹם שלום
हिन्दी भाषा ภาษาไทย 日本語のテキスト 한국어 テスト ひらがな 万 億 千
Привет мир Ελληνικά ΣΟΦΙΑ σοφια ß ẞ ss ǆ ǈ
1 8 5 0 | 1 | 2 | 3 ☐ ☒ ✓ ✗ [1] ¹ ² ³ ⁻¹ ⁺² ₂ x_{1} a<sup>2</sup>
No¹ M⁻¹ μg µg Ω Ω Å Å K K
a-b a–b a—b a‑b "q" “q” 'q' ‘q’ … ... ·.· · •
1 2 3 4 / 03 / 1980 12 / 03 / 1980 35 , 000 35,000 AB 12_34 ___ _""".split("\n")


def test_the_filter_key_is_coarser_than_cost_zero():
    classes_map: dict[tuple, object] = {}
    for line in _KEY_CORPUS:
        for markup in (
            f"<p>{html_lib.escape(line)}</p>",
            f"<p>{html_lib.escape(line)} <sup>2</sup>a<sub>1</sub><s>x</s></p>",
        ):
            for c in chain.cells(chain.tokens_of_output(markup), chain.WORDS, gold=False):
                classes_map.setdefault(cost.cost_key(c), c)
    assert {c.kind for c in classes_map.values()} == {"c", "d", "e", "g", "k", "m", "n", "q", "s", "z"}
    keys = {k: cell_key.run_key(c) for k, c in classes_map.items()}
    wrong = [
        (str(classes_map[a].sym), str(classes_map[b].sym))
        for a in classes_map
        for b in classes_map
        if keys[a] != keys[b] and cost.sub(classes_map[a], classes_map[b]) == 0
    ]
    assert not wrong, f"cells at cost 0 with different keys: {wrong[:6]}"


# --- `k == 0` fast-path equivalence


_K0_KINDS = ("c", "s", "b", "d", "n", "q", "u", "g", "m", "z", "k", "x", "p", "y", "e", "l", "w")
_K0_SYMS = (
    "a",
    "b",
    "c",
    "i",
    "x",
    "I",
    "X",
    " ",
    "-",
    "\u2212",
    "\u207b",
    ",",
    ".",
    "0",
    "1",
    "2",
    "-1",
    "^2",
    "ı",
    "\u0445",
    "①",
    "²",
    "₂",
    "☒",
    "☐",
    "✓",
    "✗",
)


def _reference_search_k0(a, b, *, whole, space_charged):
    m, n = len(a), len(b)
    dp = search._Rows(b, 0, space_charged)
    relax, close = dp.relax, dp.close
    row = {}
    if whole:
        row[0] = {0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    close(row, search.FREE_RUN if whole else search.LEADING_FREE)
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = search._gone(True, g)
        new = {}
        for j, d in row.items():
            sub = None
            for st_idx, c in d.items():
                if c + dg <= 0:
                    relax(new, j, c + dg, st_idx)
                if j < n:
                    if sub is None:
                        sub = search.sub(g, b[j], space_charged)
                    if (c0 := c + sub) <= 0:
                        relax(new, j + 1, c0, st_idx)
        close(new, 0, search._whole_run(g, a[i] if i < m else None))
        row = new
        if not row:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st_idx, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st_idx, c in d.items()]


@st.composite
def _k0_cell(draw):
    kind = draw(st.sampled_from(_K0_KINDS))
    if kind in ("d", "n"):
        sym = draw(st.sampled_from(("0", "1", "2", "-", "\u2212", "\u207b", ",", ".", " ")))
    elif kind == "z":
        sym = draw(st.sampled_from(("0", "1", "2", "₂")))
    else:
        sym = draw(st.sampled_from(_K0_SYMS))
    free = draw(st.booleans())
    return Cell(
        sym,
        kind,
        0,
        start=draw(st.booleans()),
        end=draw(st.booleans()),
        free=free,
        group=0,
        glue=draw(st.booleans()),
        touch=draw(st.booleans()),
        between=draw(st.booleans()),
        words=draw(st.booleans()),
        exp=draw(st.booleans()),
        caps=draw(st.sampled_from(("", "A", "I", "a"))),
        capital_i=draw(st.booleans()),
        up=draw(st.booleans()),
        cont=draw(st.booleans()),
        apart=draw(st.booleans()),
        tail=free and draw(st.booleans()),
        seam=draw(st.booleans()),
        role=draw(st.sampled_from((0, 0, 1))),
    )


@settings(deadline=None, max_examples=300)
@given(
    b=st.lists(_k0_cell(), min_size=1, max_size=12),
    data=st.data(),
    whole=st.booleans(),
    space_charged=st.booleans(),
)
def test_search_k0_matches_reference_results_and_work_accounting(b, data, whole, space_charged):
    """`_search_k0` returns identical windows and `search_states` as `_search` at `k == 0`."""
    mlen = data.draw(st.integers(1, min(5, len(b))))
    if data.draw(st.booleans()):
        s0 = data.draw(st.integers(0, len(b) - mlen))
        a = list(b[s0 : s0 + mlen])
        if data.draw(st.booleans()):
            a[data.draw(st.integers(0, mlen - 1))] = data.draw(_k0_cell())
    else:
        a = data.draw(st.lists(_k0_cell(), min_size=mlen, max_size=mlen))

    w0 = work.snapshot().get("search_states", 0)
    got = search._search_k0(a, b, whole=whole, space_charged=space_charged)
    w_got = work.snapshot().get("search_states", 0) - w0

    w1 = work.snapshot().get("search_states", 0)
    ref = _reference_search_k0(a, b, whole=whole, space_charged=space_charged)
    w_ref = work.snapshot().get("search_states", 0) - w1

    assert got == ref
    assert w_got == w_ref


def _k0_cell_pool(rng: random.Random, size: int = 1000) -> list[Cell]:
    pool: list[Cell] = []
    for idx in range(size):
        if idx < size // 2:
            kind = rng.choice(("c", "c", "c", "s", "d", "n"))
            sym = (
                rng.choice(("0", "1", "2", "-", " "))
                if kind in ("d", "n")
                else rng.choice(("a", "b", "i", "x", " ", "1", "2", "ı", "①"))
            )
            free = kind == "s" and rng.random() < 0.4
            pool.append(
                Cell(
                    sym,
                    kind,
                    0,
                    start=rng.random() < 0.6,
                    end=rng.random() < 0.6,
                    free=free,
                    group=0,
                    caps=rng.choice(("", "", "A", "I")),
                    capital_i=sym == "i" and rng.random() < 0.3,
                    glue=rng.random() < 0.1,
                    apart=rng.random() < 0.1,
                    tail=free and rng.random() < 0.3,
                )
            )
        else:
            kind = rng.choice(_K0_KINDS)
            if kind in ("d", "n"):
                sym = rng.choice(("0", "1", "2", "-", "\u2212", "\u207b", ",", ".", " "))
            elif kind == "z":
                sym = rng.choice(("0", "1", "2", "₂"))
            else:
                sym = rng.choice(_K0_SYMS)
            free = rng.random() < 0.25
            pool.append(
                Cell(
                    sym,
                    kind,
                    0,
                    start=rng.random() < 0.7,
                    end=rng.random() < 0.7,
                    free=free,
                    group=0,
                    glue=rng.random() < 0.25,
                    touch=rng.random() < 0.25,
                    between=rng.random() < 0.25,
                    words=rng.random() < 0.25,
                    exp=rng.random() < 0.25,
                    caps=rng.choice(("", "A", "I", "a")),
                    capital_i=rng.random() < 0.2,
                    up=rng.random() < 0.25,
                    cont=rng.random() < 0.25,
                    apart=rng.random() < 0.2,
                    tail=free and rng.random() < 0.4,
                    seam=rng.random() < 0.2,
                    role=rng.choice((0, 0, 1)),
                )
            )
    return pool


def test_search_k0_seeded_20000_pairs_and_nonempty_coverage() -> None:
    """20,000 seeded pairs with mutated substrings and a `nonempty > 1,000` coverage guard."""
    rng = random.Random(42)
    pool = _k0_cell_pool(rng, 1000)
    plen = len(pool)
    nonempty = 0
    for idx in range(20_000):
        mlen = rng.randint(1, 5)
        nlen = rng.randint(mlen, 12)
        b = [pool[rng.randrange(plen)] for _ in range(nlen)]
        if (idx % 3) == 0:
            s0 = rng.randint(0, nlen - mlen)
            a = list(b[s0 : s0 + mlen])
            if rng.random() < 0.3:
                a[rng.randrange(mlen)] = pool[rng.randrange(plen)]
        else:
            a = [pool[rng.randrange(plen)] for _ in range(mlen)]
        whole = (idx & 3) == 0
        space_charged = idx % 2 == 0

        w0 = work.snapshot().get("search_states", 0)
        got = search._search_k0(a, b, whole=whole, space_charged=space_charged)
        w_got = work.snapshot().get("search_states", 0) - w0

        w1 = work.snapshot().get("search_states", 0)
        ref = _reference_search_k0(a, b, whole=whole, space_charged=space_charged)
        w_ref = work.snapshot().get("search_states", 0) - w1

        with witness_check(locals()):
            assert got == ref
        with witness_check(locals()):
            assert w_got == w_ref
        if got:
            nonempty += 1
    assert nonempty > 1_000


# --- Literal offsets with unpaired math spans


_PLAIN_MATH = "<math>31 + 0</math>"
_PAIRED_MATH = "<math>x_{n}^2</math>"
_MATH_HTML = f"<p>{_PLAIN_MATH} pad pad {_PAIRED_MATH} Prior to the regression model. End here.</p>"
_LOCATED = chain.policy.locator_rules(chain.policy.LOCATED)
_UNPAIRED_PAGES = [
    _MATH_HTML,
    f"<p>{_PAIRED_MATH} a {_PLAIN_MATH} Prior to the regression model. End here.</p>",
    f"<p>{_PLAIN_MATH} {_PLAIN_MATH} {_PLAIN_MATH} Prior to the regression model. End here."
    f" {_PLAIN_MATH}</p>",
    f"<p>a \\geq 35 + 0 b {_PAIRED_MATH} Prior to the regression model. End here.</p>",
    f"<p>{_PLAIN_MATH}</p><p>{_PAIRED_MATH} Prior to</p><p>the regression model. End here.</p>",
]


def test_an_anchor_after_an_unpaired_span_is_found_once():
    out = chain.tokens_of_output(_MATH_HTML)
    gold = chain.tokens_of_gold("Prior to the regression")
    found = chain.windows(gold, out, chain.WORDS, 0, rules=_LOCATED)
    assert [(out[w.first].text, out[w.last].text) for w in found] == [("Prior", "regression")]


@pytest.mark.parametrize("html", [h for h in _UNPAIRED_PAGES if _PAIRED_MATH in h])
def test_a_reading_with_unpaired_spans_is_placed_on_the_paired_tokens(html):
    out = chain.tokens_of_output(html)
    gold = chain.tokens_of_gold("Prior to the regression")
    found = chain.windows(gold, out, chain.WORDS, 0, rules=_LOCATED)
    assert [(out[w.first].text, out[w.last].text) for w in found] == [("Prior", "regression")]


def test_a_spans_letter_is_found_on_the_tokens_the_span_draws():
    out = chain.tokens_of_output(_MATH_HTML)
    found = chain.windows(chain.tokens_of_gold("x"), out, chain.WORDS, 0)
    assert any(out[w.first].math and out[w.first].text == "x" for w in found)


def test_the_unpaired_spans_are_read_where_the_paired_reading_has_them():
    out = chain.tokens_of_output(_MATH_HTML)
    assert [t.text for t in out[:4]] == ["31", "+", "0", " "]
    assert chain.match(chain.tokens_of_gold("31 + 0"), out, chain.WORDS, 0)


def test_a_fractions_numeral_is_one_copy_whatever_follows_the_span():
    for page in ("<p>$\\frac{1}{2}$</p>", "<p>$\\frac{1}{2}$ 7</p>"):
        for n, want in ((0, False), (1, True), (2, False)):
            got = runners.run("repeat", repeat.Repeat(schema.Text("1", 0), n), views.html(page))[0]
            with witness_check(locals()):
                assert got is want, (page, n)


_WORDS = [
    "Total",
    "due",
    "5",
    "kg",
    "Smith",
    "and",
    "Jones",
    "x1",
    "10",
    "mg",
    "Line",
    "Regulation",
    "a",
    "b",
]

_BITS = [
    "<br>",
    "<sup>1</sup>",
    "<b>",
    "</b>",
    "<s>x</s>",
    "$x^2$",
    "[1]",
    "*",
    "...",
    "....",
    " ",
    "<p>",
    "</p>",
    "-\n",
]

ON_CHAIN = (
    "ops",
    "text_claims",
    "repeat",
    "blank_fields",
    "table_cells",
    "list_markers",
    "headings",
    "figure",
)

DELEGATES = {
    "text_claims": "ops.",
    "repeat": "ops.",
    "blank_fields": "ops.",
    "table_cells": "ops.",
    "figure": "ops.found(",
    "headings": "ops.opens_with(",
    "list_markers": "ops.opens_with(",
}

SEARCH = {"windows", "match", "equal"}


def _chain_calls(module) -> set[str]:
    tree = ast.parse(inspect.getsource(module))
    out = {
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "chain"
    }
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SEARCH:
            out.add(n.func.id)
    return out


@settings(max_examples=30, deadline=None)
@given(
    words=st.lists(st.sampled_from(_WORDS), min_size=1, max_size=25),
    inserts=st.lists(st.tuples(st.integers(0, 100), st.sampled_from(_BITS)), max_size=3),
    repeat_cell=st.booleans(),
    want_count=st.integers(1, 4),
    k=st.sampled_from([0, 1, 2]),
)
@example(words=["Total", "due", "5", "kg"], inserts=[(5, "<br>")], repeat_cell=False, want_count=2, k=1)
@example(
    words=["Smith", "and", "Jones", "10", "mg"],
    inserts=[(5, "<s>x</s>")],
    repeat_cell=True,
    want_count=3,
    k=2,
)
def test_the_edit_cost_exits_never_change_a_table_cells_verdict(words, inserts, repeat_cell, want_count, k):
    """A cell that holds more letters than the gold has cells and the budget makes up is read as not
    matching without the search (`chain.EARLY_EXIT`); with the exits turned off the verdict is the same."""
    own = " ".join(words)
    assert ops.cell_matches(own, own, 0, ""), own
    if len(words) >= 4:
        assert not ops.cell_matches(" ".join(words[:3]), own, 0, ""), own

    cell = own
    for pos, bit in inserts:
        i = pos % (len(cell) + 1)
        cell = cell[:i] + bit + cell[i:]
    if repeat_cell and len(cell) < 40:
        cell = cell * 3

    plain = "".join(ch for ch in cell if ch not in "<>").split()
    wants = [" ".join(plain[:want_count]), " ".join(plain)]
    for want in wants:
        ops._chain_cell_cached.cache_clear()
        fast = ops.cell_matches(want, cell, k, cell if "<" in cell else "")
        saved = chain.align.letters, chain.align.too_long
        chain.align.letters = lambda _tokens: 0
        chain.align.too_long = lambda _a, _b, _k, _covered: False
        ops._chain_cell_cached.cache_clear()
        try:
            slow = ops.cell_matches(want, cell, k, cell if "<" in cell else "")
        finally:
            chain.align.letters, chain.align.too_long = saved
        with witness_check(locals()):
            assert fast == slow, (want, cell, k)


def test_every_text_row_reads_the_page_through_one_window_function():
    """`chain.match` and `chain.equal` are `chain.windows` with a verdict on its result; every
    runner module of a text row reaches the page's text only through `chain.windows`, `chain.match` or
    `chain.equal`."""
    for fn in (chain.match, chain.equal):
        with witness_check(locals()):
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
        with witness_check(locals()):
            assert not re.search(banned, src, re.M), name
        used[name] = _chain_calls(module)
        if name in DELEGATES:
            with witness_check(locals()):
                assert DELEGATES[name] in src, name
        else:
            with witness_check(locals()):
                assert used[name] & SEARCH, f"{name} reads no window function of the chain"
    pairs = {r.name: (r.relation.split("(")[0], r.quantifier) for r in schema.ROWS}
    assert pairs["present"][1] == "exists" and pairs["absent"][1] == "not_exists"
    assert pairs["repeat"][1] == "count" and pairs["blank_field"][1] == "all"
    assert pairs["present"][0] == pairs["absent"][0] == "match_k"
    assert {n for n in used["text_claims"] | used["repeat"] if n in SEARCH} <= SEARCH
    assert "non_overlapping" in inspect.getsource(ops)


# --- Existence vs whole-scan agreement, exact vs flagged search, ties, and slicing threshold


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


def _pad_to_cells(prefix: str, target_cells: int, point: str = chain.WORDS) -> str:
    base = chain.tokens_of_output(f"<p>{prefix}</p>")
    have = len(chain.align.cells(base, point, gold=False))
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
    "gold_text,html,k",
    [
        ("1. Alpha beta", "<p>1. Alpha beta</p>", 0),
        ("1. Alpha beta", "<p>2. Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>1. Alpha gamma</p>", 2),
        ("2. Total 42", "<p>2. Total 42</p>", 0),
        ("2. Total 42", "<p>3. Total 42</p>", 1),
        # Multi-line interior numbered marker
        ("1. Alpha Beta", "<p>1. Alpha<br>2. Beta</p>", 0),
        ("1. Alpha Beta", "<p>1. Alpha<br>2. Beta</p>", 1),
    ],
)
def test_a_spanning_numbered_marker_claim_agrees_with_collecting_all_windows(
    gold_text: str, html: str, k: int
):
    """Spanning numbered-marker claims match `collect_windows` for existence (D3; chain.md)."""
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    tok = SPANNING.set(True)
    try:
        fast_hit = bool(chain.windows(gold_toks, out_toks, chain.WORDS, k, first=True))
        ref_hit = bool(collect_windows_reference(gold_toks, out_toks, chain.WORDS, k, first=True))
    finally:
        SPANNING.reset(tok)
    assert fast_hit is ref_hit


def test_taking_a_trailing_free_marker_leaves_it_pending_when_tail_is_not_kept():
    """`Flags.take` leaves a trailing free marker pending instead of committing `E` without `keep_tail`."""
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


@pytest.mark.parametrize(
    "claim,snippet,k,want",
    [
        ("Total amount 1234", "Total amount 1234", 0, True),
        ("Total amount 1234", "Total amount 1235", 1, False),
        ("1. Alpha beta", "1. Alpha beta", 0, True),
        ("1. Alpha beta", "2. Alpha beta", 1, False),
    ],
)
def test_existence_is_preserved_across_the_slicing_cell_threshold(
    claim: str, snippet: str, k: int, want: bool
):
    """Window existence gives the same answer just below and just above `_SLICE_MIN_CELLS` (D3; chain.md)."""
    lo_html = _pad_to_cells(snippet, search._SLICE_MIN_CELLS - 1)
    hi_html = _pad_to_cells(snippet, search._SLICE_MIN_CELLS + 1)
    gold_toks = chain.tokens_of_gold(claim)
    lo_toks = chain.tokens_of_output(lo_html)
    hi_toks = chain.tokens_of_output(hi_html)
    lo_got = bool(chain.windows(gold_toks, lo_toks, chain.WORDS, k, first=True))
    hi_got = bool(chain.windows(gold_toks, hi_toks, chain.WORDS, k, first=True))
    assert lo_got is want
    assert hi_got is want


def test_changing_a_digit_flips_present_and_absent_above_the_slicing_cell_threshold():
    """Above `_SLICE_MIN_CELLS`, changing one digit flips `present` and `absent` verdicts (A4, D3)."""
    claim = "Total balance 4567"
    good_html = _pad_to_cells("Total balance 4567", search._SLICE_MIN_CELLS + 10)
    bad_html = _pad_to_cells("Total balance 4568", search._SLICE_MIN_CELLS + 10)
    t_present = _present_or_absent_test("present", claim, max_diffs=1)
    t_absent = _present_or_absent_test("absent", claim, max_diffs=1)
    v_good = score({"html": good_html}, [t_present, t_absent])
    v_bad = score({"html": bad_html}, [t_present, t_absent])
    assert [v.result for v in v_good] == ["pass", "fail"]
    assert [v.result for v in v_bad] == ["fail", "pass"]


def test_the_existence_search_matches_collecting_all_windows_on_fixture_tests():
    """On every HTML `present`/`absent` fixture test, `first=True` agrees with `collect_windows` (D3)."""
    fixtures = [
        t for t in fixture_tests() if t.test_type in ("present", "absent") and t.output_type == "html"
    ]
    assert fixtures
    diffs = []
    for t in fixtures:
        content = t.args.get("content", {})
        text = content.get("text", "")
        # Test positive (itself), negative (unrelated page), and partial (first half dropped).
        pages = [f"<p>{text}</p>", "<p>unrelated filler text 98765</p>"]
        if len(text) > 8:
            pages.append(f"<p>{text[: len(text) // 2]}</p>")
        if "text" in content:
            point = chain.CASED if content.get("exact_case") else chain.WORDS
            k = content.get("max_diffs", 0)
            gold_toks = chain.tokens_of_gold(text)
            for page_html in pages:
                out_toks = chain.tokens_of_output(page_html)
                fast_hit = bool(chain.windows(gold_toks, out_toks, point, k, first=True))
                ref_hit = bool(collect_windows_reference(gold_toks, out_toks, point, k, first=True))
                if fast_hit != ref_hit:
                    diffs.append((t.id, t.test_type, page_html[:40], ref_hit, fast_hit))
                [v] = compare.score({"html": page_html}, [t])
                want = "pass" if (fast_hit == (t.test_type == "present")) else "fail"
                if v.result != want:
                    diffs.append((t.id, t.test_type, page_html[:40], want, v.result))
        else:
            for page_html in pages:
                [v] = compare.score({"html": page_html}, [t])
                if v.result not in ("pass", "fail"):
                    diffs.append((t.id, t.test_type, page_html[:40], "pass/fail", v.result))
    assert not diffs, diffs[:10]


@pytest.mark.parametrize(
    "label,gold_text,html,point",
    [
        # 1. Wrap-hyphen (`kind == "w"`) deleted at bonded position `b[j].bond`
        ("wrap_hyphen_at_bond", "w0x-\ny0", "<p>start w0xy0 end</p>", "Cased"),
        # 2. Free blank (`kind == "s"`) beside a bonded token
        ("free_space_at_bond", "10 mg", "<p>10mg</p>", chain.WORDS),
        # 3. Multi-codepoint ligature / run-fold (`_spells`) at k=0
        ("run_fold_ligature", "ﬁle", "<p>file</p>", chain.WORDS),
        ("run_fold_reverse", "file", "<p>ﬁle</p>", chain.WORDS),
        # 4. Caps / plain-char fast path in _k0_step vs sub()
        ("caps_fold", "Alpha", "<p>ALPHA</p>", chain.WORDS),
        # 5. Bonded gold token with free raised mark inside output
        ("free_mark_inside_bonded", "12mg", "<p>12<sup>1</sup>mg</p>", chain.WORDS),
        # 6. Glued letter run with free break/mark between letters
        ("glued_run_with_free_mark", "ab", "<p>a<sup>1</sup>b</p>", chain.WORDS),
        # 7. Bundle deletion guard (space_charged=False skips _search_k0 anyway)
        ("plain_word_k0", "total due", "<p>prefix total due suffix</p>", chain.WORDS),
    ],
)
def test_the_exact_and_flagged_searches_agree_at_budget_zero(
    label: str, gold_text: str, html: str, point: str
):
    """At `k = 0`, the flagged existence search agrees with `collect_windows` across edge cases (D3)."""
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    flagged_hit = bool(chain.windows(gold_toks, out_toks, point, 0, first=True))
    k0_hit = bool(collect_windows_reference(gold_toks, out_toks, point, 0, first=True))
    assert flagged_hit is k0_hit, f"{label}: flagged={flagged_hit} vs k0={k0_hit}"


def test_the_flagged_exact_search_collapses_starts_over_free_runs():
    """At `k = 0`, flagged search with start collapsing visits no more states than uncollapsed search (D3)."""
    html = "<p>" + "<sup>1</sup> " * 300 + "target</p>"
    gold_toks = chain.tokens_of_gold("target")
    out_toks = chain.tokens_of_output(html)
    a = chain.align.cells(gold_toks, chain.WORDS, gold=True)
    b = chain.align.cells(out_toks, chain.WORDS, gold=False)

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


def test_collecting_windows_with_tied_free_runs_keeps_slicing_and_passes():
    """Deterministic tie-breaking keeps `collect_windows` sliced and linear on long tied free runs (D3)."""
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
def test_sliced_window_collection_matches_whole_window_collection(
    claim_parts: list[str],
    leading_marker: bool,
    body_parts: list[str],
    glued: list[bool],
    k: int,
):
    """`search.collect_windows` returns identical windows with slicing forced on or off (D3; chain.md)."""
    claim = ("1. " if leading_marker else "") + " ".join(claim_parts)
    body = "".join(p + ("" if g else " ") for p, g in zip(body_parts, glued, strict=False))
    html = f"<p>{body}</p>"
    a = chain.align.cells(chain.tokens_of_gold(claim), chain.WORDS, gold=True)
    out = chain.tokens_of_output(html)
    b = chain.align.cells(out, chain.WORDS, gold=False)
    saved = (search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE)
    try:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 10**9, 0.0
        whole = list(search.collect_windows(a, b, out, k, whole=False, early_stop=False).items())
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 0, 1.0
        sliced = list(search.collect_windows(a, b, out, k, whole=False, early_stop=False).items())
    finally:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = saved
    assert sliced == whole


def test_tied_free_runs_preserve_order_across_slicing_and_digit_scripts_and_flip_when_swapped():
    """Tied free runs keep `order` across slicing and digit scripts and flip when swapped (A5, D3)."""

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


def test_anchor_slices_empty_nonfree_sigs_do_not_collide_in_page_run():
    """Two groups whose `nonfree_sigs` are both the empty-tuple singleton `()` but whose `free_sigs`
    differ must never collide in the `PAGE_RUN` anchor-signature match cache."""
    from omni_parse_bench.chain import search as chain_search
    from omni_parse_bench.chain.cell_build.cell import Cell, CellKind

    gold_cells = [
        Cell("a", CellKind.CHAR, 0, True, False, False, 0),
        Cell("b", CellKind.CHAR, 0, False, True, False, 0),
        Cell(" ", CellKind.SPACE, 1, True, True, False, 0),
        Cell("c", CellKind.CHAR, 2, True, False, False, 0),
        Cell("d", CellKind.CHAR, 2, False, True, False, 0),
    ]
    # Group 1: all-free cells that do NOT match `a..d` -> `nonfree_sigs == ()`
    g1 = [Cell("z", CellKind.CHAR, i, True, True, True, 0) for i in range(6)]
    # Group 2: all-free cells that DO match `a b c d` -> `nonfree_sigs == ()`
    g2 = [
        Cell("a", CellKind.CHAR, 0, True, False, True, 0),
        Cell("b", CellKind.CHAR, 0, False, True, True, 0),
        Cell("c", CellKind.CHAR, 1, True, False, True, 0),
        Cell("d", CellKind.CHAR, 1, False, True, True, 0),
    ]
    idx1 = chain_search._build_anchor_index(g1)
    idx2 = chain_search._build_anchor_index(g2)
    assert idx1 is not None and idx2 is not None
    assert idx1[3] == () and idx2[3] == () and id(idx1[3]) == id(idx2[3])

    with chain.page_run():
        s1 = chain_search._anchor_slices(gold_cells, g1, k=0, index=idx1)
        s2 = chain_search._anchor_slices(gold_cells, g2, k=0, index=idx2)
    assert s1 == []
    assert s2 is None or len(s2) > 0
