# Metamorphic Laws

Metamorphic verdict-invariance tests for the `omni_parse_bench` unit-test scorers. Each file
corresponds to a law area in [`docs/scoring/laws.md`](../../docs/scoring/laws.md) and the
per-family scoring pages.

## Files by Law Area

| File | Law / Doc Area | Scope |
| --- | --- | --- |
| `test_html_and_visibility.py` | `reader.md`, `laws.md` | HTML parsing, hidden and alt-text visibility, tag-case invariance, inert markup, markdown/HTML parity, empty-output gate, blank-page rule, degenerate caps, and score aggregation. |
| `test_fold_and_case.py` | `laws.md`, `equiv.md` | Character and case folds, deletion sharpness, `args.equiv` punctuation classes, quote/arrow/dash/tilde/asterisk/full-width fold families, Roman numerals, joiners, and script invariances. |
| `test_text_matching.py` | `chain.md`, `present-text.md`, `order.md`, `repeat.md`, `present-absent.md` | Edit budgets and exactness, word edges, order and repeat invariances, `present`/`absent` duality, `every_copy`, blank-field labels/stops, line-end wraps, leaders, combs, `<ol>` enumerators, and brackets. |
| `test_quantities_and_numbers.py` | `present-number.md`, `chain.md` | Exact digits and separators, number guard under edit budgets, exact `repeat` on numbers, sign roles, currencies, unit exponents, fractions, enclosed numerals, non-ASCII numerals, and breaks around quantities. |
| `test_scripts_and_optional.py` | `laws.md`, `chain.md` | Raised/lowered scripts and caret/`<sup>`/Unicode equivalence, footnote marks, struck-through optional text, and checkbox state indivisibility and glyph folds. |
| `test_math_and_equations.py` | `present-latex.md`, `laws.md`, `reader.md` | Text-view vs equation-test parity, TeX/MathML/KaTeX equivalences, markdown math spans, LaTeX symbols, primes, surds, `\text{}` groups, inline/display spans, and operator edges. |
| `test_format_marks.py` | `format.md` | Bold, italic, underline, strikethrough, sup/sub, code, multi-mark dicts, WHATWG equivalence, and reader parity with `present`. |
| `test_table_cells.py` | `table_cell.md` | Grid row/column/mirror symmetries, budget-only cell matching, neighbors, headings, sections, row groups, `empty`/`end`, multiline cells, nested tables, and locator parity. |
| `test_table_shape_and_structure.py` | `table_shape.md`, `max_tables.md`, `empty_cell_ratio.md`, `no_block_in_cell.md`, `list_markers.md`, `page_near_empty.md` | Table-shape guards, group-heading rows, empty inline elements in cells, `list_markers` parity, and `page_near_empty` character counting. |
| `test_headings.py` | `heading_levels.md` | Relative heading order, shared depth, demotion, markdown/HTML parity, numeric prefixes, duplicate headings, and first-line/visibility parity. |
| `test_figures.py` | `figure_text.md`, `alt_text.md` | Figure text in alt vs caption/page text, `<p class="img-text">`, equations in alt text, and `alt_text` empty/invisible/code guards. |
| `test_layout.py` | `layout_kind.md`, `layout_absent.md` | Box scaling/shifting invariance, half-area threshold, equal-area ties, block order/splitting/merging/text-irrelevance, and `layout_absent` duality. |
| `test_page_guards.py` | `no_invented_text.md`, `no_excess_repeats.md` | Invented-text coverage and short/empty outputs, struck/symbol parity, repeated-passage guard, footnote marks, and high-repeat pages. |
| `test_cross_type_invariances.py` | `laws.md` | Batch and claim independence, cross-type implications, padding and container matrices, level monotonicity (`Cased` -> `Words`), either-reading invariance, transform composition, and determinism. |
| `test_external_perturbations.py` | External perturbation catalog | Independent catalog relations covering markdown dialects, spacing, typography, numbers, tables, reading order, and layout. |

## Running

Fixture mode (no dataset required):

```bash
uv run pytest -q -n auto tests/metamorphic
```

Dataset mode (with `OPB_DATASET` set):

```bash
OPB_DATASET=/path/to/dataset uv run pytest -q -n auto tests/metamorphic tests/env_suites/dataset
```
