"""Window search orchestration across chain points, budgets, and reading variants.

Exposes `windows`, `match`, `equal`, `blame`, and `before`, combining `chain.search` with the
reading variants from `chain.readings`, `chain.cuts`, and `chain.align`.
"""

import bisect
import collections
import dataclasses
import itertools

from ..reading import leaders, ucd
from ..reading.classes import script_digit_plain
from ..reading.reader import BREAK, CONTENT, MARK, QTY, SPACE, SYM, Token
from . import align, equiv
from .cell_build.roles import digit_run
from .cell_build import lists
from . import search as chain_search
from .align import (
    align_signed_exponents,
    align_unit_chains,
    bracket_units,
    comma_numbers,
    ends_on_enumerator,
    glued_units,
    held_bounds,
    claim_number_edges,
    lead_cells,
    reglue_quantity_tails,
    spans_output,
    cells,
)
from .cell_build.cell import Cell, CellKind, Cells
from .core import CASED, RANK, WORDS, Window
from .policy import Policy
from .flags import Flags
from .cost import open_edges
from .cost import PAGE, free_for
from .cuts import (
    LEADER_KEEPS,
    LEADER_RUN,
    cut_parts,
    leader_blanked_spans,
)
from .readings import (
    PAGE_RUN,
    SPANNING,
    page_reading,
)


def windows(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Policy | None = None,
    first: bool = False,
    relaxed_edges: bool = False,
) -> list[Window]:
    """Return every matching window, using the shared match operation."""
    return windows_paired(
        gold, out, point, k, whole=whole, rules=rules, first=first, relaxed_edges=relaxed_edges
    )


def match(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    rules: Policy | None = None,
    relaxed_edges: bool = False,
) -> bool:
    """Whether some window of `out` is within `k` edits of `gold` at `point`."""
    return bool(windows(gold, out, point, k, rules=rules, first=True, relaxed_edges=relaxed_edges))


def equal(
    gold: list[Token],
    other: list[Token],
    point: str,
    k: int = 0,
    *,
    rules: Policy | None = None,
    relaxed_edges: bool = False,
) -> bool:
    """The whole-mode relation: `other` as a whole is within `k` edits of `gold` at `point`."""
    return bool(
        windows(gold, other, point, k, whole=True, rules=rules, first=True, relaxed_edges=relaxed_edges)
    )


def blame(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Policy | None = None
) -> list[str]:
    """Compatibility stub; laws are always on."""
    return []


def before(x: Window, y: Window) -> bool:
    """Whether the window `x` ends before the window `y` begins: by tokens, and by position when both sit in
    one word (the two halves of glued words)."""
    return x.last < y.first or (x.last == y.first and x.hi <= y.lo)


def windows_paired(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Policy | None = None,
    first: bool = False,
    relaxed_edges: bool = False,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point` (a paired maths span is read once, as
    it renders)."""
    pol = Policy() if rules is None else rules
    if relaxed_edges and not pol.relaxed_edges:
        pol = dataclasses.replace(pol, relaxed_edges=True)
    found = _windows_read(gold, out, point, k, whole=whole, rules=pol, first=first)
    if first and found:
        return found
    if not whole:
        found = _with_cuts(found, gold, out, point, k, pol, first=first)
        if first and found:
            return found
    found = _with_leader_blank(found, gold, out, point, k, whole, pol, first=first)
    if first and found:
        return found
    return found


def _windows_read(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Policy | None = None,
    first: bool = False,
) -> list[Window]:
    """`_windows_read_base` with currency and sign joins as add-only readings."""
    pol = Policy() if rules is None else rules
    found = _windows_read_base(gold, out, point, k, whole=whole, rules=pol, first=first)
    if first and found:
        return found
    if not whole and not any(t.cls == QTY or any(ucd.isdigit(ch) for ch in t.canon) for t in gold):
        return found
    sites = align.join_sites(out)
    for join in ("currency_join", "sign_join"):
        if join not in sites:
            continue
        joined_pol = dataclasses.replace(
            pol,
            currency_join=pol.currency_join or join == "currency_join",
            sign_join=pol.sign_join or join == "sign_join",
        )
        more = _windows_read_base(gold, out, point, k, whole=whole, rules=joined_pol, first=first)
        if whole:
            found = found or more
            continue
        have = {(w.first, w.last, w.lo) for w in found}
        extra = [w for w in more if (w.first, w.last, w.lo) not in have]
        if extra:
            found = sorted(found + extra, key=lambda w: (w.first, -w.last))
    return found


def _windows_read_base(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Policy | None = None,
    first: bool = False,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the raw candidates."""
    pol = Policy() if rules is None else rules
    found = _split_decimals_out(gold, out, _windows(gold, out, point, k, whole, pol, first))
    if first and found:
        return found
    alternatives = []
    if point in (CASED, WORDS):
        alternatives.append(glued_units(gold))
    spaced = getattr(gold, "spaced", None)
    if point in (CASED, WORDS):
        alternatives.append(spaced)
    for other in alternatives:
        if other is None:
            continue
        more = _split_decimals_out(
            gold,
            out,
            _windows(other, out, point, k, whole, pol, first=first),
        )
        if whole or first:
            found = found or more
            if found:
                return found
        else:
            have = {(w.first, w.last, w.lo) for w in found}
            found = sorted(
                found + [w for w in more if (w.first, w.last, w.lo) not in have],
                key=lambda w: (w.first, -w.last),
            )
    return found


def _windows(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Policy,
    first: bool = False,
    a_cells: Cells | None = None,
    b_cells: Cells | None = None,
) -> list[Window]:
    found = _windows_under(
        gold, out, point, k, whole, rules, first=first, a_cells=a_cells, b_cells=b_cells
    )
    if whole or equiv.current() is None or not found or first:
        return found
    # args.equiv never moves an existing window: a window is identified by its content tokens, and where
    # the page would give it without the declaration, its cell bounds are those (the declaration may make
    # another alignment of the same tokens cheaper, which must not change the bounds the verdict reports and a
    # selection reads)
    with equiv.using(None):
        base = _windows_under(gold, out, point, k, whole, rules, a_cells=a_cells, b_cells=b_cells)
    by_tokens: dict[tuple[int, int], list[Window]] = collections.defaultdict(list)
    for w in base:
        by_tokens[w.first, w.last].append(w)
    now: dict[tuple[int, int], list[Window]] = collections.defaultdict(list)
    for w in found:
        now[w.first, w.last].append(w)
    out_w = []
    for w in found:
        same = sorted(now[w.first, w.last], key=lambda b: (b.lo, b.hi))
        was = sorted(by_tokens.get((w.first, w.last), []), key=lambda b: (b.lo, b.hi))
        if len(same) == len(was):  # one window per identity, or as many readings of it: pair them in order
            b = was[same.index(w)]
            w = w._replace(lo=b.lo, hi=b.hi)
        out_w.append(w)
    return out_w


def _windows_under(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Policy,
    first: bool = False,
    a_cells: Cells | None = None,
    b_cells: Cells | None = None,
) -> list[Window]:
    """The windows of the gold in the output."""
    return _windows_once(
        gold, out, point, k, whole, rules, first=first, a_cells=a_cells, b_cells=b_cells
    )


def _split_decimals_out(
    gold: list[Token], out: list[Token], found: list[Window]
) -> list[Window]:
    """The windows that do not take in a number the page splits with a blank after its comma (`47, 5`)."""
    if getattr(gold, "spaced", None) is not None:
        return found  # (a gold that writes a blank after a comma has its own spaced reading)
    gold_cn = comma_numbers(gold)
    if not found or not gold_cn:
        return found
    inside = lists.bracket_context(gold)
    if any(inside[i] for i in gold_cn):
        return found
    gaps = _comma_gaps(gold)
    if gaps:
        return found
    split = _comma_gaps(out)
    if not split:
        return found
    return [w for w in found if not any(w.first <= i <= w.last for i in split)]


def _comma_gaps(toks: list[Token]) -> set[int]:
    """The comma tokens that stand between a number and a blank and a number (`47, 5`)."""
    return {
        i
        for i in range(1, len(toks) - 2)
        if toks[i].cls == SYM
        and toks[i].text == ","
        and toks[i - 1].cls == QTY
        and toks[i + 1].cls == SPACE
        and toks[i + 2].cls == QTY
    }


# The budgets a search that asks only whether a window is found goes through: each is four times the last,
# up to `k`. A window within a smaller budget is within `k` (a larger budget never loses a match), and the
# search of a budget costs about its square a row, so a text found with a few edits is found with the work of
# those and not of `k`.


def _format_located(c: Cell) -> Cell:
    """A page cell as a format claim locates it (laws.md, "A format claim is a claim on an attribute of
    located cells"): the span may start or end inside a word, a raised or lowered digit is its plain digit
    (its script is a mark the claim checks after, D11), and a number is still matched whole (A4)."""
    plain = script_digit_plain(c.sym)
    if plain is not None:
        return c._replace(
            kind=CellKind.DIGIT, sym=plain, owned=False, up=False, free=False, start=True, end=True
        )
    return c if c.kind == CellKind.NUM else c._replace(start=True, end=True)


def _local_bracket_alt(
    out: list[Token],
    b: list[Cell],
    units: list[set[int]],
    point: str,
    rules: Policy,
    keep: bool,
) -> list[Cell]:
    """Compute `split_brackets=False` cells only for the local context slices around `units`."""
    n = len(out)
    if n <= 64:
        return cells(
            out,
            point,
            gold=False,
            marks_free=rules.marks_free,
            currency_join=rules.currency_join,
            sign_join=rules.sign_join,
            keep_marks=keep,
            split_brackets=False,
        )
    page = PAGE_RUN.get()
    alt_key = None
    if page is not None:
        alt_key = (
            "bracket_alt",
            id(out),
            id(b),
            point,
            rules.marks_free,
            rules.currency_join,
            rules.sign_join,
            keep,
            equiv.key(),
        )
        cached = page.get(alt_key)
        if cached is not None:
            return cached

    intervals: list[tuple[int, int]] = []
    all_unit_toks: set[int] = set()
    for u in units:
        all_unit_toks.update(u)
        u_lo = min(u)
        u_hi = max(u)
        lo = max(0, u_lo - 16)
        min_lo = max(0, u_lo - 64)
        while lo > min_lo and out[lo].cls != BREAK:
            lo -= 1
        hi = min(n, u_hi + 17)
        max_hi = min(n, u_hi + 64)
        while hi < max_hi and out[hi - 1].cls != BREAK:
            hi += 1
        intervals.append((lo, hi))
    intervals.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in intervals:
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    covered = sum(hi - lo for lo, hi in merged)
    if covered * 2 >= n:
        res = cells(
            out,
            point,
            gold=False,
            marks_free=rules.marks_free,
            currency_join=rules.currency_join,
            sign_join=rules.sign_join,
            keep_marks=keep,
            split_brackets=False,
        )
    else:
        group_of: dict[int, int] = {}
        for c in b:
            if c.tok in all_unit_toks and c.tok not in group_of:
                group_of[c.tok] = c.group
        out_alt: list[Cell] = []
        for lo, hi in merged:
            sub_cells = cells(
                out[lo:hi],
                point,
                gold=False,
                marks_free=rules.marks_free,
                currency_join=rules.currency_join,
                sign_join=rules.sign_join,
                keep_marks=keep,
                split_brackets=False,
            )
            for c in sub_cells:
                orig_tok = c.tok + lo
                if orig_tok in all_unit_toks:
                    out_alt.append(c._replace(tok=orig_tok, group=group_of.get(orig_tok, c.group)))
        res = out_alt
    if page is not None and alt_key is not None:
        refs = page.setdefault("_refs", {})
        refs[id(out)] = out
        refs[id(b)] = b
        page[alt_key] = res
    return res


def _forked_page_cells(
    a: list[Cell],
    b: list[Cell],
    gold: list[Token],
    out: list[Token],
    point: str,
    rules: Policy,
    keep: bool,
) -> tuple[list[Cell], list[Cell]]:
    """Transform `(a, b)` with quantity-tail regluing, unit-chain/exponent alignment, `lead_cells`,
    format-location relaxation, and 2-way `apply_site_forks` (reusing `PAGE_RUN`'s `b_forked` cache)."""
    a, b = reglue_quantity_tails(a, gold, b, out), reglue_quantity_tails(b, out, a, gold)
    a, b = align_unit_chains(a, b, gold, out, point)
    a, b = align_signed_exponents(a, b), align_signed_exponents(b, a)
    from .cell_build import apply_site_forks

    page = PAGE_RUN.get()
    units = bracket_units(out)
    alt = _local_bracket_alt(out, b, units, point, rules, keep) if units else None
    a = apply_site_forks(a, gold)
    if page is not None:
        bf_key = ("b_forked", id(b), id(out), rules.relaxed_edges, id(alt) if alt is not None else 0)
        cached_b = page.get(bf_key)
        if cached_b is not None:
            b = cached_b
        else:
            b_in = b
            b = lead_cells(b, out)  # (a mark of the page's own cells: no claim is read)
            if rules.relaxed_edges:
                b = Cells([_format_located(c) for c in b], getattr(b, "forks", ()))
            b = apply_site_forks(b, out, alt, units)
            refs = page.setdefault("_refs", {})
            refs[id(b_in)] = b_in
            refs[id(out)] = out
            if alt is not None:
                refs[id(alt)] = alt
            page[bf_key] = b
    else:
        b = lead_cells(b, out)  # (a mark of the page's own cells: no claim is read)
        if rules.relaxed_edges:
            b = Cells([_format_located(c) for c in b], getattr(b, "forks", ()))
        b = apply_site_forks(b, out, alt, units)
    return a, b


def _searched_cells(
    gold: list[Token],
    out: list[Token],
    point: str,
    rules: Policy,
) -> list[Cell]:
    """The transformed cell stream (`apply_site_forks` + `numbered_markers`) whose indices match the
    `Window.(lo, hi)` coordinates emitted by `_windows_read(gold, out, point, ...)`."""
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    a = cells(
        gold,
        point,
        gold=True,
        marks_free=rules.marks_free,
        currency_join=rules.currency_join,
        sign_join=rules.sign_join,
        keep_marks=keep,
    )
    b = cells(
        out,
        point,
        gold=False,
        marks_free=rules.marks_free,
        currency_join=rules.currency_join,
        sign_join=rules.sign_join,
        keep_marks=keep,
    )
    a, b = _forked_page_cells(a, b, gold, out, point, rules, keep)
    return chain_search.numbered_markers(a, b)


def _windows_once(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Policy,
    first: bool = False,
    a_cells: Cells | None = None,
    b_cells: Cells | None = None,
) -> list[Window]:
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    a = (
        a_cells
        if a_cells is not None
        else cells(
            gold,
            point,
            gold=True,
            marks_free=rules.marks_free,
            currency_join=rules.currency_join,
            sign_join=rules.sign_join,
            keep_marks=keep,
        )
    )
    if (
        (whole or SPANNING.get())
        and equiv.current() is None
        and align.letters(out) - sum(min(3, len(c.sym)) if c.kind == "c" and len(c.sym) > 1 else 1 for c in a)
        > k
    ):
        return []  # the whole unit, or a spanning window, takes in more letters than the gold has cells
    marks = (
        not keep
        and RANK[point] >= RANK[CASED]
        and any(t.cls == MARK and t.text.startswith("[") for t in gold)
    )  # (the Mark law: `flags`)
    b = (
        b_cells
        if b_cells is not None
        else cells(
            out,
            point,
            gold=False,
            marks_free=rules.marks_free,
            currency_join=rules.currency_join,
            sign_join=rules.sign_join,
            keep_marks=keep,
        )
    )
    a, b = _forked_page_cells(a, b, gold, out, point, rules, keep)
    edges = claim_number_edges(gold) if not whole else 0
    a_extra = sum(end - mid for _, mid, end in getattr(a, "forks", ()))
    b_extra = sum(end - mid for _, mid, end in getattr(b, "forks", ()))
    if whole:
        if len({c.group for c in b if out[c.tok].cls in CONTENT}) > 1:
            return []
        if align.too_long(
            a[: len(a) - a_extra] if a_extra else a,
            b,
            k,
            max(0, sum(1 for c in b if not free_for(PAGE, c)) - b_extra),
        ):
            return []
        flags = Flags(b, out, None, a, gold) if marks else None  # (the Mark law holds for the whole unit too)
        found = [
            Window(-1, -1, c, 0, len(b))
            for _, _, c in chain_search.search(
                a, b, k, whole=True, osa=True, space_charged=rules.space_charged, flags=flags
            )
        ]
        return found
    if not any(c.kind != "s" and c.kind != "b" for c in a):
        return []
    return _windows_within(
        gold, out, point, k, whole, rules, first, keep, a, b, a_extra, b_extra, edges, marks
    )


def _by_flags(rules: Policy, keep: bool, a: list, b: list, k: int, marks: bool) -> bool:
    """Whether a window-list search (`first=False`) reads the window filters as a state of the one search
    (`flags`): not for a gold of marks alone, not for marker claims, not at `k = 0`, not in a group read in
    slices."""
    if keep:
        return False
    if any(c.kind == "j" for c in a):
        return False  # (a claim's marker is met in the windows themselves: `markers_met`)
    if marks:
        return True  # (the Mark law is read at every budget, in groups of any size)
    if k == 0:
        return False  # (k = 0 has its own exact search)
    return not any(len(g) >= chain_search._SLICE_MIN_CELLS for _, _, g in chain_search._groups(b))


def markers_met(a: list[Cell], b: list[Cell], w: Window) -> bool:
    """Whether a window that left out a claim's marker (one edit, `cost.sub`) left it out where the page has
    none: a numeral is never edited (A4), so a claim's `1.` is never the page's `2.` left out and read past.
    No page marker stands just before the window where the claim's first cell is a marker the window does not
    open on (a numbered page marker inside is met by the claim's own: `search.numbered_markers`)."""
    if not any(c.kind == "j" for c in a):
        return True
    if a[0].kind == "j" and b[w.lo].kind != "j":
        before = w.lo - 1
        while before >= 0 and b[before].kind == "s":  # (the blank after a marker is part of it)
            before -= 1
        if before >= 0 and b[before].kind == "j":
            return False
    return True


def _windows_within(
    gold, out, point, k, whole, rules, first, keep, a, b, a_extra, b_extra, edges=0, marks=False
) -> list[Window]:
    """The windows of the gold in the output within `k` edits, of the cells `a` and `b` already read."""
    spanning = SPANNING.get()
    # the page's cells as this claim reads their number edges (the cells themselves are the page's alone)
    read = open_edges(b, edges)
    held = (held_bounds(read, out) or False) if spanning else None  # False: no cell to cover
    if held and align.too_long(
        a[: len(a) - a_extra] if a_extra else a,
        read,
        k,
        max(0, sum(1 for c in read[held[0] : held[1] + 1] if not free_for(PAGE, c)) - b_extra),
    ):
        return []  # a window that covers the whole cell cannot be within `k` of a gold this short

    # (a window's offsets are those of the page as the claim reads its numbered markers, `numbered_markers`)
    marked = chain_search.numbered_markers(a, read)

    # (a spanning claim's cell bounds in the same offsets as the windows found on `marked`)
    held_m = (held_bounds(marked, out) or False) if spanning and marked is not read else held

    def stands(w: Window) -> bool:
        return (
            not ends_on_enumerator(w, out)
            and markers_met(a, marked, w)
            and (not spanning or spans_output(w, marked, out, held_m))
        )

    if first and not keep:
        hit = chain_search.window_exists(
            a, marked, out, k, rules.space_charged, held_m, gold if marks else None
        )
        return [Window(-1, -1, 0, 0, len(b))] if hit else []
    if _by_flags(rules, keep, a, b, k, marks):
        found = chain_search.collect_flagged(
            a, read, out, k, rules.space_charged, held, gold if marks else None
        )
        return sorted(found.values(), key=lambda w: (w.first, -w.last))
    found = chain_search.collect_windows(
        a, b, out, k, whole, rules.space_charged, stands, edges, early_stop=first
    )
    wins = sorted(found.values(), key=lambda w: (w.first, -w.last))
    wins = [w for w in wins if not ends_on_enumerator(w, out) and markers_met(a, marked, w)]
    if spanning:
        wins = [w for w in wins if spans_output(w, marked, out, held_m)]
    if not keep:
        # a window of free marks, blanks and breaks alone holds no content cell: only a claim that is that
        # mark itself, with no edit, is found in it; no budget finds a claim in what is not text
        wins = [
            w
            for w in wins
            if w.first < 0
            or w.cost == 0
            or any(out[t].cls in CONTENT and not digit_run([out[t]]) for t in range(w.first, w.last + 1))
        ]
    return wins


def _blank_leader_cells(c_list: Cells, spans: list[tuple[int, int]]) -> Cells:
    """Replace each `(lo_tok, hi_tok)` token span in `c_list` with one blank `Cell`."""
    out: list[Cell] = []
    si = 0
    emitted = False
    for c in c_list:
        while si < len(spans) and c.tok >= spans[si][1]:
            si += 1
            emitted = False
        if si < len(spans) and spans[si][0] <= c.tok < spans[si][1]:
            if not emitted:
                out.append(Cell(" ", "s", spans[si][0], True, True, True, c.group))
                emitted = True
            continue
        out.append(c)
    return Cells(out)


def _with_leader_blank(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Policy | None,
    *,
    first: bool = False,
) -> list[Window]:
    """An interior leader run of the page is also read as the blank the gold writes there (add-only)."""
    pol = Policy() if rules is None else rules
    out_spans, n_runs = page_reading("leader_blanked", out, leader_blanked_spans)
    gold_spans, _ = leader_blanked_spans(gold)
    gold_bare = (
        _blank_leader_cells(cells(gold, point, gold=True), gold_spans) if gold_spans else None
    )
    if gold_bare is not None:
        more = _split_decimals_out(
            gold, out, _windows(gold, out, point, k, whole, pol, first=first, a_cells=gold_bare)
        )
        if first and more:
            return more
        seen = {(f.first, f.last) for f in found}
        found = found + [w for w in more if (w.first, w.last) not in seen]
    if not out_spans:
        return found
    base_b = cells(out, point, gold=False)
    blanks = [_blank_leader_cells(base_b, out_spans)]
    runs = sum(1 for m in LEADER_RUN.finditer("".join(t.text for t in gold)) if leaders.is_leader(m[0]))
    if runs and n_runs > 1:
        for keep in itertools.islice(
            itertools.combinations(range(n_runs), min(runs, n_runs - 1)), LEADER_KEEPS
        ):
            ksp, _ = page_reading("leader_blanked", out, leader_blanked_spans, frozenset(keep))
            if ksp:
                blanks.append(_blank_leader_cells(base_b, ksp))
    golds: list[Cells | None] = [None] if gold_bare is None else [None, gold_bare]
    more_all = []
    for bb in blanks:
        for ga in golds:
            m = _split_decimals_out(
                gold, out, _windows(gold, out, point, k, whole, pol, first=first, a_cells=ga, b_cells=bb)
            )
            if first and m:
                return m
            more_all.append(m)
    if whole:
        return found or next((m for m in more_all if m), [])
    have = {(w.first, w.last) for w in found}
    placed = [w for more in more_all for w in more if (w.first, w.last) not in have]
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


def _token_index(
    out: list[Token],
    starts: list[int],
    ordered: bool,
    tok: Token,
    *,
    is_last: bool,
    min_pos: int = 0,
    by_tok: dict[Token, list[int]] | None = None,
) -> int:
    """Locate a cut token (sliced from `out`, carrying global offsets) back in `out` at or after
    `min_pos`."""
    if ordered:
        pos = bisect.bisect_left(starts, tok.start, lo=min_pos)
        while pos < len(out) and out[pos].start == tok.start:
            if out[pos] == tok:
                return pos
            pos += 1
        offset = max(tok.start, tok.end - 1) if is_last else tok.start
        return max(bisect.bisect_right(starts, offset, lo=min_pos) - 1, min_pos)
    if by_tok is not None:
        positions = by_tok.get(tok)
        if positions:
            k = bisect.bisect_left(positions, min_pos)
            if k < len(positions):
                return positions[k]
    for pos in range(min_pos, len(out)):
        if out[pos] == tok:
            return pos
    return min_pos


def _tok_cell_spans(b: list[Cell]) -> dict[int, tuple[int, int]]:
    """Map each token index to its `(first_cell, last_cell_excl)` span in `b`."""
    spans: dict[int, tuple[int, int]] = {}
    for idx, c in enumerate(b):
        prev = spans.get(c.tok)
        spans[c.tok] = (idx, idx + 1) if prev is None else (prev[0], idx + 1)
    return spans


def _span_in_range(
    spans: dict[int, tuple[int, int]], lo_tok: int, hi_tok: int, *, reverse: bool = False
) -> tuple[int, int] | None:
    """Return the first (or last, when `reverse=True`) token cell span present in `[lo_tok, hi_tok]`."""
    seq = range(hi_tok, lo_tok - 1, -1) if reverse else range(lo_tok, hi_tok + 1)
    for t_idx in seq:
        if (sp := spans.get(t_idx)) is not None:
            return sp
    return None


def _with_cuts(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    rules: Policy | None,
    *,
    first: bool = False,
) -> list[Window]:
    """`found` and the windows of the cut readings of `out`, placed on the page's tokens and forked
    cell coordinates by their global offsets."""
    pol = Policy() if rules is None else rules
    if pol.relaxed_edges or not any(t.cls == QTY for t in gold) or not getattr(out, "text", ""):
        return found
    parts = cut_parts(out)
    if not parts:
        return found
    starts: list[int] | None = None
    ordered = True
    by_tok: dict[Token, list[int]] | None = None
    best: dict[tuple[int, int, int], Window] = {(w.first, w.last, w.lo): w for w in found}
    changed = False
    matches: dict[tuple[Token, ...], list[Window]] = {}
    out_b: list[Cell] | None = None
    out_spans: dict[int, tuple[int, int]] | None = None
    for _, alt in parts:
        key = tuple(alt)
        if key not in matches:
            matches[key] = _windows_read(gold, alt, point, k, rules=pol, first=first)
        if first:
            if matches[key]:
                return matches[key]
            continue
        if not matches[key]:
            continue
        if starts is None:
            starts = [t.start for t in out]
            ordered = all(a <= b for a, b in zip(starts, starts[1:], strict=False))
            if not ordered:
                by_tok = collections.defaultdict(list)
                for pos, t in enumerate(out):
                    by_tok[t].append(pos)
        alt_spans: dict[int, tuple[int, int]] | None = None
        for w in matches[key]:
            # `alt` holds original `Token` objects sliced from `out`, so their offsets are already global.
            first_t = _token_index(out, starts, ordered, alt[w.first], is_last=False, by_tok=by_tok)
            last_t = _token_index(
                out, starts, ordered, alt[w.last], is_last=True, min_pos=first_t, by_tok=by_tok
            )
            if out_spans is None:
                out_b = _searched_cells(gold, out, point, pol)
                out_spans = _tok_cell_spans(out_b)
            if alt_spans is None:
                alt_spans = _tok_cell_spans(_searched_cells(gold, alt, point, pol))
            out_first = _span_in_range(out_spans, first_t, last_t)
            out_last = _span_in_range(out_spans, first_t, last_t, reverse=True)
            alt_first = _span_in_range(alt_spans, w.first, w.last)
            alt_last = _span_in_range(alt_spans, w.first, w.last, reverse=True)
            if out_first and out_last:
                if alt_first and alt_last:
                    lo = min(out_first[0] + max(w.lo - alt_first[0], 0), out_first[1] - 1)
                    hi = max(out_last[1] - max(alt_last[1] - w.hi, 0), lo + 1)
                else:
                    lo, hi = out_first[0], max(out_last[1], out_first[0] + 1)
            else:
                assert out_b is not None
                lo, hi = 0, min(len(out_b), 1)
            w_key = (first_t, last_t, lo)
            prev = best.get(w_key)
            if prev is None or w.cost < prev.cost:
                best[w_key] = Window(first_t, last_t, w.cost, lo, hi)
                changed = True
    return sorted(best.values(), key=lambda w: (w.first, -w.last)) if changed else found
