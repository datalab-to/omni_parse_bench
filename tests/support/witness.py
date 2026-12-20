"""Collect-then-assert for a test that checks many witnesses: every failing one is reported, not the first."""

from __future__ import annotations

from contextlib import contextmanager

failures: list[str] = []


@contextmanager
def witness_check(context):
    """Record a failed assertion in the block (with the loop variables in `context`) and carry on."""
    try:
        yield
    except AssertionError as exc:
        witness_note(str(exc), context)


def witness_note(message, context):
    """Record a failed witness and its case inputs."""
    values = {
        key: value
        for key, value in context.items()
        if isinstance(value, (str, int, float, bool, tuple)) and not key.startswith(("_", "@"))
    }
    if "t" in context and hasattr(context["t"], "id"):
        values["claim_id"] = context["t"].id
    failures.append(f"{message}\nWitness: {values!r}")


def witness_take():
    """Return and clear the recorded failures (a law runner reports them itself)."""
    taken = failures.copy()
    failures.clear()
    return taken
