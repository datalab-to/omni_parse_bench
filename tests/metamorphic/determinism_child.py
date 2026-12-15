"""Scores a fixed sample of outputs and prints the verdict lines (M544): one JSON line per (test, output), the
bytes the parent compares across processes, hash seeds and interpreters. Not a test. With
OPB_DATASET set the sample is
every 97th real test; otherwise the fixture tests."""

import json
import sys

from support.answers import TESTS, answer
from omni_parse_bench.scorers import unit_tests as scorer

SAMPLE = TESTS[::97] if len(TESTS) > 1000 else TESTS


def outputs(t):
    a = answer(t)
    yield "answer", a
    html = a.get("html")
    if html:
        m = len(html) // 2
        yield "deleted", {**a, "html": html[:m] + html[m + 1 :]}
        yield "upper", {**a, "html": html.upper()}
        yield "digit", {**a, "html": html.replace("1", "2", 1) if "1" in html else html + "<p>7</p>"}
    yield "empty", {"html": "", "blocks": []}
    yield "missing", {}


def main() -> None:
    out = sys.stdout.buffer
    for t in SAMPLE:
        for name, o in outputs(t):
            [v] = scorer.score(o, [t])
            line = {"test_id": t.id, "output": name, "type": t.test_type, "result": v.result, "why": v.why}
            out.write(json.dumps(line, sort_keys=True, ensure_ascii=True).encode() + b"\n")


main()
