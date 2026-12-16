# Leaderboard details

The README shows one comparable table. This page holds the rest: every column, the per-slice scores, the price
chart, and the notes on how each row was run. Scores are percentages on all <!-- count:pages -->2,937<!-- /count --> pages. A page the system failed
or refused counts with all its tests failed. Differences under about one point are not meaningful.

Datalab builds this benchmark and has systems on it. Rows for Datalab's systems are marked **(Datalab)**. Every
test, run and verdict is public, so you can check any row.

- [All rows](#all-rows)
- [Run settings and notes per row](#run-settings-and-notes-per-row)
- [Headline versus latency](#headline-versus-latency)
- [Price per 1,000 pages](#price-per-1000-pages)
- [Hard slices](#hard-slices)
- [Correct a row](#correct-a-row)

## All rows

Scores use omni-parse-bench 1.10.6 ([release notes](release-notes/v1.10.6.md)), dataset revision c7afc687911f, the same as the
README. Rows marked § are not regraded yet and are listed apart. Most rows are saved predictions regraded with no new calls
([run notes](release-notes/v1.8.0.md)). Fresh runs: Gemini 4, Indra OCR, OCRia-1, Docling, PP-StructureV3, the layout of
Gemini 3.8 Flash and GPT-5.6 Sol, and the open rows run locally (pdftotext, pdftext, MarkItDown, pdf-inspector, PyMuPDF4LLM, OpenDataLoader, LiteParse). Rows marked \* are
described in [Starred rows](#starred-rows). Refused pages are the unique pages where the provider refused a required output (a content filter or a
recitation block), counted for systems called through an LLM API only; a dash means not measured, not zero. Parameters are the weights' total; 5.17B for OCRia-1 excludes the Docling Heron layout
detector, and 35.1B for Infinity-Parser2-Pro is a mixture of experts.

| parser | weights | parameters | headline | text | tables | layout | USD / 1,000 pages | refused pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemini 4 Argon † | closed | — | 95.5 | 93.1 | 96.9 | 96.4 | $49.91 ‡ | 8 |
| Gemini 4 Carbon † | closed | — | 95.3 | 93.6 | 97.0 | 95.2 | $58.66 ‡ | 5 |
| Datalab accurate (Datalab) | closed | — | 94.4 | 91.8 | 95.4 | 96.0 | $7.50 | — |
| Datalab balanced (Datalab) | closed | — | 93.4 | 90.0 | 94.1 | 96.1 | $3.00 | — |
| Gemini 3.8 Flash * | closed | — | 92.2 | 90.9 | 95.2 | 90.3 | ≈$37.08 | 8 |
| LlamaParse | closed | — | 90.5 | 88.6 | 92.8 | 90.0 | ≈$31.25 | — |
| Reducto | closed | — | 90.2 | 84.8 | 90.2 | 95.8 | $10.00 | — |
| chandra-ocr-2 (Datalab) | open | 4.5B | 90.0 | 86.7 | 88.0 | 95.4 | — | — |
| Mistral OCR | closed | — | 89.2 | 82.6 | 91.3 | 93.8 | $4.00 | — |
| Claude Sonnet 5.5 * | closed | — | 88.4 | 92.6 | 95.1 | 77.5 | ≈$34.30 | 7 |
| dots.mocr | open | 3.0B | 87.8 | 82.5 | 88.4 | 92.5 | — | — |
| GPT-5.6 Sol | closed | — | 87.7 | 85.3 | 91.9 | 85.9 | ≈$94.49 | 17 |
| Infinity-Parser2-Pro | open | 35.1B | 87.2 | 83.1 | 85.1 | 93.5 | — | — |
| MinerU2.5-Pro | open | 1.2B | 86.1 | 74.9 | 91.6 | 91.7 | — | — |
| Surya OCR 2.5 (Datalab) | open | 0.69B | 86.0 | 83.7 | 78.4 | 95.8 | — | — |
| OXR-1.0 | open | 1.4B | 84.8 | 75.3 | 87.7 | 91.4 | — | — |
| OvisOCR3 | open | 0.85B | 84.1 | 77.0 | 84.7 | 90.6 | — | — |
| Surya OCR 2 (Datalab) | open | 0.67B | 83.2 | 80.7 | 74.6 | 94.3 | — | — |
| MiniCPM-OCR-1.0 | open | 1.3B | 83.0 | 72.4 | 89.0 | 87.6 | — | — |
| Extend | closed | — | 83.0 | 63.1 | 92.5 | 93.4 | ≈$33.75 | — |
| Azure | closed | — | 82.8 | 73.7 | 81.9 | 92.8 | $5.00 | — |
| LightOnOCR-3-4B | open | 4.5B | 82.8 | 83.6 | 70.8 | 94.0 | — | — |
| LightOnOCR-3-0.8B | open | 0.85B | 81.6 | 80.7 | 72.2 | 91.7 | — | — |
| PaddleOCR-VL-1.6 | open | 0.96B | 80.8 | 67.8 | 83.8 | 90.7 | — | — |
| Unlimited-OCR 2 | open | 3.3B | 80.6 | 70.6 | 79.7 | 91.6 | — | — |
| GLM-OCR | open | 1.3B | 80.1 | 69.4 | 81.6 | 89.3 | — | — |
| MonkeyOCR | open | 3B | 79.2 | 68.8 | 79.1 | 89.8 | — | — |
| Nemotron 3.5 Parse | open | 0.63B | 79.0 | 70.0 | 76.9 | 90.0 | — | — |
| Infinity-Parser2-Flash | open | 2.2B | 78.7 | 78.2 | 67.6 | 90.4 | — | — |
| Unlimited-OCR | open | 3.3B | 78.4 | 68.6 | 75.6 | 91.1 | — | — |
| Indra OCR (Datalab) | open | 0.017B | 78.2 | 66.5 | 75.5 | 92.6 | — | — |
| DeepSeek-OCR-2 | open | 3.4B | 75.1 | 63.7 | 70.1 | 91.4 | — | — |
| LiteParse (ocria-nano) | open | — | 73.7 | 56.7 | 73.6 | 90.9 | — | — |
| HunyuanOCR-1.5 | open | 1.0B | 69.2 | 61.6 | 64.6 | 81.4 | — | — |
| Docling (formula) | open | 0.4B | 65.8 | 43.0 | 63.8 | 90.6 | — | — |
| Docling | open | 0.1B | 63.3 | 35.6 | 63.8 | 90.6 | — | — |
| PP-StructureV3 | open | — | 57.7 | 51.4 | 48.6 | 73.2 | — | — |
| PyMuPDF4LLM (OCR) | open | — | 50.4 | 24.3 | 41.1 | 86.0 | — | — |
| LiteParse (Tesseract) | open | — | 41.8 | 42.3 | 14.4 | 68.8 | — | — |
| PyMuPDF4LLM | open | — | 40.6 | 16.9 | 40.9 | 64.0 | — | — |
| LiteParse | open | — | 34.6 | 36.8 | 14.3 | 52.8 | — | — |
| OpenDataLoader | open | — | 23.3 | 17.1 | 5.4 | 47.4 | — | — |

### Pending regrade

These rows keep the scores they were published with: GPT-6.1 Sol and Claude Opus 5.5 were graded by omni-parse-bench
1.5.0 and OCRia-1 by 1.8.0, not 1.10.6. They are listed apart because the other rows are not graded the same way, and
they move into the main table when every row is regraded together.

| parser | weights | parameters | headline | text | tables | layout | USD / 1,000 pages | refused pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1 Sol § | closed | — | 91.5 | 89.8 | 95.6 | 89.1 | $30.95 | 17 |
| Claude Opus 5.5 * § | closed | — | 90.0 | 93.9 | 93.4 | 82.6 | $68.45 | 40 |
| OCRia-1 (+ vendor grounding, Docling Heron) § | open | 5.17B | 87.1 | 82.7 | 84.9 | 93.8 | — | — |

### No layout output (no headline)

These systems return text and tables but no layout blocks, so they have no headline. Their text and table scores are
comparable with the rows above.

| parser | weights | parameters | text | tables | refused pages |
| --- | --- | ---: | ---: | ---: | ---: |
| OvisOCR2 | open | 0.85B | 72.1 | 79.7 | — |
| Xiaomi-OCR-0 | open | 0.87B | 72.5 | 90.0 | — |
| OvisOCR | open | 1.4B | 70.8 | 77.9 | — |
| olmOCR-2 | open | 8.3B | 71.1 | 57.3 | — |
| Nanonets-OCR2-3B | open | 3.8B | 68.3 | 62.6 | — |
| pdf-inspector (OCR) | open | — | 39.2 | 17.7 | — |
| pdf-inspector | open | — | 19.8 | 16.9 | — |
| pdftext | open | — | 19.1 | 0.0 | — |
| pdftotext | open | — | 19.8 | 0.0 | — |
| Tesseract | open | — | 17.3 | 0.0 | — |
| MarkItDown | open | — | 14.7 | 13.5 | — |

## Run settings and notes per row

### Starred rows

Gemini 3.8 Flash, Claude Opus 5.5 and Claude Sonnet 5.5 (\*) were among the models used to help build or verify
tests. Of the <!-- count:family.text -->8,499<!-- /count --> text tests, <!-- count:text_derivation.model -->1,312<!-- /count --> (<!-- count:share.model_of_text -->15%<!-- /count -->) have a model-derived answer (derivation `model_panel`, <!-- count:text_derivation.model_panel -->1,210<!-- /count -->, or `model_review`, <!-- count:text_derivation.model_review -->102<!-- /count -->); the public data does not record which model
worked on which test. All <!-- count:family.layout -->2,403<!-- /count --> layout tests have derivation `model_panel` (see
[building-tests.md](contributors/building-tests.md#arg-content-and-derivation-from-the-source)). No table test is model-derived. This may favor the
starred models.

### Gemini 4

Gemini 4 Argon and Carbon (†) combine one full pass with one rerun of every page that pass failed, made with the
reader that accepts `bbox` (omni-parse-bench 1.6.0 and later). No other system got a rerun: its failed pages count as
failed. The first pass alone scores 85.0 (Argon) and 83.7 (Carbon). Carbon also has four pages that hit the output
token limit. The measurements are in [the Gemini 4 notes](gemini4-2026-11-10.md). A single retry policy for every
system is planned for the next regrade.

### Layout for two models

The layout scores of Gemini 3.8 Flash and GPT-5.6 Sol come from a separate run that asked each model for blocks.

### Settings

Settings and failures for every row, commercial and open, are in [providers.md](providers.md).

## Headline versus latency

![Headline against latency](assets/latency.svg)

Gemini 4, Opus 5.5 and GPT-6.1 Sol use the full-page recorded wall time: HTML plus layout when requested, including
failed pages and retries. The other points use the earlier median of successful, unretried HTML calls only. The two
definitions are not directly comparable, so read the chart as a rough guide.

## Price per 1,000 pages

The price is the list price in US dollars for one pass over 1,000 pages. Open models run on your own hardware, so
they have no price here. A `≈` marks an estimate, not a billed amount. Estimates have not all been re-checked, and their dates and
tiers are not recorded here.

- ‡ Gemini 4 Argon and Carbon: the reported cost of the run, including the full pass and every rerun, divided by
  2,937 pages. It is not a single-pass price, so these two are not comparable with the other rows.
- LlamaParse: as of 2026-11-26, the [pricing page](https://developers.llamaindex.ai/llamaparse/general/pricing)
  lists Agentic Plus at 25 credits per page, which is ≈$31.25 per 1,000 pages at the Pro rate ($1.25 per 1,000
  credits) or $37.50 at the pay-as-you-go rate ($1.50 per 1,000 credits). The row's score uses saved predictions
  from runs dated 2026-09-30 and 2026-10-06, with `tier=agentic_plus` and `version=latest`.

![Headline against price per 1,000 pages](assets/cost.svg)

Hollow points are the starred rows described above. Gemini 4's points use the ‡ cost.

## Hard slices

Each cell is the pass rate over every test carrying that tag, leaving out layout tests, so a parser with no layout
output isn't penalized here. A test with several tags counts in each slice, so the slices overlap. The tags are the
ones in the dataset (`tags`); the language check reads an ISO 639-3 code, so `eng` is English and any other code is
_not English_. The script tags (`Latn`, `Grek`, ...) aren't languages and don't count. Tests on a page the system
refused or failed to answer count as failed.

The slices use omni-parse-bench 1.10.6, dataset revision c7afc687911f, and the same runs as the tables above; Claude
Opus 5.5, GPT-6.1 Sol and OCRia-1 are not regraded yet and keep their published results. Rows follow the order of the tables above.

| parser | handwriting | math | table | form | multi-column | tiny text | rotated | degraded | not English |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemini 4 Argon † | 80.6 | 97.4 | 96.5 | 94.2 | 92.9 | 95.1 | 96.1 | 83.8 | 86.8 |
| Gemini 4 Carbon † | 80.8 | 97.3 | 96.7 | 94.2 | 92.8 | 95.7 | 96.5 | 82.7 | 87.6 |
| Datalab accurate (Datalab) | 77.9 | 94.8 | 95.5 | 93.4 | 91.6 | 94.1 | 94.5 | 80.9 | 85.4 |
| Datalab balanced (Datalab) | 70.7 | 94.5 | 94.1 | 90.3 | 90.1 | 92.5 | 85.8 | 77.3 | 79.2 |
| Gemini 3.8 Flash * | 77.9 | 96.2 | 94.8 | 90.3 | 91.0 | 93.1 | 92.4 | 81.6 | 83.0 |
| LlamaParse | 74.9 | 93.1 | 92.7 | 83.0 | 89.8 | 87.7 | 91.3 | 79.6 | 81.7 |
| Reducto | 64.8 | 94.8 | 89.9 | 87.5 | 85.2 | 89.3 | 78.9 | 75.0 | 58.7 |
| chandra-ocr-2 (Datalab) | 65.7 | 95.0 | 87.8 | 82.3 | 86.3 | 89.9 | 69.8 | 77.5 | 70.5 |
| Mistral OCR | 61.7 | 90.9 | 90.2 | 82.4 | 81.4 | 68.2 | 86.6 | 63.2 | 72.5 |
| Claude Sonnet 5.5 * | 75.8 | 97.4 | 95.0 | 93.0 | 91.1 | 95.9 | 91.9 | 82.7 | 84.2 |
| dots.mocr | 51.0 | 92.5 | 87.6 | 72.8 | 79.6 | 77.8 | 76.4 | 55.5 | 76.1 |
| GPT-5.6 Sol | 64.9 | 91.5 | 91.6 | 84.2 | 86.3 | 89.6 | 76.1 | 73.0 | 70.6 |
| Infinity-Parser2-Pro | 70.1 | 95.0 | 84.7 | 79.3 | 84.3 | 84.5 | 61.9 | 76.4 | 52.4 |
| MinerU2.5-Pro | 33.9 | 92.3 | 89.7 | 68.5 | 78.0 | 82.1 | 81.0 | 52.3 | 40.7 |
| Surya OCR 2.5 (Datalab) | 51.3 | 93.1 | 79.3 | 80.7 | 79.2 | 85.0 | 53.3 | 56.2 | 71.8 |
| OXR-1.0 | 59.1 | 96.8 | 85.6 | 62.9 | 78.8 | 65.0 | 54.7 | 66.4 | 27.8 |
| OvisOCR3 | 41.5 | 94.4 | 84.5 | 81.5 | 76.4 | 69.4 | 61.4 | 56.8 | 40.2 |
| Surya OCR 2 (Datalab) | 46.8 | 92.9 | 75.2 | 73.0 | 74.7 | 74.6 | 44.6 | 50.2 | 71.5 |
| MiniCPM-OCR-1.0 | 41.9 | 90.6 | 87.3 | 72.2 | 74.2 | 67.7 | 66.1 | 56.8 | 29.6 |
| Extend | 70.9 | 36.6 | 92.6 | 89.5 | 79.3 | 88.4 | 86.6 | 73.6 | 64.8 |
| Azure | 34.5 | 87.3 | 81.4 | 79.9 | 73.9 | 82.5 | 77.2 | 46.1 | 46.0 |
| LightOnOCR-3-4B | 65.5 | 95.1 | 72.7 | 84.9 | 80.0 | 86.2 | 60.1 | 75.9 | 50.9 |
| LightOnOCR-3-0.8B | 55.2 | 94.9 | 74.0 | 82.8 | 77.0 | 82.9 | 61.4 | 66.4 | 43.8 |
| PaddleOCR-VL-1.6 | 38.4 | 82.6 | 82.2 | 64.4 | 68.4 | 57.7 | 69.2 | 43.0 | 38.1 |
| Unlimited-OCR 2 | 33.1 | 88.6 | 78.3 | 63.9 | 68.9 | 56.9 | 34.0 | 47.7 | 42.5 |
| GLM-OCR | 40.3 | 90.9 | 80.2 | 63.3 | 73.0 | 64.4 | 59.1 | 53.9 | 25.4 |
| MonkeyOCR | 44.2 | 91.5 | 77.9 | 60.0 | 72.3 | 64.5 | 47.4 | 52.9 | 21.6 |
| Nemotron 3.5 Parse | 34.5 | 76.6 | 76.8 | 68.0 | 72.5 | 65.8 | 47.6 | 45.9 | 55.3 |
| Infinity-Parser2-Flash | 61.5 | 94.9 | 68.1 | 74.0 | 76.2 | 72.6 | 32.7 | 70.2 | 39.9 |
| Unlimited-OCR | 29.5 | 89.8 | 73.6 | 61.0 | 67.3 | 56.7 | 15.5 | 47.7 | 34.4 |
| Indra OCR (Datalab) | 26.7 | 63.9 | 75.9 | 62.4 | 67.0 | 77.7 | 60.4 | 32.7 | 69.0 |
| DeepSeek-OCR-2 | 27.5 | 82.5 | 68.3 | 56.7 | 63.5 | 49.5 | 9.4 | 35.9 | 42.4 |
| LiteParse (ocria-nano) | 7.9 | 56.1 | 73.5 | 60.1 | 58.8 | 71.3 | 52.8 | 27.9 | 46.3 |
| HunyuanOCR-1.5 | 38.4 | 67.9 | 65.0 | 56.9 | 64.9 | 53.8 | 44.6 | 48.9 | 42.4 |
| Docling (formula) | 17.0 | 24.3 | 64.6 | 56.9 | 55.3 | 65.6 | 25.5 | 25.0 | 41.5 |
| Docling | 17.0 | 5.1 | 64.6 | 56.9 | 53.6 | 65.6 | 25.5 | 22.5 | 41.5 |
| PP-StructureV3 | 11.5 | 83.8 | 48.7 | 36.4 | 45.8 | 42.3 | 38.7 | 19.8 | 12.2 |
| PyMuPDF4LLM (OCR) | 2.9 | 5.8 | 41.8 | 35.2 | 34.4 | 49.1 | 8.5 | 7.3 | 22.9 |
| LiteParse (Tesseract) | 1.9 | 54.7 | 18.5 | 33.4 | 31.2 | 47.1 | 14.4 | 5.7 | 26.3 |
| PyMuPDF4LLM | 0.1 | 5.8 | 40.5 | 18.2 | 29.0 | 33.9 | 8.5 | 0.5 | 21.0 |
| LiteParse | 0.0 | 55.2 | 17.4 | 19.0 | 26.4 | 34.3 | 14.7 | 0.7 | 24.7 |
| OpenDataLoader | 0.1 | 4.4 | 10.1 | 20.7 | 18.4 | 34.4 | 6.3 | 0.9 | 21.2 |
| OvisOCR2 | 35.2 | 94.4 | 79.2 | 69.5 | 71.2 | 55.1 | 49.3 | 50.4 | 29.1 |
| Xiaomi-OCR-0 | 46.1 | 95.7 | 88.1 | 63.2 | 78.0 | 68.0 | 74.3 | 54.5 | 29.8 |
| OvisOCR | 34.9 | 93.2 | 76.4 | 66.0 | 71.9 | 61.4 | 34.4 | 48.0 | 25.8 |
| olmOCR-2 | 59.8 | 85.8 | 59.0 | 68.4 | 67.6 | 56.7 | 57.0 | 64.6 | 38.6 |
| Nanonets-OCR2-3B | 53.5 | 78.4 | 64.0 | 73.6 | 62.5 | 44.1 | 28.6 | 58.8 | 43.4 |
| pdf-inspector (OCR) | 18.0 | 16.9 | 23.1 | 54.8 | 38.8 | 69.7 | 17.7 | 26.6 | 39.9 |
| pdf-inspector | 0.0 | 12.9 | 19.7 | 16.2 | 21.8 | 32.0 | 17.1 | 0.0 | 24.7 |
| pdftext | 0.0 | 4.5 | 5.6 | 20.3 | 21.3 | 34.4 | 12.6 | 0.9 | 25.7 |
| pdftotext | 0.0 | 4.4 | 5.9 | 19.4 | 20.9 | 33.8 | 14.0 | 0.9 | 31.6 |
| Tesseract | 1.7 | 1.4 | 3.1 | 25.9 | 22.7 | 42.7 | 3.5 | 5.0 | 25.1 |
| MarkItDown | 0.0 | 3.5 | 15.8 | 14.4 | 18.2 | 31.9 | 4.1 | 0.7 | 18.2 |

Rows not regraded yet (§), with the scores they were published with, graded by omni-parse-bench 1.5.0 (GPT-6.1 Sol and Claude Opus 5.5) and 1.8.0 (OCRia-1). They are not comparable with the table above.

| parser | handwriting | math | table | form | multi-column | tiny text | rotated | degraded | not English |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1 Sol § § | 77.4 | 93.7 | 95.1 | 89.4 | 90.1 | 94.5 | 89.0 | 78.9 | 78.7 |
| Claude Opus 5.5 * § § | 82.6 | 97.5 | 93.5 | 94.7 | 91.3 | 96.7 | 92.0 | 83.9 | 87.1 |
| OCRia-1 (+ vendor grounding, Docling Heron) § | 62.5 | 93.7 | 84.7 | 82.7 | 82.7 | 83.3 | 53.7 | 73.2 | 50.4 |

## Correct a row

Vendors and authors: open an issue to correct your system's settings or price, or to request a rerun. See
[CONTRIBUTING.md](../CONTRIBUTING.md).
