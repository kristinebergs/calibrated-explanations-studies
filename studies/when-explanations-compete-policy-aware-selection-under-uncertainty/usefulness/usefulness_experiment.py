"""Controlled application experiment (see PROTOCOL.md, fixed before results).

    python usefulness/usefulness_experiment.py --generate --workers 10
    python usefulness/usefulness_experiment.py --analyze

Generation persists one file per replicate/calibration size in
``results/usefulness/units`` and resumes; analysis only reads those files.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import os
import pickle
import re
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
if str(STUDY) not in sys.path:
    sys.path.insert(0, str(STUDY))

from reviewer_analysis import argmax_set, rank_coordinates, scores_for, stepka_scores  # noqa: E402

N_REPLICATES = 20
SEED0 = 5000
N_TRAIN, N_POOL, N_TEST = 1000, 500, 100
CAL_SIZES = (100, 500)
COSTS = (0.3, 0.5, 0.7)
PRIMARY_COST = 0.5
FEATURES = ("x1", "x2", "x3", "x4", "x5", "x6")
CATEGORICAL = (4, 5)
SCHEMA = 1
# Roots can be redirected (e.g. to keep runs with another CE version apart):
# WEC_USEFULNESS_RESULTS replaces results/usefulness, WEC_EVIDENCE replaces evidence/.
RESULTS_ROOT = Path(os.environ.get("WEC_USEFULNESS_RESULTS") or STUDY / "results" / "usefulness").resolve()
EVIDENCE_ROOT = Path(os.environ.get("WEC_EVIDENCE") or STUDY / "evidence").resolve()
UNIT_DIR = RESULTS_ROOT / "units"
OUT_DIR = EVIDENCE_ROOT / "usefulness"


# ---------------------------------------------------------------------------
# Known data-generating process


def true_probability(X: np.ndarray) -> np.ndarray:
    x1, x2, x3, x4, x5, x6 = (X[..., k] for k in range(6))
    logit = (-0.5 + 1.2 * x1 - 0.8 * x2 + 1.5 * np.sin(1.5 * x3) + 0.6 * x1 * x4
             + 0.8 * x5 - 0.6 * (x6 == 2))
    return 1.0 / (1.0 + np.exp(-logit))


def sample(rng: np.random.Generator, n: int) -> tuple[np.ndarray, np.ndarray]:
    X = np.column_stack([rng.normal(size=(n, 4)), rng.binomial(1, 0.3, n), rng.integers(0, 3, n)]).astype(float)
    y = rng.binomial(1, true_probability(X))
    return X, y


# ---------------------------------------------------------------------------
# Oracle for the stated condition

_CONJUNCT = re.compile(r"^\s*(x[1-6])\s*(<|>|=)\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_rule(rule: str) -> list[tuple[int, str, float]]:
    parts = [p for p in rule.replace("\n", " ").split("&")]
    out = []
    for part in parts:
        match = _CONJUNCT.match(part)
        if not match:
            raise ValueError(f"Unparsable rule {rule!r}")
        out.append((FEATURES.index(match.group(1)), match.group(2), float(match.group(3))))
    if len({k for k, _, _ in out}) != len(out):
        raise ValueError(f"Repeated feature in rule {rule!r}")
    return out


def _nodes(feature: int, op: str, value: float, m: int) -> tuple[np.ndarray, np.ndarray]:
    """Values and weights of X_k restricted to the condition."""
    from scipy.stats import norm

    if feature < 4:
        if op == "=":
            raise ValueError("Equality condition on a continuous feature")
        lo, hi = (0.0, norm.cdf(value)) if op == "<" else (norm.cdf(value), 1.0)
        if hi - lo <= 0:
            raise ValueError("Empty region")
        u = lo + (np.arange(m) + 0.5) / m * (hi - lo)
        return norm.ppf(u), np.full(m, 1.0 / m)
    support = {4: np.array([0.0, 1.0]), 5: np.array([0.0, 1.0, 2.0])}[feature]
    mass = {4: np.array([0.7, 0.3]), 5: np.full(3, 1 / 3)}[feature]
    if op == "=":
        keep = np.isclose(support, value)
    elif op == "<":
        keep = support < value
    else:
        keep = support > value
    if not keep.any():
        raise ValueError("Empty categorical region")
    return support[keep], mass[keep] / mass[keep].sum()


def oracle_value(x: np.ndarray, rule: str) -> float:
    conjuncts = parse_rule(rule)
    m = 400 if len(conjuncts) == 1 else 100
    grids = [_nodes(k, op, v, m) for k, op, v in conjuncts]
    values = np.meshgrid(*[g[0] for g in grids], indexing="ij")
    weights = np.ones_like(values[0])
    for axis, (_, w) in enumerate(grids):
        shape = [1] * len(grids)
        shape[axis] = len(w)
        weights = weights * w.reshape(shape)
    X = np.broadcast_to(x, values[0].shape + (6,)).copy()
    for (k, _, _), v in zip(conjuncts, values):
        X[..., k] = v
    return float(np.sum(true_probability(X) * weights))


# ---------------------------------------------------------------------------
# Generation


def _unit_path(replicate: int, cal: int) -> Path:
    return UNIT_DIR / f"rep{replicate:02d}__cal{cal}.pkl"


def _versions() -> dict[str, str]:
    from importlib.metadata import version
    return {"python": sys.version.split()[0], **{p: version(p) for p in
            ("calibrated-explanations", "numpy", "pandas", "scikit-learn", "crepes", "scipy")}}


def run_unit(replicate: int, cal: int) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    import warnings
    warnings.filterwarnings("ignore")
    from calibrated_explanations import WrapCalibratedExplainer
    from sklearn.ensemble import RandomForestClassifier

    from common_ensure import candidate_records, conjunction_kwargs, subsample_calibration

    started = time.time()
    seed = SEED0 + replicate
    rng = np.random.default_rng(seed)
    X_train, y_train = sample(rng, N_TRAIN)
    X_pool, y_pool = sample(rng, N_POOL)
    X_test, _ = sample(rng, N_TEST)
    x_cal, y_cal = subsample_calibration(X_pool, y_pool, cal, random_state=seed + cal)
    model = WrapCalibratedExplainer(RandomForestClassifier(random_state=seed))
    model.fit(X_train, y_train)
    model.calibrate(x_cal, y_cal, mode="classification", feature_names=list(FEATURES),
                    categorical_features=list(CATEGORICAL))
    explanations = model.explore_alternatives(X_test)
    modes = {"explore": [], "conjugate": []}
    for i, explanation in enumerate(explanations):
        conj = copy.deepcopy(explanation)
        conj.add_conjunctions(n_top_features=5, max_rule_size=2, **conjunction_kwargs(conj))
        for mode, expl in (("explore", explanation), ("conjugate", conj)):
            record = candidate_records(expl)
            record["case_index"] = i
            record["normalize"] = False
            record["true_factual_probability"] = float(true_probability(X_test[i]))
            for candidate in record["candidates"]:
                candidate["oracle_q"] = oracle_value(X_test[i], candidate["rule"])
            modes[mode].append(record)
    result = {"schema": SCHEMA, "replicate": replicate, "seed": seed, "calibration_size": cal,
              "software_versions": _versions(), "modes": modes,
              "seconds": round(time.time() - started, 1)}
    path = _unit_path(replicate, cal)
    tmp = path.with_suffix(".partial")
    with tmp.open("wb") as stream:
        pickle.dump(result, stream, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)
    return {"replicate": replicate, "cal": cal, "seconds": result["seconds"]}


def _valid_unit(path: Path, versions: dict) -> bool:
    with path.open("rb") as stream:
        r = pickle.load(stream)
    return (r.get("schema") == SCHEMA and r.get("software_versions") == versions
            and all(len(r["modes"][m]) == N_TEST for m in ("explore", "conjugate")))


def parse_replicates(text: str | None) -> list[int]:
    """'0-19' or '1000-1009' or '3,5' -> replicate indices (default 0..N-1)."""
    if not text:
        return list(range(N_REPLICATES))
    out = []
    for part in text.split(","):
        if "-" in part:
            lo, hi = (int(v) for v in part.split("-"))
            out.extend(range(lo, hi + 1))
        else:
            out.append(int(part))
    return out


def generate(workers: int, replicates: list[int] | None = None, cal_sizes=CAL_SIZES) -> int:
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    versions = _versions()
    todo = []
    for cal in cal_sizes:
        for rep in (replicates if replicates is not None else range(N_REPLICATES)):
            path = _unit_path(rep, cal)
            if path.exists():
                if _valid_unit(path, versions):
                    continue
                raise SystemExit(f"Invalid existing unit {path}; inspect and remove it to recompute")
            todo.append((rep, cal))
    print(f"[usefulness] {len(todo)} units to compute", flush=True)
    failed = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_unit, rep, cal): (rep, cal) for rep, cal in todo}
        for future in as_completed(futures):
            rep, cal = futures[future]
            try:
                info = future.result()
                print(f"[ok] rep{rep:02d} cal{cal} ({info['seconds']} s)", flush=True)
            except Exception:
                failed += 1
                print(f"[FAILED] rep{rep:02d} cal{cal}\n{traceback.format_exc()}", flush=True)
    return failed


# ---------------------------------------------------------------------------
# Analysis


SELECTORS = ("P_w1", "A_w05", "I_stepka_l1", "U_w0")


def select(name: str, case: dict, eligible: set[int]) -> int | None:
    if name == "I_stepka_l1":
        scores = stepka_scores(case, eligible, "l1")
    else:
        scores = scores_for(case, {"P_w1": 1.0, "A_w05": 0.5, "U_w0": 0.0}[name], eligible)
    best = argmax_set(scores)
    return min(best) if best else None


def case_outcomes(case: dict) -> dict | None:
    c0 = case.get("base_prediction")
    if c0 is None or not math.isfinite(c0) or c0 >= 0.5:
        return None
    by_id = {int(c["candidate_index"]): c for c in case["candidates"]}
    valid = set(rank_coordinates(case))
    eligible = {i for i in valid if by_id[i]["prediction"] > c0}
    if not eligible:
        return {"empty": 1}
    q = {i: by_id[i]["oracle_q"] for i in eligible}
    best_q = max(q.values())
    out = {"empty": 0, "n_eligible": len(eligible)}
    for name in SELECTORS:
        s = select(name, case, eligible)
        cs, qs = by_id[s]["prediction"], q[s]
        out[f"{name}|q"] = qs
        out[f"{name}|shortfall"] = best_q - qs
        out[f"{name}|optimism"] = cs - qs
        out[f"{name}|abs_error"] = abs(cs - qs)
        out[f"{name}|width"] = by_id[s]["uncertainty"]
        for cost in COSTS:
            act = cs >= cost
            out[f"{name}|regret_{cost}"] = max(0.0, best_q - cost) - (qs - cost if act else 0.0)
            out[f"{name}|harm_{cost}"] = float(act and qs < cost)
            out[f"{name}|act_{cost}"] = float(act)
    return out


def _bootstrap(values: np.ndarray, draws: int = 10000, seed: int = 2027) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(values), size=(draws, len(values)))
    means = values[idx].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def analyze() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    versions = _versions()
    per_rep = []  # one row per (cal, mode, replicate)
    coverage = []
    for cal in CAL_SIZES:
        for rep in range(N_REPLICATES):
            path = _unit_path(rep, cal)
            if not path.exists() or not _valid_unit(path, versions):
                raise SystemExit(f"Missing or invalid unit {path}: run --generate first")
            with path.open("rb") as stream:
                unit = pickle.load(stream)
            for mode, cases in unit["modes"].items():
                rows = [r for r in (case_outcomes(c) for c in cases) if r is not None]
                evaluable = [r for r in rows if not r["empty"]]
                coverage.append({"calibration_size": cal, "mode": mode, "replicate": rep,
                                 "n_test": len(cases), "n_factual_below_05": len(rows),
                                 "n_empty_eligible": sum(r["empty"] for r in rows),
                                 "n_evaluable": len(evaluable),
                                 "mean_eligible": float(np.mean([r["n_eligible"] for r in evaluable])) if evaluable else None})
                keys = [k for k in evaluable[0] if "|" in k]
                per_rep.append({"calibration_size": cal, "mode": mode, "replicate": rep,
                                **{k: float(np.mean([r[k] for r in evaluable])) for k in keys}})
    _write(OUT_DIR / "usefulness_replicates.csv", per_rep)
    _write(OUT_DIR / "usefulness_coverage.csv", coverage)

    metrics = sorted({k.split("|")[1] for k in per_rep[0] if "|" in k})
    summary, contrasts = [], []
    for cal in CAL_SIZES:
        for mode in ("explore", "conjugate"):
            rows = [r for r in per_rep if r["calibration_size"] == cal and r["mode"] == mode]
            for metric in metrics:
                for name in SELECTORS:
                    v = np.array([r[f"{name}|{metric}"] for r in rows])
                    lo, hi = _bootstrap(v)
                    summary.append({"calibration_size": cal, "mode": mode, "metric": metric, "selector": name,
                                    "n_replicates": len(v), "mean": float(v.mean()), "ci_low": lo, "ci_high": hi})
                for a, b in (("A_w05", "P_w1"), ("A_w05", "I_stepka_l1"), ("I_stepka_l1", "P_w1")):
                    d = np.array([r[f"{a}|{metric}"] - r[f"{b}|{metric}"] for r in rows])
                    lo, hi = _bootstrap(d)
                    primary = (cal == 100 and mode == "explore" and metric == f"regret_{PRIMARY_COST}"
                               and a == "A_w05" and b in ("P_w1", "I_stepka_l1"))
                    verdict = ("supported: A lower" if hi < 0 else "supported: A higher" if lo > 0 else "inconclusive")
                    contrasts.append({"calibration_size": cal, "mode": mode, "metric": metric,
                                      "contrast": f"{a} - {b}", "confirmatory": int(primary),
                                      "n_replicates": len(d), "mean_difference": float(d.mean()),
                                      "ci_low": lo, "ci_high": hi,
                                      "n_lower": int((d < -1e-12).sum()), "n_higher": int((d > 1e-12).sum()),
                                      "n_equal": int((np.abs(d) <= 1e-12).sum()),
                                      "interval_verdict": verdict.replace("A ", f"{a.split('_')[0]} ")})
    _write(OUT_DIR / "usefulness_summary.csv", summary)
    _write(OUT_DIR / "usefulness_contrasts.csv", contrasts)
    (OUT_DIR / "usefulness_manifest.json").write_text(json.dumps({
        "protocol": "usefulness/PROTOCOL.md", "software_versions": versions,
        "replicates": N_REPLICATES, "seeds": [SEED0 + r for r in range(N_REPLICATES)],
        "calibration_sizes": CAL_SIZES, "costs": COSTS, "primary_cost": PRIMARY_COST,
        "n_train": N_TRAIN, "n_pool": N_POOL, "n_test": N_TEST}, indent=2), encoding="utf-8")
    for row in contrasts:
        if row["confirmatory"]:
            print(row)


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--replicates", help="e.g. 1000-1009 (default 0-19); analysis always uses 0-19")
    parser.add_argument("--cal-sizes", type=int, nargs="+", default=list(CAL_SIZES))
    args = parser.parse_args()
    if not (args.generate or args.analyze):
        parser.error("choose --generate and/or --analyze")
    code = generate(args.workers, parse_replicates(args.replicates), tuple(args.cal_sizes)) if args.generate else 0
    if args.analyze:
        analyze()
    sys.exit(1 if code else 0)
