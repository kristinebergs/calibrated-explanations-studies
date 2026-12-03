# Follow-up analyses E1–E3: results

Protocols:

* `PROTOCOL_FOLLOWUP.md` (exploratory) was fixed before any E1–E3 result.
* `PROTOCOL_CONFIRMATORY.md` was fixed after the exploratory results and
  before fresh data.

The original regret result in `RESULTS.md` (protocol fixed internally before analysis; not externally registered) is unchanged.

Outputs are in `evidence/usefulness_followup/`, including the LaTeX tables
`table_purpose_suitability.tex`, `table_reliability.tex` and
`table_sensitivity.tex`. Unless stated otherwise, figures below are for
calibration size 100, as percentages, with 20 replicates.

**CE version (protocol deviation).** The protocols name CE 0.11.3. The figures
below are from a rerun of the otherwise unchanged protocols with CE 1.1.1, which fixes a categorical-alternative defect in CE 0.11.3. The
CE 0.11.3 figures are in Git at commit `203927e`; no conclusion differs.


## 0. Oracle validation

* **Target class.** The factual C_0 equals the calibrated P(y = 1) of the
  test case exactly. In every unit (40 exploratory and 10 confirmatory), every
  stored candidate coordinate C_j was reproduced as the mean calibrated
  P(y = 1) over the instances CE evaluated, with a maximum error of 0. Single
  features and conjunctions both refer to the positive class. The original
  oracle also used P(y = 1), so orientation was consistent.
* **CE semantics.**
  * A numeric condition `x_k < b` (or `> b`) is evaluated by CE at the
    25/50/75th percentiles of the calibration values beyond the exact factual
    bin boundary b.
  * A conjunction uses the Cartesian product of its conjuncts' points.
  * A categorical condition uses its category (in CE 0.11.3, single-feature
    categorical alternatives were mislabelled; see below).
* **Two oracles.**
  * `q_cond` is the population conditional expectation of the stated
    condition, used for purpose suitability.
  * `q_ce` is the true probability at CE's own points, used for estimation
    error.
  * The estimand gap is small relative to CE estimation error. Mean
    abs(q_ce − q_cond) is 0.011–0.020, against mean abs(C − q_ce) of
    0.114–0.125.
* **CE 0.11.3 defect (fixed in CE 1.1.1).** In CE 0.11.3, single-feature
  categorical alternatives whose label follows the factual category reported
  the previous category's prediction, and the last category was never
  reported (1.2–2.6% of synthetic candidates; excluding them changed no E1/E2
  figure by more than 1.04 points). With CE 1.1.1 every candidate is
  reproduced at its stated category, so no candidate is mislabelled and the
  `*_no_label_shift` outputs equal the main ones.

## E1: purpose-conditioned suitability

**Comparison 1: identical eligible sets, different rankings (conditional
success).**

* Purpose-matched prediction-only (PO) is equal to or slightly better than
  the article's signed ranking (AR). AR − PO ranges from −3.5 to +1.2 points.
  Several intervals at calibration 100 exclude 0: reinforcement −2.4
  [−3.9, −1.1] single.
* AR − IP (Stępka-inspired L1 ideal point) ranges from −0.8 to +7.4 points
  for challenge and reinforcement. It is positive with an interval excluding 0
  in 6 of 8 comparisons; e.g. challenge, conjunctive +5.2 [3.7, 6.7].
* AR is better than the purpose-blind minimum-width ranking (B0) by +6.1 to
  +16.7 points.
* For review, rankings within the potential set are nearly
  indistinguishable: differences ≤ 1.2 points, and only one of 16 intervals
  (AR − PO, calibration 500, conjunctive) excludes 0.

**Comparison 2: identical ranking, with and without purpose eligibility.**

* Eligibility always raises conditional success. For AR on challenge it rises
  from 65.2 to 82.1 single-feature (+17.0 [15.1, 19.0]) and from 88.1 to 91.9
  conjunctive.
* The cost is abstention. Challenge eligible sets are empty for 24.3%
  (single) and 4.9% (conjunctive) of cases; review sets for 39.7% and 17.2%.
* Overall success therefore depends on how purpose-oriented the ranking
  already is:
  * With purpose-oriented rankings (PO, AR for challenge and reinforcement),
    eligibility lowers overall success by 0.7–4.7 points.
  * For PO-review (boundary proximity) it lowers overall success by 7.7–11.8
    points.
  * With weakly oriented rankings, eligibility raises overall success. For IP
    on challenge and reinforcement it adds +5.9 to +14.6 points. For AR-review
    (w = 0) it adds +5.8 single and +17.9 conjunctive.
  * For AR on reinforcement the overall-success intervals include 0.

**Confirmatory C1** (fresh replicates 1000–1009; challenge, single-feature, AR
conditional success, eligible minus all candidates): **+15.6 [12.6, 19.5]**,
higher in all 10 replicates. **Confirmed.** With CE 1.1.1 the same fresh replicates
(seeds 6000–6009, identical data) were regenerated after the CE 0.11.3
confirmatory result was known. The CE 1.1.1 figures are therefore a
re-execution of the confirmatory check, not a second independent
confirmation.

## E2: post-selection reliability (q = q_ce)

Cases are those whose purpose-eligible set contains a strictly ensured
candidate.

* **Width does not track error.** Within candidate sets, the Spearman
  correlation between width and abs(C − q_ce) is −0.003 [−0.044, 0.035]
  (conjunctive) and −0.013 [−0.057, 0.030] (single) at calibration 100. At
  calibration 500 it is −0.07 / −0.06, i.e. narrower intervals were slightly
  *less* accurate.
* **Minimum-width selection is no more accurate than random selection.** It
  is 0.0 to +0.9 points worse, never better, and 1.7–3.7 points worse than
  PO.
* **Prediction-oriented selectors.** PO and AR have 1.3–2.9 points lower
  absolute error than random selection. AR and PO differ by at most 0.4
  points. IP lies between random and AR.
* **Signed error** (optimism) is small: −0.016 to +0.022. Reinforcement
  selections are slightly optimistic and challenge selections close to zero.
* **Strict ensured eligibility.** Restricting selection to U_j < U_0 always
  narrows the selected interval, by 0.3–2.1 points. In the exploratory data
  it *increased* the absolute error of every ranked selector, by +0.4 to +1.4
  points, and left random selection unchanged.

**Confirmatory C2** (fresh replicates; challenge, single-feature, AR, ensured
minus not): **+0.22 [−0.06, +0.56]** points. **Not confirmed.** The defensible
statement is that strict ensured eligibility did not improve the reliability
of the selected estimate. The exploratory indication of harm did not
replicate.

## E3: sensitivity and mechanism

* **Weight grid** (|w| = 0 … 1, purpose direction). Conditional success
  increases and estimation error decreases monotonically from w = 0 and
  plateau from about |w| = 0.5. Single-feature challenge rises from 76.1 at
  w = 0 to 82.1 at 0.5 and 82.8 at 1. No weight is selected from this.
* **Boundary and review radius** (τ ∈ {0.4, 0.5, 0.6}; r ∈ {0.05, 0.10,
  0.15}). The E1 pattern is unchanged. Eligibility raises conditional success
  for all τ. Review success scales with r.
* **Calibration size 500.** The pattern matches calibration 100. AR − PO
  stays within about ±1 point (−1.1 to +1.2). The review empty rate rises
  (71.7% single)
  because intervals are narrower and span 0.5 less often.
* **Normalisation.**
  * Within one normalisation, AR and the L1/L2/L∞ ideal points differ by at
    most 1.2 points.
  * Between normalisations (raw vs eligible-set vs front), success changes by
    up to 7.6 points.
  * AR with front normalisation and L1 IP chose the same candidate in all
    14,187 cases, confirming the analytical equivalence S = 1 − d_L1 / 2.
  * The E1 gap between AR (raw coordinates) and IP is therefore a
    normalisation effect, not a scalarisation effect.
* **Regret decomposition** (original experiment, c = 0.5). The totals
  reproduce `RESULTS.md` exactly. Single-feature selection loss / decision
  loss is P 0.027 / 0.022, A 0.033 / 0.023 and I 0.041 / 0.024. A's
  disadvantage relative to P arises in both candidate choice and the
  act/abstain step.

## Interpretation and limits

In this simulation, the contribution of the selection layer lies in
**purpose-based eligibility**. Specifying the explanatory purpose and applying
the manuscript's type eligibility makes returned explanations markedly more
likely to serve that purpose (confirmed). It does so by abstaining when no
eligible candidate exists, so overall success can fall when the ranking is
already purpose-oriented. Weighting calibrated interval width in the ranking
did not improve purpose success or estimate reliability. Venn–Abers width was
essentially unrelated to the error of an alternative's estimate within a
candidate set, and strict ensured eligibility did not make selected estimates
more reliable.

These are results for one known data-generating process, one learner and
CE 1.1.1 (the CE 0.11.3 run gave the same conclusions). They do not measure human decisions, real-world recourse or
coverage. Venn–Abers widths are not treated as coverage intervals.
