# Vendored from https://github.com/datalab-to/pykatex at commit 0d2de8396682032c4917a6324d0492364cdc0662
# (pykatex 0.2.0, pykatex/_runtime.py). Datalab-owned code, vendored under OPB's license (Apache-2.0).
# Only the Python runtime OPB needs: the KaTeX bundle is OPB's own (math/katex/katex.js, passed as katex_js=).
# Changes from upstream: imports are relative; the default bundle is OPB's math/katex/katex.js.
"""Thread-local QuickJS runtime pool hosting KaTeX.

Each thread owns at most one ``quickjs.Context`` per ``(katex_js, mhchem)``
key. Contexts are created lazily with generous initialization bounds, tracked
by process ID and ``os.register_at_fork`` so ``os.fork()`` evicts inherited
contexts and replaces module locks, and discarded automatically if a per-call
timeout, memory limit, or engine abort occurs.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import threading
from typing import Any

ASSETS_DIR = Path(__file__).parent.parent / "katex"
DEFAULT_KATEX_JS = ASSETS_DIR / "katex.js"

_JS_BRIDGE = """
function __pykatex_opts(raw, warnings) {
    var o = {};
    if (raw.displayMode !== undefined) o.displayMode = raw.displayMode;
    if (raw.output !== undefined) o.output = raw.output;
    if (raw.leqno !== undefined) o.leqno = raw.leqno;
    if (raw.fleqn !== undefined) o.fleqn = raw.fleqn;
    if (raw.throwOnError !== undefined) o.throwOnError = raw.throwOnError;
    if (raw.errorColor !== undefined) o.errorColor = raw.errorColor;
    if (raw.macros !== undefined && raw.macros !== null) {
        o.macros = Object.assign({}, raw.macros);
    }
    if (raw.minRuleThickness !== undefined && raw.minRuleThickness !== null) {
        o.minRuleThickness = raw.minRuleThickness;
    }
    if (raw.colorIsTextColor !== undefined) o.colorIsTextColor = raw.colorIsTextColor;
    if (raw.maxSize !== undefined && raw.maxSize !== null) {
        o.maxSize = raw.maxSize;
    }
    if (raw.maxExpand !== undefined) o.maxExpand = raw.maxExpand;
    if (raw.trust !== undefined) o.trust = raw.trust;
    var s = raw.strict;
    if (s === "ignore" || s === false) {
        o.strict = "ignore";
    } else if (s === "error" || s === true) {
        o.strict = function(code, msg) {
            warnings.push({code: String(code), message: String(msg)});
            return "error";
        };
    } else {
        o.strict = function(code, msg) {
            warnings.push({code: String(code), message: String(msg)});
            return "ignore";
        };
    }
    return o;
}

function __pykatex_call(payloadJson) {
    var req = JSON.parse(payloadJson);
    var op = req.op;
    var rawOpts = req.options || {};

    if (op === "render") {
        var warnings = [];
        try {
            var out = katex.renderToString(req.tex, __pykatex_opts(rawOpts, warnings));
            return JSON.stringify({ok: true, output: out, warnings: warnings});
        } catch (e) {
            return JSON.stringify({
                ok: false,
                error: e && e.message ? e.message : String(e),
                warnings: warnings
            });
        }
    }

    throw new Error("unknown pykatex op: " + op);
}
"""


def _check_positive_int(name: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive int, got {value!r}")


@dataclass(frozen=True, slots=True)
class Limits:
    """Per-call QuickJS safety bounds against pathological inputs.

    Note that QuickJS measures ``time_limit_ms`` as process-wide CPU time rather
    than per-thread time, so concurrent threads running KaTeX share the same CPU
    clock. In ``check_batch``, ``time_limit_ms`` bounds each chunk (with a
    capped cumulative budget) before falling back to per-equation checks.
    """

    time_limit_ms: int = 5000
    memory_limit_mb: int = 64
    # Note: 512 KB accommodates nested KaTeX expressions under Windows MSVC stack frames
    # while staying below the 1 MB default Windows thread stack size.
    max_stack_kb: int = 512

    def __post_init__(self) -> None:
        _check_positive_int("time_limit_ms", self.time_limit_ms)
        _check_positive_int("memory_limit_mb", self.memory_limit_mb)
        _check_positive_int("max_stack_kb", self.max_stack_kb)


DEFAULT_LIMITS = Limits()
# Note: loading katex.min.js needs enough headroom so tight per-call limits
# (e.g. time_limit_ms=5) do not abort context initialization itself.
_INIT_LIMITS = Limits(time_limit_ms=30_000, memory_limit_mb=128, max_stack_kb=1024)


class BundleError(RuntimeError):
    """Raised when a KaTeX JavaScript bundle fails to load or initialize."""


class RuntimeFailure(RuntimeError):
    """Raised when QuickJS aborts a call (timeout, OOM, or stack limit)."""


class _Slot:
    __slots__ = ("ctx", "entry", "limits", "version")

    def __init__(self, ctx: Any, entry: Any, limits: Limits, version: str) -> None:
        self.ctx = ctx
        self.entry = entry
        self.limits = limits
        self.version = version


_local = threading.local()
_source_cache: dict[tuple[Path, int, int], str] = {}
_source_lock = threading.Lock()
_MAX_SOURCE_CACHE = 32


def _after_fork() -> None:
    """Reset module locks, caches, and thread-local contexts in a forked child."""
    global _source_lock
    _source_lock = threading.Lock()
    _source_cache.clear()
    _local.slots = {}
    _local.pid = os.getpid()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)


def _read_js(resolved: Path) -> str:
    if not resolved.exists():
        raise FileNotFoundError(f"KaTeX bundle not found at {resolved}; pass a valid katex_js path")
    st = resolved.stat()
    key = (resolved, st.st_mtime_ns, st.st_size)
    with _source_lock:
        src = _source_cache.get(key)
        if src is None:
            src = resolved.read_text(encoding="utf-8")
            if len(_source_cache) >= _MAX_SOURCE_CACHE:
                _source_cache.clear()
            _source_cache[key] = src
        return src


def _apply_limits(ctx: Any, limits: Limits) -> None:
    ctx.set_time_limit(limits.time_limit_ms / 1000.0)
    ctx.set_memory_limit(limits.memory_limit_mb * 1024 * 1024)
    ctx.set_max_stack_size(limits.max_stack_kb * 1024)


def _slots() -> dict[tuple[Path, bool], _Slot]:
    pid = os.getpid()
    slots: dict[tuple[Path, bool], _Slot] | None = getattr(_local, "slots", None)
    if slots is None or getattr(_local, "pid", None) != pid:
        slots = {}
        _local.slots = slots
        _local.pid = pid
    return slots


def _slot(resolved: Path) -> _Slot:
    slots = _slots()
    slot = slots.get(resolved)
    if slot is not None:
        return slot

    katex_src = _read_js(resolved)

    import quickjs

    try:
        ctx = quickjs.Context()
        _apply_limits(ctx, _INIT_LIMITS)
        ctx.eval(katex_src)
        if (mhchem := resolved.with_name("mhchem.js")).exists():  # KaTeX's own `\ce`, of the bundle's version
            ctx.eval(_read_js(mhchem))
        ctx.eval(_JS_BRIDGE)
        if not ctx.eval(
            "typeof katex === 'object' && katex !== null && typeof katex.renderToString === 'function'"
        ):
            raise BundleError(f"bundle at {resolved} did not expose katex.renderToString")
        ver = str(ctx.eval("katex.version"))
        entry = ctx.get("__pykatex_call")
    except BundleError:
        raise
    except Exception as exc:
        raise BundleError(f"failed to initialize KaTeX bundle at {resolved}: {exc}") from None

    slot = _Slot(ctx, entry, _INIT_LIMITS, ver)
    slots[resolved] = slot
    return slot


def call(
    payload: dict[str, Any],
    *,
    katex_js: Path | None = None,
    limits: Limits | None = None,
) -> dict[str, Any]:
    """Execute a bridge operation on the current thread's QuickJS context."""
    resolved = (DEFAULT_KATEX_JS if katex_js is None else katex_js).resolve()
    lim = DEFAULT_LIMITS if limits is None else limits
    # Note: ensure_ascii=True safely escapes lone Unicode surrogates (e.g. \ud800)
    # for QuickJS's UTF-8 bridge, and allow_nan=False rejects non-standard JSON.
    encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False)
    # Note: initialize outside the RuntimeFailure handler so bad custom bundles
    # raise BundleError/FileNotFoundError instead of being masked as invalid TeX.
    slot = _slot(resolved)
    try:
        if slot.limits != lim:
            _apply_limits(slot.ctx, lim)
            slot.limits = lim
        raw = slot.entry(encoded)
    except Exception as exc:
        # Note: drop the context on any engine-level abort (timeout, OOM, stack)
        # so the next call on this thread starts with a clean JS heap.
        _slots().pop(resolved, None)
        raise RuntimeFailure(f"QuickJS execution aborted: {exc}") from None
    return json.loads(raw)
