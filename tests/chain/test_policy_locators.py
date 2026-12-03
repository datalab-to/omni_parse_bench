"""The scoped locator options (`policy.locator_rules`) equal the set expressions in the verbatim and
blank-field
locators they name: no verdict moves."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.chain import policy


def test_scoped_locator_options_equal_the_set_expressions_they_replace():
    now = chain.rules_now() - policy.PRESENT_ONLY  # a locator never reads a rule only `present` reads
    assert policy.locator_rules(policy.SCOPED) == now - {"cell_windows", "glue_edges"}
    words = {"space_charged", "space_charged_words"}
    assert policy.locator_rules(policy.LOCATED) == now - ({"cell_windows", "glue_edges"} | words)
    assert policy.locator_rules(policy.ANCHORED) == now - ({"glue_edges"} | words)


def test_scoped_options_leave_out_only_their_own_rules():
    got = policy.locator_rules(policy.SCOPED)
    assert "osa" in got and not {"cell_windows", "glue_edges"} & got and "space_charged" in got


def test_locator_option_must_be_named():
    with pytest.raises(KeyError):
        policy.locator_rules("everything")
