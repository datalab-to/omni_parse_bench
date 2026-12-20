"""`match` dollar-sign propositions: dollar pairing, span delimiters, prices beside maths spans,
and prose between dollars (`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import pytest

from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    schema,
    text_claims,
)

from .conftest import witness_check


@pytest.mark.parametrize("page", ["$5$6", "$7$7", "$100$200"])
def test_glued_dollars_around_a_number_have_one_reading_the_span_pairing(page):
    """Proposition: Same rendering, same verdict (`$5$6` has one reading, `56`: the dollar signs pair as a
    span's delimiters and draw nothing, so a claim of `$5` or of `$6` is not found; the whole string is
    the page's own text, read by the one rule set that reads the gold and the page (laws.md, A1), so it
    is found)."""
    first, second = page[: page.index("$", 1)], page[page.index("$", 1) :]
    joined = "".join(c for c in page if c != "$")
    for claim, expect in ((joined, True), (first, False), (second, False), (page, True)):
        with witness_check(locals()):
            got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
            assert got is expect, (claim, got, expect)


@pytest.mark.parametrize("body", [" 5 - 3 ", " 1,000 / 2 ", " 5 + ", " and 5 and "])
def test_a_padded_pair_that_could_be_two_prices_is_no_formula(body):
    """Proposition: Same rendering, same verdict (from test_plain_text_as_math.py)."""
    assert mathspans.find(f"cost ${body}$ x") == []


@pytest.mark.parametrize("body", [" n=15 ", " p < 0.05 ", " 256+320=576 "])
def test_a_padded_formula_is_a_span(body):
    """Proposition: Same rendering, same verdict (from test_plain_text_as_math.py)."""
    assert [s.body for s in mathspans.find(f"cost ${body}$ x")] == [body]


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("x and y", "$x$ and $y$", True),  # two inline spans
        ("5 and 6", "$5$ and $6$", True),  # a number hugged by both dollars is a span
        ("a b c", "$a$ b $c$", True),
        ("x and y", "$$x$$ and $$y$$", True),  # two display spans
        ("x and y", "$$x$$ and y", True),
        ("x and y", "$x$ and y", True),
        ("x and y", "I paid $x and $y", False),  # no closing dollar leaves maths: both stay literal
        ("5 and 6", "$5 and $6", False),  # two prices: each dollar is part of its quantity
        ("1 and x", "costs $1 and $x$", False),  # a dollar before a number is the cheapest to leave literal
        ("x and y", r"\$x\$ and y", False),  # an escaped dollar is a literal dollar
        ("x and y", r"$x\$ and y$", False),
        # unique: the leftmost pairing among equals
        ("a b$", "$a$ b$", True),
        ("$a b", "$a$ b$", False),
        ("x and y and $z", "$x$ and $y$ and $z", True),
        # locality: a stray dollar in one block or cell never pairs with one in another
        ("$a and b", "<p>$a</p><p>and b$</p>", True),
        ("a b$$", "<p>$$a</p><p>b$$</p>", True),
        ("a b$$", "<table><tr><td>$$a</td><td>b$$</td></tr></table>", True),
        # no cross-pairing: a price keeps its dollar beside a span
        ("$5 and x", "$5 and $x$", True),
        ("$5 and $6 and x", "$5 and $6 and $x$", True),
        ("x and $5", "$x$ and $5", True),
    ],
)
def test_a_dollar_sign_opens_a_maths_span_only_where_a_closing_one_leaves_maths_between_them(
    claim, page, found
):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "body,prose",
    [
        ("ab", False),
        ("Percent", False),  # one prose word
        ("D^2 = pq - 1", False),  # `pq` is the only prose word
        (r"\sin x", False),  # an operator name is no prose word
        ("USERNAME", False),
        ("x and y", False),  # `and` is the only prose word
        ("Cost x", False),
        ("Percent Cost", True),  # RED today: the classifier counts three words
        ("pq and rs", True),  # RED today
        ("Percent Cost Total", True),
        (r"\angle AOB = \angle BOC", False),  # `= \angle` stands between the two words
        ("AB = CD", False),
        ("a_1+ABC", False),  # one prose word, any case
        ("AB CD", True),  # RED today: two words with only a blank between them
        ("AB = CD EF", True),  # RED today: `CD EF` are next to each other
    ],
)
def test_text_between_dollars_is_prose_when_it_holds_two_prose_words_with_a_blank_between_them(body, prose):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them (the
    text between the dollars is prose when it holds two prose words next to each other with only a blank
    between them: the dollars stay literal)."""
    claim = f"see \\${body}\\$ now"  # the gold writes literal dollars
    page = views.html(f"<p>see ${body}$ now</p>")
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), page)[0]
    with witness_check(locals()):
        assert got is prose, (body, got, prose)


_PRICE_FORMS = ["$5", r"\$5", r"$\$5$", r"\(\$5\)", r"$\text{\$}5$"]


@pytest.mark.parametrize("claim", _PRICE_FORMS)
@pytest.mark.parametrize("page", _PRICE_FORMS)
def test_a_price_reads_as_the_same_quantity_however_it_is_written(claim, page):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them (money
    invariance: a price is the same quantity in every writing). RED today: `$\\text{\\$}5$` reads apart."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is True, (claim, page)


@pytest.mark.parametrize(
    "claim,page,k,found",
    [
        ("1,234.50", "$1{,}234.50$", 0, True),
        ("$1{,}234.50$", "1,234.50", 0, True),
        ("$5", "$6", 2, False),  # a price's digits are never edited
        ("$5", "$6", 0, False),
    ],
)
def test_a_price_in_maths_is_the_same_quantity_and_its_digits_are_never_edited(claim, page, k, found):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them (money
    invariance inside maths, and digits never edited)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("7", "$7 a$", False),  # a paired span is maths: its `7 a` is one rendering, no bare 7
        ("7", "costs $7 today", True),  # an unpaired $ is a literal character
        ("$7", "costs $7 today", True),
    ],
)
def test_a_dollar_sign_that_pairs_as_a_span_delimiter_draws_nothing_and_every_other_is_literal(
    claim, page, found
):
    """Proposition: A dollar sign that pairs as a span delimiter draws nothing; every other one is a literal
    character."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


# (LaTeX of e, MathML of e, e written plain)
_CONTENT = {
    "letter": ("x", "<mi>x</mi>", "x"),
    "sum": ("a+b", "<mi>a</mi><mo>+</mo><mi>b</mi>", "a+b"),
    "greek": ("\\alpha", "<mi>\u03b1</mi>", "\u03b1"),
    "number": ("7", "<mn>7</mn>", "7"),
    "grouped": ("1{,}234.50", "<mn>1,234.50</mn>", "1,234.50"),
}
_WRAPPERS = {
    "inline": "${tex}$",
    "display": "$${tex}$$",
    "paren": "\\({tex}\\)",
    "bracket": "\\[{tex}\\]",
    "mathml": "<math>{mathml}</math>",
}
_CONTEXT = {
    "bare": ("{}", ""),
    "prose": ("see {} now", "see  now"),
    "price": ("cost $5 and {}", "cost $5 and "),
    "item": ("<ul><li>{}</li></ul>", ""),
    "cell": ("<table><tr><td>{}</td></tr></table>", ""),
}


def _dp_found(claim, html, point, k):
    arg = schema.Present(schema.Text(claim, k, exact_case=point))
    return text_claims.present(arg, views.html(html))[0]


def _page(context, inner):
    template = _CONTEXT[context][0]
    return template.format(inner) if template.startswith("<") else f"<p>{template.format(inner)}</p>"


def _claims(plain_page):
    words = plain_page.replace("<p>", " ").replace("</p>", " ").split()
    return sorted({" ".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, len(words) + 1)})[
        :12
    ]


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("context", list(_CONTEXT))
@pytest.mark.parametrize("content", list(_CONTENT))
@pytest.mark.parametrize("wrapper", list(_WRAPPERS))
def test_a_maths_wrapper_is_notation_and_changes_no_verdict(wrapper, content, context, point, k):
    """Proposition: A dollar sign that pairs as a span delimiter draws nothing; every other one is a literal
    character: the verdict on a paired span is the verdict on its content written plain, at any point and
    budget, whichever wrapper (dollars, parentheses, brackets or MathML) marks it."""
    tex, mathml, plain = _CONTENT[content]
    raised = _page(context, _WRAPPERS[wrapper].format(tex=tex, mathml=mathml))
    written = _page(context, plain)
    for claim in _claims(written):
        with witness_check(locals()):
            assert _dp_found(claim, raised, point, k) == _dp_found(claim, written, point, k), (claim, raised)


def _prose_words(body):
    return sum(1 for w in body.split() if w.isalpha() and len(w) >= 2)


_BODIES = ["1+2", "cat", "the cat", "the big cat"]
_AFTER = ["", "7", " 7", " now"]


@pytest.mark.parametrize("after", _AFTER)
@pytest.mark.parametrize("before", ["", "see "])
@pytest.mark.parametrize("body", _BODIES)
def test_a_single_dollar_pairs_unless_what_stands_between_is_prose(body, before, after):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them:
    between a pair of single dollars on one line, text with two prose words next to each other is prose and
    the dollars are literal; any other non-empty text is maths and the dollars draw nothing."""
    page = f"<p>{before}${body}${after}</p>"
    two_prices = (
        body[0].isdigit() and after[:1].isdigit()
    )  # a `$` before a number closed by one before a number
    paired = _prose_words(body) < 2 and not two_prices
    with witness_check(locals()):
        if paired:
            if after and not after[0].isspace():
                # D8 glued edge: a digit glued after the span (`$cat$7` -> `cat7`) breaks an exact word match
                assert not _dp_found(body, page, False, 0), page
                assert _dp_found(f"{body}{after}", page, False, 0), page
            else:
                assert _dp_found(body, page, False, 0), page
            assert not _dp_found(f"${body}", page, False, 0), page
        else:
            assert _dp_found(f"${body}", page, False, 0), page


_UNPAIRED = {
    "empty pair": "a $$ b",
    "double underscore": "$a__b$",
    "two prices": "pay $5 and $6 now",
    "line break": "$a<br>b$",
}


@pytest.mark.parametrize("name", list(_UNPAIRED))
def test_a_dollar_that_leaves_no_maths_between_a_pair_is_literal(name):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them: an
    empty pair, a double underscore, two prices and a line break leave no span, so every dollar is a token."""
    page = f"<p>{_UNPAIRED[name]}</p>"
    with witness_check(locals()):
        assert _dp_found("$5" if "$5" in page else "$", page, False, 0), page


# A page whose single dollar signs pair as a span (laws.md: a dollar sign opens a maths span only
# where a closing one leaves maths between them) reads as the text it renders; the verdict is
# that of the page without the dollar signs.
SPAN_DOLLAR_ROWS = [
    # one row per character class (%, -, ., 7, a)
    ("%", "$7$a", "cased", 0, False),
    ("-", "$a$", "words", 1, True),
    (".", "$a$", "cased", 0, False),
    ("7", "$7$ a", "cased", 0, True),
    ("a", "$a$", "cased", 0, True),
]


def test_span_dollar_law_over_generator():
    """Proposition: A page whose single dollar signs pair as a span reads as the text it renders; the
    verdict is that of the page without the dollar signs."""
    from hypothesis import given, settings
    from hypothesis import strategies as st

    claims = st.text(alphabet="%-.7a", min_size=1, max_size=2)
    pages = st.sampled_from(
        ["$7$", "$7$ a", "$7$a", "$7$aa", "$a$", "$a$ 7", "$a$7", "$a$77", "$a$7a", "$a$a7"]
    )

    @settings(derandomize=True, max_examples=60, deadline=None)
    @given(claims, pages, st.booleans(), st.integers(0, 2))
    def check(claim, page, exact_case, k):
        text = schema.Text(claim, k, exact_case=exact_case)
        got = text_claims.present(schema.Present(text), views.html(f"<p>{page}</p>"))[0]
        want = text_claims.present(schema.Present(text), views.html(f"<p>{page.replace('$', '')}</p>"))[0]
        assert got is want, (claim, page, exact_case, k, got, want)

    check()


@pytest.mark.parametrize("claim,page,level,k,found", SPAN_DOLLAR_ROWS)
def test_span_dollar_row(claim, page, level, k, found):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them
    (hand rows, a reproduction check of the generated relation)."""
    view = views.html(f"<p>{page}</p>")
    text = schema.Text(claim, k, exact_case=(level == "cased"))
    assert text_claims.present(schema.Present(text), view)[0] is found
