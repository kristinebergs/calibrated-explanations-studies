"""Resume-safe experiment and export path for the reviewer analyses.

Run this script from the repository root. Only trusted local result pickles are
loaded. The default full schedule is intentionally fixed and has no tuning.
"""

from __future__ import annotations

import argparse
import os
import pickle
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from common_ensure import EnsureRunConfig
from experiment_ensure_binary import run_dataset as run_binary
from experiment_ensure_multiclass import run_dataset as run_multiclass
from experiment_ensure_regression import run_dataset as run_regression
from reviewer_analysis import export_all


HERE = Path(__file__).resolve().parent
REPRESENTATIVE = {"binary": "diabetes", "multiclass": "wineR", "regression": "abalone"}
SCHEMA_VERSION = 3
# Exact Appendix B universe of arXiv:2410.05479v2 (5 + 12 + 24 datasets).
PAPER_DATASETS = {
    "binary": ("diabetes", "german", "kc1", "pc4", "ttt"),
    "multiclass": ("cars", "cmc", "cool", "heat", "image", "steel", "vehicle",
                   "vowel", "wave", "wineR", "wineW", "yeast"),
    "regression": ("abalone", "anacalt", "bank8fh", "bank8fm", "bank8nh", "bank8nm",
                   "comp", "concrete", "cooling", "deltaA", "deltaE", "friedm",
                   "heating", "housing", "kin8fh", "kin8fm", "kin8nh", "kin8nm",
                   "laser", "mg", "mortgage", "plastic", "puma8fh", "puma8fm"),
}
RUNNERS = {"binary": run_binary, "multiclass": run_multiclass, "regression": run_regression}


def software_versions() -> dict[str, str]:
    packages = ("calibrated-explanations", "numpy", "pandas", "scikit-learn", "crepes", "scipy")
    return {"python": sys.version.split()[0], **{package: version(package) for package in packages}}


def _result_path(out_dir: Path, task: str, dataset: str, config: EnsureRunConfig) -> Path:
    cal = "-".join(str(n) for n in config.calibration_sizes)
    return out_dir / f"{task}__{dataset}__{config.model_family}__{config.difficulty_kind}__seed{config.random_state}__cal{cal}.pkl"


def _run_one(out_dir: Path, task: str, dataset: str, config: EnsureRunConfig,
             versions: dict[str, str]) -> None:
    path = _result_path(out_dir, task, dataset, config)
    if path.exists():
        with path.open("rb") as stream:
            existing = pickle.load(stream)
        if (existing.get("schema_version") != SCHEMA_VERSION or existing.get("task") != task
                or existing.get("config") != asdict(config)
                or existing.get("datasets") != [dataset]
                or existing.get("software_versions") != versions):
            raise ValueError(f"Existing result has different configuration or software: {path}")
        print(f"[resume] {path.name}", flush=True)
        return
    print(f"[run] {task} {dataset} {config.model_family} {config.difficulty_kind} seed={config.random_state} cal={config.calibration_sizes}", flush=True)
    data = RUNNERS[task](dataset, config=config)
    result = {"schema_version": SCHEMA_VERSION, "task": task, "config": asdict(config),
              "datasets": [dataset], "software_versions": versions,
              "results": {dataset: data}}
    temporary = path.with_suffix(".partial")
    with temporary.open("wb") as stream:
        pickle.dump(result, stream, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(temporary, path)


def _datasets(full: bool) -> dict[str, list[str]]:
    if not full:
        return {task: [name] for task, name in REPRESENTATIVE.items()}
    return {task: list(names) for task, names in PAPER_DATASETS.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true", help="Three representative datasets, small test sets")
    mode.add_argument("--full", action="store_true", help="Full fixed seed and calibration schedule")
    mode.add_argument("--export-only", action="store_true", help="Regenerate exports from existing results")
    parser.add_argument("--out-dir", type=Path, help="Result directory (default: results/smoke or results/full)")
    parser.add_argument("--seeds", type=int, nargs="+", help="Override seeds (full default: 42 123 2024)")
    parser.add_argument("--calibration-sizes", type=int, nargs="+", help="Override calibration sizes (full default: 100 300 500)")
    args = parser.parse_args()

    if args.export_only and args.out_dir is None:
        parser.error("--export-only requires --out-dir")
    out_dir = args.out_dir or HERE / "results" / ("reviewer_full" if args.full else "reviewer_smoke")
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.export_only:
        versions = software_versions()
        seeds = tuple(args.seeds or ((42, 123, 2024) if args.full else (42,)))
        cal_sizes = tuple(args.calibration_sizes or ((100, 300, 500) if args.full else (100,)))
        if len(seeds) != len(set(seeds)) or len(cal_sizes) != len(set(cal_sizes)):
            parser.error("Seeds and calibration sizes must be unique")
        if min(cal_sizes) <= 0:
            parser.error("Calibration sizes must be positive")
        out_dir.mkdir(parents=True, exist_ok=True)
        for seed in seeds:
            for task, names in _datasets(args.full).items():
                for dataset in names:
                    test_size = 100 if args.full else (8 if task == "multiclass" else 2)
                    base = dict(test_size=test_size, calibration_sizes=cal_sizes,
                                random_state=seed, n_top_features=5 if args.full else 2)
                    _run_one(out_dir, task, dataset, EnsureRunConfig(**base), versions)
            # Linear-family check uses a smaller representative selection. In
            # plain regression, match its kNN difficulty estimator with RF.
            for task, dataset in REPRESENTATIVE.items():
                test_size = 100 if args.full else (8 if task == "multiclass" else 2)
                base = dict(test_size=test_size, calibration_sizes=(100,), random_state=seed,
                            n_top_features=5 if args.full else 2)
                if task == "regression":
                    _run_one(out_dir, task, dataset,
                             EnsureRunConfig(**base, model_family="random_forest", difficulty_kind="knn"), versions)
                    _run_one(out_dir, task, dataset,
                             EnsureRunConfig(**base, model_family="linear", difficulty_kind="knn"), versions)
                else:
                    _run_one(out_dir, task, dataset,
                             EnsureRunConfig(**base, model_family="linear"), versions)

    paths = sorted(out_dir.glob("*.pkl"))
    if not paths:
        raise ValueError(f"No result pickles in {out_dir}")
    exported = export_all(paths, out_dir / "exports", set(REPRESENTATIVE.values()))
    print(f"[export] {out_dir / 'exports'} ({len(paths)} result files, {len(exported['table7'])} Table 7 rows)", flush=True)


if __name__ == "__main__":
    main()
