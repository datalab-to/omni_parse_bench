"""Mutation check: each relation of M126 to M144, M150 to M159, M160 to M167, M170 to M173, M174 to
M177 and M196 to M198 and M407 to M416 and M454 to M457, M428 and M458 to M539, M536, M537, M560,
M561, M562, M563, M564, M570, M571, M603, M604, M573 to M577, M589, M540 to M546, M550 to M552, M590
to M594, M601, M640 to M643, M610 to M612, M620 to M624, M700 to M705, M800, M801, M803, M596 and
M580 to M588 M660, M661 M569 and M820 to M823 must FAIL when the scorer rule it pins is removed or
changed.

Not a test file (pytest does not collect it). From the repository root:

    PYTHONPATH=. uv run python tests/metamorphic/mutation_check.py            # every mutation
    PYTHONPATH=. uv run python tests/metamorphic/mutation_check.py M131 M137  # some relations

For each mutation it copies `omni_parse_bench` to a temporary folder, replaces `old` with `new` in one file,
and runs that relation's test against the copy (the copy first on `sys.path`; the run asserts the package it
imported is the copy). It first runs every relation against an unchanged copy, which must pass: otherwise
the run would prove nothing. A mutation is *killed* when the relation fails. It exits non-zero when a mutation
survives or its `old` text is no longer in the file. `test_certificate.py` checks the `old` text of each is
still in the scorer, and the certificate counts the mutations that kill each relation.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests")]  # as pytest puts it: conftest, test_invariants, metamorphic
# (relation label, file under omni_parse_bench, text to find, text to put there)
MUTATIONS: list[tuple[str, str, str, str]] = [
    (
        "M965",
        "chain/cell_build/raised.py",
        '        elif c.sym in SUPERSCRIPT_DIGITS:\n            out[x] = c._replace(kind="g")',
        '        elif gold and c.sym in SUPERSCRIPT_DIGITS:\n            out[x] = c._replace(kind="g")',
    ),
    (
        "M963",
        "chain/cost.py",
        '        and o.sym.isalpha()\n        and "quantity_spec" in rules\n    ):',
        "        and o.sym.isalpha()\n        and False\n    ):",
    ),
    (
        "M964",
        "chain/cost.py",
        "        and not g.glue\n        and o.glue\n        and o.touch\n        and g.sym.isalpha()",
        "        and o.glue\n        and o.touch\n        and g.sym.isalpha()",
    ),
    (
        "M961",
        "math/katexread.py",
        '                parts[:] = [head, " "]\n',
        "                pass\n",
    ),
    (
        "M961",
        "math/mathread.py",
        '                    t = " " + t  # `1$\\frac{1}{2}$` is the mixed number '
        "`1 1/2`, not `11/2` (P22)\n",
        "                    pass\n",
    ),
    (
        "M955",
        "reading/classes.py",
        'FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\\u2264\\u2265\\u2260\\u2248" + PLUS_MINUS_SIGNS',
        'FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\\u2264\\u2265\\u2260\\u2248\\u00b1"',
    ),
    (
        "M955",
        "math/mathspans.py",
        "_FORMULA = re.compile(rf\"{_OPERAND}(?:\\s*[{re.escape(PLAIN_MATH_OPS + '/')}]\\s*{_OPERAND})+\")",
        '_FORMULA = re.compile(rf"{_OPERAND}(?:\\s*[{re.escape(PLAIN_MATH_OPS.replace("\\u2213", '
        '"") + \'/\')}]\\s*{_OPERAND})+")',
    ),
    (
        "M956",
        "chain/readings.py",
        "            and op_j > 0\n            and base[op_j - 1].cls == SPACE\n            and "
        "op_j + 1 < len(base)\n            and base[op_j + 1].cls == SPACE",
        "            and True",
    ),
    (
        "M958",
        "reading/classes.py",
        'EXPONENT_OPERATORS = "+\\u2212=<>\\u00d7\\u00f7\\u2264\\u2265"',
        'EXPONENT_OPERATORS = "+\\u2212=<>\\u00d7\\u2264\\u2265"',
    ),
    (
        "M958",
        "reading/classes.py",
        'MATH_MARK_CHARS = "\\\\^_=<>+\\u00b1\\u00d7\\u00b7\\u2212"',
        'MATH_MARK_CHARS = "^_=<>+\\u00b1\\u00d7\\u00b7\\u2212"',
    ),
    (
        "M958",
        "reading/classes.py",
        'PLAIN_MATH_OPS = "\\u00b1\\u2213\\u00d7\\u00f7\\u2264\\u2265\\u2260\\u2248<>=+\\u2212-"',
        'PLAIN_MATH_OPS = "\\u00b1\\u2213\\u00d7\\u2264\\u2265\\u2260\\u2248<>=+\\u2212-"',
    ),
    (
        "M958",
        "reading/classes.py",
        'FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\\u2264\\u2265\\u2260\\u2248" + PLUS_MINUS_SIGNS',
        'FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\\u2264\\u2265\\u2260" + PLUS_MINUS_SIGNS',
    ),
    ("M958", "reading/classes.py", 'MULTIPLY_DIVIDE = "\\u00d7\\u00f7"', 'MULTIPLY_DIVIDE = "\\u00d7"'),
    (
        "M959",
        "reading/classes.py",
        'GOLD_MATH_OPERATORS = "=<>\\u2264\\u2265\\u00b1\\u2213\\u00d7\\u00f7\\u2212+/^\\u2248\\u2260"',
        'GOLD_MATH_OPERATORS = "=<>\\u2264\\u2265\\u00b1\\u2213\\u00d7\\u00f7\\u2212+/\\u2248\\u2260"',
    ),
    (
        "M957",
        "reading/classes.py",
        'GOLD_MATH_OPERATORS = "=<>\\u2264\\u2265\\u00b1\\u2213\\u00d7\\u00f7\\u2212+/^\\u2248\\u2260"',
        'GOLD_MATH_OPERATORS = "=<>\\u2264\\u2265\\u00b1\\u00d7\\u2212+/^\\u2248\\u2260"',
    ),
    (
        "M960",
        "reading/reader/htmltree.py",
        '    h = _STRAY_LT.sub("&lt;", h)  # `x <y then`: a `<` and a letter that no `>` closes '
        "is text, not a tag\n",
        "    pass\n",
    ),
    (
        "M947",
        "reading/reader/htmltree.py",
        '    has_alt = alt and any("alt" in el.attrib for el in ro.iter("img"))\n',
        '    has_alt = alt and bool(re.search(r"<img\\b[^<>]*\\balt\\s*=|!\\[", h, re.I))\n',
    ),
    (
        "M947",
        "tables/__init__.py",
        "    plain = doc_text[toks[tc.first].start : toks[tc.last - 1].end].strip() if tc.first "
        '< tc.last else ""\n',
        "    from omni_parse_bench.reading import views\n    plain = views.text(htmltree.cell_markup("
        "tc.element"
        ", "
        "memo)[0], alt=False).strip() or views.text(htmltree.cell_markup(tc.element, memo)[0]).strip()\n",
    ),
    (
        "M948",
        "tables/__init__.py",
        "    plain = doc_text[toks[tc.first].start : toks[tc.last - 1].end].strip() if tc.first "
        '< tc.last else ""\n',
        "    from omni_parse_bench.reading import views\n    plain = views.text(htmltree.cell_markup("
        "tc.element"
        ", "
        "memo)[0], alt=False).strip() or views.text(htmltree.cell_markup(tc.element, memo)[0]).strip()\n",
    ),
    (
        "M949",
        "scorers/unit_tests/headings.py",
        '            text = " ".join(reader.read(frag).text.split())\n',
        "            pass\n",
    ),
    ("M823", "chain/cuts.py", "_LEADER_MIN = leaders.MIN_WEIGHT", "_LEADER_MIN = leaders.MIN_WEIGHT + 100"),
    ("M823", "chain/core.py", '    "wrap_free",\n', ""),
    (
        "M820",
        "scorers/unit_tests/blank_fields.py",
        "        return _begins_with_stop(t, _markup(table.text[x]), begun)",
        "        hay = _fold(table.text[x])\n        return hay in stops or any(hay.lstrip().startswith(f) "
        "for f in stops)",
    ),
    (
        "M820",
        "scorers/unit_tests/blank_fields.py",
        "            if _is_blank(before) or _FIELD_NUMBER_ONLY.fullmatch(before):\n          "
        "      memo[markup] = True",
        "            if _is_blank(before):\n                memo[markup] = True",
    ),
    (
        "M491",
        "scorers/unit_tests/table_shape.py",
        "        excused = min(len(blank & group), len(set(tb.text) - blank - group))",
        "        excused = 0",
    ),
    (
        "M492",
        "scorers/unit_tests/table_shape.py",
        "        excused = min(len(blank & group), len(set(tb.text) - blank - group))",
        "        excused = len(blank & group)",
    ),
    (
        "M494",
        "scorers/unit_tests/table_shape.py",
        "        excused = min(len(blank & group), len(set(tb.text) - blank - group))",
        "        excused = len(blank & group) - len(blank - group)",
    ),
    (
        "M480",
        "scorers/unit_tests/degenerate.py",
        '    if "{" in value and _group_depth(value) > MAX_GROUPS:',
        "    if False:",
    ),
    (
        "M480",
        "scorers/unit_tests/degenerate.py",
        "    if max(unclosed.values(), default=0) > MAX_UNCLOSED:",
        "    if False:",
    ),
    (
        "M479",
        "scorers/unit_tests/degenerate.py",
        '    if "{" in value and _group_depth(value) > MAX_GROUPS:',
        '    if "{" in value and _group_depth(value) > MAX_GROUPS - 5:',
    ),
    (
        "M490",
        "scorers/unit_tests/degenerate.py",
        "    if top >= MAX_PASSAGE:",
        "    if top >= MAX_PASSAGE + 5:",
    ),
    (
        "M489",
        "scorers/unit_tests/degenerate.py",
        "    if top >= MAX_PASSAGE:",
        "    if top >= MAX_PASSAGE - 5:",
    ),
    ("M489", "scorers/unit_tests/degenerate.py", "    if len(text) < LOOP_TEXT:", "    if False:"),
    (
        "M490",
        "scorers/unit_tests/degenerate.py",
        "    if len(text) < LOOP_TEXT:",
        "    if len(text) < LOOP_TEXT + 5:",
    ),
    (
        "M486",
        "scorers/unit_tests/repeat.py",
        '            and ("enumerator" not in out[w.first].markup or out[w.first].text == lead)',
        "            and True",
    ),
    (
        "M660",
        "scorers/unit_tests/text_claims.py",
        "    ok, _ = found(t.content, _visible(v))\n",
        '    ok, _ = found(t.content, _visible(views.html(re.sub(r"<(s|del|strike)>.*?</\\1>", '
        '" ", v.html, flags=re.S))))\n',
    ),
    (
        "M661",
        "scorers/unit_tests/text_claims.py",
        "        for bare in without_struck_math(v.html):\n",
        "        for bare in []:\n",
    ),
    (
        "M265",
        "reading/reader/htmlwalk.py",
        "            pieces = STRUCK.split(x) if not x.isascii() and STRIKE_OVERLAY.search(x) else [x]\n",
        "            pieces = [x]\n",
    ),
    (
        "M601",
        "scorers/unit_tests/blank_fields.py",
        "(bare := strike_free_html(v.html)) is not None",
        "(bare := v.html) is None",
    ),
    (
        "M601",
        "reading/reader/htmltree.py",
        "    return serialize(root) if changed else None",
        "    return None",
    ),
    (
        "M601",
        "reading/reader/htmltree.py",
        "            el.text = None\n            continue",
        "            el.text = None\n            el.tail = None\n            continue",
    ),
    (
        "M579",
        "reading/reader/htmltree.py",
        "            for child in list(el):\n                el.remove(child)\n",
        "            for child in []:\n                pass\n",
    ),
    (
        "M601",
        "chain/windows.py",
        "    bare = unstruck(out)\n    if bare is None:\n        return found",
        "    bare = None\n    if bare is None:\n        return found",
    ),
    (
        "M589",
        "reading/reader/combs.py",
        '        if "|" not in run and boxes[-1].isupper()',
        "        if boxes[-1].isupper()",
    ),
    (
        "M601",
        "reading/reader/combs.py",
        "(?P<run>{_ONE}(?:{_SEP}{_ONE}){{1,}})",
        "(?P<run>{_ONE}(?:{_SEP}{_ONE}){{2,}})",
    ),
    (
        "M601",
        "chain/windows.py",
        "    if not alts:\n        return found\n    base_text",
        "    if True:\n        return found\n    base_text",
    ),
    (
        "M601",
        "chain/readings.py",
        '        if _shape(_read_output(marks_html, _feature_rules(rules, {"marks"}))) != _shape(self):',
        "        if False:",
    ),
    (
        "M601",
        "reading/reader/qtyscan.py",
        '_SUP_MARK_ANY = regex.compile(rf"{SUP_OPEN}[^{SUP_OPEN}{SUP_CLOSE}]+{SUP_CLOSE}")',
        '_SUP_MARK_ANY = regex.compile(rf"{SUP_OPEN}[^{SUP_OPEN}{SUP_CLOSE}]{{1,3}}{SUP_CLOSE}")',
    ),
    # M573 retired: its all-caps unit case-fold rule was deleted by A2 (no unit dictionary) and
    # decision (a) (unit case kept), reader.md.
    (
        "M574",
        "scorers/unit_tests/text_claims.py",
        "        for bare in without_struck_math(v.html):",
        "        for bare in []:",
    ),
    (
        "M575",
        "chain/cost.py",
        "                and q.start\n                and q.end\n                and not d.free\n "
        "               and q.touch",
        "                and q.start and q.end and not d.free\n",
    ),
    (
        "M505",
        "reading/reader/combs.py",
        "(?![{APOSTROPHE_GROUP_MARKS}]s(?!\\w))[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)"
        "}/\\u2044\\-]\\w",
        "[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\\u2044\\-]\\w",
    ),
    (
        "M506",
        "math/eq_symbols.py",
        '        kind = _unscripted(nxt).tag.removeprefix(katexread.NS) if nxt is not None else ""',
        '        kind = nxt.tag.removeprefix(katexread.NS) if nxt is not None else ""',
    ),
    # M507 retired: its qtyscan._unit_exponent_dash check (merging `2 J-1` into one Qty) was deleted
    # by Option A2 (no unit dictionary), reader.md:166,186.
    (
        "M508",
        "scorers/unit_tests/table_cells.py",
        "            if not above or not _in_order(t.row_groups, [*above, *beside], t.max_diffs):",
        "            if True:",
    ),
    (
        "M509",
        "scorers/unit_tests/table_cells.py",
        "            if not above or not _in_order(t.row_groups, [*above, *beside], t.max_diffs):",
        "            if not above or not _in_order(t.row_groups, [*above, *beside], 99):",
    ),
    (
        "M510",
        "scorers/unit_tests/verbatim.py",
        "    golds = [_dots_blank(_uncompared(g), anchored) for g in readings]",
        "    golds = [_uncompared(g) for g in readings]",
    ),
    (
        "M513",
        "scorers/unit_tests/verbatim.py",
        "            if other[0]:\n                return other\n",
        "            if False:\n                return other\n",
    ),
    (
        "M196",
        "scorers/unit_tests/runners.py",
        "    return TYPES[test_type][1](params, view)\n",
        '    return (False, "no output") if test_type in ("no_excess_repeats", "layout_absent", '
        '"max_tables") and not getattr(view, "html", view) else TYPES[test_type][1](params, view)\n',
    ),
    (
        "M514",
        "scorers/unit_tests/tests.py",
        '"max_tables": ("max", "max_tables"),',
        '"max_tables": ("max", "max_tablez"),',
    ),
    (
        "M514",
        "scorers/unit_tests/tests.py",
        '        args["content"] = args.pop("label")\n',
        '        args["content"] = args.pop("label")\n        args["content"] = {**args["content"], '
        '"max_diffs": 1}\n',
    ),
    (
        "M522",
        "scorers/unit_tests/no_invented.py",
        "    if 0 < out < EMPTY_SHARE * sup.glen:",
        "    if out < EMPTY_SHARE * sup.glen:",
    ),
    (
        "M525",
        "scorers/unit_tests/layout_format.py",
        "            ok = not missing and not spill and not carried",
        "            ok = not missing and not spill",
    ),
    (
        "M525",
        "scorers/unit_tests/tests.py",
        '                for key, flag in (("marks", True), ("absent", False)):',
        '                for key, flag in (("marks", True), ("absent", True)):',
    ),
    (
        "M526",
        "scorers/unit_tests/no_invented.py",
        '    s = fold.fold_case(fold.fold_gap(_COMMAND.sub(" ", _math_letters(text))))',
        '    s = unicodedata.normalize("NFKC", _COMMAND.sub(" ", _math_letters(text))).casefold()',
    ),
    (
        "M526",
        "scorers/unit_tests/blank_fields.py",
        '                found_here, why_here = _chain_blank_flat(t, f"<div>{markup}</div>")\n',
        "                found_here, why_here = 0, []\n",
    ),
    (
        "M526",
        "scorers/unit_tests/table_cells.py",
        "_located(want, _joined(r[i:]), thr, t.section)",
        '_located(want, " ".join(r[i:]), thr, t.section)',
    ),
    (
        "M601",
        "scorers/unit_tests/verbatim.py",
        '    if not result[0] and (bare := getattr(out, "bare", None)) is not None:',
        '    if False and (bare := getattr(out, "bare", None)) is not None:',
    ),
    (
        "M601",
        "scorers/unit_tests/blank_fields.py",
        "(bare := strike_free_html(v.html)) is not None",
        "(bare := None) is not None",
    ),
    (
        "M528",
        "scorers/unit_tests/format_structure.py",
        "    rules = text_claims.claim_rules(gold_text)\n",
        '    rules = frozenset({"word_edges"})\n',
    ),
    (
        "M581",
        "reading/reader/builder.py",
        '            if "comb_runs" in self.rules and (markup & _OWN_MEANING or has_numeral(s, forms=True)):',
        '            if "comb_runs" in self.rules:',
    ),
    # Retired: Hunter 2026-12-14 (no cross-script lookalike fold) — M583 kappa/lookalike mutation
    # removed with SCRIPT_LOOKALIKES.
    (
        "M584",
        "reading/fold.py",
        "    return 0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793 or 0x3251 <= o <= 0x32BF",
        "    return False",
    ),
    (
        "M585",
        "chain/cell_build/words.py",
        '        return "i\\u0307"\n',
        '        return "i"\n',
    ),
    (
        "M586",
        "reading/joiners.py",
        '    return "".join(c for i, c in enumerate(s) if c not in _JOINERS or visible(s, i))',
        '    return "".join(c for i, c in enumerate(s) if c not in _JOINERS or True)',
    ),
    (
        "M586",
        "reading/joiners.py",
        "    if prev and nxt and _JOINS_NEXT.match(prev) and _JOINS_PREV.match(nxt):\n        return True",
        "    if prev and nxt and _JOINS_NEXT.match(prev) and _JOINS_PREV.match(nxt):\n        return False",
    ),
    (
        "M587",
        "scorers/unit_tests/blank_fields.py",
        '    return fold.fold_cached(s).replace("ı", "i")',
        "    return s.lower()",
    ),
    (
        "M588",
        "reading/fold.py",
        '    if not preserve_dashes:\n        s = _DASH.sub("-", s)',
        '    if False:\n        s = _DASH.sub("-", s)',
    ),
    (
        "M603",
        "chain/cell_build/words.py",
        '        if r >= RANK[CASED] and word and "final_sigma" in rules and c == "ς":',
        '        if r >= RANK[WORDS] and word and "final_sigma" in rules and c == "ς":',
    ),
    (
        "M604",
        "reading/reader/case_fractions.py",
        "        # (a raised digit glued to a word before a plain denominator is its exponent",
        "        if whole is None and x and tokens[x - 1].text.isalpha() and tokens[x - 1].end "
        '== t.start:\n            num = ""\n        # (a raised digit glued to a word before a '
        "plain denominator is its exponent",
    ),
    (
        "M610",
        "scorers/unit_tests/verbatim.py",
        "        if have == want:\n            return w._replace(last=last)",
        "        if False:\n            return w._replace(last=last)",
    ),
    (
        "M610",
        "chain/cuts.py",
        '        if ch.isspace() or (ch == "|" and not base.startswith("|", j)):',
        "        if ch.isspace():",
    ),
    ("M611", "chain/cell_build/words.py", '"Σ" if _capital_word(t.text) else "σ"', '"σ"'),
    ("M611", "reading/fold.py", "        s = _capital_ligatures(s)", "        pass"),
    (
        "M613",
        "chain/cell_build/spacing.py",
        '    return (last.isalnum() or unicodedata.category(last) in ("Mn", "Mc", "Me")) and (\n '
        '       first.isalnum() or unicodedata.category(first) in ("Mn", "Mc", "Me")\n    )',
        "    return True",
    ),
    (
        "M614",
        "scorers/unit_tests/verbatim.py",
        '    if not _BLANK_GROUP.search(t.content or ""):',
        "    if False:",
    ),
    (
        "M614",
        "scorers/unit_tests/verbatim.py",
        '    if not _BLANK_GROUP.search(text):\n        located = located - {\n            "group_seam"\n '
        "       }",
        '    if False:\n        located = located - {"group_seam"}',
    ),
    (
        "M615",
        "reading/fold.py",
        '    s = s.replace("″", \'"\').replace("‴", \'"\').translate(_PRE_NFKC)\n',
        '    s = s.replace("″", \'"\').replace("‴", \'"\').translate(_PRE_NFKC).replace("〜", "~")\n',
    ),
    (
        "M616",
        "reading/fold.py",
        '    s = s.replace("″", \'"\').replace("‴", \'"\').translate(_PRE_NFKC)\n',
        '    s = s.replace("″", \'"\').replace("‴", \'"\')\n',
    ),
    (
        "M680",
        "chain/align.py",
        "    return sum(1 for cluster in _CLUSTERS.findall(text) if any(letter(ch) for ch in cluster))",
        "    return sum(1 for ch in text if letter(ch))",
    ),
    (
        "M681",
        "chain/cost.py",
        '_LIST_SEPS = _PLAIN_MINUS | frozenset(",;:") | frozenset(IDEOGRAPHIC_COMMAS[:1])',
        '_LIST_SEPS = _PLAIN_MINUS | frozenset(",")',
    ),
    (
        "M680",
        "scorers/unit_tests/table_cells.py",
        "        letters = chain.word_letters(\n            got\n        )",
        "    letters = sum(1 for ch in got if ch.isalpha())",
    ),
    (
        "M580",
        "chain/cell_build/words.py",
        '            c = "".join(lower(x) for x in c) if len(c) > 1 else lower(c)',
        '            c = "".join(lower(x) for x in c) if len(c) > 1 else (c if gold else lower(c))',
    ),
    # M577 first mutation retired: `_units_kept` was deleted by A2 (no unit dictionary) and decision
    # (a) (unit case kept).
    (
        "M577",
        "scorers/unit_tests/table_cells.py",
        "    return la != lb and [fold.fold_case(x) for x in la] == [fold.fold_case(x) for x in lb]",
        "    return False",
    ),
    ("M550", "reading/fold.py", '"Ş": "Ș", "Ţ": "Ț"})', '"Ş": "Ș", "Ţ": "Ț", "\u05f4": \'"\'})'),
    (
        "M551",
        "reading/fold.py",
        '_DECIMAL_MIDDOT = regex.compile(rf"(?<=\\d)[{FOLD_DECIMAL_MIDDOTS}](?=\\d)")',
        '_DECIMAL_MIDDOT = regex.compile(rf"(?:(?<=\\d)|(?<![^\\W_])(?<!\\p{M})(?<![)'
        '\\]}]))[{FOLD_DECIMAL_MIDDOTS}](?=\\d)")',
    ),
    ("M552", "reading/fold.py", '"：": ":", "；": ";"', '"。": ".", "、": ",", "：": ":", "；": ";"'),
    (
        "M578",
        "chain/readings.py",
        "    for key, base in readings:\n        if not any(t.cls == MARK for t in base):\n",
        "    for key, base in []:\n        if not any(t.cls == MARK for t in base):\n",
    ),
    (
        "M578",
        "chain/readings.py",
        "        marks_html = _SUP_BEFORE_UNIT.sub(_apart_mark, html)",
        "        marks_html = html",
    ),
    (
        "M579",
        "chain/readings.py",
        '        overlay = _read_output(html, rules | {"overlay_free"})',
        "        overlay = None",
    ),
    (
        "M578",
        "reading/reader/linescan.py",
        "        if not (_ends_a_word(u[i - 1]) and u[i - 1] != SOFT_BREAK):",
        "        if not (u[i - 1].isalnum() and u[i - 1] != SOFT_BREAK):",
    ),
    (
        "M640",
        "reading/reader/linescan.py",
        "            u = u.translate(_WIDTH_FOLD)\n",
        "            u = u\n",
    ),
    (
        "M641",
        "scorers/unit_tests/repeat.py",
        "    if t.expected_count in also and count != t.expected_count:\n",
        "    if False:\n",
    ),
    (
        "M642",
        "scorers/unit_tests/no_excess.py",
        '            elif tag == "sup" and views.FOOTNOTE_MARK.fullmatch("".join(child.itertext())):\n',
        "            elif False:\n",
    ),
    ("M643", "scorers/unit_tests/figure.py", "        page = _alt_as_text(page)\n", "        page = page\n"),
    (
        "M644",
        "chain/windows.py",
        "            if (a, b) not in have and _holds_letters(out[a : b + 1], alt[w.first : w.last + 1]):\n",
        "            if (a, b) not in have:\n",
    ),
    ("M645", "chain/cuts.py", "    return all(c in have for c in want)\n", "    return True\n"),
    (
        "M646",
        "scorers/unit_tests/verbatim.py",
        "    golds += [\n        _dots_blank(_uncompared(alt), anchored)\n        for g in readings\n "
        '       for alt in (getattr(g, "galts", None) or {}).values()\n    ]',
        "    golds += []\n",
    ),
    (
        "M530",
        "math/eq_match.py",
        '        f"(?!{blank}[{binary}]{blank}[^{stops}])" if binary and eq_symbols.operand(want[-1]) '
        'else "",',
        '        "",',
    ),
    (
        "M530",
        "math/eq_match.py",
        "    if not binary or not (sign_first or _operand_first(want)):",
        "    if True:",
    ),
    (
        "M800",
        "reading/reader/markalign.py",
        '            elif glyphs:\n                exp_fc.append(markmap.glyph_marks(m, "sup"))',
        "            elif glyphs:\n                exp_fc.append(m)",
    ),
    ("M800", "scorers/unit_tests/layout_format.py", "    return kept or located", "    return located"),
    (
        "M801",
        "scorers/unit_tests/layout_format.py",
        "    relaxed = any(chain.windows(span_gold, entry[0], chain.WORDS, 0, rules=span_rules) "
        "for entry in prepared)",
        "    relaxed = True",
    ),
    (
        "M801",
        "scorers/unit_tests/layout_format.py",
        "        while i < end and low[i] != c:\n            i += 1\n",
        "        if i < end and low[i] != c:\n            return None\n",
    ),
    (
        "M801",
        "scorers/unit_tests/layout_format.py",
        '    span_rules = text_claims.claim_rules(p.span or "") - EDGE_RULES',
        "    span_rules = frozenset()",
    ),
    (
        "M803",
        "chain/cell_build/quantities.py",
        "or any(c in SIGNS for c in sign) or",
        'or "+" in sign or "-" in sign or "\\u2212" in sign or',
    ),
    ("M803", "chain/cell_build/quantities.py", "or any(c in SIGNS for c in sign) or", "or"),
    ("M531", "scorers/unit_tests/layout_format.py", "        _places(p, prepared),", "        None,"),
    (
        "M532",
        "scorers/unit_tests/verbatim.py",
        "        point, rules = (chain.CASED if not (t.max_diffs or at_text) else chain.TEXT), free",
        "        point, rules = chain.TEXT, free",
    ),
    (
        "M533",
        "reading/reader/wraps.py",
        "        if kind is None and line_wraps(prev, text):",
        "        if bool(out):",
    ),
    (
        "M534",
        "scorers/unit_tests/no_invented.py",
        "    if not mark[0] and (bare := htmltree.strike_free_html(v.html)) is not None:",
        "    if False:",
    ),
    (
        "M535",
        "reading/reader/htmltree.py",
        "    return bool(style and STRUCK_STYLE.search(style))",
        "    return False",
    ),
    (
        "M538",
        "scorers/unit_tests/no_invented.py",
        '    s = fold.fold_case(fold.fold_gap(_COMMAND.sub(" ", _math_letters(text))))',
        '    s = fold.fold_gap(_COMMAND.sub(" ", text)).casefold()',
    ),
    (
        "M539",
        "chain/cell_build/spacing.py",
        "            or _cjk_cjk(tokens, i)  # a locator is never stricter than the claim: CJK|CJK "
        "blank is free",
        "            or False",
    ),
    ("M537", "math/katexread.py", "TIME_MS = 5000\nMEMORY_MB = 256", "TIME_MS = 600000\nMEMORY_MB = 65536"),
    ("M590", "math/eq_symbols.py", "    text = text.translate(fold.FRACTION_SLASH)", ""),
    (
        "M590",
        "math/eq_symbols.py",
        '    text = VULGAR_RE.sub(lambda m: unicodedata.normalize("NFKD", m[0]), text)\n',
        '    text = VULGAR_RE.sub(lambda m: unicodedata.normalize("NFKD", m[0]).replace("1", "2"), text)\n',
    ),
    (
        "M590",
        "math/katexread.py",
        '    if tag == "mfrac":\n        return not in_script and all(_mml_is_plain(c, in_script=False) '
        "for c in el)",
        '    if tag == "mfrac":\n        return False',
    ),
    (
        "M536",
        "scorers/unit_tests/headings.py",
        "            frag = _truncated(el) if _over_cap(el, text) else htmltree.serialize(el)",
        "            frag = _html.escape(text[:MAX_TEXT], quote=False) if len(htmltree.serialize(el)) "
        "> MAX_FRAGMENT else htmltree.serialize(el)",
    ),
    ("M560", "scorers/unit_tests/table_cells.py", "    m = _TRAILING_RUN.search(text)\n", "    m = None\n"),
    ("M561", "reading/leaders.py", "LEADER_DOTS + DASH_FAMILY", 'LEADER_DOTS + DASH_FAMILY.replace("-", "")'),
    ("M561", "reading/leaders.py", "MIN_WEIGHT = 4\n", "MIN_WEIGHT = 3\n"),
    (
        "M567",
        "chain/windows.py",
        "    more = _with_leader_blank(more, gold, bare, point, k, whole, rules)\n",
        "    pass\n",
    ),
    (
        "M567",
        "chain/windows.py",
        "    golds = [gold] if gold_bare is None else [gold, gold_bare]\n",
        "    golds = [gold]\n",
    ),
    ("M566", "scorers/unit_tests/table_shape.py", "        if _shows_nothing(s):", "        if False:"),
    ("M565", "scorers/unit_tests/table_cells.py", "    if (bare := _run_gone(got)) != got:", "    if False:"),
    (
        "M565",
        "scorers/unit_tests/table_cells.py",
        "    if (bare_want := _run_gone(want)) != want:",
        "    if False:",
    ),
    (
        "M564",
        "scorers/unit_tests/table_cells.py",
        "                if _one_of(raw, g, thr, raw, locator=True):",
        '                if _one_of(fold.fold_cached(raw), g, thr, "", locator=True):',
    ),
    (
        "M564",
        "scorers/unit_tests/table_cells.py",
        "                if _one_of(raw, g, thr, raw, locator=True):",
        '                if _one_of(fold.fold_cached(raw), g, thr, "", locator=True):',
    ),
    ("M564", "scorers/unit_tests/table_cells.py", "    if units_kept and any(", "    if any("),
    (
        "M561",
        "chain/windows.py",
        '    blank = _page_reading("leader_blanked", out, _leader_blanked)\n    # the same law',
        '    if point == CASED:\n        return found\n    blank = _page_reading("leader_blanked", '
        "out, _leader_blanked)\n    # the same law",
    ),
    ("M561", "chain/windows.py", "    gold_bare = _leader_blanked(gold)\n", "    gold_bare = None\n"),
    (
        "M561",
        "chain/cuts.py",
        "if interior and weight >= _LEADER_MIN and not",
        "if interior and weight >= 3 and not",
    ),
    (
        "M591",
        "reading/reader/builder.py",
        "                segments = raise_carets(segments, lambda m: MATH_SEG_TAG in m or MATH_FOLD_TAG "
        "in m)\n",
        "",
    ),
    (
        "M591",
        "reading/reader/carets.py",
        "                    glyphs = all(ord(ch) in _GLYPH_SET for ch in exp)",
        "                    glyphs = False",
    ),
    (
        "M592",
        "math/eq_match.py",
        '        f"(?!{blank}[{percents}])"\n        if percents and want[-1] not in _POSTFIX '
        'and eq_symbols.operand(want[-1])\n        else "",',
        '        "",',
    ),
    (
        "M592",
        "math/katexread.py",
        '            runtime().render(tex, display).get("mathml") if "%" not in tex '
        "else runtime().mathml(tex, "
        "display)",
        '            runtime().render(tex, display).get("mathml")',
    ),
    (
        "M592",
        "math/equations.py",
        "        original = katexread.parse_equation_mathml(tex_prepass.untag(test_tex), True, "
        "raw_render=True)",
        "        original = katexread.parse_equation_mathml(tex_prepass.untag(test_tex), True)",
    ),
    (
        "M625",
        "math/eq_symbols.py",
        "            primes\n            and not sup\n            and inner.tag.removeprefix(katexread.NS) "
        '== "msub"',
        "            False\n            and primes\n            and not sup\n     "
        "       and inner.tag.removeprefix(katexread.NS) "
        '== "msub"',
    ),
    (
        "M631",
        "math/eq_symbols.py",
        '    if id(e) in _WALK_MARKS.get()[1] and out[-1:] == ["·"]:',
        '    if False and out[-1:] == ["·"]:',
    ),
    (
        "M631",
        "math/eq_symbols.py",
        '            and b.tag.removeprefix(katexread.NS) == "mtext"\n        ):\n            '
        "stop_els.add(id(a))",
        '            and b.tag.removeprefix(katexread.NS) == "mtext"\n        ):\n            pass',
    ),
    (
        "M631",
        "math/eq_match.py",
        '        if t == eq_symbols.STOP:\n            alts.append(enc("·"))',
        '        if False:\n            alts.append(enc("·"))',
    ),
    (
        "M631",
        "math/eq_match.py",
        '        if t == "·":\n            alts.append(enc(eq_symbols.STOP))',
        "        if False:\n            alts.append(enc(eq_symbols.STOP))",
    ),
    ("M631", "math/eq_symbols.py", "    terms = [k for k in kids if not _blank(k)]", "    terms = kids"),
    (
        "M632",
        "chain/cell_build/words.py",
        '            and ("sup" in t.markup or text_digits)\n            and not inside_word(tokens, i)',
        '            and ("sup" in t.markup or t.text.isdigit()) and not inside_word(tokens, i)',
    ),
    (
        "M627",
        "reading/reader/carets.py",
        '        "$" in line\n        and (last := line.rfind("$")) >= 0\n',
        '        False\n        and (last := line.rfind("$")) >= 0\n',
    ),
    (
        "M593",
        "chain/search.py",
        "                    gratis = b[j].free and not (b[j].tail and j == j0)\n",
        "                    gratis = b[j].free\n",
    ),
    ("M593", "chain/cell_build/__init__.py", "    raised_run_tails(out, tokens, gold)\n", ""),
    (
        "M593",
        "chain/cell_build/raised.py",
        '        if c.tail or c.kind == "s" or c.tok >= len(tokens):\n            continue',
        "        if c.tail or c.tok >= len(tokens): continue",
    ),
    (
        "M620",
        "reading/reader/carets.py",
        "        barrier = is_math(markup) or any(m in markup for m in _SKIP)",
        "        barrier = bool(markup) or is_math(markup) or any(m in markup for m in _SKIP)",
    ),
    (
        "M684",
        "reading/reader/combs.py",
        "(?![{APOSTROPHE_GROUP_MARKS}]s(?!\\w))[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)"
        "}/\\u2044\\-]\\w)",
        "(?![{APOSTROPHE_GROUP_MARKS}]s(?!\\w))[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\\-]\\w)",
    ),
    (
        "M684",
        "reading/reader/combs.py",
        "(?: ?[/\\u2044\\-{re.escape(GROUP_MARKS)}] ?{_PIECE})+)",
        "(?: ?[/\\-{re.escape(GROUP_MARKS)}] ?{_PIECE})+)",
    ),
    (
        "M690",
        "chain/search.py",
        "    return g.sym not in _FOOTNOTE_MARKS and (nxt is None or nxt.sym not in _FOOTNOTE_MARKS)",
        "    return g.sym not in _FOOTNOTE_MARKS",
    ),
    (
        "M688",
        "chain/search.py",
        "    return g.sym not in _FOOTNOTE_MARKS and (nxt is None or nxt.sym not in _FOOTNOTE_MARKS)",
        "    return True",
    ),
    # M691/M692/M693 retired: ordinal-caps, ISO-4217 lowercase_code_after, and quantity.unit_at were
    # deleted by A2 (no dictionaries).
    (
        "M694",
        "scorers/unit_tests/table_shape.py",
        '            and not (tag == "table" and in_fig)',
        "            and not (False)",
    ),
    ("M694", "scorers/unit_tests/table_shape.py", "if not x.hidden and not x.figured)", "if not x.hidden)"),
    ("M694", "scorers/unit_tests/table_shape.py", "            and not cell_in_fig", "            and True"),
    (
        "M695",
        "reading/views.py",
        'return (f"{HOLD_OPEN_P if _punct(span[:1]) else HOLD_OPEN}{n}"',
        'return (f"{HOLD_OPEN}{n}"',
    ),
    (
        "M695",
        "reading/views.py",
        'f"{HOLD_CLOSE_P if _punct(span[-1:]) else HOLD_CLOSE}")',
        'f"{HOLD_CLOSE}")',
    ),
    (
        "M696",
        "reading/reader/foldmap.py",
        'elif c == QTY and glyphs[0] == "\\u207b" and signed:',
        'elif c == QTY and glyphs[0] == "\\u207b" and k.isdecimal():',
    ),
    ("M696", "chain/cell_build/raised.py", "            shift += twice", "            shift += 0"),
    # M689 retired: `unit_word` dictionary lookup in chain/cell_build/units.py was deleted by A2.
    (
        "M685",
        "chain/search.py",
        "                    self.states += 1\n                    if whole_run and j < n and b[j].tail:",
        "                    self.states += 1\n                    if False and j < n and b[j].tail:",
    ),
    (
        "M685",
        "chain/search.py",
        "                    states += 1\n                    if whole_run and j < n and b[j].tail:",
        "                    states += 1\n                    if False and j < n and b[j].tail:",
    ),
    (
        "M688",
        "chain/search.py",
        "                    self.states += 1\n                    if whole_run and j < n and b[j].tail:",
        "                    self.states += 1\n                    if j < n and b[j].tail:",
    ),
    (
        "M688",
        "chain/search.py",
        "                    states += 1\n                    if whole_run and j < n and b[j].tail:",
        "                    states += 1\n                    if j < n and b[j].tail:",
    ),
    (
        "M687",
        "chain/cell_build/raised.py",
        'nxt.text[:1] in RAISED_EXPONENT_SIGNS\n                or (nxt.text[:1] == "-" and len(prev.text) '
        '== 1 and prev.text.isalpha() and "sup" in t.markup)\n            )',
        'nxt.text[:1] in RAISED_EXPONENT_SIGNS + "-" or (False))',
    ),
    (
        "M685",
        "chain/cell_build/raised.py",
        '        if c.tail or c.kind == "s" or c.tok >= len(tokens):\n            continue',
        '        if not c.free or c.tail or c.kind == "s" or c.tok >= len(tokens): continue',
    ),
    (
        "M685",
        "chain/cell_build/raised.py",
        "            out[x] = c._replace(free=False)\n\n\ndef raised_word_edges(",
        "            out[x] = c\n\n\ndef raised_word_edges(",
    ),
    (
        "M683",
        "reading/reader/builder.py",
        "            run.append(text[x])\n        else:",
        "            run.append(text[x]); out[-1] = (out[-1][0] + text[x], marks[x])\n        else:",
    ),
    (
        "M683",
        "reading/reader/builder.py",
        "        if out and out[-1][1] == marks[x]:\n            run.append(text[x])",
        "        if out:\n            run.append(text[x])",
    ),
    ("M621", "math/mathread.py", "        k = bisect.bisect_right(ends, lo)", "        k = 0"),
    ("M622", "math/equations.py", "    text = case_fractions.fold_unicode_case_fractions(text)", "    pass"),
    (
        "M622",
        "math/equations.py",
        "                    bare = case_fractions.fold_unicode_case_fractions(piece)",
        "                    bare = piece",
    ),
    (
        "M622",
        "math/equations.py",
        '_SIGNED_EXPONENT.sub(r"^{\\1\\2}", tex_prepass.unitex(bare.strip()))',
        "tex_prepass.unitex(bare.strip())",
    ),
    (
        "M700",
        "reading/fold.py",
        "    return 0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793 or 0x3251 <= o <= 0x32BF\n",
        "    return 0x2160 <= o <= 0x217F or 0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793 or "
        "0x3251 <= o <= 0x32BF\n",
    ),
    ("M701", "scorers/unit_tests/numbers.py", "> 1:\n        return None", "> 99: return None"),
    (
        "M702",
        "reading/reader/linescan.py",
        "[{IDEOGRAPHIC_COMMAS}](?=\\d{{3}}(?!\\d))",
        "[{IDEOGRAPHIC_COMMAS}](?=\\d)",
    ),
    ("M552", "reading/fold.py", "[{IDEOGRAPHIC_COMMAS}](?=\\d{{3}}(?!\\d))", "[{IDEOGRAPHIC_COMMAS}](?=\\d)"),
    (
        "M703",
        "scorers/unit_tests/blank_fields.py",
        '                found_here, why_here = _chain_blank_flat(t, f"<div>{markup}</div>")\n',
        "                found_here, why_here = 0, []\n",
    ),
    ("M707", "scorers/unit_tests/blank_fields.py", 'if out[idx[n]].cls == "Break"), 0)', "if False), 0)"),
    (
        "M704",
        "scorers/unit_tests/format_structure.py",
        "            if after_br[0] and out and pending[0] is None and not _OPENS_ITEM.match(s):",
        "            if False:",
    ),
    ("M705", "reading/fold.py", '_DEFAULT_IGNORABLE = "\\u034f\\u17b4', '_DEFAULT_IGNORABLE = "\\u17b4'),
    (
        "M706",
        "scorers/unit_tests/figure.py",
        "    return bool(fold.invisible(alt).strip())",
        "    return bool(alt.strip())",
    ),
    (
        "M706",
        "scorers/unit_tests/figure.py",
        '    prose = "".join(_prose(root))',
        '    prose = "".join(root.itertext())',
    ),
    ("M594", "chain/cell_build/__init__.py", "    raised_word_edges(out, tokens, gold)\n", ""),
    (
        "M562",
        "reading/reader/htmltree.py",
        "        if memo is not None and id(child) in memo:\n            parts.append(memo[id(child)])",
        "        if False:\n            parts.append(memo[id(child)])",
    ),
    (
        "M569",
        "scorers/unit_tests/table_cells.py",
        "            table.parent is not None\n            and ts\n            and "
        "(lead := _outer_headings(table, "
        "ts))",
        "        False and (lead := _outer_headings(table, ts))",
    ),
    (
        "M569",
        "reading/reader/htmlwalk.py",
        "                if cell_stack:\n                    st = cell_stack[-1]\n            "
        "        if st.placer.row < 0:",
        "                if cell_stack:\n                    st = cell_stack[0]\n             "
        "       if st.placer.row < 0:",
    ),
    (
        "M563",
        "chain/align.py",
        "    return equiv.current() is None and covered - len(a) > k\n",
        "    return equiv.current() is None and covered > k\n",
    ),
    (
        "M563",
        "scorers/unit_tests/table_cells.py",
        "    return letters - len(chain.cells(gold, chain.WORDS, gold=True, rules=rules)) > k",
        "    return letters > k",
    ),
    (
        "M512",
        "scorers/unit_tests/text_claims.py",
        '    return len(s) == 1 and unicodedata.category(s) in ("So", "Sm")\n',
        '    return len(s) >= 1 and unicodedata.category(s[:1]) in ("So", "Sm", "Lu", "Nd")\n',
    ),
    ("M511", "chain/cell_build/units.py", "        _signed_number_cells(out, tokens)\n", "        pass\n"),
    (
        "M499",
        "scorers/unit_tests/repeat.py",
        '            and ("enumerator" not in out[w.first].markup or out[w.first].text == lead)',
        '            and "enumerator" not in out[w.first].markup',
    ),
    (
        "M498",
        "scorers/unit_tests/repeat.py",
        "            counted = sum(1 for a, b in placed if a < at and where < b)",
        "            counted = 0",
    ),
    (
        "M500",
        "chain/cell_build/digit_runs.py",
        '                    and "enumerator" not in tokens[out[x].tok].markup\n              '
        "      and _past_enumerator(out, tokens, y)",
        "                    and False",
    ),
    ("M501", "chain/readings.py", "    return before or after", "    return True"),
    (
        "M487",
        "chain/cell_build/digit_runs.py",
        '                "enumerator" in tokens[out[y].tok].markup or "enumerator" '
        "in tokens[out[x].tok].markup",
        "                False",
    ),
    (
        "M488",
        "scorers/unit_tests/repeat.py",
        "    if isinstance(t.content, Text) and (prose := _text_groups_page(v.html)) is not None:",
        "    if False:",
    ),
    (
        "M482",
        "math/eq_match.py",
        "        c for t, c in code.items() if words and t[-1:].isalnum() and not t.startswith(GAP) "
        "and not _cjk(t)",
        "        c for t, c in code.items() if words and t[-1:].isalnum() and not t.startswith(GAP)",
    ),
    (
        "M484",
        "math/equations.py",
        "    html = html.translate(eq_match.WIDTH).translate(fold.FRACTION_SLASH)",
        "    html = html.translate(fold.FRACTION_SLASH)",
    ),
    (
        "M480",
        "scorers/unit_tests/compare.py",
        "    if (over := degenerate.check(value)) is not None:",
        "    if False:",
    ),
    (
        "M480",
        "scorers/unit_tests/degenerate.py",
        "    if elements > MAX_ELEMENTS:",
        "    if elements > MAX_ELEMENTS + 5:",
    ),
    (
        "M479",
        "scorers/unit_tests/degenerate.py",
        "    if len(value) - markup > MAX_TEXT:",
        "    if len(value) - markup > MAX_TEXT - 5:",
    ),
    (
        "M478",
        "chain/align.py",
        '    return 0 <= w.last < len(out) and "enumerator" in out[w.last].markup',
        "    return False",
    ),
    (
        "M476",
        "chain/cell_build/__init__.py",
        '        out = [c._replace(free=True) if "enumerator" in tokens[c.tok].markup else c for c in out]',
        "        pass",
    ),
    (
        "M472",
        "scorers/unit_tests/table_cells.py",
        "    if (bare, bare_markup) != (got, markup):",
        "    if False:",
    ),
    ("M468", "math/mathspans.py", "    body = _without_text(body)\n    return dense", "    return dense"),
    ("M466", "chain/search.py", "FREE_RUN = 64", "FREE_RUN = 4"),
    (
        "M467",
        "chain/search.py",
        "                        if free > cap:",
        "                        if False:",
    ),
    ("M458", "math/tex_prepass.py", "tex.translate(_PRIMES)", "tex"),
    ("M460", "scorers/unit_tests/verbatim.py", 'if not found and "marks_free" in located:', "if False:"),
    (
        "M460",
        "scorers/unit_tests/verbatim.py",
        "while (\n        gold\n        and gold[-1].cls == reader.SYM",
        "while (False and gold[-1].cls == reader.SYM",
    ),
    ("M464", "reading/reader/foldmap.py", "                before=before,\n            )", "            )"),
    ("M462", "chain/core.py", 'text = _BLANK_RUN.sub(" ", text)', "pass"),
    (
        "M428",
        "reading/fold.py",
        "        m.start() == 0 and token_before\n        or ",
        "        m.start() == 0 and False\n        or ",
    ),
    ("M256", "chain/core.py", '"z", "g", "k")', '"z", "g")'),
    ("M260", "chain/cost.py", " and {g.sym, o.sym} != {fold.TICK, fold.CROSS}", ""),
    (
        "M126",
        "reading/reader/foldmap.py",
        "    return not prev.isspace() and prev not in SUP_DIGITS and prev != SUP_MINUS",
        "    return False",
    ),
    (
        "M126",
        "reading/reader/foldmap.py",
        "        or ((c in SUP_DIGITS or c == SUP_MINUS) and bool(prev) and _exponent_base(prev, c))",
        "        or False",
    ),
    (
        "M127",
        "reading/fold.py",
        "_INVISIBLE = re.compile(",
        '_INVISIBLE = re.compile("(?!)")\n_UNUSED = re.compile(',
    ),
    ("M127", "reading/fold.py", '"[\\ue000-\\uf8ff" + ', '"[" + '),
    ("M127", "reading/fold.py", '_VISIBLE_FORMAT = frozenset("', '_VISIBLE_FORMAT = frozenset("" and "'),
    ("M127", "reading/fold.py", '== "Cf" and c not in', '== "Zz" and c not in'),
    (
        "M128",
        "reading/fold.py",
        '_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES)}]")',
        '_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES[:-3])}]")',
    ),
    (
        "M128",
        "reading/fold.py",
        '_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES)}]")',
        '_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES[:-3] + SINGLE_QUOTES[-1])}]")',
    ),
    (
        "M133",
        "tables/reads.py",
        "            if run and has_text:\n                break",
        "            if False:\n                break",
    ),
    (
        "M133",
        "tables/reads.py",
        "        if label is None:\n            if run and has_text:\n                break\n "
        "           continue",
        "        if label is None:\n            break",
    ),
    (
        "M133",
        "scorers/unit_tests/table_cells.py",
        "groups = [table.text[c] for c in tables.beside_spanning(table, rc)]",
        "groups = []",
    ),
    (
        "M140",
        "scorers/unit_tests/blank_fields.py",
        "        html, _TABLE_OPEN, _TABLE_CLOSE, lambda chunk: bool(tables.parse(chunk))",
        "        html, _TABLE_OPEN, _TABLE_CLOSE, lambda chunk: True",
    ),
    (
        "M139",
        "scorers/unit_tests/compare.py",
        "built[t.output_type] = _view(t.output_type, pred[t.output_type])",
        "built[t.output_type] = next((b for b in built.values() if isinstance(b, Verdict)), "
        "_view(t.output_type, "
        "pred[t.output_type]))",
    ),
    (
        "M135",
        "reading/reader/htmlwalk.py",
        '                            header=tag == "th" or st.thead_depth > 0,',
        '                            header=tag == "th",',
    ),
    ("M141", "scorers/unit_tests/unit_tests.py", "raise errors.SystemFailed(", "raise ValueError("),
    (
        "M128",
        "reading/fold.py",
        '_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES)}]")',
        '_SQUOTE = re.compile("[’]")',
    ),
    ("M128", "reading/fold.py", ".replace(_TEX_QUOTE, '\"')", ""),
    (
        "M128",
        "reading/fold.py",
        '_DQUOTE = re.compile(f"[{DOUBLE_QUOTES}]")',
        '_DQUOTE = re.compile(f"[{DOUBLE_QUOTES[:-2]}]")',
    ),
    (
        "M128",
        "reading/fold.py",
        '_DQUOTE = re.compile(f"[{DOUBLE_QUOTES}]")',
        '_DQUOTE = re.compile(f"[{DOUBLE_QUOTES}]")\n_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES)'
        '}\\"]")',
    ),
    ("M129", "reading/fold.py", "for pattern, arrow in _ARROWS:", "for pattern, arrow in ():"),
    ("M129", "reading/classes.py", "\\u21c9\\u21d2", "\\u21c9"),
    ("M129", "reading/classes.py", '"\\u2b05\\u2b60', '"\\u2b60'),
    ("M129", "reading/classes.py", "\\u2b06\\u2b61", "\\u2b61"),
    (
        "M697",
        "scorers/unit_tests/blank_fields.py",
        "    return not any(c.isalnum() or c in _CHECKED for c in region)",
        "    return not any(c in _CHECKED for c in region)",
    ),
    ("M130", "reading/fold.py", '"." if m[1] else ","', '"." if m[1] else "."'),
    ("M551", "reading/fold.py", '    return _DECIMAL_MIDDOT.sub(".", s)', "    return s"),
    (
        "M551",
        "reading/fold.py",
        '_DECIMAL_MIDDOT = regex.compile(rf"(?<=\\d)[{FOLD_DECIMAL_MIDDOTS}](?=\\d)")',
        '_DECIMAL_MIDDOT = regex.compile(rf"[{FOLD_DECIMAL_MIDDOTS}](?=\\d)")',
    ),
    (
        "M132",
        "reading/fold.py",
        '_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{3,}}")',
        '_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{2,}}")',
    ),
    (
        "M132",
        "reading/fold.py",
        '_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{3,}}")',
        '_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{4,}}")',
    ),
    ("M132", "reading/fold.py", "(?:={_IN_BLOCK_SPACE}*){{3,}}", "(?:={_IN_BLOCK_SPACE}*){{2,}}"),
    ("M132", "reading/fold.py", "(?:={_IN_BLOCK_SPACE}*){{3,}}", "(?:={_IN_BLOCK_SPACE}*){{4,}}"),
    ("M132", "reading/fold.py", "(?:\\*{_IN_BLOCK_SPACE}*){{3,}}", "(?:\\*{_IN_BLOCK_SPACE}*){{2,}}"),
    ("M132", "reading/fold.py", "(?:\\*{_IN_BLOCK_SPACE}*){{3,}}", "(?:\\*{_IN_BLOCK_SPACE}*){{4,}}"),
    (
        "M136",
        "scorers/unit_tests/table_cells.py",
        '    k = getattr(thr, "k", 0)\n    # a cell with <sup>/<sub>/<br> is read with its markup',
        '    k = min(getattr(thr, "k", 0), len(want) // 2)\n'
        "    # a cell with <sup>/<sub>/<br> is read with its markup",
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'AS_TEXT = frozenset({"text", "list", "form"})',
        'AS_TEXT = frozenset({"text", "list"})',
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'AS_TEXT = frozenset({"text", "list", "form"})',
        'AS_TEXT = frozenset({"text", "form"})',
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'AS_TEXT = frozenset({"text", "list", "form"})',
        'AS_TEXT = frozenset({"text"})',
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'AS_TEXT = frozenset({"text", "list", "form"})',
        'AS_TEXT = frozenset({"text", "list", "form", "caption"})',
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind',
        'ok = b.label in AS_TEXT if t.kind in ("text", "heading") else b.label == t.kind',
    ),
    (
        "M137",
        "scorers/unit_tests/layout_format.py",
        'ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind',
        "ok = b.label == t.kind",
    ),
    (
        "M133",
        "scorers/unit_tests/table_cells.py",
        "groups += [table.text[first]] if first is not None and first != rc else []",
        "pass",
    ),
    (
        "M133",
        "scorers/unit_tests/table_cells.py",
        "        runs = [\n            run,\n            tables.section(\n                table,\n "
        "               rc,\n                repeated=lambda x: _located(want, x, thr, t.section),\n "
        "               key=(want, thr + 0.0, thr.k, t.section),\n            ),\n        ]",
        "        runs = [run]",
    ),
    (
        "M133",
        "scorers/unit_tests/table_cells.py",
        "if not in_run and not any(_located(want, g, thr, t.section) for g in groups):",
        "if not in_run and not any(_located(want, g, thr, t.section) for g in groups) and False:",
    ),
    (
        "M133",
        "tables/reads.py",
        "if len(across) == 1 and (x := next(iter(across)))[0] == r and table.text[x].strip() and width > 1:",
        "if False:",
    ),
    (
        "M134",
        "scorers/unit_tests/table_cells.py",
        "        if not _in_order(t.row_groups, beside, t.max_diffs):",
        "        if False and not _in_order(t.row_groups, beside, t.max_diffs):",
    ),
    (
        "M134",
        "scorers/unit_tests/table_cells.py",
        "    return len(want) in reachable",
        "    return all(any(_one_of(w, g, _cell_threshold(w, max_diffs), w, locator=True) for "
        "g in got) for w in want)",
    ),
    (
        "M134",
        "tables/reads.py",
        "x = _filled(table, ((i, c) for i in range(r - 1, -1, -1)), stop=table.headings)",
        "x = None",
    ),
    (
        "M134",
        "tables/reads.py",
        "                self.out.append(x)\n        self.counts.append(len(self.out))\n\n\ndef _empty",
        "                self.out.insert(0, x)\n        self.counts.append(len(self.out))\n\n\ndef _empty",
    ),
    (
        "M135",
        "tables/reads.py",
        'if c != cell and c in table.headings and table.text.get(c, "").strip():\n            '
        "headings.add(c)",
        'if c != cell and table.text.get(c, "").strip(): headings.add(c)',
    ),
    (
        "M135",
        "tables/reads.py",
        "    res = frozenset((headings or ends) - {cell})",
        "    res = frozenset(ends - {cell})",
    ),
    (
        "M135",
        "scorers/unit_tests/table_cells.py",
        'walk = {"top_heading": "up", "left_heading": "left", "right_heading": "right"}',
        'walk = {"top_heading": "up", "left_heading": "up", "right_heading": "right"}',
    ),
    (
        "M135",
        "scorers/unit_tests/table_cells.py",
        'walk = {"top_heading": "up", "left_heading": "left", "right_heading": "right"}',
        'walk = {"top_heading": "up", "left_heading": "right", "right_heading": "right"}',
    ),
    (
        "M138",
        "scorers/unit_tests/compare.py",
        "if pred.get(t.output_type) is None:",
        "if t.output_type not in pred:",
    ),
    (
        "M138",
        "scorers/unit_tests/compare.py",
        "if pred.get(t.output_type) is None:",
        'if (pred.get(t.output_type) or pred.get("html")) is None:',
    ),
    ("M138", "scorers/unit_tests/compare.py", 'f"no {t.output_type} output"', 'f"missing {t.output_type}"'),
    ("M138", "scorers/unit_tests/compare.py", "if pred.get(t.output_type) is None:", "if False:"),
    (
        "M139",
        "scorers/unit_tests/compare.py",
        'f"malformed {output_type} output: {e}"',
        'f"bad {output_type}: {e}"',
    ),
    (
        "M139",
        "scorers/unit_tests/compare.py",
        "except views.MalformedOutput as e:\n        return",
        "except views.MalformedOutput as e:\n        raise\n        return",
    ),
    (
        "M139",
        "reading/views.py",
        "    if not isinstance(s, str):\n        raise MalformedOutput",
        "    if False:\n        raise MalformedOutput",
    ),
    ("M139", "reading/views.py", "if not isinstance(raw, list):", "if False:"),
    (
        "M139",
        "reading/views.py",
        'if not (isinstance(b, dict) and {"label", "bbox"} <= set(b) <= {"label", "bbox", "text"}):',
        "if not isinstance(b, dict):",
    ),
    (
        "M139",
        "reading/views.py",
        "if not (isinstance(label, str) and label in LABELS):",
        "if not isinstance(label, str):",
    ),
    (
        "M139",
        "reading/views.py",
        "all(\n                isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= "
        "x <= 1 for x in bbox)",
        "all(\n                isinstance(x, (int, float)) and 0 <= x <= 1 for x in bbox)",
    ),
    (
        "M139",
        "reading/views.py",
        "isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1 for x in bbox",
        "isinstance(x, (int, float)) and not isinstance(x, bool) for x in bbox",
    ),
    (
        "M139",
        "reading/views.py",
        "isinstance(bbox, (list, tuple)) and len(bbox) == 4 and",
        "isinstance(bbox, (list, tuple)) and",
    ),
    ("M139", "reading/views.py", "if not (text is None or isinstance(text, str)):", "if False:"),
    (
        "M140",
        "scorers/unit_tests/table_cells.py",
        'return False, "no tables found"',
        'return False, "no table"',
    ),
    (
        "M140",
        "scorers/unit_tests/layout_format.py",
        '    if b is None:\n        return _mark(False, f"no block covers {MIN_PLACE_COVER:.0%} '
        'of its place")',
        '    if b is None:\n        return _mark(False, "no block")',
    ),
    (
        "M141",
        "scorers/unit_tests/unit_tests.py",
        "return self.score({}, tests)",
        'return self.score({"html": "", "blocks": []}, tests)',
    ),
    ("M141", "scorers/unit_tests/unit_tests.py", "len(pages) == 1 and", "len(pages) >= 1 and"),
    ("M141", "scorers/unit_tests/unit_tests.py", "isinstance(pages, list) and", "True and"),
    ("M142", "scorers/unit_tests/unit_tests.py", "statistics.fmean(head)", "float(statistics.median(head))"),
    ("M142", "scorers/unit_tests/unit_tests.py", "statistics.fmean(head)", "float(max(head))"),
    (
        "M142",
        "vocab.py",
        'HEADLINE_FAMILIES = ("text", "tables", "layout")',
        'HEADLINE_FAMILIES = ("text", "tables", "layout", "format")',
    ),
    (
        "M142",
        "vocab.py",
        'HEADLINE_FAMILIES = ("text", "tables", "layout")',
        'HEADLINE_FAMILIES = ("text", "tables")',
    ),
    (
        "M142",
        "scorers/unit_tests/unit_tests.py",
        'or [\n        x["score"] for x in families.values()\n    ]',
        "or [0.0]",
    ),
    ("M142", "scorers/unit_tests/unit_tests.py", 'c["passed"] += ok', 'c["passed"] += 1'),
    ("M142", "vocab.py", '"page_near_empty": "text",', '"page_near_empty": "layout",'),
    (
        "M143",
        "scorers/unit_tests/unit_tests.py",
        'c["tests"] += 1',
        'c["tests"] += 1 if c["tests"] < 3 else 0',
    ),
    (
        "M143",
        "scorers/unit_tests/unit_tests.py",
        '"score": passed[k] / n,',
        '"score": passed[k] / n if n < 6 else passed[k] / (n + 1),',
    ),
    (
        "M144",
        "scorers/unit_tests/unit_tests.py",
        '            "result": v.result,\n            "why": v.why,\n        }\n        for v in verdicts',
        '            "result": "pass",\n            "why": v.why,\n        }\n        for v in verdicts',
    ),
    (
        "M144",
        "scorers/unit_tests/unit_tests.py",
        'result |= _count(\n            (\n                v.result == "pass",',
        "result |= _count((True,",
    ),
    (
        "M241",
        "scorers/unit_tests/verbatim.py",
        "    out = chain.tokens_of_output(\n        htmlquery.strip_empty_marks(v.html)"
        ".replace(_reader_wraps.ANCHOR_WRAP, "
        '"\\ufffd")\n    )',
        '    out = chain.tokens_of_output(v.html.replace(_reader_wraps.ANCHOR_WRAP, "\\ufffd"))',
    ),
    (
        "M151",
        "scorers/unit_tests/verbatim.py",
        "            return any(chain.equal(g, x, point, t.max_diffs, rules=rules) for g in golds)",
        "            return any(chain.equal(g, x, point, t.max_diffs + 3, rules=rules) for g in golds)",
    ),
    (
        "M152",
        "scorers/unit_tests/verbatim.py",
        "        keep.append(tok)\n    return keep",
        "        keep.append(dataclasses.replace(tok, cls=chain.WORD) if tok.cls == chain.QTY "
        "else tok)\n    return keep",
    ),
    (
        "M152",
        "scorers/unit_tests/verbatim.py",
        "        keep.append(tok)\n    return keep",
        '        keep.append(dataclasses.replace(tok, canon=tok.canon.lstrip("+-−")) if tok.cls '
        "== chain.QTY else tok)\n    return keep",
    ),
    (
        "M152",
        "scorers/unit_tests/verbatim.py",
        "        keep.append(tok)\n    return keep",
        '        keep.append(dataclasses.replace(tok, canon=tok.canon.replace("e-", "e+")) if '
        "tok.cls == chain.QTY else tok)\n    return keep",
    ),
    (
        "M246",
        "reading/fold.py",
        "touches = (i and _LETTER_OR_DIGIT.match(s, i - 1)) or (j < len(s) and _LETTER_OR_DIGIT.match(s, j))",
        "touches = (i and _LETTER_OR_DIGIT.match(s, i - 1)) and (j < len(s) and _LETTER_OR_DIGIT.match(s, "
        "j))",
    ),
    ("M246", "reading/fold.py", "run = m[0].rstrip()", "run = m[0]"),
    (
        "M153",
        "scorers/unit_tests/verbatim.py",
        "for k, c in enumerate(regions.pair(t.start, t.end, opens, ends, len(out))):",
        "for k, c in enumerate(regions.pair(t.start, t.end, opens, ends, len(out))[:1]):",
    ),
    (
        "M154",
        "scorers/unit_tests/regions.py",
        "e = next((w for w in ends if w.first > last), None)",
        "e = next((w for w in ends if w.first > last + 9), None)",
    ),
    (
        "M246",
        "scorers/unit_tests/verbatim.py",
        "    want = fold.fold(text)",
        "    want = fold.fold_cased(text)",
    ),
    (
        "M243",
        "scorers/unit_tests/verbatim.py",
        "if before not in (chain.WORD, chain.QTY) and after not in (chain.WORD, chain.QTY):",
        "if before not in (chain.WORD, chain.QTY) and after not in (chain.WORD, chain.QTY) and k - j >= 8:",
    ),
    (
        "M243",
        "scorers/unit_tests/verbatim.py",
        "golds = [_dots_blank(_uncompared(g), anchored) for g in readings]",
        "golds = list(readings)",
    ),
    (
        "M156",
        "scorers/unit_tests/regions.py",
        'out.append(Copy(last, e.first, ""))',
        'out.append(Copy(last, n, ""))',
    ),
    (
        "M157",
        "scorers/unit_tests/verbatim.py",
        "            return any(chain.equal(g, x, point, t.max_diffs, rules=rules) for g in golds)",
        "            return any(chain.equal(g, x, point, 99, rules=rules) for g in golds)",
    ),
    (
        "M244",
        "scorers/unit_tests/verbatim.py",
        "chain.windows(gold, out, chain.WORDS, 0, rules=located)",
        "chain.windows(gold, out, chain.WORDS, 1, rules=located)",
    ),
    (
        "M245",
        "scorers/unit_tests/text_claims.py",
        "not found within {a.max_diffs} edits at {point}",
        "not found within {a.max_diffs} edit at {point}",
    ),
    ("M161", "scorers/unit_tests/no_excess.py", "REPEAT_RUN = 16", "REPEAT_RUN = 12"),
    (
        "M161",
        "scorers/unit_tests/no_excess.py",
        "if not (twice := [r for r, n in runs.items() if n >= 2]):",
        "if not (twice := [r for r, n in runs.items() if n >= 3]):",
    ),
    (
        "M162",
        "scorers/unit_tests/no_excess.py",
        '            if tag == "math" or "img-text" in child.attrib.get("class", "").split():',
        '            if tag == "mathx" or "img-text" in child.attrib.get("class", "").split():',
    ),
    (
        "M167",
        "scorers/unit_tests/no_excess.py",
        '            if tag == "math" or "img-text" in child.attrib.get("class", "").split():',
        '            if tag in ("table", "math") or "img-text" in child.attrib.get("class", "").split():',
    ),
    (
        "M162",
        "scorers/unit_tests/no_excess.py",
        "    for a, b in reversed(mathread.spans(s)):",
        "    for a, b in reversed([]):",
    ),
    (
        "M162",
        "scorers/unit_tests/no_excess.py",
        '            elif tag == "figure":',
        '            elif tag == "figurex":',
    ),
    (
        "M166",
        "scorers/unit_tests/no_excess.py",
        "toks = reader.read(f\"<p>{_html.escape(_JOINED.sub('', s))}</p>\", rules=_WORDS_RULES).tokens",
        'toks = reader.read(f"<p>{_html.escape(s)}</p>", rules=_WORDS_RULES).tokens',
    ),
    (
        "M166",
        "scorers/unit_tests/no_excess.py",
        "root = htmltree.clone_tree(htmltree.parse_readonly(html))",
        'root = htmltree.clone_tree(htmltree.parse_readonly(html.replace("<!--", "").replace("-->", '
        '"").replace("&lt;", "<").replace("&gt;", ">")))',
    ),
    (
        "M163",
        "scorers/unit_tests/no_excess.py",
        "gold, got = collections.Counter(words(t.content)), collections.Counter(page)",
        "gold, got = collections.Counter(set(words(t.content))), collections.Counter(page)",
    ),
    (
        "M164",
        "scorers/unit_tests/no_excess.py",
        "if not (twice := [r for r, n in runs.items() if n >= 2]):",
        "if not (twice := [r for r, n in runs.items() if n >= 50]):",
    ),
    (
        "M170",
        "scorers/unit_tests/text_claims.py",
        "    ok, _ = found(t.content, _visible(v))\n    return _mark(not ok,",
        "    ok, _ = found(t.content._replace(max_diffs=0), _visible(v))\n    return _mark(not ok,",
    ),
    (
        "M170",
        "scorers/unit_tests/text_claims.py",
        "    ok, _ = found(t.content, _visible(v))\n    return _mark(not ok,",
        "    ok, _ = found(t.content, v)\n    return _mark(not ok,",
    ),
    (
        "M171",
        "scorers/unit_tests/text_claims.py",
        "    ok, _ = found(t.content, _visible(v))\n    return _mark(not ok,",
        '    ok, _ = found(t.content, views.html(re.sub(r"<li\\b.*?</li>", "", _visible(v).html, '
        "flags=re.S)))\n    return _mark(not ok,",
    ),
    (
        "M172",
        "scorers/unit_tests/text_claims.py",
        "    ok, _ = found(t.content, _visible(v))\n    return _mark(not ok,",
        "    ok, _ = found(t.content._replace(max_diffs=t.content.max_diffs // 2), _visible(v))\n "
        "   return _mark(not ok,",
    ),
    (
        "M173",
        "scorers/unit_tests/text_claims.py",
        "ok, _ = found(t.content, _visible(v))",
        'ok, _ = found(t.content._replace(text=re.sub(r"\\d", "0", t.content.text)) if isinstance(t.content, '
        'Text) else t.content, views.html(re.sub(r"\\d", "0", _visible(v).html)))',
    ),
    (
        "M174",
        "scorers/unit_tests/layout_format.py",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]",
        "b for b in blocks[:1] if any(schema.label_le(b.label, k) for k in t.kinds)]",
    ),
    (
        "M174",
        "scorers/unit_tests/layout_format.py",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds) and _area(b.bbox) > 0.001]",
    ),
    (
        "M175",
        "scorers/unit_tests/layout_format.py",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]",
        'b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds) or b.label == "figure"]',
    ),
    (
        "M176",
        "scorers/unit_tests/layout_format.py",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]",
        'b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds) and b.text == ""]',
    ),
    (
        "M177",
        "scorers/unit_tests/layout_format.py",
        "b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]",
        'b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds) and b.label != "heading"]',
    ),
    (
        "M197",
        "scorers/unit_tests/compare.py",
        'blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)',
        'blank = any(g.blank or g.test_type == "page_near_empty" and g.settings.get("max_chars") '
        "== 0 for g in gold)",
    ),
    (
        "M454",
        "scorers/unit_tests/compare.py",
        'if blank and pred.get("blocks") is None and any(v is not None for v in pred.values()):',
        'if False and pred.get("blocks") is None and any(v is not None for v in pred.values()):',
    ),
    (
        "M455",
        "scorers/unit_tests/compare.py",
        'if blank and pred.get("blocks") is None and any(v is not None for v in pred.values()):',
        'if blank and pred.get("blocks") is None:',
    ),
    (
        "M456",
        "scorers/unit_tests/compare.py",
        'blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)',
        "blank = True",
    ),
    (
        "M457",
        "scorers/unit_tests/compare.py",
        'blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)',
        'blank = any(g.test_type == "page_near_empty" for g in gold)',
    ),
    (
        "M197",
        "scorers/unit_tests/compare.py",
        'blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)',
        "blank = False",
    ),
    (
        "M242",
        "scorers/unit_tests/verbatim.py",
        "            return any(chain.equal(g, x, point, t.max_diffs, rules=rules) for g in golds)",
        "            return any(chain.equal(g, x, chain.WORDS, t.max_diffs, rules=rules) for g in golds)",
    ),
    (
        "M407",
        "math/equations.py",
        '    if any(_piece_run(want, tex) for tex, _, _, _ in spans_):\n        return True, ""',
        '    if False: return True, ""',
    ),
    (
        "M408",
        "math/eq_match.py",
        "    if exact:\n        return re.fullmatch(enc(HARD) + skip + body + skip + enc(HARD), "
        "text) is not None",
        "    if exact:\n        return True",
    ),
    (
        "M409",
        "math/eq_symbols.py",
        '            return ["binom(", *base, ",", *under, ")"]',
        '            return [*base, "_(", *under, ")"]',
    ),
    (
        "M410",
        "math/eq_symbols.py",
        '            return ["binom(", *base, ",", *under, ")"]',
        '            return ["binom(", *under, ",", *base, ")"]',
    ),
    (
        "M411",
        "math/eq_symbols.py",
        "    if any(_invisible(t.text) for t in e[0].iter()):\n        return False",
        "",
    ),
    ("M412", "math/eq_symbols.py", "        if _is_surd(k) and (kind", "        if False and (kind"),
    ("M413", "math/eq_symbols.py", 'kind in ("mi", "mn") and not _continues(after)', 'kind in ("mi", "mn")'),
    (
        "M414",
        "math/eq_symbols.py",
        'if tag == "mi" and len(kids) == 1 and _overset_ring(kids[0]):',
        "if False:",
    ),
    (
        "M415",
        "math/eq_symbols.py",
        '        and _walk(e[1]) == ["∘"]\n    )',
        '            and _walk(e[1]) in (["∘"], ["•"], ["a"]))',
    ),
    (
        "M416",
        "reading/markdown.py",
        "        parts[i] = _hold_math(parts[i], held, pads, rows=bool(i % 2))\n",
        "",
    ),
    (
        "M540",
        "scorers/unit_tests/verbatim.py",
        "        return chain.windows(gold, out, chain.WORDS, 0, rules=located)",
        "        return chain.windows(gold, out, chain.TEXT, 0, rules=located)",
    ),
    (
        "M540",
        "scorers/unit_tests/blank_fields.py",
        "ws = chain.windows(gold, _out, chain.WORDS, 0, rules=rules)  # one cell",
        "ws = chain.windows(gold, _out, chain.TEXT, 0, rules=rules)  # one cell",
    ),
    (
        "M543",
        "scorers/unit_tests/repeat.py",
        "import re\n",
        "import re\nimport difflib\n",
    ),
    # Step 7a (per-character Token.marks): M940-M942
    (
        "M940",
        "reading/reader/markmap.py",
        "return (parent_fmt | default_m | add_m) - drop_m",
        "return parent_fmt | default_m",
    ),
    (
        "M940",
        "reading/reader/markmap.py",
        "if tag in ALSO:\n        default_m |= {ALSO[tag]}",
        "if False:\n        default_m |= {ALSO[tag]}",
    ),
    ("M941", "reading/reader/markmap.py", "fmts[-1] = fmts[-1] | {OVERLAYS[c]}", "pass"),
    ("M941", "reading/reader/texmarks.py", "runs = math_runs(body, base_fmt)", "runs = None"),
    (
        "M941",
        "reading/reader/markmap.py",
        "default_m = frozenset({TAGS[tag]} if tag in TAGS else ()) - own_m",
        "default_m = frozenset({TAGS[tag]} if tag in TAGS else ())",
    ),
    (
        "M941",
        "reading/reader/markalign.py",
        "    if not spans_list and post_segs == pre_segs:",
        "    if not spans_list:",
    ),
    (
        "M942",
        "reading/reader/builder.py",
        "key = (tuple(segments), tuple(fmt_segs), self.rules, self.output, cell is not None)",
        "key = (tuple(segments), self.rules, self.output, cell is not None)",
    ),
    # Step 7b (format reads Token.marks directly): M943-M944
    (
        "M943",
        "scorers/unit_tests/layout_format.py",
        "                if idx is None:\n                    idx = _subsequence_cells(gold, toks, "
        "w, crules, start, end, len(want_ctx))",
        "                if False:\n                    idx = _subsequence_cells(gold, toks, w, "
        "crules, start, end, len(want_ctx))",
    ),
    (
        "M943",
        "scorers/unit_tests/layout_format.py",
        "            ok = not missing and not spill and not carried",
        "            ok = not missing and not carried",
    ),
    (
        "M943",
        "reading/reader/foldmap.py",
        "                        if a0 == b0:\n                            return u_fmt[at[a0]]",
        "                        if True:\n                            return u_fmt[at[a0]]",
    ),
    (
        "M944",
        "scorers/unit_tests/layout_format.py",
        "    if absent and not own and not _has_evidence(evidence, absent):",
        "    if False and absent and not own and not _has_evidence(evidence, absent):",
    ),
    ("M950", "math/katexread.py", '        if mv == "bold":', "        if False:"),
    (
        "M950",
        "math/katexread.py",
        '            return f"{_mml_text(kids[0], glyph_scripts, src)}/{_mml_text(kids[1], glyph_scripts, '
        'src)}"',
        '            return f"{_mml_text(kids[0], glyph_scripts, src)}{_mml_text(kids[1], glyph_scripts, '
        'src)}"',
    ),
    (
        "M950",
        "math/katexread.py",
        "    tex = tex_prepass.strip_cfrac_align(tex_prepass.text_groups_with_scripts(tex))",
        "    tex = tex_prepass.strip_cfrac_align(tex)",
    ),
    ("M951", "math/katexread.py", '            return {"error": str(e)[:300]}', "            raise"),
    # Step 2 (ONE fold): M932-M935
    (
        "M932",
        "reading/fold.py",
        "    return boxes(s, line_start=line_start, marked=True)",
        "    return boxes(s, line_start=line_start, marked=False)",
    ),
    ("M932", "reading/fold.py", "LEADER_MIN_WEIGHT = leaders.MIN_WEIGHT", "LEADER_MIN_WEIGHT = 3"),
    (
        "M933",
        "scorers/unit_tests/lint.py",
        "    return ch.isalpha() and charscripts.script_class(ch) == charscripts.SPACED",
        '    return ch.isalpha() and unicodedata.name(ch, "").startswith(("LATIN", "GREEK", "CYRILLIC"))',
    ),
    ("M934", "scorers/unit_tests/tests.py", "    if cost is not None and d >= cost:", "    if False:"),
    (
        "M935",
        "math/mathread.py",
        r'    dense = re.sub(r"\s+", " ", inner) if keep_blanks else mathspans.dense(body)',
        "    dense = mathspans.dense(body)",
    ),
    # Step 5 (Option A2): M936-M939
    ("M936", "chain/windows.py", '    if not whole and "number_in_qty" in rules:', "    if False:"),
    ("M937", "reading/reader/qtyscan.py", "MAX_TRAILING_UNIT_LETTERS = 3", "MAX_TRAILING_UNIT_LETTERS = 4"),
    ("M937", "chain/cell_build/units.py", "        and is_short_letter_run(nxt.text)", "        and False"),
    (
        "M938",
        "chain/cost.py",
        '            (g.kind == o.kind and not (g.kind == "d" and g.up != o.up and g.start != o.start))',
        "                g.kind == o.kind",
    ),
    (
        "M938",
        "chain/cell_build/words.py",
        "                and not _blank_is_free(out, x, c.tok - 1)",
        "                and True",
    ),
    (
        "M939",
        "reading/reader/charscripts.py",
        "    return len(ch) == 1 and is_digit(ch) and unicodedata.digit(ch) == 0",
        '    return ch == "0"',
    ),
]


# Mutants that no test can kill because the change is not observable through the scorer: listed with
# the reason, run by
# no one, kept so that a reader of this file sees they were looked at.
EQUIVALENT = [
    (
        "M529",
        "scorers/unit_tests/verbatim.py",
        "    if not result[0] and _GLUED_SUP.search(v.html):",
        "    if False:",
        "the glyph fallback (`Mg<sup>2</sup>` as `Mg²`): same evidence as the M612 entry below: "
        "with `_GLUED_SUP` matching nothing, so this "
        "fallback and the digit one beside it dead, no probe row, no case of 924 grids and 6000 "
        "random pages changes its verdict; the chain reads "
        "the raised figure as the digit and as the glyph on its own (rule sup_digits)",
    ),
    (
        "M526",
        "scorers/unit_tests/format_structure.py",
        '            if t.cls == "Wrap":\n                continue',
        "            if False:\n                continue",
        "`format_structure.reading`, the function it is in, has no caller (grep over the package, "
        "tests and scripts: only its definition): "
        "headings and list items are read by `opens_with` and `_lines_html`; the function is dead "
        "code (a candidate for removal)",
    ),
    (
        "M162",
        "scorers/unit_tests/no_excess.py",
        's = _MATH_DELIMITED.sub(" ", views.text(str(soup), alt=False))',
        's = _MATH_DELIMITED.sub(" ", views.text(str(soup), alt=True))',
        "views.html(...).html, the only text `_repeat_text` is given (by no_excess_repeats), has "
        "the `alt` attribute of every image removed "
        "when the view is built (`<img alt='ZZ' src='x'>` is `<img src=\"x\">`), so `views.text(..., "
        "alt=True)` finds no description to add",
    ),
    (
        "M612",
        "scorers/unit_tests/verbatim.py",
        '_GLUED_SUP = re.compile(r"(?<=[^\\W\\d_])<sup>(\\d{1,3})</sup>", re.I)',
        '_GLUED_SUP = re.compile(r"(?<=[^\\W\\d_])<sup>(\\d{1,3})</sup>")',
        "no input found that tells them apart, and none that needs the two fallbacks `_GLUED_SUP` "
        "opens in verbatim._region_check at all: "
        "with the pattern matching nothing (both fallbacks dead), render.py --write gives every "
        "probe row the same verdict, and 924 "
        "gold/page/anchor grids (R2, R², R23, Mg2+ ... against `<SUP>`, `<sup>` pages, three anchor "
        "settings) and 6000 random pages "
        "agree with the original: the chain already reads a raised figure glued after a letter "
        "as the digit and as the glyph (rule sup_digits), "
        "so the case of the tag name is read by the first reading (vb-tag-upper-case), not by "
        "these fallbacks",
    ),
    (
        "M130",
        "reading/fold.py",
        ".translate(_CJK_PUNCT)",
        "",
        "cjk_punct runs after NFKC in both its callers (normalize._cased line `nfkc(...)` first; "
        "reading/fold.py FOLD puts the 'nfkc' op "
        "before 'ellipsis_cjk'), and NFKC already writes each of the 11 full-width marks as the "
        "ASCII mark the table gives "
        "(test_full_width_punctuation_reads_as_its_ascii_mark asserts it): no text reaches the "
        "table holding one",
    ),
    (
        "M130",
        "reading/fold.py",
        '"，": ",", "．"',
        '"，": ".", "．"',
        "the same: '，' is ',' after NFKC, so its table entry is never read (the "
        "mutant's '.' is unreachable)",
    ),
    (
        "M601",
        "reading/reader/htmlwalk.py",
        '                        if strike_free and (struck or "s" in markup[-1]):',
        "                        if strike_free:",
        "the image-alt branch is read only under chain.reading_alt() (figure_text) "
        "through chain._read_output(..., "
        "strike_free), "
        "whose text only sets the 'struck' feature flag (chain 1873-1875); the tokens come from "
        "chain.unstruck",
    ),
]


def node(label: str) -> str:
    """The pytest id of the test that states relation `label`."""
    from metamorphic.render_certificate import load_every_test_file
    from metamorphic.common import RELATIONS

    load_every_test_file()
    fn = RELATIONS[label]["fn"]
    return f"{Path(sys.modules[fn.__module__].__file__).relative_to(ROOT)}::{fn.__name__}"


def run(node_id: str, edit: tuple[str, str, str] | None) -> int:
    """pytest's exit code for `node_id` against a copy of the scorer with `edit` = (file, old,
    new) applied."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "omni_parse_bench"
        shutil.copytree(ROOT / "omni_parse_bench", copy, ignore=shutil.ignore_patterns("__pycache__"))
        if edit:
            path, old, new = edit
            text = (copy / path).read_text()
            if old not in text:
                return 99
            (copy / path).write_text(text.replace(old, new))
        code = (
            f"import sys; sys.path.insert(0, {tmp!r}); import omni_parse_bench; "
            f"assert omni_parse_bench.__file__.startswith({tmp!r}); import pytest; "
            f"sys.exit(pytest.main(['-q', '-x', '-p', 'no:cacheprovider', '--no-header', '-rN', "
            f"{node_id!r}]))"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "tests") + os.pathsep + str(ROOT)},
        )
        return done.returncode


def main(labels: list[str]) -> int:
    if unknown := set(labels) - {m[0] for m in MUTATIONS}:
        print(f"no mutations for {sorted(unknown)}")
        return 2
    chosen = [m for m in MUTATIONS if not labels or m[0] in labels]
    bad = 0
    for label in dict.fromkeys(m[0] for m in chosen):
        if (code := run(node(label), None)) != 0:
            print(f"{label}: the control run on an unchanged copy failed (exit {code})")
            bad += 1
    for label, path, old, new in chosen:
        code = run(node(label), (path, old, new))
        verdict = {1: "killed", 0: "SURVIVED", 99: "TARGET NOT FOUND"}.get(code, f"ERROR (exit {code})")
        bad += verdict != "killed"
        print(f"{label:5} {path:30} {old[:50]!r} -> {new[:30]!r}: {verdict}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
