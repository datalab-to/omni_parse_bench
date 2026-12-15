"""Gate 1, row B3: the space a footnote mark leaves behind is free. `Smith [12] and Jones` is `Smith and
Jones` at Cased and Words (a bracket mark is deleted, and the space it leaves must not count as an inserted
output space), in present, order and repeat. Text keeps marks, so no Text claim is made here.
Guards: the digits of the text around a mark stay exact at every budget; a gold that itself holds a mark
compares it (F2); a mark is not a number."""

import pytest

from metamorphic.gate1 import at, order, para, present, repeat

pytestmark = pytest.mark.row("B3")

MARKED = [
    ("Smith and Jones", "Smith [12] and Jones"),
    ("Smith and Jones", "Smith [1] and Jones"),
    ("Smith and Jones", "Smith and [12] Jones"),
    ("Smith and Jones", "Smith [12][13] and Jones"),
    ("Smith and Jones", "Smith [12, 13] and Jones"),
    ("Smith and Jones", "Smith [12] and Jones [3]"),
    ("the Mann-Whitney test", "the Mann-Whitney [4] test"),
    ("n = 40 and 41", "n = 40 [1] and 41"),
    ("Total due 1,240 units", "Total due [2] 1,240 units"),
    ("Smith Smith", "Smith [1] Smith"),
]


@pytest.mark.parametrize("gold, out", MARKED)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B3_a_bracket_mark_with_its_spaces_is_free(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B3_B19_a_mark_in_the_gold_is_compared_not_free(point):
    # B19 supersedes the old pair: gold 'Smith [1] Smith' is not found on 'Smith Smith'
    assert not at("Smith [1] Smith", para("Smith Smith"), point)


@pytest.mark.parametrize("gold, out", MARKED)
def test_gate1_B3_present_order_and_repeat_ignore_the_mark(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")
    assert order(gold, "omega", f"{para(out)}<p>omega</p>")
    assert repeat(gold, 1, para(out))


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Smith and Jones", "Smith <sup>12</sup> and Jones"),
        ("Smith and Jones", "Smith<sup>12</sup> and Jones"),
    ],
)
def test_gate1_B3_a_superscript_mark_is_free_too(gold, out):
    assert present(gold, out and f"<p>{out}</p>")


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B3_one_changed_digit_fails_at_every_budget(k):
    gold = "n = 40 and 41 here"
    assert present(gold, para("n = 40 [1] and 41 here"), k)
    for wrong in (
        "n = 40 [1] and 42 here",
        "n = 41 [1] and 41 here",
        "n = 40 [1] and 4 here",
        "n = 40 [1] and -41 here",
    ):
        assert not present(gold, para(wrong), k), wrong


@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("Smith [12] and Jones", "Smith [13] and Jones"),  # the gold's own mark is compared (F2)
        ("Smith and Jones 41", "Smith [1] and Jones 4[1]"),  # nor stands for a digit
    ],
)
def test_gate1_B3_guard_what_a_mark_must_not_pay_for(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize("gold, out", [("12 4", "12[3]4"), ("Smith 12 4", "Smith 12[3]4")])
def test_gate1_B3_guard_a_mark_between_digits_never_joins_them(gold, out):
    # C14: `12[3]4` is the digits 12 and 4 next to a mark, never one number 124 and never `12 4`'s
    # two numbers read as joined
    assert not present(gold, para(out))


# ---- spec v1 §9: numeric citation marks (`[1,2,5]`, `[1-3]`, `[17, 18]`): gold digits protected,
# output-only apparatus free
CITES = ["[1,2,5]", "[1-3]", "[17, 18]"]


@pytest.mark.parametrize("cite", CITES)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B3_spec9_an_output_only_citation_mark_is_free(cite, point):
    assert at("Smith and Jones", para(f"Smith {cite} and Jones"), point)
    assert present("Smith and Jones", para(f"Smith {cite} and Jones"))


@pytest.mark.parametrize("cite", CITES)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B3_spec9_a_gold_citation_mark_is_protected(cite, point, k):
    gold = f"Smith {cite} and Jones"
    assert at(gold, para(gold), point, k)
    assert not at(gold, para("Smith and Jones"), point, k)
    assert not at(gold, para(gold.replace("1", "9", 1)), point, k)


# ---- spaces inside a numeric citation mark are free at Cased/Words both ways (digits protected);
# Text costs 1 per space
CITE_SPACING = [
    ("Smith [17, 18] and", "Smith [17,18] and"),
    ("Smith [1, 2] and", "Smith [1,2] and"),
    ("Smith [1, 2, 5] and", "Smith [1,2,5] and"),
]


@pytest.mark.parametrize("gold, out", CITE_SPACING + [(o, g) for g, o in CITE_SPACING])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B3_v15f_a_space_inside_a_citation_mark_is_free_both_ways(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", CITE_SPACING + [(o, g) for g, o in CITE_SPACING])
def test_gate1_B3_v15f_at_text_each_space_costs_one(gold, out):
    spaces = abs(gold.count(" ") - out.count(" "))
    assert not at(gold, para(out), "text", spaces - 1) and at(gold, para(out), "text", spaces)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Smith [17, 18] and", "Smith [17,19] and"),
        ("Smith [1, 2] and", "Smith [12] and"),
        ("Smith [1, 2] and", "Smith [2,1] and"),
    ],
)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B3_v15f_the_digits_of_a_citation_mark_stay_protected(gold, out, point, k):
    assert not at(gold, para(out), point, k)


# ---- Mark row: a gold mark must sit between the same aligned neighbors; a moved mark fails at k0
MOVED = [
    ("x[2] and y", "x and y[2]"),
    ("a[1] b", "a b[1]"),
    ("a[1] b", "[1]a b"),
    ("a b[1]", "a[1] b"),
    ("a b c[7] d", "a[7] b c d"),
    ("str[3][10]", "str[10][3]"),
]


@pytest.mark.parametrize("gold, out", MOVED)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B3_W7_a_gold_mark_moved_to_other_neighbours_fails_at_k0(gold, out, point):
    assert not at(gold, para(out), point, 0)


@pytest.mark.parametrize("gold, out", MOVED[:2])
def test_gate1_B3_W7_the_first_two_also_fail_at_text(gold, out):
    assert not at(gold, para(out), "text", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("x[2] and y", "x[2] and y"),
        ("a[1] b", "a [1] b"),
        ("a[1] b", "a[1] b."),
        ("a b[1] c", "a b [1] c"),
        ("str[3][10]", "str [3][10]"),
    ],
)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B3_W7_a_mark_between_its_own_neighbours_passes_with_free_spacing(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("x[2] and y", "x[2] and y"),
        ("a[1] b", "a [1] b"),
        ("a[1] b", "a[1] b."),
        ("a b[1] c", "a b [1] c"),
        ("str[3][10]", "str [3][10]"),
    ],
)
def test_gate1_B3_W7_the_same_pass_cases_hold_at_words_with_a_budget(gold, out):
    assert at(gold, para(out), "words", 1)


# W7 correction: k never pays for moving a protected mark; a spelling edit beside a mark is still an
# ordinary edit
@pytest.mark.parametrize("gold, out", MOVED)
@pytest.mark.parametrize("point", ["cased", "words"])
@pytest.mark.parametrize("k", [1, 2, 3])
def test_gate1_B3_W7_a_moved_mark_fails_at_every_budget(gold, out, point, k):
    assert not at(gold, para(out), point, k)


@pytest.mark.parametrize("k", [1, 2, 3])
def test_gate1_B3_W7_a_spelling_edit_beside_a_mark_is_paid_by_the_budget(k):
    assert at("a[1] bc", para("a[1] bd"), "words", k)
    assert not at("a[1] bc", para("a[1] bd"), "words", 0)
