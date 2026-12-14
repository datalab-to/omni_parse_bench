"""Gate 1, row B1: a word broken by a hyphen and a space on one line is the word (`develop- ers` =
`developers`;
`self- aware` = `self-aware` or `selfaware`, either reading), in present, order, exact_case and repeat, in
Latin, Indic, Bengali and Korean text. The fix must keep a wrapped digit edge, never join two numbers across
the break, and never let a hyphen-and-space hide a wrong word.

Expected verdicts come from the old scorer's guarantees (probes `text-line-hyphen`, `text-compound`,
`text-exact-case-line-hyphen`, `hyph-present`, `hyph-order`, `ord-line-hyphen`, `ord-compound`;
tests/chain/test_hyphenation.py)."""

import pytest

from metamorphic.gate1 import at, order, para, present, repeat

pytestmark = pytest.mark.row("B1")

# (gold, output): the gold is the word, the output wraps it at a hyphen on one line
WRAPPED = [
    ("developers", "develop- ers"),
    ("Developers", "Develop- ers"),
    ("DEVELOPERS", "develop- ers"),
    ("self-aware", "self- aware"),
    ("selfaware", "self- aware"),
    ("well-known method", "well- known method"),
    ("wellknown method", "well- known method"),
    ("state-of-the-art", "state- of-the- art"),
    ("মানুহৰ", "মানু- হৰ"),
    ("नमस्कार", "नम- स्कार"),
    ("정보처리", "정보- 처리"),
    ("develop- ers", "developers"),
    ("self- aware", "self-aware"),
    ("self- aware", "selfaware"),
    ("মানু- হৰ", "মানুহৰ"),
    ("well- known method", "well known method"),
]
HYPHENS = ["-", "‐", "‑"]


@pytest.mark.parametrize("gold, out", WRAPPED)
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_B1_present_reads_a_wrapped_word_either_way(gold, out, k):
    assert present(gold, para(out), k)
    assert at(gold, para(out), "words", k)


@pytest.mark.parametrize("gold, out", WRAPPED)
def test_gate1_B1_order_and_repeat_read_a_wrapped_word_either_way(gold, out):
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", 0)
    assert order(gold, "omega", f"{para(out)}<p>omega</p>", 0)
    assert repeat(gold, 1, para(out))


@pytest.mark.parametrize("hyphen", HYPHENS)
def test_gate1_B1_every_hyphen_form_wraps(hyphen):
    assert present("developers", para(f"develop{hyphen} ers"))
    assert present("self-aware", para(f"self{hyphen} aware"))


@pytest.mark.parametrize(
    "gold, out",
    [("Developers", "Develop- ers"), ("self-aware", "self- aware"), ("Self-aware", "Self- aware")],
)
def test_gate1_B1_exact_case_keeps_the_wrapped_word(gold, out):
    # at Cased (exact_case, budget 0) the break is free, the case is not
    assert present(gold, para(out), exact=True)
    assert at(gold, para(out), "cased")


@pytest.mark.parametrize("gold, out", [("developers", "Develop- ers"), ("Self-aware", "self- aware")])
def test_gate1_B1_exact_case_still_fails_a_changed_case(gold, out):
    assert not present(gold, para(out), exact=True)
    assert not at(gold, para(out), "cased")


# --- guards: what the old scorer already failed must stay failing (counterexamples) ---------------------
@pytest.mark.parametrize(
    "gold, out",
    [
        ("developers", "develop- erz"),
        ("developers", "develop- er"),
        ("developers", "devel- ers"),
        ("self-aware", "self- awake"),
        ("therapist", "the rapist"),
        ("well-known", "wellknown x"),
        ("selfaware", "self-aware"),
        ("self-aware", "selfaware"),  # unwrapped: the hyphen is required / forbidden
    ],
)
@pytest.mark.parametrize("k", [0])
def test_gate1_B1_guard_a_wrong_word_or_an_unwrapped_hyphen_still_fails(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


def test_gate1_B1_guard_the_two_readings_are_not_mixed_unwrapped():
    assert not present("well-known method", para("wellknown method"))
    assert not present("wellknown method", para("well-known method"))


@pytest.mark.parametrize(
    "gold, out",
    [
        ("42 apples", "4- 2 apples"),
        ("Total: 41", "Total: 4- 1"),
        ("Developers have 41", "Develop- ers have 4- 1"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 3])
def test_gate1_B1_guard_a_break_never_joins_or_splits_a_number(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize(
    "gold, out, ok",
    [
        ("self-aware 40", "self- aware 40", True),
        ("self-aware 40", "self- aware 400", False),
        ("12 self-aware", "1 12 self- aware", True),
        ("12 self-aware", "112 self- aware", False),
        ("Developers have 41", "Develop- ers have 41", True),
    ],
)
def test_gate1_B1_a_wrapped_word_keeps_the_digit_edge(gold, out, ok):
    assert present(gold, para(out)) is ok


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B1_one_changed_digit_fails_at_every_budget(k):
    assert present("Developers 41 here", para("Develop- ers 41 here"), k)
    for wrong in (
        "Develop- ers 42 here",
        "Develop- ers 14 here",
        "Develop- ers -41 here",
        "Develop- ers 4 here",
    ):
        assert not present("Developers 41 here", para(wrong), k), wrong


def test_gate1_B1_a_break_in_one_cell_never_joins_the_next_cell():
    # two adjacent table cells never form one window, so a hyphen at the end of a cell wraps nothing
    page = "<table><tr><td>develop-</td><td>ers</td></tr></table>"
    assert not at("developers", page, "words")
    assert not present("developers", page)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("developers", "develop- ers"),
        ("self-aware", "self- aware"),
        ("self- aware", "self-aware"),
        ("well- known method", "well known method"),
    ],
)
def test_gate1_B1_R1_at_text_a_flat_wrap_is_an_ordinary_edit(gold, out):
    # free only at Cased/Words; at Text it costs edits, so it fails at k=0
    assert not at(gold, para(out), "text", 0)
    assert at(gold, para(out), "text", 3)
