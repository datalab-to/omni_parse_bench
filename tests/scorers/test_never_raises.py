"""The scorer never raises, and never takes long (CPU time), on any page: every test type of
`runners.TYPES`, each with
a valid gold record, on arbitrary code points (astral, combining, folds that make several characters like `¼`,
lone surrogates) and on odd pages (nesting 5000 deep, unclosed tags, a huge table). A scorer error is a failed
test for a faithful page (compare.score), so it must not happen; and a page that takes minutes is a stall of a
grading run."""

import html as html_lib
import json
import re
import time
from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from support.timing import least_cpu

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests

DOCS = Path(__file__).resolve().parents[2] / "docs" / "scoring"
# per page and test, in CPU time (a loaded machine is no stall)
CPU_SECONDS = 60.0


def _t(s, k=0):
    return {"text": s, "max_diffs": k}


# a valid gold record for each type: the doc's own example where it has one, else written here
HAND = {
    "present": ("html", {"content": _t("Total 5 kg")}, {}),
    "absent": ("html", {"content": _t("a long specific reading of the page that is absent")}, {}),
    "blank_field": ("html", {"label": _t("Name :")}, {}),
    "order": ("html", {"before": _t("a"), "after": _t("b")}, {}),
    "repeat": ("html", {"content": _t("Total due")}, {"expected_count": 2}),
    "page_near_empty": ("html", {}, {"max_chars": 50}),
    "table_cell": ("html", {"cell": _t("5"), "headings": [_t("Year")]}, {}),
    "layout_kind": (
        "blocks",
        {"content": {**_t("Intro"), "place": [[0.1, 0.1, 0.5, 0.2]]}},
        {"kind": "heading"},
    ),
    "format": (
        "html",
        {"before": _t("a"), "span": _t("bold"), "after": _t("b"), "marks": {"value": {"bold": True}}},
        {},
    ),
}


def _record(kind: str) -> dict:
    if kind in HAND:
        out, args, st_ = HAND[kind]
        return {
            "id": "a",
            "test_type": kind,
            "output_type": out,
            "derivation": "authored",
            "tags": [],
            "args": args,
            "settings": st_,
        }
    s = (DOCS / f"{kind}.md").read_text(encoding="utf-8")
    rec = json.loads(re.search(r"## Gold example\s+```json\n(.*?)```", s, re.S).group(1))
    return {"id": "a", **rec}


def _params(kind: str):
    return _tests.parse("p", {"tests": [_record(kind)]})[0]


TESTS = [(kind, _params(kind)) for kind in runners.TYPES]
SPECIAL = "ῃᾳῳİ℡№™㎏℃ﬃßẞﷻ⁄½¼¾ǆ0123456789.,+-−$€°′″¹²³́̈‍̸\U0001f600 "
CHARS = st.one_of(
    st.characters(blacklist_categories=(), max_codepoint=0x1FFFF),
    st.integers(0xD800, 0xDFFF).map(chr),
    st.sampled_from(list(SPECIAL)),
)
SHAPES = [
    "<p>{}</p>",
    "<table><tr><td>{}</td><td>{}</td></tr></table>",
    "<h1>{}</h1><h2>{}</h2>",
    "<p>A {} B</p>",
    "<p>{}</p><p>{}</p>",
    "<ol><li>{}</li><li>{}</li></ol>",
    "<figure><img alt='{}'><figcaption>{}</figcaption></figure>",
    "<table><tr><th colspan=2>{}</th></tr><tr><td>{}</td><td></td></tr></table>",
]


def run_all(page_html: str | None = None, blocks: list | None = None) -> None:
    for kind, test in TESTS:
        out = test.output_type
        if out == "html" and page_html is not None:
            view = views.html(page_html)
        elif out == "blocks" and blocks is not None:
            view = views.blocks(blocks)
        else:
            continue
        start = time.process_time()
        runners.run(kind, test.params, view)
        took = time.process_time() - start
        assert took < CPU_SECONDS, f"{kind} took {took:.1f} s on a page of {len(page_html or '')} characters"


def test_every_test_type_has_a_record():
    assert [k for k, _ in TESTS] == list(runners.TYPES)


@settings(max_examples=120, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.text(CHARS, max_size=30), st.text(CHARS, max_size=30), st.sampled_from(SHAPES))
@example("\x19Í\x8d¼", "2×", "<table><tr><td>{}</td><td>{}</td></tr></table>")
@example("¼", "5", "<p>{}</p><p>{}</p>")
@example("ῃ", "12.5", "<p>{}<br>{}</p>")
def test_no_test_type_raises_on_any_text(x, y, shape):
    both = html_lib.escape(x), html_lib.escape(y)
    run_all(shape.replace("{}", "{0}", 1).replace("{}", "{1}", 1).format(*both))


@settings(max_examples=60, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["text", "heading", "table", "figure", "list", "caption"]),
            st.lists(st.floats(0, 1), min_size=4, max_size=4),
            st.one_of(st.none(), st.text(CHARS, max_size=20)),
        ),
        max_size=6,
    )
)
def test_no_blocks_test_raises_on_any_blocks(raw):
    try:
        blocks = [
            {"label": lab, "bbox": box, **({} if txt is None else {"text": txt})} for lab, box, txt in raw
        ]
        views.blocks(blocks)
    except views.MalformedOutput:
        return
    run_all(blocks=blocks)


def _nested():
    inner = "<h1>Intro</h1><p>Total 5 kg</p><table><tr><td>5</td></tr></table>"
    return "<div>" * 5000 + inner + "</div>" * 5000


def _huge_table():
    row = "<tr>" + "<td>Total due</td>" * 40 + "</tr>"
    return "<table><tr>" + "<td>5</td>" * 40 + "</tr>" + row * 250 + "</table>"


def _worst_nested():
    """The worst page inside the guard caps: 65 nested tables (raw depth 195 of 200), 48,000
    elements spent as rows at every level."""
    levels, per = 65, 48000 // 65 // 3
    return (
        "".join(
            "<table>"
            + "".join(f"<tr><td>c{i}r{j}</td><td>v{j}</td></tr>" for j in range(per // 2))
            + "<tr><td>nest</td><td>"
            for i in range(levels)
        )
        + "core"
        + "</td></tr></table>" * levels
    )


def _flat_24k():
    """24,000 distinct one-cell rows (48,000 elements, the cap)."""
    return "<table>" + "".join(f"<tr><td>cell{j}a</td></tr>" for j in range(24000)) + "</table>"


# The cost of a worst page inside the guard caps (all html test types) is bounded as a RATIO to the
# cost of a fixed
# reference page read in the same process: the CPU time of a run depends on the machine (the same
# page took 1.9 times
# as long on a pod as on the machine that first measured it), the ratio does not. The reference is
# the "many tables" page
# (3000 one-cell tables, below); a worst page is timed once with the collector off, the reference by
# its least of three
# runs (tests/support/timing.py). Measured ratios (worst page / reference page), on one 4-CPU pod at
# three commits that
# agree to 3 percent: flat 24k 22.6 to 22.8, nested 11.0 to 11.6. A later change may spend 1.5 times
# the measured ratio.
REFERENCE = "many tables"
WORST_PAGE_RATIO = {"nested": (11.3, _worst_nested), "flat 24k": (22.7, _flat_24k)}
SLACK = 1.5


def ratio_to_reference(worst, reference, *, repeat=3):
    """(CPU of one run of `worst`) / (least CPU of `repeat` runs of `reference`), the collector
    off for both."""
    ref = least_cpu(reference, repeat=repeat)
    return least_cpu(worst, repeat=1) / ref


@pytest.mark.parametrize("name", sorted(WORST_PAGE_RATIO))
def test_the_worst_pages_inside_the_caps_stay_within_one_and_a_half_times_their_measured_cost(
    name, monkeypatch
):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    measured, page = WORST_PAGE_RATIO[name]
    html, ref_html = page(), ODD[REFERENCE]()
    ratio = ratio_to_reference(lambda: run_all(html), lambda: run_all(ref_html))
    assert ratio < SLACK * measured, (
        f"{name}: {ratio:.1f} times the reference page, measured {measured} times"
    )


def test_the_ratio_bound_fails_a_page_that_got_1_6_times_slower_and_passes_the_same_page(monkeypatch):
    """A page whose cost grew by a factor of 1.6 (its work repeated 1.6 times) is over the bound of
    1.5 times its measured
    ratio, the same page is under it, and a machine 3 times as slow changes neither (the reference
    slows with it).
    Why it matters for a score: the cost guard has to fail a scorer that got slower and stay
    silent on a slower machine."""
    clock = [0.0]
    monkeypatch.setattr(time, "process_time", lambda: clock[0])  # a clock that only the work below advances

    def work(units):
        def run():
            clock[0] += units

        return run

    reference, page = 300.0, 1200.0
    measured = ratio_to_reference(work(page), work(reference))  # 4.0
    assert measured == 4.0
    assert ratio_to_reference(work(page), work(reference)) < SLACK * measured
    assert ratio_to_reference(work(page * 1.6), work(reference)) > SLACK * measured
    assert ratio_to_reference(work(page * 1.4), work(reference)) < SLACK * measured
    # a machine 3 times as slow: the page and the reference cost 3 times as much, the ratio is the same
    assert ratio_to_reference(work(3 * page), work(3 * reference)) < SLACK * measured


ODD = {
    "worst nested tables": _worst_nested,
    "nested 5000": _nested,
    "nested unclosed headings": lambda: "<h1><b>Intro <span class='" + "y" * 50 + "'>" * 1500,
    "unclosed tags": lambda: "<b><i><p>Total <td>5<tr><li>Intro<h1>" * 400,
    "huge table": _huge_table,
    "long text": lambda: "<p>" + "Total due 5 kg, " * 20000 + "</p>",
    "many tables": lambda: "<table><tr><td>a</td></tr></table>" * 3000,
    "stray angle": lambda: "<p>" + "a < b <c " * 3000 + "</p>",
    "empty": lambda: "",
}


@pytest.mark.parametrize("name", sorted(ODD))
def test_no_test_type_raises_or_stalls_on_an_odd_page(name, monkeypatch):
    # a grade run does not explain its failures (text_claims._blame)
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    run_all(ODD[name]())
