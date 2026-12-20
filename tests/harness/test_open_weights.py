"""The open models' providers read real saved answers and send their options' sampling.

Each fixture in fixtures/open_weights/ is one answer from the October 2026 runs (the record's `raw`,
trimmed of fields no adapter reads), with the provider and options of the run. No adapter imports
its vendor's code (that runs on the model's server, providers/serve/), so every fixture is read here.
"""

import json
from pathlib import Path

import pytest
from omni_bench_core import adapter as core
from omni_bench_core import run as runs
from support.paths import TESTS_DIR

from omni_parse_bench import harness
from omni_parse_bench.harness import contract, errors
from omni_parse_bench.reading import views

HERE = TESTS_DIR / "data" / "fixtures" / "open_weights"
FIXTURES = sorted(HERE.glob("*.json"))


def _read(fixture: Path, outputs: frozenset[str] | None = None) -> tuple[dict, dict, dict]:
    """A fixture's answer read by its provider, for the outputs its request asked for."""
    fx = json.loads(fixture.read_text())
    api = harness.system(fx["provider"], fx["options"])
    (asked,) = api.requests(outputs or api.SUPPORTS)
    sent = fx["sent"] if fx["sent"] is not None else asked.sent
    outs, errs = api.parse(fx["raw"], contract.Request(asked.outputs, sent))
    return fx, outs, errs


@pytest.mark.parametrize("fixture", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_a_saved_answer_gives_every_output_its_adapter_supports(fixture):
    fx, outs, errs = _read(fixture)
    assert errs == {}, errs
    assert views.text(outs["html"]).strip()
    if "blocks" in outs:
        assert outs["blocks"] and all(b["label"] in views.LABELS for b in outs["blocks"])


def _taken() -> dict[str, frozenset[str]]:
    """Each serve folder whose server takes exactly its `SETTINGS`, by folder name: those settings, read
    from its server.py (which imports the vendor's code, so it isn't imported here)."""
    import ast

    def constant(x: ast.expr) -> bool:
        kinds = (ast.Tuple, ast.BinOp, ast.Add, ast.Name, ast.Constant, ast.Load)
        return all(isinstance(n, kinds) for n in ast.walk(x))

    out = {}
    for p in sorted((Path(harness.__file__).parent / "providers" / "serve").glob("*/server.py")):
        env: dict = {}  # its module-level tuples of names, in order (`SETTINGS = SAMPLING + ("dpi",)`)
        for node in ast.parse(p.read_text()).body:
            named = isinstance(node, ast.Assign) and [type(t) for t in node.targets] == [ast.Name]
            if named and constant(node.value):
                env[node.targets[0].id] = eval(compile(ast.Expression(node.value), str(p), "eval"), {}, env)
        if "SETTINGS" in env:
            out[p.parent.name] = frozenset(env["SETTINGS"])
    return out


TAKEN = _taken()
SERVED = sorted(n for n, c in harness.ADAPTERS.items() if getattr(c, "SERVE", None) in TAKEN)


@pytest.mark.parametrize("name", SERVED)
def test_a_served_adapter_sends_exactly_the_settings_its_server_takes(name, monkeypatch, tmp_path):
    from PIL import Image

    from omni_parse_bench.harness import http

    class Sent(Exception):
        pass

    bodies = []

    def post(url, body, deadline, key=None):
        bodies.append(body)
        raise Sent

    monkeypatch.setattr(http, "post", post)
    Image.new("RGB", (64, 64), "white").save(page := tmp_path / "page.png")
    api = harness.ADAPTERS[name]()
    with pytest.raises(Sent):
        api.send(page, api.requests(api.SUPPORTS)[0], timeout=10)
    assert set(bodies[0]["settings"]) == TAKEN[api.SERVE], "an option the adapter applies itself isn't sent"


def test_every_open_weight_fixture_names_a_known_provider():
    for p in FIXTURES:
        fx = json.loads(p.read_text())
        harness.system(fx["provider"], fx["options"])


def test_indra_ocr_120_tracks_the_package_defaults_and_model_revision():
    from omni_parse_bench.harness.providers import indra_ocr

    config = indra_ocr.IndraOcr()
    request = config.requests(config.SUPPORTS)[0]
    assert indra_ocr.PACKAGE == "indra-ocr==1.2.0"
    assert config.served == {"weights": "datalab-to/indra-ocr", "revision": "v1.2.0"}
    assert request.sent["package"] == indra_ocr.PACKAGE
    assert request.sent["settings"]["math"] is True
    assert set(indra_ocr.LABELS) == {
        "Text",
        "Table-Of-Contents",
        "Section-Header",
        "Page-Header",
        "Page-Footer",
        "List-Group",
        "Caption",
        "Footnote",
        "Table",
        "Form",
    }


def test_indra_ocr_server_counts_cores_on_linux_and_macos(monkeypatch):
    import importlib.util

    path = Path(harness.__file__).parent / "providers" / "serve" / "indra-ocr" / "server.py"
    spec = importlib.util.spec_from_file_location("indra_ocr_server", path)
    assert spec and spec.loader
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    monkeypatch.setattr(server.os, "sched_getaffinity", lambda _: {0, 1}, raising=False)
    assert server.usable_cores() == 2
    monkeypatch.delattr(server.os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(server.os, "cpu_count", lambda: 4)
    assert server.usable_cores() == 4


def test_a_chandra_picture_description_is_alt_text_not_page_text():
    _, outs, _ = _read(HERE / "chandra_ocr.json", frozenset({"html"}))
    described = "The seal of the National Archives"
    assert described not in views.text(outs["html"], alt=False)
    assert described in views.text(outs["html"])
    assert "CODE OF FEDERAL" in views.text(outs["html"], alt=False)


def test_chandra_markdown_is_the_packages_and_headers_go_only_when_asked():
    from omni_parse_bench.harness.providers import chandra_ocr

    fx = json.loads((HERE / "chandra_ocr.json").read_text())
    both = frozenset({"html", "markdown"})
    (kept,) = chandra_ocr.ChandraOcr().requests(both)
    outs, errs = chandra_ocr.parse(fx["raw"], kept, chandra_ocr.ChandraOcr())
    assert not errs and "AUTHENTICATED" in outs["markdown"] and "CODE OF FEDERAL" in outs["markdown"]
    assert "AUTHENTICATED" in views.text(outs["html"])
    dropped = chandra_ocr.ChandraOcr(headers_footers=False)
    outs, _ = chandra_ocr.parse(fx["raw"], dropped.requests(both)[0], dropped)
    assert "AUTHENTICATED" not in outs["markdown"] and "AUTHENTICATED" not in views.text(outs["html"])
    assert "CODE OF FEDERAL" in outs["markdown"]


def test_a_chandra_diagram_is_alt_text_not_page_text_nor_dropped():
    from omni_parse_bench.harness.providers import chandra_ocr

    request = chandra_ocr.ChandraOcr().requests(frozenset({"html"}))[0]
    raw = {
        "completion": {"choices": [{"message": {"content": "..."}, "finish_reason": "stop"}]},
        "blocks": [
            {"label": "Text", "raw": "Intro", "html": "<p>Intro</p>"},
            {"label": "Diagram", "raw": "<p>Model Series</p>", "html": "<p>Model Series</p>"},
        ],
    }
    outs, _ = chandra_ocr.parse(raw, request)
    assert "Model Series" in views.text(outs["html"])
    assert "Model Series" not in views.text(outs["html"], alt=False)


def test_a_hunyuan_chart_is_alt_text_not_page_text():
    from omni_parse_bench.harness.providers import hunyuan

    said = json.dumps(
        [
            {"layout_type": "paragraph", "bbox": "(0,0),(9,0),(9,9),(0,9)", "text": "Sales by year"},
            {"layout_type": "chart", "bbox": "(0,10),(9,10),(9,90),(0,90)", "text": "| 2024 | 12 |"},
        ]
    )
    page = hunyuan.page_text(said)
    assert "Sales by year" in page and "<img alt=" in page
    assert "12" not in views.text(page, alt=False)


def test_a_nemotron_picture_or_chart_is_alt_text_not_page_text():
    from omni_parse_bench.harness.providers import nemotron_parse

    doc = {
        "blocks": [
            {"class": "Title", "bbox": [0, 0, 1, 0.1], "content": "Sales"},
            {"class": "Picture", "bbox": [0, 0.1, 1, 0.5], "content": "LOGO TEXT"},
            {
                "class": "Chart",
                "bbox": [0, 0.5, 1, 0.9],
                "content": "<table><tr><td>2024</td><td>12</td></tr></table>",
            },
        ]
    }
    request = nemotron_parse.requests(frozenset({"html", "blocks"}), nemotron_parse.NemotronParse())[0]
    outs, errs = nemotron_parse.parse({"document": doc}, request)
    assert errs == {} and [b["label"] for b in outs["blocks"]] == ["heading", "figure", "figure"]
    assert "Sales" in views.text(outs["html"], alt=False) and "<h1>" in outs["html"]
    for kept in ("LOGO TEXT", "12"):
        assert kept in views.text(outs["html"]) and kept not in views.text(outs["html"], alt=False)


def test_nemotron_defaults_to_triple_but_single_remains_available():
    from omni_parse_bench.harness.providers import nemotron_parse

    default = nemotron_parse.NemotronParse()
    single = nemotron_parse.NemotronParse(mode="single")
    double = nemotron_parse.NemotronParse(mode="double")
    assert default.mode == "triple"
    assert nemotron_parse.requests(nemotron_parse.SUPPORTS, default)[0].sent["settings"]["mode"] == "triple"
    assert single.mode == "single"
    assert nemotron_parse.requests(nemotron_parse.SUPPORTS, single)[0].sent["settings"]["mode"] == "single"
    assert double.mode == "double"
    assert nemotron_parse.requests(nemotron_parse.SUPPORTS, double)[0].sent["settings"]["mode"] == "double"


def test_a_nemotron_reply_cut_at_the_token_limit_has_no_document_and_keeps_its_answer(tmp_path, monkeypatch):
    """The client raises on a reply cut at its token limit and returns no document; the page has none."""
    from PIL import Image

    from omni_parse_bench.harness import http
    from omni_parse_bench.harness.providers import nemotron_parse

    answer = {
        "error": "fullpage generation failed or is incomplete (finish_reason='length')",
        "stage": "fullpage",
        "response": {"raw_out": "a a a", "finish_reason": "length"},
        "responses": [{"finish_reason": "length", "usage": {"prompt_tokens": 9, "completion_tokens": 8744}}],
        "served": {"weights": "nvidia/Nemotron-3.5-Parse", "revision": "62cb1e4"},
    }
    monkeypatch.setattr(http, "post", lambda *a, **k: answer)
    Image.new("RGB", (64, 64), "white").save(page := tmp_path / "p.png")
    config = nemotron_parse.NemotronParse()
    with pytest.raises(errors.SystemFailed) as got:
        nemotron_parse.call(page, nemotron_parse.requests(nemotron_parse.SUPPORTS, config)[0], config=config)
    assert not got.value.transient and json.loads(got.value.body) == answer
    assert got.value.cost.tokens_out == 8744


def test_an_unknown_label_fails_the_blocks_only():
    from omni_parse_bench.harness.providers import unlimited

    reply = (
        "<|det|>text [0, 0, 500, 100]<|/det|>Kept\n<|det|>no_such_label [0, 100, 500, 200]<|/det|>Also kept"
    )
    request = unlimited.UnlimitedOcr().requests(frozenset({"html", "blocks"}))[0]
    raw = {"completion": {"choices": [{"message": {"content": reply}, "finish_reason": "stop"}]}}
    outs, errs = unlimited.parse(raw, request)
    assert "Also kept" in views.text(outs["html"]) and "blocks" in errs and "blocks" not in outs


def test_unlimited_ocr_2_reads_the_servers_markdown_and_its_block_markers():
    from omni_parse_bench.harness.providers import unlimited_ocr2

    api = harness.system("unlimited-ocr-2")
    request = api.requests(frozenset({"html", "blocks"}))[0]
    assert request.sent["model"] == "baidu/Unlimited-OCR-2" and api.served["weights"] == unlimited_ocr2.MODEL
    reply = (
        "<PAGE><BLOCK>title<LEVEL1>[100, 50, 900, 80]<FORK>Heading\n"
        "<BLOCK>cross_text[100, 100, 500, 900]<FORK>Body $x$<MERGE>\n"
        "<BLOCK>page_number[861, 959, 880, 970]<FORK>21"
    )
    raw = {
        "completion": {"choices": [{"message": {"content": reply}, "finish_reason": "stop"}]},
        "markdown": "# Heading\n\nBody $x$\n\n21",
    }
    outs, errs = api.parse(raw, request)
    assert errs == {} and "<h1>" in outs["html"] and "BLOCK" not in outs["html"]
    assert [(b["label"], b["text"]) for b in outs["blocks"]] == [
        ("heading", "Heading"),
        ("text", "Body $x$"),
        ("page_furniture", "21"),
    ], outs["blocks"]
    assert outs["blocks"][0]["bbox"] == [0.1, 0.05, 0.9, 0.08]


def test_unlimited_ocr_2_reads_its_padded_inline_math_as_math():
    """The model pads most of its inline math, `$ x $`, which markdown reads as text; prices stay prices."""
    from omni_parse_bench.harness.providers import unlimited_ocr2

    said = r"time  $ \mathcal{O}(2^{M}) $ . Then"
    assert unlimited_ocr2.tight(said) == r"time  $\mathcal{O}(2^{M})$ . Then"
    for same in ("costs $5 and $6", "a $x$ b", "$$ x^2 $$"):
        assert unlimited_ocr2.tight(same) == same


def test_surya_ocr_2_5_reads_the_packages_result_as_surya_ocr_2s():
    """The package returns Surya OCR 2.5's page as it returns Surya OCR 2's, so the two read it alike."""
    from omni_parse_bench.harness.providers import surya_ocr25

    fx = json.loads((HERE / "surya_ocr.json").read_text())
    api, before = harness.system("surya-ocr-2.5"), harness.system("surya-ocr")
    request = api.requests(frozenset({"html", "blocks"}))[0]
    assert request.sent["weights"] == api.served["weights"] == surya_ocr25.WEIGHTS
    assert (surya_ocr25.WEIGHTS, request.sent["package"]) == ("datalab-to/surya-ocr-2.5", "surya-ocr==0.23.0")
    assert api.parse(fx["raw"], request) == before.parse(fx["raw"], request)


def test_an_open_models_malformed_block_or_unknown_label_fails_the_blocks_only():
    """A block with no box, or a type LABELS lacks, fails the blocks output only; the html is still graded."""
    from omni_parse_bench.harness.providers import dots, mineru

    request = mineru.MinerU().requests(frozenset({"html", "blocks"}))[0]
    raw = {"markdown": "Kept", "blocks": [{"type": "no_such_label", "bbox": [0, 0, 1, 1], "content": "Kept"}]}
    for blocks in (raw["blocks"], [{"type": "text", "content": "no box"}], ["not an object"]):
        outs, errs = mineru.parse(raw | {"blocks": blocks}, request)
        assert "Kept" in views.text(outs["html"]) and "blocks" in errs and "blocks" not in outs, blocks
    request = dots.Dots().requests(frozenset({"html", "blocks"}))[0]
    raw = {
        "markdown": "Kept",
        "image_size": [100, 100],
        "cells": [{"category": "Text", "bbox": [0, 0, 50], "text": "Kept"}],
    }
    outs, errs = dots.parse(raw, request)
    assert "Kept" in views.text(outs["html"]) and "blocks" in errs and "blocks" not in outs
    with pytest.raises(KeyError):
        mineru.parse({"markdown": "Kept"}, request._replace(outputs=frozenset({"blocks"})))


def test_an_api_vendors_malformed_blocks_fail_the_blocks_only():
    request = harness.system("datalab").requests(frozenset({"html", "blocks"}))[0]
    raw = {
        "html": "<p>Kept</p>",
        "chunks": {
            "page_info": {"0": {"bbox": [0, 0, 10, 10]}},
            "blocks": [{"block_type": "Text", "bbox": [0, 0, 5], "page": 0}],
        },
    }
    outs, errs = harness.system("datalab").parse(raw, request)
    assert outs["html"] == "<p>Kept</p>" and "blocks" in errs and "blocks" not in outs


def test_an_infinity_reply_cut_at_the_token_limit_keeps_its_complete_elements():
    """The server reads a cut reply up to its last complete element, as the SDK does; the adapter keeps it."""
    from omni_parse_bench.harness.providers import infinity

    request = infinity.Infinity().requests(frozenset({"html", "blocks"}))[0]
    raw = {
        "completion": {"choices": [{"message": {"content": "..."}, "finish_reason": "length"}]},
        "json": '[{"bbox": [0, 0, 500, 100], "category": "text", "text": "Whole"}]',
        "markdown": "Whole",
    }
    outs, errs = infinity.parse(raw, request)
    assert "Whole" in views.text(outs["html"]) and len(outs["blocks"]) == 1


def test_a_reply_cut_at_the_token_limit_is_read_as_it_is():
    """As the vendor's own client reads it; a reply that stopped for another reason fails."""
    from omni_parse_bench.harness.providers import nanonets

    request = nanonets.Nanonets().requests(frozenset({"html"}))[0]
    cut = {"choices": [{"message": {"content": "text"}, "finish_reason": "length"}]}
    assert "text" in nanonets.parse(cut, request)[0]["html"]
    with pytest.raises(errors.SystemFailed):
        nanonets.parse({"choices": [{"message": {"content": "text"}, "finish_reason": "abort"}]}, request)


def test_a_model_without_layout_is_never_asked_for_blocks(tmp_path, monkeypatch):
    """Nanonets reads html only, so a page that wants blocks too is asked for html alone."""
    from omni_parse_bench.harness import http
    from omni_parse_bench.harness.providers import llm

    (pdf := tmp_path / "p.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(llm, "image", lambda *a: b"png")
    served = {"weights": "org/model", "revision": "main"}
    monkeypatch.setattr(http, "served", lambda *a: ("org/model@main", served))
    monkeypatch.setattr(
        llm,
        "chat",
        lambda *a, **k: {"choices": [{"message": {"content": "# Title"}, "finish_reason": "stop"}]},
    )
    record = core.predict(harness.system("nanonets-ocr"), harness.Input(pdf, frozenset({"html", "blocks"})))
    [page] = record["output"]["pages"]
    assert list(page) == ["html"] and "Title" in views.text(page["html"])


def folder(provider: str, **options) -> dict:
    """What a run of `provider` at `options` answers, on one question (`omni_bench_core.run.identity`)."""
    return runs.identity(harness.system(provider, options), {"dataset": "d", "task": "parse"})


def test_an_llm_run_is_named_after_its_model():
    s = harness.system("openai/gpt-5.6-sol")
    assert runs.folder_name(s, "20261021-160012-3f9a") == "openai__gpt-5.6-sol-20261021-160012-3f9a"
    assert folder("openai/gpt-5.6-sol") != folder("openai/gpt-5.5")


def _adapter(mod):
    """The adapter class a provider module defines."""
    return next(
        v
        for v in vars(mod).values()
        if isinstance(v, type) and issubclass(v, harness.Parser) and v.__module__ == mod.__name__
    )


def _changed(config):
    """`config` with every number among its settings changed."""
    import dataclasses

    new = {
        f.name: getattr(config, f.name) * 2 + (0.5 if f.type in (float, "float") else 1)
        for f in dataclasses.fields(config)
        if f.type in (int, float, "int", "float")
    }
    return dataclasses.replace(config, **new)


@pytest.mark.parametrize(
    "name",
    [
        "chandra_ocr",
        "deepseek_ocr",
        "dots",
        "granite_docling",
        "hunyuan",
        "infinity",
        "lighton",
        "nemotron_parse",
        "olmocr",
        "ovisocr",
        "ovisocr2",
        "ovisocr3",
        "paddleocr_vl",
        "surya_ocr",
        "surya_ocr25",
        "unlimited",
        "unlimited_ocr2",
    ],
)
def test_a_server_gets_every_setting_from_the_config(name, tmp_path, monkeypatch):
    """The server holds no setting of its own: the adapter sends its options, so an option changes it,
    and the request records it, so the run is named for it."""
    import importlib

    from PIL import Image

    from omni_parse_bench.harness import http

    mod = importlib.import_module(f"omni_parse_bench.harness.providers.{name}")
    config = _changed(_adapter(mod)())
    got = {}
    answer = {"completion": {}, "served": {"weights": "org/model", "revision": "main"}}
    monkeypatch.setattr(http, "post", lambda url, body, *a, **k: got.update(body) or answer)
    Image.new("RGB", (64, 64), "white").save(page := tmp_path / "p.png")
    mod.call(page, mod.requests(mod.SUPPORTS, config)[0], config=config)
    default = http.settings(_adapter(mod)())
    assert got["settings"] == http.settings(config) != default
    assert mod.requests(mod.SUPPORTS, config)[0].sent["settings"] == http.settings(config)


def test_nanonets_asks_vllm_with_its_config(tmp_path, monkeypatch):
    from PIL import Image

    from omni_parse_bench.harness import http
    from omni_parse_bench.harness.providers import llm, nanonets

    config = _changed(nanonets.Nanonets())
    got = {}
    served = {"weights": "org/model", "revision": "main"}
    monkeypatch.setattr(http, "served", lambda *a: ("org/model@main", served))
    monkeypatch.setattr(llm, "chat", lambda url, body, *a, **k: got.update(body) or {})
    Image.new("RGB", (64, 64), "white").save(page := tmp_path / "p.png")
    call = nanonets.call(page, nanonets.requests(frozenset({"html"}), config)[0], config=config)
    # vLLM serves the weights under <weights>@<revision>: the request names it, and the answer records it
    assert got["model"] == "org/model@main" and call.raw["served"] == served
    assert (got["temperature"], got["top_p"], got["max_tokens"]) == (
        config.temperature,
        config.top_p,
        config.max_tokens,
    )
    assert got["extra_body"] == {"repetition_penalty": config.repetition_penalty}


@pytest.mark.parametrize(
    "provider",
    [
        "chandra-ocr",
        "deepseek-ocr",
        "dots-mocr",
        "glm-ocr",
        "granite-docling",
        "hunyuan-ocr",
        "infinity-parser2",
        "lightonocr",
        "mineru",
        "monkeyocr",
        "nanonets-ocr",
        "nemotron-parse",
        "ocria-1",
        "olmocr",
        "ovisocr",
        "ovisocr2",
        "ovisocr3",
        "paddleocr-vl",
        "surya-ocr",
        "surya-ocr-2.5",
        "unlimited-ocr",
        "unlimited-ocr-2",
    ],
)
def test_a_served_model_run_is_named_by_every_option(provider):
    """Every option names the run but the server's address: the same model at another address is the same
    question, and other weights another."""
    a = folder(provider)
    assert folder(provider, base_url="https://one.example") == a
    assert folder(provider, served={"weights": "org/other", "revision": "main"}) != a
    if "max_tokens" in harness.system(provider).options():
        assert folder(provider, max_tokens=7) != a


@pytest.mark.parametrize("provider", ["chandra-ocr", "nanonets-ocr", "ocria-1"])
def test_a_server_that_refuses_the_connection_stops_the_run(provider, tmp_path):
    """Nothing listening at base_url is the same for every page: the run stops and says how to start the
    server, instead of recording each page as a failure."""
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # Note: closed on leaving, so nothing listens there.
    from PIL import Image

    Image.new("RGB", (64, 64), "white").save(pdf := tmp_path / "p.png")
    api = harness.system(provider, {"base_url": f"http://127.0.0.1:{port}"})
    with pytest.raises(Exception) as e:  # the connection error itself, with a note saying how to start it
        core.predict(api, harness.Input(pdf, frozenset({"html"})))
    note = "\n".join(getattr(e.value, "__notes__", []))
    assert f"no server at http://127.0.0.1:{port}" in note and f"providers/serve/{api.SERVE}" in note, note
    assert provider in note, note


def test_every_served_model_says_where_its_server_is():
    for name in harness.PROVIDERS:
        c = harness.adapter_class(name)
        if getattr(c(), "base_url", "").startswith("http://127.0.0.1"):
            serve = Path(harness.__file__).parent / "providers" / "serve"
            assert c.SERVE and (serve / c.SERVE).is_dir(), name
            assert not c.keys and "OPB_ENDPOINT_KEY" in c.ENV


def test_a_server_reply_must_say_what_it_serves(tmp_path, monkeypatch):
    """What answered is what the server says it serves; a server that doesn't say is out of date, which stops
    the run rather than failing the page."""
    from omni_parse_bench.harness import http
    from omni_parse_bench.harness.providers import chandra_ocr

    (page := tmp_path / "p.png").write_bytes(b"png")
    config = chandra_ocr.ChandraOcr()
    monkeypatch.setattr(http, "post", lambda *a, **k: {"completion": {}})
    with pytest.raises(ValueError, match="doesn't say what it serves"):
        http.parse(config, page, 10)
    served = {"weights": "org/model", "revision": "main"}
    monkeypatch.setattr(http, "post", lambda *a, **k: {"served": served})
    assert http.parse(config, page, 10)["served"]["weights"] == "org/model"


def test_vllm_is_asked_what_it_serves_with_the_endpoint_key(monkeypatch):
    """A model with no server.py says what it serves through vLLM's /v1/models, which needs the endpoint key
    when one is set; a refusal is a failed call with its status, not a page that reads wrong."""
    import httpx

    from omni_parse_bench.harness import budget, errors, http

    seen = {}

    def get(url, timeout, headers):
        seen.update(headers)
        status = 200 if headers.get("Authorization") == "Bearer k" else 401
        return httpx.Response(
            status, json={"data": [{"id": "org/model@main"}]}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setenv("OPB_ENDPOINT_KEY", "k")
    said = http.served("http://x", budget.Budget(10))
    assert said == ("org/model@main", {"weights": "org/model", "revision": "main"})
    monkeypatch.setenv("OPB_ENDPOINT_KEY", "wrong")
    with pytest.raises(errors.SystemFailed) as got:
        http.served("http://x", budget.Budget(10))
    assert got.value.status == 401


def _ovis_server(name):
    """A serve folder's server.py, loaded on its own: it stands alone, importing httpx and the stdlib."""
    import importlib.util

    path = Path(harness.__file__).parent / "providers" / "serve" / name / "server.py"
    spec = importlib.util.spec_from_file_location(f"serve_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ovisocr2_server_post_processing_is_the_cards():
    server = _ovis_server("ovisocr2")
    tag = '<img src="images/bbox_1_2_3_4.jpg" />'
    assert server.drop_image_tags(f"a\n\n{tag}\n\nb") == "a\n\nb"
    # a short reply is left alone; a long one that ends in a loop keeps one pass of it
    assert server.clean_truncated_repeats("x" * 100) == "x" * 100
    looped = "intro " + "abcd" * 3000
    assert server.clean_truncated_repeats(looped) == "intro abcd"
    # the card's prompt begins with a newline, which follows the image in the chat template
    assert server.PROMPT.startswith("\nExtract all readable content")


def test_ovisocr2_is_html_only_and_reads_the_servers_text():
    from omni_parse_bench.harness.providers import ovisocr2

    config = ovisocr2.OvisOcr2()
    assert ovisocr2.requests(frozenset({"blocks"}), config) == []
    request = ovisocr2.requests(frozenset({"html", "blocks"}), config)[0]
    assert request.outputs == frozenset({"html"})
    outputs, errs = ovisocr2.parse({"text": "# Title\n\ntext", "finish_reason": "stop"}, request)
    assert "<h1>Title</h1>" in outputs["html"] and not errs


def test_ovisocr_prompt_has_no_leading_newline_and_ovisocr2s_has_one():
    assert _ovis_server("ovisocr").PROMPT.startswith("Extract all readable content")
    assert _ovis_server("ovisocr2").PROMPT.startswith("\nExtract all readable content")
    # the two cards' prompts are otherwise the same words
    assert _ovis_server("ovisocr").PROMPT == _ovis_server("ovisocr2").PROMPT.lstrip("\n")


def test_ovisocr3_asks_markdown_for_html_and_structured_for_blocks():
    from omni_parse_bench.harness.providers import ovisocr3

    config = ovisocr3.OvisOcr3()
    got = {tuple(r.outputs): r.sent["task"] for r in ovisocr3.requests(frozenset({"html", "blocks"}), config)}
    assert got == {("html",): "document_markdown", ("blocks",): "document_structured"}
    assert [r.sent["task"] for r in ovisocr3.requests(frozenset({"html"}), config)] == ["document_markdown"]


def test_ovisocr3_server_post_processes_the_markdown_reply_alone(tmp_path, monkeypatch):
    server = _ovis_server("ovisocr3")
    (tmp_path / "document_markdown.txt").write_text("MD PROMPT", encoding="utf-8")
    (tmp_path / "document_structured.txt").write_text("JSON PROMPT", encoding="utf-8")
    monkeypatch.setattr(server, "PROMPTS_DIR", str(tmp_path))
    assert server.load_prompt("document_markdown") == "MD PROMPT"
    tag = '<img src="images/bbox_1_2_3_4.jpg" />'
    structured = '[{"bbox": [0, 0, 1, 1], "content": "' + tag + '"}]\n'
    replies = iter(["  a\n\n" + tag + "\n\nb  ", structured])

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": next(replies)}, "finish_reason": "stop"}]}

    sent = {}
    monkeypatch.setattr(server.httpx, "post", lambda url, json, timeout: sent.update(json) or Reply())
    s = {"temperature": 0.0, "max_tokens": 5, "min_pixels": 1, "max_pixels": 2, "filter_imgtags": True}
    assert server.parse(b"png", s, "document_markdown")["text"] == "a\n\nb"
    assert sent["messages"][0]["content"][1]["text"] == "MD PROMPT"
    assert sent["mm_processor_kwargs"] == {"images_kwargs": {"min_pixels": 1, "max_pixels": 2}}
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    # the structured reply is left exactly as the model said it, tag and trailing newline included
    structured = server.parse(b"png", s, "document_structured")["text"]
    assert structured.endswith("}]\n") and tag in structured


def test_ovisocr3_blocks_come_from_the_structured_reply():
    from omni_parse_bench.harness.providers import ovisocr3

    said = json.dumps(
        [
            {"bbox": [100, 50, 900, 120], "category": "doc_title", "content": "# A Title"},
            {
                "bbox": [100, 150, 900, 400],
                "category": "table",
                "content": "<table><tr><td>1</td></tr></table>",
            },
            {
                "bbox": [100, 450, 500, 700],
                "category": "image",
                "content": '<img src="images/bbox_1_2_3_4.jpg" />',
            },
            {"bbox": [100, 750, 900, 800], "category": "number", "content": "7"},
        ]
    )
    request = ovisocr3.requests(frozenset({"blocks"}), ovisocr3.OvisOcr3())[0]
    outputs, errs = ovisocr3.parse({"text": said, "task": "document_structured"}, request)
    assert not errs
    assert [b["label"] for b in outputs["blocks"]] == ["heading", "table", "figure", "page_furniture"]
    assert outputs["blocks"][0]["bbox"] == [0.1, 0.05, 0.9, 0.12]
    # a reply cut at the token limit keeps its complete items
    cut = said[: said.rindex("{") - 2]
    assert len(ovisocr3.blocks(cut, True)) == 3
    # a category the table doesn't know fails blocks only, naming it
    bad = json.dumps([{"bbox": [0, 0, 1, 1], "category": "mystery", "content": "x"}])
    _, errs = ovisocr3.parse({"text": bad, "task": "document_structured"}, request)
    assert "mystery" in str(errs["blocks"])


@pytest.mark.parametrize("name,sha", [("ovisocr", "dbf31d5899a86047"), ("ovisocr2", "de9617f877f6110d")])
def test_the_ovis_prompts_are_the_cards(name, sha):
    """The prompts are the model cards' text (OvisOCR2's begins with a newline, OvisOCR's doesn't): a change
    to either is a different question, so it is pinned by hash."""
    import hashlib

    assert hashlib.sha256(_ovis_server(name).PROMPT.encode()).hexdigest()[:16] == sha
    # the adapter names the run by the same prompt
    import importlib

    adapter = importlib.import_module(f"omni_parse_bench.harness.providers.{name}")
    assert adapter.PROMPT_SHA == sha[:12]
    request = adapter.requests(frozenset({"html"}), _adapter(adapter)())[0]
    assert request.sent["prompt_sha"] == sha[:12]


@pytest.mark.parametrize("name", ["ovisocr", "ovisocr2"])
def test_ovis_server_asks_vllm_as_the_card_does(name, monkeypatch):
    server = _ovis_server(name)
    tag = '<img src="images/bbox_1_2_3_4.jpg" />'
    reply = {
        "choices": [{"message": {"content": " a\n\n" + tag + "\n\nb "}, "finish_reason": "stop"}],
        "usage": {"completion_tokens": 3},
    }

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return reply

    sent = {}
    monkeypatch.setattr(server.httpx, "post", lambda url, json, timeout: sent.update(json) or Reply())
    s = {"temperature": 0.0, "max_tokens": 5, "min_pixels": 1, "max_pixels": 2, "filter_imgtags": True}
    got = server.parse(b"png", s)
    assert got["text"] == "a\n\nb" and got["completion"] == reply  # the raw completion is kept
    parts = sent["messages"][0]["content"]
    assert [p["type"] for p in parts] == ["image_url", "text"] and parts[1]["text"] == server.PROMPT
    assert sent["model"] == name
    assert (sent["temperature"], sent["max_tokens"]) == (0.0, 5)
    assert sent["mm_processor_kwargs"] == {"images_kwargs": {"min_pixels": 1, "max_pixels": 2}}
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    # the card's filter is an option, on by default
    reply["choices"][0]["message"]["content"] = "a\n\n" + tag
    assert server.parse(b"png", {**s, "filter_imgtags": False})["text"] == "a\n\n" + tag


def test_ovisocr3_a_malformed_structured_reply_fails_blocks_unless_cut_at_the_token_limit():
    from omni_parse_bench.harness.providers import ovisocr3

    request = ovisocr3.requests(frozenset({"blocks"}), ovisocr3.OvisOcr3())[0]
    ok = json.dumps({"bbox": [0, 0, 10, 10], "category": "text", "content": "x"})
    # an unescaped backslash in the middle item makes the whole reply invalid JSON: blocks fail, none are
    # silently lost
    formula = '{"bbox": [0, 0, 1, 1], "category": "inline_formula", "content": "\\alpha"}'
    bad = "[" + ok + ", " + formula + ", " + ok + "]"
    for text in (bad, "not json at all", '{"bbox": [0, 0, 1, 1]}'):
        outputs, errs = ovisocr3.parse({"text": text, "finish_reason": "stop"}, request)
        assert "blocks" not in outputs and "blocks" in errs, text
    # the model's own token limit cutting the array keeps the complete items before the cut
    cut = "[" + ok + ", " + ok[:20]
    outputs, errs = ovisocr3.parse({"text": cut, "finish_reason": "length"}, request)
    assert len(outputs["blocks"]) == 1 and not errs


@pytest.mark.parametrize("name", ["ovisocr2", "ovisocr3"])
@pytest.mark.parametrize(
    "compute_cap,override,expect",
    [
        ("9.0", "", ""),  # Hopper: vLLM's own choice, as the card runs it
        ("8.0", "", ""),
        ("10.0", "", "TORCH_SDPA"),  # Blackwell: vLLM 0.22.1's default fails to compile there
        ("12.0", "", "TORCH_SDPA"),
        ("9.0", "TORCH_SDPA", "TORCH_SDPA"),  # an explicit choice wins
        ("10.0", "default", ""),
    ],
)
def test_ovis_qwen35_servers_choose_the_vision_encoders_attention(
    name, compute_cap, override, expect, tmp_path
):
    """On Blackwell vLLM 0.22.1's vision-encoder attention fails to compile, so start.sh passes torch SDPA
    there and leaves vLLM's choice elsewhere; `MM_ENCODER_ATTN_BACKEND` overrides either."""
    import subprocess

    text = (Path(harness.__file__).parent / "providers" / "serve" / name / "start.sh").read_text()
    snippet = text.split("# --- encoder attention\n", 1)[1].split("# --- end encoder attention", 1)[0]
    (tmp_path / "nvidia-smi").write_text(f"#!/bin/sh\necho {compute_cap}\n")
    (tmp_path / "nvidia-smi").chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin"} | ({"MM_ENCODER_ATTN_BACKEND": override} if override else {})
    out = subprocess.run(
        ["bash", "-c", snippet + '\necho "${ENC[*]:-}"'], env=env, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == (f"--mm-encoder-attn-backend {expect}" if expect else "")
    assert '"${ENC[@]}"' in text.split("vllm.entrypoints.cli.main serve", 1)[1]


def test_monkeyocr_reads_its_markdown_and_blocks_with_labels_and_page_frame():
    """The fixture is synthetic (written from MonkeyOCR's documented output, not a model's answer): it checks
    the client side, which needs no vendor code."""
    fx, outs, errs = _read(HERE / "monkeyocr.json")
    assert "synthetic" in fx and not errs
    assert "Methods" in views.text(outs["html"]) and "<table>" in outs["html"]
    got = [(b["label"], b["text"]) for b in outs["blocks"]]
    assert [label for label, _ in got] == [
        "page_furniture",
        "heading",
        "text",
        "list",
        "equation",
        "caption",
        "table",
        "figure",
        "caption",
        "text",
        "page_furniture",
    ]
    assert all(0 <= x <= 1 for b in outs["blocks"] for x in b["bbox"])
    assert outs["blocks"][1]["bbox"] == pytest.approx([72 / 612, 80 / 792, 250 / 612, 100 / 792])
    assert "Journal of Examples" in views.text(outs["html"])


def test_monkeyocr_fails_a_block_type_its_table_lacks_for_blocks_only():
    from omni_parse_bench.harness.providers import monkeyocr

    fx = json.loads((HERE / "monkeyocr.json").read_text())
    request = monkeyocr.MonkeyOcr().requests(frozenset({"html", "blocks"}))[0]
    blocks = [{"type": "no_such_type", "bbox": [0, 0, 1, 1]}]
    outs, errs = monkeyocr.parse(fx["raw"] | {"blocks": blocks}, request)
    assert "Methods" in views.text(outs["html"]) and "blocks" in errs and "blocks" not in outs


def _load_server(name: str, fakes: dict):
    """A serve folder's server.py loaded with its vendor's modules faked (it imports them at the top)."""
    import importlib.util
    import sys

    saved = {k: sys.modules.get(k) for k in fakes}
    for k, attrs in fakes.items():
        sys.modules[k] = _module(k, attrs)
    try:
        path = Path(harness.__file__).parent / "providers" / "serve" / name / "server.py"
        spec = importlib.util.spec_from_file_location(f"_serve_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def _module(name: str, attrs: dict):
    import types

    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


def test_the_monkeyocr_server_flattens_image_and_table_blocks_into_their_parts():
    """server.py's `blocks`: a page's `para_blocks` as typed boxes; the vendor's text merge is faked here."""

    def merge(block):
        return " ".join(s["content"] for ln in block["lines"] for s in ln["spans"])

    noop = type("X", (), {})
    fakes = {
        "magic_pdf": {},
        "magic_pdf.data": {},
        "magic_pdf.dict2md": {},
        "magic_pdf.model": {},
        "magic_pdf.data.data_reader_writer": {"FileBasedDataWriter": noop},
        "magic_pdf.data.dataset": {"ImageDataset": noop, "PymuDocDataset": noop},
        "magic_pdf.dict2md.ocr_mkcontent": {
            "get_title_level": lambda b: b.get("level", 1),
            "merge_para_with_text": merge,
        },
        "magic_pdf.model.custom_model": {"MonkeyOCR": noop},
        "magic_pdf.model.doc_analyze_by_custom_model_llm": {"doc_analyze_llm": noop},
    }
    server = _load_server("monkeyocr", fakes)

    def lines(text):
        return [{"spans": [{"type": "text", "content": text}]}]

    page = {
        "para_blocks": [
            {"type": "title", "level": 2, "bbox": [0, 0, 1, 1], "lines": lines("Head")},
            {
                "type": "table",
                "bbox": [0, 2, 3, 4],
                "blocks": [
                    {"type": "table_caption", "bbox": [0, 2, 3, 3], "lines": lines("Cap")},
                    {
                        "type": "table_body",
                        "bbox": [0, 3, 3, 4],
                        "lines": [{"spans": [{"type": "table", "html": "<table/>"}]}],
                    },
                ],
            },
            {
                "type": "image",
                "bbox": [5, 5, 6, 6],
                "blocks": [
                    {
                        "type": "image_body",
                        "bbox": [5, 5, 6, 6],
                        "lines": [{"spans": [{"type": "image", "image_path": "a.jpg"}]}],
                    }
                ],
            },
        ],
        "discarded_blocks": [{"type": "discarded", "bbox": [9, 9, 9, 9]}],
    }

    class Inferred:
        def get_infer_res(self):
            dets = [
                {"original_label": "header", "poly": [0, 0, 10, 0, 10, 4, 0, 4]},
                {"original_label": "text", "poly": [0, 0, 1, 0, 1, 1, 0, 1]},
            ]
            return [{"page_info": {"width": 20, "height": 8}, "layout_dets": dets}]

    regions = server.abandoned(Inferred(), [10, 4])
    assert regions == [("header", [0.0, 0.0, 5.0, 2.0])]
    page["para_blocks"].append({"type": "text", "bbox": [0, 0, 5.0, 2.1], "lines": lines("Run head")})
    last = server.blocks(page, regions)[-1]
    assert last == {"type": "header", "bbox": [0, 0, 5.0, 2.1], "content": "Run head"}
    page["para_blocks"].pop()
    assert server.blocks(page) == [
        {"type": "title", "bbox": [0, 0, 1, 1], "content": "Head", "level": 2},
        {"type": "table_caption", "bbox": [0, 2, 3, 3], "content": "Cap"},
        {"type": "table_body", "bbox": [0, 3, 3, 4], "content": "<table/>"},
        {"type": "image_body", "bbox": [5, 5, 6, 6], "content": ""},
    ]


def test_paddleocr_vl_16_is_the_default_and_its_request_is_unchanged():
    from omni_parse_bench.harness.providers import paddleocr_vl

    config = paddleocr_vl.PaddleOcrVl()
    assert config.served == {
        "weights": "PaddlePaddle/PaddleOCR-VL-1.6",
        "revision": "c5630abae1d940eafe0697512a0325494b02ab42",
    }
    sent = config.requests(frozenset({"html"}))[0].sent
    assert sent["weights"] == paddleocr_vl.WEIGHTS
    assert (sent["pipeline"], sent["layout"]) == ("PaddleOCRVL v1.6 (paddleocr 3.7.0)", "PP-DocLayoutV3")
    assert "use_layout_deform" not in sent


def test_paddleocr_vl_18_is_chosen_by_its_served_weights():
    """1.8 runs in paddleocr 3.8.0's pipeline v1.8 with PP-DocLayoutV4, and its request says so."""
    from omni_parse_bench.harness import http
    from omni_parse_bench.harness.providers import paddleocr_vl

    served = {
        "weights": "PaddlePaddle/PaddleOCR-VL-1.8",
        "revision": "ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f",
    }
    config = paddleocr_vl.PaddleOcrVl(served=served)
    (request,) = config.requests(frozenset({"html", "blocks"}))
    sent = request.sent
    assert sent["weights"] == f"PaddlePaddle/PaddleOCR-VL-1.8@{served['revision']}"
    assert sent["pipeline"] == "PaddleOCRVL v1.8 (paddleocr 3.8.0)"
    assert (sent["layout"], sent["use_layout_deform"], sent["markdown_ignore_labels"]) == (
        "PP-DocLayoutV4",
        True,
        [],
    )
    assert sent["settings"] == http.settings(config) == {"dpi": 144}
    assert request.outputs == frozenset({"html", "blocks"})


def test_paddleocr_vl_refuses_weights_its_server_does_not_know():
    from omni_parse_bench.harness.providers import paddleocr_vl

    config = paddleocr_vl.PaddleOcrVl(served={"weights": "org/other", "revision": "main"})
    with pytest.raises(ValueError, match="org/other"):
        config.requests(frozenset({"html"}))


def _surya_supervision(tmp_path, vllm_body, provider="surya-ocr", **extra):
    """The provider's start.sh against a stub vLLM (answering only while its `up` file exists), a stub curl
    and a server.py stand-in that records its pid."""
    import os
    import subprocess

    bins = tmp_path / "bin"
    bins.mkdir()

    def executable(name, body):
        (bins / name).write_text("#!/bin/bash\n" + body)
        (bins / name).chmod(0o755)

    executable("vllm", f'echo x >> "{tmp_path}/starts"\n{vllm_body}')
    # Note: /health answers 503 while the `degenerate` file exists; /reset is recorded.
    executable(
        "curl",
        f'''case "$*" in
  *POST*/reset*) echo reset >> "{tmp_path}/resets"; exit 0;;
  *-w*/health*) if [ -e "{tmp_path}/degenerate" ]; then printf 503; else printf 200; fi; exit 0;;
esac
[ -e "{tmp_path}/up" ]
''',
    )
    executable("server", f'echo $$ > "{tmp_path}/server.pid"\nexec sleep 60\n')
    script = Path(harness.__file__).parent / "providers" / "serve" / provider / "start.sh"
    env = dict(
        os.environ,
        PATH=f"{bins}:{os.environ['PATH']}",
        VLLM_PY=str(bins / "vllm"),
        SERVER_PY=str(bins / "server"),
        SERVER_SCRIPT="x",
        PORT="8765",
        VLLM_LOG=str(tmp_path / "vllm.log"),
        POLL="0.1",
        FAILS="2",
        **{"MAX_RESTARTS": "2", **extra},
    )
    done = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, timeout=60)
    starts = len((tmp_path / "starts").read_text().split())
    return done, starts, tmp_path / "server.pid"


def test_surya_ocr_restarts_vllm_echoes_its_log_and_stops_the_server_when_it_cannot_recover(tmp_path):
    done, starts, pid = _surya_supervision(
        tmp_path, f'touch "{tmp_path}/up"\necho "boom: CUDA error"\nsleep 0.5\nrm "{tmp_path}/up"\nexit 3\n'
    )
    assert done.returncode == 1
    assert starts == 3  # the first start plus MAX_RESTARTS
    assert done.stdout.count("[vllm] boom: CUDA error") >= 3
    assert "restart 2 of 2" in done.stderr.replace("restarting vllm (2 of 2)", "restart 2 of 2")
    assert "stopping" in done.stderr
    import os

    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_surya_ocr_restarts_a_vllm_that_stops_answering_while_still_running(tmp_path):
    done, starts, _ = _surya_supervision(
        tmp_path,
        f'if [ "$(wc -l < "{tmp_path}/starts")" -eq 1 ]; then touch "{tmp_path}/up"; sleep 0.5; '
        f'rm "{tmp_path}/up"; exec sleep 60; fi\nexit 1\n',
    )
    assert "failed 2 health checks in a row" in done.stderr
    assert starts >= 2 and done.returncode == 1


def test_chandra_ocr_supervises_vllm_as_surya_ocr_does(tmp_path):
    done, starts, pid = _surya_supervision(
        tmp_path,
        f'touch "{tmp_path}/up"\necho "boom: CUDA error"\nsleep 0.5\nrm "{tmp_path}/up"\nexit 3\n',
        provider="chandra-ocr",
    )
    assert done.returncode == 1 and starts == 3
    assert done.stdout.count("[vllm] boom: CUDA error") >= 3 and "stopping" in done.stderr
    import os

    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_chandra_ocr_restarts_a_vllm_whose_server_reports_degenerate_replies_and_resets_the_server(tmp_path):
    (tmp_path / "degenerate").touch()
    done, starts, _ = _surya_supervision(
        tmp_path, f'touch "{tmp_path}/up"\nexec sleep 60\n', provider="chandra-ocr", MAX_RESTARTS="1"
    )
    assert "failed 2 health checks in a row" in done.stderr and "restarting vllm (1 of 1)" in done.stderr
    assert starts == 2 and done.returncode == 1
    assert (tmp_path / "resets").read_text().split() == ["reset"]  # once: after the restart


def test_granite_docling_supervises_vllm_as_chandra_ocr_does(tmp_path):
    done, starts, pid = _surya_supervision(
        tmp_path,
        f'touch "{tmp_path}/up"\necho "boom: CUDA error"\nsleep 0.5\nrm "{tmp_path}/up"\nexit 3\n',
        provider="granite-docling",
    )
    assert done.returncode == 1 and starts == 3
    assert done.stdout.count("[vllm] boom: CUDA error") >= 3 and "stopping" in done.stderr
    import os

    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_granite_docling_restarts_a_vllm_that_stops_answering_while_still_running(tmp_path):
    done, starts, _ = _surya_supervision(
        tmp_path,
        f'if [ "$(wc -l < "{tmp_path}/starts")" -eq 1 ]; then touch "{tmp_path}/up"; sleep 0.5; '
        f'rm "{tmp_path}/up"; exec sleep 60; fi\nexit 1\n',
        provider="granite-docling",
    )
    assert "failed 2 health checks in a row" in done.stderr
    assert starts >= 2 and done.returncode == 1


def test_granite_docling_start_script_keeps_the_cards_flags_and_runs_the_server_with_faulthandler():
    import subprocess

    path = Path(harness.__file__).parent / "providers" / "serve" / "granite-docling" / "start.sh"
    assert subprocess.run(["bash", "-n", str(path)]).returncode == 0
    text = path.read_text()
    for flag in (
        "--model-impl transformers",
        "--max-model-len 32768",
        "--max-num-batched-tokens 16384",
        "--limit-mm-per-prompt",
        "--speculative-config",
        "--api-server-count",
        "--served-model-name granite-docling",
        "--host 127.0.0.1 --port 8000",
    ):
        assert flag in text
    assert "MAX_RESTARTS" in text and "tail -n 200" in text and "-X faulthandler" in text


def _chandra_server(monkeypatch, pages_in_a_row="3"):
    """chandra-ocr's server.py imported with the vendor package and the HTTP layer stubbed out."""
    import importlib.metadata
    import importlib.util
    import sys
    import types

    for name, attrs in {
        "httpx": {
            "HTTPError": Exception,
            "TimeoutException": TimeoutError,
            "HTTPStatusError": Exception,
            "post": None,
        },
        "bs4": {"BeautifulSoup": None},
        "chandra": {},
        "chandra.input": {"load_image": None, "load_pdf_images": None},
        "chandra.model": {},
        "chandra.model.util": {
            "detect_repeat_token": lambda *a, **k: False,
            "scale_to_fit": lambda image: image,
        },
        "chandra.output": {"parse_html": None, "parse_markdown": None},
        "chandra.prompts": {"PROMPT_MAPPING": {"ocr_layout": "x"}},
        "PIL": {},
        "PIL.Image": {"Image": None},
    }.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(__name__=name, **attrs))
    sys.modules["PIL"].Image = sys.modules["PIL.Image"]
    monkeypatch.setattr(
        importlib.metadata, "distribution", lambda name: types.SimpleNamespace(read_text=lambda f: "{}")
    )
    monkeypatch.setenv("OPB_DEGENERATE_PAGES", pages_in_a_row)
    path = Path(harness.__file__).parent / "providers" / "serve" / "chandra-ocr" / "server.py"
    spec = importlib.util.spec_from_file_location("chandra_server_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_chandra_ocr_server_calls_a_reply_of_one_repeated_character_degenerate(monkeypatch):
    server = _chandra_server(monkeypatch)
    assert server.degenerate("!" * 12384) and server.degenerate("!" * 190 + "abcdefghij" * 2)
    assert not server.degenerate("!" * 199) and not server.degenerate("<div>" + "ab" * 300 + "</div>")
    assert not server.degenerate("")


def test_chandra_ocr_server_turns_unhealthy_after_consecutive_degenerate_pages_and_reports_each(monkeypatch):
    server = _chandra_server(monkeypatch)
    replies = iter(["!" * 500, "!" * 500, "<div>fine</div>", "!" * 500, "!" * 500, "!" * 500])
    monkeypatch.setattr(server, "page", lambda *a: types_image())
    monkeypatch.setattr(
        server,
        "ask",
        lambda *a: {"choices": [{"message": {"content": next(replies)}, "finish_reason": "stop"}]},
    )
    monkeypatch.setattr(server, "blocks", lambda said: [])
    monkeypatch.setattr(server, "scale_to_fit", lambda image: image)
    settings = {"temperature": 0.0, "top_p": 0.95, "max_tokens": 10, "dpi": 192, "max_retries": 0}
    flags, healthy = [], []
    for _ in range(6):
        flags.append(server.parse(b"", ".png", settings)["degenerate"])
        healthy.append(not server.unhealthy())
    assert flags == [True, True, False, True, True, True]  # reported, and the reply is still returned
    assert healthy == [True, True, True, True, True, False]  # a good page ends the run of bad ones
    server.note(False)
    assert not server.unhealthy()


def types_image():
    class Img:
        def save(self, buf, format):
            buf.write(b"png")

    return Img()


def test_an_infinity_reply_that_is_a_list_of_elements_is_never_the_pages_text():
    """A page of empty figures comes back from the SDK as its own JSON text; the elements' text is the page,
    so a blank page is blank. A reply that is no JSON list (cut mid-string) stays as the SDK read it."""
    from omni_parse_bench.harness.providers import infinity

    request = infinity.Infinity().requests(frozenset({"html", "blocks"}))[0]
    done = {"choices": [{"message": {"content": "..."}, "finish_reason": "stop"}]}
    figures = '[{"bbox": [0, 0, 500, 100], "category": "figure", "text": ""}]'
    outs, errs = infinity.parse({"completion": done, "json": figures, "markdown": figures}, request)
    assert (outs["html"], len(outs["blocks"])) == ("", 1) and errs == {}
    mixed = (
        '[{"bbox": [0, 0, 5, 1], "category": "figure", "text": ""}, '
        '{"bbox": [0, 2, 5, 3], "category": "text", "text": "Whole"}, '
        '{"bbox": [0, 4, 5, 5], "category": "text", "text": " Second "}]'
    )
    outs, _ = infinity.parse({"completion": done, "json": mixed, "markdown": mixed}, request)
    assert views.text(outs["html"]).split() == ["Whole", "Second"]
    broken = '[{"bbox": [0, 0, 5, 1], "category": "text", "text": "cut mid-str'
    outs, errs = infinity.parse({"completion": done, "json": broken, "markdown": broken}, request)
    assert "cut mid-str" in views.text(outs["html"]) and "blocks" in errs
