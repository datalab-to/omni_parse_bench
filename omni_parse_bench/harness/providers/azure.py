"""Azure Content Understanding: the prebuilt layout analyzer, POST :analyzeBinary, poll."""

import dataclasses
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

API_VERSION = "2025-11-01"
SUPPORTS = frozenset({"html", "blocks"})
MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
PAGE_MARKER = re.compile(r'<!--\s*Page(?:Header|Footer|Number)\s*[:=]\s*"?(.*?)"?\s*-->', re.S)
SOURCE = re.compile(r"D\((\d+),([^)]*)\)")
# Note: Azure's documented paragraph roles; a paragraph with no role is body text.
LABELS = {
    "": "text",
    "title": "heading",
    "sectionHeading": "heading",
    "pageHeader": "page_furniture",
    "pageFooter": "page_furniture",
    "pageNumber": "page_furniture",
    "footnote": "footnote",
    "formulaBlock": "equation",
    "table": "table",
    "figure": "figure",
}
TERMINAL = frozenset({"succeeded", "failed", "canceled", "cancelled"})


@dataclasses.dataclass(frozen=True)
class Azure(Parser):
    """Azure Content Understanding, one call for html and blocks. `endpoint`, the resource, is required: it is
    an option, not an environment variable, since it decides where the page is analyzed.

    - `html`: its markdown, tables as html, with the page header, footer and number comments
      (`<!-- PageHeader: ... -->`) unwrapped into their text where Azure put them;
    - `blocks`: its paragraphs (by `role`), tables and figures, from `source` boxes in the page's unit; a
      paragraph inside a table is a cell's text and is left out; and
    - cost: the layout pages Azure states (`usage.documentPagesStandard`) at its list price per page
      (`usd_per_page`); one page when it states none, since each call sends a single page.

    Auth: AZURE_CU_KEY.

        opb init azure > config.yaml
        opb run --config config.yaml --set system.azure.endpoint=https://<resource>.services.ai.azure.com \\
            --set rows.sample=20
    """

    endpoint: str = dataclasses.field(
        default="", metadata={"help": "the Azure resource, e.g. https://<resource>.services.ai.azure.com"}
    )
    analyzer: str = dataclasses.field(
        default="prebuilt-layout", metadata={"help": "Content Understanding's layout analyzer"}
    )
    usd_per_page: float = dataclasses.field(
        default=0.005,
        metadata={
            "help": "Microsoft's list price per page for document content extraction at the Standard "
            "(layout) meter, which prebuilt-layout bills ($5.00 per 1,000 pages; "
            "learn.microsoft.com/azure/ai-services/content-understanding/pricing-explainer, "
            "rates: azure.microsoft.com/pricing/details/content-understanding). A list price, "
            "excluding any discount: set a contract rate with "
            "--set system.azure.usd_per_page=..."
        },
    )
    api_version: str = API_VERSION
    poll_interval: float = 2.0

    def __post_init__(self):
        object.__setattr__(self, "endpoint", self.endpoint.rstrip("/"))

    name: ClassVar[str] = "azure"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    keys: ClassVar[tuple[str, ...]] = ("AZURE_CU_KEY",)
    workers: ClassVar[int] = 3

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: Azure) -> list[contract.Request]:
    """One call for every output: headers are comments in Azure's markdown, unwrapped for html."""
    sent = {"analyzer": config.analyzer, "api_version": config.api_version}
    if "html" in wants:
        sent["derived"] = {
            "html": "Azure's markdown with its PageHeader, PageFooter and PageNumber "
            "comments unwrapped in place"
        }
    return [contract.Request(wants & SUPPORTS, sent)]


def box(source: str) -> tuple[int, tuple[float, float, float, float]] | None:
    """The page and bounding box `[x0, y0, x1, y1]` of a `D(page,x1,y1,...)` source."""
    if not (m := SOURCE.match(source or "")):
        return None
    xy = [float(v) for v in m[2].split(",")]
    xs, ys = xy[0::2], xy[1::2]
    return int(m[1]), (min(xs), min(ys), max(xs), max(ys))


def layout_blocks(content: dict) -> list[dict]:
    """Paragraphs outside tables, tables and figures as the `blocks` output, in the page's frame."""
    pages = {p["pageNumber"]: p for p in content.get("pages") or []}
    if not (page := pages.get(1)) or not (page.get("width") and page.get("height")):
        raise errors.SystemFailed(f"no size for page 1: {str(list(pages.values()))}", status=200)
    frame = (page["width"], page["height"])
    tables = [t.get("span") or {} for t in content.get("tables") or []]

    def inside(span: dict) -> bool:
        o = span.get("offset", -1)
        return any(t.get("offset", 0) <= o < t.get("offset", 0) + t.get("length", 0) for t in tables)

    kinds = [
        ("", p, p.get("content") or "")
        for p in content.get("paragraphs") or []
        if not inside(p.get("span") or {})
    ]
    kinds += [
        ("table", t, " ".join(c.get("content") or "" for c in t.get("cells") or []))
        for t in content.get("tables") or []
    ]
    kinds += [("figure", f, "") for f in content.get("figures") or []]
    out = []
    for kind, x, text in kinds:
        if not (found := box(x.get("source") or "")) or found[0] != 1:
            continue
        vendor_type = kind or x.get("role") or ""
        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()
        out.append(layout.block(layout.label(LABELS, vendor_type), found[1], frame, plain))
    return out


def call(
    page: Path, request: contract.Request, *, timeout: float = 900.0, config: Azure | None = None
) -> contract.Call:
    """Analyze the page, poll until it is done, return the analysis."""
    config = config or Azure()
    key = os.environ["AZURE_CU_KEY"]
    if not config.endpoint:
        raise ValueError(
            "azure needs its resource, which is an option, not an environment variable: "
            "--set system.azure.endpoint=https://<resource>.services.ai.azure.com"
        )
    deadline = budget.Budget(timeout)
    url = (
        f"{config.endpoint}/contentunderstanding/analyzers/{config.analyzer}:analyzeBinary"
        f"?api-version={config.api_version}"
    )
    polls = 0
    with httpx.Client(headers={"Ocp-Apim-Subscription-Key": key}, timeout=120) as client:
        media = MEDIA.get(page.suffix.lower(), "application/pdf")
        r = client.post(
            url, content=page.read_bytes(), headers={"Content-Type": media}, timeout=deadline.timeout(300)
        )
        if r.status_code >= 400 or not (op := r.headers.get("Operation-Location")):
            raise errors.SystemFailed(
                f"analyze HTTP {r.status_code}: {r.text}", status=r.status_code, body=r.text
            )
        with adapter.reading("the analysis's id"):
            job_id = contract.json_object(r).get("id")
        retry = budget.PollRetry(deadline)
        with errors.job(job_id):
            while True:
                deadline.check(f"analysis {job_id} was still running after {polls} polls")
                try:
                    r = client.get(op, timeout=deadline.timeout(120))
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
                with adapter.reading("the analysis's status"):
                    body = contract.json_object(r)
                if str(body.get("status")).lower() in TERMINAL:
                    break
                time.sleep(min(config.poll_interval, deadline.remaining()))
            if str(body.get("status")).lower() != "succeeded":
                raise errors.SystemFailed(
                    f"analysis {body.get('status')}: {str(body.get('error'))}", status=200, body=body
                )
    return contract.Call(body, cost=_cost(body, config), job_id=job_id)


def _cost(body: dict, config: Azure) -> contract.Cost:
    """The Standard (layout) pages the analysis states at the list price per page; one page when it states
    none, since each call sends a single page."""
    usage = (body.get("usage") or {}) if isinstance(body.get("usage") or {}, dict) else {}
    stated = [usage.get(k) for k in ("documentPagesStandard", "documentPagesStandardInline")]
    pages = sum(n for n in stated if isinstance(n, (int, float)) and not isinstance(n, bool))
    if pages > 0:
        source = "usage.documentPagesStandard x usd_per_page"
    else:
        pages, source = 1, "1 page per call (a single-page input) x usd_per_page"
    return contract.Cost.at_rate(pages, config.usd_per_page, source)


def parse(raw: dict, request: contract.Request, config: Azure | None = None) -> tuple[dict, dict]:
    """The outputs in a finished analysis: markdown with header comments unwrapped, and blocks."""
    with adapter.reading("the analysis's contents"):
        contents = (raw.get("result") or {}).get("contents") or []
        if not contents:
            raise errors.SystemFailed(f"succeeded with no contents: {str(raw)}", status=200)
        md = PAGE_MARKER.sub(lambda m: m[1], contents[0].get("markdown") or "")
    outputs, errs = {}, {}
    for o in request.outputs:
        if o == "html":
            outputs[o] = markdown.to_html(md)
        if o == "blocks":
            try:
                with adapter.reading("the analysis's paragraphs, tables and figures"):
                    outputs[o] = layout_blocks(contents[0])
            except errors.SystemFailed as exc:
                errs[o] = errors.unread(exc)
    return outputs, errs
