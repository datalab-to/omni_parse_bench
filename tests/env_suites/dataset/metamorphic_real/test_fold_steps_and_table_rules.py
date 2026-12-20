"""Dataset-mode @every_real_test checks from test_fold_steps_and_table_rules.py."""

from __future__ import annotations

from metamorphic.common import answer_page, every_real_test
from metamorphic.test_cross_type_invariances import absent_reads_as_present, claim_verdicts

from ._helpers import run_meta


@every_real_test(
    {"M314": "present tests"},
    note="every real text test's answer page, bare and with struck and raised runs around it",
)
def test_every_real_text_test_reads_alike_in_every_claim_family(dataset_ctx, sample_pools):
    """On the answer page of every real text test, bare and with a struck run and a raised run written around
    it, `present`, `repeat` and `order` agree on the test's text, and a number claim agrees for a bare number.
    [M314]
    Why it matters for a score: as above, over the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        if t.test_type == "absent":
            return []
        page = answer_page(t.params)
        errs: list[str] = []
        for variant in (
            page,
            f"<p><s>zz</s></p>{page}<p><del>qq 9</del><sup>x</sup></p>",
            f"<p>zz<sup>abcd efg</sup></p>{page}",
        ):
            v = claim_verdicts(t.params.content.text, variant)
            if len(set(v.values())) != 1 or not absent_reads_as_present(t.params.content.text, variant):
                errs.append(f"{t.id}:{v}")
        return errs

    bad = run_meta(dataset_ctx, "claim_family_agreement", sample_pools.text, _check)
    assert not bad, f"{len(bad)} disagreements: {bad[:6]}"
