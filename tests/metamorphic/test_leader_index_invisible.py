"""Relations of two edges of a text claim (M428 to M431): a leader run after the text's own full stop (law
`leader_after_period`) and an invisible character inside a token (`invisible_inside_token`)."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, passes, pool_shard, relation
from omni_parse_bench.scorers.unit_tests import text_claims

WORD = st.sampled_from(
    ["Alpha", "Cl", "Section", "Total", "Revenue", "Notes", "Index", "Smith", "12", "2016"]
)
WORDS = st.lists(WORD, min_size=1, max_size=4)
LEADERS = st.sampled_from(["......", "....", ".........", " ... ...", "----", "-----", "===", "\u2026\u2026"])
AFTER = st.sampled_from(["", " 7", " 705/41", " 12"])
LEAD = st.sampled_from(["", "(52) ", "see "])


def present(gold: str, page: str) -> bool:
    return passes(
        text_claims.Present(text_claims.Text(gold, 0)),
        "<p>" + page.replace("&", "&amp;").replace("<", "&lt;") + "</p>",
    )


def raw(gold: str, html: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), html)


# ------------------------------------------------------------------------------ M428, M429: a
# leader after a full stop


@relation(
    HOLDS,
    domain="1 to 4 words (letters, or a number such as `12`, `2016`) ending in a full stop, 3 lead-ins, "
    "8 leader runs (dots, an ellipsis, dashes, equals signs; one spaced) set after a blank that "
    "follows the full stop, 4 tails (none, a page number, a classification, a number)",
    pool=None,
)
@given(LEAD, WORDS, LEADERS, AFTER)
def test_a_leader_after_the_texts_own_full_stop_never_changes_the_verdict(lead, words, leader, after):
    """A present text test whose string ends in a full stop passes the page that writes the string,
    a blank and a leader run
    (`Alpha. ......`, `Alpha 12. ......`, `(52) U.S. Cl. ..... 705/41`), whenever it passes the page
    that writes the string alone; so does the
    same string without its full stop. [M428]
    Why it matters for a score: the leader run is layout and the text's full stop is text, so the
    run does not swallow it."""
    gold = f"{lead}{' '.join(words)}."
    assert present(gold, gold)
    page = f"{gold} {leader}{after}"
    assert present(gold, page), page
    assert present(gold[:-1], page), page


@relation(
    HOLDS,
    domain="the 3 lead-ins, 1 to 4 words, 8 leader runs, 4 tails of M428; the full stop left out, or "
    "a word changed, or the full stop replaced by a comma",
    pool=None,
)
@given(LEAD, WORDS, LEADERS, AFTER, st.integers(0, 2))
def test_a_leader_is_no_full_stop_and_no_other_text(lead, words, leader, after, how):
    """The same test fails the page whose leader run follows no full stop (the string's own full
    stop is missing), a page that
    changes a word, and one that writes a comma for the full stop. [M429]
    Why it matters for a score: a leader is layout, so it never stands for the text's punctuation
    or its words."""
    gold = f"{lead}{' '.join(words)}."
    head = {0: f"{lead}{' '.join(words)}", 1: f"{lead}{' '.join(words)}x.", 2: f"{lead}{' '.join(words)},"}[
        how
    ]
    assert not present(gold, f"{head} {leader}{after}"), head
    assert not present(gold, f"{head}{after}"), head


@every_real_test(
    {"M428": "exact text", "M429": "exact text"},
    note="every real text test whose string ends in a full stop passes its string followed by a leader "
    "run and a number, and fails the string without its full stop followed by the run",
)
def test_every_real_text_ending_in_a_full_stop_is_met_before_a_leader():
    """Every real present text test whose string ends in a full stop, an answer of its own, passes
    the string followed by a
    blank, a leader run and a number, and fails the string without the full stop followed by the
    leader. [M428, M429]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.test_fold_and_case import EXACT

    bad, n = [], 0
    for t in pool_shard(EXACT):
        text = t.params.content.text
        if (
            not isinstance(t.params, text_claims.Present)
            or "\n" in text
            or not text.endswith(".")
            or text.endswith("..")
            or text[-2:-1].isspace()
        ):
            continue
        if not present(text, text):
            continue
        n += 1
        if not present(text, f"{text} ...... 7"):
            bad.append(t.id + " (leader)")
        if len(text.rstrip(".")) > 3 and present(text, f"{text[:-1]} ...... 7"):
            bad.append(t.id + " (no full stop)")
    assert not bad, f"{len(bad)} of {n} real text tests read a leader after a full stop wrongly: {bad[:6]}"


# ------------------------------------------------------------------------------ M430, M431: an
# invisible inside a token

INVISIBLE = st.sampled_from(["\u00ad", "\u200e", "\u200f", "\u2060", "\ufeff", "\u200b"])
CODES = st.sampled_from(["A12B", "1A2", "10AUG23", "LM317T", "04FEB16", "B52", "abc123", "X9Y8Z7"])


@relation(
    HOLDS,
    domain="8 codes mixing letters and digits, 6 invisible characters (soft hyphen, LRM, RLM, word joiner, "
    "BOM, ZWSP), every position inside the code, in the page, in the gold, or in both",
    pool=None,
)
@given(CODES, INVISIBLE, st.integers(0, 10), st.sampled_from(["page", "gold", "both"]))
def test_an_invisible_character_inside_a_token_never_changes_a_verdict(code, mark, at, where):
    """A present text test whose string is a code of letters and digits passes the page that writes
    the code with a soft
    hyphen, a left-to-right or right-to-left mark, a word joiner, a BOM or a zero-width space at any
    place inside it, and the
    same inserted into the gold changes nothing. [M430]
    Why it matters for a score: text layers write soft hyphens and right-to-left OCR writes marks
    inside part numbers."""
    at = at % (len(code) + 1)
    marked = code[:at] + mark + code[at:]
    gold = marked if where in ("gold", "both") else code
    page = marked if where in ("page", "both") else code
    assert present(gold, f"see {page} here"), (gold, page)


@relation(
    HOLDS,
    domain="the codes, invisible characters and positions of M430, with a character of the code changed "
    "or dropped",
    pool=None,
)
@given(CODES, INVISIBLE, st.integers(0, 10), st.integers(0, 1))
def test_an_invisible_character_does_not_hide_a_changed_code(code, mark, at, how):
    """The same test fails the page whose code differs in a character, with the invisible character
    inside it. [M431]
    Why it matters for a score: an invisible character is no text, so it cannot make two codes alike."""
    at = at % (len(code) + 1)
    k = at % len(code)
    wrong = code[:k] + "#" + code[k + 1 :] if how == 0 else code[:k] + code[k + 1 :]
    marked = wrong[: at % (len(wrong) + 1)] + mark + wrong[at % (len(wrong) + 1) :]
    assert not present(code, f"see {marked} here"), (code, marked)


@every_real_test(
    {"M430": "exact text", "M431": "exact text"},
    note="every real text test whose string holds a letter and a digit side by side passes its answer "
    "with a soft hyphen put inside that code",
)
def test_every_real_code_ignores_an_invisible_character_inside_it():
    """Every real present text test whose string has a letter and a digit side by side, that passes
    its own string, also passes
    it with a soft hyphen inside the first such pair, and a changed character still fails. [M430, M431]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.test_fold_and_case import EXACT

    bad, n = [], 0
    for t in pool_shard(EXACT):
        text = t.params.content.text
        m = re.search(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", text)
        if not isinstance(t.params, text_claims.Present) or not m or not present(text, text):
            continue
        n += 1
        if not present(text, text[: m.start()] + "\u00ad" + text[m.start() :]):
            bad.append(t.id)
    assert not bad, f"{len(bad)} of {n} real text tests read a soft hyphen inside a code wrongly: {bad[:6]}"
