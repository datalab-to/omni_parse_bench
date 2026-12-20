"""Granite Docling V2 2B's adapter: its request, its reading of a DocLang reply as docling-core converted
it, a blank page, and the weights it refuses. The server's conversion is checked where docling-core is
installed (it is not an opb dependency).

The sample is DocLang as docling-core's own serializer writes it in compact form, the spelling of the model's
tokens (`<location value="40"/>` and the tags are single tokens); it is not an answer recorded from the model.
Its raw answer is what the server returns for it (`server.convert`, docling-core 2.109.0).
"""

import importlib.util
import json
from pathlib import Path

import pytest
from support.paths import TESTS_DIR

from omni_parse_bench.harness import contract, http
from omni_parse_bench.harness.providers import docling, granite_docling
from omni_parse_bench.reading import views

SAMPLES = TESTS_DIR / "data" / "fixtures" / "granite_docling"
SERVER = Path(granite_docling.__file__).parent / "serve" / "granite-docling" / "server.py"
EOS = "<|end_of_text|>"


def _raw() -> dict:
    return json.loads((SAMPLES / "sample_raw.json").read_text())


def _server():
    """The server module, loaded from its file (its imports of docling-core are inside its functions)."""
    pytest.importorskip("httpx")
    spec = importlib.util.spec_from_file_location("granite_docling_server", SERVER)
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    return server


def _parse(raw: dict, outputs=frozenset({"html", "blocks"}), **options):
    config = granite_docling.GraniteDocling(**options)
    (asked,) = config.requests(outputs)
    return config.parse(raw, contract.Request(asked.outputs, asked.sent))


def test_the_request_is_the_model_cards_and_names_what_ran():
    config = granite_docling.GraniteDocling()
    (request,) = config.requests(frozenset({"html", "blocks"}))
    sent = request.sent
    assert request.outputs == frozenset({"html", "blocks"})
    assert sent["weights"] == "ibm-granite/granite-docling-v2-2b@1188de9c73d1944d15bbd03ea8691fffe9d1ac09"
    assert sent["prompt"] == "<doclang>" and sent["skip_special_tokens"] is False
    assert sent["settings"] == http.settings(config) == {"temperature": 0.0, "max_tokens": 16384, "dpi": 144}
    assert "docling-core 2.109.0" in sent["package"] and "transformers 5.23.0" in sent["package"]
    assert config.requests(frozenset()) == []


def test_the_request_asks_only_the_outputs_the_adapter_supports():
    (request,) = granite_docling.GraniteDocling().requests(frozenset({"html", "markdown"}))
    assert request.outputs == frozenset({"html"})


def test_weights_its_server_does_not_serve_are_refused():
    config = granite_docling.GraniteDocling(
        served={"weights": "ibm-granite/granite-docling-v2-500m", "revision": "main"}
    )
    with pytest.raises(ValueError, match="granite-docling-v2-500m"):
        config.requests(frozenset({"html"}))


def test_html_is_doclings_export_and_blocks_are_its_items_on_the_pages_grid():
    raw = _raw()
    outs, errs = _parse(raw)
    assert errs == {}
    text = views.text(outs["html"])
    for said in (
        "Annual Report 2026",
        "1. Results",
        "Revenue grew 12%",
        "First point",
        "Sales",
        "Figure 1",
        "Page 1",
    ):
        assert said in text
    # a formula's LaTeX annotation is read as the formula, as for Docling's own export
    assert 'encoding="application/x-tex"' in outs["html"] and 'encoding="TeX"' not in outs["html"]
    labels = [b["label"] for b in outs["blocks"]]
    assert labels == [
        "page_furniture",
        "heading",
        "text",
        "equation",
        "list",
        "list",
        "table",
        "caption",
        "figure",
        "page_furniture",
    ]
    assert outs["blocks"][1]["bbox"] == [40 / 512, 60 / 512, 240 / 512, 80 / 512]
    assert all(0 <= x <= 1 for b in outs["blocks"] for x in b["bbox"])


def test_html_only_asks_for_no_blocks():
    outs, errs = _parse(_raw(), frozenset({"html"}))
    assert errs == {} and set(outs) == {"html"}


def test_a_label_no_table_has_fails_the_blocks_and_keeps_the_html():
    raw = _raw()
    item = {"label": "brand_new", "text": "x", "bbox": [0, 0, 10, 10], "page_no": 1}
    outs, errs = _parse({**raw, "items": [*raw["items"], item]})
    assert "blocks" in errs and "brand_new" in str(errs["blocks"]) and outs["html"] == _parse(raw)[0]["html"]


def test_a_blank_reply_is_a_blank_page():
    empty = {"choices": [{"finish_reason": "stop", "message": {"content": "<doclang></doclang>"}}]}
    outs, errs = _parse({"completion": empty, "doclang": "<doclang></doclang>", "blank": True})
    assert (outs, errs) == ({"html": "", "blocks": []}, {})


def test_a_reply_cut_at_a_failure_is_not_a_blank_page():
    from omni_parse_bench.harness import errors

    cut = {"choices": [{"finish_reason": "content_filter", "message": {"content": ""}}]}
    with pytest.raises(errors.SystemFailed):
        _parse({"completion": cut, "doclang": "", "blank": True})


def test_the_server_converts_the_sample_as_the_saved_answer_says():
    pytest.importorskip("docling_core")
    server = _server()
    doclang = (SAMPLES / "sample.doclang").read_text()
    raw = _raw()
    assert server.convert(doclang) == {k: raw[k] for k in ("html", "items", "page")}
    assert not server.blank(doclang)


@pytest.mark.parametrize(
    "said",
    ["", "  ", "<doclang></doclang>", '<doclang version="0.10"> </doclang>', "<doclang></doclang>" + EOS],
)
def test_the_server_calls_a_reply_with_no_content_blank(said):
    server = _server()
    assert server.blank(said.removesuffix(EOS).strip())


class _Reply:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass

    def json(self):
        return {
            "id": "c1",
            "choices": [{"finish_reason": "stop", "message": {"content": self.content}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 7},
        }


def _ask(server, monkeypatch, tmp_path, content, name="page.png", settings=None):
    from PIL import Image

    sent = {}
    monkeypatch.setattr(
        server.httpx, "post", lambda url, json, timeout: sent.update(url=url, body=json) or _Reply(content)
    )
    monkeypatch.setattr(server, "vllm_version", lambda: "0.35.0rc1")
    Image.new("RGB", (64, 32), "white").save(page := tmp_path / name)
    out = server.parse(
        page.read_bytes(), page.suffix, settings or {"temperature": 0.0, "max_tokens": 16384, "dpi": 144}
    )
    return sent, out


def test_the_server_asks_vllm_as_the_card_does_and_converts_the_reply(monkeypatch, tmp_path):
    pytest.importorskip("docling_core")
    server = _server()
    doclang = (SAMPLES / "sample.doclang").read_text()
    sent, out = _ask(server, monkeypatch, tmp_path, doclang + EOS)
    body = sent["body"]
    image, prompt = body["messages"][0]["content"]
    assert sent["url"].endswith("/v1/chat/completions") and body["model"] == "granite-docling"
    assert image["type"] == "image_url" and image["image_url"]["url"].startswith("data:image/png;base64,")
    assert prompt == {"type": "text", "text": "<doclang>"}
    assert (body["temperature"], body["max_tokens"], body["skip_special_tokens"]) == (0.0, 16384, False)
    assert out["doclang"] == doclang and "blank" not in out and out["vendor"]["vllm"] == "0.35.0rc1"
    assert {k: out[k] for k in ("html", "items", "page")} == {k: _raw()[k] for k in ("html", "items", "page")}


def test_the_server_marks_an_empty_doclang_reply_blank(monkeypatch, tmp_path):
    server = _server()
    _, out = _ask(server, monkeypatch, tmp_path, "<doclang></doclang>" + EOS)
    assert out["blank"] is True and "html" not in out


def test_the_server_renders_a_pdfs_first_page_at_the_settings_dpi(monkeypatch, tmp_path):
    pdfium = pytest.importorskip("pypdfium2")
    server = _server()
    doc = pdfium.PdfDocument.new()
    doc.new_page(72, 36)
    doc.new_page(10, 10)
    doc.save(pdf := tmp_path / "p.pdf")
    import base64
    from io import BytesIO

    from PIL import Image

    url = server.data_url(pdf.read_bytes(), ".pdf", 144)
    image = Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert url.startswith("data:image/png;base64,") and image.size == (144, 72)


def test_the_server_renders_one_page_at_a_time_so_threads_can_share_pdfium(tmp_path):
    pdfium = pytest.importorskip("pypdfium2")
    from concurrent.futures import ThreadPoolExecutor

    server = _server()
    doc = pdfium.PdfDocument.new()
    doc.new_page(72, 36)
    doc.save(pdf := tmp_path / "p.pdf")
    data = pdf.read_bytes()
    held = []

    class Spy:
        """The server's lock, noting whether it is held when a page is opened."""

        def __init__(self, lock):
            self.lock = lock

        def __enter__(self):
            self.lock.acquire()
            held.append(True)

        def __exit__(self, *exc):
            self.lock.release()

    server.RENDER = Spy(server.RENDER)
    with ThreadPoolExecutor(8) as pool:
        images = list(pool.map(lambda _: server.render(data, 144), range(8)))
    assert len(images) == 8 and all(i.size == (144, 72) for i in images)
    assert len(held) == 8  # every render took the lock


def test_the_server_refuses_settings_it_does_not_take():
    server = _server()
    with pytest.raises(ValueError, match="settings must name exactly"):
        server.settings({"settings": {"temperature": 0.0}})
    assert server.settings({"settings": dict.fromkeys(server.SETTINGS, 1)})


def test_every_label_docling_core_gives_is_in_docling_adapters_table():
    labels = pytest.importorskip("docling_core.types.doc.labels")
    unknown = {x.value for x in labels.DocItemLabel} - set(docling.LABELS) - docling.DROPPED
    assert not unknown, f"decide the label of {sorted(unknown)} (docs/providers.md)"
