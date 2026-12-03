"""The scorer's policy as one named, immutable value, and the locator options.

`Policy` holds the chain rules `chain.rules_now()` reports: every rule the scorer has. A locator (a `verbatim`
anchor, the label of a blank field) is LOCATED, not scored, so it reads those rules minus a few; the rules
left out are an explicit option of the adapter (`locator_rules`), not a set expression at each call site.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    """The chain rules in force, as one immutable, hashable value."""

    rules: frozenset[str]


def current() -> Policy:
    """The policy in force: `chain.rules_now()` named."""
    from .. import chain  # imported where used: `chain.policy` already loads the chain package

    return Policy(chain.rules_now())


# Scoped locator options. A locator (a `verbatim` anchor, the label of a blank field) ends at a token edge and
# is LOCATED, not scored, so it reads the chain's rules minus a few; the rules left out are an explicit option
# of the adapter, not a set expression at each call site.
SCOPED = "scoped"  # no seam rule: a locator never runs across a table cell or starts inside a glued word
LOCATED = "located"  # SCOPED, and a space of the gold deleted in the locator stays free (R4)
# the blank-field label: keeps `cell_windows`, no glue edge, a gold space deleted stays free (R4)
ANCHORED = "anchored"
# a table_cell relation text (a heading, section, row group, neighbour) locates the cell: a blank is free both
# ways (a gold blank the output lacks, or the reverse), except between digits (`digit_runs`)
RELATION = "relation"
# the content of a verbatim region: SCOPED, and a footnote mark is content there, never free
CONTENT = "content"
# rules only a `present` claim reads (`text_claims.claim_rules`): the others match a quantity whole
PRESENT_ONLY = frozenset({"number_in_qty"})
LOCATOR_OPTIONS: Mapping[str, frozenset[str]] = {
    SCOPED: frozenset({"cell_windows", "glue_edges"}),
    LOCATED: frozenset({"cell_windows", "glue_edges", "space_charged", "space_charged_words"}),
    ANCHORED: frozenset({"glue_edges", "space_charged", "space_charged_words"}),
    CONTENT: frozenset({"cell_windows", "glue_edges", "marks_free"}),
    RELATION: frozenset({"space_charged", "space_charged_words", "space_one_sided"}),
}


def locator_rules(option: str, policy: Policy | None = None) -> frozenset[str]:
    """The chain rules a locator reads under the named option: the rules in force (or `policy`'s) minus the
    rules the option leaves out. Identical to the set expression it replaces."""
    if option not in LOCATOR_OPTIONS:
        raise KeyError(f"unknown locator option {option!r}; known: {sorted(LOCATOR_OPTIONS)}")
    return (current() if policy is None else policy).rules - LOCATOR_OPTIONS[option] - PRESENT_ONLY
