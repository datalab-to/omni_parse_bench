"""1117 11:40: a blank field whose WHOLE content is only dots or ellipses ('…', '...', any count, spaced or glued) reads as blank (the blank-field rule, apart
from the leader law: three dots in a sentence are still content)."""

import pytest

from omni_parse_bench import switches
from tests.test_verbatim import form, verdict


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize("value", ["…", "...", "..", ".", "......", ". . .", "…………", "… …", "<span>…</span>", "<p>...</p>", "·"])
def test_a_field_of_only_dots_is_blank(value):
    assert verdict(form(value)) == (True, "")


@pytest.mark.parametrize("value", ["…x", "x...", "... 5", "a … b", "…1990"])
def test_dots_with_anything_else_are_a_value(value):
    ok, _ = verdict(form(value))
    assert not ok
