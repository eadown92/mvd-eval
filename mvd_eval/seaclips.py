#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mvd_eval.seaclips -- copied from #11 02_CODE/python/a2_seaclips_analysis.py (sha256 bf02ba6976cc8ecba98c28948f60d6d214dadade4a27c07ef278476ee1604188).
Package edits (paths, RUN-dir specifics, PRISM access, config wiring only; computation unchanged) are listed in
PORTING.md. PRISM universe lookup removed: the video list comes from the SHA-checked COCO-VID JSON. Original docstring follows.

#11 A2 (S97 Phase A): SeaClips video-level confirmatory analysis per the LOCKED pre-registration
03_CONFIG/S95_PREREG_A2_v1.0.md (sha256 18f84a51...). The pre-registration governs every definition.

Inputs (all verified before use): the LOCKED inference run RUN_20261019_210303886 (seal f1ae936a...; PRED / FRAMES of
the three detectors, SHAs from its RUN_MANIFEST), the 3 COCO-VID JSON files (SHAs from the PRISM A2 universe member
notes), the IHDR table, the A2 universe PRISM-U-SEACLIPS-A2-01 (PRISM read-only; fingerprint re-computed with the
verbatim chain-0007 functions), the PREREG copy.
Imported UNCHANGED from the locked level-1 program d10a_level1_analysis.py (2a52fa1f...): read_pred_csv,
read_frames_csv, preprocess_frame (C3: dedupEXACT, clip A, area-0 removal, Decimal score order), score_kmax (C5),
greedy_match + inter_union (C6, IoU >= 0.50 as 2*inter >= union), K_GRID, FIXED_K, kendall_tau_b (C11-4);
greedy_match (IoU >= 0.30 as 10*inter >= 3*union) from the locked sensitivity program
d10a_level1_analysis_sens_iou030.py (989a660d...) for the PREREG §8-1 IoU 0.30 sensitivity only.
New (PREREG §5 step 4, separate from the D10A part): ignore step -- only predictions NOT matched to a valid GT;
IGN iff IoU >= 0.50 (2*inter >= union) with any box of the ignore set; ignore boxes are not consumed; TP never
rewritten; IGN not in F1. GT: COCO bbox [x, y, w, h] -> (x, y, x+w, y+h) float64, no clipping, no dedup.
Counting uses the C6 prefix property (one matching on the k=5 list); a deterministic frame sample is re-matched
explicitly at every k (incl. IGN) and must agree. Conservation TP+FP+IGN = kept and TP+FN = valid GT is asserted in
every frame, analysis and k. All comparisons / ranks with fractions.Fraction. No random step.
Usage: PYTHONDONTWRITEBYTECODE=1 python -B a2_seaclips_analysis.py --out-dir <RUN>/tables --run-id <RUN_ID>
Exit 0 ok; 2 STOP (one 'STOP: ...' line on stderr; a partially written PERFRAME is renamed *_INCOMPLETE, never deleted;
no other output is written).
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
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
from fractions import Fraction  # noqa: E402

import numpy as np  # noqa: E402

from mvd_eval import level1 as _level1  # noqa: E402
from mvd_eval import level1_iou030 as _level1_iou030  # noqa: E402

PROGRAM_VERSION = "a2_seaclips_analysis v1 (S97)"
TZ = dt.timezone(dt.timedelta(hours=8))
# package: inputs are set by configure(cfg, roots) from configs/seaclips_a2.json + configs/local_paths.json
PREREG = IHDR = INFER_RUN = INFER_SEAL = PRED_FILES = FRAMES_FILES = ASSET_ROOT = JSONS = None


def configure(cfg, roots):
    global PREREG, IHDR, INFER_RUN, INFER_SEAL, PRED_FILES, FRAMES_FILES, ASSET_ROOT, JSONS
    from mvd_eval.paths import under
    PREREG = (under(roots, "project11_root", cfg["prereg"]["path"]), cfg["prereg"]["sha256"])
    IHDR = (under(roots, "project11_root", cfg["ihdr"]["path"]), cfg["ihdr"]["sha256"])
    INFER_RUN = under(roots, "project11_root", "04_RUNS/" + cfg["inference_run"]["run_id"])
    INFER_SEAL = cfg["inference_run"]["seal"]
    PRED_FILES, FRAMES_FILES = dict(cfg["pred_files"]), dict(cfg["frames_files"])
    ASSET_ROOT = roots["seaclips_asset_root"]
    JSONS = {s: (under(roots, "seaclips_asset_root", v["path"]), v["sha256"]) for s, v in cfg["coco_vid"].items()}


MODELS = ["yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"]
SPLITS = ["train", "val", "test"]
GROUPS = ["e-CAM", "Axis", "FLIR"]
V4 = {"BOAT", "SHIP", "SAILING_VESSEL", "LEISURE_VEHICLE"}
V2 = {"BOAT", "SHIP"}
NONVESSEL = {"MARINE_MARKER", "ANIMAL", "OBJECT"}
ELIG_MIN = 30
Q_TOP = math.ceil(0.10 * 74)          # 8
CONC_MIN = Fraction(1, 2)
TAU_MIN = Fraction(2, 5)               # 0.40
ETA2_MIN = Fraction(1, 2)
RANGE_MIN = 20
# package: the PREREG appendix list of per-video IDs is not shipped (SeaClips rights); its size 53 is checked instead
EXP_V4_TOTAL, EXP_ANN_TOTAL = 72017, 129198
EXP_SIZE8 = (38, {"e-CAM": 26, "Axis": 6, "FLIR": 6})


class Stop(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path_sha, name):
    path, h = path_sha
    if sha256(path) != h:
        raise Stop(f"SHA mismatch {path}")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def d6(x):
    return "NA" if x is None else f"{float(x):.6f}"


# ====================================================================== analyses (PREREG §3, §5, §8)
def analyses():
    """name -> (matching IoU label, valid(cat, short_side_640, area_640) -> bool, ignore(...) -> bool, role)"""
    return {
        "MAIN": ("0.50", lambda c, s, a: c in V4, lambda c, s, a: False, "primary"),
        "S_IOU030": ("0.30", lambda c, s, a: c in V4, lambda c, s, a: False, "sensitivity §8-1"),
        "S_V2": ("0.50", lambda c, s, a: c in V2, lambda c, s, a: c in V4 - V2, "sensitivity §8-2 (V2)"),
        "S_NONVESSEL_IGN": ("0.50", lambda c, s, a: c in V4, lambda c, s, a: c in NONVESSEL, "sensitivity §8-2 (non-vessel ignore)"),
        "S_SIZE8": ("0.50", lambda c, s, a: c in V4 and s >= 8, lambda c, s, a: c in V4 and s < 8, "size-limited §3.3 / §8-3"),
        "S_AREA16": ("0.50", lambda c, s, a: c in V4 and a >= 256, lambda c, s, a: c in V4 and a < 256, "descriptive §3.3 / §8-3"),
        "S_AREA32": ("0.50", lambda c, s, a: c in V4 and a >= 1024, lambda c, s, a: c in V4 and a < 1024, "descriptive §3.3 / §8-3"),
    }


def ignore_flags(L, xy, matched, igs):
    """PREREG §5-4: unmatched predictions only; IGN iff IoU >= 0.50 (2*inter >= union) with any ignore box; not consumed."""
    out = []
    for p, m in zip(xy, matched):
        hit = False
        if not m:
            for g in igs:
                inter, union = L.inter_union(p, g)
                if union > 0 and 2.0 * inter >= union:
                    hit = True
                    break
        out.append(hit)
    return out


def counts_prefix(kmax, matched, ign, G, K):
    """per k in K: (TP, FP, FN, IGN) from one matching on the k=5 list (C6 prefix property)."""
    km = np.clip(np.asarray(kmax, dtype=np.int64), 0, 100)
    mt = np.asarray(matched, dtype=bool)
    ig = np.asarray(ign, dtype=bool)
    ge = lambda sel: np.bincount(km[sel], minlength=101)[::-1].cumsum()[::-1]  # noqa: E731
    kept, tp, ign_ = ge(np.ones(len(km), dtype=bool)), ge(mt), ge(ig)
    out = np.zeros((len(K), 4), dtype=np.int64)
    for j, k in enumerate(K):
        out[j] = (tp[k], kept[k] - tp[k] - ign_[k], G - tp[k], ign_[k])
    return out, kept


def counts_explicit(L, match_fn, boxes, gts, igs, K):
    """reference: re-match from scratch at every k (C6 definition), with the ignore step."""
    out = np.zeros((len(K), 4), dtype=np.int64)
    for j, k in enumerate(K):
        xy = [b[3] for b in boxes if b[2] >= k]
        m = match_fn(xy, gts)
        ig = ignore_flags(L, xy, m, igs)
        tp = sum(m)
        n_ig = sum(ig)
        out[j] = (tp, len(xy) - tp - n_ig, len(gts) - tp, n_ig)
    return out


def f1_frac(tp, fp, fn):
    d = 2 * tp + fp + fn
    return Fraction(0) if d == 0 else Fraction(2 * tp, d)


def tstar(arr, K):
    """arr (NK,4) TP,FP,FN,IGN; Fmax over k; undefined (None) if Fmax == 0; else the smallest k reaching Fmax."""
    best, bk = None, None
    for j, k in enumerate(K):
        f = f1_frac(int(arr[j, 0]), int(arr[j, 1]), int(arr[j, 2]))
        if best is None or f > best:
            best, bk = f, k
    return (None, best) if best == 0 else (bk, best)


def tau_b_exact(x, y):
    """C11-4 counts (same pair logic as the locked kendall_tau_b) -> (C - D, (n0 - n1)(n0 - n2))."""
    n = len(x)
    C = D = tx = ty = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = (x[i] > x[j]) - (x[i] < x[j])
            dy = (y[i] > y[j]) - (y[i] < y[j])
            if dx == 0 and dy == 0:
                tx += 1; ty += 1
            elif dx == 0:
                tx += 1
            elif dy == 0:
                ty += 1
            elif dx == dy:
                C += 1
            else:
                D += 1
    n0 = n * (n - 1) // 2
    return C - D, (n0 - tx) * (n0 - ty)


def tau_ge(num, den2, thr):
    """tau_b = num / sqrt(den2) >= thr (thr > 0) exactly; den2 == 0 -> NA -> False."""
    return den2 > 0 and num >= 0 and Fraction(num * num) >= thr * thr * den2


def eta2(values_by_group):
    vals = [v for g in values_by_group for v in values_by_group[g]]
    if not vals:
        return None
    mu = sum(vals, Fraction(0)) / len(vals)
    sst = sum(((v - mu) ** 2 for v in vals), Fraction(0))
    if sst == 0:
        return None
    ssb = sum((len(vs) * ((sum(vs, Fraction(0)) / len(vs)) - mu) ** 2 for vs in values_by_group.values() if vs), Fraction(0))
    return ssb / sst


def trange(ts):
    d = [t for t in ts if t is not None]
    return None if len(d) < 2 else max(d) - min(d)


def median(vals):
    v = sorted(vals)
    n = len(v)
    if n == 0:
        return None
    return v[n // 2] if n % 2 else Fraction(v[n // 2 - 1] + v[n // 2], 2)


# ====================================================================== gates (PREREG §7)
def gates(cnt, vids, meta, elig, N, G, K, L, fixed):
    """cnt[(m, v)] -> (NK,4). Returns dict with all basis numbers and verdicts."""
    kj = {k: K.index(k) for k in fixed}
    order = {v: (SPLITS.index(meta[v]["split"]), meta[v]["video_id"]) for v in vids}
    res = {"H-FP": {}, "H-FN": {}, "H-T": {}}
    fpr = {(m, f): [Fraction(100 * int(cnt[(m, v)][kj[f], 1]), N[v]) for v in vids] for m in MODELS for f in fixed}
    for m in MODELS:
        det = {}
        for f in fixed:
            x = fpr[(m, f)]
            tot = sum(x, Fraction(0))
            ranked = sorted(range(len(vids)), key=lambda i: (-x[i], order[vids[i]]))
            top = ranked[:Q_TOP]
            share = None if tot == 0 else sum((x[i] for i in top), Fraction(0)) / tot
            conc_ok = share is not None and share >= CONC_MIN
            taus = {}
            for o in MODELS:
                if o == m:
                    continue
                num, den2 = tau_b_exact(x, fpr[(o, f)])
                lv = L.kendall_tau_b(x, fpr[(o, f)])
                if (den2 == 0) != (lv is None) or (lv is not None and abs(lv - num / math.sqrt(den2)) > 1e-12):
                    raise Stop("tau-b exact counts disagree with locked kendall_tau_b")
                taus[o] = {"tau_b": lv, "ge_0.40": tau_ge(num, den2, TAU_MIN)}
            tau_ok = any(t["ge_0.40"] for t in taus.values())
            det[str(f)] = {"top8": [f"{meta[vids[i]]['split']}:{meta[vids[i]]['video_id']}" for i in top],
                           "top8_share": share, "concentration_ok": conc_ok, "tau_b": taus, "consistency_ok": tau_ok,
                           "ok": conc_ok and tau_ok}
        det["qualifies"] = all(det[str(f)]["ok"] for f in fixed)
        res["H-FP"][m] = det
    ev = [v for v in vids if elig[v]]
    for m in MODELS:
        det = {}
        for f in fixed:
            byg = {g: [Fraction(int(cnt[(m, v)][kj[f], 2]), G[v]) for v in ev if meta[v]["camera_group"] == g] for g in GROUPS}
            e2 = eta2(byg)
            det[str(f)] = {"eta2": e2, "n_by_group": {g: len(byg[g]) for g in GROUPS}, "ok": e2 is not None and e2 >= ETA2_MIN}
        det["qualifies"] = all(det[str(f)]["ok"] for f in fixed)
        res["H-FN"][m] = det
    for m in MODELS:
        ts = {v: tstar(cnt[(m, v)], K)[0] for v in ev}
        D = [v for v in ev if ts[v] is not None]
        full = trange([ts[v] for v in D])
        loo = {}
        for vr in D:
            r = trange([ts[v] for v in D if v != vr])
            loo[f"{meta[vr]['split']}:{meta[vr]['video_id']}"] = r
        cond1 = len(D) >= 2 and full is not None and full >= RANGE_MIN
        cond2 = len(D) >= 1 and all(r is not None and r >= RANGE_MIN for r in loo.values())
        res["H-T"][m] = {"n_eligible": len(ev), "n_defined": len(D), "n_undefined": len(ev) - len(D), "range_k": full,
                         "loo_removals": len(loo), "loo_min_range": None if not loo or any(r is None for r in loo.values()) else min(loo.values()),
                         "loo_fail": [k for k, r in loo.items() if r is None or r < RANGE_MIN], "qualifies": cond1 and cond2,
                         "tstar": {f"{meta[v]['split']}:{meta[v]['video_id']}": ts[v] for v in ev}}
    for h in res:
        nq = sum(1 for m in MODELS if res[h][m]["qualifies"])
        res[h]["n_qualifying"] = nq
        res[h]["verdict"] = "PASS" if nq >= 2 else "FAIL"
    return res


def jsonable(o):
    if isinstance(o, Fraction):
        return {"exact": f"{o.numerator}/{o.denominator}", "float": float(o)}
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


# ====================================================================== main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--check-every", type=int, default=97, help="explicit re-matching check on every n-th frame")
    a = ap.parse_args(argv)
    t0 = dt.datetime.now(TZ)
    checks = []
    try:
        if PREREG[0] is not None and sha256(PREREG[0]) != PREREG[1]:
            raise Stop("PREREG SHA mismatch")
        L = _level1
        LS = _level1_iou030
        K, FIXED = list(L.K_GRID), tuple(L.FIXED_K)
        if sha256(IHDR[0]) != IHDR[1]:
            raise Stop(f"SHA mismatch {IHDR[0]}")
        o = lambda n: os.path.join(a.out_dir, n)  # noqa: E731
        names = {x: o(f"A2_{x}_{a.run_id}.{e}") for x, e in (("COUNTS", "csv"), ("PERFRAME", "csv.gz"), ("GATES", "txt"),
                                                             ("SENS", "csv"), ("DESC", "csv"), ("CONFIG", "txt"))}
        names["GATES_JSON"] = o(f"A2_GATES_{a.run_id}.json")
        sums = o(f"SHA256SUMS_A2_{a.run_id}.txt")
        if not os.path.isdir(a.out_dir) or os.listdir(a.out_dir):
            raise Stop("out-dir missing or not empty")
        # inference run seal + files
        seal = open(os.path.join(INFER_RUN, "RUN_SEAL.txt"), "rb").read().decode("utf-8-sig").strip()
        if seal != f"ManifestSHA256={INFER_SEAL}" or sha256(os.path.join(INFER_RUN, "RUN_MANIFEST.sha256")) != INFER_SEAL:
            raise Stop("inference run seal mismatch")
        man = {}
        for ln in open(os.path.join(INFER_RUN, "RUN_MANIFEST.sha256"), "rb").read().decode("utf-8-sig").splitlines():
            if ln.strip():
                h_, p_ = ln.strip().split("\t", 1)
                man[p_.replace("\\", "/")] = h_
        file_sha = {}
        for m in MODELS:
            for rel in (PRED_FILES[m], FRAMES_FILES[m]):
                h_ = sha256(os.path.join(INFER_RUN, rel))
                if man.get(rel) != h_:
                    raise Stop(f"inference file SHA != RUN_MANIFEST: {rel}")
                file_sha[rel] = h_
        checks.append(f"inference run RUN_20261019_210303886: seal {INFER_SEAL} == sha256(RUN_MANIFEST); 6 PRED/FRAMES files == manifest: PASS")
        # package: no PRISM. Video list and metadata from the 3 COCO-VID JSON files (SHA == configs/seaclips_a2.json)
        meta, vids, jsons = {}, [], {}
        for split in SPLITS:
            pth, h_ = JSONS[split]
            if sha256(pth) != h_:
                raise Stop(f"JSON SHA mismatch {split}")
            jsons[split] = (pth, h_)
            J0 = json.load(open(pth, encoding="utf-8"))
            nimg = collections.Counter(im["video_id"] for im in J0["images"])
            for vv in sorted(J0["videos"], key=lambda x: x["id"]):
                v = f"SC_{split}_{vv['video_name']}"
                vids.append(v)
                meta[v] = {"split": split, "video_id": int(vv["id"]), "video_name": vv["video_name"],
                           "camera_group": vv["camera_sensor"], "fn_eligible_note": None, "png_frames": nimg[vv["id"]]}
            del J0
        if len(vids) != 74 or sorted(jsons) != sorted(SPLITS):
            raise Stop("video set")
        checks.append("video list: 74 sequences from the 3 COCO-VID JSON (sha256 == configs/seaclips_a2.json): PASS")
        # IHDR table
        ihdr = {}
        with open(IHDR[0], newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                ihdr[(f"SC_{r['split']}_{r['video_name']}", r["file_name"][:-4])] = (int(r["ihdr_w"]), int(r["ihdr_h"]))
        if len(ihdr) != 31606:
            raise Stop("IHDR rows")
        # GT
        gt = {}            # (v, stem) -> list of (cat, xyxy, short_640, area_640)
        vattr = {}
        n_ann = n_v4 = 0
        img2key = {}
        for split in SPLITS:
            J = json.load(open(jsons[split][0], encoding="utf-8"))
            cats = {c["id"]: c["name"] for c in J["categories"]}
            vmeta = {vv["id"]: vv for vv in J["videos"]}
            for im in J["images"]:
                vn, fn = im["file_name"].split("/")
                key = (f"SC_{split}_{vn}", fn[:-4])
                if key not in ihdr or ihdr[key] != (im["width"], im["height"]):
                    raise Stop(f"JSON image not in IHDR table or size differs: {key}")
                if vmeta[im["video_id"]]["video_name"] != vn:
                    raise Stop("JSON video id / name mismatch")
                img2key[(split, im["id"])] = key
                gt.setdefault(key, [])
            for vv in J["videos"]:
                v = f"SC_{split}_{vv['video_name']}"
                if v not in meta or meta[v]["video_id"] != vv["id"] or vv["camera_sensor"] != meta[v]["camera_group"]:
                    raise Stop(f"JSON video metadata != universe notes: {v}")
                vattr[v] = {"weather": vv["weather"], "water_reflections": vv["water_reflections"], "sea_state": vv["sea_state"]}
            for an in J["annotations"]:
                n_ann += 1
                if an.get("iscrowd", 0) != 0:
                    raise Stop("iscrowd != 0")
                x, y, w, h = (float(t) for t in an["bbox"])
                if not (w > 0 and h > 0):
                    raise Stop("non-positive GT box")
                key = img2key[(split, an["image_id"])]
                W, H = ihdr[key]
                s = 640.0 / max(W, H)
                c = cats[an["category_id"]]
                n_v4 += c in V4
                gt[key].append((c, (x, y, x + w, y + h), min(w, h) * s, (w * s) * (h * s)))
        if len(gt) != 31606 or set(gt) != set(ihdr):
            raise Stop("JSON images do not cover the 31,606 frames 1:1")
        if n_ann != EXP_ANN_TOTAL or n_v4 != EXP_V4_TOTAL:
            raise Stop(f"GT totals {n_ann} / V4 {n_v4} != {EXP_ANN_TOTAL} / {EXP_V4_TOTAL}")
        checks.append(f"GT: 3 JSON, {n_ann} boxes (iscrowd 0, w,h > 0), V4 = {n_v4}; images 1:1 with the 31,606 frames, JSON size == IHDR: PASS")
        frames_of = collections.defaultdict(list)
        for (v, st) in sorted(ihdr):
            frames_of[v].append(st)
        N = {v: len(frames_of[v]) for v in vids}
        if any(N[v] != meta[v]["png_frames"] for v in vids) or sum(N.values()) != 31606:
            raise Stop("frame counts != universe png_frames")
        AN = analyses()
        Gv = {(an_, v): sum(1 for st in frames_of[v] for c, _, s, ar in gt[(v, st)] if AN[an_][1](c, s, ar)) for an_ in AN for v in vids}
        elig = {an_: {v: Gv[(an_, v)] >= ELIG_MIN for v in vids} for an_ in AN}
        main_el = {(meta[v]["split"], meta[v]["video_id"]) for v in vids if elig["MAIN"][v]}
        if len(main_el) != 53:
            raise Stop("MAIN FN-eligible videos != 53 (PREREG appendix size)")
        s8 = [v for v in vids if elig["S_SIZE8"][v]]
        if (len(s8), {g: sum(1 for v in s8 if meta[v]["camera_group"] == g) for g in GROUPS}) != EXP_SIZE8:
            raise Stop("size-limited (>= 8 px) eligible videos != PREREG §3.3 (38: e-CAM 26, Axis 6, FLIR 6)")
        checks.append("FN-eligible (G_v >= 30): MAIN 53 == PREREG appendix size; S_SIZE8 38 (e-CAM 26, Axis 6, FLIR 6) == PREREG §3.3: PASS")

        # ---------------- counting
        match = {"0.50": L.greedy_match, "0.30": LS.greedy_match}
        cnt = {}
        n_cons = n_explicit = 0
        pf = gzip.open(names["PERFRAME"], "xt", newline="", encoding="utf-8")
        pw = csv.writer(pf, lineterminator="\n")
        pw.writerow(["analysis", "detector", "window_id", "frame_stem", "k", "TP", "FP", "FN", "IGN"])
        frame_idx = 0
        for m in MODELS:
            rbf, nrows = L.read_pred_csv(os.path.join(INFER_RUN, PRED_FILES[m]), m)
            fr = L.read_frames_csv(os.path.join(INFER_RUN, FRAMES_FILES[m]), m)
            if set(fr) != set(ihdr) or sum(int(r["n_boxes"]) for r in fr.values()) != nrows:
                raise Stop(f"{m}: FRAMES / PRED inconsistent with the 31,606 frames")
            for key, r in fr.items():
                if (int(r["image_w"]), int(r["image_h"])) != ihdr[key]:
                    raise Stop(f"{m}: FRAMES size != IHDR at {key}")
            for an_ in AN:
                for v in vids:
                    cnt[(an_, m, v)] = np.zeros((len(K), 4), dtype=np.int64)
            for v in vids:
                for st in frames_of[v]:
                    key = (v, st)
                    W, H = ihdr[key]
                    boxes, _ = L.preprocess_frame(rbf.get(key, []), W, H)
                    sub = [b for b in boxes if b[2] >= K[0]]
                    xy = [b[3] for b in sub]
                    km = [b[2] for b in sub]
                    explicit = a.check_every > 0 and frame_idx % a.check_every == 0
                    for an_, (iou, vf, igf, _) in AN.items():
                        gts = [bx for c, bx, s, ar in gt[key] if vf(c, s, ar)]
                        igs = [bx for c, bx, s, ar in gt[key] if igf(c, s, ar)]
                        mt = match[iou](xy, gts)
                        ig = ignore_flags(L, xy, mt, igs)
                        arr, kept = counts_prefix(km, mt, ig, len(gts), K)
                        for j, k in enumerate(K):  # conservation
                            if arr[j, 0] + arr[j, 1] + arr[j, 3] != kept[k] or arr[j, 0] + arr[j, 2] != len(gts):
                                raise Stop(f"conservation {an_} {m} {key} k={k}")
                        n_cons += len(K)
                        if explicit:
                            if not np.array_equal(arr, counts_explicit(L, match[iou], boxes, gts, igs, K)):
                                raise Stop(f"prefix != explicit re-matching {an_} {m} {key}")
                            n_explicit += 1
                        cnt[(an_, m, v)] += arr
                        if an_ == "MAIN":
                            for j, k in enumerate(K):
                                pw.writerow(["MAIN", m, v, st, k, *map(int, arr[j])])
                    frame_idx += 1
            del rbf, fr
            print(f"[count] {m}", flush=True)
        pf.close()
        checks.append(f"conservation TP+FP+IGN = kept and TP+FN = valid GT: PASS in all {n_cons} (analysis x detector x frame x k) cells")
        checks.append(f"prefix (one matching on the k=5 list) == explicit re-matching at every k incl. IGN: PASS on {n_explicit} "
                      f"(analysis x detector x frame) samples (every {a.check_every}-th frame)")
    except Exception as e:  # Stop, or the locked program's StopAnalysis
        if not (isinstance(e, Stop) or type(e).__name__ == "StopAnalysis"):
            raise
        print(f"STOP: {e}", file=sys.stderr)
        if "pf" in locals() and not pf.closed:
            pf.close()
        for p_ in list(locals().get("names", {}).values()):
            if os.path.exists(p_):
                os.rename(p_, p_ + "_INCOMPLETE")  # partial output kept, never deleted
        return 2

    # ---------------- per analysis: totals, gates
    G = {an_: {v: Gv[(an_, v)] for v in vids} for an_ in AN}
    res = {}
    for an_ in AN:
        c2 = {(m, v): cnt[(an_, m, v)] for m in MODELS for v in vids}
        res[an_] = gates(c2, vids, meta, elig[an_], N, G[an_], K, L, FIXED)

    # ---------------- outputs
    with open(names["COUNTS"], "x", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["analysis", "detector", "split", "video_id", "video_name", "window_id", "camera_group", "fn_eligible", "k",
                     "N_frames", "G_valid", "TP", "FP", "FN", "IGN", "FPR_per100", "FNR", "F1"])
        for an_ in AN:
            for m in MODELS:
                for v in vids:
                    for j, k in enumerate(K):
                        tp, fp, fn, ig = (int(x) for x in cnt[(an_, m, v)][j])
                        wr.writerow([an_, m, meta[v]["split"], meta[v]["video_id"], meta[v]["video_name"], v, meta[v]["camera_group"],
                                     int(elig[an_][v]), k, N[v], G[an_][v], tp, fp, fn, ig, d6(Fraction(100 * fp, N[v])),
                                     d6(Fraction(fn, G[an_][v])) if elig[an_][v] else "NA", d6(f1_frac(tp, fp, fn))])
    with open(names["GATES_JSON"], "x", encoding="utf-8") as f:
        json.dump(jsonable({"run_id": a.run_id, "prereg_sha256": PREREG[1], "analysis": "MAIN", "gates": res["MAIN"]}), f,
                  ensure_ascii=False, indent=1)
    gl = [f"A2 gates ({PROGRAM_VERSION}; run {a.run_id}; PREREG sha256 {PREREG[1]}). Program verdicts only; conclusions by Cowork / PI.",
          "MAIN analysis: V4 vessel GT, IoU 0.50, no ignore set; FN-eligible videos = 53."]
    for h in ("H-FP", "H-FN", "H-T"):
        gl.append(f"{h}: qualifying detectors {res['MAIN'][h]['n_qualifying']}/3 -> {res['MAIN'][h]['verdict']}")
        for m in MODELS:
            d = res["MAIN"][h][m]
            if h == "H-FP":
                parts = [f"k={f}: top8 share {d6(d[str(f)]['top8_share'])} ({'ok' if d[str(f)]['concentration_ok'] else 'no'}); "
                         + "; ".join(f"tau_b vs {o} {d6(t['tau_b']) if t['tau_b'] is not None else 'NA'}" for o, t in d[str(f)]['tau_b'].items())
                         + f" ({'ok' if d[str(f)]['consistency_ok'] else 'no'})" for f in FIXED]
            elif h == "H-FN":
                parts = [f"k={f}: eta2 {d6(d[str(f)]['eta2'])} ({'ok' if d[str(f)]['ok'] else 'no'})" for f in FIXED]
            else:
                parts = [f"t* defined {d['n_defined']}/{d['n_eligible']}; range {d['range_k']}; leave-one-out removals {d['loo_removals']}, "
                         f"min range {d['loo_min_range']}"]
            gl.append(f"  {m}: " + " | ".join(parts) + f" -> {'qualifies' if d['qualifies'] else 'does not qualify'}")
    with open(names["GATES"], "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(gl) + "\n")
    with open(names["SENS"], "x", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["analysis", "role", "hypothesis", "detector", "item", "value"])
        for an_ in AN:
            if an_ == "MAIN":
                continue
            r = res[an_]
            wr.writerow([an_, AN[an_][3], "ALL", "", "n_fn_eligible", sum(elig[an_].values())])
            for h in ("H-FP", "H-FN", "H-T"):
                wr.writerow([an_, AN[an_][3], h, "", "n_qualifying_descriptive", r[h]["n_qualifying"]])
                for m in MODELS:
                    d = r[h][m]
                    for f in FIXED:
                        if h == "H-FP":
                            wr.writerow([an_, AN[an_][3], h, m, f"k{f}_top8_share", d6(d[str(f)]["top8_share"])])
                            for oo, t in d[str(f)]["tau_b"].items():
                                wr.writerow([an_, AN[an_][3], h, m, f"k{f}_tau_b_vs_{oo}", d6(t["tau_b"]) if t["tau_b"] is not None else "NA"])
                        elif h == "H-FN":
                            wr.writerow([an_, AN[an_][3], h, m, f"k{f}_eta2", d6(d[str(f)]["eta2"])])
                    if h == "H-T":
                        for it in ("n_defined", "n_eligible", "range_k", "loo_removals", "loo_min_range"):
                            wr.writerow([an_, AN[an_][3], h, m, it, "NA" if d[it] is None else d[it]])
                    wr.writerow([an_, AN[an_][3], h, m, "qualifies_descriptive", int(d["qualifies"])])
    # ---------------- DESC (§8-4 .. §8-8; MAIN)
    desc = []
    kj = {k: K.index(k) for k in FIXED}
    ev = [v for v in vids if elig["MAIN"][v]]
    for m in MODELS:
        ts = {v: tstar(cnt[("MAIN", m, v)], K)[0] for v in ev}
        med = {}
        for g in GROUPS:
            d = [ts[v] for v in ev if meta[v]["camera_group"] == g and ts[v] is not None]
            med[g] = median([Fraction(t) for t in d])
            desc.append(["8-4", m, "", g, "n_tstar_defined", len(d)])
            desc.append(["8-4", m, "", g, "tstar_range_k", "NA" if trange(d) is None else trange(d)])
            desc.append(["8-4", m, "", g, "tstar_median_k", d6(med[g])])
        for i, g1 in enumerate(GROUPS):
            for g2 in GROUPS[i + 1:]:
                diff = None if med[g1] is None or med[g2] is None else med[g1] - med[g2]
                desc.append(["8-4", m, "", f"{g1}-{g2}", "median_difference_k", d6(diff)])
        merged = sum((cnt[("MAIN", m, v)] for v in vids), np.zeros((len(K), 4), dtype=np.int64))
        tg = tstar(merged, K)[0]
        desc.append(["8-5", m, "", "ALL74", "t_g_k", "NA" if tg is None else tg])
        for v in ev:
            tv, fm = tstar(cnt[("MAIN", m, v)], K)
            if tv is None or tg is None:
                val = None
            else:
                a_ = cnt[("MAIN", m, v)][K.index(tg)]
                val = fm - f1_frac(int(a_[0]), int(a_[1]), int(a_[2]))
            desc.append(["8-5", m, "", v, "F1_tstar_minus_F1_tg", d6(val)])
        for f in FIXED:
            fpr = {v: Fraction(100 * int(cnt[("MAIN", m, v)][kj[f], 1]), N[v]) for v in vids}
            fnr = {v: Fraction(int(cnt[("MAIN", m, v)][kj[f], 2]), G["MAIN"][v]) for v in ev}
            for attr in ("split", "weather", "water_reflections", "sea_state"):
                vals = collections.defaultdict(list)
                for v in vids:
                    lv = meta[v]["split"] if attr == "split" else vattr[v][attr]
                    vals[lv].append(v)
                for lv in sorted(vals):
                    xs = sorted(fpr[v] for v in vals[lv])
                    ys = sorted(fnr[v] for v in vals[lv] if v in fnr)
                    desc.append(["8-6", m, f, f"{attr}={lv}", "FPR_n_min_median_max",
                                 f"{len(xs)};{d6(xs[0])};{d6(median(xs))};{d6(xs[-1])}"])
                    desc.append(["8-6", m, f, f"{attr}={lv}", "FNR_n_min_median_max",
                                 f"{len(ys)};{d6(ys[0]) if ys else 'NA'};{d6(median(ys))};{d6(ys[-1]) if ys else 'NA'}"])
            sfp = sum(int(cnt[("MAIN", m, v)][kj[f], 1]) for v in vids)
            sfn = sum(int(cnt[("MAIN", m, v)][kj[f], 2]) for v in ev)
            sn, sg = sum(N.values()), sum(G["MAIN"][v] for v in ev)
            for v in vids:
                fp_ = int(cnt[("MAIN", m, v)][kj[f], 1])
                rf = None if sfp == 0 else Fraction(fp_, sfp) / Fraction(N[v], sn)
                desc.append(["8-7", m, f, v, "RBI_FP", d6(rf)])
                if v in fnr:
                    fn_ = int(cnt[("MAIN", m, v)][kj[f], 2])
                    rn = None if sfn == 0 else Fraction(fn_, sfn) / Fraction(G["MAIN"][v], sg)
                    desc.append(["8-7", m, f, v, "RBI_FN", d6(rn)])
            order = {v: (SPLITS.index(meta[v]["split"]), meta[v]["video_id"]) for v in vids}
            fps = {v: int(cnt[("MAIN", m, v)][kj[f], 1]) for v in vids}
            top = sorted(vids, key=lambda v: (-fps[v], order[v]))[:Q_TOP]
            desc.append(["8-8", m, f, "ALL74", "fp_count_top8_share", d6(None if sfp == 0 else Fraction(sum(fps[v] for v in top), sfp))])
    with open(names["DESC"], "x", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["section", "detector", "k", "key", "item", "value"])
        wr.writerows(desc)
    t1 = dt.datetime.now(TZ)
    me = os.path.abspath(__file__)
    cl = [f"{PROGRAM_VERSION}; run_id = {a.run_id}",
          f"started = {t0.isoformat(timespec='seconds')}; finished = {t1.isoformat(timespec='seconds')} (+08:00)",
          f"program = {me} sha256={sha256(me)}",
          f"PREREG = {PREREG[0]} sha256={PREREG[1]} (LOCKED v1.0)",
          "level-1 helpers = mvd_eval.level1 / mvd_eval.level1_iou030 (copied from the locked #11 programs; PORTING.md)",
          f"inference run = {INFER_RUN} (LOCKED, seal {INFER_SEAL})"] + \
         [f"  {rel} sha256={h_}" for rel, h_ in file_sha.items()] + \
         [f"COCO-VID {s} sha256={jsons[s][1]}" for s in SPLITS] + [
          f"IHDR table = {IHDR[0]} sha256={IHDR[1]}",
          f"python = {sys.version}; interpreter = {sys.executable}; numpy = {np.__version__}; platform = {platform.platform()}",
          "no random step",
          "analyses: " + "; ".join(f"{k} = IoU {v[0]}, {v[3]}" for k, v in AN.items()),
          "valid / ignore sets: MAIN V4 valid, no ignore; S_IOU030 as MAIN with IoU 0.30; S_V2 BOAT+SHIP valid, SAILING_VESSEL+LEISURE_VEHICLE "
          "ignore; S_NONVESSEL_IGN V4 valid, ANIMAL+MARINE_MARKER+OBJECT ignore; S_SIZE8 V4 with shortest side x 640/max(W,H) >= 8 valid, "
          "smaller V4 ignore; S_AREA16 / S_AREA32 V4 with scaled area >= 16^2 / 32^2 valid, smaller V4 ignore (W, H = IHDR); non-vessel "
          "classes count as FP unless they are in the ignore set",
          "ignore step (PREREG §5-4): unmatched predictions only; IGN iff IoU >= 0.50 (2*inter >= union) with any ignore box; not consumed",
          "gates (PREREG §7): H-FP top-8 (ties: split train->val->test, then video_id) FPR share >= 1/2 and tau-b (C11-4; decision "
          "exact: C-D >= 0 and (C-D)^2 >= 0.16 (n0-n1)(n0-n2)) >= 0.40 with at least one other detector, at k = 25 and 65; H-FN "
          "eta^2 (unweighted video FNR, camera group) >= 1/2 at k = 25 and 65, SS_total = 0 -> not satisfied; H-T t* range >= 20 "
          "over defined t* (>= 2 videos) and every leave-one-out range >= 20; PASS iff >= 2 of 3 detectors",
          "FN-eligible videos (MAIN, 53): " + ", ".join(f"{meta[v]['split']}:{meta[v]['video_id']}" for v in vids if elig["MAIN"][v]),
          "--- checks"] + checks + [
          f"outputs = {', '.join(os.path.basename(p_) for p_ in names.values())}, {os.path.basename(sums)}"]
    with open(names["CONFIG"], "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(cl) + "\n")
    outs = [names[x] for x in ("COUNTS", "PERFRAME", "GATES", "GATES_JSON", "SENS", "DESC", "CONFIG")]
    with open(sums, "x", encoding="utf-8", newline="\n") as f:
        for p_ in outs:
            f.write(f"{sha256(p_)}  {os.path.basename(p_)}\n")
    print(f"OK: {len(outs) + 1} files written; checks: {len(checks)} PASS", flush=True)
    return 0


if __name__ == "__main__":
    from mvd_eval.paths import load_config, load_roots
    configure(load_config("seaclips_a2.json"), load_roots())
    sys.exit(main())
