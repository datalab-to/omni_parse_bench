"""Build a test's `args` and `settings` the way the schema declares them (`scorers/unit_tests/schema.py`):
a role the type declares goes in `args`, a value role as `{"value": v}`; everything else is a
setting. Test builders pass what they mean and get the schema's form, so a builder never spells the split."""

from typing import Any

from omni_parse_bench.scorers.unit_tests import tests as _tests

# Types whose content carries no edit budget (the loader refuses `max_diffs` on them).
_NO_BUDGET = frozenset({"format", "no_invented_text", "no_excess_repeats"})

# Args every type takes (`equiv`: a declared equivalence class of the claim).
_ANY_TYPE_ARGS = frozenset({"equiv"})

# A role the schema names otherwise: a blank field's claim is its `label`; a near-empty page's limit is `max`.
_RENAMED = {"blank_field": {"content": "label"}, "page_near_empty": {"max_cells": "max", "max_chars": "max"}}


def placed(test_type: str, args: dict[str, Any], settings: dict[str, Any] | None) -> dict[str, Any]:
    """`{"args": ..., "settings": ...}` for a raw test dict of `test_type`."""
    roles = set(_tests.ARG_ROLES.get(test_type, ()))
    renamed = _RENAMED.get(test_type, {})
    args = {renamed.get(k, k): v for k, v in args.items()}
    settings = {renamed.get(k, k): v for k, v in (settings or {}).items()}
    a: dict[str, Any] = {}
    s: dict[str, Any] = dict(settings or {})
    for k, v in list(s.items()):
        if k in roles or k in _ANY_TYPE_ARGS:
            a[k] = v
            del s[k]
    for k, v in args.items():
        if k in roles or k in _ANY_TYPE_ARGS or not roles:
            if test_type in _NO_BUDGET and isinstance(v, dict) and v.get("max_diffs") == 0:
                v = {kk: vv for kk, vv in v.items() if kk != "max_diffs"}
            a[k] = v
        else:
            s[k] = v
    a = {k: {"value": v} if k in _tests._VALUE_ROLES and not isinstance(v, dict) else v for k, v in a.items()}
    return {"args": a, "settings": s}
