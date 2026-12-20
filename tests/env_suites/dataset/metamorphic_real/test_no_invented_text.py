"""Dataset-mode @every_real_test checks from test_no_invented_text.py."""

from __future__ import annotations

import hashlib
import random

from metamorphic.common import escaped, every_real_test, passes
from metamorphic.test_page_guards import letters_of, ni_letters

from ._helpers import run_meta

MIN_SPAN = 10  # the no_invented_text min_span default (docs/scoring/no_invented_text.md)


def page(blocks: list[str], cs: list[str] = ()) -> str:
    """The lines as paragraphs, the extra strings as table cells."""
    return "".join(f"<p>{escaped(b)}</p>" for b in blocks) + (
        "<table>" + "".join(f"<tr><td>{escaped(c)}</td></tr>" for c in cs) + "</table>" if cs else ""
    )


def cells(t) -> list[str]:
    return [x for x in t.params.extra if len(ni_letters(x)) >= 2]


def lines(t) -> list[str]:
    """The blocks a page's text is written in: its lines with a letter."""
    return [x for x in t.params.content.split("\n") if len(ni_letters(x)) >= 2]


def stranger(t, n: int) -> str:
    """`n` letters that the page's text, as far as one can tell, lacks: seeded by the test."""
    r = random.Random(hashlib.sha256(t.id.encode()).digest())
    s = "".join(r.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(n))
    return " ".join(s[i : i + 8] for i in range(0, n, 8))


def _run_no_invented(dataset_ctx, sample_pools, label: str, ok) -> None:
    tests = sample_pools.no_invented
    assert tests, "no real no_invented_text tests in dataset"
    bad = run_meta(
        dataset_ctx,
        f"no_invented:{label}",
        tests,
        lambda t, _state: [] if ok(t) else [t.id],
    )
    assert not bad, f"{label}: {len(bad)} of {len(tests)} fail, e.g. {bad[:5]}"


@every_real_test(
    {"M350": "no_invented_text tests"},
    note="every real test fails a page that adds an invented block of 60 letters, wherever it is written, "
    "and passes the page's own lines first",
)
def test_every_real_test_fails_an_invented_block(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its own lines (and extra strings as cells), and fails when a
    block of 60 letters that the page lacks is written first, last or between them. [M350]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, cs, new = lines(t), cells(t), stranger(t, 60)
        return (
            passes(t.params, page(bs, cs))
            and not passes(t.params, page([new, *bs], cs))
            and not passes(t.params, page([*bs, new], cs))
            and not passes(t.params, page([*bs[:1], new, *bs[1:]], cs))
        )

    _run_no_invented(dataset_ctx, sample_pools, "invented_block", ok)


@every_real_test(
    {"M351": "no_invented_text tests"},
    note="every real test passes its own lines in reverse order, upper case and in table cells",
)
def test_every_real_test_ignores_order_case_and_layout(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines in reverse order, in upper case,
    and written as the cells of a table. [M351]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, cs = lines(t), cells(t)
        as_cells = "<table>" + "".join(f"<tr><td>{escaped(b)}</td></tr>" for b in bs) + "</table>"
        return (
            passes(t.params, page(bs[::-1], cs))
            and passes(t.params, page([b.upper() for b in bs], cs))
            and passes(t.params, as_cells + page([], cs))
        )

    _run_no_invented(dataset_ctx, sample_pools, "order_case_layout", ok)


@every_real_test(
    {"M352": "no_invented_text tests"},
    note="every real test passes with every second line left out, when a quarter of its letters remains",
)
def test_every_real_test_passes_with_lines_left_out(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with every second line left out, whenever a
    quarter of the page's letters remains. [M352]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs = lines(t)
        kept = bs[::2]
        if letters_of(kept) < 0.25 * len(ni_letters(t.params.content)):
            return True
        return passes(t.params, page(kept, cells(t)))

    _run_no_invented(dataset_ctx, sample_pools, "lines_left_out", ok)


@every_real_test(
    {"M353": "no_invented_text tests"},
    note="every real test passes with its lines written twice, each as a block of its own",
)
def test_every_real_test_passes_with_every_line_written_twice(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines written twice over, each copy a
    block of its own. [M353]
    Why it matters for a score: as above, over the dataset's own pages."""
    _run_no_invented(
        dataset_ctx,
        sample_pools,
        "lines_twice",
        lambda t: passes(t.params, page([*lines(t), *lines(t)], cells(t))),
    )


@every_real_test(
    {"M354": "no_invented_text tests"},
    note="every real test passes with a word of its page written again inside every second line",
)
def test_every_real_test_passes_with_a_word_of_the_page_added(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with a word of the page written
    once more at the middle of every second line of 6 words or more. [M354]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        ws = t.params.content.split()
        if not ws:
            return True
        out = []
        for i, b in enumerate(lines(t)):
            parts = b.split()
            if len(parts) >= 6 and i % 2 == 0:
                parts.insert(len(parts) // 2, ws[(7 * i) % len(ws)])
            out.append(" ".join(parts))
        return passes(t.params, page(out, cells(t)))

    _run_no_invented(dataset_ctx, sample_pools, "word_added", ok)


@every_real_test(
    {"M355": "no_invented_text tests"},
    note="every real test passes with a block of 30 invented letters among its lines",
)
def test_every_real_test_passes_with_a_short_invented_block(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with a block of 30 letters that
    the page lacks written first, in the middle and last. [M355]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        bs, new = lines(t), stranger(t, 30)
        return all(
            passes(t.params, page(b, cells(t)))
            for b in ([new, *bs], [*bs[: len(bs) // 2], new, *bs[len(bs) // 2 :]], [*bs, new])
        )

    _run_no_invented(dataset_ctx, sample_pools, "short_invented_block", ok)


@every_real_test(
    {"M356": "no_invented_text tests"},
    note="every real test passes with 15 invented letters written inside every second line whose halves "
    "hold min_span letters, up to ten",
)
def test_every_real_test_passes_with_a_short_invented_run_inside_lines(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with a run of 15 letters that the
    page lacks written in the middle of every second line of 6 words or more whose two halves each hold
    `min_span` (10) letters or more, up to ten lines: each page cell next to the run still lies in a run of
    `min_span` page cells. [M356]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        new, out, n = stranger(t, 15).replace(" ", ""), [], 0
        for i, b in enumerate(lines(t)):
            parts = b.split()
            k = len(parts) // 2
            halves = (" ".join(parts[:k]), " ".join(parts[k:]))
            held = all(sum(ch.isalpha() for ch in h) >= MIN_SPAN for h in halves)
            if len(parts) >= 6 and n < 10 and i % 2 == 0 and held:
                parts.insert(k, new)
                n += 1
            out.append(" ".join(parts))
        return passes(t.params, page(out, cells(t)))

    _run_no_invented(dataset_ctx, sample_pools, "short_run_inside_lines", ok)


@every_real_test(
    {"M357": "no_invented_text tests"},
    note="every real test passes with its extra strings as table cells, and ignores the extra strings "
    "of a page that does not need them",
)
def test_every_real_test_reads_its_extra_strings_as_support(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with its extra strings written as
    table cells, and still passes when a copy of each extra string is written once more. [M357]
    Why it matters for a score: as above, over the dataset's own pages."""
    _run_no_invented(
        dataset_ctx,
        sample_pools,
        "extra_strings",
        lambda t: passes(t.params, page(lines(t), cells(t) * 2)),
    )


@every_real_test(
    {"M358": "no_invented_text tests"},
    note="every real test ignores a 60-letter figure body and image description, and fails a caption "
    "of it and a run of invented numbers",
)
def test_every_real_test_ignores_figure_bodies_and_reads_captions(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes on its page's lines with a run of 60 invented letters
    as a figure's body and as an image description, and fails when the run is a figure's caption or
    when the page's lines are followed by a run of invented numbers (a number is invented text). [M358]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        base, new = page(lines(t), cells(t)), stranger(t, 60)
        numbers = "<p>" + " ".join(f"{i * 7919 % 10007}" for i in range(80)) + "</p>"
        return (
            passes(t.params, base + f"<figure><p>{new}</p><figcaption>Figure 1</figcaption></figure>")
            and passes(t.params, base + f"<img alt='{new}'>")
            and not passes(t.params, base + numbers)
            and not passes(t.params, base + f"<figure><figcaption>{new}</figcaption></figure>")
        )

    _run_no_invented(dataset_ctx, sample_pools, "figures", ok)


@every_real_test(
    {"M359": "no_invented_text tests"},
    note="every real test passes an empty output (M522) and the page's first lines, up to under a "
    "quarter of its letters and beyond",
)
def test_every_real_test_passes_an_output_of_few_words_of_its_page(dataset_ctx, sample_pools):
    """Every real no_invented_text test passes an empty output (M522) and a page of its own first lines
    that holds fewer than a quarter of its letters. [M359]
    Why it matters for a score: as above, over the dataset's own pages."""

    def ok(t):
        total, short, n = len(ni_letters(t.params.content)), [], 0
        for b in lines(t):
            if n + len(ni_letters(b)) >= 0.25 * total:
                break
            short.append(b)
            n += len(ni_letters(b))
        return passes(t.params, "") and (not short or passes(t.params, page(short)))

    _run_no_invented(dataset_ctx, sample_pools, "few_words", ok)
