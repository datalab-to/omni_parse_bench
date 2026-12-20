"""Minimal witnesses the generated pairs found: each is two sources that draw the same and must read the same.

Each test names the law it holds the reader to; a test that is red is a disagreement between the law and the
reader, kept red until the reader obeys (tests/laws/README.md, "A test skips only for an input it cannot
have").
"""

from __future__ import annotations

import pytest

from omni_parse_bench.reading import classes, reader

from .test_same_rendering import same


def test_a_noncharacter_written_as_an_entity_is_dropped_like_one_written_literally():
    """(What the page shows, D2: "Every noncharacter is dropped from page and claim before reading"; laws.md,
    the dropped-characters sentence) `&#xFDD0;` draws what U+FDD0 does: nothing."""
    same("<p>\ufdd0</p>A", "<p>&#xFDD0;</p>A")


def test_no_entity_forges_the_image_mark():
    """(A1, D2) The reader's own image mark U+FDE0 is a noncharacter, dropped from the input so no input
    forges one (classes.py, READER_MARKS): an entity must not write it either."""
    forged = [
        t
        for t in reader.read("a&#xFDE0;b").tokens
        if t.cls == reader.IMAGE or classes.IMAGE_MARK_CHAR in t.text
    ]
    assert not forged


@pytest.mark.parametrize(
    "joined, split",
    [
        ("x\\%y", "x\\<!--c-->%y"),
        ("x\\%y", "x\\<b></b>%y"),
        ("<sub>0,0</sub>", "<sub>0,<!--c-->0</sub>"),
        ("<sub>0,0</sub>", "<sub>0,<i></i>0</sub>"),
        ("<sub>0,0</sub>", "<sub>0,<span>0</span></sub>"),
    ],
)
def test_a_run_of_text_split_by_an_element_that_draws_nothing_reads_as_one_run(joined, split):
    """(A2, D2) A comment or an empty element in the middle of a run draws nothing: the run is one run
    (an escape `\\%` and a quantity `0,0` in a subscript read as when written whole)."""
    same(joined, split)


def test_a_blank_written_as_a_line_break_in_the_source_binds_a_sign_like_a_blank():
    """(A2, D2) White space in HTML source is one blank whatever its characters: `0 A ±0` and the same with
    line breaks for blanks read the same (a spaced sign after a word is its own cell)."""
    same("0 A ±0", "0 \n\t A \n\t ±0")


def test_a_strike_overlay_and_its_letter_in_two_elements_strike_the_letter():
    """(A2) U+0335 combines with the letter before it, in whichever element the letter is written."""
    same("<b>A\u0335 x</b>", "<b>A<span>\u0335 x</span></b>")


@pytest.mark.parametrize("tag, keyword", [("sup", "super"), ("sub", "sub")])
def test_a_script_drawn_by_style_reads_as_one_drawn_by_tag(tag, keyword):
    """(A2, D11: an inline `vertical-align: super` or `sub` draws a raised or lowered run)
    `x<sup>2</sup>` and `x<span style="vertical-align:super">2</span>` read the same."""
    same(
        f"<p>x<{tag}>2</{tag}></p>",
        f'<p>x<span style="vertical-align:{keyword}">2</span></p>',
        marks_only=True,
    )


def test_a_vulgar_fraction_after_a_subscript_is_not_duplicated():
    """(D2) `₀¼` draws three characters (`0`, `1/4`), never a duplicated `1` (`₀1` `/` `¼`)."""
    import unicodedata2 as unicodedata

    got = "".join(
        c for t in reader.read("₀¼").tokens for c in unicodedata.normalize("NFKC", t.text) if c.isdigit()
    )
    assert got == "014"


def test_whitespace_inside_dollar_signs_reads_the_same_whether_space_or_newline():
    """(A2, D2) `$ $` and `$ \\n\\t $` draw the same blank between two dollar signs, so neither or both is
    a math span."""
    same("$ $", "$ \n\t $")


def test_strike_tag_and_style_around_dollar_math_read_the_same():
    """(A2) `<s>$<b>AA</b></s>$0` and the same drawn with `text-decoration:line-through` and
    `font-weight:bold` read to the same tokens."""
    styled = (
        '<p><span style="text-decoration:line-through">$<span style="font-weight:bold">AA</span></span>$0</p>'
    )
    same("<p><s>$<b>AA</b></s>$0</p>", styled, marks_only=True)
