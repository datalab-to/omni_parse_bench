"""The regression sweep as a tracked check (tools/sweep.py): its 37-item named checklist
(`check_known_42`) is a strict xfail per
open item, . An item that passes is a fixed defect (it must be removed from OPEN: its xfail fails
the moment it is fixed); a new
item that fails and is not listed here fails the test. The full matrix (12,236 evals) runs on each tip:
    uv run python tools/sweep.py --out current.json --compare previous_tip.json"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))
import sweep

# checklist ids of the open defects; remove an id when it is fixed
OPEN: dict[str, str] = {
    **dict.fromkeys(["c11_verbatim_glued_frac"], "open"),
    **dict.fromkeys(["c08_blank_field_p_under_latex"], "open"),
    "c10_format_edges": "open",
    # Expected-flip: decision (a): `c17_row_groups_3dot_unit` now holds (a 1-3 letter unit is case-exact)
    **dict.fromkeys(["c18_no_excess_struck_mark"], "open"),
    # an id of a fix not yet in this tip: when it lands the strict test fails: remove the id
    # Expected-flip: decision (a): `c05_tc_locators_unit_case` now holds (`nm` vs `NM` fails at every budget)
    "c24_ufe58_neg_num": "open",
    "c19_tc_empty_vs_bf_dagger": "open",
    "c13_latex_p9_implicit_mul": "open",
}
RESULTS = sweep.check_known_42()


def test_the_checklist_is_the_37_items_the_ledger_tracks():
    assert len(RESULTS) == 37, sorted(RESULTS)
    assert set(OPEN) <= set(RESULTS), (
        f"an OPEN id that is not a checklist item: {sorted(set(OPEN) - set(RESULTS))}"
    )


@pytest.mark.parametrize("cid", sorted(RESULTS))
def test_a_checklist_item_holds_or_is_listed_open(cid):
    ok = RESULTS[cid]["ok"]
    if cid in OPEN:
        assert not ok, f"{cid} now holds: remove it from OPEN"
    else:
        assert ok, f"{cid}: a regression (not listed open): {RESULTS[cid].get('detail')}"
