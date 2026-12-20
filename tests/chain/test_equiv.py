"""`args.equiv`: a test's own equivalent characters (1.10.0)..

The rule: equality on eligible atoms (ordinary letters of text, single letter-like math symbol
atoms) after the
roles are classified and the level's fold is applied; nothing else changes. Scope: `present` (text,
absent, latex), `order`, `repeat` (text) and `table_cell` take the field; every other test type
refuses it at load.
"""

import pytest
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import chain, score
from omni_parse_bench.chain import equiv
from omni_parse_bench.scorers.unit_tests import tests as gold

IJ = [["I", "J"]]


def one(
    test_type: str,
    args: dict,
    settings: dict | None = None,
    equiv_: object = IJ,
    id: str = "t1",
    output: str = "html",
):
    a = dict(args)
    if equiv_ is not None:
        a["equiv"] = equiv_
    return gold.test(
        "p",
        {
            "id": id,
            "test_type": test_type,
            "output_type": output,
            "derivation": "rendered_source",
            "tags": [],
            "args": a,
            "settings": settings or {},
        },
    )


def txt(text: str, d: int = 0, **kw) -> dict:
    return {"text": text, "max_diffs": d, **kw}


def present(text: str, d: int = 0, equiv_: object = IJ, id: str = "t1", **kw):
    return one("present", {"content": txt(text, d, **kw)}, equiv_=equiv_, id=id)


def verdict(html: str, *tests) -> bool:
    return [v.result for v in score({"html": html}, list(tests))] == ["pass"] * len(tests)


def results(html: str, *tests) -> list[str]:
    return [v.result for v in score({"html": html}, list(tests))]


def p(s: str) -> str:
    return f"<p>{s}</p>"


# ------------------------------------------------------------------------------------------------
# 1. the loader


@pytest.mark.parametrize(
    "decl",
    [
        [["I", "J"]],
        [["I", "J"], ["v", "\\nu"]],
        [["ſ", "f"]],
        [["J", "I", "j"]],  # three members; the case pair is one class
    ],
)
def test_the_loader_takes_valid_classes(decl):
    t = present("Iune ſaid v", equiv_=decl)  # every class occurs in the claim
    assert t.args["equiv"] == decl


@pytest.mark.parametrize(
    "decl, why",
    [
        ([["I"]], "at least two"),  # singleton
        ([[]], "at least two"),  # empty class
        ([], "non-empty"),  # empty list
        ("IJ", "list of classes"),
        ([["I", "J"], "K"], "list of members"),
        ([["I", "I"]], "distinct"),  # duplicate
        ([["v", "\\nu", "ν"]], "distinct"),  # equivalent after alias decoding: \nu is ν
        ([["I", "J"], ["J", "K"]], "overlap"),
        ([["I", "J"], ["i", "k"]], "case"),  # collide after the Words fold
        ([["1", "7"]], "protected"),  # digits
        ([["-", "+"]], "protected"),  # signs
        ([["−", "–"]], "protected"),  # dash variants
        ([["$", "€"]], "protected"),  # currency
        ([["%", "‰"]], "protected"),  # percent signs
        ([["·", "-"]], "protected"),  # a dash is no punctuation mark of a class
        ([["·", "("]], "protected"),  # nor a bracket
        ([["·", "a"]], "mixes letters and punctuation"),
        ([["I", "."]], "mixes letters and punctuation"),
        ([["I", " "]], "protected"),  # whitespace
        ([["I", "​"]], "protected"),  # format characters
        ([["I", "("]], "protected"),  # delimiters
        ([["I", "²"]], "protected"),  # script markers
        ([["I", "ab"]], "one grapheme"),  # multi-grapheme
        ([["I", "\\foo"]], "one symbol"),  # an unknown KaTeX command draws nothing
        ([["I", "\\frac"]], "one symbol"),  # structural
        ([["I", "\\mathfrak{J}"]], "one symbol"),  # multi-symbol / structural
        ([["I", ""]], "empty"),
        ([["I", 7]], "list of members"),
        ([["ſ", "s"]], "redundant"),  # NFKC already folds ſ to s
        ([["Z", "Q"]], "does not occur"),  # no member in the test's eligible claims
    ],
)
def test_the_loader_refuses_a_bad_declaration_naming_the_test_and_the_class(decl, why):
    with pytest.raises(ValueError, match=why) as e:
        present("Iune said v ſaid", equiv_=decl)
    assert "t1" in str(e.value)


@pytest.mark.parametrize(
    "decl, named",
    [
        ([["I", "I"]], "['I', 'I']"),
        ([["I", "J"], ["J", "K"]], "['J', 'K']"),
        ([["I", "J"], ["Z", "Q"]], "['Q', 'Z']"),
        ([["I", "\\foo"]], "\\foo"),
    ],
)
def test_an_error_names_the_offending_class(decl, named):
    with pytest.raises(ValueError) as e:
        present("Iune", equiv_=decl)
    assert named in str(e.value)


@pytest.mark.parametrize(
    "test_type, args, settings, output",
    [
        ("format", {"span": {"text": "Iune"}, "marks": {"value": {"bold": True}}}, {}, "html"),
        (
            "layout_kind",
            {"content": {"text": "Iune", "place": [[0, 0, 1, 1]]}, "kind": {"value": "text"}},
            {},
            "blocks",
        ),
        ("layout_absent", {"kinds": {"value": ["table"]}}, {}, "blocks"),
        ("page_near_empty", {"max": {"value": 5}}, {}, "html"),
        (
            "no_excess_repeats",
            {
                "content": {
                    "text": (
                        "Iune and the rest of the page with sixteen words so the test "
                        "can count some of them ok"
                    )
                },
            },
            {"min_run": 16},
            "html",
        ),
        ("blank_field", {"label": txt("Iune"), "printed": txt("__")}, {}, "html"),
        ("present", {"content": {"number": "1,240"}}, {}, "html"),
        ("repeat", {"content": {"number": "1,240"}, "count": {"value": 1}}, {}, "html"),
    ],
)
def test_every_other_type_refuses_the_field(test_type, args, settings, output):
    with pytest.raises(ValueError, match="equiv") as e:
        one(test_type, args, settings, output=output)
    assert "t1" in str(e.value)


def test_a_declaration_is_checked_before_role_dispatch():
    # `equiv` is no role of any type: it is never reported as an unknown role, and never passed on as one
    t = present("Iune")
    assert "equiv" not in t.params.content.text
    assert t.params == one("present", {"content": txt("Iune")}, equiv_=None).params


@pytest.mark.parametrize("point", [chain.CASED, chain.WORDS])
@pytest.mark.parametrize(
    "decl", [[["I", "J"], ["v", "\\nu"]], [["v", "\\nu"], ["J", "I"]], [["ν", "v"], ["I", "J"]]]
)
def test_the_composed_map_is_idempotent_and_independent_of_class_order(point, decl):
    e = equiv.parse("t1", decl)
    for sym in "IJvν":
        sym = (
            sym.lower() if point == chain.WORDS else sym
        )  # an atom as the point reads it: Words folds the case
        r = e.rep(point, sym)
        with witness_check(locals()):
            assert e.rep(point, r) == r
    i, j = ("i", "j") if point == chain.WORDS else ("I", "J")
    assert e.rep(point, i) == e.rep(point, j)
    assert e.rep(point, "v") == e.rep(point, "ν")
    assert e.rep(point, i) != e.rep(point, "v")
    assert e == equiv.parse("t1", [list(reversed(c)) for c in reversed(decl)])  # a normalized declaration
    assert hash(e) == hash(equiv.parse("t1", [list(reversed(c)) for c in reversed(decl)]))


def test_a_case_pair_in_one_class_stays_closed_at_every_point():
    e = equiv.parse("t1", [["I", "i", "J"]])
    assert e.rep(chain.CASED, "I") == e.rep(chain.CASED, "i") == e.rep(chain.CASED, "J")
    assert e.rep(chain.WORDS, "i") == e.rep(chain.WORDS, "j")


def test_no_gold_of_the_repository_declares_it():
    import pathlib

    root = pathlib.Path(__file__).parents[1]
    hits = [str(f) for f in root.rglob("*.json") if '"equiv"' in f.read_text(errors="ignore")]
    assert hits == []


# ------------------------------------------------------------------------------------ 2. present:
# three points, both directions


@pytest.mark.parametrize("claim, output", [("Iune", "June"), ("June", "Iune")])
@pytest.mark.parametrize("exact", [False, True])
def test_present_equivalence_is_symmetric_at_words_and_cased(claim, output, exact):
    kw = {"exact_case": True} if exact else {}
    assert verdict(p(output), present(claim, **kw))
    assert not verdict(p(output), present(claim, equiv_=None, **kw))  # no declaration: no cross-test state


@pytest.mark.parametrize("claim, output", [("Iune", "June"), ("June", "Iune")])
def test_cased_point_equivalence_on_the_chain(claim, output):
    g, o = chain.tokens_of_gold(claim), chain.tokens_of_output(p(output))
    assert not chain.match(g, o, chain.CASED, 0)
    with equiv.using(equiv.parse("t1", IJ)):
        assert chain.match(g, o, chain.CASED, 0)
        assert chain.equal(g, o, chain.CASED, 0)
    assert not chain.match(g, o, chain.CASED, 0)  # the context ends with the block


def test_cased_keeps_its_case_and_words_its_own_rules():
    assert not verdict(p("june"), present("Iune", exact_case=True))
    assert verdict(p("june"), present("Iune"))  # Words folds the case
    assert verdict(p("JUNE"), present("Iune"))


def test_an_ordinary_edit_budget_still_works_and_is_not_widened():
    assert verdict(p("June dax"), present("Iune day", 1))
    assert not verdict(p("Jun dax"), present("Iune day", 1))
    assert not verdict(p("Kune day"), present("Iune day", 0))


def test_a_class_is_transitive_and_the_member_set_is_the_whole_relation():
    t = present("Iune Kate", equiv_=[["I", "J", "K"]])
    assert verdict(p("June Kate"), t) and verdict(p("Kune Iate"), t) and verdict(p("June Jate"), t)
    assert not verdict(p("Lune Kate"), t)


def test_the_field_does_not_leak_into_the_next_test_in_either_order():
    a, b = present("Iune"), present("Iune", equiv_=None, id="t2")
    for order in ((a, b), (b, a), (a, b), (b, a)):
        got = dict(zip([t.id for t in order], results(p("June"), *order), strict=True))
        with witness_check(locals()):
            assert got == {"t1": "pass", "t2": "fail"}
    two = present("Iune", equiv_=[["I", "K"]], id="t3")  # a different declaration on the same output
    assert results(p("June"), a, two) == ["pass", "fail"]
    assert results(p("Kune"), a, two) == ["fail", "pass"]


# ------------------------------------------------------------------------------------------- 3.
# roles are never mapped


def test_a_spaced_letter_after_a_number_is_a_word_and_maps_like_any_other_word():
    # there is no unit dictionary: a spaced run is an ordinary word, so the declared class maps it
    t = present("I paid 5 J")
    assert verdict(p("J paid 5 J"), t)
    assert verdict(p("I paid 5 I"), t)
    assert verdict(p("J paid 5 I"), t)


def test_long_s_and_f_work_as_ordinary_letters_and_s_unit_stays():
    # Option A2: no unit dictionary; `ſ` folds to `s` under NFKC, so `equiv=[['ſ','f']]` maps `s` to
    # `f` in `5 s` too
    t = present("ſaid 5 s", equiv_=[["ſ", "f"]])
    assert verdict(p("faid 5 s"), t)
    assert verdict(p("faid 5 f"), t)


@pytest.mark.parametrize(
    "claim, output",
    [
        ("100 I", "700 I"),  # a digit differs: never reachable through a class
        ("I 5%", "J 6%"),
        ("I -5", "J 5"),  # a sign
        ("I $5", "J €5"),  # currency
        ("I 1,000", "J 1.000"),  # a separator
        ("I 5 m²", "J 5 m"),  # unit exponent
        ("I 5 kg", "J 5 g"),
    ],
)
def test_quantities_signs_digits_currency_and_separators_stay_protected(claim, output):
    assert not verdict(p(output), present(claim))


def test_a_numeric_mark_stays_protected_and_the_neighbour_letter_matches():
    t = present("alpha [1] I")
    assert verdict(p("alpha [1] J"), t)
    assert not verdict(p("alpha [2] J"), t)


def test_an_output_mark_after_a_mapped_letter_follows_the_existing_policy_and_a_unit_with_an_exponent_stays():
    t = present("alpha I", equiv_=[["I", "Q"]])
    assert verdict("<p>alpha Q<sup>1</sup></p>", t)  # an output-only Mark: the existing level's policy
    # Option A2: without a unit dictionary, standalone `J<sup>1</sup>` (no preceding number) has
    # `<sup>1</sup>` as an optional mark
    assert verdict("<p>alpha J<sup>1</sup></p>", present("alpha I"))


def test_source_offsets_and_cell_edges_are_unchanged():
    g = chain.tokens_of_gold("Iune")
    o = chain.tokens_of_output(p("June"))
    with equiv.using(equiv.parse("t1", IJ)):
        ws = chain.windows(g, o, chain.WORDS, 0)
    assert [(w.first, w.last, w.lo, w.hi) for w in ws] == [
        (w.first, w.last, w.lo, w.hi) for w in chain.windows(chain.tokens_of_gold("June"), o, chain.WORDS, 0)
    ]


# --------------------------------------------------------------------------------------------- 4.
# absent, order, repeat, table_cell


ABS = "Iohnathan Quincy Smithers"  # 25 folded characters


def absent(text: str, equiv_: object = IJ):
    return one("absent", {"content": txt(text)}, {}, equiv_=equiv_)


def test_absent_and_present_use_the_same_witnesses_with_opposite_quantifiers():
    """Proposition "Absent is never present": absent is read at Words with budget k_a = absent_budget(text),
    whatever
    its
    max_diffs, and equals not-present at that budget, with or without the declared equivalence."""
    from omni_parse_bench.scorers.unit_tests import text_claims

    k_a = text_claims.absent_budget(ABS)
    assert k_a == 6
    page = p("Johnathan Quincy Smithers")
    assert not verdict(page, absent(ABS))  # the equivalent reading is on the page: absent fails
    assert verdict(page, present(ABS, k_a)) and not verdict(page, absent(ABS))
    # without the declaration the one-edit I/J copy is still within k_a, so absent still fails
    assert not verdict(page, absent(ABS, equiv_=None)) and verdict(page, present(ABS, k_a, equiv_=None))
    assert not verdict(page, present(ABS, equiv_=None))  # at k=0 alone it would not be found
    far = p("Nothing relevant to the case at all")
    # the existing nonempty gate stays
    assert verdict(far, absent(ABS)) and not verdict(far, present(ABS, k_a))


def test_absent_passes_an_empty_output():
    assert verdict("", absent(ABS))


def order(before: str, after: str, equiv_: object = IJ, d: int = 0):
    return one("order", {"before": txt(before, d), "after": txt(after, d)}, equiv_=equiv_)


def test_order_maps_each_claim_at_its_own_budget():
    t = order("Iune", "Easter")
    assert verdict(p("June then Easter"), t)
    assert not verdict(p("Easter then June"), t)
    assert not verdict(p("Kune then Easter"), t)
    assert not verdict(p("June then Easter"), order("Iune", "Easter", equiv_=None))
    t2 = one("order", {"before": txt("Iune day", 1), "after": txt("Easter", 0)})
    assert verdict(p("June dax then Easter"), t2) and not verdict(p("Jun dax then Easter"), t2)


def rep(text: str, n: int, equiv_: object = IJ):
    return one("repeat", {"content": txt(text), "count": {"value": n}}, {}, equiv_=equiv_)


def test_repeat_counts_distinct_source_witnesses_not_spellings():
    assert verdict(p("Iune June"), rep("Iune", 2))
    assert not verdict(p("June"), rep("Iune", 2))  # the declaration makes no extra witness
    assert verdict(p("June"), rep("Iune", 1))
    assert not verdict(p("Iune June"), rep("Iune", 1))  # a count has no direction: the extra copy now counts
    assert not verdict(p("Iune June"), rep("Iune", 2, equiv_=None))
    assert verdict(p("Iune June"), rep("Iune", 1, equiv_=None))


def test_repeat_does_not_count_a_unit_or_a_longer_word():
    assert not verdict(p("5 J Jx"), rep("I", 2))
    assert verdict(p("I paid"), rep("I", 1)) and verdict(p("J paid"), rep("I", 1))


def cell(text: str, headings=(("Month"),), equiv_: object = IJ, d: int = 0):
    args = {"cell": txt(text, d), "headings": [txt(h, d) for h in headings]}
    return one("table_cell", args, equiv_=equiv_)


TABLE = "<table><tr><th>Month</th><th>Year</th></tr><tr><td>June</td><td>2024</td></tr></table>"


def test_table_cell_text_and_locators_map_and_cell_boundaries_hold():
    assert verdict(TABLE, cell("Iune"))
    assert not verdict(TABLE, cell("Iune", equiv_=None))
    assert verdict(TABLE.replace("Month", "Mouth"), cell("Iune", headings=("Mouth",)))
    assert verdict(TABLE, cell("Iune", headings=("Month",)))
    assert not verdict(TABLE.replace("June", "Kune"), cell("Iune"))
    assert not verdict("<table><tr><th>Month</th></tr><tr><td>Ju</td><td>ne</td></tr></table>", cell("Iune"))


def test_a_table_cell_number_is_not_changed():
    t = one("table_cell", {"cell": txt("I 2024"), "headings": [txt("Month")]})
    assert verdict("<table><tr><th>Month</th></tr><tr><td>J 2024</td></tr></table>", t)
    assert not verdict("<table><tr><th>Month</th></tr><tr><td>J 2025</td></tr></table>", t)


# ------------------------------------------------------------------------------------------------- 5. math


def latex(tex: str, equiv_: object = IJ):
    return one("present", {"content": {"latex": tex}}, equiv_=equiv_)


def test_math_letter_atoms_map_after_symbol_resolution():
    assert verdict("<p>$v + 1$</p>", latex("\\nu + 1", equiv_=[["v", "\\nu"]]))
    assert verdict("<p>$\\nu + 1$</p>", latex("v + 1", equiv_=[["v", "\\nu"]]))
    assert verdict("<p>$ν + 1$</p>", latex("v + 1", equiv_=[["v", "\\nu"]]))
    assert not verdict("<p>$\\nu + 1$</p>", latex("v + 1", equiv_=[["v", "x"]]))


def test_math_fraktur_style_is_kept_and_compared_as_today():
    t = latex("\\mathfrak{I}")
    assert verdict("<p>$\\mathfrak{J}$</p>", t)
    assert not verdict("<p>$\\mathfrak{J}$</p>", latex("\\mathfrak{I}", equiv_=[["I", "K"]]))
    assert not verdict("<p>$J$</p>", t)  # styled against unstyled: the existing policy, unchanged


@pytest.mark.parametrize(
    "tex, page",
    [
        ("I^2", "J_2"),  # exponent against subscript
        ("I^2", "J^3"),  # a changed script digit
        ("I^{-2}", "J^{2}"),  # a changed sign
        ("I+1", "J-1"),
        (
            "\\sqrt{I}",
            "J",
        ),  # structure (a written `I/2` now reads as \\frac{I}{2} without the field, so a root is the case)
    ],
)
def test_math_structure_digits_signs_and_scripts_are_never_mapped(tex, page):
    assert not verdict(f"<p>${page}$</p>", latex(tex))


def test_math_equal_after_mapping_keeps_the_structure_it_had():
    assert verdict("<p>$J^2$</p>", latex("I^2"))
    assert verdict("<p>$\\frac{J}{2}$</p>", latex("\\frac{I}{2}"))


def test_comparison_is_after_symbol_resolution_not_replacement_in_raw_tex():
    # a command name holds the letters of a class, and is not rewritten: \mathbb{I} is no
    # \mathbb{J}'s spelling of anything
    assert not verdict("<p>$\\mathrm{J}\\iota$</p>", latex("\\mathrm{I}\\jmath"))


# ------------------------------------------------------------------------------------ 6.
# metamorphic relations, both directions


WORDS = ["Iune", "Iuly", "Iohn Iames"]


@pytest.mark.parametrize("claim", WORDS)
def test_swapping_the_spelling_of_the_output_flips_nothing_that_the_class_equates(claim):
    page = p(claim)
    swapped = p(claim.replace("I", "J"))
    t = present(claim, equiv_=IJ)
    assert verdict(page, t) and verdict(swapped, t)
    # and the same test read as the claim written the other way
    t2 = present(claim.replace("I", "J"), equiv_=IJ)
    assert verdict(page, t2) and verdict(swapped, t2)


@pytest.mark.parametrize("claim", ["Iune", "Iuly", "Iohn Iames"])
def test_removing_the_declaration_never_turns_a_fail_into_a_pass(claim):
    plain_t = present(claim, equiv_=None)
    declared = present(claim)
    for html in (p(claim), p(claim.replace("I", "J")), p(claim.replace("I", "K"))):
        if verdict(html, plain_t):
            with witness_check(locals()):
                assert verdict(html, declared)  # L1, tested: a witness without the declaration is still one


# --------------------------------------------------------------------------------------------- 7.
# the field absent changes nothing


@pytest.mark.parametrize(
    "claim, html",
    [
        ("Iune", "June"),
        ("5 J", "5 I"),
        ("alpha [1] I", "alpha [1] J"),
        ("x I", "x J"),
    ],
)
def test_without_the_field_the_loader_and_the_scorer_behave_as_before(claim, html):
    t = present(claim, equiv_=None)
    assert "equiv" not in t.args
    assert not verdict(p(html), t)
    assert verdict(p(claim), t)


# ------------------------------------------------- 8. roles: Code digits and aliases; metamorphic
# relations in dataset mode


def test_code_digits_stay_protected_beside_a_mapped_letter():
    t = present("I A-12b")
    assert verdict(p("J A-12b"), t)
    assert not verdict(p("J A-13b"), t)
    assert not verdict(p("J A-12c"), t)


def test_an_alias_introduces_no_unit_binding_and_exposes_no_inner_number():
    # a spaced `V` is an ordinary word whose case folds at Words, so it maps like `v`
    t = present("v 5 V", equiv_=[["v", "\\nu"]])
    assert verdict(p("ν 5 V"), t)
    assert verdict(p("ν 5 ν"), t)
    assert not verdict(p("ν 6 V"), t)


def test_a_gold_blank_page_gate_is_not_moved_by_the_field():
    blank = gold.test(
        "p",
        {
            "id": "b",
            "test_type": "page_near_empty",
            "output_type": "html",
            "derivation": "rendered_source",
            "tags": [],
            "args": {"max": {"value": 5}},
            "settings": {},
        },
    )
    assert results("", blank, absent(ABS)) == ["pass", "pass"]  # a bare negative passes on a gold-blank page
    assert results("", blank, absent(ABS, equiv_=None)) == ["pass", "pass"]
    assert (
        results("", absent(ABS)) == results("", absent(ABS, equiv_=None)) == ["pass"]
    )  # and passes on an empty output elsewhere


def test_dataset_mode_reads_the_field_from_a_gold_file_and_scores_it_per_test(tmp_path):
    doc = {
        "tests": [
            {
                "id": "a",
                "test_type": "present",
                "output_type": "html",
                "derivation": "rendered_source",
                "tags": [],
                "args": {"content": txt("Iune"), "equiv": [["J", "I"]]},
                "settings": {},
            },
            {
                "id": "b",
                "test_type": "present",
                "output_type": "html",
                "derivation": "rendered_source",
                "tags": [],
                "args": {"content": txt("Iune")},
                "settings": {},
            },
            {
                "id": "c",
                "test_type": "repeat",
                "output_type": "html",
                "derivation": "rendered_source",
                "tags": [],
                "args": {"content": txt("Iune"), "count": {"value": 2}, "equiv": [["I", "J"]]},
                "settings": {},
            },
        ]
    }
    import json

    path = tmp_path / "pg.json"
    path.write_text(json.dumps(doc))
    ts = gold.read(path)
    assert [t.equiv is not None for t in ts] == [True, False, True]
    assert [t.equiv for t in ts][0] == [t.equiv for t in ts][2]  # the same normalized declaration
    for html, want in (
        (p("Iune June"), ["pass", "pass", "pass"]),
        (p("June Iune"), ["pass", "pass", "pass"]),
        (p("June"), ["pass", "fail", "fail"]),
        (p("Iune"), ["pass", "pass", "fail"]),
    ):
        with witness_check(locals()):
            assert results(html, *ts) == want
    assert results(p("June"), *reversed(ts)) == ["fail", "fail", "pass"]


@pytest.mark.parametrize("claim", ["Iune and Iuly", "Iohn Iames", "alpha I beta"])
def test_the_relation_holds_in_both_directions_and_for_every_spelling_of_the_page(claim):
    flipped = claim.replace("I", "J")
    for gold_text, page_text in ((claim, flipped), (flipped, claim), (claim, claim), (flipped, flipped)):
        t = present(gold_text)
        with witness_check(locals()):
            assert verdict(p(page_text), t)
        with witness_check(locals()):
            assert verdict(f"<p>x</p><p>{page_text}</p>", t)
        with witness_check(locals()):
            assert verdict(f"<table><tr><td>{page_text}</td></tr></table>", t)


# --------------------------------------------- 9. a declaration only adds raw witnesses, Marks included


_PIECES = st.sampled_from(
    ["I", "J", "K", "a", "b", "ab", "Ia", "Jb", "[1]", "[2]", "[12]", " ", "  ", "5", "x"]
)
_TEXTS = st.lists(_PIECES, min_size=1, max_size=7).map("".join)
_CLASSES = st.sampled_from(
    [[["I", "J"]], [["I", "K"]], [["J", "K"], ["a", "b"]], [["I", "a"]], [["I", "J", "K"]]]
)


def _witnesses(gold_text: str, html: str, point: str, k: int, decl) -> set[int]:
    """The places a window ends: the search keeps, for each end, the cheapest window and the earliest one
    within `k` (law `match`), so a witness is where a window ends."""
    g, o = chain.tokens_of_gold(gold_text), chain.tokens_of_output(html)
    with equiv.using(None if decl is None else equiv.parse("t", decl)):
        return {w.last for w in chain.windows(g, o, point, k)}


@hyp_settings(max_examples=400, deadline=None)
@given(
    gold_text=_TEXTS, page=_TEXTS, decl=_CLASSES, k=st.integers(0, 2), cased=st.booleans(), wrap=st.booleans()
)
def test_l1_a_declaration_never_removes_a_witness_even_through_marks(gold_text, page, decl, k, cased, wrap):
    members = {m for c in decl for m in c}
    if not any(m in gold_text for m in members):
        return  # the loader would refuse the declaration: no test
    point, k = (chain.CASED, 0) if cased else (chain.WORDS, k)
    html = f"<p>{page}</p>" if not wrap else f"<p>{page[: len(page) // 2]}</p><p>{page[len(page) // 2 :]}</p>"
    try:
        eq = equiv.parse("t", decl)
    except ValueError:
        return  # a class that the folds make redundant or collide
    base = _witnesses(gold_text, html, point, k, None)
    declared = _witnesses(gold_text, html, point, k, decl)
    assert base <= declared, (gold_text, html, point, k, decl, base - declared, eq)


_WORD = st.sampled_from(["I", "J", "K", "a", "b", "ab", "Ia", "Jb", "x"])
_MARK = st.sampled_from(["[1]", "[2]", "[12]"])
_SPACED = st.builds(
    lambda ws, ms, sp: " ".join(
        w if i not in ms else f"{w} {ms[i]}" if sp else f"{w}{ms[i]}" for i, w in enumerate(ws)
    ),
    st.lists(_WORD, min_size=1, max_size=4),
    st.dictionaries(st.integers(0, 3), _MARK, max_size=2),
    st.booleans(),
)


@hyp_settings(max_examples=600, deadline=None)
@given(gold_text=_SPACED, page=_SPACED, decl=_CLASSES, k=st.integers(0, 3))
def test_l1_with_marks_and_spaces_beside_them(gold_text, page, decl, k):
    if not any(m in gold_text for c in decl for m in c):
        return
    base = _witnesses(gold_text, f"<p>{page}</p>", chain.WORDS, k, None)
    declared = _witnesses(gold_text, f"<p>{page}</p>", chain.WORDS, k, decl)
    assert base <= declared, (gold_text, page, decl, k)


def test_l1_the_reported_mark_case_keeps_its_witness():
    # present 'I a [1]' at 2 edits passes against '<p>J [1]</p>' without the field, and so with it:
    # the Mark law's
    # minimum is read under the costs without the declaration, which the declaration then only makes
    # cheaper to pay
    assert verdict("<p>J b [1]</p>", present("I ab [1]", 2, equiv_=None))
    assert verdict("<p>J b [1]</p>", present("I ab [1]", 2))
    assert verdict("<p>J [1]</p>", present("I [1]", 0))  # and a letter the class equates costs nothing
    assert not verdict("<p>J [2]</p>", present("I [1]", 0))  # a numeric Mark stays protected


@pytest.mark.parametrize(
    "bad", [[{"I": "J"}], [["I", {"a": 1}]], [["I", ["J"]]], {"I": "J"}, [None], [[None, "J"]], 5]
)
def test_a_malformed_member_is_a_load_error_naming_the_test(bad):
    with pytest.raises(ValueError, match="equiv") as e:
        present("Iune", equiv_=bad)
    assert "t1" in str(e.value)


# ---------------------------------------------------------------- 10. math roles (E1m): a unit set
# after a Number is protected


def test_an_italic_letter_after_a_number_is_a_variable_and_maps():
    assert verdict("<p>$5 J$</p>", latex("5 I"))
    assert verdict("<p>$5 I$</p>", latex("5 J"))


@pytest.mark.parametrize("unit", ["\\mathrm{%s}", "\\text{%s}", "\\operatorname{%s}"])
def test_a_unit_styled_letter_after_a_number_takes_the_unit_role_and_never_maps(unit):
    g, o = unit % "J", unit % "I"
    assert not verdict(f"<p>$5\\,{o}$</p>", latex(f"5\\,{g} + I"))  # `5 J` is not `5 I`
    assert verdict(f"<p>$5\\,{g} + J$</p>", latex(f"5\\,{g} + I"))  # the letter of the prose still maps


def test_a_letter_after_a_number_in_maths_is_a_letter_of_its_word_in_every_font():
    # a spacing command draws nothing
    # (laws.md#size-and-spacing-in-maths-draw-nothing-and-bracket-shape-counts): `5\,\mathrm{J}` reads `5J`,
    # as `5 J` does, an ordinary
    # word whose letter a declared class maps
    t = latex("5\\,\\mathrm{J} + I")
    assert verdict("<p>$5\\,\\mathrm{I} + I$</p>", t)
    assert verdict("<p>$5 I + I$</p>", t)
    assert verdict("<p>$5\\,\\mathrm{J} + J$</p>", t)
    assert verdict("<p>$5 J + I$</p>", t)
    t2 = latex("5\\,\\mathrm{I} + J")
    assert verdict("<p>$5\\,\\mathrm{J} + J$</p>", t2)


def test_a_letter_set_upright_but_not_after_a_number_is_a_variable():
    assert verdict("<p>$x + \\mathrm{J}$</p>", latex("x + \\mathrm{I}"))


def test_a_declaration_never_moves_the_bounds_of_a_window_the_page_already_gave():
    g, o = chain.tokens_of_gold("I J [1]"), chain.tokens_of_output("<p>I I [1]</p>")
    base = [tuple(w) for w in chain.windows(g, o, chain.WORDS, 1)]
    with equiv.using(equiv.parse("t", IJ)):
        declared = [tuple(w) for w in chain.windows(g, o, chain.WORDS, 1)]
    # it may only make a window cheaper: each end a window has, one still ends there, at no more cost
    for b in base:
        assert any(d[1] == b[1] and d[4] == b[4] and d[2] <= b[2] for d in declared), (b, declared)


# ----------------------------------------------------- 10. a member is also matched inside a
# grapheme cluster (Khmer)

KH = [["ឡ", "ទ្ប"]]  # LA and the conjunct DA + coeng + BA render alike
LAN, DBAN = "ឡាន", "ទ្បាន"  # a following vowel sign joins the cluster: ឡា + ន and ទ្បា + ន
NEAR = "ទាន"  # a different word: DA, not the conjunct


def test_the_khmer_class_loads_and_its_clusters_are_atoms_of_one_class():
    e = equiv.parse("t", KH)
    assert e.atom(chain.WORDS, "ឡា") == e.atom(chain.WORDS, "ទ្បា")
    assert e.atom(chain.WORDS, "ន") == "ន"  # no member in it: itself
    assert e.atom(chain.CASED, "ទ្បា") == e.atom(chain.CASED, "ឡា")
    assert present(LAN, equiv_=KH).equiv == e


@pytest.mark.parametrize("claim, page", [(LAN, DBAN), (DBAN, LAN), (LAN, LAN), (DBAN, DBAN)])
def test_present_matches_a_member_inside_a_cluster_at_budget_0(claim, page):
    assert verdict(p(page), present(claim, equiv_=KH))
    assert verdict(p(f"x {page} y"), present(claim, equiv_=KH))


@pytest.mark.parametrize("claim, page", [(LAN, DBAN), (DBAN, LAN)])
def test_order_repeat_and_table_cell_match_a_member_inside_a_cluster(claim, page):
    assert verdict(p(f"{page} then Easter"), order(claim, "Easter", equiv_=KH))
    assert not verdict(p(f"Easter then {page}"), order(claim, "Easter", equiv_=KH))
    assert verdict(p(page), rep(claim, 1, equiv_=KH))
    assert verdict(p(f"{page} {claim}"), rep(claim, 2, equiv_=KH))
    assert not verdict(p(page), rep(claim, 2, equiv_=KH))
    t = cell(claim, headings=("Month",), equiv_=KH)
    assert verdict(f"<table><tr><th>Month</th></tr><tr><td>{page}</td></tr></table>", t)


def test_a_near_miss_still_fails_at_budget_0_in_every_type():
    for gold_word, page in ((LAN, NEAR), (DBAN, NEAR)):
        with witness_check(locals()):
            assert not verdict(p(page), present(gold_word, equiv_=KH))
        with witness_check(locals()):
            assert not verdict(p(f"{page} then Easter"), order(gold_word, "Easter", equiv_=KH))
        with witness_check(locals()):
            assert not verdict(p(page), rep(gold_word, 1, equiv_=KH))
        with witness_check(locals()):
            assert not verdict(
                f"<table><tr><th>Month</th></tr><tr><td>{page}</td></tr></table>", cell(gold_word, equiv_=KH)
            )


def test_without_the_field_the_khmer_pair_is_two_words():
    for gold_word, page in ((LAN, DBAN), (DBAN, LAN)):
        with witness_check(locals()):
            assert not verdict(p(page), present(gold_word, equiv_=None))
        with witness_check(locals()):
            assert not verdict(p(f"{page} then Easter"), order(gold_word, "Easter", equiv_=None))
        with witness_check(locals()):
            assert not verdict(p(page), rep(gold_word, 1, equiv_=None))
        with witness_check(locals()):
            assert not verdict(
                f"<table><tr><th>Month</th></tr><tr><td>{page}</td></tr></table>",
                cell(gold_word, equiv_=None),
            )


def test_a_class_that_occurs_only_inside_a_cluster_is_found_and_a_stranger_is_refused():
    present(LAN, equiv_=KH)  # ឡ occurs inside the cluster ឡា
    with pytest.raises(ValueError, match="does not occur"):
        present(NEAR, equiv_=KH)  # ទាន holds neither member


def test_a_member_inside_a_cluster_keeps_the_roles_and_the_budget():
    assert verdict(p(f"{DBAN} 12"), present(f"{LAN} 12", equiv_=KH))
    assert not verdict(p(f"{DBAN} 13"), present(f"{LAN} 12", equiv_=KH))
    assert verdict(p(f"{DBAN} ab"), present(f"{LAN} ac", 1, equiv_=KH))  # the budget still pays one edit
    assert not verdict(p(f"{DBAN} ab"), present(f"{LAN} cd", 1, equiv_=KH))  # and not two


# ------------------------------------------------------------------------------- 1.11.1: punctuation classes

PUNCT = [["·", "."]]


def punct(text: str, d: int = 0, equiv_: object = PUNCT, id: str = "t1"):
    return present(text, d, equiv_=equiv_, id=id)


@pytest.mark.parametrize(
    "gold_text, page, ok",
    [
        ("doit tenir · Et dit", "doit tenir . Et dit", True),
        ("doit tenir . Et dit", "doit tenir · Et dit", True),
        ("doit tenir · Et dit", "doit tenir · Et dit", True),
        ("une cite ·", "une cite .", True),
        ("a·b", "a.b", True),  # glued between letters: the Sym token of its own
        ("doit tenir · Et dit", "doit tenir , Et dit", False),  # another mark
        ("doit tenir · Et dit", "doit tenir Et dit", False),  # the mark is not optional
        ("doit tenir · Et dit", "doit tenir o Et dit", False),  # nor a letter
        ("doit tenir · Et dit", "doit tenir ⸱ Et dit", False),  # a mark outside the class
        ("doit tenir · Et dit", "doit tenir . Ex dit", False),  # a changed letter beside it
    ],
)
def test_a_punctuation_class_reads_the_marks_alike_and_nothing_else(gold_text, page, ok):
    assert verdict(p(page), punct(gold_text)) is ok


@pytest.mark.parametrize(
    "gold_text, page",
    [
        ("doit tenir · Et dit", "doit tenir . Et dit"),
        ("a·b", "a.b"),
        ("une cite .", "une cite ·"),
    ],
)
def test_without_the_declaration_the_marks_stay_apart(gold_text, page):
    assert not verdict(p(page), present(gold_text, equiv_=None))


def test_a_punctuation_class_leaves_numbers_units_and_math_alone():
    t = punct("x 1.5 kg · y")
    assert not verdict(
        p("x 1,5 kg . y"), t
    )  # the decimal point is part of the number, never a mark of the class
    assert verdict(p("x 1.5 kg . y"), t)
    # an equation's symbols are never moved by a punctuation class: it does not occur in an equation claim
    with pytest.raises(ValueError, match="does not occur"):
        one("present", {"content": {"latex": "a \\cdot b = c"}}, equiv_=[["·", "."]])


def test_a_punctuation_class_must_occur_in_the_claim():
    with pytest.raises(ValueError, match="does not occur"):
        punct("doit tenir", equiv_=PUNCT)
