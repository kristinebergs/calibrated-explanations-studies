# Exploratory follow-up analyses E1–E3: protocol

Written 2026-12-02 before any E1–E3 result was computed. It extends, and does
not replace, `PROTOCOL.md`. The original confirmatory regret analysis and its
negative result stay as reported in `RESULTS.md`. Everything below is
**exploratory** and reuses the 40 existing synthetic units. Candidates are
not regenerated. Any confirmatory follow-up is defined separately at the end.

## 0. Estimand validation (done before this protocol was written)

`oracle_alignment.py` refits each unit's model and checks two things. C_0 is
the calibrated P(y = 1) of the factual case. Every stored C_j is reproduced,
to within 1e-9, as the mean calibrated P(y = 1) over the instances CE 0.11.3
evaluated for that candidate. For a numeric region these are the 25/50/75th
calibration percentiles inside the region beyond the factual bin boundary. For
a conjunction they are the Cartesian product of the conjuncts' points. A
categorical condition uses its category. Two oracle values are then available
per candidate:

* `q_cond`: E[P(y=1|X) | X_K in R, X_-K = x_-K] under the population
  distribution. This is the truth about the **stated condition** and is used
  for purpose suitability (E1).
* `q_ce`: mean true P(y=1) at the **same instances CE evaluated**. This is
  CE's own estimand, used for estimation error (E2).

The difference q_ce − q_cond is an estimand gap and is never called
miscalibration. CE 0.11.3 mislabels some single-feature categorical
alternatives. When the factual category precedes the label, the reported
prediction belongs to the previous category. Such candidates are flagged
(`label_shift`). E1 evaluates their stated condition (what a user reads). E2
uses q_ce (what CE computed). Sensitivity analyses exclude them.

## 1. Common definitions

Boundary τ = 0.5 (E3 varies it). Factual side s = +1 if C_0 > τ and −1 if
C_0 < τ; cases with C_0 = τ are excluded. All test cases are used, in both
factual directions. Candidates are valid if C_j and U_j = h_j − l_j are
finite. Ties are broken by the smallest candidate index. Selectors never see
`q_cond`, `q_ce` or `true_factual_probability`. p_0 denotes the true
P(y = 1 | x) of the factual case.

| Purpose | Type eligibility (manuscript Table 2) | Selector direction d | Oracle success (q = q_cond) | Oracle quality |
| --- | --- | --- | --- | --- |
| Challenge | counter-oriented: (C_j − τ)(C_0 − τ) < 0 | −s | s(q − τ) < 0 | −s(q − τ) |
| Reinforcement | super-oriented: s(C_j − τ) > 0 and abs(C_j − τ) > abs(C_0 − τ) | +s | s(q − τ) > 0 and s(q − p_0) > 0 | s(q − p_0) |
| Review | potential: l_j ≤ τ ≤ h_j | none | abs(q − τ) ≤ r, with r = 0.1 | −abs(q − τ) |

## 2. Selectors (oriented by purpose; no oracle input)

* **B0, purpose-independent baseline:** article score with w = 0
  (minimum width) over all valid candidates. It uses neither purpose nor
  eligibility.
* **PO, purpose-matched prediction-only:** challenge and reinforcement use the
  article score with w = d (extreme C in direction d). Review uses boundary
  proximity, min abs(C_j − τ). Boundary proximity is a simple baseline, not an
  article formula.
* **AR, article signed ranking:** w = 0.5·d for challenge and reinforcement.
  For review, AR is the article's w = 0 (uncertainty only), its only
  direction-free policy. No new review formula is attributed to the article.
* **IP, Stępka-inspired ideal point:** criteria are the oriented purpose
  coordinate g_j (d·C_j for challenge and reinforcement; −abs(C_j − τ) for
  review, both maximised) and U_j (minimised). The method keeps the
  non-dominated front, min-max normalises both criteria on the front, and
  picks the minimum L1 distance to the front's ideal point. L2 and L∞ appear
  in E3.
* **Contract:** purpose type eligibility followed by AR.

**Comparison 1 (ranking methods).** PO, AR and IP all receive the identical
purpose-eligible set and the same purpose orientation. B0 is reported on the
same eligible set as a purpose-blind ranking.

**Comparison 2 (selection contract).** Each of PO, AR and IP is run twice:
on all valid candidates (no eligibility) and on the purpose-eligible set.
Ranking stays fixed, so the difference isolates eligibility.

## 3. E1 outcomes (per purpose, mode and calibration size)

* empty rate: the eligible set is empty, so the selector abstains;
* conditional success: success among returned explanations;
* overall success: successful explanations returned divided by all cases
  (abstention counts as no success);
* oracle quality among returned explanations.

## 4. E2: post-selection reliability (q = q_ce)

Selectors: uniform random (exact expectation over the eligible set), PO
(w = ±1 in direction d), minimum width (w = 0), AR (w = 0.5·d), and IP (L1).
Settings: challenge and reinforcement directions, each on (a) the
purpose-eligible set and (b) the same set restricted to strict ensured
candidates, U_j < U_0. Outcomes for the selected candidate: absolute error
abs(C − q_ce), squared error, signed error C − q_ce and selected width U. A
reliability table bins selected C into deciles and reports mean C, mean q_ce
and n per bin. The within-set association is the Spearman correlation of U_j
and abs(C_j − q_ce) among eligible candidates of a case, for cases with at
least 3 candidates. It is averaged per replicate, alongside the mean
abs(C_j − q_ce) of narrow (below the case median width) and wide candidates.
The ensured effect is isolated in two ways: the same selector with and
without the U_j < U_0 restriction, and random selection with and without it
(eligibility effect without ranking).

## 5. E3: sensitivity and mechanism

1. Weight grid w = d·{0, 0.1, …, 1} on purpose-eligible sets: success, oracle
   quality and abs(C − q_ce).
2. τ ∈ {0.4, 0.5, 0.6} for challenge and reinforcement. Review radius
   r ∈ {0.05, 0.10, 0.15}.
3. Calibration 100 versus 500 for all E1 and E2 outcomes.
4. Normalisation: AR and L1/L2/L∞ ideal point under raw coordinates,
   eligible-set min-max and front min-max. The analysis reports the share of
   identical choices between AR on front-normalised coordinates and L1 IP,
   which must be 100% (analytical equivalence).
5. Original regret decomposition, for P (w = 1), A (w = 0.5) and I
   (L1 IP) as in `PROTOCOL.md`: R = selection loss + decision loss.
   Selection loss is max(0, q* − c) − max(0, q_s − c). Decision loss is
   max(0, q_s − c) − 1[C_s ≥ c](q_s − c). Both are non-negative.

No weight, threshold or normalisation is selected retrospectively as a
reported "best" setting.

## 6. Inference and reporting

The replicate is the unit (20 per calibration size). Case outcomes are
averaged within replicate. Paired differences use a percentile bootstrap over
replicates (10,000 draws, seed 2027), 95% intervals, and counts of
lower/higher replicates. All intervals are exploratory and carry no
multiplicity control. Results are simulation evidence for one known
data-generating process. They are not evidence about human decisions,
real-world recourse, coverage, or statistical guarantees. Venn–Abers widths
are not interpreted as nominal-coverage intervals.

## 7. Confirmatory follow-up (fixed after E1–E3, before fresh data)

If a confirmatory statement is needed, it is written into
`PROTOCOL_CONFIRMATORY.md` after the exploratory results and before generating
10 fresh replicates (seeds 6000–6009, calibration 100, single-feature, same
DGP and code). At most two pre-specified contrasts are tested there.
