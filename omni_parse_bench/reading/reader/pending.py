"""What the parts of the reader's builder share: the pending token a line holds before it becomes a `Token`,
the tag sets that are not markup, and the alignment of deleted chunks."""



from operator import attrgetter

from .records import (
    BULLET_TAG,
    CODE_TEXT,
    FIGURE_BODY,
    FIGURE_REGION,
    TABLE_CAPTION,
    Token,
)
from .tags import (
    MATH_BREAK_TAG,
    MATH_FOLD_TAG,
    RUN_PIECE_TAG,
    MATH_SEG_TAG,
    SOFT_TAG,
)


class PendingToken:
    """Mutable token builder so `join_wraps`, `free_blank` and `wrap_ok` are decided before
    `Token` construction."""

    __slots__ = (
        "cls", "text", "canon", "block", "line", "start", "end", "markup", "cell", "script",
        "soft", "math", "parts", "marks", "format_marks", "opt_mark", "sign_after", "typo_dash",
        "fullwidth_sep",
        "inline_mark", "folded_dash", "comb_site", "colspan", "in_figure", "in_figure_region",
        "in_table_caption", "hex_literal", "tab", "mathblank", "boxblank",
        "free_blank", "wrap_ok", "left_operand", "pm_value_before", "group_only",
    )

    def __init__(
        self, cls, text, canon, block, line, start, end, markup, cell=None, script="",
        # (then a record's fields in `stacks.Record`'s order, so a record's tail passes by position)
        math=False, soft=False, marks=(), opt_mark=False, sign_after=False, typo_dash=False,
        inline_mark=False, folded_dash=False, comb_site=None, colspan=None, in_figure=False,
        in_figure_region=False, in_table_caption=False, hex_literal=False, tab=False, fullwidth_sep=False,
        wrap_ok=False, left_operand=False, pm_value_before=False, group_only=False, format_marks=(),
        parts=(), mathblank=False, boxblank=False, free_blank=False,
    ) -> None:
        self.cls, self.text, self.canon, self.block, self.line = cls, text, canon, block, line
        self.start, self.end, self.markup, self.cell, self.script = start, end, markup, cell, script
        self.soft, self.math, self.parts, self.marks = soft, math, parts, marks
        self.opt_mark, self.sign_after, self.typo_dash = opt_mark, sign_after, typo_dash
        self.fullwidth_sep, self.inline_mark, self.folded_dash = fullwidth_sep, inline_mark, folded_dash
        self.comb_site, self.colspan, self.in_figure = comb_site, colspan, in_figure
        self.in_figure_region, self.in_table_caption = in_figure_region, in_table_caption
        self.hex_literal, self.tab = hex_literal, tab
        self.mathblank, self.boxblank, self.free_blank = mathblank, boxblank, free_blank
        self.wrap_ok, self.left_operand, self.pm_value_before = wrap_ok, left_operand, pm_value_before
        self.group_only, self.format_marks = group_only, format_marks

    def to_token(self) -> Token:
        # (a token's fields are its pending token's, in the token's own order)
        return Token(*_TOKEN_FIELDS(self))


IMAGE_TAG = "image_token"


TAGS_NOT_MARKUP = frozenset(
    {
        BULLET_TAG,
        SOFT_TAG,
        MATH_SEG_TAG,
        MATH_FOLD_TAG,
        MATH_BREAK_TAG,
        RUN_PIECE_TAG,
        CODE_TEXT,
        IMAGE_TAG,
    }
)


REGION_TAGS = frozenset({FIGURE_BODY, FIGURE_REGION, TABLE_CAPTION})


def strip_annotations(
    markup: frozenset[str],
) -> tuple[frozenset[str], int | None, bool, bool, bool]:
    colspan = max(
        (int(t[7:]) for t in markup if isinstance(t, str) and t.startswith("colspan")),
        default=None,
    )
    in_figure = FIGURE_BODY in markup
    in_figure_region = FIGURE_REGION in markup
    in_table_caption = TABLE_CAPTION in markup
    clean = frozenset(
        t for t in markup - REGION_TAGS if not (isinstance(t, str) and t.startswith("colspan"))
    )
    return clean, colspan, in_figure, in_figure_region, in_table_caption


OWN_MEANING = frozenset(
    {"sup", "sub", MATH_SEG_TAG}
)  # markup that has a meaning of its own: no comb crosses it


def align_deleted_chunks(
    src_chunks: list[str] | tuple[str, ...], src_text: str, joined_text: str
) -> tuple[str, ...] | None:
    """Map each character of `joined_text` (a subsequence of `src_text`) to its raw slice from
    `src_chunks`, attaching adjacent deleted characters."""
    kept: list[int] = []
    x = 0
    for ch in joined_text:
        while x < len(src_text) and src_text[x] != ch:
            x += 1
        if x == len(src_text):
            return None
        kept.append(x)
        x += 1
    if not kept:
        return ()
    out: list[str] = []
    prev = 0
    for idx, k in enumerate(kept):
        end = len(src_text) if idx + 1 == len(kept) else k + 1
        out.append("".join(src_chunks[prev:end]))
        prev = end
    return tuple(out)


_TOKEN_FIELDS = attrgetter(*Token.__slots__)
