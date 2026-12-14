"""A stray Latin letter inside a Greek word is one edit (no cross-script look-alike fold)."""

import pytest

from omni_parse_bench import chain


def at(gold, out, k):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k)


@pytest.mark.parametrize("gold, out", [("Διοικητικού", "Qιοικητικού"), ("ηρώων", "ηρώqν")])
def test_a_latin_letter_inserted_in_a_greek_word_is_one_edit(gold, out):
    assert not at(gold, out, 0)
    assert at(gold, out, 1)
