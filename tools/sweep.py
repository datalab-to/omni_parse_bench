#!/usr/bin/env python3
"""Cross-type, directional, monotonicity, and code-guided consistency sweep for the OPB scorer.

Runs the sweep waves plus a named regression checklist in a single process.
Usage:
    nice -n 10 uv run python tools/sweep.py --out baseline.json
    nice -n 10 uv run python tools/sweep.py --compare baseline.json --out current.json
    nice -n 10 uv run python tools/sweep.py --fast
"""

import argparse
import html as _html
import itertools
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests


# --------------------------------------------------------------------------- runner helpers


def _parse(kind: str, args: dict[str, Any], settings: dict[str, Any] | None = None):
    t = {
        "id": "sweep",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _arg(s: str, max_diffs: int = 0, exact_case: bool = False) -> dict[str, Any]:
    d: dict[str, Any] = {"text": s, "max_diffs": max_diffs}
    if exact_case:
        d["exact_case"] = True
    return d


def _run(
    kind: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None
) -> tuple[bool | None, str]:
    try:
        params = _parse(kind, args, settings)
    except ValueError as e:
        return None, f"PARSE_ERR: {e}"
    try:
        ok, why = runners.run(kind, params, views.html(page))
        return ok, why
    except Exception as e:
        return None, f"CRASH: {type(e).__name__}: {e}"


def _has_html(s: str) -> bool:
    return "<" in s and ">" in s


def evaluate_all_types(gold: str, out: str) -> dict[str, tuple[bool | None, str]]:
    res: dict[str, tuple[bool | None, str]] = {}
    res["present"] = _run("present", {"content": _arg(gold)}, f"<p>{out}</p>")
    res["present_exact"] = _run("present", {"content": _arg(gold, exact_case=True)}, f"<p>{out}</p>")
    ok_abs, why_abs = _run("absent", {"content": _arg(gold)}, f"<p>{out}</p>")
    res["absent_found"] = (None if ok_abs is None else (not ok_abs), why_abs)
    res["order_before"] = _run(
        "order", {"before": _arg(gold), "after": _arg("ZZAFTER")}, f"<p>{out}</p><p>ZZAFTER</p>"
    )
    res["order_after"] = _run(
        "order", {"before": _arg("ZZBEFORE"), "after": _arg(gold)}, f"<p>ZZBEFORE</p><p>{out}</p>"
    )
    res["repeat_1"] = _run("repeat", {"content": _arg(gold)}, f"<p>{out}</p>", {"expected_count": 1})
    res["repeat_2"] = _run(
        "repeat", {"content": _arg(gold)}, f"<p>{out}</p><p>{out}</p>", {"expected_count": 2}
    )
    res["tc_cell"] = _run(
        "table_cell",
        {"cell": _arg(gold), "left": _arg("RowLabel")},
        f"<table><tr><td>RowLabel</td><td>{out}</td></tr></table>",
    )
    res["tc_headings"] = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg(gold)]},
        f"<table><tr><th>{out}</th></tr><tr><td>999</td></tr></table>",
    )
    res["tc_section"] = _run(
        "table_cell",
        {"cell": _arg("999"), "section": _arg(gold)},
        f"<table><tr><td colspan=2>{out}</td></tr><tr><td>999</td><td>2</td></tr></table>",
    )
    res["tc_top_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "top_heading": _arg(gold)},
        f"<table><tr><th>{out}</th></tr><tr><td>999</td></tr></table>",
    )
    res["tc_left_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "left_heading": _arg(gold)},
        f"<table><tr><th>{out}</th><td>999</td></tr></table>",
    )
    res["tc_right_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "right_heading": _arg(gold)},
        f"<table><tr><td>999</td><th>{out}</th></tr></table>",
    )
    res["tc_left"] = _run(
        "table_cell",
        {"cell": _arg("999"), "left": _arg(gold)},
        f"<table><tr><td>{out}</td><td>999</td></tr></table>",
    )
    res["tc_right"] = _run(
        "table_cell",
        {"cell": _arg("999"), "right": _arg(gold)},
        f"<table><tr><td>999</td><td>{out}</td></tr></table>",
    )
    res["tc_up"] = _run(
        "table_cell",
        {"cell": _arg("999"), "up": _arg(gold)},
        f"<table><tr><td>{out}</td></tr><tr><td>999</td></tr></table>",
    )
    res["tc_down"] = _run(
        "table_cell",
        {"cell": _arg("999"), "down": _arg(gold)},
        f"<table><tr><td>999</td></tr><tr><td>{out}</td></tr></table>",
    )
    res["verbatim_content"] = _run(
        "verbatim",
        {"start": _arg("ZZSTART"), "content": _arg(gold), "end": _arg("ZZEND")},
        f"<p>ZZSTART {out} ZZEND</p>",
    )
    res["verbatim_start"] = _run(
        "verbatim",
        {"start": _arg(gold), "content": _arg("BODYTEXT"), "end": _arg("ZZEND")},
        f"<p>{out} BODYTEXT ZZEND</p>",
    )
    res["format_span"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg(gold), "after": _arg(" omega")},
        f"<p>alpha <b>{out}</b> omega</p>",
        {"marks": ["bold"]},
    )
    res["format_before"] = _run(
        "format",
        {"before": _arg(gold + " "), "span": _arg("TargetWord"), "after": _arg(" omega")},
        f"<p>{out} <b>TargetWord</b> omega</p>",
        {"marks": ["bold"]},
    )
    res["format_after"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg("TargetWord"), "after": _arg(" " + gold)},
        f"<p>alpha <b>TargetWord</b> {out}</p>",
        {"marks": ["bold"]},
    )
    res["format_absent"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg(gold), "after": _arg(" omega")},
        f"<p>alpha <b>{out}</b> omega</p>",
        {"absent": ["italic"]},
    )
    res["heading_levels"] = _run(
        "heading_levels",
        {"headings": [_arg(gold), _arg("Second heading")]},
        f"<h1>{out}</h1><h2>Second heading</h2>",
        {"depths": [0, 1]},
    )
    res["list_ol"] = _run(
        "list_markers",
        {"items": [_arg(gold), _arg("second item")]},
        f"<ol><li>{out}</li><li>second item</li></ol>",
    )
    res["list_written"] = _run(
        "list_markers", {"items": [_arg(gold), _arg("second item")]}, f"<p>1. {out}</p><p>2. second item</p>"
    )
    res["blank_field_p"] = _run(
        "present", {"content": _arg(gold + " :")}, f"<p>{out} :</p>", {"blank_after": True}
    )
    res["blank_field_td"] = _run(
        "present",
        {"content": _arg(gold + " :")},
        f"<table><tr><td>{out} :</td><td></td></tr></table>",
        {"blank_after": True},
    )
    res["figure_caption"] = _run(
        "figure_text", {"content": _arg(gold)}, f"<figure><figcaption>{out}</figcaption></figure>"
    )
    if not _has_html(out):
        alt_val = _html.escape(out, quote=True)
        res["figure_alt"] = _run(
            "figure_text", {"content": _arg(gold)}, f'<figure><img alt="{alt_val}"></figure>'
        )
    rep = max(1, (60 // max(1, len(gold))) + 2)
    long_g = " . ".join([gold] * rep)
    long_o = " . ".join([out] * rep)
    res["no_invented"] = _run(
        "no_invented_text", {"content": {"text": long_g, "max_diffs": 0}, "extra": []}, f"<p>{long_o}</p>"
    )
    return res


def eval_fast(gold: str, out: str) -> dict[str, bool | None]:
    return {
        "present": _run("present", {"content": _arg(gold)}, f"<p>{out}</p>")[0],
        "present_k1": _run("present", {"content": _arg(gold, 1)}, f"<p>{out}</p>")[0],
        "present_exact": _run("present", {"content": _arg(gold, exact_case=True)}, f"<p>{out}</p>")[0],
        "order": _run("order", {"before": _arg(gold), "after": _arg("ZZ")}, f"<p>{out}</p><p>ZZ</p>")[0],
        "repeat": _run("repeat", {"content": _arg(gold)}, f"<p>{out}</p>", {"expected_count": 1})[0],
        "tc_cell": _run(
            "table_cell",
            {"cell": _arg(gold), "left": _arg("L")},
            f"<table><tr><td>L</td><td>{out}</td></tr></table>",
        )[0],
        "tc_cell_k1": _run(
            "table_cell",
            {"cell": _arg(gold, 1), "left": _arg("L")},
            f"<table><tr><td>L</td><td>{out}</td></tr></table>",
        )[0],
        "tc_left": _run(
            "table_cell",
            {"cell": _arg("999"), "left": _arg(gold)},
            f"<table><tr><td>{out}</td><td>999</td></tr></table>",
        )[0],
        "tc_headings": _run(
            "table_cell",
            {"cell": _arg("999"), "headings": [_arg(gold)]},
            f"<table><tr><th>{out}</th></tr><tr><td>999</td></tr></table>",
        )[0],
        "heading": _run(
            "heading_levels",
            {"headings": [_arg(gold), _arg("Second")]},
            f"<h1>{out}</h1><h2>Second</h2>",
            {"depths": [0, 1]},
        )[0],
        "list_ol": _run(
            "list_markers", {"items": [_arg(gold), _arg("second")]}, f"<ol><li>{out}</li><li>second</li></ol>"
        )[0],
        "verbatim": _run(
            "verbatim",
            {"start": _arg("ZZS"), "content": _arg(gold), "end": _arg("ZZE")},
            f"<p>ZZS {out} ZZE</p>",
        )[0],
        "bf_p": _run("present", {"content": _arg(gold + " :")}, f"<p>{out} :</p>", {"blank_after": True})[0],
        "bf_td": _run(
            "present",
            {"content": _arg(gold + " :")},
            f"<table><tr><td>{out} :</td><td></td></tr></table>",
            {"blank_after": True},
        )[0],
    }


# --------------------------------------------------------------------------- 42-cluster regression checklist


def check_known_42() -> dict[str, dict[str, Any]]:
    """Direct regression probes for all 42 clusters found.

    Each entry reports `ok: True` when the expected (fixed) behaviour holds,
    and `ok: False` when the bug is still present.
    """
    checks: dict[str, tuple[bool, str]] = {}

    def rec(cid: str, ok: bool, detail: str) -> None:
        checks[cid] = (ok, detail)

    # 1. verbatim self-consistency on x^2
    ok = _run(
        "verbatim",
        {"start": _arg("ZZS"), "content": _arg("value x^2 here"), "end": _arg("ZZE")},
        "<p>ZZS value x^2 here ZZE</p>",
    )[0]
    rec("c01_verbatim_self_x2", bool(ok), f"got={ok}")

    # 2. verbatim start-anchor self-consistency on fraction / comb / mark / leader
    s_ok = all(
        _run(
            "verbatim",
            {"start": _arg(s), "content": _arg("BODY"), "end": _arg("ZZE")},
            f"<p>{s} BODY ZZE</p>",
        )[0]
        for s in (
            "add 1/2 cup",
            "add ½ cup",
            "code |A|B|C|D| end",
            "Smith and Jones [1]",
            "Line Regulation ....",
        )
    )
    rec("c02_verbatim_start_anchor_self", s_ok, f"all_pass={s_ok}")

    # 3. figure_text <img alt> overlay strike
    ok = _run(
        "figure_text",
        {"content": _arg("Smith and Jones")},
        '<figure><img alt="Smith o\u0336l\u0336d\u0336 and Jones"></figure>',
    )[0]
    rec("c03_figure_alt_overlay_strike", bool(ok), f"got={ok}")

    # 4. list_markers <br>
    ok1 = _run(
        "list_markers",
        {"items": [_arg("hello world"), _arg("second")]},
        "<ol><li>hello<br>world</li><li>second</li></ol>",
    )[0]
    ok2 = _run(
        "list_markers",
        {"items": [_arg("hello world"), _arg("second")]},
        "<p>1. hello<br>world</p><p>2. second</p>",
    )[0]
    rec("c04_list_markers_br", bool(ok1 and ok2), f"ol={ok1} written={ok2}")

    # 5. table_cell locators unit case (should FAIL like present)
    ok_nm = _run(
        "table_cell",
        {"cell": _arg("999"), "left": _arg("775 nm wave")},
        "<table><tr><td>775 NM wave</td><td>999</td></tr></table>",
    )[0]
    ok_nM = _run(
        "table_cell",
        {"cell": _arg("999"), "left": _arg("775 nM conc")},
        "<table><tr><td>775 nm conc</td><td>999</td></tr></table>",
    )[0]
    rec("c05_tc_locators_unit_case", (ok_nm is False and ok_nM is False), f"nm_NM={ok_nm} nM_nm={ok_nM}")

    # 6. tc_headings drops brackets / dates / asterisks / 3-char runs (should FAIL)
    h1 = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg("code [1][2][3][4] end")]},
        "<table><tr><th>code 1234 end</th></tr><tr><td>999</td></tr></table>",
    )[0]
    h2 = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg("on ¼/2024 ok")]},
        "<table><tr><th>on 1/4/2024 ok</th></tr><tr><td>999</td></tr></table>",
    )[0]
    h3 = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg("Name **** here")]},
        "<table><tr><th>Name here</th></tr><tr><td>999</td></tr></table>",
    )[0]
    h4 = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg("Line ··· Regulation")]},
        "<table><tr><th>Line Regulation</th></tr><tr><td>999</td></tr></table>",
    )[0]
    rec("c06_tc_headings_non_leaders", not any((h1, h2, h3, h4)), f"brk={h1} date={h2} ast={h3} mid={h4}")

    # 7. blank_field_td vs present on combs / carets / sigma / marks
    b1 = _run(
        "present",
        {"content": _arg("code |1|2|3|4| end :")},
        "<table><tr><td>code 1234 end :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    b2 = _run(
        "present",
        {"content": _arg("rate kg^{-1} s :")},
        "<table><tr><td>rate kg<sup>-1</sup> s :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    b3 = _run(
        "present",
        {"content": _arg("λόγοσ here :")},
        "<table><tr><td>λόγος here :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    b4 = _run(
        "present",
        {"content": _arg("Smith and Jones :")},
        "<table><tr><td>Smith¹ and Jones :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    rec(
        "c07_blank_field_td_folds",
        bool(b1 and b2 and b3 and b4),
        f"comb={b1} caret={b2} sigma={b3} mark={b4}",
    )

    # 8. blank_field_p vs present on underscores & inline LaTeX
    bp1 = _run("present", {"content": _arg("Name ____ here :")}, "<p>Name here :</p>", {"blank_after": True})[
        0
    ]
    bp2 = _run(
        "present",
        {"content": _arg(r"bound $x \le 5$ ok :")},
        "<p>bound x ≤ 5 ok :</p>",
        {"blank_after": True},
    )[0]
    rec("c08_blank_field_p_under_latex", bool(bp1 and bp2), f"under={bp1} latex={bp2}")

    # 9. exact_case on leaders & Greek sigma
    e1 = _run(
        "present", {"content": _arg("Line .... Regulation", exact_case=True)}, "<p>Line Regulation</p>"
    )[0]
    e2 = _run("present", {"content": _arg("λόγοσ here", exact_case=True)}, "<p>λόγος here</p>")[0]
    rec("c09_exact_case_leaders_sigma", bool(e1 and e2), f"leader={e1} sigma={e2}")

    # 10. format arabic_yeh_kaf, digit-space, struck-edge, gold LaTeX
    f1 = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg("كيف كتاب"), "after": _arg(" omega")},
        "<p>alpha <b>کیف کتاب</b> omega</p>",
        {"marks": ["bold"]},
    )[0]
    f2 = _run(
        "format",
        {"before": _arg("code 10 20 ok "), "span": _arg("Target"), "after": _arg(" omega")},
        "<p>code 1020 ok <b>Target</b> omega</p>",
        {"marks": ["bold"]},
    )[0]
    f3 = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg("Smith and Jones"), "after": _arg(" omega")},
        "<p>alpha <b>Smith and Jones <s>extra</s></b> omega</p>",
        {"marks": ["bold"]},
    )[0]
    f4 = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg(r"bound $x \le 5$ ok"), "after": _arg(" omega")},
        "<p>alpha <b>bound x ≤ 5 ok</b> omega</p>",
        {"marks": ["bold"]},
    )[0]
    rec(
        "c10_format_edges",
        bool(f1 and (f2 is False) and f3 and f4),
        f"ar={f1} digsp={f2} struck={f3} ltx={f4}",
    )

    # 11. verbatim glued fraction asymmetry
    v11 = _run(
        "verbatim",
        {"start": _arg("ZZS"), "content": _arg("term a1/4 end"), "end": _arg("ZZE")},
        "<p>ZZS term a¹/₄ end ZZE</p>",
    )[0]
    rec("c11_verbatim_glued_frac", bool(v11), f"got={v11}")

    # 12. Words vs Cased monotonicity inversion on fraction + mark
    pw = _run("present", {"content": _arg("add 1/2 cup")}, "<p>add ½<sup>1</sup> cup</p>")[0]
    pc = _run("present", {"content": _arg("add 1/2 cup", exact_case=True)}, "<p>add ½<sup>1</sup> cup</p>")[0]
    rec("c12_words_cased_frac_mark", not (pw is False and pc is True), f"words={pw} cased={pc}")

    # 13. present.latex P9 edge-boundary bypasses (should FAIL)
    l1 = _run("present", {"content": {"latex": "x=1"}}, "<p>$2x=1$</p>")[0]
    l2 = _run("present", {"content": {"latex": "a=b"}}, "<p>$a=bc$</p>")[0]
    l3 = _run("present", {"content": {"latex": "x=1"}}, r"<p>$\sin x=1$</p>")[0]
    l4 = _run("present", {"content": {"latex": "a=b"}}, "<p>$a=b!$</p>")[0]
    rec("c13_latex_p9_implicit_mul", not any((l1, l2, l3, l4)), f"2x={l1} bc={l2} sin={l3} fact={l4}")

    # 14. figure_text <img alt> latex ½, √2, overlay-struck number
    fa1 = _run("figure_text", {"content": {"latex": r"\frac{1}{2}"}}, '<figure><img alt="½"></figure>')[0]
    fa2 = _run("figure_text", {"content": {"latex": r"\sqrt{2}"}}, '<figure><img alt="√2"></figure>')[0]
    fa3 = _run(
        "figure_text", {"content": {"number": "1234"}}, '<figure><img alt="val 129\u033634 end"></figure>'
    )[0]
    rec("c14_figure_alt_latex_num", bool(fa1 and fa2 and fa3), f"half={fa1} sqrt={fa2} num={fa3}")

    # 15. repeat non-additivity on struck text
    rp2 = _run(
        "repeat", {"content": _arg("Ann Lee")}, "<p>Ann Lee</p><p><s>Ann Lee</s></p>", {"expected_count": 2}
    )[0]
    rec("c15_repeat_struck_additive", bool(rp2), f"cnt2={rp2}")

    # 17. row_groups 3-dot & unit-case (should FAIL)
    rg1 = _run(
        "table_cell",
        {"cell": _arg("999"), "row_groups": [_arg("Line ... Regulation")]},
        "<table><tr><td colspan=2>Line Regulation</td></tr><tr><td>R</td><td>999</td></tr></table>",
    )[0]
    rg2 = _run(
        "table_cell",
        {"cell": _arg("999"), "row_groups": [_arg("775 nm wave")]},
        "<table><tr><td colspan=2>775 NM wave</td></tr><tr><td>R</td><td>999</td></tr></table>",
    )[0]
    rec("c17_row_groups_3dot_unit", (rg1 is False and rg2 is False), f"3dot={rg1} unit={rg2}")

    # 18. no_excess_repeats struck/mark inside 2nd copy (should FAIL = caught)
    w16 = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi"
    ne1 = _run(
        "no_excess_repeats",
        {"content": _arg(f"{w16} end")},
        f"<p>{w16}</p><p>alpha beta <s>junk</s> gamma delta epsilon zeta "
        f"eta theta iota kappa lambda mu nu xi omicron pi</p>",
    )[0]
    ne2 = _run(
        "no_excess_repeats",
        {"content": _arg(f"{w16} end")},
        f"<p>{w16}</p><p>alpha beta<sup>1</sup> gamma delta epsilon zeta "
        f"eta theta iota kappa lambda mu nu xi omicron pi</p>",
    )[0]
    rec("c18_no_excess_struck_mark", (ne1 is False and ne2 is False), f"struck={ne1} mark={ne2}")

    # 19. table_cell empty vs blank_field on dagger
    tce = _run(
        "table_cell",
        {"cell": _arg("RowA"), "right": {"empty": True}},
        "<table><tr><td>RowA</td><td>†</td></tr></table>",
    )[0]
    bfe = _run(
        "present",
        {"content": _arg("RowA :")},
        "<table><tr><td>RowA :</td><td>†</td></tr></table>",
        {"blank_after": True},
    )[0]
    rec("c19_tc_empty_vs_bf_dagger", tce == bfe, f"tc_empty={tce} bf_td={bfe}")

    # 20. exact_case on ligature / sigma all-caps
    ec1 = _run("present", {"content": _arg("OﬃCE work", exact_case=True)}, "<p>OFFICE work</p>")[0]
    ec2 = _run("present", {"content": _arg("ΛΟΓΟς test", exact_case=True)}, "<p>ΛΟΓΟΣ test</p>")[0]
    rec("c20_exact_case_lig_sigma_caps", bool(ec1 and ec2), f"lig={ec1} sigma={ec2}")

    # 21. P5 violation: leader4 + struck
    ls = _run(
        "present", {"content": _arg("start a .... b mid and end")}, "<p>start a b mid <s>old</s> and end</p>"
    )[0]
    rec("c21_p5_leader4_plus_struck", bool(ls), f"got={ls}")

    # 22. Two-sided leaders
    l2s = _run(
        "present", {"content": _arg("start a .... b mid c d end")}, "<p>start a b mid c .... d end</p>"
    )[0]
    rec("c22_two_sided_leaders", bool(l2s), f"got={l2s}")

    # 23. tc_headings Greek uppercase Kappa U+039A -> K (should FAIL)
    gk = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg("word Κabc end")]},
        "<table><tr><th>word Kabc end</th></tr><tr><td>999</td></tr></table>",
    )[0]
    rec("c23_tc_headings_greek_K", gk is False, f"got={gk}")

    # 24. U+FE58 small em dash in negative number
    fe = _run("present", {"content": _arg("temp -5 ok")}, "<p>temp ﹘5 ok</p>")[0]
    rec("c24_ufe58_neg_num", bool(fe), f"got={fe}")

    # 26. P5 violation: inline math + struck
    ms = _run("present", {"content": _arg("add 1/2 cup")}, r"<p>add <s>old</s> $\frac{1}{2}$ cup</p>")[0]
    rec("c26_p5_inline_math_struck", bool(ms), f"got={ms}")

    # 27. CJK footnote mark <sup>1</sup>
    zh = _run("present", {"content": _arg("中文测试结果")}, "<p>中文<sup>1</sup>测试结果</p>")[0]
    rec("c27_cjk_sup1_mark", bool(zh), f"got={zh}")

    # 28. P5 violation: CJK middle-dot + <sup>1</sup>
    md = _run("present", {"content": _arg("A・B test")}, "<p>A·B<sup>1</sup> test</p>")[0]
    rec("c28_p5_cjk_middot_mark", bool(md), f"got={md}")

    # 29. P5 violation: footnote mark between number and unit
    nu = _run("present", {"content": _arg("50 µm size")}, "<p>50<sup>1</sup> μm size</p>")[0]
    rec("c29_p5_num_mark_unit", bool(nu), f"got={nu}")

    # 30. P5 violation: Malayalam chillu ZWJ + dagger
    ml = _run("present", {"content": _arg("മൺ വൻ")}, "<p>മണ്\u200d† വന്\u200d</p>")[0]
    rec("c30_p5_chillu_dagger", bool(ml), f"got={ml}")

    # 31. P5 violation: adjacent footnote marks <sup>1</sup>†
    am = _run("present", {"content": _arg("Smith and Jones")}, "<p>Smith<sup>1</sup>† and Jones</p>")[0]
    rec("c31_p5_adjacent_marks", bool(am), f"got={am}")

    # 32. Nested struck (<s> + U+0336) fork
    ns = _run("present", {"content": _arg("Ann Lee")}, "<p><s>Ann o\u0336l\u0336d\u0336 Lee</s></p>")[0]
    rec("c32_nested_struck_overlay", bool(ns), f"got={ns}")

    # 34. table_cells.without_struck <td style="line-through"> column-shift bug (should NOT match ColA or
    # left.end)
    page_shift = (
        '<table><tr><th>ColA</th><th>ColB</th></tr><tr><td style="text-decoration: '
        'line-through">old</td><td>999</td></tr></table>'
    )
    cs1 = _run("table_cell", {"cell": _arg("999"), "headings": [_arg("ColA")]}, page_shift)[0]
    cs2 = _run("table_cell", {"cell": _arg("999"), "left": {"end": True}}, page_shift)[0]
    rec("c34_without_struck_col_shift", (cs1 is False and cs2 is False), f"ColA={cs1} left_end={cs2}")

    # 35. table_cells.without_struck nested <span> / <s>
    n1 = _run(
        "table_cell",
        {"cell": _arg("Smith and Jones"), "left": _arg("L")},
        '<table><tr><td>L</td><td>Smith <span style="text-decoration: line-through"><span>old</span> '
        "junk</span> and Jones</td></tr></table>",
    )[0]
    n2 = _run(
        "table_cell",
        {"cell": _arg("Smith and Jones"), "left": _arg("L")},
        "<table><tr><td>L</td><td>Smith <s>a <s>b</s> c</s> and Jones</td></tr></table>",
    )[0]
    n3 = _run(
        "present",
        {"content": _arg("Name :")},
        '<p>Name : <span style="text-decoration: line-through"><span>old</span> junk</span></p>',
        {"blank_after": True},
    )[0]
    rec("c35_without_struck_nested", bool(n1 and n2 and n3), f"span={n1} s={n2} bf={n3}")

    # 36. verbatim uppercase <SUP>
    vs = _run(
        "verbatim",
        {"start": _arg("ZZS"), "content": _arg("val R² ok"), "end": _arg("ZZE")},
        "<p>ZZS val R<SUP>2</SUP> ok ZZE</p>",
    )[0]
    rec("c36_verbatim_upper_SUP", bool(vs), f"got={vs}")

    # 37. no_block_in_cell <br><span></span><br> (should FAIL)
    nb = _run("no_block_in_cell", {}, "<table><tr><td>a<br><span></span><br>b</td></tr></table>")[0]
    rec("c37_no_block_br_span_br", nb is False, f"got={nb}")

    # 38. Leading <sup>1</sup>
    ls1 = _run("present", {"content": _arg("Introduction")}, "<h1><sup>1</sup>Introduction</h1>")[0]
    rec("c38_leading_sup1", bool(ls1), f"got={ls1}")

    # 39 / 42. Fullwidth currency & slash
    fw1 = _run("present", {"content": _arg("paid ¥500 ok")}, "<p>paid ￥500 ok</p>")[0]
    fw2 = _run("present", {"content": _arg("paid $500 ok")}, "<p>paid ＄500 ok</p>")[0]
    fw3 = _run("present", {"content": _arg("add 1/2 cup")}, "<p>add 1／2 cup</p>")[0]
    rec("c42_fullwidth_currency_slash", bool(fw1 and fw2 and fw3), f"yen={fw1} usd={fw2} slash={fw3}")

    # 40. blank_field_td currency order/spacing
    bc1 = _run(
        "present",
        {"content": _arg("paid 677$ ok :")},
        "<table><tr><td>paid $677 ok :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    bc2 = _run(
        "present",
        {"content": _arg("bal -$50 ok :")},
        "<table><tr><td>bal $-50 ok :</td><td></td></tr></table>",
        {"blank_after": True},
    )[0]
    rec("c40_blank_field_td_currency", bool(bc1 and bc2), f"order={bc1} neg={bc2}")

    return {k: {"ok": ok, "detail": detail} for k, (ok, detail) in checks.items()}


# --------------------------------------------------------------------------- Pair tables


PAIRS_A: list[tuple[str, str, str, str, bool]] = [
    ("case", "allcaps_word_vs_lower", "in US law", "in us law", True),
    ("case", "allcaps_word_vs_title", "in US law", "in Us law", True),
    ("case", "allcaps_multiword_partial", "UNITED STATES court", "United STATES court", True),
    ("case", "allcaps_whole_span", "TOTAL REVENUE", "total revenue", True),
    ("case", "allcaps_with_digits", "ISO9001 standard", "iso9001 standard", True),
    ("case", "allcaps_hyphenated", "NON-PROFIT group", "non-profit group", True),
    ("case", "allcaps_2letter_roman", "Part IV results", "Part iv results", True),
    ("case", "mixed_case_normal", "Related Work", "related work", True),
    ("case", "german_eszett", "Straße name", "STRASSE name", True),
    ("case", "cyrillic_allcaps", "ГОСТ стандарт", "гост стандарт", True),
    ("case", "greek_allcaps", "ΑΛΦΑ test", "αλφα test", True),
    ("case", "accented_allcaps", "CAFÉ menu", "café menu", True),
    ("case", "unit_nm_vs_NM", "775 nm wave", "775 NM wave", True),
    ("case", "unit_nM_vs_nm", "775 nM conc", "775 nm conc", True),
    ("case", "unit_mW_vs_MW", "50 mW power", "50 MW power", True),
    ("turkish", "dotted_I_upper_lower", "İSTANBUL city", "istanbul city", True),
    ("turkish", "dotted_I_vs_ASCII_I", "İSTANBUL city", "ISTANBUL city", True),
    ("turkish", "dotless_i_vs_i", "sıcak hava", "sicak hava", True),
    ("turkish", "dotless_i_upper", "IŞIK test", "işık test", True),
    ("turkish", "combining_dot_I", "I\u0307stanbul city", "İstanbul city", True),
    ("sigma", "final_vs_medial_sigma", "λόγοσ here", "λόγος here", True),
    ("sigma", "medial_inside_word", "κόσμος world", "κόςμος world", True),
    ("joiners", "zwnj_latin", "Total\u200cdue now", "Totaldue now", True),
    ("joiners", "zwnj_latin_space", "Total\u200cdue now", "Total due now", True),
    ("joiners", "zwj_latin", "Total\u200ddue now", "Totaldue now", True),
    ("joiners", "zwsp_latin", "Total\u200bdue now", "Totaldue now", True),
    ("joiners", "soft_hyphen", "Intro\u00adduction", "Introduction", True),
    ("joiners", "variation_selector", "Total\ufe0f due now", "Total due now", True),
    ("joiners", "persian_zwnj", "می\u200cخواهم test", "میخواهم test", True),
    ("joiners", "chillu_zwj", "മൺ വൻ", "മണ്\u200d വന്\u200d", True),
    ("joiners", "hi_zwnj_ksha", "शब्द क्\u200cष अंत", "शब्द क्ष अंत", True),
    ("joiners", "hi_zwj_ksha", "शब्द क्\u200dष अंत", "शब्द क्ष अंत", True),
    ("leaders", "4_dots_interior", "Line .... Regulation", "Line Regulation", True),
    ("leaders", "3_dots_interior", "Line ... Regulation", "Line Regulation", True),
    ("leaders", "ellipsis_plus_dot", "Line …. Regulation", "Line Regulation", True),
    ("leaders", "ellipsis_alone", "Line … Regulation", "Line Regulation", True),
    ("leaders", "4_dashes_interior", "Line ---- Regulation", "Line Regulation", True),
    ("leaders", "3_dashes_interior", "Line --- Regulation", "Line Regulation", True),
    ("leaders", "4_middots_interior", "Line ···· Regulation", "Line Regulation", True),
    ("leaders", "3_middots_interior", "Line ··· Regulation", "Line Regulation", True),
    ("leaders", "4_ideographic_stops", "Line 。。。。 Regulation", "Line Regulation", True),
    ("leaders", "3_ideographic_stops", "Line 。。。 Regulation", "Line Regulation", True),
    ("leaders", "4_underscores", "Name ____ here", "Name here", True),
    ("leaders", "4_equals", "Name ==== here", "Name here", True),
    ("leaders", "4_asterisks", "Name **** here", "Name here", True),
    ("combs", "pipe_comb_digits", "code 1234 end", "code |1|2|3|4| end", True),
    ("combs", "pipe_comb_alnum", "code 185A end", "code |1|8|5|A| end", True),
    ("combs", "pipe_comb_letters", "code ABCD end", "code |A|B|C|D| end", True),
    ("combs", "unbordered_pipe_3", "code 123 end", "code 1|2|3 end", True),
    ("combs", "unbordered_pipe_letters", "code ABC end", "code A|B|C end", True),
    ("combs", "bracket_comb", "code 1234 end", "code [1][2][3][4] end", True),
    ("combs", "pipe_comb_markup", "code 1234 end", "code |<b>1</b>|2|3|4| end", False),
    ("struck", "s_tag_short", "Smith and Jones", "Smith <s>old</s> and Jones", False),
    ("struck", "del_tag_short", "Smith and Jones", "Smith <del>old</del> and Jones", False),
    (
        "struck",
        "css_linethrough_short",
        "Smith and Jones",
        'Smith <span style="text-decoration: line-through">old</span> and Jones',
        False,
    ),
    (
        "struck",
        "s_tag_long_5words",
        "Smith and Jones",
        "Smith <s>one two three four five</s> and Jones",
        False,
    ),
    ("struck", "overlay_u0336", "Smith and Jones", "Smith o\u0336l\u0336d\u0336 and Jones", True),
    ("struck", "entire_claim_struck", "Ann Lee", "<s>Ann Lee</s>", False),
    ("marks", "sup_digit_mid", "Smith and Jones", "Smith<sup>1</sup> and Jones", False),
    ("marks", "sup_3digits", "Smith and Jones", "Smith<sup>123</sup> and Jones", False),
    ("marks", "sup_star", "Smith and Jones", "Smith<sup>*</sup> and Jones", False),
    ("marks", "sup_dagger", "Smith and Jones", "Smith<sup>†</sup> and Jones", False),
    ("marks", "sup_hash", "Smith and Jones", "Smith<sup>#</sup> and Jones", False),
    ("marks", "bracket_1_mid", "Smith and Jones", "Smith [1] and Jones", True),
    ("marks", "unicode_sup1_mid", "Smith and Jones", "Smith¹ and Jones", True),
    ("marks", "unicode_dagger_mid", "Total revenue", "Total† revenue", True),
    ("carets", "caret_vs_sup_tag", "value 10^2 here", "value 10<sup>2</sup> here", False),
    ("carets", "caret_vs_unicode_sup", "value 10^2 here", "value 10² here", True),
    ("carets", "braced_caret_neg", "rate kg^{-1} s", "rate kg<sup>-1</sup> s", False),
    ("carets", "caret_bold_exp", "value x^2 here", "value x^<b>2</b> here", False),
    ("carets", "subscript_vs_unicode", "water H_2O here", "water H₂O here", True),
    ("carets", "x_caret_2_vs_math", "value x^2 here", "value $x^2$ here", True),
    ("fractions", "half_glyph_vs_slash", "add 1/2 cup", "add ½ cup", True),
    ("fractions", "quarter_glyph_vs_slash", "add 1/4 cup", "add ¼ cup", True),
    ("fractions", "sup_sub_slash_vs_slash", "add 1/4 cup", "add <sup>1</sup>/<sub>4</sub> cup", False),
    ("fractions", "unicode_sup_sub_vs_slash", "add 1/4 cup", "add ¹/₄ cup", True),
    ("fractions", "latex_frac_vs_slash", "add 1/2 cup", r"add $\frac{1}{2}$ cup", True),
    ("fractions", "date_not_fraction", "on 1/4/2024 ok", "on ¼/2024 ok", True),
    ("fractions", "glued_letter_frac", "term a¹/₄ end", "term a1/4 end", True),
    ("numbers", "comma_vs_plain", "cost 1,240 end", "cost 1240 end", True),
    ("numbers", "us_vs_eu_decimal", "total 1,234.56 ok", "total 1.234,56 ok", True),
    ("numbers", "space_vs_nnbsp_num", "total 1 234,56 ok", "total 1\u202f234,56 ok", True),
    ("numbers", "minus_sign_vs_hyphen", "temp -5 C", "temp \u22125 C", True),
    ("numbers", "endash_neg", "temp -5 C", "temp –5 C", True),
    ("numbers", "currency_dollar", "paid 677 USD", "paid $677 USD", True),
    ("numbers", "dollar_after_vs_before", "paid $677 ok", "paid 677$ ok", True),
    ("numbers", "neg_dollar_order", "bal -$50 ok", "bal $-50 ok", True),
    ("numbers", "cjk_dot_between_digits", "val 12.34 ok", "val 12。34 ok", True),
    ("numbers", "cjk_comma_between_digits", "val 1,234 ok", "val 1、234 ok", True),
    ("numbers", "enclosed_numeral", "step ① done", "step 1 done", True),
    ("numbers", "arabic_indic_digits", "count ١٢٣ ok", "count 123 ok", True),
    ("numbers", "fullwidth_digits", "count １２３ ok", "count 123 ok", True),
    ("scripts", "greek_kappa_in_latin", "word κappa end", "word kappa end", True),
    ("scripts", "greek_upper_K_in_latin", "word Kabc end", "word Κabc end", True),
    ("scripts", "cyrillic_a_in_latin", "word \u0430bc end", "word abc end", True),
    ("scripts", "arabic_yeh_kaf", "كيف كتاب", "کیف کتاب", True),
    ("scripts", "hebrew_gershayim", "צה״ל test", 'צה"ל test', True),
    ("scripts", "nfc_vs_nfd", "café menu", "cafe\u0301 menu", True),
    ("ligatures", "fi_ligature", "the ﬁle name", "the file name", True),
    ("ligatures", "tm_glyph", "Brand™ name", "BrandTM name", True),
    ("ligatures", "fullwidth_latin", "code ＡＢＣ end", "code ABC end", True),
    ("spacing", "nbsp", "hello\u00a0world", "hello world", True),
    ("spacing", "br_for_space", "hello world", "hello<br>world", False),
    ("spacing", "hyphen_space_wrap", "Introduction to methods", "Introduc- tion to methods", True),
    ("spacing", "dropped_space_digits", "code 10 20 ok", "code 1020 ok", True),
    ("cjk_punct", "ideographic_stop_letters", "end a。b ok", "end a.b ok", True),
    ("cjk_punct", "cjk_middle_dot", "A・B test", "A·B test", True),
    ("cjk_punct", "fw_yen", "paid ¥500 ok", "paid ￥500 ok", True),
    ("cjk_punct", "fw_dollar", "paid $500 ok", "paid ＄500 ok", True),
    ("cjk_punct", "fw_slash", "add 1/2 cup", "add 1／2 cup", True),
    ("dashes", "en_dash_vs_hyphen", "pages 10–20 ok", "pages 10-20 ok", True),
    ("dashes", "small_em_dash_neg", "temp -5 ok", "temp ﹘5 ok", True),
    ("math_text", "inline_math_le", "bound x ≤ 5 ok", r"bound $x \le 5$ ok", True),
    ("math_text", "inline_math_alpha", "angle α = 2 ok", r"angle $\alpha = 2$ ok", True),
]


def run_core_matrix(pairs: list[tuple[str, str, str, str, bool]]) -> tuple[int, dict[str, dict[str, Any]]]:
    """Run all pairs through evaluate_all_types (self-consistency, cross-type, directional)."""
    flags: dict[str, dict[str, Any]] = {}
    evals = 0
    seen_self: set[str] = set()

    for fam, name, a, b, sym in pairs:
        for s in (a, b):
            if _has_html(s) or s in seen_self:
                continue
            seen_self.add(s)
            res = evaluate_all_types(s, s)
            evals += len(res)
            fails = sorted(k for k, v in res.items() if v[0] is False)
            if fails:
                flags[f"self:{fam}/{name}:{s}"] = {"s": s, "fails": fails}
            for k, (ok, why) in res.items():
                if ok is None and why.startswith("CRASH"):
                    flags[f"crash:self:{fam}/{name}:{k}"] = {"s": s, "err": why}

        r_ab = evaluate_all_types(a, b)
        evals += len(r_ab)
        p_ab = r_ab["present"][0]
        diffs_ab = {
            k: v[0]
            for k, v in r_ab.items()
            if k != "present" and k != "no_invented" and v[0] is not None and v[0] != p_ab
        }
        if diffs_ab:
            flags[f"cross:{fam}/{name}:a->b"] = {"gold": a, "out": b, "present": p_ab, "diffs": diffs_ab}

        if sym and not _has_html(a) and not _has_html(b):
            r_ba = evaluate_all_types(b, a)
            evals += len(r_ba)
            p_ba = r_ba["present"][0]
            diffs_ba = {
                k: v[0]
                for k, v in r_ba.items()
                if k != "present" and k != "no_invented" and v[0] is not None and v[0] != p_ba
            }
            if diffs_ba:
                flags[f"cross:{fam}/{name}:b->a"] = {"gold": b, "out": a, "present": p_ba, "diffs": diffs_ba}
            asym = {
                k: [r_ab[k][0], r_ba[k][0]]
                for k in r_ab
                if k != "no_invented"
                and r_ab[k][0] is not None
                and r_ba.get(k, (None,))[0] is not None
                and r_ab[k][0] != r_ba[k][0]
            }
            if asym:
                flags[f"asym:{fam}/{name}"] = {"a": a, "b": b, "asym": asym}

    return evals, flags


def run_compositionality_and_monotonicity() -> tuple[int, dict[str, dict[str, Any]]]:
    """Waves 5-7: budget monotonicity, point monotonicity, compositionality, and P5 mutations."""
    flags: dict[str, dict[str, Any]] = {}
    evals = 0

    # 1. Compositionality (Wave 6)
    atoms = [
        ("leader4_g", "a .... b", "a b"),
        ("leader4_o", "a b", "a .... b"),
        ("leader4_dash_g", "a ---- b", "a b"),
        ("struck_s_o", "and", "<s>old</s> and"),
        ("struck_css_o", "and", '<span style="text-decoration: line-through">old</span> and'),
        ("struck_u0336_o", "and", "o\u0336l\u0336d\u0336 and"),
        ("comb_pipe_o", "1234", "|1|2|3|4|"),
        ("mark_sup_o", "item", "item<sup>1</sup>"),
        ("frac_half_o", "1/2", "½"),
        ("inline_math_o", "1/2", r"$\frac{1}{2}$"),
    ]
    for (n1, g1, o1), (n2, g2, o2) in itertools.permutations(atoms, 2):
        g = f"start {g1} mid {g2} end"
        o = f"start {o1} mid {o2} end"
        p = _run("present", {"content": _arg(g)}, f"<p>{o}</p>")[0]
        evals += 1
        if not p:
            tc = _run(
                "table_cell",
                {"cell": _arg(g), "left": _arg("L")},
                f"<table><tr><td>L</td><td>{o}</td></tr></table>",
            )[0]
            evals += 1
            flags[f"comp:{n1}+{n2}"] = {"gold": g, "out": o, "present": p, "tc_cell": tc}

    # 2. Glued combinations (Words vs Cased + budget monotonicity)
    glued_left = [
        ("frac", "1/2", "½"),
        ("caret", "10^2", "10²"),
        ("comb", "1234", "|1|2|3|4|"),
        ("unit", "50 µm", "50 μm"),
    ]
    glued_right = [
        ("sup1", "", "<sup>1</sup>"),
        ("brk1", "", "[1]"),
        ("dag", "", "†"),
        ("struck", "", "<s>x</s>"),
    ]
    for (n1, g1, o1), (n2, g2, o2) in itertools.product(glued_left, glued_right):
        g, o = f"start {g1}{g2} end", f"start {o1}{o2} end"
        r = eval_fast(g, o)
        evals += len(r)
        if r["present"] is True and r["present_k1"] is False:
            flags[f"mono_budget:{n1}@{n2}"] = {"gold": g, "out": o}
        if r["present"] is False and r["present_exact"] is True:
            flags[f"mono_point:{n1}@{n2}"] = {"gold": g, "out": o}

    return evals, flags


def git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser(description="OPB scorer cross-type & regression sweep")
    ap.add_argument("--out", type=Path, help="Write JSON report to this path")
    ap.add_argument("--compare", type=Path, help="Compare against a baseline JSON report")
    ap.add_argument(
        "--fast", action="store_true", help="Run only the 42-cluster checklist + compositionality (<5s)"
    )
    args = ap.parse_args()

    t0 = time.time()
    head = git_head()
    known = check_known_42()
    evals = len(known) * 2
    flags: dict[str, dict[str, Any]] = {}

    e_comp, f_comp = run_compositionality_and_monotonicity()
    evals += e_comp
    flags.update(f_comp)

    if not args.fast:
        e_mat, f_mat = run_core_matrix(PAIRS_A)
        evals += e_mat
        flags.update(f_mat)

    elapsed = round(time.time() - t0, 2)
    report = {
        "head": head,
        "elapsed_s": elapsed,
        "fast": args.fast,
        "evals": evals,
        "known_42": known,
        "known_fixed": sum(1 for v in known.values() if v["ok"]),
        "known_open": sum(1 for v in known.values() if not v["ok"]),
        "flag_count": len(flags),
        "flags": flags,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False))

    print(
        f"OPB sweep @ {head} | {elapsed:.2f}s | evals={evals} | checklist: "
        f"{report['known_fixed']} fixed / {report['known_open']} open | matrix "
        f"flags={len(flags)}"
    )

    if args.compare:
        base = json.loads(args.compare.read_text())
        base_known = base.get("known_42", {})
        newly_fixed = [k for k, v in known.items() if v["ok"] and not base_known.get(k, {}).get("ok", True)]
        regressed = [k for k, v in known.items() if not v["ok"] and base_known.get(k, {}).get("ok", False)]
        base_flags = set(base.get("flags", {}))
        cur_flags = set(flags)
        gone_flags = sorted(base_flags - cur_flags)
        new_flags = sorted(cur_flags - base_flags)

        print(f"\n=== DIFF vs {base.get('head', '?')} ===")
        print(f"Checklist newly FIXED ({len(newly_fixed)}): {newly_fixed}")
        print(f"Checklist REGRESSED   ({len(regressed)}): {regressed}")
        print(f"Matrix flags RESOLVED ({len(gone_flags)})")
        print(f"Matrix flags NEW      ({len(new_flags)}):")
        for k in new_flags[:30]:
            print(f"  + {k}: {flags[k]}")
    else:
        print("\n=== CHECKLIST STATUS ===")
        for k, v in known.items():
            mark = "PASS" if v["ok"] else "OPEN"
            print(f"  [{mark}] {k:34s} {v['detail']}")


if __name__ == "__main__":
    main()
