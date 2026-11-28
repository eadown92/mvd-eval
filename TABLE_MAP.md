# TABLE_MAP

Mapping between the analysis names used everywhere else in this package and the figure, table and supplementary-material
numbers of the English manuscript (CVIU submission version, November 2026: Figs. 1–6, Tables 1–10, Algorithms 1–2,
Supplementary Materials 1–4 with Tables S1.1–S4.2 and Figs. S1.1–S1.2). **This is the only file in the package that
carries manuscript numbers**; update it when the numbering changes.

Status (one per row):

- **supported (reproduction compared)**: recomputed by `scripts/reproduce.py` from the locked inputs and compared cell
  by cell with the locked output (`REPRO_CHECK.md`).
- **supported (synthetic tests only)**: the computation is in the package and exercised by the synthetic tests, but its
  output is not compared by `scripts/reproduce.py`.
- **not included**: not part of the package; the reason is given.
- **rights-restricted**: the item depends on third-party images, annotations or predictions that may not be distributed.

Figures 4–6 are additionally regenerated from the aggregate tables in `data/aggregates/` by `scripts/plots/`
(see README, "Figure regeneration").

| analysis name | manuscript item(s) | package module / script | status | notes |
|---|---|---|---|---|
| study design and analysis overview | Fig. 1; Table 1 | — | not included | schematic and design table; no data analysis |
| exploratory windows: description (frames, ground-truth boxes) | Table 2 | `mvd_eval.level1` (frame and box totals asserted at load) | supported (reproduction compared) | input checks of stage d10a |
| exploratory windows: representative frames | Fig. 2 | — | rights-restricted | third-party image frames (IPATCH, SMD); no computation |
| matching and counting rule | Algorithm 1 | `mvd_eval.level1` | supported (reproduction compared) | stage d10a |
| pooled-threshold definitions | Table 3 | — | not included | definitions; no data analysis |
| in-sample gap and cross-segment evaluation (procedure) | Algorithm 2 | `mvd_eval.costdist`, `mvd_eval.crossfit` | supported (reproduction compared) | stages s105, d1 |
| decision criteria and classification rules | Table 4 | — | not included | rules; no data analysis |
| exploratory windows: pooled fixed-threshold performance | Table 5 | `mvd_eval.level1` | supported (reproduction compared) | stage d10a counts |
| exploratory windows: per-window fixed-threshold metrics; FP / FN counts and shares | Tables S1.2, S1.3; Fig. S1.2 | `mvd_eval.level1` | supported (reproduction compared) | counts compared (stage d10a); the Fig. S1.2 plotting program is not in the package |
| exploratory windows: rank association (Kendall tau-b) | Table S1.4 | `mvd_eval.level1` | supported (synthetic tests only) | not compared by `scripts/reproduce.py`; the locked rank output was compared separately once (2026-11-27) |
| exploratory windows: normalized failure burden (P1-N / P1-S) | Table S1.1 | — | not included | runner not ported (optional item, not selected for this release) |
| exploratory windows: detection examples | Fig. 3 | — | rights-restricted | third-party frames, boxes and detector predictions |
| exploratory windows: confidence-response curves and t* | Fig. 4; Table 6 (IoU 0.50) | `mvd_eval.level1`; `scripts/plots/fig4_fig6.py` | supported (reproduction compared) | counts compared (stage d10a); figure regenerated from `data/aggregates/figure4_curve_input_VERIFIED.csv` |
| exploratory windows: IoU 0.30 sensitivity | Table 6 (IoU 0.30) | `mvd_eval.level1_iou030` (matching rule only) | not included | the IoU 0.30 runner is not ported |
| exploratory windows: block bootstrap intervals | Section 3.7 | `mvd_eval.level1` (bootstrap code) | not included | the six-window bootstrap is not ported as a run (`scripts/reproduce.py` skips it); code present, output not compared |
| SeaClips: video-level hypothesis tests (H-FP, H-FN, H-T) | Table 7 | `mvd_eval.seaclips` | supported (reproduction compared) | stage a2 |
| SeaClips: pre-specified sensitivity analyses | Table S2.2 | `mvd_eval.seaclips` | supported (synthetic tests only) | not compared by `scripts/reproduce.py`; the locked output was compared separately once (2026-11-27) |
| SeaClips: in-sample gap distribution | Table 8 | `mvd_eval.costdist` | supported (reproduction compared) | stage s105 |
| SeaClips: uncertainty of the in-sample gap (post hoc bootstrap) | Table S2.1 | `mvd_eval.seaclips_ci`, `mvd_eval.seaclips_ci_level2` | supported (reproduction compared) | stages m1, m1l2 (GAP table) |
| SeaClips: cross-segment evaluation (contiguous halves; sensitivity splits) | Table 9; Tables S3.1, S3.2; Fig. 5 (medians, IQR, signs) | `mvd_eval.crossfit`; `scripts/plots/fig5.py` | supported (reproduction compared) | stage d1; figure regenerated from `data/aggregates/` |
| SeaClips: cross-segment uncertainty (post hoc bootstrap, stratified, leave-one-camera-group-out) | Tables S3.5–S3.7; Fig. 5 (intervals) | `mvd_eval.seaclips_ci`, `mvd_eval.seaclips_ci_level2`; `scripts/plots/fig5.py` | supported (reproduction compared) | stages m1, m1l2 (SUMMARY, STRAT tables) |
| SeaClips: post hoc leave-one-video-out threshold selection; weather label by camera | Tables S3.3, S3.4 | — | not included | optional item, not selected; per-video thresholds and video identifiers are not distributed |
| SMD: detection target and scoring rule comparison (SMD-Plus rescoring) | Fig. 6; Table S1.8 | `mvd_eval.smdplus`; `scripts/plots/fig4_fig6.py` | supported (reproduction compared) | stage s106 (counts, ranks, false-positive overlap); figure regenerated from `data/aggregates/scoring_policy_full_table_en.csv`; SMD box ground truth not distributed |
| SMD: annotation-scope t* comparison | Table S1.5; Fig. S1.1 | `mvd_eval.smdplus` (input counts) | not included | the t* comparison and its figure are not ported; their input counts are compared in stage s106 |
| task-requirement examples; detector-level summary | Tables S1.6, S1.7 | — | not included | manuscript summaries only (sources in the study's record); no package runner |
| IPATCH thermal windows | Table 10; Tables S4.1, S4.2 | — | not included | optional item, not selected; thermal inputs are IPATCH-derived (on hold) |
