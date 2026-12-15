"""Granite Docling V2 2B (ibm-granite/granite-docling-v2-2b), served by vLLM from
providers/serve/granite-docling/ on a GPU host."""

import dataclasses
import hashlib
from pathlib import Path
from typing import Any, ClassVar

from omni_bench_core import adapter

from .. import contract, http
from ..adapter import Served
from . import docling, llm

SUPPORTS = frozenset({"html", "blocks"})
# The one checkpoint its server serves (start.sh refuses any other): the model card's, at the commit of its
# main branch when this adapter was written.
WEIGHTS = "ibm-granite/granite-docling-v2-2b"
REVISION = "1188de9c73d1944d15bbd03ea8691fffe9d1ac09"
# The model card's prompt, verbatim: the default `<doclang>` converts the whole page. Task prompts such as
# `<doclang> [<table>]` give only part of the page.
PROMPT = "<doclang>"
# What the server runs, named here so a run's request records it: the vLLM nightly the card's server command
# needs (no vLLM release has the model's MTP drafter; the card says to install a nightly until one does),
# transformers 5.23.0 (the card's pin, the first release with the model) and docling-core, whose own
# deserializer and HTML export read the reply.
PACKAGE = "vllm 0.35.0rc1.dev373+g74cb1dba2, transformers 5.23.0, docling-core 2.109.0"


@dataclasses.dataclass(frozen=True)
class GraniteDocling(Served):
    """Where the Granite Docling server (serve/granite-docling/) answers, the model it serves, and its
    decoding (the model card's by default).

    Run as the model card runs it (huggingface.co/ibm-granite/granite-docling-v2-2b, the "vLLM" and "Export to
    Markdown, HTML or JSON" sections). The model writes DocLang, a markup of each element's type, box and
    content, which docling-core converts. Steps 1 to 4 run on the server (serve/granite-docling/server.py);
    step 5 runs here, with no vendor code.

    How a page is processed:

      1. Input loading        opb sends the page file. A PDF's first page is rendered as the card renders one,
                              with pypdfium2 at 144 DPI; an image file goes as it is.
      2. Image preprocessing  the model's own image processor, in vLLM: the card's setup, with no resizing
                              of ours. It tiles a large page into patches itself.
      3. Model inference      `vllm serve` with the card's server command: the transformers backend, a
                              32768-token context, 16384 batched tokens, one image a prompt, and the model's
                              own multi-token-prediction heads drafting 3 tokens a step (the output is the
                              same without them; the card says so). The image, then the `<doclang>` prompt,
                              temperature 0.0, at most 16384 tokens, special tokens kept in the output
                              (DocLang's tags and boxes are special tokens); asked once.
      4. Vendor output parsing  the reply, less a trailing end-of-text token as the card does, goes through
                              docling-core's `DocLangDocDeserializer` to a `DoclingDocument`, and its own
                              `export_to_html` writes the html. Each item's box (provenance, on the model's
                              512 by 512 grid) comes with it.
      5. Mapping to opb outputs  as for Docling: html is that export with one attribute renamed, a
                              formula's LaTeX annotation `encoding="TeX"`, so opb reads it as the formula;
                              blocks are each item's label and box divided by the page's size, with the
                              labels Docling's DocItemLabel has (providers/docling.py). A reply with no
                              content (an empty `<doclang></doclang>`, the card's answer for a page with
                              nothing to convert) is a blank page.

    Differences from the vendor:

      - the server serves one checkpoint and revision, as its start.sh pins them; the card's command takes
        the model's name and so its latest revision;
      - the card's `--api-server-count 8` (image preprocessing in eight processes, for a host of about 32
        cores) is an environment variable of the server, `API_SERVER_COUNT`, so a smaller host can lower it.

        docker build -t opb-granite-docling omni_parse_bench/harness/providers/serve/granite-docling
        docker run --gpus all -p 8001:8001 opb-granite-docling
        opb init granite-docling > config.yaml
        opb run --config config.yaml --set system.granite-docling.base_url=http://localhost:8001 \\
            --set rows.sample=20
    """

    base_url: str = "http://127.0.0.1:8001"
    served: dict[str, Any] = dataclasses.field(
        default_factory=lambda: {"weights": WEIGHTS, "revision": REVISION},
        metadata={"help": "the weights its server serves and their revision; by default its start.sh's"},
    )
    temperature: float = 0.0
    max_tokens: int = 16384
    dpi: int = 144

    name: ClassVar[str] = "granite-docling"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    ENV: ClassVar[str] = http.ENDPOINT_KEY
    SERVE: ClassVar[str | None] = "granite-docling"

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: GraniteDocling) -> list[contract.Request]:
    """One call answers both outputs."""
    if not wants:
        return []
    if config.served["weights"] != WEIGHTS:
        raise ValueError(f"served weights {config.served['weights']!r}: this adapter knows {WEIGHTS}")
    sent = {
        "weights": f"{WEIGHTS}@{config.served['revision']}",
        "package": PACKAGE,
        "prompt": PROMPT,
        "prompt_sha": hashlib.sha256(PROMPT.encode()).hexdigest()[:12],
        "skip_special_tokens": False,
        "speculative_decoding": "mtp, 3 draft tokens",
        "settings": http.settings(config),
        "page": "the file, rendered as the model card renders one",
        "derived": {
            "html": "docling-core's HTML export of the deserialized DocLang, its formula "
            "annotations' encoding TeX as application/x-tex"
        },
    }
    return [contract.Request(frozenset(wants) & SUPPORTS, sent)]


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: GraniteDocling
) -> contract.Call:
    raw = http.parse(config, page, timeout)
    with adapter.reading("the server's answer"):
        completion = raw["completion"]
    return contract.Call(raw, cost=llm.tokens([completion]), job_id=completion.get("id"))


def parse(raw: dict, request: contract.Request, config: GraniteDocling | None = None) -> tuple[dict, dict]:
    """The outputs in a finished reply, as the server converted it."""
    llm.content(raw["completion"])
    if raw.get("blank"):
        return llm.blank(request)
    # Note: the document is Docling's, so its html and blocks are read as the `docling` adapter reads them.
    return docling.parse(raw, request)
