"""Granite Docling V2 2B's server: steps 1 to 4 of providers/granite_docling.py, asking vLLM as the model
card's client does and converting the reply with docling-core.

`Handler` says what the server answers and how it runs.
"""

import argparse
import base64
import importlib.metadata
import io
import json
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

VLLM = os.environ.get("VLLM_URL", "http://127.0.0.1:8000")
MODEL = "granite-docling"  # vLLM's name for the weights start.sh serves
# The model card's prompt: the default one converts the whole page.
PROMPT = "<doclang>"
# Note: every request sets these, from the adapter's options (the vendor's values by default).
SETTINGS = ("temperature", "max_tokens", "dpi")
TIMEOUT_S = 900.0
KEY = os.environ.get("OPB_ENDPOINT_KEY")
# What it serves, as start.sh started it; in every reply.
SERVED = {"weights": os.environ.get("WEIGHTS"), "revision": os.environ.get("REVISION")}
# The model's end-of-text token, which the card's example removes from the end of the reply.
EOS = "<|end_of_text|>"
_ROOT_TAGS = re.compile(r"</?doclang\b[^>]*>")
# Note: pdfium isn't thread-safe (the chandra-ocr, dots-mocr and deepseek-ocr servers lock it too); requests
# arrive on many threads, so pages render one at a time. Concurrent renders can crash the server.
RENDER = threading.Lock()


def render(pdf: bytes, dpi: int):
    """A PDF's first page as the model card renders one: pypdfium2 at `dpi` (144, "for example with
    `pypdfium2` at **144 DPI**"), in RGB."""
    import pypdfium2 as pdfium

    with RENDER:
        doc = pdfium.PdfDocument(pdf)
        try:
            return doc[0].render(scale=dpi / 72).to_pil().convert("RGB")
        finally:
            doc.close()


def data_url(data: bytes, suffix: str, dpi: int) -> str:
    """The page as the card's client sends it: a data URL of the file's bytes with the file's media type.
    A PDF has no image file, so its first page is rendered and sent as a PNG."""
    if suffix.lower() == ".pdf":
        buf = io.BytesIO()
        render(data, dpi).save(buf, format="PNG")
        data, kind = buf.getvalue(), "image/png"
    else:
        kind = mimetypes.types_map.get(suffix.lower(), "image/png")
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def blank(doclang: str) -> bool:
    """Whether the reply holds nothing to convert: empty, or only the root tags (`<doclang></doclang>`, the
    card's answer when the requested content is absent)."""
    return not _ROOT_TAGS.sub("", doclang).strip()


def convert(doclang: str) -> dict:
    """docling-core's conversion of a reply, as the card's export section does it: `DocLangDocDeserializer`
    to a `DoclingDocument`, then its HTML export, with every item's label, text and box."""
    from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer
    from docling_core.types.doc import TableItem

    doc = DocLangDocDeserializer().deserialize_str(doclang)
    items = []
    for item, _ in doc.iterate_items():
        provs = [p for p in item.prov if p.page_no in doc.pages]
        if not provs:
            continue
        page_no = provs[0].page_no
        height = doc.pages[page_no].size.height
        boxes = [p.bbox.to_top_left_origin(height) for p in provs if p.page_no == page_no]
        box = [
            min(b.l for b in boxes),
            min(b.t for b in boxes),
            max(b.r for b in boxes),
            max(b.b for b in boxes),
        ]
        if isinstance(item, TableItem):
            cells = sorted(
                item.data.table_cells, key=lambda c: (c.start_row_offset_idx, c.start_col_offset_idx)
            )
            text = " ".join(c.text for c in cells if c.text)
        else:
            text = getattr(item, "text", "") or ""
        items.append({"label": item.label.value, "text": text, "bbox": box, "page_no": page_no})
    out = {"html": doc.export_to_html(), "items": items}
    if doc.pages:
        first = doc.pages[min(doc.pages)]
        out["page"] = {"width": first.size.width, "height": first.size.height}
    return out


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def vllm_version() -> str | None:
    try:
        return httpx.get(f"{VLLM}/version", timeout=10).json().get("version")
    except (httpx.HTTPError, ValueError):
        return None


def parse(data: bytes, suffix: str, s: dict) -> dict:
    content = [
        {"type": "image_url", "image_url": {"url": data_url(data, suffix, s["dpi"])}},
        {"type": "text", "text": PROMPT},
    ]
    # Note: `skip_special_tokens` false is the card's: DocLang's tags and locations are special tokens.
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "temperature": s["temperature"],
        "max_tokens": s["max_tokens"],
        "skip_special_tokens": False,
    }
    r = httpx.post(f"{VLLM}/v1/chat/completions", json=body, timeout=TIMEOUT_S)
    r.raise_for_status()
    completion = r.json()
    said = ((completion.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    doclang = said.removesuffix(EOS).strip()
    vendor = {"docling-core": package_version("docling-core"), "vllm": vllm_version()}
    if blank(doclang):
        return {"completion": completion, "doclang": doclang, "blank": True, "vendor": vendor}
    return {"completion": completion, "doclang": doclang, "vendor": vendor, **convert(doclang)}


def settings(body: dict) -> dict:
    """The request's settings, exactly SETTINGS."""
    s = body["settings"]
    if set(s) != set(SETTINGS):
        raise ValueError(f"settings must name exactly {sorted(SETTINGS)}, not {sorted(s)}")
    return s


class Handler(BaseHTTPRequestHandler):
    """The model card's page render and request around the vLLM serving the model, then docling-core's
    conversion of the reply; how a page is processed is set out step by step in the adapter's docstring.

        GET  /health    200 once up
        GET  /served    what it serves: {weights, revision}, as each answer says
        POST /parse     {"page": base64 file, "suffix": ".pdf" or the image's,
                        "settings": {"temperature", "max_tokens", "dpi"}}
                        -> {"completion": the model's chat completion, "doclang": its reply, "blank": true for
                        a reply with nothing in it, else "html" (the document's HTML export) and "items"
                        (each one's label, text and box from the top left, in the units of "page", the first
                        page's {"width", "height"}), "vendor": package versions, "served"}
    """

    def do_GET(self):
        if self.path == "/served":
            return self._send(200, SERVED)
        self._send(200 if self.path == "/health" else 404, {"ok": self.path == "/health"})

    def do_POST(self):
        if self.path != "/parse":
            return self._send(404, {"error": f"no route {self.path}"})
        if KEY and self.headers.get("Authorization") != f"Bearer {KEY}":
            return self._send(401, {"error": "a bearer token (OPB_ENDPOINT_KEY) is needed"})
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self._send(
                200,
                {**parse(base64.b64decode(body["page"]), body["suffix"], settings(body)), "served": SERVED},
            )
        except httpx.TimeoutException as exc:
            self._send(504, {"error": f"vLLM timed out: {exc}"})
        except httpx.HTTPStatusError as exc:
            self._send(502, {"error": f"vLLM answered {exc.response.status_code}: {exc.response.text[:300]}"})
        except Exception as exc:  # noqa: BLE001 - every failure goes back to the client as an answer
            self._send(500, {"error": f"{type(exc).__name__}: {exc}"[:500]})

    def _send(self, status: int, body: dict):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    ThreadingHTTPServer(("0.0.0.0", ap.parse_args().port), Handler).serve_forever()
