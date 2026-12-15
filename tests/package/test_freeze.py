"""`tests/metamorphic/freeze.py` rewrites the constants that describe the published dataset; given the
constants it already holds, it changes nothing, and given others it changes exactly those."""

from metamorphic import common, freeze


def test_freezing_to_the_constants_already_held_changes_nothing():
    src = freeze.COMMON.read_text()
    real = {k: n for k, (_, n) in common.REAL.items()}
    pools = {k: v[2] for k, v in common.POOLS.items()}
    assert freeze.rewrite(src, real, pools, common.MANIFEST_SHA256, common.DATASET_REVISION) == src


def test_freezing_to_new_constants_changes_only_them():
    src = freeze.COMMON.read_text()
    real = {k: n for k, (_, n) in common.REAL.items()} | {"heading tests": 12, "number": 400}
    pools = {k: v[2] for k, v in common.POOLS.items()} | {"layout": 9_999}
    new = freeze.rewrite(src, real, pools, "a" * 64, "b" * 40)
    changed = [(x, y) for x, y in zip(src.split("\n"), new.split("\n"), strict=True) if x != y]
    assert len(changed) == 5 and 'heading tests": ("real heading_levels tests", 12)' in new
    assert '"layout": ("layout_kind tests", 3, 9_999)' in new and f'MANIFEST_SHA256 = "{"a" * 64}"' in new
