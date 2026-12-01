"""A line-end hyphen followed by white space always allows the hyphen-kept reading (`Anglo- Saxon` is
`Anglo-Saxon`, `Self- Aware` is `Self-Aware`); the same-case and script condition (v1.5j/l) applies only to
the joined reading (`dis- tance` is `distance`, `Self- Aware` is not `SelfAware`)."""

import pytest

from omni_parse_bench.scorers.unit_tests import score
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def run(gold: str, html: str, exact_case: bool = False) -> bool:
    content = {"text": gold, "max_diffs": 0, **({"exact_case": True} if exact_case else {})}
    t = {
        "id": "a", "derivation": "authored", "tags": [], "output_type": "html", "test_type": "present",
        "args": {"content": content}, "settings": {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0].result == "pass"


PAIRS = [("Anglo-Saxon", "Anglo- Saxon"), ("Self-Aware", "Self- Aware")]


@pytest.mark.parametrize("exact_case", [False, True])
@pytest.mark.parametrize("hyphenated, wrapped", PAIRS)
def test_a_mixed_case_line_end_hyphen_keeps_the_hyphen_reading(hyphenated, wrapped, exact_case):
    assert run(hyphenated, f"<p>{wrapped}</p>", exact_case)
    assert run(wrapped, f"<p>{hyphenated}</p>", exact_case)


@pytest.mark.parametrize("hyphenated, wrapped", PAIRS)
def test_a_mixed_case_line_end_hyphen_is_not_the_joined_word(hyphenated, wrapped):
    joined = hyphenated.replace("-", "")
    assert not run(joined, f"<p>{wrapped}</p>")
    assert not run(wrapped, f"<p>{joined}</p>")


def test_the_kept_reading_keeps_case_under_exact_case():
    assert not run("Anglo-Saxon", "<p>Anglo- saxon</p>", exact_case=True)
    assert not run("Anglo-Saxon", "<p>anglo- Saxon</p>", exact_case=True)


def test_the_joined_reading_still_needs_the_same_case():
    assert run("distance", "<p>dis- tance</p>") and run("DISTANCE", "<p>DIS- TANCE</p>")
    assert not run("Anglo-Saxon", "<p>Anglo- β</p>")
