"""The builder's segment writer: normalizes each piece of text (units, escapes, combs, raw controls) and puts
it on the current line with its marks."""


from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    CHARGE_BASES,
    DRAWS_NOTHING,
    NULL_CHAR,
    READER_INLINE_SPACE_SPLIT_RE,
    READER_NL_SPACE_SPLIT_RE,
    WAVING_BLACK_FLAG,
    is_blank,
    is_control_char,
    is_invisible_or_blank,
)

from ...math import mathread
from .records import (
    FmtSeg,
)
from ..classes import is_decimal_digit as is_digit
from .combs import join_combs
from ..fold import fold_numerals_mapped, has_numeral
from .tags import (
    SOFT_TAG,
)
from . import markalign, markmap
from omni_parse_bench.reading.fold import sara_am
from omni_parse_bench.reading.classes import (
    NONCHARACTERS,
    PLUS_SIGNS,
    READER_ASCII_WHITESPACE,
    READER_BLACK_FLAG,
    READER_COMBINING_CATEGORIES,
    READER_TAG_CHAR_RE,
    SIGN_SCRIPT_FORMS,
    SOFT_HYPHEN,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    UNIT_CHARACTERS,
    WINGDINGS_MAP,
    ZERO_WIDTH_JOINERS,
)
from omni_parse_bench.reading import ucd
from .pending import (
    IMAGE_TAG,
    OWN_MEANING,
    align_deleted_chunks,
)


_SUB_GLYPHS = frozenset(SUBSCRIPT_DIGITS)


_CHARGE_MIN = 2


_CHARGE_MAX = 3


def _raised_charge(s: str) -> str | None:
    """A raised ionic charge: 1-2 decimal digits of any script followed by a plus or minus sign
    (`2-`, `3−`, `2+`), written as superscript glyphs (no ASCII-only regex)."""
    if not (_CHARGE_MIN <= len(s) <= _CHARGE_MAX) or s[-1] not in ARITHMETIC_SIGNS:
        return None
    digits = s[:-1]
    if not all(is_digit(ch) for ch in digits):
        return None
    sup_digits = "".join(SUPERSCRIPT_DIGITS[ucd.digit(ch)] for ch in digits)
    sup_sign = SIGN_SCRIPT_FORMS["+"][0] if s[-1] in PLUS_SIGNS else SIGN_SCRIPT_FORMS["-"][0]
    return sup_digits + sup_sign


class SegmentWriter:
    """The builder's segment writer (a part of `Builder`)."""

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
        script_depth: tuple[int, int] = (0, 0),
    ) -> None:
        """The text of the page: a noncharacter in it, however it was written (a literal, an entity), draws
        nothing and is dropped here, so no page writes one of the reader's own marks."""
        kept = [i for i, c in enumerate(s) if c not in NONCHARACTERS]
        if len(kept) < len(s):
            if fmt_chars is None:
                _, fmt_chars = markmap.char_marks(s, fmt, inert)
            s, fmt_chars = "".join(s[i] for i in kept), tuple(fmt_chars[i] for i in kept)
            if not s:
                return
        self._put(
            s, markup, pre, fmt=fmt, fmt_chars=fmt_chars,
            in_code=in_code, inert=inert, script_depth=script_depth,
        )

    def image(
        self,
        markup: frozenset[str],
        *,
        fmt: frozenset[str] = frozenset(),
        in_code: bool = False,
        inert: bool = False,
    ) -> None:
        """An image token with no source characters (`cls=IMAGE`, `text=''`)."""
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]], [[]], [[]]]
        lines, fmt_lines, raw_lines = self._open[2], self._open[3], self._open[4]
        self._drop_line_end_shy(lines[-1], fmt_lines[-1], raw_lines[-1])
        lines[-1].append(("", markup | {IMAGE_TAG}))
        fmt_lines[-1].append(FmtSeg((), in_code, inert))
        raw_lines[-1].append(None)

    def _normalize_units_and_escapes(
        self, s: str, fmt: frozenset[str], fmt_chars: tuple, raw_chunks: tuple[str, ...] | None
    ) -> tuple[str, tuple, tuple[str, ...] | None]:
        parts_u: list[str] = []
        fc_u: list[frozenset[str]] = []
        rc_u: list[str] | None = [] if raw_chunks is not None else None
        changed_u = False
        for idx_c, ch in enumerate(s):
            rep = UNIT_CHARACTERS.get(ord(ch))
            ch_raw = raw_chunks[idx_c] if raw_chunks is not None else ch
            if rep is not None:
                changed_u = True
                parts_u.append(rep)
                fc_u.extend([fmt_chars[idx_c]] * len(rep))
                if rc_u is None:
                    rc_u = list(parts_u[:-1])
                rc_u.append(ch_raw)
                rc_u.extend([""] * (len(rep) - 1))
            else:
                parts_u.append(ch)
                fc_u.append(fmt_chars[idx_c])
                if rc_u is not None:
                    rc_u.append(ch_raw)
        if changed_u:
            s = "".join(parts_u)
            fmt_chars = tuple(fc_u)
            raw_chunks = tuple(rc_u) if rc_u is not None else None
        if "\\%" in s:
            parts_p: list[str] = []
            fc_p: list[frozenset[str]] = []
            rc_p: list[str] = []
            i_p, n_p = 0, len(s)
            base_raw = raw_chunks if raw_chunks is not None else tuple(s)
            while i_p < n_p:
                if s[i_p] == "\\" and i_p + 1 < n_p and s[i_p + 1] == "%":
                    parts_p.append("%")
                    fc_p.append(fmt_chars[i_p + 1])
                    rc_p.append(base_raw[i_p] + base_raw[i_p + 1])
                    i_p += 2
                else:
                    parts_p.append(s[i_p])
                    fc_p.append(fmt_chars[i_p])
                    rc_p.append(base_raw[i_p])
                    i_p += 1
            s = "".join(parts_p)
            fmt_chars = tuple(fc_p)
            raw_chunks = tuple(rc_p)
        return s, fmt_chars, raw_chunks

    def _normalize_combs(
        self, s: str, fmt: frozenset[str], fmt_chars: tuple, raw_chunks: tuple[str, ...] | None
    ) -> tuple[str, tuple, tuple[str, ...] | None]:
        before = s
        base_raw = list(raw_chunks) if raw_chunks is not None else list(before)
        if has_numeral(s, forms=True):
            folded, src_map, pad = fold_numerals_mapped(s, forms=True)
            guarded = "".join(
                NULL_CHAR if p and c == " " else c for c, p in zip(folded, pad, strict=True)
            )
            joined = join_combs(guarded, True).replace(NULL_CHAR, " ")
            if joined != folded:
                folded_fc = tuple(
                    fmt_chars[min(src_map[k], len(fmt_chars) - 1)] for k in range(len(folded))
                )
                fmt_chars = markalign.subseq_marks(folded, folded_fc, joined, fmt)
                folded_raw = ["" if pad[k] else base_raw[src_map[k]] for k in range(len(folded))]
                raw_chunks = align_deleted_chunks(folded_raw, folded, joined)
                s = joined
            else:
                s = join_combs(s, True)
                if s != before:
                    fmt_chars = markalign.subseq_marks(before, fmt_chars, s, fmt)
                    raw_chunks = align_deleted_chunks(base_raw, before, s)
        else:
            s = join_combs(s, True)
            if s != before:
                fmt_chars = markalign.subseq_marks(before, fmt_chars, s, fmt)
                raw_chunks = align_deleted_chunks(base_raw, before, s)
        if s != before:
            self.doc.combed = True
        return s, fmt_chars, raw_chunks

    @staticmethod
    def _append_raw_to_prev(lines: list, raw_lines: list, raw_text: str) -> None:
        if lines and lines[-1]:
            cur_seg = lines[-1][-1][0]
            cur_raw = raw_lines[-1][-1]
            if cur_raw is None:
                cur_raw = tuple(cur_seg)
            if cur_raw:
                raw_lines[-1][-1] = cur_raw[:-1] + (cur_raw[-1] + raw_text,)

    @staticmethod
    def _strip_preserving_raw(
        s: str,
        fmt_chars: tuple,
        raw_chunks: tuple[str, ...] | None,
        kept_idx: list[int],
    ) -> tuple[str, tuple, tuple[str, ...] | None]:
        if len(kept_idx) >= len(s):
            return s, fmt_chars, raw_chunks
        base_raw = raw_chunks if raw_chunks is not None else tuple(s)
        if kept_idx:
            kept_set = set(kept_idx)
            merged: list[str] = []
            lead_parts: list[str] = []
            last_nonblank = -1
            for idx_c, ch_raw in enumerate(base_raw):
                if idx_c in kept_set:
                    if not is_blank(s[idx_c]) or s[idx_c] not in READER_ASCII_WHITESPACE:
                        merged.append("".join(lead_parts) + ch_raw)
                        lead_parts.clear()
                        last_nonblank = len(merged) - 1
                    elif lead_parts:
                        lead_parts.append(ch_raw)
                        merged.append("")
                    else:
                        merged.append(ch_raw)
                elif last_nonblank >= 0 and len(merged) == last_nonblank + 1:
                    merged[last_nonblank] += ch_raw
                else:
                    lead_parts.append(ch_raw)
            if lead_parts:
                lead = "".join(lead_parts)
                if last_nonblank >= 0 and all(
                    not m or m in READER_ASCII_WHITESPACE for m in merged[last_nonblank + 1 :]
                ):
                    merged[last_nonblank] += "".join(merged[last_nonblank + 1 :]) + lead
                    for idx_t in range(last_nonblank + 1, len(merged)):
                        merged[idx_t] = ""
                elif last_nonblank >= 0:
                    merged[last_nonblank] += lead
                elif merged:
                    merged[-1] += lead
            raw_chunks = tuple(merged)
        else:
            raw_chunks = ("".join(base_raw),)
        return "".join(s[i] for i in kept_idx), tuple(fmt_chars[i] for i in kept_idx), raw_chunks

    def _normalize_segment(
        self,
        s: str,
        markup: frozenset[str],
        fmt: frozenset[str],
        fmt_chars: tuple,
        pre: bool,
        attach_prev: bool = False,
    ) -> tuple[str, frozenset[str], tuple, tuple[str, ...] | None, str]:
        """Apply control/invisible filtering, unit/escape folding, comb joining, and sub/sup normalization."""
        raw_chunks: tuple[str, ...] | None = None
        lead_prefix = ""
        if any(
            not is_blank(c)
            and (is_control_char(c) or (is_invisible_or_blank(c) and c not in ZERO_WIDTH_JOINERS))
            for c in s
        ):
            kept_idx: list[int] = []
            in_flag = False
            for i, c in enumerate(s):
                if c == READER_BLACK_FLAG:
                    in_flag = True
                    kept_idx.append(i)
                elif in_flag and READER_TAG_CHAR_RE.fullmatch(c):
                    kept_idx.append(i)
                else:
                    in_flag = False
                    if (
                        is_blank(c)
                        or (
                            not is_control_char(c)
                            and (not is_invisible_or_blank(c) or c in ZERO_WIDTH_JOINERS)
                        )
                        or (c == SOFT_HYPHEN and (i + 1 == len(s) or (pre and s[i + 1] == "\n")))
                    ):
                        kept_idx.append(i)
            if attach_prev and kept_idx and kept_idx[0] > 0:
                base_r = raw_chunks if raw_chunks is not None else tuple(s)
                lead_prefix += "".join(base_r[: kept_idx[0]])
                cut = kept_idx[0]
                s, fmt_chars = s[cut:], fmt_chars[cut:]
                raw_chunks = raw_chunks[cut:] if raw_chunks is not None else None
                kept_idx = [i - cut for i in kept_idx]
            s, fmt_chars, raw_chunks = self._strip_preserving_raw(s, fmt_chars, raw_chunks, kept_idx)
        if DRAWS_NOTHING.search(s):
            drop: set[int] = set()
            for m in DRAWS_NOTHING.finditer(s):
                if m.group(0)[:1] == WAVING_BLACK_FLAG:
                    continue
                for idx_m in range(m.start(), m.end()):
                    if s[idx_m] in WINGDINGS_MAP or (
                        s[idx_m] == SOFT_HYPHEN and (idx_m + 1 == len(s) or (pre and s[idx_m + 1] == "\n"))
                    ):
                        continue
                    drop.add(idx_m)
            if drop:
                kept_idx = [i for i in range(len(s)) if i not in drop]
                if attach_prev and kept_idx and kept_idx[0] > 0:
                    base_r = raw_chunks if raw_chunks is not None else tuple(s)
                    lead_prefix += "".join(base_r[: kept_idx[0]])
                    cut = kept_idx[0]
                    s, fmt_chars = s[cut:], fmt_chars[cut:]
                    raw_chunks = raw_chunks[cut:] if raw_chunks is not None else None
                    kept_idx = [i - cut for i in kept_idx]
                s, fmt_chars, raw_chunks = self._strip_preserving_raw(s, fmt_chars, raw_chunks, kept_idx)
        if "\\" in s and ("\\$" in s or "\\%" in s):
            new_s = mathread.escaped_plain(s)
            if new_s != s:
                base_raw = list(raw_chunks) if raw_chunks is not None else list(s)
                raw_chunks = align_deleted_chunks(base_raw, s, new_s)
                fmt_chars = markalign.subseq_marks(s, fmt_chars, new_s, fmt)
                s = new_s
        s, fmt_chars, raw_chunks = self._normalize_units_and_escapes(s, fmt, fmt_chars, raw_chunks)
        new_s = sara_am(s)
        if new_s != s:
            base_raw = raw_chunks if raw_chunks is not None else tuple(s)
            if len(new_s) < len(s):
                raw_chunks = align_deleted_chunks(list(base_raw), s, new_s)
                fmt_chars = markalign.subseq_marks(s, fmt_chars, new_s, fmt)
            else:
                raw_chunks = ("".join(base_raw),) + ("",) * (len(new_s) - 1)
                fmt_chars = (fmt_chars[0] if fmt_chars else fmt,) * len(new_s)
            s = new_s
        if markup & OWN_MEANING or has_numeral(s, forms=True):
            s, fmt_chars, raw_chunks = self._normalize_combs(s, fmt, fmt_chars, raw_chunks)
        if "sup" in markup and (charge := _raised_charge(s)) is not None and self._charge_base():
            if raw_chunks is None:
                raw_chunks = tuple(s)
            s = charge
            markup = markup - {"sup"}
        return s, markup, fmt_chars, raw_chunks, lead_prefix

    def _put_pre(
        self,
        lines: list,
        fmt_lines: list,
        raw_lines: list,
        s: str,
        markup: frozenset[str],
        fmt_chars: tuple,
        in_code: bool,
        inert: bool,
        raw_chunks: tuple[str, ...] | None,
        script_depth: tuple[int, int] = (0, 0),
    ) -> None:
        s_norm = s.replace("\r\n", "\n")
        if len(s_norm) != len(s):
            fc_norm: list[frozenset[str]] = []
            rc_norm: list[str] | None = [] if raw_chunks is not None else None
            i_r, n_r = 0, len(s)
            while i_r < n_r:
                step = 2 if (s[i_r] == "\r" and i_r + 1 < n_r and s[i_r + 1] == "\n") else 1
                idx_take = i_r + step - 1
                fc_norm.append(fmt_chars[idx_take])
                if rc_norm is not None and raw_chunks is not None:
                    rc_norm.append(raw_chunks[idx_take])
                i_r += step
            fmt_chars = tuple(fc_norm)
            if rc_norm is not None:
                raw_chunks = tuple(rc_norm)
            s = s_norm
        pos = 0
        for k, piece in enumerate(s.split("\n")):
            if k:
                lines.append([])
                fmt_lines.append([])
                raw_lines.append([])
                pos += 1
            if piece:
                self._append_seg(
                    lines[-1],
                    fmt_lines[-1],
                    piece,
                    markup,
                    fmt_chars[pos : pos + len(piece)],
                    in_code,
                    inert,
                    raw_lines[-1],
                    raw_chunks[pos : pos + len(piece)] if raw_chunks is not None else None,
                    script_depth=script_depth,
                )
                pos += len(piece)

    def _put(
        self,
        s: str,
        markup: frozenset[str],
        pre: bool = False,
        *,
        fmt: frozenset[str] = frozenset(),
        fmt_chars: tuple[frozenset[str], ...] | None = None,
        in_code: bool = False,
        inert: bool = False,
        script_depth: tuple[int, int] = (0, 0),
    ) -> None:
        if fmt_chars is None:
            _, fmt_chars = markmap.char_marks(s, fmt, inert)
        attach_prev = self._open is not None and bool(self._open[2][-1])
        s, markup, fmt_chars, raw_chunks, lead_prefix = self._normalize_segment(
            s, markup, fmt, fmt_chars, pre, attach_prev=attach_prev
        )
        if lead_prefix and self._open is not None:
            self._append_raw_to_prev(self._open[2], self._open[4], lead_prefix)
        if not s:
            if raw_chunks and self._open is not None and self._open[2][-1]:
                self._append_raw_to_prev(self._open[2], self._open[4], "".join(raw_chunks))
            return
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]], [[]], [[]]]
        lines, fmt_lines, raw_lines = self._open[2], self._open[3], self._open[4]
        self._drop_line_end_shy(lines[-1], fmt_lines[-1], raw_lines[-1])
        if pre:
            self._put_pre(
                lines, fmt_lines, raw_lines, s, markup, fmt_chars,
                in_code, inert, raw_chunks, script_depth=script_depth,
            )
            return
        pos = 0
        for k, piece in enumerate(READER_NL_SPACE_SPLIT_RE.split(s)):
            if k % 2:  # a run of white space holding a line break
                self._space(lines, fmt_lines, raw_lines, markup, fmt_chars[pos], in_code, inert, soft=True)
                pos += len(piece)
                continue
            for j, sub in enumerate(READER_INLINE_SPACE_SPLIT_RE.split(piece)):
                if j % 2:
                    self._space(lines, fmt_lines, raw_lines, markup, fmt_chars[pos], in_code, inert)
                elif sub:
                    self._append_seg(
                        lines[-1],
                        fmt_lines[-1],
                        sub,
                        markup,
                        fmt_chars[pos : pos + len(sub)],
                        in_code,
                        inert,
                        raw_lines[-1],
                        raw_chunks[pos : pos + len(sub)] if raw_chunks is not None else None,
                        script_depth=script_depth,
                    )
                pos += len(sub)

    @staticmethod
    def _apply_marks_to_last(
        line: list,
        fline: list,
        add_mk: frozenset[str],
        add_fmt: frozenset[str],
        rline: list | None = None,
    ) -> None:
        if not line or (not add_mk and not add_fmt):
            return
        seg_text, seg_mk = line[-1]
        f = fline[-1]
        if f.inert:
            return
        cut = len(seg_text) - 1
        while cut > 0 and ucd.category(seg_text[cut]) in READER_COMBINING_CATEGORIES:
            cut -= 1
        new_mk = seg_mk | add_mk
        new_fc = tuple(m | add_fmt if type(m) is frozenset else m for m in f.chars[cut:])
        if cut > 0:
            line[-1] = (seg_text[:cut], seg_mk)
            line.append((seg_text[cut:], new_mk))
            fline[-1] = FmtSeg(f.chars[:cut], f.in_code, f.inert, f.script_depth)
            fline.append(FmtSeg(new_fc, f.in_code, f.inert, f.script_depth))
            if rline is not None:
                seg_rc = rline[-1]
                rline[-1] = seg_rc[:cut] if seg_rc is not None else None
                rline.append(seg_rc[cut:] if seg_rc is not None else None)
        else:
            line[-1] = (seg_text, new_mk)
            fline[-1] = FmtSeg(new_fc, f.in_code, f.inert, f.script_depth)

    def overlay_last(self, overlays: str) -> None:
        """Apply combining format overlays (`U+0332`/`0333`/`0335`/`0336`) that opened a text node to
        the base character before them on the current line."""
        if not overlays or self._open is None or not self._open[2][-1]:
            return
        add_fmt = frozenset(markmap.OVERLAYS[c] for c in overlays)
        add_mk = frozenset({"strike"}) if "strike" in add_fmt else frozenset()
        self._apply_marks_to_last(self._open[2][-1], self._open[3][-1], add_mk, add_fmt, self._open[4][-1])

    @classmethod
    def _append_seg(
        cls,
        line: list,
        fline: list,
        sub: str,
        markup: frozenset[str],
        fc: tuple,
        in_code: bool,
        inert: bool,
        rline: list | None = None,
        rc: tuple[str, ...] | None = None,
        script_depth: tuple[int, int] = (0, 0),
    ) -> None:
        if (
            line
            and line[-1][0]
            and not ucd.isspace(line[-1][0][-1])
            and ucd.category(sub[0]) in READER_COMBINING_CATEGORIES
        ):
            n_comb = 1
            while n_comb < len(sub) and ucd.category(sub[n_comb]) in READER_COMBINING_CATEGORIES:
                n_comb += 1
            lead = sub[:n_comb]
            lead_fc = fc[:n_comb]
            add_mk = frozenset({"strike"}) if "strike" in markup else frozenset()
            add_fmt = frozenset().union(
                *(m & {"strike", "underline"} for m in lead_fc if type(m) is frozenset)
            )
            if add_mk or add_fmt:
                cls._apply_marks_to_last(line, fline, add_mk, add_fmt, rline)
            prev_text, prev_mk = line[-1]
            pf = fline[-1]
            line[-1] = (prev_text + lead, prev_mk)
            fline[-1] = FmtSeg(pf.chars + (pf.chars[-1],) * n_comb, pf.in_code, pf.inert, pf.script_depth)
            if rline is not None:
                prev_rc = rline[-1]
                lead_rc = rc[:n_comb] if rc is not None else tuple(lead)
                if prev_rc is not None or rc is not None:
                    rline[-1] = (prev_rc if prev_rc is not None else tuple(prev_text)) + lead_rc
            sub = sub[n_comb:]
            fc = fc[n_comb:]
            if rc is not None:
                rc = rc[n_comb:]
            if not sub:
                return
        line.append((sub, markup))
        fline.append(FmtSeg(fc, in_code, inert, script_depth))
        if rline is not None:
            rline.append(rc)

    def _charge_base(self) -> bool:
        """Whether the text so far on this line ends on what a raised charge stands on: a letter, a closing
        bracket or a lowered digit."""
        seg = self._open[2][-1] if self._open is not None and self._open[2] else None
        text = seg[-1][0] if seg else ""
        k = len(text) - 1
        while k >= 0 and ucd.category(text[k]) in READER_COMBINING_CATEGORIES:
            k -= 1
        last = text[k] if k >= 0 else ""
        return bool(last) and (
            ucd.isalpha(last) or last in CHARGE_BASES or last in _SUB_GLYPHS or "sub" in seg[-1][1]
        )

    @staticmethod
    def _space(
        lines, fmt_lines, raw_lines, markup, sp_fmt, in_code: bool, inert: bool, soft: bool = False
    ) -> None:
        seg = lines[-1]
        if seg and seg[-1][0] == " ":
            if soft and SOFT_TAG not in seg[-1][1]:
                seg[-1] = (" ", seg[-1][1] | {SOFT_TAG})
            return
        if not seg:
            return  # no leading space on a line
        seg.append((" ", markup | {SOFT_TAG} if soft else markup))
        fmt_lines[-1].append(FmtSeg((sp_fmt,), in_code, inert))
        raw_lines[-1].append(None)
