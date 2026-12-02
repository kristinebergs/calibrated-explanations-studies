# Ideal-point comparison (Stępka et al., 2024, adapted)

Original method (Stępka, Lango and Stefanowski, AMCS 34(1), 2024; arXiv:2403.13940):
(1) pool counterfactuals from an ensemble of nine generators, (2) drop invalid
candidates (class unchanged), (3) drop candidates that change immutable
features, (4) keep the non-dominated set, (5) choose the candidate closest to
the ideal point formed by the best value of each criterion on that set, after
min-max normalisation; Manhattan, Euclidean and Chebyshev distances are
considered (Manhattan is their representative variant); criteria are proximity,
feasibility and discriminative power, without weights. Ties are not discussed.

Adaptation here: no generator ensemble and no new candidates. Every selector
receives the **same CE candidates**, the **same type-based eligible set**
(steps 2-3 are represented by the eligibility purposes and, for diabetes and
California Housing, by the immutable-feature restriction) and the **same two
criteria**: calibrated prediction C (maximised) and interval width U
(minimised), in the article's ranking coordinates. Variants:

* `stepka_l1|l2|linf`: oriented non-dominated front of the eligible set, min-max
  normalisation over the front, ideal point (max C, min U) on the front,
  L1 / L2 / L-infinity distance.
* `fixed_ideal_l2`: the earlier check, Euclidean distance to the fixed point
  (C=1, U=0) without front normalisation.

The article policy is w=0.5 with normalisation over the eligible set (plain
regression) or raw probabilities (classification, thresholded regression).
Analytically, with front normalisation the L1 distance equals 2 - 2*S_0.5, so
`stepka_l1` differs from w=0.5 only through the normalisation range; the
empirical differences measure that sensitivity. Disagreement is reported as
disjoint optimal sets (tie-aware), with signed coordinate differences
(selector minus article) in ranking coordinates. Differences describe selection
behaviour only; neither selector's objective is an independent quality measure,
and the full Stępka ensemble, its proximity/feasibility/discriminative-power
criteria and its evaluation are not reproduced.
