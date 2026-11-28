# ported from #11 02_CODE/python/tests/test_d10a_level1.py (sha256 908d54dc2452b3c206cee3de975c478e2623576559d627c04a5b1cabade62218); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit + end-to-end tests for d10a_level1_analysis.py on SYNTHETIC data only (S35).
Each test maps to ANALYSIS_CONFIG_D10A_v1 sections (C3..C11)."""
import csv
import gzip
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from fractions import Fraction

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from mvd_eval import level1 as L1  # noqa: E402
import make_synthetic_d10a as SYN  # noqa: E402

W = L1.WIN_IDS
A, B, C = L1.MODELS


def row(i, x1, y1, x2, y2, s, stem="f1"):
    return {"frame_stem": stem, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "score": s, "class_index": "8", "row_idx": i}


class T01_Threshold(unittest.TestCase):  # C5
    def test_kmax_exact_decimal(self):
        cases = {"0.25": 25, "0.2499999999999999": 24, "0.95": 95, "0.050000000000000003": 5, "0.0499999": 4,
                 "1.0": 100, "0.001": 0, "0.6500000000000000222": 65, "0.64999999999999991": 64}
        for s, k in cases.items():
            self.assertEqual(L1.score_kmax(s), k, s)

    def test_inclusive_at_fixed_point(self):
        boxes, _ = L1.preprocess_frame([row(0, "0", "0", "10", "10", "0.25")], 100, 50)
        c = L1.frame_counts_prefix(boxes, [(50.0, 0.0, 60.0, 10.0)])
        j25, j26 = L1.K_GRID.index(25), L1.K_GRID.index(26)
        self.assertEqual(int(c[j25, 1]), 1)  # kept at k=25 (>=)
        self.assertEqual(int(c[j26, 1]), 0)  # dropped at k=26


class T02_Preprocess(unittest.TestCase):  # C3
    def test_clip_and_area0(self):
        rows = [row(0, "10", "10", "20", "20", "0.9"),          # inside
                row(1, "90", "40", "110", "60", "0.8"),         # clipped, kept
                row(2, "-5", "-5", "5", "5", "0.7"),            # clipped, kept
                row(3, "105", "10", "120", "20", "0.6"),        # fully outside -> area 0 by clip
                row(4, "20", "20", "20", "30", "0.5"),          # zero width originally
                row(5, "30", "60", "40", "70", "0.4")]          # below image -> area 0 by clip
        boxes, st = L1.preprocess_frame(rows, 100, 50)
        self.assertEqual(st["n_clipped"], 4)
        self.assertEqual(st["n_area0_removed"], 3)
        self.assertEqual(st["n_area0_original"], 1)
        self.assertEqual(st["n_area0_by_clip"], 2)
        self.assertEqual(st["n_kept"], 3)
        self.assertEqual(boxes[1][3], (90.0, 40.0, 100.0, 50.0))
        self.assertEqual(boxes[2][3], (0.0, 0.0, 5.0, 5.0))

    def test_dedup_before_clip(self):
        rows = [row(0, "90", "40", "110", "60", "0.3"),
                row(1, "90", "40", "110", "60", "0.3"),         # exact text duplicate -> removed
                row(2, "90", "40", "101", "51", "0.3"),         # same box after clipping -> counted, kept
                row(3, "90", "40", "110.0", "60", "0.3")]       # differs in TEXT -> not an exact duplicate
        boxes, st = L1.preprocess_frame(rows, 100, 50)
        self.assertEqual(st["n_dup_exact_removed"], 1)
        self.assertEqual(st["n_postclip_dup"], 2)
        self.assertEqual(st["n_kept"], 3)

    def test_sort_ties_by_row(self):
        rows = [row(0, "0", "0", "1", "1", "0.5"), row(1, "0", "0", "2", "2", "0.9"), row(2, "0", "0", "3", "3", "0.5"),
                row(3, "0", "0", "4", "4", "0.50")]  # 0.50 == 0.5 as Decimal -> tie, keeps file order
        boxes, _ = L1.preprocess_frame(rows, 100, 50)
        self.assertEqual([b[1] for b in boxes], [1, 0, 2, 3])


class T02b_InputGuards(unittest.TestCase):  # C1-3, C1-5
    def test_nonfinite_pred_and_gt_stop(self):
        d = tempfile.mkdtemp(prefix="d10a_s35_nf_")
        try:
            p = os.path.join(d, "p.csv")
            hdr = "model_id,window_id,frame_stem,image_file,image_w,image_h,x1,y1,x2,y2,score,class_index,class_name\n"
            for bad in ("nan,0,10,10,0.5", "0,0,10,10,NaN", "0,0,inf,10,0.5", "0,0,10,10,abc"):
                open(p, "w").write(hdr + f"{A},w,f1,x.png,100,50,{bad},8,boat\n")
                with self.assertRaises(L1.StopAnalysis):
                    L1.read_pred_csv(p, A)
            open(p, "w").write(hdr + f"{A},w,f1,x.png,100.0,50,0,0,10,10,0.5,8,boat\n")
            with self.assertRaises(L1.StopAnalysis):
                L1.read_pred_csv(p, A)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        with self.assertRaises(L1.StopAnalysis):
            L1.gt_lines_to_xyxy("0 nan 0.5 0.2 0.2\n", 100.0, 50.0)

    def test_postclip_dup_counts_n_minus_1(self):
        rows = [row(i, "90", "40", x2, "60", "0.3") for i, x2 in enumerate(("101", "105", "110", "120"))]
        _, st = L1.preprocess_frame(rows, 100, 50)
        self.assertEqual(st["n_postclip_dup"], 3)  # one group of 4 identical clipped boxes -> 4-1


class T03_Matching(unittest.TestCase):  # C6
    def test_score_tie_first_row_wins(self):
        rows = [row(0, "0", "0", "10", "10", "0.8"), row(1, "0", "0", "10.0", "10", "0.8")]  # not an exact text dup
        boxes, st = L1.preprocess_frame(rows, 100, 50)
        self.assertEqual(st["n_dup_exact_removed"], 0)
        m = L1.greedy_match([b[3] for b in boxes], [(0.0, 0.0, 10.0, 10.0)])
        self.assertEqual(m, [True, False])

    def test_gt_iou_tie_lowest_index(self):
        # pred0 [0,0,10,10] has IoU 0.5 with BOTH ga and gb (tie) -> must take the GT with the smaller index.
        # pred1 [0,5,10,20]: IoU 0.75 with ga, 1/6 with gb. So the outcome reveals which GT pred0 took.
        ga, gb = (0.0, 0.0, 10.0, 20.0), (0.0, -10.0, 10.0, 10.0)
        preds = [(0.0, 0.0, 10.0, 10.0), (0.0, 5.0, 10.0, 20.0)]
        self.assertEqual(L1.greedy_match(preds, [ga, gb]), [True, False])  # pred0 took ga (g=0) -> pred1 FP
        self.assertEqual(L1.greedy_match(preds, [gb, ga]), [True, True])   # pred0 took gb (g=0) -> pred1 TP

    def test_iou_exactly_half(self):
        self.assertEqual(L1.greedy_match([(0.0, 0.0, 10.0, 10.0)], [(0.0, 0.0, 20.0, 10.0)]), [True])   # 100/200
        self.assertEqual(L1.greedy_match([(0.0, 0.0, 10.0, 10.0)], [(0.0, 0.0, 20.01, 10.0)]), [False])

    def test_prefix_equals_explicit(self):
        rnd = random.Random(20261016)
        for trial in range(400):
            ng = rnd.randint(0, 4)
            gts = []
            for _ in range(ng):
                x, y = rnd.randint(0, 8) * 5, rnd.randint(0, 4) * 5
                gts.append((float(x), float(y), float(x + rnd.choice([5, 10, 20])), float(y + rnd.choice([5, 10]))))
            rows = []
            for i in range(rnd.randint(0, 12)):
                x, y = rnd.randint(0, 8) * 5, rnd.randint(0, 4) * 5
                s = rnd.choice(["0.05", "0.25", "0.25", "0.3", "0.65", "0.9", "0.0499", "0.95", "0.951", "0.5"])
                rows.append(row(i, str(x), str(y), str(x + rnd.choice([5, 10, 20])), str(y + rnd.choice([5, 10])), s))
            boxes, _ = L1.preprocess_frame(rows, 100, 50)
            np.testing.assert_array_equal(L1.frame_counts_prefix(boxes, gts), L1.frame_counts_explicit(boxes, gts))


class T04_TstarP2(unittest.TestCase):  # C7, C9
    def mk(self, f1_by_k):
        c = np.zeros((L1.NK, 3), dtype=np.int64)
        for j, k in enumerate(L1.K_GRID):
            tp, fp, fn = f1_by_k(k)
            c[j] = (tp, fp, fn)
        return c

    def test_tstar_tie_lowest_and_undefined(self):
        c = self.mk(lambda k: (2, 2, 0) if k < 30 else ((4, 4, 0) if k < 50 else (1, 1, 2)))  # 2/3 tie 2/3 (8/12)
        t, fm = L1.tstar(c)
        self.assertEqual((t, fm), (5, Fraction(2, 3)))
        c0 = self.mk(lambda k: (0, 3, 2))
        self.assertEqual(L1.tstar(c0)[0], None)

    def test_p2_rules(self):
        def ts(vals):
            return dict(zip(W, vals))
        r = L1.p2_detector(ts([10, 30, 30, 30, 30, None]))     # single extreme -> A4 fails
        self.assertTrue(r["cond2"]); self.assertFalse(r["A4"]); self.assertFalse(r["qualifies"])
        r = L1.p2_detector(ts([10, 20, 30, 40, 50, None]))
        self.assertTrue(r["qualifies"]); self.assertEqual(r["undefined"], [W[5]])
        r = L1.p2_detector(ts([10, None, None, None, None, None]))  # |D| < 2
        self.assertIsNone(r["range_k"]); self.assertFalse(r["qualifies"])
        r = L1.p2_detector(ts([10, 10, 30, 30, None, None]))     # exactly 20, robust to any removal
        self.assertTrue(r["qualifies"])
        r = L1.p2_detector(ts([10, 29, 29, 29, 29, 29]))         # range 19
        self.assertFalse(r["cond2"])

    def test_gate_two_of_three(self):
        self.assertEqual(L1.gate_pass([True, True, False]), "PASS")
        self.assertEqual(L1.gate_pass([True, False, False]), "FAIL")


class T05_P1(unittest.TestCase):  # C8
    def test_top2_ties(self):
        v = dict(zip(W, [5, 5, 5, 5, 5, 5]))
        self.assertTrue(L1.in_top2(v, L1.FP_TARGET))            # all tied -> rank 1
        v = dict(zip(W, [7, 5, 1, 1, 5, 1]))                       # one strictly greater -> top-2
        self.assertTrue(L1.in_top2(v, L1.FP_TARGET))
        v = dict(zip(W, [7, 6, 1, 1, 5, 1]))                       # two strictly greater -> not
        self.assertFalse(L1.in_top2(v, L1.FP_TARGET))
        v = dict(zip(W, [0, 0, 0, 0, 0, 0]))                       # zero burden never qualifies
        self.assertFalse(L1.in_top2(v, L1.FP_TARGET))
        self.assertEqual(L1.comp_rank(dict(zip(W, [7, 5, 1, 1, 5, 1])), L1.FP_TARGET), 2)

    def test_a3_span(self):
        def flags(lo, hi):
            return {k: lo <= k <= hi for k in L1.K_GRID}
        self.assertEqual(L1.run_span(flags(20, 30), 25), (20, 30))     # 11 points -> width 10
        self.assertIsNone(L1.run_span(flags(40, 60), 25))
        self.assertEqual(L1.run_span(flags(5, 95), 65), (5, 95))

    def test_p1_detector(self):
        def units(cfp_lo, cfp_hi):
            u = {}
            for w in W:
                c = np.zeros((L1.NK, 3), dtype=np.int64)
                for j, k in enumerate(L1.K_GRID):
                    if w == L1.FP_TARGET:
                        fp = 10 if cfp_lo <= k <= cfp_hi else 1
                    else:
                        fp = 3 if w in (W[0], W[1]) else 1  # outside the interval two windows exceed MVI1470
                    fn = 9 if w == L1.FN_TARGET else 1
                    c[j] = (1, fp, fn)
                u[w] = c
            return u
        self.assertTrue(L1.p1_detector(units(20, 30))["qualifies"])    # 11 points incl. 25
        self.assertFalse(L1.p1_detector(units(21, 30))["qualifies"])   # 10 points
        r = L1.p1_detector(units(60, 70))
        self.assertTrue(r["qualifies"]); self.assertFalse(r["fixed"][25]["ok"]); self.assertTrue(r["fixed"][65]["ok"])
        self.assertFalse(L1.p1_detector(units(40, 60))["qualifies"])   # long run but no fixed point inside


class T06_RankAssoc(unittest.TestCase):  # C11-4
    def test_tau_b(self):
        self.assertAlmostEqual(L1.kendall_tau_b([1, 2, 3, 4], [1, 2, 3, 4]), 1.0)
        self.assertAlmostEqual(L1.kendall_tau_b([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertAlmostEqual(L1.kendall_tau_b([1, 2, 2, 3], [1, 2, 3, 3]), 0.8)  # C=4, D=0, n1=n2=1
        self.assertIsNone(L1.kendall_tau_b([1, 1, 1], [1, 2, 3]))


class T07_Bootstrap(unittest.TestCase):  # C11-6
    def test_block_len(self):
        for n, b in {1: 1, 8: 2, 9: 3, 216: 6, 259: 7, 326: 7, 343: 7, 344: 8, 349: 8, 389: 8}.items():
            self.assertEqual(L1.block_len(n), b, n)

    def test_seed_equivalence(self):
        for w in range(6):
            a = np.random.Generator(np.random.PCG64(np.random.SeedSequence(20261011).spawn(6)[w])).integers(0, 100, 20)
            b = np.random.Generator(np.random.PCG64(L1.seed_seq(w, 1))).integers(0, 100, 20)
            np.testing.assert_array_equal(a, b)
        s1, _ = L1.make_starts(0, 1, 50, 30, 4)
        s2, _ = L1.make_starts(0, 1, 50, 30, 4)
        s3, _ = L1.make_starts(0, 2, 50, 30, 4)
        np.testing.assert_array_equal(s1, s2)
        self.assertFalse(np.array_equal(s1, s3))

    def test_block_sums_vs_naive(self):
        rng = np.random.default_rng(7)
        for n, b in ((10, 3), (9, 3), (7, 7), (11, 4), (5, 1)):
            Cm = rng.integers(0, 5, size=(n, 4, 3)).astype(np.int64)
            starts, K = L1.make_starts(1, 1, n, 50, b)
            self.assertEqual(K, -(-n // b))
            np.testing.assert_array_equal(L1.boot_sums(Cm, starts, b), L1.boot_sums_naive(Cm, starts, b))

    def test_jackknife(self):
        Cm = np.arange(10 * 2 * 3, dtype=np.int64).reshape(10, 2, 3)
        J = L1.jack_sums(Cm, 4)  # blocks [0:4],[4:8],[8:10]
        self.assertEqual(J.shape[0], 3)
        np.testing.assert_array_equal(J[2], Cm[:8].sum(axis=0))
        np.testing.assert_array_equal(J[0], Cm[4:].sum(axis=0))

    def test_bca_paths(self):
        # B5-01 semantics kept verbatim: std must be exactly 0 (0.5 is exact in binary; 0.3 would give ~1e-17)
        self.assertEqual(L1.bca_interval(np.full(500, 0.5), 0.5, np.full(10, 0.5))[2], "percentile_degenerate")
        bt = np.linspace(0.5, 0.6, 500)
        self.assertEqual(L1.bca_interval(bt, 0.1, np.linspace(0, 1, 10))[2], "percentile_fallback_z0")
        self.assertEqual(L1.bca_interval(bt[:50], 0.55, np.linspace(0, 1, 10))[2], "undefined")
        rng = np.random.default_rng(3)
        x = rng.normal(0, 1, 200)
        idx = rng.integers(0, 200, size=(4000, 200))
        bm = x[idx].mean(axis=1)
        jk = np.array([np.delete(x, i).mean() for i in range(200)])
        lo, hi, meth = L1.bca_interval(bm, x.mean(), jk)
        plo, phi = np.percentile(bm, [2.5, 97.5])
        self.assertEqual(meth, "BCa")
        self.assertLess(abs(lo - plo), 0.02); self.assertLess(abs(hi - phi), 0.02)
        self.assertTrue(lo < x.mean() < hi)

    def test_gains_and_undefined_tstar(self):
        F = np.array([[0.2, 0.5, 0.5, 0.1], [0.0, 0.0, 0.0, 0.0], [np.nan, np.nan, np.nan, np.nan]])
        save = L1.K_GRID
        try:
            L1.K_GRID = [5, 6, 7, 8]
            d, ts = L1.gains(F, 3)
        finally:
            L1.K_GRID = save
        self.assertAlmostEqual(d[0], 0.4); self.assertEqual(ts[0], 6)   # tie -> lowest k
        self.assertEqual(d[1], 0.0); self.assertEqual(ts[1], -1)         # all zero -> undefined
        self.assertTrue(np.isnan(d[2])); self.assertEqual(ts[2], -1)


class T08_EndToEnd(unittest.TestCase):  # C1, C10, C12 on the synthetic tree
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="d10a_s35_")
        cls.paths, cls.spec = SYN.build(os.path.join(cls.tmp, "fx"))
        cls.out = os.path.join(cls.tmp, "out1")
        cls.res = cls._run(cls.paths, cls.spec, cls.out, B=300)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def _run(paths, spec, out, B=300, skip=False):
        argv = ["--run-dir", paths["run_dir"], "--data-root", paths["data_root"], "--member-list", paths["member_list"],
                "--config", paths["config"], "--gate-card", paths["gate_card"], "--out-dir", out, "--boot-B", str(B)]
        if skip:
            argv.append("--skip-bootstrap")
        return L1.main(argv, spec=spec)

    def test_primary_expected(self):
        pj = json.load(open([f for f in self.res["files"] if "_PRIMARY_" in f][0]))
        self.assertEqual(pj["P1"], "PASS"); self.assertEqual(pj["P2"], "PASS")
        q = {m: (pj["models"][m]["P1_qualifies"], pj["models"][m]["P2_qualifies"]) for m in L1.MODELS}
        self.assertEqual(q, {A: (True, True), B: (True, False), C: (False, True)})
        exp_t = {A: [11, 31, None, 51, 5, 71], B: [11, 13, None, 15, 5, 61], C: [None, 21, 26, 41, 5, 81]}
        for m in L1.MODELS:
            self.assertEqual([pj["models"][m]["tstar_k"][w] for w in W], exp_t[m], m)
        self.assertEqual(pj["models"][A]["undefined_tstar"], [W[2]])
        self.assertEqual(pj["models"][C]["undefined_tstar"], [W[0]])
        self.assertFalse(pj["models"][B]["P2_A4"]); self.assertFalse(pj["models"][B]["P2_loo"][W[5]]["ok"])
        self.assertEqual(pj["models"][A]["P1_fixed"]["25"]["span_k"], [5, 95])

    def test_preproc_counts(self):
        f = [x for x in self.res["files"] if "_PREPROC_" in x][0]
        rows = {(r["model"], r["window"]): r for r in csv.DictReader(open(f))}
        r = rows[(A, W[1])]
        self.assertEqual((r["n_rows"], r["n_clipped"], r["n_area0_removed"], r["n_area0_original"], r["n_area0_by_clip"],
                          r["n_postclip_dup"], r["n_kept"]), ("16", "3", "2", "1", "1", "1", "14"))
        r = rows[(A, W[3])]
        self.assertEqual((r["n_rows"], r["n_dup_exact_removed"], r["n_kept"]), ("15", "1", "14"))

    def test_counts_and_perframe_consistent(self):
        f = [x for x in self.res["files"] if "_COUNTS_" in x][0]
        rows = {(r["model"], r["unit"], r["k"]): r for r in csv.DictReader(open(f))}
        self.assertEqual((rows[(A, W[1], "30")]["TP"], rows[(A, W[1], "30")]["FP"]), ("6", "8"))
        self.assertEqual(rows[(A, W[1], "31")]["FP"], "0")
        self.assertEqual((rows[(C, W[2], "25")]["FP"], rows[(C, W[2], "26")]["FP"]), ("6", "0"))  # "0.25" inclusive
        self.assertEqual(rows[(C, W[0], "50")]["P"], "NA")                                     # no predictions
        self.assertEqual(rows[(A, W[4], "50")]["FP_rank"], "1")
        g = [x for x in self.res["files"] if "_PERFRAME_" in x][0]
        tot = {}
        for r in csv.DictReader(gzip.open(g, "rt")):
            key = (r["model"], r["window"], r["k"])
            t = tot.setdefault(key, [0, 0, 0])
            for i, c in enumerate(("TP", "FP", "FN")):
                t[i] += int(r[c])
        for (m, w, k), t in tot.items():
            rr = rows[(m, w, k)]
            self.assertEqual(t, [int(rr["TP"]), int(rr["FP"]), int(rr["FN"])])

    def test_explicit_recompute_matches(self):
        data = L1.verify_and_load(type("a", (), self.paths)(), self.spec, {})
        for m in L1.MODELS:
            for w in W:
                tot = np.zeros((L1.NK, 3), dtype=np.int64)
                for s in data["frames"][w]:
                    key = (w, s)
                    boxes, _ = L1.preprocess_frame(data["preds"][m].get(key, []), *data["sizes"][key])
                    tot += L1.frame_counts_explicit(boxes, data["gt"][key])
                np.testing.assert_array_equal(tot, self.res["result"]["models"][m]["units"][w])

    def test_outputs_named_and_hashed(self):
        TS = self.res["TS"]
        names = sorted(os.path.basename(f) for f in self.res["files"])
        must = [f"D10A_L1_PREPROC_{L1.PS}_{TS}.csv", f"D10A_L1_COUNTS_{L1.PS}_{TS}.csv",
                f"D10A_L1_PERFRAME_{L1.PS}_{TS}.csv.gz", f"D10A_L1_P1_{L1.PS}_{TS}.csv", f"D10A_L1_P2_{L1.PS}_{TS}.csv",
                f"D10A_L1_PRIMARY_{L1.PS}_{TS}.json", f"D10A_L1_SECONDARY_{L1.PS}_{TS}.csv",
                f"D10A_L1_RANKASSOC_{L1.PS}_{TS}.csv", f"D10A_L1_CONFIG_{TS}.txt",
                f"D10A_L1_TSTAR_DIST_{L1.PS}_bootCMB_B300_seed20261011_bx1_{TS}.csv"] + \
               [f"D10A_L1_BOOT_{L1.PS}_bootCMB_B300_seed20261011_bx{m}_{TS}.csv" for m in (1, 2, 4)]
        for n in must:
            self.assertIn(n, names)
        sums = open(os.path.join(self.out, f"SHA256SUMS_L1_{TS}.txt")).read().splitlines()
        self.assertEqual(len(sums), len(self.res["files"]))
        for line in sums:
            h, n = line.split("  ")
            self.assertEqual(L1.sha256_file(os.path.join(self.out, n)), h)
        cfg = open(os.path.join(self.out, f"D10A_L1_CONFIG_{TS}.txt"), encoding="utf-8").read()
        for key in ("program_sha256", "config_sha256", "seal", "numpy", "starts_sha256_w0_m1", "started", "finished"):
            self.assertIn(key, cfg)
        self.assertIn("+08:00", cfg)

    def test_bootstrap_rows(self):
        f = [x for x in self.res["files"] if "_BOOT_" in x and "_bx1_" in x][0]
        rows = list(csv.DictReader(open(f)))
        units = {r["unit"] for r in rows}
        self.assertEqual(units, set(W) | {"merged6"})
        g = [r for r in rows if r["model"] == A and r["unit"] == W[0] and r["stat"] == "GAIN_ref65"][0]
        self.assertEqual(g["block_len"], "2")  # n=5 -> b=2
        self.assertNotEqual(g["bias_corrected"], "NA")
        f4 = [x for x in self.res["files"] if "_BOOT_" in x and "_bx4_" in x][0]
        ks = {r["k"] for r in csv.DictReader(open(f4)) if r["stat"] == "F1"}
        self.assertEqual(ks, {"25", "65"})

    def test_deterministic_rerun(self):
        out2 = os.path.join(self.tmp, "out2")
        res2 = self._run(self.paths, self.spec, out2, B=300)
        for f1 in self.res["files"]:
            if "_CONFIG_" in f1:
                continue
            n2 = os.path.basename(f1).replace(self.res["TS"], res2["TS"])
            self.assertEqual(L1.sha256_file(f1), L1.sha256_file(os.path.join(out2, n2)), os.path.basename(f1))

    def test_stop_conditions(self):
        bad = dict(self.spec); bad["gt_total"] = self.spec["gt_total"] + 1
        with self.assertRaises(L1.StopAnalysis):
            self._run(self.paths, bad, os.path.join(self.tmp, "o3"), skip=True)
        bad = dict(self.spec); bad["seal"] = "0" * 64
        with self.assertRaises(L1.StopAnalysis):
            self._run(self.paths, bad, os.path.join(self.tmp, "o4"), skip=True)
        bad = dict(self.spec); bad["config_sha256"] = "1" * 64
        with self.assertRaises(L1.StopAnalysis):
            self._run(self.paths, bad, os.path.join(self.tmp, "o5"), skip=True)
        p2, s2 = SYN.build(os.path.join(self.tmp, "fx_png"), mutate="png_size")
        with self.assertRaises(L1.StopAnalysis):
            self._run(p2, s2, os.path.join(self.tmp, "o6"), skip=True)
        for o in ("o3", "o4", "o5", "o6"):
            d = os.path.join(self.tmp, o)
            self.assertTrue(not os.path.exists(d) or not any("_COUNTS_" in n for n in os.listdir(d)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
