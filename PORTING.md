# PORTING.md -- how mvd_eval/ was derived from the locked #11 programs

Every module is a copy of a locked #11 program. The only edits are listed below; each was applied as an exact text
replacement whose anchor had to occur exactly once (asserted by the build script). No computation was changed:
Fraction arithmetic, tie rules (smallest k), the d6 format, matching, ignore rules and quantile methods are the
original code.

| package module | locked source (sha256) |
|---|---|
| mvd_eval/level1.py | 02_CODE/python/d10a_level1_analysis.py (2a52fa1f4b06dfb322f70274c99b8691cb29c26a96ef0b0dc32667100b68fdb5) |
| mvd_eval/level1_iou030.py | 02_CODE/python/d10a_level1_analysis_sens_iou030.py (989a660d5291d80931e6bd648ff737115378db571ba7ef9b1521ec31853c8130) |
| mvd_eval/seaclips.py | 02_CODE/python/a2_seaclips_analysis.py (bf02ba6976cc8ecba98c28948f60d6d214dadade4a27c07ef278476ee1604188) |
| mvd_eval/costdist.py | 02_CODE/python/a2_costdist.py (bbb3949d234a52e5e8cc88e45826ff63b2832efd9acf6c03893533426a185851) |
| mvd_eval/smdplus.py | 02_CODE/python/s106_plus_rescore.py (b782e3144f017cbbe136105a0f4b64e1a8679b1f82cc95eae30f935a49d3074b) |
| mvd_eval/crossfit.py | 02_CODE/python/d1_crossfit.py (09baa21b47d8cac31f15cee4a3915edea5b1c3edf851ef4504fbf31db1c60317) |

| module | edit | lines before -> after |
|---|---|---|
| level1 | docstring header | 2 -> 4 |
| level1 | REAL_SPEC literal (contains a machine-specific win_prefix) -> built from configs | 28 -> 2 |
| level1 | __main__: inputs from configs (extra CLI args, e.g. --out-dir, appended) | 8 -> 10 |
| level1_iou030 | greedy_match copied verbatim (only function needed) | 0 -> 0 |
| seaclips | docstring header | 1 -> 5 |
| seaclips | sqlite3 import removed (PRISM database no longer read) | 2 -> 1 |
| seaclips | level-1 helpers imported from the package (instead of by path from #11) | 2 -> 5 |
| seaclips | path / RUN / PRISM constants -> configure() | 19 -> 16 |
| seaclips | APPENDIX per-video ID list removed (check reduced to the count 53) | 4 -> 1 |
| seaclips | locked-program loads -> package modules; member-list / PRISM SHA checks removed; PREREG check optional | 10 -> 8 |
| seaclips | PRISM universe + fingerprint block -> video list from the COCO-VID JSON (order: split, video id) | 27 -> 18 |
| seaclips | FN-eligible check: appendix ID list / universe notes -> count 53 | 2 -> 2 |
| seaclips | check text | 1 -> 1 |
| seaclips | CONFIG provenance lines (no PRISM / builder / member list) | 9 -> 5 |
| seaclips | __main__: configure from configs | 5 -> 7 |
| costdist | docstring header | 1 -> 5 |
| costdist | tstar / f1_frac / d6 from the package copy of a2_seaclips_analysis | 2 -> 4 |
| costdist | path / RUN constants -> configure(); the locked-program SHA entry is replaced by the package import | 10 -> 16 |
| costdist | BANNED roots -> local config | 2 -> 2 |
| costdist | A = package module (was: SHA-checked load of the locked file) | 2 -> 2 |
| costdist | system-path filter: machine-specific prefixes -> sys.prefix | 2 -> 1 |
| costdist | __main__: configure from configs | 5 -> 7 |
| smdplus | docstring header | 1 -> 5 |
| smdplus | level-1 helpers from the package | 2 -> 4 |
| smdplus | path / tool constants -> configure(); WSL path conversion isolated in _tool_path() | 42 -> 35 |
| smdplus | Gate 1 card check optional (lab-internal) | 2 -> 2 |
| smdplus | S79 table check optional (lab-internal SCRATCH reference) | 2 -> 2 |
| smdplus | L = package level1 (was: load of the locked file by path) | 2 -> 2 |
| smdplus | locked spec object -> SPEC built from configs | 1 -> 1 |
| smdplus | wslpath call -> _tool_path() | 1 -> 1 |
| smdplus | wslpath call -> _tool_path() | 1 -> 1 |
| smdplus | S79 comparison skipped when the S79 table is not configured | 2 -> 2 |
| smdplus | idem | 2 -> 2 |
| smdplus | idem | 2 -> 2 |
| smdplus | CONFIG text for optional Gate 1 card | 2 -> 2 |
| smdplus | CONFIG text | 1 -> 1 |
| smdplus | CONFIG text | 2 -> 2 |
| smdplus | system-path filter -> sys.prefix | 1 -> 1 |
| smdplus | __main__: configure from configs | 5 -> 7 |
| crossfit | docstring header | 1 -> 5 |
| crossfit | f1_frac / tstar / d6 from the package copy of a2_seaclips_analysis | 2 -> 4 |
| crossfit | path / RUN constants -> configure(); the locked-program SHA entry is replaced by the package import | 16 -> 21 |
| crossfit | A = package module | 2 -> 2 |
| crossfit | banned roots -> local config | 1 -> 1 |
| crossfit | system-path filter -> sys.prefix | 1 -> 1 |
| crossfit | __main__: configure from configs | 5 -> 7 |

Package module SHA-256 at build time:

- `mvd_eval/level1.py` 20e756a49a60fff2130e5a6d3e96b22eaae923a2aec2fe314108cb4762ecf0cc
- `mvd_eval/level1_iou030.py` d733db0280722dbc07f780479c327906d3ffbbf8d4f6e8aa41d7ae16ba9b9d0e
- `mvd_eval/seaclips.py` 8b1a827b95f4a18e4c997991df5b3569af6656acd70f814c51657ab9f3079918
- `mvd_eval/costdist.py` a30bd5a666b7a0e07bb154089dce0a417eaaa97cb536de9dd8b69ce930365358
- `mvd_eval/smdplus.py` 6b47fee66953903aa5d6eea1295296a7387ed31e987dfe0bcc3e0b987966566f
- `mvd_eval/crossfit.py` aa23f62e73df902185c1bad1ae8c4704cb6812b43a5ad0fd62a0e2e9769fb368

## Phase 2 (2026-11-28): SeaClips bootstrap intervals and figure regeneration

Same procedure: each file is a copy of the locked program or of the study's plotting script; every edit is an exact
text replacement whose anchor had to occur exactly once (asserted by the port script). In the two SeaClips CI programs
the statistics (value parsing, medians, readings, resampling, percentiles, printing, the reproduction of the locked
summaries and `load_and_check`) are the original code; the edits touch the docstrings, the path constants, the input
check `verify_run` / `load_inputs` and the command-line `main`.

| package file | source (sha256) |
|---|---|
| mvd_eval/seaclips_ci.py | 02_CODE/python/seaclips_ci.py (b6aa8825700052d3784674a0887c78852efd9c1bf9debf7e88c55027a00cacfe), program of the locked run RUN_20261128_110351176 |
| mvd_eval/seaclips_ci_level2.py | 02_CODE/python_level2/seaclips_ci_level2.py (75e99757fe79aa683f3137f9663f07019a0f6e106b012ed57393f98f8e791a42) |
| tests/test_seaclips_ci.py | 02_CODE/python/tests_seaclips_ci/run_tests_seaclips_ci.py (33abb3560564da940fa223494d22c91cf60c21e4d33113083d119bc3a448c58a) |
| scripts/plots/fig4_fig6.py | plot_revision_candidate.py (7b7d58fe4b068e2cea228e52472f51fbd34d4a0888fe54f82e4d3142e37bdcac) with the artist checks of plot_and_verify_candidate.py (27ba55155b9808a358ca7518fd211d411a01217b4f5c0294469ddf584c9a4265) |
| scripts/plots/fig5.py | plot_figure5_m1_candidate.py (054140f86a725dda25daeaae622a7b779f9c7b8c79e18210b9c4db5520ff166e) |

| file | edit | lines before -> after |
|---|---|---|
| seaclips_ci | docstring header | 18 -> 19 |
| seaclips_ci | path constants: lab project / PRISM / spec / rulings / tests / task card -> package repository and test module | 10 -> 5 |
| seaclips_ci | independence audit: banned locked programs -> their package copies (crossfit, costdist) | 1 -> 1 |
| seaclips_ci | verify_run: run manifest and seal verified when present; otherwise the file SHA-256 values only | 20 -> 27 |
| seaclips_ci | main section (rel, fixed-file checks, unit-test call, read audit, write check, main): package paths and configs/local_paths.json, --out-dir instead of a lab RUN directory; CONFIG text adapted (definitions unchanged) | 219 -> 216 |
| seaclips_ci_level2 | docstring header | 18 -> 20 |
| seaclips_ci_level2 | path constants: lab project root -> package repository; inputs relative to their run directories | 10 -> 11 |
| seaclips_ci_level2 | load_inputs: input directories as arguments; seals verified when the manifest is present | 7 -> 8 |
| seaclips_ci_level2 | load_inputs: PERUNIT path | 1 -> 1 |
| seaclips_ci_level2 | load_inputs: PERVIDEO path | 1 -> 1 |
| seaclips_ci_level2 | main: --level1-dir / --out-dir instead of a lab RUN directory; inputs from configs; report text adapted; comparison and audits unchanged in substance | 85 -> 98 |
| test_seaclips_ci | docstring header | 8 -> 11 |
| test_seaclips_ci | module under test: package import instead of loading the locked file by path | 6 -> 4 |
| test_seaclips_ci | T12 (package addition: input check without a run manifest) and a unittest wrapper (one test per T function) | 1 -> 38 |
| fig4_fig6 | docstring header | 3 -> 6 |
| fig4_fig6 | fixed lab path -> --data-dir argument (default data/aggregates) | 1 -> 2 |
| fig4_fig6 | Fig. 6 input path | 1 -> 1 |
| fig4_fig6 | Fig. 4 optima path | 1 -> 1 |
| fig4_fig6 | __main__: data-dir / out arguments; Fig. 4 and Fig. 6 drawn through artist checks (Fig. 4: those of plot_and_verify_candidate.py) and with a plot-values CSV; the Fig. 5c, optima-preview and earlier Fig. 5 functions are kept but not called | 6 -> 98 |
| fig5 | docstring header | 1 -> 7 |
| fig5 | plot-values file name without the CANDIDATE suffix | 1 -> 1 |
| fig5 | output stem without CANDIDATE | 1 -> 1 |
| fig5 | record status | 1 -> 1 |
| fig5 | output directory: parents created | 1 -> 1 |

The tests T01–T11 are the locked tests unchanged; T12 is new. The published Fig. 6 record names an earlier version of
plot_revision_candidate.py (aeae190d…, run inline); the Fig. 6 function used here is that of 7b7d58fe…, and its 12
drawn bar labels equal those of the published Fig. 6 SVG.

Phase 2 file SHA-256 at build time:

- `mvd_eval/seaclips_ci.py` c5bc7d02cd2eac0e0d82cd947214c707882007b0f9418b75037e9b6d18c9c4da
- `mvd_eval/seaclips_ci_level2.py` 39e77e9b5a32e81c395bc64f5fd5e8e631c32d1330c84e123e6a68e2ccafb983
- `tests/test_seaclips_ci.py` 5f3d2f40f0722988fe3930e32f2d2dfdbff42ffaafd00e0d578b5101d5f8c843
- `scripts/plots/fig4_fig6.py` 62c8098759f934e094ef0693ea445e83c04b34408313f82901ab29057c2ac1b0
- `scripts/plots/fig5.py` 9213d1ec975b95965e74a279d3d34256675bcf76cfa6d63a107fbb24e7e5f596

## Phase 2b (2026-11-28): English text only

Text replacements (anchor exactly once, asserted); no computation and no output table is affected (the SeaClips CI
CONFIG text file changes).

| file | edit | lines before -> after |
|---|---|---|
| seaclips_ci | DISCLOSURE list: the six disclosures of the study's task card in English (item 6, an outdated internal manuscript note, replaced by "The manuscript reports these intervals as post hoc and descriptive (Section 3.7 and Table 1).") and its comment | 7 -> 7 |
| seaclips_ci | CONFIG output heading "--- disclosures (English translation of the study's task card)" | 1 -> 1 |
| smdplus | docstring: section name "Specification" (was the Chinese section title of the Gate 1 card) | 1 -> 1 |

File SHA-256 after phase 2b:

- `mvd_eval/seaclips_ci.py` a66ceb1b07bbbe9d2aa1c77bac7324aaae699cd61fa1595a8b1987c9a6dc0724 (phase 2 c5bc7d02…)
- `mvd_eval/smdplus.py` 8e3f49f33b5bf817f9ef855e2eb950ad2c9a7eae58930ebfedc76e5c075ed0a5 (phase 1 6b47fee6…)
