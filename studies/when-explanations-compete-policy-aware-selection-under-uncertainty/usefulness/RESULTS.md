# Controlled application experiment: results

Protocol: `PROTOCOL.md`, fixed before any comparative result. One deviation:
the protocol names CE 0.11.3, and the reported run uses CE 1.1.1 (see the CE
version note below). Everything else follows the protocol.
All 40 units completed: 20 replicates × calibration 100 and 500, with no
failures. Files are in `evidence/usefulness/`: `usefulness_contrasts.csv`,
`usefulness_summary.csv`, `usefulness_replicates.csv`,
`usefulness_coverage.csv` and `usefulness_manifest.json`.

**CE version.** The figures below are from a rerun of the unchanged protocol
with CE 1.1.1, which fixes a categorical-alternative defect in CE 0.11.3. The
CE 0.11.3 figures are in Git at commit `203927e`; no conclusion differs.

Per replicate, about 61 of 100 test cases have C_0 < 0.5 at calibration 100
(58 at 500). That is 1,216 and 1,168 cases in total. Empty eligible sets were
rare and are excluded for all selectors alike. At calibration 100 there were 3
single-feature and 2 conjunctive empty cases; at 500 there were none. Evaluable
cases had 5.1 single-feature and 13.4 conjunctive eligible candidates on
average at calibration 100.

## Confirmatory contrasts (calibration 100, single-feature, decision regret at c = 0.5)

| Contrast | Mean difference | 95% CI (replicate bootstrap) | Lower / higher in replicates | Verdict |
| --- | --- | --- | --- | --- |
| A (w=0.5) − P (w=1) | +0.0069 | [+0.0032, +0.0111] | 3 / 16 (1 equal) | A **higher** regret than prediction-only |
| A (w=0.5) − I (Stępka L1) | −0.0094 | [−0.0151, −0.0043] | 14 / 6 | A lower regret than ideal point |

Mean regret levels at calibration 100 (single / conjunctive): P 0.049 / 0.051,
A 0.056 / 0.069, I 0.065 / 0.145, uncertainty-only (w = 0) 0.114 / 0.212.

## Secondary outcomes (descriptive)

* **Oracle success q of the chosen condition.** At calibration 100, P > A > I
  in both modes. Single-feature means are 0.563, 0.552 and 0.530. A − P is
  −0.011 [−0.016, −0.007].
* **Calibration 500.** A and P are indistinguishable. A − P regret is +0.0014
  [−0.0006, +0.0037] single and +0.0006 [−0.0015, +0.0025] conjunctive. A stays
  better than I.
* **Post-selection estimation error.** The chosen candidate's stated C exceeds
  its oracle value on average (optimism +0.02 to +0.06 single-feature) for
  every selector. Choosing narrower intervals did not reduce the error:
  |C − q| is 0.127 for A and 0.124 for P at calibration 100. The ideal-point
  selector has lower optimism than A and P in single-feature mode, at the cost
  of lower q.
* **Harmful actions** (act on C ≥ 0.5 although q < 0.5). Differences between
  A and P are inconclusive at calibration 100: +0.005 [−0.003, +0.013] single,
  and at calibration 500: −0.002 [−0.006, +0.003] conjunctive.
* Costs c = 0.3 and 0.7 show the same ordering (P ≤ A < I < w = 0).

## Interpretation

In this known DGP, with this decision rule and oracle, the evidence does not
support practical benefit from weighting calibrated interval width in
selection. Prediction-only ranking yields equal or slightly lower oracle regret
than the article's w = 0.5. The difference is small, at about 0.7–1.8
percentage points of expected utility at calibration 100, and vanishes at
calibration 500. Both beat the uncertainty-aware ideal-point selector, whose
front normalisation gives width a large effective weight. A plausible reading
is that here the Venn-Abers interval width of an alternative carries little
information about the error of its stated estimate relative to the oracle. The
experiment does not isolate this.

The result is specific to one simulated DGP, one learner and one decision rule
that acts on the stated estimate. It does not measure human decisions, causal
recourse in real domains, or post-selection coverage. It does not show that
uncertainty-aware selection is harmful in general. It shows that this
experiment provides no evidence of a utility benefit.

## Note added after the follow-up (estimand validation)

`oracle_alignment.py` later verified the orientation and semantics this
analysis relies on. C_0 and every C_j are calibrated P(y = 1). CE evaluates a
stated condition at calibration quartiles, not over the full conditional
distribution. The oracle used here (`q_cond`, the stated condition) differs
from CE's own estimand (`q_ce`) by a mean absolute 0.011–0.020, small next to
CE's estimation error of 0.114–0.125. The regret values above are reproduced
exactly by the decomposition in `RESULTS_FOLLOWUP.md` (section E3). The
findings and their interpretation are unchanged.
