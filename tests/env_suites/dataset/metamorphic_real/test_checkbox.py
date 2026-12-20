"""Dataset-mode @every_real_test checks from test_checkbox.py."""

from __future__ import annotations

import html as _html
import re

from metamorphic.common import answer_page, every_real_test, passes, text_strings
from metamorphic.test_scripts_and_optional import BOX_GLYPH, UNAMBIGUOUS_CHECKED, _boxes_in, _rewrite_nth

from ._helpers import run_meta


@every_real_test(
    "text tests", note="those with a ☐ ☑ ☒ □ ✓ ✔ ✗ ✘ in a string; each box flipped in turn on the answer page"
)
def test_every_real_test_with_a_box_fails_when_one_box_of_its_answer_is_flipped(dataset_ctx, sample_pools):
    """Every real text, order, repeat and table_cell test whose strings hold a box glyph passes on
    its answer, and fails on that answer with any one of its boxes flipped (checked for unchecked),
    whatever its budget. [M256]
    Why it matters for a score: it is M256 on the boxes the tests really hold."""
    pool = [
        t
        for t in (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)
        if _boxes_in(t.params)
    ]

    def _check(t, _state) -> list[str]:
        page = answer_page(t.params)
        if not passes(t.params, page):
            return []
        n = len(BOX_GLYPH.findall(page))
        strings = text_strings(t.params)
        twice = {_html.escape(x) for x in strings if BOX_GLYPH.search(x) and strings.count(x) > 1}
        cells = [(c.start(), c.end(), c[1]) for c in re.finditer(r"<t[dh]>(.*?)</t[dh]>", page)]
        errs: list[str] = []
        for j, m in enumerate(BOX_GLYPH.finditer(page)):
            if any(a <= m.start() < b and body in twice for a, b, body in cells):
                continue
            new = "☐" if m[0] in UNAMBIGUOUS_CHECKED else "☒"
            if passes(t.params, _rewrite_nth(page, j, new)):
                errs.append(f"{t.id}:{j}/{n}")
        return errs

    bad = run_meta(dataset_ctx, "checkbox_flip", pool, _check)
    assert not bad, bad


@every_real_test(
    "text tests",
    note="those with a ☐ ☑ ☒ □ ✓ ✔ ✗ ✘ in a string; every box written as another form of its state",
)
def test_every_real_test_with_a_box_keeps_its_verdict_when_every_box_is_written_another_way(
    dataset_ctx, sample_pools
):
    """Every real text, order, repeat and table_cell test with a box glyph passes on its answer with every box
    written as another form of the same state (`⬛` for a checked box, a tick or a cross; `▢` for an unchecked
    one), as it did before. A tick and a cross keep their own mark, so a test for `✓` is not given `✗`. [M259]
    Why it matters for a score: a form's boxes are drawn with whichever glyph the model chose; it is the state
    that is read."""
    pool = [
        t
        for t in (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)
        if _boxes_in(t.params)
    ]

    def _check(t, _state) -> list[str]:
        page = answer_page(t.params)
        if not passes(t.params, page):
            return []
        other = BOX_GLYPH.sub(lambda m: "⬛" if m[0] in "☑☒" else ("▢" if m[0] in "☐□" else m[0]), page)
        return [] if passes(t.params, other) else [t.id]

    bad = run_meta(dataset_ctx, "checkbox_glyph_alias", pool, _check)
    assert not bad, bad
