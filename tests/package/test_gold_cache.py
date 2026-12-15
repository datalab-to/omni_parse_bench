"""Tests for the gold-load disk cache: hit equivalence and strict invalidation on any gold or scorer edit."""

import json
import shutil
from pathlib import Path

import pytest

from omni_parse_bench import data
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import _cache, tests as _tests


def _make_dataset(root: Path, text: str = "Total due") -> list[data.Page]:
    gold_dir = root / "gold"
    gold_dir.mkdir(parents=True, exist_ok=True)
    gt = gold_dir / "p1.json"
    gt.write_text(
        json.dumps(
            {
                "tests": [
                    {
                        "id": "p1_t1",
                        "test_type": "present",
                        "output_type": "html",
                        "derivation": "authored",
                        "tags": [],
                        "args": {"content": {"text": text, "max_diffs": 0}},
                        "settings": {},
                    },
                    {
                        "id": "p1_t2",
                        "test_type": "present",
                        "output_type": "html",
                        "derivation": "authored",
                        "tags": [],
                        "args": {"content": {"latex": r"\alpha + \beta = 1"}},
                        "settings": {},
                    },
                ]
            }
        )
    )
    return [data.Page("p1", "doc1", "suite1", root / "p1.pdf", gt, ("html",), {})]


def test_cache_hit_matches_uncached_and_skips_reparse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("OPB_GOLD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OPB_GOLD_CACHE", "1")
    _cache.clear_memory_cache()

    pages = _make_dataset(tmp_path / "ds")
    first = scorer.check(pages)
    assert len(list(cache_dir.glob("check_*.pkl"))) == 1

    # On the second call in a fresh memory state, _tests.read must NOT be called (cache hit!)
    _cache.clear_memory_cache()
    calls = []
    orig_read = _tests.read

    def spy_read(p):
        calls.append(p)
        return orig_read(p)

    monkeypatch.setattr(_tests, "read", spy_read)
    second = scorer.check(pages)
    assert calls == [], "expected gold cache hit without calling _tests.read"
    assert second == first
    assert [t.params for t in second] == [t.params for t in first]


def test_changed_gold_string_misses_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("OPB_GOLD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OPB_GOLD_CACHE", "1")
    _cache.clear_memory_cache()

    ds = tmp_path / "ds"
    pages = _make_dataset(ds, text="Total due")
    first = scorer.check(pages)
    assert first[0].args["content"]["text"] == "Total due"

    # Modify a single character in the gold string -> MUST miss cache and return new value
    _cache.clear_memory_cache()
    pages2 = _make_dataset(ds, text="Total due!")
    calls = []
    orig_read = _tests.read

    def spy_read(p):
        calls.append(p)
        return orig_read(p)

    monkeypatch.setattr(_tests, "read", spy_read)
    second = scorer.check(pages2)
    assert len(calls) == 1, "changed gold string must miss cache"
    assert second[0].args["content"]["text"] == "Total due!"
    assert len(list(cache_dir.glob("check_*.pkl"))) == 2


def test_changed_scorer_module_misses_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("OPB_GOLD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OPB_GOLD_CACHE", "1")
    _cache.clear_memory_cache()

    # Create a miniature package tree to simulate editing a scorer .py module
    fake_pkg = tmp_path / "fake_pkg"
    (fake_pkg / "scorers").mkdir(parents=True)
    mod = fake_pkg / "scorers" / "compare.py"
    mod.write_text("X = 1\n")

    monkeypatch.setattr(_cache, "_PKG_ROOT", fake_pkg)
    pages = _make_dataset(tmp_path / "ds")
    key1 = _cache.cache_key(pages, tmp_path / "ds")
    scorer.check(pages)
    assert len(list(cache_dir.glob("check_*.pkl"))) == 1

    # Edit a scorer module -> fingerprint and cache key MUST change and miss cache
    mod.write_text("X = 2\n")
    _cache.clear_memory_cache()
    key2 = _cache.cache_key(pages, tmp_path / "ds")
    assert key2 != key1, "editing a scorer module must invalidate scorer_fingerprint"

    calls = []
    orig_read = _tests.read

    def spy_read(p):
        calls.append(p)
        return orig_read(p)

    monkeypatch.setattr(_tests, "read", spy_read)
    scorer.check(pages)
    assert len(calls) == 1, "changed scorer module must miss cache"
    assert len(list(cache_dir.glob("check_*.pkl"))) == 2


def test_corrupt_cache_file_is_ignored_and_rebuilt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("OPB_GOLD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OPB_GOLD_CACHE", "1")
    _cache.clear_memory_cache()

    pages = _make_dataset(tmp_path / "ds")
    first = scorer.check(pages)
    [pkl] = list(cache_dir.glob("check_*.pkl"))
    pkl.write_bytes(b"corrupt pickle data")

    _cache.clear_memory_cache()
    rebuilt = scorer.check(pages)
    assert rebuilt == first


def test_default_off_and_env_disable_bypass_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("OPB_GOLD_CACHE_DIR", str(cache_dir))
    monkeypatch.delenv("OPB_GOLD_CACHE", raising=False)
    _cache.clear_memory_cache()

    pages = _make_dataset(tmp_path / "ds")
    scorer.check(pages)
    assert not cache_dir.exists() or not list(cache_dir.glob("check_*.pkl"))

    monkeypatch.setenv("OPB_GOLD_CACHE", "0")
    scorer.check(pages)
    assert not cache_dir.exists() or not list(cache_dir.glob("check_*.pkl"))
    shutil.rmtree(cache_dir, ignore_errors=True)
