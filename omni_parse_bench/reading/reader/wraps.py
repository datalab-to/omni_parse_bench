"""The reader's wrap and rebound passes: when a hyphen at a line end joins its two words, the
renumbering after a join, and the source of a math element.
"""

from __future__ import annotations

import unicodedata

from .records import BREAK, Block, Document, SYM, Token, WORD, WRAP
from .charscripts import _WRAP_HYPHEN, _letter_script


def _wrap_case_ok(after: str, before: str) -> bool:
    """ a Wrap needs the letter after the break to match the case of the letter before the hyphen
    (lower-lower or UPPER-UPPER) in the same script."""
    if not after or not before or not after.isalpha() or not before.isalpha():
        return False
    # lower/lower or upper/upper; a titlecase letter is neither, so
    # it matches nothing (docs/design.md, hyphens at a line end); a caseless letter matches a caseless one
    return _case(after) == _case(before) != "title" and _letter_script(after) == _letter_script(before)


def _case(ch: str) -> str:
    """`upper`, `title` (a titlecase letter that is not uppercase), `lower` or `none` (caseless)."""
    if ch.isupper():
        return "upper"
    if ch.istitle():
        return "title"
    return "lower" if ch.islower() else "none"


def _word_base(text: str) -> str:
    """The last letter of a word, skipping combining marks (a vowel sign ends a Bengali word)."""
    j = len(text) - 1
    while j > 0 and unicodedata.category(text[j]).startswith("M"):
        j -= 1
    return text[j : j + 1]


def _join_wraps(doc: Document, spec: bool = False) -> None:
    """A hyphen ending one line of a block and a lowercase letter beginning the next (across a <br> or a
    paragraph-internal line) is a `Wrap`, the line break part of it."""
    t = doc.tokens
    out: list[Token] = []
    # the Break between two lines of one block has the same block index on both sides
    k = 0
    while k < len(t):
        tok = t[k]
        if (
            tok.cls == SYM
            and tok.text in _WRAP_HYPHEN
            and k + 2 < len(t)
            and t[k + 1].cls == BREAK
            and t[k + 2].cls == WORD
            and t[k + 2].block == tok.block
            and (
                t[k + 2].text[:1].islower() if not spec
                else _wrap_case_ok(t[k + 2].text[:1], _word_base(out[-1].text) if out else "")
            )
            and out
            and out[-1].cls == WORD
            and out[-1].end == tok.start
        ):
            out.append(
                Token(
                    WRAP,
                    tok.text + "\n",
                    tok.text + "\n",
                    tok.block,
                    tok.line,
                    tok.start,
                    tok.end + 1,
                    tok.markup,
                    tok.cell,
                )
            )
            k += 2
            continue
        out.append(tok)
        k += 1
    if len(out) != len(t):
        # recompute offsets and text, then block bounds
        doc.tokens = _renumber(out)
        _rebound(doc)


def _renumber(tokens: list[Token]) -> list[Token]:
    out, off = [], 0
    for tok in tokens:
        out.append(
            Token(
                tok.cls,
                tok.text,
                tok.canon,
                tok.block,
                tok.line,
                off,
                off + len(tok.text),
                tok.markup,
                tok.cell,
                tok.script,
            )
        )
        off += len(tok.text)
    return out


def _rebound(doc: Document) -> None:
    blocks, k = [], 0
    for idx, b in enumerate(doc.blocks):
        first = k
        while k < len(doc.tokens) and doc.tokens[k].block == idx:
            k += 1
        blocks.append(Block(b.kind, b.cell, first, k))
    doc.blocks = blocks


def _math_source(el) -> str:
    """The TeX of a <math> element: its TeX annotation, else its text content."""
    for a in el.iter("annotation"):
        if "tex" in a.attrib.get("encoding", "").lower() and a.text:
            return a.text.strip()
    if any(kid.tag in _MATHML_SCRIPTS for kid in el.iter()):
        # a <math> with MathML children reads as that MathML: `<msup>` is `x^{2}`
        return _mathml_tex(el).strip()
    return "".join(el.itertext()).strip()


_MATHML_SCRIPTS = ("msup", "msub", "msubsup", "msqrt", "mroot", "mfrac", "mover")
_MATHML_BARS = "¯‾\u0305\u02c9\u0304"
_MATHML_HATS = "^\u02c6\u0302"


def _mathml_tex(el) -> str:
    """The TeX of MathML script, root, fraction and accent elements (`msup`, `msub`, `msubsup`, `msqrt`,
    `mroot`,
    `mfrac`, `mover` over a bar or hat) and what they hold; any other element is its text."""
    kids = [_mathml_tex(k) for k in el]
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
