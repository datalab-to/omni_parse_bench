"""The verbatim test family: the region between two anchors holds exactly the test's content. The region's
structure (pairing anchors, the failure text, trimming) is `regions`; what a region leaves out and how it is
compared are here."""
from __future__ import annotations

import dataclasses
import itertools
import re
from typing import Any, NamedTuple

from omni_parse_bench.reading import normalize, reader, views
from omni_parse_bench.chain import policy
from omni_parse_bench.math import quantity
from omni_parse_bench.scorers.unit_tests import blank_fields, empty_page, quantifiers, regions

Mark = tuple[bool, str]


class Verbatim(NamedTuple):
    start: str | None       # the text the region follows, matched exactly; None: the page start
    end: str | None         # the text that ends it, matched exactly; None: the page end
    content: str | None     # everything the page prints between them; None: nothing
    max_diffs: int          # edits allowed over the whole content; 0 when there is none


# Note: where fold joins a hyphen a line broke after ("self-" then "aware"), a region writes this mark
# instead, so that the hyphen can be read either way: kept ("self-aware") or joined ("selfaware"), never as a
# space. A page's own NUL is read as U+FFFD, as an HTML parser reads it, and the loader refuses one in a
# verbatim test's text, so the mark is only ever a joined hyphen.
WRAP = "\x00"


# A hyphen after a letter in a folded anchor: the scorer finds the anchor across a line break
# ("Self-<br>aware"), but an output that joins the word ("Selfaware") or splits it ("Self aware") loses it,
# and the test would fail on the layout rather than on the region. The loader refuses it.
WRAPS = re.compile(r"[^\W\d_]-")


def verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The text between `start` and `end` is `content` as a whole, within `max_diffs` edits, for every copy
    of `start` on the page: a closed world, so anything written there that the page does not print fails.
    See docs/scoring/verbatim.md.

    The page is the text view without image descriptions, nothing for an element that holds nothing (as
    `page_near_empty`), folded as a region reads it (`region_fold`), in the html's order: a table is read
    cell by cell, row by row, and a region runs on across it. An anchor is a copy of its text at a word edge,
    under `region_fold` (`folded_anchors`). Each copy of `start` opens a region that runs to the first copy of
    `end` after it
    (or to the page end); without a `start`, one region opens at the page start."""
    return _chain_verbatim(t, v)


def _chain_verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The closed region on the chain (`chain.py`): anchors are copies of `start` and `end` at Words, at token
    edges, budget 0; each anchor of `start` pairs with the first copy of `end` after it, and is closed only if
    no other anchor comes between; the region between them equals `content` as a whole at Text, within
    `max_diffs` (a region runs across table cells). For all anchors: every one must be closed and right."""
    from omni_parse_bench import chain
    # K: a page's own NUL is read as U+FFFD, as the text path reads it
    out = chain.tokens_of_output(empty_page.NOTHING.sub("", v.html).replace(WRAP, "\ufffd"))
    free = policy.locator_rules(policy.CONTENT)  # no seam rule; a footnote mark in the region is content
    # anchors are LOCATED, not scored: a gold space deleted in one stays free; the content between
    # them is scored
    located = policy.locator_rules(policy.LOCATED)
    literal, folded = getattr(out, "literal", None), getattr(out, "folded", None)
    blanked = getattr(out, "folded_blanks", None)
    out = _cut_quantities_at_anchors(out, [a for a in (t.start, t.end) if a])
    if literal is not None:
        out = chain.with_literal(out, literal, folded, blanked)

    if t.start is None:
        opens = [(-1, -1)]
    elif not (anchors := _anchor_copies(out, located, t.start, t.end)):
        return False, f"start {t.start[:60]!r} not found whole, at a word edge"
    else:
        opens = [(a.first, a.last) for a in anchors]
    ends = None
    if t.end is not None:
        ends = _anchor_copies(out, located, t.end)
        if not ends:
            return False, f"end {t.end[:60]!r} not found whole, at a word edge"
    golds = [_uncompared(g) for g in _content_readings(t.content or "")]
    gold = golds[0]
    anchored = t.start is not None or t.end is not None
    reasons = []
    for k, c in enumerate(regions.pair(t.start, t.end, opens, ends, len(out))):
        if c.stop is None:
            reasons.append(regions.label(k, len(opens), c.why))
            continue
        region = regions.trim(_dots_blank(_uncompared(out[c.last + 1:c.stop]), anchored))
        # the page's other reading of its math: add-only
        lit = chain.literal_slice(out, c.last + 1, c.stop, gold)
        lit = None if lit is None else regions.trim(_dots_blank(_uncompared(lit), anchored))
        # and its math spans read as the text they render (`($p = 0.068$)` is `(p = 0.068)`): add-only
        rendered = [regions.trim(_dots_blank(_uncompared(r), anchored))
                    for r in chain.rendered_slices(out, c.last + 1, c.stop, gold)]
        if not any(chain.equal(g, region, chain.TEXT, t.max_diffs, rules=free) for g in golds) and not (
            lit is not None and any(chain.equal(g, lit, chain.TEXT, t.max_diffs, rules=free) for g in golds)
        ) and not any(
            chain.equal(g, r, chain.TEXT, t.max_diffs, rules=free) for r in rendered for g in golds
        ):
            have = re.sub(r"\s+", " ", "".join(x.text for x in region)).strip()
            want = re.sub(r"\s+", " ", "".join(x.text for x in gold)).strip()
            shown, wanted = _difference(have, want)
            why = f"{_where(t)} holds {shown} where the gold has {wanted} (max_diffs {t.max_diffs})"
            reasons.append(regions.label(k, len(opens), why))
    return regions.summary(reasons)


def _anchor_copies(out: list, located: Any, text: str, longer: str | None = None) -> list:
    """The copies of the anchor `text` in the output's tokens: windows at Words, token edges, budget 0, under
    the LOCATED rules; not those spaced across a wrapped word, nor (with `longer`) those inside a copy of the
    longer text."""
    from omni_parse_bench import chain
    gold_tokens = chain.tokens_of_gold(text)
    ws = _anchor_windows(gold_tokens, out, located, text)
    ws = [w for w in ws if not _spaced_across_wrap(gold_tokens, out[w.first : w.last + 1])]
    if longer is not None and len(longer) > len(text):
        outer = _anchor_windows(chain.tokens_of_gold(longer), out, located, longer)
        ws = [w for w in ws if not any(o.first <= w.first and w.last <= o.last for o in outer)]
    return quantifiers.select(ws)


def _anchor_windows(gold, out, located, text):
    """Reuse raw anchor windows only for an identical page reading and matching rules."""
    from omni_parse_bench import chain
    from omni_parse_bench.chain import equiv

    page = chain._PAGE_RUN.get()
    if page is None:
        return chain.windows(gold, out, chain.WORDS, 0, rules=located)

    def reading(name):
        value = getattr(out, name, None)
        return None if value is None else (tuple(value), getattr(value, "text", ""),
                                           getattr(value, "in_cell", False))

    key = ("verbatim_anchor_windows", tuple(out), getattr(out, "text", ""), getattr(out, "in_cell", False),
           *(reading(name) for name in ("literal", "folded", "folded_blanks", "bare")), text,
           frozenset(located), chain.reader_rules(), equiv.key(), chain._SPANNING.get())
    if key not in page:
        page[key] = tuple(chain.windows(gold, out, chain.WORDS, 0, rules=located))
    return page[key]


_LINE_END_HYPHEN = re.compile(r"([^\W\d_])([-\u2010\u2011])[ \t]*\n[ \t]*")


_MAX_WRAP_CHOICES = 8     # past this many line-end hyphens, a content reads all kept or all joined


def _content_readings(content: str) -> list[list]:
    """The tokens of the test's content, in each reading it admits. A line break the content holds after a
    hyphen that follows a letter (a text layer's line end) is a wrapped word, as on a page: the hyphen is free
    to be kept or dropped (docs/scoring/verbatim.md, Comparison), each one on its own, so a content with two
    of them reads four ways. The first reading keeps every hyphen. Past `_MAX_WRAP_CHOICES` of them it reads
    all kept or all joined."""
    from omni_parse_bench import chain
    found = list(_LINE_END_HYPHEN.finditer(content))
    if not found:
        return [chain.tokens_of_gold(content)]
    if len(found) > _MAX_WRAP_CHOICES:
        return [chain.tokens_of_gold(_LINE_END_HYPHEN.sub(repl, content)) for repl in (r"\1\2", r"\1")]
    readings = []
    for choice in itertools.product((False, True), repeat=len(found)):
        parts, at = [], 0
        for m, joined in zip(found, choice, strict=True):
            parts += [content[at:m.start()], m[1] if joined else m[1] + m[2]]
            at = m.end()
        readings.append(chain.tokens_of_gold("".join(parts) + content[at:]))
    return readings


def _cut_quantities_at_anchors(out: list, anchors: list[str]) -> list:
    """ an anchor may cut between a number and its unit (`nm)` after `795 nm`). A quantity
    with a unit is cut into its number, the blank and the unit word where an anchor starts with the unit's
    letters or ends with the number's digits; the content between then reads the number alone."""
    from omni_parse_bench import chain
    if not any(x.cls == chain.QTY for x in out):
        return out
    folded = [chain.tokens_of_gold(a) for a in anchors]
    texts = ["".join(x.text for x in f) for f in folded]
    res: list = []
    for tok in out:
        if tok.cls != chain.QTY:
            res.append(tok)
            continue
        head, blank, unit = quantity.split_unit(tok.canon)
        if not unit or not tok.text.startswith(head) or len(tok.text) != len(head) + len(blank) + len(unit):
            res.append(tok)
            continue
        if not any(a.startswith(unit) or a.rstrip().endswith(head) for a in texts):
            res.append(tok)
            continue
        e = tok.start + len(head)
        res.append(dataclasses.replace(tok, cls=chain.QTY, text=head, canon=head, end=e))
        if blank:
            res.append(
                dataclasses.replace(
                    tok, cls=chain.SPACE, text=blank, canon=blank, start=e, end=e + len(blank),
                )
            )
        res.append(
            dataclasses.replace(
                tok, cls=chain.WORD, text=unit, canon=unit, start=e + len(blank), end=tok.end, script="",
            )
        )
    return res


def _where(t: Verbatim) -> str:
    return (f"between {t.start[:40]!r} and {t.end[:40]!r}" if t.start is not None and t.end is not None
            else f"after {t.start[:40]!r} to the page end" if t.start is not None
            else f"from the page start to {t.end[:40]!r}" if t.end is not None else "the page")


_BULLETS = frozenset("•‣◦▪▶∙●")


def _dots_blank(tokens: list, anchored: bool = True) -> list:
    """ (space_charged): a stretch whose whole content is dots or ellipses (`…`, `...`, `...`, any
    count) is blank: the blank-field rule, apart from the leader law."""
    from omni_parse_bench import chain
    # a region with no anchor is the whole page, and a page of only dots is no blank field
    if anchored and tokens and all(
            x.cls in (chain.SPACE, chain.BREAK)
            or (x.cls == chain.SYM and x.text in ".\u2026\u00b7") for x in tokens):
        return []
    return tokens


def _uncompared(tokens: list) -> list:
    """What the region relation leaves out of both the region and the content, as `verbatim` always has: a run
    of underscores that touches no word or number (a line printed to write on) and a bullet glyph before a
    space or opening a line (a list's mark). A parameter of the relation (`schema.py`, row `verbatim`),
    applied to the tokens of both sides. A footnote mark is not touched: it is a kept `Mark` at Text, never
    equal to a quantity."""
    from omni_parse_bench import chain
    keep: list = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        if tok.cls == chain.SYM and tok.text == "_":
            j, k = i, i
            while j > 0 and tokens[j - 1].cls == chain.SYM and tokens[j - 1].text == "_":
                j -= 1
            while k + 1 < n and tokens[k + 1].cls == chain.SYM and tokens[k + 1].text == "_":
                k += 1
            before = tokens[j - 1].cls if j > 0 else None
            after = tokens[k + 1].cls if k + 1 < n else None
            if before not in (chain.WORD, chain.QTY) and after not in (chain.WORD, chain.QTY):
                continue
        if tok.cls == chain.SYM and tok.text in _BULLETS and (
                i + 1 == n or tokens[i + 1].cls in (chain.SPACE, chain.BREAK)
                or not keep or keep[-1].cls == chain.BREAK):
            # a bullet opening a line is one spaced or glued (`•Measurement`, normalize `_bullet_boxes`)
            continue
        if tok.cls in (chain.SPACE, chain.BREAK) and keep and keep[-1].cls in (chain.SPACE, chain.BREAK):
            continue    # a dropped glyph leaves one space, as a run of white space is one
        keep.append(tok)
    return keep


def _spaced_across_wrap(gold: list, window: list) -> bool:
    """Whether an anchor reads a space where the page breaks a word at a line end: the halves of a wrapped
    word are one word (`selfaware`), so a gold with a space at the very place of the wrap (`self aware`) is no
    copy. The place is the count of letters before it, which a copy shares with the gold whatever spaces the
    gold deletes elsewhere; the same halves elsewhere in the text do not matter."""

    def letters(tokens: list) -> int:
        return sum(len(t.canon) for t in tokens if t.cls in (reader.WORD, reader.QTY))

    places = {letters(window[:x]) for x, t in enumerate(window) if t.cls == reader.WRAP}
    if not places:
        return False
    seen = 0
    for t in gold:
        if t.cls == reader.SPACE and seen in places:
            return True
        seen += letters([t])
    return False


def verbatim_anchor_copies(page_text: str, anchor: str) -> int:
    """How many copies of `anchor` the scorer finds in `page_text` (a page's full text, as a gold author holds
    it): a `verbatim` anchor must have exactly one. See docs/scoring/verbatim.md, Building a verbatim test."""
    return len(folded_anchors(anchor, region_fold(page_text)))


def region_fold(s: str) -> str:
    """`normalize.fold`, with two things kept that it would lose: `WRAP` where it joins a hyphen a line broke
    after, and a run of underscores that touches a letter or a digit on either side ("foo___bar", "token____",
    "____init"), which it would fold as a leader."""
    return normalize._cased(s, line_mark=WRAP, keep_word_underscores=True).lower()


def folded_anchors(text: str, page: str, inside: str | None = None) -> list[tuple[int, int]]:
    """The copies of `text` in the region-folded `page` at a word edge (not inside a longer word, not cut out
    of a longer number), as spans of `page`. They are found with every `WRAP` removed from both, so a hyphen
    a line broke after is joined as fold joins it: one equivalence, with no retry without spaces. A copy
    inside a copy of the longer text `inside` (the start `Table 3` inside the end `Table 3 (continued)`) is
    that text's, not a copy."""
    want = region_fold(text).replace(WRAP, "")
    kept = [k for k, c in enumerate(page) if c != WRAP]
    flat = page.replace(WRAP, "")
    spans = [(kept[i], kept[j - 1] + 1) for i, j in blank_fields.folded_copies(want, flat, False)]
    if inside and len(region_fold(inside).replace(WRAP, "")) > len(want):
        outer = folded_anchors(inside, page)
        spans = [(i, j) for i, j in spans if not any(a <= i and j <= b for a, b in outer)]
    return spans


def _difference(got: str, want: str, n: int = 60) -> tuple[str, str]:
    """The two texts as a failure shows them: whole when short, else from a little before where they first
    differ; "nothing" for an empty one."""
    i = next((k for k, (x, y) in enumerate(zip(got, want, strict=False)) if x != y), min(len(got), len(want)))
    a = max(0, i - 20) if max(len(got), len(want)) > n else 0
    def show(s: str) -> str:
        part = s[a:a + n]
        return "nothing" if not s else repr(("…" if a else "") + part + ("…" if a + n < len(s) else ""))
    return show(got), show(want)
