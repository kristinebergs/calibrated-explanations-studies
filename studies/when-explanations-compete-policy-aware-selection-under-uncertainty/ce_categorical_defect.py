"""Scope of the CE 0.11.3 categorical-alternative indexing defect in the benchmark.

``AlternativeExplanation.get_rules`` (CE < 1.1.1; fixed in CE 1.1.1, issue #270) removes the factual category from the list of category
values, then indexes the per-category predictions, which are computed for
*all* categories, by the position in the reduced list. For a categorical
feature with sorted calibration levels v_0..v_m and factual level v_j:

* labels v_0..v_{j-1} are correct;
* label v_{j+1} receives the factual's own prediction and is skipped as
  "identical to the original", so v_{j+1} is never offered;
* labels v_{j+2}..v_m carry the predictions of v_{j+1}..v_{m-1};
* the prediction for v_m is therefore missing whenever j < m.

Conjunctive rules are recomputed from their stated values and are not
affected. The synthetic study verified this mapping exactly (all stored
predictions reproduced). This script counts, for the seed-42 calibration-100
reference units, how many single-feature candidates carry a shifted label and
how many category alternatives are lost. It reconstructs splits without
models and checks them against the stored split fingerprints.

    python ce_categorical_defect.py
"""

from __future__ import annotations

import csv
import pickle
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common_ensure import array_fingerprint, subsample_calibration  # noqa: E402
from datasets_ensure import load_binary_dataset, load_multiclass_dataset, load_regression_dataset  # noqa: E402
import run_reviewer_evidence as runner  # noqa: E402

LOADERS = {"binary": load_binary_dataset, "multiclass": load_multiclass_dataset, "regression": load_regression_dataset}
# The CE 0.11.3 benchmark units (see README, "CE versions").
UNITS = HERE / "results" / "reviewer_0113" / "units"
OUT = HERE / "evidence" / "ce-0.11.3" / "ce_categorical_defect.csv"


def splits(task: str, ds, seed: int = 42, cal: int = 100):
    stratify = ds.y if task != "regression" else None
    x_train, x_test, y_train, y_test = train_test_split(ds.X, ds.y, test_size=100, random_state=seed, stratify=stratify)
    x_prop, x_pool, y_prop, y_pool = train_test_split(
        x_train, y_train, test_size=runner.CALIBRATION_POOL_SIZE, random_state=seed,
        stratify=y_train if task != "regression" else None)
    if task == "regression" and np.isnan(ds.X).any():
        med = np.nanmedian(x_prop, axis=0)
        x_prop, x_pool, x_test = (np.where(np.isnan(a), med, a) for a in (x_prop, x_pool, x_test))
    x_cal, y_cal = subsample_calibration(x_pool, y_pool, cal, random_state=seed + cal)
    return x_test, y_test, x_cal, y_cal


def main() -> None:
    rows = []
    units = [u for u in runner.schedule("full") if u.is_reference]
    for unit in units:
        ds = LOADERS[unit.task](unit.dataset)
        x_test, y_test, x_cal, y_cal = splits(unit.task, ds)
        with (UNITS / f"{unit.stem}.pkl").open("rb") as stream:
            result = pickle.load(stream)
        data = result["results"][unit.dataset]
        if data["meta"]["split_fingerprint"]["test"] != array_fingerprint(x_test, y_test):
            raise RuntimeError(f"Test split not reconstructed for {unit.dataset}")
        setting = data["plain"] if unit.task == "regression" else data
        block = setting["by_calibration_size"][100]
        if block["calibration_fingerprint"] != array_fingerprint(x_cal, y_cal):
            raise RuntimeError(f"Calibration subsample not reconstructed for {unit.dataset}")
        names = {name: k for k, name in enumerate(ds.feature_names)}
        cat = set(ds.categorical_features)
        levels = {k: np.unique(x_cal[:, k]) for k in cat}
        n_single = n_cat = n_shift = n_lost = 0
        for case in block["explore"]["cases"]:
            x = x_test[int(case["case_index"])]
            for c in case["candidates"]:
                n_single += 1
                match = re.match(r"^(.+?) = (.+)$", c["rule"])
                if not match or names.get(match.group(1)) not in cat:
                    continue
                k = names[match.group(1)]
                n_cat += 1
                allv = levels[k]
                alt = allv[~np.isclose(allv, x[k])]
                pos = int(np.where(np.isclose(alt, float(match.group(2))))[0][0])
                n_shift += not np.isclose(allv[pos], alt[pos])
            for k in cat:
                allv = levels[k]
                j = np.where(np.isclose(allv, x[k]))[0]
                if j.size and j[0] < len(allv) - 1:
                    n_lost += 1  # the last level's alternative is never reported
        rows.append({"task": unit.task, "dataset": unit.dataset, "n_categorical_features": len(cat),
                     "n_single_feature_candidates": n_single, "n_categorical_single": n_cat,
                     "n_label_shifted": n_shift, "label_shifted_pct": 100 * n_shift / n_single if n_single else 0.0,
                     "n_lost_alternatives": n_lost,
                     "lost_pct_of_intended": 100 * n_lost / (n_single + n_lost) if n_single + n_lost else 0.0})
    with OUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        if r["n_categorical_features"]:
            print(r)


if __name__ == "__main__":
    main()
