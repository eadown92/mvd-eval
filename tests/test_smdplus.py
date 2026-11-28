# ported from #11 02_CODE/python/tests_s106/run_tests_s106.py (sha256 a34bca3981b9a0dec375510b22560e52e30aee476ff2fbd69d806c43708392c7); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S106 Phase P unit tests for s106_plus_rescore.py (synthetic data only; the locked level-1 program is imported by path
after a SHA check for greedy_match / inter_union). Writes TEST_LOG_S106_<ts>.txt here. Exit 0 = all PASS."""
import sys
sys.dont_write_bytecode = True
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import struct  # noqa: E402
import zlib  # noqa: E402

import numpy as np  # noqa: E402

import unittest  # noqa: E402

from mvd_eval import level1 as L  # noqa: E402
from mvd_eval import smdplus as V  # noqa: E402
K = list(L.K_GRID)
RES = []


def test(name):
    def deco(fn):
        try:
            RES.append((name, "PASS", fn() or ""))
        except Exception as e:  # noqa: BLE001
            RES.append((name, "FAIL", f"{type(e).__name__}: {e}"))
        return fn
    return deco


@test("T1 coordinates: [x, y, w, h] at 1920x1080 -> (x/3, y/3, (x+w)/3, (y+h)/3), float64, no clipping")
def t1():
    assert V.plus_xyxy([300, 150, 60, 30]) == (100.0, 50.0, 120.0, 60.0)
    assert V.plus_xyxy([-6, 1070, 30, 40]) == (-2.0, 1070 / 3, 8.0, 1110 / 3)      # outside the image: kept as is
    assert V.plus_xyxy([1.0, 2.0, 3.0, 4.0]) == (1.0 / 3, 2.0 / 3, 4.0 / 3, 6.0 / 3)


@test("T2 ignore rule: a matched box is never rewritten to IGN; ignore boxes are not consumed (2 unmatched boxes on 1 ignore box -> 2 IGN)")
def t2():
    sc = [(0.0, 0.0, 10.0, 10.0)]
    ig = [(100.0, 100.0, 120.0, 120.0)]
    xy = [(0.0, 0.0, 10.0, 10.0), (100.0, 100.0, 120.0, 120.0), (100.5, 100.0, 120.5, 120.0), (300.0, 300.0, 310.0, 310.0)]
    km = np.array([90, 80, 70, 60], dtype=np.int64)
    pm = np.array(L.greedy_match(xy, sc), dtype=bool)
    on_ig = np.array([any(V.iou_ge_half(L, p, g) for g in ig) for p in xy], dtype=bool)
    on_ig[0] = True                     # force: the matched box also "overlaps" an ignore box -> must stay TP
    c = V.prefix_counts(km, pm, on_ig, len(sc), K)
    tp, fp, fn, ign = (int(x) for x in c[K.index(25)])
    assert (tp, fp, fn, ign) == (1, 1, 0, 2), (tp, fp, fn, ign)
    tp, fp, fn, ign = (int(x) for x in c[K.index(85)])
    assert (tp, fp, fn, ign) == (1, 0, 0, 0)
    tp, fp, fn, ign = (int(x) for x in c[K.index(95)])
    assert (tp, fp, fn, ign) == (0, 0, 1, 0)


@test("T3 SIZE8: shortest side x 640/1920 == 8 px (24 px at 1920) stays scoring; < 8 becomes ignore; Buoy / Other always ignore")
def t3():
    assert not V.is_small([0, 0, 24, 100]) and V.is_small([0, 0, 23.999, 100]) and V.is_small([0, 0, 100, 23])
    objs = [("Vessel/ship", [0, 0, 24, 24]), ("Boat", [100, 100, 20, 50]), ("Buoy", [500, 500, 90, 90]), ("Other", [9, 9, 99, 99])]
    sc, ig = V.split_plus(objs, False)
    assert len(sc) == 2 and len(ig) == 2
    sc8, ig8 = V.split_plus(objs, True)
    assert sc8 == [V.plus_xyxy([0, 0, 24, 24])] and len(ig8) == 3


@test("T4 definition 9: GT-vs-GT one-to-one by the locked greedy_match with #11 boxes in file (row) order")
def t4():
    plus = [(0.0, 0.0, 10.0, 10.0)]
    lab_a = [(0.0, 0.0, 9.0, 10.0), (0.0, 0.0, 10.0, 10.0)]     # first row has the lower IoU but is processed first
    assert L.greedy_match(lab_a, plus) == [True, False]
    assert L.greedy_match(list(reversed(lab_a)), plus) == [True, False]
    assert sum(L.greedy_match([(50.0, 50.0, 60.0, 60.0)], plus)) == 0


@test("T5 ranks: standard competition ranking with ties (1, 1, 3); None (no F1) ranks last")
def t5():
    from fractions import Fraction as F
    assert V.competition_ranks({"a": F(1, 2), "b": F(1, 2), "c": F(1, 3)}) == {"a": 1, "b": 1, "c": 3}
    assert V.competition_ranks({"a": F(1, 3), "b": F(2, 3), "c": F(2, 3)}) == {"a": 3, "b": 1, "c": 1}
    assert V.competition_ranks({"a": None, "b": F(0), "c": F(1)}) == {"a": 3, "b": 2, "c": 1}


@test("T6 frame shift: n + d outside 1..N -> no SMD-Plus box (None, counted); inside -> structXML[n + d - 1]")
def t6():
    fr = [[("Vessel/ship", [i, 0, 30, 30])] for i in range(5)]     # N = 5
    assert V.plus_frame(fr, 1, -1) is None and V.plus_frame(fr, 5, 1) is None and V.plus_frame(fr, 2, -3) is None
    assert V.plus_frame(fr, 3, 0) == fr[2] and V.plus_frame(fr, 3, 2) == fr[4] and V.plus_frame(fr, 1, 0) == fr[0]
    out = sum(1 for n in range(1, 6) if V.plus_frame(fr, n, 3) is None)
    assert out == 3


@test("T7 A-3 PNG writer: valid signature / IHDR / CRC, pixels round-trip through zlib; 1-px box drawn inside the image only")
def t7():
    img = np.zeros((6, 8, 3), dtype=np.uint8)
    V.draw_box(img, (1.2, 1.0, 5.0, 4.0), (255, 0, 0))
    V.draw_box(img, (-3.0, -3.0, 2.0, 2.0), (0, 255, 0))
    b = V.png_bytes(img)
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR"
    w, h = struct.unpack(">II", b[16:24])
    assert (w, h) == (8, 6)
    i = b.index(b"IDAT")
    n = struct.unpack(">I", b[i - 4:i])[0]
    raw = zlib.decompress(b[i + 4:i + 4 + n])
    rows = [raw[r * 25 + 1:(r + 1) * 25] for r in range(6)]
    assert np.array_equal(np.frombuffer(b"".join(rows), dtype=np.uint8).reshape(6, 8, 3), img)
    assert tuple(img[1, 3]) == (255, 0, 0) and tuple(img[3, 4]) == (255, 0, 0) and tuple(img[2, 2]) == (0, 0, 0)
    assert tuple(img[0, 1]) == (0, 255, 0) and tuple(img[1, 0]) == (0, 255, 0) and tuple(img[1, 1]) == (0, 255, 0)  # drawn last


class PortedHarness(unittest.TestCase):
    def test_all_cases(self):
        for name, status, info in RES:
            with self.subTest(name=name):
                self.assertEqual(status, "PASS", f"{name}: {info}")


if __name__ == "__main__":
    unittest.main()
