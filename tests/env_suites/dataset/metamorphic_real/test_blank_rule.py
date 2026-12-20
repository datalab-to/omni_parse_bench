"""Dataset-mode blank-rule check over stratified real gold pages."""

from __future__ import annotations

import collections

from metamorphic.common import more_evidence

from omni_parse_bench.scorers.unit_tests import score

from ._helpers import run_meta


@more_evidence()
def test_every_real_page_reads_a_missing_blocks_output_by_its_blank_marker(dataset_ctx, sample_pools):
    """On every sampled real page that has a layout test, a blank page (a `page_near_empty` test, or
    `"blank": true`) gives an output with no `blocks` the verdicts of one with an empty list.
    [M454, M455, M456, M457]
    Why it matters for a score: over the dataset's own pages."""
    pages: dict[str, list] = collections.defaultdict(list)
    for t in sample_pools.tests:
        pages[t.page_id].append(t)
    layout_pids = sorted(pid for pid, ts in pages.items() if any(t.output_type == "blocks" for t in ts))
    page_by_id = {p.page_id: p for p in dataset_ctx.all_pages}

    def _check_pid(pid: str, _state) -> list[str]:
        ts = list(dataset_ctx.read_page(page_by_id[pid]))
        near = any(t.test_type == "page_near_empty" for t in ts)
        flagged = [t._replace(blank=True) for t in ts if t.test_type != "page_near_empty"]
        plain = [t._replace(blank=False) for t in ts if t.test_type != "page_near_empty"]
        blocks = [t.id for t in ts if t.output_type == "blocks"]
        errs: list[str] = []
        for html in ("", "<p>some text here</p>"):

            def run(page, pred):
                return {
                    v.id: (v.result, v.why)
                    for v in score(pred, page, explain=False, enforce_work=True, raise_errors=True)
                }

            missing, empty = run(ts, {"html": html}), run(ts, {"html": html, "blocks": []})
            if (near or any(t.blank for t in ts)) and missing != empty:
                errs.append(f"M454:{pid}")
            if not (near or any(t.blank for t in ts)) and any(
                missing[i] != ("fail", "no blocks output") for i in blocks
            ):
                errs.append(f"M455:{pid}")
            if near:
                if any(run(plain, {"html": html})[i] != ("fail", "no blocks output") for i in blocks):
                    errs.append(f"M456:{pid}")
                a, b = run(ts, {"html": html}), run(flagged, {"html": html})
                if any(a[k] != b[k] for k in b):
                    errs.append(f"M457:{pid}")
        return errs

    bad = run_meta(dataset_ctx, "blank_rule", layout_pids, _check_pid, item_id=lambda pid: (pid, ""))
    assert not bad, f"{len(bad)} blank-rule failures, e.g. {bad[:5]}"
