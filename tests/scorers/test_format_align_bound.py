"""The alignment of the two readers' letters in `format` is linear: an adversarial 5M-letter span is cheap."""

import itertools
import random
import re
import time

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import layout_format


def test_format_mark_on_large_page_is_linear_and_stays_fast():
    page = "<p>" + ("ab " * 50_000) + "<b>target</b> end</p>"
    t = layout_format.Format(
        before="ab ", span="target", after=" end", max_diffs=0, marks=("bold",), absent=()
    )
    t0 = time.perf_counter()
    passed, _ = layout_format.format_mark(t, views.html(page))
    assert passed
    assert time.perf_counter() - t0 < 10.0


def test_format_mark_skips_footnote_mark_digits_between_words():
    page = "<p>the <b>one</b><sup>2</sup> two</p>"
    t = layout_format.Format(before="the ", span="one", after=" two", max_diffs=0, marks=("bold",), absent=())
    passed, _ = layout_format.format_mark(t, views.html(page))
    assert passed


def test_find_with_mark_digits_matches_regex_and_is_linear():
    rng = random.Random(42)
    alph = "ab0123"
    for _ in range(20_000):
        want = "".join(rng.choice(alph) for _ in range(rng.randint(1, 6)))
        text = "".join(rng.choice(alph) for _ in range(rng.randint(1, 20)))
        pat = re.compile(r"\d*".join(re.escape(c) for c in want))
        ref = [(m.start(), m.end()) for m in itertools.islice(pat.finditer(text), 10)]
        assert layout_format._find_with_mark_digits(want, text, 10) == ref
    # Adversarial table-like digit run that caused exponential backtracking in `re`
    text = "0123456789" * 10_000
    t0 = time.perf_counter()
    assert layout_format._find_with_mark_digits("123456789012345x", text, 1000) == []
    assert layout_format._find_with_mark_digits("123456789012345", "1" * 100_000, 1000) == []
    assert time.perf_counter() - t0 < 0.2


def test_format_mark_on_numeric_table_page_is_bounded():
    """Real-page shape (PMC1974777.1 p3: ~4.5 KB table of numeric pairs + digit-heavy `before` context):
    must grade in well under 1 s (the old `\\d*`-joined regex backtracked exponentially for ~2,000 s)."""
    rows = "".join(f"<p>136/136 136/138 120/124 118/122 140/144 row{k}</p>" for k in range(90))
    page = f"<p><i>FCA441</i></p>{rows}"
    t = layout_format.Format(
        before=" 136/136 136/138 120/124 ",
        span="FCA441",
        after=" ATCGGTAGGTAGGTAGATATAG;",
        max_diffs=0,
        marks=("italic",),
        absent=(),
    )
    t0 = time.perf_counter()
    passed, _ = layout_format.format_mark(t, views.html(page))
    assert not passed
    assert time.perf_counter() - t0 < 1.0
