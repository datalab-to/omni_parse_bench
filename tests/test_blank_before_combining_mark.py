"""1117 12:10 B/K, 11:58 (EGC edit unit): a blank before ANY combining mark (Mn/Mc) is an artefact: free from
Cased on, one edit at Text (gold blank, page glued: Kayah Li `ꤢꤨ ꤭` ~ `ꤢꤨ꤭`; Latin `cafe ́` ~ `café`).
space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("gold, out", [("ꤢꤨ ꤭", "ꤢꤨ꤭"), ("cafe ́", "café"), ("ꤢꤨ ꤭ x", "ꤢꤨ꤭ x")])
def test_a_gold_blank_before_a_combining_mark(gold, out):
    assert at(gold, out, "Cased") and at(gold, out, "Words")
    assert not at(gold, out, "Text", 0)


def test_the_page_may_write_the_blank():
    assert at("ꤢꤨ꤭ x", "ꤢꤨ ꤭ x", "Words") and at("ꤢꤨ꤭ x", "ꤢꤨ ꤭ x", "Cased")


def test_a_blank_before_a_letter_still_costs():
    assert not at("ab c", "abc", "Words")
