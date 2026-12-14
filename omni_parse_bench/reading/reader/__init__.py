"""The reader: an output's HTML as a document D of blocks, lines and tokens, and a gold string as tokens.

    read(h)           HTML -> `Document`: the visible text only, in blocks and lines, each line tokens
    tokenize(s)       a plain string (a test's gold) -> tokens, by the same rules
    visible_html(h)   the HTML with the text a page hides (and image alt text) taken out, still HTML

One HTML5 parser (html5lib, the WHATWG algorithm, scripting on) reads every output, so malformed HTML has one
reading. Text the page hides is not read; what a reader draws on screen is: `aria-hidden` text is kept.

    dropped    <script> <style> <template> <noscript> <head> <title>, comments, <input type=hidden>, elements
               with the `hidden` attribute or an inline style `display:none` / `visibility:hidden`, and
               everything inside them
    alt text   is not text; a figure contributes its caption
    cells      a table cell is its own block, tagged (table, row, column); a window never crosses one

The tokens are already read at the Text fold: it runs between the quantity scan and word tokenization (rule
`text_fold`), so a token is fixed once per output. The chain's scoring points (docs/scoring/chain.md)
differ only in the edits they make free; a footnote mark is free at every point unless `marks_free` is off.

Tokens (classes below) are fixed for an output: no later step splits or joins one. Text is cut into grapheme
clusters (UAX #29, at the Unicode version of the pinned `regex`), and each cluster takes its script's class:
spaced scripts make a `Word` of a run; Han, kana, Hangul and the phrase-spaced scripts make one `Word` per
cluster. A quantity (`Qty`) is read once, on the raw characters, before any fold.

The reader's rules are named (`RULES`); it reads all of them, unless it is given `rules`.

This package is the entry point (`read`, `tokenize`, and the public names in `__all__`); the work is in its
modules, each a concern:

    records      the token classes, `Token`, `Block`, `Document`, `RULES`
    charscripts  script classes of a cluster (`script_class`) and letter, mark and digit tests
    qtyscan      the quantity scanner: signs, short trailing letter runs, exponents
    wraps        line-end hyphen joins, renumbering after a join, the source of a math element
    linescan     the line scanner: a line of text into tokens
    foldmap      the Id to Text fold of a line and its offset map
    builder      emits blocks, lines and tokens, with offsets in the text and in the markup
    htmltree     the html5lib parse, hidden-node filter, serialization and `visible_html`
    htmlwalk     DOM traversal into `Builder`
    htmltext     HTML text views and source-tracked text extraction

Code outside the package reads the names in `__all__` as `reader.X`; every other name is read from its module.
"""

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from ... import work
from ..views import BREAK as _VIEW_BREAK, MalformedOutput
from . import builder, htmlwalk, records
from .charscripts import PHRASE, SPACED, script_class
from .htmltree import CELL_BLOCK_TAGS, visible_html
from .records import BREAK, CONTENT, MARK, MATH, QTY, RULES, SPACE, SYM, WORD, WRAP, Token

if TYPE_CHECKING:
    from .records import Document

__all__ = [
    "BREAK",
    "CELL_BLOCK_TAGS",
    "CONTENT",
    "MARK",
    "MATH",
    "PHRASE",
    "QTY",
    "RULES",
    "SPACE",
    "SPACED",
    "SYM",
    "Token",
    "WORD",
    "WRAP",
    "read",
    "script_class",
    "tokenize",
    "visible_html",
]


def read(h: str, *, rules: Iterable[str] | None = None, output: bool = True) -> "Document":
    """The document D of an output's HTML. Raises `MalformedOutput` when `h` is not a string. `rules`
    names the reader's rules in force (default: all of `RULES`)."""
    if not isinstance(h, str):
        raise MalformedOutput(f"html must be a string, not {type(h).__name__}: {h!r:.80}")
    active = records.resolve_rules(rules)
    before = work.snapshot()
    h, root, maths, hidden, bare, text_maths = htmlwalk.prepare_tree_with_math_text(h, active)
    b = builder.Builder(active, output)
    htmlwalk.traverse(root, hidden, b, active, maths, bare, text_maths=text_maths)
    doc = b.finish()
    work.check_read(len(h), before)
    return doc


def tokenize(s: str, *, output: bool = False, rules: Iterable[str] | None = None) -> list[Token]:
    """The tokens of a plain string (a test's gold, or text that carries no markup): lines split at "\n" and
    U+2029, `Break` between them, the same classes as `read`. A gold string has no `Wrap`."""
    active = records.resolve_rules(rules)
    b = builder.Builder(active, output)
    for k, piece in enumerate(re.split(f"[\n{_VIEW_BREAK}]", s)):
        if k:
            b.line_break()
        b.text(piece, frozenset(), pre=True)
    b.flush()
    toks = b.finish().tokens
    return [t if t.block < 0 else t.replace(block=-1, line=-1, cell=None) for t in toks]
