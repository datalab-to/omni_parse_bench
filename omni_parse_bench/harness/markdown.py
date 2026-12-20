"""Markdown to HTML converter (`to_html`) and markdown helpers used by provider adapters.

`to_html` is the one Markdown converter. No scorer calls it: an adapter whose system
answers in Markdown writes its `outputs["html"]` through `to_html`, and the scorers read that stored HTML once
(`views.html`).

The contract, where `to_html` is not CommonMark + GFM (each a stated choice, not a defect; the table's
row family is `tests/reading/test_markdown_table_hold.py`):

- Maths is held out whole (`$$..$$`, `\\[..\\]`, `\\(..\\)`, `$..$`): its `*` and `_` are maths, not
  emphasis.
- The inside of a `<table>` is HTML: a blank line in a cell, an indented row and `**x**` in a cell draw as
  written (the page is HTML, and Markdown inside an HTML text node draws literally). The table's tags are
  kept, so it is one HTML block as CommonMark has it: the line after `</table>` is its own text, and Markdown
  begins after a blank line.
- An email in angle brackets (`<user@example.com>`) is text, not an autolink: its `<` is escaped.
- Reference definitions (`[foo]: https://...`) are not read: the line is text and `[foo]` is text.
- The page is dedented as a whole (`textwrap.dedent`) before it is read, so an indented page is not one code
  block.
- An outer fence that wraps the whole page (```` ```markdown ````, ```` ```html ````) is taken off, and a
  leading YAML front matter block is dropped.
"""

import functools
import html as _html
import re
import textwrap

from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import views
from omni_parse_bench.reading.classes import GROUP_MARKS, MARKDOWN_HTML_BLOCK_TAGS


def to_html(md: str) -> str:
    """Convert provider markdown to HTML, preserving page text that CommonMark would drop or rewrite."""
    md = unwrapped(md)
    md = _FRONT_MATTER.sub("", md, count=1)
    md = textwrap.dedent(md)
    md, raw = views.hold(md, _HTML_ELEMENT)
    md, raw = views.hold(md, _CODE, raw)
    md = _EMAIL.sub("&lt;", md)
    md = views.release(md, raw)
    md, held = _hold_tables(md)
    md, held = views.hold(md, _DISPLAY_MATH, held)
    parts = _ROWS.split(md)
    for i, part in enumerate(parts):
        parts[i], held = views.hold(part, _ROW_MATH if i % 2 else _INLINE_MATH, held)
        parts[i] = _hold_math(parts[i], held, rows=bool(i % 2))
    md = "".join(parts)
    return views.release(_renderer().render(md), held)


def _hold_tables(md: str) -> tuple[str, views.Held]:
    """Hold what a `<table>` element holds, and leave its tags: the held element is still one HTML block
    that a blank line ends, as CommonMark has it, so what follows `</table>` on the next line is the block's
    own text and a line after a blank line is Markdown. What is inside the table is HTML and is never
    rendered as Markdown (a blank line in a cell, an indented row, `**x**` in a cell draw as written)."""
    held = views.Held.for_text(md)

    def one(m: re.Match[str]) -> str:
        held.append(m[2])
        return f"{m[1]}{views.placeholder(m[2], len(held) - 1, held.tag)}{m[3]}"

    return _TABLE.sub(one, md), held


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
_TABLE = re.compile(r"(<table\b[^>]*>)(.*?)(</table>)", re.S | re.I)
_HTML_ELEMENT = re.compile(
    rf"<({'|'.join(MARKDOWN_HTML_BLOCK_TAGS)})\b.*?</\1\s*>",
    re.S | re.I,
)
_DISPLAY_MATH = re.compile(r"\$\$.+?\$\$|\\\[.+?\\\]", re.S)


def _inline_math_re(body: str, tail: str = "") -> re.Pattern[str]:
    return re.compile(rf"(?<!\\)\$(?!\s){body}(?<![\s\\])\${tail}|\\\(.+?\\\)", re.S)


_INLINE_MATH = _inline_math_re(r"[^$\n]+?")
_ROW_MATH = _inline_math_re(
    rf"(?:(?=[^$\n]*[\\^_{{])(?!\d[\d{re.escape(GROUP_MARKS)}]*\s*\|)[^$\n]+?|[^$\n|]+?)",
    r"(?!\d)",
)
_ROWS = re.compile(r"(?m)((?:^[ \t]*\|.*(?:\n|$))+)")


def _hold_math(part: str, held: views.Held, rows: bool) -> str:
    spans = [x for x in mathspans.find(part) if not (rows and "|" in part[x.start : x.end])]
    for x in reversed(spans):
        held.append(part[x.start : x.end])
        part = f"{part[: x.start]}{views.placeholder(held[-1], len(held) - 1, held.tag)}{part[x.end :]}"
    return part


@functools.cache
def _renderer():
    import markdown_it

    md = markdown_it.MarkdownIt("commonmark", {"html": True})
    return md.enable(["table", "strikethrough"]).disable("reference")
