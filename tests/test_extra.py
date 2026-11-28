# S112 additional synthetic tests (no real data): undefined t*, smallest-k ties, ignore / many-to-one, IGN conservation,
# segment boundaries, both directions NA.
import unittest
from fractions import Fraction

import numpy as np

from mvd_eval import crossfit as D1
from mvd_eval import level1 as L
from mvd_eval import seaclips as A2

K = list(L.K_GRID)


def counts(rows):
    return np.array([list(r) + [0] for r in rows], dtype=np.int64)


class TstarRules(unittest.TestCase):
    def test_undefined_when_fmax_zero(self):
        z = counts([(0, 5, 3)] * len(K))
        self.assertEqual(A2.tstar(z, K), (None, Fraction(0)))
        self.assertEqual(L.tstar(z[:, :3]), (None, Fraction(0)))

    def test_ties_take_smallest_k(self):
        rows = [(1, 9, 9)] * len(K)
        for k in (37, 38, 90):
            rows[K.index(k)] = (5, 1, 1)
        a = counts(rows)
        self.assertEqual(A2.tstar(a, K)[0], 37)
        self.assertEqual(L.tstar(a[:, :3])[0], 37)


class IgnoreAndManyToOne(unittest.TestCase):
    def test_many_predictions_one_gt(self):
        gt = [(0.0, 0.0, 10.0, 10.0)]
        xy = [(0.0, 0.0, 10.0, 10.0), (0.5, 0.0, 10.5, 10.0), (0.0, 0.5, 10.0, 10.5)]   # all IoU >= 0.5 with the one GT
        self.assertEqual(L.greedy_match(xy, gt), [True, False, False])                 # one-to-one: first in order wins

    def test_ignore_box_not_consumed_and_matched_not_rewritten(self):
        gt = [(0.0, 0.0, 10.0, 10.0)]
        ig = [(0.0, 0.0, 10.0, 10.0)]                                                 # ignore box on top of the GT
        xy = [(0.0, 0.0, 10.0, 10.0), (0.5, 0.0, 10.5, 10.0), (0.0, 0.5, 10.0, 10.5), (50.0, 50.0, 60.0, 60.0)]
        m = L.greedy_match(xy, gt)
        self.assertEqual(A2.ignore_flags(L, xy, m, ig), [False, True, True, False])  # TP stays TP; 2 IGN on one box

    def test_ign_conservation(self):
        gt = [(0.0, 0.0, 10.0, 10.0)]
        ig = [(20.0, 20.0, 30.0, 30.0)]
        xy = [(0.0, 0.0, 10.0, 10.0), (20.0, 20.0, 30.0, 30.0), (20.5, 20.0, 30.5, 30.0), (70.0, 70.0, 80.0, 80.0)]
        km = [90, 60, 30, 10]
        m = L.greedy_match(xy, gt)
        arr, kept = A2.counts_prefix(km, m, A2.ignore_flags(L, xy, m, ig), len(gt), K)
        for j, k in enumerate(K):
            self.assertEqual(arr[j, 0] + arr[j, 1] + arr[j, 3], kept[k])
            self.assertEqual(arr[j, 0] + arr[j, 2], len(gt))
        self.assertEqual(tuple(arr[K.index(10)]), (1, 1, 0, 2))
        self.assertEqual(tuple(arr[K.index(95)]), (0, 0, 1, 0))


class SegmentBoundaries(unittest.TestCase):
    def test_h2_i4_small_n(self):
        self.assertEqual(D1.positions(2, "H2"), ["A", "B"])
        self.assertEqual(D1.positions(3, "H2"), ["A", "B", "B"])
        self.assertEqual(D1.positions(4, "I4"), ["A", "B", "A", "B"])
        self.assertEqual(D1.positions(5, "I4"), ["A", "A", "B", "A", "B"])     # floor(4i/5): 0,0,1,2,3

    def test_h2buf15_exact_minimum(self):
        p = D1.positions(30, "H2buf15")                                        # h = 15 -> buffer [0, 30): everything
        self.assertEqual(p, ["X"] * 30)
        p = D1.positions(31, "H2buf15")
        self.assertEqual(p.count("X"), 30)
        self.assertEqual(p[-1], "B")
        with self.assertRaises(D1.Stop):
            D1.positions(29, "H2buf15")


class BothDirectionsNA(unittest.TestCase):
    def test_na_both(self):
        z = counts([(0, 3, 2)] * len(K))
        u = D1.directions(z, z, 30, 30, A2.tstar, A2.f1_frac)
        self.assertIsNone(u["kA"])
        self.assertIsNone(u["kB"])
        self.assertTrue(all(u[x] is None for x in ("Delta_AB", "Delta_BA", "delta_AB", "delta_BA", "D_AB", "D_BA")))
        self.assertEqual(D1.set_of(u, True), "NA_both")


if __name__ == "__main__":
    unittest.main()
