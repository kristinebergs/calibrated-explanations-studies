# When Explanations Compete: Policy-Aware Selection Under Uncertainty

Supplementary research artifact for the article by **Helena Löfström, Tuwe
Löfström and Johan Hallberg Szabadváry**, *When Explanations Compete:
Policy-Aware Selection Under Uncertainty*.

The latest public version is arXiv:2410.05479v2 (6 October 2026,
[doi:10.48550/arXiv.2410.05479](https://doi.org/10.48550/arXiv.2410.05479)).
This artifact supports the **revised manuscript** prepared in response to
review. That revision was not available when the artifact was assembled; see
[Manuscript correspondence](#manuscript-correspondence).

Cite this artifact through the release or commit identifier added at
publication. No release, DOI or commit hash has been assigned yet.

## Research question and contribution

An explanation generator (here Calibrated Explanations, CE, version 0.11.3)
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
   disjoint optimal candidates in **31.5%** of cases in single-feature mode
   (95% dataset-bootstrap interval 26.3–36.5) and **34.1%** in conjunctive
   mode (28.9–39.3). The rate is 19.7% for binary classification and 48.2%
   for plain regression, and ranges from 0 to 85% across datasets. This
   replaces the 28.7% of arXiv v2, which used first-maximiser ties and
   block-level averaging. Disagreement measures *sensitivity to the policy*,
   not explanation quality.
2. **Robustness.** Task-level disagreement varies by at most 9.2 percentage
   points across three seeds, but individual datasets vary much more (mean
   seed range 10.6–22.9 points). Larger calibration sets lower disagreement
   for binary classification (−11.3 points from 100 to 500) and thresholded
   regression (−5.9 points), but not for plain regression. A linear model on
   identical splits changes disagreement substantially on abalone, so
   sensitivity depends on the learner. That check covers one dataset per task
   and is descriptive.
3. **Purpose eligibility (synthetic, known data-generating process).**
   Restricting candidates to the type that matches the stated purpose raises
   the share of returned explanations that serve the purpose by an oracle
   from 65.8% to 83.0% (challenge, single-feature). An independent fresh-data
   check, with its protocol fixed before generation, gave +16.2 points
   (13.2–20.0). The gain comes from **abstaining** when no eligible candidate
   exists (24.7% of challenge cases). With an already purpose-oriented ranking,
   the total number of successful explanations falls slightly (−1.2 to −5.3
   points).
4. **No demonstrated benefit from uncertainty weighting** (negative and
   inconclusive results).
   * In the protocol-fixed decision task, equal-weight selection had
     *higher* oracle regret than prediction-only ranking (+0.006, 0.003–0.010).
   * Within candidate sets, interval width is unrelated to the error of an
     alternative's estimate (Spearman ≈ 0).
   * Restricting to strictly uncertainty-reducing candidates did not improve
     post-selection reliability. An exploratory sign of harm did not
     replicate on fresh data (+0.14 points, −0.10 to +0.39).
5. **Stępka-style ideal-point selection is a normalisation variant of the
   article score.** With min-max normalisation on the non-dominated front,
   the L1 ideal point equals the w = 0.5 score (identical choices in all
   14,010 tested cases). Observed differences come from the normalisation
   reference, not from the scalarisation.
6. **Feasibility restrictions empty candidate sets.** Excluding immutable
   features (diabetes, California Housing) keeps only 18–68% of eligible
   candidates. For California Housing thresholded counter-oriented sets, it
   raises the share of empty results from 39% to 69% (single-feature) and
   from 24% to 65% (conjunctive). This is feasibility of the stated
   condition, not causal recourse.
7. **δ-CLUE transfer.** The archived outputs reproduce every published
   δ-CLUE statistic exactly (e.g. 85.2% of cases with candidates; 11.3% and
   12.7% disagreement). The candidates themselves cannot be regenerated from
   this repository.
8. **Known defect.** CE 0.11.3 mislabels or omits some single-feature
   *categorical* alternatives (see [Limitations](#known-defects-and-limitations)).
   The published candidate sets for categorical-heavy datasets are
   therefore truncated.

## The four experiment groups

| Group | What it tests | How to read it | Does **not** support |
| --- | --- | --- | --- |
| **Reference benchmark**: 41 Appendix B datasets, random forest, seed 42, calibration 100, single and conjunctive modes | Candidate multiplicity (Table 6) and tie-aware policy disagreement (Table 7); eligibility, Stępka-style selection, policy grid, plain-regression normalisation, immutable-feature restriction, coordinate ranges | Descriptive behaviour of the selection layer on CE 0.11.3 output. The dataset is the inference unit. | Explanation quality, user benefit, or claims about other generators |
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
| Plain-regression normalisation (§6) | `evidence/all/normalization_sensitivity*.csv` | Method notes | same |
| Eligibility and empty sets (R1.8) | `evidence/all/eligibility*.csv`, `immutable_restriction.csv` | `feature_semantics.py` | same |
| Stępka comparison (R1.1) | `evidence/all/ideal_point_*.csv`, `ideal_point_method.md` | `ideal_point_method.md` | same |
| Coordinate ranges (Reviewer 2) | `evidence/all/coordinate_ranges.csv` | Method notes | same |
| Robustness (R1.5) | `evidence/all/robustness_{summary,datasets,blocks,calibration_effect,multiplicity}.csv`, `model_family_comparison.csv` | Method notes | same |
| CE categorical defect | `evidence/all/ce_categorical_defect.csv` | `ce_categorical_defect.py` docstring | `python ce_categorical_defect.py` |
| Decision-regret experiment (R1.3) | `evidence/usefulness/*.csv`, `usefulness/RESULTS.md` | `usefulness/PROTOCOL.md` | `python usefulness/usefulness_experiment.py --analyze` |
| Purpose suitability (REV-22, R1.1–3) | `evidence/usefulness_followup/table_purpose_suitability.tex`, `e1_*.csv` | `usefulness/PROTOCOL_FOLLOWUP.md` | `python usefulness/purpose_analysis.py && python usefulness/make_tables.py` |
| Post-selection reliability (R1.4) | `evidence/usefulness_followup/table_reliability.tex`, `e2_*.csv` | same | same |
| Sensitivity, normalisation equivalence, regret decomposition (R1.7, R2.4) | `evidence/usefulness_followup/table_sensitivity.tex`, `e3_*.csv` | same | same |
| Estimand alignment | `evidence/usefulness_followup/estimand_gap*.csv` | `usefulness/oracle_alignment.py` docstring | requires the raw archive |
| Confirmatory contrasts | `evidence/usefulness_followup/confirmatory_contrasts.csv` | `usefulness/PROTOCOL_CONFIRMATORY.md` | `python usefulness/confirmatory.py` |
| §5.4 δ-CLUE | `evidence/delta_clue/*`, `delta_clue/full_delta_clue/` | `delta_clue/README.md` | `python delta_clue/summarize_delta_clue.py` |
| Figure 4 (California Housing illustration) and the worked example (Tables 3–5, Figures 2–3, 5) | not produced here | n/a | n/a |
| Reviewer mapping and proposed manuscript text | `reviewer_evidence_summary.md` | n/a | n/a |

### Authoritative evidence

* **`evidence/all/`** is the authoritative export of the completed 381-unit
  benchmark (status COMPLETE: 381 of 381 units valid, no split-consistency
  problems). It contains every reference-run file, including Tables 6/7,
  because those are computed from the seed-42/calibration-100 subset of the
  same units.
* A separate reference-only export (`--scope reference`) is byte-identical
  for all shared analysis files. It is therefore kept only locally under
  `results/reviewer_full/exports_reference/` and not published.
* **`evidence/usefulness/`**, **`evidence/usefulness_followup/`** and
  **`evidence/delta_clue/`** hold the synthetic and δ-CLUE results.
* **`evidence/raw_results_archive.json`** describes the raw-records archive
  (below).

### Manuscript correspondence

* Values that should not change in revision were checked against arXiv v2:
  * Table 6 is reproduced within 0.01 candidates (binary) and 0.5 candidates
    (all settings); see `table6_compatibility.csv`.
  * All five δ-CLUE statistics are reproduced exactly; see
    `evidence/delta_clue/delta_clue_reproduction.json`.
* The revised manuscript was not available, so exact agreement between its
  final text and these files could not be verified.
* The numbers in this README and in `reviewer_evidence_summary.md` were
  checked against the result files.

## Known defects and limitations

* **CE 0.11.3 categorical-alternative defect.** `AlternativeExplanation.get_rules`
  removes the factual category but indexes per-category predictions by the
  reduced position. Single-feature alternatives after the factual category
  carry the previous category's prediction, and the last category is never
  offered. Conjunctions are unaffected. The same code is in the current CE
  development branch; CE was not modified.
  * The mapping was verified exactly in the synthetic study: every stored
    prediction was reproduced.
  * In the reference benchmark, up to 83% (german), 70% (ttt) and 60%
    (anacalt) of intended single-feature alternatives are missing (upper
    bounds), and up to 29% of reported single-feature candidates carry a
    shifted label (`ce_categorical_defect.csv`). arXiv v2 Table 6 matches
    the reference run, so the original experiment shares the truncation.
  * Coordinate-based results (Tables 6/7) describe the sets CE actually
    returns. Label-based results use feature identity only, which is correct.
    In the synthetic study, excluding mislabelled candidates changes no
    result by more than 1.04 points.
  * Rerunning the categorical-heavy datasets after a CE fix would change the
    candidate sets. That has not been done.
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
  missing values. This changed Table 7 by at most 0.2 points; the pre-fix
  unit is kept locally only.
* **δ-CLUE.** Only outputs were archived. `common_delta_clue.py` is a later
  revision of the method (22 of 25 configuration fields match; categorical
  handling changed), its driver script is missing, and PyTorch is not part of
  the environment. Archived statistics are reproduced; candidates are not.
* **Scope of the synthetic studies.** They use one data-generating process,
  one learner and one decision rule. They make no claims about human
  decisions, real-world recourse or post-selection coverage, and Venn–Abers
  widths are not treated as coverage intervals.
* **Model-family check.** One dataset per task; descriptive only.
* **Code provenance.** The units were generated from this working tree on
  top of commit `5f3b8a2` before it was committed. During the run two
  generation changes were made: median imputation (affecting only
  California Housing, whose units were recomputed) and short temporary file
  names (no effect on results). Each unit records its configuration and
  software versions but not a commit hash. Record the release commit when
  this artifact is committed.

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

Obtain `wec-raw-results.tar.gz` (164 MB; see `evidence/raw_results_archive.json`
for its SHA-256 and per-file hashes) and restore it:

```bash
python package_raw_results.py --verify /path/to/wec-raw-results.tar.gz
tar -xzf /path/to/wec-raw-results.tar.gz
mkdir -p results && cp -r wec-raw-results/* results/   # PowerShell: Copy-Item -Recurse wec-raw-results\* results\
python run_reviewer_evidence.py --full --steps validate export   # benchmark -> evidence/all (about 5 min)
python ce_categorical_defect.py
python usefulness/usefulness_experiment.py --analyze
python usefulness/purpose_analysis.py                            # about 4 min
python usefulness/make_tables.py
python usefulness/confirmatory.py
python delta_clue/summarize_delta_clue.py                         # needs only the tracked CSVs
python -m unittest discover -s tests
```

This regeneration was verified: all 64 published evidence files were
reproduced byte for byte. The only exception is the `generated` timestamp in
`evidence/all/run_manifest.json`. The archive contains Python pickles, so
load only a hash-verified copy.

### 3. Reproduce the experiments from scratch

Expensive: the benchmark took about 35 CPU-hours. Run only one parallel job
at a time, because concurrent pools exhausted 32 GB of memory.

```bash
python run_reviewer_evidence.py --smoke                                  # 7-unit check, outputs under results/
python run_reviewer_evidence.py --full --steps generate --workers 12     # 381 units, resumable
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
| Benchmark | 41 datasets (5 binary, 12 multiclass, 24 regression); 100 test cases; calibration pool 500; calibration sizes 100/300/500 (subsample seed = split seed + size); seeds 42/123/2024; `n_top_features=5`, `max_rule_size=2`; random forest (scikit-learn defaults, `random_state=seed`); plain-regression difficulty from forest variance (kNN, k = 25, for the matched check); thresholds at the 25/50/75th percentiles of non-test targets; plain-regression intervals at the 5th/95th percentiles |
| Table 7 statistics | tie tolerance 1e-12 + 1e-9·abs(max score); dataset bootstrap with 2,000 draws, seed 1729 |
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
  optimal candidates are disjoint. Ties are kept as sets; the smallest
  candidate index is used only when one record must be shown.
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
  * Their mean gap (0.015–0.022) is not miscalibration.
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
| `ce_categorical_defect.py` | Scope of the CE 0.11.3 defect |
| `package_raw_results.py` | Builds and verifies the raw-records archive |
| `usefulness/` | Synthetic studies: protocols, code, results notes |
| `delta_clue/`, `common_delta_clue.py` | Archived δ-CLUE outputs, summary script, later method revision |
| `evidence/` | Published results |
| `tests/` | 32 focused tests (synthetic checks, never empirical results) |
| `requirements-lock.txt`, `environment.yml` | Exact environment |
| `results/` | Raw units and logs; ignored by Git and distributed as the archive |
