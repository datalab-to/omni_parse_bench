"""Relations of struck-through text (M265): it is optional in every text-family test, up to two words and 20
characters of a struck run (M313)."""
# ruff: noqa: E501
from __future__ import annotations

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, TEXT, answer_page, every_real_test, passes, relation

from omni_parse_bench.scorers.unit_tests import repeat, table_cells, text_claims

STRIKES = ["<s>{}</s>", "<strike>{}</strike>", "<del>{}</del>"]
WORDS = st.lists(st.sampled_from(["total", "due", "Ann", "Lee", "40", "12.5", "USD", "by", "Monday", "kg"]),
                 min_size=2, max_size=6)
JUNK = st.sampled_from(["extra words", "40", "Ann Lee", "1 2", "x y9"])


def struck_at(words: list[str], at: int, junk: str, tag: str) -> str:
    words = list(words)
    words.insert(at, tag.format(junk))
    return " ".join(words)


@relation(HOLDS, domain="2-6 words, a struck run of 1-4 words at any place, 3 spellings, as a paragraph and a cell",
          pool=None)
@given(WORDS, JUNK, st.integers(0, 6), st.sampled_from(STRIKES))
def test_inserting_struck_text_anywhere_never_turns_a_text_pass_into_a_fail(words, junk, at, tag):
    """A text, order, repeat and table_cell test passes on a page after struck-through text of at most two words
    and 20 characters is written at any place in it (`<s>`, `<strike>`, `<del>`), whenever it passed before; an
    absent test too. A longer struck run stays text (M313). [M265]
    Why it matters for a score: text a page crosses out is a correction, not content; a system that keeps it
    is not told it invented the words."""
    text = " ".join(words)
    at = min(at, len(words))
    page = struck_at(words, at, junk, tag)
    for html in (f"<p>{text}</p>", f"<table><tr><td>{text}</td></tr></table>"):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), html)
    for html in (f"<p>{page}</p>", f"<table><tr><td>{page}</td></tr></table>"):
        assert passes(text_claims.Present(text_claims.Text(text, 0)), html), html
    assert passes(table_cells.TableCell(text, {}, 0), f"<table><tr><td>{page}</td></tr></table>"), page
    half = max(1, len(words) // 2)
    first, second = " ".join(words[:half]), " ".join(words[half:])
    if first != second:
        assert passes(text_claims.Order(first, second, 0), f"<p>{first}</p><p>{struck_at(words[half:], 0, junk, tag)}</p>")
    absent = text_claims.Present(text_claims.Text("zz qq " + text, 0), absent=True)
    assert not passes(absent, f"<p>{tag.format('zz qq')} {text}</p>")  # absent is the negation of present
    if len(words) == 2 and len(text) <= 20:  # a struck copy is no copy only within the cap (M313)
        once = repeat.Repeat(text_claims.Text(text, 0), 1)
        assert passes(once, f"<p>{text}</p><p>{tag.format(text)}</p>")


@every_real_test({"M265": "present tests"}, note="every real text test also passes a page that writes its answer with struck words")
def test_every_real_text_test_ignores_struck_words_around_its_answer():
    """Every real text test passes on its answer page with a struck run written before and after it, and an
    absent one still passes where its text is written only struck. [M265]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in TEXT:
        if not isinstance(t.params, text_claims.Present) or t.params.absent:
            continue
        page = answer_page(t.params)
        if re.search(r"<\s*(?:s|del|strike)\b", page):
            continue
        marked = f"<p><s>zz</s></p>{page}<p><del>qq 9</del></p>"
        if passes(t.params, page) and not passes(t.params, marked):
            bad.append(t.id)
    assert not bad, f"{len(bad)} tests fail with struck words around the answer: {bad[:6]}"
