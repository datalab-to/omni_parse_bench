"""LlamaParse (v2 API): upload the page with its configuration, poll, read the result."""

import dataclasses
import json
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

DEFAULT_BASE_URL = "https://api.cloud.llamaindex.ai"
SUPPORTS = frozenset({"html", "blocks"})
MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
ITEM_LABELS = {
    "text": "text",
    "heading": "heading",
    "header": "page_furniture",
    "footer": "page_furniture",
    "code": "code",
    "list": "list",
    "link": "text",
    "table": "table",
    "image": "figure",
}
# Note: box labels are free strings
BOX_LABELS = {
    "text": "text",
    "paragraph_title": "heading",
    "doc_title": "heading",
    "list": "list",
    "caption": "caption",
    "formula": "equation",
    "header": "page_furniture",
    "footer": "page_furniture",
    "key-value-region": "form",
    "code": "code",
    "footnote": "footnote",
    "reference": "text",
    "form": "form",
    "checkbox-selected": "form",
    "checkbox-unselected": "form",
    "table": "table",
    "image": "figure",
    "chart": "figure",
    "seal": "figure",
}
# An item of these types, or one boxed only by these labels, is a figure whatever its markdown reads as.
FIGURE_TYPES = frozenset({"image", "chart"})
FIGURE_BOXES = frozenset({"chart", "image", "seal"})
TERMINAL = frozenset({"COMPLETED", "FAILED", "CANCELLED"})


@dataclasses.dataclass(frozen=True)
class LlamaParse(Parser):
    """LlamaParse, one call for html and blocks, at `agentic_plus`, its most accurate tier.

    - `html`: the page's `header`, markdown and `footer` joined, since its markdown leaves out what it typed
      as header and footer, with figure items in `<figure>`;
    - `blocks`: every item's boxes at every level of the item tree, each labeled by `BOX_LABELS`, or by its
      item's type in `ITEM_LABELS`; and
    - cost: stated in LlamaParse credits (`job.usage.credits`), and in dollars at `usd_per_credit`.

    Auth: LLAMA_CLOUD_API_KEY.

        opb init llamaparse > config.yaml
        opb run --config config.yaml --set system.llamaparse.tier=agentic --set rows.sample=20
    """

    tier: str = dataclasses.field(
        default="agentic_plus",
        metadata={
            "choices": ["fast", "cost_effective", "agentic", "agentic_plus"],
            "help": "agentic_plus is LlamaParse's most accurate tier",
        },
    )
    version: str = dataclasses.field(default="latest", metadata={"help": "the tier's dated version"})
    usd_per_credit: float = dataclasses.field(
        default=0.0015,
        metadata={
            "help": "LlamaParse's list price per credit on pay as you go ($1.50 per 1,000 credits; "
            "developers.llamaindex.ai/python/cloud/general/pricing); the dollars recorded are "
            "job.usage.credits times this. A list price (Pro is $1.25 per 1,000); a contract "
            "rate can be set with --set system.llamaparse.usd_per_credit=..."
        },
    )
    base_url: str = DEFAULT_BASE_URL
    poll_interval: float = 3.0

    name: ClassVar[str] = "llamaparse"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    keys: ClassVar[tuple[str, ...]] = ("LLAMA_CLOUD_API_KEY",)
    workers: ClassVar[int] = 3

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: LlamaParse) -> list[contract.Request]:
    """One call for every output; html puts back the headers and footers the page markdown leaves out."""
    # Note: without disable_cache LlamaParse returns an earlier job for a file it has seen, so a rerun
    # measures neither this parse nor its time; the other vendors parse every page afresh.
    sent = {
        "tier": config.tier,
        "version": config.version,
        "disable_cache": True,
        "output_options": {"markdown": {"tables": {"output_tables_as_markdown": False}}},
    }
    if "html" in wants:
        sent["derived"] = {"html": "the page's header, markdown and footer fields joined"}
    return [contract.Request(wants & SUPPORTS, sent)]


def layout_blocks(page: dict) -> list[dict]:
    """The page's item boxes as the `blocks` output, in the frame of the page's size."""
    frame = (page.get("page_width"), page.get("page_height"))
    if not all(frame):
        raise errors.SystemFailed(f"items carry no page size: {str(page)}", status=200)
    out = []
    for item in items(page.get("items")):
        md = item.get("md") or item.get("value") or ""
        for box in item.get("bbox") or []:
            if not all(isinstance(box.get(k), (int, float)) for k in "xywh"):
                continue
            kind = (
                layout.label(BOX_LABELS, box["label"])
                if box.get("label")
                else layout.label(ITEM_LABELS, item.get("type") or "")
            )
            # Note: end_index is inclusive: a box over a whole item ends at len(md) - 1.
            span = md[box["start_index"] : box["end_index"] + 1] if box.get("end_index") is not None else md
            plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", span)).strip()
            corners = (box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"])
            out.append(layout.block(kind, corners, frame, plain))
    return out


def is_figure(item: dict) -> bool:
    """Whether LlamaParse itself tagged the item a figure: by its type, or by every one of its boxes."""
    labels = {b.get("label") for b in item.get("bbox") or []}
    return item.get("type") in FIGURE_TYPES or bool(labels) and labels <= FIGURE_BOXES


def wrap_figures(md: str, page_items: list[dict]) -> str:
    """The page markdown with the text of each figure item inside `<figure>`, so a chart it read as a table
    is a figure's table. Everything else stays byte for byte; an item whose text is not in the markdown
    is left."""
    spans, at = [], 0
    for item in items(page_items):
        if not is_figure(item):
            continue
        own = item.get("html") if item.get("type") == "table" else None
        text = own or item.get("md") or item.get("value") or ""
        if not text.strip():
            continue
        i = md.find(text, at)
        if i < 0:
            i = md.find(text)
        if i < 0:
            continue
        spans.append((i, i + len(text)))
        at = i + len(text)
    merged: list[list[int]] = []
    for a, b in sorted(set(spans)):
        if merged and a < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    for a, b in reversed(merged):
        before, after = md[:a], md[b:]
        figure = f"<figure>\n\n{md[a:b]}\n\n</figure>"
        md = f"{before}{_gap(before, end=True)}{figure}{_gap(after, end=False)}{after}"
    return md


def _gap(side: str, *, end: bool) -> str:
    """The newlines that make a blank line between a figure and the text beside it.
    Note: CommonMark ends an HTML block only at a blank line, so text glued to `</figure>` would stay
    unparsed."""
    if not side:
        return ""
    edge = side[-2:] if end else side[:2]
    one = edge.endswith("\n") if end else edge.startswith("\n")
    return "" if edge == "\n\n" else "\n" if one else "\n\n"


def items(xs: list[dict] | None) -> list[dict]:
    """Every item of a page's tree, each before the items nested in it."""
    return [y for x in xs or [] for y in (x, *items(x.get("items")))]


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: LlamaParse | None = None
) -> contract.Call:
    """Upload the page with its configuration, poll until it is done, return the result and cost."""
    config = config or LlamaParse()
    key = os.environ["LLAMA_CLOUD_API_KEY"]
    deadline = budget.Budget(timeout)
    base_url = config.base_url.rstrip("/")
    configuration = {k: v for k, v in request.sent.items() if k != "derived"}
    polls = 0
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=120) as client:
        media = MEDIA.get(page.suffix.lower(), "application/pdf")
        r = client.post(
            f"{base_url}/api/v2/parse/upload",
            data={"configuration": json.dumps(configuration)},
            files={"file": (contract.upload_name(page), page.read_bytes(), media)},
            timeout=deadline.timeout(300),
        )
        with adapter.reading("the job's id"):
            job_id = contract.json_object(r).get("id") if r.status_code == 200 else None
        if not job_id:
            raise errors.SystemFailed(
                f"upload HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        retry = budget.PollRetry(deadline)
        with errors.job(job_id):
            while True:
                deadline.check(f"job {job_id} was still running after {polls} polls")
                try:
                    r = client.get(f"{base_url}/api/v2/parse/{job_id}", timeout=deadline.timeout(120))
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
                    got = contract.json_object(r)
                    job = got.get("job") or got
                    if not isinstance(job, dict):
                        raise ValueError(f"the job is a JSON {type(job).__name__}")
                if job.get("status") in TERMINAL:
                    break
                time.sleep(min(config.poll_interval, deadline.remaining()))
            if job.get("status") != "COMPLETED":
                raise errors.SystemFailed(
                    f"job {job.get('status')}: {str(job.get('error_message'))}",
                    status=200,
                    body={"job": job},
                    cost=_cost({"job": job}, job, config),
                )
            # Note: the result is fetched with the same retry as the polls, since failing here would
            # re-run, and re-pay for, a job that is done.
            while True:
                try:
                    r = client.get(
                        f"{base_url}/api/v2/parse/{job_id}",
                        params={"expand": "markdown,items,usage"},
                        timeout=deadline.timeout(120),
                    )
                except httpx.TransportError as exc:
                    if retry.again():
                        continue
                    raise errors.transport(exc, "fetching the result failed") from exc
                if r.status_code == 200:
                    break
                if retry.again(r.status_code):
                    continue
                raise errors.SystemFailed(
                    f"result HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
                )
            with adapter.reading("the job's result"):
                body = contract.json_object(r)
            # Note: the last poll's job is kept beside the result: usage can be set on one and null on the
            # other.
            body["poll_job"] = job
            if _credits(body, job) is None:
                job = _late_usage(client, base_url, job_id, config, deadline) or job
                body["poll_job"] = job
    return contract.Call(body, cost=_cost(body, job, config), job_id=job_id)


LATE_USAGE_TRIES = 5


def _credits(body: dict, job: dict) -> float | None:
    """The credits the result or the last poll states; usage can be null on one and set on the other."""
    return next(
        (
            c
            for j in (body.get("job") or {}, job)
            if isinstance(j, dict) and isinstance(c := (j.get("usage") or {}).get("credits"), (int, float))
        ),
        None,
    )


def _late_usage(
    client: httpx.Client, base_url: str, job_id: str, config: LlamaParse, deadline: budget.Budget
) -> dict | None:
    """The job once billing has recorded its credits, or None.

    `job.usage.credits` reads null until billing records the job, which can trail completion. The job is read
    again up to `LATE_USAGE_TRIES` times, within the row's budget. An error here leaves the cost unknown: the
    result is already in hand, so it must not fail the row."""
    for _ in range(LATE_USAGE_TRIES):
        pause = config.poll_interval or 2.0
        if deadline.remaining() <= pause:
            return None
        time.sleep(pause)
        try:
            r = client.get(
                f"{base_url}/api/v2/parse/{job_id}", params={"expand": "usage"}, timeout=deadline.timeout(120)
            )
            if r.status_code != 200:
                return None
            with adapter.reading("the job's usage"):
                got = contract.json_object(r)
                job = got.get("job") or got
                if not isinstance(job, dict):
                    return None
        except (httpx.TransportError, errors.SystemFailed):
            return None
        if _credits({}, job) is not None:
            return job
    return None


def _cost(body: dict, job: dict, config: LlamaParse) -> contract.Cost:
    """The credits the result or the last poll states; usage can be null on one and set on the other."""
    credits = _credits(body, job)
    return contract.Cost.in_credits(credits, "job.usage.credits x usd_per_credit", config.usd_per_credit)


def parse(raw: dict, request: contract.Request, config: LlamaParse | None = None) -> tuple[dict, dict]:
    """The outputs in a result: header, markdown and footer as html, and blocks."""
    with adapter.reading("the result's pages"):
        pages = [p for p in (raw.get("markdown") or {}).get("pages") or [] if p.get("page_number", 1) == 1]
        items = [p for p in (raw.get("items") or {}).get("pages") or [] if p.get("page_number", 1) == 1]
        if not pages:
            raise errors.SystemFailed(f"completed with no markdown: {str(raw)}", status=200)
        # Note: a job completes although a page of it failed; that page carries success false and its error.
        if pages[0].get("success") is False:
            raise errors.SystemFailed(f"the page failed: {str(pages[0].get('error'))}", status=200)
        body = pages[0].get("markdown")
        if body and items:
            body = wrap_figures(body, items[0].get("items"))
        md = "\n\n".join(x for x in (pages[0].get("header"), body, pages[0].get("footer")) if x)
    outputs, errs = {}, {}
    for o in request.outputs:
        if o == "html":
            outputs[o] = markdown.to_html(md)
        if o == "blocks" and items:
            try:
                with adapter.reading("the result's items"):
                    outputs[o] = layout_blocks(items[0])
            except errors.SystemFailed as exc:
                errs[o] = errors.unread(exc)
    return outputs, errs
