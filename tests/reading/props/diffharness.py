"""The differential harness: the Python reader against a reference reader that runs as one local process.

A reference is any program that reads one JSON object per line on stdin and writes one per line on stdout:

    in   {"id": 7, "html": "<p>a<b>b</b></p>", "tree": {...}}
    out  {"id": 7, "lines": ["ab"]}                       level "lines"
         {"id": 7, "tokens": [["Word", "ab", null, ["b"]], ...]}   level "tokens" (cls, text, cell, marks)

`tree` is what the HTML parser returns for `html` (the reference reads the tree, not the markup): an object
`{"tag", "attrs", "text", "kids", "tail"}` per element, `{"comment": true, "tail"}` per comment. A "lines"
answer is the page's lines (an image as U+FDE0; blanks and folding are the harness's); a
"tokens" answer is the tokens of `read`, `cell` as `[table, row, column]` or null, the tag marks sorted.

`run_reference(cmd, pages)` talks to the process; `python_answer` is the Python reader's answer at either
level; `classify` names a disagreement by the constructs the page holds, so a run reports classes with a
shortest witness each, not a list of pages.
"""

from __future__ import annotations

import atexit
import html
import json
import os
import re
import shlex
import subprocess
from collections import defaultdict

import unicodedata2 as unicodedata

from omni_parse_bench.reading import classes, fold, reader
from omni_parse_bench.reading.classes import IMAGE_MARK_CHAR as IMAGE_MARK
from omni_parse_bench.reading.reader import BREAK, IMAGE, SPACE

from . import oracle


def tree_json(source: str) -> dict:
    """The html5lib tree of `source` as the reference reads it (local tag names, as the reader reads it)."""

    def node(el) -> dict:
        tag = el.tag
        if not isinstance(tag, str):
            return {"comment": True, "tail": el.tail}
        return {
            "tag": tag.rsplit("}", 1)[-1],
            "attrs": dict(el.attrib),
            "text": el.text,
            "kids": [node(k) for k in el],
            "tail": el.tail,
        }

    return node(oracle.tree(source))


def canonical(line: str) -> str:
    """A line as the reader and a reference that does not fold both give it. Letters, digits and marks as one
    reading has them (composed, digit values, case folded: `test_html_layer.letters`); a run of anything else
    (punctuation, symbols, what draws nothing) as one placeholder, since the fold rewrites those and has
    tests of its own; an image mark as itself. A difference left is a difference of the walk."""
    out: list[str] = []
    for c in unicodedata.normalize("NFKC", fold.arabic_joining(line)):
        cat = unicodedata.category(c)
        if classes.DRAWS_NOTHING.fullmatch(c) or c in classes.FORMAT_OVERLAYS:
            continue  # what draws nothing, and a strike or underline overlay (a mark of its letter)
        if c == IMAGE_MARK:
            out.append(c)
        elif cat[0] in "LNM":
            d = unicodedata.decimal(c, None)
            out.append(str(d) if d is not None else c.casefold())
        elif not (classes.is_blank(c) or cat == "Cc"):
            if not out or out[-1] != "\u00b7":
                out.append("\u00b7")
    key = "".join(out)
    return key if key.strip("\u00b7") else ""


def lines_of(raw: list[str], *, tokenized: bool = False) -> list[str]:
    """The canonical lines. A reference's lines are the walk's text as written; `tokenized` reads each through
    the reader's own token rules for a plain string (`reader.tokenize` of the text escaped: the walk has
    already decoded its entities, so `&amp;amp;` is the text `&amp;`, not `&`), so what the fold and the
    script rules do to text is done to both sides and a difference left is the walk's."""
    if tokenized:
        raw = [
            IMAGE_MARK.join(
                "".join(t.text for t in reader.tokenize(html.escape(part, quote=False)) if t.cls != BREAK)
                for part in line.split(IMAGE_MARK)
            )
            for line in raw
        ]
    return [c for c in map(canonical, raw) if c]


def python_lines(source: str) -> list[str]:
    doc = reader.read(source)
    lines: dict[int, str] = {}
    for t in doc.tokens:
        if t.cls in (BREAK, SPACE):
            continue
        lines[t.line] = lines.get(t.line, "") + (IMAGE_MARK if t.cls == IMAGE else t.text)
    return lines_of([s for _, s in sorted(lines.items())])


# the tokens a reference answers at the "tokens" level, as far as it goes: the classes, the marks and the
# cells it models. Both sides are cut to them, so a class the reference does not model yet is no
# disagreement; widen these as it grows (OPB_REF_READER_COVERS="Word,Qty,Sym,Space,Break,Mark,...").
COVERED = frozenset(os.environ.get("OPB_REF_READER_COVERS", "Word,Qty,Sym,Space").split(","))
MARKS = frozenset(os.environ.get("OPB_REF_READER_MARKS", "sup,sub").split(","))
CELLS = "cells" in os.environ.get("OPB_REF_READER_MODELS", "")


def project(tokens: list[list]) -> list[list]:
    """`[cls, text, cell, marks]` tokens cut to what the reference models: covered classes, one Space per
    run of them, the marks it knows, the cell only where it gives cells."""
    out: list[list] = []
    for cls, text, cell, marks in tokens:
        if cls not in COVERED:
            continue
        row = [cls, text, cell if CELLS else None, [m for m in marks if m in MARKS]]
        if cls == SPACE and out and out[-1][0] == SPACE:
            continue
        out.append(row)
    return out


def python_tokens(source: str) -> list[list]:
    doc = reader.read(source)
    return project([[t.cls, t.text, list(t.cell) if t.cell else None, sorted(t.markup)] for t in doc.tokens])


def python_answer(source: str, level: str):
    return python_lines(source) if level == "lines" else python_tokens(source)


def _answer(row: dict, level: str):
    if level == "lines":
        return lines_of(row["lines"], tokenized=True)
    return project(row["tokens"])


_PROCS: dict[tuple[str, str], subprocess.Popen[str]] = {}


def _close_procs() -> None:
    for proc in _PROCS.values():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
    _PROCS.clear()


atexit.register(_close_procs)


def _proc_for(cmd: str) -> subprocess.Popen[str]:
    key = (cmd, os.environ.get("STUB_PLANT", ""))
    proc = _PROCS.get(key)
    if proc is None or proc.poll() is not None:
        proc = subprocess.Popen(
            shlex.split(cmd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        _PROCS[key] = proc
    return proc


def run_reference(cmd: str, sources: list[str], level: str = "lines", *, timeout: float = 600) -> list:
    """The reference's answer for each source, in order, from one long-lived process."""
    if not sources:
        return []
    proc = _proc_for(cmd)
    assert proc.stdin is not None and proc.stdout is not None
    for i, s in enumerate(sources):
        proc.stdin.write(
            json.dumps({"id": i, "html": s, "tree": tree_json(s), "level": level}, ensure_ascii=False) + "\n"
        )
    proc.stdin.flush()
    answers = {}
    while len(answers) < len(sources):
        line = proc.stdout.readline()
        if not line:
            err = proc.stderr.read() if proc.stderr else ""
            _PROCS.pop((cmd, os.environ.get("STUB_PLANT", "")), None)
            raise RuntimeError(f"the reference exited early after {len(answers)}/{len(sources)} pages: {err}")
        if line.strip():
            row = json.loads(line)
            answers[row["id"]] = _answer(row, level)
    return [answers[i] for i in range(len(sources))]


# constructs a source can hold, by the pattern that shows it: a class names a disagreement
CONSTRUCTS = {
    "table": re.compile(r"<table", re.I),
    "span_attr": re.compile(r"\b(?:colspan|rowspan)=", re.I),
    "list": re.compile(r"<(?:ol|ul|li)\b", re.I),
    "heading": re.compile(r"<h[1-6]\b", re.I),
    "hidden": re.compile(
        r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<(?:script|style|template|noscript)\b", re.I
    ),
    "image": re.compile(r"<(?:img|svg|canvas|object|embed|video|picture)\b", re.I),
    "math": re.compile(r"<math\b|\$|\\\(|\\\[", re.I),
    "script_run": re.compile(r"<su[pb]\b", re.I),
    "mark": re.compile(r"<(?:b|i|u|s|del|ins|strike|strong|em|mark|code|tt)\b", re.I),
    "break": re.compile(r"<br\b|<hr\b", re.I),
    "entity": re.compile(r"&#?\w+;"),
    "input": re.compile(r"<input\b", re.I),
    "figure": re.compile(r"<fig", re.I),
    "comment": re.compile(r"<!--"),
    "pre": re.compile(r"<pre\b", re.I),
}


def constructs(source: str) -> frozenset[str]:
    return frozenset(k for k, p in CONSTRUCTS.items() if p.search(source)) or frozenset({"plain_text"})


def first_difference(a, b) -> str:
    """Where two answers first differ, as a short label for a report."""
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return f"item {i}: python {x!r} / reference {y!r}"
    return f"python has {len(a)} items, reference {len(b)}"


def disagreements(sources: list[str], cmd: str, level: str = "lines") -> dict[str, list[tuple[str, str]]]:
    """Per class (the constructs of the page, sorted, joined), the pages the two readers read differently with
    the first difference of each, shortest page first."""
    theirs = run_reference(cmd, sources, level)
    by_class: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for src, ref in zip(sources, theirs, strict=True):
        mine = python_answer(src, level)
        if mine != ref:
            by_class["+".join(sorted(constructs(src)))].append((src, first_difference(mine, ref)))
    for rows in by_class.values():
        rows.sort(key=lambda r: len(r[0]))
    return dict(by_class)


assert IMAGE_MARK == "\ufde0"
