"""The reader's builder: takes the pieces of a page in reading order and emits its blocks, lines and
tokens with their offsets in the text and in the markup.
"""

from __future__ import annotations

import bisect
import re
import unicodedata

from ... import work
from ...math import mathread
from .records import BREAK, CODE_TEXT, MARK, Block, Document, MATH, QTY, SPACE, SYM, Token
from .charscripts import _is_digit
from .qtyscan import SOFT_BREAK, SUP_CLOSE, SUP_OPEN, _UNIT_CHARACTERS
from .wraps import _join_wraps  # noqa: F401
from .combs import join_combs
from ..normalize import fold_numerals_mapped, has_numeral
from .linescan import GLUED_MARKS, _tokenize_line  # noqa: F401
from .foldmap import _fold_records  # noqa: F401


# an em or en dash, and the fullwidth CJK punctuation: a space beside them is typographic
_TYPOGRAPHIC_SPACING = frozenset(
    "\u2013\u2014\uff0c\u3002\uff1b\uff1a\uff01\uff1f\u3001\uff08\uff09\uff3b\uff3d\uff5b\uff5d\u3010\u3011\u300c\u300d\u300e\u300f\u3008\u3009\u300a\u300b"
)


class _Tag:
    """A marker in the markup of a segment that no page can write: markup names are strings, a tag is not."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<{self.name}>"


_SOFT = _Tag("soft break")  # a segment that is the source line break inside a text node


_MATH_SEG = _Tag("math span")  # a segment that stands for one math span


# the one character a math span takes in the scan: no role of its own, the tag says what it is
_MATH_FILL = "\ufdd3"


# a segment that is a math span read as the text view reads it 
_MATH_FOLD = _Tag("folded math span")


# a segment written in a `<pre>` block: text in code (this or a `<code>`) holds no footnote marker
_CODE_TEXT = CODE_TEXT


_TAGS_NOT_MARKUP = frozenset({_SOFT, _MATH_SEG, _MATH_FOLD, _CODE_TEXT})


_SCAN_CHARACTERS = (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)


def _unassigned(taken, count: int) -> list[str]:
    """`count` unassigned code points (Unicode category Cn, as a stray noncharacter is) that `taken` does not
    hold and the scan alphabet does not use: stand-ins for the literal characters of the scan alphabet a line
    holds, so that none of them is ever taken for a sentinel."""
    seen = set(taken) | set(_SCAN_CHARACTERS)
    out: list[str] = []
    for cp in range(0x378, 0x110000):
        ch = chr(cp)
        if ch not in seen and unicodedata.category(ch) == "Cn":
            out.append(ch)
            if len(out) == count:
                break
    return out


_SUB_GLYPHS = frozenset("\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089")
_SUP_DIGITS = str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
_CHARGE = re.compile(r"([0-9]{1,2})([+\-\u2212])")
_SUB_DIGITS = str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089")


_DECIMAL_END = re.compile(r"\d[.,]\d+$")
_ORDINAL_SUFFIXES = frozenset({"st", "nd", "rd", "th", "e", "er", "\u00e8me", "\u00ba", "\u00aa"})


def _scan_text(segments: list, rules: frozenset[str]) -> tuple[str, list[frozenset[str]], dict[int, str]]:
    """The scan phase of `_tokenize`: the line's segments as one string `u` for the scanner (the script and
    soft-break sentinels in place), `mk` the markup of each of its characters, and `back` the map that gives a
    literal sentinel character back its own in each token."""
    u_parts: list[str] = []
    mk: list[frozenset[str]] = []
    in_sup = False
    run_form = ""
    # the scan alphabet (the sentinels of `u`) is never the text's own: a literal one stands in as an
    # unassigned code point the line does not hold, and takes its own character back in each token
    held = "".join(t for t, m in segments if _SOFT not in m and _MATH_SEG not in m)
    literal = [c for c in _SCAN_CHARACTERS if c in held]
    into = dict(zip(map(ord, literal), _unassigned(held, len(literal)), strict=True)) if literal else {}
    back = {ord(v): chr(k) for k, v in into.items()}
    for text, markup in segments:
        if (
            "sup" in markup and not in_sup and text in _ORDINAL_SUFFIXES
            and u_parts and u_parts[-1][-1:].isdigit()
            # the French `e` ordinal follows a whole number; after a decimal it is a footnote letter
            and not (text == "e" and _DECIMAL_END.search("".join(u_parts)[-24:]))
        ):
            markup = markup - {"sup"}  # a raised ordinal suffix after digits is the plain ordinal
        # a lowered non-digit run is its own token, as a raised one is, so the blank beside
        # it can be free
        sup = (
            "sup" in markup
            or (
                "sub" in markup and "space_charged" in rules and "quantity_spec" in rules
                and not any(_is_digit(ch) for ch in text)
            )
        )
        form = "sup" if "sup" in markup else "sub"
        if sup and in_sup and form != run_form and "space_charged" in rules and "quantity_spec" in rules:
            # a form boundary is a token boundary: raised to lowered (or back) is a form
            # change, the runs stay two tokens
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
            in_sup = False
        if sup and not in_sup:
            u_parts.append(SUP_OPEN)
            mk.append(markup - _TAGS_NOT_MARKUP)
        if not sup and in_sup:
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
        in_sup = sup
        run_form = form
        if _SOFT in markup:
            u_parts.append(SOFT_BREAK)
            mk.append((markup - _TAGS_NOT_MARKUP) | {_SOFT})
            continue
        if _MATH_SEG not in markup:
            text = text.translate(into)
        u_parts.append(text)
        mk.extend([markup - {_SOFT}] * len(text))
    if in_sup:
        u_parts.append(SUP_CLOSE)
        mk.append(segments[-1][1])
    u = "".join(u_parts)
    return u, mk, back


class _Builder:
    """Collects the text of the page as lines of (text, markup) segments, a block at a time."""

    def __init__(self, rules: frozenset[str], output: bool) -> None:
        self.rules, self.output = rules, output
        self.doc = Document()
        self._parts: list[str] = []  # pieces of Document.text
        self._offset = 0
        self._block_kind, self._block_cell = "text", None
        self._open: list | None = None  # current block: [kind, cell, lines]; a line is a list of segments
        self._line = 0
        self._last_block: int | None = None

    # -- building lines
    def begin(self, kind: str, cell) -> None:
        self.flush()
        self._block_kind, self._block_cell = kind, cell

    def text(self, s: str, markup: frozenset[str], pre: bool = False) -> None:
        if "quantity_spec" in self.rules:
            # controls are deleted
            s = "".join(c for c in s if c in "\t\n\r" or unicodedata.category(c) != "Cc")
            if "\\" in s and ("\\$" in s or "\\%" in s):
                s = mathread.escaped_plain(s)
            s = s.translate(_UNIT_CHARACTERS).replace("\\%", "%")  # `\%` and `\$` read plain
            if "comb_runs" in self.rules:
                # one box per character: the characters joined
                if has_numeral(s, forms=True):
                    # an enclosed numeral is a box of its number (`8 A ②` is `8 A 2`): the comb is read on
                    # the folded text, and kept only when it joins something
                    folded = fold_numerals_mapped(s, signs=False, forms=True)[0]
                    if (joined := join_combs(folded, "spaced_separators" not in self.rules)) != folded:
                        s = joined
                    else:
                        s = join_combs(s, "spaced_separators" not in self.rules)
                else:
                    s = join_combs(s, "spaced_separators" not in self.rules)
            if "sub" in markup:
                # the digits of a `<sub>` are subscript digits, protected indices
                s = s.translate(_SUB_DIGITS)
                if s and all(ch in _SUB_GLYPHS for ch in s) and self._lowered_count_base():
                    markup = markup - {"sub"}  # a lowered count is the glyph run of a gold (`H<sub>2</sub>O`)
            elif "sup" in markup and (charge := _CHARGE.fullmatch(s)) and self._charge_base():
                # a raised charge (digits, then a sign) after an element symbol, a closing bracket or a
                # lowered count is the glyph form (`SO<sub>4</sub><sup>2-</sup>` is `SO₄²⁻`)
                s = charge[1].translate(_SUP_DIGITS) + ("\u207a" if charge[2] == "+" else "\u207b")
                markup = markup - {"sup"}
        if not s:
            return
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]]]
        lines = self._open[2]
        if pre:
            parts = s.replace("\r\n", "\n").split("\n")
            for k, piece in enumerate(parts):
                if k:
                    lines.append([])
                if piece:
                    lines[-1].append((piece, markup))
            return
        for k, piece in enumerate(re.split(r"([ \t\n\f\r]*\n[ \t\n\f\r]*)", s)):
            if k % 2:  # a run of white space holding a line break
                self._space(lines, markup, soft=True)
                continue
            for j, sub in enumerate(re.split(r"([ \t\f\r]+)", piece)):
                if j % 2:
                    self._space(lines, markup)
                elif sub:
                    lines[-1].append((sub, markup))

    def _lowered_count_base(self) -> bool:
        """Whether a lowered run starting here stands on text of the line that is no lowered run itself and no
        blank (`H<sub>2</sub>O`): a run alone on its line, or nested in another, keeps its markup."""
        seg = self._open[2][-1] if self._open is not None and self._open[2] else None
        return bool(seg) and "sub" not in seg[-1][1] and not seg[-1][0][-1:].isspace()

    def _charge_base(self) -> bool:
        """Whether the text so far on this line ends on what a raised charge stands on: a letter, a closing
        bracket or a lowered digit."""
        seg = self._open[2][-1] if self._open is not None and self._open[2] else None
        last = seg[-1][0][-1:] if seg else ""
        return bool(last) and (last.isalpha() or last in ")]" or last in _SUB_GLYPHS)

    @staticmethod
    def _space(lines, markup, soft: bool = False) -> None:
        seg = lines[-1]
        if seg and seg[-1][0] == " ":
            if soft and _SOFT not in seg[-1][1]:
                seg[-1] = (" ", seg[-1][1] | {_SOFT})
            return
        if not seg:
            return  # no leading space on a line
        seg.append((" ", markup | {_SOFT} if soft else markup))

    def line_break(self) -> None:
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]]]
        self._open[2].append([])

    def flush(self) -> None:
        if self._open is None:
            return
        kind, cell, lines = self._open
        self._open = None
        first = len(self.doc.tokens)
        index = len(self.doc.blocks)
        emitted = False
        for line in lines:
            while line and line[-1][0] == " ":
                line.pop()
            if line and line[-1][0][-1:] in (" ", "\t", "\f"):
                line[-1] = (line[-1][0].rstrip(" \t\f"), line[-1][1])
            while line and not line[0][0].strip(" \t\f"):
                line.pop(0)
            if line and line[0][0][:1] in (" ", "\t", "\f"):
                line[0] = (line[0][0].lstrip(" \t\f"), line[0][1])
            if not line:
                continue
            if emitted:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), cell)
            elif self._last_block is not None:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None)
            self._tokenize(line, index, cell)
            self._line += 1
            emitted = True
        if emitted:
            self.doc.blocks.append(Block(kind, cell, first, len(self.doc.tokens)))
            self._last_block = index

    def _add(self, cls, text, canon, block, line, markup, cell, script="", math=False, soft=False) -> None:
        start = self._offset
        self._offset += len(text)
        self._parts.append(text)
        self.doc.tokens.append(
            Token(
                cls,
                text,
                canon,
                block,
                line,
                start,
                self._offset,
                markup,
                cell,
                script,
                math=math,
                soft=soft,
            )
        )

    def math(self, tex: str, display: bool, markup: frozenset[str]) -> None:
        """A math span is a block of its own, holding one `Math` token that carries its source."""
        self.flush()
        cell, index, first = self._block_cell, len(self.doc.blocks), len(self.doc.tokens)
        if self._last_block is not None:
            self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None)
        read = tex
        if "quantity_spec" in self.rules:
            read = mathread.reading(f"${tex}$", "space_charged" in self.rules)
        shown = markup | ({"display"} if display else frozenset())
        self._add(MATH, tex, read, index, self._line, shown, cell)
        self._line += 1
        self.doc.blocks.append(Block("math", cell, first, len(self.doc.tokens)))
        self._last_block = index

    def _tokenize(self, segments, block, cell) -> None:
        segments, escaped = mathread.unescape(segments, self.rules)
        baseline = "quantity_spec" in self.rules and all(
            "sub" in m or "sup" in m for t, m in segments if t.strip()
        )
        segments, maths = mathread.project_math(segments, escaped, self.rules, self.output, baseline)
        u, mk, back = _scan_text(segments, self.rules)
        self._emit_line(u, mk, back, maths, block, cell)

    def _emit_line(
        self, u: str, mk: list[frozenset[str]], back: dict[int, str], maths: list[str], block: int, cell
    ) -> None:
        """The emit phase of `_tokenize`: scans `u`, folds the records, and adds one token per record with
        the markup common to its span, the math sources `maths` going to the math fill in order."""
        line = self._line

        # the markup of `u` as runs, so the markup common to a span costs one step per run, not per character
        run_at: list[int] = []
        run_mk: list[frozenset[str]] = []
        for x, m in enumerate(mk):
            if not run_mk or m != run_mk[-1]:
                run_at.append(x)
                run_mk.append(m)

        def emit(cls, text, canon, lo, hi, script) -> None:
            if hi > lo:
                seen = run_mk[bisect.bisect_right(run_at, lo) - 1 : bisect.bisect_left(run_at, hi)]
                work.add("emit_runs", len(seen))
                ms = set(seen)
            else:
                ms = {frozenset()}
            both = frozenset.intersection(*ms) - _TAGS_NOT_MARKUP
            if maths and text == _MATH_FILL and any(_MATH_SEG in m for m in ms):
                tex = maths.pop(0)
                self._add(
                    MATH,
                    tex,
                    mathread.reading(tex, "space_charged" in self.rules),
                    block,
                    line,
                    both,
                    cell,
                    script,
                )
                return
            if back:
                text, canon = text.translate(back), canon.translate(back)
            if (
                "quantity_spec" in self.rules and 0 <= lo < hi <= len(u)
                and (
                    (cls == SYM and hi == lo + 1 and u[lo] in _TYPOGRAPHIC_SPACING)
                    or (cls == QTY and "\uff0c" in u[lo:hi])
                )
            ):
                # S2 and the fullwidth marks: the fold makes an em dash a `-`; the spacing stays
                # typographic (chain: free from Cased on)
                both = both | {"typo_dash"}
            if (
                cls == MARK and 0 <= lo < hi <= len(u) and SUP_OPEN not in u[lo:hi] and "sup" not in both
                and all(ch in GLUED_MARKS for ch in text)
            ):
                # a footnote symbol the page prints on the line (`x*`, not `x<sup>*</sup>`): the text view
                # writes it glued, as the gold does (chain: `_marks_as_text`)
                both = both | {"inline_mark"}
            folded = hi == lo + 1 and u[lo] != "-" and "typo_dash" not in both
            if cls == SYM and text == "-" and folded:
                # only the ASCII `-` is an operator; this one was folded (U+2013/14: typo_dash)
                both = both | {"folded_dash"}
            self._add(
                cls,
                text,
                canon,
                block,
                line,
                both,
                cell,
                script,
                math=any(_MATH_FOLD in m for m in ms),
                soft=cls == SPACE and any(_SOFT in m for m in ms),
            )

        recs: list[tuple] = []
        # in a table cell no `- ` is a list marker
        rules = self.rules | {"in_cell"} if cell is not None else self.rules
        _tokenize_line(u, mk, lambda *r: recs.append(r), output=self.output, rules=rules)
        if "text_fold" in self.rules:
            recs = _fold_records(u, recs, rules, frozenset(x for x, m in enumerate(mk) if _MATH_SEG in m))
        for r in recs:
            emit(*r)

    def finish(self) -> Document:
        self.flush()
        # a wrapped word across a <br>: "-" ending a line, a lowercase Word beginning the next
        if self.output:
            _join_wraps(self.doc, "quantity_spec" in self.rules)
        self.doc.text = "".join(self._parts)
        return self.doc
