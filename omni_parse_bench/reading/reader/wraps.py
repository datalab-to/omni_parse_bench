"""The reader's wrap and rebound passes: when a hyphen at a line end joins its two words, and the
renumbering after a join.
"""

import dataclasses

from ..classes import (
    WRAP_HYPHENS,
    letter_script,
)
from ..classes import is_mark
from .records import BREAK, Document, SYM, WORD, WRAP
from omni_parse_bench.reading import ucd


_NEXT_TWO = 2


def wrap_case_ok(after: str, before: str) -> bool:
    """a Wrap needs the letter after the break to match the case of the letter before the hyphen
    (lower-lower or UPPER-UPPER) in the same script."""
    if not after or not before or not ucd.isalpha(after) or not ucd.isalpha(before):
        return False
    # lower/lower or upper/upper; a titlecase letter is neither, so
    # it matches nothing (hyphens at a line end); a caseless letter matches a caseless one
    same_case = _char_case(after) == _char_case(before) != "title"
    return same_case and letter_script(after) == letter_script(before)


def _char_case(ch: str) -> str:
    """`upper`, `title` (a titlecase letter that is not uppercase), `lower` or `none` (caseless)."""
    if ucd.isupper(ch):
        return "upper"
    if ucd.istitle(ch):
        return "title"
    return "lower" if ucd.islower(ch) else "none"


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
    out: list = []
    # the Break between two lines of one block has the same block index on both sides
    pos = [0] * (len(t) + 1)
    k = 0
    while k < len(t):
        tok = t[k]
        if (
            tok.cls == SYM
            and tok.text in WRAP_HYPHENS
            and k + _NEXT_TWO < len(t)
            and t[k + 1].cls == BREAK
            and t[k + _NEXT_TWO].cls == WORD
            and t[k + _NEXT_TWO].block == tok.block
            and (
                ucd.islower(t[k + _NEXT_TWO].text[:1])
                if not spec
                else wrap_case_ok(t[k + _NEXT_TWO].text[:1], word_base(out[-1].text) if out else "")
            )
            and out
            and out[-1].cls == WORD
            and out[-1].end == tok.start
        ):
            pos[k] = len(out)
            pos[k + 1] = len(out) + 1
            tok.cls = WRAP
            tok.text = tok.text + "\n"
            tok.canon = tok.canon + "\n"
            tok.end = tok.end + 1
            tok.marks = tok.marks + (frozenset(),)
            out.append(tok)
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


def _renumber(tokens: list) -> list:
    off = 0
    for tok in tokens:
        tok.start = off
        tok.end = off + len(tok.text)
        off += len(tok.text)
    return tokens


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
