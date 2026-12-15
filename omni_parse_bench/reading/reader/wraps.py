"""The reader's wrap and rebound passes: when a hyphen at a line end joins its two words, the
renumbering after a join, and the source of a math element.
"""

import dataclasses
import html as _html
import re

from ..classes import OVERLINE_BARS, WRAP_HYPHENS, letter_script
from .charscripts import is_mark
from .records import BREAK, Document, QTY, SPACE, SYM, Token, WORD, WRAP


def wrap_case_ok(after: str, before: str) -> bool:
    """a Wrap needs the letter after the break to match the case of the letter before the hyphen
    (lower-lower or UPPER-UPPER) in the same script."""
    if not after or not before or not after.isalpha() or not before.isalpha():
        return False
    # lower/lower or upper/upper; a titlecase letter is neither, so
    # it matches nothing (docs/design.md, hyphens at a line end); a caseless letter matches a caseless one
    return char_case(after) == char_case(before) != "title" and letter_script(after) == letter_script(before)


def char_case(ch: str) -> str:
    """`upper`, `title` (a titlecase letter that is not uppercase), `lower` or `none` (caseless)."""
    if ch.isupper():
        return "upper"
    if ch.istitle():
        return "title"
    return "lower" if ch.islower() else "none"


def word_base(text: str) -> str:
    """The last letter of a word, skipping combining marks (a vowel sign ends a Bengali word)."""
    j = len(text) - 1
    while j > 0 and is_mark(text[j]):
        j -= 1
    return text[j : j + 1]


def join_wraps(doc: Document, spec: bool = False) -> None:
    """A hyphen ending one line of a block and a lowercase letter beginning the next (across a <br> or a
    paragraph-internal line) is a `Wrap`, the line break part of it."""
    t = doc.tokens
    out: list[Token] = []
    # the Break between two lines of one block has the same block index on both sides
    pos = [0] * (len(t) + 1)
    k = 0
    while k < len(t):
        tok = t[k]
        if (
            tok.cls == SYM
            and tok.text in WRAP_HYPHENS
            and k + 2 < len(t)
            and t[k + 1].cls == BREAK
            and t[k + 2].cls == WORD
            and t[k + 2].block == tok.block
            and (
                t[k + 2].text[:1].islower()
                if not spec
                else wrap_case_ok(t[k + 2].text[:1], word_base(out[-1].text) if out else "")
            )
            and out
            and out[-1].cls == WORD
            and out[-1].end == tok.start
        ):
            pos[k] = len(out)
            pos[k + 1] = len(out) + 1
            out.append(
                tok.replace(
                    cls=WRAP,
                    text=tok.text + "\n",
                    canon=tok.text + "\n",
                    end=tok.end + 1,
                    marks=tok.marks + (frozenset(),),
                )
            )
            k += 2
            continue
        pos[k] = len(out)
        out.append(tok)
        k += 1
    pos[len(t)] = len(out)
    if len(out) != len(t):
        # recompute offsets and text, then block and structure bounds
        doc.tokens = _renumber(out)
        _rebound(doc, pos)


def _renumber(tokens: list[Token]) -> list[Token]:
    out, off = [], 0
    for tok in tokens:
        out.append(dataclasses.replace(tok, start=off, end=off + len(tok.text)))
        off += len(tok.text)
    return out


def _rebound(doc: Document, pos: list[int] | None = None) -> None:
    blocks, k = [], 0
    for idx, b in enumerate(doc.blocks):
        first = k
        while k < len(doc.tokens) and doc.tokens[k].block == idx:
            k += 1
        blocks.append(dataclasses.replace(b, first=first, last=k))
    doc.blocks = blocks
    if pos is not None:
        doc.headings = [dataclasses.replace(h, first=pos[h.first], last=pos[h.last]) for h in doc.headings]
        doc.lists = [dataclasses.replace(lst, first=pos[lst.first], last=pos[lst.last]) for lst in doc.lists]
        doc.list_items = [
            dataclasses.replace(it, first=pos[it.first], last=pos[it.last]) for it in doc.list_items
        ]
        doc.tables = [
            dataclasses.replace(
                tb,
                cells=tuple(dataclasses.replace(c, first=pos[c.first], last=pos[c.last]) for c in tb.cells),
            )
            for tb in doc.tables
        ]


def math_source(el) -> str:
    """The TeX of a <math> element: its TeX annotation, else its text content."""
    for a in el.iter("annotation"):
        if "tex" in a.attrib.get("encoding", "").lower() and a.text:
            return a.text.strip()
    if any(kid.tag in _MATHML_SCRIPTS for kid in el.iter()):
        # a <math> with MathML children reads as that MathML: `<msup>` is `x^{2}`
        return mathml_tex(el).strip()
    return "".join(el.itertext()).strip()


_MATHML_SCRIPTS = ("msup", "msub", "msubsup", "msqrt", "mroot", "mfrac", "mover")
_MATHML_BARS = (
    f"¯{OVERLINE_BARS[0]}\u0305{OVERLINE_BARS[1]}\u0304"  # (the order a contiguous accent is read in)
)
_MATHML_HATS = "^\u02c6\u0302"


def mathml_tex(el) -> str:
    """The TeX of MathML script, root, fraction and accent elements (`msup`, `msub`, `msubsup`, `msqrt`,
    `mroot`,
    `mfrac`, `mover` over a bar or hat) and what they hold; any other element is its text."""
    kids = [mathml_tex(k) for k in el]
    own = (el.text or "") + "".join(k + (c.tail or "") for k, c in zip(kids, el, strict=True))
    tag = el.tag
    if tag == "msup" and len(kids) == 2:
        return f"{kids[0]}^{{{kids[1]}}}"
    if tag == "msub" and len(kids) == 2:
        return f"{kids[0]}_{{{kids[1]}}}"
    if tag == "msubsup" and len(kids) == 3:
        return f"{kids[0]}_{{{kids[1]}}}^{{{kids[2]}}}"
    if tag == "msqrt":
        return f"\\sqrt{{{own}}}"
    if tag == "mroot" and len(kids) == 2:
        return f"\\sqrt[{kids[1]}]{{{kids[0]}}}"
    if tag == "mfrac" and len(kids) == 2:
        return f"\\frac{{{kids[0]}}}{{{kids[1]}}}"
    if tag == "mover" and len(kids) == 2 and el[1].tag == "mo":
        accent = kids[1].strip()
        if accent and accent in _MATHML_BARS:
            return f"\\bar{{{kids[0]}}}"
        if accent and accent in _MATHML_HATS:
            return f"\\hat{{{kids[0]}}}"
    return own


# Sentinel for a joined hyphen in verbatim anchors.
ANCHOR_WRAP = "\x00"
# A hyphen after a letter in a folded anchor (refused by the verbatim loader).
WRAPS = re.compile(r"[^\W\d_]-")
LINE_END_HYPHEN = re.compile(rf"([^\W\d_])([{re.escape(WRAP_HYPHENS)}])[ \t]*\n[ \t]*")
HYPHEN_NEWLINE = re.compile(rf"(?<=[^\W\d_])[{re.escape(WRAP_HYPHENS)}][ \t\r\f]*\n[ \t\r\n\f]*(?=[^\W\d_])")
_NEWLINE = re.compile(r"[\r\n]+")


def wrapped_cell_html(html: str) -> str:
    """The cell's markup with each hyphen that ends a source line kept as a hyphen and a newline (`Me-\\net`),
    and every other raw newline a space; "" when the cell has no such hyphen."""
    if not HYPHEN_NEWLINE.search(html):
        return ""
    keep = "\ue000"
    html = HYPHEN_NEWLINE.sub(lambda m: m[0][0] + keep, html)
    return _NEWLINE.sub(" ", html).replace(keep, "\n")


def spaced_across_wrap(gold: list, window: list) -> bool:
    """Whether an anchor reads a space where the page breaks a word at a line end: the halves of a wrapped
    word are one word (`selfaware`), so a gold with a space at the very place of the wrap (`self aware`) is no
    copy."""

    def letters(tokens: list) -> int:
        return sum(len(t.canon) for t in tokens if t.cls in (WORD, QTY))

    places = {letters(window[:x]) for x, t in enumerate(window) if t.cls == WRAP}
    if not places:
        return False
    seen = 0
    for t in gold:
        if t.cls == SPACE and seen in places:
            return True
        seen += letters([t])
    return False


def line_wraps(prev: str, text: str) -> bool:
    """Whether the reader joins `prev`, a `<br>`, then `text` as a word wrapped at the break (a `Wrap`
    token, or a soft hyphen dropped before `<br>`): the next line opens with a lowercase letter."""
    from . import read

    if not (len(prev) > 1 and not prev[-1].isalnum() and prev[-2].isalpha() and text[:1].islower()):
        return False
    if prev[-1] == "\u00ad":
        return True
    last, first = prev.split()[-1], text.split()[0]
    return any(
        t.cls == WRAP
        for t in read(
            f"<p>{_html.escape(last, quote=False)}<br>{_html.escape(first, quote=False)}</p>"
        ).tokens
    )


def unwrapped(lines: list[tuple[str | None, str, str]]) -> list[tuple[str | None, str, str]]:
    """A line that ends in a wrap the chain reads (`line_wraps`), and the lowercase word that opens the next
    line of the same item, are one word wrapped at the break, read as `present` reads it."""
    out: list[tuple[str | None, str, str]] = []
    for kind, text, h in lines:
        prev = out[-1][1] if out else ""
        if kind is None and line_wraps(prev, text):
            pk, pt, ph = out[-1]
            out[-1] = (pk, pt + " " + text, ph + "<br>" + h)  # the page's own break, read by the chain
        else:
            out.append((kind, text, h))
    return out
