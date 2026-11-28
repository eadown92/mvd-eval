# ported from #11 02_CODE/python/tests_a2/run_tests_a2.py (sha256 32fd3f61971f355b7a1b76eac97a841618a906b234ee1fe9cc4397fc0865626c); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic unit tests for a2_seaclips_analysis.py (S97 card A-2). No real data. Writes TEST_LOG_S97_<ts>.txt here.
random.Random(97) is used only to generate synthetic boxes (the analysis itself has no random step).
Usage: PYTHONDONTWRITEBYTECODE=1 python -B run_tests_a2.py"""
import sys
sys.dont_write_bytecode = True

import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import random  # noqa: E402
import unittest  # noqa: E402
from decimal import Decimal  # noqa: E402
from fractions import Fraction  # noqa: E402

import numpy as np  # noqa: E402

from mvd_eval import seaclips as A2  # noqa: E402
from mvd_eval import level1 as L  # noqa: E402
from mvd_eval import level1_iou030 as LS  # noqa: E402
K = list(L.K_GRID)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def box(score, xyxy, i):
    s = Decimal(score)
    return (s, i, L.score_kmax(score), tuple(float(v) for v in xyxy))


class IgnoreRule(unittest.TestCase):
    def test_matched_prediction_not_rewritten(self):
        gts = [(0, 0, 10, 10)]
        igs = [(0, 0, 10, 10)]                     # same place as the valid GT
        xy = [(0, 0, 10, 10)]
        m = L.greedy_match(xy, gts)
        self.assertEqual(m, [True])
        self.assertEqual(A2.ignore_flags(L, xy, m, igs), [False])  # TP stays TP

    def test_many_to_one_not_consumed(self):
        igs = [(0, 0, 10, 10)]
        xy = [(0, 0, 10, 10), (0, 0, 10, 9), (50, 50, 60, 60)]
        m = L.greedy_match(xy, [])
        self.assertEqual(A2.ignore_flags(L, xy, m, igs), [True, True, False])

    def test_iou_boundary_inclusive(self):
        igs = [(0, 0, 10, 10)]
        self.assertEqual(A2.ignore_flags(L, [(0, 0, 5, 10)], [False], igs), [True])    # IoU exactly 0.5
        self.assertEqual(A2.ignore_flags(L, [(0, 0, 4.9, 10)], [False], igs), [False])

    def test_conservation_and_f1_excludes_ign(self):
        boxes = [box("0.9", (0, 0, 10, 10), 0), box("0.8", (20, 20, 30, 30), 1), box("0.3", (40, 40, 50, 50), 2)]
        gts, igs = [(0, 0, 10, 10)], [(20, 20, 30, 30)]
        xy = [b[3] for b in boxes]; km = [b[2] for b in boxes]
        m = L.greedy_match(xy, gts)
        ig = A2.ignore_flags(L, xy, m, igs)
        arr, kept = A2.counts_prefix(km, m, ig, len(gts), K)
        j = K.index(25)
        self.assertEqual(tuple(arr[j]), (1, 1, 0, 1))
        for jj, k in enumerate(K):
            self.assertEqual(arr[jj, 0] + arr[jj, 1] + arr[jj, 3], kept[k])
            self.assertEqual(arr[jj, 0] + arr[jj, 2], len(gts))
        self.assertEqual(A2.f1_frac(1, 1, 0), Fraction(2, 3))  # IGN not in F1


class PrefixEquivalence(unittest.TestCase):
    def test_prefix_equals_explicit_random(self):
        rnd = random.Random(97)
        for t in range(300):
            nb, ng, ni = rnd.randint(0, 12), rnd.randint(0, 5), rnd.randint(0, 4)
            def rb():
                x, y = rnd.uniform(0, 80), rnd.uniform(0, 80)
                return (x, y, x + rnd.uniform(1, 25), y + rnd.uniform(1, 25))
            gts = [rb() for _ in range(ng)]
            igs = [rb() for _ in range(ni)]
            raw = [(f"{rnd.choice([rnd.randint(1, 999) / 1000, 0.25, 0.65, 0.5])}", rb()) for _ in range(nb)]
            if rnd.random() < 0.3 and gts:  # make some near-duplicates of GT / ignore boxes
                raw.append(("0.7", gts[0]))
            if rnd.random() < 0.3 and igs:
                raw.append(("0.4", igs[0]))
            rows = [{"frame_stem": "f", "x1": repr(b[0]), "y1": repr(b[1]), "x2": repr(b[2]), "y2": repr(b[3]), "score": s,
                     "class_index": "8", "row_idx": i} for i, (s, b) in enumerate(raw)]
            boxes, _ = L.preprocess_frame(rows, 640, 360)
            sub = [b for b in boxes if b[2] >= K[0]]
            for fn in (L.greedy_match, LS.greedy_match):
                xy = [b[3] for b in sub]
                m = fn(xy, gts)
                ig = A2.ignore_flags(L, xy, m, igs)
                arr, _ = A2.counts_prefix([b[2] for b in sub], m, ig, len(gts), K)
                self.assertTrue(np.array_equal(arr, A2.counts_explicit(L, fn, boxes, gts, igs, K)), f"case {t}")


class OrderingAndGates(unittest.TestCase):
    def setUp(self):
        self.vids, self.meta = [], {}
        spec_ = [("test", 3), ("train", 2), ("val", 1), ("train", 10), ("test", 1), ("val", 2), ("train", 1), ("test", 2),
                 ("train", 3), ("val", 3)]
        for s, i in spec_:
            v = f"SC_{s}_video_{i:02d}"
            self.vids.append(v)
            self.meta[v] = {"split": s, "video_id": i, "camera_group": "e-CAM"}
        self.N = {v: 100 for v in self.vids}

    def mk(self, fps, fns=None, tps=None):
        cnt = {}
        for m in A2.MODELS:
            for v in self.vids:
                a = np.zeros((len(K), 4), dtype=np.int64)
                a[:, 1] = fps[v]
                a[:, 2] = 0 if fns is None else fns[v]
                a[:, 0] = 0 if tps is None else tps[v]
                cnt[(m, v)] = a
        return cnt

    def test_top8_tie_order_split_then_video_id(self):
        fps = {v: 5 for v in self.vids}  # all tied
        cnt = self.mk(fps)
        elig = {v: False for v in self.vids}
        r = A2.gates(cnt, self.vids, self.meta, elig, self.N, {v: 0 for v in self.vids}, K, L, (25, 65))
        top = r["H-FP"]["yolo11n"]["25"]["top8"]
        self.assertEqual(top, ["train:1", "train:2", "train:3", "train:10", "val:1", "val:2", "val:3", "test:1"])
        self.assertEqual(r["H-FP"]["yolo11n"]["25"]["top8_share"], Fraction(8, 10))
        # identical FPR vectors -> every pair tied everywhere -> tau-b denominator 0 -> NA -> not consistent
        self.assertIsNone(r["H-FP"]["yolo11n"]["25"]["tau_b"]["rtdetr-l"]["tau_b"])
        self.assertFalse(r["H-FP"]["yolo11n"]["25"]["consistency_ok"])

    def test_all_zero_fpr_not_concentrated(self):
        cnt = self.mk({v: 0 for v in self.vids})
        r = A2.gates(cnt, self.vids, self.meta, {v: False for v in self.vids}, self.N, {v: 0 for v in self.vids}, K, L, (25, 65))
        self.assertIsNone(r["H-FP"]["yolo11n"]["25"]["top8_share"])
        self.assertFalse(r["H-FP"]["yolo11n"]["25"]["concentration_ok"])

    def test_tstar_undefined_and_eta2_sstotal_zero(self):
        cnt = self.mk({v: 3 for v in self.vids}, fns={v: 40 for v in self.vids}, tps={v: 0 for v in self.vids})
        elig = {v: True for v in self.vids}
        r = A2.gates(cnt, self.vids, self.meta, elig, self.N, {v: 40 for v in self.vids}, K, L, (25, 65))
        self.assertEqual(r["H-T"]["yolo11n"]["n_defined"], 0)          # F1 = 0 everywhere -> undefined, not 0
        self.assertFalse(r["H-T"]["yolo11n"]["qualifies"])
        self.assertIsNone(r["H-FN"]["yolo11n"]["25"]["eta2"])         # all FNR equal -> SS_total = 0
        self.assertFalse(r["H-FN"]["yolo11n"]["25"]["ok"])
        self.assertEqual(A2.tstar(np.zeros((len(K), 4), dtype=np.int64), K), (None, Fraction(0)))

    def test_tstar_smallest_k_and_loo(self):
        a = np.zeros((len(K), 4), dtype=np.int64)
        a[:, 0] = 1; a[:, 2] = 1
        self.assertEqual(A2.tstar(a, K)[0], 5)                        # ties -> smallest k
        self.assertEqual(A2.trange([None, 10, 40]), 30)
        self.assertIsNone(A2.trange([None, 10]))

    def test_eta2_value(self):
        e = A2.eta2({"A": [Fraction(0), Fraction(0)], "B": [Fraction(1), Fraction(1)], "C": []})
        self.assertEqual(e, Fraction(1))
        e = A2.eta2({"A": [Fraction(0), Fraction(1)], "B": [Fraction(0), Fraction(1)]})
        self.assertEqual(e, Fraction(0))


class TauB(unittest.TestCase):
    def test_exact_matches_locked_and_threshold(self):
        rnd = random.Random(970)
        for _ in range(200):
            n = rnd.randint(2, 12)
            x = [Fraction(rnd.randint(0, 4)) for _ in range(n)]
            y = [Fraction(rnd.randint(0, 4)) for _ in range(n)]
            num, den2 = A2.tau_b_exact(x, y)
            lv = L.kendall_tau_b(x, y)
            if den2 == 0:
                self.assertIsNone(lv)
                self.assertFalse(A2.tau_ge(num, den2, Fraction(2, 5)))
            else:
                self.assertAlmostEqual(lv, num / math.sqrt(den2), places=12)
                self.assertEqual(A2.tau_ge(num, den2, Fraction(2, 5)), lv >= 0.4 - 1e-15 and (num * num * 25 >= 4 * den2) and num >= 0)

    def test_exact_boundary(self):
        # tau-b exactly 0.4: C-D = 2, den2 = 25 -> 2/5
        self.assertTrue(A2.tau_ge(2, 25, Fraction(2, 5)))
        self.assertFalse(A2.tau_ge(-2, 25, Fraction(2, 5)))
        self.assertFalse(A2.tau_ge(1, 25, Fraction(2, 5)))


if __name__ == "__main__":
    unittest.main()
