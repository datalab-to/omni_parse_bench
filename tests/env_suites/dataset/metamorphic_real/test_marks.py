"""Dataset-mode @every_real_test checks from test_marks.py."""

from __future__ import annotations

import unicodedata2 as unicodedata
from metamorphic.common import escaped, every_real_test, passes, text_strings
from metamorphic.test_format_marks import _lines, _sup_tag_verdicts, elsewhere

from omni_parse_bench.reading import fold
from omni_parse_bench.scorers.unit_tests import format_marks as layout_format

from ._helpers import run_meta


@every_real_test("text strings")
def test_every_real_text_string_as_a_bold_span_passes_when_bold_and_fails_when_plain(
    dataset_ctx, sample_pools
):
    """Each text string of the real tests, written alone as a bold span, passes a bold test on a
    page that sets it bold, fails that test on the plain string, and passes the negative one there. [M53]
    Why it matters for a score: the reader and the fold agree on real strings."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for x in text_strings(t.params):
            if not fold.fold_chars(x) or "$" in x:
                continue
            p = layout_format.Format(None, x, None, 0, ("bold",), ())
            if not (
                passes(p, f"<p><b>{_lines(x)}</b></p>")
                and not passes(p, f"<p>{_lines(x)}</p>")
                and (
                    x.rstrip()[-1:] in ":;"
                    or passes(
                        p._replace(marks=(), absent=("bold",)), f"<p>{_lines(x)}</p>" + elsewhere("bold")
                    )
                )
            ):
                errs.append(f"{t.id}:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "bold_span", sample_pools.tests, _check)
    assert not bad, f"{len(bad)} real strings: {bad[:6]}"


@every_real_test("text strings")
def test_every_real_text_string_before_a_script_gives_the_same_verdict_in_every_written_form(
    dataset_ctx, sample_pools
):
    """Each text string of the real tests, (without a glyph of its own) followed by the digit 2
    raised as `<sup>`, as a glyph or in maths, gives one verdict to a superscript test on the 2,
    and it is a pass. [M252]
    Why it matters for a score: the glyph and the element agree on real strings."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for x in text_strings(t.params):
            if (
                not fold.fold_chars(x)
                or "$" in x
                or "\\" in x
                or "^" in x
                or any(unicodedata.decomposition(c).startswith(("<super>", "<sub>")) for c in x)
            ):
                continue
            p = layout_format.Format(x, "2", None, 0, ("sup",), ())
            got = [passes(p, f"<p>{escaped(x)}{f}</p>") for f in ("<sup>2</sup>", "²", "$^{2}$")]
            if got != [True] * 3:
                errs.append(f"{t.id}:{x[:30]}:{got}")
        return errs

    bad = run_meta(dataset_ctx, "before_script_forms", sample_pools.tests, _check)
    assert not bad, f"{len(bad)} real strings: {bad[:6]}"


@every_real_test("text tests")
def test_every_real_text_verdict_keeps_sup_tag_spelling(dataset_ctx, sample_pools):
    """Every loaded text test treats superscript tag spellings alike in either direction. [M966]
    Why it matters for a score: the same markup equivalence holds across the loaded dataset."""
    selected = (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)
    assert selected, "no text tests loaded"

    def _check(t, _state) -> list[str]:
        verdicts = _sup_tag_verdicts(t)
        ok = verdicts[0] == verdicts[1] == verdicts[2] and verdicts[3] == verdicts[4] == verdicts[5]
        return [] if ok else [t.id]

    bad = run_meta(dataset_ctx, "sup_tag_spelling", selected, _check)
    assert not bad, bad[:6]
