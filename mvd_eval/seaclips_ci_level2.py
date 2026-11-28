#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SeaClips CI, LEVEL 2: independent recomputation of the three level-1 tables -- package copy of the locked program
seaclips_ci_level2.py (see PORTING.md).

Does not import or open mvd_eval/seaclips_ci.py. Recomputes the level-1 definitions with a different implementation:
- values parsed with fractions.Fraction;
- medians from Python sorted lists, held as Fractions;
- readings compared as Fractions;
- resamples built as Python lists;
- printing by exact Fraction arithmetic and round() (half-to-even).
Shared with level 1, because the specification fixes them: the numpy.random.default_rng index draws and
numpy.quantile(method="linear"). It then compares its tables cell by cell with the level-1 tables.

Inputs as for level 1 (configs/local_paths.json keys seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir, default
<project11_root>/04_RUNS/<RUN_ID>; seals verified when the manifest is present).
Usage (repository root), after a level-1 run:
  python -B -m mvd_eval.seaclips_ci_level2 --level1-dir <dir with the level-1 tables> --run-id <label of the level-1 run>
      --out-dir <empty directory>
Exit 0 = all three tables identical; 1 = mismatches (listed); 2 = STOP (input / level-1 file problem; nothing written);
3 = stray write.
"""
import sys
sys.dont_write_bytecode = True

import os  # noqa: E402

_OPEN_W = []
_OPEN_ALL = []


def _hook(event, args):
    if event != "open" or not isinstance(args[0], (str, bytes)):
        return
    path = os.path.abspath(os.fsdecode(args[0]))
    _OPEN_ALL.append(path)
    m, fl = args[1], args[2]
    w = (isinstance(m, str) and ("w" in m or "a" in m or "x" in m or "+" in m)) or \
        (isinstance(fl, int) and (fl & os.O_WRONLY or fl & os.O_RDWR or fl & os.O_CREAT or fl & os.O_APPEND))
    if w:
        _OPEN_W.append(path)


sys.addaudithook(_hook)

import argparse  # noqa: E402
import csv  # noqa: E402
import datetime  # noqa: E402
import glob  # noqa: E402
import hashlib  # noqa: E402
import platform  # noqa: E402
from fractions import Fraction  # noqa: E402

import numpy  # noqa: E402

VERSION = "seaclips_ci_level2 v1 (PAPER11 SeaClips CI, level 2; SEACLIPS_CI_SPEC_v1)"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

D1_RUN_ID, A2_RUN_ID = "RUN_20261022_092130037", "RUN_20261021_125552671"
PERUNIT = ("tables/D1_PERUNIT_RUN_20261022_092130037.csv",
           "a629b903ae0a66eda04eb43df6b1416986be508569d549e9aa0ee90a74b0393a")
PERVIDEO = ("tables/A2_COSTDIST_PERVIDEO_RUN_20261021_125552671.csv",
            "2e58560a5626a75104f996f9b9d0e4ca08912907cc65323d901ec06dcc6295cd")
SEALS = {"d1": "2e0c26f10d0b6ea12012066c8aa75e571445d74e19f0a02c9c89a2197c88e13c",
         "a2": "a15e2398144c9e2eebc77d529046824640b67f2069d51be304b2385550c97b56"}
LEVEL1_PROGRAM = "mvd_eval/seaclips_ci.py"

SPLITS = ("H2", "I4", "I4_on_H2E", "H2buf15")
DETS = ("yolo11n", "rtdetr-l", "fasterrcnn_r50_fpn_v1")
CAMS = ("Axis", "FLIR", "e-CAM")
NBOOT = 10000
SEEDS = {"main": 20261127, "strat": 20261128, "gap": 20261129}
PROBS = [0.025, 0.975]
MILLION = 10 ** 6

STATNAMES = ("med_Dv", "med_dv", "med_AB", "med_BA", "p_pos", "p_neg")
TRIPLES = []
for _s in STATNAMES:
    TRIPLES += [_s, _s + "_lo", _s + "_hi"]
H_SUMMARY = ["scheme", "detector", "n"] + TRIPLES + ["reading", "freq_R1", "freq_R2", "freq_R3"]
H_STRAT = (["analysis", "scheme", "detector", "dropped_group", "n", "n_Axis", "n_FLIR", "n_e-CAM"] + TRIPLES
           + ["reading", "n_lt20", "freq_R1", "freq_R2", "freq_R3"])
H_GAP = ["detector", "n", "cost_median", "cost_median_lo", "cost_median_hi", "p_cost_gt010", "p_cost_gt010_lo",
         "p_cost_gt010_hi"]


class Halt(Exception):
    pass


def digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def to_micro(text):
    """6-decimal string -> int micro-units via Fraction; format checked by partition."""
    body = text[1:] if text.startswith("-") else text
    whole, dot, frac = body.partition(".")
    if dot != "." or len(frac) != 6 or not whole.isdigit() or not frac.isdigit() or not whole.isascii():
        raise Halt(f"not a 6-decimal value: {text!r}")
    v = Fraction(text) * MILLION
    if v.denominator != 1:
        raise Halt(f"not integral in micro-units: {text!r}")
    return int(v)


def print6(value):
    """exact Fraction value (in units, not micro) -> 6-decimal string; round() on a Fraction is half-to-even."""
    k = round(value * MILLION)
    if k == 0:
        return "0.000000"
    sign = "-" if k < 0 else ""
    k = abs(k)
    return f"{sign}{k // MILLION}.{str(k % MILLION).zfill(6)}"


def median_fr(values):
    s = sorted(values)
    n = len(s)
    if n % 2:
        return Fraction(s[n // 2])
    return Fraction(s[n // 2 - 1] + s[n // 2], 2)


def reading_of(sample):
    """sample = list of (Dv, dv, AB, BA) micro tuples. R1 / R2 / R3 (no NC rule)."""
    n = len(sample)
    mdv = median_fr([t[0] for t in sample])
    mab = median_fr([t[2] for t in sample])
    mba = median_fr([t[3] for t in sample])
    pos = sum(1 for t in sample if t[0] > 0)
    if mdv >= Fraction(MILLION, 100) and 3 * pos >= 2 * n and mab > 0 and mba > 0:
        return "R1"
    if mdv <= 0 and 3 * pos <= n and mab <= 0 and mba <= 0:
        return "R2"
    return "R3"


def summarize(sample):
    n = len(sample)
    return {"med_Dv": median_fr([t[0] for t in sample]), "med_dv": median_fr([t[1] for t in sample]),
            "med_AB": median_fr([t[2] for t in sample]), "med_BA": median_fr([t[3] for t in sample]),
            "c_pos": sum(1 for t in sample if t[0] > 0), "c_neg": sum(1 for t in sample if t[0] < 0), "n": n}


def interval(floats):
    q = numpy.quantile(numpy.array(floats, dtype=numpy.float64), PROBS, method="linear")
    return Fraction(float(q[0])), Fraction(float(q[1]))


def stat_cells(orig, boots):
    n = orig["n"]
    cells = []
    for key in ("med_Dv", "med_dv", "med_AB", "med_BA"):
        lo, hi = interval([float(b[key]) for b in boots])  # micro-unit medians (half-integers, exact in float)
        cells += [print6(orig[key] / MILLION), print6(lo / MILLION), print6(hi / MILLION)]
    for key in ("c_pos", "c_neg"):
        lo, hi = interval([float(b[key]) for b in boots])
        cells += [print6(Fraction(orig[key], n)), print6(lo / n), print6(hi / n)]
    return cells


def freq(samples):
    counts = {"R1": 0, "R2": 0, "R3": 0}
    for smp in samples:
        counts[reading_of(smp)] += 1
    return [print6(Fraction(counts[r], NBOOT)) for r in ("R1", "R2", "R3")]


def load_inputs(d1_dir, a2_dir):
    for base, (rel, want) in ((d1_dir, PERUNIT), (a2_dir, PERVIDEO)):
        if digest(os.path.join(base, rel)) != want:
            raise Halt(f"{rel} sha256 differs from {want}")
    for base, seal in ((d1_dir, SEALS["d1"]), (a2_dir, SEALS["a2"])):
        man = os.path.join(base, "RUN_MANIFEST.sha256")
        if os.path.exists(man) and digest(man) != seal:
            raise Halt(f"{base} RUN_MANIFEST sha256 != seal {seal}")
    d1 = {}
    with open(os.path.join(d1_dir, PERUNIT[0]), encoding="utf-8-sig", newline="") as fh:
        for rec in csv.DictReader(fh):
            if rec["set"] != "C":
                continue
            key = (rec["scheme"], rec["detector"])
            d1.setdefault(key, []).append((rec["unit"], rec["camera_group"],
                                           (to_micro(rec["Delta_v"]), to_micro(rec["delta_v"]),
                                            to_micro(rec["Delta_AB"]), to_micro(rec["Delta_BA"]))))
    if set(d1) != {(s, d) for s in SPLITS for d in DETS}:
        raise Halt("PERUNIT set C groups differ from 4 x 3")
    for key in d1:
        d1[key].sort(key=lambda r: r[0])
        if len({r[0] for r in d1[key]}) != len(d1[key]):
            raise Halt(f"duplicate unit in {key}")
    gap = {}
    with open(os.path.join(a2_dir, PERVIDEO[0]), encoding="utf-8-sig", newline="") as fh:
        for rec in csv.DictReader(fh):
            if rec["cost"] == "NA":
                continue
            # ruling A5: order key (video_name, split); video_name alone repeats across splits
            gap.setdefault(rec["detector"], []).append(((rec["video_name"], rec["split"]), to_micro(rec["cost"])))
    if set(gap) != set(DETS):
        raise Halt("PERVIDEO detectors differ")
    for d in gap:
        gap[d].sort(key=lambda r: r[0])
        if len({r[0] for r in gap[d]}) != len(gap[d]):
            raise Halt(f"duplicate (video_name, split) for {d}")
    return d1, gap


def compute(d1, gap):
    t_sum, t_strat, t_gap = [], [], []
    g_main = numpy.random.default_rng(SEEDS["main"])
    for s in SPLITS:
        for d in DETS:
            vals = [r[2] for r in d1[(s, d)]]
            n = len(vals)
            draws = g_main.integers(0, n, size=(NBOOT, n))
            samples = [[vals[j] for j in row] for row in draws.tolist()]
            orig = summarize(vals)
            rd = "NC" if n < 20 else reading_of(vals)
            t_sum.append([s, d, str(n)] + stat_cells(orig, [summarize(x) for x in samples]) + [rd] + freq(samples))
    g_strat = numpy.random.default_rng(SEEDS["strat"])
    for s in SPLITS:
        for d in DETS:
            rows = d1[(s, d)]
            n = len(rows)
            by_cam = {}
            for r in rows:  # rows already in unit order
                by_cam.setdefault(r[1], []).append(r[2])
            samples = [[] for _ in range(NBOOT)]
            for cam in sorted(by_cam):
                vals_c = by_cam[cam]
                draws = g_strat.integers(0, len(vals_c), size=(NBOOT, len(vals_c))).tolist()
                for b in range(NBOOT):
                    samples[b].extend(vals_c[j] for j in draws[b])
            vals = [r[2] for r in rows]
            orig = summarize(vals)
            rd = "NC" if n < 20 else reading_of(vals)
            counts = [str(len(by_cam.get(c, []))) for c in CAMS]
            t_strat.append(["STRAT", s, d, "NA", str(n)] + counts + stat_cells(orig, [summarize(x) for x in samples])
                           + [rd, "NA"] + freq(samples))
    for s in SPLITS:
        for d in DETS:
            rows = d1[(s, d)]
            for cam in sorted({r[1] for r in rows}):
                kept = [r for r in rows if r[1] != cam]
                n = len(kept)
                counts = [str(sum(1 for r in kept if r[1] == c)) for c in CAMS]
                vals = [r[2] for r in kept]
                o = summarize(vals)
                cells = []
                for key in ("med_Dv", "med_dv", "med_AB", "med_BA"):
                    cells += [print6(o[key] / MILLION), "NA", "NA"]
                cells += [print6(Fraction(o["c_pos"], n)), "NA", "NA", print6(Fraction(o["c_neg"], n)), "NA", "NA"]
                t_strat.append(["LOGO", s, d, cam, str(n)] + counts + cells
                               + [reading_of(vals), "Y" if n < 20 else "N", "NA", "NA", "NA"])
    g_gap = numpy.random.default_rng(SEEDS["gap"])
    for d in DETS:
        costs = [r[1] for r in gap[d]]
        n = len(costs)
        draws = g_gap.integers(0, n, size=(NBOOT, n)).tolist()
        meds, gts = [], []
        for row in draws:
            smp = [costs[j] for j in row]
            meds.append(float(median_fr(smp)))
            gts.append(float(sum(1 for c in smp if c > 100000)))
        lo_m, hi_m = interval(meds)
        lo_g, hi_g = interval(gts)
        t_gap.append([d, str(n), print6(median_fr(costs) / MILLION), print6(lo_m / MILLION), print6(hi_m / MILLION),
                      print6(Fraction(sum(1 for c in costs if c > 100000), n)), print6(lo_g / n), print6(hi_g / n)])
    return t_sum, t_strat, t_gap


def save(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        wr = csv.writer(fh, lineterminator="\n")
        wr.writerow(header)
        for r in rows:
            wr.writerow(r)


def level1_table(tables_dir, run_id, kind):
    found = sorted(glob.glob(os.path.join(tables_dir, f"SEACLIPS_CI_{kind}_{run_id}_*.csv")))
    if len(found) != 1:
        raise Halt(f"expected one level-1 {kind} table, found {len(found)}")
    with open(found[0], encoding="utf-8", newline="") as fh:
        return found[0], list(csv.reader(fh))


def input_dirs():
    """configs/local_paths.json keys seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir, else <project11_root>/04_RUNS/<RUN_ID>."""
    sys.path.insert(0, REPO)
    from mvd_eval.paths import load_roots, under
    roots = load_roots()
    d1 = roots.get("seaclips_ci_d1_run_dir") or under(roots, "project11_root", "04_RUNS/" + D1_RUN_ID)
    a2 = roots.get("seaclips_ci_a2_run_dir") or under(roots, "project11_root", "04_RUNS/" + A2_RUN_ID)
    if not d1 or not a2:
        raise Halt("input directories not configured (seaclips_ci_d1_run_dir / seaclips_ci_a2_run_dir or project11_root)")
    return os.path.abspath(d1), os.path.abspath(a2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level1-dir", required=True, help="directory holding the level-1 SEACLIPS_CI_<kind>_<run-id>_*.csv")
    ap.add_argument("--run-id", required=True, help="label of the level-1 run (as in its file names)")
    ap.add_argument("--out-dir", required=True, help="output directory (must not exist; created)")
    args = ap.parse_args()
    started = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    plat = platform.platform()
    tables = os.path.abspath(args.level1_dir)
    outdir = os.path.abspath(args.out_dir)
    try:
        l1 = {k: level1_table(tables, args.run_id, k) for k in ("SUMMARY", "STRAT", "GAP")}
        d1_dir, a2_dir = input_dirs()
        d1, gap = load_inputs(d1_dir, a2_dir)
        mine = dict(zip(("SUMMARY", "STRAT", "GAP"), compute(d1, gap)))
        heads = {"SUMMARY": H_SUMMARY, "STRAT": H_STRAT, "GAP": H_GAP}
        if os.path.exists(outdir):
            raise Halt(f"{outdir} exists")
    except Halt as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2
    os.mkdir(outdir)
    ts = started.strftime("%Y%m%dT%H%M%S")
    report = [f"{VERSION}; package mvd_eval; level-1 label {args.run_id}; started {started.isoformat(timespec='seconds')} (+08:00)",
              f"command = python -B -m mvd_eval.seaclips_ci_level2 {' '.join(sys.argv[1:])} (repository root)",
              f"program sha256 = {digest(os.path.abspath(__file__))} (package copy of the locked seaclips_ci_level2.py "
              f"75e99757fe79aa683f3137f9663f07019a0f6e106b012ed57393f98f8e791a42; edits listed in PORTING.md)",
              f"python {sys.version.split()[0]}; numpy {numpy.__version__}; {plat}",
              f"inputs: {D1_RUN_ID}/{PERUNIT[0]} sha256 {PERUNIT[1]}; {A2_RUN_ID}/{PERVIDEO[0]} sha256 {PERVIDEO[1]}; "
              f"seals {'verified' if all(os.path.exists(os.path.join(x, 'RUN_MANIFEST.sha256')) for x in (d1_dir, a2_dir)) else 'not checked (no run manifest present)'}",
              f"seeds {SEEDS}; B = {NBOOT}; numpy.quantile(method='linear') at {PROBS}",
              "independence: level-1 program not imported or opened (audited below); Fraction medians / readings / "
              "printing; list-based resamples", "--- comparison with level 1 (cell by cell, printed strings)"]
    total_cells, total_bad = 0, 0
    written = []
    for kind in ("SUMMARY", "STRAT", "GAP"):
        path = os.path.join(outdir, f"SEACLIPS_CI_L2_{kind}_{args.run_id}_{ts}.csv")
        save(path, heads[kind], mine[kind])
        written.append(path)
        l1path, l1rows = l1[kind]
        mine_rows = [heads[kind]] + mine[kind]
        bad = []
        if len(l1rows) != len(mine_rows):
            bad.append(f"row count level 1 {len(l1rows)} vs level 2 {len(mine_rows)}")
        for i, (a, b) in enumerate(zip(l1rows, mine_rows)):
            if len(a) != len(b):
                bad.append(f"row {i}: {len(a)} vs {len(b)} columns")
                continue
            for j, (x, y) in enumerate(zip(a, b)):
                total_cells += 1
                if x != y:
                    bad.append(f"row {i} col {heads[kind][j]}: level 1 {x} vs level 2 {y}")
        total_bad += len(bad)
        report.append(f"{kind}: level 1 {os.path.basename(l1path)} sha256 {digest(l1path)}; level 2 "
                      f"{os.path.basename(path)} sha256 {digest(path)}; "
                      f"{'IDENTICAL' if not bad else str(len(bad)) + ' MISMATCHES'}")
        report += ["  " + x for x in bad[:200]]
    report.append(f"total: {total_cells} cells compared (incl. headers), {total_bad} mismatches -> "
                  f"{'PASS (identical at 6 decimals)' if total_bad == 0 else 'FAIL'}")
    l1prog = os.path.join(REPO, LEVEL1_PROGRAM)
    in_inputs = sorted({p for p in _OPEN_ALL if any(p.startswith(x + os.sep) for x in (d1_dir, a2_dir))})
    report.append(f"audit: level-1 program opened = {'YES' if l1prog in _OPEN_ALL else 'NO'}; "
                  f"files opened in the input directories: " + ", ".join(os.path.basename(p) for p in in_inputs))
    stray = [p for p in _OPEN_W if p != "/dev/null" and os.path.dirname(p) != outdir]
    report.append(f"write check before this report (only --out-dir): {'PASS' if not stray else stray}")
    rep_path = os.path.join(outdir, f"SEACLIPS_CI_L2_COMPARE_{args.run_id}_{ts}.txt")
    with open(rep_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(report) + "\n")
    written.append(rep_path)
    with open(os.path.join(outdir, f"SHA256SUMS_SEACLIPS_CI_L2_{args.run_id}_{ts}.txt"), "w", encoding="utf-8",
              newline="\n") as fh:
        for p in written:
            fh.write(f"{digest(p)}  {os.path.basename(p)}\n")
    print("\n".join(report))
    stray = [p for p in _OPEN_W if p != "/dev/null" and os.path.dirname(p) != outdir]
    if l1prog in _OPEN_ALL:
        print("FAIL: level-1 program was opened", file=sys.stderr)
        return 1
    if stray:
        print(f"WRITE CHECK FAIL: {stray}", file=sys.stderr)
        return 3
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
