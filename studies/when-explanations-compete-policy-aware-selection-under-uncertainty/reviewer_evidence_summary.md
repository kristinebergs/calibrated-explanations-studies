# Reviewer evidence status

This file records what the repository can demonstrate for [*When Explanations Compete*, arXiv:2410.05479v2](https://arxiv.org/html/2410.05479v2). The benchmark in Appendix B has 5 binary, 12 multiclass, and 24 regression datasets. The full schedule is implemented but has **not** been run here. No table below is a verified manuscript result.

| Reviewer concern | Implemented evidence | Current status |
| --- | --- | --- |
| Table 7 aggregation and tie handling | `table7.csv`, `table7.tex`, and dataset-level `table7_details.json`; optimal-set disagreement with stated tolerance; duplicate-key rejection | Synthetic tests and tiny real-data smoke only. The old 28.7% first-maximizer figure must be replaced after a full run. |
| R1.5 stability | Fixed three-seed, 100/300/500-calibration schedule over Appendix B; matched Random Forest and linear-family check on three representative datasets; `robustness_blocks.csv`, `robustness_datasets.csv`, `robustness_summary.csv` | Two-seed and three-size smoke runs completed; full schedule absent. Seeds and thresholds are repeated observations within datasets. |
| R1/R2 positioning against Stępka et al. | `ideal_point_selection.csv` and method note compare a two-dimensional ideal point and article score on the same CE candidates, coordinates, and type-based eligibility | Selection behavior only. No reproduction of the ensemble generators, feasibility criteria, or independent quality/decision-utility measure. |
| Explanation purpose and empty results | `eligibility.csv` counts candidates before/after type-based rules, empty sets, and multi-candidate sets | Calculable from saved CE records. No domain feasibility or actionability metadata were supplied. |
| Plain-regression scaling sensitivity | `normalization_sensitivity.csv` removes each unselected candidate in a small representative dataset and recomputes within-eligible-set scaling | Small post-hoc demonstration; no claim of general prevalence. |
| δ-CLUE transfer | No new implementation | The imported ZIP and available study material do not supply a reproducible δ-CLUE run/configuration. The manuscript must supply its provenance, configuration, and outputs or qualify the transfer claim. |

## Verification performed

The nine small synthetic unit tests check score endpoints, optimal-set ties and order invariance, missing/nonfinite scores, duplicate keys, one-pass exporter collection, threshold grouping, optional screening, type-based eligibility, and normalization sensitivity. The legacy exporter runs on the new small results. The developer environment completed real-data smoke runs on diabetes (binary), wineR (multiclass), and abalone (plain and thresholded regression), including both explanation modes, two seeds, calibration sizes 100/300/500, and the alternative linear model family. A separate two-case California Housing smoke completed with the reference Random Forest despite missing feature entries. These runs check execution and format, not benchmark-wide reproducibility.

For the seed-42, calibration-100 smoke, the revised Table 7 contains one dataset per task and mode. The case counts are 2 binary, 8 multiclass, 2 plain-regression, and 6 thresholded-regression case-threshold observations per mode. The eight disagreement percentages are 0, 0, 37.5, 37.5, 100, 100, 0, and 16.7 in task/mode order. These are **preliminary software checks**, too small for a manuscript table or meaningful dataset-bootstrap interval. Synthetic test values are not empirical findings.

## Claims and remaining work

The code supports a reproducible calculation of task-specific policy sensitivity and documents the tie-aware definition. Tiny real-data checks show that the implementation can produce different selections, empty eligible sets, and changed selections after removing unselected plain-regression candidates. They do not establish prevalence, superiority, explanation quality, human decision benefit, or post-selection coverage.

Run the full 41-dataset schedule in the pinned Python/CE environment, inspect skipped or failed datasets and software semantics, archive the generated result files, and regenerate Table 7 and robustness summaries before editing empirical claims. Report changed numbers honestly; do not tune calculations to recreate 28.7%. The manuscript must update Table 7's caption/method, the old first-maximizer and dataset-setting-block aggregation description, R1.5 stability discussion, the limited Stępka comparison, eligibility-versus-feasibility language, and the δ-CLUE provenance gap. Any assertion about human utility or post-selection coverage needs a separate valid experiment.
