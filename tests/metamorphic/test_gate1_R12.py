"""Gate 1, row R12: a recognized unit or % right after a number, glued or one space/NBSP, is part of the
quantity: a bare gold `4.8` is the number part of `4.8%`, `4.8 %`, `4.8kg`, `4.8 kg` for `present`
and `order` (number_in_qty, M302), and passes before prose or punctuation (`4.8 in stock`).
Ambiguous unit words (in, s, m) bind only in approved context: not asserted here. The
cases are built from the rule (both directions, k0/k1, Text/Cased/Words, present/absent/order,
the number arg, mixed scripts)."""

import pytest

from metamorphic.gate1 import absent, at, number, order, para, present

pytestmark = pytest.mark.row("R12")
NB = " "

UNITED = [
    "4.8%",
    "4.8 %",
    f"4.8{NB}%",
    "(4.8%)",
    "4.8‰",
    "4.8kg",
    "4.8 kg",
    f"4.8{NB}kg",
    "4.8 mg",
    "4.8 mm",
    "4.8 GB",
    "4.8°C",
    "4.8 °C",
    "4.8 km",
    "Δ 4.8 kg",
    "4.8 kg/m",
    "x 4.8% y",
]
PROSE = [
    "4.8 in stock",
    "4.8, then",
    "4.8.",
    "4.8 and 5",
    "4.8 пользователей",
    "4.8 units were sold",
    "(4.8) was said",
    "4.8; then",
    "4.8 of them",
]


@pytest.mark.parametrize("out", UNITED)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R12_a_bare_gold_number_is_found_in_the_number_part_of_a_quantity_with_a_unit(out, point):
    # Expected-flip: A2, reader.md:166
    want = out != "4.8kg"
    assert at("4.8", para(out), point) is want


@pytest.mark.parametrize("out", UNITED)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_R12_present_and_order_find_it_too(out, k):
    # Expected-flip: A2, reader.md:166
    want = out != "4.8kg"
    assert present("4.8", para(out), k) is want
    assert order("4.8", "zzzz", f"{para(out)}<p>zzzz</p>", k) is want
    assert order("zzzz", "4.8", f"<p>zzzz</p>{para(out)}", k) is want


@pytest.mark.parametrize("out", UNITED)
def test_gate1_R12_the_number_arg_finds_it_too(out):
    # Expected-flip: A2, reader.md:166
    want = out != "4.8kg"
    assert number("4.8", para(out)) is want


@pytest.mark.parametrize("out", PROSE)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R12_guard_a_bare_gold_number_passes_before_prose_or_punctuation(out, point):
    assert at("4.8", para(out), point)


@pytest.mark.parametrize("out", PROSE)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_R12_guard_present_order_and_number_pass_before_prose(out, k):
    assert present("4.8", para(out), k)
    assert order("4.8", "zzzz", f"{para(out)}<p>zzzz</p>", k)
    assert number("4.8", para(out))


@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8%", "4.8"),
        ("4.8 kg", "4.8"),
        ("4.8kg", "4.8 in stock"),
        ("4.8%", "4.8 in stock"),
        ("4.8 kg", "4.8 mg"),
        ("4.8 kg", "4.9 kg"),
        ("4.8%", "4.8‰"),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_R12_guard_a_gold_with_a_unit_never_loses_or_changes_it(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order(gold, "zzzz", f"{para(out)}<p>zzzz</p>", k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8%", "4.8%"),
        ("4.8 kg", "4.8 kg"),
        ("4.8 kg", f"4.8{NB}kg"),
        ("4.8 kg", "4.8kg"),
        ("4.8 %", "4.8%"),
        ("(4.8%)", "(4.8%)"),
        ("4.8%", "(4.8%)"),
    ],
)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_R12_the_same_quantity_passes_a_gold_space_may_be_deleted(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize(
    "reading, page, passes",
    [
        (
            "Total revenue grew by 4.8",
            "Total revenue grew by 4.8%",
            True,
        ),  # the reading is not printed: absent passes
        # Expected-flip: A2, reader.md:166
        ("Total revenue grew by 4.8", "Total revenue grew by 4.8 kg", False),
        ("Total revenue grew by 4.8", f"Total revenue grew by 4.8{NB}%", True),
        (
            "Total revenue grew by 4.8",
            "Total revenue grew by 4.8 in stock",
            False,
        ),  # printed before prose: absent fails
        ("Total revenue grew by 4.8", "Total revenue grew by 4.8, then", False),
        ("Total revenue grew by 4.8", "Total revenue grew by 4.8", False),
    ],
)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_R12_absent_follows_the_same_boundary(reading, page, passes, k):
    assert absent(reading, para(page), k) is passes
