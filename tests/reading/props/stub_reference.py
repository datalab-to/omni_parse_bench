"""A reference reader for the harness's own test: an HTML visibility model, written in Python
independently of the reader, at level "lines". It reads the `tree` of each row (never the markup), drops
what the page hides, opens a line at a line-breaking element and at `<br>`, reads an image as U+FDE0, and
gives each line without blanks. Run: `python -m tests.reading.props.stub_reference < rows.jsonl`."""

from __future__ import annotations

import json
import os
import re
import sys

HIDDEN_TAGS = {"script", "style", "template", "noscript", "head", "title"}
# every element the model starts a line with and the cell tags
BREAKS = {
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table", "pre",
    "blockquote", "hr", "section", "article", "header", "footer", "nav", "aside", "main", "figure", "form",
    "address", "details", "summary", "fieldset", "legend", "thead", "tbody", "tfoot", "tr", "caption", "body",
    "html", "center", "menu", "dir", "option", "select", "textarea", "figcaption", "td", "th", "br",
}  # fmt: skip
FIGURES = {"img", "svg", "canvas", "object", "embed", "video"}
HIDE_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?=;|$)", re.I
)


def hidden(el: dict) -> bool:
    a = el["attrs"]
    return (
        el["tag"] in HIDDEN_TAGS
        or "hidden" in a
        or bool(HIDE_STYLE.search(a.get("style", "")))
        or (el["tag"] == "input" and a.get("type", "").lower() == "hidden")
    )


def lines_of(root: dict) -> list[str]:
    lines: list[list[str]] = [[]]

    def newline() -> None:
        lines.append([])

    def text(s, in_pre: bool = False) -> None:
        if not s:
            return
        if in_pre and "\n" in s:
            for i, part in enumerate(s.split("\n")):
                if i:
                    newline()
                if part:
                    lines[-1].append(part)
        else:
            lines[-1].append(s)

    def walk(el: dict, in_pre: bool = False) -> None:
        if el.get("comment"):
            return
        if hidden(el):
            return
        tag = el["tag"]
        if PLANT == "drop_td" and tag == "td":
            return
        if tag == "img":
            lines[-1].append("\ufde0")
            return
        if tag in FIGURES:
            if not (tag == "svg" and not el["kids"] and not (el["text"] or "").strip()):
                lines[-1].append("\ufde0")
        edge = tag in BREAKS
        if edge:
            newline()
        child_pre = in_pre or tag == "pre"
        text(el["text"], child_pre)
        for k in el["kids"]:
            walk(k, child_pre)
            text(k["tail"], child_pre)
        if edge and tag != "br":
            newline()

    walk(root)
    return [s for s in (" ".join("".join(line).split()) for line in lines) if s]


PLANT = os.environ.get("STUB_PLANT", "")  # a fault put in on purpose, to see the harness name it


def main() -> None:
    for raw in sys.stdin:
        if raw.strip():
            row = json.loads(raw)
            print(
                json.dumps({"id": row["id"], "lines": lines_of(row["tree"])}, ensure_ascii=False),
                flush=True,
            )


if __name__ == "__main__":
    main()
