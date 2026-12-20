# Omni Parse Bench

[![test](https://github.com/datalab-to/omni_parse_bench/actions/workflows/test.yml/badge.svg)](https://github.com/datalab-to/omni_parse_bench/actions/workflows/test.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://github.com/datalab-to/omni_parse_bench/blob/main/pyproject.toml)
[![Code: Apache 2.0](https://img.shields.io/badge/code-Apache%202.0-blue)](https://github.com/datalab-to/omni_parse_bench/blob/main/LICENSE)
[![Data: per source](https://img.shields.io/badge/data-per%20source-lightgrey)](https://github.com/datalab-to/omni_parse_bench/tree/main/licenses)
[![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20dataset-omni__parse__bench-yellow)](https://huggingface.co/datasets/datalab-to/omni_parse_bench)

Omni Parse Bench (OPB) tests document parsers with <!-- count:tests -->16,288<!-- /count --> unit tests on <!-- count:pages -->2,937<!-- /count --> pages. Each test is a yes/no question
about one page (this text is present, this cell sits under these headings, this line is a heading), checked by plain
code: no model sits in the scorer. Every test carries its provenance.

**Built by Datalab, whose systems are on the leaderboard (marked).** Every test, run and verdict is public, so you can
check any row. The dataset is on [Hugging Face](https://huggingface.co/datasets/datalab-to/omni_parse_bench).

## Leaderboard

| parser | weights | headline | text | tables | layout | USD / 1,000 pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Gemini 4 Argon † | closed | 95.5 | 93.1 | 96.9 | 96.4 | $49.91 ‡ |
| Gemini 4 Carbon † | closed | 95.3 | 93.6 | 97.0 | 95.2 | $58.66 ‡ |
| Datalab accurate (Datalab) | closed | 94.4 | 91.8 | 95.4 | 96.0 | $7.50 |
| Datalab balanced (Datalab) | closed | 93.4 | 90.0 | 94.1 | 96.1 | $3.00 |
| Gemini 3.8 Flash * | closed | 92.2 | 90.9 | 95.2 | 90.3 | ≈$37.08 |
| LlamaParse | closed | 90.5 | 88.6 | 92.8 | 90.0 | ≈$31.25 |
| Reducto | closed | 90.2 | 84.8 | 90.2 | 95.8 | $10.00 |
| chandra-ocr-2 (Datalab) | open | 90.0 | 86.7 | 88.0 | 95.4 | — |
| Mistral OCR | closed | 89.2 | 82.6 | 91.3 | 93.8 | $4.00 |
| Claude Sonnet 5.5 * | closed | 88.4 | 92.6 | 95.1 | 77.5 | ≈$34.30 |
| dots.mocr | open | 87.8 | 82.5 | 88.4 | 92.5 | — |
| GPT-5.6 Sol | closed | 87.7 | 85.3 | 91.9 | 85.9 | ≈$94.49 |
| Infinity-Parser2-Pro | open | 87.2 | 83.1 | 85.1 | 93.5 | — |
| MinerU2.5-Pro | open | 86.1 | 74.9 | 91.6 | 91.7 | — |
| Surya OCR 2.5 (Datalab) | open | 86.0 | 83.7 | 78.4 | 95.8 | — |
| OXR-1.0 | open | 84.8 | 75.3 | 87.7 | 91.4 | — |
| OvisOCR3 | open | 84.1 | 77.0 | 84.7 | 90.6 | — |
| Surya OCR 2 (Datalab) | open | 83.2 | 80.7 | 74.6 | 94.3 | — |
| MiniCPM-OCR-1.0 | open | 83.0 | 72.4 | 89.0 | 87.6 | — |
| Extend | closed | 83.0 | 63.1 | 92.5 | 93.4 | ≈$33.75 |
| Azure | closed | 82.8 | 73.7 | 81.9 | 92.8 | $5.00 |
| LightOnOCR-3-4B | open | 82.8 | 83.6 | 70.8 | 94.0 | — |
| LightOnOCR-3-0.8B | open | 81.6 | 80.7 | 72.2 | 91.7 | — |
| PaddleOCR-VL-1.6 | open | 80.8 | 67.8 | 83.8 | 90.7 | — |
| Unlimited-OCR 2 | open | 80.6 | 70.6 | 79.7 | 91.6 | — |
| GLM-OCR | open | 80.1 | 69.4 | 81.6 | 89.3 | — |
| MonkeyOCR | open | 79.2 | 68.8 | 79.1 | 89.8 | — |
| Nemotron 3.5 Parse | open | 79.0 | 70.0 | 76.9 | 90.0 | — |
| Infinity-Parser2-Flash | open | 78.7 | 78.2 | 67.6 | 90.4 | — |
| Unlimited-OCR | open | 78.4 | 68.6 | 75.6 | 91.1 | — |
| Indra OCR (Datalab) | open | 78.2 | 66.5 | 75.5 | 92.6 | — |
| DeepSeek-OCR-2 | open | 75.1 | 63.7 | 70.1 | 91.4 | — |
| LiteParse (ocria-nano) | open | 73.7 | 56.7 | 73.6 | 90.9 | — |
| HunyuanOCR-1.5 | open | 69.2 | 61.6 | 64.6 | 81.4 | — |
| Docling (formula) | open | 65.8 | 43.0 | 63.8 | 90.6 | — |
| Docling | open | 63.3 | 35.6 | 63.8 | 90.6 | — |
| PP-StructureV3 | open | 57.7 | 51.4 | 48.6 | 73.2 | — |
| PyMuPDF4LLM (OCR) | open | 50.4 | 24.3 | 41.1 | 86.0 | — |
| LiteParse (Tesseract) | open | 41.8 | 42.3 | 14.4 | 68.8 | — |
| PyMuPDF4LLM | open | 40.6 | 16.9 | 40.9 | 64.0 | — |
| LiteParse | open | 34.6 | 36.8 | 14.3 | 52.8 | — |
| OpenDataLoader | open | 23.3 | 17.1 | 5.4 | 47.4 | — |

Rows marked **(Datalab)** are Datalab's systems. Rows marked \* are models that helped make or verify tests, which may favor them.

**About these results**

- **Scorer:** omni-parse-bench 1.10.6 ([CHANGELOG](https://github.com/datalab-to/omni_parse_bench/blob/main/CHANGELOG.md)), dataset revision c7afc687911f. Rows marked § are not regraded yet and keep their older scores. Its verdicts are not comparable with those of 1.8.0 or 1.9.0.
- **How systems were run:** most rows are saved predictions regraded with no new calls; Gemini 4, Indra OCR, OCRia-1, Docling, PP-StructureV3 and the layout of two models are new runs ([release notes](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/release-notes/v1.8.0.md)); settings for each row are in [docs/providers.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/providers.md). Open tools run locally are fresh full runs.
- **Failed pages count as failed**, with all their tests failed, except † below.
- \* Models that helped make or verify tests: <!-- count:text_derivation.model -->1,312<!-- /count --> of the <!-- count:family.text -->8,499<!-- /count --> text tests (<!-- count:share.model_of_text -->15%<!-- /count -->) have a model-derived answer (derivation field `model_panel` or `model_review`) from Gemini 3.8 Flash, Claude Opus 5.5 or Claude Sonnet 5.5 (the data does not record which), and all <!-- count:family.layout -->2,403<!-- /count --> layout tests are `model_panel`. [Details](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md#starred-rows).
- † **Gemini 4 got a second chance: no other system did.** Its rows combine one full pass with one rerun of the pages that pass failed. The first pass alone scores 85.0 (Argon) and 83.7 (Carbon). A single retry policy for all systems is planned.
- **Price** is the list price for one pass over 1,000 pages, in USD; `≈` marks an estimate. Open models run on your hardware, so they have none here. ‡ Gemini 4's reported cost includes its reruns, so it is not a single-pass price ([details](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md#price-per-1000-pages)).
- Layout scores of Gemini 3.8 Flash and GPT-5.6 Sol come from a separate run that asked each model for blocks.
- Differences under about one percentage point are not meaningful.
- Vendors: open an issue to correct your system's settings or price.

### Pending regrade

These rows are still graded by an older omni-parse-bench (GPT-6.1 Sol and Claude Opus 5.5 by 1.5.0, OCRia-1 by 1.8.0), so they are not comparable with the table above.

| parser | weights | headline | text | tables | layout | USD / 1,000 pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1 Sol § | closed | 91.5 | 89.8 | 95.6 | 89.1 | $30.95 |
| Claude Opus 5.5 * § | closed | 90.0 | 93.9 | 93.4 | 82.6 | $68.45 |
| OCRia-1 (+ vendor grounding, Docling Heron) § | open | 87.1 | 82.7 | 84.9 | 93.8 | — |

### No layout output (no headline)

These systems return text and tables but no layout blocks, so they have no headline.

| parser | weights | text | tables |
| --- | --- | ---: | ---: |
| OvisOCR2 | open | 72.1 | 79.7 |
| Xiaomi-OCR-0 | open | 72.5 | 90.0 |
| OvisOCR | open | 70.8 | 77.9 |
| olmOCR-2 | open | 71.1 | 57.3 |
| Nanonets-OCR2-3B | open | 68.3 | 62.6 |
| pdf-inspector (OCR) | open | 39.2 | 17.7 |
| pdf-inspector | open | 19.8 | 16.9 |
| pdftext | open | 19.1 | 0.0 |
| pdftotext | open | 19.8 | 0.0 |
| Tesseract | open | 17.3 | 0.0 |
| MarkItDown | open | 14.7 | 13.5 |

More: all columns (parameters, refused pages), the hard slices, the latency and price charts and per-row run notes are in [docs/leaderboard.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/leaderboard.md).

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
uv pip install omni-parse-bench                 # the scorer, and grading a dataset folder on disk
uv pip install 'omni-parse-bench[harness]'      # + the adapters, to get predictions
uv pip install 'omni-parse-bench[benchmark]'    # + the Hugging Face client, to download our dataset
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
- [CHANGELOG](https://github.com/datalab-to/omni_parse_bench/blob/main/CHANGELOG.md) and [release notes](https://github.com/datalab-to/omni_parse_bench/tree/main/docs/release-notes) (the latest is [v1.10.10](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/release-notes/v1.10.10.md))

## Contribute or dispute a test

To add a system, fix a test or dispute a verdict, open an issue or a pull request; [CONTRIBUTING.md](https://github.com/datalab-to/omni_parse_bench/blob/main/CONTRIBUTING.md) says how. A dispute names the test id and the release.

## Community

Join the [Datalab Slack community](https://www.datalab.to/community?utm_source=gh-omni_parse_bench&utm_medium=readme) to ask questions, share what you're building and hear about new releases. Report bugs and request features in [GitHub issues](https://github.com/datalab-to/omni_parse_bench/issues).
