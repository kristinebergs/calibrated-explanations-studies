"""Run ensured evaluation over all regression datasets.

This script evaluates two regression settings:
1) Plain regression (no threshold): numeric prediction + conformal interval.
2) Probabilistic regression (thresholded regression): calibrated
   probability for the event y <= t with thresholds at the 25th/50th/75th
   percentiles computed from non-test targets.

This script contains study-specific evaluation code.
"""

from __future__ import annotations

import argparse
import pickle
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path


import numpy as np
from calibrated_explanations import WrapCalibratedExplainer
from crepes.extras import DifficultyEstimator
from sklearn.model_selection import train_test_split

from common_ensure import (
    EnsureRunConfig,
    ablation_counts,
    can_run_dataset,
    compute_thresholds_from_non_test_targets,
    mean_counts,
    ranking_validation_for_instance,
    subsample_calibration,
    summarize_ranking_validation,
    timed_call,
    _safe_calibration_pool_size,
    array_fingerprint,
    calibration_pool_target,
    _safe_test_size,
    conjunction_kwargs,
)
from datasets_ensure import list_regression_datasets, load_regression_dataset
from models_ensure import make_estimator, model_details


def _run_one_setting(
    *,
    ds_name: str,
    X_prop_train: np.ndarray,
    y_prop_train: np.ndarray,
    x_cal_pool: np.ndarray,
    y_cal_pool: np.ndarray,
    x_test: np.ndarray,
    config: EnsureRunConfig,
    feature_names: list[str],
    categorical_features: list[int],
    threshold: float | None,
    normalize_score: bool,
) -> dict:
    model = WrapCalibratedExplainer(make_estimator("regression", config.model_family, config.random_state))
    model.fit(X_prop_train, y_prop_train)

    difficulty_estimator = None
    if threshold is None:
        # Plain regression needs a difficulty estimator for meaningful interval-width comparisons.
        # Fit once per dataset/setting and reuse across calibration sizes.
        if config.difficulty_kind == "forest_variance":
            if config.model_family != "random_forest":
                raise ValueError("forest_variance difficulty requires random_forest")
            difficulty_estimator = DifficultyEstimator().fit(
                X=X_prop_train, learner=model.learner, scaler=True
            )
        elif config.difficulty_kind == "knn":
            difficulty_estimator = DifficultyEstimator().fit(
                X=X_prop_train, k=25, scaler=True
            )
        else:
            raise ValueError(f"Unknown difficulty kind: {config.difficulty_kind}")

    effective_cal_sizes = [s for s in config.calibration_sizes if s <= len(x_cal_pool)]
    if not effective_cal_sizes:
        effective_cal_sizes = [len(x_cal_pool)]

    per_cal: dict[int, dict] = {}

    for cal_size in effective_cal_sizes:
        x_cal, y_cal = subsample_calibration(
            x_cal_pool,
            y_cal_pool,
            cal_size,
            random_state=config.random_state + int(cal_size),
        )

        try:
            model.calibrate(
                x_cal,
                y_cal,
                mode="regression",
                feature_names=feature_names,
                categorical_features=categorical_features,
            )
        except Exception as exc:
            return {
                "meta": {"name": ds_name, "skipped": True, "reason": f"calibration failed: {type(exc).__name__}: {exc}"},
                "by_calibration_size": {},
            }

        if difficulty_estimator is not None:
            model.set_difficulty_estimator(difficulty_estimator)

        explanations, explore_total_time = timed_call(
            model.explore_alternatives,
            x_test,
            threshold=threshold,
            low_high_percentiles=config.low_high_percentiles,
        )

        explore_counts: list[dict[str, int]] = []
        explore_validations: list[dict] = []
        for expl in explanations:
            explore_counts.append(ablation_counts(expl))
            explore_validations.append(
                ranking_validation_for_instance(
                    expl,
                    weights=config.ranking_weights,
                    normalize=normalize_score,
                )
            )

        conj_counts: list[dict[str, int]] = []
        conj_validations: list[dict] = []
        conj_add_times: list[float] = []
        for expl in explanations:
            conj_expl = deepcopy(expl)
            _, conj_add_time = timed_call(
                conj_expl.add_conjunctions,
                n_top_features=config.n_top_features,
                max_rule_size=config.max_rule_size,
                **conjunction_kwargs(conj_expl),
            )
            conj_add_times.append(conj_add_time)
            conj_counts.append(ablation_counts(conj_expl))
            conj_validations.append(
                ranking_validation_for_instance(
                    conj_expl,
                    weights=config.ranking_weights,
                    normalize=normalize_score,
                )
            )

        for i, record in enumerate(explore_validations):
            record["case_index"] = i
        for i, record in enumerate(conj_validations):
            record["case_index"] = i
        per_cal[int(cal_size)] = {
            "calibration_fingerprint": array_fingerprint(x_cal, y_cal),
            "explore": {
                "cases": explore_validations,
                "counts_mean": mean_counts(explore_counts),
                "time_mean_seconds": float(explore_total_time / max(1, len(explanations))),
                "ranking_validation": summarize_ranking_validation(
                    explore_validations, weights=config.ranking_weights
                ),
            },
            "conjugate": {
                "cases": conj_validations,
                "counts_mean": mean_counts(conj_counts),
                "time_mean_seconds": float(np.mean(conj_add_times)) if conj_add_times else 0.0,
                "ranking_validation": summarize_ranking_validation(
                    conj_validations, weights=config.ranking_weights
                ),
            },
        }

    return {
        "threshold": threshold,
        "normalize_score": bool(normalize_score),
        "by_calibration_size": per_cal,
    }


def run_dataset(dataset_name: str, *, config: EnsureRunConfig) -> dict:
    ds = load_regression_dataset(dataset_name)

    ok, reason = can_run_dataset(n_samples=int(ds.X.shape[0]), task="regression", config=config)
    if not ok:
        return {"meta": {"name": ds.name, "skipped": True, "reason": reason}, "plain": {}, "probabilistic": {}}

    n_samples = int(ds.X.shape[0])
    test_size = _safe_test_size(n_samples, config.test_size)

    x_train, x_test, y_train, y_test = train_test_split(
        ds.X,
        ds.y,
        test_size=test_size,
        random_state=config.random_state,
    )

    cal_pool_size = _safe_calibration_pool_size(len(x_train), calibration_pool_target(config))
    X_prop_train, x_cal_pool, y_prop_train, y_cal_pool = train_test_split(
        x_train,
        y_train,
        test_size=cal_pool_size,
        random_state=config.random_state,
    )

    # CE calibration rejects missing values. Only California Housing has them
    # (207 missing total_bedrooms). Impute with medians of the proper training
    # split only, applied to all splits; datasets without missing values are
    # untouched, so their results are unchanged.
    imputation = None
    if np.isnan(ds.X).any():
        medians = np.nanmedian(X_prop_train, axis=0)
        columns = np.where(np.isnan(ds.X).any(axis=0))[0]
        missing = {"proper_train": int(np.isnan(X_prop_train).sum()),
                   "calibration_pool": int(np.isnan(x_cal_pool).sum()),
                   "test": int(np.isnan(x_test).sum())}
        X_prop_train, x_cal_pool, x_test = (
            np.where(np.isnan(a), medians, a) for a in (X_prop_train, x_cal_pool, x_test))
        imputation = {"method": "median_proper_train",
                      "features": [ds.feature_names[j] for j in columns],
                      "medians": {ds.feature_names[j]: float(medians[j]) for j in columns},
                      "n_missing_imputed": missing}

    # Thresholds are computed from non-test targets (train+cal pool), not from test.
    thresholds = compute_thresholds_from_non_test_targets(y_train, percentiles=(25, 50, 75))

    dataset_results: dict = {
        "meta": {
            "name": ds.name,
            "source_path": ds.source_path,
            "n_samples": n_samples,
            "n_features": int(ds.X.shape[1]),
            "test_size": int(test_size),
            "calibration_pool_size": int(len(x_cal_pool)),
            "split_fingerprint": {"test": array_fingerprint(x_test, y_test),
                                  "proper_train": array_fingerprint(X_prop_train, y_prop_train),
                                  "calibration_pool": array_fingerprint(x_cal_pool, y_cal_pool)},
            "thresholds": thresholds,
            "model": model_details("regression", config.model_family, config.random_state),
            "difficulty_kind": config.difficulty_kind,
            "imputation": imputation,
        },
        "plain": _run_one_setting(
            ds_name=ds.name,
            X_prop_train=X_prop_train,
            y_prop_train=y_prop_train,
            x_cal_pool=x_cal_pool,
            y_cal_pool=y_cal_pool,
            x_test=x_test,
            config=config,
            feature_names=ds.feature_names,
            categorical_features=ds.categorical_features,
            threshold=None,
            normalize_score=config.normalize_plain_regression,
        ),
        "probabilistic": {
            key: _run_one_setting(
                ds_name=ds.name,
                X_prop_train=X_prop_train,
                y_prop_train=y_prop_train,
                x_cal_pool=x_cal_pool,
                y_cal_pool=y_cal_pool,
                x_test=x_test,
                config=config,
                feature_names=ds.feature_names,
                categorical_features=ds.categorical_features,
                threshold=float(value),
                normalize_score=False,
            )
            for key, value in thresholds.items()
        },
    }

    return dataset_results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        type=str,
        default=str(
            Path(__file__).resolve().parent / "results" / "results_ensure_regression.pkl"
        ),
        help="Output pickle path",
    )
    parser.add_argument(
        "--limit-datasets",
        type=int,
        default=0,
        help="If >0, run only the first N datasets (for sanity checks)",
    )
    parser.add_argument(
        "--test-size",
        type=int,
        default=EnsureRunConfig.test_size,
        help="Number of test instances (default matches EnsureRunConfig)",
    )
    parser.add_argument(
        "--calibration-sizes",
        type=int,
        nargs="+",
        default=list(EnsureRunConfig.calibration_sizes),
        help="Calibration sizes (default matches EnsureRunConfig)",
    )
    parser.add_argument(
        "--n-top-features",
        type=int,
        default=EnsureRunConfig.n_top_features,
        help="Top features for conjunctions (default matches EnsureRunConfig)",
    )
    parser.add_argument(
        "--max-rule-size",
        type=int,
        default=EnsureRunConfig.max_rule_size,
        help="Max conjunction size (default matches EnsureRunConfig)",
    )
    parser.add_argument("--datasets", nargs="+", help="Dataset names to run (default: all)")
    args = parser.parse_args()

    config = EnsureRunConfig(
        test_size=int(args.test_size),
        calibration_sizes=tuple(int(s) for s in args.calibration_sizes),
        n_top_features=int(args.n_top_features),
        max_rule_size=int(args.max_rule_size),
    )

    datasets = list_regression_datasets()
    if args.datasets:
        unknown = set(args.datasets) - set(datasets)
        if unknown:
            parser.error(f"Unknown datasets: {sorted(unknown)}")
        datasets = list(dict.fromkeys(args.datasets))
    if args.limit_datasets and args.limit_datasets > 0:
        datasets = datasets[: args.limit_datasets]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if out_path.exists():
        print(f"Loading existing results from {out_path}")
        with out_path.open("rb") as f:
            results = pickle.load(f)
    else:
        results = {
            "task": "regression",
            "config": asdict(config),
            "datasets": datasets,
            "results": {},
        }

    for name in datasets:
        if name in results["results"]:
            print(f"[ensure-regression] Skipping {name} (already done)")
            continue

        print(f"[ensure-regression] {name}")
        results["results"][name] = run_dataset(name, config=config)
        with out_path.open("wb") as f:
            pickle.dump(results, f)

    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
