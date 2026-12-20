# Tests

Each folder tests one part of the scorer and is named for it.

| Folder | What its tests check |
|---|---|
| `reading/` | the reader and its fold: views, scanners, leaders, number classes, checkboxes; `props/` holds the reader's differential and property harness |
| `chain/` | the chain: cells, windows, blanks and seams, digits and signs, marks and their costs, edit costs, policy, work bounds |
| `math/` | math spans and equations: TeX and MathML readings |
| `tables/` | the table grid and table cells: rows, sections, neighbours, shapes |
| `scorers/` | each test family's runner and gold format |
| `harness/` | the system adapters, one file per adapter, plus shared adapter contract tests |
| `laws/` | the laws of `docs/scoring/laws.md`, one relation per law |
| `metamorphic/` | the metamorphic relations and their registry (`common.py`) |
| `package/` | the package as a whole: public surface, gold loading and schema, dataset invariants, scores, found defects |
| `docs/` | the docs: public wording, scoring-page markers, `Why it fails` tables, scoring reference, counts, terminology |
| `env_suites/` | suites that need the dataset, the published dataset, the fixture CI profile or several Pythons |
| `scoring_probes/` | the executable examples of `docs/scoring` |

Shared code lives in `support/`; data lives in `data/`.

    PYTHONPATH=. pytest -q                                  # fixture mode
    OPB_DATASET=path/to/omni_parse_bench PYTHONPATH=. pytest -q   # dataset mode: the published tests too
