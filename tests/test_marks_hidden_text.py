# ruff: noqa: E501
"""The marks reader reads the text of a page and not what the page hides: the text view (`views.html`) takes out a
`<template>`, a `<noscript>`, an element with the `hidden` attribute and one styled `display:none` or
`visibility:hidden`, so the marks reader must not read it either, or a hidden mark would score as text the page
printed (docs/scoring/reader.md, the one reader of what a page hides)."""
import pytest

from omni_parse_bench.math import marks
from omni_parse_bench.reading import views

HIDDEN = [
    "<template>SECRET</template>",
    "<noscript>SECRET</noscript>",
    "<span hidden>SECRET</span>",
    '<span style="display:none">SECRET</span>',
    '<span style="visibility: hidden">SECRET</span>',
    "<b hidden>SECRET</b>",
]


@pytest.mark.parametrize("hidden", HIDDEN)
def test_hidden_text_is_not_read(hidden):
    page = f"<p>before {hidden} after</p>"
    assert "SECRET" not in marks.read(page).text
    assert marks.read(page).text == marks.read("<p>before  after</p>").text


@pytest.mark.parametrize("hidden", HIDDEN)
def test_the_marks_reader_and_the_text_view_see_the_same_words(hidden):
    page = f"<p><b>bold</b> {hidden} <i>it</i></p>"
    assert marks.read(page).text == "".join(views.html(page).text.split())
