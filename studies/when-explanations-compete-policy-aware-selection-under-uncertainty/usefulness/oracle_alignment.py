"""Align the synthetic oracle with CE's candidate estimand (no regeneration).

For every stored candidate of the 40 usefulness units this script

1. refits the identical model and calibration state (same seed, splits and
   calibration subsample; the discretizer is initialised by one
   ``explore_alternatives`` call exactly as during generation);
2. rebuilds the replacement points the installed CE actually evaluated:
   numeric region ``x_k < b`` / ``x_k > b`` -> the unique 25/50/75th
   percentiles of the calibration values of x_k in the region, where b is the
   exact factual bin boundary from ``rule_boundaries``; categorical
   ``x_k = v`` -> v, except for single-feature rules in CE < 1.1.1, which
   report the prediction of another category (see ``ce_category``;
   fixed in CE 1.1.1, #270); conjunctions ->
   the Cartesian product of the conjuncts' points;
3. verifies that the calibrated P(y=1) averaged over those points reproduces
   the stored C_j (tolerance 1e-9) and that C_0 is the calibrated P(y=1) of the
   factual case; any mismatch aborts;
4. stores ``q_ce`` = mean true P(y=1) at the same points (CE-matched oracle)
   next to the existing ``oracle_q`` (= ``q_cond``, population conditional
   expectation of the stated condition) and a ``label_shift`` flag.

C_j - q_ce is CE estimation error (model plus Venn-Abers calibration) for CE's
own estimand. q_ce - q_cond is an estimand gap (three-quartile discretisation
of the region, empirical calibration quantiles, label shift); it is not
miscalibration.

    python usefulness/oracle_alignment.py --workers 8
"""

from __future__ import annotations

import argparse
import itertools
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
for path in (str(STUDY), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import usefulness_experiment as ue  # noqa: E402

ALIGNED_DIR = ue.RESULTS_ROOT / "aligned"
TOLERANCE = 1e-9
ALIGN_SCHEMA = 1


def _ce_version() -> tuple[int, ...]:
    from importlib.metadata import version

    return tuple(int(part) for part in version("calibrated-explanations").split(".")[:3])


# CE < 1.1.1 mislabels single-feature categorical alternatives (CE issue #270).
CATEGORICAL_LABEL_SHIFT = _ce_version() < (1, 1, 1)


def ce_category(feature_values: np.ndarray, factual: float, label: float) -> float:
    """Category whose prediction CE < 1.1.1 reports under a single-feature label.

    ``AlternativeExplanation.get_rules`` removes the factual category from the
    list of values but indexes the per-category predictions (computed for all
    categories) with the position in the reduced list. Labels after the
    factual category therefore carry the previous category's prediction.
    """
    values = np.asarray(feature_values, dtype=float)
    alternatives = values[~np.isclose(values, factual)]
    position = np.where(np.isclose(alternatives, label))[0]
    if position.size != 1:
        raise ValueError(f"Label {label} not among alternatives {alternatives}")
    return float(values[int(position[0])])


def replacement_points(x: np.ndarray, rule: str, boundaries: np.ndarray, x_cal: np.ndarray,
                       feature_values: dict, percentiles) -> tuple[np.ndarray, bool]:
    """Instances CE evaluated for one candidate and whether its label is shifted."""
    conjuncts = ue.parse_rule(rule)
    sets, shifted = [], False
    for k, op, value in conjuncts:
        if k in ue.CATEGORICAL:
            if op != "=":
                raise ValueError(f"Non-equality categorical condition {rule!r}")
            used = value
            if len(conjuncts) == 1 and CATEGORICAL_LABEL_SHIFT:
                used = ce_category(feature_values[k], float(x[k]), value)
                shifted = not np.isclose(used, value)
            sets.append((k, np.array([used])))
            continue
        bound = boundaries[k][0] if op == "<" else boundaries[k][1]
        if f"{bound:.2f}" != f"{value:.2f}":
            raise ValueError(f"Boundary {bound} does not print as {value} in {rule!r}")
        column = x_cal[:, k]
        region = column[column < bound] if op == "<" else column[column > bound]
        sets.append((k, np.unique(np.percentile(region, percentiles))))
    grid = list(itertools.product(*[values for _, values in sets]))
    X = np.tile(x, (len(grid), 1))
    for row, combo in enumerate(grid):
        for (k, _), val in zip(sets, combo):
            X[row, k] = val
    return X, shifted


def align_unit(replicate: int, cal: int) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    import warnings
    warnings.filterwarnings("ignore")
    from calibrated_explanations import WrapCalibratedExplainer
    from sklearn.ensemble import RandomForestClassifier

    from common_ensure import subsample_calibration

    with ue._unit_path(replicate, cal).open("rb") as stream:
        unit = pickle.load(stream)
    seed = ue.SEED0 + replicate
    rng = np.random.default_rng(seed)
    X_train, y_train = ue.sample(rng, ue.N_TRAIN)
    X_pool, y_pool = ue.sample(rng, ue.N_POOL)
    X_test, _ = ue.sample(rng, ue.N_TEST)
    x_cal, y_cal = subsample_calibration(X_pool, y_pool, cal, random_state=seed + cal)
    model = WrapCalibratedExplainer(RandomForestClassifier(random_state=seed))
    model.fit(X_train, y_train)
    model.calibrate(x_cal, y_cal, mode="classification", feature_names=list(ue.FEATURES),
                    categorical_features=list(ue.CATEGORICAL))
    model.explore_alternatives(X_test[:1])  # initialises the entropy discretizer as in generation
    explainer = model.explainer
    if not np.array_equal(explainer.x_cal, x_cal):
        raise RuntimeError("Calibration set differs from regeneration")
    factual_p = model.predict_proba(X_test)[:, 1]
    boundaries = np.asarray(explainer.rule_boundaries(X_test, explainer.discretize(X_test)))
    worst = 0.0
    counts = {"candidates": 0, "label_shift": 0}
    for mode, cases in unit["modes"].items():
        for case in cases:
            i = int(case["case_index"])
            if abs(case["base_prediction"] - factual_p[i]) > TOLERANCE:
                raise RuntimeError(f"C_0 is not calibrated P(y=1): rep{replicate} cal{cal} {mode} case {i}")
            case["x"] = X_test[i].tolist()
            for candidate in case["candidates"]:
                X, shifted = replacement_points(X_test[i], candidate["rule"], boundaries[i],
                                                explainer.x_cal, explainer.feature_values,
                                                explainer.sample_percentiles)
                reconstructed = float(model.predict_proba(X)[:, 1].mean())
                error = abs(reconstructed - candidate["prediction"])
                worst = max(worst, error)
                if error > TOLERANCE:
                    raise RuntimeError(f"C_j not reproduced ({error:.3g}): rep{replicate} cal{cal} {mode} "
                                       f"case {i} rule {candidate['rule']!r}")
                candidate["q_ce"] = float(ue.true_probability(X).mean())
                candidate["q_cond"] = candidate["oracle_q"]
                candidate["n_ce_points"] = int(len(X))
                candidate["label_shift"] = bool(shifted)
                counts["candidates"] += 1
                counts["label_shift"] += int(shifted)
    unit["alignment"] = {"schema": ALIGN_SCHEMA, "max_abs_reconstruction_error": worst,
                         "tolerance": TOLERANCE, **counts,
                         "sample_percentiles": list(explainer.sample_percentiles)}
    path = aligned_path(replicate, cal)
    tmp = path.with_suffix(".partial")
    with tmp.open("wb") as stream:
        pickle.dump(unit, stream, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)
    return {"replicate": replicate, "cal": cal, **unit["alignment"]}


def aligned_path(replicate: int, cal: int) -> Path:
    return ALIGNED_DIR / f"rep{replicate:02d}__cal{cal}.pkl"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--replicates", help="e.g. 1000-1009 (default 0-19)")
    parser.add_argument("--cal-sizes", type=int, nargs="+", default=list(ue.CAL_SIZES))
    args = parser.parse_args()
    ALIGNED_DIR.mkdir(parents=True, exist_ok=True)
    todo = [(r, c) for c in args.cal_sizes for r in ue.parse_replicates(args.replicates)
            if not aligned_path(r, c).exists()]
    print(f"[align] {len(todo)} units", flush=True)
    failed = 0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(align_unit, r, c): (r, c) for r, c in todo}
        for future in as_completed(futures):
            r, c = futures[future]
            try:
                info = future.result()
                print(f"[ok] rep{r:02d} cal{c}: {info['candidates']} candidates, "
                      f"{info['label_shift']} label-shifted, max error {info['max_abs_reconstruction_error']:.2e}",
                      flush=True)
            except Exception as exc:  # report and continue; rerun resumes
                failed += 1
                print(f"[FAILED] rep{r:02d} cal{c}: {exc!r}", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
