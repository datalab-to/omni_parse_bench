"""Invariance matrix 1 (M910-M912): unrelated content never changes a text-reading verdict.

Every test calls the scorer through its real entry point (`UnitTests.score -> compare.score -> runners.run`).
Unrelated content added:
  (a) prose padding before, after, or both, at sizes strictly below and strictly above
  `chain.search._SLICE_MIN_CELLS`;
  (b) an unrelated paragraph containing a `<br>` wrap (`unrela-<br>ted`) elsewhere on the page;
  (c) an unrelated table or list elsewhere on the page.

Covers every text-reading type: `present` (Text, Number, Cased), `order`, `repeat`, `table_cell`
(padding outside
the table), `verbatim`, `blank_field`, `heading_levels`, `list_markers`, `format`.
Claims are drawn from a domain covering Turkish İ/ı/I/i, case pairs, digits with separators, CJK, and Arabic,
with both passing and failing cases (a claim that fails must still fail).
"""

import html as _html
from typing import Any

import pytest

from metamorphic.common import HOLDS, relation
from omni_parse_bench.chain.search import _SLICE_MIN_CELLS
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.scorers.unit_tests.unit_tests import UnitTests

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
PAD_BELOW = _prose(max(60, _SLICE_MIN_CELLS // 20))
PAD_ABOVE = _prose(_SLICE_MIN_CELLS + 250)

WRAP_PARA = "<p>unrela-<br>ted</p>"
UNRELATED_TABLE = "<table><tr><th>Column</th></tr><tr><td>quartz</td></tr></table>"
UNRELATED_LIST = "<ul><li>meadow</li><li>pebble</li></ul>"


def _score(test_type: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None) -> bool:
    """Run one test through the real entry point: UnitTests.score -> compare.score -> runners.run."""
    doc = {
        "tests": [
            {
                "id": "m_pad",
                "test_type": test_type,
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": args,
                "settings": settings or {},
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
# Covers: Turkish İ/ı/I/i (chain.md:20), case pairs, digits with separators, CJK, Arabic + Persian fold.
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
                {"content": {"text": gold, "max_diffs": 0}},
                {"expected_count": 1},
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

    # 7. verbatim (Cased content between anchors; padding sits outside start..end)
    for lbl, gold, txt, exp in CASED_CLAIMS:
        out.append(
            (
                f"verbatim:{lbl}",
                "verbatim",
                lbl,
                {
                    "start": {"text": "ZZSTART", "max_diffs": 0},
                    "end": {"text": "ZZEND", "max_diffs": 0},
                    "content": {"text": gold, "max_diffs": 0},
                },
                {},
                f"<p>ZZSTART {_esc(txt)} ZZEND</p>",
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
                    "present",
                    f"{lbl}_blank",
                    {
                        "content": {"text": label_gold, "max_diffs": 0},
                        "stops": [{"text": "StopField:", "max_diffs": 0}],
                    },
                    {"blank_after": True},
                    f"<p>{_esc(label_page)}</p><p>StopField: done</p>",
                    True,
                )
            )
            out.append(
                (
                    f"blank_field:{lbl}:fail",
                    "present",
                    f"{lbl}_filled",
                    {
                        "content": {"text": label_gold, "max_diffs": 0},
                        "stops": [{"text": "StopField:", "max_diffs": 0}],
                    },
                    {"blank_after": True},
                    f"<p>{_esc(label_page)} filled</p><p>StopField: done</p>",
                    False,
                )
            )
    for lbl, gold, txt in [("cjk", "研究方法", "研究方法"), ("arabic", "كيف", "کیف")]:
        out.append(
            (
                f"blank_field:{lbl}:pass",
                "present",
                f"{lbl}_blank",
                {
                    "content": {"text": f"{gold}:", "max_diffs": 0},
                    "stops": [{"text": "StopField:", "max_diffs": 0}],
                },
                {"blank_after": True},
                f"<p>{_esc(txt)}:</p><p>StopField: done</p>",
                True,
            )
        )
        out.append(
            (
                f"blank_field:{lbl}:fail",
                "present",
                f"{lbl}_filled",
                {
                    "content": {"text": f"{gold}:", "max_diffs": 0},
                    "stops": [{"text": "StopField:", "max_diffs": 0}],
                },
                {"blank_after": True},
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


ALL_CASES = _cases()

# Sampled prose-padding placements: (name, before_pad, after_pad)
PROSE_PADS = [
    ("before_below", PAD_BELOW, ""),
    ("after_below", "", PAD_BELOW),
    ("before_above", PAD_ABOVE, ""),
    ("both_above", PAD_ABOVE, PAD_ABOVE),
]


@relation(
    HOLDS,
    domain=f"{len(ALL_CASES)} base cases across 11 text-reading type variants (Turkish İ/ı/I/i, case pairs, "
    f"digits with separators, CJK, Arabic; pass and fail) x {len(PROSE_PADS)} prose-padding placements "
    f"(before/after/both, below and above _SLICE_MIN_CELLS={_SLICE_MIN_CELLS})",
)
@pytest.mark.parametrize("case", ALL_CASES, ids=[c[0] for c in ALL_CASES])
def test_prose_padding_never_changes_a_verdict(case):
    """Adding unrelated prose before and/or after the match, at sizes both below and above
    `chain.search._SLICE_MIN_CELLS`, never changes the verdict of any text-reading test type (pass stays pass,
    fail stays fail). [M910]
    Why it matters for a score: a long page crosses the search's slicing threshold
    (`_SLICE_MIN_CELLS`), and any
    anchor or window bug there silently flips verdicts on real multi-paragraph pages."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _score(test_type, args, base_page, settings)
    for pad_name, pre, post in PROSE_PADS:
        padded_page = f"{pre}{base_page}{post}"
        got = _score(test_type, args, padded_page, settings)
        assert got is base_verdict, f"padding {pad_name} flipped {case_id}: base={base_verdict}, padded={got}"
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )


@relation(
    HOLDS,
    domain=f"{len(ALL_CASES)} base cases across 11 text-reading type variants x 2 placements (before, after) "
    "of an unrelated paragraph holding a <br> wrap (`unrela-<br>ted`)",
)
@pytest.mark.parametrize("case", ALL_CASES, ids=[c[0] for c in ALL_CASES])
def test_unrelated_br_wrap_never_changes_a_verdict(case):
    """Adding an unrelated paragraph containing a `<br>` hyphen wrap (`unrela-<br>ted`) elsewhere on the page
    never changes the verdict of any text-reading test type. [M911]
    Why it matters for a score: wrap renumbering (`wraps._renumber`) rewrites token offsets across
    the page, and
    a bug in offset or reading propagation can corrupt unrelated matches elsewhere on the page."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _score(test_type, args, base_page, settings)
    for place, page in [("before", f"{WRAP_PARA}{base_page}"), ("after", f"{base_page}{WRAP_PARA}")]:
        got = _score(test_type, args, page, settings)
        assert got is base_verdict, (
            f"unrelated <br> wrap ({place}) flipped {case_id}: base={base_verdict}, wrapped={got}"
        )
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )


@relation(
    HOLDS,
    domain=f"{len(ALL_CASES)} base cases across 11 text-reading type variants x 2 unrelated structures "
    "(table, list) x 2 placements (before, after)",
)
@pytest.mark.parametrize("case", ALL_CASES, ids=[c[0] for c in ALL_CASES])
def test_unrelated_table_or_list_never_changes_a_verdict(case):
    """Adding an unrelated table or list elsewhere on the page never changes the verdict of any
    text-reading test
    type. [M912]
    Why it matters for a score: real pages mix prose, tables, and lists; structural elements
    elsewhere on the page
    must not interfere with cell windows, headings, list markers, blank fields, or verbatim regions."""
    case_id, test_type, _, args, settings, base_page, expected = case
    base_verdict = _score(test_type, args, base_page, settings)
    for name, block in [("table", UNRELATED_TABLE), ("list", UNRELATED_LIST)]:
        for place, page in [("before", f"{block}{base_page}"), ("after", f"{base_page}{block}")]:
            got = _score(test_type, args, page, settings)
            assert got is base_verdict, (
                f"unrelated {name} ({place}) flipped {case_id}: base={base_verdict}, got={got}"
            )
    assert base_verdict is expected, (
        f"base verdict mismatch for {case_id}: got {base_verdict}, expected {expected}"
    )
