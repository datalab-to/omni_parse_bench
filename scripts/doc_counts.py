"""The counts the docs quote (tests, pages, tests per type, shares), generated from the dataset.

    python scripts/doc_counts.py --dataset PATH --write   # count the dataset; write counts.json and markers
    python scripts/doc_counts.py --write                  # rewrite the markers from docs/counts.json
    python scripts/doc_counts.py --check                  # fail when a marker differs from docs/counts.json

A page writes a count as `<!-- count:KEY -->16,288<!-- /count -->`; the text between the markers is
generated, so do not edit it by hand. `docs/counts.json` holds the numbers of the published dataset. CI
has no dataset, so it checks the markers against that file (tests/package/test_doc_counts.py); with
`OPB_PUBLISHED_DATASET` set, the same test also counts that dataset and checks the file.
"""

import argparse
import collections
import json
import os
import re
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTS = ROOT / "docs" / "counts.json"
MARKER = re.compile(r"(<!-- count:([A-Za-z0-9_.-]+) -->)([^\n`<]*?)(<!-- /count -->)")
MODEL_DERIVATIONS = ("model_panel", "model_review")
HEADLINE_FAMILIES = ("text", "tables", "layout")
# The rows of the scoring reference; a row the dataset has no test of counts 0.
ROWS = (
    "present_text",
    "present_number",
    "present_latex",
    "present_absent",
    "order",
    "repeat",
    "page_near_empty",
    "no_excess_repeats",
    "no_invented_text",
    "table_cell",
    "max_tables",
    "empty_cell_ratio",
    "no_block_in_cell",
    "table_shape",
    "layout_kind",
    "layout_absent",
    "format",
    "list_markers",
    "heading_levels",
    "figure_text",
    "alt_text",
)
OUTPUTS = ("html", "blocks")


def row(test) -> str:
    """The row of the scoring reference a test belongs to: its type, with `present` split by what it
    compares."""
    if test.test_type == "absent":
        return "present_absent"
    if test.test_type not in ("present", "blank_field"):
        return test.test_type
    if "absent" in test.settings:
        return "present_absent"
    content = test.args.get("content") or test.args["label"]  # a blank_field counts with the text tests
    return "present_" + next(k for k in ("number", "latex", "text") if k in content)


def count(dataset: str | Path) -> dict[str, float]:
    """Every count the docs quote, from a dataset folder."""
    from omni_parse_bench import data, vocab
    from omni_parse_bench.scorers import unit_tests

    _, pages = data.read_manifest(dataset)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tests = unit_tests.check(pages)
    out: dict[str, float] = {
        "pages": len(pages),
        "documents": len({p.document for p in pages}),
        "tests": len(tests),
    }
    seen = collections.Counter(row(t) for t in tests)
    assert set(seen) <= set(ROWS), f"a row the docs do not list: {sorted(set(seen) - set(ROWS))}"
    out |= {f"type.{r}": seen[r] for r in ROWS}
    out["type.present"] = sum(v for k, v in out.items() if k.startswith("type.present_"))
    wrote = collections.Counter(t.output_type for t in tests)
    out |= {f"output.{o}": wrote[o] for o in OUTPUTS}
    fam = collections.Counter(vocab.FAMILIES[t.test_type] for t in tests)
    for f in vocab.FAMILY_ORDER:
        out[f"family.{f}"] = fam[f]
    text = [t for t in tests if vocab.FAMILIES[t.test_type] == "text"]
    for d in MODEL_DERIVATIONS:
        out[f"text_derivation.{d}"] = sum(t.derivation == d for t in text)
    out["text_derivation.model"] = sum(out[f"text_derivation.{d}"] for d in MODEL_DERIVATIONS)
    for d, c in collections.Counter(t.derivation for t in tests).items():
        out[f"derivation.{d}"] = c
    text_present = [t for t in tests if row(t) == "present_text"]
    out["present_text.edits_1_to_4"] = sum(
        1 <= (t.args.get("content") or t.args["label"]).get("max_diffs", 0) <= 4 for t in text_present
    )
    return out | shares(out)


def shares(c: dict[str, float]) -> dict[str, float]:
    """The percentages the docs quote, from the counts."""
    return {
        "share.latex_of_text": 100 * c["type.present_latex"] / c["family.text"],
        "share.latex_of_headline": 100 * c["type.present_latex"] / c["family.text"] / len(HEADLINE_FAMILIES),
        "share.latex_of_tests": 100 * c["type.present_latex"] / c["tests"],
        "share.layout_of_tests": 100 * c["family.layout"] / c["tests"],
        "share.model_of_text": 100 * c["text_derivation.model"] / c["family.text"],
    }


def show(key: str, value: float) -> str:
    """How a page writes a number: a share as a percent (whole for `model_of_text` and `latex_of_text`, one
    decimal otherwise), a count with thousands separators."""
    if key.startswith("share."):
        digits = 0 if key in ("share.latex_of_text", "share.model_of_text") else 1
        return f"{value:.{digits}f}%"
    return f"{int(value):,}"


def pages() -> list[Path]:
    """The pages that quote counts: the README and every page under docs/."""
    found = [ROOT / "README.md"]
    found += sorted((ROOT / "docs").rglob("*.md"))
    return found


def rewrite(text: str, counts: dict[str, float]) -> tuple[str, list[str]]:
    """`text` with each marker's content regenerated, and the keys it names that `counts` lacks."""
    unknown: list[str] = []

    def one(m: re.Match[str]) -> str:
        if m[2] not in counts:
            unknown.append(m[2])
            return m[0]
        return m[1] + show(m[2], counts[m[2]]) + m[4]

    return MARKER.sub(one, text), unknown


def stale(counts: dict[str, float]) -> list[str]:
    """Each page that holds a marker whose text differs from `counts`, or names a key `counts` lacks."""
    out = []
    for path in pages():
        text = path.read_text(encoding="utf-8")
        new, unknown = rewrite(text, counts)
        if new != text or unknown:
            out.append(
                f"{path.relative_to(ROOT)}" + (f" (unknown keys {sorted(set(unknown))})" if unknown else "")
            )
    return out


def load() -> dict[str, float]:
    """The counts of the published dataset, from docs/counts.json."""
    return json.loads(COUNTS.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--dataset",
        default=os.environ.get("OPB_PUBLISHED_DATASET"),
        help="the published dataset folder (default: $OPB_PUBLISHED_DATASET)",
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.write:
        if args.dataset:
            counts = count(args.dataset)
            COUNTS.write_text(json.dumps(counts, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        else:
            counts = load()
        for path in pages():
            text = path.read_text(encoding="utf-8")
            new, unknown = rewrite(text, counts)
            if unknown:
                print(f"{path}: unknown keys {sorted(set(unknown))}")
                return 1
            if new != text:
                path.write_text(new, encoding="utf-8")
        print("wrote", COUNTS.relative_to(ROOT) if args.dataset else "the markers")
        return 0
    bad = stale(load())
    if bad:
        print("out of date (run scripts/doc_counts.py --write):\n  " + "\n  ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
