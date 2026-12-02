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
  * A categorical condition uses its category. The exception is CE 0.11.3's
    single-feature mislabelling (below).
* **Two oracles.**
  * `q_cond` is the population conditional expectation of the stated
    condition, used for purpose suitability.
  * `q_ce` is the true probability at CE's own points, used for estimation
    error.
  * The estimand gap is small relative to CE estimation error. Mean
    abs(q_ce − q_cond) is 0.015–0.022, against mean abs(C − q_ce) of
    0.115–0.124.
* **CE 0.11.3 defect.** Single-feature categorical alternatives whose label
  follows the factual category report the previous category's prediction.
  The alternative for the last category is never reported. This affects
  1.2–2.6% of synthetic candidates. Excluding them changes no E1/E2 figure by
  more than 1.04 points.

## E1: purpose-conditioned suitability

**Comparison 1: identical eligible sets, different rankings (conditional
success).**

* Purpose-matched prediction-only (PO) is equal to or slightly better than
  the article's signed ranking (AR). AR − PO ranges from −3.0 to +0.3 points.
  Several intervals at calibration 100 exclude 0: reinforcement −2.2
  [−3.6, −1.0] single.
* AR − IP (Stępka-inspired L1 ideal point) ranges from −0.3 to +6.6 points
  for challenge and reinforcement. It is positive with an interval excluding 0
  in 6 of 8 comparisons; e.g. challenge, conjunctive +5.1 [3.9, 6.3].
* AR is better than the purpose-blind minimum-width ranking (B0) by +5.5 to
  +13.2 points.
* For review, all rankings within the potential set are indistinguishable:
  differences ≤ 0.6 points, every interval includes 0.

**Comparison 2: identical ranking, with and without purpose eligibility.**

* Eligibility always raises conditional success. For AR on challenge it rises
  from 65.8 to 83.0 single-feature (+17.3 [15.3, 19.3]) and from 85.7 to 91.4
  conjunctive.
* The cost is abstention. Challenge eligible sets are empty for 24.7%
  (single) and 7.7% (conjunctive) of cases; review sets for 43.4% and 22.5%.
* Overall success therefore depends on how purpose-oriented the ranking
  already is:
  * With purpose-oriented rankings (PO, AR for challenge and reinforcement),
    eligibility lowers overall success by 1.2–5.3 points.
  * For PO-review (boundary proximity) it lowers overall success by 9.6–13.1
    points.
  * With weakly oriented rankings, eligibility raises overall success. For IP
    on challenge and reinforcement it adds +6.7 to +15.1 points. For AR-review
    (w = 0) it adds +4.2 single and +16.0 conjunctive.
  * For AR on reinforcement the overall-success intervals include 0.

**Confirmatory C1** (fresh replicates 1000–1009; challenge, single-feature, AR
conditional success, eligible minus all candidates): **+16.2 [13.2, 20.0]**,
higher in all 10 replicates. **Confirmed.**

## E2: post-selection reliability (q = q_ce)

Cases are those whose purpose-eligible set contains a strictly ensured
candidate.

* **Width does not track error.** Within candidate sets, the Spearman
  correlation between width and abs(C − q_ce) is 0.006 [−0.034, 0.045]
  (conjunctive) and −0.010 [−0.056, 0.035] (single) at calibration 100. At
  calibration 500 it is −0.07 / −0.06, i.e. narrower intervals were slightly
  *less* accurate.
* **Minimum-width selection is no more accurate than random selection.** It
  is +0.1 to +0.7 points worse, never better, and 1.5–3.5 points worse than
  PO.
* **Prediction-oriented selectors.** PO and AR have 1.2–2.8 points lower
  absolute error than random selection. AR and PO differ by at most 0.4
  points. IP lies between random and AR.
* **Signed error** (optimism) is small: −0.015 to +0.027. Reinforcement
  selections are slightly optimistic and challenge selections close to zero.
* **Strict ensured eligibility.** Restricting selection to U_j < U_0 always
  narrows the selected interval, by 0.25–1.9 points. In the exploratory data
  it *increased* the absolute error of every ranked selector, by +0.4 to +1.4
  points, and left random selection unchanged.

**Confirmatory C2** (fresh replicates; challenge, single-feature, AR, ensured
minus not): **+0.14 [−0.10, +0.39]** points. **Not confirmed.** The defensible
statement is that strict ensured eligibility did not improve the reliability
of the selected estimate. The exploratory indication of harm did not
replicate.

## E3: sensitivity and mechanism

* **Weight grid** (|w| = 0 … 1, purpose direction). Conditional success
  increases and estimation error decreases monotonically from w = 0 and
  plateau from about |w| = 0.5. Single-feature challenge rises from 77.5 at
  w = 0 to 83.0 at 0.5 and 83.4 at 1. No weight is selected from this.
* **Boundary and review radius** (τ ∈ {0.4, 0.5, 0.6}; r ∈ {0.05, 0.10,
  0.15}). The E1 pattern is unchanged. Eligibility raises conditional success
  for all τ. Review success scales with r.
* **Calibration size 500.** The pattern matches calibration 100. AR − PO
  shrinks to within ±1 point. The review empty rate rises (73.4% single)
  because intervals are narrower and span 0.5 less often.
* **Normalisation.**
  * Within one normalisation, AR and the L1/L2/L∞ ideal points differ by at
    most about 0.5 points.
  * Between normalisations (raw vs eligible-set vs front), success changes by
    up to 5 points.
  * AR with front normalisation and L1 IP chose the same candidate in all
    14,010 cases, confirming the analytical equivalence S = 1 − d_L1 / 2.
  * The E1 gap between AR (raw coordinates) and IP is therefore a
    normalisation effect, not a scalarisation effect.
* **Regret decomposition** (original experiment, c = 0.5). The totals
  reproduce `RESULTS.md` exactly. Single-feature selection loss / decision
  loss is P 0.026 / 0.020, A 0.030 / 0.022 and I 0.040 / 0.023. A's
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
CE 0.11.3. They do not measure human decisions, real-world recourse or
coverage. Venn–Abers widths are not treated as coverage intervals.
