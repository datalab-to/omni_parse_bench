"""Inline styles, hidden HTML in the marks reader, mismatched token marks, and fold markup retention
(docs/scoring/reader.md, D2)."""

import dataclasses

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import fold, reader, views
from omni_parse_bench.reading.reader import markmap

F = frozenset


@pytest.mark.parametrize(
    "style, add, drop, own",
    [
        ("font-weight: bold", {"bold"}, set(), set()),
        ("font-weight: 650", {"bold"}, set(), set()),
        ("font-weight: 500", set(), {"bold"}, set()),
        ("font-weight: bold; font-weight: normal", set(), {"bold"}, set()),
        ("font-weight: normal; font-weight: bold", {"bold"}, set(), set()),
        ("font: bold 12px serif", {"bold"}, {"italic"}, set()),
        ("font: italic bold 12px serif", {"bold", "italic"}, set(), set()),
        ("font: 12px serif", set(), {"bold", "italic"}, set()),
        ("font: inherit", set(), set(), set()),
        ("font: var(--font)", set(), set(), set()),
        ("font-weight: inherit", set(), set(), set()),
        ("font-weight: bold; font-weight: inherit", set(), set(), set()),
        ("font-weight: bold; font-weight: unset", set(), set(), set()),
        ("font-weight: bold; font-weight: initial", set(), {"bold"}, set()),
        ("font-style: italic; font-style: initial", set(), {"italic"}, set()),
        ("font-style: italic; font-style: inherit", set(), set(), set()),
        ("font: bold 12px serif; font: inherit", set(), set(), set()),
        ("font: bold 12px serif; font: initial", set(), {"bold", "italic"}, set()),
        ("text-decoration: underline; text-decoration: inherit", set(), set(), set()),
        ("text-decoration: underline; text-decoration: initial", set(), set(), {"underline", "strike"}),
        ("vertical-align: super; vertical-align: inherit", set(), set(), set()),
        ("font-weight: bold !important; font-weight: normal", {"bold"}, set(), set()),
        ("font-weight: normal; font-weight: bold !important", {"bold"}, set(), set()),
        ("font-weight: bold !important; font-weight: normal !important", set(), {"bold"}, set()),
        ("font: 12px serif !important; font-weight: bold", set(), {"bold", "italic"}, set()),
        ("text-decoration: underline !important; text-decoration: none", {"underline"}, set(), set()),
        ("font-weight: bold ! important; font-weight: normal", {"bold"}, set(), set()),
        ("font-weight: bold !important; font: italic 12px serif", {"bold", "italic"}, set(), set()),
        ("font-style: italic !important; font: bold 12px serif", {"bold", "italic"}, set(), set()),
        ("text-decoration: underline", {"underline"}, set(), set()),
        ("text-decoration: underline; text-decoration: none", set(), set(), {"underline", "strike"}),
        ("text-decoration: line-through underline", {"underline", "strike"}, set(), set()),
        ("vertical-align: super", {"sup"}, {"sub"}, set()),
        ("vertical-align: sub", {"sub"}, {"sup"}, set()),
        ("vertical-align: baseline", set(), set(), {"sup", "sub"}),
        ("color: red; vertical-align: top", set(), set(), set()),
    ],
)
def test_what_a_style_does_to_marks(style, add, drop, own):
    assert markmap.style_marks(style) == (F(add), F(drop), F(own))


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
    got = fold.tokens_to_marked(reader.read(page).tokens).text
    assert "SECRET" not in got
    assert got == fold.tokens_to_marked(reader.read("<p>before  after</p>").tokens).text


@pytest.mark.parametrize("hidden", HIDDEN)
def test_the_marks_reader_and_the_text_view_see_the_same_words(hidden):
    page = f"<p><b>bold</b> {hidden} <i>it</i></p>"
    assert fold.tokens_to_marked(reader.read(page).tokens).text == "".join(views.html(page).text.split())


MISMATCHED = "³/₄"


def _marked(html: str) -> fold.Marked:
    return fold.tokens_to_marked(chain.tokens_of_output(html))


def test_the_page_has_a_mismatched_token():
    toks = chain.tokens_of_output(f"<p>a {MISMATCHED} b</p>")
    i = next(i for i, t in enumerate(toks) if t.text == MISMATCHED)
    toks[i] = dataclasses.replace(toks[i], marks=toks[i].marks[:1])
    assert len(toks[i].text) != len(toks[i].marks)
    got = fold.tokens_to_marked(toks)
    assert len(got.text) == len(got.char_tok) == len(got.marks)


def test_mismatched_token_does_not_raise_and_streams_agree():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    assert len(got.text) == len(got.char_tok) == len(got.marks)


def test_italic_span_beside_mismatched_token_is_italic():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    at = got.text.index("limb")
    assert all("italic" in got.marks[k] for k in range(at, at + 4))


def test_plain_span_beside_mismatched_token_is_not_italic():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    at = got.text.index("of")
    assert all("italic" not in got.marks[k] for k in range(at, at + 2))


def test_a_fold_keeps_the_markup_of_the_words_it_did_not_touch():
    toks = reader.read("<p>ﬁ <b>X</b></p>").tokens
    x = next(t for t in toks if t.text == "X")
    assert "bold" in x.markup and x.end - x.start == 1
