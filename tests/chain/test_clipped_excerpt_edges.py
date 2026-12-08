"""Long multi-word excerpts clipped mid-word at their outer boundary.

Fixed-length benchmark excerpts (e.g. 70-character slices from `docparsing_images` or `synth_copies`)
sometimes begin or end mid-word (`"...the National Emer"`, `"...of the Govern"`, `"lish a process..."`).
Under `word_edges`, a complete parser output (`"National Emergencies"`, `"Government"`, `"establish"`)
should still match those long excerpts, while short claims (`"Total"` vs `"Totally"`, `"toxic here"`
vs `"non-toxic here"`) and all digit/quantity boundaries remain strict.
"""

from __future__ import annotations

import html

import pytest

from omni_parse_bench import chain


def found(gold: str, out: str, point: str = "Words", k: int = 0) -> bool:
    page = f"<p>{html.escape(out, quote=False)}</p>"
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [
        (
            "Economic Powers Act (50 U.S.C. 1701 et seq.) (IEEPA), the National Emer",
            "Emergency Economic Powers Act (50 U.S.C. 1701 et seq.) (IEEPA), the National Emergencies Act (50 U.S.C. 1601 et seq.)",
        ),
        (
            "(ii) to be a political subdivision, agency, or instrumentality of the Govern",
            "(ii) to be a political subdivision, agency, or instrumentality of the Government of Belarus;",
        ),
        (
            "lish a process for developing and coordinating the implementation of national",
            "establish a process for developing and coordinating the implementation of national policy",
        ),
        (
            "tions upon which such joint statement an",
            "conditions upon which such joint statement and agreement rest",
        ),
    ],
)
def test_long_clipped_excerpt_matches_complete_words(gold: str, out: str, point: str) -> None:
    assert found(gold, out, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [
        # Short claims keep strict word_edges on both ends
        ("Total", "Totally"),
        ("National Emer", "National Emergencies"),
        ("toxic here", "it is non-toxic here"),
        ("Surgeon was", "ArtSurgeon was"),
        # Long claims still enforce strict digit/quantity boundaries at outer edges
        (
            "the total amount due under section number 123",
            "the total amount due under section number 1234",
        ),
        (
            "23 is the total amount due under this section",
            "123 is the total amount due under this section",
        ),
    ],
)
def test_short_claims_and_digit_boundaries_stay_strict(gold: str, out: str, point: str) -> None:
    assert not found(gold, out, point)
