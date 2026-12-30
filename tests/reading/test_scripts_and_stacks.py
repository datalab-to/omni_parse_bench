"""Superscript and subscript run roles, 4-writing equivalence, stacked indices, wholly-raised lines,
and footnote marks (D11, A2, A6)."""

import itertools

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic.gate1 import at
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.reader import QTY, SYM
from omni_parse_bench.reading.reader.qtyscan import SIGNS_SET
from omni_parse_bench.reading.views import html as html_view
from omni_parse_bench.scorers.unit_tests import ops, schema, text_claims

_SCRIPT_TOKENS = {
    "unit squared": ("m²", "m<sup>2</sup>", "$m^2$", "m2"),
    "unit squared, mathrm": ("m²", "m<sup>2</sup>", "$\\mathrm{m}^2$", "m2"),
    "letter squared": ("x²", "x<sup>2</sup>", "$x^2$", "x2"),
    "letter lowered": ("x₂", "x<sub>2</sub>", "$x_2$", "x2"),
    "formula count": ("CO₂", "CO<sub>2</sub>", "$CO_2$", "CO2"),
    "negative exponent": ("x⁻¹", "x<sup>-1</sup>", "$x^{-1}$", "x-1"),
    "negative exponent, two digits": ("x⁻¹²", "x<sup>-12</sup>", "$x^{-12}$", "x-12"),
    "charge": ("Cl⁻", "Cl<sup>-</sup>", "$Cl^-$", "Cl-"),
    "centred dot squared": ("⋅²", "⋅<sup>2</sup>", "$\\cdot^2$", "⋅2"),
    "group squared": ("(x)²", "(x)<sup>2</sup>", "$(x)^2$", "(x)2"),
    "number raised": ("10⁵", "10<sup>5</sup>", "$10^5$", "105"),
}
_SIGN_ONLY = {"charge"}
_POINTS = ("Id", "Cased", "Words")
_BUDGETS = (0, 1, 2)
_EVERY = [(p, k) for p in ("Id", "Words") for k in (0, 1, 2, 3)] + [("Cased", 0)]
_WORDS = [(p, k) for p, k in _EVERY if p == "Words"]

_STACK_SPELLINGS = [
    "x²₂",
    "x₂²",
    "x<sup>2</sup><sub>2</sub>",
    "x<sub>2</sub><sup>2</sup>",
    "$x_2^2$",
    "$x^2_2$",
]
_STACK_DISTINCT = ["x²₃", "x₃²", "x<sup>2</sup><sub>3</sub>", "x<sub>3</sub><sup>2</sup>"]
_STACK_LETTERS = ["x<sup>n</sup><sub>i</sub>", "x<sub>i</sub><sup>n</sup>", "xⁿᵢ", "xᵢⁿ"]


def _toks(h: str, *, drop=("Space", "Break")) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text) for t in reader.read(h).tokens if t.cls not in drop
    ]


def _stack_found(claim: str, page: str, *, exact_case: bool) -> bool:
    text = schema.Text(claim, 0, exact_case=exact_case)
    return text_claims.present(schema.Present(text), html_view(f"<p>{page}</p>"))[0]


@settings(max_examples=25, deadline=None)
@given(
    name=st.sampled_from(tuple(_SCRIPT_TOKENS)),
    form_g=st.integers(0, 2),
    form_p=st.integers(0, 2),
    point=st.sampled_from(_POINTS),
    k=st.integers(0, 2),
)
@example(name="unit squared", form_g=0, form_p=1, point="Cased", k=0)
@example(name="letter lowered", form_g=1, form_p=2, point="Words", k=0)
@example(name="negative exponent", form_g=0, form_p=2, point="Id", k=0)
@example(name="number raised", form_g=0, form_p=1, point="Words", k=1)
def test_four_writing_script_invariance_and_level_law(name, form_g, form_p, point, k):
    """D11/A2/A6: glyph, sup/sub markup, and TeX script agree at every point/budget
    and fold to plain at Words only."""
    forms = _SCRIPT_TOKENS[name]
    g, p, plain = forms[form_g], forms[form_p], forms[3]
    with witness_check(locals()):
        assert found(g, p, point, k)
        if name not in _SIGN_ONLY:
            assert found(g, plain, point, k) is (point == "Words")


@settings(max_examples=25, deadline=None)
@given(
    group_idx=st.integers(0, 2),
    i=st.integers(0, 3),
    j=st.integers(0, 3),
    exact_case=st.booleans(),
)
@example(group_idx=0, i=0, j=4 % 4, exact_case=True)
@example(group_idx=1, i=0, j=3, exact_case=True)
@example(group_idx=2, i=0, j=2, exact_case=False)
def test_stacked_index_order_and_concatenation_invariance(group_idx, i, j, exact_case):
    """A2/D11: every spelling of a stacked index matches every other at k=0."""
    group = (_STACK_SPELLINGS, _STACK_DISTINCT, _STACK_LETTERS)[group_idx]
    assert _stack_found(group[i], group[j], exact_case=exact_case)


def test_a_line_of_raised_runs_alone_reads_as_baseline_in_every_form():
    forms = ["⁷ ⁷", "<sup>7</sup> <sup>7</sup>", "$^7$ $^7$"]
    read = [[(t.cls, t.canon, t.markup) for t in chain.tokens_of_output(f"<p>{f}</p>")] for f in forms]
    assert read[0] == read[1] == read[2], read


@pytest.mark.parametrize("exact_case", [False, True])
@pytest.mark.parametrize(
    "claim, page",
    [
        p
        for group in (_STACK_SPELLINGS, _STACK_DISTINCT, _STACK_LETTERS)
        for p in itertools.product(group, repeat=2)
    ],
)
def test_every_spelling_of_a_stack_is_every_other_at_budget_zero(claim, page, exact_case):
    assert _stack_found(claim, page, exact_case=exact_case)


@pytest.mark.parametrize("exact_case", [False, True])
def test_a_stack_is_not_its_scripts_with_a_blank_between_them(exact_case):
    if exact_case:
        assert not _stack_found("x₂²", "x² ₂", exact_case=exact_case)
        assert not _stack_found("x² ₂", "x₂²", exact_case=exact_case)
    assert _stack_found("x² ₂", "x² ₂", exact_case=exact_case)


def test_the_stack_is_written_lowered_first_in_the_tokens_of_a_page_and_of_a_gold():
    want = [("x", frozenset()), ("2", frozenset({"sub"})), ("2", frozenset({"sup"}))]
    for spelling in ("x²₂", "x<sup>2</sup><sub>2</sub>"):
        page = [(t.canon, t.markup) for t in reader.read(f"<p>{spelling}</p>").tokens]
        gold = [(t.canon, t.markup) for t in reader.tokenize(spelling)]
        assert page == want, page
        assert gold == want, gold


@pytest.mark.parametrize(
    "html, expected_tokens",
    [
        (
            "<p>Z<sup><em>k</em><sub>2</sub></sup></p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"sup", "italic"})),
                ("2", frozenset({"sup", "sub"})),
            ],
        ),
        (
            "<p>Z<sub><em>k</em><sup>2</sup></sub></p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"sub", "italic"})),
                ("2", frozenset({"sup", "sub"})),
            ],
        ),
        (
            "<p>Z<sup><em>k</em>₂</sup></p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"sup", "italic"})),
                ("2", frozenset({"sup", "sub"})),
            ],
        ),
        (
            "<p>Z<sub><em>k</em>²</sub></p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"sub", "italic"})),
                ("2", frozenset({"sup", "sub"})),
            ],
        ),
        (
            "<p>$Z^{k_2}$</p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"stacked", "sup"})),
                ("2", frozenset({"stacked", "sup", "sub"})),
            ],
        ),
        (
            "<p>$Z_{k^2}$</p>",
            [
                ("Z", frozenset()),
                ("k", frozenset({"stacked", "sub"})),
                ("2", frozenset({"stacked", "sup", "sub"})),
            ],
        ),
    ],
)
def test_nested_sup_and_sub_keep_their_drawn_order_deterministically(html, expected_tokens):
    """Regression: iterating READER_SCRIPT_TAGS frozenset in hash order caused stacks.script_form to
    flip nested `<sup>...<sub>2</sub></sup>` tokens from `Zk2` to `Z2k` depending on PYTHONHASHSEED."""
    toks = [(t.canon, t.markup) for t in reader.read(html).tokens if t.cls != reader.SPACE]
    assert toks == expected_tokens, toks
    assert text_claims.present(schema.Present(schema.Text("Zk2", 0)), html_view(html))[0], html
    assert not text_claims.present(schema.Present(schema.Text("Z2k", 0)), html_view(html))[0], html


@pytest.mark.parametrize(
    "claim, page, ok",
    [
        ("a<sup>ₑ</sup>", "<p>a<sup>ₑ</sup></p>", True),
        ("aₑ", "<p>a<sup>ₑ</sup></p>", False),
        ("a<sup>e</sup>", "<p>a<sup>ₑ</sup></p>", False),
        ("a<sub>e</sub>", "<p>a<sup>ₑ</sup></p>", False),
        ("a<sup>ₑ</sup>", "<p>aₑ</p>", False),
        ("a<sup>ₑ</sup>", "<p>a<sup>e</sup></p>", False),
    ],
)
def test_a_lowered_glyph_inside_a_raised_run_is_neither_form_alone(claim, page, ok):
    claim_ = schema.Present(schema.Text(claim, 0, exact_case=True))
    assert text_claims.present(claim_, html_view(page))[0] is ok


@pytest.mark.parametrize(
    "a, b", list(itertools.product(["a·b", "a<sup>·</sup>b", "a<sub>·</sub>b"], repeat=2))
)
@pytest.mark.parametrize("exact_case", [False, True])
def test_a_symbol_raised_or_lowered_between_letters_keeps_its_form_at_cased(a, b, exact_case):
    claim = schema.Present(schema.Text(a, 0, exact_case=exact_case))
    assert text_claims.present(claim, html_view(f"<p>{b}</p>"))[0] is (not exact_case or a == b)


_AFTER_POINT = [
    ("1.77", "1.⁷7", True, False),
    ("1.77", "1.<sup>7</sup>7", True, False),
    ("1.77", "1.$^7$7", True, False),
    ("1.77kg", "1.⁷7kg", True, False),
    ("1.77kg", "1.<sup>7</sup>7kg", True, False),
    ("1.", "1.⁷7", False, False),
    ("1.", "1.<sup>7</sup>7", False, False),
    (".77", ".⁷7", True, False),
    (".77", ".<sup>7</sup>7", True, False),
    (".77", ".$^7$7", True, False),
    (".", ".⁷7", False, False),
    (".", ".<sup>7</sup>7", False, False),
    ("(0.75).47The", "(0.75).⁴⁷The", True, False),
    ("(0.75).47The", "(0.75).<sup>47</sup>The", True, False),
    ("(0.75).", "(0.75).⁴⁷The", False, False),
    ("(0.75).", "(0.75).<sup>47</sup>The", False, False),
]


@pytest.mark.parametrize("exact_case", [False, True])
@pytest.mark.parametrize("claim, page, words, cased", _AFTER_POINT)
def test_a_script_digit_run_inside_a_digit_run_is_a_digit_of_the_number(
    claim, page, words, cased, exact_case
):
    claim_ = schema.Present(schema.Text(claim, 0, exact_case=exact_case))
    assert text_claims.present(claim_, html_view(f"<p>{page}</p>"))[0] is (cased if exact_case else words)


@pytest.mark.parametrize("a, b", [("x^2^-3", "x²⁻³"), ("x²⁻³", "x^2^-3"), ("x^-3", "x⁻³"), ("x⁻³", "x^-3")])
@pytest.mark.parametrize("exact_case", [False, True])
def test_a_raised_minus_glyph_is_a_raised_sign_as_a_caret_exponent_is(a, b, exact_case):
    claim = schema.Present(schema.Text(a, 0, exact_case=exact_case))
    assert text_claims.present(claim, html_view(f"<p>{b}</p>"))[0] is True


@pytest.mark.parametrize(
    "spelling",
    ["x²⁻³", "x^2^-3", "x<sup>2</sup>⁻³", "x<sup>2-3</sup>", "x<sup>2</sup><sup>-3</sup>", "x<sup>2−3</sup>"],
)
@pytest.mark.parametrize("other", ["x²⁻³", "x^2^-3", "x<sup>2-3</sup>", "x<sup>2</sup><sup>-3</sup>"])
@pytest.mark.parametrize("exact_case", [False, True])
def test_adjacent_raised_runs_draw_as_one_run_with_a_signed_exponent(spelling, other, exact_case):
    claim = schema.Present(schema.Text(other, 0, exact_case=exact_case))
    assert text_claims.present(claim, html_view(f"<p>{spelling}</p>"))[0] is True


@pytest.mark.parametrize("page", ["⁷.7", "<sup>7</sup>.7", "$^7$.7"])
@pytest.mark.parametrize("claim, words", [("7.7", True), (".7", False), ("7", False)])
def test_a_script_digit_run_before_a_leading_point_number_is_a_cell_of_it(page, claim, words):
    for exact_case, expected in ((False, words), (True, False)):
        got = text_claims.present(
            schema.Present(schema.Text(claim, 0, exact_case=exact_case)), html_view(f"<p>{page}</p>")
        )[0]
        assert got is expected


@pytest.mark.parametrize(
    "styled, tagged",
    [
        ("x<span style=vertical-align:super>2</span>", "x<sup>2</sup>"),
        ("x<span style=vertical-align:sub>2</span>", "x<sub>2</sub>"),
        ("<sup style=vertical-align:sub>2</sup>", "<sub>2</sub>"),
    ],
)
@pytest.mark.parametrize("claim", ["x2", "x²", "x₂", "x"])
@pytest.mark.parametrize("exact_case", [False, True])
def test_inline_vertical_align_super_and_sub_match_sup_and_sub_tags(styled, tagged, claim, exact_case):
    c = schema.Present(schema.Text(claim, 0, exact_case=exact_case))
    assert (
        text_claims.present(c, html_view(f"<p>{styled}</p>"))[0]
        is text_claims.present(c, html_view(f"<p>{tagged}</p>"))[0]
    )


@pytest.mark.parametrize(
    "claim, page, expected",
    [
        ("7", "7<sub>n</sub> b", False),
        ("7", "7 <sub>n</sub>", True),
        ("*", "<sup>*</sup> b", True),
        ("a b", "a<sup>*</sup> b", True),
        ("a†", "a†<sub>n</sub> b", True),
        ("a b", "a<sub>n</sub> b", False),
        ("77a", "7$^7$a", True),
        ("7", "7$^7$a", False),
        ("7^7", "7$^7$ b", True),
        ("7", "7$^7$ b", False),
        ("7", ".$^n$7", False),
    ],
)
def test_script_role_and_math_cut_boundaries_both_directions(claim, page, expected):
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), html_view(f"<p>{page}</p>"))[0]
    assert got is expected


def test_marks():
    assert _toks("<p>Smith<sup>1</sup> wrote[2] it<sup>*</sup> and<sup>†‡</sup> then[^3] but x[ab]</p>") == [
        ("Word", "Smith"),
        ("Mark", "1"),
        ("Word", "wrote"),
        ("Mark", "[2]"),
        ("Word", "it"),
        ("Mark", "*"),
        ("Word", "and"),
        ("Mark", "†‡"),
        ("Word", "then"),
        ("Mark", "[^3]"),
        ("Word", "but"),
        ("Word", "x"),
        ("Sym", "["),
        ("Word", "ab"),
        ("Sym", "]"),
    ]


def test_a_sup_of_four_digits_or_words_is_no_mark():
    assert ("Mark", "1234") not in _toks("<p>a<sup>1234</sup></p>")
    assert ("Mark", "th") not in _toks("<p>a<sup>th</sup></p>")


def test_a_bracket_between_digits_is_no_mark():
    assert [c for c, _ in _toks("<p>1[2]3</p>")] == ["Qty", "Sym", "Qty", "Sym", "Qty"]


def test_a_superscript_after_a_digit_is_an_exponent_never_a_mark():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10<sup>2</sup></p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "2", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>4.2<sup>1</sup></p>").tokens] == [
        ("Qty", "4.2", frozenset()),
        ("Qty", "1", frozenset({"sup"})),
    ]
    assert [
        (t.cls, t.canon, t.markup) for t in reader.read("<p>10<sup>-2</sup> 10<sup>−2</sup></p>").tokens
    ] == [
        ("Qty", "10", frozenset()),
        ("Qty", "-2", frozenset({"sup"})),
        ("Space", " ", frozenset()),
        ("Qty", "10", frozenset()),
        ("Qty", "-2", frozenset({"sup"})),
    ]
    assert [t.text for t in reader.read("<p>10<sup>2</sup></p>").tokens] == ["10", "2"]
    assert _toks("<p>x<sup>2</sup></p>") == [("Word", "x"), ("Mark", "2")]


def test_raised_glyph_after_word_reads_mark_like_sup():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>Name\u00b9</p>").tokens] == [
        ("Word", "Name", frozenset()),
        ("Mark", "1", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon) for t in reader.read("<p>Name<sup>1</sup></p>").tokens] == [
        ("Word", "Name"),
        ("Mark", "1"),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10\u00b9</p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "1", frozenset({"sup"})),
    ]


def test_sup_after_glued_bullet_reads_as_mark():
    assert [(t.cls, t.canon) for t in reader.read("<h1>\u25a0<sup>1</sup> SENSORS</h1>").tokens] == [
        ("Bullet", "\u2022 "),
        ("Mark", "1"),
        ("Space", " "),
        ("Word", "SENSORS"),
    ]


def test_superscript_glyph_after_fraction_reads_like_sup():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>1\u00bc\u00b2</p>").tokens] == [
        ("Qty", "1", frozenset()),
        ("Qty", "1/4", frozenset()),
        ("Mark", "2", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon) for t in reader.read("<p>1\u00bc<sup>2</sup></p>").tokens] == [
        ("Qty", "1"),
        ("Qty", "1/4"),
        ("Mark", "2"),
    ]
    assert text_claims.present(
        schema.Present(schema.Text("1\u00bc\u00b2", 0)), html_view("<p>1\u00bc<sup>2</sup></p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text("1\u00bc<sup>2</sup>", 0)), html_view("<p>1\u00bc\u00b2</p>")
    )[0]


def test_sup_and_sub_digit_runs_read_symmetrically():
    for h in ("<p><sup>1</sup></p>", "<p><sub>1</sub></p>"):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Qty", "1", frozenset()),
        ], h
    for h, form in (("<p>10<sup>2</sup></p>", "sup"), ("<p>10<sub>2</sub></p>", "sub")):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Qty", "10", frozenset()),
            ("Qty", "2", frozenset({form})),
        ], h
    for h, form in (("<p>a <sup>2</sup></p>", "sup"), ("<p>a <sub>2</sub></p>", "sub")):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Word", "a", frozenset()),
            ("Space", " ", frozenset()),
            ("Qty", "2", frozenset({form})),
        ], h
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>x<sup>2</sup></p>").tokens] == [
        ("Word", "x", frozenset()),
        ("Mark", "2", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>x<sub>2</sub></p>").tokens] == [
        ("Word", "x", frozenset()),
        ("Qty", "2", frozenset({"sub"})),
    ]
    for h in ("<p>x²₂</p>", "<p>x<sup>2</sup><sub>2</sub></p>"):
        assert [(t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("x", frozenset()),
            ("2", frozenset({"sub"})),
            ("2", frozenset({"sup"})),
        ]


def test_canon_always_nfc_and_caret_mark_markup():
    nfd_toks = reader.read("<p>\u2208\u0338</p>").tokens
    assert [(t.cls, t.text, t.canon) for t in nfd_toks] == [("Sym", "\u2208\u0338", "\u2209")]
    caret_toks = reader.read("<p>so x^23 grows</p>").tokens
    assert [(t.cls, t.text, t.canon, t.markup) for t in caret_toks if t.cls == "Mark"] == [
        ("Mark", "^23", "23", frozenset({"sup"}))
    ]


def test_number_with_sup_and_baseline_raised_line():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10⁵</p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "5", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10<sup>5</sup></p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "5", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>$10^5$</p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "5", frozenset({"sup"})),
    ]
    for h in ("<p>⁷ ⁷</p>", "<p><sup>7</sup> <sup>7</sup></p>", "<p>$^7$ $^7$</p>"):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Qty", "7", frozenset()),
            ("Space", " ", frozenset()),
            ("Qty", "7", frozenset()),
        ]


def test_subscript_digit_runs_always_qty_sub():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>x₀</p>").tokens] == [
        ("Word", "x", frozenset()),
        ("Qty", "0", frozenset({"sub"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>x<sub>0</sub></p>").tokens] == [
        ("Word", "x", frozenset()),
        ("Qty", "0", frozenset({"sub"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>CO₂</p>").tokens] == [
        ("Word", "CO", frozenset()),
        ("Qty", "2", frozenset({"sub"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>CO<sub>2</sub></p>").tokens] == [
        ("Word", "CO", frozenset()),
        ("Qty", "2", frozenset({"sub"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>⋅₂</p>").tokens] == [
        ("Sym", "⋅", frozenset()),
        ("Qty", "2", frozenset({"sub"})),
    ]


def test_sulfate_and_ferricyanide_script_digits():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>SO₄²⁻</p>").tokens] == [
        ("Word", "SO", frozenset()),
        ("Qty", "4", frozenset({"sub"})),
        ("Qty", "2", frozenset({"sup"})),
        ("Sym", "-", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>SO<sub>4</sub><sup>2-</sup></p>").tokens] == [
        ("Word", "SO", frozenset()),
        ("Qty", "4", frozenset({"sub"})),
        ("Qty", "2", frozenset({"sup"})),
        ("Sym", "-", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>[Fe(CN)₆]³⁻</p>").tokens] == [
        (t.cls, t.canon, t.markup) for t in reader.read("<p>[Fe(CN)<sub>6</sub>]<sup>3-</sup></p>").tokens
    ]


@pytest.mark.parametrize(
    "html, glyphs, want",
    [
        ("a<sup>2-3</sup> b", "a²⁻³ b", ("Mark", "2-3")),
        ("Smith<sup>7</sup> b", "Smith⁷ b", ("Mark", "7")),
        ("10<sup>2-3</sup> b", "10²⁻³ b", ("Qty", "2-3")),
        ("x<sup>2+3</sup> y", "x²⁺³ y", ("Mark", "2+3")),
    ],
)
def test_a_raised_run_that_ends_its_word_is_one_token_in_every_writing(html, glyphs, want):
    def drawn(h: str) -> list[tuple[str, str]]:
        return [(t.cls, t.canon) for t in reader.read(f"<p>{h}</p>").tokens if t.cls != reader.SPACE]

    assert want in drawn(html)
    assert drawn(html) == drawn(glyphs)


def test_wholly_raised_baseline_drops_sup_from_marks_and_markup():
    for html in ("<p><sup>$a+b$</sup></p>", "<p><sup>1</sup></p>"):
        toks = reader.read(html).tokens
        assert toks, html
        for t in toks:
            assert "sup" not in t.markup, (html, t)
            assert all("sup" not in m for m in t.marks), (html, t)
            assert all("sup" in m for m in t.format_marks), (html, t)
        assert any(t.format_marks for t in toks), html


def test_raised_glyph_after_digit_letter_code_is_mark():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>7a⁷</p>").tokens] == [
        ("Word", "7a", frozenset()),
        ("Mark", "7", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>7a<sup>7</sup></p>").tokens] == [
        ("Word", "7a", frozenset()),
        ("Mark", "7", frozenset({"sup"})),
    ]


def test_dagger_after_letter_stays_mark_before_digits_or_sup():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>a†7</p>").tokens] == [
        ("Word", "a", frozenset()),
        ("Mark", "†", frozenset()),
        ("Qty", "7", frozenset()),
    ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>a†<sup>7</sup></p>").tokens] == [
        ("Word", "a", frozenset()),
        ("Mark", "†", frozenset()),
        ("Mark", "7", frozenset({"sup"})),
    ]
    assert [(t.cls, t.canon) for t in reader.read("<p>5*3</p>").tokens] == [
        ("Qty", "5"),
        ("Sym", "*"),
        ("Qty", "3"),
    ]


def test_a_superscript_never_joins_the_number_before_it():
    assert chain.fold_text(views.text("1,240<sup>1</sup>")) == "1,240 1"
    assert not text_claims.found(schema.Text("1,240", 0), views.html("<p>1,240<sup>1</sup></p>"))[0]
    assert not text_claims.found(schema.Text("1,240", 0), views.html("<p>1,240¹</p>"))[0]


def test_sup_after_cjk_word_before_cjk_word_is_a_footnote_mark():
    assert [(t.cls, t.text) for t in reader.read("<p>中文<sup>1</sup>测试结果</p>").tokens] == [
        ("Word", "中"),
        ("Word", "文"),
        ("Mark", "1"),
        ("Word", "测"),
        ("Word", "试"),
        ("Word", "结"),
        ("Word", "果"),
    ]
    assert [(t.cls, t.text) for t in reader.read("<p>a<sup>7</sup>b</p>").tokens] == [("Word", "a7b")]


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("CO₂₃", "CO23"),
        ("CO23", "CO₂₃"),
        ("CO₂", "CO<sub>2</sub>"),
        ("10₁₂", "10<sub>12</sub>"),
        ("10<sub>12</sub>", "10₁₂"),
    ],
)
def test_subscript_digits_equal_the_plain_digits_of_a_word_and_a_sub_element(point, gold, out):
    gold = gold.replace("<sub>12</sub>", "₁₂")
    plain_vs_glyph = {gold, out} == {"CO₂₃", "CO23"}
    assert found(gold, out, point) is (point == "Words" or not plain_vs_glyph)


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("CO₂₃", "CO₂₄"), ("CO₂₃", "CO₃₂"), ("2", "CO<sub>2</sub>")])
def test_a_subscript_index_is_protected_and_never_a_bare_number_witness(point, gold, out):
    assert not found(gold, out, point)


def test_a_glyph_exponent_and_sup_markup_are_equal_at_every_point():
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10<sup>2</sup></p>").tokens] == [
        (t.cls, t.canon, t.markup) for t in reader.read("<p>10²</p>").tokens
    ]
    assert found("x⁻¹", "x<sup>-1</sup>", "Id", 0) and found("x<sup>-1</sup>", "x⁻¹", "Id", 0)
    for point in ("cased", "words"):
        with witness_check(locals()):
            assert at("x⁻¹", "<p>x<sup>-1</sup></p>", point, 0)


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0), ("Words", 1), ("Words", 3)])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("M² REVENUE", "m² revenue"),
        ("V [1] 7,2016·K-1", "v [1] 7,2016·k-1"),
        ("7,2016·K-1", "7,2016·k-1"),
    ],
)
def test_a_letter_beside_an_exponent_is_a_word_exact_at_cased_and_folded_at_words(gold, out, point, k):
    assert found(gold, out, point, k) is (point == "Words")


@pytest.mark.parametrize("k", [1, 3])
def test_a_unit_with_an_exponent_cased_one_edit_apart_is_found_at_words_as_at_cased(k):
    assert not found("m² of area", "M² of area", "Cased", 0)
    assert found("m² of area", "M² of area", "Words", 0)
    assert found("m² of area", "M² of area", "Cased", k) and found("m² of area", "M² of area", "Words", k)


def test_a_unit_with_an_exponent_matches_itself_and_a_word_stays_case_free():
    assert found("M² REVENUE", "M² REVENUE", "Cased") and found("M² revenue", "M² REVENUE", "Words")
    assert found("m² of area", "m² OF AREA", "Words") and found("m revenue", "M REVENUE", "Words")


def test_a_unit_exponent_written_as_a_glyph_or_a_dash_is_the_same_unit():
    assert found("kg−1", "kg⁻¹", "Words") and found("m²", "m<sup>2</sup>", "Words")


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [("$x_i$", "$x<sub>i</sub>$"), ("$x_{ij}$", "$x<sub>ij</sub>$"), ("$x^{-1}$", "$x<sup>-1</sup>$")],
)
def test_a_script_of_the_page_inside_a_math_span_reads_as_the_gold_script(gold, out, point):
    assert found(gold, out, point, 0)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("gold, out", [("$x^{1}$", "$x<sup>-1</sup>$"), ("$x^2$", "$x^<b>-2</b>$")])
def test_a_changed_script_or_sign_fails_at_every_budget(gold, out, k):
    assert not found(gold, out, "Words", k)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_raised_and_lowered_scripts_fold_at_words_and_differ_at_cased(k):
    assert found("$x^2$", "$x<sub>2</sub>$", "Words", k)
    assert found("$x^2$", "$x_2$", "Words", k)
    assert not found("$x^2$", "$x<sub>2</sub>$", "Cased", 0)


def test_a_gold_with_markup_text_is_read_as_markup():
    assert found("$x<sub>i</sub>$", "$x_i$", "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("$10^5$", "10<sup>5</sup>"),
        ("$10^5$", "10⁵"),
        ("\\(10^5\\)", "$10^5$"),
        ("$a \\neg b$", "a¬b"),
        ("$x$", "x"),
    ],
)
def test_a_gold_script_group_is_the_script_the_page_writes(gold, out):
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize(
    "gold, out", [("$10^5$", "105"), ("$x^2$", "x2"), ("value $10^5$ here", "value 105 here")]
)
def test_a_script_group_folds_to_flat_digits_at_words(gold, out, k):
    assert found(gold, out, "Words", k)


@pytest.mark.parametrize(
    "gold, out, point",
    [
        ("$CO_2$", "CO2", "Cased"),
        ("$x_2$", "x2", "Cased"),
        ("$10_5$", "105", "Cased"),
        ("$\\mathrm{m}^2$", "m2", "Cased"),
        ("$\\text{kg}^{-1}$", "kg-1", "Id"),
    ],
)
def test_a_script_or_subscript_is_not_the_flat_text_below_words(gold, out, point):
    assert not found(gold, out, point, 0)


def test_a_subscript_digit_after_a_unit_is_no_exponent():
    assert found("\\(1.5 ^{ab} - _5\\) is", "\\(1.5 ^{ab} - _5\\) is", "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("價格 m³ $0.05$ $0.05$ $0.05$ ID", "價格 m<sup>3</sup> $0.05$ $0.05$ $0.05$ ID"),
        ("價格 m³ $0.05$", "價格 m<sup>3</sup> $0.05$"),
        ("$0.05$ m³ $0.05$ $0.05$ x⁻¹ ID", "$0.05$ m³ $0.05$ $0.05$ x<sup>-1</sup> ID"),
        ("m³ 7", "m<sup>3</sup> 7"),
        ("5 x⁻¹", "5 x<sup>-1</sup>"),
    ],
)
def test_a_sup_after_a_letter_before_a_number_is_the_glyph(gold, out):
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "text",
    [
        "¹⁰y",
        "¹⁰10ab",
        "¹⁰ 10ab",
        "x ¹⁰10ab",
        "¹⁰10",
        "x ² y",
        "$$\\cdoty^{10}10^{ab}$$",
        "$$\\cdoty^{10}10^{ab}$$ the",
        "$\\cdoty^{10}$",
    ],
)
def test_a_text_with_a_superscript_digit_mark_equals_itself(text, point):
    assert found(text, text, point, 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("½⁻¹", "½-1"),
    ],
)
def test_a_flattened_exponent_on_a_non_letter_base_fails_at_every_level_and_k(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == []


@pytest.mark.parametrize("gold, out", [("½²", "½2"), ("¾²", "¾2"), ("1½²", "1½2")])
def test_a_flattened_exponent_on_a_fraction_glyph_is_plain_only_at_words(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == _WORDS




@pytest.mark.parametrize(
    "gold, out",
    [
        ("·₂", "·2"),
        ("½₂", "½2"),
        ("\\[\\text{kg}10_5\\]", "\\[\\text{kg}105\\]"),
        ("\\[10 _2 \\alpha\\]", "\\[10 2 \\alpha\\]"),
        ("$b_22^51.510_2$", "$b_22^51.5102$"),
        ("$\\frac{1}{2}_3$", "$\\frac{1}{2}3$"),
        ("$\\cdot_2$", "$\\cdot2$"),
    ],
)
def test_a_flattened_lowered_index_on_a_non_letter_base_is_plain_only_at_words(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == _WORDS


@pytest.mark.parametrize(
    "gold, out",
    [
        ("\\[)^{\\alpha}1.5^2\\]", "\\[)^{\\alpha}1.52\\]"),
        ("m²", "m2"),
        ("x²", "x2"),
        ("10⁻¹", "10-1"),
        ("$10^{-1}$", "10-1"),
    ],
)
def test_flattened_exponent_on_non_letter_base_folds_at_words(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == _WORDS


@pytest.mark.parametrize("gold, out", [("(x)₂", "(x)2"), ("$(x)_2$", "(x)2")])
def test_a_lowered_digit_after_a_closing_bracket_is_the_plain_digit(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == _WORDS


@pytest.mark.parametrize("gold, out", [("x⁻¹", "x-1"), ("12m²", "12m2")])
def test_a_flattened_exponent_on_a_letter_or_unit_base_passes_at_words(gold, out):
    assert found(gold, out, "Words", 0) and not found(gold, out, "Cased", 0)


@pytest.mark.parametrize("gold, out", [("CO₂", "CO2"), ("$CO_2$", "CO2"), ("$a_2$", "$a2$")])
def test_a_flattened_index_on_a_letter_base_is_no_edit_below_words_and_free_at_words(gold, out):
    assert not any(found(gold, out, "Id", k) for k in range(4))
    assert not found(gold, out, "Cased", 0) and found(gold, out, "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [("$x^{-1}$", "x-1"), ("$x^{-2}$", "x-2"), ("x⁻¹", "x-1"), ("x⁻²", "x-2")],
)
def test_a_letter_base_negative_exponent_splits_by_level_math_equal_to_its_unicode_form(gold, out):
    assert not any(found(gold, out, "Id", k) for k in range(4)) and not found(gold, out, "Cased", 0)
    assert found(gold, out, "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [("x⁻²", "x²"), ("$x^{-2}$", "$x^{2}$")],
)
def test_a_sign_added_deleted_or_changed_in_an_exponent_is_exact_in_both_forms(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == []


@pytest.mark.parametrize(
    "gold, out",
    [
        ("x₋₁", "x-1"),
    ],
)
def test_a_group_base_after_a_letter_macro_and_a_signed_subscript_never_flatten(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == _WORDS


@pytest.mark.parametrize(
    "gold, out",
    [
        ("10 ㎡", "10 m²"),
        ("10 m²", "10 ㎡"),
        ("10 ㎥", "10 m³"),
        ("5 ㎠", "5 cm²"),
        ("2 ㎢", "2 km²"),
        ("7 ㎟", "7 mm²"),
    ],
)
def test_a_squared_unit_symbol_is_the_unit_with_its_exponent(gold, out):
    assert all(found(gold, out, p, 0) for p in ("Cased", "Words"))


@pytest.mark.parametrize("point, k", [("Id", 0), ("Cased", 0), ("Words", 0), ("Words", 1), ("Words", 2)])
@pytest.mark.parametrize("gold, out", [("see ㎡ here", "see m2 here"), ("see ㎥ here", "see m3 here")])
def test_a_standalone_squared_unit_symbol_folds_at_words_only(gold, out, point, k):
    assert found(gold, out, point, k) is (point == "Words")
    if point != "Words":
        assert not found(gold, out, point, 1)


def test_a_squared_unit_symbol_flattens_like_12m2_at_words_only():
    assert found("10 ㎡", "10 m2", "Words", 0) and not found("10 ㎡", "10 m2", "Cased", 0)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("x⁻¹ m²", "<p>x⁻¹ m<sup>2</sup></p>"),
        ("x⁻¹ m² x[1] [12] 不", "<p>x⁻¹ m<sup>2</sup> x[1] [12] 不</p>"),
        ("x⁻¹ m² x[1]", "<p>x⁻¹ m<sup>2</sup> x[1]</p>"),
        ("x⁻¹ kg m²", "<p>x⁻¹ kg m<sup>2</sup></p>"),
        ("x⁻² m³", "<p>x⁻² m<sup>3</sup></p>"),
    ],
)
@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0), ("Words", 1), ("Words", 2)])
def test_a_sup_unit_exponent_still_equals_the_glyph_after_a_signed_exponent(gold, html, point, k):
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


@pytest.mark.parametrize(
    "gold, out",
    [("x⁻¹", "x⁻¹"), ("x⁻¹ y²", "x⁻¹ y²"), ("10⁻¹ m²", "10⁻¹ m²"), ("(x)² m²", "(x)² m²")],
)
def test_a_signed_or_group_based_exponent_never_crashes_the_cell_cost(gold, out):
    for point in ("Cased", "Words"):
        with witness_check(locals()):
            assert found(gold, out, point, 0)
        for k in (1, 2):
            found(gold, out + " <sup>2</sup>", point, k if point != "Cased" else 0)


@pytest.mark.parametrize(
    "h, plain",
    [
        ("<p><sup>1</sup>1,240.00</p>", "<p>11,240.00</p>"),
        ("<p>¹1,240.00</p>", "<p>11,240.00</p>"),
        ("<p>see <sup>2</sup>1,240.00</p>", "<p>see 21,240.00</p>"),
        ("<p>see ²1,240.00</p>", "<p>see 21,240.00</p>"),
    ],
)
def test_a_raised_digit_glued_before_a_number_is_its_digit(h, plain):
    for number in ("1,240.00", "11,240.00", "21,240.00"):
        claim = schema.Present(schema.Number(number))
        assert (
            text_claims.present(claim, views.html(h))[0] == text_claims.present(claim, views.html(plain))[0]
        ), (
            h,
            number,
        )
    assert not text_claims.present(schema.Present(schema.Number("1,240.00")), views.html(h))[0], h


@pytest.mark.parametrize("h", ["<p><sup>1</sup> 1,240.00</p>", "<p>¹ 1,240.00</p>", "<p>see ² 1,240.00</p>"])
def test_a_footnote_mark_and_a_blank_before_a_number_leave_the_number_whole(h):
    assert text_claims.present(schema.Present(schema.Number("1,240.00")), views.html(h))[0], h
    assert not text_claims.present(schema.Present(schema.Number("11,240.00")), views.html(h))[0], h


@pytest.mark.parametrize("h", ["<p><sup>1</sup>-4.8%</p>", "<p>¹-4.8%</p>", "<p>see <sup>1</sup>-4.8%</p>"])
def test_a_run_raised_before_a_signed_number_is_no_left_operand_of_its_sign(h):
    signed = h.replace("<sup>1</sup>", "").replace("¹", "")
    for number in ("-4.8%", "4.8%"):
        claim = schema.Present(schema.Number(number))
        with witness_check(locals()):
            assert (
                text_claims.present(claim, views.html(h))[0]
                == text_claims.present(claim, views.html(signed))[0]
            ), (h, number)
    plain = views.html("<p>1-4.8%</p>")
    assert text_claims.present(schema.Present(schema.Number("4.8%")), plain)[0]
    assert not text_claims.present(schema.Present(schema.Number("-4.8%")), plain)[0]


@pytest.mark.parametrize(
    ("h", "without"),
    [
        ("<p>x² + 1</p>", "<p>x + 1</p>"),
        ("<p>x²+1</p>", "<p>x+1</p>"),
        ("<p>x<sup>2</sup> − 1</p>", "<p>x − 1</p>"),
        ("<p>x₂ + 1</p>", "<p>x + 1</p>"),
        ("<p>$x^2+1$</p>", "<p>$x+1$</p>"),
        ("<p>Smith¹ -4</p>", "<p>Smith -4</p>"),
        ("<p>see ¹-4.8%</p>", "<p>see -4.8%</p>"),
        ("<p>¹-4.8%</p>", "<p>-4.8%</p>"),
    ],
)
def test_a_sign_after_a_raised_run_reads_as_without_the_run(h, without):
    def signs(page: str) -> list[tuple[str, str]]:
        return [(t.cls, t.text) for t in reader.read(page).tokens if t.cls in (SYM, QTY)]

    with witness_check(locals()):
        assert [x for x in signs(h) if x[1][:1] in SIGNS_SET] == [
            x for x in signs(without) if x[1][:1] in SIGNS_SET
        ]


def test_a_raised_power_before_a_spaced_operator_matches_its_tex():
    for claim, page in [("x^2+1", "x² + 1"), (r"\alpha^2\le 1", "α² ≤ 1"), (r"x_2\le 1", "x₂ ≤ 1")]:
        with witness_check(locals()):
            assert ops.match_math(claim, f"<p>{page}</p>")[0]


@pytest.mark.parametrize(
    "gold, out",
    [
        ("$$\\sqrt{2}_5$$", "$$\\sqrt{2}5$$"),
        ("\\[\\frac{1}{2}^2\\alpha\\]", "\\[\\frac{1}{2}2\\alpha\\]"),
        ("\\[10_5\\]", "\\[105\\]"),
        ("\\[\\alpha\\frac{1}{2}^5a\\]", "\\[\\alpha\\frac{1}{2}5a\\]"),
        ("\\[\\frac{1}{2}^5a^5\\]", "\\[\\frac{1}{2}5a5\\]"),
        ("$x\\frac{1}{2}^5a$", "$x\\frac{1}{2}5a$"),
        ("$x_{-1}$", "x-1"),
        ("10₁₂", "1012"),
        ("1012", "10<sub>12</sub>"),
        ("$10_5$", "105"),
    ],
)
def test_a_flattened_script_on_a_number_or_group_is_found_at_words_only(gold, out):
    assert [(p, k) for p, k in _EVERY if found(gold, out, p, k)] == [("Words", k) for k in range(4)]
