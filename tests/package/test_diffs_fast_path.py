"""Property & corpus equivalence test for `_tests._has_nonzero_cost` (the `max_diffs == 0` fast path in
`_tests._diffs`): whenever `_has_nonzero_cost(text)` is True, `len(fold.fold(text)) >= 1` and
`chain.claim_cost(text)` is never 0 (so `_diffs` accepts `max_diffs == 0` identically to the slow path)."""

import os
from pathlib import Path

import regex
from hypothesis import given, settings, strategies as st

from omni_parse_bench import chain, data
from omni_parse_bench.reading import fold
from omni_parse_bench.scorers.unit_tests import tests as _tests

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "invariants"


def _extract_texts(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        if "text" in obj and isinstance(obj["text"], str):
            out.append(obj["text"])
        for v in obj.values():
            out.extend(_extract_texts(v))
    elif isinstance(obj, list):
        for x in obj:
            out.extend(_extract_texts(x))
    return out


_EDGE_CHARS = "abcXYZ01239 \t\n\u2029$\\^_{}[]().,-—–•·*†‡§¶#\u00a0\u200b\u0640αβγАБВабвمرحبا中文Հ①②¹²³½"


@settings(max_examples=500, deadline=None)
@given(
    st.one_of(
        st.text(alphabet=_EDGE_CHARS, min_size=0, max_size=40),
        st.text(min_size=0, max_size=30),
    )
)
def test_has_nonzero_cost_implies_nonempty_fold_and_nonzero_claim_cost(text: str) -> None:
    if _tests._has_nonzero_cost(text):
        assert len(fold.fold(text)) >= 1, f"empty fold for {text!r}"
        cost = chain.claim_cost(text)
        assert cost is None or cost >= 1, f"zero claim_cost for {text!r}"


def test_exhaustive_unicode_codepoints_for_has_nonzero_cost() -> None:
    """Exhaustively check every Unicode code point (0..0x10FFFF): any single char accepted by
    `_has_nonzero_cost` is not Default_Ignorable_Code_Point, has non-empty `fold.fold`, and has
    nonzero (or None) `chain.claim_cost`."""
    di = regex.compile(r"\p{Default_Ignorable_Code_Point}")
    checked = 0
    for cp in range(0x110000):
        ch = chr(cp)
        if not _tests._has_nonzero_cost(ch):
            continue
        checked += 1
        assert not di.match(ch), f"Default_Ignorable U+{cp:04X} accepted by _has_nonzero_cost"
        assert len(fold.fold(ch)) >= 1, f"empty fold for U+{cp:04X}"
        cost = chain.claim_cost(ch)
        assert cost is None or cost >= 1, f"zero claim_cost for U+{cp:04X}"
    assert checked > 130_000


def test_has_nonzero_cost_matches_slow_path_on_fixtures() -> None:
    checked = 0
    for f in sorted((FIXTURE / "gold").glob("*.json")):
        for t in _tests.read(f):
            for text in _extract_texts(t.args):
                if _tests._has_nonzero_cost(text):
                    assert len(fold.fold(text)) >= 1
                    cost = chain.claim_cost(text)
                    assert cost is None or cost >= 1
                    checked += 1
    assert checked > 0


def test_has_nonzero_cost_matches_slow_path_on_dataset_sample() -> None:
    ds = os.environ.get("OPB_DATASET", "")
    if not ds or not (Path(ds) / data.MANIFEST).exists():
        return
    _, pages = data.read_manifest(ds)
    step = max(len(pages) / 200.0, 1.0)
    sample = [pages[int(i * step)] for i in range(min(200, len(pages)))]
    checked = 0
    for p in sample:
        try:
            ts = _tests.read(p.gt_path)
        except ValueError:
            continue
        for t in ts:
            for text in _extract_texts(t.args):
                if _tests._has_nonzero_cost(text):
                    assert len(fold.fold(text)) >= 1
                    cost = chain.claim_cost(text)
                    assert cost is None or cost >= 1
                    checked += 1
    assert checked > 0
