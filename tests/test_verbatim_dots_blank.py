"""1117 11:40: a blank field whose WHOLE content is only dots or ellipses ('…', '...', any count, spaced or
glued) reads as blank (the blank-field rule, apart
from the leader law: three dots in a sentence are still content)."""

import pytest

from omni_parse_bench import switches
from tests.test_verbatim import form, verdict


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


@pytest.mark.parametrize(
    "value", ["…", "...", "..", ".", "......", ". . .", "…………", "… …", "<span>…</span>", "<p>...</p>", "·"],
)
def test_a_field_of_only_dots_is_blank(value):
    assert verdict(form(value)) == (True, "")


@pytest.mark.parametrize("value", ["…x", "x...", "... 5", "a … b", "…1990"])
def test_dots_with_anything_else_are_a_value(value):
    ok, _ = verdict(form(value))
    assert not ok


def test_a_page_of_only_dots_with_no_anchor_is_no_blank_field():
    """1117 12:50: the 11:40 rule is for a region with an anchor; with no anchors the region is the whole page
    and a page of dots is not blank (Hunter's without-anchors test)."""
    assert not verdict("<p>.</p>", None, None)[0] and not verdict("<p>…</p>", None, None)[0]
