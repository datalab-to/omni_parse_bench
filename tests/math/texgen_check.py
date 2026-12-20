"""Score pairs from the generator against the oracle (see texgen.py). Run as a script for a table."""

import html
import itertools
import os
import random
import re
import sys
from collections import defaultdict

import texgen

from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import tests as gold_mod


def make_test(tex: str):
    raw = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"latex": tex}},
        "settings": {},
    }
    return gold_mod.parse("p", {"tests": [raw]})[0]


_tests = {}


def passes(claim: str, page: str) -> bool:
    if claim not in _tests:
        try:
            _tests[claim] = make_test(claim)
        except ValueError:  # the gold refuses a claim that renders to nothing
            _tests[claim] = None
    t = _tests[claim]
    if t is None:
        return None
    d = "$$" if texgen.needs_display(page) else "$"
    [v] = scorer.score({"html": f"<p>{d}{html.escape(page, quote=False)}{d}</p>"}, [t])
    return v.result == "pass"


def tokens(s: str) -> list[str]:
    return re.findall(r"\\[A-Za-z]+|\\.|.", s)


def edit1_pairs(exprs):
    """Pairs of expressions that differ by one token insertion, deletion or substitution."""
    toks = {e: tuple(tokens(e)) for e in exprs}
    idx = defaultdict(set)
    for e, t in toks.items():
        for i in range(len(t)):
            idx[t[:i] + ("*",) + t[i + 1 :]].add(e)  # substitution wildcard
            idx[("-",) + t[:i] + t[i + 1 :]].add(e)  # deletion key
        idx[("-",) + t].add(e)
    out = set()
    for key, group in idx.items():
        if key[0] == "-":
            continue
        for a, b in itertools.combinations(sorted(group), 2):
            out.add((a, b))
    for e, t in toks.items():
        for i in range(len(t)):
            for b in exprs_by_toks.get(t[:i] + t[i + 1 :], ()):
                if b != e:
                    out.add(tuple(sorted((e, b))))
    return out


exprs_by_toks = {}


_SP = r"(?:\\(?:[,!;:]|quad)|~)"
_DEGENERATE = re.compile(r"(?:^|[{])\s*[_^]|" + _SP + r"+\s*[_^]|\{" + _SP + r"*\}|[_^]" + _SP)


def degenerate(e: str) -> bool:
    """A spacing-only script base, or a spacing-only or empty group or argument: nothing is drawn there."""
    return bool(_DEGENERATE.search(e))


def passes_text(claim_text: str, page_tex: str) -> bool | None:
    """A text claim (the Unicode writing) against a page that writes the TeX in maths."""
    key = ("text", claim_text)
    if key not in _tests:
        raw = {
            "id": "t",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": claim_text, "max_diffs": 0, "exact_case": True}},
            "settings": {},
        }
        try:
            _tests[key] = gold_mod.parse("p", {"tests": [raw]})[0]
        except ValueError:
            _tests[key] = None
    t = _tests[key]
    if t is None:
        return None
    [v] = scorer.score({"html": f"<p>${html.escape(page_tex, quote=False)}$</p>"}, [t])
    return v.result == "pass"


def passes_page_text(claim_tex: str, page_text: str) -> bool | None:
    """A TeX claim against a page that writes the Unicode string as plain text."""
    if claim_tex not in _tests:
        try:
            _tests[claim_tex] = make_test(claim_tex)
        except ValueError:
            _tests[claim_tex] = None
    t = _tests[claim_tex]
    if t is None:
        return None
    [v] = scorer.score({"html": f"<p>{html.escape(page_text, quote=False)}</p>"}, [t])
    return v.result == "pass"


def run_unicode(bound: int, negatives: int = 20000, seed: int = 0, lin: bool = False):
    """TeX vs its Unicode writing, both directions. Returns (writings, no_writing_shapes, pairs, fails)."""
    if lin:  # the fraction family: prose claim a/b, (ab)/c, ... against a maths span \\frac{a}{b}, ...
        exprs = [e for e in texgen.expressions_ext(bound) if ("frac" in e or "/" in e) and "begin" not in e]
    else:
        exprs = [e for e in texgen.expressions(bound) if not degenerate(e)]
    trees = {e: texgen.canonical(m) for e, m in zip(exprs, texgen.render_all(exprs), strict=False)}
    exprs = [e for e in exprs if trees[e] is not None]
    ids = {}
    cl = {e: ids.setdefault(trees[e], len(ids)) for e in exprs}
    uni = {}
    none_shapes = defaultdict(int)
    for e in exprs:
        u = texgen.unicode_writing(trees[e])
        if u is not None:
            uni[cl[e]] = u
        else:
            none_shapes[_why_none(trees[e])] += 1
    rnd = random.Random(seed)
    pairs = []
    for e in exprs:
        if cl[e] in uni:
            pairs.append((e, uni[cl[e]], True))
    for _ in range(negatives):
        e = rnd.choice(exprs)
        c = rnd.choice(list(uni))
        if (
            cl[e] != c
            and not texgen.is_piece(trees[e], trees_by_class(trees, cl)[c])
            and not texgen.is_piece(trees_by_class(trees, cl)[c], trees[e])
        ):
            pairs.append((e, uni[c], False))
    fails, n, skipped = [], 0, 0
    for e, u, same in pairs:
        for direction, v in (
            ("tex-claim/unicode-page", passes_page_text(e, u)),
            ("unicode-claim/tex-page", passes_text(u, e)),
        ):
            if v is None:
                skipped += 1
                continue
            n += 1
            if v != same:
                if same and not v and texgen.bounds_a_display_piece(e, u):
                    continue  # \\quad and \\qquad bound a display piece: the scorer may differ
                fails.append((e, u, same, v, direction))
    print("claims refused by the gold:", skipped)
    return len(uni), dict(none_shapes), n, fails


_tbc = {}


def trees_by_class(trees, cl):
    if not _tbc:
        for e, c in cl.items():
            _tbc.setdefault(c, trees[e])
    return _tbc


def _why_none(t):
    flat = repr(t)
    for tag, why in (
        ("mfrac", "stacked fraction"),
        ("msqrt", "root over more than one atom or a group"),
        ("msub", "script not writable as a glyph"),
        ("msup", "script not writable as a glyph"),
    ):
        if tag in flat:
            return why
    return "other"


def run(
    bound: int, cross_sample: int = 20000, seed: int = 0, core: bool = True, cap: int = 0, ext: bool = False
):
    exprs = texgen.expressions_ext(bound) if ext else texgen.expressions(bound)
    if core and not ext:
        exprs = [e for e in exprs if not degenerate(e)]
    trees = {e: texgen.canonical(m) for e, m in zip(exprs, texgen.render_all(exprs), strict=False)}
    ids = {}
    cl = {e: -1 if t is None else ids.setdefault(t, len(ids)) for e, t in trees.items()}
    exprs = [e for e in exprs if cl[e] >= 0]
    for e in exprs:
        exprs_by_toks.setdefault(tuple(tokens(e)), []).append(e)
    byc = defaultdict(list)
    for e in exprs:
        byc[cl[e]].append(e)
    pairs = []
    rnd0 = random.Random(seed + 1)
    for _c, g in byc.items():
        if (
            cap and len(g) * (len(g) - 1) > cap
        ):  # a large class: its first member against all, plus random pairs
            pairs += [(g[0], b, "same") for b in g[1:]] + [(b, g[0], "same") for b in g[1:]]
            pairs += [tuple(rnd0.sample(g, 2)) + ("same",) for _ in range(cap)]
        else:
            pairs += [(a, b, "same") for a, b in itertools.permutations(g, 2)]
    rnd = random.Random(seed)
    for _ in range(cross_sample):
        a, b = rnd.sample(exprs, 2)
        pairs.append((a, b, "cross" if cl[a] != cl[b] else "same"))
    for a, b in edit1_pairs(exprs):
        pairs.append((a, b, "edit1"))
        pairs.append((b, a, "edit1"))
    seen, fails = set(), []
    n = skipped = pieces = 0
    for a, b, src in pairs:
        if (a, b) in seen:
            continue
        seen.add((a, b))
        n += 1
        same = cl[a] == cl[b]
        if not same and texgen.is_piece(trees[a], trees[b]):
            pieces += 1  # the claim is a contiguous piece of the page: a match is allowed
            continue
        v = passes(a, b)
        if v is None:
            skipped += 1
            continue
        if same and not v and texgen.bounds_a_display_piece(a, b):
            continue  # \\quad and \\qquad bound a display piece: the scorer may differ
        if v != same and (texgen.spacing_ends_script_base(a) or texgen.spacing_ends_script_base(b)):
            continue  # cause B ruled a match: spacing draws nothing
        if v != same:
            fails.append((a, b, same, v, src))
    print("different-render pairs where the claim is a piece of the page (not judged):", pieces)
    print("claims refused by the gold (render nothing): pairs skipped", skipped)
    return len(exprs), n, fails


# ---------------------------------------------------------------- source blanks and operator spacing


def blank_variants(e: str) -> list[str]:
    """e with source blanks between its tokens: every boundary blank, and one blank at a few boundaries."""
    t = tokens(e)
    out = [" ".join(t)]
    for i in range(1, len(t)):
        out.append("".join(t[:i]) + " " + "".join(t[i:]))
    return [v for v in dict.fromkeys(out) if v != e]


def run_blank(bound: int):
    """A blank in the TeX source never renders: e, e with blanks, and the pages of each, both directions."""
    exprs = [e for e in texgen.expressions(bound) if not degenerate(e)]
    pairs = [(e, v) for e in exprs for v in blank_variants(e)]
    allx = list(dict.fromkeys([x for p in pairs for x in p]))
    trees = {e: texgen.canonical(m) for e, m in zip(allx, texgen.render_all(allx), strict=False)}
    fails, n, oracle_differs, skipped = [], 0, 0, 0
    for a, b in pairs:
        if trees[a] is None or trees[b] is None:
            continue
        same = trees[a] == trees[b]
        oracle_differs += not same
        for x, y in ((a, b), (b, a)):
            v = passes(x, y)
            if v is None:
                skipped += 1
                continue
            n += 1
            if v != same:
                fails.append((x, y, same, v))
    return len(exprs), len(pairs), oracle_differs, n, fails


OPS = [
    ("=", "="),
    ("+", "+"),
    ("-", "\u2212"),
    ("<", "<"),
    (">", ">"),
    (r"\le", "\u2264"),
    (r"\ge", "\u2265"),
    (r"\pm", "\u00b1"),
    (r"\times", "\u00d7"),
    (r"\cdot", "\u22c5"),
    (r"\to", "\u2192"),
    (r"\neq", "\u2260"),
]
UATOM = {"x": "x", "y": "y", "2": "2", "i": "i", r"\alpha": "\u03b1"}


def run_operators():
    """a op b in maths against the prose a op b with no, one or two blanks (or no-break ones): equal, both
    directions, TeX claim vs prose page and prose claim vs TeX page; and a changed atom is different."""
    _cases, fails, n, classes = [], [], 0, set()
    for (top, uop), a, b in itertools.product(OPS, UATOM, UATOM):
        tex_forms = [texgen._join([a, top, b]), f"{a} {top} {b}", f"{a}{top} {b}"]
        ua, ub = UATOM[a], UATOM[b]
        prose = [f"{ua}{uop}{ub}", f"{ua} {uop} {ub}", f"{ua}  {uop}  {ub}", f"{ua}\u00a0{uop}\u00a0{ub}"]
        classes.add((top, a, b))
        for t in tex_forms:
            for p in prose:
                for label, v in (
                    ("tex-claim/prose-page", passes_page_text(t, p)),
                    ("prose-claim/tex-page", passes_text(p, t)),
                ):
                    if v is None:
                        continue
                    n += 1
                    if not v:
                        fails.append((t, p, label))
        # a changed right atom is a different expression
        other = next(c for c in UATOM if c != b)
        for t in tex_forms[:1]:
            v = passes_page_text(t, f"{ua} {uop} {UATOM[other]}")
            n += 1
            if v:
                fails.append((t, f"{ua} {uop} {UATOM[other]}", "changed-atom matches"))
    return len(classes), n, fails


if __name__ == "__main__" and sys.argv[1] == "blank":
    ne, npairs, od, n, fails = run_blank(int(sys.argv[2]))
    print(
        f"expressions {ne}, blank variants {npairs}, "
        f"oracle says variant renders differently {od}, verdicts {n}, failures {len(fails)}"
    )
    import json

    json.dump(fails, open(sys.argv[3], "w"))
elif __name__ == "__main__" and sys.argv[1] == "ops":
    nc, n, fails = run_operators()
    print(f"operator classes {nc}, verdicts {n}, failures {len(fails)}")
    import json

    json.dump(fails, open(sys.argv[2], "w"), ensure_ascii=False)
elif __name__ == "__main__" and sys.argv[1] == "ext":
    ne, n, fails = run(int(sys.argv[2]), 20000, ext=True, cap=int(os.environ.get("TEXGEN_CAP", "40")))
    print(f"expressions {ne}, ordered pairs scored {n}, failures {len(fails)}")
    import json

    json.dump(fails, open(sys.argv[3], "w"))
elif __name__ == "__main__" and sys.argv[1] == "unicode":
    nw, shapes, n, fails = run_unicode(int(sys.argv[2]), lin=len(sys.argv) > 4)
    print(
        f"classes with a Unicode writing {nw}; no faithful writing: {shapes}; "
        f"verdicts {n}; failures {len(fails)}"
    )
    import json

    json.dump(fails, open(sys.argv[3], "w"), ensure_ascii=False)
    import re as _re

    def _shape(f):
        return (
            f[4],
            f[2],
            _re.sub(r"\\alpha|[xyi]", "a", _re.sub(r"\\quad|\\[,!;:]|~", "s", f[0])).replace("2", "d"),
        )

    _sh = defaultdict(list)
    for f in fails:
        _sh[_shape(f)].append(f)
    for k, g in sorted(_sh.items(), key=lambda kv: -len(kv[1]))[:600]:
        print("USHAPE", len(g), k, g[0][:2])
    _by = defaultdict(list)
    for f in fails:
        _by[(f[4], f[2])].append(f)
    for (d, same), g in sorted(_by.items(), key=lambda kv: -len(kv[1])):
        print("UFAIL", len(g), d, "oracle_same" if same else "oracle_differs")
        for f in sorted(g, key=lambda f: len(f[0]) + len(f[1]))[:12]:
            print("UROW", f)
elif __name__ == "__main__":
    ne, n, fails = run(
        int(sys.argv[1]),
        int(sys.argv[2]) if len(sys.argv) > 2 else 20000,
        core=len(sys.argv) < 5,
        cap=int(os.environ.get("TEXGEN_CAP", "0")),
    )
    print(f"expressions {ne}, ordered pairs scored {n}, failures {len(fails)}")
    import json

    json.dump(fails, open(sys.argv[3] if len(sys.argv) > 3 else "/tmp/fails.json", "w"))
