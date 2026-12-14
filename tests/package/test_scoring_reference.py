"""The scoring reference (docs/scoring) is checked against the code.

Every rules table in those pages is generated from the cases in tests/scoring_probes (`render.py`), and each
case states what it expects (a mark I, B or P, or a reading). These tests run every case in a clean subprocess
and fail when:

- a case no longer gives what it claims (the page would now say something false);
- the record `tests/scoring_probes/observed.txt` differs from a fresh run (a why or a reading changed);
- a page's generated tables differ from what the record renders to (edited by hand, or not rewritten);
- a page cites `(case label)` for a label that does not exist, or a table id is missing from its page.

After a deliberate scorer change, update the cases that changed (mark, expectation, rule) and the prose that
cites them, then rewrite the record and the tables:

    python tests/package/test_scoring_reference.py --regenerate
    # (the same as: python tests/scoring_probes/render.py --write)
"""

import difflib
import functools
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # also run as a script, so no `support` import
sys.path[:0] = [str(ROOT / "tests" / "scoring_probes")]

render = importlib.import_module("render")
cited = importlib.import_module("cases").cited

REGENERATE = "python tests/package/test_scoring_reference.py --regenerate"


@functools.cache
def fresh() -> str:
    record, err, code = render.record_in_subprocess()
    assert code == 0 and not err.strip(), f"the cases exited {code} or wrote to stderr:\n{err[-2000:]}"
    return record


def expected_case_flips() -> set[str]:
    """The labels of the cases tests/expected_flips.txt lists (`<this file>::case:<label>`);
    the cases whose recorded result is expected to differ in that run."""
    prefix = "tests/package/test_scoring_reference.py::case:"
    lines = (ROOT / "tests" / "expected_flips.txt").read_text().splitlines()
    return {x.split("#")[0].strip().removeprefix(prefix) for x in lines if x.startswith(prefix)}


def test_every_case_still_gives_what_it_claims():
    bad = render.broken(render.load(), fresh())
    if flips := expected_case_flips():
        named = {line.split("`")[1]: line for line in bad}
        held = sorted(flips - set(named))
        assert not held, f"listed as expected flips but they still hold: {held}"
        bad = [line for label, line in named.items() if label not in flips]
    assert not bad, (
        "A scorer change made these documented claims false. Update each case (mark, "
        f"expectation, rule) and the prose that cites it, then run {REGENERATE}:\n  " + "\n  ".join(bad)
    )


def test_the_record_is_up_to_date():
    want, got = render.parse(render.OBSERVED.read_text(encoding="utf-8")), render.parse(fresh())
    if flips := expected_case_flips():
        moved = {
            k
            for t in want.keys() | got.keys()
            for k in want.get(t, {}).keys() | got.get(t, {}).keys()
            if want.get(t, {}).get(k) != got.get(t, {}).get(k)
        }
        same = sorted(flips - moved)
        assert not same, f"listed as expected flips but their record did not change: {same}"
        want = {t: {k: v for k, v in x.items() if k not in flips} for t, x in want.items()}
        got = {t: {k: v for k, v in x.items() if k not in flips} for t, x in got.items()}
    hunks = []
    for t in sorted(set(want) | set(got)):
        if want.get(t) != got.get(t):
            a = [f"{k}\t{' | '.join(v)}" for k, v in want.get(t, {}).items()]
            b = [f"{k}\t{' | '.join(v)}" for k, v in got.get(t, {}).items()]
            d = difflib.unified_diff(a, b, f"observed.txt [{t}]", f"now [{t}]", lineterm="", n=0)
            hunks.append("\n".join(d))
    assert not hunks, (
        f"The recorded results changed; check the pages that show them, then run {REGENERATE}:"
        "\n\n" + "\n\n".join(hunks)
    )


def test_the_pages_show_the_record():
    pages = render.load()
    made = render.blocks(pages, render.OBSERVED.read_text(encoding="utf-8"))
    stale = []
    for page, blocks in made.items():
        text = (render.DOCS / page).read_text(encoding="utf-8")
        new, odd = render.rewrite(text, blocks)
        assert not odd, f"{page}: generated blocks missing or unknown: {odd}"
        if new != text:
            stale.append(page)
    assert not stale, (
        f"These pages' generated tables are out of date (edited by hand?); run {REGENERATE}: {stale}"
    )


def test_every_cited_case_exists():
    labels = {c.label for tables, _ in render.load().values() for t in tables for c in t.cases}
    pages = [*render.DOCS.glob("*.md"), *(render.DOCS.parent / "contributors").glob("*.md")]
    missing = [
        f"{p.name}: {x}"
        for p in sorted(pages)
        for x in cited(p.read_text(encoding="utf-8"))
        if x not in labels
    ]
    assert not missing, "These pages cite cases that do not exist:\n  " + "\n  ".join(missing)


def test_every_relation_and_case_the_cross_reference_names_exists():
    """tests/metamorphic/relation_cases.json says which documented cases a relation covers; the certificate
    lists them and each case row shows its relations (generated), so each name must be real."""
    import json
    import re

    labels = {c.label for tables, _ in render.load().values() for t in tables for c in t.cases}
    root = render.DOCS.parents[1] / "tests" / "metamorphic"
    cross = json.loads((root / "relation_cases.json").read_text(encoding="utf-8"))
    text = (root / "CERTIFICATE.md").read_text(encoding="utf-8")
    certificate = set(re.findall(r"^\| (M\d+[a-z]?) \|", text, re.M))
    assert not (bad := sorted(set(cross) - certificate)), f"relations the certificate does not state: {bad}"
    named = {c for v in cross.values() for c in v}
    assert not (gone := sorted(named - labels)), f"cases that do not exist: {gone}"


def test_every_blind_spot_bullet_cites_a_case_or_says_it_has_none():
    """A `## Blind spots` bullet shows its blind spot as a case, or says `No case` and why."""
    import re

    bare = []
    for page in sorted(render.DOCS.glob("*.md")):
        text = page.read_text(encoding="utf-8")
        for m in re.finditer(r"(^## Blind spots\n|^Blind spots[^\n]*:\n)(.*?)(?=^## |\Z)", text, re.S | re.M):
            for bullet in re.split(r"\n(?=- \*\*)", m[2]):
                flat = re.sub(r"\s+", " ", bullet)
                shown = re.search(r"\bcases? `?[a-z]", flat) or "No case" in flat or "no case" in flat
                if bullet.lstrip().startswith("- **") and not shown:
                    bare.append(f"{page.name}: {flat[:70]}")
    assert not bare, "These blind spots have no case (or 'No case: why'):\n  " + "\n  ".join(bare)


def test_the_blind_spots_listed_in_the_readme_are_blind():
    marks = {c.label: c.mark for tables, _ in render.load().values() for t in tables for c in t.cases}
    text = (render.DOCS / "README.md").read_text(encoding="utf-8")
    section = text.split("## What the tests cannot see", 1)[1].split("\n## ", 1)[0]
    wrong = [x for x in cited(section) if marks.get(x) != "B"]
    assert not wrong, f"README.md lists these as blind spots, but their cases are not marked B: {wrong}"


if __name__ == "__main__":
    if sys.argv[1:] != ["--regenerate"]:
        print(__doc__)
        sys.exit(2)
    sys.exit(render.write())
