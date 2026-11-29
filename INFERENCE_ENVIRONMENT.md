# Inference environment and model checkpoints

The detector runs cover the six visible-light windows, SeaClips and four thermal windows. The evaluation package starts from archived predictions or counts. Use the dataset providers and applicable terms in [DATA_CARD.md](DATA_CARD.md).

## Recorded environments

- Inference used Ubuntu 24.04.5 (WSL2), an NVIDIA GeForce RTX 4070 Laptop GPU and driver 610.88. Python 3.12.15, PyTorch 2.14.1+cu130, CUDA 13.0, cuDNN 9.24, torchvision 0.29.1+cu130, Ultralytics 8.4.176 and NumPy 2.5.4 were recorded for all three runs. Full package snapshots exist for the exploratory and thermal runs. The SeaClips record gives the principal packages listed here.
- The exploratory, SeaClips, temporal, thermal and post hoc checks used Python 3.12.15 and NumPy 2.5.4 in the inference environment. SMD-Plus rescoring used a separate Python environment with NumPy 2.5.4 and SciPy 1.18.1. FFmpeg and ffprobe 9.0.1 were used for the frame-alignment checks. The package repeated SMD-Plus rescoring in that original rescoring environment.
- Inference used random seed 0 with `cudnn.benchmark=False` and `cudnn.deterministic=False`. The analyses reuse one set of predictions per dataset. They do not require bitwise reproduction of model inference. The six-window circular block bootstrap used its separate recorded seed 20261011.

## Model checkpoints

| Detector | Upstream identifier | SHA-256 |
|---|---|---|
| YOLO11n | Ultralytics assets v8.4.0, `yolo11n.pt` | `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` |
| RT-DETR-L | Ultralytics assets v8.4.0, `rtdetr-l.pt` | `6de60b10d4bc566f00cda0f5b4d64afe4b66d48dc9695d2171effb7859d8e73f` |
| Faster R-CNN with ResNet-50 FPN | torchvision `fasterrcnn_resnet50_fpn`, `FasterRCNN_ResNet50_FPN_Weights.COCO_V1` | `258fb6c638b15964ddcdd1ae0748c5eef1be9e732750120cc857feed3faac384` |

Use the providers’ releases for the checkpoints. See [Ultralytics assets v8.4.0](https://github.com/ultralytics/assets/releases/tag/v8.4.0), [torchvision model API](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.detection.fasterrcnn_resnet50_fpn.html) and the [COCO_V1 checkpoint](https://download.pytorch.org/models/fasterrcnn_resnet50_fpn_coco-258fb6c6.pth). The digests above identify the copies recorded during the study.

## Inference and scoring settings

The evaluated frame resolutions were 640 × 360 (six windows), 1200 × 960, 945 × 720 or 1920 × 1080 (SeaClips), and 640 × 480 or 640 × 512 (thermal windows). YOLO11n used rectangular letterboxing to a 640-pixel long side with stride-32 padding. RT-DETR-L resized directly to 640 × 640. Faster R-CNN used `min_size = max_size = 640`, preserved aspect ratio and padded batches to a stride of 32. Exported boxes use the evaluated frame coordinates.

The exports used the COCO boat class from model metadata, confidence ≥0.001 and at most 300 detections per frame. YOLO11n used NMS at IoU 0.50. RT-DETR-L used no NMS. Faster R-CNN applied class-wise NMS at IoU 0.50 with a 100,000-detection cap before filtering to the boat class and keeping the 300 highest scores. The largest observed pre-filter counts per frame were 307, 1,974 and 1,218 for the six windows, SeaClips and thermal data, respectively.

IoU ≥0.50 is tested as 2 × intersection ≥ union, and IoU ≥0.30 as 10 × intersection ≥ 3 × union, with positive union. Ignore regions use the IoU 0.50 comparison. Confidence filtering, maxima and ties use exact decimal or rational comparisons. An undefined precision or error share has a zero denominator. See the manuscript for the zero-count F1 conventions.

## Settings and output mapping

| Task | Checked configuration | Module or figure script |
|---|---|---|
| Six exploratory windows | `configs/d10a_level1.json` | `mvd_eval.level1`, `scripts/plots/fig4_fig6.py` |
| SeaClips primary | `configs/seaclips_a2.json` | `mvd_eval.seaclips` |
| Whole-video gaps and temporal splits | `configs/costdist_s105.json`, `configs/crossfit_d1.json` | `mvd_eval.costdist`, `mvd_eval.crossfit` |
| Post hoc SeaClips bootstrap | `configs/seaclips_ci_m1.json` | `mvd_eval.seaclips_ci`, `mvd_eval.seaclips_ci_level2`, `scripts/plots/fig5.py` |
| SMD-Plus rescoring | `configs/smdplus_s106.json` | `mvd_eval.smdplus`, `scripts/plots/fig4_fig6.py` |

The [README](README.md) gives installation and execution commands, [TABLE_MAP.md](TABLE_MAP.md) lists the exact tables and figures, and [REPRO_CHECK.md](REPRO_CHECK.md) describes checks using the fixed inputs. The separate thermal check covered grid counts and main Table 10. The package does not include the thermal runner or distribute its frame-level inputs.

