"""The reader's line scanner: cuts a line of text into word, symbol, quantity, space and mark tokens,
and reads a code or an identifier run.
"""

from array import array
from omni_parse_bench.reading.classes import (
    HYPHEN_MINUS,
    BOX_OPENER,
    CJK_MAGNITUDES,
    MATH_SPACE_QUAD,
    READER_FULLWIDTH_COMMA_RE,
    READER_FORMAT_COMBINING_CATEGORIES,
    READER_NONSPACING_SPACING_CATEGORIES,
    SUP_MINUS,
    SUPERSCRIPT_SIGNS,
    fraction_parts,
    is_closing_bracket,
    is_currency_symbol,
)


from .. import quantity
from .. import caps, leaders
from ..fold import fold_numerals_mapped, has_numeral
from .records import CODE_TEXT, MARK, QTY, SPACE, SYM, WORD, WRAP
from ..classes import (
    glues,
    SPACE_CHAR,
    SPACED,
    code_cluster,
    digit_zero,
    is_base_letter as is_letter,
    is_decimal_digit as is_digit,
    is_mark,
    last_base,
    script_class,
    spaced_letter,
)
from .tags import (
    MATH_FOLD_TAG,
    MATH_SEG_TAG,
    Scan,
    close_of,
    concat,
    is_blank,
    is_close,
    is_edge,
    is_open,
    plain,
    rstrip,
    soft_at,
)
from .qtyscan import (
    left_of_raised,
    inner_script_run,
    SLASH_CHAIN,
    FOOTNOTE_ANY,
    FOOTNOTE_ANY_LENGTH,
    MINUS_SIGNS,
    SIGNS_SET,
    SUP_DIGITS,
    sup_mark,
    sup_mark_any,
    is_short_letter_run,
    ends_leader_run,
    number_before_operator,
    operand_start,
    qty_end,
    spaced_sign,
    pm_after_value,
    spec_sign_ok,
    qty_canon,
)
from .wraps import wrap_case_ok
from omni_parse_bench.reading.fold import bracket_box_at, width as fold_width
from omni_parse_bench.reading.classes import (
    ABBREVIATION_STOP,
    CHECKBOX_KEY,
    DECIMAL_AND_DIGIT_MARKS,
    EM_DASH,
    FULLWIDTH_HYPHEN_MINUS,
    MINUS_SIGN,
    OPERATOR_BOXES,
    SMALL_HYPHEN_MINUS,
    LEAD_DOTS,
    DAGGERS,
    DASHES,
    FOOTNOTE_MARKS,
    GROUP_SPACES,
    HYPHENS,
    PLUS_MINUS_SIGNS,
    RAISED_EXPONENT_SIGNS,
    SLASHES,
    FRACTION_SLASH_CHAR,
    SPACING_ACCENTS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    TIMES_LETTERS,
    WORD_INNER_MARKS,
    WRAP_HYPHENS,
    ZERO_WIDTH_JOINERS,
    is_raised_non_mark_symbols,
    script_digit_plain,
)
from omni_parse_bench.reading import ucd


# a quantity whose currency sign was written after the number (`7$`, canon `$7`): its token markup says so
SIGN_AFTER_TAGS = frozenset({"sign_after"})


_DASH_FOLD = str.maketrans(
    dict.fromkeys(DASHES + SMALL_HYPHEN_MINUS + FULLWIDTH_HYPHEN_MINUS, "-")
)  # the fold writes these "-": signs too


_FULLWIDTH_COMMA = READER_FULLWIDTH_COMMA_RE


_SUP_SIGNS = frozenset(SUPERSCRIPT_SIGNS)
_DAGGERS = frozenset(DAGGERS)
GLUED_MARKS = frozenset(FOOTNOTE_MARKS)


def _ends_a_word(ch: str) -> bool:
    """Whether `ch` can end a word a mark is glued to: a letter or digit, a combining mark (a virama, a vowel
    sign) or a joiner (U+200D, U+200C) that a script writes inside its words."""
    return (
        ucd.isalnum(ch)
        or ch in ZERO_WIDTH_JOINERS
        or ucd.category(ch) in READER_NONSPACING_SPACING_CATEGORIES
    )


def _cluster_boundaries(u: str):
    n = len(u)
    boundary = _Offsets(n)
    following = array("q", [n]) * (n + 1)
    last = -1
    for m in ucd.cluster_spans(u):
        a = m.start()
        boundary.add(a)
        if last >= 0:
            following[last:a] = array("q", [a]) * (a - last)
        last = a
    if last >= 0:
        following[last:n] = array("q", [n]) * (n - last)
    return boundary, following


_SUP_DIGIT_INDEX = {ch: str(idx) for idx, ch in enumerate(SUPERSCRIPT_DIGITS)}
_SUB_DIGIT_INDEX = {ch: str(idx) for idx, ch in enumerate(SUBSCRIPT_DIGITS)}
_PAIR = 2


def nfc_mapped(
    u: str,
    soft: frozenset[int],
    opens: frozenset[int],
    closes: frozenset[int],
) -> tuple[str, list[int], list[int]] | None:
    """NFC-compose `u` cluster by cluster without crossing `Scan` edges or `MATH_SPACE_QUAD` (U+2001).
    Returns `(u_nfc, src, src_end)` mapping each NFC character back to its `[src[i], src_end[i])` span in
    `u`, or `None` when `u` is already NFC."""
    if u.isascii():
        return None
    if ucd.normalize("NFC", u) == u:
        return None
    cuts = [q for p in (soft | opens | closes) for q in (p, p + 1) if 0 < q < len(u)]
    for i, ch in enumerate(u):
        if ch == MATH_SPACE_QUAD:
            if i > 0:
                cuts.append(i)
            if i + 1 < len(u):
                cuts.append(i + 1)
    cuts = sorted(set(cuts))
    bounds = [0, *cuts, len(u)]
    out: list[str] = []
    src: list[int] = []
    src_end: list[int] = []
    changed = False
    for start, stop in zip(bounds, bounds[1:], strict=False):
        seg = u[start:stop]
        if seg == MATH_SPACE_QUAD or seg.isascii():
            out.append(seg)
            src.extend(range(start, stop))
            src_end.extend(range(start + 1, stop + 1))
            continue
        for m in ucd.cluster_spans(seg):
            a, b = m.span()
            cl = seg[a:b]
            if cl.isascii():
                out.append(cl)
                src.extend(range(start + a, start + b))
                src_end.extend(range(start + a + 1, start + b + 1))
                continue
            cl_nfc = ucd.normalize("NFC", cl)
            if cl_nfc == cl:
                out.append(cl)
                src.extend(range(start + a, start + b))
                src_end.extend(range(start + a + 1, start + b + 1))
            else:
                changed = True
                # Trim unchanged common prefix/suffix so non-letter bases (digits, spaces,
                # brackets, superscripts, fractions, daggers, dots, folded enclosed numerals)
                # keep exact 1-to-1 spans and never overlap when split from reordered marks.
                p = 0
                lim = min(len(cl), len(cl_nfc))
                while p < lim and cl[p] == cl_nfc[p]:
                    p += 1
                s = 0
                while s < lim - p and cl[len(cl) - 1 - s] == cl_nfc[len(cl_nfc) - 1 - s]:
                    s += 1
                out.append(cl_nfc)
                mid_len = len(cl_nfc) - p - s
                if mid_len <= 0:
                    src.extend([start + a] * len(cl_nfc))
                    src_end.extend([start + b] * len(cl_nfc))
                else:
                    if p:
                        src.extend(range(start + a, start + a + p))
                        src_end.extend(range(start + a + 1, start + a + p + 1))
                    src.extend([start + a + p] * mid_len)
                    src_end.extend([start + b - s] * mid_len)
                    if s:
                        src.extend(range(start + b - s, start + b))
                        src_end.extend(range(start + b - s + 1, start + b + 1))
    if not changed:
        return None
    return "".join(out), src, src_end


class _LineScan:
    """The scan of one line `u` by `tokenize_line`: the line as the scan reads it (dash and full-width folds
    applied), and the state the phases of the scan share (`mark_end`, `op_end`,
    `last_end`, `chain_to`, `last`, `neg_at`)."""

    def __init__(
        self,
        u,
        emit,
        cut,
        printed,
        no_wrap,
        mk=None,
        before="",
        no_inner=frozenset(),
        opt_spans: list[tuple[int, int]] | None = None,
    ) -> None:
        self.mk = mk
        self.opt_spans = opt_spans
        self.before = before  # the character just before a cut stretch (`cut`), else ""
        # (the dash variants, em dash too, are Code separators)
        self.em: frozenset[int] = frozenset()
        # an enclosed numeral is the plain number it writes to the scan (`58 ± ③` reads as `58 ± 3`): the line
        # is scanned with each numeral folded, and a token's stretch is mapped back to the raw line
        self.src: list[int] | None = None
        self.src_end: list[int] | None = None
        self.pad: list[int] = []
        # (the folds below return plain strings: the flagged positions go back on)
        if isinstance(u, Scan):
            soft, opens, closes = u.soft, u.opens, u.closes
        else:
            soft = opens = closes = frozenset()
        self.orig_u = u
        if has_numeral(u, forms=True):
            u, self.src, self.pad = fold_numerals_mapped(u, forms=True)
            soft, opens, closes = (
                frozenset(e for e, r in enumerate(self.src) if r in held) for held in (soft, opens, closes)
            )
            if printed or no_wrap or no_inner:
                printed = frozenset(e for e, r in enumerate(self.src) if r in printed)
                no_wrap = frozenset(e for e, r in enumerate(self.src) if r in no_wrap)
                no_inner = frozenset(e for e, r in enumerate(self.src) if r in no_inner)
        if (nfc := nfc_mapped(u, soft, opens, closes)) is not None:
            u, nfc_src, nfc_end = nfc
            if self.src is not None:
                old_src, old_pad = self.src, self.pad
                self.src = [old_src[r] for r in nfc_src]
                self.src_end = [old_src[e - 1] + 1 for e in nfc_end]
                self.pad = [
                    0 if (e - r > 1 and old_src[r] != old_src[e - 1]) else old_pad[r]
                    for r, e in zip(nfc_src, nfc_end, strict=True)
                ]
            else:
                self.src = nfc_src
                self.src_end = nfc_end
                self.pad = [0] * len(u)
            soft, opens, closes = (
                frozenset(e for e, r in enumerate(nfc_src) if r in held) for held in (soft, opens, closes)
            )
            if printed or no_wrap or no_inner:
                printed = frozenset(e for e, r in enumerate(nfc_src) if r in printed)
                no_wrap = frozenset(e for e, r in enumerate(nfc_src) if r in no_wrap)
                no_inner = frozenset(e for e, r in enumerate(nfc_src) if r in no_inner)
        # as written: the dash fold below makes an em dash a `-`, but it never was a line-break hyphen
        self.u0 = Scan(u, soft, opens, closes)
        u = u.translate(_DASH_FOLD)  # one character for one: the stretches of `u` stay where they are
        # a width variant is its ASCII or narrow form before any scan reads it (`＄５`, `1／2`, `￥500`)
        u = fold_width(u)
        u = _FULLWIDTH_COMMA.sub(",", u)  # one character for one (， = ,; 。/、/､/﹑ stay distinct)
        self.u, self.emit = Scan(u, soft, opens, closes), emit
        self.cut, self.printed, self.no_wrap, self.no_inner = cut, printed, no_wrap, no_inner
        # no-Code suffix bound from quantity.code_at; this scan moves left to right
        self.code_no_digit_until = [0]
        self.n = len(u)
        self.sup_exp = True
        self.dot = True
        self.spaced_suffix = True
        self.spaced_unit = True
        self.wrap_flat = True
        self.across_sup = True
        self.unit_dash = True
        self.boundary, self.following = _cluster_boundaries(u)
        self.spec = True
        self.mark_end = -1
        # End offset in `u` of an optional mark site; tokens keep Word/Qty classes and carry `opt_mark`.
        self.opt_mark_end = -1
        self.op_end = -1
        self.system_edge = -1
        self.last_end = -1
        self.chain_to = 0
        self.last = ""
        self.neg_at = -1

    def bind(self, a: int) -> int | None:
        """Where the Quantity of the digit run at `a` ends, symbol included (the ordinary law), or None."""
        u = self.u
        if a in self.printed:
            return None  # a digit that was printed as a superscript glyph belongs to its exponent
        return qty_end(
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
            slash_bounds=True,
        )[0]

    def put_code(self, u: str, i: int, em: frozenset[int]) -> int | None:
        return _put_code(u, i, self.put, em, self.bind, self.code_no_digit_until, self.printed)

    def prev_glues(self, k: int) -> bool:
        """Whether the character before `k` makes a number there part of a Word: spaced letter, digit, mark"""
        u, spec = self.u, self.spec
        if k == self.mark_end:
            return False  # F: a footnote mark is no digit of the number that follows it
        j = k - 1
        while j >= 0 and is_edge(u, j):
            j -= 1
        if j < k - 1 and j >= 0 and u[k] in LEAD_DOTS and is_digit(u[j]):
            return False  # (a script digit run ends before a point)
        if j >= 0 and spec and is_mark(u[j]):
            b = j
            while b > 0 and is_mark(u[b]):
                b -= 1
            if is_letter(u[b]) and script_class(u[b]) != SPACED:
                # marks of an unspaced script's letter do not glue a digit (Khmer ទី១)
                return False
        if (
            j >= 0
            and k < len(u)
            and is_digit(u[j])
            and is_digit(u[k])
            and digit_zero(u[j]) != digit_zero(u[k])
        ):
            return False  # a change of digit system is a token edge
        return j >= 0 and glues(u[j])

    def put(
        self,
        cls: str,
        lo: int,
        hi: int,
        canon: str | None = None,
        script: str = "",
        raw: str | None = None,
        tags: frozenset[str] = frozenset(),
    ):
        raw_lo = lo
        folded = raw if raw is not None else plain(self.u[lo:hi])
        canon = folded if canon is None else canon
        if self.src is not None:
            whole = hi > lo and len(set(self.pad[lo:hi])) == 1
            side = self.pad[lo] if whole else 0
            if side:
                # what the fold adds beside a numeral (a blank, the dot or brackets of a form) is no
                # part of the line: it stands at the numeral's edge
                lo = hi = self.src[lo] + (side > 0)
            else:
                start_src = self.src[lo] + (self.pad[lo] > 0) if hi > lo else self.src[lo]
                if hi > lo and self.pad[hi - 1] < 0:
                    end_src = self.src[hi - 1]
                elif hi > lo:
                    end_src = (
                        self.src_end[hi - 1]
                        if self.src_end is not None
                        else self.src[hi - 1] + 1
                    )
                else:
                    end_src = start_src
                lo, hi = start_src, max(start_src, end_src)
        text = plain(self.orig_u[lo:hi]) if raw is None and cls != SPACE and hi > lo else folded
        if self.opt_spans is not None and raw_lo < self.opt_mark_end:
            self.opt_spans.append((lo, hi))
        if tags:
            self.emit(cls, text, canon, lo, hi, script)
            if self.mk is not None:
                for k in range(lo, hi):
                    if 0 <= k < len(self.mk):
                        self.mk[k] = self.mk[k] | tags
        else:
            self.emit(cls, text, canon, lo, hi, script)
        if cls not in (SPACE, MARK):
            self.last = cls

    def _scan_space(self, i: int) -> int | None:
        """White space: the end of what it reads at `i`, or None when it is not here."""
        u, n = self.u, self.n
        c = u[i]
        # white space
        if is_blank(c):
            j = i
            while j < n and is_blank(u[j]):
                j += 1
            canon = u[i:j] if self._in_math_reading(i) else SPACE_CHAR
            self.put(SPACE, i, j, canon=canon, raw=u[i:j])
            return j
        return None

    def _scan_fraction(self, i: int) -> int | None:
        """A fraction written as one: its glyph (`¼`, `⅟16`), about the fraction slash (`1⁄4`, the glyph's
        decomposition and how a stacked one is drawn) or in case digits (`¹/₄`, `<sup>1</sup>/<sub>4</sub>`),
        each one `Qty('1/4')`; the end of what it reads at `i`, or None when no fraction starts here."""
        if not self.spec:
            return None
        if (fp := fraction_parts(self.u[i])) is not None:
            return self._glyph_fraction(i, fp)
        if is_digit(self.u[i]):
            return self._bar_fraction(i)
        return self._case_fraction(i)

    def _glyph_fraction(self, i: int, fp: tuple[str, str]) -> int | None:
        u, n, j = self.u, self.n, i + 1
        if fp[1]:
            k = j
            while k < n and u[k] in CJK_MAGNITUDES:
                k += 1
            self.put(QTY, i, k, canon=f"{fp[0]}/{fp[1]}{u[j:k]}")
            return k
        # (a numerator glyph, `⅟`: the denominator is the digits after it)
        k = j
        while k < n and is_digit(u[k]):
            k += 1
        if k == j or (k + 1 < n and u[k] in LEAD_DOTS and is_digit(u[k + 1])):
            return None
        self.put(QTY, i, k, canon=f"{fp[0]}/{plain(u[j:k])}")
        return k

    def _case_fraction(self, i: int) -> int | None:
        u, n = self.u, self.n
        if not (is_open(u, i) or u[i] in SUP_DIGITS):
            return None
        if is_open(u, i):
            m = sup_mark(u, i)
            if m is None or self._lowered_at(i + 1) or not all(is_digit(ch) for ch in m.body):
                return None
            num, after_num = m.body, m.end
        else:
            k = i
            while k < n and u[k] in SUP_DIGITS:
                k += 1
            num, after_num = "".join(_SUP_DIGIT_INDEX[ch] for ch in u[i:k]), k
        if after_num >= n or u[after_num] not in SLASHES:
            return None
        k = after_num + 1
        if k < n and u[k] in SUBSCRIPT_DIGITS:
            d_lo = k
            while k < n and u[k] in SUBSCRIPT_DIGITS:
                k += 1
            den, end = "".join(_SUB_DIGIT_INDEX[ch] for ch in u[d_lo:k]), k
        else:
            while k < n and is_edge(u, k):
                k += 1
            if k >= n or not self._lowered_at(k) or not is_digit(u[k]):
                return None
            d_lo = k
            while k < n and self._lowered_at(k) and is_digit(u[k]):
                k += 1
            den = u[d_lo:k]
            while k < n and is_edge(u, k):
                k += 1
            end = k
        if not den:
            return None
        self.put(QTY, i, end, canon=f"{fold_width(num)}/{fold_width(den)}")
        return end

    def _bar_fraction(self, i: int) -> int | None:
        u, n = self.u, self.n
        if i and (is_digit(u[i - 1]) or u[i - 1] in DECIMAL_AND_DIGIT_MARKS):
            return None
        k = i
        while k < n and is_digit(u[k]):
            k += 1
        if k >= n or u[k] != FRACTION_SLASH_CHAR:
            return None
        d = k + 1
        end = d
        while end < n and is_digit(u[end]):
            end += 1
        if end == d or (end < n and u[end] in DECIMAL_AND_DIGIT_MARKS):
            return None
        self.put(QTY, i, end, canon=f"{fold_width(u[i:k])}/{fold_width(u[d:end])}")
        return end

    def _scan_sup(self, i: int) -> int | None:
        """A superscript run: the end of what it reads at `i`, or None when it is not here."""
        u, sup_exp, spec = self.u, self.sup_exp, self.spec
        # a sup run: a footnote mark, or an exponent the quantity scan did not take, or plain text
        if is_open(u, i):
            if _glued_raised_end(u, i) is not None:
                return None  # glued before a letter or digit: a cell of that token, no Mark (`_word_run`)
            after_digit = i > 0 and is_digit(u[i - 1])
            if (end := self._raised_run(i)) is not None:
                return end
            m = sup_mark(u, i)
            # a raised run with no digit (`1.57<sup>***</sup>`) is no exponent: it is a Mark after a
            # number too
            if m is not None and (i == 0 or is_blank(u[i - 1])) and not any(ucd.isalnum(ch) for ch in m.body):
                m = None  # a raised symbol run after nothing or a blank is its own token
            if (
                m is not None
                and (_hosted(u, i) or (i == 0 and bool(self.before)) or self._in_math(i - 1))
            ):
                k = i - 1
                while k >= 0 and is_edge(u, k):
                    k -= 1
                prev_ch = u[k] if k >= 0 else self.before[-1:]
                if self._lowered_at(i + 1) and all(is_digit(ch) for ch in m.body):
                    self.put(QTY, i, m.end)
                elif all(is_digit(ch) for ch in m.body):
                    self.put(_script_run_cls(prev_ch), i, m.end)
                elif (
                    len(m.body) >= _PAIR
                    and all(is_digit(ch) for ch in m.body[:-1])
                    and m.body[-1] in SIGNS_SET
                ):
                    self.put(QTY, i, m.end - _PAIR)
                    self.put(SYM, m.end - _PAIR, m.end)
                else:
                    self.put(MARK, i, m.end)
                if spec and (i == 0 or is_blank(u[i - 1])):
                    self.mark_end = m.end
                return m.end
            # Existing `sup_mark_any` site: keep normal Word/Qty tokens and tag them `"opt_mark"`
            # so the site has both readings (as text or skipped) per site.
            if (
                (_hosted(u, i) or self._in_math(i - 1))
                and (m_any := sup_mark_any(u, i)) is not None
                and not is_raised_non_mark_symbols(m_any.body)
                and (
                    not self._lowered_at(i + 1)
                    or (i > 0 and not is_letter(u[i - 1]) and not is_digit(u[i - 1]))
                )  # (only a raised run is an optional mark, except after a symbol)
                # A raised run between a single-letter base and an exponent sign is text, not a footnote mark
                and not (
                    i >= 1
                    and is_letter(u[i - 1])
                    and not (i >= _PAIR and is_letter(u[i - _PAIR]))
                    and m_any.end + 1 < self.n
                    and u[m_any.end] in RAISED_EXPONENT_SIGNS + MINUS_SIGNS
                    and (is_letter(u[m_any.end + 1]) or is_digit(u[m_any.end + 1]))
                )
                and (
                    not after_digit
                    or not sup_exp
                    or (not any(is_digit(ch) for ch in m_any.body))
                )
            ):
                self.opt_mark_end = max(self.opt_mark_end, m_any.end)
            return i + 1
        if is_close(u, i):
            return i + 1
        return None

    def _raised_run(self, i: int) -> int | None:
        """A raised run of digits and signs, at most `caps.MARK_CHARS` long, that ends its word is one token
        (D11 (2)): after a letter, a symbol, a stop or a point a footnote mark (`a⁷`, `Smith¹,²`, `a²⁻³`);
        after a number's last digit its exponent (`10²⁻³`). The end of the run, or None when the run at `i` is
        none of these (glued after, after a blank, lowered, on a maths base, longer, holding a letter, or
        opening with a sign)."""
        u, n = self.u, self.n
        # (adjacent raised pieces draw as one run, `<sup>` and glyphs alike: `x<sup>2</sup>⁻³` is `x²⁻³`)
        end = i
        while end < n:
            if is_open(u, end):
                run = sup_mark_any(u, end)
                if run is None or self._lowered_at(end + 1):
                    break
                end = run.end
            elif u[end] in SUP_DIGITS or (u[end] in _SUP_SIGNS and end + 1 < n and u[end + 1] in SUP_DIGITS):
                end += 1
            else:
                break
        if end == i or (end < n and (is_letter(u[end]) or is_digit(u[end]))):
            return None
        if not _hosted(u, i) or self._in_math(i - 1):
            return None
        # (a script draws no subtraction: every minus of the run is its sign, as `⁻` is)
        body = "".join(HYPHEN_MINUS if ucd.nfkc(c) in MINUS_SIGNS else ucd.nfkc(c) for c in plain(u[i:end]))
        if (
            len(body) > caps.MARK_CHARS
            or not (ucd.isdecimal(body[:1]) and ucd.isdecimal(body[-1:]))
            or not all(ucd.isdecimal(c) or c in SIGNS_SET for c in body)
        ):
            # (only digits with signs between: a leading sign is a signed exponent, a trailing one a charge,
            # a longer run, a point or a word is page text)
            return None
        k = i - 1
        while k >= 0 and is_edge(u, k):
            k -= 1
        prev_ch = u[k] if k >= 0 else self.before[-1:]
        if _script_run_cls(prev_ch) == MARK:
            self.put(MARK, i, end, canon=body)
        elif is_digit(prev_ch) and any(map(ucd.isdecimal, body)):
            self.put(QTY, i, end, canon=body)  # (after a number's last digit, its exponent)
        else:
            return None
        return end

    def _lowered_at(self, i: int) -> bool:
        """Whether the character at `i` of the scanned line is written lowered."""
        if self.mk is None or i < 0:
            return False
        if self.src is not None:
            if i >= len(self.src):
                return False
            k = self.src[i]
        else:
            k = i
        return 0 <= k < len(self.mk) and "sub" in self.mk[k]

    def _in_code(self, i: int) -> bool:
        """Whether the character at `i` of the scanned line is written in code (`<code>`, `<tt>`, `<pre>`)."""
        if self.mk is None or i < 0:
            return False
        if self.src is not None:
            if i >= len(self.src):
                return False
            k = self.src[i]
        else:
            k = i
        return 0 <= k < len(self.mk) and bool(self.mk[k] & {"code", CODE_TEXT})

    def _in_math(self, i: int) -> bool:
        """Whether the character at `i` of the scanned line is one the page's maths spans fold to
        (`MATH_FOLD_TAG`): `[0, 1]` there is an interval, not a footnote mark."""
        if self.mk is None or i < 0:
            return False
        if self.src is not None:
            if i >= len(self.src):
                return False
            k = self.src[i]
        else:
            k = i
        return 0 <= k < len(self.mk) and MATH_FOLD_TAG in self.mk[k]

    def _in_math_reading(self, i: int) -> bool:
        """Whether the character at `i` is read as maths text: the character is the text of a
        math span (a segment or a fold). Bars one by one there, `||` of plain text one token."""
        if self.mk is None or i < 0:
            return False
        if self.src is not None:
            if i >= len(self.src):
                return False
            k = self.src[i]
        else:
            k = i
        return 0 <= k < len(self.mk) and bool(self.mk[k] & {MATH_SEG_TAG, MATH_FOLD_TAG})

    def _scan_bracket_mark(self, i: int) -> int | None:
        """A bracketed footnote marker: the end of what it reads at `i`, or None when it is not here."""
        u, n = self.u, self.n
        c = u[i]
        # a bracketed footnote marker, not between digits
        if c == "[" and (m := FOOTNOTE_ANY.match(u, i)):
            if self._in_code(i) or self._in_math(i):
                return None  # a bracketed list in code is a value (`[1, 832, 3, 3]`), not a citation
            e = m.end()
            before = u[i - 1] if i else ""
            after = u[e] if e < n else ""
            if not (ucd.isdigit(before) and ucd.isdigit(after)):
                self.put(MARK, i, e)
                return e
        if (
            c == "["
            and not self._in_code(i)
            and not self._in_math(i)
            and (m_any := FOOTNOTE_ANY_LENGTH.match(u, i)) is not None
        ):
            e = m_any.end()
            before = u[i - 1] if i else ""
            after = u[e] if e < n else ""
            if not (ucd.isdigit(before) and ucd.isdigit(after)):
                self.opt_mark_end = max(self.opt_mark_end, e)
        return None

    def _scan_wrap(self, i: int) -> int | None:
        """A wrapped word across a break: the end of what it reads at `i`, or None when it is not here."""
        u, u0, n, no_wrap, spec = self.u, self.u0, self.n, self.no_wrap, self.spec
        c = u[i]
        # a wrapped word: "-" at the end of a line before a lowercase letter
        # (a Mark ends a word too:, Bengali `পঢ়ি-⏎বলৈ`)
        if (
            c in WRAP_HYPHENS
            and u0[i] in WRAP_HYPHENS
            and i not in no_wrap
            and i > 0
            and (is_letter(u[i - 1]) or (spec and is_mark(u[i - 1])))
            and i + 1 < n
            and soft_at(u, i + 1)
        ):
            j = i + 1
            while j < n and is_blank(u[j]):
                j += 1
            if (
                j < n
                and is_letter(u[j])
                and (ucd.islower(u[j]) if not spec else wrap_case_ok(u[j], last_base(u, i)))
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
                not spec or j >= n or wrap_case_ok(u[j], last_base(u, i))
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
            self.spec
            and c == SUP_MINUS
            and i + 1 < n
            and u[i + 1] in SUP_DIGITS
        ):
            j = i + 1
            digits: list[str] = []
            while j < n and u[j] in SUP_DIGITS:
                digits.append(_SUP_DIGIT_INDEX[u[j]])
                j += 1
            self.put(QTY, i, j, canon="-" + "".join(digits))
            return j
        if spec and c in SUP_DIGITS and (end := self._raised_run(i)) is not None:
            return end
        if spec and c in SUP_DIGITS:
            j = i + 1
            while j < n and u[j] in SUP_DIGITS:
                j += 1
            k = i - 1
            while k >= 0 and is_edge(u, k):
                k -= 1
            prev_ch = u[k] if k >= 0 else self.before[-1:]
            cls = QTY if (j < n and u[j] in _SUP_SIGNS) else _script_run_cls(prev_ch)
            self.put(cls, i, j)
            self.mark_end = j
            return j
        if spec and c in SUBSCRIPT_DIGITS:
            j = i + 1
            while j < n and u[j] in SUBSCRIPT_DIGITS:
                j += 1
            self.put(QTY, i, j)
            return j
        return None

    def _scan_glued_mark(self, i: int) -> int | None:
        """An inline footnote symbol: one to three of `†‡*§¶` glued to the end of a word or number
        in a page (`Total†`, `5*`) is a Mark; one the gold writes stays text.
        Between operands (`5*3`), alone or opening a list item it stays text."""
        u, n = self.u, self.n
        if u[i] not in GLUED_MARKS:
            return None
        if i == 0 or not (_ends_a_word(u[i - 1]) and not soft_at(u, i - 1)):
            return None
        j = i
        while j < n and j - i < caps.MARK_CHARS and u[j] in GLUED_MARKS:
            j += 1
        if (
            j < n
            and not (is_letter(u[i - 1]) and all(ch in _DAGGERS for ch in u[i:j]))
            and (
                ucd.isalnum(u[j])
                or u[j] in GLUED_MARKS
                or (is_open(u, j) and j + 1 < n and is_digit(u[j + 1]))
            )
        ):
            return None
        self.put(MARK, i, j)
        return j

    def _sign_is_prefix(self, i: int) -> bool:
        """Whether a sign at `u[i]` can open a signed number rather than act as a binary operator."""
        u, spec, cut = self.u, self.spec, self.cut
        c = u[i]
        if c not in SIGNS_SET:
            return True
        if spec and i > 0 and (is_close(u, i - 1) or u[i - 1] in SUPERSCRIPT_DIGITS):
            # (a raised run before a sign is no left operand: the sign reads as it does without the run,
            # `x²+1` as `x+1` and `¹-4.8%` as `-4.8%`)
            k = left_of_raised(u, i - 1, past_blanks=False)
            sign_ok = spec_sign_ok(u, k) if k >= 0 else True
        else:
            j = i - 1
            while j >= 0 and is_edge(u, j):
                j -= 1
            if j >= 0:
                sign_ok = spec_sign_ok(u, j)
            elif j < 0 and cut and self.before:
                sign_ok = spec_sign_ok(self.before, 0)  # a dash glued to a digit is no sign
            else:
                sign_ok = True
        if i > 0 and is_open(u, i - 1):
            sign_ok = True  # an explicit `<sup>−1</sup>` starts with its own sign
        if sign_ok and spec and c in PLUS_MINUS_SIGNS and pm_after_value(u, i):
            sign_ok = False  # `2.14 ±0.14` is `2.14±0.14`
        return sign_ok

    def _emit_quantity_core(
        self,
        i: int,
        core: int,
        end: int | None,
        sign_ok: bool,
        across_sup: bool,
        code_tail: bool,
        em: frozenset[int],
    ) -> int | None:
        """Emit a quantity, code, or glued-letter word from `qty_end` results, or None to fall through."""
        u, n, spec, boundary = self.u, self.n, self.spec, self.boundary
        c = u[i]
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
            or is_edge(u, end)
            or code_tail
            or (across_sup and i == self.neg_at)
        ):
            raw = u[i:end]
            if (
                c in SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS
                and any(ch not in SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS for ch in raw)
                and self.mk is not None
            ):
                prev_k = i - 1
                while prev_k >= 0 and is_edge(u, prev_k):
                    prev_k -= 1
                if (
                    prev_k >= 0
                    and is_letter(u[prev_k])
                    and (self.mk[self.src[prev_k] if self.src is not None else prev_k] & {"sup", "sub"})
                    and all(is_edge(u, x) for x in range(prev_k + 1, i))
                ):
                    # A raised/lowered digit glyph glued to a baseline digit after a
                    # raised/lowered letter (`x_x^22`, `x<sub>x</sub><sup>2</sup>2`) is a Word.
                    self.put(WORD, i, end)
                    self.last_end = end
                    return end
            tags = frozenset()
            if spec and end > core and is_currency_symbol(raw[-1]) and not is_currency_symbol(raw[0]):
                # a currency sign after the number reads as the sign before it; the token keeps that it
                # was written after, as a percent sign is (`sign_after`)
                k = 1 if raw[0] in SIGNS_SET else 0
                raw = concat(raw[:k], raw[-1:], rstrip(raw[k:-1]))
                tags = SIGN_AFTER_TAGS
            self.put(QTY, i, end, canon=("-" if i == self.neg_at else "") + qty_canon(raw), tags=tags)
            self.last_end = end
            return end
        return self._emit_quantity_fallback(i, core, sign_ok, em)

    def _emit_short_unit_word(self, i: int, core: int) -> int | None:
        u, n, boundary = self.u, self.n, self.boundary
        j = core
        while j < n and is_letter(u[j]) and script_class(u[j]) == SPACED:
            j += 1
        if j > core and (j == n or j in boundary) and is_short_letter_run(u[core:j]):
            self.put(QTY, i, j, canon=qty_canon(u[i:core]) + u[core:j])
            self.last_end = j
            return j
        return None

    def _emit_quantity_fallback(self, i: int, core: int, sign_ok: bool, em: frozenset[int]) -> int | None:
        u, n, dot, spec, boundary = self.u, self.n, self.dot, self.spec, self.boundary
        c = u[i]
        if spec and dot and c in LEAD_DOTS and core > i + 1 and is_digit(u[i + 1]):
            if (e := self._emit_short_unit_word(i, core)) is not None:
                return e
        if spec and is_digit(c) and (e := self.put_code(u, i, em)):
            self.last_end = e
            return e
        if (
            spec
            and is_currency_symbol(c)
            and core > i + 1
            and (is_digit(u[i + 1]) or (u[i + 1] in SIGNS_SET and is_digit(u[i + 2 : i + 3] or " ")))
        ):
            if (e := self._emit_short_unit_word(i, core)) is not None:
                return e
            self.put(QTY, i, core, canon=qty_canon(u[i:core]))
            self.last_end = core
            return core
        if (
            spec
            and is_digit(c)
            and core > i
            and ((j := _word_run(u, core, boundary, frozenset(), digit_zero(c), advance_empty=False)[0]) < n)
            and j > core
            and is_digit(u[j])
            and digit_zero(u[j]) != digit_zero(c)
            and is_short_letter_run(u[core:j])
        ):
            self.put(WORD, i, j)
            self.system_edge = j
            self.last_end = j
            return j
        if spec and dot and c in LEAD_DOTS and core > i + 1 and inner_script_run(u, i + 1, True) > i + 1:
            self.put(QTY, i, core, canon=qty_canon(u[i:core]))
            self.last_end = core
            return core
        if spec and is_digit(c) and core > i:
            self.put(QTY, i, core, canon=qty_canon(u[i:core]))
            self.last_end = core
            return core
        if core > i and (is_digit(c) or (c in SIGNS_SET and sign_ok and core > i + 1)):
            j, _ = _word_run(
                u,
                core,
                boundary,
                frozenset(),
                digit_zero(u[i]) if is_digit(u[i]) else None,
                advance_empty=False,
            )
            self.put(WORD, i, j)
            return j
        return None

    def _scan_quantity(self, i: int) -> int | None:
        """A quantity (or the Word, Code or Sym a number-like run reads as): the end of what it reads at `i`,
        or None when it is not here."""
        u, n, em, sup_exp = self.u, self.n, self.em, self.sup_exp
        dot, spaced_suffix, spaced_unit, across_sup, unit_dash, spec = (
            self.dot,
            self.spaced_suffix,
            self.spaced_unit,
            self.across_sup,
            self.unit_dash,
            self.spec,
        )
        c = u[i]
        if spec and ends_leader_run(u, i):
            return None  # the last character of a leader run (`-----5`, `.....5`) is no sign or decimal point
        sign_ok = self._sign_is_prefix(i)
        # Sign + one blank + Number is a Sign when nothing stands to its left to operate on;
        # a dash with a space after it is not a sign otherwise.
        spaced_ok = bool(spec and c in SIGNS_SET and spaced_sign(u, i, dot, True))
        starts_number = (
            is_digit(c)
            or is_currency_symbol(c)
            or c in SIGNS_SET
            or (
                dot
                and c in LEAD_DOTS
                and i + 1 < n
                and (is_digit(u[i + 1]) or inner_script_run(u, i + 1, True) > i + 1)
            )
        )
        # `K-1s`, `B-7s`: the figure after a hyphen that follows a letter is the tail of a code, so the
        # unit-like letters glued to it are the next word (`M-1s-1` is read where the dash is an exponent)
        code_tail = (
            across_sup
            and unit_dash
            and is_digit(c)
            and i >= _PAIR
            and u[i - 1] in MINUS_SIGNS
            and is_letter(u[i - 2])
        )
        if spec and (c in SIGNS_SET or is_currency_symbol(c)) and i + 1 < n and not self.prev_glues(i):
            dm = SLASH_CHAIN.match(u, i + 1)
            if dm and not (dm.end() < n and glues(u[dm.end()])):
                # a slash chain is an unsigned atom; a sign or currency sign beside it is a Sym
                self.put(SYM, i, i + 1)
                return i + 1
        if starts_number and (
            c in SIGNS_SET
            or not self.prev_glues(i)
            or i == self.op_end
            or i == self.system_edge
            or (spec and is_currency_symbol(c))
        ):
            end, core = qty_end(
                u,
                i,
                sign_ok,
                sup_exp,
                spaced_ok,
                dot,
                spaced_suffix,
                (across_sup and i == self.neg_at) or code_tail,
                spaced_unit,
                True,
                slash_bounds=True,
            )
            return self._emit_quantity_core(i, core, end, sign_ok, across_sup, code_tail, em)
        return None

    def _scan_operator(self, i: int) -> int | None:
        """The x operator between two numbers: the end of what it reads at `i`, or None."""
        u, dot, spec = self.u, self.dot, self.spec
        c = u[i]
        if (
            spec
            and c in TIMES_LETTERS
            and not is_letter(c)
            and self.last == QTY
            and self.last_end == i
            and operand_start(u, i + 1, dot)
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
            and not (c in TIMES_LETTERS and not is_letter(c) and number_before_operator(u, i))
            and (e := self.put_code(u, i, em))
        ):
            self.last_end = e
            return e
        return None

    def _scan_word(self, i: int) -> int | None:
        """A Word: the end of what it reads at `i`, or None when it is not here."""
        u, boundary = self.u, self.boundary
        if _word_start(u, i):
            # An em or en dash between two words is a boundary, not a compound hyphen.
            j, script = _word_run(
                u,
                i,
                boundary,
                self.no_inner,
            )
            self.put(WORD, i, j, script=script)
            return j
        return None

    def _scan_sym(self, i: int) -> int:
        """A Sym: one cluster (the last phase, it reads what the others left); the end of the cluster."""
        j = self.following[i]
        if self.u[i] in OPERATOR_BOXES and j == i + 1 and not self._operator_box(i, j):
            # the glyph is the checked box its neighbours give it (spaced or alone): its one key
            key = CHECKBOX_KEY[self.u[i]]
            self.put(SYM, i, j, canon=key)
            return j
        if (end := self._scan_leader(i, j)) is not None:
            return end
        self.put(SYM, i, j)
        return j

    def _scan_leader(self, i: int, j: int) -> int | None:
        if (
            j != i + 1
            or self.u[i] not in leaders.WEIGHTS
            or self._in_math_reading(i)
            or (i > 0 and self.u[i - 1] in leaders.WEIGHTS and not self._in_math_reading(i - 1))
        ):
            return None
        c = self.u[i]
        k = i + 1
        while k < self.n and self.u[k] == c and not self._in_math_reading(k):
            k += 1
        if k - i < leaders.MIN_WEIGHT:
            return None
        if k < self.n and self.u[k] in leaders.WEIGHTS and not self._in_math_reading(k):
            return None
        # Collapse a glued run of 4+ identical leader glyphs into MIN_WEIGHT SYM tokens in O(n).
        cut = k - (leaders.MIN_WEIGHT - 1)
        self.put(SYM, i, cut, canon=c)
        for p in range(cut, k):
            self.put(SYM, p, p + 1, canon=c)
        return k

    def _operator_box(self, i: int, j: int) -> bool:
        """Whether the box-or-operator glyph at `u[i:j]` is the operator: glued on both sides to an operand
        (`A⊠B`; a maths span draws no blank, so a boxtimes between two operands stands so), as a sign is
        read by its neighbours. Spaced or alone it is the checked box."""
        u = self.u
        return 0 < i and j < self.n and ucd.isalnum(u[i - 1]) and ucd.isalnum(u[j])

    def _scan_bracket_box(self, i: int) -> int | None:
        if self.u[i] != BOX_OPENER or self._in_math_reading(i):
            return None
        hit = bracket_box_at(self.u, i)
        if hit is None:
            return None
        end, key = hit
        self.put(SYM, i, end, canon=key)
        return end

    def run(self) -> None:
        phases = (
            self._scan_space,
            self._scan_fraction,
            self._scan_sup,
            self._scan_bracket_mark,
            self._scan_bracket_box,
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
    cut: bool = False,
    printed: frozenset[int] = frozenset(),
    no_wrap: frozenset[int] = frozenset(),
    no_inner: frozenset[int] = frozenset(),
    before: str = "",
    opt_spans: list[tuple[int, int]] | None = None,
) -> None:
    """Tokens of one line `u` (a `Scan`: the edges of its `<sup>` runs and its source line breaks are flagged
    positions, `u.opens`, `u.closes` and `u.soft`); `mk` is the markup of each character of `u`. `emit(cls,
    raw, canon, lo, hi, script)` is called for each token, `lo:hi` the stretch of `u` it stands for (run edges
    included). `cut` says `u` is a stretch of a line cut out for a second reading: what stood before it is
    unknown."""
    _LineScan(u, emit, cut, printed, no_wrap, mk, before, no_inner, opt_spans).run()


_CODE_TEXT: tuple = (None, None, "")  # the last line `_code_text` read, its `em`, and its Code reading


def _code_text(u: str, em: frozenset[int]) -> str:
    """The line as `quantity.code_at` reads it: a minus sign separates the components of a Code like a hyphen
    (`ϵ−1/2`) and an em-dash position stays one. Made once per line, not once per position (a line of
    millions of characters is read in linear time)."""
    last_u, last_em, last = _CODE_TEXT  # (one tuple, replaced whole: threads never see half of it)
    if last_u is u and last_em is em:
        return last
    uc = u.replace(MINUS_SIGN, "-")
    if em:
        uc = "".join(EM_DASH if k in em else ch for k, ch in enumerate(u))
    globals()["_CODE_TEXT"] = (u, em, uc)
    return uc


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
    uc = _code_text(u, em)
    found = quantity.code_at(uc, i, code_cluster, no_digit_until=no_digit_until)
    if found is None:
        return None
    end, comps = found
    zero = None
    for ch in u[i:end]:
        if is_digit(ch):
            if zero is not None and digit_zero(ch) != zero:
                return None  # a digit of another numeral system starts a token of its own: no Code over it
            zero = digit_zero(ch)
    at = i
    for a, b, exposed in quantity.code_exposed(u, comps):
        if b <= at:
            continue  # inside the Quantity the digit run before it bound (its unit)
        raised_tail = at > a and all(ch in SUPERSCRIPT_DIGITS for ch in u[at:b])
        a = max(a, at)
        # Sign of a raised glyph run (`kg⁻¹`) is part of its signed atom.
        signed = exposed and a - 1 >= at and a - 1 in printed and u[a - 1] in MINUS_SIGNS
        while at < a - signed:
            put(SYM, at, at + 1)
            at += 1
        if signed:
            put(QTY, a - 1, b, canon="-" + qty_canon(u[a:b]))
        elif exposed:
            # Digit run after a separator is an exposed Number binding the following unit
            # (glued or after one blank), so `RNA/400mL` and `RNA/400 mL` read alike.
            bound = bind(a) if bind is not None and a > i else None
            if bound is not None and bound > b:
                put(QTY, a, bound, canon=qty_canon(u[a:bound]))
                at = bound
                end = max(end, bound)
                continue
            put(QTY, a, b, canon=qty_canon(u[a:b]))
        elif raised_tail:
            put(
                SYM, a, b
            )  # the raised glyphs after a bound Quantity are its Sym, as after any Quantity (`7/1/13²`)
        else:
            # a raised glyph run glued after the letters of a code is its own run, as after any word (`7a⁷` is
            # `7a` and `⁷`): at the word's end it is an optional mark
            cut = b
            while cut > a + 1 and u[cut - 1] in SUPERSCRIPT_DIGITS:
                cut -= 1
            if cut < b and cut > a and is_letter(u[cut - 1]):
                put(WORD, a, cut)
                put(MARK, cut, b)
            else:
                put(WORD, a, b)
        at = b
    return end


def _script_run_cls(prev_ch: str) -> str:
    """One rule for a raised/lowered run's class by its left neighbour (D11):
    after a digit (baseline or script), blank, or line start -> `QTY`;
    after a letter, symbol, stop, or point -> `MARK`."""
    if (
        not prev_ch
        or is_blank(prev_ch)
        or is_digit(prev_ch)
        or script_digit_plain(prev_ch) is not None
    ):
        return QTY
    return MARK


def _hosted(u: str, i: int) -> bool:
    """Whether the raised run at `i` stands glued after a host (letter, digit, or closing bracket): only
    there is it a footnote mark; anywhere else (line start, after a blank or stop) it is the plain character
    it raises. The stop of an abbreviation (`al.`: a stop after a letter) ends its word."""
    while i > 1 and (
        ucd.category(u[i - 1]) in READER_FORMAT_COMBINING_CATEGORIES or is_close(u, i - 1)
    ):
        i -= 1  # (a joiner or a combining mark belongs to the letter before it: `ന്‍`, a chillu)
    return i > 0 and (
        ucd.isalnum(u[i - 1])
        or is_closing_bracket(u[i - 1])  # (a closing bracket of any script)
        or u[i - 1] in GLUED_MARKS
        or (u[i - 1] == ABBREVIATION_STOP and i > 1 and ucd.isalpha(u[i - 2]))
    )


def _glued_raised_end(u: str, i: int) -> int | None:
    """The end of a raised or lowered run that opens at `i` and is glued before a letter or digit
    (`.<sup>7</sup>a`, `a<sup>7</sup>b`): a cell of the token it touches, no Mark of its own (law
    `script-forms`). None when `i` opens no such run (a run at a word's end is the word's Mark)."""
    if not is_open(u, i) or (i > 0 and is_digit(u[i - 1])):
        return None  # a run after a digit is that number's exponent or a Mark of its own
    close = close_of(u, i)
    if close < 0 or close == i + 1 or close + 1 >= len(u):
        return None
    body, after = u[i + 1 : close], u[close + 1]
    spaced_after = is_letter(after) and script_class(after) == SPACED
    if all(is_digit(ch) for ch in body) and (spaced_after or is_digit(after)):
        return close + 1
    return None


def _glued_glyph_end(u: str, i: int) -> int | None:
    """The end of a run of raised or lowered digit glyphs (`⁷`, `₇`) that opens at `i` and is glued before a
    letter or digit (`a⁷b`, `.⁷a`): a cell of the token it touches, as the same run in markup is (law
    `script-forms`). None when `i` opens no such run."""
    if u[i] not in SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS or (i > 0 and is_digit(u[i - 1])):
        return None
    j = i + 1
    while j < len(u) and u[j] in SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS:
        j += 1
    if j < len(u) and (is_digit(u[j]) or (is_letter(u[j]) and script_class(u[j]) == SPACED)):
        return j
    return None


def _word_start(u: str, i: int) -> bool:
    c = u[i]
    return (
        is_letter(c)
        or is_digit(c)
        or is_mark(c)
        or _glued_raised_end(u, i) is not None
        or _glued_glyph_end(u, i) is not None
    )


class _Offsets:
    """The offsets of a text that start a cluster (and its end), as a byte for each: `in` asks one."""

    __slots__ = ("flags",)

    def __init__(self, n: int) -> None:
        self.flags = bytearray(n + 1)
        self.flags[n] = 1

    def add(self, i: int) -> None:
        self.flags[i] = 1

    def __contains__(self, i: object) -> bool:
        return isinstance(i, int) and 0 <= i < len(self.flags) and bool(self.flags[i])


def _word_run(
    u: str,
    i: int,
    boundary: set[int] | frozenset[int],
    cut: frozenset[int] = frozenset(),
    zero: str | None = None,
    *,
    advance_empty: bool = True,
) -> tuple[int, str]:
    """The Word starting at `i`: in a spaced script a run of letters, digits and marks; in any other script
    one cluster. Returns its end and, for a one-cluster Word, the script class."""
    n = len(u)
    if i >= n:
        return i, ""
    c = u[i]
    if not (("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9")):
        if is_letter(c) and script_class(c) != SPACED:
            if not advance_empty:
                return i, ""
            j = i + 1
            while j < n and j not in boundary:
                j += 1
            return j, script_class(c)
    j = i
    while j < n:
        d = u[j]
        if ("a" <= d <= "z") or ("A" <= d <= "Z"):
            j += 1
            continue
        if "0" <= d <= "9":
            if zero is not None and zero != "0":
                break
            zero = "0"
            j += 1
            continue
        if is_letter(d) and script_class(d) != SPACED:
            break
        if is_digit(d):
            if zero is not None and digit_zero(d) != zero:
                break
            zero = digit_zero(d)
        if (end := _glued_raised_end(u, j)) is not None or (end := _glued_glyph_end(u, j)) is not None:
            j = end
        elif is_letter(d) or is_digit(d) or is_mark(d):
            j += 1
        elif d in SPACING_ACCENTS and j > i and is_letter(u[j - 1]):
            j += 1
        elif d in ZERO_WIDTH_JOINERS and j > i:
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
            d in DECIMAL_AND_DIGIT_MARKS
            and j > i
            and is_digit(u[j - 1])
            and j + 1 < n
            and is_digit(u[j + 1])
            and (not advance_empty or any(is_digit(x) for x in u[i:j]))
        ):
            j += 1
        else:
            break
    if j == i and advance_empty:
        j = i + 1
    return j, ""
