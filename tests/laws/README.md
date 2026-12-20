# Text-Family Proposition Tests (`tests/laws/`)

## What a proposition is

A proposition is a plain-English invariance or rule of the text-family scorer from `docs/scoring/laws.md`. Every proposition has a plain-English name, a one-sentence statement, a proposition area, a domain predicate on the claim's expanded `OpsParams`, and a deterministic cost bound.

## Proposition-area files

| File | Proposition / Doc Section | What it covers |
|---|---|---|
| `test_primitive_guarantees.py` | `laws.md` §0c | Generated property guarantees of `match`, `count`, `seq`, folds, and verdict rules. |
| `test_reader.py` | `laws.md` §2 (`reader.md`) | HTML standard parsing, missing/degenerate pages, inert/hidden/alt visibility, token tiling, seams, entities, and combining marks. |
| `test_count.py` | `laws.md` §4 (`count`) | Own answer, silent page, non-overlapping windows, range widening, unrelated context, additive copies, and complement duality. |
| `test_seq.py` | `laws.md` §5 (`seq`) | Own answer, silent page, anchor invariances, order swap, independent budgets, gap constraints, quantifiers, and blank-field stops. |
| `test_presets.py` | `laws.md` §7 (`presets`) | `absent`, `number`, `order`, `repeat`, `blank_field`, cell-count budgets, and text guards. |
| `test_containers.py` | `laws.md` §7b (`containers`) | Tables, spans, headers, row groups, pipe vs HTML grids, format attributes, heading levels, list bullets, and layout blocks. |
| `test_match_core.py` | `laws.md` §3 (`chain.md`) | Purity, work bounds, edit cost & OSA swaps, budgets, match levels, word edges, `args.equiv`, line breaks & wraps, and monotonicity. |
| `test_match_folds.py` | `laws.md` §3 (`reader.md`) | Equivalent folds, full Unicode case folding, compatibility decompositions, fold idempotence, script punctuation, CJK/Arabic/Thai, and script equivariance. |
| `test_match_quantities.py` | `laws.md` §3 (`present-number.md`) | Atomic quantities, exact digits & separators, 11 decimal numeral systems, signs, currencies, glued vs spaced units, fractions, and digit spaces. |
| `test_match_scripts_and_marks.py` | `laws.md` §3 (`format.md`) | Superscript/subscript roles, raised-run positions, caret exponents, ordinals, stacked indices, footnote marks, leaders, struck text, and brackets. |
| `test_match_math.py` | `laws.md` §3 (`present-latex.md`) | KaTeX equivalences, inline/display maths, fonts, sizes, rows, diagrams, operators, roots, transpose, delimiters, and array layout. |
| `test_match_dollars.py` | `laws.md` §3 | Dollar-sign pairing & span delimiters, prices beside maths spans, and prose between dollars. |
| `test_unicode_version.py` | `reader.md` | UCD 18.0.0, MathClass 17.0.0, look-alike letters, and script-class invariants. |
| `test_symbol_classes.py` | `reading/classes.py` | Symbol-class table sets, character-class partition properties, and KaTeX operator names. |
| `test_architecture.py` | `docs/contributors/internals.md` | AST/source-lint rules keeping each concept in one home. |
| `test_architecture_gates.py` | Scorer architectural invariants | Structural, AST, work-bound, and round-trip invariants across the scorer. |
| `test_reader_gates.py` | Reader mechanical invariants | Reader AST, lossless-reading, and markup invariants. |

### A test skips only for an input it cannot have

A skip is for an input the run cannot have, never for a result it does not like. A test that needs the dataset (`OPB_DATASET`, `OPB_PUBLISHED_DATASET`), the git history, an optional package, another interpreter, a platform or a tier it was not asked for (`OPB_LAWS_FAST`) skips when that input is absent, and its reason names the input and this rule. A test never skips, `xfail`s or deselects on a behaviour of the scorer: a red test stays red until the scorer obeys the proposition it names.

It applies to every `skip`, `skipif` or `xfail` in `tests/`, and `test_no_test_is_skipped_or_expected_to_fail_without_a_written_law` enforces it: the reason must name this rule's heading.

## How to run

```bash
# Fast tier (Hypothesis `dev` profile; skips `@pytest.mark.exhaustive` inner-loop tests)
OPB_LAWS_FAST=1 OPB_EXPLAIN=0 uv run pytest -q tests/laws

# Full CI tier (Hypothesis `ci` profile)
OPB_EXPLAIN=0 uv run pytest -q tests/laws
```
