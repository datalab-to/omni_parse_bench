"""Relations of math spans on a page (M360, M361): a span the page writes as plain digits or as a formula, put
before or after a test's text, never changes a verdict, and never hides a wrong content."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, answer_page, every_real_test, passes, relation, TEXT
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.scorers.unit_tests.verbatim import Verbatim
from support.shard import pool_shard

VOCAB = [
    "alpha",
    "bravo",
    "cobalt",
    "delta",
    "ember",
    "fjord",
    "garnet",
    "harbor",
    "island",
    "juniper",
    "kestrel",
    "lantern",
    "meadow",
    "nectar",
    "orchid",
    "pebble",
    "quartz",
    "ripple",
    "saffron",
    "timber",
]
UNPAIRED = [
    "<math>31 + 0</math>",
    "<math>\\geq 35 + 0</math>",
    "<math>12 - 4</math>",
    "<math>7 \\times 3</math>",
]
PAIRED = ["<math>x_{n}^2</math>", "<math>\\alpha + \\beta</math>", "<math>\\frac{a}{b}</math>"]
SPANS = st.lists(st.sampled_from(UNPAIRED + PAIRED), min_size=1, max_size=4)
WORDS = st.lists(st.sampled_from(VOCAB), min_size=9, max_size=12, unique=True)


def around(words: list[str], before: list[str], after: list[str], pad: int) -> tuple[Verbatim, str, str]:
    """A verbatim test over `words` (two words of start, the middle as content, two words of end), its page,
    and the page with the spans written before the start and after the end in the same paragraph."""
    start, content, end = " ".join(words[:2]), " ".join(words[2:-2]), " ".join(words[-2:])
    test = Verbatim(start=start, content=content, end=end, max_diffs=0)
    plain = f"<p>{start} {content} {end}</p>"
    pads = " ".join(["pad"] * pad)
    marked = f"<p>{' '.join(before)} {pads} {start} {content} {end} {' '.join(after)}</p>"
    return test, plain, marked


@relation(
    HOLDS,
    domain="9-12 distinct words, a verbatim test over them, 1-4 spans (4 digit-only, 3 formulas) before "
    "the start and after the end, 0-3 pad words",
    pool=None,
)
@given(WORDS, SPANS, SPANS, st.integers(0, 3))
def test_math_spans_around_a_verbatim_region_never_change_its_verdict(words, before, after, pad):
    """A verbatim test passes on a page that writes digit-only spans (`<math>31 + 0</math>`),
    formulas, or both
    before its start and after its end whenever it passes without them, and a text and an order test over the
    same words too: a span left as plain text is not a second copy of an anchor. [M360]
    Why it matters for a score: a page that writes a figure as a span before a passage must be graded on the
    passage; a span moving an anchor, or copying it, fails an answer that is right."""
    test, plain, marked = around(words, before, after, pad)
    assert passes(test, plain)
    assert passes(test, marked), marked
    body = " ".join(words[2:-2])
    assert passes(text_claims.Present(text_claims.Text(body, 0)), marked)
    assert passes(text_claims.Order(" ".join(words[:2]), " ".join(words[-2:]), 0), marked)


@relation(
    HOLDS,
    domain="9-12 distinct words, a verbatim test over them with one word of its content replaced or dropped, "
    "1-4 spans around it, 0-3 pad words",
    pool=None,
)
@given(WORDS, SPANS, SPANS, st.integers(0, 3), st.integers(0, 5), st.booleans())
def test_math_spans_around_a_wrong_verbatim_region_never_pass_it(words, before, after, pad, at, drop):
    """A verbatim test whose content the page writes with one word changed or dropped fails on that page with
    digit-only spans, formulas, or both written before its start and after its end, as it fails without them:
    the spans neither make the content right nor hide the change. [M361]
    Why it matters for a score: the placement of a span must not turn an error into a pass any more than it
    may turn a pass into an error."""
    test, plain, marked = around(words, before, after, pad)
    content = list(words[2:-2])
    at = at % len(content)
    if drop:
        del content[at]
    else:
        content[at] = "zzz"
    wrong = " ".join(content)
    page = marked.replace(" ".join(words[2:-2]), wrong)
    assert page != marked
    assert not passes(test, plain.replace(" ".join(words[2:-2]), wrong))
    assert not passes(test, page), page


def real_verbatim(t):
    """A verbatim test over a real text test's string: two words of start, two of end, the rest content."""
    p = t.params
    if not isinstance(p, text_claims.Present) or p.absent or not isinstance(p.content, text_claims.Text):
        return None
    words = p.content.text.split()
    if len(words) < 8 or any(c in p.content.text for c in "-\x00$\\<>&"):
        return None
    return Verbatim(" ".join(words[:2]), " ".join(words[-2:]), " ".join(words[2:-2]), 0), words


@every_real_test(
    {"M360": "present tests"},
    note="every real present test, and a verbatim test over each real text with eight words or more, "
    "also passes a page with spans before and after its answer",
)
def test_every_real_test_ignores_math_spans_around_its_answer():
    """Every real present test passes on its answer page with a digit-only span and a formula
    written before it
    in the same paragraph and after it (set apart by a word; none after an answer that ends in a
    hyphen, which says the line ends there), whenever it passed on the answer page (a blank form
    field's label, which must stand alone on its line, is left out); so does a verbatim test over
    the
    start, the middle and the end of every real text with at least eight words. [M360]
    Why it matters for a score: as above, over the dataset's own strings."""
    head, tail = f"{UNPAIRED[0]} pad {PAIRED[0]} {UNPAIRED[1]} pad", f"pad {UNPAIRED[2]} {PAIRED[1]}"
    bad = []
    for t in pool_shard(TEXT):
        if t.params.absent or t.params.blank_after:  # a blank field's label stands alone on its line
            continue
        page = answer_page(t.params)
        if not page.startswith("<p>") or not page.endswith("</p>") or "<math" in page:
            continue
        after = "" if t.params.content.text.endswith("-") else tail  # a text ending in a hyphen ends its line
        marked = f"<p>{head} {page[3:-4]} {after}</p>"
        if passes(t.params, page) and not passes(t.params, marked):
            bad.append(t.id)
        found = real_verbatim(t)
        if found:
            test, words = found
            plain = f"<p>{' '.join(words)}</p>"
            if passes(test, plain) and not passes(test, f"<p>{head} {' '.join(words)} {tail}</p>"):
                bad.append(t.id + " (verbatim)")
    assert not bad, f"{len(bad)} tests fail with spans around the answer: {bad[:6]}"


@every_real_test(
    {"M361": "exact text"},
    note="a verbatim test over a real exact text with eight words or more still fails a page that changes "
    "one word of its content, with spans around it",
)
def test_every_real_exact_text_changed_in_one_word_still_fails_with_spans_around_it():
    """A verbatim test over the start, the middle and the end of a real exact text with at least eight words
    fails on a page that writes one word of the middle changed, with a digit-only span and a formula
    before the
    start and after the end, whenever it fails on that page without them. [M361]
    Why it matters for a score: as above, over the dataset's own strings."""
    head, tail = f"{UNPAIRED[0]} pad {PAIRED[0]} {UNPAIRED[1]} pad", f"pad {UNPAIRED[2]} {PAIRED[1]}"
    bad = []
    for t in pool_shard(TEXT):
        found = real_verbatim(t)
        if not found or t.params.content.max_diffs:
            continue
        test, words = found
        changed = list(words)
        changed[len(words) // 2] = "zzz"
        plain = f"<p>{' '.join(changed)}</p>"
        if not passes(test, plain) and passes(test, f"<p>{head} {' '.join(changed)} {tail}</p>"):
            bad.append(t.id)
    assert not bad, f"{len(bad)} changed answers pass with spans around them: {bad[:6]}"
