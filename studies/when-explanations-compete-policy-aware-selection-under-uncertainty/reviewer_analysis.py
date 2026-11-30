"""Case-level reviewer diagnostics from saved, trusted experiment pickles.

All inference treats the dataset as the sampling unit. Seeds and regression
thresholds remain repeated observations within a dataset.
"""

from __future__ import annotations

import csv
import json
import math
import pickle
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from common_ensure import _min_max_scale, selection_score


SCORE_ATOL = 1e-12
SCORE_RTOL = 1e-9
TASKS = ("binary", "multiclass", "plain_regression", "thresholded_regression")
MODES = ("explore", "conjugate")


def argmax_set(scores: dict[int, float]) -> set[int]:
    """All finite maximizers within atol + rtol*abs(maximum)."""
    finite = {i: float(s) for i, s in scores.items() if s is not None and math.isfinite(float(s))}
    if not finite:
        return set()
    maximum = max(finite.values())
    return {i for i, value in finite.items() if math.isclose(value, maximum, rel_tol=SCORE_RTOL, abs_tol=SCORE_ATOL)}


def select_one(scores: dict[int, float]) -> int | None:
    """Choose the smallest stored candidate index when a single answer is needed."""
    winners = argmax_set(scores)
    return min(winners) if winners else None


def _valid_candidates(case: dict, indexes: Iterable[int] | None = None) -> list[dict]:
    wanted = None if indexes is None else set(indexes)
    valid = []
    seen = set()
    for candidate in case.get("candidates", []):
        i = int(candidate["candidate_index"])
        if i in seen:
            raise ValueError(f"Duplicate candidate index {i}")
        seen.add(i)
        if wanted is not None and i not in wanted:
            continue
        p, u = candidate.get("prediction"), candidate.get("uncertainty")
        if p is None or u is None:
            continue
        if not math.isfinite(float(p)) or not math.isfinite(float(u)) or float(u) < 0:
            continue
        valid.append(candidate)
    return valid


def rank_coordinates(case: dict, indexes: Iterable[int] | None = None) -> dict[int, tuple[float, float]]:
    """Normalize on the currently eligible ranking set for plain regression."""
    valid = _valid_candidates(case, indexes)
    if not valid:
        return {}
    p = np.asarray([x["prediction"] for x in valid], dtype=float)
    u = np.asarray([x["uncertainty"] for x in valid], dtype=float)
    if case.get("normalize", False):
        p, u = _min_max_scale(p), _min_max_scale(u)
    return {int(x["candidate_index"]): (float(p[j]), float(u[j])) for j, x in enumerate(valid)}


def scores_for(case: dict, weight: float, indexes: Iterable[int] | None = None) -> dict[int, float]:
    coords = rank_coordinates(case, indexes)
    return _scores_from_coords(coords, weight)


def _scores_from_coords(coords: dict[int, tuple[float, float]], weight: float) -> dict[int, float]:
    if not coords:
        return {}
    ids = list(coords)
    values = selection_score(
        np.asarray([coords[i][0] for i in ids]),
        np.asarray([coords[i][1] for i in ids]),
        weight,
    )
    return {i: float(values[j]) for j, i in enumerate(ids)}


def policy_disagreement(case: dict, left: float = 0.5, right: float = 1.0,
                        indexes: Iterable[int] | None = None) -> dict[str, int]:
    """Disagree exactly when the two optimal candidate sets are disjoint."""
    a = argmax_set(scores_for(case, left, indexes))
    b = argmax_set(scores_for(case, right, indexes))
    if not a or not b:
        return {"valid": 0, "disagreement": 0, "tie_left": 0, "tie_right": 0, "tie_either": 0}
    return {
        "valid": 1,
        "disagreement": int(not bool(a & b)),
        "tie_left": int(len(a) > 1),
        "tie_right": int(len(b) > 1),
        "tie_either": int(len(a) > 1 or len(b) > 1),
    }


def _bidirectional_frontier(coords: dict[int, tuple[float, float]]) -> set[int]:
    """Union of the confidence-increasing and decreasing Pareto frontiers."""
    kept = set()
    for sign in (1, -1):
        for i, (p, u) in coords.items():
            dominated = any(
                j != i and sign * q >= sign * p and v <= u
                and (sign * q > sign * p or v < u)
                for j, (q, v) in coords.items()
            )
            if not dominated:
                kept.add(i)
    return kept


def policy_pareto_indexes(case: dict, weight: float, indexes: Iterable[int]) -> set[int]:
    """Bidirectional screening; weight is retained for the public call shape."""
    return _bidirectional_frontier(rank_coordinates(case, indexes))


def select_policy(case: dict, weight: float, indexes: Iterable[int], *, screen: bool = False) -> int | None:
    """Normalize on eligibility, then hold coordinates fixed through screening."""
    coords = rank_coordinates(case, indexes)
    if screen:
        kept = _bidirectional_frontier(coords)
        coords = {i: value for i, value in coords.items() if i in kept}
    return select_one(_scores_from_coords(coords, weight))


def _task_label(task: str, threshold: str | None) -> str:
    return ("plain_regression" if threshold == "plain" else "thresholded_regression") if task == "regression" else task


def blocks_from_result(result: dict, source: str = "<memory>") -> list[dict]:
    """Flatten the nested result without treating thresholds as datasets."""
    task = result["task"]
    cfg = result["config"]
    blocks = []
    for dataset, ds in result["results"].items():
        if ds.get("meta", {}).get("skipped"):
            continue
        if task == "regression":
            settings = [("plain", ds.get("plain", {}))]
            settings += [(key, value) for key, value in ds.get("probabilistic", {}).items()]
        else:
            settings = [(None, ds)]
        for threshold, setting in settings:
            for cal_size, modes in setting.get("by_calibration_size", {}).items():
                for mode in MODES:
                    if mode not in modes:
                        continue
                    block = modes[mode]
                    if "cases" not in block:
                        raise ValueError(f"Missing case records: {source} {dataset} {threshold} {cal_size} {mode}")
                    cases = block["cases"]
                    case_ids = [int(case["case_index"]) for case in cases]
                    if len(case_ids) != len(set(case_ids)):
                        raise ValueError(f"Duplicate case index: {source} {dataset} {threshold} {cal_size} {mode}")
                    key = (
                        task, dataset, int(cfg["random_state"]), int(cal_size), threshold, mode,
                        cfg.get("model_family", "random_forest"), cfg.get("difficulty_kind", "forest_variance"),
                    )
                    blocks.append({"key": key, "task": _task_label(task, threshold), "dataset": dataset,
                                   "seed": key[2], "calibration_size": key[3], "threshold": threshold,
                                   "threshold_value": setting.get("threshold"), "mode": mode,
                                   "model_family": key[6], "difficulty_kind": key[7],
                                   "cases": cases, "source": source})
    return blocks


def load_blocks(paths: Iterable[Path]) -> list[dict]:
    """Reject duplicate dataset/seed/calibration/task/threshold/mode keys."""
    blocks = []
    seen = set()
    for path in paths:
        with Path(path).open("rb") as stream:
            result = pickle.load(stream)
        for block in blocks_from_result(result, str(path)):
            if block["key"] in seen:
                raise ValueError(f"Duplicate result key: {block['key']}")
            seen.add(block["key"])
            blocks.append(block)
    return blocks


def block_counts(block: dict, left: float = 0.5, right: float = 1.0) -> dict[str, int]:
    rows = [policy_disagreement(case, left, right) for case in block["cases"]]
    return {field: sum(row[field] for row in rows) for field in ("valid", "disagreement", "tie_left", "tie_right", "tie_either")}


def _dataset_rates(blocks: list[dict]) -> list[dict]:
    """Average threshold-specific case rates within each dataset."""
    grouped = defaultdict(list)
    for block in blocks:
        counts = block_counts(block)
        if counts["valid"]:
            grouped[(block["task"], block["mode"], block["dataset"])].append((block, counts))
    rows = []
    for (task, mode, dataset), observations in grouped.items():
        rates = [c["disagreement"] / c["valid"] for _, c in observations]
        rows.append({"task": task, "mode": mode, "dataset": dataset,
                     "disagreement_rate": float(np.mean(rates)),
                     "thresholds": [{"name": b["threshold"], "value": b["threshold_value"], **c} for b, c in observations],
                     "valid": sum(c["valid"] for _, c in observations),
                     "disagreement": sum(c["disagreement"] for _, c in observations),
                     "tie_left": sum(c["tie_left"] for _, c in observations),
                     "tie_right": sum(c["tie_right"] for _, c in observations),
                     "tie_either": sum(c["tie_either"] for _, c in observations)})
    return rows


def _bootstrap_dataset_mean(rates: list[float], seed: int = 1729, draws: int = 2000) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    sample = rng.choice(np.asarray(rates, dtype=float), size=(draws, len(rates)), replace=True)
    means = sample.mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: row.get(field) for field in fields} for row in rows)


def export_table7(blocks: list[dict], out_dir: Path, *, seed: int = 42, calibration_size: int = 100) -> list[dict]:
    """Reference RF table: case rates, then dataset rates, then dataset bootstrap."""
    selected = [b for b in blocks if b["seed"] == seed and b["calibration_size"] == calibration_size
                and b["model_family"] == "random_forest" and b["difficulty_kind"] == "forest_variance"]
    if not selected:
        raise ValueError("No reference Random Forest case records for Table 7")
    datasets = _dataset_rates(selected)
    rows = []
    for task in TASKS:
        for mode in MODES:
            group = [d for d in datasets if d["task"] == task and d["mode"] == mode]
            if not group:
                continue
            rates = [d["disagreement_rate"] for d in group]
            low, high = _bootstrap_dataset_mean(rates)
            n_valid = sum(d["valid"] for d in group)
            n_tie = sum(d["tie_either"] for d in group)
            rows.append({"task": task, "mode": mode, "n_datasets": len(group),
                         "n_valid": n_valid, "n_disagreement": sum(d["disagreement"] for d in group),
                         "n_tie_w05": sum(d["tie_left"] for d in group),
                         "n_tie_w1": sum(d["tie_right"] for d in group), "n_tie_either": n_tie,
                         "disagreement_pct": 100 * float(np.mean(rates)),
                         "ci_low_pct": 100 * low, "ci_high_pct": 100 * high,
                         "tie_either_pct": 100 * n_tie / n_valid})
    if not rows:
        raise ValueError("No valid case records for Table 7")
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    _write_csv(out_dir / "table7.csv", rows, fields)
    details = {"title": "Table 7. Task-specific policy sensitivity of explanation selection",
               "comparison": "w=0.5 versus w=1", "score_atol": SCORE_ATOL, "score_rtol": SCORE_RTOL,
               "aggregation": "case rate within threshold; equal mean of thresholds within dataset; equal mean and bootstrap of datasets",
               "bootstrap_draws": 2000, "bootstrap_seed": 1729,
               "reference": {"seed": seed, "calibration_size": calibration_size,
                             "model_family": "random_forest", "difficulty_kind": "forest_variance"},
               "datasets": datasets}
    (out_dir / "table7_details.json").write_text(json.dumps(details, indent=2, allow_nan=False), encoding="utf-8")
    latex = [r"\begin{table}[ht]", r"\centering",
             r"\caption{Table 7. Task-specific policy sensitivity of explanation selection}",
             r"\begin{tabular}{llrrrrr}", r"\hline",
             r"Task & Mode & Datasets & Valid & Disagree (\%) & 95\% CI & Ties (\%) \\", r"\hline"]
    for row in rows:
        latex.append(f"{row['task'].replace('_', ' ')} & {row['mode']} & {row['n_datasets']} & {row['n_valid']} & {row['disagreement_pct']:.1f} & [{row['ci_low_pct']:.1f}, {row['ci_high_pct']:.1f}] & {row['tie_either_pct']:.1f} " + r"\\")
    latex += [r"\hline", r"\end{tabular}", r"\end{table}"]
    (out_dir / "table7.tex").write_text("\n".join(latex) + "\n", encoding="utf-8")
    return rows


def reference_blocks(blocks: list[dict], datasets: set[str] | None = None) -> list[dict]:
    """The explicit paper reference: RF, seed 42, calibration size 100."""
    return [b for b in blocks if b["seed"] == 42 and b["calibration_size"] == 100
            and b["model_family"] == "random_forest" and b["difficulty_kind"] == "forest_variance"
            and (datasets is None or b["dataset"] in datasets)]


def purposes_for(task: str) -> tuple[str, ...]:
    if task == "plain_regression":
        return ("all", "uncertainty_reducing", "prediction_decrease", "uncertainty_and_decrease")
    if task in ("binary", "thresholded_regression"):
        return ("all", "uncertainty_reducing", "counter_oriented", "potential", "uncertainty_and_counter")
    return ("all", "uncertainty_reducing", "prediction_decrease", "uncertainty_and_decrease")


def eligible_indexes(block: dict, case: dict, purpose: str) -> set[int]:
    """Type-based eligibility only; no domain feasibility is inferred."""
    valid = _valid_candidates(case)
    if purpose == "all":
        return {int(c["candidate_index"]) for c in valid}
    base_p = case.get("base_prediction")
    base_u = case.get("base_uncertainty")
    chosen = set()
    for c in valid:
        i = int(c["candidate_index"])
        less_u = base_u is not None and math.isfinite(float(base_u)) and float(c["uncertainty"]) < float(base_u)
        less_p = base_p is not None and math.isfinite(float(base_p)) and float(c["prediction"]) < float(base_p)
        low, high = c.get("low"), c.get("high")
        potential = low is not None and high is not None and math.isfinite(float(low)) and math.isfinite(float(high)) and float(low) <= 0.5 <= float(high)
        counter = (base_p is not None and math.isfinite(float(base_p))
                   and (float(c["prediction"]) - 0.5) * (float(base_p) - 0.5) < 0)
        if purpose == "uncertainty_reducing" and less_u:
            chosen.add(i)
        elif purpose == "counter_oriented" and counter:
            chosen.add(i)
        elif purpose == "prediction_decrease" and less_p:
            chosen.add(i)
        elif purpose == "potential" and potential:
            chosen.add(i)
        elif purpose == "uncertainty_and_counter" and less_u and counter:
            chosen.add(i)
        elif purpose == "uncertainty_and_decrease" and less_u and less_p:
            chosen.add(i)
    return chosen


def ideal_point_scores(case: dict, indexes: Iterable[int]) -> dict[int, float]:
    """Negative squared Euclidean distance to (P=1,U=0) in ranking coordinates."""
    coords = rank_coordinates(case, indexes)
    return {i: -((1.0 - p) ** 2 + u ** 2) for i, (p, u) in coords.items()}


def export_eligibility_and_ideal(blocks: list[dict], out_dir: Path,
                                 datasets: set[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Small purpose and Stępka-inspired selection-behaviour diagnostics."""
    chosen_blocks = reference_blocks(blocks, datasets)
    eligibility_rows = []
    ideal_rows = []
    for block in chosen_blocks:
        for purpose in purposes_for(block["task"]):
            before = after = empty = multiple = valid_comparison = different = set_disjoint = 0
            tie_score = tie_ideal = 0
            for case in block["cases"]:
                before += len(case.get("candidates", []))
                eligible = eligible_indexes(block, case, purpose)
                after += len(eligible)
                empty += not bool(eligible)
                multiple += len(eligible) > 1
                if not eligible:
                    continue
                score = scores_for(case, 0.5, eligible)
                ideal = ideal_point_scores(case, eligible)
                a, b = argmax_set(score), argmax_set(ideal)
                if not a or not b:
                    continue
                valid_comparison += 1
                different += select_one(score) != select_one(ideal)
                set_disjoint += not bool(a & b)
                tie_score += len(a) > 1
                tie_ideal += len(b) > 1
            n_cases = len(block["cases"])
            identity = {field: block[field] for field in ("task", "dataset", "seed", "calibration_size", "threshold", "mode")}
            eligibility_rows.append({**identity, "purpose": purpose, "n_cases": n_cases,
                                     "n_before": before, "n_after": after, "n_empty": empty,
                                     "empty_case_pct": 100 * empty / n_cases if n_cases else None,
                                     "n_multiple": multiple,
                                     "multiple_case_pct": 100 * multiple / n_cases if n_cases else None})
            ideal_rows.append({**identity, "purpose": purpose, "n_valid": valid_comparison,
                               "n_different_selected": different, "n_disjoint_optimal_sets": set_disjoint,
                               "n_tie_score": tie_score, "n_tie_ideal": tie_ideal,
                               "different_selected_pct": 100 * different / valid_comparison if valid_comparison else None})
    if not eligibility_rows:
        raise ValueError("No reference blocks for eligibility and ideal-point analyses")
    _write_csv(out_dir / "eligibility.csv", eligibility_rows, list(eligibility_rows[0]))
    _write_csv(out_dir / "ideal_point_selection.csv", ideal_rows, list(ideal_rows[0]))
    (out_dir / "ideal_point_method.md").write_text(
        "# Stępka-inspired ideal-point selector\n\n"
        "This is a two-dimensional ranking comparison on the **same generated candidates** "
        "and the **same type-based eligibility set** as the article score. Coordinates are "
        "the article's oriented prediction and interval-width coordinates; plain regression "
        "uses within-eligible-set min-max scaling. The selector minimizes Euclidean distance "
        "to (P=1, U=0). Both selectors break exact score ties by the smallest stored candidate "
        "index. Set-disjoint counts are also reported. This reproduces only the ideal-point "
        "selection idea, not Stępka et al.'s ensemble of counterfactual generators, "
        "feasibility criteria, or a quality evaluation. Different choices describe selection "
        "behaviour; neither selector is judged by its own objective as an independent quality "
        "measure.\n", encoding="utf-8")
    return eligibility_rows, ideal_rows


def export_normalization_sensitivity(blocks: list[dict], out_dir: Path,
                                     datasets: set[str] | None = None) -> list[dict]:
    """Remove each unselected candidate, then recompute plain-regression scaling."""
    rows = []
    for block in reference_blocks(blocks, datasets):
        if block["task"] != "plain_regression":
            continue
        valid_cases = removals = changed = 0
        for case in block["cases"]:
            eligible = eligible_indexes(block, case, "all")
            if len(eligible) < 2:
                continue
            initial = select_policy(case, 0.5, eligible)
            if initial is None:
                continue
            valid_cases += 1
            for removed in eligible - {initial}:
                removals += 1
                changed += select_policy(case, 0.5, eligible - {removed}) != initial
        rows.append({"dataset": block["dataset"], "mode": block["mode"],
                     "n_valid_cases": valid_cases, "n_removals": removals,
                     "n_changed": changed,
                     "changed_removal_pct": 100 * changed / removals if removals else None})
    if rows:
        _write_csv(out_dir / "normalization_sensitivity.csv", rows, list(rows[0]))
    return rows


def export_robustness(blocks: list[dict], out_dir: Path) -> list[dict]:
    """Descriptive variation; aggregate seeds and thresholds inside datasets."""
    rows = []
    for block in blocks:
        counts = block_counts(block)
        rows.append({**{field: block[field] for field in
                        ("task", "dataset", "seed", "calibration_size", "threshold", "mode", "model_family", "difficulty_kind")},
                     "n_valid": counts["valid"], "n_disagreement": counts["disagreement"],
                     "n_tie_either": counts["tie_either"],
                     "disagreement_pct": 100 * counts["disagreement"] / counts["valid"] if counts["valid"] else None})
    if not rows:
        raise ValueError("No blocks for robustness analysis")
    _write_csv(out_dir / "robustness_blocks.csv", rows, list(rows[0]))
    # First average thresholds within a seed and dataset. Then summarize seeds
    # within a dataset; the dataset is the only overall inference unit.
    by_seed = defaultdict(list)
    for row in rows:
        if row["disagreement_pct"] is not None:
            key = (row["task"], row["mode"], row["model_family"], row["difficulty_kind"],
                   row["calibration_size"], row["dataset"], row["seed"])
            by_seed[key].append(row["disagreement_pct"])
    by_dataset = defaultdict(list)
    for key, rates in by_seed.items():
        by_dataset[key[:-1]].append((key[-1], float(np.mean(rates))))
    dataset_rows = []
    for key, seed_rates in sorted(by_dataset.items()):
        task, mode, model, difficulty, cal, dataset = key
        values = [value for _, value in seed_rates]
        dataset_rows.append({"task": task, "mode": mode, "model_family": model,
                             "difficulty_kind": difficulty, "calibration_size": cal,
                             "dataset": dataset, "n_seeds": len(seed_rates),
                             "mean_disagreement_pct": float(np.mean(values)),
                             "min_disagreement_pct": min(values),
                             "max_disagreement_pct": max(values),
                             "range_across_seeds_pct_points": max(values) - min(values),
                             "crosses_50pct_across_seeds": int(min(values) < 50 <= max(values))})
    _write_csv(out_dir / "robustness_datasets.csv", dataset_rows, list(dataset_rows[0]))
    grouped = defaultdict(list)
    for key, seed_rates in by_dataset.items():
        grouped[key[:-1]].append((key[-1], seed_rates))
    summary = []
    for key, dataset_rates in sorted(grouped.items()):
        task, mode, model, difficulty, cal = key
        means = [float(np.mean([rate for _, rate in seeds])) for _, seeds in dataset_rates]
        seed_set = {seed for _, seeds in dataset_rates for seed, _ in seeds}
        reversals = sum(min(rate for _, rate in seeds) < 50 <= max(rate for _, rate in seeds)
                        for _, seeds in dataset_rates if len(seeds) > 1)
        summary.append({"task": task, "mode": mode, "model_family": model,
                        "difficulty_kind": difficulty, "calibration_size": cal,
                        "n_datasets": len(dataset_rates), "n_seeds": len(seed_set),
                        "mean_dataset_disagreement_pct": float(np.mean(means)),
                        "min_dataset_disagreement_pct": min(means),
                        "max_dataset_disagreement_pct": max(means),
                        "mean_seed_range_pct_points": float(np.mean([
                            max(rate for _, rate in seeds) - min(rate for _, rate in seeds)
                            for _, seeds in dataset_rates])),
                        "n_datasets_crossing_50pct_across_seeds": reversals})
    _write_csv(out_dir / "robustness_summary.csv", summary, list(summary[0]))
    return summary


def export_supplementary_pairs(blocks: list[dict], out_dir: Path) -> list[dict]:
    pairs = (("w0_vs_w1", 0.0, 1.0), ("w05_vs_w0", 0.5, 0.0),
             ("wm05_vs_w05", -0.5, 0.5))
    rows = []
    for block in reference_blocks(blocks):
        for label, left, right in pairs:
            counts = block_counts(block, left, right)
            rows.append({"task": block["task"], "dataset": block["dataset"],
                         "mode": block["mode"], "threshold": block["threshold"],
                         "policy_pair": label, "n_valid": counts["valid"],
                         "n_disagreement": counts["disagreement"],
                         "disagreement_pct": 100 * counts["disagreement"] / counts["valid"] if counts["valid"] else None})
    if rows:
        _write_csv(out_dir / "supplementary_policy_pairs.csv", rows, list(rows[0]))
    return rows


def export_all(paths: Iterable[Path], out_dir: Path,
               representative: set[str] | None = None) -> dict[str, list[dict]]:
    """Single documented export path for all reviewer evidence files."""
    blocks = load_blocks(paths)
    out_dir.mkdir(parents=True, exist_ok=True)
    representative = representative or {"diabetes", "wineR", "abalone"}
    table = export_table7(blocks, out_dir)
    eligibility, ideal = export_eligibility_and_ideal(blocks, out_dir, representative)
    normalization = export_normalization_sensitivity(blocks, out_dir, representative)
    robustness = export_robustness(blocks, out_dir)
    supplement = export_supplementary_pairs(blocks, out_dir)
    return {"table7": table, "eligibility": eligibility, "ideal": ideal,
            "normalization": normalization, "robustness": robustness,
            "supplementary": supplement}
