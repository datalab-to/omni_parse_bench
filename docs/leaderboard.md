# Leaderboard details

The README shows one comparable table. This page holds the rest: every column (parameters, 95% confidence
intervals, rank ranges), the uncertainty statistics, and the per-slice scores. Scores are percentages on all
<!-- count:pages -->4,532<!-- /count --> pages (<!-- count:tests -->57,697<!-- /count --> tests, 29 suites). A page the system failed or refused counts with all its tests
failed.

Datalab builds this benchmark and has systems on it. Rows for Datalab's systems are marked **(Datalab)**. Every
test, run and verdict is public, so you can check any row.

- [All rows](#all-rows)
- [Uncertainty and tiers](#uncertainty-and-tiers)
- [Run settings and notes per row](#run-settings-and-notes-per-row)
- [Headline without the synthetic suite](#headline-without-the-synthetic-suite)
- [Price per 1,000 pages](#price-per-1000-pages)
- [Hard slices](#hard-slices)
- [Correct a row](#correct-a-row)

## All rows

All 67 graded systems (54 with a headline, 13 without layout output) use omni-parse-bench 1.14.0
([CHANGELOG](../CHANGELOG.md)) and the v1.1 dataset (<!-- count:tests -->57,697<!-- /count --> tests on <!-- count:pages -->4,532<!-- /count --> pages, 29 suites). Every row is graded with the
same scorer and dataset. Rows marked \* are described in [Starred rows](#starred-rows). Parameters are the
weights' total; 5.2B for OCRia-1 excludes the Docling Heron layout detector, and 35.1B for Infinity-Parser2-Pro is a
mixture of experts.

The headline is the equal-weight mean of Text, Tables, and Layout (1/3 each), and **text + tables** (the mean of Text and Tables) is shown alongside it. Some commercial parsing APIs do not emit every extended layout class in their native API schema (for example, Reducto has no caption, footnote, equation, or code block types; Extend has no footnote or code block types; see [providers.md](providers.md)), which lowers their Layout column rather than indicating broken bounding boxes.

| rank | parser | weights | parameters | headline | 95% CI | rank range | text + tables | text | tables | layout | USD / 1,000 pages |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Gemini 4 Argon | closed | — | 92.9 | [92.3, 93.5] | 1–3 | 91.0 | 91.8 | 90.2 | 96.7 | $66.96 |
| 2 | Gemini 4 Carbon | closed | — | 92.8 | [92.2, 93.5] | 1–4 | 91.4 | 92.0 | 90.9 | 95.6 | $75.16 |
| 3 | Datalab accurate (Datalab) | closed | — | 92.5 | [92.0, 93.0] | 1–3 | 92.6 | 94.0 | 91.2 | 92.3 | $10.09 |
| 4 | Datalab balanced (Datalab) | closed | — | 92.3 | [91.7, 92.8] | 3–4 | 92.3 | 93.5 | 91.0 | 92.3 | $3.00 |
| 5 | Datalab fast (Datalab) | closed | — | 91.7 | [91.2, 92.3] | 5 | 91.5 | 93.6 | 89.5 | 92.2 | $1.00 |
| 6 | Gemini 4 Hydrogen | closed | — | 89.8 | [88.8, 90.7] | 6 | 88.0 | 88.9 | 87.2 | 93.2 | $73.18 |
| 7 | Gemini 3.8 Flash * | closed | — | 87.6 | [86.6, 88.5] | 7–9 | 89.2 | 90.4 | 88.1 | 84.2 | $55.32 |
| 8 | Claude Opus 5.5 * | closed | — | 87.5 | [86.8, 88.3] | 7–9 | 93.4 | 94.0 | 92.8 | 75.8 | $53.69 |
| 9 | LlamaParse (Agentic Plus) | closed | — | 86.9 | [86.2, 87.6] | 8–11 | 88.3 | 88.1 | 88.5 | 84.0 | $31.25 |
| 10 | Claude Sonnet 5.5 * | closed | — | 86.4 | [85.7, 87.1] | 9–12 | 92.1 | 93.3 | 91.0 | 74.8 | $58.82 |
| 11 | GPT-6.2 Sol | closed | — | 86.2 | [85.4, 87.1] | 9–12 | 91.1 | 90.9 | 91.4 | 76.4 | $18.43 |
| 12 | chandra-ocr-2 (Datalab) | open | 4.5B | 85.7 | [84.9, 86.3] | 11–12 | 83.1 | 84.2 | 82.0 | 90.8 | — |
| 13 | Gemini 4 Neon | closed | — | 83.3 | [81.9, 84.7] | 13–17 | 81.6 | 85.4 | 77.9 | 86.7 | $196.38 |
| 14 | dots.mocr | open | 3.0B | 83.3 | [82.4, 84.2] | 13–16 | 82.7 | 82.8 | 82.6 | 84.5 | — |
| 15 | PaddleOCR-VL-1.8 | open | 0.96B | 83.2 | [82.3, 84.1] | 13–16 | 79.6 | 79.8 | 79.4 | 90.3 | — |
| 16 | Surya OCR 2.5 (Datalab) | open | 0.69B | 82.5 | [81.6, 83.4] | 14–18 | 79.4 | 83.5 | 75.4 | 88.6 | — |
| 17 | Claude Haiku 5.5 | closed | — | 82.0 | [81.2, 82.9] | 16–20 | 86.6 | 88.9 | 84.3 | 72.9 | $3.11 |
| 18 | OCRia-1 (+ vendor grounding, Docling Heron) | open | 5.2B | 82.0 | [81.1, 82.9] | 16–20 | 78.8 | 79.4 | 78.2 | 88.3 | — |
| 19 | MinerU2.5-Pro | open | 1.2B | 81.8 | [80.8, 82.7] | 16–21 | 78.0 | 76.2 | 79.8 | 89.3 | — |
| 20 | Infinity-Parser2-Pro | open | 35.1B MoE | 81.5 | [80.5, 82.5] | 18–21 | 79.1 | 80.2 | 78.0 | 86.1 | — |
| 21 | GPT-6 Luna | closed | — | 81.0 | [80.1, 82.0] | 19–23 | 80.1 | 78.7 | 81.5 | 82.9 | $2.87 |
| 22 | Extend (performance engine 2.1, agentic) | closed | — | 80.6 | [79.9, 81.4] | 21–24 | 83.7 | 78.0 | 89.4 | 74.4 | $27.00 |
| 23 | Mistral OCR 4.1 | closed | — | 80.3 | [79.3, 81.4] | 21–24 | 80.1 | 80.2 | 80.0 | 80.7 | $4.00 |
| 24 | Surya OCR 2 (Datalab) | open | 0.67B | 79.8 | [78.9, 80.7] | 22–25 | 76.9 | 81.6 | 72.1 | 85.8 | — |
| 25 | MiniCPM-OCR-1.0 | open | 1.3B | 79.0 | [78.0, 80.0] | 24–26 | 75.0 | 73.4 | 76.5 | 87.0 | — |
| 26 | Reducto (R-1, agentic) | closed | — | 78.8 | [77.8, 79.7] | 25–26 | 82.6 | 83.6 | 81.5 | 71.1 | $10.00 |
| 27 | OvisOCR3 | open | 0.85B | 77.6 | [76.4, 78.9] | 27–29 | 74.7 | 75.3 | 74.1 | 83.5 | — |
| 28 | PaddleOCR-VL-1.6 | open | 0.96B | 77.4 | [76.4, 78.4] | 27–29 | 72.2 | 72.1 | 72.4 | 87.8 | — |
| 29 | Azure Document Intelligence (prebuilt-layout) | closed | — | 77.4 | [76.4, 78.3] | 27–29 | 78.9 | 79.3 | 78.5 | 74.4 | $5.00 |
| 30 | LightOnOCR-3-4B | open | 4.5B | 76.2 | [75.0, 77.4] | 30–31 | 74.7 | 81.1 | 68.4 | 79.1 | — |
| 31 | OXR-1.0 | open | 1.4B | 75.6 | [74.5, 76.7] | 30–33 | 72.3 | 71.2 | 73.5 | 82.1 | — |
| 32 | GPT-6.1 Terra | closed | — | 75.0 | [74.1, 75.9] | 31–33 | 87.5 | 86.5 | 88.5 | 50.0 | $19.78 |
| 33 | LightOnOCR-3-0.8B | open | 0.85B | 75.0 | [73.8, 76.2] | 31–33 | 73.7 | 78.5 | 68.8 | 77.6 | — |
| 34 | Datalab lite (Datalab) | closed | — | 73.1 | [72.1, 74.1] | 34–35 | 76.6 | 76.8 | 76.3 | 66.2 | $0.37 |
| 35 | Infinity-Parser2-Flash | open | 2.2B | 72.5 | [71.3, 73.7] | 34–35 | 68.4 | 74.6 | 62.2 | 80.6 | — |
| 36 | GLM-OCR | open | 1.3B | 71.2 | [69.9, 72.5] | 36–39 | 65.6 | 66.9 | 64.3 | 82.5 | — |
| 37 | Unlimited-OCR 2 | open | 3.3B | 71.2 | [70.0, 72.4] | 36–39 | 68.3 | 68.0 | 68.5 | 77.1 | — |
| 38 | Granite-Docling | open | 2.7B | 70.8 | [69.8, 71.9] | 36–39 | 67.5 | 66.6 | 68.5 | 77.5 | — |
| 39 | Nemotron 3.5 Parse | open | 0.63B | 70.6 | [69.1, 72.1] | 36–39 | 67.7 | 65.8 | 69.6 | 76.5 | — |
| 40 | Unlimited-OCR | open | 3.3B | 68.6 | [67.3, 69.8] | 40–43 | 65.9 | 66.3 | 65.5 | 74.1 | — |
| 41 | MonkeyOCR | open | 4.1B | 68.3 | [67.2, 69.4] | 40–43 | 65.8 | 66.3 | 65.2 | 73.5 | — |
| 42 | Indra OCR (Datalab) | open | ~17M | 68.3 | [67.4, 69.3] | 40–43 | 69.2 | 74.2 | 64.3 | 66.5 | — |
| 43 | LiteParse (OCRia-nano-1.5) | open | 32M | 68.1 | [67.2, 69.0] | 40–43 | 70.3 | 73.2 | 67.4 | 63.8 | — |
| 44 | Docling (formula) | open | — | 66.3 | [65.2, 67.4] | 44 | 57.4 | 60.0 | 54.8 | 84.1 | — |
| 45 | Docling | open | — | 65.8 | [64.6, 66.9] | 45 | 56.6 | 58.5 | 54.8 | 84.1 | — |
| 46 | HunyuanOCR-1.5 | open | 1.0B | 64.4 | [63.1, 65.6] | 46 | 59.6 | 63.9 | 55.3 | 73.9 | — |
| 47 | DeepSeek-OCR-2 | open | 3.4B | 62.3 | [61.1, 63.5] | 47 | 58.2 | 57.0 | 59.4 | 70.3 | — |
| 48 | LiteParse (ocria-nano) | open | — | 59.8 | [58.7, 60.8] | 48 | 59.5 | 61.5 | 57.6 | 60.3 | — |
| 49 | PyMuPDF4LLM (OCR) | open | — | 47.8 | [46.5, 49.1] | 49–50 | 39.5 | 43.7 | 35.3 | 64.3 | — |
| 50 | PP-StructureV3 | open | — | 47.5 | [46.4, 48.5] | 49–50 | 44.2 | 45.0 | 43.5 | 53.9 | — |
| 51 | PyMuPDF4LLM | open | — | 40.5 | [39.2, 41.9] | 51 | 35.1 | 34.3 | 35.8 | 51.4 | — |
| 52 | LiteParse (Tesseract) | open | — | 36.6 | [35.7, 37.6] | 52 | 34.6 | 49.6 | 19.5 | 40.7 | — |
| 53 | LiteParse | open | — | 30.8 | [29.8, 31.7] | 53 | 29.2 | 38.4 | 20.0 | 33.9 | — |
| 54 | OpenDataLoader | open | — | 26.6 | [25.8, 27.5] | 54 | 24.1 | 34.8 | 13.3 | 31.7 | — |

### No layout output (no headline)

These systems return text and tables but no layout blocks, so they have no headline. Their text and table scores are
comparable with the rows above.

| parser | weights | parameters | text + tables | text | tables |
| --- | --- | ---: | ---: | ---: | ---: |
| OCRia-1 | open | 5.2B | 78.9 | 79.4 | 78.3 |
| OvisOCR2 | open | 0.85B | 70.2 | 71.3 | 69.2 |
| Nanonets-OCR2-3B | open | 3.8B | 64.8 | 69.0 | 60.6 |
| OvisOCR | open | 1.4B | 67.3 | 68.4 | 66.2 |
| Xiaomi-OCR-0 | open | 0.87B | 69.1 | 64.4 | 73.7 |
| olmOCR-2 | open | 8.3B | 60.7 | 63.5 | 58.0 |
| pdf-inspector (OCR) | open | — | 40.3 | 58.5 | 22.2 |
| pdf-inspector (OCR, forced) | open | — | 39.0 | 56.2 | 21.7 |
| Tesseract | open | — | 28.5 | 46.7 | 10.2 |
| pdftext | open | — | 23.6 | 36.9 | 10.2 |
| pdftotext | open | — | 23.2 | 36.2 | 10.2 |
| pdf-inspector | open | — | 28.2 | 34.3 | 22.2 |
| MarkItDown | open | — | 19.4 | 24.5 | 14.3 |

## Uncertainty and tiers

- **Intervals and pairwise tests:** document-cluster bootstrap (2,000 draws for 95% confidence intervals; 200,000
  fresh draws for pairwise p-values), Holm-corrected across all 1,431 pairs of the 54 headline systems at
  family-wise 5%.
- **Resolved gaps:** 13 of 53 adjacent gaps are resolved after Holm correction (20 of 53 unadjusted). Across all
  1,431 pairs, 1,323 are resolved after Holm correction (1,372 unadjusted).
- **Noise floor:** the largest unresolved adjacent gap is 1.84 points and the smallest resolved adjacent gap is
  0.52 points (after Holm correction). 95% headline intervals range from ±0.5 to ±1.5 points.
- **Format-only invariance:** ten format-only rewrites move the headline by 0.01 points on average and by at most
  0.04 (two-system mean per rewrite on a 399-page sample; largest single-system move 0.06).
- **v1.0 to v1.1 comparison:** across the 31 systems with a headline in both releases, Kendall tau is 0.828; the
  mean headline change is −5.77 points (mean absolute change 5.77, max 13.17).

## Run settings and notes per row

### Starred rows

Gemini 3.8 Flash, Claude Opus 5.5 and Claude Sonnet 5.5 (\*) were among the models used to help build or verify
tests. Of the <!-- count:family.text -->37,963<!-- /count --> text tests, <!-- count:text_derivation.model -->18,651<!-- /count --> (<!-- count:share.model_of_text -->49%<!-- /count -->) have a model-derived answer (derivation `model_panel`, <!-- count:text_derivation.model_panel -->18,253<!-- /count -->, or `model_review`, <!-- count:text_derivation.model_review -->398<!-- /count -->); the public data does not record which model
worked on which test. Across all families, <!-- count:derivation.model_panel -->21,565<!-- /count --> tests have derivation `model_panel` (see
[building-tests.md](contributors/building-tests.md#arg-content-and-derivation-from-the-source)). This may favor the
starred models.

### Settings

Settings for each provider, commercial and open, are in [providers.md](providers.md). Updated open-tool rows on this board use OpenDataLoader PDF 2.7.0 (`OpenDataLoader`), PyMuPDF4LLM 2.3 (`PyMuPDF4LLM` and `PyMuPDF4LLM (OCR)`), and LiteParse 2.26.0 with OCRia-nano 1.5.2 (`LiteParse (OCRia-nano-1.5)`).

### Run dates of hosted systems

Hosted systems change without notice, so each row describes the system as it was on its run date (UTC).
Open models are pinned by their weights revision instead, in [providers.md](providers.md).

| system | run date |
| --- | --- |
| Datalab accurate, Datalab balanced | Dec 22, 2026 |
| Datalab lite | Dec 21, 2026 |
| Datalab fast | Dec 7, 2026 |
| LlamaParse (Agentic Plus), Extend (performance engine 2.1, agentic), Reducto (R-1, agentic), Mistral OCR 4.1, Azure Document Intelligence (prebuilt-layout) | Dec 8, 2026 |
| Gemini 4 Hydrogen, Gemini 4 Neon | Dec 7, 2026 |
| Gemini 4 Argon, Gemini 4 Carbon, Gemini 3.8 Flash, Claude Opus 5.5, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6 Luna, GPT-6.1 Terra | pages completed Dec 10, 2026 |
| GPT-6.2 Sol | pages completed Dec 7, 2026 |

A vendor that releases a new model or version can ask for a rerun: see [Correct a row](#correct-a-row).

## Headline without the synthetic suite

One suite, `synth_exact`, is synthetic: rendered pages whose text invites a reader to "correct" it (realistic misspellings,
odd-case codes, archaic spellings, confusable glyphs), so the gold is exact by construction. It holds
6,697 tests (12% of all tests) on 186 pages, and it separates systems by behavior: almost every system scores well below its own average on it
(frontier LLMs by 17 to 37 points, open OCR models by 13 to 35, most parsing APIs by 15 to 24), while Datalab's hosted modes
score slightly above theirs. The table gives each headline with and without it, so you can see how much a system's rank
depends on this one behavior.

| rank | parser | headline | without `synth_exact` | change | rank without |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Gemini 4 Argon | 92.9 | 94.8 | +1.9 | 2 |
| 2 | Gemini 4 Carbon | 92.8 | 94.8 | +2.0 | 1 |
| 3 | Datalab accurate | 92.5 | 92.0 | -0.5 | 5 |
| 4 | Datalab balanced | 92.3 | 91.7 | -0.5 | 6 |
| 5 | Datalab fast | 91.7 | 91.5 | -0.3 | 7 |
| 6 | Gemini 4 Hydrogen | 89.8 | 93.1 | +3.3 | 3 |
| 7 | Gemini 3.8 Flash | 87.6 | 92.2 | +4.6 | 4 |
| 8 | Claude Opus 5.5 | 87.5 | 90.5 | +3.0 | 8 |
| 9 | LlamaParse (Agentic Plus) | 86.9 | 88.6 | +1.7 | 11 |
| 10 | Claude Sonnet 5.5 | 86.4 | 88.1 | +1.7 | 12 |
| 11 | GPT-6.2 Sol | 86.2 | 90.2 | +4.0 | 9 |
| 12 | chandra-ocr-2 | 85.7 | 87.9 | +2.2 | 13 |
| 13 | Gemini 4 Neon | 83.3 | 89.4 | +6.1 | 10 |
| 14 | dots.mocr | 83.3 | 85.7 | +2.4 | 16 |
| 15 | PaddleOCR-VL-1.8 | 83.2 | 85.2 | +2.0 | 18 |
| 16 | Surya OCR 2.5 | 82.5 | 84.5 | +2.0 | 21 |
| 17 | Claude Haiku 5.5 | 82.0 | 84.0 | +1.9 | 22 |
| 18 | OCRia-1 (+ vendor grounding, Docling Heron) | 82.0 | 84.9 | +2.9 | 20 |
| 19 | MinerU2.5-Pro | 81.8 | 85.1 | +3.4 | 19 |
| 20 | Infinity-Parser2-Pro | 81.5 | 85.2 | +3.8 | 17 |
| 21 | GPT-6 Luna | 81.0 | 85.8 | +4.8 | 14 |
| 22 | Extend (performance engine 2.1, agentic) | 80.6 | 83.7 | +3.1 | 25 |
| 23 | Mistral OCR 4.1 | 80.3 | 85.8 | +5.5 | 15 |
| 24 | Surya OCR 2 | 79.8 | 82.3 | +2.4 | 27 |
| 25 | MiniCPM-OCR-1.0 | 79.0 | 83.0 | +4.0 | 26 |
| 26 | Reducto (R-1, agentic) | 78.8 | 83.7 | +4.9 | 24 |
| 27 | OvisOCR3 | 77.6 | 83.9 | +6.3 | 23 |
| 28 | PaddleOCR-VL-1.6 | 77.4 | 80.6 | +3.2 | 31 |
| 29 | Azure Document Intelligence (prebuilt-layout) | 77.4 | 81.1 | +3.7 | 29 |
| 30 | LightOnOCR-3-4B | 76.2 | 81.9 | +5.8 | 28 |
| 31 | OXR-1.0 | 75.6 | 80.5 | +5.0 | 32 |
| 32 | GPT-6.1 Terra | 75.0 | 80.0 | +5.0 | 33 |
| 33 | LightOnOCR-3-0.8B | 75.0 | 81.0 | +6.0 | 30 |
| 34 | Datalab lite | 73.1 | 75.9 | +2.8 | 37 |
| 35 | Infinity-Parser2-Flash | 72.5 | 77.4 | +4.9 | 36 |
| 36 | GLM-OCR | 71.2 | 77.4 | +6.2 | 35 |
| 37 | Unlimited-OCR 2 | 71.2 | 75.3 | +4.1 | 38 |
| 38 | Granite-Docling | 70.8 | 75.1 | +4.3 | 39 |
| 39 | Nemotron 3.5 Parse | 70.6 | 78.1 | +7.5 | 34 |
| 40 | Unlimited-OCR | 68.6 | 73.9 | +5.3 | 40 |
| 41 | MonkeyOCR | 68.3 | 73.8 | +5.5 | 41 |
| 42 | Indra OCR | 68.3 | 70.9 | +2.6 | 42 |
| 43 | LiteParse (OCRia-nano-1.5) | 68.1 | 70.9 | +2.8 | 43 |
| 44 | Docling (formula) | 66.3 | 69.5 | +3.2 | 44 |
| 45 | Docling | 65.8 | 68.9 | +3.2 | 46 |
| 46 | HunyuanOCR-1.5 | 64.4 | 69.0 | +4.6 | 45 |
| 47 | DeepSeek-OCR-2 | 62.3 | 67.7 | +5.4 | 47 |
| 48 | LiteParse (ocria-nano) | 59.8 | 64.2 | +4.5 | 48 |
| 49 | PyMuPDF4LLM (OCR) | 47.8 | 53.2 | +5.4 | 49 |
| 50 | PP-StructureV3 | 47.5 | 51.4 | +4.0 | 50 |
| 51 | PyMuPDF4LLM | 40.5 | 45.1 | +4.5 | 51 |
| 52 | LiteParse (Tesseract) | 36.6 | 39.9 | +3.3 | 52 |
| 53 | LiteParse | 30.8 | 33.9 | +3.1 | 53 |
| 54 | OpenDataLoader | 26.6 | 29.7 | +3.1 | 54 |

## Price per 1,000 pages

The price is the list price in US dollars for one pass over 1,000 pages. Open models run on your own hardware, so
they have no price here. A `≈` marks an estimate, not a billed amount. A dash means not recorded here.

![Headline against price per 1,000 pages](assets/cost.svg)

Recorded cost per 1,000 pages (billed usage or list price) across the 20 closed systems on v1.1. Hollow points mark the starred rows.

## Hard slices

Each cell is the pass rate over every test carrying that tag, leaving out layout tests, so a parser with no layout
output isn't penalized here. A test with several tags counts in each slice, so the slices overlap. The tags are the
ones in the dataset (`tags`); the language check reads an ISO 639-3 code, so `eng` is English and any other code is
_not English_. The script tags (`Latn`, `Grek`, ...) aren't languages and don't count. Tests on a page the system
refused or failed to answer count as failed.

The slices use omni-parse-bench 1.14.0 and the same runs and v1.1 dataset as the tables above. Rows follow the
headline order above.

| parser | handwriting | math | table | form | multi-column | tiny text | rotated | degraded | not English |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemini 4 Argon | 92.3 | 95.3 | 92.4 | 96.1 | 78.5 | 68.5 | 95.9 | 76.2 | 79.9 |
| Gemini 4 Carbon | 92.7 | 95.6 | 92.8 | 96.3 | 78.6 | 68.8 | 96.1 | 76.4 | 79.9 |
| Datalab accurate (Datalab) | 90.2 | 91.1 | 92.8 | 92.5 | 94.0 | 94.0 | 95.3 | 93.2 | 91.9 |
| Datalab balanced (Datalab) | 86.3 | 91.2 | 92.7 | 92.4 | 93.4 | 93.8 | 94.7 | 92.7 | 91.5 |
| Datalab fast (Datalab) | 86.4 | 90.4 | 91.5 | 93.4 | 93.1 | 93.4 | 92.0 | 92.5 | 91.3 |
| Gemini 4 Hydrogen | 86.0 | 95.1 | 89.4 | 95.4 | 70.3 | 58.9 | 91.7 | 68.8 | 73.7 |
| Gemini 3.8 Flash * | 92.9 | 94.0 | 90.8 | 95.3 | 74.3 | 61.1 | 94.6 | 71.4 | 76.5 |
| Claude Opus 5.5 * | 93.0 | 96.2 | 94.2 | 96.1 | 87.4 | 81.8 | 94.8 | 84.7 | 86.6 |
| LlamaParse (Agentic Plus) | 79.3 | 85.5 | 90.3 | 86.8 | 80.4 | 75.7 | 92.0 | 79.0 | 80.3 |
| Claude Sonnet 5.5 * | 91.6 | 94.9 | 92.9 | 95.9 | 84.5 | 78.5 | 95.3 | 82.6 | 84.5 |
| GPT-6.2 Sol | 92.4 | 95.5 | 93.0 | 94.4 | 76.4 | 65.5 | 95.1 | 73.8 | 78.3 |
| chandra-ocr-2 (Datalab) | 80.7 | 88.7 | 84.6 | 87.4 | 71.3 | 62.4 | 78.5 | 70.1 | 70.5 |
| Gemini 4 Neon | 83.5 | 95.3 | 81.8 | 94.7 | 59.9 | 44.5 | 89.4 | 58.9 | 65.6 |
| dots.mocr | 67.9 | 87.8 | 84.8 | 77.4 | 71.8 | 62.9 | 79.9 | 67.7 | 72.1 |
| PaddleOCR-VL-1.8 | 73.1 | 75.1 | 82.1 | 72.9 | 71.2 | 63.8 | 84.4 | 68.3 | 66.5 |
| Surya OCR 2.5 (Datalab) | 70.0 | 87.2 | 79.5 | 85.4 | 71.3 | 64.8 | 70.6 | 69.6 | 70.9 |
| Claude Haiku 5.5 | 83.0 | 92.1 | 87.4 | 91.6 | 76.3 | 68.2 | 86.9 | 74.5 | 76.4 |
| OCRia-1 (+ vendor grounding, Docling Heron) | 75.6 | 87.7 | 81.8 | 81.4 | 60.3 | 45.2 | 72.1 | 57.1 | 56.9 |
| MinerU2.5-Pro | 53.0 | 86.9 | 81.1 | 68.8 | 61.2 | 50.7 | 70.1 | 55.9 | 57.0 |
| Infinity-Parser2-Pro | 80.4 | 89.4 | 81.4 | 76.5 | 63.9 | 48.3 | 67.8 | 59.4 | 59.8 |
| GPT-6 Luna | 73.8 | 83.1 | 83.8 | 86.9 | 54.8 | 37.4 | 76.6 | 50.7 | 54.8 |
| Extend (performance engine 2.1, agentic) | 83.5 | 41.8 | 90.8 | 90.4 | 72.3 | 67.7 | 89.4 | 72.5 | 69.7 |
| Mistral OCR 4.1 | 76.3 | 87.5 | 83.0 | 84.0 | 56.3 | 41.5 | 84.7 | 55.4 | 61.8 |
| Surya OCR 2 (Datalab) | 65.3 | 86.1 | 76.2 | 78.7 | 69.3 | 64.7 | 61.1 | 69.4 | 70.8 |
| MiniCPM-OCR-1.0 | 56.5 | 84.5 | 79.1 | 70.8 | 53.9 | 40.1 | 68.1 | 50.0 | 48.9 |
| Reducto (R-1, agentic) | 84.3 | 91.2 | 85.2 | 90.6 | 63.8 | 48.2 | 85.7 | 60.8 | 61.7 |
| OvisOCR3 | 62.1 | 88.0 | 78.6 | 80.6 | 50.7 | 33.6 | 75.7 | 46.8 | 48.1 |
| PaddleOCR-VL-1.6 | 53.4 | 77.6 | 74.9 | 65.1 | 56.6 | 46.7 | 69.9 | 53.6 | 52.8 |
| Azure Document Intelligence (prebuilt-layout) | 60.8 | 76.6 | 82.0 | 86.5 | 67.6 | 62.8 | 85.9 | 65.0 | 63.7 |
| LightOnOCR-3-4B | 80.2 | 89.1 | 74.7 | 86.5 | 62.1 | 48.8 | 76.2 | 60.9 | 58.5 |
| OXR-1.0 | 66.5 | 88.7 | 74.9 | 62.9 | 52.6 | 34.6 | 57.4 | 48.5 | 44.8 |
| GPT-6.1 Terra | 91.1 | 92.6 | 90.5 | 93.8 | 64.3 | 47.2 | 92.1 | 61.4 | 66.8 |
| LightOnOCR-3-0.8B | 72.2 | 88.4 | 75.0 | 83.3 | 58.4 | 43.9 | 76.4 | 55.7 | 53.2 |
| Datalab lite (Datalab) | 56.6 | 73.8 | 79.1 | 64.8 | 67.0 | 64.9 | 79.9 | 64.0 | 65.9 |
| Infinity-Parser2-Flash | 72.9 | 88.0 | 67.7 | 73.8 | 53.6 | 36.7 | 53.1 | 50.4 | 49.4 |
| GLM-OCR | 56.1 | 85.1 | 67.3 | 59.3 | 44.1 | 26.7 | 62.2 | 40.0 | 40.3 |
| Unlimited-OCR 2 | 48.8 | 74.1 | 70.7 | 63.6 | 49.6 | 38.3 | 40.4 | 48.5 | 49.7 |
| Granite-Docling | 55.4 | 73.4 | 70.9 | 64.5 | 47.4 | 33.0 | 59.9 | 43.4 | 46.3 |
| Nemotron 3.5 Parse | 54.2 | 69.3 | 71.5 | 67.8 | 42.2 | 23.9 | 64.2 | 38.9 | 43.2 |
| Unlimited-OCR | 45.4 | 83.7 | 66.4 | 59.6 | 45.6 | 31.9 | 20.8 | 43.2 | 44.6 |
| MonkeyOCR | 57.1 | 83.8 | 68.0 | 62.0 | 42.8 | 23.6 | 55.7 | 36.2 | 36.5 |
| Indra OCR (Datalab) | 44.0 | 62.1 | 70.3 | 59.3 | 63.7 | 62.7 | 73.1 | 60.3 | 64.1 |
| LiteParse (OCRia-nano-1.5) | 43.3 | 60.9 | 72.8 | 63.8 | 62.1 | 61.1 | 75.6 | 58.7 | 61.8 |
| Docling (formula) | 36.7 | 32.0 | 61.6 | 54.7 | 40.8 | 29.7 | 50.5 | 35.6 | 41.6 |
| Docling | 36.7 | 20.2 | 61.6 | 54.7 | 40.3 | 29.7 | 50.5 | 35.3 | 41.3 |
| HunyuanOCR-1.5 | 52.6 | 67.2 | 60.3 | 58.3 | 42.8 | 28.1 | 56.5 | 41.1 | 44.5 |
| DeepSeek-OCR-2 | 39.6 | 73.1 | 58.2 | 52.5 | 36.4 | 20.9 | 15.8 | 33.1 | 38.1 |
| LiteParse (ocria-nano) | 31.5 | 52.7 | 62.8 | 56.8 | 41.0 | 34.0 | 61.4 | 35.9 | 41.2 |
| PyMuPDF4LLM (OCR) | 15.8 | 18.5 | 41.5 | 30.8 | 20.8 | 12.4 | 26.4 | 14.4 | 20.7 |
| PP-StructureV3 | 19.7 | 67.2 | 47.0 | 31.2 | 28.1 | 16.0 | 47.3 | 21.5 | 23.9 |
| PyMuPDF4LLM | 4.4 | 15.0 | 37.7 | 12.0 | 18.3 | 9.1 | 26.3 | 9.3 | 12.8 |
| LiteParse (Tesseract) | 16.8 | 49.2 | 31.9 | 33.1 | 23.2 | 18.0 | 33.4 | 17.8 | 24.0 |
| LiteParse | 4.4 | 46.9 | 26.6 | 12.1 | 16.4 | 9.9 | 31.5 | 9.2 | 13.1 |
| OpenDataLoader | 4.4 | 14.3 | 21.2 | 12.6 | 14.3 | 10.1 | 23.4 | 9.3 | 12.6 |

## Correct a row

Vendors and authors: open an issue to correct your system's settings or price, or to request a rerun, for example on a new model or version. The rerun uses the same scorer, dataset and protocol, and the row then shows its new run date. See
[CONTRIBUTING.md](../CONTRIBUTING.md).
