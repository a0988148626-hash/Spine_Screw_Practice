# Changelog

This file summarizes the project's milestones. The detailed narrative,
including negative results and known limitations for each step, lives in
`README.md`; this file is a navigational index into that history, not a
replacement for it.

## v9 — Statistical validation, tests, CI, and JOSS preparation (2026-12)

- Added `tools/compare_methods_stats.py`: paired Wilcoxon signed-rank tests,
  case-level bootstrap confidence intervals, and Holm-Bonferroni correction
  across metrics and spinal regions, to back the own-vs-TotalSegmentator
  comparison with proper statistics instead of point estimates alone.
- Re-ran the full VerSe'19 validation benchmark for both backends and found
  that all 12 metric-by-region comparisons were significant after
  correction.
- Discovered and fixed a serious silent-failure bug: a `torch`/`timm`
  version mismatch made the TotalSegmentator backend crash internally on
  every case while its wrapping subprocess still exited with code 0,
  causing every label to fall back to the `own` baseline without any
  reported error. Documented the fix and a sanity check for future runs.
- Added a `tests/` suite (unit tests for `src/metrics.py`, `src/plan.py`,
  `src/segment.py`, `tools/compare_methods_stats.py`, plus an end-to-end
  smoke test on synthetic data) and a GitHub Actions CI workflow.
- Added `LICENSE` (MIT) and `paper/` (JOSS submission draft).
- Fixed a CI failure: added `pytest.ini` with `pythonpath = .`, since the
  workflow invoked `pytest` directly (not `python -m pytest`), so
  `tests/` could not import `src`/`tools` without it.
- Published a tagged release and enabled Zenodo archival, making the
  repository public
  ([10.5281/zenodo.25454239](https://doi.org/10.5281/zenodo.25454239)).
- Added `reports/results_explainer.html`, an interactive chart article
  covering this project's own version history (segmentation accuracy
  evolution, the TotalSegmentator comparison, and the abandoned
  pedicle-safe-angle check), in the same style later reused for the
  `disc-herniation-practice` / `hip_joint_practice` / `kvasir-polyp-practice`
  sister projects' own explainer articles.

## v8 — TotalSegmentator as the default segmentation backend

`batch_run.py` and `src/pipeline.py` gained a `--backend` switch
(`totalsegmentator` by default, `own` to fall back to the from-scratch
HU-threshold-plus-ellipsoid method). Full 355-row revalidation on VerSe'19:
dice 0.560 → 0.832, entry-point error 17.1 → 6.8 mm, direction error
6.9° → 1.6°. See README section "v8：TotalSegmentator 成為正式流程的預設分割".

## v7 — TotalSegmentator comparison experiment

Added `tools/evaluate_totalsegmentator.py` and
`tools/evaluate_totalsegmentator_planning.py` to compare the pretrained
TotalSegmentator model against the own segmentation method on the same
VerSe'19 cases, as a standalone experiment before it became the pipeline
default in v8. See README section "用 TotalSegmentator 驗證『換掉分割方法』的改善空間".

## v6 — Whole-spine trajectory direction estimate

Replaced single-vertebra PCA direction estimation with a neighbour-tangent
method (direction estimated from the line between each vertebra's two
neighbouring centroids), reducing the real-data direction-error median from
17.6° to 1.9°. See README section "整條脊柱走向取代單一椎體 PCA（v5 → v6）".

## v5 — Cervical-specific segmentation parameters

Calibrated separate `bone_hu`/`max_radius_mm`/`posterior_stretch`
parameters for cervical vertebrae (C1–C7) using a held-out train/test split,
after finding the lumbar/thoracic-tuned defaults performed far worse on the
smaller cervical vertebrae. See README section "頸椎專用參數校準（v4 → v5）".

## v4 and earlier — Initial pipeline and real-data validation

The initial HU-threshold-plus-connected-component segmentation, PCA-based
screw planning, dice/HD95/entry-error/direction-error metrics, and the
first real-data validation and recalibration against VerSe'19. See README
sections "分割演算法與真實資料驗證" and "限制" for the full, honest account
of what was found and changed at this stage, including the segmentation
approach's known ceiling on cervical vertebrae that v5 later addressed.
