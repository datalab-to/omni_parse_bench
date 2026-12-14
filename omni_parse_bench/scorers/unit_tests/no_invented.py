"""No-invented-text test family."""

import collections
import functools
import re
import unicodedata
from typing import NamedTuple

from omni_parse_bench.chain import search as chain_search
from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import fold, views
from omni_parse_bench.reading.reader import htmlquery, htmltree

Mark = tuple[bool, str]


# Note: the constants below were fixed on development pages and checked once on held-out pages, as a set
# (docs/scoring/no_invented_text.md, "Why these numbers").
# A run of this many letters the page's text does not hold, in a row, is invented text.
INVENTED_RUN = 40
# A segment of at most this many letters is a cell: matched whole, anywhere, with one edit per ten letters.
CELL_MAX = 80
# The seed length, and how many positions of the support one seed may have before it is too common to use.
SEED = 5
SEED_CAP = 24
# The aligner's score for a letter that differs, how far a score may fall below its best before an extension
# stops, and the fewest letters a stretch must span to count as covered.
MISS, XDROP, MINSEG = -2, 8, 10
# An output with fewer letters than this share of the page's own is empty.
EMPTY_SHARE = 0.25
# A cell is checked against at most this many places a piece of it occurs in the support.
CHECKED_CAP = 40

_COMMAND = re.compile(r"\\[A-Za-z]+")


def _math_letters(plain: str) -> str:
    """The text with each math span the reader finds (`$`, `$$`, `\\(..\\)`, `\\[..\\]`) as its letters
    (`$\\alpha$` is α, `$\\mathrm{kg}$` is kg), as `present` reads math; a span that does not render is left
    as written (its commands are dropped below)."""
    from omni_parse_bench.math import equations, mathread

    out, pos = [], 0
    for a, b in mathread.spans(plain):
        if a < pos:
            continue
        span = plain[a:b]
        tex = mathspans.strip_delimiters(span)
        syms = equations.symbols(tex)
        out.append(plain[pos:a])
        out.append(
            span
            if syms is None
            else " " + "".join(c for x in syms if len(c := x.split(":")[-1]) == 1 and c.isalpha()) + " "
        )
        pos = b
    return "".join(out) + plain[pos:]


class NoInventedText(NamedTuple):
    content: str  # the page's full text, in any order
    extra: tuple[str, ...] = ()  # strings the page prints (cells, headings, captions) content may lack


def letters(text: str) -> str:
    """The letter stream of `text`: LaTeX commands removed, the reader's Text fold (the one every text claim
    reads: NFKC, Arabic yeh and kaf, chillus, invisible characters ...), case folded, only letters and marks
    kept. Digits, spaces and punctuation are not in it."""
    s = fold.fold_case(fold.fold_gap(_COMMAND.sub(" ", _math_letters(text))))
    return "".join(c for c in s if c.isalpha() or unicodedata.category(c)[0] == "M")


def no_invented_text(t: NoInventedText, v: views.Html) -> Mark:
    """No run of `INVENTED_RUN` letters in the output is text the page does not hold, and an output with
    letters has at least a quarter of the page's (one with none passes: nothing written is nothing invented).
    The page's text is the support: `content` and the `extra` strings it lacks. A short block or cell
    is held when it occurs in the support, up to one edit per ten letters; longer text is aligned against
    the support in pieces, in any order. Letters not held add up across neighbouring blocks and cells, and
    held text ends the run. Reads the text view, figures but their caption. See
    docs/scoring/no_invented_text.md."""
    mark = _no_invented_text(t, v.html)
    # a short struck run is optional, as for `present`: the page as it is, or without it (add-only)
    if not mark[0] and (bare := htmltree.strike_free_html(v.html)) is not None:
        again = _no_invented_text(t, bare)
        if again[0]:
            return again
    return mark


def _no_invented_text(t: NoInventedText, html: str) -> Mark:
    sup = _support(t)
    out, best, run = sup.score(segments(html))
    if best >= INVENTED_RUN:
        return False, f"{best} letters in a row that the page's text does not hold: {run[:INVENTED_RUN]!r}"
    if 0 < out < EMPTY_SHARE * sup.glen:
        return False, f"no output: {out} letters, under a quarter of the page's {sup.glen}"
    return True, ""


@functools.lru_cache(maxsize=16)
def _support(t: NoInventedText) -> "Support":
    return Support(t.content, t.extra)


def segments(html: str) -> list[str]:
    """The text view's blocks and cells, figures but their caption left out, empty ones dropped."""
    return [s for s in views.html(htmlquery.figures_as_captions(html)).text.split(views.BREAK) if s.strip()]


class Support:
    """The letters the page holds, indexed by seeds."""

    def __init__(self, content: str, extra: tuple[str, ...] = ()):
        s = letters(content)
        self.glen = len(s)
        more, seen = [], set()
        for x in map(letters, extra):
            if len(x) >= 2 and x not in s and x not in seen:
                seen.add(x)
                more.append(x)
        self.S = s + "".join(more)
        index = collections.defaultdict(list)
        for j in range(len(self.S) - SEED + 1):
            index[self.S[j : j + SEED]].append(j)
        self.index = {k: p for k, p in index.items() if len(p) <= SEED_CAP}

    def supported(self, c: str) -> bool:
        """Whether the cell `c` is in the support, up to `len(c) // 10` edits (pigeonhole seeds, then an edit
        distance over the window around each place a seed occurs)."""
        S = self.S
        if c in S:
            return True
        e = len(c) // 10
        if e == 0:
            return False
        n = e + 1
        step = len(c) // n
        checked = 0
        for p in range(n):
            piece = c[p * step : (p + 1) * step if p < n - 1 else len(c)]
            pos = S.find(piece)
            while pos >= 0 and checked < CHECKED_CAP:
                checked += 1
                lo = max(0, pos - p * step - e)
                hi = min(len(S), pos - p * step + len(c) + e)
                if chain_search.substring_within(c, S[lo:hi], e):
                    return True
                pos = S.find(piece, pos + 1)
        return False

    def align(self, o: str) -> bytearray:
        """The letters of `o` that lie in stretches of the support: seed and extend, each place of the support
        used once."""
        S, idx = self.S, self.index
        n, m = len(o), len(S)
        cov, used = bytearray(n), bytearray(m)
        i = 0
        while i <= n - SEED:
            if cov[i]:
                i += 1
                continue
            best = None
            for j in idx.get(o[i : i + SEED], ()):
                if used[j]:
                    continue
                s = sum(1 if o[i + k] == S[j + k] else MISS for k in range(SEED))
                b, e, k = s, SEED, SEED
                while i + k < n and j + k < m and not used[j + k]:
                    s += 1 if o[i + k] == S[j + k] else MISS
                    k += 1
                    if s > b:
                        b, e = s, k
                    elif s < b - XDROP:
                        break
                s = bb = b
                st, k = 0, 1
                while i - k >= 0 and j - k >= 0 and not used[j - k] and not cov[i - k]:
                    s += 1 if o[i - k] == S[j - k] else MISS
                    if s > bb:
                        bb, st = s, k
                    elif s < bb - XDROP:
                        break
                    k += 1
                cand = (bb, -(j - st), i - st, i + e, j - st, j + e)
                if best is None or cand > best:
                    best = cand
            if best and best[3] - best[2] >= MINSEG:
                _, _, a, b_, ja, jb = best
                cov[a:b_] = b"\x01" * (b_ - a)
                used[ja:jb] = b"\x01" * (jb - ja)
                i = b_
            else:
                i += 1
        return cov

    def score(self, segs: list[str]) -> tuple[int, int, str]:
        """(the output's letters, the longest chain of letters not held, those letters). A chain runs on
        through consecutive blocks and cells that are not held and ends at held text."""
        cur = best = out = 0
        cur_txt = best_txt = ""
        for sg in segs:
            o = letters(sg)
            if not o:
                continue
            out += len(o)
            if len(o) <= CELL_MAX and self.supported(o):
                cur, cur_txt = 0, ""
                continue
            cov = self.align(o)
            n = len(o)
            if not any(cov):
                cur, cur_txt = cur + n, cur_txt + o
                if cur > best:
                    best, best_txt = cur, cur_txt
                continue
            lead = cov.index(1)
            trail = cov[::-1].index(1)
            cur, cur_txt = cur + lead, cur_txt + o[:lead]
            if cur > best:
                best, best_txt = cur, cur_txt
            r = start = 0
            for k in range(lead, n - trail):
                if cov[k]:
                    r = 0
                else:
                    if r == 0:
                        start = k
                    r += 1
                    if r > best:
                        best, best_txt = r, o[start : k + 1]
            cur, cur_txt = trail, o[n - trail :]
            if cur > best:
                best, best_txt = cur, cur_txt
        return out, best, best_txt
