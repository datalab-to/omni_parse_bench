"""The checkbox rules: a box's state is indivisible; the complete glyph lists; what is no box;
a lone X or × read where the gold has a box; a tick (✓) is not a cross (✗)."""

import html as _html

import pytest
from metamorphic import gate1 as G

from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import verbatim as verbatim_runner

BUDGETS = (0, 1, 2, 3)

# ----------------------------------------------------------------------------- the glyph lists (rule 2)

# a text view of a page, as a text claim reads it: glyphs and brackets a gold may write too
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
    "√",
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
# written by a page, not by a gold: markup, maths, a private-use Wingdings character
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


def _page(glyph: str, rest: str = "Yes") -> str:
    """A page line with the box after a label, so that a ■ or ● is no bullet at the start of a line."""
    return f"<p>Q {glyph if glyph.startswith(('<', '$')) else _html.escape(glyph)} {rest}</p>"


@pytest.mark.parametrize("glyph", CHECKED_TEXT + CHECKED_PAGE)
def test_every_checked_form_is_the_checked_box(glyph):
    if glyph in (TICKS + CROSSES) or glyph[:1] in (TICKS + CROSSES + "√"):
        return  # a tick and a cross: see their own tests
    for gold in ("☒", "☑", "■", "[x]"):
        assert G.present(f"Q {gold} Yes", _page(glyph)), (gold, glyph)
        assert not G.present(f"Q {gold} Yes", _page("☐")), (gold, glyph)
    assert not any(G.present(f"Q {u} Yes", _page(glyph)) for u in ("☐", "□", "⬜")), glyph


@pytest.mark.parametrize("glyph", UNCHECKED_TEXT + UNCHECKED_PAGE)
def test_every_unchecked_form_is_the_unchecked_box(glyph):
    for gold in ("☐", "□", "▢", "[ ]"):
        assert G.present(f"Q {gold} Yes", _page(glyph)), (gold, glyph)
    assert not G.present("Q ☒ Yes", _page(glyph)), glyph


@pytest.mark.parametrize("glyph", ["✔️", "☑️", "⬜️", "✘️", "❌️"])
def test_a_variation_selector_is_no_part_of_a_glyph(glyph):
    base = glyph[0]
    assert fold.fold(f"{glyph} Yes") == fold.fold(f"{base} Yes")
    state = "☒" if base in (TICKS + CROSSES + "☑") else "☐"
    assert G.present(f"Q {state} Yes", _page(glyph))


@pytest.mark.parametrize("radio", [("●", "○"), ("◉", "◯")])
def test_a_radio_button_is_a_box_inside_a_form_line(radio):
    selected, empty = radio
    assert G.present("Yes ☒ No ☐", f"<p>Yes {selected} No {empty}</p>")
    assert not G.present("Yes ☒ No ☐", f"<p>Yes {empty} No {selected}</p>")
    assert G.present(f"Yes {selected} No {empty}", "<p>Yes ☒ No ☐</p>")


def test_a_wingdings_character_is_a_box_not_an_invisible_one():
    assert fold.fold(" Yes") == "☒ yes"
    assert fold.fold(" Yes") == "☐ yes"
    assert G.present("☒ Yes", "<p> Yes</p>") and not G.present("☐ Yes", "<p> Yes</p>")


# ----------------------------------------------------------------------- the state is indivisible (rule 1)

GOLD = "Yes ☒ No ☐"
WRONG = ["Yes ☐ No ☐", "Yes ☒ No ☒", "Yes ☐ No ☒", "Yes No ☐", "Yes ☒ No", "Yes [ ] No ☐", "Yes ☒ ☒ No ☐"]
# a box added between the gold's words: no edit takes it away (a budget large enough to delete a neighboring
# word may still go round it, as it may for any inserted word)


@pytest.mark.parametrize("k", BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_flipped_missing_or_added_box_fails_a_present_test_at_every_budget(page, k):
    if page == "Yes ☒ ☒ No ☐" and k == 3:
        return  # a budget of three deletes the word `Yes` and starts after it
    assert not G.present(GOLD, G.para(page), k), page
    assert G.present(GOLD, G.para(GOLD), k)


@pytest.mark.parametrize("k", BUDGETS)
def test_a_dash_between_the_boxes_is_an_ordinary_edit(k):
    assert G.present(GOLD, G.para("Yes ☒ - No ☐"), k) is (k >= 1)


@pytest.mark.parametrize("k", BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_passes_an_absent_test_because_the_text_is_not_there(page, k):
    if page == "Yes ☒ ☒ No ☐" and k == 3:
        return
    assert G.absent(GOLD, G.para(page), k)
    assert not G.absent(GOLD, G.para(GOLD), k)


@pytest.mark.parametrize("k", BUDGETS)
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


@pytest.mark.parametrize("k", BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_fails_a_table_cell_test_at_every_budget(page, k):
    assert not G.cell(GOLD, page, k)
    assert G.cell(GOLD, GOLD, k)


@pytest.mark.parametrize("k", BUDGETS)
@pytest.mark.parametrize("page", WRONG)
def test_a_wrong_box_fails_a_verbatim_test_at_every_budget(page, k):
    def verdict(text: str) -> bool:
        out = f"<p>Name: Ann</p><p>{_html.escape(text)}</p><p>Place: Paris</p>"
        return verbatim_runner.verbatim(
            verbatim_runner.Verbatim("Name: Ann", "Place:", GOLD, k), views.html(out)
        )[0]

    assert not verdict(page)
    assert verdict(GOLD)


@pytest.mark.parametrize("k", BUDGETS)
def test_other_words_still_spend_the_budget_and_a_box_spends_none(k):
    assert G.present("Yes ☒ Noo", G.para("Yes ☒ No"), k) is (k >= 1)
    assert G.present("Yes ☒ No", G.para("Yes ☒ Noo"), k) is (k >= 1)


# ------------------------------------------------------------------------------- what is no box (rule 3)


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
        assert G.present(gold, bullet), (gold, bullet)


def test_a_square_before_a_label_in_a_form_line_is_a_box():
    assert G.present("■ Yes ☐ No", "<p>☒ Yes ☐ No</p>")
    assert not G.present("■ Yes ☐ No", "<p>- Yes ☐ No</p>")
    assert not G.present("☒", "<p>-</p>")  # a box alone in a block stays a box, not a bullet
    assert G.present("☒", "<p>■</p>")
    assert fold.fold("■") == "☒"
    assert fold.fold("Q ■ Yes") == "q ☒ yes"


@pytest.mark.parametrize(
    "text", ["a[x]", "f[X]", "m[i][j]", "a = []", "x = [ ]", "xs += []", "t[v]", "(a)[x]"]
)
def test_a_bracket_after_a_word_or_an_operator_is_code_not_a_box(text):
    assert fold.fold(text) == text.lower().replace("[ ]", "[ ]")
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
        assert G.present(text, G.para(text)), text
        assert not G.present(text, G.para(text.replace("×", "☒").replace("x", "☒")))


# ------------------------------------------------------------- a lone X or × read by a gold's box (rule 4)


@pytest.mark.parametrize("mark", ["X", "×"])
def test_a_lone_cross_letter_reads_as_the_checked_box_the_gold_has(mark):
    assert G.present("☒ Yes", G.para(f"{mark} Yes"))
    assert G.present("Yes ☒ No ☐", G.para(f"Yes {mark} No ☐"))
    assert G.cell("☒", mark)
    assert not G.present("☐ Yes", G.para(f"{mark} Yes"))
    assert not G.present("☒ Yes", G.para(f"{mark}Yes"))


@pytest.mark.parametrize("mark", ["X", "×"])
def test_a_lone_cross_letter_is_a_letter_where_the_gold_has_no_box(mark):
    assert G.present(f"{mark} Yes", G.para(f"{mark} Yes"))
    assert not G.present(f"{mark} Yes", G.para("☒ Yes"))
    assert not G.present("Yes ☒", G.para("Yes Xerox"))
    assert not G.present("☒ 3", G.para("2 × 3"))
    assert not G.present("☒ Yes", G.para("Xerox Yes"))


# ----------------------------------------------------------------------- a tick is not a cross (rule 5)


@pytest.mark.parametrize("tick", list(TICKS))
@pytest.mark.parametrize("cross", list(CROSSES))
def test_a_tick_and_a_cross_are_a_yes_mark_and_a_no_mark(tick, cross):
    for gold, page in ((tick, cross), (cross, tick)):
        assert not G.present(f"{gold} Yes", G.para(f"{page} Yes")), (gold, page)
        assert not G.present(f"Yes {gold} No ☐", G.para(f"Yes {page} No ☐")), (gold, page)
        assert not G.cell(gold, page)
    for same in (tick, cross):
        assert G.present(f"{same} Yes", G.para(f"{same} Yes"))


@pytest.mark.parametrize("mark", list(TICKS + CROSSES))
@pytest.mark.parametrize("neutral", ["☒", "☑", "■", "[x]", "🗹", "⬛", "▣", "[☑]"])
def test_a_tick_and_a_cross_each_still_equal_the_neutral_checked_box(mark, neutral):
    assert G.present(f"Q {mark} Yes", G.para(f"Q {neutral} Yes"))
    assert G.present(f"Q {neutral} Yes", G.para(f"Q {mark} Yes"))


def test_the_tick_and_the_cross_are_not_a_chain_through_the_neutral_box():
    """Non-transitive by design, as the raised/lowered rule is: ✓ = ☒ and ☒ = ✗, but ✓ is not ✗."""
    assert G.present("✓ A", G.para("☒ A")) and G.present("☒ A", G.para("✗ A"))
    assert not G.present("✓ A", G.para("✗ A"))
    assert fold.fold("✓ ✗ ✔ ❌") == "✓ ✗ ✓ ✗"  # the one fold keeps ticks and crosses apart


def test_a_page_written_tick_or_cross_is_the_same_mark():
    assert G.present("✓ Yes", "<p>$\\checkmark$ Yes</p>")
    assert not G.present("✗ Yes", "<p>$\\checkmark$ Yes</p>")
    assert G.present("✓ Yes", "<p>√ Yes</p>")  # a `√` tick is the neutral checked box: equal to both
    assert G.present("✗ Yes", "<p>√ Yes</p>")
