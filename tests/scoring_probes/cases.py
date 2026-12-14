"""The cases behind the scoring reference (docs/scoring): each row of a rules table there is one `Case`.

A case runs one test (or one reading of the text) on a small output and states what it expects. `render.py`
runs every case, records the results in `observed.txt`, and writes each table into its page between marker
comments; `tests/package/test_scoring_reference.py` checks that the claims hold, that the record and the
pages are up to date, and that every case cited in the pages exists.

An output with no tag is run as `<p>output</p>`; the page shows it bare.
"""

from omni_parse_bench.scorers.unit_tests import format_structure, no_excess, no_invented
from omni_parse_bench.scorers.unit_tests import table_shape as shape_runner

from omni_parse_bench.scorers.unit_tests import layout_format

import re
from pathlib import Path
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import runners as R

from omni_parse_bench.scorers.unit_tests import repeat as repeat_runner
from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import numbers
from omni_parse_bench.scorers.unit_tests import verbatim as verbatim_runner
from omni_parse_bench.scorers.unit_tests import empty_page
from omni_parse_bench.scorers.unit_tests import text_claims

Run = Callable[[], tuple[str, str]]  # -> (result, detail): ("pass" | "fail", why), or (a reading, "")
MARKS = {"I": "pass", "B": "pass", "P": "fail"}


@dataclass(frozen=True)
class Case:
    label: str
    rule: str  # the difference or rule, in plain words (markdown)
    gold: str  # as shown in the page (markdown)
    output: str  # as shown in the page (markdown); "" for a reading
    expect: str  # "pass" / "fail" for a verdict, the expected text for a reading
    run: Run
    mark: str = ""  # I, B or P for a verdict
    why: bool = False  # show the why of a failure in the page


@dataclass(frozen=True)
class Table:
    id: str
    kind: str  # "verdict" or "reading"
    cases: tuple[Case, ...]


def table(id: str, *cases: Case) -> Table:
    kinds = {"reading" if c.mark == "" else "verdict" for c in cases}
    assert len(kinds) == 1, f"table {id} mixes verdicts and readings"
    return Table(id, kinds.pop(), cases)


# ----------------------------------------------------------------------------------------------- display


def code(s: str) -> str:
    """`s` as inline code inside a markdown table cell."""
    s = s.replace("|", "\\|").replace("\n", "\\n")
    fence = "``" if "`" in s else "`"
    pad = " " if s.startswith("`") or s.endswith("`") else ""
    return f"{fence}{pad}{s}{pad}{fence}" if s else '`""`'


def html(out: str) -> str:
    return out if "<" in out or out == "" else f"<p>{out}</p>"


def _v(mark: tuple[bool, str]) -> tuple[str, str]:
    ok, why = mark
    return ("pass" if ok else "fail", why)


def _md(gold: str, md: int) -> str:
    return code(gold) + (f" (md {md})" if md else "")


def verdict(
    label: str,
    mark: str,
    rule: str,
    gold: str,
    output: str,
    run: Run,
    *,
    show: str | None = None,
    why: bool = False,
) -> Case:
    assert mark in MARKS, mark
    return Case(label, rule, gold, show if show is not None else code(output), MARKS[mark], run, mark, why)


# ----------------------------------------------------------------------------------------------- test types


def text(label, mark, rule, gold, out, md=0, exact=False, **kw) -> Case:
    """`present` with a text arg; `exact` sets the arg's `exact_case`."""
    shown = _md(gold, md) + (" (exact case)" if exact else "")
    return verdict(
        label,
        mark,
        rule,
        shown,
        out,
        lambda: _v(text_claims.found(text_claims.Text(gold, md, (), exact), views.html(html(out)))),
        **kw,
    )


def blank(label, mark, rule, gold, out, printed=None, stops=(), from_markdown=False, **kw) -> Case:
    """`present` with `{"blank_after": true}`: nothing follows `gold`, the label. `printed` is the field's
    placeholder, `stops` the other fields' labels. `from_markdown`: `out` is markdown, turned to html as the
    harness does."""
    from omni_parse_bench.reading import markdown

    p = text_claims.Present(
        text_claims.Text(gold, 0),
        True,
        text_claims.Text(printed, 0) if printed else None,
        tuple(text_claims.Text(x, 0) for x in stops),
    )
    shown = (
        code(gold)
        + (f", printed {code(printed)}" if printed else "")
        + (f", stops {', '.join(code(x) for x in stops)}" if stops else "")
    )
    page = markdown.to_html(out) if from_markdown else out if "<" in out else f"<p>{out}</p>"
    return verdict(label, mark, rule, shown, out, lambda: _v(R.present(p, views.html(page))), **kw)


def number(label, mark, rule, gold, out, **kw) -> Case:
    """`present` with a number arg."""
    return verdict(
        label,
        mark,
        rule,
        code(gold),
        out,
        lambda: _v(text_claims.found(text_claims.Number(gold), views.html(html(out)))),
        **kw,
    )


def latex(label, mark, rule, gold, out, **kw) -> Case:
    """`present` with a latex arg."""
    return verdict(
        label,
        mark,
        rule,
        code(gold),
        out,
        lambda: _v(text_claims.found(text_claims.Latex(gold), views.html(html(out)))),
        **kw,
    )


def order(label, mark, rule, before, after, out, md=0, **kw) -> Case:
    gold = f"{code(before)} before {code(after)}" + (f" (md {md})" if md else "")
    return verdict(
        label,
        mark,
        rule,
        gold,
        out,
        lambda: _v(text_claims.order(text_claims.Order(before, after, md), views.html(html(out)))),
        **kw,
    )


def repeat(label, mark, rule, gold, count, out, **kw) -> Case:
    return verdict(
        label,
        mark,
        rule,
        f"{code(gold)} ×{count}",
        out,
        lambda: _v(
            repeat_runner.repeat(
                repeat_runner.Repeat(text_claims.Text(gold, 0), count), views.html(html(out))
            )
        ),
        **kw,
    )


def repeat_number(label, mark, rule, gold, count, out, **kw) -> Case:
    """`repeat` with a number arg."""
    return verdict(
        label,
        mark,
        rule,
        f"{code(gold)} ×{count}",
        out,
        lambda: _v(
            repeat_runner.repeat(repeat_runner.Repeat(text_claims.Number(gold), count), views.html(html(out)))
        ),
        **kw,
    )


def fmt(
    label,
    mark,
    rule,
    before,
    span,
    after,
    kinds,
    out,
    *,
    absent=False,
    md=0,
    from_markdown=False,
    off=(),
    **kw,
) -> Case:
    """`format`: the span carries `kinds` (or, with `absent`, none of them). `from_markdown`: `out` is
    markdown, turned to html as the harness does."""
    from omni_parse_bench.reading import markdown

    marks_, absent_ = ((), tuple(kinds)) if absent else (tuple(kinds), tuple(off))
    p = layout_format.Format(before or None, span, after or None, md, marks_, absent_)
    also = ", not " + " + ".join(off) if off else ""
    gold = (
        f"{'not ' if absent else ''}{' + '.join(kinds)}{also} on {code(span)}, "
        f"context {code(before + span + after)}" + (f" (md {md})" if md else "")
    )
    page = markdown.to_html(out) if from_markdown else html(out)
    return verdict(
        label, mark, rule, gold, out, lambda: _v(layout_format.format_mark(p, views.html(page))), **kw
    )


def near_empty(label, mark, rule, max_chars, out, **kw) -> Case:
    return verdict(
        label,
        mark,
        rule,
        f"at most {max_chars}",
        out,
        lambda: _v(empty_page.page_near_empty(empty_page.PageNearEmpty(max_chars), views.html(html(out)))),
        **kw,
    )


def verbatim(label, mark, rule, start, end, content, out, md=0, from_markdown=False, **kw) -> Case:
    """`verbatim`: `start` and `end` (None for the page start or end) and `content` (None for nothing).
    `from_markdown`: `out` is markdown, turned to html as the harness does."""
    from omni_parse_bench.reading import markdown

    shown = [
        f"{code(start) if start else 'page start'} … {code(end) if end else 'page end'}",
        code(content) if content else "nothing",
    ] + ([f"md {md}"] if md else [])
    page = markdown.to_html(out) if from_markdown else html(out)
    return verdict(
        label,
        mark,
        rule,
        ": ".join(shown[:2]) + (f" ({shown[2]})" if md else ""),
        out,
        lambda: _v(
            verbatim_runner.verbatim(verbatim_runner.Verbatim(start, end, content, md), views.html(page))
        ),
        **kw,
    )


# What a page with a `page_near_empty` test adds to a negative test's gold column.
BLANK_NOTE = ", on a page with a `page_near_empty` test"


def excess(label, mark, rule, gold, out, shown_gold=None, blank=False, **kw) -> Case:
    """`no_excess_repeats`: `gold` is the page's full text."""
    return verdict(
        label,
        mark,
        rule,
        (shown_gold or code(gold)) + (BLANK_NOTE if blank else ""),
        out,
        lambda: _v(R.run("no_excess_repeats", no_excess.NoExcessRepeats(gold), views.html(html(out)), blank)),
        **kw,
    )


def invented(label, mark, rule, gold, out, extra=(), shown_gold=None, **kw) -> Case:
    """`no_invented_text`: `gold` is the page's full text, `extra` the strings it lacks."""
    shown = (shown_gold or code(gold)) + (f", extra {', '.join(code(x) for x in extra)}" if extra else "")
    return verdict(
        label,
        mark,
        rule,
        shown,
        out,
        lambda: _v(
            R.run("no_invented_text", no_invented.NoInventedText(gold, tuple(extra)), views.html(html(out)))
        ),
        **kw,
    )


def absent(label, mark, rule, gold, out, md=0, from_markdown=False, blank=False, **kw) -> Case:
    """`present` with `{"absent": true}`: `gold` must not be found. `from_markdown`: `out` is markdown,
    turned to html as the harness
    does."""
    from omni_parse_bench.reading import markdown

    page = markdown.to_html(out) if from_markdown else html(out)
    return verdict(
        label,
        mark,
        rule,
        "not " + _md(gold, md) + (BLANK_NOTE if blank else ""),
        out,
        lambda: _v(
            R.run(
                "present",
                text_claims.Present(text_claims.Text(gold, md), absent=True),
                views.html(page),
                blank,
            )
        ),
        **kw,
    )


BLANK = ("heading", "table", "caption", "equation", "footnote", "list", "code")


def layout_absent(
    label,
    mark,
    rule,
    blocks: Sequence[tuple[str, tuple[float, ...], str]],
    kinds: Sequence[str] = BLANK,
    blank=False,
    **kw,
) -> Case:
    """`layout_absent` with `kinds` (by default the set for a blank page); `blocks` are (label, bbox,
    text)."""
    raw = [{"label": b, "bbox": list(box), "text": text} for b, box, text in blocks]
    shown = "; ".join(f"{b} {list(box)} {text!r}" for b, box, text in blocks) or "no blocks"
    named = ", ".join(code(k) for k in kinds)
    gold = "none of the blank-page set" if tuple(kinds) == BLANK else f"no {named}"
    gold += BLANK_NOTE if blank else ""
    t = layout_format.LayoutAbsent(tuple(kinds))
    return verdict(
        label,
        mark,
        rule,
        gold,
        "",
        lambda: _v(R.run("layout_absent", t, views.blocks(raw), blank)),
        show=code(shown) if blocks else shown,
        **kw,
    )


def cell(label, mark, rule, gold, out, md=0, headings=(), section=None, row_groups=(), **rel) -> Case:
    """`table_cell`; `out` is html, or a fixture name (`cell_fixture`) with optional replacements."""
    kw = {k: rel.pop(k) for k in ("show", "why") if k in rel}
    shapes = {k: next(iter(rel.pop(k))) for k in [k for k, v in rel.items() if isinstance(v, dict)]}
    shown = [_md(gold, md)] + [f"{k} {code(v)}" for k, v in rel.items()]
    shown += [f"{k} {code(v)}" for k, v in shapes.items()]
    shown += [f"headings {' > '.join(code(h) for h in headings)}"] if headings else []
    shown += [f"section {code(section)}"] if section else []
    shown += [f"row groups {' > '.join(code(g) for g in row_groups)}"] if row_groups else []
    t = table_cells.TableCell(gold, rel, md, tuple(headings), section, tuple(row_groups), shapes)
    return verdict(
        label, mark, rule, ", ".join(shown), out, lambda: _v(table_cells.table_cell(t, views.html(out))), **kw
    )


def _table_test(test_type, params, given, label, mark, rule, out, blank, **kw) -> Case:
    return verdict(
        label,
        mark,
        rule,
        given + (BLANK_NOTE if blank else ""),
        out,
        lambda: _v(R.run(test_type, params, views.html(out), blank)),
        **kw,
    )


def max_tables(label, mark, rule, out, tables, blank=False, **kw) -> Case:
    """`max_tables` at `tables`; `out` is html."""
    return _table_test(
        "max_tables",
        shape_runner.MaxTables(tables),
        f"`max_tables` {tables}",
        label,
        mark,
        rule,
        out,
        blank,
        **kw,
    )


def empty_cell_ratio(label, mark, rule, out, ratio, blank=False, **kw) -> Case:
    """`empty_cell_ratio` at `ratio`; `out` is html."""
    return _table_test(
        "empty_cell_ratio",
        shape_runner.EmptyCellRatio(ratio),
        f"`max_empty_cell_ratio` {ratio}",
        label,
        mark,
        rule,
        out,
        blank,
        **kw,
    )


def no_block_in_cell(label, mark, rule, out, blank=False, **kw) -> Case:
    """`no_block_in_cell`; `out` is html."""
    return _table_test(
        "no_block_in_cell",
        shape_runner.NoBlockInCell(),
        "`no_block_in_cell`",
        label,
        mark,
        rule,
        out,
        blank,
        **kw,
    )


def list_markers(label, mark, rule, items, out, **kw) -> Case:
    """`list_markers`: `items` are the texts of the list's items, without their markers."""
    t = format_structure.ListMarkers(tuple(items))
    return verdict(
        label,
        mark,
        rule,
        ", ".join(code(i) for i in items),
        out,
        lambda: _v(format_structure.list_markers(t, views.html(out))),
        **kw,
    )


def heading_levels(label, mark, rule, headings, depths, out, from_markdown=False, **kw) -> Case:
    """`heading_levels`: `headings` with their `depths` (0 is the highest); `out` is html (or markdown with
    `from_markdown`)."""
    from omni_parse_bench.reading import markdown
    from omni_parse_bench.scorers.unit_tests import headings as heading_runner

    page = markdown.to_html(out) if from_markdown else out
    t = heading_runner.HeadingLevels(tuple(headings), tuple(depths))
    shown = ", ".join(f"{code(h)} ({d})" for h, d in zip(headings, depths, strict=True))
    return verdict(
        label, mark, rule, shown, out, lambda: _v(heading_runner.heading_levels(t, views.html(page))), **kw
    )


def figure_text(
    label, mark, rule, gold, out, md=0, number=False, from_markdown=False, exact=False, latex=False, **kw
) -> Case:
    """`figure_text`: the claim is `present`'s, read with image alt text as text. `number`: `gold` is a
    number. `latex`: `gold` is latex. `exact`: the text's `exact_case`. `from_markdown`: `out` is markdown,
    turned to html as the harness does."""
    from omni_parse_bench.reading import markdown
    from omni_parse_bench.scorers.unit_tests import figure

    arg = (
        text_claims.Number(gold)
        if number
        else text_claims.Latex(gold)
        if latex
        else text_claims.Text(gold, md, (), exact)
    )
    page = markdown.to_html(out) if from_markdown else html(out)
    kind = "number " if number else "latex " if latex else ""
    shown = kind + _md(gold, md) + (" (exact case)" if exact else "")
    return verdict(
        label,
        mark,
        rule,
        shown,
        out,
        lambda: _v(figure.figure_text(figure.FigureText(arg), views.html(page))),
        **kw,
    )


def min_alt_images(label, mark, rule, minimum, out, from_markdown=False, **kw) -> Case:
    """`min_alt_images` at `minimum`; `out` is html (or markdown with `from_markdown`)."""
    from omni_parse_bench.reading import markdown
    from omni_parse_bench.scorers.unit_tests import figure

    page = markdown.to_html(out) if from_markdown else out
    return verdict(
        label,
        mark,
        rule,
        f"`min` {minimum}",
        out,
        lambda: _v(figure.min_alt_images(figure.MinAltImages(minimum), views.html(page))),
        **kw,
    )


PLACE = ((0.2, 0.2, 0.6, 0.25),)


def layout(
    label, mark, rule, kind, blocks: Sequence[tuple[str, tuple[float, ...]]], text: str = "", **kw
) -> Case:
    """`layout_kind` for a line whose place is `PLACE`; `blocks` are (label, bbox)."""
    raw = [{"label": b, "bbox": list(box), "text": text} for b, box in blocks]
    shown = "; ".join(f"{b} {list(box)}" for b, box in blocks) or "no blocks"
    t = layout_format.LayoutKind(text_claims.Text("x", 0, PLACE), kind)
    return verdict(
        label,
        mark,
        rule,
        code(kind),
        "",
        lambda: _v(layout_format.layout_kind(t, views.blocks(raw))),
        show=code(shown) if blocks else shown,
        **kw,
    )


# ----------------------------------------------------------------------------------------------- readings


def reading(label: str, rule: str, shown: str, expect: str, run: Callable[[], str]) -> Case:
    return Case(label, rule, shown, "", expect, lambda: (run(), ""))


def folds(label: str, rule: str, out: str, expect: str, show: str | None = None) -> Case:
    """What an html output reads as after `fold` (the text every text test compares)."""
    return reading(
        label,
        rule,
        show if show is not None else code(out),
        expect,
        lambda: fold.fold(views.html(html(out)).text),
    )


def gold_number(label: str, rule: str, gold: str, expect: str) -> Case:
    """How a gold number is read: its digits ("." the decimal point), or "refused" when it does not load."""

    def run() -> str:
        n = numbers.number(gold)
        return "refused" if n is None else ("-" if n.negative else "") + n.core + ("%" if n.percent else "")

    return reading(label, rule, code(gold), expect, run)


# ----------------------------------------------------------------------------------------------- rendering


def show_result(c: Case, result: str, detail: str) -> str:
    if c.mark == "":
        return code(result)
    return f"{result}: {code(detail)}" if c.why and result == "fail" else result


HEADERS = {
    "verdict": "| | difference | gold | output | verdict | case |\n|---|---|---|---|---|---|\n",
    "reading": "| rule | input | reads as | case |\n|---|---|---|---|\n",
}


def relations_of() -> dict[str, list[str]]:
    """Each case label's relations, the inverse of tests/metamorphic/relation_cases.json."""
    import json

    path = Path(__file__).resolve().parents[1] / "metamorphic" / "relation_cases.json"
    inverse: dict[str, list[str]] = {}
    for m, labels in json.loads(path.read_text(encoding="utf-8")).items():
        for label in labels:
            inverse.setdefault(label, []).append(m)
    return inverse


def shown_by(label: str, of: dict[str, list[str]]) -> str:
    return f"`{label}`" + (f" ({', '.join(of[label])})" if label in of else "")


def render(t: Table, results: dict[str, tuple[str, str]]) -> str:
    rows = []
    of = relations_of()
    for c in t.cases:
        r = show_result(c, *results[c.label])
        if t.kind == "verdict":
            rows.append(f"| {c.mark} | {c.rule} | {c.gold} | {c.output} | {r} | {shown_by(c.label, of)} |")
        else:
            rows.append(f"| {c.rule} | {c.gold} | {r} | {shown_by(c.label, of)} |")
    return HEADERS[t.kind] + "\n".join(rows) + "\n"


CITE = re.compile(r"\(cases? (`?[a-z0-9-]+`?(?:, `?[a-z0-9-]+`?)*)\)")


def cited(markdown: str) -> list[str]:
    """The case labels a page cites in prose, as `(case label)` or `(cases a, b)`."""
    return [x.strip(" `") for m in CITE.finditer(markdown) for x in m[1].split(",")]
