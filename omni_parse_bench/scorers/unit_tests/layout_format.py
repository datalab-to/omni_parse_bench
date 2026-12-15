"""Layout and formatting test-family runners."""

import bisect
import unicodedata
from collections.abc import Sequence
from typing import NamedTuple

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import markmap
from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests.text_claims import Text

Mark = tuple[bool, str]
MIN_PLACE_COVER = 0.5
COVER_EPS = 1e-9
AREA_EPS = 1e-9
AS_TEXT = frozenset({"text", "list", "form"})


def _mark(passed: bool, why: str) -> Mark:
    return passed, "" if passed else why


class LayoutKind(NamedTuple):
    content: Text  # its place says where; its text is shown to a reader, never compared
    kind: str  # one of views.LABELS


def layout_kind(t: LayoutKind, blocks: Sequence[views.Block]) -> Mark:
    """The block that holds the content's place (`holder`) is labeled `kind`; for `text`, a list or
    form block is text too (`AS_TEXT`)."""
    b = holder(t.content.place, blocks)
    if b is None:
        return _mark(False, f"no block covers {MIN_PLACE_COVER:.0%} of its place")
    ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind
    return _mark(ok, f"its block is labeled {b.label!r}, not {t.kind!r}: {b.text[:60]!r}")


class LayoutAbsent(NamedTuple):
    kinds: tuple[str, ...]  # labels of views.LABELS no block may carry; never "text"


def layout_absent(t: LayoutAbsent, blocks: Sequence[views.Block]) -> Mark:
    """No block of the output, anywhere on the page, is labeled one of `kinds`. A label is compared as
    written: `AS_TEXT` is not applied (a list block is a list here), and `text` is never a kind, since
    `page_near_empty` reads text. Every other block, its text and its box are ignored. See
    docs/scoring/layout_absent.md."""
    bad = [b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]
    if not bad:
        return True, ""
    b = bad[0]
    box = ", ".join(f"{x:.2f}" for x in b.bbox)
    more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
    article = "an" if b.label[0] in "aeiou" else "a"
    return False, f"{article} {b.label} block at [{box}]: {b.text[:60]!r}{more}"


def holder(place: Sequence[views.Box], blocks: Sequence[views.Block]) -> views.Block | None:
    """The smallest block covering at least MIN_PLACE_COVER of the place's area, or None; of blocks of equal
    area (within a relative `AREA_EPS`), the first listed.

    Note: coverage of the place, not IoU, since a vendor's block may rightly be larger than our place (a list
    for an item), and the smallest is the most specific."""
    total = sum(_area(x) for x in place)
    if total <= 0:
        return None
    held = [
        b
        for b in blocks
        if sum(_area(_intersection(x, b.bbox)) for x in place) / total >= MIN_PLACE_COVER - COVER_EPS
    ]
    best = None
    for b in held:
        if best is None or _area(b.bbox) < _area(best.bbox) * (1 - AREA_EPS):
            best = b
    return best


class Format(NamedTuple):
    # Note: before and after are context only, None when the test gives none; the context (before + span +
    # after) is found exactly, so max_diffs is always 0 (a test's args carry it, and the loader refuses more);
    # marks is what every letter or digit of the span must carry (and the ones next to it must not), absent
    # what none of them may.
    before: str | None
    span: str
    after: str | None
    max_diffs: int
    marks: tuple[str, ...]
    absent: tuple[str, ...]


def _prepare_reading(toks):
    """Build the `Marked` stream and alnum-character index directly from reader `tokens` (`Token.marks`)."""
    flat = markmap.tokens_to_marked(toks)
    pos = [k for k, c in enumerate(flat.text) if c.isalnum()]
    low = [flat.text[k] for k in pos]
    owner = [flat.char_tok[k] for k in pos]
    first_of: dict[int, int] = {}
    for n, i in enumerate(owner):
        first_of.setdefault(i, n)
    return toks, flat, pos, low, owner, first_of, "".join(low)


def _format_page(html: str):
    """Per-page reader tokens and per-character `Marked` streams, cached across format tests of one page."""
    from omni_parse_bench import chain

    page = chain.page_cache()
    key = ("format_page", html, chain.reader_rules())
    if page is not None and (cached := page.get(key)) is not None:
        return cached
    out = chain.tokens_of_output(html)
    readings = [out]
    if (bare := chain.unstruck(out)) is not None:
        readings.append(bare)
    prepared = [_prepare_reading(toks) for toks in readings]
    flat = prepared[0][1]
    result = (flat, prepared)
    if page is not None:
        page[key] = result
    return result


def _is_letter_or_mark(c: str) -> bool:
    """Whether `c` is a letter, digit, or nonspacing/enclosing combining mark (`Mn`/`Me`)."""
    return c.isalnum() or unicodedata.category(c) in ("Mn", "Me")


def _has_evidence(out: markmap.Marked, absent: tuple[str, ...]) -> bool:
    return (
        out.anything
        if "code" in absent
        else out.marked
        if "inserted" in absent
        else out.emitted
        if set(absent) <= {"sub", "sup"}
        else out.written
    )


def _check(
    evidence: markmap.Marked,
    before: str,
    span: str,
    after: str,
    wanted: tuple[str, ...],
    absent: tuple[str, ...],
    located: list[tuple[markmap.Marked, tuple[int, int, int, int]]] | None,
) -> Mark:
    """Whether the span carries exactly the wanted marks and the words around it do not, and carries none of
    the `absent` ones (a test may name both)."""
    b, s, a = markmap.fold_chars(before), markmap.fold_chars(span), markmap.fold_chars(after)
    if not s:
        raise ValueError("a format test's span has nothing left after folding")
    own = bool(absent) and markmap.footnote_symbols(span)
    if absent and not own and not _has_evidence(evidence, absent):
        return False, "the output has no marks at all, so it cannot show that a mark is absent"
    if located is None:
        t = evidence.text
        context = b + s + a
        located = []
        i = t.find(context)
        while i >= 0:
            located.append((evidence, (i, i + len(b), i + len(b) + len(s), i + len(context))))
            i = t.find(context, i + 1)
    if not located:
        return False, "the context is not in the output"
    why, verdicts = "", []
    for out, (c0, i, j, c1) in located:
        t = out.text
        letters = [k for k in range(i, j) if _is_letter_or_mark(t[k])]
        letters = letters or list(range(i, j))
        if wanted:
            missing = sorted({m for m in wanted for k in letters if m not in out.marks[k]})
            near = [
                k
                for k in (
                    next((k for k in range(i - 1, c0 - 1, -1) if t[k].isalnum()), None),
                    next((k for k in range(j, c1) if t[k].isalnum()), None),
                )
                if k is not None
            ]
            spill = sorted({m for m in wanted for k in near if m in out.marks[k]})
            carried = sorted({m for m in absent for k in letters if m in out.marks[k]})
            ok = not missing and not spill and not carried
            if missing:
                why = f"the span lacks {missing}"
            elif spill:
                why = f"{spill} runs onto the text around the span"
            elif carried:
                why = f"the span carries {carried}"
        else:
            carried = sorted({m for m in absent for k in letters if m in out.marks[k]})
            ok = not carried
            if carried:
                why = f"the span carries {carried}"
        verdicts.append(ok)
    ok = any(verdicts) if wanted else all(verdicts)
    if ok and own and not _has_evidence(evidence, absent):
        return False, "the output has no marks at all, so it cannot show that a mark is absent"
    return ok, ("" if ok else why)


def format_mark(p: Format, v: views.Html) -> Mark:
    """Whether the span carries the marks the page prints on it (`marks`), and not the words around it, or
    none of the marks in `absent`. Reads per-character `Token.marks` directly from the reader's tokens.
    See docs/scoring/format.md."""
    flat, prepared = _format_page(v.html)
    return _check(
        flat,
        p.before or "",
        p.span,
        p.after or "",
        p.marks,
        p.absent,
        _places(p, prepared),
    )


def _places(p: Format, prepared: list) -> list[tuple[markmap.Marked, tuple[int, int, int, int]]] | None:
    """Where the context (before + span + after) stands in the reader's `Marked` stream, as `present` finds
    it: the chain's windows at Words on the output's tokens, reading marks directly from `Token.marks`.
    None only when the span has no letter or digit (footnote symbols): the context is then found as written.
    When no word-level window holds the context (a span that starts or ends inside a word, `l'<i>Histoire`),
    it is placed by its letters (`_by_letters`) and the marks are read on exactly the span's letters."""
    from omni_parse_bench import chain
    from omni_parse_bench.scorers.unit_tests import text_claims

    if not markmap.letters(p.span or ""):
        return None
    found: dict[tuple[int, int, int], tuple[markmap.Marked, tuple[int, int, int, int]]] = {}
    # whether the span's text is on the page with its word edges relaxed, and nothing else (the context
    # around it only locates it)
    with chain.slash_bounds(p.span or ""):
        span_gold = chain.tokens_of_gold(p.span or "")
    span_rules = text_claims.claim_rules(p.span or "") - EDGE_RULES
    relaxed = any(chain.windows(span_gold, entry[0], chain.WORDS, 0, rules=span_rules) for entry in prepared)
    gb, gs, ga = (len(_gold_letters(x)) for x in (p.before, p.span, p.after))
    want_gold = "".join(_gold_letters(x) for x in (p.before, p.span, p.after))
    parts = [x for x in (p.before, p.span, p.after) if x]
    contexts = (parts[0],) if len(parts) == 1 else tuple(dict.fromkeys(sep.join(parts) for sep in ("", " ")))
    gold_contexts = []
    for context in contexts:
        with chain.slash_bounds(context):
            gold_contexts.append((chain.tokens_of_gold(context), text_claims.claim_rules(context)))
    for r_idx, (toks, flat, pp, low, owner, _first_of, _low_str) in enumerate(prepared):
        for gold, crules in gold_contexts:
            want_ctx = _tokens_letters(gold)
            for w in chain.windows(gold, toks, chain.WORDS, 0, rules=crules):
                start = bisect.bisect_left(owner, w.first)
                end = bisect.bisect_right(owner, w.last)
                idx = _subsequence(low, start, end, want_ctx)
                if idx is None:
                    idx = _subsequence_cells(gold, toks, w, crules, start, end, len(want_ctx))
                if idx is None or gs == 0 or len(idx) < gb + gs:
                    continue  # (letters the gold has not, a footnote mark in the span, are skipped)
                e0, e1, e2, e3 = idx[0], idx[gb] if gb else idx[0], idx[gb + gs - 1], idx[-1]
                place = (pp[e0], pp[e1] if gb else pp[e0], _past_accents(flat.text, pp[e2] + 1), pp[e3] + 1)
                found[r_idx, place[0], place[3]] = (flat, place)
    # no word-level window: the context by its letters (one fallback, using `chain.cost.anchor_equal`),
    # where a span edge falls inside a word of the page (`l'<i>Histoire`) or punctuation differs (`a。b`).
    if not found:
        for r_idx, (toks, flat, pp, _low, _owner, _first_of, _low_str) in enumerate(prepared):
            by = _by_letters(pp, toks, flat.text, p)
            if not relaxed:  # (a raised or lowered figure is a script: its digits are the claim)
                by = {k: v for k, v in by.items() if _script(flat, v[1], v[2])}
            if by:
                for (a, b), place in by.items():
                    found[r_idx, a, b] = (flat, place)
                break
    if not found and relaxed and gs:
        # the context as the chain's letters, where the page holds digits of marks between them (the context
        # only locates the span)
        for r_idx, (_toks, flat, pp, low, _owner, _first_of, low_str) in enumerate(prepared):
            for m_start, m_end in _find_with_mark_digits(want_gold, low_str, MAX_LETTER_PLACES):
                idx = _subsequence(low, m_start, m_end, want_gold)
                if not idx or any(
                    not _mark_digit(flat, pp, n) for n in range(idx[0], idx[-1]) if n not in set(idx)
                ):
                    continue
                e0, e1, e2, e3 = idx[0], idx[gb] if gb else idx[0], idx[gb + gs - 1], idx[-1]
                place = (pp[e0], pp[e1] if gb else pp[e0], pp[e2] + 1, pp[e3] + 1)
                found[r_idx, place[0], place[3]] = (flat, place)
    ordered = [found[k] for k in sorted(found)]
    return _exact_edges(ordered, p)


def _find_with_mark_digits(want: str, text: str, limit: int) -> list[tuple[int, int]]:
    """Exact linear-time equivalent of `[(m.start(), m.end()) for m in islice(re.finditer(
    r"\\d*".join(map(re.escape, want)), text), limit)]`, avoiding exponential regex backtracking when
    `want` holds digits and `text` has long digit runs (table pages)."""
    if not want or not text or limit <= 0:
        return []
    m, n = len(want), len(text)
    if m == 1:
        out: list[tuple[int, int]] = []
        at = text.find(want)
        while at >= 0 and len(out) < limit:
            out.append((at, at + 1))
            at = text.find(want, at + 1)
        return out
    segs: list[tuple[str, str]] = []  # (digits_before, non_digit_anchor)
    buf: list[str] = []
    for c in want:
        if c.isdecimal():
            buf.append(c)
        else:
            segs.append(("".join(buf), c))
            buf.clear()
    trail = "".join(buf)

    out = []
    c0 = want[0]
    pos = text.find(c0)
    while pos >= 0 and len(out) < limit:
        if not segs:
            j = pos + 1
            while j < n and text[j].isdecimal():
                j += 1
            p = pos + 1
            ok = True
            for ch in trail[1:-1]:
                p = text.find(ch, p, j)
                if p < 0:
                    ok = False
                    break
                p += 1
            end = -1
            if ok:
                last = text.rfind(trail[-1], p, j)
                if last < 0:
                    ok = False
                else:
                    end = last + 1
            if not ok:
                pos = text.find(c0, j)
                continue
            out.append((pos, end))
            pos = text.find(c0, end)
            continue

        cur = pos
        ok = True
        jump_to = pos + 1
        for idx, (digs, anchor) in enumerate(segs):
            if idx == 0 and not digs:
                cur += 1
                continue
            p = cur + 1 if idx == 0 else cur
            rem = digs[1:] if idx == 0 else digs
            j = p
            while j < n and text[j].isdecimal():
                j += 1
            if j >= n or text[j] != anchor:
                if idx == 0:
                    jump_to = j
                ok = False
                break
            for ch in rem:
                p = text.find(ch, p, j)
                if p < 0:
                    if idx == 0:
                        jump_to = j
                    ok = False
                    break
                p += 1
            if not ok:
                break
            cur = j + 1

        end = cur
        if ok and trail:
            j = cur
            while j < n and text[j].isdecimal():
                j += 1
            p = cur
            for ch in trail[:-1]:
                p = text.find(ch, p, j)
                if p < 0:
                    ok = False
                    break
                p += 1
            if ok:
                last = text.rfind(trail[-1], p, j)
                if last < 0:
                    ok = False
                else:
                    end = last + 1
        if ok:
            out.append((pos, end))
            pos = text.find(c0, end)
        else:
            pos = text.find(c0, jump_to)
    return out


EDGE_RULES = frozenset({"word_edges", "window_edges"})


def _script(flat: markmap.Marked, start: int, end: int) -> bool:
    """Whether every letter or digit of `flat.text[start:end]` carries a script mark (`sup` or `sub`)."""
    cs = [k for k in range(start, end) if flat.text[k].isalnum()]
    return bool(cs) and all(flat.marks[k] & {"sup", "sub"} for k in cs)


def _past_accents(text: str, end: int) -> int:
    """`end` moved past the combining accents written right after the span's last letter: they are the span's
    (a letter and its accent are one character; the mark of the accent must be the mark of the letter)."""
    while end < len(text) and unicodedata.category(text[end]) in ("Mn", "Me"):
        end += 1
    return end


def _tokens_letters(toks) -> str:
    """The folded alphanumeric characters of `toks` in one reading (maths as the text it renders)."""
    return "".join(
        c for t in toks for c in markmap.fold_chars(t.canon if t.cls == "Math" else t.text) if c.isalnum()
    )


def _gold_letters(text: str | None) -> str:
    """The letters and digits of a test's text as the chain reads them (maths as the text it renders)."""
    from omni_parse_bench import chain

    if not text:
        return ""
    with chain.slash_bounds(text):
        toks = chain.tokens_of_gold(text)
    return _tokens_letters(toks)


def _subsequence(low: list[str], start: int, end: int, want: str) -> list[int] | None:
    """The indices in `low[start:end]` of `want`, letter by letter in order, the letters of the page between
    them skipped (None if some letter of `want` is not found)."""
    out: list[int] = []
    i = start
    for c in want:
        while i < end and low[i] != c:
            i += 1
        if i >= end:
            return None
        out.append(i)
        i += 1
    return out


def _subsequence_cells(gold, toks, w, crules, start: int, end: int, want_len: int) -> list[int] | None:
    """Fallback alignment inside a zero-cost chain window `w` when `low[start:end]` differs in spelling
    from `want_gold` (e.g. casing equivalences handled by `chain.cost.anchor_equal`): aligns gold's alnum
    cells against the window's alnum cells using `chain.cost.anchor_equal`."""
    from omni_parse_bench import chain
    from omni_parse_bench.chain import cost

    g_cells = _letter_cells(chain.cells(gold, chain.WORDS, gold=True, rules=crules))
    o_cells = _letter_cells(chain.cells(toks[w.first : w.last + 1], chain.WORDS, gold=False, rules=crules))
    if len(g_cells) != want_len or len(o_cells) != end - start:
        return None
    out: list[int] = []
    i = 0
    for gc in g_cells:
        while i < len(o_cells) and not cost.anchor_equal(gc, o_cells[i], crules):
            i += 1
        if i >= len(o_cells):
            return None
        out.append(start + i)
        i += 1
    return out


def _mark_digit(flat: markmap.Marked, pp: list[int], n: int) -> bool:
    """Whether the page letter `n` of the chain is a digit of a footnote mark (raised, or in brackets)."""
    if n >= len(pp):
        return False
    f = pp[n]
    raised = bool(flat.marks[f] & {"sup", "sub"})
    return flat.text[f].isdigit() and (raised or flat.text[max(0, f - 1)] in "[(")


def _exact_edges(
    located: list[tuple[markmap.Marked, tuple[int, int, int, int]]],
    p: Format,
) -> list[tuple[markmap.Marked, tuple[int, int, int, int]]]:
    """Of the places the context has by its letters, those that also hold the context's own edge symbols
    (`-distinguishing)` is found where the page writes `-distinguishing)`, not at every `distinguishing`),
    when there are any; else all of them."""
    context = "".join(x or "" for x in (p.before, p.span, p.after))
    text = "".join(markmap.fold_chars(c) for c in context if not c.isspace())
    lead = text[: len(text) - len(text.lstrip("".join(c for c in text if not c.isalnum())))]
    trail = text[len(text.rstrip("".join(c for c in text if not c.isalnum()))) :]
    if not (lead or trail):
        return located
    kept = [
        (flat, x)
        for flat, x in located
        if flat.text[max(0, x[0] - len(lead)) : x[0]] == lead and flat.text[x[3] : x[3] + len(trail)] == trail
    ]
    return kept or located


MAX_LETTER_PLACES = 1000  # the most places the letter search keeps


def _alnum_cells(toks, *, gold: bool) -> list:
    """Alphanumeric cells of `toks` at Words, aligned 1-to-1 with the alnum positions `pp` of `Marked.text`,
    keeping letter casing fields (`sym`, `caps`, `capital_i`) intact for `chain.cost.anchor_equal`."""
    from omni_parse_bench import chain

    out = []
    for c in chain.cells(toks, chain.WORDS, gold=gold, keep_marks=True):
        if not gold and "enumerator" in toks[c.tok].markup:
            continue
        if (
            c.kind == "c"
            and c.sym[:1].isalnum()
            and not _script_digit(c.sym[:1])
            and sum(ch.isalnum() for ch in markmap.fold_chars(c.sym)) == 1
        ):
            # a letter with its accents (`i̇`, the dotted capital İ) stays one cell, its casing fields intact
            out.append(c._replace(glue=False, apart=False, role=0, touch=False))
        else:
            # one cell per alphanumeric code point, as `pp` counts them: a conjunct (`ल्क`, a cluster of two
            # letters and a virama) is two cells, and a raised or lowered digit (`$_{2}$`) is the digit
            for ch in markmap.fold_chars(c.sym):
                if ch.isalnum():
                    out.append(c._replace(sym=ch, kind="c", glue=False, apart=False, role=0, touch=False))
    return out


def _script_digit(sym: str) -> bool:
    """Whether `sym` is a raised or lowered digit glyph (`²`, `₂`), that the one fold makes its digit."""
    return sym.isdigit() and not sym.isdecimal()


def _letter_cells(cells) -> list:
    """The alphanumeric cells of `cells`, one per alphanumeric code point: a cell of letters and marks
    (a virama conjunct) is split into its letters, as the page's alnum positions count them."""
    out = []
    for c in cells:
        if c.sym.isalnum() or (
            c.kind == "c"
            and c.sym[:1].isalnum()
            and not _script_digit(c.sym[:1])
            and sum(ch.isalnum() for ch in markmap.fold_chars(c.sym)) == 1
        ):
            out.append(c)
        elif c.kind == "c":
            out.extend(c._replace(sym=ch) for ch in markmap.fold_chars(c.sym) if ch.isalnum())
    return out


def _by_letters(
    pp: list[int],
    toks,
    flat_text: str,
    p: Format,
) -> dict[tuple[int, int], tuple[int, int, int, int]]:
    """Each place of the context's alphanumeric cells in the page's alphanumeric cells, matched with
    `chain.cost.anchor_equal` (at most MAX_LETTER_PLACES kept): handles subword boundaries (`l'<i>Histoire`),
    punctuation differences (`a。b`/`a.b`), and chain casing equivalences (`I`/`ı`) in one pass."""
    from omni_parse_bench import chain
    from omni_parse_bench.chain import cost

    rules = chain.rules_now()
    g_parts = [_alnum_cells(chain.tokens_of_gold(x or ""), gold=True) for x in (p.before, p.span, p.after)]
    gb, gs, ga = (len(g) for g in g_parts)
    g_cells = g_parts[0] + g_parts[1] + g_parts[2]
    m = len(g_cells)
    if not gs or not m:
        return {}
    o_cells = _alnum_cells(toks, gold=False)
    if len(o_cells) != len(pp) or len(o_cells) < m:
        return {}
    out: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    g0 = g_cells[0]
    for at in range(len(o_cells) - m + 1):
        if len(out) >= MAX_LETTER_PLACES:
            break
        if not cost.anchor_equal(g0, o_cells[at], rules):
            continue
        if all(cost.anchor_equal(g_cells[k], o_cells[at + k], rules) for k in range(1, m)):
            end = at + m
            out[at, end] = (
                pp[at],
                pp[at + gb] if gb else pp[at],
                _past_accents(flat_text, pp[at + gb + gs - 1] + 1),
                _past_accents(flat_text, pp[end - 1] + 1),
            )
    return out


def _area(b: Sequence[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _intersection(a: Sequence[float], b: Sequence[float]) -> views.Box:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
