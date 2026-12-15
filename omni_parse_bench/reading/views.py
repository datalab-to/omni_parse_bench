"""Output views (`Html`, `Block`) from the reader's one HTML parse (`htmltext`), plus span-holding helpers."""

import contextvars
import re
from typing import Any, NamedTuple

from omni_parse_bench.reading.classes import FOOTNOTE_MARKS

EQUIV_CURRENT: contextvars.ContextVar[Any] = contextvars.ContextVar("opb_equiv", default=None)


HOLD_OPEN, HOLD_CLOSE = "\ue000", "\ue001"
# Word-divider placeholders flank as punctuation in markdown-it (docs/scoring/reader.md, M695).
HOLD_OPEN_P, HOLD_CLOSE_P = "\U0001039f", "\U000103d0"
CHECKED, UNCHECKED = "☒", "☐"
# Paragraph separator: whitespace to text readers, not a line start to `^` anchored on `\n`.
BREAK = "\u2029"

FOOTNOTE_MARK = re.compile(rf"\s*(?:\d{{1,3}}|[{re.escape(FOOTNOTE_MARKS)}]{{1,3}})\s*")
FOOTNOTE_BRACKET = re.compile(r"\[\s*\d{1,3}\s*\]")

LABELS = (
    "text",
    "heading",
    "page_furniture",
    "list",
    "caption",
    "footnote",
    "equation",
    "code",
    "table",
    "form",
    "figure",
)

Box = tuple[float, float, float, float]


class MalformedOutput(ValueError):
    """Raised when a system output does not match the expected HTML or block schema."""


class Html(NamedTuple):
    html: str
    text: str
    seen: str
    kept: str = ""


class Block(NamedTuple):
    label: str
    bbox: Box
    text: str


class Seq:
    """String with optional per-character `(lo, hi)` source offsets preserved across regex substitutions."""

    __slots__ = ("s", "lo", "hi")

    def __init__(self, s: str, lo: list[int] | None = None, hi: list[int] | None = None) -> None:
        self.s, self.lo, self.hi = s, lo, hi

    @classmethod
    def tracking(cls, s: str) -> "Seq":
        return cls(s, list(range(len(s))), list(range(1, len(s) + 1)))

    def sub(self, pattern: re.Pattern[str], repl, placed: list[tuple[int, int]] | None = None) -> "Seq":
        if self.lo is None and placed is None:
            return Seq(pattern.sub(repl, self.s))
        s, parts, lo, hi, i, n = self.s, [], [], [], 0, 0
        for m in pattern.finditer(s):
            a, b = m.span()
            r = repl(m) if callable(repl) else repl
            parts += [s[i:a], r]
            n += a - i
            if placed is not None:
                placed.append((n, n + len(r)))
            n += len(r)
            if self.lo is not None:
                lo += self.lo[i:a]
                hi += self.hi[i:a]
                if r == s[a:b]:
                    lo += self.lo[a:b]
                    hi += self.hi[a:b]
                    i = b
                    continue
                if a < b:
                    first, last = self.lo[a], self.hi[b - 1]
                else:
                    first = last = self.lo[a] if a < len(self.lo) else (self.hi[-1] if self.hi else 0)
                lo += [first] * len(r)
                hi += [last] * len(r)
            i = b
        if i == 0 and not parts:
            return self
        parts.append(s[i:])
        if self.lo is None:
            return Seq("".join(parts))
        return Seq("".join(parts), lo + self.lo[i:], hi + self.hi[i:])

    def source(self, start: int, end: int) -> tuple[int, int]:
        return self.lo[start], self.hi[end - 1]


def html(s: str) -> Html:
    """Build `Html` views from the reader's one HTML parse (`htmltext.visible_views`)."""
    if not isinstance(s, str):
        raise MalformedOutput(f"html must be a string, not {type(s).__name__}: {s!r:.80}")
    from .reader import htmltext

    clean, visible, kept = htmltext.visible_views(s)
    return Html(clean, visible, visible, kept)


def with_alt(v: Html) -> Html:
    """Return `v` with image alt text kept as its HTML (used by `figure_text`)."""
    return Html(v.kept or v.html, v.text, v.seen, v.kept)


def blocks(raw: list) -> tuple[Block, ...]:
    """Validate and convert a layout output's block list into `Block` tuples."""
    if not isinstance(raw, list):
        raise MalformedOutput(f"blocks must be a list, not {type(raw).__name__}: {raw!r:.80}")
    out = []
    for i, b in enumerate(raw):
        if not (isinstance(b, dict) and {"label", "bbox"} <= set(b) <= {"label", "bbox", "text"}):
            raise MalformedOutput(f"block {i} isn't an object of label, bbox and text: {b!r:.80}")
        label, bbox, text = b["label"], b["bbox"], b.get("text")
        if not (isinstance(label, str) and label in LABELS):
            raise MalformedOutput(f"block {i}: label {label!r} isn't one of {LABELS}")
        # fmt: off
        if not (isinstance(bbox, (list, tuple)) and len(bbox) == 4 and all(
                isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1 for x in bbox)):
            raise MalformedOutput(f"block {i}: bbox {bbox!r:.80} isn't four numbers from 0 to 1")
        # fmt: on
        if not (text is None or isinstance(text, str)):
            raise MalformedOutput(f"block {i}: text must be a string or null, not {text!r:.80}")
        out.append(Block(label, tuple(bbox), text or ""))
    return tuple(out)


def text(s: str, *, alt: bool = True) -> str:
    """Return the visible text of HTML `s` via the one parse (`htmltext`)."""
    from .reader import htmltext

    return htmltext.text_of_html(s, alt=alt)


def reading(q: Seq, *, alt: bool = True) -> Seq:
    """Return the text view of `q` via `htmltext.reading_of_html`, tracking source offsets when present."""
    from .reader import htmltext

    return htmltext.reading_of_html(q, alt=alt)


def hold(s: str, pattern: re.Pattern[str], held: list[str] | None = None) -> tuple[str, list[str]]:
    """Replace each match of `pattern` with a placeholder and record the original spans in `held`."""
    if held is None:
        s, held = s.translate(_NO_MARKERS), []

    def one(m: re.Match[str]) -> str:
        held.append(m[0])
        return placeholder(m[0], len(held) - 1)

    return pattern.sub(one, s), held


def placeholder(span: str, n: int) -> str:
    """Return placeholder `n` with flanking markers matching `span`'s first and last characters."""
    # fmt: off
    return (f"{HOLD_OPEN_P if _punct(span[:1]) else HOLD_OPEN}{n}"
            f"{HOLD_CLOSE_P if _punct(span[-1:]) else HOLD_CLOSE}")
    # fmt: on


def release(s: str, held: list[str]) -> str:
    """Restore placeholders created by `hold` in order."""
    out: list[str] = []
    for x in held:
        out.append(_HELD.sub(lambda m: out[int(m[1])], x))
    return _HELD.sub(lambda m: out[int(m[1])], s) if held else s


# ------------------------------------------------------------------------------------------- helpers
_HELD = re.compile(f"[{HOLD_OPEN}{HOLD_OPEN_P}](\\d+)[{HOLD_CLOSE}{HOLD_CLOSE_P}]")
_NO_MARKERS = {ord(c): None for c in (HOLD_OPEN, HOLD_CLOSE, HOLD_OPEN_P, HOLD_CLOSE_P)}


def _punct(ch: str) -> bool:
    from markdown_it.common.utils import isPunctChar

    return ch in (HOLD_OPEN_P, HOLD_CLOSE_P) or isPunctChar(ch)
