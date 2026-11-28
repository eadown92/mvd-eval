# ported from #11 02_CODE/python/tests_d1/run_tests_d1.py (sha256 987a9a29dfb9de78109a9dc993d45f936c3540ef1b7dda0441638f15a9266c32); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S111 Phase P unit tests for d1_crossfit.py (synthetic data only; tstar / f1_frac / d6 from the locked
a2_seaclips_analysis.py, imported by path after a SHA check). Writes TEST_LOG_S111_<ts>.txt here. Exit 0 = all PASS."""
import sys
sys.dont_write_bytecode = True
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
from fractions import Fraction as F  # noqa: E402

import numpy as np  # noqa: E402

import unittest  # noqa: E402

from mvd_eval import seaclips as A  # noqa: E402
from mvd_eval import crossfit as V  # noqa: E402
K = V.K
RES = []


def test(name):
    def deco(fn):
        try:
            RES.append((name, "PASS", fn() or ""))
        except Exception as e:  # noqa: BLE001
            RES.append((name, "FAIL", f"{type(e).__name__}: {e}"))
        return fn
    return deco


def seg(rows):
    """per-k rows (TP, FP, FN) for every k -> (NK, 4)."""
    return np.array([list(r) + [0] for r in rows], dtype=np.int64)


@test("T1 split positions: H2 / I4 / H2buf15 for even and odd n (incl. n = 7, 61, 60)")
def t1():
    assert V.positions(7, "H2") == list("AAABBBB")                      # floor(7/2) = 3
    assert V.positions(8, "H2") == list("AAAABBBB")
    assert V.positions(7, "I4") == list("AABBAAB")                       # floor(4i/7): 0,0,1,1,2,2,3
    assert V.positions(8, "I4") == list("AABBAABB")
    p = V.positions(61, "H2buf15")                                       # h = 30 -> buffer i in [15, 45)
    assert p[:15] == ["A"] * 15 and p[15:45] == ["X"] * 30 and p[45:] == ["B"] * 16
    p = V.positions(60, "H2buf15")
    assert p.count("A") == 15 and p.count("B") == 15 and p.count("X") == 30
    try:
        V.positions(29, "H2buf15")
        raise AssertionError("expected Stop")
    except V.Stop:
        pass


@test("T2 locked tstar: Fmax = 0 -> NA; ties -> smallest k")
def t2():
    tv, fm = A.tstar(seg([(0, 4, 2)] * len(K)), K)
    assert tv is None and fm == 0
    rows = [(1, 9, 9)] * len(K)
    for k in (30, 31, 80):
        rows[K.index(k)] = (8, 2, 2)
    tv, fm = A.tstar(seg(rows), K)
    assert tv == 30 and fm == F(4, 5)


@test("T3 one direction NA -> S1 set; both NA -> NA_both; both defined -> C; outside E -> NOT_IN_E; Delta can be negative")
def t3():
    good = [(1, 9, 9)] * len(K)
    good[K.index(50)] = (8, 2, 2)
    zero = [(0, 3, 4)] * len(K)
    sA, sB, sZ = seg(good), seg(good), seg(zero)
    u = V.directions(sA, sZ, 50, 50, A.tstar, A.f1_frac)                  # B segment t* NA -> BA undefined
    assert u["Delta_AB"] is not None and u["Delta_BA"] is None and V.set_of(u, True) == "S1_AB"
    u = V.directions(sZ, sB, 50, 50, A.tstar, A.f1_frac)
    assert V.set_of(u, True) == "S1_BA"
    u = V.directions(sZ, sZ, 50, 50, A.tstar, A.f1_frac)
    assert V.set_of(u, True) == "NA_both" and V.set_of(u, False) == "NOT_IN_E"
    # A peaks at k = 50, B peaks at k = 20 and is poor at 50 -> Delta_AB < 0 when t_g^A = 20
    b = [(1, 9, 9)] * len(K)
    b[K.index(20)] = (9, 1, 1)
    u = V.directions(seg(good), seg(b), 20, 50, A.tstar, A.f1_frac)
    assert u["Delta_AB"] < 0 and V.set_of(u, True) == "C"
    vl = V.video_level(u)
    assert vl["Delta"] == (u["Delta_AB"] + u["Delta_BA"]) / 2 and u["D_AB"] == u["delta_AB"] - u["Delta_AB"] and u["delta_AB"] >= 0
    return f"Delta_AB = {u['Delta_AB']}"


@test("T4 Fraction median: even n -> mean of the two middle values; odd n -> middle; empty -> None")
def t4():
    assert V.median_frac([F(1, 3), F(1, 2), F(0), F(1)]) == F(5, 12)
    assert V.median_frac([3, 1, 2]) == F(2) and V.median_frac([]) is None
    assert V.median_frac([1, 2]) == F(3, 2)


@test("T5 readings: |C| = 19 -> NC, |C| = 20 classified; exactly 2/3 positive and median exactly 0.01 -> R1; one less -> R3; R2 boundary")
def t5():
    e = F(1, 100)
    dv = [e] * 14 + [F(-1, 10)] * 7                                       # n = 21, 14 positive = exactly 2/3, median = 0.01
    assert V.reading(dv, dv, dv)[0] == "R1"
    dv2 = [e] * 13 + [F(-1, 10)] * 8                                      # 13 / 21 < 2/3
    assert V.reading(dv2, dv, dv)[0] == "R3"
    dv3 = [F(99, 10000)] * 14 + [F(-1, 10)] * 7                           # median 0.0099 < 0.01
    assert V.reading(dv3, dv, dv)[0] == "R3"
    assert V.reading(dv[:19], dv[:19], dv[:19])[0] == "NC"
    d20 = [e] * 14 + [F(-1, 10)] * 6                                      # n = 20: 3*14 = 42 >= 40
    assert V.reading(d20, d20, d20)[0] == "R1"
    r2 = [F(1, 10)] * 7 + [F(0)] * 14                                     # n = 21, 7 positive = exactly 1/3, median 0
    assert V.reading(r2, r2, r2)[0] == "R2"
    r2b = [F(1, 10)] * 8 + [F(0)] * 13                                    # 8 / 21 > 1/3 -> R3
    assert V.reading(r2b, r2, r2)[0] == "R3"
    assert V.reading(dv, dv, [F(0)] * 21)[0] == "R3"                      # BA median not > 0
    assert V.overall_reading(["R1", "R1", "R3"]) == "R1" and V.overall_reading(["R1", "R2", "R3"]) == "MIXED_BY_ARCH"
    assert V.overall_reading(["NC", "R2", "R2"]) == "R2"
    try:
        V.overall_reading(["NC", "NC", "R1"])
        raise AssertionError("expected Stop")
    except V.Stop:
        pass


@test("T6 B pairs: n(n-1) ordered pairs u != v; W / B medians as Fraction")
def t6():
    kA = {"a": 10, "b": 20, "c": 35, "d": 5}
    kB = {"a": 12, "b": 20, "c": 30, "d": 95}
    p = V.b_pairs(kA, kB)
    assert len(p) == 4 * 3
    assert sorted(p) == sorted(abs(kA[u] - kB[v]) for u in kA for v in kA if u != v)
    assert V.median_frac([abs(kA[v] - kB[v]) for v in kA]) == F(7, 2)   # W = 2, 0, 5, 90 -> (2 + 5) / 2


@test("T7 segment sums and conservation: A + B + X == unsplit; G independent of k asserted")
def t7():
    rng = np.random.default_rng(111)
    n = 70
    fr = np.zeros((n, len(K), 3), dtype=np.int64)
    g = rng.integers(0, 4, n)
    for i in range(n):
        tp = np.minimum(np.sort(rng.integers(0, 5, len(K)))[::-1], g[i])
        fr[i, :, 0], fr[i, :, 2], fr[i, :, 1] = tp, g[i] - tp, rng.integers(0, 3, len(K))
    for sch in ("H2", "I4", "H2buf15"):
        lab = V.positions(n, sch)
        s = [V.seg_sum(fr, lab, x) for x in "ABX"]
        assert np.array_equal(s[0][:, :3] + s[1][:, :3] + s[2][:, :3], fr.sum(axis=0))
        assert sum(V.seg_G(x) for x in s) == int(g.sum())
    bad = V.seg_sum(fr, V.positions(n, "H2"), "A").copy()
    bad[3, 2] += 1
    try:
        V.seg_G(bad)
        raise AssertionError("expected Stop")
    except V.Stop:
        pass


@test("T8 quantiles numpy linear; Spearman average ranks")
def t8():
    q = V.quantiles([F(10), F(0), F(3), F(1), F(2)])
    assert q[:4] == [0.0, 1.0, 2.0, 3.0] and abs(q[4] - 7.2) < 1e-12 and q[5] == 10.0
    assert V.avg_ranks([3, 1, 2, 2]) == [4.0, 1.0, 2.5, 2.5]
    assert abs(V.spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1.0) < 1e-15 and V.spearman([1], [1]) is None


class PortedHarness(unittest.TestCase):
    def test_all_cases(self):
        for name, status, info in RES:
            with self.subTest(name=name):
                self.assertEqual(status, "PASS", f"{name}: {info}")


if __name__ == "__main__":
    unittest.main()
