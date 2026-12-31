"""Output views (`Html`, `Block`) from the reader's one HTML parse (`htmltext`), plus span-holding helpers."""

import functools
import importlib
import re
from typing import NamedTuple

from omni_parse_bench.reading import caps, ucd
from omni_parse_bench.reading.classes import LABELS, LABEL_SET, LINE_END


def lines(text: str) -> list[str]:
    """`text` cut at each line break (`\\n` or the paragraph separator `BREAK`)."""
    return LINE_END.split(text)


Box = tuple[float, float, float, float]


class MalformedOutput(ValueError):
    """Raised when a system output does not match the expected HTML or block schema."""


class Html(NamedTuple):
    """An output read once (`omni_parse_bench.page.Reading`, docs/scoring/reader.md, "One reading").
    `html`, `text`, `kept`, `images`, `alt_page`, `alt`, `over_cap`, and `doc` are the reader's views."""

    html: str
    text: str
    kept: str = ""
    images: tuple[str, ...] = ()
    alt_page: str = ""
    alt: bool = False
    over_cap: str | None = None
    doc: object | None = None

    def tokens(self, *, in_cell: bool = False, bare_lines: bool = False):
        """The page's tokens, with the readings the chain attaches to the one list."""
        from omni_parse_bench import page

        return page.tokens(self, in_cell=in_cell, bare_lines=bare_lines)

    def tables(self):
        """The page's tables as the reader reads them."""
        from omni_parse_bench import page

        return page.tables(self)

    def segments(self, scope: str = "all", *, base: bool = False) -> list[str]:
        """The text of the page's blocks and cells (`text` outside tables, `table` in them, `all`), a
        figure's caption but not its body, in order; the base reading's when `base`."""
        from omni_parse_bench import page

        return page.segments(self, scope, base=base)

    def image_alts(self) -> tuple[str, ...]:
        """The alt text of every image the output draws, `""` for one with none: `<img>` elements, then
        Markdown images outside code."""
        return self.images

    def with_alt(self) -> "Html":
        """The reading with image alt text as the page's own (`figure_text` reads it)."""
        return with_alt(self)

    def alt_as_text(self) -> "Html":
        """The reading with each alt text written as a block of page text where its image stands."""
        return self._replace(html=self.alt_page) if self.alt_page else self

    def table_tokens(self):
        """The token list the cell ranges of `tables()` index (the paired list on a page with math)."""
        from omni_parse_bench import page

        return page.table_tokens(self)

    def writes_tex(self) -> bool:
        """Whether the page writes a dollar sign or a backslash anywhere."""
        from omni_parse_bench import page

        return page.writes_tex(self)

    def writes_display(self) -> bool:
        """Whether the page writes a display equation (`$$..$$`, `\\[..\\]`, an environment)."""
        from omni_parse_bench import page

        return page.writes_display(self)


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


@functools.lru_cache(maxsize=256)
def _html_cached(s: str) -> Html:
    from .reader import htmltext, rawscan
    from .reader.records import Document

    text_len, depth, peak_unclosed, stray_closes, elements, group_depth, over_cap, stripped = (
        rawscan.measure_clean(s)
    )
    if over_cap is not None:
        doc = Document()
        doc.raw_len = len(s)
        doc.raw_text_len, doc.raw_depth, doc.raw_peak_unclosed = text_len, depth, peak_unclosed
        doc.raw_stray_closes, doc.raw_elements, doc.raw_group_depth = stray_closes, elements, group_depth
        doc.over_cap = over_cap
        return Html(s, "", s, (), "", over_cap=over_cap, doc=doc)
    clean, visible, kept, images, alt_page = htmltext.visible_views(stripped)
    doc = importlib.import_module("omni_parse_bench.reading.reader").read(clean)
    return Html(clean, visible, kept, images, alt_page, over_cap=over_cap, doc=doc)


def html(s: str) -> Html:
    """Build `Html` views from the reader's one HTML parse (`htmltext.visible_views`)."""
    if not isinstance(s, str):
        raise MalformedOutput(f"html must be a string, not {type(s).__name__}: {s!r:.80}")
    return _html_cached(s)


html.cache_clear = _html_cached.cache_clear  # type: ignore[attr-defined]


def with_alt(v: Html) -> Html:
    """Return `v` with image alt text kept as its HTML (used by `figure_text`)."""
    return v._replace(html=v.kept or v.html, alt=True)


def blocks(raw: list) -> tuple[Block, ...]:
    """Validate and convert a layout output's block list into `Block` tuples."""
    if not isinstance(raw, list):
        raise MalformedOutput(f"blocks must be a list, not {type(raw).__name__}: {raw!r:.80}")
    out = []
    for i, b in enumerate(raw):
        if not (isinstance(b, dict) and {"label", "bbox"} <= set(b) <= {"label", "bbox", "text"}):
            raise MalformedOutput(f"block {i} isn't an object of label, bbox and text: {b!r:.80}")
        label, bbox, text = b["label"], b["bbox"], b.get("text")
        if not (isinstance(label, str) and label in LABEL_SET):
            raise MalformedOutput(f"block {i}: label {label!r} isn't one of {LABELS}")
        # fmt: off
        if not (isinstance(bbox, (list, tuple)) and len(bbox) == caps.BBOX_COORDS and all(
                isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1 for x in bbox)):
            raise MalformedOutput(f"block {i}: bbox {bbox!r:.80} isn't four numbers from 0 to 1")
        # fmt: on
        if not (text is None or isinstance(text, str)):
            raise MalformedOutput(f"block {i}: text must be a string or null, not {text!r:.80}")
        out.append(Block(label, tuple(bbox), text or ""))
    return tuple(out)


def html_text(s: str, *, alt: bool = False) -> str:
    """Return the scorer's visible text for HTML `s` (`html(s).text`, stripping hidden elements).
    Returns `""` when `s` exceeds a size or depth cap (`reading.caps`). With `alt=True`, includes
    image `alt` text where each image stands, falling back to `html(s).text` if expanding `alt`
    exceeds a cap. Unlike `views.text`, which keeps hidden elements, applies no caps, and defaults
    to `alt=True`."""
    v = html(s)
    if not alt or v.over_cap is not None or not v.alt_page:
        return v.text
    alt_view = html(v.alt_page)
    return v.text if alt_view.over_cap is not None else alt_view.text


def text(s: str, *, alt: bool = True) -> str:
    """Return the visible text of HTML `s` via the one parse (`htmltext`)."""
    from .reader import htmltext

    return htmltext.text_of_html(s, alt=alt)


def reading(q: Seq, *, alt: bool = True) -> Seq:
    """Return the text view of `q` via `htmltext.reading_of_html`, tracking source offsets when present."""
    from .reader import htmltext

    return htmltext.reading_of_html(q, alt=alt)


class Held(list):
    """Side list of held spans paired with a per-call tag guaranteed absent from the source."""

    def __init__(self, tag: str) -> None:
        super().__init__()
        self.tag = tag

    @classmethod
    def for_text(cls, s: str) -> "Held":
        from .reader.tags import unassigned

        return cls(unassigned(s, 1)[0])


def hold(s: str, pattern: re.Pattern[str], held: Held | None = None) -> tuple[str, Held]:
    """Replace each match of `pattern` with a non-colliding placeholder and record spans in `held`."""
    if held is None:
        held = Held.for_text(s)

    def one(m: re.Match[str]) -> str:
        held.append(m[0])
        return placeholder(m[0], len(held) - 1, held.tag)

    return pattern.sub(one, s), held


def placeholder(span: str, n: int, tag: str = "OPBHOLD0X") -> str:
    """Return placeholder `n` with flanking markers matching `span`'s first and last characters."""
    # fmt: off
    return (f"{';' + tag + 'P' if _punct(span[:1]) else tag + 'A'}{n}"
            f"{'P' + tag + ';' if _punct(span[-1:]) else 'A' + tag}")
    # fmt: on


def release(s: str, held: Held) -> str:
    """Restore placeholders created by `hold` in order."""
    if not held:
        return s
    tag = held.tag
    tag_len = len(tag)
    close_p = f"P{tag};"
    close_a = f"A{tag}"
    out: list[str] = []

    def _expand(text: str) -> str:
        if tag not in text:
            return text
        parts: list[str] = []
        pos = 0
        while (idx := text.find(tag, pos)) != -1:
            end_kind = idx + tag_len
            kind = text[end_kind : end_kind + 1]
            if kind != "A" and kind != "P":
                parts.append(text[pos:end_kind])
                pos = end_kind
                continue
            lead = idx - 1 if kind == "P" and idx > pos and text[idx - 1] == ";" else idx
            num_start = end_kind + 1
            num_end = num_start
            while num_end < len(text) and ucd.isdigit(text[num_end]):
                num_end += 1
            if num_end == num_start:
                parts.append(text[pos:num_start])
                pos = num_start
                continue
            n = int(text[num_start:num_end])
            if text.startswith(close_p, num_end):
                end = num_end + len(close_p)
            elif text.startswith(close_a, num_end):
                end = num_end + len(close_a)
            else:
                parts.append(text[pos:num_end])
                pos = num_end
                continue
            parts.append(text[pos:lead])
            parts.append(out[n])
            pos = end
        parts.append(text[pos:])
        return "".join(parts)

    for x in held:
        out.append(_expand(x))
    return _expand(s)


# ------------------------------------------------------------------------------------------- helpers


def _punct(ch: str) -> bool:
    from markdown_it.common.utils import isPunctChar

    return isPunctChar(ch)
