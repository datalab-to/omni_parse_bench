# OPB Scorer (Text Family): Propositions of `match`, `count`, and `seq`

## 0. Axioms

1. **One reading for everything (A1).** Every output and gold is read once into a claim-independent token stream under one rule set, with no per-claim or per-call reading options. Inline LaTeX expands in place into the symbols it renders.
2. **Same drawing, same score (A2).** The same rendered content gives the same tokens regardless of markup, including HTML, Unicode and LaTeX forms. A cell seam within a row is one blank, like a blank in a paragraph. A structure written in its standard linear notation is the same content as the structure: the notations are a closed list (`LINEAR_NOTATIONS` in `omni_parse_bench/reading/classes.py`), a caret for a superscript run and a slash with grouping parentheses for a fraction; an underscore is not on it.
3. **Find text, never compute it (A3).** A claim asks whether text is written on the page, not what the text means or what value it represents.
4. **Numbers are never edited (A4).** Numbers, glued units, signs and single number glyphs are atomic tokens: no edit may change one into another. A bare-number claim matches the number token regardless of atomic tokens beside it, such as a currency sign, a percent sign or another operand; digits, separators and numeral system belong to the number.
5. **Every script alike (A5).** Every proposition gives the same verdict in every script and decimal numeral system.
6. **Looser never loses (A6).** Cased keeps letter case, while folded folds case and script punctuation between letters. Superscript and subscript are format marks, not different text: a span drawn entirely superscript or subscript matches the same text at folded (`Words`) and `Cased`, and only `format` claims see the script. Looser match levels and larger edit budgets never lose a match.

These are axioms in the sense of an axiomatic characterization (as for voting rules or evaluation metrics): properties a fair scorer must have.

## 0b. Definitions

1. **Same input, same verdict (D1).** `R`, `match`, `count`, `seq` and the score are deterministic functions of their inputs. They do not change with caches, batch order, the order tests run in, or whether explanations are requested.
2. **What the page shows (D2).** Parse HTML as a browser does under WHATWG; the page is what the browser shows. Hidden and alt text are not shown, struck text is shown but is a skippable cell ([section 2](#2-the-token-stream-and-reading-chain)), and a sentence stop beside maths is prose, and a slash or a fraction bar between two numbers bounds each of them (a rendered fraction bar and a typed slash are the same boundary). Every character shown by a browser belongs to exactly one token, including spacing accents; no shown text is dropped or duplicated.
3. **Edit cost (D3).** The cost between cell sequences is the number of single-cell insertions, deletions, substitutions and adjacent swaps on editable cells. A blank is a word boundary: it is replaced only by a blank, and no swap crosses it. Atomic cells (A4) and glued edges cost infinity, skippable cells ([section 2](#2-the-token-stream-and-reading-chain)) cost zero, and work per call is bounded as a resource limit rather than a verdict rule.
4. **Match (D4).** `match(g, o, point, k)` returns windows of `R(o)` whose cells equal the gold cells within cost `k` at that level; token boundaries and cell kinds are decided once, and the level changes only the compared forms cells are compared by ([token boundaries and cell kinds are decided once](reader.md#token-boundaries-and-cell-kinds-are-decided-once)). A window may cross a same-row cell seam (A2), but never a row edge or boundary.
5. **Count and order (D5).** `count` is the number of non-overlapping match windows; `seq` matches anchors in order subject to gap constraints. One page span plays one role: windows assigned to different sequence anchors never overlap. In a universal sequence every closing anchor is in force: a label window inside a wider stop window belongs to the stop, and each label’s gap ends at the nearest following stop or page end, where the filler constraint is checked. In an existential sequence the witness chooses non-overlapping anchor windows, so a contained window may serve as an anchor when the other chosen windows do not overlap it. A universal sequence implies the existential one only when a stop follows the counted label: with no stop the gap runs to the page end, a universal sequence can pass on a single label while the existential one has no second anchor.
6. **Verdict rules (D6).** Verdict rules compose match, count and seq: present means count ≥ 1, absent means count = 0, number is exact text, order is a two-anchor sequence, repeat is count = n, and blank field requires a label and an empty gap. A blank-field region is the label's field: outside a table it runs from the label to the nearest stop; in a table it is the rest of the label's cell, then the cell to its right or, in a header row, the cell below; only stops inside the region matter.
7. **Page checks (D7).** Missing or degenerate HTML fails every text claim.
8. **Where a match sits (D8).** A window is `(first, last, lo, hi)`: the first and last token it covers and the first and last cell edges it covers inside them. Window `x` is before window `y` when `(x.last, x.hi) ≤ (y.first, y.lo)`, and two windows are non-overlapping when one is before the other. A glued edge is a word edge that a letter may not be attached to, and costs infinity to cross. A comb field is a run of single characters written one per box, a row of spaced letters or digits (a skippable cell, [section 2](#2-the-token-stream-and-reading-chain)).
9. **Match levels (D9).** `≡_p` identifies strings that the fold of level `p` makes equal. At cased the fold is the ordered Id→exact chain of `reading/fold.py` (`FOLD`): canonical composition, primes, compatibility forms, Wingdings boxes, sara am, chillu, Arabic joining, invisible characters, check boxes, leader runs, dash, quote, space and arrow families, ellipsis and CJK punctuation, symbol aliases (the sun and earth signs and the like; a Greek or Cyrillic look-alike letter folds only inside a quantity or code token), white-space runs, and compatibility forms again. Cased keeps letter case; superscript and subscript are format marks, not different text, so a span drawn entirely superscript or subscript matches the same text at `Words` and `Cased` and only `format` claims see the script (proposition [cased keeps character case while folded folds it](#cased-keeps-character-case-while-folded-folds-it)). Folded adds case folding (enclosed letters are caseless symbols and stay exact). A check box is its state at both levels (proposition *A box's state is its class*); a bare tick and a bare cross are exact symbols at both. A test may add `args.equiv` classes of letters or punctuation that are identified, and `args.distinct` characters that stay apart at folded; both apply to that test only, and nothing else in a claim or an output moves. A cell's role never changes whether two cells match (A2): a bullet cell and a character cell drawn the same (same folded form, same baseline or raised position) compare equal (cost 0); a superscript mark never meets a baseline bullet. The role decides only what skipping or omitting the cell costs (D12).
10. **Plain text, empty gaps, placeholders (D10).** `plain(x)` holds when KaTeX renders `x` as text without loss of structure (no fraction bar, root, matrix or similar), and `plain_text(x)` is that text with superscript and subscript scripts kept. A gap is empty when it holds no non-optional letter, digit or checked box: marks, struck text and list enumerators are ignored. `printed(p)` is a placeholder `p` written in the gap, and a gap that is empty after removing one copy of `p` counts as empty. Output is silent when its page reads to no tokens.
11. **Role of a superscript or subscript run (D11).** A superscript (subscript) run is a maximal run of characters (digits, letters or symbols) that the page draws raised (lowered), by any means the page language has — for example, a Unicode script glyph (`⁷`, `₇`), `<sup>` or `<sub>`, an inline `vertical-align: super` or `vertical-align: sub` keyword (lengths and percentages do not draw a script), TeX `$^...$` or `$_...$`, or a caret (`^`) after a base; its role is decided by what is glued after it, then before it. (1) Glued to a baseline character after it, the run is an ordinary cell of the token the glue forms: the page reads as written plain, with the tokens the plain text gives (`7⁷a` reads `77a`, `7.⁷a` reads `7.7a`, a digit cell after the point puts the point inside the number). (2) A run that ends the word (a blank, punctuation or the line end after it) is decided by what is glued before it: after nothing or a blank, its own token (matching the same text at `Words` and `Cased`; only `format` claims see the script); after a number's last digit, the number's exponent or index atom when it holds digits or letters (`10²`, `1ˢᵗ`, `10ⁿ`) and a footnote mark when it holds symbols (`0.05*`); after a letter, a symbol, a stop or a point, a footnote mark (`a⁷`, `lengthᶜ`, `Smith†`, `7.⁷`, `.⁷`). A run on a maths base is read by the maths span.
12. **Typed marker at the start of a content line (D12).** A content line is any line the page draws: a paragraph or break line, an item's content, a table cell, a heading. A typed marker (a symbol, or a digit run with a closer) at the start of a content line, followed by a blank and then content on the same line, is a bullet: free on the page, one edit for a claim's bullet the page lacks, its numeral never edited, a changed closer one edit. A marker with no content after it on its line (a lone `-` or `1.` in a table cell) is text, and in a table a lone dash is a value. A numeral and closer at a line start is a bullet cell, not a number, so a claim's numeral bullet the page lacks costs one edit like a symbol bullet (A4 does not apply to leaving it out); A4 applies to changing it, so `2025. x` is not found in `2024. x` at any budget. A superscript symbol is never a bullet (D11 decides it). A marker glued to its content is a sign or text: only the arithmetic sign before a digit is a sign, and any other typed character is its own symbol cell, with the word or number next to it found.
13. **Role of a sign character (D13).** The characters `-` `−` `+` are decided by what stands left of them, then what follows. A left operand is a number, a word or a closing bracket before a blank, or a letter or digit glued directly before the character; there is none at the start of a line or cell, after a currency sign, an opening bracket, punctuation, a CJK character or CJK punctuation. A superscript or subscript run is no left operand: the character is decided as on the page without the run (`x² + 1` as `x + 1`, `¹-4.8%` as `-4.8%`; D11). Followed by nothing, the character is never a sign: it is its own symbol cell. Glued after a letter or digit it is a hyphen cell and the digit after it is its own number (`a-7`, `1-7`). After a blank and a left operand it is a binary symbol cell, never merged with the number after it at any budget (`net − 5`: the claim `5` finds it), and an attached sign after a left operand belongs to its number. With no left operand and glued to a digit it is the number's sign (`-7`, `(-7)`, `$ −5`, `。-7`); with no left operand and a blank before the digit it is a bound sign whose blank costs one edit (`− 7`, `+ 7`, `(− 5)`, `$ − 5`), except that a `-` at the start of a line or cell followed by a blank and content is the list bullet (D12), while `+` and `−` are not bullets.
14. **Currency and unit position (D14).** A currency sign and its number are one atom, the currency and the number, whichever side the sign stands and whether or not a blank separates them (`€10`, `10 €`, `10€`, `$ 10`, `10 $`): the position is notation. A currency sign is any Unicode currency symbol or one of the currency characters `円` `元` `圓` `圆` `원`, a closed list of the character a CJK currency's own name ends in. A percent sign has no before position, and its blank is free like a currency sign's (`5 %` is `5%`). A unit word or a magnitude run is glued to its number: the blank before it is not free (`5 kg` is not `5kg`, `2100 万` is not `2100万`).

All propositions and rules below cite at least one axiom or definition; one that cites none is a missing definition.

## 0c. What each primitive guarantees

The three primitives are match, count and sequence (D4, D5, D6). Each guarantee below is a proposition of its own with a generated property test.

### A claim is found exactly when some window of the page costs at most the budget

**Follows from:** Same drawing, same score (A2), Edit cost (D3), Match (D4).

A claim is found in a page when some window of the page's reading costs at most the budget against the claim's reading, and when no window does it is not found: the matcher decides this and nothing else. The cost is the one of Edit cost (D3).

`∀ claim, page, k`: the verdict equals the least cost over every window, computed by enumeration, at most `k`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_claim_is_found_exactly_when_some_window_costs_at_most_the_budget`.

### More budget never loses a find

**Follows from:** Looser never loses (A6).

A claim found at a budget is found at every larger budget.

`∀ claim, page, k`: found at `k` implies found at `k + 1`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_more_budget_never_loses_a_find`.

### A looser level never loses a find

**Follows from:** Looser never loses (A6).

A claim found at cased is found at folded with the same budget.

`∀ claim, page, k`: found at cased implies found at folded.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_looser_level_never_loses_a_find`.

### Content outside a window never removes a find

**Follows from:** Match (D4), Where a match sits (D8).

Adding content before or after a page never removes a find, and the verdict `absent` is exactly the claim not being found at the same level and budget.

`∀ claim, page, before, after`: found in `page` implies found in `before + page + after`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_content_outside_a_window_never_removes_a_find`.

### The page's reading does not depend on the claim

**Follows from:** One reading for everything (A1).

The reading of a page is a function of the page alone: running any claim first changes nothing about it, and only the compared forms change with the level.

`∀ page, claim, claim'`: the cells of `page` after matching `claim` equal those after matching `claim'`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_the_reading_of_a_page_does_not_depend_on_the_claim`.

### Work is bounded in the page

**Follows from:** Edit cost (D3), Match (D4).

The work of a match grows at most linearly in the length of the page for a fixed claim and budget: it is bounded by the product of the claim's length, the page's length and the budget plus one.

`∀ claim, k`: doubling the page at most doubles the counted work, plus a constant.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_the_work_of_a_match_grows_at_most_linearly_in_the_page`.

### A count of one or more is exactly a find

**Follows from:** Count and order (D5), Match (D4).

The count of a claim is at least one exactly when the claim is found, at the same level and budget.

`∀ claim, page, point, k`: `count ≥ 1` iff found.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_count_of_one_or_more_is_exactly_a_find`.

### A count is the largest set of non-overlapping windows

**Follows from:** Count and order (D5).

The count of a claim is the largest number of pairwise non-overlapping matching windows.

`∀ claim, page`: the greedy count equals the maximum over every set of non-overlapping windows.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_count_is_the_largest_set_of_non_overlapping_windows`.

### A count is monotone and disjoint content never lowers it

**Follows from:** Count and order (D5), Looser never loses (A6).

At no budget the count grows with the looser level, and adding content that overlaps no window never lowers it; above no budget only a count of at least one and a count of none are defined, and a count of at least one is kept by every larger budget.

`∀ claim, page, extra` at `k = 0`: the count at folded is at least the count at cased, and the count on `page + extra` is at least the count on `page`; `∀ k`: a count of at least one at `k` is a count of at least one at `k + 1`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_count_is_monotone_and_disjoint_content_never_lowers_it`.

### A sequence holds exactly when matching windows follow in order

**Follows from:** Count and order (D5).

A sequence of anchors holds exactly when there are matching windows, one per anchor, non-overlapping and in reading order.

`∀ anchors, page`: the sequence verdict equals the existence of such windows by enumeration.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_sequence_holds_exactly_when_matching_windows_follow_in_order`.

### A sequence inherits the match guarantees per anchor

**Follows from:** Count and order (D5), Looser never loses (A6).

More budget, a looser level and content outside the windows never lose a sequence that held, anchor by anchor.

`∀ anchors, page, k`: a sequence that holds at `k` holds at `k + 1`, at the looser level, and on a longer page.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_sequence_inherits_the_match_guarantees_per_anchor`.

### A gap constraint reads only the text between two windows

**Follows from:** Count and order (D5), Where a match sits (D8).

A declared gap rule is a predicate on the text between two consecutive windows and on nothing else.

`∀ anchors, page`: changing text outside the gaps never changes a gap verdict.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_gap_constraint_reads_only_the_text_between_two_windows`.

### Every primitive and every verdict rule returns a verdict on every input

**Follows from:** Same input, same verdict (D1).

Match, count, sequence and every verdict rule return a defined verdict on every claim, page, level and budget, including an empty claim, an empty page, a page of blanks and every control character, and never raise.

`∀ input` of the generated corpus: the result is a verdict.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_every_primitive_returns_a_verdict_on_every_input`.

### A change outside a window never changes that window's verdict

**Follows from:** Where a match sits (D8).

A window that matches stays matching, at the same cost, whatever changes outside it.

`∀ claim, page, before, after`: a claim found with cost `c` in `page` is found with cost at most `c` in `before + page + after`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_change_outside_a_window_never_changes_that_window`.

### The edit cost is zero exactly for equal cells, symmetric, and monotone in the level

**Follows from:** Edit cost (D3), Looser never loses (A6).

The cost between two cell sequences is zero exactly when they are equal at the level, is the same in both directions, and never rises at a looser level.

`∀ a, b`: `cost(a, b) = 0` iff equal; `cost(a, b) = cost(b, a)`; the cost at folded is at most the cost at cased.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_the_edit_cost_is_zero_for_equal_cells_symmetric_and_monotone_in_the_level`.

### Each fold is idempotent

**Follows from:** Match levels (D9).

Folding twice is folding once, at each level.

`∀ string, point`: `fold(fold(string)) = fold(string)`.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_each_fold_is_idempotent`.

### The verdict does not depend on evaluation order or caching

**Follows from:** Same input, same verdict (D1).

The verdict of a claim on a page does not depend on the order claims are evaluated in, on whether a reading was cached, or on which early exit of the search ran.

`∀ claims, page`: shuffled order, a fresh reading and a cached one give equal verdicts.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_the_verdict_does_not_depend_on_evaluation_order_or_caching`.

### Each verdict rule is one predicate over one primitive's result

**Follows from:** Verdict rules (D6).

Each verdict rule is a fixed predicate over the result of one primitive: present is a find, absent is no find, repeat is a count, order is a sequence of two anchors. A verdict rule with matching logic of its own is a defect.

`∀ claim, page`: the rule's verdict equals the predicate on the primitive's result.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_each_verdict_rule_is_one_predicate_over_one_primitives_result`.

### Every equivalence the axioms name leaves the verdict unchanged

**Follows from:** Every script alike (A5), Same drawing, same score (A2).

The verdict is unchanged by a renaming of scripts, a change of numeral system or a change of rendering of the same text.

`∀ claim, page`: the verdict on the claim and the page equals the verdict on both written in another numeral system, another script of the same facts, or another rendering of the same drawing.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_numeral_invariance_across_all_script_forms_and_contexts`, `test_every_number_bearing_witness_holds_across_all_eleven_numeral_systems`, `test_decimal_numeral_systems_obey_the_same_quantity_laws_as_ascii_digits`.

### A count and a sequence do not depend on the claim and are invariant like a match

**Follows from:** One reading for everything (A1), Every script alike (A5).

The windows a count or a sequence works from are the windows of the page's one reading: they do not depend on which other claim ran, and a renaming of the numeral system of both claim and page changes neither the count nor the sequence verdict.

`∀ claim, page`: the count and the sequence verdict are equal before and after another claim ran, and equal on the page and claim written in another numeral system.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_a_count_and_a_sequence_do_not_depend_on_the_claim_and_are_invariant_like_a_match`.

### The work of a count and of a sequence is bounded in the page

**Follows from:** Edit cost (D3), Count and order (D5).

Count work is `O(W log W)` and sequence work is `O(L·W²)`, with `W ≤` the page's token count (so polynomial in page length; linear when no gap rule applies).

`∀ claims, k`: with `L` anchor steps and at most `W ≤ |page|` windows per anchor, count work is `O(W log W)`, gap-free sequence work is at most `L · 2W`, and sequence work with a gap rule is at most `L · W²` gap calls.

- **Applies to:** match, count and sequence.
- **Kind:** invariance.
- **Tested by:** `test_the_work_of_a_count_and_of_a_sequence_grows_at_most_linearly_in_the_page`.

---

## 1. Scope and principle

**Scope.** This specification governs the OPS text-family scorer: `present` (text, number, plain LaTeX, non-plain LaTeX), `absent`, `repeat`, `order`, and `blank_field`.

**Containers.** Table (`table_cell`, `max_tables`, `empty_cell_ratio`, `no_block_in_cell`), format (`format`, `heading_levels`, `list_markers`) and layout (`layout_kind`, `layout_absent`) tests are governed by [section 7b](#7b-containers-tables-format-and-layout).

**Guards.** The text guards (`no_invented_text`, `no_excess_repeats`, `page_near_empty`) are verdict rules over `match` and `count` read by the same reader; their propositions are the guard propositions after the verdict rules family. A guard proposition holds for every valid value of the guard's numbers (each a whole number of at least one, and `min_span ≤ run`); a test may name its numbers, the defaults apply otherwise, and a default is one instance of the proposition, never its statement.

**Out of scope.** Figure (`figure_text`, `alt_text`) tests are outside this pass.

**Principle.** Every text-family test passes through one pipeline:

```
HTML output o  ──▶  one reader + fold chain R(o)  ──▶  match(g, out; kind, point, k, projection)  ──▶  count | seq  ──▶  verdict
```

Every proposition below has a plain-English name, a one-sentence statement, a formal statement, a domain predicate on the operation parameters, a kind, and a cost bound. Each family has one test file in `tests/laws/` (`test_match.py`, `test_count.py`, `test_seq.py`, `test_presets.py`) with tests in the exact order of this document.

### Proposition index

| Family | File | Propositions (in order) |
|---|---|---|
| `reader` | `tests/laws/test_reader.py` | [Missing HTML fails](#missing-html-fails) · [Degenerate HTML fails](#degenerate-html-fails) · [Token stream never depends on the claim](#token-stream-never-depends-on-the-claim) · [The reader reads text as the HTML standard parses it](#the-reader-reads-text-as-the-html-standard-parses-it) · [The gold is read exactly as the output reads the same text in one paragraph](#the-gold-is-read-exactly-as-the-output-reads-the-same-text-in-one-paragraph) · [The tokens tile the text exactly](#the-tokens-tile-the-text-exactly) · [A spacing accent is a visible character](#a-spacing-accent-is-a-visible-character) · [Windows cross cell seams but never row edges](#windows-cross-cell-seams-but-never-row-edges) |
| `match` | `tests/laws/test_match_*.py` | [Verdict is pure](#verdict-is-pure) · [An anchor matches when its text is equal after folding](#an-anchor-matches-when-its-text-is-equal-after-folding) · [A match covers at least one content cell](#a-match-covers-at-least-one-content-cell) · [No text span crosses an image](#no-text-span-crosses-an-image) · [Work stays within the bound](#work-stays-within-the-bound) · [Same rendering, same verdict](#same-rendering-same-verdict) · [Skippable cells never break a match](#skippable-cells-never-break-a-match) · [An edit costs one on an editable cell](#an-edit-costs-one-on-an-editable-cell) · [Atomic quantities never change under an edit](#atomic-quantities-never-change-under-an-edit) · [A fold never changes how many cells a page has](#a-fold-never-changes-how-many-cells-a-page-has) · [Looser levels and larger budgets never lose a match](#looser-levels-and-larger-budgets-never-lose-a-match) · [cased keeps character case while folded folds it](#cased-keeps-character-case-while-folded-folds-it) · [Ordinary word case is ignored at folded and exact at cased](#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased) · [Matching obeys the same propositions across every Unicode script](#matching-obeys-the-same-propositions-across-every-unicode-script) · [The Thai and Lao sara am is one letter however encoded](#the-thai-and-lao-sara-am-is-one-letter-however-encoded) · [A decimal is bounded by every slash form](#a-decimal-is-bounded-by-every-slash-form) · [A number inside a fraction or mixed number matches on its own](#a-number-inside-a-fraction-or-mixed-number-matches-on-its-own) · [A blank is free exactly when removing it leaves the token sequence unchanged](#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged) · [A fraction written in its linear notation is the fraction](#a-fraction-written-in-its-linear-notation-is-the-fraction) · [In a claim that writes a quantity and its percent or currency sign the blank between them is free](#in-a-claim-that-writes-a-quantity-and-its-percent-or-currency-sign-the-blank-between-them-is-free) · [A bare number is found only as its own token](#a-bare-number-is-found-only-as-its-own-token) · [Each fold family folds exactly the set it names](#each-fold-family-folds-exactly-the-set-it-names) · [A box glyph carries a state](#a-box-glyph-carries-a-state) · [A Persian yeh or keheh is the Arabic letter its joining form shows](#a-persian-yeh-or-keheh-is-the-arabic-letter-its-joining-form-shows) · [Gluing a letter to a word edge breaks an exact match](#gluing-a-letter-to-a-word-edge-breaks-an-exact-match) · [Changing a math symbol breaks a non-plain match](#changing-a-math-symbol-breaks-a-non-plain-match) · [Plain LaTeX matches as text with scripts kept](#plain-latex-matches-as-text-with-scripts-kept) · [A claim may match a contiguous piece of a display equation](#a-claim-may-match-a-contiguous-piece-of-a-display-equation) · [A maths font is a distinct symbol and upright is italic](#a-maths-font-is-a-distinct-symbol-and-upright-is-italic) · [Size and spacing in maths draw nothing and bracket shape counts](#size-and-spacing-in-maths-draw-nothing-and-bracket-shape-counts) · [A row break of a matrix or an aligned display is a boundary of a maths claim](#a-row-break-of-a-matrix-or-an-aligned-display-is-a-boundary-of-a-maths-claim) · [An aligned display is an unfenced matrix](#an-aligned-display-is-an-unfenced-matrix) · [No equation claim is made over a commutative diagram](#no-equation-claim-is-made-over-a-commutative-diagram) · [Script punctuation equals its Latin counterpart at folded and differs at cased](#script-punctuation-equals-its-latin-counterpart-at-folded-and-differs-at-cased) · [A joiner that draws something is part of its word; one that draws nothing is dropped](#a-joiner-that-draws-something-is-part-of-its-word-one-that-draws-nothing-is-dropped) · [A LaTeX claim matches a whole expression, never across an operator at either edge](#a-latex-claim-matches-a-whole-expression-never-across-an-operator-at-either-edge) · [A sentence stop beside a maths span is not part of the maths](#a-sentence-stop-beside-a-maths-span-is-not-part-of-the-maths) · [A dollar sign that pairs as a span delimiter draws nothing; every other one is a literal character](#a-dollar-sign-that-pairs-as-a-span-delimiter-draws-nothing-every-other-one-is-a-literal-character) · [A dollar sign opens a maths span only where a closing one leaves maths between them](#a-dollar-sign-opens-a-maths-span-only-where-a-closing-one-leaves-maths-between-them) · [A change of numeral system inside a digit run is a token edge](#a-change-of-numeral-system-inside-a-digit-run-is-a-token-edge) · [Two letters with only an optional run between them are adjacent](#two-letters-with-only-an-optional-run-between-them-are-adjacent) · [A superscript run is an optional mark only when glued to the end of a word](#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word) · [A hyphen after a letter is its own cell, not the sign of the number that follows](#a-hyphen-after-a-letter-is-its-own-cell-not-the-sign-of-the-number-that-follows) · [Stacked indices read alike however they are written](#stacked-indices-read-alike-however-they-are-written) · [The reader imposes no order the drawing lacks](#the-reader-imposes-no-order-the-drawing-lacks) · [A source blank inside a maths span draws nothing](#a-source-blank-inside-a-maths-span-draws-nothing) · [An n-ary operator drawn with a limit is its binary form](#an-n-ary-operator-drawn-with-a-limit-is-its-binary-form) · [A function name and its argument are set apart](#a-function-name-and-its-argument-are-set-apart) · [A line of LaTeX that holds no prose word is a display math span](#a-line-of-latex-that-holds-no-prose-word-is-a-display-math-span) · [A script ending in a digit is not found before a decimal part](#a-script-ending-in-a-digit-is-not-found-before-a-decimal-part) · [Only a number after dot leaders is an equation number](#only-a-number-after-dot-leaders-is-an-equation-number) · [A raw percent in a display is its printed sign](#a-raw-percent-in-a-display-is-its-printed-sign) · [A transpose is one reading however it is written](#a-transpose-is-one-reading-however-it-is-written) · [Equivalent double delimiters read alike and a single delimiter is distinct](#equivalent-double-delimiters-read-alike-and-a-single-delimiter-is-distinct) · [An array's alignment specification and a tag or label are layout and metadata](#an-arrays-alignment-specification-and-a-tag-or-label-are-layout-and-metadata) · [A narrow space between digits joins them and a wide one ends the run](#a-narrow-space-between-digits-joins-them-and-a-wide-one-ends-the-run) · [A script on a digit run applies to the whole number the run forms](#a-script-on-a-digit-run-applies-to-the-whole-number-the-run-forms) · [A blank is not a letter](#a-blank-is-not-a-letter) · [Moving a script's group without visible delimiters changes nothing](#moving-a-scripts-group-without-visible-delimiters-changes-nothing) · [Exact equality is symmetric and transitive](#exact-equality-is-symmetric-and-transitive) · [Folding twice is folding once](#folding-twice-is-folding-once) · [The first window exists exactly when any window exists](#the-first-window-exists-exactly-when-any-window-exists) · [A test's own identifications only add matches and its separations only remove them](#a-tests-own-identifications-only-add-matches-and-its-separations-only-remove-them) · [Splitting a paragraph at a space keeps a match](#splitting-a-paragraph-at-a-space-keeps-a-match) · [A page may close or open the bracket a gold leaves open](#a-page-may-close-or-open-the-bracket-a-gold-leaves-open) · [A changed number or a word inside the closed bracket still fails](#a-changed-number-or-a-word-inside-the-closed-bracket-still-fails) · [Spacing or a stop beside a root sign never changes an equation verdict](#spacing-or-a-stop-beside-a-root-sign-never-changes-an-equation-verdict) · [A changed radicand or symbol still fails beside spacing](#a-changed-radicand-or-symbol-still-fails-beside-spacing) |
| `count` | `tests/laws/test_count.py` | [Positive count passes on its own answer](#positive-count-passes-on-its-own-answer) · [Silent output passes only when zero is allowed](#silent-output-passes-only-when-zero-is-allowed) · [Overlapping windows are counted once](#overlapping-windows-are-counted-once) · [Widening the count range preserves a pass](#widening-the-count-range-preserves-a-pass) · [Adding unrelated text never breaks a found claim](#adding-unrelated-text-never-breaks-a-found-claim) · [Adding a copy raises the count by one](#adding-a-copy-raises-the-count-by-one) · [Zero count and at least one are complements at equal budget](#zero-count-and-at-least-one-are-complements-at-equal-budget) |
| `seq` | `tests/laws/test_seq.py` | [Sequence passes on its own answer](#sequence-passes-on-its-own-answer) · [Silent output fails every sequence](#silent-output-fails-every-sequence) · [Sequence anchors obey match invariances](#sequence-anchors-obey-match-invariances) · [Swapping ordered anchors breaks order](#swapping-ordered-anchors-breaks-order) · [Anchor budgets are monotone and independent](#anchor-budgets-are-monotone-and-independent) · [Gap constraints accept allowed fillers and reject violations](#gap-constraints-accept-allowed-fillers-and-reject-violations) · [Quantifiers match existence and universal conjunction](#quantifiers-match-existence-and-universal-conjunction) · [Extra stop outside the region leaves blank field unchanged](#extra-stop-outside-the-region-leaves-blank-field-unchanged) · [A closing sequence anchor may be the end of the page](#a-closing-sequence-anchor-may-be-the-end-of-the-page) · [The gap ends at the nearest closing anchor or the end of the page](#the-gap-ends-at-the-nearest-closing-anchor-or-the-end-of-the-page) · [A stop includes a printed item number directly before it](#a-stop-includes-a-printed-item-number-directly-before-it) · [A window inside a longer anchor belongs to that anchor](#a-window-inside-a-longer-anchor-belongs-to-that-anchor) · [Adjacent claims in one match are a sequence with an empty gap](#adjacent-claims-in-one-match-are-a-sequence-with-an-empty-gap) |
| `presets` | `tests/laws/test_presets.py` | [A silent output passes every negative claim and fails every positive one](#a-silent-output-passes-every-negative-claim-and-fails-every-positive-one) · [Absent is never present](#absent-is-never-present) · [A length-derived budget counts cells, not code points](#a-length-derived-budget-counts-cells-not-code-points) · [Number verdict rule equals exact text](#number-verdict-rule-equals-exact-text) · [Order verdict rule implies both anchors are present](#order-verdict-rule-implies-both-anchors-are-present) · [Repeat verdict rule agrees with present and absent](#repeat-verdict-rule-agrees-with-present-and-absent) · [Blank field verdict rule implies its label is present](#blank-field-verdict-rule-implies-its-label-is-present) · [A blank field is blank when only blanks stand after its label up to its stop](#a-blank-field-is-blank-when-only-blanks-stand-after-its-label-up-to-its-stop) · [A page invents text when a run of its content cells lies in no covered window](#a-page-invents-text-when-a-run-of-its-content-cells-lies-in-no-covered-window) · [A page repeats excessively when a run is written twice and each of its cells exceeds the gold](#a-page-repeats-excessively-when-a-run-is-written-twice-and-each-of-its-cells-exceeds-the-gold) · [A blank page yields at most max_cells content cells](#a-blank-page-yields-at-most-max_cells-content-cells) · [The text guards judge the page outside figure regions](#the-text-guards-judge-the-page-outside-figure-regions) · [A page that writes a passage many times is graded by the tests that see it](#a-page-that-writes-a-passage-many-times-is-graded-by-the-tests-that-see-it) · [A page invents text in its declared scope](#a-page-invents-text-in-its-declared-scope) |
| `primitives` | `tests/laws/test_primitive_guarantees.py` | [A claim is found exactly when some window of the page costs at most the budget](#a-claim-is-found-exactly-when-some-window-of-the-page-costs-at-most-the-budget) · [More budget never loses a find](#more-budget-never-loses-a-find) · [A looser level never loses a find](#a-looser-level-never-loses-a-find) · [Content outside a window never removes a find](#content-outside-a-window-never-removes-a-find) · [The page's reading does not depend on the claim](#the-pages-reading-does-not-depend-on-the-claim) · [Work is bounded in the page](#work-is-bounded-in-the-page) · [A count of one or more is exactly a find](#a-count-of-one-or-more-is-exactly-a-find) · [A count is the largest set of non-overlapping windows](#a-count-is-the-largest-set-of-non-overlapping-windows) · [A count is monotone and disjoint content never lowers it](#a-count-is-monotone-and-disjoint-content-never-lowers-it) · [A sequence holds exactly when matching windows follow in order](#a-sequence-holds-exactly-when-matching-windows-follow-in-order) · [A sequence inherits the match guarantees per anchor](#a-sequence-inherits-the-match-guarantees-per-anchor) · [A gap constraint reads only the text between two windows](#a-gap-constraint-reads-only-the-text-between-two-windows) · [Every primitive and every verdict rule returns a verdict on every input](#every-primitive-and-every-verdict-rule-returns-a-verdict-on-every-input) · [A change outside a window never changes that window's verdict](#a-change-outside-a-window-never-changes-that-windows-verdict) · [The edit cost is zero exactly for equal cells, symmetric, and monotone in the level](#the-edit-cost-is-zero-exactly-for-equal-cells-symmetric-and-monotone-in-the-level) · [Each fold is idempotent](#each-fold-is-idempotent) · [The verdict does not depend on evaluation order or caching](#the-verdict-does-not-depend-on-evaluation-order-or-caching) · [Each verdict rule is one predicate over one primitive's result](#each-verdict-rule-is-one-predicate-over-one-primitives-result) · [Every equivalence the axioms name leaves the verdict unchanged](#every-equivalence-the-axioms-name-leaves-the-verdict-unchanged) · [A count and a sequence do not depend on the claim and are invariant like a match](#a-count-and-a-sequence-do-not-depend-on-the-claim-and-are-invariant-like-a-match) · [The work of a count and of a sequence is bounded in the page](#the-work-of-a-count-and-of-a-sequence-is-bounded-in-the-page) |
| `containers` | `tests/laws/test_containers.py` | [A whole-cell claim reads as the same text in a paragraph](#a-whole-cell-claim-reads-as-the-same-text-in-a-paragraph) · [A relation text is read as a cell claim](#a-relation-text-is-read-as-a-cell-claim) · [A span is notation for repeating the cell](#a-span-is-notation-for-repeating-the-cell) · [A blank under a flattened span continues it](#a-blank-under-a-flattened-span-continues-it) · [Header writing is one head](#header-writing-is-one-head) · [A bold cell in a body row is not a head](#a-bold-cell-in-a-body-row-is-not-a-head) · [A blank field below a header row is the same for every header writing](#a-blank-field-below-a-header-row-is-the-same-for-every-header-writing) · [Every lane has a head and the heading path only grows downward](#every-lane-has-a-head-and-the-heading-path-only-grows-downward) · [A spanning label and a group row are one row group](#a-spanning-label-and-a-group-row-are-one-row-group) · [A pipe table and an HTML table read the same grid](#a-pipe-table-and-an-html-table-read-the-same-grid) · [Neighbours are symmetric](#neighbours-are-symmetric) · [Added content never loses a cell pass](#added-content-never-loses-a-cell-pass) · [A blank cell is one thing in every test](#a-blank-cell-is-one-thing-in-every-test) · [The end of a table is a blank field](#the-end-of-a-table-is-a-blank-field) · [The table guards judge slots of tables outside figures](#the-table-guards-judge-slots-of-tables-outside-figures) · [A table guard is the text guard run on the cells](#a-table-guard-is-the-text-guard-run-on-the-cells) · [Every image the output draws carries alt text](#every-image-the-output-draws-carries-alt-text) · [Every table counts, however it is written](#every-table-counts-however-it-is-written) · [A table's shape is judged on the table that holds its anchors](#a-tables-shape-is-judged-on-the-table-that-holds-its-anchors) · [A format attribute is not part of a cell's identity](#a-format-attribute-is-not-part-of-a-cells-identity) · [One attribute has one form](#one-attribute-has-one-form) · [A format claim is a claim on an attribute of located cells](#a-format-claim-is-a-claim-on-an-attribute-of-located-cells) · [A negative format claim is not a positive one](#a-negative-format-claim-is-not-a-positive-one) · [Splitting a bold run at a blank keeps a format verdict](#splitting-a-bold-run-at-a-blank-keeps-a-format-verdict) · [Heading levels are read only in order](#heading-levels-are-read-only-in-order) · [A list bullet is one bullet cell and never text](#a-list-bullet-is-one-bullet-cell-and-never-text) · [A heading or an item begins after its marker](#a-heading-or-an-item-begins-after-its-marker) · [A heading is its first line](#a-heading-is-its-first-line) · [A numbered item has a numeral bullet](#a-numbered-item-has-a-numeral-bullet) · [The holder of a place does not depend on block order](#the-holder-of-a-place-does-not-depend-on-block-order) · [A looser kind never loses a layout pass, and blocks elsewhere never move the holder](#a-looser-kind-never-loses-a-layout-pass-and-blocks-elsewhere-never-move-the-holder) · [Layout absence is the dual of presence and reads no text](#layout-absence-is-the-dual-of-presence-and-reads-no-text) |

---

## 2. The token stream and reading chain

An output `o ::= html(s)` is parsed once (WHATWG), pruned of hidden elements, and read into one claim-independent token stream `R(o) = t₁…tₙ`:

```
t   ::= (cls, text, block, line, span, markup, vis, cell?)
cls ::= Word | Qty | Sym | Space | Break | Mark | Wrap | HardEdge
vis ::= visible | alt | hidden | struck
```

- **Hard unit edges (not a parameter).** The reader emits a `HardEdge` boundary at every table row edge and every boundary between a table cell and prose outside the table. Inside one table row, adjacent cells are separated by one blank (`Space`). No `match` window crosses a `HardEdge`.
- **Inline maths expansion.** A maths span is read as the text KaTeX draws for it (KaTeX only turns TeX into the symbols it draws; there is no maths tokenizer of our own): its tokens are ordinary tokens of the classes above, marked as drawn by maths, the same tokens as the same drawing in HTML or Unicode (A1, A2). A window may span a maths span's tokens and adjacent prose tokens in reading order.
- **Stream-level rules.** `slash_bounds` (slash-delimited boundaries) is a rule of the stream and window edges, never a per-claim flag. A cell seam within a row is one blank, just like a typed blank.
- **Blank cost.** A blank costs one edit, deleted from the claim or inserted from the page, unless a proposition types it optional (a blank beside punctuation, a unit, a currency sign or a mark, a site's own blank): an optional blank is free on either side. A fraction is one atom in every writing (`¼`, `1⁄4`, `$\frac{1}{4}$`): it has no blank cell inside it, and the blank at its edge keeps it apart from a digit or letter glued to it, never from a blank, a break or the text's edge.
- **Visibility.** `hidden` tokens are absent from every projection. `alt` tokens appear only in `projection = visible+alt` (used by `figure_text`, never by text-family verdict rules). `struck` tokens (`<s>`, `<del>`, `\sout{…}`) are skippable cells controlled by the reader's visibility rule.
- **Fold chain.** Levels are ordered `cased ⊑ folded` (`chain/core.py`). `≡_p` is the equivalence relation generated by all folds at or before `p` (plus declared `args.equiv`), applied identically to `o` and `g`.
- **Shared definitions:**
  - *Ordinary word:* a `Word` token not a comb field (`comb_runs`), not a line-end wrap hyphen, not drawn by a maths span, and not carrying a case-folding exception (`İ`, `ı`, `ß`).
  - *Editable cell:* a grapheme cluster inside a word that is not an atomic class (quantity, sign, glued unit, enclosed numeral, checkbox state, glued edge) and not a zero-cost fold-free cell (free space, free break, optional mark, wrap hyphen).
  - *Skippable cell* (the one definition; D2, D3, D8 and the propositions link here): a part of the page the reader marks as free to leave out, and so free on the page and required of no claim: a struck run (`vis == struck`), a comb field, a footnote mark (`cls == Mark`), a leader run, and a bullet or line-start enumerator. A superscript or subscript run after a number is that number's exponent atom (proposition [cased keeps character case while folded folds it](#cased-keeps-character-case-while-folded-folds-it)), never a footnote mark, so it is not a skippable cell.

---

## 3. Family 1: `match`

`match(g, out, *, kind, point, k, projection) → Set[Window]` searches for windows of claim `g` in `R(out)` with `kind ∈ {text, latex}`, `point ∈ {cased, folded}`, edit budget `k ∈ ℕ`, and `projection ∈ {visible, visible+alt}`. Explanation (`OPB_EXPLAIN`) is a separate pass outside `match`. Let `V` be one verdict evaluation, `m = |cells(g)|`, `n = |cells(o)|`.

### Verdict is pure

**Follows from:** One reading for everything (A1), Same input, same verdict (D1).

Scoring a claim on an output gives the same verdict regardless of batch order, cache state, or `OPB_EXPLAIN`.

`∀ c, o`: `v(c, o)` is a pure function of `(c, o)`, invariant under batching, test ordering, page-cache reuse, scoring other claims in between, and `OPB_EXPLAIN ∈ {0, 1}`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all OPS text-family presets`, page checks: any HTML (including missing/degenerate).
- **Applies to:** all OPS text-family claims (`True`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (3 calls per claim), plus a bounded comparison before and after 200 other cases.

### An anchor matches when its text is equal after folding

**Follows from:** Edit cost (D3), Match (D4).

An anchor cell matches an output cell if and only if substituting the two costs zero after folding, so anchor slicing never drops a valid match.

`∀ g, o, rules`: `anchor_equal(g, o, rules) ⇔ sub(g, o, rules) == 0` and `sub(cost_key(g), cost_key(o), rules) == sub(g, o, rules)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset ∈ all text-chain presets`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all chain cells (`kind == text`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (cell-pair check).

### A match covers at least one content cell

**Follows from:** Edit cost (D3).

A match is a window of the page that holds at least one content cell: a window of blanks, breaks and edges alone never matches, at any budget, however many edits the claim is allowed, and on any page (one with blanks, empty cells or no text).

`∀ claim` made of blanks only (spaces, no-break and wide spaces, a line break), `∀ k ≥ 0`, `∀ page`: `found(claim, page, k) == False`.

- **Preconditions:** `preset == present.text`, `point ∈ {cased, folded}`, page checks: non-missing HTML.
- **Applies to:** text claims of blanks alone.
- **Kind:** flip.
- **Cost:** `O(1)·V` (1 call per witness).

### No text span crosses an image

**Follows from:** Edit cost (D3).

An image is a floating element: the reader emits one image cell for it (a noncharacter mark), and each test reads that cell by one proposition. For `present`, `order`, `repeat` and `absent` it is a boundary, like the edge of a table cell: no window of text spans it, at any budget, so a claim that spans an inline image fails and a claim beside it passes. For `blank_field` it is content: a field holding an image is not blank.

`∀ claim, k ≥ 0`: `found("x y", "<p>x<img>y</p>", k) == False` and `found("x", "<p>x<img>y</p>", k) == True` (for claims of at least `k + 1` cells each side); `blank_field(label)` fails on `label <img>`.

- **Preconditions:** `preset ∈ {present.text, absent, repeat, order, blank_field}`, page checks: non-missing HTML.
- **Applies to:** text claims on a page with an image.
- **Kind:** flip.
- **Cost:** `O(1)·V` (1 call per witness).

### Work stays within the bound

**Follows from:** Edit cost (D3).

Reader and search work stay within the deterministic bound as output size doubles. The bound holds by construction: a breach is a scorer defect, never an outcome of the page. The test suite runs with the bound enforced, so a breach fails the suite; at scoring time a breach leaves the verdict as computed and the result carries an explicit `bounded` reason beside it, never a silent warning.

`∀ c, o, k ≥ 0`: `diff_cells ≤ 4_000_000 + 100·|o|`, `emit_runs ≤ 1000 + 50·|o|`, `states ≤ 16·(m + 1)·(n + 1)` at every budget `k`, not only at `k = 0` (`work.py`); on doubling output length `N → 2N`, `work(2N) / work(N) ≤ 4`; a breach fails the suite (enforced) and, at scoring time, adds the reason `bounded` to the result without changing its verdict.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML (a breach adds the reason `bounded`).
- **Applies to:** all text claims (`preset == present.text`) at every budget `k ≥ 0`.
- **Kind:** definition.
- **Cost:** `O(log N)·V` (doubling series `N = 256, 512, 1024`).

### Missing HTML fails

**Follows from:** Page checks (D7).

An output with missing or null HTML fails every text-family test.

`∀ c`: `o.html is None ⇒ v(c, o) = fail`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all OPS text-family presets`, page check: `o.html is None` (missing HTML page check).
- **Applies to:** all OPS text-family claims (`True`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 calls per claim).

### Degenerate HTML fails

**Follows from:** Page checks (D7).

An output that exceeds the structural degeneracy cap fails every text-family test, including negative tests.

`∀ c`: if `o` exceeds the structural cap in `degenerate.py` (with unclosed-tag depth clamped at `≥ 0`), `v(c, o) = fail`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all OPS text-family presets` (including `absent`), page check: `o` exceeds `degenerate.py` structural cap (degenerate HTML page check).
- **Applies to:** all OPS text-family claims (`True`, including `hi == 0`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (1 call per verdict rule).

### Same rendering, same verdict

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Numbers are never edited (A4), Looser never loses (A6), What the page shows (D2), Match levels (D9).

A page is read for what it shows, never for how it is written (an `<ol>` item renders its numeral, so a typed `1.` and the list item read alike at both levels): the same rendered content gives the same tokens and so the same verdict, whatever markup, encoding or maths spelling writes it. Inert wrappers, hidden and alt text, formatting around a maths span, an equivalent fold of a character, an equivalent KaTeX rendering of an expression, a number or a piece of text written in maths and the same written in prose, are each one rendering. HTML `sup` and `sub`, Unicode script glyphs, and TeX caret and underscore are alternate writings of one superscript or subscript form; the same form in any of them gives the same verdict at both levels.

`∀ g, o, o′`: `shown(o) = shown(o′) ⇒ match(g, o) = match(g, o′)`, where `shown` is the token stream `R` (after the fold of the level, for the fold cases) and the cases below name the writings that read to one stream. A change that is not one of these writings (a changed symbol, digit or word) is not covered and fails.

- **Kind:** preserve.
- **Cases** (each is one formal proposition below; the first two are tested in `tests/laws/test_reader.py`, the rest in `tests/laws/test_match_*.py`): inert markup; hidden and alt text; formatting wrappers around maths; folds at the claim's level; KaTeX renderings; inline maths as the text it renders; a number in a maths structure as in prose.

#### Inert markup is invisible

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

Wrapping or prefixing an output with inert markup that emits no tokens leaves the verdict unchanged.

`∀ c, o, o′`: `π_projection(R(o)) = π_projection(R(o′)) ⇒ match(g, o) = match(g, o′)`.
- **Container swaps that preserve the verdict:** inert inline/block wrappers (`<span>`, `<div>`, `<b>`, `<i>`, `<section>`, empty `<table></table>`) and swapping adjacent cells within one table row with one space (`<td>a</td><td>b</td>` ↔ `<p>a b</p>`).
- **Container swaps that do NOT preserve a single-window verdict:** crossing a table row edge (`<tr><td>a</td></tr><tr><td>b</td></tr>`) or a table-to-prose boundary (`<table><tr><td>a</td></tr></table><p>b</p>`).

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all OPS text-family presets`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all OPS text-family claims (`True`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (4 calls per claim).

#### Hidden and alt text are invisible

**Follows from:** What the page shows (D2).

Hidden HTML elements and image `alt` attributes add no tokens to the visible projection.

`∀ c, o` with `projection == visible`: adding `display:none`, `hidden`, `<script>`, `<style>`, or `<img alt="...">` leaves `match(g, o)` unchanged.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all visible-projection presets`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all claims on the visible projection (`projection == visible`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2–5 calls per claim).

#### Mark wrappers around maths are invisible

**Follows from:** Same drawing, same score (A2).

Inline formatting wrappers (`<b>`, `<i>`, `<strong>`, `<em>`) around a maths span are invisible and leave the match unchanged.

`∀ x` and output `o` wrapping a maths span in inline formatting tags (`<b>$x$</b>`, `<i>$$x$$</i>`): `match(x, o; cased, 0, visible) = match(x, unwrap(o); cased, 0, visible)`.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all LaTeX claims (`preset ∈ {present.latex.plain, present.latex.non_plain}`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per claim).

#### Equivalent folds preserve a match

**Follows from:** Same drawing, same score (A2), Looser never loses (A6).

Rewriting an output or claim into an equivalent folded form at the claim's level leaves the verdict unchanged.

`∀ g, o, o′`: `o ≡_point o′` (including NFD accents, whitespace runs, and declared `args.equiv`) `⇒ match(g, o) = match(g, o′)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all text presets`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all text claims (`kind == text`).
- **Kind:** preserve.
- **Cost:** `O(F·s)·V` (2–4 calls per claim).

#### Equivalent KaTeX renderings preserve a math match

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

LaTeX expressions with equal KaTeX symbol lists match identically across script order, redundant braces, display style, fence sizes, and TeX spacing.

`∀ x, x′` with equal KaTeX symbol lists: `match(x, o) = match(x′, o)`. Explicitly:
- **script order:** `z_1^2 ≡ z^2_1`;
- **redundant braces:** `{x} ≡ x`, `x^{2} ≡ x^2`;
- **display style:** `\frac{a}{b} ≡ \dfrac{a}{b} ≡ \tfrac{a}{b}`, and `$x$` ≡ `$$x$$` ≡ `\(x\)` ≡ `\[x\]`;
- **fence sizes and TeX spacing:** `\left(x\right) ≡ (x)`, `\alpha+1 ≡ \alpha + 1 ≡ \alpha\,+\,1`: stated once in proposition [Size and spacing in maths draw nothing and bracket shape counts](#size-and-spacing-in-maths-draw-nothing-and-bracket-shape-counts).

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all LaTeX claims (`preset ∈ {present.latex.plain, present.latex.non_plain}`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (5–8 calls per claim).

#### Inline maths reads as the text it renders

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A text claim matches output that writes the same text as an inline maths span (`$\pm 0.2\%$` = `±0.2%`, `kg/m$^2$` = `kg/m²` = `kg/m<sup>2</sup>`, `$(1,1) = 2$` = `(1,1) = 2`).

`∀ g` (text claim) and output `o` spelling part or all of `g` as inline LaTeX whose rendered text equals `g` at `point`: `match(g, o; text, point, k, visible) ≠ ∅`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims (`kind == text`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (per witness).

#### A number in a maths structure matches as the same number in prose

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Numbers are never edited (A4), What the page shows (D2).

A number placed in inline maths is read as the same atomic quantity as in prose. Every Unicode vulgar-fraction glyph with a fraction decomposition has the same verdict as its rendered TeX and fraction-slash forms, with or without a leading whole number. This applies to numerators, denominators, square-root arguments, and plain maths, for integers, decimals, grouped numbers, and signed numbers. Changing or truncating the number does not match the original quantity.

`∀ n, structure, point ∈ {folded, cased}`: a text claim `n` matches both `<p>n</p>` and the same `n` in the maths structure at `k = 0`; a changed digit or truncated quantity fails in both.

- **Preconditions:** `preset == present.text`, `point ∈ {folded, cased}`, `k = 0`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** integer, decimal, grouped, and signed quantities in fraction parts, square roots, and plain maths.
- **Kind:** preserve / flip.
- **Cost:** generated product of structures, number shapes, levels, and mutations.

#### A typed caret exponent is the superscript run it writes

**Follows from:** Same drawing, same score (A2) (the caret is a linear notation).

Outside maths, `base^exp` is the base followed by a superscript run, in the claim and on the page alike: `10^2` is `10²`, `x^4` is `x⁴`, `m^-1` is `m⁻¹`, and at `folded` `kg/m^2` is found in `kg/m2` (at `cased` a superscript run keeps its form, so it is not). A caret with no base, with a space after it or with no exponent stays a caret. A bare exponent is one run: a signed number (digits with at most one decimal point: `x^2.5`) or a letter run with trailing digits (`e^x7`, `e^xa`); a run that starts with a digit ends at its last digit, so `x^2y` is `x²` followed by the baseline `y`, and not `x²ʸ`. Each caret is read by itself, with the character written before it as its base and no context: plain-text caret notation has one superscript level, so carets never nest, and `x^2^3` is `x²³`, `x^2^-3` is `x²⁻³` and `x^a^b` is `xᵃᵇ`.

`∀ (a, b, w, c)` in `_CARET_ROWS`: the claim `a` finds the page `b` exactly when `w` at `folded` and exactly when `c` at `cased`, `k = 0`.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_typed_caret_exponent_is_the_superscript_run_it_writes`.

#### A markdown output reads as its html with maths and tables held out

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A markdown output is read as its html with its maths spans and tables held out of the markdown parse, and holding is invisible to it: emphasis beside a held span opens and closes as beside the text the span stands for.

`∀ span, mark`: `**a** $x$**. Later we show** $y$ **b**` bolds three runs.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_markdown_output_reads_as_its_html_with_maths_and_tables_held_out`.

### Token stream never depends on the claim

**Follows from:** One reading for everything (A1).

The reader produces one token stream from the output alone, without inspecting the claim.

`∀ o, g₁, g₂`: `R(o)` is identical regardless of `g₁` or `g₂`; `slash_bounds` lives on the stream and window edges rather than as a per-claim reader parameter.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all OPS text-family claims (`preset == present.text ∧ k == 0`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 calls).

### The reader reads text as the HTML standard parses it

**Follows from:** What the page shows (D2).

The reader reads text as the WHATWG HTML standard parses it, so a U+0000 (NUL) character token in body text is ignored by the tree builder (`re\x00sign` parses as `resign`).

`∀ g` (an exact word) and `o` inserting `U+0000` inside `g` in body text (e.g. `<p>re\x00sign</p>` for `resign`): WHATWG's `in body` insertion mode drops the `U+0000` token, so `match(g, o; text, folded, 0, visible) ≠ ∅`.

- **Preconditions:** `point == folded`, `k = 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** exact text claims (`preset == present.text ∧ k == 0`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (1 call per witness).

#### A stray `<` is text

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A `<` directly before a letter that no `>` closes before the next `<` or the end of the page is text, and the text after it stays visible; a closed tag is read as a tag.

`∀ w`: `p <q and Total due` and `if x <y then` hold `Total due` and `y then`.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_stray_less_than_is_text`.

### The gold is read exactly as the output reads the same text in one paragraph

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

The gold claim is tokenized identically to the same text wrapped in one HTML paragraph, at every level (including wrapped hyphens like `re-\nsign`).

`∀ g`: `[(t.cls, t.canon) for t in tokens_of_gold(g)] == [(t.cls, t.canon) for t in tokens_of_output(<p>escape(g)</p>)]`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.text, present.number, absent, repeat, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all single-string text claims (`kind == text ∧ preset ∈ {present.text, present.number, absent, repeat, blank_field}`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (tokenization only).

### The tokens tile the text exactly

**Follows from:** What the page shows (D2).

The tokens of the one reading tile its text exactly, maths spans read as the text they draw included: tokenizing any text covers every character contiguously with no overlap and no character read twice (`"".join(t.text) == text` and `a.end == b.start` for adjacent tokens, including bound quantities inside codes such as `A/9/1₂` and `A/7/1/13²`).

`∀ s`: `toks = tokens(s) ⇒ ("".join(t.text for t in toks) == s) ∧ (∀ i: toks[i].end == toks[i + 1].start)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ all text presets`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all single-string text claims plus bound-quantity tiling witnesses (`TILING_EXAMPLES`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (tokenization only).

### A spacing accent is a visible character

**Follows from:** What the page shows (D2), Edit cost (D3).

A spacing accent is a visible character: normalisation never turns it into a blank, and deleting one costs exactly what deleting one ordinary character of the same class (letter or symbol) costs (always failing at `k = 0`).

`∀ ch` (`cp >= 0x80`) whose NFKC decomposition is `space + combining mark(s)` (enumerated from `unicodedata`, 50 characters): `found("a <ch> b", "<p>a b</p>", cased, k=0) == False`, and its minimal passing budget equals the minimal passing budget of `"a x b"` (when `category(ch)` starts with `"L"`) or `"a @ b"` (otherwise) against `"<p>a b</p>"`.

- **Preconditions:** `point == cased`, `k ∈ {0, 1}`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all text claims across `cased` and `folded`.
- **Kind:** flip / definition.
- **Cost:** `O(1)·V` (all 50 `unicodedata` spacing-accent characters).

### Skippable cells never break a match

**Follows from:** What the page shows (D2), Edit cost (D3), Match (D4), Verdict rules (D6).

A skippable cell is the one defined in [section 2](#2-the-token-stream-and-reading-chain). Inserted into the page at a token edge (before or after a word, at a blank, or as a block of its own), one never turns a passing positive match into a failure at any level, while a struck copy still counts for `absent`. A footnote mark the gold doesn't have never breaks a match, at any level (level controls folds, not site optionality). A struck run or comb field is skipped for free at any length; a glued footnote mark run is free up to `max_mark_run` characters (and a longer glued run is content). A skippable cell carries the blank that sets it apart from its neighbour: the blank beside a struck run is optional with it (`ab` is found in `a <s>b</s>`), and a struck copy is slack, not a copy, for `repeat` (`b` repeated once is met by `b <s>b</s>`). Inserted inside a word, a struck run (`a<s>b</s>a`) is read as the word with the run and as the word without it, and a claim is found in either. An optional run is skipped for free, so two letters with only an optional run between them are adjacent in the reading without it: swapping them is one edit (`ab` is found in `b<s>b</s>a` at one edit, not at none). The test of this proposition generates two shapes: a struck paragraph appended to the page, and a footnote mark `[1]` glued to the end of the claim text.

A run of skippable cells (a superscript run, a struck run) is skipped whole or read whole, never in part: `x²` is not found in `x<sup>-2</sup>` by dropping only the `-`, and `x a y` is not found in `x <del>a b</del> y` by dropping only the `b`.

`∀ g, o, point ∈ {cased, folded}` and skippable cell `σ` (section 2): for `lo ≥ 1`, `match(g, o; point) ≠ ∅ ⇒ match(g, o + σ; point) ≠ ∅`; for `absent` (`hi == 0`), a struck copy of `g` flips pass to fail. A `no_invented_text` test accepts either reading of the output's optional runs.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.text, absent}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims (`kind == text ∧ preset ∈ {present.text, absent}`).
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (1–3 calls per claim).

#### Struck maths is optional

**Follows from:** What the page shows (D2), Edit cost (D3), Match (D4).

Struck maths (`<del>`, `<s>`, `\sout{…}`) is a skippable cell, just as struck prose is, so adding a struck term inside or beside a maths span never breaks a positive match.

`∀ x` and output `o` carrying a struck term inside or beside the maths span (e.g. `$a+\sout{b}+c$` for `a+c`, `$\frac{a}{c}<del>b</del>=1$` for `\frac{a}{c}=1`): `match(x, o; cased, 0, visible) ≠ ∅`.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims (`preset ∈ {present.latex.plain, present.latex.non_plain}`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 examples).

#### A struck term's joining sign is skippable too

**Follows from:** What the page shows (D2), Edit cost (D3), Match (D4).

A struck run is a skippable cell, and the sign that joined a struck term to its expression goes with it. An operator sign (a math sign symbol such as `+ = < > ± ×`; neither the hyphen-minus nor the typographic minus) is a skippable cell too when it is the second of two equal signs with a struck run between them, when it is the only sign beside a struck run that ends the expression (the sign before the run), or when it opens the expression (the sign after the run). A sign that differs from the other, a sign between two terms the claim holds, and a page with nothing struck are read as written. So `a+c` is found in `$a+\sout{b}+c$` and in `a+<del>q</del>+b` for `a+b`, `a+b` in `<s>q</s>+a+b`, and `a+c` is not found in `a+<s>b</s>=c` or in `a+b+c`.

`∀ g, o`: if `o` is a page with a struck run `u` between two equal operator signs, `match(g, o) ≠ ∅` whenever `match(g, o')` does for `o'` with `u` and its second sign removed; the same holds for the sign before a final struck run and the sign after an initial one.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, verdict rule `present` or `absent`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### Windows cross cell seams but never row edges

**Follows from:** Same drawing, same score (A2), Match (D4).

A match window crosses a cell seam within one table row as a single blank and never crosses a table row edge or a table-to-prose boundary. Splitting a paragraph into cells at word boundaries preserves the verdict, including for integers, decimals, and three-digit groups.

`∀ g, o` with `g = left ⧺ " " ⧺ right`: `<td>left</td><td>right</td>` matches as one blank (`<p>left right</p>` ↔ `<table><tr><td>left</td><td>right</td></tr></table>` preserves the verdict); at `k = 0`, `<tr><td>left</td></tr><tr><td>right</td></tr>` (row edge) and `<table><tr><td>left</td></tr></table><p>right</p>` (table-to-prose boundary) emit no window across the `HardEdge` and do NOT preserve the verdict. A dash at the end of a paragraph (`a —b—`) joins nothing of the next paragraph: only a hyphen that breaks a word is a wrap, an em or en dash is not, so two adjacent paragraphs that each hold the claim count twice, as with a paragraph between them.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0` for the negative edge flip (`k ≥ 0` for same-row seam join), `preset == present.text` (multi-word claim), page checks: non-missing & non-degenerate HTML.
- **Applies to:** multi-word text claims (`preset == present.text ∧ multi_word(g)`).
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (3 calls per claim).

### An edit costs one on an editable cell

**Follows from:** Edit cost (D3), Match (D4).

The object of this proposition is the distance. For a cell sequence `g` and `e(g)` one edit of an editable cell of `g` (a letter substituted by a letter of another compared form, a letter deleted, a letter inserted, two adjacent editable letters of different compared forms swapped, or one letter's case changed at `cased`), the distance `osa(g, e(g); point)` is one at the point where the edit changes the compared form. So `e(g)` fails at `k = 0` and passes at `k = 1`, as the whole claim against the whole page. A case change costs nothing at `folded` (the compared forms are equal) and one at `cased` (proposition [Ordinary word case is ignored at folded and exact at cased](#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased)). An atomic cell is no editable cell (proposition [Atomic quantities never change under an edit](#atomic-quantities-never-change-under-an-edit)).

`∀ g, e`: `osa(g, e(g); point) = 1` when `e` changes a compared form at `point`. Verdict corollary: when the page `o` holds `g` in exactly one window and `o′` is `o` with `e` applied inside that window, and `o′` holds no other window of `g` within 0 edits, then `match(g, o′; point, 0) = ∅` and `match(g, o′; point, 1) ≠ ∅`. The side condition is needed: for `g = ab` and the page `ab ab` with a letter `a` inserted into the first `ab`, the second `ab` is still an exact window and the claim still matches at `k = 0`.

- **Kind:** flip / definition.

#### An edit to an editable cell costs one edit

**Follows from:** Edit cost (D3), Match (D4).

One character substituted, deleted, or inserted inside a word costs one edit (failing at `k = 0` and passing at `k = 1`). Removing a whole one-character word also removes its space, and costs what the reader's spacing proposition says.

`∀ g, o` with a single-window match at `k = 0`: substituting, deleting, or inserting one editable character inside a word outside every fold class `≤ point` yields `match(g, o′; point, k=0) = ∅` and `match(g, o′; point, k=1) ≠ ∅`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ∈ {0, 1}`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** exact text claims with at least one editable character inside a word (`preset == present.text ∧ k == 0`).
- **Kind:** flip / definition.
- **Cost:** `O(m·|A|)·V` (all editable positions for `m ≤ 60`; class boundaries beyond).

#### Adjacent character swap costs one edit

**Follows from:** Edit cost (D3), Match (D4).

Swapping two adjacent editable letters costs one OSA edit, failing at budget zero and passing at budget one.

`∀ g, o` with adjacent distinct editable letters `ab` swapped to `ba`: `d_OSA(g, o′) = 1`, so `match(g, o′; folded, k=0) = ∅` and `match(g, o′; folded, k=1) ≠ ∅`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ∈ {0, 1}`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims at `folded` (`preset == present.text ∧ point == folded`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 calls per claim).

### Atomic quantities never change under an edit

**Follows from:** Numbers are never edited (A4), Every script alike (A5).

A quantity is one atom: its digits, separators, sign, currency or glued unit, numeral system, and superscript or subscript form belong to it, so no edit at any budget turns one quantity into another, and no fold crosses a numeral system. The same holds in every numeral system. A look-alike letter of Greek or Cyrillic folds to its Latin twin only inside a quantity or code token (`5х3` is `5x3`, `А1` is `A1`), never in a word (`хорошо` is not `xopowo`). A look-alike is a letter drawn as the same glyph as its Latin twin; a letter that only resembles it (`σ`, `α`, `ν`) stays its own letter (`3σ` is not `3o`). The 29 letters are: Greek `Α→A` `Β→B` `Ε→E` `Η→H` `Κ→K` `Μ→M` `Ο→O` `Ρ→P` `Τ→T` `Χ→X` `ο→o`; Cyrillic `А→A` `В→B` `С→C` `Е→E` `Н→H` `К→K` `М→M` `О→O` `Р→P` `Т→T` `Х→X` `а→a` `е→e` `о→o` `р→p` `с→c` `у→y` `х→x`.

`∀ g, o, k ≥ 0`: mutating an atomic cell (a quantity digit or separator, a sign, a glued unit, an enclosed numeral such as `①`, a checkbox state such as `☑`/`☐`, or a glued edge) outside its equivalence class yields `match(g, o′; point, k) = ∅`; and a quantity in one numeral system never equals the same value in another.

- **Kind:** flip.

#### An atomic cell never passes under an edit at any budget

**Follows from:** Numbers are never edited (A4).

An atomic cell (quantity, sign, glued unit, enclosed numeral, checkbox state, or glued edge) never passes under an edit at any budget `k ≥ 0`.

`∀ g, o, k ≥ 0`: mutating any atomic cell (a quantity digit or separator, a sign, a glued unit, an enclosed numeral such as `①`, a checkbox state such as `☑`/`☐`, or a glued edge) outside its equivalence class yields `match(g, o′; point, k) = ∅` for every `k ≥ 0`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0` (any budget), `preset ∈ {present.text, present.number, order, repeat}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text and numeric claims containing an atomic cell (quantity, sign, glued unit, enclosed numeral, checkbox state, glued edge).
- **Kind:** flip.
- **Cost:** `O(1)·V` (generated domain over all 6 atomic classes × budgets `k ∈ {0, 1, 2, 3}`).

#### Quantities match atomically

**Follows from:** Numbers are never edited (A4).

Changing any digit, separator, sign, or digit script of a quantity breaks the match, while a bare unsigned number matches inside a currency or percent quantity, and beside a spaced word.

`∀ n` (`Qty`): mutating any digit, separator, sign, or digit script flips the match; for bare unsigned integers `n`, `$n`, `n kg`, and `n%` pass while `n0`, `n.5`, and `-n` fail.

A quantity token with its attached sign, currency or glued unit is compared whole: equal costs nothing, otherwise it never matches (`-7` is not `+7`, `7`, or `7` beside `-`; `7kg` is not `7g`). No edit makes or splits a quantity: `77` is never found in `7-7`, nor `7a` in `7.a`, nor `a7` in `a.7`: a glued run is atomic, separators included, at any budget. Every letter run glued to a number, on either side, is part of the quantity token (A4), and its spaced form is one edit away (the blank, D3): `5meters` and `5 meters`, like `p 0.05` and `p0.05`, `No 5` and `No5`, `Ch 3` and `Ch3`, differ by one edit; not found at `k = 0`. Integers joined by typed slashes are one token: `2024` is not found in `12/03/2024`, nor `2` in `1/2/3`; a fraction glyph is the fraction it draws (`½` is `1/2`, `1½` is `1 1/2`). A spaced unit is a word, not part of the token: `7 kg` against `7 g` is one word edit, found from `k = 1`. A currency sign before or after the number is one token (`$7` = `7$`). A bare number claim may still be found as the number of a standalone token.

A percent sign before a number is punctuation, not part of the quantity (only a trailing `%` attaches): the claim `%7` is found on `7` at one edit. A bare-number claim may start or end a window between a number and a sign attached to it or a spaced word (`7` in `$7`, `7%`, `7 kg`), never inside a glued run of letters and digits (`7kg`, `a7`, `ab7cd`).

A hyphen after a number with nothing after it is neither a sign (it has no right operand) nor a separator, so it is a plain mark like a comma, a full stop, a semicolon or a colon after the number: a bare number may end before it, and the mark costs one edit by edit cost (D3) when the page does not write it (`7-` is found in `7` and in `7$` at one edit and not at none).

A cell seam is no group space: a number joined by a narrow space (proposition [A narrow space between digits joins them and a wide one ends the run](#a-narrow-space-between-digits-joins-them-and-a-wide-one-ends-the-run)) is one quantity, the numbers of two cells are two, so a claim that groups digits is never found across a seam (`123 456` is not found in `<td>123</td><td>456</td>`, at any budget), while an ASCII blank between digits groups nothing and `123 456` is two numbers, found across cells and lines.

Every letter run glued to a number, on either side and of any length, is part of the quantity or code token and keeps its case at every level: `2D` is not `2d`, `kg5` is not `KG5`, `FY2023` is not `fy2023`. A spaced run is an ordinary word: its case folds at folded (A6) and the blank between it and the number is an ordinary blank, one edit when it is absent on one side (`5 kg` is `5 KG` at folded and not at cased; `1 May` is not `1 Mya`; `5 kg` is not `5kg` at `k = 0`). Whether a glued unit keeps its letter case at folded is decided by the token alone, the same for a claim and a page; its neighbours never change a compared form (A1, A6): a hyphen, a following code segment or a gold without the number change nothing, so `2D-137` is not `2d-137` and `2.4KV` is not `2.4kv`. There is no unit dictionary.

A separator inside a number belongs to the number (A4): a punctuation mark of another script between two digits never folds, at either level: `12。34` is not `12.34` and `1、234` is not `1,234`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.number, present.text}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** number claims (`preset == present.number`).
- **Kind:** flip / preserve.
- **Cost:** `O(1)·V` (2–10 calls per claim).

#### Decimal numeral systems obey the same quantity propositions as ASCII digits

**Follows from:** Numbers are never edited (A4), Every script alike (A5).

Digits of every Unicode decimal (`Nd`) numeral system (ASCII, Fullwidth, Arabic-Indic, Persian / Extended Arabic-Indic `U+06F0..U+06F9`, Devanagari, Bengali, Tamil, Thai, Lao, Khmer and Myanmar among them) obey the same quantity, sign, grouping, and zero-budget-protection behaviour **within each numeral system** across all six text test types (`present.text`, `absent`, `present.number`, `order`, `repeat.text`, `blank_field`), while **distinct numeral systems are never equal to each other** (`1 ≠ ١`; only the compatibility decimal digits, Fullwidth `０–９` and the segmented digits `U+1FBF0..U+1FBF9`, fold to ASCII via NFKC compatibility).

`∀ s ∈ every Nd numeral system, d, type ∈ 6 text types`: a claim and output both written in `s` receive the exact same verdict pattern as the same pair written in ASCII (and fail when any digit or sign changes even at `k=1`); for `s₁ ≠ s₂` (not both in `{ASCII, Fullwidth, Segmented}`, the compatibility decimal digits), a quantity in `s₁` never matches the same value in `s₂`, and script-specific numeral separators (`٫`, `٬`, `٪`, `؉`) behave identically inside their own system without cross-matching ASCII. A percent or per-mille sign of any script (`% ％ ﹪ ٪ ‰ ؉ ؊ ‱`) glued to a number is part of its quantity, and the fold runs before the quantity scan (`5﹪` is `5%`). The currency signs are one set (every `Sc` character of `classes.py`): the sign the reader glues to a number is a sign the `number` loader accepts.

- **Preconditions:** `point ∈ {cased, folded}`, `k ∈ {0, 1}`, `preset ∈ {present.text, absent, present.number, order, repeat, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all numeric and text claims across every decimal numeral system and 6 text test types.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (property test over 11 numeral systems × 6 text test types + exhaustive within-system witness sweep).

#### A sign before a number is a sign or a hyphen by what stands before it

**Follows from:** Numbers are never edited (A4).

The role of a sign character before a number is [D13](#0b-definitions)'s: the sign of the number, a binary symbol cell, a hyphen cell, a bound sign with a one-edit blank, or the list bullet, by what stands left of it. `x + 1` is `$x+1$` and `body weight + 90.8` is `$\\text{body weight} + 90.8$`; `net − 5` is `net`, `−`, `5`: the claim `5` finds it, the claim `net 5` finds it at one edit, and the claim `net −5`, whose sign belongs to the number, is never found in it, nor it in `net −5` (A4).

`∀ (claim, page)` in `_QUANTITY_RULE_ROWS`: `-3` is found in `(-3)`, `x -3` and `。-3`, and not in `a-3`.

`∀ (claim, page, k)` in `_SPACED_SIGN_ROWS`: the verdict is the row's.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_quantity_rule_row_holds`.

#### A decimal without its integer part is its own spelling

**Follows from:** Numbers are never edited (A4).

`.5` is one quantity, equal to its own spelling only: it is not `0.5`, and no edit budget drops its point.

`.5` is found in `.5` and not in `0.5`; `0.5` is not found in `.5`; `5` is not found in `.5`.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_quantity_rule_row_holds`.

#### A glued run of CJK magnitude characters is one quantity

**Follows from:** Numbers are never edited (A4).

A glued run of CJK magnitude characters, or of digits and magnitude characters, is one quantity: no witness stands inside it (`3千` is not found in `3千万`).

`3千万` is found in `3千万`; `3千` and `万` are not.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_quantity_rule_row_holds`.

#### A unit exponent belongs to a glued unit run

**Follows from:** Numbers are never edited (A4).

A dash directly after a glued unit run followed by one digit is its signed exponent, and the same exponent written superscript is the same atom (`5kg-1` is `5kg<sup>-1</sup>`); after a unit's exponent a unit word is the next unit, not a suffix of the exponent (`1s` is not found in `M<sup>-1</sup>s`). A run spaced from its number is a word: `5 kg-1` is not `5kg-1`.

As the rows of `_QUANTITY_RULE_ROWS` say.

- **Kind:** preserve / flip.
- **Tested by:** `test_a_quantity_rule_row_holds`.

### A fold never changes how many cells a page has

**Follows from:** One reading for everything (A1), Looser never loses (A6).

A fold never changes how many cells a page has: `ß` is one cell at every level, and its compared form at `folded` is `ss`; a cell whose compared form is several letters equals a run of cells that spell it, and edits are counted in cells. So `ß` is found in `ss` at `folded` and not at `cased`, and a claim of `ß` on a page of `x` costs one edit at both levels.

`∀ point` and a page `o`: the number of cells of `R(o)` is the same at `cased` and at `folded`; `found(ß, ss, folded, 0)` holds, `found(ß, ss, cased, 0)` does not, and `found(ß, x, point, 1)` holds at both levels.

- **Applies to:** text claims.
- **Kind:** definition.
- **Tested by:** `test_a_fold_never_changes_how_many_cells_a_page_has`.

### Looser levels and larger budgets never lose a match

**Follows from:** Looser never loses (A6).

Loosening the claim never loses a match: every window found at a stricter match level is found at every looser one, and every window found within `k` edits is found within `k + 1`. The match level and the edit budget are independent: a claim may keep its case and spend edits (`cased` with `k > 0` is valid), and the edit budget works at every level. Two cells equal at a level are equal at every looser level; a cell kept exact (a glued unit's case) only stops new equalities, never removes one.

`∀ g, o, k`: `match(g, o; cased, k) ⊆ match(g, o; folded, k)` and `∀ point, k`: `match(g, o; point, k) ⊆ match(g, o; point, k + 1)`.

- **Tested by:** `test_a_cell_kept_exact_only_stops_new_equalities_never_removes_one`.
- **Kind:** monotone.

#### Looser match levels keep every match

**Follows from:** Looser never loses (A6).

Every window found at a stricter match level is also found at every looser level.

`∀ g, k, o`: `match(g, o; cased, k) ⊆ match(g, o; folded, k)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** exact text claims with a cased letter (`preset == present.text ∧ k == 0`).
- **Kind:** monotone.
- **Cost:** `O(1)·V` (4 calls per claim).

#### Larger edit budget never loses a match

**Follows from:** Looser never loses (A6).

Raising the edit budget never turns a passing positive match into a failure or a failing negative match into a pass.

`∀ g, point ∈ {cased, folded}, proj, k, o`: `match(g, o; point, k) ⊆ match(g, o; point, k + 1)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.text, absent}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text presence and absence claims at `cased` or `folded` (`preset ∈ {present.text, absent}`).
- **Kind:** monotone.
- **Cost:** `O(1)·V` (2 calls per claim).

### Cased keeps character case while folded folds it

**Follows from:** Looser never loses (A6).

At `cased`, a character keeps its case. At `folded`, case folds. Superscript and subscript are format marks, not different text: a span drawn entirely superscript or subscript matches the same text at `folded` (`Words`) and `cased`, and only `format` claims see the script. HTML `sup` and `sub`, Unicode script glyphs, and TeX caret and underscore write one script form (proposition [Same rendering, same verdict](#same-rendering-same-verdict)).

`∀ c ∈ Unicode letters ∪ decimal digits, f, g ∈ {plain, raised, lowered}`: the same character with forms `f` and `g` matches at `folded` and at `cased` when case agrees (`format` claims still see `f` and `g`). The numeral-system and context matrix is a special case of this proposition.

The role of a superscript or subscript run (an ordinary cell, an exponent atom, a footnote mark, its own token) is decided once, by [Role of a superscript or subscript run (D11)](#0b-definitions); a span drawn entirely superscript or subscript matches the same text at `Words` and `Cased` (only `format` claims see the script).

A superscript or subscript run glued to a decimal point or inside a digit run reads by D11: a digit cell after the point puts the point inside the number; a run that ends the word after a stop is a footnote mark.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** every Unicode letter and decimal digit, in plain, superscript and subscript form.
- **Kind:** preserve / flip.
- **Cost:** generated character, representation, and context matrix.

### Ordinary word case is ignored at folded and exact at cased

**Follows from:** Looser never loses (A6).

Toggling the case of an ordinary word preserves a match at `folded`, which applies full Unicode case folding (`Straße`, `STRASSE` and `strasse` are one word; at `cased` `ß` stays apart from `ss`), while at `cased` a single-letter case change costs one edit (failing at `k = 0` and passing at `k = 1`; no class is refused at every budget except atomic quantities). A final sigma is a case of this proposition: `ς` is the form `σ` takes at the end of a word, so a claim that keeps its case distinguishes them and folded, which folds case, folds the two to one letter (`λόγοσ` is not found in `λόγος` at cased and is at folded, and the other way round).

`∀ g, o` containing an ordinary word `w`: toggling case of `w` preserves `match(g, o; folded)`; toggling one letter's case in `w` yields `match(g, o′; cased, 0) = ∅` and `match(g, o′; cased, 1) ≠ ∅`.

`present(λόγοσ, cased)(λόγος) = ⊥`, `present(λόγος, cased)(λόγοσ) = ⊥`, `present(λόγοσ, folded)(λόγος) = ⊤`, `present(λόγος, folded)(λόγοσ) = ⊤` (verdict rule `present.text`, `k == 0`, text claims holding a Greek `ς` or `σ`).

- **Preconditions:** `point ∈ {cased, folded}`, `k ∈ {0, 1}`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims at `cased` or `folded` (`preset == present.text ∧ point ∈ {cased, folded}`).
- **Kind:** preserve / flip / definition.
- **Cost:** `O(1)·V` (1–2 calls per claim).

### Matching obeys the same propositions across every Unicode script

**Follows from:** Every script alike (A5).

Scoring is unchanged when every letter is replaced by a letter of another script with the same facts (letter or not, case pair, fold at each level, spaced or unspaced, joining): a claim and a page renamed together keep their verdict, for every text test type, level and budget. The scripts the tests rename between are examples (Latin, Greek, Cyrillic, Armenian, Arabic, Hebrew, Devanagari, Georgian, Hangul, Thai, and CJK), and the six text test types are `present.text`, `absent`, `present.number`, `order`, `repeat.text` and `blank_field`.

Whether a script writes blanks between its words is a Unicode fact (word-break class), not a rule of this scorer. Hangul is spaced like Latin: a Word of Hangul is a run of Hangul syllables, the blank between two words is not free (`한국어 문장` is not `한국어문장` at no edit, and is at one), and `한ไทย` does not hold `ไทย`. A script that writes no blanks between words (Han, kana, Thai, Lao, Khmer, Myanmar, Tibetan) reads a blank between its clusters as free (`一 〇` is `一〇`); `〇` and the Hangzhou numerals are Han script and read as Words like `一二三`. An inner hyphen between two letters is a word edge in every script (claims may begin or end there; the compound also matches whole), with no case condition.

`∀ script, w, type ∈ {present.text, absent, present.number, order, repeat.text, blank_field}`: exact `w` passes at `folded` and `cased`; changing one letter fails at `k=0` and passes at `k=1`; case change passes at `folded` and fails at `cased` for cased scripts; gluing a same-case letter breaks `k=0` on spaced scripts; a block-broken word (`<p>a-</p><p>b</p>`) never leaks its tail `b` as a standalone word; and an inner hyphen between two letters (`a-b`) is a word edge in every script (matching `a`, `b`, and `a-b`).

- **Preconditions:** `point ∈ {cased, folded}`, `k ∈ {0, 1}`, `preset ∈ {present.text, absent, present.number, order, repeat, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all Unicode text claims across all six text test types.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (property test over 11 scripts × 6 text test types).

### A fraction written in its linear notation is the fraction

**Follows from:** Same drawing, same score (A2) (linear notation), Find text, never compute it (A3).

A fraction written with a slash and grouping parentheses is the fraction written as a glyph, as `\frac` or as a fraction slash, in prose and in maths: `1/2`, `\frac{1}{2}` and `½` are one content, and `\frac{ab}{c}` is `(ab)/c`. Without grouping parentheses the slash binds one symbol, so `ab/c` is not `\frac{ab}{c}`, and a mixed writing keeps its boundary: `2\frac{2}{x}` is not `22/x`. Exponents bind before the slash: a symbol with scripts of its own is one symbol of a side, as x^2 or x² is: \frac{x^2}{y}, x^2/y, (x^2)/y and x²/y are one content.

`∀ (a, b)` in the table of equal writings: the claim `a` finds `b` and `b` finds `a` at `folded`, `k = 0`, in prose and in a maths span; `∀ (a, b)` in the table of distinct writings: neither finds the other.

- **Applies to:** present text and LaTeX claims at `folded`.
- **Kind:** preserve / flip.
- **Tested by:** `test_a_fraction_written_in_its_linear_notation_is_the_fraction`.

### A decimal is bounded by every slash form

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4), What the page shows (D2).

A decimal is bounded by every slash form (direct slash characters, HTML named and numeric slash entities, and vulgar fractions), at both `folded` and `cased`, while a wrong decimal still fails. Integers joined by typed slashes, three or more (`12/03/2024`, `1/2/3`), are one atomic token: a typed slash has no implied blanks and no date is detected; a two-part `n/d` is a fraction whose parts match alone.

`∀ slash` in `{/, ⁄, ∕, ／, ⧸, &sol;, &frasl;, &#47;, &#x2f;, ..., ⅟}` and `point ∈ {folded, cased}`: `0.23` and `0.14` each match in `<p>0.23{slash}0.14</p>` at `k = 0`, while `0.24` fails and `alt="0.23/0.14"` stays invisible.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset ∈ {present.text, present.number}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** decimal quantity claims across `folded` and `cased`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (30 slash-form cases × 2 levels).

### A number inside a fraction or mixed number matches on its own

**Follows from:** Find text, never compute it (A3), Numbers are never edited (A4), What the page shows (D2).

Every number inside a fraction or a mixed number is a quantity of its own: the whole part of a mixed number, the numerator and the denominator are each located by a claim of that number alone, whether the fraction is written as a glyph (`½`), with a fraction slash (`1⁄2`), with a slash (`1/2`) or as rendered maths (`\frac{1}{2}`). A claim that joins two of the parts, changes a digit or truncates a part does not match: `11` is not written in `1½`.

`∀ whole ∈ {none, w}, n, d, form ∈ {glyph, n⁄d, n/d, \frac}, point ∈ {folded, cased}`: the claims `w`, `n` and `d` each match the output that writes `w n/d` in `form` at `k = 0`; the claims `w·n`, `n·d`, a part with one digit changed, and a part truncated by its last digit match only when they equal some other part of the output.

- **Preconditions:** `preset == present.text`, `k = 0`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** every Unicode vulgar fraction with a decomposition, with and without a whole part.
- **Kind:** preserve / flip.
- **Cost:** generated product of fractions, whole parts, forms, levels and mutations.

### A blank is free exactly when removing it leaves the token sequence unchanged

**Follows from:** One reading for everything (A1), Find text, never compute it (A3).

A blank between two characters costs nothing when the reading with the blank and the reading without it give the same tokens, and costs one edit when they do not. A blank between CJK and Latin text is free (`中文 abc` is `中文abc`); a blank between two words is not (`ab cd` is found in `abcd` at one edit, not at none); a blank between a number and a CJK magnitude is not (`2100 万` is found in `2100万` at one edit, not at none). An in-block line break (a `<br>` or a source newline inside a block) reads as a blank. A cell seam within a row is one blank: `10 kg` is found in `<td>10</td><td>kg</td>` and `10kg` is not. A hyphen wrap joins a word only across a line break inside one block: `developers` is found in `develop-` + line break + `ers` in one paragraph, and not in `<td>develop-</td><td>ers</td>`.

`∀ (a, b)` differing only in one blank: `match(a, b; k = 0) ≠ ∅ ⇔ tokens(a) = tokens(b)`, and otherwise `match(a, b; k = 1) ≠ ∅`.

- **Applies to:** present text claims at `folded`.
- **Kind:** definition.
- **Tested by:** `test_a_blank_is_free_exactly_when_removing_it_leaves_the_token_sequence_unchanged`.

### In a claim that writes a quantity and its percent or currency sign the blank between them is free

**Follows from:** What the page shows (D2), Plain text, empty gaps, placeholders (D10), Numbers are never edited (A4).

A claim that writes `%` or a currency sign (a sign of an unspaced script such as `円` included) beside its quantity finds a page that writes the one blank between them and a page that omits it, and so does the claim without the blank: the blank is free in both directions, because it is a property of a claim that writes the sign, not an equivalence of pages (the same number alone is found in the one and not in the other, proposition [A bare number is found only as its own token](#a-bare-number-is-found-only-as-its-own-token)). A cell seam between a currency sign and its plain number is that blank. A letter between them is text and breaks the match. A run of letters is no sign here: glued to the number it is part of the quantity, and spaced from it it is an ordinary word whose blank is an ordinary blank, so `5 kg` and `5kg` are two spellings, one edit apart. A currency sign or a sign belongs to a quantity only when attached to its number (glued, one blank, or across a cell seam or a block break); alone it is a symbol cell, again on the claim and the page alike.

`∀ q ∈ {integer, decimal, fraction denominator}, u ∈ {%, currency sign, 円}, point ∈ {folded, cased}`: the claim `q u` and the claim `qu` (for a sign before the quantity, `u q` and `uq`) each find the page that writes `q u` and the page that writes `qu`, and for a currency sign before an integer, a decimal or a grouped number the page that writes the sign and the number in two cells of a row, at `k = 0`; none finds the page that writes a letter between (`q x u`, `qxu`).

- **Preconditions:** `preset == present.text`, `k = 0`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** every claim that writes a quantity next to `%` or a currency sign.
- **Kind:** preserve / flip.
- **Cost:** generated product of quantities, signs, spacing and levels.

### A bare number is found only as its own token

**Follows from:** One reading for everything (A1), Numbers are never edited (A4).

A claim that is a bare number is found only where the reader makes that number a token of its own: beside a currency sign (`$5`), with a percent or per-mille sign (`5%`, `5‰`), beside a character of an unspaced script (`5円`), before a spaced unit (`5 kg`) or beside punctuation. It is never found inside a glued run of letters and digits (`5kg`, `5кг`, `5a`, `5th`, `5G`, `a5`): the reader makes the run one word, whatever the claim.

`∀ n ∈ {integer, decimal}, point ∈ {folded, cased}`: `n` is found on `$n`, `n%`, `n‰`, `n円`, `n kg`, `(n)`, `n.` and `x n`, and on none of `nkg`, `nкг`, `na`, `nth`, `nG`, `nmol`, `an`.

- **Preconditions:** `preset == present.text`, `k = 0`, claim a bare number, page checks: non-missing and non-degenerate HTML.
- **Applies to:** text claims that are one unsigned number.
- **Kind:** flip / preserve.
- **Cost:** `O(1)·V`, 15 calls per number.

### Each fold family folds exactly the set it names

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4), Every script alike (A5), Looser never loses (A6).

Each family of the Id→exact fold is a character map over the set it names and folds nothing else; the contexts in which a fold applies or does not are the propositions of the things it reads (quantities, words, boxes, maths), each owning its own clause:

- A raised dot `·` `∙` is not `.`: the fold has no decimal middle-dot rule (`args.equiv` declares one for one test). The CJK middle dots `ㆍ ・ ･ ‧` are one dot `·`. In a number, `E` and `e` are different markers.
- A circled or dingbat numeral stays (`①` is not `1`); a parenthesized or full-stop numeral is its decomposition.
- Named families decide their members first (the quotes, arrows and middle dots above, the prime and unit characters of the fold, `ϐ` `∙` `①` `②` kept); every code point no named family lists folds to the fold of its Unicode decomposition (NFKC): the same content in another presentation (A2), so `Ⅷ` is `VIII` and `＾` is `^`. Exceptions follow from other propositions, not from this one: a superscript or subscript form keeps its script at `cased` (D11); a maths alphabet that is not a prose formatting attribute stays its own character (the styled-letter proposition of the section on maths fonts); a spacing accent is a visible character ([A spacing accent is a visible character](#a-spacing-accent-is-a-visible-character), D2); the Thai and Lao sara am is one letter however encoded ([The Thai and Lao sara am is one letter however encoded](#the-thai-and-lao-sara-am-is-one-letter-however-encoded)); and a character that a test declares distinct stays itself ([A test's own identifications only add matches and its separations only remove them](#a-tests-own-identifications-only-add-matches-and-its-separations-only-remove-them), D9).
- Every high quote folds, a double one to `"` and a single one to `'` (`" “ ” ‟ ″`, `' ‘ ’ ‛ ′ ` + "`" + ` ´ ʼ ꞌ Ꞌ`); the low quotes `„ ‚`, the guillemets and the modifier letters `ʻ ʿ ʾ ˈ` stay.
- An arrow folds to the plain arrow of its own direction when it differs from it only in weight, length or head style (`➜ ➔ ➡ ⟶` are `→`, `⬅ ⟵` are `←`, `⬆` is `↑`, `⬇` is `↓`); a double, tailed, two-headed or wavy arrow stays (`⇒ ↣ ↠ ⇝ ↦`).

`∀ (claim, page, w, c)` in the table of `tests/laws/test_match_folds.py` (`_FOLD_FAMILIES`, with the leading-unit and vowel-mark tables; the leading-unit rows belong to proposition [Atomic quantities never change under an edit](#atomic-quantities-never-change-under-an-edit)): the claim finds the page at `folded` exactly when `w` and at `cased` exactly when `c`, at `k = 0`.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** text claims in the families above.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`, 2 calls per row.

### A box glyph carries a state

**Follows from:** Same drawing, same score (A2), Looser never loses (A6).

A box glyph carries a state: checked (`☑ ☒ ⊠ ■ ● [x] [X]` and the other checked glyphs and bracket forms of the reader) or unchecked (`☐ □ ○ [ ]` and the other unchecked ones). A glyph that is both an operator and a box (`⊠`) is the operator when it is bounded directly by operands, a blank in a maths span drawing nothing (`A⊠B`, `$A \boxtimes B$`), and the box otherwise (`Q ⊠ Yes`, or standing alone). Every checked box equals every checked box, every unchecked box equals every unchecked box, and a checked box never equals an unchecked one. A bare tick (`✓ ✔ ✅`) and a bare cross (`✗ ✘ ✕ ✖ ☓ ❌`) are exact symbols: a tick equals the ticks, a cross equals the crosses, and no bare mark equals a box or the other mark. A lone `X` or `×` is a letter or a sign, never a box. A circle drawn around an option selects it, so the option reads as checked: a combining enclosing circle U+20DD after the label or the box (`Yes⃝`, `☐⃝`), `⭕` or `◯` drawn around the label, and `\circled{Yes}` or `\textcircled{Yes}` each equal any checked glyph at both levels. An empty box with no selection mark stays unchecked, and bold or emphasis is not a selection mark. So equality over these glyphs is a partition into four classes, the same at cased and folded and the same whichever side is the claim: `∀ g, o ∈ box and mark glyphs, point`: `equal(g, o; point, 0) ⇔ class(g) = class(o)`, symmetric and transitive; at `k ≥ 1` the glyph is atomic (proposition [Atomic quantities never change under an edit](#atomic-quantities-never-change-under-an-edit)).

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** box, tick and cross glyphs in text claims.
- **Kind:** invariance.
- **Tested by:** `test_a_boxs_state_is_its_class`.

### A Persian yeh or keheh is the Arabic letter its joining form shows

**Follows from:** Same drawing, same score (A2), Every script alike (A5), Looser never loses (A6).

A Persian yeh or keheh is the Arabic yeh or kaf wherever the next letter joins it (start and middle of a word), and a Persian yeh is the dotless Arabic yeh at the end of a word and alone; no other letter changes.

`∀` Persian yeh `ی` and keheh `ک`, `∀` position in `{start, middle, end, alone}` and `∀ point ∈ {cased, folded}`, `k = 0`: the claim written with the Arabic letter its joining form shows finds the page, and the claim written with the other Arabic letter does not.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** Arabic-script text claims.
- **Kind:** preserve / flip.
- **Tested by:** `test_a_persian_yeh_or_keheh_is_the_arabic_letter_its_joining_form_shows`.

### Gluing a letter to a word edge breaks an exact match

**Follows from:** Edit cost (D3), Match (D4).

Every window starts and ends at token edges, so gluing a letter directly onto a word boundary breaks an exact match.

`∀ g, o` at `k = 0` where `g` begins with a letter: prepending a letter with no separating space yields `match(g, o′) = ∅`.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** exact text claims (`preset == present.text ∧ k == 0`).
- **Kind:** flip.
- **Cost:** `O(1)·V` (1 call per claim).

### Changing a math symbol breaks a non-plain match

**Follows from:** Find text, never compute it (A3), Edit cost (D3), Match (D4).

Changing any symbol of a non-plain LaTeX claim breaks a single match.

`∀ x` with `¬plain(x)`: replacing any operand, digit, or operator symbol in `o` yields `match(x, o′; latex, cased, 0) = ∅`.

- **Preconditions:** `point == cased`, `k = 0`, `preset == present.latex.non_plain`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** non-plain LaTeX claims (`preset == present.latex.non_plain`).
- **Kind:** flip.
- **Cost:** `O(1)·V` (1 call per claim).

### Plain LaTeX matches as text with scripts kept

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Looser never loses (A6).

A plain LaTeX claim matches at level `cased` (never with the case fold) at budget zero with superscript and subscript glyphs kept (`x² + y²`, never `x2 + y2`, and `$X^2$` never matches `x^2`).

`∀ x` with `plain(x)` and script-preserving text `t = plain_text(x)`: `match(x, o) = match(t, o; text, cased, 0, visible)` over the inline-expanded stream, with no secondary `equations.in_text` matcher.

- **Preconditions:** `point == cased`, `k = 0`, `preset == present.latex.plain`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** plain LaTeX claims (`preset == present.latex.plain`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2–6 calls per claim).

#### Plain LaTeX verdict rule equals exact text

A plain LaTeX claim gives the exact same verdict as a `present` text claim on its script-preserving plain text at `cased`, budget zero: the two are the same rule seen from the verdict rule and from the text. In maths `x ≠ X`: `$X^2$` vs `x²` fails, `$x^2$` vs `x²` passes.

For `plain(x)` with `t = plain_text(x)`: `present(Latex(x))(o) ⇔ present(Text(t, k=0, cased))(o)`.

- **Preconditions:** `point == cased`, `k = 0`, `preset == present.latex.plain`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** plain LaTeX claims (`preset == present.latex.plain`).
- **Kind:** duality.
- **Cost:** `O(1)·V` (6 calls per claim); tested over the gold cell in `test_plain_latex_verdict_rule_equals_exact_text`.


### A claim may match a contiguous piece of a display equation

**Follows from:** One reading for everything (A1), Find text, never compute it (A3).

A LaTeX claim matches any contiguous piece of a display equation separated by `\quad`/`\qquad`, display rows, or aligned parts.

`∀ x` and display equation `o` containing `x` as one or more contiguous `\quad`-separated or row/aligned pieces (e.g. `2y=3` inside `$$x=1 \quad 2y=3$$`): `match(x, o; cased, 0, visible) ≠ ∅`.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims (`preset ∈ {present.latex.plain, present.latex.non_plain}`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 examples).

### A maths font is a distinct symbol and upright is italic

**Follows from:** Same drawing, same score (A2), What the page shows (D2), Plain text, empty gaps, placeholders (D10).

A maths alphabet changes the symbol: `\mathbb{R}`, `\mathfrak{g}`, `\mathcal{A}` (the same as `\mathscr{A}`) and bold `\mathbf{v}` (the same as `\boldsymbol{v}`) read as the Unicode Mathematical Alphanumeric they draw (`ℝ`, `𝔤`, `𝒜`, `𝐯`), each distinct from the plain letter and from each other. Upright is not a symbol: `\mathrm{d}x` is `dx`, `\operatorname{sin}` is `\sin` is `sin`, and `\text{…}` is plain text. A math alphabet other than plain bold or italic (double-struck, fraktur, script, sans-serif, monospace), a letterlike letter (`ℓ ℝ ℂ`) and an n-ary operator (`⨀ ⨁ ⨂ ⨄ ⨆`) is its own cell, in the claim and in the page alike: `ℓ` is not `l`, `ℝ` is not `R`, `𝔸` is not `A`, `𝟙` is not `1`, `⨆` is not `⊔` (a test may declare an equivalence class). A plain bold or italic math letter or digit (`𝐱`, `𝑥`) is the letter with the bold or italic attribute: a text claim ignores the attribute (`x` finds `𝐱`), a maths claim compares it (`\mathbf{v}` is not `v`). Maths reads as the text it renders: `\\hat{x}` is `x` and U+0302, `\\vec{x}` is `x` and U+20D7, each the same as that text.

`∀ a, b` in the table `_MATHS_FONTS` of `tests/laws/test_match_math.py`: the LaTeX claim `a` finds the page `$b$` and `b` finds `$a$` exactly when `a` and `b` are in one class, at `cased`, `k = 0`; `∀` row of `_OWN_CELL_ROWS` and `_ATTRIBUTE_ROWS`: a text claim finds the page exactly as the row says.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims that write a maths alphabet, an upright command or `\text`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (2 calls per row).

### Size and spacing in maths draw nothing and bracket shape counts

**Follows from:** Same drawing, same score (A2), What the page shows (D2), Plain text, empty gaps, placeholders (D10).

A size command or a spacing command draws nothing: `\left(`, `\big(`, `\bigl(` and `(` are one symbol, and `\,` `\;` `\:` `\!` `\quad` `\qquad` `~` leave no symbol between their neighbours (`\quad` and `\qquad` remain the boundaries of a piece, proposition [A claim may match a contiguous piece of a display equation](#a-claim-may-match-a-contiguous-piece-of-a-display-equation)). The bracket's shape is a symbol: `(`, `[`, `\langle` and `<` are four, and `\{` is a visible brace while a bare `{ }` is grouping and draws nothing.

`∀ a, b` in the table `_MATHS_SIZES` of `tests/laws/test_match_math.py`: the claim `a` finds the page `$b$` and `b` finds `$a$` exactly when `a` and `b` are in one class.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims with a size command, a spacing command or a bracket.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (2 calls per row).

### A row break of a matrix or an aligned display is a boundary of a maths claim

**Follows from:** Same drawing, same score (A2), What the page shows (D2), Match (D4).

In a matrix and in `align`, `align*` and `gather`, `\\` is a hard row boundary, like the edge of a table row, and `&` draws nothing. A claim matches one row or a contiguous run of rows and never spans a row break: it does not match across the break, nor with a row left out of its run. `pmatrix` is `\left(\begin{matrix}…\right)`; `pmatrix`, `bmatrix` and `vmatrix` are three different symbols.

`∀ claim, page` in the table `_MATHS_ROWS` of `tests/laws/test_match_math.py`: the claim finds the page exactly as the table says, at `cased`, `k = 0`.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims over a matrix or an aligned or gathered display.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (1 call per row).

### An aligned display is an unfenced matrix

**Follows from:** Same drawing, same score (A2), Match (D4).

An aligned display (`align`, `align*`, `aligned`, `gather`, `gathered`, `split`) reads as a matrix with no fence: each `&` is a cell seam and each `\\` a row edge. A window may cross a cell seam of one row and never a row edge, so a display and the matrix of the same cells are one reading, and a claim written as either finds the other.

`∀ env` in the aligned environments and `M` the `matrix` of the same cells: `match(M, env(M)) ≠ ∅` and `match(env(M), M) ≠ ∅` at `cased`, `k = 0`; a claim over cells of two rows fails.

- **Applies to:** LaTeX claims over an aligned or gathered display.
- **Kind:** definition.
- **Tested by:** `test_an_aligned_display_is_an_unfenced_matrix`.

### No equation claim is made over a commutative diagram

**Follows from:** Find text, never compute it (A3), What the page shows (D2).

A commutative diagram (`tikzcd`, `xymatrix`, `CD`) is a drawing of arrows and nodes, not an equation, so no LaTeX claim is written over one (the gold lint rule `latex-diagram`). A node label is text and may be claimed as text.

`∀ t` a `present`, `order` or `repeat` test with a `latex` arg holding a diagram environment: `lint(t)` reports `latex-diagram`; `∀ node label`: the text claim of the label finds the page that draws the diagram.

- **Applies to:** gold tests with a `latex` arg.
- **Kind:** lint.
- **Cost:** `O(1)` per test.
- **Tested by:** `test_a_latex_claim_over_a_diagram_is_a_hit_of_latex_diagram` in `tests/package/test_lint.py` and `test_no_equation_claim_is_made_over_a_commutative_diagram`.

### Script punctuation equals its Latin counterpart at folded and differs at cased

**Follows from:** Numbers are never edited (A4), Looser never loses (A6).

A punctuation mark of another script (the ideographic full stop `。` and comma `、` with their half-width and small forms, the Arabic comma `،`, the danda `।`, the Armenian full stop `։`, the Ethiopic marks, the double danda `॥`, and the rest of the script table) equals its Latin counterpart at `folded` and is its own character at `cased`. The counterpart is the Latin mark of the same function, never a look-alike: `։` and `॥` are full stops, so they fold to `.`, not to `:` or `|`. Between two digits it never folds, at either level (proposition [Atomic quantities never change under an edit](#atomic-quantities-never-change-under-an-edit)).

The context is every position, not only between two letters: `a。`, `a 。 b` and `a。(b)` read as the `.` forms at `folded` and differ at `cased`.

`∀ (m, a) ∈ script punctuation, c ∈ {between two letters, between two digits}, point ∈ {folded, cased}`, `k = 0`: a claim written with `m` in context `c` matches the page with `a` in its place, and the reverse, exactly when `c` is between two letters and `point` is `folded`; it always matches the page with `m`. The half-width and small forms of `。` and `、` match their ideographic forms at both levels.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == present.text`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** text claims holding script punctuation.
- **Kind:** flip / preserve.
- **Cost:** `O(1)·V`, 4 calls per mark and context.

### The Thai and Lao sara am is one letter however encoded

**Follows from:** Same drawing, same score (A2).

The Thai and Lao sara am is one letter however it is encoded: the whole character (`ำ`, `ຳ`) and its split spelling (a nikhahit and a vowel sign) draw the same letter, so each reads as the other, in a claim and on a page, and either stays one cluster with its base. A claim of the vowel sign alone does not find the letter's cluster.

`∀` Thai or Lao word `w` with a sara am: `found(w, page(w'))` where `w'` is `w` with each sara am written whole or split; and `found(ำ, น้ำ) == False`.

- **Applies to:** text claims.
- **Kind:** invariance.
- **Tested by:** `test_an_emoji_modifier_and_a_sara_am_stay_in_their_cluster`.

### A joiner that draws something is part of its word; one that draws nothing is dropped

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4).

A ZWNJ or ZWJ that changes how its neighbours are drawn (between Arabic-script letters that join, after a virama, between emoji) is part of the word it sits in, so a spelling without it is another spelling. One that draws nothing (between Latin letters) is invisible and is dropped by the reader. So is every other character that draws nothing: a zero width space (`a​b` is `ab`), a private-use code point and a noncharacter. The one exception is a tag character inside an emoji tag sequence: it changes the flag drawn and is part of its grapheme, so the flags of England, Scotland and Wales and the bare black flag are four different flags. Every noncharacter is dropped from page and claim before reading, so one inserted anywhere changes no verdict.

`می‌خواهم` (ZWNJ between morphemes) is not found in `میخواهم`, nor the other way round; `a‍b` (ZWJ between Latin letters) is found in `ab`, and `ab` in `a‍b`.

- **Preconditions:** `preset == present.text`, `k == 0`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** text claims holding a ZWNJ or ZWJ.
- **Kind:** invariance (identity only for a joiner that draws).
- **Cost:** a handful of calls.

### A LaTeX claim matches a whole expression, never across an operator at either edge

**Follows from:** What the page shows (D2), Match (D4).

An equation claim is found only where it is a whole expression: the match is not continued at either edge by an arithmetic operator and an operand (`a=b` is not in `a=b+c`; `-a=b` is not in `x-a=b`). The border of a maths span is the border of an expression, so a neighbouring span never continues it (`$x$ $-a=b$` holds `-a=b`), and a comma, a full stop or a second statement after it still ends it.

`∀ op ∈ {+, −, ×, ·, /}`: `a=b` is not found in `$a=b op c$` or `$c op a=b$`, and is found in `$a=b$ $op c$`, `$c op$ $a=b$`, `$a=b.$`, `$x=1, a=b$` and `$a=b, c$`.

- **Preconditions:** `preset == present.latex.non_plain`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** equation claims in maths spans.
- **Kind:** preserve / flip.
- **Cost:** a handful of calls per operator.

### A sentence stop beside a maths span is not part of the maths

**Follows from:** What the page shows (D2).

A trailing sentence stop (`.`, `,`, `;`) beside or at the end of a maths span is not part of the expression and does not break a match.

`∀ x` and output `o` appending a trailing `.`, `,`, or `;` inside or beside the maths span (e.g. `$x + 1 = 0.$` for `x+1=0`, `$f = \sqrt{n} = 0.$` for `f = \sqrt{n} = 0`): `match(x, o; cased, 0, visible) ≠ ∅`.

- **Preconditions:** `point == cased`, `k = 0`, `preset ∈ {present.latex.plain, present.latex.non_plain}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** LaTeX claims (`preset ∈ {present.latex.plain, present.latex.non_plain}`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 examples).

### A dollar sign that pairs as a span delimiter draws nothing; every other one is a literal character

**Follows from:** Same drawing, same score (A2), What the page shows (D2).

A `$` that the pairing rule takes as a span delimiter draws nothing: the span between a pair is maths, read as the text it renders. Every other `$` is a literal character of the text, and there is no second reading of a paired span in which its `$` is literal.

`∀ o` with a paired span `$e$`: the tokens of `o` are those of `e` rendered, with no `$` token; `∀ o` whose `$` is unpaired: the `$` is a token.

- **Applies to:** text claims at `folded`, `k = 0`.
- **Kind:** definition.
- **Tested by:** `test_a_dollar_sign_that_pairs_as_a_span_delimiter_draws_nothing_and_every_other_is_literal`, `test_a_maths_wrapper_is_notation_and_changes_no_verdict`.

### A dollar sign opens a maths span only where a closing one leaves maths between them

**Follows from:** Same drawing, same score (A2), What the page shows (D2).

Which dollar signs pair is decided by the page alone, in this order. A `$` written `\$` (an odd run of backslashes before it) is a literal dollar. Two dollar signs together, `$$`, open a display span that the next `$$` closes, when the text between them is not empty and holds no `__`. A single `$` opens an inline span only with a closing single `$` on the same line and maths between the two: text that is not empty, holds no other unescaped `$` and no `__`, is not prose (text that holds two prose words next to each other with only a blank between them, a prose word being the one the [display-span proposition](#a-line-of-latex-that-holds-no-prose-word-is-a-display-math-span) defines), and is not two prices (a `$` before a number, closed by a `$` that is followed by a number). The same prose-word definition serves both contexts, and only the evidence differs: an undelimited line is maths only when it holds no prose word, while a span the author delimited with dollar signs is prose only when it holds two prose words next to each other, because the author's mark is evidence of maths. A span that the markup names maths (a `<math>` element, an inline or display maths element) is maths whatever it holds: the two-adjacent-words test applies only to typed dollar delimiters, so `<math>aab aac</math>` is a maths span while `$aab aac$` typed on the page is prose. When more than one way of pairing is possible, the pairing that leaves the fewest literal dollars is read, and a dollar before a number is the cheapest to leave literal. So `$x$ and $y$` and `$5$ and $6$` hold two spans each, `$$x$$ and y` holds one display span, and `I paid $x and $y`, `$5 and $6` and `\$x\$ and y` hold literal dollars only; a literal dollar before a number is part of that quantity.

Four properties follow, each a theorem about this pairing:

1. **Locality.** No span crosses a boundary: an inline span closes on its own line, and a display span closes in its own block or table cell. A stray `$` in one cell or field never changes how another reads.
2. **Unique.** The pairing is a function of the page. Among pairings that leave equally many literal dollars, the one whose first span opens leftmost is read: `$a$ b$` is the span `$a$` and a literal dollar.
3. **Money invariance** (A2, A4). A price reads as the same quantity however it is written: `$5`, `\$5`, `$\$5$`, `\(\$5\)` and `$\text{\$}5$`; inside maths, `$1{,}234.50$` reads as `1,234.50`. A price is never split, and its digits are never edited: `$5` is not found as `$6` at any budget.
4. **No cross-pairing.** A literal dollar never pairs with a dollar of another quantity: in `$5 and $x$` the first dollar stays the price's, and `$x$` is the span.

`∀ g, o`: with `g` the text of `o` without its paired dollar signs, `match(g, o) ≠ ∅` at `folded`, `k = 0`; with a literal dollar in `o`, `g` without it does not match.

- **Applies to:** text claims.
- **Kind:** definition.
- **Tested by:** `test_a_dollar_sign_opens_a_maths_span_only_where_a_closing_one_leaves_maths_between_them`, `test_text_between_dollars_is_prose_when_it_holds_two_prose_words_with_a_blank_between_them`, `test_a_single_dollar_pairs_unless_what_stands_between_is_prose`, `test_a_dollar_that_leaves_no_maths_between_a_pair_is_literal` and the reproduction rows `test_span_dollar_row`.

### A transpose is one reading however it is written

**Follows from:** Same drawing, same score (A2), Looser never loses (A6).

Within a superscript, a transpose glyph (`⊤`, `\top`, `\intercal`, `\mathsf T`, `\mathrm{T}`) and a plain `T` have the same reading when they denote a transpose: `x^T`, `x^{\top}` and `x^{\intercal}` are one formula. Primes attached to a base keep that reading when scripts are grouped: `x'^2` is `x^{\prime 2}`. A transpose in plain text (`Aᵀ`, `x<sup>T</sup>`) reads as the maths one.

`∀` pair in `_TRANSPOSE_ROWS` and `_PLAIN_TRANSPOSE_ROWS`: the claim finds the page, both ways, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_a_transpose_and_a_prime_are_one_reading_however_they_are_written`.

### Equivalent double delimiters read alike and a single delimiter is distinct

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4).

`\|`, `\Vert`, `\lVert … \rVert`, `‖` and `||` are the same double delimiter: `\|x\|` is `\Vert x\Vert`; `\llbracket … \rrbracket`, `⟦ ⟧`, `[\![ ]\!]` and `[[ ]]` are the same double bracket. Plain text keeps its double delimiters (`[[x]]`, `||x||`, `‖x‖`, `⟦x⟧`). A single `|` is another delimiter: a claim of `|x|` is not found on the page `\|x\|`, nor `\|x\|` on `|x|`.

`∀` row in `_DELIMITER_ROWS` and `_PLAIN_DELIMITER_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_equivalent_double_delimiters_read_alike_and_a_single_delimiter_is_distinct`.

### An array's alignment specification and a tag or label are layout and metadata

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

Array alignment specifications and environment arguments are layout: `{cc}`, `{ll}` and `{c|c}` read the same entries, and a spacing insert in a specification (`@{\hspace{1em}}`, `@{}`, `!{\quad}`) reads as absent, and the entries read in order (`a & b` is not `b & a`). Tags and labels are metadata and add no equation content: `x=1` is `x=1\tag{1}` and `x=1\label{eq}`, whatever the tag or label says, nested braces included (`\tag{\text{$\dagger$}}` is `\tag{†}`). The rows of a top-level display (`a=b\\c=d`) read as an aligned environment.

`∀` row in `_LAYOUT_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_an_arrays_alignment_and_a_tag_or_label_are_layout_and_metadata`.

### A change of numeral system inside a digit run is a token edge

**Follows from:** Numbers are never edited (A4), Every script alike (A5).

A change of numeral system inside a digit run is a token edge: each part is its own quantity, whichever order the systems stand in. `7٧` is two quantities `7` and `٧`, a claim written with both finds the page that writes both, and either part is found alone in it (`7` and `٧` in `7٧` and in `٧7`); a letter between the parts keeps the claim of both apart (`7٧` is not found in `7a٧`) and leaves each part found alone (`٧` in `7a٧`, `7` in `٧a7`).

`∀` row in `_NUMERAL_EDGE_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** present text claims.
- **Kind:** definition.
- **Tested by:** `test_a_change_of_numeral_system_inside_a_digit_run_is_a_token_edge`.

### Two letters with only an optional run between them are adjacent

**Follows from:** What the page shows (D2), Edit cost (D3), Match (D4).

An optional run is skipped for free, so two letters with only an optional run between them are adjacent in the reading without it: swapping them is one edit. `ab` is found in `b<s>b</s>a` at one edit, not at none, as in `ba`, and the same holds when the run between them is any optional run. A struck run glued inside a word (`a<s>b</s>a`) gives the word with and without it (`aa`, `aba`), with no word edge at the run. A vowel mark (Arabic harakat, Hebrew points) is a skippable cell: absent from the page is free, present on both must match, an extra or wrong one costs an edit.

`∀` row in `_SWAP_ACROSS_ROWS`: the claim finds the page at `k = 1` and not at `k = 0`, at `folded`.

- **Applies to:** present text claims.
- **Kind:** definition.
- **Tested by:** `test_two_letters_with_only_an_optional_run_between_them_are_adjacent`.

### A superscript run is an optional mark only when glued to the end of a word

**Follows from:** What the page shows (D2), Edit cost (D3), Looser never loses (A6).

A superscript run is an optional mark only where [Role of a superscript or subscript run (D11)](#0b-definitions) makes it a footnote mark: glued to the end of a word or figure, up to `max_mark_run` characters (default 20, covering citation runs such as `¹⁻³,⁵⁻⁸,¹²`; holds for every valid positive integer value per [section 1](#1-scope-and-principle); a longer glued run is content), never inside a token or set off by blanks, and the gold that lacks it is still found. Set off by a blank it is its own token, text the claim must spell, so `a b` is not found in `a ⁷ b` at no edit, and is at one; a detached run after a number matches the plain digit at `Words` and `Cased` (only `format` claims see the script). No blank beside a superscript or subscript run is free: `x²y` and `x² y` differ by one edit. A bare symbol mark (`*`, `†`) is no superscript run: it is a footnote mark when [`Mark`](reader.md) says so, and then a skippable cell. A mark is attached to the token immediately before it, its base ([a footnote mark in the gold](reader.md#a-footnote-mark-in-the-gold-rule-marks_compared)): a gold mark is held only by an output mark of the same text whose base is the token aligned with the gold mark's base, and a mark's text never changes under an edit.

`∀` row in `_RAISED_SET_OFF_ROWS`: the claim finds the page at `k = 0` exactly when the row says so, at `folded` and at `cased`, and at `k = 1` in every row.

- **Applies to:** present text claims.
- **Kind:** definition.
- **Tested by:** `test_a_superscript_run_is_an_optional_mark_only_when_glued_to_the_end_of_a_word`, `test_a_gold_mark_is_held_only_by_a_mark_of_the_same_text_on_the_same_base`.

### A hyphen after a letter is its own cell, not the sign of the number that follows

**Follows from:** Numbers are never edited (A4).

A sign has no left operand: in `a-7` the `-` is its own cell and `7` is the number, so the claim `-` finds `a-7` at no edit, the claim `a-` finds it, and the claim `-7` does not. An inner hyphen between two letters is a word edge in every script: `toxic` is found in `non-toxic`, and a gold `non-toxic` is found in the same page. A hyphen at the end of a line before a lowercase letter is the wrap of one word, not an edge (`peace- makers`).

`∀` row in `_HYPHEN_AFTER_LETTER_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** present text claims.
- **Kind:** definition.
- **Tested by:** `test_a_hyphen_after_a_letter_is_its_own_cell_not_the_sign_of_the_number`.

### Stacked indices read alike however they are written

**Follows from:** Same drawing, same score (A2).

A two-row barless fraction (`{k \atop 1}`, `\genfrac{}{}{0pt}{}{k}{1}`), a two-row `\substack` and the equivalent two-row `\underset` draw the same stack, so they read alike in every place a stack stands (under a sum, in a subscript, in a product). Reversing or changing a row, or flattening the stack into a subscript or a spaced pair, changes the reading.

`∀ top, bottom` and spelling `w, w'` of the stack: a claim with `w` finds a page with `w'`, and none of the swapped, changed or flattened stacks.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_stacked_indices_read_alike_however_written`, `test_stacked_indices_with_other_content_still_fail`.

### The reader imposes no order the drawing lacks

**Follows from:** Same drawing, same score (A2).

The reader imposes no order the drawing lacks: a stack of scripts, several marks on one base and other drawn-together forms are read as unordered; side-by-side forms keep their drawn order. A superscript run and a subscript run on one base form one stack, whatever the spelling (`x²₃`, `x₃²`, `x_3^2`, `x^2_3`, `<sup>`/`<sub>`), and the reader writes a stack in one order, subscript then superscript; runs apart (a blank or a cell between) keep their drawn order. So `x_2^3` and `x^3_2` draw one stack and read alike, while `ab` and `ba`, or `x_a y_b` and `y_b x_a`, draw two orders and differ. Marks on one base at different positions (above and below, a subscript and a superscript) commute; marks at one position stack in their drawn order (`\hat{\bar x}` draws the hat over the bar, so it differs from `\bar{\hat x}`, as two combining marks above one letter differ by their order).

`∀` writings `w, w'` of one drawing in which two parts are drawn together: `w` finds `w'` and `w'` finds `w`; `∀` writings that draw their parts side by side in two orders: neither finds the other.

- **Applies to:** LaTeX claims, maths spans and text claims.
- **Kind:** invariance.
- **Tested by:** `test_the_reader_imposes_no_order_the_drawing_lacks`, `test_a_superscript_and_a_subscript_run_on_one_base_form_one_stack`.

### A source blank inside a maths span draws nothing

**Follows from:** Same drawing, same score (A2).

A blank or a line break in the source of a maths span, outside a text group, draws nothing: the renderer ignores source spaces in maths mode, so `x + y` is `x+y`, `a b` is `ab`, `x ^ 2` is `x^2` and `\frac {a} {b}` is `\frac{a}{b}`, in an inline span and in a display. A display span (`$$…$$`, `\[…\]`) goes over the source line breaks inside it. Inside a text group (`\text`, `\mbox`, `\textrm`) a blank draws as in prose, so the blank proposition of prose applies: `\text{a b}` is not `\text{ab}` (an equation claim has no budget; in prose the blank is one edit).

`∀ (a, b)` in the table `_SOURCE_BLANK_ROWS`: `a` finds `b` and `b` finds `a`, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_a_source_blank_inside_a_maths_span_draws_nothing`.

### An n-ary operator drawn with a limit is its binary form

**Follows from:** Same drawing, same score (A2).

An n-ary operator drawn with a limit is its binary form: `⨁_i`, `⊕_i` and `\bigoplus_i` read alike, and `\sum_{i=1}^n` is `\Sigma_{i=1}^n` when the limit holds a relation (`i=1`, `i<n`), not otherwise (`\sum_i` is not `\Sigma_i`). Without a limit an n-ary operator is its own symbol: `⨆` is not `⊔`, `\bigsqcup` is not `\sqcup`.

The binary form of an n-ary operator is the character its Unicode name gives (`N-ARY CIRCLED PLUS OPERATOR` is `CIRCLED PLUS`, `⊕`; `N-ARY UNION` is `UNION`, `∪`). The four whose names do not give it are named here: `⨄` is `⊎`, `⨆` is `⊔`, `∑` is `Σ` and `∏` is `Π` (the Greek capital letters, not the Unicode sum and product signs).

`∀` row in `_NARY_ROWS`: the verdict is the row's, both ways, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** definition.
- **Tested by:** `test_an_n_ary_operator_drawn_with_a_limit_is_its_binary_form`.

### A function name and its argument are set apart

**Follows from:** Same drawing, same score (A2).

A function name and its argument are set apart by TeX: `\sin x` and `\operatorname{sin} x` read alike, and `\sin(x)` is tight, so it reads as `sin(x)` and not as `\sin x`.

`∀` row in `_FUNCTION_ROWS`: the verdict is the row's, both ways, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** definition.
- **Tested by:** `test_a_function_name_and_its_argument_are_set_apart`.

### A line of LaTeX that holds no prose word is a display math span

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A line is a display math span when it holds no prose word and has a sign of LaTeX: a control word (`\alpha`), `^`, `_` or a vulgar-fraction glyph. A prose word is a run of two or more letters of any case that is not the name of a maths operator (`sin`, `log`, `lim`, `max` and the other names KaTeX defines), is not a control word, is not glued to a letter, digit, `_` or backslash before it, and stands outside braces; so `\alpha^2+x_1`, `x_1 sin x` and `x^{abc}` (its letters are inside braces) are display spans, while `a_1+ab`, `dx_1`, `x_1 is` and `a_1+ABC` are prose. A line that holds `__`, a dollar sign or a bracket math delimiter of its own is prose, and so is a line that KaTeX cannot draw. The claim `\alpha^2+x_1` finds the line `\alpha^2+x_1`, while a line that holds prose around the formula is prose. The same prose-word definition serves both contexts, and only the evidence differs: an undelimited line is maths only when it holds no prose word, while a span the author delimited with dollar signs is prose only when it holds two prose words next to each other, because the author's mark is evidence of maths.

`∀` row in `_BARE_LATEX_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** definition.
- **Tested by:** `test_a_line_of_latex_that_holds_no_prose_word_is_a_display_math_span`.

### A script ending in a digit is not found before a decimal part

**Follows from:** Numbers are never edited (A4).

A claim whose last token is a number is not found where the page continues that number with a decimal part: `5` is not found in `$5.5$`, `x=2` not in `$x=2.5$`; a claim that writes the decimal (`x^{2.5}`, `x=2.5`) is found where the page writes it. The baseline `.5` after a script is a number of its own, an operand glued to the claim's edge, and a claim matches a whole expression (see [A LaTeX claim matches a whole expression, never across an operator at either edge](#a-latex-claim-matches-a-whole-expression-never-across-an-operator-at-either-edge)): `x^2` is not found in `x^2.5` as it is not found in `x^2y`, whether the page writes it in a maths span (`$x^2.5$`, `$$x^2.5$$`), as a bare line or in prose (`so x^2.5 grows`), and `x_1` is not found in `x_1.5`, `$x_1.5$` or `so x_1.5 grows`.

A script ends a digit run, whatever stands before it, unless a digit cell follows it: the role of a run beside a decimal point or a digit run is [D11](#0b-definitions)'s (`.⁴⁷` does not draw `.47`, `1.⁷7` is the number `1.77` at folded and never at cased, `7.⁷` is `7`, a stop and a footnote mark, `⁷.7` reads `7.7` at folded), in every spelling of the script (`⁷`, `<sup>7</sup>`).

`∀` row in `_DECIMAL_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** definition.
- **Tested by:** `test_a_script_ending_in_a_digit_is_not_found_before_a_decimal_part`.

### Only a number after dot leaders is an equation number

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A number in brackets after dot leaders at the end of a display (`a=b \dots (3)`) is an equation number and is metadata; one that starts with a digit counts (`(3a)`), one that is not a number does not (`f=g\cdots(x)` is not `f=g\cdots(y)`), and a bracket after other content is content (`x=2\cdot(3)` is not `x=2`, nor `x=2\cdot(4)`). A leader is a run of four or more of one repeated symbol; a mixed run (`.-.-`) and three dots are no leader.

`∀` row in `_LEADER_ROWS`: the verdict is the row's, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** definition.
- **Tested by:** `test_only_a_number_after_dot_leaders_is_an_equation_number`.

### A raw percent in a display is its printed sign

**Follows from:** One reading for everything (A1).

A raw percent in multi-line display maths is read as the printed sign when its escaped form renders: `5%+` then a new line and `3` is `5\%+3`.

`∀` row in `_PERCENT_ROWS`: the claim finds the page, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims and maths spans.
- **Kind:** invariance.
- **Tested by:** `test_a_raw_percent_in_a_display_is_its_printed_sign`.

### A narrow space between digits joins them and a wide one ends the run

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4).

Digits of one script separated by a space that is drawn narrower than 5mu (5/18 em) are one number whichever way the space is written: in prose a thin space or a narrow no-break space (`U+2009`, `U+202F`), in maths `\,`, `\:`, `\!`, `\thinspace`, `\medspace` and a kern or skip under 5mu. The space is typography, not a spelled separator, so the joined number has the value of the unspaced digits: `1 000` with a thin space is `1000`, and `2\,2` is `22`. A space drawn 5mu or wider (an ASCII blank, a no-break space `U+00A0`, `\;`, `\ `, `~`, `\quad`, `\enspace`) ends the run and the digits are two numbers. The groups need not be valid (`2` thin `2` is one number as `1` thin `000` is). A typed separator (comma, point, apostrophe) is part of the spelling: `1,000` is not `1000`.

Spacing commands that stand together draw one gap whose width is the sum of theirs, a negative one included (`\!` takes 3mu back): `2\!~2` draws a 3mu gap, a narrow space, so it reads as `22` and not as `2~2`.

`∀ (a, b)` in the tables `_NARROW_SPACE_ROWS` and `_WIDE_SPACE_ROWS`: `a` finds `b`, and `b` finds `a`, exactly as the row says, at `cased`, `k = 0`.

- **Applies to:** present text claims and maths spans with digits.
- **Kind:** definition.
- **Tested by:** `test_a_narrow_space_between_digits_joins_them_and_a_wide_one_ends_the_run`.

### A script on a digit run applies to the whole number the run forms

**Follows from:** Same drawing, same score (A2), Numbers are never edited (A4).

A script on a digit run applies to the whole number the run forms, after digit spacing joins it: `22_x` is `{22}_x`, and `2\,2_x` is `22_x`. A group ends the run (`2\,{2_x}^y` is not `{22_x}^y`), and so does a wide space, by proposition [A narrow space between digits joins them and a wide one ends the run](#a-narrow-space-between-digits-joins-them-and-a-wide-one-ends-the-run) (`2\;2_x` is `2` and `2_x`, not `22_x`).

`∀ (a, b)` in the table `_DIGIT_RUN_ROWS`: `a` finds `b` exactly as the table says, at `cased`, `k = 0`.

- **Applies to:** LaTeX claims with a script on a digit.
- **Kind:** definition.
- **Tested by:** `test_a_script_on_a_digit_run_applies_to_the_whole_number_the_run_forms`.

### A blank is not a letter

**Follows from:** Find text, never compute it (A3), Edit cost (D3).

A blank and a letter are different cells: replacing one by the other, or swapping a letter with an adjacent blank, is a deletion plus an insertion, two edits, and never one.

`∀ g`: `ab cd` against `abXcd` (the blank replaced by a letter) and against `a bcd` (the letter `b` swapped with the blank): `match(g, o; folded, 1) = ∅` and `match(g, o; folded, 2) ≠ ∅`.

- **Applies to:** text claims at `folded`.
- **Kind:** definition.
- **Tested by:** `test_a_blank_is_not_a_letter`.

### Moving a script's group without visible delimiters changes nothing

**Follows from:** Same drawing, same score (A2).

A group written with braces draws no delimiter, so moving a script's group across its base changes nothing the page draws: `{xy}^2` is `xy^2`. A group written with parentheses draws them, so `(xy)^2` differs from `xy^2`.

`∀ (a, b)` in `{({xy}^2, xy^2), (xy^2, {xy}^2)}`: each finds the other at `cased`, `k = 0`; `(xy)^2` and `xy^2` find neither the other.

- **Applies to:** LaTeX claims over a script.
- **Kind:** definition.
- **Tested by:** `test_moving_a_scripts_group_without_visible_delimiters_changes_nothing`.

### Exact equality is symmetric and transitive

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Match (D4).

At a match level, two texts are within `k` edits of each other or they are not, whichever of them is the claim and whichever is the page; at `k = 0` they either read to the same tokens or they do not, and equality chains. The claim side and the page side differ in exactly one rule, stated once: a skippable cell is required of neither and free on the page ([section 2](#2-the-token-stream-and-reading-chain), proposition [Skippable cells never break a match](#skippable-cells-never-break-a-match)), and a claim that writes a quantity and its unit has the blank between them free (proposition [In a claim that writes a quantity and its percent or currency sign the blank between them is free](#in-a-claim-that-writes-a-quantity-and-its-percent-or-currency-sign-the-blank-between-them-is-free)). Any other asymmetry is a bug. Equality at cost 0 is an equivalence on the readings of pages with no skippable cell; with an optional run it is symmetric but not transitive (a struck run: `a` equals `a<s>b</s>` and `a<s>b</s>` equals `ab`, but `a` is not `ab`).

`∀ a, b, c, point, k`: `equal(a, b; k) ⇔ equal(b, a; k)`, and at `k = 0`, `equal(a, b) ∧ equal(b, c) ⇒ equal(a, c)`, where `equal(x, y; k)` reads `x` as a claim and `y` as a page and asks whether `y` as a whole is within `k` edits of `x` at `point`.

- **Applies to:** text claims at `point ∈ {cased, folded}`, `k ∈ {0, 1, 2}` for symmetry and `k == 0` for transitivity, generated from the fold classes of D9 and from maths with scripts. The pool holds the texts a page reads with no skippable cell (a footnote mark, a blank before one): the optional-site rule makes them one-sided, so they are outside this proposition.
- **Kind:** relation.
- **Cost:** `O(1)·V` (up to 4 calls per case).

### Folding twice is folding once

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Match levels (D9).

The fold of a level is idempotent, and a text equals its own fold at that level: reading the canonical text again gives the same tokens.

`∀ s, point`: `fold_p(fold_p(s)) = fold_p(s)`, and `equal(s, fold_p(s); point, 0)` and `equal(fold_p(s), s; point, 0)`.

- **Applies to:** strings generated from the fold classes of D9, at `point ∈ {cased, folded}`.
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 calls per case).

### The first window exists exactly when any window exists

**Follows from:** Match (D4), Same input, same verdict (D1).

Asking for only the first window is an optimisation of asking for all of them; the two agree on whether a window exists.

`∀ g, o, point, k`: `match(g, o; point, k, first) ≠ ∅ ⇔ match(g, o; point, k) ≠ ∅`.

- **Applies to:** text claims and pages generated from the fold classes of D9, `k ∈ {0, 1, 2}`.
- **Kind:** equivalence.
- **Cost:** `O(1)·V` (2 calls per case).

### A test's own identifications only add matches and its separations only remove them

**Follows from:** Find text, never compute it (A3), Looser never loses (A6), Match levels (D9).

Declaring more `args.equiv` classes never loses a match, and declaring more `args.distinct` characters never gains one.

`∀ g, o, E ⊆ E′, D ⊆ D′`: `match(g, o; E) ≠ ∅ ⇒ match(g, o; E′) ≠ ∅`, and `match(g, o; distinct D′) ≠ ∅ ⇒ match(g, o; distinct D) ≠ ∅`.

- **Applies to:** present text claims at `folded`, `k == 0`, and present LaTeX claims (`\nu` finds `$v$` under `args.equiv: [[v, ν]]` and does not without it). A class of look-alike marks (`LOOKALIKE_MARKS` in `classes.py`, [equiv.md](equiv.md)) equates two cells only where both read with the same role, so `kg·m` finds `kg⋅m` and `$a\cdot b$` finds `a·b` under it and not without it.
- **Kind:** monotone.
- **Cost:** `O(1)·V` (4 calls per case).

### Splitting a paragraph at a space keeps a match

**Follows from:** Same drawing, same score (A2), Match (D4).

Writing the same words in two blocks instead of one paragraph does not lose a match at `cased` or `folded`, unless a quantity spans the split.

`∀ g = w₁ ␠ w₂, point`: `match(g, ⟨p⟩w₁ ␠ w₂⟨/p⟩; point, 0) ≠ ∅ ⇒ match(g, ⟨p⟩w₁⟨/p⟩⟨p⟩w₂⟨/p⟩; point, 0) ≠ ∅`.

- **Applies to:** text claims of words that form no quantity across the split.
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per case).

### A page may close or open the bracket a gold leaves open

**Follows from:** What the page shows (D2), Match (D4).

A gold cut from a passage keeps half of a bracket, and the page may close or open it: a gold that opens a bracket round a number list (`(7, 8`) or closes one unmatched (`7, 8) and`) is found in the page that writes the bracket whole, whenever it is found in the page as written.

`∀ items` a number list `N, N`, `lead`, `tail`: `found("(" + items, lead + "(" + items + ")" + tail)` and `found(items + ") and", lead + "(" + items + ") and")` hold when the gold is found in its own page.

- **Preconditions:** `preset == present.text`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** text claims holding a number list and a bracket opened or closed unmatched.
- **Kind:** preserve.
- **Cost:** a handful of calls per claim.
- **Tested by:** the relation over fixtures (`test_closing_or_opening_a_bracket_around_a_gold_never_changes_the_verdict`) and the dataset relation `test_every_real_text_with_a_number_list_ignores_a_bracket_closed_after_it`.

### A changed number or a word inside the closed bracket still fails

**Follows from:** What the page shows (D2), Match (D4).

Only the bracket is free: a page whose list has another number, or whose list a word splits, is not a match for the gold list.

`∀ items`, `lead` with no window of the gold: `found("(" + items, lead + "(" + items' + ")")` fails for `items'` the list with its first number changed or a word put between its numbers.

- **Preconditions:** as the proposition above.
- **Applies to:** the same claims.
- **Kind:** flip.
- **Cost:** a handful of calls per claim.
- **Tested by:** `test_a_changed_number_in_the_closed_bracket_still_fails` and the second half of the dataset relation.

### Spacing or a stop beside a root sign never changes an equation verdict

**Follows from:** What the page shows (D2), Match (D4).

Spacing is free in every other equation symbol, and a root sign is no exception: an equation claim is found where the page writes the same equation with a spacing command after the radicand, a stop after the last radicand, or a blank between the sign and the radicand, for `\surd` as for `\sqrt`.

`∀ sym ∈ {\surd, \sqrt}`, radicand, spacing command `sp`, `left`, `right`: `found(g, g)`, `found(g, g with sp after the radicand)` and `found(g with sp, g)` hold; a stop after the last radicand also holds, after a digit as after a letter: a point is a decimal point only between digits, and a stop at a span's end is the sentence's (`\sqrt{2}.` is found where `\sqrt{2}` is written, and the other way round).

- **Preconditions:** `preset == present.latex.non_plain`, page checks: non-missing and non-degenerate HTML.
- **Applies to:** equation claims that write a root sign.
- **Kind:** preserve.
- **Cost:** a handful of calls per claim.
- **Tested by:** `test_spacing_or_a_stop_beside_a_root_never_changes_an_equation_verdict` and `test_every_real_surd_equation_ignores_a_spacing_after_it` (the dataset relation).

### A changed radicand or symbol still fails beside spacing

**Follows from:** What the page shows (D2), Match (D4).

The spacing is free, the equation's symbols are not: a page with another radicand, or with the root sign replaced by another symbol, is not a match, whatever spacing stands beside it.

`∀` the equations of the proposition above: `found(g, g')` fails for `g'` the equation with its radicand changed, or with `\surd` replaced by `\partial`.

- **Preconditions:** as the proposition above.
- **Applies to:** the same claims.
- **Kind:** flip.
- **Cost:** a handful of calls per claim.
- **Tested by:** `test_a_changed_radicand_or_symbol_still_fails_beside_spacing` and the second half of the dataset relation.

---

---

## 4. Family 2: `count`

`count(windows, lo, hi) → Bool` checks `lo ≤ |non_overlap(windows)| ≤ hi` at `k = 0` (`lo ∈ ℕ`, `hi ∈ ℕ ∪ {∞}`, `lo ≤ hi`). At `k > 0`, counting is forbidden; only existence (`[1, ∞)`) and non-existence (`[0, 0]`) are defined.

### Positive count passes on its own answer

**Follows from:** Match (D4), Count and order (D5), Verdict rules (D6).

Every positive count test passes on its own canonical answer page.

`∀ c` with `op == count ∧ lo ≥ 1`: `v(c, page(g_c)) = pass`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.*, repeat}` (`lo ≥ 1`), page checks: non-missing & non-degenerate HTML.
- **Applies to:** positive count claims (`op == count ∧ lo ≥ 1`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (1 call per claim).

### Silent output passes only when zero is allowed

**Follows from:** Match (D4), Count and order (D5), Verdict rules (D6).

An empty, whitespace-only, empty-tag, or `alt`-only output passes `count(windows, lo, hi)` if and only if `lo == 0`.

`∀ c` with `op == count` and silent `o`: `v(c, o) = pass ⇔ lo == 0`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.*, absent, repeat}`, page checks: non-missing & non-degenerate HTML (silent/empty body).
- **Applies to:** all count claims (`op == count`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (4 calls per claim).

### Overlapping windows are counted once

**Follows from:** Count and order (D5).

At budget zero, `count` selects the greatest number of non-overlapping windows (earliest-end greedy, `ops.non_overlapping`) so overlapping occurrences are counted once (e.g. windows `(0, 4), (0, 1), (2, 4)` count `2`, not `1`).

`∀ m` at `k = 0`: `|non_overlap(m(o))|` is earliest-end greedy maximum non-overlapping selection (`ops.non_overlapping`; e.g. `"foo bar foo"` in `"foo bar foo bar foo"` has count `1`, and intervals `(0, 4), (0, 1), (2, 4)` have count `2`).

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == repeat` (`hi ≥ 1`), page checks: non-missing & non-degenerate HTML.
- **Applies to:** bounded exact count claims (`op == count ∧ k == 0 ∧ hi ≥ 1`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (5 calls).

### Widening the count range preserves a pass

**Follows from:** Count and order (D5), Verdict rules (D6).

Widening `[lo, hi]` to a containing range `[lo′, hi′]` never turns a passing count into a failure.

`∀ m, o` and `lo′ ≤ lo ≤ hi ≤ hi′`: `count(m(o), lo, hi) ⇒ count(m(o), lo′, hi′)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k = 0`, `preset == repeat` (`lo ≥ 1, hi < ∞`), page checks: non-missing & non-degenerate HTML.
- **Applies to:** bounded positive exact count claims (`op == count ∧ k == 0 ∧ lo ≥ 1 ∧ hi < ∞`).
- **Kind:** monotone.
- **Cost:** `O(1)·V` (2 calls per claim).

### Adding unrelated text never breaks a found claim

**Follows from:** Match (D4), Count and order (D5).

Appending or prepending an unrelated block separated at a word and block edge preserves the count verdict.

`∀ m, o, x` with `m(x) = ∅` and no straddling window: `count(m(o ⧺ x), lo, hi) = count(m(x ⧺ o), lo, hi) = count(m(o), lo, hi)`.

- **Preconditions:** `point ∈ {cased, folded}`, `k ≥ 0`, `preset ∈ {present.*, absent, repeat}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all count claims (`op == count`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (3 calls per claim).

### Adding a copy raises the count by one

**Follows from:** Match (D4), Count and order (D5), Verdict rules (D6).

At budget zero, `n` isolated copies pass `[n, n]` while `n − 1` and `n + 1` isolated copies fail.

`∀ m` at `k = 0` and isolated outputs `o₁, o₂`: `|non_overlap(m(o₁ ⧺ o₂))| = |non_overlap(m(o₁))| + |non_overlap(m(o₂))|`.

- **Preconditions:** `point == folded`, `k = 0`, `preset == repeat`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** exact repeat count claims (`op == count ∧ k == 0 ∧ hi < ∞ ∧ preset == repeat`).
- **Kind:** flip.
- **Cost:** `O(1)·V` (3–4 calls per claim).

### Zero count and at least one are complements at equal budget

**Follows from:** Count and order (D5), Verdict rules (D6).

At the same match parameters and edit budget, `count(windows, 0, 0)` passes if and only if `count(windows, 1, ∞)` fails.

`∀ m, o`: `count(m(o), 0, 0) ⇔ ¬count(m(o), 1, ∞)`.

- **Preconditions:** `point == folded`, `k ≥ 0` (equal `k` on both sides), `preset ∈ {present.text, absent}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** zero-count claims (`op == count ∧ lo == 0 ∧ hi == 0 ∧ preset == absent`).
- **Kind:** duality.
- **Cost:** `O(1)·V` (6 calls per claim).

---

## 5. Family 3: `seq`

`seq(anchors, gaps, quantifier) → Bool` checks ordered anchor window sets `anchors = [W₁, …, Wᵣ]` separated by gap constraints `gaps = [γ₁, …, γᵣ₋₁]` (`any`, `empty`, `printed(p)`) under `quantifier ∈ {∃, ∀}`.

### Sequence passes on its own answer

**Follows from:** Match (D4), Count and order (D5).

Every `seq` test passes on its own canonical answer page.

`∀ c` with `op == seq`: `v(c, page(g_c)) = pass`.

- **Preconditions:** `point == folded`, `k ≥ 0` (`k = 0` for `blank_field`), `preset ∈ {order, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all sequence claims (`op == seq`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (1 call per claim).

### Silent output fails every sequence

**Follows from:** Match (D4), Count and order (D5).

An empty, whitespace-only, empty-tag, or `alt`-only output fails every `seq` test.

`∀ c` with `op == seq` and silent `o`: `v(c, o) = fail`.

- **Preconditions:** `point == folded`, `k ≥ 0`, `preset ∈ {order, blank_field}`, page checks: non-missing & non-degenerate HTML (silent/empty body).
- **Applies to:** all sequence claims (`op == seq`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (4 calls per claim).

### Sequence anchors obey match invariances

**Follows from:** Match (D4), Count and order (D5).

Every anchor in a `seq` test obeys `match`'s inert-markup and fold invariances, including under leading empty tables; container swaps preserve each anchor's match within inert wrappers and same-row cells, while row edges and table-to-prose boundaries do not join tokens into one anchor window.

`∀ seq(anchors, gaps, Q)`: each anchor `mᵢ` inherits [Inert markup is invisible](#inert-markup-is-invisible), [Windows cross cell seams but never row edges](#windows-cross-cell-seams-but-never-row-edges), and [Equivalent folds preserve a match](#equivalent-folds-preserve-a-match) on the shared stream `R(o)`.

- **Preconditions:** `point == folded`, `k ≥ 0` (`k = 0` for `blank_field`), `preset ∈ {order, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all sequence claims (`op == seq`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (3–5 calls per claim).

### Swapping ordered anchors breaks order

**Follows from:** Count and order (D5).

Matched anchors in `order` share no token, and swapping two disjoint single occurrences flips a pass to a fail.

`∀ seq([m₁, m₂], [any], ∃)`: windows satisfy `end(w₁) ≤ start(w₂)`, and for disjoint `o = g₁ ⧺ sep ⧺ g₂`, `v(g₁ ⧺ sep ⧺ g₂) = pass` while `v(g₂ ⧺ sep ⧺ g₁) = fail`.

- **Preconditions:** `point == folded`, `k ≥ 0`, `preset == order`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** existential `any`-gap sequences (`op == seq ∧ Q == ∃ ∧ gaps == (any,)`).
- **Kind:** flip.
- **Cost:** `O(1)·V` (3 calls per claim).

### Anchor budgets are monotone and independent

**Follows from:** Looser never loses (A6), Match (D4), Count and order (D5).

Raising one anchor's edit budget never breaks a passing `order`, and one anchor's budget never leaks into the other anchor.

`∀ seq([m₁(k₁), m₂(k₂)], [any], ∃)`: verdict is monotone increasing in `k₁` and `k₂` separately; perturbing an editable cell of `g₁` beyond `k₁` fails even when `k₂ > 0`.

- **Preconditions:** `point == folded`, `k_b, k_a ≥ 0`, `preset == order`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** existential sequences (`op == seq ∧ Q == ∃`).
- **Kind:** monotone / flip.
- **Cost:** `O(1)·V` (2–3 calls per claim).

### Gap constraints accept allowed fillers and reject violations

**Follows from:** Count and order (D5), Verdict rules (D6).

An `any` gap is monotone under insertion, while `empty` and `printed` gaps accept whitespace and blank placeholders and fail on any letter, digit, or checked checkbox.

`∀ seq(anchors, gaps, Q)`: inserting unrelated text into an `any` gap preserves pass; inserting blank placeholders (`___`, whitespace, `p` once for `printed(p)`) into `empty`/`printed` preserves pass, while inserting any letter, digit, or checked box (`☑`) flips pass to fail.

- **Preconditions:** `point == folded`, `k ≥ 0` (`k = 0` for `blank_field`), `preset ∈ {order, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all sequence claims (`op == seq`).
- **Kind:** monotone / flip / preserve.
- **Cost:** `O(1)·V` (2–3 calls per claim).

### Quantifiers match existence and universal conjunction

**Follows from:** Count and order (D5).

An existential sequence (`ops.seq` parameter `every`: `false = ∃`, `true = ∀`) preserves a pass when trailing text is appended, while a universal sequence passes if and only if at least one label exists and every occurrence satisfies its gap.

`∀ seq([m₁, m₂], [γ], ∃)`: `v(o) ⇒ v(o ⧺ x)`. `∀ seq([m₁, m₂], [γ], ∀)`: `v(o) ⇔ m₁(o) ≠ ∅ ∧ ∀ w ∈ non_overlap(m₁(o)): ok(w, γ, m₂)`.

- **Preconditions:** `point == folded`, `k ≥ 0` (`k = 0` for `blank_field`), `preset ∈ {order, blank_field}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** all sequence claims (`op == seq`).
- **Kind:** monotone / flip.
- **Cost:** `O(1)·V` (2–3 calls per claim).

### Extra stop outside the region leaves blank field unchanged

**Follows from:** Count and order (D5), Verdict rules (D6).

Adding a stop token outside every failing label region leaves a `blank_field` verdict unchanged.

`∀ seq([m_label, m_stop], [γ], ∀)`: appending a stop token after the existing stop leaves `v(o)` unchanged.

- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** universal sequences (`op == seq ∧ Q == ∀`).
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per claim).

### A closing sequence anchor may be the end of the page

**Follows from:** Count and order (D5), Verdict rules (D6).

In `seq`, a closing anchor may be the end of the page, so a `blank_field` region runs to the next stop or, if there is none, to the end of the page.

`∀ seq([m_label, PAGE_END], [empty], ∀)`: `<p>label ___</p>` passes, while `<p>label FilledText</p>` fails even with no explicit stop after `label`.

- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** universal sequences without a closing stop (`op == seq ∧ Q == ∀`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 examples).

### The gap ends at the nearest closing anchor or the end of the page

**Follows from:** Count and order (D5), Verdict rules (D6).

In universal `seq`, each anchor's gap ends at the nearest following closing anchor (or the end of the page if none follows), never skipping past a stop to a later one.

`∀ seq([m₁, m₂], [γ], ∀)` and `w₁ ∈ non_overlap(m₁(o))`: let `w₂ = min({w ∈ m₂(o) ∪ {PAGE_END} : before(w₁, w)})`; the gap constraint `γ` is evaluated on `(w₁, w₂)` alone.

- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** universal sequences (`op == seq ∧ Q == ∀`).
- **Kind:** definition.
- **Cost:** `O(1)·V` (2 examples).

### A stop includes a printed item number directly before it

**Follows from:** One reading for everything (A1), Count and order (D5), Verdict rules (D6), Plain text, empty gaps, placeholders (D10).

A stop is the next field's label together with its printed item number: a positive item-number token (1–3 decimal digits of any numeral system, not all zeros, optionally with one letter and/or a closing `.` or `)`, e.g. `9`, `12.`, `9B.`, `3a`, `١٢.`) standing directly before the stop with nothing else between belongs to the stop, not to the gap; any other text in the gap still fails. `0`, `(1)`, `a)` and `IV.` are not item numbers and stay part of the gap. A printed text of a blank field is read like a text claim: `N/A` is found as `n/a` at `folded` only, and `____` is found as `_ _ _ _` at both levels.

`∀ label, stop, item_no` directly preceding `stop`: `blank_field(label, stops={stop})` passes on `label ... item_no stop`, and fails on `label value item_no stop` (e.g. `Name: Ann 12 Address:`).

- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** blank-field claims (`preset == blank_field`).
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (34+ cases + negative guard).

### A window inside a longer anchor belongs to that anchor

**Follows from:** Count and order (D5).

When a sequence asks for EVERY copy of an anchor (`ops.seq` parameter `anchor_texts`: the anchors whose longer windows remove a copy), a copy lying inside a window of a different, longer anchor is not a copy; existential ('some') sequences do not drop contained windows (`Order('Item 1', 'Item 1 Item 1')` on `'Item 1 Item 1 Item 1'` passes).

`∀ seq([m_label, m_stop], [γ], ∀)`: any `w ∈ m_label(o)` contained in a strictly wider `s ∈ m_stop(o)` (`s.first ≤ w.first ∧ w.last ≤ s.last ∧ (s.first < w.first ∨ w.last < s.last)`) is excluded from `m_label(o)` (e.g. `Name:` inside `Last Name: Smith` when `stops = ["Last Name:"]`). For `∃`, contained windows are kept.

- **Preconditions:** `point == folded`, `k = 0`, `preset ∈ {blank_field, order}`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** universal sequences with a stop containing the label (`op == seq ∧ Q == ∀`), and existential `order` contrast witness (`op == seq ∧ Q == ∃`).
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (3 examples).

### Adjacent claims in one match are a sequence with an empty gap

**Follows from:** Match (D4), Count and order (D5), Plain text, empty gaps, placeholders (D10).

If the two-part text `g₁ ␠ g₂` matches exactly, then `g₁` and `g₂` are a sequence whose gap is empty.

`∀ g₁, g₂, o, point`: `match(g₁ ␠ g₂, o; point, 0) ≠ ∅ ⇒ seq([g₁, g₂], empty gap, ∃)(o; point, 0)`.

- **Applies to:** text claims with two parts, at `point ∈ {cased, folded}`, `k == 0`.
- **Kind:** implication.
- **Cost:** `O(1)·V` (3 calls per case).

---

## 6. Verdict rules

Gold JSON is unchanged. The loader expands every text-family test into one row of this table:

| Verdict rule (today's type) | Gold args (unchanged) | Operation | Parameters |
|---|---|---|---|
| **present (text)** | `content{text, max_diffs, exact_case}` | `count` | `match(text; text, cased if exact_case else folded, k=max_diffs, visible)`, `[1, ∞)` |
| **present (number)** | `content{number}` | `count` | Loader expands `Number(n)` → `match(n; text, folded, k=0, visible)`, `[1, ∞)` |
| **present (latex, plain)** | `content{latex}` where `plain(x)` | `count` | Loader expands to `t = plain_text(x)` (scripts kept, e.g. `x² + y²`): `match(t; text, cased, k=0, visible)`, `[1, ∞)` |
| **present (latex, non-plain)** | `content{latex}` where `¬plain(x)` | `count` | `match(x; latex, cased, k=0, visible)`, `[1, ∞)` |
| **absent** | `content{text}, absent:true` | `count` | `match(text; text, folded, k=k_a, visible)`, `[0, 0]`, `k_a = ⌊¼·|fold(text)|⌋` whatever the claim's `max_diffs`: an absence excludes close copies as well as exact ones |
| **repeat** | `content{text\|number}, count n` (or `[min, max]`) | `count` | `match(g; text, folded, k=max_diffs, visible)`, `[min, max]` (gold stays `[n, n]`; the budget is the claim's own `max_diffs`) |
| **order** | `before, after, max_diffs, after_diffs` | `seq` | `anchors = [match(b; text, folded, k_b, visible), match(a; text, folded, k_a, visible)]`, `gaps = [any]`, `quantifier = ∃` |
| **blank_field** | `label, printed?, stops` | `seq` | `anchors = [match(label; text, folded, 0, visible), match(stops; text, folded, 0, visible)]`, `gaps = [printed(p) if p else empty]`, `quantifier = ∀` |

---

## 7. What follows from the three homes

Because every verdict rule compiles to `match`, `count`, and `seq` over one stream `R(o)`, the former cross-type relations become consequences of Sections 3–6. They remain tested in `tests/laws/test_presets.py` to guard against wiring regressions.

### A silent output passes every negative claim and fails every positive one

**Follows from:** Verdict rules (D6), Page checks (D7).

An output that holds nothing a reader sees (an empty page, empty paragraphs, blanks and line breaks only, no blocks, no images) passes a claim exactly when the claim holds on the empty page: a claim of an absence or a bound holds there, a count claim whose range includes 0 holds there ([Silent output passes only when zero is allowed](#silent-output-passes-only-when-zero-is-allowed)), and a claim that something is there does not. Every test type is in exactly one of these two lists:

- **Passes on a silent output (an absence or a bound):** `absent`, `alt_text`, `empty_cell_ratio`, `layout_absent`, `max_tables`, `no_block_in_cell`, `no_excess_repeats`, `no_invented_text`, `page_near_empty`. (`alt_text` asks that no image lacks alt text, so a page with no image holds.)
- **Fails on a silent output (a presence):** `blank_field`, `figure_text`, `format`, `heading_levels`, `layout_kind`, `list_markers`, `order`, `present`, `repeat`, `table_cell`, `table_shape`.

`∀ claim c, silent o`: `v(c, o) = pass ⇔ c holds with no windows, no blocks, no tables and no images`.

- **Follows from:** [Silent output passes only when zero is allowed](#silent-output-passes-only-when-zero-is-allowed) and [Silent output fails every sequence](#silent-output-fails-every-sequence) for the text family.
- **Preconditions:** the output is supplied (a missing output fails every test), page checks: non-degenerate.
- **Applies to:** every test type of the scorer.
- **Kind:** page check.
- **Cost:** one call per test type and silent page.

### Absent is never present

**Follows from:** Count and order (D5), Verdict rules (D6).

`absent` excludes close copies as well as exact ones: its budget is `k_a = ⌊¼·|fold(g)|⌋`, read at `folded`, whatever the claim's own `max_diffs`. At that budget `absent` is the exact negation of `present` on the visible projection, and a larger or equal `present` budget never contradicts it.

`absent(g, o) ⇔ ¬present(g, folded, k_a)(o)` with `k_a = ⌊¼·|fold(g)|⌋`, and `k_p ≤ k_a ⇒ (absent(g, o) ⇒ ¬present(g, folded, k_p)(o))`.

- **Follows from:** [Zero count and at least one are complements at equal budget](#zero-count-and-at-least-one-are-complements-at-equal-budget) and [Larger edit budget never loses a match](#larger-edit-budget-never-loses-a-match).
- **Preconditions:** `point == folded`, `k_a = ⌊¼·|fold(g)|⌋`, `preset == absent`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** absent claims (`preset == absent`).
- **Kind:** duality.
- **Cost:** `O(1)·V` (8 calls per claim).

### A length-derived budget counts cells, not code points

**Follows from:** Every script alike (A5), Edit cost (D3).

An edit is one cell (a grapheme cluster, or an atomic cell), so a budget derived from a text's length counts that text in cells too: `|fold(g)|` in `k_a = ⌊¼·|fold(g)|⌋` is the number of grapheme clusters of the folded claim, never its number of code points. A claim of `n` cells gets the same budget whether it is written in Latin, Devanagari, Hangul or emoji; a combining mark, a joiner or a variation selector adds no budget.

`|fold(g)|` is `cells(fold(g))`, and for two claims with the same number of cells the derived budgets are equal.

- **Follows from:** [Absent is never present](#absent-is-never-present) and the edit metric (Edit cost (D3)).
- **Preconditions:** any rule that derives an edit budget or a ratio threshold from the length of a claim.
- **Applies to:** `absent` (`k_a`) and every other length-derived budget.
- **Kind:** invariance.
- **Cost:** `O(1)·V`.

### Number verdict rule equals exact text

**Follows from:** Verdict rules (D6).

A number claim is a text claim, and a bare number in it is found only as its own token. A `present.number` claim gives the exact same verdict as a `present` text claim at budget zero, including across table-cell seams.

`present(Number(n))(o) ⇔ present(Text(n, k=0, folded))(o)`.

- **Follows from:** loader expansion of `Number` and [Token stream never depends on the claim](#token-stream-never-depends-on-the-claim).
- **Preconditions:** `point == folded`, `k = 0`, `preset == present.number`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** number claims (`preset == present.number`).
- **Kind:** duality.
- **Cost:** `O(1)·V` (4–6 calls per claim).

### Order verdict rule implies both anchors are present

**Follows from:** Match (D4), Count and order (D5), Verdict rules (D6).

Passing `order(b, a)` implies both `present(b)` and `present(a)`, disjoint `b ⧺ sep ⧺ a` passes `order`, and both see identical windows on slash-delimited text.

`order(b, a, k_b, k_a)(o) ⇒ present(b, k_b)(o) ∧ present(a, k_a)(o)`, with identical `match` windows across `present` and `order`.

- **Follows from:** [Sequence anchors obey match invariances](#sequence-anchors-obey-match-invariances), [Swapping ordered anchors breaks order](#swapping-ordered-anchors-breaks-order), and [Token stream never depends on the claim](#token-stream-never-depends-on-the-claim).
- **Preconditions:** `point == folded`, `k_b, k_a ≥ 0`, `preset == order`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** order claims (`preset == order`).
- **Kind:** monotone / duality.
- **Cost:** `O(1)·V` (3–6 calls per claim).

### Repeat verdict rule agrees with present and absent

**Follows from:** Count and order (D5), Verdict rules (D6).

A `repeat` claim with `lo ≥ 1` implies `present` at the claim's own budget `max_diffs`: a copy within that budget is a copy. `repeat` reads at the folded level. Repeat counts are the interval `[mandatory, total]` of copies: `total` counts every copy, `mandatory` the copies of the base reading (every optional run, struck text, skipped), so a copy that needs a struck cell to match is optional even if it also holds cells that are not (`ab` on `a<s>b</s>` has mandatory 0), and a claim `[lo, hi]` passes when that interval meets it: `repeat[0, 0]` passes when the mandatory count is 0, struck copies included. `absent` is the invented-text guard and fails on any copy, struck included; it is a separate proposition, read at `k_a`.

`repeat(g, [lo, hi])(o)` with `lo ≥ 1 ⇒ present(g, k)(o)` for the claim's budget `k = max_diffs`, and `repeat(g, [lo, hi])(o) ⇔ [mandatory(g, o), total(g, o)] ∩ [lo, hi] ≠ ∅`; `repeat(g, [0, 0])(o) ⇔ mandatory(g, o) = 0`, while `absent(g)(o) ⇔ total(g, o) = 0`.

- **Follows from:** [Widening the count range preserves a pass](#widening-the-count-range-preserves-a-pass) and [Zero count and at least one are complements at equal budget](#zero-count-and-at-least-one-are-complements-at-equal-budget).
- **Preconditions:** `point == folded`, `k ≥ 0`, `preset == repeat`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** repeat claims (`preset == repeat`), each at its own `max_diffs`.
- **Kind:** monotone / duality.
- **Cost:** `O(1)·V` (2–5 calls per claim).

### Blank field verdict rule implies its label is present

**Follows from:** Count and order (D5), Verdict rules (D6).

Passing `blank_field(label)` implies its label is present at level `folded`, and fails whenever the label is absent.

`blank_field(label, printed?, stops)(o) ⇒ present(label; folded, 0, visible)(o)`.

- **Follows from:** [Quantifiers match existence and universal conjunction](#quantifiers-match-existence-and-universal-conjunction) and [Gap constraints accept allowed fillers and reject violations](#gap-constraints-accept-allowed-fillers-and-reject-violations).
- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** blank-field claims (`preset == blank_field`).
- **Kind:** monotone.
- **Cost:** `O(1)·V` (3 calls per claim).

### A blank field is blank when only blanks stand after its label up to its stop

**Follows from:** One reading for everything (A1), Count and order (D5), Verdict rules (D6).

A blank field is blank when nothing but blanks, skippable cells, one copy of its printed mask and the next label stands in its label's field. Outside a table the field runs from the label to the next label (a stop, or a later copy of the label itself) or the end of the page, over lines and paragraphs. In a table it is the rest of the label's own cell; when that holds nothing, the whole cell to its right; or, when the label sits in a header row (a row of header cells), the whole cell below it. A stop inside the field ends it; what stands past the field is another field's. A label and a stop are found in the base reading: a struck copy of a label is neither a label nor a stop (a label or stop written with struck letters is read without them, as the page is). An image fills a field as text does: the reader emits an image token, and a field holding one is not blank. What stands before the label never counts: not on its line, not on the lines above, not in a cell to its left. A label that is split over cells or lines is located as one sequence.

A blank-field test is well formed only when its label can be told from its own stop: on the page of the label, a blank and the stop, no window of the stop opens where the label does and runs past it. A label `a` with a stop `a a` is ill formed (the page `a a a` has the stop's window over the label, so no label remains); a stop that merely begins with the label (`Date:` in `Date of birth:`) is well formed. A blank-field test is also ill formed when a reading of its label (with or without a skippable run) has a window that opens where the label does and reaches across the blank into its stop: a label that ends in a skippable mark (`a¹`) with a stop that begins with the same mark (`¹ c`) reads on the page `a¹ ¹ c` as `a` and as `a¹`, and the window of `a¹` runs into the stop. The gold lint refuses an ill-formed test (rules `blank-field-own-stop` and `blank-field-label-reach`), and the propositions below are stated for well-formed tests.

`∀ label, stop, value`: `blank_field(label, stops={stop})` passes on `label`, on `value label` and on `label stop value`, and fails on `label value`, whether label and value stand in one line, in paragraphs, in a cell, or in neighbouring cells of a row; in a header row the cell below the label is its field and a stop in it ends the field; a value past the field (two cells to the right, a row below a body-row label) passes; an image fails like a value; a later copy of the label stops the field and every copy is read.

- **Follows from:** [Gap constraints accept allowed fillers and reject violations](#gap-constraints-accept-allowed-fillers-and-reject-violations) and [The gap ends at the nearest closing anchor or the end of the page](#the-gap-ends-at-the-nearest-closing-anchor-or-the-end-of-the-page).
- **Preconditions:** `point == folded`, `k = 0`, `preset == blank_field`, page checks: non-missing & non-degenerate HTML.
- **Applies to:** blank-field claims (`preset == blank_field`).
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (4 calls per witness).

---

## 7b. Containers: tables, format and layout

A table is a grid container of text, format is an attribute of cells, and layout is a set of blocks. Every comparison of text inside a container is `match`, `count` or `seq` on the one reader (A1); a container adds only structure. Tests: `tests/laws/test_containers.py`, in the order of this section.

**Definitions.** *Entry:* a written cell with its position and spans. *Grid:* the slots of the table as the HTML standard places them; a slot no entry covers is vacant. *Neighbour:* the other entry in the first occupied slot beyond an entry's extent on a side; an entry is never its own neighbour. *Blank:* a cell is blank when it holds no non-optional letter, digit or checked box and no image (D10). *Continuation:* a spanning cell written flat is its value in the first slot and blank slots along the span; in a head row a blank slot continues the nearest non-blank entry to its left (a flattened column span), in a body row it continues the nearest non-blank entry above it (a flattened row span), down or across to the next non-blank entry or the edge of the table; the row's role is the head definition's. A slot that could be read both ways (a blank slot with a non-blank entry to its left in a head row and above it in the body) is not recovered: it stays blank. *Head:* a non-blank entry written as a heading: a `th`, an entry in `thead`, or an entry of a head row, that is a row whose every non-blank cell has all its letters and digits bold (it draws like a `th` row), and likewise of a head column (a first column of such cells). A single bold cell in a body row is not a head. The head of a lane is its outermost entry when the lane holds none. *Group:* the ordered labels over a row, outermost first. *Attribute:* bold, italic, underline, strike, superscript, subscript, inserted or code, carried by a cell. *Block:* a label, a box and a text; the text is never compared.

### A whole-cell claim reads as the same text in a paragraph

**Follows from:** One reading for everything (A1), Match (D4).

A claim with no relation matches a table cell exactly when the same claim, as a whole unit, matches the cell's text written alone in a paragraph, at the same level and budget.

`∀ g, x`: `table_cell(g)(<td>x</td>) ⇔ present_unit(g)(<p>x</p>)`.

- **Preconditions:** `point == folded`, `k ≥ 0`, claim with a content cell, page checks: non-missing HTML.
- **Applies to:** `table_cell` with no relation.
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per witness).

### A relation text is read as a cell claim

**Follows from:** One reading for everything (A1), Find text, never compute it (A3), Edit cost (D3).

The text of a neighbour, heading or group is matched exactly as a cell claim is; only a skippable cell (a trailing leader run, a footnote mark) and a blank whose removal leaves the tokens unchanged are free, so a blank between two words that the page writes glued is not.

`∀ r, n`: `relation(r)(n) ⇔ cell_claim(r)(n)`.

- **Preconditions:** `point == folded`, `k ≥ 0`.
- **Applies to:** `up`, `down`, `left`, `right`, `top_heading`, `left_heading`, `right_heading`, `headings`, `section`, `row_groups`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V` (2 calls per witness).

### A span is notation for repeating the cell

**Follows from:** Same drawing, same score (A2).

A relation that holds in a table with a spanning cell holds in the table with that cell written once in each slot it covers; the converse holds when no relation text is matched by the cell's own text.

`∀ table, claim`: `holds(spanned) ⇒ holds(repeated)`; `holds(repeated) ⇒ holds(spanned)` when no relation text matches the anchor.

- **Preconditions:** `point == folded`, positive relations (not `empty` or `end`, which read what the page prints).
- **Applies to:** `table_cell` with a relation.
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per witness).

### A blank under a flattened span continues it

**Follows from:** One reading for everything (A1), Same drawing, same score (A2), Plain text, empty gaps, placeholders (D10).

A value written once with blanks along its span has the same relations as the table written with the span: in a head row the blanks continue the value to their left, in a body row the blanks continue the value above them, each up to the next non-blank entry or the edge of the table; a blank slot that both readings would fill is not recovered, because the output alone leaves no rectangle to read (the page is read without the claim).

- **Preconditions:** the blanks hold nothing and lie along one row of a head row, or one column of a body row.
- **Applies to:** `table_cell` with a relation.
- **Kind:** preserve / flip (a non-blank entry ends the continuation; an ambiguous slot stays blank).
- **Cost:** `O(1)·V`.

### Header writing is one head

**Follows from:** Same drawing, same score (A2), Verdict rules (D6), the head definition above.

A table whose heading row or column is written with `th`, in `thead`, or as a row (column) of bold `td` has the same heading relations; in a lane with no written head the outermost entry serves.

- **Preconditions:** `point == folded`.
- **Applies to:** `top_heading`, `left_heading`, `right_heading`, `headings`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### A bold cell in a body row is not a head

**Follows from:** Verdict rules (D6), the head definition above (a single bold cell in a body row is not a head).

A single bold cell among plain cells, such as a bold total, is a value, not a heading: it is no head of the cells below or beside it, and adding one changes no heading relation of a table.

- **Preconditions:** `point == folded`; the row (column) holds a non-bold, non-blank cell.
- **Applies to:** `top_heading`, `left_heading`, `right_heading`, `headings`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### Every lane has a head and the heading path only grows downward

**Follows from:** Match (D4).

Every cell of a table with at least one non-blank cell in its lane has a head (the written head, or the outermost entry); and the cells over a cell contain the cells over the cell above it in its column, so a heading that holds for the cell above holds for the cell below when nothing between them is a head row.

- **Preconditions:** `point == folded`; `headings` relation, no spanning cell between the two.
- **Applies to:** `top_heading`, `headings`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### A blank field below a header row is the same for every header writing

**Follows from:** Verdict rules (D6), the head definition above.

A form label in a header row (a row of heads, however they are written) has its field in the cell below it, and a label in any other row has its field to the right; a row of bold cells is a header row exactly as a row of `th` is, and a single bold body cell makes no header row.

- **Preconditions:** the label is a cell of a table.
- **Applies to:** `blank_field` in a table.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`.

### A spanning label and a group row are one row group

**Follows from:** Same drawing, same score (A2).

The group of a row is the same whether its label is a cell that spans the row from the left or a [group row](table_cell.md) above; a new group row ends the group.

- **Preconditions:** `point == folded`.
- **Applies to:** `section`, `row_groups`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`.

### A pipe table and an HTML table read the same grid

**Follows from:** Same drawing, same score (A2).

A Markdown pipe table and the HTML table of the same rows, the first row as headings, give the same cells, heads and relation verdicts; reading a Markdown output includes this conversion.

- **Preconditions:** rows of equal length, no spans.
- **Applies to:** every table test.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### Neighbours are symmetric

**Follows from:** Match (D4).

An entry is below another exactly when the other is above it, and right of it exactly when the other is left of it; an entry is never its own neighbour, and the neighbours of a nested table stay in it.

- **Preconditions:** any grid.
- **Applies to:** `up`, `down`, `left`, `right`.
- **Kind:** definition.
- **Cost:** `O(1)·V`.

### Added content never loses a cell pass

**Follows from:** Match (D4), Count and order (D5).

Adding a table, a row, a column or text outside the anchor's cell never loses a pass of a `table_cell` claim that has no `empty` or `end`, unless the added content changes a cell or ray that a named relation of the claim reads: the anchor, its witnesses, the slots between them, or the edge ray a lane-head reads.

- **Preconditions:** `point == folded`, no shape.
- **Applies to:** `table_cell`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### A blank cell is one thing in every test

**Follows from:** Plain text, empty gaps, placeholders (D10).

A cell with no non-optional letter, digit or checked box and no image is blank to `empty`, `end`, `empty_cell_ratio` and `blank_field`: white space, a no-break or zero-width space, a leader run, a lone dash, an asterisk, an empty check box and a mark are blank, and an image or a checked box is not.

The empty-cell ratio's excusal of group rows is read by [How it reads](empty_cell_ratio.md#how-it-reads); the type page is its one family.

- **Preconditions:** none.
- **Applies to:** `empty`, `end`, `empty_cell_ratio`, `blank_field`.
- **Kind:** definition.
- **Cost:** `O(1)·V` (4 calls per witness).

### The end of a table is a blank field

**Follows from:** Verdict rules (D6), Plain text, empty gaps, placeholders (D10).

`{empty}` on a side holds when every slot touching that side is blank, `{end}` when every slot beyond is blank in the anchor's own table, and a table written after the anchor's table is another table.

- **Preconditions:** the anchor is the only cell of its text.
- **Applies to:** `table_cell` with a shape.
- **Kind:** definition.
- **Cost:** `O(1)·V`.

### The table guards judge slots of tables outside figures

**Follows from:** Same drawing, same score (A2), What the page shows (D2).

`max_tables` counts the tables outside figure regions, nested ones too; `empty_cell_ratio` judges the share of blank slots of each such table of at least the stated number of slots, a spanning cell counting its slots, so a span and its repeats give one verdict; `no_block_in_cell` fails on a descendant of a cell whose default display is a block, a list item or a table, and on two line breaks in a row.

- **Preconditions:** none.
- **Applies to:** `max_tables`, `empty_cell_ratio`, `no_block_in_cell`.
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### A table guard is the text guard run on the cells

**Follows from:** One reading for everything (A1), guards scope.

`no_invented_text` is one proposition with two scopes and the same parameters (`run`, `min_span`, `edit_rate`): the text scope judges the output text outside tables and outside figure regions, the table scope judges the output cells of tables; a scope only picks which output cells are judged, and text is invented when it is found nowhere in the page's gold text, in either scope. An invented run in a cell is not seen by the text scope, and one in prose is not seen by the table scope.

- **Preconditions:** the page holds text of the gold in both scopes.
- **Applies to:** `no_invented_text` with `scope ∈ {text, table}`.
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### Every image the output draws carries alt text

**Follows from:** What the page shows (D2), Verdict rules (D6).

A page passes the image guard when every image it draws (an `img` element; `![..](..)` written in the html text is literal text, not an image, because markdown is converted before the output is stored) has alt text that draws something, and a page that draws no image passes; one image with an empty, white-space or zero-width alt fails the page.

- **Preconditions:** none.
- **Applies to:** the alt-text image guard (`alt_text`).
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### Every table counts, however it is written

**Follows from:** Same drawing, same score (A2).

A table is a `table` element or a Markdown table read through the reader's one Markdown entry point, and `max_tables` counts every table outside figure regions, nested ones included; its gold parameter is the most tables a correct reading of the page could draw.

- **Preconditions:** none.
- **Applies to:** `max_tables`.
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### A table's shape is judged on the table that holds its anchors

**Follows from:** Match (D4), Same drawing, same score (A2).

A table shape claim names anchor cells and ranges of columns and rows; it passes when every output table that holds the most of the anchors has a column count and a row count inside the ranges (unanimity: one tied holder out of range fails it), a span counting the slots it covers; a page with no table holding an anchor fails it.

- **Preconditions:** each range is a whole-number interval; the anchors are cell texts read as cell claims.
- **Applies to:** the table shape guard.
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### A format attribute is not part of a cell's identity

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

Adding or removing bold, italic, underline, inserted or code anywhere leaves every match, count and sequence verdict unchanged; for a span drawn entirely superscript or subscript, superscript and subscript are format marks too, leaving text match, count and sequence verdicts unchanged at both `Words` and `Cased` (only `format` claims see the script; D11 still decides the role of a script run beside baseline text).

- **Preconditions:** `point ∈ {cased, folded}`.
- **Applies to:** all text-family claims.
- **Kind:** preserve.
- **Cost:** `O(1)·V` (2 calls per witness).

### One attribute has one form

**Follows from:** Same drawing, same score (A2).

A tag, a style, a Unicode styled letter or script glyph and a LaTeX command that mean one attribute give the cell the same attribute.

- **Preconditions:** the closed lists of the reader.
- **Applies to:** `format`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### A format claim is a claim on an attribute of located cells

**Follows from:** Find text, never compute it (A3), Match (D4).

A format claim is a claim on the marks of its located cells: it passes exactly when its context is found by `match` and every content cell of its span carries each listed mark and the nearest content cell on each side of the span within the context carries none of them; for a `format` claim a mark is never free, a lone marked digit (`<sub>1</sub>`, no base) is located and its mark checked, and a span may start or end inside a word (`relaxed_edges`).

- **Preconditions:** no edit budget.
- **Applies to:** `format` with `marks`.
- **Kind:** flip.
- **Cost:** `O(1)·V`.

### A negative format claim is not a positive one

**Follows from:** Verdict rules (D6), the empty-output proposition.

`absent` passes exactly when no content cell of the span carries a listed mark in any copy of the context, on every page: a page with no marks passes it.

- **Preconditions:** none.
- **Applies to:** `format` with `absent`.
- **Kind:** definition.
- **Cost:** `O(1)·V`.

### Splitting a bold run at a blank keeps a format verdict

**Follows from:** Same drawing, same score (A2).

A run of marked words written across the cells of one row or across a blank has the same verdict as the same run in a paragraph.

- **Preconditions:** the seam is a blank.
- **Applies to:** `format`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### Heading levels are read only in order

**Follows from:** Find text, never compute it (A3).

`heading_levels` passes exactly when there are distinct headings, each beginning with its gold text, whose levels compare as the gold depths do for every pair; so a shift or a gap in the levels, or another order on the page, keeps the verdict, and a text that is only a paragraph or bold is not a heading. The decision is exact, whatever the number of copies.

- **Preconditions:** none.
- **Applies to:** `heading_levels`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`.

### A list bullet is one bullet cell and never text

**Follows from:** Same drawing, same score (A2).

A list bullet, however it is written (an HTML list, a Markdown `-`, `*` or `1.`), is one bullet cell and never text: an item reads as its content whatever bullet writes it, so the content is found behind any of them. A typed bullet at the start of a line followed by a blank reads as a list bullet, the same drawing as `<ul>` and `<ol>`: `-`, `*`, and the numerals `1.`, `1)` and `(1)`. A number that is part of a quantity or a word is never a bullet: `2.5 kg` and `1.x` stay text. A typed `-` at the start of a line followed by a blank is a bullet whatever follows (`- 7` is a bullet and `7`, `- bb` a bullet and `bb`); a spaced hyphen binds to a number only where it has no left operand, after a currency sign, an opening bracket or punctuation (at the start of a line or cell it is the bullet; see [A sign before a number is a sign or a hyphen by what stands before it](#a-sign-before-a-number-is-a-sign-or-a-hyphen-by-what-stands-before-it)), and there the blank after it is charged. A typed marker at the start of an item's content is a bullet like at any line start: the marker an item draws sits outside its content, so `* one` in `<ul><li>* one</li></ul>` is the drawn bullet and a typed bullet, and `<ol><li>1. a</li></ol>` is the drawn bullet, the typed bullet `1.` and `a`. A numeral bullet is any digit run (`2024. x` at a line start is a bullet, as `<ol start=2024>` draws it); its numeral is never edited, and its closer (`.`, `)`) costs one edit: `1) one` is not found in `1. one` at no edit and is at one, and `1. one` is never found in `2. one`.

- **Preconditions:** none.
- **Applies to:** `list_markers`.
- **Kind:** invariance.
- **Cost:** `O(1)·V`.

### A heading or an item begins after its marker

**Follows from:** Same drawing, same score (A2).

A claim begins a heading or a list item (`opens_with`) when no content cell comes before it but a leading bullet of the closed list (a counter, a written numeral bullet, a section number of any length); there is no limit on characters. The bullet is [one bullet cell](#a-list-bullet-is-one-bullet-cell-and-never-text), however it is written.

- **Preconditions:** none.
- **Applies to:** `heading_levels`, `list_markers`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`.

### A heading is its first line

**Follows from:** What the page shows (D2).

The text of a heading is the run before its first nested block; what follows is another block, however long the page is.

- **Preconditions:** none.
- **Applies to:** `heading_levels`.
- **Kind:** definition.
- **Cost:** `O(1)·V`.

### A numbered item has a numeral bullet

**Follows from:** Same drawing, same score (A2).

An item is numbered when its bullet is an `<ol>` counter or a written numeral bullet of the closed list, and not when it is a bullet or has none; the value of the bullet is never read.

- **Preconditions:** none.
- **Applies to:** `list_markers`.
- **Kind:** preserve / flip.
- **Cost:** `O(1)·V`.

### The holder of a place does not depend on block order

**Follows from:** Same input, same verdict (D1).

`layout_kind` passes exactly when every smallest block that covers the place has the label (or a label below it), so permuting the blocks never changes a verdict and a tie of two labels fails.

- **Preconditions:** none.
- **Applies to:** `layout_kind`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### A looser kind never loses a layout pass, and blocks elsewhere never move the holder

**Follows from:** Same input, same verdict (D1).

If `layout_kind` passes for a kind it passes for every kind above it (`text` above `list` and `form`), and adding a block that covers less than the stated share of the place changes no verdict.

- **Preconditions:** none.
- **Applies to:** `layout_kind`.
- **Kind:** preserve.
- **Cost:** `O(1)·V`.

### Layout absence is the dual of presence and reads no text

**Follows from:** Verdict rules (D6), Find text, never compute it (A3).

`layout_absent` passes exactly when no block has a listed label (compared as written), an empty block list passes, and replacing every block's text changes no layout verdict.

- **Preconditions:** none.
- **Applies to:** `layout_kind`, `layout_absent`.
- **Kind:** definition.
- **Cost:** `O(1)·V`.

---

### A page invents text when a run of its content cells lies in no covered window

**Follows from:** One reading for everything (A1), Find text, never compute it (A3), Numbers are never edited (A4), Match (D4), Where a match sits (D8).

A page invents text when some `run` consecutive grapheme-cluster content cells (a letter or a digit; a base with its combining marks is one cell, symbols, blanks and list enumerators excluded) of the output lie in no covered window. A cell of the output is covered when it lies in a run of `n = min(min_span, the unit's content cells)` consecutive content cells of one unit (a block of text or a table cell) that the chain finds equal, cell by cell and in order, to `n` consecutive content cells of the gold page; blanks, symbols, output-only optional cells and marks are passed over on both sides. A changed cell uncovers only the cells no clean run of `n` holds, so scattered errors leave short gaps and only dense ones (a change in every fewer than `min_span` cells) or invented text reach `run`. The work is linear in the output and the page. The gold page and the output are read by the one reader, all cells: a number is an atom, so an invented number is invention, and a written copy of gold text is covered. Order never matters; a covered cell ends the run; a page with no content cell passes. A smaller `min_span` or a larger gold never creates an invention.

`covered(u) ⇔ present(u, folded, ⌊|u| / edit_rate⌋)(G)`; `invented(o) ⇔ ∃ run consecutive content cells of R(o) in no covered window`.

- **Applies to:** `no_invented_text`, for every valid value of `run`, `min_span` and `edit_rate` (the defaults are one instance).
- **Kind:** definition.
- **Tested by:** `test_a_page_invents_text_when_a_run_of_its_content_cells_lies_in_no_covered_window`.

### A page invents text in its declared scope

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

`no_invented_text` has one proposition and two scopes, named by the test as `scope` (`text` when it says none). The `text` scope judges the output outside its tables (and figure regions); the `table` scope judges only the output's tables, every table counting, nested ones included. A cell of the other scope is neither read nor counted: an invented run in a table passes a `text` test, and an invented paragraph passes a `table` test. Run, window and coverage are those of the proposition above, with the same `run`, `min_span` and `edit_rate`.

- **Applies to:** `no_invented_text` with its declared `scope`.
- **Kind:** scope.
- **Tested by:** `test_a_page_invents_text_in_its_declared_scope`.

### A page repeats excessively when a run is written twice and each of its cells exceeds the gold

**Follows from:** One reading for everything (A1), Match (D4), Count and order (D5).

A page repeats excessively when some run `w` of `min_run` consecutive word-level cells (one per word or quantity in spaced scripts, one per cluster in unsegmented scripts, and each letter or digit of a maths span; footnote marks, list enumerators, symbols and blanks excluded) of the output is written at least twice (`count(w; o) ≥ 2`) and every cell `c` of `w` is written more often in the output than in the gold (`count(c; o) > count(c; G)`). Both sides are read the same way, and a passage the gold prints as often as the output does is no excess.

- **Applies to:** `no_excess_repeats`, for every valid value of `min_run` (the default is one instance).
- **Kind:** definition.
- **Tested by:** `test_a_page_repeats_excessively_when_a_run_is_written_twice_and_each_cell_exceeds_the_gold`.

### A blank page yields at most max_cells content cells

**Follows from:** Same drawing, same score (A2), Every script alike (A5), What the page shows (D2), Plain text, empty gaps, placeholders (D10).

A page that holds nothing to transcribe yields at most `max_cells` grapheme-cluster content cells: `|{c ∈ R(o) : isContent c}| ≤ max_cells`. A content cell is a letter or a digit, struck or not, so struck text and footnote marks that carry a letter or a digit count, while bullets, symbols and blanks are excluded; a base letter with its combining marks is one cell, and a page of symbols has none. `page_near_empty(0)` holds exactly when no letter-or-digit claim is present.

- **Applies to:** `page_near_empty`, for every valid value of `max_cells` (the default is one instance).
- **Kind:** definition.
- **Tested by:** `test_a_blank_page_yields_at_most_max_cells_content_cells`.

### The text guards judge the page outside figure regions

**Follows from:** One reading for everything (A1), Same drawing, same score (A2).

A figure region is a region the reader finds in the output's own markup, never inferred from layout: the text under a `<figure>` (except its `<figcaption>`), under an element with class `img-text`, under a drawing element that holds text such as `svg`, and a table inside a figure. A figure region is judged only by the figure tests; the three text guards neither count nor read it. Text an output writes as plain paragraphs outside any figure element still counts.

- **Applies to:** `no_invented_text`, `no_excess_repeats`, `page_near_empty`.
- **Kind:** scope.
- **Tested by:** `test_the_text_guards_judge_the_page_outside_figure_regions`.

### A page that writes a passage many times is graded by the tests that see it

**Follows from:** Edit cost (D3), Count and order (D5).

A work bound never decides a verdict by itself ([Work stays within the bound](#work-stays-within-the-bound): a breach is a scorer defect, not an outcome of the page), and a page that merely repeats a passage is read in full. A present claim of words it holds passes on a page that writes a passage any number of times; an absent claim of other words passes; `no_excess_repeats` fails it when the gold prints the passage fewer times.

- **Applies to:** every text-family test.
- **Kind:** definition.
- **Tested by:** `test_a_page_that_writes_a_passage_many_times_is_graded_by_the_tests_that_see_it`.

## 8. Cost and how the propositions are tested

- **One file per family, same order:** `tests/laws/test_match_*.py`, `tests/laws/test_count.py`, `tests/laws/test_seq.py`, and `tests/laws/test_presets.py` contain the tests of each proposition, in the exact order of Sections 3–5 and 7; a proposition folded from several (the propositions with `####` cases) keeps the tests of its cases together, one case after the other. See `tests/laws/README.md`.
- **Domain from parameters:** every test selects its claims via a pure predicate on `OpsParams` (`op`, `preset`, `kind`, `point`, `k`, `projection`, `lo`, `hi`, `gaps`, `quantifier`).
- **Exhaustive and fast:** every proposition runs with `OPB_EXPLAIN=0` (disabling the 32× blame pass) over the synthetic fixture corpus and the 86-test gold cell, recording domain size, executed/skipped counts, scorer calls, and wall time.
- **Empty domain fails:** zero matched or zero executed claims fails the run (in gold mode, only explicit single-cell omissions report `empty-in-cell`).
- **Plain-English failures, no hidden REDs:** every failure message names the proposition, the claim, the output, and why it broke. RED propositions stay RED until the scorer obeys the proposition.
