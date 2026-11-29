# mvd_eval — evaluation package for a maritime video object-detection study

`mvd_eval` recomputes the evaluation results of the study *Confidence Thresholds for Object Detection in Changing
Scenes: Video-Specific Optimal Operating Points and Within-Video Temporal Evaluation in Maritime Video* from its locked
detector-prediction files and locked intermediate tables, compares every recomputed table cell by cell with the locked
outputs of the study, and regenerates Figures 4–6 from the included aggregate tables.

## What the package covers

- **Scoring onwards**: per-frame greedy one-to-one matching at IoU 0.50 (exact de-duplication of predictions, clipping
  to the frame, removal of zero-area boxes, exact decimal confidence thresholds k = 5..95), confidence-threshold sweep,
  per-video and per-window F1-maximising threshold t\*, pooled threshold, ignore regions, in-sample gap, cross-segment
  evaluation and the post hoc SeaClips bootstrap intervals.
- **Not covered**: detector inference. Reproduction starts from the locked prediction files and locked tables of the
  study, which are read in place (read-only) and are not distributed with this package.
- `TABLE_MAP.md` lists every figure, table and supplementary item of the manuscript, the analysis behind it and its
  status in this package.
- [Recorded inference environment and checkpoint identifiers](INFERENCE_ENVIRONMENT.md) gives the model versions,
  preprocessing and checkpoint digests. Download model weights from their upstream providers.
- The companion Supplementary Materials use sections S1–S4 in one file. The retained tables keep their original
  identifiers. See the [CSV crosswalk](TABLE_MAP.md#csv-crosswalk) for machine-readable counterparts.


| analysis | module | recomputed and compared by `scripts/reproduce.py` (stage) |
|---|---|---|
| exploratory windows: matching, counts and threshold sweep | `mvd_eval.level1` | per-frame and per-window counts (d10a) |
| SeaClips: video-level hypothesis tests and descriptive analyses | `mvd_eval.seaclips` | counts, per-frame counts, decisions, descriptive table (a2) |
| SeaClips: in-sample gap between per-video and pooled thresholds | `mvd_eval.costdist` | summary and per-video table (s105) |
| SMD: detection target and scoring rule comparison (SMD-Plus rescoring) | `mvd_eval.smdplus` | counts, ranks, coverage, alignment checks (s106) |
| SeaClips and exploratory windows: cross-segment evaluation | `mvd_eval.crossfit` | summary, reading, per-unit and window tables (d1) |
| SeaClips: post hoc bootstrap intervals (video-level, camera-stratified, leave-one-camera-group-out) | `mvd_eval.seaclips_ci` (level 1), `mvd_eval.seaclips_ci_level2` (independent level 2) | SUMMARY, STRAT, GAP tables (m1, m1l2) |

The modules are copies of the programs that produced the locked results; the only edits (paths, configuration wiring,
input checks, removal of internal bookkeeping) are listed in `PORTING.md`. No computation was changed.

## Verification levels

The package distinguishes five levels of verification. Each statement in this repository refers to one of them.

| level | what it shows | how | in this package |
|---|---|---|---|
| 1. synthetic tests | the code paths behave as specified on small generated data | `python -B -m unittest discover -s tests` | all modules; no real data needed |
| 2. fixed-input recomputation | the package recomputes the locked tables from the locked inputs, cell by cell | `python -B scripts/reproduce.py` (licence holders; `REPRO_CHECK.md` is the record) | stages d10a, a2, s105, s106, d1, m1, m1l2 |
| 3. cross-environment scoring | an independent implementation in a different environment gives the same scores from the same frozen predictions | separate study record (thermal windows, manuscript Section 3.7) | not part of this package |
| 4. figure regeneration | Figures 4–6 are redrawn from the published aggregate tables and the drawn values equal the study's plot values | `scripts/plots/` (needs matplotlib) | Figures 4, 5, 6 |
| 5. end-to-end inference | detector inference on the original videos reproduces the predictions | — | **not covered** |

## Install

Python 3.12 with the pinned dependencies of `pyproject.toml`:

```
python -m venv .venv
.venv/bin/pip install numpy==2.5.4 scipy==1.18.1
.venv/bin/pip install matplotlib==3.11.2      # only for scripts/plots/
```

The SMD-Plus rescoring additionally calls an external `ffprobe` / `ffmpeg` (9.0.1 build; SHA-256 in
`configs/smdplus_s106.json`) for the frame-count alignment check.

## What a reviewer can do without the data

1. Install as above.
2. Run the synthetic tests, which use generated data only:
   `python -B -m unittest discover -s tests`
3. Regenerate Figures 4–6 from the aggregate tables shipped in `data/aggregates/` (see "Figure regeneration").
4. Read `REPRO_CHECK.md`: the record of the last full recomputation (inputs verified by SHA-256 before use; every
   recomputed table compared cell by cell with the locked table; number of mismatches per table).
5. Read the code: matching and counting in `mvd_eval/level1.py` (`preprocess_frame`, `greedy_match`,
   `frame_counts_prefix`), threshold selection in `tstar`, the cross-segment estimators in `mvd_eval/crossfit.py`, the
   bootstrap intervals in `mvd_eval/seaclips_ci.py` (`build_tables`) and its independent check
   `mvd_eval/seaclips_ci_level2.py` (`compute`).

## Recomputing with the data (licence holders)

`configs/*.json` hold the identities of the locked inputs (file names and SHA-256) with relative paths only. Copy
`configs/local_paths.example.json` to `configs/local_paths.json` (excluded from version control) and fill in the roots
on your machine. Every input is SHA-checked before use; any mismatch stops the program (exit 2).

```
python -B -m unittest discover -s tests          # synthetic tests only; no real data
python -B scripts/reproduce.py                   # recompute everything into repro_out/ and compare with the locked tables
python -B scripts/export_ipatch_boxes.py         # (maintainers) re-export data/ipatch_boxes/ and its read-back check
```

Each analysis module can also be run on its own (`python -B -m mvd_eval.<module> --out-dir <dir> ...`). Modules record
the files they open; run them in separate processes, as `scripts/reproduce.py` does. `scripts/reproduce.py` refuses to
overwrite existing outputs in `repro_out/`.

### SeaClips bootstrap intervals (post hoc)

```
python -B -m mvd_eval.seaclips_ci --check-only                       # input checks, reproduction of the locked summaries, tests
python -B -m mvd_eval.seaclips_ci --out-dir <empty dir> --run-id M1  # SUMMARY, STRAT, GAP tables + CONFIG + SHA256SUMS
python -B -m mvd_eval.seaclips_ci_level2 --level1-dir <that dir> --run-id M1 --out-dir <new dir>   # independent level 2
```

Inputs are the locked D1 per-unit table and the locked in-sample gap per-video table of the study (with their summary
tables as reproduction references), identified by SHA-256 in `mvd_eval/seaclips_ci.py` and
`configs/seaclips_ci_m1.json`. Their directories default to `<project11_root>/04_RUNS/<RUN_ID>`; the optional keys
`seaclips_ci_d1_run_dir` / `seaclips_ci_a2_run_dir` of `configs/local_paths.json` point elsewhere. When a directory
holds a run manifest (`RUN_MANIFEST.sha256`, `RUN_SEAL.txt`), the seal and the manifest entries are verified as well;
without one, the file SHA-256 values are verified. Seeds, the number of resamples (10,000), the percentile rule and the
printing rule are fixed in the code. The intervals are descriptive: thresholds and per-video differences are held fixed
and videos are resampled as independent units.

## Figure regeneration

```
python -B scripts/plots/fig4_fig6.py --out plots_out
python -B scripts/plots/fig5.py data/aggregates/figure5_all12_LOCKED_SUMMARY.csv \
    data/aggregates/m1/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv plots_out/fig5
```

The scripts read only the aggregate tables in `data/aggregates/` (sources in `DATA_CARD.md`). Before saving, they
check the drawn artists against the input values (Figure 4: 6 panels, 18 curves, 1,638 points and the 18 optima;
Figure 6: 12 bars; Figure 5: 15 intervals and 9 sign components) and that no text leaves the canvas. Each figure is
written as PNG, SVG and EPS with a JSON record (`.txt`) and a plot-values CSV of what was drawn. The plot values are the
reproducible result; PNG files depend on the font and renderer and are meant for visual comparison only. `plots_out/`
is excluded from version control.

## Limitations

- The whole-video thresholds t\* and the pooled threshold are **in-sample**: each is chosen on the same frames on which it is evaluated. The cross-segment evaluation selects a threshold on one time segment and evaluates it on another segment of the same video. It is a **within-video held-out** check, not an independent validation on other videos or datasets.
- The SeaClips bootstrap intervals are **post hoc and descriptive**; they hold the selected thresholds fixed and treat
  videos as independent although videos share cameras and scenes.
- **No raw data are included**: no video, image, annotation, prediction, or per-video / per-frame output of SeaClips,
  and no SMD box ground truth, SMD-Plus annotation or IPATCH frame. `data/aggregates/` holds only aggregate tables
  (one row per detector, window, threshold or analysis group).
- `repro_out/` and `plots_out/` are excluded from version control; the evidence of reproduction is `REPRO_CHECK.md`.
- Some analyses reported in the manuscript are not part of the package (see `TABLE_MAP.md`).

## Licences

Code: MIT (`LICENSE`). The aggregate tables in `data/aggregates/` are derived from third-party datasets and are
provided for verification of the published figures and tables; see `DATA_CARD.md` for their sources and the
attribution they require.

## Citation

See `CITATION.cff`.
