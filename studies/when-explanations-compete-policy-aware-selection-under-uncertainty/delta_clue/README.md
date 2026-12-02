# δ-CLUE generator-transfer check: archived outputs

## Provenance

`full_delta_clue/` was unpacked unchanged from the user-supplied archive
`full_delta_clue.zip` (SHA-256
`b5a2f791f9ac2c2ccfe123fb35f339ae57e3e65e3e49fe5b41f48a51aa372b59`, 6 entries,
file dates 2026-09-01). It contains outputs only:

| File | SHA-256 |
| --- | --- |
| `candidate_multiplicity_by_dataset.csv` | `997221bc0fc2be3bc19b9efc1e1fed3bd5cf36ee44b7039173d7bc2837d59b6d` |
| `case_level_results.csv` | `5a20f1f2233fbf08932501bf9bd0b0071e8c42b9ccd96c6d920a9cb8495bcb72` |
| `policy_disagreement_by_dataset.csv` | `2579f8ee7ebf5372796d05559de3fe23e9af72364508218de1c996f01d649f6e` |
| `policy_selections.csv` | `216615e6d37255e669542ff8e3ec81eb068550689fbe569213441775f31d8e4b` |
| `results_delta_clue.pkl` | `71afa3d330e415d660500ddc659121a0cdbfbf4363dea63b69a52abbb64dcbba` |

The pickle holds only built-in Python types (no class references were found by
a static `pickletools` scan) and was read with an unpickler that blocks all
globals. It records the configuration below and per-case selections.

## Recovered configuration (from `results_delta_clue.pkl`)

Generator `delta-CLUE`, purpose "generator-transfer check". Seed 42, 100 test
cases per dataset, weights w ∈ {−1, −0.5, 0, 0.5, 1}. Classifier: MLP with
hidden size 64, dropout 0.2, 150 epochs, learning rate 1e-3; Monte Carlo dropout
with 50 samples for evaluation and 10 during search. VAE: latent dimension 8,
hidden size 64, 200 epochs, learning rate 1e-3, β = 0.001. Search: 20 starts,
δ = 1.0, 150 steps, learning rate 0.05, λx = 0.03, acceptance tolerance 1e-6,
duplicate tolerance 1e-5, CPU. Confidence C is the MC-dropout probability of
the factual predicted class. Uncertainty U is predictive entropy (bits). Only
candidates with lower entropy than the factual case are retained. All stored
selections satisfy this (verified). No validation set or calibration set is
used.

Dataset metadata (rows, features, test accuracy) is stored for all 25
datasets. The five Appendix B datasets are diabetes (768 rows, accuracy 0.78),
german (955, 0.68), kc1 (1192, 0.76), pc4 (1343, 0.93) and ttt (958, 0.97).

## What it reproduces

`summarize_delta_clue.py` recomputes the manuscript's §5.4 values from the
CSVs. They match exactly when restricted to the five Appendix B binary
datasets: 85.2% of cases with at least one candidate, 84.8% with several,
16.08 mean alternatives per test case (all cases), and 11.3% (w = −0.5 vs 0.5)
and 12.7% (w = 0 vs 1) disagreement (equal-dataset means). The archive also gives
9.2% for w = 0.5 vs 1, comparable to the revised Table 7's binary rows. The
other 20 historical binary datasets are summarised separately and are not
manuscript results.

## Implementation: `../common_delta_clue.py`

The user later supplied `common_delta_clue.py` (study root). It implements the
method: MC-dropout MLP, β-VAE, δ-ball latent search from 20 random starts
minimising normalised entropy plus λx·L1 input distance, acceptance of strictly
entropy-reducing endpoints, deduplication, C as the probability of the factual
predicted class, and first-maximizer selection through CE's
`calculate_metrics(metric="ensured", normalize=False)`. That helper explains
the −|w| score offset above. This matches the manuscript's §5.4 description.

Its `DeltaClueConfig` defaults match the archived configuration on 22 of 25
fields, including all model, VAE and search hyperparameters. Three fields
differ. The file adds `project_categorical_features=True` (categorical VAE
outputs snapped to observed levels) and `min_train_samples=20` (small-data
split guard). It lacks `require_continuous_features=True`, which the archived
run recorded. The file is therefore a **later revision** than the one that
produced the archive; categorical handling differs. That matters for the
categorical Appendix B datasets german and ttt. The driver script (dataset
loading, splits, standardisation, policy pairs, export) is also absent, and
PyTorch is not part of the pinned environment. The archived results were **not
regenerated** here. They are documented as archived outputs of an earlier
revision of this implementation.

## Limitations

* The archive has outputs only. The supplied implementation is a later
  revision without its driver, so the archived candidates cannot be regenerated
  exactly from this repository.
* Selections use the first maximizer, not the tie-aware definition used for
  the revised Table 7. For confidence and entropy taking continuous values,
  exact ties are unlikely, but they cannot be checked because candidate-level
  coordinates are not stored (only selected candidates).
* Stored scores equal the article score minus |w| for w < 0. This is the CE
  helper's constant offset and does not affect which candidate is selected.
* One seed and no repeated splits. The model and uncertainty measure differ
  from the CE study, so rates are not directly comparable as generator quality.
