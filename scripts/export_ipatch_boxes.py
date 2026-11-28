#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export the IPATCH V1-V3 box GT (windows RGB11, RGB12, RGB14) from the locked #11 D10A ground truth and verify the
export by reading it back.

The GT is loaded exactly as the locked D10A scoring run loaded it (mvd_eval.level1.verify_and_load: member list and
every member file SHA-checked, YOLO txt -> 640x360 xyxy). Output (data/ipatch_boxes/):
  IPATCH_V1_RGB11_boxes.csv, IPATCH_V2_RGB12_boxes.csv, IPATCH_V3_RGB14_boxes.csv  -- frame, x1, y1, x2, y2 (repr floats)
  IPATCH_frames.csv                                                                 -- window, frame, n_boxes (all frames)
  EXPORT_CHECK.md                                                                   -- read-back result
Read-back: every window's frames, box counts and coordinates (exact float equality, file order) == the locked GT.
Usage (repository root): python -B scripts/export_ipatch_boxes.py
"""
import csv
import datetime as dt
import hashlib
import os
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mvd_eval import level1 as L  # noqa: E402
from mvd_eval.paths import REPO, d10a_spec, load_config, load_roots, under  # noqa: E402

WINS = [("B3_01_IPATCH_RGB11_ANCHOR", "V1", "RGB11"), ("B3_01_IPATCH_RGB12_FORMAL", "V2", "RGB12"), ("B3_01_IPATCH_RGB14_FORMAL", "V3", "RGB14")]
OUT = os.path.join(REPO, "data", "ipatch_boxes")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    cfg, roots = load_config("d10a_level1.json"), load_roots()
    spec = d10a_spec(cfg, roots)
    log = {}
    args = SimpleNamespace(run_dir=under(roots, "project11_root", "04_RUNS/" + cfg["inference_run"]), data_root=roots["d10a_data_root"],
                           member_list=roots["d10a_member_list"], config=under(roots, "project11_root", cfg["config"]),
                           gate_card=under(roots, "project11_root", cfg["gate_card"]))
    data = L.verify_and_load(args, spec, log)
    os.makedirs(OUT, exist_ok=True)
    files = []
    fr_rows = []
    for w, vn, short in WINS:
        p = os.path.join(OUT, f"IPATCH_{vn}_{short}_boxes.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(["frame", "x1", "y1", "x2", "y2"])
            for s in data["frames"][w]:
                for b in data["gt"][(w, s)]:
                    wr.writerow([s] + [repr(float(x)) for x in b])
                fr_rows.append([short, s, len(data["gt"][(w, s)])])
        files.append(p)
    pf = os.path.join(OUT, "IPATCH_frames.csv")
    with open(pf, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["window", "frame", "n_boxes"])
        wr.writerows(fr_rows)
    files.append(pf)
    # ---------------- read back
    res = []
    ok_all = True
    frames_back = {}
    with open(pf, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            frames_back.setdefault(r["window"], []).append((r["frame"], int(r["n_boxes"])))
    for (w, vn, short), p in zip(WINS, files):
        back = {}
        with open(p, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                back.setdefault(r["frame"], []).append(tuple(float(r[c]) for c in ("x1", "y1", "x2", "y2")))
        ref = {s: [tuple(float(x) for x in b) for b in data["gt"][(w, s)]] for s in data["frames"][w]}
        same_frames = [s for s, _ in frames_back[short]] == data["frames"][w]
        same_n = all(n == len(ref[s]) for s, n in frames_back[short])
        same_boxes = all(back.get(s, []) == ref[s] for s in ref) and set(back) <= set(ref)
        nb = sum(len(v) for v in ref.values())
        exp = spec["gt_per_window"][w]
        ok = same_frames and same_n and same_boxes and nb == exp == sum(len(v) for v in back.values())
        ok_all &= ok
        res.append(f"| {vn} | {short} | {len(data['frames'][w])} | {nb} (expected {exp}) | {sum(len(v) for v in back.values())} | "
                   f"{'PASS' if ok else 'FAIL'} |")
    t = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds")
    md = ["# IPATCH box GT export check", "",
          f"- exported {t} (+08:00) by scripts/export_ipatch_boxes.py from the locked #11 D10A ground truth",
          f"- source: D10A inference run {cfg['inference_run']} (seal {spec['seal']}); member list sha256 {spec['member_list_sha256']}; "
          f"{log['member_files_verified']} member files re-hashed by mvd_eval.level1.verify_and_load",
          "- coordinates: 640x360 pixels, xyxy, from YOLO txt exactly as the locked scoring run (mvd_eval.level1.gt_lines_to_xyxy)",
          "- read-back: frames (order), per-frame box counts and every coordinate (exact float equality, file order) compared with "
          "the locked GT", "",
          "| version | window | frames | boxes in locked GT | boxes read back | result |", "|---|---|---|---|---|---|"] + res + [
          "", f"overall: {'PASS' if ok_all else 'FAIL'}", "", "| file | sha256 |", "|---|---|"] + \
         [f"| {os.path.basename(p)} | {sha(p)} |" for p in files]
    with open(os.path.join(OUT, "EXPORT_CHECK.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))
    return 0 if ok_all else 2


if __name__ == "__main__":
    sys.exit(main())
