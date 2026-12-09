"""The reader's line scanner: cuts a line of text into word, symbol, quantity, space and mark tokens,
and reads a code or an identifier run.
"""

from __future__ import annotations

import re
import unicodedata

import regex

from ...math import quantity
from .records import CODE_TEXT, MARK, QTY, SPACE, SYM, WORD, WRAP
from .charscripts import (
    SPACED,
    _CLUSTER,
    _WRAP_HYPHEN,
    _character,
    _code_cluster,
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
from .qtyscan import (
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
    _CLOSERS,
    _RAISED_DOTS,
    _SIGNS,
    _SIGN_BEFORE,
    _SPACE_BEFORE_UNIT,
    _SUP_DIGITS,
    _SUP_MARK,
    _blank,
    _date_fields,
    _digit_after_code,
    _ends_leader_run,
    _number_before_operator,
    _operand_start,
    _qty_end,
    _spaced_sign,
    _blank_before_binary_pm,
    _spec_sign_ok,
    _unit_exponent_dash,
    qty_canon,
)
from .wraps import _case, _wrap_case_ok  # noqa: F401


_DASH_FOLD = str.maketrans(dict.fromkeys("‐‑‒–—―﹣－", "-"))  # the fold writes these "-": signs too


_JOINERS = frozenset("\u200c\u200d")  # ZWNJ and ZWJ: part of the word they sit inside


_FULLWIDTH_MARKS = {"。": ".", "｡": ".", "，": ",", "､": ",", "、": ","}


# U+FF0C folds to `,`; U+3001 and U+3002 never join digits
_FULLWIDTH_COMMA = re.compile(r"(?<=\d)，(?=\d)")


# a full stop between digits is a decimal point; a comma between digits is a thousands separator only before
# exactly three digits (`1，234`), else it is a list comma that the fold spaces (`1。13，3。99`)
_FULLWIDTH_BETWEEN_DIGITS = re.compile(r"(?<=\d)(?:[。｡](?=\d)|[，､、](?=\d{3}(?!\d)))")


GLUED_MARKS = frozenset("†‡*§¶")


class _LineScan:
    """The scan of one line `u` by `_tokenize_line`: the line as the scan reads it (dash and full-width folds
    applied), the rules in force as flags, and the state the phases of the scan share (`mark_end`, `op_end`,
    `last_end`, `chain_to`, `last`, `neg_at`)."""

    def __init__(self, u, emit, output, rules, cut, printed, no_wrap, mk=None) -> None:
        self.mk = mk
        # (the dash variants, em dash too, are Code separators)
        self.em: frozenset[int] = frozenset()
        # an enclosed numeral is the plain number it writes to the scan (`58 ± ③` reads as `58 ± 3`): the line
        # is scanned with each numeral folded, and a token's stretch is mapped back to the raw line
        self.src: list[int] | None = None
        self.pad: list[int] = []
        from ..normalize import fold_numerals_mapped, has_numeral

        if has_numeral(u, forms=True):
            u, self.src, self.pad = fold_numerals_mapped(u, signs=False, forms=True)
            if printed or no_wrap:
                printed = frozenset(e for e, r in enumerate(self.src) if r in printed)
                no_wrap = frozenset(e for e, r in enumerate(self.src) if r in no_wrap)
        # as written: the dash fold below makes an em dash a `-`, but it never was a line-break hyphen 
        self.u0 = u
        if "dash_signs" in rules:
            u = u.translate(_DASH_FOLD)  # one character for one: the stretches of `u` stay where they are
        if "fullwidth_marks" in rules:
            if "quantity_spec" in rules:
                u = _FULLWIDTH_COMMA.sub(",", u)  # one character for one
            else:
                u = _FULLWIDTH_BETWEEN_DIGITS.sub(lambda m: _FULLWIDTH_MARKS[m[0]], u)
        self.u, self.emit, self.output, self.rules = u, emit, output, rules
        self.cut, self.printed, self.no_wrap = cut, printed, no_wrap
        # no-Code suffix bound from quantity.code_at; this scan moves left to right
        self.code_no_digit_until = [0]
        n = self.n = len(u)
        self.sup_exp = "sup_exponent" in rules
        self.dot = "leading_dot" in rules
        self.spaced_suffix = "qty_spaced_suffix" in rules
        self.spaced_unit = "unit_after_number" in rules
        self.wrap_flat = "wrap_flat" in rules
        self.across_sup = "qty_suffix_across_sup" in rules
        self.unit_dash = "unit_exponent_dash" in rules
        starts = [m.start() for m in _CLUSTER.finditer(u)]
        self.boundary = set(starts) | {n}
        self.following = [n] * (n + 1)  # the start of the next cluster after each offset
        for a, b in zip(starts, starts[1:] + [n], strict=False):  # no starts when `u` is empty
            for x in range(a, b):
                self.following[x] = b
        self.spec = "quantity_spec" in rules
        # where the last footnote Mark (a superscript digit run that starts a line or follows a space) ended
        self.mark_end = -1
        self.op_end = -1  # where the operand after an `x` operator starts
        self.last_end = -1  # where the last quantity ended
        self.chain_to = 0  # where the bare unit chain that starts before ends: no Code starts inside it
        self.last = ""  # class of the last content-bearing token on the line
        # where the number of a unit exponent starts (its dash was read as a Sym): it is negative
        self.neg_at = -1

    def bind(self, a: int) -> int | None:
        """Where the Quantity of the digit run at `a` ends, unit included (the ordinary law), or None."""
        u = self.u
        if a in self.printed:
            return None  # a digit that was printed as a superscript glyph belongs to its exponent
        e = _qty_end(
            u, a, False, self.sup_exp, False, self.dot, self.spaced_suffix, False, self.spaced_unit, self.spec,
            slash_bounds="slash_bounds" in self.rules,
        )[0]
        if e is None:
            return None
        number = a
        while number < e and (unicodedata.category(u[number]) == "Nd" or u[number] in ".,'\u2019\u00a0 "):
            number += 1  # a digit of any script
        if e is not None and quantity.reserved(u[number:e].strip()):
            # a reserved word (P) is no unit inside a code (`A-12b`): the digits stay the code's exposed
            # Number
            return None
        return e

    def put_code(self, u: str, i: int, em: frozenset[int]) -> int | None:
        return _put_code(u, i, self.put, em, self.bind, self.code_no_digit_until, self.printed)

    def prev_glues(self, k: int) -> bool:
        """Whether the character before `k` makes a number there part of a Word: spaced letter, digit, mark"""
        u, spec = self.u, self.spec
        if k == self.mark_end:
            return False  # F: a footnote mark is no digit of the number that follows it
        j = k - 1
        while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
            j -= 1
        if j >= 0 and spec and _is_mark(u[j]):
            b = j
            while b > 0 and _is_mark(u[b]):
                b -= 1
            if _is_letter(u[b]) and script_class(u[b]) != SPACED:
                # marks of an unspaced script's letter do not glue a digit (Khmer ទី១)
                return False
        return j >= 0 and _glues(u[j])

    def put(
        self, cls: str, lo: int, hi: int, canon: str | None = None, script: str = "", raw: str | None = None
    ):
        text = raw if raw is not None else self.u[lo:hi].replace(SUP_OPEN, "").replace(SUP_CLOSE, "")
        text = text.replace(SOFT_BREAK, " ")  # W2a: a source newline inside a token is the Space it reads as
        canon = text if canon is None else canon.replace(SOFT_BREAK, " ")
        if self.src is not None:
            whole = hi > lo and len(set(self.pad[lo:hi])) == 1
            side = self.pad[lo] if whole else 0
            if side:
                # what the fold adds beside a numeral (a blank, the dot or brackets of a form) is no
                # part of the line: it stands at the numeral's edge
                lo = hi = self.src[lo] + (side > 0)
            else:
                lo, hi = self.src[lo], self.src[hi - 1] + 1 if hi > lo else self.src[lo]
        self.emit(cls, text, canon, lo, hi, script)
        if cls not in (SPACE, MARK):
            self.last = cls

    def _scan_space(self, i: int) -> int | None:
        """White space: the end of what it reads at `i`, or None when it is not here."""
        u, n, rules = self.u, self.n, self.rules
        c = u[i]
        # white space
        if c.isspace() or c == SOFT_BREAK:
            j = i
            while j < n and (u[j].isspace() or u[j] == SOFT_BREAK):
                j += 1
            if _character(u, i - 1) and _character(u, j) and "space_charged" not in rules:
                # a space between two Han or kana characters is not content (under space_charged it is a blank
                # the chain frees from Cased on,)
                return j
            self.put(SPACE, i, j, raw=u[i:j].replace(SOFT_BREAK, " "))
            return j
        return None

    def _scan_sup(self, i: int) -> int | None:
        """A superscript run: the end of what it reads at `i`, or None when it is not here."""
        u, sup_exp, spec = self.u, self.sup_exp, self.spec
        c = u[i]
        # a sup run: a footnote mark, or an exponent the quantity scan did not take, or plain text
        if c == SUP_OPEN:
            after_digit = i > 0 and _is_digit(u[i - 1])
            m = _SUP_MARK.match(u, i)
            # a raised run with no digit (`1.57<sup>***</sup>`) is no exponent: it is a Mark after a
            # number too
            if (
                m is not None
                and (
                    not after_digit or not sup_exp
                    or ("space_charged" in self.rules and not any(_is_digit(ch) for ch in m[0]))
                )
            ):
                self.put(MARK, i, m.end())
                if spec and (i == 0 or u[i - 1].isspace() or u[i - 1] == SOFT_BREAK):
                    self.mark_end = m.end()
                return m.end()
            return i + 1
        if c == SUP_CLOSE:
            return i + 1
        return None

    def _in_code(self, i: int) -> bool:
        """Whether the character at `i` of the scanned line is written in code (`<code>`, `<tt>`, `<pre>`)."""
        if self.mk is None:
            return False
        k = self.src[i] if self.src else i
        return 0 <= k < len(self.mk) and bool(self.mk[k] & {"code", CODE_TEXT})

    def _scan_bracket_mark(self, i: int) -> int | None:
        """A bracketed footnote marker: the end of what it reads at `i`, or None when it is not here."""
        u, n, rules = self.u, self.n, self.rules
        c = u[i]
        # a bracketed footnote marker, not between digits
        pattern = _FOOTNOTE_BRACKET if "mark_space" not in rules else _FOOTNOTE_ANY
        if c == "[" and (m := pattern.match(u, i)):
            if self._in_code(i):
                return None   # a bracketed list in code is a value (`[1, 832, 3, 3]`), not a citation
            e = m.end()
            before = u[i - 1] if i else ""
            after = u[e] if e < n else ""
            if not (before.isdigit() and after.isdigit()):
                self.put(MARK, i, e)
                return e
        return None

    def _scan_wrap(self, i: int) -> int | None:
        """A wrapped word across a break: the end of what it reads at `i`, or None when it is not here."""
        u, u0, n, output, no_wrap, spec = self.u, self.u0, self.n, self.output, self.no_wrap, self.spec
        c = u[i]
        # a wrapped word: "-" at the end of a line before a lowercase letter
        # (a Mark ends a word too:, Bengali `পঢ়ি-⏎বলৈ`)
        if (
            output
            and c in _WRAP_HYPHEN
            and u0[i] in _WRAP_HYPHEN
            and i not in no_wrap
            and i > 0
            and (_is_letter(u[i - 1]) or (spec and unicodedata.category(u[i - 1]).startswith("M")))
            and i + 1 < n
            and u[i + 1] == SOFT_BREAK
        ):
            j = i + 1
            while j < n and (u[j].isspace() or u[j] == SOFT_BREAK):
                j += 1
            if j < n and _is_letter(u[j]) and (
                u[j].islower() if not spec else _wrap_case_ok(u[j], _last_base(u, i))
            ):  # the case and script of the letter after the break match those before the hyphen
                self.put(WRAP, i, j, raw=c + "\n", canon=c + "\n")
                return j
        return None

    def _scan_wrap_flat(self, i: int) -> int | None:
        """A word broken on one line: the end of what it reads at `i`, or None when it is not here."""
        u, u0, n, no_wrap, wrap_flat, spec = self.u, self.u0, self.n, self.no_wrap, self.wrap_flat, self.spec
        c = u[i]
        # a word broken on one line: "-" and a space inside a word (`develop- ers`), as a wrap does
        if (
            wrap_flat
            and c in _WRAP_HYPHEN
            and u0[i] in _WRAP_HYPHEN
            and i not in no_wrap
            and i > 0
            and (_is_letter(u[i - 1]) or unicodedata.category(u[i - 1]).startswith("M"))
            and i + 1 < n
            and u[i + 1] in " \u00a0"
        ):
            j = i + 1
            while j < n and u[j] in " \u00a0":
                j += 1
            e = j
            while e < n and (_is_letter(u[e]) or unicodedata.category(u[e]).startswith("M")):
                e += 1
            closed = spec and unicodedata.normalize("NFC", u[j:e]).lower() in quantity.WRAP_CLOSED
            same = not spec or j >= n or (
                _case(u[j : j + 1]) == _case(_last_base(u, i)) != "title"
                and _letter_script(u[j]) == _letter_script(_last_base(u, i))
            )  # `foo- Bar` and `foo- β` are no flat wrap
            # a hyphen, a space and `and`/`or`/`to`... is no Wrap
            if j < n and _is_letter(u[j]) and not closed and same:
                self.put(WRAP, i, j, raw=c + " ", canon=c + " ")  # a trailing space: a break on one line
                return j
        return None

    def _scan_iso_currency(self, i: int) -> int | None:
        """An ISO 4217 currency code before a number: the end of what it reads at `i`, or None."""
        u, n, sup_exp, dot = self.u, self.n, self.sup_exp, self.dot
        spaced_suffix, spaced_unit, boundary, spec = (
            self.spaced_suffix, self.spaced_unit, self.boundary, self.spec
        )
        c = u[i]
        if spec and c.isupper() and u[i : i + 3] in quantity.ISO4217 and (
            i == 0 or not _glues_or_underscore(u[i - 1])
            or (self.last == QTY and self.last_end == i and _is_digit(u[i - 1]))
        ):
            k = i + 3  # an ISO 4217 code glued or one space before a number is a currency
            gap = u[k : k + 1] in _SPACE_BEFORE_UNIT
            k += gap
            # W9: a sign glued to the digit is a sign with or without the blank
            signed = k + 1 < n and u[k] in _SIGNS and _digit_after_code(u, i + 3, dot)
            if (
                k < n and (
                    _is_digit(u[k]) or signed
                    # a raised dot glued to the code is the separator after a letter, not a decimal point (B6)
                    or (dot and u[k] in _LEAD_DOTS and not (u[k] in _RAISED_DOTS and not gap)
                        and k + 1 < n and _is_digit(u[k + 1]))
                )
            ):
                e, _core = _qty_end(
                    u,
                    k,
                    signed,
                    sup_exp,
                    signed and k + 1 < n and u[k + 1] in _SPACE_BEFORE_UNIT,
                    dot,
                    spaced_suffix,
                    False,
                    spaced_unit,
                    True,
                    slash_bounds="slash_bounds" in self.rules,
                )
                if e is None and _core > k and not (_core < n and u[_core] == "_"):
                    # `USD30price`: the currency and its number, then the letters (the reference reads a
                    # Quantity and a Word)
                    e = _core
                if e is not None and (e in boundary or e == n or u[e] in (SUP_OPEN, SUP_CLOSE)):
                    self.put(QTY, i, e, canon=u[i : i + 3] + (" " if gap else "") + qty_canon(u[k:e]))
                    self.last_end = e
                    return e
        return None

    def _scan_sup_mark(self, i: int) -> int | None:
        """A superscript-glyph footnote mark: the end of what it reads at `i`, or None when it is not here."""
        u, n, spec = self.u, self.n, self.spec
        c = u[i]
        if spec and c in _SUP_DIGITS and (i == 0 or u[i - 1].isspace() or u[i - 1] == SOFT_BREAK):
            j = i + 1
            while j < n and u[j] in _SUP_DIGITS:
                j += 1
            # a superscript glyph that starts a line or follows a space is a Mark
            self.put(MARK, i, j)
            self.mark_end = j
            return j
        return None

    def _scan_glued_mark(self, i: int) -> int | None:
        """An inline footnote symbol: one to three of `†‡*§¶` glued to the end of a word or number
        in a page (`Total†`, `5*`) is a Mark; one the gold writes stays text.
        Between operands (`5*3`), alone or opening a list item it stays text."""
        u, n = self.u, self.n
        if not self.output or u[i] not in GLUED_MARKS or i == 0:
            return None
        if not (u[i - 1].isalnum() and u[i - 1] != SOFT_BREAK):
            return None
        j = i
        while j < n and j - i < 3 and u[j] in GLUED_MARKS:
            j += 1
        if j < n and (u[j].isalnum() or u[j] in GLUED_MARKS):
            return None
        self.put(MARK, i, j)
        return j

    def _scan_identifier(self, i: int) -> int | None:
        """An identifier (0x1F, 4K, 8K): the end of what it reads at `i`, or None when it is not here."""
        u, n, spec = self.u, self.n, self.spec
        c = u[i]
        # a Han letter glues nothing
        if (
            spec and c in "048" and (m := _IDENTIFIER.match(u, i))
            and (i == 0 or not _glues_or_underscore(u[i - 1]) or _character(u, i - 1))
        ):
            e = m.end()  # `0x1F`, `4K` and `8K` are identifiers, tried before a number
            if not (e < n and (u[e] == "_" or _glues(u[e]))):
                self.put(WORD, i, e)
                self.last_end = e
                return e
        return None

    def _scan_quantity(self, i: int) -> int | None:
        """A quantity (or the Word, Code or Sym a number-like run reads as): the end of what it reads at `i`,
        or None when it is not here."""
        u, n, rules, cut, em, sup_exp = self.u, self.n, self.rules, self.cut, self.em, self.sup_exp
        dot, spaced_suffix, spaced_unit, across_sup, unit_dash, boundary, spec = (
            self.dot,
            self.spaced_suffix,
            self.spaced_unit,
            self.across_sup,
            self.unit_dash,
            self.boundary,
            self.spec
        )
        c = u[i]
        if spec and _ends_leader_run(u, i):
            return None  # the last character of a leader run (`-----5`, `.....5`) is no sign or decimal point
        # a quantity
        sign_ok = True
        if c in _SIGNS:
            j = i - 1
            while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
                j -= 1
            if j >= 0 and "quantity_spec" in rules:
                sign_ok = _spec_sign_ok(u, j)
            elif j >= 0:
                p = u[j]
                sign_ok = (
                    p.isspace()
                    or p == SOFT_BREAK
                    or p in _SIGN_BEFORE
                    or (script_class(p) != SPACED and _is_letter(p))
                    or unicodedata.category(p) in ("Ps", "Pi")
                    or _cjk_punct(p)  # `。-2023`: a sign after the full stop of a CJK text
                    or (p in ")]}!?" or (p == "." and not (j >= 1 and _is_digit(u[j - 1]))))  # `end.-5`
                    # `3.2x-1.5`: the x is an operator
                    or (p in "x×X\u0445\u0425" and _number_before_operator(u, j, False, spec))
                )
        if spec and i == self.mark_end and c in _SIGNS:
            sign_ok = True  # F: a sign glued after a footnote mark is a sign
        if unit_dash and c in _MINUS and _unit_exponent_dash(u, i, cut, i + 1 in self.printed):
            sign_ok = False  # `kg{-1}`: the dash of a unit exponent is a Sym, the number keeps the sign
            self.neg_at = i + 1
        if sign_ok and spec and c == "±" and _blank_before_binary_pm(u, i):
            sign_ok = False  # N1: `2.14 ±0.14` is `2.14±0.14`
        # SS1: a sign, exactly one blank and a Number is a Sign when nothing stands to its left that it could
        # operate on
        # U2 otherwise: a dash with a space after it is no sign
        spaced_ok = bool(
            spec and c in _SIGNS and _spaced_sign(u, i, dot, "in_cell" in rules, "separator_dash" in rules)
        )
        starts_number = (
            _is_digit(c)
            or unicodedata.category(c) == "Sc"
            or c in _SIGNS
            # a raised dot after a letter or a closing bracket (`太原·2020`, `(a)·1`) is a separator,
            # no decimal point
            or (
                dot
                and c in _LEAD_DOTS
                and i + 1 < n
                and _is_digit(u[i + 1])
                and not (c in _RAISED_DOTS and i >= 1
                         and (_is_letter(u[i - 1]) or _is_mark(u[i - 1]) or u[i - 1] in _CLOSERS))
            )
        )
        # `K-1s`, `B-7s`: the figure after a hyphen that follows a letter is the tail of a code, so the
        # unit-like letters glued to it are the next word (`M-1s-1` is read where the dash is an exponent)
        code_tail = (
            across_sup
            and unit_dash
            and _is_digit(c)
            and i >= 2
            and u[i - 1] in _MINUS
            and _is_letter(u[i - 2])
        )
        if spec and (c in _SIGNS or unicodedata.category(c) == "Sc") and i + 1 < n and not self.prev_glues(i):
            dm = _DATE.match(u, i + 1)
            if dm and _date_fields(dm) and not (dm.end() < n and _glues(u[dm.end()])):
                # a date is an unsigned atom; a sign or currency sign beside it is a Sym
                self.put(SYM, i, i + 1)
                return i + 1
        if (
            starts_number
            and (
                c in _SIGNS or not self.prev_glues(i) or i == self.op_end
                or (spec and unicodedata.category(c) == "Sc")
            )
        ):
            end, core = _qty_end(
                u, i, sign_ok, sup_exp, spaced_ok, dot, spaced_suffix,
                (across_sup and i == self.neg_at) or code_tail, spaced_unit, "quantity_spec" in rules,
                slash_bounds="slash_bounds" in rules,
            )
            if (
                end is not None and spec and _is_digit(c) and end < n and u[end] == "_"
                and (e := self.put_code(u, i, em))
            ):
                self.last_end = e  # a number glued to `_` is the start of a Code (`5501_5506del`)
                return e
            if end is not None and (end in boundary or end == n or u[end] in (SUP_OPEN, SUP_CLOSE)):
                raw = u[i:end]
                if end > core and _blank(u[core]) and u[core + 1 : end] in _CJK_MAGNITUDES_SPACED:
                    # the space is not part of the spelling
                    raw = u[i:core] + u[core + 1 : end]
                if (
                    spec and end > core and unicodedata.category(raw[-1]) == "Sc"
                    and not unicodedata.category(raw[0]) == "Sc"
                ):
                    # a currency sign after the number reads as the sign before it
                    k = 1 if raw[0] in _SIGNS else 0
                    raw = raw[:k] + raw[-1] + raw[k:-1].rstrip(" \u00a0")
                if (
                    spec and end > core and raw[-3:] in quantity.ISO4217 and raw[-3:].isupper()
                    and not unicodedata.category(raw[0]) == "Sc"
                ):
                    # an ISO 4217 code after the number reads as the code before it, as a symbol
                    # does
                    k = 1 if raw[0] in _SIGNS else 0
                    raw = raw[:k] + raw[-3:] + raw[k:-3].rstrip(" \u00a0")
                self.put(QTY, i, end, canon=("-" if i == self.neg_at else "") + qty_canon(raw))
                self.last_end = end
                return end
            if end is None and spec and _is_digit(c) and (e := self.put_code(u, i, em)):
                self.last_end = e
                return e
            if end is None and spec and unicodedata.category(c) == "Sc" and core > i + 1 and (
                _is_digit(u[i + 1]) or (u[i + 1] in _SIGNS and _is_digit(u[i + 2 : i + 3] or " "))
            ):
                # `$30price`, `$+2KG`: the currency and its number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and spec and _is_digit(c) and core > i:
                # no Code (a separator inside): the number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and core > i and (_is_digit(c) or (c in _SIGNS and sign_ok and core > i + 1)):
                # letters glued to the digits: the whole run is one Word, with the sign that starts it
                j = _word_end(u, core)
                self.put(WORD, i, j)
                return j
        return None

    def _scan_operator(self, i: int) -> int | None:
        """The x operator between two numbers: the end of what it reads at `i`, or None."""
        u, dot, spec = self.u, self.dot, self.spec
        c = u[i]
        if (
            spec and c in "xX\u00d7\u0445\u0425" and self.last == QTY and self.last_end == i
            and _operand_start(u, i + 1, dot)
        ):
            # an operator between two numbers: the number after it may start glued to it
            self.put(SYM, i, i + 1)
            self.op_end = i + 1
            return i + 1
        return None

    def _scan_code(self, i: int) -> int | None:
        """A Code starting at a letter: the end of what it reads at `i`, or None when it is not here."""
        u, em, spec = self.u, self.em, self.spec
        c = u[i]
        # a Word or a Sym, by clusters
        if (
            spec and (_is_letter(c) or c == "_") and i >= self.chain_to
            and not (c in "xX\u00d7\u0445\u0425" and _number_before_operator(u, i))
        ):
            # a unit chain with an exponent: no Code inside (2.6)
            self.chain_to = max(self.chain_to, quantity.bare_chain(u, i))
        if (
            spec and (_is_letter(c) or c == "_") and i >= self.chain_to
            and not (c in "xX\u00d7\u0445\u0425" and _number_before_operator(u, i))
            and (e := self.put_code(u, i, em))
        ):
            self.last_end = e
            return e
        return None

    def _scan_word(self, i: int) -> int | None:
        """A Word: the end of what it reads at `i`, or None when it is not here."""
        u, boundary = self.u, self.boundary
        if _word_start(u, i):
            # 1350 J: an em or en dash between two words is a boundary, no hyphen of a compound
            j, script = _word_run(
                u, i, boundary, self.no_wrap if "space_charged" in self.rules else frozenset(),
            )
            self.put(WORD, i, j, script=script)
            return j
        return None

    def _scan_sym(self, i: int) -> int:
        """A Sym: one cluster (the last phase, it reads what the others left); the end of the cluster."""
        j = self.following[i]
        self.put(SYM, i, j)
        return j

    def run(self) -> None:
        phases = (
            self._scan_space,
            self._scan_sup,
            self._scan_bracket_mark,
            self._scan_wrap,
            self._scan_wrap_flat,
            self._scan_iso_currency,
            self._scan_sup_mark,
            self._scan_glued_mark,
            self._scan_identifier,
            self._scan_quantity,
            self._scan_operator,
            self._scan_code,
            self._scan_word,
        )  # in this order: the first that reads at `i` wins
        i, n = 0, self.n
        while i < n:
            for phase in phases:
                if (e := phase(i)) is not None:
                    i = e
                    break
            else:
                i = self._scan_sym(i)


def _tokenize_line(
    u: str,
    mk: list[frozenset[str]],
    emit,
    *,
    output: bool,
    rules: frozenset[str],
    cut: bool = False,
    printed: frozenset[int] = frozenset(),
    no_wrap: frozenset[int] = frozenset()
) -> None:
    """Tokens of one line `u` (with `<sup>` runs wrapped in SUP_OPEN/SUP_CLOSE, source line breaks as
    SOFT_BREAK); `mk` is the markup of each character of `u`. `emit(cls, raw, canon, lo, hi, script)` is
    called for each token, `lo:hi` the stretch of `u` it stands for (sentinels included). `cut` says `u` is a
    stretch of a line cut out for a second reading: what stood before it is unknown."""
    _LineScan(u, emit, output, rules, cut, printed, no_wrap, mk).run()


def _cjk_punct(ch: str) -> bool:
    """Whether `ch` is a punctuation mark of CJK text (the ideographic and full-width blocks)."""
    block = 0x3000 <= ord(ch) <= 0x303F or 0xFF00 <= ord(ch) <= 0xFFEF
    return block and unicodedata.category(ch).startswith("P")


_INNER = frozenset("-‐‑'’ʼ")     # hyphens and apostrophes


def _put_code(
    u: str,
    i: int,
    put,
    em: frozenset[int] = frozenset(),
    bind=None,
    no_digit_until: list[int] | None = None,
    printed: frozenset[int] = frozenset(),
) -> int | None:
    """ read a Code at `i` (see `quantity.code_at`), putting its components as Words, the
    separators as Syms and the exposed digit runs as Qty. None when there is no Code at `i`, else its end."""
    uc = u.replace("\u2212", "-")  # a minus sign separates the components of a Code like a hyphen (`ϵ−1/2`)
    if em:
        uc = "".join("\u2014" if k in em else ch for k, ch in enumerate(u))
    found = quantity.code_at(uc, i, _code_cluster, no_digit_until=no_digit_until)
    if found is None:
        return None
    end, comps = found
    d = comps[0][1]
    if (
        len(comps) > 1 and u[d] in _MINUS and quantity.exponent_at(u, d) is not None
        and _unit_exponent_dash(u, d, False, d + 1 in printed)
    ):
        # the dash of a unit exponent, by the context before the unit (`mM kg-1`; see disagreements.md D16)
        return None
    at = i
    for a, b, exposed in quantity.code_exposed(u, i, comps):
        if b <= at:
            continue  # inside the Quantity the digit run before it bound (its unit)
        while at < a:
            put(SYM, at, at + 1)
            at += 1
        if exposed:
            # the digit run after a separator is an exposed Number and binds the unit that follows it
            # (glued, or after the one blank of R19) by the ordinary Quantity law, so `RNA/400mL` and `RNA/400
            # mL` are one reading
            bound = bind(a) if bind is not None and a > i else None
            if bound is not None and bound > b:
                put(QTY, a, bound, canon=qty_canon(u[a:bound]))
                at = bound
                end = max(end, bound)
                continue
            put(QTY, a, b, canon=qty_canon(u[a:b]))
        else:
            put(WORD, a, b)
        at = b
    return end


_IDENTIFIER = regex.compile(r"0[xX][0-9A-Fa-f]+|[48]K")


def _word_start(u: str, i: int) -> bool:
    c = u[i]
    return _is_letter(c) or _is_digit(c)


def _word_end(u: str, i: int) -> int:
    """The end of the run of letters, digits and marks from `i` (digits keep their separators when between
    two digits)."""
    n, j = len(u), i
    while j < n:
        c = u[j]
        if _glues(c) or (_is_letter(c) and script_class(c) == SPACED):
            j += 1
        elif c in _JOINERS and j > i and j + 1 < n and _glues(u[j + 1]):
            j += 1
        elif c in _INNER and j > i and _spaced_letter(u, j - 1) and _spaced_letter(u, j + 1):
            j += 1
        elif c in _DECIMAL_POINTS and j > i and _is_digit(u[j - 1]) and j + 1 < n and _is_digit(u[j + 1]):
            j += 1
        else:
            break
    return j


def _word_run(u: str, i: int, boundary: set[int], cut: frozenset[int] = frozenset()) -> tuple[int, str]:
    """The Word starting at `i`: in a spaced script a run of letters, digits and marks; in any other script
    one cluster. Returns its end and, for a one-cluster Word, the script class."""
    n = len(u)
    c = u[i]
    if _is_letter(c) and script_class(c) != SPACED:
        j = i + 1
        while j < n and j not in boundary:
            j += 1
        return j, script_class(c)
    j = i
    while j < n:
        d = u[j]
        if _is_letter(d) and script_class(d) != SPACED:
            break
        if _is_letter(d) or _is_digit(d) or _is_mark(d):
            j += 1
        elif d in _JOINERS and j > i and j + 1 < n and (_is_letter(u[j + 1]) or _is_digit(u[j + 1])):
            j += 1
        elif d in _INNER and j not in cut and j > i and _spaced_letter(u, j - 1) and _spaced_letter(u, j + 1):
            j += 1           # a hyphen or apostrophe between two letters stays in the word
        elif (
            d in _DECIMAL_POINTS
            and j > i
            and _is_digit(u[j - 1])
            and j + 1 < n
            and _is_digit(u[j + 1])
            and any(_is_digit(x) for x in u[i:j])
        ):
            j += 1
        else:
            break
    if j == i:
        j = i + 1
    return j, ""
