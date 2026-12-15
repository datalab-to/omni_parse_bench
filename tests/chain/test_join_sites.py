"""The currency and sign joins of `_windows_read` are searched only where the output has a place for them
(`join_sites`): a page with none is read once, not once for each join, and a page with one reads as before."""

import itertools
import time

from omni_parse_bench import chain

BOTH = frozenset({"currency_join", "sign_join"})
PIECES = ["$", "-", "−", "+", ".", "A", "€", "＄"]
BREAKS = ["", "<br>", "</p><p>", " "]
NUMBERS = ["422,091", "0.687", "12", "x", "3²"]


def _page(sign: str, brk: str, num: str) -> str:
    return f"<p>Total {sign}{brk}{num} and more text.</p>"


def _windows(page: str, gold: str, point: str, sites):
    out = chain.tokens_of_output(page)
    original = chain.align.join_sites
    chain.align.join_sites = lambda tokens: sites(tokens)
    try:
        with chain.page_run():
            return chain.windows(chain.tokens_of_gold(gold), out, point)
    finally:
        chain.align.join_sites = original


def test_gated_joins_find_the_windows_of_every_join_read_everywhere():
    """Holds in both directions: the windows with the gate equal those with both joins always read."""
    golds = ["$ 422,091", "- 0.687", "− 0.687", "422,091", "Total", "A 12", "+ 12"]
    for (sign, brk, num), gold in itertools.product(itertools.product(PIECES, BREAKS, NUMBERS), golds):
        page = _page(sign, brk, num)
        for point in (chain.CASED, chain.WORDS):
            both = _windows(page, gold, point, lambda t: BOTH)
            assert _windows(page, gold, point, chain.align.join_sites) == both, (page, gold, point)


def test_a_join_still_reads_where_the_output_has_its_place():
    assert chain.join_sites(chain.tokens_of_output("<p>Total $</p><p>422,091</p>")) == {"currency_join"}
    assert chain.join_sites(chain.tokens_of_output("<p>Total −<br>0.687</p>")) == {"sign_join"}
    assert not chain.join_sites(chain.tokens_of_output("<p>Total.</p><p>12</p>"))
    assert chain.windows(
        chain.tokens_of_gold("$ 422,091"), chain.tokens_of_output("<p>$</p><p>422,091</p>"), chain.WORDS
    )


def test_a_page_without_a_place_for_a_join_builds_its_cells_once_per_point(monkeypatch):
    out = chain.tokens_of_output("<p>entry.</p><p>12</p>" * 60)
    gold = chain.tokens_of_gold("entry")
    original = chain.align._cells
    builds = []

    def counted(tokens, point, **kwargs):
        if not kwargs["gold"]:
            builds.append(frozenset(kwargs["rules"] or ()) & BOTH)
        return original(tokens, point, **kwargs)

    monkeypatch.setattr(chain.align, "_cells", counted)
    with chain.page_run():
        assert chain.windows(gold, out, chain.WORDS)
    assert builds and not any(builds)


def test_a_long_page_with_a_symbol_and_number_across_breaks_is_read_in_bounded_time():
    """A generous bound (the page takes a small part of it): the output cells are not built for each join."""
    page = "<p>" + "Alpha beta gamma delta. " * 40 + "</p><p>1.1</p>" * 1500
    started = time.perf_counter()
    with chain.page_run():
        out = chain.tokens_of_output(page)
        for gold in ("Alpha beta", "gamma delta", "delta. 1.1", "absent words here"):
            chain.windows(chain.tokens_of_gold(gold), out, chain.WORDS)
    assert time.perf_counter() - started < 60
