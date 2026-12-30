"""Unit tests for dataset release provenance, semantic diffs, Datalab-vs-field deltas, and verify-release."""

from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from omni_parse_bench import audit, cli


def _write_manifest(path: Path, rows: list[dict[str, Any]]) -> None:
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, path)


def _write_results(path: Path, rows: list[dict[str, Any]], *, with_family: bool = True) -> None:
    if not with_family:
        rows = [{k: v for k, v in r.items() if k != "family"} for r in rows]
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, path)


def _write_gold(dataset_dir: Path, page_id: str, tests: list[dict[str, Any]]) -> None:
    gold_path = dataset_dir / "gold" / f"{page_id}.json"
    gold_path.parent.mkdir(parents=True, exist_ok=True)
    gold_path.write_text(json.dumps({"tests": tests}), encoding="utf-8")


def _write_leaderboard(path: Path, rows: list[dict[str, Any]]) -> None:
    cols = ["rank", "system", "headline", "text", "tables", "layout", "format"]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: "" if r.get(c) is None else r[c] for c in cols})


def _make_synthetic_release(
    root: Path,
    *,
    tag: str,
    hf_sha: str,
    scorer_ver: str,
    opb_sha: str,
    pages: list[dict[str, Any]],
    gold_by_page: dict[str, list[dict[str, Any]]],
    verdicts: dict[tuple[str, str], str],
    with_family: bool = True,
    with_leaderboard: bool = True,
    errata_ids: list[str] | None = None,
    commits: tuple[audit.CommitRecord, ...] = (),
) -> audit.ReleaseSnapshot:
    root.mkdir(parents=True, exist_ok=True)
    _write_manifest(root / "manifest.parquet", pages)
    for pid, ts in gold_by_page.items():
        _write_gold(root, pid, ts)

    page_meta = {p["page_id"]: p for p in pages}
    systems = sorted({s for s, _ in verdicts})
    result_rows: list[dict[str, Any]] = []
    for sys_name in systems:
        for pid, ts in gold_by_page.items():
            pm = page_meta[pid]
            for t in ts:
                tid = t["id"]
                ttype = t["test_type"]
                row = {
                    "system": sys_name,
                    "reported": True,
                    "page_id": pid,
                    "document": pm["document"],
                    "suite": pm["suite"],
                    "test_id": tid,
                    "test_type": ttype,
                    "family": audit.family_for_test_type(ttype),
                    "derivation": t["derivation"],
                    "tags": t.get("tags", []),
                    "result": verdicts[(sys_name, tid)],
                    "why": "",
                }
                if with_family:
                    row["scorer_version"] = scorer_ver
                result_rows.append(row)
    _write_results(root / "results.parquet", result_rows, with_family=with_family)

    lb_path = None
    if with_leaderboard:
        lb_path = root / "leaderboard.csv"
        _write_leaderboard(lb_path, audit.recompute_leaderboard_from_results(root / "results.parquet"))

    errata_path = None
    if errata_ids:
        errata_path = root / "errata.jsonl"
        errata_path.write_text(
            "\n".join(json.dumps({"test_id": tid, "reason": "wrong_gold"}) for tid in errata_ids) + "\n",
            encoding="utf-8",
        )

    return audit.ReleaseSnapshot(
        dataset_tag=tag,
        hf_sha=hf_sha,
        manifest_path=root / "manifest.parquet",
        results_path=root / "results.parquet",
        leaderboard_csv_path=lb_path,
        errata_path=errata_path,
        dataset_dir=root,
        scorer_ver=scorer_ver,
        opb_sha=opb_sha,
        commits=commits,
        created_at=commits[-1].created_at if commits else "2026-01-15T00:00:00+00:00",
    )


def test_commit_classification_and_lfs_chunk_collapsing():
    assert audit.classify_commit("Card: drop the latency chart") == "cosmetic"
    assert audit.classify_commit("Link the arXiv paper and cite it") == "cosmetic"
    assert audit.classify_commit("Add eval.yaml (benchmark registration) (#10)") == "cosmetic"
    assert (
        audit.classify_commit("Regrade the v1.0 leaderboard with omni-parse-bench 1.10.6: results.parquet")
        == "results-only"
    )
    assert audit.classify_commit("Datalab scores (#9)") == "results-only"
    assert (
        audit.classify_commit(
            "Add Surya OCR 2.5: 85.9 on opb-public (card row, per-test verdicts, params chart)"
        )
        == "results-only"
    )
    assert (
        audit.classify_commit(
            "OmniParseBench v1.1: 57,697 tests on 4,532 pages, scorer omni-parse-bench 1.13.2"
        )
        == "gold/data"
    )
    assert audit.classify_commit("manifest.parquet: add outputs column") == "gold/data"

    # Changed paths take strict precedence over title wording.
    assert audit.classify_commit("minor tweak", changed_paths=["gold/p1.json"]) == "gold/data"
    assert (
        audit.classify_commit("minor tweak", changed_paths=["results.parquet", "README.md"]) == "results-only"
    )
    assert (
        audit.classify_commit("scores wording", changed_paths=["README.md", "assets/fig.png"]) == "cosmetic"
    )

    # Multi-part LFS chunks collapse cleanly onto the base commit.
    base_title = "OmniParseBench v1.1: 57,697 tests on 4,532 pages, scorer omni-parse-bench 1.13.2"
    raw = [
        audit.CommitRecord("c00", "2026-02-01T10:00:00+00:00", base_title),
        *[
            audit.CommitRecord(f"c{i:02d}", f"2026-02-01T10:{i:02d}:00+00:00", f"{base_title} (part {i})")
            for i in range(2, 17)
        ],
        audit.CommitRecord("c99", "2026-02-01T11:00:00+00:00", "Card: neutral leaderboard figure"),
    ]
    summary = audit.summarize_commits(list(reversed(raw)))
    assert summary["raw_commit_count"] == 17
    assert summary["logical_commit_count"] == 2
    assert summary["collapsed_lfs_chunks"] == 15
    assert summary["category_counts"] == {"gold/data": 1, "results-only": 0, "cosmetic": 1}
    assert summary["commits"][0]["commit_id"] == "c00"
    assert summary["commits"][0]["last_commit_id"] == "c16"
    assert summary["commits"][0]["collapsed_chunks"] == 15

    non_cosmetic = audit.summarize_commits(raw, include_cosmetic=False)
    assert len(non_cosmetic["commits"]) == 1
    assert non_cosmetic["commits"][0]["category"] == "gold/data"


def test_releases_audit_semantic_diff_and_changelog(tmp_path):
    pages_v10 = [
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
            "suite": "suite_old",
            "doc_path": "pages/p2.pdf",
            "gt_path": "gold/p2.json",
            "outputs": ["html"],
        },
    ]
    gold_v10 = {
        "p1": [
            {
                "id": "t_keep",
                "test_type": "present",
                "output_type": "html",
                "derivation": "human_review",
                "tags": ["eng"],
                "args": {"content": {"text": "alpha"}},
                "settings": {},
            },
            {
                "id": "t_edit",
                "test_type": "table_cell",
                "output_type": "html",
                "derivation": "human_review",
                "tags": ["table"],
                "args": {"cell": {"text": "10"}},
                "settings": {},
            },
            {
                "id": "t_lay",
                "test_type": "layout_kind",
                "output_type": "blocks",
                "derivation": "human_review",
                "tags": [],
                "args": {"kind": "heading"},
                "settings": {},
            },
        ],
        "p2": [
            {
                "id": "t_drop",
                "test_type": "order",
                "output_type": "html",
                "derivation": "text_layer",
                "tags": ["eng"],
                "args": {"before": {"text": "a"}, "after": {"text": "b"}},
                "settings": {},
            }
        ],
    }
    verdicts_v10 = {
        ("Datalab accurate", "t_keep"): "fail",
        ("Datalab accurate", "t_edit"): "pass",
        ("Datalab accurate", "t_lay"): "pass",
        ("Datalab accurate", "t_drop"): "pass",
        ("Gemini 4 Argon", "t_keep"): "pass",
        ("Gemini 4 Argon", "t_edit"): "fail",
        ("Gemini 4 Argon", "t_lay"): "pass",
        ("Gemini 4 Argon", "t_drop"): "fail",
    }

    pages_v11 = [
        {
            "page_id": "p1",
            "document": "doc1",
            "suite": "suite_a",
            "doc_path": "pages/p1.pdf",
            "gt_path": "gold/p1.json",
            "outputs": ["blocks", "html"],
        },
        {
            "page_id": "p3",
            "document": "doc3",
            "suite": "suite_new",
            "doc_path": "pages/p3.pdf",
            "gt_path": "gold/p3.json",
            "outputs": ["blocks", "html"],
        },
    ]
    gold_v11 = {
        "p1": [
            gold_v10["p1"][0],
            gold_v10["p1"][1] | {"args": {"cell": {"text": "10.0"}}},  # edited content!
            gold_v10["p1"][2],
        ],
        "p3": [
            {
                "id": "t_new_txt",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": ["eng"],
                "args": {"content": {"text": "beta"}},
                "settings": {},
            },
            {
                "id": "t_new_fmt",
                "test_type": "format",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "gamma"}},
                "settings": {},
            },
        ],
    }
    verdicts_v11 = {
        ("Datalab accurate", "t_keep"): "pass",  # F->P
        ("Datalab accurate", "t_edit"): "pass",
        ("Datalab accurate", "t_lay"): "pass",
        ("Datalab accurate", "t_new_txt"): "pass",
        ("Datalab accurate", "t_new_fmt"): "pass",
        ("Gemini 4 Argon", "t_keep"): "fail",  # P->F
        ("Gemini 4 Argon", "t_edit"): "pass",  # F->P
        ("Gemini 4 Argon", "t_lay"): "pass",
        ("Gemini 4 Argon", "t_new_txt"): "fail",
        ("Gemini 4 Argon", "t_new_fmt"): "fail",
    }

    snap10 = _make_synthetic_release(
        tmp_path / "v1.0",
        tag="v1.0",
        hf_sha="510573fa73f3e5f974ea616d57dcc93db9fe9596",
        scorer_ver="1.10.6",
        opb_sha="58d27dd0897df9da2d5b292eb184efe5f245ecd1",
        pages=pages_v10,
        gold_by_page=gold_v10,
        verdicts=verdicts_v10,
        with_family=False,
        with_leaderboard=False,
        commits=(audit.CommitRecord("510573fa73", "2026-01-15T12:00:00+00:00", "Omni Parse Bench"),),
    )
    snap11 = _make_synthetic_release(
        tmp_path / "v1.1",
        tag="v1.1",
        hf_sha="d4f88d2bee95e4b13a5037d91048e3d4861799d8",
        scorer_ver="1.13.2",
        opb_sha="c60dd2aa606f9bd6a128dcfe1895ebd232a57402",
        pages=pages_v11,
        gold_by_page=gold_v11,
        verdicts=verdicts_v11,
        with_family=True,
        with_leaderboard=True,
        errata_ids=["t_new_txt"],
        commits=(
            audit.CommitRecord(
                "5ab93fca78",
                "2026-02-20T10:00:00+00:00",
                "OmniParseBench v1.1: 5 tests on 2 pages, scorer omni-parse-bench 1.13.2",
            ),
            audit.CommitRecord(
                "84cedb8e0c",
                "2026-02-20T10:01:00+00:00",
                "OmniParseBench v1.1: 5 tests on 2 pages, scorer omni-parse-bench 1.13.2 (part 2)",
            ),
            audit.CommitRecord(
                "d4f88d2bee",
                "2026-02-20T11:00:00+00:00",
                "Card: neutral leaderboard figure",
            ),
        ),
    )

    doc = audit.build_releases_audit([snap10, snap11])
    assert doc["schema_version"] == audit.SCHEMA_VERSION
    assert len(doc["releases"]) == 2
    assert doc["releases"][0]["provenance"] == {
        "dataset_tag": "v1.0",
        "hf_sha": "510573fa73f3e5f974ea616d57dcc93db9fe9596",
        "scorer_ver": "1.10.6",
        "opb_sha": "58d27dd0897df9da2d5b292eb184efe5f245ecd1",
    }
    assert len(doc["releases"][1]["sha256"]["manifest.parquet"]) == 64
    assert len(doc["releases"][1]["sha256"]["results.parquet"]) == 64
    assert doc["releases"][1]["sha256"]["gold_tree"]["files"] == 2

    tr = doc["transitions"][0]
    assert tr["edit_comparison_basis"] == "gold_json_content"
    assert tr["pages"]["added"] == 1
    assert tr["pages"]["removed"] == 1
    assert tr["pages"]["retained"] == 1
    assert tr["pages"]["gold_files_modified"] == 1
    assert tr["pages"]["suites_added"] == ["suite_new"]
    assert tr["pages"]["suites_removed"] == ["suite_old"]
    assert tr["tests"]["added"] == 2
    assert tr["tests"]["removed"] == 1
    assert tr["tests"]["retained"] == 3
    assert tr["tests"]["edited"] == 1
    assert tr["tests"]["quarantined"] == 1
    assert tr["tests"]["by_family"]["tables"]["edited"] == 1
    assert tr["tests"]["by_family"]["format"]["added"] == 1
    assert tr["tests"]["by_suite"]["suite_new"]["quarantined"] == 1
    assert tr["commits"]["collapsed_lfs_chunks"] == 1
    assert tr["commits"]["category_counts"] == {"gold/data": 1, "results-only": 0, "cosmetic": 1}

    # Determinism: rendering twice produces byte-identical Markdown.
    delta_matched = audit.delta_from_results_parquet(
        snap10.results_path, snap11.results_path, old_label="v1.0", new_label="v1.1", mode="matched_tests"
    )
    md1 = audit.render_hf_changelog(doc, delta_reports_by_transition={"v1.0->v1.1": [delta_matched]})
    md2 = audit.render_hf_changelog(doc, delta_reports_by_transition={"v1.0->v1.1": [delta_matched]})
    assert md1 == md2
    assert "510573fa73f3e5f974ea616d57dcc93db9fe9596" in md1
    assert "Symmetric Datalab-vs-Field Delta" in md1
    assert "| `tables` | 1 | 1 | +0 | -0 | 1 | 1 | 0 | 0 |" in md1


def test_symmetric_delta_from_results_parquet_and_diff_grades(tmp_path):
    # Two Datalab systems + two Field systems + one no-layout system.
    tests = [
        ("p1", "t1", "present", "text"),
        ("p1", "t2", "table_cell", "tables"),
        ("p1", "t3", "layout_kind", "layout"),
    ]
    old_verdicts = {
        "Datalab accurate": {"t1": "fail", "t2": "pass", "t3": "pass"},  # 66.67
        "chandra-ocr-2": {"t1": "pass", "t2": "fail", "t3": "pass"},  # 66.67
        "Gemini 4 Argon": {"t1": "pass", "t2": "pass", "t3": "fail"},  # 66.67
        "dots.mocr": {"t1": "pass", "t2": "pass", "t3": "pass"},  # 100.0
        "OCRia-1": {"t1": "fail", "t2": "pass", "t3": "unsupported"},  # no headline
    }
    new_verdicts = {
        "Datalab accurate": {"t1": "pass", "t2": "pass", "t3": "pass"},  # 100.0 (+33.33, 1 F->P)
        "chandra-ocr-2": {"t1": "pass", "t2": "fail", "t3": "pass"},  # 66.67 (0.0)
        "Gemini 4 Argon": {"t1": "pass", "t2": "pass", "t3": "pass"},  # 100.0 (+33.33, 1 F->P)
        "dots.mocr": {"t1": "fail", "t2": "pass", "t3": "pass"},  # 66.67 (-33.33, 1 P->F)
        "OCRia-1": {"t1": "pass", "t2": "pass", "t3": "unsupported"},  # no headline, 1 F->P
    }

    def dump(path: Path, vmap: dict[str, dict[str, str]]) -> None:
        rows = []
        for s, tm in vmap.items():
            for pid, tid, tt, fam in tests:
                rows.append(
                    {
                        "system": s,
                        "reported": True,
                        "page_id": pid,
                        "document": "d1",
                        "suite": "s1",
                        "test_id": tid,
                        "test_type": tt,
                        "family": fam,
                        "derivation": "human_review",
                        "tags": [],
                        "result": tm[tid],
                        "why": "",
                        "scorer_version": "1.13.2",
                    }
                )
        _write_results(path, rows)

    old_p = tmp_path / "old.parquet"
    new_p = tmp_path / "new.parquet"
    dump(old_p, old_verdicts)
    dump(new_p, new_verdicts)

    rep = audit.delta_from_results_parquet(
        old_p, new_p, old_label="v1.0", new_label="v1.1", mode="matched_tests"
    )
    dl = rep["summary"]["datalab"]
    fl = rep["summary"]["non_datalab"]

    assert dl["n_systems_total"] == 2
    assert dl["n_systems_with_delta"] == 2
    assert dl["mean_delta"] == pytest.approx(16.6667, abs=1e-3)
    assert dl["max_delta"] == pytest.approx(33.3333, abs=1e-3)
    assert dl["max_delta_system"] == "Datalab accurate"
    assert dl["f_to_p"] == 1
    assert dl["p_to_f"] == 0

    # Non-Datalab has 3 systems (2 with headline delta + OCRia-1 without headline, whose F->P still counts).
    assert fl["n_systems_total"] == 3
    assert fl["n_systems_with_delta"] == 2
    assert fl["mean_delta"] == pytest.approx(0.0, abs=1e-3)
    assert fl["max_delta"] == pytest.approx(33.3333, abs=1e-3)
    assert fl["min_delta"] == pytest.approx(-33.3333, abs=1e-3)
    assert fl["f_to_p"] == 2
    assert fl["p_to_f"] == 1
    assert rep["summary"]["datalab_minus_field_mean_delta"] == pytest.approx(16.6667, abs=1e-3)

    # Also test `bench diff-grades` JSON directory ingestion.
    dg_dir = tmp_path / "diff_grades"
    dg_dir.mkdir()
    (dg_dir / "Datalab accurate.json").write_text(
        json.dumps(
            {
                "old_ver": "1.13.2",
                "new_ver": "1.14.0",
                "compared": 1000,
                "f_to_p": 12,
                "p_to_f": 2,
                "net": 10,
                "same_pass": 900,
                "same_fail": 86,
            }
        ),
        encoding="utf-8",
    )
    (dg_dir / "Gemini 4 Argon.json").write_text(
        json.dumps(
            {
                "old_ver": "1.13.2",
                "new_ver": "1.14.0",
                "compared": 1000,
                "f_to_p": 8,
                "p_to_f": 3,
                "net": 5,
                "same_pass": 910,
                "same_fail": 79,
            }
        ),
        encoding="utf-8",
    )
    loaded = audit.load_diff_grades_dir(dg_dir)
    dg_rep = audit.delta_from_diff_grades(loaded)
    assert dg_rep["old_label"] == "1.13.2"
    assert dg_rep["new_label"] == "1.14.0"
    assert dg_rep["summary"]["datalab"]["mean_delta"] == pytest.approx(1.0, abs=1e-4)
    assert dg_rep["summary"]["non_datalab"]["mean_delta"] == pytest.approx(0.5, abs=1e-4)
    assert dg_rep["summary"]["datalab_minus_field_mean_delta"] == pytest.approx(0.5, abs=1e-4)
    md = audit.render_delta_table_markdown(dg_rep)
    assert "| Datalab | 1 / 1 | +1.00 |" in md
    assert "| Non-Datalab (Field) | 1 / 1 | +0.50 |" in md


def test_verify_release_cli_and_tamper_detection(tmp_path, capsys):
    pages = [
        {
            "page_id": "p1",
            "document": "doc1",
            "suite": "suite_a",
            "doc_path": "pages/p1.pdf",
            "gt_path": "gold/p1.json",
            "outputs": ["blocks", "html"],
        }
    ]
    gold = {
        "p1": [
            {
                "id": "t1",
                "test_type": "present",
                "output_type": "html",
                "derivation": "human_review",
                "tags": [],
                "args": {"content": {"text": "x"}},
                "settings": {},
            },
            {
                "id": "t2",
                "test_type": "table_cell",
                "output_type": "html",
                "derivation": "human_review",
                "tags": [],
                "args": {"cell": {"text": "1"}},
                "settings": {},
            },
            {
                "id": "t3",
                "test_type": "layout_kind",
                "output_type": "blocks",
                "derivation": "human_review",
                "tags": [],
                "args": {"kind": "text"},
                "settings": {},
            },
            {
                "id": "t4",
                "test_type": "format",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "y"}},
                "settings": {},
            },
        ]
    }
    verdicts = {
        ("Gemini 4 Argon", "t1"): "pass",
        ("Gemini 4 Argon", "t2"): "pass",
        ("Gemini 4 Argon", "t3"): "pass",
        ("Gemini 4 Argon", "t4"): "fail",
        ("Datalab accurate", "t1"): "pass",
        ("Datalab accurate", "t2"): "fail",
        ("Datalab accurate", "t3"): "pass",
        ("Datalab accurate", "t4"): "pass",
        ("OCRia-1", "t1"): "pass",
        ("OCRia-1", "t2"): "pass",
        ("OCRia-1", "t3"): "unsupported",
        ("OCRia-1", "t4"): "pass",
    }

    rel_dir = tmp_path / "release_v11"
    snap = _make_synthetic_release(
        rel_dir,
        tag="v1.1",
        hf_sha="d4f88d2bee95e4b13a5037d91048e3d4861799d8",
        scorer_ver="1.13.2",
        opb_sha="c60dd2aa606f9bd6a128dcfe1895ebd232a57402",
        pages=pages,
        gold_by_page=gold,
        verdicts=verdicts,
        with_family=True,
        with_leaderboard=True,
    )
    audit_doc = audit.build_releases_audit([snap])
    releases_json = tmp_path / "releases.json"
    releases_json.write_text(json.dumps(audit_doc), encoding="utf-8")

    # 1. Clean release passes `opb verify-release`.
    rc = cli.main(["verify-release", str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["checks"]["leaderboard"]["max_abs_diff_pp"] == 0.0
    assert out["checks"]["leaderboard"]["recomputed_headline_systems"] == 2
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is True

    # 2. Tampering with leaderboard.csv score fails verification.
    lb_path = rel_dir / "leaderboard.csv"
    orig_lb = lb_path.read_text(encoding="utf-8")
    lb_path.write_text(orig_lb.replace("66.67", "99.99"), encoding="utf-8")
    rc = cli.main(["verify-release", str(rel_dir)])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["score_mismatches"]

    # 3. Swapping rank ordering fails verification.
    swapped = orig_lb.splitlines()
    # Swap rank 1 and rank 2 values in CSV so lower headline has rank 1.
    r1 = swapped[1].split(",")
    r2 = swapped[2].split(",")
    r1[0], r2[0] = "2", "1"
    lb_path.write_text(
        "\n".join([swapped[0], ",".join(r2), ",".join(r1), *swapped[3:]]) + "\n", encoding="utf-8"
    )
    rc = cli.main(["verify-release", str(rel_dir)])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["leaderboard"]["rank_mismatches"]

    # Restore clean leaderboard and test manifest SHA-256 tamper detection.
    lb_path.write_text(orig_lb, encoding="utf-8")
    rc = cli.main(
        [
            "verify-release",
            str(rel_dir),
            "--expected-sha256",
            "manifest.parquet=0000000000000000000000000000000000000000000000000000000000000000",
        ]
    )
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["hashes"]["manifest.parquet"]["ok"] is False

    # Missing gold file fails verification.
    (rel_dir / "gold" / "p1.json").unlink()
    rc = cli.main(["verify-release", str(rel_dir)])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["missing_gold"] == 1


def test_verify_release_checks_hf_git_blob_id_gold_tree_and_tamper(tmp_path, capsys):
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
                "derivation": "human_review",
                "tags": [],
                "args": {"content": {"text": "hello"}},
                "settings": {},
            }
        ]
    }
    rel_dir = tmp_path / "rel"
    snap = _make_synthetic_release(
        rel_dir,
        tag="v1.1",
        hf_sha="d4f88d2bee95e4b13a5037d91048e3d4861799d8",
        scorer_ver="1.13.2",
        opb_sha="c60dd2aa606f9bd6a128dcfe1895ebd232a57402",
        pages=pages,
        gold_by_page=gold,
        verdicts={("Datalab accurate", "t1"): "pass"},
        with_family=True,
        with_leaderboard=True,
    )
    hf_entries = [("gold/p1.json", audit.git_blob_oid(rel_dir / "gold" / "p1.json"))]
    hf_snap = audit.ReleaseSnapshot(
        dataset_tag=snap.dataset_tag,
        hf_sha=snap.hf_sha,
        manifest_path=snap.manifest_path,
        results_path=snap.results_path,
        leaderboard_csv_path=snap.leaderboard_csv_path,
        gold_tree_entries=hf_entries,
        gold_tree_hash_kind="hf_git_blob_id",
        scorer_ver=snap.scorer_ver,
        opb_sha=snap.opb_sha,
    )
    releases_json = tmp_path / "releases_hf.json"
    releases_json.write_text(json.dumps(audit.build_releases_audit([hf_snap])), encoding="utf-8")

    # Clean local gold matches HF git blob_id gold_tree digest.
    rc = cli.main(["verify-release", str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is True
    assert out["hashes"]["gold_tree"]["hash_kind"] == "hf_git_blob_id"

    # Single-byte tamper in gold/p1.json fails verification cleanly.
    p1 = rel_dir / "gold" / "p1.json"
    p1.write_text(p1.read_text(encoding="utf-8") + " ", encoding="utf-8")
    rc = cli.main(["verify-release", str(rel_dir), "--releases-json", str(releases_json), "--tag", "v1.1"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["manifest_gold"]["gold_tree_hash_ok"] is False


def test_classify_1_14_0_sync_and_verify_extra_leaderboard_files_and_staged_errata(tmp_path, capsys):
    assert (
        audit.classify_commit(
            "Sync secondary leaderboard, cohort parquets, eval.yaml, and charts to omni-parse-bench 1.14.0"
        )
        == "results-only"
    )
    assert (
        audit.classify_commit(
            "Refresh OPB v1.1 (1.14.0) leaderboard and results.parquet "
            "for parser upgrades and Gemini 3.8 Flash"
        )
        == "results-only"
    )
    assert (
        audit.classify_commit("Card: neutral leaderboard figure; mark Datalab rows instead of bolding them")
        == "cosmetic"
    )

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
                "derivation": "human_review",
                "tags": [],
                "args": {"content": {"text": "hello"}},
                "settings": {},
            }
        ]
    }
    rel_dir = tmp_path / "rel"
    snap = _make_synthetic_release(
        rel_dir,
        tag="main",
        hf_sha="ceded60b32aa5e705166472ad5c188e3003dffa6",
        scorer_ver="1.14.0",
        opb_sha="0977090fb53c8296256c4a186107da8ffb882164",
        pages=pages,
        gold_by_page=gold,
        verdicts={("Datalab accurate", "t1"): "pass"},
        with_family=True,
        with_leaderboard=True,
    )
    lb_md = rel_dir / "leaderboard.md"
    lb_md.write_text("# Leaderboard\n", encoding="utf-8")
    eval_yaml = rel_dir / "eval.yaml"
    eval_yaml.write_text("version: 1.14.0\n", encoding="utf-8")
    staged_errata = tmp_path / "errata.jsonl"
    staged_errata.write_text(
        json.dumps({"test_id": "t1", "suite": "suite_a", "category": "wrong_gold", "action": "quarantine"})
        + "\n",
        encoding="utf-8",
    )

    rich_snap = dataclasses.replace(
        snap,
        extra_files=(("eval.yaml", eval_yaml), ("leaderboard.md", lb_md)),
    )
    audit_doc = audit.build_releases_audit([rich_snap], staged_errata_path=staged_errata)
    assert "leaderboard.md" in audit_doc["releases"][0]["sha256"]
    assert "eval.yaml" in audit_doc["releases"][0]["sha256"]
    assert audit_doc["staged_errata"]["count"] == 1
    assert audit_doc["staged_errata"]["mutates_frozen_v1_1"] is False
    assert "errata.jsonl" not in audit_doc["releases"][0]["sha256"]

    md = audit.render_hf_changelog(audit_doc)
    assert "Staged Errata Ledger" in md
    assert "`leaderboard.md` SHA-256:" in md

    releases_json = tmp_path / "releases.json"
    releases_json.write_text(json.dumps(audit_doc), encoding="utf-8")

    # Clean live snapshot passes even without errata.jsonl on disk.
    rc = cli.main(["verify-release", str(rel_dir), "--releases-json", str(releases_json), "--tag", "main"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["checks"]["hashes"]["leaderboard.md"]["ok"] is True
    assert out["checks"]["hashes"]["eval.yaml"]["ok"] is True

    # Tampering with leaderboard.md fails verification.
    lb_md.write_text("# Tampered\n", encoding="utf-8")
    rc = cli.main(["verify-release", str(rel_dir), "--releases-json", str(releases_json), "--tag", "main"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["checks"]["hashes"]["leaderboard.md"]["ok"] is False
