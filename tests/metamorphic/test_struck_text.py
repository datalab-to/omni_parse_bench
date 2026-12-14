"""Relations of struck-through text (M265): it is optional in every text-family test, whatever the
length of the
struck run (M313, M570); a raised run is likewise optional at any length (M312, M322, M572)."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, TEXT, answer_page, every_real_test, passes, relation

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, table_cells, text_claims
from support.shard import pool_shard

STRIKES = ["<s>{}</s>", "<strike>{}</strike>", "<del>{}</del>"]
WORDS = st.lists(
    st.sampled_from(["total", "due", "Ann", "Lee", "40", "12.5", "USD", "by", "Monday", "kg"]),
    min_size=2,
    max_size=6,
)
JUNK = st.sampled_from(
    [
        "extra words",
        "40",
        "Ann Lee",
        "1 2",
        "x y9",
        "x y z",
        "a long crossed out correction of twenty-one letters",
    ]
)


def struck_at(words: list[str], at: int, junk: str, tag: str) -> str:
    words = list(words)
    words.insert(at, tag.format(junk))
    return " ".join(words)


@relation(
    HOLDS,
    domain="2-6 words, a struck run of 1-9 words (any length) at any place, 3 spellings, as a paragraph "
    "and a cell",
    pool=None,
)
@given(WORDS, JUNK, st.integers(0, 6), st.sampled_from(STRIKES))
def test_inserting_struck_text_anywhere_never_turns_a_text_pass_into_a_fail(words, junk, at, tag):
    """A text, order, repeat and table_cell test passes on a page after struck-through text of any
    length (the either-reading
    law: the page is read as printed and without its struck text; no word or character cap) is
    written at any place in it
    (`<s>`, `<strike>`, `<del>`), whenever it passed before; an absent test is the negation of present. [M265]
    Why it matters for a score: text a page crosses out is a correction, not content; a system that keeps it
    is not told it invented the words."""
    text = " ".join(words)
    at = min(at, len(words))
    page = struck_at(words, at, junk, tag)
    for html in (f"<p>{text}</p>", f"<table><tr><td>{text}</td></tr></table>"):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), html)
    for html in (f"<p>{page}</p>", f"<table><tr><td>{page}</td></tr></table>"):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), html), html
    assert passes(table_cells.TableCell(text, {}, 0), f"<table><tr><td>{page}</td></tr></table>"), page
    # the strike overlay spelling (U+0336 after each letter), in the plain `<p>text</p>` shape the
    # reader reads on a fast path
    drawn = "".join(c + "\u0336" for c in junk)
    drawn_page = " ".join(words[:at] + [drawn] + words[at:])
    assert passes(text_claims.Present(text_claims.Text(text, 0)), f"<p>{drawn_page}</p>"), drawn_page
    half = max(1, len(words) // 2)
    first, second = " ".join(words[:half]), " ".join(words[half:])
    if first != second:
        assert passes(
            text_claims.Order(first, second, 0),
            f"<p>{first}</p><p>{struck_at(words[half:], 0, junk, tag)}</p>",
        )
    absent = text_claims.Present(text_claims.Text("zz qq " + text, 0), absent=True)
    assert not passes(absent, f"<p>{tag.format('zz qq')} {text}</p>")  # absent is the negation of present
    if len(words) == 2:
        once = repeat.Repeat(text_claims.Text(text, 0), 1)
        assert passes(once, f"<p>{text}</p><p>{tag.format(text)}</p>")


TERMS = st.lists(
    st.sampled_from(["a", "b", "x_1", "y^2", "c", "n", "\\alpha", "k"]), min_size=2, max_size=4, unique=True
)


@relation(
    HOLDS,
    domain="2-6 words of 20 or more letters in all, a struck run of 1-9 words at any place or the text "
    "itself struck, 3 spellings, "
    "as a paragraph and a cell",
    pool=None,
)
@given(WORDS, JUNK, st.integers(0, 6), st.sampled_from(STRIKES))
def test_an_absent_text_is_found_in_either_reading_of_a_struck_page(words, junk, at, tag):
    """An `absent` test of a text fails on a page that holds the text in either reading: written
    outright, written
    with struck words anywhere in it (the reading without them holds the text), or written only
    struck (the struck text
    is on the page); and it holds on a page that holds the text in neither. [M660]
    Why it matters for a score: a forbidden reading a page prints, even crossed out, is printed:
    struck text is optional for a
    positive claim, never a way out of a forbidden one."""
    text = " ".join(words)
    gold = text_claims.Present(text_claims.Text("zz qq " + text, 0), absent=True)
    at = min(at, len(words))
    for html in (
        f"<p>zz qq {text}</p>",
        f"<p>zz qq {struck_at(words, at, junk, tag)}</p>",
        f"<p>{tag.format('zz qq ' + text)}</p>",
        f"<table><tr><td>{tag.format('zz qq ' + text)}</td></tr></table>",
    ):
        assert not passes(gold, html), html
    for html in (f"<p>{text}</p>", f"<p>{tag.format('other words')} {text}</p>", "<p>nothing of it</p>"):
        assert passes(gold, html), html


@relation(
    HOLDS,
    domain="2-4 terms of an equation, a struck term (with the operator beside it) inserted at any place, "
    "the whole equation struck, "
    "3 spellings of the strike",
    pool=None,
)
@given(TERMS, st.integers(0, 4), st.sampled_from(["<del>{}</del>", "<s>{}</s>", "<strike>{}</strike>"]))
def test_a_latex_claim_is_found_in_either_reading_of_a_struck_page(terms, at, tag):
    """An equation claim passes on a page that writes the equation with a struck term inside it (the
    page without the
    term holds the claim, and so does the page with it), and on a page that strikes the whole
    equation; another
    equation does not. [M661]
    Why it matters for a score: a crossed-out term in a formula is a correction, as it is in prose:
    the claim holds
    on the page as printed and on the page without it."""
    gold = "+".join(terms)
    at = min(at, len(terms) - 1)
    struck_in = (
        "+".join([*terms[: at + 1], tag.format("q"), *terms[at + 1 :]])
        if at < len(terms) - 1
        else "+".join(terms) + "+" + tag.format("q")
    )
    with_term = "+".join([*terms[: at + 1], "q", *terms[at + 1 :]])
    for html in (
        f"<p>${struck_in}$</p>",
        f"<p>$${struck_in}$$</p>",
        f"<p>{tag.format('$' + gold + '$')}</p>",
    ):
        assert text_claims.found(text_claims.Latex(gold), views.html(html))[0], html
    assert text_claims.found(text_claims.Latex(with_term), views.html(f"<p>${struck_in}$</p>"))[0], struck_in
    assert not text_claims.found(text_claims.Latex(gold + "+zq"), views.html(f"<p>${struck_in}$</p>"))[0], (
        struck_in
    )


@every_real_test(
    {"M265": "present tests"},
    note="every real text test also passes a page that writes its answer with struck words",
)
def test_every_real_text_test_ignores_struck_words_around_its_answer():
    """Every real text test passes on its answer page with a struck run written before and after it, and an
    absent one still passes where its text is written only struck. [M265]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(TEXT):
        if not isinstance(t.params, text_claims.Present) or t.params.absent:
            continue
        page = answer_page(t.params)
        if re.search(r"<\s*(?:s|del|strike)\b", page):
            continue
        marked = f"<p><s>zz</s></p>{page}<p><del>qq 9</del></p>"
        if passes(t.params, page) and not passes(t.params, marked):
            bad.append(t.id)
    assert not bad, f"{len(bad)} tests fail with struck words around the answer: {bad[:6]}"


DRAWN = [
    '<input type="checkbox"/>',
    '<input type="checkbox" checked/>',
    '<img alt="mark">',
    "<checked></checked>",
    "<unchecked></unchecked>",
    "<math><mi>x</mi></math>",
]


@relation(
    HOLDS,
    domain="2-6 words, a struck run of one word and a box, image or formula at any place, 3 spellings, "
    "as a paragraph and a cell",
    pool=None,
)
@given(
    WORDS,
    st.sampled_from(["extra", "40", "Ann", "x9"]),
    st.integers(0, 6),
    st.sampled_from(STRIKES),
    st.sampled_from(DRAWN),
    st.booleans(),
)
def test_a_box_image_or_formula_inside_struck_text_is_dropped_with_it(words, junk, at, tag, drawn, first):
    """A struck run of any length (M313) that holds a checkbox, an input, an image or a formula is read like
    any struck run: a present test of the text around it passes whenever it passed without the run, and an
    absent test of the struck words fails, as it does for a run without the box (M265); scoring the page
    never raises. [M349]
    Why it matters for a score: a crossed-out form entry often holds a box; a page that writes one must be
    graded, not failed for a scorer error."""
    text = " ".join(words)
    at = min(at, len(words))
    inner = f"{drawn} {junk}" if first else f"{junk} {drawn}"
    page = struck_at(words, at, inner, tag)
    for html in (f"<p>{page}</p>", f"<table><tr><td>{page}</td></tr></table>", f"<ul><li>{page}</li></ul>"):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), html), html
        assert passes(table_cells.TableCell(text, {}, 0), f"<table><tr><td>{page}</td></tr></table>"), page
    absent = text_claims.Present(text_claims.Text("zz", 0), absent=True)
    assert not passes(
        absent, f"<p>{tag.format(drawn + ' zz')} {text}</p>"
    )  # absent is the negation of present


@every_real_test(
    {"M349": "present tests"},
    note="every real present test also passes a page that adds struck runs holding a box and an image",
)
def test_every_real_present_test_ignores_struck_boxes_around_its_answer():
    """Every real present test passes on its answer page with struck runs holding a checkbox and an image
    written before and after it, whenever it passed on the answer page. [M349]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(TEXT):
        if not isinstance(t.params, text_claims.Present) or t.params.absent:
            continue
        page = answer_page(t.params)
        if re.search(r"<\s*(?:s|del|strike)\b", page):
            continue
        marked = f'<p><del><input type="checkbox"/> zz</del></p>{page}<p><s>qq <img alt="mark"></s></p>'
        if passes(t.params, page) and not passes(t.params, marked):
            bad.append(t.id)
    assert not bad, f"{len(bad)} tests fail with struck boxes around the answer: {bad[:6]}"
