"""Two supplementary analyses from saved candidate records (no regeneration).

R2.6  Deterministic top-1 disagreement. For every Table 7 case, one candidate
      is chosen per policy as the stored candidate with the exact maximum
      score (smallest stored index among exact maxima, i.e. ``np.argmax`` on
      the stored order). Disagreement means the two choices differ. Valid
      cases, the case -> threshold -> dataset aggregation and the dataset
      (cluster) bootstrap are identical to Table 7. The tie-aware rate stays
      the primary measure and is reported alongside.

R2.3  Uniform random selection in the E2 reliability bins. For the identical
      cases and purpose-eligible sets that define the existing E2 bins
      (``evidence/usefulness_followup/e2_reliability_bins.csv``), every
      eligible candidate contributes weight 1/n to the bin of its C, so the
      bins are the exact expectation of uniform random selection (no Monte
      Carlo noise). Summary: weighted mean |mean C - mean q_ce| over bins.
      Descriptive only; it is not a calibration or coverage guarantee.

    python supplementary_analyses.py            # writes evidence/supplement
    python supplementary_analyses.py --package  # also builds the supplement zip

Inputs: ``results/reviewer_full/units`` (seed 42, calibration 100, random
forest) and ``results/usefulness/aligned``. Only trusted local pickles are read.
"""

from __future__ import annotations

import argparse
import csv
import math
import pickle
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for path in (str(HERE), str(HERE / "usefulness")):
    if path not in sys.path:
        sys.path.insert(0, path)

import reviewer_analysis as ra  # noqa: E402

UNITS = HERE / "results" / "reviewer_full" / "units"
EVIDENCE = HERE / "evidence"
OUT = EVIDENCE / "supplement"
ARCHIVE = EVIDENCE / "supplementary_material.zip"


# ---------------------------------------------------------------------------
# R2.6: deterministic top-1 disagreement


def top1(scores: dict[int, float]) -> int | None:
    finite = {i: s for i, s in scores.items() if math.isfinite(s)}
    if not finite:
        return None
    best = max(finite.values())
    return min(i for i, s in finite.items() if s == best)


def top1_case(case: dict, left: float = 0.5, right: float = 1.0) -> dict:
    coords = ra.rank_coordinates(case)
    i = top1(ra._scores_from_coords(coords, left))
    j = top1(ra._scores_from_coords(coords, right))
    if i is None or j is None:
        return {"valid": 0, "disagreement": 0}
    return {"valid": 1, "disagreement": int(i != j)}


def top1_dataset_rates(blocks: list[dict]) -> list[dict]:
    """Same aggregation as ``reviewer_analysis._dataset_rates``."""
    grouped = defaultdict(list)
    for block in blocks:
        rows = [top1_case(case) for case in block["cases"]]
        counts = {k: sum(r[k] for r in rows) for k in ("valid", "disagreement")}
        if counts["valid"]:
            grouped[(block["task"], block["mode"], block["dataset"])].append(counts)
    out = []
    for (task, mode, dataset), obs in sorted(grouped.items()):
        out.append({"task": task, "mode": mode, "dataset": dataset,
                    "disagreement_rate": float(np.mean([c["disagreement"] / c["valid"] for c in obs])),
                    "valid": sum(c["valid"] for c in obs), "disagreement": sum(c["disagreement"] for c in obs),
                    # ties are not defined for top-1; zeros keep _pair_summary's schema
                    "tie_left": 0, "tie_right": 0, "tie_either": 0,
                    "median_abs_delta_c": None, "median_abs_delta_u": None})
    return out


def r26() -> list[dict]:
    paths = sorted(UNITS.glob("*__random_forest__forest_variance__seed42__cal100.pkl"))
    blocks = ra.reference_blocks(ra.load_blocks(paths))
    datasets = top1_dataset_rates(blocks)
    summary = ra._pair_summary(datasets)
    table7 = {(r["task"], r["mode"]): r for r in ra_read(EVIDENCE / "all" / "table7.csv")}
    rows = []
    for r in summary:
        ref = table7[(r["task"], r["mode"])]
        if int(ref["n_valid"]) != r["n_valid"]:
            raise RuntimeError(f"Case set differs from Table 7: {r['task']} {r['mode']}")
        rows.append({"task": r["task"], "mode": r["mode"], "n_datasets": r["n_datasets"],
                     "n_valid": r["n_valid"], "n_disagreement_top1": r["n_disagreement"],
                     "top1_disagreement_pct": r["disagreement_pct"],
                     "top1_ci_low_pct": r["ci_low_pct"], "top1_ci_high_pct": r["ci_high_pct"],
                     "top1_dataset_min_pct": r["dataset_min_pct"], "top1_dataset_max_pct": r["dataset_max_pct"],
                     "tie_aware_disagreement_pct": float(ref["disagreement_pct"]),
                     "top1_minus_tie_aware_pp": r["disagreement_pct"] - float(ref["disagreement_pct"]),
                     "tie_either_pct": float(ref["tie_either_pct"])})
    ra._write_csv(OUT / "r26_top1_disagreement.csv", rows)
    ra._write_csv(OUT / "r26_top1_disagreement_datasets.csv",
                  [{k: d[k] for k in ("task", "mode", "dataset", "valid", "disagreement")}
                   | {"top1_disagreement_pct": 100 * d["disagreement_rate"]} for d in datasets])
    return rows


def ra_read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


# ---------------------------------------------------------------------------
# R2.3: uniform random selection in the E2 reliability bins


def r23() -> list[dict]:
    import purpose_analysis as pa

    bins = defaultdict(lambda: [0.0, 0.0, 0.0])  # weight, sum w*C, sum w*q_ce
    for unit in pa.load_units():
        for mode in pa.MODES:
            for purpose in ("challenge", "reinforcement"):
                for case in unit["modes"][mode]:
                    side = pa.factual_side(case)
                    if side == 0:
                        continue
                    coords = pa.coordinates(case)
                    truth = pa.oracle(case)
                    elig = pa.purpose_eligible(case, coords, purpose)
                    if not (elig & pa.ensured(case, coords)):
                        continue  # identical case set to the existing E2 bins
                    w = 1.0 / len(elig)
                    for i in elig:
                        b = min(int(coords[i]["C"] * 10), 9)
                        cell = bins[(unit["calibration_size"], mode, purpose, b)]
                        cell[0] += w
                        cell[1] += w * coords[i]["C"]
                        cell[2] += w * truth[i]["q_ce"]
    random_rows = [{"calibration_size": cal, "mode": mode, "purpose": purpose, "selector": "random_uniform",
                    "bin": f"[{b / 10:.1f},{(b + 1) / 10:.1f})", "n": n, "mean_C": sc / n, "mean_q_ce": sq / n}
                   for (cal, mode, purpose, b), (n, sc, sq) in sorted(bins.items())]
    existing = ra_read(EVIDENCE / "usefulness_followup" / "e2_reliability_bins.csv")
    for row in existing:
        for k in ("n", "mean_C", "mean_q_ce"):
            row[k] = float(row[k])
    combined = existing + random_rows
    for row in combined:
        row["calibration_size"] = int(row["calibration_size"])
    ra._write_csv(OUT / "r23_reliability_bins_with_random.csv", combined)

    groups = defaultdict(list)
    for row in combined:
        groups[(row["calibration_size"], row["mode"], row["purpose"], row["selector"])].append(row)
    summary = []
    for (cal, mode, purpose, selector), rows in sorted(groups.items()):
        total = sum(r["n"] for r in rows)
        gap = sum(r["n"] * abs(r["mean_C"] - r["mean_q_ce"]) for r in rows) / total
        signed = sum(r["n"] * (r["mean_C"] - r["mean_q_ce"]) for r in rows) / total
        summary.append({"calibration_size": cal, "mode": mode, "purpose": purpose, "selector": selector,
                        "n_cases": round(total, 6), "n_bins": len(rows),
                        "binned_abs_gap": gap, "mean_C_minus_q_ce": signed})
    ra._write_csv(OUT / "r23_reliability_gap_summary.csv", summary)
    return summary


# ---------------------------------------------------------------------------
# Supplementary-material archive (existing per-dataset results + the above)

SUPPLEMENT_FILES = {
    "disagreement": ["all/table7.csv", "all/table7_datasets.csv", "all/table7_details.json",
                     "all/supplementary_policy_pairs.csv"],
    "multiplicity": ["all/table6_compatibility.csv", "all/robustness_multiplicity.csv",
                     "all/robustness_blocks.csv"],
    "robustness": ["all/robustness_datasets.csv", "all/robustness_summary.csv",
                   "all/robustness_calibration_effect.csv", "all/model_family_comparison.csv"],
    "supplementary_analyses": ["supplement/r26_top1_disagreement.csv",
                               "supplement/r26_top1_disagreement_datasets.csv",
                               "supplement/r23_reliability_bins_with_random.csv",
                               "supplement/r23_reliability_gap_summary.csv"],
}

README = """When Explanations Compete: Policy-Aware Selection Under Uncertainty
Supplementary material: per-dataset results (CE 1.1.1 run)

All files are copies of the study's evidence exports; nothing here is
recomputed. Each CSV has a header row; percentages are 0-100.

disagreement/            Table 7 (tie-aware, w=0.5 vs w=1), per-dataset rates,
                         aggregation details, and all policy pairs.
multiplicity/            Candidate counts (Table 6), per seed/calibration size,
                         and per dataset/seed/threshold block (robustness_blocks:
                         mean_candidates, mean_non_increasing).
robustness/              Per-dataset rates across seeds, calibration sizes and
                         model families, with summaries.
supplementary_analyses/  r26_*: deterministic top-1 disagreement on the Table 7
                         cases with the same aggregation (tie-aware rate stays
                         primary). r23_*: E2 reliability bins with uniform random
                         selection over the same eligible sets (weights 1/n per
                         case; descriptive, no calibration or coverage claim).

Source: studies/when-explanations-compete-policy-aware-selection-under-uncertainty
(evidence/all, evidence/supplement) in kristinebergs/calibrated-explanations-studies.
"""


def package() -> Path:
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(zipfile.ZipInfo("README.txt", (2026, 1, 1, 0, 0, 0)), README)
        for folder, files in SUPPLEMENT_FILES.items():
            for rel in files:
                source = EVIDENCE / rel
                info = zipfile.ZipInfo(f"{folder}/{source.name}", (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, source.read_bytes())
    return ARCHIVE


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", action="store_true", help="also build evidence/supplementary_material.zip")
    parser.add_argument("--package-only", action="store_true", help="only rebuild the zip")
    args = parser.parse_args()
    if not args.package_only:
        OUT.mkdir(parents=True, exist_ok=True)
        for row in r26():
            print(f"R2.6 {row['task']:24s} {row['mode']:9s} top-1 {row['top1_disagreement_pct']:5.1f} "
                  f"tie-aware {row['tie_aware_disagreement_pct']:5.1f}")
        for row in r23():
            if row["calibration_size"] == 100:
                print(f"R2.3 {row['mode']:9s} {row['purpose']:13s} {row['selector']:15s} "
                      f"gap {row['binned_abs_gap']:.4f} signed {row['mean_C_minus_q_ce']:+.4f}")
    if args.package or args.package_only:
        print("written", package())


if __name__ == "__main__":
    main()
