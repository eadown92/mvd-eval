#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mvd_eval.costdist -- copied from #11 02_CODE/python/a2_costdist.py (sha256 bbb3949d234a52e5e8cc88e45826ff63b2832efd9acf6c03893533426a185851).
Package edits (paths, RUN-dir specifics, PRISM access, config wiring only; computation unchanged) are listed in
PORTING.md. Original docstring follows.

#11 S105: cost distribution of a single global threshold on SeaClips (A2 MAIN), derived from the LOCKED A2 analysis run
RUN_20261020_070541793 (seal cafe15c4...). CPU only: no detector, no re-matching, no new hypothesis or criterion.

Definitions (PREREG S95_PREREG_A2 v1.0 and the locked program a2_seaclips_analysis.py govern; this follows its DESC §8-5):
  scope    analysis = MAIN; the 53 FN-eligible videos (G_v >= 30, list in A2_CONFIG); 3 detectors; k = 5..95.
  t*_v     a2_seaclips_analysis.tstar on the video's per-k TP / FP / FN (Fmax; smallest k reaching it; None if Fmax == 0).
  t_g      the same tstar on the 74-video per-k sum (locked program line 587).
  cost_v   F1_v(t*_v) - F1_v(t_g) as fractions.Fraction (f1_frac), printed with the locked d6; NA if t*_v or t_g undefined.
  G_valid  COUNTS G_valid of analysis MAIN (asserted constant over the 91 k).
  summary  per detector, over defined costs only: quantiles by numpy.quantile(method="linear") on float64, 6 decimals;
           0.10 is a POST-HOC descriptive cut point; Spearman rho with average ranks for ties, no p-value; descriptive only.
Imported UNCHANGED (by path, after SHA check; main() is behind `if __name__ == "__main__"` and is not run):
a2_seaclips_analysis.py (bf02ba69...): tstar, f1_frac, d6.
Level-1 self-checks (exit 2 on any mismatch): t_g == A2_DESC 8-5 t_g_k; the 159 cost strings == A2_DESC 8-5
F1_tstar_minus_F1_tg; n_tstar_defined by camera_group == A2_DESC 8-4; G_valid constant over the 91 k.
SeaClips licence: the per-video table stays in the lab. No SeaClips media / annotation file and no PRISM file is opened
(audit hook, asserted). Usage: PYTHONDONTWRITEBYTECODE=1 python -B a2_costdist.py --out-dir <RUN>/tables --run-id <RUN_ID>
Exit 0 ok; 2 STOP.
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import collections  # noqa: E402
import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
from fractions import Fraction  # noqa: E402

OPENED = set()


def _audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        OPENED.add(os.fsdecode(args[0]))


sys.addaudithook(_audit)
import numpy as np  # noqa: E402

from mvd_eval import seaclips as _seaclips  # noqa: E402

PROGRAM_VERSION = "a2_costdist v1 (S105)"
TZ = dt.timezone(dt.timedelta(hours=8))
# package: RUN, SEAL, INPUTS, BANNED are set by configure(cfg, roots) (configs/costdist_s105.json)
RUN = SEAL = None
INPUTS = {}


def configure(cfg, roots):
    global RUN, SEAL, INPUTS, BANNED
    from mvd_eval.paths import under
    RUN = under(roots, "project11_root", "04_RUNS/" + cfg["upstream_run"]["run_id"])
    SEAL = cfg["upstream_run"]["seal"]
    INPUTS = {k: (os.path.join(RUN, *v["path"].split("/")), v["sha256"]) for k, v in cfg["tables"].items()}
    if roots.get("project11_root"):
        INPUTS["PREREG"] = (under(roots, "project11_root", cfg["prereg"]["path"]), cfg["prereg"]["sha256"])
    BANNED = tuple(x.lower() for x in roots.get("banned_media_roots", []))


MODELS = ["yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"]
GROUPS = ["e-CAM", "Axis", "FLIR"]
K = list(range(5, 96))
N_VIDEOS, N_ELIG = 74, 53
CUT = Fraction(1, 10)          # post-hoc descriptive cut point
QS = [("cost_min", 0.0), ("cost_q25", 0.25), ("cost_median", 0.5), ("cost_q75", 0.75), ("cost_q90", 0.9), ("cost_max", 1.0)]
BANNED = ()  # package: media / database roots from configs/local_paths.json (configure)


class Stop(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def load_locked(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def avg_ranks(vals):
    """ranks 1..n, ties -> average rank (exact comparison of the given values)."""
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    """Pearson correlation of average ranks (float64); None if n < 2 or a constant variable. No p-value."""
    if len(x) < 2:
        return None
    rx, ry = np.array(avg_ranks(x)), np.array(avg_ranks(y))
    if np.all(rx == rx[0]) or np.all(ry == ry[0]):
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def quantiles(vals):
    """numpy.quantile(..., method='linear') on float64 for QS; None for each if no value."""
    if not vals:
        return [None] * len(QS)
    a = np.array([float(v) for v in vals], dtype=np.float64)
    return [float(x) for x in np.quantile(a, [q for _, q in QS], method="linear")]


def f6(x):
    return "NA" if x is None else f"{x:.6f}"


def read_manifest(path):
    out = {}
    with open(path, encoding="utf-8-sig") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                h, p = ln.split("\t", 1)
                out[p.replace("\\", "/")] = h
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--run-id", required=True)
    a = ap.parse_args(argv)
    t0 = dt.datetime.now(TZ)
    me = os.path.abspath(__file__)
    checks = []
    try:
        if not a.run_id.startswith("RUN_") or not os.path.isdir(a.out_dir) or os.listdir(a.out_dir):
            raise Stop("--run-id RUN_... and an existing, empty --out-dir are required")
        # ---------------- inputs
        if sha256(RUN + "/RUN_MANIFEST.sha256") != SEAL:
            raise Stop("upstream seal mismatch")
        with open(RUN + "/RUN_SEAL.txt", encoding="utf-8-sig") as f:
            if f.read().strip() != f"ManifestSHA256={SEAL}":
                raise Stop("RUN_SEAL.txt != seal")
        man = read_manifest(RUN + "/RUN_MANIFEST.sha256")
        for k_, (p_, h_) in INPUTS.items():
            if sha256(p_) != h_:
                raise Stop(f"{k_} sha256 mismatch")
            rel = os.path.relpath(p_, RUN)
            if p_.startswith(RUN) and man.get(rel) != h_:
                raise Stop(f"{k_} not in the upstream RUN_MANIFEST with this sha256")
        checks.append(f"inputs = PASS: upstream seal {SEAL} == sha256(RUN_MANIFEST.sha256) == RUN_SEAL.txt; "
                      "A2_COUNTS / A2_DESC / A2_CONFIG sha256 == expected == upstream RUN_MANIFEST entry; program and PREREG sha256 == expected")
        A = _seaclips
        tstar, f1_frac, d6 = A.tstar, A.f1_frac, A.d6
        # ---------------- COUNTS (MAIN)
        cnt = {}
        meta = collections.OrderedDict()
        gv = collections.defaultdict(set)
        with open(INPUTS["A2_COUNTS"][0], newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            for r in rd:
                if r["analysis"] != "MAIN":
                    continue
                m, v, k = r["detector"], r["window_id"], int(r["k"])
                if m not in MODELS or k not in K:
                    raise Stop(f"unexpected detector / k {m} {k}")
                mt = (r["split"], r["video_id"], r["video_name"], r["camera_group"], r["fn_eligible"])
                if v in meta and meta[v] != mt:
                    raise Stop(f"{v}: metadata differs between rows")
                meta[v] = mt
                if (m, v, k) in cnt:
                    raise Stop(f"duplicate row {m} {v} {k}")
                cnt[(m, v, k)] = (int(r["TP"]), int(r["FP"]), int(r["FN"]), int(r["IGN"]))
                gv[(m, v)].add(int(r["G_valid"]))
        vids = list(meta)
        if len(vids) != N_VIDEOS or len(cnt) != len(MODELS) * N_VIDEOS * len(K):
            raise Stop(f"MAIN rows {len(cnt)} / videos {len(vids)} != 3 x 74 x 91")
        if any(len(gv[(m, v)]) != 1 for m in MODELS for v in vids):
            raise Stop("G_valid not constant over the 91 k")
        G = {v: next(iter(gv[(MODELS[0], v)])) for v in vids}
        g_same_det = all(next(iter(gv[(m, v)])) == G[v] for m in MODELS for v in vids)
        checks.append(f"G_valid constant over the 91 k = PASS: {len(MODELS) * N_VIDEOS}/{len(MODELS) * N_VIDEOS} (detector, video) pairs; "
                      f"identical across the 3 detectors: {'yes' if g_same_det else 'NO'}")
        if not g_same_det:
            raise Stop("G_valid differs between detectors")
        arr = {(m, v): np.array([cnt[(m, v, k)] for k in K], dtype=np.int64) for m in MODELS for v in vids}
        elig = [v for v in vids if meta[v][4] == "1"]
        if len(elig) != N_ELIG or any((meta[v][4] == "1") != (G[v] >= 30) for v in vids):
            raise Stop("fn_eligible != (G_valid >= 30) or count != 53")
        cfg_line = None
        with open(INPUTS["A2_CONFIG"][0], encoding="utf-8") as f:
            for ln in f:
                if ln.startswith("FN-eligible videos (MAIN, 53): "):
                    cfg_line = ln.split(": ", 1)[1].strip()
        cfg_set = {tuple(x.strip().split(":")) for x in (cfg_line or "").split(",") if x.strip()}
        if cfg_set != {(meta[v][0], meta[v][1]) for v in elig}:
            raise Stop("eligible videos != A2_CONFIG list")
        checks.append("scope = PASS: MAIN 3 x 74 x 91 rows, k = 5..95; 53 FN-eligible videos (fn_eligible == G_valid >= 30) == A2_CONFIG list")
        # ---------------- DESC references
        desc = collections.defaultdict(dict)
        with open(INPUTS["A2_DESC"][0], newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["section"] in ("8-4", "8-5"):
                    desc[(r["section"], r["detector"], r["item"])][r["key"]] = r["value"]
        # ---------------- derivation
        per, summ = [], []
        n_cost = 0
        for m in MODELS:
            merged = sum((arr[(m, v)] for v in vids), np.zeros((len(K), 4), dtype=np.int64))
            tg = tstar(merged, K)[0]
            if str("NA" if tg is None else tg) != desc[("8-5", m, "t_g_k")].get("ALL74"):
                raise Stop(f"{m}: t_g {tg} != A2_DESC 8-5")
            rows = []
            for v in elig:
                tv, fm = tstar(arr[(m, v)], K)
                f_tg = None if tg is None else f1_frac(*(int(x) for x in arr[(m, v)][K.index(tg)][:3]))
                cost = None if tv is None or tg is None else fm - f_tg
                if d6(cost) != desc[("8-5", m, "F1_tstar_minus_F1_tg")].get(v):
                    raise Stop(f"{m} {v}: cost {d6(cost)} != A2_DESC 8-5")
                n_cost += 1
                sp, vid, vname, cg, _ = meta[v]
                rows.append((v, tv, cost))
                per.append([m, sp, vid, vname, cg, G[v], d6(fm), "NA" if tv is None else tv, "NA" if tg is None else tg,
                            d6(f_tg), d6(cost)])
            for g in GROUPS:
                nd = sum(1 for v, tv, _ in rows if tv is not None and meta[v][3] == g)
                if str(nd) != desc[("8-4", m, "n_tstar_defined")].get(g):
                    raise Stop(f"{m} {g}: n_tstar_defined {nd} != A2_DESC 8-4")
            dc = [(v, c) for v, _, c in rows if c is not None]
            costs = [c for _, c in dc]
            q = quantiles(costs)
            gt = [G[v] for v, c in dc if c > CUT]
            le = [G[v] for v, c in dc if c <= CUT]
            rho = spearman(costs, [G[v] for v, _ in dc])
            summ.append([m, "NA" if tg is None else tg, len(rows), len(dc), len(rows) - len(dc)] + [f6(x) for x in q] +
                        [sum(1 for c in costs if c > CUT), sum(1 for c in costs if c == 0),
                         sum(1 for _, tv, _ in rows if tv == K[0]), sum(1 for _, tv, _ in rows if tv == K[-1]),
                         len(gt), f6(float(np.median(gt)) if gt else None), len(le), f6(float(np.median(le)) if le else None),
                         f6(rho)])
        if n_cost != len(MODELS) * N_ELIG:
            raise Stop("cost rows != 159")
        checks.append("t_g == A2_DESC 8-5 t_g_k for the 3 detectors = PASS (" +
                      ", ".join(f"{r[0]} {r[1]}" for r in summ) + ")")
        checks.append(f"cost == A2_DESC 8-5 F1_tstar_minus_F1_tg as strings (NA included) = PASS: {n_cost}/{n_cost} rows")
        checks.append("n_tstar_defined by camera_group == A2_DESC 8-4 = PASS: 9/9 (3 detectors x e-CAM / Axis / FLIR)")
        leak = sorted(p for p in OPENED if p.lower().startswith(BANNED))
        if leak:
            raise Stop(f"SeaClips / PRISM path opened: {leak}")
        checks.append("audit = PASS: no SeaClips media / annotation file and no PRISM database file opened")
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr, flush=True)
        return 2

    # ---------------- outputs
    o = lambda x, e: os.path.join(a.out_dir, f"A2_COSTDIST_{x}_{a.run_id}.{e}")  # noqa: E731
    SH = ["detector", "t_g_k", "n_videos_eligible", "n_defined", "n_NA"] + [n for n, _ in QS] + \
         ["n_cost_gt_0.10", "n_cost_eq_0", "n_tstar_at_k5", "n_tstar_at_k95", "n_cost_gt_0.10_for_Gmedian", "Gvalid_median_cost_gt_0.10",
          "n_cost_le_0.10_for_Gmedian", "Gvalid_median_cost_le_0.10", "spearman_rho_cost_Gvalid"]
    PH = ["detector", "split", "video_id", "video_name", "camera_group", "G_valid", "Fmax", "tstar_k", "t_g_k", "F1_at_tg", "cost"]
    outs = []
    for name, hdr, rows in (("SUMMARY", SH, summ), ("PERVIDEO", PH, per)):
        p_ = o(name, "csv")
        with open(p_, "x", newline="", encoding="utf-8") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(hdr)
            wr.writerows(rows)
        outs.append(p_)
    t1 = dt.datetime.now(TZ)
    cfg = [f"S105 A2 single-global-threshold cost distribution ({PROGRAM_VERSION}; run {a.run_id}); #11; descriptive only",
           f"started {t0.isoformat(timespec='seconds')}; finished {t1.isoformat(timespec='seconds')} (+08:00)",
           f"program = {me} sha256={sha256(me)}",
           f"python = {sys.version}; interpreter = {sys.executable}; numpy {np.__version__}; platform {platform.platform()}",
           f"upstream run = {RUN} (LOCKED; seal {SEAL})"] + \
          [f"{k_} = {p_} sha256={h_} (verified)" for k_, (p_, h_) in INPUTS.items()] + [
           "--- definitions",
           "scope: analysis = MAIN (V4 vessel GT, IoU 0.50, no ignore set); 53 FN-eligible videos (G_v >= 30; list in A2_CONFIG); "
           "detectors yolo11n, rtdetr-l, fasterrcnn_r50_fpn_v1; k = 5..95 (91).",
           "t*_v: imported a2_seaclips_analysis.tstar on the video's per-k (TP, FP, FN) -> Fmax (Fraction) and the smallest k reaching it; "
           "undefined (NA) if Fmax == 0.",
           "t_g: the same tstar on the per-k sum over all 74 videos (locked program line 587).",
           "cost_v = F1_v(t*_v) - F1_v(t_g) with imported f1_frac (Fraction); printed with imported d6; NA if t*_v or t_g undefined.",
           "G_valid: COUNTS G_valid of MAIN (constant over the 91 k and identical across detectors, asserted).",
           "PERVIDEO: Fmax and F1_at_tg printed with d6 (Fmax of an undefined t* = 0.000000).",
           "SUMMARY (per detector, defined costs only): quantiles = numpy.quantile(float64 costs, q, method='linear') for q = 0, 0.25, "
           "0.5, 0.75, 0.9, 1 (min = q0, max = q1), 6 decimals; n_cost_gt_0.10 / n_cost_eq_0 by exact Fraction comparison; "
           "n_tstar_at_k5 / k95 = eligible videos whose t* is the grid bound; Gvalid medians = numpy.median of the two groups "
           "(cost > 0.10, cost <= 0.10); Spearman rho = Pearson correlation of average ranks (ties -> mean rank), no p-value.",
           "0.10 is a POST-HOC descriptive cut point (chosen after the S104 SCRATCH view), not a pre-registered criterion.",
           "All statistics are descriptive; no hypothesis test. No random step. No detector run, no re-matching.",
           "--- level-1 self-checks"] + checks + [
           f"files opened ({len(OPENED)}; Python / numpy library files not listed; a __pycache__ path is an import-cache lookup, "
           "nothing is written there: -B / dont_write_bytecode):"] + \
          [f"  {p}" for p in sorted(OPENED) if not p.startswith((sys.prefix, sys.base_prefix, "/usr/", "/proc/", "/sys/", "/dev/", "/etc/"))] + [
           "SeaClips licence: A2_COSTDIST_PERVIDEO stays in the lab; only A2_COSTDIST_SUMMARY may leave it.",
           "no LOCKED run, locked program, PREREG, SeaClips data or PRISM modified; nothing written to PRISM"]
    p_ = o("CONFIG", "txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(cfg) + "\n")
    outs.append(p_)
    p_ = os.path.join(a.out_dir, f"SHA256SUMS_A2_COSTDIST_{a.run_id}.txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        for q_ in outs:
            f.write(f"{sha256(q_)}  {os.path.basename(q_)}\n")
    print("OK " + " ".join(os.path.basename(x) for x in outs + [p_]), flush=True)
    return 0


if __name__ == "__main__":
    from mvd_eval.paths import load_config, load_roots
    configure(load_config("costdist_s105.json"), load_roots())
    sys.exit(main())
