"""Typed chain options (`Policy`) and locator options (`SCOPED`, `LOCATED`, `ANCHORED`, `CONTENT`)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    """Typed chain options for locator vs scored matching.

    - `space_charged` (laws.md D3/D6): charge deleted gold blanks (False for `LOCATED`/`ANCHORED`).
    - `marks_free` (laws.md D2/D9/D11): skippable marks are free (False for `CONTENT` verbatim regions).
    - `relaxed_edges` (laws.md D8/D11): skip cut-reading edge splits (True in `ops.match` when requested).
    - `currency_join` (laws.md D14): join a currency sign and its plain number across a cell/block break.
    - `sign_join` (laws.md D13): join a sign and its plain number across a break.
    """

    space_charged: bool = True
    marks_free: bool = True
    relaxed_edges: bool = False
    currency_join: bool = False
    sign_join: bool = False


SCOPED = "scoped"
LOCATED = "located"
ANCHORED = "anchored"
CONTENT = "content"
_LOCATOR_POLICIES: dict[str, Policy] = {
    SCOPED: Policy(space_charged=True, marks_free=True),
    LOCATED: Policy(space_charged=False, marks_free=True),
    ANCHORED: Policy(space_charged=False, marks_free=True),
    CONTENT: Policy(space_charged=True, marks_free=False),
}


def locator_rules(option: str, policy: Policy | None = None) -> Policy:
    """Return the `Policy` for the named locator option."""
    if option not in _LOCATOR_POLICIES:
        raise KeyError(f"unknown locator option {option!r}; known: {sorted(_LOCATOR_POLICIES)}")
    p = _LOCATOR_POLICIES[option]
    if policy is None:
        return p
    return Policy(
        space_charged=policy.space_charged and p.space_charged,
        marks_free=policy.marks_free and p.marks_free,
        relaxed_edges=policy.relaxed_edges,
        currency_join=policy.currency_join,
        sign_join=policy.sign_join,
    )
