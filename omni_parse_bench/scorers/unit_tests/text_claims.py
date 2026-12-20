"""Text-claim test families: content found in the output (`present`, `absent`) and `order`."""

from typing import NamedTuple

from omni_parse_bench.page import Reading
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import (
    ABSENT_MAX_DIFFS_SHARE,
    Absent,
    Arg,
    Mark,
    Present,
    Text,
    mark,
)


def present(t: Present, v: Reading) -> Mark:
    """A text claim: its content is found in the output (`docs/scoring/present-text.md`)."""
    return ops.found(t.content, v)


def found(a: Arg, v: Reading) -> Mark:
    """Whether one piece of content is in the output, compared as its kind says, never by its test type: a
    `Text` within its `max_diffs` edits on the chain at Words; a `Number` as a text claim with no budget; and
    `Latex` by what it renders, or by its plain text when plain text writes it without loss
    (`ops.match_math`)."""
    return ops.found(a, v)


def absent_budget(text: str) -> int:
    """`k_a = ⌊¼·|fold(text)|⌋`, the length counted in cells (`ops.cell_keys`)."""
    toks = ops.tokens_of_gold(text)
    cells = ops.cell_keys(toks, gold=True)
    words = ops.cell_keys(toks, gold=True, word_level=True)
    spaces = max(0, len(toks) - len(words))
    return int((sum(len(c) for c in cells) + spaces) * ABSENT_MAX_DIFFS_SHARE)


def absent(t: Absent, v: Reading) -> Mark:
    """An absent test: the content, a reading the page does not print, is not in the visible output. The test
    fails exactly where the same test as `present` passes (`found`) on the same output, read as `present`
    reads it, wherever the output writes it (a duplicate, a table, markdown), within ⌊¼ of its folded length
    in cells⌋ edits. An image is a hard edge for both and its description is read by neither. See
    docs/scoring/present-absent.md."""
    # An absence excludes close copies as well as exact ones: up to the share of the folded text the loader
    # allows, whatever the claim's own `max_diffs`, read at Words (never with case kept).
    if not isinstance(t.content, Text):
        raise TypeError(f"absent requires Text content, not {type(t.content).__name__}")
    budget = absent_budget(t.content.text)
    ok, _ = found(t.content._replace(max_diffs=budget, exact_case=False), v)
    return mark(not ok, f"{t.content.text[:60]!r} found, a reading the page does not print")


class Order(NamedTuple):
    before: str
    after: str
    max_diffs: int  # the budget of `before`, and of `after` unless `after_diffs` is given
    after_diffs: int | None = None  # the budget of `after`, when it differs

    @property
    def budgets(self) -> tuple[int, int]:
        return self.max_diffs, self.max_diffs if self.after_diffs is None else self.after_diffs


def order(t: Order, v: Reading) -> Mark:
    """`before` and `after` are two claims on the chain at Words, each within the test's budget, and some
    copy of `before` ends before some copy of `after` begins (exists over copies). A pass that needs a copy
    other than the first of either is marked `[copy]`; a failure names the claim that is missing, or the rules
    whose removal alone would have found it, as `present` does."""
    out = v.tokens()
    gold = [ops.tokens_of_gold(x) for x in (t.before, t.after)]
    wins = [ops.match(g, out, "folded", d) for g, d in zip(gold, t.budgets, strict=True)]
    for name, w, g, x, d in zip(("before", "after"), wins, gold, (t.before, t.after), t.budgets, strict=True):
        if not w:
            code = ops.explain_words(g, out, d)
            return False, f"[{code}] {name!r} text {x[:40]!r} not found within {d} edits"
    anchor_texts = [[t.before] * len(wins[0]), [t.after] * len(wins[1])]
    if not ops.seq(wins, [None], every=False, anchor_texts=anchor_texts):
        return False, f"[order] {t.before[:34]!r} does not appear before {t.after[:34]!r}"
    first = (
        min(wins[0], key=lambda w: (w.first, w.lo)),
        min(wins[1], key=lambda w: (w.first, w.lo)),
    )
    if ops.seq([[first[0]], [first[1]]], [None]):
        return True, ""
    return True, "[copy] ordered by a copy other than the first"
