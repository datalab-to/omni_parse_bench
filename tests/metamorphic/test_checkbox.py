"""Relations of checkboxes, from the checkbox rules: a box's state is indivisible (M256), a box
in any form is the box (M259), a tick is not a cross (M260), what is no box (M261, M262), a lone X
or × where the gold
has a box (M263), and a bracketed footnote mark after a space (M264). The glyph spellings of M91 and
M92 are in
`test_text_matching`."""

import html as _html
import re
import string

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import (
    CELL,
    HOLDS,
    ORDER,
    REPEAT,
    TEXT,
    answer_page,
    escaped,
    every_real_test,
    more_evidence,
    passes,
    relation,
    text_strings,
)
from omni_parse_bench.scorers.unit_tests import repeat, table_cells, text_claims
from support.shard import pool_shard, sharded

# the glyphs a box is written with that are never a list bullet: they can sit at the start of a line
UNAMBIGUOUS_CHECKED = "☑☒✓✔✗✘"
UNAMBIGUOUS_UNCHECKED = "☐□"
BOX_GLYPH = re.compile(f"[{UNAMBIGUOUS_CHECKED}{UNAMBIGUOUS_UNCHECKED}]")
TICKS, CROSSES = "✓✔✅", "✗✘✕✖☓❌"
CHECKED_FORMS = ["☒", "☑", "⬛", "▣", "🗹", "[x]", "[X]", "[v]", "[ x ]", "[☑]", "✔️"]
UNCHECKED_FORMS = ["☐", "□", "▢", "◻", "⬜", "❑", "[ ]", "[]", "[_]", "[□]"]
# Words of four or more letters: a budget of three cannot delete one with its blank to go round a box
WORDS = st.text(string.ascii_lowercase, min_size=4, max_size=7)


def _flip(box: str) -> str:
    return "☐" if box in CHECKED_FORMS else "☒"


@st.composite
def answers(draw):
    """A gold of words and boxes with at least one box, as a list of tokens, and the index of one box."""
    words = draw(st.lists(WORDS, min_size=2, max_size=4, unique=True))
    boxes = draw(st.lists(st.sampled_from(CHECKED_FORMS[:5] + UNCHECKED_FORMS[:5]), min_size=1, max_size=3))
    tokens = [w for pair in zip(words, boxes + [None] * len(words), strict=False) for w in pair if w]
    tokens += words[len(boxes) :] if len(words) > len(boxes) else []
    assume(any(t in CHECKED_FORMS + UNCHECKED_FORMS for t in tokens))
    return tokens


def _test_kinds(gold: str, k: int) -> list:
    """The same claim as each text test: present, order (before a marker), repeat once, table cell."""
    return [
        text_claims.Present(text_claims.Text(gold, k)),
        text_claims.Order(gold, "zzzz", k),
        repeat.Repeat(text_claims.Text(gold, 0), 1),
        table_cells.TableCell(gold, {}, k),
    ]


def _page_for(params, text: str) -> str:
    p = f"<p>{escaped(text)}</p>"
    if isinstance(params, text_claims.Order):
        return p + "<p>zzzz</p>"
    if isinstance(params, table_cells.TableCell):
        return f"<table><tr><td>{escaped(text)}</td></tr></table>"
    return p


@relation(
    HOLDS,
    domain="gold of 2 to 4 words and 1 to 3 boxes in 10 forms x a box flipped, dropped or added x 4 budgets "
    "x present, order, repeat and table_cell",
)
@given(answers(), st.integers(0, 3), st.integers(0, 2), st.data())
def test_a_flipped_dropped_or_added_box_fails_every_text_test_at_every_budget(tokens, k, how, data):
    """A text test whose gold has a box fails on a page where that box is flipped (checked for unchecked),
    left out, or where another box is added between its words, at every edit budget, in a present, an order, a
    repeat and a table_cell test; the page that writes the gold passes. [M256]
    Why it matters for a score: the state of a box is the answer; a model that gets one wrong must not pass
    because the test has edits to spend."""
    # Given a gold with boxes, and a page that writes it
    gold = " ".join(tokens)
    i = data.draw(st.sampled_from([x for x, t in enumerate(tokens) if t in CHECKED_FORMS + UNCHECKED_FORMS]))
    # When one box is flipped, dropped, or a second box is added between two tokens
    # (a box added between two tokens of the gold, of a state neither neighbor has: next to a box of its own
    # state it would be a trailing duplicate, which a window leaves out)
    inside = data.draw(st.integers(1, len(tokens) - 1))
    neighbors = {
        t in CHECKED_FORMS for t in tokens[inside - 1 : inside + 1] if t in CHECKED_FORMS + UNCHECKED_FORMS
    }
    assume(len(neighbors) < 2)
    added = "☐" if neighbors == {True} else "☒"
    wrong = [list(tokens), tokens[:i] + tokens[i + 1 :], tokens[:inside] + [added] + tokens[inside:]][how]
    if how == 0:
        wrong[i] = _flip(tokens[i])
    for params in _test_kinds(gold, k):
        # Then the page that writes it passes, and the page with the wrong box fails
        assert passes(params, _page_for(params, gold)), (gold, k)
        assert not passes(params, _page_for(params, " ".join(wrong))), (gold, wrong, k, type(params).__name__)


def _boxes_in(params) -> list[str]:
    return [x for x in text_strings(params) if BOX_GLYPH.search(x)]


def _rewrite_nth(page: str, n: int, new: str) -> str:
    seen = [-1]

    def sub(m: re.Match) -> str:
        seen[0] += 1
        return new if seen[0] == n else m[0]

    return BOX_GLYPH.sub(sub, page)


@every_real_test(
    "text tests", note="those with a ☐ ☑ ☒ □ ✓ ✔ ✗ ✘ in a string; each box flipped in turn on the answer page"
)
def test_every_real_test_with_a_box_fails_when_one_box_of_its_answer_is_flipped():
    """Every real text, order, repeat and table_cell test whose strings hold a box glyph passes on
    its answer, and
    fails on that answer with any one of its boxes flipped (checked for unchecked), whatever its
    budget. [M256]
    Why it matters for a score: it is M256 on the boxes the tests really hold; the 15 real tests
    whose budget used
    to let a flipped or dropped box pass are among them."""
    # Given every real test with a box glyph in a string
    pool = [t for t in pool_shard(TEXT + ORDER + REPEAT + CELL) if _boxes_in(t.params)]
    assert pool or sharded(), "no real test with a box"
    bad = []
    for t in pool:
        page = answer_page(t.params)
        if not passes(t.params, page):
            continue  # (not this relation's: a test that fails its own answer)
        n = len(BOX_GLYPH.findall(page))
        # (a text another arg of the test also holds is written twice, and a row group is read among
        # the cells to the left,
        # where the left heading's copy covers it: docs/scoring/table_cell.md)
        strings = text_strings(t.params)
        twice = {_html.escape(x) for x in strings if BOX_GLYPH.search(x) and strings.count(x) > 1}
        cells = [(c.start(), c.end(), c[1]) for c in re.finditer(r"<t[dh]>(.*?)</t[dh]>", page)]
        # When each box is flipped in turn; Then the test fails
        for j, m in enumerate(BOX_GLYPH.finditer(page)):
            if any(a <= m.start() < b and body in twice for a, b, body in cells):
                continue
            new = "☐" if m[0] in UNAMBIGUOUS_CHECKED else "☒"
            if passes(t.params, _rewrite_nth(page, j, new)):
                bad.append((t.id, j, n))
    assert not bad, bad


@every_real_test(
    "text tests",
    note="those with a ☐ ☑ ☒ □ ✓ ✔ ✗ ✘ in a string; every box written as another form of its state",
)
def test_every_real_test_with_a_box_keeps_its_verdict_when_every_box_is_written_another_way():
    """Every real text, order, repeat and table_cell test with a box glyph passes on its answer with every box
    written as another form of the same state (`⬛` for a checked box, a tick or a cross; `▢` for an unchecked
    one), as it did before. A tick and a cross keep their own mark, so a test for `✓` is not given `✗`. [M259]
    Why it matters for a score: a form's boxes are drawn with whichever glyph the model chose; it is the state
    that is read."""
    # Given every real test with a box glyph whose answer passes
    pool = [t for t in pool_shard(TEXT + ORDER + REPEAT + CELL) if _boxes_in(t.params)]
    bad = []
    for t in pool:
        page = answer_page(t.params)
        if not passes(t.params, page):
            continue
        # When each box is written as another form of its state; Then the verdict is the same
        other = BOX_GLYPH.sub(lambda m: "⬛" if m[0] in "☑☒" else ("▢" if m[0] in "☐□" else m[0]), page)
        if not passes(t.params, other):
            bad.append(t.id)
    assert not bad, bad


FORMS = [(c, w) for c in CHECKED_FORMS for w in CHECKED_FORMS] + [
    (u, w) for u in UNCHECKED_FORMS for w in UNCHECKED_FORMS
]


@relation(
    HOLDS,
    domain="gold of two boxes in any of 21 forms x the page with each box written in any form of its "
    "state x present, order, repeat, table_cell",
)
@given(
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.sampled_from(CHECKED_FORMS + UNCHECKED_FORMS),
    st.integers(0, 2),
)
def test_a_box_written_in_any_form_of_its_state_keeps_the_verdict_of_every_text_test(a, b, a2, b2, k):
    """A text test with two boxes gives the same verdict when each box of the gold, or of the page, is written
    in another form of its state (`☒ ☑ ⬛ ▣ 🗹 [x] [X] [v] [ x ] [☑] ✔️`; `☐ □ ▢ ◻ ⬜ ❑ [ ] [] [_]
    [□]`): it passes
    when the states agree and fails when either differs. [M259]
    Why it matters for a score: the box is the state, not its glyph; this is M91 in every test type and with a
    budget, for two boxes at once."""
    same = ((a in CHECKED_FORMS) == (a2 in CHECKED_FORMS)) and ((b in CHECKED_FORMS) == (b2 in CHECKED_FORMS))
    # Given a gold `Name <a> Done <b>` and a page that writes each box in another form
    gold = f"Name {a} Done {b}"
    page = f"Name {a2} Done {b2}"
    # When the four text tests run; Then the verdict follows the states
    for params in _test_kinds(gold, k):
        assert passes(params, _page_for(params, page)) is same, (gold, page, k, type(params).__name__)


@relation(
    HOLDS, domain="3 ticks x 6 crosses x 2 directions; 9 neutral forms; present, order, repeat, table_cell"
)
@given(st.sampled_from(TICKS), st.sampled_from(CROSSES), st.sampled_from(["☒", "☑", "🗹", "[x]", "⬛", "▣"]))
def test_a_tick_and_a_cross_are_each_the_checked_box_and_never_one_another(tick, cross, neutral):
    """A text test for `✓` (or `✔`, `✅`) fails on `✗` (or `✘ ✕ ✖ ☓ ❌`) and the other way round, at every
    budget, though each of the two passes on `☒` and its other neutral forms, and on itself. Equality of the
    boxes is not transitive: ✓ = ☒ and ☒ = ✗, but ✓ ≠ ✗ (as a raised and a lowered digit differ). [M260]
    Why it matters for a score: a yes-mark and a no-mark are opposite answers; a model that swaps
    them must not
    pass because both are 'checked'."""
    for k in (0, 1, 3):
        for gold, page in ((tick, cross), (cross, tick)):
            for params in _test_kinds(f"Q {gold} Done", k):
                assert not passes(params, _page_for(params, f"Q {page} Done")), (gold, page, k)
        for same in (tick, cross):
            for other in (same, neutral):
                for params in _test_kinds(f"Q {same} Done", k):
                    assert passes(params, _page_for(params, f"Q {other} Done")), (same, other, k)
                    assert passes(_test_kinds(f"Q {other} Done", k)[0], _page_for(params, f"Q {same} Done"))


NOT_BOXES = [
    "a[x]",
    "f[X]",
    "m[i][j]",
    "a = []",
    "n += [ ]",
    "2 × 3",
    "5×3",
    "3 x 4",
    "box x",
    "Xerox",
    "√2",
    "x = 2",
]


@relation(HOLDS, domain=f"{len(NOT_BOXES)} strings that read as text, x present, order, repeat, table_cell")
@pytest.mark.parametrize("text", NOT_BOXES)
def test_code_a_product_a_variable_and_a_root_are_never_read_as_a_box(text):
    """A bracket glued to a word or after an operator (`a[x]`, `f[X]`, `a = []`), a `×` between two
    operands or
    an `x` inside a word, and a `√` with an operand are text, not a box: a test for the text passes on it and
    fails on the same text with a box in its place, in every text test. [M261]
    Why it matters for a score: code and maths are not forms; reading them as boxes would make `a[x]` pass for
    `a☒` and fail for itself."""
    box = (
        text.replace("[x]", "☒")
        .replace("[X]", "☒")
        .replace("[i]", "☒")
        .replace("[ ]", "☐")
        .replace("[]", "☐")
    )
    box = (
        box.replace("×", "☒")
        .replace("√", "☒")
        .replace(" x ", " ☒ ")
        .replace("box x", "box ☒")
        .replace("Xerox", "☒erox")
    )
    box = box.replace("3x4", "☒").replace("x = 2", "☒ = 2")
    assume(box != text)
    for params in _test_kinds(text, 0):
        assert passes(params, _page_for(params, text)), (text, type(params).__name__)
        assert not passes(params, _page_for(params, box)), (text, box, type(params).__name__)


BULLETS = ["• ", "- ", "* ", "▪ ", "", "◦ ", "■ ", "◼ "]


@relation(
    HOLDS,
    domain="4 golds opening in ■ or ▪ x 8 page bullets, or none, as paragraphs and list items x present "
    "and order",
)
@given(
    st.sampled_from(["■ ", "▪ ", "■", "◼ "]),
    st.sampled_from(BULLETS),
    st.sampled_from(["<p>{}</p>", "<ul><li>{}</li></ul>"]),
    WORDS,
    WORDS,
)
def test_a_square_that_opens_a_list_item_is_a_bullet_and_any_bullet_or_none_will_do(
    gold_bullet, bullet, wrap, w1, w2
):
    """A text test whose gold opens with ■, ◼ or ▪ before a label passes on a page whose line opens with any
    bullet (`•`, `-`, `*`, `▪`, `■`) or with none, in a paragraph or a list item; the same square after a
    label in a line that has another box is a box. [M262]
    Why it matters for a score: a list drawn with ■ is a list; its bullet is no answer to be given
    back, and no
    box to be ticked."""
    # Given a gold that opens with a square and a label, and a page whose line opens another way
    label = f"{w1} {w2}"
    text = f"{gold_bullet}{label}"
    page = wrap.format(f"{bullet}{label}")
    # When the present and the order tests run; Then they pass
    assert passes(text_claims.Present(text_claims.Text(text, 0)), page), (text, page)
    assert passes(text_claims.Order(text, "zzzz", 0), page + "<p>zzzz</p>"), (text, page)
    # And a square in a form line is a box: it is not the bullet for another box's state
    assert not passes(text_claims.Present(text_claims.Text(f"■ {label} ☐ No", 0)), f"<p>{label} ☒ No</p>")


@relation(HOLDS, domain="2 marks x 2 forms of the gold x present, order, repeat and table_cell x 3 budgets")
@given(st.sampled_from(["X", "×"]), st.sampled_from(["☒", "☑", "[x]"]), st.integers(0, 2))
def test_a_lone_x_or_cross_reads_as_the_checked_box_only_where_the_gold_has_one(mark, box, k):
    """A text test whose gold has a checked box passes on a page that writes a lone `X` or `×` in its place
    and fails when the gold's box is unchecked; where the gold has no box, an `X` or `×` stays a letter or an
    operator, so a gold `X` is not met by a box and a gold box is not met by `Xerox` or `2 × 3`. [M263]
    Why it matters for a score: some models write `X` for a ticked box; the reading is the gold's to guide, so
    that no text with an X in it becomes a box."""
    # Given a gold with a checked box; When the page writes the lone mark; Then it passes, and not
    # for unchecked
    # (a label of four letters: a budget of two cannot delete it and the mark, and start after them)
    for params in _test_kinds(f"Name {box} Done", k):
        assert passes(params, _page_for(params, f"Name {mark} Done")), (mark, box, k)
    for params in _test_kinds("Name ☐ Done", k):
        assert not passes(params, _page_for(params, f"Name {mark} Done")), (mark, k)
    # And a gold with the mark as text is met by the mark and not by a box
    for params in _test_kinds(f"Name {mark} Done", k):
        assert passes(params, _page_for(params, f"Name {mark} Done"))
        assert not passes(params, _page_for(params, "Name ☒ Done"))
    # And the box is not met by a letter in a word, or by a product
    for params in _test_kinds(f"Name {box} Done", k):
        assert not passes(params, _page_for(params, "Name 2 × 3"))
        assert not passes(params, _page_for(params, f"Name {mark}erox Done"))


@relation(
    HOLDS,
    domain="gold with `(n)` after a word or a call mark x page with the mark in `<sup>` glued, after "
    "a space, or plain x 3 budgets",
)
@given(WORDS, st.sampled_from(["(1)", "(2)", "(12)", "(a)", "*", "[3]"]), st.integers(0, 2))
def test_a_bracketed_footnote_mark_after_a_space_reads_as_the_one_glued_to_its_word(word, mark, k):
    """A text test for `<word> (2)` passes on a page that writes the mark in `<sup>` after a space,
    glued to the
    word, or not raised at all, and passes the same on all three. [M264]
    Why it matters for a score: `pas<sup>(2)</sup>` passed and `pas <sup>(2)</sup>` did not; the
    blank before a
    superscript is typesetting, not text."""
    # Given a gold with a call mark; When the page writes it in three ways; Then the three give one verdict
    gold = f"Q {word} {mark}"
    pages = [
        f"<p>Q {word}<sup>{mark}</sup></p>",
        f"<p>Q {word} <sup>{mark}</sup></p>",
        f"<p>Q {word} {mark}</p>",
    ]
    verdicts = {passes(text_claims.Present(text_claims.Text(gold, k)), p) for p in pages}
    assert verdicts == {True}, (gold, pages)
    # And a gold with the mark and another word is not found without it
    assert not passes(text_claims.Present(text_claims.Text(f"{gold} other", k)), pages[1])


@more_evidence()
def test_the_listed_forms_are_boxes_and_the_state_of_each_is_one():
    """Every form of the approved lists reads as a box: the glyphs (✓ ✔ ✗ ✘ ✕ ✖ ☓ ❌ ✅ 🗹 ☑ ☒ ■ ◼ ⬛
    ▣ ● ◉ checked,
    ☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯ unchecked), the brackets (`[x] [X] [v] [V] [*] [ x ]`, `[ ] []
    [_]`, a bracketed
    glyph), `\\boxtimes`, `\\blacksquare`, `\\boxed{\\times}`, `\\square`, `\\Box`, inputs and
    elements with `aria-checked`,
    and the Wingdings characters; a variation selector after one changes nothing. [M259]
    Why it matters for a score: the lists were incomplete: ✕ ✖ ☓ ❌ ⬛ ❑ ❒ and the rest failed both states."""
    from omni_parse_bench.reading.fold import fold

    checked = [
        *"✓✔✗✘✕✖☓❌✅🗹☑☒■◼⬛▣●◉",
        "[x]",
        "[X]",
        "[v]",
        "[V]",
        "[*]",
        "[ x ]",
        "[☑]",
        "[✔]",
        "[■]",
        "\uf0fe",
        "\uf0fd",
        "\uf078",
    ]
    unchecked = [*"☐□▢◻❏❑❒⬜▫◽⬚🔲○◯", "[ ]", "[]", "[_]", "[□]", "\uf0a8", "\uf06f"]
    # Given each glyph after a label; When folded; Then it is one box of its state
    ticks = frozenset("✓✔✅")
    crosses = frozenset("✗✘✕✖☓❌")
    for g in checked:
        inner = g.strip("[] ")
        want = "✓" if inner in ticks else "✗" if inner in crosses else "☒"
        assert fold(f"Q {g} Yes") == f"q {want} yes", g
    for g in unchecked:
        assert fold(f"Q {g} Yes") == "q ☐ yes", g
    for g in "✔️ ☑️ ⬜️ ☐️".split():
        assert fold(f"Q {g} Yes") == fold(f"Q {g[0]} Yes")
    for latex, box in (
        (r"$\boxtimes$", "☒"),
        (r"$\blacksquare$", "☒"),
        (r"$\boxed{\times}$", "☒"),
        (r"$\square$", "☐"),
        (r"$\Box$", "☐"),
    ):
        assert fold(f"Q {latex} Yes") == f"q {box} yes", latex
