#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recompute the #11 evaluation outputs from the locked inputs into repro_out/ and compare them cell by cell with the
locked tables; write REPRO_CHECK.md.

Stages (each in its own process: every module installs its own audit hook):
  d10a      mvd_eval.level1   -> six-window COUNTS, PERFRAME          vs RUN_20261016_231348135
  a2        mvd_eval.seaclips -> SeaClips COUNTS, PERFRAME, GATES, DESC vs RUN_20261020_070541793
  s105      mvd_eval.costdist -> Table 8 SUMMARY, PERVIDEO            vs RUN_20261021_125552671
  s106      mvd_eval.smdplus  -> Table 9 (PLUS_COUNTS, FP_OVERLAP, GT_COVERAGE, RANKS, ALIGN, CONFIG self-checks)
                                                                     vs RUN_20261021_144950190
  d1        mvd_eval.crossfit -> D1 SUMMARY, READING, PERUNIT, SIXWIN vs RUN_20261022_092130037
  m1        mvd_eval.seaclips_ci        -> SeaClips CI SUMMARY, STRAT, GAP   vs RUN_20261128_110351176
  m1l2      mvd_eval.seaclips_ci_level2 -> the same three tables recomputed independently (level 2), compared with the
                                           m1 stage output by the module and with the locked tables here (needs m1)
The s105 / d1 / m1 / m1l2 stages read their upstream tables from the locked runs (seal and SHA verified by the modules);
the a2 / d10a stages show that recomputing those upstream tables gives the same cells.
Criterion: integers and strings identical; a numeric cell that differs as a string counts as a tolerance match only if
|difference| <= 5e-7 and both round to the same 6-decimal string. Anything else is a mismatch (exit 1). Nothing is
corrected or adjusted.
Usage (repository root): python -B scripts/reproduce.py [--stages d10a,a2,s105,s106,d1,m1,m1l2] [--python <interpreter>]
"""
import argparse
import csv
import datetime as dt
import glob
import gzip
import hashlib
import io
import json
import os
import platform
import subprocess
import sys

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from mvd_eval.paths import load_config, load_roots, under  # noqa: E402

TZ = dt.timezone(dt.timedelta(hours=8))
OUT = os.path.join(REPO, "repro_out")
TOL = 5e-7

STAGES = {
    "d10a": {"cfg": "d10a_level1.json", "module": "mvd_eval.level1", "run": "scoring_run",
             "args": lambda o: ["--out-dir", o, "--skip-bootstrap"],
             "tables": {"COUNTS": ("D10A_L1_COUNTS_*.csv", ("model", "unit", "k")),
                        "PERFRAME": ("D10A_L1_PERFRAME_*.csv.gz", ("model", "window", "frame_stem", "k"))}},
    "a2": {"cfg": "seaclips_a2.json", "module": "mvd_eval.seaclips", "run": "locked_run",
           "args": lambda o: ["--out-dir", o, "--run-id", "RUN_20261020_070541793"],
           "tables": {"COUNTS": ("A2_COUNTS_*.csv", ("analysis", "detector", "window_id", "k")),
                      "PERFRAME": ("A2_PERFRAME_*.csv.gz", ("analysis", "detector", "window_id", "frame_stem", "k")),
                      "GATES": ("A2_GATES_*.txt", "lines"), "GATES_JSON": ("A2_GATES_*.json", "json"),
                      "DESC": ("A2_DESC_*.csv", ("section", "detector", "k", "key", "item"))}},
    "s105": {"cfg": "costdist_s105.json", "module": "mvd_eval.costdist", "run": "locked_run",
             "args": lambda o: ["--out-dir", o, "--run-id", "RUN_20261021_125552671"],
             "tables": {"SUMMARY": ("A2_COSTDIST_SUMMARY_*.csv", ("detector",)),
                        "PERVIDEO": ("A2_COSTDIST_PERVIDEO_*.csv", ("detector", "split", "video_id"))}},
    "s106": {"cfg": "smdplus_s106.json", "module": "mvd_eval.smdplus", "run": "locked_run",
             "args": lambda o: ["--out-dir", os.path.join(o, "tables"), "--fig-dir", os.path.join(o, "figures"),
                                "--run-id", "RUN_20261021_144950190"],
             "sub": "tables",
             "tables": {"PLUS_COUNTS": ("S106_PLUS_COUNTS_*.csv", ("analysis", "detector", "window", "k")),
                        "FP_OVERLAP": ("S106_FP_OVERLAP_*.csv", ("detector", "window", "k")),
                        "GT_COVERAGE": ("S106_GT_COVERAGE_*.csv", ("window",)),
                        "RANKS": ("S106_RANKS_*.csv", ("analysis", "k", "detector")),
                        "ALIGN": ("S106_ALIGN_*.txt", "lines"),
                        "CONFIG": ("S106_CONFIG_*.txt", "selfchecks")}},
    "d1": {"cfg": "crossfit_d1.json", "module": "mvd_eval.crossfit", "run": "locked_run",
           "args": lambda o: ["--out-dir", o, "--run-id", "RUN_20261022_092130037"],
           "tables": {"SUMMARY": ("D1_SUMMARY_*.csv", ("scheme", "detector")),
                      "READING": ("D1_READING_*.csv", ("detector",)),
                      "PERUNIT": ("D1_PERUNIT_*.csv", ("scheme", "detector", "unit")),
                      "SIXWIN": ("D1_SIXWIN_*.csv", ("scheme", "detector", "unit"))}},
    "m1": {"cfg": "seaclips_ci_m1.json", "module": "mvd_eval.seaclips_ci", "run": "locked_run",
           "args": lambda o: ["--out-dir", o, "--run-id", "RUN_20261128_110351176"],
           "tables": {"SUMMARY": ("SEACLIPS_CI_SUMMARY_*.csv", ("scheme", "detector")),
                      "STRAT": ("SEACLIPS_CI_STRAT_*.csv", ("analysis", "scheme", "detector", "dropped_group")),
                      "GAP": ("SEACLIPS_CI_GAP_*.csv", ("detector",))}},
    "m1l2": {"cfg": "seaclips_ci_m1.json", "module": "mvd_eval.seaclips_ci_level2", "run": "locked_run",
             "args": lambda o: ["--level1-dir", os.path.join(OUT, "m1"), "--run-id", "RUN_20261128_110351176",
                                "--out-dir", os.path.join(o, "level2")],
             "sub": "level2",
             "tables": {"SUMMARY": ("SEACLIPS_CI_L2_SUMMARY_*.csv", ("scheme", "detector")),
                        "STRAT": ("SEACLIPS_CI_L2_STRAT_*.csv", ("analysis", "scheme", "detector", "dropped_group")),
                        "GAP": ("SEACLIPS_CI_L2_GAP_*.csv", ("detector",))}},
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def text_of(p):
    raw = open(p, "rb").read()
    return (gzip.decompress(raw) if p.endswith(".gz") else raw).decode("utf-8")


def num_close(a, b):
    try:
        x, y = float(a), float(b)
    except ValueError:
        return False
    return abs(x - y) <= TOL and f"{x:.6f}" == f"{y:.6f}"


def cmp_cells(ref_rows, new_rows):
    """-> (n_cells, n_tolerance_matches, mismatches list)."""
    n = tol = 0
    bad = []
    for i, (r, q) in enumerate(zip(ref_rows, new_rows)):
        if len(r) != len(q):
            bad.append(f"row {i}: {len(r)} vs {len(q)} cells")
            continue
        for j, (a, b) in enumerate(zip(r, q)):
            n += 1
            if a == b:
                continue
            if num_close(a, b):
                tol += 1
            else:
                bad.append(f"row {i} col {j}")
    return n, tol, bad


def compare(ref_p, new_p, how):
    A, B = text_of(ref_p), text_of(new_p)
    res = {"byte_identical": open(ref_p, "rb").read() == open(new_p, "rb").read(), "text_identical": A == B}
    if how == "json":
        same = json.loads(A) == json.loads(B)
        res.update(rows=1, cells=1, tol=0, bad=[] if same else ["json content differs"], order_identical=True)
        return res
    if how in ("lines", "selfchecks"):
        la, lb = A.split("\n"), B.split("\n")
        if how == "selfchecks":
            pick = lambda ls: ls[ls.index("--- level-1 self-checks"):next(i for i in range(ls.index("--- level-1 self-checks") + 1, len(ls))  # noqa: E731
                                                                         if ls[i].startswith("---"))]
            la, lb = pick(la), pick(lb)
        n, tol, bad = cmp_cells([[x] for x in la], [[x] for x in lb])
        if len(la) != len(lb):
            bad.append(f"line count {len(la)} vs {len(lb)}")
        res.update(rows=len(la), cells=n, tol=tol, bad=bad, order_identical=la == lb)
        return res
    ra, rb = list(csv.reader(io.StringIO(A))), list(csv.reader(io.StringIO(B)))
    bad = [] if ra[0] == rb[0] else ["header differs"]
    ix = [ra[0].index(c) for c in how]
    ka = {tuple(r[i] for i in ix): r for r in ra[1:]}
    kb = {tuple(r[i] for i in ix): r for r in rb[1:]}
    if len(ka) != len(ra) - 1 or len(kb) != len(rb) - 1:
        bad.append("duplicate keys")
    if set(ka) != set(kb):
        bad.append(f"key sets differ ({len(set(ka) - set(kb))} only locked, {len(set(kb) - set(ka))} only reproduced)")
    keys = [k for k in ka if k in kb]
    n, tol, b2 = cmp_cells([ka[k] for k in keys], [kb[k] for k in keys])
    res.update(rows=len(ra) - 1, cells=n, tol=tol, bad=bad + b2, order_identical=ra == rb)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", default=",".join(STAGES))
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--compare-only", action="store_true",
                    help="do not recompute: compare the existing repro_out/ (stage records in repro_out/RUNS.json) and rewrite REPRO_CHECK.md")
    a = ap.parse_args()
    roots = load_roots()
    t0 = dt.datetime.now(TZ)
    os.makedirs(OUT, exist_ok=True)
    rows, runs, failed = [], [], False
    seals = {}
    rec_p = os.path.join(OUT, "RUNS.json")
    recorded = json.load(open(rec_p, encoding="utf-8")) if a.compare_only else {}
    for st in a.stages.split(","):
        S = STAGES[st]
        cfg = load_config(S["cfg"])
        o = os.path.join(OUT, st)
        if a.compare_only:
            rc, b_, e_ = recorded[st]["exit"], recorded[st]["started"], recorded[st]["finished"]
            runs.append((st, S["module"], rc, b_, e_))
            p = subprocess.CompletedProcess([], rc, "", "")
        else:
            if os.path.exists(o):
                raise SystemExit(f"{o} exists; remove it to re-run the stage (outputs are never overwritten)")
            os.makedirs(o)
            if st == "s106":
                os.makedirs(os.path.join(o, "tables"))
                os.makedirs(os.path.join(o, "figures"))
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            t1 = dt.datetime.now(TZ)
            p = subprocess.run([a.python, "-B", "-m", S["module"]] + S["args"](o), cwd=REPO, env=env, capture_output=True, text=True)
            t2 = dt.datetime.now(TZ)
            with open(os.path.join(o, "CONSOLE.log"), "w", encoding="utf-8", newline="\n") as f:
                f.write(p.stdout + "\n--- stderr\n" + p.stderr)
            runs.append((st, S["module"], p.returncode, t1.isoformat(timespec="seconds"), t2.isoformat(timespec="seconds")))
            recorded[st] = {"exit": p.returncode, "started": runs[-1][3], "finished": runs[-1][4]}
            with open(rec_p, "w", encoding="utf-8", newline="\n") as f:
                json.dump(recorded, f, indent=1)
        if p.returncode != 0:
            failed = True
            rows.append((st, "(stage)", "", "", "", "", f"exit {p.returncode}: " + (p.stderr.strip().splitlines() or [""])[-1][:200], "", ""))
            continue
        run_id = cfg[S["run"]] if isinstance(cfg[S["run"]], str) else cfg[S["run"]]["run_id"]
        rdir = under(roots, "project11_root", "04_RUNS/" + run_id)
        for name, (pat, how) in S["tables"].items():
            rel, h = cfg["locked_tables"][name]
            ref = os.path.join(rdir, *rel.split("/"))
            if sha(ref) != h:
                failed = True
                rows.append((st, name, rel, "", "", "", "locked file SHA mismatch", "", ""))
                continue
            got = sorted(glob.glob(os.path.join(o, S.get("sub", ""), pat)))
            if len(got) != 1:
                failed = True
                rows.append((st, name, rel, "", "", "", f"{len(got)} reproduced files match {pat}", "", ""))
                continue
            r = compare(ref, got[0], how)
            failed |= bool(r["bad"])
            rows.append((st, name, rel, r["rows"], r["cells"], len(r["bad"]), "; ".join(r["bad"][:5]), r["tol"],
                         f"bytes {'=' if r['byte_identical'] else '!='}; text {'=' if r['text_identical'] else '!='}; "
                         f"order {'=' if r['order_identical'] else '!='}", h, sha(got[0])))
            seals[run_id] = cfg[S["run"]]["seal"] if isinstance(cfg[S["run"]], dict) else cfg["scoring_run_seal"]
    t3 = dt.datetime.now(TZ)
    ver = subprocess.run([a.python, "-B", "-c", "import sys, numpy, scipy; print(sys.version.split()[0], numpy.__version__, scipy.__version__)"],
                         capture_output=True, text=True).stdout.split()
    head_ref = open(os.path.join(REPO, ".git", "HEAD"), encoding="utf-8").read().strip()
    head = open(os.path.join(REPO, ".git", *head_ref.split(" ", 1)[1].split("/")), encoding="utf-8").read().strip() \
        if head_ref.startswith("ref: ") else head_ref
    md = ["# REPRO_CHECK", "",
          f"- report written {t3.isoformat(timespec='seconds')} (+08:00)" + (" by --compare-only on the recorded stage outputs" if a.compare_only else "")
          + f"; stages ran {runs[0][3]} .. {runs[-1][4]} (+08:00)",
          f"- package commit {head} (code that produced repro_out/)",
          f"- environment: python {ver[0] if ver else '?'}, numpy {ver[1] if len(ver) > 1 else '?'}, scipy {ver[2] if len(ver) > 2 else '?'} "
          f"(stage interpreter); platform {platform.platform()}",
          f"- criterion: integers / strings identical; numeric tolerance |d| <= {TOL:g} with equal 6-decimal strings",
          "- comparison: CSV tables by key columns, cell by cell (row order reported separately); text tables line by line; "
          "GATES json by parsed content; S106 CONFIG: its level-1 self-check section (the rest holds timestamps and paths)",
          f"- overall: {'MISMATCH OR STAGE FAILURE' if failed else 'PASS (0 mismatches)'}", "",
          "| locked run | seal (sha256 of RUN_MANIFEST) |", "|---|---|"] + [f"| {k} | {v} |" for k, v in seals.items()] + [
          "", "| stage | module | exit | started | finished |", "|---|---|---|---|---|"] + \
         [f"| {s} | {m} | {rc} | {b} | {e} |" for s, m, rc, b, e in runs] + [
          "", "| stage | table | locked file (relative to its RUN) | rows | cells | mismatches | detail | tolerance matches | identity |",
          "|---|---|---|---|---|---|---|---|---|"] + [f"| {' | '.join(str(x) for x in r[:9])} |" for r in rows] + [
          "", "| stage | table | locked file sha256 (verified before comparison) | reproduced file sha256 |", "|---|---|---|---|"] + \
         [f"| {r[0]} | {r[1]} | {r[9]} | {r[10]} |" for r in rows if len(r) > 9]
    with open(os.path.join(REPO, "REPRO_CHECK.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
