"""Gate 1, row R13: a sign glued before a number (after the start, a space or punctuation, CJK `。`
included; not
after a letter or digit, R3) is a sign: adding or removing it fails at every budget, inside longer
golds too, in present, order
and repeat. Survivors of the mutation suite (W2-sign add, order tests, k=1)."""

import pytest

from metamorphic.gate1 import order, para, present, repeat

pytestmark = pytest.mark.row("R13")

DASHES = ["﹣", "‒", "−", "-", "–"]
A_B = "“X3215” series 3.2x1.5x0.8 mm 32.768 KHz"
A_A = "RECOMMENDED REFLOW SOLDERING PROFILE"
B_B = "业 110 余家，各类建筑塑料模板生产线近 350 条。年内全国建筑塑料"
B_A = "缩调整区间并延续至 7 月。2023 年上半年建筑塑料模板生产企业运"


@pytest.mark.parametrize("d", DASHES)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R13_a_sign_added_inside_a_longer_gold_fails_in_order(d, k):
    assert order(A_B, A_A, f"<p>{A_B}</p><p>{A_A}</p>", k)
    assert not order(A_B, A_A, f"<p>“X3215” series {d}3.2x1.5x0.8 mm 32.768 KHz</p><p>{A_A}</p>", k)
    assert not order(A_B, A_A, f"<p>“X3215” series 3.2x1.5x0.8 mm {d}32.768 KHz</p><p>{A_A}</p>", k)
    assert (
        not order(A_B, A_A, f"<p>{A_B}</p><p>{A_A}</p>".replace("1.5x", f"{d}1.5x"), k)
        or d in ("-",)
        and False
    )


@pytest.mark.parametrize("d", DASHES)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R13_a_sign_added_after_cjk_punctuation_fails_in_order(d, k):
    assert order(B_B, B_A, f"<p>{B_B}</p><p>{B_A}</p>", k)
    assert not order(B_B, B_A, f"<p>{B_B}</p><p>{B_A.replace('。2023', '。' + d + '2023')}</p>", k)
    assert not order(B_B, B_A, f"<p>{B_B}</p><p>{B_A.replace('至 7', '至 ' + d + '7')}</p>", k)


@pytest.mark.parametrize("d", DASHES)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "gold, number",
    [
        ("series 3.2 mm long", "3.2"),
        ("近 350 条。年内", "350"),
        ("(5) net, 12 units", "12"),
        ("(5) net, 12 units", "5"),
        ("see 40 and 41 here", "41"),
        ("年。2023 年上半年", "2023"),
    ],
)
def test_gate1_R13_a_sign_added_fails_in_present_and_repeat(gold, number, d, k):
    signed = gold.replace(number, d + number, 1)
    assert present(gold, para(gold), k) and repeat(gold, 1, para(gold))
    assert not present(gold, para(signed), k), signed
    assert not repeat(gold, 1, para(signed)), signed


@pytest.mark.parametrize("d", ["-", "−", "‒", "﹣"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R13_a_sign_removed_fails_in_present_order_and_repeat(d, k):
    gold = f"“X3215” series {d}3.2x1.5x0.8 mm 32.768 KHz"
    page = para(gold)
    plain = para("“X3215” series 3.2x1.5x0.8 mm 32.768 KHz")
    assert present(gold, page, k) and repeat(gold, 1, page)
    assert not present(gold, plain, k)
    assert not order(gold, A_A, f"{plain}<p>{A_A}</p>", k)
    assert not repeat(gold, 1, plain)
    cjk = f"缩调整区间并延续至 7 月。{d}2023 年上半年"
    assert not present(cjk, para(cjk.replace(f"。{d}", "。")), k)
    assert not order("alpha", cjk, f"<p>alpha</p>{para(cjk.replace(f'。{d}', '。'))}", k)


@pytest.mark.parametrize("d", ["-", "−"])
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_R13_guard_the_same_sign_still_passes_in_every_spelling(d, k):
    gold = "series -3.2x1.5 mm"
    assert present(gold, para(f"series {d}3.2x1.5 mm"), k)
    assert order("alpha", gold, f"<p>alpha</p>{para(f'series {d}3.2x1.5 mm')}", k)
