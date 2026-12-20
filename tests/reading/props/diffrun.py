"""One full differential run: N generated pages, one reference process, disagreements by class.

    OPB_REF_READER='<command>' python -m tests.reading.props.diffrun [--n 1000] [--level lines|tokens]
                                                                     [--seed 0] [--show 3]

The pages are drawn by Hypothesis from the census generators (`pagegen.py`), derandomized by `--seed`, so a
run can be repeated. The reference gets all of them in one process (`diffharness.run_reference`); the report
lists, for each class of constructs, how many pages disagree and the shortest `--show` witnesses.
"""

from __future__ import annotations

import argparse
import os

from hypothesis import HealthCheck, given, seed, settings

from . import diffharness as dh
from . import pagegen as g


def draw_pages(n: int, s: int) -> list[str]:
    pages: list[str] = []

    @seed(s)
    @settings(max_examples=n, deadline=None, database=None, suppress_health_check=list(HealthCheck))
    @given(g.page(), g.STYLES)
    def collect(tree, style):
        pages.append(g.render(tree, style))

    collect()
    return list(dict.fromkeys(pages))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--level", default="lines")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--cmd", default=os.environ.get("OPB_REF_READER", ""))
    a = ap.parse_args()
    if not a.cmd:
        raise SystemExit("set OPB_REF_READER or pass --cmd")
    pages = draw_pages(a.n, a.seed)
    found = dh.disagreements(pages, a.cmd, a.level)
    total = sum(len(v) for v in found.values())
    print(f"{len(pages)} pages, level {a.level}: {total} disagree in {len(found)} classes")
    for cls, rows in sorted(found.items(), key=lambda kv: -len(kv[1])):
        print(f"\n[{cls}] {len(rows)} pages")
        for src, why in rows[: a.show]:
            print(f"   {src!r}\n      {why}")


if __name__ == "__main__":
    main()
