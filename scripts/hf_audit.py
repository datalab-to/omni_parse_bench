"""Read-only Hugging Face dataset audit, delta-table, and release-verification prototype CLI.

Usage:
    # 1. Build HF Dataset CHANGELOG.md + audit/releases.json from HF Hub tags (strictly read-only):
    uv run python scripts/hf_audit.py build-audit \
        --repo datalab-to/omni_parse_bench \
        --tags v1.0 v1.1 \
        --out-json artifacts/releases_preview.json \
        --out-changelog artifacts/HF_AUDIT_PREVIEW_CHANGELOG.md

    # 2. Compute a Symmetric Datalab-vs-Field Delta table from results.parquet or bench diff-grades:
    uv run python scripts/hf_audit.py delta-table \
        --old-results <v1.0/results.parquet> --new-results <v1.1/results.parquet> \
        --old-label v1.0 --new-label v1.1 --mode matched_tests

    uv run python scripts/hf_audit.py delta-table \
        --diff-grades <dir-or-json> --out-md delta.md --out-json delta.json

    # 3. Verify a local dataset release directory (same engine as `opb verify-release`):
    uv run python scripts/hf_audit.py verify-release <dataset_dir> --releases-json releases.json --tag v1.1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from omni_parse_bench import audit

ROOT = Path(__file__).resolve().parents[1]


def _fetch_hf_snapshot(
    repo_id: str,
    tag: str,
    *,
    tag_object_sha: str | None = None,
    cache_dir: str | None = None,
) -> tuple[audit.ReleaseSnapshot, list[audit.CommitRecord]]:
    """Fetch a dataset release's audit inputs read-only via `huggingface_hub` (reusing local cache)."""
    from huggingface_hub import HfApi, hf_hub_download

    api = HfApi()
    info = api.dataset_info(repo_id, revision=tag)
    hf_sha = info.sha

    raw_commits = api.list_repo_commits(repo_id, repo_type="dataset", revision=tag)
    commits = [
        audit.CommitRecord(
            commit_id=c.commit_id,
            created_at=c.created_at.isoformat(),
            title=c.title,
            message=c.message or "",
            authors=tuple(c.authors or ()),
        )
        for c in raw_commits
    ]

    top_files = {
        item.path: item
        for item in api.list_repo_tree(repo_id, repo_type="dataset", revision=tag, recursive=False)
    }

    def dl(filename: str) -> Path:
        return Path(
            hf_hub_download(
                repo_id,
                filename,
                repo_type="dataset",
                revision=tag,
                cache_dir=cache_dir,
            )
        )

    manifest_path = dl("manifest.parquet")
    results_path = dl("results.parquet")
    leaderboard_csv_path = dl("leaderboard.csv") if "leaderboard.csv" in top_files else None
    eval_yaml_path = dl("eval.yaml") if "eval.yaml" in top_files else None
    errata_path = dl("errata.jsonl") if "errata.jsonl" in top_files else None

    extra_files: list[tuple[str, Path]] = []
    for extra_name in ("leaderboard.md", "eval.yaml", "README.md"):
        if extra_name in top_files:
            extra_files.append((extra_name, dl(extra_name)))
    if "data" in top_files:
        for df in api.list_repo_tree(repo_id, repo_type="dataset", revision=tag, path_in_repo="data"):
            if df.path.endswith(".parquet") and df.path in (
                "data/frontier_llm.parquet",
                "data/open_weight.parquet",
                "data/parsing_api.parquet",
            ):
                extra_files.append((df.path, dl(df.path)))

    gold_entries = [
        (f.path, str(f.blob_id))
        for f in api.list_repo_tree(repo_id, repo_type="dataset", revision=tag, path_in_repo="gold")
        if getattr(f, "blob_id", None)
    ]

    snap_dir = manifest_path.parent
    local_gold_dir = snap_dir / "gold"
    has_full_local_gold = local_gold_dir.is_dir() and len(list(local_gold_dir.glob("*.json"))) == len(
        gold_entries
    )

    snap = audit.ReleaseSnapshot(
        dataset_tag=tag,
        hf_sha=hf_sha,
        tag_object_sha=tag_object_sha,
        manifest_path=manifest_path,
        results_path=results_path,
        leaderboard_csv_path=leaderboard_csv_path,
        eval_yaml_path=eval_yaml_path,
        errata_path=errata_path,
        extra_files=tuple(sorted(extra_files)),
        dataset_dir=snap_dir if has_full_local_gold else None,
        gold_tree_entries=gold_entries,
        gold_tree_hash_kind="hf_git_blob_id",
        commits=tuple(commits),
        created_at=commits[0].created_at if commits else None,
    )
    return snap, commits


def cmd_build_audit(args: argparse.Namespace) -> int:
    """Build `audit/releases.json` and HF Dataset `CHANGELOG.md` from HF Hub tags (read-only)."""
    from huggingface_hub import HfApi

    api = HfApi()
    refs = api.list_repo_refs(args.repo, repo_type="dataset")
    tag_obj_map = {t.name: t.target_commit for t in refs.tags}

    snapshots: list[audit.ReleaseSnapshot] = []
    commits_per_tag: list[list[audit.CommitRecord]] = []
    for tag in args.tags:
        snap, commits = _fetch_hf_snapshot(
            args.repo,
            tag,
            tag_object_sha=tag_obj_map.get(tag),
            cache_dir=args.cache_dir,
        )
        snapshots.append(snap)
        commits_per_tag.append(commits)

    transitions_commits: dict[tuple[str, str], list[audit.CommitRecord]] = {}
    for i in range(1, len(snapshots)):
        old_ids = {c.commit_id for c in commits_per_tag[i - 1]}
        between = [c for c in commits_per_tag[i] if c.commit_id not in old_ids]
        transitions_commits[(snapshots[i - 1].dataset_tag, snapshots[i].dataset_tag)] = between

    # Also capture any untagged commits on `main` after the latest tag.
    main_commits = [
        audit.CommitRecord(
            commit_id=c.commit_id,
            created_at=c.created_at.isoformat(),
            title=c.title,
            message=c.message or "",
            authors=tuple(c.authors or ()),
        )
        for c in api.list_repo_commits(args.repo, repo_type="dataset", revision="main")
    ]
    latest_ids = {c.commit_id for c in commits_per_tag[-1]}
    post_latest = [c for c in main_commits if c.commit_id not in latest_ids]

    audit_doc = audit.build_releases_audit(
        snapshots,
        repo_id=args.repo,
        repo_root=ROOT,
        all_commits_by_transition=transitions_commits,
        initial_commits=commits_per_tag[0],
        post_latest_commits=post_latest,
        staged_errata_path=Path(args.staged_errata) if args.staged_errata else None,
    )

    delta_by_tr: dict[str, list[dict[str, Any]]] = {}
    if args.include_deltas and len(snapshots) >= 2:
        for i in range(1, len(snapshots)):
            a, b = snapshots[i - 1], snapshots[i]
            key = f"{a.dataset_tag}->{b.dataset_tag}"
            full_d = audit.delta_from_results_parquet(
                a.results_path,
                b.results_path,
                old_label=a.dataset_tag,
                new_label=b.dataset_tag,
                mode="full_release",
            )
            matched_d = audit.delta_from_results_parquet(
                a.results_path,
                b.results_path,
                old_label=a.dataset_tag,
                new_label=b.dataset_tag,
                mode="matched_tests",
            )
            # When the two snapshots share the exact same test set (results-only transition),
            # full_release and matched_tests are identical; emit one clean matched table.
            same_tests = (
                audit_doc["transitions"][i - 1]["tests"]["added"] == 0
                and audit_doc["transitions"][i - 1]["tests"]["removed"] == 0
            )
            delta_by_tr[key] = [matched_d] if same_tests else [full_d, matched_d]
            audit_doc["transitions"][i - 1]["datalab_vs_field_delta"] = {
                "full_release": full_d["summary"],
                "matched_tests": matched_d["summary"],
            }

    if args.extra_delta:
        from huggingface_hub import hf_hub_download

        tr_idx_by_key = {
            f"{t['from_tag']}->{t['to_tag']}": idx for idx, t in enumerate(audit_doc["transitions"])
        }
        for spec in args.extra_delta:
            if "=" not in spec:
                raise ValueError(
                    f"--extra-delta {spec!r}: expected TRANSITION=OLD_REV:NEW_REV:OLD_LABEL:NEW_LABEL"
                )
            tr_key, rhs = spec.split("=", 1)
            parts = rhs.split(":")
            if len(parts) != 4:
                raise ValueError(
                    f"--extra-delta {spec!r}: expected OLD_REV:NEW_REV:OLD_LABEL:NEW_LABEL after '='"
                )
            old_rev, new_rev, old_lbl, new_lbl = parts
            old_p = Path(
                hf_hub_download(
                    args.repo,
                    "results.parquet",
                    repo_type="dataset",
                    revision=old_rev,
                    cache_dir=args.cache_dir,
                )
            )
            new_p = Path(
                hf_hub_download(
                    args.repo,
                    "results.parquet",
                    repo_type="dataset",
                    revision=new_rev,
                    cache_dir=args.cache_dir,
                )
            )
            sub_d = audit.delta_from_results_parquet(
                old_p,
                new_p,
                old_label=old_lbl,
                new_label=new_lbl,
                mode="matched_tests",
            )
            delta_by_tr.setdefault(tr_key, []).append(sub_d)
            if tr_key in tr_idx_by_key:
                tr_rec = audit_doc["transitions"][tr_idx_by_key[tr_key]]
                tr_rec.setdefault("datalab_vs_field_sub_deltas", []).append(
                    {
                        "old_rev": old_rev,
                        "new_rev": new_rev,
                        "old_label": old_lbl,
                        "new_label": new_lbl,
                        "summary": sub_d["summary"],
                    }
                )

    changelog_md = audit.render_hf_changelog(audit_doc, delta_reports_by_transition=delta_by_tr)

    if args.out_json:
        out_json = Path(args.out_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(json.dumps(audit_doc, indent=2, ensure_ascii=False))

    if args.out_changelog:
        out_md = Path(args.out_changelog)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(changelog_md, encoding="utf-8")
    return 0


def cmd_delta_table(args: argparse.Namespace) -> int:
    """Compute a Symmetric Datalab-vs-Field Delta table from `results.parquet` or `bench diff-grades`."""
    if args.diff_grades:
        reports = audit.load_diff_grades_dir(Path(args.diff_grades))
        delta = audit.delta_from_diff_grades(
            reports,
            old_label=args.old_label,
            new_label=args.new_label,
            extra_datalab=args.datalab_system,
        )
    else:
        if not (args.old_results and args.new_results):
            raise ValueError("give either --diff-grades or both --old-results and --new-results")
        delta = audit.delta_from_results_parquet(
            Path(args.old_results),
            Path(args.new_results),
            old_label=args.old_label or "old",
            new_label=args.new_label or "new",
            mode=args.mode,
            extra_datalab=args.datalab_system,
        )

    md = audit.render_delta_table_markdown(delta)
    if args.out_json:
        p = Path(args.out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(delta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.out_md:
        p = Path(args.out_md)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
    if not args.out_json and not args.out_md:
        sys.stdout.write(md)
    return 0


def cmd_verify_release(args: argparse.Namespace) -> int:
    """Verify a local dataset release directory's SHA-256 digests and `leaderboard.csv`."""
    expected: dict[str, str] = {}
    for spec in args.expected_sha256:
        if "=" not in spec:
            raise ValueError(f"--expected-sha256 {spec!r}: expected FILE=HEX_SHA256")
        fname, digest = spec.split("=", 1)
        expected[fname.strip()] = digest.strip()

    report = audit.verify_release(
        Path(args.dataset_dir),
        releases_json=Path(args.releases_json) if args.releases_json else None,
        release_tag=args.tag,
        expected_hashes=expected or None,
        tolerance=args.tolerance,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    ba = sub.add_parser("build-audit", help="generate audit/releases.json and HF Dataset CHANGELOG.md")
    ba.add_argument("--repo", default=audit.DEFAULT_REPO_ID, help="HF dataset repo id (default: %(default)s)")
    ba.add_argument("--tags", nargs="+", required=True, help="ordered release tags (e.g. v1.0 v1.1)")
    ba.add_argument("--cache-dir", help="optional Hugging Face cache directory")
    ba.add_argument("--out-json", help="write audit/releases.json to this path")
    ba.add_argument("--out-changelog", help="write HF Dataset CHANGELOG.md to this path")
    ba.add_argument(
        "--include-deltas",
        action="store_true",
        help="embed Symmetric Datalab-vs-Field Delta tables for each tag transition",
    )
    ba.add_argument(
        "--staged-errata",
        help="optional staged errata.jsonl path recorded in audit/releases.json without mutating frozen tags",
    )
    ba.add_argument(
        "--extra-delta",
        action="append",
        default=[],
        metavar="TRANSITION=OLD_REV:NEW_REV:OLD_LABEL:NEW_LABEL",
        help="embed an additional matched-test Symmetric Datalab-vs-Field Delta table under TRANSITION",
    )

    dt = sub.add_parser("delta-table", help="generate Symmetric Datalab-vs-Field Delta table")
    dt.add_argument("--old-results", help="path to baseline results.parquet")
    dt.add_argument("--new-results", help="path to candidate results.parquet")
    dt.add_argument(
        "--mode",
        choices=("full_release", "matched_tests"),
        default="matched_tests",
        help="score comparison mode for results.parquet inputs (default: %(default)s)",
    )
    dt.add_argument("--diff-grades", help="directory or JSON bundle of `bench diff-grades --json` reports")
    dt.add_argument("--old-label", help="display label for baseline")
    dt.add_argument("--new-label", help="display label for candidate")
    dt.add_argument(
        "--datalab-system",
        action="append",
        default=[],
        help="extra system name to treat as Datalab; repeatable",
    )
    dt.add_argument("--out-json", help="write structured JSON delta report here")
    dt.add_argument("--out-md", help="write Markdown delta table here")

    vr = sub.add_parser("verify-release", help="verify SHA-256 hashes and recompute leaderboard.csv")
    vr.add_argument("dataset_dir", help="local release directory")
    vr.add_argument("--releases-json", help="optional audit/releases.json")
    vr.add_argument("--tag", help="tag inside --releases-json")
    vr.add_argument("--expected-sha256", action="append", default=[], metavar="FILE=SHA256")
    vr.add_argument("--tolerance", type=float, default=0.01)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return {
        "build-audit": cmd_build_audit,
        "delta-table": cmd_delta_table,
        "verify-release": cmd_verify_release,
    }[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
