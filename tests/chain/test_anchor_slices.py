"""The search reads a long cell group in the slices its anchors leave (`search._anchor_slices`), and that
never changes a window: the windows, their costs, their cell bounds and their order are those of the search
over the whole group. The property forces slicing on small pages (no size or share threshold) and compares
the two searches window for window; the work test checks that slicing is on for a long page and cuts its
work."""

import contextlib
import random

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from omni_parse_bench import chain, work
from omni_parse_bench.chain import search
from omni_parse_bench.chain.core import Cell, Window


@contextlib.contextmanager
def _slicing(on: bool, *, forced: bool = True):
    """Run with anchor slicing on or bypassed (whole-group reference); `forced` drops the size/share caps."""
    saved = search._anchor_slices, search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE
    if not on:
        search._anchor_slices = lambda *a, **kw: None
    elif forced:
        search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = 0, 1.0
    try:
        yield
    finally:
        search._anchor_slices, search._SLICE_MIN_CELLS, search._SLICE_MAX_SHARE = saved


def _both(gold_text: str, html: str, k: int, point: str = chain.WORDS):
    gold, out = chain.tokens_of_gold(gold_text), chain.tokens_of_output(html)
    with _slicing(False):
        whole = chain.windows(gold, out, point, k)
    with _slicing(True):
        sliced = chain.windows(gold, out, point, k)
    return whole, sliced


# Words of their own letters (so an anchor is rare), in any case, some accented or of another script, and what
# a page prints between and inside them: blanks, breaks, blocks, marks, raised digits, numbers, a soft or a
# line-end hyphen, glued words.
LETTERS = "abcdefghijklmnopqrstuvwxyzéüçßαβγабв"
WORDS = st.text(alphabet=LETTERS, min_size=1, max_size=9).map(
    lambda w: w.upper() if len(w) % 3 == 0 else (w.capitalize() if len(w) % 3 == 1 else w)
)
SEPARATORS = st.sampled_from(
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


def _page(words: list[str], seps: list[str]) -> str:
    body = "".join(w + s for w, s in zip(words, seps, strict=True))
    return f"<p>{body}</p>" if "<td>" not in body else f"<table><tr><td>{body}</td></tr></table>"


def _edit(text: str, rng: random.Random, n: int) -> str:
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
    words=st.lists(WORDS, min_size=4, max_size=60),
    data=st.data(),
    k=st.integers(min_value=0, max_value=4),
    edits=st.integers(min_value=0, max_value=5),
    seed=st.integers(min_value=0, max_value=2**16),
)
def test_sliced_search_gives_the_windows_of_the_whole_search(words, data, k, edits, seed):
    seps = data.draw(st.lists(SEPARATORS, min_size=len(words), max_size=len(words)))
    html = _page(words, seps)
    lo = data.draw(st.integers(min_value=0, max_value=len(words) - 1))
    hi = data.draw(st.integers(min_value=lo + 1, max_value=min(len(words), lo + 12)))
    gold = _edit(" ".join(words[lo:hi]), random.Random(seed), edits)
    if not gold.strip():
        return
    whole, sliced = _both(gold, html, k)
    assert sliced == whole


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    words=st.lists(WORDS, min_size=4, max_size=40),
    data=st.data(),
    k=st.integers(min_value=0, max_value=3),
)
def test_a_gold_from_elsewhere_finds_what_the_whole_search_finds(words, data, k):
    # a claim the page need not hold at all: the slices may be empty
    seps = data.draw(st.lists(SEPARATORS, min_size=len(words), max_size=len(words)))
    gold = " ".join(data.draw(st.lists(WORDS, min_size=1, max_size=8)))
    whole, sliced = _both(gold, _page(words, seps), k)
    assert sliced == whole


FILLER = " ".join(f"filler{c}{d}" for c in "bcdfg" for d in "hjklmnpqrs")


# Each case is a window the search must find, and the slicing rule it tests: an anchor's slice reaches k held
# cells further than its gold cells before it (start) and after it (end); an anchor letter may meet a free
# output cell (the raised `a` is free from Cased on) with free cells between its letters; the page's letters
# are compared with case folded, as `_sub` compares a unit candidate; a Cased claim keeps its case.
W, C = chain.WORDS, chain.CASED
EDGES = {
    # k + 1 = 3 anchors, two of them edited: the window rests on the clean one alone
    "k held cells inserted before the clean anchor": ("ab longanchorword cd", "aqb longanchorword cxd", 2, W),
    "k held cells inserted after the clean anchor": ("longanchorword ab cd", "longanchorword aqb cxd", 2, W),
    "an anchor letter on a free raised cell, Cased": ("Smitha", "Smith<sup>a</sup> said", 0, C),
    "an anchor letter on a free raised cell, Words": ("smitha writes", "Smith<sup>a</sup> writes", 0, W),
    "a Cased claim with capitals": ("Alpha Bravo", "Alpha Bravo", 0, C),
    "a Words claim against capitals": ("alpha bravo charlie", "ALPHA Bravo cHARLIE", 0, W),
    # one word, budget 2: split into three runs (`devel`, `pm`, `nts`) with a letter left out between each
    # two; two edits in two runs, and a swap of a run's last letter with the letter left out after it
    "a split word, an edit in two of its runs": ("developments", "dxvelopmentz", 2, W),
    "a split word, a swap beside a letter left out": ("developments", "devleopmemts", 2, W),
    "a split word, a swap inside a run": ("developments", "dveelopmenst", 2, W),
    "a split word, a swap over the letter left out": ("developments", "deveolpmentz", 2, W),
}


def test_the_edges_of_a_slice_keep_their_window():
    for name, (gold, printed, k, point) in EDGES.items():
        whole, sliced = _both(gold, f"<p>{FILLER} {printed} {FILLER}</p>", k, point)
        assert whole, name
        assert sliced == whole, name


def _long_page(n: int, seed: int = 7) -> tuple[str, list[str]]:
    rng = random.Random(seed)
    letters = "abcdefghijklmnopqrstuvwxyz"
    words = ["".join(rng.choice(letters) for _ in range(rng.randint(3, 9))) for _ in range(n)]
    return "<p>" + " ".join(words) + "</p>", words


def test_a_long_page_is_searched_in_slices_with_less_work():
    html, words = _long_page(3000)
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
    gold = [cell._replace(sym=ch, tok=i) for i, ch in enumerate("ab")]  # one anchor
    out = [cell._replace(sym=ch, tok=i) for i, ch in enumerate("ab" * 10)]
    assert search._anchor_slices(gold, out, 0) is not None
    assert search._anchor_slices(gold, out, 1) is None


def test_a_tie_between_equal_windows_is_seen():
    w = Window(3, 5, 1, 10, 20)
    assert search._ties([((3, 5), w), ((3, 5), w._replace(lo=11))])
    assert not search._ties([((3, 5), w), ((3, 5), w._replace(lo=11, cost=2))])
    assert search._ties([((3, 5), w), ((3, 5, 10, 19), w._replace(hi=19))])
    assert not search._ties([((3, 5), w), ((4, 5), w._replace(first=4))])
