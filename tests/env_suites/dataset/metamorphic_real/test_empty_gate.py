"""Dataset-mode @every_real_test checks from test_empty_gate.py."""

from __future__ import annotations

from metamorphic.common import every_real_test, text_strings

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests import tests as gold

from ._helpers import run_meta

BLANK = {
    "id": "blank",
    "test_type": "page_near_empty",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {},
    "settings": {"max_chars": 20},
}


KINDS = [k for k in views.LABELS if k != "text"]
# What an output that writes nothing looks like: no html, white space, invisible format characters,
# markup with
# no text, an image alone (its description is not read).


def raw(kind: str, x: str, i: str = "a") -> dict:
    """One negative test of the string `x` (a layout_absent test of `x`'s first kind, for the third kind)."""
    base = {"id": i, "derivation": "authored", "tags": [], "output_type": "html"}
    if kind == "absent":
        return base | {
            "test_type": "present",
            "args": {"content": {"text": x, "max_diffs": 0}},
            "settings": {"absent": True},
        }
    if kind == "no_excess_repeats":
        return base | {
            "test_type": "no_excess_repeats",
            "args": {"content": {"text": x, "max_diffs": 0}, "min_run": 16},
            "settings": {},
        }
    return base | {
        "test_type": "layout_absent",
        "output_type": "blocks",
        "args": {},
        "settings": {"kinds": [KINDS[len(x) % len(KINDS)]]},
    }


def empty_pred(html: str, kind: str) -> dict:
    return {"html": html, "blocks": []}


def loadable(kind: str, x: str) -> bool:
    """Whether the loader takes `x` as the text of this negative test (no_excess_repeats refuses a
    script written
    without spaces, or text with no word)."""
    try:
        gold.parse("p", {"tests": [raw(kind, x)]})
    except ValueError:
        return False
    return True


def verdict(kind: str, x: str, pred: dict, blank: bool = False, limit: int = 20) -> tuple[bool, str]:
    near = BLANK | {"settings": {"max_chars": limit}}
    r = {
        r.id: r for r in score(pred, gold.parse("p", {"tests": [raw(kind, x), *([near] if blank else [])]}))
    }["a"]
    return r.result == "pass", r.why


@every_real_test(
    "text strings", note="each as the text of a negative test, on a normal page and a blank one, empty output"
)
def test_every_real_text_string_passes_an_empty_output_as_a_negative_test(dataset_ctx, sample_pools):
    """Every real text string (20 or more folded characters for absent) as the text of an absent test, of a
    `no_excess_repeats` test and (for its length) of a `layout_absent` test passes an empty output on a normal
    page and on a page with a `page_near_empty` test. [M196, M197]
    Why it matters for a score: as for M196 and M197, over the dataset's own strings."""
    strings = sorted({x for t in sample_pools.tests for x in text_strings(t.params)})

    def _check(x: str, _state) -> list[str]:
        errs: list[str] = []
        for kind in ("absent", "no_excess_repeats", "layout_absent"):
            if kind == "absent" and not ops.absent_floor_ok(x):
                continue
            if not loadable(kind, x):
                continue
            pred = empty_pred("", kind)
            if not verdict(kind, x, pred)[0]:
                errs.append(f"{kind}:normal:{x[:40]}")
            if not verdict(kind, x, pred, blank=True)[0]:
                errs.append(f"{kind}:blank:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "empty_gate_negative", strings, _check, item_id=lambda x: ("-", x[:40]))
    assert strings, "no real string: the check is empty"
    assert not bad, f"{len(bad)} negative empty-gate failures, e.g. {bad[:5]}"
