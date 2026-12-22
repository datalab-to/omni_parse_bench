#!/usr/bin/env python3
"""Compare `rawscan.measure(html)` over_cap verdicts between two git refs across all 68 regrade systems.

Runs both refs via `git archive` into isolated temp dirs and invokes each ref's own `rawscan.py` in a
separate subprocess (so no module cache collisions occur). Prints every `(run, page_id)` whose `over_cap`
differs between `--old-ref` and `--new-ref`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _discover_pred_dirs(
    regrade_z51: Path,
    preds_z51: Path,
    regrade_lumen: Path,
    preds_lumen: Path,
) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for rd in sorted(p for p in regrade_z51.iterdir() if p.is_dir()):
        run = rd.name
        pd = preds_z51 / run / "predictions"
        if not pd.is_dir():
            pd = preds_z51 / run.removesuffix("-rg811e") / "predictions"
        if pd.is_dir():
            out.append((run, pd))
    for rd in sorted(p for p in regrade_lumen.iterdir() if p.is_dir()):
        run = rd.name
        pd = preds_lumen / run / "predictions"
        if pd.is_dir():
            out.append((run, pd))
    return out


_SCAN_CHILD = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from omni_parse_bench.reading.reader import rawscan

pred_dirs = json.loads(sys.argv[2])
out = {}
for run, pd in pred_dirs:
    for jf in sorted(Path(pd).glob("*.json")):
        p = json.loads(jf.read_text(encoding="utf-8"))
        h = (p["pages"][0] if p.get("pages") else p).get("html") or ""
        over = rawscan.measure(h)[-1]
        if over is not None:
            out[f"{run}/{jf.stem}"] = over
print(json.dumps(out))
"""


def _scan_ref(repo: Path, ref: str, pred_dirs: list[tuple[str, str]]) -> dict[str, str]:
    with tempfile.TemporaryDirectory(prefix=f"opb_overcap_{ref}_") as td:
        archive = Path(td) / "src.tar"
        subprocess.run(["git", "-C", str(repo), "archive", "-o", str(archive), ref], check=True)
        subprocess.run(["tar", "-xf", str(archive), "-C", td], check=True)
        proc = subprocess.run(
            [sys.executable, "-c", _SCAN_CHILD, td, json.dumps(pred_dirs)],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--old-ref", required=True)
    ap.add_argument("--new-ref", required=True)
    ap.add_argument(
        "--regrade-z51",
        type=Path,
        default=Path("/Users/hunterheidenreich/git/datalab-dev/benchmarks/runs/regrade-1.13.0-z51"),
    )
    ap.add_argument(
        "--preds-z51",
        type=Path,
        default=Path("/Users/hunterheidenreich/git/datalab-dev/benchmarks/runs.noindex/parse/opb-private"),
    )
    ap.add_argument(
        "--regrade-lumen",
        type=Path,
        default=Path("/Users/hunterheidenreich/git/datalab-dev/benchmarks/runs/regrade-1.13.0-z51-lumen"),
    )
    ap.add_argument(
        "--preds-lumen",
        type=Path,
        default=Path("/Users/hunterheidenreich/git/datalab-dev/benchmarks/runs/parse/opb-final-z51-lumen"),
    )
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    dirs = [(r, str(p)) for r, p in _discover_pred_dirs(
        args.regrade_z51, args.preds_z51, args.regrade_lumen, args.preds_lumen
    )]
    print(f"Scanning {len(dirs)} systems: {args.old_ref} vs {args.new_ref}", flush=True)
    old_map = _scan_ref(args.repo, args.old_ref, dirs)
    new_map = _scan_ref(args.repo, args.new_ref, dirs)

    keys = sorted(set(old_map) | set(new_map))
    diffs = [
        {"page": k, "old": old_map.get(k), "new": new_map.get(k)}
        for k in keys
        if old_map.get(k) != new_map.get(k)
    ]
    print(f"old_over_cap={len(old_map)} new_over_cap={len(new_map)} diffs={len(diffs)}", flush=True)
    for d in diffs:
        print(f"  {d['page']}: {d['old']!r} -> {d['new']!r}")
    if args.out:
        args.out.write_text(json.dumps(diffs, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
