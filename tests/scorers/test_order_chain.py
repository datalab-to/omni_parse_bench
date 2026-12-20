"""End-to-end `order` scorer runner tests (`[order]`/`[copy]` failure messages, per-anchor budgets)."""

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def order_verdict(before: str, after: str, html: str, k: int = 0):
    t = {
        "id": "o",
        "derivation": "authored",
        "tags": [],
        "output_type": "html",
        "test_type": "order",
        "args": {"before": {"text": before, "max_diffs": k}, "after": {"text": after, "max_diffs": k}},
        "settings": {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0]


def test_order_on_the_chain_reads_each_claim_at_words_and_any_copy():
    assert order_verdict("Total", "Due", "<p>Total</p><p>Due</p>").result == "pass"
    v = order_verdict("Total", "Due", "<p>Due</p><p>Total</p>")
    assert v.result == "fail" and v.why.startswith("[order]"), v
    v = order_verdict("Total", "Due", "<p>Due x</p><p>Total x</p><p>Due</p>")
    assert v.result == "pass" and v.why.startswith("[copy]"), v


def test_order_swaps_cost_one_and_a_missing_claim_is_named():
    assert order_verdict("Totla", "Due", "<p>Total</p><p>Due</p>", 1).result == "pass"
    v = order_verdict("Totla", "Due", "<p>Total</p><p>Due</p>")
    assert v.result == "fail" and "'before'" in v.why, v


def test_order_keeps_a_quantity_atomic_and_a_split_word_fails():
    assert order_verdict("10kg", "xyz", "<p>10mg xyz</p>", 1).result == "fail"
    assert order_verdict("therapist", "x", "<p>the rapist x</p>").result == "fail"


def test_order_claims_keep_their_own_budgets():
    def load(b: int, a: int):
        t = {
            "id": "o",
            "derivation": "authored",
            "tags": [],
            "output_type": "html",
            "test_type": "order",
            "args": {"before": {"text": "Totla", "max_diffs": b}, "after": {"text": "Duee", "max_diffs": a}},
            "settings": {},
        }
        return gold_tests.parse("p", {"tests": [t]})[0].params

    p = load(1, 0)
    assert p.budgets == (1, 0) and load(1, 1).budgets == (1, 1)
    page = {"html": "<p>Total</p><p>Duee</p>", "blocks": []}
    assert runners.run("order", p, views.html(page["html"]))[0]
    q = load(0, 1)
    assert not runners.run("order", q, views.html(page["html"]))[0]
    assert runners.run("order", load(1, 0), views.html("<p>Total</p><p>Duxe</p>"))[0] is False
