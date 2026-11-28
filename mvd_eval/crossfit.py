#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mvd_eval.crossfit -- copied from #11 02_CODE/python/d1_crossfit.py (sha256 09baa21b47d8cac31f15cee4a3915edea5b1c3edf851ef4504fbf31db1c60317).
Package edits (paths, RUN-dir specifics, PRISM access, config wiring only; computation unchanged) are listed in
PORTING.md. Original docstring follows.

#11 S111 / PREREG D1 v1.0: per-video threshold gap across time segments of the same video (cross-fitting); CPU only.

Governing definition: PREREG D1 v1.0 (03_CONFIG/S110_PREREG_D1_v1.0.md = byte copy of S110_PREREG_D1_V0_20261021.md,
sha256 2adbc93b...; LOCKED 2026-10-22); on any conflict it wins and the program stops. Deterministic recomputation from two
LOCKED per-frame count files -- no detector, no re-matching, no hypothesis test, no interval, no random step.
  SeaClips: A2_PERFRAME (analysis MAIN) of RUN_20261020_070541793 (seal cafe15c4...); six windows: D10A_L1_PERFRAME of
  RUN_20261016_231348135 (seal 4f892915...).
Imported UNCHANGED (by path after a SHA check; main() is behind `if __name__ == "__main__"`): a2_seaclips_analysis.py
(bf02ba69...): f1_frac, tstar (ties -> smallest k; Fmax 0 -> None), d6.
Splits (PREREG §3): H2 = i < floor(n/2) -> A; I4 = block floor(4i/n), blocks 0, 2 -> A; H2buf15 = H2 without
i in [floor(n/2) - 15, floor(n/2) + 15). All quantities in fractions.Fraction; quantiles numpy linear (Hyndman-Fan 7).
Blinding (S111 card): Phase A prints no Delta / delta / D / F1 / t* / segment t_g / reading. --check-only runs every input
check, the full computation and all level-1 self-checks, writes nothing and prints only the check verdicts.
SeaClips per-video output (D1_PERUNIT) stays in the lab. Exit 0 ok; 2 STOP (one 'STOP: ...' line on stderr).
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import collections  # noqa: E402
import csv  # noqa: E402
import datetime as dt  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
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

PROGRAM_VERSION = "d1_crossfit v1 (S111)"
TZ = dt.timezone(dt.timedelta(hours=8))
# package: RUN_A2, RUN_L1, INPUTS, BANNED_PREFIXES are set by configure(cfg, roots) (configs/crossfit_d1.json)
RUN_A2 = RUN_L1 = (None, None)
INPUTS = {}
BANNED_PREFIXES = ()


def configure(cfg, roots):
    global RUN_A2, RUN_L1, INPUTS, BANNED_PREFIXES
    from mvd_eval.paths import under
    RUN_A2 = (under(roots, "project11_root", "04_RUNS/" + cfg["a2_run"]["run_id"]), cfg["a2_run"]["seal"])
    RUN_L1 = (under(roots, "project11_root", "04_RUNS/" + cfg["d10a_run"]["run_id"]), cfg["d10a_run"]["seal"])
    INPUTS = {}
    for k, v in cfg["tables"].items():
        base = RUN_A2[0] if v["run"] == "a2_run" else RUN_L1[0]
        INPUTS[k] = (os.path.join(base, *v["path"].split("/")), v["sha256"])
    INPUTS["PREREG_D1_copy"] = (under(roots, "project11_root", cfg["prereg_copy"]["path"]), cfg["prereg_copy"]["sha256"])
    if roots.get("nav_root"):
        INPUTS["PREREG_D1"] = (under(roots, "nav_root", cfg["prereg_original"]["path"]), cfg["prereg_original"]["sha256"])
    BANNED_PREFIXES = tuple(x.lower() for x in roots.get("banned_media_roots", []))


MODELS = ["yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"]
K = list(range(5, 96))
BUF = 15
G_MIN = 30
N_VIDEOS, N_FN_ELIG = 74, 53
EXP_E = {"H2": 48, "I4": 53}               # S110 Gate 0 design quantities (card self-check 3)
EXP_SIXWIN_G = 1859
EXP_TG = {"yolo11n": 8, "rtdetr-l": 36, "fasterrcnn_r50_fpn_v1": 29}
C_MIN = 20                                  # PREREG §7.1 (L2): |C| < 20 -> not classified
R1_MED = Fraction(1, 100)
CUT = Fraction(1, 10)                       # S105 descriptive cut point (PREREG §6.3)
QS = [("q0", 0.0), ("q25", 0.25), ("q50", 0.5), ("q75", 0.75), ("q90", 0.9), ("q100", 1.0)]
SEA_SCHEMES = ["H2", "I4", "I4_on_H2E", "H2buf15"]
SIX_SCHEMES = ["H2", "I4"]


class Stop(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Stop(msg)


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


# ----------------------------------------------------------------------------- PREREG §3 splits
def positions(n, scheme):
    """segment label per sorted position i = 0..n-1: 'A', 'B' or 'X' (H2buf15 buffer)."""
    h = n // 2
    if scheme == "H2":
        return ["A" if i < h else "B" for i in range(n)]
    if scheme == "I4":
        return ["A" if (4 * i) // n in (0, 2) else "B" for i in range(n)]
    if scheme == "H2buf15":
        need(h - BUF >= 0 and h + BUF <= n, f"H2buf15 needs n >= 2 * {BUF} (n = {n})")
        return ["X" if h - BUF <= i < h + BUF else ("A" if i < h else "B") for i in range(n)]
    raise Stop(f"unknown scheme {scheme}")


def seg_sum(arr, labels, seg):
    """arr (n, NK, 3) TP, FP, FN per frame and k -> (NK, 4) TP, FP, FN, IGN = 0 summed over the frames of segment seg."""
    m = np.array([lb == seg for lb in labels], dtype=bool)
    s = arr[m].sum(axis=0) if m.any() else np.zeros(arr.shape[1:], dtype=np.int64)
    return np.hstack([s, np.zeros((s.shape[0], 1), dtype=np.int64)])


def seg_G(s):
    """G = TP + FN, asserted independent of k."""
    g = s[:, 0] + s[:, 2]
    need(bool(np.all(g == g[0])), "G depends on k")
    return int(g[0])


# ----------------------------------------------------------------------------- PREREG §5 estimators
def directions(sA, sB, tgA, tgB, tstar, f1_frac):
    """Delta / delta / D per direction (PREREG §5.3, 5.4, 5.6); NA (None) when the selection segment t* is NA."""
    kA, fA = tstar(sA, K)
    kB, fB = tstar(sB, K)
    need(tgA is not None and tgB is not None, "segment-pooled t_g undefined (not covered by PREREG)")
    F = lambda s, k: f1_frac(int(s[K.index(k), 0]), int(s[K.index(k), 1]), int(s[K.index(k), 2]))  # noqa: E731
    out = {"kA": kA, "kB": kB, "FmaxA": fA, "FmaxB": fB}
    for d, (ks, ss, se, tg) in {"AB": (kA, sA, sB, tgA), "BA": (kB, sB, sA, tgB)}.items():
        if ks is None:
            out[f"Delta_{d}"] = out[f"delta_{d}"] = out[f"D_{d}"] = None
        else:
            De = F(se, ks) - F(se, tg)
            de = F(ss, ks) - F(ss, tg)
            out[f"Delta_{d}"], out[f"delta_{d}"], out[f"D_{d}"] = De, de, de - De
    return out


def set_of(u, in_E):
    """PREREG §4: C = both directions defined; S1_AB / S1_BA = only that direction; NA_both; NOT_IN_E outside E."""
    if not in_E:
        return "NOT_IN_E"
    a, b = u["Delta_AB"] is not None, u["Delta_BA"] is not None
    return "C" if a and b else ("S1_AB" if a else ("S1_BA" if b else "NA_both"))


def video_level(u):
    """PREREG §5.5 (C only): means of the two directions (Fraction)."""
    return {x: (u[f"{x}_AB"] + u[f"{x}_BA"]) / 2 for x in ("Delta", "delta", "D")}


def median_frac(vals):
    v = sorted(vals)
    n = len(v)
    if n == 0:
        return None
    return Fraction(v[n // 2]) if n % 2 else Fraction(v[n // 2 - 1] + v[n // 2], 2)


def quantiles(vals):
    if not vals:
        return [None] * len(QS)
    a = np.array([float(x) for x in vals], dtype=np.float64)
    return [float(x) for x in np.quantile(a, [q for _, q in QS], method="linear")]


def avg_ranks(vals):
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
    if len(x) < 2:
        return None
    rx, ry = np.array(avg_ranks(x)), np.array(avg_ranks(y))
    if np.all(rx == rx[0]) or np.all(ry == ry[0]):
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def b_pairs(kA, kB):
    """PREREG §5.7: |k*_u^A - k*_v^B| over all ordered pairs u != v (n(n-1) values)."""
    us = list(kA)
    return [abs(kA[u] - kB[v]) for u in us for v in us if u != v]


def reading(dv, dab, dba):
    """PREREG §7.1 (exact): returns (label, details). dv, dab, dba = Delta_v, Delta_AB, Delta_BA over C."""
    n = len(dv)
    med, mab, mba = median_frac(dv), median_frac(dab), median_frac(dba)
    npos = sum(1 for x in dv if x > 0)
    det = {"n_C": n, "median_Delta_v": med, "n_Delta_v_gt0": npos, "median_Delta_AB": mab, "median_Delta_BA": mba}
    if n < C_MIN:
        return "NC", det
    r1 = [med >= R1_MED, 3 * npos >= 2 * n, mab > 0, mba > 0]
    r2 = [med <= 0, 3 * npos <= n, mab <= 0, mba <= 0]
    det.update({"R1_conditions": r1, "R2_conditions": r2})
    return ("R1" if all(r1) else ("R2" if all(r2) else "R3")), det


def overall_reading(labels):
    """PREREG §7.1: >= 2 of 3 detectors with the same reading -> that reading; else MIXED_BY_ARCH. Two or more NC is not
    covered by the PREREG -> STOP."""
    c = collections.Counter(labels)
    need(c.get("NC", 0) < 2, "two or more detectors not classified (|C| < 20): overall reading not defined by PREREG")
    top = [lb for lb, n in c.items() if n >= 2 and lb != "NC"]
    return top[0] if top else "MIXED_BY_ARCH"


def fx(x):
    return "NA" if x is None else str(x)


def f6(x):
    return "NA" if x is None else f"{float(x):.6f}"


# ----------------------------------------------------------------------------- readers
def read_perframe(path, unit_col, stem_col, model_col, analysis=None):
    """-> {(model, unit): (sorted frame numbers, int64 array (n, NK, 3) TP FP FN)}; asserts the full k grid per frame."""
    rows = collections.defaultdict(dict)
    with gzip.open(path, "rb") as fb:
        rd = csv.reader(io.TextIOWrapper(fb, encoding="utf-8", newline=""))
        hdr = next(rd)
        ix = {c: hdr.index(c) for c in hdr}
        for r in rd:
            if analysis is not None and r[ix["analysis"]] != analysis:
                raise Stop(f"unexpected analysis {r[ix['analysis']]}")
            st = r[ix[stem_col]]
            n = int(st[1:] if st.startswith("f") else st)
            key = (r[ix[model_col]], r[ix[unit_col]])
            d = rows[key].setdefault(n, {})
            k = int(r[ix["k"]])
            need(k not in d, f"duplicate row {key} {n} {k}")
            d[k] = (int(r[ix["TP"]]), int(r[ix["FP"]]), int(r[ix["FN"]]))
    out = {}
    for key, fr in rows.items():
        ns = sorted(fr)
        for n in ns:
            need(sorted(fr[n]) == K, f"{key} frame {n}: k grid incomplete")
        out[key] = (ns, np.array([[fr[n][k] for k in K] for n in ns], dtype=np.int64))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args(argv)
    t0 = dt.datetime.now(TZ)
    rid = a.run_id
    checks = []
    try:
        need(rid.startswith("RUN_"), "--run-id RUN_... required")
        if not a.check_only:
            need(os.path.isdir(a.out_dir) and not os.listdir(a.out_dir), "--out-dir must exist and be empty")
        # ---------------- inputs
        for run, seal in (RUN_A2, RUN_L1):
            need(sha256(run + "/RUN_MANIFEST.sha256") == seal, f"seal mismatch {run}")
            with open(run + "/RUN_SEAL.txt", encoding="utf-8-sig") as f:
                need(f.read().strip() == f"ManifestSHA256={seal}", f"RUN_SEAL.txt mismatch {run}")
        man = {}
        for run, _ in (RUN_A2, RUN_L1):
            with open(run + "/RUN_MANIFEST.sha256", encoding="utf-8-sig") as f:
                for ln in f:
                    if ln.strip():
                        h, p_ = ln.strip().split("\t", 1)
                        man[os.path.join(run, p_.replace("\\", "/"))] = h
        for k_, (p_, h_) in INPUTS.items():
            need(sha256(p_) == h_, f"{k_} sha256 mismatch")
            if p_.startswith((RUN_A2[0], RUN_L1[0])):
                need(man.get(p_) == h_, f"{k_} not in its RUN_MANIFEST with this sha256")
        checks.append("inputs = PASS: PREREG D1 v1.0 and its byte copy 2adbc93b...; seals cafe15c4... and 4f892915... == "
                      "sha256(RUN_MANIFEST) == RUN_SEAL.txt; A2 PERFRAME / COUNTS / DESC and D10A L1 PERFRAME / P2 == expected "
                      "== RUN_MANIFEST entry; a2_seaclips_analysis.py == bf02ba69...")
        A = _seaclips
        tstar, f1_frac, d6 = A.tstar, A.f1_frac, A.d6
        # ---------------- SeaClips
        meta, cnt, gval = collections.OrderedDict(), {}, collections.defaultdict(set)
        with open(INPUTS["A2_COUNTS"][0], newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["analysis"] != "MAIN":
                    continue
                v = r["window_id"]
                mt = (r["split"], r["camera_group"], r["fn_eligible"])
                need(meta.setdefault(v, mt) == mt, f"{v}: COUNTS metadata differs")
                cnt[(r["detector"], v, int(r["k"]))] = (int(r["TP"]), int(r["FP"]), int(r["FN"]))
                gval[v].add(int(r["G_valid"]))
        vids = list(meta)
        need(len(vids) == N_VIDEOS and all(len(gval[v]) == 1 for v in vids), "COUNTS MAIN: 74 videos with constant G_valid")
        Gv = {v: next(iter(gval[v])) for v in vids}
        fn_el = [v for v in vids if meta[v][2] == "1"]
        need(len(fn_el) == N_FN_ELIG, "fn_eligible != 53")
        print("[read] A2 PERFRAME ...", flush=True)
        sea = read_perframe(INPUTS["A2_PERFRAME"][0], "window_id", "frame_stem", "detector", analysis="MAIN")
        need(set(sea) == {(m, v) for m in MODELS for v in vids}, "A2 PERFRAME units != COUNTS units")
        for m in MODELS:
            for v in vids:
                ns, arr = sea[(m, v)]
                g = arr[:, :, 0] + arr[:, :, 2]
                need(bool(np.all(g == g[:, :1])), f"{m} {v}: frame G depends on k")
                whole = arr.sum(axis=0)
                for j, k in enumerate(K):
                    need(tuple(int(x) for x in whole[j]) == cnt[(m, v, k)], f"{m} {v} k={k}: PERFRAME sum != COUNTS")
                need(int(g[:, 0].sum()) == Gv[v], f"{m} {v}: G != COUNTS G_valid")
                need(ns == sea[(MODELS[0], v)][0] and np.array_equal(g[:, 0], sea[(MODELS[0], v)][1][:, 0, 0] + sea[(MODELS[0], v)][1][:, 0, 2]),
                     f"{v}: frames / per-frame G differ between detectors")
        checks.append(f"SeaClips PERFRAME = PASS: 3 x 74 units, full k grid per frame, per-frame G independent of k, whole-video sums == "
                      f"A2 COUNTS (3 x 74 x 91 = {3 * 74 * 91} rows), G == G_valid, frames and G identical across detectors")
        # ---------------- six windows
        print("[read] D10A L1 PERFRAME ...", flush=True)
        six = read_perframe(INPUTS["D10A_L1_PERFRAME"][0], "window", "frame_stem", "model")
        p2 = collections.OrderedDict()
        with open(INPUTS["D10A_L1_P2"][0], newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                p2[(r["model"], r["window"])] = r["tstar_k"]
        wins = list(collections.OrderedDict.fromkeys(w for _, w in p2))
        need(len(wins) == 6 and set(six) == {(m, w) for m in MODELS for w in wins}, "six windows / P2 units mismatch")
        for m in MODELS:
            gs = 0
            for w in wins:
                ns, arr = six[(m, w)]
                g = arr[:, :, 0] + arr[:, :, 2]
                need(bool(np.all(g == g[:, :1])), f"{m} {w}: frame G depends on k")
                gs += int(g[:, 0].sum())
            need(gs == EXP_SIXWIN_G, f"{m}: six-window G {gs} != {EXP_SIXWIN_G}")
        checks.append(f"six-window PERFRAME = PASS: 3 x 6 units, full k grid, per-frame G independent of k, G total {EXP_SIXWIN_G} per detector")
        # ---------------- self-check 4: unsplit reproduction
        desc = collections.defaultdict(dict)
        with open(INPUTS["A2_DESC"][0], newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["section"] == "8-5":
                    desc[(r["detector"], r["item"])][r["key"]] = r["value"]
        n_cost = 0
        for m in MODELS:
            wh = {v: np.hstack([sea[(m, v)][1].sum(axis=0), np.zeros((len(K), 1), dtype=np.int64)]) for v in vids}
            tg = tstar(sum(wh.values(), np.zeros((len(K), 4), dtype=np.int64)), K)[0]
            need(tg == EXP_TG[m] and str(tg) == desc[(m, "t_g_k")]["ALL74"], f"{m}: unsplit t_g {tg}")
            for v in fn_el:
                tv, fm = tstar(wh[v], K)
                c_ = None if tv is None else fm - f1_frac(*(int(x) for x in wh[v][K.index(tg)][:3]))
                need(d6(c_) == desc[(m, "F1_tstar_minus_F1_tg")][v], f"{m} {v}: unsplit cost != A2_DESC 8-5")
                n_cost += 1
            for w in wins:
                tw = tstar(np.hstack([six[(m, w)][1].sum(axis=0), np.zeros((len(K), 1), dtype=np.int64)]), K)[0]
                need(str(tw) == p2[(m, w)], f"{m} {w}: unsplit tstar {tw} != D10A_L1_P2 {p2[(m, w)]}")
        checks.append(f"self-check 4 = PASS: unsplit SeaClips t_g == 8 / 36 / 29; {n_cost}/159 unsplit costs == A2_DESC 8-5 strings; "
                      "unsplit six-window tstar_k == D10A_L1_P2 (18/18)")

        # ---------------- splits
        def run_scheme(units, data, scheme, gate):
            """per detector: segment-pooled t_g and per-unit values; gate(unit, G_A, G_B) -> in_E."""
            res = {}
            n_chk = 0
            for m in MODELS:
                seg = {}
                for u in units:
                    ns, arr = data[(m, u)]
                    lab = positions(len(ns), scheme)
                    sA, sB, sX = (seg_sum(arr, lab, s) for s in ("A", "B", "X"))
                    need(np.array_equal(sA[:, :3] + sB[:, :3] + sX[:, :3], arr.sum(axis=0)), f"{m} {u} {scheme}: A + B (+ X) != unsplit")
                    n_chk += 1
                    seg[u] = (sA, sB, seg_G(sA), seg_G(sB), seg_G(sX))
                tgA = tstar(sum((seg[u][0] for u in units), np.zeros((len(K), 4), dtype=np.int64)), K)[0]
                tgB = tstar(sum((seg[u][1] for u in units), np.zeros((len(K), 4), dtype=np.int64)), K)[0]
                per = {}
                for u in units:
                    sA, sB, gA, gB, gX = seg[u]
                    d_ = directions(sA, sB, tgA, tgB, tstar, f1_frac)
                    d_.update({"G_A": gA, "G_B": gB, "G_X": gX, "in_E": gate(u, gA, gB)})
                    d_["set"] = set_of(d_, d_["in_E"])
                    if d_["set"] == "C":
                        d_.update({f"{x}_v": y for x, y in video_level(d_).items()})
                    per[u] = d_
                res[m] = {"tgA": tgA, "tgB": tgB, "per": per}
            return res, n_chk

        sea_data = {k_: v_ for k_, v_ in sea.items()}
        gate_sea = lambda u, gA, gB: meta[u][2] == "1" and gA >= G_MIN and gB >= G_MIN  # noqa: E731
        SEA = {}
        n_split = 0
        for sch in ("H2", "I4", "H2buf15"):
            SEA[sch], nc_ = run_scheme(vids, sea_data, sch, gate_sea)
            n_split += nc_
            for m in MODELS:
                for v in vids:
                    u = SEA[sch][m]["per"][v]
                    need(u["G_A"] + u["G_B"] + u["G_X"] == Gv[v], f"{m} {v} {sch}: G_A + G_B (+ G_X) != G_valid")
                    need(u["G_X"] == 0 or sch == "H2buf15", "buffer outside H2buf15")
        EH2 = {v for v in vids if SEA["H2"][MODELS[0]]["per"][v]["in_E"]}
        SEA["I4_on_H2E"] = {}
        for m in MODELS:
            per = {}
            for v, u in SEA["I4"][m]["per"].items():
                u2 = {x: y for x, y in u.items() if not x.endswith("_v")}
                u2["in_E"] = v in EH2
                u2["set"] = set_of(u2, u2["in_E"])
                if u2["set"] == "C":
                    u2.update({f"{x}_v": y for x, y in video_level(u2).items()})
                per[v] = u2
            SEA["I4_on_H2E"][m] = {"tgA": SEA["I4"][m]["tgA"], "tgB": SEA["I4"][m]["tgB"], "per": per}
        nE = {}
        for sch in SEA_SCHEMES:
            es = [{v for v in vids if SEA[sch][m]["per"][v]["in_E"]} for m in MODELS]
            need(es[0] == es[1] == es[2], f"{sch}: E differs between detectors")
            nE[sch] = len(es[0])
        need(nE["H2"] == EXP_E["H2"] and nE["I4"] == EXP_E["I4"], f"|E_H2| {nE['H2']} / |E_I4| {nE['I4']} != 48 / 53")
        need(nE["I4_on_H2E"] == nE["H2"], "E_I4 cap E_H2 != E_H2")
        checks.append(f"self-check 1 = PASS: segment G independent of k; G_A + G_B (+ buffer) == G_valid for 3 x 74 units x 3 splits; "
                      f"six-window G total {EXP_SIXWIN_G}")
        checks.append(f"self-check 2 = PASS: per k, A + B (+ buffer) == unsplit counts in {n_split} (detector, unit, split) cases (SeaClips)")
        checks.append(f"self-check 3 = PASS: |E_H2| = {nE['H2']}, |E_I4| = {nE['I4']} (S110 Gate 0: 48 / 53); |E_H2buf15| = {nE['H2buf15']}; "
                      f"E_I4 cap E_H2 = E_H2 ({nE['I4_on_H2E']})")
        SIX = {}
        n6 = 0
        for sch in SIX_SCHEMES:
            SIX[sch], nc_ = run_scheme(wins, six, sch, lambda u, gA, gB: True)
            n6 += nc_
        checks.append(f"six windows split = PASS: per k, A + B == unsplit in {n6} cases; E = all 6 windows (no G threshold; G < 30 annotated)")
        # ---------------- readings (SeaClips H2, C)
        RD = {}
        for m in MODELS:
            C = [v for v in vids if SEA["H2"][m]["per"][v]["set"] == "C"]
            pu = SEA["H2"][m]["per"]
            RD[m] = reading([pu[v]["Delta_v"] for v in C], [pu[v]["Delta_AB"] for v in C], [pu[v]["Delta_BA"] for v in C])
        overall = overall_reading([RD[m][0] for m in MODELS])
        checks.append("reading computed for SeaClips H2 (3 detectors + overall); value withheld (blinding)")
        leak = sorted(p for p in OPENED if BANNED_PREFIXES and p.lower().startswith(BANNED_PREFIXES))
        need(not leak, f"SeaClips media / PRISM opened: {leak}")
        checks.append("audit = PASS: no SeaClips media / annotation file and no PRISM database file opened")
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr, flush=True)
        return 2
    if a.check_only:
        print("CHECK-ONLY (nothing written; no result value printed):\n" + "\n".join("  " + c for c in checks), flush=True)
        return 0

    # ---------------- outputs
    o = lambda x, e: os.path.join(a.out_dir, f"D1_{x}_{rid}.{e}")  # noqa: E731
    outs = []

    def wcsv(name, hdr, rows):
        p_ = o(name, "csv")
        with open(p_, "x", newline="", encoding="utf-8") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(hdr)
            wr.writerows(rows)
        outs.append(p_)

    srows = []
    for sch in SEA_SCHEMES:
        for m in MODELS:
            R = SEA[sch][m]
            pu = R["per"]
            E_ = [v for v in vids if pu[v]["in_E"]]
            C = [v for v in E_ if pu[v]["set"] == "C"]
            dv = [pu[v]["Delta_v"] for v in C]
            kA = {v: pu[v]["kA"] for v in C}
            kB = {v: pu[v]["kB"] for v in C}
            srows.append([sch, m, len(E_), len(C)] + [sum(1 for v in E_ if pu[v]["set"] == s) for s in ("S1_AB", "S1_BA", "NA_both")] +
                         [fx(R["tgA"]), fx(R["tgB"])] + [f6(x) for x in quantiles(dv)] +
                         [sum(1 for x in dv if x > 0), sum(1 for x in dv if x == 0), sum(1 for x in dv if x < 0), sum(1 for x in dv if x > CUT)] +
                         [d6(median_frac([pu[v]["Delta_AB"] for v in C])), d6(median_frac([pu[v]["Delta_BA"] for v in C])),
                          sum(1 for v in C if pu[v]["Delta_AB"] > 0), sum(1 for v in C if pu[v]["Delta_BA"] > 0)] +
                         [f6(x) for i, x in enumerate(quantiles([pu[v]["delta_v"] for v in C])) if i in (1, 2, 3)] +
                         [f6(x) for i, x in enumerate(quantiles([pu[v]["D_v"] for v in C])) if i in (1, 2, 3)] +
                         [d6(median_frac([abs(kA[v] - kB[v]) for v in C])), d6(median_frac(b_pairs(kA, kB)))] +
                         [sum(1 for v in C if kA[v] == 5), sum(1 for v in C if kB[v] == 5), sum(1 for v in C if kA[v] == 95),
                          sum(1 for v in C if kB[v] == 95)] +
                         [f6(spearman(dv, [min(pu[v]["G_A"], pu[v]["G_B"]) for v in C])), RD[m][0] if sch == "H2" else "NA"])
    wcsv("SUMMARY", ["scheme", "detector", "n_E", "n_C", "n_S1_AB", "n_S1_BA", "n_NA_both", "tg_A_k", "tg_B_k"] +
         [f"Delta_{q}" for q, _ in QS] + ["n_Delta_gt0", "n_Delta_eq0", "n_Delta_lt0", "n_Delta_gt010", "med_Delta_AB", "med_Delta_BA",
                                          "n_AB_gt0", "n_BA_gt0", "delta_q25", "delta_q50", "delta_q75", "D_q25", "D_q50", "D_q75",
                                          "W_median", "B_median", "n_kA_eq5", "n_kB_eq5", "n_kA_eq95", "n_kB_eq95", "rho_Delta_minG", "reading"], srows)
    rrows = []
    for m in MODELS:
        lb, det = RD[m]
        r1 = det.get("R1_conditions", [None] * 4)
        r2 = det.get("R2_conditions", [None] * 4)
        rrows.append([m, det["n_C"], fx(det["median_Delta_v"]), d6(det["median_Delta_v"]), det["n_Delta_v_gt0"], 3 * det["n_Delta_v_gt0"],
                      2 * det["n_C"], fx(det["median_Delta_AB"]), d6(det["median_Delta_AB"]), fx(det["median_Delta_BA"]), d6(det["median_Delta_BA"])] +
                     ["NA" if x is None else int(x) for x in r1 + r2] + [lb])
    rrows.append(["OVERALL", "", "", "", "", "", "", "", "", "", ""] + [""] * 8 + [overall])
    wcsv("READING", ["detector", "n_C", "median_Delta_v_frac", "median_Delta_v_d6", "n_Delta_v_gt0", "three_x_n_gt0", "two_x_n_C",
                     "median_Delta_AB_frac", "median_Delta_AB_d6", "median_Delta_BA_frac", "median_Delta_BA_d6",
                     "R1_median_ge_0.01", "R1_three_npos_ge_two_nC", "R1_med_AB_gt0", "R1_med_BA_gt0",
                     "R2_median_le_0", "R2_three_npos_le_nC", "R2_med_AB_le0", "R2_med_BA_le0", "reading"], rrows)
    UH = ["unit", "split", "camera_group", "G_A", "G_B", "in_E", "set", "kA", "kB", "FmaxA", "FmaxB", "Delta_AB", "Delta_BA",
          "delta_AB", "delta_BA", "D_AB", "D_BA", "Delta_v", "delta_v", "D_v"]

    def urow(u, d_):
        return [u] + d_["_meta"] + [d_["G_A"], d_["G_B"], int(d_["in_E"]), d_["set"], fx(d_["kA"]), fx(d_["kB"]), d6(d_["FmaxA"]), d6(d_["FmaxB"])] + \
            [d6(d_.get(x)) for x in ("Delta_AB", "Delta_BA", "delta_AB", "delta_BA", "D_AB", "D_BA", "Delta_v", "delta_v", "D_v")]
    prow = []
    for sch in SEA_SCHEMES:
        for m in MODELS:
            for v in fn_el:
                d_ = dict(SEA[sch][m]["per"][v], _meta=[meta[v][0], meta[v][1]])
                prow.append([sch, m] + urow(v, d_))
    wcsv("PERUNIT", ["scheme", "detector"] + UH, prow)
    xrow = []
    for sch in SIX_SCHEMES:
        for m in MODELS:
            R = SIX[sch][m]
            for w in wins:
                d_ = dict(R["per"][w], _meta=["six_windows", "NA"])
                note = ";".join(x for x, g in (("G_A<30", d_["G_A"]), ("G_B<30", d_["G_B"])) if g < G_MIN)
                xrow.append([sch, m] + urow(w, d_) + [fx(R["tgA"]), fx(R["tgB"]), note])
    wcsv("SIXWIN", ["scheme", "detector"] + UH + ["tg_A_k", "tg_B_k", "G_lt30_note"], xrow)
    t1 = dt.datetime.now(TZ)
    me = os.path.abspath(__file__)
    cfg = [f"S111 D1 cross-fitting ({PROGRAM_VERSION}; run {rid}); PREREG D1 v1.0; descriptive only",
           f"started {t0.isoformat(timespec='seconds')}; finished {t1.isoformat(timespec='seconds')} (+08:00)",
           f"program = {me} sha256={sha256(me)}",
           f"python = {sys.version}; interpreter = {sys.executable}; numpy {np.__version__}; platform {platform.platform()}",
           f"upstream runs = {RUN_A2[0]} (LOCKED, seal {RUN_A2[1]}); {RUN_L1[0]} (LOCKED, seal {RUN_L1[1]})"] + \
          [f"{k_} = {p_} sha256={h_} (verified)" for k_, (p_, h_) in INPUTS.items()] + [
           "--- definitions (PREREG D1 v1.0)",
           "data / units (§2): SeaClips A2_PERFRAME analysis MAIN, unit = video (74); six windows D10A_L1_PERFRAME, unit = window; "
           "k = 5..95; detectors separately; frames ordered by the integer of frame_stem (leading 'f' removed).",
           "splits (§3): H2 = position i < floor(n/2) -> A, else B; I4 = block floor(4i/n), blocks 0, 2 -> A, 1, 3 -> B; "
           "H2buf15 = H2 without i in [floor(n/2) - 15, floor(n/2) + 15), counts recomputed on the remaining frames. I4 no buffer.",
           "segment counts: per k, sum of TP / FP / FN over the segment's frames; G = TP + FN independent of k (asserted).",
           "t* (§5.1): imported tstar (Fmax; smallest k on ties; NA if Fmax = 0); F1 = imported f1_frac; printing = imported d6.",
           "t_g^S (§5.2): tstar of the per-k sum over ALL 74 SeaClips videos (incl. G = 0) / all 6 windows of segment S.",
           "Delta^{AB} = F1^B(t*^A) - F1^B(t_g^A); delta^{AB} = F1^A(t*^A) - F1^A(t_g^A); D = delta - Delta; BA symmetric; NA when the "
           "selection-segment t* is NA (§4, §5.3-5.6); all Fraction.",
           "E (§4): SeaClips 53 FN-eligible videos (A2 COUNTS fn_eligible == 1) with G_A >= 30 and G_B >= 30 (H2buf15: buffered G); six "
           "windows: all 6, G < 30 annotated. C = both directions defined; S1_AB / S1_BA = one direction only; NA_both. "
           "I4_on_H2E = I4 values (t_g from the 74-video I4 segments) on E_H2.",
           "video level (§5.5, C only): Delta_v, delta_v, D_v = mean of the two directions.",
           "W_v = |k*^A - k*^B|; B = median of |k*_u^A - k*_v^B| over the n(n-1) ordered pairs u != v of C (§5.7); medians = Fraction "
           "(mean of the two middle values for even n).",
           "SUMMARY: Delta_q* / delta_q* / D_q* = numpy.quantile(float64, q, method='linear') (Hyndman-Fan 7); med_*, W_median, "
           "B_median = Fraction median printed with d6; n_Delta_gt010 uses the S105 descriptive cut 0.10; rho = Spearman with average "
           "ranks between Delta_v and min(G_A, G_B), no p-value.",
           "reading (§7.1; SeaClips H2, C, per detector, exact): |C| < 20 -> NC; R1: median(Delta_v) >= 1/100 and 3 #(Delta_v > 0) >= 2|C| "
           "and median(Delta^AB) > 0 and median(Delta^BA) > 0; R2: median <= 0 and 3 #(Delta_v > 0) <= |C| and both direction medians "
           "<= 0; else R3. Overall: >= 2 of 3 detectors with the same reading, else MIXED_BY_ARCH (two NC: not defined -> STOP).",
           "PERUNIT lists the 53 FN-eligible videos (set NOT_IN_E when the split's G threshold fails); lab-only (SeaClips licence).",
           "no hypothesis test, no interval, no bootstrap, no random step.",
           "--- level-1 self-checks"] + checks + [
           f"files opened ({len(OPENED)}; Python / numpy library files not listed):"] + \
          [f"  {p}" for p in sorted(OPENED) if not p.startswith((sys.prefix, sys.base_prefix, "/usr/", "/proc/", "/sys/", "/dev/", "/etc/"))] + [
           "no LOCKED run, locked program, PREREG, SeaClips data or PRISM modified; nothing written to PRISM"]
    p_ = o("CONFIG", "txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(cfg) + "\n")
    outs.append(p_)
    p_ = os.path.join(a.out_dir, f"SHA256SUMS_D1_{rid}.txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        for q in outs:
            f.write(f"{sha256(q)}  {os.path.basename(q)}\n")
    print(f"OK {len(outs) + 1} files written (values withheld)", flush=True)
    return 0


if __name__ == "__main__":
    from mvd_eval.paths import load_config, load_roots
    configure(load_config("crossfit_d1.json"), load_roots())
    sys.exit(main())
