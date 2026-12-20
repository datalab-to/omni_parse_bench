"""Disk cache for validated gold loading (`unit_tests.check`), keyed by the SHA-256 of every scorer
source file and every gold file's bytes. Any edit to any module under `omni_parse_bench/` or any gold
JSON / manifest outputs / `lint_exempt.json` misses the cache automatically.

Controls:
- `OPB_GOLD_CACHE=1` enables reading and writing the cache (opt-in; default OFF).
- `OPB_GOLD_CACHE_DIR=/path` overrides the cache directory (default: `~/.cache/omni_parse_bench/gold_cache`).
"""

import hashlib
import os
import pickle
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from omni_parse_bench import data
from omni_parse_bench.scorers.unit_tests import lint as _lint

_FORMAT_VERSION = 1
_KEY_PREFIX_LEN = 32
_PKG_ROOT = Path(__file__).resolve().parents[2]
_EXTRA_DATA = (Path("math/katex/katex.js"), Path("math/katex/mhchem.js"))
_SCORER_FP: dict[Path, str] = {}
_CHECKED_PAGE_CACHE: dict[tuple[str, int, int, tuple[str, ...], str], tuple] = {}


def enabled() -> bool:
    return os.environ.get("OPB_GOLD_CACHE") == "1"


def cache_dir() -> Path:
    if custom := os.environ.get("OPB_GOLD_CACHE_DIR"):
        return Path(custom).expanduser()
    return Path.home() / ".cache" / "omni_parse_bench" / "gold_cache"


def clear_memory_cache() -> None:
    """Clear in-process fingerprint and page caches (used by invalidation tests)."""
    _SCORER_FP.clear()
    _CHECKED_PAGE_CACHE.clear()


def scorer_fingerprint(pkg_root: Path | None = None, *, use_memo: bool = True) -> str:
    """SHA-256 of every `.py` module and bundled math data file under `pkg_root`."""
    root = (_PKG_ROOT if pkg_root is None else Path(pkg_root)).resolve()
    if use_memo and root in _SCORER_FP:
        return _SCORER_FP[root]
    h = hashlib.sha256()
    h.update(f"fmt={_FORMAT_VERSION};py={sys.version_info[0]}.{sys.version_info[1]}\n".encode())
    files: list[Path] = sorted(root.rglob("*.py"))
    for rel in _EXTRA_DATA:
        p = root / rel
        if p.is_file():
            files.append(p)
    for path in files:
        rel_str = path.relative_to(root).as_posix()
        if "__pycache__" in rel_str:
            continue
        h.update(rel_str.encode("utf-8"))
        h.update(b"\x00")
        h.update(path.read_bytes())
        h.update(b"\x00")
    fp = h.hexdigest()
    if use_memo:
        _SCORER_FP[root] = fp
    return fp


def dataset_fingerprint(pages: Sequence[data.Page], root: Path | None) -> str | None:
    """SHA-256 of all pages' manifest metadata (`page_id`, `suite`, `outputs`), gold file bytes, and
    `lint_exempt.json` bytes. Returns None if any gold file cannot be read."""
    h = hashlib.sha256()
    for p in pages:
        try:
            raw = p.gt_path.read_bytes()
        except OSError:
            return None
        h.update(p.page_id.encode("utf-8"))
        h.update(b"\x00")
        h.update(p.suite.encode("utf-8"))
        h.update(b"\x00")
        h.update(",".join(p.outputs).encode("utf-8"))
        h.update(b"\x00")
        h.update(raw)
        h.update(b"\x00")
    if root is not None:
        exempt = root / _lint.EXEMPT_FILE
        if exempt.is_file():
            try:
                h.update(b"exempt:")
                h.update(exempt.read_bytes())
            except OSError:
                return None
    return h.hexdigest()


def cache_key(pages: Sequence[data.Page], root: Path | None, pkg_root: Path | None = None) -> str | None:
    """Combined SHA-256 key of scorer code + gold dataset, or None if unreadable."""
    ds_fp = dataset_fingerprint(pages, root)
    if ds_fp is None:
        return None
    sc_fp = scorer_fingerprint(pkg_root)
    return hashlib.sha256(f"{sc_fp}:{ds_fp}".encode()).hexdigest()


def load_check(pages: Sequence[data.Page], root: Path | None) -> tuple[tuple, list[str]] | None:
    """Load cached `(every, order_lint_warnings)` for `check(pages)`, or None on miss/error."""
    if not enabled() or not pages:
        return None
    key = cache_key(pages, root)
    if key is None:
        return None
    path = cache_dir() / f"check_{key[:_KEY_PREFIX_LEN]}.pkl"
    if not path.is_file():
        return None
    try:
        payload: dict[str, Any] = pickle.loads(path.read_bytes())
        if payload.get("format") != _FORMAT_VERSION or payload.get("key") != key:
            return None
        every = payload["every"]
        warns = payload["warnings"]
        if not isinstance(every, tuple) or not isinstance(warns, list):
            return None
        _populate_page_cache(pages, every)
        return every, warns
    except (OSError, pickle.UnpicklingError, KeyError, ValueError, EOFError, AttributeError):
        return None


def save_check(
    pages: Sequence[data.Page],
    root: Path | None,
    every: tuple,
    order_warnings: list[str],
) -> None:
    """Atomically store validated `(every, order_warnings)` for `check(pages)`."""
    if not enabled() or not pages:
        return
    _populate_page_cache(pages, every)
    key = cache_key(pages, root)
    if key is None:
        return
    cdir = cache_dir()
    try:
        cdir.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": _FORMAT_VERSION,
            "key": key,
            "every": every,
            "warnings": order_warnings,
        }
        blob = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
        fd, tmp = tempfile.mkstemp(prefix=".check_", suffix=".tmp", dir=cdir)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            os.replace(tmp, cdir / f"check_{key[:_KEY_PREFIX_LEN]}.pkl")
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    except OSError:
        pass


def _populate_page_cache(pages: Sequence[data.Page], every: tuple) -> None:
    """Populate in-process `gold(page)` cache from a validated `check()` result."""
    by_pid: dict[str, list] = {}
    for t in every:
        by_pid.setdefault(t.page_id, []).append(t)
    sc_fp = scorer_fingerprint()
    for p in pages:
        try:
            st = p.gt_path.stat()
        except OSError:
            continue
        ts = tuple(by_pid.get(p.page_id, ()))
        if ts:
            _CHECKED_PAGE_CACHE[(str(p.gt_path), st.st_mtime_ns, st.st_size, p.outputs, sc_fp)] = ts


def lookup_page(page: data.Page) -> tuple | None:
    """Fast in-process lookup for `gold(page)` if already validated by `check()` in this process."""
    if not enabled() or not _CHECKED_PAGE_CACHE:
        return None
    try:
        st = page.gt_path.stat()
    except OSError:
        return None
    return _CHECKED_PAGE_CACHE.get(
        (str(page.gt_path), st.st_mtime_ns, st.st_size, page.outputs, scorer_fingerprint())
    )
