"""Gate 1, row B9: a verbatim test finds its anchors under the one fold the page is read with: a
respelled anchor
(spacing, `&nbsp;`, markup, case, a line break) gives the verdict the printed one gives (a blank
field passes, a filled
one fails); and an anchor whose word is broken at a line end is found under the joined
reading only (`Date of selfaware birth:` in `Date of self-<br>aware birth:`, never `Date of self
aware birth:`).
Cases from tests/scorers/test_verbatim.py::test_an_anchor_is_found_under_fold_and_only_there and
metamorphic/test_verbatim.py::test_an_anchor_is_found_however_it_is_spaced_or_styled."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold

pytestmark = pytest.mark.row("B9")

DOB, POB = "Date of birth:", "Place of birth:"


def verdict(html: str, start: str | None = DOB, end: str | None = POB, content: str | None = None) -> bool:
    args = {r: {"text": x, "max_diffs": 0} for r, x in (("start", start), ("end", end)) if x is not None}
    if content is not None:
        args["content"] = {"text": content, "max_diffs": 0}
    tests = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "verbatim",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    return score({"html": html}, tests)[0].result == "pass"


def form(dob: str = DOB, pob: str = POB, value: str = "") -> str:
    return f"<p>Name: Ann Lee</p><p>{dob} {value}</p><p>{pob} Paris</p>"


RESPELLED = [
    "DATE OF BIRTH:",
    "Date  of  birth:",
    "Date&nbsp;of&nbsp;birth:",
    "<b>Date</b> of birth:",
    "Date of<br>birth:",
    "date of birth:",
]


@pytest.mark.parametrize("dob", RESPELLED)
@pytest.mark.parametrize("pob", [POB, "PLACE OF BIRTH:", "<i>Place</i> of birth:", "Place of<br>birth:"])
def test_gate1_B9_a_respelled_anchor_keeps_the_verdict_of_the_printed_one(dob, pob):
    assert verdict(form(dob, pob, ""))  # a blank field passes
    assert not verdict(form(dob, pob, "1990"))  # a filled one fails


@pytest.mark.parametrize(
    "page",
    [
        "<p>Date of self-<br>aware birth: </p><p>Place of birth:</p>",
        "<p>Date of self- aware birth: </p><p>Place of birth:</p>",
        "<p>Date of self-\naware birth: </p><p>Place of birth:</p>",
    ],
)
def test_gate1_B9_an_anchor_with_a_wrapped_word_is_found_joined_and_only_joined(page):
    assert verdict(page, "Date of selfaware birth:", POB)
    assert not verdict(page, "Date of self aware birth:", POB)


def test_gate1_B9_guard_an_unwrapped_hyphen_is_not_a_joined_word():
    page = "<p>Date of self-aware birth: </p><p>Place of birth:</p>"
    assert not verdict(page, "Date of selfaware birth:", POB)
    assert not verdict(page, "Date of self aware birth:", POB)


@pytest.mark.parametrize(
    "region, ok",
    [
        ("12 May 1990", True),
        ("<b>12</b> May 1990", True),
        # Expected-flip: decision (a), reader.md:166
        ("12<br>May 1990", False),
        ("12&nbsp;May 1990", True),
    ],
)
def test_gate1_B9_a_respelled_region_keeps_its_pass(region, ok):
    page = form(DOB, POB, region)
    assert verdict(page, DOB, POB, "12 May 1990") is ok


@pytest.mark.parametrize("region", ["12 May 1991", "13 May 1990", "12 May 19900"])
def test_gate1_B9_guard_a_changed_digit_in_the_region_fails(region):
    assert not verdict(form(DOB, POB, region), DOB, POB, "12 May 1990")


@pytest.mark.parametrize(
    "page, blank",
    [
        ("<p>Dateofbirth: </p><p>Place of birth:</p>", True),
        ("<p>Dateofbirth:</p><p>Place of birth:</p>", True),
        ("<p>Dateofbirth: 1990</p><p>Place of birth:</p>", False),
        ("<p>Dateofbirth:1990</p><p>Place of birth:</p>", False),
    ],
)
def test_gate1_B9_R4_gold_spaces_in_an_anchor_may_be_deleted_but_a_glued_value_still_fails(page, blank):
    # 'Date of birth:' ~ 'Dateofbirth:' at Words; a value glued onto the anchor is still a value (F4)
    assert verdict(page) is blank


WRAPPED_GLUED = "<p>Dateof self-<br>aware birth: </p><p>Place of birth:</p>"


def test_gate1_B9_R4_a_glued_and_wrapped_anchor_is_found_and_a_blank_region_passes():
    # gold-space deletion (`Dateof`) plus the wrap join (`selfaware`): the field is blank, so the
    # verdict is a pass
    assert verdict(WRAPPED_GLUED, "Date of selfaware birth:", POB)


@pytest.mark.parametrize("start", ["Date of self aware birth:", "Date of selfaware birth: 1990"])
def test_gate1_B9_R4_paired_negative_a_space_at_the_wrap_or_an_unwrapped_hyphen_is_not_found(start):
    assert not verdict(WRAPPED_GLUED, start, POB)


def test_gate1_B9_R4_a_filled_field_on_the_same_page_still_fails():
    filled = "<p>Dateof self-<br>aware birth: 1990</p><p>Place of birth:</p>"
    assert not verdict(filled, "Date of selfaware birth:", POB)


# ---- R20: an anchor may cut between a number and its spaced unit
R20_PAGE = "<p>Peak (795 nm) was seen</p><p>Next row</p>"


@pytest.mark.row("R20")
@pytest.mark.parametrize("page", [R20_PAGE, "<p>Peak (795nm) was seen</p>", "<p>Peak (795 nm) was seen</p>"])
def test_gate1_R20_an_end_anchor_cut_between_number_and_unit_passes(page):
    assert verdict(page, "Peak (", "nm)", "795")


@pytest.mark.row("R20")
@pytest.mark.parametrize(
    "page, content, end",
    [
        (R20_PAGE, "796", "nm)"),  # a changed digit in the content
        (R20_PAGE, "795", "mm)"),  # a changed unit letter in the end anchor
        ("<p>Peak (795 nm) was seen</p>", "759", "nm)"),
    ],
)
def test_gate1_R20_a_changed_digit_or_unit_still_fails(page, content, end):
    assert not verdict(page, "Peak (", end, content)


# ---- B9 the wrap join applies at the wrapped occurrence, not at the spaced one
TWO_SELF = "<p>self aware self-<br>aware: </p><p>Place of birth:</p>"


def test_gate1_B9_the_wrap_join_applies_at_the_second_occurrence_and_a_blank_region_passes():
    assert verdict(TWO_SELF, "self aware selfaware:", POB)


def test_gate1_B9_paired_negative_a_split_at_the_wrong_occurrence_is_not_found():
    assert not verdict(TWO_SELF, "selfaware self aware:", POB)


# ---- stop-rule class: a protected value inside verbatim content is exact at every budget
def region_verdict(page: str, content: str, k: int) -> bool:
    args = {
        "start": {"text": "Start:", "max_diffs": 0},
        "end": {"text": "End:", "max_diffs": 0},
        "content": {"text": content, "max_diffs": k},
    }
    tests = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "verbatim",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    return score({"html": page}, tests)[0].result == "pass"


@pytest.mark.row("stop-rule")
@pytest.mark.parametrize(
    "content, page",
    [
        ("10 kg", "<p>Start: 10 mg End:</p>"),
        ("10 mg", "<p>Start: 10 kg End:</p>"),
        ("5 mV", "<p>Start: 5 MV End:</p>"),
        ("5 MV", "<p>Start: 5 mV End:</p>"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_stoprule_a_changed_unit_in_verbatim_content_fails_at_every_budget(content, page, k):
    assert not region_verdict(page, content, k)


@pytest.mark.row("stop-rule")
@pytest.mark.parametrize("content", ["10 kg", "5 mV"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_stoprule_guard_the_unit_as_printed_passes(content, k):
    assert region_verdict(f"<p>Start: {content} End:</p>", content, k)
