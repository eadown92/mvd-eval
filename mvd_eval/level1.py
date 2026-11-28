#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mvd_eval.level1 -- copied from #11 02_CODE/python/d10a_level1_analysis.py (sha256 2a52fa1f4b06dfb322f70274c99b8691cb29c26a96ef0b0dc32667100b68fdb5).
Package edits (paths, RUN-dir specifics, PRISM access, config wiring only; computation unchanged) are listed in
PORTING.md. Original docstring follows.
d10a_level1_analysis.py -- #11 IMS3Det D10=A, Level-1 analysis (Cowork).

Implements 03_CONFIG/ANALYSIS_CONFIG_D10A_v1.md exactly; section numbers (C1..C14) refer to it.
Gate card v1.1 (incl. section A) takes precedence over the config; the config over this program.

Read-only on all inputs. Writes only into --out-dir.
Run with:  python3 -B d10a_level1_analysis.py --run-dir ... --data-root ... --member-list ...
           --config ... --gate-card ... --out-dir ...
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import gzip
import hashlib
import io
import json
import math
import os
import platform
import struct
import sys
from decimal import Decimal, ROUND_FLOOR
from fractions import Fraction
from statistics import NormalDist

import numpy as np

PROGRAM_VERSION = "d10a_level1_analysis v1 (S35)"

# ----------------------------------------------------------------------------- fixed spec (C1, C2)
WINDOWS = [  # index w = spawn order (C2)
    ("B3_01_IPATCH_RGB11_ANCHOR", "RGB11"),
    ("B3_01_IPATCH_RGB12_FORMAL", "RGB12"),
    ("B3_01_IPATCH_RGB14_FORMAL", "RGB14"),
    ("B3_01b_SMD_MVI1451_VIS_HAZE", "MVI1451"),
    ("B3_01b_SMD_MVI1470_VIS", "MVI1470"),
    ("B3_01b_SMD_MVI1622_VIS", "MVI1622"),
]
WIN_IDS = [w[0] for w in WINDOWS]
SHORT = {w[0]: w[1] for w in WINDOWS}
FP_TARGET = "B3_01b_SMD_MVI1470_VIS"   # P1: MVI1470 in FP top-2
FN_TARGET = "B3_01_IPATCH_RGB14_FORMAL"  # P1: RGB14 in FN top-2
MODELS = ["yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"]
K_GRID = list(range(5, 96))          # C5: k = 5..95, t = k/100
NK = len(K_GRID)
FIXED_K = (25, 65)
A3_MIN_SPAN = 10                     # C8: b - a >= 10  <=> >= 11 consecutive points
P2_MIN_RANGE = 20                    # C9: range >= 0.20
PS = "clipA_dedupEXACT_iou050_conf005-095-001"
BOOT_B = 10000
BOOT_SEED = 20261011
BOOT_MULTS = (1, 2, 4)
ALPHA = 0.05
TZ_TAIPEI = _dt.timezone(_dt.timedelta(hours=8))

REAL_SPEC = {}  # package: the locked spec is built by mvd_eval.paths.d10a_spec() from configs/d10a_level1.json
#                (win_prefix from configs/local_paths.json) and passed to main(argv, spec)


class StopAnalysis(Exception):
    """C-config STOP: stop immediately, write no metric, report to PI."""


def stop_if(cond, msg):
    if cond:
        raise StopAnalysis(msg)


# ----------------------------------------------------------------------------- small utilities
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    stop_if(head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR", f"not a PNG: {path}")
    w, h = struct.unpack(">II", head[16:24])
    return w, h


def now_taipei():
    return _dt.datetime.now(TZ_TAIPEI)


def fmt(x):
    """C12: floats as repr, None/NaN as NA."""
    if x is None:
        return "NA"
    if isinstance(x, (float, np.floating)):
        x = float(x)
        return "NA" if not math.isfinite(x) else repr(x)
    if isinstance(x, Fraction):
        return repr(float(x))
    return str(x)


# ----------------------------------------------------------------------------- C5 threshold
def score_kmax(score_text):
    """kmax = floor(Decimal(score) * 100); box kept at k  <=>  k <= kmax  (score >= k/100, exact)."""
    d = Decimal(score_text.strip())
    return int((d * 100).to_integral_value(rounding=ROUND_FLOOR))


# ----------------------------------------------------------------------------- C3 preprocessing
def clip_box(x1, y1, x2, y2, W, H):
    c = (min(max(x1, 0.0), W), min(max(y1, 0.0), H), min(max(x2, 0.0), W), min(max(y2, 0.0), H))
    return c, c != (x1, y1, x2, y2)


def preprocess_frame(rows, W, H):
    """rows: list of dicts with text fields x1,y1,x2,y2,score,class_index,frame_stem and int row_idx,
    in file order. Returns (boxes, stats). boxes: list of (score_decimal, row_idx, kmax, (x1c,y1c,x2c,y2c)),
    sorted by score desc, ties by row_idx asc (C3-6)."""
    st = {"n_rows": len(rows), "n_dup_exact_removed": 0, "n_clipped": 0, "n_area0_removed": 0,
          "n_area0_original": 0, "n_area0_by_clip": 0, "n_postclip_dup": 0, "n_kept": 0}
    seen = set()
    kept1 = []
    for r in rows:  # C3-2 exact duplicate on raw text, first occurrence kept
        key = (r["frame_stem"], r["x1"], r["y1"], r["x2"], r["y2"], r["score"], r["class_index"])
        if key in seen:
            st["n_dup_exact_removed"] += 1
            continue
        seen.add(key)
        kept1.append(r)
    out = []
    seen2 = set()
    for r in kept1:
        x1, y1, x2, y2 = float(r["x1"]), float(r["y1"]), float(r["x2"]), float(r["y2"])
        (cx1, cy1, cx2, cy2), changed = clip_box(x1, y1, x2, y2, float(W), float(H))  # C3-3
        if changed:
            st["n_clipped"] += 1
        if cx2 <= cx1 or cy2 <= cy1:  # C3-4
            st["n_area0_removed"] += 1
            if x2 <= x1 or y2 <= y1:
                st["n_area0_original"] += 1
            else:
                st["n_area0_by_clip"] += 1
            continue
        key2 = (r["frame_stem"], cx1, cy1, cx2, cy2, r["score"])  # C3-5 count only
        if key2 in seen2:
            st["n_postclip_dup"] += 1
        seen2.add(key2)
        sd = Decimal(r["score"].strip())
        out.append((sd, r["row_idx"], score_kmax(r["score"]), (cx1, cy1, cx2, cy2)))
    out.sort(key=lambda b: b[1])
    out.sort(key=lambda b: b[0], reverse=True)  # stable: equal scores keep row_idx order
    st["n_kept"] = len(out)
    return out, st


# ----------------------------------------------------------------------------- C4 GT
def gt_lines_to_xyxy(text, W, H, path="?"):
    boxes = []
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        stop_if(len(t) != 5, f"GT row not 5 fields: {path}")
        stop_if(t[0] != "0", f"GT class token != 0: {path}")
        cx, cy, w, h = (float(v) for v in t[1:])
        stop_if(not all(math.isfinite(v) for v in (cx, cy, w, h)), f"GT non-finite value: {path}")
        stop_if(not (w > 0 and h > 0), f"GT non-positive size: {path}")
        boxes.append(((cx - w / 2.0) * W, (cy - h / 2.0) * H, (cx + w / 2.0) * W, (cy + h / 2.0) * H))
    return boxes


# ----------------------------------------------------------------------------- C6 matching
def inter_union(a, b):
    iw = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    ih = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = iw * ih
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter, union


def greedy_match(pred_boxes, gt_boxes):
    """pred_boxes already in processing order. Returns list[bool] matched per pred."""
    used = [False] * len(gt_boxes)
    res = []
    for p in pred_boxes:
        best_g, best_iou = -1, -1.0
        for g, gb in enumerate(gt_boxes):
            if used[g]:
                continue
            inter, union = inter_union(p, gb)
            v = inter / union if union > 0 else 0.0
            if v > best_iou:  # strictly greater: ties keep smaller g
                best_iou, best_g = v, g
        ok = False
        if best_g >= 0:
            inter, union = inter_union(p, gt_boxes[best_g])
            ok = union > 0 and 2.0 * inter >= union  # IoU >= 0.50 without division
        if ok:
            used[best_g] = True
        res.append(ok)
    return res


def frame_counts_prefix(boxes, gt_boxes):
    """C6 equivalent implementation: one matching on the k=5 list. Returns int64 array (NK, 3) TP,FP,FN."""
    sub = [b for b in boxes if b[2] >= K_GRID[0]]
    matched = greedy_match([b[3] for b in sub], gt_boxes)
    G = len(gt_boxes)
    out = np.zeros((NK, 3), dtype=np.int64)
    kmax = np.array([b[2] for b in sub], dtype=np.int64)
    mt = np.array(matched, dtype=bool)
    for j, k in enumerate(K_GRID):
        sel = kmax >= k
        tp = int(np.count_nonzero(sel & mt))
        npred = int(np.count_nonzero(sel))
        out[j] = (tp, npred - tp, G - tp)
    return out


def frame_counts_explicit(boxes, gt_boxes):
    """Reference: re-match from scratch at every k (used by tests to prove prefix equivalence)."""
    G = len(gt_boxes)
    out = np.zeros((NK, 3), dtype=np.int64)
    for j, k in enumerate(K_GRID):
        sub = [b[3] for b in boxes if b[2] >= k]
        m = greedy_match(sub, gt_boxes)
        tp = sum(m)
        out[j] = (tp, len(sub) - tp, G - tp)
    return out


# ----------------------------------------------------------------------------- C7 metrics
def f1_frac(tp, fp, fn):
    den = 2 * tp + fp + fn
    return None if den == 0 else Fraction(2 * tp, den)


def prf_float(tp, fp, fn):
    p = None if tp + fp == 0 else tp / (tp + fp)
    r = None if tp + fn == 0 else tp / (tp + fn)
    den = 2 * tp + fp + fn
    f = None if den == 0 else (2 * tp) / den
    return p, r, f


def tstar(counts):
    """C9/A5. counts: (NK,3). Returns (k or None, Fmax Fraction)."""
    best, bestk = None, None
    for j, k in enumerate(K_GRID):
        f = f1_frac(int(counts[j, 0]), int(counts[j, 1]), int(counts[j, 2]))
        stop_if(f is None, "F1 denominator 0 (C7)")
        if best is None or f > best:  # strictly greater -> lowest k on ties
            best, bestk = f, k
    if best == 0:
        return None, best
    return bestk, best


# ----------------------------------------------------------------------------- C8 P1
def in_top2(values, target):
    """values: dict window -> int count. C8 / decision 3A."""
    v = values[target]
    if v <= 0:
        return False
    return sum(1 for w, x in values.items() if w != target and x > v) < 2


def comp_rank(values, w):
    return 1 + sum(1 for x in values.values() if x > values[w])


def run_span(flags, k_fixed):
    """flags: dict k -> bool. Max run of consecutive True k containing k_fixed. Returns (a, b) or None."""
    if not flags.get(k_fixed, False):
        return None
    a = k_fixed
    while (a - 1) in flags and flags[a - 1]:
        a -= 1
    b = k_fixed
    while (b + 1) in flags and flags[b + 1]:
        b += 1
    return a, b


def p1_detector(unit_counts):
    """unit_counts: dict window -> (NK,3). Returns dict with per-k flags and fixed-point spans."""
    cfp, cfn, cc = {}, {}, {}
    for j, k in enumerate(K_GRID):
        fp = {w: int(unit_counts[w][j, 1]) for w in WIN_IDS}
        fn = {w: int(unit_counts[w][j, 2]) for w in WIN_IDS}
        cfp[k] = in_top2(fp, FP_TARGET)
        cfn[k] = in_top2(fn, FN_TARGET)
        cc[k] = cfp[k] and cfn[k]
    spans = {}
    qualifies = False
    for f in FIXED_K:
        sp = run_span(cc, f)
        width = 0 if sp is None else sp[1] - sp[0]
        spans[f] = {"span": sp, "width_k": width, "ok": width >= A3_MIN_SPAN}
        qualifies = qualifies or width >= A3_MIN_SPAN
    return {"C_FP": cfp, "C_FN": cfn, "C": cc, "fixed": spans, "qualifies": qualifies}


# ----------------------------------------------------------------------------- C9 P2
def trange(ts):
    d = [t for t in ts if t is not None]
    if len(d) < 2:
        return None
    return max(d) - min(d)


def p2_detector(tstars):
    """tstars: dict window -> k or None."""
    full = trange([tstars[w] for w in WIN_IDS])
    cond2 = full is not None and full >= P2_MIN_RANGE
    loo = {}
    for wr in WIN_IDS:
        r = trange([tstars[w] for w in WIN_IDS if w != wr])
        loo[wr] = {"range_k": r, "ok": r is not None and r >= P2_MIN_RANGE}
    a4 = all(v["ok"] for v in loo.values())
    return {"range_k": full, "cond2": cond2, "loo": loo, "A4": a4, "qualifies": cond2 and a4,
            "undefined": [w for w in WIN_IDS if tstars[w] is None]}


def gate_pass(qualify_flags):
    return "PASS" if sum(1 for q in qualify_flags if q) >= 2 else "FAIL"


# ----------------------------------------------------------------------------- C11 secondary
def kendall_tau_b(x, y):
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
    den = math.sqrt((n0 - tx) * (n0 - ty))
    return None if den == 0 else (C - D) / den


def block_len(n):
    """C11-6: smallest integer b with b**3 >= n."""
    b = 1
    while b ** 3 < n:
        b += 1
    return b


def seed_seq(w, m):
    key = (w,) if m == 1 else (w, m)
    return np.random.SeedSequence(entropy=BOOT_SEED, spawn_key=key)


def make_starts(w, m, n, B, b):
    K = -(-n // b)
    rng = np.random.Generator(np.random.PCG64(seed_seq(w, m)))
    starts = rng.integers(0, n, size=(B, K), dtype=np.int64)
    return starts, K


def starts_sha(starts):
    return sha256_bytes(np.ascontiguousarray(starts, dtype="<i8").tobytes())


def circ_block_sums(C, L):
    """C: (n, ...) int64. S[s] = sum_{i<L} C[(s+i) mod n]. Returns (n, ...)."""
    n = C.shape[0]
    reps = -(-(L - 1) // n) if L > 1 else 0
    ext = np.concatenate([C] + [C] * reps, axis=0)[: n + L - 1] if L > 1 else C
    cs = np.concatenate([np.zeros((1,) + C.shape[1:], dtype=np.int64), np.cumsum(ext, axis=0)], axis=0)
    return cs[L: L + n] - cs[0: n]


def boot_sums(C, starts, b):
    """Replicate sums (B, ...) for the C11-6 resampling (K blocks of b, truncated to n)."""
    n = C.shape[0]
    B, K = starts.shape
    r = n - (K - 1) * b
    Sb = circ_block_sums(C, b)
    Sr = circ_block_sums(C, r)
    acc = np.zeros((B,) + C.shape[1:], dtype=np.int64)
    for j in range(K - 1):
        acc += Sb[starts[:, j]]
    acc += Sr[starts[:, K - 1]]
    return acc


def boot_sums_naive(C, starts, b):
    n = C.shape[0]
    out = []
    for row in starts:
        idx = []
        for s in row:
            idx.extend(((int(s) + i) % n) for i in range(b))
        out.append(C[np.array(idx[:n])].sum(axis=0))
    return np.array(out)


def jack_sums(C, b):
    """Delete-one-block (non-overlapping contiguous blocks of b; last may be shorter)."""
    n = C.shape[0]
    K = -(-n // b)
    tot = C.sum(axis=0)
    return np.array([tot - C[j * b: min((j + 1) * b, n)].sum(axis=0) for j in range(K)])


_ND = NormalDist()


def bca_interval(boot, theta_hat, jack, alpha=ALPHA):
    """Verbatim semantics of B5-01 bca_interval (scipy.norm -> statistics.NormalDist)."""
    boot = np.asarray(boot, dtype=np.float64)
    boot = boot[np.isfinite(boot)]
    if boot.size < 100 or theta_hat is None or not np.isfinite(theta_hat):
        return (float("nan"), float("nan"), "undefined")
    lo_p, hi_p = np.percentile(boot, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    if np.nanstd(boot) == 0:
        return (float(lo_p), float(hi_p), "percentile_degenerate")
    prop = np.mean(boot < theta_hat)
    if prop <= 0 or prop >= 1:
        return (float(lo_p), float(hi_p), "percentile_fallback_z0")
    z0 = _ND.inv_cdf(float(prop))
    jack = np.asarray(jack, dtype=np.float64)
    jack = jack[np.isfinite(jack)]
    jm = jack.mean()
    num = np.sum((jm - jack) ** 3)
    den = 6.0 * (np.sum((jm - jack) ** 2) ** 1.5)
    if den == 0 or not np.isfinite(num / den):
        return (float(lo_p), float(hi_p), "percentile_fallback_accel")
    a = num / den
    out = []
    for q in (alpha / 2, 1 - alpha / 2):
        zq = _ND.inv_cdf(q)
        denom = 1 - a * (z0 + zq)
        if denom == 0:
            return (float(lo_p), float(hi_p), "percentile_fallback_denom")
        adj = _ND.cdf(z0 + (z0 + zq) / denom)
        out.append(float(np.percentile(boot, 100 * min(max(adj, 1e-6), 1 - 1e-6))))
    return (out[0], out[1], "BCa")


def arr_metrics(S):
    """S: (..., NK, 3) int64 sums -> P, R, F1 float arrays (NaN where undefined)."""
    tp = S[..., 0].astype(np.float64); fp = S[..., 1].astype(np.float64); fn = S[..., 2].astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        P = np.where(tp + fp > 0, tp / (tp + fp), np.nan)
        R = np.where(tp + fn > 0, tp / (tp + fn), np.nan)
        F = np.where(2 * tp + fp + fn > 0, (2 * tp) / (2 * tp + fp + fn), np.nan)
    return P, R, F


def gains(F, ref_j):
    """F: (N, NK). d = max_k F - F[ref]; t* = lowest argmax (None-coded -1 when max == 0)."""
    Fz = np.where(np.isfinite(F), F, -np.inf)
    jstar = np.argmax(Fz, axis=1)
    fmax = Fz[np.arange(F.shape[0]), jstar]
    d = fmax - F[:, ref_j]
    d = np.where(np.isfinite(d), d, np.nan)
    ts = np.where(fmax > 0, np.array(K_GRID)[jstar], -1)
    return d, ts


# ----------------------------------------------------------------------------- IO / checks (C1)
def load_member_list(path):
    text = open(path, "rb").read().decode("utf-8-sig").replace("\r", "")
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        p, h = line.rsplit("  ", 1)
        out.append((p.strip().replace("\\", "/"), h.strip()))
    return out


def window_of(relpath, win_dirs):
    d = os.path.dirname(relpath)
    for w, (img_dir, gt_dir) in win_dirs.items():
        if d == img_dir:
            return w, "img"
        if d == gt_dir:
            return w, "gt"
    raise StopAnalysis(f"member path not in any window dir: {relpath}")


def read_pred_csv(path, model):
    rows_by_frame = {}
    nrows = 0
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        need = ["model_id", "window_id", "frame_stem", "image_file", "image_w", "image_h",
                "x1", "y1", "x2", "y2", "score", "class_index", "class_name"]
        stop_if(rd.fieldnames != need, f"PRED header mismatch: {path}")
        for i, r in enumerate(rd):
            stop_if(r["model_id"] != model, f"PRED model_id mismatch row {i}")
            stop_if(r["class_name"] != "boat", f"PRED class_name != boat row {i}")
            stop_if(not (r["image_w"].isdigit() and r["image_h"].isdigit()), f"PRED image_w/h not integer row {i}")
            try:
                xs = [float(r[c]) for c in ("x1", "y1", "x2", "y2")]
                sc = Decimal(r["score"].strip())
            except Exception:
                raise StopAnalysis(f"PRED unparsable coordinate/score row {i}")
            stop_if(not all(math.isfinite(x) for x in xs) or not sc.is_finite(), f"PRED non-finite value row {i}")
            r["row_idx"] = i
            rows_by_frame.setdefault((r["window_id"], r["frame_stem"]), []).append(r)
            nrows += 1
    return rows_by_frame, nrows


def read_frames_csv(path, model):
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            stop_if(r["model_id"] != model, "FRAMES model_id mismatch")
            key = (r["window_id"], r["frame_stem"])
            stop_if(key in out, f"FRAMES duplicate frame {key}")
            out[key] = r
    return out


def verify_and_load(args, spec, log):
    """All C1 checks. Returns dict with frames, sizes, gt, pred rows."""
    run = args.run_dir
    # C1-6 config / gate card
    cfg_sha = sha256_file(args.config)
    stop_if(cfg_sha != spec["config_sha256"], f"config SHA mismatch {cfg_sha}")
    gate_sha = sha256_file(args.gate_card)
    stop_if(gate_sha != spec["gate_sha256"], f"gate card SHA mismatch {gate_sha}")
    log["config_sha256"] = cfg_sha
    log["gate_sha256"] = gate_sha
    # C1-1 seal + manifest entries
    seal_txt = open(os.path.join(run, "RUN_SEAL.txt"), "rb").read().decode("utf-8-sig")
    seal = [l.split("=", 1)[1].strip() for l in seal_txt.splitlines() if l.startswith("ManifestSHA256=")]
    man_sha = sha256_file(os.path.join(run, "RUN_MANIFEST.sha256"))
    stop_if(seal != [spec["seal"]] or man_sha != spec["seal"], "seal mismatch")
    man = {}
    for l in open(os.path.join(run, "RUN_MANIFEST.sha256"), "rb").read().decode("utf-8-sig").replace("\r", "").splitlines():
        if l.strip():
            stop_if(l.count("\t") != 1, "RUN_MANIFEST format (expected <sha256>\\t<path>)")
            h, p = l.split("\t", 1)
            man[p.replace("\\", "/")] = h
    for kind in ("pred_files", "frames_files"):
        for m, (rel, h) in spec[kind].items():
            stop_if(man.get(rel) != h, f"manifest entry mismatch {rel}")
            stop_if(sha256_file(os.path.join(run, rel)) != h, f"file SHA mismatch {rel}")
    log["seal"] = spec["seal"]
    # windows from locked RUNCONFIG snapshot
    rc = json.load(open(os.path.join(run, "CONFIG_SNAPSHOT.json"), encoding="utf-8-sig"))
    pre = spec["win_prefix"]
    win_dirs = {}
    for wd in rc["input"]["windows"]:
        stop_if(wd["window_id"] not in WIN_IDS, f"unknown window {wd['window_id']}")
        img = wd["images_dir_win"]; gt = wd["gt_labels_dir_win"]
        stop_if(not (img.startswith(pre) and gt.startswith(pre)), "window dir prefix")
        win_dirs[wd["window_id"]] = (img[len(pre):].replace("\\", "/"), gt[len(pre):].replace("\\", "/"))
    stop_if(sorted(win_dirs) != sorted(WIN_IDS), "window set mismatch")
    # C1-2 member list
    stop_if(sha256_file(args.member_list) != spec["member_list_sha256"], "member list SHA mismatch")
    members = load_member_list(args.member_list)
    frames = {w: [] for w in WIN_IDS}
    gt_files = {}
    img_files = {}
    for rel, h in members:
        stop_if(sha256_file(os.path.join(args.data_root, rel)) != h, f"member SHA mismatch {rel}")
        w, kind = window_of(rel, win_dirs)
        stem, ext = os.path.splitext(os.path.basename(rel))
        if kind == "img":
            stop_if(ext != ".png", f"image not png {rel}")
            frames[w].append(stem)
            img_files[(w, stem)] = rel
        else:
            stop_if(ext != ".txt", f"gt not txt {rel}")
            gt_files[(w, stem)] = rel
    stop_if(set(img_files) != set(gt_files), "image/GT stem sets differ")
    for w in WIN_IDS:
        frames[w] = sorted(frames[w])
    nfr = sum(len(v) for v in frames.values())
    stop_if(nfr != spec["frames_total"], f"frames {nfr} != {spec['frames_total']}")
    log["member_files_verified"] = len(members)
    # C1-4 sizes ; C1-3 GT
    sizes = {key: png_size(os.path.join(args.data_root, rel)) for key, rel in img_files.items()}
    gt = {}
    for key, rel in gt_files.items():
        W, H = sizes[key]
        txt = open(os.path.join(args.data_root, rel), "rb").read().decode("utf-8-sig")
        gt[key] = gt_lines_to_xyxy(txt, float(W), float(H), rel)
    per_w = {w: sum(len(gt[(w, s)]) for s in frames[w]) for w in WIN_IDS}
    stop_if(sum(per_w.values()) != spec["gt_total"], f"GT total {sum(per_w.values())}")
    stop_if(per_w != spec["gt_per_window"], f"GT per window {per_w}")
    log["gt_per_window"] = per_w
    # C1-5 PRED / FRAMES
    preds = {}
    for m in MODELS:
        rows, nrows = read_pred_csv(os.path.join(run, spec["pred_files"][m][0]), m)
        fr = read_frames_csv(os.path.join(run, spec["frames_files"][m][0]), m)
        stop_if(set(fr) != set(img_files), f"{m}: FRAMES set != member frames")
        stop_if(sum(int(r["n_boxes"]) for r in fr.values()) != nrows, f"{m}: n_boxes sum != PRED rows")
        stop_if(not set(rows) <= set(img_files), f"{m}: PRED frame outside member list")
        for key, rr in rows.items():
            W, H = sizes[key]
            for r in rr:
                stop_if(int(r["image_w"]) != W or int(r["image_h"]) != H, f"{m}: image size mismatch {key}")
                stop_if(r["image_file"].replace("\\", "/") != img_files[key], f"{m}: image_file mismatch {key}")
        preds[m] = rows
        log[f"pred_rows_{m}"] = nrows
    return {"frames": frames, "sizes": sizes, "gt": gt, "preds": preds, "win_dirs": win_dirs}


# ----------------------------------------------------------------------------- analysis
def compute_model(m, data):
    perframe = {}
    stats = {}
    for w in WIN_IDS:
        agg = None
        C = np.zeros((len(data["frames"][w]), NK, 3), dtype=np.int64)
        for i, s in enumerate(data["frames"][w]):
            key = (w, s)
            W, H = data["sizes"][key]
            boxes, st = preprocess_frame(data["preds"][m].get(key, []), W, H)
            agg = st if agg is None else {k: agg[k] + st[k] for k in agg}
            C[i] = frame_counts_prefix(boxes, data["gt"][key])
        perframe[w] = C
        stats[w] = agg
    return perframe, stats


def primary(perframe_all):
    res = {"models": {}}
    q1, q2 = [], []
    for m in MODELS:
        units = {w: perframe_all[m][w].sum(axis=0) for w in WIN_IDS}
        p1 = p1_detector(units)
        ts = {}
        fmax = {}
        for w in WIN_IDS:
            ts[w], fmax[w] = tstar(units[w])
        p2 = p2_detector(ts)
        res["models"][m] = {"P1": p1, "P2": p2, "tstar": ts, "fmax": fmax, "units": units}
        q1.append(p1["qualifies"]); q2.append(p2["qualifies"])
    res["P1"] = gate_pass(q1)
    res["P2"] = gate_pass(q2)
    return res


def bootstrap_all(perframe_all, log, B=BOOT_B, mults=BOOT_MULTS):
    """Returns list of output rows and t* distribution rows."""
    rows, tdist = [], []
    j25, j65 = K_GRID.index(25), K_GRID.index(65)
    for mlt in mults:
        starts = {}
        for wi, w in enumerate(WIN_IDS):
            n = perframe_all[MODELS[0]][w].shape[0]
            b = mlt * block_len(n)
            st, K = make_starts(wi, mlt, n, B, b)
            starts[w] = (st, b, K)
            log[f"starts_sha256_w{wi}_m{mlt}"] = f"{starts_sha(st)} n={n} b={b} K={K} spawn_key={(wi,) if mlt == 1 else (wi, mlt)}"
        for m in MODELS:
            bs, js, obs = {}, {}, {}
            for w in WIN_IDS:
                st, b, K = starts[w]
                C = perframe_all[m][w]
                bs[w] = boot_sums(C, st, b)
                js[w] = jack_sums(C, b)
                obs[w] = C.sum(axis=0)
            bs["merged6"] = sum(bs[w] for w in WIN_IDS)
            obs["merged6"] = sum(obs[w] for w in WIN_IDS)
            js["merged6"] = np.concatenate([obs["merged6"][None] - (obs[w][None] - js[w]) for w in WIN_IDS], axis=0)
            for u in WIN_IDS + ["merged6"]:
                bl = "NA" if u == "merged6" else starts[u][1]
                Kc = "NA" if u == "merged6" else starts[u][2]
                Pb, Rb, Fb = arr_metrics(bs[u]); Pj, Rj, Fj = arr_metrics(js[u]); Po, Ro, Fo = arr_metrics(obs[u][None])
                kset = range(NK) if mlt == 1 else (j25, j65)
                for name, Xb, Xj, Xo in (("P", Pb, Pj, Po), ("R", Rb, Rj, Ro), ("F1", Fb, Fj, Fo)):
                    for j in kset:
                        th = float(Xo[0, j])
                        lo, hi, meth = bca_interval(Xb[:, j], th if math.isfinite(th) else None, Xj[:, j])
                        fin = Xb[:, j][np.isfinite(Xb[:, j])]
                        rows.append([m, u, mlt, bl, Kc, name, K_GRID[j], th, float(fin.mean()) if fin.size else float("nan"),
                                     float(fin.std(ddof=1)) if fin.size > 1 else float("nan"), lo, hi, meth, int(fin.size),
                                     "NA", "NA"])
                # Delta 25-65
                db = Fb[:, j25] - Fb[:, j65]; dj = Fj[:, j25] - Fj[:, j65]; do = float(Fo[0, j25] - Fo[0, j65])
                lo, hi, meth = bca_interval(db, do, dj)
                fin = db[np.isfinite(db)]
                rows.append([m, u, mlt, bl, Kc, "D_F1_25_minus_65", "NA", do, float(fin.mean()), float(fin.std(ddof=1)),
                             lo, hi, meth, int(fin.size), "NA", "NA"])
                for ref in (25, 65):
                    rj = K_GRID.index(ref)
                    d_b, ts_b = gains(Fb, rj)
                    d_j, _ = gains(Fj, rj)
                    d_o, ts_o = gains(Fo, rj)
                    dhat = float(d_o[0])
                    lo, hi, meth = bca_interval(d_b, dhat, d_j)
                    fin = d_b[np.isfinite(d_b)]
                    mean_d = float(fin.mean())
                    rows.append([m, u, mlt, bl, Kc, f"GAIN_ref{ref}", "NA", dhat, mean_d, float(fin.std(ddof=1)), lo, hi, meth,
                                 int(fin.size), mean_d - dhat, 2 * dhat - mean_d])
                    if mlt == 1 and ref == 65:
                        vals, cnts = np.unique(ts_b, return_counts=True)
                        for v, c in zip(vals, cnts):
                            tdist.append([m, u, mlt, "undefined" if v < 0 else int(v), int(c)])
    return rows, tdist


# ----------------------------------------------------------------------------- outputs (C12)
def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(header)
        for r in rows:
            wr.writerow([fmt(x) for x in r])


def run(args, spec):
    t0 = now_taipei()
    TS = t0.strftime("%Y%m%d_%H%M%S")
    log = {"program": PROGRAM_VERSION, "program_sha256": sha256_file(os.path.abspath(__file__)),
           "started": t0.isoformat(), "argv": sys.argv, "python": sys.version.replace("\n", " "),
           "numpy": np.__version__, "platform": platform.platform(), "params": PS,
           "boot_B": args.boot_B, "boot_seed": BOOT_SEED, "boot_mults": list(BOOT_MULTS),
           "skip_bootstrap": bool(args.skip_bootstrap)}
    os.makedirs(args.out_dir, exist_ok=True)
    data = verify_and_load(args, spec, log)
    log["stop_checks"] = "ALL PASS (C1-1..C1-6)"
    perframe_all, pre_all = {}, {}
    for m in MODELS:
        perframe_all[m], pre_all[m] = compute_model(m, data)
    res = primary(perframe_all)
    out = []

    def P(name):
        p = os.path.join(args.out_dir, name)
        out.append(p)
        return p

    # PREPROC
    keys = ["n_rows", "n_dup_exact_removed", "n_clipped", "n_area0_removed", "n_area0_original",
            "n_area0_by_clip", "n_postclip_dup", "n_kept"]
    write_csv(P(f"D10A_L1_PREPROC_{PS}_{TS}.csv"), ["model", "window"] + keys,
              [[m, w] + [pre_all[m][w][k] for k in keys] for m in MODELS for w in WIN_IDS])
    # COUNTS
    crow = []
    for m in MODELS:
        units = dict(res["models"][m]["units"])
        units["merged6"] = sum(units[w] for w in WIN_IDS)
        for j, k in enumerate(K_GRID):
            fp = {w: int(units[w][j, 1]) for w in WIN_IDS}; fn = {w: int(units[w][j, 2]) for w in WIN_IDS}
            sfp, sfn = sum(fp.values()), sum(fn.values())
            for u in WIN_IDS + ["merged6"]:
                tp_, fp_, fn_ = (int(x) for x in units[u][j])
                p, r, f = prf_float(tp_, fp_, fn_)
                win = u != "merged6"
                crow.append([m, u, k, tp_, fp_, fn_, p, int(tp_ + fp_ > 0), r, f,
                             (fp_ / sfp if sfp else None) if win else None,
                             (fn_ / sfn if sfn else None) if win else None,
                             comp_rank(fp, u) if win else None, comp_rank(fn, u) if win else None])
    write_csv(P(f"D10A_L1_COUNTS_{PS}_{TS}.csv"),
              ["model", "unit", "k", "TP", "FP", "FN", "P", "P_defined", "R", "F1", "FP_share", "FN_share",
               "FP_rank", "FN_rank"], crow)
    # PERFRAME (deterministic gzip)
    buf = io.StringIO()
    wr = csv.writer(buf, lineterminator="\n")
    wr.writerow(["model", "window", "frame_stem", "k", "TP", "FP", "FN"])
    for m in MODELS:
        for w in WIN_IDS:
            for i, s in enumerate(data["frames"][w]):
                for j, k in enumerate(K_GRID):
                    wr.writerow([m, w, s, k] + [int(x) for x in perframe_all[m][w][i, j]])
    with open(P(f"D10A_L1_PERFRAME_{PS}_{TS}.csv.gz"), "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as g:
            g.write(buf.getvalue().encode("utf-8"))
    # P1
    p1rows = []
    for m in MODELS:
        p1 = res["models"][m]["P1"]
        for k in K_GRID:
            p1rows.append([m, k, int(p1["C_FP"][k]), int(p1["C_FN"][k]), int(p1["C"][k])])
    write_csv(P(f"D10A_L1_P1_{PS}_{TS}.csv"), ["model", "k", "C_FP_MVI1470_top2", "C_FN_RGB14_top2", "C_both"], p1rows)
    # P2
    p2rows = []
    for m in MODELS:
        mm = res["models"][m]
        for w in WIN_IDS:
            p2rows.append([m, w, mm["tstar"][w] if mm["tstar"][w] is not None else "undefined", float(mm["fmax"][w]),
                           fmt(mm["P2"]["loo"][w]["range_k"]), int(mm["P2"]["loo"][w]["ok"])])
    write_csv(P(f"D10A_L1_P2_{PS}_{TS}.csv"), ["model", "window", "tstar_k", "Fmax", "range_k_without_this_window",
                                               "loo_ok"], p2rows)
    # PRIMARY json
    pj = {"config": "ANALYSIS_CONFIG_D10A_v1", "P1": res["P1"], "P2": res["P2"],
          "exit": "decided by PI per Gate card section 7 (C10)", "models": {}}
    for m in MODELS:
        mm = res["models"][m]
        pj["models"][m] = {
            "P1_qualifies": mm["P1"]["qualifies"],
            "P1_fixed": {str(f): {"span_k": mm["P1"]["fixed"][f]["span"], "width_k": mm["P1"]["fixed"][f]["width_k"],
                                  "ok": mm["P1"]["fixed"][f]["ok"]} for f in FIXED_K},
            "P2_qualifies": mm["P2"]["qualifies"], "P2_range_k": mm["P2"]["range_k"],
            "P2_cond2": mm["P2"]["cond2"], "P2_A4": mm["P2"]["A4"],
            "P2_loo": {w: mm["P2"]["loo"][w] for w in WIN_IDS},
            "tstar_k": mm["tstar"], "undefined_tstar": mm["P2"]["undefined"]}
    with open(P(f"D10A_L1_PRIMARY_{PS}_{TS}.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(pj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # SECONDARY
    srows = []
    for m in MODELS:
        units = dict(res["models"][m]["units"])
        units["merged6"] = sum(units[w] for w in WIN_IDS)
        for u in WIN_IDS + ["merged6"]:
            t, fm = tstar(units[u])
            f25 = f1_frac(*(int(x) for x in units[u][K_GRID.index(25)]))
            f65 = f1_frac(*(int(x) for x in units[u][K_GRID.index(65)]))
            srows.append([m, u, t if t is not None else "undefined", float(fm), float(f25), float(f65),
                          float(fm - f25), float(fm - f65), float(f25 - f65)])
    write_csv(P(f"D10A_L1_SECONDARY_{PS}_{TS}.csv"),
              ["model", "unit", "tstar_k", "Fmax", "F1_k25", "F1_k65", "gain_ref25", "gain_ref65", "F1_25_minus_65"], srows)
    # RANKASSOC
    rrows = []
    pairs = [(MODELS[a], MODELS[b]) for a in range(3) for b in range(a + 1, 3)]
    for k in FIXED_K:
        j = K_GRID.index(k)
        for metric in ("FP", "FN", "F1"):
            vals = {}
            for m in MODELS:
                u = res["models"][m]["units"]
                if metric == "F1":
                    vals[m] = [f1_frac(*(int(x) for x in u[w][j])) for w in WIN_IDS]
                else:
                    vals[m] = [int(u[w][j, 1 if metric == "FP" else 2]) for w in WIN_IDS]
            for a, b in pairs:
                rrows.append([k, metric, a, b, kendall_tau_b(vals[a], vals[b])])
    write_csv(P(f"D10A_L1_RANKASSOC_{PS}_{TS}.csv"), ["k", "metric", "model_a", "model_b", "kendall_tau_b"], rrows)
    # BOOTSTRAP
    if not args.skip_bootstrap:
        brows, tdist = bootstrap_all(perframe_all, log, B=args.boot_B)
        hdr = ["model", "unit", "block_mult", "block_len", "n_blocks", "stat", "k", "theta_hat", "boot_mean", "boot_se",
               "ci_lo", "ci_hi", "ci_method", "n_finite", "optimism", "bias_corrected"]
        for mlt in BOOT_MULTS:
            write_csv(P(f"D10A_L1_BOOT_{PS}_bootCMB_B{args.boot_B}_seed{BOOT_SEED}_bx{mlt}_{TS}.csv"), hdr,
                      [r for r in brows if r[2] == mlt])
        write_csv(P(f"D10A_L1_TSTAR_DIST_{PS}_bootCMB_B{args.boot_B}_seed{BOOT_SEED}_bx1_{TS}.csv"),
                  ["model", "unit", "block_mult", "tstar_k_ref65_resample", "count"], tdist)
    # CONFIG + SHA256SUMS
    log["finished"] = now_taipei().isoformat()
    log["P1"] = res["P1"]; log["P2"] = res["P2"]
    cpath = P(f"D10A_L1_CONFIG_{TS}.txt")
    with open(cpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"D10A Level-1 analysis record ({PROGRAM_VERSION})\n")
        for k in sorted(log):
            f.write(f"{k} = {log[k]}\n")
        f.write(f"inputs.run_dir = {args.run_dir}\ninputs.data_root = {args.data_root}\n"
                f"inputs.member_list = {args.member_list}\ninputs.config = {args.config}\n"
                f"inputs.gate_card = {args.gate_card}\n")
        for m in MODELS:
            f.write(f"inputs.pred.{m} = {spec['pred_files'][m][0]} sha256={spec['pred_files'][m][1]}\n")
    with open(os.path.join(args.out_dir, f"SHA256SUMS_L1_{TS}.txt"), "w", encoding="utf-8", newline="\n") as f:
        for p in out:
            f.write(f"{sha256_file(p)}  {os.path.basename(p)}\n")
    return {"TS": TS, "files": out, "result": res}


def main(argv=None, spec=None):
    ap = argparse.ArgumentParser(description=PROGRAM_VERSION)
    ap.add_argument("--run-dir", required=True, help="locked RUN_20261016_170015928 directory")
    ap.add_argument("--data-root", required=True, help="...\\Dataset\\Annotated_Data\\Year2_Pseudo_Labels")
    ap.add_argument("--member-list", required=True)
    ap.add_argument("--config", required=True, help="03_CONFIG/ANALYSIS_CONFIG_D10A_v1.md")
    ap.add_argument("--gate-card", required=True, help="03_CONFIG/PAPER11_D10A_GATE_CARD_v1.1_20261016.md")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--boot-B", type=int, default=BOOT_B)
    ap.add_argument("--skip-bootstrap", action="store_true")
    args = ap.parse_args(argv)
    spec = spec or REAL_SPEC
    if spec is REAL_SPEC:
        stop_if(args.boot_B != BOOT_B, "real analysis requires B=10000 (A6)")
    try:
        return run(args, spec)
    except StopAnalysis as e:
        sys.stderr.write(f"STOP: {e}\n")
        raise


if __name__ == "__main__":
    from mvd_eval.paths import load_config, load_roots, d10a_spec, d10a_argv
    _cfg, _roots = load_config("d10a_level1.json"), load_roots()
    try:
        main(d10a_argv(_cfg, _roots) + sys.argv[1:], spec=d10a_spec(_cfg, _roots))
    except StopAnalysis:
        sys.exit(2)
