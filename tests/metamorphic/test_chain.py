"""Relations of the normalizer chain and its distance (M205 to M220): the gold written as the output
passes; what the
chain frees changes no verdict; a quantity is atomic; a budget only widens; a match stops at a token
edge; copies change
nothing for an exists test; the whole-mode relation is symmetric at Text; raw candidates only grow
along the chain;
Hangul spacing is free; a glued unit keeps its case. The loaded strings are the gold's own,
matched with `chain` on."""

import re

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from metamorphic.common import (
    HOLDS,
    TESTS,
    escaped,
    every_real_test,
    more_evidence,
    pool_shard,
    relation,
    sharded,
    text_strings,
)
from omni_parse_bench import chain
from omni_parse_bench.reading import reader

RESERVED = re.compile("[\\ufdd0-\\ufdd2\\u2029\\n\\r<>&]")
STRINGS = sorted({x for t in TESTS for x in text_strings(t.params) if x.strip() and not RESERVED.search(x)})
MULTI = [x for x in STRINGS if len(x.split()) >= 2]
HANGUL = [x for x in STRINGS if re.search("[가-힣]{2}", x)] + ["서울대학교 입학 안내", "한국어 문장 예시"]
QTYS = [x for x in STRINGS if any(c.isdigit() for c in x)] + [
    "Revenue 1M",
    "Weight 5kg",
    "3万 yen",
    "Distance 10km",
    "Heap 4GB",
]


UNITS = [x for x in QTYS if re.search(r"\d[A-Za-z]+\b", x)] + [
    "Revenue 1M",
    "Weight 5kg",
    "Distance 10km",
    "Heap 4GB",
]
LATIN_END = [x for x in STRINGS if re.search(r"(?<![\w-])[A-Za-z]{2,}$", x)] + ["the Total", "Total"]
LOOSE = settings(
    suppress_health_check=[HealthCheck.filter_too_much, HealthCheck.too_slow, HealthCheck.data_too_large]
)


def page(x: str) -> str:
    return f"<p>{escaped(x)}</p>"


def found(gold: str, html: str, point: str = chain.WORDS, k: int = 0, rules=None) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k, rules=rules)


def cands(gold: str, html: str, point: str, k: int = 0) -> set[tuple[int, int]]:
    return {
        (w.first, w.last)
        for w in chain.windows(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)
    }


@relation(
    HOLDS,
    domain="every loaded text string x 3 points (Text, Cased, Words) x the string written as a paragraph",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(STRINGS), st.sampled_from([chain.TEXT, chain.CASED, chain.WORDS]))
def test_the_gold_written_as_the_output_passes(x, point):
    """A text claim written out as the page's only paragraph is found, at every point of the chain,
    with no budget. [M205]
    Why it matters for a score: the trivial output of a positive text test passes, so the chain
    cannot fail a faithful
    transcription on its own reading rules."""
    assert found(x, page(x), point), (x, point)


@relation(
    HOLDS,
    domain="every loaded string of two or more words x 3 rewrites of the page (a footnote mark after the "
    "first word, a space as a line break, a space as a block break)",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(MULTI), st.integers(0, 2))
def test_what_the_chain_frees_changes_no_verdict(x, how):
    """From Cased on, a footnote mark inserted after a word, a space written as a `<br>` or as a
    block break, leaves a
    passing text claim passing. [M206]
    Why it matters for a score: a system that sets a footnote or breaks a line differently from the
    gold is not marked
    wrong for it."""
    assume(x == x.strip())
    assume(reader.tokenize(x)[0].cls == "Word")  # a leading quantity is atomic: `16S` is not `16SrDNA`
    words = x.split()
    assume(all(w[-1:].isalpha() for w in words[:1]) and len(words[0]) > 1)
    assume(found(x, page(x)))
    first, rest = words[0], x[len(words[0]) :].lstrip()
    assume(rest and not re.match(r"[\d\-+±.,'$€£¥%]", rest))
    # Expected-flip: A2, reader.md:166 (no unit dictionary; dropped quantity.identity exclusion)
    html = [
        f"<p>{escaped(first)}<sup>1</sup> {escaped(rest)}</p>",
        f"<p>{escaped(first)}<br>{escaped(rest)}</p>",
        f"<p>{escaped(first)}</p><p>{escaped(rest)}</p>",
    ][how]
    assert found(x, html), (x, html)


@relation(
    HOLDS,
    domain="every loaded string with a digit x one digit of one quantity changed x a budget of 0 to 3",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(QTYS), st.data(), st.integers(0, 3))
def test_changing_one_digit_of_a_quantity_fails_at_any_budget(x, data, k):
    """In an output whose only reading of the claim is the claim itself, changing one digit of one
    of its quantities makes
    the claim fail, at every budget. [M207]
    Why it matters for a score: a quantity is atomic, so a budget never pays for a wrong number."""
    toks = reader.tokenize(x)
    qs = [t for t in toks if t.cls == "Qty" and any(c.isdigit() for c in t.text)]
    assume(qs)
    q = data.draw(st.sampled_from(qs))
    digits = [i for i, c in enumerate(q.text) if c in "0123456789"]
    assume(digits)
    i = data.draw(st.sampled_from(digits))
    new = str((int(q.text[i]) + data.draw(st.integers(1, 9))) % 10)
    changed = x[: q.start] + q.text[:i] + new + q.text[i + 1 :] + x[q.end :]
    assume(q.end <= len(x) and x[q.start : q.end] == q.text)
    assume(len([t for t in toks if t.cls == "Qty"]) == 1 and len(toks) <= 12)
    assert not found(x, page(changed), chain.WORDS, k), (x, changed, k)


@relation(
    HOLDS,
    domain="every loaded text string x a budget of 0 to 2 x a typo (a swap of two letters), outside a "
    "claim with unit or code cells and a swap that makes the page read another role (a word after "
    "a number becoming a unit)",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(STRINGS), st.integers(0, 2), st.data())
def test_a_budget_only_widens(x, k, data):
    """A claim that passes at a budget passes at the next; a swap of two neighboring letters of a
    word is one edit
    (OSA). [M208]
    Why it matters for a score: raising `max_diffs` never fails a test that passed, and one
    transposed pair costs one."""
    out = page(x)
    if found(x, out, chain.WORDS, k):
        assert found(x, out, chain.WORDS, k + 1)
    # a swap inside a `$..$` span writes another command (`\frac` -> `\rfac`), not one typo: outside
    # the promise
    maths = [m.span() for m in re.finditer(r"\$[^$]*\$", x)]
    letters = [
        i
        for i in range(len(x) - 1)
        if not any(a <= i < b for a, b in maths)
        and x[i].isalpha()
        and x[i + 1].isalpha()
        and x[i] != x[i + 1]
        and x[i].islower() == x[i + 1].islower()
        and x[i].isascii()
        and x[i + 1].isascii()
        and not (i > 0 and x[i - 1].isdigit())
        and not x[i + 2 : i + 3].isdigit()
    ]  # glue_edges
    assume(letters)
    i = data.draw(st.sampled_from(letters))
    swapped = x[:i] + x[i + 1] + x[i] + x[i + 2 :]
    read_x, read_swapped = chain.tokens_of_gold(x), chain.tokens_of_gold(swapped)
    assume([t.cls for t in read_x] == [t.cls for t in read_swapped])
    # a swap that turns a word into a unit after a number (`5 SE` -> `5 ES`) or a code into another
    # reads as another
    # role, not one typo: the page's cells keep the kinds of the claim's page
    kinds = lambda h: [c.kind for c in chain.cells(chain.tokens_of_output(h), chain.WORDS, gold=False)]
    assume(kinds(page(x)) == kinds(page(swapped)))
    # (the letters of a unit or a code are exact one by one, chain.md: a swap inside `24PCS` is no free typo)
    assume(not {c.kind for c in chain.cells(read_x, chain.WORDS, gold=True)} & set("xpuydzgk"))
    # (the letters glued to a number are exact by decision (a), reader.md: no swap of them is one typo)
    assume(not any(c.glue for c in chain.cells(read_x, chain.WORDS, gold=True)))
    assert found(x, page(swapped), chain.WORDS, 1), (x, swapped)


@relation(
    HOLDS,
    domain="every loaded text string whose last token is a Latin word x a letter appended to it",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(LATIN_END))
def test_a_match_stops_at_a_token_edge(x):
    """Appending a letter to a word that ends the only reading of the claim makes the claim fail. [M209]
    Why it matters for a score: `Total` is not found in `Totally`, nor `cat` in `concatenate`."""
    toks = [t for t in reader.tokenize(x) if t.cls not in ("Space", "Break")]
    assume(
        toks
        and toks[-1].cls == "Word"
        and toks[-1].script == ""
        and toks[-1].text.isascii()
        and toks[-1].text.isalpha()
    )
    assume(x.endswith(toks[-1].text))
    assert not found(x, page(x + "y")), x


@relation(
    HOLDS,
    domain="every loaded text string x the output with the claim written twice, or once corrupted and "
    "once whole",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(STRINGS), st.booleans())
def test_copies_change_no_exists_verdict(x, corrupt):
    """For a text claim, writing the claim twice, or corrupting one copy while another stands,
    leaves it passing. [M210]
    Why it matters for a score: a page that repeats a line, or has one misread copy, still holds the line."""
    assume(len(x) > 4)
    bad = escaped(x[:2] + "#" + x[3:])
    html = f"<p>{bad}</p><p>{escaped(x)}</p>" if corrupt else f"<p>{escaped(x)}</p><p>{escaped(x)}</p>"
    assert found(x, html), (x, html)


@relation(
    HOLDS,
    domain="every loaded text string x a typo in it (one letter replaced)",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(STRINGS), st.data())
def test_the_whole_relation_is_symmetric_at_text(x, data):
    """At Text, whether a string as a whole is within a budget of another does not depend on which
    one is the gold. [M211]
    Why it matters for a score: the distance does not favor one side of a comparison."""
    assume(len(x) > 2)
    i = data.draw(st.integers(0, len(x) - 1))
    y = x[:i] + "q" + x[i + 1 :]
    a, b = chain.tokens_of_gold(x), chain.tokens_of_gold(y)
    for k in (0, 1, 2):
        assert chain.equal(a, b, chain.TEXT, k) == chain.equal(b, a, chain.TEXT, k), (x, y, k)


@relation(
    HOLDS,
    domain="every loaded text string x 3 outputs (the string, in capitals, with a footnote mark and an "
    "extra space)",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(STRINGS), st.integers(0, 2))
def test_raw_candidates_only_grow_along_the_chain(x, how):
    """The windows that match at Text match at Cased, and those at Cased match at Words, for the
    same output. [M212]
    Why it matters for a score: a coarser reading adds passes for an exists test, never takes one away."""
    html = [page(x), page(x.upper()), f"<p>{escaped(x)}<sup>1</sup> {escaped(x)}</p>"][how]
    text, cased, words = (cands(x, html, p) for p in (chain.TEXT, chain.CASED, chain.WORDS))
    assert text <= cased <= words, (x, how)


@relation(
    HOLDS,
    domain="every loaded string with two Hangul syllables x a space added or removed between two of them",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(HANGUL), st.data())
def test_hangul_spacing_changes_no_raw_candidate_from_cased_on(x, data):
    """Adding or removing a space between two Hangul syllables of the output leaves the raw
    candidates at Cased and at
    Words as they were. [M213]
    Why it matters for a score: Korean outputs that space differently from the gold are not marked wrong."""
    pairs = [m.start() + 1 for m in re.finditer("[가-힣](?=[가-힣])", x)]
    assume(pairs)
    i = data.draw(st.sampled_from(pairs))
    spaced = x[:i] + " " + x[i:]
    for p in (chain.CASED, chain.WORDS):
        assert found(x, page(spaced), p) == found(x, page(x), p), (x, p)
        assert found(spaced, page(x), p) == found(x, page(x), p), (x, p)


@relation(
    HOLDS,
    domain="every loaded string with a quantity that has a glued unit or magnitude in capitals or lower "
    "case x its case swapped",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(UNITS))
def test_a_glued_unit_keeps_its_case(x):
    """Changing the case of a unit or magnitude glued to a number in the only reading of the claim
    makes it fail, at every
    point of the chain. [M214]
    Why it matters for a score: `1M` is a million and `1m` a meter; case is part of a quantity."""
    toks = reader.tokenize(x)
    # Expected-flip: A2, reader.md:166 (glued `<digits><1-3 letters>` is a Word token under A2, not Qty)
    qs = [
        t
        for t in toks
        if t.cls in ("Qty", "Word")
        and re.fullmatch(r"[\d.,]+[A-Za-z]{1,3}", t.text)
        and t.text.swapcase() != t.text
    ]
    assume(len(qs) == 1 and len(toks) <= 12)
    q = qs[0]
    assume(x[q.start : q.end] == q.text)
    suffix = re.search(r"[A-Za-z]+$", q.text)[0]
    changed = x[: q.end - len(suffix)] + suffix.swapcase() + x[q.end :]
    # Expected-flip: decision (a), reader.md:185 (unit case kept at every level including Words)
    for p in (chain.TEXT, chain.CASED, chain.WORDS):
        assert not found(x, page(changed), p), (x, changed, p)


CIRCLED = ["①", "②", "③", "⑩", "⑪"]


@relation(
    HOLDS,
    domain="every loaded string with a digit x its first digit written as a circled digit, in the gold "
    "or in the page",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(
    st.sampled_from(
        [x for x in QTYS if re.search("[1-3]", x)] + ["Total 3 items", "Revenue 1 M", "Item 2 of 5"]
    ),
    st.booleans(),
)
def test_a_circled_digit_is_not_the_digit(x, in_gold):
    """Writing a digit as its circled form, in the gold or in the page, fails a text claim at Text,
    Cased and Words, and the
    circled form still meets itself (a circled digit is its own symbol, not its number). [M215]
    Why it matters for a score: `①` is not `1`; a page that swaps one for the other has changed the text."""
    assume("$" not in x and "\\" not in x)  # inside a math span nothing is folded
    m = re.search("[1-3]", x)
    circled = x[: m.start()] + "①②③"[int(m[0]) - 1] + x[m.end() :]
    assume(
        not re.search(r"\w|[.,]\d", x[m.end() : m.end() + 2])
        and not re.search(r"[\w.,$]", x[max(0, m.start() - 1) : m.start()])
    )  # the numeral is set apart by blanks: it is no digit of a longer number
    gold, out = (circled, x) if in_gold else (x, circled)
    for p in (chain.TEXT, chain.CASED, chain.WORDS):  # an enclosed numeral is not its plain number
        assert not found(gold, page(out), p, 0), (gold, out, p)
        assert found(circled, page(circled), p, 0), (circled, p)


@more_evidence()
@given(
    st.sampled_from(["-", "\u2212", "+", "±", ""]),
    st.sampled_from(["", " "]),
    st.sampled_from(["③", "⑪"]),
    st.booleans(),
)
def test_a_signed_circled_digit_is_not_the_signed_digit(sign, gap, numeral, in_gold):
    """A circled numeral after a sign is not the plain number, through the quantity scan (other
    tokens) and through the
    text fold (the claim fails): `-③` is not `-3`, `± ⑪` is not `± 11`; it still meets itself. [M215]
    Why it matters for a score: a sign never turns a circled numeral into its number."""
    plain = {"③": "3", "⑪": "11"}[numeral]
    a, b = f"58 {sign}{gap}{numeral}", f"58 {sign}{gap}{plain}"
    sig = lambda t: [(x.cls, x.text, x.canon) for x in chain.tokens_of_output(f"<p>{t}</p>")]
    assert sig(a) != sig(b), (a, b)
    gold, out = (a, b) if in_gold else (b, a)
    for p in (chain.TEXT, chain.CASED, chain.WORDS):
        assert not found(gold, page(out), p, 0), (gold, out, p)
        assert found(a, page(a), p, 0), (a, p)


ENCLOSED_PAIRS = [
    ("3 + 4", "3 + ④"),
    ("3 ± 4", "3 ± ④"),
    ("1 + 2", "1 + ②"),
    ("12/5", "12/⑤"),
    ("2020-5-3", "2020-⑤-3"),
    ("1.5.1", "1.⑤.1"),
    ("[1, 2]", "[1, ②]"),
    ("t ∈[0, 1]", "t ∈[0, ①]"),
    ("8 A 2", "8 A ②"),
    ("8 XAF 2", "8 XAF ②"),
    ("58 ± 3", "58 ± ③"),
]
FULL_STOP_PAIRS = [("17: 723-8.", "17: 723-⒏")]  # a full-stop numeral still folds to what it prints (`8.`)


@more_evidence()
@given(st.sampled_from(ENCLOSED_PAIRS), st.booleans())
def test_an_enclosed_numeral_beside_any_context_is_not_its_plain_digits_but_meets_itself(pair, in_gold):
    """An enclosed numeral, in the quantity scan and the comb rule, is its own symbol in every
    context: the tokens differ
    from the plain digits', the plain and the enclosed forms never read each other, and the glyph
    meets itself with
    the same context. [M215]
    Why it matters for a score: the context around a circled numeral does not make it a number."""
    plain, enclosed = pair
    sig = lambda t: [(x.cls, x.text, x.canon) for x in chain.tokens_of_output(f"<p>{t}</p>")]
    assert sig(plain) != sig(enclosed), pair
    gold, out = (enclosed, plain) if in_gold else (plain, enclosed)
    for p in (chain.TEXT, chain.CASED, chain.WORDS):
        assert not found(gold, page(out), p, 0), (gold, out, p)
        assert found(enclosed, page(enclosed), p, 0), (enclosed, p)
    wrong = re.sub("[①-⑳]", "⑨", enclosed)
    for p in (chain.TEXT, chain.WORDS):  # a different circled digit is another symbol
        assert not found(enclosed, page(wrong), p, 0), (enclosed, wrong, p)


@more_evidence()
@given(st.sampled_from(FULL_STOP_PAIRS), st.booleans())
def test_a_full_stop_numeral_beside_any_context_reads_as_what_it_prints(pair, in_gold):
    """A full-stop numeral (`⒏`) folds as NFKC folds it, to the digits and stop it prints (`8.`):
    same tokens, and the
    claim passes both ways. [M215]
    Why it matters for a score: only the circled forms are their own symbol; `⒏` prints `8.`."""
    plain, enclosed = pair
    sig = lambda t: [(x.cls, x.text, x.canon) for x in chain.tokens_of_output(f"<p>{t}</p>")]
    assert sig(plain) == sig(enclosed), pair
    gold, out = (enclosed, plain) if in_gold else (plain, enclosed)
    for p in (chain.TEXT, chain.CASED, chain.WORDS):
        assert found(gold, page(out), p, 0), (gold, out, p)


@relation(
    HOLDS,
    domain="pairs of different circled digits x a claim and a page that differ in them",
    pool="text, order, repeat, table_cell",
)
@given(st.sampled_from(CIRCLED), st.sampled_from(CIRCLED))
def test_two_different_circled_digits_are_two_numbers(a, b):
    """A claim of one circled digit is not found in a page of another circled digit, at any budget. [M216]
    Why it matters for a score: numbers are exact; `①` against `②` is `1` against `2`."""
    assume(a != b)
    for p in (chain.TEXT, chain.WORDS):
        assert not found(a, page(b), p, 0), (a, b, p)


def ordered(before: str, after: str, html: str) -> bool:
    out = chain.tokens_of_output(html)
    b = chain.windows(chain.tokens_of_gold(before), out, chain.WORDS, 0)
    a = chain.windows(chain.tokens_of_gold(after), out, chain.WORDS, 0)
    return any(chain.before(x, y) for x in b for y in a)


@relation(
    HOLDS,
    domain="every pair of loaded text strings x the two written as two paragraphs, in order",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(STRINGS), st.sampled_from(STRINGS))
def test_two_claims_written_in_order_are_ordered(x, y):
    """Two text claims written as two paragraphs, `before` first, are in order at Words, for any
    budget. [M217]
    Why it matters for a score: an order test passes the page it was written from."""
    assert ordered(x, y, page(x) + page(y)), (x, y)


@relation(
    HOLDS,
    domain="every pair of loaded text strings with no word in common x the two written in the other order",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(STRINGS), st.sampled_from(STRINGS))
def test_two_claims_written_the_other_way_are_not_ordered(x, y):
    """Two claims with no word in common, the page writing `after` then `before` once each, are not
    in order. [M218]
    Why it matters for a score: an order test fails a page that reverses it."""
    assume(not set(x.lower().split()) & set(y.lower().split()) and x.strip() and y.strip())
    assume(not found(x, page(y)) and not found(y, page(x)))
    assert not ordered(x, y, page(y) + page(x)), (x, y)


def region(content: str, written: str, k: int = 0) -> bool:
    from omni_parse_bench.reading import views

    from omni_parse_bench.scorers.unit_tests import verbatim

    html = f"<p>Zqstart:</p>{page(written)}<p>Zqend:</p>"
    return verbatim.verbatim(verbatim.Verbatim("Zqstart:", "Zqend:", content, k), views.html(html))[0]


@relation(
    HOLDS,
    domain="every loaded text string x written as the only paragraph between two anchors",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(STRINGS))
def test_a_region_equals_the_content_written_in_it(x):
    """A string written as the paragraph between a start and an end anchor is the region the string
    names, at budget 0. [M219]
    Why it matters for a score: a verbatim test passes the page it was written from."""
    assume(x.strip() and not any(c in x for c in "_•‣◦▪▶∙●[]"))
    assert region(x, x), x


@relation(
    HOLDS,
    domain="every loaded text string with a letter x its first letter changed, in the page",
    pool="text, order, repeat, table_cell",
)
@LOOSE
@given(st.sampled_from(STRINGS))
def test_a_region_with_a_changed_letter_is_not_the_content(x):
    """Changing a letter of the content as written in the region makes a budget-0 region fail. [M220]
    Why it matters for a score: a closed region admits nothing the gold does not state."""
    m = re.search("[a-z]", x)
    assume(m and not any(c in x for c in "_•‣◦▪▶∙●[]"))
    changed = x[: m.start()] + ("q" if m[0] != "q" else "z") + x[m.end() :]
    assert not region(x, changed), (x, changed)


@every_real_test("text strings", note="each written as the output, at Text, Cased and Words")
def test_every_real_text_string_written_as_the_output_passes():
    """Every real text string, written out as the page's only paragraph, is found at Text, at Cased
    and at Words, and
    its raw candidates only grow along the chain. [M205, M212]
    Why it matters for a score: as for M205 and M212, over the dataset's own strings."""
    n = 0
    for x in pool_shard(sorted({x for t in TESTS for x in text_strings(t.params)})):
        if not x.strip() or RESERVED.search(x):
            continue
        for p in (chain.TEXT, chain.CASED, chain.WORDS):
            assert found(x, page(x), p), (x, p)
        text, cased, words = (cands(x, page(x), p) for p in (chain.TEXT, chain.CASED, chain.WORDS))
        assert text <= cased <= words, x
        n += 1
    assert n or sharded(), "no real string: the check is empty"
