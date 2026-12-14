# Vendored from https://github.com/datalab-to/pykatex at commit 0d2de8396682032c4917a6324d0492364cdc0662
# (pykatex 0.2.0). Datalab-owned code, vendored under OPB's license (Apache-2.0). Only the runtime OPB uses:
# render() on thread-local QuickJS contexts with per-call time, memory and stack limits.
"""KaTeX in QuickJS (vendored pykatex runtime)."""

from .core import BundleError, KaTeXError, Limits, render

__all__ = ["BundleError", "KaTeXError", "Limits", "render"]
