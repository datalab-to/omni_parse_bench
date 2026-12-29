"""Character fold and case laws (`laws.md`, `equiv.md`): character/case folds, deletion sharpness,
`args.equiv` classes, quote/arrow/dash/tilde/asterisk/full-width folds, and script invariances."""

import collections
import re
import string

import pytest
import unicodedata2 as unicodedata
from hypothesis import assume, example, given
from hypothesis import strategies as st
from support.shard import pool_shard
from support.verdicts import at, para
from support.witness import witness_check

from metamorphic.common import (
    CELL,
    ORDER,
    REPEAT,
    TEXT,
    answer_page,
    escaped,
    exact_case_tests,
    greek_lookalike_case_is_open,
    passes,
    text_strings,
    unit_case_is_exact,
)
from metamorphic.common import reads as _fs_reads
from metamorphic.common import ru_a as _ru_a
from metamorphic.common import ru_parse as _ru_parse
from metamorphic.test_cross_type_invariances import claim_verdicts
from omni_parse_bench import chain
from omni_parse_bench.chain import CASED, equiv
from omni_parse_bench.chain import fold_text as fold
from omni_parse_bench.reading import fold as fold_mod
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    runners,
    schema,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as _tests

# --- test_fold_and_case


LINE_END_HYPHEN = re.compile(r"[^\W\d_]-\s")  # a letter, a hyphen, a space: what fold may join
LINE_END_HYPHEN_ANY = re.compile(r"[^\W\d_][-\u2010\u2011]\s")  # the same, with the Unicode hyphens
# a string that ends on a letter and a hyphen or a dash (U+2010 to U+2015): the next block continues
# it, kept before a
# capital and joined before a lowercase letter (chain.md, "a dash at a line end (kept, written as
# `-`, joined by the
# second fold)"); a minus sign U+2212 and `--` are no such dash
STRING_END_HYPHEN = re.compile(r"[^\W\d_][-\u2010-\u2015]\s*$")
ALPHABET = string.ascii_letters + string.digits + "éüñàçöå"
WORD = st.text(ALPHABET, min_size=1, max_size=6)
PROSE = st.lists(
    st.one_of(
        WORD,
        st.sampled_from(["AT&T", "R&D", "Q&A", "&", "a&b"]),
        st.sampled_from([".", ",", "-", "(x)", "50%", "1,000"]),
    ),
    min_size=1,
    max_size=8,
).map(" ".join)

# ------------------------------------------------------------------------------------- fold twice


@given(st.text(string.ascii_letters + " -"))
def test_folding_twice_is_folding_once_with_hyphens(s):
    """Folding a string of letters, spaces and hyphens twice gives the same text as folding it once, unless it
    has a letter, a hyphen, a blank and a letter (a line-end hyphen, which fold keeps before a capital after a
    word in lower or mixed case and joins before a lowercase letter: see the pinned case below).
    Why it matters for a score: the gold and the page are each folded once; a second fold that changes the
    text shows that the folded form is not final."""
    # Given a string s with no line-end hyphen shape; When it is folded once and twice; Then both
    # are the same.
    assume(not FOLD_TWICE_SHAPE["hyphen_space_letter"].search(s))
    assert fold(fold(s)) == fold(s)


def test_a_line_end_hyphen_before_a_capital_is_kept_once_and_joined_by_a_second_fold():
    """The one fold (`reading/fold.py`) never joins a line-end hyphen (wrapping is a `Wrap` token in the
    reader): `'a- B'` folds to `'a- b'`, and folding `'a- b'` again leaves `'a- b'` unchanged.
    Why it matters for a score: the fold is idempotent on hyphens."""
    assert fold("a- B") == "a- b"
    assert fold("a- b") == "a- b"




def test_a_dash_at_a_line_end_is_kept_as_a_hyphen_once_and_joined_by_a_second_fold():
    """The one fold (`reading/fold.py`) unifies en/em dashes to `'-'` without joining across spaces:
    `'y\u2014 t'` and `'y\u2013 t'` fold to `'y- t'`, and folding `'y- t'` again leaves `'y- t'`
    unchanged.
    Why it matters for a score: the fold is idempotent on dashes."""
    for dash in ("\u2014", "\u2013"):
        with witness_check(locals()):
            assert fold(f"y{dash} t") == "y- t"
    assert fold("y- t") == "y- t"


@given(st.text(" .[]x", min_size=1))
def test_folding_twice_is_folding_once_with_brackets_and_dots(s):
    """Folding a string of brackets, dots, spaces and x twice gives the same text as folding it once, unless
    brackets hold only dots and blanks, and at most one box letter (an elision '[...]' or '[x...]',
    which the leader
    step turns into a box).
    Why it matters for a score: checkboxes ('[ ]', '[x]') and leaders ('...') must stay distinct."""
    # Given a string s of box and leader characters with no empty brackets round dots
    assume(not FOLD_TWICE_SHAPE["checkbox_dots"].search(s))
    # When it is folded once and twice; Then both are the same
    assert fold(fold(s)) == fold(s)


def test_an_elision_becomes_a_blank_box_that_a_second_fold_reads_as_a_checkbox():
    """Under the one fold (`reading/fold.py`, `leaders.MIN_WEIGHT=4`), three dots are an ellipsis (content),
    not a leader: `'[...]'` stays `'[...]'` (idempotent), while `'[ ]'` folds to `'\u2610'`.
    Why it matters for a score: an elision `'[...]'` never turns into a checkbox."""
    assert fold("[...]") == "[...]"
    assert fold("[ ]") == "\u2610"


@example("'\u2019")
@given(st.text("a '\u2019\u2018`\""))
def test_folding_twice_is_folding_once_with_quotes(s):
    """Folding a string of single quotes (`'`, `\u2018`, `\u2019`, a backtick), double quotes, `a` and spaces
    twice gives the same text as folding it once.
    Why it matters for a score: TeX writes a double quote as two single quotes, and a page may mix their
    forms: a gold written '' must match a page that writes '\u2019."""
    # Given a string s of quotes; When it is folded once and twice; Then both give the same text
    assert fold(fold(s)) == fold(s)


@given(st.text("a \u2022"))
def test_folding_twice_is_folding_once_with_bullets(s):
    """Folding a string of bullets (`\u2022`), `a` and spaces twice gives the same text as folding it once (a
    bullet is no fold op: the fold keeps it).
    Why it matters for a score: a bullet inside a line never comes to start it by a fold."""
    # Given a string s of bullets; When it is folded once and twice; Then both give the same text
    assert fold(fold(s)) == fold(s)


def test_a_bullet_is_no_fold_op_it_stays_text():
    """The rule as written (docs/scoring/reader.md, "A bullet that starts a line", rule `bullet_free`): a
    bullet is a role of the line, not a fold op, so fold keeps every bullet of '\u2022 \u2022' and a bullet
    alone.
    Why it matters for a score: it fixes that fold leaves bullets to the reader, so folding twice is folding
    once on them."""
    # Given two bullets; When folded; Then both stay, and a bullet alone stays
    assert fold("\u2022 \u2022") == "\u2022 \u2022"
    assert fold("\u2022") == "\u2022"


BULLETS = "[•‣◦▪▶∙●]"  # the glyphs fold removes at a line start
# Shapes where folding twice can differ from folding once.
FOLD_TWICE_SHAPE = {
    "hyphen_space_letter": re.compile(r"[^\W\d_][-\u2010\u2011]\s+[^\W\d_]"),  # hyphen, space, letter
    "line_end_hyphen": re.compile(
        r"[\u2012\u2013\u2014\u2212]\s+[^\W\d_]"
    ),  # dash (fold reads U+2212 as `-` too), space, letter
    # Checkbox rules: `[x...]` leaves `[x ]`, a box once a blank may sit inside the brackets
    "checkbox_dots": re.compile(r"\[[\s.\u2026]*[xXvV*_]?[\s.\u2026]*\]"),  # brackets round dots
    "two_single_quotes": re.compile("['\u2018\u2019`]{2}"),  # two single quotes
    "bullets_in_line": re.compile(rf"{BULLETS}\s+{BULLETS}"),
}  # two bullets


# ---------------------------------------------------------------------------- what fold ignores


@given(PROSE)
def test_fold_ignores_case(s):
    """Fold gives the same text in upper, lower or swapped case for text made of words (ASCII letters, digits
    and éüñàçöå), '&' words (AT&T) and the marks . , - (x) 50% 1,000; no line-end hyphen.
    Why it matters for a score: a page that prints a heading in capitals passes the test of the same words."""
    # Given ordinary text with no line-end hyphen (whose reading depends on case in mixed case)
    assume(not LINE_END_HYPHEN.search(s))
    # When it is folded in upper case, as written, in lower case and swapped; Then all four are the same
    assert fold(s.upper()) == fold(s) == fold(s.lower()) == fold(s.swapcase())


@example(s="RE- M")
@example(s="Anglo- Saxon")
@given(
    st.lists(st.one_of(WORD, st.sampled_from(["a-", "Re-", "ab-", "-"])), min_size=2, max_size=6).map(
        " ".join
    )
)
def test_fold_ignores_case_at_a_line_end_hyphen(s):
    """Fold gives the same text for words ending in a hyphen in upper case and in lower case.
    Why it matters for a score: a heading in capitals broken across a line reads as the same words in
    lower case."""
    # Given words, some ending in a hyphen; When folded in upper case and in lower case
    # Then both are the same (in mixed case a capital after the hyphen keeps it, by the documented rule)
    assert fold(s.upper()) == fold(s.lower())


LEADER_GLYPHS = frozenset(".\u00b7\u3002\uff61\u2026-\u2010\u2011\u2012\u2013\u2014\u2015\u2212")


@given(PROSE, st.data())
def test_fold_ignores_runs_of_whitespace(s, data):
    """Fold gives the same text when each space is replaced by a run of spaces, tabs, newlines, carriage
    returns, no-break or ideographic spaces.
    Why it matters for a score: a page's line breaks and spacing are not what the tests grade."""
    # Given ordinary text, and the same text with each space replaced by a run of white space
    gap = st.lists(st.sampled_from(" \t\n\u00a0\u3000\r"), min_size=1, max_size=4).map("".join)
    words = s.split(" ")

    def blank(before: str, after: str) -> str:
        run = data.draw(gap)
        # a leader run does not cross a newline (`funny...` and `...` on the next line are two runs of three):
        # a line end between two leader symbols is no blank inside a run
        if before[-1:] in LEADER_GLYPHS and after[:1] in LEADER_GLYPHS:
            run = run.replace("\n", " ")
        return run

    spaced = words[0] + "".join(blank(a, b) + b for a, b in zip(words, words[1:], strict=False))
    # When both are folded; Then they give the same text
    assert fold(spaced) == fold(s)


@example("é- a")
@given(PROSE)
def test_fold_ignores_composed_or_decomposed_accents(s):
    """Fold gives the same text for an accent written into its letter or as a separate mark.
    Why it matters for a score: a text layer may decompose 'é'; it is still the letter the gold holds."""
    # Given ordinary text with accents; When folded composed (NFC) and decomposed (NFD); Then both agree
    assert fold(unicodedata.normalize("NFD", s)) == fold(unicodedata.normalize("NFC", s))


DASHES = "-‐‑‒–—―−"  # the dash family: hyphens, dashes, minus


LEADER_DASHES = "-‐‑‒–—―"  # the dash family that draws a leader (the minus sign `−` is a sign, no leader)
FIGURE = st.text("0123456789", min_size=1, max_size=4)


@example(a="Name", b="5", run="――――", spaced=True)
@given(
    st.text(string.ascii_letters, min_size=2, max_size=6),
    FIGURE,
    st.text(LEADER_DASHES, min_size=4, max_size=6),
    st.booleans(),
)
def test_fold_reads_a_leader_of_any_dash_as_a_space(a, b, run, spaced):
    """The reader reads a run of 4 to 6 characters of the dash family (`-`, `‐`, `‑`, `‒`, `–`, `—`,
    `―`, mixed or not) between a word and a figure, spaced or glued to the word, as one space: the
    gold `a b` is found.
    Why it matters for a score: a table of contents or a form may draw its leaders with any dash;
    a dash run between two words stays text (a separator), and the minus sign `−` is never a
    leader."""
    # Given a word and a figure with a run of dashes between them
    text = f"{a} {run}{' ' * spaced}{b}" if spaced else f"{a}{run} {b}"
    # When read by the reader (the chain at Cased over the page); Then the gold of the word and the
    # figure is found
    assert at(f"{a} {b}", para(text), "cased"), text


@example(a="Name", b="5", run="。。。。")
@given(WORD, WORD, st.text("。｡", min_size=4, max_size=6))
def test_fold_reads_a_run_of_three_ideographic_full_stops_as_text_of_its_own(a, b, run):
    """The reader keeps a run of three ideographic full stops (`。。。`) between two words as text
    of its own (neither a leader nor `...`), since `leaders.MIN_WEIGHT=4` and `。` folds to `.` only
    between two digits.
    Why it matters for a score: a run of three ideographic stops is a pause the gold may hold,
    not a leader and not three ASCII dots."""
    # Given two words with a run of ideographic full stops between them
    # When read by the reader; Then the gold of the two words is found, and a run of three is text
    # of its own (not a leader, not the three dots)
    three = para(f"{a} 。。。 {b}")
    assert at(f"{a} 。。。 {b}", three, "cased")
    assert not at(f"{a} {b}", three, "cased") and not at(f"{a} ... {b}", three, "cased")


@given(PROSE)
def test_the_page_text_ignores_entities(s):
    """A paragraph reads the same whether its `&` and `é` are written literally or as decimal numeric entities
    (`&#38;`, `&#233;`).
    Why it matters for a score: '&amp;' and '&' are the same character on the rendered page."""
    # Given ordinary text, and the same text with each `&` and `é` written as a numeric entity
    entities = "".join(f"&#{ord(c)};" if c in "&é" else c for c in s)
    # When each is a paragraph's text, folded; Then both are the same
    assert fold(views.text(f"<p>{s}</p>")) == fold(views.text(f"<p>{entities}</p>"))


# --------------------------------------------------------------------------------------- deletions

EXACT = [t for t in TEXT if t.params.content.max_diffs == 0 and fold(t.params.content.text)]
# Characters a page may drop without changing what a text test compares, by the documented rules of fold
# (docs/contributors/internals.md, Fold), restated here without calling the scorer.
# A leader (docs/scoring/chain.md, the leader rule) is a run of 4 or more dots
# (. · 。 ｡; … counts three) or of 3 or more dashes of the family (-, ‐ to ―, −), blanks allowed
# between the items, and only
# where it sits at the end of a line or cell or between text and a following number on the same
# line. A run of fewer
# items, a run mid-line before a word ("Hevesy Istvan . . . . . Julius" is content), and a run of * is
# content, never a leader (an _ or = run is the exception, below). A dash is an item only when it is
# not a sign: not
# right before a digit after a space ("....... -4.8" keeps the sign of -4.8). Dots and dashes make
# one mixed run of 4 or more items.
_DASH_CLASS = "[-\u2010-\u2015\u2212]"
_SPACE = r"[^\S\u2029]"
# a dash right before a digit is that number's sign, unless it follows a dash of its run (`-----5`,
# `2019----18`: a
# leader; normalize.py "a dash is a leader unless it is a sign", case text-glued-dash); after dots
# it is a sign
# (`....-4.8`)
_ITEM = rf"(?:[.\u00b7\u3002\uff61\u2026]|{_DASH_CLASS}(?!\d)|(?<={_DASH_CLASS}){_DASH_CLASS})"
LEADER = re.compile(rf"{_ITEM}(?:{_SPACE}*{_ITEM})*")
# Runs of 4 or more _ are leaders (laws.md: a leader is a run of four or more of one repeated symbol) and
# runs of 3 or more = fold to a space too (normalize._LEADER_EQUALS;
# docs/scoring/chain.md#underscores-and-leaders), wherever they sit; an asterisk run is content.
BLANKISH = re.compile(rf"(?:_{_SPACE}*)+|(?:={_SPACE}*)+")
FOOTNOTE = re.compile(r"\[\^?\d+\]")  # [12] or [^12]


def leader_items(run: str) -> int:
    """The items of a leader run: its dots and dashes (… is three)."""
    kept = re.sub(r"[^.\u00b7\u3002\uff61\-\u2010-\u2015\u2212]", "", run)
    return len(kept) + 3 * run.count("\u2026")


def _is_leader(text: str, run: re.Match) -> bool:
    """Whether the run is a leader in `text`, by the reading's own leader predicate."""
    from omni_parse_bench.reading import classes, leaders

    s = run[0].strip()
    if s[:1] == classes.LEADER_EQUALS_CHAR:
        return bool(classes.LEADER_EQUALS_RE.fullmatch(s))
    return leaders.is_leader(s)


def _runs(text: str):
    return sorted([*LEADER.finditer(text), *BLANKISH.finditer(text)], key=lambda m: m.start())


def leader_survives(text: str, i: int, run: re.Match) -> bool:
    """Whether deleting text[i] from the leader `run` leaves both texts folding alike: a run that
    loses an item and
    still has enough keeps being a leader, but one that falls below its length becomes content,
    which a page must not
    do. A leader at the end of the text may lose any item: fold drops it from the gold ("Total ...." folds to
    "total"), and a page with fewer dots still holds "total"."""
    if not text[run.end() :].strip():
        return True  # a leader at the end: the folded gold has none, and the page holds the rest
    # a symbol that is not one of 4+ identical ones in the run is content: the `-` after
    # four dots is read, so deleting it fails
    from omni_parse_bench.reading import leaders as _leaders

    if run[0].replace("\u2026", "...").count(text[i]) < _leaders.MIN_WEIGHT and text[i] != "\u2026":
        return False
    gone = text[:i] + text[i + 1 :]
    return any(
        m.start() < run.end() - 1 and m.end() > run.start() and _is_leader(gone, m) for m in _runs(gone)
    )


def why_a_deletion_cannot_count(text: str, i: int) -> str | None:
    """Why deleting text[i] cannot fail a text test, or None: the reasons are fold's documented rules."""
    c = text[i]
    leaders = [m for m in _runs(text) if _is_leader(text, m) and leader_survives(text, i, m)]
    if c.isspace():
        return "white space"
    # a control character (BEL, ESC) is dropped by the reader (builder.py: only tab, newline and return stay)
    if unicodedata.category(c) in ("Cc", "Cf", "Co"):
        return "an invisible or private-use character"
    if any(m.start() <= i < m.end() for m in leaders):
        return "part of a leader run"
    if c in "•‣◦▪▶∙●" and not text[:i].strip():
        return "a bullet opening the text"
    from omni_parse_bench.reading import fold as _fold_mod

    if c in "■◼" and not text[:i].strip() and _fold_mod._bullet_boxes(text, True)[i] == "•":
        return "a box glyph opening the text as a bullet (normalize `_bullet_boxes`)"
    if c in "[]^" and any(m.start() <= i < m.end() for m in FOOTNOTE.finditer(text)):
        return "a bracket of a footnote mark"
    if c in "-‐‑" and 0 < i < len(text) - 1 and text[i - 1].isalpha() and text[i + 1].isspace():
        return "a hyphen at a line end"
    # a letter of a command's name in a math span: the scorer reads an unknown command (`\athcal{C}`) as its
    # argument, as it reads a font command (present-text.md: plain text written as inline LaTeX is the text it
    # renders); that unknown commands fail would be a new law
    if c.isalpha() and any(a <= i < b for a, b in _command_names(text)):
        return "a letter of a command name in math"
    # a brace or a script mark in a math span: braces are free (present-latex.md, "Free: ...
    # braces") and a raised
    # or lowered run is the plain text it renders (present-text.md: `15$^{th}$` is `15th`)
    if c in "{}^_" and any(m.start() < i < m.end() - 1 for m in re.finditer(r"\$[^$]*\$", text)):
        return "a brace or script mark in math"
    # the Arabic tatweel only stretches a letter (fold removes it: internals.md, case fold-tatweel)
    if c == "\u0640":
        return "an Arabic tatweel"
    # a bar against a comb goes with it (reader.md, rule `comb_runs`: `|V|I|L|` is `VIL`)
    if c == "|" and (
        re.match(r"\|[^\W_]\|", text[i:])
        and not text[:i].strip()
        or re.search(r"\|[^\W_]\|$", text[i - 2 :])
        and not text[i + 1 :].strip()
    ):
        return "a bar against a comb"
    return None


def _command_names(text: str) -> list[tuple[int, int]]:
    """The (start, end) of each command name (`\\mathcal` without its backslash) inside a `$..$`
    span of `text`."""
    return [
        (math.start() + c.start(1), math.start() + c.end(1))
        for math in re.finditer(r"\$[^$]*\$", text)
        for c in re.finditer(r"\\([A-Za-z]+)", math[0])
    ]


def outside_math(f):
    """`f` applied to the text outside the `$..$` spans of a string: a command's name is case-sensitive
    (`\\partial` is not `\\PARTIAL`, which no command is), so a page's other case leaves the math as it is."""
    return lambda s: "".join(part if i % 2 else f(part) for i, part in enumerate(re.split(r"(\$[^$]*\$)", s)))


def deletions(t) -> tuple[collections.Counter, list[tuple[int, str]]]:
    """How many deletions of one character were skipped, by reason, and the checked ones that still pass."""
    text, skipped, still_pass = t.params.content.text, collections.Counter(), []
    for i in range(len(text)):
        if why := why_a_deletion_cannot_count(text, i):
            skipped[why] += 1
        elif getattr(t.params, "absent", False):
            # an absent test passes a page that lost a character (the reading is no longer found):
            # nothing to check
            continue
        elif passes(t.params, f"<p>{escaped(gone := text[:i] + text[i + 1 :])}</p>"):
            still_pass.append((i, gone))
    return skipped, still_pass


SKIPPED_NOTE = (
    "every deletion is tried except those that leave the text unchanged for the scorer (white space, "
    "part of a leader run, a bracket of a footnote mark, a hyphen at a line end, "
    "an invisible or private-use character, "
    "a brace or script mark in math, an Arabic tatweel); none of the others passes"
)


@given(st.sampled_from(EXACT))
def test_deleting_a_character_of_an_exact_text_fails_its_test(t):
    """A text test with no edits allowed passes on its text, and fails on its text with one character deleted,
    for every character except those fold's documented rules make no difference to: white space (fold
    collapses it, and present's retry without spaces removes it), invisible or private-use characters, a
    character of a leader run, a bullet opening the text, a footnote bracket, a line-end hyphen.
    Why it matters for a score: an exact test must not pass a page that dropped a character."""
    # Given a text test with max_diffs 0; When a page holds its text with one character deleted
    # Then the test fails, unless fold's documented rules drop that character (white space, a leader, ...)
    assert not (bad := deletions(t)[1]), bad[:3]
    # And the text undeleted passes, so the failures are the deletions' doing
    assert getattr(t.params, "absent", False) or passes(t.params, f"<p>{escaped(t.params.content.text)}</p>")


# ------------------------------------------------------------------------------- the case of a page


def with_strings_changed(p, f):
    """The test params `p` with every text string they compare passed through `f`."""
    if isinstance(p, schema.Present):
        return p._replace(content=p.content._replace(text=f(p.content.text)))
    if isinstance(p, text_claims.Order):
        return p._replace(before=f(p.before), after=f(p.after))
    if isinstance(p, repeat.Repeat):
        return p._replace(content=p.content._replace(text=f(p.content.text)))
    return p._replace(
        cell=f(p.cell),
        headings=tuple(map(f, p.headings)),
        section=f(p.section) if p.section else None,
        row_groups=tuple(map(f, p.row_groups)),
        relations={k: f(x) for k, x in p.relations.items()},
    )


@given(st.sampled_from([*TEXT, *ORDER, *REPEAT, *CELL]), st.sampled_from([str.upper, str.swapcase]))
def test_a_page_in_another_case_passes_every_text_test(t, change_case):
    """An ASCII text, order, repeat or table_cell test passes on its answer in upper or swapped case, unless a
    string of it has a line-end hyphen (a letter, a hyphen, white space) before a letter, which fold reads by
    case. Non-ASCII real tests are outside this promise. The case changes outside `$..$` spans:
    a command's name is case-sensitive (`\\partial` is not `\\PARTIAL`).
    Why it matters for a score: case is folded by every test type, not only by present."""
    # Given an ASCII test with no line-end hyphen (fold reads one by case)
    strings = text_strings(t.params)
    assume(all(x.isascii() for x in strings))
    assume(not any(LINE_END_HYPHEN_ANY.search(x) for x in strings))
    # letters after a number that two units spell in two cases (`13b`/`13B`, `1 FT`/`1 ft`) keep their case
    assume(not any(unit_case_is_exact(x) or greek_lookalike_case_is_open(x) for x in strings))
    # When the page holds its answer with the case changed; Then the test passes
    assert passes(t.params, answer_page(with_strings_changed(t.params, outside_math(change_case))))


def test_greek_and_cyrillic_case_folds_like_latin_case():
    """Greek and Cyrillic words fold to the same text as their upper case and title case.
    Why it matters for a score: a fold must lowercase Greek and Cyrillic letters just like Latin."""
    # Given Greek and Cyrillic words; When folded in lower, upper and title case; Then all are the same
    for word in ("λόγος", "Άγιος", "Привет", "ёж", "ΛΌΓΟΣ".lower()):
        with witness_check(locals()):
            assert fold(word) == fold(word.upper()) == fold(word.title()), word
    # And a text test for a lower-case word passes on the page in capitals
    assert passes(schema.Present(schema.Text("λόγος", 0)), "<p>ΛΌΓΟΣ</p>")
    assert passes(schema.Present(schema.Text("Привет мир", 0)), "<p>ПРИВЕТ МИР</p>")


def case_changes_letters(x: str) -> bool:
    """Whether upper case turns a letter of `x` into others, so that lowering it does not give `x`
    back (ß, dotless
    ı, polytonic ᾳ): fold lowercases and does not casefold."""
    return x.upper().lower() != x.lower()


@given(
    st.sampled_from(
        ["café", "Zürich", "ἀγάπη", "λόγος", "Привет", "ёж", "straße", "weiß", "Bahnhofstraße", "ışık"]
    )
)
def test_a_word_in_upper_case_passes_unless_upper_case_changes_its_letters(word):
    """A text test for a word passes on the word in upper case when upper case changes none of its
    letters. The
    words with ß or dotless ı are outside this promise: fold lowercases and does not casefold (see the pinned
    case below).
    Why it matters for a score: a page that prints a heading in capitals passes the test of the same words."""
    # Given a word whose upper case changes none of its letters; When the page holds it in upper
    # case; Then it passes
    assume(not case_changes_letters(word))
    assert passes(schema.Present(schema.Text(word, 0)), f"<p>{word.upper()}</p>")


def test_a_letter_that_upper_case_changes_into_others_is_read_as_its_full_fold_at_words():
    """The rule (law G2, docs/scoring: Words applies full Unicode case folding): the cells of a Word read a
    letter whose upper case is several letters as those letters, so a page in capitals finds a gold whose
    word has ß or ᾳ (`straße` is `STRASSE`); Cased keeps them apart.
    Why it matters for a score: a heading in capitals passes the test of the same words."""
    # Given the words; When the gold is lower case and the page its upper case; Then it passes at Words
    for word in ("straße", "weiß", "Bahnhofstraße", "ᾳ"):
        with witness_check(locals()):
            assert case_changes_letters(word), word
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(word, 0)), f"<p>{word.upper()}</p>"), word


CASE_NOTE = (
    "upper and lower case give the same verdict on every real test but those with a letter that upper "
    "case changes or an exact-case unit"
)


# ------------------------------------------------------------------------ exact_case: the case kept


def exact(text: str, edits: int = 0) -> schema.Present:
    """A present test of `text` whose arg sets `exact_case`."""
    return schema.Present(schema.Text(text, edits, (), True))


def flipped(s: str, i: int) -> str:
    """`s` with the case of its letter number `i` (counting only cased single-character letters) swapped."""
    # a letter inside `$..$` is not flipped: `\mathbb` -> `\Mathbb` is an unknown command that the
    # scorer reads without (equations.py)
    maths = [m.span() for m in re.finditer(r"\$[^$]*\$", s)]
    spots = [
        k
        for k, c in enumerate(s)
        if c.swapcase() != c
        and len(c.swapcase()) == 1
        and c.swapcase().swapcase() == c
        and not any(a <= k < b for a, b in maths)
    ]
    if not spots:
        return s
    k = spots[i % len(spots)]
    return s[:k] + s[k].swapcase() + s[k + 1 :]


ENCLOSED_LETTER = re.compile("[\u24b6-\u24e9]")


def _makes_caps_unit(text: str, swapped: str) -> bool:
    """Whether the swap turned a run of letters right after a number (a unit, `625 μM`) into capitals."""
    unit = re.compile(r"(?<=\d)\s?([^\W\d_]+)")
    before, after = unit.findall(text), unit.findall(swapped)
    return len(before) == len(after) and any(
        a != b and b.isupper() for a, b in zip(before, after, strict=True)
    )


def has_cased_letter(s: str) -> bool:
    """Whether `flipped` has a letter to swap: one outside any `$..$`."""
    return flipped(s, 0) != s


@given(PROSE)
def test_a_text_passes_on_its_own_case_with_exact_case(s):
    """A text test whose arg sets exact_case passes on a page that writes its text in the case it has, for
    words, '&' words and the marks . , - (x) 50% 1,000, and for every loaded test that sets exact_case.
    Why it matters for a score: exact_case must keep every correct page, in any case the gold has (`iPhone`,
    `NASA`, a German noun), or it would punish what it is meant to protect."""
    # Given a text a gold file may hold (something is left of it after folding), with no line-end hyphen
    # (whose reading depends on case)
    assume(fold(s) and not LINE_END_HYPHEN.search(s))
    # When a page writes it as it is and a test of it sets exact_case; Then the test passes
    assert passes(exact(s), f"<p>{escaped(s)}</p>", exact=True)
    # And so does every loaded test that sets exact_case, on its own answer
    for t in pool_shard(exact_case_tests()):
        with witness_check(locals()):
            assert passes(t.params, answer_page(t.params), exact=True), t.id


@given(PROSE, st.integers(0, 500))
def test_swapping_the_case_of_one_letter_fails_exact_case_and_passes_without_it(s, i):
    """A text test passes on a page that writes its text with the case of one letter swapped when the arg does
    not set exact_case, and fails on it when the arg sets exact_case, for text with a cased letter
    and no line-end hyphen.
    Why it matters for a score: `NASA` for `Nasa`, `Co` for `CO` or `iPhone` for `iphone` is the error
    exact_case is for; the setting must not be a no-op."""
    # Given a text with a cased letter and no line-end hyphen (whose reading depends on case)
    assume(has_cased_letter(s) and fold(s) and not LINE_END_HYPHEN.search(s))
    # When a page writes it with the case of one letter swapped
    page = f"<p>{escaped(flipped(s, i))}</p>"
    # Then a test without exact_case passes, and the same test with exact_case fails
    # (a capital letter near a digit may be a unit (`0 A 0`) that keeps its case too, true at
    # 2b77feec as well)
    if not re.search(r"\d", s):
        assert passes(schema.Present(schema.Text(s, 0)), page)
    assert not passes(exact(s), page, exact=True)


CASE_FLIP_NOTE = (
    "those with a cased letter (and no checkbox [x]) pass in their own case and fail with "
    "their first cased letter swapped, under exact_case"
)


SPACES = st.lists(st.sampled_from(" \t\n\u00a0\u3000\r"), min_size=1, max_size=4).map("".join)


@given(PROSE, st.data(), st.sampled_from(["b", "i", "span", "em", "strong", "u", "small", "a"]))
def test_exact_case_still_ignores_spacing_entities_accents_and_markup(s, data, tag):
    """A text test whose arg sets exact_case passes on its text with each space replaced by a run of white
    space, with its characters written as entities, with its accents decomposed (NFD), and with a head, a
    tail or all of it in an inline tag.
    Why it matters for a score: exact_case keeps case only; spacing, entities, accents and styling are as
    ungraded as without it."""
    # Given a text a gold file may hold (something is left after folding), with no line-end hyphen
    assume(fold(s) and not LINE_END_HYPHEN.search(s))
    words = s.split(" ")
    spaced = words[0] + "".join(data.draw(SPACES) + w for w in words[1:])
    cut = data.draw(st.integers(0, len(s)))
    a, b = escaped(s[:cut]), escaped(s[cut:])
    pages = [
        f"<p>{escaped(spaced)}</p>",  # spacing
        f"<p>{''.join(f'&#{ord(c)};' if c != ' ' else c for c in s)}</p>",  # entities
        f"<p>{escaped(unicodedata.normalize('NFD', s))}</p>",  # accents
        f"<p><{tag}>{a}</{tag}>{b}</p>",
        f"<p>{a}<{tag}>{b}</{tag}></p>",  # markup
        f"<p><{tag}>{escaped(s)}</{tag}></p>",
    ]
    # When each page is scored with an exact_case test of s; Then each passes
    assert [passes(exact(s), page, exact=True) for page in pages] == [True] * len(pages)


def test_exact_case_still_folds_quotes_dashes_glyphs_and_wrapped_lines():
    """A text test whose arg sets exact_case passes on its text with quotes, dashes, a ligature, full-width
    letters or a footnote mark written another way, and with a word broken at a line end, in the case the gold
    has; and fails when one letter of it has another case.
    Why it matters for a score: non-spacing, non-markup folds also keep exact_case."""
    # Given texts, and pages that write them another way but in the same case
    cases = [
        ("\u201cNASA\u201d said it\u2019s \u2018Okay\u2019", "<p>\"NASA\" said it's 'Okay'</p>"),
        ("Pre-post Test", "<p>Pre\u2013post Test</p>"),
        ("Pre-post Test", "<p>Pre\u2212post Test</p>"),
        ("figure One", "<p>\ufb01gure One</p>"),
        ("iPhone Pro", "<p>\uff49\uff30hone Pro</p>"),
        ("Smith and Jones", "<p>Smith<sup>1</sup> and Jones</p>"),
        ("Smith and Jones", "<p>Smith[1] and Jones</p>"),
        ("Headquarters", "<p>Head-\nquarters</p>"),
        ("Headquarters", "<p>Head- quarters</p>"),
        ("Total due", "<p>Total ........ due</p>"),
    ]  # four or more dots between two words are layout at every point
    for text, page in cases:
        # Then the test passes
        with witness_check(locals()):
            assert passes(exact(text), page, exact=True), (text, page)
    # And a page with one letter in another case fails
    for text, page in [
        ("NASA said", "<p>Nasa said</p>"),
        ("Smith and Jones", "<p>smith<sup>1</sup> and Jones</p>"),
        ("Headquarters", "<p>head-\nquarters</p>"),
        ("Head quarters", "<p>head-\nquarters</p>"),
        ("Pre-post Test", "<p>Pre\u2013post test</p>"),
        # three dots before a word are text, the gold does not have them (four are layout)
        ("Total due", "<p>Total ... due</p>"),
    ]:
        with witness_check(locals()):
            assert not passes(exact(text), page, exact=True), (text, page)


@example("A'\u2019B")
@given(st.text(string.ascii_letters + string.digits + "éÉüÜ&.,% '\u2018\u2019`\"\u201c\u201d"))
def test_folding_with_case_kept_twice_is_folding_it_once(s):
    """The Cased fold twice gives the same text as once, for strings of letters in both cases, digits,
    accents,
    '& . , %', quotes and spaces.
    Why it matters for a score: exact_case compares the gold and the page each folded once; a second fold
    that changed the text would show the case-kept form is not final."""
    # Given a string s with both cases; When it is folded once and twice, with case kept; Then both agree
    assert fold(fold(s, CASED), CASED) == fold(s, CASED)
    # And the Cased fold is the Words fold without lowercasing: lowercasing it gives the Words text
    assert fold(s, CASED).lower() == fold(s)


@given(
    st.text(string.ascii_lowercase, min_size=2, max_size=5),
    st.text(string.ascii_lowercase, min_size=2, max_size=5),
    st.sampled_from([str.lower, str.capitalize, str.upper]),
    st.sampled_from([" ", "\n", "  \n "]),
    st.integers(0, 500),
)
def test_a_word_broken_at_a_line_end_keeps_its_case_under_exact_case(first, rest, style, gap, i):
    """A text test for a word, whose arg sets exact_case, passes on the page that breaks it after a hyphen at
    a line end when the page has the word's case, and fails when one letter has another case; without
    exact_case both pass (the hyphen is read kept or dropped). The letter swapped is not the first
    of the second part (a capital there is read as a compound hyphen).
    Why it matters for a score: the hyphen fallback re-reads the page's text; if it lowercased, `Develop- ers`
    and `develop- ers` would both pass an exact_case test of `Developers`."""
    word = style(first) + rest
    broken = f"{style(first)}-{gap}{rest}"

    # Given a word of the case `style`, and a page that breaks it at a line end with a hyphen
    # (a wrap needs the two letters round the hyphen in the same case, lower-lower or UPPER-UPPER;
    # a `style` that capitalizes the first part only is no wrap and the hyphen stays)
    def wraps(text: str) -> bool:
        letters = [c for c in text if c.isalpha()]
        return letters[len(first) - 1].isupper() == letters[len(first)].isupper()

    assert passes(exact(word), f"<p>{broken}</p>", exact=True) == wraps(broken)
    # When one letter of the word, not the first of its second part, has the other case on the page
    where = i % (len(first) + len(rest) - 1)
    where = where if where < len(first) else where + 1
    letters = list(broken)
    spots = [k for k, c in enumerate(broken) if c.isalpha()]
    k = spots[where]
    letters[k] = letters[k].swapcase()
    page = f"<p>{''.join(letters)}</p>"
    # Then the exact_case test fails, and the test without exact_case still passes
    assert not passes(exact(word), page, exact=True), page
    # (with the letter before the hyphen swapped, the two letters differ in case: no wrap, and the
    # hyphen stays)
    assert passes(schema.Present(schema.Text(word, 0)), page) == wraps("".join(letters)), page


def test_the_text_fold_and_the_chain_read_an_enclosed_letter_alike():
    """An enclosed letter (`Ⓒ`) is one thing to the text fold and to a `present` test: where the
    fold reads `Ⓒ` and
    `ⓒ` as one text, the test finds the one in the other, and where it does not, it does not.
    Why it matters for a score: both the text fold and the chain read an enclosed letter (`ENCLOSED_LETTERS`,
    U+24B6 to U+24E9) as a caseless symbol (`Ⓒ` is not `ⓒ`), so one character has one reading everywhere."""
    for cap in map(chr, range(0x24B6, 0x24D0)):
        small = chr(ord(cap) + 26)
        same_fold = fold(cap) == fold(small)
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(cap, 0)), f"<p>{small}</p>") is same_fold, (
                cap,
                small,
            )


# --- test_equiv_punctuation


CLASS = [["·", "."]]
WORDS = st.sampled_from(
    ["doit", "tenir", "pour", "temps", "perdu", "Et", "dit", "il", "mesmes", "Saint", "dce", "meffait"]
)
SENTENCES = st.lists(WORDS, min_size=3, max_size=6)
POSITIONS = st.lists(st.booleans(), min_size=6, max_size=6)


def text_of(words: list[str], marks: list[bool], mark: str, spaced: bool = True) -> str:
    """The words, with `mark` after each word where `marks` says (a blank before it when
    `spaced`), never at the end."""
    out = []
    for i, w in enumerate(words):
        glued = i < len(words) - 1 and marks[i]
        out.append(w + ("" if not glued else f" {mark}" if spaced else mark))
    return " ".join(out)


def run(gold_text: str, page_text: str, declared: bool) -> bool:
    test = schema.Present(schema.Text(gold_text, 0))
    with equiv.using(equiv.of(CLASS) if declared else None):
        return passes(test, f"<p>{page_text}</p>")


@given(st.sampled_from([["·", "a"], ["a", "·"], ["I", "."], [".", "J", "·"]]))
def test_a_class_that_mixes_letters_and_punctuation_is_a_load_error(decl):
    """A test whose `equiv` holds a class of both letters and punctuation marks is refused at load,
    with an error that names
    the test and the class; so is a class of a protected mark (a dash, a percent sign, a bracket, a
    space).
    Why it matters for a score: a class must be one kind of atom, or a letter could be read as a mark."""

    def load(d):
        return _tests.test(
            "page",
            {
                "id": "t-mix",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "I a · . J b", "max_diffs": 0}, "equiv": [d]},
                "settings": {},
            },
        )

    with pytest.raises(ValueError, match=r"t-mix.*equiv class"):
        load(decl)
    for bad in (["·", "-"], ["·", "%"], ["·", "("], ["·", " "], ["·", "ab"]):
        with pytest.raises(ValueError, match="t-mix"):
            load(bad)
    assert load(["·", "."]).equiv is not None


# --- test_fold_steps_and_table_rules


def _lint_order(before: str, after: str):
    from omni_parse_bench.scorers.unit_tests import tests as _ut

    return _ut.parse(
        "p",
        {
            "tests": [
                {
                    "id": "t",
                    "test_type": "order",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {
                        "before": {"text": before, "max_diffs": 0},
                        "after": {"text": after, "max_diffs": 0},
                    },
                    "settings": {},
                }
            ]
        },
    )[0]




WRITTEN = ["​", "‍", "­", "⁠", "‎", "‪", "⁦", "﻿", "", ""]

SINGLE = ["‘", "’", "‛", "ʼ", "`", "´", "′", "ꞌ", "Ꞌ"]

DOUBLE = ["“", "”", "‟", "″"]

SINGLE_STAYS = ["‚", "ˈ", "ʻ", "ʿ", "ʾ"]

DOUBLE_STAYS = ["„", "«", "»"]

ARROWS = {"→": "➜➔➡⟶", "←": "⬅⟵", "↑": "⬆", "↓": "⬇"}

ARROWS_STAY = {"→": "⇒↣↠⇝↦", "←": "⇐↤", "↑": "⇑↥", "↓": "⇓↧"}

FULL_WIDTH = {
    "。": ".",
    "、": ",",
    "，": ",",
    "．": ".",
    "：": ":",
    "；": ";",
    "！": "!",
    "？": "?",
    "（": "(",
    "）": ")",
    "％": "%",
    "＝": "=",
}










def test_invisible_and_private_use_characters_inside_a_word_change_no_text_verdict():
    """A zero-width space, a joiner that draws nothing (ZWNJ or ZWJ between Latin letters:
    `reading/joiners.py`), a soft hyphen, a word joiner, a bidi control, a byte-order mark or a
    private-use character put anywhere inside a word leaves a `present` text test for the word passing; a
    visible character put in the same place fails it; the visible number signs that are format characters (the
    Arabic `\u0600`) are kept, so a test that has one fails on a page without it.
    Why it matters for a score: a text layer carries these characters unseen; a reader sees the word whole.
    Credit: the documented rule 'private-use characters and format characters ... removed'
    (docs/contributors/internals.md)."""
    for word in ["Acme", "Total due", "Müller"]:
        for i in range(1, len(word)):
            if word[i - 1] == " " or word[i] == " ":
                continue
            # Given a word and an invisible character put inside it; When the word is asked for;
            # Then it is found
            for hidden in WRITTEN:
                with witness_check(locals()):
                    assert _fs_reads(word, word[:i] + hidden + word[i:]), (word, i, hidden)
                with witness_check(locals()):
                    assert _fs_reads(word[:i] + hidden + word[i:], word), (
                        word,
                        i,
                        hidden,
                    )  # and the other way
            # But a visible character in its place fails
            for shown in ["|", "x", "9", "~"]:
                with witness_check(locals()):
                    assert not _fs_reads(word, word[:i] + shown + word[i:]), (word, i, shown)
    # And a visible format character (the Arabic number sign, which draws under its digits) is kept: a test
    # that has it fails on a page without it, and passes on a page with it
    assert _fs_reads("\u0600123", "\u0600123")
    assert not _fs_reads("\u0600123", "123")


def test_quote_glyphs_of_a_family_read_as_one_quote():
    """A `present` text test with an ASCII `'` or `"` passes on a page that writes any high quote of its
    family (curly, reversed, prime, grave, modifier apostrophe, and the acute accent between two letters,
    for `'`;
    the curly and the double prime for `"`), and a test written with the glyph passes on the ASCII page; the
    low quotes `‚ „`, the guillemets and the modifier letters `ʻ ʿ ʾ ˈ` stay their own marks;
    two of the single quotes in a row (`''`, ``` `` ```) read as the double quote; the single and the double
    family do not read as each other.
    Why it matters for a score: a system may print typographic quotes where the gold has plain ones, or the
    reverse; it is graded on the words."""
    for word in ["don't", "ship"]:
        # Note: `´` is a high single quote everywhere , never a spacing accent
        for glyph in [g for g in SINGLE if "'" in word or g != "\u00b4"]:
            quoted = word.replace("'", glyph) if "'" in word else f"{glyph}{word}{glyph}"
            plain = word if "'" in word else f"'{word}'"
            with witness_check(locals()):
                assert _fs_reads(plain, quoted), (glyph, word)
            with witness_check(locals()):
                assert _fs_reads(quoted, plain), (glyph, word)
        for glyph in DOUBLE:
            with witness_check(locals()):
                assert _fs_reads(f'"{word}"', f"{glyph}{word}{glyph}"), (glyph, word)
            with witness_check(locals()):
                assert _fs_reads(f"{glyph}{word}{glyph}", f'"{word}"'), (glyph, word)
    # But a glyph the law keeps apart is no quote of either family
    for word in ["don't", "ship"]:
        for glyph in SINGLE_STAYS:
            quoted = word.replace("'", glyph) if "'" in word else f"{glyph}{word}{glyph}"
            plain = word if "'" in word else f"'{word}'"
            with witness_check(locals()):
                assert not _fs_reads(plain, quoted), (glyph, word)
            with witness_check(locals()):
                assert not _fs_reads(quoted, plain), (glyph, word)
        for glyph in DOUBLE_STAYS:
            with witness_check(locals()):
                assert not _fs_reads(f'"{word}"', f"{glyph}{word}{glyph}"), (glyph, word)
    # Given TeX's double quote, written with two single quotes or two grave accents
    for page in ["``ship''", "''ship''", "`'ship'`", "‘’ship‘’"]:
        # Then it is read as a double quote
        with witness_check(locals()):
            assert _fs_reads('"ship"', page), page
        with witness_check(locals()):
            assert _fs_reads(page, '"ship"'), page  # and the other way
    # But a single quote is not a double quote, and the families do not read as each other
    assert not _fs_reads('"ship"', "'ship'")
    assert not _fs_reads("``ship''", "'ship'")
    assert not _fs_reads("'ship'", '"ship"')
    assert not _fs_reads("‘ship’", "“ship”")


def test_arrow_glyphs_of_a_family_read_as_one_arrow():
    """A `present` text test with a plain arrow (`→ ← ↑ ↓`) passes on a page that writes an arrow of its
    direction that differs only in weight, length or head style (`➜ ➔ ➡ ⟶`, `⬅ ⟵`, `⬆`, `⬇`), and the other
    way round;
    the double, tailed, two-headed and wavy arrows (`⇒ ↣ ↠ ⇝ ↦`, and the other directions' double and tailed
    arrows) stay their own; an arrow of another direction does not read as it.
    Why it matters for a score: a table or a flow chart is drawn with whatever arrow the font offers; the
    gold and the system need not agree on its weight."""
    for plain, members in ARROWS.items():
        for member in members:
            # Given a plain arrow and a member of its family; Then each reads as the other
            with witness_check(locals()):
                assert _fs_reads(f"a {plain} b", f"a {member} b"), (plain, member)
            with witness_check(locals()):
                assert _fs_reads(f"a {member} b", f"a {plain} b"), (plain, member)
            # But no other direction does
            for other in ARROWS.keys() - {plain}:
                with witness_check(locals()):
                    assert not _fs_reads(f"a {plain} b", f"a {other} b"), (plain, other)
    for plain, members in ARROWS_STAY.items():
        for member in members:
            with witness_check(locals()):
                assert not _fs_reads(f"a {plain} b", f"a {member} b"), (plain, member)
            with witness_check(locals()):
                assert not _fs_reads(f"a {member} b", f"a {plain} b"), (plain, member)


def test_full_width_punctuation_reads_as_its_ascii_mark():
    """A `present` text test with an ASCII mark (`. , : ; ! ? ( ) % =`) passes on a page that writes its
    full-width or ideographic form (`。 、 ， ． ： ； ！ ？ （ ） ％ ＝`), and the other way round,
    except `。`
    and `、` between two digits, which are part of the number and stay their own marks (law: Script
    punctuation
    equals its Latin counterpart at Words and differs at Cased); a different ASCII mark fails.
    Why it matters for a score: a Chinese or Japanese page, or a system that sets Latin text in a CJK font,
    writes these marks; the gold is graded on the same characters."""
    for wide, ascii_ in FULL_WIDTH.items():
        other = "?" if ascii_ != "?" else "!"
        for a, b in [("abc", "def"), ("12", "34"), ("12", "345"), ("x", "y")]:
            # Given a mark in its two forms between two words; Then each reads as the other, except
            # `。` and `、`: between two letters they equal `.` and `,` at Words, between two digits they are
            # part of the number and never fold (`12。34` is not `12.34`)
            digits = a[-1].isdigit() and b[0].isdigit()
            holds = wide not in "。、" or not digits
            with witness_check(locals()):
                assert _fs_reads(f"{a}{ascii_}{b}", f"{a}{wide}{b}") == holds, (wide, a, b)
            with witness_check(locals()):
                assert _fs_reads(f"{a}{wide}{b}", f"{a}{ascii_}{b}") == holds, (wide, a, b)
            # But another mark does not
            with witness_check(locals()):
                assert not _fs_reads(f"{a}{other}{b}", f"{a}{wide}{b}"), (wide, a, b)
    # The marks no page or test reads alike are also the ones the order lint (`lint.order_lint`,
    # which reads a test's own
    # texts with `normalize.fold` alone, no reader) finds the same text: a full-width mark is its ASCII mark
    # (NFKC already writes them so: `_CJK_PUNCT` repeats it), and an ideographic comma or full stop between
    # two digits is part of the number, so it equals no ASCII mark
    import unicodedata

    from omni_parse_bench.scorers.unit_tests import lint as unit_lint

    for wide, ascii_ in FULL_WIDTH.items():
        with witness_check(locals()):
            assert unicodedata.normalize("NFKC", wide) == ascii_ or wide in "。、", wide
    for before, after in [("a，b", "a,b")]:
        flagged = unit_lint.order_lint([_lint_order(before, after)])
        with witness_check(locals()):
            assert flagged == [("t", "before and after are the same text")], (before, after, flagged)
    # (between two digits `、` and `。` are part of the number and equal no ASCII mark)
    for before, after in [
        ("a 1、234", "a 1,234"),
        ("a 1。5", "a 1.5"),
        ("a 1、234", "a 1.234"),
        ("a 1、2345", "a 1,2345"),
        ("a 1。5", "a 1,5"),
    ]:
        with witness_check(locals()):
            assert not unit_lint.order_lint([_lint_order(before, after)]), (before, after)


def test_a_raised_dot_is_not_a_decimal_point_and_the_cjk_middle_dots_are_one_dot():
    """A raised dot or bullet operator (`·79`, `p<·05`, `3·14`, `A·1`) is not a point: a text test with `.79`,
    `p<.05` or `3.14` fails on it, and the other way round (the fold has no decimal middle-dot rule); the CJK
    middle dots `ㆍ ・ ･ ‧` are one dot `·`, so `3・11` is `3·11` and not `3.11`.
    Why it matters for a score: a product or a list separator written with a raised dot is not a decimal; a
    test that wants the raised dot read as a point declares it with `args.equiv`."""
    for point, raised in [(".79", "·79"), ("p<.05", "p<·05"), ("3.14", "3·14"), ("x = .5", "x = ∙5")]:
        # Given a decimal written with a point and with a raised dot; Then neither reads as the other (the
        # fold has no decimal middle-dot rule)
        with witness_check(locals()):
            assert not _fs_reads(point, raised), (point, raised)
        with witness_check(locals()):
            assert not _fs_reads(raised, point), (point, raised)
    # And a middle dot after a letter or a closing bracket is no point either
    for point, kept in [
        ("A.1", "A·1"),
        ("(a).1", "(a)·1"),
        ("x).2", "x)·2"),
    ]:
        with witness_check(locals()):
            assert not _fs_reads(point, kept), (point, kept)
        with witness_check(locals()):
            assert not _fs_reads(kept, point), (point, kept)
    # The CJK middle dots are one dot `·`, and none of them is a point
    for kept in ["3・11", "3･11", "3ㆍ11", "3‧11"]:
        with witness_check(locals()):
            assert _fs_reads("3·11", kept), kept
        with witness_check(locals()):
            assert _fs_reads(kept, "3·11"), kept
        with witness_check(locals()):
            assert not _fs_reads("3.11", kept), kept
        with witness_check(locals()):
            assert not _fs_reads(kept, "3.11"), kept


# --- test_number_classes_relations
def _nc_present(gold: str, page: str, k: int = 0) -> bool:
    return passes(schema.Present(schema.Text(gold, k)), f"<p>{page}</p>")


KEPT_IGNORABLES = {"\u00ad", "\u200c", "\u200d", "\u200e", "\u200f"}
_PERSIAN = [("ک", "ك")]
ROMAN = {
    chr(0x2160 + i): letters
    for i, letters in enumerate(
        ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "L", "C", "D", "M"]
    )
}


def _default_ignorables() -> list[str]:
    import sys

    import regex

    return regex.findall(r"\p{Default_Ignorable_Code_Point}", "".join(map(chr, range(sys.maxunicode + 1))))


@given(st.sampled_from(sorted(ROMAN)))
def test_a_roman_numeral_glyph_reads_as_its_letters(glyph):
    """A Roman numeral glyph (U+2160 to U+217F, `Ⅻ`, `ⅷ`) is its letters (`XII`, `viii`): the glyph
    and the letters draw the same thing, which a circled numeral (`①` and `1`) does not.
    Why it matters for a score: a model that writes `Ⅻ` for a gold `XII`, or the reverse, copied
    the page; the reading is the rule `num-roman`, not an accident of NFKC."""
    letters = ROMAN[glyph]
    assert _nc_present(letters, para(glyph)) and _nc_present(glyph, para(letters))
    assert not _nc_present("1", para("①")) and not _nc_present("①", para("1"))




# --- test_reader_uniform




def verdicts(gold: str, out: str, tags=lambda page: page) -> dict[str, bool]:
    def run(kind, params, page):
        return runners.run(kind, params, views.html(tags(page)))[0]

    long_gold, long_out = (gold + " . ") * 14, (out + " . ") * 14
    return {
        "present": run("present", _ru_parse("present", {"content": _ru_a(gold)}), f"<p>{out}</p>"),
        "no_invented_text": run(
            "no_invented_text",
            _ru_parse(
                "no_invented_text",
                {"content": {"text": long_gold}, "extra": [], "run": 40, "min_span": 10, "edit_rate": 10},
            ),
            f"<p>{long_out}</p>",
        ),
        "heading_levels": run(
            "heading_levels",
            _ru_parse(
                "heading_levels", {"headings": [_ru_a(gold), _ru_a("Second heading")]}, {"depths": [0, 1]}
            ),
            f"<h1>{out}</h1><h2>Second heading</h2>",
        ),
        "list_markers": run(
            "list_markers",
            _ru_parse("list_markers", {"items": [_ru_a(gold), _ru_a("second item")]}),
            f"<ol><li>{out}</li><li>second item</li></ol>",
        ),
        "blank_field": run(
            "present",
            _ru_parse("blank_field", {"label": _ru_a(gold + " :")}),
            f"<table><tr><td>{out} :</td><td></td></tr></table>",
        ),
        "table_cell": run(
            "table_cell",
            _ru_parse("table_cell", {"cell": _ru_a("X"), "section": _ru_a(gold)}),
            f"<table><tr><td colspan=2>{out}</td></tr><tr><td>X</td><td>2</td></tr></table>",
        ),
    }


CAPS_TYPES = ("present", "heading_levels", "list_markers", "blank_field", "table_cell")

GREEK_LOOKALIKES = list(zip("κονρι", "kovpi", strict=True)) + list(
    zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX", strict=True)
)

INERT_WORDS = [
    "Total revenue due",
    "Итого за год",
    "Σύνολο εσόδων",
    "总收入合计",
    "סך הכנסות",
    "naïve café 12 kg",
    "ابدور رز اد",
]

INDIC_WORDS = [
    "क्लास",
    "विद्यालय",
    "प्रश्न",
    "ক্ষমা",
    "ক্লাস",
    "ക്ലാസ്",
    "ടേസ്റ്റിങ്",
    "క్ల",
    "ಕ್ಲಾಸ್",
    "கல்வி",
    "ශ්\u200dරී",
    "ab क्ल",
    "8)കുട്ടികളെ കോവിഡ് മാനദണ്ഡങ്ങൾ പാലിച്ച് പരീക്ഷയിൽ പങ്കെടുപ്പിക്കേണ്ടതാണ്.",
    "विद्यालय के सभी विद्यार्थियों को परीक्षा में प्रश्नपत्र के अनुसार उपस्थित होना आवश्यक है।",
]


@given(st.sampled_from(["US", "UN", "NASA", "COVID"]))
def test_a_gold_word_of_capitals_folds_its_case_and_is_exact_with_exact_case(word):
    """A gold word of capitals (two letters or more) is found on a page that writes it in capitals,
    in lower case or in title case, by `present`, `heading_levels`, `list_markers`, a `blank_field`
    label and a `table_cell` section, as any word is; with `exact_case` (`present`) it is found only
    in capitals.
    Why it matters for a score: the case of a word of capitals is the gold's to keep, by
    `exact_case`; the scorer never decides that `US` and `us` differ (docs/contributors/building-tests.md)."""
    for kind in CAPS_TYPES:
        for gold in (word, word.title(), word.lower()):
            for page in (word, word.lower(), word.title()):
                with witness_check(locals()):
                    assert verdicts(f"the {gold} market", f"the {page} market")[kind], (kind, gold, page)
    exact = _ru_parse(
        "present", {"content": {"text": f"the {word} market", "max_diffs": 0, "exact_case": True}}
    )
    for page, ok in ((word, True), (word.lower(), False), (word.title(), False)):
        with witness_check(locals()):
            assert runners.run("present", exact, views.html(f"<p>the {page} market</p>"))[0] == ok, (
                word,
                page,
            )

    def _words(gold_s: str, page_s: str) -> bool:
        return runners.run(
            "present", _ru_parse("present", {"content": _ru_a(gold_s)}), views.html(f"<p>{page_s}</p>")
        )[0]

    for page_s in ("\u01c6", "\u01c4", "\u01c5"):
        assert _words("\u01c5", page_s), page_s
    for text_s in ("\u03b1\u2163", "\u2163\u03b1", "\u2163\u03b1="):
        assert _words(text_s, text_s), text_s




@given(
    st.sampled_from(["stanbul", "zmir", "nci"]),
    st.sampled_from(["the {}stanbul trip is long", "visit {} and see it today", "a {} town of note here"]),
)
def test_the_turkish_i_letters_pair_by_case_only(rest, frame):
    """In a sentence, a gold `İ` is found as `i̇` (`i` and a dot above) and not as `I` or `i`; a gold
    `ı` is found as `I` and not as `i` or `İ`; a gold `I` or `i` keeps its case-free reading and is
    not found as `İ` or `i̇` (an `I` is found as `ı`); by `present`, `heading_levels`, `list_markers`
    and a `table_cell` section (a `blank_field` label in a table cell too).
    Why it matters for a score: `İ` and `I` are two Turkish letters, as are `ı` and `i`
    (docs/scoring/chain.md, Words)."""

    from functools import cache

    @cache
    def read_all(first, page_first):
        return verdicts(frame.format(first + rest), frame.format(page_first + rest))

    def read(first, page_first, kind):
        return read_all(first, page_first)[kind]

    for kind in CAPS_TYPES:
        with witness_check(locals()):
            assert read("İ", "i̇", kind), kind
        with witness_check(locals()):
            assert not read("İ", "I", kind) and not read("İ", "i", kind), kind
        with witness_check(locals()):
            assert read("ı", "I", kind) and read("I", "ı", kind), kind
        with witness_check(locals()):
            assert not read("ı", "i", kind) and not read("i", "ı", kind), kind
        with witness_check(locals()):
            assert not read("ı", "İ", kind), kind
        with witness_check(locals()):
            assert read("I", "i", kind) and read("i", "I", kind), kind
        with witness_check(locals()):
            assert not read("I", "İ", kind) and not read("I", "i̇", kind), kind




@given(st.booleans(), st.sampled_from(["a{}b", "p{}", "x {} y"]))
def test_a_wave_dash_is_kept_not_folded_to_a_tilde(swap, shape):
    """`a〜b` is not `a~b`, in either direction, in `present` (a text fold and the chain); each
    equals itself.
    Why it matters for a score: the wave dash is a mark of its own, so a page that writes
    the tilde where the gold writes the wave dash does not read the gold's text."""
    shape = shape.replace("{}", "\0")
    gold, page = (shape.replace("\0", "\u301c"), shape.replace("\0", "~"))
    if swap:
        gold, page = page, gold
    assert not runners.run(
        "present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(f"<p>{page}</p>")
    )[0], (gold, page)
    assert runners.run(
        "present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(f"<p>{gold}</p>")
    )[0], gold




@given(st.sampled_from(INDIC_WORDS))
def test_a_word_of_indic_conjuncts_written_out_is_found_whole(word):
    """A word with conjuncts, written out, is found by `present` and as a table cell, at the budget 0
    (the bound of cost counts the cells of a word, one for each grapheme cluster, not its letters).
    Why it matters for a score: Hindi, Bengali, Malayalam and Telugu words are mostly conjuncts;
    a count of letters made every window over them too long, so the same text failed."""
    assert runners.run(
        "present", _ru_parse("present", {"content": _ru_a(word)}), views.html(f"<p>{word}</p>")
    )[0], word
    assert runners.run(
        "table_cell",
        _ru_parse("table_cell", {"cell": _ru_a(word)}),
        views.html(f"<table><tr><th>H</th></tr><tr><td>{word}</td></tr></table>"),
    )[0], word


def test_turkish_case_after_a_number_matches_ordinary_text_both_ways():
    """After a number (`2 ıstanbul`), a gold `Istanbul` is found as `ıstanbul` and the reverse, and a gold
    `istanbul` is not found as `ıstanbul` nor the reverse, in a present test.
    Why it matters for a score: the Turkish dotless `ı` is the small form of `I` and never of `i`, as
    it is in a sentence with no number before it."""
    for gold, page in (("Istanbul", "ıstanbul"), ("ıstanbul", "Istanbul")):
        with witness_check(locals()):
            assert verdicts(gold, f"2 {page}")["present"]
    for gold, page in (("istanbul", "ıstanbul"), ("ıstanbul", "istanbul")):
        with witness_check(locals()):
            assert not verdicts(gold, f"2 {page}")["present"]


# --- test_step2_one_fold
_FOLD_KEPT = [
    ("wait...", "wait..."),
    ("a --- b", "a --- b"),
    ("x *** y", "x *** y"),
    ("✓ yes", "✓ yes"),
    ("✗ no", "✗ no"),
    ("Name 。。。 5", "name 。。。 5"),
]

_FOLD_LEADERS = [
    ("wait....", "wait...."),
    ("wait......", "wait...."),
    ("Name .... 5", "name .... 5"),
    ("Name ------ 5", "name ---- 5"),
    ("Name 。。。。。 5", "name 。。。。 5"),
]


@given(st.sampled_from(_FOLD_KEPT))
def test_one_fold_keeps_three_glyph_content_and_tick_cross_apart_and_folds_weight_four_leaders(pair):
    """The one fold (`reading/fold_mod.py`) keeps three dots/dashes/ideographic stops, mid-line asterisks, and
    distinct tick/cross marks (`✓` vs `✗`), folds a weight>=4 leader to one leader of four of its own
    symbol, whatever its length (`leaders.MIN_WEIGHT=4`; a dot, a dash and an ideographic stop stay
    apart), is idempotent,
    and `marks.fold` routes through `fold_mod.fold_gap`.
    Why it matters for a score: the deleted `normalize.fold` disagreed with `fold_gap` on all four shapes."""
    raw, want = pair
    got = chain.fold_text(raw)
    assert got == want
    assert chain.fold_text(got) == got
    assert fold_mod.fold_chars(raw) == "".join(
        fold_mod.fold_gap(raw, line_start=False, bullet_start=False).casefold().split()
    )
    for lraw, lwant in _FOLD_LEADERS:
        with witness_check(locals()):
            assert chain.fold_text(lraw) == lwant


# --- test_text_edges
def _page(p: str) -> str:
    return p if p.startswith("<") else f"<p>{p}</p>"


def _agree(pairs: list[tuple[str, str]], expected: bool) -> list:
    """The (gold, page, verdicts) of the pairs on which the claims disagree or do not give `expected`."""
    bad = []
    for gold, page in pairs:
        v = claim_verdicts(gold, _page(page))
        if set(v.values()) != {expected}:
            bad.append((gold, page, v))
    return bad


_CH = "്\u200d"  # virama + ZWJ, the legacy tail of a chillu
_CHILLU_PAIRS = [
    (a, f"{c}{_CH}")
    for a, c in (("ൺ", "ണ"), ("ൻ", "ന"), ("ർ", "ര"), ("ൽ", "ല"), ("ൾ", "ള"), ("ൿ", "ക"))
]
_CHILLU_SAME = [
    pair
    for _atomic, _legacy in _CHILLU_PAIRS
    for pair in ((f"എഴുതാ{_atomic}", f"എഴുതാ{_legacy}"), (f"എഴുതാ{_legacy}", f"എഴുതാ{_atomic}"))
] + [
    ("ക്ലിക്ക് ചെയ്ത്", "ക്ലിക്ക്\u200c ചെയ്ത്\u200c"),
    ("സാധിക്കില്ല", "സാധിക്കി\u200dല്ല"),
]

_CHILLU_WRONG = [
    ("എഴുതാൻ", "എഴുതാൽ"),  # ൻ against ൽ
    ("എഴുതാൻ", "എഴുതാന്\u200d".replace("ന", "ല")),
    ("എഴുതാൻ", "എഴുതാന"),  # no virama: ന
    ("എഴുതാൻ", "എഴുതാന\u200d"),
    ("സാധിക്കില്ല", "സാധിക്കില്\u200cല"),
]  # a ZWNJ after a virama before a consonant is drawn

_PERSIAN_ZWNJ = [("می\u200cخواهم", "میخواهم"), ("میخواهم", "می\u200cخواهم")]

_TILDES = ("~", "\u223c", "\uff5e", "$\\sim$")

_TILDE_SAME = [
    (_frame.format(_x if _x != "$\\sim$" else "\u223c"), _frame.format(_y))
    for _frame in ("at {} 1 bar", "pressures {} 1 bar.", "a {} b", "{}1 bar", "T {} 300 K")
    for _x in _TILDES
    for _y in _TILDES
    if _x != _y
]

_TILDE_WRONG = [
    ("at ~ 1 bar", "at - 1 bar"),
    ("at ~ 1 bar", "at \u2248 1 bar"),
    ("at \u223c 1 bar", "at \u2248 1 bar"),
    ("a ~ b", "a - b"),
    ("at ~ 1 bar", "at $\\approx 1$ bar"),
    ("at ~ 1 bar", "at ~ 2 bar"),
    ("at $\\sim 1$ bar", "at - 1 bar"),
]


def test_a_chillu_is_one_letter_however_it_is_encoded_and_indic_joiners_are_free():
    """In Indic scripts a chillu written atomic (U+0D7A-U+0D7F) or as consonant + virama + ZWJ is one letter,
    and a ZWJ or ZWNJ after a chillu letter is no text, in every claim, on either side; a different chillu
    (`ൻ` against `ൽ`) or a missing virama (`ന`) fails; a ZWNJ between two Arabic-script letters that join is
    drawn (Persian `می‌خواهم` is not `میخواهم`): the joiners are dropped only where they draw nothing
    (see `reading/joiners.py`).
    Why it matters for a score: an OCR that wrote the legacy sequence or a ZWNJ failed the same
    Malayalam word."""
    assert not _agree(_CHILLU_SAME, True)
    assert not _agree(_CHILLU_WRONG, False)
    assert not _agree(_PERSIAN_ZWNJ, False)


def test_every_spelling_of_the_tilde_is_one_symbol():
    """The ASCII tilde, the tilde operator (U+223C), the full-width tilde (U+FF5E) and `\\sim` are the same
    symbol, as gold or as page, in every claim; a hyphen, an almost-equal sign (U+2248) or another number
    is not it.
    Why it matters for a score: a gold typed `~ 1 bar` failed six systems that wrote `\u223c` or
    `$\\sim 1$`."""
    assert not _agree(_TILDE_SAME, True)
    assert not _agree(_TILDE_WRONG, False)


def test_nfc_and_nfd_tokenize_identically_across_operators_accents_and_held_glyphs():
    """NFC and NFD spellings of the same text produce identical token classes, canonical spellings, and sign
    flags: decomposed negated math operators (`≠2` -> `=\\u03382`), accented words before dashes
    (`CONFORMITÉ -`, `straně – 4 –`), words containing held fraction/superscript glyphs (`ÜÊÜá¾`, `é²`),
    Unicode Composition Exclusions and singletons, non-ASCII digits, and SMP astral combining marks.
    Why it matters for a score: scanning raw NFD before NFC turned `≠2` into `Word('2')`, flipped
    `left_operand`, merged `– 4` into `Qty('-4')`, and unfolded `¾` inside a word to `3/4`."""
    from omni_parse_bench.reading import reader, ucd

    cases = [
        "≠2",
        "≠٢",
        "1 ≠ 2",
        "1 ↮ 2",
        "↚68,550",
        "٦٨,٥٥٠ 원",
        "CONFORMITÉ - IDENTIFICATION",
        "straně – 4 –",
        "větší – 5 –",
        "αρκετά – 5 –",
        "hoş – 6 –",
        "ÜÊÜá¾",
        "é²",
        "á1¼",
        "\u212b 10",  # ANGSTROM SIGN -> Å
        "\u2126 5",  # OHM SIGN -> Ω
        "\u212a 300",  # KELVIN SIGN -> K
        "\u037e x",  # GREEK QUESTION MARK -> ;
        "\u1f71 - 2",  # GREEK SMALL LETTER ALPHA WITH OXIA
        "\u0958",  # DEVANAGARI LETTER QA (composition exclusion)
        "\ufb1d",  # HEBREW LETTER YOD WITH HIRIQ
        "\uf900",  # CJK COMPATIBILITY IDEOGRAPH
        "\u2329x\u232a",  # LEFT/RIGHT-POINTING ANGLE BRACKET -> CJK 〈/〉
        "\U0001d15e",  # MUSICAL SYMBOL HALF NOTE (SMP exclusion)
    ]
    for s in cases:
        nfc = ucd.normalize("NFC", s)
        nfd = ucd.normalize("NFD", s)
        assert nfc != s or nfd != s, s
        for alt in (s, nfd):
            if alt == nfc:
                continue
            tc = reader.tokenize(nfc)
            td = reader.tokenize(alt)
            sc = [(t.cls, t.canon, t.sign_after, t.left_operand, t.fullwidth_sep) for t in tc]
            sd = [(t.cls, t.canon, t.sign_after, t.left_operand, t.fullwidth_sep) for t in td]
            assert sc == sd, (s, alt, sc, sd)

    # Intentional content sensitivity stays intact (NFKC compatibility forms are NOT folded by NFC).
    assert [(t.cls.value, t.canon) for t in reader.tokenize("10²")] != [
        (t.cls.value, t.canon) for t in reader.tokenize("102")
    ]
    assert not passes(schema.Present(schema.Text("ℝ", 0)), "<p>R</p>")
    # Compatibility Jamo (`ㅇㅜㅓㄴ`) are not canonical Hangul Jamo and must not fold to `원`.
    assert not passes(schema.Present(schema.Text("원", 0)), "<p>ㅇㅜㅓㄴ</p>")


def test_nfc_nfd_invariance_across_scan_edges_lossless_spans_format_and_downstream_rules():
    """Verify canonical NFC/NFD equivalence across every reader and cell-stream phase:
    1. `recscan.sign_flags` preserves `Scan` edges (`opens`/`closes`/`soft`) on `<sup>`/`<sub>` before `±`
       and dashes in both NFC and NFD.
    2. `linescan` guards negative indices before indexing `self.src` at cell start.
    3. `fold.tokens_to_marked` composes NFD clusters so Hangul, barred combs, and accented+mark `format`
       tests pass.
    4. `linescan.nfc_mapped` trims common prefix/suffix so non-letter bases followed by reordered combining
       marks emit disjoint, lossless `(lo, hi)` spans without duplicating characters.
    5. Downstream `.text` checks (`_number_letters_seam`, `role_change`, `merge_role`, `phrase_script_edges`,
       `_settle_line_end_shy`, `_nary_and_group_only_marks`, `_charge_base`, `_cjk_cjk`, `_cjk_latin`) give
       identical verdicts on NFC and NFD."""
    from omni_parse_bench.chain.cell_build import spacing
    from omni_parse_bench.reading import reader, ucd
    from omni_parse_bench.reading.reader.linescan import nfc_mapped
    from omni_parse_bench.reading.reader.tags import EDGE, Scan
    from omni_parse_bench.scorers import unit_tests
    from omni_parse_bench.scorers.unit_tests.tests import Test
    from tests.laws.test_reader_gates import check_lossless

    def _pass(test_type: str, args: dict, html: str) -> bool:
        t = Test("t", "p", test_type, "html", "authored", frozenset(), args, {}, False)
        return unit_tests.score({"html": html}, [t])[0].result == "pass"

    # 1. sup/sub before ± and dashes keep Scan edges in both NFC and NFD
    for gold_text, html in [
        ("5.0 m² ±0.2", "<p>5.0 m<sup>2</sup> ± 0.2</p>"),
        ("σᵢ ± 1", "<p>σ<sub>i</sub> ± 1</p>"),
        ("5.0 é² ±0.2", "<p>5.0 é<sup>2</sup> ± 0.2</p>"),
        ("café¹ – 4 –", "<p>café<sup>1</sup> – 4 –</p>"),
    ]:
        args = {"content": {"text": gold_text, "max_diffs": 0}}
        assert _pass("present", args, html), (gold_text, html)
        assert _pass("present", args, ucd.normalize("NFD", html)), (gold_text, html)

    # 2. Negative index guard on self.src[-1] at start of cell
    nfc_td = "<table><tr><td><sup>a</sup> café $\\alpha$</td></tr></table>"
    nfd_td = ucd.normalize("NFD", nfc_td)
    assert [t.opt_mark for t in reader.read(nfc_td).tokens if t.text.strip()] == [
        t.opt_mark for t in reader.read(nfd_td).tokens if t.text.strip()
    ]

    # 3. format_marks on NFD Hangul, accented word + glued superscript mark, and barred Hangul combs
    for before, span, after, html in [
        ("가격 ", "원화", " 기준", "<p>가격 <b>원화</b> 기준</p>"),
        ("the ", "café", " near", "<p>the <b>café</b><sup>1</sup> near</p>"),
        ("lead ", "가나다 ê", " nonbold", "<p>lead <b>|가|나|다| ê</b> nonbold</p>"),
    ]:
        args = {
            "before": {"text": before},
            "span": {"text": span},
            "after": {"text": after},
            "marks": {"value": {"bold": True}},
        }
        assert _pass("format", args, html), html
        assert _pass("format", args, ucd.normalize("NFD", html)), html

    # 4. NFD Hangul combs (present) and Scan edges fenced on both sides in nfc_mapped
    for html in ["<p>가 나 다</p>", "<p>|가|나|다|</p>", "<p><b>|가|나|다| é\u0302</b> nonbold</p>"]:
        assert _pass("present", {"content": {"text": "가나다", "max_diffs": 0}}, html)
        assert _pass(
            "present",
            {"content": {"text": "가나다", "max_diffs": 0}},
            ucd.normalize("NFD", html),
        )

    sc = Scan(f"a{EDGE}1{EDGE}\u0300\u0323", frozenset(), frozenset({1}), frozenset({3}))
    mapped = nfc_mapped(sc, sc.soft, sc.opens, sc.closes)
    assert mapped is not None
    _, nfc_src, _ = mapped
    assert [e for e, r in enumerate(nfc_src) if r in sc.closes] == [3]

    # 5. Lossless, disjoint, monotonic spans on non-letter bases + reordered combining marks
    lossless_cases = [
        "1\u0300\u0323",
        "123\u0300\u0323 4",
        "a \u0300\u0323b",
        "[1]\u0300\u0323",
        "[x]\u0300\u0323",
        "10²\u0300\u0323",
        "¼\u0300\u0323",
        "foo†\u0300\u0323",
        ".....\u0300\u0323",
    ]
    for raw in lossless_cases:
        html = f"<p>{raw}</p>"
        doc = reader.read(html)
        check_lossless(doc, html)
        assert doc.text == raw, (raw, doc.text)
    # Enclosed numeral + reordered marks: no duplicated base/marks and valid monotonic spans
    enc_doc = reader.read("<p>⑴\u0300\u0323</p>")
    assert enc_doc.text == "(⑴\u0300\u0323", enc_doc.text
    assert all(t.end > t.start for t in enc_doc.tokens), enc_doc.tokens
    assert enc_doc.text.count("⑴") == 1

    # 6. Downstream NFD present equivalence across spacing, roles, words, lineends, recscan, segwrite
    downstream_cases = [
        ({"content": {"text": "が10", "max_diffs": 0}}, "<p>が 10</p>"),
        ({"content": {"text": "5café", "max_diffs": 1}}, "<p>5 café</p>"),
        ({"content": {"text": "がA-12b", "max_diffs": 0}}, "<p>が A-12b</p>"),
        ({"content": {"text": "ก", "max_diffs": 0}}, "<p>がก</p>"),
        ({"content": {"text": "cafébar", "max_diffs": 0}}, "<p>café\u00ad<br>bar</p>"),
        ({"content": {"text": "1/é²", "max_diffs": 0}}, "<p>1/(é<sup>2</sup>)</p>"),
        ({"content": {"text": "é²⁺", "max_diffs": 0, "exact_case": True}}, "<p>é<sup>2+</sup></p>"),
    ]
    for args, html in downstream_cases:
        nfd_html = ucd.normalize("NFD", html)
        assert nfd_html != html, html
        assert _pass("present", args, html), (args, html)
        assert _pass("present", args, nfd_html), (args, nfd_html)

    # 7. _cjk_cjk and _cjk_latin parity on NFD kana and accented Latin
    for s, fn in [("が は", spacing._cjk_cjk), ("café 日", spacing._cjk_latin)]:
        tc = reader.tokenize(ucd.normalize("NFC", s))
        td = reader.tokenize(ucd.normalize("NFD", s))
        assert fn(tc, 1) is True
        assert fn(td, 1) is True
