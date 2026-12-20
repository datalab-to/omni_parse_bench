"""The single-dollar math span reader (`mathspans`), the one both the text path and the equation path use."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from support.work_lines import assert_linear_work

from omni_parse_bench import chain
from omni_parse_bench.math import mathread, mathspans
from omni_parse_bench.reading import views


def bodies(s: str) -> list[str]:
    """The single-dollar spans' bodies."""
    return [x.body for x in mathspans.find(s) if not x.display]


# 1. Spans pair adjacent dollars, so the words between two spans are never a span of their own.
@pytest.mark.parametrize(
    "text, found",
    [
        ("$a$ and $b$", ["a", "b"]),
        ("$a$ and $b__c$ and $d$", ["a", "d"]),  # a blank is no math, and it still holds its dollars
        # a page that pads its math ("$ x_1 $"): padded plain math reads too
        ("$ P=0.0074 $ and $ P=0.0089 $ ok $ x_1 $", ["P=0.0074", "P=0.0089", "x_1"]),
        ("$x^2$ and $y$", ["x^2", "y"]),
    ],
)
def test_spans_pair_adjacent_dollars(text, found):
    assert [b.strip() for b in bodies(text)] == found


# 2. A dollar with no partner is a stray (currency); a price before math does not take the math's dollar.
@pytest.mark.parametrize(
    "text, found",
    [
        ("Cost $ and $x$", ["x"]),
        ("$5.00 for $U$", ["U"]),
        ("US$5 and the $U$ test", ["U"]),
        ("$92,000; Net +$60,000", []),  # two prices
        ("$5$6", ["5"]),  # a bare number hugged by dollars is a span (`$7$7` reads `77`)
        ("$100-$200", []),
        ("Cost $ and $ x $ now", [" x "]),  # on a tie the earlier dollar is the stray
        ("in $ and $ out", []),  # two lowercase letters padded are a word
    ],
)
def test_a_dollar_without_a_partner_is_a_stray(text, found):
    assert bodies(text) == found


# 3. Escaped dollars and runs of two or more are not single dollars.
@pytest.mark.parametrize(
    "text, found",
    [
        (r"x \$5 and \$6", []),
        (r"x \$5 and \$6 and $y$", ["y"]),
        ("$$x$$ and $y$", ["y"]),
    ],
)
def test_escaped_dollars_and_dollar_runs_are_not_delimiters(text, found):
    assert bodies(text) == found


# 4. A block ends a line: a span never crosses one, in either path.
@pytest.mark.parametrize("html", ["<p>$a</p><p>b$</p>", "<table><tr><td>$x</td><td>y$</td></tr></table>"])
def test_a_span_never_crosses_a_block(html):
    assert text_path_math(html) == []
    assert "$" in chain.fold_text(views.text(html))


def test_a_break_or_an_image_may_sit_inside_a_span():
    assert text_path_math("<p>$x<br>_1$</p>") == [("x _1", False)]


# 5. Whether a span is maths is decided from that span, never from other spans on the page.
def test_another_padded_span_never_changes_a_spans_verdict():
    lone = "in $ and $ out"
    padded_page = lone + " and $ x_1 $"
    assert bodies(lone) == []
    assert " and " not in bodies(padded_page)


@pytest.mark.parametrize("text", ["$ p $", "$ x $", "($ n $)", "$ FeS $", "$ ΔG $", "$ OR $"])
def test_a_padded_variable_reads_as_its_letters(text):
    [span] = mathspans.find(text)
    assert span.body.strip() == text.strip("()$ ").strip()


# 6. A display may hold single dollars (a \tag with its own math), and an unpaired `$$` is a stray.
def test_a_display_may_hold_single_dollars():
    spans = mathspans.find(r"$$ x \tag{ $\dagger$ } $$")
    assert [(x.display, x.body.strip().startswith("x")) for x in spans] == [(True, True)]


def test_an_unpaired_display_delimiter_is_a_stray():
    spans = mathspans.find("$$ 1+x)\\left(1-3 x\\right.\n\nDividend.\n\n$$ \\begin{array}{c}a\\end{array} $$")
    assert [x.display for x in spans] == [True]
    assert "begin{array}" in spans[0].body


# 8. Two prose words must be next to each other with only a blank between them: capital points with a sign
# or a control word between them are maths ("AOB = BOC = COD"), two capital words side by side are prose.
def test_a_span_of_capital_words_is_math():
    assert bodies(r"$\angle AOB = \angle BOC = \angle COD = 60^\circ$")
    assert bodies(r"$AB = CD$")
    assert not bodies(r"$AB CD$")
    assert not bodies(r"$AB = CD EF$")


def test_a_span_of_lowercase_words_is_prose():
    assert not bodies(r"$____ Date paid ____ Balance$")


# 9. The equation path reads what the text path reads: a span in an image's alt text, and a delimiter that
# starts first.
def test_math_in_an_images_alt_text_is_read():
    assert text_path_math("<p><img alt='so $a_1$ here'></p>") == [("a_1", False)]


def test_the_span_that_starts_first_is_the_span():
    # `\( b$ c \)` is no math to the text path (padded, no LaTeX), so it stays `$ b$ c $` and its dollars are
    # no delimiters of the text around it; the dollar in its body still pairs with the first, and that span,
    # starting first, holds the `\(..\)`
    assert text_path_math(r"<p>$a \( b$ c \)</p>") == [("a $ b", False)]


# 10. A padded span around LaTeX before a digit is math, a display does not take the dollar
# after it, and a `\begin` that never ends in its block does not swallow the blocks after it.
@pytest.mark.parametrize(
    "text, found",
    [
        ("0.1 $ \\pm $0.0", [" \\pm "]),
        ("1.73$ \\pm $0.154 mg/mL, 2.17$ \\pm $0.173", [" \\pm ", " \\pm "]),
        ("x $ \\alpha $2 and $ \\beta $ y", [" \\alpha ", " \\beta "]),
        ("$2.7 $2.2", []),
    ],
)
def test_a_padded_span_around_latex_before_a_digit_is_math(text, found):
    assert bodies(text) == found


def test_a_display_does_not_take_the_dollar_after_it():
    assert [x.body for x in mathspans.find("$$x$$$5.00") if x.display] == ["x"]


def test_an_unfinished_environment_does_not_swallow_the_next_blocks():
    html = (
        "<p>[\\left{\\begin{aligned} a &=1</p><p>$$ x = 1 $$</p>"
        "<p>$$ \\begin{aligned} b \\end{aligned} $$</p>"
    )
    assert [tex.strip() for tex, _ in text_path_math(html)] == ["x = 1", "\\begin{aligned} b \\end{aligned}"]


# 11. A lone later dollar does not turn a display into an inline span, and the padding check stays linear.
@pytest.mark.parametrize("text", ["$$x^2$$ and $", "$$x^2$$ cost $"])
def test_a_display_stays_a_display_beside_a_lone_dollar(text):
    assert [(x.body, x.display) for x in mathspans.find(text)] == [("x^2", True)]


def test_math_mode_currency_is_math():
    assert bodies(r"cost = $\$412$. min = $\$178$.") == [r"\$412", r"\$178"]


def _cold() -> None:
    """Clear the readers' caches, so a repeated input costs the work of a first read."""
    mathspans._found.cache_clear()


_PADDING_SIZES = (1000, 2000, 10000)
_PADDING_PER_UNIT = 24
_PADDING_FULL = 10000


def test_the_padding_check_is_linear():
    def find(n: int) -> None:
        _cold()
        mathspans.find("$ " + "_a" * n + "$")

    assert_linear_work(lambda n: lambda: find(n), sizes=_PADDING_SIZES, per_unit=_PADDING_PER_UNIT)
    find(_PADDING_FULL)


# 12. A display holding math of its own in `\text{...}` is one display, not the spans inside it.
def test_a_display_holding_inline_math_in_its_text_is_one_display():
    tex = r"W(a,b)=\begin{cases} 1 & \text{if $b\neq 0$,} \\ 0 & \text{if $a=0$, $b=0$.} \end{cases}"
    spans = mathspans.find(f"$${tex}$$")
    assert [(x.display, x.body) for x in spans] == [(True, tex)]


# 7. No dollar span holds a \(..\) span, or part of one.
@pytest.mark.parametrize("s", ["$5.00 a2&$", "$$ a2 $$", "$x a2$"])
def test_no_dollar_span_holds_a_paren_span(s):
    a2 = (s.index("a2"), s.index("a2") + 2)
    assert mathspans.find(s)
    assert not mathspans.find(s, apart=(a2,))
    # nor part of one
    assert not mathspans.find(s, apart=((a2[0] - 1, len(s) + 3),))


def test_a_paren_span_leaves_the_dollar_spans_beside_it():
    assert [x.body for x in mathspans.find("$y$ a2 $z$", apart=((4, 6),))] == ["y", "z"]
    # a pair inside the place of one is not cut by it
    assert [x.body for x in mathspans.find("$x$", apart=((0, 3),))] == ["x"]


def test_a_display_does_not_swallow_the_inline_spans_after_it():
    html = "$$ a=b $$ then $ x_1 $ and $ y_2 $ and $$ c=d"
    assert [(x.display, x.body.strip()) for x in mathspans.find(html)][:1] == [(True, "a=b")]
    assert "x_1" in [x.body.strip() for x in mathspans.find(html) if not x.display]


# A stray "\(" early on a page, and a "\)" only much later (a list's "2\)"), with dollar math between.
STRAY_PAREN = (
    "<p>so x_1)$ \\( \\Upsilon$\nIf $J_{i}(\\mathbf{u})$, $u \\in \\Omega$ following assumptions "
    "about the gradient are associated with the GNE.\n2\\)</p>"
)


def test_a_stray_paren_does_not_unpair_the_dollar_math_after_it():
    from omni_parse_bench.scorers.unit_tests import ops

    assert ops.match_math(r"J_i(\mathbf{u}), u \in \Omega", STRAY_PAREN)[0]


def test_a_paren_span_between_two_stray_dollars_is_read_by_both_paths():
    from omni_parse_bench.scorers.unit_tests import ops

    html = "<p>$5.00 \\(a_2\\)&amp;$ </p>"
    assert text_path_math(html) == [("a_2", False)]
    assert ops.match_math("a_2", html)[0]
    assert chain.fold_text(views.text(html)) == "$5.00 a2&$"


# 13. The spans the reader finds: the dollars are paired in the text the page reads as
# (`views.reading`, then `normalize.read_math`).
@pytest.mark.parametrize(
    "html, found",
    [
        # an escaped dollar is the dollar it names
        ("<p>&#36;x&#36;</p>", [("x", False)]),
        ("<p>&dollar;x&dollar;</p>", [("x", False)]),
        ("<p>&#x24;x&#x24;</p>", [("x", False)]),
        # a tag's remnant does not leak into a span that starts in an image's alt text
        ("<p><img alt='$q_1$'>\\($</p>", [(" \\(", False)]),
        # an inline tag between dollars is not a character of the text
        ("<p>$$x$<b>$$</p>", [("x", True)]),
        ("<p>$\\(b\\)$</p>", [("b", False)]),
        # \( \) is rewritten before the dollars are paired
        ("<p>$$y^2$$ \\(a_2\\) and $5.00 </p>", [("y^2", True), ("a_2", False)]),
        ("<p>$$y^2$$ <math>c_1</math> and $5.00 </p>", [("y^2", True), ("c_1", False)]),
        # no dollar span holds a \( \): the dollars around one are strays (rule 7)
        ("<p>$5.00 \\(a_2\\)&amp;$ </p>", [("a_2", False)]),
        ("<p>$$y^2$$ \\(a_2\\) $$ </p>", [("y^2", True), ("a_2", False)]),
        # a "\(" whose "\)" comes only after dollars is a stray: the dollars pair as if it were not there
        (STRAY_PAREN, [(" \\( \\Upsilon", False), ("J_{i}(\\mathbf{u})", False), ("u \\in \\Omega", False)]),
        ("<p>$5 <math>x_1</math> $6</p>", [("x_1", False)]),
        # <br> is a space, not a character that is none
        ("<p>$5.00<br>$U$<br>$5.00</p>", [("U", False)]),
        # a block ends the line
        ("<p>$$ $x_1$ $$</p><p>$$ </p>", [(" $x_1$ ", True)]),
    ],
)
def test_the_reader_reads_the_spans(html, found):
    assert sorted(text_path_math(html)) == sorted(found)


def text_path_math(html: str) -> list[tuple[str, bool]]:
    """The math spans the text path (`fold.fold` of `views.text`) reads, as (body, display): each span
    `mathspans.find` returns on the text it is given (also those it does not convert: math too long to read),
    and each `\\(..\\)` it reads as text, placed in that text where it replaced the `\\(..\\)`. As for any two
    spans, where two overlap the one that starts first is the span, so a `\\(..\\)` inside a span `find`
    returns is a part of that span's body."""
    spans, calls, placed = [], [], []
    find, display, sub = mathspans.find, mathread._display_or_paren, views.Seq.sub

    def spy_find(s, apart=()):
        out = find(s, apart)
        if spans and apart == () and s.startswith("$") and s.endswith("$"):
            return out  # a \\(..\\) left as `$..$`, read alone: the paren is its span
        spans.append(
            [
                (
                    x.start,
                    x.end,
                    "".join("$" if c not in html and c not in "\u2029 " else c for c in x.body),
                    x.display,
                )
                for x in out
            ]
        )
        return out

    def spy_display(whole, body, *, keep_blanks=False):
        out = display(whole, body, keep_blanks=keep_blanks)
        if whole.startswith("\\("):
            calls.append((body, out))
        return out

    def spy_sub(self, pattern, repl, where=None):
        where = [] if where is None else where
        out = sub(self, pattern, repl, where)
        if pattern is mathread._PAREN_MATH:
            placed.extend(where)
        return out

    mathspans.find, mathread._display_or_paren, views.Seq.sub = spy_find, spy_display, spy_sub
    try:
        mathread.read_math(views.Seq(views.text(html)))
    finally:
        mathspans.find, mathread._display_or_paren, views.Seq.sub = find, display, sub
    if spans:
        [only] = spans
        assert only is not None
    # Note: a `\\(..\\)` that is not math (`out` is None) is written as `$..$`, which `find` decides on.
    both = [
        (a, b, body, False)
        for (a, b), (body, out) in zip(placed, calls, strict=True)
        if out is not None or body.strip()
    ]
    out, end = [], 0
    for a, b, body, display in sorted([*both, *(spans[0] if spans else [])], key=lambda x: x[0]):
        if a >= end:
            out.append((body, display))
            end = b
    return out


_TRACKING_ALPHABET = list("$\\()[]x_1 <>&#;brp/αж中é")
_TRACKING_MAX_SIZE = 14
_LINEAR_SCALE_DIVISORS = (20, 10, 5)


@given(st.text(st.sampled_from(_TRACKING_ALPHABET), max_size=_TRACKING_MAX_SIZE))
def test_the_text_view_that_tracks_its_source_is_the_text_view(s):
    q = views.reading(views.Seq.tracking(s))
    assert q.s == views.text(s)
    assert all(0 <= a <= b <= len(s) for a, b in zip(q.lo, q.hi, strict=True))


# 14. Linear in the size of the page, whatever the delimiters.
@pytest.mark.parametrize(
    "unit, full, per_unit",
    [("$", 20000, 100), ("_a", 10000, 40), ("&#36;", 5000, 120), ("<br>$x$", 3000, 640)],
    ids=["dollars", "padding", "entities", "breaks"],
)
def test_both_paths_are_linear_on_adversarial_pages(unit, full, per_unit):
    def read(n: int) -> None:
        _cold()
        body = "$ " + unit * n + "$" if unit == "_a" else unit * n
        html = f"<p>{body}</p>"
        mathread.read_math(views.Seq(views.text(html)))
        text_path_math(html)

    sizes = tuple(full // d for d in _LINEAR_SCALE_DIVISORS)
    assert_linear_work(lambda n: lambda: read(n), sizes=sizes, per_unit=per_unit)
    read(full)


# 15. A page with no dollar: `\[..\]` displays between paragraphs holding `\( .. \)`. A `\(..\)` the text path
# leaves as `$..$` (padded plain text) must not pair with the dollars of a display and swallow the paragraphs
# between them.
def test_displays_between_paragraphs_with_padded_plain_inline_math_are_found():
    html = (
        "<p>a nontrivial  \\( (k,g,s) \\) -multipole with  \\( s \\leq (k-2)g \\) , then</p>\n"
        "<p>\\[|G|\\geq b_{2}(k,g,s)\\geq\\frac{1}{2}M(k,g).\\]</p>\n"
        "<p>Proof. Note that  \\( b_{2}(k,g,s) \\geq 1 \\) . It is easy to check.</p>\n"
        "<p>\\[b_{2}(3,g-1,g-1)>b_{1}(3,g,g)\\]</p>"
    )
    found = text_path_math(html)
    assert [t for t, d in found if d] == [
        "|G|\\geq b_{2}(k,g,s)\\geq\\frac{1}{2}M(k,g).",
        "b_{2}(3,g-1,g-1)>b_{1}(3,g,g)",
    ]
    assert [t.strip() for t, d in found if not d] == ["(k,g,s)", "s \\leq (k-2)g", "b_{2}(k,g,s) \\geq 1"]
    from omni_parse_bench.scorers.unit_tests import ops

    assert ops.match_math("b_2(3, g - 1, g - 1) > b_1(3, g, g)", html)[0]


# 17. A "<" that starts no tag is text, to both paths: a display with "p'<q<3p'" and "r<p ... )>0" in it (the
# "<p" and its "\\leq q ... )>" are not a tag), then inline spans.
def test_a_raw_less_than_in_math_is_no_tag_to_either_path():
    html = (
        "<p>$$\\begin{cases}a,&\\text{for }p'<q<3p';\\\\ b,&\\text{for }q\\leq p'.\\end{cases}$$</p>\n"
        "<p>If $1\\leq r<p\\leq q\\leq\\infty$ and $1+(1+\\omega)(\\frac{1}{q}-\\frac{1}{p})>0$ then</p>"
    )
    assert [t for t, d in text_path_math(html) if not d] == [
        "1\\leq r<p\\leq q\\leq\\infty",
        "1+(1+\\omega)(\\frac{1}{q}-\\frac{1}{p})>0",
    ]
    assert "<p\\leq q" in views.text(html)


def test_whitespace_inside_dollar_signs_reads_the_same_whether_space_or_newline():
    from omni_parse_bench.reading import reader

    a = [(t.cls, t.text) for t in reader.read("<p>$ $</p>").tokens]
    b = [(t.cls, t.text) for t in reader.read("<p>$ \n\t $</p>").tokens]
    assert a == b == [("Sym", "$"), ("Space", " "), ("Sym", "$")]


def test_strike_tag_and_style_around_dollar_math_read_the_same():
    from omni_parse_bench.reading import reader

    a = [(t.cls, t.text, t.canon) for t in reader.read("<p><s>$<b>AA</b></s>$0</p>").tokens]
    css = (
        '<p><span style="text-decoration:line-through">$<span style="font-weight:bold">AA</span></span>$0</p>'
    )
    b = [(t.cls, t.text, t.canon) for t in reader.read(css).tokens]
    assert a == b


def test_pua_e002_in_math_page_reads_as_drawn():
    from omni_parse_bench.math import mathread

    q, _, found = mathread.read_math(views.Seq("\\(\\bad\\) \ue002 $x$"))
    assert "\ue002" in q.s
    assert any(x.body == "x" for x in found)


@pytest.mark.parametrize(
    "outer_tag, outer_css",
    [
        ("b", "font-weight:bold"),
        ("i", "font-style:italic"),
        ("u", "text-decoration:underline"),
        ("s", "text-decoration:line-through"),
        ("sup", "vertical-align:super"),
        ("sub", "vertical-align:sub"),
    ],
)
@pytest.mark.parametrize(
    "inner_tag, inner_css",
    [
        ("b", "font-weight:bold"),
        ("i", "font-style:italic"),
        ("u", "text-decoration:underline"),
        ("s", "text-decoration:line-through"),
        ("sup", "vertical-align:super"),
        ("sub", "vertical-align:sub"),
    ],
)
def test_nested_marks_around_and_inside_dollar_math_match_css(outer_tag, outer_css, inner_tag, inner_css):
    """Adjacent runs with the same mark set are one run across every mark (bold, italic, underline,
    strike, sup, sub), so nested tags and CSS spans read identically."""
    from omni_parse_bench.reading import reader

    h_tag = f"<p><{outer_tag}>$<{inner_tag}>AA</{inner_tag}></{outer_tag}>$0</p>"
    h_css = f'<p><span style="{outer_css}">$<span style="{inner_css}">AA</span></span>$0</p>'
    assert [(t.cls, t.text, t.canon) for t in reader.read(h_tag).tokens] == [
        (t.cls, t.text, t.canon) for t in reader.read(h_css).tokens
    ]
    in_tag = f"<p>$x<{outer_tag}>a<{inner_tag}>b</{inner_tag}></{outer_tag}>$</p>"
    in_css = f'<p>$x<span style="{outer_css}">a<span style="{inner_css}">b</span></span>$</p>'
    assert [(t.cls, t.text, t.canon) for t in reader.read(in_tag).tokens] == [
        (t.cls, t.text, t.canon) for t in reader.read(in_css).tokens
    ]


@pytest.mark.parametrize(
    "dropped, plain",
    [
        (
            '<p><b>$x<span style="font-weight:normal">y</span>z$</b></p>',
            "<p><b>$x</b>y<b>z$</b></p>",
        ),
        ('<p><s style="text-decoration:none">$x$</s></p>', "<p>$x$</p>"),
        ('<p><u style="text-decoration:none">$x$</u></p>', "<p>$x$</p>"),
        ('<p><sup style="vertical-align:baseline">2</sup></p>', "<p>2</p>"),
    ],
)
def test_css_drop_and_own_override_tag_marks(dropped, plain):
    """CSS `font-weight:normal`, `text-decoration:none`, and `vertical-align:baseline` take off the
    inherited or element-own mark."""
    from omni_parse_bench.reading import reader

    assert [(t.cls, t.text, t.canon, t.marks) for t in reader.read(dropped).tokens] == [
        (t.cls, t.text, t.canon, t.marks) for t in reader.read(plain).tokens
    ]
