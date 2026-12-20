"""Cases for docs/contributors/internals.md: how an output becomes the text the tests compare."""
from omni_parse_bench import chain

import collections
import random

from cases import cell, code, folds, order, reading, repeat, table, text

from omni_parse_bench import tables, vocab

from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import tests as T
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def md_text(label, rule, md, expect):
    return reading(
        label, rule, code(md), expect, lambda: chain.fold_text(views.html(markdown.to_html(md)).text)
    )


def md_tables(label, rule, md, expect):
    def run():
        ts = tables.of(views.html(markdown.to_html(md)))
        return (
            " / ".join(" | ".join(t.text[c] or "(empty)" for c in sorted(t.text)) for t in ts) or "no table"
        )

    return reading(label, rule, code(md), expect, run)


def seen(label, rule, out, expect):
    return reading(label, rule, code(out), expect, lambda: chain.fold_text(views.html(out).text))


def loads(label, rule, test_type, args, expect, settings=None, show=None):
    """Whether a test with these args loads: "loads", or "refused"."""
    t = {
        "id": "t",
        "test_type": test_type,
        "output_type": vocab.READS[test_type],
        "derivation": vocab.DERIVATIONS[0],
        "tags": [],
        "args": args,
        "settings": settings or {},
    }

    def run():
        try:
            T.test("page", t)
            return "loads"
        except ValueError:
            return "refused"

    shown = ", ".join(
        f"{k} {code(v.get('text', v.get('latex', '')))}"
        + (f" (md {v['max_diffs']})" if "max_diffs" in v else "")
        for k, v in args.items()
    )
    return reading(label, rule, show or f"{test_type}: {shown}", expect, run)


def osa(needle: str, hay: str) -> int:
    """The fewest edits from `needle` to the whole of `hay`, an adjacent swap one edit: a plain DP.
    Whole, because a
    match starts and ends at word edges: the needle is matched against the one word the edits made of it."""
    prev2, prev = None, list(range(len(hay) + 1))
    for i in range(1, len(needle) + 1):
        cur = [i] + [0] * len(hay)
        for j in range(1, len(hay) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (needle[i - 1] != hay[j - 1]))
            if i > 1 and j > 1 and needle[i - 1] == hay[j - 2] and needle[i - 2] == hay[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def edits(k: int, swap: bool):
    """Random needles of 6-24 letters with k edits (substitutions, insertions, deletions, and
    adjacent swaps when
    `swap`), seed 1: how often `present` passes at max_diffs k when the edit distance (`osa`) is above k."""

    def run():
        rng = random.Random(1)
        letters = "abcdefghijklmnopqrstuvwxyz"
        counts = collections.Counter()
        for _ in range(4000):
            needle = "".join(rng.choice(letters) for _ in range(rng.randint(6, 24)))
            kinds = [rng.choice(["sub", "ins", "del", "swap"]) for _ in range(k)]
            if ("swap" in kinds) != swap:
                continue
            out = needle
            for kind in kinds:
                i = rng.randrange(len(out) - 1)
                out = {
                    "sub": out[:i] + rng.choice([c for c in letters if c != out[i]]) + out[i + 1 :],
                    "ins": out[:i] + rng.choice(letters) + out[i:],
                    "del": out[:i] + out[i + 1 :],
                    "swap": out[:i] + out[i + 1] + out[i] + out[i + 2 :],
                }[kind]
            hay = f"zq {out} qz"
            true = osa(needle, out)
            passed = text_claims.found(schema.Text(needle, k), views.html(f"<p>{hay}</p>"))[0]
            counts["cases"] += 1
            counts["passed above budget"] += passed and true > k
            counts["failed within budget"] += (not passed) and true <= k
        return ", ".join(f"{n} {what}" for what, n in counts.items())

    what = f"{k} random edit{'s' if k > 1 else ''}, {'with' if swap else 'no'} adjacent swap, `max_diffs` {k}"
    return run, what


def measure(label, k, swap, expect):
    run, what = edits(k, swap)
    return reading(label, what, "4,000 random needles, seed 1", expect, run)


TABLES = [
    table(
        "internals-markdown",
        md_text(
            "md-emphasis",
            "emphasis and code lose their markup",
            "**Bold** *it* ~~del~~ `code`",
            "bold it del code",
        ),
        md_text("md-list", "a list bullet is the list's, never text", "29. Item\n\n- bullet", "item bullet"),
        md_text(
            "md-image",
            "an image is not text: its description is dropped (proposition: alt_text_out)",
            "![chart of sales](x.png)",
            "",
        ),
        md_tables(
            "md-table",
            "a pipe table with a separator row is a table",
            "| A | B |\n|---|---|\n| 1 | 2 |",
            "A | B | 1 | 2",
        ),
        md_tables(
            "md-no-separator", "without the separator row it is not", "| A | B |\n| 1 | 2 |", "no table"
        ),
        md_tables(
            "md-amounts",
            "amounts beside math stay in their cells",
            "| a | b | c |\n|---|---|---|\n| $5 | x_1 | US$6 |",
            "a | b | c | $5 | x_1 | US$6",
        ),
    ),
    table(
        "internals-views",
        folds("view-tags", "tags are dropped", "<p><b>Total</b> <i>Due</i></p>", "total due"),
        folds("view-sub", "`<sub>` text joins its word", "<p>H<sub>2</sub>O</p>", "h2o"),
        folds("view-sup", "`<sup>` is set apart by a space", "<p>1,240<sup>1</sup></p>", "1,240 1"),
        folds(
            "view-sup-before",
            "so is `</sup>` before a number",
            "<p><sup>1</sup>-4.8 and x<sup>2</sup>y</p>",
            "1 -4.8 and x 2y",
        ),
        folds("view-ol", "an ordered list item gets no number", "<ol start='3'><li>Item</li></ol>", "item"),
        folds("view-input", "an input shows its value", "<p>Name: <input value='Bob'></p>", "name: bob"),
        folds(
            "view-checkbox", "a checkbox is a box glyph", "<p><input type=checkbox checked> Yes</p>", "☒ yes"
        ),
        folds(
            "view-hidden",
            "scripts, styles, comments and `<head>` are not text",
            "<head><title>T</title></head><script>x</script><!-- c --><p>Body</p>",
            "body",
        ),
        folds(
            "view-cells",
            "a table reads cell by cell, row by row",
            "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table>",
            "a b c",
        ),
        folds(
            "view-alt",
            "an image is not text: its description is dropped (proposition: alt_text_out)",
            "<p>See</p><img alt='Chart'>",
            "see",
        ),
        seen(
            "view-seen", "`repeat` reads the text without descriptions", "<p>See</p><img alt='Chart'>", "see"
        ),
    ),
    table(
        "internals-fold",
        folds("fold-math", "math is read as text", "$c_{\\text{MC}}$ and $$2 . 5 5$$", "cmc and 2.55"),
        folds(
            "fold-math-symbol",
            "a LaTeX symbol reads as its character",
            r"$\neg p$ and $a \ne b$",
            "¬p and a≠b",
        ),
        folds(
            "fold-hyphen",
            "line-end hyphens stay in the fold (the reader reads them as `Wrap` tokens)",
            "develop- ers, Anglo- Saxon",
            "develop- ers, anglo- saxon",
        ),
        folds(
            "fold-hyphen-caps",
            "so does one between two words in capitals",
            "DEVELOP- ERS, RE- M",
            "develop- ers, re- m",
        ),
        folds(
            "fold-hyphen-block",
            "a block break is a space, not a hyphen join",
            "<p>Head-</p><p>quarters</p><p>develop-<br>ers</p>",
            "head- quarters develop- ers",
        ),
        folds(
            "fold-superscript",
            "a superscript digit folds by NFKC (the quantity reader sets it apart)",
            "1,240¹",
            "1,2401",
        ),
        folds(
            "fold-fraction",
            "a vulgar fraction folds by NFKC (the quantity reader sets it apart from a leading digit)",
            "1½",
            "11/2",
        ),
        folds("fold-fraction-alone", "a vulgar fraction alone", "¾", "3/4"),
        folds(
            "fold-nfkc",
            "compatibility forms (ligatures, full width, sub- and superscripts)",
            "ﬁnal １２ m² H₂O ½ №",
            "final 12 m2 h2o 1/2 no",
        ),
        folds(
            "fold-invisible",
            "zero-width and soft hyphen characters vanish",
            "a\u200bb a\u00adb",
            "ab ab",
            show="`a` U+200B `b a` U+00AD `b`",
        ),
        folds(
            "fold-root-tick",
            "a `√` is the root sign, with an operand or without: never a tick or a box",
            "√ Done （ √ ） √2 √x √(a+b) √ 2",
            "√ done ( √ ) √2 √x √(a+b) √ 2",
        ),
        folds(
            "fold-checkbox",
            "checkboxes become ☒ or ☐ (`⊠` is no part of the fold: the reader keys it by its neighbours)",
            "[x] Yes [ ] No ☑ ok ◼ ◻",
            "☒ yes ☐ no ☒ ok ☒ ☐",
        ),
        folds(
            "fold-checkbox-forms",
            "every listed glyph, bracket and Wingdings form is a box (ticks ✓ and crosses ✗ stay "
            "apart); a variation selector is dropped",
            "Q ✕ ❌ ⬛ ● [v] [☑] ✔️ ○ ▫ [_] \uf0fe",
            "q ✗ ✗ ☒ ☒ ☒ ☒ ✓ ☐ ☐ ☐ ☒",
            show="`Q ✕ ❌ ⬛ ● [v] [☑] ✔️ ○ ▫ [_]` and U+F0FE",
        ),
        folds(
            "fold-checkbox-code",
            "a bracket glued to a word or after an operator is code; `×` and `x` stay",
            "a[x] f[X] a = [] 2 × 3",
            "a[x] f[x] a = [] 2 × 3",
        ),
        folds(
            "fold-footnote",
            "bracketed footnote marks stay in the fold (the reader reads them as `Mark` tokens)",
            "Smith[1] and [12] Jones",
            "smith[1] and [12] jones",
        ),
        folds(
            "fold-leaders",
            "runs of dots or dashes, fill underscores and mid-line asterisks stay in the fold (the chain "
            "reads a leader run as an optional cell)",
            "Name ........ 5 a --- b ___ c *** d",
            "name .... 5 a --- b ___ c *** d",
        ),
        folds(
            "fold-leaders-block",
            "a fill line of underscores stops at a block break; a `<br>` closes up a spaced run",
            "<p>a _</p><p>__</p><p>b _<br>__ c</p>",
            "a _ __ b ___ c",
        ),
        folds(
            "fold-leader-cjk",
            "ideographic full stops before a number stay in the fold, as leaders do",
            "目次。。。。5 第一章｡｡｡8",
            "目次。。。。5 第一章。。。8",
        ),
        folds(
            "fold-leader-sign",
            "a dot run before a spaced digit stays, and the sign after it is kept",
            "Revenue ....... -4.8",
            "revenue .... -4.8",
        ),
        folds("fold-blank", "two underscores are not a leader", "Name: __", "name: __"),
        folds(
            "fold-tex-quote",
            "then two single quotes of any mix are a double quote, as TeX writes one",
            "``Yes'' '’No’'",
            '"yes" "no"',
        ),
        folds("fold-cjk", "full-width compatibility punctuation becomes ASCII", "日本語．３％", "日本語.3%"),
        folds(
            "fold-cjk-ideographic",
            "the ideographic full stop and comma stay marks of their own in the global fold: they equal "
            "`.` and `,` at folded only, in the match",
            "日本語。 3。5 3、500 3、5",
            "日本語。 3。5 3、500 3、5",
        ),
        folds(
            "fold-middot-leading",
            "a raised dot that is not between two digits stays a raised dot (the quantity scan "
            "reads a leading one as a decimal)",
            "(·5) £·5 p<·05 (a)·1 A·1",
            "(·5) £·5 p<·05 (a)·1 a·1",
        ),
        folds(
            "fold-case",
            "case is fully folded (`ß` is `ss`, "
            "laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased), "
            "but no letter is changed into others",
            "STRASSE straße Α",
            "strasse strasse α",
        ),
        # Expected flip: kappa is retired from the look-alikes
        folds(
            "fold-greek",
            "every Greek letter (including kappa) and every Greek word is kept as written, "
            "a final `ς` folds to `σ` (laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased)",
            "NFκB ΝΟΡ Στρας aρi",
            "nfκb νορ στρασ aρi",
        ),
        folds("fold-tatweel", "the Arabic tatweel is removed", "كـتـاب", "كتاب"),
        folds(
            "fold-kept",
            "kept apart: diacritics, punctuation, currency, `**`",
            "naïve Mr. $5.00 **x**",
            "naïve mr. $5.00 **x**",
        ),
    ),
    table(
        "internals-dollars",
        folds("dollar-pairs", "neighboring dollars pair", "$a$ and $b$", "a and b"),
        folds("dollar-price", "a price is a stray dollar", "costs $5 and $x^2$", "costs $5 and x2"),
        folds(
            "dollar-two-prices", "two prices are not a span", "$92,000; Net +$60,000", "$92,000; net +$60,000"
        ),
        folds(
            "dollar-tie",
            "on a tie the earlier dollar is the stray",
            "Cost $ and $ x $ now",
            "cost $ and x now",
        ),
        folds("dollar-block", "a single-dollar span stops at a block", "<p>$a</p><p>b$</p>", "$a b$"),
        folds("dollar-br", "a `<br>` does not stop it", "<p>$x<br>_1$</p>", "x1"),
        folds("dollar-hug", "plain symbols hugging their dollars are math", "$p < 0.05$", "p<0.05"),
        folds("dollar-pad-alone", "but not on its own", "$ ab $", "$ ab $"),
        folds(
            "dollar-prose",
            "three bare words are prose, not math",
            "$the quick brown fox$",
            "$the quick brown fox$",
        ),
        folds("dollar-entity", "a dollar written as an entity is a dollar", "&#36;x^2&#36;", "x2"),
        folds("dollar-escaped", "an escaped dollar is not a delimiter", "x \\$5 and \\$6", "x $5 and $6"),
        folds("dollar-paren", "a `\\(..\\)` is not inside a dollar span", "$5.00 \\(a_2\\) $", "$5.00 a2 $"),
    ),
    table(
        "internals-hyphen",
        text(
            "hyph-present",
            "I",
            "`present`: kept or dropped hyphen, either reading",
            "self-aware",
            "self- aware",
        ),
        order(
            "hyph-order",
            "I",
            "`order`: the same fallback, for the pair",
            "self-aware",
            "ZZZ",
            "<p>self- aware</p><p>ZZZ</p>",
        ),
        repeat(
            "hyph-repeat", "I", "`repeat`: the same fallback, for the count", "self-aware", 1, "self- aware"
        ),
        cell(
            "hyph-cell",
            "I",
            "`table_cell`: the same fallback, for each cell",
            "self-aware",
            "<table><tr><td>self- aware</td></tr></table>",
        ),
        order(
            "hyph-gold",
            "I",
            "a gold that holds the break passes on the word whole",
            "self- aware",
            "ZZZ",
            "<p>self-aware</p><p>ZZZ</p>",
        ),
        repeat(
            "hyph-repeat-both",
            "I",
            "`repeat`: a copy whole and a copy broken are two copies",
            "self-aware",
            2,
            "<p>self-aware</p><p>self- aware</p>",
        ),
        repeat(
            "hyph-repeat-once",
            "P",
            "`repeat`: each copy counts once, read with or without its hyphen",
            "self-aware",
            2,
            "self- aware",
        ),
        cell(
            "hyph-cell-whole",
            "P",
            "`table_cell`: the fallback matches the whole cell, exactly",
            "self-aware",
            "<table><tr><td>self- awre</td></tr></table>",
        ),
        text("hyph-unspaced", "P", "an unspaced hyphen is never optional", "develop-ers", "developers"),
    ),
    table(
        "internals-edits",
        measure("edits-1", 1, False, "3050 cases, 0 passed above budget, 0 failed within budget"),
        measure("edits-1-swap", 1, True, "1021 cases, 0 passed above budget, 0 failed within budget"),
        measure("edits-2", 2, False, "2229 cases, 0 passed above budget, 0 failed within budget"),
        measure("edits-2-swap", 2, True, "1782 cases, 0 passed above budget, 0 failed within budget"),
    ),
    table(
        "internals-loader",
        loads(
            "load-md-max",
            "`max_diffs` must be below the folded length",
            "present",
            {"content": {"text": "ab", "max_diffs": 2}},
            "refused",
        ),
        loads(
            "load-md-ok",
            "one edit on two characters",
            "present",
            {"content": {"text": "ab", "max_diffs": 1}},
            "loads",
        ),
        loads(
            "load-repeat-md",
            "`repeat` takes no edit budget: counting above a zero budget is undefined (proposition: "
            "Family 2 count)",
            "repeat",
            {"content": {"text": "ab", "max_diffs": 1}, "count": {"value": 1}},
            "refused",
        ),
        loads(
            "load-repeat-md0",
            "`repeat` counts the copies at no edit (proposition: Repeat verdict rule agrees with present)",
            "repeat",
            {"content": {"text": "ab", "max_diffs": 0}, "count": {"value": 1}},
            "loads",
        ),
        loads(
            "load-shared-md",
            "an `order` test's args keep their own `max_diffs` (proposition: schema per-claim budgets)",
            "order",
            {"before": {"text": "abc", "max_diffs": 1}, "after": {"text": "abc", "max_diffs": 0}},
            "loads",
        ),
        loads(
            "load-empty",
            "a gold that folds to nothing",
            "present",
            {"content": {"text": "\u200b", "max_diffs": 0}},
            "refused",
            show="present: content U+200B (md 0)",
        ),
        loads(
            "load-latex-empty",
            "a latex gold that renders nothing",
            "present",
            {"content": {"latex": "\\quad"}},
            "refused",
        ),
    ),
]
