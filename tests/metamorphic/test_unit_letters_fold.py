"""Relations of a short letter run beside a number (M963, M964): chain.md,
"Units are exact, letter by letter":
a unit binding decides only the number, so a gold claim that does not hold the number meets the page's
number-bound letters as ordinary words, and a claim that holds the number keeps them exact."""

import pytest

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench import chain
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


QUANTITIES = [
    "3250m\u00b2",
    "12km\u00b2",
    "5cm\u00b3",
    "10m\u00b2/s",
    "3250mm\u00b2",
    "9m\u00b9",
    "3250 m\u00b2",
    "7 ha",
]
POINTS = [chain.TEXT, chain.CASED, chain.WORDS]


def at(gold: str, html: str, point: str) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)


@relation(
    HOLDS,
    domain="8 quantities (a number, a unit and a superscript glyph, glued or spaced, with a slash) "
    "x 3 points (Text, Cased, Words) x the quantity written as the page's paragraph, and with its "
    "exponent changed",
    pool=None,
)
@pytest.mark.parametrize("gold", QUANTITIES)
def test_a_quantity_with_a_superscript_glyph_is_found_as_written_and_not_as_changed(gold):
    """A claim that is a number, its unit letters and a superscript glyph (`3250m\u00b2`) is found in a page
    that writes exactly that text, at Text, Cased and Words, and not in a page whose glyph is another power
    or is missing. [M965]
    Why it matters for a score: the glyph was the printed form on the claim and a plain digit cell on the
    page, so a page that wrote the claim's own text lost the match at Text."""
    glyph = next((ch for ch in gold if ch in "\u00b9\u00b2\u00b3"), None)
    if glyph is None:
        assert all(at(gold, f"<p>{gold}</p>", p) for p in POINTS)
        return
    other = "\u00b3" if glyph != "\u00b3" else "\u00b2"
    missed = [p for p in POINTS if not at(gold, f"<p>{gold}</p>", p)]
    hit = [
        (p, w)
        for p in POINTS
        for w in (gold.replace(glyph, other), gold.replace(glyph, ""))
        if at(gold, f"<p>{w}</p>", p)
    ]
    assert not missed and not hit, (gold, missed, hit)
