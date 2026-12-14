"""Invariance matrix 3 (M920-M921): text-reading type x container parity.

Every test calls the scorer through its real entry point (`UnitTests.score -> compare.score -> runners.run`).
Containers covered (11):
  p, td, li, h1, h2, h3, sub, sup, figcaption, blockquote, markdown page (`markdown.to_html`).

For every text-reading type (`present` Text/Number/Cased, `order`, `repeat`, `verbatim`,
`blank_field`, `format`,
`table_cell`, `heading_levels`, `list_markers`), the same claim in the same text must give the
verdict the docs
specify for that container — equal to `<p>` unless a doc line explicitly states otherwise (cited in
each relation).
"""

from typing import Any

import pytest

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import markdown
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.scorers.unit_tests.unit_tests import UnitTests

_SCORER = UnitTests()


def _score(test_type: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None) -> bool:
    """Run one test through the real entry point: UnitTests.score -> compare.score -> runners.run."""
    doc = {
        "tests": [
            {
                "id": "m_cont",
                "test_type": test_type,
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": args,
                "settings": settings or {},
            }
        ],
    }
    parsed = _tests.parse("cont_page", doc)
    result = _SCORER.score({"html": page}, parsed)
    assert result.result["scorer_errors"] == 0, result.details
    return result.details[0]["result"] == "pass"


CONTAINERS = ("p", "td", "li", "h1", "h2", "h3", "sub", "sup", "figcaption", "blockquote", "markdown")


def _wrap_one(container: str, body_html: str, body_md: str | None = None) -> str:
    """Place a single text fragment inside `container`."""
    if container == "p":
        return f"<p>{body_html}</p>"
    if container == "td":
        return f"<table><tr><td>{body_html}</td></tr></table>"
    if container == "li":
        return f"<ul><li>{body_html}</li></ul>"
    if container in ("h1", "h2", "h3"):
        return f"<{container}>{body_html}</{container}>"
    if container in ("sub", "sup"):
        return f"<p><{container}>{body_html}</{container}></p>"
    if container == "figcaption":
        return f"<figure><figcaption>{body_html}</figcaption></figure>"
    if container == "blockquote":
        return f"<blockquote><p>{body_html}</p></blockquote>"
    if container == "markdown":
        return markdown.to_html(body_html if body_md is None else body_md)
    raise ValueError(container)


def _wrap_two(container: str, first: str, second: str) -> str:
    """Place two separate blocks inside `container` (for blank_field label+stop and list_markers lines)."""
    if container == "p":
        return f"<p>{first}</p><p>{second}</p>"
    if container == "td":
        return f"<table><tr><td>{first}</td><td>{second}</td></tr></table>"
    if container == "li":
        return f"<ul><li>{first}</li><li>{second}</li></ul>"
    if container in ("h1", "h2", "h3"):
        return f"<{container}>{first}</{container}><{container}>{second}</{container}>"
    if container in ("sub", "sup"):
        return f"<p><{container}>{first}</{container}></p><p><{container}>{second}</{container}></p>"
    if container == "figcaption":
        return (
            f"<figure><figcaption>{first}</figcaption></figure><figure><figcaption>{second}</figcaption>"
            f"</figure>"
        )
    if container == "blockquote":
        return f"<blockquote><p>{first}</p></blockquote><blockquote><p>{second}</p></blockquote>"
    if container == "markdown":
        return markdown.to_html(f"{first}\n\n{second}")
    raise ValueError(container)


# --------------------------------------------------------------------------- M920: container-free text types

# Each entry: (label, test_type, args, settings, mode, pass_body, pass_md, fail_body, fail_md)
# mode == "one" uses _wrap_one; mode == "two" uses _wrap_two((first, second)).
CONTAINER_FREE_SPECS: list[tuple[str, str, dict[str, Any], dict[str, Any], str, Any, Any, Any, Any]] = [
    (
        "present_text",
        "present",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0}},
        {},
        "one",
        "REVENUE 1,240",
        None,
        "Revenue 1,241",
        None,
    ),
    (
        "present_number",
        "present",
        {"content": {"number": "1,240.50"}},
        {},
        "one",
        "1,240.50",
        None,
        "1,240.51",
        None,
    ),
    (
        "present_cased",
        "present",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0, "exact_case": True}},
        {},
        "one",
        "Revenue 1,240",
        None,
        "REVENUE 1,240",
        None,
    ),
    (
        "order",
        "order",
        {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Zebra", "max_diffs": 0}},
        {},
        "one",
        "Alpha then Zebra",
        None,
        "Zebra then Alpha",
        None,
    ),
    (
        "repeat",
        "repeat",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0}},
        {"expected_count": 1},
        "one",
        "Revenue 1,240",
        None,
        "Revenue 1,240 and Revenue 1,240",
        None,
    ),
    (
        "verbatim",
        "verbatim",
        {
            "start": {"text": "ZZSTART", "max_diffs": 0},
            "end": {"text": "ZZEND", "max_diffs": 0},
            "content": {"text": "Revenue 1,240", "max_diffs": 0},
        },
        {},
        "one",
        "ZZSTART Revenue 1,240 ZZEND",
        None,
        "ZZSTART Revenue 1,241 ZZEND",
        None,
    ),
    (
        "blank_field",
        "present",
        {
            "content": {"text": "Date of birth:", "max_diffs": 0},
            "stops": [{"text": "Place of birth:", "max_diffs": 0}],
        },
        {"blank_after": True},
        "two",
        ("Date of birth:", "Place of birth: Paris"),
        None,
        ("Date of birth: 1990", "Place of birth: Paris"),
        None,
    ),
    (
        "format",
        "format",
        {
            "before": {"text": "ctx", "max_diffs": 0},
            "span": {"text": "Revenue", "max_diffs": 0},
            "after": {"text": "fin", "max_diffs": 0},
            "marks": {"value": {"bold": True}},
        },
        {},
        "one",
        "ctx <b>Revenue</b> fin",
        "ctx **Revenue** fin",
        "ctx Revenue fin",
        "ctx Revenue fin",
    ),
]


@relation(
    HOLDS,
    domain=f"{len(CONTAINER_FREE_SPECS)} container-free text-reading type variants x {len(CONTAINERS)} "
    f"containers "
    "(p, td, li, h1..h3, sub, sup, figcaption, blockquote, markdown) x 2 states (pass, fail)",
)
@pytest.mark.parametrize("container", CONTAINERS)
@pytest.mark.parametrize("spec", CONTAINER_FREE_SPECS, ids=[s[0] for s in CONTAINER_FREE_SPECS])
def test_text_reading_types_match_paragraph_verdict_in_every_container(spec, container):
    """For `present` (Text, Number, Cased), `order`, `repeat`, `verbatim`, `blank_field`, and
    `format`, placing
    the same passing or failing text inside `td`, `li`, `h1`..`h3`, `sub`, `sup`, `figcaption`,
    `blockquote`, or
    a markdown page gives the exact same verdict as `<p>`. [M920]
    Why it matters for a score: docs/scoring/reader.md:9,33-37,287-294, docs/scoring/order.md:19,
    docs/scoring/repeat.md:20-26, docs/scoring/verbatim.md:38-45, docs/scoring/present-text.md:702-739, and
    docs/scoring/format.md:36,92 ('Not marks: a heading or a table heading') require every visible
    container to
    read text uniformly with `<p>`."""
    label, test_type, args, settings, mode, pass_body, pass_md, fail_body, fail_md = spec
    if mode == "one":
        p_pass = _wrap_one("p", pass_body)
        p_fail = _wrap_one("p", fail_body)
        c_pass = _wrap_one(container, pass_body, pass_md)
        c_fail = _wrap_one(container, fail_body, fail_md)
    else:
        p_pass = _wrap_two("p", *pass_body)
        p_fail = _wrap_two("p", *fail_body)
        c_pass = _wrap_two(container, *pass_body)
        c_fail = _wrap_two(container, *fail_body)

    base_pass = _score(test_type, args, p_pass, settings)
    base_fail = _score(test_type, args, p_fail, settings)
    assert base_pass is True, f"{label} <p> pass case failed: {p_pass}"
    assert base_fail is False, f"{label} <p> fail case passed: {p_fail}"

    got_pass = _score(test_type, args, c_pass, settings)
    got_fail = _score(test_type, args, c_fail, settings)
    assert got_pass is base_pass, (
        f"{label} in {container} (pass case): got {got_pass}, expected {base_pass} (<p>); page={c_pass!r}"
    )
    assert got_fail is base_fail, (
        f"{label} in {container} (fail case): got {got_fail}, expected {base_fail} (<p>); page={c_fail!r}"
    )


# --------------------------------------------------------------------------- M921: structure-aware text types


def _structure_cases() -> list[tuple[str, str, dict[str, Any], dict[str, Any], str, bool, str]]:
    """Build (case_id, test_type, args, settings, page, expected, doc_cite) for table_cell,
    heading_levels, list_markers."""
    out: list[tuple[str, str, dict[str, Any], dict[str, Any], str, bool, str]] = []

    # 1. table_cell — docs/scoring/table_cell.md:21 ('reads tables from the markup')
    tc_args = {"cell": {"text": "Revenue 1,240", "max_diffs": 0}}
    tc_cite = "docs/scoring/table_cell.md:21"
    for c in CONTAINERS:
        if c == "td":
            out.append(
                (
                    "table_cell:td:pass",
                    "table_cell",
                    tc_args,
                    {},
                    "<table><tr><td>Revenue 1,240</td></tr></table>",
                    True,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:td:fail",
                    "table_cell",
                    tc_args,
                    {},
                    "<table><tr><td>Revenue 1,241</td></tr></table>",
                    False,
                    tc_cite,
                )
            )
        elif c == "markdown":
            out.append(
                (
                    "table_cell:markdown_table:pass",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("| Col |\n|---|\n| Revenue 1,240 |"),
                    True,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:markdown_table:fail",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("| Col |\n|---|\n| Revenue 1,241 |"),
                    False,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:markdown_para:disallowed",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("Revenue 1,240"),
                    False,
                    tc_cite,
                )
            )
        else:
            # Non-table container must fail (table_cell.md:21)
            out.append(
                (
                    f"table_cell:{c}:disallowed",
                    "table_cell",
                    tc_args,
                    {},
                    _wrap_one(c, "Revenue 1,240"),
                    False,
                    tc_cite,
                )
            )
    # Inline sub/sup inside <td> still match
    for inline in ("sub", "sup"):
        out.append(
            (
                f"table_cell:td_{inline}:pass",
                "table_cell",
                tc_args,
                {},
                f"<table><tr><td><{inline}>Revenue 1,240</{inline}></td></tr></table>",
                True,
                tc_cite,
            )
        )

    # 2. heading_levels — docs/scoring/heading_levels.md:36,49 ('each <h1> to <h6>'; 'element that
    # is not a heading fails')
    hl_args = {"headings": [{"text": "Introduction", "max_diffs": 0}, {"text": "Methods", "max_diffs": 0}]}
    hl_set = {"depths": [0, 1]}
    hl_cite = "docs/scoring/heading_levels.md:36,49"
    out.append(
        (
            "heading_levels:h1_h2:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1>Introduction</h1><h2>Methods</h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2:fail",
            "heading_levels",
            hl_args,
            hl_set,
            "<h2>Introduction</h2><h1>Methods</h1>",
            False,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h2_h3:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h2>Introduction</h2><h3>Methods</h3>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2_sub:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1><sub>Introduction</sub></h1><h2><sub>Methods</sub></h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2_sup:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1><sup>Introduction</sup></h1><h2><sup>Methods</sup></h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:markdown_headings:pass",
            "heading_levels",
            hl_args,
            hl_set,
            markdown.to_html("# Introduction\n\n## Methods"),
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:markdown_headings:fail",
            "heading_levels",
            hl_args,
            hl_set,
            markdown.to_html("## Introduction\n\n# Methods"),
            False,
            hl_cite,
        )
    )
    for c in ("p", "td", "li", "sub", "sup", "figcaption", "blockquote", "markdown"):
        out.append(
            (
                f"heading_levels:{c}:disallowed",
                "heading_levels",
                hl_args,
                hl_set,
                _wrap_two(c, "Introduction", "Methods"),
                False,
                hl_cite,
            )
        )

    # 3. list_markers — docs/scoring/list_markers.md:38-45 ('<ol><li>' or written marker '1.' in any
    # container)
    lm_args = {"items": [{"text": "Wash sample", "max_diffs": 0}, {"text": "Dry sample", "max_diffs": 0}]}
    lm_cite = "docs/scoring/list_markers.md:38-45"
    out.append(
        (
            "list_markers:ol:pass",
            "list_markers",
            lm_args,
            {},
            "<ol><li>Wash sample</li><li>Dry sample</li></ol>",
            True,
            lm_cite,
        )
    )
    for c in CONTAINERS:
        # Written markers `1.` / `2.` pass in every container (list_markers.md:43)
        out.append(
            (
                f"list_markers:{c}:written_pass",
                "list_markers",
                lm_args,
                {},
                _wrap_two(c, "1. Wash sample", "2. Dry sample"),
                True,
                lm_cite,
            )
        )
        # Unmarked lines fail in every non-<ol> container (list_markers.md:43)
        out.append(
            (
                f"list_markers:{c}:unmarked_fail",
                "list_markers",
                lm_args,
                {},
                _wrap_two(c, "Wash sample", "Dry sample"),
                False,
                lm_cite,
            )
        )

    return out


STRUCTURE_CASES = _structure_cases()


@relation(
    HOLDS,
    domain=f"{len(STRUCTURE_CASES)} structure-type x container cases covering table_cell, heading_levels, "
    "and list_markers across all 11 containers (allowed pass/fail and disallowed containers)",
)
@pytest.mark.parametrize("case", STRUCTURE_CASES, ids=[c[0] for c in STRUCTURE_CASES])
def test_structure_types_obey_documented_container_laws(case):
    """`table_cell` passes only inside table markup (`<td>`, markdown pipe table, inline `<sub>`/`<sup>` in
    `<td>`) and fails in non-table containers (`docs/scoring/table_cell.md:21`); `heading_levels` passes only
    on `<h1>`..`<h6>` (and markdown `#` headings, with inline `<sub>`/`<sup>`) and fails in non-heading
    containers (`docs/scoring/heading_levels.md:36,49`); `list_markers` passes on `<ol><li>` or
    written markers
    (`1.`) in every container, and fails unmarked in every non-`<ol>` container
    (`docs/scoring/list_markers.md:38-45`). [M921]
    Why it matters for a score: container-sensitive types must neither leak matches from plain prose nor drop
    valid matches inside inline/block wrappers that the docs allow."""
    case_id, test_type, args, settings, page, expected, doc_cite = case
    got = _score(test_type, args, page, settings)
    assert got is expected, f"{case_id}: got {got}, expected {expected} ({doc_cite}); page={page!r}"
