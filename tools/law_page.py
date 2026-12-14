#!/usr/bin/env python3
"""Generate the one-page, hierarchical HTML view of the OPB reading/scoring law, from source, at a given tip.

    uv run python tools/law_page.py --out law.html          # run from the repo root (the tip checked out)

Everything on the page is read from the checkout: principles from docs/scoring/principles.md, fold ops and
reader
rules from reading.fold.FOLD and reader.RULES (their one-line law is the function docstring, their class is
tests/package/test_principles.py FOLD_CLASS / RULE_CLASS), relations from tests/metamorphic/CERTIFICATE.md,
ledger
findings from tests/regressions/found_defects.yaml, constants from a scan of the home modules, open items from
the register (MISSING/PENDING), the ledger (pending, kind: open) and DEBT in tests/support/principles_lint.py.
The canonical example pairs below are RUN against the tip's reader, so a stale example shows as a mismatch.
Only two things are authored here: EXAMPLES (one gold/page pair per op or rule) and PRINCIPLE_OF (which
principles
an op or rule implements). Both are data; a mismatch or a missing entry is printed as a warning, not hidden.
"""

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tests"))

# ----------------------------------------------------------------------------------------------- authored
# data
# op or rule -> (gold, page, expected verdict of `present`-style matching at Text, budget 0): one canonical
# pair each.
EXAMPLES: dict[str, tuple[str, str, bool]] = {
    "nfc": ("é", "e\u0301", True),
    "primes": ("a′b", "a'b", True),
    "nfkc": ("™", "TM", True),
    "greek": ("NFkB", "NFκB", True),
    "chillu": ("ൻ", "ന്\u200d", True),
    "arabic_joining": ("كتاب", "کتاب", True),
    "invisible": ("ab", "a\u200bb", True),
    "bullets": ("item", "• item", True),
    "leaders": ("Name 5", "Name ....5", True),
    "typography": ("a-b", "a–b", True),
    "middot": ("3.5", "3·5", True),
    "aliases": ("ﬁ", "fi", True),
    "ellipsis_cjk": ("a...b", "a…b", True),
    "whitespace": ("a b", "a \n\t b", True),
    "sup_exponent": ("10²", "10<sup>2</sup>", True),
    "caret_exponent": ("10^2", "10²", True),
    "quantity_spec": ("1,000", "1000", False),
    "wrap_flat": ("exam-ple", "exam-<br>ple", True),
    "comb_runs": ("ABC", "A B C", True),
    "mark_space": ("word", "word<sup>1</sup>", True),
    "visibility": ("shown", 'shown<span style="display:none">x</span>', True),
    "alt_text_out": ("cat", '<img alt="cat">', False),
    "bullet_free": ("item", "• item", True),
    "dash_signs": ("a-b", "a—b", True),
    "text_fold": ("Cafe\u0301", "Café", True),
    "leading_dot": (".5", "0.5", False),
    "math_spans": ("x", "$x$", True),
    "qty_spaced_suffix": ("5 kg", "5kg", True),
    "unit_exponent_dash": ("kg-1", "kg<sup>-1</sup>", True),
    "qty_suffix_across_sup": ("5 m2", "5 m<sup>2</sup>", True),
    "unit_after_number": ("5 kg", "5 kg", True),
    "stray_lt": ("a < b", "a &lt; b", True),
    "fullwidth_marks": ("A1", "Ａ１", True),
    "math_across_markup": ("a=b", "$a=<b>b</b>$", True),
    "separator_dash": ("a b", "a - b", False),
    "space_charged": ("12 500", "12500", False),
    "window_edges": ("cat", "concat", False),
    "wingdings": ("☐ yes", "\uf0a8 yes", True),
    "boxes": ("☐ yes", "[ ] yes", True),
    "nfkc_again": ("㎏ due", "kg due", True),
    "tokens": ("don't stop", "don't  stop", True),
    "row_windows": ("a b", "<table><tr><td>a</td></tr><tr><td>b</td></tr></table>", False),
    "cell_windows": ("a b", "a <table><tr><td>b</td></tr></table>", False),
}
# op or rule -> principles it implements (the register has no such table; one row per line, a missing row
# warns)
PRINCIPLE_OF: dict[str, list[str]] = {
    "caret_exponent": ["P16"],
    "sup_exponent": ["P16"],
    "quantity_spec": ["P11", "P16"],
    "comb_runs": ["P23"],
    "mark_space": ["P23"],
    "wrap_flat": ["P16"],
    "math_spans": ["P9"],
    "math_across_markup": ["P9"],
    "math_fold": ["P9"],
    "slash_bounds": ["P9"],
    "visibility": ["P16"],
    "alt_text_out": ["P1"],
    "bullet_free": ["P16"],
    "invisible": ["P16"],
    "leaders": ["P16"],
    "whitespace": ["P16"],
    "boxes": ["P16"],
    "bullets": ["P16"],
    "leading_dot": ["P22"],
    "qty_spaced_suffix": ["P22"],
    "qty_suffix_across_sup": ["P22"],
    "space_charged": ["P22"],
    "unit_exponent_dash": ["P16"],
    "unit_after_number": ["P16"],
    "text_fold": ["P16"],
    "fullwidth_marks": ["P16"],
    "separator_dash": ["P16"],
    "dash_signs": ["P16"],
}
TOKENISH = {"cell_windows": "P1", "row_windows": "P1", "tokens": "P1", "window_edges": "P1", "stray_lt": "P1"}


# Audit findings: (title, severity, reading-of-the-contradiction, repro (gold, page), verdict that the
# decision REQUIRES).
# The repro is run live: while the reader still gives the contradicting verdict the finding is pending,
# otherwise implemented.
AUDIT: list[tuple[str, str, str, tuple[str, str], bool]] = [
    (
        "Struck run of three words is optional (either reading, no constant)",
        "high",
        "relations M265, M313, M349 still pin the two-word, 20-character cliff",
        ("a b", "a <s>x y z</s> b"),
        True,
    ),
    (
        "A raised run of any length is optional",
        "high",
        "M312 and M322 pin 3 characters / one word of 12",
        ("Smith and", "Smith<sup>abcd</sup> and"),
        True,
    ),
    (
        "A Persian ZWNJ that separates morphemes is text",
        "high",
        "M127, M430, M330 drop joiners everywhere",
        ("می\u200cروم", "میروم"),
        False,
    ),
    (
        "12。34 is the decimal 12.34 (R3, between digits)",
        "high",
        "reader.md says yes, a test outside the certificate says no",
        ("12.34", "12。34"),
        True,
    ),
    ("、 between words is not a comma (R3)", "high", "folds between words today", ("a,b", "a、b"), False),
    ("Gershayim is not a straight quote (R4)", "med", "still folds", ('"', "״"), False),
    (
        "Three ideographic full stops are text, not a space (leader decision)",
        "med",
        "M2g tests the legacy fold, whose promise says one space",
        ("Name 5", "Name。。。5"),
        False,
    ),
]
ALIASES = {
    "leaders": ["leader"],
    "invisible": ["zero-width", "joiner"],
    "greek": ["kappa", "κ"],
    "primes": ["prime"],
    "typography": ["dash", "quote"],
    "bullets": ["bullet"],
    "whitespace": ["white space"],
    "chillu": ["chillu"],
    "arabic_joining": ["yeh"],
    "sup_exponent": ["<sup>"],
    "caret_exponent": ["caret"],
    "comb_runs": ["comb"],
    "mark_space": ["footnote"],
    "wrap_flat": ["line-end", "wrap"],
}


# Today's decisions (12-12): (name, regex that must appear in the register, the fold docs or the ledger). A
# decision no text mentions fails the build.
DECISIONS = [
    ("R2 dash family stays folded", r"dash"),
    ("R3 ideographic stop and comma fold only between digits", r"ideographic|。"),
    (
        "R4 gershayim cut and wave dash kept; the asterisk operator and "
        "* are one glyph (12-12, after the R4 data)",
        r"gershayim",
    ),
    ("R5 caret = sup = superscript", r"caret"),
    ("joiners dropped only where inert", r"ZWNJ|joiner"),
    ("Turkish İ pairs only with i̇, ı only with I", r"İ|Turkish|dotless"),
    ("Mongolian free variation selectors kept", r"Mongolian|variation selector"),
    ("math gets no edit budget", r"no edit budget|math.{0,40}budget|budget.{0,40}math"),
    ("leaders: four or more dots layout, three dots text", r"four or more dots|4\+ dots|4\+"),
    ("①≠1", r"①|circled"),
    ("κ→k only inside a mostly Latin word", r"κ|kappa"),
    ("all-caps words are case-exact only when the test sets exact_case (12-12)", r"all-caps|exact_case"),
    ("locator trailing leaders are layout at any length (12-12)", r"trailing leader|locator.{0,60}leader"),
]
# Per principle: a pattern for relations that would make a MISSING/PENDING claim stale (a relation the
# register does not list).
CONCEPT = {
    "P10": r"either reading|struck.{0,40}(optional|either)",
    "P12": r"all.caps|exact_case",
    "P15": r"short claim|min\(stored|budget rule",
    "P16": r"caret|circled|①|κ|kappa",
    "P22": r"circled|①|kappa|κ|½",
    "P23": r"comb|footnote mark.{0,40}(either|optional)",
}


def sh(*a: str) -> str:
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT).stdout.strip()


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def ledger_verdict(e: dict) -> bool | None:
    """The verdict of one ledger entry on the tip (None when the entry needs a size or a cost run: not
    evaluated here)."""
    if e.get("kind") == "open" or "cost" in e or "{N}" in str(e) or "{repN" in str(e) or "{closeN" in str(e):
        return None
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import runners, tests as _tests

    def expand(x):
        if isinstance(x, dict):
            return {k: expand(v) for k, v in x.items()}
        if isinstance(x, list):
            return [expand(v) for v in x]
        if not isinstance(x, str):
            return x
        x = x.replace("{pad}", "x" * 2200)
        x = re.sub(r"\{rep(\d+):(.*?)\}", lambda m: m[2] * int(m[1]), x, flags=re.S)
        x = re.sub(r"\{close:(\d+)\}", lambda m: "}" * int(m[1]), x)
        return re.sub(
            r"\{nest:(\d+)\}",
            lambda m: "<table><tr><td>" * int(m[1]) + "x" + "</table></td></tr>" * int(m[1]),
            x,
        )

    try:
        t = _tests.parse(
            "p",
            {
                "tests": [
                    {
                        "id": "a",
                        "test_type": e["test_type"],
                        "output_type": "html",
                        "derivation": "authored",
                        "tags": [],
                        "args": expand(e["args"]),
                        "settings": e.get("settings") or {},
                    }
                ]
            },
        )[0]
        return bool(runners.run(t.test_type, t.params, views.html(expand(e["output"])))[0])
    except Exception:
        return None


def md_inline(s: str) -> str:
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)


# ------------------------------------------------------------------------------------------------- sources
def principles() -> list[dict]:
    txt = (ROOT / "docs/scoring/principles.md").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"### (P\d+)\. (.*?)\n(.*?)(?=\n### |\n## )", txt, re.S):
        body = m.group(3)
        f: dict[str, str] = {}
        for k in ("Statement", "Scope", "Why", "Source", "Enforcement"):
            mm = re.search(rf"- \*\*{k}\.\*\*(.*?)(?=\n- \*\*|\Z)", body, re.S)
            f[k] = re.sub(r"\s+", " ", mm.group(1)).strip() if mm else ""
        enf = f["Enforcement"]
        status = "pending" if ("MISSING" in enf or "PENDING" in enf) else "implemented"
        out.append(
            dict(
                n=m.group(1),
                title=m.group(2),
                f=f,
                status=status,
                ms=sorted(set(re.findall(r"\bM\d+[a-z]?\b", enf))),
            )
        )
    return out


def certificate() -> dict[str, dict]:
    rows = {}
    for line in (ROOT / "tests/metamorphic/CERTIFICATE.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (M\d+\w*) \| (.*?) \| (HOLDS|DEVIATES[^|]*?|XFAIL[^|]*?) \| (.*)$", line)
        if not m:
            continue
        label, promise, status, rest = m.groups()
        rest = rest.rstrip().rstrip("|").rstrip()
        k = rest.rfind(" | ")
        ev = rest[:k] if k >= 0 else rest
        mode = (
            "dataset"
            if re.search(r"all [\d,]{5,}|every (real|released|loaded)|OPB_DATASET", ev, re.I)
            else ("sampled" if re.search(r"at most \d+ examples", ev) else "fixed")
        )
        both = bool(
            re.search(
                r"both directions|in both|and the reverse|either side|each way|both orders|symmetr",
                promise + ev,
                re.I,
            )
        )
        rows[label] = dict(
            tests=" ".join(re.findall(r"`(test_\w+)`", rest)),
            promise=promise,
            status=status,
            ev=ev,
            mode=mode,
            direction="both" if both else "one",
            txt=promise + " " + ev + " " + " ".join(re.findall(r"`(test_\w+)`", rest)),
        )
    return rows


def ledger() -> list[dict]:
    import yaml

    d = yaml.safe_load((ROOT / "tests/regressions/found_defects.yaml").read_text(encoding="utf-8"))
    return d["entries"]


def fold_and_rules(principles_source: str | None = None):
    from omni_parse_bench.reading import fold, reader
    import ast

    tree = ast.parse(
        principles_source
        if principles_source is not None
        else (ROOT / "tests/package/test_principles.py").read_text(encoding="utf-8")
    )
    consts = {
        n.targets[0].id: n.value
        for n in tree.body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    cls = {
        k: ast.literal_eval(consts[k]) if not isinstance(consts[k], ast.Dict) else None
        for k in ("SAME", "LAYOUT", "TOKEN")
        if k in consts
    }

    def table(name):
        return {
            ast.literal_eval(k): cls[v.id]
            for k, v in zip(consts[name].keys, consts[name].values, strict=True)
        }

    class tp:  # the two class tables, read from the test file without importing pytest
        FOLD_CLASS, RULE_CLASS = table("FOLD_CLASS"), table("RULE_CLASS")

    ops = [
        dict(
            name=o.name,
            step=o.step,
            doc=(o.fn.__doc__ or "").strip().split("\n")[0],
            what=o.case,
            cls=tp.FOLD_CLASS.get(o.name, "?"),
        )
        for o in fold.FOLD
    ]
    rules = [dict(name=r, cls=tp.RULE_CLASS.get(r, "?")) for r in reader.RULES]
    return ops, rules


def run_example(gold: str, page: str) -> bool:
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests.text_claims import Text, found

    body = page if page.lstrip().startswith("<") else f"<p>{page}</p>"
    return bool(found(Text(gold, 0), views.html(body))[0])


def constants() -> list[dict]:
    out = []
    for f in sorted((ROOT / "omni_parse_bench").glob("**/*.py")):
        rel = str(f.relative_to(ROOT))
        if not re.search(r"/(reading|chain|math)/", rel):
            continue
        lines = f.read_text(encoding="utf-8").splitlines()
        for i, text in enumerate(lines):
            m = re.match(
                r"^_?([A-Z][A-Z0-9_]{3,}) *(?::[^=]+)?= *(\d[\d_]*(?: *[<*] *\d+)?|0\.\d+)\s*(#\s*(.*))?$",
                text,
            )
            if not m:
                continue
            why = (m.group(4) or "").strip()
            if not why and i and lines[i - 1].lstrip().startswith("#"):
                why = lines[i - 1].lstrip("# ").strip()
            out.append(dict(name=m.group(1), value=m.group(2), why=why, where=rel))
    return out


def debt() -> list[tuple[str, int]]:
    src = (ROOT / "tests/support/principles_lint.py").read_text(encoding="utf-8")
    if "DEBT:" not in src:
        return []
    i = src.index("DEBT:")
    blk = src[i : src.index("\n}", i)]
    return [
        (f"{m.group(1)}: {m.group(2)}", int(m.group(3)))
        for m in re.finditer(r"\('([\w-]+)', '([^']*)', '[^']*'\): (\d+)", blk)
    ]


def test_types() -> list[dict]:
    txt = (ROOT / "docs/scoring/schema.md").read_text(encoding="utf-8")
    t = txt.split("<!-- schema -->", 1)[1]
    rows = []
    for line in t.splitlines():
        if line.startswith("| ") and not line.startswith("| row") and not line.startswith("|---"):
            c = [x.strip() for x in line.strip("|").split("|")]
            if len(c) >= 8:
                rows.append(dict(row=c[0], reads=c[1], point=c[3], quant=c[5], gate=c[7]))
    return rows


# ------------------------------------------------------------------------------------------------- render
def chip(kind: str, text: str | None = None) -> str:
    return f'<span class="chip {kind}">{esc(text or kind)}</span>'


def number_classes() -> list[tuple[str, str, str]]:
    """The rows of "The number classes" in docs/scoring/present-number.md: (rule, law, example)."""
    text = (ROOT / "docs/scoring/present-number.md").read_text(encoding="utf-8")
    return [
        (m[1], m[2], m[3].strip("`"))
        for m in re.finditer(r"^\| `(num-[a-z-]+)` \| (.*) \| (`.*`) \|$", text, re.M)
    ]


def problems(principles_source: str | None = None) -> list[str]:
    """What stops the page from being true at this tip: an op or rule with no class, with no example, or an
    example the reader no
    longer holds. The test `tests/package/test_law_page.py` runs this at the tip (it must be empty) and on
    a doctored class table."""
    ops, rules = fold_and_rules(principles_source)
    out = []
    for o in ops + rules:
        if o["cls"] == "?":
            out.append(f"no class for {o['name']}")
        if o["name"] not in EXAMPLES:
            out.append(f"no example for {o['name']}")
    for name, (g, p, want) in EXAMPLES.items():
        if name in {o["name"] for o in ops + rules} and run_example(g, p) != want:
            out.append(f"stale example for {name}")
    if not number_classes():
        out.append("no number classes in docs/scoring/present-number.md")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="law.html")
    ap.add_argument(
        "--lenient",
        action="store_true",
        help="write the page and exit 0 even when the completeness check fails",
    )
    a = ap.parse_args()
    tip = sh("git", "rev-parse", "--short", "HEAD") or "unknown"
    P, cert, led = principles(), certificate(), ledger()
    ops, rules = fold_and_rules()
    warn: list[str] = []
    for o in ops + rules:
        if o["name"] not in EXAMPLES:
            warn.append(f"no example for {o['name']}")
        if o["cls"] == "?":
            warn.append(f"no class for {o['name']}")
    prin_of: dict[str, list[str]] = {}
    for o in ops:
        prin_of[o["name"]] = PRINCIPLE_OF.get(o["name"], ["P16"])
    for r in rules:
        prin_of[r["name"]] = PRINCIPLE_OF.get(
            r["name"], [TOKENISH.get(r["name"], "P1" if r["cls"] == "TOKEN" else "P16")]
        )
        if r["name"] not in PRINCIPLE_OF and r["name"] not in TOKENISH:
            warn.append(f"principle of rule {r['name']} defaulted to {prin_of[r['name']][0]}")
    by_p: dict[str, list[dict]] = {p["n"]: [] for p in P}
    for item in ops + rules:
        for pn in prin_of[item["name"]]:
            by_p.setdefault(pn, []).append(item)
    led_by_p: dict[str, list[dict]] = {}
    for e in led:
        led_by_p.setdefault(e.get("principle", "?"), []).append(e)

    def example(name: str) -> str:
        if name not in EXAMPLES:
            return ""
        g, p, want = EXAMPLES[name]
        got = run_example(g, p)
        flag = (
            ""
            if got == want
            else ' <b class="bad">(example no longer holds: the reader says %s)</b>'
            % ("pass" if got else "fail")
        )
        return (
            f'<div class="ex">gold <code>{esc(g)}</code>, page <code>{esc(p)}</code> '
            f"&rarr; {chip('pass' if want else 'fail')}{flag}</div>"
        )

    def rel_chips(ms: list[str]) -> str:
        out = []
        for m in ms:
            c = cert.get(m)
            if not c:
                continue
            out.append(
                f'<details class="rel"><summary><code>{m}</code> {chip(c["mode"])} '
                f"{chip(c['direction'])} {chip(c['status'].lower())}</summary>"
                f'<p>{md_inline(c["promise"])}</p><p class="small">{md_inline(c["ev"][:400])}</p></details>'
            )
        return "".join(out)

    def led_html(es: list[dict]) -> str:
        out = []
        for e in es:
            if e.get("kind") == "open":
                st = chip("trade-off")
            elif "pending" in e:
                st = chip("pending")
            else:
                st = chip("implemented")
            foot = f"{e['id']} &middot; {esc(e.get('relation', ''))} &middot; " + (
                f"fixed in {esc(e['fixed'])}" if "fixed" in e else f"pending: {esc(e.get('pending'))}"
            )
            out.append(f'<div class="led">{st} {md_inline(e["finding"])}<div class="foot">{foot}</div></div>')
        return "".join(out)

    issues: list[str] = []
    for p in P:
        if p["status"] == "pending" and p["n"] in CONCEPT:
            rx = re.compile(CONCEPT[p["n"]], re.I)
            extra = [m for m, c in cert.items() if rx.search(c["txt"]) and m not in p["ms"]]
            if extra:
                issues.append(
                    f"{p['n']} says MISSING/PENDING, but candidate relations "
                    f"(matched by wording; check them) exist at this tip "
                    f"and are not listed in it: {', '.join(extra[:8])}"
                )
    for e in led:
        if "pending" in e:
            v = ledger_verdict(e)
            if v is not None and v == (e.get("expect") == "pass"):
                issues.append(
                    f'ledger entry "{e["id"]}" is pending but its repro already gives the ruled verdict'
                )
    law_text = (
        " ".join(p["f"]["Statement"] + p["f"]["Source"] + p["f"]["Why"] for p in P)
        + " ".join(o.get("doc", "") for o in ops)
        + " ".join(str(e.get("finding", "")) for e in led)
    )
    for name, rx in DECISIONS:
        if not re.search(rx, law_text, re.I):
            issues.append(f"decision with no principle, op or ledger text: {name}")
    for p in P:
        if not p["f"]["Source"].strip():
            issues.append(f"{p['n']} has no Source (decision quote and date)")
    sections = []
    nav = []
    for p in P:
        impl = by_p.get(p["n"], [])
        rel = p["ms"]
        items = "".join(
            f'<div class="item" data-s="{esc(i["name"])}"><b>{esc(i["name"])}</b> '
            f"{chip(i['cls'].lower(), i['cls'])} "
            f'<span class="law">{esc(i.get("doc") or i.get("what") or "")}</span>{example(i["name"])}</div>'
            for i in impl
        )
        sections.append(
            f'<details class="p" id="{p["n"]}"><summary><b>{p["n"]}</b> {esc(p["title"])} '
            f"{chip(p['status'])}</summary>"
            f'<div class="body"><p class="stmt">{md_inline(p["f"]["Statement"])}</p>'
            + (
                f'<p class="decision"><b>Decision / source.</b> {md_inline(p["f"]["Source"])}</p>'
                if p["f"]["Source"].strip()
                else '<p class="decision bad"><b>Decision / source.</b> none recorded in the register</p>'
            )
            + f'<p class="small"><b>Scope.</b> {md_inline(p["f"]["Scope"])} '
            f"<b>Why.</b> {md_inline(p['f']['Why'])}</p>"
            + (f"<h4>Implemented by</h4>{items}" if items else "")
            + (f"<h4>Proved by</h4>{rel_chips(rel)}" if rel else "")
            + (f"<h4>Ledger findings</h4>{led_html(led_by_p[p['n']])}" if p["n"] in led_by_p else "")
            + (
                f"<h4>Enforcement not merged</h4><p>{md_inline(p['f']['Enforcement'][:600])}</p>"
                if p["status"] == "pending"
                else ""
            )
            + "</div></details>"
        )
        nav.append(f'<a href="#{p["n"]}">{p["n"]} {esc(p["title"][:34])}</a>')

    # ops and rules view
    def rels_of(name: str) -> list[str]:
        pats = [re.escape(name)] + [re.escape(x) for x in ALIASES.get(name, [])]
        rx = re.compile("|".join(pats), re.I)
        hit = [m for m, c in cert.items() if rx.search(c["txt"])]
        return hit[:12]

    def itemlist(L, kind):
        return "".join(
            f'<details class="item" id="{kind}-{i["name"]}" data-s="{esc(i["name"])}">'
            f"<summary><b>{esc(i['name'])}</b> "
            f"{chip(i['cls'].lower(), i['cls'])} "
            f'<span class="small">{", ".join(prin_of[i["name"]])}</span></summary><div '
            f'class="body"><p class="law">{esc(i.get("doc") or i.get("what") or "")}</p>{example(i["name"])}'
            + (
                lambda hs: (
                    (
                        f"<h4>Relations that name it ({len(hs)}{'+' if len(hs) == 12 else ''})</h4>"
                        + rel_chips(hs)
                    )
                    if hs
                    else '<p class="small">No relation names it.</p>'
                )
            )(rels_of(i["name"]))
            + "</div></details>"
            for i in L
        )

    # test types
    tt = "".join(
        f"<tr><td>{esc(t['row'])}</td><td>{esc(t['reads'])}</td><td>{esc(t['point'])}</td><td>{esc(t['quant'])}</td><td>{esc(t['gate'])}</td></tr>"
        for t in test_types()
    )
    from omni_parse_bench.scorers.unit_tests import schema as _schema

    offc = "".join(
        f"<tr><td>{esc(k)}</td><td>{chip('by-design')} {esc(v)}</td></tr>"
        for k, v in _schema.OFF_CHAIN.items()
    )
    offc += "".join(
        f"<tr><td>{esc(k)} ({esc(row)})</td><td>{chip('by-design')} {esc(v)}</td></tr>"
        for k, (row, v) in _schema.REGIMES.items()
    )
    aud = []
    for title, sev, why, (g, pg), want in AUDIT:
        got = run_example(g, pg)
        ok = got == want
        aud.append(
            f'<div class="led">{chip("implemented" if ok else "pending")} '
            f'<b>{esc(title)}</b> <span class="small">({esc(sev)})</span><div '
            f'class="small">{esc(why)}. '
            f"Repro: gold <code>{esc(g)}</code>, page <code>{esc(pg)}</code>, "
            f"the reader says {chip('pass' if got else 'fail')}, the decision "
            f"needs {chip('pass' if want else 'fail')}.</div></div>"
        )
    audit_html = "".join(aud)
    # open items
    miss = [p for p in P if p["status"] == "pending"]
    pend = [e for e in led if "pending" in e]
    tradeoff = [e for e in led if e.get("kind") == "open"]
    d = debt()
    opens = (
        "<h4>Principles whose enforcement is not merged</h4><ul>"
        + "".join(f'<li><a href="#{p["n"]}">{p["n"]}</a> {esc(p["title"])}</li>' for p in miss)
        + "</ul>"
        "<h4>Ledger findings pending</h4>"
        + led_html(pend)
        + "<h4>Ruled trade-offs (kept for the record)</h4>"
        + led_html(tradeoff)
        + f"<h4>Pinned lint debt (a ratchet, only shrinks)</h4><p class=small>{sum(n for _, n in d)} "
        f"pinned hits in {len(d)} entries.</p><ul>"
        + "".join(f"<li>{esc(k)} &times; {n}</li>" for k, n in d)
        + "</ul>"
    )
    nums = "".join(
        f'<tr data-s="{esc(n)}"><td><code>{esc(n)}</code></td>'
        f"<td>{md_inline(line)}</td><td>{esc(e)}</td></tr>"
        for n, line, e in number_classes()
    )
    # constants
    cs = "".join(
        f'<tr data-s="{esc(c["name"])}"><td><code>{esc(c["name"])}</code></td><td>{esc(c["value"])}</td>'
        f"<td>{esc(c['why'])}</td><td "
        f'class="foot">{esc(c["where"])}</td></tr>'
        for c in constants()
    )
    # change log: the register's sources dated 12-12
    log = "".join(
        f"<li><b>{p['n']}</b> {md_inline(p['f']['Source'])}</li>"
        for p in P
        if re.search(r"12-1\d", p["f"]["Source"])
    )
    log = (
        "<li><b>12-12 decisions</b>: all-caps words are case-exact only "
        "when the test sets exact_case; trailing leaders on a locator are "
        "layout at any length. "
        "Deferred: the math boundaries of a sentence period, matrix cells "
        "and equation-number labels (v1.2); nested tables scoring their "
        "own rows with inherited headings (pending).</li>"
    ) + log
    nav2 = (
        '<a href="#audit">Audit findings</a><a href="#offchain">By-design '
        'exceptions</a><a href="#types">By test type</a><a href="#ops">Fold '
        'ops</a><a href="#rules">Reader rules</a><a href="#numbers">Numbers</a>'
        '<a href="#consts">Named constants</a><a href="#open">Open items</a><a href="#log">Change log</a>'
    )
    css = """body{font:15px/1.5 system-ui,sans-serif;margin:0;display:flex;color:#1d1d1f}
    nav{position:sticky;top:0;align-self:flex-start;height:100vh;overflow:auto;width:270px;padding:12px;
    border-right:1px solid #ddd;background:#fafafa;font-size:13px}
nav a{display:block;color:#333;text-decoration:none;padding:2px 4px}nav a:hover{background:#eee}main{flex:1;
max-width:980px;padding:16px 28px}h1{margin:.2em 0}h2{margin-top:1.6em;border-bottom:1px solid #ddd}
h4{margin:1em 0 .3em}
details{margin:.3em 0}details.p>summary{font-size:16px;cursor:pointer;padding:4px 0}.body{margin-left:14px;
border-left:2px solid #eee;padding-left:12px}code{background:#f3f3f3;padding:0 3px;border-radius:3px}
.chip{font-size:11px;padding:1px 7px;border-radius:9px;background:#eee;margin-left:4px}
.implemented,.pass,.holds,.dataset,.same-mark{background:#d7f0dc}.pending,.fail,.sampled{background:#fde4cf}
.by-design,.layout,.token,.both{background:#dde6fa}.trade-off,.fixed,.one{background:#f1e3f7}
.foot{font-size:11px;color:#888}.small{font-size:13px;color:#555}.ex{margin:.2em 0 .4em 0;font-size:13px}
.led{margin:.3em 0}.item{margin:.4em 0}.bad{color:#b00020}.decision{background:#fffbe6;padding:4px 8px;
border-radius:4px}
table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ddd;padding:3px 8px}#q{width:92%;
padding:5px;margin-bottom:8px}.hide{display:none!important}"""
    js = (
        "const q=document.getElementById('q');"
        "q.addEventListener('input',()=>{const v=q.value.toLowerCase();"
        "document.querySelectorAll('main details, main tr, main .item')"
        ".forEach(e=>{e.classList.toggle('hide',v&&!e.textContent.toLowerCase().includes(v))}"
        ");"
        "if(v)document.querySelectorAll('main details')"
        ".forEach(d=>{if(!d.classList.contains('hide'))d.open=true}"
        ")});"
    )
    npend_p = sum(1 for p in P if p["status"] == "pending")
    npend_l = sum(1 for e in led if "pending" in e)
    npend_a = sum(1 for x in AUDIT if run_example(x[3][0], x[3][1]) != x[4])
    branches = sorted(
        {str(e["pending"].get("branch")) for e in led if "pending" in e and isinstance(e["pending"], dict)}
    )
    quant_out = [
        e["id"]
        for e in led
        if isinstance(e.get("pending"), dict) and "quant" in str(e["pending"].get("branch", ""))
    ]
    out_text = "OUT (" + str(len(quant_out)) + " pending ledger row(s) on its branch)"
    in_text = "in (no pending ledger row names its branch)"
    quant = f" Quant: {out_text if quant_out else in_text}."
    banner = (
        f'<p class="small"><b>Tip {esc(tip)}.</b>{quant} Pending: {npend_p} '
        f"principle(s) with enforcement not merged, {npend_l} ledger finding(s)"
        f"{' (branches: ' + esc(', '.join(branches)) + ')' if branches else ''}, "
        f"{npend_a} audit finding(s) still failing their repro, {sum(n for _, n in debt())} "
        f"pinned lint-debt hits.</p>"
        + (
            f'<div class="decision bad"><b>Completeness check: {len(issues)} issue(s).</b><ul>'
            + "".join(f"<li>{esc(i)}</li>" for i in issues)
            + "</ul></div>"
            if issues
            else '<p class="small">Completeness check: passed.</p>'
        )
    )
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>The OPB reading and scoring
    law</title><style>{css}</style>
<nav><input id="q" placeholder="search the law" autocomplete="off"><div
class="small">Principles</div>{"".join(nav)}<div class="small" style="margin-top:8px">Views</div>{nav2}</nav>
<main><h1>The OPB reading and scoring law</h1><p class="small">Generated from source at tip <code>{esc(tip)}
</code> by <code>tools/law_page.py</code>. Status:
{chip("implemented")} in the code and enforced &middot; {chip("pending")} ruled, not merged or not enforced
&middot; {chip("by-design")} a reader exception with a stated reason &middot; {chip("trade-off")} a ruled
open edge.</p>
{banner}<h2>Principles</h2>{"".join(sections)}
<h2 id="audit">Audit findings (relations against the decisions)</h2><p class="small">Each repro runs
against this tip. {sum(1 for a in AUDIT if run_example(a[3][0], a[3][1]) == a[4])} of {len(AUDIT)} now
agree with the decision.</p>{audit_html}
<h2 id="offchain">Types that do not read on the chain (by
design)</h2><table><tr><th>type</th><th>reason</th></tr>{offc}</table>
<h2 id="types">By test type</h2><p class="small">The claim contract, one row per type (from the schema
table).</p><table><tr><th>type</th><th>reads</th><th>point</th><th>quantifier</th><th>gate on an empty
output</th></tr>{tt}</table>
<h2 id="ops">Fold operations</h2>{itemlist(ops, "op")}
<h2 id="rules">Reader rules</h2>{itemlist(rules, "rule")}
<h2 id="numbers">Numbers</h2><p class="small">One rule per class of number the gold uses
(<code>docs/scoring/present-number.md</code>), each pinned by rows of
<code>tests/numbers/test_number_classes.py</code>.</p><table><tr><th>rule</th><th>law</th><th>example (gold
/ page)</th></tr>{nums}</table>
<h2 id="consts">Named constants</h2><table><tr><th>name</th><th>value</th><th>rationale (from the source
comment)</th><th>home</th></tr>{cs}</table>
<h2 id="open">Open items</h2>{opens}
<h2 id="log">Change log: the decisions of the register</h2><ul>{log}</ul>
<p class="foot">tip {esc(tip)} &middot; {len(P)} principles &middot; {len(ops)} fold ops &middot;
{len(rules)} reader rules &middot; {len(cert)} relations &middot; {len(led)} ledger
entries</p></main><script>{js}</script></html>"""
    Path(a.out).write_text(page, encoding="utf-8")
    for i in issues:
        print("COMPLETENESS:", i, file=sys.stderr)
    for w in warn:
        print("warning:", w, file=sys.stderr)
    if issues and not a.lenient:
        print(f"wrote {a.out} but the completeness check failed ({len(issues)} issues)", file=sys.stderr)
        sys.exit(2)
    print(
        f"wrote {a.out}: {len(P)} principles, {len(ops)} ops, {len(rules)} "
        f"rules, {len(cert)} relations, {len(led)} ledger entries"
    )


if __name__ == "__main__":
    main()
