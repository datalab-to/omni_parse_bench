"""PaddleOCR-VL-1.6 and -1.8 (PaddlePaddle/PaddleOCR-VL-1.6, -1.8), served from providers/serve/paddleocr-vl/
on a GPU host.
"""

import dataclasses
import re
from pathlib import Path
from typing import Any, ClassVar

from omni_bench_core import adapter

from ...reading import markdown
from .. import contract, errors, http, layout
from ..adapter import Served

SUPPORTS = frozenset({"html", "blocks"})
# The checkpoints its server knows (start.sh's case), each with the pipeline the vendor runs it in:
# PaddleOCR's `pipeline_version`, the paddleocr release that has it, its layout model, and whether layout
# deformation correction (`use_layout_deform`) is on: the vendor's page-level benchmarks run 1.8 with it (off
# by default); 1.6 has none.
CHECKPOINTS = {
    "PaddlePaddle/PaddleOCR-VL-1.6": {
        "revision": "c5630abae1d940eafe0697512a0325494b02ab42",
        "pipeline_version": "v1.6",
        "paddleocr": "3.7.0",
        "layout": "PP-DocLayoutV3",
        "layout_deform": None,
    },
    "PaddlePaddle/PaddleOCR-VL-1.8": {
        "revision": "ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f",
        "pipeline_version": "v1.8",
        "paddleocr": "3.8.0",
        "layout": "PP-DocLayoutV4",
        "layout_deform": True,
    },
}
WEIGHTS = "PaddlePaddle/PaddleOCR-VL-1.6@" + CHECKPOINTS["PaddlePaddle/PaddleOCR-VL-1.6"]["revision"]
# PP-DocLayoutV3's label_list (its inference.yml) onto views.LABELS, as the other vendors' types map;
# PP-DocLayoutV4 has the same 25 types.
LABELS = {
    "text": "text",
    "abstract": "text",
    "content": "text",
    "reference": "text",
    "reference_content": "text",
    "aside_text": "text",
    "vertical_text": "text",
    "paragraph_title": "heading",
    "doc_title": "heading",
    "footnote": "footnote",
    "vision_footnote": "footnote",
    "figure_title": "caption",
    "algorithm": "code",
    "display_formula": "equation",
    "inline_formula": "equation",
    "formula_number": "equation",
    "header": "page_furniture",
    "footer": "page_furniture",
    "number": "page_furniture",
    "table": "table",
    "image": "figure",
    "chart": "figure",
    "seal": "figure",
    "header_image": "figure",
    "footer_image": "figure",
}
_TAG = re.compile(r"<[^>]+>")


@dataclasses.dataclass(frozen=True)
class PaddleOcrVl(Served):
    """Where the PaddleOCR-VL server (serve/paddleocr-vl/) answers, and the DPI a PDF is loaded at (the
    pipeline's, PDF_RENDER_SCALE 2.0, by default).

    Run as PaddleOCR's own pipeline runs it (`paddleocr.PaddleOCRVL`, the VLM through its `vllm-server`
    backend): pipeline_version v1.6 (paddleocr 3.7.0) for PaddleOCR-VL-1.6, v1.8 (paddleocr 3.8.0, layout
    PP-DocLayoutV4, layout deformation correction on, as the vendor's page benchmarks run it) for
    PaddleOCR-VL-1.8. The server serves the checkpoint its WEIGHTS say (CHECKPOINTS) and says which in every
    reply. PaddleOCR-VL is a pipeline, not one model: its layout model
    (PP-DocLayoutV3) finds the page's blocks in reading order, and its 0.9B VLM, served by vLLM, reads each
    one. Steps 1 to 4 run on the server (serve/paddleocr-vl/server.py); step 5 runs here, with no vendor code.

    How a page is processed:

      1. Input loading        opb sends the page file. A PDF goes through the reader the pipeline's batch
                              sampler makes (PaddleX's PDFReader at its render scale 2.0, 144 DPI), and the
                              page it renders to the pipeline; an image file goes to the pipeline as its
                              path, for its own reader (EXIF rotation applied).
      2. Image preprocessing  the pipeline's: layout detection on the page (on the CPU), then each block
                              cropped, within its per-block pixel limits.
      3. Model inference      vLLM 0.31.0 with the recipe's flags for the VLM; the pipeline asks it for each
                              block at its own prompts and sampling.
      4. Vendor output parsing  the pipeline's result: its blocks (`parsing_res_list`: label, box in the
                              pixels of the page as loaded, content) and its markdown, every block kept
                              (`markdown_ignore_labels` empty).
      5. Mapping to opb outputs  html is that markdown through `markdown.to_html`; blocks are its blocks,
                              each label from LABELS, content with tags removed.

    Differences from the vendor:

      - every block is kept in the markdown (Paddle's default list drops headers, footers, footnotes and
        side text; the benchmark scores the whole page for every system); and
      - the layout model runs on the CPU (the vendor recommends a GPU, mainly for speed).

        docker build -t opb-paddleocr-vl omni_parse_bench/harness/providers/serve/paddleocr-vl
        docker run --gpus all -p 8001:8001 opb-paddleocr-vl
        opb init paddleocr-vl > config.yaml
        opb run --config config.yaml --set system.paddleocr-vl.base_url=http://localhost:8001 \\
            --set rows.sample=20
    """

    base_url: str = "http://127.0.0.1:8001"
    served: dict[str, Any] = dataclasses.field(
        default_factory=lambda: {
            "weights": "PaddlePaddle/PaddleOCR-VL-1.6",
            "revision": CHECKPOINTS["PaddlePaddle/PaddleOCR-VL-1.6"]["revision"],
        },
        metadata={"help": "the weights its server serves and their revision; by default its start.sh's"},
    )
    dpi: int = 144

    name: ClassVar[str] = "paddleocr-vl"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    ENV: ClassVar[str] = http.ENDPOINT_KEY
    SERVE: ClassVar[str | None] = "paddleocr-vl"

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: PaddleOcrVl) -> list[contract.Request]:
    """One call answers both outputs."""
    if not wants:
        return []
    weights = config.served["weights"]
    if weights not in CHECKPOINTS:
        raise ValueError(f"served weights {weights!r}: this adapter knows {', '.join(CHECKPOINTS)}")
    c = CHECKPOINTS[weights]
    sent = {
        "weights": f"{weights}@{config.served['revision']}",
        "pipeline": f"PaddleOCRVL {c['pipeline_version']} (paddleocr {c['paddleocr']})",
        "layout": c["layout"],
        "vl_rec_backend": "vllm-server",
        "markdown_ignore_labels": [],
        "settings": http.settings(config),
        "page": "the file, loaded by its pipeline",
    }
    if c["layout_deform"] is not None:
        sent["use_layout_deform"] = c["layout_deform"]
    return [contract.Request(frozenset(wants) & SUPPORTS, sent)]


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: PaddleOcrVl
) -> contract.Call:
    return contract.Call(http.parse(config, page, timeout))


def blocks(raw: dict) -> list[dict]:
    """The pipeline's blocks, in the image's pixel frame."""
    frame = (raw["width"], raw["height"])
    out = []
    for b in raw.get("parsing_res_list") or []:
        text = " ".join(_TAG.sub(" ", b.get("block_content") or "").split())
        kind = layout.label(LABELS, b.get("block_label") or "")
        out.append(layout.block(kind, b["block_bbox"], frame, text))
    return out


def parse(raw: dict, request: contract.Request, config: PaddleOcrVl | None = None) -> tuple[dict, dict]:
    if "markdown" not in raw:
        raise errors.SystemFailed(f"no markdown in the answer: {str(raw)}", status=200)
    outputs, errs = {}, {}
    if "html" in request.outputs:
        outputs["html"] = markdown.to_html(raw["markdown"])
    if "blocks" in request.outputs:
        try:
            with adapter.reading("the pipeline's blocks"):
                outputs["blocks"] = blocks(raw)
        except errors.SystemFailed as exc:
            errs["blocks"] = errors.unread(exc)
    return outputs, errs
