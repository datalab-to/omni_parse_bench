"""The builder's record emitter: cuts a flushed line into records and tokens (math scripts, images, circled
segments) and emits them with their marks; `finish` closes the document."""

import bisect
from collections.abc import Callable

from ... import work
from ...math import mathread
from .. import caps
from .records import (
    BREAK,
    IMAGE,
    MARK,
    Document,
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
)
from .wraps import join_wraps
from .combs import comb_spans
from .carets import raise_carets, raise_glyph_letters
from .tags import (
    MATH_BREAK_TAG,
    MATH_FOLD_TAG,
    RUN_PIECE_TAG,
    MATH_SEG_TAG,
    SOFT_TAG,
    is_edge,
    is_open,
)
from .. import classes
from . import markalign, stacks
from .linescan import GLUED_MARKS, tokenize_line
from .foldmap import fold_records
from omni_parse_bench.reading.fold import circled
from omni_parse_bench.reading.classes import (
    CJK_SEPARATORS,
    FULLWIDTH_COMMA,
    READER_HEX_LITERAL_RE,
    TYPO_DASHES,
)
from omni_parse_bench.reading import ucd
from .pending import (
    IMAGE_TAG,
    PendingToken,
    TAGS_NOT_MARKUP,
    align_deleted_chunks,
    strip_annotations,
)
from .recscan import (
    LINES,
    SCRIPT_MARKS,
    SLASHES_SET,
    SUB_MARK,
    SUP_MARK,
    align_raw_project_math,
    mark_free_blanks,
    mark_nary_and_group_only,
    mark_wrap_ok,
    normalize_script_glyph_token,
    on_a_base_of_the_span,
    scan_text,
    sign_flags,
    split_wrapped,
    strip_baseline_scripts,
    wholly_scripted,
)


class RecordEmitter:
    """The builder's record emitter (a part of `Builder`)."""

    def _add(
        self,
        cls,
        text,
        canon,
        block,
        line,
        markup,
        cell,
        script="",
        math=False,
        soft=False,
        marks=(),
        *,
        opt_mark=False,
        sign_after=False,
        typo_dash=False,
        fullwidth_sep=False,
        inline_mark=False,
        folded_dash=False,
        comb_site=None,
        colspan=None,
        in_figure=False,
        in_figure_region=False,
        in_table_caption=False,
        hex_literal=False,
        tab=False,
        wrap_ok=False,
        left_operand=False,
        pm_value_before=False,
        group_only=False,
    ) -> None:
        start = self._offset
        self._offset += len(text)
        self._parts.append(text)
        if cls == BREAK:
            self._saw_break = True
        elif cls == SPACE:
            self._saw_space = True
        self.doc.tokens.append(
            PendingToken(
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
                marks=marks,
                opt_mark=opt_mark,
                sign_after=sign_after,
                typo_dash=typo_dash,
                fullwidth_sep=fullwidth_sep,
                inline_mark=inline_mark,
                folded_dash=folded_dash,
                comb_site=comb_site,
                colspan=colspan,
                in_figure=in_figure,
                in_figure_region=in_figure_region,
                in_table_caption=in_table_caption,
                hex_literal=hex_literal,
                tab=tab,
                wrap_ok=wrap_ok,
                left_operand=left_operand,
                pm_value_before=pm_value_before,
                group_only=group_only,
            )
        )

    def _tokenize_around_images(
        self, segments, fmt_segs, block, cell, raw_segs=None, *, before: str = ""
    ) -> None:
        start_idx = 0
        for idx_seg, (_, seg_m) in enumerate(segments):
            if IMAGE_TAG not in seg_m:
                continue
            if idx_seg > start_idx:
                self._tokenize(
                    segments[start_idx:idx_seg],
                    fmt_segs[start_idx:idx_seg],
                    block,
                    cell,
                    raw_segs[start_idx:idx_seg] if raw_segs is not None else None,
                    before=before,
                )
                before = ""
            img_mk, img_colspan, img_fig, img_fig_reg, img_tbl_cap = strip_annotations(
                seg_m - TAGS_NOT_MARKUP
            )
            self._add(
                IMAGE,
                "",
                "",
                block,
                self._line,
                img_mk,
                cell,
                marks=(),
                colspan=img_colspan,
                in_figure=img_fig,
                in_figure_region=img_fig_reg,
                in_table_caption=img_tbl_cap,
            )
            start_idx = idx_seg + 1
        if start_idx < len(segments):
            self._tokenize(
                segments[start_idx:],
                fmt_segs[start_idx:],
                block,
                cell,
                raw_segs[start_idx:] if raw_segs is not None else None,
                before=before,
            )

    @staticmethod
    def _apply_circled_segments(segments, fmt_segs, raw_segs):
        circled_segs = []
        circled_fmt = []
        circled_raw = [] if raw_segs is not None else None
        changed = False
        for idx_s, ((st, sm), f) in enumerate(zip(segments, fmt_segs, strict=True)):
            nt = circled(st)
            if nt != st:
                changed = True
                circled_segs.append((nt, sm))
                circled_fmt.append(
                    f._replace(chars=(f.chars[0] if f.chars else frozenset(),) * len(nt))
                )
                if circled_raw is not None and raw_segs is not None:
                    sr = raw_segs[idx_s]
                    base_r = "".join(sr) if sr is not None else st
                    circled_raw.append((base_r,) + ("",) * (len(nt) - 1))
            else:
                circled_segs.append((st, sm))
                circled_fmt.append(f)
                if circled_raw is not None and raw_segs is not None:
                    circled_raw.append(raw_segs[idx_s])
        return (circled_segs, circled_fmt, circled_raw) if changed else (segments, fmt_segs, raw_segs)

    def _add_record(self, r: stacks.Record, block: int, cell) -> None:
        start = self._offset
        self._offset += len(r.text)
        self._parts.append(r.text)
        if r.cls == BREAK:
            self._saw_break = True
        elif r.cls == SPACE:
            self._saw_space = True
        self.doc.tokens.append(PendingToken(
            r.cls, r.text, r.canon, block, self._line, start, self._offset, r.markup, cell, r.script,
            *r[_TAIL:],
        ))

    def _tokenize(
        self, segments, fmt_segs, block, cell, raw_segs=None, *, before: str = ""
    ) -> None:
        if any(IMAGE_TAG in m for _, m in segments):
            self._tokenize_around_images(segments, fmt_segs, block, cell, raw_segs, before=before)
            return
        raw_key = tuple(raw_segs) if raw_segs is not None and any(r is not None for r in raw_segs) else None
        key = (
            tuple(segments),
            tuple(fmt_segs),
            raw_key,
            cell is not None,
            before,
        )
        records = LINES.get(key)
        if records is None:
            old_segments = segments
            segments, escaped = mathread.unescape(segments)
            if segments is not old_segments:
                fmt_segs = markalign.align_unescape(old_segments, segments, fmt_segs)
                base_raw = raw_segs if raw_segs is not None else [None] * len(old_segments)
                raw_segs = [
                    (
                        r
                        if pt == nt
                        else align_deleted_chunks(list(r) if r is not None else list(pt), pt, nt)
                    )
                    for (pt, _), (nt, _), r in zip(old_segments, segments, base_raw, strict=True)
                ]
            baseline = wholly_scripted(segments)
            if baseline:
                segments, fmt_segs = strip_baseline_scripts(segments, fmt_segs)
            pre_math_segs = segments
            projected = mathread.project_math(segments, escaped, baseline)
            segments, math_spans_out = projected.segs, projected.spans
            fmt_segs = markalign.align_project_math(
                pre_math_segs, segments, fmt_segs, math_spans_out, projected.sources, RUN_PIECE_TAG
            )
            if segments is not pre_math_segs and raw_segs is not None:
                raw_segs = align_raw_project_math(
                    pre_math_segs, segments, raw_segs, math_spans_out, MATH_SEG_TAG, RUN_PIECE_TAG
                )
            wrapped = not baseline and segments is not pre_math_segs and wholly_scripted(segments)
            if wrapped:
                # (a line its maths draws wholly raised or lowered is a baseline line too: `$^7$ $^7$`)
                segments, fmt_segs = strip_baseline_scripts(segments, fmt_segs)
            segments, fmt_segs, raw_segs = raise_glyph_letters(segments, fmt_segs, raw_segs)
            pre_caret_segs = segments
            segments, raw_segs = raise_carets(
                segments, lambda m: MATH_SEG_TAG in m or MATH_FOLD_TAG in m, raw_segs
            )
            if segments is not pre_caret_segs:
                fmt_segs = markalign.align_raise_carets(pre_caret_segs, segments, fmt_segs)
            segments, fmt_segs, raw_segs = self._apply_circled_segments(segments, fmt_segs, raw_segs)
            u, mk, u_fmt, u_raw = scan_text(segments, fmt_segs, raw_segs)
            self._records = []
            self._emit_line(
            u, mk, u_fmt, block, cell, u_raw,
            before=before, baseline=baseline,
        )
            records = stacks.canonical(tuple(self._records))
            records = mark_nary_and_group_only(records)
            if baseline or wrapped:
                # (the reading marks drop the wrapper script, the format marks keep it: once per line)
                records = tuple(
                    r._replace(marks=m, format_marks=f) for r in records for m, f in (split_wrapped(r.marks),)
                )
            if len(LINES) >= caps.LINES_MAX:
                LINES.clear()
            LINES[key] = records
        for r in records:
            self._add_record(r, block, cell)

    @staticmethod
    def _span_flags(run_at: list[int], run_mk: list[frozenset[str]], lo: int, hi: int, cls: str):
        if len(run_mk) == 1:
            m0 = run_mk[0]
            return (
                m0 - TAGS_NOT_MARKUP,
                MATH_FOLD_TAG in m0,
                cls == SPACE and SOFT_TAG in m0,
                MATH_BREAK_TAG in m0,
            )
        ms = (
            set(run_mk[bisect.bisect_right(run_at, lo) - 1 : bisect.bisect_left(run_at, hi)])
            if hi > lo
            else {frozenset()}
        )
        if hi > lo:
            work.add("emit_runs", len(ms))
        return (
            frozenset.intersection(*ms) - TAGS_NOT_MARKUP,
            any(MATH_FOLD_TAG in m for m in ms),
            cls == SPACE and any(SOFT_TAG in m for m in ms),
            any(MATH_BREAK_TAG in m for m in ms),
        )

    def _build_record(
        self,
        u: str,
        mk: list[frozenset[str]],
        u_fmt: list[frozenset[str]],
        u_raw: list[str] | None,
        run_at: list[int],
        run_mk: list[frozenset[str]],
        plain_line: bool,
        baseline: bool,
        opt_mark_at: Callable[[int, int], bool],
        nfc_cache: list[tuple[str, list[int] | None]],
        cls: str,
        text: str,
        canon: str,
        lo: int,
        hi: int,
        script: str,
        char_marks=None,
    ) -> stacks.Record:
        if len(run_mk) == 1 and not run_mk[0]:
            both, has_math_fold, has_soft, has_math_break = frozenset(), False, False, False
        else:
            # (a token's markup is that of the characters it draws: the edge that opens or closes a raised run
            # draws nothing, so `10<sup>2</sup>` is raised as `10²` is)
            d_lo, d_hi = lo, hi
            while d_lo < d_hi and is_edge(u, d_lo):
                d_lo += 1
            while d_hi > d_lo and is_edge(u, d_hi - 1):
                d_hi -= 1
            both, has_math_fold, has_soft, has_math_break = self._span_flags(
                run_at, run_mk, d_lo, d_hi, cls
            )
        if has_math_break:
            cls, text, canon = BREAK, "\n", "\n"
        if cls == MARK and has_math_fold and on_a_base_of_the_span(mk, lo, ucd.isdigit(text[:1])):
            cls = SYM
        opt_mark = opt_mark_at(lo, hi)
        sign_after = 0 <= lo < hi <= len(mk) and "sign_after" in mk[lo]
        comb_site: int | None = None
        if 0 <= lo < hi <= len(mk):
            if "sub" in mk[lo]:
                both = both | {"sub"}
            for tag in mk[lo]:
                if isinstance(tag, str) and tag.startswith("comb:"):
                    comb_site = int(tag[5:])
                    break
        if both:
            both, colspan, in_figure, in_figure_region, in_table_caption = strip_annotations(both)
        else:
            colspan, in_figure, in_figure_region, in_table_caption = None, False, False, False
        typo_dash = (
            0 <= lo < hi <= len(u)
            and cls == SYM
            and hi == lo + 1
            and u[lo] in TYPO_DASHES
        )
        ch_lo = u[lo] if 0 <= lo < hi <= len(u) and hi == lo + 1 else ""
        ch_nfc = ch_lo if ch_lo.isascii() else ucd.normalize("NFC", ch_lo)
        fullwidth_sep = (
            0 <= lo < hi <= len(u)
            and (
                (cls == SYM and hi == lo + 1 and ch_nfc in CJK_SEPARATORS and ch_lo not in TYPO_DASHES)
                or (cls == QTY and FULLWIDTH_COMMA in u[lo:hi])
            )
        )
        inline_mark = (
            cls == MARK and 0 <= lo < hi <= len(u) and not any(is_open(u, x) for x in range(lo, hi))
            and "sup" not in both and all(ch in GLUED_MARKS for ch in text)
        )
        folded_dash = cls == SYM and text == "-" and hi == lo + 1 and u[lo] != "-" and not typo_dash
        tok_marks = (
            (frozenset(),) * len(text)
            if plain_line and cls != WORD
            else self._resolve_tok_marks(u, mk, u_fmt, lo, hi, cls, text, char_marks, plain_line)
        )
        if not plain_line and cls in (MARK, SYM, QTY) and isinstance(tok_marks, tuple) and tok_marks:
            if all("sup" in m for m in tok_marks):
                both = both | SUP_MARK
            elif all("sub" in m for m in tok_marks):
                both = both | SUB_MARK
        if u_raw is not None and cls not in (WRAP, BREAK) and 0 <= lo < hi <= len(u_raw):
            raw_slice = "".join(u_raw[k] for k in range(lo, hi) if not is_edge(u, k))
            has_empty = any(u_raw[k] == "" for k in range(lo, hi) if not is_edge(u, k))
            if raw_slice or has_empty:
                text = raw_slice
        if (
            baseline
            or cls in (WORD, QTY)
            or (
                cls in (MARK, SYM)
                and (
                    bool(both)
                    or (bool(canon) and classes.glyph_kind(canon[0]) is not None)
                    or (bool(text) and classes.glyph_kind(text[0]) is not None)
                )
            )
        ):
            canon, both = normalize_script_glyph_token(
                text, canon, both, baseline=baseline
            )
        hex_literal = cls == WORD and bool(READER_HEX_LITERAL_RE.fullmatch(canon))
        if cls == QTY and not SLASHES_SET.isdisjoint(canon):
            both = both - SCRIPT_MARKS
        tab = cls == SPACE and "\t" in text
        left_operand, pm_value_before = sign_flags(u, lo, hi, cls, self._records, nfc_cache)
        return stacks.Record(
            cls, text, canon, both, script, has_math_fold, has_soft, tok_marks,
            opt_mark, sign_after, typo_dash, inline_mark, folded_dash, comb_site, colspan,
            in_figure, in_figure_region, in_table_caption, hex_literal, tab,
            fullwidth_sep=fullwidth_sep,
            left_operand=left_operand,
            pm_value_before=pm_value_before,
        )

    @staticmethod
    def _resolve_tok_marks(u, mk, u_fmt, lo, hi, cls, text, char_marks, plain_line):
        if plain_line:
            tok_marks: object = (frozenset(),) * len(text)
            if cls == WORD and 0 <= lo < hi <= len(mk):
                forms: dict[frozenset, frozenset] = {}
                raised = [
                    forms.setdefault(mk[k], mk[k] & {"sup", "sub"})
                    for k in range(lo, hi)
                    if not is_edge(u, k)
                ]
                if any(raised) and len(raised) == len(text):
                    tok_marks = tuple(raised)
            return tok_marks
        return char_marks if char_marks is not None else markalign.slice_marks(u, u_fmt, lo, hi, text)

    def _emit_line(
        self,
        u: str,
        mk: list[frozenset[str]],
        u_fmt: list[frozenset[str]],
        block: int,
        cell,
        u_raw: list[str] | None = None,
        *,
        before: str = "",
        baseline: bool = False,
    ) -> None:
        """The emit phase of `_tokenize`: scans `u`, folds the records, and adds one token per record."""
        run_at: list[int] = []
        run_mk: list[frozenset[str]] = []
        for x, m in enumerate(mk):
            if not run_mk or m != run_mk[-1]:
                run_at.append(x)
                run_mk.append(m)
        plain_line = not any(u_fmt)
        for site_idx, (c_lo, c_hi) in enumerate(comb_spans(u)):
            tag = f"comb:{site_idx}"
            for k in range(c_lo, c_hi):
                mk[k] = mk[k] | {tag}
        recs: list[tuple] = []
        opt_spans: list[tuple[int, int]] = []
        tokenize_line(
            u, mk, lambda *r: recs.append(r), before=before, opt_spans=opt_spans
        )
        recs = fold_records(u, recs, u_fmt=None if plain_line else u_fmt)
        opt_mark_at = _within_a_span(opt_spans)
        nfc_cache: list[tuple[str, list[int] | None]] = []
        for r in recs:
            self._records.append(
                self._build_record(
                    u, mk, u_fmt, u_raw, run_at, run_mk,
                    plain_line, baseline, opt_mark_at, nfc_cache, *r,
                )
            )

    def finish(self) -> Document:
        self.flush()
        # a wrapped word across a <br>: "-" ending a line, a lowercase Word beginning the next
        join_wraps(self.doc, True)
        pending = self.doc.tokens
        if self._saw_break:
            mark_wrap_ok(pending)
        if self._saw_space:
            mark_free_blanks(pending)
        self.doc.tokens = [p.to_token() for p in pending]
        self.doc.text = "".join(self._parts)
        return self.doc


def _within_a_span(spans: list[tuple[int, int]]) -> Callable[[int, int], bool]:
    """Whether `[lo, hi)` lies within one of `spans`, by one sort and a bisection per query: the spans that
    open at or before `lo` contain it iff the furthest of their ends reaches `hi` (D7: the work of a line is
    linear in it up to a log, however many optional sites it holds)."""
    if not spans:
        return lambda lo, hi: False
    ordered = sorted(spans)
    opens = [o_lo for o_lo, _ in ordered]
    reach: list[int] = []
    for _, o_hi in ordered:
        reach.append(max(o_hi, reach[-1]) if reach else o_hi)

    def within(lo: int, hi: int) -> bool:
        k = bisect.bisect_right(opens, lo)
        return k > 0 and reach[k - 1] >= hi

    return within


# where a record's fields that a pending token takes in the same order begin (`math` onward)
_TAIL = stacks.Record._fields.index("math")
