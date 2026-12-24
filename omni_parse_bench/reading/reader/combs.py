"""The reader's comb rule (`comb_runs`): a form field drawn as one box per character is read as the characters
joined, so a gold `185052505611913` and a page `1 8 5 0 5 2 5 0 5 6 1 1 9 1 3` or `|1|8|5|0|5|` agree. A run
of three or more boxes with one spacing is a comb: the page and the gold are read both joined and as written,
and a positive claim passes on either (docs/scoring/reader.md, "Two readings").
"""

import regex as re
from omni_parse_bench.reading.classes import (
    FRACTION_SLASH_CHAR,
    GROUP_MARKS,
    READER_COMB_BAR_SPACE_RE,
    READER_COMB_FIELD_RE,
    READER_COMB_ONE_RE,
    READER_COMB_PARTS_RE,
    READER_COMB_RUN_RE,
    READER_COMB_SEP_RE,
    READER_COMB_SINGLES_RE,
    READER_COMB_SPACED_SEP_RE,
)
from omni_parse_bench.reading import ucd

MIN_COMB_BOXES = 3
_RUN = READER_COMB_RUN_RE
_FIELD = READER_COMB_FIELD_RE
_SPACED_SEPARATOR = READER_COMB_SPACED_SEP_RE
_PARTS = READER_COMB_PARTS_RE
_SINGLES = READER_COMB_SINGLES_RE


def _join_field(m: re.Match, decimal: bool = True) -> str:
    """A segmented field with the spaces round its printed separators taken out, and the single digits of a
    piece joined, where a separator qualifies: `,` or `.` with a space either side; `/` or `-` with a space
    either side, twice in the field or with a piece of single digits on both sides. A list
    (`1, 2, 3`) and a range (`10 - 20`) are kept."""
    parts = _PARTS.split(m["f"])
    pieces, seps = parts[0::2], parts[1::2]
    combed = [bool(_SINGLES.search(x)) for x in pieces]
    keep = []
    for k, sep in enumerate(seps):
        spaced = sep.startswith(" ") and sep.endswith(" ")  # `.31` or `- 38` one-sided is no box separator
        if sep.strip() in GROUP_MARKS:
            # Number with decimal point (`1.5 , 3`) is not a segmented field.
            point = "." in seps[: k + _NEXT_TWO]
            keep.append(spaced and not point and (decimal or sep.strip() == "."))
        else:
            # Spaced slash/hyphen stays only for dates (`a / b / c`) or combs on both sides.
            same = [x.replace(FRACTION_SLASH_CHAR, "/") for x in seps]
            keep.append(spaced and (same.count(same[k]) > 1 or (combed[k] and combed[k + 1])))
    if not any(keep):
        return m["f"]
    out = []
    for k, piece in enumerate(pieces):
        near = (k > 0 and keep[k - 1]) or (k < len(seps) and keep[k])
        out.append(_SINGLES.sub(lambda x: x[0].replace(" ", ""), piece) if near else piece)
        if k < len(seps):
            out.append(seps[k].strip() if keep[k] else seps[k])
    return "".join(out)


def _classify_comb(m: re.Match) -> tuple[bool, int, int] | None:
    """Classify one `_RUN` match into `(is_barred, lo, hi)`, or `None` if it is not a comb.

    Single home shared by `comb_spans` (space-separated comb sites) and `join_combs` (barred combs).
    Note: the trailing-unit-letter rule (`boxes[-1].isupper()`) is script-specific (caseless scripts
    excluded).
    """
    run = m["run"]
    barred = "|" in run or "|" in m["open"] or "|" in m["close"]
    lo, hi = m.span("run")
    boxes = READER_COMB_ONE_RE.findall(run)
    # one minimum for every class: three or more boxes, one spacing throughout
    if len(boxes) < MIN_COMB_BOXES or len(set(READER_COMB_SEP_RE.findall(run))) != 1:
        return None
    if not barred:
        if not ucd.isdigit(boxes[-1]) and ucd.isdigit(boxes[-2]):
            cut = run.rindex(boxes[-1])
            hi = lo + len(run[:cut].rstrip(" |"))
    return barred, lo, hi


_NEXT_TWO = 2
_MIN_COMB_CHARS = 3


def comb_spans(s: str) -> list[tuple[int, int]]:
    """Character `(start, end)` spans of space-separated comb runs matched by `_RUN`."""
    if len(s) < _MIN_COMB_CHARS or " " not in s:
        return []
    nfc_src: list[int] | None = None
    nfc_end: list[int] | None = None
    if not s.isascii() and ucd.normalize("NFC", s) != s:
        out: list[str] = []
        nfc_src = []
        nfc_end = []
        for cm in ucd.cluster_spans(s):
            a, b = cm.span()
            cl = ucd.normalize("NFC", s[a:b])
            out.append(cl)
            nfc_src.extend([a] * len(cl))
            nfc_end.extend([b] * len(cl))
        s = "".join(out)
    spans: list[tuple[int, int]] = []
    for m in _RUN.finditer(s):
        info = _classify_comb(m)
        if info is not None and not info[0]:
            lo, hi = info[1], info[2]
            if nfc_src is not None and nfc_end is not None and hi > lo:
                lo, hi = nfc_src[lo], nfc_end[hi - 1]
            spans.append((lo, hi))
    return spans


def join_combs(s: str, decimal: bool = True) -> str:
    """`s` with every barred comb (`|1|8|5|`) and segmented field (`12 / 03 / 1980`) written joined;
    space-separated combs (`1 8 5 0`, `A B`, `1 2`) stay spaced so `cell_build` represents each whole
    comb run as one 2-way optional site (joined or spaced)."""
    if len(s) < _MIN_COMB_CHARS or (" " not in s and "|" not in s):
        return s
    if not s.isascii() and ucd.normalize("NFC", s) != s:
        out: list[str] = []
        raw_clusters: list[str] = []
        for cm in ucd.cluster_spans(s):
            a, b = cm.span()
            raw_clusters.append(s[a:b])
            out.append(ucd.normalize("NFC", s[a:b]))
        s_nfc = "".join(out)
        # Apply comb joining on NFC string, mapping single-char boxes back to raw clusters so
        # callers using `subseq_marks` / `align_deleted_chunks` keep exact subsequence alignment.
        joined_nfc = join_combs(s_nfc, decimal=decimal)
        if joined_nfc == s_nfc:
            return s
        # Rebuild raw string by keeping only matched clusters in order
        if len(out) == len(s_nfc):
            # Walk `s_nfc` vs `joined_nfc` as a subsequence
            res: list[str] = []
            j = 0
            for idx_c, ch_c in enumerate(s_nfc):
                if j < len(joined_nfc) and ch_c == joined_nfc[j]:
                    res.append(raw_clusters[idx_c])
                    j += 1
            if j == len(joined_nfc):
                return "".join(res)
        return joined_nfc
    if _SPACED_SEPARATOR.search(s):
        s = _FIELD.sub(lambda m: _join_field(m, decimal), s)

    def join(m: re.Match) -> str:
        info = _classify_comb(m)
        if info is None or not info[0]:
            return m[0]
        run = m["run"]
        text = READER_COMB_BAR_SPACE_RE.sub("", run)
        barred = "|" in run
        opened = m["open"].rstrip() if m["open"] == "( " else m["open"]
        opened = "" if barred or m["open"] == "|" else opened
        closed = m["close"].lstrip() if m["close"] == " )" else m["close"]
        closed = "" if barred or m["close"] == "|" else closed
        return f"{opened}{text}{closed}"

    return _RUN.sub(join, s)
