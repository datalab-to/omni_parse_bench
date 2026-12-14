"""TeX math-span mark extraction for the reader, backed by the one KaTeX reader (`math/katexread.py`).

`LazyMathMarks` and `LazyMixedMarks` defer all TeX mark resolution until `Token.marks` is read.
"""

import functools
import html as _html
from typing import NamedTuple

from ...math import katexread
from . import markmap


def math_runs(body: str, base_fmt: frozenset[str] = frozenset()) -> list[tuple[str, frozenset[str]]] | None:
    """A simple maths span's body as `(text, marks)` runs from the cached KaTeX tree, or None when it
    holds no script/style or a construct this reads no further than."""
    if "<" in body or ">" in body:
        return None
    return katexread.to_mark_runs(_html.unescape(body), base_fmt, markmap.FROM_MATHS)


def strip_math_delims(src: str) -> str:
    if (src.startswith("$$") and src.endswith("$$")) or (
        src.startswith(("\\(", "\\[")) and src.endswith(("\\)", "\\]"))
    ):
        return src[2:-2]
    if src.startswith("$") and src.endswith("$") and len(src) >= 2:
        return src[1:-1]
    return src


@functools.lru_cache(maxsize=256)
def math_body_marks(
    body: str, target: str, base_fmt: frozenset[str], *, fallback_plain: bool = False
) -> tuple[frozenset[str], ...]:
    """Per-character format marks for `target` (length `len(target)`) from a LaTeX `body`."""
    if not target:
        return ()
    runs = math_runs(body, base_fmt)
    if runs is None:
        return (base_fmt if fallback_plain else frozenset(),) * len(target)
    m_chars: list[str] = []
    m_marks: list[frozenset[str]] = []
    for text, mk in runs:
        plain, fc = markmap.char_marks(text, mk, False, strip_overlays=True)
        for ch, cm in zip(plain, fc, strict=True):
            f = markmap.fold_chars(ch)
            if f:
                m_chars.append(f)
                m_marks.extend([cm] * len(f))
    m_flat = "".join(m_chars)
    out: list[frozenset[str]] = []
    j = 0
    for ch in target:
        if ch.isspace():
            out.append(base_fmt)
            continue
        fc_s = markmap.fold_chars(ch)
        if not fc_s:
            out.append(base_fmt)
            continue
        if m_flat.startswith(fc_s, j):
            out.append(m_marks[j])
            j += len(fc_s)
        else:
            k = m_flat.find(fc_s, j)
            if k >= 0:
                out.append(m_marks[k])
                j = k + len(fc_s)
            else:
                out.append(base_fmt)
    return tuple(out)


def math_token_marks(
    src: str, target: str, base_fmt: frozenset[str], in_code: bool, inert: bool
) -> tuple[frozenset[str], ...]:
    if not target:
        return ()
    if inert:
        return (frozenset(),) * len(target)
    if in_code:
        return (base_fmt,) * len(target)
    return math_body_marks(strip_math_delims(src), target, base_fmt, fallback_plain=True)


class LazyMathMarks(NamedTuple):
    """Deferred per-character marks for a math span, resolved on first access to `Token.marks`."""

    body_or_src: str
    target: str
    base_fmt: frozenset[str]
    in_code: bool
    inert: bool
    is_token_src: bool  # True for inline/delimited math (`math_token_marks`), False for raw `<math>` body

    def resolve(self) -> tuple[frozenset[str], ...]:
        if self.is_token_src:
            return math_token_marks(self.body_or_src, self.target, self.base_fmt, self.in_code, self.inert)
        if self.inert:
            return (frozenset(),) * len(self.target)
        return math_body_marks(self.body_or_src, self.target, self.base_fmt, fallback_plain=False)


class LazyMixedMarks(NamedTuple):
    """Deferred per-character marks for a token holding one or more `(LazyMathMarks, char_idx)` entries."""

    entries: tuple[object, ...]

    def resolve(self) -> tuple[frozenset[str], ...]:
        cache: dict[LazyMathMarks, tuple[frozenset[str], ...]] = {}
        out: list[frozenset[str]] = []
        for e in self.entries:
            if type(e) is frozenset:
                out.append(e)
            else:
                lazy, idx = e  # type: ignore[misc]
                got = cache.get(lazy)
                if got is None:
                    got = cache[lazy] = lazy.resolve()
                out.append(got[idx] if idx < len(got) else lazy.base_fmt)
        return tuple(out)
