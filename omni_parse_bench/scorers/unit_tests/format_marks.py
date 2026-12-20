"""Formatting mark test-family runner (`docs/scoring/format.md`)."""

from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


class Format(NamedTuple):
    """A format-mark claim: `before` and `after` are context only (None when omitted), found with `max_diffs`
    0; `marks` must appear on every letter/digit of `span` (and not on neighbors), `absent` on none."""

    before: str | None
    span: str
    after: str | None
    max_diffs: int
    marks: tuple[str, ...]
    absent: tuple[str, ...]


def _is_letter_or_mark(c: str) -> bool:
    """Whether `c` is a letter, digit, or nonspacing/enclosing combining mark (`Mn`/`Me`)."""
    return classes.is_alnum(c) or classes.is_nonspacing_mark(c)


def _check(
    wanted: tuple[str, ...],
    absent: tuple[str, ...],
    located: list[tuple[object, tuple[int, int, int, int]]],
) -> Mark:
    """Whether the span carries exactly the wanted marks and the words around it do not, and carries none of
    the `absent` ones (a test may name both)."""
    if not located:
        return False, "the context is not in the output"
    why, verdicts = "", []
    for out, (c0, i, j, c1) in located:
        t = out.text
        letters = [k for k in range(i, j) if _is_letter_or_mark(t[k])]
        letters = letters or list(range(i, j))
        if not ((set(wanted) | set(absent)) & classes.STRIKE_MARKUP):
            plain = [k for k in letters if not (out.marks[k] & classes.STRIKE_MARKUP)]
            if plain:
                letters = plain
        if wanted:
            missing = sorted({m for m in wanted for k in letters if m not in out.marks[k]})
            near = [
                k
                for k in (
                    next((k for k in range(i - 1, c0 - 1, -1) if classes.is_alnum(t[k])), None),
                    next((k for k in range(j, c1) if classes.is_alnum(t[k])), None),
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
    return ok, ("" if ok else why)


def _match_context_windows(p: Format, toks: list) -> tuple[list, list]:
    """Locate the context `(before, span, after)` windows in `toks` via `ops.match`."""
    b_raw = p.before or ""
    # (the context locates by its letters and digits: a final stop the page lacks is no difference)
    a_raw = (p.after or "").rstrip(classes.CLAIM_STOPS) or (p.after or "")
    b_opts = (b_raw, b_raw + " ") if b_raw and not classes.is_blank(b_raw[-1]) else (b_raw,)
    a_opts = (a_raw, " " + a_raw) if a_raw and not classes.is_blank(a_raw[0]) else (a_raw,)
    sep_contexts = tuple(dict.fromkeys((b, a) for b in b_opts for a in a_opts))
    # Try script-wrapped span first so raised/lowered scripts read as drawn before checking marks.
    spans = (*(classes.in_html_element(m, p.span) for m in p.marks if m in classes.SCRIPT_MARKUP), p.span)
    for relaxed in (False, True):
        for span in spans:
            for b_ctx, a_ctx in sep_contexts:
                gold = ops.tokens_of_gold(span, before=b_ctx, after=a_ctx)
                windows = ops.match(gold, toks, "folded", 0, relaxed_edges=relaxed)
                if windows:
                    return gold, windows
    return [], []


def format_mark(p: Format, v: page.Reading) -> Mark:
    """Whether the span carries the marks the page prints on it (`marks`), and not the words around it, or
    none of the marks in `absent`. Reads per-character `Token.marks` directly from the reader's tokens.
    See docs/scoring/format.md."""
    if not page.fold_chars(p.span):
        raise ValueError("a format test's span has nothing left after folding")
    idx = page.prepare_marked(v)
    gold, windows = _match_context_windows(p, idx.toks)
    located = page.locate_marked_context(idx, windows, gold, p.before, p.span, p.after)
    return _check(p.marks, p.absent, located)
