"""An empty reply is a blank page, a valid answer, for every served model whose adapter reads a reply's text:
"" for html and no blocks, never a failure."""

import pytest

from omni_parse_bench.harness import contract
from omni_parse_bench.harness.providers import (
    dots,
    granite_docling,
    infinity,
    lighton,
    nanonets,
    ocria_1,
    unlimited,
    unlimited_ocr2,
)

EMPTY = {"choices": [{"finish_reason": "stop", "message": {"content": ""}}]}

RAWS = [
    (lighton, {"completion": EMPTY, "text": "  "}),
    (granite_docling, {"completion": EMPTY, "doclang": "<doclang></doclang>", "blank": True}),
    (infinity, {"completion": EMPTY}),
    (dots, {"markdown": ""}),
    (nanonets, EMPTY),
    (unlimited_ocr2, {"completion": EMPTY, "markdown": ""}),
    (unlimited, {"completion": EMPTY}),
    (ocria_1, EMPTY),
]


@pytest.mark.parametrize("module, raw", RAWS, ids=[m.__name__.rsplit(".", 1)[-1] for m, _ in RAWS])
def test_an_empty_reply_is_a_blank_page(module, raw):
    want = frozenset({"html", "blocks"})
    outputs, errs = module.parse(raw, contract.Request(want, {}))
    assert errs == {}
    assert outputs.get("html", "") == ""
    assert outputs.get("blocks", []) == []
    assert set(outputs) <= want


def test_blank_gives_only_the_outputs_asked():
    from omni_parse_bench.harness.providers import llm

    assert llm.blank(contract.Request(frozenset({"html"}), {})) == ({"html": ""}, {})
    assert llm.blank(contract.Request(frozenset({"blocks"}), {})) == ({"blocks": []}, {})


def _nemotron(stage, raw_out, finish="stop", error=None):
    return {
        "error": "generation failed",
        "stage": stage,
        "response": {"raw_out": raw_out, "finish_reason": finish, **({"error": error} if error else {})},
    }


def test_nemotron_an_empty_full_page_reply_that_finished_is_a_blank_page():
    from omni_parse_bench.harness.providers import nemotron_parse

    want = contract.Request(frozenset({"html", "blocks"}), {})
    assert nemotron_parse.parse(_nemotron("fullpage", "  "), want) == ({"html": "", "blocks": []}, {})


@pytest.mark.parametrize(
    "raw",
    [
        _nemotron("fullpage", "", finish="length"),
        _nemotron("fullpage", "", error="boom"),
        _nemotron("fullpage", "text", finish="length"),
        _nemotron("detection", ""),
    ],
)
def test_nemotron_a_cut_failed_or_later_empty_reply_stays_a_failure(raw):
    from omni_parse_bench.harness.providers import nemotron_parse

    assert not nemotron_parse.blank(raw)
