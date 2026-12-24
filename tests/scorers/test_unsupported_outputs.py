"""`UnitTests(outputs=...)`: a test on an output the system can't produce is unsupported, neither passed nor
failed, and a run whose headline family is unsupported has no headline. Relations, both ways: what the option
leaves graded is graded exactly as without it, and what it makes unsupported can't move any number."""

import pytest

from omni_parse_bench.scorers.unit_tests import tests as gold
from omni_parse_bench.scorers.unit_tests import unit_tests

BASE = {"derivation": "authored", "settings": {}, "tags": []}


def page(*tests: dict) -> tuple[gold.Test, ...]:
    return gold.parse("p", {"tests": [BASE | t for t in tests]})


def present(i: str, s: str) -> dict:
    return {
        "id": i,
        "test_type": "present",
        "output_type": "html",
        "args": {"content": {"text": s, "max_diffs": 0}},
    }


def cell(i: str, s: str) -> dict:
    return {
        "id": i,
        "test_type": "table_cell",
        "output_type": "html",
        "args": {"cell": {"text": s, "max_diffs": 0}},
    }


def kind(i: str, s: str, box: list[float]) -> dict:
    return {
        "id": i,
        "test_type": "layout_kind",
        "output_type": "blocks",
        "args": {"content": {"text": s, "place": [box]}, "kind": {"value": "heading"}},
    }


TESTS = page(
    present("a", "alpha"),
    present("b", "beta"),
    cell("t", "1"),
    kind("k", "Title", [0.1, 0.1, 0.5, 0.2]),
    kind("k2", "Other", [0.1, 0.3, 0.5, 0.4]),
)
HTML = {"html": "<h1>Title</h1><p>alpha</p><table><tr><td>1</td></tr></table>"}
BLOCKS = [{"label": "heading", "bbox": [0.1, 0.1, 0.5, 0.2], "html": "<h1>Title</h1>"}]
TEXT_ONLY = unit_tests.UnitTests(outputs=("html",))


def graded(s: unit_tests.UnitTests, pred: dict):
    out = s.score(pred, TESTS)
    return out.result, {d["test_id"]: d for d in out.details}


def line(result: dict) -> dict:
    return {"id": "p", "row": {"document": "d", "suite": "s"}, **result}


def test_the_default_grades_every_test_as_before():
    result, details = graded(unit_tests.UnitTests(), HTML)
    assert "unsupported" not in result and result["tests"] == 5
    assert {details[i]["result"] for i in ("k", "k2")} == {"fail"}  # no blocks output: fails, as in 1.13.2


def test_tests_on_an_output_it_cant_produce_are_unsupported_and_counted_nowhere():
    result, details = graded(TEXT_ONLY, HTML)
    assert result["tests"] == 3 and result["unsupported"] == {"layout": 2}
    assert "layout" not in result["per_family"]
    assert {details[i]["result"] for i in ("k", "k2")} == {"unsupported"}
    assert all("doesn't produce blocks output" in details[i]["why"] for i in ("k", "k2"))


@pytest.mark.parametrize("pred", [HTML, {"html": "<p>beta</p>"}, {}, {"html": 3}])
def test_the_supported_tests_get_the_default_verdicts(pred):
    # graded the same: every supported test's result, why and the counts on supported tests
    _, mine = graded(TEXT_ONLY, pred)
    base_result, base = graded(unit_tests.UnitTests(), pred)
    for i in ("a", "b", "t"):
        assert (mine[i]["result"], mine[i]["why"]) == (base[i]["result"], base[i]["why"])
    result, _ = graded(TEXT_ONLY, pred)
    for fam in ("text", "tables"):
        assert result["per_family"][fam] == base_result["per_family"][fam]


@pytest.mark.parametrize("blocks", [None, BLOCKS, [], "garbage"])
def test_an_unsupported_output_cant_move_anything(blocks):
    # adding, removing or breaking the output it can't produce changes no verdict and no count
    pred = HTML if blocks is None else {**HTML, "blocks": blocks}
    assert graded(TEXT_ONLY, pred) == graded(TEXT_ONLY, HTML)


def test_a_failed_page_is_unsupported_the_same_way():
    failure = TEXT_ONLY.score_failure(TESTS)
    assert failure.result["unsupported"] == {"layout": 2} and failure.result["passed"] == 0
    assert set(failure.result) == set(TEXT_ONLY.score(HTML, TESTS).result)  # the core needs one line shape


def test_no_headline_when_a_headline_family_is_unsupported():
    s = TEXT_ONLY.summarize([line(TEXT_ONLY.score(HTML, TESTS).result)])
    assert s["score"] is None and s["unsupported"] == {"layout": 1 * 2}
    assert "layout" not in s["families"] and set(s["families"]) == {"text", "tables"}
    base = unit_tests.UnitTests().summarize([line(unit_tests.UnitTests().score(HTML, TESTS).result)])
    assert (
        s["families"]["text"] == base["families"]["text"]
        and s["families"]["tables"] == base["families"]["tables"]
    )


def test_a_headline_stays_when_nothing_it_is_built_from_is_unsupported():
    only_html = page(present("a", "alpha"), cell("t", "1"))
    s = TEXT_ONLY.summarize([line(TEXT_ONLY.score(HTML, only_html).result)])
    assert s["score"] is not None and s["unsupported"] == {}
    assert (
        s["score"]
        == unit_tests.UnitTests().summarize([line(unit_tests.UnitTests().score(HTML, only_html).result)])[
            "score"
        ]
    )


@pytest.mark.parametrize("outputs", [(), ("pdf",), ("html", "html")])
def test_outputs_must_name_known_outputs_once(outputs):
    with pytest.raises(ValueError, match="give the outputs the system can produce"):
        unit_tests.UnitTests(outputs=outputs)


def test_outputs_from_a_config_list_become_a_tuple():
    assert unit_tests.UnitTests(outputs=["html"]).outputs == ("html",)


def test_the_default_keeps_its_options_and_results_folder():
    # a saved run graded by 1.13.2 keeps its unit_tests/ folder: the default states no options
    assert unit_tests.UnitTests().options() == {} and unit_tests.UnitTests().folder_name == "unit_tests"
    assert TEXT_ONLY.options() == {"outputs": ["html"]} and TEXT_ONLY.folder_name.startswith("unit_tests-")
