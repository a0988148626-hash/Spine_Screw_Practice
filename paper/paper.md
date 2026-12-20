---
title: 'spine_screw_practice: An Open, Statistically Validated Benchmark Pipeline for Vertebra Segmentation and Pedicle Screw Trajectory Planning on CT'
tags:
  - Python
  - medical imaging
  - computed tomography
  - spine surgery
  - image segmentation
  - surgical planning
  - benchmarking
authors:
  - name: 'Ryan Pan'
    affiliation: 1
affiliations:
  - index: 1
    name: Independent Researcher
date: 20 December 2026
bibliography: paper.bib
---

# Summary

`spine_screw_practice` is a small, dependency-light Python pipeline that takes a
spine CT scan and a vertebra segmentation mask, estimates a pedicle screw entry
point and trajectory for each vertebra, and scores the result against a known
ground truth. It was built around the public VerSe'19 vertebra labelling and
segmentation benchmark [@Sekuboyina2021; @Loffler2020; @Liebl2021] and supports
two interchangeable segmentation back-ends: a from-scratch, purely numerical
HU-threshold-plus-ellipsoid approximation, and the pretrained,
nnU-Net-based [@Isensee2021] TotalSegmentator model [@Wasserthal2023]. A
single command-line tool, `batch_run.py`, runs either back-end over an entire
dataset and writes per-case dice, 95th-percentile Hausdorff distance, screw
entry-point error, and screw direction error to a CSV file. A companion tool,
`tools/compare_methods_stats.py`, then compares two such CSVs with a paired
Wilcoxon signed-rank test, case-level bootstrap confidence intervals, and
Holm-Bonferroni correction across metrics and spinal regions, so that a claim
like "method B is better than method A" is backed by a significance test
rather than by eyeballing two numbers.

# Statement of need

Comparing segmentation back-ends for a downstream surgical-planning task is a
common need when deciding whether to adopt a pretrained model in place of a
hand-built pipeline, but doing this comparison *correctly* is easy to get
wrong in ways that are not obvious from the output alone. Two failure modes
motivated this software directly. First, a purely visual or point-estimate
comparison ("0.56 vs 0.83 dice") gives no sense of whether the gap could be
sampling noise, and a naive bootstrap that resamples individual vertebra rows
instead of whole cases silently underestimates the variance, because multiple
vertebrae from the same patient are correlated. Second, and more seriously,
a benchmark harness that is designed to be *robust* to a failing back-end —
by falling back to a baseline method on failure, so that one bad case does
not abort an entire batch — can fail *silently* if the underlying model
crashes without raising an error that the harness can detect: every case
quietly falls back to the baseline, the run reports 100% success, and the
two methods being "compared" turn out to be the same method evaluated twice.
This is not a hypothetical: it is exactly what happened during the
development of this software (a `torch`/`timm` version mismatch made the
pretrained back-end crash internally while its wrapping subprocess still
exited with code 0), and it was caught only by independently hashing the two
output files. `spine_screw_practice` packages the fix, the statistical
methodology that should accompany this kind of comparison, and a written
record of the failure mode itself, so that others building or evaluating
similar segmentation-swap experiments do not have to rediscover either the
correct statistics or this specific silent-failure trap.

The intended audience is researchers and engineers prototyping or evaluating
image-based surgical-planning pipelines, and instructors or self-learners who
want a complete, inspectable, non-black-box example of how a segmentation
model, a geometric planning step, and a statistically rigorous evaluation fit
together on real, public radiological data.

# State of the field

Vertebra segmentation on CT is a mature benchmarking area, anchored by the
VerSe challenge and dataset [@Sekuboyina2021; @Loffler2020; @Liebl2021], and
by general-purpose pretrained segmentation models such as
TotalSegmentator [@Wasserthal2023], which includes per-vertebra labels among
104 anatomical structures and is widely used as an off-the-shelf
segmentation back-end in other pipelines. Pedicle screw trajectory planning
itself is studied mostly either as proprietary functionality inside
commercial robotic spine-surgery guidance systems, which are not open source
and not independently benchmarkable, or as research prototypes (for example,
deep-learning screw-mask predictors integrated ad hoc into general medical
imaging toolkits) that are published as papers rather than released,
installable, reproducible software. To the author's knowledge, no small,
openly licensed package lets a user directly swap the segmentation back-end
feeding a screw-trajectory estimator and obtain a statistically validated
comparison of the downstream planning accuracy on a public dataset with one
command. `spine_screw_practice` does not claim to improve on
TotalSegmentator's segmentation accuracy, nor to propose a novel
trajectory-planning algorithm; its contribution is the reproducible
comparison harness itself, together with the statistical-testing layer and
the documented silent-failure trap described above.

# Software design

The pipeline is organized as: `src/segment.py` (the from-scratch HU-threshold
plus ellipsoid-fit segmentation baseline), `src/totalsegmentator_backend.py`
(a thin adapter that runs TotalSegmentator and remaps its class indices onto
VerSe label numbers), `src/pipeline.py` (`run_case_all_labels`, which loads a
case once, segments every vertebra with the selected back-end, and plans a
screw trajectory for each one using the direction estimation method validated
in earlier iterations of this project — the tangent line through each
vertebra's two neighbouring centroids, rather than a single-vertebra
principal-axis fit, which was found to be systematically unstable), and
`src/metrics.py` (dice, 95th-percentile Hausdorff distance, entry-point and
direction error). `batch_run.py` is the CLI entry point; it accepts
`--backend own` or `--backend totalsegmentator` and writes one row per
vertebra to a CSV. The per-label fallback to the baseline method on
segmentation failure is a deliberate design choice to keep large batch runs
robust, but, as described in the Statement of need, it has a sharp edge: it
cannot distinguish "this vertebra genuinely has no matching structure" from
"the model crashed in a way its own exit code did not report." The project's
documentation now states this explicitly and recommends a concrete sanity
check (diffing the output CSV against a known-baseline run) rather than
trusting a reported success count alone. `tools/compare_methods_stats.py`
is the statistical layer: it joins two `batch_run.py` outputs on case and
vertebra label, runs a paired Wilcoxon signed-rank test per metric and per
spinal region (cervical, thoracic, lumbar, and overall), computes
case-level bootstrap percentile confidence intervals for the mean and median
difference (resampling whole cases, not individual vertebra rows, to respect
the within-case correlation of multiple vertebrae), and applies
Holm-Bonferroni correction across the full family of comparisons.

# Research impact statement

This software has not yet been cited in, or used by, external published
work; it is a newly released, solo-developed project and this statement
makes no claim to the contrary. Its near-term significance rests on concrete,
checkable artifacts rather than aspiration: the full pipeline, from raw VerSe
CT download through to a Holm-Bonferroni-corrected statistical comparison, is
reproducible end to end with two documented commands on public data; the
headline comparison (own baseline vs. TotalSegmentator) is backed by a paired
non-parametric test and bootstrap confidence intervals across twelve
metric-by-region combinations, all significant in the same direction as the
raw point estimates; and the software's own development history, including a
concrete silent-failure bug in its benchmarking harness and the fix for it,
is preserved and documented rather than silently corrected. Each tagged
release is automatically archived by Zenodo with its own DOI (e.g.
[10.5281/zenodo.25454239](https://doi.org/10.5281/zenodo.25454239)), giving
the software a stable, citable record independent of this paper's own
review outcome. These are offered as evidence of reproducibility and of a
benchmarking methodology worth reusing, not as evidence of adoption that
does not yet exist.

# AI usage disclosure

This software's implementation, its documentation, the statistical-testing
code described above, and this paper were developed with substantial
assistance from Claude (Anthropic), used through the Claude Code agent across
multiple development sessions. All AI-assisted code was executed against the
real VerSe'19 dataset rather than accepted on inspection alone, and the
headline numerical claims in this paper (the dice, entry-error, and
direction-error comparisons and their associated p-values and confidence
intervals) were produced by rerunning the pipeline end to end during the
preparation of this submission, not copied from an earlier, unverified run.
The silent back-end failure described in the Statement of need was itself
caught during this verification step, by comparing checksums of two output
files that should have differed and did not. The author takes full
responsibility for the correctness of the released code and of the results
reported here.

# Acknowledgements

We thank the creators and maintainers of the VerSe dataset and challenge and
of TotalSegmentator for making their data and pretrained models openly
available for exactly this kind of independent, reproducible benchmarking.

# References
