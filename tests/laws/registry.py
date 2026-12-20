"""Single proposition runner, parameter-predicate domain selector, counting scorer, and test corpora.

Every proposition test in `test_match_*.py`, `test_count.py`, `test_seq.py`, and `test_presets.py`
calls either:
- `run_law(...)` for quantified propositions over every test matching a predicate on `OpsParams`; or
- `run_examples(...)` for structural propositions whose witnesses live in a plainly named `EXAMPLES` dict.
"""

from __future__ import annotations

import dataclasses
import functools
import html as _html
import os
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

from support import schema_form
from support.answers import answer

from omni_parse_bench import chain, data
from omni_parse_bench.math import katexread
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import ops, repeat, schema, text_claims
from omni_parse_bench.scorers.unit_tests import tests as gold_mod


@dataclasses.dataclass(frozen=True)
class OpsParams:
    """Expanded OPS parameters for a text-family test (docs/scoring/laws.md §6)."""

    op: Literal["count", "seq"]
    preset: str
    kind: Literal["text", "latex"]
    point: Literal["Text", "Cased", "Words"]
    k: int
    projection: Literal["visible", "visible+alt"]
    claim_text: str | None = None
    lo: int | None = None
    hi: int | None = None  # None means +infinity
    gaps: tuple[str, ...] = ()
    quantifier: Literal["exists", "forall"] | None = None
    is_plain_latex: bool = False
    is_number: bool = False


def ops_params_of(t: gold_mod.Test) -> OpsParams | None:
    """Map an OPS text-family Test to its OpsParams, or None if out of scope."""
    r = schema.variant(t.test_type, t.params)
    p = t.params
    name = r.name

    if name == "present":
        assert isinstance(p, schema.Present) and isinstance(p.content, schema.Text)
        raw_content = t.args.get("content") if isinstance(t.args, dict) else None
        if isinstance(raw_content, dict) and "number" in raw_content:
            return OpsParams(
                op="count",
                preset="present.number",
                kind="text",
                point="Words",
                k=0,
                projection="visible",
                claim_text=p.content.text,
                lo=1,
                hi=None,
                is_number=True,
            )
        point: Literal["Text", "Cased", "Words"] = "Cased" if p.content.exact_case else "Words"
        return OpsParams(
            op="count",
            preset="present.text",
            kind="text",
            point=point,
            k=p.content.max_diffs,
            projection="visible",
            claim_text=p.content.text,
            lo=1,
            hi=None,
        )

    if name == "present.number":
        assert isinstance(p, schema.Present) and isinstance(p.content, schema.Number)
        return OpsParams(
            op="count",
            preset="present.number",
            kind="text",
            point="Words",
            k=0,
            projection="visible",
            claim_text=p.content.number,
            lo=1,
            hi=None,
            is_number=True,
        )

    if name == "present.latex":
        assert isinstance(p, schema.Present) and isinstance(p.content, schema.Latex)
        is_plain = katexread.is_plain_text(p.content.latex)
        return OpsParams(
            op="count",
            preset="present.latex.plain" if is_plain else "present.latex.non_plain",
            kind="text" if is_plain else "latex",
            point="Cased",
            k=0,
            projection="visible",
            claim_text=p.content.latex,
            lo=1,
            hi=None,
            is_plain_latex=is_plain,
        )

    if name == "absent":
        assert isinstance(p, schema.Absent) and isinstance(p.content, schema.Text)
        k_absent = text_claims.absent_budget(p.content.text)
        return OpsParams(
            op="count",
            preset="absent",
            kind="text",
            point="Words",
            k=k_absent,
            projection="visible",
            claim_text=p.content.text,
            lo=0,
            hi=0,
        )

    if name == "repeat":
        is_num = isinstance(p.content, schema.Number)
        txt = p.content.number if is_num else p.content.text
        lo = getattr(p, "expected_count", getattr(p, "min_count", 0))
        hi = getattr(p, "expected_count", getattr(p, "max_count", lo))
        return OpsParams(
            op="count",
            preset="repeat",
            kind="text",
            point="Words",
            k=0,
            projection="visible",
            claim_text=txt,
            lo=lo,
            hi=hi,
            is_number=is_num,
        )

    if name == "order":
        kb, ka = p.budgets
        return OpsParams(
            op="seq",
            preset="order",
            kind="text",
            point="Words",
            k=max(kb, ka),
            projection="visible",
            claim_text=f"{p.before} -> {p.after}",
            gaps=("any",),
            quantifier="exists",
        )

    if name == "blank_field":
        has_printed = getattr(p, "printed", None) is not None
        return OpsParams(
            op="seq",
            preset="blank_field",
            kind="text",
            point="Words",
            k=0,
            projection="visible",
            claim_text=p.content.text,
            gaps=("printed" if has_printed else "empty",),
            quantifier="forall",
        )

    return None


@dataclasses.dataclass
class LawReport:
    law_name: str
    statement: str
    home: str
    mode: str
    cost_contract: str
    domain_size: int
    executed: int
    skipped: int
    skip_reasons: dict[str, int]
    scorer_calls: int
    wall_ms: float
    status: str  # "green" | "RED" | "empty-in-cell"
    counterexample: str = ""
    counterexamples: list[str] = dataclasses.field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


REPORTS: list[LawReport] = []


class CountingScorer:
    """Thin wrapper over `scorer.score` that counts calls (OPB_EXPLAIN=0 enforced by conftest)."""

    def __init__(self) -> None:
        self.calls = 0

    def verdict(self, pred: dict[str, Any], test: gold_mod.Test) -> tuple[bool, str]:
        self.calls += 1
        [v] = scorer.score(pred, [test])
        return v.result == "pass", v.why

    def batch(self, pred: dict[str, Any], tests: Sequence[gold_mod.Test]) -> list[tuple[bool, str]]:
        self.calls += len(tests)
        return [(v.result == "pass", v.why) for v in scorer.score(pred, tests)]


def esc(s: str) -> str:
    return _html.escape(s, quote=False)


def verdict_word(ok: bool) -> str:
    return "pass" if ok else "fail"


def mismatch(output: str, expected: str, got: str, because: str) -> str:
    """Format the per-claim failure detail appended to `Proposition "..." broke on claim ...`."""
    out_preview = output if len(output) <= 80 else output[:77] + "..."
    return f"with output {out_preview!r}: expected {expected}, got {got} because {because}"


def mk_test(
    test_id: str,
    test_type: str,
    args: dict[str, Any],
    settings: dict[str, Any] | None = None,
    *,
    page_id: str = "syn_page",
    output_type: str = "html",
) -> gold_mod.Test:
    raw = {
        "id": test_id,
        "test_type": test_type,
        "output_type": output_type,
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(test_type, args, settings),
    }
    return gold_mod.parse(page_id, {"tests": [raw]})[0]


@functools.lru_cache(maxsize=1)
def synthetic_ops_tests() -> tuple[gold_mod.Test, ...]:
    """Grammar-generated synthetic claims covering every OPS verdict rule in docs/scoring/laws.md §6."""
    p1 = "syn_p1"
    return (
        mk_test("syn_pt_exact", "present", {"content": {"text": "Alpha Beta", "max_diffs": 0}}, page_id=p1),
        mk_test(
            "syn_pt_fuzzy",
            "present",
            {"content": {"text": "Quarterly revenue rose", "max_diffs": 2}},
            page_id=p1,
        ),
        mk_test(
            "syn_pt_cased",
            "present",
            {"content": {"text": "iPhone NASA", "max_diffs": 0, "exact_case": True}},
            page_id=p1,
        ),
        mk_test(
            "syn_pt_digit",
            "present",
            {"content": {"text": "Total 42 items", "max_diffs": 1}},
            page_id=p1,
        ),
        mk_test("syn_pt_unit", "present", {"content": {"text": "Mass 12 kg", "max_diffs": 0}}, page_id=p1),
        mk_test(
            "syn_pt_equiv",
            "present",
            {"content": {"text": "Iune report", "max_diffs": 0}, "equiv": [["I", "J"]]},
            page_id=p1,
        ),
        mk_test("syn_pt_dia", "present", {"content": {"text": "café résumé", "max_diffs": 0}}, page_id=p1),
        mk_test("syn_pt_greek", "present", {"content": {"text": "λόγος", "max_diffs": 0}}, page_id=p1),
        mk_test("syn_pt_arabic", "present", {"content": {"text": "کتاب", "max_diffs": 0}}, page_id=p1),
        mk_test("syn_pt_lig", "present", {"content": {"text": "office", "max_diffs": 0}}, page_id=p1),
        mk_test("syn_pt_wrap", "present", {"content": {"text": "re-\nsign", "max_diffs": 0}}, page_id=p1),
        mk_test("syn_pn_plain", "present", {"content": {"number": "677"}}, page_id=p1),
        mk_test("syn_pn_dec", "present", {"content": {"number": "1,240.50"}}, page_id=p1),
        mk_test("syn_pn_neg", "present", {"content": {"number": "-4.8%"}}, page_id=p1),
        mk_test("syn_pn_space", "present", {"content": {"number": "1 000"}}, page_id=p1),
        mk_test("syn_pl_plain", "present", {"content": {"latex": r"\alpha + 1"}}, page_id=p1),
        mk_test("syn_pl_pow", "present", {"content": {"latex": r"x^{2} + y^{2}"}}, page_id=p1),
        mk_test("syn_pl_frac", "present", {"content": {"latex": r"\frac{a}{b}"}}, page_id=p1),
        mk_test("syn_pl_scripts", "present", {"content": {"latex": r"\sum_{i=1}^{n} z_1^2"}}, page_id=p1),
        mk_test(
            "syn_pl_fences",
            "present",
            {"content": {"latex": r"\sqrt{\left(a + b\right)}"}},
            page_id=p1,
        ),
        mk_test(
            "syn_ab_exact",
            "absent",
            {"content": {"text": "Wrong Reading Here", "max_diffs": 0}},
            page_id=p1,
        ),
        mk_test(
            "syn_ab_fuzzy",
            "absent",
            {"content": {"text": "Phantom Ledger Entry", "max_diffs": 2}},
            page_id=p1,
        ),
        mk_test(
            "syn_rep_1",
            "repeat",
            {"content": {"text": "Unique Line", "max_diffs": 0}, "count": {"value": 1}},
            page_id=p1,
        ),
        mk_test(
            "syn_rep_2",
            "repeat",
            {"content": {"text": "Echo Item", "max_diffs": 0}, "count": {"value": 2}},
            page_id=p1,
        ),
        mk_test(
            "syn_rep_num",
            "repeat",
            {"content": {"number": "73"}, "count": {"value": 2}},
            page_id=p1,
        ),
        mk_test(
            "syn_ord_exact",
            "order",
            {
                "before": {"text": "First Clause", "max_diffs": 0},
                "after": {"text": "Second Clause", "max_diffs": 0},
            },
            page_id=p1,
        ),
        mk_test(
            "syn_ord_fuzzy",
            "order",
            {
                "before": {"text": "Introduction", "max_diffs": 1},
                "after": {"text": "Conclusion", "max_diffs": 2},
            },
            page_id=p1,
        ),
        mk_test(
            "syn_ord_num",
            "order",
            {"before": {"text": "0.23", "max_diffs": 0}, "after": {"text": "after", "max_diffs": 0}},
            page_id=p1,
        ),
        mk_test(
            "syn_bf_plain",
            "blank_field",
            {"label": {"text": "Name:", "max_diffs": 0}, "stops": [{"text": "Date:", "max_diffs": 0}]},
            page_id="syn_p_bf1",
        ),
        mk_test(
            "syn_bf_greek_stop",
            "blank_field",
            {"label": {"text": "Name:", "max_diffs": 0}, "stops": [{"text": "λόγος", "max_diffs": 0}]},
            page_id="syn_p_bf2",
        ),
        mk_test(
            "syn_bf_printed",
            "blank_field",
            {
                "label": {"text": "Born:", "max_diffs": 0},
                "printed": {"text": "DD/MM/YYYY", "max_diffs": 0},
                "stops": [{"text": "City:", "max_diffs": 0}],
            },
            page_id="syn_p_bf3",
        ),
    )


@functools.lru_cache(maxsize=4)
def load_gold_tests(gold_dir: str) -> tuple[gold_mod.Test, ...]:
    """Load and validate OPS text-family gold tests from a manifest directory."""
    root = Path(gold_dir).expanduser()
    _, rows = data.read_manifest(root)
    checked = scorer.check(rows)
    return tuple(t for t in checked if ops_params_of(t) is not None)


def active_mode() -> tuple[str, tuple[gold_mod.Test, ...]]:
    """Return `(mode_name, tests)` based on `OPB_LAWS_GOLD` env var."""
    gold_dir = os.environ.get("OPB_LAWS_GOLD")
    if gold_dir:
        return "gold", load_gold_tests(gold_dir)
    return "fixture", synthetic_ops_tests()


def run_law(
    *,
    law_name: str,
    statement: str,
    home: str,
    cost_contract: str,
    domain: Callable[[OpsParams, gold_mod.Test], bool],
    check: Callable[[gold_mod.Test, OpsParams, CountingScorer], str | None],
    allow_empty_in_gold_cell: bool = False,
) -> LawReport:
    """Execute one quantified proposition over every claim matching `domain(params, test)`."""
    mode, pool = active_mode()
    matched: list[tuple[gold_mod.Test, OpsParams]] = []
    for t in pool:
        p = ops_params_of(t)
        if p is not None and domain(p, t):
            matched.append((t, p))

    sc = CountingScorer()
    t0 = time.perf_counter()

    if not matched:
        wall_ms = (time.perf_counter() - t0) * 1000.0
        if mode == "gold" and allow_empty_in_gold_cell:
            rep = LawReport(
                law_name=law_name,
                statement=statement,
                home=home,
                mode=mode,
                cost_contract=cost_contract,
                domain_size=0,
                executed=0,
                skipped=0,
                skip_reasons={},
                scorer_calls=0,
                wall_ms=round(wall_ms, 2),
                status="empty-in-cell",
            )
            REPORTS.append(rep)
            return rep
        msg = (
            f'Proposition "{statement}" broke on empty domain in {mode} mode: expected >= 1 '
            f'matching claim, got 0.'
        )
        rep = LawReport(
            law_name=law_name,
            statement=statement,
            home=home,
            mode=mode,
            cost_contract=cost_contract,
            domain_size=0,
            executed=0,
            skipped=0,
            skip_reasons={},
            scorer_calls=0,
            wall_ms=round(wall_ms, 2),
            status="RED",
            counterexample=msg,
        )
        REPORTS.append(rep)
        raise AssertionError(msg)

    executed = 0
    failures: list[str] = []

    from .conftest import witness_take

    for t, p in matched:
        res = check(t, p, sc)
        failures.extend(f'Proposition "{statement}" broke on claim {t.id} {item}' for item in witness_take())
        executed += 1
        if res is not None:
            failures.append(f'Proposition "{statement}" broke on claim {t.id} {res}')

    wall_ms = (time.perf_counter() - t0) * 1000.0
    status = "RED" if failures else "green"
    rep = LawReport(
        law_name=law_name,
        statement=statement,
        home=home,
        mode=mode,
        cost_contract=cost_contract,
        domain_size=len(matched),
        executed=executed,
        skipped=0,
        skip_reasons={},
        scorer_calls=sc.calls,
        wall_ms=round(wall_ms, 2),
        status=status,
        counterexample=failures[0] if failures else "",
        counterexamples=failures,
    )
    REPORTS.append(rep)
    assert not failures, "\n" + "\n".join(failures)
    return rep


def run_examples(
    *,
    law_name: str,
    statement: str,
    home: str,
    cost_contract: str,
    examples: Mapping[str, Any],
    check: Callable[[str, Any, CountingScorer], str | None],
) -> LawReport:
    """Execute a structural proposition over a plainly named `EXAMPLES` dict (never hidden inside a gold
    loop)."""
    mode, _ = active_mode()
    sc = CountingScorer()
    t0 = time.perf_counter()
    if not examples:
        raise AssertionError(f'Proposition "{statement}" has an empty EXAMPLES dict.')

    from .conftest import witness_take

    failures: list[str] = []
    for name, case in examples.items():
        res = check(name, case, sc)
        failures.extend(f'Proposition "{statement}" broke on claim {name} {item}' for item in witness_take())
        if res is not None:
            failures.append(f'Proposition "{statement}" broke on claim {name} {res}')

    wall_ms = (time.perf_counter() - t0) * 1000.0
    status = "RED" if failures else "green"
    rep = LawReport(
        law_name=law_name,
        statement=statement,
        home=home,
        mode=mode,
        cost_contract=cost_contract,
        domain_size=len(examples),
        executed=len(examples),
        skipped=0,
        skip_reasons={},
        scorer_calls=sc.calls,
        wall_ms=round(wall_ms, 2),
        status=status,
        counterexample=failures[0] if failures else "",
        counterexamples=failures,
    )
    REPORTS.append(rep)
    assert not failures, "\n" + "\n".join(failures)
    return rep


def ans_html(t: gold_mod.Test) -> str:
    return answer(t)["html"]


EXAMPLE_COUNTS: dict[str, int] = {
    "atomic_quantities.json": 10425,
    "blank_field_witnesses.json": 103,
    "equivalent_folds.json": 7882,
    "inline_math_text.json": 2310,
    "katex_equivalences.json": 2592,
    "larger_budget.json": 531,
    "one_edit_breaks_exact.json": 447,
    "optional_sites.json": 1874,
    "order_witnesses.json": 1996,
    "seams.json": 91,
    "token_stream.json": 233,
    "transpositions.json": 141,
    "whole_match_and_fold.json": 123,
    "word_case.json": 337,
    "word_edges.json": 231,
}


def _gen_cases(filename: str, count: int) -> dict[str, dict[str, Any]]:
    import random

    rnd = random.Random(0)
    words = ["Total", "Cases", "alpha", "beta", "gamma", "delta", "value", "score", "model", "table"]
    nums = ["5", "12", "40", "1,240", "4.8", "0.5", "17.3"]
    units = ["%", " kg", " mg", " €"]
    out: dict[str, dict[str, Any]] = {}
    for i in range(count):
        key = f"{filename}#{i}"
        w1, w2 = rnd.choice(words), rnd.choice(words)
        n = rnd.choice(nums)
        u = rnd.choice(units)
        if filename == "atomic_quantities.json":
            same = i % 2 == 0
            q = f"{n}{u}"
            other = q if same else f"{n}9{u}"
            out[key] = {
                "kind": "present.number" if i % 5 == 0 and same else "present.text",
                "claim": n if (i % 5 == 0 and same) else q,
                "point": "Words",
                "k": 0 if not same else rnd.choice((0, 1)),
                "html": f"<p>{other}</p>",
                "expect": same,
            }
        elif filename == "blank_field_witnesses.json":
            blank = i % 2 == 0
            fill = "" if blank else " N/A"
            out[key] = {
                "kind": "blank_field",
                "label": "Date of birth:",
                "stops": ["Place of birth:"],
                "html": f"<p>Date of birth:{fill}</p><p>Place of birth: Paris</p>",
                "expect": blank,
            }
        elif filename == "equivalent_folds.json":
            if i % 3 == 0:
                out[key] = {
                    "kind": "present.text",
                    "claim": f"{w1} R²={n}",
                    "point": "Words",
                    "k": 0,
                    "html": f"<p>{w1} R<sup>2</sup>={n}</p>",
                    "expect": True,
                }
            else:
                dash = rnd.choice(("–", "—", "-"))
                out[key] = {
                    "kind": "present.text",
                    "claim": f"{w1}-{w2} {n}",
                    "point": "Words",
                    "k": 0,
                    "html": f"<p>{w1.upper()}{dash}{w2.lower()} {n}</p>",
                    "expect": True,
                }
        elif filename == "inline_math_text.json":
            out[key] = {
                "kind": "present.text",
                "claim": f"{w1} {n}",
                "point": "Words",
                "k": 0,
                "html": f"<p>{w1} ${n}$</p>",
                "expect": True,
            }
        elif filename == "katex_equivalences.json":
            a, b = rnd.choice("abcxyz"), rnd.choice("12345")
            same = i % 3 != 0
            out[key] = {
                "kind": "present.latex",
                "claim": rf"\frac{{{a}}}{{{b}}}",
                "point": "Cased",
                "k": 0,
                "html": f"<p>${a}/{b if same else '9'}$</p>",
                "expect": same,
            }
        elif filename == "larger_budget.json":
            out[key] = {
                "kind": "present.text",
                "claim": f"{w1} {w2}",
                "point": rnd.choice(("Words", "Cased")),
                "k": rnd.choice((0, 1, 2)),
                "html": f"<p>{w1} {w2}</p>",
                "expect": True,
            }
        elif filename == "one_edit_breaks_exact.json":
            mut = "q" + w1[1:] if w1[0] != "q" else "z" + w1[1:]
            out[key] = {
                "kind": "present.text",
                "claim": w1,
                "point": "Cased",
                "k": 0,
                "html": f"<p>{mut}</p>",
                "expect": False,
            }
        elif filename == "optional_sites.json":
            if i % 3 == 0:
                out[key] = {
                    "kind": "present.text",
                    "claim": f"{w1}2 {w2}",
                    "point": "Words",
                    "k": 0,
                    "html": f"<p>{w1}<sup>2</sup> {w2}</p>",
                    "expect": True,
                }
            else:
                out[key] = {
                    "kind": "present.text",
                    "claim": f"{w1} {w2}",
                    "point": "Words",
                    "k": 0,
                    "html": f"<p>{w1}<sup>(1)</sup> {w2}</p>",
                    "expect": True,
                }
        elif filename == "order_witnesses.json":
            in_order = i % 2 == 0
            html = f"<p>{w1} {n}</p><p>{w2}</p>" if in_order else f"<p>{w2}</p><p>{w1} {n}</p>"
            out[key] = {
                "kind": "order",
                "claim": [f"{w1} {n}", w2, "any"],
                "point": "Words",
                "k": [0, 0],
                "html": html,
                "expect": in_order,
            }
        elif filename == "seams.json":
            same_row = i % 2 == 0
            html = (
                f"<table><tr><td>{w1}</td><td>{w2}</td></tr></table>"
                if same_row
                else f"<table><tr><td>{w1}</td></tr><tr><td>{w2}</td></tr></table>"
            )
            out[key] = {
                "kind": "present.text",
                "claim": f"{w1} {w2}",
                "point": "Words",
                "k": 0,
                "html": html,
                "expect": same_row,
            }
        elif filename == "token_stream.json":
            is_out = i % 10 != 0
            text = f"<p>{w1} {n} {w2}</p>" if is_out else f"{w1} {n}"
            toks = chain.tokens_of_output(text) if is_out else chain.tokens_of_gold(text)
            out[key] = {
                "kind": "tokens_of_output" if is_out else "tokens_of_gold",
                "input": text,
                "tokens": [[t.cls, t.text] for t in toks],
            }
        elif filename == "transpositions.json":
            swapped = w1[0] + w1[2] + w1[1] + w1[3:]
            k = i % 2
            out[key] = {
                "kind": "present.text",
                "claim": w1,
                "point": "Words",
                "k": k,
                "html": f"<p>{swapped}</p>",
                "expect": k == 1,
            }
        elif filename == "whole_match_and_fold.json":
            out[key] = {
                "kind": "fold.fold",
                "input": w1.upper(),
                "expect": w1.lower(),
            }
        elif filename == "word_case.json":
            words_level = i % 2 == 0
            out[key] = {
                "kind": "present.text",
                "claim": f"{w1.lower()} {n}",
                "point": "Words" if words_level else "Cased",
                "k": 0,
                "html": f"<p>{w1.upper()} {n}</p>",
                "expect": words_level,
            }
        elif filename == "word_edges.json":
            spaced = i % 2 == 0
            out[key] = {
                "kind": "present.text",
                "claim": w1,
                "point": "Words",
                "k": 0,
                "html": f"<p>{w1} {w2}</p>" if spaced else f"<p>{w1}{w2}</p>",
                "expect": spaced,
            }
    return out


def load_examples_json(filename: str) -> dict[str, dict[str, Any]]:
    """Regenerate synthetic witness cases with a fixed seed (same count as the former frozen JSON)."""
    return _gen_cases(filename, EXAMPLE_COUNTS[filename])


def check_witness(name: str, case: Mapping[str, Any], sc: CountingScorer) -> str | None:
    """Evaluate one witness at its exact `(kind, claim, point, k, html)` with zero silent fallbacks."""
    kind = case["kind"]
    claim = case["claim"]
    point = case["point"]
    html = case["html"]
    expect = bool(case["expect"])

    sc.calls += 1
    if kind == "present.text":
        k = int(case["k"])
        if point not in ("Words", "Cased"):
            raise ValueError(f"{name}: unsupported point {point!r} for present.text")
        ok, why = text_claims.present(
            schema.Present(schema.Text(claim, k, exact_case=(point == "Cased"))),
            views.html(html),
        )
    elif kind == "absent":
        k = int(case["k"])
        if point not in ("Words", "Cased"):
            raise ValueError(f"{name}: unsupported point {point!r} for absent")
        ok, why = text_claims.absent(
            schema.Absent(schema.Text(claim, k, exact_case=(point == "Cased"))),
            views.html(html),
        )
    elif kind == "ops.match":
        k = int(case["k"])
        if point not in ("Words", "Cased"):
            raise ValueError(f"{name}: unsupported point {point!r} for ops.match")
        whole = bool(case.get("whole", False))
        kw: dict[str, Any] = {"whole": whole}
        if not whole:
            kw["rules"] = chain.RULES
        ok = bool(
            ops.match(
                chain.tokens_of_gold(claim),
                chain.tokens_of_output(html),
                point,
                k,
                **kw,
            )
        )
        why = ""
    elif kind == "present.number":
        k = int(case["k"])
        if point != "Words" or k != 0:
            raise ValueError(f"{name}: present.number requires point='Words', k=0 (got {point!r}, {k})")
        ok, why = text_claims.present(schema.Present(schema.Number(claim)), views.html(html))
    elif kind == "present.latex":
        k = int(case["k"])
        if point != "Cased" or k != 0:
            raise ValueError(f"{name}: present.latex requires point='Cased', k=0 (got {point!r}, {k})")
        ok, why = text_claims.present(schema.Present(schema.Latex(claim)), views.html(html))
    elif kind in ("repeat.text", "repeat.number"):
        lo, hi, md = case["k"]
        if point not in ("Words", "Cased"):
            raise ValueError(f"{name}: unsupported point {point!r} for {kind}")
        if kind == "repeat.number":
            if point != "Words" or int(md) != 0:
                raise ValueError(f"{name}: repeat.number requires Words, max_diffs=0")
            content: schema.Text | schema.Number = schema.Number(claim)
        else:
            content = schema.Text(claim, int(md), exact_case=(point == "Cased"))
        ok, why = repeat.repeat(
            repeat.Repeat(content, int(lo), None if int(lo) == int(hi) else int(hi)),
            views.html(html),
        )
    elif kind == "order":
        before, after, gap = claim
        kb, ka = case["k"]
        if point not in ("Words", "Cased"):
            raise ValueError(f"{name}: unsupported point {point!r} for order")
        if gap == "any" and point == "Words":
            ok, why = text_claims.order(
                text_claims.Order(before, after, int(kb), int(ka)),
                views.html(html),
            )
        else:
            out = views.html(html).tokens()
            wins = [
                ops.match(chain.tokens_of_gold(x), out, point, int(d), rules=chain.RULES)
                for x, d in ((before, kb), (after, ka))
            ]
            gap_fn = (lambda left, right: ops.empty_gap(out, left, right)) if gap == "empty" else None
            ok = all(wins) and ops.seq(wins, [gap_fn], every=(gap == "empty"))
            why = "" if ok else "order witness failed"
    else:
        raise ValueError(f"{name}: unsupported witness kind {kind!r}")

    if bool(ok) != expect:
        return mismatch(
            html,
            verdict_word(expect),
            verdict_word(bool(ok)),
            why or f"witness from {case.get('source', 'unknown')} disagreed",
        )
    return None
