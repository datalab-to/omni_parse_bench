# Refactor inventory (Phase C, item 1)

The fixed starting point for the scorer refactor: what the tree holds at commit `e473441a26b75248303663a6ce91e16d2c4947d3`, so each later
refactor commit can show it changed no verdict and no public surface. It adds tooling, tests and this page only; no
scorer behavior is touched.

## The pieces

| file | what it is |
|---|---|
| `tests/data/refactor_inventory.json` | the static inventory: base commit, policy, locked dependency versions, the switch table with its production and test readers, public imports, entry points and environment variables, the test files that exercise switches or history, and the sha256 of every fixture and data file the replay reads |
| `scripts/refactor_inventory.py` | `--write` regenerates it, `--check` fails when it is stale, `--snapshot` prints run metadata, `--authors` prints per-test-file commit authors from git |
| `tests/test_refactor_inventory.py` | fails when the tree and the JSON disagree, so a commit that moves a switch read, a public name, a fixture or a pin must rewrite the JSON in the same commit |

`--snapshot` is what to store beside a replay's result: the exact commit, whether the tree was dirty, the policy in
force (`switches.state()` and `OPB_SWITCHES`), Python and platform, the locked and the installed versions of every
dependency, and one hash over all fixture hashes. The commit of the inventory itself cannot be written inside it,
so `base_commit` is the commit it was taken at; a replay records its own commit with `--snapshot`.

## Full replay command

Every commit of the refactor runs all of these from the repository root and records `--snapshot` with the result.
The default run and the all-on run must keep the same failures as the base commit; the mutation run must kill every
mutation it killed. The 726 controls and the 27 x 47,897 RC per-test verdicts come from outside this repository and
are part of the Phase B replay, not of this list.

    uv sync --extra dev
    PYTHONPATH=. uv run pytest -q
    OPB_SWITCHES=all PYTHONPATH=. uv run pytest -q
    PYTHONPATH=. uv run python tests/metamorphic/mutation_check.py
    PYTHONPATH=. uv run python tests/metamorphic/render_certificate.py --run
    uv run python scripts/refactor_inventory.py --check

The suite sets `HYPOTHESIS_PROFILE=ci` (derandomized), `OPB_RAISE_SCORER_ERRORS=1` and `OPB_EXPLAIN=1` itself
(`tests/conftest.py`).

## Policy at the base commit

Every switch is off by default (`DEFAULT_ON = False` in `omni_parse_bench/switches.py`). `OPB_SWITCHES=all` or
`switches.set_all(True)` turns on every switch not in `MEASUREMENT` (empty now), which is the released 1.10.0 policy.
`switches.pinned(...)` beats `set_all`. The switch table in the JSON gives, for each switch: its step, whether the
scorer consults it (`wired`), the production files that read it and how (`on()`, `using`/`pinned`, a bare string
literal such as a set member), and the test files that force it on or off. `chain.rules_now() - {cell_windows,
glue_edges}` in the verbatim locators is a scoped projection, not a dead branch. Names such as `chain`, `region`
and `tokens` are also ordinary words, so their `literal` entries can include uses that are not switch reads.

## Ownership

| module (under `omni_parse_bench/`) | owns |
|---|---|
| `reader.py` | visible HTML/tree, markup/source coordinates, scanning, quantity/sign/code and script classification, folding, math/wrap handling, document tokens |
| `quantity.py` | unit/ISO/P/compound identities, candidate boundaries, canonical parts (data: quantity_tables.json) |
| `chain.py` | cell construction, cost/equality, protected roles, window matching, glue rereads, math alternative readings, Mark optimal alignment and fit cache |
| `fold.py` | Text typography mapping and released compatibility/text folds |
| `normalize.py` | released fold chain; math text helpers |
| `mathspans.py` | math delimiter pairing |
| `equations.py` | KaTeX atom extraction, equation projection |
| `texsymbols.py` | symbol tables |
| `views.py` | view construction and cache |
| `tables.py` | grid/rowspan structure |
| `marks.py` | markup/format target resolution |
| `scorers/unit_tests/runners.py` | typed adapters (present, order, verbatim, repeat, layout, table), region and blank-field paths |
| `scorers/unit_tests/schema.py` | gold schema validation |
| `scorers/unit_tests/tests.py` | gold test parsing and argument validation |
| `scorers/unit_tests/compare.py` | verdict and reason assembly |
| `scorers/unit_tests/quantifiers.py` | quantifiers |
| `scorers/unit_tests/hyphenation.py` | hyphenation repeat candidates |
| `switches.py` | named reversible switches, OPB_SWITCHES, using/pinned/set_all |
| `work.py` | work and budget accounting |

## Compatibility matrix

| surface | at the base commit | what may change in the refactor |
|---|---|---|
| `omni_parse_bench.__all__` and the public names of each module | pinned in the JSON (`public`) | nothing, unless the lead decides it; removals need call-graph, test-import and dynamic-reference evidence |
| `opb` and `omni-parse-bench` scripts, `opb` subcommands | pinned (`entry_points`) | nothing |
| `OPB_SWITCHES`, `OPB_RAISE_SCORER_ERRORS`, `OPB_EXPLAIN` and the other `OPB_*` variables | pinned with the files that read them | the switch interface is retired only after a release compatibility decision |
| `switches.on/using/pinned/set_all/state` | pinned as public names of `omni_parse_bench.switches` | same |
| switch off-paths | kept by tests that force a switch off (`tests_force_off`) | an off-only branch is removed only when no supported path reaches it and Hunter's tests are kept |
| Hunter's tests | listed under `tests` (switch users, old-reading data, history comparisons) | never deleted, xfailed, rewritten or relabeled to get green |

Authorship in git is by commit identity; commits written by agents under a person's identity cannot be told apart,
so `--authors` is a lead for the provenance audit, not proof.
