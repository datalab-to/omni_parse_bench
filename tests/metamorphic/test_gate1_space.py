# ruff: noqa: E501
"""Gate 1, the space rules (F8/B4/B7) as the 1.10.0 laws read them: a space between letters or digits is charged both ways
(SP), a space next to punctuation or inside a unit or currency is free (SP-W, R19); `1,000` vs `1000` still fails. Scope edges: Hangul and phrase-spaced scripts are free on both
sides (decision 7), a line break or block break matches a space, two table cells never form one window.
B4 and B7 hold the per-row cases; this file holds the rule's own scope."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("space")

DELETABLE = [("Total 40", "Total40"), ("10 kg", "10kg"), ("45 %", "45%"), ("$ 45", "$45"), ("(1.13, 3.99)", "(1.13,3.99)"),
             ("Total Due", "TotalDue"), ("in to", "into"), ("Total 40 kg", "Total40kg"), ("12 kg", "12kg"), ("€ 5", "€5"), ("Fig. 3", "Fig.3")]


# 1.10.0 laws. SP (03:45; spec_decisions_v15.md:381-384): a space between two letters or digits is charged, both ways, so
# `Total 40`~`Total40`, `Total Due`~`TotalDue`, `in to`~`into` cost 1 (fail at budget 0, pass at 1; spec_decisions_v15.md:638,
# c3.4-U "Total Due vs TotalDue ... fails at k0, passes at k1"). SP-W (spec_decisions_v15.md:658-662): a space next to
# punctuation (`(1.13, 3.99)`, `Fig. 3`) is free both ways, at every point including Text. Unit and currency spaces
# stay free both ways (R19, below).
SP_W = {("(1.13, 3.99)", "(1.13,3.99)"), ("Fig. 3", "Fig.3")}
CHARGED = [(g, o) for g, o in DELETABLE if (g, o) not in SP_W and (g, o) not in {("10 kg", "10kg"), ("45 %", "45%"), ("$ 45", "$45"), ("12 kg", "12kg"), ("€ 5", "€5")}]
UNIT_FREE = [(g, o) for g, o in DELETABLE if (g, o) not in SP_W and (g, o) not in CHARGED]


@pytest.mark.parametrize("gold, out", UNIT_FREE + sorted(SP_W))
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_a_gold_space_is_free_when_nothing_else_changes(gold, out, point):
    assert at(gold, para(out), point)
    assert present(gold, para(out))


@pytest.mark.parametrize("gold, out", CHARGED)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_a_gold_space_between_letters_or_digits_costs_one(gold, out, point):
    assert not at(gold, para(out), point)
    assert not present(gold, para(out))
    if point == "words":
        assert at(gold, para(out), point, 1) and present(gold, para(out), 1)


@pytest.mark.parametrize("gold, out", DELETABLE)
def test_gate1_space_text_keeps_the_spacing(gold, out):
    if (gold, out) in SP_W:
        assert at(gold, para(out), "text")   # SP-W: the blank next to punctuation is free at Text too
    else:
        assert not at(gold, para(out), "text")


UNIT_SPACES = {("10 kg", "10kg"), ("45 %", "45%"), ("Total 40 kg", "Total40kg"), ("12 kg", "12kg"), ("$ 45", "$45"), ("€ 5", "€5")}   # R19: free both ways


@pytest.mark.parametrize("gold, out", [(o, g) for g, o in DELETABLE if (g, o) not in UNIT_SPACES and (g, o) not in SP_W])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_an_output_inserted_space_is_not_free(gold, out, point):
    assert not at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", [(o, g) for g, o in sorted(SP_W)])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_an_output_space_next_to_punctuation_is_free(gold, out, point):
    assert at(gold, para(out), point)   # SP-W: free both ways (spec_decisions_v15.md:658-662)


@pytest.mark.parametrize("gold, out", [("10 kg", "11kg"), ("10 kg", "1 0kg"), ("45 %", "46%"), ("$ 45", "$ 46"),
                                       ("1,000", "1000"), ("1,000", "1 000"), ("Total 40", "Total 4 0"), ("(1.13, 3.99)", "(1.133.99)"), ("12 4", "124"), ("1 2 kg", "12 kg")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_space_a_free_space_never_hides_a_changed_digit_sign_or_unit(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize("gold, out", [("10 kg", "10 mg"), ("45 %", "45‰"), ("$ 45", "€45")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_space_a_free_space_never_hides_a_changed_unit(gold, out, k):
    # ruling R7: a unit, currency or percent change is protected, so it fails at every budget
    assert not present(gold, para(out), k)


@pytest.mark.parametrize("gold, out", [("서울 대학교 입학", "서울대학교 입학"), ("서울대학교 입학", "서울 대학교 입학"), ("한국어 문장", "한국어문장")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_hangul_spacing_is_free_on_both_sides(gold, out, point):
    assert at(gold, para(out), point)
    assert not at(gold, para(out), "text") or gold == out


@pytest.mark.parametrize("page", ["<p>Total</p><p>40</p>", "Total<br>40", "<p>Total</p>\n<p>40</p>", "<ul><li>Total</li><li>40</li></ul>"])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_space_a_line_or_block_break_matches_a_gold_space(page, point):
    page = page if page.startswith("<") else f"<p>{page}</p>"
    assert at("Total 40", page, point)


def test_gate1_space_two_adjacent_cells_of_one_row_form_one_window_but_two_rows_never_do():
    # 08:00 B (Hunter; spec_decisions_v15.md:430): a window may run across adjacent cells of one row, the cell seam reads as
    # a blank; it never runs across rows.
    page = "<table><tr><td>Total</td><td>40</td></tr></table>"
    assert at("Total 40", page, "words")
    assert present("Total 40", page)
    assert not at("Total40", page, "words")
    rows = "<table><tr><td>Total</td></tr><tr><td>40</td></tr></table>"
    assert not at("Total 40", rows, "words")
    assert not present("Total 40", rows)


# --- ruling 13:20 / R2: an output-inserted space is one edit (fail at k=0, pass at k>=1) unless it splits a protected component
INSERTED = [("Total40", "Total 40"), ("Table3", "Table 3")]   # (1.13,3.99)~(1.13, 3.99) is free by SP-W (spec_decisions_v15.md:660)


@pytest.mark.parametrize("gold, out", INSERTED)
def test_gate1_space_R2_an_inserted_space_fails_at_budget_zero(gold, out):
    assert not present(gold, para(out), 0)
    assert not at(gold, para(out), "cased") and not at(gold, para(out), "words")


@pytest.mark.parametrize("gold, out", INSERTED)
@pytest.mark.parametrize("k", [1, 2, 3])
def test_gate1_space_R2_an_inserted_space_costs_one_edit(gold, out, k):
    assert present(gold, para(out), k)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", k)
    assert at(gold, para(out), "words", k)


@pytest.mark.parametrize("gold, out", [("2016", "20 16"), ("2016", "2 016"), ("1.5", "1 .5"), ("1,000", "1, 000"), ("Total 2016", "Total 20 16"),
                                       ("3.14", "3. 14"), ("12", "1 2")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_space_R2_an_inserted_space_that_splits_a_protected_component_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


# --- R19(b): inside a quantity (number + unit, %, currency; one space or NBSP) spacing is free both ways at budget 0
NB = "\u00a0"
QUANTITY = [("Rate 5%", "Rate 5 %"), ("Rate 5%", f"Rate 5{NB}%"), ("10kg", "10 kg"), ("10kg", f"10{NB}kg"), ("4.8kg", "4.8 kg"), ("$45", "$ 45"), ("$45", f"${NB}45"),
            ("€5", "€ 5"), ("£5.5", "£ 5.5"), ("¥500", "¥ 500"), ("-4.8%", "-4.8 %"), ("12mm", "12 mm")]


@pytest.mark.parametrize("gold, out", QUANTITY + [(o, g) for g, o in QUANTITY])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_R19_spacing_inside_a_quantity_is_free_both_ways(gold, out, point):
    assert at(gold, para(out), point) and present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")


@pytest.mark.parametrize("gold, out", [("$45", "$ 46"), ("$45", "€ 45"), ("10kg", "10 mg"), ("Rate 5%", "Rate 5 ‰"), ("$45", "$ 4 5"), ("10kg", "1 0 kg")])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_space_R19_guard_free_spacing_never_hides_a_changed_digit_or_unit(gold, out, k):
    assert not present(gold, para(out), k)


# --- spec v1 (U6/R19): the Text point keeps the printed quantity spacing (one edit); Cased/Words free it both ways
TEXT_SPACED = [("Rate 5%", "Rate 5 %"), ("10kg", "10 kg"), ("4.8kg", "4.8 kg"), ("$45", "$ 45"), ("€5", "€ 5"), ("12mm", "12 mm"),
               ("-4.8%", "-4.8 %"), ("$.5", "$ .5")]


@pytest.mark.row("U6")
@pytest.mark.parametrize("gold, out", TEXT_SPACED + [(o, g) for g, o in TEXT_SPACED])
def test_gate1_space_U6_at_text_a_quantity_space_costs_one_edit(gold, out):
    assert not at(gold, para(out), "text", 0)
    assert at(gold, para(out), "text", 1)


@pytest.mark.row("U6")
@pytest.mark.parametrize("gold, out", [("$.5", "$ .5"), ("$ .5", "$.5")])
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_space_U6_a_dollar_and_a_leading_dot_pass_spaced_or_glued_at_cased_and_words(gold, out, point):
    assert at(gold, para(out), point, 0)


@pytest.mark.row("R19")
@pytest.mark.parametrize("out", ["$ .5", "$.5"])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_space_R19_a_bare_leading_dot_number_fails_on_a_currency_quantity(out, point, k):
    assert not at(".5", para(out), point, k) and not present(".5", para(out), k)


@pytest.mark.row("R19")
@pytest.mark.parametrize("gold, out", [("$-5", "-$5"), ("-$5", "$-5")])
def test_gate1_space_R19_currency_and_sign_in_either_order_are_one_quantity_at_cased_and_words(gold, out):
    assert at(gold, para(out), "cased", 0) and at(gold, para(out), "words", 0)
    assert not at(gold, para(out), "text", 0) and at(gold, para(out), "text", 1)
