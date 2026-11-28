#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic unit tests for mvd_eval/seaclips_ci.py (package copy of the locked tests run_tests_seaclips_ci.py; see
PORTING.md).

Spec list: integer micro-unit parsing; even-n median comparison; R1 / R2 / R3 boundaries; reproducible under a fixed
seed; stratified resampling keeps every camera group's n. Plus: half-to-even printing, leave-one-group-out n < 20 flag,
HOLD on perturbed locked values, seal / hash STOP, no video names in any output, write-check helper (T01-T11, the
locked tests), and T12 (package addition) for the input check without a manifest. Only small hand-made data, in
memory or in a temporary directory deleted afterwards.
Run with `python -B -m unittest discover -s tests` (one unittest test per T function) or directly
(`python -B tests/test_seaclips_ci.py`: prints one line per test and 'N/N PASS' or 'k/N FAIL').
"""
import sys
sys.dont_write_bytecode = True

import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from fractions import Fraction  # noqa: E402

import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mvd_eval.seaclips_ci as M  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def raises_stop(fn, *a, contains=None):
    try:
        fn(*a)
    except M.Stop as e:
        return contains is None or contains in str(e)
    return False


# ------------------------------------------------------------------------------------------------ tests
@test
def T01_parse_micro():
    assert M.parse_micro("0.012345") == 12345
    assert M.parse_micro("-0.000001") == -1
    assert M.parse_micro("1.000000") == 1_000_000
    assert M.parse_micro("-1.366873") == -1_366_873
    assert M.parse_micro("0.000000") == 0 and M.parse_micro("-0.000000") == 0
    for bad in ["0.01234", "0.0123456", "1e-5", "NA", "", " 0.000001", "+0.000001", ".000001"]:
        assert raises_stop(M.parse_micro, bad), bad


@test
def T02_even_median_compare():
    m2 = M.m2_rows(np.array([[0, 20000], [0, 19999], [19999, 20001]], dtype=np.int64))
    assert m2.tolist() == [20000, 19999, 40000]
    assert (m2 >= M.R1_M2).tolist() == [True, False, True]  # med 0.01 exactly passes; 0.0099995 does not
    assert M.m2_rows(np.array([[30000, 0, 10000]], dtype=np.int64)).tolist() == [20000]  # odd n: 2 x middle
    assert M.m2_rows(np.array([[-1, 1]], dtype=np.int64)).tolist() == [0]  # median 0 -> m2 0 (<= 0 holds)


def st(m2_Dv, npos, m2_AB, m2_BA, n, nneg=0):
    return {"m2_Dv": np.array([m2_Dv]), "npos": np.array([npos]), "nneg": np.array([nneg]),
            "m2_AB": np.array([m2_AB]), "m2_BA": np.array([m2_BA]), "n": n}


@test
def T03_reading_boundaries():
    c = lambda *a: str(M.classify(st(*a))[0])  # noqa: E731
    assert c(20000, 20, 1, 1, 30) == "R1"          # 3 x 20 = 60 = 2 x 30, med = 0.01 exactly
    assert c(19999, 20, 1, 1, 30) == "R3"          # med just under 0.01
    assert c(20000, 19, 1, 1, 30) == "R3"          # 57 < 60
    assert c(20000, 20, 0, 1, 30) == "R3"          # med_AB = 0 is not > 0
    assert c(20000, 20, 1, 0, 30) == "R3"
    assert c(0, 10, 0, 0, 30) == "R2"              # med 0, 3 x 10 = 30 = n, both directions 0
    assert c(1, 10, 0, 0, 30) == "R3"              # med 0.0000005 > 0
    assert c(0, 11, 0, 0, 30) == "R3"              # 33 > 30
    assert c(0, 10, 1, 0, 30) == "R3"              # med_AB > 0
    assert c(-5, 0, -1, -1, 30) == "R2"
    assert M.reading_original(st(20000, 13, 1, 1, 19)) == "NC"   # original sample n < 20
    assert M.reading_original(st(20000, 14, 1, 1, 20)) == "R1"  # 42 >= 40
    # resamples of n < 20 are classified (no NC)
    assert str(M.classify(st(20000, 13, 1, 1, 19))[0]) == "R1"


@test
def T04_fixed_seed_reproducible():
    groups = synth_groups(np.random.default_rng(1))
    a, b = M.boot_main(groups), M.boot_main(groups)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    rng = np.random.default_rng(M.SEED_MAIN)
    for s in M.SCHEMES:
        for d in M.DETECTORS:
            n = groups[(s, d)]["n"]
            assert np.array_equal(a[(s, d)], rng.integers(0, n, size=(M.B_BOOT, n)))  # spec 6.1 call order
    g1, g2 = M.boot_gap(synth_gap(np.random.default_rng(2))), M.boot_gap(synth_gap(np.random.default_rng(2)))
    assert all(np.array_equal(g1[d], g2[d]) for d in M.DETECTORS)
    t1 = M.build_tables(groups, synth_gap(np.random.default_rng(2)))
    t2 = M.build_tables(groups, synth_gap(np.random.default_rng(2)))
    assert t1 == t2


@test
def T05_stratified_keeps_group_n():
    groups = synth_groups(np.random.default_rng(3))
    idx = M.boot_strat(groups)
    rng = np.random.default_rng(M.SEED_STRAT)
    for s in M.SCHEMES:
        for d in M.DETECTORS:
            g = groups[(s, d)]
            cams = sorted(set(g["cam"].tolist()))
            assert cams == [c for c in ["Axis", "FLIR", "e-CAM"] if c in cams]  # string order
            parts = []
            for cg in cams:
                pos = np.flatnonzero(g["cam"] == cg)
                parts.append(pos[rng.integers(0, len(pos), size=(M.B_BOOT, len(pos)))])
                assert np.all((g["cam"][idx[(s, d)]] == cg).sum(axis=1) == len(pos))
            assert np.array_equal(idx[(s, d)], np.concatenate(parts, axis=1))  # spec 6.2 call order
    # a group lacking one camera group: no call is made for it
    g = {"n": 4, "cam": np.array(["Axis", "Axis", "e-CAM", "e-CAM"]),
         **{f: np.array([1, 2, 3, 4], dtype=np.int64) for f in M.D1_FIELDS}}
    assert M.camera_groups(g) == ["Axis", "e-CAM"]


@test
def T06_printing_half_even():
    assert M.fmt_micro(12345.5) == "0.012346"   # tie -> even (6)
    assert M.fmt_micro(12344.5) == "0.012344"   # tie -> even (4)
    assert M.fmt_micro(-12345.5) == "-0.012346"
    assert M.fmt_micro(-0.4) == "0.000000"       # no negative zero
    assert M.fmt_micro(0.0) == "0.000000"
    assert M.fmt_micro(1_366_873.0) == "1.366873"
    assert M.fmt_micro(12345.4999) == "0.012345"
    assert M.fmt_ratio(1.0, 3) == "0.333333" and M.fmt_ratio(2.0, 3) == "0.666667"
    assert M.fmt_ratio(1.0, 2_000_000) == "0.000000" and M.fmt_ratio(3.0, 2_000_000) == "0.000002"
    assert M.fmt_ratio(37.975, 48) == "0.791146"  # 0.79114583... (float 37.975 is 37.97499999...)
    assert M.fmt_ratio(9500.0, 10_000) == "0.950000"


@test
def T07_logo_flag_and_layout():
    groups = synth_groups(np.random.default_rng(4))
    summary, strat, gaprows = M.build_tables(groups, synth_gap(np.random.default_rng(5)))
    assert len(summary) == 12 and len(gaprows) == 3
    assert all(len(r) == len(M.SUMMARY_HEADER) for r in summary)
    assert all(len(r) == len(M.STRAT_HEADER) for r in strat)
    assert all(len(r) == len(M.GAP_HEADER) for r in gaprows)
    h = M.STRAT_HEADER
    logo = [dict(zip(h, r)) for r in strat if r[0] == "LOGO"]
    stra = [dict(zip(h, r)) for r in strat if r[0] == "STRAT"]
    assert len(stra) == 12 and len(logo) == sum(len(M.camera_groups(g)) for g in groups.values())
    for r in logo:
        n = int(r["n"])
        assert r["n_lt20"] == ("Y" if n < 20 else "N")
        assert r["reading"] in ("R1", "R2", "R3")  # classified even when n < 20 (ruling A4)
        assert r["n_" + r["dropped_group"]] == "0"
        assert r["med_Dv_lo"] == "NA" and r["freq_R1"] == "NA"
    assert any(r["n_lt20"] == "Y" for r in logo) and any(r["n_lt20"] == "N" for r in logo)
    for r in summary + [x for x in strat if x[0] == "STRAT"]:
        freqs = [Fraction(x) for x in r[-3:]]
        assert sum(freqs) == 1
    # interval brackets: lo <= hi for every statistic
    for r in [dict(zip(M.SUMMARY_HEADER, x)) for x in summary]:
        for s_ in M.STATS:
            assert Fraction(r[s_ + "_lo"]) <= Fraction(r[s_ + "_hi"])


@test
def T08_no_unit_names_in_output():
    tmp = tempfile.mkdtemp(prefix="seaclips_ci_test_")
    try:
        d1_spec, a2_spec = make_runs(tmp, np.random.default_rng(6))
        out = M.load_and_check(os.path.join(tmp, "D1RUN"), os.path.join(tmp, "A2RUN"), d1_spec, a2_spec, False)
        tables = M.build_tables(out["groups"], out["gap"])
        cells = {c for t in tables for r in t for c in r}
        assert not any("VID" in c for c in cells)
        assert {r[2] for r in tables[0]} == {str(g["n"]) for g in out["groups"].values()}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def T09_end_to_end_and_holds():
    tmp = tempfile.mkdtemp(prefix="seaclips_ci_test_")
    try:
        d1_spec, a2_spec = make_runs(tmp, np.random.default_rng(8))
        d1_dir, a2_dir = os.path.join(tmp, "D1RUN"), os.path.join(tmp, "A2RUN")
        out = M.load_and_check(d1_dir, a2_dir, d1_spec, a2_spec, card_prefixes=False)
        assert len(out["repro"]) == 3
        # perturbations of locked values -> HOLD
        for fname, key, col, newval, msg in [
                ("D1_SUMMARY.csv", ("H2", "yolo11n"), "Delta_q50", +2, "Delta_q50"),
                ("D1_SUMMARY.csv", ("I4", "rtdetr-l"), "n_Delta_gt0", +1, "n_Delta_gt0"),
                ("D1_SUMMARY.csv", ("H2buf15", "yolo11n"), "med_Delta_BA", -2, "med_Delta_BA"),
                ("D1_READING.csv", "rtdetr-l", "reading", "R9", "reading"),
                ("A2_SUMMARY.csv", "yolo11n", "n_cost_gt_0.10", +1, "n_cost_gt_0.10"),
                ("A2_SUMMARY.csv", "rtdetr-l", "cost_median", +2, "cost_median")]:
            t2 = os.path.join(tmp, "p")
            shutil.rmtree(t2, ignore_errors=True)
            shutil.copytree(tmp, t2, ignore=shutil.ignore_patterns("p"))
            run = "A2RUN" if fname.startswith("A2") else "D1RUN"
            p = os.path.join(t2, run, "tables", fname)
            perturb(p, key, col, newval)
            spec = d1_spec if run == "D1RUN" else a2_spec
            spec2 = reseal(os.path.join(t2, run), spec)
            args = (os.path.join(t2, "D1RUN"), os.path.join(t2, "A2RUN"),
                    spec2 if run == "D1RUN" else d1_spec, spec2 if run == "A2RUN" else a2_spec, False)
            assert raises_stop(M.load_and_check, *args, contains="HOLD"), msg
            assert raises_stop(M.load_and_check, *args, contains=msg), msg
        # tolerance: a 1-micro difference in a median is accepted
        t2 = os.path.join(tmp, "p")
        shutil.rmtree(t2, ignore_errors=True)
        shutil.copytree(tmp, t2, ignore=shutil.ignore_patterns("p"))
        perturb(os.path.join(t2, "D1RUN", "tables", "D1_SUMMARY.csv"), ("H2", "yolo11n"), "Delta_q50", +1)
        spec2 = reseal(os.path.join(t2, "D1RUN"), d1_spec)
        M.load_and_check(os.path.join(t2, "D1RUN"), os.path.join(t2, "A2RUN"), spec2, a2_spec, False)
        # wrong seal / changed file without reseal -> STOP
        bad = dict(d1_spec, seal="0" * 64)
        assert raises_stop(M.load_and_check, d1_dir, a2_dir, bad, a2_spec, False, contains="seal")
        with open(os.path.join(t2, "D1RUN", "tables", "D1_PERUNIT.csv"), "a", encoding="utf-8") as f:
            f.write("\n")
        assert raises_stop(M.load_and_check, os.path.join(t2, "D1RUN"), os.path.join(t2, "A2RUN"), spec2, a2_spec,
                           False, contains="D1_PERUNIT")
        # a non-6-decimal analysis value -> STOP
        shutil.rmtree(t2, ignore_errors=True)
        shutil.copytree(tmp, t2, ignore=shutil.ignore_patterns("p"))
        p = os.path.join(t2, "D1RUN", "tables", "D1_PERUNIT.csv")
        with open(p, encoding="utf-8") as f:
            txt = f.read()
        lines = txt.split("\n")
        i = next(j for j in range(1, len(lines)) if lines[j].split(",")[M_COL["set"]] == "C")  # non-C rows ignored
        row = lines[i].split(",")
        row[M_COL["Delta_v"]] = "0.01"
        lines[i] = ",".join(row)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
        spec2 = reseal(os.path.join(t2, "D1RUN"), d1_spec)
        assert raises_stop(M.load_and_check, os.path.join(t2, "D1RUN"), os.path.join(t2, "A2RUN"), spec2, a2_spec,
                           False, contains="6-decimal")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def T10_write_check_helper():
    saved = list(M.WRITTEN)
    try:
        M.WRITTEN[:] = ["/dev/null", "/x/run/tables/a.csv"]
        assert M.write_check("/x/run/tables") == []
        M.WRITTEN.append("/x/run/b.csv")
        assert M.write_check("/x/run/tables") == ["/x/run/b.csv"]
        M.WRITTEN[:] = ["/dev/nullx"]
        assert M.write_check("/x/run/tables") == ["/dev/nullx"]
        M.WRITTEN[:] = ["/x/run/tables/a.csv"]
        assert M.write_check(None) == ["/x/run/tables/a.csv"]  # --check-only: nothing may be written
    finally:
        M.WRITTEN[:] = saved


@test
def T11_gap_order_video_name_then_split():
    rows = []
    for d in M.DETECTORS:
        rows += [{"detector": d, "split": "val", "video_name": "B", "cost": "0.300000"},
                 {"detector": d, "split": "train", "video_name": "B", "cost": "0.200000"},
                 {"detector": d, "split": "test", "video_name": "B", "cost": "0.100000"},
                 {"detector": d, "split": "test", "video_name": "A", "cost": "0.400000"},
                 {"detector": d, "split": "train", "video_name": "C", "cost": "NA"}]
    gap = M.load_gap(rows)
    for d in M.DETECTORS:  # (A, test), (B, test), (B, train), (B, val); NA excluded
        assert gap[d]["cost"].tolist() == [400000, 100000, 200000, 300000] and gap[d]["n"] == 4
    rows.append({"detector": "yolo11n", "split": "val", "video_name": "B", "cost": "0.500000"})
    assert raises_stop(M.load_gap, rows, contains="duplicate (video_name, split)")


# ------------------------------------------------------------------------------------------------ synthetic data
CAMS = ["e-CAM", "Axis", "FLIR"]


def synth_groups(rng):
    out = {}
    for s in M.SCHEMES:
        for d in M.DETECTORS:
            n = int(rng.integers(21, 45))  # dropping one third leaves 14-29 videos: both n_lt20 flags occur
            cam = np.array([CAMS[i % 3] for i in range(n)])
            cam = cam[np.argsort(rng.random(n))]
            rec = {"n": n, "cam": cam}
            for f in M.D1_FIELDS:
                rec[f] = rng.integers(-60000, 90000, size=n).astype(np.int64)
            out[(s, d)] = rec
    return out


def synth_gap(rng):
    out = {}
    for d in M.DETECTORS:
        n = int(rng.integers(40, 50))
        out[d] = {"n": n, "cost": rng.integers(0, 300000, size=n).astype(np.int64)}
    return out


PERUNIT_HEADER = ["scheme", "detector", "unit", "split", "camera_group", "G_A", "G_B", "in_E", "set", "kA", "kB",
                  "FmaxA", "FmaxB", "Delta_AB", "Delta_BA", "delta_AB", "delta_BA", "D_AB", "D_BA", "Delta_v",
                  "delta_v", "D_v"]
M_COL = {c: i for i, c in enumerate(PERUNIT_HEADER)}


def d6(v):
    return ("-" if v < 0 else "") + f"{abs(v) // 1_000_000}.{abs(v) % 1_000_000:06d}"


def fmed(vals):
    s = sorted(vals)
    n = len(s)
    return Fraction(s[(n - 1) // 2] + s[n // 2], 2)


def d6f(fr):  # Fraction (micro) -> 6-decimal string, round half up away from zero; only used to fake locked values
    q = int((abs(fr) + Fraction(1, 2)) // 1)
    return d6(q if fr >= 0 else -q)


def ref_reading(dv, ab, ba):
    n = len(dv)
    if n < 20:
        return "NC"
    md, npos = fmed(dv), sum(1 for x in dv if x > 0)
    if md >= 10000 and 3 * npos >= 2 * n and fmed(ab) > 0 and fmed(ba) > 0:
        return "R1"
    if md <= 0 and 3 * npos <= n and fmed(ab) <= 0 and fmed(ba) <= 0:
        return "R2"
    return "R3"


def write_rows(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(header)
        w.writerows(rows)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def reseal(run_dir, spec):
    files = {}
    lines = []
    for k, (relp, _) in spec["files"].items():
        h = sha(os.path.join(run_dir, relp))
        files[k] = (relp, h)
        lines.append(f"{h}\t{relp.replace('/', chr(92))}")
    lines.append(f"{'0' * 64}\tCONSOLE.log")
    man = os.path.join(run_dir, "RUN_MANIFEST.sha256")
    with open(man, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")
    seal = sha(man)
    with open(os.path.join(run_dir, "RUN_SEAL.txt"), "w", encoding="utf-8", newline="") as f:
        f.write(f"ManifestSHA256={seal}\r\n")
    return {"run_id": spec["run_id"], "seal": seal, "files": files}


def make_runs(tmp, rng):
    d1_dir, a2_dir = os.path.join(tmp, "D1RUN"), os.path.join(tmp, "A2RUN")
    os.makedirs(os.path.join(d1_dir, "tables"))
    os.makedirs(os.path.join(a2_dir, "tables"))
    rows, srows, rrows = [], [], []
    for s in M.SCHEMES:
        for d in M.DETECTORS:
            n = 21 if (s, d) == ("H2", "yolo11n") else int(rng.integers(20, 28))  # odd n: integer median (T09 tol)
            vals = {f: [int(v) for v in rng.integers(-40000, 80000, size=n)] for f in M.D1_FIELDS}
            if s == "H2" and d == "rtdetr-l":
                vals["Delta_v"][0] = 0  # a zero value
            for i in range(n):
                r = ["x"] * len(PERUNIT_HEADER)
                r[0], r[1], r[2], r[4], r[8] = s, d, f"VID{i:03d}", CAMS[i % 3], "C"
                for f in M.D1_FIELDS:
                    r[M_COL[f]] = d6(vals[f][i])
                rows.append(r)
            for j in range(3):  # non-C rows are ignored (may carry NA)
                r = ["NA"] * len(PERUNIT_HEADER)
                r[0], r[1], r[2], r[4], r[8] = s, d, f"VIDX{j}", CAMS[j], ["S1_AB", "NA_both", "NOT_IN_E"][j]
                rows.append(r)
            dv = vals["Delta_v"]
            srows.append([s, d, str(n), str(sum(1 for x in dv if x > 0)), str(sum(1 for x in dv if x == 0)),
                          str(sum(1 for x in dv if x < 0)), d6f(fmed(dv)), d6f(fmed(vals["delta_v"])),
                          d6f(fmed(vals["Delta_AB"])), d6f(fmed(vals["Delta_BA"])),
                          ref_reading(dv, vals["Delta_AB"], vals["Delta_BA"]) if s == "H2" else "NA"])
            if s == "H2":
                rrows.append([d, srows[-1][-1]])
    rows = rows[::-1]  # file order must not matter
    write_rows(os.path.join(d1_dir, "tables", "D1_PERUNIT.csv"), PERUNIT_HEADER, rows)
    write_rows(os.path.join(d1_dir, "tables", "D1_SUMMARY.csv"),
               ["scheme", "detector", "n_C", "n_Delta_gt0", "n_Delta_eq0", "n_Delta_lt0", "Delta_q50", "delta_q50",
                "med_Delta_AB", "med_Delta_BA", "reading"], srows)
    write_rows(os.path.join(d1_dir, "tables", "D1_READING.csv"), ["detector", "reading"], rrows + [["OVERALL", "R3"]])
    vrows, arows = [], []
    for d in M.DETECTORS:
        n = int(rng.integers(30, 40))
        cost = [int(v) for v in rng.integers(0, 250000, size=n)]
        for i in range(n):  # names repeat across splits, as in the real PERVIDEO (ruling A5)
            vrows.append([d, ["train", "test", "val"][i % 3], str(i), f"VID{i // 3:03d}", CAMS[i % 3], "1", "0.5",
                          "10", "20", "0.4", d6(cost[i])])
        vrows.append([d, "test", "99", "VID999", "Axis", "0", "NA", "NA", "20", "NA", "NA"])
        arows.append([d, "20", str(n + 1), str(n), "1", d6f(fmed(cost)), str(sum(1 for c in cost if c > 100000))])
    write_rows(os.path.join(a2_dir, "tables", "A2_PERVIDEO.csv"),
               ["detector", "split", "video_id", "video_name", "camera_group", "G_valid", "Fmax", "tstar_k", "t_g_k",
                "F1_at_tg", "cost"], vrows)
    write_rows(os.path.join(a2_dir, "tables", "A2_SUMMARY.csv"),
               ["detector", "t_g_k", "n_videos_eligible", "n_defined", "n_NA", "cost_median", "n_cost_gt_0.10"], arows)
    d1_spec = reseal(d1_dir, {"run_id": "D1RUN", "seal": "", "files": {
        "perunit": ("tables/D1_PERUNIT.csv", ""), "summary": ("tables/D1_SUMMARY.csv", ""),
        "reading": ("tables/D1_READING.csv", "")}})
    a2_spec = reseal(a2_dir, {"run_id": "A2RUN", "seal": "", "files": {
        "pervideo": ("tables/A2_PERVIDEO.csv", ""), "summary": ("tables/A2_SUMMARY.csv", "")}})
    return d1_spec, a2_spec


def perturb(path, key, col, delta):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    h = rows[0]
    ci = h.index(col)
    for r in rows[1:]:
        k = (r[0], r[1]) if isinstance(key, tuple) else r[0]
        if k == key:
            if isinstance(delta, str):
                r[ci] = delta
            elif "." in r[ci]:
                r[ci] = d6(M.parse_micro(r[ci]) + delta)
            else:
                r[ci] = str(int(r[ci]) + delta)
    write_rows(path, h, rows[1:])


# ------------------------------------------------------------------------------------------------ package addition
@test
def T12_inputs_without_manifest():
    """package input check: without RUN_MANIFEST.sha256 / RUN_SEAL.txt the file SHA-256 values are still enforced."""
    tmp = tempfile.mkdtemp(prefix="seaclips_ci_test_")
    try:
        d1_spec, a2_spec = make_runs(tmp, np.random.default_rng(9))
        d1_dir, a2_dir = os.path.join(tmp, "D1RUN"), os.path.join(tmp, "A2RUN")
        with_man = M.load_and_check(d1_dir, a2_dir, d1_spec, a2_spec, False)
        for run in (d1_dir, a2_dir):
            os.remove(os.path.join(run, "RUN_MANIFEST.sha256"))
            os.remove(os.path.join(run, "RUN_SEAL.txt"))
        out = M.load_and_check(d1_dir, a2_dir, d1_spec, a2_spec, False)
        assert out["d1"]["seal"] is None and out["a2"]["seal"] is None
        assert out["repro"] == with_man["repro"]
        assert M.build_tables(out["groups"], out["gap"]) == M.build_tables(with_man["groups"], with_man["gap"])
        with open(os.path.join(d1_dir, "tables", "D1_SUMMARY.csv"), "a", encoding="utf-8") as f:
            f.write("\n")
        assert raises_stop(M.load_and_check, d1_dir, a2_dir, d1_spec, a2_spec, False, contains="D1_SUMMARY")
        os.remove(os.path.join(a2_dir, "tables", "A2_SUMMARY.csv"))
        assert raises_stop(M.verify_run, a2_dir, a2_spec, contains="not found")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ unittest wrapper
import unittest  # noqa: E402


class SeaclipsCiSyntheticTests(unittest.TestCase):
    """one unittest test per T function above (unittest discover)."""


for _fn in TESTS:
    setattr(SeaclipsCiSyntheticTests, "test_" + _fn.__name__, (lambda f: lambda self: f())(_fn))


# ------------------------------------------------------------------------------------------------ runner
def main():
    fails = 0
    for fn in TESTS:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            fails += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e}")
    n = len(TESTS)
    print(f"{n - fails}/{n} PASS" if fails == 0 else f"{fails}/{n} FAIL")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
