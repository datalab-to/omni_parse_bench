"""The reader's builder: takes the pieces of a page in reading order and emits its blocks, lines and
tokens with their offsets in the text and in the markup.
"""

import bisect
import re
import unicodedata

from ... import work
from ...math import mathread
from .records import BREAK, CODE_TEXT, MARK, Block, Document, MATH, QTY, SPACE, SYM, Token
from .charscripts import is_digit
from .qtyscan import UNIT_CHARACTERS, is_short_letter_run
from .wraps import join_wraps
from .combs import join_combs
from .carets import raise_carets
from ..fold import fold_numerals_mapped, has_numeral
from .tags import (
    MATH_FILL,
    MATH_FOLD_TAG,
    MATH_SEG_TAG,
    SCAN_CHARACTERS,
    SOFT_BREAK,
    SOFT_TAG,
    SUP_CLOSE,
    SUP_OPEN,
    unassigned,
)
from . import markalign, markmap, texmarks
from .linescan import GLUED_MARKS, tokenize_line
from .foldmap import fold_records
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    CJK_SEPARATORS,
    GROUP_MARKS,
    PLUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    SPLITTING_INVISIBLES,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
)


_SPLITTING_INVISIBLE = re.compile(f"[{SPLITTING_INVISIBLES}]")
# exact Unicode category `Cc` excluding `\t` (0x09), `\n` (0x0a), `\r` (0x0d)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def _runs_of_marks(text: str, marks: list, kept: list) -> list:
    """The kept characters of `text` as (text, markup) runs: the characters in a row with one markup.
    A run is joined once, not grown a character at a time (a page of one comb line is one long run)."""
    out: list = []
    run: list = []
    for x in kept:
        if out and out[-1][1] == marks[x]:
            run.append(text[x])
        else:
            if run:
                out[-1] = ("".join(run), out[-1][1])
            out.append((text[x], marks[x]))
            run = [text[x]]
    if run:
        out[-1] = ("".join(run), out[-1][1])
    return out


_TAGS_NOT_MARKUP = frozenset({SOFT_TAG, MATH_SEG_TAG, MATH_FOLD_TAG, CODE_TEXT})
_OWN_MEANING = frozenset(
    {"sup", "sub", MATH_SEG_TAG}
)  # markup that has a meaning of its own: no comb crosses it


_SUB_GLYPHS = frozenset(SUBSCRIPT_DIGITS)
_SUB_DIGITS = str.maketrans("0123456789", SUBSCRIPT_DIGITS)
_DECIMAL_END = re.compile(rf"\d[{re.escape(GROUP_MARKS)}]\d+$")


def _raised_charge(s: str) -> str | None:
    """A raised ionic charge: 1-2 decimal digits of any script followed by a plus or minus sign
    (`2-`, `3−`, `2+`), written as superscript glyphs (no ASCII-only regex)."""
    if not (2 <= len(s) <= 3) or s[-1] not in ARITHMETIC_SIGNS:
        return None
    digits = s[:-1]
    if not all(is_digit(ch) for ch in digits):
        return None
    sup_digits = "".join(SUPERSCRIPT_DIGITS[unicodedata.digit(ch)] for ch in digits)
    sup_sign = SIGN_SCRIPT_FORMS["+"][0] if s[-1] in PLUS_SIGNS else SIGN_SCRIPT_FORMS["-"][0]
    return sup_digits + sup_sign


def _scan_text(
    segments: list, rules: frozenset[str], fmt_segs: list | None = None
) -> tuple[str, list[frozenset[str]], dict[int, str], list[frozenset[str]]]:
    """The scan phase of `_tokenize`: the line's segments as one string `u` for the scanner (the script and
    soft-break sentinels in place), `mk` the markup of each of its characters, `back` the map that gives a
    literal sentinel character back its own in each token, and `u_fmt` the format marks per char of `u`."""
    u_parts: list[str] = []
    mk: list[frozenset[str]] = []
    u_fmt: list[frozenset[str]] = []
    in_sup = False
    run_form = ""
    # the scan alphabet (the sentinels of `u`) is never the text's own: a literal one stands in as an
    # unassigned code point the line does not hold, and takes its own character back in each token
    held = "".join(t for t, m in segments if SOFT_TAG not in m and MATH_SEG_TAG not in m)
    literal = [c for c in SCAN_CHARACTERS if c in held]
    into = dict(zip(map(ord, literal), unassigned(held, len(literal)), strict=True)) if literal else {}
    back = {ord(v): chr(k) for k, v in into.items()}
    for idx, (text, markup) in enumerate(segments):
        fc = fmt_segs[idx][0] if fmt_segs is not None else (frozenset(),) * len(text)
        if (
            "sup" in markup
            and not in_sup
            and is_short_letter_run(text)
            and u_parts
            and u_parts[-1]
            and is_digit(u_parts[-1][-1])
            and not _DECIMAL_END.search("".join(u_parts)[-24:])
        ):
            # bare-number rule: 1-3 raised letters glued after a whole number (`3<sup>e</sup>`,
            # `1<sup>st</sup>`) are glued letters, never a footnote mark; after a decimal
            # (`0.003<sup>e</sup>`) they stay a footnote mark (docs/scoring/reader.md:179)
            markup = markup - {"sup"}
        # a lowered non-digit run is its own token, as a raised one is, so the blank beside
        # it can be free
        sup = "sup" in markup or (
            "sub" in markup
            and "space_charged" in rules
            and "quantity_spec" in rules
            and not any(is_digit(ch) for ch in text)
        )
        form = "sup" if "sup" in markup else "sub"
        if sup and in_sup and form != run_form and "space_charged" in rules and "quantity_spec" in rules:
            # a form boundary is a token boundary: raised to lowered (or back) is a form
            # change, the runs stay two tokens
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
            u_fmt.append(frozenset())
            in_sup = False
        if sup and not in_sup:
            u_parts.append(SUP_OPEN)
            mk.append(markup - _TAGS_NOT_MARKUP)
            u_fmt.append(frozenset())
        if not sup and in_sup:
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
            u_fmt.append(frozenset())
        in_sup = sup
        run_form = form
        if SOFT_TAG in markup:
            u_parts.append(SOFT_BREAK)
            mk.append((markup - _TAGS_NOT_MARKUP) | {SOFT_TAG})
            u_fmt.append(fc[0] if fc else frozenset())
            continue
        if MATH_SEG_TAG not in markup:
            text = text.translate(into)
        u_parts.append(text)
        mk.extend([markup - {SOFT_TAG}] * len(text))
        u_fmt.extend(fc)
    if in_sup:
        u_parts.append(SUP_CLOSE)
        mk.append(segments[-1][1])
        u_fmt.append(frozenset())
    u = "".join(u_parts)
    return u, mk, back, u_fmt


# the records of the lines read, by (segments, rules, direction, in a cell): see `Builder._tokenize`
_LINES: dict = {}
_LINES_MAX = 20_000


class Builder:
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

    def text(
        self,
        s: str,
        markup: frozenset[str],
        pre: bool = False,
        *,
        fmt: frozenset[str] = frozenset(),
        fmt_chars: tuple[frozenset[str], ...] | None = None,
        in_code: bool = False,
        inert: bool = False,
    ) -> None:
        if fmt_chars is None:
            _, fmt_chars = markmap.char_marks(s, fmt, inert)
        if "quantity_spec" in self.rules:
            # controls are deleted
            if _CTRL_RE.search(s):
                kept_idx = [i for i, c in enumerate(s) if c in "\t\n\r" or unicodedata.category(c) != "Cc"]
                s = "".join(s[i] for i in kept_idx)
                fmt_chars = tuple(fmt_chars[i] for i in kept_idx)
            if _SPLITTING_INVISIBLE.search(s):
                # law `invisible_inside_token`: a soft hyphen, a left-to-right or right-to-left mark, a word
                # joiner or a BOM is no text and splits no token (the fold drops them; so does the reading
                # of a token)
                kept_idx = [i for i, c in enumerate(s) if not _SPLITTING_INVISIBLE.fullmatch(c)]
                s = "".join(s[i] for i in kept_idx)
                fmt_chars = tuple(fmt_chars[i] for i in kept_idx)
            if "\\" in s and ("\\$" in s or "\\%" in s):
                new_s = mathread.escaped_plain(s)
                if new_s != s:
                    fmt_chars = markalign.subseq_marks(s, fmt_chars, new_s, fmt)
                    s = new_s
            if not s.isascii():
                parts_u: list[str] = []
                fc_u: list[frozenset[str]] = []
                for idx_c, ch in enumerate(s):
                    rep = UNIT_CHARACTERS.get(ord(ch))
                    if rep is not None:
                        parts_u.append(rep)
                        fc_u.extend([fmt_chars[idx_c]] * len(rep))
                    else:
                        parts_u.append(ch)
                        fc_u.append(fmt_chars[idx_c])
                s = "".join(parts_u)
                fmt_chars = tuple(fc_u)
            if "\\%" in s:
                parts_p: list[str] = []
                fc_p: list[frozenset[str]] = []
                i_p, n_p = 0, len(s)
                while i_p < n_p:
                    if s[i_p] == "\\" and i_p + 1 < n_p and s[i_p + 1] == "%":
                        parts_p.append("%")
                        fc_p.append(fmt_chars[i_p + 1])
                        i_p += 2
                    else:
                        parts_p.append(s[i_p])
                        fc_p.append(fmt_chars[i_p])
                        i_p += 1
                s = "".join(parts_p)
                fmt_chars = tuple(fc_p)
            if "comb_runs" in self.rules and (markup & _OWN_MEANING or has_numeral(s, forms=True)):
                # one box per character: the characters joined. A text with no markup of its own meaning (a
                # raised or lowered run, a math span) is read on its whole line, inline markup removed
                # (`_comb_line`: `1 <b>2</b> 3` is `1 2 3`); an enclosed numeral is read here, on its node
                before = s
                if has_numeral(s, forms=True):
                    # an enclosed numeral is a box of its number (`8 A ②` is `8 A 2`): the comb is read on
                    # the folded text, and kept only when it joins something
                    # (a blank the fold adds beside a numeral is no box separator: `A①` is not `A 1`)
                    folded, src_map, pad = fold_numerals_mapped(s, signs=False, forms=True)
                    guarded = "".join(
                        "\x00" if p and c == " " else c for c, p in zip(folded, pad, strict=True)
                    )
                    joined = join_combs(guarded, "spaced_separators" not in self.rules).replace("\x00", " ")
                    if joined != folded:
                        folded_fc = tuple(
                            fmt_chars[min(src_map[k], len(fmt_chars) - 1)] for k in range(len(folded))
                        )
                        fmt_chars = markalign.subseq_marks(folded, folded_fc, joined, fmt)
                        s = joined
                    else:
                        s = join_combs(s, "spaced_separators" not in self.rules)
                        if s != before:
                            fmt_chars = markalign.subseq_marks(before, fmt_chars, s, fmt)
                else:
                    s = join_combs(s, "spaced_separators" not in self.rules)
                    if s != before:
                        fmt_chars = markalign.subseq_marks(before, fmt_chars, s, fmt)
                if s != before:
                    self.doc.combed = True
            if "sub" in markup:
                # the digits of a `<sub>` are subscript digits, protected indices
                s = s.translate(_SUB_DIGITS)
                if s and all(ch in _SUB_GLYPHS for ch in s) and self._lowered_count_base():
                    markup = markup - {"sub"}  # a lowered count is the glyph run of a gold (`H<sub>2</sub>O`)
            elif "sup" in markup and (charge := _raised_charge(s)) is not None and self._charge_base():
                # a raised charge (1-2 digits of any script + sign) after a letter, closing bracket or
                # lowered count is the glyph form (`[Fe(CN)<sub>6</sub>]<sup>3−</sup>` -> `³⁻`)
                s = charge
                markup = markup - {"sup"}
        if not s:
            return
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]], [[]]]
        lines = self._open[2]
        fmt_lines = self._open[3]
        if pre:
            s_norm = s.replace("\r\n", "\n")
            if len(s_norm) != len(s):
                fc_norm: list[frozenset[str]] = []
                i_r, n_r = 0, len(s)
                while i_r < n_r:
                    if s[i_r] == "\r" and i_r + 1 < n_r and s[i_r + 1] == "\n":
                        fc_norm.append(fmt_chars[i_r + 1])
                        i_r += 2
                    else:
                        fc_norm.append(fmt_chars[i_r])
                        i_r += 1
                fmt_chars = tuple(fc_norm)
                s = s_norm
            parts = s.split("\n")
            pos = 0
            for k, piece in enumerate(parts):
                if k:
                    lines.append([])
                    fmt_lines.append([])
                    pos += 1
                if piece:
                    lines[-1].append((piece, markup))
                    fmt_lines[-1].append((fmt_chars[pos : pos + len(piece)], in_code, inert))
                    pos += len(piece)
            return
        pos = 0
        for k, piece in enumerate(re.split(r"([ \t\n\f\r]*\n[ \t\n\f\r]*)", s)):
            if k % 2:  # a run of white space holding a line break
                self._space(lines, fmt_lines, markup, fmt_chars[pos], in_code, inert, soft=True)
                pos += len(piece)
                continue
            for j, sub in enumerate(re.split(r"([ \t\f\r]+)", piece)):
                if j % 2:
                    self._space(lines, fmt_lines, markup, fmt_chars[pos], in_code, inert)
                elif sub:
                    lines[-1].append((sub, markup))
                    fmt_lines[-1].append((fmt_chars[pos : pos + len(sub)], in_code, inert))
                pos += len(sub)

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
    def _space(lines, fmt_lines, markup, sp_fmt, in_code: bool, inert: bool, soft: bool = False) -> None:
        seg = lines[-1]
        if seg and seg[-1][0] == " ":
            if soft and SOFT_TAG not in seg[-1][1]:
                seg[-1] = (" ", seg[-1][1] | {SOFT_TAG})
            return
        if not seg:
            return  # no leading space on a line
        seg.append((" ", markup | {SOFT_TAG} if soft else markup))
        fmt_lines[-1].append(((sp_fmt,), in_code, inert))

    def line_break(self) -> None:
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]], [[]]]
        self._open[2].append([])
        self._open[3].append([])

    def flush(self) -> None:
        if self._open is None:
            return
        kind, cell, lines, fmt_lines = self._open
        self._open = None
        first = len(self.doc.tokens)
        index = len(self.doc.blocks)
        emitted = False
        for line, fline in zip(lines, fmt_lines, strict=True):
            if "comb_runs" in self.rules and "quantity_spec" in self.rules:
                line[:], fline[:] = self._comb_line(line, fline)
            while line and line[-1][0] == " ":
                line.pop()
                fline.pop()
            if line and line[-1][0][-1:] in (" ", "\t", "\f"):
                trimmed = line[-1][0].rstrip(" \t\f")
                line[-1] = (trimmed, line[-1][1])
                fc, ic, inr = fline[-1]
                fline[-1] = (fc[: len(trimmed)], ic, inr)
            while line and not line[0][0].strip(" \t\f"):
                line.pop(0)
                fline.pop(0)
            if line and line[0][0][:1] in (" ", "\t", "\f"):
                old_len = len(line[0][0])
                trimmed = line[0][0].lstrip(" \t\f")
                line[0] = (trimmed, line[0][1])
                fc, ic, inr = fline[0]
                fline[0] = (fc[old_len - len(trimmed) :], ic, inr)
            if not line:
                continue
            if emitted:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), cell, marks=(frozenset(),))
            elif self._last_block is not None:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None, marks=(frozenset(),))
            self._tokenize(line, fline, index, cell)
            self._line += 1
            emitted = True
        if emitted:
            self.doc.blocks.append(Block(kind, cell, first, len(self.doc.tokens)))
            self._last_block = index

    def _comb_line(self, line: list, fline: list) -> tuple[list, list]:
        """A line's segments with each comb joined, read over the text of the line with inline markup removed
        (reader rule 4: `1 <b>2</b> 3` is `1 2 3`, a comb of `123`). A run of segments that carry a raised or
        lowered form or a math span is read on its own: that markup has a meaning. Every character keeps the
        markup it had; the blanks and bars the join deletes take theirs."""
        out: list = []
        fout: list = []
        run: list = []
        frun: list = []
        for seg, fseg in [*zip(line, fline, strict=True), (None, None)]:
            if seg is not None and not (seg[1] & _OWN_MEANING):
                run.append(seg)
                frun.append(fseg)
                continue
            if run:
                r_out, f_out = self._comb_run(run, frun)
                out.extend(r_out)
                fout.extend(f_out)
            run, frun = [], []
            if seg is not None:
                out.append(seg)
                fout.append(fseg)
        return out, fout

    def _comb_run(self, run: list, frun: list) -> tuple[list, list]:
        text = "".join(t for t, _ in run)
        joined = join_combs(text, "spaced_separators" not in self.rules)
        if joined == text:
            return run, frun
        self.doc.combed = True  # the page is also read as written (`combed`)
        marks = [m for t, m in run for _ in t]
        fmts = [fm for fc, _, _ in frun for fm in fc]
        codes = [ic for fc, ic, _ in frun for _ in fc]
        inerts = [inr for fc, _, inr in frun for _ in fc]
        kept, x = [], 0
        for ch in joined:
            while x < len(text) and text[x] != ch:
                x += 1
            if x == len(text):
                return run, frun  # not a deletion of characters: leave the line as it is
            kept.append(x)
            x += 1
        out_segs = _runs_of_marks(text, marks, kept)
        out_fsegs: list = []
        pos = 0
        for seg_t, _ in out_segs:
            sl = kept[pos : pos + len(seg_t)]
            out_fsegs.append(
                (
                    tuple(fmts[k] for k in sl),
                    any(codes[k] for k in sl),
                    any(inerts[k] for k in sl),
                )
            )
            pos += len(seg_t)
        return out_segs, out_fsegs

    def _add(
        self, cls, text, canon, block, line, markup, cell, script="", math=False, soft=False, marks=()
    ) -> None:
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
                _marks=marks,
            )
        )

    def math(
        self,
        tex: str,
        display: bool,
        markup: frozenset[str],
        *,
        fmt: frozenset[str] = frozenset(),
        raw_text: str | None = None,
        inert: bool = False,
    ) -> None:
        """A math span is a block of its own, holding one `Math` token that carries its source."""
        self.flush()
        cell, index, first = self._block_cell, len(self.doc.blocks), len(self.doc.tokens)
        if self._last_block is not None:
            self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None, marks=(frozenset(),))
        read = tex
        if "quantity_spec" in self.rules:
            read = mathread.reading(f"${tex}$", "space_charged" in self.rules)
        shown = markup | ({"display"} if display else frozenset())
        if raw_text is not None and not inert:
            tok_marks: object = texmarks.LazyMathMarks(raw_text, read, fmt, False, False, False)
        else:
            tok_marks = (frozenset(),) * len(read)
        self._add(MATH, tex, read, index, self._line, shown, cell, marks=tok_marks)
        self._line += 1
        self.doc.blocks.append(Block("math", cell, first, len(self.doc.tokens)))
        self._last_block = index

    def _tokenize(self, segments, fmt_segs, block, cell) -> None:
        # A line's tokens (their classes, texts, markup, scripts, marks) depend on its segments, its format
        # marks, the rules, the direction and whether it is in a table cell, not on where it is: they are
        # read once for each of those, and a line met again takes its records from the first reading.
        key = (tuple(segments), tuple(fmt_segs), self.rules, self.output, cell is not None)
        records = _LINES.get(key)
        if records is None:
            old_segments = segments
            segments, escaped = mathread.unescape(segments, self.rules)
            if segments is not old_segments:
                fmt_segs = markalign.align_unescape(old_segments, segments, fmt_segs)
            baseline = "quantity_spec" in self.rules and all(
                "sub" in m or "sup" in m for t, m in segments if t.strip()
            )
            pre_math_segs = segments
            segments, maths, math_spans_out = mathread.project_math(
                segments, escaped, self.rules, self.output, baseline
            )
            fmt_segs, math_meta, has_lazy = markalign.align_project_math(
                pre_math_segs,
                segments,
                fmt_segs,
                maths,
                math_spans_out,
                MATH_SEG_TAG,
            )
            if "caret_exponent" in self.rules:
                pre_caret_segs = segments
                segments = raise_carets(segments, lambda m: MATH_SEG_TAG in m or MATH_FOLD_TAG in m)
                if segments is not pre_caret_segs:
                    fmt_segs = markalign.align_raise_carets(pre_caret_segs, segments, fmt_segs)
            u, mk, back, u_fmt = _scan_text(segments, self.rules, fmt_segs)
            self._records = []
            self._emit_line(u, mk, u_fmt, back, maths, math_meta, has_lazy, block, cell)
            records = tuple(self._records)
            if len(_LINES) >= _LINES_MAX:
                _LINES.clear()
            _LINES[key] = records
        for cls, text, canon, markup, script, math, soft, tok_marks in records:
            self._add(
                cls,
                text,
                canon,
                block,
                self._line,
                markup,
                cell,
                script,
                math=math,
                soft=soft,
                marks=tok_marks,
            )

    def _emit_line(
        self,
        u: str,
        mk: list[frozenset[str]],
        u_fmt: list[frozenset[str]],
        back: dict[int, str],
        maths: list[str],
        math_meta: list[tuple[frozenset[str], bool, bool]],
        has_lazy: bool,
        block: int,
        cell,
    ) -> None:
        """The emit phase of `_tokenize`: scans `u`, folds the records, and adds one token per record with
        the markup common to its span, the math sources `maths` going to the math fill in order."""
        # the markup of `u` as runs, so the markup common to a span costs one step per run, not per character
        run_at: list[int] = []
        run_mk: list[frozenset[str]] = []
        for x, m in enumerate(mk):
            if not run_mk or m != run_mk[-1]:
                run_at.append(x)
                run_mk.append(m)

        plain_line = not has_lazy and not any(u_fmt)
        empty_mark = frozenset()

        def emit(cls, text, canon, lo, hi, script, char_marks=None) -> None:
            if len(run_mk) == 1:
                m0 = run_mk[0]
                both = m0 - _TAGS_NOT_MARKUP
                has_math_seg = MATH_SEG_TAG in m0
                has_math_fold = MATH_FOLD_TAG in m0
                has_soft = cls == SPACE and SOFT_TAG in m0
            else:
                if hi > lo:
                    seen = run_mk[bisect.bisect_right(run_at, lo) - 1 : bisect.bisect_left(run_at, hi)]
                    work.add("emit_runs", len(seen))
                    ms = set(seen)
                else:
                    ms = {frozenset()}
                both = frozenset.intersection(*ms) - _TAGS_NOT_MARKUP
                has_math_seg = any(MATH_SEG_TAG in m for m in ms)
                has_math_fold = any(MATH_FOLD_TAG in m for m in ms)
                has_soft = cls == SPACE and any(SOFT_TAG in m for m in ms)
            if maths and text == MATH_FILL and has_math_seg:
                tex = maths.pop(0)
                base_fmt, in_code, inert = math_meta.pop(0) if math_meta else (frozenset(), False, False)
                canon_read = mathread.reading(tex, "space_charged" in self.rules)
                tok_marks: object = texmarks.LazyMathMarks(tex, canon_read, base_fmt, in_code, inert, True)
                self._records.append((MATH, tex, canon_read, both, script, False, False, tok_marks))
                return
            if back:
                text, canon = text.translate(back), canon.translate(back)
            if (
                "quantity_spec" in self.rules
                and 0 <= lo < hi <= len(u)
                and (
                    (cls == SYM and hi == lo + 1 and u[lo] in CJK_SEPARATORS)
                    or (cls == QTY and "\uff0c" in u[lo:hi])
                )
            ):
                # S2 and the fullwidth marks: the fold makes an em dash a `-`; the spacing stays
                # typographic (chain: free from Cased on)
                both = both | {"typo_dash"}
            if (
                cls == MARK
                and 0 <= lo < hi <= len(u)
                and SUP_OPEN not in u[lo:hi]
                and "sup" not in both
                and all(ch in GLUED_MARKS for ch in text)
            ):
                # a footnote symbol the page prints on the line (`x*`, not `x<sup>*</sup>`): the text view
                # writes it glued, as the gold does (chain: `_marks_as_text`)
                both = both | {"inline_mark"}
            folded = hi == lo + 1 and u[lo] != "-" and "typo_dash" not in both
            if cls == SYM and text == "-" and folded:
                # only the ASCII `-` is an operator; this one was folded (U+2013/14: typo_dash)
                both = both | {"folded_dash"}
            if plain_line:
                tok_marks = (empty_mark,) * len(text)
            else:
                raw_marks = (
                    char_marks
                    if char_marks is not None
                    else markalign.slice_marks(u, u_fmt, lo, hi, text, SUP_OPEN, SUP_CLOSE, SOFT_BREAK)
                )
                tok_marks = markalign.finalize_marks(raw_marks) if has_lazy else raw_marks
            self._records.append((cls, text, canon, both, script, has_math_fold, has_soft, tok_marks))

        recs: list[tuple] = []
        # in a table cell no `- ` is a list marker
        rules = self.rules | {"in_cell"} if cell is not None else self.rules
        tokenize_line(u, mk, lambda *r: recs.append(r), output=self.output, rules=rules)
        if "text_fold" in self.rules:
            recs = fold_records(
                u,
                recs,
                rules,
                frozenset(x for x, m in enumerate(mk) if MATH_SEG_TAG in m),
                u_fmt=None if plain_line else u_fmt,
            )
        for r in recs:
            emit(*r)

    def finish(self) -> Document:
        self.flush()
        # a wrapped word across a <br>: "-" ending a line, a lowercase Word beginning the next
        if self.output:
            join_wraps(self.doc, "quantity_spec" in self.rules)
        self.doc.text = "".join(self._parts)
        return self.doc
