# Controlled application experiment: protocol (fixed before results)

Written 2026-12-02, before any comparative result of this experiment was
computed or inspected. Only an execution/format check (rule strings of one
untrained-protocol toy fit) preceded it. Any later deviation must be listed
under "Deviations" at the end of this file with its reason.

## Question

When a user acts on one generated alternative explanation, does the choice of
selector change the *oracle* value of acting on it? Selectors compared on the
same candidates:

* **P** prediction-only ranking: article score with w = 1 (maximise C).
* **A** the article's policy: w = 0.5 (equal confidence/uncertainty weight).
* **I** uncertainty-aware ideal-point selector (Stępka-style, `stepka_l1` in
  `reviewer_analysis.py`): oriented non-dominated front, min-max normalisation
  on the front, L1 distance to the front's ideal point.
* w = 0 (uncertainty only) is reported descriptively, not tested.

## Data-generating process (known)

Independent features: x1..x4 ~ N(0, 1); x5 ~ Bernoulli(0.3);
x6 ~ Uniform{0, 1, 2}.
P(y = 1 | x) = sigmoid(-0.5 + 1.2 x1 - 0.8 x2 + 1.5 sin(1.5 x3) + 0.6 x1 x4
+ 0.8 x5 - 0.6 [x6 = 2]); y ~ Bernoulli. x5 and x6 are passed to CE as
categorical.

Per replicate r = 0..19 (seed 5000 + r): 1,000 proper-training, a 500
calibration pool and 100 test cases are drawn independently. Random forest
(sklearn defaults, random_state = seed), CE 0.11.3 `WrapCalibratedExplainer`,
calibration subsample of 100 (primary) or 500 (secondary) drawn from the pool
with the study's `subsample_calibration` (random_state = seed + size),
`explore_alternatives`, and `add_conjunctions(n_top_features=5,
max_rule_size=2)` for the conjunctive mode.

## Decision task and eligibility

Desired outcome y = 1. Evaluated cases: test cases whose calibrated factual
prediction C_0 < 0.5. Eligible candidates: valid candidates with C_j > C_0
(type-based "prediction increase"). Cases with an empty eligible set are
counted and excluded identically for all selectors. Ties are broken by the
smallest candidate index (same rule as all other analyses).

## Oracle (independent of selectors and labels)

For a candidate with conjunctive condition R over feature set K, the oracle
value is q(R) = E[ P(y = 1 | X) | X_K in R, X_{-K} = x_{-K} ], with X_K drawn
from the known population marginals restricted to R (features are
independent). This evaluates the *stated condition* exactly as communicated
(rule thresholds as printed), not a factual label or the model. Computation:
deterministic inverse-CDF quadrature (400 nodes for one normal feature, 100 x 100
for two) and exact point masses for categorical conditions. Rules that cannot
be parsed abort the run.

## Outcomes (per case, on the selected candidate s)

Decision costs are predefined: c in {0.3, 0.5, 0.7}; **c = 0.5 is primary**.
The user acts iff the stated calibrated estimate C_s >= c.

* **Primary:** decision regret R_c = max(0, max_j q_j - c) - 1[C_s >= c](q_s - c),
  j over the eligible set (oracle-best attainable value minus realised value).
* Secondary: oracle success q_s; oracle shortfall max_j q_j - q_s;
  optimism C_s - q_s and |C_s - q_s| (post-selection estimation error);
  harmful action rate 1[C_s >= c and q_s < c]; regret at c = 0.3, 0.7.

## Analysis

Unit of inference: replicate (20). Case outcomes are averaged within
replicate. Primary contrasts: A - P and A - I in mean R_0.5, single-feature
mode, calibration 100. Paired percentile bootstrap over replicates (10,000
draws, seed 2027), 95% interval, plus counts of replicates with lower / higher
/ equal value. Decision rule: a difference is called supported only if the 95%
interval excludes 0; otherwise it is reported as inconclusive. Secondary
outcomes, conjunctive mode, and calibration 500 are reported with the same
intervals but without confirmatory claims. No multiplicity correction is
claimed; the confirmatory family is the two primary contrasts. Negative and
null results are reported in the same format as positive ones.

## Scope of claims

This is a simulation with a known DGP. It measures the oracle value of acting
on the selected condition in that DGP. It does not measure human decision
quality, causal recourse in real domains, or post-selection coverage, and
results need not transfer to the benchmark datasets.

## Deviations

None at the time of writing.
