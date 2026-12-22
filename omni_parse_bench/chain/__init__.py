"""The normalizer chain Id < Text < Cased < Words and its one edit-distance search.

Public facade re-exporting the chain vocabulary (`core`), token readings (`readings`), cell alignment
(`align`), and window search (`windows`).
"""

from ..reading.reader import BREAK, CONTENT, MARK, QTY, SPACE, SYM, WORD, WRAP, Token
from .align import cells, claim_cost, claim_cost_exceeds, fold_text, word_letters
from .align import join_sites
from .cell_build.sites import site_readings
from .cell_build.roles import is_code_text, norm_read, roles_differ
from .cell_build.spacing import seams
from .cell_build.cell import EXACT, Cell
from .core import (
    CASED,
    CHAIN_RULES,
    ID,
    INF,
    POINTS,
    RANK,
    WORDS,
    Window,
    read_gold,
    RULES,
)
from .readings import (
    is_struck_or_blank,
    page_cache,
    page_reading,
    page_run,
    spanning,
    spanning_active,
    tokens_of_gold,
    tokens_of_gold_base,
    any_struck,
    is_struck,
    shown,
    struck_sites,
    as_written,
    tokens_of_output,
    view,
)
from .expr import forms_meet, script_forms, whole_expression
from .cost import GOLD, PAGE, free_for
from .windows import before, blame, equal, match, windows

__all__ = [
    "site_readings",
    "BREAK",
    "CASED",
    "CHAIN_RULES",
    "CONTENT",
    "EXACT",
    "ID",
    "INF",
    "MARK",
    "POINTS",
    "QTY",
    "RANK",
    "SPACE",
    "SYM",
    "WORD",
    "WORDS",
    "WRAP",
    "Cell",
    "Token",
    "Window",
    "before",
    "blame",
    "cells",
    "fold_text",
    "claim_cost",
    "claim_cost_exceeds",
    "equal",
    "is_code_text",
    "is_struck_or_blank",
    "is_struck",
    "join_sites",
    "match",
    "norm_read",
    "page_cache",
    "page_reading",
    "page_run",
    "read_gold",
    "RULES",
    "roles_differ",
    "seams",
    "spanning",
    "spanning_active",
    "tokens_of_gold",
    "tokens_of_gold_base",
    "any_struck",
    "shown",
    "struck_sites",
    "as_written",
    "script_forms",
    "tokens_of_output",
    "view",
    "forms_meet",
    "free_for",
    "GOLD",
    "PAGE",
    "whole_expression",
    "windows",
    "word_letters",
]
