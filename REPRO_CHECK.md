# REPRO_CHECK

- report written 2026-11-28T22:51:43+08:00 (+08:00); stages ran 2026-11-28T22:45:37+08:00 .. 2026-11-28T22:51:43+08:00 (+08:00)
- package commit 0cfb3ebbfeabd1083958bf25d8410187889f7488 (code that produced repro_out/)
- environment: python 3.12.15, numpy 2.5.4, scipy 1.18.1 (stage interpreter); platform Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.39
- criterion: integers / strings identical; numeric tolerance |d| <= 5e-07 with equal 6-decimal strings
- comparison: CSV tables by key columns, cell by cell (row order reported separately); text tables line by line; GATES json by parsed content; S106 CONFIG: its level-1 self-check section (the rest holds timestamps and paths)
- overall: PASS (0 mismatches)

| locked run | seal (sha256 of RUN_MANIFEST) |
|---|---|
| RUN_20261016_231348135 | 4f892915172cfd8ed39dcb7d696499fecdeee7e40c412f9bb4b10067db01975f |
| RUN_20261020_070541793 | cafe15c48e22fdb40498c4e6fbe9a3f6d4417c7b4737f258db443bfe47ee9c39 |
| RUN_20261021_125552671 | a15e2398144c9e2eebc77d529046824640b67f2069d51be304b2385550c97b56 |
| RUN_20261021_144950190 | 53fd3547d5442ac53f915d5f908a88aeef0e6602851c92c4bce230a773bb8f6e |
| RUN_20261022_092130037 | 2e0c26f10d0b6ea12012066c8aa75e571445d74e19f0a02c9c89a2197c88e13c |
| RUN_20261128_110351176 | 1409076c6fe7e441bc6c78014226d36d47e7142316a743600826efecb5784116 |

| stage | module | exit | started | finished |
|---|---|---|---|---|
| d10a | mvd_eval.level1 | 0 | 2026-11-28T22:45:37+08:00 | 2026-11-28T22:46:16+08:00 |
| a2 | mvd_eval.seaclips | 0 | 2026-11-28T22:46:18+08:00 | 2026-11-28T22:49:22+08:00 |
| s105 | mvd_eval.costdist | 0 | 2026-11-28T22:50:13+08:00 | 2026-11-28T22:50:14+08:00 |
| s106 | mvd_eval.smdplus | 0 | 2026-11-28T22:50:14+08:00 | 2026-11-28T22:51:16+08:00 |
| d1 | mvd_eval.crossfit | 0 | 2026-11-28T22:51:16+08:00 | 2026-11-28T22:51:35+08:00 |
| m1 | mvd_eval.seaclips_ci | 0 | 2026-11-28T22:51:35+08:00 | 2026-11-28T22:51:38+08:00 |
| m1l2 | mvd_eval.seaclips_ci_level2 | 0 | 2026-11-28T22:51:38+08:00 | 2026-11-28T22:51:43+08:00 |

| stage | table | locked file (relative to its RUN) | rows | cells | mismatches | detail | tolerance matches | identity |
|---|---|---|---|---|---|---|---|---|
| d10a | COUNTS | tables/level1/D10A_L1_COUNTS_clipA_dedupEXACT_iou050_conf005-095-001_20261016_231713.csv | 1911 | 26754 | 0 |  | 0 | bytes =; text =; order = |
| d10a | PERFRAME | tables/level1/D10A_L1_PERFRAME_clipA_dedupEXACT_iou050_conf005-095-001_20261016_231713.csv.gz | 490854 | 3435978 | 0 |  | 0 | bytes =; text =; order = |
| a2 | COUNTS | tables/A2_COUNTS_RUN_20261020_070541793.csv | 141414 | 2545452 | 0 |  | 0 | bytes =; text =; order = |
| a2 | PERFRAME | tables/A2_PERFRAME_RUN_20261020_070541793.csv.gz | 8628438 | 77655942 | 0 |  | 0 | bytes !=; text =; order = |
| a2 | GATES | tables/A2_GATES_RUN_20261020_070541793.txt | 15 | 15 | 0 |  | 0 | bytes =; text =; order = |
| a2 | GATES_JSON | tables/A2_GATES_RUN_20261020_070541793.json | 1 | 1 | 0 |  | 0 | bytes =; text =; order = |
| a2 | DESC | tables/A2_DESC_RUN_20261020_070541793.csv | 1110 | 6660 | 0 |  | 0 | bytes =; text =; order = |
| s105 | SUMMARY | tables/A2_COSTDIST_SUMMARY_RUN_20261021_125552671.csv | 3 | 60 | 0 |  | 0 | bytes =; text =; order = |
| s105 | PERVIDEO | tables/A2_COSTDIST_PERVIDEO_RUN_20261021_125552671.csv | 159 | 1749 | 0 |  | 0 | bytes =; text =; order = |
| s106 | PLUS_COUNTS | tables/S106_PLUS_COUNTS_RUN_20261021_144950190.csv | 3276 | 36036 | 0 |  | 0 | bytes =; text =; order = |
| s106 | FP_OVERLAP | tables/S106_FP_OVERLAP_RUN_20261021_144950190.csv | 24 | 168 | 0 |  | 0 | bytes =; text =; order = |
| s106 | GT_COVERAGE | tables/S106_GT_COVERAGE_RUN_20261021_144950190.csv | 4 | 40 | 0 |  | 0 | bytes =; text =; order = |
| s106 | RANKS | tables/S106_RANKS_RUN_20261021_144950190.csv | 819 | 4095 | 0 |  | 0 | bytes =; text =; order = |
| s106 | ALIGN | tables/S106_ALIGN_RUN_20261021_144950190.txt | 14 | 14 | 0 |  | 0 | bytes =; text =; order = |
| s106 | CONFIG | tables/S106_CONFIG_RUN_20261021_144950190.txt | 9 | 9 | 0 |  | 0 | bytes !=; text !=; order = |
| d1 | SUMMARY | tables/D1_SUMMARY_RUN_20261022_092130037.csv | 12 | 444 | 0 |  | 0 | bytes =; text =; order = |
| d1 | READING | tables/D1_READING_RUN_20261022_092130037.csv | 4 | 80 | 0 |  | 0 | bytes =; text =; order = |
| d1 | PERUNIT | tables/D1_PERUNIT_RUN_20261022_092130037.csv | 636 | 13992 | 0 |  | 0 | bytes =; text =; order = |
| d1 | SIXWIN | tables/D1_SIXWIN_RUN_20261022_092130037.csv | 36 | 900 | 0 |  | 0 | bytes =; text =; order = |
| m1 | SUMMARY | tables/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv | 12 | 300 | 0 |  | 0 | bytes =; text =; order = |
| m1 | STRAT | tables/SEACLIPS_CI_STRAT_RUN_20261128_110351176_20261128T110439.csv | 48 | 1488 | 0 |  | 0 | bytes =; text =; order = |
| m1 | GAP | tables/SEACLIPS_CI_GAP_RUN_20261128_110351176_20261128T110439.csv | 3 | 24 | 0 |  | 0 | bytes =; text =; order = |
| m1l2 | SUMMARY | tables/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv | 12 | 300 | 0 |  | 0 | bytes =; text =; order = |
| m1l2 | STRAT | tables/SEACLIPS_CI_STRAT_RUN_20261128_110351176_20261128T110439.csv | 48 | 1488 | 0 |  | 0 | bytes =; text =; order = |
| m1l2 | GAP | tables/SEACLIPS_CI_GAP_RUN_20261128_110351176_20261128T110439.csv | 3 | 24 | 0 |  | 0 | bytes =; text =; order = |

| stage | table | locked file sha256 (verified before comparison) | reproduced file sha256 |
|---|---|---|---|
| d10a | COUNTS | 7fc02474902208579a0f9072c92a5d9920b1a4e8a9b1cb45f37df0b09fa6c26c | 7fc02474902208579a0f9072c92a5d9920b1a4e8a9b1cb45f37df0b09fa6c26c |
| d10a | PERFRAME | 90031a6afd486fe87d646396b6a98940586a0c18b5d69b3bc1473a1748568dfd | 90031a6afd486fe87d646396b6a98940586a0c18b5d69b3bc1473a1748568dfd |
| a2 | COUNTS | acad68e3cdfebffb94f839f351acaea85e84764a961dc03c468a6061d6aed357 | acad68e3cdfebffb94f839f351acaea85e84764a961dc03c468a6061d6aed357 |
| a2 | PERFRAME | 51f6c5933f106742bb77b8f13d9e17b743501eafacfcf3b722e46cbe6775787d | 5b3f924fa6baafd812f0bda40ff41fe7686fd6a8e7c01ae77286ff6c86e88a3b |
| a2 | GATES | 5095536ff3af589f487571d4debe854454ce50aa1a20208b684219b4f2d0c3cf | 5095536ff3af589f487571d4debe854454ce50aa1a20208b684219b4f2d0c3cf |
| a2 | GATES_JSON | 8a369ab00863e0c60d5430d1b05634f64ed10097f77b5b43aafb6af698f41c1a | 8a369ab00863e0c60d5430d1b05634f64ed10097f77b5b43aafb6af698f41c1a |
| a2 | DESC | 1179044c527ccd10f75df9ab59b94ddf8d6982e715dbe856aead85a96aa15921 | 1179044c527ccd10f75df9ab59b94ddf8d6982e715dbe856aead85a96aa15921 |
| s105 | SUMMARY | 602ab92f9c0bd6e8526961069b05ac2bf1a994794d7a96bb1711a51076dad8d8 | 602ab92f9c0bd6e8526961069b05ac2bf1a994794d7a96bb1711a51076dad8d8 |
| s105 | PERVIDEO | 2e58560a5626a75104f996f9b9d0e4ca08912907cc65323d901ec06dcc6295cd | 2e58560a5626a75104f996f9b9d0e4ca08912907cc65323d901ec06dcc6295cd |
| s106 | PLUS_COUNTS | 925293d7768c1be6fd74670ebc2486908ea300d8c2dd13ba8cd5b117641cb90b | 925293d7768c1be6fd74670ebc2486908ea300d8c2dd13ba8cd5b117641cb90b |
| s106 | FP_OVERLAP | 53c683e4bc2c334ba3b1f671857521c549b99fa6f98c2f477feab9a6aa4e461d | 53c683e4bc2c334ba3b1f671857521c549b99fa6f98c2f477feab9a6aa4e461d |
| s106 | GT_COVERAGE | f47922aa84aa44c7c4f5a12aa60d04049ab72882da6bc66aeae808467bcaa974 | f47922aa84aa44c7c4f5a12aa60d04049ab72882da6bc66aeae808467bcaa974 |
| s106 | RANKS | b214b9829fc3b0fc488b92f06bf9cc905f2dcb96e858482e5e3d03ce57cf2c11 | b214b9829fc3b0fc488b92f06bf9cc905f2dcb96e858482e5e3d03ce57cf2c11 |
| s106 | ALIGN | 619dafee99235818d279bf7bc9cc5d2bee07912601d96f5c8bb43b8397716b9a | 619dafee99235818d279bf7bc9cc5d2bee07912601d96f5c8bb43b8397716b9a |
| s106 | CONFIG | 2494c63479da79accc0f9ff0bf7a4995419cca56eee67fb1d30eeed6b24375c3 | 4131d762920246cbbc8e339520c0f399250544c8412bf7745519e3fe8742a4f6 |
| d1 | SUMMARY | cc8d55194bc36f72d811900ca77955edb366bd0c59e42ebbcb21720472c7d30a | cc8d55194bc36f72d811900ca77955edb366bd0c59e42ebbcb21720472c7d30a |
| d1 | READING | bb2e74eec74cfaf11c5681ec97bcab264c6ba5e83ec41095a83a3bcc6fe603b2 | bb2e74eec74cfaf11c5681ec97bcab264c6ba5e83ec41095a83a3bcc6fe603b2 |
| d1 | PERUNIT | a629b903ae0a66eda04eb43df6b1416986be508569d549e9aa0ee90a74b0393a | a629b903ae0a66eda04eb43df6b1416986be508569d549e9aa0ee90a74b0393a |
| d1 | SIXWIN | 4f91c2597346698c97948a3acee705595dc109babd1f2e8b2ed613b31890a38a | 4f91c2597346698c97948a3acee705595dc109babd1f2e8b2ed613b31890a38a |
| m1 | SUMMARY | bb8c82aa69c800c28c0efb332c8fdf462f59ab3ad5249e6ac0af4e33df810c0b | bb8c82aa69c800c28c0efb332c8fdf462f59ab3ad5249e6ac0af4e33df810c0b |
| m1 | STRAT | 519550163bfc69b8fae07bf2de6fa23a0544e4c6e08f353d48a2aba01c7b4b7a | 519550163bfc69b8fae07bf2de6fa23a0544e4c6e08f353d48a2aba01c7b4b7a |
| m1 | GAP | c2ee24d38bccd2dbdd4d915aa56fca20dd58bb34e78ecaf148b4da00c24d74ad | c2ee24d38bccd2dbdd4d915aa56fca20dd58bb34e78ecaf148b4da00c24d74ad |
| m1l2 | SUMMARY | bb8c82aa69c800c28c0efb332c8fdf462f59ab3ad5249e6ac0af4e33df810c0b | bb8c82aa69c800c28c0efb332c8fdf462f59ab3ad5249e6ac0af4e33df810c0b |
| m1l2 | STRAT | 519550163bfc69b8fae07bf2de6fa23a0544e4c6e08f353d48a2aba01c7b4b7a | 519550163bfc69b8fae07bf2de6fa23a0544e4c6e08f353d48a2aba01c7b4b7a |
| m1l2 | GAP | c2ee24d38bccd2dbdd4d915aa56fca20dd58bb34e78ecaf148b4da00c24d74ad | c2ee24d38bccd2dbdd4d915aa56fca20dd58bb34e78ecaf148b4da00c24d74ad |
