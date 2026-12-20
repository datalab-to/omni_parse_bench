"""Multi-Python determinism check (collected only when OPB_MULTI_PYTHON=1)."""

import hashlib

from support.witness import witness_check
from tests.metamorphic.test_proofs import interpreters, run_child


def test_the_verdict_files_are_the_same_bytes_in_every_process_and_interpreter():
    digests = {}
    for name, prefix in interpreters():
        for seed in ("0", "1", "4242"):
            out = run_child(prefix, seed, None)
            digests[(name, seed)] = hashlib.sha256(out).hexdigest()
            with witness_check(locals()):
                assert out.count(b"\n") >= 100, (name, seed)
    first_digest = next(iter(digests.values()))
    assert all(d == first_digest for d in digests.values()), digests
    assert any(k[0].endswith("(this)") for k in digests), digests
