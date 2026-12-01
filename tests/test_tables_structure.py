"""Characterisation of the table grid and reading seams (refactor step 8): each input maps to the exact
`Table` the code produced before the grid and the readers were moved into their own modules. Nothing here is a
new rule."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from omni_parse_bench import switches, tables

DATA = Path(__file__).parent / "data"
GOLDEN = json.loads((Path(__file__).parent / "characterisation" / "tbl_structure_golden.json").read_text())

SPECS = {
    "plain": [[("Year", 1, 1, True), ("Total", 1, 1, True)], [("2024", 1, 1, False), ("1,240", 1, 1, False)]],
    "rowspan": [[("a", 2, 1, False), ("b", 1, 1, False)], [("c", 1, 1, False)]],
    "overlap": [[("h", 1, 3, True)], [("a", 2, 1, False), ("e", 8, 1, False), ("v", 1, 1, False)],
                [("w", 1, 1, False)], [("p", 2, 2, False), ("x", 1, 1, False)]],
    "section": [[("S", 1, 1, False), ("", 1, 1, False), ("", 1, 1, False)],
                [("x", 1, 1, False), ("1", 1, 1, False), ("2", 1, 1, False)]],
    "ragged_fig": [[("a", 1, 2, False, True)], [("b", 1, 1, False), ("c", 1, 1, False), ("d", 1, 1, False)]],
    "empty": [[]],
    "blank": [[("", 1, 1, False)]],
}
HTML = {
    "surya": (DATA / "tbl_whatwg_surya_pm10.html").read_text(),
    "education": (DATA / "tbl_whatwg_education.html").read_text(),
    "mixed": "<table><thead><tr><th>A</th><th>B</th></tr></thead><tr><td "
             "rowspan=0>x<br>y</td><td>1<sup>2</sup></td></tr>"
             "<tr><td><img src=a></td></tr></table><p>t</p><table><tr><td>z</td></tr></table>",
}


@pytest.mark.parametrize("whatwg", [False, True])
@pytest.mark.parametrize("name", sorted(SPECS))
def test_grid_of_specs(name, whatwg):
    t = tables._grid([list(r) for r in SPECS[name]], whatwg)
    assert (None if t is None else repr(tuple(t))) == GOLDEN[f"{name}/{whatwg}"]


@pytest.mark.parametrize("cfg", ["default", "all"])
@pytest.mark.parametrize("name", sorted(HTML))
def test_parse_of_html(name, cfg):
    tables.parse.cache_clear()
    with switches.set_all(cfg == "all"):  # each config pinned, whatever OPB_SWITCHES says
        ts = tables.parse(HTML[name])
    assert repr(tuple(tuple(t) for t in ts)) == GOLDEN[f"html:{name}/{cfg}"]


def _readings() -> dict:
    out = {}
    for name, h in HTML.items():
        for cfg in ("default", "all"):
            tables.parse.cache_clear()
            with switches.set_all(cfg == "all"):
                for i, t in enumerate(tables.parse(h)):
                    for c in sorted(t.text):
                        out[f"{name}/{cfg}/{i}/{c}"] = repr(
                            [sorted(tables.heading(t, c, d)) for d in ("up", "down", "left", "right")])
                        out[f"{name}/{cfg}/{i}/{c}/ab"] = repr((tables.above(t, c), tables.beside(t, c),
                                                               tables.section(t, c),
                                                               tables.section(t, c, lambda s: True),
                                                               tables.spanning_rows(t, c)))
    return out


def test_readers_off_the_grid():
    got = _readings()
    assert json.dumps(got, sort_keys=True) == json.dumps(GOLDEN["readings"], sort_keys=True)
