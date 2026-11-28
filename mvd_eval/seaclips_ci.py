#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SeaClips confidence intervals, POST HOC (level 1) -- package copy of the locked program seaclips_ci.py (see
PORTING.md). The statistics (input parsing, medians, readings, resampling, percentiles, printing) are the locked code.

Video-level percentile bootstrap intervals (B = 10,000) for the SeaClips cross-period summaries (D1_PERUNIT,
set C, 4 split schemes x 3 detectors) and the in-sample gap (A2_COSTDIST_PERVIDEO, cost defined, 3 detectors);
plus stratified resampling within camera groups and leave-one-camera-group-out. Descriptive; it does not change the
pre-specified cross-period reading or any earlier result.

Inputs: the five locked tables named in D1_RUN / A2_RUN below, identified by SHA-256. Their location comes from
configs/local_paths.json (keys seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir; default <project11_root>/04_RUNS/<RUN_ID>);
each directory holds tables/<file name>. If the directory also holds RUN_MANIFEST.sha256 and RUN_SEAL.txt, the seal
and the manifest entries are verified as well; otherwise only the file SHA-256 values are verified.

Usage (repository root):
  python -B -m mvd_eval.seaclips_ci --check-only
  python -B -m mvd_eval.seaclips_ci --out-dir <empty directory> [--run-id <label used in output file names>]
Exit codes: 0 = done, all checks PASS; 2 = STOP / HOLD (one 'STOP: ...' line on stderr; nothing written);
3 = outputs written but a file was opened for writing outside --out-dir (the exact path /dev/null excepted).
"""
import sys
sys.dont_write_bytecode = True

import os  # noqa: E402

OPENED, WRITTEN = [], []


def _audit(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if p not in OPENED:
            OPENED.append(p)
        mode, flags = args[1], args[2]
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND)):
            if p not in WRITTEN:
                WRITTEN.append(p)


sys.addaudithook(_audit)

import argparse  # noqa: E402
import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import platform  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from decimal import Decimal, ROUND_HALF_EVEN, localcontext  # noqa: E402

import numpy as np  # noqa: E402

PROGRAM_VERSION = "seaclips_ci v1 (PAPER11 SeaClips CI, level 1; SEACLIPS_CI_SPEC_v1)"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TESTS = ("tests/test_seaclips_ci.py",)
LOCKED_PROGRAM = ("02_CODE/python/seaclips_ci.py", "b6aa8825700052d3784674a0887c78852efd9c1bf9debf7e88c55027a00cacfe")

D1_RUN = {"run_id": "RUN_20261022_092130037",
          "seal": "2e0c26f10d0b6ea12012066c8aa75e571445d74e19f0a02c9c89a2197c88e13c",
          "files": {"perunit": ("tables/D1_PERUNIT_RUN_20261022_092130037.csv",
                                "a629b903ae0a66eda04eb43df6b1416986be508569d549e9aa0ee90a74b0393a"),
                    "summary": ("tables/D1_SUMMARY_RUN_20261022_092130037.csv",
                                "cc8d55194bc36f72d811900ca77955edb366bd0c59e42ebbcb21720472c7d30a"),
                    "reading": ("tables/D1_READING_RUN_20261022_092130037.csv",
                                "bb2e74eec74cfaf11c5681ec97bcab264c6ba5e83ec41095a83a3bcc6fe603b2")}}
A2_RUN = {"run_id": "RUN_20261021_125552671",
          "seal": "a15e2398144c9e2eebc77d529046824640b67f2069d51be304b2385550c97b56",
          "files": {"pervideo": ("tables/A2_COSTDIST_PERVIDEO_RUN_20261021_125552671.csv",
                                 "2e58560a5626a75104f996f9b9d0e4ca08912907cc65323d901ec06dcc6295cd"),
                    "summary": ("tables/A2_COSTDIST_SUMMARY_RUN_20261021_125552671.csv",
                                "602ab92f9c0bd6e8526961069b05ac2bf1a994794d7a96bb1711a51076dad8d8")}}
CARD_PREFIX = {"D1_seal": "2e0c26f1", "D1_perunit": "a629b903", "A2_seal": "a15e2398", "A2_pervideo": "2e58560a"}

SCHEMES = ["H2", "I4", "I4_on_H2E", "H2buf15"]
DETECTORS = ["yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"]
D1_FIELDS = ["Delta_v", "delta_v", "Delta_AB", "Delta_BA"]
B_BOOT = 10_000
SEED_MAIN, SEED_STRAT, SEED_GAP = 20261127, 20261128, 20261129
Q = (0.025, 0.975)
NC_MIN = 20
R1_M2 = 20_000          # med >= 0.01  <=>  m2 = 2 * median(micro) >= 20000
GAP_CUT = 100_000       # cost > 0.10  <=>  cost(micro) > 100000
REPRO_TOL_M2 = 2        # |median - locked| <= 1e-6  <=>  |m2 - 2 * locked(micro)| <= 2
NA = "NA"
DEVNULL = "/dev/null"
BANNED = ["mvd_eval/crossfit.py", "mvd_eval/costdist.py"]
STATS = ["med_Dv", "med_dv", "med_AB", "med_BA", "p_pos", "p_neg"]
READINGS = ["R1", "R2", "R3"]

DISCLOSURE = [  # disclosures from the study's task card section 10 (English translation)
    "This analysis was planned after the primary results were known and is post hoc; PREREG D1 v1.0 specifies no intervals, and this analysis does not modify it.",
    "Per-video differences use the locked values: the video-specific and pooled thresholds are both treated as fixed, so the intervals do not reflect variability from re-selecting thresholds.",
    "Resampling treats videos as independent units. Videos share camera and scene dependence; with only three camera groups, groups cannot serve as the resampling unit, so only stratified resampling and leave-one-group-out are reported.",
    "The number of complete-case videos is limited, so wide intervals are expected.",
    "Intervals use the percentile method; the six exploratory windows (manuscript Section 3.7) use BCa and block resampling, so the resampling units and methods differ.",
    "The manuscript reports these intervals as post hoc and descriptive (Section 3.7 and Table 1).",
]

D6_RE = re.compile(r"^(-?)(\d+)\.(\d{6})$")


class Stop(Exception):
    pass


# ---------------------------------------------------------------------------------------------- basic helpers
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def parse_micro(s):
    """6-decimal string -> integer micro-units, by string parsing only (spec 4). Anything else -> Stop."""
    m = D6_RE.match(s)
    if not m:
        raise Stop(f"value {s!r} is not a 6-decimal string")
    v = int(m.group(2)) * 1_000_000 + int(m.group(3))
    return -v if m.group(1) == "-" else v


def fmt_micro(x):
    """float64 value in micro-units -> 6-decimal string; exact decimal, half-to-even (ruling A3 / B3)."""
    with localcontext() as c:
        c.prec = 200
        q = Decimal(float(x)).scaleb(-6).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
    if q == 0:
        q = Decimal("0.000000")
    return format(q, "f")


def fmt_ratio(x, n):
    """float64 count (or percentile of counts) divided by n -> 6-decimal string; exact, half-to-even (B3)."""
    with localcontext() as c:
        c.prec = 200
        q = (Decimal(float(x)) / Decimal(int(n))).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
    if q == 0:
        q = Decimal("0.000000")
    return format(q, "f")


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        rows = [dict(zip(header, row)) for row in r if row]
    return header, rows


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------------------------------------- input checks
def read_seal(run_dir):
    with open(os.path.join(run_dir, "RUN_SEAL.txt"), "r", encoding="utf-8-sig") as f:
        for line in f:
            if line.strip().startswith("ManifestSHA256="):
                return line.strip().split("=", 1)[1].strip().lower()
    raise Stop(f"no ManifestSHA256 line in {run_dir}/RUN_SEAL.txt")


def read_manifest(run_dir):
    out = {}
    with open(os.path.join(run_dir, "RUN_MANIFEST.sha256"), "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                out[parts[1].strip().lstrip("*").replace("\\", "/")] = parts[0].lower()
    return out


def verify_run(run_dir, spec):
    """If RUN_MANIFEST.sha256 is present: seal == sha256(RUN_MANIFEST) == RUN_SEAL.txt and each used file == manifest
    entry. Always: each used file == expected SHA-256. Returns records (seal None without a manifest)."""
    if not os.path.isdir(run_dir):
        raise Stop(f"run directory not found: {run_dir}")
    has_manifest = os.path.exists(os.path.join(run_dir, "RUN_MANIFEST.sha256"))
    man_sha, man = None, None
    if has_manifest:
        man_sha = sha256_file(os.path.join(run_dir, "RUN_MANIFEST.sha256"))
        seal_txt = read_seal(run_dir)
        if not (man_sha == seal_txt == spec["seal"]):
            raise Stop(f"{spec['run_id']}: seal mismatch (manifest {man_sha}, RUN_SEAL {seal_txt}, expected {spec['seal']})")
        man = read_manifest(run_dir)
    recs = {}
    for key, (rel, exp) in spec["files"].items():
        if has_manifest and man.get(rel) != exp:
            raise Stop(f"{spec['run_id']}: manifest entry for {rel} = {man.get(rel)} != expected {exp}")
        p = os.path.join(run_dir, rel)
        if not os.path.exists(p):
            raise Stop(f"{spec['run_id']}: input file not found: {p}")
        act = sha256_file(p)
        if act != exp:
            raise Stop(f"{spec['run_id']}: {rel} sha256 {act} != {exp}")
        recs[key] = (p, act)
    return {"seal": man_sha, "files": recs}


def check_card_prefixes(d1, a2):
    got = {"D1_seal": d1["seal"], "D1_perunit": d1["files"]["perunit"][1],
           "A2_seal": a2["seal"], "A2_pervideo": a2["files"]["pervideo"][1]}
    for k, pre in CARD_PREFIX.items():
        if not got[k].startswith(pre):
            raise Stop(f"card section 3 prefix {k}: {got[k][:8]} != {pre}")


# ---------------------------------------------------------------------------------------------- data loading
def load_d1(rows):
    """set == C rows per (scheme, detector), sorted by unit (string). Values as int64 micro-units."""
    groups = {}
    for r in rows:
        if r["scheme"] not in SCHEMES or r["detector"] not in DETECTORS:
            raise Stop(f"unexpected scheme / detector {r['scheme']!r} / {r['detector']!r}")
        if r["set"] != "C":
            continue
        groups.setdefault((r["scheme"], r["detector"]), []).append(r)
    out = {}
    for s in SCHEMES:
        for d in DETECTORS:
            g = sorted(groups.get((s, d), []), key=lambda r: r["unit"])
            units = [r["unit"] for r in g]
            if len(g) == 0:
                raise Stop(f"no set C rows for {s} / {d}")
            if len(set(units)) != len(units):
                raise Stop(f"duplicate unit in {s} / {d}")
            rec = {"n": len(g), "cam": np.array([r["camera_group"] for r in g])}
            for fld in D1_FIELDS:
                rec[fld] = np.array([parse_micro(r[fld]) for r in g], dtype=np.int64)
            out[(s, d)] = rec
    return out


def load_gap(rows):
    """cost-defined rows per detector, sorted by (video_name, split) strings (spec 6.4 + PI ruling A5: video_name
    repeats across splits). cost as int64 micro-units."""
    out = {}
    for d in DETECTORS:
        g = sorted([r for r in rows if r["detector"] == d and r["cost"] != NA],
                   key=lambda r: (r["video_name"], r["split"]))
        keys = [(r["video_name"], r["split"]) for r in g]
        if len(g) == 0:
            raise Stop(f"no defined cost for {d}")
        if len(set(keys)) != len(keys):
            raise Stop(f"duplicate (video_name, split) for {d}")
        out[d] = {"n": len(g), "cost": np.array([parse_micro(r["cost"]) for r in g], dtype=np.int64)}
    if any(r["detector"] not in DETECTORS for r in rows):
        raise Stop("unexpected detector in PERVIDEO")
    return out


# ---------------------------------------------------------------------------------------------- statistics
def m2_rows(x):
    """x: (R, n) int64. Returns twice the row medians (int64): s[(n-1)//2] + s[n//2] of each sorted row."""
    s = np.sort(x, axis=1)
    n = s.shape[1]
    return s[:, (n - 1) // 2] + s[:, n // 2]


def d1_stats(g, idx):
    """idx: (R, n) indices into the group's unit-sorted rows. Returns per-row arrays (spec 5)."""
    dv = g["Delta_v"][idx]
    return {"m2_Dv": m2_rows(dv), "m2_dv": m2_rows(g["delta_v"][idx]),
            "m2_AB": m2_rows(g["Delta_AB"][idx]), "m2_BA": m2_rows(g["Delta_BA"][idx]),
            "npos": (dv > 0).sum(axis=1), "nneg": (dv < 0).sum(axis=1), "n": idx.shape[1]}


def classify(st):
    """R1 / R2 / R3 per row, integer comparisons (spec 5; ruling B2). No n < 20 rule here."""
    n = st["n"]
    r1 = (st["m2_Dv"] >= R1_M2) & (3 * st["npos"] >= 2 * n) & (st["m2_AB"] > 0) & (st["m2_BA"] > 0)
    r2 = (st["m2_Dv"] <= 0) & (3 * st["npos"] <= n) & (st["m2_AB"] <= 0) & (st["m2_BA"] <= 0)
    return np.where(r1, "R1", np.where(r2, "R2", "R3"))


def reading_original(st):
    """original-sample reading: n < 20 -> NC (card rule), else R1 / R2 / R3."""
    return "NC" if st["n"] < NC_MIN else str(classify(st)[0])


def identity_idx(n):
    return np.arange(n, dtype=np.int64)[None, :]


def boot_main(groups):
    """spec 6.1: one generator, groups in SCHEMES x DETECTORS order, one integers call per group."""
    rng = np.random.default_rng(SEED_MAIN)
    out = {}
    for s in SCHEMES:
        for d in DETECTORS:
            n = groups[(s, d)]["n"]
            out[(s, d)] = rng.integers(0, n, size=(B_BOOT, n))
    return out


def camera_groups(g):
    return sorted(set(g["cam"].tolist()))


def boot_strat(groups):
    """spec 6.2: one generator; per group, camera groups in string order, rows in unit order, one call each."""
    rng = np.random.default_rng(SEED_STRAT)
    out = {}
    for s in SCHEMES:
        for d in DETECTORS:
            g = groups[(s, d)]
            parts = []
            for cg in camera_groups(g):
                pos = np.flatnonzero(g["cam"] == cg)
                parts.append(pos[rng.integers(0, len(pos), size=(B_BOOT, len(pos)))])
            idx = np.concatenate(parts, axis=1)
            for cg in camera_groups(g):  # self-check: every resample keeps n_g
                if not np.all((g["cam"][idx] == cg).sum(axis=1) == int((g["cam"] == cg).sum())):
                    raise Stop(f"stratified resample changed n_g for {s} / {d} / {cg}")
            out[(s, d)] = idx
    return out


def boot_gap(gap):
    """spec 6.4: one generator, detectors in DETECTORS order, one integers call each."""
    rng = np.random.default_rng(SEED_GAP)
    return {d: rng.integers(0, gap[d]["n"], size=(B_BOOT, gap[d]["n"])) for d in DETECTORS}


def gap_stats(g, idx):
    c = g["cost"][idx]
    return {"m2": m2_rows(c), "ngt": (c > GAP_CUT).sum(axis=1), "n": idx.shape[1]}


def pct(x):
    return np.quantile(np.asarray(x, dtype=np.float64), Q, method="linear")


def med_cells(m2_orig, m2_boot):
    lo, hi = pct(m2_boot.astype(np.float64) / 2.0)
    return [fmt_micro(float(m2_orig) / 2.0), fmt_micro(lo), fmt_micro(hi)]


def ratio_cells(c_orig, c_boot, n):
    lo, hi = pct(c_boot.astype(np.float64))
    return [fmt_ratio(float(c_orig), n), fmt_ratio(lo, n), fmt_ratio(hi, n)]


def d1_cells(orig, boot):
    n = orig["n"]
    cells = []
    for k in ["m2_Dv", "m2_dv", "m2_AB", "m2_BA"]:
        cells += med_cells(orig[k][0], boot[k])
    cells += ratio_cells(orig["npos"][0], boot["npos"], n)
    cells += ratio_cells(orig["nneg"][0], boot["nneg"], n)
    return cells


def freq_cells(boot):
    lab = classify(boot)
    return [fmt_ratio(float((lab == r).sum()), B_BOOT) for r in READINGS]


def na_cells(k):
    return [NA] * k


STAT_COLS = [c for s in STATS for c in (s, s + "_lo", s + "_hi")]
FREQ_COLS = ["freq_R1", "freq_R2", "freq_R3"]
CAM_ORDER = ["Axis", "FLIR", "e-CAM"]  # string order (ruling B4); actual groups are checked against this
SUMMARY_HEADER = ["scheme", "detector", "n"] + STAT_COLS + ["reading"] + FREQ_COLS
STRAT_HEADER = (["analysis", "scheme", "detector", "dropped_group", "n"] + ["n_" + c for c in CAM_ORDER]
                + STAT_COLS + ["reading", "n_lt20"] + FREQ_COLS)
GAP_HEADER = ["detector", "n", "cost_median", "cost_median_lo", "cost_median_hi",
              "p_cost_gt010", "p_cost_gt010_lo", "p_cost_gt010_hi"]


def build_tables(groups, gap):
    """All three output tables (lists of rows). Pure function of the loaded data and the fixed seeds."""
    orig = {k: d1_stats(g, identity_idx(g["n"])) for k, g in groups.items()}
    idx_main, idx_strat, idx_gap = boot_main(groups), boot_strat(groups), boot_gap(gap)
    summary, strat, gaprows = [], [], []
    for s in SCHEMES:
        for d in DETECTORS:
            g, o = groups[(s, d)], orig[(s, d)]
            bm = d1_stats(g, idx_main[(s, d)])
            summary.append([s, d, str(g["n"])] + d1_cells(o, bm) + [reading_original(o)] + freq_cells(bm))
    for s in SCHEMES:
        for d in DETECTORS:
            g, o = groups[(s, d)], orig[(s, d)]
            ncam = [str(int((g["cam"] == c).sum())) for c in CAM_ORDER]
            bs = d1_stats(g, idx_strat[(s, d)])
            strat.append(["STRAT", s, d, NA, str(g["n"])] + ncam + d1_cells(o, bs) + [reading_original(o), NA]
                         + freq_cells(bs))
    for s in SCHEMES:
        for d in DETECTORS:
            g = groups[(s, d)]
            for cg in camera_groups(g):
                keep = np.flatnonzero(g["cam"] != cg)
                n = len(keep)
                ncam = [str(int((g["cam"][keep] == c).sum())) for c in CAM_ORDER]
                if n == 0:
                    strat.append(["LOGO", s, d, cg, "0"] + ncam + na_cells(len(STAT_COLS)) + [NA, "Y"]
                                 + na_cells(3))
                    continue
                st = d1_stats(g, keep[None, :])
                cells = []
                for k in ["m2_Dv", "m2_dv", "m2_AB", "m2_BA"]:
                    cells += [fmt_micro(float(st[k][0]) / 2.0), NA, NA]
                cells += [fmt_ratio(float(st["npos"][0]), n), NA, NA, fmt_ratio(float(st["nneg"][0]), n), NA, NA]
                strat.append(["LOGO", s, d, cg, str(n)] + ncam + cells
                             + [str(classify(st)[0]), "Y" if n < NC_MIN else "N"] + na_cells(3))
    for d in DETECTORS:
        g = gap[d]
        o = gap_stats(g, identity_idx(g["n"]))
        b = gap_stats(g, idx_gap[d])
        gaprows.append([d, str(g["n"])] + med_cells(o["m2"][0], b["m2"]) + ratio_cells(o["ngt"][0], b["ngt"], g["n"]))
    return summary, strat, gaprows


# ---------------------------------------------------------------------------------------------- spec 7 reproduction
def reproduce(groups, gap, d1_summary_rows, d1_reading_rows, a2_summary_rows):
    """Returns a list of check lines; raises Stop('HOLD ...') on the first mismatch."""
    lines = []
    srows = {(r["scheme"], r["detector"]): r for r in d1_summary_rows}
    if len(srows) != len(d1_summary_rows) or set(srows) != {(s, d) for s in SCHEMES for d in DETECTORS}:
        raise Stop("HOLD: D1_SUMMARY does not have exactly one row per scheme x detector")
    n_cmp = 0
    for s in SCHEMES:
        for d in DETECTORS:
            g, r = groups[(s, d)], srows[(s, d)]
            o = d1_stats(g, identity_idx(g["n"]))
            npos, nneg = int(o["npos"][0]), int(o["nneg"][0])
            got = {"n_C": g["n"], "n_Delta_gt0": npos, "n_Delta_eq0": g["n"] - npos - nneg, "n_Delta_lt0": nneg}
            for col, v in got.items():
                if int(r[col]) != v:
                    raise Stop(f"HOLD: {s} / {d} {col}: computed {v} != D1_SUMMARY {r[col]}")
                n_cmp += 1
            for k, col in [("m2_Dv", "Delta_q50"), ("m2_dv", "delta_q50"), ("m2_AB", "med_Delta_AB"),
                           ("m2_BA", "med_Delta_BA")]:
                diff = abs(int(o[k][0]) - 2 * parse_micro(r[col]))
                if diff > REPRO_TOL_M2:
                    raise Stop(f"HOLD: {s} / {d} {col}: |computed - locked| = {diff / 2} micro > 1")
                n_cmp += 1
    lines.append(f"spec 7 D1_SUMMARY: 12 groups x (n, positive / zero / negative counts exact; med_Dv, med_dv, "
                 f"med_AB, med_BA within 1e-6) = {n_cmp} comparisons PASS")
    rrows = {r["detector"]: r["reading"] for r in d1_reading_rows if r["detector"] in DETECTORS}
    if set(rrows) != set(DETECTORS):
        raise Stop("HOLD: D1_READING lacks a detector row")
    for d in DETECTORS:
        g = groups[("H2", d)]
        got = reading_original(d1_stats(g, identity_idx(g["n"])))
        if got != rrows[d]:
            raise Stop(f"HOLD: H2 / {d} reading computed {got} != D1_READING {rrows[d]}")
    lines.append("spec 7 D1_READING: H2 reading of the 3 detectors identical = 3 comparisons PASS")
    arows = {}
    for r in a2_summary_rows:
        if r["detector"] in arows:
            raise Stop("HOLD: A2_COSTDIST_SUMMARY has two rows for one detector")
        arows[r["detector"]] = r
    if set(arows) != set(DETECTORS):
        raise Stop("HOLD: A2_COSTDIST_SUMMARY detectors differ")
    for d in DETECTORS:
        g, r = gap[d], arows[d]
        o = gap_stats(g, identity_idx(g["n"]))
        if int(r["n_defined"]) != g["n"]:
            raise Stop(f"HOLD: {d} n_defined {r['n_defined']} != defined cost rows {g['n']}")
        diff = abs(int(o["m2"][0]) - 2 * parse_micro(r["cost_median"]))
        if diff > REPRO_TOL_M2:
            raise Stop(f"HOLD: {d} cost_median: |computed - locked| = {diff / 2} micro > 1")
        if int(r["n_cost_gt_0.10"]) != int(o["ngt"][0]):
            raise Stop(f"HOLD: {d} n_cost_gt_0.10 computed {int(o['ngt'][0])} != {r['n_cost_gt_0.10']}")
    lines.append("spec 7 A2_COSTDIST_SUMMARY: 3 detectors x (cost median within 1e-6; n_cost_gt_0.10 exact) PASS; "
                 "extra B7: n_defined == defined-cost rows PASS")
    return lines


def load_and_check(d1_dir, a2_dir, d1_spec=D1_RUN, a2_spec=A2_RUN, card_prefixes=True):
    """Input checks (spec 3, B1, B7), loading and the spec 7 reproduction. Returns everything main needs."""
    d1 = verify_run(d1_dir, d1_spec)
    a2 = verify_run(a2_dir, a2_spec)
    if card_prefixes:
        check_card_prefixes(d1, a2)
    _, perunit = read_csv(d1["files"]["perunit"][0])
    _, d1sum = read_csv(d1["files"]["summary"][0])
    _, d1read = read_csv(d1["files"]["reading"][0])
    _, pervideo = read_csv(a2["files"]["pervideo"][0])
    _, a2sum = read_csv(a2["files"]["summary"][0])
    groups = load_d1(perunit)
    gap = load_gap(pervideo)
    for g in groups.values():
        if not set(camera_groups(g)) <= set(CAM_ORDER):
            raise Stop(f"unexpected camera_group values {camera_groups(g)}")
    lines = reproduce(groups, gap, d1sum, d1read, a2sum)
    return {"d1": d1, "a2": a2, "groups": groups, "gap": gap, "repro": lines}


# ---------------------------------------------------------------------------------------------- main
def rel(p):
    try:
        return os.path.relpath(p, REPO).replace("\\", "/")
    except ValueError:
        return p


def input_dirs():
    """the two input run directories: configs/local_paths.json keys seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir,
    else <project11_root>/04_RUNS/<RUN_ID>."""
    sys.path.insert(0, REPO)
    from mvd_eval.paths import load_roots, under
    roots = load_roots()
    d1 = roots.get("seaclips_ci_d1_run_dir") or under(roots, "project11_root", "04_RUNS/" + D1_RUN["run_id"])
    a2 = roots.get("seaclips_ci_a2_run_dir") or under(roots, "project11_root", "04_RUNS/" + A2_RUN["run_id"])
    if not d1 or not a2:
        raise Stop("input directories not configured (seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir or project11_root)")
    return os.path.abspath(d1), os.path.abspath(a2)


def run_tests():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-B", os.path.join(REPO, TESTS[0])], cwd=REPO, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    last = [ln for ln in p.stdout.splitlines() if ln.strip()]
    summary = last[-1] if last else "(no output)"
    if p.returncode != 0:
        sys.stderr.write(p.stdout)
        raise Stop(f"unit tests failed: {summary}")
    return summary


def audit_reads(allowed_reads, input_roots):
    """banned package modules not opened; reads inside the two input directories limited to allowed_reads."""
    pkg = [p for p in OPENED if p.startswith(REPO + os.sep)]
    banned = [p for p in pkg if rel(p) in BANNED]
    stray = [p for p in OPENED if any(p.startswith(r + os.sep) for r in input_roots) and p not in allowed_reads
             and p not in WRITTEN]
    ok = not banned and not stray
    lines = ["opened files in the package (read unless listed as written):"] + ["  " + rel(p) for p in pkg]
    lines.append(f"mvd_eval/crossfit.py / mvd_eval/costdist.py opened: {'NO' if not banned else banned}")
    lines.append(f"other files in the input directories opened: {'NO' if not stray else stray}")
    return ok, lines


def write_check(allowed_dir):
    bad = [p for p in WRITTEN if not (p == DEVNULL or os.path.dirname(p) == allowed_dir)]
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check-only", action="store_true", help="input checks + reproduction checks + unit tests; write nothing")
    ap.add_argument("--out-dir", help="existing directory for the outputs (required unless --check-only)")
    ap.add_argument("--run-id", default="PKG", help="label used in the output file names (default PKG)")
    a = ap.parse_args(argv)
    t_start = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    plat = platform.platform()  # may open /dev/null; called before any write check
    try:
        d1_dir, a2_dir = input_dirs()
        if not a.check_only:
            if not a.out_dir:
                raise Stop("--out-dir is required without --check-only")
            out_dir = os.path.abspath(a.out_dir)
            if not os.path.isdir(out_dir):
                raise Stop(f"--out-dir {out_dir} is not an existing directory")
            if out_dir in (d1_dir, a2_dir) or any(out_dir.startswith(x + os.sep) for x in (d1_dir, a2_dir)):
                raise Stop("--out-dir is inside an input directory")
        manifests = all(os.path.exists(os.path.join(x, "RUN_MANIFEST.sha256")) for x in (d1_dir, a2_dir))
        data = load_and_check(d1_dir, a2_dir, card_prefixes=manifests)
        tests = run_tests()
    except Stop as e:
        sys.stderr.write(f"STOP: {e}\n")
        return 2
    if manifests:
        print("input checks = PASS: seals 2e0c26f1... / a15e2398... == sha256(RUN_MANIFEST) == RUN_SEAL.txt; "
              "PERUNIT a629b903..., PERVIDEO 2e58560a... and the 3 reference files == manifest entries == expected SHA-256")
    else:
        print("input checks = PASS: PERUNIT a629b903..., PERVIDEO 2e58560a... and the 3 reference files == expected "
              "SHA-256 (no run manifest present; seals not checked)")
    for ln in data["repro"]:
        print(ln)
    print(f"unit tests: {tests}")
    if a.check_only:
        bad = write_check(None)
        if bad:
            sys.stderr.write(f"STOP: --check-only opened files for writing: {bad}\n")
            return 3
        print("CHECK-ONLY = PASS (nothing written)")
        return 0

    tables_dir = out_dir
    ts = t_start.strftime("%Y%m%dT%H%M%S")
    names = {k: os.path.join(tables_dir, f"SEACLIPS_CI_{k}_{a.run_id}_{ts}.csv") for k in ["SUMMARY", "STRAT", "GAP"]}
    cfg_path = os.path.join(tables_dir, f"SEACLIPS_CI_CONFIG_{a.run_id}_{ts}.txt")
    sums_path = os.path.join(tables_dir, f"SHA256SUMS_SEACLIPS_CI_{a.run_id}_{ts}.txt")
    for p in list(names.values()) + [cfg_path, sums_path]:
        if os.path.exists(p):
            sys.stderr.write(f"STOP: output exists: {p}\n")
            return 2
    groups, gap = data["groups"], data["gap"]
    summary, strat, gaprows = build_tables(groups, gap)
    # determinism self-check: a second build gives identical tables
    if build_tables(groups, gap) != (summary, strat, gaprows):
        sys.stderr.write("STOP: second build differs (non-deterministic)\n")
        return 2
    # inputs unchanged after computation
    try:
        verify_run(d1_dir, D1_RUN)
        verify_run(a2_dir, A2_RUN)
    except Stop as e:
        sys.stderr.write(f"STOP: inputs changed during the run: {e}\n")
        return 2
    write_csv(names["SUMMARY"], SUMMARY_HEADER, summary)
    write_csv(names["STRAT"], STRAT_HEADER, strat)
    write_csv(names["GAP"], GAP_HEADER, gaprows)
    allowed_reads = {data["d1"]["files"][k][0] for k in data["d1"]["files"]} | \
                    {data["a2"]["files"][k][0] for k in data["a2"]["files"]} | \
                    {os.path.join(x, f) for x in (d1_dir, a2_dir) for f in ("RUN_SEAL.txt", "RUN_MANIFEST.sha256")}
    reads_ok, audit_lines = audit_reads(allowed_reads, (d1_dir, a2_dir))
    bad_before_cfg = write_check(tables_dir)
    t_end = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))

    L = []
    L.append(f"SeaClips CI, POST HOC ({PROGRAM_VERSION}; package mvd_eval; output label {a.run_id}); descriptive; the "
             f"pre-specified cross-period reading is not modified; R1-R3 / H-FP / H-FN / H-T readings unchanged")
    L.append(f"started {t_start.isoformat(timespec='seconds')}; finished {t_end.isoformat(timespec='seconds')} (+08:00)")
    L.append(f"command = python -B -m mvd_eval.seaclips_ci {' '.join(sys.argv[1:])} (repository root)")
    L.append(f"program = {rel(os.path.abspath(__file__))} sha256={sha256_file(os.path.abspath(__file__))}; package copy of "
             f"the locked {LOCKED_PROGRAM[0]} sha256={LOCKED_PROGRAM[1]} (edits listed in PORTING.md; statistics unchanged)")
    L.append(f"python = {sys.version.split()[0]}; numpy {np.__version__}; platform {plat}")
    L.append("--- inputs (analysis inputs and reproduction references)")
    for spec_, rec in [(D1_RUN, data["d1"]), (A2_RUN, data["a2"])]:
        if rec["seal"]:
            L.append(f"{spec_['run_id']} (LOCKED) seal {rec['seal']} == sha256(RUN_MANIFEST) == RUN_SEAL.txt (verified "
                     f"before and after the computation)")
        else:
            L.append(f"{spec_['run_id']} (LOCKED): no run manifest in the input directory; file SHA-256 values verified "
                     f"before and after the computation")
        for k, (p, h) in rec["files"].items():
            role = "analysis input" if k in ("perunit", "pervideo") else "reproduction reference only"
            L.append(f"  {spec_['files'][k][0]} sha256={h} (verified; {role})")
    L.append("--- definitions")
    L.append("cross-period: D1_PERUNIT set == 'C', 4 schemes [H2, I4, I4_on_H2E, H2buf15] x 3 detectors [yolo11n, "
             "rtdetr-l, fasterrcnn_r50_fpn_v1] = 12 groups; rows sorted by unit (string)")
    L.append("in-sample gap: A2_COSTDIST_PERVIDEO cost != 'NA', 3 detectors; rows sorted by (video_name, split) "
             "strings (video_name repeats across train / val / test; (video_name, split) unique, checked)")
    L.append("values: 6-decimal strings parsed to integer micro-units (no float); m2 = s[(n-1)//2] + s[n//2] of the "
             "sorted sample (= 2 x median, integer); counts and rule comparisons in integers")
    L.append("reading: R1 = m2(Delta_v) >= 20000 and 3 #(Delta_v > 0) >= 2n and m2(Delta_AB) > 0 and m2(Delta_BA) > 0; "
             "R2 = m2(Delta_v) <= 0 and 3 #(Delta_v > 0) <= n and m2(Delta_AB) <= 0 and m2(Delta_BA) <= 0; else R3; "
             "original sample n < 20 -> NC; resamples always classified; LOGO always classified + n_lt20 flag")
    L.append(f"bootstrap: B = {B_BOOT}, resample unit = video, with replacement, size n; percentile interval "
             f"numpy.quantile(x, [0.025, 0.975], method='linear')")
    L.append(f"  main: numpy.random.default_rng({SEED_MAIN}); groups in scheme x detector order; one "
             f"rng.integers(0, n, size=(10000, n)) per group; all statistics of a group share it")
    L.append(f"  stratified: numpy.random.default_rng({SEED_STRAT}); same group order; within a group camera "
             f"groups in string order (Axis < FLIR < e-CAM; absent groups skipped), rows in unit order, one "
             f"rng.integers(0, n_g, size=(10000, n_g)) each; concatenated; n_g preserved in every resample (checked)")
    L.append("  leave-one-group-out: no resampling; each present camera group removed in turn")
    L.append(f"  gap: numpy.random.default_rng({SEED_GAP}); detector order as above; rows in (video_name, split) "
             f"order; one rng.integers(0, n, size=(10000, n)) per detector")
    L.append("percentile input: medians = float64 m2 / 2 (micro-units, exact); proportions = float64 counts. "
             "Printing: medians = exact Decimal(x) x 1e-6, proportions = exact Decimal(x) / n, frequencies = "
             "count / 10000; all rounded to 6 decimals ROUND_HALF_EVEN; -0 printed as 0.000000")
    L.append("reading frequencies = share of the 10,000 resamples classified R1 / R2 / R3 (main resampling in SUMMARY, "
             "stratified in STRAT); descriptive, they do not replace the original-sample reading")
    L.append("--- group sizes (n; camera groups Axis / FLIR / e-CAM)")
    for s in SCHEMES:
        for d in DETECTORS:
            g = groups[(s, d)]
            L.append(f"  {s} / {d}: n = {g['n']} (" + " / ".join(str(int((g['cam'] == c).sum())) for c in CAM_ORDER)
                     + ")")
    for d in DETECTORS:
        L.append(f"  gap / {d}: n = {gap[d]['n']}")
    L.append("--- reproduction of the locked summaries (before any resampling)")
    L.extend(data["repro"])
    L.append(f"--- unit tests: {TESTS[0]}: {tests}")
    L.append("determinism: a second full build in the same process gave identical tables: PASS")
    L.append("--- disclosures (English translation of the study's task card)")
    for x in DISCLOSURE:
        L.append("- " + x)
    L.append("--- audit (reads complete; written before this CONFIG: the 3 tables)")
    L.extend(audit_lines)
    L.append(f"read audit = {'PASS' if reads_ok else 'FAIL'}")
    L.append(f"write check before CONFIG (only --out-dir, exact /dev/null excepted): "
             f"{'PASS' if not bad_before_cfg else 'FAIL ' + str(bad_before_cfg)}; the final check (incl. CONFIG and "
             f"SHA256SUMS) is printed on the console")
    L.append("inputs: the 5 used files (and seals when present) re-hashed after the computation, unchanged; nothing "
             "written outside --out-dir")
    L.append("--- outputs (no per-video rows, no video names or ids; no figures)")
    for k in ["SUMMARY", "STRAT", "GAP"]:
        L.append(f"  {os.path.basename(names[k])}")
    L.append(f"  {os.path.basename(cfg_path)}")
    L.append(f"  {os.path.basename(sums_path)}")
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    with open(sums_path, "w", encoding="utf-8", newline="\n") as f:
        for p in list(names.values()) + [cfg_path]:
            f.write(f"{sha256_file(p)}  {os.path.basename(p)}\n")
    for p in list(names.values()) + [cfg_path, sums_path]:
        print(f"{sha256_file(p)}  {os.path.basename(p)}")
    bad = write_check(tables_dir)
    if not reads_ok:
        sys.stderr.write("STOP: read audit FAIL (see CONFIG)\n")
        return 2
    if bad:
        sys.stderr.write(f"WRITE CHECK FAIL: {bad}\n")
        return 3
    print("write check = PASS; DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
