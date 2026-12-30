"""Unit tests for fail-closed dataset release verification (`opb verify-release`)."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from omni_parse_bench import audit, cli, vocab
from omni_parse_bench.scorers import unit_tests


def _write_manifest(path: Path, rows: list[dict[str, Any]]) -> None:
    pq.write_table(pa.Table.from_pylist(rows), path)


def _write_results(path: Path, rows: list[dict[str, Any]], *, schema: pa.Schema | None = None) -> None:
    table = pa.Table.from_pylist(rows, schema=schema) if schema is not None else pa.Table.from_pylist(rows)
    pq.write_table(table, path)


def _write_gold(dataset_dir: Path, page_id: str, tests: list[dict[str, Any]]) -> None:
    gold_path = dataset_dir / "gold" / f"{page_id}.json"
    gold_path.parent.mkdir(parents=True, exist_ok=True)
    gold_path.write_text(json.dumps({"tests": tests}), encoding="utf-8")


def _write_leaderboard(
    path: Path,
    rows: list[dict[str, Any]],
    *,
    columns: tuple[str, ...] = audit.REQUIRED_LEADERBOARD_COLUMNS,
) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            writer.writerow({col: "" if row.get(col) is None else row[col] for col in columns})


def _make_release(
    root: Path,
    *,
    tag: str = "v1.1",
    hash_kind: str = "file_sha256",
    pages: list[dict[str, Any]] | None = None,
    gold_by_page: dict[str, list[dict[str, Any]]] | None = None,
    verdicts: dict[tuple[str, str], str | None] | None = None,
    extra_files: dict[str, str] | None = None,
) -> tuple[Path, Path, dict[str, str]]:
    """Build a synthetic release directory, matching `releases.json`, and core file hashes."""
    if pages is None:
        pages = [
            {
                "page_id": "p1",
                "document": "doc1",
                "suite": "suite_a",
                "doc_path": "pages/p1.pdf",
                "gt_path": "gold/p1.json",
                "outputs": ["blocks", "html"],
            },
            {
                "page_id": "p2",
                "document": "doc2",
                "suite": "suite_b",
                "doc_path": "pages/p2.pdf",
                "gt_path": "gold/p2.json",
                "outputs": ["blocks", "html"],
            },
        ]
    if gold_by_page is None:
        gold_by_page = {
            "p1": [
                {
                    "id": "t_text",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": "alpha"}},
                    "settings": {},
                },
                {
                    "id": "t_table",
                    "test_type": "table_cell",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"cell": {"text": "1"}},
                    "settings": {},
                },
                {
                    "id": "t_layout",
                    "test_type": "layout_kind",
                    "output_type": "blocks",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": "alpha"}, "kind": {"value": "text"}},
                    "settings": {},
                },
                {
                    "id": "t_fmt",
                    "test_type": "format",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": "alpha"}},
                    "settings": {},
                },
            ],
            "p2": [
                {
                    "id": "t_text2",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": "beta"}},
                    "settings": {},
                },
            ],
        }
    if verdicts is None:
        verdicts = {
            ("System A", "t_text"): "pass",
            ("System A", "t_table"): "pass",
            ("System A", "t_layout"): "pass",
            ("System A", "t_fmt"): "pass",
            ("System A", "t_text2"): "pass",
            ("System B", "t_text"): "pass",
            ("System B", "t_table"): "fail",
            ("System B", "t_layout"): "pass",
            ("System B", "t_fmt"): "fail",
            ("System B", "t_text2"): "pass",
            ("TextOnly", "t_text"): "pass",
            ("TextOnly", "t_table"): "pass",
            ("TextOnly", "t_layout"): "unsupported",
            ("TextOnly", "t_fmt"): "pass",
            ("TextOnly", "t_text2"): "fail",
        }

    root.mkdir(parents=True, exist_ok=True)
    _write_manifest(root / "manifest.parquet", pages)
    for pid, tests in gold_by_page.items():
        _write_gold(root, pid, tests)

    page_meta = {p["page_id"]: p for p in pages}
    systems = sorted({s for s, _ in verdicts})
    result_rows: list[dict[str, Any]] = []
    for sys_name in systems:
        for pid, tests in gold_by_page.items():
            pm = page_meta[pid]
            for test in tests:
                tid = test["id"]
                ttype = test["test_type"]
                result_rows.append(
                    {
                        "system": sys_name,
                        "page_id": pid,
                        "document": pm["document"],
                        "suite": pm["suite"],
                        "test_id": tid,
                        "test_type": ttype,
                        "family": vocab.FAMILIES[ttype],
                        "result": verdicts[(sys_name, tid)],
                    }
                )
    _write_results(root / "results.parquet", result_rows)
    recomputed = audit.recompute_leaderboard_from_results(root / "results.parquet")
    _write_leaderboard(root / "leaderboard.csv", recomputed)

    sha_map: dict[str, Any] = {fname: audit.sha256_file(root / fname) for fname in audit.REQUIRED_FILES}
    if extra_files:
        for rel, content in extra_files.items():
            fpath = root / rel
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content, encoding="utf-8")
            sha_map[rel] = audit.sha256_file(fpath)

    gold_sha, gold_count = audit.gold_tree_sha256_local(root, hash_kind=hash_kind)
    sha_map["gold_tree"] = {"sha256": gold_sha, "files": gold_count, "hash_kind": hash_kind}

    releases_json = root.parent / f"releases_{root.name}.json"
    releases_json.write_text(
        json.dumps({"releases": [{"dataset_tag": tag, "sha256": sha_map}]}),
        encoding="utf-8",
    )
    core_hashes = {fname: sha_map[fname] for fname in audit.REQUIRED_FILES} | {"gold_tree": gold_sha}
    return root, releases_json, core_hashes


def _expected_hashes(root: Path) -> dict[str, str]:
    gold_sha, _ = audit.gold_tree_sha256_local(root)
    return {fname: audit.sha256_file(root / fname) for fname in audit.REQUIRED_FILES} | {
        "gold_tree": gold_sha
    }


def _run_cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    rc = cli.main(["verify-release", *args])
    out = json.loads(capsys.readouterr().out)
    return rc, out


# ---------------------------------------------------------------------------- Positive pass cases


@pytest.mark.parametrize("hash_kind", ["file_sha256", "hf_git_blob_id"])
def test_verify_release_passes_with_releases_json(tmp_path: Path, capsys, hash_kind: str):
    rel_dir, releases_json, _ = _make_release(
        tmp_path / f"rel_{hash_kind}",
        hash_kind=hash_kind,
        extra_files={"leaderboard.md": "# Leaderboard\n", "eval.yaml": "version: 1.14.0\n"},
    )
    rc, out = _run_cli(
        [str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1", "--tolerance", "0.0"],
        capsys,
    )
    assert rc == 0
    assert out["ok"] is True
    assert out["release_tag"] == "v1.1"
    assert out["errors"] == []
    assert out["hashes"]["gold_tree"]["hash_kind"] == hash_kind
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is True
    assert out["checks"]["hashes"]["leaderboard.md"]["ok"] is True
    assert out["checks"]["hashes"]["eval.yaml"]["ok"] is True
    assert out["checks"]["leaderboard"]["max_abs_diff_pp"] == 0.0
    assert out["checks"]["leaderboard"]["recomputed_systems"] == 3
    assert out["checks"]["leaderboard"]["recomputed_headline_systems"] == 2


def test_verify_release_passes_with_explicit_expected_hashes(tmp_path: Path, capsys):
    rel_dir, _, core_hashes = _make_release(tmp_path / "rel_explicit")
    args = [str(rel_dir)]
    for fname, digest in core_hashes.items():
        args.extend(["--expected-sha256", f"{fname}={digest}"])

    rc, out = _run_cli(args, capsys)
    assert rc == 0
    assert out["ok"] is True
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is True

    # Boundary tolerance=1.0 is accepted.
    report = audit.verify_release(rel_dir, expected_hashes=core_hashes, tolerance=1.0)
    assert report["ok"] is True


def test_recompute_matches_unit_tests_summarize_on_subset_of_headline_families(tmp_path: Path):
    """When only a subset of headline families exist, headline matches `unit_tests.summarize`."""
    pages = [
        {
            "page_id": "p1",
            "document": "doc1",
            "suite": "suite_a",
            "doc_path": "pages/p1.pdf",
            "gt_path": "gold/p1.json",
            "outputs": ["html"],
        }
    ]
    gold = {
        "p1": [
            {
                "id": "t1",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "a"}},
                "settings": {},
            },
            {
                "id": "t2",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "b"}},
                "settings": {},
            },
        ]
    }
    rel_dir, releases_json, _ = _make_release(
        tmp_path / "rel_subset",
        pages=pages,
        gold_by_page=gold,
        verdicts={("OnlyTextSys", "t1"): "pass", ("OnlyTextSys", "t2"): "fail"},
    )
    direct = unit_tests.summarize(
        [
            {"page_id": "p1", "document": "doc1", "test_type": "present", "result": "pass"},
            {"page_id": "p1", "document": "doc1", "test_type": "present", "result": "fail"},
        ]
    )
    recomputed = audit.recompute_leaderboard_from_results(rel_dir / "results.parquet")
    assert len(recomputed) == 1
    assert recomputed[0]["headline"] == round(direct["score"] * 100.0, 2) == 50.0
    assert recomputed[0]["rank"] == 1
    report = audit.verify_release(rel_dir, releases_json=releases_json, release_tag="v1.1", tolerance=0.0)
    assert report["ok"] is True


# ---------------------------------------------------------------------------- Fail-closed probes (1-13)


def test_p0_01_fails_closed_without_expected_digests(tmp_path: Path, capsys):
    rel_dir, _, core_hashes = _make_release(tmp_path / "rel_p0_1")

    # Neither --releases-json nor --expected-sha256 supplied.
    rc, out = _run_cli([str(rel_dir)], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert any("no expected digests" in err for err in out["errors"])

    # Partial --expected-sha256 leaves other required files unverified -> still fails closed.
    rc, out = _run_cli(
        [str(rel_dir), "--expected-sha256", f"manifest.parquet={core_hashes['manifest.parquet']}"],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["hashes"]["results.parquet"]["ok"] is False
    assert out["checks"]["hashes"]["leaderboard.csv"]["ok"] is False

    # Passing only the 3 core files without gold_tree fails closed on both clean and tampered gold.
    file_only = {fname: core_hashes[fname] for fname in audit.REQUIRED_FILES}
    file_only_args = [
        str(rel_dir),
        *[x for k, v in file_only.items() for x in ("--expected-sha256", f"{k}={v}")],
    ]
    rc, out = _run_cli(file_only_args, capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False
    assert any("gold_tree" in err for err in out["errors"])

    p1 = rel_dir / "gold" / "p1.json"
    p1.write_text(p1.read_text(encoding="utf-8") + " ", encoding="utf-8")
    rc, out = _run_cli(file_only_args, capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False


def test_p0_02_fails_closed_when_gold_dir_deleted_or_tampered(tmp_path: Path, capsys):
    rel_dir, releases_json, core_hashes = _make_release(tmp_path / "rel_p0_2", hash_kind="hf_git_blob_id")

    # Single-byte tamper in gold/p1.json fails closed.
    p1 = rel_dir / "gold" / "p1.json"
    orig = p1.read_text(encoding="utf-8")
    p1.write_text(orig + " ", encoding="utf-8")
    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False
    p1.write_text(orig, encoding="utf-8")

    # Deleting gold/ completely fails closed for both releases.json and explicit hashes.
    shutil.rmtree(rel_dir / "gold")
    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False

    report = audit.verify_release(rel_dir, expected_hashes=core_hashes)
    assert report["ok"] is False
    assert report["checks"]["manifest_gold"]["ok"] is False


def test_p0_03_fails_closed_on_tag_without_releases_json_or_unknown_tag(tmp_path: Path, capsys):
    rel_dir, releases_json, core_hashes = _make_release(tmp_path / "rel_p0_3")

    # --tag without --releases-json (even with valid explicit hashes) fails closed and never echoes the tag.
    args = [str(rel_dir), "--tag", "v999"]
    for fname, digest in core_hashes.items():
        args.extend(["--expected-sha256", f"{fname}={digest}"])
    rc, out = _run_cli(args, capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["release_tag"] is None

    # Unknown --tag with --releases-json fails closed.
    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v999"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["release_tag"] is None


@pytest.mark.parametrize(
    "doc",
    [
        {"releases": []},
        {"releases": [{"dataset_tag": "v1.1"}]},
        {"releases": [{"dataset_tag": "v1.1", "sha256": {}}]},
    ],
    ids=["empty_releases", "missing_sha256", "empty_sha256"],
)
def test_p0_04_fails_closed_on_empty_releases_or_missing_sha256(tmp_path: Path, capsys, doc: dict[str, Any]):
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_4")
    bad_json = tmp_path / "bad_releases.json"
    bad_json.write_text(json.dumps(doc), encoding="utf-8")

    rc, out = _run_cli([str(rel_dir), "--releases-json", str(bad_json)], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["errors"]


@pytest.mark.parametrize("bad_kind", ["md5", "sha1", "", None], ids=["md5", "sha1", "blank", "none"])
def test_p0_05_fails_closed_on_unknown_gold_tree_hash_kind(tmp_path: Path, capsys, bad_kind: Any):
    rel_dir, releases_json, _ = _make_release(tmp_path / "rel_p0_5")
    doc = json.loads(releases_json.read_text(encoding="utf-8"))
    doc["releases"][0]["sha256"]["gold_tree"]["hash_kind"] = bad_kind
    releases_json.write_text(json.dumps(doc), encoding="utf-8")

    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False


@pytest.mark.parametrize("bad_score", ["nan", "NaN", "inf", "-inf", "Infinity", "not_a_number"])
def test_p0_06_rejects_non_finite_scores_in_leaderboard_csv(tmp_path: Path, capsys, bad_score: str):
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_6")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    rows[0]["headline"] = bad_score
    _write_leaderboard(lb_path, rows)
    hashes = _expected_hashes(rel_dir)

    args = [str(rel_dir)]
    for fname, digest in hashes.items():
        args.extend(["--expected-sha256", f"{fname}={digest}"])
    rc, out = _run_cli(args, capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["score_mismatches"]


@pytest.mark.parametrize(
    ("tol_val", "tol_str"),
    [
        (float("nan"), "nan"),
        (float("inf"), "inf"),
        (float("-inf"), "-inf"),
        (-0.01, "-0.01"),
        (1.01, "1.01"),
        (1e9, "1e9"),
    ],
    ids=["nan", "pos_inf", "neg_inf", "negative", "above_cap", "huge"],
)
def test_p0_07_rejects_invalid_tolerance_in_api_and_cli(tmp_path: Path, tol_val: float, tol_str: str):
    rel_dir, releases_json, _ = _make_release(tmp_path / "rel_p0_7")

    with pytest.raises(ValueError, match="tolerance"):
        audit.verify_release(rel_dir, releases_json=releases_json, tolerance=tol_val)

    with pytest.raises(ValueError, match="--tolerance"):
        cli.main(
            [
                "verify-release",
                str(rel_dir),
                "--releases-json",
                str(releases_json),
                f"--tolerance={tol_str}",
            ]
        )


@pytest.mark.parametrize("dropped_col", ["headline", "text", "tables", "layout", "format", "system"])
def test_p0_08_requires_all_score_columns_in_leaderboard_csv(tmp_path: Path, capsys, dropped_col: str):
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_8")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    kept = tuple(c for c in audit.REQUIRED_LEADERBOARD_COLUMNS if c != dropped_col)
    _write_leaderboard(lb_path, rows, columns=kept)
    hashes = _expected_hashes(rel_dir)

    args = [str(rel_dir)]
    for fname, digest in hashes.items():
        args.extend(["--expected-sha256", f"{fname}={digest}"])
    rc, out = _run_cli(args, capsys)
    assert rc == 1
    assert out["ok"] is False
    assert dropped_col in out["checks"]["leaderboard"]["missing_columns"]


def test_p0_09_requires_rank_column_non_blank_and_strict_order(tmp_path: Path, capsys):
    # 9a: Missing rank column fails closed.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_9a")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    _write_leaderboard(lb_path, rows, columns=("system", *audit.SCORE_COLUMNS))
    hashes = _expected_hashes(rel_dir)
    report = audit.verify_release(rel_dir, expected_hashes=hashes)
    assert report["ok"] is False
    assert "rank" in report["checks"]["leaderboard"]["missing_columns"]

    # 9b: Blank rank on a headline-ranked system fails closed.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_9b")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    rows[0]["rank"] = ""
    _write_leaderboard(lb_path, rows)
    hashes = _expected_hashes(rel_dir)
    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert any(m["why"] == "missing_rank" for m in out["checks"]["leaderboard"]["rank_mismatches"])

    # 9c: Unexpected rank on a no-headline system fails closed.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_9c")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    rows[-1]["rank"] = "3"
    _write_leaderboard(lb_path, rows)
    hashes = _expected_hashes(rel_dir)
    report = audit.verify_release(rel_dir, expected_hashes=hashes)
    assert report["ok"] is False
    assert any(m["why"] == "unexpected_rank" for m in report["checks"]["leaderboard"]["rank_mismatches"])

    # 9d: Strict rank agreement catches inversions smaller than tolerance (no tolerance slack on ranks).
    pages = [
        {
            "page_id": "p1",
            "document": "doc1",
            "suite": "s",
            "doc_path": "pages/p1.pdf",
            "gt_path": "gold/p1.json",
            "outputs": ["html"],
        }
    ]
    gold = {
        "p1": [
            {
                "id": f"t{i}",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": f"w{i}"}},
                "settings": {},
            }
            for i in range(1000)
        ]
    }
    # SysHi scores 90.0%, SysLo scores 89.9% (gap = 0.1pp, smaller than tolerance=0.5pp).
    verdicts = {
        **{("SysHi", f"t{i}"): ("pass" if i < 900 else "fail") for i in range(1000)},
        **{("SysLo", f"t{i}"): ("pass" if i < 899 else "fail") for i in range(1000)},
    }
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_9d", pages=pages, gold_by_page=gold, verdicts=verdicts)
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    rows[0]["rank"], rows[1]["rank"] = "2", "1"
    _write_leaderboard(lb_path, [rows[1], rows[0]])
    hashes = _expected_hashes(rel_dir)
    rc, out = _run_cli(
        [
            str(rel_dir),
            "--tolerance",
            "0.5",
            *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")],
        ],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert any(m["why"] == "out_of_order" for m in out["checks"]["leaderboard"]["rank_mismatches"])


def test_p0_10_rejects_duplicate_system_rows_in_leaderboard_csv(tmp_path: Path, capsys):
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_10")
    lb_path = rel_dir / "leaderboard.csv"
    rows = list(csv.DictReader(lb_path.open(encoding="utf-8", newline="")))
    fake_first = {
        "rank": "",
        "system": "System A",
        "headline": "99.99",
        "text": "99.99",
        "tables": "99.99",
        "layout": "99.99",
        "format": "99.99",
    }
    _write_leaderboard(lb_path, [fake_first, *rows])
    hashes = _expected_hashes(rel_dir)

    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["duplicate_systems"] == ["System A"]


def test_p0_11_rejects_empty_tables_and_invalid_or_null_verdicts(tmp_path: Path, capsys):
    # 11a: Both results.parquet and leaderboard.csv empty -> fails closed.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_11a")
    empty_schema = pq.read_schema(rel_dir / "results.parquet")
    _write_results(rel_dir / "results.parquet", [], schema=empty_schema)
    _write_leaderboard(rel_dir / "leaderboard.csv", [])
    hashes = _expected_hashes(rel_dir)
    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert any("results.parquet is empty" in e for e in out["errors"])
    assert any("leaderboard.csv is empty" in e for e in out["errors"])

    # 11b: Null verdict in results.parquet is rejected instead of dropped from denominator.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_11b")
    res_rows = pq.read_table(rel_dir / "results.parquet").to_pylist()
    res_rows[0]["result"] = None
    _write_results(rel_dir / "results.parquet", res_rows)
    hashes = _expected_hashes(rel_dir)
    with pytest.raises(ValueError, match="invalid verdict"):
        audit.recompute_leaderboard_from_results(rel_dir / "results.parquet")
    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert any("invalid verdict" in e for e in out["errors"])

    # 11c: Unknown verdict string is rejected.
    res_rows[0]["result"] = "skipped"
    _write_results(rel_dir / "results.parquet", res_rows)
    hashes = _expected_hashes(rel_dir)
    report = audit.verify_release(rel_dir, expected_hashes=hashes)
    assert report["ok"] is False
    assert any("invalid verdict" in e for e in report["errors"])


def test_p0_12_requires_leaderboard_csv_present(tmp_path: Path, capsys):
    rel_dir, releases_json, _ = _make_release(tmp_path / "rel_p0_12")
    (rel_dir / "leaderboard.csv").unlink()

    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["present"] is False
    assert out["checks"]["leaderboard"]["ok"] is False


def test_p0_13_requires_every_result_page_id_in_manifest_and_gold(tmp_path: Path, capsys):
    # 13a: Result page_id absent from manifest.parquet fails closed.
    rel_dir, _, _ = _make_release(tmp_path / "rel_p0_13a")
    res_rows = pq.read_table(rel_dir / "results.parquet").to_pylist()
    for row in res_rows:
        row["page_id"] = "ghost_page"
    _write_results(rel_dir / "results.parquet", res_rows)
    hashes = _expected_hashes(rel_dir)

    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["unknown_result_pages"] == 1
    assert out["checks"]["manifest_gold"]["ok"] is False

    # 13b: Result page_id present in manifest.parquet but missing from gold/ fails closed.
    rel_dir, _, core_hashes = _make_release(tmp_path / "rel_p0_13b")
    (rel_dir / "gold" / "p1.json").unlink()
    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in core_hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["missing_gold"] == 1
    assert out["checks"]["manifest_gold"]["ok"] is False


def test_tamper_detection_on_hashes_and_scores(tmp_path: Path, capsys):
    rel_dir, releases_json, _ = _make_release(tmp_path / "rel_tamper")

    # Tampered leaderboard.md fails hash check.
    (rel_dir / "leaderboard.csv").write_text(
        (rel_dir / "leaderboard.csv").read_text(encoding="utf-8").replace("100.0", "99.0"),
        encoding="utf-8",
    )
    rc, out = _run_cli([str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"], capsys)
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["hashes"]["leaderboard.csv"]["ok"] is False
    assert out["checks"]["leaderboard"]["score_mismatches"]


def test_verify_release_supports_hf_cache_symlinks_and_rejects_traversal(tmp_path: Path):
    rel_dir, releases_json, core_hashes = _make_release(tmp_path / "rel_symlink")
    blobs_dir = tmp_path / "blobs"
    blobs_dir.mkdir()
    for gold_file in sorted((rel_dir / "gold").glob("*.json")):
        blob = blobs_dir / f"blob_{gold_file.name}"
        blob.write_bytes(gold_file.read_bytes())
        gold_file.unlink()
        gold_file.symlink_to(blob)

    report = audit.verify_release(rel_dir, releases_json=releases_json, release_tag="v1.1", tolerance=0.0)
    assert report["ok"] is True
    assert report["checks"]["manifest_gold"]["gold_files"] == 2
    assert report["checks"]["manifest_gold"]["gold_tree_hash_ok"] is True

    # Lexical `..` traversal in expected_hashes is rejected fail-closed.
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    bad_hashes = core_hashes | {"../outside.txt": audit.sha256_file(outside)}
    bad_report = audit.verify_release(rel_dir, expected_hashes=bad_hashes)
    assert bad_report["ok"] is False
    assert bad_report["checks"]["hashes"]["../outside.txt"]["ok"] is False


def test_rejects_duplicate_result_keys_in_results_parquet(tmp_path: Path, capsys):
    rel_dir, _, _ = _make_release(tmp_path / "rel_dup_keys")
    res_rows = pq.read_table(rel_dir / "results.parquet").to_pylist()
    res_rows.append(dict(res_rows[0]))
    _write_results(rel_dir / "results.parquet", res_rows)
    hashes = _expected_hashes(rel_dir)

    with pytest.raises(ValueError, match="duplicate"):
        audit.recompute_leaderboard_from_results(rel_dir / "results.parquet")

    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert any("duplicate (system, page_id, test_id)" in err for err in out["errors"])


def test_rejects_non_utf8_leaderboard_csv_cleanly(tmp_path: Path, capsys):
    rel_dir, _, _ = _make_release(tmp_path / "rel_bad_utf8")
    (rel_dir / "leaderboard.csv").write_bytes(b"\xff\xfe\x00\x80invalid")
    hashes = _expected_hashes(rel_dir)

    rc, out = _run_cli(
        [str(rel_dir), *[x for k, v in hashes.items() for x in ("--expected-sha256", f"{k}={v}")]],
        capsys,
    )
    assert rc == 1
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["ok"] is False
    assert any("failed to read leaderboard.csv" in err for err in out["errors"])
