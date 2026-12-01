"""Characterisation of the closed region on the chain (`runners._chain_verbatim`, refactor step 8): each
(page, anchors, content, budget) maps to the exact verdict and reason it gave before its anchor search,
pairing, scoped reading and comparison were split into helpers. Nothing here is a new rule."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R

GOLDEN = json.loads((Path(__file__).parent / "characterisation" / "region_golden.json").read_text())
S, E = "Date of birth:", "Place of birth:"

# name -> (html, start, end, content, max_diffs)
CASES = {
    "blank": (f"<p>{S}</p><p>{E} Paris</p>", S, E, None, 0),
    "filled": (f"<p>{S} N/A</p><p>{E} Paris</p>", S, E, None, 0),
    "content": (f"<p>{S} 1 May</p><p>{E} Paris</p>", S, E, "1 May", 0),
    "content_case": (f"<p>{S} 1 may</p><p>{E} Paris</p>", S, E, "1 May", 0),
    "content_edit": (f"<p>{S} 1 Mya</p><p>{E} Paris</p>", S, E, "1 May", 1),
    "content_long": (f"<p>{S} 1 May 1985 in Rome</p><p>{E} Paris</p>", S, E, "1 May", 2),
    "table": (
        f"<table><tr><td>{S}</td><td>1 May</td></tr><tr><td>{E}</td><td>x</td></tr></table>",
        S,
        E,
        "1 May",
        0,
    ),
    "two_copies": (f"<p>{S} 1 May</p><p>{E} x</p><p>{S}</p><p>{E} y</p>", S, E, "1 May", 0),
    "three_copies": (f"<p>{S} 1</p><p>{E}</p><p>{S} 2</p><p>{E}</p><p>{S} 3</p><p>{E}</p>", S, E, "1", 0),
    "reopened": (f"<p>{S} {S} 1 May</p><p>{E} x</p>", S, E, "1 May", 0),
    "no_end": (f"<p>{S} 1 May</p>", S, E, "1 May", 0),
    "end_missing_page": (f"<p>{S} 1 May</p>", S, None, "1 May", 0),
    "start_missing": (f"<p>nothing</p><p>{E} x</p>", S, E, None, 0),
    "end_not_found": (f"<p>{S} 1</p><p>x</p>", S, E, "1", 0),
    "start_none": ("<p>Head</p><p>Body text</p><p>Place of birth: x</p>", None, E, "Head Body text", 0),
    "end_none": (f"<p>{S} a b c</p>", S, None, "a b c", 0),
    "both_none": ("<p>whole page</p>", None, None, "whole page", 0),
    "both_none_empty": ("", None, None, None, 0),
    "longer_end": (
        "<p>Table 3 rows</p><p>Table 3 (continued)</p><p>more</p>",
        "Table 3",
        "Table 3 (continued)",
        "rows",
        0,
    ),
    "longer_start": ("<p>Table 3 (continued) x</p><p>End</p>", "Table 3", "End", "(continued) x", 0),
    "wrap": ("<p>Name: self-<br>aware</p><p>Next: x</p>", "Name:", "Next:", "selfaware", 0),
    "wrap_kept": ("<p>Name: self-<br>aware</p><p>Next: x</p>", "Name:", "Next:", "self-aware", 0),
    "anchor_spaced_wrap": ("<p>Na self-<br>aware me</p><p>Next: x</p>", "self aware", "Next:", "me", 0),
    "qty_cut": ("<p>Wavelength 795 nm) was</p><p>End</p>", "Wavelength 795", "End", "nm) was", 0),
    "qty_cut_end": ("<p>Wave 12 kg then 795 nm) x</p><p>End</p>", "Wave", "795", "12 kg then", 0),
    "underscores": ("<p>Date: __/__/____</p><p>End: x</p>", "Date:", "End:", None, 0),
    "underscore_word": ("<p>Date: foo_bar</p><p>End: x</p>", "Date:", "End:", "foo_bar", 0),
    "bullets": ("<p>List:</p><ul><li>one</li><li>two</li></ul><p>End: x</p>", "List:", "End:", "one two", 0),
    "dots": ("<p>Sign: ......</p><p>End: x</p>", "Sign:", "End:", None, 0),
    "dots_only_page": ("<p>. . .</p>", None, None, None, 0),
    "ellipsis_anchor": ("<p>Sign: …</p><p>End: x</p>", "Sign:", "End:", None, 0),
    "math": ("<p>Eq: $x^2$ and $y$</p><p>End: x</p>", "Eq:", "End:", "$x^2$ and $y$", 0),
    "math_alt": ("<p>Eq: x<sup>2</sup></p><p>End: x</p>", "Eq:", "End:", "x2", 0),
    "nul": ("<p>Na\x00me: v</p><p>End: x</p>", "End:", None, None, 0),
    "unicode": ("<p>Nom: Éric</p><p>Fin: x</p>", "Nom:", "Fin:", "Éric", 0),
    "nested": (
        f"<div><p>{S}</p><table><tr><td>a</td><td>b</td></tr></table><p>{E}</p></div>", S, E, "a b", 0,
    ),
    "end_before_start": (f"<p>{E} 1</p><p>{S} 2</p>", S, E, "2", 0),
    "word_edge": ("<p>xName: v</p><p>End: x</p>", "Name:", "End:", "v", 0),
}
CONFIGS = ("all", "region")


def run(html, start, end, content, k, cfg):
    # each config pinned, whatever OPB_SWITCHES says
    with switches.set_all(cfg == "all"), switches.using(region=True):
        out = R._chain_verbatim(R.Verbatim(start, end, content, k), views.html(html))
    return [bool(out[0]), out[1]]


@pytest.mark.parametrize("cfg", CONFIGS)
@pytest.mark.parametrize("name", sorted(CASES))
def test_chain_verbatim(name, cfg):
    assert run(*CASES[name], cfg) == GOLDEN[f"{name}/{cfg}"]
