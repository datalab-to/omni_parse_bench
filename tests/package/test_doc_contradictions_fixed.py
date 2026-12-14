"""Executable rows pinning every pre-existing doc contradiction fixed on 1213-docs-fixes."""

import pytest

from omni_parse_bench.scorers import unit_tests


def _score_html(test_type: str, args: dict, settings: dict, html: str) -> str:
    rec = {
        "id": "t1",
        "test_type": test_type,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings,
    }
    parsed = unit_tests.tests.parse("p1", {"tests": [rec]})
    return unit_tests.score({"html": html}, parsed)[0].result


@pytest.mark.parametrize(
    ("gold", "page", "md", "want"),
    [
        # Comma before 1-3 digits (protected) vs 4 digits vs bracketed list comma
        ("1,2", "1, 2", 0, "fail"),
        ("1,2", "1, 2", 1, "fail"),
        ("1,2", "1.2", 1, "fail"),
        ("1,2", "1 2", 1, "fail"),
        ("1,23", "1, 23", 1, "fail"),
        ("1,240", "1, 240", 1, "fail"),
        ("7,2016", "7, 2016", 0, "fail"),
        ("7,2016", "7, 2016", 1, "fail"),
        ("(1.13, 3.99)", "(1.13,3.99)", 0, "pass"),
        ("(1.13,3.99)", "(1.13, 3.99)", 0, "pass"),
        ("0.39, 1.56", "0.39,1.56", 0, "fail"),
        ("0.39,1.56", "0.39, 1.56", 0, "fail"),
        # Unit exponent spacing (both directions; qty_atomic, vb-unit-exponent)
        ("kg-1", "kg -1", 0, "fail"),
        ("kg-1", "kg -1", 1, "fail"),
        ("kg -1", "kg-1", 0, "fail"),
        ("dm -3", "dm-3", 0, "fail"),
        ("dm -3", "dm-3", 1, "fail"),
        ("dm-3", "dm -3", 0, "fail"),
        # x-5: hyphen after letter is Sym, not sign
        ("5", "x-5", 0, "pass"),
        ("-5", "x-5", 0, "fail"),
        ("x-5", "x5", 0, "fail"),
        ("x-5", "x5", 1, "pass"),
        # Raised runs & marks_any (no 3-char or 12-char cliff)
        ("Smith and Jones", "Smith <sup>wrong text</sup> and Jones", 0, "pass"),
        ("this entry", "this <del>little</del><sup>tiny</sup> entry", 0, "pass"),
        ("this entry", "this <del>little</del><sup>supercalifragilistic</sup> entry", 0, "pass"),
        # Interior dots (4+ layout, 3 content; … counts 3) and equals fill (3+ fill, 2 content)
        ("a b", "a ... b", 0, "fail"),
        ("a b", "a … b", 0, "fail"),
        ("a b", "a .... b", 0, "pass"),
        ("a b", "a …. b", 0, "pass"),
        ("a b", "a --- b", 0, "fail"),
        ("a b", "a ---- b", 0, "pass"),
        ("a b", "a === b", 0, "pass"),
        ("a b", "a == b", 0, "fail"),
        ("Total 40", "Total===40", 0, "pass"),
        # Stale reader.md pairs aligned to live scorer (number_in_qty, qty_space_free, break_free)
        ("4.8", "4.8 kg", 0, "pass"),
        ("4.8", "4.8%", 0, "pass"),
        ("4.8 kg", "4.8kg", 0, "pass"),
        ("4.8kg", "4.8 kg", 0, "pass"),
        ("2100 万", "2100<br>万", 0, "pass"),
        ("3", "3 万", 0, "pass"),
    ],
)
def test_present_contradiction_pairs(gold: str, page: str, md: int, want: str):
    got = _score_html("present", {"content": {"text": gold, "max_diffs": md}}, {}, f"<p>{page}</p>")
    assert got == want, f"present {gold!r} on {page!r} (md={md}): got {got}, want {want}"


def test_table_cell_interior_leader_requires_four_dots():
    for page, want in [
        ("<table><tr><td>a ... b</td></tr></table>", "fail"),
        ("<table><tr><td>a … b</td></tr></table>", "fail"),
        ("<table><tr><td>a .... b</td></tr></table>", "pass"),
        ("<table><tr><td>a …. b</td></tr></table>", "pass"),
    ]:
        assert _score_html("table_cell", {"cell": {"text": "a b", "max_diffs": 0}}, {}, page) == want


def test_raised_run_absent_and_cased_cjk_magnitude():
    # Absent fails if either reading (as-printed or marks_any) finds the forbidden text
    assert (
        _score_html(
            "present",
            {"content": {"text": "Johnathan Quincy Smithers", "max_diffs": 0}},
            {"absent": True},
            "<p>Johnathan <sup>wrong text</sup> Quincy Smithers</p>",
        )
        == "fail"
    )
    # Cased (exact_case) still passes bare number in CJK magnitude and <br> in 2100 万
    assert (
        _score_html(
            "present",
            {"content": {"text": "Total 3", "max_diffs": 0, "exact_case": True}},
            {},
            "<p>Total 3 万</p>",
        )
        == "pass"
    )
    assert (
        _score_html(
            "present",
            {"content": {"text": "Total 2100 万", "max_diffs": 0, "exact_case": True}},
            {},
            "<p>Total 2100<br>万</p>",
        )
        == "pass"
    )


def test_negative_types_pass_empty_or_image_only_output():
    assert (
        _score_html(
            "present",
            {"content": {"text": "Johnathan Quincy Smithers", "max_diffs": 3}},
            {"absent": True},
            "<img alt='Johnathan Quincy Smithers'>",
        )
        == "pass"
    )
    assert (
        _score_html(
            "no_excess_repeats",
            {"content": {"text": "The quick brown fox jumps over the lazy dog.", "max_diffs": 0}},
            {},
            "",
        )
        == "pass"
    )
    rec = {
        "id": "la",
        "test_type": "layout_absent",
        "output_type": "blocks",
        "derivation": "authored",
        "tags": [],
        "args": {},
        "settings": {"kinds": ["heading", "table"]},
    }
    parsed = unit_tests.tests.parse("p1", {"tests": [rec]})
    assert unit_tests.score({"blocks": []}, parsed)[0].result == "pass"
    # Missing 'blocks' key: passes on a blank page, fails on a non-blank page
    parsed_blank = unit_tests.tests.parse("p1", {"blank": True, "tests": [rec]})
    assert unit_tests.score({"html": "<p></p>"}, parsed_blank)[0].result == "pass"
    assert unit_tests.score({"html": "<p></p>"}, parsed)[0].result == "fail"
