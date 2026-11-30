"""The cells, token spans, windows and budgets `chain` produces on the data rows are the pinned ones (refactor guard).

A refactor of `chain.cells`, `chain._search` or the Mark lattice moves code, never output: a failure here is a behaviour change.
Regenerate the pins only for a commit that is allowed to change output: `python tests/chain_characterisation.py --write`.
"""
from __future__ import annotations

import json

import pytest

import chain_characterisation as cc


@pytest.mark.parametrize("config", sorted(cc.CONFIGS))
def test_cells_and_windows_are_the_pinned_ones(config):
    pins = json.loads(cc.PINS.read_text(encoding="utf-8"))[config]
    with cc.CONFIGS[config]():
        now = {r["id"] + "#" + str(i): cc.record(r) for i, r in enumerate(cc.rows())}
    changed = sorted(k for k in pins if now.get(k) != pins[k])
    assert not changed and now.keys() == pins.keys(), f"{len(changed)} rows changed, first: {changed[:5]}"
