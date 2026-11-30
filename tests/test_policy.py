"""The named policy value and the frozen compatibility table (`omni_parse_bench/policy.py`).

Refactor step 2: no verdict moves. Every old switch combination kept for compatibility maps to a fixed state,
with the release path (all on) one of them; the policy value equals what the switches say."""

import dataclasses

import pytest

from omni_parse_bench import chain, policy, switches

ALL = sorted(switches.SWITCHES)


def _state_under(spec: str | None, monkeypatch) -> dict[str, bool]:
    if spec is None:
        monkeypatch.delenv("OPB_SWITCHES", raising=False)
    else:
        monkeypatch.setenv("OPB_SWITCHES", spec)
    return switches.state()


def test_the_switch_names_are_frozen():
    # adding or removing a switch must update the compatibility table on purpose
    assert tuple(sorted(switches.SWITCHES)) == policy.SWITCH_NAMES


def test_every_compat_row_has_the_state_it_names(monkeypatch):
    for spec, expect in policy.COMPAT_TABLE.items():
        got = _state_under(spec, monkeypatch)
        assert got == expect(), spec


@pytest.mark.parametrize("name", ALL)
def test_each_switch_alone_from_none_and_off_from_all(name, monkeypatch):
    only = _state_under(name, monkeypatch)
    assert [n for n, v in only.items() if v] == [name]
    # `none` then `name`: only that one; `all` then `-name`: every other one
    mixed = _state_under(f"none,{name}", monkeypatch)
    assert mixed == only
    rest = _state_under(f"all,-{name}", monkeypatch)
    assert [n for n, v in rest.items() if not v] == [name] + []


def test_the_release_path_is_all_on_and_the_default_is_unchanged(monkeypatch):
    assert policy.release_state() == _state_under("all", monkeypatch)
    assert all(policy.release_state().values())
    # this step does not change defaults
    assert switches.DEFAULT_ON is False
    assert not any(_state_under(None, monkeypatch).values())


def test_pinned_beats_every_other_source(monkeypatch):
    monkeypatch.setenv("OPB_SWITCHES", "none")
    with switches.pinned(osa=True), switches.set_all(False), switches.using(osa=False):
        assert switches.on("osa")
    with switches.pinned(osa=False), switches.set_all(True):
        assert not switches.on("osa")
        assert switches.on("tokens")


def test_unknown_names_stay_errors(monkeypatch):
    monkeypatch.setenv("OPB_SWITCHES", "nope")
    with pytest.raises(ValueError, match="unknown switch"):
        switches.state()


def test_policy_is_immutable_hashable_and_equals_the_rules_in_force():
    p = policy.current()
    assert isinstance(p.rules, frozenset)
    assert p.rules == chain.rules_now()
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.rules = frozenset()  # type: ignore[misc]
    assert hash(p) == hash(policy.Policy(chain.rules_now()))
    with switches.set_all(True):
        assert policy.current().rules == frozenset(chain.CHAIN_RULES)
    assert policy.current().rules == chain.rules_now()
