"""A line-end hyphen followed by whitespace always allows the reading that keeps the hyphen and drops the
space: `Anglo- Saxon` is `Anglo-Saxon`, `Self- Aware` is `Self-Aware`. The same-case guard (a hyphen between
words of one case may be a wrap, so the joined reading `distance` is allowed; between mixed cases it is a
compound hyphen) decides only the JOINED reading: `Self- Aware` still is not `selfaware`."""

from __future__ import annotations

import pytest

from omni_parse_bench import chain

# Cased and Words. At Text the blank before a kept hyphen still costs one edit (the rule of nsw-hyphen frees
# it from Cased on only): the cases at Text are not asserted here.
POINTS = ["Cased", "Words"]


def found(gold: str, out: str, point: str, k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


PAIRS = [("Anglo- Saxon", "Anglo-Saxon"), ("Self- Aware", "Self-Aware"), ("ANGLO- SAXON", "ANGLO-SAXON"),
         ("Anglo- saxon", "Anglo-saxon"), ("anglo- Saxon", "anglo-Saxon"), ("well- known", "well-known")]


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold, out", PAIRS)
def test_the_hyphen_kept_reading_is_allowed_at_k0_in_both_directions(gold, out, point):
    assert found(gold, out, point) and found(out, gold, point), (gold, out, point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold, out", PAIRS)
def test_the_hyphen_kept_reading_holds_inside_a_sentence(gold, out, point):
    a, b = f"the {gold} law", f"the {out} law"
    assert found(a, b, point) and found(b, a, point)


@pytest.mark.parametrize("point", POINTS)
def test_a_wrap_across_a_break_keeps_the_hyphen_too(point):
    assert found("Self-Aware", "Self-<br>Aware", point) and found("Anglo-Saxon", "Anglo-<br>Saxon", point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("Self- Aware", "selfaware"), ("Anglo- Saxon", "angloSaxon")])
def test_the_case_guard_still_blocks_the_joined_reading_of_mixed_case(gold, out, point):
    assert not found(gold, out, point) and not found(out, gold, point), (gold, out, point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_the_joined_reading_of_one_case_stays_allowed(point):
    assert found("dis- tance", "distance", point) and found("distance", "dis- tance", point)
