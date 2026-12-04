"""Every field of every cell `chain` builds, and the operation costs (substitution, gold deletion, output
insertion) on a fixed sample of cell pairs, are the pinned ones (refactor guard, stronger than
`test_chain_characterisation`).

A refactor of `chain/__init__.py` or `chain/cell_build/` moves code, never output: a failure here is a
behaviour change. Regenerate the pins only for a commit that is allowed to change behaviour: `python
tests/chain/chain_characterisation_full.py --write` (run from the repository root with PYTHONPATH set to it).
"""
from __future__ import annotations

import functools
import json

import chain_characterisation_full as full


@functools.cache
def _now() -> dict:
    return full.record_all()


def test_cells_are_the_pinned_ones():
    pins = json.loads(full.PINS.read_text(encoding="utf-8"))
    now = _now()
    assert now["fields"] == pins["fields"], "Cell fields changed: regenerate the pins if intended"
    changed = sorted(k for k in pins["cells"] if now["cells"].get(k) != pins["cells"][k])
    assert not changed and now["cells"].keys() == pins["cells"].keys(), (
        f"{len(changed)} rows changed, first: {changed[:5]}"
    )


def test_operation_costs_are_the_pinned_ones():
    pins = json.loads(full.PINS.read_text(encoding="utf-8"))["costs"]
    now = _now()["costs"]
    diff = sorted(k for k in pins if pins[k] != now[k])
    assert not diff, f"costs changed in {diff}"
