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

    records      the token classes, `Token`, `Block`, `Document`
    qtyscan      the quantity scanner: signs, short trailing letter runs, exponents
    wraps        line-end hyphen joins, renumbering after a join, the source of a math element
    linescan     the line scanner: a line of text into tokens
    foldmap      the Id to Text fold of a line and its offset map
    builder      `Builder`: emits blocks, lines and tokens, with offsets in the text and in the markup
    segwrite     the builder's segment writer: normalizes each piece of text and puts it on the line
    lineends     the builder's line ends: line breaks, soft hyphens, combs, bullets and `flush`
    recemit      the builder's record emitter: records and tokens of a flushed line, `finish`
    recscan      record helpers: script and sign flags, free blanks, the scan of a segment into tokens
    pending      the pending token and the tag sets the builder's parts share
    htmltree     the html5lib parse, hidden-node filter, serialization and `visible_html`
    htmlwalk     DOM traversal into `Builder`
    htmltext     HTML text views, source-tracked text extraction and the TeX source of a <math> element

Code outside the package reads the names in `__all__` as `reader.X`; every other name is read from its module.
"""

from ... import work
from ..views import MalformedOutput
from . import builder, htmlwalk, numtext, rawscan
from .markmap import written_marks
from .records import (
    BOUNDARY,
    BREAK,
    BULLET,
    CODE_TEXT,
    CONTENT,
    FIGURE_BODY,
    FIGURE_REGION,
    IMAGE,
    MARK,
    QTY,
    SPACE,
    SYM,
    TABLE_CAPTION,
    WORD,
    WRAP,
    Block,
    Document,
    Heading,
    HtmlList,
    ListItem,
    TableCell,
    TableInfo,
    Token,
)

__all__ = [
    "BOUNDARY",
    "BREAK",
    "BULLET",
    "Block",
    "CODE_TEXT",
    "CONTENT",
    "Document",
    "FIGURE_BODY",
    "FIGURE_REGION",
    "Heading",
    "HtmlList",
    "IMAGE",
    "ListItem",
    "MARK",
    "QTY",
    "SPACE",
    "SYM",
    "TABLE_CAPTION",
    "TableCell",
    "TableInfo",
    "Token",
    "WORD",
    "WRAP",
    "number_claim",
    "read",
    "tokenize",
    "written_marks",
]


def number_claim(s: str):
    """Parse `s` under the Number-claim grammar (`numtext.number`), returning the parsed number or None."""
    return numtext.number(s)


def read(h: str) -> "Document":
    """The document D of an output's HTML. Raises `MalformedOutput` when `h` is not a string."""
    if not isinstance(h, str):
        raise MalformedOutput(f"html must be a string, not {type(h).__name__}: {h!r:.80}")
    before = work.snapshot()
    text_len, depth, peak_unclosed, stray_closes, elements, group_depth, over_cap = rawscan.measure(h)
    if over_cap is not None:
        # a page over a cap is not parsed: its reading is empty and carries the cap it broke
        doc = Document()
    else:
        h, root, maths, hidden = htmlwalk.prepare_tree_with_math_text(h)
        b = builder.Builder()
        htmlwalk.traverse(root, hidden, b, maths)
        doc = b.finish()
    doc.raw_len = len(h)
    doc.raw_text_len, doc.raw_depth, doc.raw_peak_unclosed = text_len, depth, peak_unclosed
    doc.raw_stray_closes, doc.raw_elements, doc.raw_group_depth = stray_closes, elements, group_depth
    doc.over_cap = over_cap
    work.check_read(len(h), before)
    return doc


def tokenize(s: str) -> list[Token]:
    """The tokens of a gold string: read through `read(s)` identically to an output."""
    return read(s).tokens
