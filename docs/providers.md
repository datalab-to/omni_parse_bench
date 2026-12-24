# Providers

How each vendor becomes an adapter in `omni_parse_bench/harness/providers/`: one module per vendor,
each defining one `Parser` class (`harness/adapter.py`), the omni-bench-core core's `Adapter` for one
page. The class has:

- its fields: the vendor's options;
- `SUPPORTS`: the output types it can produce;
- `keys`: the environment variables it needs, such as its API key, checked before any call; `ENV`
  says in words what else the environment can hold for it (an optional bearer token); and `SERVE`, for
  a model you serve, names its folder in `providers/serve/`;
- `requests(wants)`: the calls a page needs, for the outputs it wants that the adapter supports; it is
  never given an empty set;
- `send(page, request, *, timeout)`: make one call and return the vendor's answer as received, with
  its cost. It is called from `workers` threads at once, one page each, so a library that isn't
  thread-safe needs a lock: pdfium is one, so render pages with `raster`, which holds its lock; and
- `parse(raw, request)`: read the outputs from an answer.

`Parser` turns these into the core's `call` and `read`: `call` makes every request for a page
within the page's one time budget and keeps each answer, and `read` parses each saved answer.
`registry.ADAPTERS` lists the vendors and the open-weight models with adapters of their own; any
model id goes to `llm.LLM`.

1. [The two outputs, and how an adapter produces them](#the-two-outputs-and-how-an-adapter-produces-them): html and blocks, and the format changes an adapter may make;
2. [Block labels](#block-labels): each vendor's block types, mapped onto the labels;
3. [The vendors](#the-vendors): each adapter's API, outputs, headers and keys;
4. [Serving an open model](#serving-an-open-model): each open model's folder (image, start script, server) and how opb reaches it;
5. [Open-weight models](#open-weight-models): the open OCR models, their providers and their labels;
6. [What differs between vendors, by necessity](#what-differs-between-vendors-by-necessity): the page sizes, caches and prompts; and
7. [Every adapter: fetch, then parse](#every-adapter-fetch-then-parse): why an answer is saved before it is read.

## The two outputs, and how an adapter produces them

A page's tests read up to two outputs:

- `html`: the page transcribed, headers and footers kept; and
- `blocks`: layout blocks `{label, bbox, text}`, boxes from 0 to 1.

An adapter translates; it never edits, and no vendor is sent free-text instructions: each runs at
its own settings, with its documented options only. The vendor's text reaches the scorer as the
vendor wrote it, and anything that treats outputs differently (markers, tags, whitespace, look-alike
characters) belongs in the scorer, where it applies to every vendor alike. The only changes an
adapter makes are format changes, and each is checked to lose nothing:

- markdown goes through `markdown.to_html`; html is kept as it is;
- a vendor that returns its page header and footer beside the page rather than in it has them put
  back where they sit;
- a vendor's own markup is made plain html: Azure's header comments and Extend's own tags are
  unwrapped to their text, Extend's and Reducto r-1's figure descriptions become alt text,
  Mistral's table placeholders get their tables and its image placeholders are dropped, and a
  model's fenced reply is read from inside the fence;
- LlamaParse, Mistral and Azure record these changes in `sent` as `derived`, so the run states them;
  Extend's and Reducto's are listed here;
- blocks go through `layout.block` (the box in the vendor's frame, divided by the frame) and
  `layout.label` (the vendor's block type onto `views.LABELS`);
- a vendor with no typed layout doesn't support `blocks`. It is never asked for them: a page asks it
  only for html, and a page whose tests read blocks alone is not sent. Its blocks tests fail as "no
  blocks output", so its layout family is 0 and its text and tables families say how it reads;
- every vendor gets the same retries: a transient failure (a rate limit, a 5xx) is tried 4 times with
  backoff, the whole page again, within the same time per page. A transport failure (a connection, a
  read, a client timeout) of any request (an upload, a submit, a poll, once a poll's own retries are
  spent) is the page's failure, `SystemUnreachable` or `SystemTimeout`, which a page asks again only
  under `--retry-failed`; its record's traceback shows the httpx error underneath. A refused connection
  stops the run instead. A model's reply that is cut off by an error or doesn't parse is asked again within the call, up to 3
  times. A model's empty reply (nothing, whitespace, an empty code fence, an empty `<html>`) is a blank
  page, a valid answer: `html` is "" (no `blocks`), so it passes a `page_near_empty` test and fails every test
  that asks for content, as any empty page does. It is asked for once more in case it was transient, then
  accepted, even when the attempts in between were unusable; a reply with text that doesn't parse, or cut at
  `max_output_tokens`, still fails the page. A page the provider refuses fails, every test failed, and the
  run goes on: a `content_filter` finish, or an HTTP 403 whose message or body says it is a moderation flag or
  a safety block ("Gemini blocked the request: SAFETY"), both recorded as `SystemFailed` "the provider refused
  the page" and never asked again. Any other 403 (a key, its credits) is the account's and stops the run. A page a vendor still doesn't answer fails, every test failed, whatever the cause: answering is part of
  what a product does. Under the core's one rule ([omni-bench-core's "The rules"](https://github.com/datalab-to/omni-bench-core/blob/main/OVERVIEW.md#the-rules)),
  a page fails only when the adapter raises `SystemFailed` on purpose, or reads the answer inside
  `omni_bench_core.adapter.reading`, which raises it for a malformed one. The record keeps the failure
  with its `traceback`. Any other exception is the adapter's bug, not the vendor's:
  - a bug in `parse` stops the run with its traceback; the raw answer is kept, unread (`"unread":
    true`), and resuming the run (`opb resume`) after the fix reads it with no call; and
  - a bug elsewhere in the adapter stops the run too, printing its whole traceback and whose code it
    is; and
- cost is what the response states, else `Cost()` (unknown). Credits go in `credits`, never
  converted to dollars.

Each vendor's request and response shapes below are from its documentation and are confirmed with
one live call per adapter (`opb predict --system <name> --page <file> --raw`) before a run.

## Block labels

A `layout_kind` test grades a block's label: the smallest block that covers at least half of a
line's place (`runners.holder`) must have the test's kind. So the labels are what is measured, and
the same kind of region must get the same label whatever the vendor calls it.

Each adapter has a `LABELS` table from the vendor's type to one of `views.LABELS`. A type not in it
fails the page's blocks with an error naming it, so a new type is decided here, never guessed. A
vendor with no type for a kind never gives it, and its tests of that kind fail. The LLM adapter is
the exception: a model's types are free text, so `layout.guess` reads them by the words in them.

The `form` label is a form field or a key-value pair (a label with its value), or a region of them.
Vendors draw it at different sizes: Datalab's `Form` is a whole form region, while Reducto's `Key
Value`, Extend's `key_value` and LlamaParse's `key-value-region` are a single key-value pair, which
also appears outside forms (an invoice's "Total: $5", a letterhead's "Tel: ..."). All of them map to
`form`. The label is not the `form` tag, which marks content that sits on a form.

Datalab (its block types; Diagram and ChemicalBlock reach the API as Figure, Bibliography as
ListGroup):

| Datalab type | label |
| --- | --- |
| Text, TableOfContents, Bibliography | text |
| SectionHeader | heading |
| PageHeader, PageFooter | page_furniture |
| ListGroup | list |
| Caption | caption |
| Footnote | footnote |
| Equation | equation |
| Code | code |
| Table | table |
| Form | form |
| Picture, Figure, Diagram, ChemicalBlock, ComplexRegion | figure |

ComplexRegion is a region of text and drawing together, seen on engineering and architectural
drawings; its text is mostly labels inside the drawing. TableOfContents is text, not a table.

Reducto (its documented `ParseBlock.type` list):

| Reducto type | label |
| --- | --- |
| Text, Comment | text |
| Title, Section Header | heading |
| Header, Footer, Page Number | page_furniture |
| List Item | list |
| Table | table |
| Key Value | form |
| Figure, Signature | figure |

Extend (its documented types; table_head and table_cell only with cell blocks on):

| Extend type | label |
| --- | --- |
| text | text |
| heading, section_heading | heading |
| header, footer, page_number | page_furniture |
| legend | caption |
| formula | equation |
| table, table_head, table_cell | table |
| key_value | form |
| figure, barcode | figure |

LlamaParse. A box's layout label decides, and a box with none takes its item's type. The layout
labels are free strings, not a documented list; these were seen in its answers on the benchmark's pages.

| LlamaParse box label | label |
| --- | --- |
| text, reference | text |
| paragraph_title, doc_title | heading |
| header, footer | page_furniture |
| list | list |
| caption | caption |
| footnote | footnote |
| formula | equation |
| code | code |
| table | table |
| key-value-region, form, checkbox-selected, checkbox-unselected | form |
| image, chart, seal | figure |

| LlamaParse item type (box without a label) | label |
| --- | --- |
| text, link | text |
| heading | heading |
| header, footer | page_furniture |
| list | list |
| code | code |
| table | table |
| image | figure |

Mistral (its documented block types):

| Mistral type | label |
| --- | --- |
| text, references, aside_text | text |
| title | heading |
| header, footer | page_furniture |
| list | list |
| caption | caption |
| equation | equation |
| code | code |
| table | table |
| image, signature | figure |

Azure (its documented paragraph roles; a paragraph with no role is body text, and tables and
figures are their own blocks):

| Azure role | label |
| --- | --- |
| (none) | text |
| title, sectionHeading | heading |
| pageHeader, pageFooter, pageNumber | page_furniture |
| footnote | footnote |
| formulaBlock | equation |
| table | table |
| figure | figure |

LightOn (the labels of its model card, and those its own ParseBench parser also reads; a label
ending in `+` continues the block before it and is read without the `+`):

| LightOn label | label |
| --- | --- |
| text, paragraph, aside_text | text |
| title | heading |
| header, footer, page_number, page_header, page_footer | page_furniture |
| list | list |
| caption, figure_title | caption |
| footnote, page_footnote | footnote |
| formula | equation |
| code | code |
| table | table |
| image, figure, chart, header_image, footer_image | figure |

LiteParse (the `kind` of a block in its `extract_blocks` output, as its package lists them). Its text-layer
and Tesseract rows have no class for page furniture (a running header, footer or page number is kept, as an
ordinary paragraph); the ocria-nano row's LayoutNet names `page_header` and `page_footer`. It has no class for
caption, footnote, equation or form, so it never gives those labels and its tests of those kinds fail. A kind
that is not in the table, including one the package may add, fails the page's blocks with its name.

| LiteParse kind | label |
| --- | --- |
| paragraph | text |
| grid_fallback | text |
| heading | heading |
| list_item | list |
| code | code |
| table | table |
| merged_table (ocria-nano) | table |
| figure | figure |
| page_header, page_footer (ocria-nano) | page_furniture |

`grid_fallback` is the package's name for text laid out on a grid that it did not read as a table, kept as
verbatim lines; it makes no claim of a table, so text is the only label it can honestly take. `rule`, a ruled
line with no text, is not a block; nor is a block with no box (its text is still in the html). `merged_table` is
a table with merged cells, with its `rows` of cells like a `table`.

## The vendors

Each system's environment variables are in the last column, and `opb systems NAME` prints them. A key
that is missing stops a run before any call and says which `export` to type.

| provider | API | outputs | headers | auth (environment variables) |
| --- | --- | --- | --- | --- |
| `datalab` | /api/v1/convert | html, markdown, blocks | native switch, set to keep them (`headers_footers`) | DATALAB_API_KEY |
| model ids (GPT, Claude, ...) | OpenRouter chat | html, blocks | its prompt asks to keep them | OPENROUTER_API_KEY (or OPENAI_API_KEY) |
| `reducto` | /upload, /parse_async, /job | html, blocks | kept in its content | REDUCTO_API_KEY |
| `extend` | /files/upload, /parse_runs | html, blocks | kept in its content | EXTEND_API_KEY (and EXTEND_WORKSPACE_ID when the key spans several workspaces) |
| `llamaparse` | /api/v2/parse/upload, poll, expand=markdown,items,usage | html, blocks | header and footer fields beside the markdown, put back | LLAMA_CLOUD_API_KEY |
| `azure` | Content Understanding, prebuilt-layout | html, blocks | comments in its markdown, unwrapped | AZURE_CU_KEY, and the `endpoint` option |
| `mistral` | /v1/ocr (mistral-ocr-4-1) | html, blocks | header and footer fields beside the markdown, put back | MISTRAL_API_KEY |
| a served open-weight model (see Open-weight models) | its serve/ server: vLLM, or the vendor's code around it, on any GPU host | html, blocks (olmOCR-2, Nanonets-OCR2, OvisOCR, OvisOCR2: html; OCRia-1: blocks with `layout`) | kept: vendor defaults that leave them out turned off | none; OPB_ENDPOINT_KEY, when the server has one |
| `tesseract` | the local `tesseract` binary, no model of the page | html | kept: it has no notion of them | none |
| `pdftotext` | the local poppler `pdftotext` binary, the PDF's text layer | html | kept: it has no notion of them | none |
| `pdftext` | the `pdftext` package (pdfium): the PDF's text layer, no OCR | html | kept: it has no notion of them | none |
| `markitdown` | the local `markitdown` 0.1.9 package, a PDF's text layer as Markdown | html | kept: it has no notion of them | none |
| `pdf-inspector` | the local pdf-inspector package: its text mode, or with `ocr` its PP-OCRv6 Small mode | html | kept: it filters page numbers only | none |
| `pymupdf4llm` (+ `-ocr`) | the local `pymupdf4llm` 2.1 package (AGPL-3.0), text layer plus a layout model | html, blocks | kept (`header=True, footer=True`) | none |
| `opendataloader` | OpenDataLoader PDF 2.5.24, local Java engine (Apache-2.0) | html, blocks | kept (`include_header_footer`) | none |
| `opendataloader-hybrid` | the same, `hybrid=full`: every page goes to its CPU Docling backend | html, blocks | kept (`include_header_footer`) | none |
| `liteparse` | the local LiteParse package: its text-layer mode, or with `ocr` its Tesseract mode or (`ocr_backend=ocria-nano`) its ocria-nano mode, or (`ocr_backend=ocria-nano-1.5` / `ocria-nano-1.5.2`) its pinned ocria-nano 1.5 modes | html, blocks | kept (`keep_headers_footers`) | none |

A vendor's tiers are runs of their own, one config each (or one config and `--set`), with the same pages:

    opb init datalab > datalab.yaml
    opb run --config datalab.yaml --set system.datalab.mode=balanced --set rows.sample=20
    opb run --config datalab.yaml --set system.datalab.mode=accurate --set rows.sample=20

`opb systems` lists each vendor's options. Any OpenRouter model id works (`openai/gpt-5.6-sol`, ...).

Per vendor:

- datalab: one `/api/v1/convert` call at `mode=accurate`, its most accurate, with
  `output_format=html,markdown,chunks` (those the page asks for), cache skipped (`skip_cache`), page
  headers and footers kept (`keep_pageheader_in_output`, `keep_pagefooter_in_output`; the option
  `headers_footers: false` leaves them out, the API's default), image extraction and captions off,
  polled. Blocks are its chunks, with boxes in the page's frame. Cost: stated in cents, recorded in
  dollars;
- models (any OpenRouter id): one chat call per output, each with its own prompt, the page as a PNG
  at high detail, no sampling settings sent. Cost: OpenRouter's `usage.cost` in dollars (plus
  `cost_details.upstream_inference_cost` under BYOK), with tokens. The request body (`llm.request_body`),
  how a reply is read (`llm.classify`, `llm.terminal_error`, `llm.refusal`), its cost (`llm.cost`) and the
  shared attempt loop (`llm.ask`, accepting a pre-fetched batch reply as `first`) are public, so a runner
  that sends the same requests another way (a batch API) follows the same rules;
- reducto: upload the page, then `/parse_async` on r-1, its newest model (`settings.model`; without
  it Reducto runs its legacy pipeline), with tables as html and chunking off, polled. r-1 does the
  legacy agentic passes itself, so they are sent only with `model` legacy (tables at `max`, text
  on). Each block has a `type`, a normalized `bbox` (left, top, width, height) and `content`. html is
  the page content as Reducto returns it, with r-1's figure descriptions as alt text; blocks are the
  blocks. Cost: stated in its credits;
- extend: upload, then a parse run (`parse_performance`, its most accurate engine), polled, with
  its agentic passes on (text and tables, each off by default) and an image converted to PDF at
  high quality (`imageConversionQuality`, default medium). A run that fails with `INTERNAL_ERROR`
  or `OCR_ERROR`, an outage of Extend's, is retried as a 5xx is; another failure reason is the
  file's, and final. Its page content is its blocks joined. Its figure model writes a description
  of each figure as a `<caption>` inside the `<figure>`, with no switch to turn off only that, so
  the description becomes the image's alt text, where every vendor's image descriptions go and the
  scorer treats them alike. Its own tags (`<page_number>`) are unwrapped to their text. Boxes are
  in the page's pixels, with the page size on each block. Cost: stated in its credits;
- llamaparse: the v2 API at `agentic_plus`, its most accurate tier. Its page markdown leaves out
  what it classed as page header and footer and returns them in the page's `header` and `footer`
  fields, so html is header, markdown and footer joined. Blocks are its items' boxes,
  each with a layout label and the span of the item's text it covers, read at every level of the
  item tree (a list's items, a header's lines). Cost: stated in its credits;
- azure: analyze with the prebuilt layout analyzer (api 2025-11-01), at the resource given as the
  `endpoint` option (a setting, so it is in the run's settings and name). Its markdown renders tables
  as html and writes page headers, footers and page numbers in place as comments
  (`<!-- PageHeader: ... -->`), which html unwraps into their text. Blocks are its paragraphs
  (with their `role`), tables and figures, from `source` boxes in the page's unit. Cost: unknown (it
  states pages used);
- mistral: one POST to `/v1/ocr` with the page inline, tables asked for as html, header and footer
  extracted, blocks on and image data not returned (their placeholders are
  dropped; their regions stay in the blocks). Its page markdown leaves tables as placeholders
  (`[tbl-0.html]`) whose html is beside it, and moves header and footer into their own fields, so
  html is header, markdown and footer joined, tables put in place. Blocks are its paragraph blocks,
  typed, with boxes in the page's pixels. Cost: unknown (it states pages processed); and
- tesseract: the floor, plain OCR with no model of the page beyond its characters, run locally at no
  cost. A PDF page is rendered at 300 dpi (pypdfium2); Tesseract detects the page's script itself
  (`--psm 0`) and reads it with that script's model, English when it detects none it has a model
  for, so it is told nothing about the page. Its text is written as html inside `<pre>`, escaped,
  and it gives no layout blocks. It is free, so its cost is recorded as `usd` 0.0. A tesseract that
  exits with an error fails the page as a `SystemFailed` with its stderr. Needs `brew install tesseract tesseract-lang` (or the distribution's tesseract and its script models).
- pdftotext: the text-layer floor, poppler's `pdftotext page.pdf -` run locally at no cost, at its
  documented default (reading order, no `-layout`). It reads the PDF's text layer and does no OCR, so
  an image page, which has none, is an empty page with no call, and so is a scanned PDF page without
  a text layer (a scan with an embedded OCR layer gives that layer's text).
  Its text is written as html inside `<pre>`, escaped, and it gives no layout blocks. It is free
  (`usd` 0.0). License: GPL-2.0-or-later, run as a subprocess. Needs `brew install poppler` (or
  `apt install poppler-utils`).
  Full public run: 2,937/2,937 pages; 0 failures.
- pdftext: Marker's text-layer extractor (`pdftext` 0.7.1, Apache-2.0, no model weights), run locally
  at its defaults (`plain_text_output`: no reading-order sort, line-end hyphens joined). It does no OCR: a
  scanned PDF page without a text layer is empty (a scan with an embedded OCR layer has text), as is an
  image file. Its text is written as html inside `<pre>`, escaped, and it gives no layout blocks. Cost: `usd` 0.0.
  Not a dependency of this package, and it pins `pypdfium2==5.10.1`: `uv pip install pdftext==0.7.1`.
  Full public run: 2,937/2,937 pages; 0 failures.
- markitdown: microsoft/markitdown 0.1.9 (MIT), run locally at no cost at its defaults:
  `MarkItDown().convert(page).markdown`, no LLM client, no Document Intelligence and no plugins. A
  PDF page is its text layer (pdfminer.six, tables through pdfplumber), with no OCR; a scanned PDF
  page without a text layer is empty (a scan with an embedded OCR layer has text). An image page
  gets EXIF metadata only when `exiftool` is installed; otherwise it is empty. The answer records
  whether `exiftool` was available. Conversion runs in a killable process group, bounded by the page
  budget, so timeout also stops an `exiftool` child. The Markdown goes through `markdown.to_html`,
  recorded in `sent` as `derived`; no layout blocks. It is free (`usd` 0.0). Needs
  `pip install 'omni-parse-bench[markitdown]'`.
  Full public run: 2,934/2,937 pages; 3 failed with `PDFKeyError` on malformed PDF streams.

- pdf-inspector: pdf-inspector 1.27.1 (MIT; its OCR models, PP-OCRv6 Small, are Apache-2.0 and fetched at run
  time), run locally on the CPU, as two rows. `pdf-inspector` is its text mode, `process_pdf`: the page's text
  layer as Markdown, no OCR, so a scanned PDF without a text layer is empty (a scan with an embedded OCR
  layer returns that text). `pdf-inspector-ocr` (`ocr: auto`) is its OCR mode, `process_pdf_with_ocr` with the
  package's default `mode=auto`: PP-OCRv6 Small reads pages its native extraction rejects (`force` reads every
  page). OCR needs PDFium (firecrawl/pdfium-rs `native-v7988`, via `PDFIUM_LIB_PATH`) and ONNX Runtime 1.27.0
  (via `ORT_DYLIB_PATH`), and downloads its three model files (about 31 MB) on the first page it routes; the
  package's docs/ocr-runtime.md has the downloads. The vendor API takes PDFs only; for OPB image inputs, this
  adapter decodes and rewrites image inputs as canonical PNGs, then uses `img2pdf` 0.6.3 (LGPL-3.0) to wrap
  them losslessly in one-page PDFs at 150 DPI, preserving decoded pixels and pixel dimensions. RGBA alpha is
  kept in a PDF soft mask. This PDF wrapper is an adapter input conversion
  that differs from passing the vendor a PDF directly. The
  package returns no labeled regions, so html only. html is the Markdown through `markdown.to_html`. Free
  (`usd` 0.0). Needs `pip install 'omni-parse-bench[pdf-inspector]'`.
  Full public run: both rows scored 2,937/2,937 pages with 0 failures; OCR used PP-OCRv6 Small.

- pymupdf4llm: PyMuPDF4LLM 2.1 (PyMuPDF is AGPL-3.0 or Artifex commercial), run locally at no cost at
  the package's defaults, one page at a time (PyMuPDF isn't thread-safe), as two rows: `pymupdf4llm`
  (text layer only, `use_ocr=False`) and `pymupdf4llm-ocr` (`use_ocr=True`). Calls `to_markdown(page)` for
  html and `to_json(page)` for layout boxes. Headers and footers are kept, tables are Markdown, and images
  are neither written nor embedded. OCR is environment-dependent: RapidOCR is used when installed, else
  the `tesseract` binary when available, else OCR is disabled. This adapter installs neither OCR engine;
  each answer records whether each engine was available. Pages without text layers are empty in the text
  row; the OCR row reads them only when an engine is available. The returned `class_list` maps to
  `LABELS` in the adapter as follows. The complete JSON string returned by `to_json` is retained in the page's
  raw call record; the blocks output is derived from the first page's boxes, with table cell text joined by spaces:

  | PyMuPDF4LLM class | OPB label |
  |---|---|
  | `text` | `text` |
  | `title`, `section-header` | `heading` |
  | `list-item` | `list` |
  | `page-header`, `page-footer` | `page_furniture` |
  | `footnote` | `footnote` |
  | `caption` | `caption` |
  | `formula` | `equation` |
  | `table` | `table` |
  | `picture` | `figure` |

  The layout model defines no code, form or key-value class. Layout boxes are normalized to the page frame;
  table cell text is joined with spaces. Needs `pip install 'omni-parse-bench[pymupdf4llm]'`.
  Full public run: each row scored 2,920/2,937 pages, with 17 failures (14 unsupported image formats, 3 form-widget errors); OCR used Tesseract.

- opendataloader: OpenDataLoader PDF 2.5.24 (Apache-2.0, no model weights), run locally on the CPU in the
  default Java engine without the hybrid backend, so it does no OCR. A scan without a text layer and an image
  page are empty; a scan with an embedded OCR layer returns that text. Input PDFs are copied unchanged; image
  inputs are decoded and rewritten as canonical PNGs,
  then losslessly wrapped by `img2pdf` 0.6.3 (LGPL-3.0) in a one-page PDF at 72 DPI (one point per source pixel).
  The image wrapper preserves decoded pixels, dimensions and RGBA alpha; it is an adapter input conversion
  from the vendor's PDF-only input. One Java engine call writes both html and JSON; `html` is the body of the
  vendor html. Blocks map the classes in the [2.5.24 JSON schema](https://github.com/opendataloader-project/opendataloader-pdf/blob/v2.5.24/schema.json)
  to the page frame:

  | OpenDataLoader JSON type | OPB label / handling |
  |---|---|
  | `paragraph` | `text` |
  | `heading` | `heading` |
  | `caption` | `caption` |
  | `table` | `table` (cells joined with spaces) |
  | `list` | `list` (items and nested children joined with spaces) |
  | `image` | `figure` |
  | `header`, `footer` | `page_furniture` (one block from children) |
  | `form field` | `form` |
  | `text block` | container; children become blocks in place |
  | `list item`, `table row`, `table cell` | parts of a list or table; not blocks themselves |

  Import, version lookup, image preparation,
  Java startup and conversion run in a killable process group under the page time budget; a timeout is a
  `SystemTimeout` and kills the JVM child too. Needs `pip install 'omni-parse-bench[opendataloader]'` and
  Java 11 or later.
  Full public run: 2,937/2,937 pages; 0 failures; no OCR (8 first-pass timeouts succeeded on retry).
- opendataloader-hybrid: the same adapter with `hybrid: full`, the vendor's hybrid mode
  ([docs](https://opendataloader.org/docs/hybrid-mode); the vendor says "Maximum accuracy priority" is hybrid and
  `full` skips the engine's triage and sends every page to the backend, its most accurate and slowest setting).
  The Java engine calls the vendor's own `docling-fast` backend (`opendataloader-pdf-hybrid`, a Docling server
  on the CPU) at `base_url` (default `http://localhost:8001`) with `--hybrid docling-fast --hybrid-mode full`,
  and writes the html and JSON from its answer, so scans and image pages get OCR (EasyOCR, the server's
  default) and tables come from Docling's table model. `hybrid: auto` (the vendor's default mode, triage decides
  per page) is a third row, `opendataloader-hybrid-auto`; `hybrid: off` is the row above, unchanged. The
  vendor's fallback to the Java engine on a backend error is left off, so a down backend fails the page. The
  backend's own flags (`--force-ocr`, `--enrich-formula`, the OCR engine) are server settings, not client
  options; `serve/opendataloader-hybrid` runs it at its defaults (`FORCE_OCR=1` and `EXTRA_ARGS` change them).
  Settings and mode are recorded in the request (`hybrid`, `hybrid_mode`). No GPU is needed:

      docker build -t opb-opendataloader-hybrid omni_parse_bench/harness/providers/serve/opendataloader-hybrid
      docker run -p 8001:8001 opb-opendataloader-hybrid
      opb run --config config.yaml --set system.opendataloader.hybrid=full \
          --set system.opendataloader.base_url=http://localhost:8001

  Without Docker, `pip install 'opendataloader-pdf[hybrid]==2.5.24'` and run `opendataloader-pdf-hybrid
  --device cpu` (Docker pins `docling==2.153.0`). The vendor's server has no authentication.
- liteparse: LiteParse 2.21.1 (run-llama/liteparse, Apache-2.0; no model weights), run locally on the CPU, as
  three rows. `liteparse` ("LiteParse") reads the PDF's text layer alone (`ocr_enabled=False`), so a page with
  no text layer is empty. `liteparse-tesseract` ("LiteParse (Tesseract)", `ocr: true`) is the package's OCR
  on, with its Tesseract engine (`ocr_backend="tesseract"`) reading what the text layer lacks, in English (the
  package's default language); the engine is built into the
  package (no `tesseract` binary is needed). `liteparse-ocria-nano` ("LiteParse (ocria-nano)", `ocr: true`,
  `ocr_backend: ocria-nano`) is LiteParse's own OCR and table model package (README, "OCR with ocria-nano": a
  line detector, a script router, four recognizers and LayoutNet, a learned table and layout model; CPU),
  A fourth row, `liteparse-ocria-nano-1.5` ("LiteParse (ocria-nano 1.5)", `ocr: true`, `ocr_backend: ocria-nano-1.5`), is the same backend with the
  OCRia-nano 1.5 model package (1.5.0) and so with its own package, LiteParse 2.23.3: install it in an environment of its own
  (`pip install liteparse==2.23.3`; the `liteparse` extra stays on 2.21.1) and pull `ocria-nano` at revision `333fa66a` of
  `llamaindex/OCRia-nano`. The row refuses a different LiteParse or models that are not 1.5.x. It is kept at 2.23.3 so published v1.1 results stay reproducible (superseded by `liteparse-ocria-nano-1.5.2`).
  A fifth row, `liteparse-ocria-nano-1.5.2` ("LiteParse (ocria-nano 1.5.2)", `ocr: true`, `ocr_backend: ocria-nano-1.5.2`), is the same backend with the
  OCRia-nano 1.5.2 model package and LiteParse 2.26.0: install it in an environment of its own (`pip install liteparse==2.26.0`) and pull `ocria-nano`
  (tag `v1.5.2`, commit `10a92129ae8185c0b46404e72b6130b127465824` of `llamaindex/OCRia-nano`). The row refuses a different LiteParse or models other than 1.5.2.
  Its weights' licence allows evaluation
  and the publishing of results ("Research Purposes").
  enabled by `from liteparse import models; models.pull("ocria-nano")` once and then
  `ocr_backend="ocria-nano"` (its default once pulled). Its documented defaults are kept: pages render at 250
  dpi and `ocr_language` is ignored. The adapter never pulls the models: a machine without them fails before
  any page. Its weights are not Apache-2.0: they are under the OCRia-nano-1 Model License (LlamaIndex; Open
  RAIL-M as modified), installed with them as `LICENSE`. It lists "evaluating or benchmarking the Model, by
  any person or organization, including publishing the results" among its Research Purposes, and bars other
  use by an entity with more than $2M of revenue or funding, or in a Competing Service. The weights are not
  redistributed here and the run's outputs train no model; anyone running the row must accept that license
  for their own use. Settings beyond the package's defaults:
  `output_format="markdown"` and `extract_blocks=True` (the outputs; README "Markdown Output"),
  `keep_headers_footers=True` (a documented option in the README's configuration list; the default strips
  repeated page-band lines and page chrome, and a run's html keeps them), and `ocr_backend` always named (the
  README's default is ocria-nano once pulled, so `"tesseract"` in the first two rows keeps them the same on a
  machine that has pulled it).
  Infrastructure only: parses run in the package's worker pool (`pool_size` the CPU count,
  `parse_timeout=900`, `num_workers=1`; README "Worker Pool and Hard Timeouts"), closed at exit. html is the
  Markdown through `markdown.to_html`; blocks are its layout blocks, labeled by the table above. Free
  (`usd` 0.0). Needs `pip install 'omni-parse-bench[liteparse]'`, and for the third row the pulled models.
  Full public run: LiteParse 2,937/2,937 pages; 0 failures; no OCR.
  Full public run: LiteParse (Tesseract) 2,937/2,937 pages; 0 failures; Tesseract (English) OCR.
  Full public run: LiteParse (ocria-nano) 2,937/2,937 pages; 0 failures; OCRia-nano OCR and table/layout models (8 first-pass timeouts succeeded on retry).

## Serving an open model

Serving and benchmarking are separate. Each open model has a folder, `omni_parse_bench/harness/providers/serve/<model>/`,
that deploys it on any GPU host, and opb then benchmarks it from anywhere, pointed at its URL:

    docker build -t opb-dots-mocr omni_parse_bench/harness/providers/serve/dots-mocr
    docker run --gpus all -p 8001:8001 -v ~/.cache/huggingface:/root/.cache/huggingface opb-dots-mocr
    opb init dots-mocr > dots.yaml
    opb run --config dots.yaml --set system.dots-mocr.base_url=http://<host>:8001

Which model answers is part of the run: the system's `served` option names the weights and their revision
(`opb init` writes the folder's defaults), so another checkpoint is another run. Before any call, opb asks the
server what it serves (its `/served` route; a vLLM alone, its `/v1/models`) and refuses a run whose server
serves something else, so a run folder always names the weights that answered. To serve other weights, start
the folder with `WEIGHTS` and `REVISION` and give the same in `served`.

If nothing listens at `base_url` (the server isn't started, or the address is wrong), the connection is
refused and the run stops before recording anything, with a message naming the address and the model's
folder here. Start the server, or fix the address, and resume the run (`opb resume`). A server that is up
but slow is different: a page it doesn't answer in time is recorded as a timeout, which fails the page and is
tried again with `opb resume <its folder> --retry-failed`.

A folder holds:

- `Dockerfile`: the vendor's environment, pinned: the base image by digest, every Python package by
  version, the vendor's repository at a full commit. apt packages aren't pinned: `poppler-utils` (LightOn,
  olmOCR), `libcairo2` (dots.mocr) and olmOCR's fonts come from the base image's Ubuntu release when the
  image is built, so a later build may get newer ones, which can change how a page is rendered;
- `start.sh`: vLLM with the vendor's flags and the weights WEIGHTS and REVISION name, by default the
  pinned ones opb's numbers come from (`docker run -e WEIGHTS=... -e REVISION=...` serves others), then
  server.py if there is one; one port out, 8001; and
- `server.py`, for a model whose vendor's code takes part in reading a page (loading the file,
  preparing the image, asking, retrying, its pipeline or post-processing): that code, per page,
  behind one route, taking the page file and answering with the vendor's output and the model's raw
  reply.

A server.py stands alone: it imports its vendor's code and what that needs, never omni_parse_bench,
and nothing in omni_parse_bench imports it. So the vendor's code (and its license) stays in its image,
and the adapter that reads the answer needs none of it: a saved answer is read again anywhere.

A server.py takes exactly its `SETTINGS` and refuses any other. Its adapter sends them as its options
(`http.settings`): every option but `base_url`, `model`, `served`, and one the adapter applies itself,
which its field marks `metadata={"local": True}` (hunyuan's `long_edge`, chandra-ocr's
`headers_footers`). A test checks that each adapter sends exactly its server's `SETTINGS`.

A model whose vendor offers only the model, with no code of its own around it (Nanonets-OCR2, OCRia-1), has no
server.py: its port is vLLM's `/v1`, and its adapter asks it directly, through `llm.chat`.

OPB_ENDPOINT_KEY, when the server has it, is required as the bearer token, and opb sends it to any
endpoint but OpenRouter's. A page can take minutes (a vendor's retries, a looping reply), so a server
must hold a request open as long as the call's 900 s, with no proxy in front that cuts requests sooner.
Run opb beside the server, on the same host or network: every page file is sent to it, and many pages
at once over a slow link wait on time the 900 s counts against the model. Send a server no more pages at
once than it reads at once, for the same reason.

## Open-weight models

Each model runs with the defaults its vendor recommends; each adapter's docstring lists where it differs.
Two differences hold for every model, and aren't repeated there: each page has the benchmark's 900 s,
and a picture's contents (a description, a chart's data) become an image's alt text.

| model | provider | serve/ | outputs |
| --- | --- | --- | --- |
| LightOnOCR-3 (4B, 0.8B) | `lightonocr` | `lightonocr` | html, blocks |
| dots.mocr | `dots-mocr` | `dots-mocr` | html, blocks |
| Unlimited-OCR | `unlimited-ocr` | `unlimited-ocr` | html, blocks |
| Unlimited-OCR 2 | `unlimited-ocr-2` | `unlimited-ocr-2` | html, blocks |
| Infinity-Parser2 (Pro, Flash) | `infinity-parser2` | `infinity-parser2` | html, blocks |
| chandra-ocr-2 | `chandra-ocr` | `chandra-ocr` | html, markdown, blocks |
| olmOCR-2 | `olmocr` | `olmocr` | html |
| OvisOCR | `ovisocr` | `ovisocr` | html |
| OvisOCR2 | `ovisocr2` | `ovisocr2` | html |
| OvisOCR3 | `ovisocr3` | `ovisocr3` | html, blocks |
| HunyuanOCR-1.5 | `hunyuan-ocr` | `hunyuan-ocr` | html, blocks |
| DeepSeek-OCR-2 | `deepseek-ocr` | `deepseek-ocr` | html, blocks |
| Surya OCR 2 | `surya-ocr` | `surya-ocr` | html, blocks |
| Surya OCR 2.5 | `surya-ocr-2.5` | `surya-ocr-2.5` | html, blocks |
| MinerU2.5-Pro | `mineru` | `mineru` | html, blocks |
| MonkeyOCR | `monkeyocr` | `monkeyocr` | html, blocks |
| GLM-OCR | `glm-ocr` | `glm-ocr` | html, blocks |
| PaddleOCR-VL-1.6, -1.8 | `paddleocr-vl` | `paddleocr-vl` | html, blocks |
| PP-StructureV3 | `pp-structurev3` | `pp-structurev3` | html, blocks |
| Indra OCR | `indra-ocr` | `indra-ocr` | html, blocks |
| Docling | `docling` | `docling` | html, blocks |
| Docling (formula) | `docling-formula` | `docling` | html, blocks |
| Granite Docling V2 2B | `granite-docling` | `granite-docling` | html, blocks |
| Nanonets-OCR2-3B | `nanonets-ocr` | `nanonets-ocr` | html |
| OCRia-1 | `ocria-1` | `ocria-1` | html, blocks (with `layout`) |
| Nemotron 3.5 Parse | `nemotron-parse` | `nemotron-parse` | html, blocks |
| MiniCPM-OCR 1.0 | `minicpm-ocr` | `minicpm-ocr` | html, markdown, blocks |
| OXR-1.0 | `oxr` | `oxr` | html, markdown, blocks |

olmOCR-2, Nanonets-OCR2, OvisOCR and OvisOCR2 return no layout, so they have no blocks. OCRia-1 has blocks only
with its `layout` option, from the box server beside its vLLM (see OCRia-1 below). OvisOCR3 gets html
from its markdown prompt and blocks from its structured one: two calls a page. Indra OCR uses `indra-ocr==1.2.0`,
which enables math by default; optional word boxes are off because OPB consumes block boxes. Its ten block classes
are unchanged. It runs on CPU (ONNX Runtime), without `--gpus`; its server reads pages in one worker process per core.
Full public run: 2,937/2,937 pages, 0 failures; 78.8 headline (68.0 text, 75.8 tables, 92.6 layout), graded with
released OPB 1.7.0 on dataset revision `d70182b9`.
Docling (the `docling` package's standard PDF pipeline) is not one model but a pipeline of several; it runs on
Docling's default device, the GPU when there is one (`docker run --gpus all`) and the CPU without `--gpus`; its html
is the document's own `export_to_html` (headers and footers kept), and its picture and formula items are not read
by default (a formula is exported as "Formula not decoded").
Full public run: 2,937/2,937 pages, 0 failures; 64.5 headline (39.1 text, 63.8 tables, 90.6 layout); GPU, B200, `auto` device; released OPB 1.7.0; OCR: RapidOCR (Docling's `auto` choice in this image).
The `docling-formula` row is the same pipeline with one option changed, `do_formula_enrichment=True`: each formula
item is read as LaTeX by docling-project/CodeFormulaV2 (pinned revision `ecedbe11`, cdla-permissive-2.0), and the
adapter reads the HTML export's TeX annotation (`encoding="TeX"`) as `application/x-tex`. The same image serves
both rows. The server runs the formula stage without PyTorch's cuDNN attention: cuDNN builds a new plan for each
new decode shape, which made a page of formulas take minutes on a B200; with it off (flash or memory-efficient
attention) a page takes seconds, and a formula's LaTeX can differ by a few characters from the cuDNN path.
Full public run: 2,937/2,937 pages, 0 failures; 66.9 headline (46.4 text, 63.8 tables, 90.6 layout); GPU, B200, `auto` device; released OPB 1.7.0; OCR: RapidOCR, as the `docling` row.
Granite Docling V2 2B (`ibm-granite/granite-docling-v2-2b@1188de9c`, Apache-2.0) is run as its model card runs it: vLLM's
transformers backend with the card's server command (32768-token context, one image a prompt, multi-token-prediction
drafting of 3 tokens, which leaves the output unchanged), the `<doclang>` prompt, temperature 0.0, at most 16384 tokens,
special tokens kept, and a PDF's first page rendered at 144 DPI. The model writes DocLang (the successor of the DocTags of
SmolDocling and Granite-Docling 258M), which the server converts with docling-core 2.109.0: `DocLangDocDeserializer` to a
`DoclingDocument`, then its own `export_to_html`. The blocks are the document's items, their boxes the model's own
(512 by 512 grid) divided by the page's size, with Docling's label table (below). An empty `<doclang></doclang>` is a blank
page. No vLLM release has the model's drafter, and vLLM 0.34.0 requires transformers below the 5.23.0 the model needs, so the
image installs one vLLM nightly wheel by commit (0.35.0rc1.dev373, `74cb1dba2`). vLLM no longer builds CUDA 12 wheels, so
the image is CUDA 13 with NVIDIA's `cuda-compat-13-0` package, which `start.sh` uses when the host driver is older (a CUDA
12.9 driver on a B200). The card's `--api-server-count 8` is `API_SERVER_COUNT`, for hosts with fewer than its 32 cores.
PaddleOCR-VL is PaddleOCR's `PaddleOCRVL` pipeline (a layout model, then the 0.9B VLM per block through vLLM), and
its server serves one of two checkpoints, chosen by its `WEIGHTS` (`docker run -e WEIGHTS=...`) and named by the
`served` option, as Infinity-Parser2's is. The default is 1.6 (`PaddlePaddle/PaddleOCR-VL-1.6@c5630aba`: paddleocr
3.7.0, `pipeline_version` v1.6, layout PP-DocLayoutV3). `PaddlePaddle/PaddleOCR-VL-1.8@ca6cbfe0` runs in a second
environment of the same image: paddleocr 3.8.0, `pipeline_version` v1.8 and layout PP-DocLayoutV4 (the model card's
`paddleocr doc_parser --pipeline_version v1.8 --vl_rec_backend vllm-server`), with layout deformation correction
on (`use_layout_deform`, off by default; the card's page-level benchmarks use it, and block boxes stay in the
page's own frame). vLLM is 0.31.0 for both (the card's own image has 0.19.0), with the card's flags; the request's
`sent` records the pipeline (`PaddleOCRVL v1.8 (paddleocr 3.8.0)`), layout and `use_layout_deform`. Set
`system.paddleocr-vl.served` to `{weights: PaddlePaddle/PaddleOCR-VL-1.8, revision: ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f}`
for the 1.8 row.
PP-StructureV3 (PaddleOCR's `PPStructureV3` pipeline of several models, at its defaults) runs on the CPU by default,
slowly (a page with formulas can take minutes), and on a GPU where its server's `DEVICE` says so; its markdown
keeps every block (`markdown_ignore_labels=[]`), and its boxes are turned back from the upright page onto the page as sent.
Full public run: 2,935/2,937 pages; 2 failed (HTTP 500 from the server); 59.2 headline (55.8 text, 48.5 tables, 73.2 layout), graded with released OPB 1.7.0 on dataset revision `24e3ef4d2aa1718e622d357db7f6d0d10742c93d`, from a reread of the saved answers with the fixed label map (`vision_footnote` is a footnote). The run used one H100 with `DEVICE=gpu:0` and the paddlepaddle-gpu 3.2.2 cu126 wheel (CUDA 12.6), installed on the host rather than from `Dockerfile.gpu`, which was not built for it; the CPU image's wheel is the same 3.2.2 version, but a CPU run can differ slightly in text (floating point: 30 to 50% of blocks differ, html similarity 0.981 to 0.999), so it need not reproduce 59.2 exactly. Four servers on one H100 ran out of CUDA memory after about 2,400 pages and answered HTTP 500: use fewer (three untested) and restart a server that does.

Their labels (LightOn's table is above):

chandra-ocr-2 (`providers/chandra_ocr.py`):

| chandra-ocr-2 label | label |
| --- | --- |
| Text, Table-Of-Contents, Bibliography | text |
| Section-Header | heading |
| Page-Header, Page-Footer | page_furniture |
| List-Group | list |
| Caption | caption |
| Footnote | footnote |
| Equation-Block | equation |
| Code-Block | code |
| Table | table |
| Form | form |
| Image, Figure, Picture, Diagram, Chemical-Block, Complex-Block | figure |

dots.mocr (`providers/dots.py`):

| dots.mocr label | label |
| --- | --- |
| Text | text |
| Title, Section-header | heading |
| Page-header, Page-footer | page_furniture |
| List-item | list |
| Caption | caption |
| Footnote | footnote |
| Formula | equation |
| Table | table |
| Picture | figure |

Unlimited-OCR (`providers/unlimited.py`):

| Unlimited-OCR label | label |
| --- | --- |
| text, aside_text, ref_text | text |
| title, sub_title | heading |
| header, footer, page_number | page_furniture |
| list | list |
| image_caption, table_caption, caption | caption |
| footnote, table_footnote, image_footnote, page_footnote | footnote |
| equation | equation |
| code, algorithm | code |
| table | table |
| image, chart | figure |

OvisOCR3 (`providers/ovisocr3.py`; the categories of its structured prompt, PP-DocLayout's list, mapped as
PaddleOCR-VL's are):

| OvisOCR3 category | label |
| --- | --- |
| text, abstract, content, reference_content, aside_text, vertical_text | text |
| paragraph_title, doc_title | heading |
| header, footer, number | page_furniture |
| figure_title | caption |
| footnote, vision_footnote | footnote |
| display_formula, inline_formula, formula_number | equation |
| algorithm | code |
| table | table |
| image, chart, seal, header_image, footer_image | figure |

Unlimited-OCR 2 (`providers/unlimited_ocr2.py`): Unlimited-OCR's labels, with a `cross_` or `append_` prefix
(a block continued across pages or columns) dropped, and:

| Unlimited-OCR 2 label | label |
| --- | --- |
| figure, picture, seal | figure |
| other | text |

Infinity-Parser2 (`providers/infinity.py`):

| Infinity-Parser2 label | label |
| --- | --- |
| text | text |
| title | heading |
| header, footer | page_furniture |
| figure_caption, table_caption, formula_caption, table_text | caption |
| figure_footnote, table_footnote, page_footnote | footnote |
| formula | equation |
| table | table |
| form, label | form |
| figure, signature | figure |

MinerU2.5-Pro (`providers/mineru.py`):

| MinerU2.5-Pro label | label |
| --- | --- |
| text, aside_text, ref_text, index, phonetic, unknown | text |
| title, doc_title, paragraph_title | heading |
| header, footer, page_number | page_furniture |
| list, list_item | list |
| caption, table_caption, image_caption, code_caption | caption |
| footnote, table_footnote, image_footnote, page_footnote | footnote |
| equation, equation_block, formula_number | equation |
| code, algorithm | code |
| table | table |
| image, chart, image_block | figure |

MonkeyOCR-pro-3B (`providers/monkeyocr.py`):

| MonkeyOCR block type | label |
| --- | --- |
| text, index | text |
| title | heading |
| list | list |
| interline_equation | equation |
| image_body | figure |
| image_caption, table_caption | caption |
| image_footnote, table_footnote | footnote |
| table_body | table |
| header, footer, number | page_furniture |
| header_image, footer_image, seal | figure |
| formula_number | equation |

It runs with `--pred-abandon`, so the regions its layout model abandons (the last three rows, PP-DocLayoutV2's labels) are
read; the server restores each one's label, as the middle JSON turns them into plain text blocks.

Full public run: 2,923/2,937 pages; 14 failed (the `realdoc_pages-images_*` pages are WebP files stored as `.png` in public v1.0, which MonkeyOCR's PyMuPDF loader cannot open; they count as failures); no separate OCR engine; 79.9 headline (70.3 text, 79.6 tables, 89.8 layout), graded with released OPB 1.7.0, dataset revision `24e3ef4d2aa1718e622d357db7f6d0d10742c93d`, on one H100 (the server does not support B200).

GLM-OCR (`providers/glm_ocr.py`):

| GLM-OCR label | label |
| --- | --- |
| text, abstract, content, reference_content, reference, vertical_text, aside_text | text |
| doc_title, paragraph_title | heading |
| header, footer, number | page_furniture |
| figure_title | caption |
| footnote, vision_footnote | footnote |
| display_formula, inline_formula, formula_number | equation |
| algorithm | code |
| table | table |
| image, chart, seal, header_image, footer_image | figure |

PaddleOCR-VL-1.6 and -1.8 (`providers/paddleocr_vl.py`; PP-DocLayoutV3 and V4 have the same 25 types):

| PaddleOCR-VL label | label |
| --- | --- |
| text, abstract, content, reference, reference_content, aside_text, vertical_text | text |
| paragraph_title, doc_title | heading |
| header, footer, number | page_furniture |
| figure_title | caption |
| footnote, vision_footnote | footnote |
| display_formula, inline_formula, formula_number | equation |
| algorithm | code |
| table | table |
| image, chart, seal, header_image, footer_image | figure |

DeepSeek-OCR-2 (`providers/deepseek_ocr.py`):

| DeepSeek-OCR-2 label | label |
| --- | --- |
| text, aside_text, ref_text | text |
| title, sub_title | heading |
| header, footer, page_number | page_furniture |
| list | list |
| image_caption, table_caption, caption, figure_title | caption |
| footnote, table_footnote, image_footnote, page_footnote | footnote |
| equation, formula_number | equation |
| code, algorithm | code |
| table | table |
| image, chart | figure |

HunyuanOCR (`providers/hunyuan.py`):

| HunyuanOCR label | label |
| --- | --- |
| paragraph, paragraph_span, para, text, abstract, reference, aside_text, table_of_contents, content, none, partial_para | text |
| doc_title, title, para_title, section_title, sub_title, heading | heading |
| header, footer, page, page_number, page_header, page_footer, watermark | page_furniture |
| list, list_item | list |
| figure_title, table_title, chart_title, caption, figure_caption, table_caption, table_header_note, table_both | caption |
| footnote, table_footnote, page_footnote, figure_footnote, table_footer_note | footnote |
| formula, equation, formula_number | equation |
| code, algorithm | code |
| table | table |
| checkbox, check, box, radio_button, radio_button_span, form | form |
| figure, chart, image, seal, stamp, signature, algorithm_chart | figure |

Surya OCR 2 (`providers/surya_ocr.py`):

| Surya OCR 2 label | label |
| --- | --- |
| Text, TableOfContents, Bibliography | text |
| SectionHeader | heading |
| PageHeader, PageFooter | page_furniture |
| ListGroup | list |
| Caption | caption |
| Footnote | footnote |
| Equation | equation |
| Code | code |
| Table | table |
| Form | form |
| Picture, Figure, Diagram, ChemicalBlock | figure |

Surya OCR 2.5 (`providers/surya_ocr25.py`): Surya OCR 2's labels.

Indra OCR (`providers/indra_ocr.py`):

| Indra OCR label | label |
| --- | --- |
| Text, Table-Of-Contents | text |
| Section-Header | heading |
| Page-Header, Page-Footer | page_furniture |
| List-Group | list |
| Caption | caption |
| Footnote | footnote |
| Table | table |
| Form | form |

Docling (`providers/docling.py`; its `DocItemLabel`s, which Granite Docling's blocks use too). A label with no clear view label is left out of the
blocks (`DROPPED`), and stays in the html; a test checks that every label the package has is in one list or the other:

| Docling label | label |
| --- | --- |
| text, paragraph, reference, handwritten_text, document_index | text |
| title, section_header | heading |
| page_header, page_footer | page_furniture |
| list_item | list |
| caption | caption |
| footnote | footnote |
| formula | equation |
| code | code |
| table | table |
| form, key_value_region, checkbox_selected, checkbox_unselected | form |
| picture, chart | figure |
| (dropped) grading_scale, empty_value, field_region, field_heading, field_item, field_key, field_value, field_hint, marker, track | none |

PP-StructureV3 (`providers/pp_structurev3.py`; the labels of its layout model PP-DocLayout_plus-L, mapped as
PaddleOCR-VL's are; every label the model has is in the table):

| PP-StructureV3 label | label |
| --- | --- |
| text, abstract, content, reference, reference_content, aside_text | text |
| paragraph_title, doc_title | heading |
| header, footer, number | page_furniture |
| figure_title | caption |
| footnote | footnote |
| formula, formula_number | equation |
| algorithm | code |
| table | table |
| image, chart, seal | figure |

Nemotron 3.5 Parse (`providers/nemotron_parse.py`; its class tokens, and Chart):

| Nemotron 3.5 Parse class | label |
| --- | --- |
| Text, TOC, Bibliography | text |
| Title, Section-header | heading |
| Page-header, Page-footer | page_furniture |
| List-item | list |
| Caption | caption |
| Footnote | footnote |
| Formula | equation |
| Code | code |
| Table | table |
| Picture, Chart | figure |

Full public run: 2,937 pages, 31 failed with the client's `GenerationError` at the token limit; 82.3 headline
(73.7 text, 82.7 tables, 90.5 layout), released OPB 1.7.0, on an H100, run
`nemotron-parse-20261126-200314-b310`, dataset revision `24e3ef4d2aa1718e622d357db7f6d0d10742c93d`.

MiniCPM-OCR 1.0 (`providers/minicpm_ocr.py`):

| MiniCPM-OCR 1.0 label | label |
| --- | --- |
| abstract, content, reference, reference_content, text, vertical_text, aside_text | text |
| doc_title, paragraph_title | heading |
| header, footer, number | page_furniture |
| figure_title | caption |
| footnote, vision_footnote | footnote |
| display_formula, inline_formula, formula_number | equation |
| algorithm | code |
| table | table |
| chart, seal, image, header_image, footer_image | figure |

OXR-1.0 (`providers/oxr.py`; the types of SoMark's API, `oxr/pipeline/models.py`):

| OXR-1.0 label | label |
| --- | --- |
| Text | text |
| Title | heading |
| Page-header, Page-footer | page_furniture |
| Caption | caption |
| Footnote | footnote |
| Formula, Chemical Equation | equation |
| Code Block | code |
| Table | table |
| Picture, Stamp, Chemical Structure | figure |

## What differs between vendors, by necessity

- The models get the page as a PNG, a PDF rendered with pdfium or an image shrunk, at most 2048 px
  on its long edge (about 186 DPI for a letter page); the vendors get the original file
  (Tesseract, run locally, a 300 dpi render);
- Datalab and LlamaParse are told not to answer from a cache (`skip_cache`, `disable_cache`); the
  others have no such switch or don't document one. Without it, LlamaParse returns its earlier job
  for a file it has seen, so neither the output nor the time would be this run's; and
- the models' prompts say what to write (a page's text as HTML, checkboxes as glyphs, math as
  LaTeX); a vendor is asked for its format with its options only. A prompt is the model's input, so
  this is the fair equivalent of a vendor's settings, and every prompt is in `llm.py` and its digest
  in the run's name.

## Every adapter: fetch, then parse

`send` returns the vendor's answer as received, and `parse` reads the outputs from it. Every answer
is saved in the run's records (`raw`), even when parsing it fails. `parse` says on purpose when an
answer is the vendor's failure, and every adapter writes it the same way:

- an answer that holds no usable page (no chunks, no markdown, a page the vendor marked failed, a reply
  that didn't finish) raises `SystemFailed` with a message saying what was missing;
- the vendor's own structures (a job's chunks, a page's markdown) are read inside `adapter.reading`, so
  a malformed one is the vendor's failure too;
- in either case the page is recorded as `Unreadable`, which fails the page and keeps the message and its
  traceback, so the record says what couldn't be read; it is never scored as an empty page;
- `blocks` are read apart from the page, inside `reading` within a `try` that leaves them out: a
  malformed block, or a block type the adapter's `LABELS` lacks, fails the page's blocks output only;
  its html is still graded. A key missing from our own model server's answer (`completion`, `text`,
  `markdown`, `blocks`) is a bug, not a malformed block; and
- anything else `parse` raises is a bug in it: the run stops, the answer is kept unread, and the same
  command reads it again after the fix.

A fix to a `parse` that gave wrong outputs without raising reaches a finished run with `opb reread
RUN_DIR` (`Benchmark.reread(folder, system)`), and never needs the vendor again; grade the run again
afterwards. What happens in every other case is
omni-bench-core's rules ([the table](https://github.com/datalab-to/omni-bench-core/blob/main/OVERVIEW.md#the-rules)). `--retry-failed` predicts again only
the pages whose failure may not recur: a timeout, an outage, a 429 or 5xx; never a 400 or a vendor's
answer.

### Xiaomi-OCR-0

`xiaomi_ocr` serves [Xiaomi-OCR-0](https://huggingface.co/xiaomi-research/Xiaomi-OCR-0),
873,438,784 parameters (BF16), through its whole-page document prompt. Build and run
`omni_parse_bench/harness/providers/serve/xiaomi_ocr/`, then `opb init xiaomi_ocr`.
The adapter produces `html` only: text and tables can be scored; layout is unsupported,
so it has no headline score. This is separate from the vendor's two-stage layout pipeline.

The checkpoint and vendor post-processing are pinned. The server sends the vendor's
prompt before the image with thinking off, temperature 0, top_p 0.8, presence penalty 0,
repetition penalty 1 and 16,384 output tokens. Vendor `finalize_document` trims repeated
tails, normalizes math delimiters, and converts OTSL tables to HTML, including merged
cells. The raw completion is retained. The optional vendor repetition retry is off.
The prompt explicitly ignores headers and footers; it is preserved verbatim.

Runtime differences: vLLM is pinned at 0.22.1 with bf16 enforced; on Blackwell its vision
encoder uses TORCH_SDPA to avoid the CuTe compilation failure seen with the existing
Qwen3.5 providers. Input uses opb's RGB PNG at a 2048-pixel long edge (Pillow's default
BICUBIC thumbnail rather than the vendor's LANCZOS; PDFs are rendered by opb).
The server allows 900 seconds per inference request, versus the vendor CLI's default 600.
No benchmark score has been measured for this provider yet.

### OCRia-1

`ocria-1` serves [OCRia-1](https://huggingface.co/llamaindex/OCRia-1) by LlamaIndex (a 4B model
fine-tuned from Qwen3.5-4B; 5.17 billion parameters in BF16, about 10.3 GB of weights), pinned at
revision `489f5fa`. Build and run `omni_parse_bench/harness/providers/serve/ocria-1/`, then
`opb init ocria-1`. It is vLLM alone, as the model card runs it (`--max-model-len 32768`, one image per
prompt); the card asks for vLLM 0.30 or later with `nvcc`, which the pinned `vllm/vllm-openai:v0.30.0`
image has. Plan for one 24 GB GPU at least (weights, the 32,768-token context and the image tokens of a
page at the model card's 4.1-megapixel image cap).

Each page is one call: a PDF rendered at 300 DPI and scaled down to the model card's 4.1-megapixel image cap (an
image file is only scaled down), the card's `prompt.txt` (downloaded from the pinned revision at run time, its sha256 checked, not stored in this repository) as the system message, no user text, thinking
off, temperature 0, at most 24,576 tokens. The reply is Markdown with tables in HTML and the model's own
tags: `<page_header>`, `<page_footer>`, `<watermark>` and `<page_number>` stay in the page as text, in
place, and `![label: description]` becomes an image whose alt text is `label: description`.

By default the adapter produces `html` only. With `--set system.ocria-1.layout=true` it also produces
`blocks` from the card's layout boxes ("Layout boxes (experimental)"). The model writes no layout: a
separate package of the model repository, `ocria_grounding`, places the answer on the page after
generation. Docling's Heron detector
([docling-project/docling-layout-heron](https://huggingface.co/docling-project/docling-layout-heron),
Apache-2.0, pinned at `8f39ad3`) finds the regions, and each word of the answer goes to the region holding
it. On a PDF page with a text layer the word's position is its box in that layer; on a scanned PDF without
one or an image, it comes from a second, teacher-forced pass of the same weights under Transformers 5.22.2,
from where the model looked while writing the word, and is rougher. The second pass needs its own GPU
process. `serve/ocria-1/boxes.sh` runs it in the same image, on port 8100:

    docker run --gpus all -p 8100:8100 -v ~/.cache/huggingface:/root/.cache/huggingface \
        --entrypoint bash opb-ocria-1 /srv/boxes.sh
    opb run --config config.yaml --set system.ocria-1.layout=true \
        --set system.ocria-1.grounding_url=http://localhost:8100

After the chat call, opb sends the box server the exact page image the answer was generated from, the raw
answer and, for a PDF, the page itself. The server reads the text-layer words with the package's own
`page_words` at 300 DPI and scales them by the 4.1-megapixel resize, then runs `ground_layout` with the
default ("accurate-layout") method, as the card's `examples/serve_boxes.py` does. The server loads the weights,
the package and `prompt.txt` from the pinned revision, and Heron from its own pinned revision. Every answer
names them, and a server that loaded others stops the run. Each item becomes a block: its box divided
by the image's size, its markdown as plain text, and its type mapped as Docling's labels are:

| OCRia-1 layout item type | label |
| --- | --- |
| Text, Document Index | text |
| Title, Section-header | heading |
| Page-header, Page-footer | page_furniture |
| List-item | list |
| Caption | caption |
| Footnote | footnote |
| Formula | equation |
| Code | code |
| Table | table |
| Form, Key-Value Region | form |
| Picture | figure |

The package drops Heron's checkboxes. Items with no area are left out. A box server that fails (a 5xx or a
timeout, asked twice within the page's budget) fails the page's blocks alone; its html stands. An
address that answers 4xx is no box server and stops the run. One box server runs one page
at a time; for throughput, run several, one port each, and give them all, comma-separated, in
`grounding_url`: pages take them in turn.

License: the OCRia-1 Model and Code License, a modified OpenRAIL-M, not open source. Its Research
Purposes include "evaluating or benchmarking the Model, by any person or organization, including
publishing the results". Section 7 asks for credit to LlamaIndex, a link to the model and the license
(huggingface.co/llamaindex/OCRia-1/blob/main/LICENSE); this repository holds no weights or model code.
Other uses of the model or its output are restricted by revenue, funding and competing-service terms, and
its output may not train another model except for Research Purposes.
Full public run: 2,937/2,937 pages, 0 failures; 87.1 headline (82.7 text, 84.9 tables, 93.8 layout), graded with released OPB 1.7.0 from `ocria-1-grounded-20261126-150502` (B200; HTML-only text/table scores unchanged).
