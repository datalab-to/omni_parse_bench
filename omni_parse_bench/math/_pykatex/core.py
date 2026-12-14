# Vendored from https://github.com/datalab-to/pykatex at commit 0d2de8396682032c4917a6324d0492364cdc0662
# (pykatex 0.2.0, pykatex/core.py). Datalab-owned code, vendored under OPB's license (Apache-2.0).
# Only the Python runtime OPB needs: the KaTeX bundle is OPB's own (math/katex/katex.js, passed as katex_js=).
# Changes from upstream: imports are relative.
"""Standalone Python interface to KaTeX via QuickJS.

Mental model: ``Options`` mirrors KaTeX's JavaScript settings with KaTeX's own
defaults, ``Limits`` bounds QuickJS execution time, memory, and stack depth, and
``render`` executes
against thread-local QuickJS runtimes so multi-threaded callers scale across CPU
cores without sharing mutable JS state.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
import math
from pathlib import Path
from typing import Any, Literal, overload

from . import _runtime

BundleError = _runtime.BundleError
Limits = _runtime.Limits

OutputMode = Literal["html", "mathml", "htmlAndMathml"]
StrictMode = Literal["warn", "ignore", "error"] | bool

_VALID_OUTPUTS = frozenset(("html", "mathml", "htmlAndMathml"))
_UNSET: Any = object()


@dataclass(frozen=True, slots=True)
class KaTeXWarning:
    """A strict-mode warning emitted by KaTeX."""

    code: str
    message: str


def _check_non_negative_number(name: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite non-negative number, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative number, got {value!r}")


@dataclass(frozen=True, slots=True)
class Options:
    """KaTeX options with KaTeX's own defaults."""

    display_mode: bool = False
    output: OutputMode = "htmlAndMathml"
    leqno: bool = False
    fleqn: bool = False
    throw_on_error: bool = True
    error_color: str = "#cc0000"
    macros: Mapping[str, str] | None = None
    min_rule_thickness: float | None = None
    color_is_text_color: bool = False
    max_size: float | None = None
    max_expand: int = 1000
    strict: StrictMode = "warn"
    trust: bool = False
    mhchem: bool = False

    def __post_init__(self) -> None:
        if self.output not in _VALID_OUTPUTS:
            raise ValueError(f"invalid output {self.output!r}; expected one of {sorted(_VALID_OUTPUTS)}")
        if not (isinstance(self.strict, bool) or self.strict in ("warn", "ignore", "error")):
            raise ValueError(
                f"invalid strict mode {self.strict!r}; expected 'warn', 'ignore', 'error', or bool"
            )
        if isinstance(self.max_expand, bool) or not isinstance(self.max_expand, int) or self.max_expand < 0:
            raise ValueError(f"max_expand must be a non-negative int, got {self.max_expand!r}")
        if self.min_rule_thickness is not None:
            _check_non_negative_number("min_rule_thickness", self.min_rule_thickness)
        if self.max_size is not None:
            _check_non_negative_number("max_size", self.max_size)
        if self.macros is not None:
            if not isinstance(self.macros, Mapping):
                raise TypeError(
                    f"macros must be a Mapping[str, str] or None, got {type(self.macros).__name__}"
                )
            for k, v in self.macros.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    raise TypeError(f"macros entries must map str to str, got ({k!r}: {v!r})")


DEFAULT_OPTIONS = Options()


@dataclass(frozen=True, slots=True)
class RenderResult:
    """Rendered KaTeX output paired with any strict-mode warnings."""

    output: str
    warnings: tuple[KaTeXWarning, ...] = ()


class KaTeXError(ValueError):
    """Raised when KaTeX fails to parse or render an equation."""

    def __init__(
        self,
        message: str,
        *,
        tex: str,
        warnings: tuple[KaTeXWarning, ...] = (),
    ) -> None:
        super().__init__(message)
        self.tex = tex
        self.warnings = warnings


def _resolve_options(
    options: Options | None,
    *,
    display_mode: Any = _UNSET,
    output: Any = _UNSET,
    leqno: Any = _UNSET,
    fleqn: Any = _UNSET,
    throw_on_error: Any = _UNSET,
    error_color: Any = _UNSET,
    macros: Any = _UNSET,
    min_rule_thickness: Any = _UNSET,
    color_is_text_color: Any = _UNSET,
    max_size: Any = _UNSET,
    max_expand: Any = _UNSET,
    strict: Any = _UNSET,
    trust: Any = _UNSET,
    mhchem: Any = _UNSET,
) -> Options:
    base = DEFAULT_OPTIONS if options is None else options
    updates = {
        k: v
        for k, v in (
            ("display_mode", display_mode),
            ("output", output),
            ("leqno", leqno),
            ("fleqn", fleqn),
            ("throw_on_error", throw_on_error),
            ("error_color", error_color),
            ("macros", macros),
            ("min_rule_thickness", min_rule_thickness),
            ("color_is_text_color", color_is_text_color),
            ("max_size", max_size),
            ("max_expand", max_expand),
            ("strict", strict),
            ("trust", trust),
            ("mhchem", mhchem),
        )
        if v is not _UNSET
    }
    return replace(base, **updates) if updates else base


def _js_options(opts: Options) -> dict[str, Any]:
    out: dict[str, Any] = {
        "displayMode": opts.display_mode,
        "output": opts.output,
        "leqno": opts.leqno,
        "fleqn": opts.fleqn,
        "throwOnError": opts.throw_on_error,
        "errorColor": opts.error_color,
        "colorIsTextColor": opts.color_is_text_color,
        "maxExpand": opts.max_expand,
        "strict": opts.strict,
        "trust": opts.trust,
    }
    if opts.macros is not None:
        out["macros"] = dict(opts.macros)
    if opts.min_rule_thickness is not None:
        out["minRuleThickness"] = opts.min_rule_thickness
    if opts.max_size is not None:
        out["maxSize"] = opts.max_size
    return out


def _as_warnings(raw: list[dict[str, str]] | None) -> tuple[KaTeXWarning, ...]:
    if not raw:
        return ()
    return tuple(KaTeXWarning(code=w["code"], message=w["message"]) for w in raw)


def _as_path(katex_js: Path | str | None) -> Path | None:
    return None if katex_js is None else Path(katex_js)


def _check_str(tex: Any) -> str:
    if not isinstance(tex, str):
        raise TypeError(f"tex must be a str, got {type(tex).__name__}")
    return tex


@overload
def render(
    tex: str,
    *,
    options: Options | None = None,
    limits: Limits | None = None,
    katex_js: Path | str | None = None,
    include_warnings: Literal[False] = False,
    display_mode: bool = ...,
    output: OutputMode = ...,
    leqno: bool = ...,
    fleqn: bool = ...,
    throw_on_error: bool = ...,
    error_color: str = ...,
    macros: Mapping[str, str] | None = ...,
    min_rule_thickness: float | None = ...,
    color_is_text_color: bool = ...,
    max_size: float | None = ...,
    max_expand: int = ...,
    strict: StrictMode = ...,
    trust: bool = ...,
    mhchem: bool = ...,
) -> str: ...


@overload
def render(
    tex: str,
    *,
    options: Options | None = None,
    limits: Limits | None = None,
    katex_js: Path | str | None = None,
    include_warnings: Literal[True],
    display_mode: bool = ...,
    output: OutputMode = ...,
    leqno: bool = ...,
    fleqn: bool = ...,
    throw_on_error: bool = ...,
    error_color: str = ...,
    macros: Mapping[str, str] | None = ...,
    min_rule_thickness: float | None = ...,
    color_is_text_color: bool = ...,
    max_size: float | None = ...,
    max_expand: int = ...,
    strict: StrictMode = ...,
    trust: bool = ...,
    mhchem: bool = ...,
) -> RenderResult: ...


@overload
def render(
    tex: str,
    *,
    options: Options | None = None,
    limits: Limits | None = None,
    katex_js: Path | str | None = None,
    include_warnings: bool,
    display_mode: bool = ...,
    output: OutputMode = ...,
    leqno: bool = ...,
    fleqn: bool = ...,
    throw_on_error: bool = ...,
    error_color: str = ...,
    macros: Mapping[str, str] | None = ...,
    min_rule_thickness: float | None = ...,
    color_is_text_color: bool = ...,
    max_size: float | None = ...,
    max_expand: int = ...,
    strict: StrictMode = ...,
    trust: bool = ...,
    mhchem: bool = ...,
) -> str | RenderResult: ...


def render(
    tex: str,
    *,
    options: Options | None = None,
    limits: Limits | None = None,
    katex_js: Path | str | None = None,
    include_warnings: bool = False,
    display_mode: bool = _UNSET,
    output: OutputMode = _UNSET,
    leqno: bool = _UNSET,
    fleqn: bool = _UNSET,
    throw_on_error: bool = _UNSET,
    error_color: str = _UNSET,
    macros: Mapping[str, str] | None = _UNSET,
    min_rule_thickness: float | None = _UNSET,
    color_is_text_color: bool = _UNSET,
    max_size: float | None = _UNSET,
    max_expand: int = _UNSET,
    strict: StrictMode = _UNSET,
    trust: bool = _UNSET,
    mhchem: bool = _UNSET,
) -> str | RenderResult:
    """Render a LaTeX equation to HTML and/or MathML using KaTeX.

    Args:
        tex: Raw LaTeX equation string (without outer math delimiters).
        options: Base ``Options``; individual keyword arguments override fields.
        limits: QuickJS time, memory, and stack bounds.
        katex_js: Optional path to a custom ``katex.min.js`` bundle.
        include_warnings: If True, return ``RenderResult(output, warnings)``.

    Returns:
        Rendered markup string, or ``RenderResult`` when ``include_warnings=True``.

    Raises:
        KaTeXError: When KaTeX fails and ``throw_on_error=True`` or QuickJS aborts.
    """
    _check_str(tex)
    opts = _resolve_options(
        options,
        display_mode=display_mode,
        output=output,
        leqno=leqno,
        fleqn=fleqn,
        throw_on_error=throw_on_error,
        error_color=error_color,
        macros=macros,
        min_rule_thickness=min_rule_thickness,
        color_is_text_color=color_is_text_color,
        max_size=max_size,
        max_expand=max_expand,
        strict=strict,
        trust=trust,
        mhchem=mhchem,
    )
    try:
        res = _runtime.call(
            {"op": "render", "tex": tex, "options": _js_options(opts)},
            katex_js=_as_path(katex_js),
            limits=limits,
        )
    except _runtime.RuntimeFailure as exc:
        raise KaTeXError(str(exc), tex=tex) from None

    warnings = _as_warnings(res.get("warnings"))
    if not res["ok"]:
        raise KaTeXError(res["error"], tex=tex, warnings=warnings)
    if include_warnings:
        return RenderResult(output=res["output"], warnings=warnings)
    return res["output"]
