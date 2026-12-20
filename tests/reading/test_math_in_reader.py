"""Inline `$..$`/`$$..$$`/`\\(..\\)`/`\\[..\\]` and `<math>` expansion in the reader
(A1, A2; math_spans, math_across_markup)."""

import itertools

import pytest
from support.matching import found

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def test_a_math_element_is_read_as_its_source_draws():
    d = reader.read(
        '<p>a</p><math><semantics><mi>x</mi><annotation encoding="application/x-tex">x^2</annotation>'
        "</semantics></math>"
    )
    drawn = [(t.cls, t.canon, t.markup) for t in d.tokens if t.math]
    assert drawn == [("Word", "x", frozenset()), ("Mark", "2", frozenset({"sup"}))]
    assert drawn == [(t.cls, t.canon, t.markup) for t in reader.read("<p>$x^2$</p>").tokens]


def test_empty_math_element_emits_no_delimiters():
    assert [(t.cls, t.text) for t in reader.read("<p>aaa <math><b>aaaa</b></math> aaaaa</p>").tokens] == [
        ("Word", "aaa"),
        ("Space", " "),
        ("Word", "aaaa"),
        ("Space", " "),
        ("Word", "aaaaa"),
    ]
    assert [(t.cls, t.text) for t in reader.read("<p>aaa <math></math> aaaaa</p>").tokens] == [
        ("Word", "aaa"),
        ("Space", " "),
        ("Word", "aaaaa"),
    ]


@pytest.mark.parametrize(
    "html, shape",
    [
        ("<p>a \ufffc b</p>", [("Word", 0), ("Space", 0), ("Sym", 0), ("Space", 0), ("Word", 0)]),
        ("<p>$x^2$ \ufffc</p>", [("Word", 1), ("Mark", 1), ("Space", 0), ("Sym", 0)]),
        ("<p>\ufffc$x^2$\ufffc</p>", [("Sym", 0), ("Word", 1), ("Mark", 1), ("Sym", 0)]),
        (
            "<p>x\ufffcy $a+b$</p>",
            [("Word", 0), ("Sym", 0), ("Word", 0), ("Space", 0), ("Word", 1), ("Sym", 1), ("Word", 1)],
        ),
    ],
)
def test_the_character_that_stands_for_a_math_span_in_the_scan_is_a_symbol_on_the_page(html, shape):
    tokens = reader.read(html).tokens
    assert [(t.cls, int(t.math)) for t in tokens] == shape
    assert all(t.text == "\ufffc" for t in tokens if t.cls == "Sym" and not t.math)


def test_a_maths_span_draws_the_tokens_of_its_html_drawing():
    def drawn(html):
        return [(t.cls, t.canon, t.markup, t.marks) for t in reader.read(html).tokens if t.cls != "Space"]

    tex = r"<p>$x^{2}$ $y_{1}$ $\sout{b}$ $\underline{u}$</p>"
    assert all(t.math for t in reader.read(tex).tokens if t.cls != "Space")
    assert drawn(tex) == drawn("<p>x<sup>2</sup> y<sub>1</sub> <s>b</s> <u>u</u></p>")


def test_math_bold_italic_glyphs_and_bold_math_markup():
    assert [(t.cls, t.text, t.canon, t.markup) for t in reader.read("<p>𝐄 𝐸 𝔼</p>").tokens] == [
        ("Word", "𝐄", "E", frozenset({"bold"})),
        ("Space", " ", " ", frozenset()),
        ("Word", "𝐸", "E", frozenset({"italic"})),
        ("Space", " ", " ", frozenset()),
        ("Word", "𝔼", "𝔼", frozenset()),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p><b>$E$</b></p>").tokens] == [
        ("Word", "E", frozenset({"bold"}))
    ]


def test_a_maths_span_draws_tokens_with_their_real_block_line_cell_and_offsets():
    doc = reader.read("<table><tr><td>a $x+y$</td></tr></table>")
    a = doc.tokens[0]
    assert a.cell is not None and a.block >= 0 and a.line >= 0
    drawn = [t for t in doc.tokens if t.math]
    assert [(t.cls, t.canon, t.block, t.line, t.cell, t.math) for t in drawn] == [
        ("Word", "x", a.block, a.line, a.cell, True),
        ("Sym", "+", a.block, a.line, a.cell, True),
        ("Word", "y", a.block, a.line, a.cell, True),
    ]
    assert [(t.start, t.end) for t in drawn] == [(2, 3), (3, 4), (4, 5)]
    assert "".join(doc.text[t.start : t.end] for t in drawn) == "x+y"


def test_a_maths_span_draws_its_tokens():
    toks = reader.read("<p>$x+y$</p>").tokens
    assert [(t.cls, t.canon, t.math) for t in toks] == [
        ("Word", "x", True),
        ("Sym", "+", True),
        ("Word", "y", True),
    ]


def test_maths_on_cached_lines_and_mixed_maths_elements_draw_tokens_with_real_offsets():
    doc = reader.read("<p>$x+y$</p><p>$x+y$</p><math>z</math><p>$x+y$</p>")
    by_block: dict[int, list] = {}
    for t in doc.tokens:
        if t.math:
            by_block.setdefault(t.block, []).append(t)
    assert [[t.canon for t in toks] for toks in by_block.values()] == [
        ["x", "+", "y"],
        ["x", "+", "y"],
        ["z"],
        ["x", "+", "y"],
    ]
    for toks in by_block.values():
        assert all(doc.text[t.start : t.end] == t.text for t in toks)
        assert all(a.end == b.start for a, b in itertools.pairwise(toks))


def test_nary_limit_binary_canon():
    for html in ("<p>∑<sub>i=1</sub></p>", "<p>∑ᵢ₌₁</p>"):
        tok = reader.read(html).tokens[0]
        assert (tok.cls, tok.text, tok.canon) == ("Sym", "∑", "Σ"), html
    assert reader.read(r"<p>$\sum_{i=1}$</p>").tokens[0].canon == "Σ"

    for html in ("<p>∑<sub>i</sub></p>", "<p>∑ᵢ</p>"):
        tok = reader.read(html).tokens[0]
        assert (tok.cls, tok.text, tok.canon) == ("Sym", "∑", "∑"), html
    assert reader.read(r"<p>$\sum_i$</p>").tokens[0].canon == "∑"

    tok_plus = reader.read("<p>⨁<sub>i</sub></p>").tokens[0]
    assert (tok_plus.cls, tok_plus.text, tok_plus.canon) == ("Sym", "⨁", "⊕")
    assert reader.read(r"<p>$\sum_{i=1}^n$</p>").tokens[0].canon == "Σ"
    assert reader.read(r"<p>$\bigoplus_i$</p>").tokens[0].canon == "⊕"


def test_group_only_slash_parens():
    for html in (
        "<p>(x^2)/y</p>",
        "<p>(x<sup>2</sup>)/y</p>",
        "<p>(x²)/y</p>",
        "<p>y/(x^2)</p>",
        "<p>$(x^2)/y$</p>",
        "<p>$y/(x^2)$</p>",
    ):
        toks = reader.read(html).tokens
        parens = [t for t in toks if t.cls == "Sym" and t.text in ("(", ")")]
        assert len(parens) == 2 and all(t.group_only for t in parens), html
    for html in ("<p>(x+2)/y</p>", "<p>(xy^2)/y</p>", "<p>(x^2) / y</p>"):
        toks = reader.read(html).tokens
        assert not any(t.group_only for t in toks), html
    drawn = reader.read(r"<p>$(x^2)/y$</p>").tokens
    html = reader.read("<p>(x<sup>2</sup>)/y</p>").tokens
    assert [(t.cls, t.canon, t.markup, t.group_only) for t in drawn] == [
        (t.cls, t.canon, t.markup, t.group_only) for t in html
    ]


@pytest.mark.parametrize(
    "gold, out",
    [("$5", "$\\$5$"), ("50%", "$50\\%$"), ("costs $5", "costs $\\$5$ today"), ("1½%", "$1½\\% $−3/s")],
)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_an_escaped_currency_or_percent_in_math_reads_like_html(gold, out, point):
    assert found(gold.replace(" today", ""), out, point)


def test_an_escaped_dollar_is_never_a_math_delimiter():
    gold = chain.tokens_of_gold("a \\$x_1\\$ b")
    assert [t.text for t in gold if t.text == "$"] == ["$", "$"]


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("x \\$1990% US$+2", "x \\$1990% US$+2"),
        ("US$1½€ \\$12.5 mM $−3 mM", "US$1½€ \\$12.5 mM $−3 mM"),
        ("US$1½€ $12.5 mM $−3 mM", "US$1½€ $12.5 mM $−3 mM"),
        ("$1 and $2", "$1 and $2"),
        ("a $x$ b", "a $x$ b"),
    ],
)
def test_an_output_equal_to_the_gold_reading_passes_and_math_pairing_only_adds(gold, out, point):
    assert found(gold, out, point, 0)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_the_literal_reading_never_pays_for_an_edit_inside_a_math_span(k):
    assert not found("$x^2$", "$x^<b>-2</b>$", "Words", k)
    assert not found("$x^2$", "$x^3$", "Words", k)


def test_a_gold_with_dollars_reads_as_the_text_view_reads_it():
    assert found("$x$", "x", "Words", 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_gold_dollar_pair_is_the_text_views_not_the_pages_escaped_dollar(point):
    assert not found("x $1990% US$+2", "x \\$1990% US$+2", point, 0)


def test_a_gold_script_group_is_the_unicode_superscript():
    assert found("$x^2$", "x²", "Words", 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_styled_math_in_an_output_reads_as_the_gold_text(point):
    assert found("$x_i$", "$x<sub>i</sub>$", point, 0)
    assert not found("$x^2$", "$x^<b>-2</b>$", point, 0)


def test_a_letter_substitution_inside_math_costs_one():
    assert not found("$cat$", "$bat$", "Words", 0) and found("$cat$", "$bat$", "Words", 1)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_a_changed_digit_or_sign_inside_math_is_exact_at_every_budget(k):
    assert not found("$x^2$", "$x^3$", "Words", k)
    assert not found("$x^2$", "$x^<b>-2</b>$", "Words", k)
    assert not found("$x^-2$", "$x^2$", "Words", k)


def test_math_delimiters_are_the_text_views_not_cells():
    assert found("$x$", "x", "Words", 0)


def test_a_sign_after_a_caret_keeps_its_role_in_a_reflexive_formula():
    assert found("$x^-2$", "$x^-2$", "Words", 0) and found("x^-2 and", "x^-2 and", "Cased", 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "gold, out",
    [("x_-1", "x_1"), ("x_1", "x_-1"), ("x_-1 and", "x_1 and"), ("x^-2", "x^2")],
)
def test_a_sign_after_an_underscore_or_caret_is_never_an_edit(gold, out, point, k):
    assert not found(gold, out, point, k)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "text",
    ["$10^5$", "$x^2$", "\\[x^2\\]", "$$x^2$$", "$x^{-1}$", "$a \\neg b$", "\\(10^5\\)", "see $x_i$ here"],
)
def test_a_gold_with_math_equals_itself(text, point):
    assert found(text, text, point, 0)


@pytest.mark.parametrize("text", ["\\(\\)", "a \\(\\) b", "\\(x", "a $ b", "$$"])
def test_empty_or_unclosed_delimiters_are_literal_text(text):
    assert found(text, text, "Words", 0)
    assert all(t.cls != "Unsupported" for t in chain.tokens_of_gold(text))


def test_a_sign_after_an_underscore_in_a_longer_context_fails_at_k5():
    assert not found("the value x_-1 is stored", "the value x_1 is stored", "Words", 5)


@pytest.mark.parametrize("k", [0, 1])
def test_an_inserted_dollar_before_a_number_in_math_gold_passes_by_the_pinned_pairing(k):
    assert found("$n = 10$ revenue", "$n = $10$ revenue", "Words", k)


@pytest.mark.parametrize("k", [0, 1])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("$0.05$ μη", "$ 0.05$ μη"),
        ("Итого 7% $0.05$", "Итого 7% $ 0.05$"),
        ("價格 m³ κοσμος $0.05$ $0.05$ ID", "價格 m³ κοσμος $0.05$ $ 0.05$ ID"),
    ],
)
def test_a_space_after_the_dollar_of_a_math_gold_span_is_still_the_span(gold, out, k):
    assert found(gold, out, "Words", k)


def test_the_first_stray_dollar_before_x_is_outside_the_window():
    gold = chain.tokens_of_gold("$x + y$ H₂O $n = 10$ [12] мир H₂O")
    page = "<p>$x + y$ H₂O $n = $10$ [12] мир H₂O</p>"
    assert not chain.match(gold, chain.tokens_of_output(page), "Words", 2)


def test_blame_does_not_crash_on_a_math_quantity_with_a_rule_off():
    gold, out = chain.tokens_of_gold("$n = 10$ n"), chain.tokens_of_output("<p>$n = 10$ $n</p>")
    assert chain.blame(gold, out, "Words", 6) is not None


@pytest.mark.parametrize("k", [0, 1])
def test_a_number_after_a_padded_span_makes_it_a_price_run(k):
    assert not found("12.5 $0.05$ 12.5 мир", "12.5 $ 0.05$ 12.5 мир", "Words", k)


def test_math_element_reads_as_text():
    assert "\\(Q(1)^2\\)" in views.text("<p>Let <math>Q(1)^2</math> hold</p>")


@pytest.mark.parametrize(
    "maths",
    ["<math>T = 20.3, p &lt; 0.0001</math>", "<p>$T = 20.3$, $p &lt; 0.0001$</p>"],
)
@pytest.mark.parametrize("prose", ["T = 20.3, p < 0.0001", "T=20.3,p<0.0001"])
def test_a_statistic_in_maths_and_in_prose_is_found_both_ways(maths, prose):
    def pfound(claim: str, page: str) -> bool:
        return text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(page))[0]

    assert pfound(prose, maths)
    assert pfound(prose, f"<p>{prose.replace('<', '&lt;')}</p>")


def test_math_keeps_the_space_after_a_command_and_in_text():
    assert chain.fold_text(r"$\alpha b$") == "αb"
    assert "is the" in chain.fold_text(r"$\text{is the}$")


@pytest.mark.parametrize(
    "html, number",
    [
        ("<p>Fee: $____</p><p>12</p><p>34</p><p>$____</p>", "12"),
        ("<p>Deposit $___ 10% of $___</p>", "10%"),
    ],
)
def test_dollars_around_a_form_blank_arent_math(html, number):
    assert text_claims.found(schema.Number(number), views.html(html))[0]


def test_two_prices_are_never_the_ends_of_one_math_span():
    assert chain.fold_text("$92,000; Net +$60,000") == "$92,000; net +$60,000"
    got = chain.fold_text("Gross 8% / $92,000; Net +5% / +$60,000")
    assert got == "gross 8% / $92,000; net +5% / +$60,000"


def test_a_price_beside_math_is_not_its_span():
    html = "<p>Cost was US$5 and the Mann-Whitney $U$ test was run</p>"
    assert text_claims.found(schema.Text("the Mann-Whitney U test", 0), views.html(html))[0]


def test_inline_math_still_reads_as_its_text():
    assert chain.fold_text(r"Let $c_{\text{MC}}$ and $x_1$ be") == "let cmc and x1 be"


@pytest.mark.parametrize(
    "text, folded",
    [
        (r"$\ge$2 cas", "≥2 cas"),
        (r"$\pm$13.33", "±13.33"),
        (r"p $<$0.05", "p <0.05"),
        (r"n $=$12", "n =12"),
        (r"$-$5 dB", "-5 db"),
        (r"$x^2$1", "x21"),
        (r"$5\times$10", "5×10"),
        (r"$1.5\pm$0.2", "1.5±0.2"),
        ("$5$²", "52"),
    ],
)
def test_math_right_before_a_number_still_reads_as_math(text, folded):
    assert chain.fold_text(text) == folded


@pytest.mark.parametrize(
    "text, folded",
    [
        ("$5$6", "56"),
        ("$100-$200", "$100-$200"),
    ],
)
def test_digit_bounded_dollars_without_latex_stay_text(text, folded):
    assert chain.fold_text(text) == folded


def test_a_too_long_math_span_stays_text_and_the_next_span_still_converts():
    long = "x" * 130
    assert chain.fold_text(f"${long}$,$y$") == f"${long}$,y"


def test_paren_and_bracket_math_before_a_digit_is_not_two_prices():
    assert chain.fold_text(views.text(r"\(5\)6")) == "56"
    assert chain.fold_text(views.text(r"\(2\)3 and \(4\)")) == "23 and 4"
    assert chain.fold_text(views.text(r"\[5\]6")) == "56"


def test_a_freed_dollar_does_not_make_the_words_between_two_spans_a_variable():
    assert chain.fold_text(views.text("$a$ and $b__c$ and $d$")) == "a and $b__c$ and d"


@pytest.mark.parametrize(
    "text, folded",
    [
        ("$$ x $$", "x"),
        ("$$\nx\n$$", "x"),
        (r"\[ x \]", "x"),
        ("<p>$$ n $$</p>", "n"),
        ("$$a<br>$$", "a"),
    ],
)
def test_a_spaced_variable_in_display_math_reads_as_text(text, folded):
    assert chain.fold_text(views.text(text)) == folded


def test_spaced_variables_between_plain_dollars_are_prose():
    assert chain.fold_text(views.text("$a$ and $b__c$ and $d$")) == "a and $b__c$ and d"
