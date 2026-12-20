"""Dataset-mode @every_real_test checks from test_numbers.py."""

from __future__ import annotations

from metamorphic.common import escaped, every_real_test, passes
from metamorphic.test_quantities_and_numbers import one_digit_changed, one_digit_glued, one_separator_changed

from ._helpers import run_meta


@every_real_test("number")
def test_every_real_number_test_fails_on_every_changed_or_glued_digit(dataset_ctx, sample_pools):
    """Every real number test fails with any digit of its number changed, or a digit glued on. [M12a, M12b]
    Why it matters for a score: as for M12a and M12b, over the sampled real tests."""

    def _check(t, _state) -> list[str]:
        s = t.params.content.text
        return [
            f"{t.id}:{s}->{pg}"
            for pg in (*one_digit_changed(s), *one_digit_glued(s))
            if passes(t.params, f"<p>{escaped(pg)}</p>")
        ]

    bad = run_meta(dataset_ctx, "number_changed_or_glued", sample_pools.number, _check)
    assert not bad, f"{len(bad)} changed numbers still pass, e.g. {bad[:8]}"


@every_real_test("number")
def test_every_real_number_test_fails_on_every_changed_separator(dataset_ctx, sample_pools):
    """Every real number test fails with any one separator of its number dropped, swapped or added. [M12c]
    Why it matters for a score: as for M12c, over the sampled real tests."""

    def _check(t, _state) -> list[str]:
        s = t.params.content.text
        return [
            f"{t.id}:{s}->{pg}"
            for pg in one_separator_changed(s)
            if passes(t.params, f"<p>{escaped(pg)}</p>")
        ]

    bad = run_meta(dataset_ctx, "number_separator_changed", sample_pools.number, _check)
    assert not bad, f"{len(bad)} changed numbers still pass, e.g. {bad[:8]}"
