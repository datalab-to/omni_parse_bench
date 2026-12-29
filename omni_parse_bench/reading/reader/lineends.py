"""The builder's line ends: a line break, soft hyphens at a line end, comb lines and runs, typed and drawn
bullets, and `flush`, which hands a finished line to the record emitter."""


from omni_parse_bench.reading.classes import (
    READER_INLINE_BLANKS,
    is_blank,
)

from .. import leaders
from .records import (
    BREAK,
    BULLET,
    BULLET_TAG,
    CODE_TEXT,
    Block,
    FmtSeg,
)
from .combs import join_combs
from .tags import (
    MATH_SEG_TAG,
)
from . import itemmarks
from .linescan import tokenize_line
from omni_parse_bench.reading.fold import bullet_box
from omni_parse_bench.reading.classes import (
    BOX_FILLS,
    BULLETS,
    SOFT_HYPHEN,
)
from omni_parse_bench.reading import ucd
from .pending import (
    IMAGE_TAG,
    OWN_MEANING,
    PendingToken,
    TAGS_NOT_MARKUP,
    align_deleted_chunks,
    strip_annotations,
)


def _raw_only_blanks(r) -> bool:
    return r is None or not "".join(r).strip(READER_INLINE_BLANKS)


def runs_of_marks(text: str, marks: list, kept: list) -> list:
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


class LineEnds:
    """The builder's line ends (a part of `Builder`)."""

    def line_break(self) -> None:
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]], [[]], [[]]]
        self._open[2].append([])
        self._open[3].append([])
        self._open[4].append([])

    def _settle_line_end_shy(self, lines: list, fmt_lines: list, raw_lines: list) -> None:
        """A soft hyphen that ends a line is a wrap hyphen; elsewhere it draws nothing. Whether the wrap
        rule takes the next line is `wraps.wrap_case_ok`'s to say."""
        from .wraps import wrap_case_ok, word_base

        for k, (line, fline, rline) in enumerate(zip(lines, fmt_lines, raw_lines, strict=True)):
            if not (line and line[-1][0][-1:] == SOFT_HYPHEN):
                continue
            nxt = next(
                (ln[0][0].lstrip(" \t\f") for ln in lines[k + 1 :] if ln and ln[0][0].strip(" \t\f")), ""
            )
            head = line[-1][0][:-1]
            base = word_base(head)
            if nxt and ucd.isalpha(base) and wrap_case_ok(nxt[0], base):
                line[-1] = (head + "-", line[-1][1])
            else:
                self._drop_line_end_shy(line, fline, rline)

    @staticmethod
    def _drop_line_end_shy(line: list, fline: list, rline: list) -> None:
        if line and line[-1][0][-1:] == SOFT_HYPHEN:
            piece = line[-1][0][:-1]
            f = fline[-1]
            rc = rline[-1]
            if piece:
                line[-1] = (piece, line[-1][1])
                fline[-1] = FmtSeg(f.chars[: len(piece)], f.in_code, f.inert, f.script_depth)
                if rc is not None:
                    rline[-1] = rc[: len(piece)]
            else:
                line.pop()
                fline.pop()
                rline.pop()

    def flush(self) -> None:
        if self._open is None:
            return
        kind, cell, lines, fmt_lines, raw_lines = self._open
        self._open = None
        self._settle_line_end_shy(lines, fmt_lines, raw_lines)
        first = len(self.doc.tokens)
        index = len(self.doc.blocks)
        emitted = False
        for line, fline, rline in zip(lines, fmt_lines, raw_lines, strict=True):
            line[:], fline[:], rline[:] = self._comb_line(line, fline, rline)
            while (
                line
                and line[-1][0] == " "
                and IMAGE_TAG not in line[-1][1]
                and _raw_only_blanks(rline[-1])
            ):
                line.pop()
                fline.pop()
                rline.pop()
            if line and line[-1][0][-1:] in READER_INLINE_BLANKS:
                trimmed = line[-1][0].rstrip(READER_INLINE_BLANKS)
                line[-1] = (trimmed, line[-1][1])
                f = fline[-1]
                fline[-1] = FmtSeg(f.chars[: len(trimmed)], f.in_code, f.inert, f.script_depth)
                if rline[-1] is not None and _raw_only_blanks(rline[-1][len(trimmed) :]):
                    rline[-1] = rline[-1][: len(trimmed)]
            # what the item is printed with is one `Bullet` token: the item's text starts the line
            b_end = 0
            while b_end < len(line) and BULLET_TAG in line[b_end][1]:
                b_end += 1
            printed = line[:b_end]
            if b_end:
                del line[:b_end]
                del fline[:b_end]
                del rline[:b_end]
            lead_drop = 0
            while (
                lead_drop < len(line)
                and not line[lead_drop][0].strip(READER_INLINE_BLANKS)
                and IMAGE_TAG not in line[lead_drop][1]
                and _raw_only_blanks(rline[lead_drop])
            ):
                lead_drop += 1
            if lead_drop:
                del line[:lead_drop]
                del fline[:lead_drop]
                del rline[:lead_drop]
            if line and line[0][0][:1] in READER_INLINE_BLANKS:
                old_len = len(line[0][0])
                trimmed = line[0][0].lstrip(READER_INLINE_BLANKS)
                line[0] = (trimmed, line[0][1])
                f = fline[0]
                fline[0] = FmtSeg(f.chars[old_len - len(trimmed) :], f.in_code, f.inert, f.script_depth)
                if rline[0] is not None and _raw_only_blanks(rline[0][: old_len - len(trimmed)]):
                    rline[0] = rline[0][old_len - len(trimmed) :]
            if not line and not printed:
                continue
            if emitted:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), cell, marks=(frozenset(),))
            elif self._last_block is not None:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None, marks=(frozenset(),))
            if printed:
                self._bullet(
                    "".join(x[0] for x in printed),
                    index,
                    printed[0][1] - TAGS_NOT_MARKUP,
                    cell,
                    synthesized=True,
                )
            # a marker typed at the start of an item's content, or after a typed bullet, is a bullet as at any
            # line start: the one the item draws sits outside its content (`1. 1. a`)
            before_bullet = ""
            while typed := self._typed_bullet(line, fline, rline):
                self._bullet(typed[0], index, typed[1], cell, canon=typed[2])
                before_bullet = typed[0][-1] if typed[0] and not is_blank(typed[0][-1]) else ""
            if line:
                self._tokenize(line, fline, index, cell, rline, before=before_bullet)
            self._line += 1
            emitted = True
        if emitted:
            self.doc.blocks.append(Block(kind, cell, first, len(self.doc.tokens)))
            self._last_block = index

    def _comb_line(self, line: list, fline: list, rline: list) -> tuple[list, list, list]:
        """A line's segments with each comb joined, read over the text of the line with inline markup removed
        (reader rule 4: `1 <b>2</b> 3` is `1 2 3`, a comb of `123`). A run of segments that carry a raised or
        lowered form or a math span is read on its own: that markup has a meaning. Every character keeps the
        markup it had; the blanks and bars the join deletes take theirs."""
        out: list = []
        fout: list = []
        rout: list = []
        run: list = []
        frun: list = []
        rrun: list = []
        for seg, fseg, rseg in [*zip(line, fline, rline, strict=True), (None, None, None)]:
            if seg is not None and not (seg[1] & OWN_MEANING):
                run.append(seg)
                frun.append(fseg)
                rrun.append(rseg)
                continue
            if run:
                r_out, f_out, raw_out = self._comb_run(run, frun, rrun)
                out.extend(r_out)
                fout.extend(f_out)
                rout.extend(raw_out)
            run, frun, rrun = [], [], []
            if seg is not None:
                out.append(seg)
                fout.append(fseg)
                rout.append(rseg)
        return out, fout, rout

    def _comb_run(self, run: list, frun: list, rrun: list) -> tuple[list, list, list]:
        text = "".join(t for t, _ in run)
        joined = join_combs(text, True)
        if joined == text:
            return run, frun, rrun
        self.doc.combed = True  # the page is also read as written (`combed`)
        marks = [m for t, m in run for _ in t]
        fmts = [fm for f in frun for fm in f.chars]
        codes = [f.in_code for f in frun for _ in f.chars]
        inerts = [f.inert for f in frun for _ in f.chars]
        src_chunks = [rc for (t, _), r in zip(run, rrun, strict=True) for rc in (r if r is not None else t)]
        kept, x = [], 0
        for ch in joined:
            while x < len(text) and text[x] != ch:
                x += 1
            if x == len(text):
                return run, frun, rrun  # not a deletion of characters: leave the line as it is
            kept.append(x)
            x += 1
        out_segs = runs_of_marks(text, marks, kept)
        aligned_all = align_deleted_chunks(src_chunks, text, joined)
        out_fsegs: list = []
        out_rsegs: list = []
        pos = 0
        for seg_t, _ in out_segs:
            sl = kept[pos : pos + len(seg_t)]
            out_fsegs.append(
                FmtSeg(
                    tuple(fmts[k] for k in sl),
                    any(codes[k] for k in sl),
                    any(inerts[k] for k in sl),
                    frun[0].script_depth if frun else (0, 0),
                )
            )
            out_rsegs.append(aligned_all[pos : pos + len(seg_t)] if aligned_all is not None else None)
            pos += len(seg_t)
        return out_segs, out_fsegs, out_rsegs

    def _typed_bullet(self, line: list, fline: list, rline: list) -> tuple[str, frozenset[str], str] | None:
        """The list marker a line is typed with (`1.`, `(1)`, `-`, `•`), taken off the line's first segments
        with the blanks after it: its printed text, its markup and its canon (the marker and one blank). The
        marker is the line's first word read by the line scanner (`itemmarks.is_typed_bullet`). A line that
        starts with text in a maths span, a code span or a raised or lowered run has none."""
        stop_tags = {MATH_SEG_TAG, CODE_TEXT, "sup", "sub"}
        # Find the first character of the unformatted prefix in O(1) without joining the whole line.
        ch0 = ""
        for text, markup in line:
            if markup & stop_tags:
                break
            if text:
                ch0 = text[0]
                break
        if not ch0:
            return None
        if ch0 in BOX_FILLS:
            full_text = "".join(text for text, _ in line)
            if bullet_box(full_text):
                lead_parts: list[str] = []
                box_len = 0  # characters read so far: the box is the first, empty segments count none
                for text, markup in line:
                    if markup & stop_tags:
                        break
                    lead_parts.append(text)
                    # Once we have ch0 + any trailing blanks + a non-blank, _take_marker needs no more.
                    if any(not is_blank(c) for c in text[1 if box_len == 0 else 0 :]):
                        break
                    box_len += len(text)
                lead = "".join(lead_parts)
                return self._take_marker(line, fline, lead, 1, f"{BULLETS[0]} ", rline)
        if not itemmarks.may_open_typed_bullet(ch0):
            return None
        # Collect only enough of the leading prefix to find `word`, trailing blanks, and (if leader) run end.
        is_leader_ch = ch0 in leaders.WEIGHTS
        lead_parts = []
        word: int | None = None
        seen_after_word_nonblank = False
        leader_done = not is_leader_ch
        total_len = 0
        for text, markup in line:
            if markup & stop_tags:
                break
            lead_parts.append(text)
            if word is None:
                for off, ch in enumerate(text):
                    if is_blank(ch):
                        word = total_len + off
                        break
            if word is not None and not seen_after_word_nonblank:
                start_off = max(0, word - total_len)
                for ch in text[start_off:]:
                    if not is_blank(ch):
                        seen_after_word_nonblank = True
                        break
            if not leader_done:
                for ch in text:
                    if ch != ch0 and not is_blank(ch):
                        leader_done = True
                        break
            total_len += len(text)
            if word is not None and seen_after_word_nonblank and leader_done:
                break
        if not word:
            return None
        lead = "".join(lead_parts)
        if is_leader_ch:
            k_run = 0
            while k_run < len(lead) and (lead[k_run] == ch0 or is_blank(lead[k_run])):
                k_run += 1
            if leaders.is_leader(lead[:k_run]):
                return None
        parts: list[tuple[str, str]] = []
        tokenize_line(
            lead[:word],
            [frozenset()] * word,
            lambda cls, text, *_: parts.append((cls, text)),
        )
        if not itemmarks.is_typed_bullet(parts):
            return None
        return self._take_marker(line, fline, lead, word, lead[:word] + " ", rline)

    @staticmethod
    def _take_marker(line: list, fline: list, lead: str, word: int, canon: str, rline: list | None = None):
        """Pop the marker (the first `word` characters of `lead`) and the blanks after it off the
        line's first segments: its printed text, its markup and its canon."""
        size = word
        while size < len(lead) and is_blank(lead[size]):
            size += 1
        markup = line[0][1] - TAGS_NOT_MARKUP
        printed = lead[:size]
        drop = 0
        left = size
        while left:
            text, seg_markup = line[drop]
            f = fline[drop]
            if len(text) <= left:
                left -= len(text)
                drop += 1
                continue
            line[drop] = (text[left:], seg_markup)
            fline[drop] = FmtSeg(f.chars[left:], f.in_code, f.inert, f.script_depth)
            left = 0
        if drop:
            del line[:drop]
            del fline[:drop]
            if rline is not None:
                del rline[:drop]
        if rline is not None and not left and rline and rline[0] is not None:
            rline[0] = rline[0][left:]
        return printed, markup, canon

    def _bullet(
        self,
        printed: str,
        block: int,
        markup: frozenset[str],
        cell,
        canon: str | None = None,
        *,
        synthesized: bool = False,
    ) -> None:
        """The `Bullet` token of what an item is printed with: synthesized `<ul>`/`<ol>` bullets have
        `text=""` and `canon=printed`; typed bullets keep their source `printed` in `text` and `doc.text`."""
        text = "" if synthesized else printed
        start = self._offset
        self._offset += len(text)
        if text:
            self._parts.append(text)
        end = start + len(text)
        canon = canon or printed
        # the marker's own tokens, cut by the reader's one line scanner, so a claim that writes it meets them
        parts: list[tuple[str, str, str]] = []
        tokenize_line(
            canon,
            [frozenset()] * len(canon),
            lambda cls, text_, canon_, *_: parts.append((cls, text_, canon_)),
        )
        clean_mk, colspan, in_figure, in_figure_region, in_table_caption = strip_annotations(markup)
        self.doc.tokens.append(
            PendingToken(
                BULLET,
                text,
                canon,
                block,
                self._line,
                start,
                end,
                clean_mk,
                cell,
                parts=tuple(parts),
                colspan=colspan,
                in_figure=in_figure,
                in_figure_region=in_figure_region,
                in_table_caption=in_table_caption,
            )
        )
