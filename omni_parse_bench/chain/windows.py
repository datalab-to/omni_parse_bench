"""Window search orchestration across chain points, budgets, and reading variants.

Exposes `windows`, `match`, `equal`, `blame`, and `before`, combining `chain.search` with the
reading variants from `chain.readings`, `chain.cuts`, and `chain.align`.
"""

import bisect
import collections
import itertools
from collections.abc import Iterable

from ..reading import leaders
from ..reading.reader import BREAK, CONTENT, MARK, QTY, SPACE, SYM, WORD, Token
from . import align, equiv, readings
from .cell_build import lists
from . import search as chain_search
from .align import (
    _align_signed_exponents,
    _align_unit_chains,
    _comma_numbers,
    _ends_on_enumerator,
    _glued_units,
    _held_bounds,
    _list_commas,
    _open_number_edges,
    _page_bracket_commas,
    _reglue_quantity_tails,
    _spans_output,
    cells,
)
from .core import CASED, RANK, TEXT, WORDS, Window, rules_now
from .cuts import (
    _LEADER_KEEPS,
    _LEADER_RUN,
    _cut_parts,
    _explicit_exponent,
    _gold_for,
    _holds_letters,
    _interior_runs,
    _leader_blanked,
    _set_apart,
    _subsequence_origin,
)
from .readings import (
    _PAGE_RUN,
    _RAISED,
    _SPANNING,
    _bare_origin,
    _literal_for,
    _page_reading,
    _token_starts,
    unstruck,
)


def windows(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
    first: bool = False,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the paired and literal readings
    (`_windows_paired`), and for a gold with no math the output's math spans read as they render too.

    With `first` (a caller that asks only whether there is a window, as `match` does) the list may hold fewer
    windows: it is empty exactly where the full list is. Every reading after the first only adds windows, so
    the first reading that has one is enough, and `collect_windows` stops at a cost-0 window that stands."""
    found = _windows_paired(gold, out, point, k, whole=whole, rules=rules, first=first)
    if first and found:
        return found
    return _with_rendered_math(
        found,
        gold,
        out,
        point,
        k,
        whole,
        rules_now() if rules is None else rules,
        first=first,
    )


def match(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """Whether some window of `out` is within `k` edits of `gold` at `point`."""
    return bool(windows(gold, out, point, k, rules=rules, first=True))


def equal(
    gold: list[Token], other: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """The whole-mode relation: `other` as a whole is within `k` edits of `gold` at `point`. Where `rules`
    leave marks_free out, a Mark of either side is content, read as the text view writes it."""
    if rules is not None:
        rules = frozenset(rules)
        if "marks_free" not in rules:
            # both sides are read as the text view writes them: a Mark the gold writes (`x [2]`, `² Note`) is
            # the Mark its page writes
            gold, other = _marks_as_text(gold), _marks_as_text(other)
    return bool(windows(gold, other, point, k, whole=True, rules=rules, first=True))


def blame(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> list[str]:
    """The rules whose removal alone makes a failed match pass: the rules that decided the verdict."""
    on = rules_now() if rules is None else frozenset(rules)
    return [r for r in sorted(on) if match(gold, out, point, k, rules=on - {r})]


def before(x: Window, y: Window) -> bool:
    """Whether the window `x` ends before the window `y` begins: by tokens, and by position when both sit in
    one word (the two halves of glued words)."""
    return x.last < y.first or (x.last == y.first and x.hi <= y.lo)


def _windows_paired(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
    first: bool = False,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`; for an output with paired math also
    the windows of its literal reading, placed on the paired tokens by their offsets (add-only,)."""
    found = _windows_read(gold, out, point, k, whole=whole, rules=rules, first=first)
    if first and found:
        return found
    if not whole:
        found = _with_cuts(found, gold, out, point, k, rules)
        if first and found:
            return found
    found = _with_set_apart(found, gold, out, point, k, whole, rules)
    if first and found:
        return found
    found = _with_unstruck(found, gold, out, point, k, whole, rules)
    if first and found:
        return found
    found = _with_alts(found, gold, out, point, k, whole, rules)
    if first and found:
        return found
    found = _with_leader_blank(found, gold, out, point, k, whole, rules)
    if first and found:
        return found
    literal = _literal_for(out, gold)
    gold_literal = getattr(gold, "literal", None)
    if literal is None and gold_literal is None:
        return found
    literal = out if literal is None else literal
    more = _windows_read(
        gold if gold_literal is None else gold_literal,
        literal,
        point,
        k,
        whole=whole,
        rules=rules,
        first=first,
    )
    if whole:
        return found or more
    if literal is out:
        return sorted(
            found + [w for w in more if (w.first, w.last) not in {(f.first, f.last) for f in found}],
            key=lambda w: (w.first, -w.last),
        )
    starts = [t.start for t in out]

    def place(off: int) -> int:
        return max(bisect.bisect_right(starts, off) - 1, 0)

    have = {(w.first, w.last) for w in found}
    mapped = []
    for w in more:
        a, b = place(literal[w.first].start), place(literal[w.last].end - 1)
        if (a, b) not in have:
            have.add((a, b))
            mapped.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + mapped, key=lambda w: (w.first, -w.last))


def _windows_read(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
    first: bool = False,
) -> list[Window]:
    """`_windows_read_base` with the currency join (`currency_break_number`) and the sign join
    (`sign_break_number`) as add-only readings: the plain reading, a sign and its number apart, is always
    read; the windows of the joined reading are added to it, so a join only turns a fail into a pass."""
    rules = rules_now() if rules is None else frozenset(rules)
    joins = frozenset({"currency_join", "sign_join"})
    found = _windows_read_base(gold, out, point, k, whole=whole, rules=rules - joins, first=first)
    if first and found:
        return found
    sites = align.join_sites(out)
    for join in ("currency_join", "sign_join"):
        if join not in rules or join not in sites:
            continue
        more = _windows_read_base(gold, out, point, k, whole=whole, rules=(rules - joins) | {join})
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
    rules: Iterable[str] | None = None,
    first: bool = False,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the raw candidates. Identified by
    the content tokens they cover, the cheapest per identity. With `gold_glued_units` the gold is also read
    with the space between a number and its unit, `%` or currency sign taken out (`10 kg` as `10kg`)."""
    rules = rules_now() if rules is None else frozenset(rules)
    found = _split_decimals_out(gold, out, _windows(gold, out, point, k, whole, rules, first), rules)
    if first and found:
        return found
    alternatives = []
    if "gold_glued_units" in rules and point in (CASED, WORDS):
        alternatives.append(_glued_units(gold))
    spaced = getattr(gold, "spaced", None)
    if point in (CASED, WORDS):
        # `878519 , 878520` is joined by the reader; the blanks it had are still free beside the comma
        alternatives.append(spaced)
    for other in alternatives:
        if other is None:
            continue
        more = _split_decimals_out(
            gold,
            out,
            _windows(
                other,
                out,
                point,
                k,
                whole,
                rules | {"spaced_separators"} if other is spaced else rules,
            ),
            rules,
        )
        if whole:
            found = found or more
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
    rules: frozenset[str],
    first: bool = False,
) -> list[Window]:
    found = _windows_under(gold, out, point, k, whole, rules, first=first)
    if whole or equiv.current() is None or not found or first:
        return found
    # args.equiv never moves an existing window: a window is identified by its content tokens, and where
    # the page would give it without the declaration, its cell bounds are those (the declaration may make
    # another alignment of the same tokens cheaper, which must not change the bounds the verdict reports and a
    # selection reads)
    with equiv.using(None):
        base = _windows_under(gold, out, point, k, whole, rules)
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
    rules: frozenset[str],
    first: bool = False,
) -> list[Window]:
    """The windows of the gold in the output. A number written `a,b` inside a closed bracket reads as the list
    `a`, `,`, `b` and as one number: a gold that writes it so (a decimal comma, `47,5`) is also read as the
    list where the window holds such a number of the output, which the bracket splits (law
    `bracket_decimal`)."""
    found = _windows_once(gold, out, point, k, whole, rules, first=first)
    if whole or first and found or "quantity_spec" not in rules or point == TEXT:
        return found
    # two readings of the page's closed bracket, each with its own gold: a number written `a,b` (`47,5`), and
    # a number list written with blanks (`7, 8`) that the gold leaves outside a closed bracket (a bracket the
    # gold leaves open, or closes unmatched): `(7, 8` is found in `(7, 8)`
    gold_cn = _comma_numbers(gold)
    gold_lc = _list_commas(gold, False)
    if not gold_cn and not gold_lc:
        return found
    inside, page_cn, page_lc = _page_bracket_commas(out)
    kinds = []
    if gold_cn:
        split = {i for i in page_cn if inside[i]}
        if split:
            kinds.append((page_cn, split))
    if gold_lc:
        split = {i for i in page_lc if inside[i]}
        if split:
            kinds.append((page_lc, split))
    if not kinds:
        return found
    seen = {(w.first, w.last, w.lo, w.hi): w for w in found}
    for w in _windows_once(gold, out, point, k, whole, rules, lists_anywhere=True):
        key = (w.first, w.last, w.lo, w.hi)
        for commas, split in kinds:
            held = [i for i in commas if w.first <= i <= w.last]
            if held and all(i in split for i in held) and (key not in seen or w.cost < seen[key].cost):
                seen[key] = w
                break
    return sorted(seen.values(), key=lambda w: (w.first, -w.last))


def _split_decimals_out(
    gold: list[Token], out: list[Token], found: list[Window], rules: frozenset[str]
) -> list[Window]:
    """The windows that do not take in a number the page splits with a blank after its comma (`47, 5`), when
    the gold writes a number with a comma, outside every closed bracket, and no blank after one: that is one
    number, and the blank makes two (law `bracket_decimal`, docs/scoring/chain.md). A gold inside a closed
    bracket is a list (`(1.13,3.99)`), whose blank is free."""
    if "quantity_spec" not in rules or getattr(gold, "spaced", None) is not None:
        return found  # (a gold that writes a blank after a comma has its own spaced reading)
    gold_cn = _comma_numbers(gold)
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


def _windows_once(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: frozenset[str],
    lists_anywhere: bool = False,
    first: bool = False,
) -> list[Window]:
    if point == CASED and k:
        raise ValueError(
            "a Cased claim keeps its budget at 0 (case-protected edits with a budget are defeated by "
            "deleting then inserting)"
        )
    # a gold that is nothing but footnote marks keeps them, and so does the output it is read against
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    if point == WORDS and "quantity_spec" in rules:
        # a gold's plain letters fold with a page's number-bound ones (cost.sub)
        rules = rules | {"unit_fold"}
    a = cells(gold, point, gold=True, rules=rules, keep_marks=keep, lists_anywhere=lists_anywhere)
    if (whole or _SPANNING.get()) and equiv.current() is None and align.letters(out) - len(a) > k:
        return []  # the whole unit, or a spanning window, takes in more letters than the gold has cells
    b = cells(out, point, gold=False, rules=rules, keep_marks=keep)
    a, b = _reglue_quantity_tails(a, gold, b, out), _reglue_quantity_tails(b, out, a, gold)
    a, b = _align_unit_chains(a, b, gold, out, point)
    a, b = _align_signed_exponents(a, b), _align_signed_exponents(b, a)
    if not whole and "number_in_qty" in rules:
        b = _open_number_edges(gold, b, out)
    if whole:
        # the whole supplied unit: one cell group (a unit across table cells is refused), and an empty gold
        # equals an empty unit (free spaces and breaks aside)
        if len({c.group for c in b if out[c.tok].cls in CONTENT}) > 1:
            return []
        if align.too_long(a, b, k, sum(1 for c in b if not c.free)):
            return []
        found = [
            Window(-1, -1, c, 0, len(b))
            for _, _, c in chain_search.search(a, b, k, whole=True, osa="osa" in rules, rules=rules)
        ]
        if found and "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]:
            # the Mark law holds for the whole unit as for a window (a gold's `[1]` is not a printed `1`)
            ends = [x for x, t in enumerate(out) if t.cls in CONTENT or t.cls == MARK]
            if ends and not chain_search.marks_agree(
                gold,
                out,
                Window(ends[0], ends[-1], 0, 0, len(b)),
                k,
                point,
            ):
                return []
        return found
    if not any(c.kind != "s" and c.kind != "b" for c in a):
        return []
    spanning = _SPANNING.get()
    held = (_held_bounds(b, out) or False) if spanning else None  # False: no cell to cover
    if held and align.too_long(a, b, k, sum(1 for c in b[held[0] : held[1] + 1] if not c.free)):
        return []  # a window that covers the whole cell cannot be within `k` of a gold this short
    marks = "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]

    def stands(w: Window) -> bool:
        return (
            not _ends_on_enumerator(w, out)
            and (not spanning or _spans_output(w, b, out, held))
            and (not marks or chain_search.marks_agree(gold, out, w, k, point))
        )

    found = chain_search.collect_windows(a, b, out, k, whole, rules, stands if first else None)
    wins = sorted(found.values(), key=lambda w: (w.first, -w.last))
    wins = [w for w in wins if not _ends_on_enumerator(w, out)]
    if spanning:
        wins = [w for w in wins if _spans_output(w, b, out, held)]
    if marks:
        wins = [w for w in wins if chain_search.marks_agree(gold, out, w, k, point)]
    return wins


def _same_span(folded: list[Token], starts: list[int], n: int) -> bool:
    """Whether tokens n and n + 1 of a rendered reading are two tokens of one math span."""
    if not 0 <= n < len(folded) - 1 or not (folded[n].math and folded[n + 1].math):
        return False
    return bisect.bisect_right(starts, folded[n].start) == bisect.bisect_right(starts, folded[n + 1].start)


def _rendered_windows(
    gold: list[Token],
    folded: list[Token],
    starts: list[int],
    point: str,
    k: int,
    whole: bool,
    rules,
) -> list[tuple[int, int, Window]]:
    """The windows of one rendered reading, as (first, last, window) placed on the paired tokens: a window
    that ends inside a span, or on a math exponent the gold does not write, is left out."""
    placed = []
    for w in _windows_read(gold, folded, point, k, whole=whole, rules=rules):
        if _same_span(folded, starts, w.first - 1) or _same_span(folded, starts, w.last):
            continue  # a span is read whole or not at all
        end = folded[w.last]
        raised = end.text in _RAISED
        written = gold[-1].text[-1:]
        if end.math and end.cls == SYM and raised and not (written.isdigit() or written in _RAISED):
            continue  # a math exponent the gold does not write is exact, not a free mark
        a = max(bisect.bisect_right(starts, folded[w.first].start) - 1, 0)
        b = max(bisect.bisect_right(starts, folded[w.last].end - 1) - 1, 0)
        placed.append((a, b, Window(a, b, w.cost, w.lo, w.hi)))
    return placed


def _with_rendered_math(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules,
    *,
    first: bool = False,
) -> list[Window]:
    """Add-only: a gold with no math is also read against the output with each math span read as it renders
    (`($ n=15 $)` is `(n=15)`, as `table_cell` reads a cell), once with the blanks TeX
    drops
    and once with the blanks the span's author wrote; the windows of those readings are placed on the paired
    tokens by their offsets. A gold that holds math keeps its own reading (`_literal_for`)."""
    if any(t.math for t in gold):
        return found
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    mapped = []
    for attr in ("folded", "folded_blanks"):
        folded = getattr(out, attr, None)
        if folded is None:
            continue
        placed = _rendered_windows(gold, folded, starts, point, k, whole, rules)
        if (whole or first) and placed:
            return found or [w for _, _, w in placed]
        for a, b, w in placed:
            if (a, b) not in have:
                have.add((a, b))
                mapped.append(w)
    return sorted(found + mapped, key=lambda w: (w.first, -w.last)) if mapped else found


def _with_unstruck(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """The windows of the page read without its struck-through text, added to those of the page as it is
    (add-only, as the cut and set-apart readings are), placed on the page's tokens by their offsets."""
    bare = unstruck(out)
    if bare is None:
        return found
    more = _windows_read(gold, bare, point, k, whole=whole, rules=rules)
    # the readings compose: a leader run (the gold's or the page's) is layout on the page without its struck
    # text too
    more = _with_leader_blank(more, gold, bare, point, k, whole, rules)
    if whole:
        return found or more
    if not more:
        return found
    starts = _token_starts(out)
    if getattr(bare, "text", ""):
        page = _PAGE_RUN.get()
        origin = None
        if page is not None:
            bkey = ("bare_origin", id(out), id(bare))
            cached = page.get(bkey)
            if cached is not None and cached[0] is out and cached[1] is bare:
                origin = cached[2]
        if origin is None:
            dropped = readings.dropped_struck(out)
            origin = _bare_origin(
                getattr(out, "text", ""),
                bare.text,
                [(t.start, t.end) for i, t in enumerate(out) if i in dropped],
            )
            if page is not None:
                page[("bare_origin", id(out), id(bare))] = (out, bare, origin)
    else:
        origin = None

    def at(off: int) -> int:
        return off if origin is None else origin[min(off, len(origin) - 1)]

    have = {(w.first, w.last) for w in found}
    placed = []
    for w in more:
        a = max(bisect.bisect_right(starts, at(bare[w.first].start)) - 1, 0)
        b = max(bisect.bisect_right(starts, at(max(bare[w.last].end - 1, 0))) - 1, 0)
        if (a, b) not in have:
            have.add((a, b))
            placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


def _with_alts(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """The windows of the page read with some optional features out (combs as written, raised runs
    `MAX_READINGS` readings in all) against the gold read the same way, added to those of the page as printed
    (add-only: a positive claim passes on either reading), placed on the page's tokens by their offsets."""
    alts = dict(getattr(out, "alts", None) or {})
    galts = getattr(gold, "galts", None) or {}
    # a gold with a variant the page has none of: the variant against the page as it is (no placing)
    for removed in galts:
        if not any(removed <= have for have in alts):
            alts[removed] = out
    if not alts:
        return found
    base_text = getattr(out, "text", "")
    starts = _token_starts(out)
    have = {(w.first, w.last) for w in found}
    placed: list[Window] = []
    page = _PAGE_RUN.get()
    for removed, alt in alts.items():
        if point == "Text" and "nomark" in removed:
            continue  # (at Text a mark costs its characters: only from Cased on is it free)
        more = _windows_read(_gold_for(gold, removed), alt, point, k, whole=whole, rules=rules)
        if whole:
            if more and not found:
                return more
            continue
        if not more:
            continue
        if alt is out:
            origin = None
            last = len(base_text)
        else:
            origin = None
            if page is not None:
                skey = ("subseq_origin", id(out), id(alt))
                cached = page.get(skey)
                if cached is not None and cached[0] is out and cached[1] is alt:
                    origin = cached[2]
            if origin is None:
                origin = _subsequence_origin(base_text, alt.text)
                if page is not None:
                    page[("subseq_origin", id(out), id(alt))] = (out, alt, origin)
            last = len(origin) - 1
        for w in more:
            o_first = min(alt[w.first].start, last)
            o_last = min(max(alt[w.last].end - 1, 0), last)
            if origin is not None:
                o_first, o_last = origin[o_first], origin[o_last]
            a = max(bisect.bisect_right(starts, o_first) - 1, 0)
            b = max(bisect.bisect_right(starts, o_last) - 1, 0)
            if (a, b) not in have and _holds_letters(out[a : b + 1], alt[w.first : w.last + 1]):
                have.add((a, b))
                placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


def _with_set_apart(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """With `sup_exponent`, a raised digit right after a number is
    also read set apart from it, on the gold and on the page (add-only, as the cut and literal readings are):
    the windows of that reading, placed on the page's tokens by their offsets, unless the gold writes an
    exponent itself."""
    if _explicit_exponent(gold):
        return found
    apart_gold = _set_apart(gold)
    apart_out = _page_reading("set_apart", out, _set_apart)
    if apart_gold is None and apart_out is None:
        return found
    more = _windows_read(
        gold if apart_gold is None else apart_gold,
        out if apart_out is None else apart_out,
        point,
        k,
        whole=whole,
        rules=rules,
    )
    if whole:
        return found or more
    alt = out if apart_out is None else apart_out
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    placed = []
    for w in more:
        a = max(bisect.bisect_right(starts, alt[w.first].start) - 1, 0)
        b = max(bisect.bisect_right(starts, alt[w.last].end - 1) - 1, 0)
        if (a, b) not in have:
            have.add((a, b))
            placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


def _with_leader_blank(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    whole: bool,
    rules: Iterable[str] | None,
) -> list[Window]:
    """An interior leader run of the page is also read as the blank the gold writes
    there (add-only, as the set-apart reading is): the windows of that reading, placed on the page's tokens by
    their offsets. A gold that has no blank there, or another character, is not met by it. Read at every
    point, the Cased one too: a leader is layout whatever the case."""
    blank = _page_reading("leader_blanked", out, _leader_blanked)
    # the same law on the gold: an interior leader run the gold writes is a blank on both sides (symmetry), so
    # a gold `x .... y` meets a page `x y` as a gold `x y` meets a page `x .... y`
    gold_bare = _leader_blanked(gold)
    if gold_bare is not None:
        more = _windows_read(gold_bare, out, point, k, whole=whole, rules=rules)
        seen = {(f.first, f.last) for f in found}
        found = found + [w for w in more if (w.first, w.last) not in seen]
    if blank is None:
        return found
    # the gold's own dot runs (`x... a b`) meet the page's: the page's interior leader that is the gold's
    # blank is the one read as a blank, whichever of the page's runs the gold's dots meet
    blanks = [blank]
    runs = sum(1 for m in _LEADER_RUN.finditer("".join(t.text for t in gold)) if leaders.is_leader(m[0]))
    n_runs = _page_reading("interior_runs", out, _interior_runs)
    if runs and n_runs > 1:
        blanks += [
            b
            for keep in itertools.islice(
                itertools.combinations(range(n_runs), min(runs, n_runs - 1)), _LEADER_KEEPS
            )
            if (b := _page_reading("leader_blanked", out, _leader_blanked, frozenset(keep))) is not None
        ]
    # the gold with its own interior runs read as blanks meets the page with its runs read as blanks too: a
    # leader on each side is layout on each, independently (`a .... b c d` is met by `a b c .... d`)
    golds = [gold] if gold_bare is None else [gold, gold_bare]
    more_all = [(b, _windows_read(g, b, point, k, whole=whole, rules=rules)) for b in blanks for g in golds]
    if whole:
        return found or next((m for _, m in more_all if m), [])
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    placed = []
    for blank, more in more_all:
        for w in more:
            a = max(bisect.bisect_right(starts, blank[w.first].start) - 1, 0)
            b = max(bisect.bisect_right(starts, blank[w.last].end - 1) - 1, 0)
            if (a, b) not in have:
                have.add((a, b))
                placed.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + placed, key=lambda w: (w.first, -w.last)) if placed else found


def _with_cuts(
    found: list[Window],
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int,
    rules: frozenset[str] | None,
) -> list[Window]:
    """`found` and the windows of the cut readings of `out`, placed on the page's tokens by their offsets."""
    rules_ = rules_now() if rules is None else frozenset(rules)
    if (
        "window_edges" not in rules_
        or "quantity_spec" not in rules_
        or not any(t.cls == QTY for t in gold)
        or not getattr(out, "text", "")
    ):
        return found
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    more: list[Window] = []
    matches: dict[tuple[Token, ...], list[Window]] = {}
    for c1, alt in _cut_parts(out):
        key = tuple(alt)
        if key not in matches:
            matches[key] = _windows_read(gold, alt, point, k, rules=rules_)
        for w in matches[key]:
            first = max(bisect.bisect_right(starts, c1 + alt[w.first].start) - 1, 0)
            last = max(bisect.bisect_right(starts, c1 + alt[w.last].end - 1) - 1, 0)
            if (first, last) not in have:
                have.add((first, last))
                more.append(Window(first, last, w.cost, w.lo, w.hi))
    return sorted(found + more, key=lambda w: (w.first, -w.last)) if more else found


def _marks_as_text(tokens: list[Token]) -> list[Token]:
    """Each Mark as the text view writes it: a blank (unless one is there) and a word of its own, a number
    when it is digits (`parsing.<sup>1</sup>` reads `parsing. 1`). The blank is the Mark's: never free."""
    out: list[Token] = []
    for t in tokens:
        if t.cls == MARK and "inline_mark" in t.markup:
            # a symbol printed on the line (`x*`): the text view writes it glued, the symbol the gold reads
            t = t.replace(cls=SYM, canon=t.text)
        elif t.cls == MARK:
            if out and out[-1].cls not in (SPACE, BREAK):
                blank = frozenset({"mark_blank"})
                out.append(t.replace(cls=SPACE, text=" ", canon=" ", markup=blank))
            t = t.replace(cls=QTY if t.text.isdigit() else WORD, canon=t.text)
        out.append(t)
    return out
