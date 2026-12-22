"""A small chain probe the tests share."""

import importlib

from omni_parse_bench import chain
from omni_parse_bench.chain import align, search as chain_search
from omni_parse_bench.chain.cell_build import apply_site_forks
from omni_parse_bench.chain.cell_build.roles import digit_run
from omni_parse_bench.chain.cost import open_edges
from omni_parse_bench.chain.policy import Policy
from omni_parse_bench.chain.readings import SPANNING
from omni_parse_bench.reading.reader import CONTENT, MARK, Token

_chain_windows = importlib.import_module("omni_parse_bench.chain.windows")


def found(gold: str, out: str, point: str, k: int = 0) -> bool:
    """Whether the gold text matches the paragraph `out` at `point` within `k` edits."""
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def collect_windows_reference(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    first: bool = False,
    rules: Policy | None = None,
) -> list[chain.Window]:
    """Run `chain.search.collect_windows` directly with the cell setup and window filters as a reference."""
    pol = Policy() if rules is None else rules
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    a = align.cells(
        gold,
        point,
        gold=True,
        marks_free=pol.marks_free,
        currency_join=pol.currency_join,
        sign_join=pol.sign_join,
        keep_marks=keep,
    )
    b = align.cells(
        out,
        point,
        gold=False,
        marks_free=pol.marks_free,
        currency_join=pol.currency_join,
        sign_join=pol.sign_join,
        keep_marks=keep,
    )
    a, b = align.reglue_quantity_tails(a, gold, b, out), align.reglue_quantity_tails(b, out, a, gold)
    a, b = align.align_unit_chains(a, b, gold, out, point)
    a, b = align.align_signed_exponents(a, b), align.align_signed_exponents(b, a)
    b = align.lead_cells(b, out)
    edges = align.claim_number_edges(gold)
    units = align.bracket_units(out)
    alt = (
        align.cells(
            out,
            point,
            gold=False,
            marks_free=pol.marks_free,
            currency_join=pol.currency_join,
            sign_join=pol.sign_join,
            keep_marks=keep,
            split_brackets=False,
        )
        if units
        else None
    )
    a, b = apply_site_forks(a, gold), apply_site_forks(b, out, alt, units)
    if not any(c.kind != "s" and c.kind != "b" for c in a):
        return []
    spanning = SPANNING.get()
    read = open_edges(b, edges)
    held = (align.held_bounds(read, out) or False) if spanning else None
    a_extra = sum(end - mid for _, mid, end in getattr(a, "forks", ()))
    b_extra = sum(end - mid for _, mid, end in getattr(b, "forks", ()))
    if held:
        held_cells = sum(
            1 for c in read[held[0] : held[1] + 1] if not _chain_windows.free_for(_chain_windows.PAGE, c)
        )
        if align.too_long(a[: len(a) - a_extra] if a_extra else a, read, k, max(0, held_cells - b_extra)):
            return []
    marked = chain_search.numbered_markers(a, read)
    held_m = (align.held_bounds(marked, out) or False) if spanning and marked is not read else held

    def stands(w: chain.Window) -> bool:
        return (
            not align.ends_on_enumerator(w, out)
            and _chain_windows.markers_met(a, marked, w)
            and (not spanning or align.spans_output(w, marked, out, held_m))
        )

    found_wins = chain_search.collect_windows(
        a, b, out, k, False, pol.space_charged, stands, edges, early_stop=first
    )
    wins = sorted(found_wins.values(), key=lambda w: (w.first, -w.last))
    wins = [
        w for w in wins if not align.ends_on_enumerator(w, out) and _chain_windows.markers_met(a, marked, w)
    ]
    if spanning:
        wins = [w for w in wins if align.spans_output(w, marked, out, held_m)]
    if not keep:
        wins = [
            w
            for w in wins
            if w.first < 0
            or w.cost == 0
            or any(out[t].cls in CONTENT and not digit_run([out[t]]) for t in range(w.first, w.last + 1))
        ]
    return wins
