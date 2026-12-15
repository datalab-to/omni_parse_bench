"""Relations of a short letter run beside a number (M963, M964): chain.md,
"Units are exact, letter by letter":
a unit binding decides only the number, so a gold claim that does not hold the number meets the page's
number-bound letters as ordinary words, and a claim that holds the number keeps them exact."""

import pytest

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

RUNS = [
    "pcr and culture results",
    "pcr",
    "uk bank levy",
    "the cat sat",
    "nm and more",
    "kg of rice",
    "ml sample",
    "ph value",
]
NUMBERS = ["2", "12", "2020", "3.5", "-4"]
FORMS = ["<p>{}</p>", "<p>Table {}</p>", "<table><tr><td>Row {}</td></tr></table>"]


def found(gold: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), page)


@relation(
    HOLDS,
    domain="8 lower-case word runs (3 of them a 1 to 3 letter word, `pcr`, `nm`, `kg`) "
    "x 5 numbers x 3 places "
    "(a paragraph, after a word, a table cell), the number set before the run, in the page's case and in "
    "capitals",
    pool=None,
)
@pytest.mark.parametrize("run", RUNS)
def test_a_number_before_the_words_never_hides_a_claim_without_the_number(run):
    """A number written before a matched run of words never makes a claim that lacks the number fail, in the
    run's case or in capitals (a lower-case gold meets `PCR` as it meets `The PCR`). [M963]
    Why it matters for a score: the exact unit rule bound the short word to the number the claim does not
    hold, so a page that printed a number before the words lost a match the number-free page had."""
    missed = []
    for n in NUMBERS:
        for form in FORMS:
            for page_run in (run, run.upper(), run.capitalize()):
                if found(run, form.format(page_run)) and not found(run, form.format(f"{n} {page_run}")):
                    missed.append((run, n, form, page_run))
    assert not missed, missed


UNITS = ["pcr", "nm", "kg", "uk", "ml"]


@relation(
    HOLDS,
    domain="5 units x 5 numbers x 3 places: the claim holds the number and the unit, "
    "the page spells the unit "
    "in its case, in another case, or with another unit's letters",
    pool=None,
)
@pytest.mark.parametrize("unit", UNITS)
def test_a_claim_holding_the_number_keeps_its_unit_exact(unit):
    """A claim that holds a number and its unit letters is found with the unit in its own case only:
    the unit's
    capitals, or another unit, fail, whichever words come after. [M964]
    Why it matters for a score: the fold for a claim without the number must not reach a claim with it
    (`775 nm` is not `775 NM`, `12 V` is not `12 W`)."""
    other = "w" if unit != "w" else "v"
    hits = []
    for n in NUMBERS:
        for form in FORMS:
            gold = f"{n} {unit}"
            if not found(gold, form.format(f"{n} {unit}")):
                hits.append(("own", gold, form))
            if found(gold, form.format(f"{n} {unit.upper()}")) or found(gold, form.format(f"{n} {other}")):
                hits.append(("changed", gold, form))
            if found(f"{gold} more", form.format(f"{n} {unit.upper()} more")):
                hits.append(("changed with words", gold, form))
    assert not hits, hits
