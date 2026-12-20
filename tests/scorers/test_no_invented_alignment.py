"""`no_invented_text` alignment and filter properties (docs/scoring/no_invented_text.md)."""

import html as html_lib
import random

import pytest
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.chain import cost, equiv
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import no_invented as ni
from omni_parse_bench.scorers.unit_tests import ops

LETTERS = st.sampled_from(list("abcdeiouxz") + ["ı", "İ", "ß", "я", "é", "ك", "ت", "ب", "あ", "日"])
MARKS = st.sampled_from(["", "", "", "َ", "ّ"])
BLANKS = st.sampled_from([" ", " ", ", ", ",", "; ", " (", ") ", "-", " - ", ". "])


@st.composite
def _word(draw):
    n = draw(st.integers(1, 7))
    return "".join(draw(LETTERS) + draw(MARKS) for _ in range(n))


@st.composite
def _chunk(draw):
    kind = draw(st.sampled_from(["word", "word", "word", "number", "comb", "swap"]))
    if kind == "number":
        return "".join(draw(st.sampled_from("0123456789")) for _ in range(draw(st.integers(1, 9))))
    if kind == "comb":
        return " ".join(draw(st.sampled_from("0123456789")) for _ in range(draw(st.integers(3, 7))))
    return draw(_word())


@st.composite
def _text(draw, lo=1, hi=9):
    parts = []
    for _ in range(draw(st.integers(lo, hi))):
        parts += [draw(_chunk()), draw(BLANKS)]
    return "".join(parts).strip()


def _damage(draw, text: str) -> str:
    chars = list(text)
    for _ in range(draw(st.integers(0, 3))):
        if not chars:
            break
        i = draw(st.integers(0, len(chars) - 1))
        op = draw(st.sampled_from(["sub", "del", "swap", "ins", "blank", "glue"]))
        if op == "sub":
            chars[i] = draw(LETTERS)
        elif op == "del":
            del chars[i]
        elif op == "swap" and i + 1 < len(chars):
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
        elif op == "ins":
            chars.insert(i, draw(LETTERS))
        elif op == "blank":
            chars.insert(i, " ")
        elif op == "glue":
            text_ = "".join(chars).replace(", ", ",", 1).replace(" ", "", 1)
            chars = list(text_)
    return "".join(chars)


@st.composite
def _case(draw):
    gold = draw(_text(4, 14))
    window = draw(st.integers(0, max(0, len(gold) - 3)))
    piece = gold[window : window + draw(st.integers(3, max(3, len(gold))))] or gold
    body = html_lib.escape(_damage(draw, piece))
    junk = html_lib.escape(draw(_text(1, 4)))
    form = draw(
        st.sampled_from(
            [
                "p",
                "p",
                "p",
                "sup_lead",
                "sup_trail",
                "strike_mid",
                "enum",
                "junk_before",
                "marks_between",
                "del_between",
            ]
        )
    )
    words = body.split(" ")
    html = {
        "p": f"<p>{body}</p>",
        "sup_lead": f"<p><sup>12</sup>{body}</p>",
        "sup_trail": f"<p>{body}<sup>3</sup></p>",
        "strike_mid": f"<p>{body[: len(body) // 2]}<del>{junk}</del>{body[len(body) // 2 :]}</p>",
        "enum": f'<ol start="{draw(st.integers(1, 120))}"><li>{body}</li></ol>',
        "junk_before": f"<p>{junk} {body}</p>",
        "marks_between": f"<p>{junk} "
        + " ".join(f"{w}<sup>{i + 1}</sup>" for i, w in enumerate(words))
        + "</p>",
        "del_between": f"<p>{junk} " + " ".join(f"{w} <del>{junk}</del>" for w in words) + "</p>",
    }[form]
    return gold, html, draw(st.integers(1, 20)), draw(st.integers(1, 20))


def _flags(gold: str, html: str, edit_rate: int, min_span: int):
    t = ni.NoInventedText(gold, (), 8, min_span, edit_rate)
    page = ni._page(t.content, t.extra, equiv.key())
    toks = chain.tokens_of_output(html)
    out = []
    for a, b in ni._units(toks, "text"):
        owner, flags = ni._cover(toks, a, b, page, t, ni._Reads(toks))
        out.append((owner, flags))
    return out


def _brute_cover(unit_cells, page_seqs, min_span: int) -> list[bool]:
    """The cell-gram law by brute force: a cell is covered iff it lies in `n` consecutive content cells of the
    unit (blanks, symbols, optional cells and free marks skipped) that equal, cell by cell
    (`anchor_equal`), `n` consecutive content cells of some reading of the page."""
    pos = [
        i
        for i, c in enumerate(unit_cells)
        if classes.content_cells(c.sym)
        and not c.optional
        and not (c.kind == "m" and cost.free_for(cost.PAGE, c))
    ]
    out = [False] * len(unit_cells)
    if not pos:
        return out
    n = min(min_span, len(pos))
    for ps in page_seqs:
        pc = [
            c
            for c in ps
            if classes.content_cells(c.sym)
            and not c.optional
            and not (c.kind == "m" and cost.free_for(cost.PAGE, c))
        ]
        for j in range(len(pos) - n + 1):
            if any(
                all(cost.anchor_equal(pc[k + t], unit_cells[pos[j + t]]) for t in range(n))
                for k in range(len(pc) - n + 1)
            ):
                for i in range(pos[j], pos[j + n - 1] + 1):
                    out[i] = True
    return out


def _brute_flags(gold: str, html: str, edit_rate: int, min_span: int):
    toks = chain.tokens_of_output(html)
    page_toks = ops.tokens_of_gold(gold)
    page_seqs = ops.site_readings(ops.word_cells(page_toks, gold=False), page_toks)
    reads = ni._Reads(toks)
    out = []
    for a, b in ni._units(toks, "text"):
        readings = reads.of(a, b)
        if not readings:
            out.append(([], []))
            continue
        base_cells, (base_opt, base_weights, base_prefix), _ = readings[0]
        owner = [c.tok - a for c, w in zip(base_cells, base_weights, strict=True) for _ in range(w)]
        flags = [False] * len(owner)
        for unit_cells, _, keep in readings:
            for e, flag in enumerate(_brute_cover(unit_cells, page_seqs, min_span)):
                if flag:
                    at = e if keep is None else keep[e]
                    flags[base_prefix[at] : base_prefix[at + 1]] = [True] * (
                        base_prefix[at + 1] - base_prefix[at]
                    )
        optional = [opt for opt, w in zip(base_opt, base_weights, strict=True) for _ in range(w)]
        if any(optional):
            for rng in (range(len(flags)), range(len(flags) - 1, -1, -1)):
                for i in rng:
                    if optional[i] and not flags[i]:
                        flags[i] = (
                            (i > 0 and flags[i - 1])
                            if rng.step > 0
                            else (i + 1 < len(flags) and flags[i + 1])
                        )
        out.append((owner, flags))
    return out


@pytest.mark.parametrize("rate", range(1, 21))
def test_a_free_blank_costs_no_edit_at_every_rate(rate):
    """At every `edit_rate`: the page's blank after a comma is free, so the unit without it is held."""
    gold, html = "hello, world and more", "<p>zzzzz hello,world and more</p>"
    for span in (4, 8, 17):
        got = _flags(gold, html, rate, span)
        plain = _brute_flags(gold, html, rate, span)
        assert got == plain


VOCAB = [
    "alpha",
    "beta",
    "gamma",
    "delta",
    "omega",
    "sigma",
    "tau",
    "kappa",
    "lambda",
    "zeta",
    "eta",
    "12",
    "3,40",
]


def _misread(rnd: random.Random, word: str) -> str:
    r = rnd.random()
    if r < 0.15 and len(word) > 2:
        i = rnd.randrange(len(word))
        return word[:i] + rnd.choice("xyq") + word[i + 1 :]
    if r < 0.22:
        return word[:-1]
    if r < 0.27:
        return word + "x"
    return word


def _align_case(seed: int) -> tuple[str, str, int, int]:
    rnd = random.Random(seed)
    gold_words = [rnd.choice(VOCAB) for _ in range(rnd.randint(5, 12))]
    out_words = [_misread(rnd, w) for w in gold_words]
    if rnd.random() < 0.5:
        out_words = out_words[1:] + [rnd.choice(["qqqq", "uvwxy"])] + out_words[:1]
    edit_rate, min_span = rnd.choice([(4, 3), (3, 3), (5, 4), (10, 4)])
    return " ".join(gold_words), " ".join(out_words), edit_rate, min_span


@pytest.mark.parametrize("seed", range(40))
def test_the_cell_runs_cover_what_a_brute_force_finds(seed):
    """On misread copies of a page, the coverage is the cell-gram law computed by brute force."""
    gold, out, edit_rate, min_span = _align_case(seed)
    html = f"<p>{html_lib.escape(out)}</p>"
    assert _flags(gold, html, edit_rate, min_span) == _brute_flags(gold, html, edit_rate, min_span), (
        gold,
        out,
    )
