"""The scorer's policy as one named, immutable value, and the frozen map from the old switch combinations to
the release path.

Nothing here changes a verdict: `Policy` holds the chain rules `chain.rules_now()` reports.

Compatibility. `switches` stays as the test and compatibility interface (`OPB_SWITCHES`, `using`, `set_all`,
`pinned`); the release path is every switch on (`release_state`, the same state as `OPB_SWITCHES=all`). Until
`switches.DEFAULT_ON` flips, the default is every switch off. The combinations kept for compatibility, each
frozen by `tests/test_policy.py`:

====================================  ===========================================  =======================
old combination                       state                                        relation to release
====================================  ===========================================  =======================
`OPB_SWITCHES` unset or empty         every switch off (`DEFAULT_ON` is False)      pre-release reading
`OPB_SWITCHES=none`                   every switch off                             pre-release reading
`OPB_SWITCHES=all`                    every switch on                              the release path
`OPB_SWITCHES=all,-NAME`              all on but NAME                              release minus one rule
`OPB_SWITCHES=none,NAME`              only NAME on                                 one rule on its own
`OPB_SWITCHES=NAME,NAME2`             NAME and NAME2 on over the default (off       rules on over the
                                      today; the default flips with DEFAULT_ON)    default
`using(...)`, `set_all(v)`            block-local override of the above            test interface
`pinned(...)`                         beats every other source inside its block    a test of an older reading
====================================  ===========================================  =======================

`MEASUREMENT` (switches only asked for by name, never part of `all`) is empty. Names are those of `SWITCH_NAMES`;
an unknown name stays a `ValueError` (environment) or `KeyError` (API).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import switches

# Every switch, frozen: adding or removing one is a compatibility decision, so `tests/test_policy.py` fails until
# this tuple and the table below say what the old combinations now mean.
SWITCH_NAMES: tuple[str, ...] = (
    "alt_text_out", "anchor_wrap_joined", "break_free", "bullet_free", "cell_windows", "chain",
    "cjk_latin_space", "dash_signs", "digit_exact", "digit_runs", "final_sigma", "fullwidth_marks",
    "glue_edges", "gold_glued_units", "gold_marks_kept", "label_order", "leading_dot", "mark_space",
    "marks_compared", "marks_free", "math_across_markup", "math_spans", "number_on_chain", "osa",
    "qty_atomic", "qty_space_free", "qty_spaced_suffix", "qty_suffix_across_sup", "quantity_spec",
    "region", "region_blank", "region_bullet", "region_underscore", "row_windows", "separator_dash",
    "space_charged", "space_one_sided", "stray_lt", "sup_digits", "sup_exponent", "text_fold", "tokens",
    "unit_after_number", "unit_exponent_dash", "visibility", "word_edges", "wrap_edge", "wrap_flat",
    "wrap_free",
)  # fmt: skip


def release_state() -> dict[str, bool]:
    """The release path: every switch on (what `OPB_SWITCHES=all` asks for), measurement switches excepted."""
    return {n: n not in switches.MEASUREMENT for n in SWITCH_NAMES}


def _all_off() -> dict[str, bool]:
    return dict.fromkeys(SWITCH_NAMES, False)


def _all_but(*names: str) -> Callable[[], dict[str, bool]]:
    return lambda: {**release_state(), **dict.fromkeys(names, False)}


def _only(*names: str) -> Callable[[], dict[str, bool]]:
    return lambda: {**_all_off(), **dict.fromkeys(names, True)}


# `OPB_SWITCHES` value (None: unset; the default is every switch off) -> the state it must give.
COMPAT_TABLE: Mapping[str | None, Callable[[], dict[str, bool]]] = {
    None: _all_off,
    "": _all_off,
    "none": _all_off,
    "all": release_state,
    "all,-alt_text_out": _all_but("alt_text_out"),
    "all,-osa,-qty_atomic": _all_but("osa", "qty_atomic"),
    "visibility,cell_windows": _only("visibility", "cell_windows"),
    "none,visibility": _only("visibility"),
    "none,all": release_state,
    "all,none": _all_off,
    "all,none,osa": _only("osa"),
}


@dataclass(frozen=True)
class Policy:
    """The chain rules in force, as one immutable, hashable value."""

    rules: frozenset[str]

def current() -> Policy:
    """The policy as the switches stand now: `chain.rules_now()` named."""
    from . import chain  # chain imports switches; the policy stays importable without it

    return Policy(chain.rules_now())
