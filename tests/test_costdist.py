# ported from #11 02_CODE/python/tests_a2/run_tests_a2_costdist.py (sha256 9c0872c7917397bcbe282d42f1504186fa95c94f84262600890bea907bccc14f); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S105 Phase P unit tests for a2_costdist.py (synthetic data; tstar / f1_frac / d6 come from the locked
a2_seaclips_analysis.py, imported by path after a SHA check). Writes TEST_LOG_S105_<ts>.txt here. Exit 0 = all PASS."""
import sys
sys.dont_write_bytecode = True
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
from fractions import Fraction  # noqa: E402

import numpy as np  # noqa: E402

import unittest  # noqa: E402

from mvd_eval import seaclips as A  # noqa: E402
from mvd_eval import costdist as C  # noqa: E402
K = list(range(5, 96))
RES = []


def test(name):
    def deco(fn):
        try:
            RES.append((name, "PASS", fn() or ""))
        except Exception as e:  # noqa: BLE001
            RES.append((name, "FAIL", f"{type(e).__name__}: {e}"))
        return fn
    return deco


def arr_of(rows):
    return np.array(rows, dtype=np.int64)


@test("T1 locked tstar: Fmax = 0 at every k -> t* undefined (None), Fmax 0; cost -> NA via d6(None)")
def t1():
    a = arr_of([[0, 3, 5, 0]] * len(K))
    tv, fm = A.tstar(a, K)
    assert tv is None and fm == 0 and A.d6(None) == "NA" and A.d6(fm) == "0.000000"


@test("T2 locked tstar: ties -> smallest k reaching Fmax")
def t2():
    rows = [[1, 9, 9, 0]] * len(K)
    for k in (40, 41, 70):
        rows[K.index(k)] = [8, 2, 2, 0]           # F1 = 0.8 at k = 40, 41, 70
    tv, fm = A.tstar(arr_of(rows), K)
    assert tv == 40 and fm == Fraction(4, 5)


@test("T3 cost = F1(t*) - F1(t_g) exactly (Fraction) and printed with d6")
def t3():
    rows = [[1, 9, 9, 0]] * len(K)
    rows[K.index(40)] = [8, 2, 2, 0]
    rows[K.index(8)] = [6, 3, 4, 0]               # F1 = 12/19
    a = arr_of(rows)
    tv, fm = A.tstar(a, K)
    cost = fm - A.f1_frac(*(int(x) for x in a[K.index(8)][:3]))
    assert cost == Fraction(4, 5) - Fraction(12, 19) and A.d6(cost) == f"{float(Fraction(16, 95)):.6f}"


@test("T4 Spearman: ties get the average rank; rho == Pearson of average ranks (hand value)")
def t4():
    assert C.avg_ranks([3, 1, 2, 2]) == [4.0, 1.0, 2.5, 2.5]
    assert C.avg_ranks([Fraction(1, 3), Fraction(1, 3), Fraction(1, 3)]) == [2.0, 2.0, 2.0]
    x, y = [1, 2, 2, 3], [1, 3, 2, 4]
    rx, ry = [1, 2.5, 2.5, 4], [1, 3, 2, 4]
    mx, my = sum(rx) / 4, sum(ry) / 4
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    assert abs(C.spearman(x, y) - num / den) < 1e-15
    assert C.spearman([1], [2]) is None and C.spearman([1, 1, 1], [1, 2, 3]) is None


@test("T5 quantiles: numpy.quantile method='linear' (q0/q1 = min/max; q25, q90 by linear interpolation)")
def t5():
    q = C.quantiles([Fraction(10), Fraction(0), Fraction(3), Fraction(1), Fraction(2)])
    assert q[:4] == [0.0, 1.0, 2.0, 3.0] and abs(q[4] - 7.2) < 1e-12 and q[5] == 10.0   # q90: pos 3.6 -> 3 + 0.6 * 7
    assert C.quantiles([]) == [None] * 6
    return f"[0,1,2,3,10] -> {q}"


@test("T6 post-hoc cut point and exact comparisons: cost > 0.10 and cost == 0 by Fraction")
def t6():
    assert C.CUT == Fraction(1, 10)
    cs = [Fraction(1, 10), Fraction(1, 10) + Fraction(1, 10 ** 9), Fraction(0)]
    assert sum(1 for c in cs if c > C.CUT) == 1 and sum(1 for c in cs if c == 0) == 1


class PortedHarness(unittest.TestCase):
    def test_all_cases(self):
        for name, status, info in RES:
            with self.subTest(name=name):
                self.assertEqual(status, "PASS", f"{name}: {info}")


if __name__ == "__main__":
    unittest.main()
