"""The gold lint: rules about how a gold states its claims, each citing the law it enforces.

A rule reads the tests (and the suite of their page) and returns a `Hit` for each test that breaks it. It
reads no output and changes no score: a gold that breaks a rule is a gold to rewrite. `lint(pages, tests)`
runs every rule; `check` raises when any hits. A test a rule must not touch (a claim a person rated real) is
listed under its rule in the gold root's `lint_exempt.json` (`{rule: {test id: source}}`), which `exemptions`
reads: the list is part of the gold, with the source of each entry.
"""

import collections
import re
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple


from omni_parse_bench import chain, data, vocab
from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import classes, ucd
from omni_parse_bench.reading.reader import BULLET, QTY, WORD
from omni_parse_bench.reading.classes import (
    DIGIT_SUB_TAG_RE,
    FORBIDDEN_CLAIM_CHARS_RE,
    IGNORABLE_LINT_RE,
    LATEX_CONTROL_WORD_RE,
    LATEX_DIAGRAM_RE,
    OPEN_NUMBER_LIST_RE,
    STRAY_MARKER_RE,
    STRAY_MARKER_SET,
)
from omni_parse_bench.scorers.unit_tests import layout, ops, schema
from omni_parse_bench.scorers.unit_tests import tests as _tests

EXEMPT_FILE = "lint_exempt.json"


class Hit(NamedTuple):
    rule: str
    test_id: str
    why: str


def _page_texts(v: Any) -> Iterable[str]:
    """Only the page text of a test's args: the `text` fields (a `kind` or `marks` value is a label, not
    printed text)."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "text" and isinstance(x, str):
                yield x
            elif k != "place":
                yield from _page_texts(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _page_texts(x)


def _strings(v: Any) -> Iterable[str]:
    """The text of a test's args (a `place` is numbers)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            if k != "place":
                yield from _strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)


_MIN_HEADINGS = 2
_SNIPPET_CONTEXT = 10
_IOU_THRESHOLD = 0.5


def r_ignorable(t: _tests.Test, suite: str) -> list[Hit]:
    """`ignorable`: a text claim holds no character that the fold deletes (reader.md `text_fold`: invisible
    characters, the tatweel); the claim is written without it."""
    for s in _strings(t.args):
        if m := IGNORABLE_LINT_RE.search(s):
            return [Hit("ignorable", t.id, f"U+{ord(m[0]):04X} in {s[:40]!r}")]
    return []


def r_forbidden(t: _tests.Test, suite: str) -> list[Hit]:
    """`forbidden-char`: a claim holds no control character, bidi control, private-use glyph or U+FFFD
    (building-tests.md: a claim is what the page prints). A layout_kind's text only labels a place."""
    if t.test_type == "layout_kind":
        return []
    for s in _strings(t.args):
        if m := FORBIDDEN_CLAIM_CHARS_RE.search(s):
            return [Hit("forbidden-char", t.id, f"U+{ord(m[0]):04X} in {s[:40]!r}")]
    return []


def r_repeat_zero(t: _tests.Test, suite: str) -> list[Hit]:
    """`repeat-zero`: one claim, one form (present-absent.md): an absence is an `absent` test, not a repeat
    of count 0."""
    if t.test_type == "repeat" and t.params.expected_count == 0:
        return [Hit("repeat-zero", t.id, "a repeat of count 0 is an absence: write an absent test")]
    return []


def r_heading_count(t: _tests.Test, suite: str) -> list[Hit]:
    """`heading-count`: heading_levels orders two or more headings (heading_levels.md)."""
    if t.test_type == "heading_levels" and len(t.args.get("headings", ())) < _MIN_HEADINGS:
        return [Hit("heading-count", t.id, "heading_levels with fewer than two headings")]
    return []


def r_order_containment(t: _tests.Test, suite: str) -> list[Hit]:
    """`order-containment`: the two spans of an order test are not one inside the other (order.md: such a
    test passes on unrelated copies). Whole words: `cancer` in `cancers` is another word."""
    if t.test_type != "order":
        return []
    a_raw, b_raw = t.args["before"]["text"], t.args["after"]["text"]
    if ops.claim_inside(a_raw, b_raw) or ops.claim_inside(b_raw, a_raw):
        return [Hit("order-containment", t.id, "before and after: one is inside the other")]
    return []


def r_latex_exact(t: _tests.Test, suite: str) -> list[Hit]:
    """`latex-exact`: a text claim of a present, order or repeat test with `max_diffs` 0 holds no
    `$...\\cmd...$` span: LaTeX is a math claim, not text (present-latex.md)."""
    if t.test_type not in ("present", "order", "repeat"):
        return []
    roles = [t.args["before"], t.args["after"]] if t.test_type == "order" else list(t.args.values())
    for v in roles:
        if (
            isinstance(v, dict)
            and v.get("max_diffs") == 0
            and isinstance(v.get("text"), str)
            and any(LATEX_CONTROL_WORD_RE.search(sp.body) for sp in mathspans.find(v["text"]))
        ):
            return [Hit("latex-exact", t.id, f"LaTeX in an exact text claim: {v['text'][:40]!r}")]
    return []


def r_latex_diagram(t: _tests.Test, suite: str) -> list[Hit]:
    """`latex-diagram`: no LaTeX claim is made over a commutative diagram (`tikzcd`, `xymatrix`, `CD`); a node
    label may be claimed as text (laws.md, no equation claim over a diagram)."""
    if t.test_type not in ("present", "order", "repeat"):
        return []
    roles = [t.args["before"], t.args["after"]] if t.test_type == "order" else list(t.args.values())
    for v in roles:
        if isinstance(v, dict) and isinstance(v.get("latex"), str) and LATEX_DIAGRAM_RE.search(v["latex"]):
            return [Hit("latex-diagram", t.id, f"an equation claim over a diagram: {v['latex'][:40]!r}")]
    return []


# Suites whose source transcription carries boxes (empty until a gold build confirms).
SOURCE_BOX_SUITES: frozenset[str] = frozenset()


def r_layout_source(t: _tests.Test, suite: str) -> list[Hit]:
    """`layout-source`: a layout_kind test with derivation `source_transcription` is only in a suite whose
    source
    provides boxes (`SOURCE_BOX_SUITES`)."""
    if (
        t.test_type == "layout_kind"
        and t.derivation == "source_transcription"
        and suite not in SOURCE_BOX_SUITES
    ):
        return [
            Hit(
                "layout-source",
                t.id,
                f"source_transcription layout_kind in {suite}, whose source has no boxes",
            )
        ]
    return []


def r_unclosed_list(t: _tests.Test, suite: str) -> list[Hit]:
    """`unclosed-list`: a text claim does not end in a parenthesis opened on a list of numbers and not closed
    (`(7, 8`); a math claim (a backslash) is not read."""
    if t.test_type in ("layout_kind", "no_excess_repeats"):
        return []
    for s in _strings(t.args):
        if "\\" not in s and (m := OPEN_NUMBER_LIST_RE.search(s)):
            snippet = s[max(0, m.start() - _SNIPPET_CONTEXT) : m.end() + _SNIPPET_CONTEXT]
            return [Hit("unclosed-list", t.id, repr(snippet))]
    return []


def r_digit_sub(t: _tests.Test, suite: str) -> list[Hit]:
    """`digit-sub`: a text claim holds no `digit<sub>digit` (markup of the source, not the page's text)."""
    for s in _strings(t.args):
        if m := DIGIT_SUB_TAG_RE.search(s):
            snippet = s[max(0, m.start() - _SNIPPET_CONTEXT) : m.end() + _SNIPPET_CONTEXT]
            return [Hit("digit-sub", t.id, repr(snippet))]
    return []


# a context that opens with a number and a dot (`19. `, `1780.`, `[45]. `): at a block start the reader may
# read it as a list enumerator, an optional site, so the context cannot hold the span
LEADING_NUMBER_RE = re.compile(r"\s*(\[\d+\]|\d+)\.(\s|$)")


def r_format_enumerator(t: _tests.Test, suite: str) -> list[Hit]:
    """`format-enumerator`: a format `before` context does not open with a number and a dot (`19. `, `1780.`,
    `[45]. `), and a span with no `before` does not open with what the reader reads as a list enumerator
    (`19. `, `3) `): at the start of a block the enumerator is an optional site, so it holds nothing. Drop the
    number, or the context when nothing else is left."""
    if t.test_type != "format":
        return []
    before = (t.args.get("before") or {}).get("text") or ""
    if before:
        if LEADING_NUMBER_RE.match(before):
            return [Hit("format-enumerator", t.id, repr(before[:40]))]
        return []
    span = (t.args.get("span") or {}).get("text") or ""
    toks = ops.tokens_of_gold(span) if span else []
    if toks and toks[0].cls == BULLET:
        return [Hit("format-enumerator", t.id, repr(span[:40]))]
    return []


Rule = Callable[[_tests.Test, str], list[Hit]]
# A list item's marker is not part of its text; only `present` and `order` are checked.
_STRAY_TYPES = frozenset({"present", "order"})


def _text_args(v: Any) -> Iterable[str]:
    """The `text` of a test's text args (not a `latex` or a number)."""
    if isinstance(v, dict):
        if isinstance(v.get("text"), str):
            yield v["text"]
        else:
            for x in v.values():
                yield from _text_args(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _text_args(x)


def r_stray_marker(t: _tests.Test, suite: str) -> list[Hit]:
    """`stray-marker`: a present or order text claim does not open or close with a list marker (a dash or
    bullet set off by a space). A verbatim gap, format context, or repeat count is excluded because it
    compares surrounding text that may print the marker."""
    if t.test_type not in _STRAY_TYPES:
        return []
    out = []
    for s in _text_args(t.args):
        if "\\" in s:
            continue
        trimmed = classes.trim_blanks(s)
        if STRAY_MARKER_RE.search(trimmed) and not (
            trimmed[0] in STRAY_MARKER_SET and trimmed[-1] in STRAY_MARKER_SET
        ):
            out.append(Hit("stray-marker", t.id, repr(s[:40])))
    return out


def _per_test_rules() -> tuple[Rule, ...]:
    return (
        r_ignorable, r_forbidden, r_repeat_zero, r_heading_count,
        r_order_containment, r_latex_exact, r_latex_diagram, r_unclosed_list,
        r_digit_sub, r_layout_source, r_format_enumerator,
    )


PER_TEST: tuple[Rule, ...] = _per_test_rules()
STRICT: tuple[Rule, ...] = (*PER_TEST, r_stray_marker)


def _duplicates(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`duplicate`: a page states a claim once: no two of its tests have the same type, args and settings."""
    seen: dict[tuple, str] = {}
    out = []
    for t in tests:
        key = (
            t.page_id,
            t.test_type,
            json.dumps(t.args, sort_keys=True, ensure_ascii=False, default=list),
            json.dumps(t.settings, sort_keys=True, default=list),
        )
        if key in seen:
            out.append(Hit("duplicate", t.id, f"same type, args and settings as {seen[key]}"))
        else:
            seen[key] = t.id
    return out


def _iou(a: Sequence[float], b: Sequence[float]) -> float:
    inter = layout.box_area(layout.box_intersection(a, b))
    union = layout.box_area(a) + layout.box_area(b) - inter
    return inter / union if union > 0 else 0.0


def _duplicate_layout(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`duplicate-layout`: a page labels a region once: no two layout_kind tests of one page have the same
    kind
    and a pair of boxes that overlap by more than half (intersection over union above 0.5)."""
    seen: dict[tuple[str, str], list[tuple[Sequence[float], str]]] = {}
    out = []
    for t in tests:
        if t.test_type != "layout_kind":
            continue
        boxes = [tuple(b) for b in t.params.content.place or ()]
        earlier = seen.setdefault((t.page_id, t.params.kind), [])
        twin = next((other for box in boxes for b, other in earlier if _iou(box, b) > _IOU_THRESHOLD), None)
        if twin:
            out.append(Hit("duplicate-layout", t.id, f"same kind and a box over half shared with {twin}"))
        earlier.extend((box, t.id) for box in boxes)
    return out


def _absent_contradiction(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-contradiction`: a page does not both claim and forbid a class: no layout_kind test claims a
    kind
    that a layout_absent test of the same page lists as absent. The hit names the layout_kind test."""
    absent: dict[str, dict[str, str]] = {}
    for t in tests:
        if t.test_type == "layout_absent":
            for k in t.params.kinds:
                absent.setdefault(t.page_id, {}).setdefault(k, t.id)
    return [
        Hit(
            "absent-contradiction",
            t.id,
            f"claims kind {t.params.kind!r}, which {absent[t.page_id][t.params.kind]} lists as absent",
        )
        for t in tests
        if t.test_type == "layout_kind" and t.params.kind in absent.get(t.page_id, ())
    ]


_WORD_KINDS = (WORD, QTY)
_LABEL_KINDS = (WORD, QTY, BULLET)  # a field label keeps its number: `19. City` is not `14. City`


def _words_text(text: str, keep: tuple[str, ...] = _WORD_KINDS) -> str:
    toks = ops.tokens_of_gold(text)
    by_tok: dict[int, list[str]] = collections.defaultdict(list)
    for c in chain.cells(toks, chain.WORDS, gold=True):
        if toks[c.tok].cls in keep and not classes.is_blank(c.sym):
            by_tok[c.tok].append(c.sym)
    return " ".join("".join(chars) for chars in by_tok.values())


def _claimed(t: _tests.Test) -> str:
    """The folded text a present or absent test is about (a number is its digits; a formula, none)."""
    c = t.params.content
    return _words_text(
        c.text if isinstance(c, schema.Text) else (c.number if isinstance(c, schema.Number) else "")
    )


def _absent_in_present(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-in-present`: a page does not require text it forbids: no absent test's text lies inside the
    text of a present test of the same page. The hit names the absent test."""
    present: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type == "present" and (c := _claimed(t)):
            present[t.page_id].append((c, t.id))
    out = []
    for t in tests:
        if t.test_type == "absent" and (a := _claimed(t)):
            if twin := next((i for c, i in present[t.page_id] if a in c), None):
                out.append(Hit("absent-in-present", t.id, f"its text lies inside {twin}'s"))
    return out


def _reach(adj: Mapping[str, set[str]], src: str) -> set[str]:
    seen: set[str] = set()
    todo = [src]
    while todo:
        for w in adj.get(todo.pop(), ()):
            if w not in seen:
                seen.add(w)
                todo.append(w)
    return seen


def _order_cycle(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`order-cycle`: a page does not require both orders: the order tests of a page, as a graph of before
    to after (the gold's own texts), have no cycle, and no test has the same text before and after. The hit
    names every
    order test on a cycle."""
    by_page: dict[str, list[_tests.Test]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type == "order":
            by_page[t.page_id].append(t)
    out = []
    for orders in by_page.values():
        edges = [(t.params.before, t.params.after, t.id) for t in orders]
        adj: dict[str, set[str]] = collections.defaultdict(set)
        for a, b, _ in edges:
            adj[a].add(b)

        back = {a: _reach(adj, a) for a in list(adj)}
        out += [
            Hit("order-cycle", i, "its after-text leads back to its before-text")
            for a, b, i in edges
            if a == b or a in back.get(b, ())
        ]
    return out


def _repeat_counts(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`repeat-counts`: one count for one text: no two repeat tests of a page give the same text two counts.
    The hit names the later test."""
    seen: dict[tuple[str, str], tuple[int, str]] = {}
    out = []
    for t in tests:
        if t.test_type != "repeat":
            continue
        c = t.params.content
        raw = c.text if isinstance(c, schema.Text) else (c.number if isinstance(c, schema.Number) else "")
        key = (t.page_id, classes.trim_blanks(raw))
        if key in seen and seen[key][0] != t.params.expected_count:
            out.append(Hit("repeat-counts", t.id, f"the count differs from {seen[key][1]}'s"))
        seen.setdefault(key, (t.params.expected_count, t.id))
    return out


def _format_both_ways(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`format-both-ways`: a span is not claimed with and without a style: no mark is in one format test's
    marks and another's absent list for the same span, before-text and after-text (nor in both lists of
    one)."""
    spans: dict[tuple[str, str, str, str], list[tuple[set[str], set[str], str]]] = collections.defaultdict(
        list
    )
    out = []
    for t in tests:
        if t.test_type != "format":
            continue
        p = t.params
        key = (t.page_id, _words_text(p.span), _words_text(p.before or ""), _words_text(p.after or ""))
        on, off = set(p.marks), set(p.absent)
        twin = next((i for m, a, i in spans[key] if on & a or off & m), None)
        if twin or on & off:
            out.append(Hit("format-both-ways", t.id, f"a mark is claimed both ways with {twin or 'itself'}"))
        spans[key].append((on, off, t.id))
    return out


def _layout_kind_overlap(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`layout-kind-overlap`: a region has one kind: no two layout_kind tests of one page with different kinds
    have boxes that overlap by more than half (intersection over union above 0.5). The hit names the later."""
    seen: dict[str, list[tuple[Sequence[float], str, str]]] = collections.defaultdict(list)
    out = []
    for t in tests:
        if t.test_type != "layout_kind":
            continue
        boxes = [tuple(b) for b in t.params.content.place or ()]
        twin = next(
            (
                i
                for box in boxes
                for b, k, i in seen[t.page_id]
                if k != t.params.kind and _iou(box, b) > _IOU_THRESHOLD
            ),
            None,
        )
        if twin:
            out.append(
                Hit("layout-kind-overlap", t.id, f"another kind, over half the box shared with {twin}")
            )
        seen[t.page_id].extend((box, t.params.kind, t.id) for box in boxes)
    return out


def _is_blank_field(t: _tests.Test) -> bool:
    return schema.variant(t.test_type, t.params).name == "blank_field"


def _blank_field_labels(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`blank-field-label`: a gold uses a label that is unique on the page (present-text.md, "A label printed
    twice"). The gold holds no page text, so the check is of the page's own blank_field tests: a label that is
    another test's, or that lies as whole words inside another test's label or stop (`Name` in `Last Name`),
    is a label the page probably prints twice. Numbered labels (`19. City` vs `14. City`) keep their leading
    enumerator and stay distinct. A longer stop the test itself lists holds a copy that is that stop's, not a
    second copy ("A copy inside a longer stop"), so it is no hit."""
    by_page: dict[str, list[_tests.Test]] = collections.defaultdict(list)
    for t in tests:
        if _is_blank_field(t):
            by_page[t.page_id].append(t)
    out = []
    for fields in by_page.values():
        labels = [
            _words_text((t.args.get("label") or t.args["content"])["text"], _LABEL_KINDS)
            for t in fields
        ]
        own = [
            {_words_text(x["text"], _LABEL_KINDS) for x in t.args.get("stops", ())}
            for t in fields
        ]
        for i, (t, label) in enumerate(zip(fields, labels, strict=True)):
            others = [x for j, x in enumerate(labels) if j != i]
            twin = label in others
            held = {x for j, st in enumerate(own) if j != i for x in st} | set(others)
            inside = next((x for x in sorted(held - own[i]) if x != label and f" {label} " in f" {x} "), None)
            if twin or inside:
                also = "another test's" if twin else repr(inside)
                out.append(Hit("blank-field-label", t.id, f"the label is also {also}"))
    return out


def _blank_field_own_stop(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`blank-field-own-stop`: a blank-field test is well formed only when its label is told from its own
    stop (laws.md, the blank-field proposition): on the page of the label, a blank and the stop, no window of
    the stop opens where the label does and runs past it (label `a`, stop `a a`: the page `a a a`). Read by
    the scorer's own reader and match, at the folded level the test uses and with no edits."""
    out = []
    for t in tests:
        if not _is_blank_field(t):
            continue
        text = (t.args.get("label") or t.args["content"])["text"]
        label = ops.tokens_of_gold(text)
        if not label:
            continue
        for x in t.args.get("stops", ()):
            page = ops.tokens_of_gold(f"{text} {x['text']}")
            own = ops.match(label, page, "folded", 0)
            if not own:
                continue
            for w in ops.match(ops.tokens_of_gold(x["text"]), page, "folded", 0):
                if (w.first, w.lo) == (own[0].first, own[0].lo) and (w.last, w.hi) > (own[0].last, own[0].hi):
                    out.append(Hit("blank-field-own-stop", t.id, f"the stop {x['text']!r} holds the label"))
                    break
    return out


def _blank_field_label_reach(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`blank-field-label-reach`: a blank-field test is well formed only when no reading of its label (with or
    without a skippable run) has a window that opens where the label does and reaches across the blank into
    its stop (laws.md, the blank-field proposition): label `a¹`, stop `¹ c`: on the page `a¹ ¹ c` the label
    reads as `a` and as `a¹`, and the window of `a¹` runs on into the stop. Read by the scorer's own reader
    and match, at the folded level the test uses and with no edits."""
    out = []
    for t in tests:
        if not _is_blank_field(t):
            continue
        text = (t.args.get("label") or t.args["content"])["text"]
        label = ops.tokens_of_gold(text)
        own = ops.match(label, label, "folded", 0)
        if not own:
            continue
        start = min((w.first, w.lo) for w in own)
        end = max((w.last, w.hi) for w in own)
        for x in t.args.get("stops", ()):
            page = ops.tokens_of_gold(f"{text} {x['text']}")
            windows = ops.match(label, page, "folded", 0)
            if any((w.first, w.lo) == start and (w.last, w.hi) > end for w in windows):
                what = f"a reading of the label runs into the stop {x['text']!r}"
                out.append(Hit("blank-field-label-reach", t.id, what))
                break
    return out


def _max_tables_scope(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`max-tables-scope`: no max_tables test on a page that has a figure (a figure_text test or a layout_kind
    figure) (`docs/scoring/max_tables.md`)."""
    figure = {
        t.page_id
        for t in tests
        if t.test_type == "figure_text" or (t.test_type == "layout_kind" and t.params.kind == "figure")
    }
    return [
        Hit("max-tables-scope", t.id, "max_tables on a page with a figure")
        for t in tests
        if t.test_type == "max_tables" and t.page_id in figure
    ]


def _max_tables_value(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`max-tables-positive`: a max_tables test allows at least one table (`max` >= 1): a page that must hold
    none is claimed by a layout_absent test of kind table, not by a count of 0."""
    return [
        Hit("max-tables-positive", t.id, f"max_tables is {t.params.max_tables}, below 1")
        for t in tests
        if t.test_type == "max_tables" and t.params.max_tables < 1
    ]


def _max_tables_vs_absent(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`max-tables-vs-absent`: a page does not both count its tables and forbid them: no max_tables test on a
    page
    whose layout_absent test lists `table`. The hit names the max_tables test."""
    absent = {t.page_id: t.id for t in tests if t.test_type == "layout_absent" and "table" in t.params.kinds}
    return [
        Hit(
            "max-tables-vs-absent",
            t.id,
            f"max_tables on a page where {absent[t.page_id]} lists table as absent",
        )
        for t in tests
        if t.test_type == "max_tables" and t.page_id in absent
    ]


_TRANSCRIPTION_TYPES = frozenset(
    {"present", "order", "repeat", "no_excess_repeats", "table_cell", "figure_text"}
)


_MAX_REF_COPIES = 1


def order_lint(tests: Iterable[_tests.Test], reference: str | None = None) -> list[tuple[str, str]]:
    """The `order` tests that may pass on unrelated copies, as (test id, why): `before` and `after` the same
    text or one inside the other, or either found more than once in `reference`, the transcription the test
    was written from, when one is given (`docs/scoring/order.md`)."""
    found: list[tuple[str, str]] = []
    for t in tests:
        if t.test_type != "order":
            continue
        a, b = (ops.arg_cells_text(t.args[r]) for r in ("before", "after"))
        a_raw, b_raw = t.args["before"]["text"], t.args["after"]["text"]
        if a == b:
            found.append((t.id, "before and after are the same text"))
        elif ops.claim_inside(a_raw, b_raw) or ops.claim_inside(b_raw, a_raw):
            found.append((t.id, "before and after: one is inside the other"))
        if reference is not None:
            ref = ops.tokens_of_gold(reference)
            for role in ("before", "after"):
                n = len(ops.match(ops.tokens_of_gold(t.args[role]["text"]), ref, "folded", 0))
                if n > _MAX_REF_COPIES:
                    found.append((t.id, f"{role} is found {n} times in the reference text"))
    return found


def _absent_floor(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-floor`: an absent text is long enough to name a reading: 2 words or 8 folded characters, or one
    symbol glyph (`ops.absent_floor_ok`, the loader's floor)."""
    return [
        Hit(
            "absent-floor",
            t.id,
            f"{t.params.content.text!r} is under {schema.ABSENT_MIN_WORDS} words and "
            f"{schema.ABSENT_MIN_CHARS} cells",
        )
        for t in tests
        if t.test_type == "absent" and not _tests.absent_floor_met(t.params.content.text)
    ]


def _absent_unique(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-unique`: an absent text is not on its page. The page's true text is its gold transcription (the
    text of its other tests, one line per string); an absent test the scorer finds in it (`absent_collisions`,
    the edit budget included) forbids what the page prints, so a model that reads the page right fails it."""
    lines: dict[str, list[str]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type in _TRANSCRIPTION_TYPES and not t.settings.get("absent"):
            lines[t.page_id].extend(s for s in _page_texts(t.args) if s.strip())
    return [
        Hit("absent-unique", t.id, "the scorer finds its text in the page's own gold transcription")
        for t in tests
        if t.test_type == "absent"
        and lines.get(t.page_id)
        and absent_collisions(["\n".join(lines[t.page_id])], t.params.content)
    ]


_ERA_TAG = classes.CENTURY_TAG
_NOT_LANG = frozenset(vocab.ROLES) | frozenset(vocab.YES_NO)
_KIND_ROLE = {
    "equation": "math",
    "page_furniture": "header_footer",
    "footnote": "footnote",
    "table": "table",
    "caption": "caption",
    "heading": "heading",
    "figure": "figure",
}

def _tag_coverage(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`tag-coverage`: structural tag completeness (tags never grade):
    (a) `tag-script` / `tag-language`: a test that prints letters carries a script and language tag;
    (b) `tag-role`: a `layout_kind` with a role tag (`_KIND_ROLE`) or a `table_cell` carries that tag;
    (c) `tag-single`: at most one era and one region per test."""
    def of(t: _tests.Test, rx: Any, lang: bool = False) -> list[str]:
        return [x for x in t.tags if rx.fullmatch(x) and not (lang and x in _NOT_LANG)]

    out = []
    for t in tests:
        if any(ucd.isalpha(c) for s in _page_texts(t.args) for c in s):
            if not of(t, classes.SCRIPT_TAG):
                out.append(Hit("tag-script", t.id, "prints letters but has no script tag"))
            if not of(t, classes.LANG_TAG, True):
                out.append(Hit("tag-language", t.id, "prints letters but has no language tag"))
        role = (
            _KIND_ROLE.get(t.params.kind)
            if t.test_type == "layout_kind"
            else "table"
            if t.test_type == "table_cell"
            else None
        )
        if role and role not in t.tags:
            label = t.params.kind if t.test_type == "layout_kind" else t.test_type
            out.append(Hit("tag-role", t.id, f"a {label} test without the {role} tag"))
        for rx, what in ((_ERA_TAG, "era"), (classes.REGION_TAG, "region")):
            if len(of(t, rx)) > 1:
                out.append(Hit("tag-single", t.id, f"more than one {what} tag: {of(t, rx)}"))
    return out


def exemptions(root: Path) -> dict[str, dict[str, str]]:
    """The gold's `lint_exempt.json` (`{rule: {test id: source}}`), or none."""
    f = Path(root) / EXEMPT_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def lint(
    pages: Sequence[data.Page],
    tests: Iterable[_tests.Test],
    exempt: Mapping[str, Mapping[str, str]] | None = None,
    strict: bool = False,
) -> list[Hit]:
    """Every hit of every rule over `tests` (the tests of `pages`) that its rule's exemptions do not list;
    with `strict`, the release's rules (`STRICT`), which refuse the older form of a test as well."""
    suite_of = {p.page_id: p.suite for p in pages}
    tests = list(tests)
    rules = STRICT if strict else PER_TEST
    hits = [h for t in tests for rule in rules for h in rule(t, suite_of[t.page_id])]
    hits += _duplicates(tests)
    hits += _duplicate_layout(tests)
    hits += _max_tables_scope(tests)
    hits += _max_tables_value(tests)
    hits += _max_tables_vs_absent(tests)
    hits += _blank_field_own_stop(tests)
    hits += _blank_field_label_reach(tests)
    if strict:
        hits += _absent_contradiction(tests)
        for rule in (
            _absent_floor,
            _absent_unique,
            _absent_in_present,
            _order_cycle,
            _repeat_counts,
            _format_both_ways,
            _layout_kind_overlap,
        ):
            hits += rule(tests)
        hits += _tag_coverage(tests)
        hits += _blank_field_labels(tests)
    return [h for h in hits if h.test_id not in (exempt or {}).get(h.rule, ())]


def counts(hits: Iterable[Hit]) -> dict[str, int]:
    return dict(sorted(collections.Counter(h.rule for h in hits).items()))


def check(
    pages: Sequence[data.Page],
    tests: Iterable[_tests.Test],
    exempt: Mapping[str, Mapping[str, str]] | None = None,
) -> None:
    """The release gate: raise when any rule has a hit, `legacy-form` included, naming the count per rule and
    a few tests."""
    hits = lint(pages, tests, exempt, strict=True)
    if hits:
        raise ValueError(f"gold lint: {counts(hits)}; e.g. {[tuple(h) for h in hits[:3]]}")


def absent_collisions(readings: Iterable[str], content: Any) -> list[int]:
    """Which readings of a page hold `content` as a present test with `{"absent": true}` finds it: the
    indexes of those in which `found` finds it, each reading a plain text of the page's visible text (a line
    per line or block) in one order and flow a system may write it. An absent test is authored only where
    this is empty for every reading the page admits (docs/scoring/present-absent.md, Building an absent
    test)."""
    point = "cased" if content.exact_case else "folded"
    gold = ops.tokens_of_gold(content.text)
    out = []
    for i, r in enumerate(readings):
        toks = ops.tokens_of_gold(r)
        matched = bool(ops.match(gold, toks, point, content.max_diffs))
        if matched:
            out.append(i)
    return out
