"""Dataset-mode @every_real_test checks from test_img_text.py."""

from __future__ import annotations

import math

from metamorphic.common import escaped, every_real_test, passes, text_strings
from metamorphic.test_page_guards import BROKEN_END, MATH, RUN

from omni_parse_bench.scorers.unit_tests import no_excess

from ._helpers import run_meta


@every_real_test(
    {"M426": "text strings", "M427": "text strings"},
    note="each text string of the real text, order, repeat and table_cell tests, as a page's full text, "
    "passes written once in the body and m times in `img-text`, and fails written m times in the "
    "body",
)
def test_every_real_text_string_is_free_in_img_text_and_counted_in_the_body(dataset_ctx, sample_pools):
    """Each text string of the loaded text, order, repeat and table_cell tests, as a page's full
    text, passes when it is written once in the body and m times in `<p class="img-text">` paragraphs,
    and fails when it is written m times in the body. [M426, M427]
    Why it matters for a score: as above, over the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for x in text_strings(t.params):
            w = no_excess.words(x)
            if not w or any(d in x for d in MATH) or BROKEN_END.search(x):
                continue
            m = math.ceil(2 * RUN / len(w)) + 1  # a run of RUN words twice, without overlap
            gold_p = no_excess.NoExcessRepeats(x, RUN)
            body = f"<p>{escaped(x)}</p>"
            if (
                passes(gold_p, body + "".join(f'<p class="img-text">{escaped(x)}</p>' for _ in range(m)))
                is not True
            ):
                errs.append(f"{t.id}:img-text:{x[:40]}")
            if passes(gold_p, body * m) is not False:
                errs.append(f"{t.id}:body:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "img_text_free", sample_pools.tests, _check)
    assert not bad, f"{len(bad)} cases break, e.g. {bad[:5]}"
