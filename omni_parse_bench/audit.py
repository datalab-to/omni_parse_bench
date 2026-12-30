"""Fail-closed verification of dataset release directories (`opb verify-release`)."""

from __future__ import annotations

import collections
import csv
import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from omni_parse_bench import vocab
from omni_parse_bench.scorers import unit_tests

REQUIRED_FILES = ("manifest.parquet", "results.parquet", "leaderboard.csv")
FAMILY_COLUMNS = ("text", "tables", "layout", "format")
SCORE_COLUMNS = ("headline", *FAMILY_COLUMNS)
REQUIRED_LEADERBOARD_COLUMNS = ("rank", "system", *SCORE_COLUMNS)
VALID_VERDICTS = frozenset({"pass", "fail", "unsupported"})
SUPPORTED_GOLD_HASH_KINDS = frozenset({"file_sha256", "hf_git_blob_id"})
MAX_TOLERANCE_PP = 1.0


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def git_blob_oid(path: Path) -> str:
    raw = path.read_bytes()
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def gold_tree_sha256_from_entries(entries: Iterable[tuple[str, str]]) -> str:
    h = hashlib.sha256()
    for rel_path, digest in sorted(entries):
        h.update(f"{rel_path}\t{digest}\n".encode())
    return h.hexdigest()


def gold_tree_sha256_local(dataset_dir: Path, *, hash_kind: str = "file_sha256") -> tuple[str, int]:
    if hash_kind not in SUPPORTED_GOLD_HASH_KINDS:
        raise ValueError(f"unsupported gold_tree hash_kind: {hash_kind!r}")
    root, gold_dir = Path(dataset_dir), Path(dataset_dir) / "gold"
    if not gold_dir.is_dir():
        raise FileNotFoundError(f"{gold_dir}: missing gold directory")
    hasher = git_blob_oid if hash_kind == "hf_git_blob_id" else sha256_file
    files = sorted(p for p in gold_dir.rglob("*.json") if p.is_file())
    return gold_tree_sha256_from_entries((p.relative_to(root).as_posix(), hasher(p)) for p in files), len(
        files
    )


def _safe_path(root: Path, rel_path: str) -> Path | None:
    """Reject absolute or `..`-escaping paths while preserving HF Hub cache symlinks."""
    rel = Path(rel_path)
    return None if not rel_path or rel.is_absolute() or ".." in rel.parts else root / rel


def _read_parquet(
    path: Path, required: tuple[str, ...], optional: tuple[str, ...] = ()
) -> tuple[Any | None, str | None]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    try:
        names = set(pq.read_schema(path).names)
        if missing := [c for c in required if c not in names]:
            return None, f"{path.name} missing required column(s): {missing}"
        return pq.read_table(path, columns=[*required, *(c for c in optional if c in names)]), None
    except (pa.ArrowInvalid, OSError) as exc:
        return None, f"failed to read {path.name}: {exc}"


def _scale_pct(val: float | None, label: str, errors: list[str]) -> float | None:
    if val is None:
        return None
    pct = val * 100.0
    if not math.isfinite(pct):
        errors.append(f"non-finite recomputed {label}")
        return None
    return pct


def _read_results(results_path: Path) -> tuple[list[dict[str, Any]], set[str], list[str]]:
    import pyarrow as pa
    import pyarrow.compute as pc

    table, err = _read_parquet(
        results_path, ("system", "page_id", "test_id", "test_type", "result"), ("family",)
    )
    if err or table is None:
        return [], set(), [err or "failed to read results.parquet"]
    if table.num_rows == 0:
        return [], set(), ["results.parquet is empty"]

    errors: list[str] = []
    raw_pids = pc.unique(table["page_id"]).to_pylist()
    page_ids = {p for p in raw_pids if isinstance(p, str) and p.strip()}
    if len(page_ids) != len(raw_pids):
        errors.append("results.parquet contains null or blank page_id value(s)")

    tid_col = table["test_id"]
    if not (pa.types.is_string(tid_col.type) or pa.types.is_large_string(tid_col.type)):
        errors.append("results.parquet test_id column must be string")
    elif pc.any(pc.or_(pc.is_null(tid_col), pc.equal(pc.utf8_trim_whitespace(tid_col), ""))).as_py():
        errors.append("results.parquet contains null or blank test_id value(s)")

    dup_keys = table.num_rows - table.group_by(["system", "page_id", "test_id"]).aggregate([]).num_rows
    if dup_keys:
        errors.append(f"results.parquet contains {dup_keys} duplicate (system, page_id, test_id) row(s)")

    has_fam = "family" in table.schema.names
    cols = ["system", "test_type", "result", *(["family"] if has_fam else [])]
    bad_sys, bad_types, bad_verdicts, bad_fams = 0, set(), set(), []
    by_sys: dict[str, dict[str, Any]] = {}
    for row in table.group_by(cols).aggregate([([], "count_all")]).to_pylist():
        sys_name, ttype, verdict, n = row["system"], row["test_type"], row["result"], int(row["count_all"])
        if not isinstance(sys_name, str) or not sys_name.strip():
            bad_sys += n
        elif not isinstance(ttype, str) or ttype not in vocab.FAMILIES:
            bad_types.add(ttype)
        elif not isinstance(verdict, str) or verdict not in VALID_VERDICTS:
            bad_verdicts.add(verdict)
        elif has_fam and row["family"] != vocab.FAMILIES[ttype]:
            bad_fams.append((ttype, row["family"], vocab.FAMILIES[ttype]))
        else:
            fam = vocab.FAMILIES[ttype]
            bucket = by_sys.setdefault(sys_name, {"per_family": {}, "unsupported": collections.Counter()})
            if verdict == "unsupported":
                bucket["unsupported"][fam] += n
            else:
                pf = bucket["per_family"].setdefault(fam, {"tests": 0, "passed": 0})
                pf["tests"] += n
                pf["passed"] += n if verdict == "pass" else 0

    errors.extend(
        msg
        for cond, msg in (
            (bad_sys, f"results.parquet has {bad_sys} row(s) with null or blank system"),
            (bad_types, f"results.parquet has invalid test_type(s): {sorted(map(repr, bad_types))[:5]}"),
            (bad_verdicts, f"results.parquet has invalid verdict(s): {sorted(map(repr, bad_verdicts))[:5]}"),
            (bad_fams, f"results.parquet has {len(bad_fams)} family mismatch(es), e.g. {bad_fams[:3]}"),
        )
        if cond
    )

    scorer = unit_tests.UnitTests()
    ranked, unranked = [], []
    for sys_name, counts in sorted(by_sys.items()):
        line = {"row": {"document": "_"}, "per_family": counts["per_family"]}
        if counts["unsupported"]:
            line["unsupported"] = dict(counts["unsupported"])
        summary = scorer.summarize([line])
        hl = _scale_pct(summary["score"], f"headline for {sys_name!r}", errors)
        rec: dict[str, Any] = {
            "system": sys_name,
            "headline": round(hl, 2) if hl is not None else None,
            "headline_exact": hl,
        }
        for fam in FAMILY_COLUMNS:
            raw = summary["families"][fam]["score"] if fam in summary["families"] else None
            pct = _scale_pct(raw, f"{fam} for {sys_name!r}", errors)
            rec[fam] = round(pct, 2) if pct is not None else None
        (ranked if hl is not None else unranked).append(rec)

    ranked.sort(key=lambda r: (-(r["headline_exact"] or 0.0), r["system"]))
    for idx, rec in enumerate(ranked, start=1):
        rec["rank"] = idx
    unranked.sort(key=lambda r: (-(r["text"] or 0.0), r["system"]))
    for rec in unranked:
        rec["rank"] = None
    return ranked + unranked, page_ids, errors


def recompute_leaderboard_from_results(results_path: Path) -> list[dict[str, Any]]:
    """Recompute system scores and headline ranks from `results.parquet` via `UnitTests.summarize`."""
    rows, _, errors = _read_results(Path(results_path))
    if errors:
        raise ValueError("; ".join(errors))
    return rows


def _load_release_entry(
    releases_json: Path, release_tag: str | None, errors: list[str]
) -> dict[str, Any] | None:
    try:
        doc = json.loads(Path(releases_json).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"failed to read releases_json {releases_json}: {exc}")
        return None
    rels = doc.get("releases") if isinstance(doc, dict) else None
    if not isinstance(rels, list) or not rels:
        errors.append(f"{releases_json}: contains no releases")
        return None
    if release_tag is None:
        if isinstance(rels[-1], dict):
            return rels[-1]
        errors.append(f"{releases_json}: invalid release entry")
        return None
    hits = [r for r in rels if isinstance(r, dict) and r.get("dataset_tag") == release_tag]
    if len(hits) == 1:
        return hits[0]
    why = "not found" if not hits else "duplicated"
    errors.append(f"release tag {release_tag!r} {why} in {releases_json}")
    return None


def _resolve_expected_digests(
    releases_json: Path | None, release_tag: str | None, expected_hashes: Mapping[str, str] | None
) -> tuple[dict[str, str], dict[str, Any] | None, str | None, list[str]]:
    errors, want_hashes, want_gold, matched_tag = [], {}, None, None
    if release_tag is not None and releases_json is None:
        errors.append(f"release tag {release_tag!r} requires --releases-json")
    if releases_json is None and not expected_hashes:
        errors.append("no expected digests provided: pass --releases-json or --expected-sha256")
        return want_hashes, want_gold, matched_tag, errors

    if releases_json is not None and (matched := _load_release_entry(releases_json, release_tag, errors)):
        tag = matched.get("dataset_tag")
        matched_tag = str(tag) if tag is not None else None
        raw_sha = matched.get("sha256")
        if not isinstance(raw_sha, dict) or not raw_sha:
            errors.append(f"release {matched_tag!r} in {releases_json} has no sha256 digests")
        else:
            for k, v in raw_sha.items():
                if k == "gold_tree" and isinstance(v, dict):
                    want_gold = v
                elif k == "gold_tree" and isinstance(v, str) and v.strip():
                    want_gold = {"sha256": v.strip(), "hash_kind": "file_sha256"}
                elif isinstance(v, str) and v.strip():
                    want_hashes[str(k)] = v.strip().lower()
                else:
                    errors.append(f"invalid sha256 digest for {k!r} in releases_json")

    for k, v in (expected_hashes or {}).items():
        key, val = str(k).strip(), str(v).strip()
        if not key or not val:
            errors.append(f"invalid expected sha256 entry: {k!r}={v!r}")
        elif key == "gold_tree":
            want_gold = {"sha256": val.lower(), "hash_kind": "file_sha256"}
        else:
            want_hashes[key] = val.lower()

    if not want_hashes and want_gold is None and not errors:
        errors.append("no expected sha256 digests to verify")
    return want_hashes, want_gold, matched_tag, errors


def _verify_hashes(
    root: Path, want_hashes: Mapping[str, str], errors: list[str]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    computed, results = {}, {}
    for fname in REQUIRED_FILES:
        if (root / fname).is_file():
            computed[fname] = sha256_file(root / fname)
        else:
            errors.append(f"missing required file: {fname}")
    for fname in sorted(set(want_hashes) - set(computed)):
        safe = _safe_path(root, fname)
        if safe is None:
            errors.append(f"unsafe expected file path: {fname!r}")
            results[fname] = {"actual": None, "expected": want_hashes[fname], "ok": False}
        elif safe.is_file():
            computed[fname] = sha256_file(safe)
    for fname, actual in computed.items():
        expected = want_hashes.get(fname)
        matched = expected is not None and actual == expected
        results[fname] = {"actual": actual, "expected": expected, "ok": matched}
        if expected is None:
            errors.append(f"missing expected sha256 digest for {fname}")
        elif not matched:
            errors.append(f"{fname} sha256 mismatch: expected {expected}, got {actual}")
    for fname, expected in want_hashes.items():
        if fname not in results:
            results[fname] = {"actual": None, "expected": expected, "ok": False}
            errors.append(f"expected file {fname} is missing (expected sha256 {expected})")
    return computed, results


def _verify_gold_tree(
    root: Path, want_gold: Mapping[str, Any] | None, errors: list[str]
) -> tuple[dict[str, Any] | None, int, bool]:
    if want_gold is None:
        sha, cnt = gold_tree_sha256_local(root, hash_kind="file_sha256")
        errors.append("missing expected gold_tree sha256 digest")
        return {"sha256": sha, "files": cnt, "hash_kind": "file_sha256"}, cnt, False
    kind, exp_sha = want_gold.get("hash_kind"), want_gold.get("sha256")
    if not isinstance(kind, str) or kind not in SUPPORTED_GOLD_HASH_KINDS:
        errors.append(f"unsupported gold_tree hash_kind: {kind!r}")
        return None, 0, False
    if not isinstance(exp_sha, str) or not exp_sha.strip():
        errors.append("missing gold_tree sha256 digest")
        return None, 0, False
    sha, cnt = gold_tree_sha256_local(root, hash_kind=kind)
    sha_ok = sha == exp_sha.strip().lower()
    want_n = want_gold.get("files")
    cnt_ok = "files" not in want_gold or (
        isinstance(want_n, int) and not isinstance(want_n, bool) and want_n == cnt
    )
    if not sha_ok:
        errors.append(f"gold_tree sha256 mismatch ({kind}): expected {exp_sha}, got {sha}")
    if not cnt_ok:
        errors.append(f"gold_tree file count mismatch: expected {want_n!r}, got {cnt}")
    return {"sha256": sha, "files": cnt, "hash_kind": kind}, cnt, sha_ok and cnt_ok


def _verify_manifest_and_gold(
    root: Path,
    manifest_path: Path,
    want_gold: Mapping[str, Any] | None,
    result_pids: set[str] | None,
    errors: list[str],
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if not manifest_path.is_file():
        return None, {"ok": False}
    m_tbl, err = _read_parquet(manifest_path, ("page_id", "gt_path"))
    if err or m_tbl is None:
        errors.append(err or "failed to read manifest.parquet")
        return None, {"ok": False}
    if m_tbl.num_rows == 0:
        errors.append("manifest.parquet is empty")
        return None, {"manifest_pages": 0, "ok": False}

    manifest_pages, dup_pages, bad_rows = {}, [], 0
    for pid, gt in zip(m_tbl["page_id"].to_pylist(), m_tbl["gt_path"].to_pylist(), strict=True):
        if not isinstance(pid, str) or not pid.strip() or not isinstance(gt, str) or not gt.strip():
            bad_rows += 1
        else:
            if pid in manifest_pages:
                dup_pages.append(pid)
            manifest_pages[pid] = gt
    if not (root / "gold").is_dir():
        errors.append("missing required directory: gold/")
        if want_gold is None:
            errors.append("missing expected gold_tree sha256 digest")
        return None, {
            "manifest_pages": m_tbl.num_rows,
            "gold_files": 0,
            "missing_gold": m_tbl.num_rows,
            "gold_tree_hash_ok": False,
            "ok": False,
        }

    present_gold = {
        pid for pid, gt in manifest_pages.items() if (p := _safe_path(root, gt)) is not None and p.is_file()
    }
    missing_gold = [gt for pid, gt in manifest_pages.items() if pid not in present_gold]
    r_pids = result_pids or set()
    unknown_pages = sorted(r_pids - set(manifest_pages))
    missing_res_gold = sorted((r_pids & set(manifest_pages)) - present_gold)
    errors.extend(
        msg
        for cond, msg in (
            (bad_rows, f"manifest.parquet has {bad_rows} row(s) with null or blank page_id/gt_path"),
            (dup_pages, f"manifest.parquet has {len(dup_pages)} duplicate page_id(s), e.g. {dup_pages[:3]}"),
            (missing_gold, f"missing {len(missing_gold)} gold file(s), e.g. {missing_gold[:3]}"),
            (
                unknown_pages,
                f"results.parquet has {len(unknown_pages)} unknown page_id(s), e.g. {unknown_pages[:5]}",
            ),
            (
                missing_res_gold,
                f"results.parquet references missing gold file(s), e.g. {missing_res_gold[:5]}",
            ),
        )
        if cond
    )
    gold_computed, gold_count, gold_hash_ok = _verify_gold_tree(root, want_gold, errors)
    if gold_computed is not None and gold_count == 0:
        errors.append("gold/ directory contains no JSON files")
    ok = not (bad_rows or dup_pages or missing_gold or unknown_pages or missing_res_gold) and (
        gold_hash_ok is not False and (gold_computed is None or gold_count > 0)
    )
    return gold_computed, {
        "manifest_pages": m_tbl.num_rows,
        "gold_files": gold_count,
        "missing_gold": len(missing_gold),
        "unknown_result_pages": len(unknown_pages),
        "gold_tree_hash_ok": gold_hash_ok,
        "ok": ok,
    }


def _parse_cell(val: str | None, *, integer: bool = False) -> tuple[Any, bool]:
    if val is None or not str(val).strip():
        return None, True
    try:
        parsed = int(str(val).strip()) if integer else float(val)
    except ValueError:
        return None, False
    return (parsed, True) if (parsed > 0 if integer else math.isfinite(parsed)) else (None, False)


def _verify_leaderboard(
    leaderboard_path: Path, recomputed: list[dict[str, Any]], tolerance: float, errors: list[str]
) -> dict[str, Any]:
    recomp = {r["system"]: r for r in recomputed}
    summary: dict[str, Any] = {
        "present": leaderboard_path.is_file(),
        "recomputed_systems": len(recomputed),
        "recomputed_headline_systems": sum(1 for r in recomputed if r["headline"] is not None),
    }
    if not leaderboard_path.is_file():
        return summary | {"ok": False}

    try:
        with leaderboard_path.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            cols, csv_rows = list(reader.fieldnames or ()), list(reader)
    except (UnicodeDecodeError, OSError, csv.Error) as exc:
        errors.append(f"failed to read leaderboard.csv: {exc}")
        return summary | {"ok": False}
    if missing_cols := [c for c in REQUIRED_LEADERBOARD_COLUMNS if c not in cols]:
        errors.append(f"leaderboard.csv missing required column(s): {missing_cols}")
        return summary | {"csv_rows": len(csv_rows), "missing_columns": missing_cols, "ok": False}
    if not csv_rows:
        errors.append("leaderboard.csv is empty")
        return summary | {"csv_rows": 0, "ok": False}

    csv_by_sys, dups, blanks = {}, [], 0
    for row in csv_rows:
        name = (row.get("system") or "").strip()
        if not name:
            blanks += 1
        elif name in csv_by_sys:
            dups.append(name)
        else:
            csv_by_sys[name] = row

    missing_sys = sorted(set(recomp) - set(csv_by_sys))
    extra_sys = sorted(set(csv_by_sys) - set(recomp))
    score_bad, rank_bad, ranked_csv, max_diff = [], [], [], 0.0
    for name in sorted(set(recomp) & set(csv_by_sys)):
        rec, row = recomp[name], csv_by_sys[name]
        for col in SCORE_COLUMNS:
            exp_v, raw_v = rec[col], row.get(col)
            got_v, ok_v = _parse_cell(raw_v)
            if not ok_v:
                score_bad.append({"system": name, "column": col, "csv": raw_v, "why": "non_finite"})
            elif exp_v is None and got_v is None:
                continue
            elif (exp_v is None) != (got_v is None):
                score_bad.append({"system": name, "column": col, "recomputed": exp_v, "csv": got_v})
            else:
                diff = abs(float(exp_v) - float(got_v))
                if not math.isfinite(diff) or diff > tolerance + 1e-9:
                    bad = {"system": name, "column": col, "recomputed": exp_v, "csv": got_v}
                    score_bad.append(bad | {"abs_diff": round(diff, 6)})
                if math.isfinite(diff):
                    max_diff = max(max_diff, diff)

        raw_rank = row.get("rank")
        rank_v, ok_r = _parse_cell(raw_rank, integer=True)
        has_hl = rec["headline_exact"] is not None
        if not ok_r:
            rank_bad.append({"system": name, "csv_rank": raw_rank, "why": "invalid_rank"})
        elif has_hl and rank_v is None:
            rank_bad.append({"system": name, "csv_rank": raw_rank, "why": "missing_rank"})
        elif not has_hl and rank_v is not None:
            rank_bad.append({"system": name, "csv_rank": rank_v, "why": "unexpected_rank"})
        elif rank_v is not None:
            ranked_csv.append((name, rank_v))

    ranked_csv.sort(key=lambda x: (x[1], x[0]))
    for idx, (name, r_val) in enumerate(ranked_csv, start=1):
        if r_val != idx:
            rank_bad.append(
                {"system": name, "expected_rank": idx, "csv_rank": r_val, "why": "non_contiguous"}
            )
    for (s1, r1), (s2, r2) in zip(ranked_csv, ranked_csv[1:], strict=False):
        h1, h2 = recomp[s1]["headline_exact"], recomp[s2]["headline_exact"]
        if h1 is not None and h2 is not None and h2 > h1:
            bad = {"prev_system": s1, "prev_rank": r1, "cur_system": s2, "cur_rank": r2}
            rank_bad.append(bad | {"why": "out_of_order"})

    errors.extend(
        msg
        for cond, msg in (
            (blanks, f"leaderboard.csv has {blanks} row(s) with blank system name"),
            (dups, f"leaderboard.csv has duplicate system row(s): {sorted(set(dups))[:5]}"),
            (missing_sys, f"leaderboard.csv missing {len(missing_sys)} system(s): {missing_sys[:5]}"),
            (extra_sys, f"leaderboard.csv has {len(extra_sys)} extra system(s): {extra_sys[:5]}"),
            (score_bad, f"leaderboard.csv has {len(score_bad)} score mismatch(es) > {tolerance}pp"),
            (rank_bad, f"leaderboard.csv has {len(rank_bad)} rank ordering issue(s)"),
        )
        if cond
    )
    return summary | {
        "csv_rows": len(csv_rows),
        "duplicate_systems": sorted(set(dups)),
        "missing_in_csv": missing_sys,
        "extra_in_csv": extra_sys,
        "max_abs_diff_pp": round(max_diff, 6),
        "tolerance_pp": tolerance,
        "score_mismatches": score_bad,
        "rank_mismatches": rank_bad,
        "ok": not (blanks or dups or missing_sys or extra_sys or score_bad or rank_bad),
    }


def verify_release(
    dataset_dir: Path,
    *,
    releases_json: Path | None = None,
    release_tag: str | None = None,
    expected_hashes: Mapping[str, str] | None = None,
    tolerance: float = 0.01,
) -> dict[str, Any]:
    """Verify a release snapshot fail-closed: SHA-256 digests, `gold/` coverage, and `leaderboard.csv`."""
    if (
        isinstance(tolerance, bool)
        or not isinstance(tolerance, (int, float))
        or not math.isfinite(tolerance)
        or not (0.0 <= tolerance <= MAX_TOLERANCE_PP)
    ):
        raise ValueError(f"tolerance must be a finite number in [0, {MAX_TOLERANCE_PP:g}], not {tolerance!r}")
    root = Path(dataset_dir)
    if not root.is_dir():
        raise ValueError(f"{root}: not a directory")

    want_hashes, want_gold, matched_tag, errors = _resolve_expected_digests(
        releases_json, release_tag, expected_hashes
    )
    computed, hash_results = _verify_hashes(root, want_hashes, errors)
    results_path = root / "results.parquet"
    recomputed, result_pids = [], None
    if results_path.is_file():
        recomputed, result_pids, res_errors = _read_results(results_path)
        errors.extend(res_errors)
    gold_computed, manifest_gold = _verify_manifest_and_gold(
        root, root / "manifest.parquet", want_gold, result_pids, errors
    )
    if gold_computed is not None:
        computed["gold_tree"] = gold_computed
    lb_path = root / "leaderboard.csv"
    lb_check = (
        _verify_leaderboard(lb_path, recomputed, float(tolerance), errors)
        if results_path.is_file()
        else {"present": lb_path.is_file(), "ok": False}
    )
    return {
        "ok": not errors,
        "dataset_dir": str(root),
        "release_tag": matched_tag,
        "hashes": computed,
        "checks": {"hashes": hash_results, "manifest_gold": manifest_gold, "leaderboard": lb_check},
        "errors": errors,
    }
