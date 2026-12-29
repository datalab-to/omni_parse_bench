"""Propositions of `seq` in the exact order of docs/scoring/laws.md §5."""

from __future__ import annotations

import functools
import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import blank_fields, ops, schema, text_claims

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

ORDER_ANCHOR_EXAMPLES = load_examples_json("order_witnesses.json")

END_OF_PAGE_SEQ_EXAMPLES = {
    "blank_field_without_stops_passes_when_empty_to_page_end": {
        "claim": mk_test(
            "ex_eop_ok",
            "blank_field",
            {"label": {"text": "Signature:", "max_diffs": 0}},
        ),
        "html": "<p>Signature: ___</p>",
        "expect": True,
    },
    "blank_field_without_stops_fails_when_filled_before_page_end": {
        "claim": mk_test(
            "ex_eop_bad",
            "blank_field",
            {"label": {"text": "Signature:", "max_diffs": 0}},
        ),
        "html": "<p>Signature: Alice</p>",
        "expect": False,
    },
}

NEAREST_CLOSING_ANCHOR_EXAMPLES = {
    "gap_stops_at_nearest_stop_before_later_text": {
        "claim": mk_test(
            "ex_nca_ok",
            "blank_field",
            {"label": {"text": "Born:", "max_diffs": 0}, "stops": [{"text": "City:", "max_diffs": 0}]},
        ),
        "html": "<p>Born: ___</p><p>City: Boston</p><p>City:</p>",
        "expect": True,
    },
    "gap_fails_when_filled_before_nearest_stop_even_if_later_stop_exists": {
        "claim": mk_test(
            "ex_nca_bad",
            "blank_field",
            {"label": {"text": "Born:", "max_diffs": 0}, "stops": [{"text": "City:", "max_diffs": 0}]},
        ),
        "html": "<p>Born: 1990</p><p>City:</p><p>City:</p>",
        "expect": False,
    },
}

LONGER_ANCHOR_EXAMPLES = {
    "label_inside_longer_stop_belongs_to_that_stop": {
        "claim": mk_test(
            "ex_la_ok",
            "blank_field",
            {"label": {"text": "Name:", "max_diffs": 0}, "stops": [{"text": "Last Name:", "max_diffs": 0}]},
        ),
        "html": "<p>Name: ___</p><p>Last Name: Smith</p>",
        "expect": True,
    },
    "standalone_label_still_fails_when_filled_beside_longer_stop": {
        "claim": mk_test(
            "ex_la_bad",
            "blank_field",
            {"label": {"text": "Name:", "max_diffs": 0}, "stops": [{"text": "Last Name:", "max_diffs": 0}]},
        ),
        "html": "<p>Name: Alice</p><p>Last Name: ___</p>",
        "expect": False,
    },
    "existential_order_does_not_drop_contained_windows": {
        "claim": mk_test(
            "ex_la_exists",
            "order",
            {
                "before": {"text": "Item 1", "max_diffs": 0},
                "after": {"text": "Item 1 Item 1", "max_diffs": 0},
            },
        ),
        "html": "<p>Item 1 Item 1 Item 1</p>",
        "expect": True,
    },
}


def test_sequence_passes_on_its_own_answer():
    """Every seq test passes on its own canonical answer page."""

    def check(t, p, sc: CountingScorer):
        html = ans_html(t)
        ok, why = sc.verdict({"html": html}, t)
        if not ok:
            return mismatch(html, "pass", "fail", why or "scorer rejected the claim's own answer")
        return None

    run_law(
        law_name="sequence_passes_on_its_own_answer",
        statement="Every seq test passes on its own canonical answer page.",
        home="seq",
        cost_contract="O(1)·V (1 call)",
        domain=lambda p, t: p.op == "seq",
        check=check,
    )


def test_silent_output_fails_every_sequence():
    """An empty, whitespace-only, empty-tag, or alt-only output fails every seq test."""

    def check(t, p, sc: CountingScorer):
        for silent in ("", "   \n\t  ", "<p></p><div></div>", '<img alt="Some alt text">'):
            ok, why = sc.verdict({"html": silent}, t)
            if ok:
                witness_note(
                    mismatch(silent, "fail", "pass", why or "silent output cannot satisfy any seq"), locals()
                )
        return None

    run_law(
        law_name="silent_output_fails_every_sequence",
        statement="A silent output fails every seq test.",
        home="seq",
        cost_contract="O(1)·V (4 calls)",
        domain=lambda p, t: p.op == "seq",
        check=check,
    )


def test_sequence_anchors_obey_match_invariances():
    """Every seq anchor obeys match's inert-markup and fold invariances, including under empty tables."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        for html in (f"<div><span>{base}</span></div>", "<table></table>" + base):
            ok, why = sc.verdict({"html": html}, t)
            if not ok:
                witness_note(mismatch(html, "pass", "fail", why or "inert markup broke seq anchor"), locals())
        if p.preset == "blank_field" and "λόγος" in base:
            sigma_base = base.replace("λόγος", "λόγοσ")
            ok_s0, _ = sc.verdict({"html": sigma_base}, t)
            with_tbl = "<table></table>" + sigma_base
            ok_s1, why_s1 = sc.verdict({"html": with_tbl}, t)
            if ok_s0 != ok_s1:
                return mismatch(
                    with_tbl,
                    verdict_word(ok_s0),
                    verdict_word(ok_s1),
                    why_s1 or "leading empty <table> switched blank_field off the chain's final_sigma fold",
                )
        return None

    run_law(
        law_name="sequence_anchors_obey_match_invariances",
        statement="Every seq anchor obeys match's inert-markup and fold invariances.",
        home="seq",
        cost_contract="O(1)·V (3-5 calls)",
        domain=lambda p, t: p.op == "seq",
        check=check,
    )
    run_examples(
        law_name="sequence_anchors_obey_match_invariances__examples",
        statement="Every seq anchor obeys match's inert-markup and fold invariances.",
        home="seq",
        cost_contract=f"O(1)·V ({len(ORDER_ANCHOR_EXAMPLES)} witnesses)",
        examples=ORDER_ANCHOR_EXAMPLES,
        check=check_witness,
    )


def test_swapping_ordered_anchors_breaks_order():
    """Order anchors share no token, and swapping disjoint single occurrences flips pass to fail."""

    def check(t, p, sc: CountingScorer):
        b, a = t.params.before, t.params.after
        fwd = f"<p>{esc(b)}</p><p>middle separator</p><p>{esc(a)}</p>"
        rev = f"<p>{esc(a)}</p><p>middle separator</p><p>{esc(b)}</p>"
        ok_f, why_f = sc.verdict({"html": fwd}, t)
        if not ok_f:
            return mismatch(fwd, "pass", "fail", why_f or "forward disjoint order failed")
        if sc.verdict({"html": rev}, t)[0]:
            return mismatch(rev, "fail", "pass", "swapped anchors wrongly passed order")
        ov = mk_test(
            "ov_ord",
            "order",
            {"before": {"text": "Alpha Beta", "max_diffs": 0}, "after": {"text": "Beta", "max_diffs": 0}},
        )
        if sc.verdict({"html": "<p>Alpha Beta</p>"}, ov)[0]:
            return mismatch(
                "<p>Alpha Beta</p>", "fail", "pass", "overlapping windows wrongly satisfied order"
            )
        return None

    run_law(
        law_name="swapping_ordered_anchors_breaks_order",
        statement=(
            "Order anchors share no token, and swapping disjoint single occurrences flips pass to fail."
        ),
        home="seq",
        cost_contract="O(1)·V (3 calls)",
        domain=lambda p, t: (
            p.op == "seq"
            and p.quantifier == "exists"
            and p.gaps == ("any",)
            and t.params.before.lower() != t.params.after.lower()
        ),
        check=check,
    )


def test_anchor_budgets_are_monotone_and_independent():
    """Raising one anchor's budget never breaks a pass, and one anchor's budget never leaks to the other."""

    def check(t, p, sc: CountingScorer):
        b, a = t.params.before, t.params.after
        kb, ka = t.params.budgets
        idx_b = next(i for i, c in enumerate(b) if c.isascii() and c.isalpha())
        rep_b = next(x for x in "qxjz" if x != b[idx_b].lower())
        b_mut = b[:idx_b] + rep_b + b[idx_b + 1 :]
        page = f"<p>{esc(b_mut)}</p><p>{esc(a)}</p>"
        t_lo = mk_test(
            f"{t.id}_lo",
            "order",
            {"before": {"text": b, "max_diffs": kb}, "after": {"text": a, "max_diffs": ka}},
        )
        t_hi = mk_test(
            f"{t.id}_hi",
            "order",
            {"before": {"text": b, "max_diffs": kb + 1}, "after": {"text": a, "max_diffs": ka}},
        )
        v_lo, _ = sc.verdict({"html": page}, t_lo)
        v_hi, why_hi = sc.verdict({"html": page}, t_hi)
        if v_lo and not v_hi:
            return mismatch(page, "pass", "fail", why_hi or f"passed at k_b={kb} but failed at k_b={kb + 1}")
        if kb == 0:
            t_ka = mk_test(
                f"{t.id}_ka",
                "order",
                {"before": {"text": b, "max_diffs": 0}, "after": {"text": a, "max_diffs": max(ka, 2)}},
            )
            if sc.verdict({"html": page}, t_ka)[0]:
                return mismatch(page, "fail", "pass", "k_b=0 leaked k_a budget into mutated before anchor")
        return None

    run_law(
        law_name="anchor_budgets_are_monotone_and_independent",
        statement="Anchor budgets are monotone and independent of each other.",
        home="seq",
        cost_contract="O(1)·V (2-3 calls)",
        domain=lambda p, t: (
            p.op == "seq"
            and p.quantifier == "exists"
            and any(c.isascii() and c.isalpha() for c in t.params.before)
        ),
        check=check,
    )


def _stop_text(t) -> str:
    stops = getattr(t.params, "stops", ()) or ()
    if stops:
        return stops[0].text
    end = getattr(t.params, "end", None)
    if end:
        return end.text if hasattr(end, "text") else end
    if isinstance(t.args, dict) and isinstance(t.args.get("end"), dict):
        return t.args["end"]["text"]
    return "EndStop:"


def test_gap_constraints_accept_allowed_fillers_and_reject_violations():
    """`any` is monotone on insertion; `empty`/`printed` accept blanks and reject filled values."""

    def check(t, p, sc: CountingScorer):
        if p.gaps == ("any",):
            b, a = t.params.before, t.params.after
            base = f"<p>{esc(b)}</p><p>{esc(a)}</p>"
            ins = f"<p>{esc(b)}</p><p>Inserted unrelated middle text.</p><p>{esc(a)}</p>"
            ok0, why0 = sc.verdict({"html": base}, t)
            if not ok0:
                return mismatch(base, "pass", "fail", why0 or "base order failed")
            ok1, why1 = sc.verdict({"html": ins}, t)
            if not ok1:
                return mismatch(ins, "pass", "fail", why1 or "inserting unrelated text into any-gap failed")
            return None

        label = p.claim_text or ""
        stop_txt = _stop_text(t)
        printed = getattr(t.params, "printed", None)
        p_txt = printed.text if printed is not None else ""

        ok_page = f"<p>{esc(label)} {esc(p_txt)} ___</p><p>{esc(stop_txt)}</p>"
        ok0, why0 = sc.verdict({"html": ok_page}, t)
        if not ok0:
            return mismatch(ok_page, "pass", "fail", why0 or "blank placeholder page should pass")
        filled = f"<p>{esc(label)} {esc(p_txt)} FilledValue</p><p>{esc(stop_txt)}</p>"
        if sc.verdict({"html": filled}, t)[0]:
            return mismatch(filled, "fail", "pass", f"filled value wrongly passed {p.gaps[0]}-gap")
        checked = f"<p>{esc(label)} {esc(p_txt)} ☑</p><p>{esc(stop_txt)}</p>"
        if sc.verdict({"html": checked}, t)[0]:
            return mismatch(checked, "fail", "pass", f"checked checkbox wrongly passed {p.gaps[0]}-gap")
        return None

    run_law(
        law_name="gap_constraints_accept_allowed_fillers_and_reject_violations",
        statement="Gap constraints accept allowed fillers and reject letters, digits, or checked boxes.",
        home="seq",
        cost_contract="O(1)·V (2-3 calls)",
        domain=lambda p, t: p.op == "seq",
        check=check,
    )


def test_quantifiers_match_existence_and_universal_conjunction():
    """Existential seq preserves pass under appending; universal seq checks every label copy."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        if p.quantifier == "exists":
            appended = base + "<p>Extra trailing text.</p>"
            ok1, why1 = sc.verdict({"html": appended}, t)
            if not ok1:
                return mismatch(appended, "pass", "fail", why1 or "appending trailing text broke exists")
            return None

        label = p.claim_text or ""
        stop_txt = _stop_text(t)
        printed = getattr(t.params, "printed", None)
        p_txt = printed.text if printed is not None else ""

        extra_ok = base + f"<p>{esc(label)} {esc(p_txt)}</p><p>{esc(stop_txt)}</p>"
        ok_both, why_both = sc.verdict({"html": extra_ok}, t)
        if not ok_both:
            return mismatch(extra_ok, "pass", "fail", why_both or "second passing label copy broke forall")
        extra_bad = base + f"<p>{esc(label)} {esc(p_txt)} John</p><p>{esc(stop_txt)}</p>"
        if sc.verdict({"html": extra_bad}, t)[0]:
            return mismatch(extra_bad, "fail", "pass", "second filled label copy wrongly passed forall")
        return None

    run_law(
        law_name="quantifiers_match_existence_and_universal_conjunction",
        statement=(
            "Existential seq preserves a pass under appending; "
            "universal seq requires every label copy to pass."
        ),
        home="seq",
        cost_contract="O(1)·V (2-3 calls)",
        domain=lambda p, t: p.op == "seq",
        check=check,
    )


_ORD_PAD_SHORT = "alpha beta gamma " * 10
_ORD_PAD_LONG = "alpha beta gamma " * 200
_ANCHOR_ORDER_CASES: list[tuple[str, str, str, str, str, int, bool]] = [
    ("order-turkish-pass", "ISTANBUL", "ANKARA", "ıstanbul", "ankara", 0, True),
    ("order-turkish-reverse-gold-pass", "ıstanbul", "DIYARBAKIR", "ISTANBUL", "dıyarbakır", 0, True),
    ("order-turkish-wrong-order-fail", "ANKARA", "ISTANBUL", "ıstanbul", "ankara", 0, False),
    ("order-case-and-fold-pass", "ÜBER", "λόγος", "über", "λόγοσ", 0, True),
    ("order-unit-and-digits-pass", "ma and pa", "total 1,240.50", "MA and PA", "total 1,240.50", 0, True),
    ("order-digits-mismatch-fail", "ISTANBUL", "total 1,240", "ıstanbul", "total 1240", 0, False),
]


@pytest.mark.exhaustive
@pytest.mark.parametrize("case", _ANCHOR_ORDER_CASES, ids=lambda c: c[0])
def test_unrelated_text_before_between_or_after_never_changes_order(case):
    """Unrelated padding before, between, or after order anchors never flips the verdict."""
    label, b_gold, a_gold, b_body, a_body, k, want = case
    claim = text_claims.Order(b_gold, a_gold, k)
    bare = text_claims.order(claim, views.html(f"<p>{b_body} {a_body}</p>"))[0]
    assert bare is want, f"{label}: bare verdict was {bare}, expected {want}"
    for pad_name, pad in (("short", _ORD_PAD_SHORT), ("long", _ORD_PAD_LONG)):
        for where, html in (
            ("before", f"<p>{pad}{b_body} {a_body}</p>"),
            ("between", f"<p>{b_body} {pad}{a_body}</p>"),
            ("after", f"<p>{b_body} {a_body} {pad}</p>"),
        ):
            got = text_claims.order(claim, views.html(html))[0]
            with witness_check(locals()):
                assert got is bare, f"{label}: {pad_name} padding {where} flipped verdict {bare} -> {got}"


_BF_TARGET, _BF_MASK = "Date of birth:", "__/__/____"
_BF_OTHERS = {
    "Name:": "Ann Lee",
    "Place of birth:": "Paris",
    "Phone:": "555 0101",
    "Email:": "ann at example.org",
}


def _bf_claim(labels=tuple(_BF_OTHERS), label=_BF_TARGET) -> blank_fields.BlankField:
    return blank_fields.BlankField(
        schema.Text(label, 0),
        schema.Text(_BF_MASK, 0),
        tuple(schema.Text(x, 0) for x in labels),
    )


def _bf_plain(label=_BF_TARGET) -> schema.Present:
    return schema.Present(schema.Text(label, 0))


def _bf_paragraphs(fields):
    return "".join(f"<p>{label} {value}</p>" for label, value in fields)


def _bf_one_line(fields):
    return "<p>" + " ".join(f"{label} {value}" for label, value in fields) + "</p>"


def _bf_two_columns(fields):
    return (
        "<table>"
        + "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in fields)
        + "</table>"
    )


def _bf_two_columns_th(fields):
    return (
        "<table>"
        + "".join(f"<tr><th>{label}</th><td>{value}</td></tr>" for label, value in fields)
        + "</table>"
    )


def _bf_header_row(fields):
    return (
        "<table><tr>"
        + "".join(f"<td>{label}</td>" for label, _ in fields)
        + "</tr><tr>"
        + "".join(f"<td>{value}</td>" for _, value in fields)
        + "</tr></table>"
    )


def _bf_read_across(fields):
    rows = [fields[i : i + 2] for i in range(0, len(fields), 2)]
    return (
        "<table>"
        + "".join(
            "<tr>" + "".join(f"<td>{label}</td><td>{value}</td>" for label, value in row) + "</tr>"
            for row in rows
        )
        + "</table>"
    )


def _bf_in_cell(fields):
    return "<table>" + "".join(f"<tr><td>{label} {value}</td></tr>" for label, value in fields) + "</table>"


def _bf_md_paragraphs(fields):
    return markdown.to_html("\n\n".join(f"{label} {value}" for label, value in fields))


def _bf_md_pipe(fields):
    return markdown.to_html(
        "| field | value |\n|---|---|\n" + "\n".join(f"| {label} | {value} |" for label, value in fields)
    )


_BF_LAYOUTS = {
    "paragraphs": _bf_paragraphs,
    "one line": _bf_one_line,
    "two columns": _bf_two_columns,
    "two columns th": _bf_two_columns_th,
    "header row": _bf_header_row,
    "read across": _bf_read_across,
    "label and value in one cell": _bf_in_cell,
}
_BF_1D_LAYOUTS = {k: v for k, v in _BF_LAYOUTS.items() if k != "header row"}
_BF_MARKDOWN = {"markdown paragraphs": _bf_md_paragraphs, "markdown pipe table": _bf_md_pipe}
_BF_BLANKS = [
    "",
    " ",
    "&nbsp;",
    "<br>",
    "<br><br>",
    "\n\n",
    "____",
    ".....",
    "_",
    "..",
    "…",
    "·",
    _BF_MASK,
    f"{_BF_MASK} ____",
    f" {_BF_MASK} ",
    "<span></span>",
    "<b></b>",
    "<input type=text>",
    "<p></p>",
    "_ _ _",
    "__",
    "|",
    "| | | |",
    "☐☐☐",
    "[ ] [ ]",
    ",",
    "€",
    "$",
    "%",
    "/",
    ":",
    "-",
    "\u2014",
    ".",
    "()",
    ", €",
]
_BF_PLAIN_BLANKS = ["", " ", "____", ".....", "_", "..", "…"]
_BF_TOKENS = ["x", "0", "N/A", "1990", "a b", "none", "1/2", "é", "中", "Paris", "[blank]x"]
_BF_FIELD = st.integers(0, len(_BF_OTHERS))
_BF_ORDER = st.permutations(list(_BF_OTHERS))
_BF_LAYOUT = st.sampled_from(list(_BF_LAYOUTS))
_BF_1D_LAYOUT = st.sampled_from(list(_BF_1D_LAYOUTS))


def _bf_fields_of(order, k, value, label=_BF_TARGET, shown=None):
    got = [(x, (shown or {}).get(x, _BF_OTHERS[x])) for x in order]
    got.insert(k, (label, value))
    return got


@given(
    _BF_1D_LAYOUT,
    st.sampled_from(_BF_BLANKS),
    _BF_FIELD,
    _BF_ORDER,
    st.sampled_from(["as printed", "upper", "lower"]),
)
def test_every_spelling_of_a_blank_field_passes_in_every_reading_order_layout(layout, blank, k, order, case):
    """Every blank spelling passes blank_field in every 1-D reading-order layout."""
    shape = {"as printed": str, "upper": str.upper, "lower": str.lower}[case]
    fields = [(shape(label), value) for label, value in _bf_fields_of(order, k, blank)]
    page = _BF_1D_LAYOUTS[layout](fields)
    assert blank_fields.blank_after(_bf_claim(), views.html(page))[0], (layout, page)


@given(st.sampled_from(list(_BF_MARKDOWN)), st.sampled_from(_BF_PLAIN_BLANKS), _BF_FIELD, _BF_ORDER)
def test_a_blank_field_in_markdown_passes_and_a_filled_one_fails_as_in_html(layout, blank, k, order):
    """A blank field in markdown passes and a filled one fails, matching HTML."""
    for value, want in ((blank, True), (f"{blank} 1990".strip(), False)):
        markdown_page = _BF_MARKDOWN[layout](_bf_fields_of(order, k, value))
        with witness_check(locals()):
            assert blank_fields.blank_after(_bf_claim(), views.html(markdown_page))[0] is want
    html_page = _BF_LAYOUTS["paragraphs" if layout == "markdown paragraphs" else "two columns"](
        _bf_fields_of(order, k, blank)
    )
    assert blank_fields.blank_after(_bf_claim(), views.html(html_page))[0]


@given(
    _BF_1D_LAYOUT,
    st.sampled_from(_BF_BLANKS),
    st.sampled_from(_BF_TOKENS),
    st.sampled_from(["before", "after", "alone"]),
    _BF_FIELD,
    _BF_ORDER,
)
def test_any_letter_or_digit_token_written_in_a_blank_field_fails_in_reading_order(
    layout, blank, token, where, k, order
):
    """Any letter or digit token written in a blank field fails in every 1-D reading-order layout."""
    assert blank_fields.blank_after(
        _bf_claim(), views.html(_BF_1D_LAYOUTS[layout](_bf_fields_of(order, k, blank)))
    )[0]
    value = {"before": f"{token} {blank}", "after": f"{blank} {token}", "alone": token}[where]
    page = _BF_1D_LAYOUTS[layout](_bf_fields_of(order, k, value))
    assert not blank_fields.blank_after(_bf_claim(), views.html(page))[0], (layout, value, page)




_FN_NUMBERS = [
    "8",
    "8.",
    "12 ",
    "8)",
    "(8)",
    "8a)",
    "a)",
    "A.",
    "iv.",
    "a2",
    "B7",
    "1.1",
    "2.3.4",
    "8:",
    "[8]",
    "9B.",
]
_FN_LABELS = ["EMAIL ADDRESS", "Place of birth", "Telephone number", "Signature of the applicant"]
_FN_LAYOUTS = ["paragraph", "cell"]


def _fn_page(prefix: str, label: str, layout: str) -> str:
    cell = f"{prefix} {label}".strip()
    return (
        f"<p>{cell}</p><p>NEXT FIELD</p>"
        if layout == "paragraph"
        else f"<table><tr><td>{cell}</td><td>NEXT FIELD</td></tr></table>"
    )


def _fn_blank(label: str, html: str) -> bool:
    return blank_fields.blank_after(
        blank_fields.BlankField(schema.Text(label, 0), None, (schema.Text("NEXT FIELD", 0),)),
        views.html(html),
    )[0]


@given(st.sampled_from(_FN_LABELS), st.sampled_from(_FN_NUMBERS), st.sampled_from(_FN_LAYOUTS))
def test_a_field_number_before_a_blank_label_never_makes_it_filled(label, number, layout):
    """A field number printed before a blank label never makes the field appear filled."""
    assert _fn_blank(label, _fn_page("", label, layout))
    assert _fn_blank(label, _fn_page(number, label, layout))


_FL_NAMES = ["Code postal", "Commune", "Ville", "Pays", "Motif", "Usage", "Adresse", "Telephone"]
_FL_VALUES = ["38610", "Gieres", "travaux", "Paris", "0612"]
_FL_FILLERS = ["Vu les pieces", "Oui", "Note", "Section 2", "Remplir en majuscules"]
_FL_SYMBOLS = ["*", "**"]
_FL_NUMBERS = st.sampled_from(["", "9 ", "9B. ", "12. ", "104 ", "3a "])


def _fl_blank(label: str, stops: list[str]) -> blank_fields.BlankField:
    return blank_fields.BlankField(
        schema.Text(label, 0), None, tuple(schema.Text(s, 0) for s in stops)
    )


def _fl_cell(*paragraphs: str) -> str:
    return "<table><tr><td>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</td></tr></table>"


def _fl_flat(*paragraphs: str) -> str:
    return "".join(f"<p>{p}</p>" for p in paragraphs)


def _fl_two(a: str, b: str, *rest: str, header: bool = False) -> str:
    """A table of two columns: its first row, then a row for each of `rest`; `header` writes the first row
    of header cells (a label in a header row has the cell below it for its field)."""
    cell = "th" if header else "td"
    return (
        f"<table><tr><{cell}>"
        + a
        + f"</{cell}><{cell}>"
        + b
        + f"</{cell}></tr>"
        + "".join(f"<tr><td>{x}</td><td></td></tr>" for x in rest)
        + "</table>"
    )


@given(
    st.permutations(_FL_NAMES).map(lambda p: p[:3]),
    st.sampled_from(_FL_SYMBOLS),
    st.booleans(),
    st.booleans(),
    st.sampled_from(_FL_VALUES),
)
def test_a_symbol_printed_after_a_stop_reads_the_same_on_both_sides(names, sym, gold_star, page_star, value):
    """A required-field symbol after a stop reads identically whether printed on both sides or page only."""
    label, stop, other = names
    if gold_star and not page_star:
        return
    mark = sym if page_star else ""
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : ____________</p><p>{stop}{mark} : {value} {other}{mark} : {value}</p>"
    assert blank_fields.blank_after(_fl_blank(label + " :", stops), views.html(page))[0], (stops, page)


@given(
    st.permutations(_FL_NAMES).map(lambda p: p[:3]),
    st.sampled_from(_FL_SYMBOLS),
    st.booleans(),
    st.sampled_from(_FL_VALUES),
)
def test_a_value_after_the_label_still_fails_whatever_the_symbols(names, sym, gold_star, value):
    """A value after the label still fails blank_field whatever symbols follow the stops."""
    label, stop, other = names
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : {value}</p><p>{stop}{sym} : x {other}{sym} : y</p>"
    assert not blank_fields.blank_after(_fl_blank(label + " :", stops), views.html(page))[0], (stops, page)


@given(
    st.lists(st.sampled_from(_FL_FILLERS), max_size=2),
    st.lists(st.sampled_from(_FL_FILLERS), max_size=2),
    st.sampled_from(["", "____", "travaux"]),
)
def test_paragraphs_in_a_cell_judge_a_label_as_the_same_paragraphs_outside_one(before, after, value):
    """Paragraphs inside a single table cell match blank_field identically to flat paragraphs."""
    test = _fl_blank("Motif :", ["Usage :"])
    paras = [*before, "Motif :" + (f" {value}" if value else ""), *after, "Usage : x"]
    assert (
        blank_fields.blank_after(test, views.html(_fl_flat(*paras)))[0]
        == blank_fields.blank_after(test, views.html(_fl_cell(*paras)))[0]
    )


@given(st.sampled_from(_FL_FILLERS), st.sampled_from(_FL_VALUES), st.booleans())
def test_a_value_in_the_cell_after_the_label_still_fails(filler, value, own_line):
    """A value after a label inside a cell fails whether on the same line or the next paragraph."""
    test = _fl_blank("Motif :", ["Usage :"])
    paras = [filler, f"Motif : {value}", "Usage : x"] if own_line else [filler, "Motif :", value, "Usage : x"]
    assert not blank_fields.blank_after(test, views.html(_fl_cell(*paras)))[0], paras


@given(st.sampled_from(_FL_VALUES), st.booleans())
def test_a_value_cell_that_begins_with_no_label_still_fails(value, right):
    """A value cell that does not begin with a stop label still fails blank_field."""
    test = _fl_blank("NAME (print)", ["SIGNATURE", "INSPECTOR ID NO."])
    page = (
        _fl_two("NAME (print)", value)
        if right
        else _fl_two("NAME (print)", "", f"{value} SIGNATURE", header=True)
    )
    assert not blank_fields.blank_after(test, views.html(page))[0], page


@given(_FL_NUMBERS, st.sampled_from(["", "____", "travaux"]))
def test_a_field_number_before_the_label_never_changes_the_verdict(number, value):
    """A field number before the label inside a cell never changes the blank_field verdict."""
    test = _fl_blank("CITY", ["PHONE"])
    page = f"<table><tr><td>{number}CITY{(' ' + value) if value else ''}</td><td></td></tr></table>"
    assert blank_fields.blank_after(test, views.html(page))[0] == (value != "travaux"), page


def test_blank_field_chain_witnesses_and_respelled_anchors():
    """Chain blank-field witnesses: masks, stops, universal copies, table cells, and respelled anchors."""

    def blank(html: str, label="Name:", printed=None, stops=()) -> bool:
        p = blank_fields.BlankField(
            schema.Text(label, 0),
            printed=None if printed is None else schema.Text(printed, 0),
            stops=tuple(schema.Text(s, 0) for s in stops),
        )
        return blank_fields.blank_after(p, views.html(html))[0]

    assert blank("<p>Name: ____</p>") and blank("<p>Name:</p>")
    assert not blank("<p>Name: Ann</p>")
    assert blank("<p>Date: __/__/____</p>", "Date:", "__/__/____")
    assert not blank("<p>Date: __/__/____ 12</p>", "Date:", "__/__/____")
    page = "<p>Name: ____</p><p>Place: Paris</p>"
    assert not blank(page)
    assert blank(page, stops=("Place:",))
    assert not blank("<p>Name: ____</p><p>Name: Ann</p>")
    assert blank("<p>Last Name: ____</p><p>Name: ____</p>", stops=("Last Name:",))
    assert blank("<table><tr><td>Name:</td><td></td></tr></table>")
    assert not blank("<table><tr><td>Name:</td><td>Ann</td></tr></table>")

    # Respelled anchors and wrapped-word anchors under blank_field
    dob, pob = "Date of birth:", "Place of birth:"
    for d in (
        "DATE OF BIRTH:",
        "Date  of  birth:",
        "Date&nbsp;of&nbsp;birth:",
        "<b>Date</b> of birth:",
        "Date of<br>birth:",
        "date of birth:",
    ):
        for p in (pob, "PLACE OF BIRTH:", "<i>Place</i> of birth:", "Place of<br>birth:"):
            with witness_check(locals()):
                assert blank(f"<p>Name: Ann Lee</p><p>{d} </p><p>{p} Paris</p>", dob, stops=(pob,))
            with witness_check(locals()):
                assert not blank(f"<p>Name: Ann Lee</p><p>{d} 1990</p><p>{p} Paris</p>", dob, stops=(pob,))

    for wrapped in (
        "<p>Date of self-<br>aware birth: </p><p>Place of birth:</p>",
        "<p>Date of self- aware birth: </p><p>Place of birth:</p>",
        "<p>Date of self-\naware birth: </p><p>Place of birth:</p>",
    ):
        with witness_check(locals()):
            assert blank(wrapped, "Date of selfaware birth:", stops=(pob,))
    assert not blank(
        "<p>Date of self-<br>aware birth: </p><p>Place of birth:</p>",
        "Date of self aware birth:",
        stops=(pob,),
    )

    unwrapped = "<p>Date of self-aware birth: </p><p>Place of birth:</p>"
    assert not blank(unwrapped, "Date of selfaware birth:", stops=(pob,))
    assert not blank(unwrapped, "Date of self aware birth:", stops=(pob,))

    # Region content re-expressed at present.text (cased)
    claim = schema.Present(schema.Text("12 May 1990", 0, exact_case=True))
    for ok_region in ("12 May 1990", "<b>12</b> May 1990", "12&nbsp;May 1990"):
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(f"<p>{dob} {ok_region}</p><p>{pob} Paris</p>"))[0]
    for bad_region in ("12 May 1991", "13 May 1990", "12 May 19900"):
        with witness_check(locals()):
            v = views.html(f"<p>{dob} {bad_region}</p><p>{pob} Paris</p>")
            assert not text_claims.present(claim, v)[0]


@given(_BF_1D_LAYOUT, st.integers(0, len(_BF_OTHERS) - 1), _BF_ORDER)
def test_the_next_fields_value_shifted_into_a_blank_field_fails_in_reading_order(layout, k, order):
    """Shifting the next field's value into a blank field fails in every 1-D reading-order layout."""
    after = order[k]
    blank_fields_list = _bf_fields_of(order, k, "")
    assert blank_fields.blank_after(_bf_claim(), views.html(_BF_1D_LAYOUTS[layout](blank_fields_list)))[0]
    shifted = _bf_fields_of(order, k, _BF_OTHERS[after], shown={after: ""})
    assert not blank_fields.blank_after(_bf_claim(), views.html(_BF_1D_LAYOUTS[layout](shifted)))[0]


@given(_BF_1D_LAYOUT, _BF_FIELD, _BF_FIELD, _BF_ORDER, st.sampled_from(["", "1990"]))
def test_moving_another_field_keeps_the_verdict_in_reading_order(layout, k, j, order, value):
    """Moving another field elsewhere preserves the blank_field verdict in every 1-D reading-order layout."""
    first = _bf_fields_of(order, k, value)
    moved = list(order)
    moved.insert(j % len(moved), moved.pop(0))
    second = _bf_fields_of(moved, k, value)
    one = blank_fields.blank_after(_bf_claim(), views.html(_BF_1D_LAYOUTS[layout](first)))[0]
    other = blank_fields.blank_after(_bf_claim(), views.html(_BF_1D_LAYOUTS[layout](second)))[0]
    assert one == other == (value == "")


_BF_WORDS_AFTER = ["lorem", "zz", "lorem ipsum", "a b c", "N/A", "5", "Paris", "x"]


@given(
    st.sampled_from(["same", "next", "stop_between"]),
    st.sampled_from(_BF_WORDS_AFTER),
    st.sampled_from([(), tuple(_BF_OTHERS)]),
    st.sampled_from(["DATE RECEIVED BY THE AGENCY", "Date of birth:", "Name (first, last)"]),
)
def test_any_text_after_a_blank_fields_label_fails_it_in_reading_order(where, text, stops, label):
    """Text after a blank label fails in its paragraph, the next, or before a stop; a stop after it passes."""
    claim = blank_fields.BlankField(
        schema.Text(label, 0), None, tuple(schema.Text(x, 0) for x in stops)
    )
    stop = stops[0] if stops else None
    assert blank_fields.blank_after(claim, views.html(f"<p>{label}</p>"))[0]
    assert blank_fields.blank_after(claim, views.html(f"<p>{text}</p><p>{label}</p>"))[0]
    if stop:
        assert blank_fields.blank_after(claim, views.html(f"<p>{label}</p><p>{stop}</p>"))[0]
    after = {
        "same": f"<p>{label} {text}</p>",
        "next": f"<p>{label}</p><p>{text}</p>",
        "stop_between": f"<p>{label}</p><p>{text}</p><p>{stop or ''}</p>",
    }[where]
    assert not blank_fields.blank_after(claim, views.html(after))[0], (where, text, after)


_BS_STOPS = {
    "Address:": [
        "Address:",
        "Address<sup>1</sup>:",
        "Address<sup>a</sup>:",
        "Address[1]:",
        "Address*:",
        "Address<sup>*</sup>:",
    ],
    "M (SD):": ["M (SD):", "M(SD):"],
    "5个Inception:": ["5个Inception:", "5 个Inception:", "5个Inception<sup>2</sup>:"],
    "τέλος:": ["τέλος:", "τέλοσ:", "τέλος<sup>1</sup>:"],
    "1: 2:": ["1: 2:", "1:2:"],
    "2.1 ± 0.1:": ["2.1 ± 0.1:", "2.1±0.1:", "2.1 ±0.1:"],
}
_BS_CONTAINERS = ["paragraph", "cell right", "cell below"]


def _bs_page(container: str, cell: str) -> str:
    if container == "paragraph":
        return f"<p>Name:</p><p>{cell}</p>"
    if container == "cell right":
        return f"<table><tr><td>Name:</td><td>{cell}</td></tr></table>"
    return f"<table><tr><th>Name:</th><th></th></tr><tr><td>{cell}</td><td>Ann</td></tr></table>"


@given(st.sampled_from(sorted(_BS_STOPS)), st.sampled_from(_BS_CONTAINERS))
def test_a_stop_in_the_next_field_ends_the_blank_in_a_paragraph_and_in_a_cell(stop, container):
    """A stop in the next paragraph, right cell, or cell below ends a blank field under one matcher."""
    claim = blank_fields.BlankField(
        schema.Text("Name:", 0), stops=(schema.Text(stop, 0),)
    )
    for spelling in _BS_STOPS[stop]:
        with witness_check(locals()):
            assert blank_fields.blank_after(claim, views.html(_bs_page(container, f"{spelling} 12 Main")))[0]
        broken = "Q" + spelling[1:]
        with witness_check(locals()):
            assert not blank_fields.blank_after(
                claim, views.html(_bs_page(container, f"{broken} 12 Main"))
            )[0]
    for a, b in itertools.combinations(_BS_CONTAINERS, 2):
        for spelling in _BS_STOPS[stop]:
            with witness_check(locals()):
                assert (
                    blank_fields.blank_after(claim, views.html(_bs_page(a, f"{spelling} 12 Main")))[0]
                    == blank_fields.blank_after(claim, views.html(_bs_page(b, f"{spelling} 12 Main")))[0]
                )


@given(
    st.sampled_from(["", " Barnaby Thorne", " (708) 330 1234", " 02/06/2003", " QE 53"]),
    st.booleans(),
)
def test_a_neighbour_that_begins_with_another_label_never_changes_the_verdict_without_prefix(tail, right):
    """A right or below neighbour cell starting with a stop label never fills a blank field."""
    claim = _fl_blank("NAME (print)", ["SIGNATURE", "INSPECTOR ID NO."])
    other = f"SIGNATURE{tail}"
    page = _fl_two("NAME (print)", other) if right else _fl_two("NAME (print)", "", other, header=True)
    assert blank_fields.blank_after(claim, views.html(page))[0], page


@given(st.sampled_from(["", *_FL_VALUES]))
def test_a_cell_left_of_the_label_is_never_its_value(left):
    """A cell left of a row-end label never fills it; a cell below it does when the label is in a header row,
    and does not when it is in a body row (its field is the rest of its cell, then the cell to its right)."""
    claim = _fl_blank("Federal Tax ID:", ["Name of Legal Entity:"])
    page = f"<table><tr><td>Name of Legal Entity:</td><td>{left}</td><td>Federal Tax ID:</td></tr></table>"
    assert blank_fields.blank_after(claim, views.html(page))[0], page
    rows = f"<tr><td></td><td></td><td>{left or 'x'}</td></tr></table>"
    head = "<table><tr><th>Name of Legal Entity:</th><th></th><th>Federal Tax ID:</th></tr>" + rows
    body = "<table><tr><td>Name of Legal Entity:</td><td></td><td>Federal Tax ID:</td></tr>" + rows
    assert not blank_fields.blank_after(claim, views.html(head))[0], head
    assert blank_fields.blank_after(claim, views.html(body))[0], body


def test_a_printed_item_number_directly_before_a_stop_belongs_to_the_stop():
    """An item-number token directly before a stop belongs to the stop, not the gap; other text fails."""
    # Negative guard: non-item-number text before the item number still fills the gap,
    # and all-zero digit tokens (`0`, `0.`, `00`, Arabic-Indic `٠`) are values, not item numbers
    guard_claim = blank_fields.BlankField(
        schema.Text("Name:", 0), stops=(schema.Text("Address:", 0),)
    )
    assert not blank_fields.blank_after(guard_claim, views.html("<p>Name: Ann 12 Address:</p>"))[0]
    for zero_html in (
        "<p>Name:<br>0 Address:</p>",
        "<p>Name: <p></p> 0 Address:</p>",
        "<p>Name: 0. Address:</p>",
        "<p>Name:<br>00 Address:</p>",
        "<p>Name:<br>\u0660 Address:</p>",
        "<table><tr><td>Name:</td><td>0 Address:</td></tr></table>",
    ):
        assert not blank_fields.blank_after(guard_claim, views.html(zero_html))[0], zero_html

    # 24 cases from test_blank_stops.py (6 stops x ['9G. ', '12 '] x {cell right, cell below}) + Arabic-Indic
    for stop in ("Address:", "M (SD):", "5个Inception:", "τέλος:", "1: 2:", "2.1 ± 0.1:"):
        claim = blank_fields.BlankField(
            schema.Text("Name:", 0), stops=(schema.Text(stop, 0),)
        )
        for number in ("9G. ", "12 ", "١٢. "):
            cell = f"{number}{stop} 12 Main"
            for html in (
                f"<table><tr><td>Name:</td><td>{cell}</td></tr></table>",
                f"<table><tr><td>Name:</td><td></td></tr><tr><td>{cell}</td><td>Ann</td></tr></table>",
            ):
                with witness_check(locals()):
                    assert blank_fields.blank_after(claim, views.html(html))[0], (stop, number, html)

    # 10 cases from test_form_labels.py (['9 ', '9B. ', '12. ', '104 ', '3a '] x {right, below})
    fl_claim = _fl_blank("NAME (print)", ["SIGNATURE", "INSPECTOR ID NO."])
    for number in ("9 ", "9B. ", "12. ", "104 ", "3a "):
        other = f"{number}SIGNATURE"
        for html in (
            f"<table><tr><td>NAME (print)</td><td>{other}</td></tr></table>",
            f"<table><tr><td>NAME (print)</td><td></td></tr><tr><td>{other}</td><td></td></tr></table>",
        ):
            with witness_check(locals()):
                assert blank_fields.blank_after(fl_claim, views.html(html))[0], (number, html)


def test_blank_field_witnesses():
    """Ported 1-D blank_field witnesses preserving exact label, stops, html, and verdict."""
    from .registry import load_examples_json

    for name, ex in load_examples_json("blank_field_witnesses.json").items():
        claim = blank_fields.BlankField(
            schema.Text(ex["label"], 0),
            stops=tuple(schema.Text(s, 0) for s in ex["stops"]),
        )
        with witness_check(locals()):
            assert blank_fields.blank_after(claim, views.html(ex["html"]))[0] is ex["expect"], name


def test_extra_stop_outside_the_region_leaves_blank_field_unchanged():
    """Adding a stop token outside every failing label region leaves a blank_field verdict unchanged."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        stops = getattr(t.params, "stops", ()) or ()
        with_extra = base + f"<p>{esc(stops[0].text)}</p>"
        ok1, why1 = sc.verdict({"html": with_extra}, t)
        if ok1 != ok0:
            return mismatch(
                with_extra,
                verdict_word(ok0),
                verdict_word(ok1),
                why1 or "extra stop outside region flipped verdict",
            )
        return None

    run_law(
        law_name="extra_stop_outside_the_region_leaves_blank_field_unchanged",
        statement="Adding a stop token outside every failing label region leaves blank_field unchanged.",
        home="seq",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: (
            p.op == "seq" and p.quantifier == "forall" and bool(getattr(t.params, "stops", ()))
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )


def test_a_closing_sequence_anchor_may_be_the_end_of_the_page():
    """In seq, a closing anchor may be the end of the page (blank_after runs to next stop or page end)."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "blank_after without stops did not treat end of page as the closing anchor",
            )
        return None

    run_examples(
        law_name="a_closing_sequence_anchor_may_be_the_end_of_the_page",
        statement="In seq, a closing anchor may be the end of the page.",
        home="seq",
        cost_contract="O(1)·V (2 examples)",
        examples=END_OF_PAGE_SEQ_EXAMPLES,
        check=check,
    )


def test_the_gap_ends_at_the_nearest_closing_anchor_or_the_end_of_the_page():
    """In universal seq, the gap ends at the nearest closing anchor (or the end of the page)."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "gap did not stop at the nearest closing anchor",
            )
        return None

    run_examples(
        law_name="the_gap_ends_at_the_nearest_closing_anchor_or_the_end_of_the_page",
        statement="The gap ends at the nearest closing anchor (or the end of the page).",
        home="seq",
        cost_contract="O(1)·V (2 examples)",
        examples=NEAREST_CLOSING_ANCHOR_EXAMPLES,
        check=check,
    )


def test_a_window_inside_a_longer_anchor_belongs_to_that_anchor():
    """For EVERY-copy seq, a copy inside a longer anchor is not a copy; existential seq keeps it."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "containment rule misapplied between universal and existential seq",
            )
        return None

    run_examples(
        law_name="a_window_inside_a_longer_anchor_belongs_to_that_anchor",
        statement=(
            "When a sequence asks for EVERY copy of an anchor, a copy lying inside a window of a "
            "different, longer anchor is not a copy."
        ),
        home="seq",
        cost_contract="O(1)·V (3 examples)",
        examples=LONGER_ANCHOR_EXAMPLES,
        check=check,
    )


def test_adjacent_claims_in_one_match_are_a_sequence_with_an_empty_gap():
    """If `g1 g2` matches exactly, then g1 followed by g2 with an empty gap is an existential sequence."""
    parts = ("Alpha", "beta", "café", "cafe\u0301", "ſtar", "x²", "ab", "a-b", "Total", "Note")
    for point in ("Cased", "Words"):
        for g1 in parts:
            for g2 in parts:
                for page in (f"{g1} {g2}", f"x {g1} {g2} y", f"{g1}  {g2}"):
                    out = chain.tokens_of_output(f"<p>{esc(page)}</p>")
                    whole = ops.match(chain.tokens_of_gold(f"{g1} {g2}"), out, point, 0)
                    if not whole:
                        continue
                    w1 = ops.match(chain.tokens_of_gold(g1), out, point, 0)
                    w2 = ops.match(chain.tokens_of_gold(g2), out, point, 0)
                    with witness_check(locals()):
                        assert ops.seq([w1, w2], [functools.partial(ops.empty_gap, out)]), (
                            f'Proposition "Adjacent claims in one match are a sequence with an '
                            f'empty gap" broke at '
                            f"{point}: {g1!r} {g2!r} matched whole on {page!r} but not as a sequence"
                        )


_ITEM_NUMBER_ROWS = [  # (token before the stop, is an item number)
    ("9", True),
    ("12.", True),
    ("9B.", True),
    ("3a", True),
    ("\u0661\u0662.", True),
    ("(1)", False),  # a bracketed number, a letter with a bracket, a Roman numeral and zero stay in the gap
    ("a)", False),
    ("IV.", False),
    ("0", False),
    ("0.", False),
    ("00", False),
    ("\u0660", False),
]




@pytest.mark.parametrize(
    "printed,page_text,words,cased",
    [
        ("N/A", "n/a", True, False),  # the printed text folds its case at folded only
        ("N/A", "N/A", True, True),
        ("____", "_ _ _ _", True, True),  # a run of fill characters reads as the same run, blanks or not
        ("_ _ _ _", "____", True, True),
    ],
)
def test_a_printed_gap_text_matches_its_page_text_by_the_fold_of_the_point(printed, page_text, words, cased):
    """Proposition: A blank field's printed text is read like a text claim: its case folds at `folded`
    only, and a fill run reads as the same run with or without blanks between its characters."""
    for case, want in ((False, words), (True, cased)):
        claim = blank_fields.BlankField(
            schema.Text("Name:", 0),
            printed=schema.Text(printed, 0, exact_case=case),
            stops=(schema.Text("Address:", 0),),
        )
        page = f"<table><tr><td>Name:</td><td>{page_text}</td><td>Address:</td></tr></table>"
        with witness_check(locals()):
            assert blank_fields.blank_after(claim, views.html(page))[0] is want, (printed, page_text, case)
