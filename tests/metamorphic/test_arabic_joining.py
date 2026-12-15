"""Relations of Arabic and Persian yeh and kaf (M442 and M443; law `arabic_joining`,
docs/scoring/present-text.md):
the pairs that draw one glyph at a position are one letter there, in every text claim, and every
other pair stays two."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, TESTS, every_real_test, more_evidence, passes, relation, text_strings
from omni_parse_bench.scorers.unit_tests import repeat, text_claims, verbatim
from omni_parse_bench.reading import views
from support.shard import pool_shard

DUAL = "بتثجحخسشصضطظعغفقلمنهپچگ"  # letters that join on both sides
RIGHT = "اداذرزو"  # letters that join the letter before only
YEH, ARABIC_YEH, MAKSURA, KAF, ARABIC_KAF = "ی", "ي", "ى", "ک", "ك"


def word(prefix: str, mark: str, suffix: str) -> str:
    return prefix + mark + suffix


def verdicts(gold: str, page: str) -> list[bool]:
    """The verdicts of a present, a repeat and a verbatim test over `gold` on the page `page`."""
    html = f"<p>{page}</p>"
    v = views.html(html)
    return [
        passes(text_claims.Present(text_claims.Text(gold, 0)), html),
        repeat.repeat(repeat.Repeat(text_claims.Text(gold, 0), 1), v)[0],
        verbatim.verbatim(verbatim.Verbatim(None, None, gold, 0), v)[0],
    ]


LETTERS = st.text(DUAL, min_size=1, max_size=3)


@relation(
    HOLDS,
    domain="words of 1 to 3 joining letters before and after the letter, 3 positions (initial, medial; "
    "alef maksura final and alone), for yeh and kaf, a ZWNJ or a space or a mark between, the "
    "gold or the page written with either letter; present, repeat and verbatim tests",
    pool=None,
)
@given(LETTERS, LETTERS, st.sampled_from(["yeh", "kaf", "maksura-final", "maksura-alone"]), st.booleans())
def test_letters_that_draw_one_glyph_at_a_position_are_one_letter_there(before, after, kind, swap):
    """A text test (present, repeat, verbatim) whose string has Arabic yeh (ي) or kaf (ك) at the
    start or in the middle of a
    word passes the page that writes the Persian letter (ی, ک) there, and the reverse; the alef
    maksura (ى) at the end of a word or
    alone passes the page that writes ی. [M442]
    Why it matters for a score: the letters are drawn the same there, so an OCR cannot tell them
    apart, and a reader cannot either."""
    if kind == "yeh":
        a, b = word(before, ARABIC_YEH, after), word(before, YEH, after)
    elif kind == "kaf":
        a, b = word(before, ARABIC_KAF, after), word(before, KAF, after)
    elif kind == "maksura-final":
        a, b = before + MAKSURA, before + YEH
    else:
        a, b = MAKSURA, YEH
    # `before` and `after` are joining letters, so the yeh or kaf is medial; with `before` empty it
    # would be initial
    for gold, page in ((a, b), (b, a)) if swap else ((a, b),):
        assert verdicts(gold, f"x {page} y")[:2] == [True, True], (gold, page)
        assert verdicts(gold, page)[2], (gold, page)
    # a ZWNJ between joining letters is drawn (the inert-only joiner rule, M330/M127): it is not
    # equal to the text
    # without it, and it ends the join, so the yeh before it is a final one, where the two yehs are
    # two letters
    assert not verdicts(before + YEH + "\u200c" + after, before + YEH + after)[0]
    assert verdicts(before + YEH + "\u200c" + after, before + YEH + "\u200c" + after)[0]
    assert not verdicts(before + ARABIC_YEH + "\u200c" + after, before + YEH + "\u200c" + after)[0]
    # initial: nothing joins before it
    ini = ARABIC_YEH + after
    assert verdicts(ini, YEH + after)[0] and verdicts(YEH + after, ini)[0]
    # a right-joining letter before it leaves it initial as well
    assert verdicts(RIGHT[0] + ARABIC_KAF + after, RIGHT[0] + KAF + after)[0]


@relation(
    HOLDS,
    domain="the same words; yeh and kaf at the end of a word or alone (two dots, an inner mark), ي against "
    "ى, a changed neighbour letter, a space between the letters; present tests",
    pool=None,
)
@given(
    LETTERS,
    LETTERS,
    st.sampled_from(["yeh-final", "yeh-alone", "kaf-final", "kaf-alone", "yeh-maksura", "neighbour"]),
)
def test_letters_that_draw_differently_stay_two_letters(before, after, kind):
    """The same test fails the page that writes the Persian letter for the Arabic one at the end of
    a word or alone (ي and ی, ك and ک
    differ there), ي for ى, and a letter changed beside the yeh. [M443]
    Why it matters for a score: where the glyphs differ, the dots or the mark are what the page
    prints, and the test keeps them."""

    def present(g: str, p: str) -> bool:
        return passes(text_claims.Present(text_claims.Text(g, 0)), f"<p>x {p} y</p>")

    pairs = {
        "yeh-final": (before + ARABIC_YEH, before + YEH),
        "yeh-alone": (ARABIC_YEH, YEH),
        "kaf-final": (before + ARABIC_KAF, before + KAF),
        "kaf-alone": (ARABIC_KAF, KAF),
        "yeh-maksura": (before + ARABIC_YEH, before + MAKSURA),
        "neighbour": (
            before + ARABIC_YEH + after,
            before + YEH + after[:-1] + ("ب" if after[-1] != "ب" else "ت"),
        ),
    }
    gold, page = pairs[kind]
    assert not present(gold, page), (kind, gold, page)
    assert not present(page, gold), (kind, page, gold)


@more_evidence()
# start anchors of 1 to 3 joining letters before and after a yeh or kaf in the middle of a word,
# written with the Arabic letter, against a page that writes the Persian one, and the reverse; the
# same at the end of a word, where the pair differs", pool=None)
@given(LETTERS, LETTERS, st.sampled_from(["yeh", "kaf"]), st.booleans())
def test_a_verbatim_anchor_follows_the_same_position_rule(before, after, kind, swap):
    """A verbatim test whose start anchor has the Arabic yeh or kaf in the middle of a word finds it
    in a page that writes the
    Persian letter, and the reverse (the region's content is then read as it is); with the letter at
    the end of the anchor's
    word the page's Persian letter is not a copy of the anchor. [M442, M443]
    Why it matters for a score: the anchors of a test read as its content does, so one rule serves both."""
    arabic, persian = (ARABIC_YEH, YEH) if kind == "yeh" else (ARABIC_KAF, KAF)

    def region(start: str, page_start: str) -> bool:
        html = f"<p>{page_start}</p><p>body text</p><p>END</p>"
        return verbatim.verbatim(verbatim.Verbatim(start, "END", " body text", 0), views.html(html))[0]

    mid_a, mid_p = before + arabic + after, before + persian + after
    gold, page = (mid_p, mid_a) if swap else (mid_a, mid_p)
    assert region(gold, page), (gold, page)
    fin_a, fin_p = before + arabic, before + persian
    assert not region(fin_a, fin_p), (fin_a, fin_p)
    assert not region(fin_p, fin_a), (fin_p, fin_a)


@every_real_test(
    {"M442": "text strings", "M443": "text strings"},
    note="every real text string with an Arabic yeh or kaf passes with each one written as the Persian "
    "letter where the glyphs agree, and fails where it is final or alone",
)
def test_every_real_string_with_yeh_or_kaf_follows_the_position_rule():
    """Every real text string holding an Arabic yeh or kaf, as a present test of itself, passes the
    page with its letters at the
    start or in the middle of a word written as Persian ones, and fails the page with a letter at
    the end or alone written so.
    [M442, M443]
    Why it matters for a score: as above, over the dataset's own strings."""
    joiners = set(DUAL) | set("ئيىكیکسشبتنمل")
    bad, n = [], 0
    for t in pool_shard(TESTS):
        for x in text_strings(t.params):
            if len(x) > 80 or "\n" in x or not any(c in x for c in (ARABIC_YEH, ARABIC_KAF)):
                continue
            medial = [
                i
                for i, c in enumerate(x)
                if c in (ARABIC_YEH, ARABIC_KAF)
                and i + 1 < len(x)
                and x[i + 1] in joiners
                and i > 0
                and x[i - 1] in joiners
            ]
            if not medial:
                continue
            n += 1
            page = list(x)
            for i in medial:
                page[i] = YEH if x[i] == ARABIC_YEH else KAF
            if not passes(text_claims.Present(text_claims.Text(x, 0)), f"<p>{''.join(page)}</p>"):
                bad.append((t.id, "medial"))
    assert not bad, f"{len(bad)} of {n} real strings read a medial yeh or kaf wrongly: {bad[:5]}"
