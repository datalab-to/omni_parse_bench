"""The test types a text page is graded by, run on one (gold, page text) pair: from the sweep so
the identity and container relations (test_identity_container.py) run the same 31 harnesses the
sweep ran."""

import html as _html

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, tests as _tests


EXACT = False  # the nesting law (test_nesting.py) runs every harness with exact_case on the gold's text args


def _parse(kind: str, args: dict, settings: dict | None = None):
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


def _arg(s: str, exact_case: bool = False) -> dict:
    d: dict = {"text": s, "max_diffs": 0}
    if exact_case:
        d["exact_case"] = True
    return d


def _run(kind: str, args: dict, page: str, settings: dict | None = None) -> tuple[bool | None, str]:
    try:
        params = _parse(kind, args, settings)
    except ValueError as e:
        return None, f"PARSE_ERR: {e}"
    try:
        ok, why = runners.run(kind, params, views.html(page))
        return ok, why
    except Exception as e:
        return None, f"CRASH: {type(e).__name__}: {e}"


def has_html_tags(s: str) -> bool:
    return "<" in s and ">" in s


def evaluate_all_types(gold: str, out: str) -> dict[str, tuple[bool | None, str]]:
    res: dict[str, tuple[bool | None, str]] = {}

    # 1. present (Words)
    res["present"] = _run("present", {"content": _arg(gold, EXACT)}, f"<p>{out}</p>")
    # 2. present (Cased / exact_case)
    res["present_exact"] = _run("present", {"content": _arg(gold, exact_case=True)}, f"<p>{out}</p>")
    # 3. absent (inverted: False means "found", True means "not found")
    ok_abs, why_abs = _run("absent", {"content": _arg(gold, EXACT)}, f"<p>{out}</p>")
    res["absent_found"] = (None if ok_abs is None else (not ok_abs), why_abs)

    # 4. order (before & after)
    res["order_before"] = _run(
        "order",
        {"before": _arg(gold, EXACT), "after": _arg("ZZAFTER")},
        f"<p>{out}</p><p>ZZAFTER</p>",
    )
    res["order_after"] = _run(
        "order",
        {"before": _arg("ZZBEFORE"), "after": _arg(gold, EXACT)},
        f"<p>ZZBEFORE</p><p>{out}</p>",
    )

    # 5. repeat (1 and 2)
    res["repeat_1"] = _run("repeat", {"content": _arg(gold, EXACT)}, f"<p>{out}</p>", {"expected_count": 1})
    res["repeat_2"] = _run(
        "repeat", {"content": _arg(gold, EXACT)}, f"<p>{out}</p><p>{out}</p>", {"expected_count": 2}
    )

    # 6. table_cell: cell + all locator roles
    res["tc_cell"] = _run(
        "table_cell",
        {"cell": _arg(gold, EXACT), "left": _arg("RowLabel")},
        f"<table><tr><td>RowLabel</td><td>{out}</td></tr></table>",
    )
    res["tc_headings"] = _run(
        "table_cell",
        {"cell": _arg("999"), "headings": [_arg(gold, EXACT)]},
        f"<table><tr><th>{out}</th></tr><tr><td>999</td></tr></table>",
    )
    res["tc_section"] = _run(
        "table_cell",
        {"cell": _arg("999"), "section": _arg(gold, EXACT)},
        f"<table><tr><td colspan=2>{out}</td></tr><tr><td>999</td><td>2</td></tr></table>",
    )
    res["tc_top_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "top_heading": _arg(gold, EXACT)},
        f"<table><tr><th>{out}</th></tr><tr><td>999</td></tr></table>",
    )
    res["tc_left_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "left_heading": _arg(gold, EXACT)},
        f"<table><tr><th>{out}</th><td>999</td></tr></table>",
    )
    res["tc_right_heading"] = _run(
        "table_cell",
        {"cell": _arg("999"), "right_heading": _arg(gold, EXACT)},
        f"<table><tr><td>999</td><th>{out}</th></tr></table>",
    )
    res["tc_left"] = _run(
        "table_cell",
        {"cell": _arg("999"), "left": _arg(gold, EXACT)},
        f"<table><tr><td>{out}</td><td>999</td></tr></table>",
    )
    res["tc_right"] = _run(
        "table_cell",
        {"cell": _arg("999"), "right": _arg(gold, EXACT)},
        f"<table><tr><td>999</td><td>{out}</td></tr></table>",
    )
    res["tc_up"] = _run(
        "table_cell",
        {"cell": _arg("999"), "up": _arg(gold, EXACT)},
        f"<table><tr><td>{out}</td></tr><tr><td>999</td></tr></table>",
    )
    res["tc_down"] = _run(
        "table_cell",
        {"cell": _arg("999"), "down": _arg(gold, EXACT)},
        f"<table><tr><td>999</td></tr><tr><td>{out}</td></tr></table>",
    )

    # 7. verbatim: content & start anchor
    res["verbatim_content"] = _run(
        "verbatim",
        {"start": _arg("ZZSTART"), "content": _arg(gold, EXACT), "end": _arg("ZZEND")},
        f"<p>ZZSTART {out} ZZEND</p>",
    )
    res["verbatim_start"] = _run(
        "verbatim",
        {"start": _arg(gold, EXACT), "content": _arg("BODYTEXT"), "end": _arg("ZZEND")},
        f"<p>{out} BODYTEXT ZZEND</p>",
    )

    # 8. format: span (bold), before locator, after locator, format.absent
    res["format_span"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg(gold, EXACT), "after": _arg(" omega")},
        f"<p>alpha <b>{out}</b> omega</p>",
        {"marks": ["bold"]},
    )
    res["format_before"] = _run(
        "format",
        {"before": _arg(gold + " ", EXACT), "span": _arg("TargetWord"), "after": _arg(" omega")},
        f"<p>{out} <b>TargetWord</b> omega</p>",
        {"marks": ["bold"]},
    )
    res["format_after"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg("TargetWord"), "after": _arg(" " + gold, EXACT)},
        f"<p>alpha <b>TargetWord</b> {out}</p>",
        {"marks": ["bold"]},
    )
    res["format_absent"] = _run(
        "format",
        {"before": _arg("alpha "), "span": _arg(gold, EXACT), "after": _arg(" omega")},
        f"<p>alpha <b>{out}</b> omega</p>",
        {"absent": ["italic"]},
    )

    # 9. heading_levels
    res["heading_levels"] = _run(
        "heading_levels",
        {"headings": [_arg(gold, EXACT), _arg("Second heading")]},
        f"<h1>{out}</h1><h2>Second heading</h2>",
        {"depths": [0, 1]},
    )

    # 10. list_markers (ol and written)
    res["list_ol"] = _run(
        "list_markers",
        {"items": [_arg(gold, EXACT), _arg("second item")]},
        f"<ol><li>{out}</li><li>second item</li></ol>",
    )
    res["list_written"] = _run(
        "list_markers",
        {"items": [_arg(gold, EXACT), _arg("second item")]},
        f"<p>1. {out}</p><p>2. second item</p>",
    )

    # 11. blank_field (p and td)
    res["blank_field_p"] = _run(
        "present",
        {"content": _arg(gold + " :", EXACT)},
        f"<p>{out} :</p>",
        {"blank_after": True},
    )
    res["blank_field_td"] = _run(
        "present",
        {"content": _arg(gold + " :", EXACT)},
        f"<table><tr><td>{out} :</td><td></td></tr></table>",
        {"blank_after": True},
    )

    # 12. figure_text (figcaption and alt)
    res["figure_caption"] = _run(
        "figure_text",
        {"content": _arg(gold, EXACT)},
        f"<figure><figcaption>{out}</figcaption></figure>",
    )
    if not has_html_tags(out):
        alt_val = _html.escape(out, quote=True)
        res["figure_alt"] = _run(
            "figure_text",
            {"content": _arg(gold, EXACT)},
            f'<figure><img alt="{alt_val}"></figure>',
        )

    # 13. no_invented_text (repeated to >= 50 letters)
    rep = max(1, (60 // max(1, len(gold))) + 2)
    long_g = " . ".join([gold] * rep)
    long_o = " . ".join([out] * rep)
    res["no_invented"] = _run(
        "no_invented_text",
        {"content": {"text": long_g, "max_diffs": 0}, "extra": []},
        f"<p>{long_o}</p>",
    )

    return res


# (family, name, a, b, symmetric)
# If symmetric=True, we test BOTH (a, b) and (b, a) AND check directional symmetry.
# If symmetric=False (e.g. b has HTML tags), we test (a, b) only.
