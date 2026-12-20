"""Cross-type invariances and system-level laws (`laws.md` §0c, §7): batch/claim independence,
padding/container matrices, level monotonicity, either-reading, composition, and determinism."""

import ast
import collections
import hashlib
import html as _html
import inspect
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from support import schema_form
from support.answers import TESTS, answer
from support.shard import pool_shard, sharded
from support.witness import witness_check

from metamorphic import sweep_types
from metamorphic.common import (
    TEXT,
    escaped,
    passes,
)
from metamorphic.common import (
    cell_passes as _fs_cell_passes,
)
from metamorphic.common import (
    cell_test as _fs_cell_test,
)
from metamorphic.common import (
    ru_verdicts as _ru_verdicts,
)
from metamorphic.common import (
    text_test as _fs_text_test,
)
from metamorphic.sweep_pairs import PAIRS as SWEEP_PAIRS
from metamorphic.sweep_strings import STRINGS as SWEEP_STRINGS
from metamorphic.sweep_types import _arg, _run, evaluate_all_types, has_html_tags
from omni_parse_bench import chain
from omni_parse_bench.chain.search import _SLICE_MIN_CELLS as _MP__SLICE_MIN_CELLS
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.reading.fold import FOLD
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    UnitTests,
    ops,
    repeat,
    runners,
    schema,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import repeat as repeat_runner
from omni_parse_bench.scorers.unit_tests import tests as _tests

# ------------------------------------------------------------------------------------ batch independence




# ------------------------------------------------------------------------------------ composition


TRANSFORMS = [(f, n, a, b) for f, n, a, b in SWEEP_PAIRS if not has_html_tags(a)]
BY_FAMILY: dict[str, list[tuple[str, str, str, str]]] = collections.defaultdict(list)
for f, n, a, b in TRANSFORMS:
    BY_FAMILY[f].append((f, n, a, b))
FAMILIES = sorted(BY_FAMILY)


def pick(family: str, other: str) -> tuple[str, str, str, str]:
    members = BY_FAMILY[family]
    return members[int(hashlib.sha256(f"{family}|{other}".encode()).hexdigest(), 16) % len(members)]


COMBOS = [(pick(f, g), pick(g, f)) for i, f in enumerate(FAMILIES) for g in FAMILIES[i:]]
if os.environ.get("OPB_COMPOSITION_FULL"):
    # the full product of every two transforms of the corpus (about 11,000 pairs x 2 arrangements x
    # 31 harnesses: hours on one core): a cluster run
    COMBOS = [(a, b) for i, a in enumerate(TRANSFORMS) for b in TRANSFORMS[i:]]
ARRANGEMENTS = {"adjacent": " ", "apart": " and then the next one is "}
_alone: dict[tuple[str, str], dict[str, bool | None]] = {}


def alone(a: str, b: str) -> dict[str, bool | None]:
    if (a, b) not in _alone:
        _alone[(a, b)] = {k: v[0] for k, v in evaluate_all_types(a, b).items()}
    return _alone[(a, b)]


def broken(t1, t2, arrangement) -> dict[str, str]:
    (_, _, a1, b1), (_, _, a2, b2) = t1, t2
    sep = ARRANGEMENTS[arrangement]
    first, second = alone(a1, b1), alone(a2, b2)
    both = {k: v[0] for k, v in evaluate_all_types(a1 + sep + a2, b1 + sep + b2).items()}
    return {k: "" for k, ok in both.items() if ok is False and first.get(k) is True and second.get(k) is True}


# The full product (OPB_COMPOSITION_FULL=1) breaks on a known set of its 37,830 (pair, arrangement)
# items: synthetic compositions, no real verdict
# moves. Each (transform pair, arrangement) listed in composition_full_known.txt is a strict
# expected failure; when a fix lands the item passes,
# strict fails it: regenerate the list.


def _items():
    """The parametrized items, with the id pytest gives them (a family pair's repeats are
    numbered 0, 1, ...)"""
    names = [f"{a[0]}+{b[0]}" for a, b in COMBOS]
    seen: collections.Counter = collections.Counter()
    out = []
    for (t1, t2), name in zip(COMBOS, names, strict=True):
        n = seen[name]
        seen[name] += 1
        for arrangement in sorted(ARRANGEMENTS):
            tag = f"{name}{n}" if names.count(name) > 1 else name
            out.append(pytest.param(t1, t2, arrangement, id=f"{tag}-{arrangement}"))
    return out


@pytest.mark.parametrize("t1, t2, arrangement", _items())
def test_two_transforms_that_pass_alone_pass_together(t1, t2, arrangement):
    """When a page writes the gold's text another way in one place (a case, a mark, a fraction, a
    leader, a comb, a caret, ...) and a test type passes it, and the same holds for another way in
    another place, the page with both passes that test type, side by side and apart: the composition
    law.
    Why it matters for a score: a page with two harmless differences must not fail; the reader's
    rules must not interact."""
    got = {k for k in broken(t1, t2, arrangement)}
    assert not got, (t1[:2], t2[:2], arrangement, sorted(got))


# Present-type composition breaks: a page that adds a harmless difference to a text the reader
# reads alone. (name, gold, page): every one fails `present`, `order`, `repeat`, `heading_levels`
# and `list_markers` today.
EXPLICIT = [
    ("struck-then-math", "add 1/2 cup", "add <s>old</s> $\\frac{1}{2}$ cup"),
    ("struck-then-math-2", "value x + 1 ok", "value <s>old</s> $x + 1$ ok"),
]
# the one that still breaks (a struck run before maths); the other nine pass. Expected flip:
# `struck-then-math` (`1/2` against `\frac{1}{2}`) now passes: the 1-3 letter-run law reads `cup` as
# the quantity's own
CORE = ("present", "order_before", "order_after", "repeat_1", "heading_levels", "list_ol")


@pytest.mark.parametrize(
    "name, gold, page",
    [pytest.param(*r, id=r[0]) for r in EXPLICIT],
)
def test_a_page_with_a_second_harmless_difference_still_passes(name, gold, page):
    """The explicit composition breaks (a struck run before math, a raised 1 in CJK text, a middle
    dot with a mark, a mark between a number and its unit, a chillu with a dagger, two marks side by
    side, a struck run holding a struck word): the page passes `present`, `order`, `repeat`,
    `heading_levels` and `list_markers`. A strict expected failure each while it still breaks
    (struck before maths); the others pass now.
    Why it matters for a score: these are compositions of two differences the reader reads alone."""
    got = evaluate_all_types(gold, page)
    assert not [k for k in CORE if got[k][0] is False], name


# ------------------------------------------------------------------------------------ cross-type implications


_CT_WORDS = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "omega", "sigma"]
_ct_phrase = st.lists(st.sampled_from(_CT_WORDS), min_size=2, max_size=3, unique=True).map(" ".join)
_ct_other = st.lists(st.sampled_from(_CT_WORDS), min_size=2, max_size=3, unique=True).map(" ".join)


def _ct_mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _ct_tx(s, md=0):
    return {"text": s, "max_diffs": md}


def _ct_ok(kind, params, page):
    return runners.run(kind, params, views.html(page))[0]


@given(
    _ct_phrase,
    st.sampled_from(["", "   ", "<p></p><br>", "<img src='a.png' alt='alpha beta gamma'>"]),
    _ct_phrase,
)
def test_a_page_with_no_visible_text_passes_every_absent_claim(claim, page, reading):
    """A page that passes `page_near_empty` at 0 passes every `absent` claim, whatever the text; the
    converse does not hold.
    Why it matters for a score: nothing written is nothing wrong written (README, "Empty output")."""
    near = _ct_mk("page_near_empty", {"max": {"value": 0}}, {})
    assert _ct_ok("page_near_empty", near, page)
    text = f"{reading} {claim} unusual reading"
    assert _ct_ok("present", _ct_mk("absent", {"content": _ct_tx(text, 0)}), page)
    assert not _ct_ok("present", _ct_mk("absent", {"content": _ct_tx(text, 0)}), f"<p>{text}</p>")


@given(_ct_phrase, st.integers(0, 2))
def test_a_repeat_of_one_is_a_present_that_finds_one_copy(claim, copies):
    """`repeat(c, 1)` passes exactly when `present(c)` passes and the copy is the only one.
    Why it matters for a score: the two types read a claim alike; a count adds the uniqueness."""
    page = "".join(f"<p>Line {i}: {claim}</p>" for i in range(copies))
    found = _ct_ok("present", _ct_mk("present", {"content": _ct_tx(claim)}), page)
    once = _ct_ok("repeat", _ct_mk("repeat", {"content": _ct_tx(claim), "count": {"value": 1}}), page)
    assert once == (copies == 1) and (not once or found)


@given(_ct_phrase)
def test_leaving_text_out_costs_the_negative_text_tests_nothing(claim):
    """`no_excess_repeats(c)` and `no_invented_text(c)` can pass where `present(c)` fails: text left
    out is free to them.
    Why it matters for a score: they ask what the page does not hold, not what it does."""
    text = claim + " " + claim.upper() + " and some further words for the page"
    nxr = _ct_mk("no_excess_repeats", {"content": _ct_tx(text), "min_run": 16})
    assert _ct_ok("no_excess_repeats", nxr, "")
    assert not _ct_ok("present", _ct_mk("present", {"content": _ct_tx(claim)}), "")
    nit = _ct_mk(
        "no_invented_text", {"content": _ct_tx(text), "extra": [], "run": 40, "min_span": 10, "edit_rate": 10}
    )
    assert _ct_ok("no_invented_text", nit, "")  # nothing written is nothing invented
    assert _ct_ok("no_invented_text", nit, f"<p>{text}</p>") and not _ct_ok(
        "present", _ct_mk("present", {"content": _ct_tx("zzqq " + claim)}), f"<p>{text}</p>"
    )


@given(_ct_phrase, st.integers(0, 2))
def test_a_table_cell_and_max_tables_of_zero_cannot_both_pass(cell, tables):
    """A `table_cell` test and `max_tables` 0 never both pass one page: a cell needs a table.
    Why it matters for a score: the two types disagree about tables by construction."""
    page = "<p>x</p>" + f"<table><tr><th>Name</th></tr><tr><td>{cell}</td></tr></table>" * tables
    tc = _ct_mk("table_cell", {"cell": _ct_tx(cell), "headings": [_ct_tx("Name")]})
    mt = _ct_mk("max_tables", {"max": {"value": 0}})
    assert not (_ct_ok("table_cell", tc, page) and _ct_ok("max_tables", mt, page))


@given(_ct_phrase, _ct_other.filter(lambda x: True))
def test_a_heading_or_list_test_that_passes_finds_its_texts_as_present(a, b):
    """`heading_levels(H)` passing implies `present(h)` for each heading text, and
    `list_markers(items)` passing implies `present(item)` for each item.
    Why it matters for a score: the structure tests read the same text the text tests read."""
    if a == b:
        return
    page = f"<h1>{a}</h1><h2>{b}</h2><ol><li>{a} one</li><li>{b} two</li></ol>"
    hl = _ct_mk("heading_levels", {"headings": [_ct_tx(a), _ct_tx(b)]}, {"depths": [0, 1]})
    if _ct_ok("heading_levels", hl, page):
        for h in (a, b):
            with witness_check(locals()):
                assert _ct_ok("present", _ct_mk("present", {"content": _ct_tx(h)}), page)
    lm = _ct_mk("list_markers", {"items": [_ct_tx(a + " one"), _ct_tx(b + " two")]})
    if _ct_ok("list_markers", lm, page):
        for h in (a + " one", b + " two"):
            with witness_check(locals()):
                assert _ct_ok("present", _ct_mk("present", {"content": _ct_tx(h)}), page)


@given(_ct_phrase, st.booleans())
def test_a_blank_field_that_passes_has_its_label_present(label, filled):
    """`blank_field(label)` passing implies `present(label)` passes.
    Why it matters for a score: a field is found by its label first."""
    page = f"<p>{label}: {'filled value' if filled else ''}</p>"
    bf = _ct_mk("blank_field", {"label": _ct_tx(label)})
    if _ct_ok("present", bf, page):
        assert _ct_ok("present", _ct_mk("present", {"content": _ct_tx(label)}), page)






# ------------------------------------------------------------------------------------ either-reading


def _er_parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _er_a(s):
    return {"text": s, "max_diffs": 0}


def _er_run(kind, args, html, settings=None):
    return runners.run(kind, _er_parse(kind, args, settings), views.html(html))[0]


# the positive test types: (gold reading, the page's inner html) -> verdict
def present(r, inner):
    return _er_run("present", {"content": _er_a(r)}, f"<p>{inner}</p>")


def order(r, inner):
    return _er_run("order", {"before": _er_a("Start"), "after": _er_a(r)}, f"<p>Start</p><p>{inner}</p>")


def _er_repeat(r, inner):
    return _er_run(
        "present", {"content": _er_a(r)}, f"<p>{inner}</p><p>{inner}</p>"
    )  # the claim "at least once" (repeat >= 1) is present


def table_cell(r, inner):
    return _er_run("table_cell", {"cell": _er_a(r)}, f"<table><tr><td>{inner}</td></tr></table>")


def heading(r, inner):
    return _er_run(
        "heading_levels",
        {"headings": [_er_a(r), _er_a("Next heading")]},
        f"<h1>{inner}</h1><h2>Next heading</h2>",
        {"depths": [0, 1]},
    )


def list_item(r, inner):
    return _er_run(
        "list_markers",
        {"items": [_er_a(r), _er_a("second item")]},
        f"<ol><li>{inner}</li><li>second item</li></ol>",
    )


_ER_TYPES = {
    "present": present,
    "order": order,
    "repeat": _er_repeat,
    "table_cell": table_cell,
    "heading": heading,
    "list": list_item,
}


def struck(n):
    """A struck run of n characters (n // 6 + 1 words) in 4 spellings, glued or spaced: readings
    with and without it."""
    run_ = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    out = []
    for tag in (
        "<s>{}</s>",
        "<del>{}</del>",
        "<strike>{}</strike>",
        '<span style="text-decoration: line-through">{}</span>',
    ):
        out.append(
            (
                f"Smith {tag.format(run_)} and Jones",
                ["Smith and Jones", f"Smith {run_} and Jones"],
                ["Smith and Jonas"],
            )
        )
        out.append(
            (f"Smith{tag.format(run_)} and Jones", ["Smith and Jones"], ["Smith and Jonas"])
        )  # glued to the word
        out.append((f"Smith and Jones{tag.format(run_)}", ["Smith and Jones"], ["Smith and Jonas"]))
    return out


def comb(n):
    """A comb of n+2 boxes (digits, three or more: a pair is two numbers, no comb): joined and as written."""
    boxes = [str((3 * k + 4) % 10) for k in range(n + 2)]
    joined, spaced = "".join(boxes), " ".join(boxes)
    wrong = list(boxes)
    wrong[0] = "9" if boxes[0] != "9" else "5"
    return [
        (f"N° {sep.join(boxes)}", [f"N° {joined}", f"N° {spaced}"], [f"N° {' '.join(wrong)}"])
        for sep in (" ", "|", " | ")
    ]


def raised(n):
    """A raised run of n digits after a host word: read as a mark (the host alone) and as text
    (the host with its digits)."""
    digits = "".join(str((7 * k + 3) % 10) for k in range(n))
    glyphs = digits.translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return [
        (
            f"Smith{form(digits, glyphs)} and Jones",
            ["Smith and Jones", f"Smith{digits} and Jones"],
            ["Smyth and Jones"],
        )
        for form in (lambda d, g: f"<sup>{d}</sup>", lambda d, g: g)
    ] + [
        (
            f"Smith [{digits}] and Jones",
            ["Smith and Jones", f"Smith [{digits}] and Jones"],
            ["Smyth and Jones"],
        )
    ]


_ER_FEATURES = {"struck": struck, "comb": comb, "raised": raised}
_ER_LENGTHS = [1, 2, 3, 4, 5, 8, 12, 13, 20, 21, 30, 45]
# (feature, type) -> why a type does not read a feature as `present` does
_ER_EXCEPT: dict[tuple[str, str], str] = {}


def blank_field_struck(n):
    """A struck entry (n characters) in a blank field, in a paragraph, a table cell and a list
    item, and the value written beside it."""
    entry = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    label = "Date of birth:"
    blank = lambda page: _er_run("blank_field", {"label": _er_a(label)}, page)
    bad = []
    for tag in ("<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"):
        struck_ = tag.format(entry)
        for page in (
            f"<p>{label} {struck_}</p>",
            f"<table><tr><td>{label}</td><td>{struck_}</td></tr></table>",
            f"<ul><li>{label} {struck_}</li></ul>",
        ):
            if not blank(page):
                bad.append(("must pass", n, page))
        if blank(f"<p>{label} {struck_} 01/02/1990</p>"):
            bad.append(("must fail", n, "value beside the struck entry"))
    return bad


def format_struck(n):
    """`format` (a bold span followed by a context): a struck run inside the span, before it and after it."""
    entry = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    bad = []
    for tag in ("<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"):
        t = tag.format(entry)
        for shown in (
            f"<b>Sm{t}ith</b> and Jones",
            f"{t}<b>Smith</b> and Jones",
            f"<b>Smith</b>{t} and Jones",
        ):
            if not _er_run(
                "format",
                {"span": _er_a("Smith"), "after": _er_a("and Jones"), "marks": {"value": {"bold": True}}},
                f"<p>{shown}</p>",
            ):
                bad.append(("must pass", n, shown))
    return bad


@settings(deadline=None)
@given(
    feature=st.sampled_from(["struck", "comb", "raised"]),
    kind=st.sampled_from([*_ER_TYPES, "blank_field", "format"]),
)
@example(feature="struck", kind="present")
@example(feature="struck", kind="order")
@example(feature="struck", kind="repeat")
@example(feature="struck", kind="table_cell")
@example(feature="struck", kind="heading")
@example(feature="struck", kind="list")
@example(feature="comb", kind="present")
@example(feature="comb", kind="order")
@example(feature="comb", kind="repeat")
@example(feature="comb", kind="table_cell")
@example(feature="comb", kind="heading")
@example(feature="comb", kind="list")
@example(feature="raised", kind="present")
@example(feature="raised", kind="order")
@example(feature="raised", kind="repeat")
@example(feature="raised", kind="table_cell")
@example(feature="raised", kind="heading")
@example(feature="raised", kind="list")
@example(feature="struck", kind="blank_field")
@example(feature="struck", kind="format")
def test_a_positive_claim_passes_on_either_reading_at_any_length(feature, kind):
    """A feature a page may or may not print (a struck run, a comb of boxes, a raised or bracketed
    footnote mark) gives the page two readings, as printed and with the feature out; a positive
    claim (`present`, `order`, `verbatim`, `repeat`, `table_cell`, `heading_levels`, `list_markers`,
    a `blank_field` beside a struck entry, and `format` around one) passes on either, at every
    length of the feature; a changed value fails.
    Why it matters for a score: a limit on the feature's length is a cliff (a run of 20
    characters read, one of 21 not); the law is one: both readings are read and a claim passes on
    either."""
    bad = []
    if kind in ("blank_field", "format"):
        for n in _ER_LENGTHS:
            bad += (blank_field_struck if kind == "blank_field" else format_struck)(n)
        assert not bad, (feature, kind, len(bad), bad[:3])
        return
    check = _ER_TYPES[kind]
    for n in _ER_LENGTHS:
        for inner, ok_list, fails in _ER_FEATURES[feature](n):
            for r in ok_list:
                if not check(r, inner):
                    bad.append(("must pass", n, r, inner))
            for r in fails:
                if check(r, inner):
                    bad.append(("must fail", n, r, inner))
    assert not bad, (feature, kind, len(bad), bad[:3])


# ------------------------------------------------------------------------------------ registry generators


# name -> (gold, page, whether `present` finds the gold in the page). A negative witness (False) is
# a rule that keeps two spellings
# apart. Each witness is one pair the op or rule decides.
_GEN_OPS = {
    "nfc": ("café", "café", True),
    "primes": ("x′ y", "x' y", True),
    "nfkc": ("ﬁnal due", "final due", True),
    "wingdings": ("☐ yes", " yes", True),
    "sara_am": ("น้ำ", "น้ํา", True),
    "chillu": ("മൺ വൻ", "മണ്‍ വന്‍", True),
    "arabic_joining": ("كيف كتاب", "کیف کتاب", True),
    "invisible": ("Total due", "Tot​al due", True),
    "boxes": ("☐ yes", "[ ] yes", True),
    "leaders": ("Total .... 5", "Total 5", True),
    "typography": ("a–b c", "a-b c", True),
    "ellipsis_cjk": ("wait…  now", "wait...  now", True),
    "aliases": ("a≦b c", "a≤b c", True),
    "whitespace": ("a  b", "a b", True),
    "nfkc_again": ("㎏ due", "kg due", True),
}
RULE_WITNESSES = {
    "sup_exponent": ("10² m", "10<sup>2</sup> m", True),
    "leading_dot": (".5 kg", "0.5 kg", False),
    "math_spans": ("x² y", "$x^2$ y", True),
    "qty_spaced_suffix": ("4.8 kg", "4.8\u00a0kg", True),  # a glued and a spaced unit are never alike
    "dash_signs": ("-5 kg", "−5 kg", True),
    "unit_after_number": ("2100 万", "2100\u00a0万", True),
    "wrap_flat": ("Introduction here", "Introduc-<br>tion here", True),
    "mark_space": ("word next", "word<sup>1</sup> next", True),
    "bullet_free": ("item one", "• item one", True),
    "separator_dash": ("1 - 2 kg", "1 – 2 kg", True),
    "space_charged": ("Total Due", "TotalDue", False),
    "window_edges": ("cat", "cats", False),
    "comb_runs": ("185 now", "1 8 5 now", True),
    "quantity_spec": ("1,000 kg", "1000 kg", False),
    "fullwidth_marks": (
        "12。34 kg",
        "12.34 kg",
        False,
    ),  # an ideographic full stop between two digits is its own mark, never the decimal point
    "caret_exponent": ("10² m", "10^2 m", True),
    "qty_suffix_across_sup": ("M-1s-1 rate", "M<sup>-1</sup>s<sup>-1</sup> rate", True),
    "visibility": ("x here", "x <span hidden>y</span>here", True),
    "alt_text_out": ("y here", '<img alt="y"> here', False),  # an image's alt text is no page text
    "tokens": ("don't stop", "don't  stop", True),
    "text_fold": ("“hi” there", '"hi" there', True),
    "stray_lt": ("1 < 2 here", "1 &lt; 2 here", True),
    "math_across_markup": ("x2 here", "$x$<sup>2</sup> here", True),
    "unit_exponent_dash": ("kg-1 rate", "kg<sup>-1</sup> rate", True),
}
# structure: a window does not cross a row or a cell (read by `present` alone: the table is the page)
STRUCTURE = {
    "row_windows": ("a b", "<table><tr><td>a</td></tr><tr><td>b</td></tr></table>", False),
    "cell_windows": ("a b", "a <table><tr><td>b</td></tr></table>", False),
}
# rules that are mappings of the reader's own tokens, with no gold/page spelling to witness on their
# own (the other witnesses use them)
# types that do not read the pair as `present` does, with why: (witness, type) -> reason
_GEN_EXCEPT = {
    (
        "space_charged",
        "table_cell",
    ): "BY DESIGN: locators (section, headings, neighbours) only anchor which cell is graded and "
    "are read blanks-free; the cell's own text keeps its blanks (docs/scoring/table_cell.md rows "
    "cell-locator-digit-letter (I), cell-pivot-blank (P); v1.10.0 notes line 73; table_cells.py "
    "_chain_cell_cached)",
    (
        "caret_exponent",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads 10^2 apart from 10², unlike present",
    (
        "math_across_markup",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads a raised run apart from present",
    ("unit_exponent_dash", "blank_field"): "OPEN: as qty_suffix_across_sup",
    (
        "qty_suffix_across_sup",
        "blank_field",
    ): "OPEN: a blank_field label in a cell reads a unit exponent in <sup> apart from present",
}
_GEN_ALL = {
    **{f"op:{k}": v for k, v in _GEN_OPS.items()},
    **{f"rule:{k}": v for k, v in RULE_WITNESSES.items()},
}


def _gen_parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def _gen_present(gold: str, page: str) -> bool:
    return runners.run(
        "present",
        _gen_parse("present", {"content": {"text": gold, "max_diffs": 0}}),
        views.html(f"<p>{page}</p>" if "<table" not in page else page),
    )[0]




@pytest.mark.parametrize(
    "key", sorted(k for k, (g, p, f) in _GEN_ALL.items() if not any(c in p for c in "<$&"))
)
def test_a_witness_written_as_text_reads_the_same_with_gold_and_page_swapped(key):
    """A witness pair written as plain text gives the same verdict with the gold and the page
    swapped, bar the rules whose relation is directed by design (listed with the reason).
    Why it matters for a score: the paper's claim is directed (a mark only the page carries is
    free); the generator shows which rules are one-way instead of leaving 95% of the fold rows
    one-sided."""
    gold, page, found = _GEN_ALL[key]
    assert _gen_present(page, gold) is found or key.split(":")[1] in ONE_WAY, key


def test_a_window_does_not_cross_a_row_or_a_cell():
    """`present` does not find the gold `a b` across two table rows, or from text into a cell
    (`row_windows`, `cell_windows`).
    Why it matters for a score: the structure rules are witnessed in the generator as the
    spelling rules are."""
    for name, (gold, page, found) in STRUCTURE.items():
        with witness_check(locals()):
            assert _gen_present(gold, page) is found, name


# the rules where the claim relation is directed by design: a mark only the page carries is free, so
# the swap fails
# D12: a bullet on the page is free; a claim's bullet the page lacks costs 1 edit
ONE_WAY: set[str] = {"bullet_free"}


def live_markers() -> set[str]:
    """The reading markers covered by `MARKERS` and `NOT_READING`."""
    return set(MARKERS) | set(NOT_READING)


# Reading markers (accepted by `_rules`, not reader rules): modes the chain asks the reader for, each
# changing how a page or a gold is read.
# marker -> ("direct", html: the reader's tokens differ with and without it) or ("via", witness key:
# the rule/op witness whose run
# through the 7 types exercises it, with why). A marker judged not a reading is listed in
# NOT_READING with the reason.
MARKERS = {
    "in_cell": (
        "via",
        "rule:separator_dash",
        "set by the chain when a claim reads a table cell: every witness runs through "
        "the blank_field-in-cell "
        "and table_cell types",
    ),
    "spaced_separators": (
        "via",
        "rule:comb_runs",
        "the chain reads a gold also with its separators spaced (a comb): the comb_runs witness",
    ),
    "slash_bounds": (
        "via",
        "rule:window_edges",
        "a context flag of the chain's window search (a slash is a word edge): the window_edges witness",
    ),
    "math_fold": (
        "via",
        "rule:math_spans",
        "the literal reading of a page beside the paired one (math): the math_spans and math_across_markup "
        "witnesses",
    ),
    "math_blanks": ("via", "rule:math_across_markup", "as math_fold, with the math spans blanked"),
    "bare_math_lines": (
        "via",
        "rule:math_spans",
        "a line of LaTeX with no prose word is a math span of its own (the page's bare-line reading): the "
        "math_spans witness",
    ),
    "math_render": (
        "via",
        "rule:math_spans",
        "the base reading of a page or claim with math: each span the pairing took is the tokens of its "
        "rendering: the math_spans and math_across_markup witnesses",
    ),
    "marks_any": ("direct", "<p>Smith<sup>abcd</sup> and Jones</p>"),
    "pm_operator": ("direct", "<p>dose x \u00b15 mg</p>"),
    "image_marks": ("direct", "<p>a <img> b</p>"),
    "math_reading": (
        "via",
        "rule:math_spans",
        "the fold of a gold inside a math span does not start a leader: math_spans",
    ),
}
NOT_READING: dict[str, str] = {
    "struck_gone": (
        "a mode of the chain's cell stream, not of the reader's tokens: the struck runs' cells are left out "
        "(the witnesses are tests/scorers/test_blank_after.py and tests/chain/test_struck_optional.py)"
    ),
}


def test_the_generators_cover_every_fold_op_and_every_reader_rule():
    """A fold op or reader rule with no witness fails here: a new one is covered by adding its pair,
    never skipped.
    Why it matters for a score: the coverage of the reader's rules is a property of the registry,
    not of whoever remembers to write a row."""
    assert {o.name for o in FOLD} <= set(_GEN_OPS), {o.name for o in FOLD} - set(_GEN_OPS)
    assert set(_GEN_OPS) <= {o.name for o in FOLD}, "a witness for an op that is gone"
    markers = live_markers()
    assert markers - set(MARKERS) - set(NOT_READING) == set(), (
        f"markers with no witness and no reason: {sorted(markers - set(MARKERS) - set(NOT_READING))}"
    )
    assert set(MARKERS) | set(NOT_READING) <= markers, "a marker that is gone"
    for name, (how, *rest) in MARKERS.items():
        if how != "direct":
            with witness_check(locals()):
                assert rest[0] in _GEN_ALL, (name, rest[0])


# ------------------------------------------------------------------------------------ identity and container


# (string, type) -> why the identity fails today
_IC_KNOWN: dict[tuple[str, str], str] = {}


@pytest.mark.parametrize("family,s", SWEEP_STRINGS)
def test_a_page_that_prints_exactly_the_gold_passes_every_text_type(family, s):
    """A page whose text is exactly the gold string passes the gold test, in every test type that
    reads text, for every string of the sweep corpus: the identity law (the reader never fails a
    page that prints what the gold says).
    Why it matters for a score: a page that is the answer must score as the answer; a scorer that
    fails identical text fails every faithful system on that string."""
    res = evaluate_all_types(s, s)
    failing = {k: v[1][:100] for k, v in res.items() if v[0] is False and (s, k) not in _IC_KNOWN}
    assert not failing, (s, failing)


_IC_CONTAINERS = {
    "p": "<p>{}</p>",
    "td": "<table><tr><td>{}</td></tr></table>",
    "li": "<ul><li>{}</li></ul>",
    "h2": "<h2>{}</h2>",
    "figcaption": "<figure><figcaption>{}</figcaption></figure>",
    # nested containers: a table in a cell, a list in a cell, a list in a list, a table in a list item
    "td>table": "<table><tr><td><table><tr><td>{}</td></tr></table></td></tr></table>",
    "td>li": "<table><tr><td><ul><li>{}</li></ul></td></tr></table>",
    "li>li": "<ul><li><ul><li>{}</li></ul></li></ul>",
    "li>table": "<ul><li><table><tr><td>{}</td></tr></table></li></ul>",
}


ALL__IC_PAIRS = [(a, b) for (_, a), (_, b) in zip(SWEEP_STRINGS[::2], SWEEP_STRINGS[1::2], strict=False)] + [
    (b, a) for (_, a), (_, b) in zip(SWEEP_STRINGS[::2], SWEEP_STRINGS[1::2], strict=False)
]
# a value on a `<br>` line above the label: the field is not blank in a paragraph, and must not be in a cell
ALL__IC_PAIRS += [("Name", "Vu<br>Name"), ("Name", "Vu <br> Name")]
_IC_PAIRS = ALL__IC_PAIRS


def _ic_families(gold: str, out: str) -> dict[str, dict[str, bool | None]]:
    """family -> {container: verdict}: where the text sits changes nothing (a claim in a
    paragraph, a cell, a list item, a caption)."""
    fam: dict[str, dict[str, bool | None]] = {}
    for name, wrap in _IC_CONTAINERS.items():
        page = wrap.format(out)
        fam.setdefault("present", {})[name] = _run("present", {"content": _arg(gold)}, page)[0]
        fam.setdefault("present_exact", {})[name] = _run(
            "present", {"content": _arg(gold, exact_case=True)}, page
        )[0]
        fam.setdefault("order", {})[name] = _run(
            "order", {"before": _arg(gold), "after": _arg("ZZAFTER")}, page + "<p>ZZAFTER</p>"
        )[0]
        fam.setdefault("repeat", {})[name] = _run(
            "repeat", {"content": _arg(gold), "count": {"value": 1}}, page
        )[0]
    # a blank field: the label (and its colon) in a paragraph, a cell beside an empty cell, a list
    # item, a heading
    for name, page in {
        "p": f"<p>{out} :</p>",
        "td": f"<table><tr><td>{out} :</td><td></td></tr></table>",
        "li": f"<ul><li>{out} :</li></ul>",
        "h2": f"<h2>{out} :</h2>",
    }.items():
        fam.setdefault("blank_field", {})[name] = _run(
            "blank_field", {"label": _arg(gold + " :")}, page
        )[0]
    # a table cell: the text as the cell and as each locator, in a td or a th
    for role in (
        "left",
        "right",
        "up",
        "down",
        "section",
        "top_heading",
        "left_heading",
        "right_heading",
        "headings",
    ):
        for name, tag in {"td": "td", "th": "th"}.items():
            arg = [_arg(gold)] if role == "headings" else _arg(gold)
            if role in ("left", "left_heading"):
                page = f"<table><tr><{tag}>{out}</{tag}><td>999</td></tr></table>"
            elif role in ("right", "right_heading"):
                page = f"<table><tr><td>999</td><{tag}>{out}</{tag}></tr></table>"
            elif role in ("up", "top_heading", "headings"):
                page = f"<table><tr><{tag}>{out}</{tag}></tr><tr><td>999</td></tr></table>"
            elif role == "down":
                page = f"<table><tr><td>999</td></tr><tr><{tag}>{out}</{tag}></tr></table>"
            else:
                page = (
                    f"<table><tr><{tag} colspan=2>{out}</{tag}></tr><tr><td>999</td><td>2</td></tr></table>"
                )
            fam.setdefault(f"table_cell:{role}", {})[name] = _run(
                "table_cell", {"cell": _arg("999"), role: arg}, page
            )[0]
    for name, tag in {"td": "td", "th": "th"}.items():
        fam.setdefault("table_cell:cell", {})[name] = _run(
            "table_cell",
            {"cell": _arg(gold), "left": _arg("RowLabel")},
            f"<table><tr><td>RowLabel</td><{tag}>{out}</{tag}></tr></table>",
        )[0]
    # a list: the item in an ordered list and written with its number
    fam["list_markers"] = {
        "ol": _run(
            "list_markers",
            {"items": [_arg(gold), _arg("second item")]},
            f"<ol><li>{out}</li><li>second item</li></ol>",
        )[0],
        "written": _run(
            "list_markers",
            {"items": [_arg(gold), _arg("second item")]},
            f"<p>1. {out}</p><p>2. second item</p>",
        )[0],
    }
    # a heading, at depth 0 and as the second level of two
    fam["heading_levels"] = {
        "h1": _run(
            "heading_levels",
            {"headings": [_arg(gold), _arg("Second heading")]},
            f"<h1>{out}</h1><h2>Second heading</h2>",
            {"depths": [0, 1]},
        )[0],
        "p": _run(
            "heading_levels",
            {"headings": [_arg(gold), _arg("Second heading")]},
            f"<h2>{out}</h2><h3>Second heading</h3>",
            {"depths": [0, 1]},
        )[0],
    }
    # format: a bold span in a paragraph, a cell, a list item
    for name, wrap in {
        "p": "<p>alpha <b>{}</b> omega</p>",
        "td": "<table><tr><td>alpha <b>{}</b> omega</td></tr></table>",
        "li": "<ul><li>alpha <b>{}</b> omega</li></ul>",
    }.items():
        fam.setdefault("format", {})[name] = _run(
            "format",
            {"before": _arg("alpha "), "span": _arg(gold), "after": _arg(" omega")},
            wrap.format(out),
            {"marks": ["bold"]},
        )[0]
    return fam


@pytest.mark.parametrize("gold, page", _IC_PAIRS, ids=[f"pair{i}" for i in range(len(_IC_PAIRS))])
def test_a_claims_verdict_does_not_depend_on_the_element_that_holds_the_text(gold, page):
    """For the same gold and page text, `present`, `present` with exact_case, `order`, `repeat`,
    `verbatim`, a `blank_field` label, a `table_cell` (cell and each locator), `list_markers`,
    `heading_levels` and `format` give the same verdict whether the text sits in a paragraph, a
    table cell (td or th), a list item, a heading or a figure caption, or an ordered list item
    against a written number, or in a table or list nested in a cell or a list item: the container
    law.
    Why it matters for a score: where the model puts the text is a layout choice, not a reading of it.
    Scope: the law is about the container of ONE run of text. A block boundary inside a word is a
    break by design (`ab` is not found in `<ul><li>a</li></ul>b`: a list item and the text after
    it are two blocks, so a word never spans them); the pairs here never split a word across
    containers."""
    split = {}
    for fam, per in _ic_families(gold, page).items():
        seen = {v for v in per.values() if v is not None}
        if len(seen) > 1:
            split[fam] = per
    assert not split, (gold, page, split)


def test_a_word_is_not_found_across_a_block_boundary():
    """The scope of the container law, pinned: `ab` is not found in `<ul><li>a</li></ul>b` or
    in `<p>a</p><p>b</p>`, because a list item, a paragraph and a cell are blocks and a word never
    spans two of them; the same text inside one block is found.
    Why it matters for a score: a block break is a real break in the text, so it is outside the
    container law by design."""
    page = lambda html: _run("present", {"content": _arg("ab")}, html)[0]
    assert (
        not page("<ul><li>a</li></ul>b")
        and not page("<p>a</p><p>b</p>")
        and not page("<table><tr><td>a</td><td>b</td></tr></table>")
    )
    assert page("<p>ab</p>") and page("<ul><li>ab</li></ul>")


# ------------------------------------------------------------------------------------ level monotonicity


_NEST_PAIRS = [(a, b) for (_, a), (_, b) in zip(SWEEP_STRINGS[::2], SWEEP_STRINGS[1::2], strict=False)]
_NEST_PAIRS = _NEST_PAIRS + [(b, a) for a, b in _NEST_PAIRS]
# marks after a case fraction: the corpus has none
_NEST_EXTRA = [
    ("add 1/4 cup", "add ¼<sup>1</sup> cup"),
    ("¼ cup", "¼[1] cup"),
    ("add 1/2 cup", "add ½<sup>2</sup> cup"),
    ("add ¹/₄ cup", "add ¹/₄<sup>a</sup> cup"),
    ("add 3/4 cup", "add ¾<sup>abcd</sup> cup"),
    ("add 1/4 cup", "add 1/4<sup>1</sup> cup"),
    ("a 1/4 b", "a 1/4 [1] b"),
    ("1/4", "1/4<sup>1</sup>"),
]
_NEST_PAIRS = _NEST_PAIRS + _NEST_EXTRA


def nested(gold: str, out: str) -> dict[str, tuple[bool, bool]]:
    """harness -> (verdict with exact_case, verdict without) for the harnesses that pass with
    exact_case and give a verdict both ways."""
    sweep_types.EXACT = True
    try:
        exact = sweep_types.evaluate_all_types(gold, out)
    finally:
        sweep_types.EXACT = False
    plain = sweep_types.evaluate_all_types(gold, out)
    return {
        k: (exact[k][0], plain[k][0])
        for k in exact
        if k in plain and exact[k][0] is True and plain[k][0] is not None
    }


@pytest.mark.parametrize("gold,out", _NEST_PAIRS)
def test_a_claim_that_passes_at_cased_passes_at_words(gold, out):
    """A claim that passes with `exact_case` (the Cased point: case kept) also passes without it
    (the Words point), whatever the test type: the chain nests, Cased is a stricter reading of Words
    and never a different one.
    Why it matters for a score: a stricter claim cannot pass where the looser one fails, or the
    case rule would reorder pages instead of ranking them."""
    broken = {k: v for k, v in nested(gold, out).items() if v[1] is False}
    assert not broken, (gold, out, broken)


# ------------------------------------------------------------------------------------ container matrix


_SCORER = UnitTests()


def _mc_score(
    test_type: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None
) -> bool:
    """Run one test through the real entry point: UnitTests.score -> compare.score -> runners.run."""
    doc = {
        "tests": [
            {
                "id": "m_cont",
                "test_type": test_type,
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                **schema_form.placed(test_type, args, settings),
            }
        ],
    }
    parsed = _tests.parse("cont_page", doc)
    result = _SCORER.score({"html": page}, parsed)
    assert result.result["scorer_errors"] == 0, result.details
    return result.details[0]["result"] == "pass"


_MC_CONTAINERS = ("p", "td", "li", "h1", "h2", "h3", "sub", "sup", "figcaption", "blockquote", "markdown")


def _mc_wrap_one(container: str, body_html: str, body_md: str | None = None) -> str:
    """Place a single text fragment inside `container`."""
    if container == "p":
        return f"<p>{body_html}</p>"
    if container == "td":
        return f"<table><tr><td>{body_html}</td></tr></table>"
    if container == "li":
        return f"<ul><li>{body_html}</li></ul>"
    if container in ("h1", "h2", "h3"):
        return f"<{container}>{body_html}</{container}>"
    if container in ("sub", "sup"):
        return f"<p><{container}>{body_html}</{container}></p>"
    if container == "figcaption":
        return f"<figure><figcaption>{body_html}</figcaption></figure>"
    if container == "blockquote":
        return f"<blockquote><p>{body_html}</p></blockquote>"
    if container == "markdown":
        return markdown.to_html(body_html if body_md is None else body_md)
    raise ValueError(container)


def _mc_wrap_two(container: str, first: str, second: str) -> str:
    """Place two separate blocks inside `container` (for blank_field label+stop and list_markers lines)."""
    if container == "p":
        return f"<p>{first}</p><p>{second}</p>"
    if container == "td":
        return f"<table><tr><td>{first}</td><td>{second}</td></tr></table>"
    if container == "li":
        return f"<ul><li>{first}</li><li>{second}</li></ul>"
    if container in ("h1", "h2", "h3"):
        return f"<{container}>{first}</{container}><{container}>{second}</{container}>"
    if container in ("sub", "sup"):
        return f"<p><{container}>{first}</{container}></p><p><{container}>{second}</{container}></p>"
    if container == "figcaption":
        return (
            f"<figure><figcaption>{first}</figcaption></figure><figure><figcaption>{second}</figcaption>"
            f"</figure>"
        )
    if container == "blockquote":
        return f"<blockquote><p>{first}</p></blockquote><blockquote><p>{second}</p></blockquote>"
    if container == "markdown":
        return markdown.to_html(f"{first}\n\n{second}")
    raise ValueError(container)


# --------------------------------------------------------------------------- container-free text types

# Each entry: (label, test_type, args, settings, mode, pass_body, pass_md, fail_body, fail_md)
# mode == "one" uses _mc_wrap_one; mode == "two" uses _mc_wrap_two((first, second)).
_MC_CONTAINER_FREE_SPECS: list[tuple[str, str, dict[str, Any], dict[str, Any], str, Any, Any, Any, Any]] = [
    (
        "present_text",
        "present",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0}},
        {},
        "one",
        "REVENUE 1,240",
        None,
        "Revenue 1,241",
        None,
    ),
    (
        "present_number",
        "present",
        {"content": {"number": "1,240.50"}},
        {},
        "one",
        "1,240.50",
        None,
        "1,240.51",
        None,
    ),
    (
        "present_cased",
        "present",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0, "exact_case": True}},
        {},
        "one",
        "Revenue 1,240",
        None,
        "REVENUE 1,240",
        None,
    ),
    (
        "order",
        "order",
        {"before": {"text": "Alpha", "max_diffs": 0}, "after": {"text": "Zebra", "max_diffs": 0}},
        {},
        "one",
        "Alpha then Zebra",
        None,
        "Zebra then Alpha",
        None,
    ),
    (
        "repeat",
        "repeat",
        {"content": {"text": "Revenue 1,240", "max_diffs": 0}, "count": {"value": 1}},
        {},
        "one",
        "Revenue 1,240",
        None,
        "Revenue 1,240 and Revenue 1,240",
        None,
    ),
    (
        "blank_field",
        "blank_field",
        {
            "label": {"text": "Date of birth:", "max_diffs": 0},
            "stops": [{"text": "Place of birth:", "max_diffs": 0}],
        },
        {},
        "two",
        ("Date of birth:", "Place of birth: Paris"),
        None,
        ("Date of birth: 1990", "Place of birth: Paris"),
        None,
    ),
    (
        "format",
        "format",
        {
            "before": {"text": "ctx", "max_diffs": 0},
            "span": {"text": "Revenue", "max_diffs": 0},
            "after": {"text": "fin", "max_diffs": 0},
            "marks": {"value": {"bold": True}},
        },
        {},
        "one",
        "ctx <b>Revenue</b> fin",
        "ctx **Revenue** fin",
        "ctx Revenue fin",
        "ctx Revenue fin",
    ),
]


@pytest.mark.parametrize("spec", _MC_CONTAINER_FREE_SPECS)
@pytest.mark.parametrize("container", _MC_CONTAINERS)
def test_text_reading_types_match_paragraph_verdict_in_every_container(spec, container):
    """For `present` (Text, Number, Cased), `order`, `repeat`, `verbatim`, `blank_field`, and
    `format`, placing
    the same passing or failing text inside `td`, `li`, `h1`..`h3`, `sub`, `sup`, `figcaption`,
    `blockquote`, or
    a markdown page gives the exact same verdict as `<p>`.
    Why it matters for a score: docs/scoring/reader.md#the-reader, docs/scoring/order.md#how-it-reads,
    docs/scoring/repeat.md#how-it-reads,
    docs/scoring/present-text.md#blank-fields-blank_field, and
    docs/scoring/format.md#what-a-mark-is ('Not marks: a heading or a table heading') require every visible
    container to
    read text uniformly with `<p>`."""
    label, test_type, args, settings, mode, pass_body, pass_md, fail_body, fail_md = spec
    if mode == "one":
        p_pass = _mc_wrap_one("p", pass_body)
        p_fail = _mc_wrap_one("p", fail_body)
        c_pass = _mc_wrap_one(container, pass_body, pass_md)
        c_fail = _mc_wrap_one(container, fail_body, fail_md)
    else:
        p_pass = _mc_wrap_two("p", *pass_body)
        p_fail = _mc_wrap_two("p", *fail_body)
        c_pass = _mc_wrap_two(container, *pass_body)
        c_fail = _mc_wrap_two(container, *fail_body)

    base_pass = _mc_score(test_type, args, p_pass, settings)
    base_fail = _mc_score(test_type, args, p_fail, settings)
    assert base_pass is True, f"{label} <p> pass case failed: {p_pass}"
    assert base_fail is False, f"{label} <p> fail case passed: {p_fail}"

    got_pass = _mc_score(test_type, args, c_pass, settings)
    got_fail = _mc_score(test_type, args, c_fail, settings)
    assert got_pass is base_pass, (
        f"{label} in {container} (pass case): got {got_pass}, expected {base_pass} (<p>); page={c_pass!r}"
    )
    assert got_fail is base_fail, (
        f"{label} in {container} (fail case): got {got_fail}, expected {base_fail} (<p>); page={c_fail!r}"
    )


# --------------------------------------------------------------------------- structure-aware text types


def _mc_structure_cases() -> list[tuple[str, str, dict[str, Any], dict[str, Any], str, bool, str]]:
    """Build (case_id, test_type, args, settings, page, expected, doc_cite) for table_cell,
    heading_levels, list_markers."""
    out: list[tuple[str, str, dict[str, Any], dict[str, Any], str, bool, str]] = []

    # 1. table_cell — docs/scoring/table_cell.md#how-it-reads ('reads tables from the markup')
    tc_args = {"cell": {"text": "Revenue 1,240", "max_diffs": 0}}
    tc_cite = "docs/scoring/table_cell.md#how-it-reads"
    for c in _MC_CONTAINERS:
        if c == "td":
            out.append(
                (
                    "table_cell:td:pass",
                    "table_cell",
                    tc_args,
                    {},
                    "<table><tr><td>Revenue 1,240</td></tr></table>",
                    True,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:td:fail",
                    "table_cell",
                    tc_args,
                    {},
                    "<table><tr><td>Revenue 1,241</td></tr></table>",
                    False,
                    tc_cite,
                )
            )
        elif c == "markdown":
            out.append(
                (
                    "table_cell:markdown_table:pass",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("| Col |\n|---|\n| Revenue 1,240 |"),
                    True,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:markdown_table:fail",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("| Col |\n|---|\n| Revenue 1,241 |"),
                    False,
                    tc_cite,
                )
            )
            out.append(
                (
                    "table_cell:markdown_para:disallowed",
                    "table_cell",
                    tc_args,
                    {},
                    markdown.to_html("Revenue 1,240"),
                    False,
                    tc_cite,
                )
            )
        else:
            # Non-table container must fail (table_cell.md#how-it-reads)
            out.append(
                (
                    f"table_cell:{c}:disallowed",
                    "table_cell",
                    tc_args,
                    {},
                    _mc_wrap_one(c, "Revenue 1,240"),
                    False,
                    tc_cite,
                )
            )
    # Inline sub/sup inside <td> still match
    for inline in ("sub", "sup"):
        out.append(
            (
                f"table_cell:td_{inline}:pass",
                "table_cell",
                tc_args,
                {},
                f"<table><tr><td><{inline}>Revenue 1,240</{inline}></td></tr></table>",
                True,
                tc_cite,
            )
        )

    # 2. heading_levels — docs/scoring/heading_levels.md#how-it-reads ('each <h1> to <h6>'; 'element that
    # is not a heading fails')
    hl_args = {"headings": [{"text": "Introduction", "max_diffs": 0}, {"text": "Methods", "max_diffs": 0}]}
    hl_set = {"depths": [0, 1]}
    hl_cite = "docs/scoring/heading_levels.md#how-it-reads"
    out.append(
        (
            "heading_levels:h1_h2:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1>Introduction</h1><h2>Methods</h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2:fail",
            "heading_levels",
            hl_args,
            hl_set,
            "<h2>Introduction</h2><h1>Methods</h1>",
            False,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h2_h3:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h2>Introduction</h2><h3>Methods</h3>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2_sub:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1><sub>Introduction</sub></h1><h2><sub>Methods</sub></h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:h1_h2_sup:pass",
            "heading_levels",
            hl_args,
            hl_set,
            "<h1><sup>Introduction</sup></h1><h2><sup>Methods</sup></h2>",
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:markdown_headings:pass",
            "heading_levels",
            hl_args,
            hl_set,
            markdown.to_html("# Introduction\n\n## Methods"),
            True,
            hl_cite,
        )
    )
    out.append(
        (
            "heading_levels:markdown_headings:fail",
            "heading_levels",
            hl_args,
            hl_set,
            markdown.to_html("## Introduction\n\n# Methods"),
            False,
            hl_cite,
        )
    )
    for c in ("p", "td", "li", "sub", "sup", "figcaption", "blockquote", "markdown"):
        out.append(
            (
                f"heading_levels:{c}:disallowed",
                "heading_levels",
                hl_args,
                hl_set,
                _mc_wrap_two(c, "Introduction", "Methods"),
                False,
                hl_cite,
            )
        )

    # 3. list_markers — docs/scoring/list_markers.md#how-it-reads ('<ol><li>' or written marker '1.' in any
    # container)
    lm_args = {"items": [{"text": "Wash sample", "max_diffs": 0}, {"text": "Dry sample", "max_diffs": 0}]}
    lm_cite = "docs/scoring/list_markers.md#how-it-reads"
    out.append(
        (
            "list_markers:ol:pass",
            "list_markers",
            lm_args,
            {},
            "<ol><li>Wash sample</li><li>Dry sample</li></ol>",
            True,
            lm_cite,
        )
    )
    for c in _MC_CONTAINERS:
        # Written markers `1.` / `2.` pass in every container (list_markers.md#how-it-reads)
        out.append(
            (
                f"list_markers:{c}:written_pass",
                "list_markers",
                lm_args,
                {},
                _mc_wrap_two(c, "1. Wash sample", "2. Dry sample"),
                True,
                lm_cite,
            )
        )
        # Unmarked lines fail in every non-<ol> container (list_markers.md#how-it-reads)
        out.append(
            (
                f"list_markers:{c}:unmarked_fail",
                "list_markers",
                lm_args,
                {},
                _mc_wrap_two(c, "Wash sample", "Dry sample"),
                False,
                lm_cite,
            )
        )

    return out


_MC_STRUCTURE_CASES = _mc_structure_cases()


@pytest.mark.parametrize("case", _MC_STRUCTURE_CASES)
def test_structure_types_obey_documented_container_laws(case):
    """`table_cell` passes only inside table markup (`<td>`, markdown pipe table, inline `<sub>`/`<sup>` in
    `<td>`) and fails in non-table containers (`docs/scoring/table_cell.md#how-it-reads`);
    `heading_levels` passes only
    on `<h1>`..`<h6>` (and markdown `#` headings, with inline `<sub>`/`<sup>`) and fails in non-heading
    containers (`docs/scoring/heading_levels.md#how-it-reads`); `list_markers` passes on `<ol><li>` or
    written markers
    (`1.`) in every container, and fails unmarked in every non-`<ol>` container
    (`docs/scoring/list_markers.md#how-it-reads`).
    Why it matters for a score: container-sensitive types must neither leak matches from plain prose nor drop
    valid matches inside inline/block wrappers that the docs allow."""
    case_id, test_type, args, settings, page, expected, doc_cite = case
    got = _mc_score(test_type, args, page, settings)
    assert got is expected, f"{case_id}: got {got}, expected {expected} ({doc_cite}); page={page!r}"


# ------------------------------------------------------------------------------------ padding matrix


_SCORER = UnitTests()

# Neutral filler vocabulary that never collides with any claim, anchor, stop, or marker in the domain.
_FILLER = (
    "velvet",
    "quartz",
    "timber",
    "harbor",
    "meadow",
    "pebble",
    "lantern",
    "compass",
    "glacier",
    "canyon",
    "orchard",
    "breeze",
    "summit",
    "marble",
    "cobalt",
    "cedar",
    "saffron",
    "copper",
    "willow",
    "granite",
    "jasper",
    "linen",
    "thistle",
    "walnut",
    "burlap",
    "clover",
    "fennel",
    "garnet",
    "indigo",
    "juniper",
)


def _prose(min_chars: int) -> str:
    """Build a single paragraph of neutral prose with at least `min_chars` text characters."""
    words: list[str] = []
    n = 0
    i = 0
    while n < min_chars:
        w = _FILLER[i % len(_FILLER)]
        words.append(w)
        n += len(w) + 1
        i += 1
    return f"<p>{' '.join(words)}.</p>"


# Sizes strictly below and strictly above chain.search._SLICE_MIN_CELLS (imported directly).
_MP_PAD_BELOW = _prose(max(60, _MP__SLICE_MIN_CELLS // 20))
_MP_PAD_ABOVE = _prose(_MP__SLICE_MIN_CELLS + 250)

_MP_WRAP_PARA = "<p>unrela-<br>ted</p>"
_MP_UNRELATED_TABLE = "<table><tr><th>Column</th></tr><tr><td>quartz</td></tr></table>"
_MP_UNRELATED_LIST = "<ul><li>meadow</li><li>pebble</li></ul>"


def _mp_score(
    test_type: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None
) -> bool:
    """Run one test through the real entry point: UnitTests.score -> compare.score -> runners.run."""
    doc = {
        "tests": [
            {
                "id": "m_pad",
                "test_type": test_type,
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                **schema_form.placed(test_type, args, settings),
            }
        ],
    }
    parsed = _tests.parse("pad_page", doc)
    result = _SCORER.score({"html": page}, parsed)
    assert result.result["scorer_errors"] == 0, result.details
    return result.details[0]["result"] == "pass"


def _esc(s: str) -> str:
    return _html.escape(s, quote=False)


# --------------------------------------------------------------------------- claim domain
# (label, gold, page_text, expected_at_words)
# Covers: Turkish İ/ı/I/i (chain.md#the-match-levels), case pairs, digits with separators, CJK, Arabic +
# Persian fold.
CORE_CLAIMS: list[tuple[str, str, str, bool]] = [
    ("tr_I_dotless_i", "ISTANBUL", "ıstanbul", True),
    ("tr_Idot_lower", "İSTANBUL", "i\u0307stanbul", True),
    ("tr_Idot_vs_I", "İSTANBUL", "ISTANBUL", False),
    ("case_pass", "Revenue", "REVENUE", True),
    ("case_fail", "Revenue", "Revemue", False),
    ("digits_pass", "1,240.50", "1,240.50", True),
    ("digits_fail", "1,240.50", "1,240.51", False),
    ("cjk_pass", "研究方法", "研究方法", True),
    ("cjk_fail", "研究方法", "研究结果", False),
    ("arabic_pass", "كيف", "کیف", True),
    ("arabic_fail", "النتائج", "المقدمة", False),
]

# Number claims (pass + fail, digits with separators).
NUMBER_CLAIMS: list[tuple[str, str, str, bool]] = [
    ("num_us_pass", "1,240.50", "1,240.50", True),
    ("num_us_fail", "1,240.50", "1,240.51", False),
    ("num_space_pass", "1 240", "1 240", True),
    ("num_space_fail", "1 240", "1240", False),
]

# Cased claims (Turkish, case pair, digits, CJK, Arabic: both pass and fail; each has a cased letter
# as the loader requires).
CASED_CLAIMS: list[tuple[str, str, str, bool]] = [
    ("tr_exact_pass", "İSTANBUL", "İSTANBUL", True),
    ("tr_exact_fail", "ISTANBUL", "ıstanbul", False),
    ("case_exact_pass", "Revenue", "Revenue", True),
    ("case_exact_fail", "Revenue", "REVENUE", False),
    ("digits_exact_pass", "Total 1,240.50", "Total 1,240.50", True),
    ("digits_exact_fail", "Total 1,240.50", "total 1,240.50", False),
    ("cjk_exact_pass", "Method 研究方法", "Method 研究方法", True),
    ("cjk_exact_fail", "Method 研究方法", "METHOD 研究方法", False),
    ("arabic_exact_pass", "Note كيف", "Note کیف", True),
    ("arabic_exact_fail", "Note النتائج", "NOTE النتائج", False),
]


def _cases() -> list[tuple[str, str, str, dict[str, Any], dict[str, Any], str, bool]]:
    """Build (case_id, test_type, label, args, settings, base_page, expected) across all 11 type variants."""
    out: list[tuple[str, str, str, dict[str, Any], dict[str, Any], str, bool]] = []

    # 1. present (Text)
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"present_text:{lbl}",
                "present",
                lbl,
                {"content": {"text": gold, "max_diffs": 0}},
                {},
                f"<p>{_esc(txt)}</p>",
                exp,
            )
        )

    # 2. present (Number)
    for lbl, gold, txt, exp in NUMBER_CLAIMS:
        out.append(
            (
                f"present_number:{lbl}",
                "present",
                lbl,
                {"content": {"number": gold}},
                {},
                f"<p>{_esc(txt)}</p>",
                exp,
            )
        )

    # 3. present (Cased)
    for lbl, gold, txt, exp in CASED_CLAIMS:
        out.append(
            (
                f"present_cased:{lbl}",
                "present",
                lbl,
                {"content": {"text": gold, "max_diffs": 0, "exact_case": True}},
                {},
                f"<p>{_esc(txt)}</p>",
                exp,
            )
        )

    # 4. order
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"order:{lbl}",
                "order",
                lbl,
                {"before": {"text": gold, "max_diffs": 0}, "after": {"text": "Zebra", "max_diffs": 0}},
                {},
                f"<p>{_esc(txt)}</p><p>Zebra</p>",
                exp,
            )
        )

    # 5. repeat (expected_count=1)
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"repeat:{lbl}",
                "repeat",
                lbl,
                {"content": {"text": gold, "max_diffs": 0}, "count": {"value": 1}},
                {},
                f"<p>{_esc(txt)}</p>",
                exp,
            )
        )

    # 6. table_cell (padding is added outside the <table>)
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"table_cell:{lbl}",
                "table_cell",
                lbl,
                {"cell": {"text": gold, "max_diffs": 0}, "headings": [{"text": "Metric", "max_diffs": 0}]},
                {},
                f"<table><thead><tr><th>Metric</th></tr></thead><tr><td>{_esc(txt)}</td></tr></table>",
                exp,
            )
        )

    # 8. blank_field (label + stop; padding sits before label paragraph and after stop paragraph)
    for lbl, gold, txt, _ in CORE_CLAIMS[:6]:
        # Pass: label followed by nothing before stop; Fail: label followed by value before stop.
        label_gold = f"{gold}:"
        label_page = f"{txt}:"
        # Use passing claims for label match; test both blank (pass) and filled (fail).
        if lbl in ("tr_I_dotless_i", "case_pass", "digits_pass"):
            out.append(
                (
                    f"blank_field:{lbl}:pass",
                    "blank_field",
                    f"{lbl}_blank",
                    {
                        "label": {"text": label_gold, "max_diffs": 0},
                        "stops": [{"text": "StopField:", "max_diffs": 0}],
                    },
                    {},
                    f"<p>{_esc(label_page)}</p><p>StopField: done</p>",
                    True,
                )
            )
            out.append(
                (
                    f"blank_field:{lbl}:fail",
                    "blank_field",
                    f"{lbl}_filled",
                    {
                        "label": {"text": label_gold, "max_diffs": 0},
                        "stops": [{"text": "StopField:", "max_diffs": 0}],
                    },
                    {},
                    f"<p>{_esc(label_page)} filled</p><p>StopField: done</p>",
                    False,
                )
            )
    for lbl, gold, txt in [("cjk", "研究方法", "研究方法"), ("arabic", "كيف", "کیف")]:
        out.append(
            (
                f"blank_field:{lbl}:pass",
                "blank_field",
                f"{lbl}_blank",
                {
                    "label": {"text": f"{gold}:", "max_diffs": 0},
                    "stops": [{"text": "StopField:", "max_diffs": 0}],
                },
                {},
                f"<p>{_esc(txt)}:</p><p>StopField: done</p>",
                True,
            )
        )
        out.append(
            (
                f"blank_field:{lbl}:fail",
                "blank_field",
                f"{lbl}_filled",
                {
                    "label": {"text": f"{gold}:", "max_diffs": 0},
                    "stops": [{"text": "StopField:", "max_diffs": 0}],
                },
                {},
                f"<p>{_esc(txt)}: filled</p><p>StopField: done</p>",
                False,
            )
        )

    # 9. heading_levels
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"heading_levels:{lbl}",
                "heading_levels",
                lbl,
                {"headings": [{"text": gold, "max_diffs": 0}, {"text": "Appendix", "max_diffs": 0}]},
                {"depths": [0, 1]},
                f"<h1>{_esc(txt)}</h1><h2>Appendix</h2>",
                exp,
            )
        )

    # 10. list_markers
    for lbl, gold, txt, exp in CORE_CLAIMS:
        out.append(
            (
                f"list_markers:{lbl}",
                "list_markers",
                lbl,
                {"items": [{"text": gold, "max_diffs": 0}, {"text": "Final step", "max_diffs": 0}]},
                {},
                f"<ol><li>{_esc(txt)}</li><li>Final step</li></ol>",
                exp,
            )
        )

    # 11. format (bold on span; pass = bolded, fail = unbolded or wrong text)
    for lbl, gold, txt, exp in CORE_CLAIMS:
        span_html = f"<b>{_esc(txt)}</b>" if exp else _esc(txt)
        out.append(
            (
                f"format:{lbl}",
                "format",
                lbl,
                {
                    "before": {"text": "ctx", "max_diffs": 0},
                    "span": {"text": gold, "max_diffs": 0},
                    "after": {"text": "fin", "max_diffs": 0},
                    "marks": {"value": {"bold": True}},
                },
                {},
                f"<p>ctx {span_html} fin</p>",
                exp,
            )
        )

    return out


_MP_ALL_CASES = _cases()

# Sampled prose-padding placements: (name, before_pad, after_pad)
_MP_PROSE_PADS = [
    ("before_below", _MP_PAD_BELOW, ""),
    ("after_below", "", _MP_PAD_BELOW),
    ("before_above", _MP_PAD_ABOVE, ""),
    ("both_above", _MP_PAD_ABOVE, _MP_PAD_ABOVE),
]


@pytest.mark.parametrize("case", _MP_ALL_CASES)
def test_prose_padding_never_changes_a_verdict(case):
    """Adding unrelated prose before and/or after the match, at sizes both below and above
    `chain.search._SLICE_MIN_CELLS`, never changes the verdict of any text-reading test type (pass stays pass,
    fail stays fail).
    Why it matters for a score: a long page crosses the search's slicing threshold
    (`_MP__SLICE_MIN_CELLS`), and any
    anchor or window bug there silently flips verdicts on real multi-paragraph pages."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _mp_score(test_type, args, base_page, settings)
    for pad_name, pre, post in _MP_PROSE_PADS:
        padded_page = f"{pre}{base_page}{post}"
        got = _mp_score(test_type, args, padded_page, settings)
        with witness_check(locals()):
            assert got is base_verdict, (
                f"padding {pad_name} flipped {case_id}: base={base_verdict}, padded={got}"
            )
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )


@pytest.mark.parametrize("case", _MP_ALL_CASES)
def test_unrelated_br_wrap_never_changes_a_verdict(case):
    """Adding an unrelated paragraph containing a `<br>` hyphen wrap (`unrela-<br>ted`) elsewhere on the page
    never changes the verdict of any text-reading test type.
    Why it matters for a score: wrap renumbering (`wraps._renumber`) rewrites token offsets across
    the page, and
    a bug in offset or reading propagation can corrupt unrelated matches elsewhere on the page."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _mp_score(test_type, args, base_page, settings)
    for place, page in [("before", f"{_MP_WRAP_PARA}{base_page}"), ("after", f"{base_page}{_MP_WRAP_PARA}")]:
        got = _mp_score(test_type, args, page, settings)
        with witness_check(locals()):
            assert got is base_verdict, (
                f"unrelated <br> wrap ({place}) flipped {case_id}: base={base_verdict}, wrapped={got}"
            )
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )


@pytest.mark.parametrize("case", _MP_ALL_CASES)
def test_unrelated_table_or_list_never_changes_a_verdict(case):
    """Adding an unrelated table or list elsewhere on the page never changes the verdict of any
    text-reading test
    type.
    Why it matters for a score: real pages mix prose, tables, and lists; structural elements
    elsewhere on the page
    must not interfere with cell windows, headings, list markers, blank fields, or verbatim regions."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _mp_score(test_type, args, base_page, settings)
    for name, block in [("table", _MP_UNRELATED_TABLE), ("list", _MP_UNRELATED_LIST)]:
        for place, page in [("before", f"{block}{base_page}"), ("after", f"{base_page}{block}")]:
            got = _mp_score(test_type, args, page, settings)
            with witness_check(locals()):
                assert got is base_verdict, (
                    f"unrelated {name} ({place}) flipped {case_id}: base={base_verdict}, got={got}"
                )
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )


# ------------------------------------------------------------------------------------ system proofs


_PR_EMPTY = {"html": "", "blocks": []}


def _pr_mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _tests.parse("p", {"tests": [t]})[0]


def _pr_tx(s, md=0):
    return {"text": s, "max_diffs": md}


def run_on(t, page: str) -> bool:
    return runners.run(t.test_type, t.params, views.html(page))[0]


def answer_of(params) -> str:
    return answer(types.SimpleNamespace(params=params))["html"]


# ============================================================ L5 for the ALL-quantifier tests


def plain_log(t, page: str) -> list:
    """Every search the test makes for the page's windows with nothing else patched: (point, budget, whole,
    windows)."""
    log, real = [], ops.windows_paired

    def spy(gold, out, p, k=0, *a, **kw):
        w = real(gold, out, p, k, *a, **kw)
        log.append((str(p), k, kw.get("whole", False), tuple((x.first, x.last) for x in w)))
        return w

    ops.windows_paired = spy
    try:
        runners.run(t.test_type, t.params, views.html(page))
    except ValueError:
        pass
    finally:
        ops.windows_paired = real
    return log


def all_pages(t) -> list[str]:
    """Pages built from the test's own answer: as written, twice (a second copy of every anchor), in
    upper and in lower case, and a value written after a label."""
    p = t.params
    base = answer_of(p)
    pages = [base, base + base, base.upper(), base.lower(), f"<p>x</p>{base}<p>y</p>"]
    if isinstance(p, schema.Present):
        label = p.content.text
        pages += [f"<p>{label} filled value</p>", f"<p>{label}: ____</p><p>{label} 12</p>"]
    return pages


def check_l5(ts) -> tuple[int, list]:
    bad, n = [], 0
    for t in ts:
        for page in all_pages(t):
            n += 1
            log = plain_log(t, page)
            if not log:
                bad.append((t.id, page[:50], "no locator search was made"))
            elif odd := [e for e in log if not e[2] and (e[0], e[1]) != (chain.WORDS, 0)]:
                bad.append(
                    (
                        t.id,
                        page[:50],
                        f"a search that is not a whole-region comparison is not at Words, 0 edits: {odd[:2]}",
                    )
                )
    return n, bad


def fixture_all_tests():
    t = [
        _pr_mk("blank_field", {"label": _pr_tx("Signature")}),
        _pr_mk("blank_field", {"label": _pr_tx("Date of birth")}),
        _pr_mk("blank_field", {"label": _pr_tx("Name:")}),
        _pr_mk("blank_field", {"label": _pr_tx("Place of issue")}),
    ]
    return [x for x in t if x.test_type in ("blank_field", "present")]


def test_an_all_claim_reads_its_locators_at_words_with_no_edits():
    """For a `blank_field` test (quantifier `all`: each anchor needs a witness), every search that
    locates an anchor is read at Words with no edits, and is a whole-region comparison otherwise. The
    anchor set is a function of the output alone, so a looser point cannot add an anchor that needs a
    witness. The separate scored label check is held passing for blank fields, so it does not prevent
    the locator from running.
    Why it matters for a score: the paper's law that a looser point only adds passes holds for the
    ALL claims as for the EXISTS claims, because a looser point cannot add an anchor that needs a
    witness."""
    n, bad = check_l5(fixture_all_tests())
    assert n and not bad, f"{len(bad)} of {n} cases break, e.g. {bad[:5]}"


# ================================================ every released test passes its own answer


def test_every_test_passes_its_own_answer():
    """For every test t, the output that writes exactly what t asks for (`support.answers.answer`,
    written apart from
    the scorer's reader) passes t.
    Why it matters for a score: a system that writes the gold gets every test; no test asks for
    what it cannot be given."""
    bad = [t.id for t in pool_shard(TESTS) if scorer.score(answer(t), [t])[0].result != "pass"]
    assert TESTS and not bad, bad[:5]


# ===================================================== the verdict on an empty output is the gate's


def empty_expected(t) -> bool:
    """The verdict an empty output gets, read from the test's schema row: `blank` passes (a bare
    negative test), `fail`
    fails; `count` lets the statistic decide, as the count of a repeat (0 copies) or a
    page_near_empty (0 characters)
    does; a region test with no anchor and no content asks for an empty page."""
    gate = schema.variant(t.test_type, t.params).gate
    p = t.params
    if gate == "blank":
        return True
    if gate == "fail":
        return False
    assert gate == "count", gate
    if isinstance(p, repeat.Repeat):
        return False
    return t.test_type == "page_near_empty"


# written apart from the schema (README, "Empty output"): the rows that pass an output with nothing in it
PASSES_EMPTY = {
    "absent",
    "no_excess_repeats",
    "no_invented_text",
    "layout_absent",
    "max_tables",
    "empty_cell_ratio",
    "no_block_in_cell",
    "alt_text",
    "page_near_empty",
}


def empty_independent(t) -> bool:
    """The same verdict from the doc's list of rows, not from the schema's gate column: if the gate
    column and the
    runner both drift, this still says what an empty output must get."""
    p = t.params
    return schema.variant(t.test_type, p).name in PASSES_EMPTY


def empty_table(ts) -> dict[str, list[int]]:
    """type -> [tests, tests that pass an empty output], and a list of the tests whose verdict is
    not the gate's."""
    table, bad = collections.defaultdict(lambda: [0, 0]), []
    for t in ts:
        [v] = scorer.score(_PR_EMPTY, [t])
        got = v.result == "pass"
        row = schema.variant(t.test_type, t.params).name
        table[row][0] += 1
        table[row][1] += got
        if got is not empty_expected(t) or got is not empty_independent(t):
            bad.append((t.id, row, got))
    return dict(table), bad


def test_an_empty_output_gets_the_verdict_its_schema_gate_gives():
    """On an empty output (html "" and blocks []), a test passes exactly when its schema row's gate
    says so: `blank` rows
    pass, `fail` rows fail, a `count` row lets its statistic decide (a page_near_empty passes, a
    repeat fails). The
    table of tests and passes per row is the certificate's count.
    Why it matters for a score: saying nothing is right only where nothing written is nothing wrong,
    and the schema,
    the doc and the scorer agree on which tests those are."""
    table, bad = empty_table(pool_shard(TESTS))
    assert (table or sharded()) and not bad, bad[:5]


# Outputs that hold nothing a reader sees, or no output at all. Each is scored as the empty output
# is; where one differs
# from it the difference is listed (`flips`) and must be the one stated.
_PR_NOTHING = {
    "whitespace only": {"html": " \n\t \u00a0 ", "blocks": []},
    "empty paragraph": {"html": "<p></p><br><div> </div>", "blocks": []},
    "image without text": {"html": '<p><img src="a.png"></p>', "blocks": []},
    "html null, blocks empty": {"html": None, "blocks": []},
    "empty table": {"html": "<table><tr><td></td></tr></table>", "blocks": []},
    "missing output": {},
}
TABLE_TYPES = {"max_tables", "empty_cell_ratio", "no_block_in_cell"}  # an empty table is a table to these


def nothing_flips(ts) -> dict[str, collections.Counter]:
    """For each output of _PR_NOTHING, the tests whose verdict differs from the empty output's, counted by
    row and direction (pass->fail, fail->pass)."""
    flips = {k: collections.Counter() for k in _PR_NOTHING}
    for t in ts:
        [base] = scorer.score(_PR_EMPTY, [t])
        row = schema.variant(t.test_type, t.params).name
        for name, out in _PR_NOTHING.items():
            [v] = scorer.score(out, [t])
            if v.result != base.result:
                flips[name][f"{row}: {base.result}->{v.result}"] += 1
    return flips


def test_an_output_with_nothing_in_it_gets_the_empty_outputs_verdict_and_a_missing_one_fails():
    """An output that holds nothing a reader sees (white space only, empty markup, an image with no
    text, a null html)
    gets the verdict the empty output gets on every test; a null html reads as a missing html (it
    only takes passes away); an empty table differs only on the table-shape tests (it is a
    table); a missing output (no html, no blocks) fails every test, the bare negative ones too.
    Why it matters for a score: a silent system is judged alike however it is silent, and only a
    missing output
    is a failure to answer."""
    flips = nothing_flips(pool_shard(TESTS))
    # a null html is a missing html (schema.md): it only ever takes passes away
    for name in ("missing output", "html null, blocks empty"):
        with witness_check(locals()):
            assert all(k.endswith("pass->fail") for k in flips[name]), (name, dict(flips[name]))
    for name in ("whitespace only", "empty paragraph", "image without text"):
        with witness_check(locals()):
            assert not flips[name], (name, dict(flips[name]))
    assert all(k.split(":")[0] in TABLE_TYPES for k in flips["empty table"]), dict(flips["empty table"])
    for t in pool_shard(TESTS):
        [v] = scorer.score({}, [t])
        with witness_check(locals()):
            assert v.result == "fail", t.id


def assert_nothing_invariants(flips):
    """Check the verdict rules without pinning counts for a particular pool."""
    for name in ("whitespace only", "empty paragraph", "image without text", "empty table"):
        assert not flips[name], (name, dict(flips[name]))
    for name in ("missing output", "html null, blocks empty"):
        assert all(k.endswith("pass->fail") for k in flips[name]), (name, dict(flips[name]))


# rows of the schema -> (tests of the published dataset, of them passing an empty output); set by
# the first dataset run
REAL_EMPTY_TABLE: dict[str, list[int]] = {}


# ================================================================ one window function, four quantifiers

ON_CHAIN = (
    "ops",
    "text_claims",
    "repeat",
    "blank_fields",
    "table_cells",
    "list_markers",
    "headings",
    "figure",
)
DELEGATES = {
    "text_claims": "ops.",
    "repeat": "ops.",
    "blank_fields": "ops.",
    "table_cells": "ops.",
    "figure": "text_claims.found(",
    "headings": "list_markers.",
}  # a text row that reads through another row's code
SEARCH = {"windows", "match", "equal"}


def chain_calls(module) -> set[str]:
    tree = ast.parse(inspect.getsource(module))
    out = {
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "chain"
    }
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SEARCH:
            out.add(n.func.id)
    return out


# =========================================================================== determinism

CHILD = Path(__file__).with_name("determinism_child.py")


def interpreters() -> list[tuple[str, list[str]]]:
    """(name, command prefix) of each interpreter that can run the child here: this one, and
    3.12, 3.13, 3.14 where uv has them."""
    found = [(f"{sys.version_info.major}.{sys.version_info.minor} (this)", [sys.executable])]
    uv = shutil.which("uv")
    for v in ("3.12", "3.13", "3.14"):
        if uv and f"{sys.version_info.major}.{sys.version_info.minor}" != v:
            found.append(
                (
                    v,
                    [
                        uv,
                        "run",
                        "--python",
                        v,
                        "--no-project",
                        "--with",
                        str(Path(__file__).parents[2]),
                        "python",
                    ],
                )
            )
    return found


def run_child(prefix: list[str], seed: str, dataset: str | None) -> bytes:
    env = {
        **os.environ,
        "PYTHONHASHSEED": seed,
        "PYTHONPATH": f"{Path(__file__).parents[2]}:{Path(__file__).parents[1]}",
    }
    if dataset is None:
        env.pop("OPB_DATASET", None)
    r = subprocess.run([*prefix, str(CHILD)], capture_output=True, env=env, timeout=1800, check=False)
    assert r.returncode == 0, r.stderr.decode()[-600:]
    return r.stdout


def test_the_verdict_files_are_the_same_bytes_in_every_process_and_interpreter():
    """The verdict lines (`details`: test id, result, reason) of a fixed sample of outputs are the
    same bytes in a process with another hash seed; the file's sha256 is the same.
    Why it matters for a score: a verdict is a function of the test, the output and the scorer
    version alone: not of the process, nor of set or dict ordering."""
    digests = {}
    for seed in ("0", "1", "4242"):
        out = run_child([sys.executable], seed, None)
        digests[seed] = hashlib.sha256(out).hexdigest()
        with witness_check(locals()):
            assert out.count(b"\n") >= 100, seed
    first_digest = next(iter(digests.values()))
    assert all(d == first_digest for d in digests.values()), digests


# ============================================================= dataset-mode invariance checks


def order_of(before, after, md_b=0, md_a=0):
    return _pr_mk("order", {"before": _pr_tx(before, md_b), "after": _pr_tx(after, md_a)})


# ============================================== substitution and insertion sensitivity


def edits(t):
    """(kind, position, changed text) for each single-character edit of a text test's exact text
    that must fail it: a
    letter or a digit inside a word replaced by another of its kind (never the same letter in
    another case), and a
    letter inserted between two word characters. Positions of the deletion oracle's zero-cost
    classes, and texts with a
    math span, are left out (using the deletion oracle `why_a_deletion_cannot_count`)."""
    from metamorphic.test_fold_and_case import why_a_deletion_cannot_count

    text = t.params.content.text
    if "$" in text or getattr(t.params, "absent", False):
        return
    for i, c in enumerate(text):
        if why_a_deletion_cannot_count(text, i) or not c.isascii() or not c.isalnum():
            continue
        other = (
            next(x for x in ("7", "3") if x != c)
            if c.isdigit()
            else next(x for x in "qxjz" if x != c.lower())
        )
        yield "substitution", i, text[:i] + other + text[i + 1 :]
        if 0 < i and text[i - 1].isascii() and text[i - 1].isalnum():
            yield "insertion", i, text[:i] + "q" + text[i:]


def edit_counts(ts) -> tuple[dict[str, int], list]:
    from metamorphic.common import passes

    tried, bad = collections.Counter(), []
    for t in ts:
        for kind, i, changed in edits(t):
            tried[kind] += 1
            if passes(t.params, f"<p>{escaped(changed)}</p>"):
                bad.append((t.id, kind, i, changed[:60]))
    return dict(tried), bad


def test_substituting_or_inserting_a_character_of_an_exact_text_fails_its_test():
    """A text test with no edits allowed fails on its text with one letter or digit replaced by
    another of its kind, and
    with one letter inserted inside a word, at every position the deletion oracle does not call zero-cost.
    Together with deletion this covers the three single-character edits.
    Why it matters for a score: sensitivity holds for deletion, substitution and insertion alike."""
    from metamorphic.test_fold_and_case import EXACT

    tried, bad = edit_counts(
        pool_shard(EXACT)
    )  # (a pod tries its share: every edit of 30,000 tests is past the pod's time)
    assert (tried or sharded()) and not bad, f"{len(bad)} edits still pass, e.g. {bad[:6]}"


# edit kind -> number of edits tried over the published dataset; set by the first dataset run
REAL_EDITS_TRIED: dict[str, int] = {}


def test_nothing_invariants_reject_wrong_verdict_directions():
    """The check of the outputs with nothing in them passes on the tests' real verdicts, and fails once
    a white space, empty paragraph, image, empty table, missing output or null html output has one text
    verdict that went from fail to pass.
    Why it matters for a score: the empty-output invariants fail in the direction that matters, so an
    output with nothing in it that gained a pass would be caught."""
    flips = nothing_flips(pool_shard(TESTS))
    assert_nothing_invariants(flips)
    for name in ("whitespace only", "empty paragraph", "image without text", "empty table"):
        altered = {key: value.copy() for key, value in flips.items()}
        altered[name]["text: fail->pass"] += 1
        with pytest.raises(AssertionError):
            assert_nothing_invariants(altered)
    for name in ("missing output", "html null, blocks empty"):
        altered = {key: value.copy() for key, value in flips.items()}
        altered[name]["text: fail->pass"] += 1
        with pytest.raises(AssertionError):
            assert_nothing_invariants(altered)


# ------------------------------------------------------------------------------------ uniform reader
_RU_FOLDS = {
    "arabic yeh and kaf": ("كيف كتاب", "کیف کتاب"),
    "chillu": ("മൺ വൻ", "മണ്‍ വന്‍"),
    "invisible variation selector": ("Total due now", "Total️ due now"),
    "footnote mark": ("Related work here", "Related<sup>1</sup> work here"),
    "wrapped word": ("Introduction to methods", "Introduc- tion to methods"),
}

_RU_EXCEPT: set[tuple[str, str]] = set()








@given(st.sampled_from(sorted(_RU_FOLDS)))
def test_a_text_reading_type_reads_a_page_as_present_does(fold):
    """On a gold and a page that `present` finds alike by a fold of the reader, `no_invented_text`,
    `heading_levels`, `list_markers`, a `blank_field` label in a table cell, a `table_cell` section
    pass too.
    Why it matters for a score: a type that reads a fold less than `present` fails a faithful
    page (reader.md, "Who reads how")."""
    gold, out = _RU_FOLDS[fold]
    got = _ru_verdicts(gold, out)
    assert got["present"], fold
    assert {k for k, v in got.items() if not v and (fold, k) not in _RU_EXCEPT} == set(), (fold, got)
    for kind, ok in got.items():
        if (fold, kind) in _RU_EXCEPT:
            with witness_check(locals()):
                assert not ok, (fold, kind)


# ------------------------------------------------------------------------------------ uniform claims








def _holds_more(gold: str, page: str) -> bool:
    """Whether the page holds text beside the gold: `present` finds the gold, but no window that finds it
    covers all of the page's text (`the Art-Surgeon was here` for `Surgeon was`). A cell is its
    whole text, so a
    table cell for the gold is not asked of such a page: the whole-cell rule itself."""
    out, g = chain.tokens_of_output(page), chain.tokens_of_gold(gold)
    if not chain.match(g, out, chain.WORDS, 0):
        return False
    with chain.spanning():
        return not chain.match(g, out, chain.WORDS, 0)


def _repeat_finds_a_copy(gold: str, page: str) -> bool:
    """`repeat` counts at least one copy: its count range runs from the copies of the base reading to every
    copy, so a copy only a struck run supplies is optional (law: Repeat preset agrees with present and
    absent) and a claim of one copy passes on it though a claim of none passes too."""
    repeat = repeat_runner.Repeat
    text = schema.Text(gold, 0)
    return passes(repeat(text, 1), page) or not passes(repeat(text, 0), page)


def claim_verdicts(gold: str, page: str) -> dict[str, bool]:
    """What each claim family says of `gold` on the page `page` (html): `present` finds it, `repeat` counts at
    least one copy, `order` finds it as a `before` text before a trivial `after`; for a gold that is a bare
    number, a number claim too."""
    out = {
        "present": passes(_fs_text_test(gold), page),
        "repeat": _repeat_finds_a_copy(gold, page),
        "order": passes(text_claims.Order(gold, "Zed", 0), f"{page}<p>Zed</p>"),
    }
    # a cell is its whole text: a page that holds more text than the gold has no cell for it
    if not _holds_more(gold, page):
        out["table_cell"] = _fs_cell_passes(_fs_cell_test(gold), f"<table><tr><td>{page}</td></tr></table>")
    if re.fullmatch(r"[-+]?\d[\d,. ]*\d|\d", gold):
        out["number"] = passes(schema.Present(schema.Number(gold)), page)
        out["repeat_number"] = not passes(repeat_runner.Repeat(schema.Number(gold), 0), page)
    return out


def absent_reads_as_present(gold: str, page: str) -> bool:
    """`absent` is the exact negation of `present` at the absent budget (law: Absent is never present): it
    passes exactly when `present` at that budget fails."""
    k = text_claims.absent_budget(gold)
    absent = passes(schema.Absent(schema.Text(gold, 0)), page)
    return absent == (not passes(_fs_text_test(gold, k), page))


def _strike(tag: str, run: str) -> str:
    return f"<{tag}>{run}</{tag}>"


_ALIKE: list[tuple[str, str]] = []
for _t in ("del", "s", "strike"):
    for _r_txt in ("wrong", "wrong text", "wrong text that is long here", "x" * 21, "abcdefghij klmnopqrs"):
        _ALIKE += [
            ("Smith and Jones", f"Smith {_strike(_t, _r_txt)} and Jones"),
            (f"Smith {_r_txt} and Jones", f"Smith {_strike(_t, _r_txt)} and Jones"),
            ("Smith and Jones", f"Smith{_strike(_t, _r_txt)} and Jones"),
            ("Smith and Jones", f"{_strike(_t, _r_txt)}{_strike(_t, 'again')} Smith and Jones"),
        ]
for _w in ("tiny", "t", "abcdefghijkl", "abcdefghijklm", "two words"):
    for _g in ("this little entry", "this tiny entry", "this entry", f"this {_w} entry"):
        _ALIKE += [
            (_g, f"this <del>little</del><sup>{_w}</sup> entry"),
            (_g, f"this <s>little</s> <sup>{_w}</sup> entry"),
            (_g, f"this little <sup>{_w}</sup> entry"),
            (_g, f"this little <sub>{_w}</sub> entry"),
        ]
for _m in ("1", "abc", "abcd", "wrong text", "A.B", "12"):
    for _p in (
        f"Smith<sup>{_m}</sup> and Jones",
        f"Smith <sup>{_m}</sup> and Jones",
        f"Smith<sub>{_m}</sub> and Jones",
        f"Smith <sub>{_m}</sub> and Jones",
    ):
        _ALIKE += [("Smith and Jones", _p), (f"Smith{_m} and Jones", _p), (f"Smith {_m} and Jones", _p)]
_ALIKE += [
    ("(n = 15)", "($ n=15 $)"),
    ("(n = 15)", "($ n=16 $)"),
    ("p < 0.05", "$p < 0.05 $"),
    ("on 15th June", "on 15$ ^{th} $ June"),
    ("on 15th June", "on 15$ ^{st} $ June"),
    ("Line Regulation", "Line ..... Regulation"),
    ("Line Regulation", "Line … Regulation"),
    ("Line Regulation", "Line .. Regulation"),
    ("Line Regulation", "Line Regulation ....."),
    ("Line Regulation", "Line.....Regulation"),
    ("LineRegulation", "Line ..... Regulation"),
    ("AB 12 14 CD", "<p>AB 12</p><p>14 CD</p>"),
    ("AB 1214 CD", "<p>AB 12</p><p>14 CD</p>"),
    ("AB 12 14 CD", "AB 12<br>14 CD"),
    ("10 kg", "<p>10</p><p>kg</p>"),
    ("1, 2", "<p>1,</p><p>2</p>"),
    ("1; 2", "<p>1;</p><p>2</p>"),
    ("1: 2", "<p>1:</p><p>2</p>"),
    ("1.5, 2.5", "<p>1.5,</p><p>2.5</p>"),
    ("1,2", "<p>1,</p><p>2</p>"),
    ("1, 2", "<p>1,</p><p>3</p>"),
    ("\u2212 0.687", "<p>\u2212<br>0.687</p>"),
    ("\u2212 0.687", "<p>\u2212</p><p>0.687</p>"),
    ("+ 5", "<p>+<br>5</p>"),
    ("- 5", "<p>-</p><p>5</p>"),
    ("\u2013 0.40", "<div>\u2013</div><div>0.40</div>"),
    ("\u22120.687", "<p>\u2212</p><p>0.687</p>"),
    ("\u2212 0.687", "<p>\u2212</p><p>0.688</p>"),
    ("$ 422,091", "<table><tr><td>$</td><td>422,091</td></tr></table>"),
    ("$422,091", "<table><tr><td>$</td><td>422,091</td></tr></table>"),
    ("$ 422,091", "<p>$</p><p>422,091</p>"),
    ("$ 422,091", "<p>$<br>422,091</p>"),
    ("11 Further", "⑪ Further"),
    ("⑪ Further", "11 Further"),
    ("12 Further", "⑪ Further"),
    ("Surgeon was", "the Art-Surgeon was here"),
    ("toxic here", "it is non-toxic here"),
    ("Direktur Politeknik", "U-Direktur Politeknik"),
    ("Report was", "ABC-Report was"),
    ("Surgeon", "Art-Surgeons"),
    ("compose peace", "to compose peace- makers"),
    ("677", "$677"),
    ("150", "USD 150 billion"),
    ("12", "12 kg"),
    ("12", "12.5 kg"),
    ("12", "12%"),
    ("677", "$6770"),
    ("677", "x677kg"),
    ("1,240", "1,240¹"),
    ("12", "1<sup>2</sup>"),
    ("Name 1", "Name <sup>1</sup>"),
    ("Name 1", "Name <sup>2</sup>"),
    ("Centre - KK0000", "x - KK$^{0}$000"),
    ("Centre - KK0000", "Centre - KK$^{0}$000"),
    ("12 345", "12 345 €"),
    ("12 345", "12 345 USD"),
    ("12 345", "12 345€"),
    ("10 000", "10 000€"),
    ("1.234,5", "1.234,5 €"),
    ("1.234,5", "1.234,5 USD"),
    ("12 345", "12 3456 €"),
    ("1.234,5", "1.234,56 €"),
    ("2 345", "12 345 €"),
    ("g L−1", "g L<sup>−1</sup>"),
    ("g L−1", "g L⁻¹"),
    ("g L−1", "g L<sup>-1</sup>"),
    ("g L⁻¹", "g L−1"),
    ("W m−2", "W m<sup>−2</sup>"),
    ("m s−2", "m s<sup>−2</sup>"),
    ("L h−1", "L h<sup>-1</sup>"),
    ("5 g L−1", "5 g L<sup>−1</sup>"),
    ("mol L−1", "mol L<sup>−1</sup>"),
    ("g L−2", "g L<sup>−1</sup>"),
    ("g L−1", "g L<sup>−2</sup>"),
    ("W m−2", "W m<sup>−1</sup>"),
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{mol}$"),
    ("3 kJ·mol", "$3 \\mathrm{kJ} \\cdot \\mathrm{mol}$"),
    ("3 kJ·mol", "$3 \\text{kJ}\\cdot\\text{mol}$"),
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{kg}$"),
    ("−252.79 kJ·mol⁻¹", "$-252.79 \\text{ kJ} \\cdot \\text{mol}^{-1}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-1}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-2}$"),
    ("at ~ 1 bar", "at \u223c 1 bar"),
    ("at ~ 1 bar", "at $\\sim 1$ bar"),
    ("a \u223c b", "a ~ b"),
    ("at ~ 1 bar", "at \uff5e 1 bar"),
    ("at ~ 1 bar", "at - 1 bar"),
    ("at ~ 1 bar", "at \u2248 1 bar"),
    ("Mg(OH)\u2082 x", "Mg(OH)2 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)3 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)<sub>2</sub> x"),
    ("pH\u2082", "pH2"),
    ("CaCO\u2083", "CaCO3"),
    ("Al\u2082(SO\u2084)\u2083 x", "Al2(SO4)3 x"),
    ("48: 105-9.", "48:105-9."),
    ("48:105-9.", "48: 105-9."),
    ("1: 2", "1:2"),
    ("1:2", "1: 2"),
    ("12:30", "12: 30"),
    ("1:2", "1: 3"),
]
_ALIKE = [(g, f"<p>{p}</p>" if not p.startswith("<") else p) for g, p in _ALIKE]




# ------------------------------------------------------------------------------------ claim independence


@given(st.sampled_from(TEXT), st.sampled_from(TEXT))
def test_a_failed_text_claim_does_not_change_the_verdict_of_a_passing_one(a, b):
    """A failed text claim in a batch does not change the verdict or reason of a passing one."""
    assume(a.id != b.id)
    page = {"html": answer(b)["html"]}
    [alone] = scorer.score(page, [b])
    assert alone.result == "pass"
    [a_alone] = scorer.score(page, [a])
    assume(a_alone.result == "fail")
    for order in ([a, b], [b, a]):
        got = {v.id: (v.result, v.why) for v in scorer.score(page, order)}
        with witness_check(locals()):
            assert got[b.id] == (alone.result, alone.why), got
        with witness_check(locals()):
            assert got[a.id] == (a_alone.result, a_alone.why), got
