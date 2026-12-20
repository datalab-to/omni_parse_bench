"""Chain laws for quantities, unit exponents, interior leaders, superscript marks, and CJK magnitudes
(docs/scoring/chain.md, docs/scoring/reader.md)."""

import pytest
from support.witness import witness_check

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




def test_table_cell_interior_leader_requires_four_dots():
    for page, want in [
        ("<table><tr><td>a ... b</td></tr></table>", "fail"),
        ("<table><tr><td>a … b</td></tr></table>", "fail"),
        ("<table><tr><td>a .... b</td></tr></table>", "pass"),
        ("<table><tr><td>a …. b</td></tr></table>", "pass"),
    ]:
        with witness_check(locals()):
            assert _score_html("table_cell", {"cell": {"text": "a b", "max_diffs": 0}}, {}, page) == want


def test_raised_run_absent_and_cased_cjk_magnitude():
    for page, want in [
        ("<p>Johnathan<sup>wrong text</sup> Quincy Smithers</p>", "fail"),
        ("<p>Johnathan <sup>wrong text</sup> Quincy Smithers</p>", "pass"),
    ]:
        assert (
            _score_html(
                "absent",
                {"content": {"text": "Johnathan Quincy Smithers", "max_diffs": 0}},
                {},
                page,
            )
            == want
        ), page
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


@pytest.mark.parametrize(
    ("gold", "page", "md", "want"),
    [
        # only-witness: <del> + <sup> adjacent optional sites
        ("this entry", "this <del>little</del><sup>tiny</sup> entry", 0, "pass"),
        # only-witness: 2 equals signs fail, 4 hyphens pass
        ("a b", "a == b", 0, "fail"),
        ("a b", "a ---- b", 0, "pass"),
        # pre-existing base failures
    ],
)
def test_present_contradiction_pairs(gold: str, page: str, md: int, want: str):
    got = _score_html("present", {"content": {"text": gold, "max_diffs": md}}, {}, f"<p>{page}</p>")
    assert got == want, f"present {gold!r} on {page!r} (md={md}): got {got}, want {want}"
