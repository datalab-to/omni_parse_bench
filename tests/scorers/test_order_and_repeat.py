"""`order` and `repeat` runner laws: per-arg budgets, number boundaries, hash-seed invariance, monotonicity,
and text/number copy counts (docs/scoring/order.md, repeat.md)."""

import os
import subprocess
import sys

import pytest

from omni_parse_bench import chain, page as opb_page, vocab
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import ops, repeat, schema, text_claims
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import tests as T


def html(s: str) -> views.Html:
    return views.html(s)


def _load_order(before_md: int, after_md: int):
    t = {
        "id": "t",
        "test_type": "order",
        "output_type": vocab.READS["order"],
        "derivation": vocab.DERIVATIONS[0],
        "tags": [],
        "args": {
            "before": {"text": "abc", "max_diffs": before_md},
            "after": {"text": "abc", "max_diffs": after_md},
        },
        "settings": {},
    }
    return T.test("page", t)


def test_each_arg_of_an_order_test_keeps_its_own_max_diffs():
    assert _load_order(1, 0).params == text_claims.Order("abc", "abc", 1, 0)
    assert _load_order(0, 0).params == text_claims.Order("abc", "abc", 0)


@pytest.mark.parametrize(
    "text, passes",
    [
        ("1. Introduction ... 2. Methods", True),
        ("2. Methods ... 1. Introduction", False),
        ("11. Introduction ... 22. Methods", False),
        ("11. Introduction ... 2. Methods", False),
        ("1. Introduction ... 22. Methods", False),
        ("11. Introduction and 1. Introduction ... 2. Methods", True),
        ("1. Intro duction ... 2. Methods", False),
    ],
)
def test_order_items_are_not_cut_out_of_a_longer_number(text, passes):
    assert (
        text_claims.order(text_claims.Order("1. Introduction", "2. Methods", 0), html(f"<p>{text}</p>"))[0]
        is passes
    )


@pytest.mark.parametrize(
    "text, passes",
    [
        ("Set of 6pcs Summicron used lenses T2.0 then 18mm/f", True),
        ("Set of 6pcs Summicron used lenses t2.018mm/f then 18mm/f", False),
        ("Set of 6pcs Summicron used lenses T2.0 18mm/f", True),
        ("Set of 6pcs Summicron used lenses t2.0 18mm/f", False),
    ],
)
def test_order_squeezed_item_is_not_cut_out_of_a_longer_number(text, passes):
    v = html(f"<p>{text}</p>")
    assert (
        text_claims.order(text_claims.Order("Set of 6pcs Summicron used lenses T2.0", "18mm/f", 0), v)[0]
        is passes
    )


def test_order_reads_folded_text():
    v = html("<p>Alpha section</p><p>Beta section</p>")
    assert text_claims.order(text_claims.Order("alpha section", "beta section", 1), v)[0]


@pytest.mark.parametrize(
    "before, after, text, why",
    [
        (
            "1. Introduction",
            "2. Methods",
            "11. Introduction ... 2. Methods",
            "'before' text '1. Introduction' not found within 0 edits",
        ),
        (
            "1. Introduction",
            "2. Methods",
            "1. Introduction ... 22. Methods",
            "'after' text '2. Methods' not found within 0 edits",
        ),
        (
            "1. Intro duction",
            "2. Methods",
            "11. Introduction ... 2. Methods",
            "'before' text '1. Intro duction' not found within 0 edits",
        ),
        (
            "1. Introduction",
            "2. Methods",
            "Preface ... 2. Methods",
            "'before' text '1. Introduction' not found within 0 edits",
        ),
    ],
)
def test_an_order_item_cut_out_of_a_longer_number_says_so(before, after, text, why):
    ok, got = text_claims.order(text_claims.Order(before, after, 0), html(f"<p>{text}</p>"))
    assert not ok and got.endswith(why)


@pytest.mark.parametrize("md", [0, 1, 2])
def test_order_more_edits_never_lose_an_exact_start(md):
    assert text_claims.order(text_claims.Order("a a", "a a", md), html("<p>a a a a</p>"))[0]
    assert text_claims.order(
        text_claims.Order("Item 1", "Item 1 Item 1", md), html("<p>Item 1 Item 1 Item 1</p>")
    )[0]


_SEED_PROBE = (
    "from omni_parse_bench.scorers.unit_tests import text_claims; "
    "from omni_parse_bench import views; "
    "print(text_claims.order(text_claims.Order('bba', 'b abb', 2), views.html('<p>b ba baa bbb ba</p>'))[0])"
)


def test_order_verdict_does_not_depend_on_the_hash_seed():
    got = set()
    for seed in range(8):
        env = {**os.environ, "PYTHONHASHSEED": str(seed)}
        out = subprocess.run(
            [sys.executable, "-c", _SEED_PROBE], env=env, capture_output=True, text=True, check=True
        )
        got.add(out.stdout.strip())
    assert got == {"True"}, got


def test_order_that_passes_with_fewer_edits_passes_with_more():
    page = html("<p>b b a ab ab</p>")
    got = [text_claims.order(text_claims.Order("aa", "a ba", k), page)[0] for k in range(2)]
    assert got == [False, False] and got[0] <= got[1]


def test_repeat_does_not_count_a_longer_word():
    v = html("<p>Passive Income and Loss</p><p>Nonpassive Income and Loss</p><p>Passive Income and Loss</p>")
    assert repeat.repeat(repeat.Repeat(schema.Text("Passive Income and Loss", 0), 2), v)[0]


@pytest.mark.parametrize(
    "gold, count, text, passes",
    [
        ("1,240", 2, "<p>1,240</p><p>1,240</p>", True),
        ("1,240", 2, "<p>1,240</p>", False),
        ("1,240", 2, "<p>1,240</p><p>1,240</p><p>1,240</p>", False),
        ("1,240", 1, "<p>1,240 and 1240 and 1.240 and 1 240</p>", True),
        ("1,240", 1, "<p>11,240 and 1,2405 and 1,240</p>", True),
        ("1,240", 2, "<p>11,240 and 1,2405 and 1,240</p>", False),
        ("12.5", 2, "<p>12.5, then 12.5. Next, 12.5.7 and 12.5,77</p>", True),
        ("12.5", 3, "<p>12.5, then 12.5. Next, 12.5.7 and 12.5,77</p>", False),
        ("12.5", 1, "<p>(12.5) and $12.5 and 12.5%</p>", False),
        ("12.5", 3, "<p>(12.5) and $12.5 and 12.5%</p>", True),
        ("-4.8%", 1, "<p>-4.8% and 4.8% and \u20134.8 %</p>", False),
        ("-4.8%", 2, "<p>-4.8% and 4.8% and \u20134.8 %</p>", True),
        ("4.8", 1, "<p>-4.8 and 4.8</p>", True),
        ("1,240", 1, "<table><tr><td>1,240</td><td><img alt='1,240'></td></tr></table>", True),
        ("1,000", 1, "<p>1000</p>", False),
        ("1000", 1, "<p>1,000</p>", False),
        ("1,000", 1, "<p>1.000</p>", False),
        ("8.455", 1, "<p>8.4550</p>", False),
        ("8.4550", 1, "<p>8.455</p>", False),
        ("0.50", 1, "<p>0.5</p>", False),
        ("12.50", 1, "<p>1.250</p>", False),
        ("500", 1, "<p>Page 12</p><p>500 items</p>", True),
        ("12 500", 1, "<p>Page 12</p><p>500 items</p>", False),
        ("12 500", 1, "<table><tr><td>12</td><td>500</td></tr></table>", True),
        ("12 500", 1, "<p>12<br>500</p>", True),
        ("12 500", 1, "<p>Total 12 500</p>", True),
        ("500", 2, "<p>Total 12 500</p><p>Fee 500</p>", True),
        ("500", 1, "<p>Total 12 500</p><p>Fee 500</p>", False),
        ("000", 2, "<p>1 000 000</p>", True),
        ("12", 1, "<p>12 500</p>", True),
        ("12", 1, "<p>12 5</p>", True),
        ("10", 2, "<p>10<br>10</p>", True),
        ("10", 2, "<p>10 10</p>", True),
        ("1,240", 2, "<p>1,240 1,240</p>", True),
        ("1,240", 2, "<p>1,240/1,240</p>", True),
        ("10", 2, "<p>10-10</p>", True),
        ("1,240", 1, "<p>1,240,1,240</p>", False),
        ("5", 1, "<p>5,5</p>", False),
        ("2", 1, "<p>Revenue<sup>2</sup> was 2</p>", True),
        ("1", 1, "<p>Smith[1] scored 1</p>", True),
        ("2", 1, "<ol><li>a</li><li>b 2</li></ol>", True),
        ("2", 2, "<ol><li>a</li><li>b 2</li></ol>", False),
    ],
)
def test_repeat_counts_a_number_as_present_finds_it(gold, count, text, passes):
    t = repeat.Repeat(schema.Number(gold), count)
    assert R.VALID["repeat"][0](t)
    ok, why = repeat.repeat(t, html(text))
    assert ok is passes, why


def test_repeat_of_a_number_says_how_many_copies_it_found():
    ok, why = repeat.repeat(repeat.Repeat(schema.Number("1,240"), 3), html("<p>1,240</p><p>1,240</p>"))
    assert not ok and why == "'1,240' appears 2x, not 3x"


def test_repeat_does_not_emit_ghost_cut_window_in_url():
    page = "<p>www.census.gov/prod/cen2010/cph-1-a.pdf</p>"
    out = opb_page.read(page).tokens()
    gold = ops.tokens_of_gold("CPH-1-A")
    [w] = ops.match(gold, out, "folded", 0)
    assert [t.text for t in out[w.first : w.last + 1]] == ["cph", "-", "1", "-", "a"]
    assert repeat.repeat(repeat.Repeat(schema.Text("CPH-1-A", 0), 1), html(page))[0]
    ok, why = repeat.repeat(repeat.Repeat(schema.Text("CPH-1-A", 0), 2), html(page))
    assert not ok and why == "'CPH-1-A' appears 1x, not 2x"

    three = (
        "<p>See CPH-1-A for details.</p>"
        "<p>www.census.gov/prod/cen2010/cph-1-a.pdf</p>"
        "<p>Figure I-2: www.census.gov/prod/cen2010/cph-1-a.pdf</p>"
    )
    assert repeat.repeat(repeat.Repeat(schema.Text("CPH-1-A", 0), 3), html(three))[0]
    two = "<p>See CPH-1-A for details.</p><p>www.census.gov/prod/cen2010/cph-1-a.pdf</p>"
    ok, why = repeat.repeat(repeat.Repeat(schema.Text("CPH-1-A", 0), 3), html(two))
    assert not ok and why == "'CPH-1-A' appears 2x, not 3x"


@pytest.mark.parametrize(
    "claim, body",
    [
        ("1/2", "lead a(1/2) tail"),
        ("<0.05", "lead p&lt;0.05 tail"),
        ("%5", "lead x%5 tail"),
        ("$5", "lead price=$5 tail"),
        ("-5", "lead a(-5) tail"),
        ("K-1", "lead 5 W·K-1 tail"),
    ],
)
def test_repeat_counts_cuttable_code_once_not_twice(claim, body):
    v = html(f"<p>{body}</p>")
    assert repeat.repeat(repeat.Repeat(schema.Text(claim, 0), 1), v)[0]
    assert not repeat.repeat(repeat.Repeat(schema.Text(claim, 0), 2), v)[0]


def test_order_and_unit_exponent_cut_window_place_tokens_and_cells_in_page_coordinates():
    v = html("<p>hello world foo/bar-1-a/baz after</p>")
    assert text_claims.order(text_claims.Order("bar-1-a", "baz", 0), v)[0]
    assert not text_claims.order(text_claims.Order("baz", "bar-1-a", 0), v)[0]

    exp_page = "<p>foo 5 W·K-1 baz bar</p>"
    out = chain.tokens_of_output(exp_page)
    [w] = ops.match(ops.tokens_of_gold("1"), out, "folded", 0)
    assert out[w.first].text == "1" and w.first == w.last
    b_out = chain.cells(out, chain.WORDS, gold=False)
    tok_cells = [i for i, c in enumerate(b_out) if c.tok == w.first]
    assert w.lo == tok_cells[0] and w.hi == tok_cells[-1] + 1
    assert text_claims.order(text_claims.Order("1", "baz", 0), html(exp_page))[0]
    assert not text_claims.order(text_claims.Order("baz", "1", 0), html(exp_page))[0]


def test_with_cuts_maps_cell_bounds_in_forked_cell_coordinates():
    """`_with_cuts` maps newly discovered cut windows in the same forked cell coordinate space
    (`_searched_cells`) as `_windows_read`, so forks inside `alt` or earlier in `out` never corrupt
    `Window.(lo, hi)` or invert `order` diagnostics."""
    from omni_parse_bench.chain.policy import Policy
    from omni_parse_bench.chain.windows import _searched_cells, _tok_cell_spans

    # Break 1: fork `(47,5)` inside `alt` before multi-cell token `12345`
    h1 = "<p>a/(47,5)/12345....b</p>"
    out1 = chain.tokens_of_output(h1)
    gold1 = ops.tokens_of_gold("12345")
    ws1 = ops.match(gold1, out1, "folded", 0)
    b1 = _searched_cells(gold1, out1, chain.WORDS, Policy())
    spans1 = _tok_cell_spans(b1)
    assert [(w.first, w.last, w.lo, w.hi) for w in ws1] == [(6, 7, 13, 19), (6, 6, 13, 18)]
    for w in ws1:
        assert spans1[w.first][0] <= w.lo < w.hi <= spans1[w.last][1], (w, spans1)
        assert b1[w.lo].sym == "1"

    # Break 2: fork `(47,8)` earlier in `out` puts base and cut windows in one coordinate space
    h2 = "<p>(47,8) a/12345....b</p>"
    out2 = chain.tokens_of_output(h2)
    ws2 = ops.match(gold1, out2, "folded", 0)
    b2 = _searched_cells(gold1, out2, chain.WORDS, Policy())
    spans2 = _tok_cell_spans(b2)
    assert [(w.first, w.last, w.lo, w.hi) for w in ws2] == [(6, 7, 13, 19), (6, 6, 13, 18)]
    for w in ws2:
        assert spans2[w.first][0] <= w.lo < w.hi <= spans2[w.last][1], (w, spans2)
        assert b2[w.lo].sym == "1"
    ok2, why2 = text_claims.order(text_claims.Order("12345", "b", 0), html(h2))
    assert ok2 and why2 == "", (ok2, why2)

    # Break 3: multiple forks at k=1 never invert cut window hi < base window lo on same token
    h3 = "<p>(47,8) (12,3) a/12345....b</p>"
    out3 = chain.tokens_of_output(h3)
    ws3 = ops.match(gold1, out3, "folded", 1)
    b3 = _searched_cells(gold1, out3, chain.WORDS, Policy())
    spans3 = _tok_cell_spans(b3)
    assert all(w.lo < w.hi for w in ws3)
    for w in ws3:
        assert spans3[w.first][0] <= w.lo < w.hi <= spans3[w.last][1], (w, spans3)

    # Ambiguous `x±5` fork before and inside cuttable code
    for h_pm in ("<p>x±5 a/12345....b</p>", "<p>a/x±5/12345....b</p>"):
        out_pm = chain.tokens_of_output(h_pm)
        ws_pm = ops.match(gold1, out_pm, "folded", 0)
        b_pm = _searched_cells(gold1, out_pm, chain.WORDS, Policy())
        spans_pm = _tok_cell_spans(b_pm)
        for w in ws_pm:
            assert spans_pm[w.first][0] <= w.lo < w.hi <= spans_pm[w.last][1], (h_pm, w, spans_pm)
            assert b_pm[w.lo].sym == "1"


@pytest.mark.parametrize(
    "num, body, n_real",
    [
        ("0.05", "<p>p&lt;0.05 and azide/0.05% Tween</p>", 2),
        ("10.1016", "<p>doi:10.1016/j.cell.2024.01</p>", 1),
        ("12", "<p>2024年/12月/01日</p>", 1),
    ],
)
def test_repeat_number_and_first_parity_on_cuttable_codes(num, body, n_real):
    v = html(body)
    assert repeat.repeat(repeat.Repeat(schema.Number(num), n_real), v)[0]
    assert not repeat.repeat(repeat.Repeat(schema.Number(num), n_real + 1), v)[0]
    out = chain.tokens_of_output(body)
    gold = ops.tokens_of_gold(num)
    for k in (0, 1):
        ws = chain.windows(gold, out, chain.WORDS, k, first=False)
        first_ws = chain.windows(gold, out, chain.WORDS, k, first=True)
        assert bool(ws) == bool(first_ws)


def test_token_index_handles_zero_width_duplicates_and_unordered_streams():
    from omni_parse_bench.chain.windows import _token_index

    # Zero-width BULLET tokens in <ul><li>
    ul = "<ul><li>foo/bar-1-a/baz</li></ul>"
    out_ul = chain.tokens_of_output(ul)
    gold_ul = ops.tokens_of_gold("bar-1-a")
    [w_ul] = ops.match(gold_ul, out_ul, "folded", 0)
    assert [t.text for t in out_ul[w_ul.first : w_ul.last + 1]] == ["bar", "-", "1", "-", "a"]

    # Unordered stream with duplicate tokens: min_pos enforces first_t <= last_t
    out_base = chain.tokens_of_output("<p>a 5 W·K-1 b</p>")
    dup_out = list(out_base) + list(out_base)
    starts = [t.start for t in dup_out]
    by_tok: dict = {}
    for pos, t in enumerate(dup_out):
        by_tok.setdefault(t, []).append(pos)
    t_first = dup_out[len(out_base) + 1]
    t_last = dup_out[len(out_base) + 3]
    i_first = _token_index(
        dup_out, starts, False, t_first, is_last=False, min_pos=len(out_base), by_tok=by_tok
    )
    i_last = _token_index(
        dup_out, starts, False, t_last, is_last=True, min_pos=i_first, by_tok=by_tok
    )
    assert i_first == len(out_base) + 1 and i_last == len(out_base) + 3 and i_first <= i_last
