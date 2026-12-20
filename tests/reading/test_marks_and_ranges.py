"""Mark pairing, gap alignment, mark spacing, and range-dash spacing (chain laws)."""

import pytest
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import compare, repeat, schema
from omni_parse_bench.scorers.unit_tests import tests as T


def _present(gold: str, html: str, k: int = 0) -> bool:
    t = T.test(
        "p",
        {
            "id": "x",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": gold, "max_diffs": k}},
            "settings": {},
        },
    )
    return compare.score({"html": html}, [t])[0].result == "pass"


@pytest.mark.parametrize(
    "g, o",
    [
        ("10 - 20", "10-20"),
        ("10-20", "10 - 20"),
        ("12.20 - 13.20", "12.20-13.20"),
        ("12.20-13.20", "12.20 - 13.20"),
    ],
)
def test_a_range_spaced_on_both_sides_is_the_tight_range(g, o):
    """The blanks of a range dash between numbers are free; a one-sided blank is not."""
    assert _present(g, f"<p>{o}</p>"), (g, o)


def test_repeat_ignores_a_citation_mark_that_lists_numbers():
    for out in ("Smith [12, 13] and Jones", "Smith [3-5] and Jones", "Smith [12] and Jones"):
        claim = repeat.Repeat(schema.Text("Smith and Jones", 0), 1)
        with witness_check(locals()):
            assert repeat.repeat(claim, views.html(f"<p>{out}</p>"))[0]


@pytest.mark.parametrize(
    "gold, out, ok",
    [
        ("str[3][10]", "str[3][10]", True),
        ("str[3][10]", "str[10][3]", False),
        ("a [1] b [2]", "a [2] b [1]", False),
    ],
)
@pytest.mark.parametrize("point, k", [("Words", 0), ("Words", 1), ("Cased", 0)])
def test_the_marks_of_a_gold_keep_their_order(gold, out, ok, point, k):
    assert found(gold, out, point, k) is ok


@pytest.mark.parametrize("gold, out", [("a[1] b", "[1]a b")])
@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
def test_a_moved_gold_mark_fails_at_every_budget(gold, out, k):
    assert not found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out",
    [("a[1] bc", "a[1] bd"), ("a[1] bc", "a [1] bd"), ("ab[1] c", "ax[1] c"), ("x[2] and y", "x[2] ant y")],
)
@pytest.mark.parametrize("k", [1, 2, 3])
def test_a_spelling_edit_beside_a_gold_mark_is_paid_by_the_budget(gold, out, k):
    assert found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out, point",
    [
        ("a b [1]", "ab [1]", "Cased"),
        ("A-12b [17, 18]", "A−12b [17, 18]", "Cased"),
        ("[1] post-test", "[1]post−test", "Words"),
        ("a [1] b", "a[1] b", "Cased"),
        ("a [1] b", "a[1]b", "Words"),
    ],
)
def test_a_free_edit_beside_a_gold_mark_does_not_move_it(gold, out, point):
    if (gold, out, point) == ("a b [1]", "ab [1]", "Cased"):
        assert (
            not found(gold, out, point, 0)
            and found(gold, out, "Words", 1)
            and not found(gold, out, "Words", 0)
        )
    else:
        assert found(gold, out, point, 0)


@pytest.mark.parametrize("gold, out", [("see [1] here", "see here [1]"), ("see [1] here", "[1] see here")])
@pytest.mark.parametrize("k", [1, 3])
def test_a_genuinely_moved_gold_mark_still_fails(gold, out, k):
    assert not found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out, point, k",
    [
        ("[12] Q3 Q3 [12] the", "[12] Q-3 Q3 [12] the", "Words", 1),
        ("[12] Q3 Q3 [12] the", "[12] Q3 Q-3 [12] the", "Words", 1),
        ("x[1] Leng¹ [7]", "x[1] Leng<sup>1</sup> [7]", "Words", 0),
        ("Leng¹ [7]", "Leng<sup>1</sup> [7]", "Words", 0),
    ],
)
def test_a_gold_with_marks_still_passes_a_free_or_budgeted_edit_elsewhere(gold, out, point, k):
    assert found(gold, out, point, k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("alpha [1] beta", "[1] beta"),
        ("a[1] b", "a[2] b"),
        ("Smith [1] Smith", "Smith Smith"),
    ],
)
@pytest.mark.parametrize("k", range(10))
def test_a_gold_mark_not_in_its_gap_or_unpaired_fails_at_every_budget(gold, out, k):
    assert not found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out, cost",
    [
        ("cat [1] dog", "dog [1] cat", 4),
        ("a b [1] c d", "a b c [1] d", 4),
        ("x a [1] a y", "x a a [1] y", 3),
        ("a [1] a", "a a [1]", 2),
        ("end. [1] Next", "end [1]. Next", 3),
        ("x[2] and y", "x and y[2]", 7),
        ("a[1] b", "a b[1]", 3),
        ("a[1] bc", "a bc[1]", 2),
        ("alpha beta [1] gamma delta", "alpha beta gamma [1] delta", 4),
        ("[2] c b [1]", "[2] d [1]", 3),
        ("[1] a a [2] d", "[1] [1] a [2] d b", 2),
        ("alpha [1] beta", "alpha gamma [1] beta", 4),
        ("alpha [1] beta", "alpha [1] gamma beta", 4),
        ("a b [1] c d", "b [1] c d", 2),
    ],
)
def test_a_gold_mark_in_its_gap_passes_at_the_cost_of_the_edits_around_it(gold, out, cost):
    assert found(gold, out, "Words", cost) and not found(gold, out, "Words", cost - 1)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("alpha [1] beta", "alpha [1] beta [7]"),
        ("a[1] b", "a[1][2] b"),
        ("a[1] b", "a[2][1] b"),
        ("alpha [1] beta", "alpha [3] [1] beta"),
        ("a[1] b c", "a[1] b [4] c"),
        ("a b[1]", "a b[1] [2]"),
    ],
)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_output_only_mark_is_free_at_cased_and_words(gold, out, point):
    assert found(gold, out, point, 0)


@pytest.mark.parametrize(
    "gold, out, k",
    [
        ("c d d [1]", "c d d b b [1]", 3),
        ("[2] c [1] a", "[2] c b [1] a", 2),
        ("b [1] a [2]", "b [1] b a [2]", 1),
    ],
)
def test_a_word_inserted_between_an_anchor_and_its_mark_passes_at_its_cost(gold, out, k):
    assert found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("b [1] b [2] b", "b b [1] [2] b"),
        ("[1] c d c c [2]", "[1] c [2] d c c c"),
    ],
)
def test_marks_are_checked_against_one_shared_alignment(gold, out):
    assert not found(gold, out, "Words", 4)


def test_a_space_before_an_unpaired_output_mark_is_free_to_insert():
    assert found("a [2] d a b", "a [2] d [2] c a b b", "Words", 1)


@pytest.mark.parametrize(
    ("gold", "out", "cost"),
    [
        ("[2] c b [3] c", "[2] c b b b [3] c", 4),
        ("[1] b [2] c b [3] c c b", "[1] b [2] c b b b [3] c c a", 4),
        ("[2] [2] c c d [1] a", "[2] [2] [2] c c d c d [1] a", 3),
        ("d b [1] [2] a [1]", "d b [1] [2] b a a a [1]", 3),
        ("[1] [2] a d [1] d b", "[1] [2] a a a d [1] d b", 2),
        ("b a d [2] [3] a a a d", "b a d b [2] [3] d a a a d", 4),
        ("a [1] b", "a x [1] y b", 2),
    ],
)
def test_spaces_beside_a_mark_are_priced_cell_by_cell(gold, out, cost):
    assert found(gold, out, "Words", cost)


@pytest.mark.parametrize(
    ("gold", "out"),
    [("y [9] z", "alpha [9] z"), ("x [9] x", "alpha [9] x"), ("y [9] z", "qq [9] [2] z")],
)
def test_a_mark_whose_left_anchor_is_missing_fails_and_no_window_starts_inside_a_word(gold, out):
    assert not found(gold, out, "Words", 1)


@pytest.mark.parametrize("gold, out", [("[9] x", "alpha [9] x"), ("[9] x", "[9] [2] x")])
def test_a_mark_with_nothing_before_it_still_passes_beside_other_words(gold, out):
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize(
    ("gold", "out"),
    [
        ("$n = 10$ [7]", "$n = 10$ [8]</p><p>[7] Привет"),
        ("x⁻¹ [12]", "x⁻¹ [1]</p><p>[12] x[1] 不"),
        ("x [7]", "x [8]</p><p>[7] x"),
        ("x [7]", "x</p><p>[7] x"),
    ],
)
def test_a_mark_in_the_next_paragraph_is_not_a_mark_of_the_window(gold, out):
    assert not found(gold, out, "Words", 0)


@pytest.mark.parametrize(
    ("gold", "out"),
    [
        ("$n = 10$ [7]", "$n = 10$ [7]</p><p>[8] Привет"),
        ("x [7]", "x [7]</p><p>[8] x"),
        ("x [7]", "x [7] [8]</p><p>[9] x"),
        ("[7] x", "y [8] [7] x"),
    ],
)
def test_the_marks_beside_a_window_are_still_read_through_spaces_and_marks(gold, out):
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize("gold", ["[6] abc def", "[6] 陈玮 刘"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_gold_with_a_leading_mark_beside_an_unrelated_cell_passes(gold, point):
    html = f"<table><tr><td>unrelated words</td><td>{gold}</td></tr></table>"
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("a [2] a", "<p>a [2]</p><p>a [3] a</p>"),
        ("x [^2] x", "<p>x [^2]</p><p>x [^3] x</p>"),
        ("x[1] [^2] x[1]", "<p>x[1] [^2]</p><p>x[1] [^3] x[1]</p>"),
    ],
)
def test_a_window_in_the_next_paragraph_does_not_borrow_the_marks_of_the_one_before(gold, html):
    out = chain.tokens_of_output(html)
    starts = [w.first for w in chain.windows(chain.tokens_of_gold(gold), out, "Words", 0)]
    second = next(i for i, t in enumerate(out) if t.cls == "Break") + 1
    assert starts and all(s < second for s in starts)


def test_a_space_beside_no_mark_still_costs_at_text():
    assert not chain.match(chain.tokens_of_gold("a b"), chain.tokens_of_output("<p>ab</p>"), "Cased", 0)


def test_a_marks_text_is_atomic_a_blank_inside_it_is_part_of_it():
    assert not any(found("([1, 2])", "([1,2])", "Words", k) for k in range(4))
