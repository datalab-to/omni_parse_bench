"""Propositions of `reader` (Family 0: HTML parsing, token stream, visibility, seams) from
docs/scoring/laws.md."""

from __future__ import annotations

import hashlib
import inspect
import sys

import pytest
import unicodedata2 as unicodedata

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, reader, views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

from .conftest import witness_check, witness_note
from .registry import (
    CountingScorer,
    ans_html,
    check_witness,
    esc,
    load_examples_json,
    mismatch,
    mk_test,
    run_examples,
    run_law,
    verdict_word,
)

SEAM_EXAMPLES = load_examples_json("seams.json")

DEGENERATE_HTML = "</b>" * 2500 + "<b>x</div>" * 2500

DEGENERATE_EXAMPLES = {
    "present_text_on_unbalanced_tags": {
        "claim": mk_test("ex_deg_p", "present", {"content": {"text": "Alpha Beta", "max_diffs": 0}}),
        "html": DEGENERATE_HTML,
    },
    "absent_text_on_unbalanced_tags": {
        "claim": mk_test(
            "ex_deg_a",
            "absent",
            {"content": {"text": "Wrong Reading Here", "max_diffs": 0}},
        ),
        "html": DEGENERATE_HTML,
    },
    "repeat_one_on_unbalanced_tags": {
        "claim": mk_test(
            "ex_deg_r0",
            "repeat",
            {"content": {"text": "Phantom Token", "max_diffs": 0}, "count": {"value": 1}},
        ),
        "html": DEGENERATE_HTML,
    },
}

CLAIM_INDEPENDENT_EXAMPLES = {
    "slash_delimited_decimal_present_vs_order": {
        "present": mk_test("ex_ci_p", "present", {"content": {"text": "0.23", "max_diffs": 0}}),
        "order": mk_test(
            "ex_ci_o",
            "order",
            {"before": {"text": "0.23", "max_diffs": 0}, "after": {"text": "after", "max_diffs": 0}},
        ),
        "html": "<p>0.23/0.14</p><p>after</p>",
    },
}

HTML_STANDARD_EXAMPLES = {
    "nul_in_body_text_is_ignored_per_whatwg": {
        "claim": mk_test("ex_html_nul", "present", {"content": {"text": "resign", "max_diffs": 0}}),
        "html": "<p>re\x00sign</p>",
        "expect": True,
    },
}

TILING_EXAMPLES = {
    "bound_quantity_sub_2": "A/9/1₂",
    "bound_quantity_sup_2": "A/7/1/13²",
    "bound_quantity_sub_3": "A/9/1₃",
}


def test_missing_html_fails():
    """An output with missing or null HTML fails every text-family test."""

    def check(t, p, sc: CountingScorer):
        for pred in ({}, {"html": None}):
            ok, why = sc.verdict(pred, t)
            if ok:
                witness_note(
                    mismatch(str(pred), "fail", "pass", why or "missing HTML channel must fail"), locals()
                )
        return None

    run_law(
        law_name="missing_html_fails",
        statement="An output with missing or None HTML fails every text-family test.",
        home="reader",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: True,
        check=check,
    )


def test_degenerate_html_fails():
    """An output exceeding the structural degeneracy cap fails every test, including negative tests."""

    def check(name, case, sc: CountingScorer):
        try:
            ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        except RecursionError:
            return mismatch(
                case["html"],
                "fail",
                "RecursionError",
                "degenerate.py let unclosed-tag depth underflow below zero",
            )
        if ok:
            return mismatch(
                case["html"],
                "fail",
                "pass",
                why or "degenerate.py let unclosed-tag depth underflow below zero",
            )
        return None

    run_examples(
        law_name="degenerate_html_fails",
        statement=(
            "An output exceeding the structural degeneracy cap fails every test, including negative tests."
        ),
        home="reader",
        cost_contract="O(1)·V (3 examples)",
        examples=DEGENERATE_EXAMPLES,
        check=check,
    )


def test_inert_markup_is_invisible():
    """Proposition: Same rendering, same verdict. Wrapping or prefixing an output with inert markup that
    emits no tokens leaves the verdict unchanged."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        for html in (f"<div><span>{base}</span></div>", "<table></table>" + base, f"<b><i>{base}</i></b>"):
            ok, why = sc.verdict({"html": html}, t)
            if ok != ok0:
                witness_note(
                    mismatch(
                        html,
                        verdict_word(ok0),
                        verdict_word(ok),
                        why or "inert markup changed the verdict",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="inert_markup_is_invisible",
        statement=(
            "Wrapping or prefixing with inert markup that emits no tokens leaves the verdict unchanged."
        ),
        home="reader",
        cost_contract="O(1)·V (4 calls)",
        domain=lambda p, t: True,
        check=check,
    )


def test_hidden_and_alt_text_are_invisible():
    """Hidden HTML elements and image alt attributes add no tokens to the visible projection."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        txt = p.claim_text
        if txt is not None and p.preset == "present.text":
            for html in (
                f'<span style="display:none">{esc(txt)}</span><p>Other.</p>',
                f"<div hidden>{esc(txt)}</div><p>Other.</p>",
                f'<img alt="{esc(txt)}"><p>Other.</p>',
            ):
                if sc.verdict({"html": html}, t)[0]:
                    witness_note(
                        mismatch(html, "fail", "pass", "hidden or alt text was visible to match"), locals()
                    )
        if txt is not None and p.preset == "absent":
            for html in (
                f'<span style="display:none">{esc(txt)}</span><p>Other.</p>',
                f'<img alt="{esc(txt)}"><p>Other.</p>',
            ):
                ok, why = sc.verdict({"html": html}, t)
                if not ok:
                    witness_note(
                        mismatch(html, "pass", "fail", why or "hidden or alt text tripped absent"), locals()
                    )
        # an image fills a blank field (it is no text, but a field holding one is not blank)
        picture = "" if p.preset == "blank_field" else '<img alt="Alt noise">'
        noisy = base + '<span style="display:none">Noise</span>' + picture
        ok1, why1 = sc.verdict({"html": noisy}, t)
        if ok1 != ok0:
            return mismatch(
                noisy, verdict_word(ok0), verdict_word(ok1), why1 or "hidden/alt noise flipped verdict"
            )
        return None

    run_law(
        law_name="hidden_and_alt_text_are_invisible",
        statement="Hidden HTML elements and image alt attributes add no tokens to the visible projection.",
        home="reader",
        cost_contract="O(1)·V (2-5 calls)",
        domain=lambda p, t: p.projection == "visible",
        check=check,
    )


def test_token_stream_never_depends_on_the_claim():
    """The reader produces one token stream from the output alone, without inspecting the claim."""

    def check(name, case, sc: CountingScorer):
        sig = inspect.signature(chain.tokens_of_output)
        if "slash_bounds" in sig.parameters:
            return mismatch(
                case["html"],
                "no claim-dependent parameter",
                "slash_bounds present",
                "chain.tokens_of_output accepts claim-dependent `slash_bounds`",
            )
        vp, _ = sc.verdict({"html": case["html"]}, case["present"])
        vo, why = sc.verdict({"html": case["html"]}, case["order"])
        if vp != vo:
            return mismatch(
                case["html"],
                verdict_word(vp),
                verdict_word(vo),
                why or f"present('0.23') gave {verdict_word(vp)} while order gave {verdict_word(vo)}",
            )
        return None

    run_examples(
        law_name="token_stream_never_depends_on_the_claim",
        statement="The reader produces one token stream from the output alone, without inspecting the claim.",
        home="reader",
        cost_contract="O(1)·V (2 calls)",
        examples=CLAIM_INDEPENDENT_EXAMPLES,
        check=check,
    )




def test_the_gold_is_read_exactly_as_the_output_reads_the_same_text_in_one_paragraph():
    """The gold is read exactly as the output reads the same text in one paragraph (e.g. 're-\\nsign')."""

    def check(t, p, sc: CountingScorer):
        g = p.claim_text
        assert g is not None
        html = f"<p>{esc(g)}</p>"
        tok_gold = [(tok.cls, tok.canon) for tok in chain.tokens_of_gold(g)]
        tok_out = [(tok.cls, tok.canon) for tok in chain.tokens_of_output(html)]
        if tok_gold != tok_out:
            return mismatch(
                html,
                str(tok_out),
                str(tok_gold),
                "tokens_of_gold(g) disagreed with tokens_of_output(<p>escape(g)</p>)",
            )
        return None

    run_law(
        law_name="the_gold_is_read_exactly_as_the_output_reads_the_same_text_in_one_paragraph",
        statement="The gold is read exactly as the output reads the same text in one paragraph.",
        home="reader",
        cost_contract="O(1)·V (tokenization only)",
        domain=lambda p, t: (
            p.kind == "text"
            and p.claim_text is not None
            and p.preset in ("present.text", "present.number", "absent", "repeat", "blank_field", "verbatim")
        ),
        check=check,
    )


def test_the_tokens_tile_the_text_exactly():
    """Tokenizing any text covers every character contiguously with no overlap and no character read twice."""

    def check_tiling(name: str, text: str, sc: CountingScorer) -> str | None:
        toks = chain.tokens_of_gold(text)
        joined = "".join(t.text for t in toks)
        if joined != text:
            return mismatch(text, repr(text), repr(joined), "joined token texts did not equal input text")
        for a, b in zip(toks, toks[1:], strict=False):
            if a.end != b.start:
                witness_note(
                    mismatch(
                        text,
                        f"contiguous span ({a.end} == {b.start})",
                        f"gap/overlap ({a.end} != {b.start})",
                        "adjacent tokens did not tile the input contiguously",
                    ),
                    locals(),
                )
        return None

    run_examples(
        law_name="the_tokens_tile_the_text_exactly",
        statement="The tokens tile the text exactly, with no overlap and no character read twice.",
        home="reader",
        cost_contract=f"O(1)·V ({len(TILING_EXAMPLES)} witnesses)",
        examples=TILING_EXAMPLES,
        check=check_tiling,
    )

    from .registry import load_examples_json

    for name, ex in load_examples_json("token_stream.json").items():
        if ex["kind"] == "tokens_of_output":
            got = [[t.cls, t.text] for t in chain.tokens_of_output(ex["input"])]
        else:
            got = [[t.cls, t.text] for t in chain.tokens_of_gold(ex["input"])]
        with witness_check(locals()):
            assert got == ex["tokens"], f"token stream witness {name!r} disagreed"


def _form_stream(html: str) -> list[tuple[str, tuple[str, ...]]]:
    return [
        (t.text, tuple(sorted(t.markup)))
        for t in reader.read(html).tokens
        if t.text.strip()
    ]


@pytest.mark.parametrize(
    "html, want",
    [
        # (a raised and a subscript run on one base are one stack, written subscript then superscript)
        ("<p>z<sup>n</sup><sub>m</sub> k</p>", [("z", ()), ("m", ("sub",)), ("n", ("sup",)), ("k", ())]),
        ("<p>z<sub>n</sub><sup>m</sup> k</p>", [("z", ()), ("n", ("sub",)), ("m", ("sup",)), ("k", ())]),
        ("<p>z<sub>a</sub><sub>b</sub> k</p>", [("z", ()), ("ab", ("sub",)), ("k", ())]),
        ("<p>z<sup>a</sup><sup>b</sup> k</p>", [("z", ()), ("ab", ("sup",)), ("k", ())]),
    ],
)
def test_form_boundary_is_a_token_boundary_while_same_form_runs_stay_one_word(html, want):
    """Proposition: The tokens tile the text exactly (from test_raised_lowered_boundary.py)."""
    assert _form_stream(html) == want


def test_superscript_subscript_boundary_keeps_unit_separate_from_scripted_quantity():
    """Proposition: The tokens tile the text exactly (from test_raised_lowered_boundary.py)."""
    got = _form_stream(
        "<p>x<sup>2</sup> y<sub>1</sub> z<sup>n</sup><sub>m</sub> 10<sup>-3</sup> m<sup>2</sup></p>"
    )
    # (the stack of `z` is written subscript then superscript; the unit `m` after it stays its own token)
    assert [("m", ("sub",)), ("n", ("sup",)), ("m", ())] == [t for t in got if t[0] in ("n", "m")]
    assert "nm" not in [t[0] for t in got]




_SPACING_ACCENTS = [
    chr(cp)
    for cp in range(0x80, sys.maxunicode + 1)
    if (d := unicodedata.normalize("NFKC", chr(cp)))
    and len(d) >= 2
    and d[0] == " "
    and all(unicodedata.category(x) in ("Mn", "Mc", "Me") for x in d[1:])
]


def test_a_spacing_accent_is_a_visible_character():
    """A spacing accent is a visible character: deleting one costs what deleting a same-class char costs."""
    assert (
        hashlib.sha256("".join(_SPACING_ACCENTS).encode("utf-8")).hexdigest()
        == "64d2a63c8ae1e1060fed55a4f5ea1e3f79c1491bb02c81a056d545b85bb15fba"
    )
    blank_page = views.html("<p>a b</p>")

    def min_k(ch: str) -> int | None:
        return next(
            (
                k
                for k in range(5)
                if text_claims.found(schema.Text(f"a {ch} b", k, exact_case=True), blank_page)[0]
            ),
            None,
        )

    k_sym = min_k("@")
    assert k_sym == 1
    bad = []
    for ch in _SPACING_ACCENTS:
        got = min_k(ch)
        if got != k_sym:
            bad.append((f"U+{ord(ch):04X}", ch, unicodedata.category(ch), got, k_sym))
    assert not bad, (
        f"{len(bad)}/{len(_SPACING_ACCENTS)} spacing accents differed from k_sym={k_sym}: {bad[:8]}"
    )


def test_windows_cross_cell_seams_but_never_row_edges():
    """A window crosses a cell seam inside one table row and never crosses a row or table edge."""

    def check(t, p, sc: CountingScorer):
        assert p.claim_text is not None
        left, right = p.claim_text.split(" ", 1)
        same_row = f"<table><tr><td>{esc(left)}</td><td>{esc(right)}</td></tr></table>"
        ok_row, why_row = sc.verdict({"html": same_row}, t)
        if not ok_row:
            return mismatch(same_row, "pass", "fail", why_row or "window should cross same-row cell seam")
        if p.k == 0:
            diff_row = f"<table><tr><td>{esc(left)}</td></tr><tr><td>{esc(right)}</td></tr></table>"
            if sc.verdict({"html": diff_row}, t)[0]:
                return mismatch(diff_row, "fail", "pass", "window crossed a table row HardEdge")
            tbl_prose = f"<table><tr><td>{esc(left)}</td></tr></table><p>{esc(right)}</p>"
            if sc.verdict({"html": tbl_prose}, t)[0]:
                return mismatch(tbl_prose, "fail", "pass", "window crossed a table-to-prose HardEdge")
        return None

    run_law(
        law_name="windows_cross_cell_seams_but_never_row_edges",
        statement="A window crosses a cell seam inside one table row and never crosses a row or table edge.",
        home="reader",
        cost_contract="O(1)·V (3 calls)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.claim_text is not None
            and " " in p.claim_text
            and all(part.strip() for part in p.claim_text.split(" ", 1))
        ),
        check=check,
    )
    run_examples(
        law_name="windows_cross_cell_seams_but_never_row_edges__examples",
        statement="A window crosses a cell seam inside one table row and never crosses a row or table edge.",
        home="reader",
        cost_contract=f"O(1)·V ({len(SEAM_EXAMPLES)} witnesses)",
        examples=SEAM_EXAMPLES,
        check=check_witness,
    )


@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize(
    "row",
    [
        "Alpha Beta Gamma",
        "Total 12 items",
        "Total 12.34 items",
        "Total 1 234 items",
        "Total 12 345 678 items",
        "1 234.56 amount",
    ],
)
def test_splitting_a_paragraph_into_cells_in_one_row_preserves_the_verdict(row, point):
    """Every partition at word boundaries preserves a row claim's paragraph verdict."""
    words = row.split()
    claim = schema.Present(schema.Text(row, 0, exact_case=point == "Cased"))
    paragraph = f"<p>{esc(row)}</p>"
    expected = text_claims.present(claim, views.html(paragraph))[0]
    for boundaries in range(1, 1 << (len(words) - 1)):
        cells = [words[0]]
        for i, word in enumerate(words[1:]):
            if boundaries & (1 << i):
                cells.append(word)
            else:
                cells[-1] += " " + word
        output = "<table><tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in cells) + "</tr></table>"
        actual = text_claims.present(claim, views.html(output))[0]
        with witness_check(locals()):
            assert actual == expected, (
                f'Proposition "Windows cross cell seams but never row edges" broke for claim '
                f'{row!r} at {point}: '
                f"paragraph {paragraph!r} gave {expected}, output {output!r} gave {actual}"
            )


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("Total due", "p <q and Total due", True),
        ("y then", "if x <y then", True),
        ("x", "<b>x</b>", True),
    ],
)
def test_a_stray_less_than_is_text(claim, page, found):
    """Proposition: The reader reads text as the HTML standard parses it (a `<` before a letter
    that no `>` closes is text)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "text, want",
    [
        ("2100万", ["2100万"]),
        ("3千万", ["3千万"]),
        ("3千5百万", ["3千5百万"]),
        ("2100 万", ["2100", "万"]),
        ("2100\u00a0万", ["2100", "万"]),
    ],
)
def test_a_glued_run_of_magnitude_characters_is_one_token_and_a_spaced_one_is_a_word(text, want):
    """Proposition: A glued run of CJK magnitude characters is one quantity: a magnitude glued to its
    number is part of that token, one after a blank is a word."""
    got = [t.text for t in chain.tokens_of_gold(text) if t.cls != "Space"]
    with witness_check(locals()):
        assert got == want, (text, got, want)


@pytest.mark.parametrize(
    "claim, page, found",
    [
        ("7a", "$7 a$", True),
        ("a7", "$a 7$", True),
        ("7a", "$7a$", True),
        ("7", "$7 a$", False),
        ("7", "$7a$", False),
    ],
)
def test_a_source_blank_in_a_maths_span_never_renders(claim, page, found):
    """Proposition: A text claim matches output that writes the same text as an inline maths span."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "text, want",
    [
        ("x + 2", ["x", "+", "2"]),
        ("x − 2", ["x", "−", "2"]),
        ("x +2", ["x", "+2"]),
        ("cost $7a here", ["cost", "$7a", "here"]),
        
    ],
)
def test_a_sign_binds_only_when_glued_and_a_glued_short_run_joins_the_number(text, want):
    """Proposition: A spaced sign after an operand (a word, a letter, a number, a closing bracket) is
    binary; a glued sign binds. One to three letters glued to a number are part of its token."""
    got = [t.text for t in chain.tokens_of_gold(text) if t.cls != "Space"]
    with witness_check(locals()):
        assert got == want, (text, got, want)


@pytest.mark.parametrize(
    "claim, page, found",
    [ ("$7a", "cost $7a here", True), ("7a", "cost $7a here", False)],
)
def test_a_number_is_not_found_inside_a_currency_code_token(claim, page, found):
    """Proposition: A glued run of one to three letters is part of the number's token: the number alone is not
    found in it."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "html, want",
    [
        ("<p>0.003<sup>e</sup></p>", ["0.003", "e"]),
        ("<p>0.003<sup>a</sup></p>", ["0.003", "a"]),
        ("<p>1<sup>e</sup></p>", ["1e"]),
    ],
)
def test_a_superscript_letter_after_a_decimal_is_a_word_and_after_a_whole_number_part_of_it(html, want):
    """Proposition: A superscript letter after a number written with a decimal point is a separate word; the
    French ordinal after a whole number is one word."""
    got = [t.text for t in chain.tokens_of_output(html) if t.cls != "Space"]
    with witness_check(locals()):
        assert got == want, (html, got, want)


def test_a_number_is_found_before_a_superscript_letter_but_not_the_ordinal():
    """Proposition: The number before a footnote letter is found; the ordinal `1e` is one word, no number."""
    number = schema.Present(schema.Number("0.003"))
    one = schema.Present(schema.Number("1"))
    with witness_check(locals()):
        assert text_claims.present(number, views.html("<p>Value 0.003<sup>e</sup> in</p>"))[0]
        assert not text_claims.present(one, views.html("<p>Value 1<sup>e</sup> in</p>"))[0]


def _entity_stream(source: str):
    doc = reader.read(source)
    return [
        (t.cls, t.text, t.canon, t.markup, t.marks, t.cell, t.script, t.math)
        for t in doc.tokens
    ]


def test_a_noncharacter_written_as_an_entity_is_dropped_like_one_written_literally():
    assert _entity_stream("<p>\ufdd0</p>A") == _entity_stream("<p>&#xFDD0;</p>A")
    for ch in sorted(classes.NONCHARACTERS):
        cp = ord(ch)
        assert _entity_stream(f"<p>{ch}</p>A") == _entity_stream(f"<p>&#x{cp:X};</p>A"), hex(cp)


def test_no_entity_forges_the_image_mark():
    for src in ("a&#xFDE0;b", '<img alt="a&#xFDE0;b">', '<input value="a&#xFDE0;b">'):
        forged = [t for t in reader.read(src).tokens if classes.IMAGE_MARK_CHAR in t.text]
        assert not forged, src
    assert [t.cls for t in reader.read("a&#xFDE0;b").tokens] == ["Word"]
    assert _entity_stream('<img alt="&#xFDD0;">') == _entity_stream('<img alt="\ufdd0">')


def _mark_stream(source: str):
    doc = reader.read(source)
    return [
        (t.cls, t.text, t.canon, t.markup, t.marks, t.cell, t.script, t.math)
        for t in doc.tokens
    ]


def test_a_strike_overlay_in_a_separate_inline_element_keeps_the_strike():
    for joined, split, mark in (
        ("<b>A\u0335 x</b>", "<b>A<span>\u0335 x</span></b>", "strike"),
        ("<b>A\u0336</b> x", "<b>A</b>\u0336 x", "strike"),
        ("<b>A\u0332 x</b>", "<b>A<span>\u0332 x</span></b>", "underline"),
        ("<b>A\u0333</b> x", "<b>A</b><!--c--><i>\u0333</i> x", "underline"),
    ):
        a, b = _mark_stream(joined), _mark_stream(split)
        assert a == b, (joined, split, a, b)
        assert mark in a[0][4][0], (joined, a[0])
        if mark == "strike":
            assert "strike" in a[0][3], (joined, a[0])


def test_a_combining_mark_in_another_inline_element_keeps_its_bases_marks():
    joined = "<p><b>a\u0301</b> x</p>"
    split = "<p><b>a</b><span>\u0301</span> x</p>"
    a, b = _mark_stream(joined), _mark_stream(split)
    assert a == b, (a, b)
    assert "bold" in a[0][3] and "bold" in a[0][4][0], a[0]


def test_every_combining_mark_joins_its_base_across_an_inline_boundary():
    wrong = []
    checked = 0
    for cp in range(0x110000):
        c = chr(cp)
        if unicodedata.category(c) not in ("Mn", "Mc", "Me"):
            continue
        checked += 1
        plain_joined = _mark_stream(f"<p>a{c} b</p>")
        if plain_joined != _mark_stream(f"<p>a<span>{c}</span> b</p>"):
            wrong.append((hex(cp), unicodedata.name(c, ""), "span"))
            continue
        bold_joined = _mark_stream(f"<p><b>a{c}</b> b</p>")
        for label, split in (
            ("bold-span", f"<p><b>a</b><span>{c}</span> b</p>"),
            ("bold-comment-i", f"<p><b>a</b><!--c--><i>{c}</i> b</p>"),
        ):
            if bold_joined != _mark_stream(split):
                wrong.append((hex(cp), unicodedata.name(c, ""), label))
                break
    assert checked > 2000
    assert not wrong, wrong[:20]
