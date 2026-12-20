"""Checkbox, radio-button, tick, and cross rules (D9: box glyph state partition and fold families)."""

import html as _html

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic import gate1 as G
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, views
from omni_parse_bench.reading.classes import CHECKBOX_KEY
from omni_parse_bench.reading.fold import boxes

_BUDGETS = (0, 1, 2, 3)

CHECKED_TEXT = [
    "☑",
    "☒",
    "✓",
    "✔",
    "✗",
    "✘",
    "✕",
    "✖",
    "☓",
    "❌",
    "✅",
    "🗹",
    "■",
    "◼",
    "⬛",
    "▣",
    "[x]",
    "[X]",
    "[v]",
    "[V]",
    "[*]",
    "[ x ]",
    "[☑]",
    "[✔]",
    "[■]",
    "[checked]",
    "✔️",
    "☑️",
]
UNCHECKED_TEXT = [
    "☐",
    "□",
    "▢",
    "◻",
    "❏",
    "❑",
    "❒",
    "⬜",
    "▫",
    "◽",
    "⬚",
    "🔲",
    "[ ]",
    "[]",
    "[_]",
    "[□]",
    "[unchecked]",
    "⬜️",
    "☐️",
]
CHECKED_PAGE = [
    "<input type=checkbox checked>",
    "<input type=radio checked>",
    "$\\boxtimes$",
    "$\\blacksquare$",
    "$\\boxed{\\times}$",
    "",
    "",
    "",
    '<span role="checkbox" aria-checked="true"></span>',
    "<div role=radio aria-checked=TRUE></div>",
]
UNCHECKED_PAGE = [
    "<input type=checkbox>",
    "<input type=radio>",
    "$\\square$",
    "$\\Box$",
    "",
    "",
    '<span role="checkbox" aria-checked="false"></span>',
    "<div role=radio aria-checked=false></div>",
]
TICKS, CROSSES = "✓✔✅", "✗✘✕✖☓❌"

_CLASS_MAP = {
    **{g: "checked" for g in "☑☒■◼▣🗹⬛●◉"},
    **{g: "unchecked" for g in "☐□◻❏▢⬜❑❒▫◽⬚🔲○◯"},
    **{g: "tick" for g in TICKS},
    **{g: "cross" for g in CROSSES},
}
_ALL_FOUR_CLASSES = tuple(_CLASS_MAP)


def _page(glyph: str, rest: str = "Yes") -> str:
    return f"<p>Q {glyph if glyph.startswith(('<', '$')) else _html.escape(glyph)} {rest}</p>"


@settings(max_examples=30, deadline=None)
@given(
    a=st.sampled_from(_ALL_FOUR_CLASSES),
    b=st.sampled_from(_ALL_FOUR_CLASSES),
    k=st.integers(0, 3),
)
@example(a="☑", b="☒", k=0)
@example(a="☐", b="□", k=0)
@example(a="✓", b="✔", k=0)
@example(a="✗", b="❌", k=0)
@example(a="☒", b="☐", k=3)
@example(a="✓", b="☒", k=3)
@example(a="✗", b="✓", k=3)
@example(a="☒", b="✗", k=3)
def test_four_class_checkbox_partition_and_indivisibility(a: str, b: str, k: int) -> None:
    """D9/A4: checked, unchecked, tick, and cross are four indivisible classes."""
    same_class = _CLASS_MAP[a] == _CLASS_MAP[b]
    with witness_check(locals()):
        assert G.present(f"Q {a} Yes", _page(b), k) is same_class


def test_controls_read_as_ballot_boxes():
    v = views.text('<input type="checkbox"/> CDI <input type="checkbox" checked/> CDD')
    assert classes.UNCHECKED_KEY in v and classes.CHECKED_KEY in v


def test_every_checked_glyph_folds_to_the_checked_box_and_every_unchecked_one_to_the_unchecked():
    for g in "☑☒■◼▣🗹⬛●◉":
        with witness_check(locals()):
            assert boxes(f"Q {g} Yes") == "Q ☒ Yes", g
    for g in "☐□◻❏▢⬜❑❒▫◽⬚🔲○◯":
        with witness_check(locals()):
            assert boxes(f"Q {g} No") == "Q ☐ No", g


@pytest.mark.parametrize("glyph", CHECKED_TEXT + CHECKED_PAGE)
def test_every_checked_form_is_the_checked_box(glyph):
    if glyph.strip("[] ")[:1] in (TICKS + CROSSES + "√"):
        return
    for gold in ("☒", "☑", "■", "[x]"):
        with witness_check(locals()):
            assert G.present(f"Q {gold} Yes", _page(glyph)), (gold, glyph)
        with witness_check(locals()):
            assert not G.present(f"Q {gold} Yes", _page("☐")), (gold, glyph)
    assert not any(G.present(f"Q {u} Yes", _page(glyph)) for u in ("☐", "□", "⬜")), glyph


@pytest.mark.parametrize("glyph", UNCHECKED_TEXT + UNCHECKED_PAGE)
def test_every_unchecked_form_is_the_unchecked_box(glyph):
    for gold in ("☐", "□", "▢", "[ ]"):
        with witness_check(locals()):
            assert G.present(f"Q {gold} Yes", _page(glyph)), (gold, glyph)
    assert not G.present("Q ☒ Yes", _page(glyph)), glyph


@pytest.mark.parametrize("glyph", ["✔️", "☑️", "⬜️", "✘️", "❌️"])
def test_a_variation_selector_is_no_part_of_a_glyph(glyph):
    base = glyph[0]
    assert chain.fold_text(f"{glyph} Yes") == chain.fold_text(f"{base} Yes")
    assert G.present(f"Q {CHECKBOX_KEY[base]} Yes", _page(glyph))


@pytest.mark.parametrize("radio", [("●", "○"), ("◉", "◯")])
def test_a_radio_button_is_a_box_inside_a_form_line(radio):
    selected, empty = radio
    assert G.present("Yes ☒ No ☐", f"<p>Yes {selected} No {empty}</p>")
    assert not G.present("Yes ☒ No ☐", f"<p>Yes {empty} No {selected}</p>")
    assert G.present(f"Yes {selected} No {empty}", "<p>Yes ☒ No ☐</p>")


def test_a_wingdings_character_is_a_box_not_an_invisible_one():
    assert chain.fold_text(" Yes") == "☒ yes"
    assert chain.fold_text(" Yes") == "☐ yes"
    assert G.present("☒ Yes", "<p> Yes</p>") and not G.present("☐ Yes", "<p> Yes</p>")


GOLD = "Yes ☒ No ☐"
WRONG = ["Yes ☐ No ☐", "Yes ☒ No ☒", "Yes ☐ No ☒", "Yes No ☐", "Yes ☒ No", "Yes [ ] No ☐", "Yes ☒ ☒ No ☐"]


@pytest.mark.parametrize("k", _BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_flipped_missing_or_added_box_fails_a_present_test_at_every_budget(page, k):
    if page == "Yes ☒ ☒ No ☐" and k == 3:
        return
    assert not G.present(GOLD, G.para(page), k), page
    assert G.present(GOLD, G.para(GOLD), k)


@pytest.mark.parametrize("k", _BUDGETS)
def test_a_dash_between_the_boxes_is_an_ordinary_edit(k):
    assert G.present(GOLD, G.para("Yes ☒ - No ☐"), k) is (k >= 1)


@pytest.mark.parametrize("k", _BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_passes_an_absent_test_because_the_text_is_not_there(page, k):
    if page == "Yes ☒ ☒ No ☐" and k == 3:
        return
    assert G.absent(GOLD, G.para(page), k)
    assert not G.absent(GOLD, G.para(GOLD), k)


@pytest.mark.parametrize("k", _BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_fails_an_order_test_at_every_budget(page, k):
    if page == "Yes ☒ ☒ No ☐" and k == 3:
        return
    both = f"{G.para(page)}<p>zzzz</p>"
    assert not G.order(GOLD, "zzzz", both, k)
    assert not G.order("zzzz", GOLD, f"<p>zzzz</p>{G.para(page)}", k)
    assert G.order(GOLD, "zzzz", f"{G.para(GOLD)}<p>zzzz</p>", k)


@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_fails_a_repeat_test(page):
    assert not G.repeat(GOLD, 1, G.para(page))
    assert G.repeat(GOLD, 1, G.para(GOLD))


@pytest.mark.parametrize("k", _BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_fails_a_table_cell_test_at_every_budget(page, k):
    assert not G.cell(GOLD, page, k)
    assert G.cell(GOLD, GOLD, k)


@pytest.mark.parametrize("k", _BUDGETS)
def test_other_words_still_spend_the_budget_and_a_box_spends_none(k):
    assert G.present("Yes ☒ Noo", G.para("Yes ☒ No"), k) is (k >= 1)
    assert G.present("Yes ☒ No", G.para("Yes ☒ Noo"), k) is (k >= 1)


@pytest.mark.parametrize(
    "bullet",
    [
        "<ul><li>• Optional filters</li></ul>",
        "<p>- Optional filters</p>",
        "<p>* Optional filters</p>",
        "<p>▪ Optional filters</p>",
        "<ul><li>Optional filters</li></ul>",
        "<p>■ Optional filters</p>",
        "<p>■Optional filters</p>",
        "<ul><li>◼ Optional filters</li></ul>",
    ],
)
def test_a_square_that_opens_a_list_item_is_a_bullet_not_a_box(bullet):
    for gold in ("■ Optional filters", "■Optional filters", "• Optional filters", "▪ Optional filters"):
        with witness_check(locals()):
            assert G.present(gold, bullet), (gold, bullet)
    assert boxes("■ Optional filters") == "• Optional filters"
    assert boxes("■Optional filters") == "•Optional filters"
    assert boxes("a\n◼ one\n● two", line_start=True) == "a\n• one\n• two"
    assert boxes("■ Yes ☐ No") == "☒ Yes ☐ No"
    assert boxes("■") == "☒" and boxes("● ") == "☒ "
    assert boxes("Q ■ Yes") == "Q ☒ Yes"
    assert boxes("■ Yes", line_start=False) == "☒ Yes"


def test_a_gold_bullet_costs_one_edit_on_a_line_that_has_none_but_a_list_items_own_bullet_meets_it():
    assert G.present("■ Optional filters", "<ul><li>Optional filters</li></ul>")
    assert not G.present("■ Optional filters", "<p>Optional filters</p>")
    assert G.present("■ Optional filters", "<p>Optional filters</p>", 1)


def test_a_square_before_a_label_in_a_form_line_is_a_box():
    assert G.present("■ Yes ☐ No", "<p>☒ Yes ☐ No</p>")
    assert not G.present("■ Yes ☐ No", "<p>- Yes ☐ No</p>")
    assert not G.present("☒", "<p>-</p>")
    assert G.present("☒", "<p>■</p>")
    assert chain.fold_text("■") == "☒"
    assert chain.fold_text("Q ■ Yes") == "q ☒ yes"


@pytest.mark.parametrize(
    "text", ["a[x]", "f[X]", "m[i][j]", "a = []", "x = [ ]", "xs += []", "t[v]", "(a)[x]"]
)
def test_a_bracket_after_a_word_or_an_operator_is_code_not_a_box(text):
    assert chain.fold_text(text) == text.lower().replace("[ ]", "[ ]")
    assert G.present(text, G.para(text))
    assert not G.present(
        text,
        G.para(
            text.replace("[x]", "☒")
            .replace("[X]", "☒")
            .replace("[]", "☐")
            .replace("[ ]", "☐")
            .replace("[i]", "☒")
            .replace("[v]", "☒")
        ),
    )


@pytest.mark.parametrize(
    "text", ["[x] Yes", "Name: [x] Yes", "- [x] Yes", "Yes [x]", "[] No", "No: [ ] Maybe"]
)
def test_a_bracket_box_that_stands_alone_is_a_box(text):
    assert G.present(text, G.para(text.replace("[x]", "☒").replace("[]", "☐").replace("[ ]", "☐")))


def test_a_cross_between_two_operands_and_a_letter_in_a_word_are_no_box():
    for text in ("2 × 3", "a × b", "5×3", "box x", "Xerox", "x = 2", "Max", "3 x 4"):
        with witness_check(locals()):
            assert G.present(text, G.para(text)), text
        with witness_check(locals()):
            assert not G.present(text, G.para(text.replace("×", "☒").replace("x", "☒")))


@pytest.mark.parametrize("mark", ["X", "×"])
def test_a_lone_cross_letter_is_no_checked_box_for_a_gold_that_has_one(mark):
    for gold, page in (("☒ Yes", f"{mark} Yes"), ("Yes ☒ No ☐", f"Yes {mark} No ☐")):
        with witness_check(locals()):
            assert not G.present(gold, G.para(page)), (gold, page)
    assert not G.cell("☒", mark)
    assert not G.cell(mark, "☒")


@pytest.mark.parametrize("mark", ["X", "×"])
def test_a_lone_cross_letter_is_a_letter_where_the_gold_has_no_box(mark):
    assert G.present(f"{mark} Yes", G.para(f"{mark} Yes"))
    assert not G.present(f"{mark} Yes", G.para("☒ Yes"))
    assert not G.present("Yes ☒", G.para("Yes Xerox"))
    assert not G.present("☒ 3", G.para("2 × 3"))
    assert not G.present("☒ Yes", G.para("Xerox Yes"))


@pytest.mark.parametrize("tick", list(TICKS))
@pytest.mark.parametrize("cross", list(CROSSES))
def test_a_tick_and_a_cross_are_a_yes_mark_and_a_no_mark(tick, cross):
    for gold, page in ((tick, cross), (cross, tick)):
        with witness_check(locals()):
            assert not G.present(f"{gold} Yes", G.para(f"{page} Yes")), (gold, page)
        with witness_check(locals()):
            assert not G.present(f"Yes {gold} No ☐", G.para(f"Yes {page} No ☐")), (gold, page)
        with witness_check(locals()):
            assert not G.cell(gold, page)
    for same in (tick, cross):
        with witness_check(locals()):
            assert G.present(f"{same} Yes", G.para(f"{same} Yes"))


@pytest.mark.parametrize("mark", list(TICKS + CROSSES))
@pytest.mark.parametrize("box", ["☒", "☑", "■", "[x]", "🗹", "⬛", "▣", "[☑]", "☐", "[ ]"])
def test_a_bare_tick_or_cross_equals_no_box(mark, box):
    assert not G.present(f"Q {mark} Yes", G.para(f"Q {box} Yes"))
    assert not G.present(f"Q {box} Yes", G.para(f"Q {mark} Yes"))


def test_a_box_state_a_tick_and_a_cross_are_four_classes():
    assert boxes("✓ ✔ ✅ ✗ ✘ ❌ ☑ ☒") == "✓ ✓ ✓ ✗ ✗ ✗ ☒ ☒"
    for a, b in (("✓", "☒"), ("☒", "✗"), ("✓", "✗")):
        assert not G.present(f"{a} A", G.para(f"{b} A")) and not G.present(f"{b} A", G.para(f"{a} A"))
    assert chain.fold_text("✓ ✗ ✔ ❌") == "✓ ✗ ✓ ✗"


def test_a_page_written_tick_or_cross_is_the_same_mark():
    assert G.present("✓ Yes", "<p>$\\checkmark$ Yes</p>")
    assert not G.present("✗ Yes", "<p>$\\checkmark$ Yes</p>")
    assert not G.present("✓ Yes", "<p>√ Yes</p>")
    assert not G.present("✗ Yes", "<p>√ Yes</p>")
    assert not G.present("☒ Yes", "<p>√ Yes</p>")
    assert G.present("√ Yes", "<p>√ Yes</p>")
