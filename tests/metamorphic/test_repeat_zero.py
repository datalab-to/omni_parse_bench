# ruff: noqa: E501
"""Relations of `repeat` at a count of 0: the content has no copy, whatever its length, and a checkbox is its glyph
(docs/scoring/repeat.md, "A count of 0")."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=8)
PAGE = st.lists(WORD, min_size=0, max_size=8)
BOX = st.sampled_from(["☐", "☒"])
INPUT = {"☐": "<input type='checkbox'>", "☒": "<input type='checkbox' checked>"}


def none(glyph: str, html: str) -> bool:
    """Whether `repeat` of `glyph` at count 0 passes on `html`."""
    return repeat.repeat(repeat.Repeat(text_claims.Text(glyph, 0), 0), views.html(html))[0]


def page(words, at=None, mark="") -> str:
    parts = [f"<p>{w}</p>" for w in words]
    if at is not None:
        parts.insert(at % (len(parts) + 1), f"<p>{mark}</p>")
    return "".join(parts)


@relation(HOLDS, domain="random pages of 0 to 8 words in paragraphs x a checked or unchecked glyph inserted as a "
                        "paragraph at any place, then removed")
@given(PAGE, BOX, st.integers(0, 20))
def test_a_box_added_flips_a_count_of_zero_and_removing_it_flips_back(words, glyph, at):
    """A page with no copy of a box glyph passes `repeat` at a count of 0 for it; inserting one copy fails it, and
    removing that copy passes it again. [M423]
    Why it matters for a score: "this page has no checkboxes" is a test a system fails by inventing one, and
    passes again by dropping it, however short the glyph is."""
    base = page(words)
    assert none(glyph, base)
    assert not none(glyph, page(words, at, glyph))
    assert none(glyph, page(words, at, glyph).replace(f"<p>{glyph}</p>", ""))


@relation(HOLDS, domain="random pages of 0 to 8 words x a checked or unchecked box written as the glyph, as an "
                        "input, and as a <checkbox> inside text, at any place")
@given(PAGE, BOX, st.integers(0, 20), st.sampled_from(["p", "inline"]))
def test_an_input_checkbox_counts_as_its_glyph(words, glyph, at, how):
    """On any page, `<input type=checkbox>` (checked or not) gives the same verdict at a count of 0 as the glyph
    it folds to: ☐ for an unchecked box, ☒ for a checked one; a box of the other kind is no copy. [M424]
    Why it matters for a score: a system may draw a box as a glyph or as an input, and a page without
    checkboxes cannot be passed by one and failed by the other."""
    other = "☒" if glyph == "☐" else "☐"
    wrap = (lambda x: f"<p>{x}</p>") if how == "p" else (lambda x: f"<p>label {x} text</p>")
    for box in (glyph, INPUT[glyph]):
        got = none(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(box))
        assert not got
    assert none(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(INPUT[other]))
    assert none(glyph, "".join(f"<p>{w}</p>" for w in words) + wrap(other))
    assert none(glyph, "".join(f"<p>{w}</p>" for w in words)) is True


@relation(HOLDS, domain="random pages of 1 to 8 words x any one of them as the content, of any length (one letter "
                        "to a whole word), at a count of 0 on the page with and without it")
@given(st.lists(WORD, min_size=1, max_size=8, unique=True), st.data())
def test_a_count_of_zero_has_no_minimum_length(words, data):
    """For content of any length, `repeat` at a count of 0 passes a page that does not hold it and fails a page
    that holds it as a word; the count of the same content at 1 gives the opposite verdict. [M425]
    Why it matters for a score: an absence test is not limited to long strings, as `present` with `absent` is."""
    w = data.draw(st.sampled_from(words))
    others = [x for x in words if x != w]
    absent = "".join(f"<p>{x}</p>" for x in others if w not in x and x not in w)

    def verdict(html, n):
        return repeat.repeat(repeat.Repeat(text_claims.Text(w, 0), n), views.html(html))[0]

    assert verdict(absent, 0) and not verdict(absent, 1)
    held = absent + f"<p>{w}</p>"
    assert not verdict(held, 0) and verdict(held, 1)
