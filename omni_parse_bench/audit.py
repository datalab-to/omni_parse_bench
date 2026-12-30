"""Release provenance, semantic dataset diffs, symmetric Datalab-vs-field deltas, and release verification.

This module implements the three read-only dataset audit workflows:

1. Dataset release audit (`audit/releases.json` and HF Dataset `CHANGELOG.md`):
   - Exact `(dataset_tag, hf_sha, scorer_ver, opb_sha)` 4-tuple provenance per release tag.
   - SHA-256 digests of `manifest.parquet`, `results.parquet`, optional `leaderboard.csv`, and `gold/`.
   - Semantic page and test diffs between consecutive tags broken down by suite and family.
   - Deterministic commit classification (`cosmetic` | `results-only` | `gold/data`) with multi-part
     LFS upload chunk collapsing (`part 1..N`).
2. Symmetric Datalab-vs-field delta table:
   - Compares Datalab systems vs. non-Datalab systems (mean/max/min delta, plus total `F->P` and `P->F`
     verdict flips) from either two `results.parquet` files or a set of `bench diff-grades` JSON reports.
3. Release verification (`opb verify-release`):
   - Verifies SHA-256 digests against `audit/releases.json` (or explicit expected hashes), checks
     `manifest.parquet` vs. `gold/` file coverage, and recomputes `leaderboard.csv` scores and headline
     ranks directly from `results.parquet`.
"""

from __future__ import annotations

import collections
import csv
import dataclasses
import hashlib
import json
import math
import re
import statistics
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from omni_parse_bench import vocab

SCHEMA_VERSION = "1.0.0"
DEFAULT_REPO_ID = "datalab-to/omni_parse_bench"
SCORE_COLUMNS = ("headline", "text", "tables", "layout", "format")
HEADLINE_FAMILIES = tuple(vocab.HEADLINE_FAMILIES)
ALL_FAMILIES = ("text", "tables", "layout", "format")

# Datalab systems listed on the public leaderboard (marked "(Datalab)" in docs/leaderboard.md).
DATALAB_PREFIXES = ("datalab ", "chandra", "surya", "indra ocr")

_LFS_PART_RE = re.compile(r"\s*\(\s*part\s+(\d+)(?:\s*/\s*\d+)?\s*\)\s*$", re.IGNORECASE)
_SCORER_VER_RE = re.compile(
    r"(?:omni[-_]parse[-_]bench(?:\s*==|\s+)|scorer(?:\s+omni[-_]parse[-_]bench)?\s+)(\d+\.\d+\.\d+)",
    re.IGNORECASE,
)

# Commit classification patterns (evaluated in strict precedence: gold/data > results-only > cosmetic).
_GOLD_DATA_PATHS = ("manifest.parquet", "gold/", "pages/", "lint_exempt.json", "errata.jsonl")
_RESULTS_PATHS = ("results.parquet", "leaderboard.csv", "llm_run_summaries.json")

_GOLD_DATA_TITLE_RE = re.compile(
    r"(?:^omni\s*parse\s*bench(?:\s+v\d+\.\d+)?\b"
    r"|\bmanifest\.parquet\b"
    r"|\bgold/\b"
    r"|\bquarantine\b"
    r"|\berrata\.jsonl\b"
    r"|\b\d[\d,]*\s+tests\s+on\s+\d[\d,]*\s+pages\b)",
    re.IGNORECASE,
)
_RESULTS_ONLY_TITLE_RE = re.compile(
    r"(?:\bresults\.parquet\b"
    r"|\bregrade(?:d)?\b"
    r"|\brescore(?:d)?\b"
    r"|\bresults?\b"
    r"|\bscores?\b"
    r"|\bverdicts?\b"
    r"|\bre-?run\b"
    r"|\bcohort\s+parquets?\b"
    r"|\b(?:sync|refresh)\b.*\bleaderboard\b"
    r"|\badd\s+surya\b"
    r"|\badd\s+11\s+open\s+tools\b"
    r"|\bpublish\s+.+?\bresults?\b)",
    re.IGNORECASE,
)
_COSMETIC_TITLE_RE = re.compile(
    r"(?:^card:"
    r"|^readme:"
    r"|^eval\.yaml:"
    r"|\badd\s+eval\.yaml\b"
    r"|\bpaper\b"
    r"|\barxiv\b"
    r"|\bchart(?:s)?\b"
    r"|\blead\s+the\s+dataset\s+card\b"
    r"|\bshow\s+usd\b"
    r"|\bupdate\s+headline\s+versus\s+latency\b"
    r"|\brefresh\s+score\s+versus\s+price\b"
    r"|\bdocument\s+how\b"
    r"|\bcite\s+it\b)",
    re.IGNORECASE,
)


def is_datalab_system(name: str, extra_datalab: Iterable[str] = ()) -> bool:
    """Whether `name` is a Datalab-built system, matching the public leaderboard's `(Datalab)` rows."""
    norm = name.strip().lower()
    if norm in {x.strip().lower() for x in extra_datalab}:
        return True
    return any(norm.startswith(prefix) for prefix in DATALAB_PREFIXES)


def family_for_test_type(test_type: str, explicit_family: str | None = None) -> str:
    """Canonical capability family for a test (`text`, `tables`, `layout`, `format`)."""
    if explicit_family:
        return explicit_family
    return vocab.FAMILIES.get(test_type, "other")


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Hex SHA-256 digest of a file on disk, streamed in fixed chunks."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def gold_tree_sha256_from_entries(entries: Iterable[tuple[str, str]]) -> str:
    """Deterministic SHA-256 over sorted `(relative_path, entry_hash)` pairs for a `gold/` tree."""
    h = hashlib.sha256()
    for rel_path, digest in sorted(entries):
        h.update(f"{rel_path}\t{digest}\n".encode())
    return h.hexdigest()


def git_blob_oid(path: Path) -> str:
    """Git blob object ID (`sha1("blob <size>\\0" + content)`), matching HF Hub `RepoFile.blob_id`."""
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode()
    return hashlib.sha1(header + raw).hexdigest()


def gold_tree_sha256_local(dataset_dir: Path, *, hash_kind: str = "file_sha256") -> tuple[str, int]:
    """Deterministic SHA-256 and file count over all `gold/*.json` files in a local dataset directory.

    Supports `hash_kind='file_sha256'` (default) and `hash_kind='hf_git_blob_id'` (matching HF Hub
    `list_repo_tree` blob IDs so `opb verify-release` can verify an HF-generated `releases.json`)."""
    gold_dir = dataset_dir / "gold"
    if not gold_dir.is_dir():
        return gold_tree_sha256_from_entries(()), 0
    if hash_kind not in ("file_sha256", "hf_git_blob_id"):
        raise ValueError(f"unsupported gold_tree hash_kind: {hash_kind!r}")
    hasher = git_blob_oid if hash_kind == "hf_git_blob_id" else sha256_file
    files = sorted(p for p in gold_dir.rglob("*.json") if p.is_file())
    entries = [(p.relative_to(dataset_dir).as_posix(), hasher(p)) for p in files]
    return gold_tree_sha256_from_entries(entries), len(files)


def lfs_chunk_part(title: str) -> int | None:
    """If `title` ends with `(part N)` (multi-part LFS upload chunk), return `N`; else None."""
    m = _LFS_PART_RE.search(title.strip())
    return int(m.group(1)) if m else None


def strip_lfs_part(title: str) -> str:
    """Base commit title with any trailing `(part N)` upload suffix removed."""
    return _LFS_PART_RE.sub("", title.strip()).strip()


def classify_commit(
    title: str,
    message: str = "",
    changed_paths: Sequence[str] | None = None,
) -> str:
    """Classify a dataset commit as `'cosmetic'`, `'results-only'`, or `'gold/data'`.

    When `changed_paths` is provided, file paths take strict precedence:
    - Any touch to `manifest.parquet`, `gold/`, `pages/`, `lint_exempt.json`, or
      `errata.jsonl` -> `gold/data`.
    - Otherwise any touch to `results.parquet`, `leaderboard.csv`, or
      `llm_run_summaries.json` -> `results-only`.
    - Otherwise -> `cosmetic`.

    When `changed_paths` is omitted (e.g. HF Hub commit listings), classifies deterministically from
    the commit title and body.
    """
    if changed_paths is not None:
        norm = [p.lstrip("/") for p in changed_paths]
        if any(p == g or p.startswith(g) for p in norm for g in _GOLD_DATA_PATHS):
            return "gold/data"
        if any(p == r or p.startswith(r) for p in norm for r in _RESULTS_PATHS):
            return "results-only"
        return "cosmetic"

    clean_title = strip_lfs_part(title)
    combined = f"{clean_title}\n{message}".strip()
    if _GOLD_DATA_TITLE_RE.search(clean_title):
        return "gold/data"
    # Pure README / card / chart / eval.yaml / paper edits that mention "results table" or "headline"
    # without modifying results.parquet or adding verdicts/regrades stay cosmetic.
    low = combined.lower()
    has_results_payload = any(
        tok in low
        for tok in (
            "results.parquet",
            "verdict",
            "regrade",
            "rescore",
            "per-test",
            "cohort parquet",
            "secondary leaderboard",
        )
    )
    if _COSMETIC_TITLE_RE.search(clean_title) and not has_results_payload:
        return "cosmetic"
    if _RESULTS_ONLY_TITLE_RE.search(clean_title):
        return "results-only"
    return "cosmetic"


@dataclasses.dataclass(frozen=True)
class CommitRecord:
    """One raw commit from a dataset repository."""

    commit_id: str
    created_at: str
    title: str
    message: str = ""
    authors: tuple[str, ...] = ()
    changed_paths: tuple[str, ...] | None = None


def summarize_commits(
    commits: Sequence[CommitRecord],
    *,
    include_cosmetic: bool = True,
) -> dict[str, Any]:
    """Collapse multi-part LFS upload noise (`part 2..N`) and classify every logical commit.

    Input commits may be in reverse-chronological (HF API default) or chronological order; output
    preserves input order while grouping consecutive or matching `(part N)` chunks under their base
    commit.
    """
    grouped: list[dict[str, Any]] = []
    by_base: dict[str, dict[str, Any]] = {}
    collapsed_noise_count = 0

    # Walk oldest -> newest so base commit anchors its `(part 2..N)` upload chunks cleanly.
    ordered = sorted(commits, key=lambda c: (c.created_at, c.commit_id))
    for c in ordered:
        part = lfs_chunk_part(c.title)
        base_title = strip_lfs_part(c.title)
        if part is not None and base_title in by_base:
            anchor = by_base[base_title]
            anchor["collapsed_chunks"] += 1
            anchor["chunk_commits"].append(c.commit_id)
            anchor["last_commit_id"] = c.commit_id
            collapsed_noise_count += 1
            continue

        category = classify_commit(c.title, c.message, c.changed_paths)
        entry = {
            "commit_id": c.commit_id,
            "last_commit_id": c.commit_id,
            "created_at": c.created_at,
            "title": base_title,
            "category": category,
            "authors": list(c.authors),
            "collapsed_chunks": 0,
            "chunk_commits": [],
        }
        grouped.append(entry)
        by_base[base_title] = entry

    counts = collections.Counter(e["category"] for e in grouped)
    filtered = [e for e in grouped if include_cosmetic or e["category"] != "cosmetic"]
    return {
        "raw_commit_count": len(commits),
        "logical_commit_count": len(grouped),
        "collapsed_lfs_chunks": collapsed_noise_count,
        "category_counts": {
            "gold/data": counts["gold/data"],
            "results-only": counts["results-only"],
            "cosmetic": counts["cosmetic"],
        },
        "commits": filtered,
    }


def resolve_opb_sha(scorer_ver: str | None, repo_root: Path | None = None) -> str | None:
    """Resolve `v<scorer_ver>` to its full git commit SHA in a local `omni_parse_bench` checkout."""
    if not scorer_ver:
        return None
    root = repo_root or Path(__file__).resolve().parents[1]
    for ref in (f"v{scorer_ver}^{{commit}}", f"{scorer_ver}^{{commit}}"):
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", ref],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    return None


def detect_scorer_version(
    results_path: Path | None = None,
    *,
    commits: Sequence[CommitRecord] = (),
    eval_yaml_text: str | None = None,
) -> str | None:
    """Detect the `omni-parse-bench` scorer version for a dataset release."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    if results_path is not None and results_path.is_file():
        schema = pq.read_schema(results_path)
        if "scorer_version" in schema.names:
            col = pq.read_table(results_path, columns=["scorer_version"])["scorer_version"]
            vals = sorted({str(v) for v in pc.unique(col).to_pylist() if v})
            if vals:
                return vals[0] if len(vals) == 1 else ",".join(vals)

    if eval_yaml_text:
        m = _SCORER_VER_RE.search(eval_yaml_text)
        if m:
            return m.group(1)
        m2 = re.search(r"scorer\s*\((\d+\.\d+\.\d+)\)", eval_yaml_text, re.IGNORECASE)
        if m2:
            return m2.group(1)

    for c in sorted(commits, key=lambda x: (x.created_at, x.commit_id), reverse=True):
        m = _SCORER_VER_RE.search(f"{c.title} {c.message}")
        if m:
            return m.group(1)
    return None


@dataclasses.dataclass(frozen=True)
class ReleaseSnapshot:
    """Read-only inputs describing a single dataset release tag."""

    dataset_tag: str
    hf_sha: str
    manifest_path: Path
    results_path: Path
    tag_object_sha: str | None = None
    leaderboard_csv_path: Path | None = None
    eval_yaml_path: Path | None = None
    errata_path: Path | None = None
    extra_files: tuple[tuple[str, Path], ...] = ()
    dataset_dir: Path | None = None
    gold_tree_entries: Sequence[tuple[str, str]] | None = None
    gold_tree_hash_kind: str = "file_sha256"
    scorer_ver: str | None = None
    opb_sha: str | None = None
    commits: tuple[CommitRecord, ...] = ()
    created_at: str | None = None


def _read_manifest_index(manifest_path: Path) -> dict[str, dict[str, Any]]:
    import pyarrow.parquet as pq

    rows = pq.read_table(manifest_path).to_pylist()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        pid = str(r["page_id"])
        out[pid] = {
            "page_id": pid,
            "document": str(r["document"]),
            "suite": str(r.get("suite") or "other"),
            "doc_path": str(r["doc_path"]),
            "gt_path": str(r["gt_path"]),
            "outputs": sorted(str(x) for x in (r.get("outputs") or ())),
        }
    return out


def _read_test_index_from_gold(
    dataset_dir: Path, manifest: Mapping[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Read every test's canonical metadata and content digest from local `gold/<page_id>.json` files."""
    out: dict[str, dict[str, Any]] = {}
    for pid, page in manifest.items():
        gt_path = dataset_dir / page["gt_path"]
        if not gt_path.is_file():
            continue
        raw = json.loads(gt_path.read_text(encoding="utf-8"))
        for t in raw.get("tests", ()):
            tid = str(t["id"])
            ttype = str(t["test_type"])
            tags = sorted(str(x) for x in (t.get("tags") or ()))
            payload = json.dumps(
                {
                    "test_type": ttype,
                    "output_type": t.get("output_type"),
                    "derivation": t.get("derivation"),
                    "tags": tags,
                    "args": t.get("args", {}),
                    "settings": t.get("settings", {}),
                },
                sort_keys=True,
                ensure_ascii=False,
            )
            out[tid] = {
                "test_id": tid,
                "page_id": pid,
                "suite": page["suite"],
                "test_type": ttype,
                "family": family_for_test_type(ttype),
                "derivation": str(t.get("derivation") or ""),
                "tags": tags,
                "content_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                "source": "gold",
            }
    return out


def _read_test_index_from_results(results_path: Path) -> dict[str, dict[str, Any]]:
    """Extract the unique test catalog from `results.parquet` by taking the first system's rows."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    schema = pq.read_schema(results_path)
    cols = ["system", "page_id", "suite", "test_id", "test_type", "derivation", "tags"]
    has_family = "family" in schema.names
    if has_family:
        cols.append("family")
    table = pq.read_table(results_path, columns=cols)
    if table.num_rows == 0:
        return {}
    # Filtering to one system avoids iterating millions of duplicate rows when every system covers all tests,
    # then we check whether any test_ids exist only in other systems.
    first_sys = table["system"][0].as_py()
    sub = table.filter(pc.equal(table["system"], first_sys))
    all_tids_count = len(pc.unique(table["test_id"]))
    if len(pc.unique(sub["test_id"])) < all_tids_count:
        sub = table

    out: dict[str, dict[str, Any]] = {}
    for row in sub.to_pylist():
        tid = str(row["test_id"])
        if tid in out:
            continue
        ttype = str(row["test_type"])
        fam = family_for_test_type(ttype, row.get("family") if has_family else None)
        tags = sorted(str(x) for x in (row.get("tags") or ()))
        meta_payload = json.dumps(
            {
                "page_id": str(row["page_id"]),
                "suite": str(row["suite"]),
                "test_type": ttype,
                "family": fam,
                "derivation": str(row.get("derivation") or ""),
                "tags": tags,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        out[tid] = {
            "test_id": tid,
            "page_id": str(row["page_id"]),
            "suite": str(row["suite"]),
            "test_type": ttype,
            "family": fam,
            "derivation": str(row.get("derivation") or ""),
            "tags": tags,
            "content_sha256": hashlib.sha256(meta_payload.encode("utf-8")).hexdigest(),
            "source": "results_metadata",
        }
    return out


def _read_test_index(
    snap: ReleaseSnapshot, manifest: Mapping[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    if snap.dataset_dir is not None and (snap.dataset_dir / "gold").is_dir():
        gold_idx = _read_test_index_from_gold(snap.dataset_dir, manifest)
        if len(gold_idx) > 0 and len({t["page_id"] for t in gold_idx.values()}) == len(manifest):
            return gold_idx
    return _read_test_index_from_results(snap.results_path)


def _read_errata_quarantined(errata_path: Path | None) -> set[str]:
    if errata_path is None or not errata_path.is_file():
        return set()
    quarantined: set[str] = set()
    for line in errata_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        tid = rec.get("test_id") or rec.get("id")
        if tid:
            quarantined.add(str(tid))
    return quarantined


def summarize_release_snapshot(
    snap: ReleaseSnapshot,
    *,
    repo_root: Path | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, str]]:
    """Build one release record for `audit/releases.json`.

    Returns `(record, manifest_idx, test_idx, gold_map)`."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    manifest_idx = _read_manifest_index(snap.manifest_path)
    test_idx = _read_test_index(snap, manifest_idx)

    eval_yaml_text = (
        snap.eval_yaml_path.read_text(encoding="utf-8")
        if snap.eval_yaml_path and snap.eval_yaml_path.is_file()
        else None
    )
    scorer_ver = snap.scorer_ver or detect_scorer_version(
        snap.results_path, commits=snap.commits, eval_yaml_text=eval_yaml_text
    )
    opb_sha = snap.opb_sha or resolve_opb_sha(scorer_ver, repo_root=repo_root)

    # Compute SHA-256 digests.
    hashes: dict[str, Any] = {
        "manifest.parquet": sha256_file(snap.manifest_path),
        "results.parquet": sha256_file(snap.results_path),
    }
    if snap.leaderboard_csv_path is not None and snap.leaderboard_csv_path.is_file():
        hashes["leaderboard.csv"] = sha256_file(snap.leaderboard_csv_path)
    for rel_path, extra_path in sorted(snap.extra_files):
        if extra_path.is_file():
            hashes[rel_path] = sha256_file(extra_path)

    gold_map: dict[str, str] = {}
    if snap.gold_tree_entries is not None:
        gold_map = {p: h for p, h in snap.gold_tree_entries}
        hashes["gold_tree"] = {
            "sha256": gold_tree_sha256_from_entries(snap.gold_tree_entries),
            "files": len(gold_map),
            "hash_kind": snap.gold_tree_hash_kind,
        }
    elif snap.dataset_dir is not None and (snap.dataset_dir / "gold").is_dir():
        gold_dir = snap.dataset_dir / "gold"
        files = sorted(p for p in gold_dir.rglob("*.json") if p.is_file())
        gold_map = {p.relative_to(snap.dataset_dir).as_posix(): sha256_file(p) for p in files}
        hashes["gold_tree"] = {
            "sha256": gold_tree_sha256_from_entries(gold_map.items()),
            "files": len(gold_map),
            "hash_kind": "file_sha256",
        }

    # Count systems in results.parquet.
    sys_col = pq.read_table(snap.results_path, columns=["system"])["system"]
    n_systems = len(pc.unique(sys_col))

    pages_by_suite = collections.Counter(p["suite"] for p in manifest_idx.values())
    tests_by_suite = collections.Counter(t["suite"] for t in test_idx.values())
    tests_by_family = collections.Counter(t["family"] for t in test_idx.values())
    tests_by_type = collections.Counter(t["test_type"] for t in test_idx.values())

    created_at = snap.created_at
    if created_at is None and snap.commits:
        created_at = max(c.created_at for c in snap.commits)

    provenance = {
        "dataset_tag": snap.dataset_tag,
        "hf_sha": snap.hf_sha,
        "scorer_ver": scorer_ver,
        "opb_sha": opb_sha,
    }
    if snap.tag_object_sha and snap.tag_object_sha != snap.hf_sha:
        provenance["tag_object_sha"] = snap.tag_object_sha

    record: dict[str, Any] = {
        "dataset_tag": snap.dataset_tag,
        "hf_sha": snap.hf_sha,
        "scorer_ver": scorer_ver,
        "opb_sha": opb_sha,
        "provenance": provenance,
        "created_at": created_at,
        "counts": {
            "pages": len(manifest_idx),
            "documents": len({p["document"] for p in manifest_idx.values()}),
            "suites": len(pages_by_suite),
            "tests": len(test_idx),
            "systems": n_systems,
            "quarantined_tests": len(_read_errata_quarantined(snap.errata_path)),
            "pages_by_suite": dict(sorted(pages_by_suite.items())),
            "tests_by_suite": dict(sorted(tests_by_suite.items())),
            "tests_by_family": {f: tests_by_family[f] for f in ALL_FAMILIES if tests_by_family[f]}
            | {k: v for k, v in sorted(tests_by_family.items()) if k not in ALL_FAMILIES},
            "tests_by_type": dict(sorted(tests_by_type.items())),
        },
        "sha256": hashes,
    }
    if snap.tag_object_sha and snap.tag_object_sha != snap.hf_sha:
        record["tag_object_sha"] = snap.tag_object_sha
    return record, manifest_idx, test_idx, gold_map


def diff_release_snapshots(
    old_tag: str,
    new_tag: str,
    old_manifest: Mapping[str, dict[str, Any]],
    new_manifest: Mapping[str, dict[str, Any]],
    old_tests: Mapping[str, dict[str, Any]],
    new_tests: Mapping[str, dict[str, Any]],
    *,
    old_gold_map: Mapping[str, str] | None = None,
    new_gold_map: Mapping[str, str] | None = None,
    new_errata_quarantined: set[str] | None = None,
    commits_between: Sequence[CommitRecord] = (),
) -> dict[str, Any]:
    """Compute semantic page and test diffs between two release tags, broken down by suite and family."""
    old_pids, new_pids = set(old_manifest), set(new_manifest)
    added_pids = new_pids - old_pids
    removed_pids = old_pids - new_pids
    retained_pids = old_pids & new_pids

    manifest_edited_pids = {
        pid
        for pid in retained_pids
        if (
            old_manifest[pid]["suite"] != new_manifest[pid]["suite"]
            or old_manifest[pid]["document"] != new_manifest[pid]["document"]
            or old_manifest[pid]["outputs"] != new_manifest[pid]["outputs"]
            or old_manifest[pid]["doc_path"] != new_manifest[pid]["doc_path"]
            or old_manifest[pid]["gt_path"] != new_manifest[pid]["gt_path"]
        )
    }

    gold_modified_count: int | None = None
    if old_gold_map is not None and new_gold_map is not None and (old_gold_map or new_gold_map):
        common_gold = set(old_gold_map) & set(new_gold_map)
        gold_modified_count = sum(1 for p in common_gold if old_gold_map[p] != new_gold_map[p])

    all_suites = sorted(
        {p["suite"] for p in old_manifest.values()} | {p["suite"] for p in new_manifest.values()}
    )
    pages_by_suite: dict[str, dict[str, int]] = {}
    for suite in all_suites:
        old_s = {pid for pid, p in old_manifest.items() if p["suite"] == suite}
        new_s = {pid for pid, p in new_manifest.items() if p["suite"] == suite}
        pages_by_suite[suite] = {
            "old": len(old_s),
            "new": len(new_s),
            "added": len(new_s - old_s),
            "removed": len(old_s - new_s),
            "retained": len(old_s & new_s),
            "net": len(new_s) - len(old_s),
        }

    # Test-level diffs.
    old_tids, new_tids = set(old_tests), set(new_tests)
    added_tids = new_tids - old_tids
    removed_tids = old_tids - new_tids
    retained_tids = old_tids & new_tids

    # Note: content_sha256 compares full args/settings when both snapshots came from gold/*.json,
    # otherwise compares test metadata (test_type, family, derivation, tags, suite, page_id).
    both_gold = (
        bool(old_tests)
        and bool(new_tests)
        and next(iter(old_tests.values()))["source"] == "gold"
        and next(iter(new_tests.values()))["source"] == "gold"
    )
    edited_tids = {
        tid
        for tid in retained_tids
        if (
            old_tests[tid]["content_sha256"] != new_tests[tid]["content_sha256"]
            if both_gold
            else (
                old_tests[tid]["test_type"] != new_tests[tid]["test_type"]
                or old_tests[tid]["family"] != new_tests[tid]["family"]
                or old_tests[tid]["derivation"] != new_tests[tid]["derivation"]
                or old_tests[tid]["tags"] != new_tests[tid]["tags"]
                or old_tests[tid]["suite"] != new_tests[tid]["suite"]
                or old_tests[tid]["page_id"] != new_tests[tid]["page_id"]
            )
        )
    }

    quarantined = (new_errata_quarantined or set()) & (new_tids | old_tids)

    tests_by_suite: dict[str, dict[str, int]] = {}
    for suite in sorted({t["suite"] for t in old_tests.values()} | {t["suite"] for t in new_tests.values()}):
        old_s = {tid for tid, t in old_tests.items() if t["suite"] == suite}
        new_s = {tid for tid, t in new_tests.items() if t["suite"] == suite}
        ret_s = old_s & new_s
        tests_by_suite[suite] = {
            "old": len(old_s),
            "new": len(new_s),
            "added": len(new_s - old_s),
            "removed": len(old_s - new_s),
            "retained": len(ret_s),
            "edited": len(ret_s & edited_tids),
            "quarantined": len(new_s & quarantined),
            "net": len(new_s) - len(old_s),
        }

    all_fams = [
        *ALL_FAMILIES,
        *sorted(
            ({t["family"] for t in old_tests.values()} | {t["family"] for t in new_tests.values()})
            - set(ALL_FAMILIES)
        ),
    ]
    tests_by_family: dict[str, dict[str, int]] = {}
    for fam in all_fams:
        old_f = {tid for tid, t in old_tests.items() if t["family"] == fam}
        new_f = {tid for tid, t in new_tests.items() if t["family"] == fam}
        if not old_f and not new_f:
            continue
        ret_f = old_f & new_f
        tests_by_family[fam] = {
            "old": len(old_f),
            "new": len(new_f),
            "added": len(new_f - old_f),
            "removed": len(old_f - new_f),
            "retained": len(ret_f),
            "edited": len(ret_f & edited_tids),
            "quarantined": len(new_f & quarantined),
            "net": len(new_f) - len(old_f),
        }

    all_types = sorted(
        {t["test_type"] for t in old_tests.values()} | {t["test_type"] for t in new_tests.values()}
    )
    tests_by_type = {
        tt: {
            "old": sum(1 for t in old_tests.values() if t["test_type"] == tt),
            "new": sum(1 for t in new_tests.values() if t["test_type"] == tt),
        }
        for tt in all_types
    }
    for tt_stats in tests_by_type.values():
        tt_stats["net"] = tt_stats["new"] - tt_stats["old"]

    return {
        "from_tag": old_tag,
        "to_tag": new_tag,
        "edit_comparison_basis": "gold_json_content" if both_gold else "results_parquet_metadata",
        "pages": {
            "old": len(old_pids),
            "new": len(new_pids),
            "added": len(added_pids),
            "removed": len(removed_pids),
            "retained": len(retained_pids),
            "manifest_edited": len(manifest_edited_pids),
            "gold_files_modified": gold_modified_count,
            "net": len(new_pids) - len(old_pids),
            "suites_added": sorted(
                {p["suite"] for p in new_manifest.values()} - {p["suite"] for p in old_manifest.values()}
            ),
            "suites_removed": sorted(
                {p["suite"] for p in old_manifest.values()} - {p["suite"] for p in new_manifest.values()}
            ),
            "by_suite": pages_by_suite,
        },
        "tests": {
            "old": len(old_tids),
            "new": len(new_tids),
            "added": len(added_tids),
            "removed": len(removed_tids),
            "retained": len(retained_tids),
            "edited": len(edited_tids),
            "quarantined": len(quarantined),
            "net": len(new_tids) - len(old_tids),
            "by_family": tests_by_family,
            "by_suite": tests_by_suite,
            "by_type": tests_by_type,
        },
        "commits": summarize_commits(commits_between),
    }


def summarize_staged_errata(
    errata_path: Path,
    *,
    repo_rel_path: str = "errata.jsonl",
    applies_to_frozen_tag: str = "v1.1",
    target_release: str = "v1.2",
) -> dict[str, Any]:
    """Summarize a staged `errata.jsonl` ledger without mutating any frozen release tag."""
    records = [
        json.loads(line) for line in errata_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    by_suite = collections.Counter(str(r.get("suite") or "unknown") for r in records)
    by_category = collections.Counter(str(r.get("category") or "unknown") for r in records)
    by_action = collections.Counter(str(r.get("action") or "unknown") for r in records)
    return {
        "path": repo_rel_path,
        "sha256": sha256_file(errata_path),
        "count": len(records),
        "applies_to_frozen_tag": applies_to_frozen_tag,
        "target_release": target_release,
        "mutates_frozen_v1_1": False,
        "by_suite": dict(sorted(by_suite.items())),
        "by_category": dict(sorted(by_category.items())),
        "by_action": dict(sorted(by_action.items())),
    }


def build_releases_audit(
    snapshots: Sequence[ReleaseSnapshot],
    *,
    repo_id: str = DEFAULT_REPO_ID,
    repo_root: Path | None = None,
    all_commits_by_transition: Mapping[tuple[str, str], Sequence[CommitRecord]] | None = None,
    initial_commits: Sequence[CommitRecord] = (),
    post_latest_commits: Sequence[CommitRecord] = (),
    staged_errata_path: Path | None = None,
) -> dict[str, Any]:
    """Build the full `audit/releases.json` structure from an ordered sequence of release snapshots."""
    if not snapshots:
        raise ValueError("build_releases_audit requires at least one ReleaseSnapshot")

    releases: list[dict[str, Any]] = []
    manifests: list[dict[str, dict[str, Any]]] = []
    tests_list: list[dict[str, dict[str, Any]]] = []
    gold_maps: list[dict[str, str]] = []

    for snap in snapshots:
        rec, m_idx, t_idx, g_map = summarize_release_snapshot(snap, repo_root=repo_root)
        releases.append(rec)
        manifests.append(m_idx)
        tests_list.append(t_idx)
        gold_maps.append(g_map)

    transitions: list[dict[str, Any]] = []
    for i in range(1, len(snapshots)):
        old_snap, new_snap = snapshots[i - 1], snapshots[i]
        key = (old_snap.dataset_tag, new_snap.dataset_tag)
        commits_between = (
            list(all_commits_by_transition[key])
            if all_commits_by_transition and key in all_commits_by_transition
            else list(new_snap.commits)
        )
        transitions.append(
            diff_release_snapshots(
                old_snap.dataset_tag,
                new_snap.dataset_tag,
                manifests[i - 1],
                manifests[i],
                tests_list[i - 1],
                tests_list[i],
                old_gold_map=gold_maps[i - 1],
                new_gold_map=gold_maps[i],
                new_errata_quarantined=_read_errata_quarantined(new_snap.errata_path),
                commits_between=commits_between,
            )
        )

    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "repo_id": repo_id,
        "releases": releases,
        "transitions": transitions,
    }
    if initial_commits:
        out["initial_release_commits"] = summarize_commits(initial_commits)
    if post_latest_commits:
        out["unreleased_main_commits"] = summarize_commits(post_latest_commits)
    if staged_errata_path is not None and staged_errata_path.is_file():
        out["staged_errata"] = summarize_staged_errata(staged_errata_path)
    return out


# --------------------------------------------------------------------------- Symmetric Datalab-vs-Field Delta


def _score_from_results_parquet(
    results_path: Path,
    *,
    filter_keys: set[tuple[str, str]] | None = None,
    filter_systems: set[str] | None = None,
    return_verdicts: bool = False,
) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str, str], str]]:
    """Aggregate per-system family and headline scores from `results.parquet`.

    When `filter_keys` is given, only `(page_id, test_id)` pairs in `filter_keys` are aggregated.
    Returns a verdict map `(system, page_id, test_id) -> result` only when `return_verdicts=True`.
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    schema = pq.read_schema(results_path)
    has_family = "family" in schema.names
    cols = ["system", "page_id", "test_id", "test_type", "result"]
    if has_family:
        cols.append("family")
    table = pq.read_table(results_path, columns=cols)

    if filter_systems is not None:
        table = table.filter(pc.is_in(table["system"], value_set=pa.array(sorted(filter_systems))))

    if filter_keys is not None:
        keys_tbl = pa.table(
            {
                "page_id": pa.array([p for p, _ in filter_keys], type=table.schema.field("page_id").type),
                "test_id": pa.array([t for _, t in filter_keys], type=table.schema.field("test_id").type),
            }
        )
        table = table.join(keys_tbl, keys=["page_id", "test_id"], join_type="left semi")

    verdicts: dict[tuple[str, str, str], str] = {}
    if return_verdicts:
        for s, p, t, r in zip(
            table["system"].to_pylist(),
            table["page_id"].to_pylist(),
            table["test_id"].to_pylist(),
            table["result"].to_pylist(),
            strict=True,
        ):
            verdicts[(str(s), str(p), str(t))] = str(r)

    if not has_family:
        fam_arr = pa.array([family_for_test_type(str(tt)) for tt in table["test_type"].to_pylist()])
        table = table.append_column("family", fam_arr)

    table = table.append_column("is_pass", pc.cast(pc.equal(table["result"], "pass"), "int64"))
    table = table.append_column("is_graded", pc.cast(pc.not_equal(table["result"], "unsupported"), "int64"))
    table = table.append_column("is_unsup", pc.cast(pc.equal(table["result"], "unsupported"), "int64"))
    agg = (
        table.group_by(["system", "family"])
        .aggregate([("is_pass", "sum"), ("is_graded", "sum"), ("is_unsup", "sum")])
        .to_pylist()
    )

    by_sys_fam: dict[str, dict[str, tuple[int, int, int]]] = collections.defaultdict(dict)
    for row in agg:
        by_sys_fam[str(row["system"])][str(row["family"])] = (
            int(row["is_pass_sum"]),
            int(row["is_graded_sum"]),
            int(row["is_unsup_sum"]),
        )

    scores: dict[str, dict[str, Any]] = {}
    for sys_name, fam_map in sorted(by_sys_fam.items()):
        fam_scores: dict[str, float | None] = {}
        unsup_hl = False
        for fam in ALL_FAMILIES:
            p, g, u = fam_map.get(fam, (0, 0, 0))
            if fam in HEADLINE_FAMILIES and u > 0:
                unsup_hl = True
            fam_scores[fam] = (100.0 * p / g) if g > 0 else None
        headline = None
        if not unsup_hl and all(fam_map.get(f, (0, 0, 0))[1] > 0 for f in HEADLINE_FAMILIES):
            headline = statistics.fmean(100.0 * fam_map[f][0] / fam_map[f][1] for f in HEADLINE_FAMILIES)
        scores[sys_name] = {
            "headline": headline,
            "families": fam_scores,
            "graded_tests": sum(v[1] for v in fam_map.values()),
            "passed_tests": sum(v[0] for v in fam_map.values()),
        }
    return scores, verdicts


def _group_delta_stats(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate mean/max/min delta and F->P / P->F flips for one cohort (Datalab or Field)."""
    scored = [r for r in rows if r["delta"] is not None]
    deltas = [float(r["delta"]) for r in scored]
    f_to_p = sum(int(r["f_to_p"]) for r in rows)
    p_to_f = sum(int(r["p_to_f"]) for r in rows)
    compared = sum(int(r["compared_tests"]) for r in rows)

    if deltas:
        max_row = max(scored, key=lambda r: (float(r["delta"]), r["system"]))
        min_row = min(scored, key=lambda r: (float(r["delta"]), r["system"]))
        abs_max_row = max(scored, key=lambda r: (abs(float(r["delta"])), r["system"]))
        mean_d = round(statistics.fmean(deltas), 4)
        median_d = round(statistics.median(deltas), 4)
        max_d = round(float(max_row["delta"]), 4)
        min_d = round(float(min_row["delta"]), 4)
        max_abs_d = round(abs(float(abs_max_row["delta"])), 4)
        max_sys = max_row["system"]
        min_sys = min_row["system"]
        max_abs_sys = abs_max_row["system"]
    else:
        mean_d = median_d = max_d = min_d = max_abs_d = None
        max_sys = min_sys = max_abs_sys = None

    return {
        "n_systems_total": len(rows),
        "n_systems_with_delta": len(scored),
        "mean_delta": mean_d,
        "median_delta": median_d,
        "max_delta": max_d,
        "max_delta_system": max_sys,
        "min_delta": min_d,
        "min_delta_system": min_sys,
        "max_abs_delta": max_abs_d,
        "max_abs_delta_system": max_abs_sys,
        "f_to_p": f_to_p,
        "p_to_f": p_to_f,
        "net_flips": f_to_p - p_to_f,
        "total_flips": f_to_p + p_to_f,
        "compared_tests": compared,
        "flip_rate_pct": round(100.0 * (f_to_p + p_to_f) / compared, 4) if compared else 0.0,
    }


def _assemble_delta_report(
    *,
    source_kind: str,
    old_label: str,
    new_label: str,
    metric: str,
    per_system: list[dict[str, Any]],
) -> dict[str, Any]:
    per_system_sorted = sorted(
        per_system,
        key=lambda r: (
            r["delta"] is None,
            -(r["delta"] if r["delta"] is not None else 0.0),
            r["system"],
        ),
    )
    datalab_rows = [r for r in per_system_sorted if r["is_datalab"]]
    field_rows = [r for r in per_system_sorted if not r["is_datalab"]]

    dl_stats = _group_delta_stats(datalab_rows)
    fld_stats = _group_delta_stats(field_rows)
    all_stats = _group_delta_stats(per_system_sorted)

    gap = (
        round(dl_stats["mean_delta"] - fld_stats["mean_delta"], 4)
        if dl_stats["mean_delta"] is not None and fld_stats["mean_delta"] is not None
        else None
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "source_kind": source_kind,
        "old_label": old_label,
        "new_label": new_label,
        "metric": metric,
        "summary": {
            "datalab": dl_stats,
            "non_datalab": fld_stats,
            "all_systems": all_stats,
            "datalab_minus_field_mean_delta": gap,
        },
        "systems": per_system_sorted,
    }


def delta_from_results_parquet(
    old_results_path: Path,
    new_results_path: Path,
    *,
    old_label: str = "old",
    new_label: str = "new",
    mode: str = "full_release",
    extra_datalab: Iterable[str] = (),
    system_aliases: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Compute a Symmetric Datalab-vs-Field Delta report comparing two `results.parquet` files.

    Modes:
    - `'full_release'`: compares each system's published full-release headline score (old vs. new),
      while still computing exact `F->P` and `P->F` flips on shared `(page_id, test_id)` pairs.
    - `'matched_tests'`: restricts BOTH score deltas and `F->P`/`P->F` flips strictly to shared
      `(page_id, test_id)` pairs (isolating scorer / gold-edit / rerun impact).
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    if mode not in ("full_release", "matched_tests"):
        raise ValueError(f"mode must be 'full_release' or 'matched_tests', not {mode!r}")

    aliases = dict(system_aliases or {})

    # Find shared (page_id, test_id) pairs across the two results files via C++ PyArrow grouping.
    old_keys_tbl = pq.read_table(old_results_path, columns=["system", "page_id", "test_id", "result"])
    new_keys_tbl = pq.read_table(new_results_path, columns=["system", "page_id", "test_id", "result"])

    # Fast path when both files have identical row order on (system, page_id, test_id) and no aliases.
    pre_aligned = (
        not aliases
        and old_keys_tbl.num_rows == new_keys_tbl.num_rows
        and old_keys_tbl["system"].equals(new_keys_tbl["system"])
        and old_keys_tbl["page_id"].equals(new_keys_tbl["page_id"])
        and old_keys_tbl["test_id"].equals(new_keys_tbl["test_id"])
    )

    old_systems = {str(s) for s in pc.unique(old_keys_tbl["system"]).to_pylist()}
    new_systems = (
        old_systems if pre_aligned else {str(s) for s in pc.unique(new_keys_tbl["system"]).to_pylist()}
    )

    # Match overlapping systems (exact name or via `system_aliases`: old_name -> new_name).
    matched_systems: list[tuple[str, str]] = []
    for old_s in sorted(old_systems):
        target = aliases.get(old_s, old_s)
        if target in new_systems:
            matched_systems.append((old_s, target))

    old_matched_set = {a for a, _ in matched_systems}
    new_matched_set = {b for _, b in matched_systems}

    if pre_aligned:
        identical_key_set = True
        shared_pairs: set[tuple[str, str]] = set()
        paired = pa.table(
            {
                "system": old_keys_tbl["system"],
                "result_old": old_keys_tbl["result"],
                "result_new": new_keys_tbl["result"],
            }
        )
    else:
        old_uniq = old_keys_tbl.group_by(["page_id", "test_id"]).aggregate([])
        new_uniq = new_keys_tbl.group_by(["page_id", "test_id"]).aggregate([])
        old_pairs = set(zip(old_uniq["page_id"].to_pylist(), old_uniq["test_id"].to_pylist(), strict=True))
        new_pairs = set(zip(new_uniq["page_id"].to_pylist(), new_uniq["test_id"].to_pylist(), strict=True))
        identical_key_set = old_pairs == new_pairs
        shared_pairs = {(str(p), str(t)) for p, t in (old_pairs & new_pairs)}

        # Compute exact F->P / P->F flips on shared (page_id, test_id) pairs in C++ PyArrow.
        old_v_tbl = old_keys_tbl.filter(
            pc.is_in(old_keys_tbl["system"], value_set=pa.array(sorted(old_matched_set)))
        )
        new_v_tbl = new_keys_tbl.filter(
            pc.is_in(new_keys_tbl["system"], value_set=pa.array(sorted(new_matched_set)))
        )
        if aliases:
            mapped_sys = pa.array([aliases.get(str(s), str(s)) for s in old_v_tbl["system"].to_pylist()])
            old_v_tbl = old_v_tbl.set_column(old_v_tbl.schema.get_field_index("system"), "system", mapped_sys)

        if not identical_key_set:
            pids = [p for p, _ in shared_pairs]
            tids = [t for _, t in shared_pairs]
            old_shared = pa.table(
                {
                    "page_id": pa.array(pids, type=old_v_tbl.schema.field("page_id").type),
                    "test_id": pa.array(tids, type=old_v_tbl.schema.field("test_id").type),
                }
            )
            new_shared = pa.table(
                {
                    "page_id": pa.array(pids, type=new_v_tbl.schema.field("page_id").type),
                    "test_id": pa.array(tids, type=new_v_tbl.schema.field("test_id").type),
                }
            )
            old_v_tbl = old_v_tbl.join(old_shared, keys=["page_id", "test_id"], join_type="left semi")
            new_v_tbl = new_v_tbl.join(new_shared, keys=["page_id", "test_id"], join_type="left semi")

        # Normalize key/result column types across releases (e.g. string vs large_string).
        for col in ("system", "page_id", "test_id", "result"):
            if old_v_tbl.schema.field(col).type != pa.string():
                old_v_tbl = old_v_tbl.set_column(
                    old_v_tbl.schema.get_field_index(col), col, pc.cast(old_v_tbl[col], pa.string())
                )
            if new_v_tbl.schema.field(col).type != pa.string():
                new_v_tbl = new_v_tbl.set_column(
                    new_v_tbl.schema.get_field_index(col), col, pc.cast(new_v_tbl[col], pa.string())
                )

        if (
            old_v_tbl.num_rows == new_v_tbl.num_rows
            and old_v_tbl["system"].equals(new_v_tbl["system"])
            and old_v_tbl["page_id"].equals(new_v_tbl["page_id"])
            and old_v_tbl["test_id"].equals(new_v_tbl["test_id"])
        ):
            paired = pa.table(
                {
                    "system": old_v_tbl["system"],
                    "result_old": old_v_tbl["result"],
                    "result_new": new_v_tbl["result"],
                }
            )
        else:
            sort_spec = [("system", "ascending"), ("page_id", "ascending"), ("test_id", "ascending")]
            old_sorted = old_v_tbl.sort_by(sort_spec)
            new_sorted = new_v_tbl.sort_by(sort_spec)
            if (
                old_sorted.num_rows == new_sorted.num_rows
                and old_sorted["system"].equals(new_sorted["system"])
                and old_sorted["page_id"].equals(new_sorted["page_id"])
                and old_sorted["test_id"].equals(new_sorted["test_id"])
            ):
                paired = pa.table(
                    {
                        "system": old_sorted["system"],
                        "result_old": old_sorted["result"],
                        "result_new": new_sorted["result"],
                    }
                )
            else:
                paired = old_sorted.join(
                    new_sorted,
                    keys=["system", "page_id", "test_id"],
                    join_type="inner",
                    left_suffix="_old",
                    right_suffix="_new",
                ).select(["system", "result_old", "result_new"])

    valid_mask = pc.and_(
        pc.not_equal(paired["result_old"], "unsupported"),
        pc.not_equal(paired["result_new"], "unsupported"),
    )
    valid_tbl = paired.filter(valid_mask)
    valid_tbl = valid_tbl.append_column(
        "is_fp",
        pc.cast(
            pc.and_(pc.equal(valid_tbl["result_old"], "fail"), pc.equal(valid_tbl["result_new"], "pass")),
            "int64",
        ),
    )
    valid_tbl = valid_tbl.append_column(
        "is_pf",
        pc.cast(
            pc.and_(pc.equal(valid_tbl["result_old"], "pass"), pc.equal(valid_tbl["result_new"], "fail")),
            "int64",
        ),
    )
    flip_agg = (
        valid_tbl.group_by("system")
        .aggregate([("is_fp", "sum"), ("is_pf", "sum"), ("result_old", "count")])
        .to_pylist()
    )
    flips_by_sys = {
        str(r["system"]): (int(r["is_fp_sum"]), int(r["is_pf_sum"]), int(r["result_old_count"]))
        for r in flip_agg
    }

    if mode == "full_release" or identical_key_set:
        old_scores, _ = _score_from_results_parquet(old_results_path, filter_systems=old_matched_set)
        new_scores, _ = _score_from_results_parquet(new_results_path, filter_systems=new_matched_set)
        metric = "headline_full_release_pp" if mode == "full_release" else "headline_matched_tests_pp"
    else:
        old_scores, _ = _score_from_results_parquet(
            old_results_path, filter_keys=shared_pairs, filter_systems=old_matched_set
        )
        new_scores, _ = _score_from_results_parquet(
            new_results_path, filter_keys=shared_pairs, filter_systems=new_matched_set
        )
        metric = "headline_matched_tests_pp"

    per_system: list[dict[str, Any]] = []
    for old_s, new_s in matched_systems:
        f_to_p, p_to_f, compared = flips_by_sys.get(new_s, (0, 0, 0))

        os_rec = old_scores.get(old_s, {"headline": None, "families": {}})
        ns_rec = new_scores.get(new_s, {"headline": None, "families": {}})
        old_hl = os_rec["headline"]
        new_hl = ns_rec["headline"]
        delta_hl = round(new_hl - old_hl, 4) if (old_hl is not None and new_hl is not None) else None

        fam_deltas: dict[str, float | None] = {}
        for fam in ALL_FAMILIES:
            ov = os_rec["families"].get(fam)
            nv = ns_rec["families"].get(fam)
            fam_deltas[fam] = round(nv - ov, 4) if (ov is not None and nv is not None) else None

        per_system.append(
            {
                "system": new_s,
                "old_system": old_s,
                "is_datalab": is_datalab_system(new_s, extra_datalab=extra_datalab),
                "old_score": round(old_hl, 4) if old_hl is not None else None,
                "new_score": round(new_hl, 4) if new_hl is not None else None,
                "delta": delta_hl,
                "family_deltas": fam_deltas,
                "compared_tests": compared,
                "f_to_p": f_to_p,
                "p_to_f": p_to_f,
                "net_flips": f_to_p - p_to_f,
            }
        )

    return _assemble_delta_report(
        source_kind=f"results.parquet ({mode})",
        old_label=old_label,
        new_label=new_label,
        metric=metric,
        per_system=per_system,
    )


def delta_from_diff_grades(
    reports: Mapping[str, Mapping[str, Any]],
    *,
    old_label: str | None = None,
    new_label: str | None = None,
    extra_datalab: Iterable[str] = (),
) -> dict[str, Any]:
    """Compute a Symmetric Datalab-vs-Field Delta report from per-system `bench diff-grades` JSON reports.

    Each report in `reports` maps `system_name -> diff_grades_dict` (matching
    `benchmarks/bench/grade_diff.py`: `compared`, `f_to_p`, `p_to_f`, `net`, `same_pass`,
    `same_fail`, `old_ver`, `new_ver`, and optional `old_score`/`new_score` in percentage points).
    When `old_score`/`new_score` are absent, computes exact flat test pass-rate percentages from
    `same_pass`, `p_to_f`, `f_to_p`, and `compared`."""
    if not reports:
        raise ValueError("delta_from_diff_grades requires at least one system report")

    first = next(iter(reports.values()))
    resolved_old = old_label or str(first.get("old_ver") or "old")
    resolved_new = new_label or str(first.get("new_ver") or "new")
    uses_explicit_scores = all("old_score" in r and "new_score" in r for r in reports.values())

    per_system: list[dict[str, Any]] = []
    for sys_name, rep in sorted(reports.items()):
        compared = int(rep.get("compared", 0))
        f_to_p = int(rep.get("f_to_p", 0))
        p_to_f = int(rep.get("p_to_f", 0))
        net = int(rep.get("net", f_to_p - p_to_f))
        same_pass = int(rep.get("same_pass", 0))

        if (
            "old_score" in rep
            and "new_score" in rep
            and rep["old_score"] is not None
            and rep["new_score"] is not None
        ):
            old_score = float(rep["old_score"])
            new_score = float(rep["new_score"])
            delta = round(new_score - old_score, 4)
        elif compared > 0:
            old_pass = same_pass + p_to_f
            new_pass = same_pass + f_to_p
            old_score = round(100.0 * old_pass / compared, 4)
            new_score = round(100.0 * new_pass / compared, 4)
            delta = round(100.0 * net / compared, 4)
        else:
            old_score = new_score = delta = None

        per_system.append(
            {
                "system": sys_name,
                "old_system": sys_name,
                "is_datalab": is_datalab_system(sys_name, extra_datalab=extra_datalab),
                "old_score": round(old_score, 4) if old_score is not None else None,
                "new_score": round(new_score, 4) if new_score is not None else None,
                "delta": delta,
                "family_deltas": {},
                "compared_tests": compared,
                "f_to_p": f_to_p,
                "p_to_f": p_to_f,
                "net_flips": net,
            }
        )

    return _assemble_delta_report(
        source_kind="bench diff-grades",
        old_label=resolved_old,
        new_label=resolved_new,
        metric="score_delta_pp" if uses_explicit_scores else "test_pass_rate_delta_pp",
        per_system=per_system,
    )


def load_diff_grades_dir(folder: Path) -> dict[str, dict[str, Any]]:
    """Load `<system>.json` files (or a single `{system: report}` JSON bundle) from `bench diff-grades`."""
    if folder.is_file():
        data = json.loads(folder.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{folder}: expected a JSON object mapping system -> diff-grades report")
        if "compared" in data and "f_to_p" in data:
            return {folder.stem: data}
        return {str(k): v for k, v in data.items()}
    if not folder.is_dir():
        raise ValueError(f"{folder}: no such file or directory")
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(folder.glob("*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        name = str(rec.get("system") or path.stem)
        out[name] = rec
    if not out:
        raise ValueError(f"{folder}: no *.json diff-grades reports found")
    return out


# ---------------------------------------------------------------------------- opb verify-release


def recompute_leaderboard_from_results(results_path: Path) -> list[dict[str, Any]]:
    """Recompute every system's `headline`, `text`, `tables`, `layout`, `format`, and headline `rank`
    from `results.parquet`, matching `omni_parse_bench.scorers.unit_tests.summarize()`."""
    scores, _ = _score_from_results_parquet(results_path)
    headline_rows: list[dict[str, Any]] = []
    no_headline_rows: list[dict[str, Any]] = []

    for sys_name, rec in scores.items():
        row = {
            "system": sys_name,
            "headline": round(rec["headline"], 2) if rec["headline"] is not None else None,
            "headline_exact": rec["headline"],
            "text": round(rec["families"]["text"], 2) if rec["families"]["text"] is not None else None,
            "tables": round(rec["families"]["tables"], 2) if rec["families"]["tables"] is not None else None,
            "layout": round(rec["families"]["layout"], 2) if rec["families"]["layout"] is not None else None,
            "format": round(rec["families"]["format"], 2) if rec["families"]["format"] is not None else None,
        }
        if row["headline"] is not None:
            headline_rows.append(row)
        else:
            no_headline_rows.append(row)

    headline_rows.sort(key=lambda r: (-(r["headline_exact"] or 0.0), r["system"]))
    for rank, row in enumerate(headline_rows, start=1):
        row["rank"] = rank

    no_headline_rows.sort(key=lambda r: (-(r["text"] or 0.0), r["system"]))
    for row in no_headline_rows:
        row["rank"] = None

    return headline_rows + no_headline_rows


def _parse_optional_float(val: str | None) -> float | None:
    if val is None or str(val).strip() == "":
        return None
    return float(val)


def _parse_optional_int(val: str | None) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    return int(val)


def verify_release(
    dataset_dir: Path,
    *,
    releases_json: Path | None = None,
    release_tag: str | None = None,
    expected_hashes: Mapping[str, str] | None = None,
    tolerance: float = 0.01,
) -> dict[str, Any]:
    """Verify a dataset release directory's SHA-256 integrity and `leaderboard.csv` rollup.

    Checks performed:
    1. Required files (`manifest.parquet`, `results.parquet`) exist and are readable Parquet files.
    2. SHA-256 hashes of `manifest.parquet`, `results.parquet`, `leaderboard.csv` (when present), and
       `gold/` tree match expected hashes from `releases_json` (for `release_tag`) and/or `expected_hashes`.
    3. Every `gt_path` named in `manifest.parquet` exists when `gold/` is present locally.
    4. When `leaderboard.csv` is present, recomputes all 5 score columns (`headline`, `text`, `tables`,
       `layout`, `format`) and headline rank ordering from `results.parquet` and checks agreement within
       `tolerance` percentage points.
    """
    import pyarrow.parquet as pq

    root = Path(dataset_dir)
    if not root.is_dir():
        raise ValueError(f"{root}: not a directory")

    errors: list[str] = []
    checks: dict[str, Any] = {}
    computed_hashes: dict[str, Any] = {}

    manifest_path = root / "manifest.parquet"
    results_path = root / "results.parquet"
    leaderboard_path = root / "leaderboard.csv"

    for fname, path in (("manifest.parquet", manifest_path), ("results.parquet", results_path)):
        if not path.is_file():
            errors.append(f"missing required file: {fname}")
        else:
            computed_hashes[fname] = sha256_file(path)

    if leaderboard_path.is_file():
        computed_hashes["leaderboard.csv"] = sha256_file(leaderboard_path)

    # Resolve expected hashes from releases_json + explicit expected_hashes.
    want_hashes: dict[str, str] = {}
    want_gold_tree: dict[str, Any] | None = None
    matched_release: dict[str, Any] | None = None
    if releases_json is not None:
        audit_doc = json.loads(Path(releases_json).read_text(encoding="utf-8"))
        rels = audit_doc.get("releases", [])
        if release_tag:
            matches = [r for r in rels if r.get("dataset_tag") == release_tag]
            if not matches:
                errors.append(f"release tag {release_tag!r} not found in {releases_json}")
            else:
                matched_release = matches[0]
        elif rels:
            matched_release = rels[-1]
        if matched_release is not None:
            for k, v in (matched_release.get("sha256") or {}).items():
                if k == "gold_tree" and isinstance(v, dict):
                    want_gold_tree = v
                elif isinstance(v, str):
                    want_hashes[k] = v

    if expected_hashes:
        want_hashes.update({str(k): str(v) for k, v in expected_hashes.items()})

    # Hash any additional expected files (e.g. leaderboard.md, eval.yaml, data/*.parquet) present locally.
    for fname in sorted(want_hashes):
        if fname not in computed_hashes:
            fpath = root / fname
            if fpath.is_file():
                computed_hashes[fname] = sha256_file(fpath)

    # Check manifest/results/leaderboard and any extra expected hashes.
    hash_results: dict[str, dict[str, Any]] = {}
    for fname, actual in computed_hashes.items():
        expected = want_hashes.get(fname)
        matched = (actual == expected) if expected is not None else None
        hash_results[fname] = {"actual": actual, "expected": expected, "ok": matched}
        if matched is False:
            errors.append(f"{fname} sha256 mismatch: expected {expected}, got {actual}")
    for fname, expected in want_hashes.items():
        if fname not in computed_hashes:
            hash_results[fname] = {"actual": None, "expected": expected, "ok": False}
            errors.append(f"expected file {fname} is missing (expected sha256 {expected})")
    checks["hashes"] = hash_results

    # Check manifest & gold directory consistency.
    manifest_rows = 0
    if manifest_path.is_file():
        m_tbl = pq.read_table(manifest_path, columns=["page_id", "gt_path"])
        manifest_rows = m_tbl.num_rows
        gold_dir = root / "gold"
        if gold_dir.is_dir():
            missing_gold = [str(gt) for gt in m_tbl["gt_path"].to_pylist() if not (root / str(gt)).is_file()]
            want_kind = (
                str(want_gold_tree.get("hash_kind"))
                if want_gold_tree is not None
                and want_gold_tree.get("hash_kind") in ("file_sha256", "hf_git_blob_id")
                else "file_sha256"
            )
            gold_sha, gold_count = gold_tree_sha256_local(root, hash_kind=want_kind)
            computed_hashes["gold_tree"] = {
                "sha256": gold_sha,
                "files": gold_count,
                "hash_kind": want_kind,
            }
            gold_hash_ok: bool | None = None
            if want_gold_tree is not None and want_gold_tree.get("hash_kind") in (
                "file_sha256",
                "hf_git_blob_id",
            ):
                gold_hash_ok = gold_sha == want_gold_tree.get("sha256")
                if not gold_hash_ok:
                    errors.append(
                        f"gold_tree sha256 mismatch ({want_kind}): "
                        f"expected {want_gold_tree.get('sha256')}, got {gold_sha}"
                    )
            if missing_gold:
                errors.append(f"missing {len(missing_gold)} gold file(s), e.g. {missing_gold[:3]}")
            checks["manifest_gold"] = {
                "manifest_pages": manifest_rows,
                "gold_files": gold_count,
                "missing_gold": len(missing_gold),
                "gold_tree_hash_ok": gold_hash_ok,
                "ok": len(missing_gold) == 0 and (gold_hash_ok is not False),
            }
        else:
            checks["manifest_gold"] = {
                "manifest_pages": manifest_rows,
                "gold_files": None,
                "missing_gold": None,
                "gold_tree_hash_ok": None,
                "ok": True,
                "note": "gold/ directory not present locally; skipped local gold file verification",
            }

    # Recompute and verify leaderboard.csv from results.parquet.
    lb_summary: dict[str, Any] = {"present": leaderboard_path.is_file()}
    if results_path.is_file():
        recomputed = recompute_leaderboard_from_results(results_path)
        recomp_by_sys = {r["system"]: r for r in recomputed}
        lb_summary["recomputed_systems"] = len(recomputed)
        lb_summary["recomputed_headline_systems"] = sum(1 for r in recomputed if r["headline"] is not None)

        if leaderboard_path.is_file():
            with leaderboard_path.open(encoding="utf-8", newline="") as fh:
                csv_rows = list(csv.DictReader(fh))
            csv_by_sys = {r["system"]: r for r in csv_rows}

            missing_in_csv = sorted(set(recomp_by_sys) - set(csv_by_sys))
            extra_in_csv = sorted(set(csv_by_sys) - set(recomp_by_sys))
            score_mismatches: list[dict[str, Any]] = []
            rank_mismatches: list[dict[str, Any]] = []
            max_abs_diff = 0.0

            if missing_in_csv:
                errors.append(
                    f"leaderboard.csv missing {len(missing_in_csv)} system(s): {missing_in_csv[:5]}"
                )
            if extra_in_csv:
                errors.append(f"leaderboard.csv has {len(extra_in_csv)} extra system(s): {extra_in_csv[:5]}")

            # Check score columns for every overlapping system.
            for sys_name in sorted(set(recomp_by_sys) & set(csv_by_sys)):
                rec = recomp_by_sys[sys_name]
                csv_r = csv_by_sys[sys_name]
                for col in SCORE_COLUMNS:
                    if col not in csv_r:
                        continue
                    exp_v = rec[col]
                    got_v = _parse_optional_float(csv_r[col])
                    if exp_v is None and got_v is None:
                        continue
                    if (exp_v is None) != (got_v is None):
                        score_mismatches.append(
                            {"system": sys_name, "column": col, "recomputed": exp_v, "csv": got_v}
                        )
                        continue
                    diff = abs(float(exp_v) - float(got_v))
                    if math.isfinite(diff):
                        max_abs_diff = max(max_abs_diff, diff)
                    if diff > tolerance + 1e-9:
                        score_mismatches.append(
                            {
                                "system": sys_name,
                                "column": col,
                                "recomputed": exp_v,
                                "csv": got_v,
                                "abs_diff": round(diff, 6),
                            }
                        )

            # Check headline rank ordering consistency (allowing ties within tolerance).
            ranked_csv = [
                (r["system"], _parse_optional_int(r.get("rank")), _parse_optional_float(r.get("headline")))
                for r in csv_rows
                if _parse_optional_int(r.get("rank")) is not None
            ]
            ranked_csv.sort(key=lambda x: x[1] or 0)
            for idx, (sys_name, rank_val, _) in enumerate(ranked_csv, start=1):
                if rank_val != idx:
                    rank_mismatches.append(
                        {
                            "system": sys_name,
                            "expected_rank": idx,
                            "csv_rank": rank_val,
                            "why": "non-contiguous",
                        }
                    )
            for (s_prev, r_prev, _), (s_cur, r_cur, _) in zip(ranked_csv, ranked_csv[1:], strict=False):
                hp = recomp_by_sys.get(s_prev, {}).get("headline_exact")
                hc = recomp_by_sys.get(s_cur, {}).get("headline_exact")
                if hp is not None and hc is not None and hc - hp > tolerance + 1e-9:
                    rank_mismatches.append(
                        {
                            "prev_system": s_prev,
                            "prev_rank": r_prev,
                            "prev_headline": round(hp, 4),
                            "cur_system": s_cur,
                            "cur_rank": r_cur,
                            "cur_headline": round(hc, 4),
                            "why": "out_of_order",
                        }
                    )

            if score_mismatches:
                errors.append(
                    f"leaderboard.csv has {len(score_mismatches)} score mismatch(es) > {tolerance}pp"
                )
            if rank_mismatches:
                errors.append(f"leaderboard.csv has {len(rank_mismatches)} rank ordering issue(s)")

            lb_summary |= {
                "csv_rows": len(csv_rows),
                "missing_in_csv": missing_in_csv,
                "extra_in_csv": extra_in_csv,
                "max_abs_diff_pp": round(max_abs_diff, 6),
                "tolerance_pp": tolerance,
                "score_mismatches": score_mismatches,
                "rank_mismatches": rank_mismatches,
                "ok": not (missing_in_csv or extra_in_csv or score_mismatches or rank_mismatches),
            }
        else:
            lb_summary["ok"] = True
            lb_summary["note"] = (
                "leaderboard.csv not present in this release; recomputed scores from results.parquet"
            )
        checks["leaderboard"] = lb_summary

    return {
        "ok": len(errors) == 0,
        "dataset_dir": str(root),
        "release_tag": release_tag or (matched_release["dataset_tag"] if matched_release else None),
        "hashes": computed_hashes,
        "checks": checks,
        "errors": errors,
    }


# ---------------------------------------------------------------------------- Markdown Renderers


def _fmt_signed(val: int | float | None, *, decimals: int = 0, suffix: str = "") -> str:
    if val is None:
        return "—"
    if decimals == 0:
        sign = "+" if val > 0 else ""
        return f"{sign}{int(val):,}{suffix}"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.{decimals}f}{suffix}"


def _fmt_opt_float(val: float | None, decimals: int = 2) -> str:
    return "—" if val is None else f"{val:.{decimals}f}"


def render_delta_table_markdown(delta_report: Mapping[str, Any], *, max_systems: int | None = None) -> str:
    """Render a Symmetric Datalab-vs-Field Delta report as concise GitHub-Flavored Markdown."""
    s = delta_report["summary"]
    dl = s["datalab"]
    fl = s["non_datalab"]
    al = s["all_systems"]
    gap = s["datalab_minus_field_mean_delta"]

    old_l, new_l = delta_report["old_label"], delta_report["new_label"]
    lines = [
        f"### Symmetric Datalab-vs-Field Delta (`{old_l} -> {new_l}`)",
        "",
        f"- **Source:** `{delta_report['source_kind']}` · **Metric:** `{delta_report['metric']}`",
        f"- **Datalab − Field mean Δ:** `{_fmt_signed(gap, decimals=2, suffix=' pp')}`",
        "",
        "| Cohort | Systems (scored / total) | Mean Δ (pp) | Median Δ (pp) | Max Δ (pp) "
        "| Min Δ (pp) | Max |Δ| (pp) | F→P | P→F | Net flips | Flip rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, row in (("Datalab", dl), ("Non-Datalab (Field)", fl), ("All matched", al)):
        max_cell = (
            f"{_fmt_signed(row['max_delta'], decimals=2)} ({row['max_delta_system']})"
            if row["max_delta"] is not None
            else "—"
        )
        min_cell = (
            f"{_fmt_signed(row['min_delta'], decimals=2)} ({row['min_delta_system']})"
            if row["min_delta"] is not None
            else "—"
        )
        lines.append(
            f"| {label} | {row['n_systems_with_delta']} / {row['n_systems_total']} "
            f"| {_fmt_signed(row['mean_delta'], decimals=2)} "
            f"| {_fmt_signed(row['median_delta'], decimals=2)} "
            f"| {max_cell} | {min_cell} "
            f"| {_fmt_opt_float(row['max_abs_delta'], 2)} "
            f"| {row['f_to_p']:,} | {row['p_to_f']:,} | {_fmt_signed(row['net_flips'])} "
            f"| {row['flip_rate_pct']:.2f}% |"
        )

    systems = list(delta_report["systems"])
    if max_systems is not None:
        systems = systems[:max_systems]
    lines += [
        "",
        "| System | Cohort | Old | New | Δ (pp) | Compared tests | F→P | P→F | Net flips |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in systems:
        cohort = "Datalab" if r["is_datalab"] else "Field"
        lines.append(
            f"| {r['system']} | {cohort} "
            f"| {_fmt_opt_float(r['old_score'], 2)} | {_fmt_opt_float(r['new_score'], 2)} "
            f"| {_fmt_signed(r['delta'], decimals=2)} "
            f"| {r['compared_tests']:,} | {r['f_to_p']:,} | {r['p_to_f']:,} | {_fmt_signed(r['net_flips'])} |"
        )
    return "\n".join(lines) + "\n"


def render_hf_changelog(
    audit: Mapping[str, Any],
    *,
    delta_reports_by_transition: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> str:
    """Render an HF Dataset `CHANGELOG.md` from an `audit/releases.json` dictionary."""
    releases = list(audit["releases"])
    transitions = {(t["from_tag"], t["to_tag"]): t for t in audit.get("transitions", ())}
    lines = [
        f"# Dataset Changelog — `{audit['repo_id']}`",
        "",
        "Auto-generated release audit with exact `(dataset_tag, hf_sha, scorer_ver, opb_sha)` 4-tuples, "
        "SHA-256 digests, semantic page/test diffs by suite and family, and noise-filtered commit history.",
        "",
        "## Release Provenance Matrix",
        "",
        "| Tag | Date (UTC) | `hf_sha` | `scorer_ver` | `opb_sha` | Pages | Tests | Systems "
        "| `manifest.parquet` SHA-256 | `results.parquet` SHA-256 |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    for rel in reversed(releases):
        dt = (rel.get("created_at") or "—")[:10]
        m_sha = rel["sha256"]["manifest.parquet"][:12]
        r_sha = rel["sha256"]["results.parquet"][:12]
        hf_s = f"`{rel['hf_sha'][:10]}`"
        if rel.get("tag_object_sha"):
            hf_s = f"`{rel['hf_sha'][:10]}` (tag `{rel['tag_object_sha'][:8]}`)"
        opb_s = f"`{rel['opb_sha'][:10]}`" if rel.get("opb_sha") else "—"
        lines.append(
            f"| `{rel['dataset_tag']}` | {dt} | {hf_s} | `{rel['scorer_ver'] or '—'}` | {opb_s} "
            f"| {rel['counts']['pages']:,} | {rel['counts']['tests']:,} | {rel['counts']['systems']} "
            f"| `{m_sha}` | `{r_sha}` |"
        )

    # Newest release first.
    for idx in range(len(releases) - 1, -1, -1):
        rel = releases[idx]
        tag = rel["dataset_tag"]
        dt = (rel.get("created_at") or "—")[:10]
        lines += [
            "",
            f"## `{tag}` ({dt})",
            "",
            f"- **4-tuple:** `({tag}, {rel['hf_sha']}, {rel['scorer_ver']}, {rel['opb_sha']})`",
        ]
        if rel.get("tag_object_sha"):
            lines.append(f"- **Annotated tag object SHA:** `{rel['tag_object_sha']}`")
        lines += [
            f"- **Counts:** `{rel['counts']['pages']:,}` pages · "
            f"`{rel['counts']['documents']:,}` documents · "
            f"`{rel['counts']['suites']}` suites · `{rel['counts']['tests']:,}` tests · "
            f"`{rel['counts']['systems']}` graded systems",
            f"- **`manifest.parquet` SHA-256:** `{rel['sha256']['manifest.parquet']}`",
            f"- **`results.parquet` SHA-256:** `{rel['sha256']['results.parquet']}`",
        ]
        if "leaderboard.csv" in rel["sha256"]:
            lines.append(f"- **`leaderboard.csv` SHA-256:** `{rel['sha256']['leaderboard.csv']}`")
        for extra_key in sorted(
            k
            for k in rel["sha256"]
            if k not in ("manifest.parquet", "results.parquet", "leaderboard.csv", "gold_tree")
            and isinstance(rel["sha256"][k], str)
        ):
            lines.append(f"- **`{extra_key}` SHA-256:** `{rel['sha256'][extra_key]}`")
        if "gold_tree" in rel["sha256"]:
            gt = rel["sha256"]["gold_tree"]
            lines.append(
                f"- **`gold/` tree SHA-256 (`{gt['hash_kind']}`, {gt['files']:,} files):** `{gt['sha256']}`"
            )

        if idx > 0:
            prev_tag = releases[idx - 1]["dataset_tag"]
            tr = transitions[(prev_tag, tag)]
            p_diff = tr["pages"]
            t_diff = tr["tests"]
            lines += [
                "",
                f"### Semantic Diff: `{prev_tag} -> {tag}`",
                "",
                f"- **Pages:** `{p_diff['old']:,} -> {p_diff['new']:,}` "
                f"(`+{p_diff['added']:,}` added, `-{p_diff['removed']:,}` removed, "
                f"`{p_diff['retained']:,}` retained, `{p_diff['manifest_edited']:,}` manifest-edited"
                + (
                    f", `{p_diff['gold_files_modified']:,}` retained gold files modified"
                    if p_diff["gold_files_modified"] is not None
                    else ""
                )
                + ")",
                f"- **Tests:** `{t_diff['old']:,} -> {t_diff['new']:,}` "
                f"(`+{t_diff['added']:,}` added, `-{t_diff['removed']:,}` removed, "
                f"`{t_diff['retained']:,}` retained, `{t_diff['edited']:,}` edited "
                f"[{tr['edit_comparison_basis']}], "
                f"`{t_diff['quarantined']:,}` quarantined)",
            ]
            if p_diff["suites_added"]:
                added_s = ", ".join(f"`{x}`" for x in p_diff["suites_added"])
                lines.append(f"- **Suites added ({len(p_diff['suites_added'])}):** {added_s}")
            if p_diff["suites_removed"]:
                removed_s = ", ".join(f"`{x}`" for x in p_diff["suites_removed"])
                lines.append(f"- **Suites removed ({len(p_diff['suites_removed'])}):** {removed_s}")

            lines += [
                "",
                "#### Test Diff by Family",
                "",
                "| Family | Old | New | Added | Removed | Retained | Edited | Quarantined | Net |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for fam, row in t_diff["by_family"].items():
                lines.append(
                    f"| `{fam}` | {row['old']:,} | {row['new']:,} | +{row['added']:,} "
                    f"| -{row['removed']:,} | {row['retained']:,} | {row['edited']:,} "
                    f"| {row['quarantined']:,} | {_fmt_signed(row['net'])} |"
                )

            lines += [
                "",
                "#### Page & Test Diff by Suite",
                "",
                "| Suite | Pages (Old → New) | Pages Net | Tests (Old → New) "
                "| Tests Added | Tests Removed | Tests Edited | Tests Net |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for suite in sorted(set(p_diff["by_suite"]) | set(t_diff["by_suite"])):
                pr = p_diff["by_suite"].get(suite, {"old": 0, "new": 0, "net": 0})
                tr_s = t_diff["by_suite"].get(
                    suite, {"old": 0, "new": 0, "added": 0, "removed": 0, "edited": 0, "net": 0}
                )
                lines.append(
                    f"| `{suite}` | {pr['old']:,} → {pr['new']:,} | {_fmt_signed(pr['net'])} "
                    f"| {tr_s['old']:,} → {tr_s['new']:,} | +{tr_s['added']:,} | -{tr_s['removed']:,} "
                    f"| {tr_s['edited']:,} | {_fmt_signed(tr_s['net'])} |"
                )

            if delta_reports_by_transition:
                for drep in delta_reports_by_transition.get(f"{prev_tag}->{tag}", ()):
                    lines += ["", render_delta_table_markdown(drep).rstrip()]

            c_sum = tr["commits"]
            lines += [
                "",
                f"#### Classified Commits (`{prev_tag}..{tag}`)",
                "",
                f"Raw commits: `{c_sum['raw_commit_count']}` · "
                f"Logical commits: `{c_sum['logical_commit_count']}` · "
                f"Collapsed LFS chunks: `{c_sum['collapsed_lfs_chunks']}` · "
                f"Breakdown: `gold/data={c_sum['category_counts']['gold/data']}`, "
                f"`results-only={c_sum['category_counts']['results-only']}`, "
                f"`cosmetic={c_sum['category_counts']['cosmetic']}`",
                "",
                "| Commit | Date | Category | Title | Collapsed LFS Chunks |",
                "| --- | --- | --- | --- | ---: |",
            ]
            for c in c_sum["commits"]:
                lines.append(
                    f"| `{c['commit_id'][:10]}` | {c['created_at'][:10]} | `{c['category']}` "
                    f"| {c['title']} | {c['collapsed_chunks']} |"
                )
        elif "initial_release_commits" in audit:
            c_sum = audit["initial_release_commits"]
            lines += [
                "",
                f"### Classified Commit History (through `{tag}`)",
                "",
                f"Raw commits: `{c_sum['raw_commit_count']}` · "
                f"Logical commits: `{c_sum['logical_commit_count']}` · "
                f"Collapsed LFS chunks: `{c_sum['collapsed_lfs_chunks']}` · "
                f"Breakdown: `gold/data={c_sum['category_counts']['gold/data']}`, "
                f"`results-only={c_sum['category_counts']['results-only']}`, "
                f"`cosmetic={c_sum['category_counts']['cosmetic']}`",
                "",
                "| Commit | Date | Category | Title |",
                "| --- | --- | --- | --- |",
            ]
            for c in c_sum["commits"]:
                lines.append(
                    f"| `{c['commit_id'][:10]}` | {c['created_at'][:10]} | `{c['category']}` | {c['title']} |"
                )

    if "staged_errata" in audit:
        se = audit["staged_errata"]
        lines += [
            "",
            f"## Staged Errata Ledger (`{se['path']}`)",
            "",
            f"- **Target release:** `{se['target_release']}` "
            f"(applies to frozen `{se['applies_to_frozen_tag']}`; "
            f"mutates frozen `{se['applies_to_frozen_tag']}`: `false`)",
            f"- **Quarantined wrong-gold entries:** `{se['count']}` · **SHA-256:** `{se['sha256']}`",
            f"- **By suite:** {', '.join(f'`{k}` ({v})' for k, v in se['by_suite'].items())}",
            f"- **By category:** {', '.join(f'`{k}` ({v})' for k, v in se['by_category'].items())}",
        ]

    if "unreleased_main_commits" in audit:
        u_sum = audit["unreleased_main_commits"]
        if u_sum["commits"]:
            lines += [
                "",
                "## Post-Release Commits on `main` (Untagged)",
                "",
                "| Commit | Date | Category | Title |",
                "| --- | --- | --- | --- |",
            ]
            for c in u_sum["commits"]:
                lines.append(
                    f"| `{c['commit_id'][:10]}` | {c['created_at'][:10]} | `{c['category']}` | {c['title']} |"
                )

    return "\n".join(lines) + "\n"
