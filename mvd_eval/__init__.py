"""mvd_eval -- maritime video detection evaluation package for #11 (IMS3Det).

Scoring, confidence-threshold sweep, per-video t*, pooled threshold, single-threshold cost distribution, dual-GT
rescoring, temporal cross-fitting and the post hoc SeaClips bootstrap intervals, copied from the locked #11 programs
(see PORTING.md). Reproduction starts from the locked prediction files and locked tables; detector inference is out of
scope.

Modules: level1 (six windows), level1_iou030, seaclips, costdist, smdplus, crossfit, seaclips_ci (level 1),
seaclips_ci_level2 (independent level 2), paths.
Each analysis module keeps its own audit hook; run them in separate processes (scripts/reproduce.py does).
"""
__version__ = "0.1.0"
