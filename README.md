# Omni Parse Bench

[![test](https://github.com/datalab-to/omni_parse_bench/actions/workflows/test.yml/badge.svg)](https://github.com/datalab-to/omni_parse_bench/actions/workflows/test.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://github.com/datalab-to/omni_parse_bench/blob/main/pyproject.toml)
[![Code: Apache 2.0](https://img.shields.io/badge/code-Apache%202.0-blue)](https://github.com/datalab-to/omni_parse_bench/blob/main/LICENSE)
[![Data: per source](https://img.shields.io/badge/data-per%20source-lightgrey)](https://github.com/datalab-to/omni_parse_bench/tree/main/licenses)
[![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20dataset-omni__parse__bench-yellow)](https://huggingface.co/datasets/datalab-to/omni_parse_bench)
[![arXiv](https://img.shields.io/badge/arXiv-2612.37952-b31b1b)](https://arxiv.org/abs/2612.37952)

Omni Parse Bench (OPB) tests document parsers with <!-- count:tests -->57,697<!-- /count --> unit tests on <!-- count:pages -->4,532<!-- /count --> pages. Each test is a yes/no question
about one page (this text is present, this cell sits under these headings, this line is a heading), checked by plain
code: no model sits in the scorer. Every test carries its provenance.

**Built by Datalab, whose systems are on the leaderboard (marked).** Every test, run and verdict is public, so you can
check any row. The dataset is on [Hugging Face](https://huggingface.co/datasets/datalab-to/omni_parse_bench). The paper is on [arXiv](https://arxiv.org/abs/2612.37952).

## Leaderboard

| parser | weights | headline | text | tables | layout | USD / 1,000 pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Gemini 4 Argon | closed | 92.8 | 91.7 | 90.2 | 96.7 | $66.96 |
| Gemini 4 Carbon | closed | 92.8 | 91.8 | 90.9 | 95.6 | $75.16 |
| Datalab accurate (Datalab) | closed | 92.4 | 93.9 | 91.2 | 92.3 | $10.09 |
| Datalab balanced (Datalab) | closed | 92.2 | 93.4 | 91.0 | 92.3 | $3.00 |
| Datalab fast (Datalab) | closed | 91.7 | 93.5 | 89.5 | 92.2 | $1.00 |
| Gemini 4 Hydrogen | closed | 89.7 | 88.8 | 87.2 | 93.2 | $73.18 |
| Gemini 3.8 Flash * | closed | 87.5 | 90.3 | 88.1 | 84.2 | $55.32 |
| Claude Opus 5.5 * | closed | 87.5 | 93.9 | 92.8 | 75.8 | $53.69 |
| LlamaParse (Agentic Plus) | closed | 86.8 | 88.0 | 88.5 | 84.0 | $31.25 |
| Claude Sonnet 5.5 * | closed | 86.3 | 93.2 | 91.0 | 74.8 | $58.82 |
| GPT-6.2 Sol | closed | 86.2 | 90.8 | 91.4 | 76.4 | $18.43 |
| chandra-ocr-2 (Datalab) | open | 85.6 | 84.1 | 82.0 | 90.8 | — |
| Gemini 4 Neon | closed | 83.3 | 85.3 | 77.9 | 86.7 | $196.38 |
| dots.mocr | open | 83.3 | 82.7 | 82.6 | 84.5 | — |
| PaddleOCR-VL-1.8 | open | 83.2 | 79.8 | 79.4 | 90.3 | — |
| Surya OCR 2.5 (Datalab) | open | 82.5 | 83.4 | 75.4 | 88.6 | — |
| Claude Haiku 5.5 | closed | 82.0 | 88.8 | 84.3 | 72.9 | $3.11 |
| OCRia-1 (+ vendor grounding, Docling Heron) | open | 82.0 | 79.4 | 78.2 | 88.3 | — |
| MinerU2.5-Pro | open | 81.7 | 76.1 | 79.8 | 89.3 | — |
| Infinity-Parser2-Pro | open | 81.4 | 80.1 | 78.0 | 86.1 | — |
| GPT-6 Luna | closed | 81.0 | 78.6 | 81.5 | 82.9 | $2.87 |
| Extend (performance engine 2.1, agentic) | closed | 80.6 | 77.9 | 89.4 | 74.4 | $27.00 |
| Mistral OCR 4.1 | closed | 80.3 | 80.1 | 80.0 | 80.7 | $4.00 |
| Surya OCR 2 (Datalab) | open | 79.8 | 81.5 | 72.1 | 85.8 | — |
| MiniCPM-OCR-1.0 | open | 78.9 | 73.3 | 76.5 | 87.0 | — |
| Reducto (R-1, agentic) | closed | 78.7 | 83.5 | 81.5 | 71.1 | $10.00 |
| OvisOCR3 | open | 77.6 | 75.2 | 74.1 | 83.5 | — |
| PaddleOCR-VL-1.6 | open | 77.4 | 72.0 | 72.4 | 87.8 | — |
| Azure Document Intelligence (prebuilt-layout) | closed | 77.4 | 79.2 | 78.5 | 74.4 | $5.00 |
| LightOnOCR-3-4B | open | 76.1 | 81.0 | 68.4 | 79.1 | — |
| OXR-1.0 | open | 75.5 | 71.1 | 73.5 | 82.1 | — |
| GPT-6.1 Terra | closed | 75.0 | 86.4 | 88.5 | 50.0 | $19.78 |
| LightOnOCR-3-0.8B | open | 74.9 | 78.4 | 68.8 | 77.6 | — |
| Datalab lite (Datalab) | closed | 73.1 | 76.8 | 76.3 | 66.2 | $0.37 |
| Infinity-Parser2-Flash | open | 72.4 | 74.5 | 62.2 | 80.6 | — |
| Unlimited-OCR 2 | open | 71.2 | 68.0 | 68.5 | 77.1 | — |
| GLM-OCR | open | 71.2 | 66.8 | 64.3 | 82.5 | — |
| Granite-Docling | open | 70.8 | 66.5 | 68.5 | 77.5 | — |
| Nemotron 3.5 Parse | open | 70.6 | 65.7 | 69.6 | 76.5 | — |
| Unlimited-OCR | open | 68.6 | 66.2 | 65.5 | 74.1 | — |
| MonkeyOCR | open | 68.3 | 66.2 | 65.2 | 73.5 | — |
| Indra OCR (Datalab) | open | 68.3 | 74.1 | 64.3 | 66.5 | — |
| LiteParse (OCRia-nano-1.5) | open | 66.3 | 71.8 | 65.0 | 62.2 | — |
| Docling (formula) | open | 66.3 | 59.9 | 54.8 | 84.1 | — |
| Docling | open | 65.8 | 58.4 | 54.8 | 84.1 | — |
| HunyuanOCR-1.5 | open | 64.4 | 63.9 | 55.3 | 73.9 | — |
| DeepSeek-OCR-2 | open | 62.2 | 57.0 | 59.4 | 70.3 | — |
| LiteParse (ocria-nano) | open | 59.7 | 61.4 | 57.6 | 60.3 | — |
| PyMuPDF4LLM (OCR) | open | 48.2 | 44.5 | 35.4 | 64.8 | — |
| PP-StructureV3 | open | 47.4 | 44.9 | 43.5 | 53.9 | — |
| PyMuPDF4LLM | open | 40.5 | 34.3 | 35.8 | 51.5 | — |
| LiteParse (Tesseract) | open | 36.6 | 49.6 | 19.5 | 40.7 | — |
| LiteParse | open | 30.8 | 38.4 | 20.0 | 33.9 | — |
| OpenDataLoader | open | 26.5 | 34.8 | 13.3 | 31.5 | — |

Rows marked **(Datalab)** are Datalab's systems. Rows marked \* are models that helped make or verify tests, which may favor them.

**About these results**

- **Scorer:** omni-parse-bench 1.13.2 ([CHANGELOG](https://github.com/datalab-to/omni_parse_bench/blob/main/CHANGELOG.md)), v1.1 dataset (<!-- count:tests -->57,697<!-- /count --> tests on <!-- count:pages -->4,532<!-- /count --> pages, 29 suites; dataset revision [`v1.1`](https://huggingface.co/datasets/datalab-to/omni_parse_bench/tree/v1.1)). Every row is graded with the same scorer and dataset; scores are not comparable with v1.0 (1.10.6).
- **Uncertainty:** 95% document-cluster bootstrap confidence intervals are ±0.5 to ±1.5 points. Of the 53 adjacent gaps, 13 are resolved after Holm correction across all 1,431 pairs (largest unresolved adjacent gap 1.84 points, smallest resolved 0.52). Intervals and rank ranges are in [docs/leaderboard.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md).
- **Failed pages count as failed**, with all their tests failed.
- \* Models that helped make or verify tests: <!-- count:text_derivation.model -->18,651<!-- /count --> of the <!-- count:family.text -->37,963<!-- /count --> text tests (<!-- count:share.model_of_text -->49%<!-- /count -->) have a model-derived answer (derivation field `model_panel` or `model_review`) from Gemini 3.8 Flash, Claude Opus 5.5 or Claude Sonnet 5.5 (the data does not record which), and the `model_panel` derivation covers <!-- count:derivation.model_panel -->21,565<!-- /count --> tests overall. [Details](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md#starred-rows).
- **Price** is the recorded cost or list price per 1,000 pages, in USD; `—` means open-weights or not recorded here.
- **How systems were run:** settings for each provider are in [docs/providers.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/providers.md).
- Vendors: open an issue to correct your system's settings or price.

### No layout output (no headline)

These systems return text and tables but no layout blocks, so they have no headline.

| parser | weights | text | tables |
| --- | --- | ---: | ---: |
| OCRia-1 | open | 79.4 | 78.3 |
| OvisOCR2 | open | 71.2 | 69.2 |
| Nanonets-OCR2-3B | open | 69.0 | 60.6 |
| OvisOCR | open | 68.3 | 66.2 |
| Xiaomi-OCR-0 | open | 64.3 | 73.7 |
| olmOCR-2 | open | 63.4 | 58.0 |
| pdf-inspector (OCR) | open | 58.4 | 22.2 |
| pdf-inspector (OCR, forced) | open | 56.1 | 21.7 |
| Tesseract | open | 46.7 | 10.2 |
| pdftext | open | 36.9 | 10.2 |
| pdftotext | open | 36.2 | 10.2 |
| pdf-inspector | open | 34.3 | 22.2 |
| MarkItDown | open | 24.4 | 14.3 |

More: all columns (parameters, 95% CIs, rank ranges), the hard slices, and methodology notes are in [docs/leaderboard.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md).

## What it measures

A test belongs to one of five families; the first three (text, tables, layout) make the headline, their mean; format and figure (figure transcription) are reported separately.

| test type | checks | family |
|---|---|---|
| `present` | this text, number or equation appears | text |
| `order` | text A comes before text B | text |
| `repeat` | this line appears exactly N times | text |
| `page_near_empty` | a blank page yields at most N content cells (letters and digits) | text |
| `no_excess_repeats` | no passage of 16 words is repeated more often than the page prints its words | text |
| `no_invented_text` | no run of 40 content cells (letters and digits) of the output is text the page does not hold | text |
| `absent` | a known wrong reading (text under a redaction, the next page's first line) is not in the output | text |
| `table_cell` | this cell sits under these headings and beside these neighbors | tables |
| `max_tables` | the page's tables number no more than N | tables |
| `empty_cell_ratio` | each table of 20 or more cells is not mostly empty cells | tables |
| `no_block_in_cell` | no cell of the page's tables holds block markup | tables |
| `table_shape` | the table that holds the anchors has a column count and a row count in range | tables |
| `layout_kind` | the block holding this line is a heading, text or table | layout |
| `layout_absent` | no block on the page is a heading, table or another listed kind (a blank page) | layout |
| `list_markers` | a numbered list keeps its numbers, not collapsed into bullets (reported beside the headline) | format |
| `figure_text` | text printed inside a figure, chart or diagram is found, in the page text or in an image's alt text (reported beside the headline) | figure |
| `alt_text` | every image the output draws carries alt text (reported beside the headline) | figure |
| `format` | this span of text is bold, italic, underlined, struck through, superscript or subscript, and the words around it are not (reported beside the headline) | format |

**How a score is built.** A test passes or fails; nothing is partial. A family's score is the share of its tests that pass, and the headline is the plain mean of the text, tables and layout scores. [How a score is built](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/scoring/README.md#how-a-score-is-built) gives the rules, with examples.

Tags (`handwriting`, `math`, `table`, `rotated`, script and language codes, and more) never decide a verdict; they only slice results. A failed page counts with all its tests failed.

Limits: OPB measures recall of tested claims, it is English-heavy, and it has no multi-page structure. See [docs/design.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/design.md).

## Quickstart

```bash
uv pip install 'omni-parse-bench==1.13.2'        # the scorer, and grading a dataset folder on disk
uv pip install 'omni-parse-bench[harness]==1.13.2'   # + the adapters, to get predictions
uv pip install 'omni-parse-bench[benchmark]==1.13.2' # + the Hugging Face client, to download our dataset
```

A run is one system on one dataset: plan (checked before any call), predict (answers saved in the run's folder), grade
(score the saved answers, free to repeat). `opb init` writes a config for a registered system, and `opb systems` lists them:

```bash
export DATALAB_API_KEY=...
opb init datalab > datalab.yaml
opb run --config datalab.yaml --set rows.sample=5 --out runs/   # shows the plan, asks before calling
opb grade runs/<run>                                            # again, for free
```

Open models have a folder that serves them on any GPU host. More on runs, resuming, serving and the run folder: [docs/running.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/running.md).

## Use the scorer in code

The scorer works on its own, with no dataset and no network. One test, one verdict:

```python
from omni_parse_bench.scorers import unit_tests

tests = unit_tests.tests.parse("example-p1", {"tests": [{
    "id": "t1", "test_type": "present", "output_type": "html", "derivation": "text_layer",
    "tags": ["Latn", "eng"],
    "args": {"content": {"text": "Quarterly revenue rose 12%", "max_diffs": 1}},
    "settings": {},
}]})
unit_tests.score({"html": "<p>Quarterly revenue rose 12% on the year.</p>"}, tests)
# [Verdict(id='t1', result='pass', why='')]
```

A verdict is `pass` or `fail`, with `why` saying what went wrong. The API reference is [docs/API.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/API.md).

**Cost is bounded.** Equations are read by KaTeX in QuickJS (`quickjs-ng`), one context per thread and no lock between threads. Each call is limited to 1024 KB of stack, 256 MB of memory and 5 seconds of CPU time; a call that reaches a limit is cut off and its span reads as no math, so one huge or looping output costs a bounded amount and never hangs or kills a run ([details](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/scoring/present-latex.md)).

## Docs

- [API](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/API.md): the scorer, harness and dataset in code
- [Providers](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/providers.md): each system's settings and how open models are served
- [Scoring reference](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/scoring/README.md): what each test reads, ignores and penalizes
- [Metamorphic certificate](https://github.com/datalab-to/omni_parse_bench/blob/main/tests/metamorphic/README.md): the scorer's own checks and the deviations that remain
- [Building tests](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/contributors/building-tests.md) (with the other [contributor docs](https://github.com/datalab-to/omni_parse_bench/tree/main/docs/contributors)) and [design](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/design.md)
- [Running and grading](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/running.md) and [leaderboard details](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md)
- [CHANGELOG](https://github.com/datalab-to/omni_parse_bench/blob/main/CHANGELOG.md) and [release notes](https://github.com/datalab-to/omni_parse_bench/tree/main/docs/release-notes) (latest scorer: [1.13.2](https://github.com/datalab-to/omni_parse_bench/blob/main/CHANGELOG.md#1132---2026-12-22))

## Contribute or dispute a test

To add a system, fix a test or dispute a verdict, open an issue or a pull request; [CONTRIBUTING.md](https://github.com/datalab-to/omni_parse_bench/blob/main/CONTRIBUTING.md) says how. A dispute names the test id and the release.

## Community

Join the [Datalab Slack community](https://www.datalab.to/community?utm_source=gh-omni_parse_bench&utm_medium=readme) to ask questions, share what you're building and hear about new releases. Report bugs and request features in [GitHub issues](https://github.com/datalab-to/omni_parse_bench/issues).
