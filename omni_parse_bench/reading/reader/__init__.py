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

This is the Id reading: the Text fold (compatibility forms, typography) is a later stage between the
quantity scan and word tokenization, so a Word here is not yet a Text token.

Tokens (classes below) are fixed for an output: no later step splits or joins one. Text is cut into grapheme
clusters (UAX #29, at the Unicode version of the pinned `regex`), and each cluster takes its script's class:
spaced scripts make a `Word` of a run; Han, kana, Hangul and the phrase-spaced scripts make one `Word` per
cluster. A quantity (`Qty`) is read once, on the raw characters, before any fold.

The reader's rules are named (`RULES`); it reads all of them, unless it is given `rules`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable


from ... import work
from ..views import MalformedOutput
from .records import (  # noqa: F401
    BREAK,
    Block,
    CLASSES,
    CONTENT,
    Document,
    MARK,
    MATH,
    QTY,
    RULES,
    SPACE,
    SYM,
    Token,
    WORD,
    WRAP,
    _rules,
)
from .charscripts import (  # noqa: F401
    CHARACTER,
    HANGUL,
    PHRASE,
    SPACED,
    _CLUSTER,
    _WRAP_HYPHEN,
    _character,
    _code_cluster,
    _digit_zero,
    _glues,
    _glues_or_underscore,
    _is_digit,
    _is_letter,
    _is_mark,
    _last_base,
    _letter_script,
    _spaced_letter,
    script_class,
)
from .qtyscan import (  # noqa: F401
    QTY_SUFFIX,
    SOFT_BREAK,
    SUP_CLOSE,
    SUP_OPEN,
    _CJK_MAGNITUDES_SPACED,
    _DATE,
    _DECIMAL_POINTS,
    _FOOTNOTE_ANY,
    _FOOTNOTE_BRACKET,
    _LEAD_DOTS,
    _MINUS,
    _RAISED_DOTS,
    _SIGNS,
    _SIGN_BEFORE,
    _SPACE_BEFORE_UNIT,
    _SUP_DIGITS,
    _SUP_GLYPH_CHARS,
    _SUP_MARK,
    _SUP_MINUS,
    _UNIT_CHARACTERS,
    _blank,
    _date_fields,
    _digit_after_code,
    _ends_leader_run,
    _number_before_operator,
    _operand_start,
    _qty_end,
    _spaced_sign,
    _spec_sign_ok,
    _spec_spaced_end,
    _unit_exponent_dash,
    qty_canon,
)
from .wraps import _join_wraps, _math_source, _wrap_case_ok  # noqa: F401
from .linescan import _tokenize_line  # noqa: F401
from .foldmap import _fold_records  # noqa: F401
from .builder import _Builder  # noqa: F401
from .htmltree import _prepare_tree, _traverse, has_cdata, visible_html  # noqa: F401

# ------------------------------------------------------------------------------------------ token classes


# ------------------------------------------------------------------------------------------------- scripts


# ---------------------------------------------------------------------------------------------- quantities


# ----------------------------------------------------------------------------------------------- tokenizer


# ------------------------------------------------------------------------------------- building a document


# ------------------------------------------------------------------------------------------- the HTML walk


def read(h: str, *, rules: Iterable[str] | None = None, output: bool = True) -> Document:
    """The document D of an output's HTML. Raises `MalformedOutput` when `h` is not a string. `rules`
    names the reader's rules in force (default: all of `RULES`)."""
    if not isinstance(h, str):
        raise MalformedOutput(f"html must be a string, not {type(h).__name__}: {h!r:.80}")
    rules = _rules(rules)
    before = work.snapshot()
    h, root, maths, hidden, bare = _prepare_tree(h, rules)
    b = _Builder(rules, output)
    _traverse(root, hidden, b, rules, maths, bare)
    doc = b.finish()
    work.check_read(len(h), before)
    return doc


# ---------------------------------------------------------------------------------------------- gold text


def tokenize(s: str, *, output: bool = False, rules: Iterable[str] | None = None) -> list[Token]:
    """The tokens of a plain string (a test's gold, or text that carries no markup): lines split at "\\n" and
    U+2029, `Break` between them, the same classes as `read`. A gold string has no `Wrap`."""
    rules = _rules(rules)
    b = _Builder(rules, output)
    for k, piece in enumerate(re.split("[\n ]", s)):
        if k:
            b.line_break()
        b.text(piece, frozenset(), pre=True)
    b.flush()
    toks = b.finish().tokens
    return [
        t if t.block < 0
        else Token(
            t.cls,
            t.text,
            t.canon,
            -1,
            -1,
            t.start,
            t.end,
            t.markup,
            None,
            t.script,
            math=t.math,
            soft=t.soft,
        )
        for t in toks
    ]


# --------------------------------------------------------------------------------- hiding, for the scorer


