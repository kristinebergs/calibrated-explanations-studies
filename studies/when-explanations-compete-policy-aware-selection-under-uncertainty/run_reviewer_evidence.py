"""Resume-safe generation, validation and export for the reviewer analyses.

Three separate steps share one fixed schedule:

* ``generate`` computes missing execution units, one pickle per
  task/dataset/model/difficulty/seed/calibration size, in priority order
  (the seed-42, calibration-100 reference needed for Table 7 first).
* ``validate`` checks that every expected unit exists, is complete and was
  produced with the current configuration and software versions.
* ``export`` recreates all summaries from validated candidate records only.

Analysis or formatting errors therefore never require regenerating candidate
records. Only trusted local result pickles are loaded.

The calibration pool is fixed at 500 observations for every unit. The original
reference protocol used ``max(calibration_sizes) = 500``; fixing it makes all
model families and calibration sizes share the same proper-training,
calibration-pool and test splits. A unit for one calibration size is
bit-identical to the corresponding block of a combined 100/300/500 run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import shutil
import sys
import time
import traceback
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common_ensure import EnsureRunConfig  # noqa: E402

REPRESENTATIVE = {"binary": "diabetes", "multiclass": "wineR", "regression": "abalone"}
SCHEMA_VERSION = 4
CALIBRATION_POOL_SIZE = 500
REFERENCE_SEED = 42
REFERENCE_CAL = 100
FULL_SEEDS = (42, 123, 2024)
FULL_CAL_SIZES = (100, 300, 500)
REGRESSION_THRESHOLDS = ("p25", "p50", "p75")
# Datasets with missing feature values; their units must record imputation.
DATASETS_WITH_MISSING = frozenset({"housing"})
MODES = ("explore", "conjugate")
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


@dataclass(frozen=True)
class Unit:
    """Smallest resumable execution unit."""

    task: str
    dataset: str
    model_family: str
    difficulty_kind: str
    seed: int
    calibration_size: int
    test_size: int
    n_top_features: int
    role: str  # reference | seed_robustness | calibration_robustness | model_family

    def config(self) -> EnsureRunConfig:
        return EnsureRunConfig(test_size=self.test_size, calibration_sizes=(self.calibration_size,),
                               random_state=self.seed, model_family=self.model_family,
                               difficulty_kind=self.difficulty_kind, n_top_features=self.n_top_features,
                               calibration_pool_size=CALIBRATION_POOL_SIZE)

    @property
    def stem(self) -> str:
        return (f"{self.task}__{self.dataset}__{self.model_family}__{self.difficulty_kind}"
                f"__seed{self.seed}__cal{self.calibration_size}")

    @property
    def is_reference(self) -> bool:
        return self.role == "reference"


def software_versions() -> dict[str, str]:
    packages = ("calibrated-explanations", "numpy", "pandas", "scikit-learn", "crepes", "scipy")
    return {"python": sys.version.split()[0], **{package: version(package) for package in packages}}


def schedule(kind: str) -> list[Unit]:
    """Expected units in priority order; the reference block comes first."""
    smoke = kind == "smoke"
    datasets = ({task: (name,) for task, name in REPRESENTATIVE.items()} if smoke else PAPER_DATASETS)
    seeds = (REFERENCE_SEED,) if smoke else FULL_SEEDS
    cal_sizes = (REFERENCE_CAL,) if smoke else FULL_CAL_SIZES

    def test_size(task: str) -> int:
        return 100 if not smoke else (8 if task == "multiclass" else 2)

    top = 2 if smoke else 5
    units: list[Unit] = []

    def rf(task: str, name: str, seed: int, cal: int, role: str) -> Unit:
        return Unit(task, name, "random_forest", "forest_variance", seed, cal, test_size(task), top, role)

    def family_units(seed: int) -> list[Unit]:
        # Matched model-family check on representative datasets at calibration
        # 100. Plain regression compares RF and linear with the same kNN
        # difficulty estimator; classification ignores difficulty_kind, so the
        # matched RF classifier is the reference unit itself.
        out = []
        for task, name in REPRESENTATIVE.items():
            if task == "regression":
                out.append(Unit(task, name, "random_forest", "knn", seed, REFERENCE_CAL, test_size(task), top, "model_family"))
                out.append(Unit(task, name, "linear", "knn", seed, REFERENCE_CAL, test_size(task), top, "model_family"))
            else:
                out.append(Unit(task, name, "linear", "forest_variance", seed, REFERENCE_CAL, test_size(task), top, "model_family"))
        return out

    for task, names in datasets.items():
        units += [rf(task, name, REFERENCE_SEED, REFERENCE_CAL, "reference") for name in names]
    units += family_units(REFERENCE_SEED)
    for seed in seeds:
        if seed == REFERENCE_SEED:
            continue
        for task, names in datasets.items():
            units += [rf(task, name, seed, REFERENCE_CAL, "seed_robustness") for name in names]
        units += family_units(seed)
    for cal in cal_sizes:
        if cal == REFERENCE_CAL:
            continue
        for seed in seeds:
            for task, names in datasets.items():
                units += [rf(task, name, seed, cal, "calibration_robustness") for name in names]
    stems = [u.stem for u in units]
    if len(stems) != len(set(stems)):
        raise AssertionError("Duplicate execution units in schedule")
    return units


def _result_path(out_dir: Path, unit: Unit) -> Path:
    return out_dir / "units" / f"{unit.stem}.pkl"


def _status_path(out_dir: Path, unit: Unit) -> Path:
    return out_dir / "status" / f"{unit.stem}.json"


# ---------------------------------------------------------------------------
# Validation


def _settings(task: str, data: dict) -> list[tuple[str, dict]]:
    if task == "regression":
        return [("plain", data.get("plain", {}))] + [
            (key, data.get("probabilistic", {}).get(key, {})) for key in REGRESSION_THRESHOLDS]
    return [("classification", data)]


def validate_result(result: dict, unit: Unit, versions: dict[str, str]) -> list[str]:
    """Return every completeness or provenance problem; empty means valid."""
    problems = []
    if result.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema {result.get('schema_version')} != {SCHEMA_VERSION}")
    if result.get("task") != unit.task:
        problems.append("task mismatch")
    if result.get("config") != asdict(unit.config()):
        problems.append("configuration mismatch")
    if result.get("unit") != asdict(unit):
        problems.append("unit mismatch")
    if result.get("software_versions") != versions:
        problems.append(f"software versions differ: {result.get('software_versions')} vs {versions}")
    data = result.get("results", {}).get(unit.dataset)
    if data is None:
        return problems + ["dataset result missing"]
    meta = data.get("meta", {})
    if meta.get("skipped"):
        problems.append(f"dataset skipped: {meta.get('reason')}")
        return problems
    if int(meta.get("calibration_pool_size", -1)) != CALIBRATION_POOL_SIZE:
        problems.append(f"calibration pool {meta.get('calibration_pool_size')} != {CALIBRATION_POOL_SIZE}")
    if unit.dataset in DATASETS_WITH_MISSING and (meta.get("imputation") or {}).get("method") != "median_proper_train":
        problems.append("missing-value imputation not recorded (pre-fix result)")
    if not meta.get("split_fingerprint"):
        problems.append("split fingerprint missing")
    if int(meta.get("test_size", -1)) != unit.test_size:
        problems.append(f"test size {meta.get('test_size')} != {unit.test_size}")
    for name, setting in _settings(unit.task, data):
        if setting.get("meta", {}).get("skipped"):
            problems.append(f"{name}: skipped: {setting['meta'].get('reason')}")
            continue
        by_cal = setting.get("by_calibration_size", {})
        if set(by_cal) != {unit.calibration_size}:
            problems.append(f"{name}: calibration sizes {sorted(by_cal)} != [{unit.calibration_size}]")
            continue
        if not by_cal[unit.calibration_size].get("calibration_fingerprint"):
            problems.append(f"{name}: calibration fingerprint missing")
        for mode in MODES:
            block = by_cal[unit.calibration_size].get(mode)
            if block is None or "cases" not in block:
                problems.append(f"{name}/{mode}: missing case records")
                continue
            cases = block["cases"]
            ids = [int(c["case_index"]) for c in cases]
            if sorted(ids) != list(range(unit.test_size)):
                problems.append(f"{name}/{mode}: case ids not 0..{unit.test_size - 1} (n={len(ids)})")
            if not any(c.get("candidates") for c in cases):
                problems.append(f"{name}/{mode}: no candidates in any case")
    return problems


def _load(path: Path) -> dict:
    with path.open("rb") as stream:
        return pickle.load(stream)


def unit_state(out_dir: Path, unit: Unit, versions: dict[str, str]) -> tuple[str, list[str]]:
    """'ok', 'missing', 'failed' (recorded error) or 'invalid' (bad saved result)."""
    path = _result_path(out_dir, unit)
    if path.exists():
        try:
            problems = validate_result(_load(path), unit, versions)
        except Exception as exc:  # unreadable pickle
            problems = [f"unreadable: {type(exc).__name__}: {exc}"]
        return ("ok", []) if not problems else ("invalid", problems)
    status = _status_path(out_dir, unit)
    if status.exists():
        record = json.loads(status.read_text(encoding="utf-8"))
        if record.get("status") == "failed":
            return "failed", [record.get("error", "unknown error")]
    return "missing", []


# ---------------------------------------------------------------------------
# Generation


def _run_unit(out_dir_text: str, unit: Unit, versions: dict[str, str]) -> dict:
    """Worker: compute one unit and persist it atomically."""
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    import warnings
    warnings.filterwarnings("ignore")
    from experiment_ensure_binary import run_dataset as run_binary
    from experiment_ensure_multiclass import run_dataset as run_multiclass
    from experiment_ensure_regression import run_dataset as run_regression

    runners = {"binary": run_binary, "multiclass": run_multiclass, "regression": run_regression}
    out_dir = Path(out_dir_text)
    started = time.time()
    status = {"unit": asdict(unit), "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "software_versions": versions}
    try:
        data = runners[unit.task](unit.dataset, config=unit.config())
        result = {"schema_version": SCHEMA_VERSION, "task": unit.task, "unit": asdict(unit),
                  "config": asdict(unit.config()), "datasets": [unit.dataset],
                  "software_versions": versions, "results": {unit.dataset: data}}
        problems = validate_result(result, unit, versions)
        if problems:
            raise RuntimeError("; ".join(problems))
        path = _result_path(out_dir, unit)
        # Short temporary name: long unit names exceed Windows MAX_PATH with a suffix.
        temporary = path.parent / f"{hashlib.sha1(unit.stem.encode()).hexdigest()[:16]}.partial"
        with temporary.open("wb") as stream:
            pickle.dump(result, stream, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(temporary, path)
        status.update(status="ok", seconds=round(time.time() - started, 1))
    except Exception as exc:
        status.update(status="failed", seconds=round(time.time() - started, 1),
                      error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    _status_path(out_dir, unit).write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def generate(out_dir: Path, units: list[Unit], versions: dict[str, str], *, workers: int,
             fail_fast: bool, quarantine_invalid: bool) -> list[dict]:
    (out_dir / "units").mkdir(parents=True, exist_ok=True)
    (out_dir / "status").mkdir(parents=True, exist_ok=True)
    for stale in (out_dir / "units").glob("*.partial"):
        stale.unlink()  # interrupted writes are never valid results
    todo = []
    for unit in units:
        state, problems = unit_state(out_dir, unit, versions)
        if state == "ok":
            continue
        if state == "invalid":
            if not quarantine_invalid:
                raise SystemExit(f"[invalid] {unit.stem}: {problems}\n"
                                 "Inspect it, then rerun with --quarantine-invalid to move it aside and recompute.")
            target = out_dir / "invalid" / _result_path(out_dir, unit).name
            target.parent.mkdir(exist_ok=True)
            shutil.move(str(_result_path(out_dir, unit)), str(target))
            print(f"[quarantined] {unit.stem}: {problems}", flush=True)
        if state == "failed":
            print(f"[retry] {unit.stem}: previous failure {problems[0]}", flush=True)
        todo.append(unit)
    print(f"[generate] {len(units) - len(todo)} valid units reused, {len(todo)} to compute, workers={workers}", flush=True)
    failures: list[dict] = []
    if not todo:
        return failures
    done = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = {}
        queue = list(todo)
        while queue or pending:
            while queue and len(pending) < workers and not (fail_fast and failures):
                unit = queue.pop(0)
                pending[pool.submit(_run_unit, str(out_dir), unit, versions)] = unit
            if not pending:
                break
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in finished:
                unit = pending.pop(future)
                try:
                    status = future.result()
                except Exception as exc:  # worker crashed (e.g. memory)
                    status = {"unit": asdict(unit), "status": "failed", "error": f"worker crash: {exc!r}"}
                    _status_path(out_dir, unit).write_text(json.dumps(status, indent=2), encoding="utf-8")
                done += 1
                if status["status"] == "ok":
                    print(f"[ok {done}/{len(todo)}] {unit.stem} ({status['seconds']} s)", flush=True)
                else:
                    failures.append(status)
                    print(f"[FAILED {done}/{len(todo)}] {unit.stem}: {status['error']}", flush=True)
            if fail_fast and failures and queue:
                print(f"[fail-fast] not starting {len(queue)} queued units", flush=True)
                queue.clear()
    return failures


# ---------------------------------------------------------------------------
# Validation report and provenance


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validation_report(out_dir: Path, units: list[Unit], versions: dict[str, str]) -> dict:
    rows = []
    for unit in units:
        state, problems = unit_state(out_dir, unit, versions)
        status_file = _status_path(out_dir, unit)
        seconds = None
        if status_file.exists():
            seconds = json.loads(status_file.read_text(encoding="utf-8")).get("seconds")
        rows.append({**asdict(unit), "stem": unit.stem, "state": state, "problems": problems, "seconds": seconds})
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["state"]] = counts.get(row["state"], 0) + 1
    by_role: dict[str, dict[str, int]] = {}
    for row in rows:
        by_role.setdefault(row["role"], {}).setdefault(row["state"], 0)
        by_role[row["role"]][row["state"]] += 1
    consistency = split_consistency(out_dir, units)
    return {"expected_units": len(rows), "counts": counts, "by_role": by_role,
            "split_consistency_problems": consistency, "units": rows}


def split_consistency(out_dir: Path, units: list[Unit]) -> list[str]:
    """Units sharing task/dataset/seed must share splits; with the same
    calibration size they must also share the calibration subsample."""
    splits: dict[tuple, set] = defaultdict(set)
    cals: dict[tuple, set] = defaultdict(set)
    for unit in units:
        path = _result_path(out_dir, unit)
        if not path.exists():
            continue
        data = _load(path)["results"][unit.dataset]
        meta = data.get("meta", {})
        splits[(unit.task, unit.dataset, unit.seed)].add(json.dumps(meta.get("split_fingerprint"), sort_keys=True))
        for name, setting in _settings(unit.task, data):
            for cal, block in setting.get("by_calibration_size", {}).items():
                cals[(unit.task, unit.dataset, unit.seed, int(cal), name)].add(block.get("calibration_fingerprint"))
    problems = [f"split differs across units: {key}" for key, values in splits.items() if len(values) > 1]
    problems += [f"calibration subsample differs across units: {key}" for key, values in cals.items() if len(values) > 1]
    return problems


def provenance(units: list[Unit], out_dir: Path, versions: dict[str, str]) -> dict:
    """Dataset source files, hashes and observed split metadata."""
    repo_root = HERE.parents[1]
    datasets = {}
    for unit in units:
        if not unit.is_reference:
            continue
        path = _result_path(out_dir, unit)
        if not path.exists():
            continue
        meta = _load(path)["results"][unit.dataset]["meta"]
        source = repo_root / meta["source_path"]
        datasets[unit.dataset] = {"task": unit.task, "source_path": meta["source_path"],
                                  "sha256": _sha256(source), "n_samples": meta["n_samples"],
                                  "n_features": meta["n_features"], "n_classes": meta.get("n_classes"),
                                  "test_size": meta["test_size"],
                                  "calibration_pool_size": meta["calibration_pool_size"],
                                  "thresholds_seed42": meta.get("thresholds")}
    return {"software_versions": versions, "schema_version": SCHEMA_VERSION,
            "calibration_pool_size": CALIBRATION_POOL_SIZE,
            "config_fields": asdict(EnsureRunConfig(calibration_pool_size=CALIBRATION_POOL_SIZE)),
            "datasets": datasets}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--smoke", action="store_true", help="Three representative datasets, tiny test sets")
    kind.add_argument("--full", action="store_true", help="Appendix B, seeds 42/123/2024, calibration 100/300/500")
    parser.add_argument("--steps", nargs="+", choices=("generate", "validate", "export"),
                        default=["generate", "validate", "export"])
    parser.add_argument("--scope", choices=("reference", "all"), default="all",
                        help="'reference' restricts every step to the seed-42/cal-100 RF units (Table 7)")
    parser.add_argument("--out-dir", type=Path, help="Unit directory (default results/reviewer_<kind>)")
    parser.add_argument("--evidence-dir", type=Path, help="Export directory (default evidence/<kind>)")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    parser.add_argument("--fail-fast", action="store_true", help="Stop scheduling after the first failure")
    parser.add_argument("--quarantine-invalid", action="store_true",
                        help="Move invalid saved units to invalid/ and recompute them")
    parser.add_argument("--allow-incomplete-export", action="store_true",
                        help="Export from the valid units even if some are missing (marked INCOMPLETE)")
    args = parser.parse_args()

    name = "full" if args.full else "smoke"
    out_dir = (args.out_dir or HERE / "results" / f"reviewer_{name}").resolve()
    # evidence/all is the authoritative published export of the full schedule.
    # Smoke runs and interim reference-only exports stay under results/ (ignored).
    if args.evidence_dir:
        evidence_dir = args.evidence_dir.resolve()
    elif args.full and args.scope == "all":
        evidence_dir = HERE / "evidence" / "all"
    else:
        evidence_dir = out_dir / ("exports_reference" if args.full else "exports")
    out_dir.mkdir(parents=True, exist_ok=True)
    versions = software_versions()
    units = schedule(name)
    if args.scope == "reference":
        units = [u for u in units if u.is_reference]

    exit_code = 0
    if "generate" in args.steps:
        failures = generate(out_dir, units, versions, workers=args.workers,
                            fail_fast=args.fail_fast, quarantine_invalid=args.quarantine_invalid)
        if failures:
            exit_code = 1
    report = validation_report(out_dir, units, versions)
    complete = (report["counts"].get("ok", 0) == report["expected_units"]
                and not report["split_consistency_problems"])
    if "validate" in args.steps or "export" in args.steps:
        print(f"[validate] expected={report['expected_units']} {report['counts']} "
              f"split-consistency problems={len(report['split_consistency_problems'])}", flush=True)
        for problem in report["split_consistency_problems"]:
            print(f"  [split] {problem}", flush=True)
        for row in report["units"]:
            if row["state"] != "ok":
                print(f"  [{row['state']}] {row['stem']} {row['problems']}", flush=True)
        if not complete:
            exit_code = 1
    if "export" in args.steps:
        if not complete and not args.allow_incomplete_export:
            print("[export] refused: schedule incomplete (use --allow-incomplete-export for an interim export)")
            sys.exit(1)
        from reviewer_analysis import export_all

        ok_units = [u for u, row in zip(units, report["units"]) if row["state"] == "ok"]
        paths = [_result_path(out_dir, u) for u in ok_units]
        evidence_dir.mkdir(parents=True, exist_ok=True)
        exported = export_all(paths, evidence_dir, set(REPRESENTATIVE.values()),
                              robustness=args.scope == "all")
        manifest = {"schedule": name, "scope": args.scope, "complete": complete,
                    "status": "COMPLETE" if complete else "INCOMPLETE (interim export)",
                    "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "validation": {k: report[k] for k in ("expected_units", "counts", "by_role", "split_consistency_problems")},
                    "non_ok_units": [r for r in report["units"] if r["state"] != "ok"],
                    "unit_seconds": {r["stem"]: r["seconds"] for r in report["units"]},
                    **provenance(units, out_dir, versions)}
        (evidence_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"[export] {evidence_dir} ({len(paths)} units, {len(exported['table7'])} Table 7 rows)", flush=True)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
