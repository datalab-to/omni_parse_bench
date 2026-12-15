"""A unit outside P after a number and one plain space binds the number (a unit rule of its own), whatever
the next word is; the identifier guard rejects the RUN it spoils (a unit chain glued to more letters
or digits, `ml
min1`), not the first unit, which a longest-valid-match scan keeps ("within a class use longest match")."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R


from omni_parse_bench.scorers.unit_tests import text_claims


def tokens(s: str) -> list[tuple[str, str]]:
    return [(t.text, t.cls) for t in chain.tokens_of_output(f"<p>{s}</p>")]


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(text_claims.Present(text_claims.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize(
    "page, unit",
    [("428 ml min1", "428 ml"), ("428 kg min1", "428 kg"), ("5 ml kg1", "5 ml"), ("428 mg kg1", "428 mg")],
)
def test_a_unit_before_a_word_that_is_not_a_unit_chain_still_binds(page, unit):
    # Option A2 (no unit dictionary): `428 ml min1` tokenizes as Qty + Space + Word, and joins via Join 3
    num, suffix = unit.split()
    assert tokens(page)[:3] == [(num, "Qty"), (" ", "Space"), (suffix, "Word")]
    assert present(unit.replace(" ", ""), page)
    assert present(unit, page.replace(unit, unit.replace(" ", "")))


@pytest.mark.parametrize(
    "page, bare", [("428 ml min1", "428"), ("0.05 ml min1", "0.05"), ("428 kg min1", "428")]
)
@pytest.mark.parametrize("k", [0, 1])
def test_the_number_is_a_witness_in_the_number_part_of_a_bound_quantity(page, bare, k):
    # (was: no witness) a bare number is found in the number part of a quantity with a unit
    # (number_in_qty), never inside a longer number
    assert present(bare, page, k)
    assert not present(bare + "0", page, k)


@pytest.mark.parametrize("page", ["5 m away", "5 s later", "4.8 at home"])
def test_a_reserved_word_after_a_number_stays_a_word(page):
    assert tokens(page)[0][1] == "Qty" and " " not in tokens(page)[0][0]
