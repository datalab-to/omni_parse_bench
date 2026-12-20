"""The cells, token spans, windows and budgets `chain` produces on the data rows are the pinned ones (refactor
guard).

A refactor of `chain.cells`, `chain._search` or the Mark lattice moves code, never output: a failure here is a
behavior change. Regenerate the pins only for a commit that is allowed to change output: `python
tests/chain/chain_characterisation.py --write`.
"""

import json

import chain_characterisation as cc

from omni_parse_bench import chain


def test_cells_and_windows_are_the_pinned_ones():
    pins = json.loads(cc.PINS.read_text(encoding="utf-8"))["all"]
    now = {}
    for i, row in enumerate(cc.rows()):
        with chain.page_run():
            now[row["id"] + "#" + str(i)] = cc.record(row)
    changed = sorted(k for k in pins if now.get(k) != pins[k])
    assert not changed and now.keys() == pins.keys(), f"{len(changed)} rows changed, first: {changed[:5]}"
