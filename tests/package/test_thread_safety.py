"""Concurrent UnitTests().score calls must match single-threaded verdicts and reasons."""

import concurrent.futures as cf
import random
import sys

from support.witness import witness_check

from omni_parse_bench.reading import quantity
from omni_parse_bench.scorers.unit_tests import UnitTests
from omni_parse_bench.scorers.unit_tests import tests as ut_tests


def _make_test(tid: str, test_type: str, args: dict) -> ut_tests.Test:
    return ut_tests.Test(
        id=tid,
        page_id="p_thread",
        test_type=test_type,
        output_type="html",
        derivation="human_authored",
        tags=(),
        args=args,
        settings={},
    )


def _table_page(header: str, section: str, group: str, prefix: str, n_rows: int) -> str:
    # A tall table with a column header, a section row, a spanning row group, and a Target cell at the
    # bottom so `_CHAIN`, `_ABOVE`, `_BESIDE`, `_ROWS`, and `_WHY` are all exercised per call.
    body = "".join(f"<tr><td>{prefix}{i}</td><td>v{i}</td></tr>" for i in range(n_rows))
    return (
        "<table>"
        f"<tr><th>Group</th><th>{header}</th><th>Val</th></tr>"
        f"<tr><td>{section}</td><td></td><td></td></tr>"
        f'<tr><td rowspan="{n_rows + 2}">{group}</td><td>{prefix}0</td><td>v0</td></tr>'
        f"{body}"
        "<tr><td>Target</td><td>999</td></tr>"
        "</table>"
    )


def test_concurrent_unit_tests_score_matches_single_thread():
    """Concurrent UnitTests().score calls across threads produce the exact single-threaded verdicts and
    reasons."""
    html_a = _table_page("Alpha", "SecAlpha", "GrpA", "rA", 200)
    html_b = _table_page("Beta", "SecBeta", "GrpB", "rB", 200)

    def page_tests(
        tag: str, own_head: str, other_head: str, own_sec: str, other_sec: str, own_grp: str, other_grp: str
    ) -> list[ut_tests.Test]:
        out = []
        for k in range(12):
            out.append(
                _make_test(
                    f"{tag}_top_pass_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "top_heading": {"text": own_head, "max_diffs": 0},
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_top_fail_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "top_heading": {"text": other_head, "max_diffs": 0},
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_sec_pass_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "section": {"text": own_sec, "max_diffs": 0},
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_sec_fail_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "section": {"text": other_sec, "max_diffs": 0},
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_head_pass_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "headings": [{"text": own_head, "max_diffs": 0}],
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_grp_pass_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "row_groups": [{"text": own_grp, "max_diffs": 0}],
                    },
                )
            )
            out.append(
                _make_test(
                    f"{tag}_grp_fail_{k}",
                    "table_cell",
                    {
                        "cell": {"text": "Target", "max_diffs": 0},
                        "row_groups": [{"text": other_grp, "max_diffs": 0}],
                    },
                )
            )
        return out

    tests_a = page_tests("a", "Alpha", "Beta", "SecAlpha", "SecBeta", "GrpA", "GrpB")
    tests_b = page_tests("b", "Beta", "Alpha", "SecBeta", "SecAlpha", "GrpB", "GrpA")

    scorer = UnitTests()
    base_a = [(d["test_id"], d["result"], d["why"]) for d in scorer.score({"html": html_a}, tests_a).details]
    base_b = [(d["test_id"], d["result"], d["why"]) for d in scorer.score({"html": html_b}, tests_b).details]

    rng = random.Random(20251214)
    schedule = [0, 1] * 40
    rng.shuffle(schedule)

    def run_one(which: int) -> tuple[int, list[tuple[str, str, str]]]:
        html, ts = (html_a, tests_a) if which == 0 else (html_b, tests_b)
        sc = scorer.score({"html": html}, ts)
        return which, [(d["test_id"], d["result"], d["why"]) for d in sc.details]

    prev = sys.getswitchinterval()
    sys.setswitchinterval(0.00005)
    try:
        with cf.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(run_one, schedule))
    finally:
        sys.setswitchinterval(prev)

    mismatches = []
    for round_idx, (which, got) in enumerate(results):
        expected = base_a if which == 0 else base_b
        if got != expected:
            for (tid, er, ew), (_, gr, gw) in zip(expected, got, strict=True):
                if (er, ew) != (gr, gw):
                    mismatches.append((round_idx, tid, er, gr, ew, gw))
    assert not mismatches, (
        f"{len(mismatches)} concurrent verdict/reason mismatches; first 5: {mismatches[:5]}"
    )


def test_concurrent_bare_chain_matches_single_thread():
    """Concurrent reader.read and quantity.split_unit calls on unit-chain lines match single-thread."""
    from omni_parse_bench.reading import reader

    lines = [
        "W·K-1 M-1s-1 mM kg-1 " * 20,
        "kg·m-2 s-1 J·mol-1·K-1 " * 20,
        "cm-3 g·L-1 Pa·s-1 " * 20,
        "m² s-2 N·m-1 " * 20,
    ]
    baseline = [
        ([(t.cls, t.text, t.canon) for t in reader.read(f"<p>{u}</p>").tokens], quantity.split_unit(u))
        for u in lines
    ]

    rng = random.Random(20251214)
    schedule = [i % len(lines) for i in range(48)]
    rng.shuffle(schedule)

    def run_one(idx: int):
        u = lines[idx]
        return idx, (
            [(t.cls, t.text, t.canon) for t in reader.read(f"<p>{u}</p>").tokens],
            quantity.split_unit(u),
        )

    prev = sys.getswitchinterval()
    sys.setswitchinterval(0.00005)
    try:
        with cf.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(run_one, schedule))
    finally:
        sys.setswitchinterval(prev)

    for idx, got in results:
        with witness_check(locals()):
            assert got == baseline[idx]
