# ported from #11 02_CODE/python/tests/make_synthetic_d10a.py (sha256 c4eb9699603b3f970f40a818382172c0bbdc9ce9c9767341c0f426cfa8074326); imports point at mvd_eval (PORTING.md)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_synthetic_d10a.py -- builds a fully SYNTHETIC D10=A input tree for testing
d10a_level1_analysis.py (S35). No real image, GT or prediction is read or copied.

Design (W x H = 100 x 50 for every frame; one GT box per frame at pixel [40,15,60,35]):
  TP box  = the GT box, score 0.97      FP box = [5,5,15,15], score f (per window/model)
  model A (yolo11n):   RGB11 f.10 | RGB12 f.30 (+clip/area0/postclip-dup cases) | RGB14 no TP, FP .20
                       MVI1451 f.50 (+exact duplicate TP row) | MVI1470 TP + 3 FP .99/.98/.99 | MVI1622 f.70
  model B (rtdetr-l):  RGB11 f.10 | RGB12 f.12 | RGB14 no TP, FP .20 | MVI1451 f.14 | MVI1470 as A | MVI1622 f.60
  model C (frcnn):     RGB11 no prediction at all | RGB12 f.20 | RGB14 TP + FP exactly "0.25"
                       MVI1451 f.40 | MVI1470 TP only | MVI1622 f.80
Expected (hand-derived, see test_d10a_level1.py): P1 qualifies A,B (not C) -> PASS;
P2 qualifies A,C (B fails A4 leave-one-out) -> PASS; t* undefined: A RGB14, B RGB14, C RGB11.
"""
import hashlib
import json
import os
import struct
import zlib

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mvd_eval import level1 as L1  # noqa: E402

W, H = 100, 50
NFR = {"B3_01_IPATCH_RGB11_ANCHOR": 5, "B3_01_IPATCH_RGB12_FORMAL": 6, "B3_01_IPATCH_RGB14_FORMAL": 6,
       "B3_01b_SMD_MVI1451_VIS_HAZE": 7, "B3_01b_SMD_MVI1470_VIS": 4, "B3_01b_SMD_MVI1622_VIS": 5}
PREFIX = "X:\\SYN_ROOT\\"
TP = ("40.0", "15.0", "60.0", "35.0")
FPB = ("5.0", "5.0", "15.0", "15.0")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def png_bytes(w, h, seed):
    raw = b"".join(b"\x00" + bytes([(seed * 37 + y) % 256]) * w for y in range(h))  # grayscale, unique per frame
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def scenario(model, win, i):
    """Prediction rows (x1,y1,x2,y2,score) for frame i, in file order."""
    A, B, C = "yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1"
    s = L1.SHORT[win]
    rows = []
    fp = {A: {"RGB11": "0.10", "RGB12": "0.30", "MVI1451": "0.50", "MVI1622": "0.70"},
          B: {"RGB11": "0.10", "RGB12": "0.12", "MVI1451": "0.14", "MVI1622": "0.60"},
          C: {"RGB12": "0.20", "MVI1451": "0.40", "MVI1622": "0.80"}}[model]
    if model == C and s == "RGB11":
        return []
    if s == "RGB14" and model in (A, B):
        return [FPB + ("0.20",)]
    rows.append(TP + ("0.97",))
    if s == "MVI1470":
        if model in (A, B):
            rows += [FPB + ("0.99",), ("70.0", "5.0", "80.0", "15.0", "0.98"), ("5.0", "30.0", "15.0", "40.0", "0.99")]
        return rows
    if s == "RGB14" and model == C:
        rows.append(FPB + ("0.25",))
        return rows
    rows.append(FPB + (fp[s],))
    if model == A and s == "RGB12" and i == 0:
        rows += [("90.0", "40.0", "110.0", "60.0", "0.30"),    # clipped, kept
                 ("90.0", "40.0", "101.0", "51.0", "0.30"),    # clips to the same box -> post-clip duplicate (kept)
                 ("105.0", "10.0", "120.0", "20.0", "0.5"),    # fully outside -> area 0 by clipping (removed)
                 ("20.0", "20.0", "20.0", "30.0", "0.5")]      # zero width originally (removed)
    if model == A and s == "MVI1451" and i == 0:
        rows.append(TP + ("0.97",))                            # exact duplicate row (removed by A8)
    return rows


def build(root, mutate=None):
    """Create the synthetic tree under root. Returns (paths, spec). mutate: optional str for STOP tests."""
    data_root = os.path.join(root, "data")
    run_dir = os.path.join(root, "run")
    os.makedirs(os.path.join(run_dir, "raw"), exist_ok=True)
    members, windows_cfg = [], []
    gt_per_window = {}
    img_rel = {}
    seed = 0
    for wid in L1.WIN_IDS:
        img_d = f"SYN\\{wid}\\images"; gt_d = f"SYN\\{wid}\\labels"
        os.makedirs(os.path.join(data_root, img_d.replace("\\", "/")), exist_ok=True)
        os.makedirs(os.path.join(data_root, gt_d.replace("\\", "/")), exist_ok=True)
        windows_cfg.append({"window_id": wid, "images_dir_win": PREFIX + img_d, "gt_labels_dir_win": PREFIX + gt_d})
        gt_per_window[wid] = NFR[wid]
        for i in range(NFR[wid]):
            stem = f"f{i + 1:06d}"
            seed += 1
            ip = f"{img_d}\\{stem}.png"; gp = f"{gt_d}\\{stem}.txt"
            ww = W - 1 if (mutate == "png_size" and seed == 1) else W
            open(os.path.join(data_root, ip.replace("\\", "/")), "wb").write(png_bytes(ww, H, seed))
            open(os.path.join(data_root, gp.replace("\\", "/")), "w", newline="\n").write("0 0.5 0.5 0.2 0.4\n")
            members += [ip, gp]
            img_rel[(wid, stem)] = ip
    ml = os.path.join(root, "INPUT_MEMBER_LIST.txt")
    with open(ml, "w", encoding="utf-8", newline="\r\n") as f:
        for p in members:
            f.write(f"{p}  {sha(os.path.join(data_root, p.replace(chr(92), '/')))}\n")
    pred_files, frames_files = {}, {}
    for m in L1.MODELS:
        pp = f"raw/PRED_{m}_synthetic.csv"; fp_ = f"raw/FRAMES_{m}_synthetic.csv"
        hdr = "model_id,window_id,frame_stem,image_file,image_w,image_h,x1,y1,x2,y2,score,class_index,class_name\n"
        lines, flines = [hdr], ["model_id,window_id,frame_stem,image_file,image_sha256,image_w,image_h,n_boxes,n_all_class_dets\n"]
        for wid in L1.WIN_IDS:
            for i in range(NFR[wid]):
                stem = f"f{i + 1:06d}"
                rows = scenario(m, wid, i)
                for r in rows:
                    lines.append(f"{m},{wid},{stem},{img_rel[(wid, stem)]},{W},{H},{r[0]},{r[1]},{r[2]},{r[3]},{r[4]},8,boat\n")
                flines.append(f"{m},{wid},{stem},{img_rel[(wid, stem)]},NA,{W},{H},{len(rows)},NA\n")
        open(os.path.join(run_dir, pp), "w", newline="").write("".join(lines))
        open(os.path.join(run_dir, fp_), "w", newline="").write("".join(flines))
        pred_files[m] = (pp, sha(os.path.join(run_dir, pp)))
        frames_files[m] = (fp_, sha(os.path.join(run_dir, fp_)))
    json.dump({"input": {"windows": windows_cfg}}, open(os.path.join(run_dir, "CONFIG_SNAPSHOT.json"), "w", encoding="utf-8"))
    man = os.path.join(run_dir, "RUN_MANIFEST.sha256")
    with open(man, "wb") as f:
        body = "".join(f"{h}\t{p.replace('/', chr(92))}\r\n" for p, h in list(pred_files.values()) + list(frames_files.values()))
        f.write(b"\xef\xbb\xbf" + body.encode("utf-8"))
    seal = sha(man)
    open(os.path.join(run_dir, "RUN_SEAL.txt"), "w", newline="\r\n").write(f"ManifestSHA256={seal}\n")
    cfg = os.path.join(root, "SYN_CONFIG.md"); open(cfg, "w").write("synthetic config\n")
    gate = os.path.join(root, "SYN_GATE.md"); open(gate, "w").write("synthetic gate card\n")
    spec = {"config_sha256": sha(cfg), "gate_sha256": sha(gate), "seal": seal, "member_list_sha256": sha(ml),
            "pred_files": pred_files, "frames_files": frames_files, "frames_total": sum(NFR.values()),
            "gt_total": sum(NFR.values()), "gt_per_window": gt_per_window, "win_prefix": PREFIX}
    paths = {"run_dir": run_dir, "data_root": data_root, "member_list": ml, "config": cfg, "gate_card": gate}
    return paths, spec


if __name__ == "__main__":
    import tempfile
    d = tempfile.mkdtemp(prefix="d10a_syn_")
    p, s = build(d)
    print(json.dumps({"paths": p, "spec_keys": sorted(s)}, indent=1))
