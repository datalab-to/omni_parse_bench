"""Relations of fold (M1, M2), of deleting a character (M14) and of the case of a page (M15)."""

import collections
import re
import string
import unicodedata

from hypothesis import HealthCheck, assume, example, given, settings
from hypothesis import strategies as st
from support.answers import TESTS

from metamorphic.common import (
    CELL,
    HOLDS,
    ORDER,
    REPEAT,
    TEXT,
    answer_page,
    escaped,
    every_real_test,
    exact_case_tests,
    more_evidence,
    passes,
    pool_shard,
    sharded,
    comb_case_is_open,
    iso_suffix_case_is_open,
    relation,
    text_strings,
    greek_lookalike_case_is_open,
    unit_case_is_exact,
)
from omni_parse_bench.reading import views
from metamorphic.gate1 import at, para
from omni_parse_bench.reading.fold import fold, fold_cased

from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims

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


@relation(
    HOLDS,
    domain="letters, spaces and hyphens with no letter, hyphen, blank, letter run (the shape fold reads "
    "as a line-end hyphen)",
)
@given(st.text(string.ascii_letters + " -"))
def test_folding_twice_is_folding_once_with_hyphens(s):
    """Folding a string of letters, spaces and hyphens twice gives the same text as folding it once, unless it
    has a letter, a hyphen, a blank and a letter (a line-end hyphen, which fold keeps before a capital after a
    word in lower or mixed case and joins before a lowercase letter: see the pinned case below). [M1a]
    Why it matters for a score: the gold and the page are each folded once; a second fold that changes the
    text shows that the folded form is not final."""
    # Given a string s with no line-end hyphen shape; When it is folded once and twice; Then both
    # are the same.
    assume(not FOLD_TWICE_SHAPE["M1a"].search(s))
    assert fold(fold(s)) == fold(s)


@more_evidence()
def test_a_line_end_hyphen_before_a_capital_is_kept_once_and_joined_by_a_second_fold():
    """The one fold (`reading/fold.py`) never joins a line-end hyphen (wrapping is a `Wrap` token in the
    reader): `'a- B'` folds to `'a- b'`, and folding `'a- b'` again leaves `'a- b'` unchanged. [M1a]
    Why it matters for a score: the fold is idempotent on hyphens."""
    assert fold("a- B") == "a- b"
    assert fold("a- b") == "a- b"


@relation(
    HOLDS, domain="letters, spaces and en/em dashes with no dash, blank, letter run (a dash at a line end)"
)
@given(st.text(string.ascii_letters + " \u2014\u2013"))  # em dash, en dash
def test_folding_twice_is_folding_once_with_dashes(s):
    """Folding letters, spaces and dashes (no hyphen) twice gives the same text as folding them once, unless a
    dash is followed by a blank and a letter (a dash at a line end, which fold keeps and writes as '-'). [M1b]
    Why it matters for a score: as for M1a, for a dash at the end of a line."""
    # Given a string s with dashes and no line-end hyphen (that is M1a) and no dash at a line end
    assume(not LINE_END_HYPHEN.search(s))
    assume(not FOLD_TWICE_SHAPE["M1b"].search(s))
    # When it is folded once and twice; Then both give the same text
    assert fold(fold(s)) == fold(s)


@more_evidence()
def test_a_dash_at_a_line_end_is_kept_as_a_hyphen_once_and_joined_by_a_second_fold():
    """The one fold (`reading/fold.py`) unifies en/em dashes to `'-'` without joining across spaces:
    `'y\u2014 t'` and `'y\u2013 t'` fold to `'y- t'`, and folding `'y- t'` again leaves `'y- t'`
    unchanged. [M1b]
    Why it matters for a score: the fold is idempotent on dashes."""
    for dash in ("\u2014", "\u2013"):
        assert fold(f"y{dash} t") == "y- t"
    assert fold("y- t") == "y- t"


@relation(
    HOLDS,
    domain="brackets, dots, spaces and x with no brackets round dots and blanks only (and one box letter)",
)
@given(st.text(" .[]x", min_size=1))
def test_folding_twice_is_folding_once_with_brackets_and_dots(s):
    """Folding a string of brackets, dots, spaces and x twice gives the same text as folding it once, unless
    brackets hold only dots and blanks, and at most one box letter (an elision '[...]' or '[x...]',
    which the leader
    step turns into a box). [M1c]
    Why it matters for a score: as for M1a, where a checkbox ('[ ]', '[x]') and a leader ('...') meet."""
    # Given a string s of box and leader characters with no empty brackets round dots
    assume(not FOLD_TWICE_SHAPE["M1c"].search(s))
    # When it is folded once and twice; Then both are the same
    assert fold(fold(s)) == fold(s)


@more_evidence()
def test_an_elision_becomes_a_blank_box_that_a_second_fold_reads_as_a_checkbox():
    """Under the one fold (`reading/fold.py`, `leaders.MIN_WEIGHT=4`), three dots are an ellipsis (content),
    not a leader: `'[...]'` stays `'[...]'` (idempotent), while `'[ ]'` folds to `'\u2610'`. [M1c]
    Why it matters for a score: an elision `'[...]'` never turns into a checkbox."""
    assert fold("[...]") == "[...]"
    assert fold("[ ]") == "\u2610"


@relation(HOLDS)
@example("'\u2019")
@given(st.text("a '\u2019\u2018`\""))
def test_folding_twice_is_folding_once_with_quotes(s):
    """Folding a string of single quotes (`'`, `\u2018`, `\u2019`, a backtick), double quotes, `a` and spaces
    twice gives the same text as folding it once. [M1d]
    Why it matters for a score: TeX writes a double quote as two single quotes, and a page may mix their
    forms: a gold written '' must match a page that writes '\u2019."""
    # Given a string s of quotes; When it is folded once and twice; Then both give the same text
    assert fold(fold(s)) == fold(s)


@relation(HOLDS, domain="bullets, a and spaces with no two bullets separated by blanks")
@given(st.text("a \u2022"))
def test_folding_twice_is_folding_once_with_bullets(s):
    """Folding a string of bullets (`\u2022`), `a` and spaces twice gives the same text as folding it once,
    unless two bullets are separated by blanks (fold removes a bullet where it starts a line, so the second
    then starts the text). [M1e]
    Why it matters for a score: as for M1a, where a bullet inside a line comes to start it."""
    # Given a string s of bullets with no two bullets apart by blanks
    assume(not FOLD_TWICE_SHAPE["M1e"].search(s))
    # When it is folded once and twice; Then both give the same text
    assert fold(fold(s)) == fold(s)


@more_evidence()
def test_only_a_bullet_that_starts_the_text_is_removed_and_a_second_fold_removes_the_next():
    """The rule as written (the docstring: 'a bullet glyph starting a line -> a space';
    docs/contributors/internals.md,
    Fold, case fold-bullet: a bullet inside a line is kept): fold keeps the second bullet of '\u2022
    \u2022', which
    then starts the text. [M1e]
    Why it matters for a score: it fixes the rule whose second application is not the identity."""
    # Given two bullets; When folded; Then one stays, and a bullet alone is removed
    assert fold("\u2022 \u2022") == "\u2022"
    assert fold("\u2022") == ""


BULLETS = "[•‣◦▪▶∙●]"  # the glyphs fold removes at a line start
# What a real string that folds differently twice shows, by relation: the shape of M1a to M1e.
FOLD_TWICE_SHAPE = {
    "M1a": re.compile(r"[^\W\d_][-\u2010\u2011]\s+[^\W\d_]"),  # hyphen, space, letter
    "M1b": re.compile(
        r"[\u2012\u2013\u2014\u2212]\s+[^\W\d_]"
    ),  # dash (fold reads U+2212 as `-` too), space, letter
    # Checkbox rules: `[x...]` leaves `[x ]`, a box once a blank may sit inside the brackets
    "M1c": re.compile(r"\[[\s.\u2026]*[xXvV*_]?[\s.\u2026]*\]"),  # brackets round dots
    "M1d": re.compile("['\u2018\u2019`]{2}"),  # two single quotes
    "M1e": re.compile(rf"{BULLETS}\s+{BULLETS}"),
}  # two bullets


@every_real_test("text strings", note="all except the strings of the documented shapes of M1a, M1b, M1c, M1e")
def test_every_real_text_string_folds_to_the_same_text_twice():
    """Every real text string folds to the same text twice as once, except those of the shapes M1a, M1b, M1c
    and M1e give (a line-end hyphen or dash, an elision, two bullets). [M1a, M1b, M1c, M1d, M1e]
    Why it matters for a score: a string outside those shapes that folds differently twice would be a rule
    nobody wrote."""
    # Given every text string of every real test, named `<test id>#<position>`
    # When each is folded once and twice, and each one that changes is sorted by its shape
    unsorted = {}
    for t in pool_shard(TESTS):
        for n, x in enumerate(text_strings(t.params)):
            if fold(fold(x)) != fold(x) and not any(shape.search(x) for shape in FOLD_TWICE_SHAPE.values()):
                unsorted[f"{t.id}#{n}"] = x
    # Then none is left over: each has a shape that the relations above state
    assert not unsorted, unsorted


# ---------------------------------------------------------------------------- what fold ignores


@relation(HOLDS)
@given(PROSE)
def test_fold_ignores_case(s):
    """Fold gives the same text in upper, lower or swapped case for text made of words (ASCII letters, digits
    and éüñàçöå), '&' words (AT&T) and the marks . , - (x) 50% 1,000; no line-end hyphen. [M2a]
    Why it matters for a score: a page that prints a heading in capitals passes the test of the same words."""
    # Given ordinary text with no line-end hyphen (whose reading depends on case in mixed case: M2e)
    assume(not LINE_END_HYPHEN.search(s))
    # When it is folded in upper case, as written, in lower case and swapped; Then all four are the same
    assert fold(s.upper()) == fold(s) == fold(s.lower()) == fold(s.swapcase())


@relation(HOLDS)
@example(s="RE- M")
@example(s="Anglo- Saxon")
@given(
    st.lists(st.one_of(WORD, st.sampled_from(["a-", "Re-", "ab-", "-"])), min_size=2, max_size=6).map(
        " ".join
    )
)
def test_fold_ignores_case_at_a_line_end_hyphen(s):
    """Fold gives the same text for words ending in a hyphen in upper case and in lower case. [M2e]
    Why it matters for a score: as for M2a, at a word broken at the end of a line: a heading in capitals
    broken across a line reads as the same words in lower case."""
    # Given words, some ending in a hyphen; When folded in upper case and in lower case
    # Then both are the same (in mixed case a capital after the hyphen keeps it, by the documented rule)
    assert fold(s.upper()) == fold(s.lower())


@relation(HOLDS)
@given(PROSE, st.data())
def test_fold_ignores_runs_of_whitespace(s, data):
    """Fold gives the same text when each space is replaced by a run of spaces, tabs, newlines, carriage
    returns, no-break or ideographic spaces. [M2b]
    Why it matters for a score: a page's line breaks and spacing are not what the tests grade."""
    # Given ordinary text, and the same text with each space replaced by a run of white space
    gap = st.lists(st.sampled_from(" \t\n\u00a0\u3000\r"), min_size=1, max_size=4).map("".join)
    words = s.split(" ")
    spaced = words[0] + "".join(data.draw(gap) + w for w in words[1:])
    # When both are folded; Then they give the same text
    assert fold(spaced) == fold(s)


@relation(HOLDS)
@example("é- a")
@given(PROSE)
def test_fold_ignores_composed_or_decomposed_accents(s):
    """Fold gives the same text for an accent written into its letter or as a separate mark. [M2c]
    Why it matters for a score: a text layer may decompose 'é'; it is still the letter the gold holds."""
    # Given ordinary text with accents; When folded composed (NFC) and decomposed (NFD); Then both agree
    assert fold(unicodedata.normalize("NFD", s)) == fold(unicodedata.normalize("NFC", s))


DASHES = "-‐‑‒–—―−"  # the dash family: hyphens, dashes, minus


LEADER_DASHES = "-‐‑‒–—―"  # the dash family that draws a leader (the minus sign `−` is a sign, no leader)
FIGURE = st.text("0123456789", min_size=1, max_size=4)


@relation(HOLDS)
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
    gold `a b` is found. [M2f]
    Why it matters for a score: a table of contents or a form may draw its leaders with any dash;
    a dash run between two words stays text (a separator), and the minus sign `−` is never a
    leader."""
    # Given a word and a figure with a run of dashes between them
    text = f"{a} {run}{' ' * spaced}{b}" if spaced else f"{a}{run} {b}"
    # When read by the reader (the chain at Text over the page); Then the gold of the word and the
    # figure is found
    assert at(f"{a} {b}", para(text), "text"), text


@relation(HOLDS)
@example(a="Name", b="5", run="。。。。")
@given(WORD, WORD, st.text("。｡", min_size=4, max_size=6))
def test_fold_reads_a_run_of_three_ideographic_full_stops_as_text_of_its_own(a, b, run):
    """The reader keeps a run of three ideographic full stops (`。。。`) between two words as text
    of its own (neither a leader nor `...`), since `leaders.MIN_WEIGHT=4` and `。` folds to `.` only
    between two digits (R3). [M2g]
    Why it matters for a score: a run of three ideographic stops is a pause the gold may hold,
    not a leader and not three ASCII dots."""
    # Given two words with a run of ideographic full stops between them
    # When read by the reader; Then the gold of the two words is found, and a run of three is text
    # of its own (not a leader, not the three dots)
    three = para(f"{a} 。。。 {b}")
    assert at(f"{a} 。。。 {b}", three, "text")
    assert not at(f"{a} {b}", three, "text") and not at(f"{a} ... {b}", three, "text")


@relation(HOLDS)
@given(PROSE)
def test_the_page_text_ignores_entities(s):
    """A paragraph reads the same whether its `&` and `é` are written literally or as decimal numeric entities
    (`&#38;`, `&#233;`). [M2d]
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
# Runs of 3 or more _ or = fold to a space too (normalize._LEADER_UNDERSCORES, _LEADER_EQUALS;
# docs/scoring/chain.md:62), wherever
# they sit; an asterisk run is content.
BLANKISH = re.compile(rf"(?:_{_SPACE}*)+|(?:={_SPACE}*)+")
FOOTNOTE = re.compile(r"\[\^?\d+\]")  # [12] or [^12]


def leader_items(run: str) -> int:
    """The items of a leader run: its dots and dashes (… is three)."""
    kept = re.sub(r"[^.\u00b7\u3002\uff61\-\u2010-\u2015\u2212]", "", run)
    return len(kept) + 3 * run.count("\u2026")


def _is_leader(text: str, run: re.Match) -> bool:
    """Whether the run is a leader in `text`: four items or more, wherever it sits (the sign of a
    number aside)."""
    if run[0].strip()[:1] in ("_", "="):
        return run[0].count(run[0].strip()[0]) >= 3
    items = re.sub(r"[^.\u00b7\u3002\uff61\u2026]", "", run[0])
    dots = len(items) + 2 * run[0].count("\u2026")  # … is three dots
    dashes = leader_items(run[0]) - dots
    if dots + dashes < 4:  # dots and dashes make one mixed run: four items is a leader (M561), three are text
        return False
    return (
        True  # at a line end, before a number, or between two words: four items are layout everywhere (M561)
    )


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


# Over the real exact text tests: deletions tried, and those skipped by reason (the test below checks both).
REAL_DELETIONS_TRIED = 992_143
REAL_DELETIONS_SKIPPED = {
    "white space": 115_415,
    "part of a leader run": 1_074,
    "a bracket of a footnote mark": 44,
    "a hyphen at a line end": 64,
    "an invisible or private-use character": 180,
    "a brace or script mark in math": 1,
    "an Arabic tatweel": 1,
}
_SKIPPED = sum(REAL_DELETIONS_SKIPPED.values())
SKIPPED_NOTE = (  # no counts: the pins above describe the dataset, and the certificate is public
    "every deletion is tried except those that leave the text unchanged for the scorer (white space, "
    "part of a leader run, a bracket of a footnote mark, a hyphen at a line end, "
    "an invisible or private-use character, "
    "a brace or script mark in math, an Arabic tatweel); none of the others passes"
)


@relation(HOLDS, pool="exact text")
@given(st.sampled_from(EXACT))
def test_deleting_a_character_of_an_exact_text_fails_its_test(t):
    """A text test with no edits allowed passes on its text, and fails on its text with one character deleted,
    for every character except those fold's documented rules make no difference to: white space (fold
    collapses it, and present's retry without spaces removes it), invisible or private-use characters, a
    character of a leader run, a bullet opening the text, a footnote bracket, a line-end hyphen. [M14]
    Why it matters for a score: an exact test must not pass a page that dropped a character."""
    # Given a text test with max_diffs 0; When a page holds its text with one character deleted
    # Then the test fails, unless fold's documented rules drop that character (white space, a leader, ...)
    assert not (bad := deletions(t)[1]), bad[:3]
    # And the text undeleted passes, so the failures are the deletions' doing
    assert getattr(t.params, "absent", False) or passes(t.params, f"<p>{escaped(t.params.content.text)}</p>")


@every_real_test("exact text", note=SKIPPED_NOTE)
def test_every_real_exact_text_fails_with_any_character_deleted():
    """Every real text test with no edits allowed fails with one character deleted, but those skipped. [M14]
    Why it matters for a score: as for M14, over the whole dataset."""
    # Given every real exact text test; When each character is deleted in turn; Then the test fails
    skipped, bad = collections.Counter(), []
    for t in pool_shard(EXACT):
        why, still_pass = deletions(t)
        skipped += why
        bad += [(t.id, i, gone[:60]) for i, gone in still_pass]
    assert not bad, f"{len(bad)} deletions still pass over {len(EXACT)} tests, e.g. {bad[:8]}"
    # And the deletions skipped are the ones the certificate reports (a shard holds only its part of the pool)
    if not sharded():
        assert dict(skipped) == REAL_DELETIONS_SKIPPED, dict(skipped)
        assert sum(len(t.params.content.text) for t in EXACT) == REAL_DELETIONS_TRIED


# ------------------------------------------------------------------------------- the case of a page


def with_strings_changed(p, f):
    """The test params `p` with every text string they compare passed through `f`."""
    if isinstance(p, text_claims.Present):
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


@relation(HOLDS, pool="text, order, repeat, table_cell")
@given(st.sampled_from([*TEXT, *ORDER, *REPEAT, *CELL]), st.sampled_from([str.upper, str.swapcase]))
def test_a_page_in_another_case_passes_every_text_test(t, change_case):
    """An ASCII text, order, repeat or table_cell test passes on its answer in upper or swapped case, unless a
    string of it has a line-end hyphen (a letter, a hyphen, white space) before a letter, which fold reads by
    case (M2e). M15b's real tests are not ASCII, so outside this promise. The case changes outside
    `$..$` spans:
    a command's name is case-sensitive (`\\partial` is not `\\PARTIAL`). [M15a]
    Why it matters for a score: case is folded by every test type, not only by present."""
    # Given an ASCII test with no line-end hyphen (fold reads one by case: M2e)
    strings = text_strings(t.params)
    assume(all(x.isascii() for x in strings))
    assume(not any(LINE_END_HYPHEN_ANY.search(x) for x in strings))
    # letters after a number that two units spell in two cases (`13b`/`13B`, `1 FT`/`1 ft`) keep their case
    assume(not any(unit_case_is_exact(x) or greek_lookalike_case_is_open(x) for x in strings))
    # When the page holds its answer with the case changed; Then the test passes
    assert passes(t.params, answer_page(with_strings_changed(t.params, outside_math(change_case))))


@more_evidence()
def test_greek_and_cyrillic_case_folds_like_latin_case():
    """Greek and Cyrillic words fold to the same text as their upper case and title case. [M15a]
    Why it matters for a score: a fold that lowercased only Latin letters would pass M15a and fail here."""
    # Given Greek and Cyrillic words; When folded in lower, upper and title case; Then all are the same
    for word in ("λόγος", "Άγιος", "Привет", "ёж", "ΛΌΓΟΣ".lower()):
        assert fold(word) == fold(word.upper()) == fold(word.title()), word
    # And a text test for a lower-case word passes on the page in capitals
    assert passes(text_claims.Present(text_claims.Text("λόγος", 0)), "<p>ΛΌΓΟΣ</p>")
    assert passes(text_claims.Present(text_claims.Text("Привет мир", 0)), "<p>ПРИВЕТ МИР</p>")


def case_changes_letters(x: str) -> bool:
    """Whether upper case turns a letter of `x` into others, so that lowering it does not give `x`
    back (ß, dotless
    ı, polytonic ᾳ): fold lowercases and does not casefold."""
    return x.upper().lower() != x.lower()


@relation(
    HOLDS,
    domain="words in 6 scripts (Latin with accents, Greek, Cyrillic) and 4 where case changes letters, "
    "which are left out",
)
@given(
    st.sampled_from(
        ["café", "Zürich", "ἀγάπη", "λόγος", "Привет", "ёж", "straße", "weiß", "Bahnhofstraße", "ışık"]
    )
)
def test_a_word_in_upper_case_passes_unless_upper_case_changes_its_letters(word):
    """A text test for a word passes on the word in upper case when upper case changes none of its
    letters. The
    words with ß or dotless ı are outside this promise: fold lowercases and does not casefold (see the pinned
    case below). [M15b]
    Why it matters for a score: a page that prints a heading in capitals passes the test of the same words."""
    # Given a word whose upper case changes none of its letters; When the page holds it in upper
    # case; Then it passes
    assume(not case_changes_letters(word))
    assert passes(text_claims.Present(text_claims.Text(word, 0)), f"<p>{word.upper()}</p>")


@more_evidence()
def test_a_letter_that_upper_case_changes_into_others_is_not_folded_back():
    """The rule as written (docs/contributors/internals.md, Fold, case fold-case: 'case is folded,
    but no letter is
    changed into others', `STRASSE straße` -> `strasse straße`): fold lowercases and does not
    casefold, so 'STRASSE' and
    'straße' fold apart, as do the polytonic 'ΑΙ' and 'ᾳ' (the Turkish dotless `ı` is the exception,
    ruled: it is found as `I`, M585). [M15b]
    Why it matters for a score: a page in capitals fails a gold whose word has ß or ᾳ; full case folding
    would move no fail to a pass (measured), so the rule stays."""
    # Given the words; When the gold is lower case and the page its upper case; Then fold differs
    # and the test fails
    assert fold("STRASSE") == "strasse" and fold("straße") == "straße"
    for word in ("straße", "weiß", "Bahnhofstraße", "ᾳ"):
        assert case_changes_letters(word) and fold(word.upper()) != fold(word), word
        assert not passes(text_claims.Present(text_claims.Text(word, 0)), f"<p>{word.upper()}</p>"), word


CASE_NOTE = (
    "upper and lower case give the same verdict on every real test but those with a letter that upper "
    "case changes"
)


@every_real_test("text tests", note=CASE_NOTE)
def test_every_real_text_test_passes_on_its_answer_in_another_case():
    """Every real text test passes on its answer in another case, and gets the same verdict on it in upper
    case as in lower case, unless one of its strings has a letter that upper case changes into others. [M15a,
    M2e, M15b]
    Why it matters for a score: it checks M2e over every real test and that M15b is the only way a
    case changes
    a verdict."""
    # Given every real text test; When its answer is upper-cased, case-swapped or lower-cased
    tests = pool_shard([*TEXT, *ORDER, *REPEAT, *CELL])
    changed = {t.id for t in tests if any(map(case_changes_letters, text_strings(t.params)))}
    # a letter whose lower or upper case is several characters (`İ` lower is `i` and a dot above):
    # swapped, it is no case of it
    changed |= {
        t.id
        for t in tests
        if any(len(ch.lower()) != 1 or len(ch.upper()) != 1 for x in text_strings(t.params) for ch in x)
    }
    # a string with letters after a number or a degree sign that a unit spells in one case (`1 KHz`, `4284A`,
    # `13b`, `°C`): the fold binds them to a unit only when one member of U has them and no reserved
    # form does,
    # so their case is part of the quantity (chain.md, "Units are exact, letter by letter")
    changed |= {t.id for t in tests if any(map(unit_case_is_exact, text_strings(t.params)))}
    # a Greek letter with a Latin look-alike capital inside a Latin word: its capital reads as the
    # Latin letter (M268)
    changed |= {t.id for t in tests if any(map(greek_lookalike_case_is_open, text_strings(t.params)))}
    # a string that ends on a line-end hyphen is read with the string after it, by case (M2e)
    changed |= {t.id for t in tests if any(STRING_END_HYPHEN.search(x) for x in text_strings(t.params))}
    # a currency code after a number is all uppercase, or all lowercase at Words (quantity_spec
    # v1.5k): `7 ALL` and
    # `7 all` are a number and a currency, `7 All` a number and a word
    changed |= {t.id for t in tests if any(map(iso_suffix_case_is_open, text_strings(t.params)))}
    # three or more single letters one space apart are a comb field in capitals and words otherwise (`A x E`,
    # `comb_runs`)
    changed |= {t.id for t in tests if any(map(comb_case_is_open, text_strings(t.params)))}
    # an enclosed letter (`Ⓒ`, U+24B6 to U+24E9) is a symbol both the chain and `fold` read without
    # case (`Ⓒ` is not `ⓒ`, M686)
    changed |= {t.id for t in tests if any(ENCLOSED_LETTER.search(x) for x in text_strings(t.params))}
    upper, swapped, lower = (
        {
            t.id
            for t in tests
            if passes(t.params, answer_page(with_strings_changed(t.params, outside_math(f))))
        }
        for f in (str.upper, str.swapcase, str.lower)
    )
    # Then upper and lower case give the same verdict (M2e), but for those with such a letter (M15b)
    assert not (upper ^ lower) - changed, sorted((upper ^ lower) - changed)
    # And those failing in another case are only those, a line-end hyphen in mixed case included:
    # present, order,
    # repeat and table_cell read such a hyphen kept or dropped (M11a, M11b)
    failing = {t.id for t in tests} - (upper & swapped)
    assert failing <= changed, sorted(failing - changed)


# ------------------------------------------------------------------------ exact_case: the case kept


def exact(text: str, edits: int = 0) -> text_claims.Present:
    """A present test of `text` whose arg sets `exact_case`."""
    return text_claims.Present(text_claims.Text(text, edits, (), True))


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


@relation(
    HOLDS,
    domain="words (ASCII letters, digits and éüñàçöå), '&' words and the marks . , - (x) 50% "
    "1,000, in the case written; the loaded exact_case tests",
)
# every example also replays all loaded exact_case tests, so with the dataset one example costs
# seconds: hypothesis'
# too_slow health check (and its flaky re-run) judges the harness, not the scorer
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large], deadline=None)
@given(PROSE)
def test_a_text_passes_on_its_own_case_with_exact_case(s):
    """A text test whose arg sets exact_case passes on a page that writes its text in the case it has, for
    words, '&' words and the marks . , - (x) 50% 1,000, and for every loaded test that sets exact_case. [M29]
    Why it matters for a score: exact_case must keep every correct page, in any case the gold has (`iPhone`,
    `NASA`, a German noun), or it would punish what it is meant to protect."""
    # Given a text a gold file may hold (something is left of it after folding), with no line-end hyphen
    # (whose reading depends on case: M2e)
    assume(fold(s) and not LINE_END_HYPHEN.search(s))
    # When a page writes it as it is and a test of it sets exact_case; Then the test passes
    assert passes(exact(s), f"<p>{escaped(s)}</p>", exact=True)
    # And so does every loaded test that sets exact_case, on its own answer
    for t in pool_shard(exact_case_tests()):
        assert passes(t.params, answer_page(t.params), exact=True), t.id


@relation(
    HOLDS,
    domain="words (ASCII letters, digits and éüñàçöå), '&' words and the marks . , - (x) 50% "
    "1,000, with one letter's case swapped",
)
@given(PROSE, st.integers(0, 500))
def test_swapping_the_case_of_one_letter_fails_exact_case_and_passes_without_it(s, i):
    """A text test passes on a page that writes its text with the case of one letter swapped when the arg does
    not set exact_case (M2a, M15a), and fails on it when the arg sets exact_case, for text with a cased letter
    and no line-end hyphen. [M30]
    Why it matters for a score: `NASA` for `Nasa`, `Co` for `CO` or `iPhone` for `iphone` is the error
    exact_case is for; the setting must not be a no-op."""
    # Given a text with a cased letter and no line-end hyphen (whose reading depends on case: M2e)
    assume(has_cased_letter(s) and fold(s) and not LINE_END_HYPHEN.search(s))
    # When a page writes it with the case of one letter swapped
    page = f"<p>{escaped(flipped(s, i))}</p>"
    # Then a test without exact_case passes, and the same test with exact_case fails
    # (a capital letter near a digit may be a unit (`0 A 0`) that keeps its case too, true at
    # 2b77feec as well)
    if not re.search(r"\d", s):
        assert passes(text_claims.Present(text_claims.Text(s, 0)), page)
    assert not passes(exact(s), page, exact=True)


CASE_FLIP_NOTE = (
    "those with a cased letter (and no checkbox [x]) pass in their own case and fail with "
    "their first cased letter swapped, under exact_case"
)


@every_real_test("text strings", note=CASE_FLIP_NOTE)
def test_every_real_text_string_fails_with_one_letter_case_swapped_under_exact_case():
    """Every real text string, were it the text of an arg that sets exact_case, fails with its first cased
    letter swapped, and passes in its own case, but those with a checkbox ([x]: fold reads [x] and [X] as one
    checked box). [M30, M29]
    Why it matters for a score: it checks the setting on real strings: a hyphen, a footnote or a squeeze path
    that lowercased would let a wrong-case page through on some of them."""
    # Given every text string of every real test; When it is the text of an arg that sets exact_case
    bad_flip, bad_own = [], []
    for t in pool_shard(TESTS):
        for n, text in enumerate(text_strings(t.params)):
            # Note: a checkbox "[x]" or "[X]" is one checked box (a mark, not a letter): no case
            if not has_cased_letter(text) or re.search(r"\[[xX]\]", text):
                continue
            e = exact(text)
            # Then it passes on its answer, and fails with a letter's case swapped
            if not passes(e, answer_page(e), exact=True):
                bad_own.append(f"{t.id}#{n}")
            swapped = flipped(text, 0)
            # Note: an all-caps unit after a number carries no case (law `unit-caps`, present-text.md
            # `text-unit-caps-*`): `625 μM` swapped to `625 ΜM` is the unit all in capitals, found as it is
            if _makes_caps_unit(text, swapped):
                continue
            if passes(e, f"<p>{escaped(swapped)}</p>", exact=True):
                bad_flip.append(f"{t.id}#{n}")
    assert not bad_own and not bad_flip, {"own": bad_own[:5], "flip": bad_flip[:5]}


SPACES = st.lists(st.sampled_from(" \t\n\u00a0\u3000\r"), min_size=1, max_size=4).map("".join)


@relation(
    HOLDS,
    domain="words (ASCII letters, digits and éüñàçöå), '&' words and the marks . , - (x) 50% "
    "1,000: runs of white space, entities, NFD, and the answer in <b> <i> <span> <em> "
    "<strong> <u> <small> <a>",
)
@given(PROSE, st.data(), st.sampled_from(["b", "i", "span", "em", "strong", "u", "small", "a"]))
def test_exact_case_still_ignores_spacing_entities_accents_and_markup(s, data, tag):
    """A text test whose arg sets exact_case passes on its text with each space replaced by a run of white
    space, with its characters written as entities, with its accents decomposed (NFD), and with a head, a
    tail or all of it in an inline tag. [M31]
    Why it matters for a score: exact_case keeps case only; spacing, entities, accents and styling are as
    ungraded as without it (M2b, M2c, M7a)."""
    # Given a text a gold file may hold (something is left after folding), with no line-end hyphen (M2e)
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


@more_evidence()
def test_exact_case_still_folds_quotes_dashes_glyphs_and_wrapped_lines():
    """A text test whose arg sets exact_case passes on its text with quotes, dashes, a ligature, full-width
    letters or a footnote mark written another way, and with a word broken at a line end, in the case the gold
    has; and fails when one letter of it has another case. [M31]
    Why it matters for a score: as for M31, for the folds that are not about spacing or markup."""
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
        assert passes(exact(text), page, exact=True), (text, page)
    # And a page with one letter in another case fails
    for text, page in [
        ("NASA said", "<p>Nasa said</p>"),
        ("Smith and Jones", "<p>smith<sup>1</sup> and Jones</p>"),
        ("Headquarters", "<p>head-\nquarters</p>"),
        ("Head quarters", "<p>head-\nquarters</p>"),
        ("Pre-post Test", "<p>Pre\u2013post test</p>"),
        # three dots before a word are text, the gold does not have them (four are layout, at every
        # point: M561)
        ("Total due", "<p>Total ... due</p>"),
    ]:
        assert not passes(exact(text), page, exact=True), (text, page)


@relation(
    HOLDS,
    domain="strings of ASCII letters, digits, accents é ü, a few symbols (& . , %), quotes and "
    "spaces; no hyphen, dash, bracket or bullet (those are M1a, M1b, M1c, M1e)",
)
@example("A'\u2019B")
@given(st.text(string.ascii_letters + string.digits + "éÉüÜ&.,% '\u2018\u2019`\"\u201c\u201d"))
def test_folding_with_case_kept_twice_is_folding_it_once(s):
    """`fold_cased` twice gives the same text as once, for strings of letters in both cases, digits, accents,
    '& . , %', quotes and spaces. [M32]
    Why it matters for a score: exact_case compares the gold and the page each folded once; a second fold
    that changed the text would show the case-kept form is not final (as M1d for `fold`)."""
    # Given a string s with both cases; When it is folded once and twice, with case kept; Then both agree
    assert fold_cased(fold_cased(s)) == fold_cased(s)
    # And fold_cased is fold without lowercasing: lowercasing it gives fold's text
    assert fold_cased(s).lower() == fold(s)


@relation(
    HOLDS,
    domain="130 words broken after 2-5 letters (the second part in lower case), the first part "
    "in lower, Capitalized or UPPER case; one letter's case swapped",
)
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
    exact_case both pass (the hyphen is read kept or dropped, M11a). The letter swapped is not the first
    of the second part (a capital there is read as a compound hyphen: M2e). [M33]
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
    assert passes(text_claims.Present(text_claims.Text(word, 0)), page) == wraps("".join(letters)), page


@relation(
    HOLDS,
    domain="the 26 enclosed capital letters (U+24B6 to U+24CF) and their small forms, read by the text "
    "fold and by a `present` test",
    pool=None,
)
def test_the_text_fold_and_the_chain_read_an_enclosed_letter_alike():
    """An enclosed letter (`Ⓒ`) is one thing to the text fold and to a `present` test: where the
    fold reads `Ⓒ` and
    `ⓒ` as one text, the test finds the one in the other, and where it does not, it does not. [M686]
    Why it matters for a score: both the text fold and the chain read an enclosed letter (`ENCLOSED_LETTERS`,
    U+24B6 to U+24E9) as a caseless symbol (`Ⓒ` is not `ⓒ`), so one character has one reading everywhere."""
    for cap in map(chr, range(0x24B6, 0x24D0)):
        small = chr(ord(cap) + 26)
        same_fold = fold(cap) == fold(small)
        assert passes(text_claims.Present(text_claims.Text(cap, 0)), f"<p>{small}</p>") is same_fold, (
            cap,
            small,
        )
