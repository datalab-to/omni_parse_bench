"""The repeat test family: a text or a number appears exactly `expected_count` times, counted on the chain as
`present` finds it."""

import re
from html import unescape
from typing import NamedTuple

from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests.text_claims import Number, Text, claim_rules

Mark = tuple[bool, str]


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


class Repeat(NamedTuple):
    content: Text | Number  # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int


def repeat(t: Repeat, v: views.Html) -> Mark:
    """Count non-overlapping places where present finds the same claim."""
    from omni_parse_bench import chain

    text = t.content.number if isinstance(t.content, Number) else t.content.text
    point = chain.CASED if isinstance(t.content, Text) and t.content.exact_case else chain.WORDS
    with chain.slash_bounds(text):
        gold, out = chain.tokens_of_gold(text), chain.tokens_of_output(v.html)
    rules = claim_rules(text, isinstance(t.content, Number))
    # the page is read as `present` reads it (as it is, and without its struck runs within the cap); a copy
    # written only in struck text is no place of the claim, unless the whole page is struck; nor is a copy
    # that opens on the number an `<ol>` item is printed with, unless the claim itself opens on that number
    # (law `ol_enumerators`: the enumerator is an optional token: it creates no copy, it removes none; a
    # claim that writes `1. Office` finds it, and `3. 3. X` holds one `3`, not a `33`)
    lead = next((g.text for g in gold if g.cls not in (reader.SPACE, reader.BREAK)), None)
    whole = all(chain.is_struck_or_blank(t) for t in out)
    windows = sorted(
        (
            w
            for w in chain.windows(gold, out, point, 0, rules=rules)
            if (whole or not all(chain.is_struck_or_blank(t) for t in out[w.first : w.last + 1]))
            and ("enumerator" not in out[w.first].markup or out[w.first].text == lead)
        ),
        key=lambda w: (w.first, w.last),
    )
    count, end = 0, -1
    placed: list[tuple[int, int]] = []  # where the counted places lie in the text of the page
    for window in windows:
        if window.first > end:
            count += 1
            end = window.last
            placed.append((out[window.first].start, out[window.last].end))
    # struck text is optional: the count is also read with the struck copies as written (a struck copy is a
    # copy) and, from the page without its struck text, there; a count that any reading gives is the page's
    # (law `either_reading`, as a positive claim passes on either)
    also: set[int] = set()
    if not whole:
        printed = _count(chain.windows(gold, out, point, 0, rules=rules), out, lead)
        also.add(printed)
    if isinstance(t.content, Text) and (prose := _text_groups_page(v.html)) is not None:
        # law `text_groups_are_prose`: the words of a text-mode group in a span that also holds math are
        # prose wherever they stand, so each is a place of the claim: counted once, so where the page's own
        # count already holds a place in that span (`\underline{\text{X}}`), the group adds only the places
        # it holds beyond them
        lines, owners, bodies = prose
        with chain.slash_bounds(text):
            out2 = chain.tokens_of_output(lines)
        end = -1
        held: dict[int, int] = {}  # the places in the text groups of each span, by the index of the span
        found2 = chain.windows(gold, out2, point, 0, rules=rules)
        for window in sorted(found2, key=lambda w: (w.first, w.last)):
            if window.first > end:
                end = window.last
                held[owners[out2[window.first].block]] = held.get(owners[out2[window.first].block], 0) + 1
        beyond = _beyond(held, bodies, placed, getattr(out, "text", ""))
        count += beyond
        also = {n + beyond for n in also}  # the text groups are places of each reading of the page
    if t.expected_count in also and count != t.expected_count:
        count = t.expected_count
    return _mark(count == t.expected_count, f"{text[:50]!r} appears {count}x, not {t.expected_count}x")


def _count(found, out, lead) -> int:
    """The non-overlapping places among the windows `found`, none opening on a list's printed number (unless
    it is the claim's own first token `lead`)."""
    count, end = 0, -1
    for window in sorted(found, key=lambda w: (w.first, w.last)):
        opens = out[window.first]
        if window.first > end and ("enumerator" not in opens.markup or opens.text == lead):
            count += 1
            end = window.last
    return count


def _text_groups_page(html: str) -> tuple[str, list[int], list[str]] | None:
    """The page's text-mode groups that stand in a span with math too, each on a line of its own (every other
    part of the page left out), the index of the span that holds each line, and each span's body; or None
    when it has none."""
    from omni_parse_bench import chain
    from omni_parse_bench.math import mathspans

    if "$" not in html:
        return None
    page = chain.page_cache()
    key = ("text_groups_page", html)
    if page is not None and key in page:
        return page[key]
    lines, owners, bodies = [], [], []
    for span in mathspans.find(html):
        if span.read and mathspans.has_math_beside_text(span.body):
            for group in mathspans.text_groups(span.body):
                lines.append(group)
                owners.append(len(bodies))
            bodies.append(span.body)
    res = ("".join(f"<p>{line}</p>" for line in lines), owners, bodies) if lines else None
    if page is not None:
        page[key] = res
    return res


def _find(body: str, text: str, at: int) -> tuple[int, int] | None:
    """Where the math `body` stands in the `text` of the page, from `at` on: as written, or by its last 14
    characters when the page's reading changed one of the others."""
    words = body.split()
    whole = re.compile(r"\s+".join(map(re.escape, words))).search(text, at)
    if whole:
        return whole.span()
    tail = re.compile(r"\s*".join(map(re.escape, "".join(words)[-14:]))).search(text, at)
    return (max(at, tail.end() - len(body)), tail.end()) if tail else None


def _beyond(held: dict[int, int], bodies: list[str], placed: list[tuple[int, int]], text: str) -> int:
    """The places the text groups of the spans hold beyond those the page's own count holds in the same spans
    (a place of the page that overlaps a span's source, found by its body in the text of the page, in
    order, covers that place of its text groups: law `text_groups_are_prose`, counted once)."""
    extra, at = 0, 0
    for k, body in enumerate(bodies):
        # the page's text keeps the body's white space as one blank or line, so it is found as written
        # between its edges; where the page's reading changed a character of it (`\\text{①}`), by its last
        # words, and the span is as long as the body before them
        body = unescape(body)
        found = _find(body, text, at) if text and body.strip() else None
        counted = 0
        if found:
            where, at = found
            counted = sum(1 for a, b in placed if a < at and where < b)
        extra += max(0, held.get(k, 0) - counted)
    return extra
