"""Pure-string TeX source pre-passes run before KaTeX rendering.

Handles nesting-depth guards, Unicode root/script normalization, array column-spacing removal,
prime folding, and space preservation.
"""

from omni_parse_bench.reading.classes import (
    ARRAY_ENVIRONMENTS,
    KERN_UNITS,
    ROOT_DEGREE,
    SCRIPT_GLYPH_FORMS,
    SPACING_COMMANDS,
    SPACING_SYMBOLS,
    TEX_BRACES,
    TEX_NESTING_CLOSERS,
    TEX_NESTING_OPENERS,
    TEXT_MODE_COMMANDS,
    TEX_ESCAPE,
    TEX_OPEN,
    TEX_CLOSE,
    TEX_OPTION_OPEN,
    TEX_OPTION_CLOSE,
    TEX_TIE,
    TEX_STAR,
    TEX_BEGIN,
    TEX_HSPACE,
    TEX_KERN,
    ROOT_GROUP_OPEN,
    ROOT_GROUP_CLOSE,
    DECIMAL_POINT,
    KERN_SIGN_CHARS,
    ARRAY_INSERT_MARKS,
)
from omni_parse_bench.reading.caps import MAX_NESTING
from omni_parse_bench.reading import ucd

_ESCAPED_STEP = 2
_VERTICAL_ALIGN_SPAN = 2
_VERTICAL_ALIGN_ADVANCE = 3
_ALL_TEXT_MODE_CMDS = frozenset(TEX_ESCAPE + name for name in TEXT_MODE_COMMANDS)


def _group_change(tex: str, i: int) -> tuple[int, int]:
    """The change of depth and the width of the group mark at `tex[i]` (`{`, `}`, `\\left`, `\\end`...)."""
    c = tex[i]
    if c in TEX_BRACES:
        return (1 if c == TEX_OPEN else -1), 1
    if c == TEX_ESCAPE and i + 1 < len(tex):
        if tex[i + 1] in TEX_BRACES:
            return 0, _ESCAPED_STEP  # (an escaped brace is a mark, not a group)
        for names, change in ((TEX_NESTING_OPENERS, 1), (TEX_NESTING_CLOSERS, -1)):
            for name in names:
                end = i + 1 + len(name)
                if tex.startswith(name, i + 1) and not (end < len(tex) and ucd.isalpha(tex[end])):
                    return change, end - i
    return 0, 1


def too_deep(tex: str) -> bool:
    """Whether `tex` nests groups (`{`, `\\left`, `\\begin`) deeper than `MAX_NESTING`: a scan, no rewrite."""
    depth, i = 0, 0
    while i < len(tex):
        change, width = _group_change(tex, i)
        depth += change
        if depth > MAX_NESTING:
            return True
        i += width
    return False


def _script_kind(ch: str) -> str:
    """The script group (`^` or `_`) a Unicode script glyph writes."""
    kind, _ = SCRIPT_GLYPH_FORMS[ch]
    return kind


def unicode_forms(tex: str) -> str:
    r"""`tex` with a Unicode root written as `\sqrt` and a run of Unicode scripts as one script group
    (`√x` is `\sqrt{x}`, `∑ᵢ₌₁ⁿ xᵢ` is `\sum_{i=1}^{n} x_i`); the big operators are macros of the
    renderer."""
    out, i, n = [], 0, len(tex)
    while i < n:
        ch = tex[i]
        if ch in SCRIPT_GLYPH_FORMS:
            kind, j = _script_kind(ch), i
            while j < n and tex[j] in SCRIPT_GLYPH_FORMS and _script_kind(tex[j]) == kind:
                j += 1
            forms = "".join(form for _, form in map(SCRIPT_GLYPH_FORMS.__getitem__, tex[i:j]))
            out.append(f"{kind}{{{forms}}}")
            i = j
        elif ch in ROOT_DEGREE and (operand := _root_operand(tex, i + 1)) is not None:
            operand_text, operand_end = operand
            out.append(f"\\sqrt{ROOT_DEGREE[ch]}{{{operand_text}}}")
            i = operand_end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _root_operand(tex: str, start: int) -> tuple[str, int] | None:
    """The operand a root sign takes after blanks, and where it ends: a group of brackets with no bracket in
    it, or a run of letters and digits with an optional decimal part."""
    n = len(tex)
    i = start
    while i < n and ucd.isspace(tex[i]):
        i += 1
    if i < n and tex[i] == ROOT_GROUP_OPEN:
        close = tex.find(ROOT_GROUP_CLOSE, i + 1)
        if close >= 0 and ROOT_GROUP_OPEN not in tex[i + 1 : close]:
            return tex[i + 1 : close], close + 1
        return None
    j = i
    while j < n and (ucd.isalpha(tex[j]) or ucd.isdigit(tex[j])):
        j += 1
    if j == i:
        return None
    if j + 1 < n and tex[j] == DECIMAL_POINT and ucd.isdigit(tex[j + 1]):
        j += 1
        while j < n and ucd.isdigit(tex[j]):
            j += 1
    return tex[i:j], j


def _only_spacing(group: str) -> bool:
    """Whether a column insert's group sets only space: blanks, `~`, the spacing commands, `\\hspace{..}` and
    `\\kern 3pt`."""
    i, n = 0, len(group)
    while i < n:
        ch = group[i]
        if ucd.isspace(ch) or ch == TEX_TIE:
            i += 1
        elif ch != TEX_ESCAPE:
            return False
        elif i + 1 < n and group[i + 1] in SPACING_SYMBOLS:
            i += 2
        else:
            cmd, j = scan_command(group, i)
            name = cmd[1:]
            if name in SPACING_COMMANDS:
                i = j
            elif name == TEX_HSPACE:
                j += j < n and group[j] == TEX_STAR
                while j < n and ucd.isspace(group[j]):
                    j += 1
                if j >= n or group[j] != TEX_OPEN:
                    return False
                close = group.find(TEX_CLOSE, j)
                if close < 0 or TEX_OPEN in group[j + 1 : close]:
                    return False
                i = close + 1
            elif name == TEX_KERN:
                while j < n and (ucd.isspace(group[j]) or group[j] in KERN_SIGN_CHARS):
                    j += 1
                while j < n and (ucd.isdigit(group[j]) or group[j] == DECIMAL_POINT):
                    j += 1
                while j < n and ucd.isspace(group[j]):
                    j += 1
                unit = next((u for u in KERN_UNITS if group.startswith(u, j)), None)
                if unit is None:
                    return False
                i = j + len(unit)
            else:
                return False
    return True


def without_column_spacing(tex: str) -> str:
    """`tex` without the inserts of an array's column spec that set only space (`l@{\\qquad}r`): KaTeX does
    not read `@` and `!` in a spec, and such an insert draws no column of its own."""
    if not any(m in tex for m in ARRAY_INSERT_MARKS):
        return tex
    out, i, pos = [], 0, 0
    while (b := tex.find(TEX_BEGIN, pos)) >= 0:
        pos = k = b + len(TEX_BEGIN)
        while k < len(tex) and ucd.isspace(tex[k]):
            k += 1
        close = tex.find(TEX_CLOSE, k)
        if k >= len(tex) or tex[k] != TEX_OPEN or close < 0:
            continue
        if tex[k + 1 : close].rstrip(TEX_STAR) not in ARRAY_ENVIRONMENTS:
            continue
        k = close + 1
        while k < len(tex) and ucd.isspace(tex[k]):
            k += 1
        if (
            k + _VERTICAL_ALIGN_SPAN < len(tex)
            and tex[k] == TEX_OPTION_OPEN
            and tex[k + _VERTICAL_ALIGN_SPAN] == TEX_OPTION_CLOSE
        ):  # (`[t]`, the vertical alignment)
            k += _VERTICAL_ALIGN_ADVANCE
            while k < len(tex) and ucd.isspace(tex[k]):
                k += 1
        if k >= len(tex) or tex[k] != TEX_OPEN:
            continue
        end, depth = scan_braced(tex, k + 1)
        spec, kept, j = tex[k + 1 : end - 1], [], 0
        while j < len(spec):
            if spec[j] in ARRAY_INSERT_MARKS and spec[j + 1 : j + _ESCAPED_STEP] == TEX_OPEN:
                e, inner = scan_braced(spec, j + _ESCAPED_STEP)
                if not (inner == 0 and _only_spacing(spec[j + _ESCAPED_STEP : e - 1])):
                    kept.append(spec[j:e])
                j = e
            else:
                kept.append(spec[j])
                j += 1
        out.append(tex[i : k + 1] + "".join(kept) + (TEX_CLOSE if depth == 0 else ""))
        i = pos = end
    return "".join(out) + tex[i:]


def scan_command(tex: str, i: int) -> tuple[str, int]:
    """Scan a TeX command starting at `tex[i] == '\\\\'`, returning `(cmd, end_index)`."""
    n = len(tex)
    j = min(i + _ESCAPED_STEP, n)
    if i + 1 < n and ucd.isalpha(tex[i + 1]):
        while j < n and ucd.isalpha(tex[j]):
            j += 1
    return tex[i:j], j


def scan_braced(tex: str, start: int) -> tuple[int, int]:
    """Where the `{...}` group opened just before `start` ends (index after `}`) and remaining depth (0
    when balanced)."""
    depth, j, n = 1, start, len(tex)
    while j < n and depth:
        c = tex[j]
        if c == TEX_ESCAPE and j + 1 < n:
            j += 2
            continue
        depth += (c == TEX_OPEN) - (c == TEX_CLOSE)
        j += 1
    return j, depth
