"""Page-level guard laws (`no_invented_text.md`, `no_excess_repeats.md`): invented-text coverage and
short/empty outputs, struck/symbol parity in `no_invented_text`, repeated-passage guard and footnote
marks, and high-repeat pages."""

import re

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from metamorphic.common import passes
from omni_parse_bench.reading import classes as _classes
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import compare, degenerate, no_excess
from omni_parse_bench.scorers.unit_tests import no_invented as ni
from omni_parse_bench.scorers.unit_tests import tests as _tests


def ni_letters(text: str) -> str:
    return "".join(c for c in text if _classes.is_letter_or_digit_category(c))


NI_RUN = 40
SUPPORT = "abcdefghijklm"
OTHER = "nopqrstuvwxyz"
WORD = st.text(SUPPORT, min_size=4, max_size=9)


def invented_word(n: int):
    return st.text(OTHER, min_size=n, max_size=n)


@st.composite
def a_ni_page(draw):
    words = draw(st.lists(WORD, min_size=30, max_size=70, unique=True))
    k = draw(st.integers(3, 6))
    cuts = sorted(
        draw(st.lists(st.integers(1, len(words) // 3 - 1), min_size=k - 1, max_size=k - 1, unique=True))
    )
    edges = [0, *(3 * c for c in cuts), len(words)]
    return words, [" ".join(words[a:b]) for a, b in zip(edges, edges[1:], strict=False)]


def ni_gold_of(words: list[str], extra: tuple[str, ...] = (), scope: str = "text") -> ni.NoInventedText:
    return ni.NoInventedText(" ".join(words), extra, NI_RUN, 10, 10, scope)


def scope_of(layout: str) -> str:
    return "table" if layout in ("table", "one row") else "text"


NI_LAYOUTS = {
    "paragraphs": lambda bs: "".join(f"<p>{b}</p>" for b in bs),
    "heading and list": lambda bs: (
        f"<h2>{bs[0]}</h2><ul>" + "".join(f"<li>{b}</li>" for b in bs[1:]) + "</ul>"
    ),
    "table": lambda bs: "<table>" + "".join(f"<tr><td>{b}</td></tr>" for b in bs) + "</table>",
    "one row": lambda bs: "<table><tr>" + "".join(f"<td>{b}</td>" for b in bs) + "</tr></table>",
    "upper case, bold": lambda bs: "".join(f"<p><b>{b.upper()}</b></p>" for b in bs),
}
NI_LAYOUT = st.sampled_from(list(NI_LAYOUTS))


def letters_of(blocks: list[str]) -> int:
    return sum(len(ni_letters(b)) for b in blocks)


def pad(n: int, alphabet: str = OTHER) -> str:
    s = "".join(alphabet[(i * 5 + i // 4) % len(alphabet)] for i in range(n))
    return " ".join(s[i : i + 6] for i in range(0, n, 6))


@given(a_ni_page(), st.integers(40, 120), NI_LAYOUT, st.integers(0, 6), st.data())
def test_an_invented_block_of_forty_letters_fails_an_output_that_passed(page, n, layout, at, data):
    """An output that writes the page's blocks passes, and fails once a block of 40 letters or more
    that the page's text lacks is written among them."""
    words, blocks = page
    new = data.draw(st.lists(invented_word(8), min_size=n // 8 + 1, max_size=n // 8 + 1))
    invented = " ".join(new)[:n]
    assume(len(ni_letters(invented)) >= NI_RUN)
    test = ni_gold_of(words, scope=scope_of(layout))
    assert passes(test, NI_LAYOUTS[layout](blocks))
    out = [*blocks]
    out.insert(min(at, len(out)), invented)
    assert not passes(test, NI_LAYOUTS[layout](out)), (layout, invented)


@given(a_ni_page(), NI_LAYOUT, st.randoms(use_true_random=False))
def test_the_order_layout_case_and_markup_of_supported_blocks_never_change_the_verdict(page, layout, rnd):
    """Supported blocks pass `no_invented_text` in any order, layout, case, and markup."""
    words, blocks = page
    test = ni_gold_of(words)
    shuffled = list(blocks)
    rnd.shuffle(shuffled)
    assert passes(test, NI_LAYOUTS[layout](blocks))
    assert passes(test, NI_LAYOUTS[layout](shuffled))
    assert passes(test, NI_LAYOUTS[layout](shuffled[::-1]))


@given(a_ni_page(), NI_LAYOUT, st.data())
def test_leaving_blocks_out_never_fails_an_output_that_keeps_a_quarter_of_the_page(page, layout, data):
    """Leaving blocks out never fails `no_invented_text` when at least a quarter of the page remains."""
    words, blocks = page
    keep = data.draw(st.lists(st.booleans(), min_size=len(blocks), max_size=len(blocks)))
    kept = [b for b, k in zip(blocks, keep, strict=True) if k]
    assume(letters_of(kept) >= 0.25 * letters_of(blocks))
    assert passes(ni_gold_of(words), NI_LAYOUTS[layout](kept))


@given(
    a_ni_page(),
    NI_LAYOUT,
    st.lists(st.tuples(st.integers(0, 5), st.integers(0, 8)), min_size=1, max_size=3),
)
def test_writing_a_supported_block_again_as_its_own_block_never_fails_an_output(page, layout, copies):
    """Repeating supported blocks as separate blocks never fails `no_invented_text`."""
    words, blocks = page
    out = list(blocks)
    for src, at in copies:
        out.insert(min(at, len(out)), blocks[src % len(blocks)])
    assert passes(ni_gold_of(words), NI_LAYOUTS[layout](out))


@given(a_ni_page(), NI_LAYOUT, st.integers(0, 5), st.integers(0, 40), st.integers(0, 69))
def test_adding_a_word_of_the_page_inside_a_block_never_fails_an_output(page, layout, b, at, w):
    """Adding a word of the page inside a block never fails `no_invented_text`."""
    words, blocks = page
    b %= len(blocks)
    parts = blocks[b].split()
    parts.insert(min(at, len(parts)), words[w % len(words)])
    out = [*blocks[:b], " ".join(parts), *blocks[b + 1 :]]
    assert passes(ni_gold_of(words), NI_LAYOUTS[layout](out)), out[b]


@given(a_ni_page(), st.integers(1, 39), NI_LAYOUT, st.integers(0, 6))
def test_an_invented_block_under_forty_letters_does_not_turn_a_pass_into_a_fail(page, n, layout, at):
    """An invented block under 40 letters does not turn a pass into a fail."""
    words, blocks = page
    invented = pad(n)
    assert len(ni_letters(invented)) == n
    out = [*blocks]
    out.insert(min(at, len(out)), invented)
    assert passes(ni_gold_of(words), NI_LAYOUTS[layout](out)), invented


@given(a_ni_page(), st.integers(1, 20), NI_LAYOUT, st.integers(0, 5), st.integers(0, 40))
def test_a_short_invented_run_inside_a_block_does_not_turn_a_pass_into_a_fail(page, n, layout, b, at):
    """A short invented run (1–20 letters) inside a block does not turn a pass into a fail."""
    words, blocks = page
    b %= len(blocks)
    parts = blocks[b].split()
    parts.insert(min(at, len(parts)), pad(n))
    out = [*blocks[:b], " ".join(parts), *blocks[b + 1 :]]
    assert passes(ni_gold_of(words), NI_LAYOUTS[layout](out)), out[b]


@given(a_ni_page(), st.lists(st.integers(45, 90), min_size=1, max_size=3), st.booleans())
def test_the_extra_strings_are_support_and_nothing_else_is(page, sizes, flip):
    """`extra` strings support table cells, and strings under 2 letters or already in the page do not."""
    words, blocks = page
    cells = [pad(n, OTHER[i:] + OTHER[:i]) for i, n in enumerate(sizes)]
    assume(len({ni_letters(c) for c in cells}) == len(cells))
    page_html = NI_LAYOUTS["paragraphs"](blocks)
    table = (
        "<table>" + "".join(f"<tr><td>{c}</td></tr>" for c in (cells[::-1] if flip else cells)) + "</table>"
    )
    assert not passes(ni_gold_of(words, scope="table"), page_html + table)
    assert passes(ni_gold_of(words, tuple(cells), "table"), page_html + table)
    assert passes(ni_gold_of(words, (*cells, "x", blocks[0], " ".join(words)), "table"), page_html + table)
    assert passes(ni_gold_of(words, ("x", blocks[0])), page_html)










RUN = 16
VOCAB = [f"w{i}" for i in range(200)]


def page_words(n: int) -> list[str]:
    return VOCAB[:n]


def blocks_of(words: list[str], cuts: list[int]) -> list[str]:
    edges = [0, *sorted(set(c for c in cuts if 0 < c < len(words))), len(words)]
    return [" ".join(words[a:b]) for a, b in zip(edges, edges[1:], strict=False)]


REPEAT_LAYOUTS = {
    "paragraphs": lambda bs: "".join(f"<p>{b}</p>" for b in bs),
    "one paragraph": lambda bs: "<p>" + " ".join(bs) + "</p>",
    "heading and list": lambda bs: (
        f"<h2>{bs[0]}</h2><ul>" + "".join(f"<li>{b}</li>" for b in bs[1:]) + "</ul>"
    ),
    "divs and breaks": lambda bs: "<div>" + "<br>".join(bs) + "</div>",
    "upper case": lambda bs: "".join(f"<p>{b.upper()}</p>" for b in bs),
    "table": lambda bs: "<table>" + "".join(f"<tr><td>{b}</td></tr>" for b in bs) + "</table>",
    "markdown table": lambda bs: "<p>" + "\n".join(f"| {b} |" for b in bs) + "</p>",
}
REPEAT_LAYOUT = st.sampled_from(list(REPEAT_LAYOUTS))


@st.composite
def a_repeat_page(draw):
    words = page_words(draw(st.integers(RUN, 80)))
    bs = blocks_of(words, draw(st.lists(st.integers(1, len(words) - 1), max_size=4)))
    return words, bs


def repeat_gold_of(words: list[str], times: int = 1) -> no_excess.NoExcessRepeats:
    return no_excess.NoExcessRepeats(" ".join(words * times), RUN)


@given(a_repeat_page(), st.randoms(use_true_random=False), REPEAT_LAYOUT, st.data())
def test_a_page_written_as_printed_passes_in_any_order_and_layout_and_with_text_left_out(
    page, rnd, layout, data
):
    """A page written as printed passes `no_excess_repeats` in any order, layout, and with blocks left out."""
    words, bs = page
    rnd.shuffle(bs)
    assert passes(repeat_gold_of(words), REPEAT_LAYOUTS[layout](bs)), (layout, bs)
    kept = data.draw(st.lists(st.sampled_from(bs), min_size=1, unique=True))
    assert passes(repeat_gold_of(words), REPEAT_LAYOUTS[layout](kept)), (layout, kept)


@given(
    a_repeat_page(),
    st.integers(1, 40),
    st.integers(0, 79),
    st.sampled_from(["before", "after", "middle"]),
    REPEAT_LAYOUT,
)
def test_a_run_of_its_words_written_once_more_fails_exactly_when_it_holds_16(page, k, at, where, layout):
    """A run of k words written once more fails `no_excess_repeats` iff k >= 16."""
    words, bs = page
    k = min(k, len(words))
    at = min(at, len(words) - k)
    extra = " ".join(words[at : at + k])
    edges = [sum(len(b.split()) for b in bs[:j]) for j in range(len(bs) + 1)]
    inner = [j for j, e in enumerate(edges) if 0 < j < len(bs) and not at < e < at + k]
    i = {"before": 0, "after": len(bs), "middle": inner[len(inner) // 2] if inner else len(bs)}[where]
    out = REPEAT_LAYOUTS[layout]([*bs[:i], extra, *bs[i:]])
    assert passes(repeat_gold_of(words), out) is (k < RUN), (k, where, layout, out)


@given(
    a_repeat_page(),
    st.booleans(),
    st.sampled_from(["$$ math $$", "\\( math \\)", "\\[ math \\]", "image description", "figure"]),
)
def test_text_in_math_a_figure_or_an_image_description_keeps_the_verdict(page, doubled, where):
    """Math spans, figures, and image descriptions do not alter `no_excess_repeats` verdicts."""
    words, bs = page
    out = "".join(f"<p>{b}</p>" for b in bs) + (f"<p>{' '.join(words[:RUN])}</p>" if doubled else "")
    loop = " ".join(words * 3)
    added = {
        "$$ math $$": f"<p>$${loop}$$</p>",
        "\\( math \\)": f"<p>\\({loop}\\)</p>",
        "\\[ math \\]": f"<p>\\[{loop}\\]</p>",
        "image description": f"<img alt='{loop}'>",
        "figure": f"<figure><p>{loop}</p><figcaption>Figure 1.</figcaption></figure>",
    }[where]
    assert passes(repeat_gold_of(words), out) is not doubled
    assert passes(repeat_gold_of(words), out + added) is not doubled, (where, doubled)


TABLE_FORMS = {
    "table": lambda rows: "<table>" + "".join(f"<tr><td>{r}</td></tr>" for r in rows) + "</table>",
    "cells": lambda rows: "<table><tr>" + "".join(f"<td>{r}</td>" for r in rows) + "</tr></table>",
    "nested table": lambda rows: (
        "<table><tr><td><table>"
        + "".join(f"<tr><td>{r}</td></tr>" for r in rows)
        + "</table></td></tr></table>"
    ),
    "markdown table": lambda rows: "<p>" + "\n".join(f"| {r} |" for r in rows) + "</p>",
    "markdown rows": lambda rows: "".join(f"<p>| {r} |</p>" for r in rows),
    "paragraphs": lambda rows: "".join(f"<p>{r}</p>" for r in rows),
}


@given(
    a_repeat_page(),
    st.lists(st.integers(16, 24), min_size=1, max_size=3),
    st.integers(1, 2),
    st.sampled_from(list(TABLE_FORMS)),
    st.sampled_from(["as printed", "a row more", "the table more"]),
)
def test_a_table_counts_as_text_however_it_is_written(page, sizes, times, form, state):
    """A table counts as text in `no_excess_repeats` however it is formatted."""
    words, bs = page
    tail = [f"t{i}" for i in range(sum(sizes))]
    rows, at = [], 0
    for n in sizes:
        rows.append(" ".join(tail[at : at + n]))
        at += n
    rows = rows * times
    gold = no_excess.NoExcessRepeats(" ".join(words + rows), RUN)
    extra = {"as printed": [], "a row more": rows[:1], "the table more": rows}[state]
    out = "".join(f"<p>{b}</p>" for b in bs) + TABLE_FORMS[form](rows + extra)
    assert passes(gold, out) is (state == "as printed"), (form, state, times, sizes)


LETTERS = [f"{a}{b}{c}" for a in "bdfg" for b in "aeiou" for c in "klmnprst"]
HTML_LOOKALIKES = [
    "<!-- <table> -->",
    "<p title='<table>'>a note</p>",
    "<p>a &lt;table&gt; tag</p>",
    "<p>Cost $5 and $6</p>",
    "<p>$5</p>",
]




@given(a_repeat_page(), st.integers(1, 4), REPEAT_LAYOUT)
def test_a_page_printed_m_times_may_be_written_m_times_not_m_plus_one(page, m, layout):
    """A passage printed m times on the page may be written m times, not m + 1."""
    words, bs = page
    assert passes(repeat_gold_of(words, m), REPEAT_LAYOUTS[layout](bs * m))
    assert not passes(repeat_gold_of(words, m), REPEAT_LAYOUTS[layout](bs * (m + 1))), (m, layout)




MATH = ("$", "\\(", "\\[")
BROKEN_END = re.compile(r"[^\W\d_][-\u2010-\u2015\u2212]\s*$")




@given(
    st.integers(16, 24),
    st.integers(1, 15),
    st.sampled_from(["<sup>1</sup>", "<sup>*</sup>", "<sup>†</sup>", " [2]"]),
)
def test_a_footnote_mark_inside_a_repeated_passage_does_not_hide_the_repeat(n, at, mark):
    """A footnote mark inside one copy of a repeated passage does not hide the repeat."""
    words = [f"w{chr(97 + i)}x" for i in range(n)]
    plain = " ".join(words)
    marked = " ".join(words[:at]) + mark + " " + " ".join(words[at:])
    page = views.html(f"<p>{plain}</p><p>{marked}</p>")
    assert not no_excess.no_excess_repeats(no_excess.NoExcessRepeats(plain, 16), page)[0]


def _passages(n: int, text_chars: int) -> str:
    body = "<p>hello</p><p>" + "a " * (n + 15) + "</p>"
    fill, k = [], 0
    while len(body) + sum(len(w) + 1 for w in fill) < text_chars:
        fill.append(f"w{k:x}q")
        k += 1
    return body + "<p>" + " ".join(fill) + "</p>"


def _present_test(name: str, text: str = "hello"):
    spec = {
        "id": name,
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


def _absent_test(name: str, text: str = "zzzq wxyv quux plugh frobnicate"):
    spec = {
        "id": name,
        "test_type": "absent",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    return _tests.parse("p", {"tests": [spec]})[0]


@settings(max_examples=4, deadline=None)
@given(st.sampled_from([(19_999, 600), (20_000, 600), (30_000, 550), (16_000, 868)]))
def test_a_passage_written_many_times_is_read_as_any_other(case):
    """An output that repeats a 16-word passage many times is not a degenerate output."""
    chars, n = case
    page = _passages(n, chars)
    assert degenerate.check(page) is None, case
    assert compare.score({"html": page}, [_present_test("a")])[0].result == "pass", case
    assert compare.score({"html": page}, [_absent_test("b")])[0].result == "pass", case


_PROSE = (
    "the committee met on monday to review the budget and the plans for the new library downtown "
    "members asked about the timeline for the roof repairs and the cost of the parking garage"
)


def _invented(gold: str, out: str) -> bool:
    """Whether `no_invented_text` (defaults) fails `out` against the page `gold`."""
    got, _why = ni.no_invented_text(ni.NoInventedText(gold, (), 40, 10, 10), views.html(f"<p>{out}</p>"))
    return got is False


@given(st.integers(10, len(_PROSE) - 10), st.sampled_from("qxz"))
def test_one_changed_letter_in_a_faithful_copy_keeps_it_a_pass(at, ch):
    """A faithful copy passes, and changing one letter of it keeps the pass: the change uncovers only the
    cells no clean run of `min_span` holds, far fewer than `run`. [cell runs]"""
    assume(_PROSE[at].isalpha() and _PROSE[at] != ch)
    assert not _invented(_PROSE, _PROSE)
    assert not _invented(_PROSE, _PROSE[:at] + ch + _PROSE[at + 1 :])


@given(st.integers(2, 4))
def test_a_changed_letter_in_every_few_cells_over_a_long_stretch_fails(gap):
    """Changing one letter in every `gap` (< min_span) letters over the whole copy leaves no clean run of
    `min_span`, so the copy fails; the same changes `min_span` or more apart pass. [cell runs]"""

    def change_every(step: int) -> str:
        out, seen = [], 0
        for c in _PROSE:
            if c.isalpha():
                seen += 1
                if seen % step == 0:
                    c = "q" if c != "q" else "x"
            out.append(c)
        return "".join(out)

    assert _invented(_PROSE, change_every(gap))
    assert not _invented(_PROSE, change_every(25))
