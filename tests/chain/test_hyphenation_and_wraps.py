"""Line-end hyphen wraps, compound hyphens, and `space_charged_words` interaction (D3, D9; chain.md
`wrap_free`, `space_charged`, `space_charged_words`)."""

import itertools

import pytest
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, schema, score, table_cells, text_claims
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def _present(gold: str, prediction: str) -> bool:
    return text_claims.found(schema.Text(gold, 0), views.html(prediction))[0]


def _run_present(gold: str, html: str, k: int = 0, exact_case: bool = False) -> bool:
    content = {"text": gold, "max_diffs": k, **({"exact_case": True} if exact_case else {})}
    t = {
        "id": "a",
        "derivation": "authored",
        "tags": [],
        "output_type": "html",
        "test_type": "present",
        "args": {"content": content},
        "settings": {},
    }
    return score({"html": html, "blocks": []}, gold_tests.parse("p", {"tests": [t]}))[0].result == "pass"


def _found_chain(gold: str, out: str, point: str, k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def _runs(t, page):
    run = {
        text_claims.Order: text_claims.order,
        repeat.Repeat: repeat.repeat,
        table_cells.TableCell: table_cells.table_cell,
    }[type(t)]
    return run(t, views.html(page))[0]


# --- Line-end hyphen wraps & kept-hyphen readings


def test_a_wrap_is_free_only_at_a_line_end_before_a_lowercase_letter():
    assert not _present("self-aware", "<p>selfaware</p>")
    assert _present("self-aware", "<p>self-<br>aware</p>")
    assert _present("selfaware", "<p>self-<br>aware</p>")


_KEPT_PAIRS = [
    ("Anglo- Saxon", "Anglo-Saxon"),
    ("Self- Aware", "Self-Aware"),
    ("ANGLO- SAXON", "ANGLO-SAXON"),
    ("Anglo- saxon", "Anglo-saxon"),
    ("anglo- Saxon", "anglo-Saxon"),
    ("well- known", "well-known"),
]


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("spaced, hyphenated", _KEPT_PAIRS)
def test_the_hyphen_kept_reading_is_allowed_at_k0_in_both_directions(spaced, hyphenated, point):
    """Mixed-case and same-case line-end hyphens keep the hyphenated reading at k=0."""
    assert _found_chain(spaced, hyphenated, point) and _found_chain(hyphenated, spaced, point)
    if spaced in ("Anglo- Saxon", "Self- Aware"):
        exact = point == "Cased"
        assert _run_present(hyphenated, f"<p>{spaced}</p>", exact_case=exact)
        assert _run_present(spaced, f"<p>{hyphenated}</p>", exact_case=exact)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("spaced, hyphenated", _KEPT_PAIRS)
def test_the_hyphen_kept_reading_holds_inside_a_sentence(spaced, hyphenated, point):
    a, b = f"the {spaced} law", f"the {hyphenated} law"
    assert _found_chain(a, b, point) and _found_chain(b, a, point)


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_wrap_across_a_break_keeps_the_hyphen_too(point):
    assert _found_chain("Self-Aware", "Self-<br>Aware", point)
    assert _found_chain("Anglo-Saxon", "Anglo-<br>Saxon", point)


def test_the_kept_reading_keeps_case_under_exact_case():
    assert not _run_present("Anglo-Saxon", "<p>Anglo- saxon</p>", exact_case=True)
    assert not _run_present("Anglo-Saxon", "<p>anglo- Saxon</p>", exact_case=True)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "wrapped, joined",
    [
        ("Self- Aware", "selfaware"),
        ("Self- Aware", "SelfAware"),
        ("Anglo- Saxon", "angloSaxon"),
        ("Anglo- Saxon", "AngloSaxon"),
    ],
)
def test_the_case_guard_blocks_the_joined_reading_of_mixed_case(wrapped, joined, point):
    """Mixed-case line-end hyphens never match the joined word in either direction."""
    assert not _found_chain(wrapped, joined, point) and not _found_chain(joined, wrapped, point)
    if wrapped == "Self- Aware" and joined == "selfaware" and point == "Words":
        assert not _run_present("selfaware", "<p>Self- Aware</p>")
        assert not _run_present("Self- Aware", "<p>selfaware</p>")


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_the_joined_reading_of_one_case_stays_allowed(point):
    """Same-case wraps join in both directions, while cross-script pairs do not."""
    assert _found_chain("dis- tance", "distance", point) and _found_chain("distance", "dis- tance", point)
    assert _run_present("distance", "<p>dis- tance</p>", exact_case=(point == "Cased"))
    assert _run_present("dis- tance", "<p>distance</p>", exact_case=(point == "Cased"))
    assert _run_present("DISTANCE", "<p>DIS- TANCE</p>", exact_case=(point == "Cased"))
    assert not _run_present("Anglo-Saxon", "<p>Anglo- β</p>", exact_case=(point == "Cased"))


_SHORT_WORDS = [("aa-en", "aa- en"), ("foo-and", "foo- and"), ("well-or", "well- or")]


@pytest.mark.parametrize("hyphenated, spaced", _SHORT_WORDS)
@pytest.mark.parametrize("exact_case", [False, True])
def test_a_closed_class_word_after_a_hyphen_keeps_the_hyphen_reading(hyphenated, spaced, exact_case):
    assert _run_present(hyphenated, f"<p>{spaced}</p>", exact_case=exact_case)
    assert _run_present(spaced, f"<p>{hyphenated}</p>", exact_case=exact_case)


@pytest.mark.parametrize("hyphenated, spaced", _SHORT_WORDS)
def test_a_short_word_after_a_hyphen_joins_as_a_wrap(hyphenated, spaced):
    joined = hyphenated.replace("-", "")
    assert _run_present(joined, f"<p>{spaced}</p>")
    assert _run_present(spaced, f"<p>{joined}</p>")


@pytest.mark.parametrize("gold, page", [("M (SD)", "M(SD)"), ("8.8 ± 9.7", "8.8±9.7"), ("x = 5", "x=5")])
def test_a_blank_left_over_beside_punctuation_is_still_free(gold, page):
    assert _run_present(gold, f"<p>{page}</p>") and _run_present(page, f"<p>{gold}</p>")


# --- Compound hyphens across scripts and text-family types


@pytest.mark.parametrize(
    "joined, split",
    [
        ("মানুহৰ", "মানু- হৰ"),
        ("পঢ়িবলৈ", "পঢ়ি-\nবলৈ"),
        ("नमस्कार", "नम- स्कार"),
        ("মানুহৰ", "মানু‐ হৰ"),
        ("মানুহৰ", "মানু‑ হৰ"),
        ("caféine", "cafe\u0301- ine"),
    ],
)
def test_continuations_on_either_side(joined, split):
    assert _present(joined, split)
    assert _present(split, joined)


def test_mixed_interpretations_in_one_match():
    assert _present("নিত্য-নৈমিত্তিক মানুহৰ পঢ়িবলৈ", "নিত্য-\nনৈমিত্তিক মানু- হৰ পঢ়ি- বলৈ")
    assert _present("মানু- হৰ পঢ়িবলৈ", "মানুহৰ পঢ়ি- বলৈ")


def test_spaced_hyphen_is_optional_on_the_gold_side_too():
    assert _present("মানু- হৰ", "মানুহৰ")
    assert _present("well- known method", "wellknown method")
    assert _present("well- known method", "well known method")


@pytest.mark.parametrize("hyphen", ["-", "‐", "‑"])
@pytest.mark.parametrize("space", [" ", "\n"])
def test_latin_wrapped_compounds_keep_both_readings(hyphen, space):
    wrapped = f"well{hyphen}{space}known method"
    for gold in ("well-known method", "wellknown method"):
        with witness_check(locals()):
            assert _present(gold, wrapped)
        with witness_check(locals()):
            assert _present(wrapped, gold)
    assert not _present("well-known method", "wellknown method")
    assert not _present("wellknown method", "well-known method")


def test_latin_mixed_hyphen_interpretations_in_one_match():
    gold = "well-known developers use state-of-the-art methods"
    wrapped = "well- known develop- ers use state- of-the- art methods"
    assert _present(gold, wrapped)
    assert _present(wrapped, gold)


def test_a_compound_in_capitals_keeps_both_readings():
    for wrapped in ("SELF- AWARE", "self- aware"):
        with witness_check(locals()):
            assert _present("self-aware", wrapped) and _present("selfaware", wrapped)
        with witness_check(locals()):
            assert _present(wrapped, wrapped.replace("- ", "-")) and _present(
                wrapped, wrapped.replace("- ", "")
            )
    assert _present("self-aware", "Self- Aware") and not _present("selfaware", "Self- Aware")


def test_published_korean_compound_regression():
    gold = "있다. T점수가 40점 이하를 낮은 점수라고 본다. 나는 남성성-여성성인 척도 5번이"
    assert _present(gold, gold.replace("성-여", "성-\n여"))
    assert not _present(gold, gold.replace("성-여", "성여"))


@pytest.mark.parametrize(
    "gold, pred",
    [
        ("মানুহৰ", "মানু-হৰ"),
        ("নিত্য-নৈমিত্তিক", "নিত্যনৈমিত্তিক"),
        ("মানুহৰ", "মানু— হৰ"),
        ("মানুহৰ", "মানু– হৰ"),
        ("মানুহৰ", "মানু− হৰ"),
        ("caféIne", "cafe\u0301- Ine"),
        ("caféǅine", "cafe\u0301- ǅine"),
        ("\u0301হৰ", "\u0301- হৰ"),
        ("মানুহৰ", "মানু- বৰ"),
    ],
)
def test_no_new_exemption_for_other_differences(gold, pred):
    assert not _present(gold, pred)


def test_fold_itself_still_preserves_uncased_breaks():
    assert chain.fold_text("পঢ়ি- বলৈ") == "পঢ়ি- বলৈ"
    assert chain.fold_text("well- known develop-\ners") == "well- known develop-\ners"


def test_order_and_repeat_keep_their_existing_rules():
    t = text_claims.Order("ab", "cd", 0)
    assert not text_claims.order(t, views.html("cd ab c d"))[0]
    assert not text_claims.order(t, views.html("cd ab c d X- য"))[0]
    assert repeat.repeat(repeat.Repeat(schema.Text("মানুহৰ", 0), 0), views.html("অঁমানু- হৰ"))[0]


@pytest.mark.parametrize(
    "t, page",
    [
        (text_claims.Order("self-aware", "tail", 0), "<p>self- aware</p><p>tail</p>"),
        (text_claims.Order("self- aware", "tail", 0), "<p>self-aware</p><p>tail</p>"),
        (text_claims.Order("head", "self-aware", 0), "<p>head</p><p>self-<br>aware</p>"),
        (text_claims.Order("মানুহৰ", "শেষ", 0), "মানু- হৰ শেষ"),
        (repeat.Repeat(schema.Text("self-aware", 0), 1), "<p>self- aware</p>"),
        (repeat.Repeat(schema.Text("self- aware", 0), 1), "<p>self-aware</p>"),
        (table_cells.TableCell("self-aware", {}, 0), "<table><tr><td>self- aware</td></tr></table>"),
        (table_cells.TableCell("self- aware", {}, 0), "<table><tr><td>self-aware</td></tr></table>"),
        (
            table_cells.TableCell("x", {"right": "self-aware"}, 0),
            "<table><tr><td>x</td><td>self- aware</td></tr></table>",
        ),
        (
            table_cells.TableCell("x", {"top_heading": "Primary- Revision"}, 0),
            "<table><tr><th>PRIMARY- REVISION</th></tr><tr><td>x</td></tr></table>",
        ),
        (
            table_cells.TableCell("x", {}, 0, headings=("self-aware",)),
            "<table><tr><th>self- aware</th></tr><tr><td>x</td></tr></table>",
        ),
    ],
)
def test_order_repeat_and_table_cell_read_a_broken_compound_either_way(t, page):
    assert _runs(t, page)


def test_a_repeat_that_fails_reports_the_count_the_fallback_read():
    claim = repeat.Repeat(schema.Text("self-aware", 0), 2)
    ok, why = repeat.repeat(claim, views.html("<p>self- aware</p>"))
    assert not ok and "appears 1x, not 2x" in why
    ok, why = repeat.repeat(repeat.Repeat(schema.Text("total", 0), 2), views.html("<p>total</p>"))
    assert not ok and why.endswith("appears 1x, not 2x")


def test_the_hyphen_fallback_never_fails_headings_the_plain_reading_matches():
    t = table_cells.TableCell("x", {}, 0, headings=("self-", "aware", "Total"))
    page = (
        "<table><tr><th>self-<br>self-aware</th></tr><tr><th>aware Total</th></tr><tr><td>x</td></tr></table>"
    )
    assert _runs(t, page)


@pytest.mark.parametrize(
    "t, page",
    [
        (text_claims.Order("tail", "self-aware", 0), "<p>self- aware</p><p>tail</p>"),
        (text_claims.Order("self-aware", "tail", 0), "<p>self-awre</p><p>tail</p>"),
        (repeat.Repeat(schema.Text("self-aware", 0), 1), "<p>xself- aware</p>"),
        (
            table_cells.TableCell("self-aware", {}, 0),
            "<table><tr><td>self- aware x</td></tr></table>",
        ),
        (
            table_cells.TableCell("self-aware", {}, 0),
            "<table><tr><td>selfaware</td></tr></table>",
        ),
    ],
)
def test_the_hyphen_fallback_adds_no_other_way_to_pass(t, page):
    assert not _runs(t, page)


@pytest.mark.parametrize("count, passes", [(1, False), (2, True), (3, False)])
def test_repeat_counts_a_word_written_whole_and_broken_as_two_copies(count, passes):
    page = "<p>self-aware</p><p>self- aware</p>"
    assert _runs(repeat.Repeat(schema.Text("self-aware", 0), count), page) is passes
    assert _runs(repeat.Repeat(schema.Text("self-aware", 0), 2), "<p>self- aware</p><p>self- aware</p>")
    assert not _runs(repeat.Repeat(schema.Text("self-aware", 0), 2), "<p>self- aware</p>")


@pytest.mark.parametrize(
    "gold, page, passes",
    [
        ("self-aware 40", "self-aware 400", False),
        ("self-aware 40", "self-aware 40 0", True),
        ("self-aware 40", "self-aware 40.", True),
        ("12 self-aware", "112 self-aware", False),
        ("12 self-aware", "1 12 self-aware", True),
    ],
)
def test_a_wrapped_compound_keeps_the_digit_edge(gold, page, passes):
    assert _present(gold, page) is passes
    assert _present(gold, page.replace("-", "- ", 1)) is passes


@pytest.mark.parametrize("first, letter, last", [("অ", "ক", "শেষ"), ("a", "b", "end")])
def test_mixed_hyphen_interpretations_follow_the_presence_policy(first, letter, last):
    forms = {"J": "", "W": "- ", "H": "-"}
    for left, right in itertools.product(itertools.product(forms, repeat=3), repeat=2):
        gold = first + "".join(forms[x] + letter for x in left) + last
        pred = first + "".join(forms[x] + letter for x in right) + last
        compatible = all({a, b} != {"J", "H"} for a, b in zip(left, right, strict=True))
        with witness_check(locals()):
            assert _present(gold, pred) == compatible, (left, right)
