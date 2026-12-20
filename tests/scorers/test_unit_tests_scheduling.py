"""The page scheduler starts large outputs first and returns the original page order."""

from types import SimpleNamespace

from support.witness import witness_check

from omni_parse_bench.scorers.unit_tests import unit_tests


def test_core_worker_interfaces_keep_their_signatures():
    import inspect

    from omni_bench_core import run, scorer

    for fn, names in (
        (scorer.Scorer._read, ("self", "run", "rows")),
        (scorer.Scorer._scored, ("self", "ready")),
        (scorer._score_one, ("s", "id", "pred", "gold")),
        (run.Run.at, ("folder",)),
    ):
        params = tuple(inspect.signature(fn).parameters.values())
        with witness_check(locals()):
            assert tuple(p.name for p in params) == names
        with witness_check(locals()):
            assert all(
                p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and p.default is inspect.Parameter.empty
                for p in params
            )


def test_scheduler_orders_work_and_restores_results(monkeypatch):
    seen = []

    class Pool:
        def __init__(self, workers):
            assert workers == 2

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, fn, ids, preds, golds, *, chunksize):
            assert chunksize == 1
            for page, pred, gold in zip(ids, preds, golds, strict=True):
                seen.append(page)
                yield fn(page, pred, gold)

    monkeypatch.setattr(unit_tests.cf, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(unit_tests.scorer, "_score_one", lambda scorer, page, pred, gold: (page, gold))
    scorer = unit_tests.UnitTests()
    object.__setattr__(scorer, "workers", 2)
    rows = [SimpleNamespace(id=x) for x in ("small", "unicode", "bad")]
    preds = [{"html": "ab"}, {"html": "éé"}, {"html": 7}]
    result = scorer.score_all(rows, preds, [1, 2, 3])
    assert seen == ["unicode", "small", "bad"]
    assert result == [("small", 1), ("unicode", 2), ("bad", 3)]


def test_worker_read_matches_core_for_success_and_failed_pages(tmp_path, monkeypatch):
    import json

    from omni_bench_core import run as runs

    from omni_parse_bench import data

    folder = tmp_path / "run"
    (folder / "predictions").mkdir(parents=True)
    (folder / "records").mkdir()
    rows = []
    for name in ("good", "missing", "broken", "system"):
        gold = tmp_path / f"{name}.json"
        gold.write_text(
            json.dumps(
                {
                    "tests": [
                        {
                            "id": f"{name}-test",
                            "test_type": "present",
                            "output_type": "html",
                            "derivation": "authored",
                            "tags": [],
                            "args": {"content": {"text": "hello", "max_diffs": 0}},
                            "settings": {},
                        }
                    ]
                }
            )
        )
        rows.append(data.Page(name, name, "sample", tmp_path / "page.pdf", gold, ("html",)))
    (folder / "predictions/good.json").write_text(json.dumps({"pages": [{"html": "<p>hello</p>"}]}))
    (folder / "predictions/broken.json").write_text("{")
    (folder / "records/system.json").write_text(json.dumps({"error": {"type": "timeout", "message": "late"}}))
    run = runs.Run.at(folder)
    s = unit_tests.UnitTests()
    expected = s.grade(run, rows, partial=True)
    root = folder / "unit_tests"
    files = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    object.__setattr__(s, "workers", 2)
    process_pool = unit_tests.cf.ProcessPoolExecutor
    monkeypatch.setattr(unit_tests.cf, "ProcessPoolExecutor", lambda n: process_pool(1))
    actual = s.grade(run, rows, partial=True)
    assert actual == expected
    assert {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()} == files


def test_prediction_deleted_after_parent_read_fails_as_missing(tmp_path, monkeypatch):
    import json

    from omni_bench_core import run as runs

    from omni_parse_bench import data

    folder = tmp_path / "run"
    (folder / "predictions").mkdir(parents=True)
    rows = []
    for name in ("kept", "deleted"):
        gold = tmp_path / f"{name}.json"
        gold.write_text(
            json.dumps(
                {
                    "tests": [
                        {
                            "id": f"{name}-test",
                            "test_type": "present",
                            "output_type": "html",
                            "derivation": "authored",
                            "tags": [],
                            "args": {"content": {"text": "hello", "max_diffs": 0}},
                            "settings": {},
                        }
                    ]
                }
            )
        )
        rows.append(data.Page(name, name, "sample", tmp_path / "page.pdf", gold, ("html",)))
        prediction = {"pages": [{"html": "<p>hello</p>"}]}
        (folder / "predictions" / f"{name}.json").write_text(json.dumps(prediction))
    run = runs.Run.at(folder)
    s = unit_tests.UnitTests()
    object.__setattr__(s, "workers", 2)
    original_read = unit_tests.UnitTests._read

    def delete_after_read(self, run, rows):
        result = original_read(self, run, rows)
        (folder / "predictions/deleted.json").unlink()
        return result

    monkeypatch.setattr(unit_tests.UnitTests, "_read", delete_after_read)
    process_pool = unit_tests.cf.ProcessPoolExecutor
    monkeypatch.setattr(unit_tests.cf, "ProcessPoolExecutor", lambda n: process_pool(1))
    actual = s.grade(run, rows, partial=True)
    root = folder / "unit_tests"
    files = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    (folder / "predictions/deleted.json").write_text(json.dumps({"pages": [{"html": "<p>hello</p>"}]}))

    def delete_before_read(self, run, rows):
        (folder / "predictions/deleted.json").unlink()
        return original_read(self, run, rows)

    monkeypatch.setattr(unit_tests.UnitTests, "_read", delete_before_read)
    object.__setattr__(s, "workers", 1)
    expected = s.grade(run, rows, partial=True)
    assert actual == expected
    assert {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()} == files
