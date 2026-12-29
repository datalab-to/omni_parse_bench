"""Linear work bounds for reading (D3: work stays within the bound; chain.md: cost of a page)."""

import time

import pytest
from support.work_lines import assert_linear_work

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

# lines run per character of a leader run (measured at 1,000 to 4,000 characters, rounded up);
# twice it is allowed
_LEADER_LINES_A_CHAR = {
    (".", "x"): 261, (".", "5"): 212, (".", ""): 177,
    ("-", "x"): 387, ("-", "5"): 337, ("-", ""): 301,
    ("\u2026", "x"): 1069, ("\u2026", "5"): 326, ("\u2026", ""): 211,
    ("\u2014", "x"): 733, ("\u2014", "5"): 364, ("\u2014", ""): 327,
    ("\u00b7", "x"): 289, ("\u00b7", "5"): 240, ("\u00b7", ""): 203,
}  # fmt: skip


def _seconds_to_read(chars: int) -> float:
    page = "<p>$" + "x+" * (chars // 2) + "$</p>"
    start = time.perf_counter()
    reader.read(page)
    return time.perf_counter() - start


@pytest.mark.parametrize("ch", [".", "-", "…", "—", "·"])
@pytest.mark.parametrize("tail", ["x", "5", ""])
def test_a_long_leader_run_is_read_in_work_linear_in_its_length(ch, tail):
    def page(n):
        return f"<p>name {ch * n}{tail}</p>"

    assert_linear_work(
        lambda n: lambda: chain.tokens_of_output(page(n)),
        sizes=(1000, 2000, 4000),
        per_unit=2 * _LEADER_LINES_A_CHAR[ch, tail],
    )


@pytest.mark.cpu_relative
def test_a_line_of_millions_of_characters_is_read_in_work_that_doubles_with_it():
    """Reading a line of 400 000, 800 000 and 1 600 000 characters costs at most four times the work for
    each doubling."""
    small, middle, large = (_seconds_to_read(n) for n in (400_000, 800_000, 1_600_000))
    assert middle <= 4 * small, f"{small:.1f}s for 400k, {middle:.1f}s for 800k"
    assert large <= 4 * middle, f"{middle:.1f}s for 800k, {large:.1f}s for 1.6M"


def test_long_inputs_are_linear_and_do_not_recurse():
    """A long fraction chain reads without recursion, and a very long line of symbols reads in time linear
    in its length."""
    assert_linear_work(lambda n: lambda: reader.tokenize("1/" * n + "1"), (1000, 2000), per_unit=910)
    assert_linear_work(lambda n: lambda: reader.tokenize("§" * n), (5000, 10000), per_unit=550)

    toks = reader.tokenize("1/" * 20000 + "1")
    assert toks[0].cls == reader.QTY and all(t.cls in (reader.QTY, reader.SYM) for t in toks)
    syms = reader.tokenize("§" * 200000)
    assert [t.text for t in syms] == ["§"] * 200000


def test_long_rewritten_run_reads_in_work_linear_in_its_length():
    """A long stretch that the fold rewrites everywhere (full-width bars) keeps exact source spans and reads
    in time linear in its length."""
    assert_linear_work(lambda n: lambda: reader.tokenize("｜ " * n), (400, 800, 1600), per_unit=1380)

    text = "｜ " * 8000
    toks = reader.tokenize(text)
    bars = [t for t in toks if t.canon == "|"]
    assert [t.text for t in bars] == ["｜"] * 8000
    assert all(t.end - t.start == 1 for t in bars)
    assert bars[3].start == 6


def test_hidden_tails_and_segmented_line_read_in_linear_work():
    """Removing many hidden elements with tails and scanning a line of many segments both run in
    linear work."""
    assert_linear_work(
        lambda n: lambda: reader.read("<p>" + "<template>x</template>t" * n + "</p>"),
        (500, 1000, 2000),
        per_unit=600,
    )
    assert_linear_work(
        lambda n: lambda: reader.read("<p>" + "<b>a</b>" * n + "</p>"),
        (500, 1000, 2000),
        per_unit=600,
    )


@pytest.mark.parametrize("head", ["hello ", "7"])
def test_a_long_word_costs_its_length_with_or_without_a_digit(head):
    """A present test on a page holding one very long word runs in work linear in its length, whether or not
    the word holds a digit."""
    test = schema.Present(schema.Text("a", 0))

    def make(n):
        return lambda: text_claims.present(test, views.html("<p>" + head + "a" * n + "</p>"))

    assert_linear_work(make, (500, 1000, 2000), per_unit=15000)


def test_nfd_scan_line_with_many_signs_reads_in_linear_work():
    """An NFD line carrying `Scan` edges (such as a soft newline) and many signs reads in linear work:
    `sign_flags` reuses one per-line NFC mapping rather than re-scanning prefixes per sign."""
    assert_linear_work(
        lambda n: lambda: reader.read("<p>a\n" + "e\u0301 - " * n + "</p>"),
        (100, 200, 400),
        per_unit=6000,
    )
