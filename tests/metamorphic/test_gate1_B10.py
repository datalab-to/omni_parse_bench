# ruff: noqa: E501
"""Gate 1, row B10: a `√` with an operand (`√2`, `√x`, `√(a+b)`, `√ 2`) is a root, not a checked box, in either
direction, at Text, Cased and Words and at every budget that is not paid for the sign; a `√` with no operand is a
tick and equals the checked-box glyphs both ways (normalize Note 25; tests/test_text.py)."""
import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("B10")

ROOTS = ["√2 Yes", "√x Yes", "√(a+b) Yes", "√{x} Yes", "√ 2 Yes", "√ (a+b) Yes", "√√2 Yes"]
GLUED_SIGN = ["√-1 Yes", "√-2 Yes", "√+2 Yes", "√−3 Yes"]   # a dash right after √ (an Sm operator) is a Sign (spec v1 §2.4)
CHECKED = ["☒", "☑", "✓", "✔"]


@pytest.mark.parametrize("root", ROOTS)
@pytest.mark.parametrize("glyph", CHECKED)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B10_a_root_is_not_a_checked_box_gold_root(root, glyph, point):
    out = glyph + root[1:]
    assert at(root, para(root), point)                      # it passes on its own text
    assert not at(root, para(out), point), (root, out)


@pytest.mark.parametrize("root", ROOTS)
@pytest.mark.parametrize("glyph", CHECKED)
def test_gate1_B10_R14_a_root_against_a_checked_box_is_an_ordinary_substitution(root, glyph):
    # ruling R14: fail at k=0, pass at k>=1 (one substituted character), in present and order, both directions
    box = glyph + root[1:]
    assert not present(root, para(box), 0) and not present(box, para(root), 0)
    assert not order("alpha", root, f"<p>alpha</p>{para(box)}", 0)
    assert not order(box, "omega", f"{para(root)}<p>omega</p>", 0)
    for k in (1, 2, 3):
        assert present(root, para(box), k) and present(box, para(root), k)
        assert order("alpha", root, f"<p>alpha</p>{para(box)}", k)
        assert order(box, "omega", f"{para(root)}<p>omega</p>", k)


@pytest.mark.parametrize("glyph", ["√", "✓", "✔", "☑", "☒"])
def test_gate1_B10_guard_a_tick_with_no_operand_equals_the_checked_glyphs_both_ways(glyph):
    assert present(f"{glyph} Done", para("√ Done")) and present("√ Done", para(f"{glyph} Done"))
    assert at(f"{glyph} Done", para("√ Done"), "text") and at("√ Done", para(f"{glyph} Done"), "text")


def test_gate1_B10_guard_a_tick_is_not_an_unchecked_box():
    assert not present("√ Done", para("☐ Done"))
    assert not present("☐ Done", para("√ Done"))


SPACED_ROOTS = ["√\u00a02 Yes", "√\u202f2 Yes", "√\u20092 Yes", "√\u30002 Yes", "√ +2 Yes", "√ -2 Yes", "√\u00a0+2 Yes", "√\u00a0-2 Yes", "√\u202f(a+b) Yes"]


@pytest.mark.parametrize("root", SPACED_ROOTS)
@pytest.mark.parametrize("glyph", CHECKED)
def test_gate1_B10_R14_other_unicode_spaces_and_a_signed_operand_keep_the_root(root, glyph):
    # R14 scope: NBSP, NNBSP and other Unicode spaces between the root and its operand behave like an ASCII space,
    # and a signed operand is an operand: a root against a checked box fails at k=0 and passes at k>=1, both directions
    box = glyph + root[1:]
    assert not present(root, para(box), 0) and not present(box, para(root), 0)
    assert not order("alpha", root, f"<p>alpha</p>{para(box)}", 0)
    assert not order(box, "omega", f"{para(root)}<p>omega</p>", 0)
    for k in (1, 2, 3):
        assert present(root, para(box), k) and present(box, para(root), k)
        assert order("alpha", root, f"<p>alpha</p>{para(box)}", k)
        assert order(box, "omega", f"{para(root)}<p>omega</p>", k)


@pytest.mark.parametrize("root", GLUED_SIGN)
@pytest.mark.parametrize("glyph", CHECKED + ["☐"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B10_spec_a_sign_right_after_a_root_is_a_sign_after_a_checkbox_it_is_not(root, glyph, k):
    # spec v1 §2.4: a dash glued after an Sm operator (`√`) is a unary Sign; after a checkbox glyph it is no sign, so the
    # protected sign of the root's operand is lost or gained and the pair fails at every budget, both directions
    box = glyph + root[1:]
    assert not present(root, para(box), k) and not present(box, para(root), k)
    assert not order("alpha", root, f"<p>alpha</p>{para(box)}", k)
    assert not order(box, "omega", f"{para(root)}<p>omega</p>", k)


@pytest.mark.parametrize("root", GLUED_SIGN)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B10_spec_guard_a_signed_root_passes_itself_and_a_dropped_sign_fails(root, point):
    assert at(root, para(root), point)
    assert not at(root, para(root.replace("-", "").replace("+", "").replace("−", "")), point, 0)
