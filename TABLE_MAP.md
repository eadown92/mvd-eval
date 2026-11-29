# TABLE_MAP

Mapping between the analysis names used everywhere else in this package and the figure, table and supplementary-material
numbers of the English manuscript (CVIU submission version, November 2026: Figs. 1–6, Tables 1–10, Algorithms 1–2,
a single Supplementary Materials document with sections S1–S4 and Figs. S1.1–S1.2). Table identifiers match the previous supplement. The former S1.7 summary is covered by the tables listed below.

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
| SeaClips: cross-segment evaluation (contiguous halves; sensitivity splits) | Table 9; Table S3.1; Fig. 5 (medians, IQR, signs) | `mvd_eval.crossfit`; `scripts/plots/fig5.py` | supported (reproduction compared) | stage d1; figure regenerated from `data/aggregates/`. S3.1 presents sensitivity splits. Table 9 gives the H2 results |
| Six exploratory windows: descriptively assessed temporal splits | Table S3.2 | `mvd_eval.crossfit` | supported (reproduction compared) | stage d1, SIXWIN (36 rows). Full data are provided in the Supplementary Materials |
| SeaClips: cross-segment uncertainty (post hoc bootstrap, stratified, leave-one-camera-group-out) | Tables S3.5–S3.7; Fig. 5 (intervals) | `mvd_eval.seaclips_ci`, `mvd_eval.seaclips_ci_level2`; `scripts/plots/fig5.py` | supported (reproduction compared) | stages m1, m1l2 (SUMMARY, STRAT tables) |
| SeaClips: post hoc leave-one-video-out threshold selection; weather label by camera | Tables S3.3, S3.4 | — | not included | optional item, not selected; per-video thresholds and video identifiers are not distributed |
| SMD: detection target and scoring rule comparison (SMD-Plus rescoring) | Fig. 6; Table S1.8 | `mvd_eval.smdplus`; `scripts/plots/fig4_fig6.py` | supported (reproduction compared) | stage s106 (counts, ranks, false-positive overlap) in the original rescoring environment. Figure regenerated from `data/aggregates/scoring_policy_full_table_en.csv`; SMD box ground truth not distributed |
| SMD: annotation-scope t* comparison | Table S1.5; Fig. S1.1 | `mvd_eval.smdplus` (input counts) | not included | the t* comparison and its figure are not ported; their input counts are compared in stage s106 |
| illustrative task requirements | Table S1.6 | — | not included | post hoc examples derived from the published tables |
| former detector-level summary | former Table S1.7 | — | not included | source values appear in Tables 5, 7–10, Sections 4.1–4.2 and Tables S1.2, S1.8 and S3.3 |
| IPATCH thermal windows | Table 10; Tables S4.1, S4.2 | — | not included | S4.2 contains both threshold-summary blocks. The independent cross-environment check covered grid counts and Table 10, and thermal inputs are IPATCH-derived (not included in this release) |

## CSV crosswalk

The article's editable Supplementary Materials contain the reported tables. The equivalent and extended aggregate
data in this package may be used for numerical verification. The submission CSV names are given for reviewers
who receive the separate attachments.

| Article item | Submission CSV | Repository path and scope |
|---|---|---|
| Fig. 4 and Table 6 | — | `data/aggregates/figure4_curve_input_VERIFIED.csv` and `data/aggregates/figure4_optima_from_manuscript.csv` |
| Table 9, S3.1, Fig. 5 observed medians, IQR and signs | — | `data/aggregates/figure5_all12_LOCKED_SUMMARY.csv` contains all four split groups |
| Fig. 6 and Table S1.8 | `S1.8_SMD_scoring_comparison.csv` | `data/aggregates/S1.8_SMD_scoring_comparison.csv`, identical to the submission CSV; `data/aggregates/scoring_policy_full_table_en.csv`, the same values with the column labels read by the figure script |
| Table S2.1 | `SeaClips_whole_video_gap.csv` | `data/aggregates/m1/SEACLIPS_CI_GAP_RUN_20261128_110351176_20261128T110439.csv`, identical gap output |
| Table S3.5 and Fig. 5 nominal intervals | `SeaClips_bootstrap_summary.csv` | `data/aggregates/m1/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv`, identical unstratified output |
| Tables S3.6 and S3.7 | `SeaClips_group_sensitivity.csv` | `data/aggregates/m1/SEACLIPS_CI_STRAT_RUN_20261128_110351176_20261128T110439.csv`, identical output. Column `analysis` distinguishes stratified and omission rows |

See [DATA_CARD.md](DATA_CARD.md) for sources and rights. Restricted third-party assets are obtained from their
providers where available. The released code and aggregate tables can be used without redistributing these assets.
