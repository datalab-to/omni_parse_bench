"""Ruling SP-W addendum: reading a line-end wrap (a hyphen, a blank, a letter) happens before the space charge
and is not changed by it. `space_charged_words` frees only a blank left over after the wrap reading: the blank
after a compound hyphen of mixed case (`Anglo- Saxon`, `Self- Aware`) keeps the verdict it has without the
switch (the compound, not the joined word), a same-case wrap (`dis- tance`) is still a wrap, and a blank
beside other punctuation is still free."""

import pytest

from omni_parse_bench import switches
from omni_parse_bench.scorers.unit_tests import tests as gold_tests
from omni_parse_bench.scorers.unit_tests import score

CONFIGS = ["all", "words_only", "both"]


@pytest.fixture(params=CONFIGS)
def config(request):
    with switches.set_all(True):
        if request.param == "all":
            yield request.param
        else:
            with switches.using(space_charged=request.param == "both"):
                yield request.param


def run(gold: str, html: str, k: int = 0, exact_case: bool = False) -> bool:
    content = {"text": gold, "max_diffs": k, **({"exact_case": True} if exact_case else {})}
    t = {
        "id": "a", "derivation": "authored", "tags": [], "output_type": "html", "test_type": "present",
        "args": {"content": content}, "settings": {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0].result == "pass"


def test_a_mixed_case_compound_hyphen_stays_a_compound(config):
    assert not run("selfaware", "<p>Self- Aware</p>")
    assert not run("Self- Aware", "<p>selfaware</p>")


def test_the_switch_does_not_change_the_verdict_of_a_wrap_candidate():
    rows = [
        ("Anglo-Saxon law", "<p>Anglo- Saxon law</p>", True),
        ("Anglo-Saxon law", "<p>Anglo- Saxon law</p>", False),
        ("Anglo-Saxon", "<p>Anglo- Saxon</p>", False), ("Anglo- Saxon", "<p>Anglo-Saxon</p>", False),
        ("selfaware", "<p>Self- Aware</p>", False), ("Xylophonic", "<p>Xylo- phonic</p>", True),
    ]
    for gold, page, exact in rows:
        with switches.set_all(True):
            with switches.using(space_charged_words=False):
                want = run(gold, page, 0, exact)
            assert run(gold, page, 0, exact) is want, (gold, page, exact)


def test_a_same_case_wrap_is_still_a_wrap(config):
    assert run("distance", "<p>dis- tance</p>") and run("dis- tance", "<p>distance</p>")


@pytest.mark.parametrize("gold, page", [("M (SD)", "M(SD)"), ("8.8 ± 9.7", "8.8±9.7"), ("x = 5", "x=5")])
def test_a_blank_left_over_beside_punctuation_is_still_free(gold, page):
    with switches.set_all(True):
        assert run(gold, f"<p>{page}</p>") and run(page, f"<p>{gold}</p>")
