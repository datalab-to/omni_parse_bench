"""`order` and `repeat` runner laws: per-arg budgets, number boundaries, hash-seed invariance, monotonicity,
and text/number copy counts (docs/scoring/order.md, repeat.md)."""

import os
import subprocess
import sys

import pytest

from omni_parse_bench import vocab
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, schema, text_claims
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
