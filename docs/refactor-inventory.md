# Refactor inventory (Phase C, item 1)

The fixed starting point for the scorer refactor: what the tree holds at commit `e473441a26b75248303663a6ce91e16d2c4947d3`, so each later
refactor commit can show it changed no verdict and no public surface. It adds tooling, tests and this page only; no
scorer behavior is touched.

## The pieces

| file | what it is |
|---|---|
| `tests/data/refactor_inventory.json` | the static inventory: base commit, policy, locked dependency versions, public imports, entry points and environment variables, the test files that exercise history, and the sha256 of every fixture and data file the replay reads |
| `scripts/refactor_inventory.py` | `--write` regenerates it, `--check` fails when it is stale, `--snapshot` prints run metadata, `--authors` prints per-test-file commit authors from git |
| `tests/test_refactor_inventory.py` | fails when the tree and the JSON disagree, so a commit that moves a public name, a fixture or a pin must rewrite the JSON in the same commit |

`--snapshot` is what to store beside a replay's result: the exact commit, whether the tree was dirty, Python and platform, the locked and the installed versions of every
dependency, and one hash over all fixture hashes. The commit of the inventory itself cannot be written inside it,
so `base_commit` is the commit it was taken at; a replay records its own commit with `--snapshot`.

## Full replay command

Every commit of the refactor runs all of these from the repository root and records `--snapshot` with the result.
The test run must keep the same failures as the base commit; the mutation run must kill every
mutation it killed. The 726 controls and the 27 x 47,897 RC per-test verdicts come from outside this repository and
are part of the Phase B replay, not of this list.

    uv sync --extra dev
    PYTHONPATH=. uv run pytest -q
    PYTHONPATH=. uv run python tests/metamorphic/mutation_check.py
    PYTHONPATH=. uv run python tests/metamorphic/render_certificate.py --run
    uv run python scripts/refactor_inventory.py --check

The suite sets `HYPOTHESIS_PROFILE=ci` (derandomized), `OPB_RAISE_SCORER_ERRORS=1` and `OPB_EXPLAIN=1` itself
(`tests/conftest.py`).

## Policy at the base commit

The scorer is one scorer: there are no settings to choose between readings. The verbatim locators read the chain
under `policy.LOCATOR_OPTIONS` (`policy.locator_rules`): a scoped projection, not a dead branch.

## Ownership

| module (under `omni_parse_bench/`) | owns |
|---|---|
| `reader.py` | visible HTML/tree, markup/source coordinates, scanning, quantity/sign/code and script classification, folding, math/wrap handling, document tokens |
| `quantity.py` | unit/ISO/P/compound identities, candidate boundaries, canonical parts (data: quantity_tables.json) |
| `chain.py` | the chain's points and entry points: window matching, glue rereads, math alternative readings |
| `chain_core.py` | shared vocabulary: points, rule list and rule state, cell and record types |
| `chain_cells.py` | cell construction and protected roles |
| `chain_cost.py` | the substitution cost (cost/equality) |
| `chain_search.py` | the window search |
| `mark_lattice.py` | Mark optimal alignment and its fit cache |
| `policy.py` | the scorer's policy value and the locator options |
| `mathread.py` | the three readings of a math span behind one pairing primitive |
| `fold.py` | Text typography mapping and released compatibility/text folds |
| `normalize.py` | released fold chain; math text helpers |
| `mathspans.py` | math delimiter pairing |
| `equations.py` | KaTeX atom extraction, equation projection |
| `texsymbols.py` | symbol tables |
| `views.py` | view construction and cache |
| `tables.py` | grid/rowspan structure |
| `tablegrid.py` | cell places and neighbour links |
| `tablereads.py` | headings and labels read off a grid |
| `marks.py` | markup/format target resolution |
| `scorers/unit_tests/runners.py` | dispatch: `TYPES`, `VALID`, `run` |
| `scorers/unit_tests/text_claims.py` | present, absent and order |
| `scorers/unit_tests/blank_fields.py` | blank form fields |
| `scorers/unit_tests/verbatim.py` | verbatim regions |
| `scorers/unit_tests/numbers.py` | number claim validation |
| `scorers/unit_tests/repeat.py` | repeat counts, text and number |
| `scorers/unit_tests/table_cells.py` | table-cell topology and relations |
| `scorers/unit_tests/no_excess.py` | no-excess-repeats |
| `scorers/unit_tests/layout_format.py` | layout and format |
| `scorers/unit_tests/empty_page.py` | near-empty page |
| `scorers/unit_tests/schema.py` | gold schema validation |
| `scorers/unit_tests/tests.py` | gold test parsing and argument validation |
| `scorers/unit_tests/compare.py` | verdict and reason assembly |
| `scorers/unit_tests/quantifiers.py` | quantifiers |
| `scorers/unit_tests/regions.py` | verbatim region pairing |
| `work.py` | work and budget accounting |

## Compatibility matrix

| surface | at the base commit | what may change in the refactor |
|---|---|---|
| `omni_parse_bench.__all__` and the public names of each module | pinned in the JSON (`public`) | nothing, unless the lead decides it; removals need call-graph, test-import and dynamic-reference evidence |
| `opb` and `omni-parse-bench` scripts, `opb` subcommands | pinned (`entry_points`) | nothing |
| `OPB_RAISE_SCORER_ERRORS`, `OPB_EXPLAIN` and the other `OPB_*` variables | pinned with the files that read them | nothing, unless the lead decides it |
| The hand-written tests | listed under `tests` (old-reading data, history comparisons) | never deleted, xfailed, rewritten or relabeled to get green |

Authorship in git is by commit identity; commits written by agents under a person's identity cannot be told apart,
so `--authors` is a lead for the provenance audit, not proof.
