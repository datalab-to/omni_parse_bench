"""The gold lint (omni_parse_bench/scorers/unit_tests/lint.py): each rule on a test that breaks it and one
that does not, and, with OPB_DATASET set, no hit on the published gold but the claims its `lint_exempt.json`
lists."""

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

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
    "repeat-zero": [],  # the loader refuses count 0: the rule is the guard behind it
    "heading-count": [],  # the loader refuses one heading: the rule is the guard behind it
    "order-containment": [
        T(
            "a",
            "order",
            {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Alpha beta", "max_diffs": 0}},
        )
    ],
    "latex-exact": [T("a", "present", text("the $\\alpha$ class"))],
    "latex-diagram": [],  # the loader refuses a diagram in KaTeX: the rule is the guard behind it
    "unclosed-list": [T("a", "present", text("see notes (7, 8"))],
    "digit-sub": [T("a", "present", text("H2<sub>2</sub>O is 1<sub>2</sub> water"))],
    "format-enumerator": [
        T("a", "format", {"span": {"text": "19. Autres démonstrations"}, "marks": {"value": {"bold": True}}})
    ],
    "duplicate": [T("a", "present", text("Acme corporation")), T("b", "present", text("Acme corporation"))],
    "layout-source": [
        T(
            "a",
            "layout_kind",
            {"content": {"text": "x", "place": [[0, 0, 1, 1]]}, "kind": {"value": "heading"}},
            output="blocks",
            derivation="source_transcription",
        )
    ],
    "duplicate-layout": [
        T(
            "a",
            "layout_kind",
            {"content": {"text": "x", "place": [[0, 0, 1, 1]]}, "kind": {"value": "heading"}},
            output="blocks",
        ),
        T(
            "b",
            "layout_kind",
            {"content": {"text": "y", "place": [[0, 0, 1, 0.99]]}, "kind": {"value": "heading"}},
            output="blocks",
        ),
    ],
}


@pytest.mark.parametrize("rule", [r for r, ts in BROKEN.items() if ts])
def test_a_test_that_breaks_a_rule_is_a_hit_of_that_rule_alone(tmp_path, rule):
    assert {h.rule for h in hits(tmp_path, BROKEN[rule])} == {rule}


@pytest.mark.parametrize(
    "body,hit",
    [
        (r"\\begin{tikzcd} A \\arrow[r] & B \\end{tikzcd}", True),
        (r"\\xymatrix{A \\ar[r] & B}", True),
        (r"\\begin{CD} A @>>> B \\end{CD}", True),
        (r"\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}", False),
        (r"A \\to B", False),
    ],
)
def test_a_latex_claim_over_a_diagram_is_a_hit_of_latex_diagram(body, hit):
    t = SimpleNamespace(id="a", test_type="present", args={"content": {"latex": body}})
    assert bool(lint.r_latex_diagram(t, "synth_exact")) is hit


def test_clean_tests_have_no_hit(tmp_path):
    place = [[0, 0, 1, 1]]
    ts = [
        T("a", "present", text("Acme corporation")),
        T("b", "absent", text("Acme corporation of Delaware")),
        T(
            "c",
            "layout_kind",
            {"content": {"text": "x\ufffd", "place": place}, "kind": {"value": "heading"}},
            output="blocks",
        ),
        T(
            "d",
            "order",
            {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Beta", "max_diffs": 0}},
        ),
    ]
    assert hits(tmp_path, ts) == []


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
        loader._absent("w", {"content": {"text": text_, "max_diffs": 0}}, {})
    for short in ("alone", "12345", "x"):
        with pytest.raises(ValueError, match="at least 2 words or 8 cells"):
            loader._absent("w", {"content": {"text": short, "max_diffs": 0}}, {})


def test_max_tables_on_a_page_with_a_figure_is_a_hit_of_scope(tmp_path):
    mt = T("a", "max_tables", {"max": {"value": 2}})
    figure = T(
        "f",
        "layout_kind",
        {
            "content": {"text": "x\ufffd", "place": [[0, 0, 1, 1]]},
            "kind": {"value": "figure"},
        },
        output="blocks",
    )
    assert {h.rule for h in hits(tmp_path, [mt, figure])} == {"max-tables-scope"}
    heading = T(
        "f",
        "layout_kind",
        {
            "content": {"text": "x\ufffd", "place": [[0, 0, 1, 1]]},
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


def test_a_blank_field_stop_that_holds_its_label_is_a_hit_of_the_lint(tmp_path):
    def hits(label, *stops):
        f = tmp_path / "p1.json"
        test = T(
            "a",
            "blank_field",
            {"label": {"text": label, "max_diffs": 0}, "stops": [{"text": s, "max_diffs": 0} for s in stops]},
        )
        f.write_text(json.dumps({"tests": [test]}), encoding="utf-8")
        found = lint.lint([SimpleNamespace(page_id="p1", suite="forms_filled")], gold.read(f))
        return [h for h in found if h.rule == "blank-field-own-stop"]

    assert [h.rule for h in hits("a", "a a")] == ["blank-field-own-stop"]
    assert hits("Total", "Total Total Row") == []  # the rest is not a leading part of the stop
    assert hits("Date:", "Date of birth:") == []  # a stop that begins with the label is well formed
    assert hits("Name:", "Last Name:") == []


def _kind(i, kind, box):
    return T(
        i,
        "layout_kind",
        {"content": {"text": i, "place": [box]}, "kind": {"value": kind}},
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
        {
            "content": {"text": "a", "place": [[0, 0, 0.1, 0.1], [0.5, 0.5, 1, 1]]},
            "kind": {"value": "text"},
        },
        output="blocks",
    )
    got = hits(tmp_path, [a, _kind("b", "text", [0.5, 0.5, 1, 0.95])])
    assert [(h.rule, h.test_id) for h in got] == [("duplicate-layout", "b")]


def test_a_source_box_suite_may_hold_source_transcription_layout_kind(tmp_path, monkeypatch):
    t = T(
        "a",
        "layout_kind",
        {"content": {"text": "x", "place": [[0, 0, 1, 1]]}, "kind": {"value": "heading"}},
        output="blocks",
        derivation="source_transcription",
    )
    monkeypatch.setattr(lint, "SOURCE_BOX_SUITES", frozenset({"synth_exact"}))
    assert hits(tmp_path, [t]) == []
    assert {h.rule for h in hits(tmp_path, [t], "olmo_arxiv_math")} == {"layout-source"}
    other = dict(t, derivation="authored")
    assert hits(tmp_path, [other], "olmo_arxiv_math") == []


def gate_hits(tmp_path, t, rule, suite="synth_exact"):
    f = tmp_path / "p1.json"
    f.write_text(json.dumps({"tests": [t]}), encoding="utf-8")
    return [
        h
        for h in lint.lint([SimpleNamespace(page_id="p1", suite=suite)], gold.read(f), strict=True)
        if h.rule == rule
    ]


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
    return T("a", "absent" if absent else kind, args)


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
        "a dash closes a format context",
        T(
            "a",
            "format",
            {
                "span": {"text": "UTCI"},
                "before": {"text": "Mean weekly \u2014"},
                "after": {"text": "values"},
                "marks": {"value": {"italic": True}},
            },
        ),
        False,
    ),
    (
        "a dash opens a repeat claim (the count is of the printed string)",
        {
            **_stray("repeat", "\u2013 spectroscopic observations"),
            "args": {
                "content": {"text": "\u2013 spectroscopic observations", "max_diffs": 0},
                "count": {"value": 2},
            },
        },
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
    kind = {"content": {"text": "x", "place": place}, "kind": {"value": "equation"}}
    cell = {"cell": {"text": "1", "max_diffs": 0}, "headings": [{"text": "A", "max_diffs": 0}]}
    assert strict_rules(tmp_path, [tg("a", "layout_kind", kind, FULL, None, "blocks")]) == ["tag-role"]
    assert strict_rules(tmp_path, [tg("a", "layout_kind", kind, [*FULL, "math"], None, "blocks")]) == []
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


def test_the_tag_rules_are_not_in_the_per_test_lint(tmp_path):
    ts = [tg("a", "present", text("Acme corporation"), [])]
    assert hits(tmp_path, ts, "gov_regulatory") == []


def test_a_format_span_opening_with_an_enumerator_needs_context_before_it(tmp_path):
    """`format-enumerator`: `19. Title` bold with no `before` is flagged; the text after the number, or the
    same span with context before it, is not; a letter and a dot opening a span is a word, not flagged."""
    bold = {"bold": True}
    flagged = [h.rule for h in hits(tmp_path, [_fmt("a", "19. Autres démonstrations", bold)])]
    assert "format-enumerator" in flagged
    for before in ("1780.", " [45]. Recent studies have ", "5. "):
        t = T("a", "format", {"span": {"text": "Data"}, "before": {"text": before}, "marks": {"value": bold}})
        assert "format-enumerator" in [h.rule for h in hits(tmp_path, [t])], before
    for ok in (
        [_fmt("a", "Autres démonstrations", bold)],
        [
            T(
                "a",
                "format",
                {
                    "span": {"text": "280. Campsicnemus"},
                    "before": {"text": "Hydrophorinae."},
                    "marks": {"value": bold},
                },
            )
        ],
        [_fmt("a", "N. Dahlia.", bold)],
    ):
        assert "format-enumerator" not in [h.rule for h in hits(tmp_path, ok)], ok
