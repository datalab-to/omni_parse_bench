"""The empty-output gate fires when the output holds only blanks (Zs, NBSP, NNBSP, line breaks) and
Cf invisibles (ZWSP, SHY, ...):
a negative test then fails (Zs/Zl/Zp, Cc and Cf, read after the reader); a NUL reads as U+FFFD
(visible), so it is not empty."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold

H = "Johnathan Quincy Smithers"
TEST = {
    "id": "a",
    "test_type": "present",
    "output_type": "html",
    "derivation": "authored",
    "tags": [],
    "args": {"content": {"text": H, "max_diffs": 0}},
    "settings": {"absent": True},
}


@pytest.mark.parametrize(
    "html",
    [
        " ",
        "<p>​</p>",
        "<p>\xa0</p>",
        "<p> </p>",
        "<p>\xad</p>",
        "<p>&nbsp;&nbsp;</p>",
        "<br>",
        "⁠",
        "﻿",
        "<p>​ \xa0<br>\xad</p>",
    ],
)
def test_an_output_of_only_blanks_and_invisibles_is_empty(html):
    assert score({"html": html}, gold.parse("p", {"tests": [TEST]}))[0].result == "pass"  # nothing written


@pytest.mark.parametrize("html", ["<p>\x00</p>", "<p>&#0;</p>"])
def test_a_nul_is_visible_so_not_empty(html):
    assert score({"html": html}, gold.parse("p", {"tests": [TEST]}))[0].result == "pass"
