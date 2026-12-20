"""Each type page of docs/scoring opens with a plain-English summary and carries the markers a site reads.

The marker names are a contract: `<!-- summary:NAME -->` right under the page's title, and `<!-- cases:..-->`
and `<!-- why:NAME -->` further down, where NAME is the page's main name (the cases markers' shared
prefix before
`-ignored`, `-blind` or `-penalized`, or their only name).
"""

import re
from pathlib import Path

from support.witness import witness_check

DOCS = Path(__file__).resolve().parents[2] / "docs"
SCORING = DOCS / "scoring"
SUFFIXES = ("-ignored", "-blind", "-penalized")
SUMMARY = re.compile(r"<!-- summary:([a-z0-9-]+) -->\n(.*?)<!-- /summary -->", re.S)


def type_pages() -> list[Path]:
    """Pages with a cases marker, apart from the index and the concept pages."""
    return [
        p
        for p in sorted(SCORING.glob("*.md"))
        if p.name != "README.md" and "<!-- cases:" in p.read_text(encoding="utf-8")
    ]


def main_name(text: str) -> str:
    names = re.findall(r"<!-- cases:([a-z0-9-]+) -->", text)
    prefixes = {n.rsplit("-", 1)[0] for n in names if n.endswith(SUFFIXES)}
    return prefixes.pop() if len(prefixes) == 1 else names[0]


def test_there_are_twenty_one_type_pages():
    assert [p.name for p in type_pages()] == [
        "alt_text.md",
        "empty_cell_ratio.md",
        "figure_text.md",
        "format.md",
        "heading_levels.md",
        "layout_absent.md",
        "layout_kind.md",
        "list_markers.md",
        "max_tables.md",
        "no_block_in_cell.md",
        "no_excess_repeats.md",
        "no_invented_text.md",
        "order.md",
        "page_near_empty.md",
        "present-absent.md",
        "present-latex.md",
        "present-number.md",
        "present-text.md",
        "repeat.md",
        "table_cell.md",
        "table_shape.md",
    ]


def test_every_type_page_opens_with_a_summary_under_its_title():
    bad = []
    for p in type_pages():
        text = p.read_text(encoding="utf-8")
        head, _, rest = text.partition("\n\n")
        m = SUMMARY.match(rest)
        if not head.startswith("# ") or not m:
            bad.append(f"{p.name}: no summary right under the title")
            continue
        body = m[2]
        bullets = re.findall(r"^- \*\*(Free|Costs an edit|Always fails):\*\* \S", body, re.M)
        if m[1] != main_name(text):
            bad.append(f"{p.name}: summary:{m[1]} but the page's name is {main_name(text)}")
        if (
            "**Passes:** " not in body
            or "**Fails:** " not in body
            or bullets != ["Free", "Costs an edit", "Always fails"]
        ):
            bad.append(f"{p.name}: the summary needs Passes, Fails and the three bullets")
    assert not bad, "\n".join(bad)


def test_the_why_block_of_a_type_page_has_its_name():
    bad = []
    for p in type_pages():
        text = p.read_text(encoding="utf-8")
        if f"<!-- why:{main_name(text)} -->" not in text or text.count("<!-- /why -->") != 1:
            bad.append(p.name)
    assert not bad, f"pages without <!-- why:NAME --> ... <!-- /why -->: {bad}"


def test_the_readme_contents_link_every_scoring_page():
    readme = (SCORING / "README.md").read_text(encoding="utf-8")
    contents = readme.split("## Contents", 1)[1].split("\n## ", 1)[0]
    missing = [
        p.name
        for p in sorted(SCORING.glob("*.md"))
        if p.name != "README.md" and f"]({p.name})" not in contents
    ]
    assert not missing, f"README contents lack: {missing}"
    for p in sorted((DOCS / "contributors").glob("*.md")):
        with witness_check(locals()):
            assert f"]({'../contributors/' + p.name})" in contents, p.name


def test_the_how_a_score_is_built_anchor_is_unique():
    heads = [
        p.name
        for p in DOCS.rglob("*.md")
        if re.search(r"^#{1,6} How a score is built$", p.read_text(encoding="utf-8"), re.M)
    ]
    assert heads == ["README.md"], heads
