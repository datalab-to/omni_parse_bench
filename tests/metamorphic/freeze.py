"""The sizes of the loaded tests the certificate states (`real_sizes`, `pool_sizes`), and the one command that
regenerates every constant that describes the published dataset (`REAL`, `POOLS`, `MANIFEST_SHA256` and
`DATASET_REVISION` in common.py, the edit-budget pairs of tests/package/test_properties.py,
docs/counts.json and the docs' count markers, the certificate) from a dataset folder.
Not a test file (pytest does not collect it). At freeze, from the repository root:

    PYTHONPATH=.:tests uv run python tests/metamorphic/freeze.py DATASET_DIR --revision SHA   # show
    what would change
    PYTHONPATH=.:tests uv run python tests/metamorphic/freeze.py DATASET_DIR --revision SHA --write

`SHA` is the dataset's revision (its git commit on the Hub; `--keep-revision` repins all but
DATASET_REVISION, to be set at publish); the manifest's sha256 is read from DATASET_DIR. It sets
OPB_DATASET itself. Afterwards run tests/metamorphic, tests/package and the full suite with
OPB_DATASET set: they must pass.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "tests" / "metamorphic" / "common.py"


def real_sizes() -> dict[str, int]:
    """The size of each population of `REAL`, in the loaded tests (the dataset when OPB_DATASET is set)."""
    from metamorphic.common import (
        CELL,
        NO_INVENTED,
        NUMBER,
        ORDER,
        REPEAT,
        REPEAT_NUMBER,
        TEXT,
        of,
        text_strings,
    )
    from metamorphic.test_equivalences import LATEX
    from metamorphic.test_fold_and_case import EXACT, TESTS

    TESTS_ALL = TESTS
    from metamorphic.test_tables_and_layout import SIDED
    from metamorphic.test_text_matching import DIGIT_EDGED, FUZZY_NUMBERED, NUMBERED, VULGAR
    from omni_parse_bench.scorers.unit_tests import format_structure, headings, table_shape, text_claims
    from omni_parse_bench.scorers.unit_tests.verbatim import Verbatim

    return {
        "number": len(NUMBER),
        "order": len(ORDER),
        "exact text": len(EXACT),
        "digit-edged text": len(DIGIT_EDGED["present"]),
        "digit-edged repeat": len(DIGIT_EDGED["repeat"]),
        "digit-edged order": len(DIGIT_EDGED["order"]),
        "text strings": sum(len(text_strings(t.params)) for t in TESTS),
        "text tests": len([*TEXT, *ORDER, *REPEAT, *CELL]),
        "latex tests": len(LATEX),
        "fuzzy numbered text": len(FUZZY_NUMBERED),
        "numbered text": len(NUMBERED),
        "table sides": len(SIDED),
        "table tests": len(CELL),
        "present tests": len([t for t in TESTS if isinstance(t.params, text_claims.Present)]),
        "no_invented_text tests": len(NO_INVENTED),
        "repeat number": len(REPEAT_NUMBER),
        "verbatim tests": len(of(Verbatim)),
        "heading tests": len(of(headings.HeadingLevels)),
        "list tests": len(of(format_structure.ListMarkers)),
        "table-shape tests": len(
            of(table_shape.MaxTables, table_shape.EmptyCellRatio, table_shape.NoBlockInCell)
        ),
        "all tests": len(TESTS_ALL),
        "all-claim tests": len(
            [t for t in TESTS_ALL if t.test_type == "verbatim" or getattr(t.params, "blank_after", False)]
        ),
        "repeat tests of one": len(
            [
                t
                for t in TESTS_ALL
                if t.test_type == "repeat"
                and isinstance(t.params.content, text_claims.Text)
                and t.params.expected_count == 1
            ]
        ),
        "present text tests": len(
            [
                t
                for t in TESTS_ALL
                if isinstance(t.params, text_claims.Present)
                and isinstance(t.params.content, text_claims.Text)
                and not t.params.absent
            ]
        ),
        "fraction text": sum(
            any(VULGAR.search(x) for x in text_strings(t.params)) for t in TEXT + ORDER + REPEAT + CELL
        ),
    }


def pool_sizes() -> dict[str, int]:
    """The size of each pool of `POOLS`, in the loaded tests."""
    from metamorphic.common import (
        CELL,
        CELL_DIGIT,
        LAYOUT,
        NUMBER,
        ORDER,
        ORDER_DIGIT,
        REPEAT,
        REPEAT_NUMBER,
        TEXT,
    )
    from metamorphic.test_equivalences import LATEX
    from metamorphic.test_fold_and_case import EXACT
    from metamorphic.test_text_matching import DIGIT_EDGED

    return {
        "text, order, table_cell": len(TEXT + ORDER + CELL),
        "repeat": len(REPEAT),
        "repeat number": len(REPEAT_NUMBER),
        "text, number": len(TEXT + NUMBER),
        "layout": len(LAYOUT),
        "number": len(NUMBER),
        "digit-edged text, repeat": len(DIGIT_EDGED["present"]) + len(DIGIT_EDGED["repeat"]),
        "exact text": len(EXACT),
        "text, order, repeat, table_cell": len(TEXT + ORDER + REPEAT + CELL),
        "batch": len(TEXT + NUMBER + ORDER + REPEAT + REPEAT_NUMBER + CELL),
        "latex": len(LATEX),
        "order digit": len(ORDER_DIGIT),
        "table_cell digit": len(CELL_DIGIT),
    }


def rewrite(
    source: str, real: dict[str, int], pools: dict[str, int], sha256: str, revision: str | None
) -> str:
    """common.py with the constants of the dataset: `REAL` and `POOLS` counts, `MANIFEST_SHA256`,
    `DATASET_REVISION`."""
    if revision:  # (None: --keep-revision, the revision is set at publish)
        source = re.sub(r'(DATASET_REVISION = ")[0-9a-f]+(")', rf"\g<1>{revision}\2", source, count=1)
    source = re.sub(r'(MANIFEST_SHA256 = ")[0-9a-f]+(")', rf"\g<1>{sha256}\2", source, count=1)
    NONE = " (none in the published dataset yet)"
    for key, n in real.items():

        def one(m, n=n):
            # the note is true only of an empty population
            desc = m.group(2).replace(NONE, "")
            desc = (
                desc[:-1] + NONE + ")" if n == 0 and desc.endswith(")") else desc + (NONE if n == 0 else "")
            )
            return f'{m.group(1)}"{desc}", {n:_}),'

        source, hit = re.subn(rf'(    "{re.escape(key)}": \()"(.*)", [0-9_]+\),', one, source, count=1)
        assert hit, f"REAL has no {key!r}"
    for key, n in pools.items():
        source, hit = re.subn(
            rf'("{re.escape(key)}": \("[^"]*", [0-9_]+, )[0-9_]+(\),)',
            lambda m, n=n: f"{m.group(1)}{n:_}{m.group(2)}",
            source,
            count=1,
        )
        assert hit, f"POOLS has no {key!r}"
    return source


PROPERTIES = ROOT / "tests" / "package" / "test_properties.py"


def edit_budget_sizes() -> tuple[tuple[int, int], tuple[int, int]]:
    """(real text tests, of them with an edit budget) and (real table_cell tests, of them with one): the pairs
    that `tests/package/test_properties.py` pins."""
    from omni_parse_bench.scorers.unit_tests import table_cells, text_claims
    from support.answers import TESTS

    present = [
        t
        for t in TESTS
        if isinstance(t.params, text_claims.Present) and isinstance(t.params.content, text_claims.Text)
    ]
    cells = [t for t in TESTS if isinstance(t.params, table_cells.TableCell)]
    return (
        (len(present), sum(t.params.content.max_diffs >= 1 for t in present)),
        (len(cells), sum(t.params.max_diffs >= 1 for t in cells)),
    )


def rewrite_properties(source: str, text: tuple[int, int], cell: tuple[int, int]) -> str:
    """test_properties.py with the edit-budget pairs of the dataset."""
    source, a = re.subn(
        r"(len\(present\), sum\(t\.params\.content\.max_diffs >= 1 for t in present\)\) == )\([0-9, ]+\)",
        rf"\g<1>{text}",
        source,
        count=1,
    )
    source, b = re.subn(
        r"(len\(cells\), sum\(t\.params\.max_diffs >= 1 for t in cells\)\) == )\([0-9, ]+\)",
        rf"\g<1>{cell}",
        source,
        count=1,
    )
    assert a and b, "test_properties.py no longer pins the edit-budget pairs where freeze.py looks"
    return source


FOLD = ROOT / "tests" / "metamorphic" / "test_fold_and_case.py"


def deletion_counts() -> tuple[int, dict[str, int]]:
    """(characters of the real exact text tests, the deletions the delete-character relation skips,
    by reason):
    the pins `REAL_DELETIONS_TRIED` and `REAL_DELETIONS_SKIPPED` of `test_fold_and_case.py`."""
    import collections

    from metamorphic.test_fold_and_case import EXACT, why_a_deletion_cannot_count

    skipped, tried = collections.Counter(), 0
    for t in EXACT:
        text = t.params.content.text
        tried += len(text)
        skipped.update(w for i in range(len(text)) if (w := why_a_deletion_cannot_count(text, i)))
    return tried, dict(skipped)


def rewrite_deletions(source: str, tried: int, skipped: dict[str, int]) -> str:
    """test_fold_and_case.py with the pinned deletion counts of the dataset (the reasons in the
    order of the file)."""
    import ast

    old = ast.literal_eval(re.search(r"REAL_DELETIONS_SKIPPED = (\{.*?\})\n", source, re.S)[1])
    body = ",\n                          ".join(
        f'"{why}": {skipped[why]:_}'
        for why in [*old, *(w for w in skipped if w not in old)]
        if why in skipped
    )
    source, a = re.subn(
        r"REAL_DELETIONS_TRIED = [0-9_]+", f"REAL_DELETIONS_TRIED = {tried:_}", source, count=1
    )
    source, b = re.subn(
        r"REAL_DELETIONS_SKIPPED = \{.*?\}\n",
        lambda m: "REAL_DELETIONS_SKIPPED = {" + body + "}\n",
        source,
        count=1,
        flags=re.S,
    )
    assert a and b, "test_fold_and_case.py no longer pins the deletion counts where freeze.py looks"
    return source


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--revision", help="the dataset's git revision (40 hex characters)")
    ap.add_argument(
        "--keep-revision", action="store_true", help="repin everything but DATASET_REVISION (set at publish)"
    )
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    assert a.keep_revision or (a.revision and re.fullmatch(r"[0-9a-f]{40}", a.revision)), (
        "--revision is the full 40-character commit (or --keep-revision)"
    )
    os.environ["OPB_DATASET"] = str(a.dataset.resolve())
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    from metamorphic.common import manifest_sha256

    real, pools, sha = real_sizes(), pool_sizes(), manifest_sha256(a.dataset)
    new = rewrite(COMMON.read_text(), real, pools, sha, None if a.keep_revision else a.revision)
    print(f"manifest sha256 {sha}\nREAL  {real}\nPOOLS {pools}")
    if not a.write:
        print("changed:", new != COMMON.read_text(), "(use --write)")
        return
    COMMON.write_text(new)
    PROPERTIES.write_text(rewrite_properties(PROPERTIES.read_text(), *edit_budget_sizes()))
    FOLD.write_text(rewrite_deletions(FOLD.read_text(), *deletion_counts()))
    env = os.environ | {"PYTHONPATH": f"{ROOT}:{ROOT / 'tests'}"}
    for cmd in (
        [sys.executable, "scripts/doc_counts.py", "--dataset", str(a.dataset), "--write"],
        [sys.executable, "tests/metamorphic/render_certificate.py", "--write"],
    ):
        subprocess.run(cmd, cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
