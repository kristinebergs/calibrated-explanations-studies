# When Explanations Compete: Policy-Aware Selection Under Uncertainty

Supplementary research artifact for the article by **Helena Löfström, Tuwe
Löfström and Johan Hallberg Szabadváry**, *When Explanations Compete:
Policy-Aware Selection Under Uncertainty*.

The latest public version is arXiv:2410.05479v2 (6 October 2026,
[doi:10.48550/arXiv.2410.05479](https://doi.org/10.48550/arXiv.2410.05479)).
This artifact supports the **revised manuscript** prepared in response to
review. That revision was not available when the artifact was assembled; see
[Manuscript correspondence](#manuscript-correspondence).

Cite this artifact through its GitHub release
[`when-explanations-compete-v1.0`](https://github.com/kristinebergs/calibrated-explanations-studies/releases/tag/when-explanations-compete-v1.0), which also distributes the
raw-records archive and the supplementary-material archive. No DOI has been
assigned.

## Research question and contribution

An explanation generator (here Calibrated Explanations, CE, version 1.1.1)
returns several *alternative explanations* for one prediction. Each comes
with a calibrated estimate C and an uncertainty interval of width U. The
article asks how one alternative should be chosen, and how far the choice
depends on the selection policy. Its contribution is a post-generation
*selection layer* with two parts:

* **Purpose-based type eligibility**, e.g. counter-oriented alternatives for
  challenging a decision.
* **A signed ranking score**, S_w = (1−|w|)(1−U) + |w|·D_w, which trades
  confidence direction against uncertainty.

The experiments measure how sensitive selection is to this policy, whether
the purpose contract makes selected explanations more relevant, and whether
uncertainty-aware ranking improves decisions or estimates. They do not show
that any single weight is universally best.

## Principal findings

All numbers below are copied from the files named in the
[cross-reference table](#cross-reference-manuscript-to-evidence).

1. **Policy sensitivity (Table 7).** On identical candidate sets,
   equal-weight (w = 0.5) and confidence-only (w = 1) selection choose
   disjoint optimal candidates in **29.3%** of cases in single-feature mode
   (95% dataset-bootstrap interval 25.1–33.3) and **33.2%** in conjunctive
   mode (28.7–37.5). The rate is 20.5% for binary classification and 47.8%
   for plain regression, and ranges from 0 to 83% across datasets. This
   replaces the 28.7% of arXiv v2, which used first-maximiser ties,
   block-level averaging and CE 0.11.3. Disagreement measures *sensitivity
   to the policy*, not explanation quality. Deterministic top-1 selection
   (one candidate per policy, smallest index among exact maxima) gives
   29.6 / 34.7% on the same cases, 0.0–3.6 points above the tie-aware rate
   (`evidence/supplement/r26_*`); the tie-aware rate remains the primary
   measure.
2. **Robustness.** Task-level disagreement varies by at most 9.7 percentage
   points across three seeds, but individual datasets vary much more (mean
   seed range 10.7–21.3 points). Larger calibration sets lower disagreement
   for binary classification (−11.4 points from 100 to 500) and thresholded
   regression (−2.9 points), but not for plain regression. A linear model on
   identical splits changes disagreement substantially on abalone, so
   sensitivity depends on the learner. That check covers one dataset per task
   and is descriptive.
3. **Purpose eligibility (synthetic, known data-generating process).**
   Restricting candidates to the type that matches the stated purpose raises
   the share of returned explanations that serve the purpose by an oracle
   from 65.2% to 82.1% (challenge, single-feature). An independent fresh-data
   check, with its protocol fixed before generation, gave +16.2 points with
   CE 0.11.3; re-executed on the same data with CE 1.1.1 it gives +15.6
   (12.6–19.5). The gain comes from **abstaining** when no eligible candidate
   exists (24.3% of challenge cases). With an already purpose-oriented ranking,
   the total number of successful explanations falls slightly (−0.7 to −4.7
   points).
4. **No demonstrated benefit from uncertainty weighting** (negative and
   inconclusive results).
   * In the protocol-fixed decision task, equal-weight selection had
     *higher* oracle regret than prediction-only ranking (+0.007, 0.003–0.011).
   * Within candidate sets, interval width is unrelated to the error of an
     alternative's estimate (Spearman ≈ 0).
   * Restricting to strictly uncertainty-reducing candidates did not improve
     post-selection reliability. An exploratory sign of harm did not
     replicate on fresh data (+0.22 points, −0.06 to +0.56).
5. **Stępka-style ideal-point selection is a normalisation variant of the
   article score.** With min-max normalisation on the non-dominated front,
   the L1 ideal point equals the w = 0.5 score (identical choices in all
   14,187 tested cases). Observed differences come from the normalisation
   reference, not from the scalarisation.
6. **Feasibility restrictions empty candidate sets.** Excluding immutable
   features (diabetes, California Housing) keeps only 18–68% of eligible
   candidates. For California Housing thresholded counter-oriented sets, it
   raises the share of empty results from 37% to 69% (single-feature) and
   from 21% to 62% (conjunctive). This is feasibility of the stated
   condition, not causal recourse.
7. **δ-CLUE transfer.** The archived outputs reproduce every published
   δ-CLUE statistic exactly (e.g. 85.2% of cases with candidates; 11.3% and
   12.7% disagreement). The candidates themselves cannot be regenerated from
   this repository.
8. **CE version.** All experiments were rerun with CE 1.1.1, which fixes a
   defect in CE 0.11.3 (used for arXiv v2) that mislabelled or omitted
   single-feature *categorical* alternatives. CE 1.1.1 also computes
   thresholded-regression probabilities more precisely. Candidate counts
   therefore differ from arXiv v2 Table 6, and thresholded regression now
   has empty candidate sets in 4.8% of cases. The conclusions above hold
   under both versions; see [CE versions](#ce-versions).

## The four experiment groups

| Group | What it tests | How to read it | Does **not** support |
| --- | --- | --- | --- |
| **Reference benchmark**: 41 Appendix B datasets, random forest, seed 42, calibration 100, single and conjunctive modes | Candidate multiplicity (Table 6) and tie-aware policy disagreement (Table 7); eligibility, Stępka-style selection, policy grid, plain-regression normalisation, immutable-feature restriction, coordinate ranges | Descriptive behaviour of the selection layer on CE 1.1.1 output. The dataset is the inference unit. | Explanation quality, user benefit, or claims about other generators |
| **Robustness study**: seeds 42/123/2024 × calibration 100/300/500, plus a matched random-forest-vs-linear check on diabetes, wineR and abalone | Stability of disagreement and multiplicity | Seeds are repeated observations within datasets, not new datasets | General model-family claims (one dataset per task) |
| **Synthetic oracle studies**: known data-generating process, 20 + 10 replicates | (a) decision regret; (b) E1 purpose suitability, E2 post-selection reliability, E3 sensitivity; (c) two fresh-data confirmatory contrasts | Oracle truth is available, so relevance and error can be measured. (a) and (c) follow internally fixed protocols; (b) is exploratory. | Human decision quality, real-world recourse, coverage guarantees, transfer to the benchmark |
| **δ-CLUE transfer check**: five binary datasets, archived outputs | Whether the selection interface applies to a second generator | Reproduction of archived statistics only | Regeneration of δ-CLUE candidates, or generator comparison |

The synthetic-study protocols were fixed and recorded in this repository
before the corresponding results were computed. They are not formally
preregistered with an external registry. A detailed reviewer-by-reviewer
account is in [`reviewer_evidence_summary.md`](reviewer_evidence_summary.md).

## Cross-reference: manuscript to evidence

"Section" refers to the arXiv v2 structure; the revised numbering may differ.
All paths are relative to this folder.

| Manuscript element | Result files | Protocol or method | Regenerate from saved records |
| --- | --- | --- | --- |
| §5.1 protocol, Appendix B datasets | `evidence/all/run_manifest.json` (versions, dataset SHA-256, unit states) | This README, [Method notes](#method-notes) | `run_reviewer_evidence.py --full --steps validate export` |
| Table 6, candidate multiplicity | `evidence/all/table6.tex`, `table6_compatibility.csv` | Method notes | same |
| Table 7, policy disagreement | `evidence/all/table7.tex`, `table7.csv`, `table7_datasets.csv`, `table7_details.json` | Method notes | same |
| §5.3 text, other policy pairs (−0.5/0.5, 0.5/0, 0/1) | `evidence/all/supplementary_policy_pairs.csv` | Method notes | same |
| Policy-weight grid (R1.7) | `evidence/all/policy_grid.csv`, `policy_grid_blocks.csv` | Method notes | same |
| Plain-regression normalisation (§3.4, Appendix A.1) | `evidence/all/normalization_sensitivity*.csv` | Method notes | same |
| Eligibility and empty sets (R1.8) | `evidence/all/eligibility*.csv`, `immutable_restriction.csv` | `feature_semantics.py` | same |
| Stępka comparison (R1.1) | `evidence/all/ideal_point_*.csv`, `ideal_point_method.md` | `ideal_point_method.md` | same |
| Coordinate ranges (Reviewer 2) | `evidence/all/coordinate_ranges.csv` | Method notes | same |
| Robustness (R1.5) | `evidence/all/robustness_{summary,datasets,blocks,calibration_effect,multiplicity}.csv`, `model_family_comparison.csv` | Method notes | same |
| Deterministic top-1 disagreement (R2.6) | `evidence/supplement/r26_top1_disagreement*.csv` | `supplementary_analyses.py` docstring | `python supplementary_analyses.py` |
| CE version comparison (1.1.1 vs 0.11.3) | `evidence/ce-0.11.3/*_by_version.csv` | [CE versions](#ce-versions) | `compare_ce_versions.py` (needs both exports) |
| CE 0.11.3 categorical defect | `evidence/ce-0.11.3/ce_categorical_defect.csv` | `ce_categorical_defect.py` docstring | `python ce_categorical_defect.py` (needs the 0.11.3 archive) |
| Decision-regret experiment (R1.3) | `evidence/usefulness/*.csv`, `usefulness/RESULTS.md` | `usefulness/PROTOCOL.md` | `python usefulness/usefulness_experiment.py --analyze` |
| Purpose suitability (REV-22, R1.1–3) | `evidence/usefulness_followup/table_purpose_suitability.tex`, `e1_*.csv` | `usefulness/PROTOCOL_FOLLOWUP.md` | `python usefulness/purpose_analysis.py && python usefulness/make_tables.py` |
| Post-selection reliability (R1.4) | `evidence/usefulness_followup/table_reliability.tex`, `e2_*.csv` | same | same |
| Reliability bins with uniform random selection (R2.3) | `evidence/supplement/r23_*.csv` | `supplementary_analyses.py` docstring | `python supplementary_analyses.py` |
| Supplementary material (per-dataset disagreement, multiplicity, robustness, R2.3/R2.6) | `evidence/supplementary_material.zip` (copies of the files above) | `README.txt` inside the archive | `python supplementary_analyses.py --package-only` |
| Sensitivity, normalisation equivalence, regret decomposition (R1.7, R2.4) | `evidence/usefulness_followup/table_sensitivity.tex`, `e3_*.csv` | same | same |
| Estimand alignment | `evidence/usefulness_followup/estimand_gap*.csv` | `usefulness/oracle_alignment.py` docstring | requires the raw archive |
| Confirmatory contrasts | `evidence/usefulness_followup/confirmatory_contrasts.csv` | `usefulness/PROTOCOL_CONFIRMATORY.md` | `python usefulness/confirmatory.py` |
| §5.4 δ-CLUE | `evidence/delta_clue/*`, `delta_clue/full_delta_clue/` | `delta_clue/README.md` | `python delta_clue/summarize_delta_clue.py` |
| Figure 4 (California Housing illustration) and the worked example (Tables 3–5, Figures 2–3, 5) | not produced here | n/a | n/a |
| Reviewer mapping and proposed manuscript text | `reviewer_evidence_summary.md` | n/a | n/a |

### Authoritative evidence

* **`evidence/all/`** is the authoritative export of the completed 381-unit
  benchmark with CE 1.1.1 (381 of 381 units valid, no split-consistency
  problems). It contains every reference-run file, including Tables 6/7,
  because those are computed from the seed-42/calibration-100 subset of the
  same units.
* **`evidence/usefulness/`** and **`evidence/usefulness_followup/`** hold the
  synthetic results with CE 1.1.1; **`evidence/delta_clue/`** holds the
  δ-CLUE reproduction (independent of CE).
* **`evidence/raw_results_archive.json`** describes the CE 1.1.1 raw-records
  archive (below).
* **`evidence/ce-0.11.3/`** keeps what is specific to the earlier CE 0.11.3
  run: the arXiv v2 Table 6 match, the scope of the categorical defect, the
  raw-archive manifest of that run, and the version comparison. The complete
  CE 0.11.3 evidence is in Git at commit `203927e` (`evidence/`).

### Manuscript correspondence

* Protocol compatibility with arXiv v2 was checked on the CE 0.11.3 run:
  * Table 6 was reproduced within 0.01 candidates (binary) and 0.5
    candidates (all settings); see `evidence/ce-0.11.3/table6_compatibility.csv`.
  * All five δ-CLUE statistics are reproduced exactly; see
    `evidence/delta_clue/delta_clue_reproduction.json`.
* With CE 1.1.1, Table 6 **must be revised**: `evidence/all/table6.tex` and
  `evidence/ce-0.11.3/candidate_counts_by_version.csv` give the new counts.
* The revised manuscript was not available, so exact agreement between its
  final text and these files could not be verified.
* The numbers in this README and in `reviewer_evidence_summary.md` were
  checked against the result files.

## Known defects and limitations

* **Empty candidate sets in thresholded regression.** With CE 1.1.1, 4.8%
  of thresholded-regression cases have no alternative at all (up to 37% for
  mortgage). Their factual probability lies at the edge of the calibration
  distribution, so every alternative falls in the same Venn–Abers bin and has
  the factual interval; CE drops such alternatives by design. These cases are
  excluded from disagreement rates (`n_valid` in `table7.csv`).
* **Earlier CE 0.11.3 results (arXiv v2) are affected by a CE defect**; see
  [CE versions](#ce-versions).
* **Dataset provenance.** The 41 data files were added in the repository's
  initial commit without upstream source, version or licence metadata. Their
  SHA-256 hashes, row counts and feature counts are recorded in
  `run_manifest.json`. Unresolved:
  * `german` has 955 rows and 27 encoded features, unlike the 1,000-row UCI
    original.
  * The Pima `diabetes` column identities are inferred from the file's first
    record and shape.
  * `concrete` and `mortgage` are read from the misspelled historical files
    `concreate.txt` and `mortage.txt`.
* **California Housing.** 207 missing `total_bedrooms` values are imputed by
  the median of the proper training split, because CE calibration rejects
  missing values. In the CE 0.11.3 run this changed Table 7 by at most 0.2
  points relative to an earlier unimputed seed-42 unit.
* **δ-CLUE.** Only outputs were archived. `common_delta_clue.py` is a later
  revision of the method (22 of 25 configuration fields match; categorical
  handling changed), its driver script is missing, and PyTorch is not part of
  the environment. Archived statistics are reproduced; candidates are not.
* **Scope of the synthetic studies.** They use one data-generating process,
  one learner and one decision rule. They make no claims about human
  decisions, real-world recourse or post-selection coverage, and Venn–Abers
  widths are not treated as coverage intervals.
* **Model-family check.** One dataset per task; descriptive only.
* **Code provenance.** The CE 1.1.1 units were generated from the working
  tree on top of commit `203927e`; the CE 1.1.1 adaptations used for that run
  (conjunction ranking, version-aware oracle alignment, output paths) were
  committed afterwards in `8775ee8`. Each unit records its configuration and
  software versions but not a commit hash. The release tag
  `when-explanations-compete-v1.0` identifies the published state.

## CE versions

The arXiv v2 experiments and the first revision run used CE 0.11.3. Every
experiment except δ-CLUE was rerun with CE 1.1.1; all other packages are
unchanged. Three CE changes matter here:

* **Categorical alternatives (CE issue #270, fixed in 1.1.1).** CE 0.11.3
  removed the factual category from the category list but indexed the
  per-category predictions by the reduced position. Single-feature
  alternatives after the factual category carried the previous category's
  prediction, and the last category was never offered. In the 0.11.3
  reference run up to 83% (german), 70% (ttt) and 60% (anacalt) of intended
  single-feature alternatives were missing (upper bounds), and up to 29% of
  reported single-feature candidates carried a shifted label
  (`evidence/ce-0.11.3/ce_categorical_defect.csv`). arXiv v2 Table 6 matches
  that run, so the published experiment shares the truncation. With CE 1.1.1
  every stored synthetic candidate is reproduced at its stated category,
  confirming the fix.
* **Thresholded-regression precision (CE issue #251, 1.0.2).** Calibration
  scores are rounded to 10 instead of 4 decimals. This changes P(y ≤ t) by up
  to 0.11 in the smoke data and removes alternatives whose interval was only
  spuriously different from the factual one. Thresholded single-feature sets
  shrink from 11.8 to 7.3 candidates on average.
* **Conjunction candidates (ADR-042, 1.1.0).** `add_conjunctions` now ranks
  its candidate rules by the ensured score with weight 0.5 by default. That
  would let the w = 0.5 policy under study choose the candidate pool, so the
  study requests the article's |Δp| ranking explicitly
  (`rnk_metric="feature_weight"`, see `common_ensure.conjunction_kwargs`).
  Smoke runs confirmed identical conjunctive candidates on numeric data
  except where exact |Δp| ties at the top-5 boundary are now broken by
  narrower interval, then lower index (at most one case per smoke unit).

Effect on the main results (`evidence/ce-0.11.3/*_by_version.csv`):

| Result | CE 0.11.3 | CE 1.1.1 |
| --- | --- | --- |
| Table 7, all settings, single / conjunctive | 31.5 / 34.1% | 29.3 / 33.2% |
| Table 7, thresholded regression, single | 20.9% | 16.2% |
| Table 6, thresholded candidates (single, p50) | 11.7 | 7.5 |
| Table 6, binary conjunctive candidates | 69.3 | 93.4 |
| Synthetic regret A − P | +0.0062 | +0.0069 |
| Purpose eligibility C1 (confirmatory) | +16.2 | +15.6 |
| Ensured eligibility C2 (confirmatory) | +0.14, not confirmed | +0.22, not confirmed |

No conclusion changes. The manuscript should report the CE 1.1.1 values and
state that the version fixes the categorical defect.

## Reproduction

Commands are run **from this study folder**:
`studies/when-explanations-compete-policy-aware-selection-under-uncertainty`.
Scripts resolve their own paths, and datasets are read from the repository's
`data/` folder; nothing is downloaded.

### Environment

The results were produced with CPython 3.11.9 on Windows 11 (22 logical
CPUs, 32 GB RAM). `requirements-lock.txt` is the exact package set, and a
fresh environment built from it was verified identical. `environment.yml`
pins the same versions for conda.

```bash
# Bash (Linux/macOS/Git Bash)
python3.11 -m venv .venv
source .venv/bin/activate            # Git Bash on Windows: source .venv/Scripts/activate
python -m pip install -r requirements-lock.txt
```

```powershell
# Windows PowerShell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

Or with conda: `conda env create -f environment.yml && conda activate when-explanations-compete`.

### 1. Inspect results without computation

Read the files in `evidence/` (CSV, JSON, LaTeX), the result notes
`usefulness/RESULTS.md` and `usefulness/RESULTS_FOLLOWUP.md`, and
`reviewer_evidence_summary.md`. No environment is needed.

### 2. Regenerate tables and analyses from saved candidate records

Download [`wec-raw-results.tar.gz`](https://github.com/kristinebergs/calibrated-explanations-studies/releases/download/when-explanations-compete-v1.0/wec-raw-results.tar.gz)
(146 MB, SHA-256 `b87bf5ea1cc78f2df5f4be65653c1c3dc23341fb353d04fb81c026d235c798e3`;
`evidence/raw_results_archive.json` lists per-file hashes) and restore it:

```bash
python package_raw_results.py --verify /path/to/wec-raw-results.tar.gz
tar -xzf /path/to/wec-raw-results.tar.gz
mkdir -p results && cp -r wec-raw-results/* results/   # PowerShell: Copy-Item -Recurse wec-raw-results\* results\
python run_reviewer_evidence.py --full --steps validate export   # benchmark -> evidence/all (about 5 min)
python usefulness/usefulness_experiment.py --analyze
python usefulness/purpose_analysis.py                            # about 4 min
python usefulness/make_tables.py
python usefulness/confirmatory.py
python supplementary_analyses.py --package                       # R2.3/R2.6 and the supplement zip
python delta_clue/summarize_delta_clue.py                         # needs only the tracked CSVs
python -m unittest discover -s tests
```

This regeneration was verified: all 61 published CE 1.1.1 evidence files
were reproduced byte for byte. The only exception is the `generated`
timestamp in `evidence/all/run_manifest.json`. The supplementary analyses
in `evidence/supplement/` were added later from the same saved records. The archive contains Python
pickles, so load only a hash-verified copy.

The CE 0.11.3 raw records are a separate archive described by
`evidence/ce-0.11.3/raw_results_archive.json`. To rerun
`ce_categorical_defect.py`, extract it and rename its `reviewer_full` folder
to `results/reviewer_0113`.

### 3. Reproduce the experiments from scratch

Expensive: the benchmark took about 15 CPU-hours (2.5 hours with 6 workers).
Run only one parallel job at a time, because concurrent pools exhausted
32 GB of memory.

```bash
python run_reviewer_evidence.py --smoke                                  # 7-unit check, outputs under results/
python run_reviewer_evidence.py --full --steps generate --workers 6      # 381 units, resumable
python run_reviewer_evidence.py --full --steps validate export
python usefulness/usefulness_experiment.py --generate --workers 6        # 40 synthetic units
python usefulness/oracle_alignment.py --workers 6
python usefulness/usefulness_experiment.py --generate --replicates 1000-1009 --cal-sizes 100
python usefulness/oracle_alignment.py --replicates 1000-1009 --cal-sizes 100
# then the analysis commands of step 2
```

* Generation resumes at the unit level. Failed units are recorded in
  `results/reviewer_full/status/` and retried.
* An invalid saved unit stops generation until it is inspected; rerun with
  `--quarantine-invalid` to move it aside and recompute it.
* Bit-for-bit candidate equality was verified for repeated runs on the same
  platform and versions. Other platforms or BLAS builds may differ in the
  last digits.
* The δ-CLUE experiment cannot be rerun from this repository.

### Recorded configuration

| Item | Value |
| --- | --- |
| Benchmark | 41 datasets (5 binary, 12 multiclass, 24 regression); 100 test cases; calibration pool 500; calibration sizes 100/300/500 (subsample seed = split seed + size); seeds 42/123/2024; `n_top_features=5`, `max_rule_size=2`, conjunction candidates ranked by abs(Δp) (`rnk_metric="feature_weight"`); random forest (scikit-learn defaults, `random_state=seed`); plain-regression difficulty from forest variance (kNN, k = 25, for the matched check); thresholds at the 25/50/75th percentiles of non-test targets; plain-regression intervals at the 5th/95th percentiles |
| Table 7 statistics | tie tolerance: a score is optimal if abs(S − S_max) ≤ max(1e-12, 1e-9·abs(S_max)) (`math.isclose`); dataset bootstrap with 2,000 draws, seed 1729 |
| Synthetic studies | replicates 0–19 (seeds 5000–5019, calibration 100 and 500) and 1000–1009 (seeds 6000–6009, calibration 100); 1,000 training, 500 calibration-pool and 100 test observations; replicate bootstrap with 10,000 draws, seed 2027 |
| Units | 381 benchmark and 50 synthetic. Each stores its configuration, software versions and SHA-256 split fingerprints |

## Method notes

* **Score.** S_w = (1−|w|)(1−U) + |w|·D_w, with D_w = C for w ≥ 0 and 1 − C
  otherwise, following article equations (1)–(2).
  * Classification and thresholded regression use calibrated probabilities
    directly.
  * Plain regression min-max scales predictions and conformal widths over
    the *eligible* candidates. A constant coordinate becomes 0.
* **Tie-aware disagreement.** Two policies disagree when their sets of
  optimal candidates are disjoint. A candidate is optimal if its score is
  within max(1e-12, 1e-9·abs(S_max)) of the maximum. Ties are kept as sets;
  the smallest candidate index is used only when one record must be shown.
  The supplementary top-1 rate (R2.6) instead takes the smallest index among
  exact maxima. The synthetic selectors return the smallest index within
  1e-12 + 1e-9·abs(best) of the best score.
* **Aggregation.** Case rates are averaged over thresholds within a dataset,
  then equally over datasets. The "all task settings" row resamples datasets
  as clusters, because plain and thresholded regression share datasets.
  Seeds and thresholds are never treated as independent datasets.
* **Calibration pool.** It is fixed at 500 for every unit (the original
  protocol's maximum calibration size). All calibration sizes and model
  families therefore share training and test splits, which is verified by
  fingerprints. A calibration-100 unit is bit-identical to the corresponding
  block of a combined 100/300/500 run.
* **Eligibility.** The types follow manuscript Table 2: strict
  uncertainty reduction U_j < U_0; counter-oriented (crossing 0.5);
  potential (the interval spans 0.5). Prediction decrease replaces
  counter-orientation where no boundary exists (multiclass, plain
  regression). CE's `ensured()` uses U_j ≤ U_0.
* **Synthetic oracle.** CE evaluates a stated condition at calibration
  quartiles (or their product for conjunctions).
  * `q_cond` is the population expectation of the stated condition and
    judges purpose suitability.
  * `q_ce` is the truth at CE's own evaluation points and judges estimation
    error.
  * Their mean gap (0.011–0.020) is not miscalibration.
* **Legacy material.** `export_ensure_tables_latex.py` reproduces the earlier
  first-maximiser diagnostics and must not be used for the revised Table 7.
  The 2024 ENSURED study is in `legacy/ensure`; `SOURCE_INVENTORY.md`
  records how its files were integrated.

## Folder contents

| Path | Purpose |
| --- | --- |
| `run_reviewer_evidence.py` | Benchmark schedule, generation, validation, export |
| `experiment_ensure_{binary,multiclass,regression}.py`, `common_ensure.py`, `models_ensure.py`, `datasets_ensure.py` | Candidate generation with CE |
| `reviewer_analysis.py` | All benchmark analyses and LaTeX tables |
| `feature_semantics.py` | Documented immutable features |
| `ce_categorical_defect.py` | Scope of the CE 0.11.3 defect (fixed in CE 1.1.1) |
| `compare_ce_versions.py` | Headline results under two CE versions |
| `supplementary_analyses.py` | R2.6 top-1 disagreement, R2.3 random-selection reliability bins, supplement zip |
| `package_raw_results.py` | Builds and verifies the raw-records archive |
| `usefulness/` | Synthetic studies: protocols, code, results notes |
| `delta_clue/`, `common_delta_clue.py` | Archived δ-CLUE outputs, summary script, later method revision |
| `evidence/` | Published results; `evidence/supplement/` and `supplementary_material.zip` hold the supplementary analyses and archive |
| `tests/` | 33 focused tests (synthetic checks, never empirical results) |
| `requirements-lock.txt`, `environment.yml` | Exact environment |
| `results/` | Raw units and logs; ignored by Git and distributed as the archive |
