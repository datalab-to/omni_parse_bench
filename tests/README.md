# Tests

Each folder holds the tests of one part of the scorer, named for what they exercise.

| Folder | What its tests check |
|---|---|
| `chain/` | the chain: cells, windows, blanks and seams, wraps, digits and signs, edit costs, policy, work bounds, and the characterisation pins (`chain_characterisation*.py`, `*_pins.json`) |
| `marks/` | raised and lowered forms and footnote marks: the rules for reading raised and lowered text, `<sup>`/`<sub>`, glyphs, inline symbols |
| `math/` | math spans and equations: TeX and MathML readings, fractions, units with exponents, math in table cells |
| `reading/` | the reader and the fold: views, normalize, scanners, leaders, comb fields, case fractions, checkboxes |
| `tables/` | the table grid and `table_cell`: row and section windows, neighbours, shapes |
| `scorers/` | each test family's runner and gold format: `present`, `absent`, `repeat`, `order`, `verbatim`, layout, structure |
| `package/` | the package as a whole: public surface, gold loading and schema, dataset invariants, properties, scores and statistics, the scoring reference |
| `harness/` | the system adapters and the line between a system's failure and our bug |
| `metamorphic/` | the metamorphic relations, their certificate (`CERTIFICATE.md`) and the mutation checks |
| `scoring_probes/` | the executable examples of `docs/scoring` |

Shared code lives in `support/` (the gold tests and their answers, Hypothesis strategies, path roots). Two
tests reuse a sibling's page builders by package path (`tests.scorers.test_verbatim`,
`tests.package.test_scorer`). Data lives in `fixtures/`, `data/` and `characterisation/`.

    PYTHONPATH=. pytest -q                                  # fixture mode
    OPB_DATASET=path/to/omni_parse_bench PYTHONPATH=. pytest -q   # dataset mode: the published tests too

`expected_flips.txt` lists node ids that are strict expected failures for one run (`conftest.py`).
