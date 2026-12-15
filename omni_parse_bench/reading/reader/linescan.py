"""The reader's line scanner: cuts a line of text into word, symbol, quantity, space and mark tokens,
and reads a code or an identifier run.
"""

import re
import unicodedata


from ...math import quantity
from ..fold import fold_numerals_mapped, has_numeral
from .records import CODE_TEXT, MARK, QTY, SPACE, SYM, WORD, WRAP
from .charscripts import (
    SPACED,
    CLUSTER_RE,
    is_character,
    code_cluster,
    glues,
    is_digit,
    is_letter,
    is_mark,
    last_base,
    spaced_letter,
    script_class,
)
from .tags import SOFT_BREAK, SUP_CLOSE, SUP_OPEN
from .qtyscan import (
    _DATE,
    _DECIMAL_POINTS,
    _FOOTNOTE_ANY,
    _FOOTNOTE_ANY_LENGTH,
    _FOOTNOTE_BRACKET,
    _LEAD_DOTS,
    MINUS_SIGNS,
    _CLOSERS,
    _RAISED_DOTS,
    SIGNS_SET,
    _SIGN_BEFORE,
    SUP_DIGITS,
    _SUP_MARK,
    _SUP_MARK_ANY,
    _date_fields,
    _ends_leader_run,
    _number_before_operator,
    _operand_start,
    _qty_end,
    _spaced_sign,
    _blank_before_binary_pm,
    _spec_sign_ok,
    qty_canon,
)
from .wraps import char_case, wrap_case_ok
from omni_parse_bench.reading.classes import (
    letter_script,
    CJK_CLAUSE_PUNCT,
    DASHES,
    FOOTNOTE_MARKS,
    GROUP_SPACES,
    HYPHENS,
    IDEOGRAPHIC_COMMAS,
    IDEOGRAPHIC_FULL_STOPS,
    PLAIN_SPACES,
    PLUS_MINUS_SIGNS,
    SUPERSCRIPT_DIGITS,
    SCRIPT_SIGN_MAP,
    TIMES_LETTERS,
    WORD_INNER_MARKS,
    WRAP_HYPHENS,
    ZERO_WIDTH_JOINERS,
    is_raised_non_mark_symbols,
)


_DASH_FOLD = str.maketrans(
    dict.fromkeys(DASHES + "\ufe63" + "\uff0d", "-")
)  # the fold writes these "-": signs too


_FULLWIDTH_MARKS = {
    **dict.fromkeys(IDEOGRAPHIC_FULL_STOPS, "."),
    **dict.fromkeys(IDEOGRAPHIC_COMMAS + "，", ","),
}


# R3: U+FF0C folds to `,`; U+3001 and U+FF64 before exactly three digits to `,`; U+3002 to `.`
_FULLWIDTH_COMMA = re.compile(rf"(?<=\d)，(?=\d)|(?<=\d)[{IDEOGRAPHIC_COMMAS}](?=\d{{3}}(?!\d))")
_FULLWIDTH_STOP = re.compile(rf"(?<=\d)[{IDEOGRAPHIC_FULL_STOPS}](?=\d)")


# a full stop between digits is a decimal point; a comma between digits is a thousands separator only before
# exactly three digits (`1，234`), else it is a list comma that the fold spaces (`1。13，3。99`)
_FULLWIDTH_BETWEEN_DIGITS = re.compile(
    rf"(?<=\d)(?:[{IDEOGRAPHIC_FULL_STOPS}](?=\d)"
    rf"|[{re.escape('\uff0c' + IDEOGRAPHIC_COMMAS)}](?=\d{{3}}(?!\d)))"
)


_WIDTH_FOLD = {
    c: k
    for c in [*range(0xFF01, 0xFF5F), *range(0xFFE0, 0xFFEF)]
    if len(k := unicodedata.normalize("NFKC", chr(c))) == 1
    and k != chr(c)
    and not chr(c).isalnum()  # (digits and letters keep their spelling)
    and chr(c) not in CJK_CLAUSE_PUNCT  # (CJK punctuation: `fullwidth_marks`)
}


GLUED_MARKS = frozenset(FOOTNOTE_MARKS)


def _ends_a_word(ch: str) -> bool:
    """Whether `ch` can end a word a mark is glued to: a letter or digit, a combining mark (a virama, a vowel
    sign) or a joiner (U+200D, U+200C) that a script writes inside its words."""
    return ch.isalnum() or ch in ZERO_WIDTH_JOINERS or unicodedata.category(ch) in ("Mn", "Mc")


class _LineScan:
    """The scan of one line `u` by `tokenize_line`: the line as the scan reads it (dash and full-width folds
    applied), the rules in force as flags, and the state the phases of the scan share (`mark_end`, `op_end`,
    `last_end`, `chain_to`, `last`, `neg_at`)."""

    def __init__(
        self, u, emit, output, rules, cut, printed, no_wrap, mk=None, before="", no_inner=frozenset()
    ) -> None:
        self.mk = mk
        self.before = before  # the character just before a cut stretch (`cut`), else ""
        # (the dash variants, em dash too, are Code separators)
        self.em: frozenset[int] = frozenset()
        # an enclosed numeral is the plain number it writes to the scan (`58 ± ③` reads as `58 ± 3`): the line
        # is scanned with each numeral folded, and a token's stretch is mapped back to the raw line
        self.src: list[int] | None = None
        self.pad: list[int] = []
        if has_numeral(u, forms=True):
            u, self.src, self.pad = fold_numerals_mapped(u, signs=False, forms=True)
            if printed or no_wrap or no_inner:
                printed = frozenset(e for e, r in enumerate(self.src) if r in printed)
                no_wrap = frozenset(e for e, r in enumerate(self.src) if r in no_wrap)
                no_inner = frozenset(e for e, r in enumerate(self.src) if r in no_inner)
        # as written: the dash fold below makes an em dash a `-`, but it never was a line-break hyphen
        self.u0 = u
        if "dash_signs" in rules:
            u = u.translate(_DASH_FOLD)  # one character for one: the stretches of `u` stay where they are
        if "quantity_spec" in rules:
            # a width variant is its ASCII or narrow form before any scan reads it (one character for one:
            # `＄５`, `1／2`, `￥500`): the order of the folds, not a list of the symbols a scan knows
            u = u.translate(_WIDTH_FOLD)
        if "fullwidth_marks" in rules:
            if "quantity_spec" in rules:
                u = _FULLWIDTH_STOP.sub(".", _FULLWIDTH_COMMA.sub(",", u))  # one character for one
            else:
                u = _FULLWIDTH_BETWEEN_DIGITS.sub(lambda m: _FULLWIDTH_MARKS[m[0]], u)
        self.u, self.emit, self.output, self.rules = u, emit, output, rules
        self.cut, self.printed, self.no_wrap, self.no_inner = cut, printed, no_wrap, no_inner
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
        starts = [m.start() for m in CLUSTER_RE.finditer(u)]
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
        """Where the Quantity of the digit run at `a` ends, symbol included (the ordinary law), or None."""
        u = self.u
        if a in self.printed:
            return None  # a digit that was printed as a superscript glyph belongs to its exponent
        return _qty_end(
            u,
            a,
            False,
            self.sup_exp,
            False,
            self.dot,
            self.spaced_suffix,
            False,
            self.spaced_unit,
            self.spec,
            slash_bounds="slash_bounds" in self.rules,
        )[0]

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
        if j >= 0 and spec and is_mark(u[j]):
            b = j
            while b > 0 and is_mark(u[b]):
                b -= 1
            if is_letter(u[b]) and script_class(u[b]) != SPACED:
                # marks of an unspaced script's letter do not glue a digit (Khmer ទី១)
                return False
        return j >= 0 and glues(u[j])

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
            if is_character(u, i - 1) and is_character(u, j) and "space_charged" not in rules:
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
            after_digit = i > 0 and is_digit(u[i - 1])
            m = (_SUP_MARK_ANY if "marks_any" in self.rules else _SUP_MARK).match(u, i)
            if m is not None and "marks_any" in self.rules and is_raised_non_mark_symbols(m[0][1:-1]):
                m = None
            # a raised run with no digit (`1.57<sup>***</sup>`) is no exponent: it is a Mark after a
            # number too
            if m is not None and (
                not after_digit
                or not sup_exp
                or ("space_charged" in self.rules and not any(is_digit(ch) for ch in m[0]))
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
        if "marks_any" in rules:
            pattern = _FOOTNOTE_ANY_LENGTH
        if c == "[" and (m := pattern.match(u, i)):
            if self._in_code(i):
                return None  # a bracketed list in code is a value (`[1, 832, 3, 3]`), not a citation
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
            and c in WRAP_HYPHENS
            and u0[i] in WRAP_HYPHENS
            and i not in no_wrap
            and i > 0
            and (is_letter(u[i - 1]) or (spec and is_mark(u[i - 1])))
            and i + 1 < n
            and u[i + 1] == SOFT_BREAK
        ):
            j = i + 1
            while j < n and (u[j].isspace() or u[j] == SOFT_BREAK):
                j += 1
            if (
                j < n
                and is_letter(u[j])
                and (u[j].islower() if not spec else wrap_case_ok(u[j], last_base(u, i)))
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
            and c in HYPHENS
            and u0[i] in HYPHENS
            and i not in no_wrap
            and i > 0
            and (is_letter(u[i - 1]) or is_mark(u[i - 1]))
            and i + 1 < n
            and u[i + 1] in GROUP_SPACES
        ):
            j = i + 1
            while j < n and u[j] in GROUP_SPACES:
                j += 1
            same = (
                not spec
                or j >= n
                or (
                    char_case(u[j : j + 1]) == char_case(last_base(u, i)) != "title"
                    and letter_script(u[j]) == letter_script(last_base(u, i))
                )
            )  # `foo- Bar` and `foo- β` are no flat wrap
            if j < n and is_letter(u[j]) and same:
                self.put(WRAP, i, j, raw=c + " ", canon=c + " ")  # a trailing space: a break on one line
                return j
        return None

    def _scan_sup_mark(self, i: int) -> int | None:
        """A superscript-glyph footnote mark: the end of what it reads at `i`, or None when it is not here."""
        u, n, spec = self.u, self.n, self.spec
        c = u[i]
        if (
            spec
            and c in SUP_DIGITS
            and (
                i == 0
                or u[i - 1].isspace()
                or u[i - 1] == SOFT_BREAK
                # (`marks_any`: a raised glyph run after its host is a mark too, but not an exponent: no sign)
                or (
                    "marks_any" in self.rules
                    and not is_digit(u[i - 1])
                    and u[i - 1] not in SUP_DIGITS
                    and u[i - 1] not in SCRIPT_SIGN_MAP
                )
            )
        ):
            j = i + 1
            while j < n and u[j] in SUP_DIGITS:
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
        if not (_ends_a_word(u[i - 1]) and u[i - 1] != SOFT_BREAK):
            return None
        j = i
        while j < n and j - i < 3 and u[j] in GLUED_MARKS:
            j += 1
        if j < n and (u[j].isalnum() or u[j] in GLUED_MARKS):
            return None
        self.put(MARK, i, j)
        return j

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
            self.spec,
        )
        c = u[i]
        if spec and _ends_leader_run(u, i):
            return None  # the last character of a leader run (`-----5`, `.....5`) is no sign or decimal point
        # a quantity
        sign_ok = True
        if c in SIGNS_SET:
            j = i - 1
            while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
                j -= 1
            if j >= 0 and "quantity_spec" in rules:
                sign_ok = _spec_sign_ok(u, j)
            elif j < 0 and cut and self.before and "quantity_spec" in rules:
                sign_ok = _spec_sign_ok(self.before, 0)  # a dash glued to a digit is no sign
            elif j >= 0:
                p = u[j]
                sign_ok = (
                    p.isspace()
                    or p == SOFT_BREAK
                    or p in _SIGN_BEFORE
                    or (script_class(p) != SPACED and is_letter(p))
                    or unicodedata.category(p) in ("Ps", "Pi")
                    or _cjk_punct(p)  # `。-2023`: a sign after the full stop of a CJK text
                    or (p in ")]}!?" or (p == "." and not (j >= 1 and is_digit(u[j - 1]))))  # `end.-5`
                    # `3.2x-1.5`: the x is an operator
                    or (p in TIMES_LETTERS and _number_before_operator(u, j, False, spec))
                )
        if spec and i == self.mark_end and c in SIGNS_SET:
            sign_ok = True  # F: a sign glued after a footnote mark is a sign
        if c in SIGNS_SET and i > 0 and u[i - 1] == SUP_OPEN:
            sign_ok = True  # an explicit `<sup>−1</sup>` starts with its own sign
        if sign_ok and spec and c in PLUS_MINUS_SIGNS and _blank_before_binary_pm(u, i):
            sign_ok = False  # N1: `2.14 ±0.14` is `2.14±0.14`
        # SS1: a sign, exactly one blank and a Number is a Sign when nothing stands to its left that it could
        # operate on
        # U2 otherwise: a dash with a space after it is no sign
        spaced_ok = bool(
            spec and c in SIGNS_SET and _spaced_sign(u, i, dot, "in_cell" in rules, "separator_dash" in rules)
        )
        starts_number = (
            is_digit(c)
            or unicodedata.category(c) == "Sc"
            or c in SIGNS_SET
            # a raised dot after a letter or a closing bracket (`太原·2020`, `(a)·1`) is a separator,
            # no decimal point
            or (
                dot
                and c in _LEAD_DOTS
                and i + 1 < n
                and is_digit(u[i + 1])
                and not (
                    c in _RAISED_DOTS
                    and i >= 1
                    and (is_letter(u[i - 1]) or is_mark(u[i - 1]) or u[i - 1] in _CLOSERS)
                )
            )
        )
        # `K-1s`, `B-7s`: the figure after a hyphen that follows a letter is the tail of a code, so the
        # unit-like letters glued to it are the next word (`M-1s-1` is read where the dash is an exponent)
        code_tail = (
            across_sup
            and unit_dash
            and is_digit(c)
            and i >= 2
            and u[i - 1] in MINUS_SIGNS
            and is_letter(u[i - 2])
        )
        if (
            spec
            and (c in SIGNS_SET or unicodedata.category(c) == "Sc")
            and i + 1 < n
            and not self.prev_glues(i)
        ):
            dm = _DATE.match(u, i + 1)
            if dm and _date_fields(dm) and not (dm.end() < n and glues(u[dm.end()])):
                # a date is an unsigned atom; a sign or currency sign beside it is a Sym
                self.put(SYM, i, i + 1)
                return i + 1
        if starts_number and (
            c in SIGNS_SET
            or not self.prev_glues(i)
            or i == self.op_end
            or (spec and unicodedata.category(c) == "Sc")
        ):
            end, core = _qty_end(
                u,
                i,
                sign_ok,
                sup_exp,
                spaced_ok,
                dot,
                spaced_suffix,
                (across_sup and i == self.neg_at) or code_tail,
                spaced_unit,
                "quantity_spec" in rules,
                slash_bounds="slash_bounds" in rules,
            )
            if (
                end is not None
                and spec
                and is_digit(c)
                and end < n
                and u[end] == "_"
                and (e := self.put_code(u, i, em))
            ):
                self.last_end = e  # a number glued to `_` is the start of a Code (`5501_5506del`)
                return e
            if end is not None and (
                end in boundary
                or end == n
                or u[end] in (SUP_OPEN, SUP_CLOSE)
                or code_tail
                or (across_sup and i == self.neg_at)
            ):
                raw = u[i:end]
                if (
                    spec
                    and end > core
                    and unicodedata.category(raw[-1]) == "Sc"
                    and not unicodedata.category(raw[0]) == "Sc"
                ):
                    # a currency sign after the number reads as the sign before it
                    k = 1 if raw[0] in SIGNS_SET else 0
                    raw = raw[:k] + raw[-1] + raw[k:-1].rstrip(PLAIN_SPACES)
                self.put(QTY, i, end, canon=("-" if i == self.neg_at else "") + qty_canon(raw))
                self.last_end = end
                return end
            if end is None and spec and is_digit(c) and (e := self.put_code(u, i, em)):
                self.last_end = e
                return e
            if (
                end is None
                and spec
                and unicodedata.category(c) == "Sc"
                and core > i + 1
                and (is_digit(u[i + 1]) or (u[i + 1] in SIGNS_SET and is_digit(u[i + 2 : i + 3] or " ")))
            ):
                # `$30price`, `$+2KG`: the currency and its number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and spec and is_digit(c) and core > i:
                # no Code (a separator inside): the number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and core > i and (is_digit(c) or (c in SIGNS_SET and sign_ok and core > i + 1)):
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
            spec
            and c in TIMES_LETTERS
            and self.last == QTY
            and self.last_end == i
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
        if (
            spec
            and (is_letter(c) or c == "_")
            and not (c in TIMES_LETTERS and _number_before_operator(u, i))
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
                u,
                i,
                boundary,
                self.no_inner if "space_charged" in self.rules else frozenset(),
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
            self._scan_sup_mark,
            self._scan_glued_mark,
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


def tokenize_line(
    u: str,
    mk: list[frozenset[str]],
    emit,
    *,
    output: bool,
    rules: frozenset[str],
    cut: bool = False,
    printed: frozenset[int] = frozenset(),
    no_wrap: frozenset[int] = frozenset(),
    no_inner: frozenset[int] = frozenset(),
    before: str = "",
) -> None:
    """Tokens of one line `u` (with `<sup>` runs wrapped in SUP_OPEN/SUP_CLOSE, source line breaks as
    SOFT_BREAK); `mk` is the markup of each character of `u`. `emit(cls, raw, canon, lo, hi, script)` is
    called for each token, `lo:hi` the stretch of `u` it stands for (sentinels included). `cut` says `u` is a
    stretch of a line cut out for a second reading: what stood before it is unknown."""
    _LineScan(u, emit, output, rules, cut, printed, no_wrap, mk, before, no_inner).run()


def _cjk_punct(ch: str) -> bool:
    """Whether `ch` is a punctuation mark of CJK text (the ideographic and full-width blocks)."""
    block = 0x3000 <= ord(ch) <= 0x303F or 0xFF00 <= ord(ch) <= 0xFFEF
    return block and unicodedata.category(ch).startswith("P")


def _put_code(
    u: str,
    i: int,
    put,
    em: frozenset[int] = frozenset(),
    bind=None,
    no_digit_until: list[int] | None = None,
    printed: frozenset[int] = frozenset(),
) -> int | None:
    """read a Code at `i` (see `quantity.code_at`), putting its components as Words, the
    separators as Syms and the exposed digit runs as Qty. None when there is no Code at `i`, else its end."""
    uc = u.replace("\u2212", "-")  # a minus sign separates the components of a Code like a hyphen (`ϵ−1/2`)
    if em:
        uc = "".join("\u2014" if k in em else ch for k, ch in enumerate(u))
    found = quantity.code_at(uc, i, code_cluster, no_digit_until=no_digit_until)
    if found is None:
        return None
    end, comps = found
    at = i
    for a, b, exposed in quantity.code_exposed(u, i, comps):
        if b <= at:
            continue  # inside the Quantity the digit run before it bound (its unit)
        raised_tail = at > a and all(ch in SUPERSCRIPT_DIGITS for ch in u[at:b])
        a = max(a, at)  # a bound Quantity may reach into this component: only its unconsumed tail is read
        # the sign of a raised glyph run (`kg⁻¹`, a typed `kg^{-1}`) is part of its one signed atom, as the
        # `-1` of `<sup>-1</sup>` is: its dash is no Sym of its own
        signed = exposed and a - 1 >= at and a - 1 in printed and u[a - 1] in MINUS_SIGNS
        while at < a - signed:
            put(SYM, at, at + 1)
            at += 1
        if signed:
            put(QTY, a - 1, b, canon="-" + qty_canon(u[a:b]))
        elif exposed:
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
        elif (
            a == i + 2
            and u[a - 1] in MINUS_SIGNS
            and is_letter(u[a - 2])
            and b - a == 2
            and u[a].isdecimal()
            and u[a + 1].isalpha()
            and (
                (b < end and u[b] in MINUS_SIGNS) or (b == end and u[a - 2].isupper() and u[a + 1].islower())
            )
        ):
            # `M-1s-1`, `K-1s`, `M-1s`: 1-digit exponent after `<1-letter>-` followed by a 1-letter unit
            put(QTY, a, a + 1, canon=qty_canon(u[a : a + 1]))
            put(WORD, a + 1, b)
        elif raised_tail:
            put(
                SYM, a, b
            )  # the raised glyphs after a bound Quantity are its Sym, as after any Quantity (`7/1/13²`)
        else:
            put(WORD, a, b)
        at = b
    return end


def _word_start(u: str, i: int) -> bool:
    c = u[i]
    return is_letter(c) or is_digit(c)


def _word_end(u: str, i: int) -> int:
    """The end of the run of letters, digits and marks from `i` (digits keep their separators when between
    two digits)."""
    n, j = len(u), i
    while j < n:
        c = u[j]
        if glues(c) or (is_letter(c) and script_class(c) == SPACED):
            j += 1
        elif c in ZERO_WIDTH_JOINERS and j > i and j + 1 < n and glues(u[j + 1]):
            j += 1
        elif c in WORD_INNER_MARKS and j > i and spaced_letter(u, j - 1) and spaced_letter(u, j + 1):
            j += 1
        elif c in _DECIMAL_POINTS and j > i and is_digit(u[j - 1]) and j + 1 < n and is_digit(u[j + 1]):
            j += 1
        else:
            break
    return j


def _word_run(u: str, i: int, boundary: set[int], cut: frozenset[int] = frozenset()) -> tuple[int, str]:
    """The Word starting at `i`: in a spaced script a run of letters, digits and marks; in any other script
    one cluster. Returns its end and, for a one-cluster Word, the script class."""
    n = len(u)
    c = u[i]
    if is_letter(c) and script_class(c) != SPACED:
        j = i + 1
        while j < n and j not in boundary:
            j += 1
        return j, script_class(c)
    j = i
    while j < n:
        d = u[j]
        if is_letter(d) and script_class(d) != SPACED:
            break
        if is_letter(d) or is_digit(d) or is_mark(d):
            j += 1
        elif d in ZERO_WIDTH_JOINERS and j > i and j + 1 < n and (is_letter(u[j + 1]) or is_digit(u[j + 1])):
            j += 1
        elif (
            d in WORD_INNER_MARKS
            and j not in cut
            and j > i
            and spaced_letter(u, j - 1)
            and spaced_letter(u, j + 1)
        ):
            j += 1  # a hyphen or apostrophe between two letters stays in the word
        elif (
            d in _DECIMAL_POINTS
            and j > i
            and is_digit(u[j - 1])
            and j + 1 < n
            and is_digit(u[j + 1])
            and any(is_digit(x) for x in u[i:j])
        ):
            j += 1
        else:
            break
    if j == i:
        j = i + 1
    return j, ""
