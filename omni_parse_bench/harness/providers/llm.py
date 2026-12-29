"""Single-shot LLM parsing: the page image goes to the model, one call per output.

`call` is a loop over pure pieces, public so that a runner that sends the same requests another way (a
batch API) reads the replies by the same rules:

    request_body(config, output, image_url)   the JSON body of one output's request
    classify(body, output, config)            what one reply is: usable, blank, length, content_filter or
                                              unusable
    TERMINAL                                  the finish reasons that fail the page without asking again
    terminal_error(kind, body, config, cost)  the page's final failure for a length or content_filter reply
    refusal(exc)                              a 403 safety block as the page's final failure
    cost(usage)                               what one reply cost
    ask(config, output, image_url, ...)       the attempt loop, optionally starting from a batch reply `first`
"""

import base64
import dataclasses
import hashlib
import io
import json
import math
import os
import random
import re
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar, Literal

import openai
from omni_bench_core import adapter

from .. import markdown
from .. import budget, contract, errors, layout, raster
from ..adapter import Parser

SUPPORTS = frozenset({"html", "blocks"})
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
LONG_EDGE = 2048  # pixels on the page image's long edge
TERMINAL = ("length", "content_filter")  # finish reasons that fail the page without asking again

TRANSCRIBE = """\
Transcribe this document page into HTML, faithfully and completely, in natural reading order.

- Keep every piece of text printed on the page, exactly as written: headings, body text, lists, \
captions, footnotes, and the page's running headers, footers and page numbers.
- Headings as <h1> to <h6>, paragraphs as <p>, bold as <b>, italic as <i>.
- Tables as <table>, with colspan and rowspan where cells are merged.
- Math as LaTeX: inline between $ and $, displayed between $$ and $$.
- Form checkboxes as ☐ (empty) or ☑ (ticked).
- Leave pictures out; don't describe them.

Return only the HTML."""
LAYOUT = """\
Segment this document page into layout blocks. Each block's type is one of:
- "heading": a title or section heading;
- "page_furniture": a running page header or footer, or a page number, in the top or bottom margin;
- "text": a paragraph of running text;
- "list": a list, or one item of a bulleted or numbered list;
- "caption": the caption of a figure or a table;
- "footnote": a note at the foot of the page or of a table;
- "equation": a displayed equation;
- "code": a code listing;
- "table": a table;
- "form": a region of form fields: labels with spaces, lines or boxes to fill in; or
- "figure": a picture, chart, diagram, drawing, logo or signature.
Output one JSON object per line (JSON Lines, no array, no markdown fence): {"type": <type>, \
"bbox": [xmin, ymin, xmax, ymax], "text": <the block's full text on one line>}. bbox is \
[left, top, right, bottom] on a 0-1000 scale of the page, with (0, 0) at the top-left corner \
(xmin <= xmax, ymin <= ymax). For tables give the cell text in reading order; for figures only the \
text printed inside them, or "" if none. Blocks must not overlap and must be tight around their \
content. Every block on the page, nothing else."""
PROMPTS = {"html": TRANSCRIBE, "blocks": LAYOUT}
# Prompt digests of earlier LAYOUT prompts that asked for [ymin, xmin, ymax, xmax] arrays, kept so
# re-reading saved runs preserves their coordinate order.
_LEGACY_LAYOUT_SHAS = frozenset({"8d488da3025f"})
# The layout prompt names its types by the block kinds (views.LABELS).
LABELS = {
    k: k
    for k in (
        "heading",
        "page_furniture",
        "text",
        "list",
        "caption",
        "footnote",
        "equation",
        "code",
        "table",
        "form",
        "figure",
    )
}


@dataclasses.dataclass(frozen=True)
class LLM(Parser):
    """A vision-language model (GPT, Claude, ...) through any OpenAI-compatible endpoint; the published runs
    use OpenRouter, which returns billed cost (`usage.cost`). `model` is the provider name, never an option.

    One call per output, the page image at high detail, the same prompts for every model:

        html      transcribe the page as HTML, keeping everything printed on it
        blocks    the page's layout blocks, one JSON object per line, boxes on a 0-1000 grid as
                  [xmin, ymin, xmax, ymax] ([left, top, right, bottom])

    A markdown reply goes through `markdown.to_html`, as every system's markdown does; a reply that doesn't
    parse is asked for again. An empty reply (nothing, whitespace, an empty fence or an empty <html>) is a
    blank page, a valid answer: `html` "" or no `blocks`, asked for once more in case it was transient, then
    accepted. No sampling setting is sent, so each model runs at its own defaults.

    Auth: OPENROUTER_API_KEY (or OPENAI_API_KEY) for OpenRouter; for another `base_url`, OPB_ENDPOINT_KEY if
    set. `chat`, `answer` and the helpers below are shared with the open models' adapters.

        opb init openai/gpt-5.6-sol > config.yaml
        opb run --config config.yaml --set rows.sample=20
    """

    model: str = dataclasses.field(metadata={"help": "an OpenRouter org/model id"})
    max_output_tokens: int = dataclasses.field(
        default=32000,
        metadata={
            "help": "the most tokens the model may write for one output; a reply cut there fails the page"
        },
    )
    base_url: str = DEFAULT_BASE_URL
    attempts: int = dataclasses.field(
        default=3,
        metadata={
            "help": "how many times one output is asked for when a reply is unusable (it doesn't parse)"
        },
    )

    name: ClassVar[str] = "llm"
    SUPPORTS: ClassVar[frozenset[str]] = SUPPORTS
    keys: ClassVar[tuple[str, ...]] = ("OPENROUTER_API_KEY",)
    ENV: ClassVar[str] = (
        "OPENAI_API_KEY can stand in for OPENROUTER_API_KEY; with another base_url, no key "
        "is needed, and OPB_ENDPOINT_KEY, if set, is sent as the endpoint's bearer token"
    )

    def missing_keys(self) -> list[str]:
        """None for an endpoint other than OpenRouter, or when OPENAI_API_KEY stands in for its key."""
        if self.base_url != DEFAULT_BASE_URL or os.environ.get("OPENAI_API_KEY"):
            return []
        return super().missing_keys()

    @property
    def provider(self) -> str:
        """The model id: one adapter stands for every model behind the endpoint, so the model names the
        run."""
        return self.model

    def requests(self, wants: frozenset[str]) -> list[contract.Request]:
        return requests(wants, self)

    def send(self, page: Path, request: contract.Request, *, timeout: float) -> contract.Call:
        return call(page, request, timeout=timeout, config=self)

    def parse(self, raw: Any, request: contract.Request) -> tuple[dict, dict]:
        return parse(raw, request, self)


def requests(wants: frozenset[str], config: LLM) -> list[contract.Request]:
    """One call per output, each with its own prompt."""

    # Note: the prompt's digest is part of what was sent, so a changed prompt is a different run.
    def sha(o):
        return hashlib.sha256(PROMPTS[o].encode()).hexdigest()[:12]

    return [
        contract.Request(frozenset({o}), {"model": config.model, "prompt": o, "prompt_sha": sha(o)})
        for o in sorted(wants)
    ]


def image(page: Path, long_edge: int = LONG_EDGE) -> bytes:
    """The page as a PNG, its long edge at most `long_edge` pixels."""
    from PIL import Image

    if page.suffix.lower() == ".pdf":
        img = raster.render(page, lambda size: long_edge / max(size))
    else:
        img = Image.open(page)
        img.thumbnail((long_edge, long_edge))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
# Note: a line ending in a colon before the page, or any line before a fence naming html or markdown.
_PREAMBLE = re.compile(r"\A[^\n<`]*(?::[ \t]*\n+(?=<|```)|\n+(?=```(?:html|markdown|md)[ \t]*\n))", re.I)
_MARKDOWN = re.compile(r"(?m)^[ \t]{0,3}(?:#{1,6}[ \t]|\|.*\||[-*+][ \t]|\d{1,9}[.)][ \t])|\*\*\S")


def reply(text: str) -> str:
    """A reply's page: without leaked reasoning (<think>), a line introducing it ("Here is the
    transcription:") or a fence around it (`markdown.unwrapped`); a fenced listing inside it stays."""
    text = _PREAMBLE.sub("", _THINK.sub("", text).strip())
    return markdown.unwrapped(text).strip()


def as_html(text: str) -> str:
    """A reply as HTML. A reply that starts with a tag is HTML whatever it holds: `**` inside LaTeX
    (`^{**}`) is not markdown. Otherwise any markdown structure (a heading, a table row, a list item,
    **bold**) means markdown, which markdown.to_html converts with any HTML in it kept; only a reply
    with none is taken as HTML as it is."""
    text = reply(text)
    if text.startswith("<"):
        return text
    return markdown.to_html(text) if _MARKDOWN.search(text) or "<" not in text else text


def _objects(text: str) -> list:
    """The JSON values in a layout reply: a JSON array, or objects one per line or spread over lines.
    A line that isn't JSON is kept as a string, for `as_blocks` to salvage."""
    try:
        whole = json.loads(text)
        return whole if isinstance(whole, list) else [whole]
    except json.JSONDecodeError:
        pass
    out, i, decoder = [], 0, json.JSONDecoder()
    while i < len(text):
        if text[i].isspace() or text[i] in ",[]":
            i += 1
            continue
        try:
            obj, i = decoder.raw_decode(text, i)
            out.append(obj)
        except json.JSONDecodeError:
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            out.append(text[i:end])
            i = end
    return out


_DICT_BOX_KEYS: tuple[tuple[str, str, str, str], ...] = (
    ("x1", "y1", "x2", "y2"),
    ("x0", "y0", "x1", "y1"),
    ("xmin", "ymin", "xmax", "ymax"),
    ("x_min", "y_min", "x_max", "y_max"),
    ("left", "top", "right", "bottom"),
)


def _num(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError("bool is not a coordinate")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite coordinate")
    return number


def _box_from_dict(box: dict) -> tuple[float, float, float, float] | None:
    lowered = {str(k).lower(): v for k, v in box.items()}
    for keys in _DICT_BOX_KEYS:
        if all(k in lowered for k in keys):
            try:
                x0, y0, x1, y1 = (_num(lowered[k]) for k in keys)
            except (TypeError, ValueError):
                return None
            return x0, y0, x1, y1
    return None


def _box_from_array(box: list, *, yxyx: bool) -> tuple[float, float, float, float] | None:
    if len(box) != 4:
        return None
    try:
        a, b, c, d = (_num(v) for v in box)
    except (TypeError, ValueError):
        return None
    return (b, a, d, c) if yxyx else (a, b, c, d)


def _extract_box(box: Any, *, yxyx: bool) -> tuple[float, float, float, float] | None:
    """Read a box (named dict, 4-element array, or non-empty list of either for a multi-line union)
    into `(x0, y0, x1, y1)` on the 0-1000 scale, or None when malformed."""
    if isinstance(box, dict):
        return _box_from_dict(box)
    if not isinstance(box, list) or not box:
        return None
    # Note: a block given as a box per line (list of dicts or list of 4-element arrays) is one block,
    # over their union.
    if all(isinstance(b, dict) for b in box):
        parts = [_box_from_dict(b) for b in box]
        if any(p is None for p in parts):
            return None
        valid = [p for p in parts if p is not None]
        return (
            min(p[0] for p in valid),
            min(p[1] for p in valid),
            max(p[2] for p in valid),
            max(p[3] for p in valid),
        )
    if all(isinstance(b, list) and len(b) == 4 for b in box):
        parts = [_box_from_array(b, yxyx=yxyx) for b in box]
        if any(p is None for p in parts):
            return None
        valid = [p for p in parts if p is not None]
        return (
            min(p[0] for p in valid),
            min(p[1] for p in valid),
            max(p[2] for p in valid),
            max(p[3] for p in valid),
        )
    return _box_from_array(box, yxyx=yxyx)


def _salvage(line: str) -> dict | None:
    """Recover one block from a malformed JSON line (e.g. an unescaped quote in `text`), preserving
    the original box key so named dicts, `[x1, y1, x2, y2]` arrays, and legacy `[ymin, xmin, ymax, xmax]`
    arrays keep their coordinate conventions."""
    dict_box = re.search(r'"(bbox|bbox_2d|box_2d)"\s*:\s*(\{[^{}]*\})', line)
    nested_box = None if dict_box else re.search(r'"(bbox|bbox_2d|box_2d)"\s*:\s*(\[\[.*?\]\])', line)
    list_box = (
        None if (dict_box or nested_box) else re.search(r'"(bbox|bbox_2d|box_2d)"\s*:\s*\[([^\]]+)\]', line)
    )
    if not dict_box and not nested_box and not list_box:
        return None
    kind = re.search(r'"type"\s*:\s*"([^"]*)"', line)
    said = re.search(
        r'"text"\s*:\s*"(.*?)"(?=\s*(?:,\s*"(?:type|bbox|bbox_2d|box_2d)"\s*:|\}\s*$))',
        line,
    ) or re.search(r'"text"\s*:\s*"(.*)"', line)
    out: dict[str, Any] = {
        "type": kind.group(1) if kind else "text",
        "text": said.group(1) if said else "",
    }
    if dict_box:
        key, raw_dict = dict_box.group(1), dict_box.group(2)
        try:
            parsed = json.loads(raw_dict)
        except json.JSONDecodeError:
            parsed = dict(re.findall(r'"([A-Za-z0-9_]+)"\s*:\s*"?(-?[\d.]+)"?', raw_dict))
        out[key] = parsed
    elif nested_box:
        key, raw_nested = nested_box.group(1), nested_box.group(2)
        try:
            out[key] = json.loads(raw_nested)
        except json.JSONDecodeError:
            return None
    else:
        assert list_box is not None
        out[list_box.group(1)] = re.findall(r"-?[\d.]+", list_box.group(2))
    return out


def as_blocks(text: str, *, legacy_yxyx: bool = False) -> list[dict] | None:
    """A layout reply as blocks, or None when it holds none. A line that isn't valid JSON is salvaged
    by its box, type and text, so one unescaped quote costs one block, not the page.

    Boxes are read from `bbox`, `bbox_2d` or `box_2d`:
    - a dict with named coordinates (`x1`/`y1`/`x2`/`y2`, `x0`/`y0`/`x1`/`y1`, `xmin`/`ymin`/`xmax`/`ymax`,
      `x_min`/`y_min`/`x_max`/`y_max` or `left`/`top`/`right`/`bottom`) is unambiguous;
    - a 4-element array under `bbox` is read as `[x1, y1, x2, y2]` (or `[ymin, xmin, ymax, xmax]` when
      `legacy_yxyx=True`, for re-reading saved replies from the earlier layout prompt);
    - a 4-element array under legacy `bbox_2d` or `box_2d` is read as `[ymin, xmin, ymax, xmax]`.
    """
    keys = ("bbox_2d", "box_2d", "bbox") if legacy_yxyx else ("bbox", "bbox_2d", "box_2d")
    out = []
    for obj in _objects(reply(text)):
        if isinstance(obj, str):
            obj = _salvage(obj)
            if obj is None:
                continue
        if not isinstance(obj, dict):
            continue
        box_key = next((k for k in keys if obj.get(k) is not None), None)
        if box_key is None:
            continue
        yxyx = legacy_yxyx or box_key in ("bbox_2d", "box_2d")
        coords = _extract_box(obj[box_key], yxyx=yxyx)
        if coords is None:
            continue  # one malformed box costs its block, not the page
        kind = str(obj.get("type", "text"))
        # Note: the prompt names our kinds; a type outside them (a model's own word) is read by its words.
        out.append(
            layout.block(
                LABELS.get(kind) or layout.guess(kind),
                coords,
                (1000, 1000),
                str(obj.get("text", "")),
            )
        )
    return out or None


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _nonneg_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def cost(usage: Any) -> contract.Cost:
    """What the call cost. Under BYOK (the key's own provider account), `usage.cost` is only
    OpenRouter's fee and the model's price is billed by the provider, stated as
    `cost_details.upstream_inference_cost`; the cost is both (or the upstream charge alone, labeled as a lower
    bound when the fee is absent)."""
    if not isinstance(usage, dict):
        return contract.Cost()
    tokens = {
        "tokens_in": _nonneg_int(usage.get("prompt_tokens")),
        "tokens_out": _nonneg_int(usage.get("completion_tokens")),
    }
    details = usage.get("cost_details")
    upstream = details.get("upstream_inference_cost") if isinstance(details, dict) else None
    fee = usage.get("cost")
    if usage.get("is_byok") and _finite(upstream):
        if _finite(fee):
            return contract.Cost.reported(
                float(fee) + float(upstream), "usage.cost + cost_details.upstream_inference_cost", **tokens
            )
        return contract.Cost.reported(
            float(upstream), "cost_details.upstream_inference_cost (fee unknown)", **tokens
        )
    return contract.Cost.reported(fee if _finite(fee) else None, "usage.cost", **tokens)


_cost = cost  # Note: the old name, kept for code that imports it.


def _check_output(output: str) -> None:
    if output not in SUPPORTS:
        raise ValueError(f"unknown llm output {output!r}; expected one of {sorted(SUPPORTS)}")


def request_body(config: LLM, output: str, image_url: str) -> dict:
    """The JSON body of the chat completion for `output` of one page, as sent on the wire (and accepted by
    `chat`). `image_url` is the page's PNG, a `data:` URL or one the endpoint can fetch. OpenRouter is asked
    for the reply's cost (`usage.include`)."""
    _check_output(output)
    content = [
        {"type": "image_url", "image_url": {"url": image_url, "detail": "high"}},
        {"type": "text", "text": PROMPTS[output]},
    ]
    body = {
        "model": config.model,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": config.max_output_tokens,
    }
    if config.base_url == DEFAULT_BASE_URL:
        body["usage"] = {"include": True}
    return body


def _sdk(body: dict) -> dict:
    """A wire body as `chat.completions.create`'s arguments: `usage` moves into `extra_body` (merged)."""
    if "usage" not in body:
        return body
    out = dict(body)
    out["extra_body"] = {**(out.get("extra_body") or {}), "usage": out.pop("usage")}
    return out


def classify(
    body: dict, output: str, config: LLM | None = None
) -> Literal["usable", "blank", "length", "content_filter", "unusable"]:
    """What one reply to `request_body` is, by the rules `call` follows:

        usable          it finished (`stop`) holding a non-empty `output`: the answer
        blank           it finished holding nothing (a blank page): asked for once more, then the answer
        length          it was cut at `max_output_tokens`: final (`terminal_error`)
        content_filter  the provider refused the page: final (`terminal_error`)
        unusable        anything else (cut off by an error, no `choices`, malformed `message`, or text that
                        doesn't parse): asked again

    An unreadable top-level `body` or `choices` raises `SystemFailed`; a malformed `message` or unparseable
    `stop` reply returns `unusable`; anything else `parse` raises is a bug."""
    _check_output(output)
    with adapter.reading("the reply's finish reason"):
        why = finish(body)
    if why in TERMINAL:
        return why
    if why != "stop":
        return "unusable"
    try:
        got = parse(body, contract.Request(frozenset({output}), {}), config)[0].get(output)
    except errors.SystemFailed:
        return "unusable"
    return "usable" if got else "blank"


def terminal_error(kind: str, body: dict, config: LLM, cost: contract.Cost) -> errors.SystemFailed:
    """The page's final failure for a reply `classify` calls `length` or `content_filter`; `cost` is what
    every attempt at the page cost."""
    if kind not in TERMINAL:
        raise ValueError(f"terminal_error takes a kind in {TERMINAL}, not {kind!r}")
    why = (
        f"the reply hit max_output_tokens ({config.max_output_tokens})"
        if kind == "length"
        else "the provider refused the page (content_filter)"
    )
    return errors.SystemFailed(why, status=200, body=body, cost=cost, job_id=body.get("id"))


def refusal(exc: errors.SystemFailed) -> errors.SystemFailed | None:
    """A provider's safety block (HTTP 403, "Gemini blocked the request: SAFETY") as the page's final failure,
    worded like `content_filter`; None for any other failure. Any other 403 is the account's, and stops the
    run."""
    if exc.status != 403 or errors.account_403(exc):
        return None
    detail = exc.body or str(exc)
    return errors.SystemFailed(
        f"the provider refused the page (HTTP 403: {detail})",
        status=403,
        body=exc.body,
        cost=exc.cost,
        job_id=exc.job_id,
    )


def ask(
    config: LLM,
    output: str,
    image_url: str,
    *,
    timeout: float = 900.0,
    first: dict | None = None,
    first_cost: contract.Cost | None = None,
    extra_body: dict | None = None,
) -> contract.Call:
    """One completion for `output` of one page, asked again only while the reply isn't usable: one cut off by
    an error is asked again; one cut at `max_output_tokens` or refused (`content_filter`, or a 403 safety
    block) is final. An empty reply is a blank page: asked again once, then accepted as an empty page, even
    when the other attempts ran out on unusable replies.

    When `first` is given (e.g. attempt 1 already came from a batch API), attempt 0 evaluates `first` without
    sending a request and counts `first_cost` (else `cost(first["usage"])`), then continues synchronously if
    another attempt is needed. When `first` is None and `first_cost` is given, `first_cost` is counted as
    prior spend across the synchronous attempts. Transport failures aren't retried here: the core's retry
    decides."""
    deadline = budget.Budget(timeout)
    payload = request_body(config, output, image_url)
    if extra_body:
        payload["extra_body"] = {**(payload.get("extra_body") or {}), **extra_body}
    last: Any = None
    spent: list[contract.Cost] = [first_cost] if first is None and first_cost is not None else []
    cut, blank = False, None
    for attempt in range(config.attempts):
        if attempt and not (attempt == 1 and first is not None):
            time.sleep(min((2**attempt) + random.uniform(0, 1), deadline.remaining()))
        if attempt == 0 and first is not None:
            body = last = first
            with adapter.reading("the reply's usage and finish reason"):
                spent.append(first_cost if first_cost is not None else cost(body.get("usage")))
                why = finish(body)
        else:
            deadline.check(f"after {attempt} attempt(s) that produced no usable answer")
            try:
                body = last = chat(config.base_url, payload, deadline, spent)
            except errors.SystemFailed as exc:
                if refused := refusal(exc):
                    raise refused from exc
                raise
            with adapter.reading("the reply's usage and finish reason"):
                spent.append(cost(body.get("usage")))
                why = finish(body)
        cut = cut or why != "stop"
        kind = classify(body, output, config)
        if kind in TERMINAL:
            raise terminal_error(kind, body, config, contract.Cost.total(spent))
        if kind == "usable":
            return contract.Call(body, cost=contract.Cost.total(spent), job_id=body.get("id"))
        if kind == "blank":
            # Note: an empty reply may be transient, so it is asked for once more; a second one is the answer.
            if blank:
                break
            blank = body
    if blank:
        return contract.Call(blank, cost=contract.Cost.total(spent), job_id=blank.get("id"))
    raise errors.SystemFailed(
        f"no usable {output} after {config.attempts} attempts"
        + (" (a reply was cut off by an error)" if cut else ""),
        status=200,
        body=last,
        cost=contract.Cost.total(spent),
    )


def call(page: Path, request: contract.Request, *, timeout: float = 900.0, config: LLM) -> contract.Call:
    """One completion for one output of `page`, delegating to `ask` with the page rendered as a PNG data
    URI."""
    b64 = base64.b64encode(image(page)).decode("ascii")
    (output,) = request.outputs
    return ask(config, output, f"data:image/png;base64,{b64}", timeout=timeout)


def key(base_url: str) -> str:
    """The key for an endpoint. Each key goes only to its own endpoint, so the OpenRouter key never
    reaches an opb model server (providers/serve/)."""
    if base_url != DEFAULT_BASE_URL:
        return os.environ.get("OPB_ENDPOINT_KEY", "EMPTY")
    # Note: `keys` (with `missing_keys`) is checked before any call, so one of the two is set.
    return os.environ.get("OPENROUTER_API_KEY") or os.environ["OPENAI_API_KEY"]


def chat(base_url: str, body: dict, deadline: budget.Budget, spent: Sequence[contract.Cost] = ()) -> dict:
    """One chat completion's answer as JSON; every chat call of every adapter goes through here, so their
    failures map alike. `body` is `chat.completions.create`'s arguments; `spent`, what earlier attempts
    cost, is kept on a failure. The SDK's own retries are off, so retries don't multiply."""
    client = openai.OpenAI(base_url=base_url, api_key=key(base_url), max_retries=0)
    try:
        return client.chat.completions.create(
            **_sdk(body), timeout=max(1.0, deadline.remaining())
        ).model_dump()
    except openai.APITimeoutError as exc:
        raise errors.SystemTimeout(
            f"no answer within {deadline.total:g} s", cost=contract.Cost.total(list(spent))
        ) from exc
    except openai.APIStatusError as exc:
        raise errors.SystemFailed(
            f"HTTP {exc.status_code}: {str(exc)}",
            status=exc.status_code,
            body=str(exc.body),
            cost=contract.Cost.total(list(spent)),
        ) from exc
    except openai.APIConnectionError as exc:
        if errors.refused(exc):
            raise
        raise errors.SystemUnreachable(
            f"connection failed: {exc}", cost=contract.Cost.total(list(spent))
        ) from exc
    except json.JSONDecodeError as exc:
        # Note: a reply whose body isn't JSON (cut off in transit) is an answer that never came back whole;
        # the page fails, and a later run with `retry_failed` asks it again.
        raise errors.SystemUnreachable(
            f"the reply wasn't JSON: {exc}", cost=contract.Cost.total(list(spent))
        ) from exc


def image_part(png: bytes) -> dict:
    """A PNG as a chat message's image part."""
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return {"type": "image_url", "image_url": {"url": url}}


def finish(body: dict) -> str | None:
    """Why a chat completion stopped: `stop`, `length`, ..."""
    return ((body.get("choices") or [{}])[0]).get("finish_reason")


def content(body: dict) -> str:
    """A chat completion's text, finished or cut at its token limit (read as it is, as a vendor's own
    client reads it); empty for a page the model read as blank."""
    with adapter.reading("the reply's text"):
        if finish(body) not in ("stop", "length"):
            raise errors.SystemFailed(f"the reply didn't finish: {finish(body)}", status=200)
        return ((body["choices"][0].get("message")) or {}).get("content") or ""


def blank(request: contract.Request) -> tuple[dict, dict]:
    """A blank page's outputs: "" for html and no blocks, for those `request` asks. An empty reply is a blank
    page, a valid answer, for every model this package serves, as for the models asked through an API."""
    return {k: v for k, v in (("html", ""), ("blocks", [])) if k in request.outputs}, {}


def tokens(bodies: list[dict]) -> contract.Cost:
    """The tokens of several chat completions, summed where any states them."""
    usages = [b.get("usage") or {} for b in bodies]
    return contract.Cost.total(
        [
            contract.Cost(tokens_in=u.get("prompt_tokens"), tokens_out=u.get("completion_tokens"))
            for u in usages
        ]
    )


def _blank(html: str) -> bool:
    """Whether HTML shows nothing: no text, picture or table (an empty <html>, <body> or <p>)."""
    import html as _html

    text = _html.unescape(re.sub(r"<[^>]*>", "", html)).strip()
    return not text and not re.search(r"<(?:img|table)\b", html, re.I)


def parse(raw: dict, request: contract.Request, config: LLM | None = None) -> tuple[dict, dict]:
    """The one output in a finished reply: its text as HTML (`as_html`) or as blocks (`as_blocks`)."""
    (output,) = request.outputs
    with adapter.reading("the reply's text"):
        choice = (raw.get("choices") or [{}])[0]
        if choice.get("finish_reason") != "stop":
            raise errors.SystemFailed(f"the reply didn't finish: {choice.get('finish_reason')}", status=200)
        text = (choice.get("message") or {}).get("content")
        if text is not None and not isinstance(text, str):
            raise errors.SystemFailed(f"the reply's content is a {type(text).__name__}, not text", status=200)
    # Note: an empty reply is a blank page, a valid answer: no blocks, or "" for html. A reply with text that
    # holds no blocks, or content that isn't text, is unusable.
    if output == "blocks":
        if not reply(text or ""):
            return {output: []}, {}
        legacy_yxyx = request.sent.get("prompt_sha") in _LEGACY_LAYOUT_SHAS
        value = as_blocks(text, legacy_yxyx=legacy_yxyx)
    else:
        value = as_html(text or "")
        if _blank(value):
            return {output: ""}, {}
    if not value:
        raise errors.SystemFailed(f"no usable {output} in the reply", status=200)
    return {output: value}, {}
