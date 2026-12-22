"""One linear scan of a raw output, before any parse: how much of it is markup, how deep the elements and
the TeX groups nest, how many elements it opens and how many formatting elements it leaves unbalanced.
The caps of `scorers/unit_tests/degenerate.py` read these numbers; nothing here reads the page's text."""

import collections
from typing import NamedTuple

from .. import fold
from ..caps import MAX_DEPTH, MAX_ELEMENTS, MAX_GROUPS, MAX_RAW, MAX_TEXT, MAX_UNCLOSED
from ..classes import READER_RAW_BRACE_RE
from .htmltree import FORMATTING_TAGS, VOID_TAGS

_BRACE = READER_RAW_BRACE_RE
_RAWTEXT_TAGS = frozenset(("script", "style", "textarea", "title"))
_ASCII_ALPHA = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_TAG_NAME_CHARS = _ASCII_ALPHA | frozenset("0123456789:-")
_WHITESPACE = frozenset(" \t\n\r\f")
# Formatting elements governed by MAX_UNCLOSED (not counted toward MAX_DEPTH).
_UNCLOSED_DEPTH_EXEMPT = FORMATTING_TAGS | frozenset(("nobr", "strike"))
# Closing tags that HTML5 can synthesize elements for even when no matching start tag is tracked.
_KEEP_STRAY_CLOSE = frozenset(("p", "br"))


class Markup(NamedTuple):
    """Per-page markup counts: (chars, elements, depth, peak_unclosed, stray_closes)."""

    chars: int
    elements: int
    depth: int
    peak_unclosed: int
    stray_closes: int


def _skip_tag_end(value: str, i: int, n: int, missing_q: dict[str, bool]) -> tuple[int, bool]:
    """Scan attributes from index `i` (just after tag name) to closing `>`.

    Respects single-quoted, double-quoted (opened only after `=` plus optional whitespace, matching the
    HTML5 tokenizer), and unquoted attribute values so `<` or `>` inside quotes never breaks tag scanning.
    Tracks exhausted quote chars in `missing_q` so unclosed quotes stay O(n).
    Returns `(end_index_excl, has_trailing_slash)`, `(-1, False)` when unclosed, or `(-2, False)` when no
    `>` exists anywhere in `value[i:]`.
    """
    gt = value.find(">", i)
    if gt == -1:
        return -2, False
    seg = value[i:gt]
    if '"' not in seg and "'" not in seg:
        return gt + 1, seg.rstrip().endswith("/")
    last_non_ws = ""
    after_eq = False
    while i < n:
        ch = value[i]
        if ch == ">":
            return i + 1, last_non_ws == "/"
        if ch == "=":
            after_eq = True
            last_non_ws = ch
            i += 1
            continue
        if (ch == '"' or ch == "'") and after_eq:
            if missing_q.get(ch):
                return -1, False
            close_q = value.find(ch, i + 1)
            if close_q == -1:
                missing_q[ch] = True
                return -1, False
            i = close_q + 1
            last_non_ws = ch
            after_eq = False
            continue
        if ch not in _WHITESPACE:
            last_non_ws = ch
            after_eq = False
        i += 1
    return -1, False


def _find_rawtext_close(value: str, i: int, n: int, tag: str) -> int:
    """Return index of matching `</tag` closing tag (or `n` if unclosed)."""
    tlen = len(tag)
    while i < n:
        at = value.find("</", i)
        if at == -1:
            return n
        p = at + 2
        if p + tlen <= n and fold.fold_case(value[p : p + tlen]) == tag:
            after = value[p + tlen : p + tlen + 1]
            if not after or after in _WHITESPACE or after in (">", "/"):
                return at
        i = p
    return n


def _scan_markup(value: str, collect_stray: bool = False) -> tuple[Markup, list[tuple[int, int]]]:
    """The markup numbers of `value`, one linear HTML5-like pass.

    Handles comments, CDATA/declarations, quoted attributes containing `<` or `>`, rawtext bodies
    (`script`, `style`, `textarea`, `title`), and HTML5 self-closing rules (`/>` only closes void
    elements). Consumes spans monotonically so `chars <= len(value)`.
    When `collect_stray` is True, also returns `(start, end)` byte spans of stray closing tags whose
    name has no open element of that name (excluding `</p>`, `</br>`, `</nobr>`, `</strike>`).
    """
    n = len(value)
    i = chars = depth = deepest = elements = peak_unclosed = stray_closes = 0
    unclosed: collections.Counter = collections.Counter()
    open_counts: collections.Counter = collections.Counter()
    missing_q: dict[str, bool] = {}
    stray_spans: list[tuple[int, int]] = []
    find = value.find
    while i < n:
        lt = find("<", i)
        if lt == -1 or lt + 1 >= n:
            break
        nxt = value[lt + 1]
        if nxt == "!":
            if value.startswith("<!--", lt):
                end = find("-->", lt + 4)
                end = n if end == -1 else end + 3
            elif value.startswith("<![CDATA[", lt):
                end = find("]]>", lt + 9)
                end = n if end == -1 else end + 3
            else:
                end = find(">", lt + 2)
                end = n if end == -1 else end + 1
            chars += end - lt
            i = end
            continue
        if nxt == "?":
            end = find(">", lt + 2)
            end = n if end == -1 else end + 1
            chars += end - lt
            i = end
            continue
        close = nxt == "/"
        p = lt + (2 if close else 1)
        if p >= n or value[p] not in _ASCII_ALPHA:
            i = lt + 1
            continue
        gt = find(">", p)
        if gt == -1:
            break
        raw_seg = value[p:gt]
        if '"' not in raw_seg and "'" not in raw_seg and "<" not in raw_seg:
            name = raw_seg.split(None, 1)[0].rstrip("/").translate(_ASCII_LOWER)
            end, selfclose = gt + 1, raw_seg.rstrip().endswith("/")
        else:
            q = p + 1
            while q < n and value[q] in _TAG_NAME_CHARS:
                q += 1
            name = fold.fold_case(value[p:q])
            end, selfclose = _skip_tag_end(value, q, n, missing_q)
            if end == -2:
                break
            if end == -1:
                i = lt + 1
                continue
            # If an unquoted attribute contains `<` (e.g. `<y aaa <b>`), `htmltree._STRAY_LT` turns the
            # earlier `<` into `&lt;`, so treat it as stray text and rescan from `lt + 1`.
            if "<" in value[q:end] and '"' not in value[q:end] and "'" not in value[q:end]:
                i = lt + 1
                continue
        chars += end - lt
        i = end
        void_close = selfclose and name in VOID_TAGS
        if not close:
            elements += 1
        is_stray = False
        if name in _UNCLOSED_DEPTH_EXEMPT and not void_close:
            if close:
                if unclosed[name] > 0:
                    unclosed[name] -= 1
                else:
                    stray_closes += 1
                    is_stray = True
            else:
                unclosed[name] += 1
                peak_unclosed = max(peak_unclosed, unclosed[name])
        if close:
            if name not in _UNCLOSED_DEPTH_EXEMPT:
                if open_counts[name] > 0:
                    open_counts[name] -= 1
                    depth = max(0, depth - 1)
                else:
                    is_stray = True
                    if name == "p":
                        # In HTML5, a stray `</p>` inserts an empty `<p></p>` element at depth + 1.
                        deepest = max(deepest, depth + 1)
            if collect_stray and is_stray and name not in _KEEP_STRAY_CLOSE:
                stray_spans.append((lt, end))
        elif not void_close and name not in VOID_TAGS:
            if name not in _UNCLOSED_DEPTH_EXEMPT:
                open_counts[name] += 1
                depth += 1
                deepest = max(deepest, depth)
            if name in _RAWTEXT_TAGS:
                i = _find_rawtext_close(value, i, n, name)
    return Markup(chars, elements, deepest, peak_unclosed, stray_closes), stray_spans


def markup(value: str) -> Markup:
    """The markup numbers of `value`, one linear HTML5-like pass."""
    return _scan_markup(value, collect_stray=False)[0]


def strip_spans(value: str, spans: list[tuple[int, int]]) -> str:
    """Remove sorted non-overlapping `(start, end)` spans from `value` in one linear pass."""
    if not spans:
        return value
    parts: list[str] = []
    pos = 0
    for lo, hi in spans:
        if lo > pos:
            parts.append(value[pos:lo])
        pos = hi
    if pos < len(value):
        parts.append(value[pos:])
    return "".join(parts)


def measure_clean(h: str) -> tuple[int, int, int, int, int, int, str | None, str]:
    """Like `measure`, plus `h` with stray end tags removed (for under-cap `html5lib.parse`)."""
    raw_len = len(h)
    stray_spans: list[tuple[int, int]] = []
    if "<" in h:
        stats, stray_spans = _scan_markup(h, collect_stray=True)
        raw_text_len = max(0, raw_len - stats.chars)
        depth, peak_unclosed, stray_closes, elements = (
            stats.depth, stats.peak_unclosed, stats.stray_closes, stats.elements,
        )
    else:
        raw_text_len, depth, peak_unclosed, stray_closes, elements = raw_len, 0, 0, 0, 0
    g_depth = group_depth(h) if "{" in h else 0
    over_cap: str | None = None
    if raw_len > MAX_RAW:
        over_cap = f"raw output over {MAX_RAW:,} characters"
    elif raw_text_len > MAX_TEXT:
        over_cap = f"text over {MAX_TEXT:,} characters"
    elif depth > MAX_DEPTH:
        over_cap = f"nesting deeper than {MAX_DEPTH} elements"
    elif peak_unclosed > MAX_UNCLOSED or stray_closes > MAX_UNCLOSED:
        over_cap = f"more than {MAX_UNCLOSED:,} unbalanced formatting elements"
    elif g_depth > MAX_GROUPS:
        over_cap = f"braces nested deeper than {MAX_GROUPS} groups"
    elif elements > MAX_ELEMENTS:
        over_cap = f"more than {MAX_ELEMENTS:,} elements"
    cleaned = h if over_cap is not None or not stray_spans else strip_spans(h, stray_spans)
    return raw_text_len, depth, peak_unclosed, stray_closes, elements, g_depth, over_cap, cleaned


def group_depth(value: str) -> int:
    """The deepest nesting of `{ }` in `value`: one linear scan, no reading of the page."""
    depth = deepest = 0
    for m in _BRACE.finditer(value):
        c = m[0]
        if c == "{":
            depth += 1
            if depth > deepest:
                deepest = depth
        elif c == "}":
            depth = max(0, depth - 1)
    return deepest


def measure(h: str) -> tuple[int, int, int, int, int, int, str | None]:
    """Return `(raw_text_len, depth, peak_unclosed, stray_closes, elements, group_depth, over_cap)`."""
    raw_len = len(h)
    if "<" in h:
        stats = markup(h)
        raw_text_len = max(0, raw_len - stats.chars)
        depth, peak_unclosed, stray_closes, elements = (
            stats.depth, stats.peak_unclosed, stats.stray_closes, stats.elements,
        )
    else:
        raw_text_len, depth, peak_unclosed, stray_closes, elements = raw_len, 0, 0, 0, 0
    g_depth = group_depth(h) if "{" in h else 0
    over_cap: str | None = None
    if raw_len > MAX_RAW:
        over_cap = f"raw output over {MAX_RAW:,} characters"
    elif raw_text_len > MAX_TEXT:
        over_cap = f"text over {MAX_TEXT:,} characters"
    elif depth > MAX_DEPTH:
        over_cap = f"nesting deeper than {MAX_DEPTH} elements"
    elif peak_unclosed > MAX_UNCLOSED or stray_closes > MAX_UNCLOSED:
        over_cap = f"more than {MAX_UNCLOSED:,} unbalanced formatting elements"
    elif g_depth > MAX_GROUPS:
        over_cap = f"braces nested deeper than {MAX_GROUPS} groups"
    elif elements > MAX_ELEMENTS:
        over_cap = f"more than {MAX_ELEMENTS:,} elements"
    return raw_text_len, depth, peak_unclosed, stray_closes, elements, g_depth, over_cap
