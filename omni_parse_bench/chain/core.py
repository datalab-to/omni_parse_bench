"""The chain's shared vocabulary: the points of the chain, the rule list and the rule state, the cell and
window records.

Everything the chain's modules (`chain`, `chain.cell_build`, `chain.cost`, `chain.search`) agree on and
nothing more: no search, no cell construction, no cost; and the reader's rule state and the cached reading of
a gold text. It imports only the reader's tokens and symbol classes. The sibling modules import one another
(`cell_build` and `search` use `cost`, `chain` uses all of them); what they share is here so that none has to
import a sibling just for a record, and the imports form no cycle.
"""

import functools
import re
from collections.abc import Sequence
from typing import NamedTuple

from ..reading import classes, reader
from ..reading.classes import CHECKED_BOXES_AND_MARKS
from ..reading.reader import BULLET, IMAGE, MARK, Token

ID, CASED, WORDS = "Id", "Cased", "Words"
POINTS = (ID, CASED, WORDS)
RANK = {p: i for i, p in enumerate(POINTS)}


# The chain's own rules, by name.
CHAIN_RULES = (
    "word_edges",
    "glue_edges",
    "space_one_sided",
    "cjk_latin_space",
    "osa",
    "qty_atomic",
    "digit_exact",
    "wrap_edge",
    "unit_after_number",
    "qty_space_free",
    "wrap_flat",
    "digit_runs",
    "final_sigma",
    "gold_glued_units",
    "marks_free",
    "mark_space",
    "bullet_free",
    "marks_compared",
    "sup_digits",
    "wrap_free",
    "break_free",
    "cell_windows",
    "row_windows",
    "quantity_spec",
    "space_charged",
    "space_charged_words",
    "window_edges",
    "number_in_qty",
    "currency_join",
    "sign_join",
)


INF = 1 << 30
RULES = frozenset(CHAIN_RULES)  # kept for cell_build/build.py until cfix2 removes it


PAIR_SPAN = 2
TRIPLE_SPAN = 3
QUAD_SPAN = 4
LAST_HOUR = 24  # (a clock time's hour runs 0 to 24, its minute 0 to 59)
LAST_MINUTE = 59


def comb_tag(t: Token) -> int | None:
    """Return the `comb_site` id on `t`, if any."""
    if t.comb_site is not None:
        return t.comb_site
    for m in t.markup:
        if m.startswith("comb:"):
            return int(m[5:])
    return None




class Window(NamedTuple):
    first: int  # the first content token it covers (index in the token list)
    last: int  # the last content token it covers
    cost: int
    lo: int  # cell offsets in the output's cells
    hi: int


_BLANK_RUN = re.compile(" {2,}")


@functools.lru_cache(maxsize=1024)
def _read_gold_keyed(text: str, distinct: frozenset[str]) -> tuple[Token, ...]:
    text = _BLANK_RUN.sub(" ", text)  # a run of ASCII spaces is one blank, as a page's is
    toks = reader.tokenize(text)
    return tuple(toks)


def read_gold(text: str, rules: frozenset[str] = frozenset()) -> tuple[Token, ...]:
    from ..reading import fold

    return _read_gold_keyed(text, fold.DISTINCT_CURRENT.get())


# What a bare-number claim reads of a page's numbers (rule `number_in_qty`, `claim_number_edges`): the level
# the search is given; the page's cells are the same whatever it is.
EDGE_START, EDGE_END, EDGE_LEAD = 1, 2, 4
EDGE_LEAD_CELL = 4  # a cell's own `num_edge` bit: in front of the last group of a trailing currency
_CHECKED = frozenset(CHECKED_BOXES_AND_MARKS)


def is_optional_site(tok: Token, index: int, optional: frozenset[int]) -> bool:
    """Whether the token at `index` is an optional site: a footnote mark, a struck run, a list enumerator, or
    a raised glyph in `optional`."""
    return (
        tok.cls == MARK
        or bool(tok.markup & classes.STRIKE_MARKUP)
        or tok.cls == BULLET
        or index in optional
    )


def tokens_empty(
    tokens: Sequence[Token],
    optional: frozenset[int] = frozenset(),
    base: int = 0,
    keep_struck: bool = False,
) -> bool:
    """Whether `tokens` hold no value (no letter, digit, or checked box), ignoring optional sites
    (footnote marks and struck text). `optional` holds the indices (from `base`) of tokens that are one."""
    for j, tok in enumerate(tokens):
        if is_optional_site(tok, base + j, optional) and not (
            keep_struck and bool(tok.markup & classes.STRIKE_MARKUP)
        ):
            continue
        if tok.cls == IMAGE or any(classes.is_alnum(ch) or ch in _CHECKED for ch in tok.text):
            return False
    return True


def cell_blank(tokens: Sequence[Token], keep_struck: bool = False) -> bool:
    """Whether a table cell is blank: it holds no value (`tokens_empty`; an image of any kind is one mark).
    `keep_struck`: read with a struck run kept, as a label is read (a row all in `<s>` still has its
    label)."""
    return tokens_empty(tokens, keep_struck=keep_struck)
