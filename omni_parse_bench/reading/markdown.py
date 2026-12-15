"""Markdown to HTML converter (`to_html`) and markdown helpers used by provider adapters."""

import functools
import html as _html
import re
import textwrap

from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import views
from omni_parse_bench.reading.classes import GROUP_MARKS, MARKDOWN_LIST_MARKERS


def to_html(md: str) -> str:
    """Convert provider markdown to HTML, preserving page text that CommonMark would drop or rewrite."""
    md = unwrapped(md)
    md = _FRONT_MATTER.sub("", md, count=1)
    md = textwrap.dedent(md)
    pads = mathspans.pads_math(md)
    md, raw = views.hold(md, _HTML_ELEMENT)
    md, raw = views.hold(md, _CODE, raw)
    md = _OL_MARKER.sub(r"\1\\\2", md)
    md = _UL_MARKER.sub(r"\1\\\2", md)
    md = _EMAIL.sub("&lt;", md)
    md = views.release(md, raw)
    md, held = views.hold(md, _TABLE)
    md, held = views.hold(md, _DISPLAY_MATH, held)
    parts = _ROWS.split(md)
    for i, part in enumerate(parts):
        parts[i], held = views.hold(part, _ROW_MATH if i % 2 else _INLINE_MATH, held)
        parts[i] = _hold_math(parts[i], held, pads, rows=bool(i % 2))
    md = "".join(parts)
    return views.release(_renderer().render(md), held)


def unwrapped(md: str) -> str:
    """Strip an outer markdown/html fence wrapping the whole page, keeping inner code fences."""
    lines = md.strip().split("\n")
    if not (m := _FENCE.fullmatch(lines[0])) or m[1].lower() not in _WRAPPERS:
        return md
    fences = [i for i, line in enumerate(lines) if _FENCE.fullmatch(line)]
    if len(fences) % 2:
        return "\n".join(lines[1:])
    return "\n".join(lines[1 : fences[-1]]) if m[1] or fences[-1] == len(lines) - 1 else md


def inserted(tag: str, before: str, after: str) -> str:
    """End an adapter-inserted HTML block tag with a newline when CommonMark would otherwise swallow text."""
    starts = not before or before.endswith("\n")
    nxt = after.split("\n", 2)
    return tag + "\n" if starts and after.startswith("\n") and len(nxt) > 1 and nxt[1].strip() else tag


def alt(content: str) -> str:
    """Format a provider's picture description as an `<img>` element's `alt` attribute."""
    said = " ".join(views.text(content).split())
    return f'<img alt="{_html.escape(said, quote=True)}">' if said else "<img>"


# ------------------------------------------------------------------------------------------- helpers
_FENCE = re.compile(r"[ \t]*```([A-Za-z]*)[ \t]*")
_WRAPPERS = ("", "markdown", "md", "html")
_FRONT_MATTER = re.compile(r"^\s*---[ \t]*\n(?:[ \t]*[A-Za-z_][\w-]*:.*\n)+---[ \t]*(?:\n|$)")
_CODE = re.compile(r"(?ms)^[ \t]*```[^\n]*\n.*?^[ \t]*```[ \t]*$|`[^`\n]+`")
_EMAIL = re.compile(r"<(?=[^<>\s@]+@[^<>\s@]+>)")
_OL_MARKER = re.compile(r"(?m)^([ \t]{0,3}\d{1,9})([.)])(?=[ \t]|$)")
_UL_MARKER = re.compile(rf"(?m)^([ \t]{{0,3}})([{re.escape(MARKDOWN_LIST_MARKERS)}])(?=[ \t]|$)")
_TABLE = re.compile(r"<table\b.*?</table>", re.S | re.I)
_HTML_ELEMENT = re.compile(
    r"<(figure|table|div|details|section|aside|p|pre|blockquote|ul|ol|li|dl|center|form|header|footer|"
    r"article|main|nav|fieldset|figcaption)\b.*?</\1\s*>",
    re.S | re.I,
)
_DISPLAY_MATH = re.compile(r"\$\$.+?\$\$|\\\[.+?\\\]", re.S)
_INLINE_MATH = re.compile(r"(?<!\\)\$(?!\s)[^$\n]+?(?<![\s\\])\$|\\\(.+?\\\)", re.S)
_ROW_MATH = re.compile(
    rf"(?<!\\)\$(?!\s)(?:(?=[^$\n]*[\\^_{{])(?!\d[\d{re.escape(GROUP_MARKS)}]*\s*\|)[^$\n]+?|[^$\n|]+?)"
    r"(?<![\s\\])\$(?!\d)|\\\(.+?\\\)",
    re.S,
)
_ROWS = re.compile(r"(?m)((?:^[ \t]*\|.*(?:\n|$))+)")


def _hold_math(part: str, held: list[str], pads: bool, rows: bool) -> str:
    spans = [x for x in mathspans.find(part, pads) if not (rows and "|" in part[x.start : x.end])]
    for x in reversed(spans):
        held.append(part[x.start : x.end])
        part = f"{part[: x.start]}{views.placeholder(held[-1], len(held) - 1)}{part[x.end :]}"
    return part


@functools.cache
def _renderer():
    import markdown_it

    md = markdown_it.MarkdownIt("commonmark", {"html": True})
    return md.enable(["table", "strikethrough"]).disable("reference")
