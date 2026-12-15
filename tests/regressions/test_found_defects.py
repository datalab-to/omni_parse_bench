"""The defect ledger (found_defects.yaml): each defect found is a test, so it cannot regress unseen.

An entry with `fixed` must pass now. An entry with `pending` is a strict xfail naming the release
that fixes it: when the
fix lands the test XPASSes, which strict turns into an error, and the entry must then move to `fixed`."""

import os
import re
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parents[1]))

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests

LEDGER = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["entries"]
FIELDS = {
    "id",
    "found_by",
    "finding",
    "test_type",
    "args",
    "settings",
    "output",
    "expect",
    "principle",
    "relation",
    "fixed",
    "pending",
    "pad",
    "kind",
    "cost",
    "markdown",
    "html_has",
}


def expand(x):
    """The placeholders an entry may use for a long output: {pad} (2200 x), {repN:text} (text N
    times), {nest:N}
    (N nested tables around a cell), {close:N} (N closing braces)."""
    if isinstance(x, dict):
        return {k: expand(v) for k, v in x.items()}
    if isinstance(x, list):
        return [expand(v) for v in x]
    if not isinstance(x, str):
        return x
    x = x.replace("{pad}", "x" * 2200)
    x = x.replace("{N}", os.environ.get("LEDGER_N", "1"))
    x = re.sub(r"\{rep(\d+):(.*?)\}", lambda m: m[2] * int(m[1]), x, flags=re.S)
    x = re.sub(r"\{repN:(.*?)\}", lambda m: m[1] * int(os.environ.get("LEDGER_N", "1")), x, flags=re.S)
    x = re.sub(r"\{closeN\}", lambda m: "}" * int(os.environ.get("LEDGER_N", "1")), x)
    x = re.sub(r"\{close:(\d+)\}", lambda m: "}" * int(m[1]), x)
    return re.sub(
        r"\{nest:(\d+)\}", lambda m: "<table><tr><td>" * int(m[1]) + "x" + "</td></tr></table>" * int(m[1]), x
    )


def html_of(e) -> str:
    """The entry's output as html: a `markdown: true` entry's output is markdown, turned to html
    as the harness does."""
    from omni_parse_bench.reading import markdown

    out = expand(e["output"])
    return markdown.to_html(out) if e.get("markdown") else out


def verdict(e) -> bool:
    t = _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": e["test_type"],
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": expand(e["args"]),
                    "settings": e.get("settings") or {},
                }
            ]
        },
    )[0]
    return runners.run(t.test_type, t.params, views.html(html_of(e)))[0]


def scored(e) -> str:
    """The verdict of the public scoring path (`compare.score`, the page guards included) on the
    entry's output: a cost
    entry is bounded on it, as a user's page is."""
    from omni_parse_bench.scorers.unit_tests import compare

    t = _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": e["test_type"],
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": expand(e["args"]),
                    "settings": e.get("settings") or {},
                }
            ]
        },
    )[0]
    return compare.score({"html": html_of(e)}, [t])[0].result


# a run that has not finished after this many times its `seconds` in wall time is a hang, not load
HANG_FACTOR = 6

# The CPU time of a run depends on the machine and on what runs beside it (a loaded pod took 4 times
# as long as an
# idle one), so an entry's cost is bounded as a ratio to the CPU time of a fixed reference run in
# the same process:
# scoring a plain 3000-word page (least of three, the collector off, before and after the entry; the
# least of the two).
REFERENCE_WORDS = 3000


def reference_work():
    from omni_parse_bench.scorers.unit_tests import compare

    body = " ".join(f"word{i}" for i in range(REFERENCE_WORDS))
    t = _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": body, "max_diffs": 0}},
                    "settings": {},
                }
            ]
        },
    )[0]
    return lambda: compare.score({"html": f"<p>{body}</p>"}, [t])


CHILD = """
import os, resource, sys, time
sys.path.insert(0, {tests!r}); sys.path.insert(0, {root!r})
from regressions.test_found_defects import LEDGER, scored, reference_work
from support.timing import least_cpu

def own_peak():
    # Linux keeps the parent's peak across fork and exec in ru_maxrss (the pytest process holds several
    # hundred MB by the time the cost tests run), so read this process's own high-water mark, VmHWM.
    # macOS has no inheritance, and ru_maxrss there is in bytes.
    try:
        for line in open("/proc/self/status"):
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)

e = next(x for x in LEDGER if x["id"] == {id!r})
ref = reference_work()
r0 = least_cpu(ref, repeat=3)
sys.stdout.write("ready\\n"); sys.stdout.flush()
t = time.process_time()
for _ in range(int(os.environ.get("LEDGER_REPEAT", "1"))):   # (the mutant check repeats the work)
    v = scored(e)
took = time.process_time() - t
r1 = least_cpu(ref, repeat=3)
sys.stdout.write("done %f %d %f\\n" % (took, own_peak(), min(r0, r1))); sys.stdout.flush()
"""


def run_cost_child(e, n, seconds):
    """(CPU seconds of one run of the entry at size n ({N} in its strings) or None if it had not
    finished after
    `HANG_FACTOR` times `seconds` in wall time, peak MB, CPU seconds of the reference run in the
    same process). The wall-time
    limit only ends a run that hangs; the bounds are on CPU time (see `completes_within`)."""
    import os
    import select
    import subprocess

    root = Path(__file__).parents[2]
    code = CHILD.format(tests=str(root / "tests"), root=str(root), id=e["id"])
    child = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(root), "LEDGER_N": str(n)},
    )
    try:
        assert child.stdout.readline().strip() == "ready"
        ready, _, _ = select.select([child.stdout], [], [], HANG_FACTOR * seconds)
        if not ready:
            return None, 0.0, 1.0
        _, took, rss, ref = child.stdout.readline().split()
        child.wait(timeout=10)
        # (the child's own peak in bytes: RUSAGE_CHILDREN is the largest of every child this process ever ran,
        # and a child's ru_maxrss starts at its parent's peak on Linux, see own_peak)
        peak = int(rss) / (1 << 20)
        return float(took), peak, float(ref)
    finally:
        child.kill()
        child.wait()


def cost_report(e) -> tuple[bool, str]:
    """(within its bounds, what was measured) for a cost entry `cost: {seconds, to_reference, mb,
    sizes, ratio}`: at the
    largest size ({N} in the entry) the verdict costs at most `to_reference` times the CPU time of
    the reference run, at
    each size it peaks below `mb`; and the largest size costs at most `ratio` times the smaller in
    the same units (linear:
    doubling the size at most 2.8x), unless the smaller takes under 0.3 s of CPU. `seconds` is the
    wall-time hang guard
    (a run is killed after `HANG_FACTOR` times it)."""
    c = e["cost"]
    runs = []
    for n in c.get("sizes", [0]):
        took, peak, ref = run_cost_child(e, n, c["seconds"])
        if took is None:
            return False, f"size {n}: no verdict after {HANG_FACTOR * c['seconds']} s of wall time"
        runs.append((n, took, peak, ref))
    seen = "; ".join(
        f"size {n}: {t:.2f} s CPU = {t / r:.1f} times the reference {r:.2f} s, peak {p:.0f} MB"
        for n, t, p, r in runs
    )
    n, took, peak, ref = runs[-1]
    ok = took / ref <= c["to_reference"] and all(p <= c["mb"] for _, _, p, _ in runs)
    if len(runs) >= 2 and runs[0][1] >= 0.3:
        ok = ok and (took / ref) <= c["ratio"] * (runs[0][1] / runs[0][3])
    return (
        ok,
        f"{seen} (bounds: {c['to_reference']} times the reference, {c['mb']} MB, {c.get('ratio', '-')} "
        f"times the smaller size)",
    )


def completes_within(e) -> bool:
    return cost_report(e)[0]


def case(e):
    marks = []
    if "pending" in e:
        marks.append(pytest.mark.xfail(strict=True, reason=f"fix pending: {e['pending']['target']}"))
    return pytest.param(e, id=e["id"], marks=marks)


@pytest.mark.parametrize("e", [case(e) for e in LEDGER if e.get("kind") != "open"])
def test_a_found_defect_stays_fixed(e):
    """The entry's output gets the verdict the ruled law gives; a cost entry gets it within its
    time and memory bound."""
    if "cost" in e:
        ok, seen = cost_report(e)
        assert ok, f"{seen}: {e['finding']}"
        return
    assert verdict(e) is (e["expect"] == "pass"), e["finding"]
    assert all(x in html_of(e) for x in e.get("html_has", [])), (e["finding"], html_of(e))


def test_every_entry_is_complete_and_names_a_relation_that_exists():
    """Each entry has its fields, a unique id, a principle P#, one of `fixed` or `pending` (or is
    `kind: open`), and a
    relation M# that the certificate's registry holds."""
    sys.path.insert(0, str(Path(__file__).parents[1]))
    from metamorphic.render_certificate import load_every_test_file
    from metamorphic.common import RELATIONS

    load_every_test_file()
    ids = [e["id"] for e in LEDGER]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for e in LEDGER:
        assert set(e) <= FIELDS, (e["id"], set(e) - FIELDS)
        for k in ("found_by", "finding", "test_type", "args", "output", "expect", "principle", "relation"):
            assert k in e and e[k] is not None, (e["id"], k)
        assert e["expect"] in ("pass", "fail") and re.fullmatch(r"P\d+", e["principle"]), e["id"]
        assert e["relation"] in RELATIONS, f"{e['id']}: relation {e['relation']} is not in the registry"
        assert ("fixed" in e) != ("pending" in e) or e.get("kind") == "open", e["id"]
        if "pending" in e:
            assert set(e["pending"]) == {"target"} and re.fullmatch(
                r"\d+\.\d+\.\d+", e["pending"]["target"]
            ), e["id"]
        assert e["found_by"] in {"audit", "fuzz", "dataset-run", "review"}, e["id"]


@pytest.mark.parametrize("e", [pytest.param(e, id=e["id"]) for e in LEDGER])
def test_every_entrys_gold_is_a_well_formed_test(e):
    """The entry's args and settings load as a real test of its type (an xfail must fail for the
    pending fix, never because the
    entry is malformed: the xfail would hide it)."""
    _tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": e["test_type"],
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": expand(e["args"]),
                    "settings": e.get("settings") or {},
                }
            ]
        },
    )


ALIASES = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["relation_aliases"]


def test_every_relation_alias_names_a_relation_that_exists_and_no_retired_one_is_alive():
    """A collapsed relation  stays an alias in the ledger: its target is in the registry, and the
    old id is not (it was retired, not left behind)."""
    from metamorphic.common import RELATIONS

    _import_all_relations()
    assert not [t for t in set(ALIASES.values()) if t not in RELATIONS], "alias target missing"
    assert not [old for old in ALIASES if old in RELATIONS], "a retired relation is still registered"


def _import_all_relations():
    """Registers every relation of the certificate: the registry holds only the modules imported
    so far, and the result must not depend on test order."""
    sys.path.insert(0, str(Path(__file__).parents[1]))
    from metamorphic.render_certificate import load_every_test_file

    load_every_test_file()


def test_every_generalised_relation_and_its_generator_exist():
    """A relation whose rows are instances of a generated one  is named in `generalised_by`: both
    ids are in the registry."""
    from metamorphic.common import RELATIONS

    _import_all_relations()
    pairs = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["generalised_by"]
    assert not [m for m in list(pairs) + list(pairs.values()) if m not in RELATIONS], (
        "a generalised or generating relation is not registered"
    )


def test_a_cost_bound_is_a_ratio_to_the_reference_and_a_slowdown_fails_it(monkeypatch):
    """`completes_within` fails a run over `to_reference` times the reference run, over its memory
    bound, a larger size over
    `ratio` times the smaller, and a run that never finished; a machine 3 times as slow (the entry
    and the reference
    cost 3 times as much) passes where a scorer 2 times as slow (the entry alone) fails.
    Why it matters for a score: the cost ledger guards the scorer against a page that stalls a
    grading run; a bound as
    a ratio holds on a loaded machine and still fails a scorer that got slower."""
    e = {"id": "x", "cost": {"seconds": 20, "to_reference": 8.0, "mb": 450, "sizes": [1, 2], "ratio": 2.8}}
    cases = [  # ((CPU, peak MB, reference CPU) at each size, completes within its bounds)
        ([(2.0, 100, 1.0), (5.0, 100, 1.0)], True),  # 5 times the reference: the measured cost
        ([(2.0, 100, 1.0), (8.5, 100, 1.0)], False),  # over 8 times the reference
        ([(2.0, 100, 1.0), (6.0, 100, 1.0)], False),  # 3 times the smaller for twice the size (over 2.8)
        ([(2.0, 100, 1.0), (5.0, 500, 1.0)], False),  # over the memory bound
        ([(2.0, 100, 1.0), (None, 0.0, 1.0)], False),  # never finished
        ([(6.0, 100, 3.0), (15.0, 100, 3.0)], True),  # a machine 3 times slower: the same ratios
        ([(4.0, 100, 1.0), (10.0, 100, 1.0)], False),  # a scorer 2 times slower: 10 times the reference
    ]
    for runs, ok in cases:
        it = iter(runs)
        monkeypatch.setattr(sys.modules[__name__], "run_cost_child", lambda e, n, s, it=it: next(it))
        assert completes_within(e) is ok, runs
