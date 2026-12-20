"""What follows from the three homes (`presets`) in the exact order of docs/scoring/laws.md §7."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from scorers.test_never_raises import TESTS

from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import blank_fields, runners, schema, text_claims

from .conftest import witness_check, witness_note
from .registry import CountingScorer, ans_html, esc, mismatch, mk_test, run_law, verdict_word


def test_absent_is_never_present():
    """At k_a = floor(0.25 * |fold(g)|) on the visible projection, absent is the exact negation of present."""

    def check(t, p, sc: CountingScorer):
        assert p.claim_text is not None
        pres = mk_test(f"{t.id}_p", "present", {"content": {"text": p.claim_text, "max_diffs": p.k}})
        for html in (
            f"<p>{esc(p.claim_text)}</p>",
            f'<img alt="{esc(p.claim_text)}"><p>Other.</p>',
            f'<p>{esc(p.claim_text)[:4]}<img alt="x">{esc(p.claim_text)[4:]}</p>',
            f"<p><s>{esc(p.claim_text)}</s></p>",
            f'<span style="display:none">{esc(p.claim_text)}</span><p>Other.</p>',
        ):
            va, _ = sc.verdict({"html": html}, t)
            vp, _ = sc.verdict({"html": html}, pres)
            if va != (not vp):
                witness_note(
                    mismatch(
                        html,
                        verdict_word(not vp),
                        verdict_word(va),
                        f"present gave {verdict_word(vp)} at equal budget k={p.k}",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="absent_is_never_present",
        statement="At k_a = floor(0.25 * |fold(g)|), read at Words, absent passes iff present fails.",
        home="presets",
        cost_contract="O(1)·V (8 calls)",
        domain=lambda p, t: p.preset == "absent" and p.claim_text is not None,
        check=check,
        allow_empty_in_gold_cell=True,
    )


def test_absent_rejects_near_miss_readings_within_its_near_miss_budget():
    """Absent uses its near-miss budget floor(0.25 * |fold(g)|), rejecting wrapped and near-miss readings."""
    reading = "Chapter 4. The harbor at night"
    self_str = "A self-aware system has no self-doubt"
    # Wrapped and near-miss readings within the absent budget must fail absent (return False)
    for claim_s, html in (
        (reading, "<p>Chapter 4. The harbour at night</p>"),
        (reading, "<p>Chapter 4. The har- bor at noon</p>"),
        (reading, "<p>Chapter 4. The har bor at night</p>"),
        (reading, "<p>Chapter 4. The harbor at nigh t</p>"),
        (reading, "<p>Chapter 4. The har- bor at night</p>"),
        (reading, "<p>Chapter 4. The harbor at night</p>"),
        (self_str, "<p>A selfaware system has no self-doubt</p>"),
        (self_str, "<p>A self- aware system has no selfdoubt</p>"),
    ):
        a_ok = text_claims.absent(schema.Absent(schema.Text(claim_s, 0)), views.html(html))[0]
        with witness_check(locals()):
            assert a_ok is False, (claim_s, html, a_ok)
    # Distant unrelated prose outside the near-miss budget passes absent (return True)
    assert text_claims.absent(
        schema.Absent(schema.Text(reading, 0)),
        views.html("<p>Completely unrelated prose on the page.</p>"),
    )[0]


_PA_PLACES = {
    "paragraph": lambda x: f"<p>Before.</p><p>{x}</p><p>After.</p>",
    "inline": lambda x: f"<p>Before; {x}; after</p>",
    "table cell": lambda x: f"<table><tr><td>Name</td><td>{x}</td></tr></table>",
    "list item": lambda x: f"<ul><li>One</li><li>{x}</li></ul>",
    "heading": lambda x: f"<h2>{x}</h2><p>Body.</p>",
    "written twice": lambda x: f"<p>{x}</p><p>Then.</p><p>{x}</p>",
    "markdown": lambda x: markdown.to_html(f"Before.\n\n{x}\n\nAfter."),
}
_PA_LETTER = re.compile(r"[^\W\d_]")
# a 1 to 3 letter run beside a number (`Lot 17`, `17 kg`) is part of that quantity: an atomic cell no edit
# reaches
_PA_QTY_LETTERS = re.compile(r"\b[^\W\d_]{1,3}\s?\d|\d\s?[^\W\d_]{1,3}\b")


@given(
    st.sampled_from(
        [
            "Johnathan Quincy Smithers",
            "Chapter 4. The harbor at night",
            "Margarethe von Altenburg-Hesse",
            "Received from the Treasurer",
            "The meeting is adjourned sine die.",
            "Signed in the presence of witnesses",
            "Dr. Aurelio Benedetti-Ruiz Jr.",
            "Lot 17, Block C, Plan 4402",
            "Not to be removed from the library",
            "Second reading: amended clause four",
            "Patient refused the procedure",
            "Estimated arrival: early spring",
        ]
    ),
    st.data(),
    st.sampled_from(list(_PA_PLACES)),
)
def test_a_near_copy_within_the_absent_budget_fails(x, data, place):
    """Proposition: Absent is never present (from test_present_absent.py — near copy within absent budget
    fails)."""
    md = text_claims.absent_budget(x)
    in_qty = {i for m in _PA_QTY_LETTERS.finditer(x) for i in range(m.start(), m.end())}
    spots = [i for i, c in enumerate(x) if _PA_LETTER.match(c) and i not in in_qty]
    k = data.draw(st.integers(1, min(md, len(spots))))
    chosen = sorted(data.draw(st.lists(st.sampled_from(spots), min_size=k, max_size=k, unique=True)))
    if any(b - a < 2 for a, b in zip(chosen, chosen[1:], strict=False)):
        chosen = chosen[:1]
    near = "".join(("z" if c.lower() != "z" else "q") if i in chosen else c for i, c in enumerate(x))
    assert not text_claims.absent(schema.Absent(schema.Text(x, md)), views.html(_PA_PLACES[place](near)))[0]


def test_alt_text_is_ignored_by_absent_and_present():
    """Proposition: Same rendering, same verdict (from test_present_absent.py — img alt vs visible fill)."""
    x = "A sufficiently long hidden phrase"
    html = f'<p>Before.</p><img alt="{x}">'
    assert not text_claims.present(schema.Present(schema.Text(x, 0)), views.html(html))[0]
    assert text_claims.absent(schema.Absent(schema.Text(x, 0)), views.html(html))[0]
    # an image is a boundary for present and absent alike: absent is not present on any page
    for claim in ("hello world", x):
        page = views.html(f'<p>hello <img alt="unrelated"> world</p><p>{x}</p>')
        k_a = text_claims.absent_budget(claim)
        got = text_claims.present(schema.Present(schema.Text(claim, k_a)), page)[0]
        absent = text_claims.absent(schema.Absent(schema.Text(claim, 0)), page)[0]
        assert absent is not got


def test_number_verdict_rule_equals_exact_text():
    """A present.number claim gives the exact same verdict as present(Text(n, k=0, folded))."""

    def check(t, p, sc: CountingScorer):
        n = p.claim_text
        assert n is not None
        as_text = mk_test(f"{t.id}_txt", "present", {"content": {"text": n, "max_diffs": 0}})
        pages = [f"<p>{esc(n)}</p>", f"<p>{esc(n)}0</p>"]
        if " " in n:
            parts = n.split(" ", 1)
            pages.append(f"<table><tr><td>{esc(parts[0])}</td><td>{esc(parts[1])}</td></tr></table>")
        for page in pages:
            vn, _ = sc.verdict({"html": page}, t)
            vt, _ = sc.verdict({"html": page}, as_text)
            if vn != vt:
                witness_note(
                    mismatch(
                        page,
                        verdict_word(vt),
                        verdict_word(vn),
                        f"Text({n!r}, k=0) gave {verdict_word(vt)} "
                        f"while Number({n!r}) gave {verdict_word(vn)}",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="number_preset_equals_exact_text",
        statement="present(Number(n)) gives the same verdict as present(Text(n, k=0, Words)).",
        home="presets",
        cost_contract="O(1)·V (4-6 calls)",
        domain=lambda p, t: p.preset == "present.number" and p.claim_text is not None,
        check=check,
    )


def test_order_verdict_rule_implies_both_anchors_are_present():
    """Passing order(b, a) implies present(b) and present(a), with identical slash-delimited windows."""

    def check(t, p, sc: CountingScorer):
        b, a = t.params.before, t.params.after
        kb, ka = t.params.budgets
        pb = mk_test(f"{t.id}_pb", "present", {"content": {"text": b, "max_diffs": kb}})
        pa = mk_test(f"{t.id}_pa", "present", {"content": {"text": a, "max_diffs": ka}})
        ans = ans_html(t)
        vo, _ = sc.verdict({"html": ans}, t)
        vb, _ = sc.verdict({"html": ans}, pb)
        va, _ = sc.verdict({"html": ans}, pa)
        if vo and not (vb and va):
            return mismatch(ans, "fail", "pass", f"order passed while present(b)={vb}, present(a)={va}")
        if not (set(b.lower().split()) & set(a.lower().split())) and not vo:
            return mismatch(ans, "pass", "fail", "disjoint order failed on its own answer")
        if b == "0.23":
            slash_page = f"<p>{esc(b)}/0.14</p><p>{esc(a)}</p>"
            vb_s, _ = sc.verdict({"html": slash_page}, pb)
            va_s, _ = sc.verdict({"html": slash_page}, pa)
            vo_s, why_s = sc.verdict({"html": slash_page}, t)
            if vb_s and va_s and not vo_s:
                return mismatch(
                    slash_page,
                    "pass",
                    "fail",
                    why_s or "present found both anchors on slash-delimited text but order missed 'before'",
                )
        return None

    run_law(
        law_name="order_preset_implies_both_anchors_are_present",
        statement="order(b, a) implies present(b) and present(a) and shares identical windows with present.",
        home="presets",
        cost_contract="O(1)·V (3-6 calls)",
        domain=lambda p, t: p.preset == "order",
        check=check,
    )


@pytest.mark.parametrize(
    "text,page,n,found",
    [
        ("abc", "abc abd", 2, False),  # one copy only at no edit
        ("abc", "abc abc", 2, True),
        ("abc", "abc abc", 1, False),
    ],
)
def test_a_repeat_claim_counts_copies_at_no_edit(text, page, n, found):
    """Proposition: Repeat verdict rule agrees with present and absent (a count is defined at no edits: with a
    budget the loader refuses it, see the count propositions)."""
    from omni_parse_bench import score

    test = mk_test("rep", "repeat", {"content": {"text": text, "max_diffs": 0}, "count": {"value": n}})
    got = {r.id: r.result for r in score({"html": f"<p>{page}</p>"}, [test])}["rep"] == "pass"
    with witness_check(locals()):
        assert got is found, (text, page, n, got, found)


def test_repeat_verdict_rule_agrees_with_present_and_absent():
    """repeat(lo >= 1) implies present(0); repeat([0, 0]) passes when the mandatory count is 0, struck copies
    included."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        pres = mk_test(
            f"{t.id}_p",
            "present",
            {"content": {"number": txt} if p.is_number else {"text": txt, "max_diffs": 0}},
        )
        ans = ans_html(t)
        vr, _ = sc.verdict({"html": ans}, t)
        vp, _ = sc.verdict({"html": ans}, pres)
        if (p.lo or 0) >= 1 and vr and not vp:
            return mismatch(ans, "fail", "pass", f"repeat(lo={p.lo}) passed while present(k=0) failed")
        if p.lo == 0 and p.hi == 0 and not p.is_number:
            # a copy written only inside struck text is optional: the mandatory count is 0, so [0, 0] passes
            struck = f"<p>a <s>{esc(txt)}</s> b</p>"
            vr_s, _ = sc.verdict({"html": struck}, t)
            if not vr_s:
                return mismatch(struck, "pass", "fail", "repeat([0, 0]) failed on a copy that is only struck")
        return None

    run_law(
        law_name="repeat_preset_agrees_with_present_and_absent",
        statement="repeat(lo >= 1) implies present(0), and repeat([0, 0]) passes when the mandatory count is "
        "0.",
        home="presets",
        cost_contract="O(1)·V (2-5 calls)",
        domain=lambda p, t: p.preset == "repeat" and p.claim_text is not None,
        check=check,
        allow_empty_in_gold_cell=True,
    )


def test_blank_field_verdict_rule_implies_its_label_is_present():
    """Passing blank_field(label) implies present(label) at point folded and fails when the label is
    absent."""

    def check(t, p, sc: CountingScorer):
        label = p.claim_text or ""
        pres_label = mk_test(
            f"{t.id}_lbl",
            "present",
            {"content": {"text": label, "max_diffs": 0}},
        )
        ans = ans_html(t)
        vb, _ = sc.verdict({"html": ans}, t)
        vp, why_p = sc.verdict({"html": ans}, pres_label)
        if vb and not vp:
            return mismatch(ans, "fail", "pass", why_p or f"present(label={label!r}) failed")
        unrelated = "<p>Unrelated text without label.</p>"
        if sc.verdict({"html": unrelated}, t)[0]:
            return mismatch(unrelated, "fail", "pass", f"label {label!r} was absent from the output")
        return None

    run_law(
        law_name="blank_field_preset_implies_its_label_is_present",
        statement="Passing blank_field implies its label is present and fails whenever the label is missing.",
        home="presets",
        cost_contract="O(1)·V (3 calls)",
        domain=lambda p, t: p.preset == "blank_field" and p.claim_text is not None,
        check=check,
        allow_empty_in_gold_cell=True,
    )


# n-cell claims in scripts whose cells take several code points: Devanagari conjuncts, a Hangul jamo
# syllable, a ZWJ emoji, a letter with stacked combining marks (the Latin row is one code point a cell)
_CELLS = {
    4: ["abcd", "नमस्ते" + "ब", "한글한글", "👨‍👩‍👧" + "🙂🙂🙂", "ǟ̈́" + "b̃̃" + "cd"],
    7: ["abcdefg", "नमस्ते" + "बकरीमै", "👨‍👩‍👧" * 7, "ǟ̈́" * 7],
}


@pytest.mark.parametrize(
    "text,cells",
    [
        ("क्ष", 1),  # UAX #29 GB9c: an Indic conjunct (consonant, virama, consonant) is one cluster
        ("क्ष्म", 1),
        ("न्हि", 1),
        ("क्\u200dष", 1),  # with a ZWJ between
        ("👨\u200d👩\u200d👧", 1),  # GB11: a ZWJ emoji sequence
        ("🇫🇷🇩🇪", 2),  # GB12/13: regional indicators pair up
        ("🇫🇷🇩🇪🇮🇹", 3),
        ("\u1100\u1161\u11a8", 1),  # Hangul jamo L V T
        ("\uac00\uac01", 2),  # LV and LVT syllables are one each
        ("👍\U0001f3fd", 1),  # an emoji modifier
        ("e\u0301\u0323", 1),
        ("\u0d95\u0dca\u200d\u0dc2", 2),  # Sinhala is not in GB9c's scripts: two clusters at Unicode 18
    ],
)
def test_cells_are_uax29_extended_grapheme_clusters_of_the_declared_unicode(text, cells):
    """Proposition: A length-derived budget counts cells, not code points (a cell is an extended grapheme
    cluster of the declared Unicode version, conjuncts, ZWJ emoji, flags and Hangul included)."""
    from omni_parse_bench.reading import ucd

    assert len(ucd.clusters(text)) == cells, (text, cells)


def test_absent_excludes_a_copy_within_the_cell_budget_and_not_beyond_it_in_any_script():
    """Proposition: A length-derived budget counts cells, not code points. A 4-cell claim has k_a = 1: a
    copy one cell off is excluded, a copy two cells off is not, in Latin and in a script whose cells
    take several code points alike."""
    for claim, one, two in [
        ("abcd", "abxd", "axxd"),
        ("👨‍👩‍👧🙂🙂🙂", "👨‍👩‍👧🙂🙂😀", "👨‍👩‍👧🙂😀😀"),
        ("नमस्तेब", "नमस्तेक", "नमस्तेकक"),
    ]:
        for page, want in ((one, False), (two, True)):
            got = text_claims.absent(schema.Absent(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
            with witness_check(locals()):
                assert got is want, (claim, page, got, want)


def test_the_no_invented_run_counts_cells_not_code_points():
    """Proposition: a run counts cells, not code points. Nine invented Devanagari clusters (eighteen code
    points) are a run of nine and fail `run=9`; eight pass, whatever the script."""
    for invented, verdict in (
        ("नमस्ते" * 3, "fail"),
        ("नमस्ते" * 2 + "नम", "pass"),
        ("abcdefghi", "fail"),
        ("abcdefgh", "pass"),
    ):
        got = _guard(
            "no_invented_text",
            f"<p>{invented}</p>",
            {"content": {"text": "zzzz yyyy"}},
            run=9,
            min_span=1,
            edit_rate=10,
        )
        with witness_check(locals()):
            assert got == verdict, (invented, verdict, got)


_BF_LABELS = [
    ("Date of birth:", ("Date of", "birth:")),
    ("Nom du père :", ("Nom du", "père :")),
    ("Full name:", ("Full", "name:")),
]
_BF_STOP = "Place of birth:"
_BF_VALUES = ["Paris", "01/02/1990", "N/A", "<img src='x.png'>"]
_BF_BLANKS = ["", "  ", "<br>"]
# the field of a label is, outside a table, what stands after it up to its stop or the end of the page; in a
# table it is the rest of its own cell, then the cell to its right, or the cell below when the label is in a
# header row. Each shape writes the label, its field `field` and what stands past the field (`beyond`)
_BF_SHAPES = {
    "line": "<p>{label} {field} {beyond}</p>",
    "paragraphs": "<p>{label}</p><p>{field}</p><p>{beyond}</p>",
    "label then value cell": "<table><tr><td>{label}</td><td>{field}</td><td>{beyond}</td></tr></table>",
    "label and value in one cell": "<table><tr><td>{label} {field}</td><td>{beyond}</td></tr></table>",
    "header row": (
        "<table><tr><th>{label}</th><th>{stop}</th></tr><tr><td>{field}</td><td>{beyond}</td></tr></table>"
    ),
}


def _blank_field(label, page, stops=(_BF_STOP,)):
    claim = blank_fields.BlankField(schema.Text(label, 0), None, tuple(schema.Text(s, 0) for s in stops))
    return blank_fields.blank_after(claim, views.html(page))[0]


@pytest.mark.parametrize("shape", sorted(_BF_SHAPES))
@pytest.mark.parametrize("label,split", _BF_LABELS)
@pytest.mark.parametrize("value", _BF_VALUES)
def test_a_blank_field_is_blank_when_nothing_after_its_label_up_to_the_stop_is_text(
    shape, label, split, value
):
    """Proposition: A blank field reads its label's field. Outside a table the field runs to the next label or
    the end of the page; in a table it is the rest of the label's cell, then the cell to its right, or the
    cell below when the label is in a header row. An image fills it as text does, and what stands past it is
    another field's."""
    page = lambda field="", beyond="", lab=label: _BF_SHAPES[shape].format(
        label=lab, field=field, beyond=beyond, stop=_BF_STOP
    )
    with witness_check(locals()):
        for blank in _BF_BLANKS:
            assert _blank_field(label, page(field=blank)), "the label alone is blank"
        assert not _blank_field(label, page(field=value)), "a value in its field fills it"
        if shape in ("line", "paragraphs"):
            assert _blank_field(label, page(field=_BF_STOP + " " + value)), (
                "a value after the next label is its"
            )
            assert not _blank_field(label, page(beyond=value)), "outside a table the field runs to the stop"
        if shape == "paragraphs":
            assert _blank_field(label, page(lab="</p><p>".join(split))), "a split label is one label"
        if shape == "label then value cell":
            assert _blank_field(label, page(field="", beyond=value)), "a value past the field is another's"
            assert _blank_field(label, page(field=_BF_STOP, beyond=value)), (
                "a stop in the cell ends the field"
            )
        if shape == "label and value in one cell":
            assert not _blank_field(label, page(field="", beyond=value)), (
                "a blank rest of the cell leaves the cell to its right as the field"
            )
        if shape == "header row":
            assert _blank_field(label, page(field=_BF_STOP + " " + value)), "a stop in the cell below ends it"


@pytest.mark.parametrize("value", _BF_VALUES)
def test_a_blank_field_in_a_table_reads_only_its_own_cell_and_its_neighbour(value):
    """Proposition: A blank field reads its label's field (a label in a body row never reads a cell below
    it or two cells to its right; text before the label never counts; a later copy of the label stops
    the field)."""
    label = "Name:"
    left = f"<table><tr><td>{value}</td><td>{label}</td></tr></table>"
    below = f"<table><tr><td>{label}</td><td></td></tr><tr><td>{value}</td><td></td></tr></table>"
    far = f"<table><tr><td>{label}</td><td></td><td>{value}</td></tr></table>"
    twice = f"<table><tr><td>{label}</td><td>{label}</td><td>{value}</td></tr></table>"
    twice_blank = f"<table><tr><td>{label}</td><td>{label}</td><td></td></tr></table>"
    with witness_check(locals()):
        assert _blank_field(label, left), "a cell left of the label never counts"
        assert _blank_field(label, below), "a body row's field is not the cell below"
        assert _blank_field(label, far), "the field is the cell to the right, not the one past it"
        assert not _blank_field(label, twice), "the later copy of the label is filled (every copy is read)"
        assert _blank_field(label, twice_blank), "a later copy of the label stops the field"


_STRUCK_LABEL_PAGES = [
    ("<p>Na<s>me</s>: Paris</p>", False),  # a label's window may not use a struck cell, whatever its length
    ("<p>Na<s>me</s>: Name: </p>", True),
    # page, whether blank_field("Name:", stops=["Place:"]) passes
    ("<p><s>Name:</s> Name: </p>", True),
    ("<p>Name: <s>Name:</s></p>", True),
    ("<p><s>Name:</s> Paris</p>", False),
    ("<p>Name: <s>Place:</s></p>", True),
    ("<p>Name: <s>Place:</s> Paris</p>", False),
    ("<table><tr><td><s>Name:</s> Name:</td><td></td></tr></table>", True),
    ("<table><tr><td>Name:</td><td><s>Place:</s></td><td>Paris</td></tr></table>", True),
    ("<table><tr><td>Name:</td><td><s>Place:</s> Paris</td></tr></table>", False),
]


@pytest.mark.parametrize("page,passes", _STRUCK_LABEL_PAGES)
def test_a_struck_copy_of_a_label_is_neither_a_label_nor_a_stop(page, passes):
    """Proposition: A blank field is blank when only blanks stand after its label up to its stop (a label
    and a stop are found in the base reading: a struck copy of either is neither)."""
    with witness_check(locals()):
        assert _blank_field("Name:", page) is passes, (page, passes)


# ---- the text guards (no_invented_text, no_excess_repeats, page_near_empty): propositions of the verdict
# rules
# family ----
# The numbers are the per-test values the propositions declare; against code that still holds them as
# constants these
# tests are red until the guards are verdict rules over match and count.

_S1 = "The committee met on Monday to review the budget and the plans for the new library downtown."
_S2 = "Members asked for a second estimate before the vote."
_NUMBERS = "1,204,331.77 4,118 9,006,512 3,771.20 88,041 77,310 6,155 20,008 31,415 92,653"
_INVENTED = "Zorblax quantum frumious wibble snarf glorp tindle vexo plimth drasq nobwhit cleft yarn mopple"


def _guard(test_type, page, args=None, **declared):
    """The verdict word of one guard test (its declared numbers in `args`) on the output `page`."""
    from omni_parse_bench import score

    test = mk_test("guard", test_type, {**(args or {}), **declared})
    return {r.id: r for r in score({"html": page}, [test])}["guard"].result


_INV = {"content": {"text": f"{_S1} {_S2}"}}
_INV_N = {"run": 40, "min_span": 10, "edit_rate": 10}


@pytest.mark.parametrize(
    "page,want",
    [
        (f"<p>{_S1} {_S2}</p>", "pass"),
        (f"<p>{_S1} {_S2}</p><p>{_INVENTED}</p>", "fail"),
        (f"<p>{_S2}</p>", "pass"),  # a part of the gold only: no invention
        (f"<p>{_S1} {_S1}</p>", "pass"),  # copies are covered (their count is the other guard's)
        (
            f"<p>{_S1}</p><p>{_NUMBERS}</p>",
            "fail",
        ),
        (f"<p>{_S1}</p><p>{'-*+..' * 20}</p>", "pass"),  # no content cells
        ("<p></p>", "pass"),  # silence
    ],
)
def test_a_page_invents_text_when_a_run_of_its_content_cells_lies_in_no_covered_window(page, want):
    """Proposition: A page invents text when a run of its content cells lies in no covered window."""
    got = _guard("no_invented_text", page, _INV, **_INV_N)
    with witness_check(locals()):
        assert got == want, (page, got, want)


_HEADINGS = ["Summary", "Overview", "Contents", "Appendix", "Glossary", "Preface", "Epilogue", "Abstract"]
_INVENTED_HEADINGS = ["Zorblax", "Quantum", "Frumious", "Wibbles", "Snarfed", "Glorpix", "Tindles", "Vexomap"]


@pytest.mark.parametrize(
    "headings,want",
    [
        (_HEADINGS, "pass"),  # short units (under min_span) the gold prints verbatim are covered as wholes
        (_INVENTED_HEADINGS, "fail"),  # short invented units chain into a run
    ],
)
def test_a_short_unit_is_covered_only_as_a_whole(headings, want):
    """Proposition: A page invents text when a run of its content cells lies in no covered window (a covered
    window has at least min_span content cells or is the whole unit)."""
    page = "".join(f"<p>{h}</p>" for h in headings)
    got = _guard(
        "no_invented_text",
        page,
        {"content": {"text": " ".join(_HEADINGS)}},
        run=40,
        min_span=20,
        edit_rate=10,
    )
    with witness_check(locals()):
        assert got == want, (headings, got, want)


_PASSAGE16 = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi"
_PASSAGE15 = " ".join(_PASSAGE16.split()[:15])
_GOLD = f"{_S1} {_S2}"
_EXC = {"content": {"text": _GOLD}}


@pytest.mark.parametrize(
    "gold,page,want",
    [
        (_GOLD, f"<p>{_GOLD}</p>", "pass"),
        (f"{_S1} {_S1} {_S2}", f"<p>{_S1} {_S1} {_S2} {_S2}</p>", "pass"),  # the gold prints the run as often
        (_GOLD, f"<p>{_S1} {_S1} {_S2}</p>", "fail"),  # the run is written once more than the gold prints it
        (_GOLD, f"<p>{_GOLD}</p><p>{_PASSAGE16}</p><p>{_PASSAGE16}</p>", "fail"),
        (_GOLD, f"<p>{_GOLD}</p><p>{_PASSAGE15}</p><p>{_PASSAGE15}</p>", "pass"),  # a run below min_run
        (_GOLD, "<p></p>", "pass"),
    ],
)
def test_a_page_repeats_excessively_when_a_run_is_written_twice_and_each_cell_exceeds_the_gold(
    gold, page, want
):
    """Proposition: A page repeats excessively when a run is written twice and each of its cells exceeds the
    gold."""
    got = _guard("no_excess_repeats", page, {"content": {"text": gold}}, min_run=16)
    with witness_check(locals()):
        assert got == want, (page, got, want)


@pytest.mark.parametrize(
    "page,max_cells,want",
    [
        ("<p>12</p>", 2, "pass"),
        ("<p>123</p>", 2, "fail"),
        ("<p>e\u0301</p>", 1, "pass"),  # a base letter with its mark is one cell
        ("<p>\u0915\u093f</p>", 1, "pass"),
        ("<p><sup>1</sup></p>", 0, "fail"),  # skippable cells are free to omit, not free to write
        ("<p><del>x</del></p>", 0, "fail"),
        ("<p>\u2014</p>", 0, "pass"),  # a symbol is no content cell
        ("<ol><li><br></li></ol>", 0, "pass"),
    ],
)
def test_a_blank_page_yields_at_most_max_cells_content_cells(page, max_cells, want):
    """Proposition: A blank page yields at most max_cells content cells."""
    got = _guard("page_near_empty", page, {}, max_cells=max_cells)
    with witness_check(locals()):
        assert got == want, (page, max_cells, got, want)


@pytest.mark.parametrize(
    "guard,page,declared,want",
    [
        ("page_near_empty", "<figure><p>Axis</p></figure>", {"max_cells": 0}, "pass"),
        ("page_near_empty", '<p class="img-text">Axis</p>', {"max_cells": 0}, "pass"),
        ("page_near_empty", "<svg><text>12</text></svg>", {"max_cells": 0}, "pass"),
        ("page_near_empty", "<figure><img><figcaption>Fig 1</figcaption></figure>", {"max_cells": 0}, "fail"),
        ("page_near_empty", "<p>Axis</p>", {"max_cells": 0}, "fail"),  # no layout inference
        ("no_invented_text", f"<p>{_S1} {_S2}</p><figure><p>{_INVENTED}</p></figure>", _INV_N, "pass"),
        ("no_invented_text", f"<p>{_S1} {_S2}</p><p>{_INVENTED}</p>", _INV_N, "fail"),
        (
            "no_excess_repeats",
            f"<p>{_S1} {_S2}</p><figure><p>{_PASSAGE16}</p><p>{_PASSAGE16}</p></figure>",
            {"min_run": 16},
            "pass",
        ),
    ],
)
def test_the_text_guards_judge_the_page_outside_figure_regions(guard, page, declared, want):
    """Proposition: The text guards judge the page outside figure regions."""
    got = _guard(guard, page, _INV if guard != "page_near_empty" else {}, **declared)
    with witness_check(locals()):
        assert got == want, (guard, page, got, want)


@pytest.mark.parametrize("max_cells", [0, 1, 2, 5, 12])
def test_a_guard_law_holds_for_every_valid_value_of_the_guards_numbers_max_cells(max_cells):
    """Proposition: A blank page yields at most max_cells content cells, for every valid value of
    max_cells."""
    for cells in (0, 1, 2, 5, 6, 12, 13):
        got = _guard("page_near_empty", f"<p>{'x' * cells}</p>", {}, max_cells=max_cells)
        with witness_check(locals()):
            assert got == ("pass" if cells <= max_cells else "fail"), (cells, max_cells, got)


@pytest.mark.parametrize("min_run", [1, 2, 4, 16, 30])
def test_a_guard_law_holds_for_every_valid_value_of_the_guards_numbers_min_run(min_run):
    """Proposition: A page repeats excessively when a run is written twice and each of its cells exceeds the
    gold, for every valid value of min_run."""
    gold = {"content": {"text": "kept"}}
    for words in (1, 2, 4, 15, 16, 29, 30):
        passage = " ".join(f"w{n}x" for n in range(words))
        page = f"<p>kept</p><p>{passage}</p><p>{passage}</p>"
        got = _guard("no_excess_repeats", page, gold, min_run=min_run)
        with witness_check(locals()):
            assert got == ("fail" if words >= min_run else "pass"), (words, min_run, got)


@pytest.mark.parametrize(
    "scope,where,want",
    [
        ("text", "p", "fail"),
        ("text", "t", "pass"),  # an invented run in a table is outside a text scope
        ("table", "p", "pass"),
        ("table", "t", "fail"),
        (None, "p", "fail"),  # no scope named: text
        (None, "t", "pass"),
    ],
)
def test_a_page_invents_text_in_its_declared_scope(scope, where, want):
    """Proposition: A page invents text in its declared scope. The same invented run, once in a paragraph and
    once in a table; each scope judges only its own."""
    page = {
        "p": f"<p>{_S1} {_S2}</p><p>{_INVENTED}</p>",
        "t": f"<p>{_S1} {_S2}</p><table><tr><td>{_INVENTED}</td></tr></table>",
    }[where]
    declared = _INV_N | ({"scope": scope} if scope else {})
    got = _guard("no_invented_text", page, _INV, **declared)
    with witness_check(locals()):
        assert got == want, (scope, where, got, want)
    with pytest.raises(ValueError):
        mk_test("guard", "no_invented_text", _INV, {**_INV_N, "scope": "both"})


def test_a_guard_number_a_test_names_is_a_whole_number_the_loader_checks():
    """A guard's numbers are optional settings with named defaults; a number a test names is a whole number
    of 1 or more, and no_invented_text's min_span is at most its run."""
    for test_type, args, named in (
        ("no_invented_text", _INV, {"run": 40, "min_span": 10, "edit_rate": 10}),
        ("no_excess_repeats", _EXC, {"min_run": 16}),
    ):
        with witness_check(locals()):
            mk_test("guard", test_type, args)  # none named: accepted, the defaults read
            mk_test("guard", test_type, args, named)
        for name in named:
            with witness_check(locals()):
                with pytest.raises(ValueError):
                    mk_test("guard", test_type, args, {**named, name: 0})  # each at least one
    with pytest.raises(ValueError):
        mk_test("guard", "no_invented_text", _INV, {"run": 5, "min_span": 10})


@pytest.mark.parametrize("times", [40, 600])
def test_a_page_that_writes_a_passage_many_times_is_graded_by_the_tests_that_see_it(times):
    """Proposition: A page that writes a passage many times is graded by the tests that see it."""
    page = "<p>" + " ".join([_S1] * times) + "</p>"
    claim = {"content": {"text": _S1, "max_diffs": 0}}
    for test_type, args, t_settings, want in (
        ("present", claim, {}, "pass"),
        ("absent", {"content": {"text": "Zorblax quantum", "max_diffs": 0}}, {}, "pass"),
    ):
        test = mk_test("guard", test_type, args, t_settings)
        from omni_parse_bench import score

        got = {r.id: r for r in score({"html": page}, [test])}["guard"].result
        with witness_check(locals()):
            assert got == want, (test_type, times, got, want)
    got = _guard("no_excess_repeats", page, {"content": {"text": _S1}}, min_run=16)
    with witness_check(locals()):
        assert got == "fail", (times, got)


FORKS = [
    ("Related work here", "Related<sup>1</sup> work here"),
    ("Introduction to methods", "Introduc- tion to methods"),
    ("Total due now", "Total <s>x</s>due now"),
    ("كيف كتاب", "کیف کتاب"),
    ("Name 18505 end", "Name 1 8 5 0 5 end"),
    ("Total due 5", "Total due ........ 5"),
    ("Smith and Jones", "SMITH AND JONES"),
    ("Total 45% due", "Total 45 % due"),
    ("Smith and Jones", "Smith and Smith"),
]


@pytest.mark.parametrize(("gold", "page"), FORKS)
def test_present_repeat_and_order_agree_on_one_text(gold, page):
    """`present` finds the text, `repeat` of one finds one copy, and `order` of its first and
    last words agrees (`docs/scoring/laws.md` §7)."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import runners
    from omni_parse_bench.scorers.unit_tests import tests as parse

    def mk(kind, args):
        t = {
            "id": "a",
            "test_type": kind,
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": args,
            "settings": {},
        }
        return parse.parse("p", {"tests": [t]})[0].params

    def run(kind, params):
        return runners.run(kind, params, views.html(f"<p>{page}</p>"))[0]

    def a(s):
        return {"text": s, "max_diffs": 0}

    words = gold.split()
    first, last = " ".join(words[: len(words) // 2]), " ".join(words[len(words) // 2 :])
    present = run("present", mk("present", {"content": a(gold)}))
    assert run("repeat", mk("repeat", {"content": a(gold), "count": {"value": 1}})) == present, (
        "repeat forks from present"
    )
    if present:
        assert run("order", mk("order", {"before": a(first), "after": a(last)})), (
            "present finds it, order does not"
        )


NEGATIVE = frozenset(
    {
        "absent",
        "page_near_empty",
        "no_excess_repeats",
        "no_invented_text",
        "layout_absent",
        "max_tables",
        "empty_cell_ratio",
        "no_block_in_cell",
        "alt_text",
    }
)
SILENT_HTML = ["", "<p></p>", "<p> </p>", "<div><br></div>"]


@pytest.mark.parametrize("kind, test", TESTS, ids=[k for k, _ in TESTS])
def test_a_silent_output_passes_every_negative_claim_and_fails_every_positive_one(kind, test):
    """Proposition "A silent output passes every negative claim and fails every positive one"."""
    pages = SILENT_HTML if test.output_type == "html" else [None]
    for page in pages:
        view = views.html(page) if test.output_type == "html" else views.blocks([])
        verdict = runners.run(kind, test.params, view)[0]
        assert verdict is (kind in NEGATIVE), (
            f'Proposition "A silent output passes every negative claim and fails every positive one" broke: '
            f"{kind} on {page!r} gave {verdict}"
        )


def _law_list(label):
    """The test types the silent-output proposition names after `label`, from laws.md."""
    import re
    from pathlib import Path

    law = (Path(__file__).resolve().parents[2] / "docs" / "scoring" / "laws.md").read_text(encoding="utf-8")
    body = law.split("### A silent output passes every negative claim and fails every positive one")[1]
    line = next(row for row in body.split("\n") if row.startswith(f"- **{label}"))
    return set(re.findall(r"`(\w+)`", line.split(":**", 1)[1]))


def test_every_test_type_is_in_exactly_one_of_the_silent_laws_lists():
    """Proposition "A silent output passes every negative claim and fails every positive one": each test
    type is in exactly one of its two lists, and the lists are the ones the test holds."""
    passes, fails = _law_list("Passes on a silent output"), _law_list("Fails on a silent output")
    kinds = {k for k, _ in TESTS}
    assert not passes & fails, passes & fails
    assert kinds <= passes | fails, kinds - (passes | fails)
    assert passes | fails == kinds, (passes | fails) - kinds
    assert passes == set(NEGATIVE)
