#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mvd_eval.smdplus -- copied from #11 02_CODE/python/s106_plus_rescore.py (sha256 b782e3144f017cbbe136105a0f4b64e1a8679b1f82cc95eae30f935a49d3074b).
Package edits (paths, RUN-dir specifics, PRISM access, config wiring only; computation unchanged) are listed in
PORTING.md. Original docstring follows.

#11 S106: SMD three windows (864 frames) rescored against SMD-Plus boxes -- post hoc, descriptive; CPU only, no detector.

Specification: S106 Gate 1 card (S106_GATE1_CARD_20261021.md, LOCKED, sha256 f6411d89...) section "Specification", definitions 1-10,
alignment checks A-1..A-3, outputs and level-1 self-checks; PI 2026-10-21 rulings: A-1 = PNG frame numbers contiguous
51..N, count = N - 50, N = AVI frame count = structXML length; A-2 ties allowed (STOP only if some d != 0 has a strictly
larger TP than d = 0); ranks with ties = standard competition ranking (1, 1, 3) on exact Fraction F1; A-3 overlays decoded
with the verified ffmpeg 9.0.1 and written with numpy + zlib (no new package). On any conflict the Gate 1 card wins.
Rewritten from the S79-B1 SCRATCH program s79_b1_complementarity.py (0ec9c1fc...).

Imported UNCHANGED from the locked level-1 program d10a_level1_analysis.py (2a52fa1f...), by path: verify_and_load (C1
checks, member-list re-hash, GT parsing, PRED loading), preprocess_frame (C3), greedy_match + inter_union (C6, IoU >= 0.50
as 2*inter >= union), K_GRID (C5), frame_counts_prefix (per-frame cross-check of MAIN_LAB only). Nothing re-implemented.
Prefix property (C6): matching once on the k = 5 list; at k the kept boxes are those with kmax >= k.
Exit 0 ok; 2 STOP (one 'STOP: ...' line on stderr; nothing is written before all checks pass).
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402
import zlib  # noqa: E402
from fractions import Fraction  # noqa: E402
from types import SimpleNamespace  # noqa: E402

OPENED = set()
SPAWNED = []


def _audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        OPENED.add(os.fsdecode(args[0]))
    elif event == "subprocess.Popen" and args:
        SPAWNED.append(" ".join(os.fsdecode(x) if isinstance(x, (str, bytes)) else repr(x) for x in (args[1] or [])))


sys.addaudithook(_audit)
import numpy as np  # noqa: E402
import scipy  # noqa: E402
import scipy.io as sio  # noqa: E402

from mvd_eval import level1 as _level1  # noqa: E402

PROGRAM_VERSION = "s106_plus_rescore v1 (S106)"
TZ = dt.timezone(dt.timedelta(hours=8))
# package: inputs are set by configure(cfg, roots) from configs/smdplus_s106.json + configs/local_paths.json
DEFAULTS, EXPECTED_SHA, SMDPLUS, SPEC = {}, {}, {}, {}
GATE1 = S79_SMDPLUS = FFPROBE = FFMPEG = None
TOOL_INTEROP = False
FF_VERSION = "version 9.0.1-full_build-www.gyan.dev"
EXPECTED_PRED_ROWS = {"yolo11n": 44525, "rtdetr-l": 172135, "fasterrcnn_r50_fpn_v1": 91833}


def configure(cfg, roots):
    global DEFAULTS, EXPECTED_SHA, SMDPLUS, SPEC, GATE1, S79_SMDPLUS, FFPROBE, FFMPEG, TOOL_INTEROP, FF_VERSION
    from mvd_eval.paths import under, load_config, d10a_spec
    p = lambda rel: under(roots, "project11_root", rel)  # noqa: E731
    DEFAULTS = {"config": p(cfg["config"]), "gate_card": p(cfg["gate_card"]), "run_dir": p("04_RUNS/" + cfg["inference_run"]),
                "data_root": roots["d10a_data_root"], "member_list": roots["d10a_member_list"],
                "file_hashes": roots["d10a_file_hashes"], "counts": p(cfg["lab_counts"]),
                "smdplus_dir": roots["smdplus_objectgt_dir"]}
    EXPECTED_SHA = dict(cfg["expected_sha"])
    GATE1 = (under(roots, "nav_root", cfg["gate1_card"]["path"]), cfg["gate1_card"]["sha256"]) if roots.get("nav_root") else None
    S79_SMDPLUS = (under(roots, "nav_root", cfg["s79_b1_table"]["path"]), cfg["s79_b1_table"]["sha256"]) if roots.get("nav_root") else None
    FFPROBE = (roots["ffprobe"], cfg["ffprobe_sha256"])
    FFMPEG = (roots["ffmpeg"], cfg["ffmpeg_sha256"])
    FF_VERSION = cfg.get("ff_version", FF_VERSION)
    TOOL_INTEROP = bool(roots.get("tools_are_windows_exe_via_wsl", False))
    SMDPLUS = {w: (v["mat"], v["mat_sha256"], v["N"], v["first_frame"], under(roots, "smd_visual_dir", v["avi"]), v["avi_sha256"])
               for w, v in cfg["windows"].items()}
    SPEC = d10a_spec(load_config("d10a_level1.json"), roots)


def _tool_path(p):
    """path as the external tool sees it (Windows ffmpeg / ffprobe called from WSL -> wslpath -w)."""
    if not TOOL_INTEROP:
        return p
    return subprocess.run(["wslpath", "-w", p], capture_output=True, text=True, check=True).stdout.strip()


EXPECTED_FRAMES = 864
PLUS_IGNORE = {"Buoy", "Other"}
SMALL_PX = 8                     # definition 6: shortest side x (640 / 1920) < 8 px -> ignore (SIZE8_PLUS)
KS = (25, 65)                    # table k (definitions 1, 8)
SHIFTS = range(-3, 4)            # A-2
ANALYSES = ["MAIN_LAB", "MAIN_PLUS", "SIZE8_PLUS"]
BANNED = ["mvi_1578", "mvi_1583", "mvi_1584", "mvi_1587", "mvi_1640", "mvi_1644", "mvi_1645", "mvi_1646",
          "mvi_0797", "mvi_1582", "mvi_1479", "mvi_0790", "smd_onboard_subset", "seaclips"]
COLORS = {"lab": (0, 255, 0), "plus_scoring": (255, 0, 0), "plus_ignore": (255, 255, 0)}


class Stop(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Stop(msg)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_level1(path):
    spec = importlib.util.spec_from_file_location("d10a_level1_analysis_locked", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_counts(path):
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(r["model"], r["unit"], int(r["k"]))] = (int(r["TP"]), int(r["FP"]), int(r["FN"]))
    return out


def load_smdplus(path, n_expected):
    """structXML -> per frame [(ObjectType, [x, y, w, h])] (1920x1080 px), structXML[n-1] = frame n."""
    flat = sio.loadmat(path)["structXML"].reshape(-1)
    need(len(flat) == n_expected, f"{os.path.basename(path)}: structXML length {len(flat)} != {n_expected}")
    frames = []
    for fr in flat:
        bb = np.asarray(fr["BB"], dtype=float)
        bb = bb.reshape(-1, 4) if bb.size else np.zeros((0, 4))
        ot = [str(np.asarray(x).reshape(-1)[0]) for x in np.asarray(fr["ObjectType"], dtype=object).reshape(-1)]
        need(len(ot) == len(bb), f"{os.path.basename(path)}: ObjectType/BB length mismatch")
        frames.append(list(zip(ot, bb.tolist())))
    return frames


def plus_xyxy(bb):
    """definition 3: [x, y, w, h] at 1920x1080 -> (x/3, y/3, (x+w)/3, (y+h)/3) at 640x360, float64, no clipping."""
    x, y, w, h = (float(v) for v in bb)
    return (x / 3, y / 3, (x + w) / 3, (y + h) / 3)


def is_small(bb):
    """definition 6: shortest side x (640 / 1920) < 8 px (exact arithmetic; == 8 is valid)."""
    return Fraction(min(float(bb[2]), float(bb[3]))) * Fraction(640, 1920) < SMALL_PX


def split_plus(objs, size8):
    """definition 4 (+ 6): scoring = ObjectType not Buoy / Other; ignore = Buoy / Other (+ small scoring boxes if size8)."""
    sc, ig = [], []
    for t, bb in objs:
        if t in PLUS_IGNORE or (size8 and is_small(bb)):
            ig.append(plus_xyxy(bb))
        else:
            sc.append(plus_xyxy(bb))
    return sc, ig


def plus_frame(frames_plus, n, d=0):
    """definition 2 (+ A-2 shift d): #11 frame n -> structXML[n + d - 1]; outside 1..N -> no SMD-Plus box (None)."""
    i = n + d
    return frames_plus[i - 1] if 1 <= i <= len(frames_plus) else None


def iou_ge_half(L, a, b):
    inter, union = L.inter_union(a, b)
    return union > 0 and 2.0 * inter >= union  # same rule as the locked greedy_match


def prefix_counts(kmax, tp_flag, ign_flag, n_gt, K):
    """(len(K), 4) TP, FP, FN, IGN; box kept at k iff kmax >= k; IGN only for unmatched boxes; FP = kept - TP - IGN."""
    out = np.zeros((len(K), 4), dtype=np.int64)
    for j, k in enumerate(K):
        sel = kmax >= k
        tp = int(np.count_nonzero(sel & tp_flag))
        ig = int(np.count_nonzero(sel & ~tp_flag & ign_flag))
        out[j] = (tp, int(np.count_nonzero(sel)) - tp - ig, n_gt - tp, ig)
    return out


def frac_f1(tp, fp, fn):
    d = 2 * tp + fp + fn
    return None if d == 0 else Fraction(2 * tp, d)


def fmt6(x):
    return "NA" if x is None else f"{float(x):.6f}"


def competition_ranks(vals):
    """vals: dict name -> comparable (None = lowest); rank = 1 + number of strictly better values (1, 1, 3)."""
    key = {m: (-1 if v is None else v) for m, v in vals.items()}
    return {m: 1 + sum(1 for o in key if key[o] > key[m]) for m in key}


def png_rgb(path_win, W, H):
    """decode one PNG with the verified ffmpeg (Windows build via interop) -> (H, W, 3) uint8."""
    r = subprocess.run([FFMPEG[0], "-v", "error", "-i", path_win, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                       stdin=subprocess.DEVNULL, capture_output=True, check=False)
    need(r.returncode == 0 and not r.stderr.strip() and len(r.stdout) == W * H * 3, f"ffmpeg PNG decode failed {path_win}")
    return np.frombuffer(r.stdout, dtype=np.uint8).reshape(H, W, 3).copy()


def draw_box(img, xyxy, color):
    """1-px rectangle; coordinates floor / ceil to pixels, clipped to the image for drawing only."""
    H, W = img.shape[:2]
    x0, y0 = int(np.floor(xyxy[0])), int(np.floor(xyxy[1]))
    x1, y1 = int(np.ceil(xyxy[2])) - 1, int(np.ceil(xyxy[3])) - 1
    x0c, x1c, y0c, y1c = max(x0, 0), min(x1, W - 1), max(y0, 0), min(y1, H - 1)
    if x0c > x1c or y0c > y1c:
        return
    for y in (y0, y1):
        if 0 <= y < H:
            img[y, x0c:x1c + 1] = color
    for x in (x0, x1):
        if 0 <= x < W:
            img[y0c:y1c + 1, x] = color


def png_bytes(img):
    """minimal deterministic PNG writer: 8-bit RGB, filter 0, zlib level 9."""
    H, W = img.shape[:2]

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(H))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--fig-dir", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--check-only", action="store_true",
                    help="Phase P: run every input check, the full computation and all self-checks, write nothing, print no metric")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), default=v)
    a = ap.parse_args(argv)
    t0 = dt.datetime.now(TZ)
    rid = a.run_id
    checks, s79_diff = [], []
    try:
        need(rid.startswith("RUN_"), "--run-id RUN_... required")
        for d_ in (() if a.check_only else (a.out_dir, a.fig_dir)):
            need(os.path.isdir(d_) and not os.listdir(d_), f"{d_} must exist and be empty")
        # ---------------- inputs
        need(GATE1 is None or sha256(GATE1[0]) == GATE1[1], "Gate 1 card sha256 != f6411d89...")
        shas = {}
        for k in EXPECTED_SHA:
            shas[k] = sha256(getattr(a, k))
            need(shas[k] == EXPECTED_SHA[k], f"{k} sha256 {shas[k]} != {EXPECTED_SHA[k]}")
        need(S79_SMDPLUS is None or sha256(S79_SMDPLUS[0]) == S79_SMDPLUS[1], "S79 B1 SMDPLUS sha256 mismatch")
        for p_, h_ in (FFPROBE, FFMPEG):
            need(sha256(p_) == h_, f"{os.path.basename(p_)} sha256 mismatch")
            r = subprocess.run([p_, "-version"], stdin=subprocess.DEVNULL, capture_output=True, check=False)
            need(r.returncode == 0 and FF_VERSION in r.stdout.decode("utf-8", "replace").splitlines()[0], f"{p_} version")
        for w, v in SMDPLUS.items():
            need(sha256(os.path.join(a.smdplus_dir, v[0])) == v[1], f"{v[0]} sha256 mismatch")
            need(sha256(v[4]) == v[5], f"{v[4]} sha256 mismatch")
        L = _level1
        log = {}
        try:
            data = L.verify_and_load(SimpleNamespace(run_dir=a.run_dir, data_root=a.data_root, member_list=a.member_list,
                                                     config=a.config, gate_card=a.gate_card), SPEC, log)
        except L.StopAnalysis as e:
            raise Stop(f"locked verify_and_load: {e}")
        for m, n in EXPECTED_PRED_ROWS.items():
            need(log[f"pred_rows_{m}"] == n, f"{m}: PRED rows {log[f'pred_rows_{m}']} != {n}")
        fh = {}
        with open(a.file_hashes, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                fh[r["relpath"].replace("\\", "/")] = r["sha256"]
        need(fh == dict(L.load_member_list(a.member_list)), "INPUT_FILE_HASHES.csv differs from the member list")
        checks.append(f"inputs = PASS: Gate 1 card {GATE1[1]}; inference run seal {SPEC['seal']} and PRED SHAs (locked "
                      f"verify_and_load); {log['member_files_verified']} member files re-hashed; INPUT_FILE_HASHES == member list; "
                      "level-1 program, ANALYSIS_CONFIG, D10A gate card, #11 COUNTS, 3 SMD-Plus .mat, 3 AVI, S79 B1 table, "
                      "ffprobe / ffmpeg 9.0.1 sha256 == expected")
        counts = read_counts(a.counts)
        MODELS, SHORT, K = L.MODELS, L.SHORT, list(L.K_GRID)
        WINS = [w for w in L.WIN_IDS if w in SMDPLUS]
        need(WINS == list(SMDPLUS), "SMD windows not in the locked window order")
        need(sum(len(data["frames"][w]) for w in WINS) == EXPECTED_FRAMES, "SMD frames != 864")

        # ---------------- A-1 (PI ruling 2026-10-21)
        plus_gt, align = {}, []
        for w in WINS:
            mat, _, N, lo, avi, _ = SMDPLUS[w]
            plus_gt[w] = load_smdplus(os.path.join(a.smdplus_dir, mat), N)
            nums = [int(s[1:]) for s in data["frames"][w]]
            r = subprocess.run([FFPROBE[0], "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                                "stream=nb_read_frames", "-of", "csv=p=0",
                                _tool_path(avi)],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
            need(r.returncode == 0 and not r.stderr.strip(), f"ffprobe failed {avi}")
            n_avi = int(r.stdout.strip())
            ok = nums == list(range(lo, N + 1)) and len(nums) == N - (lo - 1) and n_avi == N == len(plus_gt[w])
            align.append(f"A-1 {SHORT[w]}: PNG frames {nums[0]}..{nums[-1]} contiguous = {nums == list(range(lo, N + 1))}, "
                         f"count {len(nums)} (N - 50 = {N - 50}); N = {N}; AVI frames (ffprobe -count_frames) = {n_avi}; "
                         f"structXML length = {len(plus_gt[w])} -> {'PASS' if ok else 'FAIL'}")
            need(ok, f"A-1 {SHORT[w]} failed")
            for s in data["frames"][w]:
                need(data["sizes"][(w, s)] == (640, 360), f"{w} {s}: image size != 640x360")
        checks.append("A-1 = PASS (3/3 windows; PNG 640x360)")

        # ---------------- per frame
        cell = {}      # (analysis, m, w) -> (NK, 4) TP FP FN IGN
        kept = {}      # (m, w) -> (NK,) kept boxes
        ngt = {}       # (analysis, w) -> scoring boxes
        fpo = {}       # (m, w, k) -> [on scoring, ignore only, neither]
        shift = {}     # (m, d) -> TP at k = 25 (MAIN_PLUS), 3 windows merged
        shift_out = {}  # (w, d) -> frames without SMD-Plus boxes because of the shift
        cov = {}
        classes = {}
        n_frame_checks = 0
        k25 = K.index(25)
        for w in WINS:
            c_ = cov.setdefault(w, dict(frames=0, lab_boxes=0, plus_scoring=0, plus_ignore=0, plus_small_scoring=0,
                                        one_to_one_pairs=0, lab_any_overlap_scoring=0, lab_any_overlap_ignore_only=0,
                                        plus_scoring_covered_by_any_lab=0))
            seen = {"scoring": set(), "ignore": set()}
            for s in data["frames"][w]:
                n = int(s[1:])
                objs = plus_frame(plus_gt[w], n)
                for t, _ in objs:
                    seen["ignore" if t in PLUS_IGNORE else "scoring"].add(t)
                sc, ig = split_plus(objs, False)
                sc8, ig8 = split_plus(objs, True)
                lab = data["gt"][(w, s)]
                # definition 9 (GT vs GT; #11 boxes in file order as "predictions")
                c_["frames"] += 1
                c_["lab_boxes"] += len(lab)
                c_["plus_scoring"] += len(sc)
                c_["plus_ignore"] += len(ig)
                c_["plus_small_scoring"] += len(sc) - len(sc8)
                c_["one_to_one_pairs"] += int(sum(L.greedy_match(list(lab), list(sc))))
                lab_sc = [any(iou_ge_half(L, b, g) for g in sc) for b in lab]
                c_["lab_any_overlap_scoring"] += sum(lab_sc)
                c_["lab_any_overlap_ignore_only"] += sum(1 for b, o in zip(lab, lab_sc) if not o and any(iou_ge_half(L, b, g) for g in ig))
                c_["plus_scoring_covered_by_any_lab"] += sum(1 for g in sc if any(iou_ge_half(L, b, g) for b in lab))
                for an, (scx, igx) in (("MAIN_PLUS", (sc, ig)), ("SIZE8_PLUS", (sc8, ig8))):
                    ngt[(an, w)] = ngt.get((an, w), 0) + len(scx)
                ngt[("MAIN_LAB", w)] = ngt.get(("MAIN_LAB", w), 0) + len(lab)
                for m in MODELS:
                    boxes, _ = L.preprocess_frame(data["preds"][m].get((w, s), []), 640, 360)
                    sub = [b for b in boxes if b[2] >= K[0]]
                    xy = [b[3] for b in sub]
                    km = np.array([b[2] for b in sub], dtype=np.int64)
                    none = np.zeros(len(xy), dtype=bool)
                    ml = np.array(L.greedy_match(xy, lab), dtype=bool).reshape(-1)
                    lab_c = prefix_counts(km, ml, none, len(lab), K)
                    need(np.array_equal(lab_c[:, :3], L.frame_counts_prefix(boxes, lab)), f"{m} {w} {s}: MAIN_LAB != module")
                    n_frame_checks += 1
                    cell[("MAIN_LAB", m, w)] = cell.get(("MAIN_LAB", m, w), 0) + lab_c
                    kept[(m, w)] = kept.get((m, w), 0) + np.array([int(np.count_nonzero(km >= k)) for k in K], dtype=np.int64)
                    on_sc = np.array([any(iou_ge_half(L, p, g) for g in sc) for p in xy], dtype=bool).reshape(-1)
                    on_ig = np.array([any(iou_ge_half(L, p, g) for g in ig) for p in xy], dtype=bool).reshape(-1)
                    for an, (scx, igx) in (("MAIN_PLUS", (sc, ig)), ("SIZE8_PLUS", (sc8, ig8))):
                        pm = np.array(L.greedy_match(xy, scx), dtype=bool).reshape(-1)
                        oi = on_ig if an == "MAIN_PLUS" else np.array([any(iou_ge_half(L, p, g) for g in igx) for p in xy], dtype=bool).reshape(-1)
                        cell[(an, m, w)] = cell.get((an, m, w), 0) + prefix_counts(km, pm, oi, len(scx), K)
                    # definition 8: FP under the #11 GT, overlap classes (MAIN_PLUS scoring / ignore sets)
                    for k in KS:
                        sel = (km >= k) & ~ml
                        v_ = fpo.setdefault((m, w, k), [0, 0, 0])
                        v_[0] += int(np.count_nonzero(sel & on_sc))
                        v_[1] += int(np.count_nonzero(sel & ~on_sc & on_ig))
                        v_[2] += int(np.count_nonzero(sel & ~on_sc & ~on_ig))
                    # A-2: SMD-Plus frame shift d, MAIN_PLUS, k = 25
                    for d in SHIFTS:
                        o2 = plus_frame(plus_gt[w], n, d)
                        if o2 is None:
                            if m == MODELS[0]:
                                shift_out[(w, d)] = shift_out.get((w, d), 0) + 1
                            o2 = []
                        sc_d, _ = split_plus(o2, False)
                        pm_d = np.array(L.greedy_match(xy, sc_d), dtype=bool).reshape(-1)
                        shift[(m, d)] = shift.get((m, d), 0) + int(np.count_nonzero(pm_d & (km >= 25)))
            classes[w] = {k_: sorted(v_) for k_, v_ in seen.items()}

        # ---------------- level-1 self-checks
        n_cmp = 0
        for m in MODELS:
            for w in WINS:
                for j, k in enumerate(K):
                    tp, fp, fn, ig = (int(x) for x in cell[("MAIN_LAB", m, w)][j])
                    need((tp, fp, fn) == counts[(m, w, k)] and ig == 0, f"MAIN_LAB {m} {SHORT[w]} k={k} != locked COUNTS")
                    n_cmp += 1
        checks.append(f"MAIN_LAB == locked COUNTS = PASS: {n_cmp}/{n_cmp} (3 detectors x 3 SMD windows x 91 k); per-frame == locked "
                      f"frame_counts_prefix in {n_frame_checks} detector x frame cases")
        n_cons = 0
        for an in ANALYSES:
            for m in MODELS:
                for w in WINS:
                    c = cell[(an, m, w)]
                    need(np.array_equal(c[:, 0] + c[:, 1] + c[:, 3], kept[(m, w)]), f"conservation TP+FP+IGN {an} {m} {w}")
                    need(np.all(c[:, 0] + c[:, 2] == ngt[(an, w)]), f"conservation TP+FN {an} {m} {w}")
                    n_cons += len(K)
        checks.append(f"conservation = PASS: TP + FP + IGN == kept and TP + FN == scoring boxes in {n_cons}/{n_cons} cells "
                      "(3 analyses x 3 detectors x 3 windows x 91 k)")
        for m in MODELS:
            for w in WINS:
                for k in KS:
                    need(sum(fpo[(m, w, k)]) == counts[(m, w, k)][1], f"FP overlap classes {m} {w} k={k} != #11 FP")
        checks.append("definition 8 = PASS: the three overlap classes sum to the #11-GT FP (3 detectors x 3 windows x k = 25, 65)")
        s79 = {}
        with open(S79_SMDPLUS[0] if S79_SMDPLUS else os.devnull, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                s79[(r["model"], r["window"], int(r["k"]))] = (int(r["plus_TP"]), int(r["plus_FP"]), int(r["plus_FN"]))
        need(S79_SMDPLUS is None or len(s79) == len(MODELS) * len(WINS) * len(KS), "S79 B1 table rows != 18")
        for m in MODELS:
            for w in WINS:
                for k in KS:
                    mine = tuple(int(x) for x in cell[("MAIN_PLUS", m, w)][K.index(k)][:3])
                    if S79_SMDPLUS and mine != s79[(m, SHORT[w], k)]:
                        s79_diff.append(f"{m},{SHORT[w]},{k},S79_TP_FP_FN={s79[(m, SHORT[w], k)]},S106_TP_FP_FN={mine}")
        checks.append(f"MAIN_PLUS vs S79 B1 at k = 25, 65 (18 rows; difference does not stop): {len(s79_diff)} rows differ "
                      "(listed below)")
        d0 = {m: shift[(m, 0)] for m in MODELS}
        worse = [(m, d) for m in MODELS for d in SHIFTS if shift[(m, d)] > d0[m]]
        tie = [(m, d) for m in MODELS for d in SHIFTS if d != 0 and shift[(m, d)] == d0[m]]
        align.append("A-2 (MAIN_PLUS, k = 25, 3 windows merged, SMD-Plus frame index n + d; outside 1..N = no SMD-Plus box):")
        for d in SHIFTS:
            align.append(f"  d = {d:+d}: TP " + "; ".join(f"{m} {shift[(m, d)]}" for m in MODELS) + f"; total {sum(shift[(m, d)] for m in MODELS)}; "
                         "frames without SMD-Plus boxes: " + ", ".join(f"{SHORT[w]} {shift_out.get((w, d), 0)}" for w in WINS))
        align.append(f"A-2 verdict: d = 0 is the maximum for every detector -> {'PASS' if not worse else 'FAIL'}"
                     + (f"; ties with d != 0: {tie}" if tie else "; no tie"))
        need(not worse, f"A-2: d != 0 gives a larger TP than d = 0: {worse}")
        checks.append("A-2 = PASS (d = 0 maximal for each detector" + ("; ties recorded in S106_ALIGN)" if tie else "; no tie)"))
        leak = sorted(p for p in OPENED if any(t in p.lower() for t in BANNED)) + \
            sorted(c for c in SPAWNED if any(t in c.lower() for t in BANNED))
        need(not leak, f"banned path opened {leak}")
        checks.append("audit = PASS: no SMD-Plus TEST / #12b T2 / T3 / 0797 / 1582 / MVI_1479 / MVI_0790 / SeaClips path opened")

        # ---------------- A-3 overlays (frame 51 of each window)
        figs = []
        for w in WINS:
            s = data["frames"][w][0]
            rel = data["win_dirs"][w][0] + "/" + s + ".png"
            src = os.path.join(a.data_root, rel)
            img = png_rgb(_tool_path(src), 640, 360)
            sc, ig = split_plus(plus_frame(plus_gt[w], int(s[1:])), False)
            for b in ig:
                draw_box(img, b, COLORS["plus_ignore"])
            for b in sc:
                draw_box(img, b, COLORS["plus_scoring"])
            for b in data["gt"][(w, s)]:
                draw_box(img, b, COLORS["lab"])
            figs.append((os.path.join(a.fig_dir, f"S106_A3_OVERLAY_{SHORT[w]}_{s}_{rid}.png"), png_bytes(img), rel))
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr, flush=True)
        return 2
    if a.check_only:
        print("CHECK-ONLY (nothing written; no metric printed):\n" + "\n".join("  " + c for c in checks) +
              f"\n  A-3 overlays decoded and drawn in memory: {len(figs)}", flush=True)
        return 0

    # ---------------- outputs
    o = lambda x, e: os.path.join(a.out_dir, f"S106_{x}_{rid}.{e}")  # noqa: E731
    scopes = [(SHORT[w], [w]) for w in WINS] + [("MERGED3", WINS)]
    rows = []
    f1m = {}
    for an in ANALYSES:
        for m in MODELS:
            for sname, ws in scopes:
                for j, k in enumerate(K):
                    tp, fp, fn, ig = (int(sum(cell[(an, m, w)][j][i] for w in ws)) for i in range(4))
                    f1 = frac_f1(tp, fp, fn)
                    if sname == "MERGED3":
                        f1m[(an, k, m)] = f1
                    rows.append([an, m, sname, k, tp, fp, fn, ig, fmt6(None if tp + fp == 0 else Fraction(tp, tp + fp)),
                                 fmt6(None if tp + fn == 0 else Fraction(tp, tp + fn)), fmt6(f1)])
    outs = []

    def wcsv(name, hdr, rr):
        p_ = o(name, "csv")
        with open(p_, "x", newline="", encoding="utf-8") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(hdr)
            wr.writerows(rr)
        outs.append(p_)
    wcsv("PLUS_COUNTS", ["analysis", "detector", "window", "k", "TP", "FP", "FN", "IGN", "P", "R", "F1"], rows)
    fr_ = []
    for m in MODELS:
        for sname, ws in scopes:
            for k in KS:
                v_ = [sum(fpo[(m, w, k)][i] for w in ws) for i in range(3)]
                fr_.append([m, sname, k, sum(v_)] + v_)
    wcsv("FP_OVERLAP", ["detector", "window", "k", "FP_lab", "overlap_plus_scoring_iou050", "overlap_plus_ignore_only_iou050",
                        "no_overlap"], fr_)
    ck = ["frames", "lab_boxes", "plus_scoring", "plus_ignore", "plus_small_scoring", "one_to_one_pairs", "lab_any_overlap_scoring",
          "lab_any_overlap_ignore_only", "plus_scoring_covered_by_any_lab"]
    wcsv("GT_COVERAGE", ["window"] + ck, [[sname] + [sum(cov[w][c] for w in ws) for c in ck] for sname, ws in scopes])
    rr = []
    for an in ANALYSES:
        for k in K:
            rk = competition_ranks({m: f1m[(an, k, m)] for m in MODELS})
            rr += [[an, k, m, fmt6(f1m[(an, k, m)]), rk[m]] for m in MODELS]
    wcsv("RANKS", ["analysis", "k", "detector", "F1_merged3", "rank"], rr)
    p_ = o("ALIGN", "txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join([f"S106 alignment checks ({rid}); not for the manuscript"] + align) + "\n")
    outs.append(p_)
    for fp_, b_, _ in figs:
        with open(fp_, "xb") as f:
            f.write(b_)
    t1 = dt.datetime.now(TZ)
    me = os.path.abspath(__file__)
    cfg = [f"S106 SMD-Plus rescoring of the #11 SMD three windows ({PROGRAM_VERSION}; run {rid}) -- POST HOC, DESCRIPTIVE "
           "(specification written after the S79 results were seen; not a pre-registration)",
           f"started {t0.isoformat(timespec='seconds')}; finished {t1.isoformat(timespec='seconds')} (+08:00)",
           f"program = {me} sha256={sha256(me)}",
           f"python = {sys.version}; interpreter = {sys.executable}; numpy {np.__version__}; scipy {scipy.__version__}; "
           f"platform {platform.platform()}",
           "environment = ~/envs/s79_scratch (S106 D1 = A; d10a_cu130 unchanged)", "random_seed = none (deterministic)",
           f"gate1_card = {GATE1}",
           f"level1_program = mvd_eval.level1 ({L.PROGRAM_VERSION}; copied from the locked #11 program, PORTING.md)",
           f"analysis_config = {a.config} sha256={shas['config']}", f"d10a_gate_card = {a.gate_card} sha256={shas['gate_card']}",
           f"inference_run = {a.run_dir} (LOCKED, seal {SPEC['seal']}; verified by verify_and_load)"] + \
          [f"pred_{m} = {SPEC['pred_files'][m][0]} sha256={SPEC['pred_files'][m][1]} rows={log[f'pred_rows_{m}']}" for m in MODELS] + [
           f"data_root = {a.data_root}; member_list = {a.member_list} sha256={SPEC['member_list_sha256']} "
           f"({log['member_files_verified']} files re-hashed); input_file_hashes sha256={shas['file_hashes']}",
           f"gt_per_window = {log['gt_per_window']}",
           f"counts_baseline = {a.counts} sha256={shas['counts']}",
           f"s79_b1_table = {S79_SMDPLUS}",
           f"ffprobe = {FFPROBE[0]} sha256={FFPROBE[1]}; ffmpeg = {FFMPEG[0]} sha256={FFMPEG[1]} ({FF_VERSION})"] + \
          [f"smdplus_{SHORT[w]} = {os.path.join(a.smdplus_dir, v[0])} sha256={v[1]} structXML_len={v[2]}; avi = {v[4]} sha256={v[5]}"
           for w, v in SMDPLUS.items()] + [
           "--- definitions (Gate 1 card; numbers as there)",
           "1 scope: MVI1451 frames 51-439, MVI1470 51-266, MVI1622 51-309 (864 frames); yolo11n, rtdetr-l, fasterrcnn_r50_fpn_v1; "
           "k = 5..95, tables at k = 25 and 65.",
           "2 frame n (stem fNNNNNN) -> structXML[n-1].",
           "3 SMD-Plus BB [x, y, w, h] (1920x1080) -> (x/3, y/3, (x+w)/3, (y+h)/3) at 640x360, float64; no clipping; no MATLAB 1-px "
           "offset correction (<= 0.33 px at 640). Predictions: locked preprocess_frame (exact dedup, clip A, Decimal score, kmax).",
           "4 scoring = ObjectType not Buoy / Other; ignore = Buoy / Other. Classes observed in range: " +
           "; ".join(f"{SHORT[w]} scoring {classes[w]['scoring']} ignore {classes[w]['ignore']}" for w in WINS),
           "5 MAIN_PLUS: locked greedy_match with the scoring boxes (IoU >= 0.50, one-to-one); an unmatched kept prediction with "
           "IoU >= 0.50 to any ignore box is IGN (ignore boxes not consumed; matched never rewritten), else FP; unmatched scoring "
           "box = FN; F1 = 2TP / (2TP + FP + FN).",
           "6 SIZE8_PLUS: scoring boxes with shortest side x (640/1920) < 8 px become ignore boxes (exact; == 8 stays scoring).",
           "7 MAIN_LAB: #11 GT (no ignore set, IGN = 0) rescored; must equal the locked COUNTS.",
           "8 FP overlap (k = 25, 65): each #11-GT FP -> IoU >= 0.50 with some SMD-Plus scoring box; else with some ignore box; "
           "else neither. Spatial overlap only, not a matching.",
           "9 GT vs GT: per frame locked greedy_match(#11 boxes in file order, SMD-Plus scoring boxes) -> one_to_one_pairs; S79 "
           "'any overlap' counts kept for comparison with the locked IoU rule: lab_any_overlap_scoring (#11 boxes with any scoring "
           "box at IoU >= 0.50), lab_any_overlap_ignore_only, plus_scoring_covered_by_any_lab; plus_small_scoring = scoring boxes "
           "that SIZE8_PLUS turns into ignore boxes.",
           "10 ranks: per analysis x k, merged-3-window F1 (exact Fraction) of the 3 detectors; ties = competition ranking (1, 1, 3).",
           "P = TP / (TP + FP), R = TP / (TP + FN), F1: 6 decimals; NA when the denominator is 0.",
           "A-1 (PI 2026-10-21): PNG frame numbers contiguous 51..N, count = N - 50, N = AVI frame count (ffprobe -count_frames) "
           "= structXML length. A-2 (PI 2026-10-21): STOP only if some d != 0 has a strictly larger TP than d = 0 (per detector); "
           "ties recorded. A-2 is not for the manuscript. A-3: frame 51 of each window; #11 boxes green, SMD-Plus scoring red, "
           "SMD-Plus ignore yellow; PNG decoded by ffmpeg 9.0.1, written by numpy + zlib; lab-only, never uploaded.",
           "--- level-1 self-checks"] + checks + [
           "--- MAIN_PLUS vs S79 B1, rows that differ (model, window, k, S79, S106); S79 is SCRATCH, this run governs:"] + \
          ([f"  {x}" for x in s79_diff] if s79_diff else ["  none"]) + [
           "--- A-3 overlays (RUN figures/, lab-only): " + "; ".join(f"{os.path.basename(x)} <- {r_}" for x, _, r_ in figs),
           f"files opened ({len(OPENED)}; Python / numpy / scipy library files and the {log['member_files_verified']} member files "
           "re-hashed by verify_and_load are not listed):"] + \
          [f"  {p}" for p in sorted(OPENED) if not p.startswith((sys.prefix, sys.base_prefix, "/usr/", "/proc/", "/sys/", "/dev/", "/etc/", a.data_root))] + [
           f"subprocesses ({len(SPAWNED)}):"] + [f"  {c}" for c in SPAWNED] + [
           "no detector run; no LOCKED run, locked program, ANALYSIS_CONFIG, GT, SMD-Plus file or AVI modified; nothing written to "
           "PRISM; SMD-Plus annotations, overlays and per-box data stay in the lab"]
    p_ = o("CONFIG", "txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(cfg) + "\n")
    outs.append(p_)
    p_ = os.path.join(a.out_dir, f"SHA256SUMS_S106_{rid}.txt")
    with open(p_, "x", encoding="utf-8", newline="\n") as f:
        for q in outs:
            f.write(f"{sha256(q)}  {os.path.basename(q)}\n")
        for q, _, _ in figs:
            f.write(f"{sha256(q)}  ../figures/{os.path.basename(q)}\n")
    print(f"OK {len(outs) + 1} tables, {len(figs)} figures; S79 B1 differing rows: {len(s79_diff)}", flush=True)
    return 0


if __name__ == "__main__":
    from mvd_eval.paths import load_config, load_roots
    configure(load_config("smdplus_s106.json"), load_roots())
    sys.exit(main())
