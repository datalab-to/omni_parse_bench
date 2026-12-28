"""`UnitTests(outputs=...)`: a test on an output the system can't produce is unsupported, neither passed nor
failed, and a run whose headline family is unsupported has no headline. Relations, both ways: what the option
leaves graded is graded exactly as without it, and what it makes unsupported can't move any number."""

import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from omni_bench_core import run as runs

from omni_parse_bench import benchmark, cli, data, uncertainty
from omni_parse_bench.scorers.unit_tests import tests as gold
from omni_parse_bench.scorers.unit_tests import unit_tests

BASE = {"derivation": "authored", "settings": {}, "tags": []}


def page(*tests: dict) -> tuple[gold.Test, ...]:
    return gold.parse("p", {"tests": [BASE | t for t in tests]})


def present(i: str, s: str, *, tags: list[str] | None = None) -> dict:
    return {
        "id": i,
        "test_type": "present",
        "output_type": "html",
        "tags": tags or [],
        "args": {"content": {"text": s, "max_diffs": 0}},
    }


def cell(i: str, s: str, *, tags: list[str] | None = None) -> dict:
    return {
        "id": i,
        "test_type": "table_cell",
        "output_type": "html",
        "tags": tags or [],
        "args": {"cell": {"text": s, "max_diffs": 0}},
    }


def kind(i: str, s: str, box: list[float], *, tags: list[str] | None = None) -> dict:
    return {
        "id": i,
        "test_type": "layout_kind",
        "output_type": "blocks",
        "tags": tags or [],
        "args": {"content": {"text": s, "place": [box]}, "kind": {"value": "heading"}},
    }


TESTS = page(
    present("a", "alpha", tags=["eng"]),
    present("b", "beta", tags=["eng"]),
    cell("t", "1", tags=["table"]),
    kind("k", "Title", [0.1, 0.1, 0.5, 0.2], tags=["heading", "table"]),
    kind("k2", "Other", [0.1, 0.3, 0.5, 0.4], tags=["heading"]),
)
HTML = {"html": "<h1>Title</h1><p>alpha</p><table><tr><td>1</td></tr></table>"}
BLOCKS = [{"label": "heading", "bbox": [0.1, 0.1, 0.5, 0.2], "html": "<h1>Title</h1>"}]
TEXT_ONLY = unit_tests.UnitTests(outputs=("html",))


def graded(s: unit_tests.UnitTests, pred: dict):
    out = s.score(pred, TESTS)
    return out.result, {d["test_id"]: d for d in out.details}


def line(result: dict, *, doc: str = "d", page_id: str = "p", suite: str = "s") -> dict:
    return {"id": page_id, "row": {"document": doc, "suite": suite}, **result}


def detail_lines(s: unit_tests.UnitTests, pred: dict, tests=TESTS, *, doc: str = "d", page_id: str = "p"):
    row = data.Page(page_id, doc, "s", f"pages/{page_id}.pdf", f"gold/{page_id}.json", ("blocks", "html"))
    fields = s.detail_fields(row)
    return [fields | d for d in s.score(pred, tests).details]


def make_dataset(root, n: int = 6, *, blocks_only: int = 0) -> str:
    """`n` pages with html (`present`, `table_cell`) and blocks (`layout_kind`) tests, plus `blocks_only`
    pages with only a `layout_kind` test."""
    (root / "gold").mkdir(parents=True)
    (root / "pages").mkdir()
    rows = []
    for i in range(n + blocks_only):
        pid = f"p{i}"
        (root / "pages" / f"{pid}.pdf").write_bytes(b"%PDF")
        tests = [
            *(
                [
                    BASE | present(f"a{i}", "alpha", tags=["eng"]),
                    BASE | cell(f"t{i}", "1", tags=["table"]),
                ]
                if i < n
                else []
            ),
            BASE | kind(f"k{i}", "Title", [0.1, 0.1, 0.5, 0.2], tags=["heading"]),
        ]
        (root / "gold" / f"{pid}.json").write_text(json.dumps({"tests": tests}))
        rows.append(
            {
                "page_id": pid,
                "document": f"d{i}",
                "suite": "s",
                "doc_path": f"pages/{pid}.pdf",
                "gt_path": f"gold/{pid}.json",
                "outputs": ["blocks", "html"] if i < n else ["blocks"],
            }
        )
    pq.write_table(pa.Table.from_pylist(rows), root / "manifest.parquet")
    return str(root)


def write_predictions(folder, n: int, *, pass_every: int = 1, total: int | None = None) -> None:
    (folder / "predictions").mkdir(parents=True, exist_ok=True)
    count = n if total is None else total
    for i in range(count):
        html = (
            "<h1>Title</h1><p>alpha</p><table><tr><td>1</td></tr></table>"
            if i % pass_every == 0
            else "<p>other</p>"
        )
        (folder / "predictions" / f"p{i}.json").write_text(json.dumps({"pages": [{"html": html}]}))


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


def test_outputs_order_is_canonicalized_for_options_and_folder_hash():
    a = unit_tests.UnitTests(outputs=("html", "blocks"))
    b = unit_tests.UnitTests(outputs=("blocks", "html"))
    c = unit_tests.UnitTests(outputs=["html", "blocks"])
    assert a == b == c
    assert a.outputs == b.outputs == c.outputs == ("blocks", "html")
    assert a.options() == b.options() == c.options() == {"outputs": ["blocks", "html"]}
    assert a.folder_name == b.folder_name == c.folder_name
    d = unit_tests.UnitTests(outputs=("markdown", "html", "blocks"))
    e = unit_tests.UnitTests(outputs=("blocks", "html", "markdown"))
    assert d == e and d.options() == e.options() and d.folder_name == e.folder_name


def test_the_default_keeps_its_options_and_results_folder():
    # a saved run graded by 1.13.2 keeps its unit_tests/ folder: the default states no options
    assert unit_tests.UnitTests().options() == {} and unit_tests.UnitTests().folder_name == "unit_tests"
    assert TEXT_ONLY.options() == {"outputs": ["html"]} and TEXT_ONLY.folder_name.startswith("unit_tests-")


def test_module_summarize_excludes_unsupported_detail_lines_and_matches_scorer():
    details = detail_lines(TEXT_ONLY, HTML)
    got = unit_tests.summarize(details)
    want = TEXT_ONLY.summarize([line(TEXT_ONLY.score(HTML, TESTS).result)])
    assert got == want
    assert got["score"] is None
    assert "layout" not in got["families"] and set(got["families"]) == {"text", "tables"}
    assert "layout_kind" not in got["per_test_type"]
    assert "heading" not in got["per_tag"]
    assert got["per_tag"]["table"]["tests"] == 1  # unsupported layout test tagged "table" is excluded
    assert got["unsupported"] == {"layout": 2}


def test_module_summarize_handles_all_unsupported_pages_and_supported_only_slices():
    only_blocks = page(kind("k", "Title", [0.1, 0.1, 0.5, 0.2], tags=["heading"]))
    got = unit_tests.summarize(detail_lines(TEXT_ONLY, HTML, only_blocks))
    assert got["score"] is None and got["families"] == {} and got["per_suite"] == {}
    assert got["unsupported"] == {"layout": 1}

    supported_slice = [x for x in detail_lines(TEXT_ONLY, HTML) if x["output_type"] == "html"]
    sliced = unit_tests.summarize(supported_slice)
    assert sliced["score"] == pytest.approx(0.75) and "unsupported" not in sliced


def test_uncertainty_intervals_excludes_unsupported_and_never_fabricates_headline():
    pages = [
        line(
            TEXT_ONLY.score(HTML if i % 2 else {"html": "<p>beta</p>"}, TESTS).result,
            doc=f"d{i}",
            page_id=f"p{i}",
        )
        for i in range(12)
    ]
    got = uncertainty.intervals(pages, resamples=100, seed=0)
    assert got["headline"] is None
    assert set(got["families"]) == {"text", "tables"}
    assert got["unsupported"] == {"layout": 24}
    assert got["families"]["text"]["low"] is not None
    assert got["families"]["tables"]["low"] is not None
    assert "layout_kind" not in got["per_test_type"]

    # When no headline family is unsupported (HTML-only tests), the headline interval stands.
    only_html = page(present("a", "alpha"), cell("t", "1"))
    html_pages = [
        line(TEXT_ONLY.score(HTML, only_html).result, doc=f"d{i}", page_id=f"p{i}") for i in range(10)
    ]
    html_got = uncertainty.intervals(html_pages, resamples=100, seed=0)
    assert html_got["headline"] is not None and html_got["headline"]["score"] == 1.0
    assert "unsupported" not in html_got

    # All-unsupported run: no headline, no families, no crash.
    only_blocks = page(kind("k", "Title", [0.1, 0.1, 0.5, 0.2]))
    blocks_pages = [
        line(TEXT_ONLY.score(HTML, only_blocks).result, doc=f"d{i}", page_id=f"p{i}") for i in range(6)
    ]
    blocks_got = uncertainty.intervals(blocks_pages, resamples=100, seed=0)
    assert blocks_got["headline"] is None and blocks_got["families"] == {}
    assert blocks_got["unsupported"] == {"layout": 6}


def test_uncertainty_paired_suppresses_headline_when_either_side_is_unsupported():
    a = [
        line(TEXT_ONLY.score(HTML, TESTS).result, doc=f"d{i}", page_id=f"p{i}")
        for i in range(10)
    ]
    b = [
        line(
            unit_tests.UnitTests().score({"html": "<p>beta</p>"}, TESTS).result,
            doc=f"d{i}",
            page_id=f"p{i}",
        )
        for i in range(10)
    ]
    got = uncertainty.paired(a, b, resamples=100, seed=0)
    assert got["headline"] is None and got["headline_families"] == []
    assert set(got["families"]) == {"text", "tables"}
    assert got["families"]["tables"]["gap"] == pytest.approx(1.0)


def test_unit_tests_and_benchmark_grade_end_to_end_with_null_headline(tmp_path):
    ds = make_dataset(tmp_path / "data", n=4, blocks_only=1)
    folder = tmp_path / "mine"
    write_predictions(folder, n=4, pass_every=2, total=5)
    _, rows = data.read_manifest(ds)

    # Direct UnitTests.grade() end-to-end with omni-bench-core's null-headline check.
    s = TEXT_ONLY.grade(runs.Run.at(folder), rows)
    assert s["headline"] is None and s["score"] is None and s["headline_is"] == "score"
    assert s["unsupported"] == {"layout": 5}
    assert set(s["families"]) == {"text", "tables"}
    out_dir = folder / TEXT_ONLY.folder_name
    disk = json.loads((out_dir / "summary.json").read_text())
    assert disk["headline"] is None and disk["score"] is None and disk["unsupported"] == {"layout": 5}
    details = [
        json.loads(x) for f in sorted((out_dir / "details").iterdir()) for x in f.read_text().splitlines()
    ]
    from_details = unit_tests.summarize(details)
    assert from_details["score"] is None
    assert from_details["families"] == s["families"]
    assert from_details["unsupported"] == s["unsupported"]

    # Full Benchmark.grade() via benchmark.default(..., outputs=("html",)), including partial grading.
    b = benchmark.default(ds, outputs=("html",))
    g = b.grade(folder)
    assert list(g["scorers"]) == [TEXT_ONLY.folder_name]
    bs = g["scorers"][TEXT_ONLY.folder_name]
    assert bs["headline"] is None and bs["score"] is None and bs["unsupported"] == {"layout": 5}

    (folder / "predictions" / "p0.json").unlink()
    pg = b.grade(folder, partial=True)
    ps = pg["scorers"][TEXT_ONLY.folder_name]
    assert ps["headline"] is None and ps["score"] is None and ps["partial"]["no_answer"] == 1
    assert ps["unsupported"] == {"layout": 5}


def test_cli_grade_outputs_and_analysis_commands_with_hashed_folders(tmp_path, capsys):
    ds = make_dataset(tmp_path / "data", n=8)
    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"
    write_predictions(run_a, n=8, pass_every=1)
    write_predictions(run_b, n=8, pass_every=2)

    # `opb grade --outputs html` writes to unit_tests-<8hex>/ and reports null headline.
    assert cli.main(["grade", str(run_a), "--dataset", ds, "--outputs", "html"]) == 0
    graded_a = json.loads(capsys.readouterr().out)
    assert list(graded_a["scorers"]) == [TEXT_ONLY.folder_name]
    sa = graded_a["scorers"][TEXT_ONLY.folder_name]
    assert sa["headline"] is None and sa["score"] is None and sa["unsupported"] == {"layout": 8}
    assert not (run_a / "unit_tests").exists()

    # `opb intervals` auto-discovers unit_tests-<8hex>/scores.jsonl and returns null headline.
    assert cli.main(["intervals", str(run_a), "--resamples", "100", "--seed", "1"]) == 0
    iv = json.loads(capsys.readouterr().out)
    assert iv["headline"] is None and iv["unsupported"] == {"layout": 8}
    assert set(iv["families"]) == {"text", "tables"} and iv["families"]["text"]["score"] == 1.0

    # `opb compare` pairs a hashed-folder text-only run against a default-graded run.
    assert cli.main(["grade", str(run_b), "--dataset", ds]) == 0
    capsys.readouterr()
    assert cli.main(["compare", str(run_a), str(run_b), "--resamples", "100", "--seed", "1"]) == 0
    cp = json.loads(capsys.readouterr().out)
    assert cp["headline"] is None and cp["headline_families"] == []
    assert set(cp["families"]) == {"text", "tables"}
    assert cp["families"]["text"]["gap"] == pytest.approx(0.5)

    # When a run has both unit_tests/ and unit_tests-<8hex>/, bare `opb intervals` refuses ambiguity,
    # while `--outputs html` or passing the scorer folder directly selects the hashed grading.
    assert cli.main(["grade", str(run_a), "--dataset", ds]) == 0
    capsys.readouterr()
    with pytest.raises(ValueError, match="multiple unit_tests gradings"):
        cli.main(["intervals", str(run_a), "--resamples", "100"])
    assert cli.main(["intervals", str(run_a), "--outputs", "html", "--resamples", "100"]) == 0
    assert json.loads(capsys.readouterr().out)["headline"] is None
    assert cli.main(["intervals", str(run_a / TEXT_ONLY.folder_name), "--resamples", "100"]) == 0
    assert json.loads(capsys.readouterr().out)["headline"] is None

    # `opb reliability` works on 5 runs graded only into unit_tests-<8hex>/ (and via direct scorer folders).
    rel_runs = []
    for k in range(5):
        r = tmp_path / f"rel_{k}"
        write_predictions(r, n=8, pass_every=k + 1)
        assert cli.main(["grade", str(r), "--dataset", ds, "--outputs", "html"]) == 0
        capsys.readouterr()
        rel_runs.append(r)
    rel_args = ["reliability", *(str(r) for r in rel_runs), "--splits", "10", "--min-documents", "2"]
    assert cli.main(rel_args) == 0
    rel = json.loads(capsys.readouterr().out)
    assert rel["systems"] == 5 and set(rel["families"]) == {"text", "tables"}
    assert (
        cli.main(
            [
                "reliability",
                *(str(r / TEXT_ONLY.folder_name) for r in rel_runs),
                "--splits",
                "10",
                "--min-documents",
                "2",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["systems"] == 5
