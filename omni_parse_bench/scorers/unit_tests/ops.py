"""Shared operations on matches in a page's token stream."""

import functools
from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
import os
from typing import Any

from omni_parse_bench import chain, page, tables
from omni_parse_bench.math import katexread, mathspans
from omni_parse_bench.chain import (
    CASED,
    WORDS,
    before,
    cell_key,
    cells,
    equiv,
    page_cache as _chain_page_cache,
    site_readings as _chain_site_readings,
    tokens_of_gold as _chain_tokens_of_gold,
    tokens_of_gold_base as _chain_tokens_of_gold_base,
)
from omni_parse_bench.chain.core import (
    Window,
    is_optional_site,
    tokens_empty as _chain_tokens_empty,
)
from omni_parse_bench.chain.search import BLANKS, covered as _chain_covered
from omni_parse_bench.chain.cost import PAGE as _COST_PAGE, free_for as _cost_free_for
from omni_parse_bench.chain.windows import windows_paired
from omni_parse_bench.reading import classes, fold, views
from omni_parse_bench.reading.reader import (
    BREAK,
    BULLET,
    QTY,
    SPACE,
    SYM,
    WORD,
    Token,
)
from omni_parse_bench.scorers.unit_tests import schema

__all__ = [
    "cell_keys",
    "cell_matches",
    "count",
    "empty_gap",
    "found",
    "match",
    "match_math",
    "non_overlapping",
    "opens_with",
    "page_cache",
    "page_end",
    "printed_gap",
    "seq",
    "tokens_empty",
    "tokens_of_gold",
]


def _resolve_point(point: str) -> str:
    return WORDS if point == "folded" else CASED if point == "cased" else point


def match(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    relaxed_edges: bool = False,
) -> list[Window]:
    """Find windows within the budget; increasing the budget cannot remove a match.

    `point` accepts `'folded'` / `'cased'` (`laws.md#cased-keeps-character-case-while-folded-folds-it`) or
    chain points.
    With `relaxed_edges` (`laws.md#a-format-claim-is-a-claim-on-an-attribute-of-located-cells`), drops
    `word_edges` and `window_edges`.
    """
    return windows_paired(gold, out, _resolve_point(point), k, relaxed_edges=relaxed_edges)


def non_overlapping(windows: Iterable[Window]) -> list[Window]:
    """Choose the most non-overlapping windows, with touching edges allowed."""
    end = (-1, -1)
    selected = []
    for window in sorted(windows, key=lambda w: (w.last, w.hi, w.first, w.lo)):
        if (window.first, window.lo) >= end:
            selected.append(window)
            end = (window.last, window.hi)
    return selected


def count(
    gold: list[Token],
    out: list[Token],
    point: str,
    lo: int,
    hi: int | None = None,
    *,
    k: int = 0,
    mandatory: int | None = None,
) -> bool:
    """Count non-overlapping windows (`laws.md#repeat-verdict-rule-agrees-with-present-and-absent`);
    widening the accepted range preserves a pass."""
    if k < 0:
        raise ValueError("count requires a non-negative budget")
    if lo < 0 or (hi is not None and hi < lo):
        raise ValueError("count requires a non-negative, ordered range")
    if k > 0 and (lo, hi) not in ((1, None), (0, 0)):
        raise ValueError("counting is forbidden above a zero budget: only [1, inf) and [0, 0] are defined")
    total = len(non_overlapping(match(gold, out, point, k)))
    low = total if mandatory is None else min(mandatory, total)
    return total >= lo and (hi is None or low <= hi)


def page_end(out: Sequence[Token]) -> Window:
    """A closing anchor standing for the end of the page token stream."""
    return Window(len(out), len(out), 0, 0, 0)


def optional_tokens(out: Sequence[Token]) -> frozenset[int]:
    """The indices of the tokens whose every cell is an optional site (a footnote mark in whatever form the
    page writes it: a `<sup>`, a raised glyph after a word): the cells of the loosest point say which."""
    pc = page_cache()
    cache_key = ("optional_tokens", id(out))
    if pc is not None and (cached := pc.get(cache_key)) is not None and cached[0] is out:
        return cached[1]

    held: dict[int, bool] = {}
    for c in chain.cells(out, WORDS, gold=False):
        held[c.tok] = held.get(c.tok, True) and (chain.free_for(chain.PAGE, c) or c.kind == "m")
    # only a raised glyph the page leaves as a symbol (`x²`): a `<sup>` is a Mark or a number by its own rule
    result = frozenset(i for i, optional in held.items() if optional and out[i].cls == SYM)
    if pc is not None:
        pc[cache_key] = (out, result)
    return result


def tokens_empty(
    tokens: Sequence[Token],
    optional: frozenset[int] = frozenset(),
    base: int = 0,
    *,
    keep_struck: bool = False,
) -> bool:
    """Whether `tokens` holds no visible content (delegating to `chain.core.tokens_empty`)."""
    return _chain_tokens_empty(tokens, optional, base, keep_struck=keep_struck)


def _slice_empty(
    out: Sequence[Token],
    lo: int,
    hi: int,
    optional: frozenset[int] | None = None,
) -> bool:
    """Whether `out[lo:hi]` holds no value, using the page's cached `optional_tokens`."""
    opt = optional_tokens(out) if optional is None else optional
    return tokens_empty(out[lo:hi], opt, lo)


def empty_gap(out: Sequence[Token], left: Window, right: Window) -> bool:
    """Whether the stream between `left` and `right` holds no value."""
    return _slice_empty(out, left.last + 1, right.first)


def printed_gap(
    out: Sequence[Token],
    left: Window,
    right: Window,
    printed_gold: list[Token],
    point: str,
) -> bool:
    """Whether the stream between `left` and `right` is empty, or empty after removing one copy of the
    printed placeholder."""
    opt = optional_tokens(out)
    base = left.last + 1
    if _slice_empty(out, base, right.first, opt):
        return True
    gap_tokens = list(out[base : right.first])
    for w in windows_paired(printed_gold, gap_tokens, _resolve_point(point), 0):
        if _slice_empty(out, base, base + w.first, opt) and _slice_empty(
            out, base + w.last + 1, right.first, opt
        ):
            return True
    return False


def _drop_contained(
    layers: list[list[Window]],
    anchor_texts: Sequence[Sequence[str]] | None,
) -> list[list[Window]]:
    """Drop any window that lies inside a strictly wider window of a different anchor text in another layer of
    the same `seq` (one span of the page plays one role), regardless of quantifier or edit budget. A
    copy of the same anchor text (a stop that is the label with its item number) does not take it.

    Runs in O(L * W log W) via a sorted-interval sweep tracking the two widest distinct-text containers."""
    if anchor_texts is None:
        return layers
    cleaned: list[list[Window]] = []
    for i, (layer, texts_i) in enumerate(zip(layers, anchor_texts, strict=True)):
        others = sorted(
            (
                (o.first, o.last, to)
                for j, (other, texts_j) in enumerate(zip(layers, anchor_texts, strict=True))
                if j != i
                for o, to in zip(other, texts_j, strict=True)
            ),
            key=lambda x: (x[0], -x[1]),
        )
        if not others:
            cleaned.append(layer)
            continue
        keep = [True] * len(layer)
        order = sorted(range(len(layer)), key=lambda idx: (layer[idx].first, -layer[idx].last))
        p = 0
        best1_last, best1_text = -1, None
        best2_last, best2_text = -1, None
        for idx in order:
            w, tw = layer[idx], texts_i[idx]
            while p < len(others) and (
                others[p][0] < w.first or (others[p][0] == w.first and others[p][1] > w.last)
            ):
                _, o_last, to = others[p]
                if to == best1_text:
                    if o_last > best1_last:
                        best1_last = o_last
                elif o_last > best1_last:
                    best2_last, best2_text = best1_last, best1_text
                    best1_last, best1_text = o_last, to
                elif o_last > best2_last:
                    best2_last, best2_text = o_last, to
                p += 1
            if (best1_text is not None and best1_text != tw and best1_last >= w.last) or (
                best2_text is not None and best2_text != tw and best2_last >= w.last
            ):
                keep[idx] = False
        cleaned.append([w for w, ok in zip(layer, keep, strict=True) if ok])
    return cleaned


_PAIR_OFFSET = 2


def seq(
    anchors: Sequence[Sequence[Window]],
    gaps: Sequence[Callable[[Window, Window], bool] | None],
    *,
    every: bool = False,
    anchor_texts: Sequence[Sequence[str]] | None = None,
) -> bool:
    """Find ordered anchors (`laws.md#quantifiers-match-existence-and-universal-conjunction`,
    `laws.md#a-window-inside-a-longer-anchor-belongs-to-that-anchor`).

    `every` selects the sequence quantifier (`False` for existential ∃, `True` for universal ∀). With
    `every=False` (∃), there must be a valid chain from some first anchor through each subsequent layer
    and no windows are dropped. With `every=True` (∀), when `anchor_texts` are supplied (the texts of
    each layer's anchors, identifying whether two anchors are different), any window lying inside a
    strictly wider window of a different anchor text in another layer belongs to that wider anchor (at
    any budget), and every non-overlapping first anchor pairs with its nearest closing anchor after it in
    the next layer (e.g. next stop or page end), using binary search over sorted closing anchors."""
    if not anchors or len(gaps) != len(anchors) - 1:
        raise ValueError("a sequence needs anchors and one gap between each pair")
    layers = [list(layer) for layer in anchors]
    if every:
        layers = _drop_contained(layers, anchor_texts)
        layers[0] = non_overlapping(layers[0])
    first_anchors = layers[0]
    reachable = layers[-1]
    for idx in range(len(layers) - _PAIR_OFFSET, -1, -1):
        left, right, gap = layers[idx], layers[idx + 1], gaps[idx]
        if every:
            reachable_set = set(reachable)
            right_sorted = sorted(right, key=lambda w: (w.first, w.lo, w.last, w.hi))
            starts = [(w.first, w.lo) for w in right_sorted]
            next_reachable: list[Window] = []
            for a in left:
                pos = bisect_left(starts, (a.last, a.hi))
                nearest = right_sorted[pos] if pos < len(right_sorted) else None
                if nearest is not None and nearest in reachable_set and (gap is None or gap(a, nearest)):
                    next_reachable.append(a)
            reachable = next_reachable
        elif gap is None:
            latest = max(reachable, key=lambda w: (w.first, w.lo), default=None)
            reachable = [a for a in left if latest is not None and before(a, latest)]
        else:
            reachable = [a for a in left if any(before(a, b) and gap(a, b) for b in reachable)]
    if every:
        return bool(first_anchors) and len(reachable) == len(first_anchors)
    return bool(reachable)


def _printed(t: Token) -> str:
    """What a token stands for before an item's text: a bullet's marker as it is printed, else its text."""
    return t.canon if t.cls == BULLET else t.text


def opens_with(stretch, gold_text: str, ok: Callable[[str], bool], drawn: bool = False) -> str | None:
    """The text before `gold_text`'s match when `stretch` begins with `gold_text` after only markers
    (`laws.md#a-heading-or-an-item-begins-after-its-marker`)."""
    gold, out = tokens_of_gold(gold_text), stretch
    if not out:
        return None
    optional = optional_tokens(out)
    for w in match(gold, out, "folded", 0):
        leading = [
            (k, t)
            for k, t in enumerate(out[: w.first])
            if not (t.markup & classes.STRIKE_MARKUP) and not (drawn and k == 0 and t.cls == BULLET)
        ]
        for prefix in (
            "".join(_printed(t) for _, t in leading),
            "".join(
                _printed(t)
                for i, t in leading
                if t.cls == BULLET or not (is_optional_site(t, i, optional))
            ),
        ):
            if ok(prefix):
                return prefix
    return None


def tokens_of_gold(
    text: str,
    in_cell: bool = False,
    before: str = "",
    after: str = "",
) -> list[Token]:
    """The tokens of a gold text from the one reader, optionally inside `before`/`after` context."""
    if not before and not after:
        return _chain_tokens_of_gold(text, in_cell=in_cell)
    return _chain_tokens_of_gold(f"{before}{text}{after}", in_cell=in_cell)


def tokens_of_gold_base(text: str) -> list[Token]:
    """The tokens of a gold text in its base reading (delegating to `chain.tokens_of_gold_base`)."""
    return _chain_tokens_of_gold_base(text)


def word_cells(tokens: Sequence[Token], *, gold: bool = False):
    """Word-level cells of `tokens` (`chain.cells(..., WORDS)`)."""
    return cells(tokens, WORDS, gold=gold)


def site_readings(cells_: list, toks: Sequence[Token]):
    """Site readings of `cells_` (`chain.site_readings`)."""
    return _chain_site_readings(cells_, toks)


def equiv_key():
    """Current declared-equivalences cache key."""
    return equiv.key()


def covered(
    unit: list,
    page: list,
    min_span: int,
    edit_rate: int,
    max_window: int = 0,
    known: list[bool] | None = None,
) -> list[bool]:
    """Per-cell coverage flags for `unit` against `page` (`chain.search.covered`)."""
    if not unit:
        return []
    return _chain_covered(unit, page, min_span, edit_rate, max_window, known)


def is_free_on_page(cell) -> bool:
    """Whether `cell` is free on the page (`chain.cost.free_for(PAGE, cell)`)."""
    return _cost_free_for(_COST_PAGE, cell)


def is_optional_cell(cell) -> bool:
    """Whether `cell` is optional on the page (optional site, free on page, or a footnote mark cell)."""
    return cell.optional or is_free_on_page(cell) or cell.kind == "m"


SCOPES = ("text", "table")  # no_invented_text's scope: the text outside tables, or the tables


def in_figure(token: Token) -> bool:
    """Whether a token is in a figure region (a `<figure>` except its caption, an `img-text` element, or a
    drawing element): figure tests read it, text guards do not (`docs/scoring/laws.md`)."""
    return token.in_figure or token.in_figure_region


def in_scope(token: Token, scope: str = "text") -> bool:
    """Whether a token of the one reading is judged by a `no_invented_text` test of `scope`: outside figure
    regions, in `text` the page outside its tables, in `table` its tables (`docs/scoring/laws.md`)."""
    if in_figure(token):
        return False
    in_table = token.cell is not None or token.in_table_caption
    return in_table == (scope == "table")


def counts(token: Token) -> bool:
    """Whether a token's cells count for text guards: a list enumerator is an optional site."""
    return token.cls != BULLET


def gold_cells_text(text: str, *, cased: bool = False) -> str:
    """Cell text of `text` through the gold's one reading (`tokens_of_gold` + `cells`)."""
    point = CASED if cased else WORDS
    return "".join(
        c.sym
        for c in cells(tokens_of_gold(text), point, gold=True)
        if not (chain.free_for(chain.GOLD, c) and c.sym == classes.SPACE_CHAR)
    )


def arg_cells_text(arg: Any) -> str:
    """Cell text of a text arg at its own point (`CASED` when `exact_case`, else `WORDS`)."""
    return gold_cells_text(arg["text"], cased=bool(arg.get("exact_case")))


def claim_inside(a: str, b: str) -> bool:
    """Whether gold text `a` appears inside gold text `b` at folded word edges (`ops.match`)."""
    return bool(match(tokens_of_gold(a), tokens_of_gold(b), "folded", 0))


def absent_cell_count(text: object) -> int:
    """Folded cell count of `text` at Words (the scorer's own cells)."""
    if not isinstance(text, str):
        return 0
    return len(cells(tokens_of_gold(text), WORDS, gold=True))


def absent_floor_ok(text: object) -> bool:
    """Whether `text` is long enough for an absent test: `ABSENT_MIN_WORDS` words or `ABSENT_MIN_CHARS`
    folded cells (`docs/scoring/present-absent.md`)."""
    if not isinstance(text, str):
        return False
    toks = tokens_of_gold(text)
    return (
        len(cell_keys(toks, gold=True, word_level=True)) >= schema.ABSENT_MIN_WORDS
        or absent_cell_count(text) >= schema.ABSENT_MIN_CHARS
    )


def is_glyph(text: object) -> bool:
    """Whether `text` is one symbol glyph and nothing else (a checkbox, a tick: one character of category So
    or Sm, no letter or digit): an absent test of it needs no floor of words or characters."""
    if not isinstance(text, str):
        return False
    toks = [tk for tk in tokens_of_gold(text) if tk.cls not in (SPACE, BREAK)]
    return len(toks) == 1 and len(toks[0].text) == 1 and classes.is_symbol_glyph(toks[0].text)


def span_alnum_count(s: str) -> int:
    """Count letters and digits in `s` after gap folding (`docs/scoring/format.md`)."""
    return sum(classes.is_letter_or_digit_category(c) for c in fold.fold_gap(s))


def gap_folded(s: str) -> str:
    """Gap-folded text of `s` (`reading.fold.fold_gap`)."""
    return fold.fold_gap(s)


def explain_words(
    gold: list[Token],
    out: list[Token],
    k: int,
) -> str:
    """The `[rule]` code of a Words-point chain failure when `OPB_EXPLAIN=1`, else `'chain'`."""
    return _blame(gold, out, WORDS, k)


def _blame(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
) -> str:
    """The `[rule]` code of a chain failure when `OPB_EXPLAIN=1`, else `'chain'`."""
    if os.environ.get("OPB_EXPLAIN") != "1":
        return "chain"
    from omni_parse_bench.chain import blame as _chain_blame

    resolved = _resolve_point(point)
    return ",".join(_chain_blame(gold, out, resolved, k)) or "chain"


def page_cache() -> dict | None:
    """Per-page cache context for the one reading."""
    return _chain_page_cache()


def prepare_math_claim(latex: str) -> list[Token] | None:
    """Render and tokenize a LaTeX display claim, or return None if KaTeX rejects it
    (`docs/scoring/present-latex.md`)."""
    body = latex if mathspans.has_comment(latex) else classes.collapse_blanks(latex)
    gold = chain.tokens_of_gold(mathspans.delimited(body, True))
    if not gold or katexread.to_text(body, True) is None:
        return None
    lo, hi = 0, len(gold)
    while lo < hi and gold[lo].cls == SPACE:
        lo += 1  # (a blank the rendering puts at an edge of the claim is no part of it)
    while hi > lo and gold[hi - 1].cls == SPACE:
        hi -= 1
    return gold[lo:hi] or None


def reading_of(page_or_html: Any) -> page.Reading:
    """Resolve `page_or_html` to a `page.Reading`."""
    return page.reading_of(page_or_html)


def as_written(out: Sequence[Token]):
    """The page's tokens with struck runs read as written, or None if no struck text exists."""
    return chain.as_written(out)


def whole_expression(out: Sequence[Token], w: Window, gold: Sequence[Token]) -> bool:
    """Whether `w` is a whole math expression matching `gold`'s script forms and edges."""
    return chain.whole_expression(out, w, gold)


def match_math(latex: str, page_or_html: Any) -> tuple[bool, str]:
    """Match a LaTeX claim as a whole expression (`math_claims.match_math`)."""
    from .math_claims import match_math as _match_math

    return _match_math(latex, page_or_html)


def found(a: Any, v: Any) -> tuple[bool, str]:
    """Whether `a` (`Text`, `Number`, or `Latex`) is found in `v` (`Reading`), compared as its kind says."""
    if isinstance(a, schema.Latex):
        return match_math(a.latex, v)
    is_number = isinstance(a, schema.Number)
    text = a.number if is_number else a.text
    max_diffs = 0 if is_number else a.max_diffs
    exact_case = False if is_number else a.exact_case
    point = CASED if exact_case else WORDS
    gold, out = tokens_of_gold(text), v.tokens()
    if windows_paired(gold, out, point, max_diffs, first=True):
        return True, ""
    code = _blame(gold, out, point, max_diffs)
    return False, f"[{code}] {text[:60]!r} not found within {max_diffs} edits at {point}"


def cell_keys(
    tokens: Sequence[Token],
    *,
    gold: bool = False,
    word_level: bool = False,
) -> list[str]:
    """Content cell keys (`run_key(c)`) from the one reading's `Words` cells (letters and digits only).

    With `word_level=True`, groups by token for non-math `Word`/`Qty` tokens (one entry per word in
    spaced scripts, one per cluster in unsegmented scripts, maths excluded)."""
    if not word_level:
        out: list[str] = []
        for c in cells(tokens, WORDS, gold=gold):
            if tokens[c.tok].cls == BULLET:
                continue
            if cell_key.counted_cells(c.sym):
                out.append(cell_key.run_key(c))
        return out
    by_tok: dict[int, list[str]] = {}
    cur_tok = -1
    cur_ok = False
    cur_script = False
    cur_buf: list[str] = []
    counted = cell_key.counted_cells
    run_key_sym = cell_key.run_key_sym
    for c in cells(tokens, WORDS, gold=gold):
        if c.kind in BLANKS:
            continue
        if c.tok != cur_tok:
            cur_tok = c.tok
            tok = tokens[cur_tok]
            cur_ok = not tok.math and tok.cls in (WORD, QTY)
            if cur_ok:
                cur_script = bool(tok.script)
                cur_buf = by_tok.get(cur_tok)
                if cur_buf is None:
                    cur_buf = by_tok[cur_tok] = []
        if not cur_ok:
            continue
        # a cell may be a cluster of several code points (a base and its marks, `ๆู`): its base decides
        if counted(c.sym) or (cur_script and classes.is_word_char(c.sym[0])):
            sym = c.sym
            cur_buf.append(run_key_sym(sym) if type(sym) is str else run_key_sym(str(sym)))
    return ["".join(chars) for chars in by_tok.values() if chars]


def cell_matches(want: str, got: str, max_diffs: int = 0, raw: str = "", lines: bool = True) -> bool:
    """Whether cell text `got`, or one of its lines (unless `lines` is False), matches `want` (or `raw`, the
    gold as written) within `max_diffs` edits."""
    if isinstance(got, tables.CellText) and got.span is not None:
        if got.own_spans == ():
            return False
        if _match_cell(raw or want, got, max_diffs, whole=True):
            return True
        if not lines:
            return False
        lines_out = tables.cell_lines(got)
        return len(lines_out) > 1 and any(
            _match_cell(raw or want, ln, max_diffs, whole=True) for ln in lines_out
        )
    if not lines or len(views.lines(got)) <= 1:
        return any(tk.cls not in (SPACE, BREAK) for tk in tokens_of_gold(got, in_cell=True)) and _match_cell(
            raw or want, got, max_diffs, whole=True
        )
    parts = [
        x
        for x in dict.fromkeys((got, *views.lines(got)))
        if any(not classes.is_blank(c) for c in x)
    ]
    return any(_match_cell(raw or want, f, max_diffs, whole=n == 0) for n, f in enumerate(parts))


_CELL_CACHE_SIZE = 65536


def _match_cell(want: str, got: str, k: int, whole: bool = False) -> bool:
    """Whether the cell text `got` matches `want` as a whole within `k` edits at Words, read through the
    chain and its shared laws (`docs/scoring/table_cell.md`, `docs/scoring/laws.md`)."""
    if whole and isinstance(got, tables.CellText) and got.span is not None:
        span = got.span
        pc = page_cache()
        if pc is not None:
            vkey = ("cell_verdicts", id(got.base))
            cached = pc.get(vkey)
            if cached is None or cached[0] is not got.base:
                verdicts: dict[tuple, bool] = {}
                pc[vkey] = (got.base, verdicts)
            else:
                verdicts = cached[1]
            key = (want, span, k, equiv.key())
            if key not in verdicts:
                verdicts[key] = _chain_cell_under(want, got, k, span)
            return verdicts[key]
        return _chain_cell_under(want, got, k, span)
    return _chain_cell_cached(want, got, k, equiv.key())


@functools.lru_cache(maxsize=_CELL_CACHE_SIZE)
def _chain_cell_cached(want: str, got: str, k: int, declared: tuple | None = None) -> bool:
    return _chain_cell_under(want, got, k, None)


def _spans_cell(gold, out, k: int) -> bool:
    """Whether the gold matches the cell: read as `present` reads a page, by the windows of the chain
    (`chain.match`), with the one constraint the cell rule adds (`chain.spanning`): a window must cover the
    cell's whole text. A gold with no content token (a bare dash) is compared as a whole unit
    (`chain.equal`)."""
    if not any(t.cls in chain.CONTENT for t in gold):
        if chain.equal(gold, out, chain.WORDS, k):
            return True
        if not gold or any(t.cls != chain.MARK for t in gold):
            return False
    with chain.spanning():
        return chain.match(gold, out, chain.WORDS, k)


def _chain_cell_under(want: str, got: str, k: int, span: tuple | None = None) -> bool:
    gold = tokens_of_gold(want, in_cell=True)
    out = chain.view(got.base, *span) if span else tokens_of_gold(got, in_cell=True)
    if _spans_cell(gold, out, k):
        return True
    if span is not None:
        bare_out = chain.view(got.base, *span, bare=True)
        if bare_out is not None and _spans_cell(gold, bare_out, k):
            return True
    return False
