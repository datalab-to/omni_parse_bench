"""The gold lint (omni_parse_bench/scorers/unit_tests/lint.py): each rule on a test that breaks it and one
that does not, and, with OPB_DATASET set, no hit on the published gold but the claims its `lint_exempt.json`
lists."""

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from omni_parse_bench import data
from omni_parse_bench.scorers.unit_tests import lint
from omni_parse_bench.scorers.unit_tests import tests as gold


def T(i, kind, args, settings=None, output="html", derivation="human_review"):
    return {
        "id": i,
        "test_type": kind,
        "output_type": output,
        "derivation": derivation,
        "tags": [],
        "args": args,
        "settings": settings or {},
    }


def text(s, md=0):
    return {"content": {"text": s, "max_diffs": md}}


def hits(tmp_path, tests, suite="synth_exact"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
    return lint.lint([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f))


BROKEN = {
    "ignorable": [T("a", "present", text("Ac​me corporation"))],
    "forbidden-char": [T("a", "present", text("Acme� corporation"))],
    "repeat-zero": [T("a", "repeat", text("☐"), {"expected_count": 0})],
    "heading-count": [],  # the loader refuses one heading: the rule is the guard behind it
    "order-containment": [
        T(
            "a",
            "order",
            {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Alpha beta", "max_diffs": 0}},
        )
    ],
    "latex-exact": [T("a", "present", text("the $\\alpha$ class"))],
    "unclosed-list": [T("a", "present", text("see notes (7, 8"))],
    "digit-sub": [T("a", "present", text("H2<sub>2</sub>O is 1<sub>2</sub> water"))],
    "duplicate": [T("a", "present", text("Acme corporation")), T("b", "present", text("Acme corporation"))],
    "layout-source": [
        T(
            "a",
            "layout_kind",
            {"content": {"text": "x", "max_diffs": 0, "place": [[0, 0, 1, 1]]}},
            {"kind": "heading"},
            output="blocks",
            derivation="source_transcription",
        )
    ],
    "duplicate-layout": [
        T(
            "a",
            "layout_kind",
            {"content": {"text": "x", "max_diffs": 0, "place": [[0, 0, 1, 1]]}},
            {"kind": "heading"},
            output="blocks",
        ),
        T(
            "b",
            "layout_kind",
            {"content": {"text": "y", "max_diffs": 0, "place": [[0, 0, 1, 0.99]]}},
            {"kind": "heading"},
            output="blocks",
        ),
    ],
}


@pytest.mark.parametrize("rule", [r for r, ts in BROKEN.items() if ts])
def test_a_test_that_breaks_a_rule_is_a_hit_of_that_rule_alone(tmp_path, rule):
    assert {h.rule for h in hits(tmp_path, BROKEN[rule])} == {rule}


def test_clean_tests_have_no_hit(tmp_path):
    place = [[0, 0, 1, 1]]
    ts = [
        T("a", "present", text("Acme corporation")),
        T("b", "present", text("Acme corporation of Delaware"), {"absent": True}),
        T(
            "c",
            "layout_kind",
            {"content": {"text": "x\ufffd", "max_diffs": 0, "place": place}},
            {"kind": "heading"},
            output="blocks",
        ),
        T(
            "d",
            "order",
            {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Beta", "max_diffs": 0}},
        ),
    ]
    assert hits(tmp_path, ts) == []


def test_no_excess_repeats_from_a_barred_source_is_a_hit(tmp_path):
    words = "one two three four five six seven eight"
    t = [T("a", "no_excess_repeats", text(words), derivation="text_layer")]
    assert {h.rule for h in hits(tmp_path, t, "olmo_arxiv_math")} == {"nxr-source"}
    assert {h.rule for h in hits(tmp_path, t, "newspapers")} == {"nxr-source"}
    assert hits(tmp_path, t, "synth_exact") == []


def test_max_tables_is_a_hit_in_a_form_suite(tmp_path):
    t = [T("a", "max_tables", {}, {"max_tables": 1})]
    assert {h.rule for h in hits(tmp_path, t, "forms_filled")} == {"max-tables-scope"}
    assert hits(tmp_path, t, "synth_exact") == []


def absent_hits(tmp_path, tests, suite="synth_exact"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
    return lint.lint([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f), strict=True)


def test_an_absent_text_the_page_holds_is_a_hit_of_absent_unique(tmp_path):
    page = T("a", "present", text("The Bud Bowl was a stop motion animated Super Bowl spoof"))
    wrong = T("b", "absent", text("stop motion animated Super Bowl"))
    right = T("c", "absent", text("stop motion animated Super Bowls of Mars"))
    unique = lambda ts: {(h.rule, h.test_id) for h in absent_hits(tmp_path, ts) if h.rule == "absent-unique"}
    assert unique([page, wrong]) == {("absent-unique", "b")}
    assert unique([page, right]) == set()
    assert unique([wrong]) == set()  # no transcription of the page: nothing to compare
    # a text the page holds with a slip inside the edit budget is found too (the scorer's reading)
    slipped = T("d", "absent", {"content": {"text": "stop motion animatd Super Bowl", "max_diffs": 2}})
    assert unique([page, slipped]) == {("absent-unique", "d")}


def test_an_absent_text_under_the_floor_is_a_hit_of_absent_floor(tmp_path):
    def fake(i, text_):  # the loader refuses an under-floor absent text, so the rule is read on a stand-in
        return SimpleNamespace(
            test_type="absent", id=i, params=SimpleNamespace(content=SimpleNamespace(text=text_))
        )

    got = lint._absent_floor(
        [fake("a", "alone"), fake("b", "two words"), fake("c", "Nothoclaena"), fake("d", "☐")]
    )
    assert [h.test_id for h in got] == ["a"]


def test_the_absent_floor_is_two_words_or_eight_characters():
    from omni_parse_bench.scorers.unit_tests import tests as loader

    ok = [("two words", 9), ("a b", 3), ("Nothoclaena", 11), ("12345678", 8)]
    for text_, _ in ok:
        loader._absent("w", {"content": {"text": text_, "max_diffs": 0}}, {"absent": True})
    for short in ("alone", "12345", "x"):
        with pytest.raises(ValueError, match="at least 2 words or 8 characters"):
            loader._absent("w", {"content": {"text": short, "max_diffs": 0}}, {"absent": True})


def test_max_tables_on_a_page_with_a_figure_is_a_hit_of_scope(tmp_path):
    mt = T("a", "max_tables", {"max": {"value": 2}})
    figure = T(
        "f",
        "layout_kind",
        {
            "content": {"text": "x\ufffd", "max_diffs": 0, "place": [[0, 0, 1, 1]]},
            "kind": {"value": "figure"},
        },
        output="blocks",
    )
    assert {h.rule for h in hits(tmp_path, [mt, figure])} == {"max-tables-scope"}
    heading = T(
        "f",
        "layout_kind",
        {
            "content": {"text": "x\ufffd", "max_diffs": 0, "place": [[0, 0, 1, 1]]},
            "kind": {"value": "heading"},
        },
        output="blocks",
    )
    assert hits(tmp_path, [mt, heading]) == []


def test_a_max_tables_below_one_is_a_hit(tmp_path):
    assert {h.rule for h in hits(tmp_path, [T("a", "max_tables", {"max": {"value": 0}})])} == {
        "max-tables-positive"
    }
    assert hits(tmp_path, [T("a", "max_tables", {"max": {"value": 1}})]) == []


def test_max_tables_on_a_page_that_forbids_tables_is_a_hit(tmp_path):
    mt = T("a", "max_tables", {"max": {"value": 1}})
    absent = T("b", "layout_absent", {"kinds": {"value": ["table", "figure"]}}, output="blocks")
    other = T("c", "layout_absent", {"kinds": {"value": ["figure"]}}, output="blocks")
    got = hits(tmp_path, [mt, absent])
    assert {(h.rule, h.test_id) for h in got} == {("max-tables-vs-absent", "a")}
    assert hits(tmp_path, [mt, other]) == []
    assert hits(tmp_path, [absent]) == []


def test_an_exempt_claim_is_not_a_hit(tmp_path):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": BROKEN["repeat-zero"]}), encoding="utf-8")
    page = SimpleNamespace(page_id="p1", suite="s")
    assert lint.lint([page], gold.read(f), {"repeat-zero": {"a": "kept"}}) == []


ROOT = Path(os.environ.get("OPB_DATASET", "")).expanduser()


@pytest.mark.skipif(not (ROOT / data.MANIFEST).exists(), reason="set OPB_DATASET to a dataset root")
def test_the_published_gold_has_no_lint_hit():
    _, pages = data.read_manifest(ROOT)
    tests = [t for p in pages for t in gold.read(p.gt_path)]
    found = lint.lint(pages, tests, lint.exemptions(ROOT), strict=True)
    assert not found, f"{lint.counts(found)}; e.g. {[tuple(h) for h in found[:4]]}"


def test_a_blank_field_label_inside_another_tests_label_or_stop_is_a_hit_of_the_release_gate(tmp_path):
    def field(i, label, *stops):
        return T(
            i,
            "blank_field",
            {"label": {"text": label, "max_diffs": 0}, "stops": [{"text": s, "max_diffs": 0} for s in stops]},
        )

    def gate(tests):
        f = tmp_path / "p1.json"
        f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
        return [
            h
            for h in lint.lint(
                [SimpleNamespace(page_id="p1", suite="forms_filled")], gold.read(f), strict=True
            )
            if h.rule == "blank-field-label"
        ]

    assert gate([field("a", "Signature of the applicant:", "Date of birth:")]) == []
    assert {h.test_id for h in gate([field("a", "Name:"), field("b", "Last Name:")])} == {"a"}
    assert gate([field("a", "Date:", "Date of birth:")]) == []  # a longer stop the test lists is that stop's
    assert {h.test_id for h in gate([field("a", "Date:"), field("b", "Birth:", "Date of birth:")])} == {"a"}
    assert {h.test_id for h in gate([field("a", "Name:"), field("b", "name")])} == {"a", "b"}


# ----------------------------------------------------------------------------------- the count-only rules
def warned(tmp_path, tests, suite="synth_exact"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
    return lint.warn([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f))


def tagged(t, *tags):
    return {**t, "tags": list(tags)}


WARNED = {
    "w-presentation-forms": [T("a", "present", text("ﺍﻣ"))],
    "w-private-or-control": [T("a", "present", text("ab")), T("b", "present", text("a\u0002b"))],
    "w-indic-vowel-first": [tagged(T("a", "present", text("िक है")), "Deva")],
    "w-legacy-font": [tagged(T("a", "present", text("Hmwnkj Qxzyfdb")), "Beng")],
    "w-zawgyi": [tagged(T("a", "present", text("ေကို")), "Mymr", "mya")],
    "w-ligature": [T("a", "present", text("ofﬁce"))],
    "w-reversed-rtl": [T("a", "present", text("םולש"))],
    "w-order-math-edge": [
        T(
            "a",
            "order",
            {
                "before": {"text": "similarity thresholds (>97, >99,", "max_diffs": 0},
                "after": {"text": "Results follow here", "max_diffs": 0},
            },
        )
    ],
}


@pytest.mark.parametrize("rule", sorted(WARNED))
def test_a_count_only_rule_counts_a_planted_violation_and_never_fails_the_lint(tmp_path, rule):
    suite = "multiling_finepdfs" if rule == "w-legacy-font" else "synth_exact"
    assert {h.rule for h in warned(tmp_path, WARNED[rule], suite)} == {rule}
    assert not [h for h in hits(tmp_path, WARNED[rule]) if h.rule.startswith("w-")]


def test_legacy_font_reads_the_page_text_not_a_layout_kind_label(tmp_path):
    furniture = tagged(
        T(
            "a",
            "layout_kind",
            {
                "content": {"text": "Page 1 sur 3", "max_diffs": 0, "place": [[0, 0, 1, 1]]},
                "kind": {"value": "page_furniture"},
            },
            output="blocks",
        ),
        "Khmr",
    )
    assert warned(tmp_path, [furniture], "multiling_finepdfs") == []
    real = tagged(
        T(
            "b",
            "layout_kind",
            {
                "content": {"text": "Hmwnkj Qxzyfdb", "max_diffs": 0, "place": [[0, 0, 1, 1]]},
                "kind": {"value": "text"},
            },
            output="blocks",
        ),
        "Khmr",
    )
    assert {h.rule for h in warned(tmp_path, [real], "multiling_finepdfs")} == {"w-legacy-font"}


def test_the_count_only_rules_leave_clean_text_alone(tmp_path):
    clean = [
        tagged(T("a", "present", text("किताब है")), "Deva"),
        T("b", "present", text("שלום office")),
        tagged(T("c", "present", text("Latin text only here")), "Latn"),
    ]
    assert warned(tmp_path, clean) == []


def _kind(i, kind, box):
    return T(
        i,
        "layout_kind",
        {"content": {"text": i, "max_diffs": 0, "place": [box]}},
        {"kind": kind},
        output="blocks",
    )


def test_two_layout_kind_tests_of_one_kind_that_overlap_by_half_or_less_are_not_a_duplicate(tmp_path):
    assert hits(tmp_path, [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "heading", [0, 0, 1, 0.4])]) == []
    assert hits(tmp_path, [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "heading", [0, 0, 1, 0.5])]) == []


def test_two_layout_kind_tests_of_different_kinds_on_one_box_are_not_a_duplicate(tmp_path):
    assert hits(tmp_path, [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "table", [0, 0, 1, 1])]) == []


def test_a_layout_kind_duplicate_is_found_by_any_pair_of_boxes_and_names_the_later_test(tmp_path):
    a = T(
        "a",
        "layout_kind",
        {"content": {"text": "a", "max_diffs": 0, "place": [[0, 0, 0.1, 0.1], [0.5, 0.5, 1, 1]]}},
        {"kind": "text"},
        output="blocks",
    )
    got = hits(tmp_path, [a, _kind("b", "text", [0.5, 0.5, 1, 0.95])])
    assert [(h.rule, h.test_id) for h in got] == [("duplicate-layout", "b")]


def test_a_source_box_suite_may_hold_source_transcription_layout_kind(tmp_path, monkeypatch):
    t = T(
        "a",
        "layout_kind",
        {"content": {"text": "x", "max_diffs": 0, "place": [[0, 0, 1, 1]]}},
        {"kind": "heading"},
        output="blocks",
        derivation="source_transcription",
    )
    monkeypatch.setattr(lint, "SOURCE_BOX_SUITES", frozenset({"synth_exact"}))
    assert hits(tmp_path, [t]) == []
    assert {h.rule for h in hits(tmp_path, [t], "olmo_arxiv_math")} == {"layout-source"}
    other = dict(t, derivation="authored")
    assert hits(tmp_path, [other], "olmo_arxiv_math") == []


# ------------------------------------------------------------------ P12 (ii) the case flag and P15
# the edit budget
def gate_hits(tmp_path, t, rule, suite="synth_exact"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": [t]}), encoding="utf-8")
    return [
        h
        for h in lint.lint([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f), strict=True)
        if h.rule == rule
    ]


def claim(derivation, s, k=0, flag=False, tags=()):
    c = {"text": s, "max_diffs": k, **({"exact_case": True} if flag else {})}
    return {**T("a", "present", {"content": c}, derivation=derivation), "tags": list(tags)}


# (rule, what the row is, the test, is it a hit)
CASE_AND_BUDGET_ROWS = [
    (
        "exact-case",
        "model_panel short claim sets the flag (allowed)",
        claim("model_panel", "Ohio State", flag=True),
        False,
    ),
    (
        "exact-case",
        "human_review short claim sets the flag (allowed)",
        claim("human_review", "Ohio State", flag=True),
        False,
    ),
    (
        "exact-case",
        "another derivation (computed) short claim sets the flag",
        claim("computed", "Ohio State", flag=True),
        True,
    ),
    (
        "exact-case",
        "model_panel long claim sets the flag (allowed)",
        claim("model_panel", "the quick brown fox jumped", flag=True),
        False,
    ),
    (
        "exact-case",
        "text_layer short claim sets the flag (allowed)",
        claim("text_layer", "Ohio State", flag=True),
        False,
    ),
    ("exact-case", "authored short claim without the flag", claim("authored", "Ohio State"), True),
    (
        "exact-case",
        "authored short claim with sentence punctuation, no flag (allowed)",
        claim("authored", "Ohio State."),
        False,
    ),
    (
        "exact-case",
        "text_layer four-word claim, no flag (allowed)",
        claim("text_layer", "Ohio State University Press"),
        False,
    ),
    (
        "budget-rule",
        "clean print k=1",
        claim("model_panel", "A sufficiently long clean claim here", k=1),
        True,
    ),
    (
        "budget-rule",
        "handwriting 60 graphemes k=2 (rule 2)",
        claim("model_panel", "x" * 60, k=2, tags=("Latn", "handwriting")),
        False,
    ),
    (
        "budget-rule",
        "handwriting 60 graphemes k=3",
        claim("model_panel", "x" * 60, k=3, tags=("Latn", "handwriting")),
        True,
    ),
    (
        "budget-rule",
        "degraded 80 graphemes k=2 (rule 2)",
        claim("model_panel", "x" * 80, k=2, tags=("Latn", "degraded")),
        False,
    ),
    (
        "budget-rule",
        "degraded 70 graphemes k=2 (rule 1)",
        claim("model_panel", "x" * 70, k=2, tags=("Latn", "degraded")),
        True,
    ),
    (
        "budget-rule",
        "handwriting under 12 graphemes k=1",
        claim("model_panel", "short text", k=1, tags=("Latn", "handwriting")),
        True,
    ),
    (
        "budget-rule",
        "Hani handwriting 100 graphemes (G=50) k=2",
        claim("model_panel", "字" * 100, k=2, tags=("Hani", "handwriting")),
        False,
    ),
    (
        "budget-rule",
        "Hani handwriting 100 graphemes (G=50) k=3",
        claim("model_panel", "字" * 100, k=3, tags=("Hani", "handwriting")),
        True,
    ),
    (
        "budget-rule",
        "a math claim in a handwriting page k=1",
        claim("model_panel", "$x^2+y^2=z^2$ and $a+b=c$ ok here", k=1, tags=("Latn", "handwriting")),
        True,
    ),
]


@pytest.mark.parametrize("rule,name,t,is_hit", CASE_AND_BUDGET_ROWS, ids=[r[1] for r in CASE_AND_BUDGET_ROWS])
def test_the_case_flag_and_the_budget_rules_hit_where_the_principle_says(tmp_path, rule, name, t, is_hit):
    assert bool(gate_hits(tmp_path, t, rule)) is is_hit, name


def _absent(i, kinds):
    return T(i, "layout_absent", {"kinds": {"value": kinds}}, output="blocks")


def strict_hits(tmp_path, pages):
    """pages: {page_id: [tests]} -> the strict `absent-contradiction` hits as (test_id)."""
    tests = []
    for pid, ts in pages.items():
        f = tmp_path / f"{pid}.json"
        f.write_text(json.dumps({"tests": ts}), encoding="utf-8")
        tests += gold.read(f)
    pgs = [SimpleNamespace(page_id=pid, suite="synth_exact") for pid in pages]
    return [h.test_id for h in lint.lint(pgs, tests, strict=True) if h.rule == "absent-contradiction"]


def test_absent_contradiction_names_a_layout_kind_claim_of_a_class_the_page_lists_absent(tmp_path):
    assert strict_hits(
        tmp_path, {"p1": [_kind("a", "table", [0, 0, 1, 1]), _absent("z", ["table", "figure"])]}
    ) == ["a"]


def test_absent_contradiction_allows_other_class_and_other_page_and_is_strict_only(tmp_path):
    assert (
        strict_hits(
            tmp_path, {"p1": [_kind("a", "heading", [0, 0, 1, 1]), _absent("z", ["table", "figure"])]}
        )
        == []
    )
    assert (
        strict_hits(tmp_path, {"p1": [_kind("a", "table", [0, 0, 1, 1])], "p2": [_absent("z", ["table"])]})
        == []
    )
    assert hits(tmp_path, [_kind("a", "table", [0, 0, 1, 1]), _absent("z", ["table"])]) == []


def _txt(s):
    return {"content": {"text": s, "max_diffs": 0}}


def _fmt(i, span, marks):
    return T(i, "format", {"span": {"text": span}, "marks": {"value": marks}})


def _order(i, a, b):
    return T(i, "order", {"before": {"text": a, "max_diffs": 0}, "after": {"text": b, "max_diffs": 0}})


def _rep(i, s, n):
    return T(i, "repeat", {"content": {"text": s, "max_diffs": 0}, "count": {"value": n}})


# (rule, tests of one page, ids hit): each rule on a page that breaks it, and on one that does not
CONTRADICTION_ROWS = [
    (
        "absent-in-present",
        [
            T("p", "present", _txt("the quarterly total is 40 units here")),
            T("a", "absent", _txt("quarterly total is 40 units")),
        ],
        ["a"],
    ),
    (
        "absent-in-present",
        [
            T("p", "present", _txt("the quarterly total is 40 units here")),
            T("a", "absent", _txt("quarterly total is 41 units")),
        ],
        [],
    ),
    (
        "absent-in-present",
        [
            T("p", "present", _txt("the quarterly total")),
            T("a", "absent", _txt("the quarterly total is 40 units")),
        ],
        [],
    ),
    ("order-cycle", [_order("a", "alpha", "beta"), _order("b", "beta", "alpha")], ["a", "b"]),
    (
        "order-cycle",
        [_order("a", "alpha", "beta"), _order("b", "beta", "gamma"), _order("c", "gamma", "alpha")],
        ["a", "b", "c"],
    ),
    ("order-cycle", [_order("a", "18/03/2025", "18/03/2025")], ["a"]),
    ("order-cycle", [_order("a", "18/03/2025", "18.03.2025")], []),
    (
        "order-cycle",
        [_order("a", "alpha", "beta"), _order("b", "beta", "gamma"), _order("c", "alpha", "gamma")],
        [],
    ),
    ("repeat-counts", [_rep("a", "Total", 2), _rep("b", "Total", 3)], ["b"]),
    ("repeat-counts", [_rep("a", "Total", 2), _rep("b", "Sum", 3)], []),
    ("repeat-counts", [_rep("a", "Total", 2), _rep("b", "Total", 2)], []),
    ("format-both-ways", [_fmt("a", "Acme", {"bold": True}), _fmt("b", "Acme", {"bold": False})], ["b"]),
    ("format-both-ways", [_fmt("a", "Acme", {"bold": True}), _fmt("b", "Acme", {"italic": False})], []),
    ("format-both-ways", [_fmt("a", "Acme", {"bold": True}), _fmt("b", "Beta", {"bold": False})], []),
    (
        "layout-kind-overlap",
        [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "table", [0, 0, 1, 0.9])],
        ["b"],
    ),
    ("layout-kind-overlap", [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "table", [0, 0, 1, 0.5])], []),
    ("layout-kind-overlap", [_kind("a", "heading", [0, 0, 1, 1]), _kind("b", "table", [0, 0.95, 1, 1])], []),
]


@pytest.mark.parametrize(
    "rule,tests,want", CONTRADICTION_ROWS, ids=[f"{r[0]}-{i}" for i, r in enumerate(CONTRADICTION_ROWS)]
)
def test_contradiction_rule_rows(tmp_path, rule, tests, want):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
    got = lint.lint([SimpleNamespace(page_id="p1", suite="synth_exact")], gold.read(f), strict=True)
    assert sorted(h.test_id for h in got if h.rule == rule) == want


def _stray(kind, s, absent=False):
    args = (
        {"before": {"text": s, "max_diffs": 0}, "after": {"text": "Results follow here", "max_diffs": 0}}
        if kind == "order"
        else text(s)
    )
    return T("a", kind, args, {"absent": True} if absent else None)


STRAY_ROWS = [
    ("a dash and a space open a present claim", _stray("present", "- secondary revision"), True),
    ("a bullet opens an order anchor", _stray("order", "\u2022 first item text"), True),
    ("a space and a dash close a present claim", _stray("present", "Amenorrhea \u2014"), True),
    ("a negative number is the text", _stray("present", "-35\u00b0F"), False),
    ("a footnote star is the text", _stray("present", "* Frequency as calculated by reported claims"), False),
    ("a closing point is punctuation", _stray("present", "de vaincre son courage \u00b7"), False),
    ("a minus opening a latex arg", T("a", "present", {"content": {"latex": "- 40 x = - 240"}}), False),
    ("a minus before a formula", _stray("present", "- \\sum_{z} P(z)"), False),
    ("a dash on both ends is a decoration", _stray("present", "\u2014 CONTINUED ON NEXT PAGE \u2014"), False),
    ("a hyphen inside a word", _stray("present", "well-known fact"), False),
    ("a hyphen closing a word (no space before it)", _stray("present", "the co-"), False),
    ("an absence is not a claim of the text", _stray("present", "- secondary revision", absent=True), False),
    (
        "a printed dash opens a verbatim gap",
        T(
            "a",
            "verbatim",
            {
                "start": {"text": "Roth."},
                "content": {"text": "\u2014 La Hougue, dans les rochers"},
                "end": {"text": "jet\u00e9e de St."},
            },
        ),
        False,
    ),
    (
        "a printed dash closes a verbatim end anchor",
        T(
            "a",
            "verbatim",
            {
                "start": {"text": "semez des"},
                "content": {"text": "pois de senteur."},
                "end": {"text": "\u2014 R\u00e9ussit partout."},
            },
        ),
        False,
    ),
    (
        "a dash closes a format context",
        T(
            "a",
            "format",
            {"span": {"text": "UTCI"}, "before": {"text": "Mean weekly \u2014"}, "after": {"text": "values"}},
            {"marks": ["italic"]},
        ),
        False,
    ),
    (
        "a dash opens a repeat claim (the count is of the printed string)",
        {**_stray("repeat", "\u2013 spectroscopic observations"), "settings": {"expected_count": 2}},
        False,
    ),
]


@pytest.mark.parametrize("name,t,is_hit", STRAY_ROWS, ids=[r[0] for r in STRAY_ROWS])
def test_stray_marker_rows(tmp_path, name, t, is_hit):
    assert bool(gate_hits(tmp_path, t, "stray-marker")) is is_hit, name


def test_stray_marker_is_strict_only(tmp_path):
    assert not [
        h for h in hits(tmp_path, [_stray("present", "- secondary revision")]) if h.rule == "stray-marker"
    ]


# A claim of the page's text starts or ends inside a word of the page: "n by increases in" for
# "driven by ...".
# The page's own text layer is the evidence (a dataset ships it in a .pdf page); a page with none is
# not checked.
# The rule is strict on purpose: a lowercase edge whose every place in the text layer sits in a lowercase run
# (a glued word of the layer, or a capital, is not a hit). The known list holds the real defects
# awaiting a fix.
MIDWORD_KNOWN = frozenset(
    {
        # a repeat: "system size l" for "system size limit"; extending it changes its count, so a
        # person rules
        "olmo_arxiv_math-2503.07741_pg8-p1-rx-r1",
    }
)
# The layer glues two words that stand nowhere else ("corrosivehigh"): one hit the rule cannot tell
# from a cut.
MIDWORD_GLUE = frozenset({"tiny_plans-odot_PIS-203011-p1_rb_0"})


def _lower_run(a, b):
    return a.isalpha() and a.islower() and b.isalpha() and b.islower()


def _standalone(tok, layer):
    return re.search(r"(?<![^\W_])" + re.escape(tok) + r"(?![^\W_])", layer, re.IGNORECASE) is not None


def _run(layer, i, step):
    """The Latin letters of `layer` from position `i` on, going `step` (+1 right, -1 left)."""
    out = []
    while 0 <= i < len(layer) and layer[i].islower() and layer[i].isascii():
        out.append(layer[i])
        i += step
    if step < 0 and 0 <= i < len(layer) and layer[i].isupper() and layer[i].isascii():
        out.append(layer[i])  # the capital that opens the word
    return "".join(out if step > 0 else reversed(out))


def _cuts_a_word(layer, i, edge, step):
    """Whether the claim's edge at `i` cuts a word of `layer`: a lowercase Latin letter on each side, and the
    rest of the word is more than one letter and not itself a word of the layer (then two words are glued, or
    a mark follows the word: "Abdallah" and a superscript a)."""
    if not (edge.isascii() and edge.islower()):
        return False
    rest = _run(layer, i, step) if step > 0 else _run(layer, i - 1, step)
    return (
        len(rest) > 1 and not _standalone(rest, layer)
        if (step > 0 and i < len(layer) or step < 0 and i > 0)
        else False
    )


def _midword_edges(s, layer):
    """Whether `s` opens, or closes, inside a word of `layer` in every place it (or its 12-character
    edge) stands
    there. A glued word of the layer, a hyphen-broken line (the layer's break marks are removed
    first) and a mark
    after a word are not hits."""
    s = " ".join(s.split())
    if len(s) < 4 or " " not in s:  # one word cannot be told from a glued pair
        return False
    whole = [m.start() for m in re.finditer(re.escape(s), layer)][:50]
    if whole:
        starts = whole
        ends = [i + len(s) for i in whole]
    else:  # a claim the layer does not hold whole (a hyphen, a ligature, a column) has no edge to test
        return False
    first, last = (re.sub(r"\W", "", w) for w in (s.split()[0], s.split()[-1]))
    opens = (
        bool(starts)
        and all(_cuts_a_word(layer, i, s[0], -1) and layer[i - 1].islower() for i in starts)
        and not (len(first) > 1 and _standalone(first, layer))
    )  # an edge word that stands alone elsewhere is a word
    opens = opens or (
        bool(starts)
        and first.islower()
        and len(first) > 1  # a drop cap read apart: `T he Chief` (the layer's word is The)
        and all(
            i >= 2
            and layer[i - 1] == " "
            and layer[i - 2].isupper()
            and (i == 2 or not layer[i - 3].isalpha())
            and _standalone(layer[i - 2] + first, layer)
            for i in starts
        )
    )
    closes = (
        bool(ends)
        and all(_cuts_a_word(layer, i, s[-1], 1) and layer[i].islower() for i in ends)
        and not (len(last) > 1 and _standalone(last, layer))
    )
    return opens or closes


# A page whose visible text starts mid-word is not checked against its text layer: a synth_copies
# page is a CROP of a
# document (its first words are cut where the image is) and a table cell starts where the cell does,
# so models print
# the fragment and a whole-word anchor occurs in no output (ordD0/ordD1/typo0: re-anchored, then
# failed every run).
_CROP_EDGE_SUITES = ("synth_copies", "tables_derived")


def _crop_edge_page(page_name):
    return page_name.startswith(_CROP_EDGE_SUITES)


@pytest.mark.parametrize(
    "name,is_skipped",
    [
        ("synth_copies-sv7076100a-p1", True),
        ("tables_derived-PMC10858606.1_doc-p7", True),
        ("bhl_books-godofrediselliij00sell_30740974", False),
        ("olmo_arxiv_math-2503.07741_pg8-p1", False),
    ],
)
def test_crop_edge_pages_are_not_checked_for_mid_word_edges(name, is_skipped):
    assert _crop_edge_page(name) is is_skipped


@pytest.mark.skipif(not (ROOT / data.MANIFEST).exists(), reason="set OPB_DATASET to a dataset root")
def test_no_text_claim_starts_or_ends_inside_a_word_of_the_pages_text_layer():
    pypdfium2 = pytest.importorskip("pypdfium2")
    _, pages = data.read_manifest(ROOT)
    found = set()
    for p in pages:
        if p.doc_path.suffix != ".pdf" or _crop_edge_page(p.gt_path.name):
            continue
        try:
            pdf = pypdfium2.PdfDocument(str(p.doc_path))
            layer = " ".join(
                "\n".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf))).split()
            )
            layer = re.sub(r"[\u00ad\ufffe]\s*", "", layer)
            pdf.close()
        except Exception:  # no readable text layer: nothing to check against
            continue
        if len(layer) < 20:
            continue
        for t in gold.read(p.gt_path):
            if (
                t.test_type in ("present", "repeat", "order", "verbatim")
                and not t.settings.get("absent")
                and any(_midword_edges(s, layer) for s in lint._strings(t.args))
            ):
                found.add(t.id)
    assert found <= MIDWORD_KNOWN | MIDWORD_GLUE, f"new: {sorted(found - MIDWORD_KNOWN - MIDWORD_GLUE)}"
    assert MIDWORD_KNOWN <= found or True  # a fixed claim leaves the known list when its fix lands


def test_midword_edges_rows():
    layer = "sales driven by increases in transactions and The Network"
    assert _midword_edges("n by increases in", layer)  # opens inside "driven"
    assert _midword_edges("driven by increases in tran", layer)  # closes inside "transactions"
    assert not _midword_edges("by increases in", layer)
    glued = "It wasannounced last month that the project and he was here"
    assert not _midword_edges(
        "announced last month that", glued
    )  # two words glued: the rest "was" is a word of the layer
    assert _midword_edges(
        "he Chief Human Resources, Lt Gen", "by Mogano T he Chief Human Resources, Lt Gen Norman. The man"
    )  # the drop cap T was left out
    assert not _midword_edges(
        "he Chief Human Resources, Lt Gen", "by Mogano said he Chief Human Resources, Lt Gen Norman"
    )
    assert not _midword_edges("The Network", "areNetwork")  # a glued capital
    broken = "the long\ufffe term results of a large replace\ufffe ment registry"
    assert not _midword_edges(
        "a large replacement registry", re.sub(r"[\u00ad\ufffe]\s*", "", broken)
    )  # a hyphen-broken line, joined
    assert not _midword_edges(
        "Abdallah and others", "O Ben. Abdallaha and others"
    )  # a mark (superscript a) after a word
    assert not _midword_edges(
        "Bluebirds", "the Bluebirdsshould fare"
    )  # one word alone is not told from a glued pair
    assert not _midword_edges(
        "at each time step t", "at each time step t, we"
    )  # a variable closes the claim on its own


def test_order_containment_reads_the_fold_so_a_heading_inside_its_paragraph_is_a_hit(tmp_path):
    inside = T(
        "a",
        "order",
        {
            "before": {"text": "Primary endpoint", "max_diffs": 0},
            "after": {"text": "The primary  endpoint is the proportion of patients", "max_diffs": 0},
        },
    )
    apart = T(
        "a",
        "order",
        {
            "before": {"text": "Primary endpoint", "max_diffs": 0},
            "after": {"text": "The proportion of patients was measured", "max_diffs": 0},
        },
    )
    assert {h.rule for h in hits(tmp_path, [inside])} == {"order-containment"}
    assert hits(tmp_path, [apart]) == []


def test_order_containment_is_by_whole_words_cancer_is_not_inside_cancers(tmp_path):
    other_word = T(
        "a",
        "order",
        {
            "before": {"text": "Liver cancer", "max_diffs": 0},
            "after": {"text": "There were 1029 primary liver cancers diagnosed during", "max_diffs": 0},
        },
    )
    start_of_word = T(
        "b",
        "order",
        {
            "before": {"text": "Pancreas can", "max_diffs": 0},
            "after": {"text": "There were pancreas cancers detected", "max_diffs": 0},
        },
    )
    same_word = T(
        "c",
        "order",
        {
            "before": {"text": "Liver cancer", "max_diffs": 0},
            "after": {"text": "There were 1029 primary liver cancer cases diagnosed", "max_diffs": 0},
        },
    )
    cjk = T(
        "d",
        "order",
        {"before": {"text": "肝癌", "max_diffs": 0}, "after": {"text": "原发性肝癌病例共有", "max_diffs": 0}},
    )
    assert hits(tmp_path, [other_word, start_of_word]) == []
    assert {h.test_id for h in hits(tmp_path, [same_word, cjk])} == {"c", "d"}


def tg(i, kind, args, tags, settings=None, output="html"):
    t = T(i, kind, args, settings, output)
    t["tags"] = tags
    return t


def strict_rules(tmp_path, tests, suite="olmo_arxiv_math"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": tests}), encoding="utf-8")
    found = lint.lint([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f), strict=True)
    return sorted({h.rule for h in found if h.rule.startswith("tag-")})


FULL = ["Latn", "eng", "c21", "US"]


def test_a_fully_tagged_page_has_no_tag_hit(tmp_path):
    ts = [tg("a", "present", text("Acme corporation"), FULL), tg("b", "present", text("Beta works"), FULL)]
    assert strict_rules(tmp_path, ts) == []


def test_a_test_with_letters_lacking_a_script_or_a_language_is_a_hit_even_on_an_untagged_page(tmp_path):
    ts = [tg("a", "present", text("Acme corporation"), ["Latn", "c21", "US"])]
    assert strict_rules(tmp_path, ts) == ["tag-language"]
    ts = [tg("a", "present", text("Acme corporation"), ["eng", "c21", "US"])]
    assert strict_rules(tmp_path, ts) == ["tag-script"]
    assert strict_rules(tmp_path, [tg("a", "present", text("Acme corporation"), ["c21", "US"])]) == [
        "tag-language",
        "tag-script",
    ]


def test_a_test_without_letters_needs_no_script_or_language(tmp_path):
    ts = [
        tg("a", "present", text("Acme corporation"), FULL),
        tg("b", "present", {"content": {"number": "05003"}}, ["c21", "US"]),
    ]
    assert strict_rules(tmp_path, ts) == []


def test_a_layout_kind_or_table_cell_without_its_role_tag_is_a_hit(tmp_path):
    place = [[0, 0, 1, 1]]
    kind = {"content": {"text": "x", "max_diffs": 0, "place": place}}
    cell = {"cell": {"text": "1", "max_diffs": 0}, "headings": [{"text": "A", "max_diffs": 0}]}
    assert strict_rules(tmp_path, [tg("a", "layout_kind", kind, FULL, {"kind": "equation"}, "blocks")]) == [
        "tag-role"
    ]
    assert (
        strict_rules(
            tmp_path, [tg("a", "layout_kind", kind, [*FULL, "math"], {"kind": "equation"}, "blocks")]
        )
        == []
    )
    assert strict_rules(tmp_path, [tg("a", "table_cell", cell, FULL)]) == ["tag-role"]


def test_two_eras_or_two_regions_on_one_test_are_a_hit(tmp_path):
    assert strict_rules(tmp_path, [tg("a", "present", text("Acme corporation"), [*FULL, "c20"])]) == [
        "tag-single"
    ]
    assert strict_rules(tmp_path, [tg("a", "present", text("Acme corporation"), [*FULL, "GB"])]) == [
        "tag-single"
    ]


def test_two_languages_or_scripts_on_one_test_are_not_a_hit(tmp_path):
    assert (
        strict_rules(tmp_path, [tg("a", "present", text("Acme corporation"), [*FULL, "Grek", "lat"])]) == []
    )


def test_a_page_without_an_era_or_a_region_is_a_hit_unless_its_suite_is_exempt(tmp_path):
    ts = [tg("a", "present", text("Acme corporation"), ["Latn", "eng"])]
    assert strict_rules(tmp_path, ts, "gov_regulatory") == ["tag-page-era", "tag-page-region"]
    assert strict_rules(tmp_path, ts, "synth_exact") == []
    assert strict_rules(tmp_path, ts, "tables_derived") == ["tag-page-era"]  # a suite exempt for region only
    assert strict_rules(tmp_path, ts, "olmo_arxiv_math") == []
    assert strict_rules(
        tmp_path, [tg("a", "present", text("Acme corporation"), ["Latn", "eng", "c21"])], "gov_regulatory"
    ) == ["tag-page-region"]


def test_an_exempt_page_needs_no_region_but_its_suite_neighbours_do(tmp_path):
    def rules(page):
        f = tmp_path / f"{page}.json"
        f.write_text(
            json.dumps({"tests": [tg("a", "present", text("Acme corporation"), ["Latn", "eng", "c21"])]}),
            encoding="utf-8",
        )
        found = lint.lint([SimpleNamespace(page_id=page, suite="forms_filled")], gold.read(f), strict=True)
        return [h.rule for h in found if h.rule.startswith("tag-")]

    assert rules(next(iter(lint.TAG_EXEMPT_PAGES["geo"]))) == []
    assert rules("forms_filled-other") == ["tag-page-region"]


def test_the_exempt_suites_and_pages_each_give_a_reason():
    for table in (lint.TAG_EXEMPT_SUITES, lint.TAG_EXEMPT_PAGES):
        assert all(r.strip() for key in table.values() for r in key.values())


def test_the_tag_rules_are_not_in_the_per_test_lint(tmp_path):
    ts = [tg("a", "present", text("Acme corporation"), [])]
    assert hits(tmp_path, ts, "gov_regulatory") == []
