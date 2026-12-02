# Reviewer evidence: *When Explanations Compete* (revision)

This document maps reviewer comments to the completed empirical evidence and
proposes manuscript text. Every figure below comes from a file in `evidence/`
or `usefulness/`; `README.md` gives the cross-reference table and reproduction
instructions.

The final revised manuscript was not available when this was written. Its
correspondence to these numbers must be checked once the text is final (see
[Remaining manuscript and rebuttal work](#remaining-manuscript-and-rebuttal-work)).

## Evidence base

| Study | Units | State | Kind of evidence | Files |
| --- | --- | --- | --- | --- |
| Appendix B benchmark: 41 datasets × seeds 42/123/2024 × calibration 100/300/500 (RF), plus the matched linear-vs-RF check | 381 | complete, all valid, splits consistent | Descriptive, on real data; the reference subset (seed 42, calibration 100) gives Tables 6/7 | `evidence/all/` (authoritative) |
| Synthetic decision-regret experiment | 40 | complete | Protocol fixed before analysis (`usefulness/PROTOCOL.md`) | `evidence/usefulness/`, `usefulness/RESULTS.md` |
| Synthetic follow-up E1–E3 on the same 40 units | 40 | complete | **Exploratory** (`PROTOCOL_FOLLOWUP.md`) | `evidence/usefulness_followup/` |
| Fresh-data contrasts C1 and C2 | 10 new | complete | **Independent confirmatory check**: protocol fixed after the exploratory results and before generating the fresh replicates | `confirmatory_contrasts.csv` |
| δ-CLUE transfer check | archived | statistics reproduced | Reproduction of archived outputs, not regeneration | `evidence/delta_clue/`, `delta_clue/` |

"Protocol fixed" means the protocol was recorded in this repository before
the corresponding results were computed. None of the protocols was registered
with an external registry, so none should be described as preregistered.

Execution problems were diagnosed and resumed at the unit level without
discarding valid results:

* **California Housing missing values.** CE calibration rejects missing
  values, so 207 missing `total_bedrooms` values are imputed by the
  proper-training median. The pre-fix seed-42 unit was recomputed. Its effect
  on Table 7 was at most 0.2 points.
* **Windows path length.** Temporary file names exceeded the Windows path
  limit; they are now short hashes. Results were unaffected.
* **Memory.** A concurrent job exhausted memory. The affected units
  succeeded on retry.

## Interpretation notes

* **Tie-aware disagreement is not quality.** Two policies disagree when their
  sets of optimal candidates are disjoint. Ties are kept as sets and are never
  broken by candidate order. A high rate shows that the stated policy matters
  for which explanation is shown; it does not show that either choice is
  better.
* **The article score and the L1 ideal point are equivalent under a common
  normalisation.** Let C̃ and Ũ be min-max normalised on the non-dominated
  front. Then
  S_0.5 = ½(1 − Ũ) + ½C̃, and
  the L1 distance to the front's ideal point (1, 0) is d = (1 − C̃) + Ũ,
  so d = 2 − 2·S_0.5. Both select the same candidate whenever they use the
  same normalisation. Empirical differences arise only from different
  normalisation references: raw probabilities or the eligible set for the
  article score, the front for the ideal point.
* **Relevance versus availability.** Purpose eligibility raises the share of
  returned explanations that serve the purpose. It does so partly by returning
  nothing when no eligible candidate exists. Overall success, which counts
  abstentions as failures, can therefore fall.
* **Narrower intervals were not more reliable.** In the synthetic study,
  Venn–Abers width was unrelated to the error of an alternative's estimate
  within a candidate set. Neither minimum-width selection nor strict ensured
  eligibility improved post-selection error. This is evidence of absence in
  one simulation, not a proof of no benefit in general.
* **Two oracles in the synthetic study.**
  * `q_cond` (truth of the stated condition) judges purpose suitability.
  * `q_ce` (truth at CE's own evaluation points) judges estimation error.
  * Their gap (0.015–0.022) is a difference of estimands, not miscalibration.

## Known defect in the generator (affects the manuscript)

`AlternativeExplanation.get_rules` in CE 0.11.3 removes the factual category
from the category list but indexes per-category predictions by the reduced
position. Single-feature categorical alternatives after the factual category
therefore carry the previous category's prediction, and the last category is
never offered. Conjunctions are unaffected. The same code is in the current CE
development branch.

* The mapping was verified exactly on the synthetic study: every stored
  prediction was reproduced.
* In the reference benchmark it removes up to 83% (german), 70% (ttt) and
  60% (anacalt) of intended single-feature alternatives (upper bounds).
  * For cars, cmc, cool, heat, cooling and heating the share is 18–33%.
  * 0–29% of reported single-feature candidates carry a shifted label
    (`evidence/all/ce_categorical_defect.csv`).
* arXiv v2 Table 6 matches the reference run, so the original experiment
  shares the truncation.
* Tables 6/7 describe the sets CE 0.11.3 returns. They are unaffected by the
  mislabelling but reflect truncated sets.
* The immutable-feature analysis uses feature identity only, which is
  correct.
* Fixing CE and rerunning the categorical-heavy datasets is outstanding. It
  needs a decision by the CE maintainers.

## Protocol compatibility

Reference candidate counts reproduce arXiv v2 Table 6 within 0.01 (binary)
and 0.5 candidates (all settings); see `table6_compatibility.csv`. This
indicates that the pinned environment and protocol match the published
generation, apart from the disclosed changes: tie-aware aggregation and
California Housing imputation.

## Reviewer-by-reviewer evidence

### Table 7: aggregation, ties and the 28.7% figure

**Evidence.** `evidence/all/table7.csv|tex`, `table7_datasets.csv`,
`table7_details.json`, `supplementary_policy_pairs.csv`.

**Method.** Disagreement means the optimal sets of w = 0.5 and w = 1 are
disjoint (tie tolerance 1e-12 + 1e-9·|S_max|). Rates are computed per case,
averaged over thresholds within a dataset, then equally over datasets. The
95% interval is a dataset bootstrap (2,000 draws). The "all task settings" row
resamples datasets as clusters, because plain and thresholded regression share
datasets.

| Task | Single (%) [95% CI] | Conjunctive (%) [95% CI] |
| --- | --- | --- |
| Binary (5) | 19.7 [12.0, 29.3] | 23.2 [11.8, 34.5] |
| Multiclass (12) | 24.3 [15.2, 34.1] | 26.8 [16.0, 37.9] |
| Plain regression (24) | 48.2 [39.2, 57.1] | 53.4 [44.7, 62.0] |
| Thresholded regression (24) | 20.9 [16.3, 25.7] | 20.9 [15.1, 27.2] |
| All task settings (41) | 31.5 [26.3, 36.5] | 34.1 [28.9, 39.3] |

* Dataset ranges are wide (0–85% single).
* Ties at w = 0.5 or w = 1 occur in 3–44% of cases (binary conjunctive is the
  highest).
* The other pairs, tie-aware and over all task settings, single /
  conjunctive:
  * −0.5 vs 0.5: 85.6 / 90.8%
  * 0.5 vs 0: 56.0 / 61.8%
  * 0 vs 1: 70.9 / 73.3%
* The published 28.7% (first maximiser, mean over dataset-setting-mode
  blocks) is replaced, not reproduced. The published 85.5% (−0.5 vs 0.5) is
  close to the revised 85.6%.

### R1.1 / R2: Stępka et al. comparison

**Evidence.** `ideal_point_summary.csv`, `ideal_point_method.md`,
`usefulness_followup/e3_normalisation.csv`.

**Verified against the original method** (arXiv:2403.13940): validity and
immutable filters, then the non-dominated set, then the ideal point formed by
the best value per criterion on that set after min-max normalisation, with
L1/L2/L∞ distance and no weights.

**Adaptation.** The same CE candidates, the same type-eligibility and two
criteria (C, U). The generator ensemble and the proximity, feasibility and
discriminative-power criteria are **not** reproduced.

* **Analytical equivalence.** With front normalisation, L1 distance =
  2 − 2·S_0.5. It was verified in 14,010 synthetic cases and in unit tests.
* **Benchmark.** On all candidates, L1 differs from w = 0.5 (disjoint optimal
  sets) in 15–40% of cases depending on task and mode. L2 and L∞ differ in
  32–61%, and choose lower-C candidates.
* **Synthetic purposes.** On identical eligible sets, the article's signed
  ranking had higher purpose success than the oriented L1 ideal point by
  −0.3 to +6.6 points (positive in 6 of 8 comparisons).
* **Mechanism.** Within one normalisation, scalarisations differ by at most
  about 0.5 points. Changing the normalisation moves results by up to 5
  points. Differences between the two selectors therefore reflect the
  normalisation reference, not the scalarisation method.

### R1.1–3, R2.1–2, REV-22: purpose-conditioned explanation quality (E1)

**Evidence.** `usefulness_followup/e1_*`, `table_purpose_suitability.tex`.

**Design.** Synthetic DGP. Purposes are challenge (counter-oriented),
reinforcement (super-oriented) and review (potential, region [0.4, 0.6]).
Success is judged by the oracle for the stated condition, in both factual
directions.

* **Contribution of the contract.** Purpose eligibility raised the
  conditional purpose success of the article ranking from 65.8% to 83.0%
  (challenge, single; +17.3 [15.3, 19.3]). **Confirmed on 10 fresh
  replicates: +16.2 [13.2, 20.0], 10/10 replicates higher.**
* **Cost: abstention.** The empty rate is 24.7% for challenge (single) and
  43.4% for review. With purpose-oriented rankings, overall success falls by
  1.2–5.3 points. With weakly oriented rankings (ideal point; w = 0 for
  review), eligibility raises overall success by up to 16 points.
* **Ranking on identical eligible sets.** Purpose-matched prediction-only is
  equal to or up to 3.0 points better than the article's signed ranking. Both
  beat a purpose-blind minimum-width ranking by 5.5–13.2 points. For review,
  rankings within the potential set are indistinguishable.

### R1.3 / R2: practical usefulness

**Evidence.** `usefulness/RESULTS.md` (protocol fixed before analysis) and the
E3 regret decomposition.

* **Primary protocol-fixed result: negative.** At decision cost 0.5 and
  calibration 100, the article policy (w = 0.5) had *higher* oracle decision
  regret than prediction-only ranking: +0.0062 [0.0025, 0.0104]. It had lower
  regret than the uncertainty-aware ideal point: −0.0104 [−0.0155, −0.0057].
  At calibration 500, A and P were indistinguishable.
* **Decomposition.** A's extra regret arises in both candidate choice and the
  act/abstain step (single-feature selection / decision loss: P 0.026 / 0.020,
  A 0.030 / 0.022).
* The usefulness evidence is therefore E1's purpose-relevance gain, not
  utility gains from uncertainty weighting.

### R1.4 / R2.3: post-selection reliability (E2)

**Evidence.** `e2_*`, `table_reliability.tex`. Error is measured against the
oracle value of CE's own estimand; the estimand alignment was verified
exactly.

* **Width does not track error.** Within candidate sets, Spearman(width,
  abs. error) is 0.006 [−0.034, 0.045] (conjunctive) and −0.010
  [−0.056, 0.035] (single) at calibration 100, and slightly negative at 500.
* **Minimum-width selection** is never more accurate than random selection
  (+0.1 to +0.7 points worse).
* **Prediction-oriented selection** (PO, AR) has 1.2–2.8 points lower error
  than random.
* **Strict ensured eligibility** (U_j < U_0) narrows selected intervals but
  did not improve reliability. The exploratory increase in error (+0.6
  points) was **not confirmed** on fresh data: +0.14 [−0.10, +0.39].
* **Signed error** of selected candidates is −0.015 to +0.027.
* No post-selection coverage claim is made. Venn–Abers widths are not
  treated as coverage intervals.

### R1.5: robustness (seeds, calibration sizes, model family, multiplicity)

**Evidence.** `evidence/all/robustness_*.csv`, `model_family_comparison.csv`.

* **Seeds** (calibration 100). Task-level disagreement is stable: the range of
  seed means is 2.3–9.2 points (e.g. all three binary seeds give 19.7–27.8%
  single). Datasets vary more: the mean within-dataset seed range is
  10.6–22.9 points, and the maximum is 54 points (multiclass). 8 of 24
  plain-regression datasets fall on both sides of 50% across seeds (single).
* **Calibration size** (paired within dataset, seeds averaged).
  * Disagreement decreases from 100 to 500 for binary (−11.3 single,
    −12.5 conjunctive) and thresholded regression (−5.9 / −3.3); these
    intervals exclude 0.
  * Multiclass decreases slightly (−4.6 / −3.4).
  * Plain regression is unchanged (+0.9 / +1.8; intervals include 0).
* **Model family** (abalone, diabetes, wineR; identical splits verified by
  fingerprints). Classification differs by −0.7 to +7.3 points.
  * On abalone, ridge regression gives much higher plain-regression
    disagreement than random forest (94.3 vs 65.0% single) and almost none in
    thresholded regression (1.0 vs 13.8%).
  * With one dataset per task this is descriptive.
* **Candidate multiplicity** is stable across seeds and calibration sizes:
  task means vary by at most 3.1 candidates; the non-increasing share changes
  by at most 2.3 points.

### R1.7 / R2.4: sensitivity to weights and normalisation

**Evidence.** `policy_grid.csv`, `normalization_sensitivity*.csv`,
`e3_weight_grid.csv`, `e3_boundary_sensitivity.csv`,
`table_sensitivity.tex`.

* **Benchmark grid** (w = −1 … 1 in steps of 0.1). Cases pass through 2.4–4.3
  distinct optimal choices; at most 7.4% have a single choice for all weights.
  In classification, adjacent-step changes peak just above w = 0 (up to
  35–37% of cases per 0.1 step). In regression they are spread over the whole
  grid.
* **Plain-regression normalisation.** Removing one non-selected eligible
  candidate changes the w = 0.5 choice in 23.1% (single) and 13.2%
  (conjunctive) of cases, averaged over 24 datasets (range 0–53%).
* **Synthetic weight grid.** Purpose success increases, and estimation error
  decreases, monotonically from w = 0 to a plateau from about |w| = 0.5. No
  weight was selected from these results.
* **Boundary and review region.** τ ∈ {0.4, 0.5, 0.6} and review radius
  {0.05, 0.10, 0.15} leave the E1 conclusions unchanged.

### R1.8: eligibility, feasibility and empty results

**Evidence.** `eligibility_summary.csv`, `immutable_restriction.csv`,
`feature_semantics.py`.

* **Type eligibility, all 41 datasets.**
  * Counter-oriented binary sets are empty in 71.0% of cases (single) and
    56.2% (conjunctive).
  * Uncertainty-reducing sets are empty in 9.1–32.8%.
  * Combined uncertainty and counter-oriented sets are empty in 65.8–87.8%.
* **Domain restriction** (documented immutable features):
  * Diabetes (Pima column identities inferred from the file's first record
    and shape):
    Pregnancies, DiabetesPedigreeFunction, Age.
  * California Housing: location, ocean proximity, median age.
  * Only 43–68% (diabetes) and 18–57% (housing) of type-eligible candidates
    survive.
  * Empty results rise, e.g. housing thresholded counter-oriented 39 → 69%
    (single) and 24 → 65% (conjunctive).
  * The w = 0.5 choice changes in 14–71% of cases. In plain regression this
    exceeds the share of choices that used an immutable feature, because the
    eligible set is renormalised.
* **Interpretation.** This is feasibility of the stated condition, **not
  causal recourse**.

### R1.9 / R2: δ-CLUE transfer

**Evidence.** `delta_clue/README.md`,
`evidence/delta_clue/delta_clue_reproduction.json`.

* **Recovered.** The archived outputs reproduce every manuscript figure
  exactly for the five Appendix B binary datasets: 85.2% of cases with
  candidates, 84.8% with several, 16.08 mean alternatives, 11.3% (−0.5 vs
  0.5) and 12.7% (0 vs 1). They add 9.2% for w = 0.5 vs 1. The full
  configuration is recorded (MC-dropout MLP, β-VAE, 20 starts, δ = 1, seed
  42).
* **Differences from the supplied implementation.** `common_delta_clue.py`
  matches 22 of 25 configuration fields. It is a later revision: it adds
  categorical projection and a split guard, and drops
  `require_continuous_features`. The driver script is missing and the
  results were not regenerated. Selection used the first maximiser, not the
  tie-aware rule (ties are unlikely with continuous entropy, but cannot be
  checked).

### R2: within-candidate-set coordinate ranges

**Evidence.** `coordinate_ranges.csv` (reference run, median over datasets of
the per-dataset median case range).

* **Classification and thresholded regression:**
  * The range of calibrated predictions within a set is 0.23 (binary single)
    to 0.60 (thresholded conjunctive).
  * The range of interval widths is 0.09–0.34.
  * Cases with a prediction range below 0.05: 0.1–10.9%.
* **Plain regression:** ranges are in target units. The prediction range is
  1.2–1.7 times the factual interval width, and the width range is 2.1–2.6
  times it.

## Evidence status by comment

| Comment | Empirical evidence | Still required (manuscript or rebuttal) |
| --- | --- | --- |
| Table 7 / ties | Complete (revised values above) | Replace 28.7% in the abstract and in §5.3; revise the Table 7 caption |
| R1.1 / R2 Stępka | Selection rule compared on identical candidates; equivalence shown | Argue why the generator ensemble and Stępka's quality criteria are out of scope |
| R1.1–3, R2.1–2, REV-22 purpose | E1 (exploratory) and C1 (confirmed) | State the relevance-versus-availability trade-off |
| R1.3 / R2 usefulness | **Negative** result | Remove or qualify any decision-benefit claim |
| R1.4 / R2.3 reliability | No reliability gain from width or ensured eligibility; C2 not confirmed | Qualify the "ensured" language; no post-selection coverage claim |
| R1.5 robustness | Complete | Short summary in the manuscript; point to `evidence/all/` |
| R1.7 / R2.4 sensitivity | Complete | Summary sentence plus supplementary table |
| R1.8 eligibility | Type eligibility on 41 datasets; one domain restriction on two datasets | Keep feasibility distinct from causal recourse |
| R1.9 δ-CLUE | Archived statistics reproduced; configuration documented | Disclose that candidates cannot be regenerated and that a later code revision exists |
| R2 coordinate ranges | Complete | Report the ranges |
| CE categorical defect | Scope quantified | Disclose as a limitation; decide on rerunning after a CE fix |
| Human decision quality, real-world recourse, post-selection coverage | **None** | Argue as limitations; these need different studies |

## Manuscript-ready text

**Section 5 protocol.** "All experiments use Python 3.11.9 and Calibrated
Explanations 0.11.3. Each dataset is split into up to 100 test cases, a
calibration pool of 500 observations and a proper training set. Calibration
subsets of 100, 300 and 500 are drawn from the pool, so all calibration sizes
and model families share the same training and test data. The reference
analysis uses seed 42 and calibration size 100. For California Housing, 207
missing values of `total_bedrooms` are imputed by the median of the proper
training set."

**Table 7 paragraph** (replaces the 28.7% statements, including the
abstract). "Equal-weight and confidence-only selection, applied to the same
candidate sets, choose disjoint optimal candidates in 31.5% of cases in
single-feature mode (95% dataset-bootstrap interval 26.3–36.5%) and 34.1% in
conjunctive mode (28.9–39.3%). Rates differ by task, from 19.7% for binary
classification to 48.2% for plain regression, and vary widely across
datasets (0–85%). Ties are treated as sets and occur in 14–21% of cases
overall. Reversing the confidence direction at equal absolute weight changes
the selection in 85.6% of cases."

**Robustness (R1.5).** "Across three seeds, task-level disagreement varies
by at most 9.2 percentage points, but individual datasets vary considerably
(mean seed range 11–23 points). Larger calibration sets reduce disagreement
for binary classification (−11 points from 100 to 500) and thresholded
regression (−6 points), but not for plain regression. A matched linear model
on identical splits changes disagreement substantially in plain and
thresholded regression on abalone, so selection sensitivity also depends on
the learner. Full results are in the repository."

**Stępka comparison.** "Applied to identical candidates, eligibility and
coordinates, a Stępka-style ideal-point selector differs from the
equal-weight score in 15–40% of cases (L1) and 32–61% (L2, L∞). With
normalisation on the non-dominated front, the L1 ideal point is equivalent to
the equal-weight score; the remaining differences arise from the choice of
normalisation reference rather than from the scalarisation."

**Purpose (REV-22).** "In a simulation with a known data-generating process,
restricting candidates to the type required by the stated purpose (for
example counter-oriented alternatives for a challenge) raised the share of
returned explanations that served that purpose according to an oracle from
65.8% to 83.0%. A confirmatory replication on fresh data gave +16.2
percentage points (13.2–20.0). The gain is obtained by abstaining when no
eligible candidate exists (25% of cases for challenge), and with an already
purpose-oriented ranking the total number of successful explanations
decreased slightly. Within eligible sets, the signed score performed similarly
to purpose-matched prediction-only ranking."

**Usefulness and reliability (R1.3, R1.4).** "We found no evidence that
weighting calibrated interval width improves decisions or estimates in this
simulation. In a decision task with a protocol fixed in advance, equal-weight selection had
slightly higher oracle regret than prediction-only ranking (+0.006,
0.003–0.010). Within candidate sets, Venn–Abers interval width was unrelated
to the error of an alternative's estimate (Spearman ρ ≈ 0), and restricting
selection to strictly uncertainty-reducing candidates did not reduce
post-selection error. The selection layer therefore contributes through
explicit purposes and eligibility rather than through improved accuracy, and
we make no claim about human decisions or post-selection coverage."

**Eligibility (R1.8).** "Domain restrictions can empty the candidate set. In
diabetes and California Housing, excluding alternatives that change immutable
features removed 32–82% of type-eligible candidates. In thresholded housing,
the share of cases without a counter-oriented candidate rose from 39% to 69%.
Such restrictions express feasibility of the stated condition, not causal
recourse."

**δ-CLUE.** "The δ-CLUE check (five binary datasets, MC-dropout network and
variational autoencoder, 20 search starts, seed 42) returned at least one
candidate for 85.2% of cases. Equal-weight and confidence-only selection
disagreed in 9.2% of cases. The archived outputs and a later revision of the
implementation are in the repository; the candidates cannot be regenerated from
it."

**Limitations.** Add the CE 0.11.3 categorical-alternative defect (see above)
and state that the reported candidate sets are those produced by that version.

## Remaining manuscript and rebuttal work

* Insert the final numbers into the revised manuscript and check them
  against `evidence/` once the text is final; this could not be done here.
* Add the artifact citation (release or commit identifier) once it exists.
* Deposit the raw-records archive (`evidence/raw_results_archive.json`) at
  the chosen location and cite it.
* Decide whether to rerun the categorical-heavy datasets after a CE fix.
