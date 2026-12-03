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
                                   "cases": cases, "counts_mean": block.get("counts_mean"),
                                   "source": source})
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


def case_pair(case: dict, left: float, right: float,
              indexes: Iterable[int] | None = None) -> dict[str, Any]:
    """Tie-aware pair comparison plus coordinate trade-off of the choices.

    Deltas use the ranking coordinates of the deterministic (smallest index)
    representatives and are only reported for disagreeing cases.
    """
    coords = rank_coordinates(case, indexes)
    a = argmax_set(_scores_from_coords(coords, left))
    b = argmax_set(_scores_from_coords(coords, right))
    if not a or not b:
        return {"valid": 0, "disagreement": 0, "tie_left": 0, "tie_right": 0, "tie_either": 0,
                "delta_c": None, "delta_u": None}
    disagree = not bool(a & b)
    out = {"valid": 1, "disagreement": int(disagree), "tie_left": int(len(a) > 1),
           "tie_right": int(len(b) > 1), "tie_either": int(len(a) > 1 or len(b) > 1),
           "delta_c": None, "delta_u": None}
    if disagree:
        i, j = min(a), min(b)
        out["delta_c"] = abs(coords[i][0] - coords[j][0])
        out["delta_u"] = abs(coords[i][1] - coords[j][1])
    return out


def _dataset_rates(blocks: list[dict], left: float = 0.5, right: float = 1.0) -> list[dict]:
    """Average threshold-specific case rates within each dataset."""
    grouped = defaultdict(list)
    for block in blocks:
        rows = [case_pair(case, left, right) for case in block["cases"]]
        counts = {field: sum(r[field] for r in rows)
                  for field in ("valid", "disagreement", "tie_left", "tie_right", "tie_either")}
        deltas = [(r["delta_c"], r["delta_u"]) for r in rows if r["delta_c"] is not None]
        if counts["valid"]:
            grouped[(block["task"], block["mode"], block["dataset"])].append((block, counts, deltas))
    rows = []
    for (task, mode, dataset), observations in sorted(grouped.items()):
        rates = [c["disagreement"] / c["valid"] for _, c, _ in observations]
        deltas = [d for _, _, ds in observations for d in ds]
        rows.append({"task": task, "mode": mode, "dataset": dataset,
                     "disagreement_rate": float(np.mean(rates)),
                     "thresholds": [{"name": b["threshold"], "value": b["threshold_value"], **c}
                                    for b, c, _ in observations],
                     "valid": sum(c["valid"] for _, c, _ in observations),
                     "disagreement": sum(c["disagreement"] for _, c, _ in observations),
                     "tie_left": sum(c["tie_left"] for _, c, _ in observations),
                     "tie_right": sum(c["tie_right"] for _, c, _ in observations),
                     "tie_either": sum(c["tie_either"] for _, c, _ in observations),
                     "median_abs_delta_c": float(np.median([d[0] for d in deltas])) if deltas else None,
                     "median_abs_delta_u": float(np.median([d[1] for d in deltas])) if deltas else None})
    return rows


def _bootstrap_dataset_mean(rates: list[float], seed: int = 1729, draws: int = 2000) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    sample = rng.choice(np.asarray(rates, dtype=float), size=(draws, len(rates)), replace=True)
    means = sample.mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _cluster_bootstrap(observations: list[tuple[str, float]], seed: int = 1729,
                       draws: int = 2000) -> tuple[float, float]:
    """Resample datasets; a dataset carries all of its task observations."""
    clusters = defaultdict(list)
    for dataset, value in observations:
        clusters[dataset].append(value)
    names = sorted(clusters)
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(draws):
        picked = rng.integers(0, len(names), size=len(names))
        values = [v for k in picked for v in clusters[names[k]]]
        means.append(float(np.mean(values)))
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: row.get(field) for field in fields} for row in rows)


def _mean_or_none(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return float(np.mean(values)) if values else None


def _pair_summary(datasets: list[dict]) -> list[dict]:
    """Equal-dataset task/mode rows plus an overall row per mode."""
    rows = []
    for mode in MODES:
        for task in TASKS:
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
                         "dataset_min_pct": 100 * min(rates),
                         "dataset_median_pct": 100 * float(np.median(rates)),
                         "dataset_max_pct": 100 * max(rates),
                         "dataset_sd_pct": 100 * float(np.std(rates, ddof=1)) if len(rates) > 1 else None,
                         "tie_either_pct": 100 * n_tie / n_valid,
                         "mean_median_abs_delta_c": _mean_or_none([d["median_abs_delta_c"] for d in group]),
                         "mean_median_abs_delta_u": _mean_or_none([d["median_abs_delta_u"] for d in group])})
        group = [d for d in datasets if d["mode"] == mode]
        if group:
            obs = [(d["dataset"], d["disagreement_rate"]) for d in group]
            low, high = _cluster_bootstrap(obs)
            rates = [v for _, v in obs]
            n_valid = sum(d["valid"] for d in group)
            n_tie = sum(d["tie_either"] for d in group)
            rows.append({"task": "all_task_settings", "mode": mode,
                         "n_datasets": len({d["dataset"] for d in group}),
                         "n_valid": n_valid, "n_disagreement": sum(d["disagreement"] for d in group),
                         "n_tie_w05": sum(d["tie_left"] for d in group),
                         "n_tie_w1": sum(d["tie_right"] for d in group), "n_tie_either": n_tie,
                         "disagreement_pct": 100 * float(np.mean(rates)),
                         "ci_low_pct": 100 * low, "ci_high_pct": 100 * high,
                         "dataset_min_pct": 100 * min(rates),
                         "dataset_median_pct": 100 * float(np.median(rates)),
                         "dataset_max_pct": 100 * max(rates),
                         "dataset_sd_pct": 100 * float(np.std(rates, ddof=1)) if len(rates) > 1 else None,
                         "tie_either_pct": 100 * n_tie / n_valid,
                         "mean_median_abs_delta_c": _mean_or_none([d["median_abs_delta_c"] for d in group]),
                         "mean_median_abs_delta_u": _mean_or_none([d["median_abs_delta_u"] for d in group])})
    return rows


TASK_LABELS = {"binary": "Binary", "multiclass": "Multiclass", "plain_regression": "Plain regression",
               "thresholded_regression": "Thresholded regression", "all_task_settings": "All task settings"}
MODE_LABELS = {"explore": "single", "conjugate": "conjunctive"}


def _fmt(value: float | None, digits: int = 1) -> str:
    return "--" if value is None else f"{value:.{digits}f}"


def export_table7(blocks: list[dict], out_dir: Path, *, seed: int = 42, calibration_size: int = 100) -> list[dict]:
    """Reference RF table: case rates, then dataset rates, then dataset bootstrap."""
    selected = [b for b in blocks if b["seed"] == seed and b["calibration_size"] == calibration_size
                and b["model_family"] == "random_forest" and b["difficulty_kind"] == "forest_variance"]
    if not selected:
        raise ValueError("No reference Random Forest case records for Table 7")
    datasets = _dataset_rates(selected)
    rows = [r for r in _pair_summary(datasets) if r["task"] != "all_task_settings" or len(datasets) > 1]
    if not rows:
        raise ValueError("No valid case records for Table 7")
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "table7.csv", rows)
    _write_csv(out_dir / "table7_datasets.csv",
               [{k: v for k, v in d.items() if k != "thresholds"} | {"disagreement_pct": 100 * d["disagreement_rate"]}
                for d in datasets])
    details = {"title": "Table 7. Task-specific policy sensitivity of explanation selection",
               "comparison": "w=0.5 versus w=1", "score_atol": SCORE_ATOL, "score_rtol": SCORE_RTOL,
               "aggregation": "case rate within threshold; equal mean of thresholds within dataset; "
                              "equal mean and bootstrap of datasets. The all_task_settings row averages "
                              "dataset-task observations and resamples datasets as clusters, because "
                              "plain and thresholded regression share datasets.",
               "deltas": "absolute differences in ranking coordinates between the smallest-index "
                         "representatives of the two optimal sets, disagreeing cases only; dataset "
                         "median, then equal-dataset mean",
               "bootstrap_draws": 2000, "bootstrap_seed": 1729,
               "reference": {"seed": seed, "calibration_size": calibration_size,
                             "model_family": "random_forest", "difficulty_kind": "forest_variance"},
               "datasets": datasets}
    (out_dir / "table7_details.json").write_text(json.dumps(details, indent=2, allow_nan=False), encoding="utf-8")
    latex = [r"\begin{table}[ht]", r"\centering", r"\small",
             r"\caption{Task-specific policy sensitivity of explanation selection: equal-weight "
             r"($w=0.5$) versus confidence-only ($w=1$) selection on the same candidate sets. "
             r"Disagreement means that the two sets of optimal candidates are disjoint (score "
             r"tolerance $\max(10^{-12}, 10^{-9}|S_{\max}|)$). Rates are computed per case, averaged over "
             r"thresholds within a dataset and then equally over datasets; the 95\% interval is a "
             r"dataset-level percentile bootstrap (2{,}000 draws). Range gives the minimum and maximum "
             r"dataset rate. $|\Delta C|$ and $|\Delta U|$ are equal-dataset means of dataset medians "
             r"over disagreeing cases, in ranking coordinates. Random forest, seed 42, calibration size 100.}",
             r"\label{tab:policy-disagreement}",
             r"\begin{tabular}{llrrrrrrrr}", r"\hline",
             r"Task & Mode & $n_D$ & Cases & Disagree (\%) & 95\% CI & Range & Ties (\%) & $|\Delta C|$ & $|\Delta U|$ \\",
             r"\hline"]
    for row in rows:
        latex.append(
            f"{TASK_LABELS[row['task']]} & {MODE_LABELS[row['mode']]} & {row['n_datasets']} & {row['n_valid']} & "
            f"{row['disagreement_pct']:.1f} & [{row['ci_low_pct']:.1f}, {row['ci_high_pct']:.1f}] & "
            f"{row['dataset_min_pct']:.0f}--{row['dataset_max_pct']:.0f} & {row['tie_either_pct']:.1f} & "
            f"{_fmt(row['mean_median_abs_delta_c'], 2)} & {_fmt(row['mean_median_abs_delta_u'], 2)} " + r"\\")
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




# ---------------------------------------------------------------------------
# Stępka-style ideal-point selection


def _oriented_front(coords: dict[int, tuple[float, float]]) -> set[int]:
    """Non-dominated set for increasing C and decreasing U (Stępka step 3)."""
    kept = set()
    for i, (p, u) in coords.items():
        dominated = any(j != i and q >= p and v <= u and (q > p or v < u)
                        for j, (q, v) in coords.items())
        if not dominated:
            kept.add(i)
    return kept


def stepka_scores(case: dict, indexes: Iterable[int], metric: str = "l1") -> dict[int, float]:
    """Ideal-point selection adapted from Stępka et al. (2024).

    Within the eligible set: keep the non-dominated front (increase C,
    decrease U); min-max normalise each criterion over that front; the ideal
    point is the best value of each criterion on the front, i.e. (1, 0) after
    normalisation; score is the negative L1, L2 or L-infinity distance.
    """
    coords = rank_coordinates(case, indexes)
    if not coords:
        return {}
    front = _oriented_front(coords)
    ids = sorted(front)
    c = _min_max_scale(np.asarray([coords[i][0] for i in ids]))
    u = _min_max_scale(np.asarray([coords[i][1] for i in ids]))
    gap_c, gap_u = 1.0 - c, u
    if metric == "l1":
        dist = gap_c + gap_u
    elif metric == "l2":
        dist = np.sqrt(gap_c ** 2 + gap_u ** 2)
    elif metric == "linf":
        dist = np.maximum(gap_c, gap_u)
    else:
        raise ValueError(metric)
    return {i: -float(dist[k]) for k, i in enumerate(ids)}


SELECTORS = ("fixed_ideal_l2", "stepka_l1", "stepka_l2", "stepka_linf")


def selector_scores(name: str, case: dict, indexes: Iterable[int]) -> dict[int, float]:
    if name == "fixed_ideal_l2":
        return ideal_point_scores(case, indexes)
    return stepka_scores(case, indexes, name.split("_")[1])


def _compare_to_article(case: dict, eligible: set[int], selector: str) -> dict[str, Any] | None:
    a = argmax_set(scores_for(case, 0.5, eligible))
    b = argmax_set(selector_scores(selector, case, eligible))
    if not a or not b:
        return None
    coords = rank_coordinates(case, eligible)
    i, j = min(a), min(b)
    return {"different": int(i != j), "disjoint": int(not (a & b)), "tie_article": int(len(a) > 1),
            "tie_selector": int(len(b) > 1),
            "delta_c": coords[j][0] - coords[i][0], "delta_u": coords[j][1] - coords[i][1]}


def export_eligibility_and_ideal(blocks: list[dict], out_dir: Path,
                                 datasets: set[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Type-based eligibility and same-candidate ideal-point comparison."""
    chosen_blocks = reference_blocks(blocks, datasets)
    eligibility_rows, ideal_rows = [], []
    for block in chosen_blocks:
        identity = {field: block[field] for field in ("task", "dataset", "seed", "calibration_size", "threshold", "mode")}
        for purpose in purposes_for(block["task"]):
            before = after = empty = multiple = 0
            comparisons = {name: [] for name in SELECTORS}
            front_sizes = []
            for case in block["cases"]:
                before += len(_valid_candidates(case))
                eligible = eligible_indexes(block, case, purpose)
                after += len(eligible)
                empty += not bool(eligible)
                multiple += len(eligible) > 1
                if not eligible:
                    continue
                front_sizes.append(len(_oriented_front(rank_coordinates(case, eligible))))
                for name in SELECTORS:
                    result = _compare_to_article(case, eligible, name)
                    if result is not None:
                        comparisons[name].append(result)
            n_cases = len(block["cases"])
            eligibility_rows.append({**identity, "purpose": purpose, "n_cases": n_cases,
                                     "n_before": before, "n_after": after,
                                     "survival_pct": 100 * after / before if before else None,
                                     "n_empty": empty, "empty_case_pct": 100 * empty / n_cases if n_cases else None,
                                     "n_multiple": multiple,
                                     "multiple_case_pct": 100 * multiple / n_cases if n_cases else None,
                                     "mean_front_size": _mean_or_none(front_sizes)})
            for name, rows in comparisons.items():
                n = len(rows)
                changed = [r for r in rows if r["disjoint"]]
                ideal_rows.append({**identity, "purpose": purpose, "selector": name, "n_valid": n,
                                   "n_different_selected": sum(r["different"] for r in rows),
                                   "n_disjoint_optimal_sets": len(changed),
                                   "n_tie_article": sum(r["tie_article"] for r in rows),
                                   "n_tie_selector": sum(r["tie_selector"] for r in rows),
                                   "disjoint_pct": 100 * len(changed) / n if n else None,
                                   "mean_delta_c_when_disjoint": _mean_or_none([r["delta_c"] for r in changed]),
                                   "mean_delta_u_when_disjoint": _mean_or_none([r["delta_u"] for r in changed])})
    if not eligibility_rows:
        raise ValueError("No reference blocks for eligibility and ideal-point analyses")
    _write_csv(out_dir / "eligibility.csv", eligibility_rows)
    _write_csv(out_dir / "ideal_point_selection.csv", ideal_rows)
    _write_csv(out_dir / "eligibility_summary.csv",
               _summarize(eligibility_rows, ("task", "mode", "purpose"),
                          ("survival_pct", "empty_case_pct", "multiple_case_pct", "mean_front_size")))
    _write_csv(out_dir / "ideal_point_summary.csv",
               _summarize([r for r in ideal_rows], ("task", "mode", "purpose", "selector"),
                          ("disjoint_pct", "mean_delta_c_when_disjoint", "mean_delta_u_when_disjoint")))
    (out_dir / "ideal_point_method.md").write_text(IDEAL_POINT_NOTE, encoding="utf-8")
    return eligibility_rows, ideal_rows


IDEAL_POINT_NOTE = """# Ideal-point comparison (Stępka et al., 2024, adapted)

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
"""


def _summarize(rows: list[dict], keys: tuple[str, ...], fields: tuple[str, ...]) -> list[dict]:
    """Average blocks to datasets (over thresholds), then datasets equally."""
    per_dataset = defaultdict(lambda: defaultdict(list))
    for row in rows:
        k = tuple(row[key] for key in keys) + (row["dataset"],)
        for field in fields:
            if row.get(field) is not None:
                per_dataset[k][field].append(row[field])
    grouped = defaultdict(lambda: defaultdict(list))
    for k, values in per_dataset.items():
        for field in fields:
            if values[field]:
                grouped[k[:-1]][field].append(float(np.mean(values[field])))
        grouped[k[:-1]]["_datasets"].append(k[-1])
    out = []
    for k, values in sorted(grouped.items(), key=lambda kv: tuple(map(str, kv[0]))):
        row = dict(zip(keys, k))
        row["n_datasets"] = len(values["_datasets"])
        for field in fields:
            vals = values[field]
            row[f"mean_{field}"] = float(np.mean(vals)) if vals else None
            row[f"min_{field}"] = min(vals) if vals else None
            row[f"max_{field}"] = max(vals) if vals else None
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# Domain-specific (immutable-feature) restriction


def export_immutable_restriction(blocks: list[dict], out_dir: Path) -> list[dict]:
    """Feasibility restriction from documented feature semantics (not recourse)."""
    from feature_semantics import IMMUTABLE, is_actionable

    rows = []
    for block in reference_blocks(blocks, set(IMMUTABLE)):
        identity = {field: block[field] for field in ("task", "dataset", "threshold", "mode")}
        for purpose in purposes_for(block["task"]):
            n_type = n_both = empty_type = empty_both = 0
            compared = changed = selected_immutable = 0
            for case in block["cases"]:
                rules = {int(c["candidate_index"]): c["rule"] for c in case["candidates"]}
                typed = eligible_indexes(block, case, purpose)
                both = {i for i in typed if is_actionable(rules[i], block["dataset"])}
                n_type += len(typed)
                n_both += len(both)
                empty_type += not typed
                empty_both += not both
                if typed and both:
                    a = argmax_set(scores_for(case, 0.5, typed))
                    b = argmax_set(scores_for(case, 0.5, both))
                    if a and b:
                        compared += 1
                        changed += not (a & b)
                        selected_immutable += not is_actionable(rules[min(a)], block["dataset"])
            n_cases = len(block["cases"])
            rows.append({**identity, "purpose": purpose, "n_cases": n_cases,
                         "n_type_eligible": n_type, "n_type_and_mutable": n_both,
                         "candidate_survival_pct": 100 * n_both / n_type if n_type else None,
                         "empty_type_pct": 100 * empty_type / n_cases,
                         "empty_type_and_mutable_pct": 100 * empty_both / n_cases,
                         "n_compared": compared,
                         "unrestricted_choice_immutable_pct": 100 * selected_immutable / compared if compared else None,
                         "w05_choice_changed_pct": 100 * changed / compared if compared else None})
    if rows:
        _write_csv(out_dir / "immutable_restriction.csv", rows)
    return rows


# ---------------------------------------------------------------------------
# Plain-regression normalisation sensitivity


def export_normalization_sensitivity(blocks: list[dict], out_dir: Path,
                                     datasets: set[str] | None = None) -> list[dict]:
    """Remove each unselected candidate, then recompute plain-regression scaling."""
    rows = []
    for block in reference_blocks(blocks, datasets):
        if block["task"] != "plain_regression":
            continue
        valid_cases = removals = changed = cases_any = 0
        for case in block["cases"]:
            eligible = eligible_indexes(block, case, "all")
            if len(eligible) < 2:
                continue
            initial = select_policy(case, 0.5, eligible)
            if initial is None:
                continue
            valid_cases += 1
            case_changed = 0
            for removed in eligible - {initial}:
                removals += 1
                case_changed += select_policy(case, 0.5, eligible - {removed}) != initial
            changed += case_changed
            cases_any += case_changed > 0
        rows.append({"dataset": block["dataset"], "mode": block["mode"],
                     "n_valid_cases": valid_cases, "n_removals": removals,
                     "n_changed": changed,
                     "changed_removal_pct": 100 * changed / removals if removals else None,
                     "cases_with_any_change_pct": 100 * cases_any / valid_cases if valid_cases else None})
    if rows:
        _write_csv(out_dir / "normalization_sensitivity.csv", rows)
        summary = []
        for mode in MODES:
            group = [r for r in rows if r["mode"] == mode and r["changed_removal_pct"] is not None]
            if group:
                summary.append({"mode": mode, "n_datasets": len(group),
                                "mean_changed_removal_pct": float(np.mean([r["changed_removal_pct"] for r in group])),
                                "mean_cases_with_any_change_pct": float(np.mean([r["cases_with_any_change_pct"] for r in group])),
                                "min_cases_with_any_change_pct": min(r["cases_with_any_change_pct"] for r in group),
                                "max_cases_with_any_change_pct": max(r["cases_with_any_change_pct"] for r in group)})
        _write_csv(out_dir / "normalization_sensitivity_summary.csv", summary)
    return rows


# ---------------------------------------------------------------------------
# Policy-weight grid


GRID_WEIGHTS = tuple(round(-1.0 + 0.1 * k, 1) for k in range(21))


def export_policy_grid(blocks: list[dict], out_dir: Path, reference_weight: float = 0.5) -> list[dict]:
    """Tie-aware selection changes and coordinate trade-offs over w in [-1, 1].

    Changes describe sensitivity of the choice to the stated policy; they are
    not a quality judgement.
    """
    per_block = []
    for block in reference_blocks(blocks):
        stats = {w: defaultdict(list) for w in GRID_WEIGHTS}
        distinct = []
        for case in block["cases"]:
            coords = rank_coordinates(case)
            if not coords:
                continue
            optimal = {w: argmax_set(_scores_from_coords(coords, w)) for w in GRID_WEIGHTS}
            if not all(optimal.values()):
                continue
            distinct.append(len({frozenset(s) for s in optimal.values()}))
            ref = optimal[reference_weight]
            for k, w in enumerate(GRID_WEIGHTS):
                chosen = min(optimal[w])
                stats[w]["change_vs_ref"].append(int(not (optimal[w] & ref)))
                if k:
                    stats[w]["change_vs_prev"].append(int(not (optimal[w] & optimal[GRID_WEIGHTS[k - 1]])))
                stats[w]["tie"].append(int(len(optimal[w]) > 1))
                stats[w]["c"].append(coords[chosen][0])
                stats[w]["u"].append(coords[chosen][1])
        if not distinct:
            continue
        for w in GRID_WEIGHTS:
            per_block.append({"task": block["task"], "mode": block["mode"], "dataset": block["dataset"],
                              "threshold": block["threshold"], "weight": w, "n_cases": len(distinct),
                              "change_vs_w05_pct": 100 * float(np.mean(stats[w]["change_vs_ref"])),
                              "change_vs_previous_pct": 100 * float(np.mean(stats[w]["change_vs_prev"])) if stats[w]["change_vs_prev"] else None,
                              "tie_pct": 100 * float(np.mean(stats[w]["tie"])),
                              "mean_selected_c": float(np.mean(stats[w]["c"])),
                              "mean_selected_u": float(np.mean(stats[w]["u"])),
                              "mean_distinct_choices_over_grid": float(np.mean(distinct)),
                              "single_choice_over_grid_pct": 100 * float(np.mean([d == 1 for d in distinct]))})
    if not per_block:
        return []
    _write_csv(out_dir / "policy_grid_blocks.csv", per_block)
    fields = ("change_vs_w05_pct", "change_vs_previous_pct", "tie_pct", "mean_selected_c",
              "mean_selected_u", "mean_distinct_choices_over_grid", "single_choice_over_grid_pct")
    summary = _summarize(per_block, ("task", "mode", "weight"), fields)
    for row in summary:
        for field in fields:
            row.pop(f"min_{field}", None)
            row.pop(f"max_{field}", None)
    _write_csv(out_dir / "policy_grid.csv", summary)
    return summary


# ---------------------------------------------------------------------------
# All original policy pairs (old Table 7 rows), tie-aware


PAIRS = (("w05_vs_w1", 0.5, 1.0), ("wm05_vs_w05", -0.5, 0.5),
         ("w05_vs_w0", 0.5, 0.0), ("w0_vs_w1", 0.0, 1.0))


def export_supplementary_pairs(blocks: list[dict], out_dir: Path) -> list[dict]:
    rows = []
    reference = reference_blocks(blocks)
    for label, left, right in PAIRS:
        datasets = _dataset_rates(reference, left, right)
        for row in _pair_summary(datasets):
            rows.append({"policy_pair": label, "w_left": left, "w_right": right, **row})
    if rows:
        _write_csv(out_dir / "supplementary_policy_pairs.csv", rows)
    return rows


# ---------------------------------------------------------------------------
# R1.5 robustness: seeds, calibration sizes, model family


def robustness_row(block: dict) -> dict:
    counts = block_counts(block)
    return {**{field: block[field] for field in
               ("task", "dataset", "seed", "calibration_size", "threshold", "mode", "model_family", "difficulty_kind")},
            "n_valid": counts["valid"], "n_disagreement": counts["disagreement"],
            "n_tie_either": counts["tie_either"],
            "disagreement_pct": 100 * counts["disagreement"] / counts["valid"] if counts["valid"] else None,
            "mean_candidates": (block.get("counts_mean") or {}).get("total"),
            "mean_non_increasing": (block.get("counts_mean") or {}).get("ensured")}


def export_robustness(rows: list[dict], out_dir: Path) -> list[dict]:
    """Descriptive variation; aggregate thresholds and seeds inside datasets.

    The dataset is the only inference unit. Accepts precomputed block rows so
    that large schedules can be streamed one result file at a time.
    """
    if rows and "cases" in rows[0]:  # backwards compatible: list of blocks
        rows = [robustness_row(b) for b in rows]
    if not rows:
        raise ValueError("No blocks for robustness analysis")
    _write_csv(out_dir / "robustness_blocks.csv", rows)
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
        values = [value for _, value in sorted(seed_rates)]
        dataset_rows.append({"task": task, "mode": mode, "model_family": model,
                             "difficulty_kind": difficulty, "calibration_size": cal,
                             "dataset": dataset, "n_seeds": len(seed_rates),
                             "seed_rates_pct": ";".join(f"{s}:{v:.2f}" for s, v in sorted(seed_rates)),
                             "mean_disagreement_pct": float(np.mean(values)),
                             "min_disagreement_pct": min(values),
                             "max_disagreement_pct": max(values),
                             "range_across_seeds_pct_points": max(values) - min(values),
                             "crosses_50pct_across_seeds": int(min(values) < 50 <= max(values))})
    _write_csv(out_dir / "robustness_datasets.csv", dataset_rows)
    grouped = defaultdict(list)
    for key, seed_rates in by_dataset.items():
        grouped[key[:-1]].append((key[-1], seed_rates))
    summary = []
    for key, dataset_rates in sorted(grouped.items(), key=lambda kv: tuple(map(str, kv[0]))):
        task, mode, model, difficulty, cal = key
        means = [float(np.mean([rate for _, rate in seeds])) for _, seeds in dataset_rates]
        seed_set = {seed for _, seeds in dataset_rates for seed, _ in seeds}
        low, high = _bootstrap_dataset_mean(means) if len(means) > 1 else (means[0], means[0])
        reversals = sum(min(rate for _, rate in seeds) < 50 <= max(rate for _, rate in seeds)
                        for _, seeds in dataset_rates if len(seeds) > 1)
        per_seed = defaultdict(list)
        for _, seeds in dataset_rates:
            for seed, rate in seeds:
                per_seed[seed].append(rate)
        seed_means = {seed: float(np.mean(v)) for seed, v in per_seed.items()
                      if len(v) == len(dataset_rates)}
        summary.append({"task": task, "mode": mode, "model_family": model,
                        "difficulty_kind": difficulty, "calibration_size": cal,
                        "n_datasets": len(dataset_rates), "n_seeds": len(seed_set),
                        "mean_dataset_disagreement_pct": float(np.mean(means)),
                        "ci_low_pct": low, "ci_high_pct": high,
                        "min_dataset_disagreement_pct": min(means),
                        "max_dataset_disagreement_pct": max(means),
                        "per_seed_mean_pct": ";".join(f"{s}:{v:.2f}" for s, v in sorted(seed_means.items())),
                        "range_of_seed_means_pct_points": (max(seed_means.values()) - min(seed_means.values()))
                        if len(seed_means) > 1 else None,
                        "mean_seed_range_pct_points": float(np.mean([
                            max(rate for _, rate in seeds) - min(rate for _, rate in seeds)
                            for _, seeds in dataset_rates])),
                        "max_seed_range_pct_points": max(
                            max(rate for _, rate in seeds) - min(rate for _, rate in seeds)
                            for _, seeds in dataset_rates),
                        "n_datasets_crossing_50pct_across_seeds": reversals})
    _write_csv(out_dir / "robustness_summary.csv", summary)
    export_robustness_multiplicity(rows, out_dir)
    export_model_family(dataset_rows, out_dir)
    export_calibration_effect(dataset_rows, out_dir)
    return summary


def export_calibration_effect(dataset_rows: list[dict], out_dir: Path) -> list[dict]:
    """Paired within-dataset change from calibration 100 to 300 and 500 (RF reference)."""
    ref = {(r["task"], r["mode"], r["dataset"], r["calibration_size"]): r["mean_disagreement_pct"]
           for r in dataset_rows if r["model_family"] == "random_forest" and r["difficulty_kind"] == "forest_variance"
           and r["n_seeds"] == 3}
    rows = []
    for task in TASKS:
        for mode in MODES:
            for cal in (300, 500):
                diffs = [ref[(task, mode, d, cal)] - ref[(task, mode, d, 100)]
                         for (t, m, d, c) in ref if t == task and m == mode and c == 100
                         and (task, mode, d, cal) in ref]
                if not diffs:
                    continue
                low, high = _bootstrap_dataset_mean(diffs) if len(diffs) > 1 else (diffs[0], diffs[0])
                rows.append({"task": task, "mode": mode, "comparison": f"cal{cal}_minus_cal100",
                             "n_datasets": len(diffs), "mean_difference_pct_points": float(np.mean(diffs)),
                             "ci_low": low, "ci_high": high,
                             "mean_abs_difference_pct_points": float(np.mean(np.abs(diffs))),
                             "max_abs_difference_pct_points": float(np.max(np.abs(diffs))),
                             "n_increase": int(sum(d > 0 for d in diffs)),
                             "n_decrease": int(sum(d < 0 for d in diffs))})
    if rows:
        _write_csv(out_dir / "robustness_calibration_effect.csv", rows)
    return rows


def export_model_family(dataset_rows: list[dict], out_dir: Path) -> list[dict]:
    """Matched comparison on identical splits: RF versus linear at calibration 100.

    Classification compares the reference RF with logistic regression. Plain
    and thresholded regression compare RF and ridge, both with the kNN
    difficulty estimator (it only affects plain regression intervals).
    """
    rows = []
    index = {(r["task"], r["mode"], r["dataset"], r["model_family"], r["difficulty_kind"], r["calibration_size"]): r
             for r in dataset_rows}
    for (task, mode, dataset, model, difficulty, cal), linear in index.items():
        if model != "linear" or cal != 100:
            continue
        rf_difficulty = "knn" if task in ("plain_regression", "thresholded_regression") else "forest_variance"
        rf = index.get((task, mode, dataset, "random_forest", rf_difficulty, cal))
        if rf is None:
            continue
        rows.append({"task": task, "mode": mode, "dataset": dataset, "difficulty_kind": difficulty,
                     "n_seeds": min(rf["n_seeds"], linear["n_seeds"]),
                     "rf_seed_rates_pct": rf["seed_rates_pct"], "linear_seed_rates_pct": linear["seed_rates_pct"],
                     "rf_mean_pct": rf["mean_disagreement_pct"], "linear_mean_pct": linear["mean_disagreement_pct"],
                     "linear_minus_rf_pct_points": linear["mean_disagreement_pct"] - rf["mean_disagreement_pct"]})
    if rows:
        _write_csv(out_dir / "model_family_comparison.csv", rows)
    return rows


# ---------------------------------------------------------------------------
# Export orchestration


def _is_reference_scope(block: dict) -> bool:
    return block["seed"] == 42 and block["calibration_size"] == 100


def export_all(paths: Iterable[Path], out_dir: Path, representative: set[str] | None = None,
               *, robustness: bool = True) -> dict[str, list[dict]]:
    """Single export path. Result files are streamed: only seed-42,
    calibration-100 blocks are kept in memory; other blocks are reduced to
    robustness rows immediately. Duplicate keys are rejected across all files.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    seen: set = set()
    kept: list[dict] = []
    rob_rows: list[dict] = []
    for path in paths:
        with Path(path).open("rb") as stream:
            result = pickle.load(stream)
        for block in blocks_from_result(result, str(path)):
            if block["key"] in seen:
                raise ValueError(f"Duplicate result key: {block['key']}")
            seen.add(block["key"])
            if robustness:
                rob_rows.append(robustness_row(block))
            if _is_reference_scope(block):
                kept.append(block)
        del result
    representative = representative or {"diabetes", "wineR", "abalone"}
    table6 = export_table6_check(kept, out_dir)
    export_table6_latex(table6, out_dir)
    export_coordinate_ranges(kept, out_dir)
    table = export_table7(kept, out_dir)
    pairs = export_supplementary_pairs(kept, out_dir)
    grid = export_policy_grid(kept, out_dir)
    eligibility, ideal = export_eligibility_and_ideal(kept, out_dir)
    immutable = export_immutable_restriction(kept, out_dir)
    normalization = export_normalization_sensitivity(kept, out_dir)
    rob = export_robustness(rob_rows, out_dir) if robustness else []
    return {"table7": table, "eligibility": eligibility, "ideal": ideal, "grid": grid,
            "immutable": immutable, "normalization": normalization, "robustness": rob,
            "supplementary": pairs, "table6": table6}


# ---------------------------------------------------------------------------
# Compatibility check against manuscript Table 6 (candidate multiplicity)

MANUSCRIPT_TABLE6 = {  # (setting, mode): (total, non-increasing, share %)
    ("binary", "explore"): (18.12, 6.48, 35.8), ("binary", "conjugate"): (69.26, 22.77, 32.9),
    ("multiclass", "explore"): (21.75, 9.97, 45.8), ("multiclass", "conjugate"): (69.53, 31.59, 45.4),
    ("p25", "explore"): (11.82, 5.59, 47.3), ("p25", "conjugate"): (29.90, 13.66, 45.7),
    ("p50", "explore"): (11.57, 5.57, 48.1), ("p50", "conjugate"): (29.48, 13.39, 45.4),
    ("p75", "explore"): (11.99, 5.95, 49.6), ("p75", "conjugate"): (30.78, 14.91, 48.4),
    ("plain", "explore"): (13.30, 4.38, 32.9), ("plain", "conjugate"): (32.38, 9.57, 29.6),
}


def export_table6_check(blocks: list[dict], out_dir: Path) -> list[dict]:
    """Equal-dataset mean candidate counts of the reference RF blocks.

    'Non-increasing' is CE's ensured() count (U_j <= U_0), as in Table 6.
    """
    groups = defaultdict(list)
    for block in blocks:
        if (block["model_family"], block["difficulty_kind"]) != ("random_forest", "forest_variance"):
            continue
        counts = block.get("counts_mean") or {}
        if "total" not in counts:
            continue
        setting = block["threshold"] if block["task"] in ("plain_regression", "thresholded_regression") else block["task"]
        groups[(setting, block["mode"])].append((counts["total"], counts["ensured"]))
    rows = []
    for key, (m_total, m_non, m_share) in MANUSCRIPT_TABLE6.items():
        values = groups.get(key)
        if not values:
            continue
        total = float(np.mean([v[0] for v in values]))
        non = float(np.mean([v[1] for v in values]))
        rows.append({"setting": key[0], "mode": key[1], "n_datasets": len(values),
                     "total": total, "non_increasing": non, "share_pct": 100 * non / total if total else None,
                     "manuscript_total": m_total, "manuscript_non_increasing": m_non,
                     "manuscript_share_pct": m_share,
                     "total_difference": total - m_total, "non_increasing_difference": non - m_non})
    if rows:
        _write_csv(out_dir / "table6_compatibility.csv", rows)
    return rows


def export_robustness_multiplicity(rows: list[dict], out_dir: Path) -> list[dict]:
    """Candidate multiplicity across seeds and calibration sizes.

    Thresholds are averaged within dataset and seed, seeds within dataset,
    then datasets equally (as for disagreement).
    """
    by_seed = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.get("mean_candidates") is None:
            continue
        if row["task"] == "plain_regression":
            setting = "plain"
        elif row["task"] == "thresholded_regression":
            setting = "thresholded"
        else:
            setting = row["task"]
        key = (setting, row["mode"], row["model_family"], row["difficulty_kind"], row["calibration_size"],
               row["dataset"], row["seed"])
        by_seed[key]["total"].append(row["mean_candidates"])
        by_seed[key]["non"].append(row["mean_non_increasing"])
    by_dataset = defaultdict(list)
    for key, values in by_seed.items():
        by_dataset[key[:-1]].append((key[-1], float(np.mean(values["total"])), float(np.mean(values["non"]))))
    grouped = defaultdict(list)
    for key, seeds in by_dataset.items():
        grouped[key[:-1]].append(seeds)
    out = []
    for key, datasets in sorted(grouped.items(), key=lambda kv: tuple(map(str, kv[0]))):
        setting, mode, model, difficulty, cal = key
        totals = [float(np.mean([t for _, t, _ in seeds])) for seeds in datasets]
        nons = [float(np.mean([n for _, _, n in seeds])) for seeds in datasets]
        seed_ranges = [max(t for _, t, _ in seeds) - min(t for _, t, _ in seeds) for seeds in datasets]
        out.append({"setting": setting, "mode": mode, "model_family": model, "difficulty_kind": difficulty,
                    "calibration_size": cal, "n_datasets": len(datasets),
                    "n_seeds": max(len(seeds) for seeds in datasets),
                    "mean_candidates": float(np.mean(totals)), "mean_non_increasing": float(np.mean(nons)),
                    "non_increasing_share_pct": 100 * float(np.mean(nons)) / float(np.mean(totals)),
                    "mean_seed_range_candidates": float(np.mean(seed_ranges)),
                    "max_seed_range_candidates": float(np.max(seed_ranges))})
    if out:
        _write_csv(out_dir / "robustness_multiplicity.csv", out)
    return out


def export_coordinate_ranges(blocks: list[dict], out_dir: Path) -> list[dict]:
    """Observed within-candidate-set ranges of the raw coordinates (Reviewer 2).

    Per case: range (max - min) of C and of U over valid candidates. Plain
    regression is in target units, so ranges are also reported relative to the
    factual interval width U_0. Case values -> dataset median (thresholds
    pooled) -> distribution over datasets.
    """
    per_dataset = defaultdict(lambda: defaultdict(list))
    for block in blocks:
        if (block["model_family"], block["difficulty_kind"]) != ("random_forest", "forest_variance"):
            continue
        for case in block["cases"]:
            valid = _valid_candidates(case)
            if len(valid) < 2:
                continue
            c = [float(x["prediction"]) for x in valid]
            u = [float(x["uncertainty"]) for x in valid]
            key = (block["task"], block["mode"], block["dataset"])
            per_dataset[key]["range_c"].append(max(c) - min(c))
            per_dataset[key]["range_u"].append(max(u) - min(u))
            u0 = case.get("base_uncertainty")
            if u0 is not None and math.isfinite(float(u0)) and float(u0) > 0:
                per_dataset[key]["range_c_rel"].append((max(c) - min(c)) / float(u0))
                per_dataset[key]["range_u_rel"].append((max(u) - min(u)) / float(u0))
            per_dataset[key]["small_c"].append(int(max(c) - min(c) < 0.05))
    grouped = defaultdict(list)
    for (task, mode, dataset), values in per_dataset.items():
        grouped[(task, mode)].append({k: (float(np.mean(v)) if k == "small_c" else float(np.median(v)))
                                      for k, v in values.items()})
    out = []
    for (task, mode), datasets in sorted(grouped.items()):
        row = {"task": task, "mode": mode, "n_datasets": len(datasets)}
        for field in ("range_c", "range_u", "range_c_rel", "range_u_rel"):
            vals = [d[field] for d in datasets if field in d]
            if vals:
                row[f"median_{field}"] = float(np.median(vals))
                row[f"q25_{field}"] = float(np.quantile(vals, 0.25))
                row[f"q75_{field}"] = float(np.quantile(vals, 0.75))
                row[f"min_{field}"] = min(vals)
                row[f"max_{field}"] = max(vals)
        if task != "plain_regression":
            row["mean_pct_cases_c_range_below_0.05"] = 100 * float(np.mean([d["small_c"] for d in datasets]))
        out.append(row)
    if out:
        _write_csv(out_dir / "coordinate_ranges.csv", out)
    return out


def export_table6_latex(rows: list[dict], out_dir: Path) -> None:
    """Revised Table 6 from the verified reference run."""
    label = {"binary": "Binary", "multiclass": "Multiclass", "p25": "Regression 25th threshold",
             "p50": "Regression 50th threshold", "p75": "Regression 75th threshold", "plain": "Plain regression"}
    lines = [r"\begin{table}[ht]", r"\centering", r"\small",
             r"\caption{Candidate multiplicity (random forest, seed 42, calibration size 100). Total is the "
             r"mean number of generated candidates per test case, averaged equally over datasets. "
             r"Non-increasing candidates satisfy $U_j \le U_0$ (CE \texttt{ensured()}). Conjunctive mode "
             r"includes two-feature conjunctions. Values are from the verified reference run.}",
             r"\label{tab:multiplicity}", r"\begin{tabular}{llrrr}", r"\hline",
             r"Task & Mode & Total & Non-increasing & Share (\%) \\", r"\hline"]
    for row in rows:
        lines.append(f"{label[row['setting']]} & {MODE_LABELS[row['mode']]} & {row['total']:.2f} & "
                     f"{row['non_increasing']:.2f} & {row['share_pct']:.1f} " + r"\\")
    lines += [r"\hline", r"\end{tabular}", r"\end{table}"]
    (out_dir / "table6.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
