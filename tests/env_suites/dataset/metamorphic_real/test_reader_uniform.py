"""Dataset-mode @every_real_test checks from test_reader_uniform.py."""

from __future__ import annotations

from metamorphic.common import escaped, every_real_test
from metamorphic.test_headings import _heading_vs_present

from ._helpers import run_meta


@every_real_test(
    "heading tests",
    note="each heading text on a page holding it alone, as is, with a mark, with a line break",
)
def test_every_real_heading_text_is_found_as_present_finds_it(dataset_ctx, sample_pools):
    """Every real `heading_levels` text, written on a page of that heading alone as is, with a
    footnote mark after its first word, and with a line break for its first blank, passes
    `heading_levels` exactly where `present` passes. [M528]
    Why it matters for a score: as for M528, over the dataset's own headings."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for h in t.params.headings:
            words = h.split(" ")
            for page_text in (
                escaped(h),
                escaped(h) + "<sup>1</sup>",
                (escaped(words[0]) + "<sup>1</sup> " + escaped(" ".join(words[1:])))
                if len(words) > 1
                else escaped(h),
                escaped(h).replace(" ", "<br>", 1),
            ):
                heading, present = _heading_vs_present(h, page_text)
                if heading != present:
                    errs.append(f"{t.id}:{h[:30]}:{heading}!={present}")
        return errs

    bad = run_meta(dataset_ctx, "heading_vs_present", sample_pools.headings, _check)
    assert not bad, f"{len(bad)} heading/present disagreements, e.g. {bad[:5]}"
