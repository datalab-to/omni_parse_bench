"""The one Id -> Text fold (`FOLD`) and its character-normalization operations."""

import contextvars
import functools
import re
from collections.abc import Callable
from typing import NamedTuple

from omni_parse_bench.reading import caps, classes, joiners, leaders, ucd
from omni_parse_bench.reading.classes import (
    is_category,
    is_script_form,
    ARABIC_ALEF_MAKSURA,
    ARABIC_KAF,
    ARABIC_YEH,
    ARABIC_YEH_FARSI,
    BOX_FILLS,
    BULLETS,
    AROUND_CIRCLES,
    BREAK,
    CHECKBOX_KEY,
    OPERATOR_BOXES,
    CHECKED_KEY,
    CHILLU_MAP,
    CJK_PUNCT_MAP,
    ENCLOSED_FORMS_RE,
    ENCLOSING_CIRCLE,
    FROM_RAISED_DIGITS,
    NFKC_KEEP_RE,
    TEX_QUOTE,
    THREE_DOTS,
    CROSS_GLYPHS,
    EARTH_SIGNS,
    ELLIPSIS,
    ENCLOSED_LETTERS,
    FRACTION_SLASH_CHAR,
    HANGUL_ARAEA,
    HANGUL_FILLER_RE,
    KORONIS,
    LATIN_LIGATURES_HI,
    LATIN_LIGATURES_LO,
    PLAIN_DOTS,
    POST_NFKC_MAP,
    PRE_NFKC_MAP,
    PRIME_GLYPHS,
    PSILI,
    SINGLE_QUOTES,
    SPACE_MARK_NFKC,
    SPACING_ACCENT_COMBINING,
    SUN_SIGNS,
    SYMBOL_ALIASES_MAP,
    TICK_GLYPHS,
    TO_RAISED_DIGITS,
    UNCHECKED_KEY,
    WINGDINGS_MAP,
    YEH_KAF,
    ZWJ,
    ZWNJ,
        own_math_cell,
    )

# Full-width CJK compatibility punctuation that folds to its ASCII counterpart (`，．：；！？（）％＝`).
CJK_PUNCT: dict[int, str] = str.maketrans(CJK_PUNCT_MAP)

_ENCLOSED_LETTERS = frozenset(ENCLOSED_LETTERS)  # (these keep their own form)

# fmt: off
_FILLERS = HANGUL_FILLER_RE
_INVISIBLE = classes.DRAWS_NOTHING  # (public: classes.py is the one home of the set)
# fmt: on


def invisible(s: str) -> str:
    """`s` without its invisible characters: the Cf formatting characters, private use, variation selectors,
    overlays and the tatweel, and the joiners ZWNJ and ZWJ where they draw nothing (`joiners.drop_inert`)."""
    return _INVISIBLE.sub(_drop_unless_tag_sequence, _FILLERS.sub("", joiners.drop_inert(s)))


def _drop_unless_tag_sequence(m: re.Match) -> str:
    """The tag characters of an emoji tag sequence change the flag drawn, so they stay; any other match draws
    nothing."""
    return m[0] if m[0][:1] == classes.WAVING_BLACK_FLAG else ""


_CHILLU = CHILLU_MAP
_LEGACY_CHILLU = classes.LEGACY_CHILLU_RE


_YEH_KAF = YEH_KAF


def arabic_joining(s: str) -> str:
    """`s` with the Persian yeh and keheh written as the Arabic yeh and kaf at the start and in the middle of
    a word, and the Persian yeh as the alef maksura at its end and alone, where the glyphs agree; no other
    letter changes (law `arabic_joining`)."""
    if not any(c in _YEH_KAF for c in s):
        return s
    out = list(s)
    for i, c in enumerate(s):
        if c not in _YEH_KAF:
            continue
        after = next((s[k] for k in range(i + 1, len(s)) if classes.joining_type(s[k]) != "T"), "")
        if after != "" and classes.joining_type(after) == "D":
            out[i] = ARABIC_YEH if c == ARABIC_YEH_FARSI else ARABIC_KAF  # at the start and in the middle
        elif c == ARABIC_YEH_FARSI:
            out[i] = ARABIC_ALEF_MAKSURA  # at the end and alone: the dotless yeh
    return "".join(out)


def sara_am(s: str) -> str:
    """The Thai and Lao sara am is one letter however encoded: its split spelling reads as the whole (law row
    `thai-sara-am-encodings-agree`; the whole is in `classes.SARA_AM_WHOLE`, so NFKC leaves it)."""
    return _SARA_AM_RE.sub(lambda m: classes.SARA_AM_SPLIT[m[0]], s)


_SARA_AM_RE = classes.SARA_AM_RE


def chillu(s: str) -> str:
    """Legacy chillu sequences -> the atomic chillu letters, before the joiners are dropped."""
    if ZWNJ in s or ZWJ in s:
        s = _LEGACY_CHILLU.sub(lambda m: _CHILLU[m[1]], s)
    return s


# Law `checkbox_state`: boxes fold to ☒/☐; bare ticks (✓ ✔ ✅) and crosses (✗ ✘ ✕ ✖ ☓ ❌) stay exact
# (`classes.CHECKBOX_KEY`); `√` is the root sign, never a tick.
_BRACKET_CHECKED = classes.BRACKET_CHECKED_RE
_BRACKET_UNCHECKED = classes.BRACKET_UNCHECKED_RE
_CODE_BEFORE = classes.CODE_BEFORE_RE
_WINGDINGS = str.maketrans(WINGDINGS_MAP)
_LEADER_RUN = classes.LEADER_RUN_RE
_LEADER_UNDERSCORES = classes.LEADER_UNDERSCORES_RE
_LEADER_EQUALS = classes.LEADER_EQUALS_RE
_STAR_LINE = classes.STAR_LINE_RE


def _leader_run_sp(m: re.Match, *, token_before: bool = False) -> str:
    """`token_before`: the stretch follows a token (it does not begin a line), so a dot that opens it is glued
    to that token."""
    run, s = m[0], m.string
    # fmt: off
    glued = (
        m.start() == 0 and token_before
        or m.start() > 0 and not ucd.isspace(s[m.start() - 1]) and s[m.start() - 1] != BREAK
    )
    # fmt: on
    if run[0] == "." and len(run) > 1 and ucd.isspace(run[1]) and glued:
        # law `leader_after_period`: a full stop glued to the word before, then a blank, is the text's own;
        # a leader run only starts after it (`Alpha. ......` is `Alpha.` and a leader, as `Alpha 7. ... 5`)
        tail = run[1:].lstrip()
        sub = _leader_run_sp_at(tail)
        return f". {sub}" if sub != tail else run
    return _leader_run_sp_at(run)


def _leader_run_sp_at(run: str) -> str:
    """`run`, a leader candidate: canonical 4-glyph leader of its own
    symbol (length free, distinct symbols do not fold together, mixed runs are not leaders)."""
    if leaders.is_leader(run):
        sym = leaders.symbol(run)
        assert sym is not None
        return (sym * leaders.MIN_WEIGHT) + (" " if ucd.isspace(run[-1:]) else "")
    return run


def _underscore_run_sp(m: re.Match) -> str:
    """A run of 3+ underscores (a spaced run `_ _ _ _` closes up): from four on it is a leader of its own
    symbol, as a run of dots or dashes is; shorter it is ordinary text."""
    run = m[0].rstrip()
    tail = " " * (m.end() > m.start() + len(run))
    compact = "".join(run.split())
    return ("_" * leaders.MIN_WEIGHT if leaders.is_leader(compact) else compact) + tail


def leaders_sp(s: str, *, at_start: bool = True) -> str:
    """`_LEADERS` read by the rule above. A stretch that does not begin a line
    (`at_start`
    False: what follows a number the scan took) has no fill run of asterisks at its edge: `2.61***` keeps
    them."""
    s = _LEADER_RUN.sub(lambda m: _leader_run_sp(m, token_before=not at_start), s)
    s = _LEADER_UNDERSCORES.sub(_underscore_run_sp, s)
    s = _LEADER_EQUALS.sub(" ", s)
    # a run of three or more asterisks sharing a line with text is content; only a line of nothing
    # but such runs is a thematic break
    return _STAR_LINE.sub(" ", s) if at_start else s


_DASH = classes.DASH_RE
_SQUOTE = classes.SQUOTE_RE
_DQUOTE = classes.DQUOTE_RE
_TEX_QUOTE = TEX_QUOTE  # a run of three single quotes reads its first two as the double quote
_SPACING_ACCENT = classes.SPACING_ACCENT_RE
_COMBINING = SPACING_ACCENT_COMBINING
_SPACE = classes.UNICODE_SPACE_RE
_ARROWS = classes.ARROW_PATTERNS
_WHITESPACE = classes.WHITESPACE_RE


def cjk_punct(s: str) -> str:
    """`…` as `...` and the full-width compatibility marks as ASCII."""
    return s.replace(ELLIPSIS, THREE_DOTS).translate(CJK_PUNCT)


_MIDDLE_DOT = classes.CJK_MIDDLE_DOT_RE


DISTINCT_CURRENT: contextvars.ContextVar[frozenset[str]] = contextvars.ContextVar(
    "opb_distinct", default=frozenset()
)


def fold_numerals_mapped(s: str, forms: bool = False) -> tuple[str, list[int], list[int]]:
    """With `forms`, each parenthesized or full-stop numeral (`⑴`, `⒏`) folded as NFKC folds it (`(1)`,
    `8.`), with its source index and pad (-1 before digits, 0 on digits, 1 after digits) per character."""
    out: list[str] = []
    src: list[int] = []
    pad: list[int] = []
    for i, c in enumerate(s):
        if forms and ENCLOSED_FORMS_RE.fullmatch(c):
            n = ucd.normalize("NFKC", c)
            out.append(n)
            src.extend([i] * len(n))
            seen = False
            for ch in n:
                seen = seen or ucd.isdigit(ch)
                pad.append(0 if ucd.isdigit(ch) else 1 if seen else -1)
            continue
        out.append(c)
        src.append(i)
        pad.append(0)
    return "".join(out), src, pad


def has_numeral(s: str, forms: bool = False) -> bool:
    return bool(forms and ENCLOSED_FORMS_RE.search(s))


def enclosed(c: str) -> bool:
    """The enclosed alphanumerics NFKC leaves alone (`classes.is_enclosed_form`): the `<circle>` forms and the
    negative and dingbat circled numerals (`①` is not `1`). A parenthesized or full-stop numeral, a
    parenthesized ideograph or Hangul and a telegraph sign are their decomposition (`⑴` is `(1)`)."""
    return classes.is_enclosed_form(c)


def is_enclosed_numeral(ch: str) -> bool:
    """Whether `ch` is an atomic enclosed numeral glyph (`①`, `②`, ...): in `enclosed` and Unicode
    category `No` (other number). Single home shared by `chain/cell_build/words.py` and `chain/cost.py`."""
    return len(ch) == 1 and enclosed(ch) and is_category(ch, "No")


def _capital_ligatures(s: str) -> str:
    """A Latin ligature (ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ) inside a word of capitals is its letters in capitals (`OﬃCE` is
    `OFFICE`,
    not `OffiCE`): a ligature has no case of its own, so it takes the case of the word it is set in."""

    def word(m):
        w = m.group(0)
        rest = [c for c in w if ucd.isalpha(c) and not LATIN_LIGATURES_LO <= c <= LATIN_LIGATURES_HI]
        if rest and all(ucd.isupper(c) for c in rest):
            return "".join(
                ucd.upper(ucd.normalize("NFKC", c)) if LATIN_LIGATURES_LO <= c <= LATIN_LIGATURES_HI else c
                for c in w
            )
        return w

    return classes.WORD_RUN_RE.sub(word, s)




def nfkc(s: str, *, keep_forms: bool = False) -> str:
    """NFKC, keeping enclosed alphanumerics (`enclosed`), spacing characters whose NFKC form is
    `space + combining mark(s)` (`SPACE_MARK_NFKC`, derived from `unicodedata`, which includes `PSILI`
    and `‗`), the Thai and Lao sara am (`classes.SARA_AM_WHOLE`), and active `args.distinct`."""
    if keep_forms and any(is_script_form(c) for c in s):
        # the Cased fold keeps raised and lowered letters and digits; only the Words fold folds them
        return "".join(c if is_script_form(c) else nfkc(c) for c in s)
    s = s.replace(KORONIS, PSILI)  # one glyph, two code points: the elision mark of Ancient Greek
    if any(LATIN_LIGATURES_LO <= c <= LATIN_LIGATURES_HI for c in s):
        s = _capital_ligatures(s)
    distinct = DISTINCT_CURRENT.get()
    has_distinct = bool(distinct) and any(c in distinct for c in s)
    if not NFKC_KEEP_RE.search(s) and not has_distinct:
        return ucd.normalize("NFKC", s)
    out: list[str] = []
    run: list[str] = []
    for c in s:
        if (
            enclosed(c)
            or own_math_cell(c)
            or c in SPACE_MARK_NFKC
            or c in classes.SARA_AM_WHOLE
            or (distinct and c in distinct)
        ):
            out.append(ucd.normalize("NFKC", "".join(run)))
            run = []
            out.append(c)
        else:
            run.append(c)
    out.append(ucd.normalize("NFKC", "".join(run)))
    return "".join(out)


def _digit_at(s: str, i: int, step: int) -> bool:
    """Whether the first character from `i` going `step`, skipping invisible format characters (which
    `fold` strips later), is a digit once NFKC has folded it (², ₂, ②, ０)."""
    while 0 <= i < len(s):
        if not is_category(s[i], "Cf"):
            return ucd.isdecimal(ucd.normalize("NFKC", s[i]))
        i += step
    return False


def _fold_middle_dot(m: re.Match) -> str:
    s = m.string
    if m[0] != HANGUL_ARAEA and _digit_at(s, m.start() - 1, -1) and _digit_at(s, m.end(), 1):
        return m[0]
    # (the Hangul letter araea is no letter of a word beside digits: NFKC would make it a jamo)
    return PLAIN_DOTS[1]


_PRE_NFKC = str.maketrans(PRE_NFKC_MAP)
_POST_NFKC = str.maketrans(POST_NFKC_MAP)
_SYMBOL_ALIASES = str.maketrans(
    {
        **dict.fromkeys(SUN_SIGNS[1:], SUN_SIGNS[0]),
        **dict.fromkeys(EARTH_SIGNS[1:], EARTH_SIGNS[0]),
        **SYMBOL_ALIASES_MAP,
    }
)


# every box or mark glyph as its one key (classes.CHECKBOX_KEY)
BOX_KEYS = str.maketrans({k: v for k, v in CHECKBOX_KEY.items() if k not in OPERATOR_BOXES})
_ANY_BOX = classes.ANY_BOX_RE
_LINE_BULLET = classes.LINE_BULLET_RE


def bullet_box(line: str) -> re.Match | None:
    """The ■ ◼ ● that opens `line` as a bullet, or None: it has text after it, spaced or glued, and the line
    holds no other box (a form line, `■ Yes ☐ No`). A glyph alone on its line is a box."""
    m = _LINE_BULLET.match(line)
    return m if m and not _ANY_BOX.search(line, m.end()) else None


def _bullet_boxes(s: str, line_start: bool) -> str:
    """`s` with each ■ ◼ ● that opens a line and has text after it, spaced or glued (`■Measurement`), written
    as •: a bullet, not a box, unless the line holds another box (a form line, `■ Yes ☐ No`). A glyph alone on
    its line stays a box."""
    if not any(c in s for c in BOX_FILLS):
        return s
    parts = classes.LINE_BREAK_SPLIT_RE.split(s)
    for k in range(0, len(parts), caps.SPLIT_STEP):
        if k == 0 and not line_start:
            continue
        line = parts[k]
        m = bullet_box(line)
        if m:
            parts[k] = line[: m.start(1)] + BULLETS[0] + line[m.end(1) :]
    return "".join(parts)


def _bracket_box(m: re.Match, box: str) -> str:
    """A bracket box: code (`a[x]`, `m[i][j]`, `a = []`) when a word character, a closing bracket or an
    operator comes before it. A bracketed bare mark (`[✔]`, `[✗]`) is that mark, brackets dropped."""
    if _CODE_BEFORE.search(m.string[max(0, m.start() - caps.CODE_BEFORE_LOOKBACK) : m.start()]):
        return m[0]
    inner = m[0].strip(f"[] {BREAK}")
    return CHECKBOX_KEY[inner] if len(inner) == 1 and inner in TICK_GLYPHS + CROSS_GLYPHS else box


_CIRCLED_BOX = classes.CIRCLED_BOX_RE
_CIRCLED_LABEL = classes.CIRCLED_LABEL_RE
_AROUND_LABEL = classes.AROUND_LABEL_RE


def _circled(s: str) -> str:
    """`s` with each option a circle is drawn around read as checked."""
    s = _CIRCLED_BOX.sub(CHECKED_KEY, s)
    s = _CIRCLED_LABEL.sub(lambda m: f"{m[1]} {CHECKED_KEY}", s)
    return _AROUND_LABEL.sub(lambda m: f"{CHECKED_KEY} {m[2]}", s)


def circled(s: str) -> str:
    """`s` with each option a circle is drawn around read as checked."""
    if ENCLOSING_CIRCLE not in s and not any(c in s for c in AROUND_CIRCLES):
        return s
    return _circled(s)




_CODE_LOOKBACK = 8


def width(s: str) -> str:
    """Fold fullwidth and styled ASCII characters to plain ASCII using `classes.WIDTH_FOLD`."""
    return s.translate(classes.WIDTH_FOLD)


def bracket_box_at(u: str, i: int) -> tuple[int, str] | None:
    """If `u[i:]` opens a bracket checkbox (`[x]`, `[ ]`, `[checked]`, `[unchecked]`) not preceded by
    code, return `(end, folded_key)`; otherwise `None`."""
    if i > 0 and _CODE_BEFORE.search(u[max(0, i - _CODE_LOOKBACK) : i]):
        return None
    if m := _BRACKET_CHECKED.match(u, i):
        return m.end(), _bracket_box(m, CHECKED_KEY)
    if m := _BRACKET_UNCHECKED.match(u, i):
        return m.end(), _bracket_box(m, UNCHECKED_KEY)
    return None


def boxes(s: str, *, line_start: bool = True) -> str:
    """`s` with every checked box, a glyph or a bracket, as ☒ and every unchecked one as ☐; a bare tick glyph
    (✓ ✔ ✅) is ✓ and a bare cross glyph (✗ ✘ ✕ ✖ ☓ ❌) is ✗, no box. A ■ ◼ ● that opens a line as a bullet is
    a bullet (`line_start`: whether `s` starts a line)."""
    if ENCLOSING_CIRCLE in s or any(c in s for c in AROUND_CIRCLES):
        s = _circled(s)
    s = _bullet_boxes(s, line_start)
    s = _BRACKET_UNCHECKED.sub(lambda m: _bracket_box(m, UNCHECKED_KEY), s)
    s = _BRACKET_CHECKED.sub(lambda m: _bracket_box(m, CHECKED_KEY), s)
    return s.translate(BOX_KEYS)


def _primes(s: str) -> str:
    """The folds that must run before NFKC, which would split ″ and a spacing accent, turn ㆍ into a
    jamo and ･ into ・, and leave ∗ alone: ″ as ", ∗ as *, CJK middle dots
    as "·"."""
    s = s.replace(PRIME_GLYPHS[1], '"').translate(_PRE_NFKC)
    s = _MIDDLE_DOT.sub(_fold_middle_dot, s)
    return _SPACING_ACCENT.sub(lambda m: _COMBINING[m[1]], s.replace(SINGLE_QUOTES[5], "'"))


# U+2044 FRACTION SLASH is the `/` of a fraction: the one definition the text fold and the math reader share
FRACTION_SLASH = str.maketrans({FRACTION_SLASH_CHAR: "/"})
# the colon-equals sign is its two signs in the text too, as the math reader draws it (`≔` is `:=`)
COLON_EQUALS_FOLD = str.maketrans({classes.COLON_EQUALS: ":=", classes.EQUALS_COLON: "=:"})


def _typography_forms(s: str, *, preserve_dashes: bool = False) -> str:
    """Dash, quote, space, fraction-slash and arrow families (after `primes`, `nfkc`, `invisible` have
    run)."""
    s = classes.fold_math_delimiters(s.translate(FRACTION_SLASH).translate(COLON_EQUALS_FOLD))
    if not preserve_dashes:
        s = _DASH.sub("-", s)
    s = s.translate(_POST_NFKC)
    s = _SQUOTE.sub("'", s).replace(_TEX_QUOTE, '"')
    s = _DQUOTE.sub('"', s)
    s = _SPACE.sub(" ", s)
    for pattern, arrow in _ARROWS:
        s = pattern.sub(arrow, s)
    return s


ID_TEXT = "Id->Text"


class FoldOp(NamedTuple):
    step: str
    name: str
    fn: Callable[[str], str]
    preserving: bool  # True when every output has the length of its input (one character for one character)
    case: str  # the case id of the operation: what it is for, in a word


FOLD: tuple[FoldOp, ...] = (
    FoldOp(
        ID_TEXT,
        "nfc",
        lambda s: ucd.normalize("NFC", s),
        False,
        "a letter written as base and accent is one letter",
    ),
    FoldOp(ID_TEXT, "primes", _primes, False, "what NFKC would split or leave alone"),
    FoldOp(ID_TEXT, "nfkc", nfkc, False, "compatibility forms"),
    FoldOp(
        ID_TEXT,
        "wingdings",
        lambda s: s.translate(_WINGDINGS),
        True,
        "Wingdings check boxes (private use) are boxes",
    ),
    FoldOp(ID_TEXT, "sara_am", sara_am, False, "a sara am is one letter however encoded"),
    FoldOp(ID_TEXT, "chillu", chillu, False, "a chillu is one letter however encoded"),
    FoldOp(
        ID_TEXT,
        "arabic_joining",
        arabic_joining,
        True,
        "Arabic and Persian yeh and kaf that draw one glyph are one letter",
    ),
    FoldOp(ID_TEXT, "invisible", invisible, False, "invisible, private-use and bidi-control characters"),
    FoldOp(ID_TEXT, "boxes", boxes, False, "checkbox glyphs and bracket boxes"),
    FoldOp(ID_TEXT, "leaders", leaders_sp, False, "runs of dots, dashes or underscores"),
    FoldOp(ID_TEXT, "typography", _typography_forms, False, "dash, quote, space and arrow families"),
    FoldOp(ID_TEXT, "ellipsis_cjk", cjk_punct, False, "the ellipsis and CJK full-width punctuation"),
    FoldOp(ID_TEXT, "aliases", lambda s: s.translate(_SYMBOL_ALIASES), True, "look-alike symbols"),
    FoldOp(ID_TEXT, "whitespace", lambda s: _WHITESPACE.sub(" ", s), False, "runs of white space"),
    FoldOp(ID_TEXT, "nfkc_again", nfkc, False, "the composed map stops at a fixed point"),
)


def check() -> None:
    """The loader's rule: a length-changing operation only in the Id -> Text step."""
    bad = [op.name for op in FOLD if not op.preserving and op.step != ID_TEXT]
    if bad:
        raise ValueError(f"length-changing fold operations outside Id -> Text: {bad}")


check()


# each operation of `FOLD` with the context it reads: the start of a line (`leaders`, `boxes`), or whether
# width forms are kept (`nfkc`); None for one that reads its text alone
_FOLD_KINDS = tuple(
    (op, "nfkc" if op.name.startswith("nfkc") else (op.name if op.name in ("leaders", "boxes") else None))
    for op in FOLD
)


@functools.cache
def _fold_steps(leaders_at: bool, bullets_at: bool, keep_forms: bool) -> tuple[Callable[[str], str], ...]:
    """The operations of `FOLD` in order, each bound to the context it reads (one tuple for each of the
    eight contexts: the operations themselves never change)."""
    bound = {
        "leaders": {"at_start": leaders_at},
        "nfkc": {"keep_forms": keep_forms},
        "boxes": {"line_start": bullets_at},
    }
    return tuple(functools.partial(op.fn, **bound[kind]) if kind else op.fn for op, kind in _FOLD_KINDS)


def fold_gap(
    s: str,
    *,
    line_start: bool = False,
    leader_start: bool | None = None,
    bullet_start: bool | None = None,
    keep_forms: bool = False,
    distinct: frozenset[str] | None = None,
) -> str:
    """The Text reading of a stretch of text: every operation of `FOLD` once, in order. A bullet glyph is
    folded only at the start of a line (`line_start`)."""
    ctx_tok = DISTINCT_CURRENT.set(distinct) if distinct is not None else None
    steps = _fold_steps(
        line_start if leader_start is None else leader_start,
        line_start if bullet_start is None else bullet_start,
        keep_forms,
    )
    try:
        for step in steps:
            s = step(s)
        return s
    finally:
        if ctx_tok is not None:
            DISTINCT_CURRENT.reset(ctx_tok)














def fold_case(s: str) -> str:
    """Case-fold a string (enclosed letters and active `args.distinct` stay exact)."""
    distinct = DISTINCT_CURRENT.get()
    if not any(c in _ENCLOSED_LETTERS for c in s) and not (distinct and any(c in distinct for c in s)):
        return ucd.casefold(s)
    return "".join(c if c in _ENCLOSED_LETTERS or c in distinct else ucd.casefold(c) for c in s)


def to_raised_digits(s: str) -> str:
    """Translate ASCII digits in `s` to Unicode superscript digits."""
    return s.translate(TO_RAISED_DIGITS)


def from_raised_digits(s: str) -> str:
    """Translate Unicode superscript digits in `s` to ASCII digits."""
    return s.translate(FROM_RAISED_DIGITS)


class Marked(NamedTuple):
    """An output's folded text built directly from reader tokens and their `Token.marks`."""

    text: str
    marks: tuple[frozenset[str], ...]
    char_tok: tuple[int, ...]  # index into the source token list for each character of `text`


def fold_text(s: str) -> str:
    """The one fold (`fold_gap`), case-folded and trimmed."""
    return fold_case(fold_gap(s, line_start=False, bullet_start=False)).strip()


def fold_chars(s: str) -> str:
    """The one fold (`reading/fold.py:fold_gap`), case-folded, with no whitespace."""
    return "".join(fold_case(fold_gap(s, line_start=False, bullet_start=False)).split())


def tokens_to_marked(tokens) -> Marked:
    """Build a `Marked` character stream directly from reader `tokens` and their per-character format marks
    (`Token.format_marks` where set, else `Token.marks`) using the one fold (`reading/fold.py`)."""
    chars: list[str] = []
    out_marks: list[frozenset[str]] = []
    char_tok: list[int] = []
    for i, t in enumerate(tokens):
        if t.cls == "Math" and not t.text:
            continue
        s = t.canon if t.cls == "Math" else t.text
        tm = t.format_marks or t.marks
        if len(tm) != len(s):
            # a token whose marks do not line up with its characters (a `Qty` folded from raw text of another
            # length): every character gets the marks all of them share, so the streams stay one length
            shared = frozenset.intersection(*tm) if tm else frozenset()
            tm = (shared,) * len(s)
        if not s.isascii() and ucd.normalize("NFC", s) != s:
            for m in ucd.cluster_spans(s):
                a, b = m.span()
                cl = ucd.normalize("NFC", s[a:b])
                if all(ucd.isspace(ch) for ch in cl):
                    continue
                mk = tm[a]
                f = fold_chars(cl)
                if f:
                    chars.append(f)
                    out_marks.extend([mk] * len(f))
                    char_tok.extend([i] * len(f))
            continue
        for ch, mk in zip(s, tm, strict=True):
            if ucd.isspace(ch):
                continue
            f = fold_chars(ch)
            if f:
                chars.append(f)
                out_marks.extend([mk] * len(f))
                char_tok.extend([i] * len(f))
    flat = "".join(chars)
    return Marked(flat, tuple(out_marks), tuple(char_tok))




