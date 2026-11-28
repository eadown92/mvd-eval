"""mvd_eval.level1_iou030 -- greedy_match (IoU >= 0.30 as 10*inter >= 3*union) copied verbatim from #11
02_CODE/python/d10a_level1_analysis_sens_iou030.py (sha256 989a660d5291d80931e6bd648ff737115378db571ba7ef9b1521ec31853c8130).
Used only by the SeaClips S_IOU030 sensitivity analysis (as in the locked a2_seaclips_analysis.py)."""
from mvd_eval.level1 import inter_union  # noqa: F401  (identical to the sensitivity program's inter_union)


def greedy_match(pred_boxes, gt_boxes):
    """pred_boxes already in processing order. Returns list[bool] matched per pred."""
    used = [False] * len(gt_boxes)
    res = []
    for p in pred_boxes:
        best_g, best_iou = -1, -1.0
        for g, gb in enumerate(gt_boxes):
            if used[g]:
                continue
            inter, union = inter_union(p, gb)
            v = inter / union if union > 0 else 0.0
            if v > best_iou:  # strictly greater: ties keep smaller g
                best_iou, best_g = v, g
        ok = False
        if best_g >= 0:
            inter, union = inter_union(p, gt_boxes[best_g])
            ok = union > 0 and 10.0 * inter >= 3.0 * union  # IoU >= 0.30 without division
        if ok:
            used[best_g] = True
        res.append(ok)
    return res
