"""What a cell is made of for a filter that must not lose a match: the coarse key of a cell (a superset of
every cell it meets at cost 0) and the content cells it counts.

The text guards align cells with the chain's price (`cost.sub`); a filter over them looks for runs of equal
keys first. The key is coarser than the price, never finer: two cells that meet at cost 0 share it
(`tests/scorers/test_no_invented_alignment.py` holds it to that over a corpus of scripts and forms). Scorers
read no text, so the folding lives here."""

import functools
import unicodedata2

from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import content_cells
from omni_parse_bench.reading.classes import DOTLESS_I, MINUS_SIGNS, VOWEL_MARKS

from .cell_build.cell import Cell
from .search import BLANKS

_DOTLESS_I = DOTLESS_I


@functools.lru_cache(maxsize=4096)
def run_key_sym(sym: str) -> str:
    folded = ucd.lower(unicodedata2.normalize("NFKC", sym)).replace(_DOTLESS_I, "i").lstrip("^")
    if len(folded) == 1:
        if folded in VOWEL_MARKS:
            return ""
        return "-" if folded in MINUS_SIGNS else folded
    return "".join("-" if ch in MINUS_SIGNS else ch for ch in folded if ch not in VOWEL_MARKS)


_run_key_sym = run_key_sym


def run_key(cell: Cell) -> str:
    """The key of `cell`: its symbol folded as the chain folds one cell against another (compatibility forms,
    case, the vowel marks a page may leave out, the dotless i, the minus signs, an exponent's mark); every
    blank, break and wrap is one blank."""
    if cell.kind in BLANKS:
        return " "
    sym = cell.sym
    return run_key_sym(sym) if type(sym) is str else run_key_sym(str(sym))


@functools.lru_cache(maxsize=4096)
def counted_cells(sym: str) -> int:
    """The content cells a symbol counts toward a window: its own, or those of the letters and digits a
    raised or lowered glyph (`²`, `₁`) stands for."""
    return content_cells(sym) or content_cells(unicodedata2.normalize("NFKC", sym))
