"""The degenerate-output guard: an output past a work bound fails every test of its page.

A work bound is a size past which the one reader cannot read a page within its budget; a page over one is
DEGENERATE and fails every test, never a separate outcome and never a verdict of its own
(docs/scoring/laws.md, "Work bounds"). The bounds: raw text over `MAX_RAW` characters, read text (the output
without its tags) over `MAX_TEXT`, elements nested deeper than `MAX_DEPTH`, more than `MAX_ELEMENTS` elements
(table cells included), more than `MAX_UNCLOSED` formatting elements left unclosed, and braces `{ }` nested
deeper than `MAX_GROUPS`.

A page that writes a passage many times is not degenerate: `no_excess_repeats` judges it, and a present claim
of words it holds passes. The check is one linear scan of the raw text (no recursion, no reading of the page),
so it costs the same for any output, and it runs before any view of the page is built.
"""

import json
from typing import Any

from omni_parse_bench.reading import views
from omni_parse_bench.reading.caps import MAX_RAW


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
    return views.html(value).over_cap
