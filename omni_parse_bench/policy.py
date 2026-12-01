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

`MEASUREMENT` (switches only asked for by name, never part of `all`) is empty. Names are those of
`SWITCH_NAMES`; an unknown name stays a `ValueError` (environment) or `KeyError` (API).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import switches

# Every switch, frozen: adding or removing one is a compatibility decision, so `tests/test_policy.py` fails
# until this tuple and the table below say what the old combinations now mean.
SWITCH_NAMES: tuple[str, ...] = (
    "alt_text_out", "anchor_wrap_joined", "break_free", "bullet_free", "cell_windows", "chain",
    "cjk_latin_space", "dash_signs", "digit_exact", "digit_runs", "final_sigma", "fullwidth_marks",
    "glue_edges", "gold_glued_units", "gold_marks_kept", "label_order", "leading_dot", "mark_space",
    "marks_compared", "marks_free", "math_across_markup", "math_spans", "number_on_chain", "order_own_diffs",
    "osa", "qty_atomic", "qty_space_free", "qty_spaced_suffix", "qty_suffix_across_sup", "quantity_spec",
    "region", "region_blank", "region_bullet", "region_underscore", "row_windows", "separator_dash",
    "space_charged", "space_charged_words", "space_one_sided", "stray_lt", "sup_digits", "sup_exponent",
    "table_grid_whatwg", "table_html5_parse", "table_newline_space", "table_section_own_cells", "text_fold",
    "tokens", "unit_after_number", "unit_exponent_dash", "visibility", "window_edges", "word_edges",
    "wrap_edge", "wrap_flat", "wrap_free",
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


# Scoped locator options. A locator (a `verbatim` anchor, the label of a blank field) ends at a token edge and
# is LOCATED, not scored, so it reads the chain's rules minus a few; the rules left out are an explicit option
# of the adapter, not a set expression at each call site. They stay when the switches go: they are a narrower
# policy, not a legacy branch.
SCOPED = "scoped"  # no seam rule: a locator never runs across a table cell or starts inside a glued word
LOCATED = "located"  # SCOPED, and a space of the gold deleted in the locator stays free (R4)
# the blank-field label: keeps `cell_windows`, no glue edge, a gold space deleted stays free (R4)
ANCHORED = "anchored"
LOCATOR_OPTIONS: Mapping[str, frozenset[str]] = {
    SCOPED: frozenset({"cell_windows", "glue_edges"}),
    LOCATED: frozenset({"cell_windows", "glue_edges", "space_charged", "space_charged_words"}),
    ANCHORED: frozenset({"glue_edges", "space_charged", "space_charged_words"}),
}


def locator_rules(option: str, policy: Policy | None = None) -> frozenset[str]:
    """The chain rules a locator reads under the named option: the rules in force (or `policy`'s) minus the
    rules the option leaves out. Identical to the set expression it replaces."""
    if option not in LOCATOR_OPTIONS:
        raise KeyError(f"unknown locator option {option!r}; known: {sorted(LOCATOR_OPTIONS)}")
    return (current() if policy is None else policy).rules - LOCATOR_OPTIONS[option]
