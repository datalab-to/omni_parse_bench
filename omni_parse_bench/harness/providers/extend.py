"""Extend: upload the page, POST /parse_runs, poll /parse_runs/<id>."""

import dataclasses
import html
import os
import re
import time
from pathlib import Path
from typing import Any, ClassVar

import httpx
from omni_bench_core import adapter

from ...reading import markdown
from .. import budget, contract, errors, layout
from ..adapter import Parser

DEFAULT_BASE_URL = "https://api.extend.ai"
API_VERSION = "2026-02-09"
SUPPORTS = frozenset({"html", "blocks"})
MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
# Note: Extend's documented block types. table_head and table_cell come only with cellBlocksEnabled.
LABELS = {
    "text": "text",
    "heading": "heading",
    "section_heading": "heading",
    "header": "page_furniture",
    "footer": "page_furniture",
    "watermark": "page_furniture",
    "page_number": "page_furniture",
    "formula": "equation",
    "legend": "caption",
    "table": "table",
    "table_head": "table",
    "table_cell": "table",
    "key_value": "form",
    "figure": "figure",
    "barcode": "figure",
}
# Note: Extend's run statuses, upper-cased: PROCESSED or COMPLETED is a finished run, the rest a failed one.
SUCCEEDED = frozenset({"PROCESSED", "COMPLETED"})
TERMINAL = SUCCEEDED | {"FAILED", "CANCELLED", "ERROR"}
# Note: Extend's failureReason codes for its own fault, not the file's; recorded as a 500, so they are
# retried as any vendor's internal error is.
OUTAGES = frozenset({"INTERNAL_ERROR", "OCR_ERROR"})


@dataclasses.dataclass(frozen=True)
class Extend(Parser):
    """Extend, one call for html and blocks, its agentic passes (text and tables), formulas and figure
    descriptions on, and an image page converted to PDF at high quality.

    - `html`: the page content, each generated `<caption>` inside a `<figure>` as an image's alt text
      (`described`), and its own tags (`<page_number>`) unwrapped to their text;
    - `blocks`: its typed blocks (`LABELS`), boxes in the page's pixels, turned back from the upright frame;
    - a run that fails with an outage code (`OUTAGES`) is retried as a 5xx is; and
    - cost: stated in Extend credits (`usage.credits`), and in dollars at `usd_per_credit`.

    Auth: EXTEND_API_KEY, and EXTEND_WORKSPACE_ID when the key spans several workspaces.

        opb init extend > config.yaml
        opb run --config config.yaml --set system.extend.engine=parse_light --set rows.sample=20
    """

    engine: str = dataclasses.field(
        default="parse_performance",
        metadata={
            "choices": ["parse_performance", "parse_light", "parse_auto"],
            "help": "parse_performance is Extend's most accurate engine",
        },
    )
    engine_version: str = dataclasses.field(
        default="",
        metadata={"help": "pin Extend's engine version (config.engineVersion); empty uses Extend's latest"},
    )
    formulas: bool = dataclasses.field(
        default=True, metadata={"help": "formula detection and parsing (blockOptions.formulas.enabled)"}
    )
    figures: bool = dataclasses.field(
        default=True,
        metadata={"help": "figure classification and descriptions (blockOptions.figures.enabled)"},
    )
    agentic_text: bool = dataclasses.field(
        default=True,
        metadata={
            "help": "a vision model corrects low-confidence OCR and handwriting "
            "(blockOptions.text.agentic.enabled)"
        },
    )
    agentic_tables: bool = dataclasses.field(
        default=True,
        metadata={"help": "a vision model corrects table structure (blockOptions.tables.agentic.enabled)"},
    )
    image_quality: str = dataclasses.field(
        default="high",
        metadata={
            "choices": ["high", "medium", "low"],
            "help": "quality of an image's conversion to PDF (advancedOptions.imageConversionQuality)",
        },
    )
    api_version: str = API_VERSION
    usd_per_credit: float = dataclasses.field(
        default=0.01,
        metadata={
            "help": "Extend's list price per credit on pay as you go ($0.01; "
            "docs.extend.ai/2026-02-09/product/general/how-credits-work); the dollars recorded "
            "are usage.credits times this. A list price: set a contract rate with "
            "--set system.extend.usd_per_credit=..."
        },
    )
    base_url: str = DEFAULT_BASE_URL
    poll_interval: float = 3.0

    name: ClassVar[str] = "extend"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    keys: ClassVar[tuple[str, ...]] = ("EXTEND_API_KEY",)
    ENV: ClassVar[str] = "EXTEND_WORKSPACE_ID, when the key spans several workspaces"

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: Extend) -> list[contract.Request]:
    """One call for every output."""
    blocks = {
        "text": {"agentic": {"enabled": config.agentic_text}},
        "tables": {"targetFormat": "html", "agentic": {"enabled": config.agentic_tables}},
        "formulas": {"enabled": config.formulas},
        "figures": {"enabled": config.figures},
    }
    sent = {
        "config": {
            "target": "markdown",
            "chunkingStrategy": {"type": "page"},
            "engine": config.engine,
            "blockOptions": blocks,
            "advancedOptions": {"imageConversionQuality": config.image_quality},
        }
    }
    if config.engine_version:
        sent["config"]["engineVersion"] = config.engine_version
    return [contract.Request(wants & SUPPORTS, sent)]


_FIGURE = re.compile(r"<figure\b.*?</figure>", re.S | re.I)
_CAPTION = re.compile(r"<caption>(.*?)</caption>", re.S | re.I)
_OWN_TAG = re.compile(r"</?[a-z]+_[a-z_]+\b[^<>]*>", re.I)


def described(md: str) -> str:
    """`md` with each <caption> inside a <figure> as an image whose alt text it is, on one line, so
    the description's line breaks and list lines can't turn it into page text."""

    def alt(m):
        return f'<img alt="{html.escape(" ".join(m[1].split()), quote=True)}">'

    return _FIGURE.sub(lambda f: _CAPTION.sub(alt, f[0]), md)


def translated(md: str) -> str:
    """Extend's markup as HTML: figure descriptions as alt text (`described`), and its own tags
    (`<page_number>`), whose underscore no HTML tag name has, unwrapped to their text, which a
    renderer would otherwise print as literal tags."""
    return _OWN_TAG.sub("", described(md))


def layout_blocks(blocks: list[dict], turned: int = 0) -> list[dict]:
    """The blocks as the `blocks` output, their boxes divided by the page's size in the same pixels.

    `turned` is the clockwise rotation Extend applied to make the page upright (its page metadata's
    `rotationApplied`): its boxes are in that upright frame, so they are turned back to the page's.
    """
    out = []
    for b in blocks:
        box, page = b.get("boundingBox"), (b.get("metadata") or {}).get("page") or {}
        # Note: each of a box's sides is nullable in Extend's schema; a box without one is no place.
        if not box or None in (box.get(k) for k in ("left", "top", "right", "bottom")):
            continue
        if page.get("number", 1) != 1:
            continue
        if not (page.get("width") and page.get("height")):
            raise errors.SystemFailed(f"block carries no page size: {str(b.get('metadata'))}", status=200)
        corners = (box["left"], box["top"], box["right"], box["bottom"])
        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", b.get("content") or "")).strip()
        out.append(
            layout.block(
                layout.label(LABELS, b.get("type") or ""), corners, (page["width"], page["height"]), plain
            )
        )
    if turned % 360:
        out = [x | {"bbox": layout.unturned(x["bbox"], turned)} for x in out]
    return out


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: Extend | None = None
) -> contract.Call:
    """Upload the page, start the parse run, poll until it is done, and return the finished run."""
    config = config or Extend()
    key = os.environ["EXTEND_API_KEY"]
    headers = {"Authorization": f"Bearer {key}", "x-extend-api-version": config.api_version}
    if workspace := os.environ.get("EXTEND_WORKSPACE_ID"):
        headers["x-extend-workspace-id"] = workspace
    deadline = budget.Budget(timeout)
    base_url = config.base_url.rstrip("/")
    polls = 0
    with httpx.Client(headers=headers, timeout=120) as client:
        media = MEDIA.get(page.suffix.lower(), "application/pdf")
        upload = {"file": (contract.upload_name(page), page.read_bytes(), media)}
        r = client.post(f"{base_url}/files/upload", files=upload, timeout=deadline.timeout(300))
        with adapter.reading("the uploaded file's id"):
            file_id = contract.json_object(r).get("id") if r.status_code == 200 else None
        if not file_id:
            raise errors.SystemFailed(
                f"upload HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        r = client.post(
            f"{base_url}/parse_runs",
            json={"file": {"id": file_id}, **request.sent},
            timeout=deadline.timeout(120),
        )
        with adapter.reading("the parse run's id"):
            run_id = contract.json_object(r).get("id") if r.status_code == 200 else None
        if not run_id:
            raise errors.SystemFailed(
                f"parse_runs HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        retry = budget.PollRetry(deadline)
        with errors.job(run_id):
            while True:
                deadline.check(f"parse run {run_id} was still running after {polls} polls")
                try:
                    r = client.get(f"{base_url}/parse_runs/{run_id}", timeout=deadline.timeout(120))
                except httpx.TransportError as exc:
                    if retry.again():
                        continue
                    raise errors.transport(exc, "polling failed") from exc
                if r.status_code != 200:
                    if retry.again(r.status_code):
                        continue
                    raise errors.SystemFailed(
                        f"HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
                    )
                retry.reset()
                polls += 1
                with adapter.reading("the parse run's status"):
                    run = contract.json_object(r)
                if str(run.get("status", "")).upper() in TERMINAL:
                    break
                time.sleep(min(config.poll_interval, deadline.remaining()))
            cost = _cost(run, config)
            if (status := str(run.get("status", "")).upper()) not in SUCCEEDED:
                # Note: status 200, so neither `predict` nor --retry-failed asks again: the vendor answered,
                # unless the reason is an outage of Extend's, which a 500 retries.
                why = f"{run.get('failureReason')}: {run.get('failureMessage')}"
                outage = run.get("failureReason") in OUTAGES
                raise errors.SystemFailed(
                    f"parse run {status}: {why}", status=500 if outage else 200, body=run, cost=cost
                )
    return contract.Call(run, cost=cost, job_id=run_id)


def _cost(run: dict, config: Extend) -> contract.Cost:
    """The credits the run states, and those credits at `usd_per_credit` in dollars."""
    return contract.Cost.in_credits(
        (run.get("usage") or {}).get("credits"), "usage.credits x usd_per_credit", config.usd_per_credit
    )


def parse(raw: dict, request: contract.Request, config: Extend | None = None) -> tuple[dict, dict]:
    """The outputs in a processed run: its content as html, and its blocks."""
    with adapter.reading("the run's chunks"):
        chunks = (raw.get("output") or {}).get("chunks")
        if chunks is None:
            raise errors.SystemFailed(f"processed with no chunks: {str(raw)}", status=200)
        blocks = [b for c in chunks for b in c.get("blocks") or []]
        md = translated("\n\n".join(c.get("content") or "" for c in chunks))
    outputs, errs = {}, {}
    for o in request.outputs:
        if o == "html":
            outputs[o] = markdown.to_html(md)
        if o == "blocks":
            try:
                with adapter.reading("the run's blocks"):
                    pages = ((raw.get("output") or {}).get("metadata") or {}).get("pages") or []
                    turned = next(
                        (x.get("rotationApplied") or 0 for x in pages if x.get("number", 1) == 1), 0
                    )
                    outputs[o] = layout_blocks(blocks, turned)
            except errors.SystemFailed as exc:
                errs[o] = errors.unread(exc)
    return outputs, errs
