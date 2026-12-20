"""Dataset-mode @every_real_test checks from test_struck_text.py."""

from __future__ import annotations

import re

from metamorphic.common import answer_page, every_real_test, passes

from omni_parse_bench.scorers.unit_tests import schema

from ._helpers import run_meta


@every_real_test(
    {"M265": "present tests"},
    note="every real text test also passes a page that writes its answer with struck words",
)
def test_every_real_text_test_ignores_struck_words_around_its_answer(dataset_ctx, sample_pools):
    """Every real text test passes on its answer page with a struck run written before and after it. [M265]
    Why it matters for a score: as above, over the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        if not isinstance(t.params, schema.Present):
            return []
        page = answer_page(t.params)
        if re.search(r"<\s*(?:s|del|strike)\b", page):
            return []
        marked = f"<p><s>zz</s></p>{page}<p><del>qq 9</del></p>"
        return [t.id] if passes(t.params, page) and not passes(t.params, marked) else []

    bad = run_meta(dataset_ctx, "struck_words_around", sample_pools.text, _check)
    assert not bad, f"{len(bad)} tests fail with struck words around the answer: {bad[:6]}"


@every_real_test(
    {"M349": "present tests"},
    note="every real present test also passes a page that adds struck runs holding a box and an image",
)
def test_every_real_present_test_ignores_struck_boxes_around_its_answer(dataset_ctx, sample_pools):
    """Every real present test passes on its answer page with struck runs holding a checkbox and an image
    written before and after it, whenever it passed on the answer page. [M349]
    Why it matters for a score: as above, over the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        if not isinstance(t.params, schema.Present):
            return []
        page = answer_page(t.params)
        if re.search(r"<\s*(?:s|del|strike)\b", page):
            return []
        marked = f'<p><del><input type="checkbox"/> zz</del></p>{page}<p><s>qq <img alt="mark"></s></p>'
        return [t.id] if passes(t.params, page) and not passes(t.params, marked) else []

    bad = run_meta(dataset_ctx, "struck_boxes_around", sample_pools.text, _check)
    assert not bad, f"{len(bad)} tests fail with struck boxes around the answer: {bad[:6]}"
