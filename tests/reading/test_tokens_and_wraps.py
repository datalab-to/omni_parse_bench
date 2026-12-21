"""Token classes, fixed edges, spans, markup/style marks, and line-end hyphen wraps (A1, D2, D8)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain, page
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def _toks(h: str, *, drop=("Space", "Break")) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text) for t in reader.read(h).tokens if t.cls not in drop
    ]


def _gold(s: str, **kw) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text)
        for t in reader.tokenize(s, **kw)
        if t.cls not in ("Space", "Break")
    ]


def _words(h: str) -> list[str]:
    return [x for c, x in _toks(h) if c == "Word"]


def _same_script_latin_greek(s: str) -> str:
    return "greek" if any("\u0370" <= c <= "\u03ff" for c in s) else "latin"


def _expected_wrap(left: str, right: str) -> bool:
    if _same_script_latin_greek(left) != _same_script_latin_greek(right):
        return False
    if left.isupper() and right[0].isupper():
        return True
    if right.islower():
        return left.islower() or left.istitle()
    return False


@settings(max_examples=25, deadline=None)
@given(
    left=st.sampled_from(("har", "HAR", "Har", "foo", "FOO", "Foo")),
    right=st.sampled_from(("bor", "BOR", "Bor", "bar", "BAR", "Bar", "β")),
    br=st.sampled_from(("<br>", " ", "  ")),
)
@example(left="har", right="bor", br=" ")
@example(left="HAR", right="BOR", br=" ")
@example(left="FOO", right="bar", br=" ")
@example(left="foo", right="Bar", br="<br>")
@example(left="Foo", right="bar", br=" ")
@example(left="foo", right="β", br=" ")
def test_wrap_case_and_script_symmetry(left: str, right: str, br: str) -> None:
    """D2 (wrap_flat / wrap_free): a hyphen wrap joins iff case and script agree across the break."""
    want = _expected_wrap(left, right)
    with witness_check(locals()):
        assert found(left + right, f"{left}-{br}{right}", "Words", 0) is want


def test_the_classes_of_the_design_table():
    assert _toks("<p>Total: -1,240.5 and +1.55; 45% $45 10kg 3万 1/2 1.2.3 10<sup>2</sup> (x)</p>") == [
        ("Word", "Total"),
        ("Sym", ":"),
        ("Qty", "-1,240.5"),
        ("Word", "and"),
        ("Qty", "+1.55"),
        ("Sym", ";"),
        ("Qty", "45%"),
        ("Qty", "$45"),
        ("Word", "10kg"),
        ("Qty", "3万"),
        ("Qty", "1"),
        ("Sym", "/"),
        ("Qty", "2"),
        ("Qty", "1.2.3"),
        ("Qty", "10"),
        ("Qty", "2"),
        ("Sym", "("),
        ("Word", "x"),
        ("Sym", ")"),
    ]


def test_token_edges_are_fixed_per_output():
    assert _words("<p>catalog</p>") == ["catalog"]
    assert _toks("<p>cat<sup>1</sup>alog</p>") == [("Word", "cat1alog")]
    assert _words("<p>Total Due</p>") == ["Total", "Due"] and _words("<p>TotalDue</p>") == ["TotalDue"]


def test_a_break_separates_lines_and_blocks():
    d = reader.read("<p>Total</p><p>Due<br>now</p>")
    assert [t.cls for t in d.tokens] == ["Word", "Break", "Word", "Break", "Word"]
    assert d.text == "Total\nDue\nnow"
    assert [b.kind for b in d.blocks] == ["text", "text"]


def test_a_source_line_break_in_a_paragraph_is_a_space():
    assert [t.cls for t in reader.read("<p>one\ntwo</p>").tokens] == ["Word", "Space", "Word"]


def test_token_spans_cover_the_document_text():
    d = reader.read("<p>Total  <b>Due</b>: 10</p><p>x</p>")
    assert "".join(t.text for t in d.tokens) == d.text
    assert all(d.text[t.start : t.end] == t.text for t in d.tokens)


def test_markup_stays_on_tokens():
    d = reader.read("<p><b>Bold</b> <i>it</i> <b><i>both</i></b></p>")
    assert [(t.text, sorted(t.markup)) for t in d.tokens if t.cls == "Word"] == [
        ("Bold", ["bold"]),
        ("it", ["italic"]),
        ("both", ["bold", "italic"]),
    ]


def test_checkboxes_and_numbered_lists_are_read():
    html = "<input type=checkbox checked><input type=radio><ol start=3><li>a<li>b</ol>"
    d = reader.read(html)
    assert _toks(html) == [
        ("Sym", "☒"),
        ("Sym", "☐"),
        ("Bullet", ""),
        ("Word", "a"),
        ("Bullet", ""),
        ("Word", "b"),
    ]
    assert [t.canon for t in d.tokens if t.cls == "Bullet"] == ["3. ", "4. "]


def test_a_hyphen_ending_a_line_before_a_lowercase_letter_is_a_wrap():
    assert _toks("<p>self-<br>aware</p>") == [("Word", "self"), ("Wrap", "-\n"), ("Word", "aware")]
    assert _toks("<p>co-\noperate</p>") == [("Word", "co"), ("Wrap", "-\n"), ("Word", "operate")]


def test_a_gold_string_has_no_wrap():
    assert "Wrap" in {c for c, _ in _gold("self-\naware")}
    assert _gold("self-\naware") == _toks("<p>self-\naware</p>")
    assert _gold("co-\noperate") == _toks("<p>co-\noperate</p>")


def test_css_style_span_keeps_token_markup_empty():
    plain = reader.read("<p>a word b</p>").tokens
    styled = reader.read('<p>a <span style="text-decoration:underline">word</span> b</p>').tokens
    assert [t.markup for t in styled] == [t.markup for t in plain]
    assert styled[2].marks == (frozenset({"underline"}),) * 4
    bold_tag = reader.read("<p>a <b>word</b> b</p>").tokens
    bold_css = reader.read('<p>a <span style="font-weight:bold">word</span> b</p>').tokens
    assert [(t.cls, t.text, t.canon, t.marks) for t in bold_tag] == [
        (t.cls, t.text, t.canon, t.marks) for t in bold_css
    ]


def test_token_hex_literal_and_tab_fields():
    hex_toks = [t for t in reader.read("<p>0x1F 0X0a x1F 0x</p>").tokens if t.cls != "Space"]
    assert [(t.canon, t.hex_literal) for t in hex_toks] == [
        ("0x1F", True),
        ("0X0a", True),
        ("x1F", False),
        ("0x", False),
    ]
    tab_toks = reader.read("<pre>a\tb c</pre>").tokens
    assert [(t.cls, t.text, t.tab) for t in tab_toks] == [
        ("Word", "a", False),
        ("Space", "\t", True),
        ("Word", "b", False),
        ("Space", " ", False),
        ("Word", "c", False),
    ]


def test_postal_code_x_between_digits_is_word_not_sym():
    postal = [(t.cls, t.text, t.canon) for t in reader.read("<p>X0X 0X0</p>").tokens]
    assert postal == [("Word", "X0X", "X0X"), ("Space", " ", " "), ("Word", "0X0", "0X0")]
    times_sym = [(t.cls, t.text, t.canon) for t in reader.read("<p>3×4</p>").tokens]
    assert times_sym == [("Qty", "3", "3"), ("Sym", "×", "×"), ("Qty", "4", "4")]


def test_free_blank_field():
    assert [t.free_blank for t in reader.read("<p>a + b</p>").tokens if t.cls == "Space"] == [True, True]
    assert [t.free_blank for t in reader.read("<p>5 kg</p>").tokens if t.cls == "Space"] == [False]
    assert [t.free_blank for t in reader.read("<p>US $5</p>").tokens if t.cls == "Space"] == [True]
    assert [t.free_blank for t in reader.read("<p>1.13, 3.99</p>").tokens if t.cls == "Space"] == [False]
    assert [t.free_blank for t in reader.read("<p>x <sup>2</sup></p>").tokens if t.cls == "Space"] == [False]
    assert [t.free_blank for t in reader.read("<p>x² y</p>").tokens if t.cls == "Space"] == [False]
    m_space = reader.read(r"<p>$2\quad 2$</p>").tokens
    assert [(t.cls, t.canon) for t in m_space if t.cls != "Space"] == [("Qty", "2"), ("Qty", "2")]
    m_op = reader.read(r"<p>$a \quad + \quad b$</p>").tokens
    assert [(t.cls, t.canon) for t in m_op if t.cls != "Space"] == [
        ("Word", "a"),
        ("Sym", "+"),
        ("Word", "b"),
    ]
    m_txt = reader.read(r"<p>$\text{if }x$</p>").tokens
    assert [(t.cls, t.canon, t.free_blank) for t in m_txt] == [
        ("Word", "if", False),
        ("Space", " ", False),
        ("Word", "x", False),
    ]


def test_wrap_ok_field():
    toks_ok = reader.read("<p>foo-<br>bar</p>").tokens
    assert [(t.cls, t.text) for t in toks_ok] == [("Word", "foo"), ("Wrap", "-\n"), ("Word", "bar")]
    # a wrap is a break between two lines of one block: a block break never marks the hyphen
    for html in (
        "<p>foo-</p><p>bar</p>",
        "<p>Foo-</p><p>bar</p>",
        "<p>FOO-</p><p>BAR</p>",
        "<p>FOO-</p>\n\n<p>JUST</p>",
        "<table><tr><td>foo-</td></tr><tr><td>bar</td></tr></table>",
    ):
        toks = reader.read(html).tokens
        assert not any(t.wrap_ok for t in toks), html
    for html in ("<p>FOO-</p><p>bar</p>", "<p>foo-</p><p>Bar</p>"):
        toks = reader.read(html).tokens
        assert not any(t.wrap_ok for t in toks), html


@pytest.mark.parametrize(
    "gold, out",
    [
        ("and post-test scores", "the pre- and post-test scores"),
        ("to long-term plan", "the short- to long-term plan"),
    ],
)
def test_a_hyphen_space_before_a_closed_class_word_is_no_wrap(gold, out):
    assert not found(gold, out, "Words")


def test_a_hyphen_space_before_an_ordinary_word_is_still_a_wrap():
    assert found("developers", "develop- ers", "Words")


@pytest.mark.parametrize("gold, out", [("fooBar", "foo- Bar"), ("foo\u03b2", "foo- \u03b2")])
def test_an_uppercase_or_other_script_word_after_hyphen_space_is_no_flat_wrap(gold, out):
    assert not found(gold, out, "Words", 0)


def test_a_double_space_hyphen_wrap_is_still_a_wrap():
    assert found("foobar", "foo-  bar", "Words", 0)


def test_a_hyphen_before_a_non_breaking_space_at_the_end_of_a_stretch_does_not_crash():
    assert found("pre- 1 1/2", "see pre-\u00a01 1/2 here", "Cased", 0)
    assert found("= pre- \u22123 \u20ac", "see =\u00a0pre- \u22123 \u20ac here", "Words", 1)


@pytest.mark.parametrize(
    "out, wrap",
    [
        ("HAR- BOR", True),
        ("har- bor", True),
        ("FOO- bar", False),
        ("foo- Bar", False),
        ("Foo- bar", True),
        ("foo- β", False),
    ],
)
def test_a_flat_wrap_needs_the_same_case_and_script_either_side_of_the_hyphen(out, wrap):
    gold = out.replace("- ", "")
    assert found(gold, out, "Words", 0) is wrap


@pytest.mark.parametrize(
    "page, wrap",
    [
        ("<p>non-<br>toxic</p>", True),
        ("<p>NON-<br>TOXIC</p>", True),
        ("<p>occa-<br>So</p>", False),
        ("<p>OCCA-<br>so</p>", False),
        ("<p>occa-</p><p>So</p>", False),
    ],
)
def test_a_line_wrap_needs_the_same_case_either_side_of_the_break(page, wrap):
    toks = chain.tokens_of_output(page)
    assert any(t.cls == chain.WRAP for t in toks) is wrap


@pytest.mark.parametrize("dash", ["—", "–", "‒", "−"])
def test_a_dash_followed_by_a_space_and_a_letter_is_no_wrap(dash):
    tokens = chain.tokens_of_output(f"<p>a{dash} b</p>")
    assert [t.cls for t in tokens] == ["Word", "Sym", "Space", "Word"]
    assert chain.match(chain.tokens_of_gold("a —"), chain.tokens_of_output("<p>a— b</p>"), "Cased", 0)


@pytest.mark.parametrize("hyphen", ["-", "‐", "‑"])
def test_a_hyphen_followed_by_a_space_and_a_letter_is_still_a_wrap(hyphen):
    assert [t.cls for t in chain.tokens_of_output(f"<p>devel{hyphen} oping</p>")] == [
        "Word",
        "Wrap",
        "Word",
    ]


@pytest.mark.parametrize("out", ["1 cop- aa", "1 cop-<br>aa"])
def test_a_lowercase_code_that_runs_on_past_a_line_end_hyphen_is_a_word(out):
    assert found("1 cop-aa", out, "Words")


def test_an_accent_that_stays_on_its_letter_does_not_end_a_word_for_the_capitals_hyphen():
    assert chain.fold_text("Пе\u0301РЕ- ДЕЛ") == "пе\u0301ре- дел"
    assert chain.fold_text("AB- Q\u0301r") == "ab- q\u0301r"
    assert chain.fold_text("ПЕ\u0301РЕ- ДЕЛ") == "пе\u0301ре- дел"
    assert text_claims.found(schema.Text("ПЕ\u0301РЕДЕЛ", 0), views.html("<p>ПЕ\u0301РЕ- ДЕЛ</p>"))[0]


def test_a_line_end_dash_isnt_a_hyphen():
    assert text_claims.found(schema.Text("northsouth", 0), views.html("<p>north\u2014\nsouth</p>"))[0]
    assert chain.fold_text("north\u2212\nsouth") != chain.fold_text("northsouth")
    assert chain.fold_text("north\u2014 south") != chain.fold_text("northsouth")


def test_a_line_end_hyphen_before_a_capital_stays():
    assert chain.fold_text("well-\nKnown") != chain.fold_text("wellKnown")


@pytest.mark.parametrize(
    "upper, lower",
    [
        ("RE- M", "re- m"),
        ("R- M", "r- m"),
        ("DEVELOP-\nERS", "develop-\ners"),
        ("ANGLO- SAXON", "anglo- saxon"),
        ("CAFÉ- ALI", "café- ali"),
        ("<p>HEAD-</p><p>QUARTERS</p>", "<p>head-</p><p>quarters</p>"),
    ],
)
def test_a_line_end_hyphen_in_capitals_folds_as_in_lower_case(upper, lower):
    assert chain.fold_text(views.text(upper)) == chain.fold_text(views.text(lower))


@pytest.mark.parametrize("s", ["Anglo- Saxon", "aB- C", "a- B", "RE- Mx", "AB- 1", "AB- \u4e2d"])
def test_a_capital_after_a_word_in_lower_or_mixed_case_keeps_the_hyphen(s):
    assert "- " in chain.fold_text(s)


def test_a_line_end_hyphen_after_a_decomposed_letter_is_joined_as_after_a_composed_one():
    assert chain.fold_text("caf\u0065\u0301- ali") == chain.fold_text("caf\u00e9- ali") == "café- ali"
    assert text_claims.found(schema.Text("caféali", 0), views.html("<p>caf\u0065\u0301- ali</p>"))[0]


def test_a_line_end_hyphen_joins_across_a_block_break_as_across_a_line_break():
    assert text_claims.order(
        text_claims.Order("Progressive Head- quarters", "New York", 0),
        views.html("<p>at the Progressive Head-</p>\n<p>quarters in New York</p>"),
    )[0]


def test_page_lines_joins_only_wrap_tokens():
    assert [ln.text for ln in page.lines(views.html("<p>a<br>b</p>"))] == ["a", "b"]
    assert [ln.text for ln in page.lines(views.html("<p>head-<br>ing</p>"))] == ["head- ing"]
    assert [ln.text for ln in page.lines(views.html("<p>head\u00ad<br>ing</p>"))] == ["head- ing"]
    assert [ln.text for ln in page.lines(views.html("<p>head-<br>Ing</p>"))] == ["head-", "Ing"]
