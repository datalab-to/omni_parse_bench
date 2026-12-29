"""The LLM adapter's pure pieces (`request_body`, `classify`, `terminal_error`, `refusal`, `cost`) and
`call`, the loop over them. A runner that sends the same requests another way reads the replies by the same
rules, so `call` must send exactly `request_body` and act on exactly what `classify` says. No network: `chat`
is a stub."""

import base64

import pytest

pytest.importorskip("openai")

from omni_parse_bench.harness import contract, errors
from omni_parse_bench.harness.providers import llm

PNG = b"png"
URL = "data:image/png;base64," + base64.b64encode(PNG).decode("ascii")
OTHER = "http://localhost:8000/v1"
LAYOUT = '{"type": "text", "bbox": [0, 0, 100, 100], "text": "a"}'
LEGACY_LAYOUT = '{"type": "text", "bbox_2d": [0, 0, 100, 100], "text": "a"}'
SAFETY = errors.SystemFailed(
    "HTTP 403: Gemini blocked the request: SAFETY",
    status=403,
    body=str({"error": {"message": "Gemini blocked the request: SAFETY", "code": 403}}),
)
ACCOUNT = errors.SystemFailed(
    "HTTP 403: Key limit exceeded (total limit)",
    status=403,
    body=str({"error": {"message": "Key limit exceeded (total limit)", "code": 403}}),
)


def _reply(content, finish="stop", cost=0.001):
    usage = {"prompt_tokens": 10, "completion_tokens": 5}
    if cost is not None:
        usage["cost"] = cost
    return {
        "id": "gen-1",
        "choices": [{"finish_reason": finish, "message": {"content": content}}],
        "usage": usage,
    }


def _call(monkeypatch, replies, output="html", **options):
    """`llm.call` on one page whose `chat` answers with `replies` in turn (a dict is a reply; an exception is
    raised). Returns the call's result, or the exception it raised, and each body `chat` was given."""
    import time

    sent = []

    def chat(base_url, body, deadline, spent=()):
        sent.append(body)
        got = replies[min(len(sent), len(replies)) - 1]
        if isinstance(got, Exception):
            raise got
        return got

    monkeypatch.setattr(llm, "chat", chat)
    monkeypatch.setattr(llm, "image", lambda p: PNG)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    config = llm.LLM(model="org/model", **options)
    try:
        out = llm.call(None, contract.Request(frozenset({output}), {}), config=config)
    except errors.SystemFailed as exc:
        out = exc
    return out, sent


@pytest.mark.parametrize("base_url", [llm.DEFAULT_BASE_URL, OTHER])
@pytest.mark.parametrize("output", ["html", "blocks"])
def test_call_sends_exactly_the_request_body(monkeypatch, output, base_url):
    reply = _reply("<p>a</p>" if output == "html" else LAYOUT)
    _, sent = _call(monkeypatch, [reply], output, base_url=base_url)
    config = llm.LLM(model="org/model", base_url=base_url)
    assert len(sent) == 1 and sent[0] == llm.request_body(config, output, URL)


def test_chat_moves_usage_into_extra_body_for_the_openai_sdk(monkeypatch):
    import types

    from omni_parse_bench.harness import budget

    seen = []

    class Completions:
        def create(self, **kwargs):
            seen.append(kwargs)
            return types.SimpleNamespace(model_dump=lambda: _reply("<p>a</p>"))

    class Client:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=Completions())

    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(llm.openai, "OpenAI", Client)
    body = llm.request_body(llm.LLM(model="org/model"), "html", URL) | {"extra_body": {"x": 1}}
    llm.chat(llm.DEFAULT_BASE_URL, body, budget.Budget(30.0))
    assert "usage" not in seen[0] and seen[0]["extra_body"] == {"x": 1, "usage": {"include": True}}


def test_unknown_output_is_refused_by_request_body_and_classify():
    config = llm.LLM(model="org/model")
    with pytest.raises(ValueError, match="unknown llm output 'markdown'"):
        llm.request_body(config, "markdown", URL)
    with pytest.raises(ValueError, match="unknown llm output 'markdown'"):
        llm.classify(_reply("<p>a</p>"), "markdown", config)


def test_the_request_body_is_one_message_of_the_page_at_high_detail_and_its_prompt():
    body = llm.request_body(llm.LLM(model="org/model", max_output_tokens=123), "blocks", "https://x/p.png")
    assert body == {
        "model": "org/model",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": "https://x/p.png", "detail": "high"}},
                    {"type": "text", "text": llm.LAYOUT},
                ],
            }
        ],
        "max_tokens": 123,
        "usage": {"include": True},
    }
    assert "usage" not in llm.request_body(llm.LLM(model="m", base_url=OTHER), "html", URL)


def test_every_attempt_sends_the_same_body(monkeypatch):
    _, sent = _call(monkeypatch, [_reply(None, finish="error")])
    assert len(sent) == llm.LLM(model="org/model").attempts and all(b == sent[0] for b in sent)


@pytest.mark.parametrize(
    "body, output, kind",
    [
        (_reply("<p>a</p>"), "html", "usable"),
        (_reply(LAYOUT), "blocks", "usable"),
        (_reply(LEGACY_LAYOUT), "blocks", "usable"),
        (_reply(""), "html", "blank"),
        (_reply(None), "html", "blank"),
        (_reply("<html><body></body></html>"), "html", "blank"),
        (_reply("```\n```"), "blocks", "blank"),
        (_reply("<p>cut</p>", finish="length"), "html", "length"),
        (_reply("", finish="content_filter"), "html", "content_filter"),
        (_reply("<p>a</p>", finish="error"), "html", "unusable"),
        (_reply(["a"]), "html", "unusable"),
        (_reply("not a layout at all"), "blocks", "unusable"),
        ({}, "html", "unusable"),
        ({"choices": None}, "html", "unusable"),
        ({"choices": []}, "html", "unusable"),
        ({"choices": [{}]}, "html", "unusable"),
    ],
    ids=[
        "html",
        "blocks",
        "legacy blocks",
        "empty",
        "null",
        "empty html",
        "empty fence",
        "length",
        "content_filter",
        "error",
        "not text",
        "no blocks",
        "no choices",
        "null choices",
        "empty choices",
        "no finish reason",
    ],
)
def test_classify_says_what_a_reply_is(body, output, kind):
    assert llm.classify(body, output, llm.LLM(model="m")) == kind


@pytest.mark.parametrize(
    "body",
    [None, [], "x", {"choices": "x"}, {"choices": [None]}, {"choices": [["stop"]]}, {"choices": 5}],
)
def test_a_reply_whose_shape_cant_be_read_fails_the_page(body):
    with pytest.raises(errors.SystemFailed, match="couldn't be read"):
        llm.classify(body, "html", llm.LLM(model="m"))


def test_classify_handles_malformed_message_default_config_and_propagates_bugs(monkeypatch):
    assert llm.classify({"choices": [{"finish_reason": "stop", "message": "bad"}]}, "html") == "unusable"
    assert llm.classify(_reply("<p>a</p>"), "html") == "usable"
    monkeypatch.setattr(llm, "parse", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        llm.classify(_reply("<p>a</p>"), "html")


def test_a_terminal_error_is_final_and_keeps_the_reply_and_its_cost():
    config, spent = llm.LLM(model="m", max_output_tokens=7), contract.Cost(usd=0.003)
    cut_body = _reply("x", finish="length")
    cut = llm.terminal_error("length", cut_body, config, spent)
    assert str(cut) == "the reply hit max_output_tokens (7)"
    assert (cut.status, cut.body, cut.cost, cut.job_id, cut.transient) == (
        200,
        cut_body,
        spent,
        "gen-1",
        False,
    )
    refused_body = {"choices": [{"finish_reason": "content_filter", "message": {"content": ""}}]}
    refused = llm.terminal_error("content_filter", refused_body, config, spent)
    assert str(refused) == "the provider refused the page (content_filter)"
    assert (refused.status, refused.body, refused.cost, refused.job_id, refused.transient) == (
        200,
        refused_body,
        spent,
        None,
        False,
    )
    with pytest.raises(ValueError, match="'stop'"):
        llm.terminal_error("stop", _reply("x"), config, spent)


def test_a_safety_403_is_the_pages_refusal_and_any_other_failure_is_not():
    paid = contract.Cost(usd=0.002)
    safety = errors.SystemFailed(str(SAFETY), status=403, body=SAFETY.body, cost=paid, job_id="j-403")
    got = llm.refusal(safety)
    assert str(got) == f"the provider refused the page (HTTP 403: {SAFETY.body})"
    assert (got.status, got.body, got.cost, got.job_id, got.transient) == (
        403,
        SAFETY.body,
        paid,
        "j-403",
        False,
    )
    assert not errors.account_403(got) and not llm.LLM(model="m").account_failure(got)

    # parsed dict body from a batch JSONL error row and message-only safety 403 both stay page refusals
    dict_safety = errors.SystemFailed(
        "HTTP 403: Provider returned error",
        status=403,
        body={"error": {"metadata": {"raw": "Gemini blocked the request: SAFETY"}}},
        cost=paid,
        job_id="b-1",
    )
    got_dict = llm.refusal(dict_safety)
    assert (
        got_dict is not None and got_dict.job_id == "b-1" and not llm.LLM(model="m").account_failure(got_dict)
    )

    for empty_body in (None, "", {}):
        msg_only = errors.SystemFailed(
            "HTTP 403: Gemini blocked the request: SAFETY", status=403, body=empty_body
        )
        got_msg = llm.refusal(msg_only)
        assert (
            got_msg is not None
            and "SAFETY" in str(got_msg)
            and not llm.LLM(model="m").account_failure(got_msg)
        )

    # An account 403 whose dict body has an innocent key named `safety_settings` still stops the run
    innocent_key = errors.SystemFailed(
        "HTTP 403: API key disabled",
        status=403,
        body={"error": {"message": "API key disabled", "metadata": {"safety_settings": {}}}},
    )
    assert errors.account_403(innocent_key) and llm.LLM(model="m").account_failure(innocent_key)
    assert llm.refusal(innocent_key) is None

    assert llm.refusal(ACCOUNT) is None
    assert llm.refusal(errors.SystemFailed("HTTP 500: boom", status=500, body="boom")) is None


def test_cost_is_the_reported_cost_with_its_tokens():
    got = llm.cost({"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.002})
    assert got == contract.Cost(usd=0.002, source="usage.cost", tokens_in=10, tokens_out=5)
    assert llm.cost({"cost": 0.0}).usd == 0.0
    assert llm.cost({}) == contract.Cost()
    assert llm.cost(None) == contract.Cost()
    assert llm.cost("bad") == contract.Cost()
    assert llm.cost({"cost": True}).usd is None
    assert llm.cost({"cost": float("nan")}).usd is None
    assert llm.cost({"cost": float("inf")}).usd is None
    # Non-int, bool, or negative token counts are ignored
    bad_tok = llm.cost({"prompt_tokens": True, "completion_tokens": -5, "cost": 0.001})
    assert (bad_tok.tokens_in, bad_tok.tokens_out, bad_tok.usd) == (None, None, 0.001)
    assert llm.cost({"prompt_tokens": "10", "completion_tokens": 1.5}).tokens_in is None
    assert (
        llm.cost({"is_byok": False, "cost": 0.001, "cost_details": {"upstream_inference_cost": 0.5}}).usd
        == 0.001
    )
    assert llm.cost({"is_byok": True, "cost": 0.001, "cost_details": "bad"}).usd == 0.001
    assert llm._cost is llm.cost


def test_cost_under_byok_is_openrouters_fee_and_the_providers_price():
    usage = {"is_byok": True, "cost": 0.0001, "cost_details": {"upstream_inference_cost": 0.002}}
    got = llm.cost(usage)
    assert got.usd == pytest.approx(0.0021)
    assert got.source == "usage.cost + cost_details.upstream_inference_cost"
    assert llm.cost({"is_byok": True, "cost": 0.0001}).usd == 0.0001, "without the upstream price, the fee"
    # missing fee bills upstream as a labeled lower bound; bool and non-finite values are ignored
    no_fee = llm.cost({"is_byok": True, "cost": None, "cost_details": {"upstream_inference_cost": 0.004}})
    assert no_fee.usd == pytest.approx(0.004)
    assert no_fee.source == "cost_details.upstream_inference_cost (fee unknown)"
    assert (
        llm.cost({"is_byok": True, "cost": True, "cost_details": {"upstream_inference_cost": 0.002}}).source
        == "cost_details.upstream_inference_cost (fee unknown)"
    )
    assert (
        llm.cost({"is_byok": True, "cost": 0.001, "cost_details": {"upstream_inference_cost": True}}).usd
        == 0.001
    )
    assert (
        llm.cost(
            {"is_byok": True, "cost": float("nan"), "cost_details": {"upstream_inference_cost": 0.002}}
        ).usd
        == 0.002
    )


def test_call_asks_a_blank_page_once_more_then_accepts_it(monkeypatch):
    got, sent = _call(monkeypatch, [_reply("")])
    assert len(sent) == 2 and got.raw == _reply("") and got.cost.usd == pytest.approx(0.002)


def test_call_takes_the_filled_page_after_a_blank_one(monkeypatch):
    got, sent = _call(monkeypatch, [_reply(""), _reply("<p>a</p>")])
    assert len(sent) == 2 and got.raw == _reply("<p>a</p>")


def test_call_fails_terminal_replies_at_once_even_after_blank(monkeypatch):
    got, sent = _call(monkeypatch, [_reply(None, finish="error"), _reply("x", finish="length")])
    assert len(sent) == 2 and str(got) == "the reply hit max_output_tokens (32000)"
    assert got.cost.usd == pytest.approx(0.002)
    got_cf, sent_cf = _call(monkeypatch, [_reply(""), _reply("", finish="content_filter")])
    assert len(sent_cf) == 2 and str(got_cf) == "the provider refused the page (content_filter)"


def test_call_notes_cut_vs_unparseable_when_attempts_run_out(monkeypatch):
    cut, _ = _call(monkeypatch, [_reply(None, finish="error")], output="blocks")
    assert "cut off by an error" in str(cut)
    bad, _ = _call(monkeypatch, [_reply("not json")], output="blocks")
    assert "no usable blocks" in str(bad) and "cut off" not in str(bad)


def test_call_refuses_a_page_on_a_safety_403_and_reraises_any_other(monkeypatch):
    got, sent = _call(monkeypatch, [SAFETY])
    assert len(sent) == 1 and str(got) == str(llm.refusal(SAFETY)) and got.__cause__ is SAFETY
    got, _ = _call(monkeypatch, [ACCOUNT])
    assert got is ACCOUNT


def test_ask_continues_from_a_batch_reply_with_shared_blank_cost_and_extra_body_rules(monkeypatch):
    import time

    sent = []
    replies = iter([_reply("", cost=0.03), _reply(LAYOUT, cost=0.04)])

    def fake_chat(base_url, body, deadline, spent=()):
        sent.append(body)
        return next(replies)

    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    config = llm.LLM(model="org/model", attempts=3)

    # Batch returned blank at $0.005 -> ask sends ONE sync request (with extra_body) and accepts blank
    got = llm.ask(
        config,
        "html",
        URL,
        first=_reply("", cost=None),
        first_cost=contract.Cost(usd=0.005, source="batch"),
        extra_body={"provider": {"only": ["anthropic"]}},
    )
    assert len(sent) == 1 and sent[0]["extra_body"]["provider"] == {"only": ["anthropic"]}
    assert got.cost.usd == pytest.approx(0.035)

    # Batch returned unusable -> ask uses remaining attempts and merges cost
    sent.clear()
    got2 = llm.ask(
        config,
        "blocks",
        URL,
        first=_reply("not json", cost=None),
        first_cost=contract.Cost(usd=0.005, source="batch"),
    )
    assert len(sent) == 1 and got2.cost.usd == pytest.approx(0.045)

    # Batch returned usable -> zero sync calls
    sent.clear()
    got3 = llm.ask(config, "html", URL, first=_reply("<p>hi</p>", cost=0.01))
    assert sent == [] and got3.cost.usd == pytest.approx(0.01)

    # Batch had no reply (first=None) with prior cost -> carries prior cost into sync call
    replies = iter([_reply("<p>hi</p>", cost=0.02)])
    got4 = llm.ask(config, "html", URL, first=None, first_cost=contract.Cost(usd=0.01, source="batch"))
    assert len(sent) == 1 and got4.cost.usd == pytest.approx(0.03)
