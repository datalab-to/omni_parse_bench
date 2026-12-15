"""Reducto: upload the page, POST /parse_async, poll /job/<id>."""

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

DEFAULT_BASE_URL = "https://platform.reducto.ai"
SUPPORTS = frozenset({"html", "blocks"})
MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
# Note: Reducto's documented list (ParseBlock.type). Key Value is a form region, as Datalab's Form.
LABELS = {
    "Text": "text",
    "Title": "heading",
    "Section Header": "heading",
    "List Item": "list",
    "Header": "page_furniture",
    "Footer": "page_furniture",
    "Page Number": "page_furniture",
    "Comment": "text",
    "Table": "table",
    "Figure": "figure",
    "Key Value": "form",
    "Signature": "figure",
}
TERMINAL = frozenset({"Completed", "Failed", "Error", "Cancelled"})


@dataclasses.dataclass(frozen=True)
class Reducto(Parser):
    """Reducto, one call for html and blocks, on r-1, its newest model (`model`; `legacy` runs the old
    pipeline, with its agentic passes on tables and text and `extraction_mode`).

    - `html`: the page content, tables as html, each figure description r-1 writes as an image's alt text
      (`described`), as for every vendor;
    - `blocks`: its typed blocks (`LABELS`), boxes already fractions of the page; and
    - cost: r-1's parsed pages at `usd_per_page`; legacy's credits (`usage.credits`), in dollars when
      `usd_per_credit` is set.

    Auth: REDUCTO_API_KEY.

        opb init reducto > config.yaml
        opb run --config config.yaml --set system.reducto.model=legacy --set rows.sample=20
    """

    model: str = dataclasses.field(
        default="r-1",
        metadata={
            "choices": ["r-1", "legacy"],
            "help": "r-1 is Reducto's newest; the rest of the options apply to legacy",
        },
    )
    agentic_table_mode: str = dataclasses.field(
        default="max",
        metadata={
            "choices": ["off", "default", "max"],
            "help": "agentic table enrichment; max enriches every table, off sends none",
        },
    )
    agentic_text: bool = dataclasses.field(
        default=True, metadata={"help": "agentic OCR correction of text by a vision model"}
    )
    extraction_mode: str = dataclasses.field(
        default="hybrid",
        metadata={
            "choices": ["hybrid", "ocr"],
            "help": "hybrid adds the PDF's embedded text to OCR; ocr reads pixels",
        },
    )
    usd_per_credit: float | None = dataclasses.field(
        default=None,
        metadata={
            "help": "dollars per Reducto credit, to record a dollar cost beside the credits. Unset by "
            "default: Reducto's list prices (docs.reducto.ai/reference/credit-usage; r-1 is "
            "$10 per 1,000 pages) are in dollars per page, and its docs give no credit rate "
            "for r-1. Set a contract rate with --set system.reducto.usd_per_credit=..."
        },
    )
    usd_per_page: float = dataclasses.field(
        default=0.01,
        metadata={
            "help": "r-1's list price per page (docs.reducto.ai/reference/credit-usage, $10 per 1,000 "
            "pages); r-1 states no credits, so its cost is usage.usage_breakdown.parse_pages "
            "times this. Set a contract rate with --set system.reducto.usd_per_page=..."
        },
    )
    base_url: str = DEFAULT_BASE_URL
    poll_interval: float = 3.0

    name: ClassVar[str] = "reducto"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    keys: ClassVar[tuple[str, ...]] = ("REDUCTO_API_KEY",)
    workers: ClassVar[int] = 3

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: Reducto) -> list[contract.Request]:
    """One call for every output."""
    if config.model == "r-1":
        settings, enhance = {"model": "r-1"}, {}
    else:
        enhance = {"summarize_figures": False}
        table = {"scope": "table", "mode": config.agentic_table_mode}
        agentic = [] if config.agentic_table_mode == "off" else [table]
        if config.agentic_text:
            agentic.append({"scope": "text"})
        if agentic:
            enhance["agentic"] = agentic
        settings = {"model": "legacy", "extraction_mode": config.extraction_mode}
    sent = {
        "settings": settings,
        **({"enhance": enhance} if enhance else {}),
        "formatting": {"table_output_format": "html"},
        "retrieval": {"chunking": {"chunk_mode": "disabled"}},
    }
    return [contract.Request(wants & SUPPORTS, sent)]


def described(content: str, blocks: list[dict]) -> str:
    """A chunk's `content` with each figure r-1 described as an image whose alt text the description
    is, on one line. A legacy figure's content is the words printed in it, page text, and is kept."""
    for b in blocks:
        if b.get("type") != "Figure" or (b.get("extra") or {}).get("model") != "r-1":
            continue
        if said := b.get("content"):
            alt = html.escape(" ".join(said.split()), quote=True)
            if (at := content.find(said)) >= 0:
                tag = markdown.inserted(f'<img alt="{alt}">', content[:at], content[at + len(said) :])
                content = content[:at] + tag + content[at + len(said) :]
    return content


def layout_blocks(blocks: list[dict]) -> list[dict]:
    """The blocks as the `blocks` output; Reducto's boxes are already fractions of the page."""
    out = []
    for b in blocks:
        box = b.get("bbox") or {}
        if not box or box.get("page", 1) != 1:
            continue
        x0, y0 = box["left"], box["top"]
        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", b.get("content") or "")).strip()
        corners = (x0, y0, x0 + box["width"], y0 + box["height"])
        out.append(layout.block(layout.label(LABELS, b.get("type") or ""), corners, (1.0, 1.0), plain))
    return out


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: Reducto | None = None
) -> contract.Call:
    """Upload the page, submit the parse, poll until it is done, and return the finished job."""
    config = config or Reducto()
    key = os.environ["REDUCTO_API_KEY"]
    deadline = budget.Budget(timeout)
    base_url = config.base_url.rstrip("/")
    polls = 0
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=120) as client:
        media = MEDIA.get(page.suffix.lower(), "application/pdf")
        upload = {"file": (contract.upload_name(page), page.read_bytes(), media)}
        r = client.post(f"{base_url}/upload", files=upload, timeout=deadline.timeout(300))
        with adapter.reading("the uploaded file's id"):
            file_id = contract.json_object(r).get("file_id") if r.status_code == 200 else None
        if not file_id:
            raise errors.SystemFailed(
                f"upload HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        r = client.post(
            f"{base_url}/parse_async", json={"input": file_id, **request.sent}, timeout=deadline.timeout(120)
        )
        with adapter.reading("the job's id"):
            job_id = contract.json_object(r).get("job_id") if r.status_code == 200 else None
        if not job_id:
            raise errors.SystemFailed(
                f"parse_async HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        retry = budget.PollRetry(deadline)
        with errors.job(job_id):
            while True:
                deadline.check(f"job {job_id} was still running after {polls} polls")
                try:
                    r = client.get(f"{base_url}/job/{job_id}", timeout=deadline.timeout(120))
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
                with adapter.reading("the job's status"):
                    job = contract.json_object(r)
                if job.get("status") in TERMINAL:
                    break
                time.sleep(min(config.poll_interval, deadline.remaining()))
            cost = _cost(job, config)
            if job.get("status") != "Completed":
                raise errors.SystemFailed(
                    f"job {job.get('status')}: {str(job.get('reason'))}", status=200, body=job, cost=cost
                )
            result = (job.get("result") or {}).get("result") or {}
            # Note: a large result comes as a URL to it; it is fetched, so the saved answer holds it, with
            # the polls' retry, since failing here would re-run, and re-pay for, a job that is done.
            while result.get("type") == "url" and result.get("url"):
                try:
                    got = client.get(result.get("url"), timeout=deadline.timeout(300))
                except httpx.TransportError as exc:
                    if retry.again():
                        continue
                    raise errors.transport(exc, "fetching the result failed", body=job, cost=cost) from exc
                if got.status_code == 200:
                    with adapter.reading("the result at its URL"):
                        job["result"]["result"] = got.json()
                    break
                if retry.again(got.status_code):
                    continue
                # Note: the URL is presigned storage, not Reducto's API: its 403 (an expired link) says
                # nothing about the key, so the status is left out, or it would stop the run as an account
                # failure; a new call gets a new link.
                raise errors.SystemFailed(
                    f"result URL HTTP {got.status_code}: {got.text}", status=None, body=job, cost=cost
                )
    return contract.Call(job, cost=cost, job_id=job_id)


def _cost(job: dict, config: Reducto) -> contract.Cost:
    """The credits the job states, in dollars too when `usd_per_credit` is set. An r-1 job states no
    credits, only the pages it parsed (`usage_breakdown.parse_pages`), which cost `usd_per_page` each."""
    usage = (job.get("result") or {}).get("usage") or {}
    credits = usage.get("credits")
    if credits is None and config.model == "r-1":
        pages = (usage.get("usage_breakdown") or {}).get("parse_pages")
        return contract.Cost.at_rate(
            pages, config.usd_per_page, "usage.usage_breakdown.parse_pages x usd_per_page"
        )
    if config.usd_per_credit is None:
        return contract.Cost.in_credits(credits, "usage.credits")
    return contract.Cost.in_credits(credits, "usage.credits x usd_per_credit", config.usd_per_credit)


def parse(raw: dict, request: contract.Request, config: Reducto | None = None) -> tuple[dict, dict]:
    """The outputs in a completed job: its content as html, and its blocks."""
    with adapter.reading("the job's chunks"):
        chunks = (((raw.get("result") or {}).get("result")) or {}).get("chunks")
        if chunks is None:
            raise errors.SystemFailed(f"completed with no chunks: {str(raw)}", status=200)
        blocks = [b for c in chunks for b in c.get("blocks") or []]
        md = "\n\n".join(described(c.get("content") or "", c.get("blocks") or []) for c in chunks)
    outputs, errs = {}, {}
    for o in request.outputs:
        if o == "html":
            outputs[o] = markdown.to_html(md)
        if o == "blocks":
            try:
                with adapter.reading("the job's blocks"):
                    outputs[o] = layout_blocks(blocks)
            except errors.SystemFailed as exc:
                errs[o] = errors.unread(exc)
    return outputs, errs
