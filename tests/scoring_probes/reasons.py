"""The reasons a failed test gives, as templates, and the cases that give them.

A reason names the page's own text (a quoted string), numbers and a few words that vary (a rule
name, a relation, a
block label). `template` writes each of those as `{x}`, `{n}` or a named placeholder, so a reason is one of a
fixed set of templates. `collect` runs the scoring reference's cases (it reads their record,
`observed.txt`, which
`tests/package/test_scoring_reference.py` keeps equal to a fresh run) and the page-level failures, and returns
each template with the cases that give it. The `Why it fails` tables of docs/scoring are checked against this.
"""

import collections
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OBSERVED = HERE / "observed.txt"

# A quoted string of the page: it opens after a non-word character and closes before one, so the apostrophe of
# `doesn't` is not a quote.
QUOTED = re.compile(r"""(?<!\w)(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")(?!\w)""")
RELATIONS = r"up|down|left|right|top_heading|left_heading|right_heading"
CODES = ("order", "copy", "heading")


def template(why: str) -> list[str]:
    """The templates of one why. A why that joins several reasons with `; ` gives one template each, and one
    that lists what a cell relation found (`cells matching .. found, but: ..`) keeps that opening on each."""
    why = _normalize(why)
    why = re.sub(r"(?<![\w])copy \{n\} of \{n\}: ", "", why)
    why = re.sub(r" \(and \{n\} more\)$", "", why)
    why = re.sub(r", \.\.\.", "", why)
    prefix = ""
    if why.startswith(CELLS):
        prefix, why = CELLS, why[len(CELLS) :]
    return list(dict.fromkeys(prefix + part for part in re.split(r"; (?!the output's math)", why)))


CELLS = "cells matching {x} found, but: "


def _normalize(why: str) -> str:
    why = re.sub(r"^\[([a-z_,]+)\]", lambda m: m[0] if m[1] in CODES else "[chain]", why)
    why = QUOTED.sub("{x}", why)
    why = re.sub(r"\{x\}(?:, \{x\})+", "{x}", why)
    why = re.sub(r"-?\d+(?:\.\d+)?", "{n}", why)
    why = re.sub(r"\bat (?:Id|Text|Cased|Words)$", "at {point}", why)
    why = re.sub(r"^no (?:html|blocks|markdown) output$", "no {output} output", why)
    why = re.sub(
        r"^malformed (?:html|blocks|markdown) output: .*$", "malformed {output} output: {detail}", why
    )
    why = re.sub(
        r"\bis (?:marked \{x\}|unmarked|a bullet list item), not numbered", "is {how}, not numbered", why
    )
    why = re.sub(r"\(h\{n\}\) is not (?:above|below|at the level of) ", "(h{n}) is not {relation} ", why)
    why = re.sub(r"\ba \w+ block at ", "a {label} block at ", why)
    why = re.sub(r"\ba <\S+ in a cell", "a {block} in a cell", why)
    why = re.sub(r"\((?:right|below|left|above)\) holds", "({side}) holds", why)
    why = re.sub(r"\bholds nothing where\b", "holds {x} where", why)
    why = re.sub(r"\bgold has nothing\b", "gold has {x}", why)
    why = re.sub(
        r"(?:between \{x\} and \{x\}|after \{x\} to the page end|from the page start to \{x\}|the "
        r"page) holds",
        "{where} holds",
        why,
    )
    why = re.sub(rf"(?<![\w])(?:{RELATIONS})(?=[ :]| cell)", "{relation}", why)
    return why


def page_level() -> dict[str, str]:
    """The failures that need no test type: an output the system did not give, or gave in the wrong shape.
    {name: why}, from the scorer itself."""
    from omni_parse_bench.scorers import unit_tests as U

    doc = {
        "tests": [
            {
                "id": "a",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "Hello", "max_diffs": 0}},
                "settings": {},
            }
        ]
    }
    tests = U.tests.parse("page", doc)
    return {
        "score-failed-page": U.score({}, tests)[0].why,
        "score-malformed": U.score({"html": 5}, tests)[0].why,
    }


def collect(tables_by_page: dict[str, list[str]] | None = None) -> dict[str, dict[str, list[str]]]:
    """{template: {table id: [case labels]}} for every failure the cases record, plus the page-level ones
    under the table id `page-level`."""
    out: dict[str, dict[str, list[str]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    table = ""
    for line in OBSERVED.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            table = line[3:]
        elif line:
            label, result, *detail = line.split("\t", 2)
            if result == "fail" and detail:
                for t in template(detail[0].replace("\\n", "\n")):
                    out[t][table].append(label)
    for name, why in page_level().items():
        for t in template(why):
            out[t]["page-level"].append(name)
    for name, why in extra().items():
        for t in template(why):
            out[t]["extra"].append(name)
    return {t: dict(v) for t, v in out.items()}


def extra() -> dict[str, str]:
    """Failures the cases do not show, from tests run on the scorer here: {name: why}."""
    from omni_parse_bench.scorers import unit_tests as U

    doc = {
        "tests": [
            {
                "id": "v",
                "test_type": "verbatim",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {
                    "content": {"text": "x", "max_diffs": 0},
                    "start": {"text": "A", "max_diffs": 0},
                    "end": {"text": "Z", "max_diffs": 0},
                },
                "settings": {},
            }
        ]
    }
    tests = U.tests.parse("page", doc)
    return {"verbatim-reopened": U.score({"html": "<p>A one A two Z</p>"}, tests)[0].why}


# ---------------------------------------------------------------------------------------- the tables

WHY = re.compile(r"(<!-- why:([a-z0-9-]+) -->\n)(.*?)(<!-- /why -->)", re.S)
SHOWN = 5  # case ids a row shows; the rest are counted


def cases_cell(labels: list[str]) -> str:
    """The `cases` cell of a row: the first `SHOWN` case ids, then how many more there are."""
    shown = ", ".join(f"`{x}`" for x in labels[:SHOWN])
    return shown + (f" (+{len(labels) - SHOWN} more)" if len(labels) > SHOWN else "")


def rows(table: str) -> list[tuple[str, str, str]]:
    """The (reason, rule, cases) cells of a why table, the first two as written and the reason unquoted."""
    out = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if (
            line.startswith("|")
            and len(cells) == 3
            and cells[0] not in ("reason",)
            and not set(cells[0]) <= set("-: ")
        ):
            out.append((cells[0].strip("`"), cells[1], cells[2]))
    return out


def cases_for(found: dict[str, dict[str, list[str]]], tmpl: str, own_tables: set[str]) -> list[str]:
    """The case ids a row of `tmpl` lists: those of the page's own tables, or, when it has none,
    every case."""
    by = found[tmpl]
    own = [x for tid in by if tid in own_tables for x in by[tid]]
    return own or [x for v in by.values() for x in v]


def write() -> int:
    """Rewrite the `cases` cell of every row of every why table in docs/; 1 when a row's reason is unknown."""
    import render

    found = collect()
    pages = render.load()
    docs = HERE.parent.parent / "docs"
    for path in sorted(docs.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        own = {
            t.id for p, (ts, _) in pages.items() if (render.DOCS / p).resolve() == path.resolve() for t in ts
        }

        def one(m: re.Match[str], own: set[str] = own) -> str:
            lines = []
            for line in m[3].splitlines():
                cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
                if (
                    line.startswith("|")
                    and len(cells) == 3
                    and cells[0].startswith("`")
                    and cells[0].strip("`") in found
                ):
                    ids = cases_for(found, cells[0].strip("`"), own)
                    line = f"| {cells[0]} | {cells[1]} | {cases_cell(ids)} |"
                lines.append(line)
            return m[1] + "\n".join(lines) + "\n" + m[4]

        new = WHY.sub(one, text)
        if new != text:
            path.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    import sys

    sys.path[:0] = [str(HERE)]
    sys.exit(write() if sys.argv[1:] == ["--write"] else print(__doc__) or 2)
