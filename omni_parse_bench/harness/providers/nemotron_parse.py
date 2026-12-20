"""Nemotron 3.5 Parse (nvidia/Nemotron-3.5-Parse), served from providers/serve/nemotron-parse/ on a GPU
host."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import Any, ClassVar

from ...reading import views
from .. import markdown
from omni_bench_core import adapter

from .. import contract, errors, http, layout
from ..adapter import Served
from . import llm

SUPPORTS = frozenset({"html", "blocks"})
WEIGHTS = "nvidia/Nemotron-3.5-Parse@62cb1e4ba153d113ff64aaf2be6e068c377cf53c"
MODES = ("single", "double", "triple")
# The model's class tokens (its tokenizer's <class_*> entries, and <class_Chart>) onto views.LABELS, as
# the Datalab types of the same names map.
LABELS = {
    "Text": "text",
    "TOC": "text",
    "Bibliography": "text",
    "Title": "heading",
    "Section-header": "heading",
    "Page-header": "page_furniture",
    "Page-footer": "page_furniture",
    "List-item": "list",
    "Caption": "caption",
    "Footnote": "footnote",
    "Formula": "equation",
    "Code": "code",
    "Table": "table",
    "Picture": "figure",
    "Chart": "figure",
}
PICTURES = frozenset({"Picture", "Chart"})


@dataclasses.dataclass(frozen=True)
class NemotronParse(Served):
    """Where the Nemotron Parse server (serve/nemotron-parse/) answers, the client's mode, and the sampling of
    its full-page request (the client's defaults).

    Run as NVIDIA's own client runs it (the `nemotron_parse` package in the model repository at revision
    62cb1e4, release 3.5.0.post7: `nemotron_parse.inference.DocumentParser`). Steps 3 and 4 run on the server
    (serve/nemotron-parse/server.py); steps 1, 2 and 5 run here, with no vendor code.

    How a page is processed:

      1. Input loading        the LLM adapter's PNG, its long edge at most 2048 px: the client takes images
                              only (its CLI: "Render PDF pages to images before calling it"), so the page is
                              rendered as for every model without a renderer of its own.
      2. Image preprocessing  the model's own image processor, in vLLM (NaViT packing, at most 1664 x 2048).
      3. Model inference      vLLM 0.26.0 (the reference serving contract) with the model card's flags and
                              its plugin's one-token MTP; the client's `parse` in mode `triple` with
                              `triple_regions="union"` (full page, a separate detection request, then the
                              union of their Table/Chart regions parsed as crops): NVIDIA's published
                              ParseBench configuration, as described by the model README at revision
                              62cb1e4 and its `nemotron_parse_3_5_sdk` pipeline. The client's own default is
                              `single`, its fastest mode. The default prompt is
                              `</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>`
                              and sampling uses the client's defaults: full-page and detection temperature
                              0.2, crop temperature 0.1, top_k 50, top_p 1.0, repetition penalty 1.05 for
                              full page/detection and 1.0 for crops, seed 0, at most 8744 tokens (4096 for
                              detection). NVIDIA's ParseBench run used seed 20261012. `single` and `double`
                              remain available; single sends only the full-page request. A reply cut at the
                              token limit, empty, or failed raises the client's `GenerationError`, and the
                              page has no output, as the client returns none (its default, strict).
      4. Vendor output parsing  the client's `postprocess_document` at its default options: blocks in
                              model order, each with its class, a box normalized to the image, its text and
                              its rendered content (tables as HTML, header rows inferred), and the page's
                              markdown.
      5. Mapping to opb outputs  html is the blocks' rendered contents in order, as the client's markdown
                              joins them (a Title as `#`, a Section-header as `##`), except that a Picture's
                              or a Chart's content (the text in the picture, a chart's data table) becomes
                              an image's alt text, as for every system. blocks are the blocks, each class
                              from LABELS, the box as given (0 to 1).

    Differences from the vendor:

      - picture and chart contents are alt text, as for every system (the client's markdown has them inline);
      - each page has the benchmark's 900 s.

        docker build -t opb-nemotron-parse omni_parse_bench/harness/providers/serve/nemotron-parse
        docker run --gpus all -p 8001:8001 opb-nemotron-parse
        opb init nemotron-parse > config.yaml
        opb run --config config.yaml --set system.nemotron-parse.base_url=http://localhost:8001 \\
            --set rows.sample=20

    OPB_ENDPOINT_KEY, if set, is sent as the bearer token the server requires.
    """

    base_url: str = "http://127.0.0.1:8001"
    served: dict[str, Any] = dataclasses.field(
        default_factory=lambda: {
            "weights": "nvidia/Nemotron-3.5-Parse",
            "revision": "62cb1e4ba153d113ff64aaf2be6e068c377cf53c",
        },
        metadata={"help": "the weights its server serves and their revision; by default its start.sh's"},
    )
    mode: str = dataclasses.field(
        default="triple",
        metadata={
            "choices": list(MODES),
            "help": "triple (NVIDIA's ParseBench setting): full page, detection, and Table/Chart "
            "crops; double: "
            "full page and its own Table/Chart crops; single: one full-page request",
        },
    )
    temperature: float = 0.2
    top_k: int = dataclasses.field(default=50, metadata={"help": "sample from the k likeliest tokens only"})
    top_p: float = 1.0
    repetition_penalty: float = 1.05
    seed: int = dataclasses.field(default=0, metadata={"help": "the sampling seed"})
    max_tokens: int = 8744
    long_edge: int = dataclasses.field(default=llm.LONG_EDGE, metadata={"local": True})

    name: ClassVar[str] = "nemotron-parse"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    ENV: ClassVar[str] = http.ENDPOINT_KEY
    SERVE: ClassVar[str | None] = "nemotron-parse"

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}, not {self.mode!r}")

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: NemotronParse) -> list[contract.Request]:
    """One call answers every output."""
    if not wants:
        return []
    sent = {
        "weights": WEIGHTS,
        "client": "nemotron_parse.inference.DocumentParser (3.5.0.post7)",
        "settings": http.settings(config),
        "triple_regions": "union",
        "merge_policy": "alternatives",
        "postprocess": "PostprocessOptions() defaults",
        "page": "llm png",
    }
    return [contract.Request(frozenset(wants) & SUPPORTS, sent)]


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: NemotronParse
) -> contract.Call:
    # Note: the client takes images only, so the page goes as opb's PNG, in the body every server takes.
    body = {
        "page": base64.b64encode(llm.image(page, config.long_edge)).decode("ascii"),
        "suffix": ".png",
        "settings": http.settings(config),
    }
    raw = http.parse(config, page, timeout, body=body)
    with adapter.reading("the server's answer"):
        failed, cost = raw.get("error"), llm.tokens(raw.get("responses") or [])
    if failed and not blank(raw):
        # Note: the client's GenerationError (cut at its token limit, empty, or failed): the client
        # returns no document, so the page has none; the reply is kept in the record.
        raise errors.SystemFailed(
            f"the client returned no document: {failed}"[:300], status=200, body=json.dumps(raw), cost=cost
        )
    return contract.Call(raw, cost=cost)


def blank(raw: dict) -> bool:
    """Whether the client's GenerationError is an empty full-page reply that finished: a blank page, a valid
    answer, as for every other model. The client raises the same error for a reply cut at its token limit or
    a failed request, and those stay failures; so does an empty detection or crop reply, which follows a full
    page with text."""
    r = raw.get("response") or {}
    finished = not r.get("error") and r.get("finish_reason") in (None, "stop", "eos")
    empty = isinstance(r.get("raw_out"), str) and not r["raw_out"].strip()
    return raw.get("stage") == "fullpage" and finished and empty


def _plain(content: str) -> str:
    return " ".join(views.text(markdown.to_html(content)).split())


def page_markdown(doc: dict) -> str:
    """The page as markdown: each block's rendered content in model order, a picture's or a chart's as
    an image's alt text. A reply with no blocks is the client's markdown as it is."""
    blocks = doc.get("blocks") or []
    if not blocks:
        return doc.get("markdown") or ""
    parts = []
    for b in blocks:
        content = (b.get("content") or "").replace("<tbc>", "").strip()
        if not content:
            continue
        cls = b.get("class")
        if cls in PICTURES:
            parts.append(markdown.alt(markdown.to_html(content)))
        elif cls == "Title" and not content.startswith("#"):
            parts.append(f"# {content}")
        elif cls == "Section-header" and not content.startswith("#"):
            parts.append(f"## {content}")
        else:
            parts.append(content)
    return "\n\n".join(parts)


def parse(raw: dict, request: contract.Request, config: NemotronParse | None = None) -> tuple[dict, dict]:
    """The client's document as the page and as blocks. A class LABELS lacks fails the blocks only."""
    if "document" not in raw and blank(raw):
        return llm.blank(request)
    doc = raw["document"]
    outputs, errs = {}, {}
    if "html" in request.outputs:
        outputs["html"] = markdown.to_html(page_markdown(doc))
    if "blocks" in request.outputs:
        try:
            outputs["blocks"] = [
                layout.block(
                    layout.label(LABELS, b["class"]), b["bbox"], (1, 1), _plain(b.get("content") or "")
                )
                for b in doc.get("blocks") or []
            ]
        except (errors.SystemFailed, KeyError, TypeError, ValueError) as exc:
            errs["blocks"] = errors.unread(exc)
    return outputs, errs
