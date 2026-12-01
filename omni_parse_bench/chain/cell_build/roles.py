"""Roles in the chain's cells: whether a stretch is glued text, code or a currency, how a blank changes role,
and the reading of a unit word that tells two roles apart.
"""

from __future__ import annotations

import functools
import unicodedata

import regex

from omni_parse_bench.math import quantity
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import qtyscan
from omni_parse_bench.reading.reader import charscripts
from omni_parse_bench.chain.core import _read_gold, reader_rules
from omni_parse_bench.reading.reader import BREAK, QTY, SPACE, SYM, WORD, Token
from omni_parse_bench.chain.cell_build.units import _split_currency


def _glued_text(tokens: list[Token], i: int, step: int) -> str:
    """The text of the tokens glued (no gap) to `tokens[i]`, running from it away in direction `step`, as
    written."""
    run = [tokens[i]]
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (WORD, SYM, QTY):
        a, b = (tokens[j], run[-1]) if step < 0 else (run[-1], tokens[j])
        if a.end != b.start:
            break
        run.append(tokens[j])
        j += step
    return "".join(t.text for t in (reversed(run) if step < 0 else run))


def _is_code_at(tokens: list[Token], i: int, step: int) -> bool:
    """Whether the run of glued tokens at the edge `tokens[i]` (looking in `step`) is one Code (spec 2.4:
    `A-12b`, `4K`)."""
    if tokens[i].cls not in (WORD, QTY):
        return False
    text = _glued_text(tokens, i, step)
    if step < 0 and text[:1] and unicodedata.category(text[0]) == "Sc":
        # v1.5k Q5: a currency sign before a Code (`€0x1F`) is a structured quantity, its Code still a Code
        text = text[1:]
    return _is_code_text(text, reader_rules())


@functools.lru_cache(maxsize=65536)
# the glued text under the rule state, asked again by every cell pass (`rules` keys the cache)
def _is_code_text(text: str, rules: frozenset[str]) -> bool:
    found = quantity.code_at(text, 0, charscripts._code_cluster)
    return (
        found is not None
        and found[0] == len(text)
        and (reader._IDENTIFIER.fullmatch(text) is not None or any(ch in text for ch in "-_\u00b7/"))
    )  # `Figure 2b` is no Code: a Code has a separator (U8) or is a pinned identifier


def _is_currency(t: Token) -> bool:
    if t.cls != QTY:
        return False
    lead = _split_currency(t.canon)
    return lead is not None and lead[0].strip("+-\u2212\u00b1") in quantity.ISO4217


def _unlisted_chain(tokens: list[Token], i: int) -> bool:
    """Whether the word at `i` starts a glued slash or dot chain that is no listed compound unit (`A/B`)."""
    text = _glued_text(tokens, i, 1)
    return any(ch in text for ch in "/\u00b7") and text not in quantity.COMPOUNDS


def _unit_word_text(text: str) -> bool:
    return (
        quantity.identity(text, fold=True) is not None
        or quantity.reserved(text)
        or text in reader.QTY_SUFFIX
        or text in qtyscan._CJK_MAGNITUDES_SPACED
    )


def _norm_read(text: str, rules: frozenset[str] | None = None) -> list[tuple[str, str]]:
    """The tokens of `text` as (class, canon without blanks), a number and the unit word after it as one
    quantity (`12 V` and `12V` are the one value read two ways, spec D2/Q9 candidates)."""
    out: list[tuple[str, str]] = []
    for t in _read_gold(text, reader_rules() if rules is None else rules):
        if t.cls in (SPACE, BREAK):
            continue
        canon = regex.sub(r"[ \u00a0\u202f\u2009]", "", t.canon)
        if out and out[-1][0] == QTY and t.cls == WORD and _unit_word_text(t.text):
            out[-1] = (QTY, out[-1][1] + canon)
        else:
            out.append((t.cls, canon))
    return out


def _role_change(tokens: list[Token], i: int) -> bool:
    """Spec v1.5n-J: deleting the gold space at `i` is free only if re-reading the glued text gives the same
    tokens with the same roles (`5m 2` glued is a unit with an exponent, `0x1F 2` a longer Code, `5 xy` a
    Word). Checked for a space after a token that holds a digit; a number glued to a listed unit, the blank of
    a digit group is no deletion."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    unit_before = (
        prev.cls == WORD and nxt.cls == QTY and nxt.canon[:1].isdigit() and _unit_word_text(prev.text)
    )  # `5 s 2`: the unit and the digits after it
    if not (any(ch.isdigit() for ch in prev.text) or unit_before) or nxt.cls not in (WORD, QTY):
        return False
    if (
        nxt.cls == QTY and regex.match(r"\d{3}(?![\d.,])", nxt.canon)
        and regex.search(r"(?<!\d)\d{1,3}$", prev.text)
    ):
        return False  # the blank of a digit group (`.5m 1 000`)
    right = _glued_text(tokens, i + 1, 1)
    left = _glued_text(tokens, i - 1, -1)
    return _roles_differ(left, right, reader_rules())


@functools.lru_cache(maxsize=65536)
def _roles_differ(left: str, right: str, rules: frozenset[str]) -> bool:
    """The glued re-reading of one gap, once per pair of neighbours: `cells` runs once per cell pass (each
    claim, each point, the page and the gold), always over the same gaps, and each reading is a full
    tokenize."""
    return _norm_read(left + " " + right, rules) != _norm_read(left + right, rules)


def _merge_role(tokens: list[Token], i: int) -> bool:
    """Spec v1.5k Q4: whether deleting the space between `prev` and `nxt` merges a word into a Currency or a
    Code (or a Code into a word): `the USD .5` / `theUSD .5`, `4K USD` / `4KUSD`, `A-12b price` /
    `A-12bprice`."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    code_before = _is_code_at(tokens, i - 1, -1)
    # v1.5n N3: an unspaced-script letter (Han, Kana, Thai, ...) is its own cell and never glues into a Code
    word_before = prev.cls == WORD and reader.script_class(prev.text[-1:]) == reader.SPACED
    word_after = nxt.cls == WORD and reader.script_class(nxt.text[:1]) == reader.SPACED
    if prev.cls == QTY and prev.canon[-1:].isdigit() and nxt.cls == WORD and word_after:
        # v1.5n G8: a space between a number and a letter-initial slash/dot chain that is no listed unit:
        # deleting it glues a suffix onto the number (`7,2016 A/B` is not `7,2016A/B`); a listed unit (`10
        # kg`, `5 m/s`) stays free (F8)
        if _unlisted_chain(tokens, i + 1):
            return True
    if prev.cls == QTY and "^" in prev.canon and _is_code_at(tokens, i + 1, 1):
        return True  # v1.5k Q5: a quantity with an exponent and the Code after it are two roles (`10⁵ A-12b`)
    return (word_before and (_is_currency(nxt) or _is_code_at(tokens, i + 1, 1))) or (
        code_before and (word_after or _is_currency(nxt))
    )


def _sign_of_word(parts: list[str], j: int) -> bool:
    """Whether cluster `j` is the sign that starts a word of digits and letters (`-3.2x1.5`): exact."""
    signs = ("-", "−", "－", "﹣", "+", "＋", "±")
    return j == 0 and len(parts) > 1 and parts[0] in signs and parts[1][:1].isdigit()


def _inside_word(tokens: list[Token], i: int) -> bool:
    """A Mark between two glued letters or digits (`a<sup>1</sup>s`, `a<sup>1</sup>7`): it sits inside its
    word."""
    t = tokens[i]
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    return bool(
        prev and nxt and prev.cls == WORD and prev.end == t.start and prev.text[-1:].isalnum()
        and nxt.start == t.end and nxt.cls in (WORD, QTY) and nxt.text[:1].isalnum()
    )


def _glued(a: str, b: str) -> bool:
    """Whether two neighbouring clusters of one Word sit at the seam of two glued words: a lower-case letter
    then an upper-case one of a script that has no identifiers of its own (`ПостачальникТовариство`). Latin
    camel case (`catDog`) and a letter next to a digit (`Total2`) are identifiers: no claim ends in one."""
    x, y = a[:1], b[:1]
    if not (x.islower() and y.isupper()):
        return False
    nx, ny = unicodedata.name(x, ""), unicodedata.name(y, "")
    # 1117: an Armenian word takes a capital only at its start: the glued `ըՄ` is no seam
    return bool(nx) and not nx.startswith(("LATIN", "ARMENIAN")) and nx.split()[0] == ny.split()[0]
