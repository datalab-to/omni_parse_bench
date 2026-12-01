"""The scoped locator options (`policy.locator_rules`) equal the set expressions in the verbatim and
blank-field
locators they name: no verdict moves."""

import pytest

from omni_parse_bench import chain, policy, switches


@pytest.mark.parametrize("on", [True, False])
def test_scoped_locator_options_equal_the_set_expressions_they_replace(on):
    with switches.set_all(on):
        now = chain.rules_now()
        assert policy.locator_rules(policy.SCOPED) == now - {"cell_windows", "glue_edges"}
        words = {"space_charged", "space_charged_words"}
        assert policy.locator_rules(policy.LOCATED) == now - ({"cell_windows", "glue_edges"} | words)
        assert policy.locator_rules(policy.ANCHORED) == now - ({"glue_edges"} | words)


def test_scoped_options_follow_a_partial_state():
    with switches.using(cell_windows=True, glue_edges=True, space_charged=True, osa=True):
        got = policy.locator_rules(policy.SCOPED)
        assert "osa" in got and not {"cell_windows", "glue_edges"} & got and "space_charged" in got


def test_locator_option_must_be_named():
    with pytest.raises(KeyError):
        policy.locator_rules("everything")
