"""The `Why it fails` tables of docs/scoring list every reason the scorer gives, once, and each is true.

The reasons are collected, not read from the source: `tests/scoring_probes/reasons.py` normalizes
the why of every
failure the scoring reference's cases record (`observed.txt`, which `test_scoring_reference.py`
keeps equal to a
fresh run), of an output that is missing or malformed, and of a few failures the cases do not show.
A reason is a
template: quoted text is `{x}`, a number `{n}`, and a few words that vary are named.
"""

import importlib
import re
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.explain  # the tables are the `[rule]` reasons of the cases

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
sys.path[:0] = [str(ROOT / "tests" / "scoring_probes")]

reasons = importlib.import_module("reasons")
render = importlib.import_module("render")


def blocks() -> list[tuple[Path, str, str]]:
    """Every why block of the docs: (page, name, body)."""
    return [
        (p, m[2], m[3])
        for p in sorted(DOCS.rglob("*.md"))
        for m in reasons.WHY.finditer(p.read_text(encoding="utf-8"))
    ]


def listed() -> list[tuple[Path, str, tuple[str, str, str]]]:
    return [(p, name, row) for p, name, body in blocks() for row in reasons.rows(body)]


def slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def anchors(path: Path) -> set[str]:
    return {slug(m[1]) for m in re.finditer(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.M)}


@pytest.fixture(scope="module")
def found():
    return reasons.collect()


def test_every_reason_the_scorer_gives_is_in_exactly_one_table(found):
    count: dict[str, list[str]] = {}
    for path, name, (reason, _, _) in listed():
        count.setdefault(reason, []).append(f"{path.name}:{name}")
    missing = sorted(set(found) - set(count))
    twice = {r: where for r, where in count.items() if len(where) > 1}
    assert not missing, "reasons the scorer gives that no why table lists:\n  " + "\n  ".join(missing)
    assert not twice, f"reasons listed in more than one table: {twice}"


def test_every_listed_reason_is_one_the_scorer_gives(found):
    unknown = sorted(
        f"{p.name}:{name}: {reason}" for p, name, (reason, _, _) in listed() if reason not in found
    )
    assert not unknown, "why tables list reasons the scorer does not give:\n  " + "\n  ".join(unknown)


def test_the_name_of_a_block_is_unique_and_matches_its_page_cases():
    names = [name for _, name, _ in blocks()]
    assert len(names) == len(set(names)), (
        f"duplicate why names: {sorted(n for n in set(names) if names.count(n) > 1)}"
    )
    cases = {
        m[1].rsplit("-", 1)[0] if m[1].endswith(("-ignored", "-blind", "-penalized")) else m[1]
        for p in sorted((DOCS / "scoring").glob("*.md"))
        for m in re.finditer(r"<!-- cases:([a-z0-9-]+) -->", p.read_text(encoding="utf-8"))
    }
    assert {n for n in names if not n.startswith("readme") and n != "empty-output"} <= cases


def test_every_type_page_has_a_why_block():
    pages = {p for p, _, _ in blocks()}
    missing = [
        p.name
        for p in sorted((DOCS / "scoring").glob("*.md"))
        if re.search(r"<!-- cases:", p.read_text(encoding="utf-8")) and p not in pages
    ]
    assert not missing, f"type pages without a <!-- why:NAME --> block: {missing}"


def test_every_rule_link_reaches_a_heading():
    bad = []
    for path, name, (_, rule, _) in listed():
        links = re.findall(r"\]\(([^)]+)\)", rule)
        if not links:
            bad.append(f"{path.name}:{name}: no link in {rule!r}")
        for link in links:
            target, _, frag = link.partition("#")
            page = (path.parent / target).resolve() if target else path
            if not page.exists() or (frag and frag not in anchors(page)):
                bad.append(f"{path.name}:{name}: {link}")
    assert not bad, "rule links that reach no heading:\n  " + "\n  ".join(bad)


def test_the_cases_column_is_current(found):
    pages = render.load()
    bad = []
    for path, name, (reason, _, cell) in listed():
        own = {
            t.id for p, (ts, _) in pages.items() if (render.DOCS / p).resolve() == path.resolve() for t in ts
        }
        if reason in found:
            want = reasons.cases_cell(reasons.cases_for(found, reason, own))
            if cell != want:
                bad.append(f"{path.name}:{name}: {reason}\n    has {cell}\n    want {want}")
    assert not bad, (
        "stale cases cells; run python tests/scoring_probes/reasons.py --write:\n  " + "\n  ".join(bad)
    )


def test_every_cited_case_gives_its_reason(found):
    bad = []
    for path, name, (reason, _, cell) in listed():
        if reason not in found:
            continue
        gives = {x for v in found[reason].values() for x in v}
        bad += [
            f"{path.name}:{name}: {x} does not give {reason!r}"
            for x in re.findall(r"`([^`]+)`", cell)
            if x not in gives
        ]
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize(
    "why, want",
    [
        (
            "[chain] 'Alpha' not found within 0 edits at Words",
            ["[chain] {x} not found within {n} edits at Words"],
        ),
        (
            "[word_edges,wrap_edge] 'Alpha' not found within 1 edits at Cased",
            ["[chain] {x} not found within {n} edits at Cased"],
        ),
        (
            "cells matching '5' found, but: up 'a' doesn't match 'b' (1 edits, 0 allowed); no right cell",
            [
                "cells matching {x} found, but: {relation} {x} doesn't match {x} ({n} edits, {n} allowed)",
                "cells matching {x} found, but: no {relation} cell",
            ],
        ),
        (
            "copy 2 of 3: between 'a' and 'b' holds nothing where the gold has 'c' (max_diffs "
            "0) (and 1 more)",
            ["{where} holds {x} where the gold has {x} (max_diffs {n})"],
        ),
        (
            "equation not found (3 symbols; the output's math has 5)",
            ["equation not found ({n} symbols; the output's math has {n})"],
        ),
    ],
)
def test_the_normalizer(why, want):
    assert reasons.template(why) == want
