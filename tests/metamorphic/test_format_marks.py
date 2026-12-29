"""Format-mark laws (`format.md`): bold, italic, underline, strikethrough, sup/sub, code,
WHATWG equivalence, and reader parity with `present`."""

import re
import string

from hypothesis import assume, example, given
from hypothesis import strategies as st
from support import schema_form
from support.answers import answer, fixture_tests
from support.strategies import MARK, WORD
from support.witness import witness_check
from support.work_lines import assert_linear_work

from metamorphic.common import (
    CELL,
    ORDER,
    REPEAT,
    TEXT,
    escaped,
    is_exact,
    passes,
    pool_shard,
)
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import classes, fold, reader, views
from omni_parse_bench.scorers.unit_tests import format_marks as layout_format
from omni_parse_bench.scorers.unit_tests import runners, schema, table_cells

KINDS = classes.FORMAT_MARK_KINDS
# The elements and styles that make each mark, as the page writes them
SPELLINGS = {
    "bold": [
        "<b>{}</b>",
        "<strong>{}</strong>",
        '<span style="font-weight:bold">{}</span>',
        '<span style="font-weight: 700">{}</span>',
    ],
    "italic": ["<i>{}</i>", "<em>{}</em>", '<span style="font-style:italic">{}</span>'],
    "underline": ["<u>{}</u>", '<span style="text-decoration:underline">{}</span>'],
    "strike": [
        "<s>{}</s>",
        "<strike>{}</strike>",
        "<del>{}</del>",
        '<span style="text-decoration: line-through">{}</span>',
    ],
    "sup": ["<sup>{}</sup>", '<span style="vertical-align:super">{}</span>'],
    "sub": ["<sub>{}</sub>", '<span style="vertical-align:sub">{}</span>'],
    "inserted": ["<ins>{}</ins>"],
    "code": ["<code>{}</code>", "<pre>{}</pre>"],
}
N_SPELLINGS = sum(len(v) for v in SPELLINGS.values())
KIND = st.sampled_from(KINDS)
LETTERS = st.text(string.ascii_lowercase, min_size=3, max_size=7)
# Distinct words, so a context never occurs twice by chance: before, span and after
PHRASE = st.lists(LETTERS, min_size=3, max_size=9, unique=True).flatmap(
    lambda ws: (
        st.tuples(st.integers(1, len(ws) - 2), st.integers(1, 3))
        .map(
            lambda ij: (
                " ".join(ws[: ij[0]]) + " ",
                " ".join(ws[ij[0] : ij[0] + ij[1]]),
                " " + " ".join(ws[ij[0] + ij[1] :]),
            )
        )
        .filter(lambda t: t[2].strip())
    )
)


def fmt(before: str, span: str, after: str, kind: str | None = None, absent: str | None = None):
    """A format test: `kind` on the span (positive), or `absent` on it (negative)."""
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def elsewhere(kind: str) -> str:
    """A paragraph with a mark of another kind: a page that has some mark, which a negative test needs."""
    tag = "b" if kind != "bold" else "i"
    # Note: digits, which no phrase has, so the text after a context never completes one a character
    # short of it
    return f"<p><{tag}>9999</{tag}></p>"


def page(before: str, span: str, after: str, wrap: str = "{}") -> str:
    return f"<p>{escaped(before)}{wrap.format(escaped(span))}{escaped(after)}</p>"


@given(PHRASE, KIND)
@example(("the ", "total", " due"), "bold")
def test_removing_the_mark_from_the_span_fails_a_positive_test_and_passes_a_negative_one(phrase, kind):
    """A positive format test passes on a page that marks its span and fails on the same words unmarked; a
    negative one (the span carries none of the listed marks) does the opposite.
    Why it matters for a score: a system that drops the marks of a page is told so, and one that
    keeps them is not
    penalized for the plain words around them."""
    # Given a phrase with its span marked in one of the 6 ways a page can mark text
    before, span, after = phrase
    marked, plain = page(*phrase, SPELLINGS[kind][0]), page(*phrase) + elsewhere(kind)
    # When the positive and the negative test run on the marked page and on the plain one (with a
    # mark elsewhere)
    # Then the positive passes only on the marked page and the negative only on the plain one
    assert passes(fmt(*phrase, kind=kind), marked) and not passes(fmt(*phrase, kind=kind), plain)
    assert passes(fmt(*phrase, absent=kind), plain) and not passes(fmt(*phrase, absent=kind), marked)


@given(PHRASE, st.sampled_from([(k, s) for k, ss in SPELLINGS.items() for s in ss]))
def test_every_element_and_style_that_marks_text_gives_the_same_verdict(phrase, kind_and_spelling):
    """`<b>`, `<strong>` and `font-weight: bold` or 700 are one mark; so are `<i>`, `<em>` and `font-style:
    italic`; `<s>`, `<strike>`, `<del>` and `line-through`; `<u>` and `underline`; `<sup>` and
    `vertical-align: super`; `<sub>` and `sub`; `<ins>` is `inserted` only (decoupled from `underline`).
    A test for the mark passes on each spelling.
    Why it matters for a score: a system is not asked to guess which element the gold's author had in mind."""
    # Given a phrase marked with one spelling of a mark; When its positive test runs; Then it passes
    kind, spelling = kind_and_spelling
    assert passes(fmt(*phrase, kind=kind), page(*phrase, spelling))


@given(
    PHRASE,
    st.sampled_from(
        [
            ("bold", "**{}**", "<strong>{}</strong>"),
            ("italic", "*{}*", "<em>{}</em>"),
            ("strike", "~~{}~~", "<del>{}</del>"),
        ]
    ),
)
def test_markdown_and_html_give_the_same_format_verdicts(phrase, spelling):
    """A phrase with its span in `**bold**`, `*italic*` or `~~strikethrough~~`, turned to HTML by the markdown
    converter, gets the same verdicts, positive and negative, as the same phrase in `<strong>`,
    `<em>` or `<del>`.
    Markdown text without the markers gets the verdict of the plain page.
    Why it matters for a score: a system that answers in markdown is graded like one
    that answers in HTML."""
    # Given the phrase as markdown and as HTML; When the tests run on both; Then they agree
    kind, md_mark, html_mark = spelling
    before, span, after = phrase
    md = markdown.to_html(f"{before}{md_mark.format(span)}{after}")
    html = page(*phrase, html_mark)
    plain_md = markdown.to_html(f"{before}{span}{after}")
    for p in (fmt(*phrase, kind=kind), fmt(*phrase, absent=kind)):
        with witness_check(locals()):
            assert passes(p, md) == passes(p, html)
        with witness_check(locals()):
            assert passes(p, plain_md) == passes(p, page(*phrase))
    assert passes(fmt(*phrase, kind=kind), md)


@given(PHRASE, KIND)
def test_marking_the_whole_page_fails_a_positive_test_and_a_negative_one(phrase, kind):
    """A positive test fails on a page that marks its span and every word around it, since the mark
    is not the span's;
    a negative test fails there too, since the span carries the mark.
    Why it matters for a score: a system cannot pass every mark test by marking everything."""
    # Given the whole paragraph marked; When the positive and the negative test run; Then both fail
    html = f"<p>{SPELLINGS[kind][0].format(escaped(''.join(phrase)))}</p>"
    assert not passes(fmt(*phrase, kind=kind), html) and not passes(fmt(*phrase, absent=kind), html)


@given(PHRASE, KIND, st.lists(st.lists(st.one_of(WORD, MARK), max_size=6).map(" ".join), max_size=3), KIND)
def test_marks_elsewhere_and_other_marks_on_the_span_change_no_format_verdict(phrase, kind, others, other):
    """Paragraphs around the answer, each wholly in some mark, and a different mark on the span,
    change no verdict:
    a positive test still passes, a negative one for another mark still passes.
    Why it matters for a score: the verdict depends on the span and the words next to it, not the
    rest of the page."""
    # Given the answer for a positive and a negative test, with marked paragraphs around it
    assume(other != kind)
    around = "".join(
        f"<p>{SPELLINGS[kind][0].format(escaped(x))}{SPELLINGS[other][0].format(escaped(x))}</p>"
        for x in others
    )
    html = around + page(*phrase, SPELLINGS[other][0].format(SPELLINGS[kind][0])) + around
    # When the tests run; Then the positive passes (the span carries both) and a negative for a
    # third mark passes
    assert passes(fmt(*phrase, kind=kind), html) and passes(fmt(*phrase, kind=other), html)
    third = next(k for k in KINDS if k not in (kind, other))
    assert passes(fmt(*phrase, absent=third), html)


@given(PHRASE, KIND, st.sampled_from(["split", "spaced", "nested-out", "nested-in", "paragraphs"]))
def test_a_run_of_a_mark_is_one_run_however_the_page_splits_or_nests_it(phrase, kind, how):
    """A span of several words marked as adjacent runs (`<b>a</b><b>b</b>`), as runs with a space
    between, with
    the tags nested in either order, or across a paragraph break, is one run: its positive test passes, and a
    span marked only in its first half fails.
    Why it matters for a score: one system writes a mark per word, another per line; the page
    looks the same."""
    before, span, after = phrase
    assume(len(span.split()) > 1)
    words = [escaped(w) for w in span.split()]
    wrap = SPELLINGS[kind][0].format
    other = SPELLINGS["bold" if kind != "bold" else "italic"][0].format
    inner = {
        "split": "".join(wrap(w + " ") for w in words[:-1]) + wrap(words[-1]),
        "spaced": " ".join(wrap(w) for w in words),
        "nested-out": wrap(other(" ".join(words))),
        "nested-in": other(wrap(" ".join(words))),
        "paragraphs": "</p><p>".join(wrap(w) for w in words),
    }[how]
    html = f"<p>{escaped(before)}{inner}{escaped(after)}</p>"
    assert passes(fmt(*phrase, kind=kind), html), html
    half = f"<p>{escaped(before)}{wrap(words[0])} {' '.join(words[1:])}{escaped(after)}</p>"
    assert not passes(fmt(*phrase, kind=kind), half), half


@given(
    PHRASE, KIND, st.sampled_from(["upper", "nbsp", "newlines", "entities", "curly", "dashes", "fullwidth"])
)
def test_the_page_in_another_case_spacing_or_typography_gives_the_same_format_verdict(phrase, kind, change):
    """A marked page folds the way a text test's page does (case, white space, entities, dashes, quotes, the
    fullwidth compatibility forms), and the marks of its characters stay where they were: the
    verdict is the same.
    Why it matters for a score: the words are compared as the other tests compare them, so a format
    test fails for the
    mark, not for the typography."""
    before, span, after = phrase
    # Given a span with a hyphen and an apostrophe, written in the page in one of 7 variants
    span = span.replace(" ", "-", 1) if " " in span else span + "'s"
    ph = (before, span, after)
    variants = {
        "upper": lambda s: s.upper(),
        "nbsp": lambda s: s.replace(" ", " "),
        "newlines": lambda s: s.replace(" ", "\n"),
        "entities": lambda s: s.replace(" ", "&#32;"),
        "curly": lambda s: s.replace("'", "’"),
        "dashes": lambda s: s.replace("-", "–"),
        "fullwidth": lambda s: "".join(chr(ord(c) + 0xFEE0) if c.isascii() and c.isalpha() else c for c in s),
    }
    html = (
        "<p>"
        + variants[change](escaped(before))
        + SPELLINGS[kind][0].format(variants[change](escaped(span)))
        + variants[change](escaped(after))
        + "</p>"
    )
    assert passes(fmt(*ph, kind=kind), html) and not passes(fmt(*ph, absent=kind), html), html


def test_a_letter_and_its_combining_accent_in_one_marked_run_fold_together():
    """A page that marks a base letter together with its combining accent (`<b>cafe\u0301</b>`) is read as the
    accented letter marked: the run is folded as a whole.
    Why it matters for a score: the accent belongs to its letter. A mark boundary between the letter
    and its accent
    is the documented limit (documented limit): each run is folded on
    its own, so the
    form is read as written."""
    # Given the span 'café' written as 'cafe' and a combining acute inside the one marked run
    assert passes(fmt("the ", "café", " near", kind="bold"), "<p>the <b>cafe\u0301</b> near</p>")
    # And the precomposed letter in the run, and the whole span unmarked beside a marked word
    assert passes(fmt("the ", "café", " near", kind="bold"), "<p>the <b>caf\u00e9</b> near</p>")
    # An element boundary between the base letter and its combining accent never separates them (A2)
    assert passes(fmt("the ", "café", " near", kind="bold"), "<p>the <b>cafe</b>\u0301 near</p>")
    # Converse: an accent on a different letter fails
    assert not passes(fmt("the ", "café", " near", kind="bold"), "<p>the <b>ca\u0301fe</b> near</p>")


@given(PHRASE, KIND, st.sampled_from(["wrong", "missing", "added"]), st.booleans(), st.data())
def test_a_context_with_a_wrong_missing_or_added_character_is_not_found(
    phrase, kind, change, in_before, data
):
    """A format test has no edit budget: a page whose context has one character wrong, missing or
    added does not hold
    the context, so a positive test and a negative one both fail, with the page otherwise right.
    Why it matters for a score: the context is what anchors the span, and a context that is not as
    the gold has it is
    not a place to read a mark from; a misread word is the text tests' business."""
    # Given a page whose words before (or after) the span have one letter changed, and a mark elsewhere
    before, span, after = phrase
    part = before if in_before else after
    # Note: a character added before the context's first character is outside it, so the context is
    # still there
    spots = [i for i, c in enumerate(part) if c.isalpha() and (change != "added" or not in_before or i > 0)]
    assume(spots)
    i = data.draw(st.sampled_from(spots))
    edited = part[:i] + {"wrong": "0", "missing": "", "added": "0" + part[i]}[change] + part[i + 1 :]
    html = page(edited if in_before else before, span, after if in_before else edited, SPELLINGS[kind][0])
    html += elsewhere(kind)
    # When the positive and the negative test run; Then neither finds its context
    assert not passes(fmt(before, span, after, kind=kind), html), html
    assert not passes(fmt(before, span, after, absent=kind), html), html


@given(
    PHRASE,
    KIND,
    st.sampled_from([("<math>{}</math>", True), ("<script>{}</script>", False), ("<!--{}-->", False)]),
)
def test_a_mark_inside_maths_a_script_or_a_comment_is_not_a_mark(phrase, kind, region):
    """A page that marks the span only inside `<math>` fails the positive test and passes the
    negative one (the
    text is there, without a mark); inside a `<script>` or a comment the text is not on the page at
    all, so both
    fail.
    Why it matters for a score: maths is graded by its own tests, and a hidden script is not on the page."""
    # Given the span marked inside one of the places, and a mark elsewhere on the page; When the tests run
    region, shown = region
    before, span, after = phrase
    if region.startswith("<math>"):
        # (maths draws no blank: `<math>aab aac</math>` reads `aabaac`, whatever ran before it, so the
        # phrase the test asks for is written without the blank, as the maths draws it)
        phrase, span = (before, span.replace(" ", ""), after), span.replace(" ", "")
    inner = region.format(SPELLINGS[kind][0].format(escaped(span)))
    html = f"<p>{escaped(before)}{inner}{escaped(after)}</p>" + elsewhere(kind)
    # WHATWG HTML5 §13.2.6.5 (reader.md "One parser"): HTML formatting tags (`b`, `i`, `u`, `s`, `sup`,
    # `sub`, `code`) break out of `<math>` foreign content into the HTML body; `<ins>` stays inside `<math>`
    # (inert, no mark); `<script>` and comments are hidden.
    breakout = shown and kind != "inserted"
    assert passes(fmt(*phrase, kind=kind), html) == breakout
    assert passes(fmt(*phrase, absent=kind), html) == (shown and not breakout)


@given(PHRASE, KIND, st.sampled_from(["<code>{}</code>", "<pre>{}</pre>", "<kbd>{}</kbd>"]))
def test_code_and_preformatted_text_carry_marks_like_any_other_text(phrase, kind, region):
    """A page that marks the span inside `<code>`, `<pre>` or `<kbd>` passes the positive test: the
    text is read
    and carries the mark that is drawn on it.
    Why it matters for a score: code in a document is bolded and italicized as any text is."""
    # Given the span marked inside code; When the positive test runs; Then it passes
    before, span, after = phrase
    html = (
        f"<p>{escaped(before)}{region.format(SPELLINGS[kind][0].format(escaped(span)))}{escaped(after)}</p>"
    )
    assert passes(fmt(*phrase, kind=kind), html)


@given(
    st.sampled_from(
        [
            ("x", "2", "<p>x$^{2}$ and more</p>", "sup"),
            ("h", "2", "<p>h$_2$o and more</p>", "sub"),
            ("the ", "total", "<p>the **total** due</p>", "bold"),
            ("the ", "total", "<p>the <mark>total</mark> due</p>", "bold"),
            ("the ", "total", "<p>the <a href='#'>total</a> due</p>", "underline"),
            ("the ", "total", "<table><tr><th>the total</th></tr></table>", "bold"),
            ("the ", "total", "<h2>the total</h2>", "bold"),
        ]
    )
)
def test_latex_raw_markdown_and_other_elements_are_not_marks(case):
    """`$x^{2}$` (here with the wrong context), `**x**` written in an HTML output, `<mark>`, `<a>`,
    a heading and a table
    heading make no mark: their positive format test fails.
    Why it matters for a score: a mark is a markup mark; maths is graded by its own tests and a
    heading is a layout."""
    # Given a page that looks marked but carries no mark; When the positive test runs; Then it fails
    # Note: a Unicode script glyph is no longer here: one form, glyph = <sup> = math script
    before, span, html, kind = case
    after = " more" if "more" in html else " due" if "due" in html else ""
    assert not passes(fmt(before, span, after, kind=kind), html), html


@given(
    PHRASE,
    st.sampled_from(
        [
            ("bold", "b", "font-weight:normal", True),
            ("italic", "i", "font-style:normal", True),
            ("underline", "u", "text-decoration:none", False),
            ("sup", "sup", "vertical-align:baseline", False),
        ]
    ),
)
def test_a_style_takes_bold_or_italic_off_the_text_but_not_an_underline_or_a_script(phrase, spelling):
    """A span inside `<b>` or `<i>` with `font-weight: normal` or `font-style: normal` carries no
    mark, and the words
    around it, in the element, do; inside `<u>` or `<sup>`, `text-decoration: none` and
    `vertical-align: baseline`
    change nothing, as in a browser, so the span stays underlined or superscript.
    Why it matters for a score: the page's look is what the mark tests ask about, not its element names."""
    # Given a run in the element, with its span in a span that has the style
    kind, tag, style, cancels = spelling
    before, span, after = phrase
    html = (
        f'<p><{tag}>{escaped(before)}<span style="{style}">{escaped(span)}</span>{escaped(after)}</{tag}></p>'
    )
    if cancels:
        assert not passes(fmt(*phrase, kind=kind), html) and passes(fmt(*phrase, absent=kind), html)
    else:
        only = f'<p><{tag}><span style="{style}">{escaped(span)}</span></{tag}></p>'
        assert passes(layout_format.Format(None, span, None, 0, (kind,), ()), only)


@given(PHRASE, KIND)
def test_a_context_found_twice_passes_a_positive_test_if_either_place_does_and_a_negative_if_neither_does(
    phrase, kind
):
    """When the page holds the context twice, a positive format test passes if either place carries
    the mark on the
    span (and nothing around it), and a negative one passes only when neither does.
    Why it matters for a score: a repeated phrase is judged by where it is marked, and no test
    passes on a single
    unmarked copy while another is marked, or the reverse."""
    # Given a page with the phrase plain, then marked, and the two orders
    plain, marked = page(*phrase), page(*phrase, SPELLINGS[kind][0])
    # When the tests run on the pair; Then the positive passes on either order, the negative on neither
    for html in (plain + marked, marked + plain):
        with witness_check(locals()):
            assert passes(fmt(*phrase, kind=kind), html) and not passes(fmt(*phrase, absent=kind), html)
    assert passes(fmt(*phrase, absent=kind), plain + plain + elsewhere(kind))


def test_a_format_tests_own_answer_passes_and_its_plain_page_fails_only_a_positive_one():
    """A format test's own answer passes it; the same words unmarked fail a positive test and pass a
    negative one (it needs no mark on the page); an empty page passes none.
    Why it matters for a score: the two sides of every format test are checked, not only its own answer."""
    # Note: the fixtures, always: the published dataset holds no format test
    formats = [t for t in fixture_tests() if isinstance(t.params, layout_format.Format)]
    assert formats, "no format tests: check tests/data/fixtures/invariants/"
    for t in formats:
        p = t.params
        own = answer(t)["html"]
        plain = f"<p>{escaped((p.before or '') + p.span + (p.after or ''))}</p>"
        with witness_check(locals()):
            assert passes(p, own) and not passes(p, ""), t.id
        with witness_check(locals()):
            assert passes(p, plain + elsewhere("sub")) == bool(p.absent), t.id
        with witness_check(locals()):
            assert passes(p, plain) == bool(p.absent), t.id  # no mark needed for a negative test (laws.md 7b)


@given(st.text(alphabet="<>/&;=\"' !-abisupbdlm\n", max_size=60), PHRASE, KIND)
def test_no_output_makes_the_format_reader_raise_or_a_format_test_error(soup, phrase, kind):
    """Any string, however broken its tags, is read and graded: a verdict, never an error.
    Why it matters for a score: one odd page must not stop a run."""
    # Given an arbitrary string as the output; When positive and negative tests run on it; Then each
    # gives a verdict
    for p in (fmt(*phrase, kind=kind), fmt(*phrase, absent=kind)):
        with witness_check(locals()):
            assert passes(p, soup) in (True, False)




def _lines(x: str) -> str:
    """A string as a paragraph holds it: a line break of the claim is written `<br>`."""
    return escaped(x).replace("\n", "<br>")


def _tree(depth: int):
    """A word, or an element (a mark element, a plain `span`, a style that makes or cancels a
    mark) of trees."""
    word = LETTERS.map(lambda w: ("w", w))
    if depth == 0:
        return word
    inner = st.deferred(lambda: _tree(depth - 1))
    elements = st.sampled_from(
        [(f.split(">")[0][1:].split(" ")[0], f) for fs in SPELLINGS.values() for f in fs]
        + [
            ("span", '<span style="font-weight:normal">{}</span>'),
            ("span", '<span style="font-style:normal">{}</span>'),
            ("span", "<span>{}</span>"),
        ]
    )
    return st.one_of(word, st.tuples(st.just("e"), elements, st.lists(inner, min_size=1, max_size=3)))


def _expected(tree, above=frozenset()):
    """The (word, marks) pairs of a tree, from its elements alone: the model the reader is checked against."""
    if tree[0] == "w":
        return [(tree[1], above)]
    (_, spelling), children = tree[1], tree[2]
    here = set(above)
    for kind, forms in SPELLINGS.items():
        if spelling in forms:
            here.add(kind)
    for style, kind in (("font-weight:normal", "bold"), ("font-style:normal", "italic")):
        if style in spelling:
            here.discard(kind)
    # Note: a script style replaces the other script, as in a browser
    if "vertical-align:super" in spelling:
        here.discard("sub")
    if "vertical-align:sub" in spelling:
        here.discard("sup")
    return [x for c in children for x in _expected(c, frozenset(here))]


def _html(tree) -> str:
    if tree[0] == "w":
        return tree[1] + " "
    return tree[1][1].format("".join(_html(c) for c in tree[2]))


def _expected_et(el, above=frozenset()):
    """The (word, marks) pairs read directly from a WHATWG html5lib tree (independent of `marks.read`)."""
    out = []
    here = set(above)
    tag = el.tag
    style = el.attrib.get("style", "")
    for kind, forms in SPELLINGS.items():
        for f in forms:
            ftag = f.split(">")[0][1:].split(" ")[0]
            if ftag == tag and ((not style and "style=" not in f) or (style and f'style="{style}"' in f)):
                here.add(kind)
    if "font-weight:normal" in style:
        here.discard("bold")
    if "font-style:normal" in style:
        here.discard("italic")
    if "vertical-align:super" in style:
        here.discard("sub")
    if "vertical-align:sub" in style:
        here.discard("sup")
    cur = frozenset(here)
    if el.text:
        for w in el.text.split():
            out.append((w, cur))
    for c in el:
        out.extend(_expected_et(c, cur))
        if c.tail:
            for w in c.tail.split():
                out.append((w, cur))
    return out


@given(st.lists(_tree(3), min_size=1, max_size=4))
def test_each_character_carries_the_marks_of_the_elements_around_it_and_no_others(trees):
    """On a page built from nested mark elements, plain spans and styles that cancel a mark, every
    character of
    every word carries exactly the marks the elements and styles around it make, read from the WHATWG tree
    itself and not from the reader (reader.md "One parser", WHATWG HTML5 §13.2.6.4.7: `<pre>` closes
    `<p>`).
    Why it matters for a score: the reader is checked against a model of what a page's markup means, not only
    against the cases the other relations draw."""
    import html5lib

    # Given a page built from a tree; When it is read; Then each word's characters carry the WHATWG
    # tree's marks
    html = "<p>" + "".join(_html(t) for t in trees) + "</p>"
    body = html5lib.parse(html, treebuilder="etree", namespaceHTMLElements=False, scripting=True).find("body")
    words = _expected_et(body)
    read = fold.tokens_to_marked(reader.read(html).tokens)
    at = 0
    for word, expected in words:
        for i in range(at, at + len(word)):
            with witness_check(locals()):
                assert read.marks[i] == expected, (html, word, set(read.marks[i]), set(expected))
        at += len(word)
    assert at == len(read.text)


@given(
    st.sampled_from(
        [
            lambda k: "<b>x" * (20000 // k) + "</i>" * (20000 // k),
            lambda k: "<i><b>x</i>" * (8000 // k),
            lambda k: "<b>" * (30000 // k) + "x",
        ]
    )
)
def test_a_page_of_tens_of_thousands_of_unclosed_or_crossed_tags_is_read_in_bounded_work(make_page):
    """A page of tens of thousands of start tags that are never closed, are closed by the wrong end
    tag or nest
    thirty thousand deep is read in under five seconds, and its format tests give a verdict.
    Why it matters for a score: one broken output must not hold up a run (the first reader took 43 seconds on
    the first of these)."""

    # Given the page; When a format test reads it; Then a verdict comes within bounded work: the page
    # is degenerate
    # (the guard names the cap before any reader runs: 20,000 unclosed formatting elements, 30,000
    # deep) or it is read
    from omni_parse_bench.scorers.unit_tests import degenerate

    def verdict(html):
        if degenerate.check(html) is None:
            assert passes(fmt("", "x", "", kind="bold"), html) in (True, False)

    # Split into the two regimes of the cap law so neither fit straddles MAX_UNCLOSED:
    # (a) Over the cap (guard regime): every size is rejected before any reader runs (~4 to 8 lines/char;
    #     11 allowed).
    over_pages = {len(make_page(k)): make_page(k) for k in (3, 2, 1)}
    for p in over_pages.values():
        assert degenerate.check(p) is not None
    assert_linear_work(lambda n: lambda: verdict(over_pages[n]), sizes=sorted(over_pages), per_unit=11)
    # (b) Under the cap (reader regime): every size runs the full reader + format check linearly
    #     (measured up to ~261 lines/char on '<b>x' * 1000 + '</i>' * 1000 with stray end tags stripped;
    #     400 allowed).
    under_pages = {len(make_page(k)): make_page(k) for k in (80, 40, 20)}
    for p in under_pages.values():
        assert degenerate.check(p) is None
    assert_linear_work(
        lambda n: lambda: verdict(under_pages[n]),
        sizes=sorted(under_pages),
        per_unit=400,
        ratio=1.4,
    )
    html = make_page(1)
    verdict(html)  # the page whole answers, for the same guard


@given(LETTERS, st.integers(2, 4), KIND)
@example("vrbg", 3, "bold")
def test_a_span_whose_letters_repeat_the_end_of_the_context_before_it_is_found_where_it_sits(
    word, repeats, kind
):
    """A span of one letter repeated (`ggg`) after a context word ending in that letter (`vrbg`) is
    found where the page
    puts it, and its mark is read there, not on the letters before it.
    Why it matters for a score: the span sits one character from where a search for its letters
    alone would find it,
    and a verdict must not depend on which of the two is looked at."""
    # Given a context word ending in the span's letter, and the span marked
    span = word[-1] * repeats
    before, after = f"{word} ", " tail words"
    html = f"<p>{before}{SPELLINGS[kind][0].format(span)}{after}</p>"
    # When the positive test runs; Then it passes
    assert passes(fmt(before, span, after, kind=kind), html), html


@given(PHRASE, KIND)
def test_a_negative_test_needs_no_mark_anywhere_on_the_page(phrase, kind):
    """A negative format test passes on an output that has no mark on any of its text, and on the same
    words with a mark of another kind somewhere else on the page, or with an element that marks no
    text (empty, whitespace only, or an icon); a positive test is not changed by it.
    Why it matters for a score: a negative claim is a claim about the span only (laws.md section 7b):
    a page with no marks at all shows the span carries none."""
    # Given the plain page, and the plain page with a mark elsewhere
    plain = page(*phrase)
    # When a negative and a positive test run on both; Then the negative passes on every one
    assert passes(fmt(*phrase, absent=kind), plain)
    assert passes(fmt(*phrase, absent=kind), plain + elsewhere(kind))
    for empty in ("<b></b>", "<i> </i>", "<i class=fa></i>", "<p><u><span></span></u></p>"):
        with witness_check(locals()):
            assert passes(fmt(*phrase, absent=kind), plain + empty), empty
    assert not passes(fmt(*phrase, kind=kind), plain) and not passes(
        fmt(*phrase, kind=kind), plain + elsewhere(kind)
    )




@given(
    PHRASE,
    KIND,
    st.sampled_from(
        [
            "<html><head>",
            "<html><head><title>t",
            "<title>t<body>",
            "<head>intro ",
            "<head><meta><div>",
            "<head><noscript>n</noscript> ",
        ]
    ),
)
def test_an_unclosed_head_or_title_does_not_hide_the_page_from_the_format_reader(phrase, kind, start):
    """A page whose `<head>` or `<title>` is never closed is read as the text test reads it: nothing
    is hidden,
    so its text is read and its marks are there.
    Why it matters for a score: one odd page must not turn every format test on it into a failure
    while the other
    tests of the page pass."""
    # Given the answer after an unclosed head; When the positive format test and a text test run
    before, span, after = phrase
    html = start + page(*phrase, SPELLINGS[kind][0])
    # Then both pass
    assert passes(fmt(*phrase, kind=kind), html), html
    assert passes(schema.Present(schema.Text(f"{before}{span}{after}".strip(), 0)), html), html


@given(
    PHRASE,
    st.sampled_from(
        [("<b><i>", "</b>", "</i>", "italic", "bold"), ("<i><b>", "</i>", "</b>", "bold", "italic")]
    ),
)
def test_a_mark_that_an_end_tag_crosses_goes_on_after_it(phrase, crossed):
    """In `<b><i>a</b> b</i>` the first word is bold and italic and the second only italic, as a
    browser draws it:
    the italic that the end tag of the bold crossed goes on after it.
    Why it matters for a score: untidy tags are common in model output, and the page looks the
    same either way."""
    # Given two words, the first inside both marks and the second inside only the one that closes last
    before, span, after = phrase
    open_, first_end, second_end, kept, dropped = crossed
    assume(len(span.split()) == 1)
    html = f"<p>{escaped(before)}{open_}x{first_end} {escaped(span)}{second_end}{escaped(after)}</p>"
    # When the second word is tested for the mark that goes on, and for the one that ended
    # Then it has the first and not the second
    assert passes(layout_format.Format(None, span, None, 0, (kept,), ()), html), html
    assert passes(fmt(before + "x ", span, after, absent=dropped), html), html
    assert not passes(layout_format.Format(None, span, None, 0, (dropped,), ()), html), html


@given(PHRASE, KIND, st.sampled_from([",", ".", ":", ";", ")", "?"]), st.booleans())
def test_a_mark_that_takes_in_or_leaves_out_the_punctuation_next_to_the_span_is_the_same_mark(
    phrase, kind, punct, inside
):
    """A span followed by a punctuation mark passes its positive test whether the page's mark covers
    the punctuation
    (`<b>total,</b>`) or stops before it (`<b>total</b>,`); only letters and digits are looked at,
    and the words
    around the span are the letter or digit on each side of it.
    Why it matters for a score: where a vendor ends a mark next to a comma is not a reading difference."""
    # Given the span followed by a punctuation mark in the context, the mark covering it or not
    before, span, after = phrase
    after = punct + after
    wrap = SPELLINGS[kind][0]
    html = (
        f"<p>{escaped(before)}{wrap.format(escaped(span + punct) if inside else escaped(span))}"
        f"{'' if inside else escaped(punct)}{escaped(after[1:])}</p>"
    )
    # When the positive test runs; Then it passes
    assert passes(fmt(before, span, after, kind=kind), html), html


@given(
    PHRASE,
    st.sampled_from(
        [
            ("underline", "u", "text-decoration:none"),
            ("strike", "s", "text-decoration:none"),
            ("sup", "sup", "vertical-align:baseline"),
            ("sub", "sub", "vertical-align:baseline"),
            ("bold", "b", "font: 12px serif"),
            ("italic", "i", "font: 12px serif"),
        ]
    ),
)
def test_an_elements_own_style_takes_off_its_own_default_mark_but_not_an_ancestors(phrase, element):
    """`<u>`, `<s>`, `<sup>` and `<sub>` with `text-decoration: none` or `vertical-align: baseline`,
    and `<b>` or `<i>`
    with a `font` shorthand that names no weight or style, carry no mark of their own; inside an
    ancestor that makes the
    same mark, the text keeps it.
    Why it matters for a score: the page's look is what the mark tests ask about; a style that makes
    the text plain
    makes it plain, and one that cannot undo an ancestor's underline does not."""
    # Given the element with the style around the span, alone and inside the ancestor that makes the same mark
    kind, tag, style = element
    before, span, after = phrase
    alone = (
        f'<p>{escaped(before)}<{tag} style="{style}">{escaped(span)}</{tag}>{escaped(after)}</p>'
        + elsewhere(kind)
    )
    # When the positive and the negative tests run; Then it has no mark of its own
    assert not passes(fmt(*phrase, kind=kind), alone) and passes(fmt(*phrase, absent=kind), alone)
    ancestor = SPELLINGS[kind][0].format(f'<{tag} style="{style}">{escaped(span)}</{tag}>')
    inside = f"<p>{escaped(before)}{ancestor}{escaped(after)}</p>"
    if kind in ("bold", "italic"):
        # Note: a style that makes the text plain takes the ancestor's bold or italic off too
        assert not passes(fmt(*phrase, kind=kind), inside)
    else:
        assert passes(fmt(*phrase, kind=kind), inside), inside


PIECES = [
    "<p>{w}</p>",
    "<b>{w}</b>",
    "<head>{w}</head>",
    "<head>{w}",
    "<title>{w}</title>",
    "<title>{w}",
    "<script>{w}</script>",
    "<style>{w}</style>",
    "<!--{w}-->",
    "<!DOCTYPE html>{w}",
    "<head><title>{w} <b>{w}</b></title></head>",
    "<i>{w}",
    "<script>{w}",
    "<!--{w}",
    "<!-- a -- {w} -->",
    "<![CDATA[{w}]]>",
    "<?xml {w}?>",
    "<!x {w}>",
    "</ 3 {w}",
    "<![if !IE]>{w}",
    "{w} a<b",
    "<p title='a<b'>{w}</p>",
    '<p title="a>b">{w}</p>',
    "<P>{w}</P><B>{w}</B>",
    "{w} a<b c&d &amp; e",
    "<p {w}",
    "<!>{w}",
    "<i><!--{w}</i>",
]


@given(st.lists(st.tuples(st.sampled_from(PIECES), LETTERS), min_size=1, max_size=6))
def test_the_format_reader_hides_what_the_text_view_hides_and_reads_what_it_reads(pieces):
    """On a page of paragraphs, marks, comments, a doctype and head, title, script and style
    elements, closed or
    not, the text the format reader finds is the text `views.html` shows, once folded: an element
    hidden when an end
    tag closes it, and read as text when none does.
    Why it matters for a score: the format and the text tests see the same page, so a test cannot
    fail on text the
    other tests never saw, or pass on text they ignore.
    Not in the domain, because the text view shows them and this reader does not: an image's alt text, `<ol>`
    numbering and a checkbox's mark."""
    # Given a page built from the pieces; When both the format reader and the chain reader read it
    # (reader.md "One parser", WHATWG HTML5); Then they find the same text
    html = "".join(piece.format(w=w) for piece, w in pieces)
    assert fold.tokens_to_marked(reader.read(html).tokens).text == fold.fold_chars(
        reader.read(html).text
    ), html


@given(PHRASE, KIND)
def test_marks_on_hidden_text_or_on_no_letter_leave_a_negative_test_passing(phrase, kind):
    """A page whose only marks are inside a closed `<head>`, `<title>` or `<script>`, or are on
    punctuation alone,
    has no marks: a negative test passes on it, as on any page without marks.
    Why it matters for a score: marks that no text shows do not turn a negative claim into a failure."""
    # Given the plain answer with a mark only where it does not count
    plain = page(*phrase)
    hidden = f"<head><title>The <b>Report</b></title></head>{plain}<script><b>x</b></script>"
    # When a negative test runs; Then it passes on each
    assert passes(fmt(*phrase, absent=kind), hidden)
    assert passes(fmt(*phrase, absent=kind), plain + "<b>.</b><i> — </i>")


# One form: a raised or lowered character is one form however it is written: glyph = <sup> = math script
# . Each spelling of a script, as a function of the base letter and the digits.
RAISED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
LOWERED = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
DIGITS = st.text("0123456789", min_size=1, max_size=3)


def written_forms(kind: str) -> list:
    """Every way to write `base` with `digits` raised (`sup`) or lowered (`sub`): the element, the
    glyphs, a glyph
    then the element, and maths in `$`, `\\(` and `<math>`."""
    mark, glyphs, op = ("sup", RAISED, "^") if kind == "sup" else ("sub", LOWERED, "_")
    return [
        lambda b, d: f"{b}<{mark}>{d}</{mark}>",
        lambda b, d: b + d.translate(glyphs),
        lambda b, d: b + d[:1].translate(glyphs) + (f"<{mark}>{d[1:]}</{mark}>" if d[1:] else ""),
        lambda b, d: f"${b}{op}{{{d}}}$",
        lambda b, d: f"\\({b}{op}{{{d}}}\\)",
        lambda b, d: f"<math>{b}{op}{{{d}}}</math>",
        lambda b, d: f"{b}$^{{{d}}}$".replace("^", op),
    ]


@given(DIGITS, st.sampled_from(["sup", "sub"]), st.integers(0, 6))
def test_every_written_form_of_a_script_gives_the_verdict_of_the_element(digits, kind, form):
    """A script written as a Unicode glyph, in maths (`$..$`, `\\(..\\)`, `<math>`) or as an element
    after a glyph is
    the mark the element is: a positive test for it passes, a negative one fails, and the test for
    the other script
    fails, each as on `<sup>`/`<sub>`.
    Why it matters for a score: a page that sets a raised character as a glyph or as maths has
    set it raised."""
    # Given the script as the element and as another form, between plain words, on a page with a
    # mark elsewhere
    other = "sub" if kind == "sup" else "sup"
    forms = written_forms(kind)
    page_of = lambda w: f"<p>the wor{w} end</p><p><b>x</b></p>"
    tests = [
        fmt("the word", digits, " end", kind=kind),
        fmt("the word", digits, " end", absent=kind),
        fmt("the word", digits, " end", kind=other),
    ]
    # When the same tests run on both; Then the verdicts are the same, and the right ones
    element, other_form = page_of(forms[0]("d", digits)), page_of(forms[form]("d", digits))
    verdicts = [passes(t, element) for t in tests]
    assert verdicts == [True, False, False], (element, verdicts)
    assert [passes(t, other_form) for t in tests] == verdicts, other_form


@given(DIGITS, st.sampled_from(["sup", "sub"]), st.integers(0, 2))
def test_a_script_on_the_neighbour_runs_onto_the_span_in_every_written_form_and_a_plain_digit_is_no_script(
    digits, kind, form
):
    """The digit after the span, written as the element, as a glyph or in maths, is a script too:
    the positive test of
    the span fails with it (`runs onto the text around the span`), as with `<sup>`, and plain digits
    carry no script
    in any form.
    Why it matters for a score: the neighbor rule does not depend on how the neighbor's script is written."""
    # Given the span's script and the neighbor's, in one spelling or another
    forms = written_forms(kind)
    neighbor = [forms[0], forms[1], forms[3]][form]
    html = f"<p>the wor{forms[0]('d', digits)}{neighbor('', '7')}end</p><p><b>x</b></p>"
    # When the positive test for the span runs; Then it fails on the spill, and a plain page fails it too
    assert not passes(fmt("the word", digits, "7end", kind=kind), html), html
    assert not passes(
        fmt("the word", digits, "7end", kind=kind), f"<p>the word{digits}7end</p><p><b>x</b></p>"
    )


# One form: a styled letter, an overlay and a LaTeX command are the mark the element is.
def _alphabet(first_lower: int) -> dict[int, int]:
    """The Mathematical Alphanumeric block's `a`-`z` from its first small letter."""
    return {ord("a") + i: first_lower + i for i in range(26)}


BOLD_LETTERS = _alphabet(0x1D41A)
ITALIC_LETTERS = {
    **_alphabet(0x1D44E),
    ord("h"): 0x210E,
}  # Note: the italic h is Planck's constant, a hole in the block
BOLD_ITALIC_LETTERS = _alphabet(0x1D482)


def _each(span: str, overlay: str) -> str:
    return "".join(c + overlay if c.strip() else c for c in span)


# mark -> the other ways to write it, each a function of the span (letters a-z and spaces); the
# sans-serif bold letters are not here: they are their own letters (format.md, fm-math-sans-bold-letters)
STYLED_FORMS = {
    "bold": [
        lambda t: t.translate(BOLD_LETTERS),
        lambda t: t.translate(BOLD_ITALIC_LETTERS),
        lambda t: f"${{\\mathbf{{{t}}}}}$",
        lambda t: f"$\\textbf{{{t}}}$",
        lambda t: f"$\\boldsymbol{{{t}}}$",
    ],
    "italic": [
        lambda t: t.translate(ITALIC_LETTERS),
        lambda t: t.translate(BOLD_ITALIC_LETTERS),
        lambda t: f"$\\mathit{{{t}}}$",
        lambda t: f"$\\textit{{{t}}}$",
        lambda t: f"$\\emph{{{t}}}$",
    ],
    "underline": [lambda t: _each(t, "\u0332"), lambda t: f"$\\underline{{{t}}}$"],
    "strike": [
        lambda t: _each(t, "\u0336"),
        lambda t: _each(t, "\u0335"),
        lambda t: f"$\\sout{{{t}}}$",
        lambda t: f"$\\st{{{t}}}$",
    ],
}
N_STYLED = sum(len(v) for v in STYLED_FORMS.values())
# the forms written in maths mode: a blank of the source draws nothing there (laws.md "A blank or a line break
# in the source of a maths span, outside a text group, draws nothing"): the page reads the span without blanks
MATHS_MODE_FORMS = {("bold", 2), ("bold", 4), ("italic", 2), ("underline", 1), ("strike", 2), ("strike", 3)}




@given(
    st.sampled_from([t for t in pool_shard(TEXT) if "html" in answer(t)]),
    st.sampled_from(["\u0332", "\u0335", "\u0336"]),
)
def test_a_combining_overlay_after_every_letter_changes_no_verdict_of_a_text_test(t, overlay):
    """The answer of a text test with a combining low line or stroke overlay after each of its
    letters passes as it
    did without them: the letter is the same letter in every text test.
    Why it matters for a score: a vendor that draws a strikethrough with combining marks has still written the
    words."""
    # Given the answer with an overlay after each letter outside a tag
    html = answer(t)["html"]
    marked = re.sub(
        r"(?<=>)[^<>]+(?=<)|^[^<>]+|[^<>]+$",
        lambda m: re.sub(r"&#?\w+;|(\w)", lambda c: c[1] + overlay if c[1] else c[0], m[0]),
        html,
    )
    exact = is_exact(t.params)
    # Then the verdict is the same
    assert passes(t.params, marked, exact=exact) == passes(t.params, html, exact=exact), marked


NOT_INSERTED = [
    "<u>{}</u>",
    '<span style="text-decoration:underline">{}</span>',
    "<sup>{}</sup>",
    "<del>{}</del>",
    "<s>{}</s>",
    "<mark>{}</mark>",
    "<a href='#'>{}</a>",
    "^",
]


@given(PHRASE, st.sampled_from(NOT_INSERTED))
def test_only_ins_is_an_insertion_and_ins_is_decoupled_from_underline(phrase, spelling):
    """A positive `inserted` test passes on `<ins>` and fails on every other spelling, `<u>` and an
    underline style included; bare `<ins>` does NOT carry `underline` (so negative `underline` claims
    pass on it unless explicitly styled underlined); a negative `inserted` test passes on the other
    spellings (on a page with a mark) and fails on `<ins>`.
    Why it matters for a score: an insertion is a mark of its own, so an output that underlines a handwritten
    addition is not given the credit of one that marks it as inserted, and redline `<ins>` tags do not
    trip negative `underline` tests."""
    # Given a phrase with its span in `<ins>`, and the same with a spelling that is not an insertion
    # Note: a caret goes before the whole context, so the context stays whole
    ins = page(*phrase, "<ins>{}</ins>")
    ins_underlined = page(*phrase, '<ins style="text-decoration:underline">{}</ins>')
    other = ("<p>^ " + page(*phrase)[3:] if spelling == "^" else page(*phrase, spelling)) + elsewhere(
        "inserted"
    )
    # When the tests run; Then `inserted` is read from `<ins>` alone, and bare `<ins>` is not underlined
    assert passes(fmt(*phrase, kind="inserted"), ins) and not passes(fmt(*phrase, kind="inserted"), other)
    assert passes(fmt(*phrase, absent="inserted"), other) and not passes(fmt(*phrase, absent="inserted"), ins)
    assert not passes(fmt(*phrase, kind="underline"), ins)
    assert passes(fmt(*phrase, absent="underline"), ins)
    assert passes(layout_format.Format(*phrase, 0, ("inserted", "underline"), ()), ins_underlined)


OLD_KINDS = tuple(k for k in KINDS if k not in ("inserted", "code"))


@given(PHRASE, st.sampled_from(OLD_KINDS), st.booleans(), st.booleans(), st.booleans())
def test_an_insertion_with_no_underline_gives_the_absent_tests_of_the_older_marks_their_plain_verdict(
    phrase, kind, on_span, elsewhere_ins, other
):
    """On a page where bare `<ins>` or `<ins style="text-decoration:none">` stands for a plain span (it
    carries no older mark), every test for an older mark gives the verdict it gives with `<span>` there:
    `inserted` is no evidence that a page has marks.
    Why it matters for a score: adding the `inserted` mark moves no verdict of a test written before it."""

    # Given a page with bare `<ins>` and styled-none `<ins>` where a plain `<span>` could be
    def build(tag):
        span = f"<{tag}>{{}}</{tag}>" if on_span else "{}"
        extra = f"<p><{tag}>9999</{tag}></p>" if elsewhere_ins else ""
        return page(*phrase, span) + extra + (elsewhere(kind) if other else "")

    ins_bare = build("ins")
    ins_none = build('ins style="text-decoration:none"').replace(
        '</ins style="text-decoration:none">', "</ins>"
    )
    plain = build("span")
    # When the tests for the older mark run on all three; Then they agree
    for t in (fmt(*phrase, kind=kind), fmt(*phrase, absent=kind)):
        with witness_check(locals()):
            assert passes(t, ins_bare) == passes(t, plain)
            assert passes(t, ins_none) == passes(t, plain)


# the raised-digit rule: a raised or lowered digit is the plain digit in a text-family test, after a
# letter and after a separator alike.
SEPARATED_BASES = st.sampled_from(["iMyc-", "x/", "x.", "x_", "A-", "pre-"])


@given(DIGITS, SEPARATED_BASES, st.integers(0, 3))
def test_a_lowered_digit_after_a_separator_is_the_plain_digit_and_a_raised_sign_is_not_a_separator(
    digits, base, form
):
    """A text test for a base with a separator and plain digits (`iMyc-2`) passes on a page that
    writes the digits
    lowered, as a glyph, `<sub>` or maths, exactly as it does after a letter (`H2O`, `H₂O`); a
    changed digit fails;
    and the sign of a raised exponent keeps its verdict (`x-2` against `x⁻²` passes, against `x⁻³`
    fails).
    Why it matters for a score: an OCR page that sets `iMyc-2` as `iMyc-₂` must not fail the
    heading it heads."""
    # Given the gold with plain digits and the page with them lowered in one spelling
    spelled = [
        lambda: base + digits.translate(LOWERED),
        lambda: f"{base}<sub>{digits}</sub>",
        lambda: f"{base}$_{{{digits}}}$",
        lambda: f"{base}\\(_{{{digits}}}\\)",
    ][form]()
    wrong = str((int(digits[0]) + 1) % 10) + digits[1:]
    # When the text test and the table_cell test run on it
    for page in (f"<p>{spelled}</p>", f"<table><tr><td>{spelled}</td></tr></table>"):
        make = (
            (lambda g: schema.Present(schema.Text(g, 0)))
            if page.startswith("<p>")
            else (lambda g: table_cells.TableCell(g, {}, 0))
        )
        # Then it passes, and a changed digit does not
        with witness_check(locals()):
            assert passes(make(base + digits), page), (base, digits, page)
        with witness_check(locals()):
            assert not passes(make(base + wrong), page), (base, wrong, page)
    # And the sign of a raised exponent is no hyphen before a subscript
    assert passes(schema.Present(schema.Text("x-2", 0)), "<p>x⁻²</p>")
    assert not passes(schema.Present(schema.Text("x-2", 0)), "<p>x⁻³</p>")


# The footnote symbols and the spellings of each as a raised symbol: `<sup>`, a script style, and TeX. None of
# the five has a Unicode superscript form (`classes.glyph_kind` is None for each)
FOOTNOTES = {"*": "*", "†": r"\dagger", "‡": r"\ddagger", "§": r"\S", "¶": r"\P"}
SYMBOL = st.sampled_from(sorted(FOOTNOTES))
WORD4 = st.text(string.ascii_lowercase, min_size=4, max_size=8)


def raised(sym: str) -> list[str]:
    return [
        f"<sup>{sym}</sup>",
        f'<span style="vertical-align:super">{sym}</span>',
        f"${{}}^{{{FOOTNOTES[sym]}}}$",
    ]


def fn_test(word: str, sym: str, *, absent: bool = False):
    return layout_format.Format(word, sym, " due", 0, () if absent else ("sup",), ("sup",) if absent else ())


@given(WORD4, SYMBOL, st.booleans())
def test_a_footnote_symbol_is_a_superscript_only_when_raised(word, sym, other):
    """A `format` test of `sup` on a span of one footnote symbol (`*`, `†`, `‡`, `§`, `¶`) after a
    word passes when
    the symbol is raised and fails when it is written inline, is left out, or is raised together with the word
    before it. A raised symbol is never a vacuous pass: the same page with the symbol inline fails.
    Why it matters for a score: a footnote mark that a system writes in the line is not credited as the raised
    mark the page printed, and one it raises is."""
    t = fn_test(word, sym)
    tail = "<b>x</b>" if other else ""
    for r in raised(sym):
        with witness_check(locals()):
            assert passes(t, f"<p>{word}{r} due {tail}</p>"), r
        with witness_check(locals()):
            assert not passes(t, f"<p>{word}{sym} due {tail}</p>")
        with witness_check(locals()):
            assert not passes(t, f"<p>{word} due {tail}</p>")
    assert not passes(
        t, f"<p><sup>{word}{sym}</sup> due {tail}</p>"
    )  # the context's own marks rule: it spills


@given(WORD4, SYMBOL)
def test_a_raised_footnote_symbol_has_one_verdict_in_every_spelling(word, sym):
    """A raised footnote symbol gives the same verdict whether it is written `<sup>`, with a `vertical-align`
    style or as TeX `{}^{\\dagger}` (`\\ast`, `\\ddagger`, `\\S`, `\\P`), for a positive and an
    absent test of `sup`,
    and in a Unicode-superscript context there is none to compare: no symbol of the five has one.
    Why it matters for a score: how a system spells the raised mark does not change the credit it gets."""
    assert all(classes.glyph_kind(c) is None for c in FOOTNOTES)
    for t, expected in ((fn_test(word, sym), True), (fn_test(word, sym, absent=True), False)):
        got = {passes(t, f"<p>{word}{r} due <b>x</b></p>") for r in raised(sym)}
        with witness_check(locals()):
            assert got == {expected}, (sym, got)


@given(WORD4, SYMBOL)
def test_absent_sup_on_a_footnote_symbol_mirrors_the_positive_test(word, sym):
    """An absent `sup` test on a footnote symbol fails where the positive test passes (the symbol
    raised) and passes
    where the positive test fails (the symbol inline), and a page with no mark at all passes the absent
    test and fails the positive one, as for any other span.
    Why it matters for a score: a negative claim needs no mark anywhere on the page."""
    pos, neg = fn_test(word, sym), fn_test(word, sym, absent=True)
    up, inline = f"<p>{word}<sup>{sym}</sup> due <b>x</b></p>", f"<p>{word}{sym} due <b>x</b></p>"
    assert passes(pos, up) and not passes(neg, up)
    assert not passes(pos, inline) and passes(neg, inline)
    plain = f"<p>{word}{sym} due</p>"
    assert not passes(pos, plain) and passes(neg, plain)


@given(SYMBOL, st.sampled_from(["-", ".", "!!", "—", "()"]), WORD4)
def test_the_format_loader_takes_a_span_of_footnote_symbols_and_no_other_span_without_a_letter(
    sym, punct, word
):
    """A `format` test whose span is made only of footnote symbols (`*`, `†`, `‡`, `§`, `¶`, one or
    more) loads when
    its context has a letter or digit and is refused without one; a span of any other punctuation,
    or of a symbol
    with punctuation, is refused with or without a context.
    Why it matters for a score: footnote tests can be written, and the loader's guard against a span
    with nothing to
    read stays for every other span."""
    from omni_parse_bench.scorers.unit_tests import tests as loader

    def load(span, before):
        args = {
            "span": {"text": span, "max_diffs": 0},
            **({"before": {"text": before, "max_diffs": 0}} if before else {}),
        }
        try:
            loader.test(
                "p",
                {
                    "id": "x",
                    "test_type": "format",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {
                        **{k: {"text": v["text"]} for k, v in args.items()},
                        "marks": {"value": {"sup": True}},
                    },
                    "settings": {},
                },
            )
        except ValueError:
            return False
        return True

    assert load(sym, word) and load(sym * 2, word) and not load(sym, None)
    assert not load(punct, word) and not load(sym + punct, word) and not load(punct, None)


GLUED = [
    ("abc.", "def", "ghi"),
    ("مراسم.", "درک", "داشتن"),
    ("اپنے", "سرکاری", "والا"),
    (". . 130,", "131, 215", "Chauviniana Cystoseira ."),
]


def test_a_span_written_glued_to_its_context_passes_whatever_the_script():
    """A `format` test of a bold span passes the page that writes `before`, the bold span and
    `after` with no blank between them,
    for Latin words as for Persian and Urdu words (where the kaf or yeh that ended a word is medial
    once the next word is
    joined) and for a number and a comma that join into one quantity.
    Why it matters for a score: the script of a context or a leading punctuation token is no reason
    for a glued page to pass
    or fail; the context's letters are read from the one whole-line reading of the context."""
    from omni_parse_bench.scorers.unit_tests import format_marks as lf

    def passes_glued(before, span, after):
        p = lf.Format(before=before, span=span, after=after, max_diffs=0, marks=("bold",), absent=())
        return passes(p, f"<p>{escaped(before)}<b>{escaped(span)}</b>{escaped(after)}</p>")

    for context in GLUED:
        with witness_check(locals()):
            assert passes_glued(*context), context


_SUP_TAGS = ("<sup>1</sup>", "<SUP>1</SUP>", '<sup class="x">1</sup>')


def _sup_tag_verdicts(t):
    return [
        passes(t.params, f"<p>{before}{tag}{after}</p>")
        for before, after in (("R", ""), ("5", " mg"))
        for tag in _SUP_TAGS
    ]


@given(st.sampled_from(TEXT + ORDER + REPEAT + CELL))
def test_sup_tag_spellings_keep_every_loaded_text_verdict(t):
    """A superscript digit's tag case or class attribute keeps a text verdict in either direction.
    Why it matters for a score: equivalent HTML markup must not change the grade."""
    verdicts = _sup_tag_verdicts(t)
    assert verdicts[0] == verdicts[1] == verdicts[2] and verdicts[3] == verdicts[4] == verdicts[5]


def test_the_verdict_on_maths_with_a_blank_does_not_depend_on_the_pages_scored_before_it():
    """`<math><ins>aab aac</ins></math>` reads `aabaac` (maths draws no blank) in a fresh process, after
    the pages of every place and mark, and again after them: the verdict is the page's, not the run's.
    Why it matters for a score: a verdict that depends on what ran before makes a rerun differ."""
    page = "<p>aaa <math><ins>aab aac</ins></math> aaaa</p>" + elsewhere("inserted")
    claim = fmt("aaa ", "aabaac", " aaaa", absent="inserted")
    first = passes(claim, page)
    for kind in SPELLINGS:
        for region in ("<math>{}</math>", "<script>{}</script>", "<!--{}-->"):
            inner = region.format(SPELLINGS[kind][0].format("aab aac"))
            html = f"<p>aaa {inner} aaaa</p>" + elsewhere(kind)
            passes(fmt("aaa ", "aab aac", " aaaa", kind=kind), html)
    assert first and passes(claim, page) == first


# ------------------------------------------------------------------------------------ WHATWG parity

_WHATWG_LETTERS = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=7)
_WHATWG_TRIPLE = st.lists(_WHATWG_LETTERS, min_size=3, max_size=3, unique=True).map(
    lambda ws: (ws[0] + " ", ws[1], " " + ws[2])
)


def _whatwg_fmt(
    before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None
):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def _whatwg_cases(
    before: str, span: str, after: str
) -> list[tuple[str, str, str, layout_format.Format, bool]]:
    a = after.strip()
    canon_bold = f"<p>{before}<b>{span}</b>{after}</p>"
    pos_bold = _whatwg_fmt(before, span, after, kind="bold")
    neg_bold = _whatwg_fmt(before, span, after, absent="bold")
    return [
        (
            "misnested-b-i-pos-bold",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            _whatwg_fmt(before, span, f" {a}", kind="bold"),
            True,
        ),
        (
            "misnested-b-i-pos-italic",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            _whatwg_fmt(None, a, None, kind="italic"),
            True,
        ),
        (
            "misnested-b-i-neg-bold-after",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            _whatwg_fmt(f"{span} ", a, None, absent="bold"),
            True,
        ),
        (
            "misnested-b-i-pos-bold-after-fail",
            f"<p>{before}<b><i>{span}</b> {a}</i></p>",
            f"<p>{before}<b><i>{span}</i></b><i> {a}</i></p>",
            _whatwg_fmt(f"{span} ", a, None, kind="bold"),
            False,
        ),
        (
            "misnested-i-ins-pos-fail",
            f"<p>{before}<i><ins>{span}</i> {a}</ins></p><p><b>9999</b></p>",
            f"<p>{before}<i><ins>{span}</ins></i> {a}</p><p><b>9999</b></p>",
            _whatwg_fmt(f"{span} ", a, None, kind="inserted"),
            False,
        ),
        (
            "misnested-i-ins-neg-pass",
            f"<p>{before}<i><ins>{span}</i> {a}</ins></p><p><b>9999</b></p>",
            f"<p>{before}<i><ins>{span}</ins></i> {a}</p><p><b>9999</b></p>",
            _whatwg_fmt(f"{span} ", a, None, absent="inserted"),
            True,
        ),
        ("unclosed-p-pos", f"<p>{before}<b>{span}</b>{after}", canon_bold, pos_bold, True),
        ("unclosed-p-neg", f"<p>{before}<b>{span}</b>{after}", canon_bold, neg_bold, False),
        (
            "block-pre-closes-p-span-pos-fail",
            f'<p><span style="font-weight:bold"><pre>{span}</pre></span></p><p><i>9999</i></p>',
            f"<p></p><pre>{span}</pre><p><i>9999</i></p>",
            _whatwg_fmt(None, span, None, kind="bold"),
            False,
        ),
        (
            "block-pre-closes-p-span-neg-pass",
            f'<p><span style="font-weight:bold"><pre>{span}</pre></span></p><p><i>9999</i></p>',
            f"<p></p><pre>{span}</pre><p><i>9999</i></p>",
            _whatwg_fmt(None, span, None, absent="bold"),
            True,
        ),
        (
            "unclosed-title-pos",
            f"<html><head><title>t<p>{before}<b>{span}</b>{after}</p>",
            f"<div>t<p>{before}<b>{span}</b>{after}</p></div>",
            pos_bold,
            True,
        ),
        (
            "closed-comment-pos",
            f"<p>{before}<!-- <b>{span}</b> --><b>{span}</b>{after}</p>",
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "closed-comment-neg",
            f"<p>{before}<!-- <b>{span}</b> --><b>{span}</b>{after}</p>",
            canon_bold,
            neg_bold,
            False,
        ),
        (
            "unclosed-comment-hides",
            f"<p>intro</p><!-- <p>{before}<b>{span}</b>{after}</p>",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        (
            "bogus-pi-pos",
            f'<?xml version="1.0"?><p>{before}<b>{span}</b>{after}</p>',
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "bogus-cdata-pos",
            f"<p>{before}<![CDATA[hidden]]><b>{span}</b>{after}</p>",
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "closed-script-style-pos",
            f'<script>var x = "<b>{span}</b>";</script><style>.a{{font-weight:bold}}</style>{canon_bold}',
            canon_bold,
            pos_bold,
            True,
        ),
        (
            "closed-script-style-neg",
            f'<script>var x = "<b>{span}</b>";</script><style>.a{{font-weight:bold}}</style>{canon_bold}',
            canon_bold,
            neg_bold,
            False,
        ),
        (
            "hidden-title-mark-is-no-mark",
            f"<head><title><b>9999</b></title></head><p>{before}{span}{after}</p>",
            f"<p>{before}{span}{after}</p>",
            neg_bold,
            True,
        ),
        (
            "hidden-script-mark-is-no-mark",
            f"<script><b>9999</b></script><p>{before}{span}{after}</p>",
            f"<p>{before}{span}{after}</p>",
            neg_bold,
            True,
        ),
        (
            "unclosed-script-hides",
            f"<p>intro</p><script>{before}<b>{span}</b>{after}",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        (
            "unclosed-style-hides",
            f"<p>intro</p><style>{before}<b>{span}</b>{after}",
            "<p>intro</p>",
            pos_bold,
            False,
        ),
        ("doctype-pos", f"<!DOCTYPE html>{canon_bold}", canon_bold, pos_bold, True),
        ("doctype-neg", f"<!DOCTYPE html>{canon_bold}", canon_bold, neg_bold, False),
        (
            "stray-lt-amp-pos",
            f"<p>x <y {before}<b>{span}</b>{after} c&d</p>",
            f"<p>x &lt;y {before}<b>{span}</b>{after} c&amp;d</p>",
            pos_bold,
            True,
        ),
        (
            "stray-lt-amp-neg",
            f"<p>x <y {before}<b>{span}</b>{after} c&d</p>",
            f"<p>x &lt;y {before}<b>{span}</b>{after} c&amp;d</p>",
            neg_bold,
            False,
        ),
        (
            "math-breakout-pos",
            f"<p>{before}<math><b>{span}</b></math>{after}</p>",
            f"<p>{before}<math></math><b>{span}</b>{after}</p>",
            pos_bold,
            True,
        ),
        (
            "math-breakout-neg",
            f"<p>{before}<math><b>{span}</b></math>{after}</p>",
            f"<p>{before}<math></math><b>{span}</b>{after}</p>",
            neg_bold,
            False,
        ),
    ]


@given(_WHATWG_TRIPLE, st.integers(0, 27))
def test_whatwg_equivalent_pages_give_format_the_same_verdict(triple, idx):
    """WHATWG-equivalent pages give `format` the same verdict in both positive and negative directions."""
    before, span, after = triple
    label, raw_html, canon_html, test, expected = _whatwg_cases(before, span, after)[idx]
    v_raw = passes(test, raw_html)
    v_canon = passes(test, canon_html)
    assert v_raw is expected, (label, raw_html, v_raw, expected)
    assert v_canon is expected, (label, canon_html, v_canon, expected)
    assert v_raw is v_canon, (label, raw_html, canon_html, v_raw, v_canon)


def _fmt_parse(kind, args, settings=None):
    from omni_parse_bench.scorers.unit_tests import tests as _tests

    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _fmt_a(s):
    return {"text": s, "max_diffs": 0}


def _format_and_present(
    before: str, span: str, after: str, page_span: str, page_before: str, page_after: str
) -> tuple[bool, bool]:
    page_html = f"<p>{page_before} <b>{page_span}</b> {page_after}</p>"
    fmt = runners.run(
        "format",
        _fmt_parse(
            "format",
            {
                "before": _fmt_a(before),
                "span": _fmt_a(span),
                "after": _fmt_a(after),
                "marks": {"value": {"bold": True}},
            },
        ),
        views.html(page_html),
    )[0]
    present = runners.run(
        "present",
        _fmt_parse("present", {"content": _fmt_a(f"{before} {span} {after}")}),
        views.html(page_html),
    )[0]
    return fmt, present


@given(
    st.sampled_from(
        [("the quick", "brown fox", "jumps over"), ("كيف", "كتاب", "جدا"), ("the", "profound", "meaning")]
    ),
    st.sampled_from(["{}", "yeh", "flat", "break", "drop", "glued"]),
)
def test_format_finds_its_context_where_present_finds_it(context, writing):
    """`format` finds its context where `present` finds `before + span + after`."""
    before, span, after = context
    shown = {
        "{}": span,
        "yeh": span.replace("\u0643", "\u06a9").replace("\u064a", "\u06cc"),
        "flat": span[:3] + "- " + span[3:],
        "break": span[:3] + "-<br>" + span[3:],
        "drop": span[:-1],
        "glued": span + "x",
    }[writing]
    fmt, present = _format_and_present(before, span, after, shown, before, after)
    assert fmt == present, (context, writing, fmt, present)


def _fmt_t(kind, args, settings=None, output="html"):
    return {
        "id": "a",
        "test_type": kind,
        "output_type": output,
        "derivation": "authored",
        "tags": ["Latn", "eng"],
        **schema_form.placed(kind, args, settings),
    }


_FM = {"bold": True, "italic": False}
_SPAN = {"text": "Total due", "max_diffs": 0}




_MATHY = (
    r"<p><b>Lemma 3.4.2.</b> <i>Let <math>\mathbf{m} = \mathbf{m}_1 + \dots + \mathbf{m}_k "
    r"\in \mathcal{Mult}_{R, \square}</math> as above. Then</i></p>"
    r'<p><math display="block">\mathcal{W}(\mathcal{S}_{gen}(\mathbf{m})) \cong '
    r"\mathcal{S}_{gen}(\mathbf{m}_1) "
    r"\times \dots \times \mathcal{S}_{gen}(\mathbf{m}_k)</math></p>"
    r"<p><i>and hence for <math>\mathbf{m}' \in \mathcal{Mult}_{R, \square}</math> a second "
    r"multisegment</i></p>"
)

_FORMAT_PAGES = [
    ("caret-sup", "x", "2", "+ 1", ("sup",), (), "<p>x^2 + 1</p>", True),
    ("caret-sup-tag", "x", "2", "+ 1", ("sup",), (), "<p>x<sup>2</sup> + 1</p>", True),
    ("caret-sup-glyph", "x", "2", "+ 1", ("sup",), (), "<p>x\u00b2 + 1</p>", True),
    ("caret-not-absent", "x", "2", "+ 1", (), ("sup",), "<p>x^2 + 1</p>", False),
    ("plain-not-sup", "x", "2", "+ 1", ("sup",), (), "<p>x2 + 1</p>", False),
    ("caps-exact", None, "US", None, ("bold",), (), "<p>in <b>US</b></p>", True),
    ("caps-case-folds", None, "US", None, ("bold",), (), "<p>in <b>us</b></p>", True),
    ("caps-in-context", "in US ", "total", None, ("bold",), (), "<p>in us <b>total</b></p>", True),
    (
        "edge-symbols",
        "-",
        "distinguishing",
        ")",
        (),
        ("italic",),
        "<p><i>future distinguishing</i> and a d-distinguishing) one</p>",
        True,
    ),
    (
        "edge-symbols-other",
        "-",
        "distinguishing",
        ")",
        (),
        ("italic",),
        "<p>a d-distinguishing) one and <i>future distinguishing</i></p>",
        True,
    ),
    ("across-math", None, "a second multisegment", None, ("italic",), (), _MATHY, True),
    ("across-math-absent", None, "a second multisegment", None, (), ("italic",), _MATHY, False),
]


@given(st.sampled_from(_FORMAT_PAGES))
def test_format_reads_a_caret_a_case_edge_symbols_and_a_math_stretch_as_present_does(row):
    """`format` reads a caret exponent as `sup`, folds case, places edge-symbol contexts, and keeps its
    place across maths."""
    name, before, span, after, on, off, page_str, expected = row
    got = layout_format.format_mark(
        layout_format.Format(before, span, after, 0, on, off), views.html(page_str)
    )[0]
    assert got is expected, (name, got)


_SPAN_CLAIMS = [
    ("sign", "x ", "-5", None, "<p>x <b>5</b></p>", False),
    ("sign-kept", "x ", "-5", None, "<p>x <b>-5</b></p>", True),
    ("separator", None, "1,240", " total", "<p><b>1240</b> total</p>", False),
    ("separator-kept", None, "1,240", " total", "<p><b>1,240</b> total</p>", True),
    ("currency", "cost ", "$677", None, "<p>cost <b>677</b></p>", False),
    ("blank-between-digits", "code ", "10 20", " ok", "<p>code <b>1020</b> ok</p>", False),
    ("caps-inside", "start ", "start US end", None, "<p>start <b>start us end</b></p>", True),
    ("caps-inside-kept", "start ", "start US end", None, "<p>start <b>start US end</b></p>", True),
    ("footnote-dagger", None, "Total†", " revenue", "<p><b>Total</b> revenue</p>", False),
    ("kaf", None, "كتب", None, "<p><b>کتب</b></p>", True),
    ("math-in-span", None, r"$x \le 5$", None, "<p><b>x ≤ 5</b></p>", True),
    ("edge-inside-a-word", "con", "cat", "enate", "<p>con<b>cat</b>enate</p>", True),
    (
        "edge-inside-italic",
        "l'",
        "Histoire des plantes",
        " de",
        "<p>l'<i>Histoire des plantes</i> de</p>",
        True,
    ),
    (
        "mark-inside-span",
        None,
        "Smith and Jones",
        " said",
        "<p><b>Smith<sup>1</sup> and Jones</b> said</p>",
        True,
    ),
    ("bracket-inside-span", None, "Smith and Jones", " said", "<p><b>Smith [1] and Jones</b> said</p>", True),
    (
        "struck-after-span",
        None,
        "Smith and Jones",
        " said",
        "<p><b>Smith and Jones</b><s>extra</s> said</p>",
        True,
    ),
]


@given(st.sampled_from(_SPAN_CLAIMS))
def test_format_passes_only_a_span_whose_text_is_found_with_word_edges_relaxed(row):
    """`format` passes a span only when its text is found with word edges relaxed."""
    from omni_parse_bench import chain

    name, before, span, after, page_str, expected = row
    kind = "italic" if "<i>" in page_str else "bold"
    got = layout_format.format_mark(
        layout_format.Format(before, span, after, 0, (kind,), ()), views.html(page_str)
    )[0]
    assert got is expected, (name, got)
    if got:
        toks = chain.tokens_of_output(views.html(page_str).html)
        gold = chain.tokens_of_gold(span)
        assert chain.windows(gold, toks, chain.WORDS, 0, relaxed_edges=True) or name == "math-in-span", name
