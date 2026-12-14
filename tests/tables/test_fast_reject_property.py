"""Property test for the k=0 plain-ASCII cell fast-reject in `table_cells._chain_cell_under`.

Generates >= 100,000 random ASCII `(want, got)` pairs across case variants, all-caps, digits with
separators, leaders (`....`), fills (`___`), `'1 2'` combs, hyphen/line-break joins, footnote-like
forms (`a1`), Roman numerals (`IV`, `IX`), and sign forms, and verifies that whenever the fast-reject
fires, the full chain (with the shortcut bypassed) also returns False.
"""

import html as html_lib
import random

from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import table_cells


def _fast_rejected(want: str, got: str) -> bool:
    return (
        want.isascii() and want.isalpha() and got.isascii() and got.isalnum() and got.lower() != want.lower()
    )


def _full_chain_k0(want: str, got: str) -> bool:
    gold = chain.tokens_of_gold(want, in_cell=True)
    page = f"<p>{html_lib.escape(got, quote=False)}</p>"
    out = chain.tokens_of_output(page, in_cell=True)
    if table_cells._spans_cell(chain, gold, out, 0, None, True):
        return True
    for folded in (getattr(out, "folded", None), getattr(out, "folded_blanks", None)):
        if folded is not None and table_cells._spans_cell(chain, gold, folded, 0, None, True):
            return True
    return False


def test_fast_reject_100k_pairs_soundness():
    rng = random.Random(20261212)
    wants_pool = [
        "Smith",
        "SMITH",
        "smith",
        "a",
        "I",
        "IV",
        "IX",
        "XL",
        "MCM",
        "US",
        "USA",
        "Total",
        "total",
        "kg",
        "mg",
        "ml",
        "x",
        "ab",
        "cell",
        "Item",
        "Alpha",
        "Beta",
        "123",
        "1,240",
        "1.5",
        "1 2",
        "1 2 3",
        "a-b",
        "+5",
        "-12",
        "100%",
        "....",
        "----",
        "___",
        "===",
        "a1",
        "m2",
        "Smith[1]",
        "TotalDue",
        "Total Due",
    ]
    gots_pool = [
        "Smith",
        "SMITH",
        "smith",
        "sMiTh",
        "a",
        "A",
        "I",
        "i",
        "IV",
        "iv",
        "IX",
        "ix",
        "XL",
        "US",
        "us",
        "Us",
        "USA",
        "usa",
        "Total",
        "TOTAL",
        "total",
        "Totally",
        "TotalDue",
        "Total Due",
        "kg",
        "KG",
        "mg",
        "ml",
        "x",
        "ab",
        "ab1",
        "a1",
        "a2",
        "m2",
        "m10",
        "cell0a",
        "cell1a",
        "123",
        "124",
        "1,240",
        "1.5",
        "1 2",
        "1 2 3",
        "12",
        "a-b",
        "a\nb",
        "a-\nb",
        "+5",
        "-12",
        "100%",
        "....",
        ".....",
        "----",
        "---",
        "___",
        "____",
        "===",
        "2023",
        "FY2023",
        "1990s",
        "10kg",
        "5kg",
        "Smith1",
        "1Smith",
        "Smith[1]",
        "0",
        "1",
        "ii",
        "III",
        "vi",
        "XI",
        "x1",
        "O",
        "o",
    ]
    # Expand pools with random ASCII words, alnums, case variants, digits+seps
    letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    alnum = letters + "0123456789"
    for _ in range(300):
        w = "".join(rng.choice(letters) for _ in range(rng.randint(1, 8)))
        wants_pool.append(w)
        wants_pool.append(w.upper())
        wants_pool.append(w.lower())
        gots_pool.append(w)
        gots_pool.append(w.upper())
        gots_pool.append(w.lower())
        gots_pool.append(w + str(rng.randint(0, 99)))
        gots_pool.append("".join(rng.choice(alnum) for _ in range(rng.randint(1, 8))))

    checked_cache: dict[tuple[str, str], bool] = {}
    fast_rejected_count = 0
    for _ in range(100_000):
        want = rng.choice(wants_pool)
        got = rng.choice(gots_pool)
        if _fast_rejected(want, got):
            fast_rejected_count += 1
            key = (want, got)
            if key not in checked_cache:
                assert not _full_chain_k0(want, got), (
                    f"fast-reject flipped pass to fail for want={want!r}, got={got!r}"
                )
                checked_cache[key] = False
            # Also verify `_chain_cell_under` agrees
            assert not table_cells._chain_cell_under(want, got, 0, "", None, True)
    assert fast_rejected_count > 50_000
