"""`args.equiv`: the equivalent characters a test declares for itself (1.10.0).

    "args": {"content": {"text": "Iune", "max_diffs": 0}, "equiv": [["I", "J"], ["v", "\\nu"]]}

A declaration is a list of classes, each a list of at least two spellings of one ordinary letter: one
grapheme, or one KaTeX symbol command that renders as one symbol (`\\nu` is `ν`). A class may instead hold
single punctuation marks (1.11.1: `"equiv": [["·", "."]]`, a medieval punctus and a full stop), one grapheme
each; a class is all letters or all punctuation, and a mixed one is a load error that names the test and the
class. It is one law: *equality of two eligible atoms is equality of their class representatives*. An
eligible atom is an ordinary letter of a text (a letter of a Word token), a single punctuation token of a
text (one grapheme: a Sym token that is a punctuation mark and no sign, dash, bracket, quote, connector,
percent, footnote mark or separator of a number), or a single letter-like symbol of an equation (a letter
class only), after the roles are classified and the point's own fold is applied. A punctuation mark never
equals a letter or a space, and without a declaration nothing moves (`l·l`, a product, a list dot stay
`·`). A member may also be matched inside a grapheme cluster
(Khmer `ឡ` and `ទ្ប` render alike, and a following vowel sign joins the cluster): before two atoms are
compared, each atom's string has every class member occurring in it replaced by its class representative,
longest members first (`Equiv.atom`). Nothing else moves: not a Quantity, a unit, a Sign, a digit, a Mark,
a script, a separator or the structure of an equation, nor a source offset, a token edge, a budget or a
witness.

The declaration is read where the test is loaded (`parse`, `load`: an error names the test and the class),
and applied while the test runs, in the test-local context `using` sets: the chain's cells
(`cell_build.words`), the equation's symbols (`math.katexread`), and the cell cache of `table_cell`
ask for `current()` / `key()`. It is gold-controlled and never derived from an output.
"""

import contextlib
import contextvars
import dataclasses
import functools
import json
import unicodedata2 as unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

import regex

from omni_parse_bench.reading.classes import LOOKALIKE_MARKS, is_category

from ..math import katexread
from ..reading import fold, ucd
from ..reading.classes import (
    FOOTNOTE_MARKS,
    GREEK_SIGMA,
    PER_MILLE,
    PER_TEN_THOUSAND,
    PERCENT_SIGNS,
)
from ..reading.reader import QTY, SYM, WORD
from .core import CASED, WORDS, read_gold

EQUIV_CURRENT: contextvars.ContextVar[Any] = contextvars.ContextVar("opb_equiv", default=None)

POINTS = (CASED, WORDS)
FIELD = "equiv"
DISTINCT_FIELD = "distinct"
# The test types that take the field; every other refuses it at load.
TYPES = ("present", "absent", "order", "repeat", "table_cell")
# the marks a class of look-alikes may hold, as characters (`LOOKALIKE_MARKS` also names them by command)
_LOOKALIKE_CHARS = frozenset(m for m in LOOKALIKE_MARKS if len(m) == 1)
# Punctuation a class may hold: one grapheme of category Po (dashes, brackets, quotes and connectors are
# Pd, Ps, Pe, Pi, Pf and Pc), less the marks that carry a role of their own: a percent or per mille sign, a
# footnote mark, a number sign.
_PROTECTED_PUNCT = frozenset(PERCENT_SIGNS + PER_MILLE + PER_TEN_THOUSAND + FOOTNOTE_MARKS)
# the fonts a declaration names a letter in, as `style:letter`
_STYLES = ("fraktur", "script", "double-struck")


@dataclasses.dataclass(frozen=True)
class Equiv:
    """A validated declaration, normalized: its classes of resolved symbols, sorted. Equal declarations are
    equal values whatever the order of their classes and members; it is the key of every cache that reads
    it."""

    classes: tuple[tuple[str, ...], ...]
    _maps: Mapping[str, Mapping[str, str]] = dataclasses.field(
        compare=False,
        repr=False,
        default_factory=dict,
    )
    _math: Mapping[str, str] = dataclasses.field(compare=False, repr=False, default_factory=dict)
    _inside: Mapping[str, Any] = dataclasses.field(compare=False, repr=False, default_factory=dict)

    def rep(self, point: str, sym: str) -> str:
        """The class representative of the atom `sym` as the point reads it (itself when it is in no
        class)."""
        return self._maps.get(point, {}).get(sym, sym)

    def atom(self, point: str, sym: str) -> str:
        """`sym`, one atom (a grapheme cluster of a Word) as the point reads it, with every class member that
        occurs in it replaced by its representative, longest members first. A member is matched inside the
        cluster too (Khmer `ឡា` is `ទ្បា` under `ឡ` = `ទ្ប`); the replacement is one pass, so a
        representative is never replaced again. An atom that holds no member is itself."""
        pat = self._inside.get(point)
        if pat is None:
            return sym
        table = self._maps[point]
        return pat.sub(lambda m: table[m.group()], sym)

    def members(self, point: str) -> frozenset[str]:
        """The class members the point's table maps (the representatives included)."""
        table = self._maps.get(point, {})
        return frozenset(table) | frozenset(table.values())

    def math(self, token: str) -> str:
        """The class representative of an equation's token: a single letter-like symbol, with its font kept
        (`fraktur:I`). Any other token (structure, digits, signs, operators) is itself."""
        if not self._math:
            return token
        style, sep, letter = token.rpartition(":")
        if sep and style in _STYLES:
            return f"{style}:{self._math.get(letter, letter)}"
        return self._math.get(token, token)


class Mapped(str):
    """The symbol of a cell whose ordinary letter `args.equiv` mapped: equal to its class representative as
    any string, and carrying the letter as the page wrote it (`orig`), which a cell of another role is
    compared with. It is made only while a declaration is in force, so a cell is a plain string without
    one."""

    orig: str

    def __new__(cls, rep: str, orig: str) -> "Mapped":
        self = super().__new__(cls, rep)
        self.orig = orig
        return self


def spelled(sym: str) -> str:
    """The symbol as the page wrote it: before `args.equiv` mapped it, when it did."""
    return sym.orig if isinstance(sym, Mapped) else sym


def current() -> Equiv | None:
    """The declaration of the test that is running, or None."""
    return EQUIV_CURRENT.get()


def key() -> tuple | None:
    """What a cache that reads the declaration is keyed by."""
    e = EQUIV_CURRENT.get()
    d = fold.DISTINCT_CURRENT.get()
    if e is None and not d:
        return None
    return (None if e is None else e.classes, d)


@contextlib.contextmanager
def using(eq: Equiv | None, distinct: frozenset[str] = frozenset()) -> Iterator[None]:
    """Reads every comparison inside the block under `eq` and `distinct` (or under none)."""
    token = EQUIV_CURRENT.set(eq)
    dtoken = fold.DISTINCT_CURRENT.set(distinct)
    try:
        yield
    finally:
        fold.DISTINCT_CURRENT.reset(dtoken)
        EQUIV_CURRENT.reset(token)


# ----------------------------------------------------------- the declaration


def parse(where: str, decl: Any) -> Equiv:
    """The declaration as a normalized `Equiv`, or a `ValueError` that names the test (`where`) and the class.
    It does not ask whether the test uses the classes (`load` does)."""
    _validate_equiv_shape(where, decl)
    return _parse(where, _frozen(decl))


def _validate_equiv_shape(where: str, decl: Any) -> None:
    """The declaration's shape, before anything is frozen or cached: a list of classes, each a list of
    strings. A malformed one (a dict, a number, a nested list as a member) is a load error naming the test
    and the class."""
    if isinstance(decl, str) or not isinstance(decl, list):
        raise ValueError(f"{where}: equiv is a list of classes, each a list of members, not {decl!r:.80}")
    if not decl:
        raise ValueError(f"{where}: equiv must be a non-empty list of classes")
    for cls in decl:
        if isinstance(cls, str) or not isinstance(cls, list) or not all(isinstance(m, str) for m in cls):
            raise ValueError(
                f"{where}: equiv class {cls!r:.80}: a class is a list of members (strings), each one letter"
            )


@functools.lru_cache(maxsize=512)
def _parse(where: str, decl: tuple[tuple[str, ...], ...]) -> Equiv:
    classes: list[tuple[str, ...]] = []
    spelled: dict[tuple[str, ...], list] = {}
    for cls in decl:
        if len(cls) < 2:
            raise ValueError(f"{where}: equiv class {list(cls)!r} needs at least two members")
        resolved = [_resolve(where, cls, m) for m in cls]
        if len({_letter(s) for s in resolved}) > 1:
            raise ValueError(
                f"{where}: equiv class {list(cls)!r} mixes letters and punctuation: a class is "
                "all ordinary letters or all punctuation marks"
            )
        if len(set(resolved)) != len(resolved):
            raise ValueError(
                f"{where}: equiv class {list(cls)!r}: its members must be distinct symbols "
                f"(a duplicate, or two spellings of one symbol, resolve to {resolved!r})"
            )
        classes.append(tuple(sorted(resolved)))
        spelled[classes[-1]] = list(cls)
    seen: dict[str, int] = {}
    for n, cls in enumerate(classes):
        for s in cls:
            if s in seen and seen[s] != n:
                raise ValueError(
                    f"{where}: equiv classes {spelled[classes[seen[s]]]!r} and "
                    f"{spelled[cls]!r} overlap in {s!r}; classes are disjoint"
                )
            seen[s] = n
    maps = {pt: _point_map(where, classes, spelled, pt) for pt in POINTS}
    math = {s: min(cls) for cls in classes if _letter(cls[0]) for s in cls}
    inside = {
        pt: regex.compile("|".join(regex.escape(m) for m in sorted(mp, key=lambda m: (-len(m), m))))
        for pt, mp in maps.items()
        if mp
    }
    return Equiv(tuple(sorted(classes)), maps, math, inside)


def _frozen(v: Any) -> Any:
    return tuple(_frozen(x) for x in v) if isinstance(v, list) else v


def _resolve(where: str, cls: tuple[str, ...], member: str) -> str:
    """The one symbol a member is: itself when one grapheme cluster, or what a KaTeX symbol command
    renders."""
    label = f"{where}: equiv class {list(cls)!r}: member {member!r}"
    if not member:
        raise ValueError(f"{label} is empty")
    if member.startswith("\\"):
        got = _command(member)
        if got is None:
            raise ValueError(
                f"{label} is an unknown KaTeX command (a member is one symbol command, like \\nu)"
            )
        if got is False:
            raise ValueError(
                f"{label} is not one symbol: a member is one letter, or one command that "
                "renders as one letter, never a structure, a font or several symbols"
            )
        sym = got
    else:
        if len(ucd.clusters(member)) != 1:
            raise ValueError(
                f"{label} is not one grapheme: a member is one letter, or one KaTeX symbol command"
            )
        sym = member
    if not _letter(sym) and not punctuation(sym):
        raise ValueError(
            f"{label} is not an ordinary letter or a punctuation mark: digits, signs, dashes, "
            "currency, separators, whitespace, format characters, brackets, quotes, "
            "footnote and percent marks and script markers are protected"
        )
    return sym


def _command(member: str) -> str | bool | None:
    """The symbol a KaTeX command renders as; False when it renders as anything but one symbol, None when
    KaTeX does not know it."""
    if not regex.fullmatch(r"\\[A-Za-z]+", member):
        return False
    got = katexread.symbols(member, False)
    if got is None:
        # a command that needs arguments (`\frac`, `\mathfrak`) is known but no symbol; a stranger is unknown
        if any(katexread.symbols(member + "{x}" * n, False) is not None for n in (1, 2)):
            return False
        return None
    if got == tuple(member):
        return None
    if len(got) != 1 or ":" in got[0] and len(got[0]) > 1 or len(ucd.clusters(got[0])) != 1:
        return False
    return got[0]


def _letter(sym: str) -> bool:
    """Whether `sym` is one ordinary letter: one cluster that starts with a letter and holds only letters and
    combining marks (`é`, and the Khmer conjunct `ទ្ប`, whose subscript sign is a mark): the domain of the
    field."""
    cs = ucd.clusters(sym)
    return (
        len(cs) == 1
        and unicodedata.category(cs[0][0]).startswith("L")
        and all(unicodedata.category(c)[0] in "LM" for c in cs[0][1:])
    )


def punctuation(sym: str) -> bool:
    """Whether `sym` is one punctuation mark a class may hold: one grapheme of Unicode category Po that
    carries no role of its own (not a percent sign, a footnote mark or a number sign), or one of the
    look-alike marks `LOOKALIKE_MARKS` names (the product dots)."""
    if len(sym) != 1 or sym in _PROTECTED_PUNCT:
        return False
    return is_category(sym, "Po") or sym in _LOOKALIKE_CHARS


def _level(sym: str, point: str) -> str:
    """What the point's own fold makes of the letter `sym`: the reader's fold at Text and Cased, with the
    case of a word folded at Words (`fold.fold_case`,
    laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased),
    as `chain.cells` reads a letter of a Word token."""
    folded = fold.fold_gap(sym, line_start=True, keep_forms=True).strip()
    if point == WORDS:
        folded = "".join(fold.fold_case(c) for c in ucd.clusters(folded))
        folded = GREEK_SIGMA if folded == ucd.GREEK_FINAL_SIGMA else folded
    return folded


def _point_map(
    where: str, classes: Sequence[tuple[str, ...]], spelled: Mapping[tuple[str, ...], list], point: str
) -> dict[str, str]:
    """The composed map at one point: each member as the point reads it, to the class's representative (the
    least of its normalized members). A class the point's fold already makes one symbol is redundant, and two
    classes the fold makes meet are one class in disguise: both are refused, never merged."""
    out: dict[str, str] = {}
    owner: dict[str, tuple[str, ...]] = {}
    for cls in classes:
        norm = {m: _level(m, point) for m in cls}
        for m, n in norm.items():
            if len(ucd.clusters(n)) != 1:
                raise ValueError(
                    f"{where}: equiv class {spelled[cls]!r}: {m!r} is not one symbol at {point} "
                    f"(its fold is {n!r}), so the map would move a boundary"
                )
            if _level(n, point) != n:
                raise ValueError(
                    f"{where}: equiv class {spelled[cls]!r}: the {point} fold of {m!r} is not "
                    "closed (folding it again moves it)"
                )
        members = set(norm.values())
        if len(members) < 2:
            raise ValueError(
                f"{where}: equiv class {spelled[cls]!r} is redundant at {point}: the built-in "
                f"fold already makes its members one symbol, {min(members)!r}"
            )
        rep = min(members)
        for n in members:
            if n in owner and owner[n] != cls:
                raise ValueError(
                    f"{where}: equiv classes {spelled[owner[n]]!r} and {spelled[cls]!r} collide "
                    f"after the {point} fold (case folding): both hold {n!r}"
                )
            owner[n] = cls
            out[n] = rep
    return out


# ----------------------------------------------------------- the test's own use


def eligible(args: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """The texts and the equations a test's args claim or locate by, as the gold states them."""
    texts: list[str] = []
    latex: list[str] = []
    for role, a in args.items():
        if role == FIELD:
            continue
        for x in a if isinstance(a, list) else [a]:
            if isinstance(x, dict) and isinstance(x.get("text"), str):
                texts.append(x["text"])
            elif isinstance(x, dict) and isinstance(x.get("latex"), str):
                latex.append(x["latex"])
    return texts, latex


def load(where: str, test_type: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Equiv | None:
    """The declaration of a test's args, checked against the test: `None` when it has none. It refuses the
    types that do not take the field, and a class none of whose members occurs in an eligible claim or
    locator."""
    if FIELD not in args:
        return None
    if test_type not in TYPES:
        raise ValueError(
            f"{where}: equiv is an arg of {', '.join(TYPES)} only, not of {test_type} (its "
            "format, layout and page tests have no per-test equivalence)"
        )
    eq = parse(where, args[FIELD])
    texts, latex = eligible(args)
    atoms = {pt: _atoms(texts, pt) for pt in POINTS}
    symbols = _math_atoms(latex)
    for cls in eq.classes:
        if not any(
            any(_level(m, pt) in a for a in atoms[pt]) or (m in symbols and _letter(m))
            for m in cls
            for pt in POINTS
        ):
            raise ValueError(
                f"{where}: equiv class {list(cls)!r} does not occur in the test's text or "
                "equation claims: no member is an ordinary letter or a punctuation mark of one "
                "of them"
            )
    return eq


def _atoms(texts: Iterable[str], point: str) -> set[str]:
    """The ordinary letters of the texts' Word tokens, as the point reads them."""
    out: set[str] = set()
    for text in texts:
        for t in read_gold(text):
            if t.cls == WORD:
                out.update(_level(c, point) for c in ucd.clusters(t.text))
            elif t.cls == SYM and punctuation(t.text):
                out.add(_level(t.text, point))
            elif t.cls == QTY:
                for ch in t.text:
                    if punctuation(ch):
                        out.add(_level(ch, point))
    return out


def _math_atoms(latex: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for tex in latex:
        for tok in katexread.symbols(tex, True) or ():
            out.add(tok)
            base = unicodedata.normalize("NFKC", tok)
            if base != tok and len(base) == 1:
                out.add(base)  # (a letter of a maths alphabet: its plain letter is the one a class names)
    return out


@functools.lru_cache(maxsize=512)
def _of(decl_json: str) -> Equiv:
    return parse("equiv", json.loads(decl_json))


def load_distinct(
    where: str, test_type: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> frozenset[str]:
    """Validate per-test `args.distinct`: non-empty list of distinct single characters kept exact for this
    test only (disjoint from `args.equiv`)."""
    if DISTINCT_FIELD not in args:
        return frozenset()
    if test_type not in TYPES:
        raise ValueError(f"{where}: distinct is an arg of {', '.join(TYPES)} only, not of {test_type}")
    decl = args[DISTINCT_FIELD]
    if not isinstance(decl, (list, tuple)) or not decl:
        raise ValueError(f"{where}: distinct must be a non-empty list of single characters")
    seen: list[str] = []
    for ch in decl:
        if not isinstance(ch, str) or len(ch) != 1:
            raise ValueError(f"{where}: distinct entries must be single characters, not {ch!r}")
        if ch in seen:
            raise ValueError(f"{where}: distinct repeats {ch!r}")
        seen.append(ch)
    out = frozenset(seen)
    if FIELD in args:
        eq_members = {
            m for cls in args[FIELD] if isinstance(cls, (list, tuple)) for m in cls if isinstance(m, str)
        }
        overlap = sorted(out & eq_members)
        if overlap:
            raise ValueError(f"{where}: distinct overlaps with equiv on {overlap!r}")
    return out


def distinct_of(decl: Any) -> frozenset[str]:
    """The `frozenset` of a loaded test's `args.distinct` (checked at load), or empty."""
    return frozenset(decl) if decl else frozenset()


def of(decl: Any) -> Equiv | None:
    """The `Equiv` of a loaded test's declaration (checked at load), or None."""
    return None if decl is None else _of(json.dumps(decl))
