"""The degenerate-output guard (law `bounded_pages`): an output past a cap fails every test of its page.

A page's output is DEGENERATE when its raw text is over `MAX_RAW` characters, its read text (the output
without its tags) over `MAX_TEXT`, its elements nest deeper than `MAX_DEPTH`, or it holds more than
`MAX_ELEMENTS` elements (table cells included), it leaves more than `MAX_UNCLOSED` formatting elements
unclosed (the html parser costs the square of them:
18 s for 20,000), its braces `{ }` nest deeper than `MAX_GROUPS` (math nested
that deep is not read; reading such a page cost tens of seconds), or a run of `REPEAT_WORDS` consecutive
words occurs `MAX_PASSAGE` times or more in an output of at least `LOOP_TEXT` characters of text (a loop).
The first four caps sit above every page of the published runs (the
largest has 129K characters of text, depth 43, 46,903 elements and 503K raw characters) and below what
would make grading cost more than a page's budget. The check is one linear scan of the raw text (no
recursion, no reading of the page), so it costs the same for any output, and it runs before any view of
the page is built.
"""

import collections
import json
import re

from omni_parse_bench.reading import fold
from typing import Any


MAX_RAW = 1_000_000
MAX_TEXT = 200_000
MAX_DEPTH = 200
MAX_ELEMENTS = 50_000
# formatting elements (`b`, `i`, `a`, ...) a page leaves unclosed: html5lib is quadratic in them
MAX_UNCLOSED = 2000
MAX_GROUPS = 200  # brace nesting: real math nests a dozen deep; `equations.MAX_NESTING` (64) is not read
# A passage of REPEAT_WORDS words (the words of `no_excess_repeats`: letters, digits and marks, a Han, kana
# character a word of its own) written MAX_PASSAGE times in an output of LOOP_TEXT characters of text or more:
# a loop. Faithful outputs of that size write one at most 88 times; the map-label pages that write one 521 to
# 868 times hold under 17,000 characters. The loops that cost minutes write one thousands of times.
REPEAT_WORDS = 16
MAX_PASSAGE = 500
LOOP_TEXT = 20_000  # a loop is looked for in outputs of at least this many characters of text

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:-]*)(?:\s[^<>]*)?(/?)>")
_BRACE = re.compile(r"\\.|[{}]", re.S)  # an escaped character (`\{`) is no group
_FORMATTING = frozenset("a b big code em font i s small strong tt u".split())
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def check(value: Any) -> str | None:
    """Which cap `value` is over (`raw output over 1,000,000 characters`, ...), or None. A string is read as
    HTML; any other value is only measured as JSON text."""
    if not isinstance(value, str):
        try:
            size = len(json.dumps(value, ensure_ascii=False, default=str))
        except (TypeError, ValueError):
            return None
        return f"raw output over {MAX_RAW:,} characters" if size > MAX_RAW else None
    if len(value) > MAX_RAW:
        return f"raw output over {MAX_RAW:,} characters"
    depth = deepest = elements = 0
    unclosed: collections.Counter = collections.Counter()
    markup = sum(m.end() - m.start() for m in _COMMENT.finditer(value))  # a comment is no read text
    for m in _TAG.finditer(value):
        markup += m.end() - m.start()
        close, name, selfclose = m[1], fold.fold_case(m[2]), m[3]
        if not close:
            elements += 1
        if name in _FORMATTING and not selfclose:
            unclosed[name] += -1 if close else 1
        if close:
            depth = max(0, depth - 1)
        elif not selfclose and name not in _VOID:
            depth += 1
            deepest = max(deepest, depth)
    if len(value) - markup > MAX_TEXT:
        return f"text over {MAX_TEXT:,} characters"
    if deepest > MAX_DEPTH:
        return f"nesting deeper than {MAX_DEPTH} elements"
    if max(unclosed.values(), default=0) > MAX_UNCLOSED:
        return f"more than {MAX_UNCLOSED:,} formatting elements left unclosed"
    if "{" in value and _group_depth(value) > MAX_GROUPS:
        return f"braces nested deeper than {MAX_GROUPS} groups"
    if elements > MAX_ELEMENTS:
        return f"more than {MAX_ELEMENTS:,} elements"
    return _loop(value)


def _group_depth(value: str) -> int:
    """The deepest nesting of `{ }` in `value`: one linear scan, no reading of the page."""
    depth = deepest = 0
    for m in _BRACE.finditer(value):
        c = m[0]
        if c == "{":
            depth += 1
            if depth > deepest:
                deepest = depth
        elif c == "}":
            depth = max(0, depth - 1)
    return deepest


def _loop(value: str) -> str | None:
    """`a 16-word passage written N times` when the text `no_excess_repeats` reads (`_repeat_text`: the text
    view without figures, image text and math) holds `LOOP_TEXT` characters or more and some run of
    `REPEAT_WORDS` consecutive words of it (`no_excess.words`) occurs `MAX_PASSAGE` times or more, else None.
    One parse and one pass over the words (the earlier caps bound the page)."""
    from . import no_excess

    text = no_excess.repeat_text(value)
    if len(text) < LOOP_TEXT:
        return None
    words = no_excess.words(text)
    if len(words) < REPEAT_WORDS * 2:
        return None
    seen: collections.Counter = collections.Counter(
        tuple(words[i : i + REPEAT_WORDS]) for i in range(len(words) - REPEAT_WORDS + 1)
    )
    top = max(seen.values())
    if top >= MAX_PASSAGE:
        return f"a {REPEAT_WORDS}-word passage written {top:,} times"
    return None
