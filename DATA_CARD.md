# DATA_CARD

What data this repository contains, where it comes from, and what may be published.

## Aggregate tables in `data/aggregates/` (included)

Byte copies of the study's aggregate result tables, used by `scripts/plots/` to regenerate Figures 4–6 and published
for verification. They contain one row per detector, window, threshold or analysis group; none contains a video name,
a video or frame identifier, an image, an annotation box or a detector prediction.

| file | content | source dataset(s) and required attribution | SHA-256 |
|---|---|---|---|
| `figure4_curve_input_VERIFIED.csv` | true-positive, false-positive and false-negative counts per detector, window and confidence threshold k = 5..95 (IoU 0.50) for the six exploratory windows (Fig. 4) | IPATCH windows RGB11, RGB12, RGB14: IPATCH / PETS 2016 (Patino et al., 2016), ground truth from Chan (2021a); SMD windows MVI1451, MVI1470, MVI1622: Singapore Maritime Dataset (Prasad et al., 2017) | b4ed0df65c07f90866f724a00a13e4926331730e1a4fac35de385a3e30f15f32 |
| `figure4_optima_from_manuscript.csv` | the 18 F1-maximising thresholds k\* reported in the manuscript (Fig. 4, Table 6), used as a check | as above | 386f98cdea8e9b326af6612e60f2553a1a89097dec61a3a961e46f1da3382dd8 |
| `figure5_all12_LOCKED_SUMMARY.csv` | cross-segment summary per split scheme and detector: complete-case counts, quantiles of the per-video differences, sign counts, reading (Table 9, Tables S3.1, Fig. 5) | SeaClips (Denk et al., 2026; dataset version d49bedc) | cc8d55194bc36f72d811900ca77955edb366bd0c59e42ebbcb21720472c7d30a |
| `m1/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv` | post hoc bootstrap intervals per split scheme and detector (Table S3.5, Fig. 5) | SeaClips (Denk et al., 2026; dataset version d49bedc) | bb8c82aa69c800c28c0efb332c8fdf462f59ab3ad5249e6ac0af4e33df810c0b |
| `m1/SEACLIPS_CI_STRAT_RUN_20261128_110351176_20261128T110439.csv` | camera-stratified intervals and leave-one-camera-group-out summaries (Tables S3.6, S3.7) | SeaClips (as above) | 519550163bfc69b8fae07bf2de6fa23a0544e4c6e08f353d48a2aba01c7b4b7a |
| `m1/SEACLIPS_CI_GAP_RUN_20261128_110351176_20261128T110439.csv` | intervals of the in-sample gap per detector (Table S2.1) | SeaClips (as above) | c2ee24d38bccd2dbdd4d915aa56fca20dd58bb34e78ecaf148b4da00c24d74ad |
| `scoring_policy_full_table_en.csv` | pooled F1 (ranks), recall and false-positive overlap of the three SMD windows under the target-oriented ground truth and SMD-Plus (Fig. 6, Table S1.8); input of `scripts/plots/fig4_fig6.py` | Singapore Maritime Dataset (Prasad et al., 2017); SMD-Plus annotations (Kim et al., 2022) | 3497fc4a15c5f2e41c76b1fc85be1da9cc9dea7d76ba66e360524b603f4126d9 (RC3: punctuation only — full-width parentheses and slash, U+FF08, U+FF09 and U+FF0F, replaced by "(", ")" and "/"; previously ddb4cdecdb9e0d0c8de046e2bd2d9176efbae5677003bd20b90a0d9ded4e7bd5; values unchanged) |
| `S1.8_SMD_scoring_comparison.csv` | the same six rows as `scoring_policy_full_table_en.csv` (identical data cells; two column labels worded as in the Supplementary Materials); the CSV submitted with the article for Table S1.8 | as above | 8f1ecc11e4e18269395ef2390538b1c0f61d777b98b1f8e9ab3c2605b990e91a |

The three `m1/` tables are the locked outputs that `scripts/reproduce.py` (stages m1, m1l2) reproduces byte for byte.

## Not included

| part | status |
|---|---|
| IPATCH V1–V3 box ground truth (windows RGB11, RGB12, RGB14), `data/ipatch_boxes/` of the working repository | **not included in this release.** Exported from the study's locked ground truth by `scripts/export_ipatch_boxes.py`; derived from the IPATCH foreground ground truth published with Chan (2021a), whose underlying video is IPATCH / PETS 2016 material (Patino et al., 2016). Published only after the PI has confirmed the IPATCH terms; intended licence then CC BY 4.0 (`LICENSE-DATA` of the working repository, held back with the box files) |
| SMD three-window box ground truth (target-oriented ground truth of the study) | not public; derived from masks of an unpublished study by the same authors. The package only defines the reading format (YOLO txt, one box per line: `0 cx cy w h`, normalised) |
| SMD-Plus | obtain from the SMD-Plus authors' public release (Kim et al., 2022); the package holds only the class mapping and the ignore classes in `configs/smdplus_s106.json` |
| SeaClips | no video, annotation, prediction, per-video or per-frame output; a lawful holder reproduces the SeaClips results locally (README) |
| detector predictions | read in place, read-only, at reproduction time; not distributed |
| images and videos of any dataset (including the frames of Figs. 2 and 3) | not distributed; excluded by `.gitignore` and by the rights scan carried out before release |

## References

(as in the manuscript's reference list)

- Chan, Y.-T., 2021a. Comprehensive comparative evaluation of background subtraction algorithms in open sea
  environments. Comput. Vis. Image Underst. 202, 103101. https://doi.org/10.1016/j.cviu.2020.103101.
- Denk, F., Rankl, C., Almouahed, S., Moser, D., Sablatnig, R., 2026. SeaClips: a video dataset for maritime object
  detection. In: Proceedings of the IEEE/CVF Winter Conference on Applications of Computer Vision (WACV),
  pp. 4599–4610. https://doi.org/10.1109/WACV61042.2026.00447.
- Kim, J.-H., Kim, N., Park, Y.W., Won, C.S., 2022. Object detection and classification based on YOLO-V5 with improved
  maritime dataset. J. Mar. Sci. Eng. 10, 377. https://doi.org/10.3390/jmse10030377.
- Patino, L., Cane, T., Vallee, A., Ferryman, J., 2016. PETS 2016: Dataset and challenge. In: Proceedings of the IEEE
  Conference on Computer Vision and Pattern Recognition Workshops (CVPRW), pp. 1240–1247.
  https://doi.org/10.1109/CVPRW.2016.157.
- Prasad, D.K., Rajan, D., Rachmawati, L., Rajabally, E., Quek, C., 2017. Video processing from electro-optical sensors
  for object detection and tracking in a maritime environment: a survey. IEEE Trans. Intell. Transp. Syst. 18,
  1993–2016. https://doi.org/10.1109/TITS.2016.2634580.
