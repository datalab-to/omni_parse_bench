#!/usr/bin/env python3
"""Rescore one or more runs against a local regrade-1.13.0-z51 details dir and report per-test flips.

Does not write into the run or regrade directories; writes an optional JSON report under `--out`.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from omni_parse_bench.scorers.unit_tests import compare, tests as gold_tests


def rescore_run(
    run_name: str,
    regrade_root: Path,
    preds_root: Path,
    gold_dir: Path,
    *,
    limit_pages: int = 0,
) -> dict:
    pred_dir = preds_root / run_name / "predictions"
    if not pred_dir.exists():
        pred_dir = preds_root / run_name.removesuffix("-rg811e") / "predictions"
    detail_dir = regrade_root / run_name / "unit_tests" / "details"
    files = sorted(detail_dir.glob("*.jsonl"))
    if limit_pages > 0:
        files = files[:limit_pages]

    total = 0
    pages_scored = 0
    by_type: Counter[str] = Counter()
    flips: list[dict] = []
    bounded: list[dict] = []
    errors: list[dict] = []
    t0 = time.monotonic()

    for df in files:
        pid = df.stem
        gp = gold_dir / f"{pid}.json"
        pp = pred_dir / f"{pid}.json"
        if not gp.exists() or not pp.exists():
            continue
        old_rows: dict[str, tuple[str, str, str]] = {}
        with df.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                old_rows[r["test_id"]] = (r["result"], r["test_type"], r.get("why", ""))
        gold_raw = json.loads(gp.read_text(encoding="utf-8"))
        parsed = gold_tests.parse(pid, gold_raw)
        pred_raw = json.loads(pp.read_text(encoding="utf-8"))
        p0 = pred_raw["pages"][0] if pred_raw.get("pages") else pred_raw
        p = {k: p0[k] for k in ("html", "blocks") if k in p0}
        verdicts = compare.score(p, parsed, enforce_work=False)
        pages_scored += 1
        for v in verdicts:
            if v.id not in old_rows:
                continue
            old_res, ttype, old_why = old_rows[v.id]
            total += 1
            by_type[ttype] += 1
            if v.why.startswith(f"{compare.BOUNDED}:"):
                bounded.append({"page_id": pid, "test_id": v.id, "test_type": ttype, "why": v.why[:160]})
            if v.why.startswith(compare.SCORER_ERROR):
                errors.append({"page_id": pid, "test_id": v.id, "test_type": ttype, "why": v.why[:160]})
            if v.result != old_res:
                flips.append(
                    {
                        "page_id": pid,
                        "test_id": v.id,
                        "test_type": ttype,
                        "old": old_res,
                        "new": v.result,
                        "old_why": old_why[:120],
                        "new_why": v.why[:120],
                    }
                )

    dt = round(time.monotonic() - t0, 2)
    return {
        "run": run_name,
        "pages": pages_scored,
        "tests": total,
        "elapsed_s": dt,
        "flips": len(flips),
        "flips_by_type": dict(Counter(f["test_type"] for f in flips)),
        "flips_dir": dict(Counter(f"{f['old']}->{f['new']}" for f in flips)),
        "bounded": len(bounded),
        "scorer_errors": len(errors),
        "by_type": dict(sorted(by_type.items())),
        "flip_rows": flips,
        "bounded_rows": bounded,
        "error_rows": errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--regrade-root", type=Path, required=True, help="regrade-1.13.0-z51 root dir")
    ap.add_argument("--preds-root", type=Path, required=True, help="raw predictions root dir")
    ap.add_argument("--gold-dir", type=Path, required=True, help="gold/ dir containing <page_id>.json")
    ap.add_argument("--run", action="append", dest="runs", help="run name (repeatable; default: all)")
    ap.add_argument("--limit-pages", type=int, default=0, help="optional cap per run (0 = all)")
    ap.add_argument("--out", type=Path, help="optional JSON output path")
    args = ap.parse_args()

    runs = args.runs or sorted(p.name for p in args.regrade_root.iterdir() if p.is_dir())
    reports = []
    for run in runs:
        rep = rescore_run(
            run, args.regrade_root, args.preds_root, args.gold_dir, limit_pages=args.limit_pages
        )
        reports.append(rep)
        print(
            f"{run}: pages={rep['pages']} tests={rep['tests']} flips={rep['flips']} "
            f"{rep['flips_dir']} bounded={rep['bounded']} errors={rep['scorer_errors']} "
            f"({rep['elapsed_s']}s)",
            flush=True,
        )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(reports, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
