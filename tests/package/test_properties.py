"""What the scorer promises for any output, checked on generated ones (Hypothesis): on the tests of
tests/fixtures/invariants/, and on the published dataset's when OPB_DATASET is set to its root.

    surroundings  a test's own answer (`test_invariants.answer`) passes with unrelated text around it,
                  in blocks of its own or in the answer's block
    symmetry      text folds the same as a test's string and as an output's text view, however the
                  output splits it into blocks (but a block break stops a leader run)
    digits        a number is found as written, and never with one digit changed
    edits         text within its `max_diffs` edits (substituted, inserted or dropped characters) is found,
                  unless an edit touches one of its numbers
    no error      no HTML built from tags, entities, math, markdown and page marks is graded `error`

    HYPOTHESIS_PROFILE=deep pytest tests/package/test_properties.py    # 5,000 examples each, not 300
"""

import html as _html
import itertools
import re

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from support.answers import LIVE, TESTS, answer
from support.shard import pool_shard
from support.strategies import MARK, MARKS, WORD

from omni_parse_bench.math import eq_symbols, equations
from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import runners

from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import numbers
from omni_parse_bench.scorers.unit_tests import empty_page
from omni_parse_bench.scorers.unit_tests import text_claims

HTML_TESTS = [t for t in pool_shard(TESTS) if "html" in answer(t)]  # a pod builds only its share
# A page_near_empty test's answer is a page with at most its limit of characters, which text around it would
# spoil: the properties that add text around an answer leave it out.
SURROUNDABLE = [t for t in HTML_TESTS if not isinstance(t.params, empty_page.PageNearEmpty)]
INLINE_TESTS = [t for t in SURROUNDABLE if answer(t)["html"].startswith("<p>")]
assert HTML_TESTS and INLINE_TESTS, "no html tests found: check tests/fixtures/invariants/ or OPB_DATASET"

TOKENS = st.lists(st.one_of(WORD, MARK), max_size=12)
PARAGRAPH = TOKENS.map(" ".join)
# Note: text in the same block as an answer is read with it, and three of the fold's documented rules read
# what is joined differently: a run of leader characters ("...", "____", "-", a full stop and spaces) is
# dropped, two dollars around text read as maths, and a dash that ends a line joins the next word. A filler
# with none of those marks cannot change how the answer is read (a block break stops each of them, and
# `test_a_block_break_stops_a_leader_run` and the dollar tests say so), so the property that puts the
# filler in the answer's own block draws from it.
# A "%" joins too: after a number it makes a Percent Quantity, which is no copy of the Number (qty_atomic,
# docs/scoring/chain.md), so `1,240.00 %` is not `1,240.00`.
JOINING = {"$5.00", "$1,000", "US$5", "____", "_", "...", "—", "-", "e.g.", "%"}
DISTINCT_APART = st.lists(
    st.one_of(WORD, st.sampled_from([m for m in MARKS if m not in JOINING])), max_size=24, unique=True
)


@given(
    st.sampled_from(["", "(", "-", "+", "$", "£"]),
    st.sampled_from(["·", "∙"]),
    st.text("0123456789", min_size=1, max_size=12),
)
def test_leading_raised_decimals_fold_symmetrically_and_idempotently(prefix, dot, digits):
    raised, point = f"{prefix}{dot}{digits}", f"{prefix}.{digits}"
    folded = fold.fold(raised)
    assert folded != fold.fold(
        point
    )  # the fold leaves a leading raised dot (P16); the quantity scan reads it
    assert fold.fold(folded) == folded
    assert text_claims.found(text_claims.Text(raised, 0), views.html(f"<p>{point}</p>"))[0]
    assert text_claims.found(text_claims.Text(point, 0), views.html(f"<p>{raised}</p>"))[0]


@given(
    st.lists(
        st.sampled_from(["|", "‖", "[", "]", "⟦", "⟧", "T", "⊤", "⊺", "script:T", "x", "_(", ")"]),
        max_size=20,
    )
)
def test_equation_folds_are_idempotent_and_preserve_equal_sequences(xs):
    for fn in (eq_symbols.bars, eq_symbols.brackets, eq_symbols.transpose):
        folded = fn(xs)
        assert fn(folded) == folded
        assert folded == fn(list(xs))


@given(
    st.sampled_from([r"\top", "T", r"\intercal", r"\mathsf{T}"]),
    st.sampled_from([r"\top", "T", r"\intercal", r"\mathsf{T}"]),
    st.sampled_from(["||x||", r"\|x\|", r"\lVert x\rVert"]),
    st.sampled_from(["||x||", r"\|x\|", r"\lVert x\rVert"]),
)
def test_transpose_and_norm_equivalence_is_symmetric_and_preserves_existing_matches(a, b, norm, other):
    left, right = f"A^{{{a}}}+{norm}", f"A^{{{b}}}+{other}"
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]
    assert equations.appears(left, f"${left}$")[0]


@given(
    st.sampled_from(
        [
            (r"x\leq y", r"x\le y"),
            (r"A^{T}", r"A^T"),
            (r"\|x\|", r"\lVert x\rVert"),
            (r"|a||b|", r"\lvert a\rvert\lvert b\rvert"),
        ]
    )
)
def test_equation_forms_equal_before_these_folds_remain_equal(pair):
    left, right = pair
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@given(st.text("→⟶↦⟼←⟵⇒⟹⇐⟸⇔⟺↔⟷∪⋃∩⋂⊕⨁⊗⨂⊙⨀∨⋁∧⋀⊔⨆Σ∑Π∏⊲◃⊳▹⊊⫋⊋⫌⊆⫅⊇⫆∙·⟦⟧[]x"))
def test_rendered_math_aliases_are_idempotent_and_preserve_equal_strings(text):
    folded = text.translate(eq_symbols.MATH_ALIASES)
    assert folded.translate(eq_symbols.MATH_ALIASES) == folded
    assert folded == "".join(text).translate(eq_symbols.MATH_ALIASES)


@given(st.sampled_from(["x", "α", "1", "xy", "script:x"]), st.sampled_from(["ˉ", "‾", "⃗", "→", "ˇ"]))
def test_single_accent_fold_is_idempotent(base, accent):
    base_tokens = list(base) if base == "xy" else [base]
    folded = eq_symbols._accent(base_tokens, [accent])
    assert eq_symbols._accent(base_tokens, folded) == folded


@given(
    st.sampled_from(
        [
            (r"\bar{x}", r"\overline{x}"),
            (r"\vec{x}", r"\overrightarrow{x}"),
            ("a⟶b", "a→b"),
            ("⋃_i", "∪_i"),
            (r"\Sigma_{i=1}", r"\sum_{i=1}"),
            ("a⊲b", "a◃b"),
            ("a⫅b", "a⊆b"),
            ("W⟦z⟧", "W[[z]]"),
        ]
    )
)
def test_each_new_equation_fold_is_symmetric(pair):
    left, right = pair
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@given(
    st.sampled_from(
        [
            (r"\left<x\right>", r"\langle x\rangle"),
            ("ℝ", r"\mathbb{R}"),
            ("𝔤", r"\mathfrak{g}"),
            ("𝑥", "x"),
            ("x″", "x''"),
            ("5%+3", r"5\%+3"),
            ("ϱ", r"\rho"),
            ("ϰ", r"\kappa"),
            (r"\iint f", r"\int\!\int f"),
            (r"x^{}", "x"),
            (r"\mbox{hi}", r"\text{hi}"),
            (r"\mathds{R}", r"\mathbb{R}"),
            (r"a=b\\c=d", r"\begin{aligned}a&=b\\c&=d\end{aligned}"),
        ]
    )
)
def test_more_math_forms_are_symmetric_and_preserve_their_own_match(pair):
    left, right = pair
    assert equations.symbols(left, True) == equations.symbols(right, True)
    assert equations.appears(left, f"$${right}$$")[0]
    assert equations.appears(right, f"$${left}$$")[0]
    assert equations.appears(left, f"$${left}$$")[0]


def paragraphs(xs: list[str]) -> str:
    return "".join(f"<p>{_html.escape(x, quote=False)}</p>" for x in xs)


# Note: the filler must not repeat a word or a line (a `no_excess_repeats` answer rightly fails a
# page whose filler
# is the excess: `lorem lorem ...` around it), so the paragraphs around an answer are drawn from one list of
# distinct tokens and cut in two.
DISTINCT = st.lists(st.one_of(WORD, MARK), max_size=24, unique=True)


def around(tokens: list[str], cut: int) -> tuple[list[str], list[str]]:
    """The distinct tokens cut in a paragraph before and one after (a token of its own for each four)."""
    cut = min(cut, len(tokens))
    group = lambda xs: [" ".join(xs[i : i + 4]) for i in range(0, len(xs), 4)]
    return group(tokens[:cut]), group(tokens[cut:])


@given(st.sampled_from(SURROUNDABLE), DISTINCT, st.integers(0, 24))
def test_an_answer_passes_with_paragraphs_around_it(t, tokens, cut):
    # A blank field has nothing written after its label (docs/scoring/present-text.md:680, :695;
    # every draw after it
    # fails, `test_any_text_after_a_blank_fields_label_fails_it...` M697): it draws text before only.
    cut = len(tokens) if t.test_type == "blank_field" else cut
    before, after = around(tokens, cut)
    [v] = scorer.score({"html": paragraphs(before) + answer(t)["html"] + paragraphs(after)}, [t])
    assert v.result == "pass", v.why


@given(st.sampled_from(INLINE_TESTS), DISTINCT_APART, st.integers(0, 24))
def test_an_answer_passes_with_text_around_it_in_its_paragraph(t, tokens, cut):
    before, after = (" ".join(x) for x in (tokens[:cut], tokens[cut:]))  # (distinct words, as above)
    h = answer(t)["html"]
    if t.test_type == "blank_field":
        # a blank field has nothing after its label and nothing before it in its paragraph
        # (present-text.md:680,
        # :695, :717; M697): its text goes in a paragraph before it
        [v] = scorer.score({"html": f"<p>{_html.escape(' '.join(tokens), quote=False)}</p>{h}"}, [t])
        assert v.result == "pass", v.why
        return
    head, tail = h[: -len("</p>")].replace("<p>", f"<p>{_html.escape(before, quote=False)} ", 1), "</p>"
    [v] = scorer.score({"html": f"{head} {_html.escape(after, quote=False)}{tail}"}, [t])
    assert v.result == "pass", v.why


@given(TOKENS.filter(bool), st.data())
def test_text_folds_the_same_however_an_output_splits_it_into_blocks(tokens, data):
    # Note: a block bounds a math span ("<p>$a</p><p>b$</p>" is not one), so with dollars the split matters.
    assume(not any("$" in x for x in tokens))
    cuts = sorted(data.draw(st.sets(st.integers(1, max(1, len(tokens) - 1)), max_size=len(tokens) - 1)))
    tag = data.draw(st.sampled_from(["p", "td", "li", "div"]))
    lines = [" ".join(tokens[i:j]) for i, j in zip([0, *cuts], [*cuts, len(tokens)], strict=True)]
    # Note: a block break stops a leader run, so a split between two leader characters rightly changes the
    # fold (`test_a_block_break_stops_a_leader_run`).
    ends = [(a.rstrip()[-1:], b.lstrip()[:1]) for a, b in itertools.pairwise(lines)]
    assume(not any(x in "._-—" and y in "._-—" for x, y in ends if x and y))
    html = "".join(f"<{tag}>{_html.escape(x, quote=False)}</{tag}>" for x in lines)
    assert fold.fold(views.text(html)) == fold.fold(" ".join(tokens))


def math_test():
    """The first test whose answer holds `$U$`; skips when the set has none."""
    found = [t for t in HTML_TESTS if "$U$" in answer(t)["html"]]
    return found[0] if found else pytest.skip("no math test in this set")


def test_a_long_price_paragraph_before_math_does_not_take_the_maths_dollar():
    t = math_test()
    [v] = scorer.score({"html": f"<p>$5.00 {'a' * 100}</p>" + answer(t)["html"]}, [t])
    assert v.result == "pass", v.why


def html_page(s: str) -> views.Html:
    return views.html(f"<p>{s}</p>")


def written(digits: str, sep: str, frac: str, negative: bool, percent: bool) -> str:
    """`digits` as a page prints them: thousands marked by `sep`, a decimal part, a sign, a percent."""
    groups = [digits[max(0, i - 3) : i] for i in range(len(digits), 0, -3)][::-1]
    return f"{'-' if negative else ''}{sep.join(groups)}{'.' + frac if frac else ''}{'%' if percent else ''}"


@given(
    st.integers(1_000, 10**9).map(str),
    st.sampled_from([",", " ", ""]),
    st.sampled_from(["", "5", "25"]),
    st.booleans(),
    st.booleans(),
    st.integers(0, 9),
    PARAGRAPH,
)
def test_a_number_is_found_as_written_and_never_with_a_digit_changed(digits, sep, frac, neg, pct, i, before):
    i %= len(digits)
    changed = digits[:i] + str((int(digits[i]) + 1) % 10) + digits[i + 1 :]
    assume(changed[0] != "0")
    s, other = written(digits, sep, frac, neg, pct), written(changed, sep, frac, neg, pct)

    def page(x):
        return views.html(f"<p>{_html.escape(before, quote=False)}</p><p>{x}</p>")

    assume(numbers.number(s) is not None and not text_claims.found(text_claims.Number(s), page(""))[0])
    assert text_claims.found(text_claims.Number(s), page(s))[0]
    assert not text_claims.found(text_claims.Number(s), page(other))[0]


@given(st.integers(1, 10**9).map(str), st.text("0123456789", min_size=1, max_size=3), st.booleans())
def test_digits_inside_a_longer_digit_run_are_not_present(digits, glue, front):
    page = html_page(glue + digits if front else digits + glue)
    assert not runners.present(text_claims.Present(text_claims.Text(digits, 0)), page)[0]


@given(st.integers(1, 10**6).map(str), st.text("0123456789", min_size=1, max_size=3), st.booleans())
def test_an_order_item_with_a_digit_glued_on_never_passes(digits, glue, front):
    item = f"{digits}. Alpha" if front else f"Alpha {digits}"
    glued = f"{glue}{item}" if front else f"{item}{glue}"
    page = html_page(f"{glued} then Omega")
    assert not text_claims.order(text_claims.Order(item, "Omega", 0), page)[0]


@given(st.lists(WORD, min_size=2, max_size=8).map(" ".join), st.data())
def test_text_within_its_edits_is_found(text, data):
    k = data.draw(st.integers(1, max(1, len(text) // 5)))
    edits = data.draw(
        st.lists(
            st.tuples(st.integers(0, len(text) - 1), st.sampled_from("sid")),
            min_size=k,
            max_size=k,
            unique_by=lambda e: e[0],
        )
    )
    out = list(text)
    for i, kind in sorted(edits, reverse=True):
        if kind == "s":
            out[i] = "#"
        elif kind == "i":
            out.insert(i, "#")
        else:
            del out[i]
    # Note: an edit that changes, splits or drops a number (a run of digits) is beyond any budget.
    kept = re.findall(r"\d+", text) == re.findall(r"\d+", "".join(out))
    # And so is one that changes the role of an identifier: `A7` is a word with a digit, `#7` a mark
    # and a number
    # (see docs/scoring/present-text.md), so a draw that edits such a word or the blank before it is left out
    identifiers = [m.span() for m in re.finditer(r"[^\W\d_]+\d+|\d+[^\W\d_]+", text)]
    assume(not any(a - 1 <= i <= b for i, _ in edits for a, b in identifiers))
    # And a space replaced by a character is two edits, not one: the deleted space is charged (rule SP)
    # and the new character is an insertion, so that draw is left out as well
    assume(not any(kind == "s" and text[i] == " " for i, kind in edits))
    # `chain` (a mutation that makes or breaks a number, sign or unit is a role change, `A7` -> `#7`)
    # reads a role change as an edit
    # beyond any budget: the old reading of this law holds with `chain` off
    # And a word whose letters are all deleted also loses its blank, which is charged (rule SP:
    # `lorem sed ut` needs 3 edits, not 2, to reach `lorem sed`): the budget of the draw is its
    # edits plus one per
    # wholly deleted word
    deleted = {i for i, kind in edits if kind == "d"}
    wholly = sum(1 for m in re.finditer(r"\S+", text) if set(range(*m.span())) <= deleted)
    page = views.html(f"<p>{''.join(out)}</p>")
    assert text_claims.found(text_claims.Text(text, k + wholly), page)[0] is kept


TAG = st.sampled_from(
    [
        "<table>",
        "</table>",
        "<tr>",
        "</tr>",
        "<td>",
        "</td>",
        "<th>",
        "</th>",
        "<td rowspan='3'>",
        "<td colspan='0'>",
        "<td colspan='999'>",
        "<td rowspan='x'>",
        "<p>",
        "</p>",
        "<br>",
        "<ol start='0'>",
        "<li>",
        "</ol>",
        "<sup>",
        "<img alt='a'>",
        "<input type=checkbox checked>",
        "<math>",
        "</math>",
        "<math display='block'><mi>x</mi></math>",
        "$$",
        "\\[",
        "\\]",
        "\\(",
        "\\)",
        "{",
        "}",
        "^",
        "\\frac",
        "&#0;",
        "&amp;",
        "&#x1F600;",
        "\x00",
        "| a |",
        "|---|",
        "**",
        "# ",
        "\n",
        "​",
        "٣",
        "汉",
    ]
)


@given(st.sampled_from(HTML_TESTS), st.lists(st.one_of(WORD, MARK, TAG), max_size=40).map("".join))
def test_no_html_is_graded_an_error(t, html):
    [v] = scorer.score({"html": html}, [t])
    assert v.result != "error", v.why


@pytest.mark.skipif(not LIVE, reason="needs the dataset: set OPB_DATASET to its root")
def test_the_real_tests_with_an_edit_budget_are_the_ones_the_certificate_counts():
    """M23b's entry and present-text.md count the real tests that carry a `max_diffs` of 1 or more."""
    present = [
        t
        for t in TESTS
        if isinstance(t.params, text_claims.Present) and isinstance(t.params.content, text_claims.Text)
    ]
    cells = [t for t in TESTS if isinstance(t.params, table_cells.TableCell)]
    assert (len(present), sum(t.params.content.max_diffs >= 1 for t in present)) == (37604, 1860)
    assert (len(cells), sum(t.params.max_diffs >= 1 for t in cells)) == (24349, 0)
