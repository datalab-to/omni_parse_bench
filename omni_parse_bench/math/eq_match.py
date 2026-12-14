"""Whole-expression symbol-sequence matching and plain-text symbol tokenisation for equations.

Encodes canonical equation symbol tuples into private-use characters so whole-expression boundary checks
(numbers, signs, scripts, binary operators, postfix signs, CJK word edges, and `args.equiv`) run in one pass.
"""

import re

from omni_parse_bench.math import eq_symbols, tex_prepass
from omni_parse_bench.reading import fold, views
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    DASHES,
    MATH_ARROWS,
    MATH_BINARY_OPERATORS,
    MATH_INVISIBLES,
    MATH_PRIMES,
    OPERATORS,
    PER_MILLE,
    PERCENT_SIGNS,
    SIGNS,
)
from omni_parse_bench.reading.reader import charscripts

# Gap tokens between spans (never emitted by KaTeX).
SOFT, HARD, GAP, DISPLAY_END = "\0~", "\0#", "\0", "\0$"
WIDTH = {**{c: chr(c - 0xFEE0) for c in range(0xFF01, 0xFF5F)}, 0x3000: " "}

_POSTFIX = PERCENT_SIGNS + PER_MILLE
_OPS = frozenset(OPERATORS + MATH_ARROWS + ",;:") | {":=", "=:", eq_symbols.ROW}
_SPACED_DOTS = re.compile(r"\.(?:\s*\.){2,}")
_DASHES = str.maketrans(dict.fromkeys(DASHES, "-"))


def search(want: tuple[str, ...], hay: list[str], words: bool = False, exact: bool = False) -> bool:
    """Whether `hay` holds `want` as a whole expression across soft gaps (with `words`, not inside a word;
    with `exact`, `hay` holds nothing else)."""
    eq = views.EQUIV_CURRENT.get()
    if eq is not None:

        def mark(t):
            return "\x02" + t if isinstance(t, eq_symbols.Unit) else str(t)

        want, hay = tuple(map(mark, want)), [mark(t) for t in hay]
    seen_hay = set(hay)

    def same(w: str, h: str) -> bool:
        return w.lstrip("\x02") == h.lstrip("\x02") or (
            eq is not None
            and not w.startswith("\x02")
            and not h.startswith("\x02")
            and eq.math(w) == eq.math(h)
        )

    code: dict[str, str] = {}

    def enc(t):
        return re.escape(code.setdefault(t, chr(0xE000 + len(code))))

    def one(t: str, last: bool) -> str:
        alts = [enc(t)]
        if eq is not None and t[-1:].isalpha():
            alts += [enc(h) for h in sorted(seen_hay) if h != t and same(t, h)]
        if t in eq_symbols.PUNCT.values() and (t != "·" or last):
            alts.append(enc(GAP + t))
        if t == "·":
            alts.append(enc(eq_symbols.STOP))
        if t == eq_symbols.STOP:
            alts.append(enc("·"))
        if t in eq_symbols.PUNCT.values() and last:
            alts.append(f"(?={skip}{enc(DISPLAY_END)})")
        if t == eq_symbols.ROW:
            alts.append(enc(SOFT))
        return f"(?:{'|'.join(alts)})"

    if not (want := tuple(t for t in want if t != eq_symbols.SPACE)):
        return True
    skip = f"(?:{enc(SOFT)}|{enc(eq_symbols.SPACE)}|{enc(DISPLAY_END)})*"
    body = skip.join(one(t, i == len(want) - 1) for i, t in enumerate(want))
    text = "".join(enc(t) for t in hay)
    digits = "".join(c for t, c in code.items() if t.isdigit() or t == ".")
    signs = "".join(c for t, c in code.items() if t in SIGNS)
    operators = "".join(c for t, c in code.items() if not eq_symbols.operand(t))
    scripts = "".join(c for t, c in code.items() if t in ("^(", "_(", "'"))
    letters = "".join(
        c for t, c in code.items() if words and t[-1:].isalnum() and not t.startswith(GAP) and not _cjk(t)
    )
    points = "".join(c for t, c in code.items() if t in ("·", "."))
    binary = "".join(c for t, c in code.items() if t in MATH_BINARY_OPERATORS)
    percents = "".join(c for t, c in code.items() if t in _POSTFIX)
    blank = f"{enc(eq_symbols.SPACE)}*"
    stops = (
        "".join(
            c
            for t, c in code.items()
            if t in _OPS
            or t in (")", "]", "}", "|", "‖", HARD, SOFT, eq_symbols.SPACE, DISPLAY_END, eq_symbols.ROW)
            or t.startswith(GAP)
            or t in eq_symbols.PUNCT.values()
        )
        or "\uffff"
    )
    edges = [
        f"(?<![{letters}])" if want[0][-1:].isalnum() and letters else "",
        f"(?<![{digits}])" if want[0].isdigit() and digits else "",
        f"(?<![{digits}][{points}])" if want[0].isdigit() and digits and points else "",
        f"(?<![{operators}][{signs}])" if want[0] not in _OPS and signs and operators else "",
    ]
    ends = [
        f"(?![{letters}])" if want[-1][-1:].isalnum() and letters else "",
        f"(?![{digits}])" if want[-1].isdigit() and digits else "",
        f"(?![{points}][{digits}])" if _last_digit(want) and digits and points else "",
        f"(?![{scripts}])" if want[-1] not in _OPS and scripts else "",
        f"(?!{blank}[{binary}]{blank}[^{stops}])" if binary and eq_symbols.operand(want[-1]) else "",
        f"(?!{blank}[{percents}])"
        if percents and want[-1] not in _POSTFIX and eq_symbols.operand(want[-1])
        else "",
    ]
    if exact:
        return re.fullmatch(enc(HARD) + skip + body + skip + enc(HARD), text) is not None
    pattern = re.compile("".join(edges) + body + "".join(ends))
    sign_first = want[0] in MATH_BINARY_OPERATORS
    if not binary or not (sign_first or _operand_first(want)):
        return pattern.search(text) is not None
    operands = {c for t, c in code.items() if eq_symbols.operand(t)}
    blanks = {code[eq_symbols.SPACE]} if eq_symbols.SPACE in code else set()

    def operand_before(i: int) -> bool:
        while i and text[i - 1] in blanks:
            i -= 1
        return bool(i) and text[i - 1] in operands

    at = 0
    while (m := pattern.search(text, at)) is not None:
        i = m.start()
        if sign_first:
            joined = operand_before(i)
        else:
            while i and text[i - 1] in blanks:
                i -= 1
            joined = i >= 2 and text[i - 1] in binary and operand_before(i - 1)
        if not joined:
            return True
        at = m.start() + 1
    return False


def text_tokens(text: str, parts: dict[str, tuple[str, ...]]) -> list[str]:
    """Tokenise plain text (with PUA span placeholders in `parts`) into equation symbol tokens."""
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in parts:
            out += parts[ch]
        elif ch.isspace() or ch in MATH_INVISIBLES:
            if out and out[-1] != SOFT:
                out.append(SOFT)
        elif ch in tex_prepass.SCRIPTS:
            kind = tex_prepass.SCRIPTS[ch][0]
            j = i
            while (
                j < len(text) and text[j] in tex_prepass.SCRIPTS and tex_prepass.SCRIPTS[text[j]][0] == kind
            ):
                j += 1
            body = chars("".join(tex_prepass.SCRIPTS[c][1] for c in text[i:j]))
            out += [kind, *(eq_symbols.transpose(body) if kind == "^(" else body), ")"]
            i = j
            continue
        elif ch in "^_" and i + 1 < len(text) and not text[i + 1].isspace():
            signed = text[i + 1] in ARITHMETIC_SIGNS and text[i + 2 : i + 3].isalnum()
            j = text.find("}", i) + 1 if text[i + 1] == "{" else i + 2 + signed
            j = j or len(text)
            while (
                text[i + 1 + signed].isdigit()
                and j < len(text)
                and (text[j].isdigit() or text[j] == "." and text[j + 1 : j + 2].isdigit())
            ):
                j += 1
            body = chars(text[i + 1 : j].strip("{}"))
            out += [f"{ch}(", *(eq_symbols.transpose(body) if ch == "^" else body), ")"]
            i = j
            continue
        elif m := _SPACED_DOTS.match(text, i):
            out.append("⋯")
            i = m.end()
            continue
        elif ch in MATH_PRIMES:
            out += ["^(", "'", ")"]
        elif ch == ".":
            decimal = 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit()
            out.append("·" if decimal else GAP + "·")
        else:
            out += chars(ch)
        i += 1
    return out


def big_operators(xs: list[str]) -> list[str]:
    """Normalise plain-text big operators with scripts to match rendered math (`_operator_base`)."""
    out = list(xs)
    for i, x in enumerate(xs):
        if i + 1 >= len(xs) or xs[i + 1] not in ("^(", "_("):
            continue
        if x in eq_symbols.BIG_OPERATORS:
            out[i] = eq_symbols.BIG_OPERATORS[x]
        elif x in ("∑", "∏"):
            depth, j = 0, i + 1
            while j < len(xs):
                depth += {"^(": 1, "_(": 1, ")": -1}.get(xs[j], 0)
                if not depth:
                    break
                j += 1
            if any(t in eq_symbols.LIMIT_RELATIONS for t in xs[i + 2 : j]):
                out[i] = {"∑": "Σ", "∏": "Π"}[x]
    return out


def chars(s: str) -> list[str]:
    """Normalise a plain-text character run into equation symbol tokens."""
    # Replace `…` before NFKC, which would otherwise expand it to three full stops.
    s = fold.nfkc(s.replace("…", "⋯"))
    s = s.translate(eq_symbols.ALIASES).translate(eq_symbols.MATH_ALIASES).translate(_DASHES)
    s = "".join(ch for ch in s if not ch.isspace() and ch not in MATH_INVISIBLES)
    xs = [
        ch if ch != "." else "·" if s[i - 1 : i].isdigit() and s[i + 1 : i + 2].isdigit() else GAP + "·"
        for i, ch in enumerate(s)
    ]
    return eq_symbols.brackets(eq_symbols.bars(xs))


def _cjk(t: str) -> bool:
    return len(t) == 1 and charscripts.script_class(t) in (charscripts.CHARACTER, charscripts.HANGUL)


def _operand_first(want: tuple[str, ...]) -> bool:
    first = want[0] if want else GAP
    return first not in _OPS and first not in (")", "]", "}") and not first.startswith(GAP)


def _last_digit(want: tuple[str, ...]) -> bool:
    end = len(want)
    while end and want[end - 1] == ")":
        end -= 1
    return end > 0 and want[end - 1].isdigit()
