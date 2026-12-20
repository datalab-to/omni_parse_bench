"""KaTeX glyph and atom class of a TeX command, for the symbol-table check
(tests/math/test_tex_symbols.py).

Renders with the pinned KaTeX (node, no scorer code); the glyph is the MathML text with a mathvariant
written as the mathematical alphanumeric code point, the class is the atom class KaTeX puts on the glyph
in `x C y`."""

import json
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET

import texgen

WORK = r"""console.log=console.warn=()=>{};const k=require(process.argv[1]);
const rl=require('readline').createInterface(
{input:process.stdin});
rl.on('line',l=>{const x=JSON.parse(l);let o;
try{o=k.renderToString(x,{output:'htmlAndMathml',throwOnError:true,
strict:'ignore',displayMode:false})}catch(e){o={err:String(e.message||e).slice(0,140)}}
 process.stdout.write(JSON.stringify(o)+"\n")})"""

_P = None


def render(tex: str):
    """KaTeX html+mathml of tex (inline), or {"err": ...}. One persistent node process."""
    global _P
    if _P is None:
        _P = subprocess.Popen(
            ["node", "-e", WORK, str(texgen.KATEX)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
    _P.stdin.write(json.dumps(tex) + "\n")
    _P.stdin.flush()
    return json.loads(_P.stdout.readline())


def ok(o):
    return isinstance(o, str)


VAR = {
    "double-struck": "DOUBLE-STRUCK",
    "bold": "BOLD",
    "italic": "ITALIC",
    "bold-italic": "BOLD ITALIC",
    "script": "SCRIPT",
    "bold-script": "BOLD SCRIPT",
    "fraktur": "FRAKTUR",
    "bold-fraktur": "BOLD FRAKTUR",
    "sans-serif": "SANS-SERIF",
    "bold-sans-serif": "SANS-SERIF BOLD",
    "sans-serif-italic": "SANS-SERIF ITALIC",
    "sans-serif-bold-italic": "SANS-SERIF BOLD ITALIC",
    "monospace": "MONOSPACE",
}


def styled(ch, var):
    """The mathematical alphanumeric code point for ch in a MathML mathvariant, or ch when there is none."""
    key = VAR.get(var)
    if not key or len(ch) != 1:
        return ch
    if ch.isascii() and ch.isalpha():
        kind = ("CAPITAL " if ch.isupper() else "SMALL ") + ch.upper()
    elif ch.isascii() and ch.isdigit():
        kind = "DIGIT " + "ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE".split()[int(ch)]
    elif "GREEK" in (unicodedata.name(ch, "")):
        kind = unicodedata.name(ch).replace("GREEK ", "")
    else:
        return ch
    for nm in (
        f"MATHEMATICAL {key} {kind}",
        f"{ {'FRAKTUR': 'BLACK-LETTER'}.get(key, key) } {kind}",
        "PLANCK CONSTANT" if (key, kind) == ("ITALIC", "SMALL H") else "-",
    ):
        try:
            return unicodedata.lookup(nm)
        except KeyError:
            pass
    return ch


def mathml_text(o):
    m = re.search(r"<math.*?</math>", o, re.S)
    root = ET.fromstring(re.sub(r"&(?!amp;|lt;|gt;|quot;|#)", "&amp;", m.group(0)))
    out = []
    for e in root.iter():
        t = e.tag.rsplit("}", 1)[-1]
        if t == "annotation":
            continue
        if len(e) == 0 and t in ("mi", "mn", "mo", "mtext") and e.text:
            out.append("".join(styled(c, e.attrib.get("mathvariant", "")) for c in e.text))
    return "".join(out)


def html_classes(o):
    h = o.split('class="katex-html"', 1)[1]
    return re.findall(r'class="(m(?:ord|bin|rel|open|close|punct|inner|op)\b[^"]*)"', h)


KC = {
    "mathord": "ord",
    "textord": "ord",
    "bin": "bin",
    "rel": "rel",
    "open": "open",
    "close": "close",
    "punct": "punct",
    "inner": "inner",
    "op-token": "op",
    "accent-token": "accent",
    "spacing": "space",
}
UC = {
    "mathalpha": "ord",
    "mathord": "ord",
    "mathbin": "bin",
    "mathrel": "rel",
    "mathop": "op",
    "mathopen": "open",
    "mathclose": "close",
    "mathpunct": "punct",
    "mathfence": "fence",
    "mathaccent": "accent",
    "mathaccentwide": "accent",
    "mathbotaccent": "accent",
    "mathbotaccentwide": "accent",
    "mathover": "over",
    "mathunder": "under",
    "mathaccentoverlay": "accent",
}
STY = [
    ("DOUBLE-STRUCK", r"\mathbb"),
    ("BOLD ITALIC", r"\boldsymbol"),
    ("BOLD SCRIPT", r"\boldsymbol\mathcal"),
    ("BOLD FRAKTUR", r"\mathbf\mathfrak"),
    ("FRAKTUR", r"\mathfrak"),
    ("SCRIPT", r"\mathcal"),
    ("SANS-SERIF BOLD ITALIC", r"\boldsymbol\mathsf"),
    ("SANS-SERIF BOLD", r"\mathbf\mathsf"),
    ("SANS-SERIF ITALIC", r"\mathsf"),
    ("SANS-SERIF", r"\mathsf"),
    ("MONOSPACE", r"\mathtt"),
    ("BOLD", r"\mathbf"),
    ("ITALIC", r"\mathit"),
]


def alnum_form(cp):
    """KaTeX spelling of a mathematical alphanumeric code point (the letter in a style command)."""
    try:
        nm = unicodedata.name(cp)
    except ValueError:
        return None
    m = re.match(
        r"MATHEMATICAL (.*?) (?:CAPITAL |SMALL |DIGIT |NABLA|PARTIAL|EPSILON|THETA|KAPPA|PHI|RHO|PI)(.*)", nm
    )
    if not nm.startswith("MATHEMATICAL "):
        return None
    rest = nm[len("MATHEMATICAL ") :]
    for key, cmd in STY:
        if rest.startswith(key + " "):
            base = rest[len(key) + 1 :]
            ch = None
            m = re.match(r"(CAPITAL|SMALL) ([A-Z])$", base)
            if m:
                ch = m.group(2) if m.group(1) == "CAPITAL" else m.group(2).lower()
            m = re.match(r"DIGIT (\w+)$", base)
            if m:
                try:
                    ch = str("ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE".split().index(m.group(1)))
                except ValueError:
                    pass
            if ch is None:
                return None
            return cmd + "{" + ch + "}"
    return None
