"""Pin every symbol-class call site refactored in Step 1 against its pre-Step-1 (`b4979829`) character set.

Rule: every site keeps its exact pre-Step-1 character set unless a documented rule
justifies the change for that role. Run directly (`python tests/support/test_step1_set_pins.py`) to print
every site's pre-Step-1 vs current set, or via pytest to assert the pins.
"""

from omni_parse_bench.reading import classes as C

# (site, pre_step1_chars, current_chars, doc_rule_or_None)
SITES: list[tuple[str, str, str, str | None]] = [
    # --- exact identity (no doc_rule changes these roles) ---
    ("reading/normalize.py:301 _DECIMAL_MIDDOT", "\u00b7\u2219", C.FOLD_DECIMAL_MIDDOTS, None),
    ("reading/reader/qtyscan.py:685 _SEPARATOR_HYPHENS", "-\u2010\u2011", C.HYPHENS, None),
    ("reading/reader/linescan.py:327 _scan_wrap_flat", "-\u2010\u2011", C.HYPHENS, None),
    ("reading/reader/foldmap.py:203 no_wrap", "-\u2010\u2011", C.HYPHENS, None),
    ("reading/normalize.py:456 _WRAP_HYPHEN", "-\u2010\u2011", C.HYPHENS, None),
    ("scorers/unit_tests/no_excess.py:43 _JOINED", "-\u2010\u2011", C.HYPHENS, None),
    ("chain/cell_build/digit_runs.py:221 fix_digit_gaps", "-\u2010\u2011", C.HYPHENS, None),
    ("chain/cell_build/spacing.py:439 block_wrap", "-\u2010\u2011", C.HYPHENS, None),
    ("chain/cell_build/spacing.py:782 break_cells", "-\u2010\u2011", C.HYPHENS, None),
    ("chain/cost.py:64 _CHECKED_CELLS", "\u2612\u2713\u2717", C.FOLDED_CHECKBOXES, None),
    ("chain/cost.py:65 _LONE_MARKS", "Xx\u00d7", C.CHECKBOX_X_LETTERS, None),
    ("math/equations.py:1124 _text_tokens primes", "'\u2032", C.MATH_PRIMES, None),
    ("math/equations.py:368 _unnumber", "'*.\u00b7", "'*" + C.PLAIN_DOTS, None),
    ("math/equations.py:1138 _DASHES", "\u2010\u2011\u2012\u2013\u2014\u2015", C.DASHES, None),
    (
        "reading/normalize.py:245 _DASH",
        "\u2010\u2011\u2012\u2013\u2014\u2015\u2212",
        C.DASHES + "\u2212",
        None,
    ),
    (
        "reading/reader/linescan.py:67 _DASH_FOLD",
        "\u2010\u2011\u2012\u2013\u2014\u2015\ufe63\uff0d",
        C.DASHES + "\ufe63\uff0d",
        None,
    ),
    (
        "scorers/unit_tests/text_claims.py:270 _MATH_MARK",
        "\\^_=<>+\u00b1\u00d7\u00b7\u2212",
        C.MATH_MARK_CHARS,
        None,
    ),
    (
        "math/mathread.py:363 _PLAIN_MATH_OPS",
        "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-",
        C.PLAIN_MATH_OPS,
        None,
    ),
    (
        "math/mathspans.py:81 _FORMULA",
        "=<>\u2264\u2265\u2260\u2248\u00b1+\u2212\u00d7\u00f7/-",
        C.PLAIN_MATH_OPS + "/",
        "Step 6b: merged FORMULA_SPAN_OPERATORS into PLAIN_MATH_OPS + '/' (adds ∓)",
    ),
    (
        "chain/__init__.py:2159 _OPERATORS",
        "+-\u2212=<>\u00d7\u00f7\u2264\u2265",
        C.EXPONENT_OPERATORS,
        "Step 6b: merged SIGN_CELL_OPERATORS into EXPONENT_OPERATORS + spaced-dash guard",
    ),
    (
        "chain/cell_build/exponents.py:116 _OPERATORS",
        "+\u2212=<>\u00d7\u00f7\u2264\u2265",
        C.EXPONENT_OPERATORS,
        None,
    ),
    (
        "scorers/unit_tests/lint.py:430 _MATH_OP",
        "=<>\u2264\u2265\u00b1\u00d7\u2212+/^\u2248\u2260\u221a\u2211\u222b\u2208\u221e",
        C.GOLD_MATH_OPERATORS + C.GOLD_MATH_GLYPHS,
        "Step 6b: adds ÷ and ∓ to GOLD_MATH_OPERATORS",
    ),
    (
        "scorers/unit_tests/lint.py:66 _IGNORABLE_RE",
        "\u0640\u200b\u00ad\u200e\u200f\u2060\ufeff",
        C.INVISIBLES_LINT,
        None,
    ),
    (
        "chain/cell_build/spacing.py:289 _CLOSING_QUOTES",
        "\"'\u201d\u2019\u00bb\u203a\u201c",
        C.CLOSING_QUOTES,
        None,
    ),
    (
        "reading/reader/linescan.py:333,336 _scan_wrap_flat spaces",
        " \u00a0",
        C.GROUP_SPACES,
        "Doc rule: U+2009/U+202F as spaces in prose flat wraps",
    ),
    ("reading/reader/linescan.py:567,575 PLAIN_SPACES", " \u00a0", C.PLAIN_SPACES, None),
    ("reading/reader/qtyscan.py:992 PLAIN_SPACES", " \u00a0", C.PLAIN_SPACES, None),
    ("scorers/unit_tests/repeat.py:285,288 PLAIN_SPACES", " \u00a0", C.PLAIN_SPACES, None),
    ("scorers/unit_tests/verbatim.py:422 _dots_blank", ".\u00b7\u2026", C.PLAIN_DOTS + "\u2026", None),
    (
        "scorers/unit_tests/blank_fields.py:121 _PLACEHOLDER_SYMS",
        "_|.\u00b7\u2026\u2610\u25a1\u25a2\u25fb\u2b1c",
        "_|\u2026" + C.PLAIN_DOTS + C.UNCHECKED_GLYPHS,
        "Doc rule: ○◯ and all UNCHECKED_GLYPHS as blank placeholders",
    ),
    (
        "chain/cell_build/roles.py:70 _unlisted_chain",
        "/\u00b7",
        C.UNIT_PRODUCT_SIGNS,
        "Doc rule: ⋅ ∙ × as unit-product signs",
    ),
    (
        "math/mathread.py:371,372,384 _UNIT_CHAIN",
        "/\u00b7",
        C.UNIT_PRODUCT_SIGNS,
        "Doc rule: ⋅ ∙ × as unit-product signs",
    ),
    ("chain/cell_build/exponents.py:266 _SEPARATORS", "-/.,:;_\u2010\u2011", C.CODE_SEPARATORS, None),
    ("math/quantity.py:325 & roles.py:56 CODE_PUNCT", "-\u00b7/_", C.CODE_PUNCT, None),
    (
        "reading/normalize.py:157 & qtyscan.py:233,243 _FOOTNOTE_LIST",
        ",;-\u2013",
        ",;" + C.DASH_FAMILY,
        "Doc rule: any DASH_FAMILY dash in a footnote range",
    ),
    (
        "reading/reader/linescan.py:410 _scan_sup_mark",
        "\u207a\u207b",
        "".join(C.SCRIPT_SIGN_MAP),
        "Rule 1: raised and lowered script signs ⁺⁻₊₋",
    ),
    # --- documented rule changes ---
    (
        "scorers/unit_tests/numbers.py:18 NUMBER sign",
        "-\u2212\u2013",
        C.MINUS_SIGNS + "\u2013",
        "Rule 1: minus class -−－﹣ (+ en dash per reader.md:124)",
    ),
    (
        "chain/cell_build/raised.py:399 raised_run_inside_text",
        "+\u2212",
        C.RAISED_EXPONENT_SIGNS,
        "Rule 1: full-width/small minus & plus (with '-' kept under separate guard)",
    ),
    (
        "chain/cell_build/exponents.py:158 EXPONENT",
        "+-",
        C.ARITHMETIC_SIGNS,
        "Rule 1: minus -−－﹣ and full-width ＋",
    ),
    (
        "math/mathread.py:232,234,260 tex index sign",
        "+-",
        C.ARITHMETIC_SIGNS,
        "Rule 1: minus -−－﹣ and full-width ＋",
    ),
    (
        "math/mathspans.py:82 _FORMULA_OPERATOR",
        "=<>\u2264\u2265\u2260\u2248\u00b1+\u00d7\u00f7",
        C.FORMULA_CORE_OPERATORS + C.PLUS_SIGNS + C.MULTIPLY_DIVIDE,
        "Rule 1: full-width ＋; Step 6b: ∓ via PLUS_MINUS_SIGNS",
    ),
    (
        "chain/cell_build/spacing.py:725 _OPERATORS",
        "\u00b1\u00d7\u00f7\u00b7\u2264\u2265\u2260\u2248",
        C.PLUS_MINUS_SIGNS + C.OPERATOR_SIGNS,
        "Rule 1: ∓ is its own value like ±",
    ),
    (
        "reading/normalize.py:146 _CODE_BEFORE",
        "=<>+",
        C.COMPARISON_SIGNS + C.PLUS_SIGNS,
        "Rule 1: full-width ＋",
    ),
    (
        "reading/views.py:85 _SUP_END",
        "-+\u00b1\u2010\u2011\u2012\u2013\u2014\u2015\u2212",
        C.SIGNS + C.DASH_FAMILY,
        "Rule 1: full-width/small signs and ∓",
    ),
    ("chain/cell_build/spacing.py:623 _DAGGERS", "\u2020\u2021\u00a7\u00b6", C.DAGGERS, None),
    (
        "scorers/unit_tests/text_claims.py:57 & verbatim.py:40 _BLANK_GROUP",
        "\u00a0\u2009\u202f",
        C.NON_ASCII_GROUP_SPACES,
        None,
    ),
    (
        "tables/__init__.py:313 _HYPHEN_NEWLINE",
        "-\u2010\u00ad",
        C.WRAP_HYPHENS,
        "Rule 4: line-break wrap hyphens per list_markers.md:54",
    ),
    (
        "reading/reader/linescan.py:302 _scan_wrap (line break)",
        "-\u2010\u2011",
        C.WRAP_HYPHENS,
        "Rule 4: line-break wrap hyphens per list_markers.md:54",
    ),
    (
        "reading/normalize.py:297 _LINE_HYPHEN (line break)",
        "-\u2010\u2011",
        C.WRAP_HYPHENS,
        "Rule 4: line-break wrap hyphens per list_markers.md:54",
    ),
    (
        "scorers/unit_tests/verbatim.py:340 _LINE_END_HYPHEN",
        "-\u2010\u2011",
        C.WRAP_HYPHENS,
        "Rule 4: line-break wrap hyphens per list_markers.md:54",
    ),
    ("reading/reader/qtyscan.py:191 _LEAD_DOTS", ".\uff0e\u00b7\u2219\u30fb\uff65", C.DECIMAL_POINTS, None),
    ("reading/reader/qtyscan.py:194 _DECIMAL_POINTS", ".\uff0e\u00b7\u2219,'", C.DIGIT_MARKS, None),
    (
        "math/quantity.py:80 UNIT_JOIN",
        "\u00b7\u22c5\u00d7/",
        C.UNIT_PRODUCT_SIGNS,
        "reader.md:196 / Doc rule: ⋅ ∙ × as unit-product signs",
    ),
    (
        "reading/reader/qtyscan.py:1000 _UNIT_SEPARATORS",
        " \u00a0\u00b7\u22c5\u00d7/",
        C.GROUP_SPACES + C.UNIT_PRODUCT_SIGNS,
        "Rule 3 (GROUP_SPACES) + reader.md:196 (UNIT_PRODUCT_SIGNS)",
    ),
    (
        "reading/reader/qtyscan.py:739 bracketed number",
        " \u00a0\u2009\u202f,.+-\u2212%",
        C.GROUP_SPACES + C.GROUP_MARKS + C.ARITHMETIC_SIGNS + C.PERCENT_SIGNS,
        "Rules 1 & 5: full-width/small signs and ％",
    ),
    ("reading/reader/qtyscan.py:755 TIMES_LETTERS", "xX\u00d7\u0445\u0425", C.TIMES_LETTERS, None),
    (
        "chain/cell_build/quantities.py:407 _CURRENCY_NUMBER",
        ",.\u2019\u2009\u202f",
        C.GROUP_MARKS + C.APOSTROPHE_GROUP_MARKS + C.THIN_SPACES,
        "present-number.md:216: Swiss group mark ' and ’ are one mark",
    ),
    (
        "reading/reader/linescan.py:83 _FULLWIDTH_BETWEEN_DIGITS",
        "\uff0c\uff64\u3001",
        "\uff0c" + C.IDEOGRAPHIC_COMMAS,
        "present-number.md:250: small ideographic comma ﹑",
    ),
    (
        "reading/reader/linescan.py:178 quantity scan",
        ",.'\u2019 \u00a0\u2009\u202f",
        C.GROUP_MARKS + C.APOSTROPHE_GROUP_MARKS + C.GROUP_SPACES,
        None,
    ),
    (
        "chain/__init__.py:1317 _SIGN_CELLS",
        "-\u2212\u207b",
        C.MINUS_SIGNS + "".join(C.SIGN_SCRIPT_FORMS["-"]),
        "Rule 1: minus -−－﹣ and script forms ⁻₋",
    ),
    (
        "chain/core.py:236 _MATH_SIGNS",
        "+-\u2212\u00b1\ufe63\uff0b\uff0d\u207b\u207a",
        C.SIGNS + "".join(C.SCRIPT_SIGN_MAP),
        "Rule 1: ∓ and lowered script signs ₊₋",
    ),
    (
        "chain/cell_build/units.py:74,112 negative exponent sign",
        "-\u2212\u207b",
        C.MINUS_SIGNS + "".join(C.SIGN_SCRIPT_FORMS["-"]),
        "Rule 1: minus -−－﹣ and script forms ⁻₋",
    ),
    (
        "math/quantity.py:262 split_unit",
        ".,'\u2019\u00b7\u2219\uff0e \u00a0\u202f\u2009",
        C.DECIMAL_POINTS + C.GROUP_MARKS + C.APOSTROPHE_GROUP_MARKS + C.GROUP_SPACES,
        "reader.md:139: DECIMAL_POINTS includes ・ ･",
    ),
    (
        "scorers/unit_tests/blank_fields.py:22 _CHECKED",
        "\u2611\u2612\u2713\u2717\u2714\u2718",
        C.CHECKED_BOXES,
        "Rule 8: one checkboxes union class (present-text.md:938)",
    ),
]


def test_every_step1_site_keeps_its_exact_pre_step1_set_unless_justified_by_rule():
    bad = []
    for site, pre, cur, doc_rule in SITES:
        sp, sc = set(pre), set(cur)
        if doc_rule is None and sp != sc:
            bad.append(f"{site}: unexpected diff added={sorted(sc - sp)} removed={sorted(sp - sc)}")
        elif doc_rule is not None and sp == sc:
            bad.append(f"{site}: listed with doc_rule ({doc_rule}) but set did not change")
    assert not bad, "\n".join(bad)


def test_script_sign_before_superscript_digit_is_not_a_mark():
    from metamorphic.gate1 import present
    from omni_parse_bench.reading import reader

    rules = (frozenset(reader.RULES) - {"text_fold"}) | {"marks_any"}
    for sign in C.SCRIPT_SIGN_MAP:
        assert present(f"x{sign}\u00b2", f"<p>x{sign}\u00b2</p>")
        assert not present(f"x{sign}\u00b3", f"<p>x{sign}\u00b2</p>")
        toks = reader.read(f"<p>x{sign}\u00b2</p>", rules=rules).tokens
        assert not any(t.cls == "Mark" for t in toks), (
            f"script sign {sign!r} before ² must not turn ² into a Mark"
        )


def test_any_dash_family_dash_in_footnote_range_is_a_free_mark():
    from metamorphic.gate1 import present

    for d in C.DASH_FAMILY:
        assert present("Smith and Jones", f"<p>Smith [3{d}5] and Jones</p>"), (
            f"footnote range [3{d}5] must be free"
        )


def test_unit_product_signs_in_mathread_unit_chain():
    from metamorphic.gate1 import present

    for sep in C.UNIT_PRODUCT_SIGNS:
        assert present(f"5 kg{sep}m\u207b\u00b3", f"<p>5 $kg{sep}m^{{-3}}$</p>"), (
            f"unit product separator {sep!r} failed"
        )


def test_thin_spaces_join_prose_flat_wraps():
    from metamorphic.gate1 import present

    for sp in C.GROUP_SPACES:
        assert present("developers", f"<p>develop-{sp}ers</p>"), f"flat wrap with U+{ord(sp):04X} must join"


def test_unchecked_glyphs_including_circles_are_blank_placeholders():
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import blank_fields, text_claims

    t = text_claims.Present(
        text_claims.Text("Name:", 0),
        blank_after="Name:",
        stops=(text_claims.Text("Address:", 0),),
    )
    for g in C.UNCHECKED_GLYPHS:
        ok, why = blank_fields.blank_after(t, views.html(f"<p>Name: {g}</p><p>Address: Paris</p>"))
        assert ok, f"unchecked glyph {g!r} must be a blank placeholder: {why}"


if __name__ == "__main__":
    for site, pre, cur, doc_rule in SITES:
        sp, sc = set(pre), set(cur)
        status = "IDENTICAL" if sp == sc else f"RULE ({doc_rule}): +{sorted(sc - sp)} -{sorted(sp - sc)}"
        print(f"{site:62} {status}")
