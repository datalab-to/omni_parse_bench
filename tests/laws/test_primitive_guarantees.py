"""Generated property tests of 'What each primitive guarantees' (laws.md section 0c): one test per guarantee,
over small deterministic pages and claims of plain words, with an independent enumerator as the oracle."""

from __future__ import annotations

import functools
import itertools
import math
import os
import random
import re

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from omni_parse_bench import chain, work
from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import ops, runners, schema, text_claims

from .conftest import witness_check

_WORDS = ["ab", "ba", "abc", "cab", "b", "a", "bca", "acb", "aab"]
_BUDGETS = [0, 1, 2, 3]
_POINTS = ["Cased", "Words"]
_CASES = 400
_NUMBERS = ["7", "12", "1,234.50", "-7", "3.14", "$5", "5%", "2024"]
_RICH = [
    "a<sup>1</sup>",
    "x\u00b2",
    "see [2]",
    "$x+1$",
    "<b>ab</b>",
    "ab<br>cab",
    "<s>b</s>a",
    "caf\u00e9",
    "\u0628\u0643",
]

# every relation below ranges over this many generated batches (30 on a laptop; the pool sets
# OPB_GENERATED_EXAMPLES higher): derandomized, a fixed budget, no deadline
_GENERATED = settings(
    derandomize=True,
    max_examples=int(os.environ.get("OPB_GENERATED_EXAMPLES", "30")),
    deadline=None,
    suppress_health_check=list(HealthCheck),
)
_SEEDS = st.integers(0, 2**31 - 1)


def _rich_cases(seed, n=6):
    """Deterministic (claim, html) pairs over richer pages: words, numbers, currency, marks, maths, lists,
    tables, struck runs, accents and Arabic letters, and claims cut from the page's own tokens."""
    rng = random.Random(seed)
    pool = _WORDS + _NUMBERS + _RICH
    out = []
    for _ in range(n):
        items = [rng.choice(pool) for _ in range(rng.randint(2, 7))]
        shape = rng.choice(["p", "li", "td", "mixed"])
        if shape == "p":
            html = f"<p>{' '.join(items)}</p>"
        elif shape == "li":
            html = "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"
        elif shape == "td":
            html = "<table><tr>" + "".join(f"<td>{i}</td>" for i in items) + "</tr></table>"
        else:
            html = f"<h2>{items[0]}</h2><p>{' '.join(items[1:])}</p>"
        take = rng.randint(1, 3)
        start = rng.randrange(len(items))
        claim = " ".join(items[start : start + take])
        for tag in ("<sup>", "</sup>", "<b>", "</b>", "<s>", "</s>", "<br>"):
            claim = claim.replace(tag, "")
        if rng.random() < 0.3:
            claim = rng.choice(pool)
        out.append((claim, html))
    return out


def _all_cases(seed, n=6):
    """Plain-word cases wrapped as a page, and the rich ones: (claim, html)."""
    plain = [(c, f"<p>{p}</p>") for c, p in _cases(seed, n)]
    return plain + _rich_cases(seed, n)


def _cases(seed, n=_CASES):
    """Deterministic (claim, page) pairs of plain words: the claim one to three words, glued or spaced."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        page = " ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 4)))
        claim = " ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 3)))
        if rng.random() < 0.4:
            claim = claim.replace(" ", "")
        out.append((claim, page))
    return out


def _html(page):
    return page if page.startswith("<") else f"<p>{page}</p>"


def _tokens(claim, page):
    return chain.tokens_of_gold(claim), chain.tokens_of_output(_html(page))


def _found(claim, page, point, k):
    gold, out = _tokens(claim, page)
    return chain.match(gold, out, point, k)


def _verdict(claim, page, k, cased=True):
    arg = schema.Present(schema.Text(claim, k, exact_case=cased))
    return text_claims.present(arg, views.html(_html(page)))[0]


_INF = 99


def _cost(a, b):
    """The cost of D3 over the cells of two plain strings: insertions, deletions, substitutions and adjacent
    swaps of letters; a blank is replaced only by a blank and is never swapped."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            x, y = a[i - 1], b[j - 1]
            sub = 0 if x == y else (_INF if (x == " ") != (y == " ") else 1)
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + sub)
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y and x != y and " " not in (x, y):
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _least_cost(claim, page):
    words = page.split()
    spans = ((i, j) for i in range(len(words)) for j in range(i + 1, len(words) + 1))
    return min(_cost(claim, " ".join(words[i:j])) for i, j in spans)


@pytest.mark.parametrize("k", _BUDGETS)
@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_claim_is_found_exactly_when_some_window_costs_at_most_the_budget(seed, k):
    """Proposition: A claim is found exactly when some window of the page costs at most the budget."""
    for claim, page in _cases(seed):
        with witness_check(locals()):
            assert _verdict(claim, page, k) == (_least_cost(claim, page) <= k), (claim, page, k)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_more_budget_never_loses_a_find(seed):
    """Proposition: More budget never loses a find."""
    for claim, html in _all_cases(seed):
        for point in _POINTS:
            with witness_check(locals()):
                for k in range(3):
                    assert _found(claim, html, point, k) <= _found(claim, html, point, k + 1)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_looser_level_never_loses_a_find(seed):
    """Proposition: A looser level never loses a find."""
    rng = random.Random(seed)
    for claim, html in _all_cases(seed):
        html = "".join(c.upper() if c.isalpha() and rng.random() < 0.2 else c for c in html)
        for k in range(3):
            with witness_check(locals()):
                assert _found(claim, html, "Cased", k) <= _found(claim, html, "Words", k)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_content_outside_a_window_never_removes_a_find(seed):
    """Proposition: Content outside a window never removes a find."""
    rng = random.Random(seed)
    for claim, html in _all_cases(seed):
        before, after = (" ".join(rng.choice(_WORDS) for _ in range(rng.randint(0, 3))) for _ in range(2))
        for k in range(3):
            if _verdict(claim, html, k):
                with witness_check(locals()):
                    assert _verdict(claim, f"<p>{before}</p>{html}<p>{after}</p>", k), (claim, html, k)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_the_reading_of_a_page_does_not_depend_on_the_claim(seed):
    """Proposition: The page's reading does not depend on the claim."""
    for claim, html in _all_cases(seed):
        first = [repr(t) for t in chain.tokens_of_output(html)]
        chain.match(chain.tokens_of_gold(claim), chain.tokens_of_output(html), "Cased", 2)
        chain.match(chain.tokens_of_gold(claim[::-1]), chain.tokens_of_output(html), "Words", 1)
        assert first == [repr(t) for t in chain.tokens_of_output(html)], (claim, html)


def _states(claim, page, run=None):
    work.reset()
    (run or _run_match)(claim, f"<p>{page}</p>")
    return work.snapshot().get("search_states", 0)


def _run_match(claim, html):
    chain.match(chain.tokens_of_gold(claim), chain.tokens_of_output(html), "Cased", 2)


def _count_work(claim, html, monkeypatch):
    out = chain.tokens_of_output(html)
    wins = chain.windows(chain.tokens_of_gold(claim), out, "Cased", 2)
    cmps = 0
    real_sorted = sorted

    def counted_sorted(seq, *, key=None, reverse=False):
        def cmp(a, b):
            nonlocal cmps
            cmps += 1
            ka = key(a) if key is not None else a
            kb = key(b) if key is not None else b
            return -1 if ka < kb else (1 if ka > kb else 0)

        return real_sorted(seq, key=functools.cmp_to_key(cmp), reverse=reverse)

    monkeypatch.setattr(ops, "sorted", counted_sorted, raising=False)
    ops.non_overlapping(wins)
    # greedy scan does len(wins) steps; total work <= W * (ceil(log2(W + 1)) + 1)
    return cmps + len(wins), len(wins), len(out)


def _seq_gap_calls(claim, html):
    out = chain.tokens_of_output(html)
    layers = [chain.windows(chain.tokens_of_gold(w), out, "Cased", 2) for w in claim.split()[:3]]
    calls = 0

    def counted_gap(_a, _b):
        nonlocal calls
        calls += 1
        return True

    ops.seq(layers, [counted_gap] * (len(layers) - 1))
    L = max(len(layers) - 1, 0)
    W = max((len(layer) for layer in layers), default=0)
    return calls, L, W, len(out)


def _seq_nogap_calls(claim, html, monkeypatch):
    out = chain.tokens_of_output(html)
    layers = [chain.windows(chain.tokens_of_gold(w), out, "Cased", 2) for w in claim.split()[:3]]
    calls = 0
    real_before = chain.before

    def counted_before(a, b):
        nonlocal calls
        calls += 1
        return real_before(a, b)

    monkeypatch.setattr(chain, "before", counted_before)
    ops.seq(layers, [None] * (len(layers) - 1))
    L = max(len(layers) - 1, 0)
    W = max((len(layer) for layer in layers), default=0)
    return calls, L, W, len(out)


def _doubling(run, claim):
    constant = 4 * work.BOUNDS["states_per_cell_pair"] * (len(claim) + 1)
    for n in (20, 40, 80, 160):
        page = " ".join(_WORDS[i % len(_WORDS)] for i in range(n))
        doubled = " ".join(_WORDS[i % len(_WORDS)] for i in range(2 * n))
        assert _states(claim, doubled, run) <= 2 * _states(claim, page, run) + constant, (claim, n)


@pytest.mark.parametrize("claim", ["ab cab", "abc", "bca ab ba", "b", "7 12", "ab ba cab"])
def test_the_work_of_a_match_grows_at_most_linearly_in_the_page(claim):
    """Proposition: Work is bounded in the page: doubling the page at most doubles the counted work, plus a
    constant."""
    _doubling(_run_match, claim)


@pytest.mark.parametrize("claim", ["ab cab", "abc", "bca ab ba", "b", "7 12", "ab ba cab"])
def test_the_work_of_a_count_and_of_a_sequence_grows_at_most_linearly_in_the_page(claim, monkeypatch):
    """Proposition: The work of a count and of a sequence is bounded in the page: count obeys
    T*(log2(T) + 1), gap-free seq obeys seqDPWork_any_le (<= L * 2W), and seq with a gap rule obeys
    seqDPWork_le (<= L * W^2) with W <= |page|."""
    for n in (20, 40, 80, 160):
        html = "<p>" + " ".join(_WORDS[i % len(_WORDS)] for i in range(n)) + "</p>"
        c_work, Wc, page_len_c = _count_work(claim, html, monkeypatch)
        assert Wc <= page_len_c and c_work <= Wc * (math.ceil(math.log2(Wc + 1)) + 1), (claim, n, c_work, Wc)
        gap_calls, L, W, page_len = _seq_gap_calls(claim, html)
        assert W <= page_len and gap_calls <= L * W * W, (claim, n, gap_calls, L, W)
        nogap_calls, L2, W2, page_len2 = _seq_nogap_calls(claim, html, monkeypatch)
        assert W2 <= page_len2 and nogap_calls <= L2 * 2 * W2, (claim, n, nogap_calls, L2, W2)


def _windows(claim, page, point, k):
    gold, out = _tokens(claim, page)
    return chain.windows(gold, out, point, k)


def _count(claim, page, point, k):
    return len(ops.non_overlapping(_windows(claim, page, point, k)))


@pytest.mark.parametrize("k", [0, 1, 2])
@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_count_of_one_or_more_is_exactly_a_find(seed, k):
    """Proposition: A count of one or more is exactly a find."""
    for claim, html in _all_cases(seed):
        for point in _POINTS:
            with witness_check(locals()):
                assert (_count(claim, html, point, k) >= 1) == _found(claim, html, point, k), (claim, html)


def _max_disjoint(windows):
    for size in range(len(windows), 0, -1):
        for combo in itertools.combinations(windows, size):
            if all(chain.before(a, b) or chain.before(b, a) for a, b in itertools.combinations(combo, 2)):
                return size
    return 0


@pytest.mark.parametrize("k", [0, 1, 2])
@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_count_is_the_largest_set_of_non_overlapping_windows(seed, k):
    """Proposition: A count is the largest set of non-overlapping windows."""
    for claim, html in _all_cases(seed):
        windows = _windows(claim, html, "Cased", k)
        if len(windows) > 9:
            continue
        with witness_check(locals()):
            assert len(ops.non_overlapping(windows)) == _max_disjoint(windows), (claim, html, k)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_count_is_monotone_and_disjoint_content_never_lowers_it(seed):
    """Proposition: A count is monotone and disjoint content never lowers it: at no budget the count grows
    with the looser level and with content added outside every window; above no budget only 'at least one'
    and 'none' are defined, and they are monotone."""
    for claim, html in _all_cases(seed):
        with witness_check(locals()):
            assert _count(claim, html, "Words", 0) >= _count(claim, html, "Cased", 0), (claim, html)
            for point in _POINTS:
                assert _count(claim, f"{html}<p>zz</p>{html}", point, 0) >= _count(claim, html, point, 0)
                ones = [_count(claim, html, point, k) >= 1 for k in range(4)]
                assert ones == sorted(ones), (claim, html, ones)


def _numerals(html):
    """The digits of the page's text written in Arabic-Indic digits; markup and maths are left as written."""
    parts = re.split(r"(<[^>]*>|\$[^$]*\$)", html)
    return "".join(x if x.startswith(("<", "$")) else x.translate(_ARABIC_INDIC) for x in parts)


_ARABIC_INDIC = str.maketrans("0123456789", "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669")


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_count_and_a_sequence_do_not_depend_on_the_claim_and_are_invariant_like_a_match(seed):
    """Proposition: A count and a sequence do not depend on the claim and are invariant like a match."""
    for claim, html in _all_cases(seed):
        other = claim.translate(_ARABIC_INDIC)
        mapped = _numerals(html)
        alone = _count(claim, html, "Words", 0)
        with witness_check(locals()):
            _count(other, html, "Cased", 2)  # another claim runs in between
            assert _count(claim, html, "Words", 0) == alone, (claim, html)
        pair = (claim.split() * 2)[:2]
        mapped_pair = [w.translate(_ARABIC_INDIC) for w in (pair[0], pair[-1])]
        for k in range(2):
            with witness_check(locals()):
                first = _seq_html(pair[0], pair[-1], html, k)
                _seq_html(other, other, html, 2)  # another sequence runs in between
                assert _seq_html(pair[0], pair[-1], html, k) == first, (claim, html)
                if "$" not in html:  # a dollar is a maths delimiter or a price: written as is in both pages
                    assert _count(other, mapped, "Words", 0) == alone, (claim, html)
                    assert _seq_html(*mapped_pair, mapped, k) == first, (claim, html)


def _seq_html(first, second, html, k, point="Cased", gap=None):
    out = chain.tokens_of_output(html)
    layers = [chain.windows(chain.tokens_of_gold(w), out, point, k) for w in (first, second)]
    return ops.seq(layers, [gap])


def _anchors(rng):
    page = " ".join(rng.choice(_WORDS) for _ in range(rng.randint(2, 6)))
    return rng.choice(_WORDS), rng.choice(_WORDS), page


def _seq(first, second, page, k, point="Cased", gap=None):
    return _seq_html(first, second, _html(page), k, point, gap)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_sequence_holds_exactly_when_matching_windows_follow_in_order(seed):
    """Proposition: A sequence holds exactly when matching windows follow in order."""
    rng = random.Random(seed)
    for _ in range(6):
        first, second, page = _anchors(rng)
        for k in range(3):
            w1, w2 = _windows(first, page, "Cased", k), _windows(second, page, "Cased", k)
            expected = any(chain.before(a, b) for a in w1 for b in w2)
            with witness_check(locals()):
                assert _seq(first, second, page, k) == expected, (first, second, page, k)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_sequence_inherits_the_match_guarantees_per_anchor(seed):
    """Proposition: A sequence inherits the match guarantees per anchor."""
    rng = random.Random(seed)
    for _ in range(6):
        first, second, page = _anchors(rng)
        before, after = (" ".join(rng.choice(_WORDS) for _ in range(rng.randint(0, 2))) for _ in range(2))
        for k in range(3):
            if _seq(first, second, page, k):
                with witness_check(locals()):
                    assert _seq(first, second, page, k + 1)
                    assert _seq(first, second, page, k, "Words")
                    assert _seq(first, second, f"{before} {page} {after}", k)


def _two_words_at_most(left, right):
    return right.first - left.last <= 2


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_gap_constraint_reads_only_the_text_between_two_windows(seed):
    """Proposition: A gap constraint reads only the text between two windows: a gap rule of the words between
    the windows gives the same verdict whatever stands before the first window or after the second."""
    rng = random.Random(seed)
    for _ in range(6):
        first, second, page = _anchors(rng)
        pad = " ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 3)))
        with witness_check(locals()):
            if _seq(first, second, page, 0, gap=_two_words_at_most):
                assert _seq(first, second, f"{pad} {page} {pad}", 0, gap=_two_words_at_most)


_CONTROLS = "".join(chr(c) for c in range(0x20)) + "\x7f\x85\u200b\u2028\u2029\ufeff"
_PATHOLOGICAL_PAGES = [
    "",
    " ",
    " " * 500,
    "<p></p>",
    "<p>&nbsp;</p>",
    "<div>" * 150 + "x" + "</div>" * 150,
    "<p>" + "a " * 3000 + "</p>",
    "<table>" + "<tr><td>1</td></tr>" * 200 + "</table>",
    "<p>" + _CONTROLS + "</p>",
    "<p>" + "\u202e\u0301" * 50 + "</p>",
    "<ul>" + "<li>x" * 100 + "</ul>",
]
_PATHOLOGICAL_CLAIMS = ["", " ", "a", "a a", _CONTROLS, "7", "-", "$", "\u0301", "x" * 300]


def _check_primitives_on_page(html, claims):
    with chain.page_run():
        view = views.html(html)
        out = chain.tokens_of_output(html)
        for claim in claims:
            for k in (0, 2):
                with witness_check(locals()):
                    verdict = text_claims.present(schema.Present(schema.Text(claim, k)), view)[0]
                    assert isinstance(verdict, bool)
                    windows = chain.windows(chain.tokens_of_gold(claim), out, "Words", k)
                    assert isinstance(len(ops.non_overlapping(windows)), int)
                    order = text_claims.Order(claim, claim, k)
                    assert isinstance(runners.run("order", order, view)[0], bool)


def test_every_primitive_returns_a_verdict_on_pathological_inputs():
    """Proposition: Every primitive and every verdict rule returns a verdict on every pathological input:
    empty, blank, deeply nested, very long and control-character pages and claims."""
    claims = _PATHOLOGICAL_CLAIMS + _WORDS[:3]
    for html in _PATHOLOGICAL_PAGES:
        _check_primitives_on_page(html, claims)


@settings(_GENERATED)
@given(seed=_SEEDS)
@example(seed=12)
def test_every_primitive_returns_a_verdict_on_every_input(seed):
    """Proposition: Every primitive and every verdict rule returns a verdict on every input: generated pages
    paired with pathological and plain-word claims."""
    rng = random.Random(seed)
    claims = _PATHOLOGICAL_CLAIMS + [rng.choice(_WORDS) for _ in range(3)]
    for _, page in _cases(seed, 40):
        _check_primitives_on_page(f"<p>{page}</p>", claims)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_a_change_outside_a_window_never_changes_that_window(seed):
    """Proposition: A change outside a window never changes that window's verdict: a claim found with cost
    `c` in a page is found with cost at most `c` in that page with content before and after it."""
    rng = random.Random(seed)
    for claim, html in _all_cases(seed):
        before, after = (" ".join(rng.choice(_WORDS) for _ in range(rng.randint(0, 3))) for _ in range(2))
        least = next((k for k in range(4) if _found(claim, html, "Cased", k)), None)
        if least is not None:
            with witness_check(locals()):
                assert _found(claim, f"<p>{before}</p>{html}<p>{after}</p>", "Cased", least), (claim, html)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_the_edit_cost_is_zero_for_equal_cells_symmetric_and_monotone_in_the_level(seed):
    """Proposition: The edit cost is zero exactly for equal cells, symmetric, and monotone in the level."""
    rng = random.Random(seed)
    for _ in range(6):
        a, b = (" ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 3))) for _ in range(2))
        if rng.random() < 0.3:
            b = a
        ga, gb = chain.tokens_of_gold(a), chain.tokens_of_gold(b)
        for k in range(3):
            with witness_check(locals()):
                assert chain.equal(ga, gb, "Cased", 0) == (a == b)
                assert chain.equal(ga, gb, "Cased", k) == chain.equal(gb, ga, "Cased", k), (a, b, k)
                assert chain.equal(ga, gb, "Cased", k) <= chain.equal(ga, gb, "Words", k), (a, b, k)


_FOLDS = {"case": fold.fold_case, "arabic joining": fold.arabic_joining, "sara am": fold.sara_am}


@settings(_GENERATED)
@given(seed=_SEEDS)
@example(seed=15)
@pytest.mark.parametrize("name", list(_FOLDS))
def test_each_fold_is_idempotent(name, seed):
    """Proposition: Each fold is idempotent: over every code point and over random strings of them."""
    apply = _FOLDS[name]
    rng = random.Random(seed)
    points = [chr(c) for c in range(0x30000) if not 0xD800 <= c <= 0xDFFF]
    strings = points + [
        "".join(rng.choice(points[:0x3000]) for _ in range(rng.randint(2, 8))) for _ in range(3000)
    ]
    for text in strings:
        once = apply(text)
        assert apply(once) == once, (name, text.encode("unicode_escape"))


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_the_verdict_does_not_depend_on_evaluation_order_or_caching(seed):
    """Proposition: The verdict does not depend on evaluation order or caching: claims shuffled, and a page
    read fresh each time or once give equal verdicts."""
    rng = random.Random(seed)
    pairs = _all_cases(seed, 8)
    fresh = {(c, p): _verdict(c, p, 1) for c, p in pairs}
    shuffled = pairs[:]
    rng.shuffle(shuffled)
    cache = {}
    for claim, page in shuffled:
        view = cache.setdefault(page, views.html(_html(page)))
        arg = schema.Present(schema.Text(claim, 1, exact_case=True))
        with witness_check(locals()):
            assert text_claims.present(arg, view)[0] == fresh[(claim, page)], (claim, page)


@settings(_GENERATED)
@given(seed=_SEEDS)
def test_each_verdict_rule_is_one_predicate_over_one_primitives_result(seed):
    """Proposition: Each verdict rule is one predicate over one primitive's result: present is a find,
    order is a sequence of its two anchors."""
    rng = random.Random(seed)
    for claim, html in _all_cases(seed):
        for k in range(3):
            with witness_check(locals()):
                assert _verdict(claim, html, k, cased=False) == _found(claim, html, "Words", k)
    for _ in range(6):
        first, second, page = _anchors(rng)
        view = views.html(_html(page))
        for k in range(2):
            with witness_check(locals()):
                got = runners.run("order", text_claims.Order(first, second, k), view)[0]
                assert got == _seq(first, second, page, k, "Words"), (first, second, page, k)
