"""Generator and oracle for the small-TeX rendering-invariance check.

Grammar G (every expression is a sequence of terms; size = number of nodes):
    seq   ::= term+                         juxtaposition
    term  ::= atom | space | {seq} | term _ arg | term ^ arg | term _ arg ^ arg | term ^ arg _ arg
            | \\frac{seq}{seq} | \\sqrt{seq}
    arg   ::= atom | {seq}                  (a script argument, braced or not)
    atom  ::= x | y | 2 | i | \\alpha
    space ::= \\, | \\! | \\; | \\: | ~ | \\quad
A node is an atom, a space, a brace group, a script (sub or sup, one node each), a frac or a sqrt.

The oracle renders each expression with the pinned KaTeX (node, no scorer code) to MathML and
canonicalises the tree: annotations dropped, spacing elements dropped (laws.md: TeX spacing is free),
mrow wrappers with one child replaced by the child, empty mrows dropped, mrows flattened into a
parent mrow. Two expressions render the same iff their canonical trees are equal.
"""

import itertools
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path

KATEX = Path(__file__).resolve().parents[2] / "omni_parse_bench" / "math" / "katex" / "katex.js"
ATOMS = ["x", "y", "2", "i", r"\alpha"]
SPACES = [r"\,", r"\!", r"\;", r"\:", "~", r"\quad"]


def _join(parts):
    """Concatenate TeX pieces, inserting a blank where a control word would run into a letter."""
    out = ""
    for p in parts:
        if out and re.search(r"\\[A-Za-z]+$", out) and p[:1].isalpha():
            out += " "
        out += p
    return out


@cache
def terms(n: int, spaces: bool = True) -> tuple:
    """All terms with exactly n nodes."""
    if n < 1:
        return ()
    res = list(ATOMS) if n == 1 else []
    if n == 1 and spaces:
        res += SPACES
    if n >= 2:
        for s in seqs(n - 1, spaces):
            res.append("{" + s + "}")
    # scripts: base term, one script node each, args are atoms (1 node) or braced seqs (1 + inner)
    for k in range(1, n):
        for b in terms(k, spaces):
            rest = n - k  # nodes for the script(s)
            for _arg_nodes, args in _script_args(rest - 1, spaces):  # one script
                for op in "_^":
                    res.append(_join([b, op, args]))
            # two scripts: each script node costs 1 plus its arg
            for r1 in range(1, rest - 2 + 1):
                for _, a1 in _script_args(r1 - 1, spaces):
                    for _, a2 in _script_args(rest - r1 - 2, spaces):
                        res.append(_join([b, "_", a1, "^", a2]))
                        res.append(_join([b, "^", a1, "_", a2]))
    if n >= 3:
        for a in range(1, n - 1):
            for sa in seqs(a, spaces):
                for sb in seqs(n - 1 - a, spaces):
                    res.append("\\frac{" + sa + "}{" + sb + "}")
    if n >= 2:
        for s in seqs(n - 1, spaces):
            res.append("\\sqrt{" + s + "}")
    return tuple(dict.fromkeys(res))


def _script_args(m: int, spaces: bool):
    """(nodes, text) of a script argument costing m nodes: an atom (m == 0 extra) or a braced seq."""
    out = []
    if m == 0:
        out += [(0, a) for a in ATOMS]
    elif m >= 1:
        out += [(m, "{" + s + "}") for s in seqs(m, spaces)]
    return out


@cache
def seqs(n: int, spaces: bool = True) -> tuple:
    """All sequences of terms with n nodes in total."""
    if n < 1:
        return ()
    res = []
    for k in range(1, n + 1):
        for t in terms(k, spaces):
            if k == n:
                res.append(t)
            else:
                for rest in seqs(n - k, spaces):
                    res.append(_join([t, rest]))
    return tuple(dict.fromkeys(res))


def expressions(bound: int, spaces: bool = True) -> list[str]:
    seen = {}
    for n in range(1, bound + 1):
        for s in seqs(n, spaces):
            seen.setdefault(s, None)
    return list(seen)


# ------------------------------------------------------------------ oracle

_JS = r"""
const k = require(process.argv[1]);
const xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = xs.map(x => { try { return k.renderToString(x, {output: 'mathml', throwOnError: true,
    strict: 'ignore', displayMode: /\\begin\{(align|gather)/.test(x)}); }
  catch (e) { return null; } });
process.stdout.write(JSON.stringify(out));
"""


def render_all(exprs: list[str]) -> list[str | None]:
    r = subprocess.run(
        ["node", "-e", _JS, str(KATEX)], input=json.dumps(exprs), capture_output=True, text=True, check=True
    )
    return json.loads(r.stdout)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


ROWISH = ("mrow", "semantics", "math", "span", "mstyle")
DELIMITERS = set("()[]{}<>|\u2223\u2225\u27e8\u27e9\u2308\u2309\u230a\u230b")
SPACE = ("space", (), "")
EMPTY = ("hole", (), "")  # a fraction side with nothing in it
SEP = ("space", (("kind", "sep"),), "")  # a space that is not a group space: it separates two numbers
GROUP_CHARS = set("\u2009\u00a0\u202f")  # thin, no-break, narrow (classes.py NON_ASCII_GROUP_SPACES)
_SLOTS = ("msub", "msup", "msubsup", "mfrac", "msqrt", "mroot")


_INVISIBLE = "[\u200b\u2061-\u2064]"  # classes.py MATH_INVISIBLES


# classes.py MATH_SPACE_EM and WIDE_SPACE_EM (the one table of drawn widths); a space as wide as `\\;`
# (5mu) or wider is a blank between digits, a narrower one groups them
MATH_SPACE_EM = {
    "\u200a": 1 / 36,
    "\u2009": 1 / 6,
    "\u2005": 1 / 4,
    "\u2004": 1 / 3,
    "\u00a0": 1 / 3,
    "\u2002": 1 / 2,
    "\u2003": 1,
}
WIDE_SPACE_EM = 5 / 18
_MSPACE_UNITS = {"em": 1.0, "mu": 1 / 18, "pt": 1 / 10, "ex": 0.5}


def _space_width(el: ET.Element):
    """Width in em of a spacing element, or None if el is not spacing. Negative widths (\\!) draw no gap."""
    t = _local(el.tag)
    if t == "mpadded":
        ws = [_space_width(c) for c in el]
        if ws and all(w is not None for w in ws) and not (el.text or "").strip():
            return sum(ws)
        return None
    if t == "mspace":
        m = re.fullmatch(r"(-?[0-9.]+)(em|mu|pt|ex)?", el.attrib.get("width", "0em").strip())
        return max(0.0, float(m[1]) * _MSPACE_UNITS[m[2] or "em"]) if m else WIDE_SPACE_EM
    if t == "mtext":
        rest = re.sub(_INVISIBLE, "", el.text or "")
        if all(c in MATH_SPACE_EM for c in rest):
            return sum(MATH_SPACE_EM[c] for c in rest)
        if re.fullmatch(r"\s*", rest):
            return WIDE_SPACE_EM  # an unlisted blank is not a group space
    return None


def _space_kind(el: ET.Element):
    """None if el is not spacing; "group" if it draws narrower than WIDE_SPACE_EM
    (classes.py: `\\,` 1/6, `\\:` 4mu, `\\!`, nothing at all); "sep" if it draws that wide or wider
    (`\\;` 5mu, `~` and `\\ ` 1/3, `\\quad`)."""
    w = _space_width(el)
    if w is None:
        return None
    return "group" if w < WIDE_SPACE_EM - 1e-9 else "sep"


def _base(k):
    """The digit run a number or a script on a digit run is built on (one level), or None."""
    if k[0] == "mn" and isinstance(k[2], str):
        return k
    if k[0] in ("msub", "msup", "msubsup") and isinstance(k[2], tuple) and k[2]:
        b = k[2][0]
        if b[0] == "mn" and isinstance(b[2], str):
            return b
    return None


def _num(k):
    return _base(k) is not None


def _join_num(a, b):
    """The number a followed (through group spaces) by b, a digit run or a script directly on one (one
    level; a group is a boundary): the digits join and the script covers the number, as KaTeX writes 22_x."""
    if b[0] == "mn":
        return ("mn", a[1], a[2] + b[2])
    base = b[2][0]
    return (b[0], b[1], (("mn", a[1], a[2] + base[2]),) + b[2][1:])


def _can_join(a, b):
    """Digit runs of different fonts never join (\\mathbf{2} is not 2)."""
    bb = _base(b)
    # a decimal never continues into another number (2.5\\,3.4 stays two); a group may precede a decimal
    return bb is not None and bb[1] == a[1] and "." not in a[2]


def _letter_script(k):
    """A script on a number whose script is not a digit run (2^y, 2_i): it ends the run."""
    sc = k[2][1:] if len(k[2]) > 1 else ()
    return bool(sc) and all(not (c[0] == "mn" and isinstance(c[2], str)) for c in sc)


def _combs(kids):
    """Three or more single digits with one spacing between them are a comb
    (laws.md#each-fold-family-folds-exactly-the-set-it-names): read as the digits
    they draw, so 2\\;2~2 is the number 222."""

    def single(k):
        return k[0] == "mn" and isinstance(k[2], str) and len(k[2]) == 1

    out, i = [], 0
    while i < len(kids):
        if single(kids[i]):
            j, run = i, [kids[i]]
            while (
                j + 2 < len(kids)
                and kids[j + 1] in (SEP, SPACE)
                and single(kids[j + 2])
                and kids[j + 2][1] == kids[i][1]
            ):
                run.append(kids[j + 2])
                j += 2
            if len(run) >= 3:
                out.append(("mn", kids[i][1], "".join(r[2] for r in run)))
                i = j + 1
                continue
        out.append(kids[i])
        i += 1
    return out


def _merge_digits(kids):
    """Two digit runs separated only by group spaces (thin, no-break, narrow, none) are one number; any other
    space between them keeps them two numbers. Elsewhere spacing is free."""
    out = []
    i = 0
    while i < len(kids):
        k = kids[i]
        if k[0] == "mn" and isinstance(k[2], str):
            j = i + 1
            cur = k
            while True:
                m = j
                while m < len(kids) and kids[m] == SPACE:
                    m += 1
                if m < len(kids) and _can_join(cur, kids[m]) and m > j - 1:
                    cur = _join_num(cur, kids[m])
                    j = m + 1
                    if cur[0] != "mn":
                        break  # a script closes the number
                else:
                    break
            out.append(cur)
            i = j
        else:
            out.append(k)
            i += 1
    out = _combs(out)
    # a separator space between two numbers survives as the marker
    # between a scripted number and the next number any space is just a blank between two tokens (a script
    # ends a digit run, so the width rule decides only between two bare digit runs): narrow = wide, none
    # differs
    for idx, k in enumerate(out):
        if (
            k == SPACE
            and 0 < idx < len(out) - 1
            and _num(out[idx - 1])
            and _num(out[idx + 1])
            and not (out[idx - 1][0] == "mn" and out[idx + 1][0] == "mn")
        ):
            # a narrow space between a scripted number and a bare digit run joins them: the raised run is a
            # digit cell of one number
            # (laws.md#a-script-on-a-digit-run-applies-to-the-whole-number-the-run-forms,
            # 7^7 7), so 2^2\\,2 = 2^22; the space is dropped
            if out[idx - 1][0] != "mn":
                # also after a letter script (2^y\\,2_i = 2^y2_i): the script ends the run, narrow draws
                # nothing
                continue
            out[idx] = SEP
    # after a letter-scripted number any space draws nothing
    # (laws.md#size-and-spacing-in-maths-draw-nothing-and-bracket-shape-counts)
    for idx, k in enumerate(out):
        if (
            k == SEP
            and 0 < idx < len(out) - 1
            and out[idx - 1][0] != "mn"
            and _num(out[idx - 1])
            and _letter_script(out[idx - 1])
            and _num(out[idx + 1])
        ):
            out[idx] = SPACE
    res = []
    for k in out:
        if k == SEP:
            if not res or res[-1] != SEP:
                res.append(SEP)
        elif k[0] != "space":
            res.append(k)
    return res


def _canon(el: ET.Element):
    """Canonical nodes for el (a list: a row dissolves into its parent). Spacing is dropped inside a row
    and kept as a placeholder where an element needs a child there (a script base, a script, a fraction
    part), so that an arity never shifts."""
    tag = _local(el.tag)
    if tag == "annotation" or (tag == "mo" and (el.text or "") == "\u2061"):
        return []  # the invisible function-apply sign draws nothing
    if (
        tag == "mtd"
        and el.attrib.get("class", "").strip() in ("mtr-glue", "mml-eqn-num")
        and not "".join(el.itertext()).strip()
        and len(el) == 0
    ):
        return []  # an empty alignment cell KaTeX adds for the equation number
    kind = _space_kind(el)
    if kind:
        return [SPACE] if kind == "group" else [SEP]
    kids = []
    # spacing commands that stand together draw one gap of their widths added
    # (laws.md#a-narrow-space-between-digits-joins-them-and-a-wide-one-ends-the-run
    # compares that gap with 5mu): 2\\,\\,2 draws 6mu, so it is a wide space; 2\\,\\!2 takes back the
    # width of the sign U+2063 and draws nothing
    run = list(el)
    items, pos = [], 0
    while pos < len(run):
        end = pos + 1
        if _space_width(run[pos]) is not None:
            while end < len(run) and _space_width(run[end]) is not None:
                end += 1
        if end - pos > 1:
            total = sum(0.0 if "\u2063" in (c.text or "") else _space_width(c) for c in run[pos:end])
            items.append(SPACE if total < WIDE_SPACE_EM - 1e-9 else SEP)
        else:
            items.append(run[pos])
        pos = end
    for c in items:
        got = [c] if isinstance(c, tuple) else _canon(c)
        if tag in ROWISH and len(got) == 1 and got[0][0] == "mrow":
            got = list(got[0][2])  # a nested row dissolves into this one
        if tag in _SLOTS and tag != "msqrt" and len(got) > 1:
            got = [("mrow", (), tuple(got))]  # a fixed-arity parent takes one node per slot
        kids += got or ([SPACE] if tag in _SLOTS else [])
    if tag in ROWISH:
        if tag == "semantics":
            return kids
        merged = _merge_digits(kids)
        kids = merged or ([SPACE] if kids else [])
        if len(kids) == 1:
            return kids
        return [("mrow", (), tuple(kids))] if kids else []
    if (
        tag in ("msub", "msup", "msubsup")
        and kids
        and kids[0][0] == "mrow"
        and not (all(kids[0][2][i][0] == "mo" and kids[0][2][i][2] in DELIMITERS for i in (0, -1)))
    ):
        # a group with no visible delimiter draws nothing: {xy}^2 is xy^2 (laws.md "Moving a script's group
        # without visible delimiters changes nothing"); (xy)^2 draws its parentheses and stays apart
        base = list(kids[0][2])
        return base[:-1] + [(tag, (), (base[-1],) + tuple(kids[1:]))]
    if tag == "msqrt":  # its children are one implicit row
        merged = _merge_digits(kids)
        inner = merged[0] if len(merged) == 1 else ("mrow", (), tuple(merged))
        return [("msqrt", (), (inner,))] if merged else [("msqrt", (), (SPACE,))]
    if tag == "mfrac" and len(kids) == 2 and "linethickness" not in el.attrib:
        # amendment A: a fraction is its linear notation, a/b, with parentheses round a multi-symbol side
        def side(n):
            body = list(n[2]) if n[0] == "mrow" else [n]
            body = [
                c
                for i, c in enumerate(body)
                if c[0] != "space"
                or (c == SEP and 0 < i < len(body) - 1 and _num(body[i - 1]) and _num(body[i + 1]))
            ]
            if not body:
                return [EMPTY]  # an empty side is kept, not normalised away
            if len(body) == 1:
                return body
            return [("mo", (), "(")] + body + [("mo", (), ")")]

        return [SEP] + side(kids[0]) + [("mo", (), "/")] + side(kids[1]) + [SEP]
    # size, stretch, fence flags and alignment draw nothing new; upright and italic are one glyph; bold and
    # bold-italic are one; blackboard, fraktur and script stay distinct
    var = {"bold-italic": "bold"}.get(el.attrib.get("mathvariant", ""), el.attrib.get("mathvariant", ""))
    attrs = (("mathvariant", var),) if var not in ("", "normal", "italic") else ()
    # what changes the drawing is kept: a fraction bar's thickness, an enclosure's notation, table rules
    attrs += tuple(
        (k, el.attrib[k]) for k in ("linethickness", "notation", "columnlines", "rowlines") if k in el.attrib
    )
    text = (el.text or "").strip()
    if tag == "mi" and len(text) == 1 and text in "/\u2044\u2223\u2225|" and not kids:
        tag = "mo"  # KaTeX writes a slash (classes.py SLASHES) and the bars as identifiers
    if tag in ("mtext", "mi") and text.isdecimal() and not kids:
        tag = "mn"  # upright digits are plain digits (\\operatorname{22} = \\mathrm{22} = {22})
    if tag == "mi" and len(text) > 1 and not kids:
        return [("mi", attrs, ch) for ch in text]  # sin = s i n; \sin and \operatorname{sin} read alike
    return [(tag, attrs, text if not kids else tuple(kids))]


def _flatten(node):
    tag, attrs, body = node
    if isinstance(body, str):
        return node
    out = []
    for c in body:
        c = _flatten(c)
        if c[0] == "mrow" and tag == "mrow":
            out += list(c[2])
        else:
            out.append(c)
    if tag in ("mrow", "msqrt"):  # an implicit row: spacing inside it is free
        out = [c for c in out if c != SPACE]
        out = [
            c
            for i, c in enumerate(out)
            if c != SEP or (0 < i < len(out) - 1 and _num(out[i - 1]) and _num(out[i + 1]))
        ]
        if tag == "mrow" and len(out) == 1:
            return out[0]
    return (tag, attrs, tuple(out))


def linear(node, out=None):
    """The glyph sequence with script/fraction/root structure marked, for the piece relation."""
    out = [] if out is None else out
    tag, attrs, body = node
    if isinstance(body, str):
        out.append(
            "".join(v + ":" for k, v in attrs if k == "mathvariant") + body
        )  # a font is part of the glyph
        return out
    marks = {"msub": ("_",), "msup": ("^",), "msubsup": ("_", "^"), "mfrac": ("/",), "msqrt": ("sqrt",)}
    kids = [c for c in body if c != SPACE or tag in _SLOTS]
    if tag in ("mtr", "mtd"):  # a row edge and a cell seam stay visible to the piece relation
        for c in kids:
            linear(c, out)
        out.append("\n" if tag == "mtr" else "&")
        return out
    if tag in marks and tag != "msqrt":
        for i, c in enumerate(kids):
            if i:
                out.append(marks[tag][min(i - 1, len(marks[tag]) - 1)])
                out.append("(")
            linear(c, out)
            if i:
                out.append(")")
        if tag == "mfrac":
            out.insert(len(out) - 1 - 0, "") if False else None
        return out
    if tag == "msqrt":
        out.append("sqrt(")
    for c in kids:
        linear(c, out)
    if tag == "msqrt":
        out.append(")")
    return out


def _raw(el):
    """KaTeX's MathML as it is: tag, attributes, text, children. Only the TeX echo (annotation) and the
    semantics wrapper are removed."""
    tag = _local(el.tag)
    kids = tuple(r for c in el for r in (_raw(c) if _local(c.tag) != "annotation" else []))
    attrs = tuple(sorted((_local(k), v) for k, v in el.attrib.items() if k != "xmlns"))
    if tag == "semantics":
        return list(kids)
    return [(tag, attrs, kids if kids else (el.text or ""))]


def canonical(mathml: str | None):
    r"""Canonical tree of a KaTeX MathML rendering, after the law steps below.

    The oracle is KaTeX's MathML from the pinned katex.js bundle, run under node with output: mathml,
    strict: ignore, and displayMode only for align and gather. No omni_parse_bench code is used.
    Two expressions render the same iff their canonical trees are equal.

    TEXGEN_ORACLE=raw returns KaTeX's own tree, dropping only the TeX annotation and the semantics wrapper.

    Steps, in order:

    - Render with KaTeX. Equal symbol lists match across script order, redundant braces, display style,
      fence sizes and TeX spacing ("Equivalent KaTeX renderings preserve a math match").
    - Drop the TeX annotation, the semantics wrapper and the outer span. Markup that is not
      shown draws nothing.
    - Keep only the attributes that change the drawing: mathvariant, linethickness, notation, columnlines
      and rowlines. Bar thickness, enclosures and table rules stay distinct; size is dropped
      ("Size and spacing in maths draw nothing and bracket shape counts").
    - Drop normal and italic mathvariant; bold-italic becomes bold
      ("A maths font is a distinct symbol and upright is italic").
    - Dissolve an mrow or mstyle with one child, remove an empty mrow and splice a nested mrow into its
      parent row. The children of an msqrt form one implicit row
      ("Equivalent KaTeX renderings preserve a math match").
    - Drop spacing inside a row. Keep it only in a script base or a fraction slot, where it stays distinct
      from no spacing (no law: \;_x differs from x_x).
    - Classify spacing by its drawn width: narrower than 5mu is a group, 5mu or wider is a separator.
      mspace widths and mpadded contents are measured
      ("Size and spacing in maths draw nothing and bracket shape counts").
    - Join digit runs: digits of one font separated only by group spaces are one number. A decimal never
      joins another number ("A narrow space between digits joins them and a wide one ends the run").
    - Attach a script to a digit run: a script directly on a digit run applies to the whole number, one level
      deep. A nested script or a group ends the run
      ("A script on a digit run applies to the whole number the run forms").
    - Write a fraction in its linear notation: a / b, with parentheses round a side of more than one
      symbol and an empty side kept as a hole. A separator mark stays beside it. Not applied to a fraction
      with a bar
      ("A fraction written in its linear notation is the fraction").
    - Split a multi-letter identifier into one identifier per letter, keeping its font, and drop the
      function-apply sign ("A function name and its argument are set apart").
    - Read an identifier or text holding only decimal digits as a number, so upright digits are the same
      number as plain ones (a plain reason: upright is not a symbol).
    - Read an identifier that is exactly `/`, U+2044, `|`, U+2223 or U+2225 as an operator. KaTeX writes these
      as identifiers; no other character changes.
    - Remove a glue or equation-number cell only when it is empty. Cells and rows of a table are kept;
      align, align* and aligned equal an unfenced matrix ("An aligned display is an unfenced matrix").
    - Move a script across a base group with no visible delimiter onto the group's last symbol. A group
      written with parentheses keeps them
      ("Moving a script's group without visible delimiters changes nothing").
    - Read \left(, \big( and ( as one symbol; ( [ \{ \langle < | and \| stay distinct
      ("Size and spacing in maths draw nothing and bracket shape counts").
    """
    if mathml is None:
        return None
    import os

    if os.environ.get("TEXGEN_ORACLE") == "raw":
        return _raw(ET.fromstring(re.sub(r"</?span[^>]*>", "", mathml)))[0]
    root = ET.fromstring(re.sub(r"</?span[^>]*>", "", mathml))
    kids = _canon(root)
    return _flatten(("math", (), tuple(kids)))


def is_piece(small, big) -> bool:
    """The claim's linear form is a contiguous run of the page's (the scorer may match a piece)."""
    a, b = linear(small), linear(big)
    return any(b[i : i + len(a)] == a for i in range(len(b) - len(a) + 1))


def classes(exprs: list[str]) -> dict[str, int]:
    """Class id per expression (equal canonical trees); an expression KaTeX rejects gets -1."""
    ids, out = {}, {}
    for e, m in zip(exprs, render_all(exprs), strict=False):
        c = canonical(m)
        out[e] = -1 if c is None else ids.setdefault(c, len(ids))
    return out


if __name__ == "__main__":
    import sys

    b = int(sys.argv[1])
    ex = expressions(b)
    cl = classes(ex)
    print(b, len(ex), "expressions,", len(set(cl.values())), "classes")


# ------------------------------------------------------------------ Unicode writing of a rendered tree

SUP = {"2": "²", "i": "ⁱ", "x": "ˣ", "y": "ʸ"}
SUB = {"2": "₂", "i": "ᵢ", "x": "ₓ"}
LEAF = {"mi": True, "mn": True, "mo": True}


def _leaf(n):
    if n[0] in LEAF and isinstance(n[2], str) and n[2]:
        return n[2]  # x, y, i, 2, 22, α as rendered
    return None


def _script(n, table):
    s = _leaf(n)
    return "".join(table.get(c, "?") for c in s) if s else None


def unicode_writing(node) -> str | None:
    """The Unicode string that draws the same glyphs with the same script structure, or None when no
    faithful Unicode writing exists (a stacked fraction, a root over more than one atom, a script
    argument without a script glyph, a script on a group)."""
    tag, _, body = node
    if isinstance(body, str):
        return _leaf(node)
    if tag in ("math", "mrow"):
        if len(body) > 1 and any(c[0] == "msqrt" for c in body):
            return None  # a root inside a row reads as a root over everything after it
        if any(a[0] == "mn" and b[0] == "mn" for a, b in zip(body, body[1:], strict=False)):
            return None  # two digit runs side by side read as one number
        slash = [i for i, c in enumerate(body) if c == ("mo", (), "/")]
        # a/b: each side one symbol or a parenthesised group (else x(x/x) vs xx/x:
        # laws.md#a-fraction-written-in-its-linear-notation-is-the-fraction)
        if slash:

            def _side(sd):
                return len(sd) == 1 or (
                    len(sd) > 2 and sd[0] == ("mo", (), "(") and sd[-1] == ("mo", (), ")")
                )

            if len(slash) != 1 or not (_side(body[: slash[0]]) and _side(body[slash[0] + 1 :])):
                return None
        parts = [unicode_writing(c) for c in body]
        return None if any(p is None for p in parts) else "".join(parts)
    if tag in ("msub", "msup", "msubsup"):
        base = _leaf(body[0])
        if base is None:
            return None
        sub = sup = ""
        if tag == "msub":
            sub = _script(body[1], SUB)
        elif tag == "msup":
            sup = _script(body[1], SUP)
        else:
            sub, sup = _script(body[1], SUB), _script(body[2], SUP)
        if sub is None or sup is None or "?" in sub + sup:
            return None
        return base + sub + sup
    if tag == "msqrt" and len(body) == 1 and _leaf(body[0]):
        return "√" + _leaf(body[0])
    return None


# ------------------------------------------------------------ extension: fonts, delimiters, environments

FONTS = [
    r"\mathbb",
    r"\mathfrak",
    r"\mathcal",
    r"\mathscr",
    r"\mathbf",
    r"\boldsymbol",
    r"\mathrm",
    r"\operatorname",
]
BRACKETS = [("(", ")"), ("[", "]"), (r"\{", r"\}"), (r"\langle", r"\rangle"), ("|", "|")]
SIZES = [
    ("", ""),
    (r"\left", r"\right"),
    (r"\big", r"\big"),
    (r"\bigl", r"\bigr"),
    (r"\Big", r"\Big"),
    (r"\Bigl", r"\Bigr"),
    (r"\bigg", r"\bigg"),
    (r"\Bigg", r"\Bigg"),
]
ENVS = ["matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix"]
ALIGNS = ["align", "align*", "aligned", "gather", "gathered"]


def needs_display(e: str) -> bool:
    return bool(re.search(r"\\begin\{(align|gather)", e))


def expressions_ext(k: int = 2) -> list[str]:
    """Fonts, delimiter sizes and shapes, \\{ against a group, and two-row matrix and align environments
    over inner expressions of at most k nodes (no spacing inside) or over single atoms in the cells."""
    inner = [s for n in range(1, k + 1) for s in seqs(n, False)]
    out = [
        r"\sin x",
        "sin x",
        r"\operatorname{sin}x",
        r"\mathrm{sin}x",
        r"\mathrm{d}x",
        "dx",
        r"\{x\}",
        "{x}",
        "x",
    ]
    for f in FONTS:
        out += [f + "{" + s + "}" for s in inner]
    for lo, hi in BRACKETS:
        for a, b in SIZES:
            out += [f"{a}{lo} {s} {b}{hi}" for s in inner]
            out += [f"{a}{lo}{s}{b}{hi}" for s in inner[:6]]
    out += ["{" + s + "}" for s in inner]
    for a in inner[:12]:
        for b in inner[:12]:
            out += [
                rf"\frac{{{a}}}{{{b}}}",
                f"{a}/{b}",
                f"({a})/({b})",
                f"({a})/{b}",
                f"{a}/({b})",
                rf"2\frac{{{a}}}{{{b}}}",
                f"22/{b}",
            ]
    cells = ATOMS
    for env in ENVS:
        for a, b, c, d in itertools.product(cells, repeat=4):
            body = f"{a}&{b}\\\\{c}&{d}"
            out.append(rf"\begin{{{env}}}{body}\end{{{env}}}")
        out.append(rf"\begin{{{env}}} x & y \\ 2 & i \end{{{env}}}")
    for env in ALIGNS:
        for a, b, c, d in itertools.product(cells, repeat=4):
            body = f"{a}&{b}\\\\{c}&{d}" if env not in ("gather", "gathered") else f"{a}\\\\{b}"
            out.append(rf"\begin{{{env}}}{body}\end{{{env}}}")
    for lo, hi in BRACKETS:
        for a, b, c, d in itertools.product(cells, repeat=4):
            out.append(rf"\left{lo}\begin{{matrix}}{a}&{b}\\{c}&{d}\end{{matrix}}\right{hi}")
    return list(dict.fromkeys(out))


def bounds_a_display_piece(a: str, b: str) -> bool:
    """True when a or b writes \\quad or \\qquad: laws.md (a spacing command draws nothing, but \\quad and
    \\qquad still bound a display piece) lets the scorer differ on a same-rendering pair here, so such a pair
    is not judged."""
    return any(w in e for e in (a, b) for w in ("\\quad", "\\qquad"))


_SPACING_ENDS_BASE = re.compile(r"(?:\\[,!;:]|\\ |~|\\quad|\\qquad)\s*(?:\}\s*)+[_^]")


def spacing_ends_script_base(e: str) -> bool:
    """True when e writes a script on a brace group whose base ends in spacing ({2~}_x, {x\\,}^2). A match by
    laws.md#size-and-spacing-in-maths-draw-nothing-and-bracket-shape-counts
    (spacing draws nothing), so a mismatch on a pair holding it is not judged (cause B)."""
    return bool(_SPACING_ENDS_BASE.search(e))
